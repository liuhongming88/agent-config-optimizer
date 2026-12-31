from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
from typing import Any

if __package__:
    from .run_state import atomic_write_state, load_state, state_lock
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from runtime.run_state import atomic_write_state, load_state, state_lock


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _exclusive_owner_lock(state_path: Path):
    """Return an open, held OS lock that prevents two supervisors for one run."""
    lock_path = state_path.with_name(state_path.name + ".owner.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    if lock_path.stat().st_size == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (OSError, BlockingIOError) as exc:
        handle.close()
        raise RuntimeError("another supervisor already owns this task") from exc
    return handle


def _release_owner_lock(handle) -> None:
    try:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


def _save(path: Path, state: dict[str, Any]) -> None:
    state["updated_at"] = _now()
    with state_lock(path):
        atomic_write_state(path, state)


def _load(path: Path) -> dict[str, Any]:
    with state_lock(path):
        return load_state(path)


def _validate_supervisor_state(state: dict[str, Any]) -> None:
    if state.get("schema") != "codex-auto-resume-v1":
        raise ValueError("unsupported or malformed supervisor state")
    if state.get("status") not in {"running", "awaiting_review", "blocked", "paused"}:
        raise ValueError("supervisor state has an invalid status")
    if not isinstance(state.get("session_id"), str) or not state["session_id"].strip():
        raise ValueError("supervisor state is missing the Codex session ID")
    workspace = state.get("workspace")
    if not isinstance(workspace, str) or not Path(workspace).is_absolute() or not Path(workspace).is_dir():
        raise RuntimeError("recorded workspace is missing")
    if not isinstance(state.get("max_restarts"), int) or not 0 <= state["max_restarts"] <= 20:
        raise ValueError("max_restarts must be between 0 and 20")
    if not isinstance(state.get("restart_count"), int) or state["restart_count"] < 0:
        raise ValueError("restart_count is invalid")
    effects = state.get("external_effects", [])
    if not isinstance(effects, list):
        raise ValueError("external_effects is invalid")
    uncertain = [item for item in effects if isinstance(item, dict) and item.get("status") in {"started", "uncertain"}]
    if uncertain:
        raise RuntimeError("an external side effect is uncertain; reconcile it before automatic resume")


def _extract_session_id(line: str) -> str | None:
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(event, dict):
        return None
    if event.get("type") not in {"thread.started", "thread_start", "session.started"}:
        return None
    value = event.get("thread_id") or event.get("session_id")
    return value if isinstance(value, str) and value else None


def _safe_event_summary(line: str) -> str:
    """Keep event metadata only. Codex JSON events may contain user data."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return "event=non_json_output_redacted"
    if not isinstance(event, dict):
        return "event=unknown_redacted"
    event_type = event.get("type")
    if not isinstance(event_type, str):
        event_type = "unknown"
    session_id = event.get("thread_id") or event.get("session_id")
    if isinstance(session_id, str):
        return f"event={event_type} session_id={session_id}"
    return f"event={event_type}"


def _codex_invocation(executable: str, args: list[str]) -> list[str]:
    if os.name == "nt":
        path = Path(executable)
        if path.suffix.lower() == ".ps1":
            powershell = shutil.which("pwsh.exe") or shutil.which("powershell.exe") or "powershell.exe"
            return [powershell, "-NoProfile", "-File", str(path), *args]
        if executable == "codex":
            app_data = os.environ.get("APPDATA")
            npm_script = Path(app_data) / "npm" / "codex.ps1" if app_data else None
            if npm_script and npm_script.is_file():
                powershell = shutil.which("pwsh.exe") or shutil.which("powershell.exe") or "powershell.exe"
                return [powershell, "-NoProfile", "-File", str(npm_script), *args]
            resolved = shutil.which("codex.exe")
            if resolved:
                executable = resolved
    return [executable, *args]


def _resolve_codex_executable(executable: str) -> str:
    if os.name == "nt" and executable == "codex":
        app_data = os.environ.get("APPDATA")
        npm_script = Path(app_data) / "npm" / "codex.ps1" if app_data else None
        if npm_script and npm_script.is_file():
            return str(npm_script)
    resolved = shutil.which(executable)
    return resolved or executable


def _pid_alive(pid: Any) -> bool:
    """只查询状态。权限不足或结果未知时阻止重复启动。"""
    if pid is None:
        return False
    if type(pid) is not int or not 0 < pid <= 0xFFFFFFFF:
        raise ValueError("invalid child_pid")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)  # 仅请求同步权限
        if not handle:
            if ctypes.get_last_error() == 87:
                return False
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            result = kernel.WaitForSingleObject(handle, 0)
            if result not in (0, 258):
                raise ctypes.WinError(ctypes.get_last_error())
            return result == 258
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _launch_and_monitor(
    state_path: Path,
    state: dict[str, Any],
    argv: list[str],
    *,
    log_path: Path,
    restart_delay: float,
) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", buffering=1) as log:
        log.write(f"\n[{_now()}] launch mode={state.get('launch_mode')} attempt={state['restart_count']}\n")
        try:
            process = subprocess.Popen(
                _codex_invocation(argv[0], argv[1:]),
                cwd=state["workspace"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            state["status"] = "blocked"
            state["stop_reason"] = f"codex-launch-failed-{type(exc).__name__}"
            _save(state_path, state)
            return 2
        state["child_pid"] = process.pid
        _save(state_path, state)
        assert process.stdout is not None
        for line in process.stdout:
            log.write(f"[{_now()}] {_safe_event_summary(line)}\n")
            session_id = _extract_session_id(line)
            if session_id:
                if session_id != state.get("session_id"):
                    state["session_id"] = session_id
                    state["session_id_captured_at"] = _now()
                    state["status"] = "running"
                    _save(state_path, state)
                if state.get("install_logon_task") and not state.get("logon_task_registered"):
                    try:
                        result = _run_logon_task_helper(state_path, remove=False)
                        state["logon_task_registered"] = result == 0
                        state["logon_task_result"] = "registered" if result == 0 else "registration_failed"
                    except (OSError, RuntimeError, ValueError) as exc:
                        state["logon_task_registered"] = False
                        state["logon_task_result"] = f"registration_failed_{type(exc).__name__}"
                    _save(state_path, state)
        code = process.wait()
        log.write(f"\n[{_now()}] exit_code={code}\n")
    state["child_pid"] = None
    state["last_exit_code"] = code
    state["last_exit_at"] = _now()
    if code == 0:
        state["status"] = "awaiting_review"
        state["stop_reason"] = "codex-turn-exited-successfully-acceptance-not-machine-verified"
        _save(state_path, state)
        return 0
    state["status"] = "blocked"
    state["stop_reason"] = f"codex-exited-{code}"
    _save(state_path, state)
    if not state.get("session_id"):
        state["stop_reason"] = "codex-exited-before-session-id-captured"
        _save(state_path, state)
        return code or 1
    if state["restart_count"] >= state["max_restarts"]:
        state["stop_reason"] = "restart-budget-exhausted"
        _save(state_path, state)
        return code or 1
    if restart_delay:
        time.sleep(restart_delay)
    state["restart_count"] += 1
    state["status"] = "running"
    state["launch_mode"] = "resume"
    _save(state_path, state)
    resume_prompt = (
        "The previous Codex process exited unexpectedly. Continue the existing task from this session. "
        "First inspect the current workspace and task evidence, avoid repeating completed side effects, "
        "then continue until the existing acceptance criteria are met or a concrete blocker is found."
    )
    prefix = [state["codex_executable"]]
    resume_argv = [*prefix, "exec", "resume", "--json", state["session_id"], resume_prompt]
    return _launch_and_monitor(state_path, state, resume_argv, log_path=log_path, restart_delay=restart_delay)


def start(args: argparse.Namespace) -> int:
    if not args.command:
        raise ValueError("start requires a Codex command after --")
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command or command[0] != "exec" or "--json" not in command:
        raise ValueError("managed start requires `codex exec --json ...` so the session ID can be captured")
    if "--ephemeral" in command:
        raise ValueError("managed start cannot use --ephemeral because the session must be resumable")
    workspace = args.workspace.resolve()
    if not workspace.is_dir():
        raise ValueError("workspace must be an existing directory")
    state_path = args.state.resolve()
    if state_path.exists():
        raise FileExistsError(f"state already exists, use recover or choose another path: {state_path}")
    owner_lock = _exclusive_owner_lock(state_path)
    try:
        codex_executable = _resolve_codex_executable(args.codex)
        state = {
            "schema": "codex-auto-resume-v1",
            "run_id": str(uuid.uuid4()),
            "status": "running",
            "created_at": _now(),
            "updated_at": _now(),
            "workspace": str(workspace),
            "session_id": None,
            "session_id_captured_at": None,
            "codex_executable": codex_executable,
            "launch_mode": "start",
            "child_pid": None,
            "restart_count": 0,
            "max_restarts": args.max_restarts,
            "install_logon_task": args.install_logon_task,
            "logon_task_registered": False,
            "logon_task_result": "not_requested",
            "last_exit_code": None,
            "last_exit_at": None,
            "external_effects": [],
            "stop_reason": None,
        }
        _save(state_path, state)
        return _launch_and_monitor(
            state_path,
            state,
            [codex_executable, *command],
            log_path=args.log.resolve(),
            restart_delay=args.restart_delay,
        )
    finally:
        _release_owner_lock(owner_lock)


def recover(args: argparse.Namespace) -> int:
    state_path = args.state.resolve()
    owner_lock = _exclusive_owner_lock(state_path)
    try:
        state = _load(state_path)
        _validate_supervisor_state(state)
        if state["status"] == "awaiting_review":
            print("OK Codex exited cleanly; task acceptance still requires review")
            return 0
        if _pid_alive(state.get("child_pid")):
            raise RuntimeError("recorded Codex child is still running; refusing to start a duplicate session")
        if state.get("status") == "paused":
            raise RuntimeError("task is paused; explicit unpause is required before recovery")
        if state["restart_count"] >= state["max_restarts"]:
            state["status"] = "blocked"
            state["stop_reason"] = "restart-budget-exhausted"
            _save(state_path, state)
            return 2
        if args.workspace and args.workspace.resolve() != Path(state["workspace"]):
            raise RuntimeError("workspace argument differs from the recorded workspace")
        state["restart_count"] += 1
        state["status"] = "running"
        state["launch_mode"] = "recover"
        state["recovery_reason"] = "supervisor-restarted-after-interruption"
        _save(state_path, state)
        prompt = (
            "The supervising process or machine restarted. Resume this existing task from its current "
            "workspace and session history. Re-check current files and acceptance evidence before acting. "
            "Do not repeat completed external side effects. Stop with a concrete blocker if state is ambiguous."
        )
        argv = [state["codex_executable"], "exec", "resume", "--json", state["session_id"], prompt]
        return _launch_and_monitor(state_path, state, argv, log_path=args.log.resolve(), restart_delay=args.restart_delay)
    finally:
        _release_owner_lock(owner_lock)


def main() -> int:
    parser = argparse.ArgumentParser(description="受管 Codex CLI 会话异常退出自动续接")
    sub = parser.add_subparsers(dest="subcommand", required=True)
    begin = sub.add_parser("start", help="以监督模式启动新 Codex CLI 任务")
    begin.add_argument("--workspace", type=Path, required=True)
    begin.add_argument("--state", type=Path, required=True)
    begin.add_argument("--log", type=Path)
    begin.add_argument("--codex", default="codex", help="Codex executable path; defaults to the installed npm codex.ps1 on Windows")
    begin.add_argument("--max-restarts", type=int, default=3)
    begin.add_argument("--restart-delay", type=float, default=2.0)
    begin.add_argument("--install-logon-task", action="store_true", help="register a current-user logon recovery task after the session ID is captured")
    begin.add_argument("command", nargs=argparse.REMAINDER)
    begin.set_defaults(handler=_start_from_args)

    resume = sub.add_parser("recover", help="恢复崩溃或重启后遗留的受管会话")
    resume.add_argument("--state", type=Path, required=True)
    resume.add_argument("--workspace", type=Path)
    resume.add_argument("--log", type=Path)
    resume.add_argument("--restart-delay", type=float, default=0.0)
    resume.set_defaults(handler=_recover_from_args)
    install = sub.add_parser("install-logon-task", help="为当前受管会话注册当前用户登录恢复任务")
    install.add_argument("--state", type=Path, required=True)
    install.set_defaults(handler=_install_logon_task)
    remove = sub.add_parser("remove-logon-task", help="移除当前受管会话的登录恢复任务")
    remove.add_argument("--state", type=Path, required=True)
    remove.set_defaults(handler=_remove_logon_task)
    args = parser.parse_args()
    if getattr(args, "max_restarts", 0) < 0 or getattr(args, "max_restarts", 0) > 20:
        parser.error("--max-restarts must be between 0 and 20")
    if getattr(args, "restart_delay", 0) < 0:
        parser.error("--restart-delay cannot be negative")
    try:
        return args.handler(args)
    except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
        print(f"FAIL {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


def _start_from_args(args: argparse.Namespace) -> int:
    if args.log is None:
        args.log = args.state.with_suffix(".log")
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if not 0 <= args.max_restarts <= 20:
        raise ValueError("max_restarts must be between 0 and 20")
    return start(args)


def _recover_from_args(args: argparse.Namespace) -> int:
    if args.log is None:
        args.log = args.state.with_suffix(".log")
    return recover(args)


def _task_name(state_path: Path) -> str:
    digest = hashlib.sha256(str(state_path.resolve()).lower().encode("utf-8")).hexdigest()[:12]
    return f"CodexAutoResume-{digest}"


def _run_logon_task_helper(state_path: Path, remove: bool) -> int:
    helper = Path(__file__).resolve().parents[1] / "host-adapters" / "codex" / "install-logon-resume.ps1"
    if not helper.is_file():
        raise FileNotFoundError("Windows logon task helper is missing")
    if not remove:
        state = _load(state_path)
        _validate_supervisor_state(state)
        if state["status"] not in {"running", "blocked"}:
            raise RuntimeError("logon recovery can be installed only for an active or blocked run")
    command = [shutil.which("pwsh.exe") or "powershell.exe", "-NoProfile", "-File", str(helper),
        "-StatePath", str(state_path.resolve()), "-RunnerPath", str(Path(__file__).resolve()),
        "-PythonPath", sys.executable, "-TaskName", _task_name(state_path)]
    if remove:
        command.append("-Remove")
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.returncode != 0:
        print("FAIL Windows Task Scheduler operation")
        print(result.stderr.strip())
        return result.returncode
    print(result.stdout.strip())
    return 0


def _install_logon_task(args: argparse.Namespace) -> int:
    return _run_logon_task_helper(args.state, remove=False)


def _remove_logon_task(args: argparse.Namespace) -> int:
    return _run_logon_task_helper(args.state, remove=True)


if __name__ == "__main__":
    raise SystemExit(main())
