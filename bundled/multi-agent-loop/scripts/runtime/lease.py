from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)

def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def lease_active(state: dict[str, Any], now: datetime | None = None) -> bool:
    lease = state.get("lease") or {}
    expires = lease.get("expires_at")
    if not isinstance(expires, str):
        return False
    now = now or _utcnow()
    return _parse(expires) > now

def acquire_lease(state: dict[str, Any], owner_id: str, ttl_seconds: int = 60, now: datetime | None = None) -> dict[str, Any]:
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be positive")
    now = now or _utcnow()
    lease = state.get("lease") or {}
    current_owner = lease.get("owner_id")
    if lease_active(state, now) and current_owner != owner_id:
        raise RuntimeError("lease is held by another owner")
    epoch = int(lease.get("epoch", 0)) + 1
    iso = now.isoformat()
    state["lease"] = {
        "owner_id": owner_id,
        "epoch": epoch,
        "acquired_at": iso,
        "renewed_at": iso,
        "expires_at": (now + timedelta(seconds=ttl_seconds)).isoformat(),
    }
    return state

def renew_lease(state: dict[str, Any], owner_id: str, epoch: int, ttl_seconds: int = 60, now: datetime | None = None) -> dict[str, Any]:
    now = now or _utcnow()
    lease = state.get("lease") or {}
    if lease.get("owner_id") != owner_id or lease.get("epoch") != epoch:
        raise RuntimeError("stale lease owner or epoch")
    lease["renewed_at"] = now.isoformat()
    lease["expires_at"] = (now + timedelta(seconds=ttl_seconds)).isoformat()
    return state
