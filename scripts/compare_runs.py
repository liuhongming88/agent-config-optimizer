#!/usr/bin/env python3
"""比较同条件的 JSON 观测记录，不把不充分数据判为有效改善。"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def load(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("record root must be an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        before, after = load(args.baseline), load(args.after)
        for key in ("metric", "unit", "environment", "workload"):
            if before.get(key) != after.get(key):
                print(f"FAIL mismatched {key}")
                return 2
        if before.get("improve_when", "lower") != after.get("improve_when", "lower"):
            print("FAIL mismatched improve_when")
            return 2
        b, a = float(before["value"]), float(after["value"])
        noise = float(before.get("noise", 0))
        material_change = float(before["material_change"])
        samples = min(int(before.get("samples", 0)), int(after.get("samples", 0)))
        direction = before.get("improve_when", "lower")
        if direction not in ("lower", "higher"):
            raise ValueError("improve_when must be 'lower' or 'higher'")
        if not all(math.isfinite(x) for x in (b, a, noise, material_change)) or noise < 0 or material_change < 0:
            raise ValueError("values must be finite; noise and material_change must be non-negative")
        if b <= 0 and direction == "lower" or b < 0 and direction == "higher":
            print("NOT_CHECKED baseline must be positive for ratio comparison")
            return 2
        delta = b - a if direction == "lower" else a - b
        pct = delta / abs(b) * 100
        ratio = (b / a if a > 0 else math.inf) if direction == "lower" else a / b
        print(f"Metric: {before['metric']} ({before['unit']})")
        ratio_label = f"{ratio:.2f}x" if math.isfinite(ratio) else "infinite ratio"
        print(f"Baseline: {b:g}; after: {a:g}; improvement: {pct:.2f}% ({ratio_label})")
        print(f"Samples per run (minimum): {samples}; baseline noise: {noise:g}")
        if before.get("guardrails_passed") is not True or after.get("guardrails_passed") is not True:
            print("FAIL guardrails are not explicitly passed in both records")
            return 1
        if samples < int(before.get("min_samples", 1)) or samples < int(after.get("min_samples", 1)):
            print("NOT_CHECKED sample count below declared minimum")
            return 2
        if delta <= max(2 * noise, material_change):
            print("WARN improvement does not exceed both the noise threshold and registered material change")
            return 1
        if ratio > 10 and not (before.get("anomaly_reviewed") is True and after.get("anomaly_reviewed") is True):
            print("NOT_CHECKED improvement exceeds 10x; anomaly review is required in both records")
            return 2
        if ratio > 100 and not (before.get("independent_review") is True and after.get("independent_review") is True):
            print("NOT_CHECKED improvement exceeds 100x; independent review is required in both records")
            return 2
        print("PASS measured improvement exceeds noise and 5%; guardrails passed")
        return 0
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"FAIL invalid run record: {type(exc).__name__}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
