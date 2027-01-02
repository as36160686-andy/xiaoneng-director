"""输出目录里的"最新成片"查询。

背景：导演台独立工作台的成片播放区原先只靠轮询 ``/history`` 取最新视频。
ComfyUI 的 history 只存在内存里，**服务端一重启就清空**，于是重启后播放区
永远空白（成片文件明明还在输出目录里）。这里补一条直接扫盘的通路：

    GET /minimax_h3_timeline/latest_video
    → {"filename": "ComfyUI_00045_.mp4", "subfolder": "video", "type": "output", ...}

前端据此在 history 查不到时兜底加载，服务器重启也不丢成片。
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from aiohttp import web
from server import PromptServer

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv", ".m4v"}

# 扫描上限：输出目录可能很大，限制遍历量避免接口卡住
MAX_ENTRIES = 60000
MAX_DEPTH = 3


def _output_root() -> Path:
    try:
        import folder_paths

        return Path(folder_paths.get_output_directory())
    except Exception:  # pragma: no cover - ComfyUI 未就绪时兜底
        return Path("output")


def _iter_video_files(root: Path, max_entries: int = MAX_ENTRIES, max_depth: int = MAX_DEPTH):
    """深度优先遍历，产出 (文件, 相对子目录)。限制条目数与深度。"""
    stack = [(root, "", 0)]
    seen = 0
    while stack:
        current, rel, depth = stack.pop()
        try:
            entries = list(os.scandir(current))
        except (OSError, PermissionError):
            continue
        for entry in entries:
            seen += 1
            if seen > max_entries:
                return
            try:
                if entry.is_dir(follow_symlinks=False):
                    if depth < max_depth:
                        stack.append((Path(entry.path), f"{rel}/{entry.name}" if rel else entry.name, depth + 1))
                elif entry.is_file(follow_symlinks=False):
                    if Path(entry.name).suffix.lower() in VIDEO_EXTS:
                        yield Path(entry.path), (rel.replace("/", "\\") if rel else "")
            except (OSError, PermissionError):
                continue


def _file_key(rel: str, name: str) -> str:
    """与前端 fileKey 对齐：output|<subfolder>|filename（子目录统一正斜杠）。"""
    rel = (rel or "").replace("\\", "/").strip("/")
    return f"output|{rel}|{name}"


def find_latest_video(
    root: Path | None = None,
    exclude: set[str] | list[str] | None = None,
    prefer: set[str] | list[str] | None = None,
) -> dict[str, Any] | None:
    """返回输出目录里修改时间最新的视频文件信息。

    ``exclude`` 为不参与候选的 fileKey（如插帧放大产物），``prefer`` 为优先
    选取的 fileKey（如已登记的导演台成片），二者配合避免重启后扫盘把插帧
    放大产物当作成片回灌到素材视频栏。
    """
    base = root or _output_root()
    if not base.exists():
        return None
    excluded = set(exclude or ())
    preferred_keys = set(prefer or ())
    newest: tuple[float, Path, str] | None = None
    preferred: tuple[float, Path, str] | None = None
    for path, rel in _iter_video_files(base):
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        key = _file_key(rel, path.name)
        if key in excluded:
            continue
        if newest is None or mtime > newest[0]:
            newest = (mtime, path, rel)
        if key in preferred_keys and (preferred is None or mtime > preferred[0]):
            preferred = (mtime, path, rel)
    chosen = preferred or newest
    if chosen is None:
        return None
    mtime, path, rel = chosen
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {
        "filename": path.name,
        "subfolder": rel,
        "type": "output",
        "size": size,
        "mtime": mtime,
        "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime)),
    }


@PromptServer.instance.routes.get("/minimax_h3_timeline/latest_video")
async def latest_video_route(request: web.Request) -> web.Response:
    try:
        exclude = [s for s in request.query.get("exclude", "").split(",") if s]
        prefer = [s for s in request.query.get("prefer", "").split(",") if s]
        info = find_latest_video(exclude=exclude, prefer=prefer)
    except Exception as exc:  # pragma: no cover - 兜底，不让接口把前端带崩
        return web.json_response({"error": str(exc)}, status=500)
    if not info:
        return web.json_response({"error": "No video found in the output directory"}, status=404)
    return web.json_response(info)
