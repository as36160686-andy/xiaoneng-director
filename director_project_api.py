"""小能导演台 · 全局项目管理 / 故事看板 后端 API。

职责：
1. 故事看板（由 xiaoneng-duanju 技能构建时写入 ~/.xiaoneng-director/storyboards）：
   列表、看板 HTML、结构化提示词数据读取。
2. 全局项目（新建 / 保存 / 打开）：
   - 新建/打开项目时让用户通过原生文件夹选择框挑选项目目录；
   - 项目目录下自动建立 images/ audio/ video/ _media/ 子目录；
   - 活动项目的目录切换为 ComfyUI 输出目录（folder_paths.set_output_directory），
     让各模块保存路径全部跟随项目目录；
   - 保存快照时把视频时间线引用的素材复制进项目 _media/，打开时再还原到 input；
   - 保存/打开时顺带备份故事看板（<project>/storyboard/）。
3. 项目文件列表：供图像/音频/视频生成页在项目打开后展示项目目录里的生成结果。
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from aiohttp import web
from server import PromptServer

from director_physical_delete import UnsafeDeletePath, delete_file, delete_tree

log = logging.getLogger("xiaoneng_director.project_api")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}
VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv", ".m4v"}
SNAPSHOT_NAME = "xiaoneng_project.json"
SUBDIRS = {"image": "images", "audio": "audio", "video": "video"}
PROJECT_DIRS = ("images", "audio", "video", "_media")

# 进程启动时的 ComfyUI 原始输出目录（未打开项目时恢复到这里）
try:
    import folder_paths as _folder_paths

    _ORIGINAL_OUTPUT_DIR = str(_folder_paths.get_output_directory())
except Exception:  # pragma: no cover - 单测/无 ComfyUI 环境
    _folder_paths = None
    _ORIGINAL_OUTPUT_DIR = ""


# ── 目录与配置 ──────────────────────────────────────────────────────────────

def director_home() -> Path:
    """导演台共享数据目录（与 xiaoneng-duanju 技能写入路径一致）。"""
    env = os.environ.get("XIAONENG_DIRECTOR_HOME")
    base = Path(env).expanduser() if env else Path.home() / ".xiaoneng-director"
    base.mkdir(parents=True, exist_ok=True)
    return base


def storyboards_dir() -> Path:
    path = director_home() / "storyboards"
    path.mkdir(parents=True, exist_ok=True)
    return path


def active_project_file() -> Path:
    return director_home() / "active_project.json"


def projects_registry_file() -> Path:
    """v0.46.0：项目注册表（~/.xiaoneng-director/projects.json）。

    一个项目一个故事：项目管理器据此列出全部项目，支持批量打开/删除；
    注册表在新建/保存/打开项目时自动维护（_set_active_project 统一挂钩）。
    """
    return director_home() / "projects.json"


def _load_registry() -> list[dict[str, Any]]:
    path = projects_registry_file()
    if not path.is_file():
        # 迁移：首次使用时用当前活动项目播种注册表
        info = active_project()
        if info:
            return [{"dir": info["dir"], "name": info["name"], "lastOpened": info.get("updatedAt", "")}]
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict) and str(item.get("dir") or "").strip()]
    return []


def _save_registry(items: list[dict[str, Any]]) -> None:
    projects_registry_file().write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _registry_upsert(directory: Path, name: str) -> None:
    key = str(directory)
    items = _load_registry()
    for item in items:
        if str(item.get("dir")) == key:
            item["name"] = name or directory.name
            item["lastOpened"] = _now()
            break
    else:
        items.append({"dir": key, "name": name or directory.name, "lastOpened": _now()})
    _save_registry(items)


def _registry_remove(directory: Path) -> None:
    key = str(directory)
    _save_registry([item for item in _load_registry() if str(item.get("dir")) != key])


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _safe_child(base: Path, child: str) -> Path | None:
    """把 child 解析到 base 内；拒绝绝对路径与 .. 穿越。"""
    name = str(child or "").strip().replace("\\", "/")
    if not name or "/" in name or name in (".", ".."):
        return None
    candidate = (base / name).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    return candidate


def _allowed_project_roots() -> list[Path]:
    """可选的项目父根白名单（XIAONENG_DIRECTOR_PROJECT_ROOTS，os.pathsep 分隔）。"""
    raw = os.environ.get("XIAONENG_DIRECTOR_PROJECT_ROOTS") or ""
    return [Path(part.strip()).expanduser() for part in raw.split(os.pathsep) if part.strip()]


def _safe_project_dir(raw: str) -> Path | None:
    """把项目目录限定为已注册项目或允许的项目父根下的子目录。

    项目由用户通过原生文件夹选择框挑选，可位于任意盘符，因此注册项目本身
    是精确白名单；除此之外只接受显式配置的父根，拒绝 ``C:\\Windows`` 等
    任意目录删除与 ``..``/符号链接越界，也拒绝删除数据根目录本身。
    """
    text = str(raw or "").strip()
    if not text or "\x00" in text:
        return None
    try:
        target = Path(text).expanduser().resolve()
        home = director_home().resolve()
    except OSError:
        return None
    if target == home:
        return None
    registered: set[Path] = set()
    for item in _load_registry():
        try:
            registered.add(Path(str(item.get("dir"))).expanduser().resolve())
        except OSError:
            continue
    act = active_project_dir()
    if act:
        try:
            registered.add(act.expanduser().resolve())
        except OSError:
            pass
    if target in registered:
        return target
    for root in _allowed_project_roots():
        try:
            rel = target.relative_to(root.expanduser().resolve())
        except (OSError, ValueError):
            continue
        if rel.parts:
            return target
    return None


def _same_path(left: Path, right: Path) -> bool:
    """Windows 大小写不敏感的路径比较（两侧 resolve）。"""
    a, b = left.resolve(), right.resolve()
    return str(a).lower() == str(b).lower() if os.name == "nt" else str(a) == str(b)


# ── 活动项目与输出目录切换 ──────────────────────────────────────────────────

def active_project() -> dict[str, Any] | None:
    path = active_project_file()
    if not path.is_file():
        return None
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    directory = str(info.get("dir") or "")
    if not directory or not Path(directory).is_dir():
        return None
    return {"dir": directory, "name": str(info.get("name") or Path(directory).name), "updatedAt": info.get("updatedAt", "")}


def active_project_dir() -> Path | None:
    info = active_project()
    return Path(info["dir"]) if info else None


def apply_active_output_directory() -> str:
    """把 ComfyUI 输出目录切到活动项目目录；无项目时恢复原始输出目录。"""
    target = active_project_dir()
    directory = str(target) if target else _ORIGINAL_OUTPUT_DIR
    if _folder_paths is not None and directory:
        _folder_paths.set_output_directory(directory)
    return directory


def _set_active_project(directory: Path, name: str) -> dict[str, Any]:
    info = {"dir": str(directory), "name": name or directory.name, "updatedAt": _now()}
    active_project_file().write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    _registry_upsert(directory, info["name"])  # v0.46.0：维护项目注册表
    apply_active_output_directory()
    return info


def _ensure_project_dirs(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for sub in PROJECT_DIRS:
        (directory / sub).mkdir(exist_ok=True)


# ── 素材快照复制 ────────────────────────────────────────────────────────────

def _input_dir() -> Path:
    if _folder_paths is None:
        return Path("input")
    return Path(_folder_paths.get_input_directory())


def _timeline_media_files(timeline: Any) -> list[str]:
    files: list[str] = []
    if not isinstance(timeline, dict):
        return files
    for key in ("images", "audios", "videoClips"):
        for item in timeline.get(key) or []:
            if not isinstance(item, dict):
                continue
            value = str(item.get("file") or "").strip()
            if value and value not in files:
                files.append(value)
    return files


def _copy_media_to_project(directory: Path, timeline: Any) -> int:
    """保存项目：把视频时间线引用的素材从 ComfyUI input 复制到 <project>/_media。"""
    src_root = _input_dir()
    dst_root = directory / "_media"
    copied = 0
    for raw in _timeline_media_files(timeline):
        rel = raw.replace("\\", "/").lstrip("/")
        src = Path(raw) if os.path.isabs(raw) else (src_root / rel)
        rel_key = rel if not os.path.isabs(raw) else src.name
        try:
            if not src.is_file():
                continue
            dst = dst_root / rel_key
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() and dst.stat().st_size == src.stat().st_size:
                continue
            shutil.copy2(src, dst)
            copied += 1
        except OSError as exc:
            log.warning("copy media to project failed: %s -> %s (%s)", src, dst_root, exc)
    return copied


def _restore_media_from_project(directory: Path) -> int:
    """打开项目：把 <project>/_media 中的素材还原进 ComfyUI input 目录。"""
    media = directory / "_media"
    if not media.is_dir():
        return 0
    dst_root = _input_dir()
    restored = 0
    for src in media.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(media)
        dst = dst_root / rel
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() and dst.stat().st_size == src.stat().st_size:
                continue
            shutil.copy2(src, dst)
            restored += 1
        except OSError as exc:
            log.warning("restore media from project failed: %s (%s)", src, exc)
    return restored


# ── 故事看板 ────────────────────────────────────────────────────────────────

def _load_storyboard_meta(directory: Path) -> dict[str, Any] | None:
    meta_file = directory / "storyboard.json"
    if not meta_file.is_file():
        return None
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict):
        return None
    meta["id"] = directory.name
    return meta


def _project_storyboard_id(local: Path) -> str:
    """读取项目看板备份 <project>/storyboard/storyboard.json 里记录的真实看板 id。

    _load_storyboard_meta 会把 id 覆盖成目录名（"storyboard"），不能用于匹配
    共享库里的看板 id；复活逻辑 _restore_storyboard_from_project 读的是原始
    storyboard.json 的 id 字段，删除时必须按同一字段精确清理副本。
    """
    if not local.is_dir():
        return ""
    try:
        meta = json.loads((local / "storyboard.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(meta, dict):
        return ""
    return str(meta.get("id") or "").strip()


def _storyboard_summary(meta: dict[str, Any]) -> dict[str, Any]:
    assets = meta.get("assets") if isinstance(meta.get("assets"), dict) else {}
    return {
        "id": meta.get("id", ""),
        "title": meta.get("title", ""),
        "boardTitle": meta.get("boardTitle", ""),
        "createdAt": meta.get("createdAt", ""),
        "updatedAt": meta.get("updatedAt", ""),
        "stats": meta.get("stats") or {},
        "mossCount": len(assets.get("moss") or []),
        "qwenCount": len(assets.get("qwen") or []),
        "voiceCount": len(meta.get("voices") or []),
    }


def _backup_storyboard_to_project(directory: Path, storyboard_id: str) -> bool:
    sb_dir = _safe_child(storyboards_dir(), storyboard_id)
    if not sb_dir or not sb_dir.is_dir():
        return False
    target = directory / "storyboard"
    try:
        target.mkdir(parents=True, exist_ok=True)
        for name in ("storyboard.json", "board.html"):
            src = sb_dir / name
            if src.is_file():
                shutil.copy2(src, target / name)
        return True
    except OSError as exc:
        log.warning("backup storyboard failed: %s (%s)", sb_dir, exc)
        return False


def _restore_storyboard_from_project(directory: Path) -> None:
    backup = directory / "storyboard"
    meta_file = backup / "storyboard.json"
    if not meta_file.is_file():
        return
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(meta, dict):
        return
    sb_id = str(meta.get("id") or "")
    sb_dir = _safe_child(storyboards_dir(), sb_id)
    if not sb_dir:
        return
    try:
        sb_dir.mkdir(parents=True, exist_ok=True)
        for name in ("storyboard.json", "board.html"):
            src = backup / name
            dst = sb_dir / name
            if src.is_file() and not dst.exists():
                shutil.copy2(src, dst)
    except OSError as exc:
        log.warning("restore storyboard failed: %s (%s)", backup, exc)


# ── 原生文件夹选择框 ────────────────────────────────────────────────────────

_PICK_FOLDER_CODE = (
    "import json,sys\n"
    "out,title=sys.argv[1],sys.argv[2]\n"
    "path,error='',''\n"
    "try:\n"
    "    import tkinter as tk\n"
    "    from tkinter import filedialog\n"
    "    root=tk.Tk();root.withdraw()\n"
    "    try:\n"
    "        root.attributes('-topmost',True);root.update()\n"
    "    except Exception: pass\n"
    "    path=filedialog.askdirectory(title=title,mustexist=False) or ''\n"
    "    try: root.destroy()\n"
    "    except Exception: pass\n"
    "except Exception as exc:\n"
    "    error=str(exc)\n"
    "payload={'path':path}\n"
    "if error: payload['error']=error\n"
    "open(out,'w',encoding='utf-8').write(json.dumps(payload,ensure_ascii=False))\n"
)


def _clean_tcl_env(env: dict[str, str]) -> dict[str, str]:
    """剔除指向已不存在目录的 TCL_LIBRARY / TK_LIBRARY。

    Comfy Desktop 的冻结启动器会把这两个变量指向 PyInstaller 的
    ``_MEIxxxx`` 临时目录；进程退出后目录被清理，但变量仍留在环境里，
    子进程继承后 tkinter 报「Can't find a usable init.tcl」，文件夹选择框
    根本弹不出来（新建/保存/打开项目全部失败）。目录还在时保留原值。
    """
    out = dict(env)
    for key in ("TCL_LIBRARY", "TK_LIBRARY"):
        val = out.get(key)
        if val and not Path(val).is_dir():
            out.pop(key, None)
    return out


def _pick_folder_dialog(title: str = "选择项目保存目录") -> dict[str, Any]:
    """在独立子进程中弹出原生文件夹选择框（tkinter 需要主线程）。"""
    fd, tmp_name = tempfile.mkstemp(prefix="xnd_pick_", suffix=".json")
    os.close(fd)
    out = Path(tmp_name)
    # 优先 pythonw：GUI 进程里起 python.exe 会附带一个黑色控制台窗口；
    # 子进程只把结果写临时文件，不依赖 stdout/stderr，pythonw 完全够用。
    # 再叠加 CREATE_NO_WINDOW 双保险（万一回落到 python.exe 也不弹黑窗）。
    python_exe = sys.executable
    exe = Path(python_exe)
    if exe.name.lower() == "python.exe":
        alt = exe.with_name("pythonw.exe")
        if alt.is_file():
            python_exe = str(alt)
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    env = _clean_tcl_env(os.environ)
    try:
        subprocess.run([python_exe, "-c", _PICK_FOLDER_CODE, str(out), title],
                       timeout=900, check=False, env=env, creationflags=no_window)
        data = json.loads(out.read_text(encoding="utf-8"))
        path = str(data.get("path") or "")
        if path:
            path = str(Path(path).expanduser())
        result = {"path": path, **({"error": data["error"]} if data.get("error") else {})}
        if result.get("error") and not path:
            # 兜底：环境变量里的 tcl/tk 路径整体不可信时（冻结启动器残留的
            # _MEI 临时目录等），彻底丢弃再试一次，避免对话框根本弹不出来。
            env2 = dict(os.environ)
            env2.pop("TCL_LIBRARY", None)
            env2.pop("TK_LIBRARY", None)
            subprocess.run([python_exe, "-c", _PICK_FOLDER_CODE, str(out), title],
                           timeout=900, check=False, env=env2, creationflags=no_window)
            data = json.loads(out.read_text(encoding="utf-8"))
            path = str(data.get("path") or "")
            if path:
                path = str(Path(path).expanduser())
            result = {"path": path, **({"error": data["error"]} if data.get("error") else {})}
        return result
    except Exception as exc:  # pragma: no cover - 对话框异常兜底
        return {"path": "", "error": str(exc)}
    finally:
        try:
            out.unlink(missing_ok=True)
        except OSError:
            pass


# ── HTTP 路由：故事看板 ─────────────────────────────────────────────────────

@PromptServer.instance.routes.get("/xiaoneng-director/storyboards")
async def xnd_storyboard_list(_request: web.Request) -> web.Response:
    items: list[dict[str, Any]] = []
    try:
        for child in storyboards_dir().iterdir():
            if not child.is_dir():
                continue
            meta = _load_storyboard_meta(child)
            if meta and (child / "board.html").is_file():
                items.append(_storyboard_summary(meta))
        items.sort(key=lambda x: str(x.get("updatedAt") or ""), reverse=True)
        return web.json_response({"ok": True, "storyboards": items})
    except Exception:
        log.exception("list storyboards failed")
        return web.json_response({"ok": False, "error": "list storyboards failed"}, status=500)


@PromptServer.instance.routes.get("/xiaoneng-director/storyboards/{storyboard_id}/board")
async def xnd_storyboard_board(request: web.Request) -> web.Response:
    sb_dir = _safe_child(storyboards_dir(), request.match_info.get("storyboard_id", ""))
    if not sb_dir or not (sb_dir / "board.html").is_file():
        return web.json_response({"ok": False, "error": "storyboard not found"}, status=404)
    return web.FileResponse(sb_dir / "board.html", headers={"Cache-Control": "no-store"})


@PromptServer.instance.routes.get("/xiaoneng-director/storyboards/{storyboard_id}/data")
async def xnd_storyboard_data(request: web.Request) -> web.Response:
    sb_dir = _safe_child(storyboards_dir(), request.match_info.get("storyboard_id", ""))
    meta = _load_storyboard_meta(sb_dir) if sb_dir else None
    if not meta:
        return web.json_response({"ok": False, "error": "storyboard not found"}, status=404)
    return web.json_response({"ok": True, "storyboard": meta})


@PromptServer.instance.routes.post("/xiaoneng-director/storyboards/delete")
async def xnd_storyboard_delete(request: web.Request) -> web.Response:
    """v0.45.0：下拉「删除」按钮 —— 删除指定故事看板。

    物理删除共享库 <home>/storyboards/<id>/ 与所有注册项目内
    <project>/storyboard/（若 id 匹配）的副本，避免下次打开项目时
    _restore_storyboard_from_project 把看板从项目副本恢复回来。
    任一副本删除失败都如实报错，不假装成功。
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    sb_id = str((body or {}).get("id") or "").strip()
    if not sb_id:
        return web.json_response({"ok": False, "error": "缺少看板 id"}, status=400)
    removed: list[str] = []
    failed: list[dict[str, str]] = []
    sb_dir = _safe_child(storyboards_dir(), sb_id)
    if sb_dir and sb_dir.is_dir():
        outcome = delete_tree(sb_dir, storyboards_dir())
        if outcome["ok"]:
            removed.append("library")
        else:
            failed.extend(outcome["failed"])
    for item in _load_registry():
        proj = _safe_project_dir(str(item.get("dir") or ""))
        if not proj:
            continue
        local = proj / "storyboard"
        if _project_storyboard_id(local) == sb_id:
            outcome = delete_tree(local, proj)
            if outcome["ok"]:
                removed.append("project")
            else:
                failed.extend(outcome["failed"])
    if failed:
        errors = [f"{entry['path']}: {entry['error']}" for entry in failed]
        return web.json_response({
            "ok": False,
            "error": "物理删除看板失败：" + "; ".join(errors),
            "removed": removed,
            "failed": failed,
            "errors": errors,
        }, status=500)
    if not removed:
        return web.json_response({"ok": False, "error": "看板不存在"}, status=404)
    return web.json_response({"ok": True, "removed": removed})


# ── HTTP 路由：项目管理 ─────────────────────────────────────────────────────

@PromptServer.instance.routes.post("/xiaoneng-director/project/pick-dir")
async def xnd_project_pick_dir(request: web.Request) -> web.Response:
    try:
        body = await request.json() if request.can_read_body else {}
    except Exception:
        body = {}
    title = str((body or {}).get("title") or "选择项目保存目录")
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, _pick_folder_dialog, title)
    if result.get("error"):
        return web.json_response({"ok": False, "path": "", "error": result["error"]})
    return web.json_response({"ok": True, "path": result.get("path", "")})


# v0.46.3：页内目录浏览器后端。原生文件夹选择框由子进程弹出，当引擎进程
# 不在用户当前桌面（例如被后台服务链拉起）时，对话框会落在用户看不见的
# 桌面上，前端表现为「点了没反应」。改为页面内浏览目录树，彻底绕开该问题。
_BROWSE_SKIP_NAMES = {"$recycle.bin", "system volume information", "lost+found"}


@PromptServer.instance.routes.get("/xiaoneng-director/project/browse")
async def xnd_project_browse(request: web.Request) -> web.Response:
    raw = str(request.query.get("path") or "").strip()
    try:
        if not raw:
            drives: list[dict[str, str]] = []
            for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                root = Path(f"{letter}:\\")
                if root.is_dir():
                    drives.append({"name": f"{letter}:\\", "path": f"{letter}:\\"})
            return web.json_response({"ok": True, "path": "", "parent": "", "dirs": [], "drives": drives})
        cur = Path(raw).expanduser().resolve()
        if not cur.is_dir():
            return web.json_response({"ok": False, "error": f"目录不存在：{cur}"}, status=404)
        parent = ""
        try:
            if cur.parent != cur:
                parent = str(cur.parent)
        except Exception:
            parent = ""
        dirs: list[dict[str, str]] = []
        try:
            for child in sorted(cur.iterdir(), key=lambda p: p.name.lower()):
                if not child.is_dir():
                    continue
                name = child.name
                if name.startswith(".") or name.lower() in _BROWSE_SKIP_NAMES:
                    continue
                dirs.append({"name": name, "path": str(child)})
        except PermissionError:
            return web.json_response({"ok": True, "path": str(cur), "parent": parent, "dirs": [], "drives": [],
                                      "error": "权限不足，无法列出子目录"})
        return web.json_response({"ok": True, "path": str(cur), "parent": parent, "dirs": dirs, "drives": []})
    except Exception as exc:
        log.exception("browse failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/project/new")
async def xnd_project_new(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        body = {}
    raw_dir = str((body or {}).get("dir") or "").strip()
    if not raw_dir:
        return web.json_response({"ok": False, "error": "缺少项目目录"}, status=400)
    try:
        directory = Path(raw_dir).expanduser().resolve()
        _ensure_project_dirs(directory)
        name = str((body or {}).get("name") or "").strip() or directory.name
        info = _set_active_project(directory, name)
        return web.json_response({
            "ok": True,
            "dir": info["dir"],
            "name": info["name"],
            "outputDir": apply_active_output_directory(),
        })
    except Exception as exc:
        log.exception("create project failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/project/save")
async def xnd_project_save(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "请求体不是合法 JSON"}, status=400)
    snapshot = (body or {}).get("snapshot")
    if not isinstance(snapshot, dict):
        return web.json_response({"ok": False, "error": "缺少项目快照 snapshot"}, status=400)
    raw_dir = str((body or {}).get("dir") or "").strip()
    if raw_dir:
        directory = Path(raw_dir).expanduser().resolve()
        name = str((body or {}).get("name") or "").strip() or directory.name
    else:
        info = active_project()
        if not info:
            return web.json_response({"ok": False, "error": "尚未打开或新建项目"}, status=400)
        directory = Path(info["dir"])
        name = info["name"]
    try:
        _ensure_project_dirs(directory)
        snapshot = dict(snapshot)
        snapshot["format"] = "xiaoneng-director-project"
        snapshot["version"] = 1
        snapshot["name"] = name
        snapshot["savedAt"] = _now()
        video = snapshot.get("video") if isinstance(snapshot.get("video"), dict) else {}
        media_copied = _copy_media_to_project(directory, video.get("timeline"))
        storyboard = snapshot.get("storyboard") if isinstance(snapshot.get("storyboard"), dict) else {}
        sb_id = str(storyboard.get("id") or "")
        if sb_id:
            _backup_storyboard_to_project(directory, sb_id)
        (directory / SNAPSHOT_NAME).write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        _set_active_project(directory, name)
        return web.json_response({
            "ok": True,
            "dir": str(directory),
            "name": name,
            "savedAt": snapshot["savedAt"],
            "mediaCopied": media_copied,
        })
    except Exception as exc:
        log.exception("save project failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.get("/xiaoneng-director/project/active")
async def xnd_project_active(_request: web.Request) -> web.Response:
    info = active_project()
    return web.json_response({"ok": True, "active": info, "outputDir": apply_active_output_directory()})


@PromptServer.instance.routes.post("/xiaoneng-director/project/open")
async def xnd_project_open(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        body = {}
    raw_dir = str((body or {}).get("dir") or "").strip()
    if not raw_dir:
        return web.json_response({"ok": False, "error": "缺少项目目录"}, status=400)
    directory = Path(raw_dir).expanduser().resolve()
    snapshot_path = directory / SNAPSHOT_NAME
    if not snapshot_path.is_file():
        return web.json_response({"ok": False, "error": f"目录里没有项目文件 {SNAPSHOT_NAME}"}, status=404)
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if not isinstance(snapshot, dict):
            raise ValueError("项目文件格式错误")
        _ensure_project_dirs(directory)
        restored = _restore_media_from_project(directory)
        _restore_storyboard_from_project(directory)
        name = str(snapshot.get("name") or directory.name)
        info = _set_active_project(directory, name)
        return web.json_response({
            "ok": True,
            "dir": info["dir"],
            "name": info["name"],
            "snapshot": snapshot,
            "mediaRestored": restored,
        })
    except Exception as exc:
        log.exception("open project failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.get("/xiaoneng-director/projects")
async def xnd_projects_list(_request: web.Request) -> web.Response:
    """v0.46.0：项目管理器列表 —— 全部注册项目 + 未绑定项目的看板（孤儿）。

    一个项目一个故事：每个项目的故事看板以 <project>/storyboard/ 为准；
    共享库里没有被任何项目引用的看板列为孤儿，可在项目管理器里
    导入到项目或删除（批量）。
    """
    try:
        lib_items: list[dict[str, Any]] = []
        for child in storyboards_dir().iterdir():
            if not child.is_dir():
                continue
            meta = _load_storyboard_meta(child)
            if meta and (child / "board.html").is_file():
                lib_items.append(_storyboard_summary(meta))
        lib_items.sort(key=lambda x: str(x.get("updatedAt") or ""), reverse=True)
        bound_ids: set[str] = set()
        bound_titles: set[str] = set()  # v0.46.0：项目内看板副本的 id 可能与共享库不同（如 "storyboard"），按标题兜底匹配
        projects: list[dict[str, Any]] = []
        for item in _load_registry():
            directory = Path(str(item.get("dir")))
            exists = directory.is_dir()
            snapshot_path = directory / SNAPSHOT_NAME
            name = str(item.get("name") or directory.name)
            if snapshot_path.is_file():
                try:
                    snap = json.loads(snapshot_path.read_text(encoding="utf-8"))
                    if isinstance(snap, dict) and str(snap.get("name") or "").strip():
                        name = str(snap["name"]).strip()
                except (OSError, ValueError):
                    pass
            sb_dir = directory / "storyboard"
            storyboard = None
            if sb_dir.is_dir():
                sb_meta = _load_storyboard_meta(sb_dir)
                if sb_meta and (sb_dir / "board.html").is_file():
                    sb_id = str(sb_meta.get("id") or "")
                    if sb_id:
                        bound_ids.add(sb_id)
                    sb_title = str(sb_meta.get("title") or sb_meta.get("boardTitle") or "").strip()
                    if sb_title:
                        bound_titles.add(sb_title)
                    storyboard = {
                        "id": sb_id,
                        "title": str(sb_meta.get("title") or sb_meta.get("boardTitle") or sb_id),
                    }
            projects.append({
                "dir": str(directory),
                "name": name,
                "lastOpened": str(item.get("lastOpened") or ""),
                "exists": exists,
                "projectFile": snapshot_path.is_file(),
                "storyboard": storyboard,
            })
        projects.sort(key=lambda x: str(x.get("lastOpened") or ""), reverse=True)
        def _is_orphan(item: dict[str, Any]) -> bool:
            if str(item.get("id") or "") in bound_ids:
                return False
            title = str(item.get("title") or item.get("boardTitle") or "").strip()
            return bool(title) and title not in bound_titles

        orphans = [item for item in lib_items if _is_orphan(item)]
        return web.json_response({"ok": True, "projects": projects, "orphans": orphans})
    except Exception:
        log.exception("list projects failed")
        return web.json_response({"ok": False, "error": "list projects failed"}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/project/delete")
async def xnd_project_delete(request: web.Request) -> web.Response:
    """v0.46.0：批量删除项目（目录 + 注册表条目）。

    被删项目绑定的故事看板若不再被任何剩余项目引用，也从共享库移除
    （一个项目一个故事：删项目即删它的故事）。
    目录必须命中已注册项目或允许的项目父根，物理删除失败如实报错。
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    raw_dirs = (body or {}).get("dirs")
    if not isinstance(raw_dirs, list) or not raw_dirs:
        return web.json_response({"ok": False, "error": "缺少 dirs 列表"}, status=400)
    deleted: list[str] = []
    errors: list[str] = []
    failed: list[dict[str, str]] = []
    removed_ids: set[str] = set()
    active = active_project()
    for raw in raw_dirs:
        directory = _safe_project_dir(str(raw or ""))
        if not directory:
            errors.append(f"{raw}: 越出允许的项目目录")
            failed.append({"path": str(raw), "error": "越出允许的项目目录"})
            continue
        if not directory.is_dir():
            errors.append(f"{directory}: 不存在")
            failed.append({"path": str(directory), "error": "不存在"})
            continue
        sb_dir = directory / "storyboard"
        if sb_dir.is_dir():
            sb_id = _project_storyboard_id(sb_dir)
            if sb_id:
                removed_ids.add(sb_id)
        outcome = delete_tree(directory, directory.parent)
        if not outcome["ok"]:
            for entry in outcome["failed"]:
                errors.append(f"{directory.name}: {entry['error']}")
            failed.extend(outcome["failed"])
            continue
        _registry_remove(directory)
        deleted.append(str(directory))
        if active and _same_path(Path(active["dir"]), directory):
            active_project_file().unlink(missing_ok=True)
            apply_active_output_directory()
            active = None
    boards_removed: list[str] = []
    if removed_ids:
        remaining_bound: set[str] = set()
        for item in _load_registry():
            proj = _safe_project_dir(str(item.get("dir") or ""))
            if not proj:
                continue
            sb_id = _project_storyboard_id(proj / "storyboard")
            if sb_id:
                remaining_bound.add(sb_id)
        for sb_id in sorted(removed_ids - remaining_bound):
            lib = _safe_child(storyboards_dir(), sb_id)
            if lib and lib.is_dir():
                outcome = delete_tree(lib, storyboards_dir())
                if outcome["ok"]:
                    boards_removed.append(sb_id)
                else:
                    for entry in outcome["failed"]:
                        errors.append(f"看板 {sb_id}: {entry['error']}")
                    failed.extend(outcome["failed"])
    if failed:
        return web.json_response({
            "ok": False,
            "error": "物理删除失败：" + "; ".join(errors),
            "deleted": deleted,
            "errors": errors,
            "failed": failed,
            "boardsRemoved": boards_removed,
        }, status=500)
    return web.json_response({"ok": True, "deleted": deleted, "errors": errors, "boardsRemoved": boards_removed})


@PromptServer.instance.routes.post("/xiaoneng-director/project/delete-boards")
async def xnd_project_delete_boards(request: web.Request) -> web.Response:
    """v0.46.0：批量删除共享库看板（项目管理器里的孤儿看板清理）。"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    raw_ids = (body or {}).get("ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        return web.json_response({"ok": False, "error": "缺少 ids 列表"}, status=400)
    removed: list[str] = []
    failed: list[dict[str, str]] = []
    for raw in raw_ids:
        sb_id = str(raw or "").strip()
        if not sb_id:
            continue
        lib = _safe_child(storyboards_dir(), sb_id)
        if lib and lib.is_dir():
            outcome = delete_tree(lib, storyboards_dir())
            if outcome["ok"]:
                removed.append(sb_id)
            else:
                failed.extend(outcome["failed"])
        # 各注册项目里 id 匹配的副本一并删除，避免下次打开项目时恢复回来
        for item in _load_registry():
            proj = _safe_project_dir(str(item.get("dir") or ""))
            if not proj:
                continue
            local = proj / "storyboard"
            if _project_storyboard_id(local) == sb_id:
                outcome = delete_tree(local, proj)
                if not outcome["ok"]:
                    failed.extend(outcome["failed"])
    if failed:
        errors = [f"{entry['path']}: {entry['error']}" for entry in failed]
        return web.json_response({
            "ok": False,
            "error": "物理删除看板失败：" + "; ".join(errors),
            "removed": removed,
            "failed": failed,
            "errors": errors,
        }, status=500)
    return web.json_response({"ok": True, "removed": removed})


@PromptServer.instance.routes.post("/xiaoneng-director/project/import-board")
async def xnd_project_import_board(request: web.Request) -> web.Response:
    """v0.46.0：把共享库看板导入到指定项目（<project>/storyboard/）。"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    sb_id = str((body or {}).get("id") or "").strip()
    raw_dir = str((body or {}).get("dir") or "").strip()
    if not sb_id or not raw_dir:
        return web.json_response({"ok": False, "error": "缺少 id 或 dir"}, status=400)
    src = _safe_child(storyboards_dir(), sb_id)
    if not src or not (src / "board.html").is_file():
        return web.json_response({"ok": False, "error": "共享库里没有这个看板"}, status=404)
    directory = _safe_project_dir(raw_dir)
    if not directory:
        return web.json_response({"ok": False, "error": "项目目录不存在或越界"}, status=404)
    dst = directory / "storyboard"
    try:
        if dst.is_dir():
            outcome = delete_tree(dst, directory)
            if not outcome["ok"]:
                return web.json_response({
                    "ok": False,
                    "error": "删除旧看板副本失败：" + "; ".join(outcome["errors"]),
                    "failed": outcome["failed"],
                }, status=500)
        shutil.copytree(src, dst)
    except OSError as exc:
        return web.json_response({"ok": False, "error": f"导入失败：{exc}"}, status=500)
    return web.json_response({"ok": True, "id": sb_id, "dir": str(directory)})


@PromptServer.instance.routes.post("/xiaoneng-director/project/clear-active")
async def xnd_project_clear_active(_request: web.Request) -> web.Response:
    try:
        active_project_file().unlink(missing_ok=True)
    except OSError:
        pass
    apply_active_output_directory()
    return web.json_response({"ok": True})


@PromptServer.instance.routes.get("/xiaoneng-director/project/files")
async def xnd_project_files(request: web.Request) -> web.Response:
    info = active_project()
    if not info:
        return web.json_response({"ok": True, "files": [], "dir": ""})
    kind = str(request.query.get("kind") or "image").lower()
    subdir = SUBDIRS.get(kind, "images")
    exts = IMAGE_EXTS if kind == "image" else AUDIO_EXTS if kind == "audio" else VIDEO_EXTS
    proj_dir = Path(info["dir"])
    folder = proj_dir / subdir
    # v0.44.1：除子目录（递归）外还扫项目根目录——原生 SaveImage 默认空 subfolder，
    # Qwen Image 等外部工作流的产物落在根目录时也能进生成结果列表。
    scan_roots: list[tuple[Path, bool]] = []
    if folder.is_dir():
        scan_roots.append((folder, True))
    scan_roots.append((proj_dir, False))
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    entries: list[tuple[float, str, int, str]] = []
    for root, recursive in scan_roots:
        try:
            paths = root.rglob("*") if recursive else root.iterdir()
            for entry in paths:
                try:
                    if not entry.is_file() or entry.suffix.lower() not in exts:
                        continue
                    rel = entry.relative_to(proj_dir).as_posix()
                    if rel in seen:
                        continue
                    seen.add(rel)
                    st = entry.stat()
                    entries.append((st.st_mtime, entry.name, st.st_size, rel.rsplit("/", 1)[0] if "/" in rel else ""))
                except OSError:
                    continue
        except OSError:
            continue
    entries.sort(reverse=True)
    for mtime, filename, size, sub in entries[:200]:
        files.append({
            "filename": filename,
            "subfolder": sub,
            "type": "output",
            "kind": kind,
            "size": size,
            "mtime": mtime,
        })
    return web.json_response({"ok": True, "files": files, "dir": info["dir"], "subfolder": subdir})


@PromptServer.instance.routes.post("/xiaoneng-director/project/file-delete")
async def xnd_project_file_delete(request: web.Request) -> web.Response:
    """v0.44.11：删除生成文件（素材视频 / 生成结果栏的删除按钮）。
    先按活动项目目录（subfolder → 项目根）定位；未打开项目、或产物实际落在
    ComfyUI 输出目录（当前/启动时原始目录）时，再回退到这些输出根目录查找。
    每个候选路径都校验不越出所属根目录；只删文件不删目录。"""
    info = active_project()
    try:
        body = await request.json()
    except Exception:
        body = {}
    filename = str((body or {}).get("filename") or "")
    subfolder = str((body or {}).get("subfolder") or "").replace("\\", "/").strip("/")
    file_type = str((body or {}).get("type") or "output").lower()
    if not filename or "/" in filename or "\\" in filename or filename in (".", ".."):
        return web.json_response({"ok": False, "error": "bad filename"}, status=400)
    if subfolder and any(part in ("", ".", "..") for part in subfolder.split("/")):
        return web.json_response({"ok": False, "error": "bad subfolder"}, status=400)
    roots: list[Path] = []
    if file_type == "input":
        # 浏览器上传的参考素材固定落在 input/<UPLOAD_SUBDIR>，只允许单层直接上传文件
        from minimax_h3_timeline_director import UPLOAD_SUBDIR
        upload_root = _input_dir().resolve() / UPLOAD_SUBDIR
        if subfolder and subfolder != UPLOAD_SUBDIR:
            return web.json_response({"ok": False, "error": "bad subfolder for input type"}, status=400)
        roots.append(upload_root)
    elif file_type == "output":
        if info:
            roots.append(Path(info["dir"]))
        for raw in (
            str(_folder_paths.get_output_directory()) if _folder_paths is not None else "",
            _ORIGINAL_OUTPUT_DIR,
        ):
            if raw:
                roots.append(Path(raw))
    else:
        return web.json_response({"ok": False, "error": "bad type"}, status=400)
    if not roots:
        return web.json_response({"ok": False, "error": "no active project"}, status=400)
    seen: set[str] = set()
    found: list[tuple[Path, Path]] = []
    for root in roots:
        try:
            root_real = root.resolve()
        except OSError:
            continue
        key = str(root_real).lower() if os.name == "nt" else str(root_real)
        if key in seen:
            continue
        seen.add(key)
        candidates: list[Path] = []
        if file_type == "output" and subfolder:
            candidates.append(root_real / subfolder / filename)
        candidates.append(root_real / filename)
        for cand in candidates:
            try:
                resolved = cand.resolve()
                resolved.relative_to(root_real)  # 防路径穿越/符号链接越界
            except (OSError, ValueError):
                continue
            if resolved.is_file():
                found.append((resolved, root_real))
    if not found:
        return web.json_response({"ok": False, "error": "not found"}, status=404)
    deleted: list[str] = []
    failed: list[dict[str, str]] = []
    for resolved, root_real in found:
        try:
            outcome = delete_file(resolved, root_real)
        except UnsafeDeletePath as exc:
            failed.append({"path": str(resolved), "error": str(exc)})
            continue
        if outcome["ok"] and outcome["deleted"]:
            deleted.append(resolved.relative_to(root_real).as_posix())
        elif not outcome["ok"]:
            failed.append({"path": str(resolved), "error": outcome["error"]})
    if failed:
        errors = [f"{entry['path']}: {entry['error']}" for entry in failed]
        return web.json_response({
            "ok": False,
            "error": "物理删除失败：" + "; ".join(errors),
            "deleted": deleted,
            "failed": failed,
            "errors": errors,
        }, status=500)
    return web.json_response({
        "ok": True,
        "deleted": deleted[0] if deleted else filename,
        "deletedPaths": deleted,
        "root": str(found[-1][1]),
    })


@PromptServer.instance.routes.post("/xiaoneng-director/project/asset-slots")
async def xnd_project_asset_slots(request: web.Request) -> web.Response:
    """v0.44.4：按 H3 提示词里的全局资产号（图N / 音频N）把项目素材登记进时间线池。

    故事看板导出只带提示词，段上的参考图/参考音频槽是空的——H3 拿不到资产图与音色，
    人物脸和台词声音全漂。本端点按请求里的 {pics, auds} 编号在项目 images/ audio/ 里
    找对应文件（图N_*.png / 音频N_*.*），复制进 ComfyUI input 目录并返回池条目，
    前端把它们挂到各段的 images/audios 上。
    """
    info = active_project()
    if not info:
        return web.json_response({"ok": False, "error": "no active project"})
    try:
        body = await request.json()
    except Exception:  # pragma: no cover
        body = {}
    refs = body.get("refs") if isinstance(body.get("refs"), list) else []
    proj_dir = Path(info["dir"])

    def _scan(sub: str, exts: set[str], pattern: re.Pattern) -> dict[int, Path]:
        found: dict[int, Path] = {}
        folder = proj_dir / sub
        if not folder.is_dir():
            return found
        best: dict[int, tuple[float, Path]] = {}
        for entry in folder.rglob("*"):
            try:
                if not entry.is_file() or entry.suffix.lower() not in exts:
                    continue
                m = pattern.match(entry.name)
                if not m:
                    continue
                num = int(m.group(1))
                st = entry.stat()
                if num not in best or st.st_mtime > best[num][0]:
                    best[num] = (st.st_mtime, entry)
            except OSError:
                continue
        for num, (_mt, path) in best.items():
            found[num] = path
        return found

    img_map = _scan("images", IMAGE_EXTS, re.compile(r"^(?:图|Picture|picture|asset_)(\d+)"))
    aud_map = _scan("audio", AUDIO_EXTS, re.compile(r"^音频(\d+)"))

    in_dir = Path(_folder_paths.get_input_directory()) if _folder_paths else proj_dir / "_media"
    stage = in_dir / "minimax_h3_timeline_director"
    stage.mkdir(parents=True, exist_ok=True)

    def _dims(path: Path) -> tuple[int, int]:
        try:
            from PIL import Image
            with Image.open(path) as im:
                return int(im.width), int(im.height)
        except Exception:  # pragma: no cover
            return 0, 0

    def _dur(path: Path) -> float:
        try:
            import wave
            with wave.open(str(path), "rb") as w:
                return round(w.getnframes() / float(w.getframerate()), 3)
        except Exception:
            pass
        try:  # flac/ogg/m4a：wave 读不了，走 torchaudio
            import torchaudio
            info = torchaudio.info(str(path))
            return round(info.num_frames / float(info.sample_rate), 3)
        except Exception:  # pragma: no cover
            return 0.0

    images_out: list[dict[str, Any]] = []
    audios_out: list[dict[str, Any]] = []
    seg_pairs: list[list[list[str]]] = []
    img_id: dict[int, str] = {}
    aud_id: dict[int, str] = {}
    for ref in refs:
        pics = [int(x) for x in (ref.get("pics") or []) if isinstance(x, (int, float))]
        auds = [int(x) for x in (ref.get("auds") or []) if isinstance(x, (int, float))]
        seg_imgs: list[str] = []
        seg_auds: list[str] = []
        for num in pics[:9]:
            src = img_map.get(num)
            if src is None:
                continue
            if num not in img_id:
                token = f"{os.getpid()}{len(images_out)}{num}"
                dest = stage / f"xndp_{token}_{src.name}"
                try:
                    shutil.copy2(src, dest)
                except OSError:
                    dest = src
                w, h = _dims(dest)
                entry = {"id": f"xndp_img_{num}_{token}", "file": str(dest.relative_to(in_dir)).replace("\\", "/"),
                         "name": src.name, "width": w, "height": h, "globalIndex": num}
                images_out.append(entry)
                img_id[num] = entry["id"]
            seg_imgs.append(img_id[num])
        for num in auds[:3]:
            # 提示词 <audio N> 为 1 基插入序＝音色号 N-1（VOICE 0 基：0 旁白/1 陈默…），
            # 项目音频文件按「音频{音色号}_」命名，故查表用 num-1。
            src = aud_map.get(num - 1)
            if src is None:
                continue
            if num not in aud_id:
                token = f"{os.getpid()}{len(audios_out)}{num}"
                dest = stage / f"xndp_{token}_{src.name}"
                try:
                    shutil.copy2(src, dest)
                except OSError:
                    dest = src
                entry = {"id": f"xndp_aud_{num}_{token}", "file": str(dest.relative_to(in_dir)).replace("\\", "/"),
                         "name": src.name, "duration": _dur(dest), "trimStart": 0, "audioMode": "reference",
                         "globalIndex": num}
                audios_out.append(entry)
                aud_id[num] = entry["id"]
            seg_auds.append(aud_id[num])
        seg_pairs.append([seg_imgs, seg_auds])
    return web.json_response({"ok": True, "images": images_out, "audios": audios_out, "seg": seg_pairs})


# 模块加载时按活动项目恢复输出目录（重启后各模块保存路径仍跟随项目）
try:
    apply_active_output_directory()
except Exception:  # pragma: no cover
    log.exception("apply active project output directory failed")

__all__ = ["director_home", "storyboards_dir", "active_project", "active_project_dir",
           "apply_active_output_directory"]
