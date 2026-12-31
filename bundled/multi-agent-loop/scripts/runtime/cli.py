from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

from .checkpoint import load_checkpoint, save_checkpoint, workspace_fingerprint
from .dispatch import dispatch_snapshot
from .recovery import build_resume_plan
from .run_state import atomic_write_state, load_state, state_lock


def _validate_state(state: dict[str, Any]) -> list[str]:
    # Import the shared v1/v2 validator without requiring an installed package.
    scripts_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(scripts_dir))
    from validate_state import validate
    return validate(state)


def _load_v2_state(state_path: Path, operation: str = "checkpoint and resume") -> dict[str, Any]:
    state = load_state(state_path)
    errors = _validate_state(state)
    if errors:
        raise ValueError("invalid state: " + "; ".join(errors))
    if state.get("schema_version") != 2:
        raise ValueError(f"{operation} commands require runtime-state-v2")
    return state


def _checkpoint(args: argparse.Namespace) -> int:
    state_path = args.state.resolve()
    workspace_paths = [path.resolve() for path in args.workspace]
    with state_lock(state_path):
        state = _load_v2_state(state_path)
        acceptance = state.get("acceptance", [])
        proven = [
            item for item in acceptance
            if isinstance(item, dict) and isinstance(item.get("id"), str)
            and item.get("status") == "passed" and item.get("evidence")
        ]
        proven_ids = {item["id"] for item in proven}
        acceptance_ids = [item["id"] for item in acceptance if isinstance(item, dict) and isinstance(item.get("id"), str)]
        checkpoint = {
            "id": args.id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "workspace_fingerprint": workspace_fingerprint(workspace_paths),
            "completed_workers": [
                worker["id"] for worker in state["workers"] if worker.get("status") == "done"
            ],
            "pending_workers": [
                worker["id"] for worker in state["workers"] if worker.get("status") != "done"
            ],
            "completed_acceptance": sorted(proven_ids),
            "pending_acceptance": sorted(set(acceptance_ids) - proven_ids),
            "acceptance_evidence": proven,
            "acceptance_snapshot": acceptance,
            "unverified_acceptance_claims": args.completed_acceptance,
        }
        checkpoint_path = save_checkpoint(args.checkpoint_dir.resolve(), checkpoint)
        checkpoint = load_checkpoint(checkpoint_path)
        state["checkpoint"] = checkpoint
        state["revision"] += 1
        state["updated_at"] = datetime.now(timezone.utc).isoformat()
        atomic_write_state(state_path, state)
    print(json.dumps({"status": "checkpoint_saved", "path": str(checkpoint_path), "revision": state["revision"], "checkpoint_sha256": checkpoint["checkpoint_sha256"]}, ensure_ascii=False))
    return 0


def _resume(args: argparse.Namespace) -> int:
    if not args.old_owner_stopped:
        raise ValueError("resume requires --old-owner-stopped after confirming the previous executor has stopped")
    state_path = args.state.resolve()
    with state_lock(state_path):
        state = _load_v2_state(state_path)
        plan = build_resume_plan(
            state,
            owner_id=args.owner_id,
            checkpoint_path=args.checkpoint.resolve(),
            workspace_paths=[path.resolve() for path in args.workspace],
            now=datetime.now(timezone.utc),
            ttl_seconds=args.lease_seconds,
            old_owner_alive=False,
        )
        state["revision"] += 1
        state["updated_at"] = datetime.now(timezone.utc).isoformat()
        errors = _validate_state(state)
        if errors:
            raise ValueError("resume produced invalid state: " + "; ".join(errors))
        atomic_write_state(state_path, state)
    print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
    return 0


def _dispatch_plan(args: argparse.Namespace) -> int:
    state_path = args.state.resolve()
    with state_lock(state_path):
        state = _load_v2_state(state_path, "dispatch-plan")
        snapshot = dispatch_snapshot(state)
    print(json.dumps(snapshot, ensure_ascii=False, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="multi-agent-loop 可恢复运行时控制命令")
    subparsers = parser.add_subparsers(dest="command", required=True)

    checkpoint = subparsers.add_parser("checkpoint", help="保存工作区指纹与 Worker 检查点")
    checkpoint.add_argument("--state", type=Path, required=True)
    checkpoint.add_argument("--checkpoint-dir", type=Path, required=True)
    checkpoint.add_argument("--id", required=True)
    checkpoint.add_argument("--workspace", type=Path, action="append", required=True)
    checkpoint.add_argument("--completed-acceptance", action="append", default=[])
    checkpoint.add_argument("--pending-acceptance", action="append", default=[])
    checkpoint.set_defaults(handler=_checkpoint)

    resume = subparsers.add_parser("resume", help="验证恢复条件并生成续跑计划")
    resume.add_argument("--state", type=Path, required=True)
    resume.add_argument("--checkpoint", type=Path, required=True)
    resume.add_argument("--workspace", type=Path, action="append", required=True)
    resume.add_argument("--owner-id", required=True)
    resume.add_argument("--lease-seconds", type=int, default=60)
    resume.add_argument("--old-owner-stopped", action="store_true")
    resume.set_defaults(handler=_resume)

    dispatch = subparsers.add_parser("dispatch-plan", help="根据依赖和验收证据生成宿主 Worker 派发队列")
    dispatch.add_argument("--state", type=Path, required=True)
    dispatch.set_defaults(handler=_dispatch_plan)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
        print(f"FAIL {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
