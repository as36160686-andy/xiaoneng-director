"""HTTP API for inspecting and clearing MiniMax H3 segment latent caches.

Selective ("选择运行") sampling writes two files per sampled segment into
ComfyUI's ``output/minimax_h3_segment_cache`` folder:

* ``seg_XXXX.pt``              stable per-segment index cache (cross-run fill)
* ``<content fingerprint>.pt`` exact content-hash cache

Clearing them forces the next selective run to re-sample every segment and
rebuild the caches, which is what you want after changing resolution, prompts
or materials. Backup subdirectories (e.g. ``_polluted_backup_*``) are never
touched: only top-level ``*.pt`` files in the cache root are removed.
"""

from __future__ import annotations

import logging
from pathlib import Path

import folder_paths
from aiohttp import web
from server import PromptServer

from .minimax_h3_finite_segments import (
    SEGMENT_CACHE_FOLDER,
    _reset_segment_cache_indexes,
)
from director_physical_delete import UnsafeDeletePath, delete_file

log = logging.getLogger("xiaoneng_director.CacheAPI")

SCOPES = ("all", "indexed", "hashed")


def _cache_root() -> Path:
    return Path(folder_paths.get_output_directory()).resolve() / SEGMENT_CACHE_FOLDER


def _cache_entries(root: Path) -> list[Path]:
    """Top-level ``*.pt`` files only; nested backup folders are left alone."""
    try:
        if not root.exists() or not root.is_dir():
            return []
        return [
            path for path in root.iterdir()
            if path.is_file() and path.suffix.lower() == ".pt"
        ]
    except OSError:
        return []


def _matches_scope(path: Path, scope: str) -> bool:
    if scope == "all":
        return True
    indexed = path.name.startswith("seg_")
    return indexed if scope == "indexed" else not indexed


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def cache_stats() -> dict:
    root = _cache_root()
    entries = _cache_entries(root)
    indexed = [p for p in entries if p.name.startswith("seg_")]
    return {
        "ok": True,
        "scope": "all",
        "directory": str(root),
        "count": len(entries),
        "indexed": len(indexed),
        "hashed": len(entries) - len(indexed),
        "bytes": sum(_size(p) for p in entries),
    }


@PromptServer.instance.routes.post("/minimax_h3_timeline/cache/stats")
async def cache_stats_route(request: web.Request) -> web.Response:
    try:
        return web.json_response(cache_stats())
    except Exception:
        log.exception("Segment cache inspection failed")
        return web.json_response({"error": "Cannot inspect segment cache"}, status=500)


@PromptServer.instance.routes.post("/minimax_h3_timeline/cache/clear")
async def cache_clear_route(request: web.Request) -> web.Response:
    try:
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        scope = str((payload or {}).get("scope") or "all").strip().lower()
        if scope not in SCOPES:
            return web.json_response({"error": f"Invalid cache scope: {scope}"}, status=400)

        root = _cache_root()
        targets = [p for p in _cache_entries(root) if _matches_scope(p, scope)]
        deleted = 0
        freed = 0
        errors: list[str] = []
        root_resolved = root.resolve()
        for path in targets:
            try:
                resolved = path.resolve()
                # Defence in depth: never follow a symlink out of the cache root.
                if resolved.parent != root_resolved:
                    continue
                size = _size(resolved)
                outcome = delete_file(resolved, root_resolved)
                if outcome["ok"] and outcome["deleted"]:
                    deleted += 1
                    freed += size
                elif not outcome["ok"]:
                    errors.append(f"{path.name}: {outcome['error']}")
            except (OSError, UnsafeDeletePath) as exc:
                errors.append(f"{path.name}: {exc}")

        # The lazy fallback scanners memoise file lists in module globals. Reset
        # them so a later selective run cannot resurrect a deleted cache entry.
        try:
            _reset_segment_cache_indexes()
        except Exception:
            log.warning("Unable to reset in-memory segment cache indexes", exc_info=True)

        remaining = _cache_entries(root)
        return web.json_response({
            "ok": not errors,
            "scope": scope,
            "directory": str(root),
            "deleted": deleted,
            "freed": freed,
            "remaining": len(remaining),
            "remainingBytes": sum(_size(p) for p in remaining),
            "errors": errors,
        }, status=500 if errors else 200)
    except Exception:
        log.exception("Segment cache clear failed")
        return web.json_response({"error": "Cannot clear segment cache"}, status=500)


__all__ = ["cache_stats", "SCOPES"]
