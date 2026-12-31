#!/usr/bin/env python3
"""校验 multi-agent-loop 的可恢复运行状态文件。"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import re
import sys
from pathlib import Path

RUN_STATUSES = {
    "pending", "running", "paused", "blocked", "completed", "expired",
    "rolled_back", "recovery_required",
}
WORKER_STATUSES = {"pending", "running", "done", "blocked", "failed", "not_checked"}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

def _timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None

def validate(data: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["state must be a JSON object"]

    schema_version = data.get("schema_version")
    if schema_version not in {1, 2} or isinstance(schema_version, bool):
        errors.append("schema_version must equal 1 or 2")

    if not isinstance(data.get("run_id"), str) or not data["run_id"].strip():
        errors.append("run_id must be a non-empty string")
    if not isinstance(data.get("plan_sha256"), str) or not SHA256_RE.fullmatch(data["plan_sha256"]):
        errors.append("plan_sha256 must be a 64-character hexadecimal digest")
    if data.get("status") not in RUN_STATUSES:
        errors.append("status is not a supported run status")

    for key in ("created_at", "updated_at", "heartbeat_at", "last_progress_at", "deadline"):
        if not _timestamp(data.get(key)):
            errors.append(f"{key} must be an ISO-8601 timestamp with timezone")

    for key in ("revision", "resume_count"):
        value = data.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            errors.append(f"{key} must be a non-negative integer")

    host = data.get("host")
    if not isinstance(host, dict) or not isinstance(host.get("id"), str) or not host["id"].strip():
        errors.append("host.id must be a non-empty string")
    elif "version" in host and not isinstance(host["version"], str):
        errors.append("host.version must be a string when present")

    workers = data.get("workers")
    if not isinstance(workers, list):
        errors.append("workers must be an array")
    else:
        ids: set[str] = set()
        for index, worker in enumerate(workers):
            prefix = f"workers[{index}]"
            if not isinstance(worker, dict):
                errors.append(f"{prefix} must be an object")
                continue
            worker_id = worker.get("id")
            if not isinstance(worker_id, str) or not worker_id.strip():
                errors.append(f"{prefix}.id must be a non-empty string")
            elif worker_id in ids:
                errors.append(f"duplicate worker id in state: {worker_id}")
            else:
                ids.add(worker_id)
            if worker.get("status") not in WORKER_STATUSES:
                errors.append(f"{prefix}.status is not a supported worker status")
            attempts = worker.get("attempts")
            if not isinstance(attempts, int) or isinstance(attempts, bool) or attempts < 0:
                errors.append(f"{prefix}.attempts must be a non-negative integer")
            evidence = worker.get("evidence", [])
            if not isinstance(evidence, list) or any(
                not isinstance(item, str) or not item.strip() for item in evidence
            ):
                errors.append(f"{prefix}.evidence must be an array of non-empty references")
            if schema_version == 2:
                acceptance_refs = worker.get("acceptance")
                if not isinstance(acceptance_refs, list) or not acceptance_refs or any(
                    not isinstance(item, str) or not item.strip() for item in acceptance_refs
                ):
                    errors.append(f"{prefix}.acceptance must be a non-empty array of acceptance IDs")

    stop_reason = data.get("stop_reason")
    if stop_reason is not None and not isinstance(stop_reason, str):
        errors.append("stop_reason must be a string or null")
    if data.get("status") in {"blocked", "expired"} and not isinstance(stop_reason, str):
        errors.append("blocked and expired runs require stop_reason")

    if schema_version == 2:
        lease = data.get("lease")
        if not isinstance(lease, dict):
            errors.append("lease must be an object for schema_version 2")
        else:
            owner_id = lease.get("owner_id")
            if not isinstance(owner_id, str) or not owner_id.strip():
                errors.append("lease.owner_id must be a non-empty string")
            epoch = lease.get("epoch")
            if not isinstance(epoch, int) or isinstance(epoch, bool) or epoch < 1:
                errors.append("lease.epoch must be a positive integer")
            for key in ("acquired_at", "renewed_at", "expires_at"):
                if not _timestamp(lease.get(key)):
                    errors.append(f"lease.{key} must be an ISO-8601 timestamp with timezone")

        for key in ("heartbeat", "progress", "checkpoint", "budget", "failure", "transaction"):
            if not isinstance(data.get(key), dict):
                errors.append(f"{key} must be an object for schema_version 2")

        effects = data.get("external_effects")
        if not isinstance(effects, list):
            errors.append("external_effects must be an array for schema_version 2")
        else:
            committed: set[str] = set()
            for index, effect in enumerate(effects):
                prefix = f"external_effects[{index}]"
                if not isinstance(effect, dict):
                    errors.append(f"{prefix} must be an object")
                    continue
                key = effect.get("idempotency_key")
                if not isinstance(key, str) or not key.strip():
                    errors.append(f"{prefix}.idempotency_key must be a non-empty string")
                elif effect.get("status") == "committed":
                    if key in committed:
                        errors.append(f"duplicate committed idempotency_key: {key}")
                    committed.add(key)

        acceptance = data.get("acceptance", [])
        if not isinstance(acceptance, list):
            errors.append("acceptance must be an array when present")
        else:
            acceptance_ids: set[str] = set()
            for index, item in enumerate(acceptance):
                prefix = f"acceptance[{index}]"
                if not isinstance(item, dict):
                    errors.append(f"{prefix} must be an object")
                    continue
                acceptance_id = item.get("id")
                if not isinstance(acceptance_id, str) or not acceptance_id.strip():
                    errors.append(f"{prefix}.id must be a non-empty string")
                elif acceptance_id in acceptance_ids:
                    errors.append(f"duplicate acceptance id: {acceptance_id}")
                else:
                    acceptance_ids.add(acceptance_id)
                if item.get("status") not in {"pending", "passed", "failed", "manual"}:
                    errors.append(f"{prefix}.status is invalid")
                if item.get("status") == "passed" and not item.get("evidence"):
                    errors.append(f"{prefix}.evidence is required when status is passed")
            if isinstance(workers, list):
                for index, worker in enumerate(workers):
                    if not isinstance(worker, dict) or not isinstance(worker.get("acceptance"), list):
                        continue
                    for acceptance_id in worker["acceptance"]:
                        if isinstance(acceptance_id, str) and acceptance_id not in acceptance_ids:
                            errors.append(f"workers[{index}].acceptance references unknown ID: {acceptance_id}")

    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.state.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"FAIL cannot read state: {type(exc).__name__}")
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print(
        f"PASS runtime state validated: run_id={data['run_id']}; "
        f"status={data['status']}; revision={data['revision']}; schema_version={data['schema_version']}"
    )
    return 0

if __name__ == "__main__":
    sys.exit(main())
