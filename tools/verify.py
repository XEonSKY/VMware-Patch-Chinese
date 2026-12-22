#!/usr/bin/env python3
"""Verify version assets, and optionally a real installation, against version.json.

Examples:
  python tools/verify.py versions/26H2-25993741
  python tools/verify.py versions/26H2-25993741 --install-dir "C:\\Program Files\\VMware\\VMware Workstation"
  python tools/verify.py versions/26H2-25993741 --official-dll path\\to\\vmwarebase.dll.bak
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check(label: str, path: Path, expected_hash: str, expected_size: int | None) -> bool:
    if not path.exists():
        print(f"MISSING  {label}: {path}")
        return False
    actual = sha256(path)
    size_ok = expected_size is None or path.stat().st_size == expected_size
    ok = actual.lower() == expected_hash.lower() and size_ok
    print(f"{'OK      ' if ok else 'MISMATCH'} {label}: {path}")
    if not ok:
        print(f"         expected sha256={expected_hash} size={expected_size}")
        print(f"         actual   sha256={actual} size={path.stat().st_size}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version_dir", type=Path)
    parser.add_argument("--install-dir", type=Path)
    parser.add_argument("--official-dll", type=Path)
    parser.add_argument("--installer", type=Path)
    args = parser.parse_args()
    vdir = args.version_dir.resolve()
    manifest = json.loads((vdir / "version.json").read_text(encoding="utf-8"))
    results: list[bool] = []

    print("== version payload / resources ==")
    results.append(
        check(
            "vcdiff",
            vdir / manifest["vcdiff"]["filename"],
            manifest["vcdiff"]["sha256"],
            manifest["vcdiff"]["size"],
        )
    )
    for rel, meta in manifest["resources"].items():
        results.append(
            check(
                rel,
                vdir / "resources" / rel,
                meta["sha256"],
                meta["size"],
            )
        )

    if args.official_dll:
        print("== official vmwarebase.dll ==")
        results.append(
            check(
                "official original",
                args.official_dll.resolve(),
                manifest["vmwarebase"]["official_sha256"],
                manifest["vmwarebase"]["official_size"],
            )
        )
    if args.install_dir:
        print("== installed Workstation ==")
        inst = args.install_dir.resolve()
        base = manifest["vmwarebase"]
        results.append(
            check(
                "vmwarebase.dll (patched)",
                inst / "vmwarebase.dll",
                base["patched_sha256"],
                base["patched_size"],
            )
        )
        for rel, meta in manifest["resources"].items():
            results.append(check(rel, inst / rel, meta["sha256"], meta["size"]))
        # The backup should be the untouched official new build.
        backup = inst / "vmwarebase.dll.bak"
        if backup.exists():
            results.append(
                check(
                    "vmwarebase.dll.bak (official backup)",
                    backup,
                    base["official_sha256"],
                    base["official_size"],
                )
            )
        else:
            print(f"WARN     backup not present: {backup}")
    if args.installer:
        print("== installer artifact ==")
        meta = manifest["installer"]
        # Rebuilding with Inno may change only the embedded build timestamp, so a
        # mismatch here is informational unless it is the distributed artifact.
        results.append(
            check(
                "installer",
                args.installer.resolve(),
                meta["sha256"],
                meta["size"],
            )
        )
    print(f"== {sum(results)}/{len(results)} checks passed ==")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
