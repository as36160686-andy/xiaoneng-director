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

APP_TITLE = "小能·导演台"
EXE_NAME = "XiaonengDirector"
DEFAULT_PORT = 8188
STARTUP_TIMEOUT_SECONDS = 900  # 首次加载模型/自检可能较慢
WINDOW_SIZE = "1600,1000"

DEFAULT_SERVER_ARGS = [
    "--enable-manager",
    "--reserve-vram", "0.2",
    "--vram-headroom", "0.1",
]


# ── 路径与配置 ──────────────────────────────────────────────────────────────

def app_dir() -> Path:
    """Directory that holds the launcher (script dir, or the EXE's dir when frozen)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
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
    try:
        # Break away from the launcher's job (if any) so the engine outlives whoever started us.
        return subprocess.Popen(
            command, cwd=str(root), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=base_flags | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0),
            startupinfo=startup, close_fds=True,
        )
    except (PermissionError, OSError):
        return subprocess.Popen(
            command, cwd=str(root), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=base_flags, startupinfo=startup, close_fds=True,
        )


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


def open_window(url: str, mode: str, exe: str | None) -> None:
    if mode == "app" and exe:
        subprocess.Popen(
            [exe, f"--app={url}", f"--window-size={WINDOW_SIZE}", "--window-position=40,40"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
    else:
        webbrowser.open(url)


# ── 启动流程 ────────────────────────────────────────────────────────────────

class Launcher:
    def __init__(self, config: dict):
        self.config = config
        self.port = int(config.get("port") or DEFAULT_PORT)
        self.url = f"http://127.0.0.1:{self.port}/xiaoneng-director"
        self.log_path = app_dir() / "logs" / "launcher-server.log"
        self.error: str | None = None

    def report(self, message: str) -> None:
        print(f"[launcher] {message}", file=sys.stderr, flush=True)

    def run(self, open_ui: bool = True) -> bool:
        timeout = int(self.config.get("startup_timeout") or STARTUP_TIMEOUT_SECONDS)
        if server_alive(self.port):
            self.report("生成引擎已在运行。")
        else:
            self.report("正在后台启动生成引擎（首次启动需要一些时间）…")
            try:
                process = start_server(self.config, self.log_path)
            except (OSError, ValueError) as exc:
                self.error = str(exc)
                return False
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
        if open_ui:
            mode, exe = find_browser(self.config.get("browser", "auto"))
            open_window(self.url, mode, exe)
        return True


def _make_icon(path: Path) -> bool:
    """Generate a simple .ico for the EXE (teal→blue rounded tile with a glyph)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    size = 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        ratio = y / (size - 1)
        color = (
            round(0x43 + (0x47 - 0x43) * ratio),
            round(0xD9 + (0x7F - 0xD9) * ratio),
            round(0xD1 + (0xF0 - 0xD1) * ratio),
            255,
        )
        draw.line([(0, y), (size, y)], fill=color)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=58, fill=255)
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)
    glyph = "导"
    font = None
    for candidate in (r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        try:
            font = ImageFont.truetype(candidate, 150)
            break
        except OSError:
            continue
    if font is None:
        draw.rounded_rectangle([62, 62, 194, 194], radius=26, fill=(11, 14, 20, 255))
    else:
        left, top, right, bottom = draw.textbbox((0, 0), glyph, font=font)
        draw.text(((size - (right - left)) / 2 - left, (size - (bottom - top)) / 2 - top), glyph, font=font, fill=(11, 14, 20, 255))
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
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", EXE_NAME,
        "--distpath", str(dist),
        "--workpath", str(build / "work"),
        "--specpath", str(build),
        str(Path(__file__).resolve()),
    ]
    if icon_ready:
        command[1:1] = ["--icon", str(icon)]
    PyInstaller.__main__.run(command)
    exe = dist / f"{EXE_NAME}.exe"
    if not exe.is_file():
        print(f"[launcher] 未找到生成的 EXE：{exe}", file=sys.stderr)
        return 1
    # Keep a copy next to the launcher so it survives `dist/` cleanups.
    target = here / exe.name
    shutil.copy2(exe, target)
    print(f"[launcher] 已生成：{target}", file=sys.stderr)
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
    tk.Label(root, text="导", bg="#0b0e14", fg="#43d9d1", font=("Microsoft YaHei UI", 44, "bold")).pack(pady=(26, 6))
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
