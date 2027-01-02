"""Director Pack import/export for the MiniMax H3 xiaoneng_director.

Ported from the AIMixer ComfyUI-MiniMaxH3-Director director-pack
feature: one zip carries the timeline JSON plus every referenced media file,
so a whole shot list (prompts + reference images/audio/video) can be moved
between machines or between the two director UIs.

Native pack format (``minimax-h3-timeline-pack``):
    pack.json      format/version/metadata
    timeline.json  xiaoneng_director state (file paths are pack-relative)
    media/*        copied reference media

Import also accepts the AIMixer ``minimax-h3-director-pack`` format
(``.mmxpack.zip``) and maps its global/segments fields into xiaoneng_director.
"""

from __future__ import annotations

import asyncio
import copy
import io
import json
import logging
import os
import re
import shutil
import tempfile
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

import folder_paths
from aiohttp import web
from server import PromptServer

log = logging.getLogger("xiaoneng_director.Pack")

PACK_FORMAT = "minimax-h3-timeline-pack"
DIRECTOR_PACK_FORMAT = "minimax-h3-director-pack"
PACK_VERSION = 1
PACK_SUBDIR = "timeline_director_packs"
NATIVE_SUFFIX = ".m3tdpack.zip"

MAX_UNCOMPRESSED = 8 * 1024 * 1024 * 1024
MAX_ZIP_ENTRIES = 4000
MAX_SINGLE_FILE = 4 * 1024 * 1024 * 1024
PACK_TTL_SEC = 60 * 60

# Inter-segment guide overlap applied when importing an AIMixer director pack.
# AIMixer's own ``continuityOverlapFrames`` default is 22; the director pack we
# generate uses 39 frames (an H3-legal 5+17n window). A pack that declares its
# own overlap wins, snapped down to the nearest legal value.
DEFAULT_GUIDE_OVERLAP = 39

MEDIA_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff",
    ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma",
    ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg",
}
SAFE_REL_RE = re.compile(r"^[A-Za-z0-9_./()\- ]+$")


def _input_root() -> Path:
    return Path(folder_paths.get_input_directory()).resolve()


def _export_root() -> Path:
    root = Path(tempfile.gettempdir()) / "m3td_pack_export"
    root.mkdir(parents=True, exist_ok=True)
    for path in root.glob(f"*{NATIVE_SUFFIX}"):
        try:
            if time.time() - path.stat().st_mtime >= PACK_TTL_SEC:
                path.unlink(missing_ok=True)
        except OSError:
            pass
    return root


def _safe_rel(value: Any) -> str:
    """Normalize a media path to a safe posix path inside ComfyUI input."""
    rel = str(value or "").replace("\\", "/").strip().lstrip("./")
    if not rel:
        return ""
    parts = [p for p in rel.split("/") if p and p != ".."]
    if not parts or any(p in (".", "..") for p in parts):
        return ""
    rel = "/".join(parts)
    if not SAFE_REL_RE.match(rel):
        return ""
    return rel


def _legit_guide_frames(requested: Any, maximum: int) -> int:
    """Snap a requested guide overlap down to an H3-legal frame count.

    Legal guide windows are 0 (hard cut), 1 (touching), or 5+17n frames, and
    must be strictly smaller than the shorter of the two adjoining segments.
    """
    try:
        value = int(requested)
    except (TypeError, ValueError):
        value = DEFAULT_GUIDE_OVERLAP
    if value <= 1:
        return max(0, min(value, maximum))
    # Largest 5+17n not exceeding both the requested value and the cap.
    upper = min(value, maximum)
    if upper < 5:
        return 1 if upper > 0 else 0
    return 5 + 17 * ((upper - 5) // 17)


def _media_files(state: dict) -> list[str]:
    """Collect every media path referenced by a xiaoneng_director state."""
    paths: list[str] = []
    for key in ("videoClips", "images", "audios"):
        for item in (state.get(key) or []) if isinstance(state.get(key), list) else []:
            if isinstance(item, dict):
                value = _safe_rel(item.get("file"))
                if value:
                    paths.append(value)
    return paths


def _load_media(state: dict, rel: str) -> Path | None:
    root = _input_root()
    candidate = (root / rel.replace("/", os.sep)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file() or candidate.suffix.lower() not in MEDIA_EXTS:
        return None
    return candidate


def build_native_pack(state: dict) -> bytes:
    """Serialize a xiaoneng_director state + its media into a zip."""
    if not isinstance(state, dict):
        raise ValueError("timeline must be an object")
    data = copy.deepcopy(state)
    media_list = _media_files(data)
    if len(media_list) > MAX_ZIP_ENTRIES:
        raise ValueError("Too many media files to export")

    buf = io.BytesIO()
    seen: dict[str, str] = {}
    missing: list[str] = []
    total = 0
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for index, rel in enumerate(media_list):
            if rel in seen:
                continue
            source = _load_media(data, rel)
            if source is None:
                missing.append(rel)
                continue
            size = source.stat().st_size
            if size > MAX_SINGLE_FILE or total + size > MAX_UNCOMPRESSED:
                raise ValueError("Media in timeline exceeds export size limit")
            ext = source.suffix.lower()
            name = f"media/{index:04d}{ext}"
            seen[rel] = name
            zf.write(source, name)
            total += size

        for key in ("videoClips", "images", "audios"):
            items = data.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    rel = _safe_rel(item.get("file"))
                    if rel and rel in seen:
                        item["file"] = seen[rel]

        pack_meta = {
            "format": PACK_FORMAT,
            "formatVersion": PACK_VERSION,
            "timelineNode": "MiniMaxH3TimelinePlanner",
            "mediaCount": len(seen),
            "missing": missing,
        }
        zf.writestr("pack.json", json.dumps(pack_meta, ensure_ascii=False, indent=2))
        zf.writestr("timeline.json", json.dumps(data, ensure_ascii=False, indent=2))
    return buf.getvalue()


def _validate_entry(info: zipfile.ZipInfo, total: int) -> str:
    name = str(info.filename or "").replace("\\", "/").strip()
    if not name or name.endswith("/") or name.startswith("__MACOSX/") or name.startswith("."):
        return ""
    parts = [p for p in name.split("/") if p]
    if any(p in (".", "..") for p in parts):
        raise ValueError(f"Unsafe path in pack: {info.filename}")
    if any(p.startswith(".") for p in parts):
        return ""
    if info.file_size > MAX_SINGLE_FILE or total + info.file_size > MAX_UNCOMPRESSED:
        raise ValueError("Pack exceeds size limit")
    return name


def extract_pack(data: bytes, dest: Path) -> dict:
    """Safely extract a director-pack zip and return its pack.json metadata."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ValueError("Pack has too many files")
        total = 0
        kept: list[tuple[str, zipfile.ZipInfo]] = []
        for info in infos:
            rel = _validate_entry(info, total)
            if not rel:
                continue
            total += max(0, int(info.file_size or 0))
            kept.append((rel, info))
        if not kept:
            raise ValueError("Pack zip is empty")
        for rel, info in kept:
            target = (dest / rel.replace("/", os.sep)).resolve()
            try:
                target.relative_to(dest.resolve())
            except ValueError as exc:
                raise ValueError(f"Unsafe path in pack: {rel}") from exc
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    pack_meta_path = dest / "pack.json"
    if pack_meta_path.is_file():
        try:
            meta = json.loads(pack_meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
        if not isinstance(meta, dict):
            meta = {}
    else:
        meta = {}
    fmt = str(meta.get("format") or "")
    if fmt and fmt not in (PACK_FORMAT, DIRECTOR_PACK_FORMAT):
        raise ValueError(f"Unsupported pack format: {fmt}")
    version = int(meta.get("formatVersion") or 1)
    if version > PACK_VERSION:
        raise ValueError(f"Pack formatVersion {version} is newer than this plugin")
    return meta


def _copy_media_to_input(extracted: Path, rel: str, pack_id: str) -> str:
    """Copy one pack-relative media file into ComfyUI input; return new relative path."""
    rel = _safe_rel(rel)
    if not rel:
        return ""
    source = (extracted / rel.replace("/", os.sep)).resolve()
    try:
        source.relative_to(extracted.resolve())
    except ValueError:
        return ""
    if not source.is_file() or source.suffix.lower() not in MEDIA_EXTS:
        return ""
    dest_rel = f"{PACK_SUBDIR}/{pack_id}/{rel}"
    dest = (_input_root() / dest_rel.replace("/", os.sep)).resolve()
    try:
        dest.relative_to(_input_root())
    except ValueError:
        return ""
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Byte copy with a short retry avoids transient Windows file-lock errors
    # that shutil.copy2 can hit when the file was just written/extracted.
    for attempt in range(3):
        try:
            with open(source, "rb") as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            break
        except PermissionError:
            if attempt == 2:
                raise
            time.sleep(0.05)
    return dest_rel


def _media_name(item: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            nested = _media_name(value, keys)
            if nested:
                return nested
    return ""


def _map_director_pack(extracted: Path, pack_id: str) -> dict:
    """Map an AIMixer minimax-h3-director-pack timeline into Director state."""
    timeline_path = extracted / "timeline.json"
    source: dict = {}
    if timeline_path.is_file():
        try:
            loaded = json.loads(timeline_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                source = loaded
        except Exception:
            source = {}

    state: dict = {
        "version": 10,
        "fps": 24,
        "globalPrompt": "",
        # Director-pack import defaults (operator preference): always land with
        # the second/high-resolution pass ON, the H3 3D bf16 latent upscaler
        # selected, and 2 high-resolution steps. These are unconditional so a
        # pack that omits (or disables) the field still opens in the preferred
        # two-stage configuration; the operator can still change it afterwards.
        "secondPass": True,
        "secondPassModel": "minimax_h3_latent_upscaler_3d_bf16.safetensors",
        "secondPassHighSteps": 2,
        "selection": {"start": 0, "duration": 5},
        "videoAudioEnabled": True,
        "videoClips": [],
        "images": [],
        "audios": [],
        "segmentConfig": {"count": 1, "activeIndex": 0, "mode": "timeline", "segments": []},
    }

    global_block = source.get("global") if isinstance(source.get("global"), dict) else {}
    state["globalPrompt"] = str(global_block.get("prompt") or "")

    def ref_global_index(ref: dict) -> int | None:
        """Pack refs carry a 0-based slot index; prompts address the 1-based global number."""
        value = ref.get("index")
        if isinstance(value, bool):
            return None
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return number + 1 if number >= 0 else None

    def _ref_list(value) -> list:
        """v0.44.28 导入修复：部分导演包把 refAudios/refs 写成单对象 {"index": 1} 而非数组
        （异乡除夕包实证）——for 迭代 dict 得到字符串键、isinstance dict 判 False，
        音频/图片引用被整段静默丢弃，段素材槽全空。此处统一归一化 dict → [dict]。"""
        if isinstance(value, dict):
            return [value]
        return value if isinstance(value, list) else []

    def add_image(rel: str, name: str = "", global_index: int | None = None) -> str | None:
        new_rel = _copy_media_to_input(extracted, rel, pack_id)
        if not new_rel:
            return None
        item = {"id": uuid.uuid4().hex, "file": new_rel, "name": name or Path(new_rel).name, "width": 0, "height": 0}
        if global_index is not None:
            item["globalIndex"] = global_index
        state["images"].append(item)
        return str(item["id"])

    def add_audio(rel: str, name: str = "", global_index: int | None = None) -> str | None:
        new_rel = _copy_media_to_input(extracted, rel, pack_id)
        if not new_rel:
            return None
        item = {"id": uuid.uuid4().hex, "file": new_rel, "name": name or Path(new_rel).name,
                "duration": 0, "trimStart": 0, "audioMode": "reference"}
        if global_index is not None:
            item["globalIndex"] = global_index
        state["audios"].append(item)
        return str(item["id"])

    for ref in _ref_list(global_block.get("refs")):
        if isinstance(ref, dict):
            add_image(_media_name(ref, ("imageFile", "image_file")), str(ref.get("fileName") or ref.get("name") or ""), ref_global_index(ref))
    for ref in _ref_list(global_block.get("refAudios") or global_block.get("ref_audios")):
        if isinstance(ref, dict):
            add_audio(_media_name(ref, ("audioFile", "audio_file")), str(ref.get("fileName") or ref.get("name") or ""), ref_global_index(ref))

    source_segments = source.get("segments") or []
    if not isinstance(source_segments, list):
        source_segments = []
    output = source.get("output") if isinstance(source.get("output"), dict) else {}

    # Inter-segment guidance follows the AIMixer director-pack contract:
    #   master = output.continuityEnabled (default off when absent)
    #   frames = output.continuityOverlapFrames (snapped to a legal window)
    #   per-seam = segment.continuityFromPrev (default true for legacy packs)
    # Guidance applies only when master AND the segment flag are both on. The
    # applied frame window is stored per segment as ``guideFrames`` so a single
    # imported seam can later be re-set independently in the director UI.
    def _pack_flag(value):
        if isinstance(value, str):
            return value.strip().lower() not in ("0", "false", "off", "no", "")
        return bool(value)

    master_on = _pack_flag(output.get("continuityEnabled", output.get("continuity_enabled")))
    requested_overlap = (
        output.get("continuityOverlapFrames")
        if output.get("continuityOverlapFrames") is not None
        else output.get("continuity_overlap_frames")
    )
    if requested_overlap is None:
        requested_overlap = DEFAULT_GUIDE_OVERLAP

    frames_per_segment = 124
    mapped_segments: list[dict] = []
    cursor = 0
    previous_length = 0
    applied_overlap = 0
    for index, seg in enumerate(source_segments):
        if not isinstance(seg, dict):
            continue
        length = seg.get("frameCount") or seg.get("length") or frames_per_segment
        try:
            length = max(1, int(length))
        except (TypeError, ValueError):
            length = frames_per_segment
        # 段级引导：主开关 + 段级 continuityFromPrev 同时为真才开；首段无上游。
        # 缺失 continuityFromPrev 的旧包按 true 处理（搅拌手兼容语义）。
        raw_flag = seg.get("continuityFromPrev", seg.get("continuity_from_prev"))
        if raw_flag is None:
            seg_wants_guide = True
        elif isinstance(raw_flag, str):
            seg_wants_guide = _pack_flag(raw_flag)
        else:
            seg_wants_guide = bool(raw_flag)
        guide_on = index > 0 and master_on and seg_wants_guide
        # Only seams after the first segment can carry a guide overlap, and the
        # overlap must remain strictly smaller than both adjoining segments.
        cap = min(length, previous_length) - 1 if index and previous_length else 0
        legal_frames = _legit_guide_frames(requested_overlap, cap) if cap > 0 else 0
        overlap = legal_frames if guide_on else 0
        start = cursor - overlap if overlap > 0 else cursor
        end = start + length
        cursor = end
        previous_length = length
        if overlap > 0:
            applied_overlap = overlap
        image_ids: list[str] = []
        audio_ids: list[str] = []
        for ref in _ref_list(seg.get("refs")):
            if isinstance(ref, dict):
                new_id = add_image(_media_name(ref, ("imageFile", "image_file")), str(ref.get("fileName") or ref.get("name") or ""), ref_global_index(ref))
                if new_id:
                    image_ids.append(new_id)
        for ref in _ref_list(seg.get("refAudios") or seg.get("ref_audios")):
            if isinstance(ref, dict):
                new_id = add_audio(_media_name(ref, ("audioFile", "audio_file")), str(ref.get("fileName") or ref.get("name") or ""), ref_global_index(ref))
                if new_id:
                    audio_ids.append(new_id)
        gen = seg.get("genImage") if isinstance(seg.get("genImage"), dict) else {}
        gen_image = _media_name(gen, ("imageFile", "image_file")) or _media_name(seg, ("imageFile", "image_file"))
        if gen_image:
            new_id = add_image(gen_image)
            if new_id:
                image_ids.insert(0, new_id)
        mapped_segments.append({
            "startFrame": start,
            "endFrame": end,
            "images": image_ids[:9],
            "audios": audio_ids[:3],
            "prompt": str(seg.get("prompt") or ""),
            "run": True,
            # Persist the guide decision explicitly so the director UI shows
            # the imported seam state instead of falling back to "legacy all on".
            "continuityFromPrev": guide_on,
            "guideFrames": legal_frames if legal_frames > 0 else DEFAULT_GUIDE_OVERLAP,
        })

    if not mapped_segments:
        mapped_segments = [{"startFrame": 0, "endFrame": frames_per_segment, "images": [], "audios": [], "prompt": state["globalPrompt"], "run": True}]

    state["segmentConfig"] = {
        "count": len(mapped_segments),
        "activeIndex": 0,
        "mode": "timeline",
        "segments": mapped_segments,
    }
    # Persist the applied guide overlap so a re-export carries the same seams.
    state["guideOverlapFrames"] = applied_overlap
    total_frames = max(1, cursor)
    state["selection"] = {"start": 0, "duration": round(total_frames / 24.0, 3)}

    if output.get("width"):
        state["width"] = output.get("width")
    if output.get("height"):
        state["height"] = output.get("height")

    video_info = source.get("video") if isinstance(source.get("video"), dict) else {}
    video_rel = _media_name(video_info, ("videoFile", "video_file"))
    if video_rel:
        new_rel = _copy_media_to_input(extracted, video_rel, pack_id)
        if new_rel:
            state["videoClips"].append({
                "id": uuid.uuid4().hex, "file": new_rel, "name": Path(new_rel).name,
                "start": 0, "duration": 10, "trimStart": 0, "hasAudio": bool(state["videoAudioEnabled"]),
            })
    for clip in source.get("videoClips") or []:
        if not isinstance(clip, dict):
            continue
        rel = _media_name(clip, ("videoFile", "video_file"))
        if not rel:
            continue
        new_rel = _copy_media_to_input(extracted, rel, pack_id)
        if new_rel:
            state["videoClips"].append({
                "id": uuid.uuid4().hex, "file": new_rel, "name": Path(new_rel).name,
                "start": 0, "duration": 10, "trimStart": 0, "hasAudio": bool(state["videoAudioEnabled"]),
            })
    return state


def import_pack(data: bytes) -> dict:
    """Import a pack zip; return {state, packId, format, missing}."""
    pack_id = uuid.uuid4().hex[:12]
    dest = _input_root() / PACK_SUBDIR / pack_id
    meta = extract_pack(data, dest)
    fmt = str(meta.get("format") or PACK_FORMAT)
    if fmt == DIRECTOR_PACK_FORMAT:
        state = _map_director_pack(dest, pack_id)
    else:
        timeline_path = dest / "timeline.json"
        if not timeline_path.is_file():
            raise ValueError("Pack is missing timeline.json")
        try:
            state = json.loads(timeline_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError("Pack timeline.json is invalid") from exc
        if not isinstance(state, dict):
            raise ValueError("Pack timeline.json is invalid")
        state = copy.deepcopy(state)
        for key in ("videoClips", "images", "audios"):
            items = state.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and item.get("file"):
                    item["file"] = _copy_media_to_input(dest, str(item["file"]), pack_id) or str(item["file"])
    return {"state": state, "packId": pack_id, "format": fmt, "missing": list(meta.get("missing") or [])}


@PromptServer.instance.routes.post("/minimax_h3_timeline/pack/export")
async def pack_export(request: web.Request) -> web.Response:
    try:
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError("Request body must be an object")
        data = build_native_pack(payload.get("timeline") or payload.get("state") or {})
        name = f"timeline_director_pack_{int(time.time())}"
        return web.Response(
            body=data,
            content_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{name}{NATIVE_SUFFIX}"',
                     "Cache-Control": "no-store"},
        )
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except Exception:
        log.exception("Director pack export failed")
        return web.json_response({"error": "Cannot export director pack"}, status=500)


@PromptServer.instance.routes.post("/minimax_h3_timeline/pack/import")
async def pack_import(request: web.Request) -> web.Response:
    try:
        reader = await request.multipart()
        field = await reader.next()
        if field is None or field.name != "pack":
            raise ValueError("Missing pack upload field")
        data = await field.read()
        if not data:
            raise ValueError("Uploaded pack is empty")
        if len(data) > MAX_UNCOMPRESSED:
            raise ValueError("Uploaded pack is too large")
        result = await asyncio.get_running_loop().run_in_executor(None, import_pack, data)
        return web.json_response({"ok": True, **result})
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except Exception:
        log.exception("Director pack import failed")
        return web.json_response({"error": "Cannot import director pack"}, status=500)


__all__ = ["build_native_pack", "import_pack", "PACK_FORMAT", "DIRECTOR_PACK_FORMAT"]
