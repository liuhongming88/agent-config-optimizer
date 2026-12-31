#!/usr/bin/env python3
"""记录优化任务的模式、事件、证据和回滚索引，不保存凭据。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


SECRET_RE = re.compile(r"(?i)(api[_-]?key|token|password|secret|authorization)\s*[:=]\s*[^\s,;]+")
PHASES = ("DISCOVER", "JUDGED", "PREVIEWED", "SNAPSHOTTED", "APPLIED", "VERIFIED", "COMMITTED", "ROLLED_BACK", "RECORDED", "REUSED", "RETIRED")
TRANSITIONS = {
    "DISCOVER": {"JUDGED"},
    "JUDGED": {"PREVIEWED"},
    "PREVIEWED": {"SNAPSHOTTED"},
    "SNAPSHOTTED": {"APPLIED", "ROLLED_BACK"},
    "APPLIED": {"VERIFIED", "ROLLED_BACK"},
    "VERIFIED": {"COMMITTED", "ROLLED_BACK"},
    "COMMITTED": {"RECORDED"},
    "ROLLED_BACK": {"RECORDED"},
    "RECORDED": {"REUSED", "RETIRED"},
    "REUSED": set(),
    "RETIRED": set(),
}
EVIDENCE_REQUIRED_PHASES = {"VERIFIED", "COMMITTED", "ROLLED_BACK", "RECORDED", "REUSED", "RETIRED"}
COMPLETED_PHASES = {"REUSED", "RETIRED"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean(value: str) -> str:
    return SECRET_RE.sub("<REDACTED>", value)[:1000]


def file_evidence(path: Path) -> dict:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise SystemExit(f"FAIL evidence file: {type(exc).__name__}") from exc
    return {"kind": "file", "name": path.name, "sha256": hashlib.sha256(payload).hexdigest(), "size_bytes": len(payload)}


def write_new(path: Path, data: dict) -> None:
    if path.exists():
        raise SystemExit(f"FAIL ledger exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise SystemExit(f"FAIL invalid ledger: {path} ({exc})") from exc


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--path", type=Path, required=True)
    init.add_argument("--task", type=Path, help="绑定同目录的验收任务文件")
    init.add_argument("--goal", required=True)
    init.add_argument("--mode", choices=("discover", "safe-apply", "experiment", "restore"), default="discover")
    init.add_argument("--risk", choices=("R0", "R1", "R2", "R3"), default="R0")
    event = sub.add_parser("event")
    event.add_argument("--path", type=Path, required=True)
    event.add_argument("--type", required=True)
    event.add_argument("--message", required=True)
    event.add_argument("--status", choices=("PASS", "WARN", "FAIL", "NOT_CHECKED"), default="NOT_CHECKED")
    event.add_argument("--evidence-file", type=Path)
    event.add_argument("--command-label")
    event.add_argument("--exit-code", type=int)
    transition = sub.add_parser("transition")
    transition.add_argument("--path", type=Path, required=True)
    transition.add_argument("--to", choices=PHASES, required=True)
    transition.add_argument("--evidence", required=True)
    transition.add_argument("--evidence-file", type=Path)
    transition.add_argument("--command-label")
    transition.add_argument("--exit-code", type=int)
    close = sub.add_parser("close")
    close.add_argument("--path", type=Path, required=True)
    close.add_argument("--status", choices=("COMPLETED", "PARTIAL", "BLOCKED"), required=True)
    args = parser.parse_args()

    if args.command == "init":
        binding = {}
        if args.task:
            from acceptance import read_task, plan, key
            if args.task.resolve().parent != args.path.resolve().parent or args.task.is_symlink():
                raise SystemExit("FAIL task must be beside ledger")
            task = read_task(args.task)
            if task["goal"] != args.goal:
                raise SystemExit("FAIL goal mismatch")
            binding["acceptance_gate"] = dict(name=args.task.name, task_id=task["task_id"],
                                              required=[key(row) for row in plan(task)])
        write_new(args.path, {
            **binding,
            "version": 1,
            "goal": clean(args.goal),
            "mode": args.mode,
            "risk": args.risk,
            "status": "running",
            "phase": "DISCOVER",
            "events": [],
            "created_at": now(),
            "updated_at": now(),
        })
        print(f"PASS ledger created: {args.path}")
        return 0

    data = load(args.path)
    if data.get("status") != "running":
        raise SystemExit(f"FAIL ledger is closed: {args.path}")
    gate = data.get("acceptance_gate")
    if gate and ((args.command == "transition" and args.to in {"VERIFIED", "COMMITTED"})
                 or (args.command == "close" and args.status == "COMPLETED")):
        from acceptance import gaps, read_task
        path = args.path.resolve().parent / gate["name"]
        if path.resolve().parent != args.path.resolve().parent or path.is_symlink():
            raise SystemExit("FAIL invalid task location")
        task = read_task(path)
        if task["task_id"] != gate["task_id"] or clean(task["goal"]) != data["goal"]:
            raise SystemExit("FAIL task mismatch")
        issues = gaps(task, path.parent, gate["required"])
        if issues:
            raise SystemExit("FAIL " + "\n".join(issues))
        gate["verified_task"] = file_evidence(path)
    if args.command == "event":
        evidence = None
        if args.evidence_file:
            evidence = file_evidence(args.evidence_file)
        elif args.command_label is not None and args.exit_code is not None:
            if args.status == "PASS" and args.exit_code != 0:
                raise SystemExit("FAIL PASS status requires command exit code 0")
            evidence = {"kind": "command", "label": clean(args.command_label), "exit_code": args.exit_code}
        else:
            raise SystemExit("FAIL event requires --evidence-file or both --command-label and --exit-code")
        data.setdefault("events", []).append({"type": clean(args.type), "message": clean(args.message), "status": args.status, "evidence": evidence, "at": now()})
        data["updated_at"] = now()
        save(args.path, data)
        print(f"PASS event recorded: {args.type} {args.status}")
        return 0
    if args.command == "transition":
        current = data.get("phase", "DISCOVER")
        if args.to not in TRANSITIONS.get(current, set()):
            raise SystemExit(f"FAIL invalid phase transition: {current} -> {args.to}")
        evidence = None
        if args.evidence_file and (args.command_label is not None or args.exit_code is not None):
            raise SystemExit("FAIL choose either --evidence-file or command evidence")
        if args.evidence_file:
            evidence = file_evidence(args.evidence_file)
        elif args.command_label is not None or args.exit_code is not None:
            if args.command_label is None or args.exit_code is None:
                raise SystemExit("FAIL command evidence requires both --command-label and --exit-code")
            if args.exit_code != 0:
                raise SystemExit("FAIL phase transition evidence command must exit 0")
            evidence = {"kind": "command", "label": clean(args.command_label), "exit_code": args.exit_code}
        elif args.to in EVIDENCE_REQUIRED_PHASES:
            raise SystemExit(f"FAIL phase {args.to} requires --evidence-file or command evidence")
        data["phase"] = args.to
        entry = {"type": "phase_transition", "message": clean(args.evidence), "status": "PASS", "from": current, "to": args.to, "at": now()}
        if evidence is not None:
            entry["evidence"] = evidence
        data.setdefault("events", []).append(entry)
        data["updated_at"] = now()
        save(args.path, data)
        print(f"PASS phase transition: {current} -> {args.to}")
        return 0
    if args.status == "COMPLETED":
        if data.get("phase") not in COMPLETED_PHASES:
            raise SystemExit(f"FAIL completed requires REUSED or RETIRED phase: {data.get('phase')}")
        terminal = data.get("phase")
        terminal_evidence = any(
            event.get("type") == "phase_transition"
            and event.get("to") == terminal
            and isinstance(event.get("evidence"), dict)
            and event["evidence"].get("kind") in {"file", "command"}
            for event in data.get("events", [])
        )
        if not terminal_evidence:
            raise SystemExit(f"FAIL completed requires structured evidence for terminal phase {terminal}")
    data["status"] = args.status
    data["updated_at"] = now()
    save(args.path, data)
    print(f"PASS ledger closed: {args.status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
