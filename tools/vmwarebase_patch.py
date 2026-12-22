#!/usr/bin/env python3
"""Locate and apply the two VMware Workstation vmwarebase.dll changes.

The old 26H1u1 Chinese patch changed two kinds of bytes:

1. Locale selection in .text: the branch for primary language ID 0x11
   (Japanese) was repurposed for 0x04 (Chinese), and its locale string
   "ja" was changed to "zh_CN".
2. Two guest-OS tables in .rdata: each Darwin record has a flag byte
   0x3E which the old patch changed to 0x3F (the macOS GOS unlock that
   was bundled in the old localization patch).

Hard-coded RVAs only work for one build. This tool finds the code and
tables again in a new official vmwarebase.dll and applies the equivalent
edits, so a future version can be rebased without hand-diffing.

Usage:
    python vmwarebase_patch.py analyze SOURCE_DLL [--json REPORT]
    python vmwarebase_patch.py apply   SOURCE_DLL OUTPUT_DLL [--json REPORT]

Requirements: Python 3.10+, pefile (pip install pefile).
The analyzer is intentionally conservative: it exits non-zero if the
expected locale branch or Darwin tables cannot be identified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

try:
    import pefile
except ImportError as exc:  # pragma: no cover
    raise SystemExit("pefile is required: python -m pip install pefile") from exc


# 83 f8 0a       cmp eax, 0xa
# 74 xx          je  ...
# 83 f8 0c       cmp eax, 0xc
# 74 xx          je  ...
# 83 f8 11       cmp eax, 0x11          <- patched to 0x04
# 75 xx          jne ...
# 48 8d 0d ..... lea rcx, [rip+disp]     <- patched to point at "zh_CN"
# eb 10          jmp ...
LOCALE_PATTERN = re.compile(
    rb"\x83\xf8\x0a\x74.\x83\xf8\x0c\x74.\x83\xf8\x11\x75."
    rb"\x48\x8d\x0d(?P<disp>.{4})\xeb\x10",
    re.DOTALL,
)

CHINESE_PRIMARY_LANG = 0x04
ORIGINAL_JAPANESE_PRIMARY_LANG = 0x11
DARWIN_FLAG_OFFSET = 0x3E
DARWIN_FLAG_PATCHED = 0x3F
DARWIN_RECORD_SIZE = 0x48


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PEImage:
    def __init__(self, data: bytes):
        self.data = data
        self.pe = pefile.PE(data=data, fast_load=True)
        self.image_base = self.pe.OPTIONAL_HEADER.ImageBase
        self.sections = []
        for s in self.pe.sections:
            self.sections.append(
                {
                    "name": s.Name.rstrip(b"\0").decode("ascii", "replace"),
                    "rva": s.VirtualAddress,
                    "vsize": s.Misc_VirtualSize,
                    "raw": s.PointerToRawData,
                    "rsize": s.SizeOfRawData,
                }
            )

    def section_of_offset(self, offset: int) -> dict[str, Any] | None:
        for s in self.sections:
            if s["raw"] <= offset < s["raw"] + s["rsize"]:
                return s
        return None

    def rva_to_offset(self, rva: int) -> int | None:
        for s in self.sections:
            if s["rva"] <= rva < s["rva"] + max(s["vsize"], s["rsize"]):
                off = s["raw"] + (rva - s["rva"])
                if 0 <= off < len(self.data):
                    return off
        return None

    def read_rva(self, rva: int, size: int) -> bytes | None:
        off = self.rva_to_offset(rva)
        if off is None:
            return None
        return self.data[off : off + size]

    def cstring_rva(self, rva: int, max_len: int = 128) -> bytes | None:
        off = self.rva_to_offset(rva)
        if off is None:
            return None
        end = self.data.find(b"\0", off, min(len(self.data), off + max_len))
        if end < 0:
            return None
        return self.data[off:end]


def find_locale_branch(image: PEImage) -> dict[str, Any]:
    """Find the locale fallback branch and its destination strings."""
    text = next((s for s in image.sections if s["name"] == ".text"), None)
    if text is None:
        raise RuntimeError("no .text section found")
    code = image.data[text["raw"] : text["raw"] + text["rsize"]]
    matches = list(LOCALE_PATTERN.finditer(code))
    if len(matches) != 1:
        raise RuntimeError(
            f"expected exactly one locale branch pattern in .text, found {len(matches)}"
        )
    m = matches[0]
    # Offsets within the regex match (see LOCALE_PATTERN comment).
    cmp_file_offset = text["raw"] + m.start() + 12
    lea_disp_file_offset = text["raw"] + m.start() + 18
    lea_next_rva = text["rva"] + m.start() + 22
    old_disp = struct.unpack_from("<i", code, m.start() + 18)[0]
    old_target_rva = lea_next_rva + old_disp
    old_target = image.cstring_rva(old_target_rva, 16)
    if old_target != b"ja":
        raise RuntimeError(
            f"locale branch points to {old_target!r}, expected b'ja'; "
            "the code shape may have changed"
        )
    if image.data[cmp_file_offset] != ORIGINAL_JAPANESE_PRIMARY_LANG:
        raise RuntimeError("locale cmp immediate is not 0x11")

    # Locate the unique "zh_CN" locale identifier in the image.
    zh_offsets = [m2.start() for m2 in re.finditer(rb"zh_CN\x00", image.data)]
    if len(zh_offsets) != 1:
        raise RuntimeError(
            f"expected one literal zh_CN locale string, found {len(zh_offsets)}"
        )
    zh_off = zh_offsets[0]
    sec = image.section_of_offset(zh_off)
    if sec is None:
        raise RuntimeError("cannot map zh_CN string to a section")
    new_target_rva = sec["rva"] + (zh_off - sec["raw"])
    new_disp = new_target_rva - lea_next_rva
    return {
        "function_file_offset": text["raw"] + m.start(),
        "function_rva": text["rva"] + m.start(),
        "cmp_imm_file_offset": cmp_file_offset,
        "cmp_imm_rva": text["rva"] + m.start() + 12,
        "old_primary_lang": ORIGINAL_JAPANESE_PRIMARY_LANG,
        "new_primary_lang": CHINESE_PRIMARY_LANG,
        "lea_disp_file_offset": lea_disp_file_offset,
        "lea_disp_rva": text["rva"] + m.start() + 18,
        "lea_next_rva": lea_next_rva,
        "old_locale": "ja",
        "old_locale_rva": old_target_rva,
        "new_locale": "zh_CN",
        "new_locale_rva": new_target_rva,
        "old_disp": old_disp,
        "new_disp": new_disp,
    }


def _darwin_record(image: PEImage, file_offset: int) -> tuple[int, int, bytes | None]:
    f0 = struct.unpack_from("<I", image.data, file_offset)[0]
    name_ptr = struct.unpack_from("<Q", image.data, file_offset + 8)[0]
    name = None
    if name_ptr:
        name = image.cstring_rva(name_ptr - image.image_base, 64)
    return f0, name_ptr, name


def find_darwin_tables(image: PEImage) -> list[dict[str, Any]]:
    """Find contiguous Darwin guest-OS records followed by their sentinel.

    The official 26.0.x and 26.5.x DLLs each contain two copies of the
    table. A named Darwin record has its flag dword in 0x3E..0x3F range and
    a pointer at +8 to a "darwin..." string. Immediately after the last
    named record is a sentinel record with the same flag byte and a null
    pointer. All records in the table have the same kind of flag dword;
    only byte 0 is changed.
    """
    candidates: list[tuple[int, int, str]] = []
    for off in range(0, len(image.data) - DARWIN_RECORD_SIZE + 1 - 16, 8):
        flags = image.data[off]
        if flags != DARWIN_FLAG_OFFSET:
            continue
        f0 = struct.unpack_from("<I", image.data, off)[0]
        # All observed flags for this family are 0x?9101?3e style. Do not
        # over-constrain: accept any dword whose low byte is 0x3e and whose
        # name pointer resolves to a Darwin identifier.
        _, name_ptr, name = _darwin_record(image, off)
        if name is not None and name.startswith(b"darwin"):
            candidates.append((off, f0, name.decode("ascii", "replace")))

    groups: list[list[tuple[int, int, str]]] = []
    for item in candidates:
        if groups and item[0] - groups[-1][-1][0] == DARWIN_RECORD_SIZE:
            groups[-1].append(item)
        else:
            groups.append([item])
    groups = [g for g in groups if len(g) >= 2]
    if not groups:
        raise RuntimeError("no Darwin GOS records found")

    tables: list[dict[str, Any]] = []
    for group in groups:
        start = group[0][0]
        # The official tables contain a trailing sentinel record.
        sentinel = group[-1][0] + DARWIN_RECORD_SIZE
        s_f0, s_ptr, _ = _darwin_record(image, sentinel)
        if not ((s_f0 & 0xFF) == DARWIN_FLAG_OFFSET and s_ptr == 0):
            raise RuntimeError(
                f"Darwin group at {start:#x} has no expected sentinel at {sentinel:#x}"
            )
        entries = []
        for off, f0, name in group:
            entries.append(
                {
                    "file_offset": off,
                    "rva": image.pe.get_rva_from_offset(off),
                    "flag_dword": f"0x{f0:08x}",
                    "name": name,
                }
            )
        entries.append(
            {
                "file_offset": sentinel,
                "rva": image.pe.get_rva_from_offset(sentinel),
                "flag_dword": f"0x{s_f0:08x}",
                "name": None,
            }
        )
        # Every record in the table shares the same non-flag bits in its dword.
        nonzero = [e["flag_dword"] for e in entries[:-1]]
        tables.append(
            {
                "start_file_offset": start,
                "start_rva": image.pe.get_rva_from_offset(start),
                "stride": DARWIN_RECORD_SIZE,
                "named_darwin_records": len(group),
                "sentinel_included": True,
                "entries": entries,
                "flag_values": sorted(set(nonzero)),
            }
        )
    return tables


def analyze(source: Path) -> dict[str, Any]:
    data = source.read_bytes()
    image = PEImage(data)
    locale = find_locale_branch(image)
    tables = find_darwin_tables(image)
    edits: list[dict[str, Any]] = []
    # cmp imm
    edits.append(
        {
            "kind": "locale-cmp-immediate",
            "file_offset": locale["cmp_imm_file_offset"],
            "rva": locale["cmp_imm_rva"],
            "old": "0x11",
            "new": "0x04",
        }
    )
    for i in range(4):
        off = locale["lea_disp_file_offset"] + i
        old_b = data[off]
        new_disp = struct.pack("<i", locale["new_disp"])[i]
        if old_b != new_disp:
            edits.append(
                {
                    "kind": "locale-lea-displacement-byte",
                    "file_offset": off,
                    "rva": locale["lea_disp_rva"] + i,
                    "old": f"0x{old_b:02x}",
                    "new": f"0x{new_disp:02x}",
                }
            )
    for t_index, table in enumerate(tables, 1):
        for entry in table["entries"]:
            off = entry["file_offset"]
            old_b = data[off]
            if old_b != DARWIN_FLAG_OFFSET:
                raise RuntimeError(f"unexpected Darwin flag byte at {off:#x}: {old_b:#x}")
            edits.append(
                {
                    "kind": "darwin-gos-flag",
                    "table": t_index,
                    "name": entry["name"],
                    "file_offset": off,
                    "rva": entry["rva"],
                    "old": "0x3e",
                    "new": "0x3f",
                }
            )
    return {
        "tool": "vmwarebase_patch.py",
        "source": str(source),
        "source_size": len(data),
        "source_sha256": sha256(data),
        "locale": locale,
        "darwin_tables": tables,
        "edits": edits,
        "changed_byte_count": len(edits),
        "output_sha256": None,
    }


def apply(source: Path, output: Path) -> dict[str, Any]:
    raw = source.read_bytes()
    report = analyze(source)
    buf = bytearray(raw)
    locale = report["locale"]
    buf[locale["cmp_imm_file_offset"]] = CHINESE_PRIMARY_LANG
    buf[locale["lea_disp_file_offset"] : locale["lea_disp_file_offset"] + 4] = struct.pack(
        "<i", locale["new_disp"]
    )
    for table in report["darwin_tables"]:
        for entry in table["entries"]:
            buf[entry["file_offset"]] = DARWIN_FLAG_PATCHED
    report["output_sha256"] = sha256(bytes(buf))
    report["output_size"] = len(buf)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(bytes(buf))
    return report


def summarize(report: dict[str, Any]) -> str:
    locale = report["locale"]
    lines = [
        f"source: {report['source']} ({report['source_size']} bytes)",
        f"source sha256: {report['source_sha256']}",
        "locale branch:",
        f"  function RVA {locale['function_rva']:#x}",
        f"  cmp eax, 0x11 at RVA {locale['cmp_imm_rva']:#x} -> 0x04",
        f"  lea rcx -> '{locale['new_locale']}' (RVA {locale['new_locale_rva']:#x}); "
        f"disp {locale['old_disp']:#x} -> {locale['new_disp']:#x}",
        "Darwin GOS tables:",
    ]
    for i, t in enumerate(report["darwin_tables"], 1):
        names = [e["name"] for e in t["entries"] if e["name"]]
        lines.append(
            f"  table {i}: RVA {t['start_rva']:#x}, {t['named_darwin_records']} named "
            f"+ sentinel, stride {t['stride']:#x}, first={names[0]}, last={names[-1]}"
        )
    lines.append(f"changed bytes: {report['changed_byte_count']}")
    if report.get("output_sha256"):
        lines.append(f"output sha256: {report['output_sha256']}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_an = sub.add_parser("analyze", help="locate the patch points without writing a DLL")
    p_an.add_argument("source", type=Path)
    p_an.add_argument("--json", type=Path)
    p_ap = sub.add_parser("apply", help="write a patched copy of an official DLL")
    p_ap.add_argument("source", type=Path)
    p_ap.add_argument("output", type=Path)
    p_ap.add_argument("--json", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "analyze":
            report = analyze(args.source.resolve())
        else:
            report = apply(args.source.resolve(), args.output.resolve())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(summarize(report))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"report: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
