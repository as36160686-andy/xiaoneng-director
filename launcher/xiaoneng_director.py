#!/usr/bin/env python3
"""小能导演台 · 独立启动器（可打包为 EXE）。

作用：双击即用。
  1. 若生成引擎（ComfyUI 后端）没在运行，用与 ``start_comfy_vramfix.bat``
     相同的方式在后台把它拉起来（无黑框窗口）；
  2. 等它就绪；
  3. 打开一个**无边框应用窗口**（Edge / Chrome 的 app 模式），窗口里只有
     铺满全屏的导演台界面，看不到 ComfyUI 的节点画布。

用法：
  python xiaoneng_director.py              # 静默启动（无启动画面、无弹窗、无命令行）
  python xiaoneng_director.py --splash     # 显式显示启动画面（调试/独立使用）
  python xiaoneng_director.py --no-window  # 只拉起后端，不开窗口（调试）
  python xiaoneng_director.py --build-exe  # 打包成 dist/XiaonengDirector.exe

配置：同目录下的 ``config.json``（可选）。不写则自动探测：
  - 从本文件位置向上找到含 ``main.py`` 与 ``.venv`` 的目录作为 ComfyUI 根；
  - 启动参数优先读取上级目录的 ``start_comfy_vramfix.bat``。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from ctypes import wintypes as wt

APP_TITLE = "小能·导演台"
EXE_NAME = "XiaonengDirector"
DEFAULT_PORT = 8188
STARTUP_TIMEOUT_SECONDS = 900  # 首次加载模型/自检可能较慢
WINDOW_SIZE = "1600,1000"
SIDECAR_PORT = 47657   # 引擎控制服务端口：导演台顶栏「启动/重启/停止/更新」按钮走这里
WINDOW_TITLE = "X"     # 品牌刷新后的窗口标题：标题栏只显示图标 + X（原「小能·导演台」文字移除）

DEFAULT_SERVER_ARGS = [
    "--enable-manager",
    "--reserve-vram", "0.2",
    "--vram-headroom", "0.1",
]


# ── 路径与配置 ──────────────────────────────────────────────────────────────

def app_dir() -> Path:
    """Directory that holds the launcher (script dir, or the EXE's dir when frozen)."""
    if getattr(sys, "frozen", False):
        parent = Path(sys.executable).resolve().parent
        # onedir 打包时 exe 位于 <启动器目录>/XiaonengDirector/ 内；
        # 配置与日志仍挂在启动器目录下，与脚本模式保持一致。
        if parent.name == EXE_NAME:
            return parent.parent
        return parent
    return Path(__file__).resolve().parent


def find_comfy_root(start: Path) -> Path | None:
    """Walk upwards until a directory with main.py and .venv is found."""
    for candidate in [start, *start.parents]:
        if (candidate / "main.py").is_file() and (candidate / ".venv").is_dir():
            return candidate
    return None


def server_args_from_bat(root: Path) -> list[str]:
    """Reuse the user's own launch arguments from start_comfy_vramfix.bat when present."""
    # The bat usually sits two or three levels above the ComfyUI root
    # (e.g. <drive>\Comfy-Desktop\start_comfy_vramfix.bat).
    for base in [*root.parents[:4], root]:
        bat = base / "start_comfy_vramfix.bat"
        if bat.is_file():
            args = _args_from_bat(bat)
            if args:
                return args
    return list(DEFAULT_SERVER_ARGS)


def _args_from_bat(bat: Path) -> list[str]:
    try:
        text = bat.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    match = re.search(r'python(?:w)?\.exe"?\s+(.+?)(?:\r?\n|$)', text)
    if not match:
        return []
    args = _split_cmdline(match.group(1))
    if args[:1] == ["-s"]:
        args = args[1:]
    if not args or not args[0].endswith("main.py"):
        return []
    args = args[1:]
    # The launcher adds its own --port; drop a conflicting one.
    cleaned: list[str] = []
    skip = False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg == "--port":
            skip = True
            continue
        cleaned.append(arg)
    return cleaned


def _split_cmdline(line: str) -> list[str]:
    args: list[str] = []
    for token in re.findall(r'"([^"]*)"|(\S+)', line):
        args.append(token[0] if token[0] else token[1])
    return args


def default_config() -> dict:
    root = find_comfy_root(app_dir())
    scripts = (root / ".venv" / "Scripts") if root else None
    py = (scripts / "pythonw.exe") if scripts else None
    if py is None or not py.is_file():
        py = (scripts / "python.exe") if scripts else None
    return {
        "comfy_root": str(root) if root else "",
        "python_exe": str(py) if py else "",
        "server_args": server_args_from_bat(root) if root else list(DEFAULT_SERVER_ARGS),
        "port": DEFAULT_PORT,
        "browser": "auto",  # auto | edge | chrome | default | 浏览器 exe 完整路径
        # 导演台窗口的浏览器配置目录；"default"=用浏览器自带 profile，空=专属隔离 profile
        "browser_profile_dir": "",
        "startup_timeout": STARTUP_TIMEOUT_SECONDS,
    }


def load_config(path: Path) -> dict:
    config = default_config()
    if path.is_file():
        try:
            overrides = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[launcher] 无法读取配置 {path}: {exc}", file=sys.stderr)
        else:
            if isinstance(overrides, dict):
                config.update(overrides)
    return config


# ── 引擎状态 ────────────────────────────────────────────────────────────────

def server_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/system_stats", timeout=3) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


_STARTUP_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>X</title>
<style>
html,body{margin:0;height:100%;background:#0b0e14;color:#dce5f5;font-family:"Microsoft YaHei UI",system-ui,sans-serif}
.wrap{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
.logo{width:96px;height:96px;border-radius:22px;background:linear-gradient(180deg,#3b82f6,#1d4ed8);display:flex;align-items:center;justify-content:center;box-shadow:0 10px 36px rgba(29,78,216,.45)}
.logo svg{width:54px;height:54px}
h1{font-size:20px;margin:20px 0 8px;font-weight:700;letter-spacing:1px}
#st{color:#aab4c8;font-size:13px}
#err{color:#ef6a77;font-size:13px;max-width:560px;margin:12px auto 0;white-space:pre-wrap;line-height:1.6}
.bar{width:220px;height:4px;border-radius:2px;background:#252d3a;margin:18px auto 0;overflow:hidden}
.bar i{display:block;height:100%;width:40%;border-radius:2px;background:#5b8cff;animation:xndslide 1.2s ease-in-out infinite}
@keyframes xndslide{0%{margin-left:-40%}100%{margin-left:100%}}
</style></head>
<body><div class="wrap">
<div class="logo"><svg viewBox="0 0 100 100"><g stroke="#fff" stroke-width="14" stroke-linecap="round"><line x1="26" y1="26" x2="74" y2="74"/><line x1="74" y1="26" x2="26" y2="74"/></g></svg></div>
<h1>小能·导演台</h1>
<div id="st">正在启动生成引擎…（首次约需 30–60 秒）<span id="sec"></span></div>
<div class="bar" id="bar"><i></i></div>
<div id="err"></div>
</div>
<script>
var t0=Date.now();
setInterval(function(){document.getElementById('sec').textContent='　'+Math.round((Date.now()-t0)/1000)+'s';},1000);
function poll(){
  fetch('/status',{cache:'no-store'}).then(function(r){return r.json();}).then(function(s){
    if(s.running){location.replace('__MAIN__');return;}
    if(s.error){document.getElementById('st').textContent='启动失败';document.getElementById('err').textContent=s.error;document.getElementById('bar').style.display='none';return;}
  }).catch(function(){}).then(function(){setTimeout(poll,1200);});
}
poll();
</script></body></html>
"""


def _startup_page(port: int, url: str) -> str:
    """引擎未就绪时窗口里显示的品牌启动页；就绪后自动跳转导演台。"""
    return _STARTUP_HTML.replace("__MAIN__", url)


def _tcp_listening(port: int) -> bool:
    """TCP 连通性探测（等待 sidecar 控制面就绪用）。"""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


WATCHDOG_POLL_S = 5.0        # 看门狗轮询间隔
WATCHDOG_GRACE_S = 3.0       # 判死前的宽限复查
WATCHDOG_MAX_FAILS = 5       # 连续重启失败上限，超过则退出看门狗
WATCHDOG_LOCK_PORT = 47655   # 单实例锁：bind 成功者才是看门狗


def start_server(config: dict, log_path: Path) -> subprocess.Popen | None:
    root = Path(config["comfy_root"])
    python_exe = Path(config["python_exe"])
    # 静默关键：优先用 GUI 子系统的 pythonw.exe，且不使用 DETACHED_PROCESS
    # （DETACHED_PROCESS 会让内部子进程/库误判无控制台而 AllocConsole，
    #  在 Windows 11 上弹出 Windows Terminal 黑框）。
    pythonw = python_exe.with_name("pythonw.exe")
    if pythonw.is_file():
        python_exe = pythonw
    if not root.is_dir() or not python_exe.is_file():
        raise FileNotFoundError(
            "未找到 ComfyUI 安装目录。请在启动器同目录的 config.json 中填写 "
            f"comfy_root 与 python_exe（当前探测到：{config['comfy_root'] or '无'}）。"
        )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path.open("ab")
    base_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0  # SW_HIDE
    command = [str(python_exe), "-s", "main.py", *config["server_args"], "--port", str(config["port"])]
    # 编码关键：中文 Windows 子进程默认 stderr/文件编码是 GBK，自定义节点导入告警里
    # 一旦带 ✅/emoji 等非 GBK 字符，logging 写日志就抛 UnicodeEncodeError 把启动炸掉
    # （2026-12-28 实测：'\u2705' can't encode）。强制 UTF-8 模式兜住。
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    try:
        # Break away from the launcher's job (if any) so the engine outlives whoever started us.
        return subprocess.Popen(
            command, cwd=str(root), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=base_flags | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0),
            startupinfo=startup, close_fds=True, env=env,
        )
    except (PermissionError, OSError):
        return subprocess.Popen(
            command, cwd=str(root), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=base_flags, startupinfo=startup, close_fds=True, env=env,
        )


# ── 引擎控制面（sidecar）────────────────────────────────────────────────────

def _port_owner_pids(port: int) -> list[int]:
    """netstat 找出 LISTENING 指定端口的 PID（用于杀掉非本启动器拉起的引擎）。"""
    if os.name != "nt":
        return []
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    pids: list[int] = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper().startswith("TCP") and parts[3].upper() == "LISTENING" \
                and parts[1].rsplit(":", 1)[-1] == str(port):
            try:
                pid = int(parts[4])
            except ValueError:
                continue
            if pid and pid not in pids:
                pids.append(pid)
    return pids


def _engine_cmdline_pids() -> list[int]:
    """兜底：netstat 无法归属 LISTENING 的 pid（owner 显示为 0）时，按命令行找引擎进程。

    匹配命令行含 main.py 的 python/pythonw 进程（ComfyUI 入口）。
    """
    if os.name != "nt":
        return []
    script = (
        "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" "
        "| Where-Object { $_.CommandLine -match 'main\\.py' } "
        "| ForEach-Object { $_.ProcessId }"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    pids: list[int] = []
    for raw in out.splitlines():
        raw = raw.strip()
        if raw.isdigit():
            pid = int(raw)
            if pid and pid not in pids:
                pids.append(pid)
    return pids


class EngineSidecar:
    """引擎本地控制面（127.0.0.1:47657）：供导演台顶栏按钮启停/重启/更新引擎。

    - GET  /status   → {ok, running, manualStop, updating, updateMessage}
      v0.44.18 起附带 updates:{director, comfy}（落后远端的提交数，None=未知）
    - POST /start    → 拉起引擎（手动停止后再次启动会清除停止标记）
    - POST /stop     → 杀掉引擎进程树；看门狗在用户再点「启动」前不会自动复活
    - POST /restart  → 杀 + 拉
    - POST /update   → 导演台插件 + ComfyUI 两个仓库 git pull --ff-only，
                       有引擎在跑时自动重启生效（v0.44.18 起覆盖两个仓库）
    """

    def __init__(self, launcher: "Launcher"):
        self.launcher = launcher
        self.manual_stop = False
        self.updating = False
        self.update_message = ""
        self._lock = threading.Lock()
        # v0.44.18：导演台插件 / ComfyUI 落后远端的提交数（None=未知）。
        # 后台线程每 5 分钟探测一次，前端据此决定「更新」按钮是否点亮。
        self.updates = {"director": None, "comfy": None}
        threading.Thread(target=self._update_check_loop, daemon=True).start()

    # ── 引擎操作 ──

    def is_running(self) -> bool:
        return server_alive(self.launcher.port)

    def start(self) -> dict:
        with self._lock:
            if self.is_running():
                return {"ok": True, "message": "引擎已在运行。"}
            self.manual_stop = False
            try:
                self.launcher.spawn_engine()
            except (OSError, ValueError) as exc:
                return {"ok": False, "message": f"启动失败：{exc}"}
        threading.Thread(target=self._wait_ready, daemon=True).start()
        return {"ok": True, "message": "正在启动引擎…"}

    def stop(self) -> dict:
        with self._lock:
            self.manual_stop = True
            killed = self.launcher.kill_engine()
        return {"ok": True, "message": "引擎已停止。" if killed else "引擎本来就不在运行。"}

    def restart(self) -> dict:
        with self._lock:
            self.manual_stop = False
            self.launcher.kill_engine()
            try:
                self.launcher.spawn_engine()
            except (OSError, ValueError) as exc:
                return {"ok": False, "message": f"重启失败：{exc}"}
        threading.Thread(target=self._wait_ready, daemon=True).start()
        return {"ok": True, "message": "正在重启引擎…"}

    # ── 更新探测（v0.44.18）─────────────────────────────────────────────────

    UPDATE_CHECK_INTERVAL = 300  # 秒

    def _repo_dirs(self) -> dict:
        """需要探测更新的两个 git 仓库：导演台插件自身 + ComfyUI 根目录。"""
        return {
            "director": Path(__file__).resolve().parents[1],
            "comfy": Path(self.launcher.config.get("comfy_root") or ""),
        }

    @staticmethod
    def _behind_count(repo: Path):
        """本地分支落后远端跟踪分支的提交数；无法判定（非仓库/离线/游离头）返回 None。"""
        try:
            if not (repo / ".git").exists():
                return None
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            def run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run(
                    ["git", "-C", str(repo), *args],
                    capture_output=True, text=True, timeout=90, errors="replace",
                    creationflags=flags,
                )

            branch = run("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
            if not branch or branch == "HEAD":
                return None
            if run("fetch", "origin", branch, "--quiet").returncode != 0:
                return None  # 离线等：保留上一次的值
            count = run("rev-list", "--count", f"HEAD..origin/{branch}").stdout.strip()
            return int(count) if count.isdigit() else None
        except Exception:
            return None

    def refresh_updates(self) -> None:
        for key, repo in self._repo_dirs().items():
            n = self._behind_count(repo)
            if n is not None:
                self.updates[key] = n

    def _update_check_loop(self) -> None:
        time.sleep(10)  # 避开启动高峰再发起网络请求
        while True:
            try:
                self.refresh_updates()
            except Exception:  # pragma: no cover - defensive
                pass
            time.sleep(self.UPDATE_CHECK_INTERVAL)

    def update(self) -> dict:
        if self.updating:
            return {"ok": True, "message": "更新已在进行中…"}
        self.updating = True
        self.update_message = ""
        threading.Thread(target=self._update_worker, daemon=True).start()
        return {"ok": True, "message": "正在拉取更新…"}

    def _wait_ready(self) -> None:
        timeout = int(self.launcher.config.get("startup_timeout") or STARTUP_TIMEOUT_SECONDS)
        started = time.monotonic()
        while not server_alive(self.launcher.port):
            proc = self.launcher.engine_proc
            if proc is not None and proc.poll() is not None:
                break
            if time.monotonic() - started > timeout:
                break
            time.sleep(1.5)

    def _update_worker(self) -> None:
        results: list[str] = []
        try:
            repos = self._repo_dirs()
            for label, repo in (("导演台插件", repos["director"]), ("ComfyUI", repos["comfy"])):
                if not (repo / ".git").is_dir():
                    results.append(f"{label}：非 git 仓库，跳过。")
                    continue
                proc = subprocess.run(
                    ["git", "-C", str(repo), "pull", "--ff-only"],
                    capture_output=True, text=True, timeout=600, errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                out = ((proc.stdout or "") + (proc.stderr or "")).strip()
                if proc.returncode != 0:
                    results.append(f"{label}：pull 失败（退出码 {proc.returncode}）：{out[-200:]}")
                else:
                    results.append(f"{label}：{out[-120:] or '已是最新。'}")
            self.update_message = "更新完成 — " + "；".join(results) + " 刷新页面后前端改动生效。"
            # v0.44.18：尊重手动停止 —— 引擎本来就没跑且是用户手动停的，就不擅自拉起。
            was_running = self.is_running()
            if was_running or not self.manual_stop:
                self.launcher.kill_engine()
                time.sleep(1.0)
                try:
                    self.launcher.spawn_engine()
                except (OSError, ValueError):
                    pass
                if was_running:
                    self._wait_ready()
                    self.update_message += " 引擎已重启生效。"
        except Exception as exc:  # pragma: no cover - defensive
            self.update_message = f"更新异常：{exc}"
        finally:
            self.updating = False
            # 更新落地后立即重探一次，让「更新」按钮马上熄灭。
            threading.Thread(target=self.refresh_updates, daemon=True).start()

    def status(self) -> dict:
        return {
            "ok": True,
            "running": self.is_running(),
            "manualStop": self.manual_stop,
            "updating": self.updating,
            "updateMessage": self.update_message,
            "updates": dict(self.updates),
            "error": getattr(self.launcher, "error", None),
        }

    # ── 更新内容清单（v0.46.1）──────────────────────────────────────────────

    @staticmethod
    def _changelog(repo: Path) -> list[str]:
        """本地落后远端的提交清单（短 hash + 标题，最多 50 条）；无法判定返回空表。"""
        try:
            if not (repo / ".git").exists():
                return []
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            def run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run(
                    ["git", "-C", str(repo), *args],
                    capture_output=True, text=True, timeout=90, errors="replace",
                    creationflags=flags,
                )

            branch = run("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
            if not branch or branch == "HEAD":
                return []
            run("fetch", "origin", branch, "--quiet")
            out = run("log", f"HEAD..origin/{branch}", "--pretty=format:%h %s", "--max-count=50").stdout
            return [ln.strip() for ln in out.splitlines() if ln.strip()][:50]
        except Exception:
            return []

    def changelogs(self) -> dict:
        repos = self._repo_dirs()
        return {
            "ok": True,
            "director": self._changelog(repos["director"]),
            "comfy": self._changelog(repos["comfy"]),
        }

    # ── HTTP 服务 ──

    def serve(self) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        sidecar = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # 静默
                pass

            def _send(self, payload: dict, code: int = 200) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "content-type")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self._send({"ok": True})

            def do_GET(self):
                path = (self.path or "").split("?")[0].rstrip("/") or "/"
                if path in ("/status", ""):
                    self._send(sidecar.status())
                elif path == "/startup":
                    body = _startup_page(sidecar.launcher.port, sidecar.launcher.url).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/changelog":
                    try:
                        self._send(sidecar.changelogs())
                    except Exception as exc:  # pragma: no cover - defensive
                        self._send({"ok": False, "message": str(exc)}, 500)
                else:
                    self._send({"ok": False, "message": "未知端点"}, 404)

            def do_POST(self):
                path = (self.path or "").split("?")[0].rstrip("/") or "/"
                handler = {"/start": sidecar.start, "/stop": sidecar.stop,
                           "/restart": sidecar.restart, "/update": sidecar.update}.get(path)
                if handler is None:
                    self._send({"ok": False, "message": "未知端点"}, 404)
                else:
                    try:
                        self._send(handler())
                    except Exception as exc:  # pragma: no cover - defensive
                        self._send({"ok": False, "message": str(exc)}, 500)

        ThreadingHTTPServer(("127.0.0.1", SIDECAR_PORT), Handler).serve_forever()


# ── 窗口 ────────────────────────────────────────────────────────────────────

_BROWSER_CANDIDATES = {
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"{local}\Google\Chrome\Application\chrome.exe",
    ],
}


def find_browser(preference: str) -> tuple[str, str | None]:
    """Return (mode, exe). mode is 'app' (chromeless window) or 'default' (system browser)."""
    preference = (preference or "auto").strip()
    order = ["edge", "chrome"] if preference == "auto" else [preference]
    for name in order:
        if name in ("default", ""):
            return "default", None
        if name in _BROWSER_CANDIDATES:
            for candidate in _BROWSER_CANDIDATES[name]:
                path = Path(candidate.format(local=os.environ.get("LOCALAPPDATA", "")))
                if path.is_file():
                    return "app", str(path)
            continue
        path = Path(name)
        if path.is_file():
            return "app", str(path)
    return "default", None


def open_window(url: str, mode: str, exe: str | None, profile_dir: str | None = None) -> None:
    if mode == "app" and exe:
        args = [exe, f"--app={url}", f"--window-size={WINDOW_SIZE}", "--window-position=40,40"]
        if profile_dir:
            try:
                Path(profile_dir).mkdir(parents=True, exist_ok=True)
            except OSError:
                profile_dir = None
            else:
                args.append(f"--user-data-dir={profile_dir}")
        _raise_director_window()

        def _spawn() -> None:
            subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                close_fds=True,
            )

        _spawn()
        if profile_dir:
            # Chromium with an already-locked --user-data-dir hands the URL off to
            # the existing process and exits immediately. If that process's window
            # is hidden/minimized/on another desktop, the user sees nothing ("打不开").
            for _ in range(6):
                if _director_windows():
                    return
                time.sleep(0.5)
            _clear_stale_profile_browsers(profile_dir)
            time.sleep(1.0)
            _spawn()
    else:
        webbrowser.open(url)


def _director_windows(include_hidden: bool = False) -> list[int]:
    """Return HWNDs of top-level director app windows (Windows only).

    include_hidden=True 连最小化/隐藏窗口一起计数——X 关闭拦截靠它区分
    「最小化」（HWND 还在）与「已关闭」（HWND 被销毁）。"""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    found: list[int] = []

    def _cb(hwnd: int, _lparam: int) -> bool:
        if not include_hidden and not user32.IsWindowVisible(hwnd):
            return True
        # 排除自己弹出的辅助窗口（关闭询问框/托盘消息窗），它们也以 APP_TITLE 为标题，
        # 不能被误当成「导演台主窗口」去捕获或置前。
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        cls_val = cls_buf.value
        if cls_val == TRAY_WND_CLASS or cls_val.startswith(CLOSE_DLG_CLASS):
            return True
        size = user32.GetWindowTextLengthW(hwnd)
        if size <= 0:
            return True
        buf = ctypes.create_unicode_buffer(size + 1)
        user32.GetWindowTextW(hwnd, buf, size + 1)
        title = buf.value.strip()
        if APP_TITLE in title or title == WINDOW_TITLE:
            found.append(hwnd)
        return True

    user32.EnumWindows(enum_proc(_cb), 0)
    return found


def _raise_director_window() -> bool:
    """Restore and focus an existing director window so a profile handoff is visible."""
    hwnds = _director_windows()
    if not hwnds:
        return False
    import ctypes

    user32 = ctypes.windll.user32
    for hwnd in hwnds:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    return True


def _clear_stale_profile_browsers(profile_dir: str) -> None:
    """Kill only Edge/Chrome processes holding our dedicated profile with no visible window."""
    if os.name != "nt" or not profile_dir:
        return
    ps = (
        "$p=[regex]::Escape($env:XND_PROFILE); "
        "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' OR Name='chrome.exe'\" | "
        "Where-Object { $_.CommandLine -match '--user-data-dir' -and $_.CommandLine -match $p } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            env={**os.environ, "XND_PROFILE": profile_dir},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=10,
            check=False,
        )
    except Exception:
        pass


def resolve_profile_dir(config: dict) -> str | None:
    """独立浏览器配置目录（--user-data-dir）。

    默认给导演台窗口一个专属 profile（%LOCALAPPDATA%\\xiaoneng-director\\edge-profile），
    与用户日常浏览用的 Edge 默认 profile 隔离：默认 profile 的磁盘缓存一旦损坏
    （崩溃写入截断等），前端扩展模块 import 失败，启动页会永远停在
    「正在载入导演台界面…」。专属 profile 把这类损坏限制在导演台自身。
    config.json 里 "browser_profile_dir": "default" 可改回浏览器自带 profile；
    填具体路径则用该路径。
    """
    raw = str(config.get("browser_profile_dir") or "").strip()
    if raw.lower() == "default":
        return None
    if raw:
        return raw
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return str(Path(local) / "xiaoneng-director" / "edge-profile")


# ── 托盘图标与 X 关闭拦截 ────────────────────────────────────────────────────
# 点导演台窗口的 X 不再「直接消失」：看门线程发现窗口消失后弹询问框——
# 最小化到托盘（默认）还是彻底关闭。托盘用 Shell_NotifyIcon + 隐藏消息窗口
# 实现（零第三方依赖，与小能AI管理平台 tray.pyw 同一套 ctypes 写法）；
# 双击托盘图标或右键菜单可重新打开导演台窗口。

TRAY_WND_CLASS = "XiaoNengDirectorTrayClass"
TRAY_WM_APP = 0x8001
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203
WM_COMMAND = 0x0111
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
TPM_LEFTALIGN, TPM_RETURNCMD = 0x0000, 0x0100
ID_TRAY_OPEN = 9001
ID_TRAY_RESTART = 9002
ID_TRAY_QUIT = 9003
MB_YESNO, MB_ICONQUESTION, MB_TOPMOST = 0x0004, 0x0020, 0x40000
IDYES = 6


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
        ("uFlags", wt.UINT), ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256), ("uTimeout", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
        ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT), ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HICON),
        ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND), ("message", wt.UINT), ("wParam", wt.WPARAM),
        ("lParam", wt.LPARAM), ("time", wt.DWORD), ("pt", wt.POINT),
    ]


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


def _tray_signatures() -> None:
    """一次性设置 64 位安全签名（不设 lparam 会溢出成 32 位）。"""
    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    kernel32 = ctypes.windll.kernel32
    user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_longlong
    user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
    user32.CreateWindowExW.restype = wt.HWND
    user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    user32.RegisterClassW.restype = wt.ATOM
    user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int,
                                  ctypes.c_int, wt.UINT]
    user32.LoadImageW.restype = wt.HICON
    user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
    user32.LoadIconW.restype = wt.HICON
    user32.CreatePopupMenu.restype = wt.HMENU
    user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_void_p, wt.LPCWSTR]
    user32.AppendMenuW.restype = wt.BOOL
    user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wt.HWND, ctypes.c_void_p]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.DestroyMenu.argtypes = [wt.HMENU]
    user32.GetCursorPos.argtypes = [ctypes.c_void_p]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.GetMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT]
    user32.GetMessageW.restype = ctypes.c_longlong
    user32.TranslateMessage.argtypes = [ctypes.c_void_p]
    user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
    user32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.UINT]
    user32.MessageBoxW.restype = ctypes.c_int
    shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.c_void_p]
    shell32.Shell_NotifyIconW.restype = wt.BOOL
    kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wt.HINSTANCE


def _load_tray_icon() -> int:
    """托盘图标：优先启动器目录的 XiaonengDirector.ico，缺失回退系统默认。"""
    user32 = ctypes.windll.user32
    ico = app_dir() / "XiaonengDirector.ico"
    if ico.is_file():
        handle = user32.LoadImageW(None, str(ico), 1, 0, 0, 0x10)  # IMAGE_ICON + LR_LOADFROMFILE
        if handle:
            return handle
    return user32.LoadIconW(None, 32512) or 0  # IDI_APPLICATION


CLOSE_DLG_CLASS = "XiaoNengCloseChoiceClass"
_CLOSE_DLG_SEQ = 0
_CLOSE_DLG_PROCS: list = []  # 注册过的窗口类回调必须常驻到进程退出，否则第二次弹框回调悬空
WM_CREATE, WM_DESTROY, WM_KEYDOWN, WM_CLOSE = 0x0001, 0x0002, 0x0100, 0x0010
WM_SETFONT = 0x0030
VK_RETURN, VK_ESCAPE = 0x0D, 0x1B
IDCANCEL = 2
ID_DLG_YES, ID_DLG_NO = 9101, 9102
WS_POPUP, WS_CAPTION, WS_SYSMENU, WS_VISIBLE = 0x80000000, 0x00C00000, 0x00080000, 0x10000000
WS_CHILD, WS_TABSTOP = 0x40000000, 0x00010000
BS_DEFPUSHBUTTON, BS_PUSHBUTTON = 0x00000001, 0x00000000
SS_LEFT, SS_NOPREFIX = 0x00000000, 0x00000080


def ask_close_choice(owner_hwnd: int | None = None) -> bool | None:
    """X 关闭询问框（自绘 Win32 窗口，标题栏自带右上角 X）：
    True＝最小化到托盘，False＝彻底关闭，None＝点 X / Esc 取消（页面保持打开）。
    询问框是导演台窗口的附属窗口：优先贴在窗口右侧/下方，不遮住页面主体。"""
    _tray_signatures()
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    gdi32 = ctypes.windll.gdi32
    user32.LoadCursorW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
    user32.LoadCursorW.restype = wt.HICON
    user32.GetSysColorBrush.argtypes = [ctypes.c_int]
    user32.GetSysColorBrush.restype = wt.HBRUSH
    user32.GetDpiForWindow.argtypes = [wt.HWND]
    user32.GetDpiForWindow.restype = wt.UINT
    user32.GetDpiForSystem.restype = wt.UINT
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.AdjustWindowRectEx.argtypes = [ctypes.c_void_p, wt.DWORD, wt.BOOL, wt.DWORD]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.c_void_p]
    user32.GetClientRect.argtypes = [wt.HWND, ctypes.c_void_p]
    user32.IsWindow.argtypes = [wt.HWND]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.SetFocus.argtypes = [wt.HWND]
    user32.DestroyWindow.argtypes = [wt.HWND]
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.SendMessageW.restype = ctypes.c_longlong
    gdi32.GetStockObject.argtypes = [ctypes.c_int]
    gdi32.GetStockObject.restype = ctypes.c_void_p

    owner = owner_hwnd if owner_hwnd and user32.IsWindow(owner_hwnd) else None
    try:
        # 本进程是 DPI 无感知的（PyInstaller 默认清单）：所有窗口尺寸本来就按 96 DPI
        # 虚拟坐标计算、由系统统一缩放。若再按 owner（浏览器，感知 DPI）的物理 DPI
        # 乘一次，询问框会被放大 1.5 倍且字号/按钮失调。
        user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        ctx = user32.GetThreadDpiAwarenessContext()
        user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.GetAwarenessFromDpiAwarenessContext.restype = ctypes.c_int
        unaware = (not ctx) or user32.GetAwarenessFromDpiAwarenessContext(ctx) == 0
        dpi = 96 if unaware else (user32.GetDpiForWindow(owner) if owner else user32.GetDpiForSystem())
    except Exception:
        dpi = 96
    scale = (dpi or 96) / 96.0
    st: dict = {"choice": None, "dlg": None, "yes": None, "no": None}

    def _mk(cls: str, text: str, style: int, x: int, y: int, w: int, h: int, cid: int = 0):
        return user32.CreateWindowExW(
            0, cls, text, WS_CHILD | WS_VISIBLE | style, x, y, w, h,
            st["dlg"], cid, kernel32.GetModuleHandleW(None), None)

    def _build(hwnd: int) -> None:
        st["dlg"] = hwnd
        rc = wt.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rc))
        cw, ch = rc.right, rc.bottom
        s = scale
        pad = int(20 * s)
        font = gdi32.GetStockObject(17)  # DEFAULT_GUI_FONT
        text = ("要关闭小能·导演台吗？\n\n"
                "是 ＝ 最小化到托盘：窗口收进托盘，程序继续在后台运行，\n"
                "　　双击托盘图标可随时重新打开。\n\n"
                "否 ＝ 彻底关闭：停止生成引擎并退出启动器。\n\n"
                "右上角 × ＝ 取消，导演台保持打开。")
        lbl = _mk("STATIC", text, SS_LEFT | SS_NOPREFIX, pad, int(14 * s),
                  cw - 2 * pad, int(152 * s))
        btn_w, btn_h = int(214 * s), int(34 * s)
        by = ch - btn_h - int(18 * s)
        st["yes"] = _mk("BUTTON", "是（最小化到托盘）", BS_DEFPUSHBUTTON | WS_TABSTOP,
                        pad, by, btn_w, btn_h, ID_DLG_YES)
        st["no"] = _mk("BUTTON", "否（彻底关闭）", BS_PUSHBUTTON | WS_TABSTOP,
                       cw - pad - btn_w, by, btn_w, btn_h, ID_DLG_NO)
        for h_ in (lbl, st["yes"], st["no"]):
            if h_:
                user32.SendMessageW(h_, WM_SETFONT, font, 1)

    def _wndproc(hwnd, msg, wparam, lparam):
        if msg == WM_CREATE:
            _build(hwnd)
            return 0
        if msg == WM_COMMAND:
            cid = wparam & 0xFFFF
            if cid == ID_DLG_YES:
                st["choice"] = True
                user32.DestroyWindow(hwnd)
                return 0
            if cid == ID_DLG_NO:
                st["choice"] = False
                user32.DestroyWindow(hwnd)
                return 0
            if cid == IDCANCEL:
                st["choice"] = None
                user32.DestroyWindow(hwnd)
                return 0
            return 0
        if msg == WM_CLOSE:
            # 标题栏右上角 X ＝ 取消关闭：保留导演台页面
            st["choice"] = None
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # 每次弹框注册一个新的窗口类：窗口过程闭包绑定本次的 st/_build，沿用旧类会
    # 把消息送进上一次（已返回）的闭包里，导致第二次弹框创建失败。
    global _CLOSE_DLG_SEQ
    _CLOSE_DLG_SEQ += 1
    cls_name = f"{CLOSE_DLG_CLASS}_{_CLOSE_DLG_SEQ}"
    proc = WNDPROC(_wndproc)
    _CLOSE_DLG_PROCS.append(proc)
    wc = WNDCLASSW()
    wc.style = 0
    wc.lpfnWndProc = ctypes.cast(proc, ctypes.c_void_p)
    wc.hInstance = kernel32.GetModuleHandleW(None)
    wc.hIcon = _load_tray_icon()
    wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
    wc.hbrBackground = user32.GetSysColorBrush(15)  # COLOR_BTNFACE
    wc.lpszClassName = cls_name
    if not user32.RegisterClassW(ctypes.byref(wc)):
        return None
    style = WS_POPUP | WS_CAPTION | WS_SYSMENU | WS_VISIBLE
    cw, ch = int(520 * scale), int(236 * scale)
    rc = wt.RECT(0, 0, cw, ch)
    user32.AdjustWindowRectEx(ctypes.byref(rc), style, False, 0)
    ww, wh = rc.right - rc.left, rc.bottom - rc.top
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    gap = int(16 * scale)
    x, y = (sw - ww) // 2, (sh - wh) // 2
    if owner:
        ar = wt.RECT()
        if user32.GetWindowRect(owner, ctypes.byref(ar)):
            # 先试窗口右侧（不遮页面），再试窗口下方，最后才内嵌右下角
            x, y = ar.right + gap, ar.bottom - wh
            if x + ww > sw or y < 0:
                x, y = ar.right - ww, ar.bottom + gap
                if y + wh > sh or x < 0:
                    x = ar.right - ww - int(28 * scale)
                    y = ar.bottom - wh - int(28 * scale)
            x, y = max(0, x), max(0, y)
    dlg = user32.CreateWindowExW(0, cls_name, APP_TITLE, style, x, y, ww, wh,
                                 owner, None, kernel32.GetModuleHandleW(None), None)
    if not dlg:
        # 弹框没建出来绝不能当成「彻底关闭」（False），否则会误杀引擎并退出启动器
        return None
    # 临时置顶并抢前台：弹框是在后台线程里建的，系统可能拒绝 SetForegroundWindow，
    # 不置顶的话用户点了 X 却看不见询问框；显示后再恢复普通层级。
    try:
        user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wt.UINT]
        swp = 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        user32.SetWindowPos(dlg, wt.HWND(-1), 0, 0, 0, 0, swp)  # HWND_TOPMOST
        user32.SetForegroundWindow(dlg)
        user32.SetWindowPos(dlg, wt.HWND(-2), 0, 0, 0, 0, swp)  # HWND_NOTOPMOST
    except Exception:
        user32.SetForegroundWindow(dlg)
    if st["yes"]:
        user32.SetFocus(st["yes"])
    msg = MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_KEYDOWN and msg.hwnd == dlg:
            if msg.wParam == VK_ESCAPE:
                user32.PostMessageW(dlg, WM_COMMAND, IDCANCEL, 0)
                continue
            if msg.wParam == VK_RETURN:
                user32.PostMessageW(dlg, WM_COMMAND, ID_DLG_YES, 0)
                continue
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return st["choice"]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WH_MOUSE_LL = 14
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202


class CloseClickGuard:
    """低级鼠标钩子：点到导演台窗口右上角 X 时把这次点击吃掉、直接弹询问框，
    浏览器窗口与页面保持原样（不关闭、不重载）。钩子装在跑消息循环的托盘线程上。"""

    def __init__(self, launcher: "Launcher"):
        self.launcher = launcher
        self.hook = None
        self._proc = HOOKPROC(self._hook_proc)
        self._swallow_up_until = 0.0
        self._dbg_until = 0.0
        self._err_log_until = 0.0

    def install(self) -> bool:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, wt.HINSTANCE, wt.DWORD]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
        user32.CallNextHookEx.restype = ctypes.c_longlong
        user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        user32.GetAncestor.restype = wt.HWND
        user32.WindowFromPoint.argtypes = [wt.POINT]
        user32.WindowFromPoint.restype = wt.HWND
        user32.GetWindowRect.argtypes = [wt.HWND, ctypes.c_void_p]
        user32.IsWindow.argtypes = [wt.HWND]
        user32.IsIconic.argtypes = [wt.HWND]
        user32.GetDpiForWindow.argtypes = [wt.HWND]
        user32.GetDpiForWindow.restype = wt.UINT
        user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.GetAwarenessFromDpiAwarenessContext.restype = ctypes.c_int
        self.hook = user32.SetWindowsHookExW(
            WH_MOUSE_LL, ctypes.cast(self._proc, ctypes.c_void_p), kernel32.GetModuleHandleW(None), 0)
        return bool(self.hook)

    def _visible_rect(self, hwnd: int):
        """窗口的可见外框，统一为物理像素（与低级钩子的 pt 同一量纲）。"""
        user32 = ctypes.windll.user32
        rc = wt.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return None
        try:
            dwm = ctypes.windll.dwmapi
            dwm.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
            ext = wt.RECT()
            if dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(ext), ctypes.sizeof(ext)) == 0:
                if ext.right > ext.left and ext.bottom > ext.top:
                    return ext
        except Exception:
            pass
        # GetWindowRect 在 DPI 无感知进程里返回虚拟化的逻辑坐标；DWM 外框返回物理像素。
        try:
            if not self._dpi_aware():
                dpi = int(user32.GetDpiForWindow(hwnd) or 96)
                f = dpi / 96.0
                if f != 1.0:
                    rc.left, rc.top, rc.right, rc.bottom = (
                        int(round(rc.left * f)), int(round(rc.top * f)),
                        int(round(rc.right * f)), int(round(rc.bottom * f)))
        except Exception:
            pass
        return rc

    @staticmethod
    def _dpi_aware() -> bool:
        try:
            user32 = ctypes.windll.user32
            ctx = user32.GetThreadDpiAwarenessContext()
            return bool(ctx) and user32.GetAwarenessFromDpiAwarenessContext(ctx) != 0
        except Exception:
            return False

    def _hook_proc(self, nCode, wParam, lParam):
        try:
            if nCode == 0 and self._on_mouse(wParam, lParam):
                return 1
        except Exception as exc:  # noqa: BLE001
            try:
                now = time.monotonic()
                if now > self._err_log_until:
                    self._err_log_until = now + 5.0
                    self.launcher.watchdog_log(f"guard error: {exc!r}")
            except Exception:
                pass
        return ctypes.windll.user32.CallNextHookEx(self.hook, nCode, wParam, lParam)

    def _on_mouse(self, wparam, lparam) -> bool:
        now = time.monotonic()
        if wparam == WM_LBUTTONUP:
            if now <= self._swallow_up_until:
                self._swallow_up_until = 0.0
                return True
            return False
        if wparam != WM_LBUTTONDOWN:
            return False
        launcher = self.launcher
        if launcher._shutting_down:
            return False
        hwnd = launcher._ui_hwnd
        if not hwnd:
            return False
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd):
            return False
        info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        pt = info.pt  # 低级钩子的 pt 恒为物理像素
        try:
            dpi = int(user32.GetDpiForWindow(hwnd) or 96)
        except Exception:
            dpi = 96
        # 进程清单可能无感知（WindowFromPoint 用虚拟化逻辑坐标），也可能感知（物理坐标）：
        # 命中点按本进程的清单折算；外框 rc 统一用物理像素，与 pt 直接比较。
        aware = self._dpi_aware()
        if aware:
            hit_pt = wt.POINT(pt.x, pt.y)
        else:
            hit_pt = wt.POINT(int(round(pt.x * 96.0 / dpi)), int(round(pt.y * 96.0 / dpi)))
        hit = user32.WindowFromPoint(hit_pt)
        rc = self._visible_rect(hwnd)
        root = user32.GetAncestor(hit, 2) if hit else 0
        if not hit or root != hwnd or rc is None:
            return False
        # 标题栏关闭按钮：Edge/Chromium 窗口右上角约 46×32 逻辑像素，按 dpi 换算成物理像素
        s = dpi / 96.0
        btn_w, cap_h = int(round(52 * s)), int(round(36 * s))
        if rc.right - btn_w <= pt.x <= rc.right and rc.top <= pt.y <= rc.top + cap_h:
            self._swallow_up_until = now + 0.8
            if not launcher._dialog_open:
                launcher.watchdog_log(f"guard: intercepted X click at phys=({pt.x},{pt.y}) hwnd={hwnd}")
                threading.Thread(target=launcher.request_close_prompt,
                                 kwargs={"owner_hwnd": hwnd}, daemon=True).start()
            return True
        return False


class DirectorTray:
    """系统托盘图标 + 隐藏消息窗口；消息循环跑在独立后台线程。"""

    def __init__(self, launcher: "Launcher"):
        self.launcher = launcher
        self.hwnd = None
        self._ready = threading.Event()
        self._install_ok = False
        self._proc = WNDPROC(self._on_message)  # 持引用防回调被 GC 回收

    def install(self) -> bool:
        _tray_signatures()
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32
        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = ctypes.cast(self._proc, ctypes.c_void_p)
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.lpszClassName = TRAY_WND_CLASS
        if not user32.RegisterClassW(ctypes.byref(wc)):
            if ctypes.get_last_error() != 1410:  # ERROR_CLASS_ALREADY_EXISTS
                return False
        self.hwnd = user32.CreateWindowExW(
            0, TRAY_WND_CLASS, APP_TITLE, 0, 0, 0, 0, 0, None, None, wc.hInstance, None)
        self.launcher.watchdog_log(
            f"tray CreateWindowExW hwnd={self.hwnd} lasterr={ctypes.get_last_error()}")
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = TRAY_WM_APP
        nid.hIcon = _load_tray_icon()
        nid.szTip = f"{APP_TITLE}（运行中）"[:127]
        added = bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))
        self.launcher.watchdog_log(f"tray Shell_NotifyIconW added={added}")
        return added

    def set_tip(self, tip: str) -> None:
        if not self.hwnd:
            return
        _tray_signatures()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_TIP
        nid.szTip = tip[:127]
        ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def remove(self) -> None:
        if not self.hwnd:
            return
        _tray_signatures()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        ctypes.windll.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        ctypes.windll.user32.PostMessageW(self.hwnd, 0x0012, 0, 0)  # WM_CLOSE → 退出消息循环

    def run_loop(self) -> None:
        # 窗口必须在跑消息循环的这条线程上创建：PostMessage 进的是
        # 「创建窗口的线程」的队列，若窗口建在调用线程而循环在别的线程，
        # 托盘消息（双击/右键）永远没人取。
        ok = self.install()
        self._install_ok = bool(ok)
        self._ready.set()
        if not ok:
            return
        try:
            guard_ok = bool(self.launcher.guard is not None and self.launcher.guard.install())
            self.launcher.watchdog_log(f"guard mouse hook installed={guard_ok}")
        except Exception as exc:  # noqa: BLE001
            self.launcher.watchdog_log(f"guard install failed: {exc}")
        user32 = ctypes.windll.user32
        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _on_message(self, h: int, msg: int, wparam: int, lparam: int) -> int:
        user32 = ctypes.windll.user32
        self.launcher.watchdog_log(f"tray msg hwnd={h} msg={msg:#x} lparam={lparam:#x}")
        if msg == TRAY_WM_APP:
            code = lparam & 0xFFFF
            if code == WM_RBUTTONUP:
                self._show_menu(h)
                return 0
            if code == WM_LBUTTONDBLCLK:
                self.launcher.open_ui_window()
                return 0
            return 0
        if msg == WM_COMMAND:
            self._handle_cmd(wparam & 0xFFFF)
            return 0
        return user32.DefWindowProcW(h, msg, wparam, lparam)

    def _show_menu(self, h: int) -> None:
        user32 = ctypes.windll.user32
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, 0, ID_TRAY_OPEN, "打开导演台")
        user32.AppendMenuW(menu, 0, ID_TRAY_RESTART, "重启生成引擎")
        user32.AppendMenuW(menu, 0, ID_TRAY_QUIT, "彻底关闭")
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(h)
        cmd = user32.TrackPopupMenu(menu, TPM_LEFTALIGN | TPM_RETURNCMD, pt.x, pt.y, 0, h, None)
        user32.DestroyMenu(menu)
        if cmd:
            self._handle_cmd(cmd)
        user32.PostMessageW(h, 0x0128, 0, 0)  # WM_NULL 消菜单

    def _handle_cmd(self, cmd: int) -> None:
        if cmd == ID_TRAY_OPEN:
            self.launcher.open_ui_window()
        elif cmd == ID_TRAY_RESTART:
            threading.Thread(target=self._restart_engine, daemon=True).start()
        elif cmd == ID_TRAY_QUIT:
            self.launcher.shutdown_all()

    def _restart_engine(self) -> None:
        launcher = self.launcher
        launcher.report("托盘菜单：重启生成引擎…")
        try:
            launcher.kill_engine()
            launcher.spawn_engine()
            launcher.report("生成引擎已重启。")
        except Exception as exc:
            launcher.report(f"引擎重启失败：{exc}")


# ── 启动流程 ────────────────────────────────────────────────────────────────

class Launcher:
    def __init__(self, config: dict):
        self.config = config
        self.port = int(config.get("port") or DEFAULT_PORT)
        self.url = f"http://127.0.0.1:{self.port}/xiaoneng-director"
        self.log_path = app_dir() / "logs" / "launcher-server.log"
        self.error: str | None = None
        self._watchdog_lock = None
        self.engine_proc: subprocess.Popen | None = None
        self._proc_lock = threading.Lock()
        self.sidecar = EngineSidecar(self)
        self._tray = None            # DirectorTray，open_ui 主实例才创建
        self._shutting_down = False  # shutdown_all 置位：看门狗/拦截线程据此退出
        self._ui_hwnd = None         # 导演台窗口句柄（watcher 捕获/重捕）
        self._need_capture = False   # True＝等待 watcher 重新捕获窗口句柄
        self._cap_thread = None      # 捕获用枚举线程（带超时保护，防冻结包 EnumWindows 挂死）
        self.guard = CloseClickGuard(self)  # 低级鼠标钩子：点 X 先弹框，页面保持不关
        self._dialog_open = False    # 询问框是否正在显示
        self._prompt_lock = threading.Lock()
        self._tray_minimizing = False      # True＝用户选了「是」，正在主动关窗进托盘
        self._prompt_after_capture = False  # True＝页面被重开后，捕获到新句柄即弹询问框

    def report(self, message: str) -> None:
        print(f"[launcher] {message}", file=sys.stderr, flush=True)

    def watchdog_log(self, message: str) -> None:
        line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + message
        print(f"[launcher] {message}", file=sys.stderr, flush=True)
        try:
            log_dir = self.log_path.parent
            log_dir.mkdir(parents=True, exist_ok=True)
            with (log_dir / "launcher-watchdog.log").open("a", encoding="utf-8") as fp:
                fp.write(line + "\n")
        except OSError:
            pass

    def spawn_engine(self) -> subprocess.Popen:
        """拉起引擎并记录进程句柄（sidecar 停止/看门狗重启共用）。"""
        proc = start_server(self.config, self.log_path)
        with self._proc_lock:
            self.engine_proc = proc
        return proc

    def kill_engine(self) -> bool:
        """停止引擎进程树。优先杀自己拉起的进程；否则按端口找占用者；
        netstat 归属不到 pid 时（LISTENING owner 显示为 0）再按命令行兜底。"""
        with self._proc_lock:
            proc = self.engine_proc
        pids: list[int] = []
        if proc is not None and proc.poll() is None:
            pids.append(proc.pid)
        else:
            pids.extend(_port_owner_pids(self.port))
            if not pids:
                pids.extend(_engine_cmdline_pids())
        if not pids:
            return False
        if os.name == "nt":
            for pid in pids:
                try:
                    subprocess.run(
                        ["taskkill", "/PID", str(pid), "/T", "/F"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30, check=False,
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
        else:
            for pid in pids:
                try:
                    os.kill(pid, 15)
                except OSError:
                    pass
        deadline = time.monotonic() + 15
        while server_alive(self.port) and time.monotonic() < deadline:
            time.sleep(0.5)
        with self._proc_lock:
            self.engine_proc = None
        return True

    def open_ui_window(self) -> None:
        """（重新）打开导演台窗口：托盘双击 / 托盘菜单入口。"""
        mode, exe = find_browser(self.config.get("browser", "auto"))
        profile = resolve_profile_dir(self.config)
        url = self.url if server_alive(self.port) else f"http://127.0.0.1:{SIDECAR_PORT}/startup"
        open_window(url, mode, exe, profile)
        self._ui_hwnd = None
        self._need_capture = True

    def shutdown_all(self) -> None:
        """彻底关闭：停引擎、删托盘图标、结束进程（os._exit 跳过解释器收尾）。"""
        self._shutting_down = True
        hwnd = self._ui_hwnd
        if hwnd:
            try:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # 一并关掉导演台窗口
            except Exception:
                pass
        try:
            self.kill_engine()
        except Exception:
            pass
        if self._tray is not None:
            try:
                self._tray.remove()
            except Exception:
                pass
        os._exit(0)

    def request_close_prompt(self, owner_hwnd: int | None = None) -> None:
        """弹出关闭询问框（非阻塞地跑在调用线程里，通常由独立线程调用）。
        是 → 主动关窗、驻留托盘；否 → 彻底关闭；右上角 X / Esc → 取消，页面保持打开。"""
        with self._prompt_lock:
            if self._shutting_down or self._dialog_open:
                return
            self._dialog_open = True
        try:
            hwnd = owner_hwnd or self._ui_hwnd
            choice = ask_close_choice(owner_hwnd=hwnd)
            if choice is True:
                self.watchdog_log("user chose minimize-to-tray.")
                alive = bool(hwnd) and bool(ctypes.windll.user32.IsWindow(hwnd))
                if alive:
                    self._tray_minimizing = True
                    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
                else:
                    self._ui_hwnd = None
                    self._need_capture = False
                    self.report("导演台窗口已关闭，驻留托盘（双击托盘图标可重新打开）。")
                    if self._tray is not None:
                        self._tray.set_tip(f"{APP_TITLE}（托盘驻留）")
            elif choice is False:
                self.watchdog_log("user chose quit.")
                self.shutdown_all()
            else:
                self.watchdog_log("user dismissed close choice; page stays open.")
        finally:
            self._dialog_open = False

    def _reopen_page_for_prompt(self) -> None:
        """窗口被非点击 X 的途径关掉（Alt+F4/任务栏/钩子失效）后：
        先把导演台页面重新打开保持可见，watcher 捕获到新句柄后再弹询问框。"""
        self._ui_hwnd = None
        self._need_capture = True
        self._prompt_after_capture = True

        def _run() -> None:
            try:
                mode, exe = find_browser(self.config.get("browser", "auto"))
                profile = resolve_profile_dir(self.config)
                url = self.url if server_alive(self.port) else f"http://127.0.0.1:{SIDECAR_PORT}/startup"
                open_window(url, mode, exe, profile)
            except Exception as exc:  # noqa: BLE001
                self.watchdog_log(f"reopen page failed: {exc}")

        threading.Thread(target=_run, daemon=True).start()

    def _capture_ui_hwnd(self):
        """捕获导演台窗口句柄。枚举放独立线程并 join 超时：冻结包里
        EnumWindows＋跨进程 GetWindowTextW 偶发挂死，不能让它卡住 watcher。"""
        th = self._cap_thread
        if th is not None and th.is_alive():
            return None
        box: dict = {}

        def _run() -> None:
            try:
                box["r"] = _director_windows()
            except BaseException as exc:  # noqa: BLE001
                box["e"] = exc

        th = threading.Thread(target=_run, daemon=True)
        self._cap_thread = th
        th.start()
        th.join(3.0)
        if th.is_alive():
            self.watchdog_log("capture: enum timed out (frozen EnumWindows hang)")
            return None
        hwnds = box.get("r") or []
        return hwnds[0] if hwnds else None

    def watch_window_close(self) -> None:
        """X 关闭拦截：
        主路径＝CloseClickGuard 低级鼠标钩子在点击 X 时直接吃掉点击并弹询问框，
        浏览器窗口与页面保持原样（不关闭、不重载）。
        兜底＝窗口被其它途径（Alt+F4/任务栏关闭/钩子失效）销毁时，
        先把导演台页面重新打开保持可见，再在页面之上弹询问框。
        稳态检测只用 IsWindow（内核对象检查，零枚举零 SendMessage）；
        窗口句柄靠启动后/托盘重开后一次性捕获（带超时保护）。
        最小化时 HWND 仍在 → 不弹框，语义与原枚举版一致。"""
        ui_hwnd = self._ui_hwnd
        self.watchdog_log(f"watcher start; ui_hwnd={ui_hwnd}")
        last_present = bool(ui_hwnd)
        while not self._shutting_down:
            time.sleep(0.25)
            ui_hwnd = self._ui_hwnd  # 每tick重读：托盘重开后句柄会换新
            if ui_hwnd is None and self._need_capture:
                ui_hwnd = self._capture_ui_hwnd()
                if ui_hwnd is not None:
                    self._ui_hwnd = ui_hwnd
                    self._need_capture = False
                    self.watchdog_log(f"watcher captured ui_hwnd={ui_hwnd}")
                    last_present = True
                    if self._prompt_after_capture:
                        self._prompt_after_capture = False
                        self.watchdog_log("watcher: page reopened; asking close choice.")
                        threading.Thread(target=self.request_close_prompt,
                                         kwargs={"owner_hwnd": ui_hwnd}, daemon=True).start()
                    continue
                time.sleep(1.0)  # 还没捕获到（浏览器冷启动等），退避重试
                continue
            present = bool(ui_hwnd) and bool(ctypes.windll.user32.IsWindow(ui_hwnd))
            if present != last_present:
                self.watchdog_log(f"watcher presence changed: {present} (hwnd={ui_hwnd})")
            if present:
                last_present = True
                continue
            if not last_present:
                continue
            time.sleep(0.4)  # 滤掉瞬时漏检，避免把抖动当成关闭
            if self._shutting_down:
                return
            if ui_hwnd and ctypes.windll.user32.IsWindow(ui_hwnd):
                last_present = True
                continue
            if self._tray_minimizing:
                # 用户在询问框里选了「是」→ 我们主动关窗进托盘，不再追问
                self.watchdog_log("watcher: window closed by choice (minimize-to-tray).")
                self._tray_minimizing = False
                last_present = False
                self._ui_hwnd = None
                self._need_capture = False
                self.report("导演台窗口已关闭，驻留托盘（双击托盘图标可重新打开）。")
                if self._tray is not None:
                    self._tray.set_tip(f"{APP_TITLE}（托盘驻留）")
                continue
            # 非点击 X 的关闭：页面被浏览器关掉，先重开页面保持可见，再弹询问框
            self.watchdog_log("watcher: window gone unexpectedly; reopening page before asking close choice.")
            self._reopen_page_for_prompt()
            last_present = False
            continue

    def _serve_sidecar(self) -> None:
        try:
            self.sidecar.serve()
        except OSError as exc:
            self.report(f"引擎控制服务（端口 {SIDECAR_PORT}）启动失败：{exc}")
        except Exception:  # pragma: no cover - defensive
            pass

    def _claim_watchdog(self) -> bool:
        """单实例锁：固定端口 bind 成功者担任看门狗，避免多开启动器重复监控。"""
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", WATCHDOG_LOCK_PORT))
            sock.listen(1)
        except OSError:
            sock.close()
            return False
        self._watchdog_lock = sock  # 持有到进程结束即释放
        return True

    def watch_engine(self, pre_claimed: bool | None = None) -> None:
        """常驻看门狗：引擎崩溃/退出后自动拉起，让前端「等待恢复」能真正重连。"""
        claimed = self._claim_watchdog() if pre_claimed is None else pre_claimed
        if not claimed:
            return
        fails = 0
        timeout = int(self.config.get("startup_timeout") or STARTUP_TIMEOUT_SECONDS)
        while fails <= WATCHDOG_MAX_FAILS:
            time.sleep(WATCHDOG_POLL_S)
            if server_alive(self.port):
                fails = 0
                continue
            time.sleep(WATCHDOG_GRACE_S)
            if server_alive(self.port):
                fails = 0
                continue
            if self.sidecar.manual_stop:
                continue  # 用户通过顶栏「停止」手动停了引擎：看门狗不再自动复活
            fails += 1
            self.watchdog_log(f"生成引擎离线（疑似崩溃），第 {fails} 次自动重启…")
            try:
                process = self.spawn_engine()
            except (OSError, ValueError) as exc:
                self.watchdog_log(f"重启失败：{exc}")
                continue
            started = time.monotonic()
            while not server_alive(self.port):
                if process.poll() is not None:
                    break
                if time.monotonic() - started > timeout:
                    break
                time.sleep(1.5)
            if server_alive(self.port):
                self.watchdog_log("引擎已恢复。")
                fails = 0
            else:
                self.watchdog_log("本次重启窗口内引擎未就绪。")
        self.watchdog_log(f"连续 {WATCHDOG_MAX_FAILS} 次重启失败，看门狗退出；详情见 launcher-server.log。")

    def run(self, open_ui: bool = True) -> bool:
        timeout = int(self.config.get("startup_timeout") or STARTUP_TIMEOUT_SECONDS)
        # v0.46.x 提速：先拉起控制面（sidecar）并立即开窗口——
        # 引擎未就绪时窗口显示品牌启动页，就绪后自动跳转导演台，
        # 用户双击后几秒内就能看到界面，而不是空等 30–60 秒。
        threading.Thread(target=self._serve_sidecar, daemon=True).start()
        deadline = time.monotonic() + 5
        while not _tcp_listening(SIDECAR_PORT) and time.monotonic() < deadline:
            time.sleep(0.1)
        if open_ui:
            mode, exe = find_browser(self.config.get("browser", "auto"))
            profile = resolve_profile_dir(self.config)
            if server_alive(self.port):
                self.report("生成引擎已在运行。")
                open_window(self.url, mode, exe, profile)
            else:
                self.report("正在后台启动生成引擎（首次启动需要一些时间）…")
                try:
                    process = self.spawn_engine()
                except (OSError, ValueError) as exc:
                    self.error = str(exc)
                    return False
                open_window(f"http://127.0.0.1:{SIDECAR_PORT}/startup", mode, exe, profile)
                started = time.monotonic()
                while not server_alive(self.port):
                    if process.poll() is not None:
                        self.error = (
                            f"生成引擎启动失败（退出码 {process.returncode}）。"
                            f"详情见日志：{self.log_path}"
                        )
                        return False
                    if time.monotonic() - started > timeout:
                        self.error = f"等待生成引擎就绪超时（{timeout} 秒）。日志：{self.log_path}"
                        return False
                    time.sleep(1.5)
                self.report("生成引擎已就绪。")
        primary = self._claim_watchdog()
        if primary and open_ui:
            self._tray = DirectorTray(self)
            threading.Thread(target=self._tray.run_loop, daemon=True).start()
            if self._tray._ready.wait(15) and self._tray._install_ok:
                self.watchdog_log("tray installed; watcher armed.")
                self._need_capture = True  # watcher 首tick负责捕获导演台窗口句柄
                threading.Thread(target=self.watch_window_close, daemon=False).start()
            else:
                self.watchdog_log("tray install FAILED; X-close intercept unavailable.")
        if self.config.get("engine_watchdog", True) is not False:
            threading.Thread(target=self.watch_engine, args=(primary,), daemon=False).start()
        return True


def _make_icon(path: Path) -> bool:
    """Generate the .ico for the EXE：蓝色圆角底 + 白色艺术字 X（小能品牌标）。"""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False
    size = 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    # 蓝色渐变底（#3b82f6 → #1d4ed8）
    for y in range(size):
        ratio = y / (size - 1)
        color = (
            round(0x3B + (0x1D - 0x3B) * ratio),
            round(0x82 + (0x4E - 0x82) * ratio),
            round(0xF6 + (0xED - 0xF6) * ratio),
            255,
        )
        draw.line([(0, y), (size, y)], fill=color)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=58, fill=255)
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)
    # 白色艺术字 X：两条粗斜线 + 圆头端点
    stroke = 36
    pad = 66
    white = (255, 255, 255, 255)
    draw.line([(pad, pad), (size - pad, size - pad)], fill=white, width=stroke)
    draw.line([(size - pad, pad), (pad, size - pad)], fill=white, width=stroke)
    r = stroke // 2
    for cx, cy in ((pad, pad), (size - pad, size - pad), (size - pad, pad), (pad, size - pad)):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=white)
    image.save(path, sizes=[(256, 256), (64, 64), (48, 48), (32, 32), (16, 16)])
    return True


def build_exe() -> int:
    """Bundle this launcher into a single windowed EXE with PyInstaller."""
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[launcher] 未安装 PyInstaller，正在安装…", file=sys.stderr)
        if subprocess.call([sys.executable, "-m", "pip", "install", "pyinstaller"]) != 0:
            print("[launcher] PyInstaller 安装失败。", file=sys.stderr)
            return 1
    import PyInstaller.__main__

    here = app_dir()
    dist = here / "dist"
    build = here / "build"
    icon = build / "app.ico"
    build.mkdir(exist_ok=True)
    icon_ready = _make_icon(icon)
    command = [
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", EXE_NAME,
        # 瘦身：PIL/tkinter/numpy 仅构建期或 --splash 分支用到，
        # 排除后包体减半、启动更快（onedir 免每次解压临时目录）。
        "--exclude-module", "PIL",
        "--exclude-module", "tkinter",
        "--exclude-module", "numpy",
        "--distpath", str(dist),
        "--workpath", str(build / "work"),
        "--specpath", str(build),
        str(Path(__file__).resolve()),
    ]
    if icon_ready:
        command[1:1] = ["--icon", str(icon)]
    PyInstaller.__main__.run(command)
    bundle = dist / EXE_NAME  # onedir 产物：dist/XiaonengDirector/
    exe = bundle / f"{EXE_NAME}.exe"
    if not exe.is_file():
        print(f"[launcher] 未找到生成的 EXE：{exe}", file=sys.stderr)
        return 1
    # Keep a copy next to the launcher so it survives `dist/` cleanups.
    target = here / EXE_NAME
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(bundle, target)
    print(f"[launcher] 已生成：{target / exe.name}", file=sys.stderr)
    return 0


def _tk_splash(launcher: Launcher) -> None:
    """Run the launcher behind a small branded splash (tkinter). Skipped silently if unavailable."""
    try:
        import tkinter as tk
    except ImportError:
        ok = launcher.run()
        _notify(launcher, ok)
        return

    state = {"done": False, "ok": False}

    def work() -> None:
        try:
            state["ok"] = launcher.run()
        except Exception as exc:  # pragma: no cover - defensive
            launcher.error = str(exc)
        finally:
            state["done"] = True

    root = tk.Tk()
    root.title(APP_TITLE)
    root.configure(bg="#0b0e14")
    root.resizable(False, False)
    width, height = 380, 210
    root.geometry(f"{width}x{height}+{(root.winfo_screenwidth() - width) // 2}+{(root.winfo_screenheight() - height) // 2}")
    root.attributes("-topmost", True)
    tk.Label(root, text="X", bg="#0b0e14", fg="#5b8cff", font=("Microsoft YaHei UI", 44, "bold")).pack(pady=(26, 6))
    title = tk.Label(root, text=APP_TITLE, bg="#0b0e14", fg="#ffffff", font=("Microsoft YaHei UI", 14, "bold"))
    title.pack()
    status = tk.Label(root, text="正在连接生成引擎…", bg="#0b0e14", fg="#aab4c8", font=("Microsoft YaHei UI", 10))
    status.pack(pady=(10, 0))

    def pump() -> None:
        if not state["done"]:
            root.after(150, pump)
            return
        if state["ok"]:
            root.destroy()
            return
        status.configure(text="启动失败", fg="#ef6a77")
        tk.Label(root, text=launcher.error or "未知错误", bg="#0b0e14", fg="#f3af4e", font=("Microsoft YaHei UI", 9),
                 wraplength=340, justify="center").pack(padx=20, pady=6)
        tk.Button(root, text="关闭", command=root.destroy, bg="#252d3a", fg="#dce5f5", relief="flat").pack(pady=8)
        root.attributes("-topmost", False)

    threading.Thread(target=work, daemon=True).start()
    root.after(200, pump)
    root.mainloop()


def _notify(launcher: Launcher, ok: bool) -> None:
    """静默记录失败：不弹 messagebox，仅写 stderr 与日志文件。"""
    if ok:
        return
    message = f"[launcher] 启动失败：{launcher.error}"
    print(message, file=sys.stderr, flush=True)
    try:
        log_dir = app_dir() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "launcher-error.log").open("a", encoding="utf-8") as fp:
            fp.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + message + "\n")
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{APP_TITLE} 独立启动器")
    parser.add_argument("--config", help="配置文件路径（默认：启动器同目录 config.json）")
    parser.add_argument("--splash", action="store_true", help="显示启动画面（默认静默，无弹窗/命令行）")
    parser.add_argument("--silent", action="store_true", help="静默启动（默认行为，兼容参数）")
    parser.add_argument("--no-window", action="store_true", help="只启动生成引擎，不打开窗口")
    parser.add_argument("--build-exe", action="store_true", help="打包为 EXE 后退出")
    args = parser.parse_args(argv)

    if args.build_exe:
        return build_exe()

    config_path = Path(args.config) if args.config else app_dir() / "config.json"
    launcher = Launcher(load_config(config_path))
    if args.no_window:
        ok = launcher.run(open_ui=False)
        _notify(launcher, ok)
        return 0 if ok else 1
    if args.splash:
        _tk_splash(launcher)
        return 0
    ok = launcher.run()
    _notify(launcher, ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
