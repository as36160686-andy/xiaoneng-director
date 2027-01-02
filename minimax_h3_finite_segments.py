"""Plugin-owned finite MiniMax H3 long-video planning and sampling."""

from __future__ import annotations
import os
import gc
import logging
import time

import copy
import datetime as _dt
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import torch
import folder_paths
from comfy.nested_tensor import NestedTensor
from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder
import comfy.audio
from comfy_extras.nodes_audio import AudioConcat, vae_decode_audio

from .experimental_latent_guide import (
    _apply_linear_temporal_noise_mask,
    _valid_guide_frames,
)
from .drift_control_av import (
    drift_control_step_count,
    install_drift_control_av_model,
)
from .selflift_runtime.h3_upscaler import checkpoint_is_h3_compatible
from .tela_handoff import can_use_tela_single_stage, sample_single_stage_tela
from .minimax_h3_timeline_director import (
    TimelinePlan,
    _require_timeline_plan,
    _timeline_for_prompt_index,
    _omit_silent_segment_ref_audio,
    _apply_h3_guides,
    _audio_mode,
    _decode_audio,
    _safe_input_path,
    _timeline_video_audio,
)

H3_FPS = 24
FiniteSegmentPlan = io.Custom("MINIMAX_H3_FINITE_SEGMENT_PLAN")
FiniteLoopState = io.Custom("MINIMAX_H3_FINITE_LOOP_STATE")
SEGMENT_CACHE_FOLDER = "minimax_h3_segment_cache"


def _push_info(stage_label: str, msg: str) -> None:
    """Best-effort informational event (phase="info") for the frontend.

    2026-12-29: skip warnings / selection-run summaries happen during graph
    construction, long before any sampling progress event fires; without these
    the panel stays silent through that stretch and the run looks dead.
    Never raises — a missing stage_state module must not break graph building.
    """
    try:
        from . import stage_state as _ss
        _ss.push_info(stage_label, msg)
    except Exception:
        pass


def _segment_cache_dir() -> Path:
    directory = Path(folder_paths.get_output_directory()).resolve() / SEGMENT_CACHE_FOLDER
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _cache_path(cache_key: str) -> Path:
    safe = re.sub(r"[^0-9a-zA-Z_-]", "_", str(cache_key))[:80] or "segment"
    return _segment_cache_dir() / f"{safe}.pt"


# ---------------------------------------------------------------------------
# Segment-boundary VRAM/RAM cleanup (modelled after AIMixer's XB_VRAM_Cleanup).
# Controlled by env H3_SEGMENT_CLEANUP: off | light | full (default: light).
#   light: gc.collect() + torch.cuda.empty_cache() + aimdo VBAR reset
#   full : light + comfy.model_management.unload_all_models() + soft_empty_cache()
# The cache reset matters on DynamicVRAM (comfy-aimdo) systems: torch's cache
# alone does not release pages that aimdo keeps pinned behind its VBAR watermark.
# ---------------------------------------------------------------------------
def _segment_cleanup_mode(explicit: str = "") -> str:
    """Resolve the cleanup tier.

    ``explicit`` comes from the sampler node's ``segment_cleanup`` widget.  A
    concrete value (off/light/full) wins over the environment variable so the
    user can change tiers without restarting ComfyUI.  ``auto``/empty keeps the
    legacy behaviour of reading H3_SEGMENT_CLEANUP (default light).
    """
    requested = str(explicit or "").strip().lower()
    if requested in ("off", "light", "full"):
        return requested
    try:
        mode = os.environ.get("H3_SEGMENT_CLEANUP", "light").strip().lower()
    except Exception:
        mode = "light"
    return mode if mode in ("off", "light", "full") else "light"


def _vram_free_bytes() -> int:
    try:
        import comfy.model_management as mm
        return int(mm.get_free_memory())
    except Exception:
        pass
    try:
        if torch.cuda.is_available():
            return int(torch.cuda.mem_get_info()[0])
    except Exception:
        pass
    return 0


def _aimdo_reset_watermark() -> bool:
    """Let DynamicVRAM recompute its watermark so pinned pages can be freed."""
    try:
        import comfy_aimdo.model_vbar  # noqa: F401
        comfy_aimdo.model_vbar.vbars_reset_watermark_limits()
        return True
    except Exception:
        return False


def _segment_cleanup(segment_label: str = "", explicit_mode: str = "") -> str:
    """Run the configured cleanup at a segment boundary. Returns a short report."""
    mode = _segment_cleanup_mode(explicit_mode)
    if mode == "off":
        return ""
    import comfy.model_management as mm

    free_before = _vram_free_bytes()
    unloaded = 0
    if mode == "full":
        try:
            from comfy.model_management import current_loaded_models
            unloaded = len(list(current_loaded_models))
        except Exception:
            unloaded = 0
        try:
            mm.unload_all_models()
        except Exception as error:
            print(f"[H3段间清理] 卸载模型失败: {error}")

    gc.collect()
    aimdo_ok = _aimdo_reset_watermark()
    try:
        mm.soft_empty_cache()
    except Exception:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    free_after = _vram_free_bytes()
    freed_mb = max(0, free_after - free_before) / (1024 ** 2)
    parts = [f"[H3段间清理] {segment_label}".rstrip(), f"档位={mode}"]
    if mode == "full" and unloaded:
        parts.append(f"卸载模型={unloaded}")
    parts.append(f"显存释放≈{freed_mb:.0f}MB")
    if aimdo_ok:
        parts.append("aimdo水位已重置")
    report = " · ".join(parts)
    print(report)
    return report


def _as_segment_run_flag(value) -> bool:
    """Legacy timelines have no flag; missing values mean 'run'."""
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no")
    return value is not False


def _as_segment_continuity_flag(segment: dict, index: int) -> bool:
    """引用上段 is per-segment and switch-driven, never inferred from geometry.

    The first segment has no previous segment to reference. A missing flag keeps
    the legacy behaviour (on). A segment may also carry ``guideFrames``: a value
    of 0 explicitly means the seam is off even if the boolean flag is absent.
    """
    if not index:
        return False
    value = segment.get("continuityFromPrev")
    if value is None:
        frames = segment.get("guideFrames")
        if frames is not None:
            try:
                return int(frames) > 0
            except (TypeError, ValueError):
                return True
        return True
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value != 0
    return value is not False


def _segment_run_flags(finite: dict) -> list[bool]:
    flags = finite.get("run_flags")
    count = int(finite.get("segment_count") or 0)
    if not isinstance(flags, list) or len(flags) != count:
        return [True] * count
    return [bool(_as_segment_run_flag(value)) for value in flags]


def _cpu_latent(latent: dict) -> dict:
    result = dict(latent)
    samples = result.get("samples")
    if hasattr(samples, "cpu"):
        result["samples"] = samples.cpu()
    return result


def _model_fingerprint(model, sampler, sigmas) -> str:
    parts = [type(model).__name__, type(sampler).__name__]
    try:
        from .tela_handoff import _extract_checkpoint_path
        checkpoint = _extract_checkpoint_path(model)
        if checkpoint:
            stat = os.stat(checkpoint)
            parts.extend([os.path.basename(checkpoint), str(stat.st_size), str(stat.st_mtime_ns)])
    except Exception:
        pass
    patches_uuid = getattr(model, "patches_uuid", None)
    if patches_uuid is not None:
        parts.append(str(patches_uuid))
    try:
        parts.extend([str(len(sigmas)), f"{float(sigmas[0]):.6f}", f"{float(sigmas[-1]):.6f}"])
    except Exception:
        pass
    return "|".join(parts)


def _segment_cache_key(
    finite: dict, index: int, seed, continue_audio_latent: bool,
    ref_image_size: str, model, sampler, sigmas,
) -> str:
    overlaps = finite.get("segment_overlaps") or [int(finite.get("overlap_frames") or 0)] * int(finite["segment_count"])
    lengths = finite.get("segment_lengths") or [0] * int(finite["segment_count"])
    payload = {
        "cache_version": 1,
        "segment_plan": _finite_plan_for_segment(finite, index + 1),
        "prompt": finite["prompts"][index],
        "overlap": int(overlaps[index]),
        "length": int(lengths[index]),
        "seed": int(seed),
        "continue_audio_latent": bool(continue_audio_latent),
        "ref_image_size": str(ref_image_size),
        "second_pass": bool(finite.get("second_pass")),
        "second_pass_model": str(finite.get("second_pass_model") or ""),
        "second_pass_high_steps": finite.get("second_pass_high_steps"),
        "target_output_frames": int(finite.get("target_output_frames") or 0),
        "engine_force": resolve_engine_force(finite),
        "comfy_accelerators": accelerators_enabled_for_engine(resolve_engine_force(finite)),
        "model": _model_fingerprint(model, sampler, sigmas),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:40]


def _segment_index_path(index: int) -> Path:
    """Stable per-segment-index cache file (AIMixer ``seg_%04d`` convention).

    Unlike the content fingerprint, this path only depends on the segment's
    position on the timeline, so an unselected segment can be filled from disk
    across runs even after its prompt/materials change.
    """
    return _segment_cache_dir() / f"seg_{int(index):04d}.pt"


def _save_segment_index_cache(index: int, latent: dict) -> None:
    torch.save(_cpu_latent(latent), _segment_index_path(index))


def _load_segment_index_cache(index: int) -> dict | None:
    path = _segment_index_path(index)
    if not path.is_file():
        return None
    try:
        latent = torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:
        latent = torch.load(path, map_location="cpu")
    if not isinstance(latent, dict) or "samples" not in latent:
        return None
    return latent


# ---------------------------------------------------------------------------
# Fallback: scan content-fingerprint cache files for a segment's latent when
# no stable per-index file (seg_XXXX.pt) exists on disk.  This handles the
# migration case where a previous full run wrote only content-hash caches
# (old code, no double-write) but the user now runs selectively for the first
# time.  We lazily build a sidecar index so the scan happens at most once.
# ---------------------------------------------------------------------------
_segment_index_fallback_index: dict[int, str] | None = None


def _build_fallback_index() -> dict[int, str]:
    """Scan all *.pt files in the cache dir; read metadata to map seg_index→file."""
    cache_dir = _segment_cache_dir()
    result: dict[int, str] = {}
    for pt_file in sorted(cache_dir.glob("*.pt")):
        name = pt_file.name
        # Skip per-index files and non-cache files
        if name.startswith("seg_") or name.startswith("selectrun"):
            continue
        try:
            meta = torch.load(pt_file, map_location="cpu", weights_only=False)
        except Exception:
            continue
        if not isinstance(meta, dict) or "samples" not in meta:
            continue
        seg_idx = meta.get("segment_index")
        if seg_idx is not None:
            try:
                idx = int(seg_idx)
                if idx >= 0 and idx not in result:
                    result[idx] = str(pt_file)
            except (TypeError, ValueError):
                pass
    return result


def _get_fallback_index() -> dict[int, str]:
    global _segment_index_fallback_index
    if _segment_index_fallback_index is None:
        _segment_index_fallback_index = _build_fallback_index()
    return _segment_index_fallback_index


def _find_fallback_for_segment(index: int) -> str | None:
    """Return path to a content-hash file whose latent belongs to segment *index*."""
    idx = _get_fallback_index()
    return idx.get(int(index))


def _load_segment_from_fallback(
    index: int,
    segment_lengths: list[int] | None = None,
    target_spatial: tuple[int, int] | None = None,
) -> dict | None:
    """Load a segment latent from its content-hash cache file (fallback path).

    Two matching strategies (tried in order):
    1. ``segment_index`` metadata stamped into the latent by new code.
    2. Temporal latent frame count matching the expected segment length
       (for old cache files written before the double-write code existed).

    ``target_spatial`` (latent H, W) constrains shape matching to caches at the
    same resolution as the current run, preventing cross-resolution latents
    from crashing VAEDecode concatenation.

    Also writes the stable per-index file (seg_XXXX.pt) so subsequent runs
    find it directly without scanning again.
    """
    # Strategy 1: metadata-based lookup
    path_str = _find_fallback_for_segment(index)
    if path_str is not None:
        path = Path(path_str)
        if not path.is_file():
            global _segment_index_fallback_index
            _segment_index_fallback_index = None
            path_str = _find_fallback_for_segment(index)
        if path_str is not None:
            path = Path(path_str)
            latent = _try_load_latent(path)
            expected_frames = (
                int(segment_lengths[index])
                if segment_lengths is not None and index < len(segment_lengths)
                else None
            )
            if (latent is not None and _spatial_compatible(latent, target_spatial)
                    and _duration_compatible(latent, expected_frames)):
                _backfill_index_cache(index, latent, path.name)
                return latent

    # Strategy 2: shape-based matching for old cache files without segment_index.
    # segment_lengths is in VIDEO frames (5+17n, e.g. 124/107), while the cached
    # latent's temporal dim is H3-compressed (~27/8 ratio): 124 -> 37, 107 -> 32.
    if segment_lengths is not None:
        target_video_frames = int(segment_lengths[index])
        target_latent_frames = _video_length_to_latent_frames(target_video_frames)
        path_str = _find_by_shape(index, target_latent_frames, target_spatial)
        if path_str is not None:
            path = Path(path_str)
            latent = _try_load_latent(path)
            if latent is not None and _spatial_compatible(latent, target_spatial):
                _backfill_index_cache(index, latent, path.name)
                return latent

    return None


def _spatial_compatible(latent: dict, target_spatial: tuple[int, int] | None) -> bool:
    """True when *latent* matches the target resolution (or target is unknown)."""
    if target_spatial is None:
        return True
    actual = _latent_spatial_dims(latent)
    return actual == (int(target_spatial[0]), int(target_spatial[1]))


def _segment_has_usable_cache(
    index: int, cache_key: str, target_spatial: tuple[int, int] | None,
    expected_video_frames: int | None = None,
) -> bool:
    """Whether a resolution- and duration-compatible disk cache exists.

    Checks the two deterministic locations only (per-index + content hash).
    Shape-scan fallback is intentionally excluded here: the composition-time
    decision must be conservative, so a segment with no deterministic cache is
    re-sampled rather than filled with an approximate shape match.

    ``expected_video_frames`` guards against stale caches: after a timeline
    edit changes a segment's length, an old-duration latent must NOT fill the
    new slot — historically only the resolution was checked, so the merged
    output came out short and the final trim failed with a frame shortfall.
    """
    # Stable per-index file
    idx_path = _segment_index_path(index)
    if idx_path.is_file():
        latent = _try_load_latent(idx_path)
        if (latent is not None and _spatial_compatible(latent, target_spatial)
                and _duration_compatible(latent, expected_video_frames)):
            return True
    # Content-fingerprint file
    if cache_key:
        content_path = _cache_path(cache_key)
        if content_path.is_file():
            latent = _try_load_latent(content_path)
            if (latent is not None and _spatial_compatible(latent, target_spatial)
                    and _duration_compatible(latent, expected_video_frames)):
                return True
    return False


def _video_length_to_latent_frames(video_frames: int) -> int:
    """Convert H3 video-frame duration to latent temporal dimension.

    H3 uses a 5+17n frame grid; the VAE temporal compression gives roughly
    27 video frames per 8 latent frames. Empirically 107 -> 32, 124 -> 37.
    """
    n = int(video_frames)
    # Derive from the 5+17n lattice: n_steps = (n - 5) / 17, latent = n_steps + K.
    # Calibrated against observed caches: 107 (n=6) -> 32, 124 (n=7) -> 37.
    # The step delta is 5 latent frames per 17 video frames, base 2 at n=0.
    steps = round((n - 5) / 17.0)
    return int(steps * 5 + 2)


def _duration_compatible(latent: dict, expected_video_frames: int | None) -> bool:
    """True when a cached latent's decoded duration matches the current plan.

    The 5+17n lattice maps exactly to latent tokens via
    ``_video_length_to_latent_frames`` (T = 5*((n-5)/17) + 2 decodes back to
    n video frames under FRAME_PER_TOKEN=(1,4,4,4,4)), so a mismatch means the
    cache was written for a different segment length. Unknown expectations
    (legacy plans without segment_lengths) never reject.
    """
    if not expected_video_frames or int(expected_video_frames) <= 0:
        return True
    actual_tokens = _latent_temporal_frames(latent)
    if actual_tokens is None:
        return True
    return int(actual_tokens) == _video_length_to_latent_frames(int(expected_video_frames))


def _try_load_latent(path: Path) -> dict | None:
    try:
        latent = torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:
        latent = torch.load(path, map_location="cpu")
    if not isinstance(latent, dict) or "samples" not in latent:
        return None
    return latent


def _backfill_index_cache(index: int, latent: dict, source_name: str) -> None:
    try:
        _save_segment_index_cache(int(index), latent)
        print(
            f"[H3缓存回退] Segment {int(index) + 1}: 从内容哈希缓存 "
            f"{source_name} 补录按段号缓存 seg_{int(index):04d}.pt"
        )
    except Exception as error:
        print(f"[H3缓存回退] Segment {int(index) + 1}: 补录失败 {error}")


def _latent_temporal_frames(latent: dict) -> int | None:
    """Extract the temporal (frame) dimension from a cached latent."""
    samples = latent.get("samples")
    if samples is None:
        return None
    try:
        if hasattr(samples, "unbind"):
            streams = list(samples.unbind())
            if streams and hasattr(streams[0], "shape"):
                return int(streams[0].shape[2])  # (B, C, T, H, W)
        elif hasattr(samples, "shape") and samples.ndim >= 3:
            return int(samples.shape[2])
    except Exception:
        pass
    return None


# Shape key = (temporal_frames, latent_H, latent_W). Spatial dims are essential:
# a cache written at 768x1280 (latent 48x80) must never fill a 480x864 timeline
# (latent 30x54) or VAEDecode produces mismatched images that crash torch.cat.
_shape_cache: dict[tuple[int, int, int], list[str]] | None = None
_shape_assigned: set[str] = set()  # track files already assigned to a segment


def _latent_spatial_dims(latent: dict) -> tuple[int, int] | None:
    """Return (H, W) spatial dims of a cached latent's sample stream."""
    samples = latent.get("samples")
    if samples is None:
        return None
    try:
        streams = list(samples.unbind()) if hasattr(samples, "unbind") else [samples]
        s = streams[0].shape  # (B, C, T, H, W)
        if len(s) >= 2:
            return int(s[-2]), int(s[-1])
    except Exception:
        pass
    return None


def _build_shape_cache() -> dict[tuple[int, int, int], list[str]]:
    """Build a mapping from (temporal, H, W) → list of filepaths.

    Ordered oldest-first: a full run samples segments 1→N sequentially, so
    file write order mirrors timeline order. Assigning the oldest compatible
    file first keeps filled content closer to its original segment position.
    """
    global _shape_cache
    cache_dir = _segment_cache_dir()
    result: dict[tuple[int, int, int], list[str]] = {}
    for pt_file in sorted(cache_dir.glob("*.pt"), key=lambda p: p.stat().st_mtime):
        name = pt_file.name
        if name.startswith("seg_") or name.startswith("selectrun"):
            continue
        try:
            latent = torch.load(pt_file, map_location="cpu", weights_only=False)
        except Exception:
            continue
        if not isinstance(latent, dict) or "samples" not in latent:
            continue
        if "segment_index" in latent:
            continue  # new-style files already handled by metadata index
        frames = _latent_temporal_frames(latent)
        spatial = _latent_spatial_dims(latent)
        if frames is not None and spatial is not None:
            key = (int(frames), int(spatial[0]), int(spatial[1]))
            result.setdefault(key, []).append(str(pt_file))
    return result


def _find_by_shape(index: int, target_frames: int, target_spatial: tuple[int, int] | None = None) -> str | None:
    """Find an unassigned cache file matching temporal frames AND spatial dims.

    Assigns the file to this segment index so other segments with the same
    shape get a different file (when available). When *target_spatial* is given,
    only caches at the same resolution are eligible — a hard requirement to
    avoid VAEDecode size mismatches at concatenation time.
    """
    global _shape_cache, _shape_assigned
    if _shape_cache is None:
        _shape_cache = _build_shape_cache()
        _shape_assigned = set()
    if target_spatial is not None:
        key = (int(target_frames), int(target_spatial[0]), int(target_spatial[1]))
        candidates = _shape_cache.get(key, [])
    else:
        # Legacy path (no spatial constraint): aggregate all resolutions for
        # this temporal length. Used only when resolution is unknown.
        candidates = [
            path for (tf, _h, _w), paths in _shape_cache.items()
            if tf == int(target_frames) for path in paths
        ]
    # Prefer unassigned files; fall back to any match if all are taken
    for path in candidates:
        if path not in _shape_assigned:
            _shape_assigned.add(path)
            return path
    if candidates:
        return candidates[0]
    return None


def _reset_segment_cache_indexes() -> None:
    """Rebuild fallback scan state at the start of each sampling run.

    Without this, ``_shape_assigned`` accumulates across runs and files already
    handed out in an earlier run would never be reused. Also forces a fresh
    scan so newly written per-index caches are picked up immediately.
    """
    global _shape_cache, _shape_assigned, _segment_index_fallback_index
    _shape_cache = None
    _shape_assigned = set()
    _segment_index_fallback_index = None


class MiniMaxH3SegmentLatentCacheSave(io.ComfyNode):
    """Internal: persist one sampled segment latent for later selective runs.

    Writes two files: a content-fingerprint file (``cache_key``) for exact
    reuse when nothing changed, and a stable per-segment-index file
    (``segment_index``) that survives prompt/material edits so the AIMixer
    style「选择运行」can fill unselected segments from disk.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentLatentCacheSave",
            display_name="MiniMax H3 Cache Segment Latent (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Latent.Input("latent"),
                io.String.Input("cache_key", force_input=True),
                io.String.Input("segment_label", force_input=True),
                io.Int.Input("segment_index", default=0, min=0, max=4095, force_input=True),
            ],
            outputs=[io.Latent.Output(), io.String.Output(display_name="Cache Path")],
        )

    @classmethod
    def execute(cls, latent, cache_key, segment_label, segment_index=0):
        path = _cache_path(cache_key)
        # Stamp the segment index into the latent so the fallback scanner can
        # identify which timeline position this content-hash file belongs to.
        stamped = dict(latent)
        stamped["segment_index"] = int(segment_index)
        stamped_cpu = _cpu_latent(stamped)
        torch.save(stamped_cpu, path)
        # Stable per-index mirror for cross-run「选择运行」fill.
        _save_segment_index_cache(int(segment_index), stamped)
        return io.NodeOutput(latent, f"{segment_label}: saved {path.name}")


class MiniMaxH3SegmentLatentCacheLoad(io.ComfyNode):
    """Internal: restore a cached segment latent by content fingerprint.

    The content fingerprint depends on prompt, seed, model, etc., so this node
    is used when the exact same segment was previously sampled with identical
    inputs.  For cross-run「选择运行」fill (where prompts may have changed),
    use ``MiniMaxH3SegmentIndexCacheLoad`` instead.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentLatentCacheLoad",
            display_name="MiniMax H3 Load Cached Segment Latent (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.String.Input("cache_key", force_input=True),
                io.String.Input("segment_label", force_input=True),
                io.Latent.Input("previous_latent", optional=True),
            ],
            outputs=[io.Latent.Output(), io.String.Output(display_name="Cache Status")],
        )

    @classmethod
    def execute(cls, cache_key, segment_label, previous_latent=None):
        # previous_latent is a deliberate execution dependency: cached segments
        # must load only after the preceding selected segment has written its cache.
        del previous_latent
        path = _cache_path(cache_key)
        if not path.is_file():
            raise ValueError(
                f"选择运行：{segment_label} 没有可复用的缓存。请先单独运行该段（勾选它），"
                "或在素材规划台重新勾选该段参与本次运行。"
            )
        try:
            latent = torch.load(path, map_location="cpu", weights_only=False)
        except TypeError:
            latent = torch.load(path, map_location="cpu")
        if not isinstance(latent, dict) or "samples" not in latent:
            raise ValueError(f"选择运行：{segment_label} 的缓存内容无效：{path.name}")
        return io.NodeOutput(latent, f"{segment_label}: loaded {path.name}")


class MiniMaxH3SegmentIndexCacheLoad(io.ComfyNode):
    """Internal: restore an unselected segment's latent from its stable per-index cache.

    The file name depends only on the segment's timeline position (``seg_0000.pt``,
    ``seg_0001.pt``, …), so this works across runs even after the segment's prompt
    or reference materials have changed — matching AIMixer's「选择运行」semantics.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentIndexCacheLoad",
            display_name="MiniMax H3 Load Segment Index Cache (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Int.Input("segment_index", default=0, min=0, max=4095, force_input=True),
                io.String.Input("segment_label", force_input=True),
                io.String.Input("cache_key", default="", tooltip="Content fingerprint of this segment; deterministic across runs when prompt/seed/model are unchanged"),
                io.String.Input("segment_lengths_json", default="", tooltip="JSON array of video-frame segment lengths; used for temporal-dimension shape fallback"),
                io.Int.Input("target_width", default=0, min=0, max=8192, tooltip="Current run pixel width; caches at a different resolution are rejected"),
                io.Int.Input("target_height", default=0, min=0, max=8192, tooltip="Current run pixel height; caches at a different resolution are rejected"),
            ],
            outputs=[io.Latent.Output(), io.String.Output(display_name="Cache Status")],
        )

    @classmethod
    def execute(cls, segment_index, segment_label, cache_key="", segment_lengths_json="", target_width=0, target_height=0):
        # H3 VAE downsamples space by 16x. Target latent (H, W) derived from the
        # current run's pixel size; caches written at another resolution must be
        # rejected or VAEDecode emits mismatched images and torch.cat crashes.
        target_spatial = None
        if int(target_width) > 0 and int(target_height) > 0:
            target_spatial = (int(target_height) // 16, int(target_width) // 16)
        res_note = f"{int(target_width)}x{int(target_height)}" if target_spatial else "unknown"

        # Stale-cache guard: the current plan's video-frame length for this
        # segment. A cache written for a different duration (timeline edited
        # after the last run) must be rejected, or the merged output comes out
        # short and the final trim fails with a frame-count shortfall.
        seg_lengths = None
        if segment_lengths_json:
            try:
                seg_lengths = json.loads(segment_lengths_json)
            except Exception:
                pass
        expected_video_frames = (
            int(seg_lengths[int(segment_index)])
            if seg_lengths and int(segment_index) < len(seg_lengths)
            else None
        )

        # 1) Preferred: stable per-index cache (seg_XXXX.pt), resolution- and
        #    duration-checked.
        latent = _load_segment_index_cache(int(segment_index))
        if latent is not None and _spatial_compatible(latent, target_spatial):
            if _duration_compatible(latent, expected_video_frames):
                return io.NodeOutput(latent, f"{segment_label}: loaded from index cache")
            actual_tokens = _latent_temporal_frames(latent)
            print(
                f"[H3缓存跳过] Segment {int(segment_index)+1}: seg_{int(segment_index):04d}.pt "
                f"时长 {actual_tokens} 个 latent token，与当前计划的 "
                f"{expected_video_frames} 帧不符（时间线改过段长？），忽略。",
                flush=True,
            )
        if latent is not None and not _spatial_compatible(latent, target_spatial):
            actual = _latent_spatial_dims(latent)
            print(
                f"[H3缓存跳过] Segment {int(segment_index)+1}: seg_{int(segment_index):04d}.pt "
                f"分辨率 {actual} 与当前 {target_spatial} 不符，忽略。"
            )

        # 2) Reliable fallback: content-fingerprint cache. The filename is the
        #    deterministic sha256 of this segment's plan/prompt/seed/model, i.e.
        #    exactly the file a previous full run wrote for this same segment.
        if cache_key:
            content_path = _cache_path(cache_key)
            if content_path.is_file():
                latent = _try_load_latent(content_path)
                if (latent is not None and _spatial_compatible(latent, target_spatial)
                        and _duration_compatible(latent, expected_video_frames)):
                    _backfill_index_cache(int(segment_index), latent, content_path.name)
                    return io.NodeOutput(
                        latent,
                        f"{segment_label}: loaded from content-hash cache {content_path.name} (per-index file auto-created)",
                    )

        # 3) Last resort: scan content caches by stamped metadata or by latent
        #    temporal-dimension matching (converted from video-frame segment length),
        #    restricted to the current resolution.
        latent = _load_segment_from_fallback(int(segment_index), seg_lengths, target_spatial)
        if latent is not None:
            return io.NodeOutput(
                latent,
                f"{segment_label}: loaded from scanned content cache (per-index file auto-created)",
            )
        duration_note = (
            f"（磁盘上的旧缓存时长与当前计划的 {expected_video_frames} 帧不符，已拒绝。）"
            if expected_video_frames else ""
        )
        raise ValueError(
            f"选择运行：{segment_label} 在当前分辨率 {res_note} 下没有可用缓存。{duration_note}"
            "磁盘上的缓存可能是其它分辨率（改分辨率后旧缓存会失效）。"
            "请先以当前分辨率完整运行全部段一次（或单独勾选该段），使缓存按当前分辨率落盘，"
            "之后未勾选段即可从磁盘填充。"
        )


class MiniMaxH3SegmentAudioFill(io.ComfyNode):
    """Internal: generate a duration-matched silent audio for an unselected segment.

    Audio for a cached segment is carried by the latent itself; after
    VAEDecodeAudio it may not match the segment's exact frame length on the
    timeline.  This node produces a precise silent waveform so the audio
    concat chain stays frame-aligned.  When the plan has locked / muted audio,
    the caller bypasses this node in favour of the master replacement.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentAudioFill",
            display_name="MiniMax H3 Segment Audio Fill (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Int.Input("output_frames", default=5, min=1, force_input=True),
            ],
            outputs=[io.Audio.Output(display_name="Fill Audio")],
        )

    @classmethod
    def execute(cls, output_frames):
        frame_count = int(output_frames)
        if frame_count < 1:
            raise ValueError("Audio fill requires at least one frame")
        sample_rate = 44100
        sample_count = max(1, round((frame_count / H3_FPS) * sample_rate))
        return io.NodeOutput({
            "waveform": torch.zeros((1, 1, sample_count), dtype=torch.float32),
            "sample_rate": sample_rate,
        })


class MiniMaxH3SegmentAudioRestore(io.ComfyNode):
    """Decode a segment's real audio from its (possibly cached) AV latent and
    frame-align it to the picture.

    This is the graph-based counterpart of AIMixer's
    ``audio_export._merge_generated_segment_audios``: every piece is resampled to
    one common rate, stereo-aligned, and padded/trimmed to the exact picture
    frame count before concatenation.  Two bugs came from skipping that step:

      * unselected (cache-filled) segments were filled with silence, so the
        audio of previously rendered segments vanished after a selective run;
      * raw decoded sample counts were concatenated as-is, so per-segment
        rounding drift accumulated and long videos fell out of A/V sync.

    The audio track travels inside the cached AV latent, so cached segments can
    restore their real audio. Silence is only a fallback when the latent truly
    carries no audio stream.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentAudioRestore",
            display_name="MiniMax H3 Segment Audio Restore (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Latent.Input("samples", optional=True),
                io.Vae.Input("audio_vae", optional=True),
                io.Int.Input("trim_frames", default=0, min=0, max=3592,
                             tooltip="Overlap frames removed from this segment's picture head; the audio head is trimmed by the same amount"),
                io.Int.Input("output_frames", default=5, min=1, force_input=True,
                             tooltip="Frames this segment contributes to the final picture after the overlap head trim"),
                io.Int.Input("target_sample_rate", default=44100, min=8000, max=192000),
            ],
            outputs=[io.Audio.Output(display_name="Frame-Aligned Audio")],
        )

    @classmethod
    def execute(cls, samples=None, audio_vae=None, trim_frames=0,
                output_frames=5, target_sample_rate=44100):
        sr = int(target_sample_rate) or 44100
        trim_frames = max(0, int(trim_frames))
        out_frames = max(1, int(output_frames))

        wave = None
        src_sr = sr
        latent_samples = samples.get("samples") if isinstance(samples, dict) else None
        if audio_vae is not None and getattr(latent_samples, "is_nested", False):
            try:
                decoded = vae_decode_audio(audio_vae, samples)
                candidate = decoded.get("waveform") if isinstance(decoded, dict) else None
                if isinstance(candidate, torch.Tensor) and candidate.numel() > 0:
                    wave = candidate
                    src_sr = int(decoded.get("sample_rate") or sr)
            except Exception as exc:
                print(f"[H3音频恢复] AV latent 解码音轨失败，回退静音: {exc}")
                wave = None

        # Normalize channel count to stereo, like AIMixer's _align_audio_channels.
        if wave is not None:
            if wave.ndim == 2:
                wave = wave.unsqueeze(0)
            if wave.shape[1] == 1:
                wave = wave.repeat(1, 2, 1)
            elif wave.shape[1] > 2:
                wave = wave[:, :2, :]
        else:
            wave = torch.zeros((1, 2, 1), dtype=torch.float32)

        # A single sample rate for the whole concat chain, otherwise later
        # pieces play at the wrong pitch / length when AudioConcat resamples.
        if src_sr != sr:
            try:
                wave = comfy.audio.resample(wave, src_sr, sr)
            except Exception as exc:
                print(f"[H3音频恢复] 重采样 {src_sr}->{sr} 失败: {exc}")

        # Same ownership as the picture: drop this segment's overlap head, then
        # pad/trim to exactly the frames it contributes to the final timeline.
        if trim_frames > 0:
            cut = round((trim_frames / H3_FPS) * sr)
            if cut > 0 and wave.shape[-1] > cut:
                wave = wave[..., cut:]
        target_samples = max(1, round((out_frames / H3_FPS) * sr))
        current = wave.shape[-1]
        if current > target_samples:
            wave = wave[..., :target_samples]
        elif current < target_samples:
            pad = torch.zeros(
                (wave.shape[0], wave.shape[1], target_samples - current),
                dtype=wave.dtype, device=wave.device,
            )
            wave = torch.cat((wave, pad), dim=-1)
        return io.NodeOutput({"waveform": wave.contiguous(), "sample_rate": sr})


class MiniMaxH3SegmentVRAMCleanup(io.ComfyNode):
    """Internal: free VRAM/RAM at a segment boundary, passing its inputs through.

    ``any_input`` is a wildcard execution dependency so ComfyUI runs this node
    exactly between two segments; ``latent`` is passed through unchanged so the
    next segment's continuation still receives its anchor latent. Works in
    off/light/full modes via env H3_SEGMENT_CLEANUP (see ``_segment_cleanup``).
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentVRAMCleanup",
            display_name="MiniMax H3 Segment VRAM Cleanup (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.AnyType.Input("any_input", optional=True),
                io.Latent.Input("latent", optional=True),
                io.String.Input("segment_label", default="", force_input=True),
                io.Combo.Input(
                    "mode", options=["auto", "off", "light", "full"], default="auto",
                    tooltip="auto follows H3_SEGMENT_CLEANUP env; off/light/full override it here.",
                ),
            ],
            outputs=[
                io.Latent.Output(),
                io.String.Output(display_name="Cleanup Report"),
                io.AnyType.Output(display_name="Passthrough"),
            ],
        )

    @classmethod
    def execute(cls, any_input=None, latent=None, segment_label="", mode="auto"):
        report = _segment_cleanup(segment_label, mode)
        return io.NodeOutput(latent, report, any_input)


class MiniMaxH3SegmentProgress(io.ComfyNode):
    """Internal: log + broadcast the current generation segment, pass latent through.

    AIMixer reports segment progress from its Python loop via
    ``report_director_progress()``.  This plug-in expands a finite plan into a
    static acyclic graph (``enable_expand``), so sampling happens later when
    ComfyUI executes the expanded nodes — not while the plan is built.  To get
    the same live feedback we splice this pass-through node into each segment's
    execution chain: when ComfyUI reaches it, the segment is about to be
    sampled (or filled from cache), so we print a console log and push a
    WebSocket event that lights up the matching ``GEN N`` badge on the timeline.
    """

    _PHASE_LABELS = {
        "sample": "重新采样",
        "cache": "缓存填充",
        "finish": "完成",
    }

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentProgress",
            display_name="MiniMax H3 Segment Progress (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Latent.Input("latent", optional=True),
                io.AnyType.Input("any_input", optional=True),
                io.Int.Input("segment", default=1, min=0, max=4095, force_input=True),
                io.Int.Input("segment_total", default=1, min=0, max=4095, force_input=True),
                io.String.Input("phase", default="sample", force_input=True),
                io.String.Input("segment_label", default="", force_input=True),
                io.String.Input("engine", default="", force_input=True,
                                tooltip="Internal: engine in use (tela/comfyui) for the director indicator light."),
            ],
            outputs=[io.Latent.Output()],
        )

    @classmethod
    def execute(
        cls, latent=None, any_input=None, segment=1, segment_total=1,
        phase="sample", segment_label="", engine="",
    ):
        del any_input  # execution-order dependency only
        seg = int(segment)
        total = max(1, int(segment_total))
        phase_label = cls._PHASE_LABELS.get(phase, phase)
        if phase == "finish":
            print(f"[H3生成进度] 全部 {total} 段生成完成。", flush=True)
        else:
            print(
                f"[H3生成进度] 正在生成第 {seg}/{total} 段 · {phase_label}"
                f"{' · ' + segment_label if segment_label else ''}",
                flush=True,
            )
        payload = {
            "segment": seg,
            "segment_total": total,
            "phase": phase,
            "phase_label": phase_label,
            "segment_label": str(segment_label),
        }
        # 引擎指示灯：段进度事件普遍带 engine，任何采样路径都能点亮正确的灯。
        if engine:
            payload["engine"] = str(engine)
        # finish 时附带 stage=done，让前端的「生成阶段进度」面板标记全部完成。
        if phase == "finish":
            try:
                from . import live_preview as _lp
                payload["stage"] = _lp.STAGE_DONE
                payload["stage_label"] = _lp._STAGE_LABELS[_lp.STAGE_DONE]
                payload["step"] = 0
                payload["step_total"] = 0
            except Exception:
                pass
        # 2026-12-29：段进度也入事件环——此前只走 WS，嵌入代理环境里 WS 丢事件
        # 时「第 N/M 段」进度在两个界面上都静止；入环后补漏轮询可还原。
        # 放在 finish 字段补齐之后，保证 done 事件带完整 stage 信息。
        try:
            from . import stage_state as _ss
            _ss.push_event(payload)
        except Exception:
            pass
        try:
            from server import PromptServer
            srv = PromptServer.instance
            if srv is not None:
                srv.send_sync(
                    "minimax_h3_timeline_progress",
                    payload,
                    getattr(srv, "client_id", None),
                )
        except Exception as exc:  # progress broadcasting must never fail the run
            print(f"[H3生成进度] WebSocket 广播跳过: {exc}", flush=True)
        return io.NodeOutput(latent)


class MiniMaxH3SegmentPreviewPush(io.ComfyNode):
    """Internal: push a low-resolution preview of a just-generated segment.

    AIMixer feeds samples back to its live-sample preview panel via
    ``report_director_segment_preview()`` → ``send_sync("minimax_director_preview")``.
    This plug-in expands a finite plan into a static graph; sampling happens when
    ComfyUI executes the expanded nodes.  This pass-through node is spliced right
    after each segment's ``VAEDecode``: when it executes, that segment's frames
    are ready, so we sample a handful of them, shrink to a low-resolution animated
    WebP, and push a WebSocket event that the xiaoneng_director reuses in its
    existing low-resolution monitor panel.  Pure passthrough — never alters the
    image chain, and preview failures never fail the run.
    """

    _MAX_FRAMES = 16
    _MAX_SIDE = 480
    _FPS = 12

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SegmentPreviewPush",
            display_name="MiniMax H3 Segment Preview Push (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Image.Input("images", optional=True),
                io.AnyType.Input("any_input", optional=True),
                io.Int.Input("segment", default=1, min=0, max=4095, force_input=True),
                io.Int.Input("segment_total", default=1, min=0, max=4095, force_input=True),
            ],
            outputs=[io.Image.Output()],
        )

    @classmethod
    def execute(cls, images=None, any_input=None, segment=1, segment_total=1):
        del any_input  # execution-order dependency only
        seg = int(segment)
        total = max(1, int(segment_total))
        # 本节点紧跟 VAEDecode 执行：到此即代表本段已完成 VAE 解码。
        # 广播阶段文字进度（best-effort，失败绝不影响成片）。
        try:
            from . import live_preview as _lp
            _lp.push_stage(segment=seg, segment_total=total, stage=_lp.STAGE_VAE_DECODE)
        except Exception:
            pass
        if images is None or getattr(images, "shape", None) is None:
            return io.NodeOutput(images)
        try:
            import base64
            import io as _io
            import numpy as np
            from PIL import Image, ImageOps

            # ComfyUI IMAGE: [B, H, W, C] float in 0..1 on CPU.
            count = int(images.shape[0])
            if count < 1:
                return io.NodeOutput(images)
            cap = min(cls._MAX_FRAMES, count)
            if cap >= count:
                indices = list(range(count))
            else:
                indices = np.linspace(0, count - 1, cap).round().astype(int).tolist()
            pil_frames: list = []
            for idx in indices:
                arr = images[idx].detach().float().clamp(0, 1).cpu().numpy()
                arr = (arr * 255.0).clip(0, 255).astype(np.uint8)
                pil = Image.fromarray(arr, mode="RGB")
                pil = ImageOps.contain(pil, (cls._MAX_SIDE, cls._MAX_SIDE), Image.LANCZOS)
                if pil.mode != "RGB":
                    pil = pil.convert("RGB")
                pil_frames.append(pil)
            if not pil_frames:
                return io.NodeOutput(images)

            mime = "image/jpeg"
            width, height = pil_frames[0].size
            buf = _io.BytesIO()
            if len(pil_frames) == 1:
                pil_frames[0].save(buf, format="JPEG", quality=80)
                image_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            else:
                duration = max(1, int(round(1000.0 / cls._FPS)))
                pil_frames[0].save(
                    buf, format="WEBP", save_all=True,
                    append_images=pil_frames[1:], duration=duration,
                    loop=0, quality=76, method=4,
                )
                image_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                mime = "image/webp"
            payload = {
                "segment": seg,
                "segment_total": total,
                "image_b64": image_b64,
                "mime": mime,
                "width": int(width),
                "height": int(height),
                "fps": cls._FPS,
                "live": False,
            }
            try:
                from server import PromptServer

                srv = PromptServer.instance
                if srv is not None:
                    srv.send_sync(
                        "minimax_h3_timeline_preview",
                        payload,
                        getattr(srv, "client_id", None),
                    )
            except Exception as exc:
                print(f"[H3生成预览] WebSocket 广播跳过: {exc}", flush=True)
            print(
                f"[H3生成预览] 第 {seg}/{total} 段画面已推送 ({width}x{height}, {len(pil_frames)} 帧)",
                flush=True,
            )
        except Exception as exc:  # preview must never fail the run
            print(f"[H3生成预览] 生成预览跳过: {exc}", flush=True)
        return io.NodeOutput(images)


def _selflift_settings(
    step_count: int, requested_model: str = "", requested_high_steps=None,
) -> dict:
    if step_count < 2:
        raise ValueError("Two-stage sampling requires at least two sampling steps")
    if requested_high_steps is None:
        # Old saved workflows did not contain this field. Keep them usable while
        # making four full-resolution steps the default for the common 8-step run.
        high_steps = min(4, step_count - 1)
    else:
        try:
            high_steps = int(requested_high_steps)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"High-resolution sampling steps must be an integer; got {requested_high_steps!r}"
            ) from error
        if high_steps < 1 or high_steps >= step_count:
            raise ValueError(
                "High-resolution sampling steps must be at least 1 and lower than "
                f"the Basic Scheduler step count ({step_count}); got {high_steps}"
            )
    transition = step_count - high_steps
    models = list(folder_paths.get_filename_list("latent_upscale_models"))
    if not models:
        raise ValueError(
            "Two-stage sampling requires a latent upscaler under "
            "ComfyUI/models/latent_upscale_models"
        )
    compatible_models = [name for name in models if checkpoint_is_h3_compatible(name)]
    if not compatible_models:
        raise ValueError(
            "Two-stage MiniMax H3 sampling found no compatible H3 latent upscaler under "
            "ComfyUI/models/latent_upscale_models. LTX upscalers are not compatible."
        )
    selected = str(requested_model or "").strip() or compatible_models[0]
    if selected not in models:
        raise ValueError(
            f"The selected two-stage latent upscaler is unavailable: {selected}"
        )
    if not checkpoint_is_h3_compatible(selected):
        raise ValueError(
            f"The selected latent upscaler is not compatible with MiniMax H3: {selected}. "
            f"Select {compatible_models[0]}; LTX upscalers use a different architecture."
        )
    return {
        "transition_step": transition, "lowres_scale": 0.5,
        "rho": 0.0, "w_min": 0.5, "w_max": 1.0,
        "upscaler_model": selected,
    }


def _engine_force_settings(finite: dict) -> dict:
    """Pass the director's engine choice into the expanded SelfLift sampler."""
    return {"engine_force": resolve_engine_force(finite)}


def _tela_accel_settings(finite: dict) -> dict:
    """Pass Tela's native-acceleration switches into the expanded sampler.

    The director UI stores them in ``timeline.telaAccel``; this maps them onto
    the sampler node's ``tela_*`` inputs. A missing block yields the defaults
    (acceleration on), which is what the user explicitly asked for.
    """
    try:
        from .tela_handoff import accel_config_from_plan

        cfg = accel_config_from_plan(finite)
    except Exception:
        cfg = None
    if cfg is None:
        return {}
    return {
        "tela_accel_enabled": bool(cfg.enabled),
        "tela_spark": bool(cfg.spark),
        "tela_spark_topk": float(cfg.spark_topk),
        "tela_step_cache": str(cfg.step_cache),
        "tela_step_cache_thresh": float(cfg.step_cache_thresh),
        "tela_reuse": bool(cfg.reuse),
        "tela_ref_cache": str(cfg.ref_cache),
        "tela_cuda_graph": bool(cfg.cuda_graph),
    }


@lru_cache(maxsize=8)
def _decode_locked_audio_file(
    path_text: str, modified_ns: int, file_size: int,
) -> dict | None:
    """Decode a locked soundtrack once and reuse its PCM for every segment.

    ``modified_ns`` and ``file_size`` deliberately participate in the cache key,
    so replacing an upload at the same path cannot reuse stale audio.  Decoding
    from the beginning avoids compressed-audio seek/priming errors (notably the
    repeatable 1105-sample short read produced by some MP3 files).
    """

    del modified_ns, file_size
    return _decode_audio(Path(path_text), 0.0, None)


def _locked_audio_pcm(asset: dict) -> dict:
    path = _safe_input_path(str(asset["file"]))
    stat = path.stat()
    audio = _decode_locked_audio_file(
        str(path.resolve()), int(stat.st_mtime_ns), int(stat.st_size),
    )
    if audio is None:
        raise ValueError("The locked original-audio asset could not be decoded")
    return audio


def _video_soundtrack_lock_for_plan(plan) -> dict | None:
    """Expose an enabled reference-video soundtrack as one timeline master.

    Reference-video generation must preserve the uploaded video's edited
    soundtrack in both one-stage and two-stage sampling, rather than merely
    offering it to H3 as a paired audio reference.  The synthetic asset keeps
    the existing locked-audio graph
    usable while ``_locked_audio_interval`` sources samples from the edited
    video timeline (including source trims, clip offsets, gaps, and mixes).
    """

    source = _require_timeline_plan(plan)
    timeline = source["timeline"]
    if timeline.get("videoAudioEnabled", True) is False:
        return None
    clips = [
        clip for clip in timeline.get("videoClips", [])
        if isinstance(clip, dict) and clip.get("file")
        and clip.get("hasAudio", True) is not False
        and float(clip.get("duration") or 0.0) > 0.0
    ]
    if not clips:
        return None
    identity = [
        {
            "file": str(clip["file"]),
            "start": round(float(clip.get("start") or 0.0), 6),
            "trimStart": round(float(clip.get("trimStart") or 0.0), 6),
            "duration": round(float(clip.get("duration") or 0.0), 6),
        }
        for clip in sorted(clips, key=lambda item: float(item.get("start") or 0.0))
    ]
    return {
        "lockKind": "timeline_video_audio",
        "name": "Reference video original soundtrack",
        "identity": identity,
    }


def _locked_audio_for_plan(plan, *, include_video_soundtrack: bool = True) -> dict | None:
    source = _require_timeline_plan(plan)
    assets = [
        asset for asset in source["timeline"].get("audios", [])
        if isinstance(asset, dict) and asset.get("file") and _audio_mode(asset) == "locked"
    ]
    if len(assets) > 1:
        raise ValueError("Each segment can contain at most one locked original-audio asset")
    if assets:
        # An explicitly uploaded locked soundtrack always has priority over a
        # reference video's embedded audio.
        return assets[0]
    if include_video_soundtrack:
        return _video_soundtrack_lock_for_plan(source)
    return None


def _finite_locked_audio_asset(finite: dict) -> dict | None:
    """Require one continuous locked soundtrack across a finite render."""

    plans = [
        _finite_plan_for_segment(finite, number)
        for number in range(1, int(finite["segment_count"]) + 1)
    ]
    assets = [
        _locked_audio_for_plan(plan, include_video_soundtrack=True)
        for plan in plans
    ]
    if not any(assets):
        return None
    if not all(assets):
        raise ValueError(
            "Locked original audio is enabled in only some segments; assign the same locked audio to every segment"
        )
    identity = {
        json.dumps(asset.get("identity"), sort_keys=True, ensure_ascii=False)
        if asset.get("lockKind") == "timeline_video_audio"
        else json.dumps(
            [str(asset.get("file")), round(float(asset.get("trimStart") or 0.0), 6)],
            ensure_ascii=False,
        )
        for asset in assets if asset is not None
    }
    if len(identity) != 1:
        raise ValueError(
            "A continuous locked soundtrack must use the same audio file and source-in point in every segment"
        )
    return copy.deepcopy(assets[0])


def _finite_video_audio_muted(finite: dict) -> bool:
    """Return true when a reference-video workflow explicitly disables audio.

    The video-audio switch is an output policy, not a request for H3 to invent
    a replacement soundtrack.  Explicitly uploaded locked audio still wins.
    """

    plans = [
        _finite_plan_for_segment(finite, number)
        for number in range(1, int(finite["segment_count"]) + 1)
    ]
    if any(
        _locked_audio_for_plan(plan, include_video_soundtrack=False) is not None
        for plan in plans
    ):
        return False
    has_reference_video = any(
        any(
            isinstance(clip, dict) and clip.get("file")
            for clip in _require_timeline_plan(plan)["timeline"].get("videoClips", [])
        )
        for plan in plans
    )
    if not has_reference_video:
        return False
    return all(
        _require_timeline_plan(plan)["timeline"].get("videoAudioEnabled", True) is False
        for plan in plans
    )


def _locked_audio_interval(plan, *, output_frames: int | None = None) -> dict:
    source = _require_timeline_plan(plan)
    asset = _locked_audio_for_plan(source)
    if asset is None:
        raise ValueError("This material plan has no locked original-audio asset")
    selection = source["timeline"].get("selection") or {}
    timeline_start = max(0.0, float(selection.get("start") or 0.0))
    frame_count = int(output_frames or source.get("length") or 0)
    if frame_count < 1:
        raise ValueError("The locked-audio interval has no target frames")
    duration = frame_count / H3_FPS
    if asset.get("lockKind") == "timeline_video_audio":
        # The mixed waveform is already laid out in timeline coordinates.
        source_start = timeline_start
        audio = _timeline_video_audio(source["timeline"])
    else:
        source_start = max(0.0, float(asset.get("trimStart") or 0.0)) + timeline_start
        audio = _locked_audio_pcm(asset)
    expected = round(duration * int(audio["sample_rate"]))
    source_sample = round(source_start * int(audio["sample_rate"]))
    waveform = audio["waveform"]
    source_sample = min(max(0, source_sample), int(waveform.shape[-1]))
    waveform = waveform[..., source_sample:source_sample + expected]
    if waveform.shape[-1] < expected:
        # H3 needs a legal AV latent duration even when the soundtrack ends in
        # the middle of a segment.  Silence is internal padding only: existing
        # source samples remain bit-for-bit unchanged, while the final output
        # follows the user's timeline duration without requiring frame-perfect
        # audio metadata.
        waveform = torch.nn.functional.pad(
            waveform, (0, expected - int(waveform.shape[-1])),
        )
    result = dict(audio)
    result["waveform"] = waveform[..., :expected].clone()
    return result


def _silent_audio_interval(plan, *, output_frames: int | None = None) -> dict:
    source = _require_timeline_plan(plan)
    frame_count = int(output_frames or source.get("length") or 0)
    if frame_count < 1:
        raise ValueError("The silent-audio interval has no target frames")
    sample_rate = 44100
    sample_count = max(1, round((frame_count / H3_FPS) * sample_rate))
    return {
        "waveform": torch.zeros((1, 1, sample_count), dtype=torch.float32),
        "sample_rate": sample_rate,
    }


def _parse_segment_prompts(value: str) -> list[str]:
    text = (value or "").strip()
    if not text:
        raise ValueError("Segment prompts cannot be empty")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        parsed = parsed.get("segments")
    if isinstance(parsed, list):
        prompts = [str(item).strip() for item in parsed if str(item).strip()]
    else:
        prompts = [
            part.strip()
            for part in re.split(r"(?m)^\s*---\s*SEGMENT\s*---\s*$", text)
            if part.strip()
        ]
    if not prompts:
        raise ValueError("No segment prompts were parsed; use a JSON array or --- SEGMENT --- separators")
    return prompts


def _inject_continuity_instruction(prompt: str, overlap_frames: int) -> tuple[str, bool]:
    duration = overlap_frames / H3_FPS
    body = re.sub(r"<d>.*?</d>", "", prompt or "", flags=re.S)
    # 中文投喂稿注入中文段缝指令，避免中英混排导致 H3 词根冲突
    if len(re.findall(r"[\u4e00-\u9fff]", body)) > 20:
        instruction = (
            f" 开头 00:00.000-00:{duration:06.3f} 承接前一段最后一镜的潜在画面，"
            "延续人物站位、环境、运动、机位轨迹、光线、色调与声音，再引入新动作。"
        )
    else:
        instruction = (
            f" The opening 00:00.000-00:{duration:06.3f} is a carried latent continuation "
            "from the preceding segment. Describe this opening as the preceding segment's "
            "final shot, preserving character positions, environment, motion, camera path, "
            "lighting, color, and sound before introducing new action."
        )
    for field in ("integrated_multimodal_description:", "detailed_description:"):
        field_index = prompt.find(field)
        if field_index < 0:
            continue
        shot_index = prompt.find("[Shot 1]", field_index + len(field))
        if shot_index >= 0:
            insert_at = shot_index + len("[Shot 1]")
            return prompt[:insert_at] + instruction + prompt[insert_at:], True
    return prompt, False


def _plan_for_segment(plan, segment_number: int):
    source = _require_timeline_plan(plan)
    if source.get("prompt_index") is not None:
        raise ValueError("Finite segments require the complete material plan; leave Prompt Index disconnected")
    timeline, selected, configured_count = _timeline_for_prompt_index(
        source["timeline"], segment_number
    )
    _omit_silent_segment_ref_audio(timeline, segment_number)
    result = copy.deepcopy(source)
    result["timeline"] = timeline
    result["prompt_index"] = selected
    result["segment_count"] = configured_count
    return result


def _finite_plan_for_segment(finite: dict, segment_number: int):
    segment_plans = finite.get("segment_plans")
    if isinstance(segment_plans, list):
        index = int(segment_number) - 1
        if index < 0 or index >= len(segment_plans):
            raise ValueError(f"Segment {segment_number} has no material plan")
        return copy.deepcopy(_require_timeline_plan(segment_plans[index]))
    return _plan_for_segment(finite["source_plan"], segment_number)


def _prepare_finite_plan(
    plan,
    segment_prompts: str,
    segment_count: int,
    overlap_frames: int,
    inject_continuity: bool,
):
    source = _require_timeline_plan(plan)
    count = int(segment_count)
    configured_count = int(source.get("segment_count") or 0)
    if configured_count > 0 and configured_count != count:
        raise ValueError(
            f"The material planner has {configured_count} segments but finite expansion requests {count}; keep them identical"
        )
    prompts = _parse_segment_prompts(segment_prompts)
    if len(prompts) != count:
        raise ValueError(
            f"Finite expansion requests {count} segments but parsed {len(prompts)} prompts; keep them identical"
        )
    actual_overlap = _valid_guide_frames(int(overlap_frames))
    prepared = []
    for index, prompt in enumerate(prompts):
        if index > 0 and inject_continuity:
            prompt, injected = _inject_continuity_instruction(prompt, actual_overlap)
            if not injected:
                raise ValueError(
                    f"Segment {index + 1} has no [Shot 1] in the standard H3 fields; continuity instructions cannot be injected"
                )
        prepared.append(prompt)
    return {
        "type": "minimax_h3_finite_segment_plan",
        "version": 1,
        "source_plan": copy.deepcopy(source),
        "prompts": prepared,
        "segment_count": count,
        "requested_overlap_frames": int(overlap_frames),
        "overlap_frames": actual_overlap,
        "run_flags": [True] * count,
    }


def _resolve_export_mode(timeline: dict) -> str:
    """Read exportMode from timeline JSON; normalize to 'all' or 'segments'."""
    mode = str(timeline.get("exportMode") or "").lower()
    if mode in ("segments", "segment", "per_segment", "by_segment"):
        return "segments"
    return "all"


def _prepare_timeline_segments(source):
    """Compile the planner's frame windows without changing their visible geometry."""
    source = _require_timeline_plan(source)
    if source.get("prompt_index") is not None:
        raise ValueError("Disconnect Prompt Index when generating all timeline segments")
    config = source["timeline"].get("segmentConfig", {})
    segments = config.get("segments", [])
    count = int(config.get("count", 0))
    global_prompt = str(source["timeline"].get("globalPrompt") or "").strip()
    export_mode = _resolve_export_mode(source["timeline"])

    # The Material Planner is also the single-segment text-to-video planner.
    # With no windows, its current GEN selection becomes one finite segment;
    # the encoder created inside Finite Segment Sampling already knows how to
    # create an empty H3 AV latent when the plan contains no reference media.
    if count == 0:
        if not global_prompt:
            raise ValueError("Enter a Global Prompt in the Material Planner")
        length = int(source.get("length") or 0)
        if length < 5 or (length - 5) % 17 or length > 3592:
            raise ValueError("The Material Planner generation duration must resolve to 5 + 17*n frames")
        plan = copy.deepcopy(source)
        plan["timeline"]["segmentConfig"] = {"count": 0, "segments": []}
        return {
            "type": "minimax_h3_finite_segment_plan", "version": 4,
            "mode": "single_segment", "source_plan": source,
            "segment_count": 1, "segment_plans": [plan],
            "prompts": [global_prompt], "overlap_frames": 0,
            "segment_overlaps": [0], "segment_lengths": [length],
            "run_flags": [True], "target_output_frames": length,
            "export_mode": export_mode,
            "second_pass": bool(source["timeline"].get("secondPass")),
            "second_pass_model": str(source["timeline"].get("secondPassModel") or ""),
            "second_pass_high_steps": source["timeline"].get("secondPassHighSteps"),
        }

    if config.get("mode") != "timeline" or not 1 <= count <= 64:
        raise ValueError("Click Update segments in the Material Planner before generating")
    if len(segments) != count:
        raise ValueError("The segment count does not match the timeline windows")
    local_prompts = [str(segment.get("prompt") or "").strip() for segment in segments]
    run_flags = [_as_segment_run_flag(segment.get("run")) for segment in segments]
    if any(local_prompts):
        if not all(local_prompts):
            missing = ", ".join(str(index + 1) for index, prompt in enumerate(local_prompts) if not prompt)
            raise ValueError(
                "Segment prompt mode is active because at least one segment has a prompt; "
                f"enter prompts for every segment (missing: {missing})"
            )
        resolved_prompts = local_prompts
    else:
        if not global_prompt:
            raise ValueError("Enter a Global Prompt in the Material Planner, or enter a prompt for every segment")
        resolved_prompts = [global_prompt] * len(segments)

    plans, prompts, overlaps, lengths = [], [], [], []
    previous_start = previous_end = 0
    for index, segment in enumerate(segments):
        start, end = segment.get("startFrame"), segment.get("endFrame")
        if type(start) is not int or type(end) is not int:
            raise ValueError(f"Segment {index + 1} requires integer frame boundaries")
        length = end - start
        if start < 0 or length < 5 or (length - 5) % 17 or length > 3592:
            raise ValueError(f"Segment {index + 1} length must be 5 + 17*n frames (up to 150 seconds)")
        overlap = previous_end - start if index else 0
        # The 引用上段 switch is authoritative: off means no guidance, so the
        # overlap is dropped and the window starts where the previous one ended.
        # Geometry from the editor already matches; this also normalises plans
        # whose windows were edited by hand.
        if index and not _as_segment_continuity_flag(segment, index) and overlap:
            start = previous_end
            end = start + length
            overlap = 0
        if (not index and start != 0) or (index and (
            start <= previous_start or end <= previous_end or overlap < 0
            or overlap >= min(length, lengths[-1])
            or (overlap and _valid_guide_frames(overlap) != overlap)
        )):
            raise ValueError(f"Segment {index + 1} must advance in time without gaps and use an H3-aligned overlap")
        plan = _plan_for_segment(source, index + 1)
        plan["timeline"]["selection"] = {"start": start / H3_FPS, "duration": length / H3_FPS}
        plan["generation_seconds"], plan["length"] = length / H3_FPS, length
        plan["timeline"]["segmentConfig"] = {"count": 0, "segments": []}
        # Selected audio is local to this segment (short timbre references remain reusable).
        plans.append(plan)
        prompts.append(resolved_prompts[index])
        overlaps.append(overlap)
        lengths.append(length)
        previous_start, previous_end = start, end
    return {
        "type": "minimax_h3_finite_segment_plan", "version": 3,
        "mode": "timeline_segments", "source_plan": source,
        "segment_count": len(plans), "segment_plans": plans, "prompts": prompts,
        "overlap_frames": 0, "segment_overlaps": overlaps,
        "segment_lengths": lengths, "run_flags": run_flags,
        "target_output_frames": previous_end,
        "export_mode": export_mode,
        "second_pass": bool(source["timeline"].get("secondPass")),
        "second_pass_model": str(source["timeline"].get("secondPassModel") or ""),
        "second_pass_high_steps": source["timeline"].get("secondPassHighSteps"),
    }


def resolve_engine_force(finite: dict) -> str:
    """Read the director's ``engineForce`` choice from the plan.

    Returns one of ``"auto"`` / ``"tela"`` / ``"comfyui"``. The value is stored by
    the planner UI inside ``timeline_data`` -> ``timeline.engineForce`` and carried
    through ``source_plan``. Unknown/missing values degrade to ``"auto"``.
    """
    try:
        source = finite.get("source_plan") or {}
        timeline = source.get("timeline") or {}
        value = str(timeline.get("engineForce") or "auto").strip().lower()
    except Exception:
        value = "auto"
    return value if value in ("tela", "comfyui") else "auto"


def engine_auto_prefer() -> str:
    """Auto-mode preferred engine, read from launcher/config.standalone.json.

    Default ``comfyui`` (measured faster on this 8 GiB host); set
    ``engine_auto_prefer`` to ``"tela"`` in that config to prefer Tela in auto mode.
    """
    try:
        from pathlib import Path as _Path
        import json as _json
        _cfg = _Path(__file__).resolve().parents[1] / "launcher" / "config.standalone.json"
        _val = str(_json.loads(_cfg.read_text(encoding="utf-8")).get("engine_auto_prefer", "comfyui")).strip().lower()
        return _val if _val in ("tela", "comfyui") else "comfyui"
    except Exception:
        return "comfyui"


def engine_allows_tela(engine_force: str) -> bool:
    """Whether the chosen engine may dispatch to Tela; auto follows config."""
    _ef = str(engine_force).strip().lower()
    return _ef == "tela" or (_ef == "auto" and engine_auto_prefer() == "tela")


# ComfyUI-only accelerator stack. These three patches are applied in Python
# inside this plugin (comfyui_accelerators.py) so the canvas carries no
# external accelerator nodes at all. Tela executes the model in its own C++
# runtime and cannot honour them, and the eligibility gate deliberately
# rejects them; they are therefore injected only when the director explicitly
# selects the ComfyUI engine. The runtime markers are unchanged, so the Tela
# whitelist still recognises the TeaCache wrapper and the block-sparse
# dit/double_block patches.
_COMFI_ACCEL_TEA_CACHE = {
    "rel_l1_thresh": 0.08,
    "start_step": 2,
    "end_step": -2,
}
_COMFI_ACCEL_SAGE = {
    "sage_attention": "auto",
    "allow_compile": False,
}
_COMFI_ACCEL_BLOCK_SPARSE = {
    "keep_percent": 30,
    "start_percent": 0,
    "end_percent": 1,
    "dense_blocks": "",
    "min_tokens": 12288,
    "extra_tokens": 256,
    "sink_conditioning": "exact_kv_and_rows",
    "verbose": False,
}


def accelerators_enabled_for_engine(engine_force: str) -> bool:
    """Accelerator nodes run only when the user explicitly picks ComfyUI.

    ``auto`` follows launcher/config.standalone.json:engine_auto_prefer
    (default comfyui → accelerators enabled); ``tela`` skips them.
    """
    return not engine_allows_tela(engine_force)


# ---------------------------------------------------------------------------
# Built-in sampler / scheduler controls (AIMixer-style orchestration).
#
# The director's sampler node used to require an external KSamplerSelect and
# BasicScheduler.  Those two widgets are now built into the node itself so the
# whole sampling stack lives inside the director: the user keeps a sampler
# name, a scheduler, a step count, a denoise level and a seed, and the node
# constructs the KSAMPLER / sigmas objects itself.  An externally connected
# ``sampler`` / ``sigmas`` link still wins, so old workflows keep working.
# ---------------------------------------------------------------------------

def _comfy_sampler_names() -> tuple[str, ...]:
    import comfy.samplers

    return tuple(getattr(comfy.samplers, "SAMPLER_NAMES", ("euler",)))


def _comfy_scheduler_names() -> tuple[str, ...]:
    import comfy.samplers

    return tuple(getattr(comfy.samplers, "SCHEDULER_NAMES", ("simple",)))


# ---------------------------------------------------------------------------
# Built-in model loader controls (absorbs the old UNETLoader / CLIPLoader /
# VAELoader subgraph so the canvas never shows loader nodes).  The dropdown
# options are read from folder_paths at schema-build time, exactly like the
# core loaders do; an externally connected model/clip/vae still wins, so old
# workflows keep working.
# ---------------------------------------------------------------------------

def _builtin_unet_names() -> list[str]:
    return list(folder_paths.get_filename_list("diffusion_models"))


def _builtin_clip_names() -> list[str]:
    return list(folder_paths.get_filename_list("text_encoders"))


def _builtin_vae_names() -> list[str]:
    # Mirror nodes.VAELoader.vae_list: real VAE files plus video/approx encoders
    # that ship as separate encoder/decoder pairs, and the pixel_space escape.
    from nodes import VAELoader

    return list(VAELoader.vae_list(VAELoader))


# ---------------------------------------------------------------------------
# Lazy re-export helpers (avoid a hard import cycle at module load time).
#
# ``minimax_h3_timeline_director`` is imported by this module, so the director
# backend cannot import these helpers at its own module level.  The one-stop
# director node calls these thin wrappers instead; the real work happens in
# this module which is always loaded by then.
# ---------------------------------------------------------------------------

def fs_sampler_names():
    return _comfy_sampler_names()


def fs_scheduler_names():
    return _comfy_scheduler_names()


def fs_unet_names():
    return _builtin_unet_names()


def fs_clip_names():
    return _builtin_clip_names()


def fs_vae_names():
    return _builtin_vae_names()


def fs_default_unet():
    return _default_unet_name()


def fs_default_clip():
    return _default_clip_name()


def fs_default_video_vae():
    return _default_video_vae_name()


def fs_default_audio_vae():
    return _default_audio_vae_name()


def fs_require_finite_plan(value):
    """Convert a TimelinePlan dict into a validated finite segment plan."""
    return _require_finite_plan(value)


def _default_unet_name() -> str:
    names = _builtin_unet_names()
    for name in names:
        if "minimax" in name.lower() and "h3" in name.lower():
            return name
    return names[0] if names else ""


def _default_clip_name() -> str:
    names = _builtin_clip_names()
    for name in names:
        if "minimax" in name.lower() or "h3" in name.lower():
            return name
    return names[0] if names else ""


def _default_video_vae_name() -> str:
    names = _builtin_vae_names()
    for name in names:
        if "video" in name.lower() and "h3" in name.lower():
            return name
    for name in names:
        if "vae" in name.lower():
            return name
    return names[0] if names else ""


def _default_audio_vae_name() -> str:
    names = _builtin_vae_names()
    for name in names:
        if "audio" in name.lower():
            return name
    return names[-1] if names else ""


def load_builtin_unet(unet_name: str, weight_dtype: str = "default"):
    """Load a diffusion model from its dropdown name (UNETLoader equivalent)."""
    import comfy.sd

    if not str(unet_name or "").strip():
        raise ValueError(
            "内建模型加载器：「模型文件」下拉为空。请确认 models/diffusion_models "
            "目录里有 H3 扩散模型（或外部连接 MODEL 输入）。"
        )
    model_options: dict = {}
    if weight_dtype == "fp8_e4m3fn":
        model_options["dtype"] = torch.float8_e4m3fn
    elif weight_dtype == "fp8_e4m3fn_fast":
        model_options["dtype"] = torch.float8_e4m3fn
        model_options["fp8_optimizations"] = True
    elif weight_dtype == "fp8_e5m2":
        model_options["dtype"] = torch.float8_e5m2
    from .xiaoneng_model_api import resolve_model_path

    unet_path = resolve_model_path("diffusion_models", unet_name)
    return comfy.sd.load_diffusion_model(unet_path, model_options=model_options)


def apply_builtin_loras(model, lora_stack=""):
    """Chain an optional number of LoRA nodes right after UNETLoader.

    ``lora_stack`` is a JSON array of
    ``{"name": str, "strength": float, "mode": "auto|branch|fold|ref", "enabled": bool}``.
    Equivalent to wiring N LoraLoader nodes after the UNET; patches both the
    ComfyUI model and the Tela native LoRA tracker (via ``record_tela_lora``).
    """
    import json
    import comfy.sd
    import comfy.utils
    import folder_paths
    from .tela_handoff import record_tela_lora, _VALID_LORA_MODES

    raw = str(lora_stack or "").strip()
    if not raw or raw in ("[]", "none"):
        return model
    try:
        items = json.loads(raw)
    except Exception as exc:
        logging.warning("[xiaoneng_director] LoRA 列表解析失败，已忽略：%s", exc)
        return model
    if not isinstance(items, list):
        return model
    for item in items:
        if not isinstance(item, dict) or item.get("enabled") is False:
            continue
        name = str(item.get("name") or "").strip()
        try:
            strength = float(item.get("strength", 1.0) or 0.0)
        except (TypeError, ValueError):
            strength = 0.0
        mode = str(item.get("mode") or "auto")
        if mode not in _VALID_LORA_MODES:
            mode = "auto"
        if not name or name == "none" or strength == 0.0:
            continue
        lora_path = folder_paths.get_full_path("loras", name)
        if not lora_path:
            logging.warning("[xiaoneng_director] LoRA 文件不存在，已跳过：%s", name)
            continue
        lora = comfy.utils.load_torch_file(lora_path, safe_load=True)
        patched, _ = comfy.sd.load_lora_for_models(model, None, lora, strength, 0.0)
        try:
            record_tela_lora(model, patched, lora_path, strength, mode=mode)
        except Exception as exc:
            logging.debug("[xiaoneng_director] Tela LoRA 记录跳过：%s", exc)
        model = patched
        logging.warning("[xiaoneng_director] LoRA 已加载：%s（强度 %s，模式 %s）", name, strength, mode)
    return model


def load_builtin_clip(clip_name: str, clip_type: str = "minimax", device: str = "default"):
    """Load a text encoder from its dropdown name (CLIPLoader equivalent)."""
    import comfy.sd

    if not str(clip_name or "").strip():
        raise ValueError(
            "内建文本编码器加载：「文本编码器」下拉为空。请确认 models/text_encoders "
            "目录里有 H3 文本编码器（或外部连接 CLIP 输入）。"
        )
    model_options: dict = {}
    if device == "cpu":
        model_options["load_device"] = model_options["offload_device"] = torch.device("cpu")
    from .xiaoneng_model_api import resolve_model_path

    clip_path = resolve_model_path("text_encoders", clip_name)
    resolved_type = getattr(comfy.sd.CLIPType, str(clip_type).upper(), comfy.sd.CLIPType.MINIMAX)
    return comfy.sd.load_clip(
        ckpt_paths=[clip_path],
        embedding_directory=folder_paths.get_folder_paths("embeddings"),
        clip_type=resolved_type,
        model_options=model_options,
    )


def load_builtin_vae(vae_name: str):
    """Load a VAE from its dropdown name (VAELoader equivalent)."""
    import comfy.sd

    if not str(vae_name or "").strip():
        raise ValueError(
            "内建 VAE 加载：「VAE」下拉为空。请确认 models/vae 目录里有 VAE 文件"
            "（或外部连接 VAE 输入）。"
        )
    if vae_name == "pixel_space":
        sd = {"pixel_space_vae": torch.tensor(1.0)}
        metadata = None
    else:
        from .xiaoneng_model_api import resolve_model_path

        vae_path = resolve_model_path("vae", vae_name)
        sd, metadata = comfy.utils.load_torch_file(vae_path, return_metadata=True)
    vae = comfy.sd.VAE(sd=sd, metadata=metadata)
    vae.throw_exception_if_invalid()
    return vae


def build_builtin_sampler(sampler_name: str):
    """Construct the KSAMPLER object from a sampler name (KSamplerSelect equivalent)."""
    import comfy.samplers

    name = str(sampler_name or "euler").strip() or "euler"
    return comfy.samplers.sampler_object(name)


def build_builtin_sigmas(model, scheduler: str, steps: int, denoise: float = 1.0):
    """Construct the sigma schedule from scheduler/steps/denoise (BasicScheduler equivalent).

    Mirrors ``comfy_extras.nodes_custom_sampler.BasicScheduler.execute`` exactly so
    the built-in schedule is identical to wiring a standalone BasicScheduler: a
    partial denoise computes a longer schedule (steps/denoise) and then keeps the
    last ``steps + 1`` values.
    """
    import comfy.samplers

    steps = int(steps)
    denoise = float(denoise) if denoise is not None else 1.0
    total_steps = steps
    if denoise < 1.0:
        if denoise <= 0.0:
            return torch.FloatTensor([])
        total_steps = int(steps / denoise)
    model_sampling = model.get_model_object("model_sampling")
    sigmas = comfy.samplers.calculate_sigmas(model_sampling, str(scheduler), total_steps).cpu()
    sigmas = sigmas[-(steps + 1):]
    return sigmas


def _model_has_python_accelerators(model) -> bool:
    """Avoid double-patching when an older workflow still feeds an upstream stack."""
    options = getattr(model, "model_options", None) or {}
    if options.get("model_function_wrapper") is not None:
        return True
    transformer_options = options.get("transformer_options") or {}
    return bool(transformer_options.get("patches_replace") or transformer_options.get("patches"))


def wrap_model_with_comfy_accelerators(graph, model, engine_force: str, steps: int, id_prefix: str = "accel"):
    """Apply TeaCache -> SageAttention -> BlockSparseAttention for ComfyUI runs.

    The three patches are applied in Python inside this plugin (no external
    accelerator nodes are created on the graph any more). ``graph`` and
    ``id_prefix`` are kept for call-site compatibility but are unused now.

    Returns the (possibly patched) model to feed into sampling. The injection
    happens once per expanded graph, not once per segment, so the TeaCache
    state matches the previous upstream subgraph behaviour.
    """
    if not accelerators_enabled_for_engine(engine_force):
        return model
    if _model_has_python_accelerators(model):
        logging.warning("[xiaoneng_director] ComfyUI accelerators already present on the model; skip internal injection")
        return model
    if not hasattr(model, "clone"):
        # Structural stub (smoke tests pass model=object()): nothing to patch.
        logging.warning("[xiaoneng_director] ComfyUI accelerators skipped: the model object exposes no clone()")
        return model
    from . import comfyui_accelerators as accel
    apply_teacache = accel.apply_teacache
    apply_sage_attention = accel.apply_sage_attention
    apply_block_sparse = accel.apply_block_sparse

    current = model
    tea = dict(_COMFI_ACCEL_TEA_CACHE)
    tea["total_steps"] = int(steps)
    current = apply_teacache(current, **tea)
    current = apply_sage_attention(current, **_COMFI_ACCEL_SAGE)
    current = apply_block_sparse(current, **_COMFI_ACCEL_BLOCK_SPARSE)
    logging.warning(
        "[xiaoneng_director] ComfyUI accelerators injected in Python (engineForce=comfyui); "
        "Tela runs keep the model unpatched"
    )
    return current


def _require_finite_plan(value):
    if isinstance(value, dict) and value.get("type") == "MINIMAX_H3_TIMELINE_PLAN":
        value = _prepare_timeline_segments(value)
    if not isinstance(value, dict) or value.get("type") != "minimax_h3_finite_segment_plan":
        raise ValueError("finite_plan must come from MiniMax H3 Material Planner or a legacy finite segment plan")
    count = int(value.get("segment_count") or 0)
    prompts = value.get("prompts")
    if count < 1 or not isinstance(prompts, list) or len(prompts) != count:
        raise ValueError("The finite segment plan is incomplete; update the segment plan and run it again")
    segment_plans = value.get("segment_plans")
    if segment_plans is not None and (
        not isinstance(segment_plans, list) or len(segment_plans) != count
    ):
        raise ValueError("The long reference plan has incomplete per-segment materials")
    if not any(_segment_run_flags(value)):
        raise ValueError("选择运行：请至少勾选一段参与本次运行")
    return value


class MiniMaxH3FiniteSegmentExpansion(io.ComfyNode):
    """Validate prompts/media assignments and produce a reusable finite plan."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteSegmentExpansion",
            is_deprecated=True,
            display_name="MiniMax H3 Finite Segment Expansion",
            category="MiniMax H3/Long Video",
            description=(
                "Parse prompts, validate segment counts, match per-segment media, and build a finite plan. "
                "This node performs no model loading, scheduling, or sampling."
            ),
            inputs=[
                TimelinePlan.Input("plan", display_name="Material Plan"),
                io.String.Input("segment_prompts", multiline=True),
                io.Int.Input("segment_count", display_name="Segment Count", default=3, min=1, max=12),
                io.Int.Input(
                    "overlap_frames", display_name="Overlap Frames", default=22,
                    min=1, max=362, tooltip="Rounded down to a valid 1 or 5/22/39/56… frame count.",
                ),
                io.Boolean.Input(
                    "inject_continuity_instruction", display_name="Inject Opening Continuity", default=True,
                ),
            ],
            outputs=[
                FiniteSegmentPlan.Output(display_name="Finite Segment Plan"),
                io.Int.Output(display_name="Actual Overlap Frames"),
                io.String.Output(display_name="Planning Status"),
            ],
        )

    @classmethod
    def execute(
        cls, plan, segment_prompts, segment_count, overlap_frames,
        inject_continuity_instruction,
    ):
        finite = _prepare_finite_plan(
            plan, segment_prompts, segment_count, overlap_frames,
            bool(inject_continuity_instruction),
        )
        overlap = finite["overlap_frames"]
        status = (
            f"Planned {finite['segment_count']} segments; actual overlap is {overlap} frames "
            f"({overlap / H3_FPS:.3f}s). This node performs no sampling."
        )
        return io.NodeOutput(finite, overlap, status)


class MiniMaxH3FiniteLatentContinuation(io.ComfyNode):
    """Internal finite-graph helper that carries the previous AV latent tail."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteLatentContinuation",
            display_name="MiniMax H3 Finite Latent Continuation (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Conditioning.Input("positive"),
                io.Latent.Input("target_latent"),
                io.Int.Input("iteration", force_input=True),
                io.Int.Input("overlap_frames", default=22, min=0, max=3592),
                io.Boolean.Input("continue_audio_latent", default=True),
                io.Model.Input("model"),
                io.Sigmas.Input("sigmas"),
                io.Latent.Input("previous_latent", optional=True),
                io.Image.Input("previous_images", optional=True),
                io.Vae.Input("vae", optional=True),
                io.Vae.Input("audio_vae", optional=True),
            ],
            outputs=[
                io.Conditioning.Output(display_name="positive"),
                io.Latent.Output(display_name="Target Latent"),
                io.Int.Output(display_name="Actual Overlap Frames"),
                io.Model.Output(display_name="Sampling Model"),
            ],
        )

    @classmethod
    def execute(
        cls, positive, target_latent, iteration, overlap_frames,
        continue_audio_latent, model, sigmas, previous_latent=None,
        previous_images=None, vae=None, audio_vae=None,
    ):
        if int(overlap_frames) == 0:
            # Touching windows are independent: no video or audio continuation.
            return io.NodeOutput(positive, target_latent, 0, model)
        if int(iteration) > 0 and int(overlap_frames) == 1:
            if previous_images is None or vae is None or audio_vae is None:
                raise ValueError("Touching segments require the preceding final image and VAEs")
            positive = _apply_h3_guides(positive, target_latent, vae, audio_vae, [{
                "image": previous_images[-1:].clone(), "audio": None, "frame_idx": 0,
            }])
            return io.NodeOutput(positive, target_latent, int(overlap_frames), model)
        actual_overlap = _valid_guide_frames(int(overlap_frames))
        if int(iteration) <= 0:
            return io.NodeOutput(positive, target_latent, 0 if int(overlap_frames) == 0 else actual_overlap, model)
        if previous_latent is None:
            raise ValueError("Segment 2 and later require the previous sampled latent")
        masked_target, details = _apply_linear_temporal_noise_mask(
            target_latent=target_latent,
            source_latent=previous_latent,
            guide_frames=actual_overlap,
            include_audio=bool(continue_audio_latent),
            gradient=False,
            audio_soft_release=bool(continue_audio_latent),
        )
        # SelfLift keeps its native pre-lift low-resolution prediction beside
        # the final high-resolution result. Carry that low-grid state into the
        # next segment so Drift-Control does not reconstruct it by shrinking
        # the preceding final high-resolution latent again.
        previous_low_carry = previous_latent.get("selflift_low_resolution_carry")
        if previous_low_carry is not None:
            masked_target = dict(masked_target)
            masked_target["selflift_previous_low_resolution_carry"] = previous_low_carry
        patched_model = install_drift_control_av_model(
            model, masked_target, sigmas, prefix_steps=details["video_tokens"]
        )
        return io.NodeOutput(positive, masked_target, details["frames"], patched_model)


class MiniMaxH3LockedAudioSlice(io.ComfyNode):
    """Internal helper that reads the exact soundtrack interval for one GEN window."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3LockedAudioSlice",
            display_name="MiniMax H3 Locked Audio Slice (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[TimelinePlan.Input("plan", display_name="Material Plan")],
            outputs=[io.Audio.Output(display_name="Locked Audio")],
        )

    @classmethod
    def execute(cls, plan):
        return io.NodeOutput(_locked_audio_interval(plan))


class MiniMaxH3SilentAudioSlice(io.ComfyNode):
    """Internal helper that fixes one reference-video segment to silence."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SilentAudioSlice",
            display_name="MiniMax H3 Silent Audio Slice (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[TimelinePlan.Input("plan", display_name="Material Plan")],
            outputs=[io.Audio.Output(display_name="Silent Audio")],
        )

    @classmethod
    def execute(cls, plan):
        return io.NodeOutput(_silent_audio_interval(plan))


class MiniMaxH3LockAudioLatent(io.ComfyNode):
    """Replace the H3 target audio stream and exclude it from denoising."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3LockAudioLatent",
            display_name="MiniMax H3 Lock Audio Latent (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Latent.Input("target_latent"),
                io.Latent.Input("audio_latent"),
            ],
            outputs=[io.Latent.Output(display_name="Locked AV Latent")],
        )

    @classmethod
    def execute(cls, target_latent, audio_latent):
        target_samples = target_latent.get("samples") if isinstance(target_latent, dict) else None
        source_audio = audio_latent.get("samples") if isinstance(audio_latent, dict) else None
        if target_samples is None or not getattr(target_samples, "is_nested", False):
            raise ValueError("Locked audio requires a nested MiniMax H3 AV latent")
        streams = list(target_samples.unbind())
        if len(streams) != 2 or source_audio is None or getattr(source_audio, "is_nested", False):
            raise ValueError("Locked audio requires one encoded audio latent")
        video, target_audio = streams
        source_audio = source_audio.to(device=target_audio.device, dtype=target_audio.dtype)
        if source_audio.ndim != target_audio.ndim or tuple(source_audio.shape[:-1]) != tuple(target_audio.shape[:-1]):
            raise ValueError(
                f"Encoded locked audio {tuple(source_audio.shape)} is incompatible with H3 target audio {tuple(target_audio.shape)}"
            )
        if source_audio.shape[-1] < target_audio.shape[-1]:
            source_audio = torch.nn.functional.pad(
                source_audio, (0, int(target_audio.shape[-1] - source_audio.shape[-1]))
            )
        locked_audio = source_audio[..., :target_audio.shape[-1]].clone()

        existing_mask = target_latent.get("noise_mask")
        if existing_mask is not None and getattr(existing_mask, "is_nested", False):
            video_mask = existing_mask.unbind()[0]
        elif torch.is_tensor(existing_mask):
            video_mask = existing_mask
        else:
            video_mask = torch.ones(
                (video.shape[0], 1, video.shape[2], 1, 1),
                dtype=torch.float32, device=video.device,
            )
        audio_mask = torch.zeros(
            (target_audio.shape[0], 1, 1, target_audio.shape[-1]),
            dtype=torch.float32, device=target_audio.device,
        )
        output = dict(target_latent)
        output["samples"] = NestedTensor((video, locked_audio))
        output["noise_mask"] = NestedTensor((video_mask, audio_mask))
        return io.NodeOutput(output)


class MiniMaxH3LockedAudioMaster(io.ComfyNode):
    """Decode the continuous original waveform once for the final video output."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3LockedAudioMaster",
            display_name="MiniMax H3 Locked Audio Master (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan")],
            outputs=[io.Audio.Output(display_name="Original Audio")],
        )

    @classmethod
    def execute(cls, finite_plan):
        finite = _require_finite_plan(finite_plan)
        asset = _finite_locked_audio_asset(finite)
        if asset is None:
            raise ValueError("The finite plan has no locked original soundtrack")
        first = _finite_plan_for_segment(finite, 1)
        target_frames = int(finite.get("target_output_frames") or 0)
        if target_frames < 1:
            target_frames = sum(int(value) for value in finite.get("segment_lengths", []))
            target_frames -= sum(int(value) for value in finite.get("segment_overlaps", [])[1:])
        if target_frames < 1:
            target_frames = int(first.get("length") or 0)
        master_plan = copy.deepcopy(first)
        if asset.get("lockKind") != "timeline_video_audio":
            master_plan["timeline"]["audios"] = [asset]
        return io.NodeOutput(_locked_audio_interval(master_plan, output_frames=target_frames))


class MiniMaxH3SilentAudioMaster(io.ComfyNode):
    """Return a duration-exact silent master when video audio is disabled."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3SilentAudioMaster",
            display_name="MiniMax H3 Silent Audio Master (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan")],
            outputs=[io.Audio.Output(display_name="Silent Audio")],
        )

    @classmethod
    def execute(cls, finite_plan):
        finite = _require_finite_plan(finite_plan)
        first = _finite_plan_for_segment(finite, 1)
        target_frames = int(finite.get("target_output_frames") or 0)
        if target_frames < 1:
            target_frames = sum(int(value) for value in finite.get("segment_lengths", []))
            target_frames -= sum(int(value) for value in finite.get("segment_overlaps", [])[1:])
        if target_frames < 1:
            target_frames = int(first.get("length") or 0)
        return io.NodeOutput(_silent_audio_interval(first, output_frames=target_frames))


class MiniMaxH3FiniteSegmentFinalize(io.ComfyNode):
    """Internal finite-graph helper that removes decoded overlap."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteSegmentFinalize",
            display_name="MiniMax H3 Finite Segment Finalize (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Latent.Input("sampled_latent"),
                io.Image.Input("images"),
                io.Int.Input("iteration", force_input=True),
                io.Int.Input("overlap_frames", default=22, min=0, max=3592),
                io.Boolean.Input("trim_audio_head", default=True),
                io.Audio.Input("audio", optional=True),
                io.Image.Input("accumulated_images", optional=True),
            ],
            outputs=[
                io.Latent.Output(display_name="Complete Latent"),
                io.Image.Output(display_name="Deduplicated Frames"),
                io.Audio.Output(display_name="Deduplicated Audio"),
            ],
        )

    @classmethod
    def execute(
        cls, sampled_latent, images, iteration, overlap_frames,
        trim_audio_head=True, audio=None, accumulated_images=None,
    ):
        trim_frames = 0 if int(iteration) <= 0 or int(overlap_frames) == 0 else _valid_guide_frames(int(overlap_frames))
        if images.shape[0] <= trim_frames:
            raise ValueError(f"This segment has only {images.shape[0]} frames; cannot remove a {trim_frames}-frame overlap")
        trimmed_images = images[trim_frames:].clone() if trim_frames else images
        if accumulated_images is not None:
            # The preceding segment owns the visual overlap. Preserve its
            # decoded tail and discard the duplicate opening interval from the
            # incoming segment before joining the two timelines.
            trimmed_images = torch.cat((accumulated_images, trimmed_images), dim=0)
        trimmed_audio = audio
        if audio is not None and bool(trim_audio_head):
            waveform = audio.get("waveform")
            sample_rate = int(audio.get("sample_rate", 0))
            if waveform is None or sample_rate <= 0:
                raise ValueError("audio must contain waveform and a valid sample_rate")
            trim_samples = round((trim_frames / H3_FPS) * sample_rate)
            if waveform.shape[-1] <= trim_samples:
                raise ValueError("This segment's audio is too short to remove the overlap")
            trimmed_audio = dict(audio)
            trimmed_audio["waveform"] = (
                waveform[..., trim_samples:].clone() if trim_samples else waveform
            )
        # spill-seg-offload: release this segment's decoded frames and the
        # superseded accumulated tensor now that the merged result exists.
        # Downstream only needs trimmed_images (merged) and sampled_latent.
        # Audio untouched by design.
        # Set H3_MERGED_FP16=1 to store merged frames in float16 (halves retained bytes; blind-tested, no perceivable difference)
        if os.environ.get("H3_MERGED_FP16") == "1":
            trimmed_images = trimmed_images.to(torch.float16)
        del images
        if accumulated_images is not None:
            del accumulated_images
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        return io.NodeOutput(sampled_latent, trimmed_images, trimmed_audio)


class MiniMaxH3FiniteAudioTrimTail(io.ComfyNode):
    """Internal helper that gives an incoming Soft AV segment seam ownership."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteAudioTrimTail",
            display_name="MiniMax H3 Finite Audio Tail Trim (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Audio.Input("audio"),
                io.Int.Input("overlap_frames", default=39, min=1, max=3592),
            ],
            outputs=[io.Audio.Output(display_name="Trimmed Audio")],
        )

    @classmethod
    def execute(cls, audio, overlap_frames):
        waveform = audio.get("waveform") if isinstance(audio, dict) else None
        sample_rate = int(audio.get("sample_rate", 0)) if isinstance(audio, dict) else 0
        if waveform is None or sample_rate <= 0:
            raise ValueError("audio must contain waveform and a valid sample_rate")
        trim_samples = round((_valid_guide_frames(int(overlap_frames)) / H3_FPS) * sample_rate)
        if waveform.shape[-1] <= trim_samples:
            raise ValueError("Accumulated audio is too short to replace its overlap tail")
        output = dict(audio)
        output["waveform"] = waveform[..., :-trim_samples].clone()
        return io.NodeOutput(output)


class MiniMaxH3FiniteOutputTrim(io.ComfyNode):
    """Trim auto-segment padding back to the longest source-media duration."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteOutputTrim",
            display_name="MiniMax H3 Finite Output Trim (Internal)",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Image.Input("images"),
                io.Audio.Input("audio"),
                io.Int.Input("output_frames", default=5, min=1, force_input=True),
            ],
            outputs=[
                io.Image.Output(display_name="Trimmed Frames"),
                io.Audio.Output(display_name="Trimmed Audio"),
            ],
        )

    @classmethod
    def execute(cls, images, audio, output_frames):
        frame_count = int(output_frames)
        if int(images.shape[0]) < frame_count:
            raise ValueError(
                f"Generated output has only {images.shape[0]} frames; "
                f"cannot restore a {frame_count}-frame source duration"
            )
        trimmed_images = images[:frame_count].clone()
        trimmed_audio = audio
        waveform = audio.get("waveform") if isinstance(audio, dict) else None
        sample_rate = int(audio.get("sample_rate", 0)) if isinstance(audio, dict) else 0
        if waveform is not None and sample_rate > 0:
            output_samples = round((frame_count / H3_FPS) * sample_rate)
            if waveform.shape[-1] > output_samples:
                trimmed_audio = dict(audio)
                trimmed_audio["waveform"] = waveform[..., :output_samples].clone()
        return io.NodeOutput(trimmed_images, trimmed_audio)


class MiniMaxH3FiniteLoopInitialize(io.ComfyNode):
    """Create the carried value used by ComfyUI's native Start/End Loop nodes."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteLoopInitialize",
            display_name="MiniMax H3 Initialize Segment Loop",
            category="MiniMax H3/Long Video/Loop",
            description=(
                "Initialize native ComfyUI Loop state for a finite H3 segment plan. Connect this to "
                "Start Loop's initial_iteration_value."
            ),
            inputs=[FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan")],
            outputs=[
                FiniteLoopState.Output(display_name="Initial Loop State"),
                io.Int.Output(display_name="Segment Count"),
            ],
        )

    @classmethod
    def execute(cls, finite_plan):
        finite = _require_finite_plan(finite_plan)
        state = {
            "finite_plan": finite,
            "next_iteration": 0,
            "previous_latent": None,
            "previous_images": None,
            "merged_images": None,
            "merged_audio": None,
        }
        return io.NodeOutput(state, int(finite["segment_count"]))


class MiniMaxH3FiniteLoopSegment(io.ComfyNode):
    """Select one material plan and prompt from a native Loop iteration index."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteLoopSegment",
            display_name="MiniMax H3 Select Loop Segment",
            category="MiniMax H3/Long Video/Loop",
            description=(
                "Resolve the current per-segment material plan, prompt, and overlap. Connect a native "
                "Start Loop iteration_index, then feed the plan and prompt to MiniMax H3 Plan Encoder."
            ),
            inputs=[
                FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan"),
                io.Int.Input("iteration_index", force_input=True),
            ],
            outputs=[
                TimelinePlan.Output(display_name="Segment Material Plan"),
                io.String.Output(display_name="Segment Prompt"),
                io.Int.Output(display_name="Overlap Frames"),
                io.Boolean.Output(display_name="Use Two-Stage Sampling"),
                io.String.Output(display_name="Two-Stage Model"),
                io.Int.Output(display_name="High-Resolution Steps"),
            ],
        )

    @classmethod
    def execute(cls, finite_plan, iteration_index):
        finite = _require_finite_plan(finite_plan)
        index = int(iteration_index)
        if index < 0 or index >= int(finite["segment_count"]):
            raise ValueError(
                f"Loop iteration {index} is outside the {finite['segment_count']}-segment plan"
            )
        overlap = int(finite.get("segment_overlaps", [finite["overlap_frames"]] * finite["segment_count"])[index])
        return io.NodeOutput(
            _finite_plan_for_segment(finite, index + 1),
            finite["prompts"][index],
            overlap,
            bool(finite.get("second_pass")),
            str(finite.get("second_pass_model") or ""),
            int(finite.get("second_pass_high_steps") or 1),
        )


class MiniMaxH3FiniteLoopPrepare(io.ComfyNode):
    """Apply previous-segment continuation and fixed-audio policy before sampling."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteLoopPrepare",
            display_name="MiniMax H3 Prepare Loop Segment",
            category="MiniMax H3/Long Video/Loop",
            description=(
                "Prepare one encoded H3 segment for sampling. It carries the preceding latent tail, applies "
                "Drift-Control, and locks original or muted video audio when requested by the material plan."
            ),
            enable_expand=True,
            inputs=[
                FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan"),
                FiniteLoopState.Input("loop_state", display_name="Current Loop State"),
                TimelinePlan.Input("segment_plan", display_name="Segment Material Plan"),
                io.Conditioning.Input("positive"),
                io.Latent.Input("target_latent"),
                io.Model.Input("model"),
                io.Sigmas.Input("sigmas"),
                io.Vae.Input("vae"),
                io.Vae.Input("audio_vae"),
                io.Int.Input("iteration_index", force_input=True),
                io.Boolean.Input("continue_audio_latent", display_name="Continue Audio Latent", default=True),
            ],
            outputs=[
                io.Conditioning.Output(display_name="Positive"),
                io.Latent.Output(display_name="Sampling Latent"),
                io.Model.Output(display_name="Sampling Model"),
                io.Int.Output(display_name="Actual Overlap Frames"),
            ],
        )

    @classmethod
    def execute(
        cls, finite_plan, loop_state, segment_plan, positive, target_latent,
        model, sigmas, vae, audio_vae, iteration_index, continue_audio_latent,
    ):
        finite = _require_finite_plan(finite_plan)
        index = int(iteration_index)
        if not isinstance(loop_state, dict) or int(loop_state.get("next_iteration", -1)) != index:
            raise ValueError("The native Loop carried state does not match the current segment iteration")
        expected_plan = _finite_plan_for_segment(finite, index + 1)
        if int(segment_plan.get("length") or 0) != int(expected_plan.get("length") or 0):
            raise ValueError("The selected segment plan does not match this Loop iteration")

        overlap = int(finite.get("segment_overlaps", [finite["overlap_frames"]] * finite["segment_count"])[index])
        locked_audio = _finite_locked_audio_asset(finite)
        muted_video_audio = _finite_video_audio_muted(finite)
        fixed_audio = locked_audio is not None or muted_video_audio
        graph = GraphBuilder()
        continuation_inputs = {
            "positive": positive,
            "target_latent": target_latent,
            "iteration": index,
            "overlap_frames": overlap,
            "continue_audio_latent": bool(continue_audio_latent) and not fixed_audio,
            "model": model,
            "sigmas": sigmas,
        }
        previous_latent = loop_state.get("previous_latent")
        if previous_latent is not None and overlap > 0:
            continuation_inputs["previous_latent"] = previous_latent
            if overlap == 1:
                continuation_inputs.update(
                    previous_images=loop_state.get("previous_images"),
                    vae=vae,
                    audio_vae=audio_vae,
                )
        continuation = graph.node(
            "MiniMaxH3FiniteLatentContinuation",
            id="loop_segment_continuation",
            **continuation_inputs,
        )
        sampling_latent = continuation.out(1)
        if fixed_audio:
            source_audio = graph.node(
                "MiniMaxH3LockedAudioSlice" if locked_audio is not None else "MiniMaxH3SilentAudioSlice",
                id="loop_segment_audio",
                plan=segment_plan,
            )
            encoded_audio = graph.node(
                "VAEEncodeAudio",
                id="loop_segment_audio_encode",
                audio=source_audio.out(0),
                vae=audio_vae,
            )
            sampling_latent = graph.node(
                "MiniMaxH3LockAudioLatent",
                id="loop_segment_audio_lock",
                target_latent=sampling_latent,
                audio_latent=encoded_audio.out(0),
            ).out(0)
        return io.NodeOutput(
            continuation.out(0), sampling_latent, continuation.out(3), continuation.out(2),
            expand=graph.finalize(),
        )


class MiniMaxH3FiniteLoopAccumulate(io.ComfyNode):
    """Store the sampled tail and merge one decoded segment into carried Loop state."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteLoopAccumulate",
            display_name="MiniMax H3 Accumulate Loop Segment",
            category="MiniMax H3/Long Video/Loop",
            description=(
                "Remove the duplicated opening overlap, append decoded frames and audio, and return the state "
                "that must connect to End Loop's next_iteration_value."
            ),
            inputs=[
                FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan"),
                FiniteLoopState.Input("loop_state", display_name="Current Loop State"),
                io.Latent.Input("sampled_latent"),
                io.Image.Input("images"),
                io.Audio.Input("audio"),
                io.Int.Input("iteration_index", force_input=True),
                io.Boolean.Input("continue_audio_latent", display_name="Continue Audio Latent", default=True),
            ],
            outputs=[
                FiniteLoopState.Output(display_name="Next Loop State"),
                io.Image.Output(display_name="Merged Frames"),
                io.Audio.Output(display_name="Merged Audio"),
            ],
        )

    @classmethod
    def execute(
        cls, finite_plan, loop_state, sampled_latent, images, audio,
        iteration_index, continue_audio_latent,
    ):
        finite = _require_finite_plan(finite_plan)
        index = int(iteration_index)
        if not isinstance(loop_state, dict) or int(loop_state.get("next_iteration", -1)) != index:
            raise ValueError("The native Loop carried state does not match the current segment iteration")
        overlap = int(finite.get("segment_overlaps", [finite["overlap_frames"]] * finite["segment_count"])[index])
        trim_frames = 0 if index <= 0 or overlap == 0 else _valid_guide_frames(overlap)
        if images.shape[0] <= trim_frames:
            raise ValueError(f"This segment has only {images.shape[0]} frames; cannot remove a {trim_frames}-frame overlap")
        current_images = images[trim_frames:].clone() if trim_frames else images
        merged_images = loop_state.get("merged_images")
        if merged_images is not None:
            merged_images = torch.cat((merged_images, current_images), dim=0)
        else:
            merged_images = current_images

        locked_audio = _finite_locked_audio_asset(finite)
        muted_video_audio = _finite_video_audio_muted(finite)
        soft_audio = bool(continue_audio_latent) and locked_audio is None and not muted_video_audio
        current_audio = audio
        if not soft_audio and trim_frames:
            waveform = audio.get("waveform")
            sample_rate = int(audio.get("sample_rate", 0))
            if waveform is None or sample_rate <= 0:
                raise ValueError("audio must contain waveform and a valid sample_rate")
            trim_samples = round((trim_frames / H3_FPS) * sample_rate)
            if waveform.shape[-1] <= trim_samples:
                raise ValueError("This segment's audio is too short to remove the overlap")
            current_audio = dict(audio)
            current_audio["waveform"] = waveform[..., trim_samples:].clone()

        merged_audio = loop_state.get("merged_audio")
        if merged_audio is not None:
            if soft_audio and overlap > 0:
                merged_audio = MiniMaxH3FiniteAudioTrimTail.execute(
                    merged_audio, overlap,
                ).result[0]
            merged_audio = AudioConcat.execute(
                audio1=merged_audio, audio2=current_audio, direction="after",
            ).result[0]
        else:
            merged_audio = current_audio

        state = {
            "finite_plan": finite,
            "next_iteration": index + 1,
            "previous_latent": sampled_latent,
            "previous_images": images,
            "merged_images": merged_images,
            "merged_audio": merged_audio,
        }
        return io.NodeOutput(state, merged_images, merged_audio)


class MiniMaxH3FiniteLoopOutput(io.ComfyNode):
    """Resolve the final carried state after native End Loop completes."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteLoopOutput",
            display_name="MiniMax H3 Finish Segment Loop",
            category="MiniMax H3/Long Video/Loop",
            description=(
                "Convert End Loop's final carried state into the last latent and merged video/audio, including "
                "duration trimming and exact locked or muted soundtrack replacement."
            ),
            inputs=[FiniteLoopState.Input("loop_state", display_name="Final Loop State")],
            outputs=[
                io.Latent.Output(display_name="Last Sampled Latent"),
                io.Image.Output(display_name="Merged Frames"),
                io.Audio.Output(display_name="Merged Audio"),
                io.String.Output(display_name="Loop Status"),
            ],
        )

    @classmethod
    def execute(cls, loop_state):
        if not isinstance(loop_state, dict):
            raise ValueError("loop_state must come from MiniMax H3 Accumulate Loop Segment")
        finite = _require_finite_plan(loop_state.get("finite_plan"))
        completed = int(loop_state.get("next_iteration", 0))
        if completed != int(finite["segment_count"]):
            raise ValueError(
                f"The native Loop completed {completed} of {finite['segment_count']} segments"
            )
        images = loop_state.get("merged_images")
        audio = loop_state.get("merged_audio")
        last_latent = loop_state.get("previous_latent")
        if images is None or audio is None or last_latent is None:
            raise ValueError("The native Loop did not produce a complete sampled segment state")

        target_output_frames = int(finite.get("target_output_frames") or 0)
        if target_output_frames > 0:
            images, audio = MiniMaxH3FiniteOutputTrim.execute(
                images, audio, target_output_frames,
            ).result
        locked_audio = _finite_locked_audio_asset(finite)
        if locked_audio is not None:
            first = _finite_plan_for_segment(finite, 1)
            master_plan = copy.deepcopy(first)
            if locked_audio.get("lockKind") != "timeline_video_audio":
                master_plan["timeline"]["audios"] = [locked_audio]
            output_frames = target_output_frames or int(images.shape[0])
            audio = _locked_audio_interval(master_plan, output_frames=output_frames)
        elif _finite_video_audio_muted(finite):
            audio = _silent_audio_interval(
                _finite_plan_for_segment(finite, 1),
                output_frames=target_output_frames or int(images.shape[0]),
            )
        status = (
            f"Native ComfyUI Loop completed {completed} H3 segments; "
            f"merged output contains {int(images.shape[0])} frames."
        )
        return io.NodeOutput(last_latent, images, audio, status)


def _tela_accel_from_inputs(
    enabled=True, spark=True, spark_topk=0.2, step_cache="tea",
    step_cache_thresh=0.22, reuse=True, ref_cache="auto", cuda_graph=True,
):
    """Build a :class:`TelaAccelConfig` from node inputs (best effort)."""
    try:
        from .tela_handoff import TelaAccelConfig

        return TelaAccelConfig(
            enabled=bool(enabled),
            spark=bool(spark),
            spark_topk=float(spark_topk),
            step_cache=str(step_cache),
            step_cache_thresh=float(step_cache_thresh),
            reuse=bool(reuse),
            ref_cache=str(ref_cache),
            cuda_graph=bool(cuda_graph),
        )
    except Exception:
        return None


class MiniMaxH3InternalSampler(io.ComfyNode):
    """Internal one-stage H3 sampler that accelerates via Tela with native fallback."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3InternalSampler",
            display_name="MiniMax H3 Internal Sampler",
            category="MiniMax H3/Internal",
            is_dev_only=True,
            inputs=[
                io.Model.Input("model"),
                io.Conditioning.Input("positive"),
                io.Latent.Input("latent_image"),
                io.Sampler.Input("sampler"),
                io.Sigmas.Input("sigmas"),
                io.Int.Input("seed", default=0, min=0, max=0xFFFFFFFFFFFFFFFF),
                io.Int.Input("stage_segment", default=0, min=0, max=4095,
                             tooltip="Internal: segment number for generation-stage text progress (0 disables)."),
                io.Int.Input("stage_total", default=0, min=0, max=4095,
                             tooltip="Internal: total segment count for generation-stage text progress."),
                io.Int.Input("live_preview_segment", default=0, min=0, max=4095,
                             tooltip="Internal: segment number for the live low-res preview (0 disables)."),
                io.Int.Input("live_preview_total", default=0, min=0, max=4095,
                             tooltip="Internal: total segment count for the live preview."),
                io.Int.Input("live_preview_every", default=2, min=1, max=1000,
                             tooltip="Internal: push one preview every N sampling steps."),
                io.Boolean.Input("tela_accel_enabled", default=True,
                             tooltip="Internal: enable Tela's native acceleration (Spark / step-cache / reuse / ref-cache / cuda-graph). No extra LoRA, sampler untouched."),
                io.Boolean.Input("tela_spark", default=True,
                             tooltip="Internal: Spark-H3 block-sparse attention."),
                io.Float.Input("tela_spark_topk", default=0.2, min=0.01, max=1.0,
                             tooltip="Internal: Spark keep ratio."),
                io.Combo.Input("tela_step_cache", options=["off", "tea", "taylor", "reuse", "reuse+tea", "reuse+taylor"], default="tea",
                             tooltip="Internal: cross-step x0 cache mode."),
                io.Float.Input("tela_step_cache_thresh", default=0.22, min=0.01, max=1.0,
                             tooltip="Internal: cross-step cache skip threshold."),
                io.Boolean.Input("tela_reuse", default=True,
                             tooltip="Internal: block-level KV reuse across steps."),
                io.Combo.Input("tela_ref_cache", options=["off", "auto", "dna"], default="auto",
                             tooltip="Internal: reference source-KV cache mode."),
                io.Boolean.Input("tela_cuda_graph", default=True,
                             tooltip="Internal: static-shape CUDA Graph capture/replay."),
            ],
            outputs=[io.Latent.Output(display_name="Sampled Latent")],
        )

    @classmethod
    def execute(cls, model, positive, latent_image, sampler, sigmas, seed,
                stage_segment=0, stage_total=0,
                live_preview_segment=0, live_preview_total=0, live_preview_every=2,
                tela_accel_enabled=True, tela_spark=True, tela_spark_topk=0.2,
                tela_step_cache="tea", tela_step_cache_thresh=0.22, tela_reuse=True,
                tela_ref_cache="auto", tela_cuda_graph=True):
        # 引擎指示灯：本节点只在 Tela 单阶段路径被构图选中，实际执行若底层
        # 抛错仍会回退 ComfyUI，所以引擎名必须在真正拿到结果后再广播。
        stage_info = (int(stage_segment), max(0, int(stage_total))) if int(stage_segment) > 0 else None
        try:
            from . import live_preview as _lp
            if stage_info is not None:
                _lp.push_stage(segment=stage_info[0], segment_total=stage_info[1],
                               stage=_lp.STAGE_MODEL_LOAD, engine="tela")
        except Exception:
            pass
        result = sample_single_stage_tela(
            model=model,
            positive=positive,
            latent_image=latent_image,
            sampler=sampler,
            sigmas=sigmas,
            seed=int(seed),
            cfg=1.0,
            progress_segment=int(live_preview_segment),
            progress_segment_total=int(live_preview_total),
            preview_every=max(1, int(live_preview_every)),
            accel=_tela_accel_from_inputs(
                tela_accel_enabled, tela_spark, tela_spark_topk, tela_step_cache,
                tela_step_cache_thresh, tela_reuse, tela_ref_cache, tela_cuda_graph,
            ),
        )
        if result is not None:
            try:
                from . import live_preview as _lp
                if stage_info is not None:
                    _lp.push_stage(segment=stage_info[0], segment_total=stage_info[1],
                                   stage=_lp.STAGE_LOW_SAMPLE, step=max(0, int(sigmas.shape[-1]) - 1),
                                   step_total=max(0, int(sigmas.shape[-1]) - 1), engine="tela")
                else:
                    _lp.push_engine(engine="tela")
            except Exception:
                pass
            return io.NodeOutput(result)

        # Tela 在运行时失败并回退到 ComfyUI 原生采样，纠正指示灯。
        try:
            from . import live_preview as _lp
            _lp.push_engine(engine="comfyui", segment=stage_info[0] if stage_info else 0,
                            segment_total=stage_info[1] if stage_info else 0)
        except Exception:
            pass

        import comfy.model_management
        import comfy.sample
        import comfy.samplers
        import comfy.utils
        import latent_preview

        samples = comfy.sample.fix_empty_latent_channels(
            model,
            latent_image["samples"],
            latent_image.get("downscale_ratio_spacial", None),
            latent_image.get("downscale_ratio_temporal", None),
        )
        noise = comfy.sample.prepare_noise(samples, int(seed), latent_image.get("batch_index", None))
        total_steps = max(1, int(sigmas.shape[-1]) - 1)
        callback = latent_preview.prepare_callback(model, total_steps)
        disable_pbar = not comfy.utils.PROGRESS_BAR_ENABLED
        out = comfy.samplers.sample(
            model,
            noise,
            positive,
            positive,
            1.0,
            model.load_device,
            sampler,
            sigmas,
            model.model_options,
            latent_image=samples,
            denoise_mask=latent_image.get("noise_mask"),
            callback=callback,
            disable_pbar=disable_pbar,
            seed=int(seed),
        )
        output = latent_image.copy()
        output["samples"] = out.to(
            device=comfy.model_management.intermediate_device(),
            dtype=comfy.model_management.intermediate_dtype(),
        )
        return io.NodeOutput(output)


class MiniMaxH3FiniteSegmentSampler(io.ComfyNode):
    """Expand a finite plan into a standard acyclic sampling graph."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3FiniteSegmentSampler",
            display_name="MiniMax H3 Finite Segment Sampler",
            category="MiniMax H3/Long Video",
            description=(
                "Expand a finite plan into a standard acyclic sampling graph. The sampler, scheduler, "
                "steps, denoise and seed are built into this node; the model / clip / VAE loaders are "
                "built in too (dropdowns), so no loader nodes are required. An external sampler/sigmas "
                "link or an external model/clip/vae link still wins for old workflows."
            ),
            enable_expand=True,
            inputs=[
                io.Model.Input("model", optional=True,
                               tooltip="可选：外部 MODEL。连接后优先于下面的「模型文件」控件（兼容旧工作流）。"),
                io.Clip.Input("clip", optional=True,
                              tooltip="可选：外部 CLIP。连接后优先于下面的「文本编码器」控件（兼容旧工作流）。"),
                io.Vae.Input("vae", optional=True,
                             tooltip="可选：外部视频 VAE。连接后优先于下面的「视频 VAE」控件（兼容旧工作流）。"),
                io.Vae.Input("audio_vae", optional=True,
                             tooltip="可选：外部音频 VAE。连接后优先于下面的「音频 VAE」控件（兼容旧工作流）。"),
                FiniteSegmentPlan.Input("finite_plan", display_name="Finite Segment Plan"),
                io.Combo.Input(
                    "unet_name", display_name="模型文件",
                    options=_builtin_unet_names(), default=_default_unet_name(),
                    tooltip="扩散模型文件（等价于 UNETLoader）。外部 model 连线优先。",
                ),
                io.String.Input(
                    "lora_stack", display_name="LoRA 加载链", default="", multiline=True,
                    tooltip="UNET 之后可选数量 LoRA（JSON 数组，含 name/strength/mode/enabled）；等价于在 UNET 后串接多个 LoraLoader 节点。",
                ),
                io.Combo.Input(
                    "clip_name", display_name="文本编码器",
                    options=_builtin_clip_names(), default=_default_clip_name(),
                    tooltip="文本编码器文件（等价于 CLIPLoader，H3 用 minimax 类型）。外部 clip 连线优先。",
                ),
                io.Combo.Input(
                    "video_vae_name", display_name="视频 VAE",
                    options=_builtin_vae_names(), default=_default_video_vae_name(),
                    tooltip="视频 VAE 文件（等价于 VAELoader）。外部 vae 连线优先。",
                ),
                io.Combo.Input(
                    "audio_vae_name", display_name="音频 VAE",
                    options=_builtin_vae_names(), default=_default_audio_vae_name(),
                    tooltip="音频 VAE 文件（等价于 VAELoader）。外部 audio_vae 连线优先。",
                ),
                io.Combo.Input(
                    "sampler_name", display_name="采样器",
                    options=list(_comfy_sampler_names()), default="euler",
                    tooltip="采样算法（等价于 KSamplerSelect）。euler 是 H3 的默认采样器。",
                ),
                io.Combo.Input(
                    "scheduler", display_name="调度器",
                    options=list(_comfy_scheduler_names()), default="simple",
                    tooltip="噪声调度曲线（等价于 BasicScheduler）。simple 是 H3 的默认调度器。",
                ),
                io.Int.Input("steps", display_name="采样步数", default=8, min=1, max=10000,
                             tooltip="总采样步数（等价于 BasicScheduler 的 steps）。"),
                io.Float.Input("denoise", display_name="去噪强度", default=1.0, min=0.0, max=1.0, step=0.01,
                               tooltip="去噪比例 1.0=全量去噪；<1.0 为 img2img 式部分去噪（等价于 BasicScheduler 的 denoise）。"),
                io.Sampler.Input("sampler", optional=True,
                                 tooltip="可选：外部 KSamplerSelect 对象。连接后优先于上面的「采样器」控件（兼容旧工作流）。"),
                io.Sigmas.Input("sigmas", optional=True,
                                tooltip="可选：外部 sigmas 调度。连接后优先于上面的「调度器/步数/去噪」控件（兼容旧工作流）。"),
                io.Int.Input("seed", default=0, min=0, max=0xFFFFFFFFFFFFFFFF, control_after_generate=True),
                io.Boolean.Input("continue_audio_latent", display_name="Continue Audio Latent", default=True),
                io.Combo.Input("ref_image_size", options=["match", "max"], default="match"),
                io.Boolean.Input("live_preview", display_name="低清实时预览", default=True),
                io.Int.Input("live_preview_every", display_name="预览间隔(步)", default=2, min=1, max=1000),
                io.Combo.Input(
                    "segment_cleanup", display_name="段间显存清理",
                    options=["auto", "off", "light", "full"], default="auto",
                    tooltip=(
                        "auto=跟随环境变量H3_SEGMENT_CLEANUP(默认light); "
                        "off=不清理; light=gc+清缓存+重置aimdo水位; "
                        "full=再卸载所有模型(显存最省,每段多耗几秒)。显存不足导致二采卡死时试试full。"
                    ),
                ),
            ],
            outputs=[
                io.Latent.Output(display_name="Last Sampled Latent"),
                io.Image.Output(display_name="Merged Frames"),
                io.Audio.Output(display_name="Merged Audio"),
                io.String.Output(display_name="Sampling Status"),
            ],
        )

    @classmethod
    def execute(
        cls, model=None, clip=None, vae=None, audio_vae=None, finite_plan=None,
        unet_name="", lora_stack="", clip_name="", video_vae_name="", audio_vae_name="",
        sampler_name="euler", scheduler="simple", steps=8, denoise=1.0,
        sampler=None, sigmas=None, seed=0,
        continue_audio_latent=True, ref_image_size="match",
        live_preview=True, live_preview_every=2, segment_cleanup="auto",
    ):
        finite = _require_finite_plan(finite_plan)
        # Resolve the model stack. An externally connected model/clip/vae link
        # wins (old workflows); otherwise load from the built-in dropdowns so
        # the loaders live inside the director node.
        if model is None:
            model = load_builtin_unet(unet_name)
        if clip is None:
            clip = load_builtin_clip(clip_name)
        if vae is None:
            vae = load_builtin_vae(video_vae_name)
        if audio_vae is None:
            audio_vae = load_builtin_vae(audio_vae_name)
        # LoRA chain right after UNETLoader (or external model), before sampling.
        model = apply_builtin_loras(model, lora_stack)
        # Resolve the sampling stack. An externally connected sampler/sigmas link
        # wins (old workflows); otherwise build them from the built-in controls so
        # the whole sampling stack lives inside the director node.
        if sampler is None:
            sampler = build_builtin_sampler(sampler_name)
        if sigmas is None:
            sigmas = build_builtin_sigmas(model, scheduler, steps, denoise)
        # Reset per-run fallback state so shape assignment / caches don't leak
        # across sampling runs.
        _reset_segment_cache_indexes()
        # Current run resolution, used to reject caches written at another size.
        _source_plan = finite.get("source_plan") or {}
        target_width = int(_source_plan.get("width") or 0)
        target_height = int(_source_plan.get("height") or 0)
        graph = GraphBuilder()
        previous_latent = None
        previous_images = None
        merged_images = None
        merged_audio = None
        last_sampled = None
        overlap = int(finite["overlap_frames"])
        locked_audio = _finite_locked_audio_asset(finite)
        muted_video_audio = _finite_video_audio_muted(finite)
        fixed_audio = locked_audio is not None or muted_video_audio
        soft_audio = bool(continue_audio_latent) and not fixed_audio
        steps = drift_control_step_count(sigmas)
        if steps < 1:
            raise ValueError(
                "Drift-Control AV requires a sigma schedule with at least one sampling step"
            )
        second_pass = bool(finite.get("second_pass"))
        engine_force = resolve_engine_force(finite)
        # ComfyUI-only model acceleration stack. Tela/auto runs keep the raw
        # model so the Tela eligibility gate stays clean.
        sampling_model = wrap_model_with_comfy_accelerators(
            graph, model, engine_force, steps, id_prefix="accel",
        )
        selflift_settings = (
            {
                **_selflift_settings(
                    steps,
                    finite.get("second_pass_model", ""),
                    finite.get("second_pass_high_steps"),
                ),
                **_engine_force_settings(finite),
            }
            if second_pass else None
        )
        run_flags = _segment_run_flags(finite)
        # 导出方式（AIMixer 导演台 exportMode 语义移植）：
        #   "all"（全部导出）  = 只采样勾选段；未勾选段用磁盘缓存填充，成片是完整时间线。
        #   "segments"（分段导出）= 只采样勾选段；未勾选段直接跳过（不读缓存、不进成片）。
        export_mode = str(finite.get("export_mode") or "all").lower()
        segments_export = export_mode == "segments"
        # AIMixer 导演台（AIMixer/ComfyUI_MiniMaxH3_Director）的「选择运行」语义：
        #   只重新采样勾选段；未勾选段用磁盘段缓存（或源视频透传）填充，成片仍是
        #   完整时间线。段间衔接优先用本轮刚采出的 latent，取不到就从磁盘按段号
        #   读上一段缓存——所以单独重跑某段、或换会话后，前后分段依然能连起来。
        # 勾选段一律重新采样并把结果落盘（内容哈希 + 按段号两份）。
        selective = not all(run_flags)
        if selective:
            active_indices = [i for i, flag in enumerate(run_flags) if flag]
            if not active_indices:
                raise ValueError("选择运行：没有勾选任何段，请至少勾选一段后重试。")
        else:
            active_indices = list(range(int(finite["segment_count"])))
        selected_set = set(active_indices)
        skipped_indices = [i + 1 for i, flag in enumerate(run_flags) if not flag]
        # 本轮真实重新采样的段（用于报告与磁盘填充判断）。
        resampled_indices: set[int] = set()
        # AIMixer语义：未勾选且当前分辨率无可用缓存的段会被跳过（不进成片、
        # 不重采样、不报错、不让整轮失败）。composed_indices 记录真正进入成片
        # 的原始段号，其在列表中的位置即成片拼接序号，用于裁头/续接判断。
        skipped_numbers: list[int] = []
        composed_indices: list[int] = []
        target_spatial = (
            (int(target_height) // 16, int(target_width) // 16)
            if target_width > 0 and target_height > 0 else None
        )
        for index in range(int(finite["segment_count"])):
            number = index + 1
            prompt = finite["prompts"][index]
            overlap = int(finite.get("segment_overlaps", [overlap] * finite["segment_count"])[index])
            segment_label = f"Segment {number}"
            cache_key = _segment_cache_key(
                finite, index, seed, continue_audio_latent, ref_image_size,
                model, sampler, sigmas,
            )
            # AIMixer 导演台（AIMixer）「选择运行」完整语义（照其决策架构移植，
            # 非简单 copy 某个函数）：见 executor_core.py 1798-1945 行——
            #   勾选段        → 重采样（never force-sample unselected segments）；
            #   未勾选+有缓存  → 磁盘缓存填充（精确→stale→源视频透传）；
            #   未勾选+无缓存  → 跳过该段（skip the slot, do NOT fail the run），
            #                    成片只由实际参与的段拼接，可短于完整时间线。
            # 构图式架构下「跳过」= 工期不为该段建任何节点，其 latent/images/
            # audio 都不进入拼接链；后续段用「成片拼接序号」裁头与续接。
            is_selected = index in selected_set
            has_cache = False
            if not is_selected:
                # 分段导出（segments）：未勾选段一律跳过，不读缓存。
                # 全部导出（all）：未勾选段从磁盘缓存填充。
                if segments_export:
                    skipped_numbers.append(number)
                    continue
                _plan_lengths = finite.get("segment_lengths") or []
                _expected_frames = (
                    int(_plan_lengths[index])
                    if index < len(_plan_lengths) else None
                )
                has_cache = _segment_has_usable_cache(
                    index, cache_key, target_spatial, _expected_frames,
                )
                if not has_cache:
                    skipped_numbers.append(number)
                    # 醒目警告（AIMixer skipped_no_cache 语义）：逐段高亮打印，
                    # 避免一行普通 print 被 seeder/进度日志淹没而看不出空跑。
                    print(
                        f"\n[H3跳过警告] ⚠ Segment {number}/{finite['segment_count']}："
                        f"未勾选且当前分辨率/时长无可用缓存 → 本段被跳过，不进成片。\n"
                        f"    （时间线改过段长时，旧时长缓存会被拒绝；见上方 [H3缓存跳过] 提示。）\n"
                        f"    处置：① 勾选本段后重跑；或 ② 先全选跑一次让缓存落盘。\n",
                        flush=True,
                    )
                    _push_info(
                        "跳段警告",
                        f"Segment {number}/{finite['segment_count']} 未勾选且无可用缓存 → 本段被跳过，不进成片",
                    )
                    continue
            # 成片拼接序号：跳过的段不占位置，确保剩余段首尾相接、裁头/续接正确。
            compose_index = len(composed_indices)
            composed_indices.append(index)
            if is_selected:
                resampled_indices.add(index)
                segment_plan = _finite_plan_for_segment(finite, number)
                encoder = graph.node(
                    "MiniMaxH3TimelineEncoder", id=f"encode_{number}",
                    clip=clip, vae=vae, audio_vae=audio_vae,
                    plan=segment_plan,
                    prompt=prompt, ref_image_size=ref_image_size,
                )
                continuation_inputs = {
                    "positive": encoder.out(0), "target_latent": encoder.out(1),
                    # 用「成片拼接序号」而非原始段号：跳过的段不占位置，成片首段
                    # (compose_index==0) 独立起播，其后各段用上一个成片段的尾帧续接。
                    # 若某勾选段的前一个成片段被跳过、无 previous_latent，则退化为
                    # 独立起播（AIMixer遇到透传/无缓存前段时也跳过段间引导）。
                    "iteration": compose_index, "overlap_frames": overlap,
                    "continue_audio_latent": bool(continue_audio_latent) and not fixed_audio,
                    "model": sampling_model, "sigmas": sigmas,
                }
                if compose_index > 0 and previous_latent is not None and overlap > 0:
                    continuation_inputs["previous_latent"] = previous_latent
                    if overlap == 1:
                        continuation_inputs.update(previous_images=previous_images, vae=vae, audio_vae=audio_vae)
                continuation = graph.node(
                    "MiniMaxH3FiniteLatentContinuation", id=f"continue_{number}",
                    **continuation_inputs,
                )
                sampling_latent = continuation.out(1)
                if fixed_audio:
                    source_audio = graph.node(
                        "MiniMaxH3LockedAudioSlice" if locked_audio is not None else "MiniMaxH3SilentAudioSlice",
                        id=(f"locked_audio_slice_{number}" if locked_audio is not None else f"silent_audio_slice_{number}"),
                        plan=segment_plan,
                    )
                    encoded_audio = graph.node(
                        "VAEEncodeAudio", id=f"fixed_audio_encode_{number}",
                        audio=source_audio.out(0), vae=audio_vae,
                    )
                    sampling_latent = graph.node(
                        "MiniMaxH3LockAudioLatent", id=f"fixed_audio_latent_{number}",
                        target_latent=sampling_latent, audio_latent=encoded_audio.out(0),
                    ).out(0)
                # 段进度上报（AIMixer同款）：串进采样链，ComfyUI 执行到此处即代表
                # 本段即将开始生成——控制台打印进度 + WebSocket 点亮时间线 GEN N。
                # 放在采样之前而非之后，采样耗时期间 GEN N 会持续亮起，直到下一段。
                # engine 给出构图期的引擎预判，运行时真正的引擎由采样节点再广播纠正。
                progress_engine = (
                    "comfyui" if not engine_allows_tela(engine_force)
                    else ("tela" if (second_pass or can_use_tela_single_stage(model, sampler, sigmas))
                          else "comfyui")
                )
                progress = graph.node(
                    "MiniMaxH3SegmentProgress", id=f"progress_{number}",
                    latent=sampling_latent,
                    segment=number, segment_total=int(finite["segment_count"]),
                    phase="sample", segment_label=segment_label,
                    engine=progress_engine,
                )
                sampling_latent = progress.out(0)
                if second_pass:
                    # 低清实时预览开关：关闭时传 segment=0，采样器完全不解码/不推送，
                    # 把 TAEHV + WebP 的开销降为 0；开启时按 live_preview_every 间隔推送。
                    # 默认每 2 步一张（前 6 步共 3 张），视觉几乎无感但开销减半。
                    preview_segment = number if bool(live_preview) else 0
                    sampled = graph.node(
                        "MiniMaxH3TimelineSelfLiftSampler", id=f"sample_{number}",
                        model=continuation.out(3), positive=continuation.out(0),
                        negative=continuation.out(0), vae=vae,
                        latent_image=sampling_latent, sampler=sampler, sigmas=sigmas,
                        seed=int(seed), cfg=1.0, **selflift_settings,
                        live_preview_segment=preview_segment,
                        live_preview_total=int(finite["segment_count"]),
                        live_preview_every=max(1, int(live_preview_every)),
                        stage_segment=number, stage_total=int(finite["segment_count"]),
                    )
                elif engine_allows_tela(engine_force) and can_use_tela_single_stage(model, sampler, sigmas):
                    sampled = graph.node(
                        "MiniMaxH3InternalSampler", id=f"sample_{number}",
                        model=continuation.out(3), positive=continuation.out(0),
                        latent_image=sampling_latent, sampler=sampler, sigmas=sigmas,
                        seed=int(seed), stage_segment=number,
                        stage_total=int(finite["segment_count"]),
                        live_preview_segment=(number if bool(live_preview) else 0),
                        live_preview_total=int(finite["segment_count"]),
                        live_preview_every=max(1, int(live_preview_every)),
                    )
                else:
                    noise = graph.node("RandomNoise", id=f"noise_{number}", noise_seed=int(seed))
                    guider = graph.node(
                        "BasicGuider", id=f"guider_{number}", model=continuation.out(3),
                        conditioning=continuation.out(0),
                    )
                    sampled = graph.node(
                        "SamplerCustomAdvanced", id=f"sample_{number}", noise=noise.out(0),
                        guider=guider.out(0), sampler=sampler, sigmas=sigmas,
                        latent_image=sampling_latent,
                    )
                cached = graph.node(
                    "MiniMaxH3SegmentLatentCacheSave", id=f"cache_save_{number}",
                    latent=sampled.out(0), cache_key=cache_key, segment_label=segment_label,
                    segment_index=index,
                )
                sampled_latent = cached.out(0)
            else:
                # 未勾选段：优先从按段号缓存填充（seg_XXXX.pt）；若不存在，
                # 回退到内容哈希缓存——文件名就是本段 plan/prompt/seed/model
                # 的确定性 sha256，与上次完整运行时写入的文件名完全一致。
                # cache_key 在上面的循环开头已经按相同参数算好了。
                # segment_lengths_json 用于时间维形状回退（视频帧→latent帧换算）。
                cached = graph.node(
                    "MiniMaxH3SegmentIndexCacheLoad", id=f"cache_load_{number}",
                    segment_index=index, segment_label=segment_label,
                    cache_key=cache_key,
                    segment_lengths_json=json.dumps(
                        finite.get("segment_lengths") or []
                    ),
                    target_width=target_width, target_height=target_height,
                )
                sampled_latent = cached.out(0)
                # 缓存填充段也上报进度（phase=cache），让日志与时间线 GEN N
                # 如实反映「跑到哪段」——即使该段未重采样、直接复用磁盘缓存。
                progress = graph.node(
                    "MiniMaxH3SegmentProgress", id=f"progress_{number}",
                    latent=sampled_latent,
                    segment=number, segment_total=int(finite["segment_count"]),
                    phase="cache", segment_label=segment_label,
                )
                sampled_latent = progress.out(0)
            decoded_images = graph.node(
                "VAEDecode", id=f"decode_video_{number}", samples=sampled_latent, vae=vae,
            )
            # 生成过程低清预览（AIMixer同款）：本段画面刚解码出来即抽帧编码成
            # animated WebP 推给前端，复用时间线导演台的「低清视频监看」面板
            # 显示正在生成的段。纯透传，不改变画面链；预览失败不影响成片。
            images = graph.node(
                "MiniMaxH3SegmentPreviewPush", id=f"preview_push_{number}",
                images=decoded_images.out(0),
                segment=number, segment_total=int(finite["segment_count"]),
            )
            # 音频恢复（AIMixer同款）：勾选段与未勾选段都用同一个音频恢复节点——
            # 从本段 AV latent（刚采样的 或 磁盘缓存的）解出真实音轨，统一采样率/
            # 声道，并按本段贡献的帧数 pad/trim 到精确帧长。这样：
            #   ① 未勾选段不再静音填充，之前跑过的段落音频得以保留；
            #   ② 每段音频帧长与画面严格对齐，长视频不再逐段累积音画漂移。
            # 锁定/静音音轨在循环后统一由 master 替换，不受此处影响。
            # 裁头/帧数用 compose_index（成片拼接序号）判断，与画面 finalize
            # 完全一致：跳段后的新首段不裁头，避免音画错位。
            seg_len = int((finite.get("segment_lengths") or [0] * finite["segment_count"])[index])
            audio_trim = 0 if compose_index == 0 or overlap == 0 else _valid_guide_frames(overlap)
            audio_output = max(1, seg_len - audio_trim)
            audio = graph.node(
                "MiniMaxH3SegmentAudioRestore", id=f"restore_audio_{number}",
                samples=sampled_latent, audio_vae=audio_vae,
                trim_frames=audio_trim,
                output_frames=audio_output,
                target_sample_rate=44100,
            )
            finalize_inputs = {}
            if merged_images is not None:
                finalize_inputs["accumulated_images"] = merged_images
            finalized = graph.node(
                "MiniMaxH3FiniteSegmentFinalize", id=f"finalize_{number}",
                sampled_latent=sampled_latent, images=images.out(0), audio=audio.out(0),
                # 用成片拼接序号：成片首段不裁头，其后各段裁 overlap 头，
                # 跳过的段不占位置。音频头已在 AudioRestore 中按同一帧数裁掉，
                # 故此处 trim_audio_head=False，避免二次裁剪导致音画错位。
                iteration=compose_index, overlap_frames=overlap,
                trim_audio_head=False,
                **finalize_inputs,
            )
            current_images, current_audio = finalized.out(1), finalized.out(2)
            if merged_images is None:
                merged_images, merged_audio = current_images, current_audio
            else:
                # 每段音频已在 AudioRestore 内裁头并对齐到自身贡献帧数，
                # 直接顺序拼接即可；不再需要 AudioTrimTail 去裁上一段尾部
                # （那是旧的双裁头方案，正是音画错位的来源之一）。
                audio_join = graph.node(
                    "AudioConcat", id=f"join_audio_{number}",
                    audio1=merged_audio, audio2=current_audio, direction="after",
                )
                merged_images, merged_audio = current_images, audio_join.out(0)
            # Segment-boundary cleanup (AIMixer-style): insert a passthrough
            # node between this segment and the next so ComfyUI's topological
            # scheduler frees VRAM/RAM only after this segment is fully done.
            # The latent is passed through unchanged; ``any_input`` depends on
            # the finalized image so decode/finalize finish before cleaning.
            cleanup = graph.node(
                "MiniMaxH3SegmentVRAMCleanup", id=f"seg_cleanup_{number}",
                any_input=finalized.out(1), latent=sampled_latent,
                segment_label=segment_label, mode=segment_cleanup,
            )
            previous_latent = cleanup.out(0)
            previous_images = images.out(0)
            last_sampled = sampled_latent

        target_output_frames = int(finite.get("target_output_frames") or 0)
        had_skips = bool(skipped_numbers)
        # 全军覆没硬报错（AIMixer `if not output_chunks: raise` 语义）：
        # 所有段都被跳过 = 本轮没有任何段进入成片，merged_images 为 None。
        # 此前这种情况会静默产出一个空成片、日志只显示 0.01 秒完成，
        # 用户完全看不出「其实一段都没生成」。现在直接报错并给出处置指引。
        if not composed_indices:
            raise ValueError(
                f"[H3空跑] 本轮 {finite['segment_count']} 段全部被跳过，没有任何段可成片。"
                f"\n原因：所有段都未勾选（run=false），且段缓存目录为空"
                f"（{SEGMENT_CACHE_FOLDER}），未勾选段无缓存可填充。"
                f"\n处置：① 在素材规划台勾选至少一段后重跑；"
                f"② 或点「全选」跑一次完整时间线，让每段落盘 seg_XXXX.pt 缓存，"
                f"之后未勾选段即可从缓存填充。"
                f"\n当前状态：勾选段 {sorted(i + 1 for i in active_indices) or '无'}；"
                f"跳过段 {sorted(skipped_numbers)}。"
            )
        # AIMixer语义：无跳段时成片是完整时间线，output_trim / audio_master 照常
        # 把自动分段 padding 裁回源时长。一旦有段被跳过，成片由「参与段」拼接、
        # 合法地短于完整时间线：此时若仍按完整帧数裁剪会因帧数不足而报错，
        # 若仍用锁定/静音 master 会生成比画面更长的音轨。故跳段时跳过这两步，
        # 保留逐段拼接的 merged_images / merged_audio（帧数天然对齐，等价于
        # AIMixer「skipped 段从 merge 中省略」的行为）。
        if target_output_frames > 0 and not had_skips:
            output_trim = graph.node(
                "MiniMaxH3FiniteOutputTrim", id="trim_auto_segment_output",
                images=merged_images, audio=merged_audio,
                output_frames=target_output_frames,
            )
            merged_images, merged_audio = output_trim.out(0), output_trim.out(1)

        if not had_skips:
            if locked_audio is not None:
                merged_audio = graph.node(
                    "MiniMaxH3LockedAudioMaster", id="locked_audio_master",
                    finite_plan=finite,
                ).out(0)
            elif muted_video_audio:
                merged_audio = graph.node(
                    "MiniMaxH3SilentAudioMaster", id="silent_audio_master",
                    finite_plan=finite,
                ).out(0)

        locked_video_soundtrack = bool(
            locked_audio is not None
            and locked_audio.get("lockKind") == "timeline_video_audio"
        )
        mode_status = (
            "the reference-video soundtrack is encoded into every segment with a zero audio denoise mask, and the final output uses its exact edited timeline waveform"
            if locked_video_soundtrack else
            "the source soundtrack is encoded into every segment with a zero audio denoise mask, and the final output uses the original continuous waveform"
            if locked_audio is not None else
            "reference-video audio is disabled, so every segment uses a zero-denoise silent audio latent and the final output is silent"
            if muted_video_audio else
            f"Drift-Control AV {overlap}-frame mask adapted to {steps} sampling steps; overlap audio uses an 8-tick Soft AV half-cosine release"
            if continue_audio_latent
            else f"Drift-Control AV {overlap}-frame mask adapted to {steps} sampling steps; audio is independently generated"
        )
        status = (
            f"Expanded and sampled {finite['segment_count']} segments; actual overlap {overlap} frames; "
            f"all segments use seed {int(seed)}; {mode_status}; "
            f"audio latent {'is locked to the source' if locked_audio is not None else ('is fixed to silence' if muted_video_audio else ('continues' if continue_audio_latent else 'does not continue'))}."
        )
        if finite.get("mode") == "timeline_segments":
            status = (
                f"Sampled {finite['segment_count']} timeline windows; lengths={finite['segment_lengths']}; "
                f"seam overlaps={finite['segment_overlaps']}. Zero-overlap seams are generated "
                "independently without previous-segment guidance or frame removal."
            )
            if locked_audio is not None:
                status += (
                    " The reference-video soundtrack" if locked_video_soundtrack
                    else " The uploaded locked soundtrack"
                )
                status += (
                    " is encoded into every segment with a zero audio denoise mask; "
                    "final audio is the original continuous waveform."
                )
            elif muted_video_audio:
                status += (
                    " Video source audio is disabled, so every segment uses a "
                    "zero-denoise silent audio latent and final output is silent."
                )
        if second_pass:
            status += (
                f" Two-stage sampling ran on every segment: {selflift_settings['transition_step']} "
                f"low-resolution step(s), {steps - selflift_settings['transition_step']} "
                "full-resolution step(s); segment 2+ reuses both the preceding native "
                "low-resolution tail for the low stage and the preceding final "
                "high-resolution tail as the masked high-stage opening anchor."
            )
        if target_output_frames > 0 and not had_skips:
            trim_tail_frames = int(finite.get("trim_tail_frames") or 0)
            status += (
                f" The final {trim_tail_frames} excess tail frames and matching "
                f"audio samples are removed; output is exactly the source-media "
                f"duration ({target_output_frames} frames)."
            )
        if segments_export:
            # 分段导出模式报告
            checked_numbers = [i + 1 for i in active_indices]
            print(
                f"[H3分段导出] 导出方式=分段导出；"
                f"勾选段 {checked_numbers} 已采样；"
                f"参与成片 {len(composed_indices)}/{finite['segment_count']} 段。"
                f"\n    未勾选段不读缓存、不进成片（与「全部导出」不同）。"
            )
            status += (
                f" Segments export mode: only checked segments {checked_numbers} "
                f"are sampled and composed into the output "
                f"({len(composed_indices)}/{finite['segment_count']} segments); "
                f"unchecked segments are skipped entirely (no cache fill)."
            )
        elif selective:
            checked_numbers = [i + 1 for i in active_indices]
            resampled_numbers = sorted(i + 1 for i in resampled_indices)
            fill_numbers = sorted(
                i + 1 for i in composed_indices if i not in resampled_indices
            )
            status += (
                f" Selective run (AIMixer segments semantics): only checked segments "
                f"{checked_numbers} are re-sampled (never force-sample unselected segments); "
                f"segments {fill_numbers} are filled from resolution-matched disk cache. "
            )
            if had_skips:
                status += (
                    f"Segments {sorted(skipped_numbers)} were skipped (no cache at the current "
                    f"resolution, not sampled, omitted from the output) — the run did NOT fail; "
                    f"the output is the stitched timeline of participating segments only "
                    f"({len(composed_indices)}/{finite['segment_count']} segments)."
                )
            else:
                status += (
                    f"The output is the complete timeline "
                    f"({finite['segment_count']} segments, {target_output_frames or 'N/A'} frames)."
                )
            print(
                f"[H3选择运行] 勾选重采样段 {checked_numbers}；"
                f"缓存填充段 {fill_numbers}；"
                f"无缓存跳过段 {sorted(skipped_numbers) if had_skips else []}；"
                f"参与成片 {len(composed_indices)}/{finite['segment_count']} 段"
                f"（{'AIMixer跳过语义，成片省略跳段' if had_skips else '完整时间线'}）。"
            )
            _push_info(
                "选择运行",
                f"勾选重采样段 {checked_numbers}；缓存填充段 {fill_numbers}；"
                f"无缓存跳过段 {sorted(skipped_numbers) if had_skips else []}；"
                f"参与成片 {len(composed_indices)}/{finite['segment_count']} 段",
            )
            if had_skips:
                # 汇总报告（AIMixer skipped_no_cache 汇总语义）：把本轮所有被
                # 跳过的段号集中列出并附处置指引，避免逐段警告被日志冲散后
                # 用户仍不知道「成片短了、少了哪几段」。
                print(
                    f"\n[H3汇总] ⚠ 本轮跳过段 {sorted(skipped_numbers)}"
                    f"（共 {len(skipped_numbers)}/{finite['segment_count']} 段未进成片）。\n"
                    f"    成片只由参与段 {sorted(composed_indices)} 拼接"
                    f"（{len(composed_indices)}/{finite['segment_count']} 段），短于完整时间线。\n"
                    f"    处置：勾选这些段重跑，或先全选跑一次补上缓存。\n",
                    flush=True,
                )
                _push_info(
                    "汇总",
                    f"本轮跳过段 {sorted(skipped_numbers)}"
                    f"（共 {len(skipped_numbers)}/{finite['segment_count']} 段未进成片）；"
                    f"成片只由参与段 {sorted(composed_indices)} 拼接",
                )
        # 整轮完成进度：串在最终成片链之后（any_input 依赖最终图像/音频），
        # pass-through last_sampled 作为输出之一，确保该节点在全部段完成后执行，
        # 让前端清除 GEN N 高亮并把日志标记为完成。
        finish_progress = graph.node(
            "MiniMaxH3SegmentProgress", id="progress_finish",
            latent=last_sampled, any_input=merged_images,
            segment=int(finite["segment_count"]),
            segment_total=int(finite["segment_count"]),
            phase="finish", segment_label="",
        )
        return io.NodeOutput(
            finish_progress.out(0), merged_images, merged_audio, status, expand=graph.finalize()
        )
