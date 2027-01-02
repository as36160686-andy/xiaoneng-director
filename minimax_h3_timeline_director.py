"""Backend for the MiniMax H3 xiaoneng_director node.

The UI stores an edit decision list (EDL) in ``timeline_data``.  At queue time
this module resolves the current generation selection into H3 references and
native ``MiniMaxH3AddGuide`` keyframe guides:

* only the portions overlapping the generated range become reference videos;
* those same overlapping portions may become fixed guide clips;
* a gap between two clips uses native first/last single-frame guides;
* standalone image and audio assets are forwarded as references.
"""

from __future__ import annotations

import asyncio
import copy as _copy
import datetime as _dt
import gc
import hashlib
import importlib
import inspect
import json
import logging
import math
import os
import re
import subprocess
import sys
import time
import uuid
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable

import av
import numpy as np
import torch
from aiohttp import web
from PIL import Image, ImageOps

import folder_paths
import node_helpers
from comfy.cli_args import args as comfy_cli_args
from comfy_api.input_impl import VideoFromFile
from comfy_api.input import VideoInput
from comfy_api.latest import InputImpl, Types, io
from comfy_api.latest import ui as _api_ui
from comfy_api.latest._input_impl.video_types import conformed_frame_indices
from comfy_execution.graph_utils import GraphBuilder
from comfy_extras import nodes_minimax_h3 as h3_nodes
from comfy_extras.nodes_video import CreateVideo, SaveVideo
from server import PromptServer

from director_physical_delete import UnsafeDeletePath, delete_file

# Direct English feed authored by xiaoneng-duanju skill; no post-compile.


log = logging.getLogger("xiaoneng_director")
FPS = 24.0
MAX_REF_IMAGES = 30
MAX_REF_VIDEOS = 3
MAX_REF_AUDIOS = 20
MAX_REF_VIDEO_SECONDS = 15.0
MIN_REF_VIDEO_SECONDS = 5.0 / FPS
UPLOAD_SUBDIR = "minimax_h3_timeline_director"
PREVIEW_SUBDIR = f"{UPLOAD_SUBDIR}/preview_proxies"
PREVIEW_MAX_WIDTH = 480
PREVIEW_MAX_HEIGHT = 270
PREVIEW_FPS = 12
MAX_HTTP_MEDIA_BYTES = 512 * 1024 * 1024
MAX_HTTP_MEDIA_SECONDS = 30 * 60.0
MAX_PREVIEW_SOURCE_SECONDS = 15 * 60.0
MAX_HTTP_MEDIA_DIMENSION = 16384
MAX_HTTP_MEDIA_PIXELS = 8192 * 8192
MAX_PREVIEW_CACHE_BYTES = 2 * 1024 * 1024 * 1024
MAX_PREVIEW_CACHE_FILES = 256
MEDIA_INFO_CONCURRENCY = 2
PREVIEW_CONCURRENCY = 1
MEDIA_EXTENSIONS = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"},
    "audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma"},
    "video": {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"},
}
_MEDIA_INFO_SEMAPHORE = asyncio.Semaphore(MEDIA_INFO_CONCURRENCY)
_PREVIEW_SEMAPHORE = asyncio.Semaphore(PREVIEW_CONCURRENCY)

TimelinePlan = io.Custom("MINIMAX_H3_TIMELINE_PLAN")


class TrimmedTimelineVideo(VideoInput):
    """A standard VIDEO that cannot leak its untrimmed source to consumers.

    MiniMax-H3 Prompt Rewriter Omni intentionally reaches into a plain
    ``VideoFromFile`` to sample the original path quickly.  That optimization
    bypasses ``start_time`` and ``duration``.  This wrapper exposes only the
    standard ``VideoInput`` surface, so Omni falls back to ``save_to`` and sees
    exactly the same trimmed interval later encoded as ``ref_video_N``.
    """

    def __init__(self, path: str, start_time: float, duration: float):
        self._path = str(path)
        self._start_time = max(0.0, float(start_time))
        self._duration = max(0.0, float(duration))
        self._delegate = VideoFromFile(
            self._path, start_time=self._start_time, duration=self._duration
        )

    def get_components(self):
        return self._delegate.get_components()

    def save_to(self, path, format=None, codec=None, metadata=None, bit_depth=None, crf=None, color_space=None):
        kwargs = {
            "metadata": metadata,
            "bit_depth": bit_depth,
            "crf": crf,
            "color_space": color_space,
        }
        if format is not None:
            kwargs["format"] = format
        if codec is not None:
            kwargs["codec"] = codec
        return self._delegate.save_to(path, **kwargs)

    def as_trimmed(self, start_time=None, duration=None, strict_duration=False):
        relative_start = max(0.0, float(start_time or 0.0))
        if relative_start >= self._duration:
            return None
        available = self._duration - relative_start
        requested = available if duration is None or float(duration) <= 0 else float(duration)
        if strict_duration and requested > available:
            return None
        return TrimmedTimelineVideo(
            self._path, self._start_time + relative_start, min(requested, available)
        )

    def get_active_trim_window(self) -> tuple[float, float]:
        return self._start_time, self._duration

    def get_dimensions(self):
        return self._delegate.get_dimensions()

    def get_bit_depth(self):
        return self._delegate.get_bit_depth()

    def get_color_space(self):
        return self._delegate.get_color_space()

    def get_duration(self):
        return self._duration

    def get_frame_count(self):
        return self._delegate.get_frame_count()

    def get_frame_rate(self):
        return self._delegate.get_frame_rate()

    def get_container_format(self):
        return self._delegate.get_container_format()


def _upload_root() -> Path:
    root = Path(folder_paths.get_input_directory()).resolve() / UPLOAD_SUBDIR
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_name(value: str) -> str:
    name = Path(str(value or "media")).name
    stem = re.sub(r"[^\w.()\-\u4e00-\u9fff]+", "_", name, flags=re.UNICODE)
    return (stem or "media")[:180]


def _safe_input_path(relative_name: str) -> Path:
    root = Path(folder_paths.get_input_directory()).resolve()
    candidate = (root / str(relative_name or "").replace("/", os.sep)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Media path is outside ComfyUI input directory") from exc
    if not candidate.is_file():
        raise FileNotFoundError(f"Reference media not found: {relative_name}")
    return candidate


def _safe_uploaded_path(relative_name: str, kind: str | None = None) -> Path:
    """Resolve a browser-facing media path inside this plugin's upload area.

    Node execution intentionally continues to accept existing files anywhere
    below ComfyUI's input directory.  HTTP helpers are narrower: a remote
    caller may only inspect files uploaded through this plugin's fixed
    subfolder, and may never feed a generated preview back into the helpers.
    """

    candidate = _safe_input_path(relative_name)
    upload_root = _upload_root()
    try:
        relative = candidate.relative_to(upload_root)
    except ValueError as exc:
        raise ValueError("Media is not in the xiaoneng_director upload folder") from exc
    if len(relative.parts) != 1:
        raise ValueError("Only direct uploads can be inspected or previewed")
    if kind is not None and kind not in MEDIA_EXTENSIONS:
        raise ValueError("Unsupported media type")
    if kind and candidate.suffix.lower() not in MEDIA_EXTENSIONS[kind]:
        raise ValueError(f"File extension is not supported for {kind} media")
    return candidate


def _relative_input(path: Path) -> str:
    root = Path(folder_paths.get_input_directory()).resolve()
    return path.resolve().relative_to(root).as_posix()


def _preview_root() -> Path:
    root = Path(folder_paths.get_input_directory()).resolve() / Path(PREVIEW_SUBDIR)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _validate_http_media_file(path: Path) -> None:
    size = path.stat().st_size
    if size <= 0:
        raise ValueError("Media file is empty")
    if size > MAX_HTTP_MEDIA_BYTES:
        raise ValueError("Media file exceeds the 512 MiB safety limit")


def _validate_http_media_info(
    info: dict[str, Any], kind: str, *, max_duration: float = MAX_HTTP_MEDIA_SECONDS
) -> None:
    duration = max(0.0, _float(info.get("duration")))
    width = max(0, int(_float(info.get("width"))))
    height = max(0, int(_float(info.get("height"))))
    if kind in {"audio", "video"} and duration <= 0:
        raise ValueError("Media duration could not be determined safely")
    if duration > max_duration:
        raise ValueError(f"Media duration exceeds the {int(max_duration // 60)} minute safety limit")
    if width > MAX_HTTP_MEDIA_DIMENSION or height > MAX_HTTP_MEDIA_DIMENSION:
        raise ValueError("Media dimensions exceed the safety limit")
    if width and height and width * height > MAX_HTTP_MEDIA_PIXELS:
        raise ValueError("Media pixel count exceeds the safety limit")
    if kind == "video" and not info.get("hasVideo"):
        raise ValueError("Uploaded file does not contain a video track")
    if kind == "audio" and not info.get("hasAudio"):
        raise ValueError("Uploaded file does not contain an audio track")


def _uploaded_media_info(path: Path, kind: str) -> dict[str, Any]:
    """Validate one official ComfyUI upload and return bounded UI metadata."""

    _validate_http_media_file(path)
    if kind == "image":
        with Image.open(path) as image:
            width, height = image.size
            info = {
                "filename": _relative_input(path),
                "name": path.name,
                "duration": 0.0,
                "width": int(width),
                "height": int(height),
                "fps": 0.0,
                "hasVideo": False,
                "hasAudio": False,
                "peaks": [],
            }
            _validate_http_media_info(info, kind)
            image.verify()
        return info

    info = _media_info(path, include_peaks=False)
    _validate_http_media_info(info, kind)
    if info["hasAudio"]:
        info["peaks"] = _audio_peaks(path)
    return info


def _prune_preview_cache(keep: Path) -> None:
    """Bound the disk used by generated monitoring proxies."""

    files = sorted(
        (item for item in _preview_root().glob("*.mp4") if item.is_file()),
        key=lambda item: item.stat().st_mtime_ns,
        reverse=True,
    )
    total = sum(item.stat().st_size for item in files)
    for index, item in enumerate(files):
        if item == keep:
            continue
        if index < MAX_PREVIEW_CACHE_FILES and total <= MAX_PREVIEW_CACHE_BYTES:
            continue
        size = item.stat().st_size
        item.unlink(missing_ok=True)
        total = max(0, total - size)


def _ensure_preview_proxy(source: Path) -> str:
    """Create a cached, silent low-resolution MP4 for timeline monitoring."""

    _validate_http_media_file(source)
    source_info = _media_info(source, include_peaks=False)
    _validate_http_media_info(source_info, "video", max_duration=MAX_PREVIEW_SOURCE_SECONDS)

    stat = source.stat()
    fingerprint = hashlib.sha1(
        f"{source.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|v1".encode("utf-8")
    ).hexdigest()[:16]
    destination = _preview_root() / f"{_safe_name(source.stem)[:80]}_{fingerprint}.mp4"
    if destination.is_file() and destination.stat().st_size > 1024:
        return _relative_input(destination)

    try:
        import imageio_ffmpeg

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError("ComfyUI environment does not provide ffmpeg for low-resolution preview") from exc

    temporary = destination.with_name(f".{destination.stem}_{uuid.uuid4().hex}.tmp.mp4")
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
        "-map", "0:v:0", "-an", "-vf",
        (
            f"fps={PREVIEW_FPS},scale={PREVIEW_MAX_WIDTH}:{PREVIEW_MAX_HEIGHT}:"
            "force_original_aspect_ratio=decrease:force_divisible_by=2"
        ),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temporary),
    ]
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, check=False,
            creationflags=creation_flags, timeout=180,
        )
        if completed.returncode != 0 or not temporary.is_file():
            detail = (completed.stderr or completed.stdout or "unknown ffmpeg error").strip()[-1200:]
            raise RuntimeError(f"Low-resolution preview creation failed: {detail}")
        os.replace(temporary, destination)
        _prune_preview_cache(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return _relative_input(destination)


def _float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def _media_info(path: Path, include_peaks: bool = True) -> dict[str, Any]:
    info: dict[str, Any] = {
        "filename": _relative_input(path),
        "name": path.name,
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "hasVideo": False,
        "hasAudio": False,
        "peaks": [],
    }
    with av.open(str(path)) as container:
        if container.duration is not None:
            info["duration"] = max(0.0, float(container.duration / av.time_base))
        if container.streams.video:
            stream = container.streams.video[0]
            info.update(
                hasVideo=True,
                width=int(stream.width or stream.codec_context.width or 0),
                height=int(stream.height or stream.codec_context.height or 0),
                fps=float(stream.average_rate or stream.guessed_rate or 0),
            )
            if not info["duration"] and stream.duration is not None and stream.time_base:
                info["duration"] = float(stream.duration * stream.time_base)
        if container.streams.audio:
            info["hasAudio"] = True
            stream = container.streams.audio[0]
            if not info["duration"] and stream.duration is not None and stream.time_base:
                info["duration"] = float(stream.duration * stream.time_base)
    if include_peaks and info["hasAudio"]:
        try:
            info["peaks"] = _audio_peaks(path)
        except Exception as exc:
            log.debug("Waveform extraction failed for %s: %s", path, exc)
    return info


def _decode_audio(path: Path, start: float = 0.0, duration: float | None = None) -> dict[str, Any] | None:
    """Decode an audio interval to ComfyUI AUDIO at 44.1 kHz.

    Seeking starts slightly early so compressed sources do not lose samples at
    a keyframe/packet boundary.  The decoded waveform is then sliced using the
    first decoded timestamp.
    """

    target_rate = 44100
    start = max(0.0, float(start))
    end = None if duration is None else start + max(0.0, float(duration))
    chunks: list[np.ndarray] = []
    first_time: float | None = None
    with av.open(str(path)) as container:
        if not container.streams.audio:
            return None
        stream = container.streams.audio[0]
        seek_to = max(0.0, start - 1.0)
        if seek_to > 0:
            container.seek(int(seek_to * av.time_base), backward=True)
        layout = "stereo" if getattr(stream.codec_context, "channels", 1) > 1 else "mono"
        resampler = av.AudioResampler(format="fltp", layout=layout, rate=target_rate)
        stop_after = None if end is None else end + 1.0
        for frame in container.decode(stream):
            frame_time = float(frame.time) if frame.time is not None else seek_to
            if first_time is None:
                first_time = frame_time
            if stop_after is not None and frame_time > stop_after:
                break
            converted = resampler.resample(frame)
            if not isinstance(converted, list):
                converted = [converted]
            for out in converted:
                arr = out.to_ndarray()
                if arr.ndim == 1:
                    arr = arr[None, :]
                chunks.append(arr.astype(np.float32, copy=False))
        flushed = resampler.resample(None)
        if not isinstance(flushed, list):
            flushed = [flushed] if flushed is not None else []
        for out in flushed:
            arr = out.to_ndarray()
            if arr.ndim == 1:
                arr = arr[None, :]
            chunks.append(arr.astype(np.float32, copy=False))
    if not chunks:
        return None
    waveform = np.concatenate(chunks, axis=1)
    decoded_start = max(0.0, first_time or 0.0)
    begin = max(0, int(round((start - decoded_start) * target_rate)))
    finish = waveform.shape[1] if end is None else min(
        waveform.shape[1], int(round((end - decoded_start) * target_rate))
    )
    if finish <= begin:
        return None
    tensor = torch.from_numpy(np.ascontiguousarray(waveform[:, begin:finish])).unsqueeze(0)
    return {"waveform": tensor, "sample_rate": target_rate}


def _audio_mode(asset: dict[str, Any]) -> str:
    """Normalize persisted audio-card behavior without breaking older workflows."""

    return "locked" if str(asset.get("audioMode") or "").lower() == "locked" else "reference"


def _locked_audio_assets(timeline: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        asset for asset in timeline.get("audios", [])
        if isinstance(asset, dict) and asset.get("file") and _audio_mode(asset) == "locked"
    ]


def _empty_audio(sample_rate: int = 44100) -> dict[str, Any]:
    return {"waveform": torch.zeros((1, 1, 1), dtype=torch.float32), "sample_rate": sample_rate}


def _audio_channels(waveform: torch.Tensor, channels: int) -> torch.Tensor:
    """Normalize ComfyUI [B,C,T] audio to a common channel count."""

    waveform = waveform[:1].to(dtype=torch.float32, device="cpu")
    current = waveform.shape[1]
    if current == channels:
        return waveform
    if current == 1:
        return waveform.repeat(1, channels, 1)
    if channels == 1:
        return waveform.mean(dim=1, keepdim=True)
    if current > channels:
        return waveform[:, :channels]
    return torch.cat([waveform, waveform[:, -1:].repeat(1, channels - current, 1)], dim=1)


def _timeline_video_audio(timeline: dict[str, Any], sample_rate: int = 44100) -> dict[str, Any]:
    """Mix every edited video soundtrack at its timeline position, including gaps."""

    decoded: list[tuple[int, torch.Tensor]] = []
    channels = 1
    timeline_samples = 0
    clips = [c for c in timeline.get("videoClips", []) if isinstance(c, dict) and c.get("file")]
    for clip in sorted(clips, key=lambda item: _float(item.get("start"))):
        start = max(0.0, _float(clip.get("start")))
        duration = max(0.0, _float(clip.get("duration")))
        timeline_samples = max(timeline_samples, int(round((start + duration) * sample_rate)))
        if not clip.get("hasAudio", True) or duration <= 0:
            continue
        audio = _decode_audio(
            _safe_input_path(str(clip["file"])), max(0.0, _float(clip.get("trimStart"))), duration
        )
        if audio is None:
            continue
        waveform = audio["waveform"]
        channels = max(channels, int(waveform.shape[1]))
        decoded.append((int(round(start * sample_rate)), waveform))
    if not decoded:
        return {
            "waveform": torch.zeros((1, 1, max(1, timeline_samples)), dtype=torch.float32),
            "sample_rate": sample_rate,
        }
    mixed = torch.zeros((1, channels, max(1, timeline_samples)), dtype=torch.float32)
    for offset, waveform in decoded:
        normalized = _audio_channels(waveform, channels)
        available = max(0, mixed.shape[-1] - offset)
        count = min(available, normalized.shape[-1])
        if count:
            mixed[..., offset : offset + count] += normalized[..., :count]
    return {"waveform": mixed.clamp_(-1.0, 1.0), "sample_rate": sample_rate}


def _standalone_audio_track(timeline: dict[str, Any], sample_rate: int = 44100) -> dict[str, Any]:
    """Concatenate independent reference audios in their visible upload order."""

    waveforms: list[torch.Tensor] = []
    channels = 1
    for asset in timeline.get("audios", []):
        if not isinstance(asset, dict) or not asset.get("file"):
            continue
        duration = _float(asset.get("duration")) or None
        audio = _decode_audio(
            _safe_input_path(str(asset["file"])), max(0.0, _float(asset.get("trimStart"))), duration
        )
        if audio is None:
            continue
        waveform = audio["waveform"]
        channels = max(channels, int(waveform.shape[1]))
        waveforms.append(waveform)
    if not waveforms:
        return _empty_audio(sample_rate)
    merged = torch.cat([_audio_channels(waveform, channels) for waveform in waveforms], dim=-1)
    return {"waveform": merged, "sample_rate": sample_rate}


def _audio_peaks(path: Path, count: int = 180) -> list[float]:
    """Build a fixed-size waveform preview without retaining the full soundtrack."""

    preview_rate = 8000
    peaks = np.zeros(count, dtype=np.float32)
    with av.open(str(path)) as container:
        if not container.streams.audio:
            return []
        stream = container.streams.audio[0]
        duration = float(container.duration / av.time_base) if container.duration else 0.0
        if not duration and stream.duration is not None and stream.time_base:
            duration = float(stream.duration * stream.time_base)
        # Unknown-duration streams are rare for uploaded files.  Give them a
        # conservative ten-minute preview span while keeping memory constant.
        total_samples = max(count, int(math.ceil(max(duration, 600.0 if not duration else duration) * preview_rate)))
        bin_size = max(1, int(math.ceil(total_samples / count)))
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=preview_rate)
        position = 0

        def consume(array: np.ndarray) -> None:
            nonlocal position
            values = np.abs(array.reshape(-1).astype(np.float32, copy=False))
            offset = 0
            while offset < values.size:
                bucket = min(count - 1, position // bin_size)
                take = min(values.size - offset, bin_size - (position % bin_size))
                if take > 0:
                    peaks[bucket] = max(peaks[bucket], float(values[offset : offset + take].max(initial=0.0)))
                position += take
                offset += take

        for frame in container.decode(stream):
            converted = resampler.resample(frame)
            if not isinstance(converted, list):
                converted = [converted]
            for out in converted:
                consume(out.to_ndarray())
        flushed = resampler.resample(None)
        if not isinstance(flushed, list):
            flushed = [flushed] if flushed is not None else []
        for out in flushed:
            consume(out.to_ndarray())
    return [float(value) for value in np.clip(peaks, 0.0, 1.0)]


def _target_size(width: Any = None, height: Any = None) -> tuple[int, int] | None:
    """Validate a generation canvas size used to bound decoded reference media."""

    target_width, target_height = int(_float(width)), int(_float(height))
    if target_width < 1 or target_height < 1:
        return None
    return target_width, target_height


def _fit_image(image: Image.Image, size: tuple[int, int], *, video: bool = False) -> Image.Image:
    """Aspect-fill a reference into the generation canvas without distortion."""

    method = Image.Resampling.BILINEAR if video else Image.Resampling.LANCZOS
    return ImageOps.fit(image.convert("RGB"), size, method=method, centering=(0.5, 0.5))


def _decode_video(
    path: Path,
    start: float,
    duration: float,
    fps: float = FPS,
    target_width: Any = None,
    target_height: Any = None,
) -> torch.Tensor | None:
    start = max(0.0, float(start))
    duration = max(0.0, float(duration))
    if duration <= 0:
        return None
    target_count = max(1, int(round(duration * fps)))
    target_times = [start + i / fps for i in range(target_count)]
    decoded: list[tuple[float, np.ndarray]] = []
    target_size = _target_size(target_width, target_height)
    with av.open(str(path)) as container:
        if not container.streams.video:
            return None
        stream = container.streams.video[0]
        seek_to = max(0.0, start - 1.0)
        if stream.time_base:
            container.seek(int(seek_to / float(stream.time_base)), stream=stream, backward=True)
        else:
            container.seek(int(seek_to * av.time_base), backward=True)
        limit = start + duration + 1.0 / fps
        fallback_time = seek_to
        source_fps = float(stream.average_rate or stream.guessed_rate or fps)
        for index, frame in enumerate(container.decode(stream)):
            timestamp = float(frame.time) if frame.time is not None else fallback_time + index / source_fps
            if timestamp < start - 1.0 / fps:
                continue
            if timestamp > limit:
                break
            if target_size:
                # Resize each decoded frame immediately.  This is deliberately
                # done before frames are retained, so a 4K/8K source never
                # accumulates a full-resolution reference tensor in RAM/VRAM.
                array = np.asarray(_fit_image(frame.to_image(), target_size, video=True), dtype=np.uint8)
            else:
                array = frame.to_ndarray(format="rgb24")
            decoded.append((timestamp, np.ascontiguousarray(array)))
    if not decoded:
        return None
    frames: list[np.ndarray] = []
    cursor = 0
    for target in target_times:
        while cursor + 1 < len(decoded) and abs(decoded[cursor + 1][0] - target) <= abs(decoded[cursor][0] - target):
            cursor += 1
        frames.append(decoded[cursor][1])
    array = np.stack(frames).astype(np.float32) / 255.0
    return torch.from_numpy(array)


def _decode_frame(
    path: Path, second: float, target_width: Any = None, target_height: Any = None
) -> torch.Tensor | None:
    frames = _decode_video(
        path, max(0.0, second), 1.0 / FPS, FPS, target_width, target_height
    )
    return None if frames is None else frames[:1]


def _load_image(path: Path, target_width: Any = None, target_height: Any = None) -> torch.Tensor:
    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
        target_size = _target_size(target_width, target_height)
        if target_size:
            image = _fit_image(image, target_size)
        arr = np.asarray(image, dtype=np.float32) / 255.0
    return torch.from_numpy(np.ascontiguousarray(arr)).unsqueeze(0)


def _aligned_h3_length(seconds: float) -> int:
    """Return the nearest H3-valid 5 + 17*n frame count."""

    requested = max(5.0 / FPS, float(seconds)) * FPS
    n = max(0, round((requested - 5.0) / 17.0))
    return int(5 + 17 * n)


def _windows(start: float, duration: float, limit: float = MAX_REF_VIDEO_SECONDS) -> Iterable[tuple[float, float]]:
    remaining = max(0.0, duration)
    cursor = start
    while remaining >= MIN_REF_VIDEO_SECONDS:
        piece = min(limit, remaining)
        yield cursor, piece
        cursor += piece
        remaining -= piece


def _clip_end(clip: dict[str, Any]) -> float:
    return _float(clip.get("start")) + max(0.0, _float(clip.get("duration")))


def _source_time(clip: dict[str, Any], timeline_second: float) -> float:
    return max(0.0, _float(clip.get("trimStart")) + timeline_second - _float(clip.get("start")))


def _reference_mode(clip: dict[str, Any]) -> str:
    mode = str(clip.get("referenceMode") or "guide")
    return mode if mode in {"guide", "edit", "boundary"} else "guide"


def _reference_size(
    clip: dict[str, Any], fallback_width: Any, fallback_height: Any
) -> tuple[int, int]:
    """Resolve one clip's user-selected reference canvas on H3's 32px grid."""

    def dimension(key: str, fallback: Any) -> int:
        value = int(_float(clip.get(key)))
        if value < h3_nodes.CANVAS_MULTIPLE:
            value = max(h3_nodes.CANVAS_MULTIPLE, int(_float(fallback)))
        value = round(value / h3_nodes.CANVAS_MULTIPLE) * h3_nodes.CANVAS_MULTIPLE
        return max(h3_nodes.CANVAS_MULTIPLE, min(16384, value))

    return dimension("referenceWidth", fallback_width), dimension("referenceHeight", fallback_height)


def _video_reference_specs(
    timeline: dict[str, Any], target_width: Any = None, target_height: Any = None
) -> list[dict[str, Any]]:
    """Describe prompt-addressable videos without decoding their frames.

    This is shared by the material planner and the H3 encoder, so ``Video N``
    exposed to a prompt rewriter is guaranteed to be the same source interval
    later encoded as ``ref_video_N``.  A clip contributes only its intersection
    with the cyan generation selection; frames outside that intersection never
    enter prompt rewriting, reference encoding, or per-clip guides.
    """

    clips = [c for c in timeline.get("videoClips", []) if isinstance(c, dict) and c.get("file")]
    selection = timeline.get("selection") or {}
    selection_start = max(0.0, _float(selection.get("start")))
    selection_duration = max(MIN_REF_VIDEO_SECONDS, _float(selection.get("duration"), 5.0))
    selection_end = selection_start + selection_duration
    audio_enabled = timeline.get("videoAudioEnabled", True) is not False
    specs: list[dict[str, Any]] = []

    for clip in sorted(clips, key=lambda c: _float(c.get("start"))):
        clip_start, clip_end = _float(clip.get("start")), _clip_end(clip)
        overlap_start = max(selection_start, clip_start)
        overlap_end = min(selection_end, clip_end)
        if overlap_end - overlap_start <= 0:
            continue

        overlap_source_start = _source_time(clip, overlap_start)
        reference_width, reference_height = _reference_size(
            clip,
            target_width if target_width is not None else 1344,
            target_height if target_height is not None else 768,
        )
        for source_start, piece_duration in _windows(
            overlap_source_start, overlap_end - overlap_start
        ):
            timeline_piece_start = overlap_start + source_start - overlap_source_start
            specs.append({
                "file": str(clip["file"]),
                "name": str(clip.get("name") or Path(str(clip["file"])).name),
                "clip_id": clip.get("id"),
                "timeline_start": timeline_piece_start,
                "timeline_end": timeline_piece_start + piece_duration,
                "source_start": source_start,
                "duration": piece_duration,
                "has_audio": audio_enabled and clip.get("hasAudio", True) is not False,
                "reference_width": reference_width,
                "reference_height": reference_height,
            })
            if len(specs) >= MAX_REF_VIDEOS:
                return specs
    return specs


def _ordered_segment_assets(
    assets: list[Any], requested_ids: Any, limit: int
) -> list[dict[str, Any]]:
    """Return one segment's assets in its explicit drag order.

    Segment membership is stored by stable UI ids instead of list positions, so
    deleting or reordering the global upload library cannot silently point a
    segment at a different file.
    """

    by_id = {
        str(asset.get("id")): asset
        for asset in assets
        if isinstance(asset, dict) and asset.get("id") and asset.get("file")
    }
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for value in requested_ids if isinstance(requested_ids, list) else []:
        asset_id = str(value)
        asset = by_id.get(asset_id)
        if asset is not None and asset_id not in seen:
            ordered.append(asset)
            seen.add(asset_id)
            if len(ordered) >= limit:
                break
    return ordered


def _merge_indexed_segment_assets(
    common: Any, selected_ids: Any, limit: int, *, skip_locked_audio: bool = False
) -> list[Any]:
    """Merge a segment's material bin into the independent library.

    The independent library's visible upload order defines the common ordinal
    space addressed by ``<Picture N>`` / ``<Audio N>``.  Segment bins used to
    override those ordinals by array position; once segments began carrying
    only their own highlighted assets (e.g. ``[图3]`` for a dormitory shot),
    positional merging overwrote slot 0 and erased ``图1/林远`` from
    ``<Picture 1>`` of every later segment.  When an asset carries a board-wide
    number (``globalIndex`` or the project filename ``图N`` / ``音频N``), land
    it in the library slot with the same board-wide number instead; assets
    without a known number keep the legacy positional fallback.

    Locked audio never consumes an ``<Audio N>`` ordinal and must stay
    continuous across segments, so its slots are excluded from the merge when
    ``skip_locked_audio`` is set.
    """
    merged = list(common or [])[:limit]
    slots: list[int] = []
    slot_global: dict[int, int | None] = {}
    for slot, asset in enumerate(merged):
        if skip_locked_audio and isinstance(asset, dict) and _audio_mode(asset) == "locked":
            continue
        slots.append(slot)
        slot_global[slot] = _asset_global_index(asset)
    # Resolve ids from the full library: a segment bin may legally point at an
    # asset beyond the rendered slot limit and place it into an earlier slot.
    by_id: dict[str, Any] = {}
    for asset in (common or []):
        if skip_locked_audio and isinstance(asset, dict) and _audio_mode(asset) == "locked":
            continue
        if isinstance(asset, dict) and asset.get("id") is not None:
            by_id.setdefault(str(asset["id"]), asset)
    by_global: dict[int, int] = {}
    for slot in slots:
        global_index = slot_global.get(slot)
        if global_index is not None and global_index not in by_global:
            by_global[global_index] = slot
    used_slots: set[int] = set()
    raw_ids = selected_ids if isinstance(selected_ids, list) else []
    for segment_slot, raw_id in enumerate(raw_ids):
        if segment_slot >= len(slots) or segment_slot >= limit:
            break
        asset = by_id.get(str(raw_id))
        if asset is None:
            continue
        global_index = _asset_global_index(asset)
        target = by_global.get(global_index) if global_index is not None else None
        if target is None:
            target = slots[segment_slot]
        if target in used_slots:
            continue
        used_slots.add(target)
        merged[target] = asset
    return merged[:limit]


def _timeline_for_prompt_index(
    timeline: dict[str, Any], prompt_index: Any = None
) -> tuple[dict[str, Any], int | None, int]:
    """Select a segment's time window and merge its material bin by slot.

    With no connected prompt index, or with segment count zero, the unsegmented
    timeline is returned unchanged.  Once segmentation is enabled, the selected
    segment's time window is applied and its image/audio bins override the
    matching slots of the independent library (AIMixer ``merge_indexed_refs``
    semantics); all other slots keep the independent assets in upload order.
    """

    result = _copy.deepcopy(timeline)
    config = result.get("segmentConfig")
    if not isinstance(config, dict):
        config = {}
    raw_segment_count = int(_float(config.get("count"), 0))
    if raw_segment_count < 1:
        # Version 6 makes one GEN window the minimum.  Preserve old workflows
        # which stored count=0 by turning the visible selection into segment 1
        # and assigning the former unsegmented references to it.
        selection = result.get("selection") or {}
        duration = max(MIN_REF_VIDEO_SECONDS, _float(selection.get("duration"), 5.0))
        image_ids: list[str] = []
        for index, asset in enumerate(result.get("images", [])):
            if not isinstance(asset, dict) or not asset.get("file"):
                continue
            asset.setdefault("id", f"legacy-image-{index + 1}")
            image_ids.append(str(asset["id"]))
        audio_ids: list[str] = []
        for index, asset in enumerate(result.get("audios", [])):
            if not isinstance(asset, dict) or not asset.get("file"):
                continue
            asset.setdefault("id", f"legacy-audio-{index + 1}")
            audio_ids.append(str(asset["id"]))
        image_ids = image_ids[:MAX_REF_IMAGES]
        audio_ids = audio_ids[:MAX_REF_AUDIOS]
        config = {
            **config,
            "count": 1,
            "activeIndex": 0,
            "mode": "timeline",
            "segments": [{
                "startFrame": 0,
                "endFrame": _aligned_h3_length(duration),
                "images": image_ids,
                "audios": audio_ids,
                "prompt": "",
            }],
        }
        result["segmentConfig"] = config
    segment_count = max(1, int(_float(config.get("count"), 1)))
    if prompt_index is None:
        return result, None, segment_count

    selected_index = max(1, int(_float(prompt_index, 1)))
    segments = config.get("segments")
    if not isinstance(segments, list) or selected_index > segment_count:
        raise ValueError(
            f"Prompt index {selected_index} exceeds the planner's {segment_count} material segments; "
            "keep the iteration count, prompt segment count, and planner segment count identical."
        )
    while len(segments) < segment_count:
        segments.append({})
    selected = segments[selected_index - 1]
    if not isinstance(selected, dict):
        selected = {}

    # AIMixer merge_indexed_refs semantics: this segment's bins override the
    # matching slots of the independent library; every other slot keeps its
    # independent asset in upload order.  A segment with empty bins still uses
    # the whole library, and <Picture N>/<Audio N> stay stable for every slot
    # the segment did not override.  Locked audio stays in the list (it never
    # consumes an <Audio N> ordinal) and is handled downstream.
    result["images"] = _merge_indexed_segment_assets(
        result.get("images"), selected.get("images"), MAX_REF_IMAGES
    )
    result["audios"] = _merge_indexed_segment_assets(
        result.get("audios"), selected.get("audios"), MAX_REF_AUDIOS,
        skip_locked_audio=True,
    )
    if config.get("mode") == "timeline":
        start, end = int(selected.get("startFrame", 0)), int(selected.get("endFrame", 5))
        result["selection"] = {"start": start / FPS, "duration": (end - start) / FPS}
    return result, selected_index, segment_count


def _omit_silent_segment_ref_audio(timeline: dict[str, Any], selected_segment: Any) -> None:
    """A silent segment must not encode a standalone voice reference.

    H3's ref_audio branch can speak the sample's literal words (e.g. the TTS
    placeholder "我是旁白参考音频") even when the prompt has no <d> dialogue.
    Locked audio tracks are target AV content, not H3 voice references, so keep
    them untouched.
    """
    if selected_segment is None:
        return
    segments = (timeline.get("segmentConfig") or {}).get("segments") or []
    index = int(selected_segment) - 1
    if not (0 <= index < len(segments)) or not isinstance(segments[index], dict):
        return
    prompt = str(segments[index].get("prompt") or "")
    if "<d>" in prompt and "</d>" in prompt:
        return
    original = timeline.get("audios") or []
    kept = [a for a in original if isinstance(a, dict) and _audio_mode(a) == "locked"]
    if len(kept) != len(original):
        log.info(
            "Segment %d has no <d> dialogue; omitting standalone reference audio (locked tracks kept)",
            selected_segment,
        )
        timeline["audios"] = kept


def _create_timeline_plan(
    timeline_data: str, width: Any, height: Any, generation_seconds: Any,
    prompt_index: Any = None,
) -> dict[str, Any]:
    """Create the lightweight, serializable half of the split-node workflow."""

    timeline, selected_segment, segment_count = _timeline_for_prompt_index(
        _parse_timeline(timeline_data), prompt_index
    )
    if selected_segment is not None:
        _omit_silent_segment_ref_audio(timeline, selected_segment)
    target_width, target_height = int(width), int(height)
    seconds = max(MIN_REF_VIDEO_SECONDS, _float(generation_seconds, 5.0))
    if selected_segment is not None and timeline.get("segmentConfig", {}).get("mode") == "timeline":
        seconds = timeline["selection"]["duration"]
    selection = timeline.setdefault("selection", {})
    selection["start"] = max(0.0, _float(selection.get("start")))
    # The visible duration widget is authoritative.  Persisting it into the
    # plan also prevents a stale hidden timeline value from shifting guides.
    selection["duration"] = seconds
    return {
        "type": "MINIMAX_H3_TIMELINE_PLAN",
        "version": 1,
        "timeline": timeline,
        "width": target_width,
        "height": target_height,
        "generation_seconds": seconds,
        "length": _aligned_h3_length(seconds),
        "prompt_index": selected_segment,
        "segment_count": segment_count,
    }


def _require_timeline_plan(plan: Any) -> dict[str, Any]:
    if not isinstance(plan, dict) or plan.get("type") != "MINIMAX_H3_TIMELINE_PLAN":
        raise ValueError("Input is not a valid MiniMax H3 timeline material plan.")
    if not isinstance(plan.get("timeline"), dict):
        raise ValueError("The material plan has no timeline data.")
    return plan


def _preview_canvas(width: int, height: int, edge: int = 480) -> tuple[int, int]:
    width, height = max(1, int(width)), max(1, int(height))
    scale = min(1.0, edge / width, edge / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def _plan_prompt_media(plan: dict[str, Any]) -> tuple[list[Any], list[Any], list[Any], list[Any]]:
    """Materialize only the small media surfaces needed by prompt rewriters."""

    plan = _require_timeline_plan(plan)
    timeline = plan["timeline"]
    preview_width, preview_height = _preview_canvas(plan["width"], plan["height"])

    pictures: list[Any] = []
    for asset in timeline.get("images", []):
        if len(pictures) >= MAX_REF_IMAGES:
            break
        if isinstance(asset, dict) and asset.get("file"):
            pictures.append(_load_image(
                _safe_input_path(str(asset["file"])), preview_width, preview_height
            ))

    video_specs = _video_reference_specs(timeline)
    videos: list[Any] = [
        TrimmedTimelineVideo(
            str(_safe_input_path(spec["file"])),
            float(spec["source_start"]),
            float(spec["duration"]),
        )
        for spec in video_specs
    ]

    standalone_audios: list[Any] = []
    for asset in timeline.get("audios", []):
        if len(standalone_audios) >= MAX_REF_AUDIOS:
            break
        if not isinstance(asset, dict) or not asset.get("file"):
            continue
        if _audio_mode(asset) == "locked":
            continue
        audio = _decode_audio(
            _safe_input_path(str(asset["file"])),
            max(0.0, _float(asset.get("trimStart"))),
            _float(asset.get("duration")) or None,
        )
        if audio is not None:
            standalone_audios.append(audio)

    paired_audios: list[Any] = []
    for spec in video_specs:
        if not spec["has_audio"]:
            paired_audios.append(None)
            continue
        paired_audios.append(_decode_audio(
            _safe_input_path(spec["file"]), spec["source_start"], spec["duration"]
        ))

    return pictures, videos, standalone_audios, paired_audios


def _create_prompt_media_bundle(plan: dict[str, Any]) -> dict[str, Any]:
    """Package ordered heterogeneous media behind one compact ComfyUI socket."""

    plan = _require_timeline_plan(plan)
    pictures, videos, standalone_audios, paired_audios = _plan_prompt_media(plan)
    items: list[dict[str, Any]] = []
    for index, value in enumerate(pictures, 1):
        items.append({"kind": "image", "label": f"<Picture {index}>", "value": value})
    for index, value in enumerate(videos, 1):
        items.append({"kind": "video", "label": f"<Video {index}>", "value": value})

    audio_index = 0
    for value in standalone_audios:
        audio_index += 1
        items.append({"kind": "audio", "label": f"<Audio {audio_index}>", "value": value})
    for value in paired_audios:
        if value is None:
            continue
        audio_index += 1
        items.append({"kind": "audio", "label": f"<Audio {audio_index}>", "value": value})

    return {
        "type": "MINIMAX_H3_OMNI_MEDIA_BUNDLE",
        "version": 1,
        "items": items,
        "manifest": _reference_manifest(plan),
        "generation_seconds": float(plan["generation_seconds"]),
        "width": int(plan["width"]),
        "height": int(plan["height"]),
    }


def _require_prompt_media_bundle(bundle: Any) -> dict[str, Any]:
    if not isinstance(bundle, dict) or bundle.get("type") != "MINIMAX_H3_OMNI_MEDIA_BUNDLE":
        raise ValueError("Input is not a valid MiniMax H3 Omni media bundle.")
    items = bundle.get("items")
    if not isinstance(items, list):
        raise ValueError("The Omni media bundle has no ordered media list.")
    return bundle


def _reference_manifest(plan: dict[str, Any]) -> str:
    """Human-readable label map shared with prompt-writing nodes and agents."""

    plan = _require_timeline_plan(plan)
    timeline = plan["timeline"]
    lines = [
        "MiniMax H3 timeline material plan (label order exactly matches the H3 encoder)",
        f"Target: {plan['width']}x{plan['height']}, {plan['generation_seconds']:.3f}s, {plan['length']} frames",
    ]
    picture_index = 0
    for asset in timeline.get("images", []):
        if picture_index >= MAX_REF_IMAGES:
            break
        if isinstance(asset, dict) and asset.get("file"):
            picture_index += 1
            lines.append(f"<Picture {picture_index}> = {asset.get('name') or Path(str(asset['file'])).name}")

    video_specs = _video_reference_specs(timeline)
    for index, spec in enumerate(video_specs, 1):
        end = spec["source_start"] + spec["duration"]
        lines.append(
            f"<Video {index}> = {spec['name']}, source {spec['source_start']:.3f}s–{end:.3f}s"
        )

    audio_index = 0
    for asset in timeline.get("audios", []):
        if audio_index >= MAX_REF_AUDIOS:
            break
        if (
            isinstance(asset, dict) and asset.get("file")
            and _audio_mode(asset) != "locked"
        ):
            audio_index += 1
            lines.append(f"<Audio {audio_index}> = standalone audio {asset.get('name') or Path(str(asset['file'])).name}")
    locked = _locked_audio_assets(timeline)
    if locked:
        lines.append(
            "Locked target soundtrack = "
            + ", ".join(str(asset.get("name") or Path(str(asset["file"])).name) for asset in locked)
            + " (not assigned an <Audio N> reference label)"
        )
    for video_index, spec in enumerate(video_specs, 1):
        if spec["has_audio"]:
            audio_index += 1
            lines.append(f"<Audio {audio_index}> = original audio paired with <Video {video_index}>")

    total_rewriter_media = picture_index + len(video_specs) + audio_index
    if total_rewriter_media > 12:
        lines.append(
            f"Note: there are {total_rewriter_media} media references; Prompt Rewriter Omni accepts at most 12. Keep only media required to understand this prompt."
        )

    if not video_specs:
        lines.append("There are no prompt-addressable Video references; fixed Guides and automatic boundary frames do not consume Picture/Video ordinals.")
    else:
        lines.append("Video ordinals run strictly left-to-right, and each Video contains only its overlap with the generation range.")
        lines.append("Fixed Guides reuse that overlap; automatic gap boundary frames do not consume Picture/Video ordinals.")
    return "\n".join(lines)


def _pick_gap_guides(clips: list[dict[str, Any]], selection_start: float, selection_end: float) -> list[tuple[dict[str, Any], float, int, str]]:
    """Choose still guides only when the selection is a true empty gap."""

    if not clips:
        return []
    epsilon = 1.0 / FPS
    ordered = sorted(clips, key=lambda clip: (_float(clip.get("start")), _clip_end(clip)))
    if any(min(selection_end, _clip_end(c)) - max(selection_start, _float(c.get("start"))) > epsilon for c in ordered):
        return []
    result: list[tuple[dict[str, Any], float, int, str]] = []
    left = [c for c in ordered if _clip_end(c) <= selection_start + epsilon]
    if left:
        clip = max(left, key=_clip_end)
        result.append((clip, max(_float(clip.get("start")), _clip_end(clip) - epsilon), 0, "gap-start"))
    right = [c for c in ordered if _float(c.get("start")) >= selection_end - epsilon]
    if right:
        clip = min(right, key=lambda c: _float(c.get("start")))
        # 不要同时打 gap-start(frame 0) 与 gap-end(frame -1) 两个单帧硬 guide：
        # 两端来自不同镜头/站位时会互相打架，在接缝处出现单帧融脸或错位画面。
        # 已有左端锚点时只保留左端，保证由前段潜变量自然延续。
        if not result:
            result.append((clip, _float(clip.get("start")), -1, "gap-end"))
    return result


def _valid_guide_frame_count(frame_count: int) -> int:
    """Mirror MiniMaxH3AddGuide's legal 1 or 17*k+5 frame rule."""

    frame_count = max(1, int(frame_count))
    if frame_count < 5:
        return 1
    return frame_count - ((frame_count - 5) % 17)


def _guide_frame_slices(frame_count: int) -> list[tuple[int, int]]:
    """Split every source frame into legal native guides without dropping tails."""

    result: list[tuple[int, int]] = []
    offset = 0
    remaining = max(0, int(frame_count))
    while remaining:
        count = _valid_guide_frame_count(remaining)
        result.append((offset, count))
        offset += count
        remaining -= count
    return result


def _parse_timeline(value: str) -> dict[str, Any]:
    try:
        data = json.loads(value or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"Timeline data is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Timeline data must be a JSON object")
    return data


# ---------------------------------------------------------------------------
# Resolution selector (port of the frontend js/resolution_selector.mjs).
#
# The director node keeps raw ``width``/``height`` inputs so API/graph callers
# keep working, but the frontend drives them from an aspect preset + a
# megapixel budget. When the timeline state carries a (non-custom) selection we
# recompute width/height here too, so a stale/edited width cannot override the
# user's chosen preset. Custom selections keep the explicit width/height.
# ---------------------------------------------------------------------------

_RESOLUTION_ASPECTS: tuple[tuple[str, int, int], ...] = (
    ("1:1 (方形)", 1, 1),
    ("2:3 (竖版照片)", 2, 3),
    ("3:2 (横版照片)", 3, 2),
    ("3:4 (竖版标准)", 3, 4),
    ("4:3 (标准)", 4, 3),
    ("9:16 (竖屏)", 9, 16),
    ("16:9 (宽屏)", 16, 9),
    ("21:9 (超宽)", 21, 9),
)
_DEFAULT_ASPECT_RATIO = "16:9 (宽屏)"
_CUSTOM_ASPECT_RATIO = "自定义"
_DEFAULT_MEGAPIXELS = 0.4
_MIN_MEGAPIXELS = 0.1
_MAX_MEGAPIXELS = 16.0
_MINIMAX_CANVAS_MULTIPLE = 32

_ASPECT_RATIO_ALIASES = {
    "1:1 (Square)": "1:1 (方形)",
    "2:3 (Portrait Photo)": "2:3 (竖版照片)",
    "3:2 (Photo)": "3:2 (横版照片)",
    "3:4 (Portrait Standard)": "3:4 (竖版标准)",
    "4:3 (Standard)": "4:3 (标准)",
    "9:16 (Portrait Widescreen)": "9:16 (竖屏)",
    "16:9 (Widescreen)": "16:9 (宽屏)",
    "21:9 (Ultrawide)": "21:9 (超宽)",
    "自定义 (Custom)": _CUSTOM_ASPECT_RATIO,
    "Custom": _CUSTOM_ASPECT_RATIO,
}


def _is_custom_aspect_ratio(value: Any) -> bool:
    v = str(value or "").strip()
    return v == _CUSTOM_ASPECT_RATIO or v == "Custom" or v == "自定义 (Custom)" or v.startswith("自定义")


def _normalize_aspect_ratio_label(value: Any) -> str:
    v = str(value or "").strip()
    if not v:
        return _DEFAULT_ASPECT_RATIO
    if v in _ASPECT_RATIO_ALIASES:
        return _ASPECT_RATIO_ALIASES[v]
    if any(label == v for label, _, _ in _RESOLUTION_ASPECTS):
        return v
    if _is_custom_aspect_ratio(v):
        return _CUSTOM_ASPECT_RATIO
    prefix = v.split(" ")[0]
    for label, _, _ in _RESOLUTION_ASPECTS:
        if label.startswith(f"{prefix} ") or label == prefix:
            return label
    return _DEFAULT_ASPECT_RATIO


def _clamp_megapixels(value: Any, fallback: float = _DEFAULT_MEGAPIXELS) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(n) or n <= 0:
        return fallback
    return min(_MAX_MEGAPIXELS, max(_MIN_MEGAPIXELS, n))


def _resolution_from_selector(aspect_ratio: Any, megapixels: Any) -> tuple[int, int] | None:
    """Mirror of the frontend ``resolutionFromSelector``: aspect + MP -> W/H."""
    if _is_custom_aspect_ratio(aspect_ratio):
        return None
    label = _normalize_aspect_ratio_label(aspect_ratio)
    row = next((r for r in _RESOLUTION_ASPECTS if r[0] == label), None)
    if row is None:
        row = next(r for r in _RESOLUTION_ASPECTS if r[0] == _DEFAULT_ASPECT_RATIO)
    _, w_ratio, h_ratio = row
    mp = _clamp_megapixels(megapixels)
    mult = _MINIMAX_CANVAS_MULTIPLE
    total_pixels = mp * 1024 * 1024
    scale = math.sqrt(total_pixels / (w_ratio * h_ratio))
    width = round((w_ratio * scale) / mult) * mult
    height = round((h_ratio * scale) / mult) * mult
    return int(width), int(height)


def _resolve_selection_size(timeline_data: Any, width: Any, height: Any) -> tuple[int, int]:
    """Resolve the effective canvas size from the timeline's resolution state.

    Returns the selector-derived size when a preset selection is present,
    otherwise the caller-provided width/height (custom mode / API callers).
    """
    try:
        timeline = _parse_timeline(timeline_data) if isinstance(timeline_data, str) else (timeline_data or {})
    except ValueError:
        timeline = {}
    resolution = timeline.get("resolution") if isinstance(timeline, dict) else None
    if not isinstance(resolution, dict):
        return int(width), int(height)
    aspect = resolution.get("aspectRatio")
    if _is_custom_aspect_ratio(aspect) or not aspect:
        return int(width), int(height)
    derived = _resolution_from_selector(aspect, resolution.get("megapixels", _DEFAULT_MEGAPIXELS))
    if derived is None:
        return int(width), int(height)
    return derived


def _build_references(
    timeline: dict[str, Any], target_width: Any = None, target_height: Any = None,
    target_length: int | None = None,
) -> tuple[dict[str, torch.Tensor], dict[str, torch.Tensor], dict[str, dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    clips = [c for c in timeline.get("videoClips", []) if isinstance(c, dict) and c.get("file")]
    selection = timeline.get("selection") or {}
    selection_start = max(0.0, _float(selection.get("start")))
    selection_duration = max(MIN_REF_VIDEO_SECONDS, _float(selection.get("duration"), 5.0))
    selection_end = selection_start + selection_duration
    target_length = int(target_length or _aligned_h3_length(selection_duration))

    ref_images: dict[str, torch.Tensor] = {}
    ref_videos: dict[str, torch.Tensor] = {}
    ref_video_audios: dict[str, dict[str, Any]] = {}
    ref_audios: dict[str, dict[str, Any]] = {}
    guides: list[dict[str, Any]] = []
    video_audio_enabled = timeline.get("videoAudioEnabled", True) is not False

    # User-uploaded bins own their visible ordinal space. Native guides are not
    # prompt-labelled Picture references and therefore never change ordinals.
    for asset in timeline.get("images", []):
        if len(ref_images) >= MAX_REF_IMAGES:
            break
        if not isinstance(asset, dict) or not asset.get("file"):
            continue
        ref_images[f"ref_image_{len(ref_images)}"] = _load_image(
            _safe_input_path(str(asset["file"])), target_width, target_height
        )

    # Decode the exact intervals advertised by the planning node.  Keeping this
    # as one shared plan guarantees Video/Audio ordinals cannot drift between
    # prompt rewriting and the final H3 encode.
    for spec in _video_reference_specs(timeline, target_width, target_height):
        reference_frames = _decode_video(
            _safe_input_path(spec["file"]), spec["source_start"], spec["duration"],
            FPS, spec.get("reference_width", target_width), spec.get("reference_height", target_height),
        )
        if reference_frames is None or reference_frames.shape[0] < 5:
            continue
        index = len(ref_videos)
        ref_videos[f"ref_video_{index}"] = reference_frames
        if video_audio_enabled and spec["has_audio"]:
            audio = _decode_audio(
                _safe_input_path(spec["file"]), spec["source_start"], spec["duration"]
            )
            if audio is not None:
                ref_video_audios[f"ref_video_audio_{index}"] = audio

    # A clip crossing the generated range is split deliberately: the overlap is
    # a hard guide at its target position; only the source context outside the
    # range is a prompt-addressable Video reference.
    for clip in sorted(clips, key=lambda c: _float(c.get("start"))):
        clip_start, clip_end = _float(clip.get("start")), _clip_end(clip)
        overlap_start = max(selection_start, _float(clip.get("start")))
        overlap_end = min(selection_end, clip_end)
        overlap_duration = overlap_end - overlap_start
        if overlap_duration <= 0:
            continue
        path = _safe_input_path(str(clip["file"]))
        mode = _reference_mode(clip)
        reference_width, reference_height = _reference_size(clip, target_width, target_height)

        if mode in {"edit", "boundary"}:
            if mode == "boundary":
                first_idx = max(0, round((overlap_start - selection_start) * FPS))
                last_idx = min(target_length - 1, max(first_idx, round((overlap_end - selection_start) * FPS) - 1))
                if abs(overlap_start - selection_start) <= 0.5 / FPS:
                    first_idx = 0
                if abs(overlap_end - selection_end) <= 0.5 / FPS:
                    last_idx = target_length - 1
                first_frame = _decode_frame(
                    path, _source_time(clip, overlap_start), reference_width, reference_height
                )
                if first_frame is not None:
                    guides.append({
                        "image": first_frame, "audio": None, "frame_idx": first_idx,
                        "kind": "boundary-start", "clip_id": clip.get("id"), "source_frames": 1,
                    })
                if last_idx != first_idx:
                    last_frame = _decode_frame(
                        path, _source_time(clip, max(overlap_start, overlap_end - 1.0 / FPS)),
                        reference_width, reference_height,
                    )
                    if last_frame is not None:
                        guides.append({
                            "image": last_frame, "audio": None, "frame_idx": last_idx,
                            "kind": "boundary-end", "clip_id": clip.get("id"), "source_frames": 1,
                        })
            continue

        total_frames = min(max(1, round(overlap_duration * FPS)), target_length)
        guide_start_frame = max(0, round((overlap_start - selection_start) * FPS))
        if abs(overlap_start - selection_start) <= 0.5 / FPS:
            guide_start_frame = 0
        elif abs(overlap_end - selection_end) <= 0.5 / FPS:
            guide_start_frame = max(0, target_length - total_frames)
        guide_start_frame = min(guide_start_frame, max(0, target_length - total_frames))

        # Decode long overlaps in bounded windows. This preserves the existing
        # resolution protection without ever materializing a 150-second tensor.
        decoded_frames = 0
        while decoded_frames < total_frames:
            requested_frames = min(
                round(MAX_REF_VIDEO_SECONDS * FPS), total_frames - decoded_frames
            )
            frames = _decode_video(
                path, _source_time(clip, overlap_start) + decoded_frames / FPS,
                requested_frames / FPS, FPS, reference_width, reference_height,
            )
            if frames is None or not frames.shape[0]:
                break
            chunk_frames = min(int(frames.shape[0]), requested_frames)
            frames = frames[:chunk_frames]
            for slice_offset, slice_count in _guide_frame_slices(chunk_frames):
                guide_audio = None
                if video_audio_enabled and clip.get("hasAudio", True):
                    guide_audio = _decode_audio(
                        path, _source_time(clip, overlap_start) + (decoded_frames + slice_offset) / FPS,
                        slice_count / FPS,
                    )
                guides.append({
                    "image": frames[slice_offset:slice_offset + slice_count],
                    "audio": guide_audio,
                    "frame_idx": guide_start_frame + decoded_frames + slice_offset,
                    "kind": "video", "clip_id": clip.get("id"),
                    "source_frames": slice_count,
                })
            decoded_frames += chunk_frames
            if chunk_frames < requested_frames:
                break

    # A true gap has no video reference. Its nearest visual context is anchored
    # as target first/last frames with the official Add Guide mechanism.
    for clip, timeline_second, frame_idx, kind in _pick_gap_guides(clips, selection_start, selection_end):
        reference_width, reference_height = _reference_size(clip, target_width, target_height)
        frame = _decode_frame(
            _safe_input_path(str(clip["file"])), _source_time(clip, timeline_second),
            reference_width, reference_height,
        )
        if frame is not None:
            guides.append({"image": frame, "audio": None, "frame_idx": 0 if frame_idx == 0 else target_length - 1, "kind": kind})

    for asset in timeline.get("audios", []):
        if len(ref_audios) >= MAX_REF_AUDIOS:
            break
        if not isinstance(asset, dict) or not asset.get("file"):
            continue
        # Locked soundtrack assets are target AV content, not prompt-addressable
        # H3 reference audio. Finite Segment Sampling injects their encoded slice
        # into the target audio stream and fixes its denoise mask to zero.
        if _audio_mode(asset) == "locked":
            continue
        start = max(0.0, _float(asset.get("trimStart")))
        duration = _float(asset.get("duration")) or None
        audio = _decode_audio(_safe_input_path(str(asset["file"])), start, duration)
        if audio is not None:
            ref_audios[f"ref_audio_{len(ref_audios)}"] = audio

    return ref_images, ref_videos, ref_video_audios, ref_audios, guides


def _apply_h3_guides(conditioning, latent, vae, audio_vae, guides: list[dict[str, Any]]):
    """Apply timeline guides through ComfyUI's native, versioned H3 node."""

    if not guides:
        return conditioning
    if not hasattr(h3_nodes, "MiniMaxH3AddGuide"):
        raise RuntimeError("This ComfyUI build has no MiniMaxH3AddGuide; update to a build containing PR #15439.")
    for guide in guides:
        conditioning = h3_nodes.MiniMaxH3AddGuide.execute(
            conditioning, latent, int(guide["frame_idx"]), vae=vae,
            audio_vae=audio_vae, image=guide.get("image"), audio=guide.get("audio"),
        )[0]
    return conditioning


def _execute_h3_independent_first(
    clip, vae, audio_vae, prompt: str, width: int, height: int, length: int,
    ref_image_size: str, ref_images: dict[str, torch.Tensor],
    ref_videos: dict[str, torch.Tensor], ref_video_audios: dict[str, dict[str, Any]],
    ref_audios: dict[str, dict[str, Any]],
) -> tuple[Any, Any]:
    """H3 Ref2VA with standalone Audio ordinals before paired video soundtracks.

    The official node presents video soundtracks before standalone audio.  The
    director intentionally presents independent audio first so the visible bin
    is stable as <Audio 1>, <Audio 2>, ... regardless of timeline video refs.
    """

    latent, frame_count = h3_nodes._empty_av_latent(width, height, length)
    ref_items: list[dict[str, Any]] = []
    ref_blocks: list[dict[str, Any]] = []

    # 参考图 VAE 编码 + 提示词文本编码是「点击运行 → 出现第一段进度」之间
    # 最长的一段静默耗时（实测约 30 秒）。这里逐步打印，避免用户以为卡死。
    # 注意：ComfyUI 的 root logger 停在 WARNING，info 会被静默丢弃，所以这里
    # 统一用 warning 级别输出（与 self_check.py 的做法一致）。
    # 2026-12-29: 同样的内容再以信息性事件（phase="info"）推给前端——控制台
    # 日志用户看不到，面板状态栏才能实时显示「正在编码参考图…」而不是静止。
    def _push_info(msg: str) -> None:
        try:
            from . import stage_state as _ss
            _ss.push_info("生成准备", msg)
        except Exception:
            pass

    image_refs = [img for img in (ref_images or {}).values() if img is not None]
    if image_refs:
        log.warning(
            "[xiaoneng_director] 正在编码 %d 张参考图（VAE）…", len(image_refs)
        )
        _push_info(f"正在编码 {len(image_refs)} 张参考图（VAE，目标 {width}×{height}）…")
    for index, image in enumerate((ref_images or {}).values(), start=1):
        if image is None:
            continue
        image_height, image_width = image.shape[1], image.shape[2]
        if ref_image_size == "match":
            scale = min(1.0, math.sqrt((width * height) / (image_width * image_height)))
        else:
            scale = min(1.0, h3_nodes.REF_IMAGE_SHORT_EDGE / min(image_width, image_height))
        target_width = max(
            h3_nodes.CANVAS_MULTIPLE,
            round(image_width * scale / h3_nodes.CANVAS_MULTIPLE) * h3_nodes.CANVAS_MULTIPLE,
        )
        target_height = max(
            h3_nodes.CANVAS_MULTIPLE,
            round(image_height * scale / h3_nodes.CANVAS_MULTIPLE) * h3_nodes.CANVAS_MULTIPLE,
        )
        resized = h3_nodes._resize(image[:1], target_width, target_height, "disabled")
        encoded = vae.encode(resized)
        ref_items.append({"type": "image", "data": resized})
        ref_blocks.append({
            "kind": "image", "latent_h": target_height // 16,
            "latent_w": target_width // 16, "latent": encoded,
        })
        log.warning(
            "[xiaoneng_director] 参考图 %d/%d 已编码为 %dx%d",
            index, len(image_refs), target_width, target_height,
        )
        _push_info(f"参考图 {index}/{len(image_refs)} 已编码为 {target_width}x{target_height}")

    # Standalone references own Audio 1..N.
    for audio in (ref_audios or {}).values():
        if audio is None:
            continue
        audio_latent, ref_audio_t = h3_nodes._encode_ref_audio(audio_vae, audio)
        ref_items.append({"type": "audio"})
        ref_blocks.append({"kind": "audio", "ref_audio_t": ref_audio_t, "audio_latent": audio_latent})

    ref_video_audios = ref_video_audios or {}
    for name, video_frames in (ref_videos or {}).items():
        if video_frames is None:
            continue
        soundtrack = ref_video_audios.get("ref_video_audio_" + name.rsplit("_", 1)[-1])
        video_height, video_width = video_frames.shape[1], video_frames.shape[2]
        canvas_width, canvas_height = h3_nodes.adapt_canvas(video_width, video_height)
        if video_width * video_height < canvas_width * canvas_height:
            canvas_width = max(
                h3_nodes.CANVAS_MULTIPLE,
                round(video_width / h3_nodes.CANVAS_MULTIPLE) * h3_nodes.CANVAS_MULTIPLE,
            )
            canvas_height = max(
                h3_nodes.CANVAS_MULTIPLE,
                round(video_height / h3_nodes.CANVAS_MULTIPLE) * h3_nodes.CANVAS_MULTIPLE,
            )
        frames = h3_nodes._resize(video_frames, canvas_width, canvas_height, "disabled")
        if frames.shape[0] > frame_count:
            frames = frames[:frame_count]
        frame_total = frames.shape[0]
        if frame_total < 5:
            raise ValueError("MiniMax H3 reference videos need at least 5 frames (~0.2s at 24 fps)")
        while frame_total % 17 != 5:
            frame_total -= 1
        frames = frames[:frame_total]
        video_latent = vae.encode(frames)
        audio_latent, ref_audio_t = (None, 0)
        if soundtrack is not None:
            audio_latent, ref_audio_t = h3_nodes._encode_ref_audio(audio_vae, soundtrack)
            ref_items.append({"type": "audio"})
        sample_indices = list(range(0, frames.shape[0], h3_nodes.FPS // 2))
        qwen_frames = frames[sample_indices]
        ref_items.append({
            "type": "video", "data": qwen_frames,
            "timestamps": [index / 2.0 for index in range(len(sample_indices))],
        })
        ref_blocks.append({
            "kind": "video_audio" if ref_audio_t else "video",
            "latent_t": video_latent.shape[2], "latent_h": canvas_height // 16,
            "latent_w": canvas_width // 16, "ref_audio_t": ref_audio_t,
            "latent": video_latent, "audio_latent": audio_latent,
        })

    _push_info("正在编码提示词（Qwen3-VL 文本编码）…")
    log.warning("[xiaoneng_director] 正在编码提示词（Qwen3-VL 文本编码）…")
    tokens = clip.tokenize(prompt, minimax_ref_items=ref_items)
    conditioning = clip.encode_from_tokens_scheduled(tokens)
    if ref_blocks:
        conditioning = node_helpers.conditioning_set_values(
            conditioning, {"minimax_refs": ref_blocks}
        )
    log.warning("[xiaoneng_director] 提示词与参考素材编码完成，开始采样")
    _push_info("提示词与参考素材编码完成，开始采样")
    return conditioning, latent


async def _acquire_http_slot(semaphore: asyncio.Semaphore) -> bool:
    try:
        await asyncio.wait_for(semaphore.acquire(), timeout=2.0)
        return True
    except asyncio.TimeoutError:
        return False


async def _request_json(request: web.Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except Exception as exc:
        raise ValueError("Request body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")
    return payload


@PromptServer.instance.routes.post("/minimax_h3_timeline/media_info")
async def media_info(request: web.Request) -> web.Response:
    acquired = False
    try:
        payload = await _request_json(request)
        kind = str(payload.get("kind") or "").lower()
        if kind not in MEDIA_EXTENSIONS:
            raise ValueError("Media type must be image, audio, or video")
        path = _safe_uploaded_path(str(payload.get("filename") or ""), kind)
        acquired = await _acquire_http_slot(_MEDIA_INFO_SEMAPHORE)
        if not acquired:
            return web.json_response({"error": "Media inspection is busy; try again shortly"}, status=429)
        info = await asyncio.get_running_loop().run_in_executor(
            None, _uploaded_media_info, path, kind
        )
        return web.json_response(info)
    except FileNotFoundError:
        return web.json_response({"error": "Uploaded media was not found"}, status=404)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except Exception:
        log.exception("Media inspection failed")
        return web.json_response({"error": "Cannot inspect the uploaded media"}, status=400)
    finally:
        if acquired:
            _MEDIA_INFO_SEMAPHORE.release()


@PromptServer.instance.routes.post("/minimax_h3_timeline/asset-delete")
async def asset_delete(request: web.Request) -> web.Response:
    """Physically remove uploaded reference assets from the plugin's input folder.

    Only direct uploads inside ``<input>/<UPLOAD_SUBDIR>`` are accepted; any
    traversal, symlink escape or handle lock is reported as an explicit failure
    instead of silently hiding the asset in the browser.
    """
    try:
        payload = await _request_json(request)
        raw_files = payload.get("files")
        if raw_files is None:
            single = str(payload.get("filename") or "")
            sub = str(payload.get("subfolder") or "").strip("/")
            raw_files = [f"{sub}/{single}" if sub else single] if single else []
        if not isinstance(raw_files, list) or not raw_files:
            return web.json_response({
                "ok": False, "error": "Request body must contain a non-empty files list",
            }, status=400)
        upload_root = _upload_root()
        deleted: list[str] = []
        failed: list[dict[str, str]] = []
        for item in raw_files:
            label = str(item or "")
            try:
                path = _safe_uploaded_path(label)
            except (ValueError, FileNotFoundError) as exc:
                failed.append({"file": label, "error": str(exc)})
                continue
            proxy: Path | None = None
            try:
                if path.suffix.lower() in MEDIA_EXTENSIONS["video"]:
                    stat = path.stat()
                    fingerprint = hashlib.sha1(
                        f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|v1".encode("utf-8")
                    ).hexdigest()[:16]
                    proxy = _preview_root() / f"{_safe_name(path.stem)[:80]}_{fingerprint}.mp4"
            except OSError:
                proxy = None
            try:
                outcome = delete_file(path, upload_root)
            except UnsafeDeletePath as exc:
                failed.append({"file": label, "error": str(exc)})
                continue
            if not outcome["ok"]:
                failed.append({"file": label, "error": outcome["error"] or "not found"})
            else:
                deleted.append(f"{UPLOAD_SUBDIR}/{path.name}")
            if proxy is not None and proxy.is_file():
                try:
                    proxy_outcome = delete_file(proxy, _preview_root())
                except UnsafeDeletePath as exc:
                    failed.append({"file": proxy.name, "error": str(exc)})
                    continue
                if not proxy_outcome["ok"]:
                    failed.append({"file": proxy.name, "error": proxy_outcome["error"] or "not found"})
        if failed:
            errors = [f"{entry['file']}: {entry['error']}" for entry in failed]
            return web.json_response({
                "ok": False,
                "deleted": deleted,
                "failed": failed,
                "errors": errors,
                "error": "; ".join(errors),
            }, status=500)
        return web.json_response({"ok": True, "deleted": deleted, "failed": [], "errors": []})
    except ValueError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)
    except Exception:
        log.exception("Asset delete failed")
        return web.json_response({"ok": False, "error": "Cannot delete the uploaded assets"}, status=500)


@PromptServer.instance.routes.post("/minimax_h3_timeline/preview_proxy")
async def preview_proxy(request: web.Request) -> web.Response:
    """Return (and lazily create) the cached low-resolution monitoring proxy."""

    acquired = False
    try:
        payload = await _request_json(request)
        path = _safe_uploaded_path(str(payload.get("filename") or ""), "video")
        acquired = await _acquire_http_slot(_PREVIEW_SEMAPHORE)
        if not acquired:
            return web.json_response({"error": "Preview generation is busy; try again shortly"}, status=429)
        proxy = await asyncio.get_running_loop().run_in_executor(None, _ensure_preview_proxy, path)
        return web.json_response({
            "proxy": proxy,
            "width": PREVIEW_MAX_WIDTH,
            "height": PREVIEW_MAX_HEIGHT,
            "fps": PREVIEW_FPS,
        })
    except FileNotFoundError:
        return web.json_response({"error": "Uploaded video was not found"}, status=404)
    except ValueError as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except Exception:
        log.exception("Preview proxy failed")
        return web.json_response({"error": "Cannot create the preview video"}, status=400)
    finally:
        if acquired:
            _PREVIEW_SEMAPHORE.release()


_H3_PROMPT_REFERENCE_RE = re.compile(r"<\s*(picture|audio)\s+(\d+)\s*>", re.IGNORECASE)


def _asset_global_index(asset: Any) -> int | None:
    """Return the board-wide asset number for a timeline asset.

    Asset-slots imports record ``globalIndex`` explicitly.  Manually imported
    assets do not, so fall back to the project filename: ``图N`` -> N and
    ``音频N`` -> N+1 (H3 ``<audio N>`` uses a 1-based insertion ordinal where
    ``音频1`` / voice 1 occupies ``<audio 2>``).  Without this fallback,
    manually imported bins silently lose every ``<Picture N>``/``<audio N>``
    reference and the prompt's global numbers no longer address the encoded
    reference insertion order.
    """
    if not isinstance(asset, dict):
        return None
    value = asset.get("globalIndex")
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = 0
    if number > 0:
        return number
    name = str(asset.get("name") or asset.get("file") or "")
    match = re.search(r"(?:^|[\\/])(?:图|Picture|picture|asset_)(\d+)", name, re.IGNORECASE)
    if match:
        return int(match.group(1)) or None
    match = re.search(r"(?:^|[\\/])音频(\d+)", name)
    if match:
        return int(match.group(1)) + 1
    return None


def _localize_prompt_references(prompt: str, timeline: dict[str, Any]) -> str:
    """Map board-wide ``<Picture N>``/``<audio N>`` labels onto the local slot order.

    Storyboard and director packs keep the prompt's original global asset numbers
    (the feed copy and the video panel stay word-for-word identical); H3 however
    resolves picture and audio labels by insertion order of the reference items
    actually encoded for this shot. Imported assets carry ``globalIndex``; anchor
    each global number to its first occurrence in the timeline's image/audio bins
    (same order, caps and locked-audio skip rules as ``_build_references``).
    Labels without a mapped asset are stripped (with a warning): bare
    ``<Picture N>``/``<audio N>`` tokens are not H3 special tokens and have
    been observed to leak into the generated image as burned-in subtitle text.
    """
    if not isinstance(prompt, str) or not prompt or not isinstance(timeline, dict):
        return prompt if isinstance(prompt, str) else ""
    pictures: dict[int, int] = {}
    audios: dict[int, int] = {}
    ordinal = 0
    images = timeline.get("images")
    if isinstance(images, list):
        for asset in images:
            if ordinal >= MAX_REF_IMAGES:
                break
            if not isinstance(asset, dict) or not asset.get("file"):
                continue
            ordinal += 1
            g = _asset_global_index(asset)
            if g is not None and g not in pictures:
                pictures[g] = ordinal
    ordinal = 0
    audio_items = timeline.get("audios")
    if isinstance(audio_items, list):
        for asset in audio_items:
            if ordinal >= MAX_REF_AUDIOS:
                break
            if not isinstance(asset, dict) or not asset.get("file"):
                continue
            if _audio_mode(asset) == "locked":
                continue
            ordinal += 1
            g = _asset_global_index(asset)
            if g is not None and g not in audios:
                audios[g] = ordinal
    def replace(match: re.Match) -> str:
        kind = match.group(1).lower()
        number = int(match.group(2))
        local = pictures.get(number) if kind == "picture" else audios.get(number)
        if local is None:
            log.warning(
                "Stripping unmapped H3 reference tag %s (no asset with globalIndex %d in the segment timeline)",
                match.group(0), number,
            )
            return ""
        return ("<Picture %d>" if kind == "picture" else "<Audio %d>") % local

    return _H3_PROMPT_REFERENCE_RE.sub(replace, prompt)


def _prune_unreferenced_reference_assets(
    timeline: dict[str, Any], prompt: str
) -> tuple[dict[str, Any], list[str]]:
    """Drop reference assets the final prompt never addresses.

    Material bins are board-wide and segment selection only overlays the slots
    it explicitly picks (see ``_merge_indexed_segment_assets``), so every
    remaining bin asset used to be encoded as an H3 reference even when the
    prompt never mentioned its ``<Picture N>`` / ``<audio N>`` label.  Those
    unaddressed references still reach the encoder and can bleed another
    character's face, clothes or voice into the shot.  Keep only the pictures
    and standalone audios the prompt actually references; locked soundtracks
    are target AV content and always stay.  When the prompt carries no label
    of a media kind, that kind is left untouched (legacy prompts that never
    addressed reference media).
    """
    if not isinstance(timeline, dict) or not isinstance(prompt, str):
        return timeline, []
    referenced_pictures: set[int] = set()
    referenced_audios: set[int] = set()
    for match in _H3_PROMPT_REFERENCE_RE.finditer(prompt):
        number = int(match.group(2))
        if match.group(1).lower() == "picture":
            referenced_pictures.add(number)
        else:
            referenced_audios.add(number)
    pruned = dict(timeline)
    dropped: list[str] = []
    images = timeline.get("images")
    if referenced_pictures and isinstance(images, list):
        kept_images = []
        for asset in images:
            if (
                isinstance(asset, dict) and asset.get("file")
                and _asset_global_index(asset) not in referenced_pictures
            ):
                dropped.append(f"picture:{asset.get('name') or asset.get('file')}")
                continue
            kept_images.append(asset)
        pruned["images"] = kept_images
    audio_items = timeline.get("audios")
    if referenced_audios and isinstance(audio_items, list):
        kept_audios = []
        for asset in audio_items:
            if (
                isinstance(asset, dict) and asset.get("file")
                and _audio_mode(asset) != "locked"
                and _asset_global_index(asset) not in referenced_audios
            ):
                dropped.append(f"audio:{asset.get('name') or asset.get('file')}")
                continue
            kept_audios.append(asset)
        pruned["audios"] = kept_audios
    return pruned, dropped


def _encode_timeline_plan(
    plan: dict[str, Any], clip, vae, audio_vae, prompt: str, ref_image_size: str
) -> tuple[Any, Any, dict[str, Any], dict[str, Any]]:
    plan = _require_timeline_plan(plan)
    timeline = plan["timeline"]
    target_width, target_height = int(plan["width"]), int(plan["height"])
    length = int(plan["length"])
    # Side audio outputs describe the whole timeline and stay prompt-independent.
    video_audio_output = _timeline_video_audio(timeline)
    standalone_audio_output = _standalone_audio_track(timeline)
    direct_prompt = prompt if isinstance(prompt, str) else ""
    # Encode only the reference media the final prompt actually addresses, and
    # localize labels against that same pruned timeline so ordinals cannot drift.
    reference_timeline, dropped_references = _prune_unreferenced_reference_assets(
        timeline, direct_prompt
    )
    if dropped_references:
        log.warning(
            "H3 reference pruning: the final prompt does not address %s; "
            "skipped encoding them for this shot.",
            ", ".join(dropped_references),
        )
    ref_images, ref_videos, ref_video_audios, ref_audios, guides = _build_references(
        reference_timeline, target_width, target_height, length
    )
    if not (ref_images or ref_videos or ref_audios or guides):
        log.info(
            "No reference materials in the timeline plan; encoding MiniMax H3 as pure text-to-video."
        )
    log.info(
        "Encoding planned H3 refs at %dx%d: %d images, %d videos, %d paired audios, %d standalone audios, %d native guides; %d output frames",
        target_width, target_height, len(ref_images), len(ref_videos),
        len(ref_video_audios), len(ref_audios), len(guides), length,
    )
    # Direct English feed authored by the xiaoneng-duanju skill: no post-compile.
    _without_dialogue = re.sub(r"<d>.*?</d>", "", direct_prompt, flags=re.S)
    if re.search(r"[\u4e00-\u9fff]", _without_dialogue):
        log.warning(
            "H3 prompt has Chinese outside <d>: legacy board? regenerate via "
            "xiaoneng-duanju skill to author English feed directly (no post-compile)."
        )
    localized_prompt = _localize_prompt_references(direct_prompt, reference_timeline)
    log.info("H3 encode prompt (direct English, no post-compile): source=%r localized=%r",
             direct_prompt[:120], localized_prompt[:160])
    conditioning, latent = _execute_h3_independent_first(
        clip, vae, audio_vae,
        localized_prompt,
        target_width, target_height, length,
        ref_image_size, ref_images, ref_videos, ref_video_audios, ref_audios,
    )
    conditioning = _apply_h3_guides(conditioning, latent, vae, audio_vae, guides)
    return conditioning, latent, video_audio_output, standalone_audio_output


# ---------------------------------------------------------------------------
# Filename-prefix token expansion (ported from XB_ToolBox/libs/xb_paths.py).
# ---------------------------------------------------------------------------

_DATE_TOKEN_RE = re.compile(r"dd?|MM?|HH?|hh?|mm?|ss?|yyy?y?")
_ANY_TOKEN_RE = re.compile(r"%([^%]+)%")
_INVALID_SEGMENT_CHARS = re.compile(r'[<>:"\\|?*\x00-\x1f\x7f]')


def _format_date(fmt: str, when: _dt.datetime | None = None) -> str:
    now = when or _dt.datetime.now()

    def repl(match: re.Match) -> str:
        token = match.group(0)
        if token == "yy":
            return str(now.year)[-2:]
        if token == "yyyy":
            return str(now.year)
        value = {
            "d": now.day,
            "M": now.month,
            "H": now.hour,
            "h": now.hour,
            "m": now.minute,
            "s": now.second,
        }.get(token[0])
        if value is None:
            return token
        return str(value).zfill(len(token))

    return _DATE_TOKEN_RE.sub(repl, fmt)


def _sanitize_segment(segment: str) -> str:
    segment = _INVALID_SEGMENT_CHARS.sub("_", segment)
    return segment.strip().rstrip(".")


def _expand_tokens(prefix: str, when: _dt.datetime | None = None) -> str:
    if not isinstance(prefix, str) or "%" not in prefix:
        return prefix

    def repl(match: re.Match) -> str:
        token = match.group(1)
        if not token.startswith("date:"):
            return ""
        return _format_date(token[5:], when)

    return _ANY_TOKEN_RE.sub(repl, prefix)


def _resolve_filename_prefix(prefix: str, when: _dt.datetime | None = None) -> str:
    if not isinstance(prefix, str):
        return prefix
    expanded = _expand_tokens(prefix, when)
    segments = [_sanitize_segment(seg) for seg in expanded.split("/")]
    cleaned = "/".join(seg for seg in segments if seg)
    return cleaned or "ComfyUI"


# ---------------------------------------------------------------------------
# Built-in save-video input definitions (deep-copied from core nodes_video so
# the director owns its own schema without mutating the core classes).
# ---------------------------------------------------------------------------

_CREATE_INPUTS = {
    getattr(inp, "id", None): inp
    for inp in CreateVideo.define_schema().inputs
}
_SAVE_INPUTS = {
    getattr(inp, "id", None): inp
    for inp in SaveVideo.define_schema().inputs
}


def _localize_dynamic(inp, names):
    name = names.get(getattr(inp, "id", None))
    if name:
        inp.display_name = name
    for option in getattr(inp, "options", []) or []:
        for child in getattr(option, "inputs", []) or []:
            _localize_dynamic(child, names)


_FORMAT_INPUT = _copy.deepcopy(_SAVE_INPUTS["format"])
_localize_dynamic(_FORMAT_INPUT, {"codec": "编解码器", "encoding": "编码模式", "crf": "CRF"})

# fps 控件复用核心 CreateVideo schema，但其默认值 30 与 H3 原生 24fps 时间轴
# 冲突（分段帧数/重叠裁剪/逐段音频对齐全部按 H3_FPS 计算），且该控件在导演台
# UI 默认隐藏、用户无从改起——曾导致成片按 30fps 重打时间戳而音画错位。这里
# 覆盖默认值并说明重采样行为；保存节点在编码前会做真正的时基重采样。
_FPS_INPUT = _copy.deepcopy(_CREATE_INPUTS["fps"])
_FPS_INPUT.default = 24.0
_FPS_INPUT.tooltip = (
    "输出帧率。H3 原生时间轴为 24fps；选择其它值时按最近邻重采样"
    "（复制/丢弃帧）保持总时长不变，音画不会因此错位。"
)


# ---------------------------------------------------------------------------
# Lazy re-export of the finite-segment sampler's built-in loader/sampler lists.
#
# ``minimax_h3_finite_segments`` imports this module at load time, so importing
# it back here at module level would be a cycle.  The director's schema is only
# finalized lazily (``GET_SCHEMA`` runs on first server registration, long after
# every plugin module has been imported), so these thin wrappers can safely do
# the import inside the function body.
# ---------------------------------------------------------------------------

def _fs_module():
    from . import minimax_h3_finite_segments as fs

    return fs


def _fs_sampler_names():
    return _fs_module().fs_sampler_names()


def _fs_scheduler_names():
    return _fs_module().fs_scheduler_names()


def _fs_unet_names():
    return _fs_module().fs_unet_names()


def _fs_clip_names():
    return _fs_module().fs_clip_names()


def _fs_vae_names():
    return _fs_module().fs_vae_names()


def _fs_default_unet():
    return _fs_module().fs_default_unet()


def _fs_default_clip():
    return _fs_module().fs_default_clip()


def _fs_default_video_vae():
    return _fs_module().fs_default_video_vae()


def _fs_default_audio_vae():
    return _fs_module().fs_default_audio_vae()


def _h3_source_fps() -> Fraction:
    """H3 原生时间轴帧率：分段画面与音频都按该速率规划/解码。"""
    try:
        return Fraction(int(_fs_module().H3_FPS))
    except Exception:
        return Fraction(int(FPS))


def _resolve_save_settings(fmt, codec_input=None):
    """Parse format/codec exactly like the core SaveVideo.execute.

    Returns ``(container, codec_name, crf)``.
    """
    if isinstance(fmt, dict):
        format_name = fmt.get("format", "auto")
        codec = fmt.get("codec") or codec_input
    else:
        format_name = fmt or "auto"
        codec = codec_input
    if codec is None:
        codec = {"codec": "prores" if format_name == "mov" else "auto"}
    if not isinstance(codec, dict):
        codec = {"codec": str(codec)}
    codec_name = codec.get("codec") or "auto"
    if format_name == "auto":
        format_name = {"av1": "webm", "prores": "mov"}.get(codec_name, "mp4")
    encoding = codec.get("encoding") or {}
    return format_name, codec_name, encoding.get("crf")


class MiniMaxH3DirectorSaveVideo(io.ComfyNode):
    """Built-in save-video node that lives inside the director's expand subgraph.

    Absorbs XB_ToolBox's ``XB_SaveVideo``.  Because the director node uses
    ``enable_expand``, the parent's ``output_ui`` is cleared when the subgraph
    completes (``execution.py`` line ~510), so the video preview must be
    attached to an ``OUTPUT_NODE=True`` node *inside* the subgraph.  This node
    is that node: ``is_output_node=True`` makes it run after the sampler and
    emits ``ui.PreviewVideo`` which the frontend merges into the director node
    via ``display_node``.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3DirectorSaveVideo",
            display_name="MiniMax H3 Director Save Video (Internal)",
            category="MiniMax H3/Internal",
            is_output_node=True,
            is_dev_only=True,
            description=(
                "内建保存视频节点（导演台子图内部使用，替代 XB_SaveVideo）。"
                "is_output_node=True 使其在采样完成后执行并发出视频预览。"
            ),
            inputs=[
                _CREATE_INPUTS["images"],
                _SAVE_INPUTS["filename_prefix"],
                _FPS_INPUT,
                io.Combo.Input(
                    "bit_depth",
                    options=["auto", 8, 10],
                    default="auto",
                    tooltip="位深。auto: sRGB=8bit, HDR=10bit",
                ),
                io.Combo.Input(
                    "color_space",
                    options=["sRGB", "HDR", "HDR PQ"],
                    default="sRGB",
                    tooltip="色彩空间",
                ),
                _FORMAT_INPUT,
                io.Boolean.Input(
                    "autoplay",
                    default=True,
                    label_on="开",
                    label_off="关",
                    tooltip="前端自动播放预览视频",
                ),
                _CREATE_INPUTS["audio"],
            ],
            outputs=[io.Video.Output(display_name="video")],
        )

    @classmethod
    def execute(
        cls,
        images,
        filename_prefix="video/ComfyUI",
        fps=24.0,
        bit_depth="auto",
        color_space="sRGB",
        format="auto",
        autoplay=True,
        audio=None,
    ):
        if bit_depth == "auto":
            bit_depth = 10 if color_space in ("HDR", "HDR PQ") else 8
        # H3 画面天然位于 24fps 时间轴；输出帧率不同时先做最近邻重采样
        # （复制/丢弃帧）保持总时长——否则只重打时间戳会让画面比声音
        # 快/慢（音画不同步的根因）。帧率相同时为恒等映射，零开销。
        source_fps = _h3_source_fps()
        target_fps = Fraction(fps)
        if target_fps != source_fps and int(images.shape[0]) > 0:
            images = images[conformed_frame_indices(int(images.shape[0]), source_fps, target_fps)]
        video = InputImpl.VideoFromComponents(
            Types.VideoComponents(
                images=images, audio=audio, frame_rate=Fraction(fps)
            ),
            bit_depth=bit_depth,
            color_space=color_space,
        )
        format_name, codec_name, crf = _resolve_save_settings(format)
        saved_metadata = None
        if not comfy_cli_args.disable_metadata:
            hidden = getattr(cls, "hidden", None)
            prompt = getattr(hidden, "prompt", None) if hidden else None
            extra_pnginfo = getattr(hidden, "extra_pnginfo", None) if hidden else None
            metadata = {}
            if extra_pnginfo is not None:
                metadata.update(extra_pnginfo)
            if prompt is not None:
                metadata["prompt"] = prompt
            if metadata:
                saved_metadata = metadata
        width, height = video.get_dimensions()
        filename_prefix = _resolve_filename_prefix(filename_prefix)
        (
            full_output_folder,
            filename,
            counter,
            subfolder,
            filename_prefix,
        ) = folder_paths.get_save_image_path(
            filename_prefix,
            folder_paths.get_output_directory(),
            width,
            height,
        )
        file = f"{filename}_{counter:05}_.{Types.VideoContainer.get_extension(format_name)}"
        video.save_to(
            os.path.join(full_output_folder, file),
            format=Types.VideoContainer(format_name),
            codec=Types.VideoCodec(codec_name),
            metadata=saved_metadata,
            crf=crf,
        )
        return io.NodeOutput(
            video,
            ui=_api_ui.PreviewVideo(
                [_api_ui.SavedResult(file, subfolder, io.FolderType.output)]
            ),
        )


class MiniMaxH3TimelinePlanner(io.ComfyNode):
    """One-stop director node: timeline editing + sampling + save + cleanup + sound.

    Absorbs the former ``MiniMaxH3FiniteSegmentSampler`` (#90),
    ``XB_SaveVideo`` (#58), ``MiniMaxH3VRAMCleanup`` (#82) and
    ``MiniMaxH3PlaySound`` (#88) into a single canvas node.

    Architecture (``enable_expand`` subgraph):

    * ``execute()`` builds the timeline plan, then constructs a ``GraphBuilder``
      subgraph:  FiniteSegmentSampler -> DirectorSaveVideo -> VRAMCleanup -> PlaySound.
    * ``is_output_node=True`` so the node runs even when it is the only node on
      the canvas (the initial execution list is seeded from output nodes).
    * The subgraph's ``MiniMaxH3DirectorSaveVideo`` carries ``is_output_node=True``
      and emits ``ui.PreviewVideo``; because the parent's ``output_ui`` is cleared
      when a subgraph completes (``execution.py`` ~line 510), the video preview
      lives on that inner output node and the frontend merges it into this node
      via ``display_node``.
    * ``MiniMaxH3VRAMCleanup`` and ``MiniMaxH3PlaySound`` are also
      ``is_output_node=True``, so the scheduler runs them automatically once the
      sampler finishes (``execution.py`` ~lines 620-633).
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3TimelinePlanner",
            display_name="MiniMax H3 Director",
            description=(
                "一站式导演台：编辑时间线 → 采样 → 保存视频 → 清理显存 → 播放提示音。"
                "所有采样/保存/清理/提示音控件已内建，画布上只需要这一个节点。"
            ),
            category="model/conditioning/minimax",
            enable_expand=True,
            is_output_node=True,
            inputs=[
                # ---- 时间线基础参数 ----
                io.Int.Input("width", default=1344, min=32, max=16384, step=32),
                io.Int.Input("height", default=768, min=32, max=16384, step=32),
                io.Float.Input(
                    "generation_seconds", default=5.0, min=0.21, max=150.0, step=0.1,
                    tooltip="Generation duration, synchronized both ways with the cyan timeline range.",
                ),
                io.String.Input("timeline_data", default="", multiline=True),
                # ---- 采样器控件（吸收自 #90）----
                io.Combo.Input(
                    "unet_name", display_name="模型文件",
                    options=_fs_unet_names(), default=_fs_default_unet(),
                    tooltip="扩散模型文件（等价于 UNETLoader）。",
                ),
                io.String.Input(
                    "lora_stack", display_name="LoRA 加载链", default="", multiline=True,
                    tooltip="UNET 之后可选数量 LoRA（JSON 数组，含 name/strength/mode/enabled）；由 WebUI「设置 → 模型加载 → LoRA 加载区」维护。",
                ),
                io.Combo.Input(
                    "clip_name", display_name="文本编码器",
                    options=_fs_clip_names(), default=_fs_default_clip(),
                    tooltip="文本编码器文件（等价于 CLIPLoader，H3 用 minimax 类型）。",
                ),
                io.Combo.Input(
                    "video_vae_name", display_name="视频 VAE",
                    options=_fs_vae_names(), default=_fs_default_video_vae(),
                    tooltip="视频 VAE 文件（等价于 VAELoader）。",
                ),
                io.Combo.Input(
                    "audio_vae_name", display_name="音频 VAE",
                    options=_fs_vae_names(), default=_fs_default_audio_vae(),
                    tooltip="音频 VAE 文件（等价于 VAELoader）。",
                ),
                io.Combo.Input(
                    "sampler_name", display_name="采样器",
                    options=list(_fs_sampler_names()), default="euler",
                    tooltip="采样算法（等价于 KSamplerSelect）。euler 是 H3 的默认采样器。",
                ),
                io.Combo.Input(
                    "scheduler", display_name="调度器",
                    options=list(_fs_scheduler_names()), default="simple",
                    tooltip="噪声调度曲线（等价于 BasicScheduler）。simple 是 H3 的默认调度器。",
                ),
                io.Int.Input("steps", display_name="采样步数", default=8, min=1, max=10000,
                             tooltip="总采样步数（等价于 BasicScheduler 的 steps）。"),
                io.Float.Input("denoise", display_name="去噪强度", default=1.0, min=0.0, max=1.0, step=0.01,
                               tooltip="去噪比例 1.0=全量去噪；<1.0 为 img2img 式部分去噪。"),
                io.Int.Input("seed", default=0, min=0, max=0xFFFFFFFFFFFFFFFF, control_after_generate=True),
                io.Boolean.Input("continue_audio_latent", display_name="Continue Audio Latent", default=True),
                io.Combo.Input("ref_image_size", options=["match", "max"], default="match"),
                io.Boolean.Input("live_preview", display_name="低清实时预览", default=True),
                io.Int.Input("live_preview_every", display_name="预览间隔(步)", default=2, min=1, max=1000),
                io.Combo.Input(
                    "segment_cleanup", display_name="段间显存清理",
                    options=["auto", "off", "light", "full"], default="auto",
                    tooltip="auto=跟随环境变量; off=不清理; light=gc+清缓存; full=再卸载所有模型。",
                ),
                # ---- 保存视频控件（吸收自 #58 XB_SaveVideo）----
                # 图像帧/音频来自内部采样器（子图连线），无需外部输入。
                _SAVE_INPUTS["filename_prefix"],
                _FPS_INPUT,
                io.Combo.Input(
                    "bit_depth", options=["auto", 8, 10], default="auto",
                    tooltip="位深。auto: sRGB=8bit, HDR=10bit",
                ),
                io.Combo.Input(
                    "color_space", options=["sRGB", "HDR", "HDR PQ"], default="sRGB",
                    tooltip="色彩空间",
                ),
                _FORMAT_INPUT,
                io.Boolean.Input(
                    "autoplay", default=True, label_on="开", label_off="关",
                    tooltip="前端自动播放预览视频",
                ),
                # ---- 清理控件（吸收自 #82 MiniMaxH3VRAMCleanup）----
                io.Boolean.Input(
                    "clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                    tooltip="内存清理：Python 垃圾回收，释放被中间变量/引用环占住的 CPU 内存",
                ),
                io.Boolean.Input(
                    "clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                    tooltip="显存清理：卸载所有已加载模型并清空显存缓存（回收最多，下次使用需重新加载模型）",
                ),
                # ---- 提示音控件（吸收自 #88 MiniMaxH3PlaySound）----
                io.Combo.Input(
                    "sound_mode", options=["always", "on empty queue"], default="always",
                    tooltip="always: 每次执行都播放；on empty queue: 仅当整个队列跑完后播放一次",
                ),
                io.Float.Input(
                    "sound_volume", default=0.5, min=0.0, max=1.0, step=0.1,
                    tooltip="播放音量 (0.0 ~ 1.0)",
                ),
                io.String.Input(
                    "sound_file", default="notify.mp3",
                    tooltip="音频文件名（默认读取 js/assets/notify.mp3）；可填 子目录/xx.wav 或 https:// 完整网址",
                ),
            ],
            outputs=[
                io.Video.Output(display_name="Video"),
            ],
            hidden=[io.Hidden.unique_id],
        )

    @classmethod
    def execute(
        cls,
        width, height, generation_seconds, timeline_data="",
        unet_name="", lora_stack="", clip_name="", video_vae_name="", audio_vae_name="",
        sampler_name="euler", scheduler="simple", steps=8, denoise=1.0,
        seed=0, continue_audio_latent=True, ref_image_size="match",
        live_preview=True, live_preview_every=2, segment_cleanup="auto",
        filename_prefix="video/ComfyUI", fps=24.0,
        bit_depth="auto", color_space="sRGB", format="auto", autoplay=True,
        clean_ram=True, clean_vram=True,
        sound_mode="always", sound_volume=0.5, sound_file="notify.mp3",
        unique_id=None,
    ) -> io.NodeOutput:
        # 0. 分辨率选择器兜底：时间线状态里带有预设比例时，以「比例+百万像素」
        #    重算宽高（与前端 js/resolution_selector.mjs 同一公式），防止过期的
        #    width/height 控件值覆盖用户的选择。自定义/无选择时沿用传入宽高。
        width, height = _resolve_selection_size(timeline_data, width, height)

        # 1. 构建时间线计划
        segment_plan = _create_timeline_plan(
            timeline_data, width, height, generation_seconds, None
        )

        # 2. 用 GraphBuilder 构建子图：采样 → 保存 → 清理 → 提示音
        graph = GraphBuilder()

        # 2a. 采样器（#90）——finite_plan 传入 segment_plan（TimelinePlan 类型）
        sampler_node = graph.node(
            "MiniMaxH3FiniteSegmentSampler",
            id="sampler",
            finite_plan=segment_plan,
            unet_name=unet_name,
            lora_stack=lora_stack,
            clip_name=clip_name,
            video_vae_name=video_vae_name,
            audio_vae_name=audio_vae_name,
            sampler_name=sampler_name,
            scheduler=scheduler,
            steps=steps,
            denoise=denoise,
            seed=seed,
            continue_audio_latent=continue_audio_latent,
            ref_image_size=ref_image_size,
            live_preview=live_preview,
            live_preview_every=live_preview_every,
            segment_cleanup=segment_cleanup,
        )
        # sampler 输出：[0]=Last Sampled Latent, [1]=Merged Frames, [2]=Merged Audio, [3]=Sampling Status
        merged_frames = sampler_node.out(1)
        merged_audio = sampler_node.out(2)

        # 2b. 保存视频（内建，is_output_node=True，发出视频预览）
        save_node = graph.node(
            "MiniMaxH3DirectorSaveVideo",
            id="save_video",
            images=merged_frames,
            audio=merged_audio,
            filename_prefix=filename_prefix,
            fps=fps,
            bit_depth=bit_depth,
            color_space=color_space,
            format=format,
            autoplay=autoplay,
        )
        saved_video = save_node.out(0)

        # 2c. 显存清理（#82，is_output_node=True）——串在保存之后
        cleanup_node = graph.node(
            "MiniMaxH3VRAMCleanup",
            id="cleanup",
            any_input=saved_video,
            clean_ram=clean_ram,
            clean_vram=clean_vram,
        )
        cleaned = cleanup_node.out(0)

        # 2d. 提示音（#88，is_output_node=True）——串在清理之后
        sound_node = graph.node(
            "MiniMaxH3PlaySound",
            id="sound",
            any=cleaned,
            mode=sound_mode,
            volume=sound_volume,
            file=sound_file,
        )

        # 3. 返回子图展开结果；#11 自身的 output 是保存后的 video（供下游连线）
        #    注意：因为 has_subgraph=True，execution.py 会把 subgraph_results 作为
        #    output_data，然后对每个节点 add_ephemeral_node。OUTPUT_NODE=True 的
        #    节点（save_video、cleanup、sound）会被加入 execution_list 自动执行。
        #    #11 自身的 output_ui 会被清空（行 510），视频预览由 save_video 发出。
        return io.NodeOutput(cleaned, expand=graph.finalize())


class MiniMaxH3TimelineEncoder(io.ComfyNode):
    """Encode a planner result only after an external prompt rewrite completes."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3TimelineEncoder",
            display_name="MiniMax H3 Plan Encoder",
            description="Encode a material plan and final H3 prompt into references, native Guides, conditioning, and AV latent.",
            category="model/conditioning/minimax",
            inputs=[
                io.Clip.Input("clip"),
                io.Vae.Input("vae"),
                io.Vae.Input("audio_vae"),
                TimelinePlan.Input("plan"),
                io.String.Input("prompt", multiline=True, dynamic_prompts=True),
                io.Combo.Input("ref_image_size", options=["match", "max"], default="match"),
            ],
            outputs=[
                io.Conditioning.Output(display_name="positive"),
                io.Latent.Output(),
                io.Audio.Output(
                    display_name="Merged Video Audio",
                    tooltip="Mix trimmed source audio by timeline position, preserving silence in gaps.",
                ),
                io.Audio.Output(
                    display_name="Merged Standalone Audio",
                    tooltip="Concatenate standalone reference audio in material-bin order.",
                ),
            ],
        )

    @classmethod
    def execute(cls, clip, vae, audio_vae, plan, prompt, ref_image_size="match") -> io.NodeOutput:
        conditioning, latent, video_audio, standalone_audio = _encode_timeline_plan(
            plan, clip, vae, audio_vae, prompt, ref_image_size
        )
        return io.NodeOutput(conditioning, latent, video_audio, standalone_audio)


class MiniMaxH3TimelineDirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3TimelineDirector",
            display_name="小能·导演台",
            description=(
                "Assemble H3 references on an editable timeline. Overlapping video can use native Add Guide, "
                "editable reference, or boundary-only mode; gaps automatically anchor their boundary frames."
            ),
            category="xiaoneng/视频整合",
            inputs=[
                io.Clip.Input("clip"),
                io.Vae.Input("vae"),
                io.Vae.Input("audio_vae"),
                io.String.Input("prompt", multiline=True, dynamic_prompts=True),
                io.Int.Input("width", default=1344, min=32, max=16384, step=32),
                io.Int.Input("height", default=768, min=32, max=16384, step=32),
                io.Float.Input(
                    "generation_seconds", default=5.0, min=0.21, max=150.0, step=0.1,
                    tooltip="Generation duration, synchronized both ways with the cyan timeline range.",
                ),
                io.Combo.Input("ref_image_size", options=["match", "max"], default="match"),
                io.String.Input("timeline_data", default="", multiline=True),
            ],
            outputs=[
                io.Conditioning.Output(display_name="positive"),
                io.Latent.Output(),
                io.Audio.Output(
                    display_name="Merged Video Audio",
                    tooltip="Mix trimmed source audio by timeline position, preserving silence in gaps.",
                ),
                io.Audio.Output(
                    display_name="Merged Standalone Audio",
                    tooltip="Concatenate standalone reference audio in material-bin order.",
                ),
            ],
        )

    @classmethod
    def execute(
        cls,
        clip,
        vae,
        audio_vae,
        prompt,
        width,
        height,
        generation_seconds,
        ref_image_size="match",
        timeline_data="",
    ) -> io.NodeOutput:
        plan = _create_timeline_plan(timeline_data, width, height, generation_seconds)
        conditioning, latent, video_audio, standalone_audio = _encode_timeline_plan(
            plan, clip, vae, audio_vae, prompt, ref_image_size
        )
        return io.NodeOutput(conditioning, latent, video_audio, standalone_audio)
