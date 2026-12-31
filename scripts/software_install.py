"""Windows 软件安装。默认只核查，使用核实过的精确包 ID。"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ABSENT = 0x8A150014


def deploy(exe, package, source="winget", apply=False, version=None):
    if source not in ("msstore", "winget") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,199}", package):
        raise ValueError("请使用精确的软件包 ID")
    if version is not None and (source == "msstore" or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.+_-]{0,99}", version)):
        raise ValueError("无效的版本或商店不支持指定版本")
    target = ["--id", package, "--exact", "--source", source, "--disable-interactivity"]
    pin = ["--version", version] if version else []

    def run(action, *options):
        return subprocess.run([str(exe), action, *target, *options], timeout=1800 if action == "install" else 90).returncode & 0xffffffff

    status = run("list")
    if status == 0:
        return "PRESENT_CHECK_VERSION" if version else "PRESENT"
    if status != ABSENT:
        return f"INVENTORY_UNKNOWN 0x{status:08X}"
    status = run("show", *pin)
    if status:
        return f"SOURCE_UNAVAILABLE 0x{status:08X}"
    if not apply:
        return "PREVIEW"
    status = run("install", *pin, "--silent", "--no-upgrade")
    if status:
        return f"RECHECK_REQUIRED 0x{status:08X}"
    return "NOT_VERIFIED" if run("list") else "INSTALLED_CHECK_VERSION" if version else "INSTALLED"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package")
    parser.add_argument("--source", choices=["winget", "msstore"], default="winget")
    parser.add_argument("--version")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        if os.name != "nt":
            raise OSError("请走当前系统的原生安装流程")
        exe = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WindowsApps/winget.exe"
        result = deploy(exe, args.package, args.source, args.apply, args.version)
    except (KeyError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print("RECHECK_REQUIRED", type(exc).__name__, file=sys.stderr)
        return 2
    print(result)
    return 0 if result in {"PRESENT", "PREVIEW", "INSTALLED"} else 2


if __name__ == "__main__":
    sys.exit(main())
