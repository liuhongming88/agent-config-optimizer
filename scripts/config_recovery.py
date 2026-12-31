#!/usr/bin/env python3
"""备份、恢复或停用 Codex config.toml，并验证 SHA-256。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser().resolve()


def backup_root() -> Path:
    return codex_home() / "backups" / "config-snapshots"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def target_path(raw: Path | None) -> Path:
    path = raw if raw is not None else codex_home() / "config.toml"
    return path.expanduser().resolve()


def unique_snapshot_dir(root: Path, reason: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    base = root / f"{stamp}-{reason}"
    candidate = base
    counter = 1
    while candidate.exists():
        candidate = root / f"{base.name}-{counter}"
        counter += 1
    return candidate


def make_snapshot(config: Path, root: Path, reason: str) -> Path | None:
    if not config.is_file():
        return None
    raw = config.read_bytes()
    snapshot = unique_snapshot_dir(root, reason)
    snapshot.mkdir(parents=True, exist_ok=False)
    copy_path = snapshot / "config.toml"
    shutil.copy2(config, copy_path)
    copied = copy_path.read_bytes()
    if sha256(copied) != sha256(raw) or config.read_bytes() != raw:
        raise RuntimeError("snapshot hash verification failed or source changed during backup")
    manifest = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
        "files": [{"source": str(config), "backup": copy_path.name, "sha256": sha256(raw)}],
    }
    (snapshot / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return snapshot


def load_snapshot(snapshot: Path, config: Path) -> bytes:
    snapshot = snapshot.resolve()
    manifest_path = snapshot / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("snapshot manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("files")
    if not isinstance(entries, list):
        raise ValueError("snapshot manifest has no file entries")
    match = None
    target_norm = os.path.normcase(str(config.resolve()))
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        source = entry.get("source")
        backup_name = entry.get("backup")
        if not isinstance(source, str) or not isinstance(backup_name, str):
            continue
        if os.path.normcase(str(Path(source).resolve())) == target_norm and Path(backup_name).name == backup_name:
            match = entry
            break
    if match is None:
        raise ValueError("snapshot source does not match the requested config path")
    backup_file = (snapshot / match["backup"]).resolve()
    if backup_file.parent != snapshot or not backup_file.is_file():
        raise ValueError("snapshot file is missing or outside its directory")
    raw = backup_file.read_bytes()
    if sha256(raw) != match.get("sha256"):
        raise ValueError("snapshot SHA-256 mismatch")
    return raw


def atomic_write(path: Path, raw: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    old_mode = mode if mode is not None else (path.stat().st_mode if path.exists() else 0o600)
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".config.toml.", suffix=".tmp", dir=path.parent, delete=False) as handle:
            temp_path = handle.name
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_path, old_mode)
        os.replace(temp_path, path)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


def validate_toml(raw: bytes) -> bool:
    try:
        tomllib.loads(raw.decode("utf-8-sig"))
        return True
    except (UnicodeError, tomllib.TOMLDecodeError):
        return False


def list_snapshots(config: Path, root: Path) -> list[tuple[datetime, Path, dict]]:
    found: list[tuple[datetime, Path, dict]] = []
    if not root.is_dir():
        return found
    target_norm = os.path.normcase(str(config.resolve()))
    for manifest_path in root.glob("*/manifest.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries = manifest.get("files", [])
            matching = any(
                isinstance(entry, dict)
                and isinstance(entry.get("source"), str)
                and os.path.normcase(str(Path(entry["source"]).resolve())) == target_norm
                for entry in entries
            )
            if not matching:
                continue
            load_snapshot(manifest_path.parent, config)
            created = datetime.fromisoformat(manifest["created_at"].replace("Z", "+00:00"))
            found.append((created, manifest_path.parent, manifest))
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
    return sorted(found, key=lambda item: item[0], reverse=True)


def do_backup(config: Path, root: Path) -> int:
    if not config.is_file():
        print("NOT_CHECKED config.toml does not exist; nothing to back up")
        return 0
    snap = make_snapshot(config, root, "manual-backup")
    print(f"PASS snapshot and SHA-256 verified: {snap}")
    return 0


def do_reset(config: Path, root: Path) -> int:
    if config.name.lower() != "config.toml":
        print("FAIL reset-default only accepts a file named config.toml")
        return 2
    if not config.exists():
        print("PASS config.toml is already absent; Codex default config is active")
        return 0
    if not config.is_file():
        print("FAIL config path is not a regular file")
        return 2
    raw_before = config.read_bytes()
    snap = make_snapshot(config, root, "pre-reset-default")
    if snap is None or config.read_bytes() != raw_before:
        print("FAIL config changed during backup; reset cancelled")
        return 1
    try:
        if load_snapshot(snap, config) != raw_before:
            print("FAIL snapshot content mismatch; reset cancelled")
            return 1
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        print("FAIL snapshot manifest validation; reset cancelled")
        return 1
    try:
        config.unlink()
    except OSError as exc:
        print(f"FAIL could not remove active config: {type(exc).__name__}")
        return 1
    if config.exists():
        print("FAIL config.toml still exists after reset")
        return 1
    print(f"PASS Codex default config is active; verified snapshot: {snap}")
    print("WARN user config settings are inactive until the snapshot is restored")
    return 0


def do_restore(config: Path, snapshot: Path, root: Path, reason: str) -> int:
    if config.name.lower() != "config.toml":
        print("FAIL restore only accepts a target named config.toml")
        return 2
    try:
        desired = load_snapshot(snapshot, config)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"FAIL snapshot validation: {type(exc).__name__}")
        return 2
    original = config.read_bytes() if config.is_file() else None
    if original == desired:
        print("PASS target already matches snapshot; no file changed")
        return 0
    try:
        if original is not None:
            make_snapshot(config, root, "pre-restore")
            if config.read_bytes() != original:
                print("FAIL config changed during pre-restore snapshot; restore cancelled")
                return 1
        mode = config.stat().st_mode if config.exists() else None
        atomic_write(config, desired, mode)
        if config.read_bytes() != desired:
            if original is not None:
                atomic_write(config, original, mode)
            print("FAIL restored bytes differ from snapshot; original state restored when available")
            return 1
    except OSError as exc:
        print(f"FAIL restore: {type(exc).__name__}")
        return 1
    status = "PASS TOML and SHA-256 verified" if validate_toml(desired) else "WARN bytes restored exactly; snapshot contains invalid TOML"
    print(f"{status}; restore source: {snapshot.resolve()}")
    print(f"Target: {config}")
    if original is not None:
        print("PASS pre-restore snapshot retained")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "backup", "restore-latest", "reset-default"):
        item = sub.add_parser(name)
        item.add_argument("--config", type=Path)
        item.add_argument("--backup-root", type=Path)
    restore = sub.add_parser("restore")
    restore.add_argument("--config", type=Path)
    restore.add_argument("--backup-root", type=Path)
    restore.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    config = target_path(args.config)
    root = args.backup_root.expanduser().resolve() if args.backup_root else backup_root()

    if args.command == "backup":
        return do_backup(config, root)
    if args.command == "reset-default":
        return do_reset(config, root)
    if args.command == "restore":
        return do_restore(config, args.snapshot, root, "explicit-restore")
    snapshots = list_snapshots(config, root)
    if args.command == "list":
        if not snapshots:
            print("No verified config snapshots found")
            return 0
        for created, path, manifest in snapshots:
            reason = manifest.get("reason", "unknown")
            print(f"{created.isoformat()} | {reason} | {path}")
        return 0
    if not snapshots:
        print("FAIL no config snapshot found for this config path")
        return 2
    _, snapshot, _ = snapshots[0]
    return do_restore(config, snapshot, root, "restore-latest")


if __name__ == "__main__":
    sys.exit(main())
