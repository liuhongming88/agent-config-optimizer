from __future__ import annotations

from pathlib import Path
from typing import Callable, TypeVar

from .run_state import atomic_write_state, load_state, state_lock

T = TypeVar("T")

ALLOWED = {
    "discover": {"decide"},
    "decide": {"preview"},
    "preview": {"backup"},
    "backup": {"apply"},
    "apply": {"verify"},
    "verify": {"commit", "rollback"},
    "commit": {"record"},
    "rollback": {"record"},
    "record": {"reuse_or_retire"},
    "reuse_or_retire": set(),
}

def transition(current: str, target: str, *, snapshot_ref: str | None = None, verified: bool | None = None) -> str:
    if current not in ALLOWED or target not in ALLOWED[current]:
        raise RuntimeError(f"invalid transaction transition: {current} -> {target}")
    if current == "backup" and target == "apply" and not snapshot_ref:
        raise RuntimeError("snapshot_ref is required before apply")
    if current == "verify" and target == "commit" and verified is not True:
        raise RuntimeError("commit requires verified=True")
    if current == "verify" and target == "rollback" and verified is not False:
        raise RuntimeError("rollback requires verified=False")
    return target

def record_external_effect(state: dict, key: str, kind: str, status: str) -> bool:
    effects = state.setdefault("external_effects", [])
    if any(item.get("idempotency_key") == key for item in effects):
        return False
    if status not in {"started", "committed", "uncertain", "failed"}:
        raise ValueError("unsupported external effect status")
    effects.append({"idempotency_key": key, "kind": kind, "status": status})
    return True


def execute_guarded_effect(
    state_path: Path,
    key: str,
    kind: str,
    action: Callable[[str], T],
) -> tuple[bool, T | None]:
    """Persist a claim before an action and commit after success.

    A crash after the claim is deliberately treated as uncertain and never
    replayed automatically. The callback receives the idempotency key so a
    remote service can enforce its own idempotency contract where available.
    """
    with state_lock(state_path):
        state = load_state(state_path)
        effects = state.setdefault("external_effects", [])
        existing = next((item for item in effects if item.get("idempotency_key") == key), None)
        if existing:
            if existing.get("status") == "committed":
                return False, None
            raise RuntimeError(f"effect {key} is {existing.get('status')}; reconciliation required")
        effects.append({"idempotency_key": key, "kind": kind, "status": "started"})
        state["revision"] = int(state.get("revision", 0)) + 1
        atomic_write_state(state_path, state)

    try:
        result = action(key)
    except BaseException:
        with state_lock(state_path):
            state = load_state(state_path)
            effect = next(item for item in state["external_effects"] if item.get("idempotency_key") == key)
            effect["status"] = "uncertain"
            state["revision"] = int(state.get("revision", 0)) + 1
            atomic_write_state(state_path, state)
        raise

    with state_lock(state_path):
        state = load_state(state_path)
        effect = next(item for item in state["external_effects"] if item.get("idempotency_key") == key)
        if effect.get("status") != "started":
            raise RuntimeError(f"effect {key} changed during execution; reconciliation required")
        effect["status"] = "committed"
        state["revision"] = int(state.get("revision", 0)) + 1
        atomic_write_state(state_path, state)
    return True, result
