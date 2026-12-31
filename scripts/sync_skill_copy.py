#!/usr/bin/env python3
"""检查或发布技能副本，保留目标目录独有文件与运行数据。"""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

EXCLUDED_DIRS = {".evaluation-runs", ".optimization-backups", "__pycache__"}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tracked_files(root: Path) -> dict[str, Path]:
    files = {}
    for path in root.rglob("*"):
        if not path.is_file() or any(part in EXCLUDED_DIRS for part in path.relative_to(root).parts):
            continue
        files[path.relative_to(root).as_posix()] = path
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="只检查，不复制")
    args = parser.parse_args()
    source, destination = args.source.resolve(), args.destination.resolve()
    if not source.is_dir() or source == destination:
        raise SystemExit("FAIL source must be an existing directory distinct from destination")
    source_files = tracked_files(source)
    destination_files = tracked_files(destination) if destination.exists() else {}
    differences = [name for name, path in source_files.items() if name not in destination_files or digest(path) != digest(destination_files[name])]
    if args.check:
        if differences:
            print("FAIL copy differs: " + ", ".join(sorted(differences)))
            return 1
        print(f"PASS copy matches: {len(source_files)} files; destination-only files preserved")
        return 0
    for name in differences:
        target = destination / Path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_files[name], target)
    print(f"PASS synchronized {len(differences)} files; destination-only files preserved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
