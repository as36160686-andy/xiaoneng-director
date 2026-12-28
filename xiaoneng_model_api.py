"""HTTP APIs for the Xiaoneng Director "模型加载" settings panel.

The three image integration nodes (``xiaoneng_Qwen2.1`` / ``xiaoneng_Moss`` /
``xiaoneng_ReferenceImageGen``) keep their model file names as plain STRING
inputs.  In the standalone workbench the model addresses are configured in
顶栏「设置」(per module, separated) instead of cluttering the generation form.

These routes let the settings panel:

* ``GET /xiaoneng-director/model-roots`` report ComfyUI's configured model
  roots (``folder_paths``) and available model files per category, so the
  default model address is always ComfyUI's own model directory;
* ``GET /xiaoneng-director/model-browser?dir=<path>`` browse folders on the
  local machine and pick a model file manually.  When the chosen file lives
  under a ComfyUI-registered folder, the response also returns its
  ComfyUI-relative name (used by the node's default loader); files outside
  those folders are returned as absolute paths, which
  ``_resolve_model_path`` in ``xiaoneng_image_nodes.py`` loads directly.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import folder_paths
from aiohttp import web
from server import PromptServer

log = logging.getLogger("xiaoneng_director.model_api")

CATEGORIES = ("diffusion_models", "text_encoders", "vae", "loras")
MODEL_EXTS = {
    ".safetensors", ".ckpt", ".pt", ".pth", ".bin",
    ".gguf", ".sft", ".pt2", ".pkl", ".onnx",
}


def comfyui_models_dir() -> str:
    """ComfyUI's own models folder (the default model address)."""
    return str(Path(folder_paths.models_dir).resolve())


def model_roots() -> list[str]:
    """Unique model root folders registered with ComfyUI (default first)."""
    roots: list[str] = []
    for category in CATEGORIES:
        for path in folder_paths.get_folder_paths(category):
            resolved = Path(path).resolve()
            # Strip the category subfolder so the user sees a model root like
            # E:\models or ...\ComfyUI\models rather than E:\models\vae.
            if resolved.name in {"diffusion_models", "text_encoders", "vae", "loras", "unet", "clip"}:
                resolved = resolved.parent.resolve()
            root = str(resolved)
            if root not in roots:
                roots.append(root)
    own = comfyui_models_dir()
    if own not in roots:
        roots.insert(0, own)
    return roots


def comfy_relative_name(path: Path) -> str | None:
    """Return the folder_paths-relative model name if ``path`` is under a ComfyUI folder."""
    resolved = path.resolve()
    for category in CATEGORIES:
        for base in folder_paths.get_folder_paths(category):
            base_resolved = Path(base).resolve()
            try:
                rel = resolved.relative_to(base_resolved)
            except ValueError:
                continue
            return rel.as_posix()
    return None


def resolve_model_path(category: str, name: str) -> str:
    """Resolve a ComfyUI-relative model name or a manually chosen absolute path.

    ``folder_paths.get_full_path_or_raise`` strips the drive letter from
    Windows absolute paths, so absolute addresses have to be checked first.
    """
    value = str(name or "").strip()
    if os.path.isabs(value) and os.path.isfile(value):
        return value
    return folder_paths.get_full_path_or_raise(category, value)


def _safe_dir(path_str: str) -> Path:
    """Resolve a user-supplied directory, falling back to ComfyUI's models dir."""
    candidate = Path(path_str or "").expanduser()
    if not candidate.is_absolute():
        candidate = Path(comfyui_models_dir()) / candidate
    try:
        resolved = candidate.resolve()
    except OSError:
        resolved = Path(comfyui_models_dir()).resolve()
    if not resolved.is_dir():
        resolved = Path(comfyui_models_dir()).resolve()
    return resolved


def _dir_listing(directory: Path) -> dict:
    dirs: list[dict] = []
    files: list[dict] = []
    try:
        entries = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except OSError:
        entries = []
    for entry in entries:
        if len(dirs) + len(files) >= 600:
            break
        try:
            if entry.is_dir():
                dirs.append({"name": entry.name, "path": str(entry.resolve())})
            elif entry.is_file() and entry.suffix.lower() in MODEL_EXTS:
                rel = comfy_relative_name(entry)
                files.append({
                    "name": entry.name,
                    "path": str(entry.resolve()),
                    "comfyRelative": rel,
                    "size": entry.stat().st_size,
                })
        except OSError:
            continue
    parent = directory.parent
    return {
        "ok": True,
        "dir": str(directory),
        "parent": str(parent) if parent != directory else "",
        "roots": model_roots(),
        "dirs": dirs,
        "files": files,
    }


@PromptServer.instance.routes.get("/xiaoneng-director/model-roots")
async def xnd_model_roots(request: web.Request) -> web.Response:
    try:
        return web.json_response({
            "ok": True,
            "defaultRoot": comfyui_models_dir(),
            "roots": model_roots(),
            "files": {
                category: folder_paths.get_filename_list(category)
                for category in CATEGORIES
            },
        })
    except Exception:
        log.exception("Failed to read ComfyUI model roots")
        return web.json_response({"error": "Cannot read model roots"}, status=500)


@PromptServer.instance.routes.get("/xiaoneng-director/model-browser")
async def xnd_model_browser(request: web.Request) -> web.Response:
    try:
        directory = _safe_dir(request.query.get("dir", ""))
        return web.json_response(_dir_listing(directory))
    except Exception:
        log.exception("Failed to browse model directory")
        return web.json_response({"error": "Cannot browse model directory"}, status=500)


__all__ = ["comfyui_models_dir", "model_roots", "comfy_relative_name", "resolve_model_path"]
