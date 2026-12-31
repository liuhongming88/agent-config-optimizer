#!/usr/bin/env python3
"""备份后应用 Codex 配置白名单设置，保留其它 TOML 内容。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def set_desktop_values(text: str, updates: dict[str, str]) -> str:
    lines = text.splitlines(keepends=True)
    section_start = None
    section_end = len(lines)
    section_pattern = re.compile(r"^\s*\[desktop\]\s*(?:#.*)?(?:\r?\n)?$")
    any_section = re.compile(r"^\s*\[(?:\[)?[^\]]+")
    for index, line in enumerate(lines):
        if section_pattern.match(line):
            section_start = index + 1
            for following in range(section_start, len(lines)):
                if any_section.match(lines[following]):
                    section_end = following
                    break
            break

    newline = "\r\n" if "\r\n" in text else "\n"
    if section_start is None:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += newline
        if lines and lines[-1].strip():
            lines.append(newline)
        lines.extend(["[desktop]" + newline])
        section_start = len(lines)
        section_end = len(lines)

    changed_or_inserted: set[str] = set()
    key_patterns = {
        key: re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)(.*?)(\s*(?:#.*)?)((?:\r?\n)?)$")
        for key in updates
    }
    for index in range(section_start, section_end):
        for key, pattern in key_patterns.items():
            match = pattern.match(lines[index])
            if match:
                lines[index] = f"{match.group(1)}{updates[key]}{match.group(3)}{match.group(4)}"
                changed_or_inserted.add(key)
                break

    additions = [f"{key} = {value}{newline}" for key, value in updates.items() if key not in changed_or_inserted]
    if additions:
        if section_end > section_start and not lines[section_end - 1].endswith(("\n", "\r")):
            lines[section_end - 1] += newline
        lines[section_end:section_end] = additions
    return "".join(lines)


def atomic_write(path: Path, data: bytes, mode: int) -> None:
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False) as handle:
            temporary = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def apply(config: Path, backup_dir: Path, requested: dict[str, str]) -> int:
    if not config.is_file():
        print("FAIL config file does not exist")
        return 2
    if backup_dir.exists():
        print("FAIL backup destination already exists")
        return 2
    original = config.read_bytes()
    try:
        current = tomllib.loads(original.decode("utf-8-sig"))
    except (UnicodeError, tomllib.TOMLDecodeError) as exc:
        print(f"FAIL original TOML invalid: {type(exc).__name__}")
        return 2

    requested = {key: value for key, value in requested.items() if current.get("desktop", {}).get(key) != (value == "true" if key == "show-context-window-usage" else value.strip('"'))}
    if not requested:
        print("PASS requested whitelist settings already match; no file changed and no backup needed")
        return 0

    bom = original.startswith(b"\xef\xbb\xbf")
    text = original.decode("utf-8-sig")
    new_text = set_desktop_values(text, requested)
    encoded = ("\ufeff" if bom else "").encode("utf-8") + new_text.encode("utf-8")
    try:
        parsed = tomllib.loads(encoded.decode("utf-8-sig"))
    except (UnicodeError, tomllib.TOMLDecodeError) as exc:
        print(f"FAIL proposed TOML invalid: {type(exc).__name__}")
        return 2
    for key, expected in requested.items():
        wanted: object = expected == "true" if key == "show-context-window-usage" else expected.strip('"')
        if parsed.get("desktop", {}).get(key) != wanted:
            print(f"FAIL proposed value verification: desktop.{key}")
            return 2

    try:
        backup_dir.mkdir(parents=True, exist_ok=False)
        backup_path = backup_dir / config.name
        shutil.copy2(config, backup_path)
        if digest(backup_path.read_bytes()) != digest(original):
            print("FAIL backup hash mismatch; config not changed")
            return 1
        manifest = {
            "schema_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "reason": "agent-config-optimizer",
            "files": [{"source": str(config.resolve()), "backup": config.name, "sha256": digest(original)}],
            "changed_keys": [f"desktop.{key}" for key in requested],
        }
        (backup_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if digest(config.read_bytes()) != digest(original):
            print("FAIL config changed during operation; refusing to overwrite")
            return 1
        mode = config.stat().st_mode
        atomic_write(config, encoded, mode)
        actual = config.read_bytes()
        verified = tomllib.loads(actual.decode("utf-8-sig"))
        if any(verified.get("desktop", {}).get(key) != (value == "true" if key == "show-context-window-usage" else value.strip('"')) for key, value in requested.items()):
            atomic_write(config, original, mode)
            print("FAIL post-write verification; original config restored")
            return 1
    except Exception as exc:
        if config.exists() and config.read_bytes() != original:
            atomic_write(config, original, config.stat().st_mode)
        print(f"FAIL apply: {type(exc).__name__}; original config restored when needed")
        return 1

    print("PASS backup verified")
    for key in requested:
        print(f"APPLIED desktop.{key}")
    print(f"PASS TOML and requested values verified; backup={backup_dir.resolve()}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--backup-dir", type=Path, help="snapshot directory; defaults to CODEX_HOME/backups/config-snapshots")
    parser.add_argument("--show-context-usage", choices=("on", "off"))
    parser.add_argument("--follow-up-mode", choices=("queue", "steer"))
    args = parser.parse_args()
    if args.show_context_usage is None and args.follow_up_mode is None:
        parser.error("choose at least one whitelisted setting")
    updates: dict[str, str] = {}
    if args.show_context_usage is not None:
        updates["show-context-window-usage"] = "true" if args.show_context_usage == "on" else "false"
    if args.follow_up_mode is not None:
        updates["followUpQueueMode"] = json.dumps(args.follow_up_mode)
    backup_dir = args.backup_dir
    if backup_dir is None:
        codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = codex_home / "backups" / "config-snapshots" / f"{stamp}-agent-config-optimizer"
    return apply(args.config, backup_dir, updates)


if __name__ == "__main__":
    sys.exit(main())
