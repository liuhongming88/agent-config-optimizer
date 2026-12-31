#!/usr/bin/env python3
"""只读检查一次运行状态快照的新鲜度，不管理进程或执行恢复。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import sys
from pathlib import Path

from validate_state import validate


def parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def inspect(
    data: dict,
    now: datetime,
    heartbeat_stale_seconds: int = 300,
    progress_stale_seconds: int = 1800,
    allowed_clock_skew_seconds: int = 60,
) -> dict[str, object]:
    now = now.astimezone(timezone.utc)
    heartbeat = parse_timestamp(data["heartbeat_at"])
    last_progress = parse_timestamp(data["last_progress_at"])
    updated = parse_timestamp(data["updated_at"])
    deadline = parse_timestamp(data["deadline"])
    heartbeat_age = (now - heartbeat).total_seconds()
    progress_age = (now - last_progress).total_seconds()
    deadline_remaining = (deadline - now).total_seconds()
    findings: list[str] = []
    future_timestamps = [
        key for key, value in (
            ("heartbeat_at", heartbeat),
            ("last_progress_at", last_progress),
            ("updated_at", updated),
        )
        if (value - now).total_seconds() > allowed_clock_skew_seconds
    ]

    run_status = data["status"]
    if future_timestamps:
        verdict = "CLOCK_SKEW"
        findings.append("future_timestamp:" + ",".join(future_timestamps))
    elif run_status != "running":
        verdict = "NOT_ACTIVE"
        findings.append("run_status:" + str(run_status))
    else:
        if deadline_remaining <= 0:
            findings.append("deadline_exceeded")
        if heartbeat_age > heartbeat_stale_seconds:
            findings.append("heartbeat_stale")
        if progress_age > progress_stale_seconds:
            findings.append("progress_stale")
        if "deadline_exceeded" in findings:
            verdict = "DEADLINE_EXCEEDED"
        elif "heartbeat_stale" in findings:
            verdict = "STALE_HEARTBEAT"
        elif "progress_stale" in findings:
            verdict = "NO_PROGRESS"
        else:
            verdict = "STATE_FRESH"
            findings.append("timestamps_within_configured_thresholds")

    return {
        "verdict": verdict,
        "run_id": data["run_id"],
        "state_status": run_status,
        "state_revision": data["revision"],
        "plan_sha256": data["plan_sha256"],
        "observed_at": now.isoformat().replace("+00:00", "Z"),
        "heartbeat_age_seconds": round(heartbeat_age, 3),
        "last_progress_age_seconds": round(progress_age, 3),
        "deadline_remaining_seconds": round(deadline_remaining, 3),
        "thresholds_seconds": {
            "heartbeat_stale": heartbeat_stale_seconds,
            "progress_stale": progress_stale_seconds,
            "allowed_clock_skew": allowed_clock_skew_seconds,
        },
        "findings": findings,
        "evidence_quality": "state_claim_only",
        "process_alive": "NOT_CHECKED",
        "agent_responsive": "NOT_CHECKED",
        "background_continuity": "NOT_CHECKED",
        "resume_capability": "NOT_CHECKED",
        "limitations": [
            "This is a read-only assessment of one state-file snapshot.",
            "Fresh timestamps do not prove that an Agent process is alive or making real progress.",
            "This tool does not schedule, restart, resume, stop, or modify a task.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--now", help="ISO-8601 time override for deterministic tests")
    parser.add_argument("--heartbeat-stale-seconds", type=int, default=300)
    parser.add_argument("--progress-stale-seconds", type=int, default=1800)
    parser.add_argument("--allowed-clock-skew-seconds", type=int, default=60)
    args = parser.parse_args()
    thresholds = (
        args.heartbeat_stale_seconds,
        args.progress_stale_seconds,
        args.allowed_clock_skew_seconds,
    )
    if any(value < 0 for value in thresholds):
        print(json.dumps({"error": "thresholds must be non-negative integers"}))
        return 2
    try:
        raw = args.state.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": f"cannot read state: {type(exc).__name__}"}))
        return 2
    errors = validate(data)
    if errors:
        print(json.dumps({"error": "invalid state", "details": errors}, ensure_ascii=False))
        return 1
    try:
        now = parse_timestamp(args.now) if args.now else datetime.now(timezone.utc)
        report = inspect(
            data,
            now,
            args.heartbeat_stale_seconds,
            args.progress_stale_seconds,
            args.allowed_clock_skew_seconds,
        )
    except (TypeError, ValueError) as exc:
        print(json.dumps({"error": f"cannot inspect timestamps: {type(exc).__name__}"}))
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
