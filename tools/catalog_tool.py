#!/usr/bin/env python3
"""Audit and extend the zh_CN vmware.vmsg message catalog.

When a new Workstation build ships new or renamed message keys, the old
vmware.vmsg silently falls back to English for those keys. This helper:

  report  compares zh_CN against the official new ja/es/fr catalogs and
          writes a JSON list of missing keys (with source strings).
  merge   appends reviewed translations from a JSON {key: value} file to a
          fresh copy of the catalog and checks printf/pipe placeholder sets.

Usage:
  python catalog_tool.py report --zh path\\to\\vmware.vmsg ^
      --official-dir "C:\\Program Files\\VMware\\VMware Workstation\\messages" ^
      --json missing.json
  python catalog_tool.py merge --zh old\\vmware.vmsg --translations additions.json ^
      --output new\\vmware.vmsg --reference path\\to\\ja\\vmware.vmsg
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ENTRY_START = re.compile(r'^([^=\s]+)\s*=\s*"(.*)$')
PLACEHOLDER = re.compile(r"%[0-9]+\$[a-zA-Z]|%[a-zA-Z]|\|[0-9A-Fa-f]{2}")


def parse_catalog(raw: bytes) -> tuple[dict[str, str], list[str]]:
    lines = raw.decode("utf-8-sig").splitlines()
    entries: dict[str, str] = {}
    order: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = ENTRY_START.match(line)
        if not m:
            raise ValueError(f"line {i + 1}: cannot parse {line[:80]!r}")
        key, value = m.group(1), m.group(2)
        while not (value.endswith('"') and not value.endswith('\\"')):
            i += 1
            if i >= len(lines):
                raise ValueError(f"unterminated value for {key}")
            value += "\n" + lines[i]
        if key in entries:
            raise ValueError(f"duplicate key {key}")
        entries[key] = value[:-1]
        order.append(key)
        i += 1
    return entries, order


def load(path: Path) -> dict[str, str]:
    return parse_catalog(path.read_bytes())[0]


def official_maps(official_dir: Path) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for lang in ("ja", "es", "fr"):
        p = official_dir / lang / "vmware.vmsg"
        if p.exists():
            out[lang] = load(p)
    if not out:
        raise SystemExit(f"no official vmware.vmsg found under {official_dir}")
    return out


def command_report(args: argparse.Namespace) -> int:
    zh = load(args.zh)
    sources = official_maps(args.official_dir)
    union = set().union(*(set(v) for v in sources.values()))
    missing = sorted(union - set(zh))
    extra = sorted(set(zh) - union)
    print(f"zh_CN entries: {len(zh)}")
    for lang, mapping in sources.items():
        print(
            f"official {lang}: {len(mapping)} entries, missing in zh_CN: "
            f"{len(set(mapping) - set(zh))}"
        )
    print(f"union: {len(union)}; missing in zh_CN: {len(missing)}; legacy extra: {len(extra)}")
    if missing:
        print("missing keys:")
        for key in missing:
            print("  " + key)
    if args.json:
        payload = {
            "zh_entries": len(zh),
            "official_union": len(union),
            "missing_count": len(missing),
            "missing": [
                {
                    "key": key,
                    "ja": sources.get("ja", {}).get(key),
                    "es": sources.get("es", {}).get(key),
                    "fr": sources.get("fr", {}).get(key),
                }
                for key in missing
            ],
            "legacy_extra_count": len(extra),
            "legacy_extra": extra,
        }
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    # Report is informational; non-zero only when a requested audit threshold fails.
    if args.fail_on_missing and missing:
        return 1
    return 0


def command_merge(args: argparse.Namespace) -> int:
    raw = args.zh.read_bytes()
    entries, _ = parse_catalog(raw)
    additions: dict[str, str] = json.loads(args.translations.read_text(encoding="utf-8"))
    reference = load(args.reference) if args.reference else {}
    new_items: dict[str, str] = {}
    for key in sorted(additions):
        value = additions[key]
        if key in entries:
            if entries[key] != value:
                print(f"note: keeping existing different translation for {key}")
            continue
        if "\r" in value or "\n" in value or '"' in value:
            raise SystemExit(f"translation for {key} contains unsupported raw char (CR/LF/quote)")
        if reference and key in reference:
            want = sorted(PLACEHOLDER.findall(reference[key]))
            got = sorted(PLACEHOLDER.findall(value))
            if want != got:
                raise SystemExit(
                    f"placeholder mismatch for {key}: reference={want}, translation={got}"
                )
        new_items[key] = value
    if not raw.endswith(b"\x00"):
        pass
    # Existing zh_CN catalog uses CR CR LF line endings.
    addition_bytes = "".join(
        f'{key} = "{new_items[key]}"\r\r\n' for key in sorted(new_items)
    ).encode("utf-8")
    result = raw + addition_bytes
    # Validate the complete file before writing it.
    parsed, order = parse_catalog(result)
    assert len(parsed) == len(set(order))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(result)
    print(f"appended {len(new_items)} entries; total {len(parsed)} entries; wrote {args.output}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p_rep = sub.add_parser("report")
    p_rep.add_argument("--zh", required=True, type=Path)
    p_rep.add_argument("--official-dir", required=True, type=Path)
    p_rep.add_argument("--json", type=Path)
    p_rep.add_argument("--fail-on-missing", action="store_true")
    p_rep.set_defaults(func=command_report)
    p_merge = sub.add_parser("merge")
    p_merge.add_argument("--zh", required=True, type=Path)
    p_merge.add_argument("--translations", required=True, type=Path)
    p_merge.add_argument("--output", required=True, type=Path)
    p_merge.add_argument("--reference", type=Path, help="official ja/de/... catalog for placeholder validation")
    p_merge.set_defaults(func=command_merge)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
