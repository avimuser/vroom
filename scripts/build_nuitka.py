#!/usr/bin/env python3
"""Repeatable Nuitka single-executable build script for vroom.

Usage:
    uv run python scripts/build_nuitka.py              # --onefile executable -> dist/vroom
    uv run python scripts/build_nuitka.py --standalone # standalone dir -> dist/vroom.dist/
    uv run python scripts/build_nuitka.py --dry-run    # print Nuitka command without executing
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def build_command(*, standalone_only: bool = False, output_dir: Path | None = None) -> list[str]:
    repo_root = Path(__file__).resolve().parents[1]
    entry = repo_root / "src" / "vroom" / "app.py"
    qml_dir = repo_root / "src" / "vroom" / "qml"
    out_dir = output_dir or (repo_root / "dist")

    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        "--standalone" if standalone_only else "--onefile",
        "--assume-yes-for-downloads",
        f"--output-dir={out_dir}",
        "--output-filename=vroom",
        "--enable-plugin=pyside6",
        "--include-qt-plugins=qml,platforms,multimedia,svg,imageformats",
        f"--include-data-dir={qml_dir}=vroom/qml",
        "--include-package=vroom",
        "--include-package-data=sqlite_vec",
        "--nofollow-import-to=pytest",
        "--nofollow-import-to=tests",
        str(entry),
    ]
    return cmd


def main() -> int:
    parser = argparse.ArgumentParser(description="Build vroom desktop executable with Nuitka.")
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="Build a standalone folder instead of a single --onefile binary.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the Nuitka command and exit without building.",
    )
    args = parser.parse_args()

    cmd = build_command(standalone_only=args.standalone)
    print("Nuitka command:\n ", " ".join(cmd))
    if args.dry_run:
        return 0

    proc = subprocess.run(cmd, check=False)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
