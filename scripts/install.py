"""校验发行清单并全新安装。已存在的技能目录始终保留。"""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "agent-config-optimizer"


def verify(root, manifest):
    for row in manifest.splitlines():
        digest, name = row.split("  ", 1)
        if Path(name).anchor or ".." in Path(name).parts or ":" in name or "\\" in name:
            raise ValueError("清单只允许包内相对路径")
        path = root / name
        if (not path.resolve().is_relative_to(root.resolve()) or path.is_symlink()
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError(f"文件缺失或不一致 {name}")
        yield name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path, help="目标宿主的 skills 父目录，省略只检查")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        raise SystemExit("需要 Python 3.11 或更高版本")
    manifest = (ROOT / "SHA256SUMS").read_text("utf8")
    files = list(verify(ROOT, manifest))
    if not {"SKILL.md", "scripts/install.py", "scripts/config_recovery.py"}.issubset(files):
        raise ValueError("发行清单不完整")
    print(f"PASS {len(files)} files")
    if not args.skills_dir:
        return
    parent = args.skills_dir.expanduser().resolve()
    dest = parent / NAME
    if dest.exists() or dest.is_symlink() or parent.is_relative_to(ROOT):
        raise SystemExit(f"拒绝覆盖已有技能或递归安装 {dest}")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp) / NAME
        for name in [*files, "SHA256SUMS"]:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        list(verify(stage, manifest))
        if dest.exists() or dest.is_symlink():
            raise SystemExit("目标已存在")
        stage.rename(dest)
    print(f"INSTALLED {dest}")


if __name__ == "__main__":
    main()
