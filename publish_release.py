# -*- coding: utf-8 -*-
"""一键发布 ComfyUI-MiniMaxH3-TimelineDirector 的 GitHub Release（含更新说明）。

每次代码更新并 push 到 main 后运行本脚本，自动完成：
  1. 从 pyproject.toml 读取版本号 -> tag = v{version}
  2. 从 CHANGELOG.md 提取该版本的更新说明作为 Release body
  3. 从 git credential manager 读取 GitHub PAT（仅运行期，不落盘、不写文件）
  4. 打本地 tag 并推送到 origin（已存在则跳过）
  5. 创建 GitHub Release（已存在则更新 body 与 tag）

设计目标：让「每次更新都写更新说明」成为一条命令即可完成的固定动作，
避免忘记写 CHANGELOG 或忘记建 Release。

用法（在插件根目录运行）：
    python publish_release.py                       # 用 CHANGELOG 当前版本说明
    python publish_release.py --notes "自定义说明"   # 覆盖为自定义说明
    python publish_release.py --notes-file n.md      # 从文件读说明
    python publish_release.py --dry-run              # 只预览，不发布

安全：Token 通过 git credential 读取，只在本进程内存中使用，不写入任何文件。
"""
import os
import re
import sys
import json
import argparse
import subprocess
import urllib.request
import urllib.error

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = _HERE
OWNER = "as36160686-andy"
REPO = "ComfyUI-MiniMaxH3-TimelineDirector"
API = "https://api.github.com/repos/%s/%s" % (OWNER, REPO)


def _run(cmd, cwd=None, input_text=None):
    r = subprocess.run(cmd, cwd=cwd, input=input_text, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def read_version():
    """从 pyproject.toml 读取 [project].version。"""
    path = os.path.join(REPO_ROOT, "pyproject.toml")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', text, re.M)
    if not m:
        raise SystemExit("无法从 pyproject.toml 读取版本号")
    return m.group(1).strip()


def read_changelog_section(version):
    """提取 CHANGELOG.md 中 [version] 章节的正文（到下一个 ## [ 或文件末尾）。"""
    path = os.path.join(REPO_ROOT, "CHANGELOG.md")
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    # 匹配 ## [version] ... 直到下一个 ## [
    pat = re.compile(
        r"^##\s*\[" + re.escape(version) + r"\][^\n]*\n(.*?)(?=^##\s*\[|\Z)",
        re.M | re.S,
    )
    m = pat.search(text)
    if not m:
        return ""
    body = m.group(1).strip()
    # 去掉行首多余空行，保留 Markdown 结构
    return body


def get_token():
    """从 git credential manager 读取 github.com 的 PAT。"""
    code, out, err = _run(
        ["git", "credential", "fill"],
        input_text="protocol=https\nhost=github.com\n\n",
    )
    if code != 0:
        raise SystemExit("git credential fill 失败：%s" % err)
    token = ""
    for line in out.splitlines():
        if line.startswith("password="):
            token = line.split("=", 1)[1].strip()
            break
    if not token:
        raise SystemExit("未找到 github.com 的凭据（git credential 无 password）")
    return token


def api(method, url, token, data=None):
    req = urllib.request.Request(url, method=method)
    req.add_header("Authorization", "Bearer %s" % token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "h3-director-release")
    if data is not None:
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(data).encode("utf-8")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
            return (json.loads(body) if body else {}), r.status, None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("message", body)
        except Exception:
            msg = body
        return None, e.code, msg
    except Exception as e:  # noqa
        return None, 0, str(e)


def ensure_tag(tag):
    """打本地 tag 并推送；已存在则跳过。"""
    code, out, err = _run(["git", "rev-parse", "-q", "--verify", "refs/tags/" + tag], cwd=REPO_ROOT)
    if code != 0:
        code, out, err = _run(["git", "tag", tag], cwd=REPO_ROOT)
        if code != 0:
            raise SystemExit("打 tag 失败：%s" % err)
        print("  本地 tag 已创建：%s" % tag)
    else:
        print("  本地 tag 已存在：%s（跳过）" % tag)
    code, out, err = _run(["git", "push", "origin", tag], cwd=REPO_ROOT)
    if code != 0 and "already up-to-date" not in (out + err).lower():
        print("  推送 tag 提示：%s %s" % (out, err[:200]))
    else:
        print("  tag 已推送到 origin：%s" % tag)


def main():
    ap = argparse.ArgumentParser(description="发布 GitHub Release（含更新说明）")
    ap.add_argument("--notes", default="", help="自定义更新说明（覆盖 CHANGELOG 提取）")
    ap.add_argument("--notes-file", default="", help="从文件读取更新说明")
    ap.add_argument("--dry-run", action="store_true", help="只预览，不发布")
    ap.add_argument("--title", default="", help="Release 标题（默认 v版本 更新说明）")
    args = ap.parse_args()

    version = read_version()
    tag = "v" + version
    notes = args.notes.strip()
    if args.notes_file:
        with open(args.notes_file, "r", encoding="utf-8") as f:
            notes = f.read().strip()
    if not notes:
        notes = read_changelog_section(version)
    if not notes:
        notes = "Release %s" % tag
    title = args.title.strip() or ("%s 更新说明" % tag)

    print("=== 发布预览 ===")
    print("  tag      :", tag)
    print("  title    :", title)
    print("  repo     :", OWNER + "/" + REPO)
    print("  notes 长度:", len(notes), "字符")
    print("  ---- notes 前 8 行 ----")
    for line in notes.splitlines()[:8]:
        print("   |", line[:160])
    print("  -----------------------")

    if args.dry_run:
        print("[dry-run] 未执行任何发布动作。")
        return

    token = get_token()
    # 校验 token
    me, st, err = api("GET", "https://api.github.com/user", token)
    if err or not me or "login" not in me:
        raise SystemExit("Token 校验失败：%s" % (err or "无 login 返回"))
    print("  已登录 GitHub：%s" % me["login"])

    # 检查远端是否已有该 Release
    rel, st, err = api("GET", API + "/releases/tags/" + tag, token)
    exists = bool(rel and rel.get("id"))
    if exists:
        print("  远端已存在 Release %s，更新其说明…" % tag)
        payload = {"body": notes, "name": title}
        updated, st, err = api("PATCH", API + "/releases/%s" % rel["id"], token, payload)
        if err:
            raise SystemExit("更新 Release 失败：%s" % err)
    else:
        # 先确保 tag 存在并推送
        ensure_tag(tag)
        payload = {
            "tag_name": tag,
            "name": title,
            "body": notes,
            "draft": False,
            "prerelease": False,
        }
        created, st, err = api("POST", API + "/releases", token, payload)
        if err:
            raise SystemExit("创建 Release 失败：%s" % err)
        rel = created

    print("=== 发布完成 ===")
    print("  Release :", rel.get("html_url") or (API + "/releases/tags/" + tag))
    print("  说明来源: CHANGELOG.md [%s]" % version)


if __name__ == "__main__":
    main()
