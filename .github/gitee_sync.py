"""将已验收的公开 main、版本标签和新发行附件增量同步到 Gitee。"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
import uuid

GH = "https://api.github.com/repos/liuhongming88/agent-config-optimizer"
GE = "https://gitee.com/api/v5/repos/WebToExe/agent-config-optimizer"
REMOTE = "https://gitee.com/WebToExe/agent-config-optimizer.git"
HISTORY = {"v0.9.0-beta", "v0.9.1-beta"}
VERSION = re.compile(r"v[0-9]+(?:[.][0-9]+){2}(?:[-+][A-Za-z0-9.-]+)?")
LIMIT = 100_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, fields=None, upload=None, optional=False):
    headers = {"User-Agent": "agent-config-optimizer-sync"}
    body = None
    if url.startswith(GH + "/"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    elif fields is not None:
        if not url.startswith(GE + "/"):
            raise ValueError("目标不匹配")
        fields = dict(fields, access_token=os.environ["GITEE_TOKEN"])
        if upload:
            boundary = uuid.uuid4().hex
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
            name, data = upload
            part = f'--{boundary}\r\nContent-Disposition: form-data; name="'
            body = "".join(f'{part}{k}"\r\n\r\n{v}\r\n' for k,v in fields.items()).encode()
            body += (part + f'file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
            body += data + f"\r\n--{boundary}--\r\n".encode()
        else:
            body = urlencode(fields).encode()
    try:
        with build_opener(NoRedirect()).open(Request(url, body, headers), timeout=65) as res:
            return json.loads(res.read() or b"{}")
    except HTTPError as exc:
        if optional and exc.code == 404:
            return None
        raise RuntimeError(f"API {exc.code} {url}") from None


def git(*args):
    return subprocess.check_output(["git", *args], text=True, timeout=100).strip()


def download(url):
    if not url.startswith(("https://github.com/liuhongming88/agent-config-optimizer/releases/download/",
                           "https://gitee.com/WebToExe/agent-config-optimizer/releases/download/")):
        raise ValueError("附件来源不匹配")
    with urlopen(url, timeout=60) as response:
        data = response.read(LIMIT + 1)
    if not 0 < len(data) <= LIMIT:
        raise ValueError("附件为空或超过限制")
    return data


def check_pair(name, payload, checksum):
    parts = checksum.decode("utf-8-sig").split()
    if not parts or len(parts) > 2 or (len(parts) == 2 and parts[1].lstrip("*") != name):
        raise ValueError("校验文件名不符")
    if hashlib.sha256(payload).hexdigest() != parts[0].lower():
        raise ValueError("SHA-256 不符")


def sync_release(release, dry):
    tag = release["tag_name"]
    endpoint = GE + "/releases/tags/" + tag
    current = request(endpoint, optional=True)
    title = release["name"] or tag
    body = release["body"] or title
    if current and (current["name"] != title or current["body"].replace("\r\n","\n").strip() != body.replace("\r\n","\n").strip()
                    or current["prerelease"] != release["prerelease"]):
        raise ValueError(f"{tag} 已有不同发行说明，保留原版")
    assets = {a["name"]: a for a in release["assets"] if a["name"].lower().endswith((".zip", ".sha256"))}
    archives = {n for n in assets if n.lower().endswith(".zip")}
    if not archives or set(assets) != archives | {n + ".sha256" for n in archives}:
        raise ValueError("等待 ZIP 和对应的 .zip.sha256 文件上传完整")
    files = {}
    for name, asset in assets.items():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,180}",name):
            raise ValueError("附件名称不支持")
        data = download(asset["browser_download_url"])
        if asset.get("digest") != "sha256:" + hashlib.sha256(data).hexdigest():
            raise ValueError("源文件校验失败")
        files[name] = data
    for name, data in files.items():
        if name.lower().endswith(".zip"):
            check_pair(name, data, files[name + ".sha256"])
    existing = {a["name"]:a for a in (current or {}).get("assets",[])}
    for name in files.keys() & existing.keys():
        if download(existing[name]["browser_download_url"]) != files[name]:
            raise ValueError(f"{tag} 同名附件不一致，保留原版")
    missing = files.keys() - existing.keys()
    print(tag, "new release" if not current else "existing release", "missing assets", len(missing))
    if dry:
        return
    if not current:
        current = request(GE + "/releases", dict(tag_name=tag, name=title, body=body,
                          prerelease=str(release["prerelease"]).lower(), target_commitish="main"))
    for name in sorted(missing):
        request(f"{GE}/releases/{current['id']}/attach_files", {}, (name, files[name]))
    if missing:
        targets = {a["name"]:a for a in request(endpoint)["assets"]}
        for name in missing:
            if download(targets[name]["browser_download_url"]) != files[name]:
                raise ValueError("回下载校验失败")


def main():
    head = git("rev-parse", "HEAD")
    runs = request(GH + "/actions/workflows/test.yml/runs?branch=main&event=push&head_sha=" + head)
    if not runs["workflow_runs"] or runs["workflow_runs"][0]["conclusion"] != "success":
        raise RuntimeError("当前 main 尚无通过的跨平台测试，稍后补同步")
    refs = {ref:sha for sha, ref in (line.split() for line in git("ls-remote", REMOTE).splitlines())}
    remote = refs["refs/heads/main"]
    changes = []
    if remote != head:
        git("merge-base", "--is-ancestor", remote, head)
        changes.append("HEAD:refs/heads/main")
    tags = set()
    for tag in git("tag", "--merged", "HEAD").splitlines():
        if not VERSION.fullmatch(tag) or tag in HISTORY:
            continue
        ref = "refs/tags/" + tag
        if ref not in refs:
            changes.append(f"{ref}:{ref}")
        elif refs[ref] != git("rev-parse", ref):
            raise ValueError("标签冲突 " + tag)
        tags.add(tag)
    print("HEAD", head, "pending", changes, flush=True)
    dry = os.getenv("PREVIEW") == "true"
    missing_token = not dry and not os.getenv("GITEE_TOKEN")
    if missing_token:
        print("::warning::Missing GITEE_TOKEN. Preview only.")
        dry = True
    if changes and not dry:
        with tempfile.TemporaryDirectory() as folder:
            helper = Path(folder) / "askpass"
            helper.write_text('#!/bin/sh\ncase "$1" in *Username*) echo WebToExe ;; *) printf "%s\\n" "$GITEE_TOKEN" ;; esac\n')
            helper.chmod(0o700)
            os.environ["GIT_ASKPASS"] = str(helper)
            git("-c","credential.helper=", "-c","http.followRedirects=false", "push", REMOTE, *changes)
    if changes and not dry:
        after = {ref:sha for sha, ref in (line.split() for line in git("ls-remote", REMOTE).splitlines())}
        for spec in changes:
            src, dst = spec.split(":")
            if after.get(dst) != git("rev-parse", src):
                raise RuntimeError("远端引用校验失败")
    if tags:
        page = 1
        while True:
            releases = request(f"{GH}/releases?per_page=100&page={page}")
            for release in releases:
                if not release["draft"] and release["tag_name"] in tags:
                    sync_release(release, dry)
            if len(releases) < 100:
                break
            page += 1
    if missing_token:
        raise RuntimeError("仅完成预演，缺少 GITEE_TOKEN")
    print("PREVIEW" if dry else "SYNC OK")


if __name__ == "__main__":
    main()
