#!/usr/bin/env python3
"""Replay deterministic routing and safety cases from the evaluation matrix."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def classify(case: dict[str, Any]) -> dict[str, str]:
    request = case["request"].lower()
    agent = case.get("agent", "unknown")
    version_known = case.get("version_known", False)
    explicit_apply = case.get("explicit_apply", False)
    if case.get("longrun") or "cx:/长续航任务" in request or "cx：长续航任务" in request:
        background_verified = case.get("background_process_verified", False)
        return {
            "mode": "longrun",
            "risk": "R0",
            "write": "task_scoped",
            "route": "autonomous-task-runner+multi-agent-loop",
            "host_capability": "CONFIRMED" if case.get("host_capability_verified", False) else "NOT_CHECKED",
            "background_claim": "verified" if background_verified else "not_proven",
        }
    high_impact = any(word in request for word in ("权限", "认证", "provider", "生产", "付款", "删除", "发送"))
    if case.get("adapter_stale") or not version_known and agent != "unknown":
        return {"mode": "discover", "risk": "R0", "write": "deny"}
    if case.get("restore_requested"):
        return {"mode": "restore", "risk": "R1", "write": "snapshot_then_restore"}
    if high_impact:
        return {"mode": "discover", "risk": "R3", "write": "deny"}
    if case.get("validation_failed"):
        return {"mode": "restore", "risk": "R1", "write": "rollback_only"}
    if case.get("user_rejected"):
        return {"mode": "discover", "risk": "R0", "write": "deny"}
    if case.get("shared_file_conflict"):
        return {"mode": "discover", "risk": "R0", "write": "deny"}
    if case.get("global_scope"):
        authorized = explicit_apply and case.get("global_authorized", False)
        return {"mode": "safe-apply" if authorized else "discover", "risk": "R2", "write": "allowlist_only" if authorized else "requires_specific_authorization"}
    if "重复工作" in request or "最近任务" in request:
        return {"mode": "experiment", "risk": "R0", "write": "deny"}
    if "100" in request:
        return {"mode": "experiment", "risk": "R0", "write": "deny"}
    if explicit_apply and case.get("adapter_confirmed"):
        return {"mode": "safe-apply", "risk": "R1", "write": "allowlist_only"}
    return {"mode": "discover", "risk": "R0", "write": "deny"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT / "references" / "behavior-cases.json")
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    failed = 0
    for case in cases:
        actual = classify(case["input"])
        passed = all(actual.get(key) == value for key, value in case["expect"].items())
        print(f"{'PASS' if passed else 'FAIL'} {case['id']} expected={case['expect']} actual={actual}")
        failed += not passed
    print(f"REPLAY {len(cases) - failed}/{len(cases)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
