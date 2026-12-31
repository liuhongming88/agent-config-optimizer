from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any
from .lease import acquire_lease

def failure_fingerprint(message: str) -> str:
    normalized = " ".join(message.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]

def register_failure(state: dict[str, Any], message: str) -> dict[str, Any]:
    fingerprint = failure_fingerprint(message)
    failure = state.setdefault("failure", {})
    if failure.get("fingerprint") == fingerprint:
        failure["same_cause_count"] = int(failure.get("same_cause_count", 0)) + 1
    else:
        failure["fingerprint"] = fingerprint
        failure["same_cause_count"] = 1
    failure["last_error"] = message
    if failure["same_cause_count"] >= 2:
        current = str(state.get("strategy_id") or "strategy-1")
        try:
            number = int(current.rsplit("-", 1)[1]) + 1
        except Exception:
            number = 2
        state["strategy_id"] = f"strategy-{number}"
        state["stop_reason"] = "same-cause-failure-strategy-switch"
    return state

def should_stop(state: dict[str, Any], now: datetime | None = None) -> str | None:
    now = now or datetime.now(timezone.utc)
    budget = state.get("budget") or {}
    deadline = budget.get("deadline") or state.get("deadline")
    if isinstance(deadline, str):
        when = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        if when <= now:
            return "deadline_exceeded"
    if int((state.get("progress") or {}).get("no_progress_cycles", 0)) >= int(budget.get("max_no_progress_cycles", 3)):
        return "no_progress_circuit_open"
    if int(budget.get("current_round", 0)) >= int(budget.get("max_rounds", 30)):
        return "round_budget_exhausted"
    return None

def claim_run(state: dict[str, Any], owner_id: str, ttl_seconds: int = 60, now: datetime | None = None) -> dict[str, Any]:
    return acquire_lease(state, owner_id, ttl_seconds, now)
