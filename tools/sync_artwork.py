#!/usr/bin/env python3
"""Replace version-specific embedded artwork in a zh_CN resource DLL.

Some visible strings are baked into PNG resources rather than loaded from
vmware.vmsg. In particular the Workstation Pro home-page wordmark lives in
vmappsdk-<lang>.dll as multiple resolutions for light and dark themes.
Reusing an older zh_CN DLL would keep showing the older release name (for
example "26H1") even when running a newer Workstation build.

This tool copies the locale-neutral official artwork for the requested PNG
IDs from a new official satellite DLL (ja/es/fr are normally identical for
these IDs) into a zh_CN DLL, preserving the target resource language 2052
and every other resource untouched.

Usage:
  python sync_artwork.py --target path\\to\\vmappsdk-zh_CN.dll ^
                         --official "C:\\Program Files\\VMware\\VMware Workstation\\messages\\ja\\vmappsdk-ja.dll"

Default IDs (26H2 layout):
  light wordmark: 14160 14161 14162 14163
  dark wordmark : 16160 16161 16162 16163
  VMware by Broadcom logos: 14193 16193

If a future build moves these resources, pass --ids with the new list.
Requires: pefile, Windows (BeginUpdateResourceW/UpdateResourceW).
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import os
import shutil
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

try:
    import pefile
except ImportError as exc:  # pragma: no cover
    raise SystemExit("pefile is required: python -m pip install pefile") from exc


DEFAULT_IDS = "14160,14161,14162,14163,14193,16160,16161,16162,16163,16193"
TARGET_LANG = 2052  # zh-CN


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_png_resources(dll: Path) -> dict[int, tuple[bytes, int]]:
    data = dll.read_bytes()
    pe = pefile.PE(data=data)
    out: dict[int, tuple[bytes, int]] = {}
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        type_name = str(entry.name) if entry.name is not None else entry.struct.Id
        if type_name != "PNG":
            continue
        for name_entry in entry.directory.entries:
            if name_entry.name is None:
                rid = name_entry.struct.Id
            else:
                try:
                    rid = int(str(name_entry.name))
                except ValueError:
                    continue  # symbolic name, not one of the numeric artwork IDs
            if not hasattr(name_entry, "directory"):
                continue
            lang_entry = name_entry.directory.entries[0]
            lang = (
                lang_entry.struct.Id
                if lang_entry.name is None
                else int(str(lang_entry.name))
            )
            d = lang_entry.data.struct
            off = pe.get_offset_from_rva(d.OffsetToData)
            out[rid] = (data[off : off + d.Size], lang)
    return out


def update_resources(target: Path, images: dict[int, bytes], lang: int) -> None:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    k32.BeginUpdateResourceW.restype = wintypes.HANDLE
    k32.UpdateResourceW.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.WORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    k32.UpdateResourceW.restype = wintypes.BOOL
    k32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    k32.EndUpdateResourceW.restype = wintypes.BOOL

    handle = k32.BeginUpdateResourceW(str(target), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        for rid, data in sorted(images.items()):
            buf = ctypes.create_string_buffer(data, len(data))
            png_type = ctypes.c_wchar_p("PNG")
            ok = k32.UpdateResourceW(
                handle,
                ctypes.cast(png_type, ctypes.c_void_p),
                ctypes.c_void_p(rid),
                lang,
                buf,
                len(data),
            )
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())
            print(f"updated PNG {rid} ({len(data)} bytes, lang {lang})")
    except Exception:
        k32.EndUpdateResourceW(handle, True)  # discard partial update
        raise
    if not k32.EndUpdateResourceW(handle, False):
        raise ctypes.WinError(ctypes.get_last_error())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path, help="zh_CN DLL to update")
    parser.add_argument("--official", required=True, type=Path, help="new official localized DLL")
    parser.add_argument("--ids", default=DEFAULT_IDS, help="comma-separated numeric PNG IDs")
    parser.add_argument("--output", type=Path, help="write here instead of updating --target")
    args = parser.parse_args()
    ids = [int(x.strip()) for x in args.ids.split(",") if x.strip()]

    official = read_png_resources(args.official.resolve())
    missing = [rid for rid in ids if rid not in official]
    if missing:
        raise SystemExit(f"official DLL is missing PNG IDs: {missing}")
    images = {rid: official[rid][0] for rid in ids}
    target = args.target.resolve()
    out = (args.output or target).resolve()
    print(f"target before: {sha256_file(target)}")
    print(f"official artwork: {args.official} (source languages: "
          f"{sorted(set(official[rid][1] for rid in ids))})")

    if out == target:
        # EndUpdateResourceW rewrites the file in place; do not keep the target
        # open while that happens. Work on a sibling temp copy then replace.
        fd, tmp_name = tempfile.mkstemp(prefix=target.stem + ".", suffix=".dll", dir=target.parent)
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            shutil.copy2(target, tmp)
            update_resources(tmp, images, TARGET_LANG)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink()
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, out)
        update_resources(out, images, TARGET_LANG)
    print(f"target after:  {sha256_file(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
