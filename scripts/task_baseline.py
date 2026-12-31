#!/usr/bin/env python3
"""Summarize repeated task measurements without claiming unmeasured speedups."""
from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

REQUIRED = ("task_id", "task_fingerprint", "environment", "metric", "unit", "value", "acceptance_passed", "scope", "improve_when", "false_triggers")


def reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number {value} is not allowed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--kind", choices=("baseline", "after"), default="baseline")
    args = parser.parse_args()
    try:
        rows = [json.loads(path.read_text(encoding="utf-8"), parse_constant=reject_constant) for path in args.records]
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"FAIL measurement input: {type(exc).__name__}") from exc
    errors = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"record {index} must be an object")
            continue
        errors.extend(f"record {index} missing {key}" for key in REQUIRED if key not in row)
        for key in ("task_id", "task_fingerprint", "environment", "metric", "unit", "scope"):
            if key in row and (not isinstance(row[key], str) or not row[key].strip()):
                errors.append(f"record {index} {key} must be a non-empty string")
        if "value" in row and (not isinstance(row["value"], (int, float)) or isinstance(row["value"], bool) or not math.isfinite(row["value"]) or row["value"] < 0):
            errors.append(f"record {index} value must be a nonnegative number")
        if "acceptance_passed" in row and not isinstance(row["acceptance_passed"], bool):
            errors.append(f"record {index} acceptance_passed must be a boolean")
        if "improve_when" in row and row["improve_when"] not in {"lower", "higher"}:
            errors.append(f"record {index} improve_when must be lower or higher")
        if "false_triggers" in row and (not isinstance(row["false_triggers"], int) or isinstance(row["false_triggers"], bool) or row["false_triggers"] < 0):
            errors.append(f"record {index} false_triggers must be a nonnegative integer")
    if errors:
        raise SystemExit("FAIL " + "; ".join(errors))
    keys = {(row["task_fingerprint"], row["environment"], row["metric"], row["unit"], row["scope"], row["improve_when"]) for row in rows}
    if len(keys) != 1:
        raise SystemExit("FAIL baseline records must use the same task, environment, metric, unit, and scope")
    values = [row["value"] for row in rows]
    passed = sum(row["acceptance_passed"] is True for row in rows)
    result = {
        "schema_version": 1, "label": args.label, "kind": args.kind,
        "task_fingerprint": rows[0]["task_fingerprint"], "environment": rows[0]["environment"],
        "metric": rows[0]["metric"], "unit": rows[0]["unit"], "scope": rows[0]["scope"],
        "improve_when": rows[0]["improve_when"],
        "samples": len(rows), "acceptance_passed": passed,
        "acceptance_rate": passed / len(rows), "median": statistics.median(values),
        "min": min(values), "max": max(values), "values": values,
        "false_triggers": sum(row["false_triggers"] for row in rows),
        "claims": {"speedup": None, "status": "baseline_only"},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(f"PASS baseline recorded samples={len(rows)} median={result['median']} {result['unit']} acceptance={passed}/{len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
