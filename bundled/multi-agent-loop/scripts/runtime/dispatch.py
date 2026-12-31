from __future__ import annotations

from typing import Any


def acceptance_passed(state: dict[str, Any], acceptance_id: str) -> bool:
    checks = state.get("acceptance", [])
    for check in checks:
        if not isinstance(check, dict) or check.get("id") != acceptance_id:
            continue
        evidence = check.get("evidence")
        return check.get("status") == "passed" and isinstance(evidence, (str, dict)) and bool(evidence)
    return False


def dispatchable_workers(state: dict[str, Any]) -> list[str]:
    """Return workers ready to run after dependency acceptance has been proven."""
    workers = state.get("workers", [])
    by_id = {item.get("id"): item for item in workers if isinstance(item, dict) and isinstance(item.get("id"), str)}
    ready: list[str] = []
    for worker in workers:
        if not isinstance(worker, dict) or worker.get("status") in {"blocked", "failed", "running"}:
            continue
        dependencies = worker.get("dependencies", [])
        if not isinstance(dependencies, list) or any(
            dep not in by_id or not worker_is_complete(state, by_id[dep]) for dep in dependencies
        ):
            continue
        if worker_is_complete(state, worker):
            continue
        ready.append(worker["id"])
    return ready


def worker_is_complete(state: dict[str, Any], worker: dict[str, Any]) -> bool:
    if worker.get("status") != "done":
        return False
    required = worker.get("acceptance", [])
    return isinstance(required, list) and bool(required) and all(
        isinstance(item, str) and acceptance_passed(state, item) for item in required
    )


def resume_position(state: dict[str, Any]) -> dict[str, Any]:
    ready = dispatchable_workers(state)
    pending = [worker.get("id") for worker in state.get("workers", []) if isinstance(worker, dict) and not worker_is_complete(state, worker) and worker.get("status") != "blocked"]
    blocked = [worker for worker in pending if worker not in ready]
    return {"ready_workers": ready, "blocked_workers": blocked, "resume_from": ready[0] if ready else None}


def dispatch_snapshot(state: dict[str, Any]) -> dict[str, Any]:
    position = resume_position(state)
    by_id = {item.get("id"): item for item in state.get("workers", []) if isinstance(item, dict)}
    return {
        **position,
        "queue": [
            {
                "worker_id": worker_id,
                "goal": by_id[worker_id].get("goal"),
                "scope": by_id[worker_id].get("scope"),
                "acceptance": by_id[worker_id].get("acceptance", []),
                "evidence": by_id[worker_id].get("evidence", []),
                "dependencies": by_id[worker_id].get("dependencies", []),
            }
            for worker_id in position["ready_workers"]
        ],
        "dispatch_status": "ready" if position["ready_workers"] else "no_worker_ready",
        "host_dispatch": "requires_native_host_worker_api",
    }
