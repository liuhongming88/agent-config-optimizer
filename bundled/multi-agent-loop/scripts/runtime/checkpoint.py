from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any
from .run_state import atomic_write_state

def workspace_fingerprint(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: str(item).lower()):
        digest.update(str(path).encode("utf-8"))
        if not path.exists():
            digest.update(b"<missing>")
            continue
        if path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()

def save_checkpoint(directory: Path, checkpoint: dict[str, Any]) -> Path:
    checkpoint_id = checkpoint.get("id")
    if not isinstance(checkpoint_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", checkpoint_id) or checkpoint_id in {".", ".."}:
        raise ValueError("checkpoint.id must be a safe filename component")
    path = directory / f"{checkpoint_id}.json"
    if path.exists():
        raise FileExistsError(f"checkpoint already exists: {checkpoint_id}")
    payload = {key: value for key, value in checkpoint.items() if key != "checkpoint_sha256"}
    payload["checkpoint_sha256"] = hashlib.sha256(_canonical(payload)).hexdigest()
    atomic_write_state(path, payload)
    return path

def load_checkpoint(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("checkpoint must be an object")
    expected = data.get("checkpoint_sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise ValueError("checkpoint integrity digest is missing")
    payload = {key: value for key, value in data.items() if key != "checkpoint_sha256"}
    actual = hashlib.sha256(_canonical(payload)).hexdigest()
    if actual != expected:
        raise ValueError("checkpoint integrity check failed")
    return data


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def assert_workspace_unchanged(expected: str, paths: list[Path]) -> None:
    if workspace_fingerprint(paths) != expected:
        raise RuntimeError("workspace fingerprint changed")
