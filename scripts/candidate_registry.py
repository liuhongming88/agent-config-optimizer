#!/usr/bin/env python3
"""Manage reusable workflow candidates with evidence and lifecycle gates."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

STATES = ("captured", "normalized", "analyzed", "templated", "experimenting", "adopted", "quarantined", "retired")
ALLOWED = {
    "captured": {"normalized", "quarantined", "retired"},
    "normalized": {"analyzed", "quarantined", "retired"},
    "analyzed": {"templated", "quarantined", "retired"},
    "templated": {"experimenting", "quarantined", "retired"},
    "experimenting": {"experimenting", "adopted", "quarantined", "retired"},
    "adopted": {"experimenting", "quarantined", "retired"},
    "quarantined": {"normalized", "retired"},
    "retired": set(),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"FAIL candidate file: {type(exc).__name__}") from exc
    if not isinstance(data, dict) or data.get("state") not in STATES or not isinstance(data.get("events"), list):
        raise SystemExit("FAIL candidate record structure")
    return data


def write_new(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def load_measurement(path: Path) -> tuple[dict, str]:
    try:
        raw = path.read_bytes()
        record = json.loads(raw.decode("utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"FAIL measurement record: {type(exc).__name__}") from exc
    required = ("kind", "task_fingerprint", "environment", "metric", "unit", "scope", "samples", "median", "acceptance_rate", "false_triggers", "improve_when")
    if not isinstance(record, dict) or any(key not in record for key in required):
        raise SystemExit("FAIL measurement record is missing required fields")
    if record["kind"] not in {"baseline", "after"}:
        raise SystemExit("FAIL measurement record kind must be baseline or after")
    if not isinstance(record["samples"], int) or isinstance(record["samples"], bool) or record["samples"] < 2:
        raise SystemExit("FAIL measurement record requires at least 2 samples")
    for key in ("task_fingerprint", "environment", "metric", "unit", "scope"):
        if not isinstance(record[key], str) or not record[key].strip():
            raise SystemExit(f"FAIL measurement {key} must be a non-empty string")
    for key in ("median", "acceptance_rate"):
        if not isinstance(record[key], (int, float)) or isinstance(record[key], bool) or not math.isfinite(record[key]):
            raise SystemExit(f"FAIL measurement {key} must be finite numeric data")
    if record["median"] < 0:
        raise SystemExit("FAIL measurement median must be nonnegative")
    if not 0 <= record["acceptance_rate"] <= 1:
        raise SystemExit("FAIL measurement acceptance_rate must be between 0 and 1")
    if record["improve_when"] not in {"lower", "higher"}:
        raise SystemExit("FAIL measurement improve_when must be lower or higher")
    if not isinstance(record["false_triggers"], int) or isinstance(record["false_triggers"], bool) or record["false_triggers"] < 0:
        raise SystemExit("FAIL measurement false_triggers must be a nonnegative integer")
    return record, hashlib.sha256(raw).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--path", type=Path, required=True)
    create.add_argument("--candidate-id", required=True)
    create.add_argument("--task-fingerprint", required=True)
    create.add_argument("--scope", required=True)
    create.add_argument("--description", required=True)
    change = sub.add_parser("transition")
    change.add_argument("--path", type=Path, required=True)
    change.add_argument("--to", choices=STATES, required=True)
    change.add_argument("--evidence", required=True)
    change.add_argument("--maintenance-cost", type=float)
    change.add_argument("--review-date")
    change.add_argument("--baseline-record", type=Path)
    change.add_argument("--after-record", type=Path)
    args = parser.parse_args()
    if args.command == "create":
        write_new(args.path, {
            "schema_version": 1, "candidate_id": args.candidate_id,
            "task_fingerprint": args.task_fingerprint, "scope": args.scope,
            "description": args.description, "state": "captured",
            "metrics": {"samples": 0, "benefit": None, "false_triggers": 0, "maintenance_cost": None},
            "review_date": None, "events": [{"state": "captured", "evidence": "candidate created", "at": now()}],
        })
        print("PASS candidate created")
        return 0
    data = read(args.path)
    current = data["state"]
    if args.to not in ALLOWED[current]:
        raise SystemExit(f"FAIL invalid candidate transition: {current} -> {args.to}")
    if args.to == "adopted":
        if not args.baseline_record or not args.after_record or args.maintenance_cost is None or not args.review_date:
            raise SystemExit("FAIL adoption requires baseline and after measurement records, maintenance cost, and review date")
        baseline, baseline_hash = load_measurement(args.baseline_record)
        after, after_hash = load_measurement(args.after_record)
        if baseline["kind"] != "baseline" or after["kind"] != "after":
            raise SystemExit("FAIL adoption requires one baseline record and one after record")
        compare_fields = ("task_fingerprint", "environment", "metric", "unit", "scope")
        if any(baseline[key] != after[key] for key in compare_fields):
            raise SystemExit("FAIL baseline and after records must match task, environment, metric, unit, and scope")
        if baseline["task_fingerprint"] != data["task_fingerprint"] or baseline["scope"] != data["scope"]:
            raise SystemExit("FAIL measurement records do not match candidate task fingerprint and scope")
        if baseline["false_triggers"] + after["false_triggers"] != 0:
            raise SystemExit("FAIL adoption requires zero false triggers in both measurement records")
        if after["acceptance_rate"] < baseline["acceptance_rate"]:
            raise SystemExit("FAIL after acceptance rate regressed")
        if baseline["improve_when"] != after["improve_when"]:
            raise SystemExit("FAIL baseline and after improvement directions differ")
        direction = baseline["improve_when"]
        benefit = baseline["median"] - after["median"] if direction == "lower" else after["median"] - baseline["median"]
        if benefit <= 0 or not math.isfinite(benefit) or not math.isfinite(args.maintenance_cost) or args.maintenance_cost < 0:
            raise SystemExit("FAIL adoption requires positive measured benefit and nonnegative finite maintenance cost")
        args.samples = min(baseline["samples"], after["samples"])
        args.benefit = benefit
        args.false_triggers = 0
        data["measurement_evidence"] = {
            "baseline": {"file": args.baseline_record.name, "sha256": baseline_hash},
            "after": {"file": args.after_record.name, "sha256": after_hash},
            "direction": direction,
        }
    else:
        args.samples, args.benefit, args.false_triggers = 0, None, 0
    data["state"] = args.to
    data["metrics"] = {"samples": args.samples, "benefit": args.benefit, "false_triggers": args.false_triggers, "maintenance_cost": args.maintenance_cost}
    data["review_date"] = args.review_date
    data["events"].append({"state": args.to, "evidence": args.evidence[:1000], "at": now()})
    temporary = args.path.with_suffix(args.path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.path)
    print(f"PASS candidate transition: {current} -> {args.to}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
