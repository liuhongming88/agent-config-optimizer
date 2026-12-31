from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .checkpoint import assert_workspace_unchanged, load_checkpoint
from .dispatch import resume_position
from .lease import acquire_lease, lease_active


def committed_effect_keys(state: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for item in state.get("external_effects", []):
        if (
            isinstance(item, dict)
            and item.get("status") == "committed"
            and isinstance(item.get("idempotency_key"), str)
        ):
            result.add(item["idempotency_key"])
    return result


def first_incomplete_worker(state: dict[str, Any]) -> str | None:
    for worker in state.get("workers", []):
        if isinstance(worker, dict) and worker.get("status") != "done":
            worker_id = worker.get("id")
            if isinstance(worker_id, str) and worker_id:
                return worker_id
    return None


def build_resume_plan(
    state: dict[str, Any],
    *,
    owner_id: str,
    checkpoint_path: Path,
    workspace_paths: list[Path],
    now: datetime,
    ttl_seconds: int = 60,
    old_owner_alive: bool = False,
) -> dict[str, Any]:
    if old_owner_alive:
        state["status"] = "recovery_required"
        state["stop_reason"] = "previous-owner-still-alive"
        return {
            "status": "recovery_required",
            "reason": state["stop_reason"],
            "resume_from": None,
            "skip_effect_keys": sorted(committed_effect_keys(state)),
        }

    if lease_active(state, now):
        raise RuntimeError("active lease prevents takeover")

    checkpoint = load_checkpoint(checkpoint_path)
    expected = checkpoint.get("workspace_fingerprint")
    if not isinstance(expected, str) or not expected:
        raise RuntimeError("checkpoint missing workspace_fingerprint")
    assert_workspace_unchanged(expected, workspace_paths)

    acquire_lease(state, owner_id, ttl_seconds=ttl_seconds, now=now)
    state["resume_count"] = int(state.get("resume_count", 0)) + 1
    state["status"] = "running"
    state["stop_reason"] = None
    state["checkpoint"] = checkpoint
    state["acceptance"] = checkpoint.get("acceptance_snapshot", state.get("acceptance", []))
    position = resume_position(state)

    return {
        "status": "running",
        "lease_epoch": state["lease"]["epoch"],
        **position,
        "skip_effect_keys": sorted(committed_effect_keys(state)),
        "checkpoint_id": checkpoint.get("id"),
    }
