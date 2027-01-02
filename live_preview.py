"""Lightweight live sampling previews for MiniMax H3 (ported from AIMixer ``director/tae_preview.py``).

During SelfLift sampling we decode a handful of temporal frames from the live
``x0`` (the sampler's clean prediction) straight to a looping animated WebP and
push it over WebSocket to the xiaoneng_director’s "低清视频监看" panel.  This
lets the operator see what is being generated during the first (low-resolution)
steps instead of waiting for the whole segment to be VAEDecoded.

Uses ``models/vae_approx/taeh3.safetensors`` when available — the official
madebyollin temporal TAEHV decoder (24-ch, H3) for genuinely legible previews —
then a legacy flat 2D TinyVAE, and finally ``Latent2RGB`` so the UI still
updates. Preview failures never fail the sampling run.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageOps

log = logging.getLogger("xiaoneng_director.live_preview")

_DEFAULT_TAE_NAME = "taeh3.safetensors"
_lock = threading.Lock()
_decoder: Any | None = None          # legacy flat 2D TinyVAE (decoder.N.* keys)
_taehv_decoder: Any | None = None    # temporal TAEHV for MiniMax H3 (24-ch, sharp)
_decoder_failed = False

# Matches AIMixer KJNodes-style animated step previews.
LIVE_PREVIEW_MAX_FRAMES = 16
LIVE_PREVIEW_FPS = 12
LIVE_PREVIEW_MAX_SIDE = 768
LIVE_PREVIEW_QUALITY = 92


def _place(model, device, dtype):
    model = model.eval().to(device=device, dtype=dtype)
    if torch.device(device).type == "cuda":
        model.to(memory_format=torch.channels_last)
    return model


def _build_tae_decoder(sd: dict):
    # Mirror KJNodes TinyVAEDecoder layout recovery (flat indexed modules).
    from comfy.taesd.taesd import Block, Clamp, conv

    by_index: dict[int, dict] = {}
    for k, v in sd.items():
        head, _, rest = k.partition(".")
        if not head.isdigit():
            raise ValueError(f"not a flat TAE decoder state dict (unexpected key '{k}')")
        by_index.setdefault(int(head), {})[rest] = v

    modules = []
    for i in range(max(by_index) + 1):
        entry = by_index.get(i)
        if entry is None:
            modules.append(Clamp() if i == 0 else nn.ReLU() if i == 2 else nn.Upsample(scale_factor=2))
        elif "conv.0.weight" in entry:
            w = entry["conv.0.weight"]
            if "pool.0.weight" in entry:
                modules.append(Block(w.shape[1], w.shape[0], use_midblock_gn=True))
            else:
                modules.append(Block(w.shape[1], w.shape[0]))
        elif "weight" in entry:
            w = entry["weight"]
            modules.append(conv(w.shape[1], w.shape[0], bias="bias" in entry))
        else:
            raise ValueError(f"unrecognized TAE decoder module at index {i}: {sorted(entry)}")
    return nn.Sequential(*modules)


class _TinyVAEDecoder:
    def __init__(self, sd, device=None, dtype=None):
        import comfy.model_management as mm

        prefix = ""
        first = next(iter(sd))
        if not first.split(".")[0].isdigit():
            prefix = first.split(".")[0] + "."
            sd = {k[len(prefix):]: v for k, v in sd.items() if k.startswith(prefix)}

        self.device = device if device is not None else mm.vae_device()
        self.dtype = dtype if dtype is not None else mm.vae_dtype(
            self.device, [torch.float16, torch.bfloat16]
        )
        self.model = _build_tae_decoder(sd)
        self.model.load_state_dict(sd)
        self.model = _place(self.model, self.device, self.dtype)
        self.latent_channels = self.model[1].weight.shape[1]

    @torch.inference_mode()
    def decode_frame(self, latent_bchw: torch.Tensor) -> torch.Tensor:
        """[1,C,H,W] -> [H',W',3] float in 0..1"""
        out = self.model(latent_bchw.to(device=self.device, dtype=self.dtype))
        return out[0].movedim(0, -1).float().clamp(0, 1).cpu()


def get_tae_decoder(name: str = _DEFAULT_TAE_NAME):
    """Load a tiny VAE preview decoder once (cached). Returns an object exposing
    ``latent_channels`` and a ``decode``/``decode_frame`` entry point, or None.

    ``taeh3.safetensors`` (madebyollin temporal TAEHV, 24-ch, H3) is the sharp
    path and is handled by ComfyUI's own ``comfy.taesd.taehv.TAEHV``. Legacy
    flat-index 2D TinyVAE weights are still supported via ``_TinyVAEDecoder``.
    """
    global _decoder, _taehv_decoder, _decoder_failed
    if _decoder is not None:
        return _decoder
    if _taehv_decoder is not None:
        return _taehv_decoder
    if _decoder_failed:
        return None
    with _lock:
        if _decoder is not None or _taehv_decoder is not None or _decoder_failed:
            return _decoder or _taehv_decoder
        try:
            import folder_paths
            import comfy.utils

            path = folder_paths.get_full_path("vae_approx", name)
            if path is None:
                log.info("Live preview: %s not found in models/vae_approx - using Latent2RGB.", name)
                _decoder_failed = True
                return None
            sd = comfy.utils.load_torch_file(path, safe_load=True)
            if "decoder.1.weight" in sd:
                import comfy.model_management as mm
                from comfy.taesd.taehv import TAEHV
                tae = TAEHV(latent_channels=24)
                tae.load_state_dict(sd, strict=True)
                dev = mm.vae_device()
                dt = mm.vae_dtype(dev, [torch.float16, torch.bfloat16])
                _taehv_decoder = _place(tae, dev, dt)
                log.info("Live preview: loaded TAEHV %s (24-ch, H3 temporal) on %s/%s.", name, dev, dt)
                return _taehv_decoder
            _decoder = _TinyVAEDecoder(sd)
            log.info("Live preview: loaded flat TAE %s (%d-ch).", name, _decoder.latent_channels)
            return _decoder
        except Exception as exc:
            log.warning("Live preview: failed to load %s (%s) - using Latent2RGB.", name, exc)
            _decoder_failed = True
            return None


def _video_latent_from_x0(x0: Any) -> torch.Tensor | None:
    """Return the video stream as [B,C,T,H,W] from a NestedTensor / plain tensor."""
    try:
        if not isinstance(x0, torch.Tensor) and hasattr(x0, "unbind"):
            parts = x0.unbind()
            if parts:
                x0 = parts[0]
        elif isinstance(x0, (tuple, list)) and x0:
            x0 = x0[0]
        if not isinstance(x0, torch.Tensor):
            return None
        if x0.ndim == 5:
            return x0
        if x0.ndim == 4:
            return x0.unsqueeze(2)
    except Exception as exc:
        log.debug("Live preview: could not unpack x0: %s", exc)
    return None


def _pick_temporal_indices(t_total: int, max_frames: int) -> list[int]:
    if t_total <= 0:
        return []
    cap = int(max_frames or 0)
    if cap <= 0 or cap >= t_total:
        return list(range(t_total))
    return np.linspace(0, t_total - 1, cap).round().astype(int).tolist()


def _rgb_to_pil(rgb_hwc: torch.Tensor) -> Image.Image:
    arr = (rgb_hwc.detach().float().clamp(0, 1).cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _latent2rgb_frames(video: torch.Tensor, indices: list[int]) -> list[Image.Image]:
    try:
        from comfy.latent_formats import MiniMaxH3Video
        import latent_preview

        fmt = MiniMaxH3Video()
        previewer = latent_preview.Latent2RGBPreviewer(
            fmt.latent_rgb_factors, fmt.latent_rgb_factors_bias
        )
        out: list[Image.Image] = []
        for t in indices:
            frame = previewer.decode_latent_to_preview(video[:1, :, int(t)])
            if isinstance(frame, Image.Image):
                out.append(frame.convert("RGB"))
        return out
    except Exception as exc:
        log.debug("Live preview Latent2RGB failed: %s", exc)
    return []


def _tae_frames(video: torch.Tensor, indices: list[int]) -> list[Image.Image]:
    dec = get_tae_decoder()
    if dec is None or int(video.shape[1]) != int(dec.latent_channels):
        return []
    try:
        if dec is _taehv_decoder:
            # Temporal TAEHV decodes the whole [B,C,T,H,W] latent in one pass
            # and returns [3,T',H',W'] (already trimmed to the valid window).
            # IMPORTANT: T' (decoded frames) is ~3.5x the latent T because of
            # temporal upscaling.  ``indices`` was picked against the *latent*
            # frame count, so indexing the decoded frames with it shows only the
            # first ~29% of the clip.  Re-pick indices against the decoded frame
            # count so the preview covers the whole segment.
            # Match the sampler's latent dtype to the decoder's weights, otherwise
            # nn.Conv raises "Input type (float) and bias type (Half)".
            p = next(dec.parameters())
            video = video.detach().to(device=p.device, dtype=p.dtype)
            out = dec.decode(video)[0].float().clamp(0, 1).cpu()  # [3,T',H',W']
            decoded_indices = _pick_temporal_indices(int(out.shape[1]), len(indices))
            return [
                _rgb_to_pil(out[:, int(t)].movedim(0, -1))
                for t in decoded_indices
            ]
        # Legacy flat 2D TinyVAE: decode one latent frame at a time.
        return [_rgb_to_pil(dec.decode_frame(video[:1, :, int(t)])) for t in indices]
    except Exception as exc:
        log.warning("Live preview TAE decode failed, falling back to Latent2RGB: %s", exc)
        return []


def _fit_preview_pil(pil: Image.Image, max_side: int) -> Image.Image:
    min_side = 256
    longest = max(int(pil.width), int(pil.height))
    if longest > 0 and longest < min_side:
        scale = min_side / float(longest)
        resample = Image.Resampling.NEAREST if hasattr(Image, "Resampling") else Image.NEAREST
        pil = pil.resize(
            (max(1, int(round(pil.width * scale))), max(1, int(round(pil.height * scale)))),
            resample,
        )
    if max_side and max_side > 0 and (pil.width > max_side or pil.height > max_side):
        pil = ImageOps.contain(pil, (max_side, max_side), Image.LANCZOS)
    return pil if pil.mode == "RGB" else pil.convert("RGB")


def x0_to_preview_frames(
    x0: Any,
    *,
    max_frames: int = LIVE_PREVIEW_MAX_FRAMES,
    max_side: int = LIVE_PREVIEW_MAX_SIDE,
) -> list[Image.Image]:
    """Decode evenly-spaced temporal frames from a live video x0 (KJNodes-style)."""
    video = _video_latent_from_x0(x0)
    if video is None or video.numel() == 0:
        return []
    video = video.detach()
    indices = _pick_temporal_indices(int(video.shape[2]), max_frames)
    if not indices:
        return []
    frames = _tae_frames(video, indices) or _latent2rgb_frames(video, indices)
    return [_fit_preview_pil(frame, max_side) for frame in frames]


def encode_preview_payload(
    frames: list[Image.Image],
    *,
    fps: int = LIVE_PREVIEW_FPS,
    quality: int = LIVE_PREVIEW_QUALITY,
) -> tuple[str, str, int, int]:
    """Return (b64, mime, width, height). Multi-frame -> looping WebP."""
    import base64
    import io as _io

    if not frames:
        return "", "image/jpeg", 0, 0
    first = frames[0]
    if len(frames) == 1:
        buf = _io.BytesIO()
        first.save(buf, format="JPEG", quality=int(quality))
        return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg", first.width, first.height
    buf = _io.BytesIO()
    duration_ms = max(1, int(round(1000 / max(1, int(fps)))))
    try:
        first.save(
            buf, format="WEBP", save_all=True,
            append_images=frames[1:], duration=duration_ms,
            loop=0, quality=int(quality), method=4,
        )
    except Exception as exc:
        log.warning("Live preview animated WebP encode failed: %s", exc)
        mid = frames[len(frames) // 2]
        buf = _io.BytesIO()
        mid.save(buf, format="JPEG", quality=int(quality))
        return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg", mid.width, mid.height
    return base64.b64encode(buf.getvalue()).decode("ascii"), "image/webp", first.width, first.height


def push_rgb_preview(
    frames: Any,
    *,
    segment: int,
    segment_total: int,
    step: int,
    total_steps: int,
    fps: float = 0.0,
    preview_every: int = 1,
) -> bool:
    """Push a live low-res preview built from already-decoded RGB24 frames.

    The Tela engine renders inside C++/CUDA and hands us a decoded RGB24
    buffer (``tela_get_preview_frames``) instead of a latent, so this helper
    is the RGB counterpart of :func:`push_step_preview`.  ``frames`` is a
    ``(n, h, w, 3)`` uint8 array.

    Returns True when an event was sent. Never raises: preview is best-effort.
    """
    try:
        import numpy as np
        from PIL import Image

        array = np.asarray(frames)
        if array.ndim != 4 or array.shape[0] <= 0 or array.shape[3] != 3:
            return False
        preview_every = max(1, int(preview_every or 1))
        step = int(step)
        # step is 0-based; always show step 0 so the very first frame is visible.
        if step % preview_every != 0:
            return False
        count = int(array.shape[0])
        limit = LIVE_PREVIEW_MAX_FRAMES
        if count > limit:
            indices = _pick_temporal_indices(count, limit)
            array = array[indices]
        images: list[Image.Image] = []
        for frame in array:
            images.append(_fit_preview_pil(Image.fromarray(frame), LIVE_PREVIEW_MAX_SIDE))
        if not images:
            return False
        use_fps = int(round(fps)) if fps and fps > 0 else LIVE_PREVIEW_FPS
        use_fps = max(1, min(LIVE_PREVIEW_FPS * 2, use_fps))
        image_b64, mime, width, height = encode_preview_payload(
            images, fps=use_fps, quality=LIVE_PREVIEW_QUALITY
        )
        if not image_b64:
            return False
        payload = {
            "segment": int(segment),
            "segment_total": int(segment_total),
            "image_b64": image_b64,
            "mime": mime,
            "width": int(width),
            "height": int(height),
            "fps": use_fps,
            "live": True,
            "step": step + 1,
            "total_steps": int(total_steps),
        }
        try:
            from server import PromptServer
            srv = PromptServer.instance
            if srv is not None:
                srv.send_sync("minimax_h3_timeline_preview", payload, getattr(srv, "client_id", None))
                return True
        except Exception as exc:
            log.debug("Tela live preview WebSocket send skipped: %s", exc)
        return False
    except Exception as exc:
        log.debug("Tela live preview skipped: %s", exc)
        return False


def push_step_preview(
    x0: Any,
    *,
    segment: int,
    segment_total: int,
    step: int,
    total_steps: int,
    preview_every: int = 1,
) -> bool:
    """Push a live low-res WebP of the current sampler step to the timeline UI.

    Returns True when an event was sent. Never raises: preview is best-effort.
    """
    try:
        preview_every = max(1, int(preview_every or 1))
        # step is 0-based; always show step 0 so the very first low-res step is visible.
        if step % preview_every != 0:
            return False
        frames = x0_to_preview_frames(x0, max_frames=LIVE_PREVIEW_MAX_FRAMES, max_side=LIVE_PREVIEW_MAX_SIDE)
        if not frames:
            return False
        image_b64, mime, width, height = encode_preview_payload(
            frames, fps=LIVE_PREVIEW_FPS, quality=LIVE_PREVIEW_QUALITY
        )
        if not image_b64:
            return False
        payload = {
            "segment": int(segment),
            "segment_total": int(segment_total),
            "image_b64": image_b64,
            "mime": mime,
            "width": int(width),
            "height": int(height),
            "fps": LIVE_PREVIEW_FPS,
            "live": True,
            "step": int(step) + 1,
            "total_steps": int(total_steps),
        }
        try:
            from server import PromptServer
            srv = PromptServer.instance
            if srv is not None:
                srv.send_sync("minimax_h3_timeline_preview", payload, getattr(srv, "client_id", None))
                return True
        except Exception as exc:
            log.debug("Live preview WebSocket send skipped: %s", exc)
        return False
    except Exception as exc:
        log.debug("Live preview skipped: %s", exc)
        return False


# Generation stage labels shown in the director's "生成阶段进度" panel. The
# payload rides on the existing ``minimax_h3_timeline_progress`` channel with an
# extra ``stage`` field, so no new WebSocket event is required. Every stage
# broadcast is best-effort: a failure here must never fail the sampling run.
STAGE_MODEL_LOAD = "model_load"
STAGE_LOW_SAMPLE = "low_sample"
STAGE_HIGH_SAMPLE = "high_sample"
STAGE_VAE_DECODE = "vae_decode"
STAGE_DONE = "done"

_STAGE_LABELS = {
    STAGE_MODEL_LOAD: "模型加载",
    STAGE_LOW_SAMPLE: "低清采样",
    STAGE_HIGH_SAMPLE: "高清采样",
    STAGE_VAE_DECODE: "VAE 解码",
    STAGE_DONE: "生成完成",
}


def push_stage(
    *,
    segment: int,
    segment_total: int,
    stage: str,
    step: int = 0,
    step_total: int = 0,
    engine: str = "",
) -> bool:
    """Broadcast one generation-stage update to the timeline UI.

    ``stage`` is one of the STAGE_* constants. ``step``/``step_total`` describe
    progress within a sampling stage (0/0 for non-step stages such as model
    load or VAE decode). ``engine`` ("tela" / "comfyui") is optional and, when
    supplied, drives the director's engine indicator light via the same event.
    Never raises: stage reporting is purely cosmetic.
    """
    try:
        payload = {
            "segment": int(segment),
            "segment_total": int(segment_total),
            "phase": "stage",
            "stage": str(stage),
            "stage_label": _STAGE_LABELS.get(str(stage), str(stage)),
            "step": max(0, int(step)),
            "step_total": max(0, int(step_total)),
        }
        if engine:
            payload["engine"] = str(engine)
        # 单态快照的 msg 字段沿用「步数」文案，保持旧消费方（/stage-state）日志可读。
        payload["msg"] = f"{max(0, int(step))}/{max(0, int(step_total))}" if step_total else ""
        # v0.44.16：视频阶段也写入内存状态，WS 缺失时前端可轮询兜底。
        # 2026-12-29：改推完整 payload 入事件环（含 segment/step/engine），
        # 让补漏轮询能还原段进度与步数，而不是只剩一条截断快照。
        try:
            from . import stage_state
            stage_state.push_event(payload)
        except Exception:
            pass
        from server import PromptServer
        srv = PromptServer.instance
        if srv is not None:
            srv.send_sync(
                "minimax_h3_timeline_progress", payload, getattr(srv, "client_id", None)
            )
            return True
    except Exception as exc:
        log.debug("Stage progress broadcast skipped: %s", exc)
    return False


def push_engine(
    *,
    engine: str,
    segment: int = 0,
    segment_total: int = 0,
) -> bool:
    """Broadcast the engine actually in use so the director lights the right lamp.

    The frontend ``setGenProgress`` calls ``setEngine(detail.engine)`` whenever an
    event carries ``engine``; the lamp is cleared on the ``finish`` event. This
    helper lets every sampler path (Tela one-stage, SelfLift two-stage, native
    ComfyUI fallback) announce itself explicitly, independent of stage text.
    Never raises: indicator reporting is purely cosmetic.
    """
    try:
        payload = {
            "phase": "engine",
            "engine": str(engine),
            "segment": max(0, int(segment)),
            "segment_total": max(0, int(segment_total)),
        }
        from server import PromptServer
        srv = PromptServer.instance
        if srv is not None:
            srv.send_sync(
                "minimax_h3_timeline_progress", payload, getattr(srv, "client_id", None)
            )
            return True
    except Exception as exc:
        log.debug("Engine indicator broadcast skipped: %s", exc)
    return False
