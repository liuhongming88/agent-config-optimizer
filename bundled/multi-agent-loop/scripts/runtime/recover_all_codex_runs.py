from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.codex_auto_resume import _exclusive_owner_lock, _release_owner_lock, _pid_alive, _validate_supervisor_state


def main() -> int:
    parser = argparse.ArgumentParser(description="恢复中心状态目录中的受管 Codex 长任务")
    parser.add_argument("--state-dir", type=Path, default=Path.home() / ".codex" / "longrun")
    parser.add_argument("--runner", type=Path, default=Path(__file__).with_name("codex_auto_resume.py"))
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    if not args.state_dir.is_dir():
        return 0
    lock = args.state_dir / ".recovery-agent.lock"
    try:
        handle = _exclusive_owner_lock(lock)
    except RuntimeError:
        return 0
    try:
        results = []
        for state_path in sorted(args.state_dir.glob("*.state.json")):
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
                if not isinstance(state, dict):
                    raise ValueError("invalid state")
                if state.get("status") not in {"running", "blocked"} or not state.get("session_id"):
                    continue
                _validate_supervisor_state(state)
                if _pid_alive(state.get("child_pid")):
                    continue
                command = [sys.executable, str(args.runner), "recover", "--state", str(state_path)]
                if args.log:
                    command.extend(["--log", str(args.log)])
                results.append({"state": state_path.name, "returncode": subprocess.run(command, check=False).returncode})
            except (OSError, ValueError, RuntimeError, TypeError, OverflowError) as exc:
                results.append({"state": state_path.name, "error": type(exc).__name__})
        print(json.dumps({"recovered": results}, ensure_ascii=True))
        return 0 if all(item.get("returncode") == 0 for item in results) else 2
    finally:
        _release_owner_lock(handle)


if __name__ == "__main__":
    raise SystemExit(main())
