#!/usr/bin/env python3
"""只读检查 Codex 配置、备份目标文件并审计 AGENTS.md 重复行。"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

SECRET_HINTS = ("token", "secret", "password", "passwd", "api_key", "apikey", "authorization", "cookie", "credential")


def secret_key_names(value: object, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            key_path = f"{prefix}.{key}" if prefix else str(key)
            if any(hint in str(key).lower() for hint in SECRET_HINTS):
                found.append(key_path)
            elif isinstance(child, (dict, list)):
                found.extend(secret_key_names(child, key_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            if isinstance(child, (dict, list)):
                found.extend(secret_key_names(child, f"{prefix}[{index}]"))
    return found


def check_config(path: Path) -> int:
    if not path.is_file():
        print("FAIL config file does not exist")
        return 2
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"FAIL TOML parse: {type(exc).__name__}")
        return 1
    print("PASS TOML parse")
    print(f"Top-level keys: {len(data)}")
    names = secret_key_names(data)
    if names:
        print("WARN credential-like key names present (values withheld):")
        for name in names:
            print(f"- {name}")
    else:
        print("PASS no credential-like key names detected")
    return 0


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def backup_files(dest: Path, sources: list[Path]) -> int:
    if dest.exists():
        print("FAIL backup destination already exists")
        return 2
    existing = [p for p in sources if p.is_file()]
    missing = [p for p in sources if not p.is_file()]
    if not existing:
        print("FAIL no source files exist")
        return 2
    names = [p.name.lower() for p in existing]
    if len(names) != len(set(names)):
        print("FAIL source filenames collide; choose a different backup layout")
        return 2
    try:
        dest.mkdir(parents=True, exist_ok=False)
        entries = []
        for source in existing:
            target = dest / source.name
            source_hash_before = sha256(source)
            shutil.copy2(source, target)
            backup_hash = sha256(target)
            source_hash_after = sha256(source)
            if source_hash_before != source_hash_after or source_hash_before != backup_hash:
                print(f"FAIL backup verification: {source.name}")
                return 1
            entries.append({"source": str(source.resolve()), "backup": target.name, "sha256": backup_hash})
        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": entries,
            "missing_sources": [str(p) for p in missing],
        }
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except Exception as exc:
        print(f"FAIL backup: {type(exc).__name__}")
        return 1
    print(f"PASS backup created: {dest.resolve()}")
    for item in entries:
        print(f"- {item['backup']} sha256={item['sha256']}")
    for path in missing:
        print(f"NOT_FOUND {path}")
    return 0


def audit_agents(path: Path) -> int:
    if not path.is_file():
        print("FAIL AGENTS file does not exist")
        return 2
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        print(f"FAIL read AGENTS: {type(exc).__name__}")
        return 1
    first_seen: dict[str, int] = {}
    duplicates: list[tuple[int, int]] = []
    for line_no, line in enumerate(lines, 1):
        normalized = line.strip()
        if not normalized:
            continue
        if normalized in first_seen:
            duplicates.append((first_seen[normalized], line_no))
        else:
            first_seen[normalized] = line_no
    if duplicates:
        print(f"WARN exact duplicate non-empty lines: {len(duplicates)} (read-only; no changes made)")
        for first, later in duplicates:
            print(f"- lines {first} and {later}")
    else:
        print("PASS no exact duplicate non-empty lines")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="parse TOML without showing values")
    check.add_argument("--config", type=Path, required=True)
    backup = sub.add_parser("backup", help="copy files to a new directory and hash them")
    backup.add_argument("--dest", type=Path, required=True)
    backup.add_argument("--config", type=Path)
    backup.add_argument("--agents", type=Path)
    agents = sub.add_parser("audit-agents", help="report exact duplicate lines without editing")
    agents.add_argument("--agents", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "check":
        return check_config(args.config)
    if args.command == "backup":
        sources = [p for p in (args.config, args.agents) if p is not None]
        return backup_files(args.dest, sources)
    return audit_agents(args.agents)


if __name__ == "__main__":
    sys.exit(main())
