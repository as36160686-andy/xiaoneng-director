"""Xiaoneng image integration nodes: xiaoneng_Qwen2.1 and xiaoneng_Moss.

Each node folds one of the user's multi-node canvas workflows into a single
ComfyUI node, following the same "absorb the loaders/sampler/post-processing"
precedent as ``MiniMaxH3TimelineDirector`` and the utility nodes in
``director_utility_nodes.py``.

``xiaoneng_Qwen2.1`` absorbs the simplified ``1.Qwen image 2.1.json``
(v0.19.0, 29 nodes):

* ResolutionSelector -> width/height
* Qwen Image 2.1 pass 1: UNETLoader + CLIPLoader[qwen_image] + VAELoader +
  TextEncodeQwenImage21 + EmptyLatentImage + ManualSigmas + KSamplerSelect +
  RandomNoise + CFGGuider(cfg=1) + QwenImage21Cache + SamplerCustomAdvanced +
  VAEDecode  (the first draft is NOT saved to disk any more; the old
  SaveImageAdvanced step was removed in the simplified workflow)
* XB_VRAM_Cleanup(true, true) after pass 1 (exposed as clean_ram_1st /
  clean_vram_1st)
* Krea2 second pass: UNETLoader + CLIPLoader[krea2] + VAELoader +
  CLIPTextEncode + ConditioningZeroOut + VAEEncode(first draft) +
  LatentUpscaleBy(1.2x bicubic) + KSamplerAdvanced(er_sde/beta, 8 steps,
  start 4 / end 99) + VAEDecode
* SaveImage(prefix ``Krea2-2ST-%date:...%``)
* XB_VRAM_Cleanup(true, true) + PlaySound|pysssss(always, 1, notify.mp3)

The simplified workflow removed the Colour Adjustment (GLSLShader) subgraph
and the AdjustContrast node, so the refined image goes straight to save.

``xiaoneng_Moss`` absorbs the simplified ``1.MOSS-Image.json``
(v0.19.0, 28 nodes):

* ResolutionSelector -> width/height
* MOSS pass 1: UNETLoader + SpectrumMOSSImageAdaptive + KSampler
  (er_sde/simple, 25 steps, cfg 2.5, denoise 1) + EmptyLatentImage +
  CLIPLoader[moss_image] + CLIPTextEncode(positive/negative) +
  VAELoader(flux2-vae_small) + VAEDecode  (the prompt-enhancement TextGenerate
  subgraph and the PreviewImage node were removed in the simplified workflow)
* XB_VRAM_Cleanup + easy cleanGpuUsed after pass 1 (both are GPU/memory
  cleanup; the integrated node runs the equivalent unload+gc+soft-empty once,
  exposed as clean_ram_1st / clean_vram_1st)
* Krea2 second pass: identical to the Qwen node's second pass, but encoding
  the pass-1 image
* SaveImage + XB_VRAM_Cleanup + PlaySound|pysssss

All model file names and sampler settings are taken verbatim from the two
workflow JSONs.
"""

from __future__ import annotations

import gc
import importlib.util
import logging
import math
import os
import random
import re
import sys

import torch
from comfy_api.latest import io

log = logging.getLogger("xiaoneng_director.image_nodes")


# ---------------------------------------------------------------------------
# Aspect ratios — mirrors comfy_extras/nodes_resolution.py (AspectRatio enum).
# ---------------------------------------------------------------------------
ASPECT_RATIOS = {
    "1:1 (Square)": (1, 1),
    "2:3 (Portrait Photo)": (2, 3),
    "3:2 (Photo)": (3, 2),
    "3:4 (Portrait Standard)": (3, 4),
    "4:3 (Standard)": (4, 3),
    "9:16 (Portrait Widescreen)": (9, 16),
    "16:9 (Widescreen)": (16, 9),
    "21:9 (Ultrawide)": (21, 9),
}


# Qwen Image 2.1 uses its own latent format: 64 channels at 16x downscale
# (comfy/latent_formats.py::QwenImage21), not the generic 4ch/8x default that
# EmptyLatentImage produces.  Feeding a 4ch/8x latent makes
# comfy.sample.fix_empty_latent_channels silently repeat 4 -> 64 channels while
# keeping the 8x geometry, so the model sees a latent twice as large as it can
# consume and the sampler never converges (hangs without output).
QWEN21_LATENT_CHANNELS = 64
QWEN21_DOWNSCALE = 16


# MOSS-Image uses the Flux2 latent format: 128 channels at 16x downscale
# (comfy/latent_formats.py::Flux2, referenced by supported_models.MOSSImage).
# Same failure mode as Qwen 2.1: a 4ch/8x latent gets its channels repeated to
# 128 while keeping the 8x geometry, so the latent is twice as large as the
# model consumes.  With 25 steps and the Spectrum adaptive scheduler this shows
# up as "MOSS is very slow" rather than a hard error.
MOSS_LATENT_CHANNELS = 128
MOSS_DOWNSCALE = 16


def _resolve_size(aspect_ratio: str, megapixels: float, multiple: int):
    """ResolutionSelector.execute equivalent (nodes_resolution.py)."""
    w_ratio, h_ratio = ASPECT_RATIOS[aspect_ratio]
    total_pixels = megapixels * 1024 * 1024
    scale = math.sqrt(total_pixels / (w_ratio * h_ratio))
    width = round(w_ratio * scale / multiple) * multiple
    height = round(h_ratio * scale / multiple) * multiple
    return int(width), int(height)


# ---------------------------------------------------------------------------
# Manual sigma schedule — the exact value from the Qwen workflow's
# ManualSigmas node (Qwen-Image-2.1-Turbo 8-step schedule).
# ---------------------------------------------------------------------------
QWEN_TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"





# v0.19.0: MOSS_PROMPT_ENGINEER_SYSTEM_PROMPT removed together with the
# prompt-enhancement subgraph (TextGenerate) that the simplified
# 1.MOSS-Image workflow dropped.


# Verbatim from 1.MOSS-Image.json CLIPTextEncode[26].widgets_values — note the
# two trailing newlines, which are part of the saved workflow value.
MOSS_NEGATIVE_PROMPT = "worst quality, bad anatomy, watermark, jpeg artifact\n\n"


# LatentUpscaleBy.upscale_methods (nodes.py).  Used for the exposed Krea2
# second-pass upscale method combo (workflow value: "bicubic").
LATENT_UPSCALE_METHODS = ["nearest-exact", "bilinear", "area", "bicubic", "bislerp"]


# ---------------------------------------------------------------------------
# Shared helpers — model loading, sampling, post-processing, saving, cleanup.
# These mirror the individual core/comfy_extras/custom-node implementations so
# the integrated nodes reproduce the original workflows exactly.
# ---------------------------------------------------------------------------
def _resolve_model_path(category: str, name: str) -> str:
    """Resolve a model address, accepting either a ComfyUI-relative name or an
    absolute path chosen manually in the Settings panel.

    ``folder_paths.get_full_path_or_raise`` strips the drive letter from
    absolute paths on Windows, so absolute addresses have to be handled here
    before delegating to ComfyUI's folder lookup.
    """
    import folder_paths

    value = str(name or "").strip()
    if os.path.isabs(value) and os.path.isfile(value):
        return value
    return folder_paths.get_full_path_or_raise(category, value)


def _emit_image_progress(stage: str, stage_label: str, phase: str = "stage", msg: str = ""):
    """Broadcast an image-generation stage over WebSocket (best-effort).

    The standalone workbench renders a 生成阶段进度 + 生成日志 panel below the
    three image modules from these events, mirroring the video mode's
    ``minimax_h3_timeline_progress`` channel without colliding with it.
    """
    # v0.44.16：先写入内存阶段状态（带 seq），WS 缺失时前端轮询
    # /xiaoneng-director/stage-state 兜底，保证阶段进度与日志同步。
    seq = 0
    try:
        from . import stage_state
        seq = stage_state.record(stage, stage_label, phase, msg)
    except Exception:  # pragma: no cover - telemetry never breaks generation
        pass
    try:
        from server import PromptServer

        srv = PromptServer.instance
        srv.send_sync(
            "xiaoneng_image_progress",
            {"stage": stage, "stage_label": stage_label, "phase": phase, "msg": msg, "seq": seq},
            getattr(srv, "client_id", None),
        )
    except Exception:  # pragma: no cover - telemetry never breaks generation
        pass


def _load_unet(unet_name: str, weight_dtype: str = "default"):
    """UNETLoader equivalent (nodes.py UNETLoader.load_unet).

    ``weight_dtype`` mirrors UNETLoader's advanced ``weight_dtype`` combo
    (default / fp8_e4m3fn / fp8_e4m3fn_fast / fp8_e5m2).  "default" keeps the
    checkpoint's own dtype and passes no model_options, exactly like the node.
    """
    import comfy.sd
    import folder_paths

    unet_path = _resolve_model_path("diffusion_models", unet_name)
    model_options = {}
    if weight_dtype == "fp8_e4m3fn":
        model_options["dtype"] = torch.float8_e4m3fn
    elif weight_dtype == "fp8_e4m3fn_fast":
        model_options["dtype"] = torch.float8_e4m3fn
        model_options["fp8_optimizations"] = True
    elif weight_dtype == "fp8_e5m2":
        model_options["dtype"] = torch.float8_e5m2
    return comfy.sd.load_diffusion_model(unet_path, model_options=model_options)


def _apply_qwen_cache(model, device: str, dtype: str):
    """QwenImage21Cache equivalent (comfy_extras/nodes_qwen.py).

    The original Qwen workflow wires ``UNETLoader -> QwenImage21Cache ->
    CFGGuider``; the cache node only records the KV-cache placement in
    ``transformer_options`` and is read back by ``model_base.get_writable_model``
    and ``ldm/qwen_image21/model.py``.  The integrated node previously skipped
    this step entirely.  With the workflow defaults (device="auto",
    dtype="default") it is a functional no-op, but exposing the two combos lets
    low-VRAM users move the prefix cache to CPU/GPU or quantise it.
    """
    model_options = getattr(model, "model_options", None)
    if not isinstance(model_options, dict):
        return model
    transformer_options = model_options.setdefault("transformer_options", {})
    transformer_options["qwen_image21_cache"] = {"device": device, "dtype": dtype}
    return model


def _load_clip(clip_name: str, clip_type: str, device: str = "default"):
    """CLIPLoader equivalent (nodes.py CLIPLoader.load_clip).

    ``device`` mirrors CLIPLoader's advanced ``device`` combo (default / cpu);
    every CLIPLoader in both source workflows uses "default", which passes no
    model_options, exactly like the node.
    """
    import comfy.sd
    import folder_paths

    clip_path = _resolve_model_path("text_encoders", clip_name)
    resolved = getattr(comfy.sd.CLIPType, str(clip_type).upper(), None)
    if resolved is None:
        raise ValueError(f"未知的 CLIP 类型: {clip_type}")
    model_options = {}
    if device == "cpu":
        model_options["load_device"] = model_options["offload_device"] = torch.device("cpu")
    return comfy.sd.load_clip(
        ckpt_paths=[clip_path],
        embedding_directory=folder_paths.get_folder_paths("embeddings"),
        clip_type=resolved,
        model_options=model_options,
    )


def _load_vae(vae_name: str):
    """VAELoader equivalent (nodes.py VAELoader.load_vae)."""
    import comfy.sd
    import comfy.utils
    import folder_paths

    vae_path = _resolve_model_path("vae", vae_name)
    sd, metadata = comfy.utils.load_torch_file(vae_path, return_metadata=True)
    vae = comfy.sd.VAE(sd=sd, metadata=metadata)
    vae.throw_exception_if_invalid()
    return vae


def _load_lora_model_only(model, lora_name: str, strength_model: float):
    """LoraLoaderModelOnly equivalent, supporting absolute LoRA paths as well."""
    import comfy.sd
    import comfy.utils

    lora_path = _resolve_model_path("loras", lora_name)
    lora, lora_metadata = comfy.utils.load_torch_file(lora_path, safe_load=True, return_metadata=True)
    model_lora, _ = comfy.sd.load_lora_for_models(
        model, None, lora, strength_model, 0, lora_metadata=lora_metadata,
    )
    return model_lora


def _empty_latent(width: int, height: int, batch_size: int = 1, channels: int = 4, downscale: int = 8):
    """EmptyLatentImage.generate equivalent (nodes.py)."""
    import comfy.model_management

    return {
        "samples": torch.zeros(
            [batch_size, channels, height // downscale, width // downscale],
            device=comfy.model_management.intermediate_device(),
            dtype=comfy.model_management.intermediate_dtype(),
        )
    }


def _clip_encode(clip, text: str, **tokenize_kwargs):
    """CLIPTextEncode.encode equivalent (nodes.py).

    ``TextEncodeQwenImage21`` adds ``images=[]``, ``keep_vision=True`` and
    ``prevent_empty_text=True``; pass those as keyword arguments for Qwen 2.1.
    """
    return clip.encode_from_tokens_scheduled(clip.tokenize(text, **tokenize_kwargs))


def _conditioning_zero_out(conditioning):
    """ConditioningZeroOut equivalent (nodes.py ConditioningZeroOut.zero_out).

    The official node returns a FLAT list of ``[zeros_like(cond), dict_copy]``
    entries. The previous implementation wrapped the result in an extra list
    (``[[...]]``), so ``comfy.sampler_helpers.cond_has_hooks`` iterated over a
    single-element ``[(zeros, dict)]`` and hit ``c[1]`` -> IndexError. Mirrored
    key-by-key from nodes.py: pooled_output / conditioning_lyrics /
    conditioning_scale / direct_context are zeroed when present, cond is
    zeroed, and the (copied) dict is preserved so ``hooks``/``control`` keys
    survive.
    """
    c = []
    for t in conditioning:
        d = t[1].copy()
        pooled_output = d.get("pooled_output", None)
        if pooled_output is not None:
            d["pooled_output"] = torch.zeros_like(pooled_output)
        conditioning_lyrics = d.get("conditioning_lyrics", None)
        if conditioning_lyrics is not None:
            d["conditioning_lyrics"] = torch.zeros_like(conditioning_lyrics)
        conditioning_scale = d.get("conditioning_scale", None)
        if conditioning_scale is not None:
            d["conditioning_scale"] = torch.zeros_like(conditioning_scale)
        direct_context = d.get("direct_context", None)
        if direct_context is not None:
            d["direct_context"] = torch.zeros_like(direct_context)
        c.append([torch.zeros_like(t[0]), d])
    return c


def _latent_upscale_by(latent: dict, upscale_method: str, scale_by: float):
    """LatentUpscaleBy.upscale equivalent (nodes.py)."""
    import comfy.utils

    s = latent.copy()
    width = round(s["samples"].shape[-1] * scale_by)
    height = round(s["samples"].shape[-2] * scale_by)
    s["samples"] = comfy.utils.common_upscale(s["samples"], width, height, upscale_method, "disabled")
    return s


def _vae_encode(vae, pixels):
    """VAEEncode.encode equivalent (nodes.py)."""
    return {"samples": vae.encode(pixels)}


def _vae_decode(vae, latent: dict):
    """VAEDecode.decode equivalent (nodes.py)."""
    samples = latent["samples"]
    if samples.is_nested:
        samples = samples.unbind()[0]
    images = vae.decode(samples)
    if len(images.shape) == 5:
        images = images.reshape(-1, images.shape[-3], images.shape[-2], images.shape[-1])
    return images


def _interrupt_guard_model(model):
    """Wrap model_function_wrapper so /interrupt is checked before every denoiser call.

    Port of the v0.9.1 SelfLift interrupt fix to the image path. At high
    resolutions on an 8 GB card (AIMDO / DynamicVRAM), the first ``model()``
    call stalls inside weight streaming before ComfyUI's per-step callback ever
    runs, making "stop" appear dead even though the interrupt flag was set.
    ComfyUI invokes ``model_options["model_function_wrapper"]`` from inside
    ``comfy.samplers.sample`` on every step including step 1, so checking the
    flag there gives the earliest interruptible point; the existing wrapper
    (Spectrum MOSS / TeaCache) is chained, not replaced.
    """
    import comfy.model_management

    comfy.model_management.throw_exception_if_processing_interrupted()
    if not hasattr(model, "clone") or not hasattr(model, "model_options"):
        return model
    options = model.model_options or {}
    previous = options.get("model_function_wrapper")

    def interrupting_wrapper(apply_model, args):
        comfy.model_management.throw_exception_if_processing_interrupted()
        if previous is not None:
            return previous(apply_model, args)
        return apply_model(args["input"], args["timestep"], **args["c"])

    try:
        cloned = model.clone()
        cloned.model_options["model_function_wrapper"] = interrupting_wrapper
        return cloned
    except Exception:
        return model


def _common_ksampler(model, seed, steps, cfg, sampler_name, scheduler, positive, negative, latent,
                     denoise=1.0, disable_noise=False, start_step=None, last_step=None,
                     force_full_denoise=False):
    """nodes.common_ksampler equivalent."""
    import comfy.sample
    import comfy.utils
    import latent_preview

    model = _interrupt_guard_model(model)
    latent_image = latent["samples"]
    latent_image = comfy.sample.fix_empty_latent_channels(
        model, latent_image, latent.get("downscale_ratio_spacial", None), latent.get("downscale_ratio_temporal", None)
    )

    if disable_noise:
        noise = comfy.sample.prepare_empty_noise(latent_image)
    else:
        batch_inds = latent["batch_index"] if "batch_index" in latent else None
        noise = comfy.sample.prepare_noise(latent_image, seed, batch_inds)

    noise_mask = latent["noise_mask"] if "noise_mask" in latent else None
    callback = latent_preview.prepare_callback(model, steps)
    disable_pbar = not comfy.utils.PROGRESS_BAR_ENABLED
    samples = comfy.sample.sample(
        model, noise, steps, cfg, sampler_name, scheduler, positive, negative, latent_image,
        denoise=denoise, disable_noise=disable_noise, start_step=start_step, last_step=last_step,
        force_full_denoise=force_full_denoise, noise_mask=noise_mask, callback=callback,
        disable_pbar=disable_pbar, seed=seed,
    )
    out = latent.copy()
    out.pop("downscale_ratio_spacial", None)
    out.pop("downscale_ratio_temporal", None)
    out["samples"] = samples
    return (out,)


def _expand_date_tokens(prefix: str) -> str:
    """Expand ``%date:format%`` tokens server-side (idempotent).

    ComfyUI's core save nodes do NOT expand these tokens: the frontend extension
    ``Comfy.SaveImageExtraOutput`` expands whitelisted nodes' ``filename_prefix``
    before queueing, but custom nodes are not on that whitelist, so the literal
    ``Krea2-2ST-%date:yyyyMMddhhmmss%`` reached disk (Windows treats it as a
    0-byte directory). Same rule as XB_ToolBox ``libs/xb_paths.py``:
    ``%date:...%`` -> formatted now(); unresolvable ``%...%`` tokens are dropped.
    """
    if not isinstance(prefix, str) or "%" not in prefix:
        return prefix
    import re
    import datetime as _dt

    now = _dt.datetime.now()
    date_token_re = re.compile(r"dd?|MM?|HH?|hh?|mm?|ss?|yyy?y?")
    any_token_re = re.compile(r"%([^%]+)%")

    def format_date(fmt: str) -> str:
        def repl(match):
            token = match.group(0)
            if token == "yy":
                return str(now.year)[-2:]
            if token == "yyyy":
                return str(now.year)
            value = {
                "d": now.day, "M": now.month, "H": now.hour,
                "h": now.hour, "m": now.minute, "s": now.second,
            }.get(token[0])
            return token if value is None else str(value).zfill(len(token))
        return date_token_re.sub(repl, fmt)

    def repl_token(match):
        token = match.group(1)
        if not token.startswith("date:"):
            return ""
        return format_date(token[5:])

    expanded = any_token_re.sub(repl_token, prefix)
    # drop empty segments left by removed tokens (keep '/' as dir separator)
    segments = [seg.strip().rstrip(".") for seg in expanded.split("/")]
    cleaned = "/".join(seg for seg in segments if seg)
    return cleaned or "ComfyUI"


def _save_images(images, filename_prefix: str, prompt=None, extra_pnginfo=None):
    """SaveImage.save_images equivalent (nodes.py), returns the UI dict."""
    import folder_paths
    import nodes
    from PIL import Image
    import numpy as np
    from PIL.PngImagePlugin import PngInfo

    filename_prefix = _expand_date_tokens(filename_prefix)
    output_dir = folder_paths.get_output_directory()
    full_output_folder, filename, counter, subfolder, _ = folder_paths.get_save_image_path(
        filename_prefix, output_dir, images[0].shape[1], images[0].shape[0]
    )
    results = []
    for batch_number, image in enumerate(images):
        i = 255.0 * image.cpu().numpy()
        img = Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))
        metadata = None
        try:
            from comfy.cli_args import args as comfy_args
            disable_metadata = getattr(comfy_args, "disable_metadata", False)
        except Exception:
            disable_metadata = False
        if not disable_metadata:
            metadata = PngInfo()
            if prompt is not None:
                metadata.add_text("prompt", __import__("json").dumps(prompt))
            if extra_pnginfo is not None:
                for key in extra_pnginfo:
                    metadata.add_text(key, __import__("json").dumps(extra_pnginfo[key]))
        filename_with_batch_num = filename.replace("%batch_num%", str(batch_number))
        file = f"{filename_with_batch_num}_{counter:05}_.png"
        img.save(__import__("os").path.join(full_output_folder, file), pnginfo=metadata, compress_level=4)
        results.append({"filename": file, "subfolder": subfolder, "type": "output"})
        counter += 1
    del nodes  # imported only to keep parity with the original module surface
    return {"ui": {"images": results}, "result": (images,)}


def _cleanup_vram(clean_ram: bool = True, clean_vram: bool = True):
    """XB_VRAM_Cleanup equivalent: unload models + gc + soft empty cache."""
    import comfy.model_management

    if clean_vram:
        try:
            comfy.model_management.unload_all_models()
        except Exception as error:
            log.warning("[小能图像整合] 卸载模型失败: %s", error)
    if clean_ram:
        gc.collect()
    if clean_vram:
        try:
            comfy.model_management.soft_empty_cache()
        except Exception as error:
            log.warning("[小能图像整合] 清空显存缓存失败: %s", error)
            if torch.cuda.is_available():
                torch.cuda.empty_cache()


def _parse_sigmas(sigmas_str: str):
    """ManualSigmas.execute equivalent (comfy_extras/nodes_custom_sampler.py)."""
    values = re.findall(r"[-+]?(?:\d*\.*\d+)", sigmas_str)
    return torch.FloatTensor([float(v) for v in values])


def _sample_with_sigmas(model, sigmas, noise, positive, negative, cfg, latent,
                        sampler_name: str, start_step=None, last_step=None,
                        force_full_denoise=False, disable_noise=False, seed=None):
    """SamplerCustomAdvanced-equivalent path for a fixed/manual sigma schedule.

    Mirrors comfy.samplers.KSampler.sample: slice sigmas by start/last step,
    then run the module-level ``comfy.samplers.sample`` with a CFGGuider.
    """
    import comfy.sample
    import comfy.samplers
    import comfy.model_management

    model = _interrupt_guard_model(model)
    if latent is not None:
        latent = latent.copy()
        latent["samples"] = comfy.sample.fix_empty_latent_channels(
            model, latent["samples"],
            latent.get("downscale_ratio_spacial", None),
            latent.get("downscale_ratio_temporal", None),
        )
        latent.pop("downscale_ratio_spacial", None)
        latent.pop("downscale_ratio_temporal", None)

    if last_step is not None and last_step < (len(sigmas) - 1):
        sigmas = sigmas[: last_step + 1]
        if force_full_denoise:
            sigmas[-1] = 0
    if start_step is not None:
        if start_step < (len(sigmas) - 1):
            sigmas = sigmas[start_step:]
        else:
            return latent if latent is not None else torch.zeros_like(noise)

    if noise is None:
        noise = comfy.sample.prepare_noise(latent["samples"], seed) if latent is not None else None

    sampler = comfy.samplers.sampler_object(sampler_name)
    samples = comfy.samplers.sample(
        model, noise, positive, negative, cfg, comfy.model_management.get_torch_device(),
        sampler, sigmas, model.model_options,
        latent_image=latent["samples"] if latent is not None else None,
        seed=seed,
    )
    samples = samples.to(comfy.model_management.intermediate_device())
    out = latent.copy() if latent is not None else {}
    out["samples"] = samples
    return out


def _apply_moss_spectrum(model, warmup_steps=7, detail_guard_steps=1,
                         tail_actual_steps=1, post_guard_horizon_cap=2,
                         window_size=2.0, flex_window=0.5,
                         cache_device="main_device", debug=1,
                         error_tolerance=0.75):
    """SpectrumMOSSImageAdaptive adaptive scheduler.

    The defaults reproduce the original ``1.MOSS-Image.json`` widget values
    ``(7, 1, 1, 2, 2, 0.5, main_device, 1, 0.75)``; every argument is exposed so
    the integrated node can be tuned without editing code.
    """
    import folder_paths

    node_cls = None
    try:
        from .vendor_nodes.spectrum_moss import SpectrumMOSSImageAdaptive as node_cls
    except Exception:
        pass
    if node_cls is None:
        try:
            import importlib
            node_cls = importlib.import_module(
                "custom_nodes.comfyui_spectrum_moss.nodes"
            ).SpectrumMOSSImageAdaptive
        except Exception:
            pass
    if node_cls is None:
        for base in folder_paths.get_folder_paths("custom_nodes"):
            for folder in ("comfyui-spectrum-moss", "comfyui_spectrum_moss"):
                path = os.path.join(base, folder, "nodes.py")
                if os.path.isfile(path):
                    # nodes.py declares @dataclass on classes whose __module__ is
                    # resolved through sys.modules; dataclasses._is_type looks the
                    # module up there, so the module must be registered *before*
                    # exec_module or it raises 'NoneType' object has no attribute
                    # '__dict__'.  Register it under a unique name first.
                    mod_name = "xiaoneng_spectrum_moss_nodes"
                    spec = importlib.util.spec_from_file_location(mod_name, path)
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules[mod_name] = mod
                    try:
                        spec.loader.exec_module(mod)
                    except Exception:
                        sys.modules.pop(mod_name, None)
                        raise
                    node_cls = getattr(mod, "SpectrumMOSSImageAdaptive", None)
                    break
            if node_cls is not None:
                break
    if node_cls is None:
        raise RuntimeError("未找到 SpectrumMOSSImageAdaptive（内嵌 vendor_nodes 亦不可用）")
    return node_cls().patch(
        model, warmup_steps, detail_guard_steps, tail_actual_steps,
        post_guard_horizon_cap, window_size, flex_window, cache_device,
        debug, error_tolerance,
    )[0]


class _XiaonengImageBase:
    """Shared post-pass-1 pipeline: Krea2 refine -> colour -> contrast -> save.

    Both integrated workflows end with the identical chain, so it lives here
    once and is reused by ``xiaoneng_Qwen2.1`` and ``xiaoneng_Moss``.
    """

    # Krea2 second-pass defaults (identical in both workflows).
    KREA2_UNET = "Krea2\\Krea2-AingmixKrea2Kroma_v10_int8_convrot-★★★真实唯美高清.safetensors"
    KREA2_CLIP = "qwen3vl_4b_fp8_scaled.safetensors"
    KREA2_VAE = "qwen_image_vae.safetensors"
    KREA2_UPSCALE_METHOD = "bicubic"
    KREA2_UPSCALE = 1.2
    KREA2_STEPS = 8
    KREA2_CFG = 1.0
    KREA2_SAMPLER = "er_sde"
    KREA2_SCHEDULER = "beta"
    KREA2_START_STEP = 4
    KREA2_END_STEP = 99
    SAVE_PREFIX = "Krea2-2ST-%date:yyyyMMddhhmmss%"

    def _krea2_refine(self, first_image, positive_prompt, seed2,
                      unet_name, clip_name, vae_name,
                      unet_weight_dtype="default", clip_device="default",
                      upscale_method=None, upscale_by=None,
                      steps=None, cfg=None, sampler=None, scheduler=None,
                      start_step=None, end_step=None, denoise=None):
        """Krea2 second pass: encode first draft -> upscale -> KSamplerAdvanced.

        Mirrors the workflow tail: VAEEncode(first_image) -> LatentUpscaleBy ->
        KSamplerAdvanced(start 4 / end 99, er_sde + beta) -> VAEDecode.
        Every widget of the workflow's Krea2 chain is a parameter here, so the
        integrated node exposes exactly the same control points as the canvas.
        """
        krea_model = _load_unet(unet_name or self.KREA2_UNET, unet_weight_dtype)
        krea_clip = _load_clip(clip_name or self.KREA2_CLIP, "krea2", clip_device)
        krea_vae = _load_vae(vae_name or self.KREA2_VAE)

        positive = _clip_encode(krea_clip, positive_prompt)
        negative = _conditioning_zero_out(positive)

        latent = _vae_encode(krea_vae, first_image)
        latent = _latent_upscale_by(
            latent,
            upscale_method if upscale_method is not None else self.KREA2_UPSCALE_METHOD,
            upscale_by if upscale_by is not None else self.KREA2_UPSCALE,
        )

        refined_latent = _common_ksampler(
            krea_model,
            seed2,
            steps if steps is not None else self.KREA2_STEPS,
            cfg if cfg is not None else self.KREA2_CFG,
            sampler if sampler is not None else self.KREA2_SAMPLER,
            scheduler if scheduler is not None else self.KREA2_SCHEDULER,
            positive,
            negative,
            latent,
            denoise=denoise if denoise is not None else 1.0,
            disable_noise=False,
            start_step=start_step if start_step is not None else self.KREA2_START_STEP,
            last_step=end_step if end_step is not None else self.KREA2_END_STEP,
            force_full_denoise=True,
        )[0]
        refined = _vae_decode(krea_vae, refined_latent)
        return refined

    def _post_process(self, images):
        """v0.19.0: the simplified workflows removed the Colour Adjustment
        (GLSLShader) subgraph and the AdjustContrast node, so the refined
        image goes straight to save.  Kept as a pass-through so both nodes
        share the same call site."""
        return images

    def _finalise(self, images, save_prefix, prompt, extra_pnginfo,
                  clean_ram, clean_vram, sound_mode, sound_volume, sound_file):
        """Save + VRAM cleanup + notification sound.  Returns the UI dict."""
        saved = _save_images(images, save_prefix, prompt=prompt, extra_pnginfo=extra_pnginfo)
        _cleanup_vram(clean_ram, clean_vram)
        sound = {"mode": sound_mode, "volume": sound_volume, "file": sound_file}
        ui = dict(saved.get("ui", {}))
        ui["text"] = [f"小能图像整合完成：{save_prefix}（{images.shape[0]} 张）"]
        ui["sound"] = [sound]
        return ui


class xiaoneng_Qwen2_1(_XiaonengImageBase, io.ComfyNode):
    """Qwen Image 2.1 two-pass text-to-image, folded into a single node.

    Absorbs the simplified ``1.Qwen image 2.1.json``: ResolutionSelector ->
    Qwen 2.1 T2I subgraph (loaders + TextEncodeQwenImage21 + ManualSigmas/
    euler + QwenImage21Cache + SamplerCustomAdvanced + VAEDecode) -> VRAM
    cleanup -> Krea2 second pass -> SaveImage -> VRAM cleanup +
    notification sound.  (The simplified workflow removed the first-draft
    SaveImageAdvanced, the Colour Adjustment subgraph and AdjustContrast.)
    """

    @classmethod
    def define_schema(cls):
        from comfy_api.latest import io
        import comfy.samplers

        return io.Schema(
            node_id="xiaoneng_Qwen2.1",
            display_name="小能·Qwen2.1",
            category="xiaoneng/图像整合",
            is_output_node=True,
            description=(
                "Qwen Image 2.1 两阶段文生图（整合自 1.Qwen image 2.1.json）："
                "分辨率选择 -> Qwen2.1 一采（TextEncodeQwenImage21 + euler + ManualSigmas + KV缓存）"
                "-> 显存清理 -> Krea2 二采细化（1.2x 放大 + er_sde/beta）"
                "-> 保存 -> 显存清理 + 提示音（简化工作流：一采不存盘、无调色/对比度）。"
            ),
            inputs=[
                io.String.Input(
                    "prompt",
                    multiline=True,
                    default="",
                    tooltip="用户提示词（直接送入 TextEncodeQwenImage21 的正向条件）",
                ),
                io.Combo.Input(
                    "aspect_ratio",
                    options=list(ASPECT_RATIOS.keys()),
                    default="16:9 (Widescreen)",
                    tooltip="画幅比例（ResolutionSelector）",
                ),
                io.Float.Input("megapixels", default=2.0, min=0.1, max=16.0, step=0.01,
                               tooltip="目标百万像素（1.0 MP ≈ 1024x1024）"),
                io.Int.Input("multiple", default=8, min=8, max=128, step=4, advanced=True,
                             tooltip="宽高对齐到该倍数"),
                io.String.Input(
                    "unet_name",
                    default="Qwen2.1\\qwen_image_2.1_turbo_bf16.safetensors",
                    tooltip="一采扩散模型（models/diffusion_models）",
                ),
                io.Combo.Input("unet_weight_dtype", options=["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"],
                               default="default", advanced=True,
                               tooltip="一采 UNET 权重精度（UNETLoader weight_dtype）"),
                io.String.Input("clip_name", default="qwen3vl_8b_int8_convrot.safetensors",
                                tooltip="一采文本编码器（models/text_encoders）"),
                io.Combo.Input("clip_device", options=["default", "cpu"], default="default",
                               advanced=True,
                               tooltip="一采 CLIPLoader device：default 用显卡；cpu 把文本编码器放内存"),
                io.String.Input("vae_name", default="qwen_image_2.1_vae_bf16.safetensors",
                                tooltip="一采 VAE（models/vae）"),
                io.Combo.Input("cache_device", options=["auto", "gpu", "cpu", "off"], default="auto",
                               advanced=True,
                               tooltip="QwenImage21Cache：KV 缓存位置。auto=空闲显存优先、其次内存；"
                                       "cpu=放内存（预取，几乎不损失速度）；off=每步重算前缀（最慢但可排除缓存）"),
                io.Combo.Input("cache_dtype", options=["default", "int8", "int4"], default="default",
                               advanced=True,
                               tooltip="QwenImage21Cache：KV 缓存精度。default 无损；int8 缓存减半、精度约 bf16；"
                                       "int4 缓存四分之一、每步误差约翻倍"),
                io.String.Input(
                    "negative_prompt", multiline=True, default="",
                    tooltip="一采负面提示词（TextEncodeQwenImage21 negative_prompt，原工作流为空）",
                ),
                io.Int.Input("text_resolution", default=1024, min=0, max=4096, step=32, advanced=True,
                             tooltip="TextEncodeQwenImage21 resolution：参考图缩放到约该分辨率（原工作流 1024；"
                                     "本节点无参考图时仅影响占位）"),
                io.String.Input(
                    "sigmas", default=QWEN_TURBO_SIGMAS,
                    tooltip="ManualSigmas 手动 sigma 表（Qwen-Image-2.1-Turbo 8 步调度，逗号分隔）",
                ),
                io.Combo.Input("sampler_name", options=comfy.samplers.KSampler.SAMPLERS,
                               default="euler", advanced=True,
                               tooltip="一采采样器（KSamplerSelect，原工作流 euler）"),
                io.Float.Input("cfg", default=1.0, min=0.0, max=100.0, step=0.1, advanced=True,
                               tooltip="一采 CFG（CFGGuider，原工作流 1.0）"),
                io.Int.Input("seed", default=1010043240190629, min=0, max=0xFFFFFFFFFFFFFFFF,
                             control_after_generate=True, tooltip="一采随机种子（RandomNoise）"),
                io.Int.Input("seed2", default=1023341120218104, min=0, max=0xFFFFFFFFFFFFFFFF,
                             control_after_generate=True, tooltip="Krea2 二采随机种子"),
                io.String.Input("save_prefix", default=_XiaonengImageBase.SAVE_PREFIX,
                                tooltip="最终成图保存前缀（SaveImage filename_prefix，支持 %date:...% 令牌）"),
                io.String.Input("krea2_unet", default=_XiaonengImageBase.KREA2_UNET,
                                tooltip="二采扩散模型"),
                io.Combo.Input("krea2_unet_weight_dtype",
                               options=["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"],
                               default="default", advanced=True,
                               tooltip="二采 UNET 权重精度（UNETLoader weight_dtype）"),
                io.String.Input("krea2_clip", default=_XiaonengImageBase.KREA2_CLIP,
                                tooltip="二采文本编码器"),
                io.Combo.Input("krea2_clip_device", options=["default", "cpu"], default="default",
                               advanced=True,
                               tooltip="二采 CLIPLoader device（CLIPLoader device，原工作流 default）"),
                io.String.Input("krea2_vae", default=_XiaonengImageBase.KREA2_VAE,
                                tooltip="二采 VAE"),
                io.Combo.Input("krea2_upscale_method", options=LATENT_UPSCALE_METHODS,
                               default=_XiaonengImageBase.KREA2_UPSCALE_METHOD, advanced=True,
                               tooltip="二采 LatentUpscaleBy 缩放算法（原工作流 bicubic）"),
                io.Float.Input("krea2_upscale_by", default=_XiaonengImageBase.KREA2_UPSCALE,
                               min=0.01, max=8.0, step=0.01, advanced=True,
                               tooltip="二采 LatentUpscaleBy 放大倍数（原工作流 1.2）"),
                io.Int.Input("krea2_steps", default=_XiaonengImageBase.KREA2_STEPS, min=1, max=150,
                             step=1, advanced=True,
                             tooltip="二采 KSamplerAdvanced 步数（原工作流 8）"),
                io.Float.Input("krea2_cfg", default=_XiaonengImageBase.KREA2_CFG, min=0.0, max=100.0,
                               step=0.1, advanced=True,
                               tooltip="二采 KSamplerAdvanced CFG（原工作流 1.0）"),
                io.Combo.Input("krea2_sampler", options=comfy.samplers.KSampler.SAMPLERS,
                               default=_XiaonengImageBase.KREA2_SAMPLER, advanced=True,
                               tooltip="二采采样器（原工作流 er_sde）"),
                io.Combo.Input("krea2_scheduler", options=comfy.samplers.KSampler.SCHEDULERS,
                               default=_XiaonengImageBase.KREA2_SCHEDULER, advanced=True,
                               tooltip="二采调度器（原工作流 beta）"),
                io.Int.Input("krea2_start_step", default=_XiaonengImageBase.KREA2_START_STEP,
                             min=0, max=150, step=1, advanced=True,
                             tooltip="二采 KSamplerAdvanced 起始步（原工作流 4）"),
                io.Int.Input("krea2_end_step", default=_XiaonengImageBase.KREA2_END_STEP,
                             min=1, max=150, step=1, advanced=True,
                             tooltip="二采 KSamplerAdvanced 结束步（原工作流 99）"),
                io.Float.Input("krea2_denoise", default=1.0, min=0.0, max=1.0, step=0.01,
                               advanced=True,
                               tooltip="二采去噪强度（KSamplerAdvanced add_noise=enable 即 denoise=1.0）"),
                io.Boolean.Input("clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                                 tooltip="完成后执行 Python 垃圾回收"),
                io.Boolean.Input("clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                                 tooltip="完成后卸载模型并清空显存缓存"),
                io.Boolean.Input("clean_ram_1st", default=True, advanced=True,
                                 label_on="一采后内存清理", label_off="一采后内存清理",
                                 tooltip="一采完成后（VAEDecode 后、二采前）的 XB_VRAM_Cleanup：内存清理"),
                io.Boolean.Input("clean_vram_1st", default=True, advanced=True,
                                 label_on="一采后显存清理", label_off="一采后显存清理",
                                 tooltip="一采完成后（VAEDecode 后、二采前）的 XB_VRAM_Cleanup：显存清理"),
                io.Combo.Input("sound_mode", options=["always", "on empty queue"], default="always",
                               tooltip="提示音播放模式"),
                io.Float.Input("sound_volume", default=1.0, min=0.0, max=1.0, step=0.1,
                               tooltip="提示音音量"),
                io.String.Input("sound_file", default="notify.mp3",
                                tooltip="提示音文件名（js/assets/notify.mp3）"),
            ],
            outputs=[
                io.Image.Output(display_name="images"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
        )

    @classmethod
    def execute(cls, prompt, aspect_ratio, megapixels, multiple, unet_name,
                unet_weight_dtype, clip_name, clip_device, vae_name,
                cache_device, cache_dtype, negative_prompt, text_resolution,
                sigmas, sampler_name, cfg, seed, seed2,
                save_prefix,
                krea2_unet, krea2_unet_weight_dtype, krea2_clip, krea2_clip_device,
                krea2_vae, krea2_upscale_method, krea2_upscale_by,
                krea2_steps, krea2_cfg, krea2_sampler, krea2_scheduler,
                krea2_start_step, krea2_end_step, krea2_denoise,
                clean_ram, clean_vram, clean_ram_1st, clean_vram_1st,
                sound_mode, sound_volume, sound_file):
        from comfy_api.latest import io

        pipeline = cls()
        width, height = _resolve_size(aspect_ratio, megapixels, multiple)

        # Qwen2.1 Turbo 权重约 8GB：Basalt 等模型驻留显存时，DynamicVRAM 流式
        # 换入会产生灰白噪点图。提前把显存状况写入阶段日志，方便定位（不阻断生成）。
        try:
            import comfy.model_management as _mm
            _free_gb = _mm.get_free_memory() / (1024 ** 3)
            if _free_gb < 5.0:
                _emit_image_progress(
                    "vram_warning", "显存不足警告", phase="info",
                    msg=f"当前可用显存 {_free_gb:.1f} GB（建议 ≥5 GB）；请先卸载 Basalt 等驻留模型，否则可能出噪点图",
                )
        except Exception:
            pass

        _emit_image_progress("model_load", "模型加载", msg="一采 UNET / CLIP / VAE")
        model = _load_unet(unet_name, unet_weight_dtype)
        model = _apply_qwen_cache(model, cache_device, cache_dtype)
        clip = _load_clip(clip_name, "qwen_image", clip_device)
        vae = _load_vae(vae_name)

        # TextEncodeQwenImage21: no reference images in this workflow, so
        # keep_vision/prevent_empty_text match the node and negative_prompt is
        # the exposed widget (original workflow value: "").
        qwen_tokens = dict(images=[], keep_vision=True, prevent_empty_text=True)
        positive = _clip_encode(clip, prompt, **qwen_tokens)
        negative = _clip_encode(clip, negative_prompt, **qwen_tokens)
        latent = _empty_latent(width, height, 1,
                               channels=QWEN21_LATENT_CHANNELS,
                               downscale=QWEN21_DOWNSCALE)
        sigmas_tensor = _parse_sigmas(sigmas or QWEN_TURBO_SIGMAS)
        _emit_image_progress("first_sample", "一采进度", msg=f"Qwen2.1 Turbo · {width}×{height}")
        samples = _sample_with_sigmas(
            model, sigmas_tensor, None, positive, negative, cfg, latent,
            sampler_name, seed=seed,
        )
        first_image = _vae_decode(vae, samples)

        # Simplified workflow: the first-draft image is NOT saved to disk any
        # more (the old SaveImageAdvanced step was removed); it only flows into
        # the Krea2 second pass. The first-pass XB_VRAM_Cleanup is now
        # configurable via clean_ram_1st / clean_vram_1st.
        del model, clip, vae, samples
        _cleanup_vram(clean_ram_1st, clean_vram_1st)

        # v0.27.2: 二采正向条件与工作流对齐 —— 原工作流 Krea2 链的 CLIPTextEncode
        # text 为空串（纯图像驱动细化），此前整合时误传了用户提示词。
        _emit_image_progress("second_pass", "二采进度", msg="Krea2 图像驱动细化")
        refined = pipeline._krea2_refine(
            first_image, "", seed2, krea2_unet, krea2_clip, krea2_vae,
            unet_weight_dtype=krea2_unet_weight_dtype,
            clip_device=krea2_clip_device,
            upscale_method=krea2_upscale_method,
            upscale_by=krea2_upscale_by,
            steps=krea2_steps,
            cfg=krea2_cfg,
            sampler=krea2_sampler,
            scheduler=krea2_scheduler,
            start_step=krea2_start_step,
            end_step=krea2_end_step,
            denoise=krea2_denoise,
        )
        final = pipeline._post_process(refined)
        hidden = getattr(cls, "hidden", None)
        _emit_image_progress("save", "保存输出", msg=save_prefix or cls.SAVE_PREFIX)
        ui = pipeline._finalise(
            final, save_prefix or cls.SAVE_PREFIX,
            hidden.prompt if hidden else None,
            hidden.extra_pnginfo if hidden else None,
            clean_ram, clean_vram, sound_mode, sound_volume, sound_file,
        )
        _emit_image_progress("done", "生成完成", phase="done")
        return io.NodeOutput(final, ui=ui)


# ---------------------------------------------------------------------------
# v0.44.23 · Yield VRAM to Basalt before image generation
# ---------------------------------------------------------------------------
# On an 8 GB card Basalt-Ada keeps ~6.8 GB resident while loaded; a Qwen->MOSS
# switch inside ComfyUI then peaks past what is left and dxgmms2.sys crashes
# (four minidumps, all blaming the graphics memory manager). The director
# console calls this route right before submitting an image batch; Basalt
# lazy-loads again on the next LLM request, so nothing needs restoring by hand.
# A browser fetch cannot call :18510 directly (the Basalt command line carries
# no --cors-origin/--allowed-host, so foreign pages get 403), hence this
# same-origin relay. Any failure (Basalt not running, busy, timeout) is
# reported as {"status": "skip"} and never blocks the image run.
import asyncio as _asyncio
import urllib.error as _urllib_error
import urllib.request as _urllib_request

from aiohttp import web as _web
from server import PromptServer as _PromptServer


@_PromptServer.instance.routes.post("/xiaoneng/image_yield_basalt")
async def _xiaoneng_image_yield_basalt(request):
    """Best-effort: free Basalt-Ada's VRAM so ComfyUI's model switch fits."""
    loop = _asyncio.get_running_loop()

    def _post(url: str) -> dict:
        req = _urllib_request.Request(
            url, data=b"{}", method="POST",
            headers={"Content-Type": "application/json"},
        )
        with _urllib_request.urlopen(req, timeout=4) as resp:
            return {"status": "ok", "code": resp.status,
                    "body": resp.read(200).decode("utf-8", "replace")}

    def _call() -> dict:
        try:
            return _post("http://127.0.0.1:18510/v1/unload")
        except _urllib_error.HTTPError as exc:
            if exc.code == 404:  # older builds expose /unload without /v1
                try:
                    return _post("http://127.0.0.1:18510/unload")
                except Exception as exc2:
                    return {"status": "skip", "error": str(exc2)[:160]}
            return {"status": "skip", "error": f"HTTP {exc.code}"}
        except Exception as exc:
            return {"status": "skip", "error": str(exc)[:160]}

    result = await loop.run_in_executor(None, _call)
    return _web.json_response(result)


class xiaoneng_Moss(_XiaonengImageBase, io.ComfyNode):
    """MOSS-Image two-pass text-to-image, folded into a single node.

    Absorbs the simplified ``1.MOSS-Image.json``: ResolutionSelector ->
    MOSS pass 1 (UNETLoader + SpectrumMOSSImageAdaptive + KSampler
    [er_sde/simple, 25, 2.5] + EmptyLatentImage + CLIPLoader[moss_image] +
    CLIPTextEncode x2 + VAELoader[flux2-vae_small] + VAEDecode) -> VRAM
    cleanup -> Krea2 second pass -> SaveImage -> VRAM cleanup +
    notification sound.  (The simplified workflow removed the prompt-
    enhancement subgraph, the PreviewImage node, the Colour Adjustment
    subgraph and AdjustContrast.)
    """

    @classmethod
    def define_schema(cls):
        from comfy_api.latest import io
        import comfy.samplers

        return io.Schema(
            node_id="xiaoneng_Moss",
            display_name="小能·moss",
            category="xiaoneng/图像整合",
            is_output_node=True,
            description=(
                "MOSS-Image 两阶段文生图（整合自简化版 1.MOSS-Image.json）："
                "分辨率选择 -> SpectrumMOSS 自适应加速 + MOSS 一采（er_sde/simple, 25 步, CFG 2.5）"
                "-> 显存清理 -> Krea2 二采细化（1.2x 放大 + er_sde/beta）"
                "-> 保存 -> 显存清理 + 提示音（简化工作流：无提示词增强/预览/调色/对比度）。"
            ),
            inputs=[
                io.String.Input(
                    "prompt", multiline=True, default="",
                    tooltip="用户提示词（直接送入 CLIPTextEncode 的正向条件）",
                ),
                io.Combo.Input(
                    "aspect_ratio", options=list(ASPECT_RATIOS.keys()),
                    default="16:9 (Widescreen)", tooltip="画幅比例（ResolutionSelector）",
                ),
                io.Float.Input("megapixels", default=2.0, min=0.1, max=16.0, step=0.01,
                               tooltip="目标百万像素"),
                io.Int.Input("multiple", default=16, min=8, max=128, step=4, advanced=True,
                             tooltip="宽高对齐到该倍数"),
                io.String.Input("unet_name", default="Moss\\Moss-dirtyMoss_int8_convrot.safetensors",
                                tooltip="一采扩散模型（models/diffusion_models）"),
                io.Combo.Input("unet_weight_dtype", options=["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"],
                               default="default", advanced=True,
                               tooltip="一采 UNET 权重精度（UNETLoader weight_dtype）"),
                io.String.Input("clip_name", default="qwen3.5_9b_int8_convrot.safetensors",
                                tooltip="一采文本编码器（models/text_encoders）"),
                io.Combo.Input("clip_device", options=["default", "cpu"], default="default",
                               advanced=True,
                               tooltip="一采 CLIPLoader device：default 用显卡；cpu 把文本编码器放内存"),
                io.String.Input("vae_name", default="flux2-vae_small.safetensors",
                                tooltip="一采 VAE（models/vae）"),
                io.Int.Input("seed", default=666, min=0, max=0xFFFFFFFFFFFFFFFF,
                             control_after_generate=True, tooltip="一采随机种子（KSampler）"),
                io.Int.Input("steps", default=25, min=1, max=150, step=1, tooltip="一采采样步数"),
                io.Float.Input("cfg", default=2.5, min=0.0, max=100.0, step=0.1, tooltip="一采 CFG"),
                io.Combo.Input("sampler_name", options=comfy.samplers.KSampler.SAMPLERS,
                               default="er_sde", tooltip="一采采样器"),
                io.Combo.Input("scheduler", options=comfy.samplers.KSampler.SCHEDULERS,
                               default="simple", tooltip="一采调度器"),
                io.Float.Input("denoise", default=1.0, min=0.0, max=1.0, step=0.01,
                               tooltip="一采去噪强度"),
                io.String.Input("negative_prompt", multiline=True, default=MOSS_NEGATIVE_PROMPT,
                                tooltip="一采负面提示词"),
                # --- SpectrumMOSSImageAdaptive adaptive scheduler (原工作流控件值) ---
                io.Int.Input("spectrum_warmup_steps", default=7, min=0, max=64, step=1, advanced=True,
                             tooltip="Spectrum：热身步数，这些步始终跑完整 transformer。越高越稳、越低越快"),
                io.Int.Input("spectrum_detail_guard_steps", default=1, min=0, max=32, step=1, advanced=True,
                             tooltip="Spectrum：热身后受保护步数，两次真实刷新之间最多允许一次预测"),
                io.Int.Input("spectrum_tail_actual_steps", default=1, min=0, max=16, step=1, advanced=True,
                             tooltip="Spectrum：结尾始终跑完整 transformer 的步数，保住后期细节"),
                io.Int.Input("spectrum_post_guard_cap", default=2, min=1, max=16, step=1, advanced=True,
                             tooltip="Spectrum：细节保护之后允许的最大连续预测步数"),
                io.Float.Input("spectrum_window_size", default=2.0, min=1.0, max=16.0, step=0.25, advanced=True,
                               tooltip="Spectrum：下次完整刷新前的初始预测预算"),
                io.Float.Input("spectrum_flex_window", default=0.5, min=0.0, max=8.0, step=0.05, advanced=True,
                               tooltip="Spectrum：成功刷新后预测预算的增长速度"),
                io.Combo.Input("spectrum_cache_device", options=["main_device", "offload_device", "cpu"],
                               default="main_device", advanced=True,
                               tooltip="Spectrum：真实隐状态历史的存放位置。main_device 最快但占显存"),
                io.Boolean.Input("spectrum_debug", default=True, label_on="Spectrum 调试", label_off="Spectrum 调试",
                                 advanced=True,
                                 tooltip="Spectrum：在控制台打印自适应决策、p95/p99 预测误差与最终实际/预测计数"),
                io.Float.Input("spectrum_error_tolerance", default=0.75, min=0.75, max=1.5, step=0.05, advanced=True,
                               tooltip="Spectrum：预测误差容忍度。越高越快但风险越大"),
                io.Int.Input("seed2", default=1023341120218104, min=0, max=0xFFFFFFFFFFFFFFFF,
                             control_after_generate=True, tooltip="Krea2 二采随机种子"),
                io.String.Input("save_prefix", default=_XiaonengImageBase.SAVE_PREFIX,
                                tooltip="最终成图保存前缀（SaveImage filename_prefix，支持 %date:...% 令牌）"),
                io.String.Input("krea2_unet", default=_XiaonengImageBase.KREA2_UNET,
                                tooltip="二采扩散模型"),
                io.Combo.Input("krea2_unet_weight_dtype",
                               options=["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"],
                               default="default", advanced=True,
                               tooltip="二采 UNET 权重精度（UNETLoader weight_dtype）"),
                io.String.Input("krea2_clip", default=_XiaonengImageBase.KREA2_CLIP,
                                tooltip="二采文本编码器"),
                io.Combo.Input("krea2_clip_device", options=["default", "cpu"], default="default",
                               advanced=True,
                               tooltip="二采 CLIPLoader device（CLIPLoader device，原工作流 default）"),
                io.String.Input("krea2_vae", default=_XiaonengImageBase.KREA2_VAE,
                                tooltip="二采 VAE"),
                io.Combo.Input("krea2_upscale_method", options=LATENT_UPSCALE_METHODS,
                               default=_XiaonengImageBase.KREA2_UPSCALE_METHOD, advanced=True,
                               tooltip="二采 LatentUpscaleBy 缩放算法（原工作流 bicubic）"),
                io.Float.Input("krea2_upscale_by", default=_XiaonengImageBase.KREA2_UPSCALE,
                               min=0.01, max=8.0, step=0.01, advanced=True,
                               tooltip="二采 LatentUpscaleBy 放大倍数（原工作流 1.2）"),
                io.Int.Input("krea2_steps", default=_XiaonengImageBase.KREA2_STEPS, min=1, max=150,
                             step=1, advanced=True,
                             tooltip="二采 KSamplerAdvanced 步数（原工作流 8）"),
                io.Float.Input("krea2_cfg", default=_XiaonengImageBase.KREA2_CFG, min=0.0, max=100.0,
                               step=0.1, advanced=True,
                               tooltip="二采 KSamplerAdvanced CFG（原工作流 1.0）"),
                io.Combo.Input("krea2_sampler", options=comfy.samplers.KSampler.SAMPLERS,
                               default=_XiaonengImageBase.KREA2_SAMPLER, advanced=True,
                               tooltip="二采采样器（原工作流 er_sde）"),
                io.Combo.Input("krea2_scheduler", options=comfy.samplers.KSampler.SCHEDULERS,
                               default=_XiaonengImageBase.KREA2_SCHEDULER, advanced=True,
                               tooltip="二采调度器（原工作流 beta）"),
                io.Int.Input("krea2_start_step", default=_XiaonengImageBase.KREA2_START_STEP,
                             min=0, max=150, step=1, advanced=True,
                             tooltip="二采 KSamplerAdvanced 起始步（原工作流 4）"),
                io.Int.Input("krea2_end_step", default=_XiaonengImageBase.KREA2_END_STEP,
                             min=1, max=150, step=1, advanced=True,
                             tooltip="二采 KSamplerAdvanced 结束步（原工作流 99）"),
                io.Float.Input("krea2_denoise", default=1.0, min=0.0, max=1.0, step=0.01,
                               advanced=True,
                               tooltip="二采去噪强度（KSamplerAdvanced add_noise=enable 即 denoise=1.0）"),
                io.Boolean.Input("clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                                 tooltip="完成后执行 Python 垃圾回收"),
                io.Boolean.Input("clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                                 tooltip="完成后卸载模型并清空显存缓存"),
                io.Boolean.Input("clean_ram_1st", default=True, advanced=True,
                                 label_on="一采后内存清理", label_off="一采后内存清理",
                                 tooltip="一采完成后（VAEDecode 后、二采前）的 XB_VRAM_Cleanup：内存清理"),
                io.Boolean.Input("clean_vram_1st", default=True, advanced=True,
                                 label_on="一采后显存清理", label_off="一采后显存清理",
                                 tooltip="一采完成后（VAEDecode 后、二采前）的 XB_VRAM_Cleanup：显存清理"),
                io.Combo.Input("sound_mode", options=["always", "on empty queue"], default="always",
                               tooltip="提示音播放模式"),
                io.Float.Input("sound_volume", default=1.0, min=0.0, max=1.0, step=0.1,
                               tooltip="提示音音量"),
                io.String.Input("sound_file", default="notify.mp3",
                                tooltip="提示音文件名（js/assets/notify.mp3）"),
            ],
            outputs=[
                io.Image.Output(display_name="images"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
        )

    @classmethod
    def execute(cls, prompt, aspect_ratio, megapixels, multiple,
                unet_name, unet_weight_dtype, clip_name, clip_device, vae_name,
                seed, steps, cfg,
                sampler_name, scheduler, denoise, negative_prompt,
                spectrum_warmup_steps, spectrum_detail_guard_steps,
                spectrum_tail_actual_steps, spectrum_post_guard_cap,
                spectrum_window_size, spectrum_flex_window, spectrum_cache_device,
                spectrum_debug, spectrum_error_tolerance,
                seed2, save_prefix,
                krea2_unet, krea2_unet_weight_dtype, krea2_clip, krea2_clip_device,
                krea2_vae, krea2_upscale_method, krea2_upscale_by,
                krea2_steps, krea2_cfg, krea2_sampler, krea2_scheduler,
                krea2_start_step, krea2_end_step, krea2_denoise,
                clean_ram, clean_vram, clean_ram_1st, clean_vram_1st,
                sound_mode, sound_volume, sound_file):
        from comfy_api.latest import io

        pipeline = cls()
        width, height = _resolve_size(aspect_ratio, megapixels, multiple)

        _emit_image_progress("model_load", "模型加载", msg="MOSS UNET / Spectrum / CLIP / VAE")
        model = _apply_moss_spectrum(
            _load_unet(unet_name, unet_weight_dtype),
            warmup_steps=spectrum_warmup_steps,
            detail_guard_steps=spectrum_detail_guard_steps,
            tail_actual_steps=spectrum_tail_actual_steps,
            post_guard_horizon_cap=spectrum_post_guard_cap,
            window_size=spectrum_window_size,
            flex_window=spectrum_flex_window,
            cache_device=spectrum_cache_device,
            debug=int(spectrum_debug),
            error_tolerance=spectrum_error_tolerance,
        )
        clip = _load_clip(clip_name, "moss_image", clip_device)
        vae = _load_vae(vae_name)

        # Simplified workflow: prompt enhancement subgraph removed; the
        # user prompt goes straight into CLIPTextEncode (positive).
        positive = _clip_encode(clip, prompt)
        negative = _clip_encode(clip, negative_prompt)
        latent = _empty_latent(width, height, 1,
                               channels=MOSS_LATENT_CHANNELS,
                               downscale=MOSS_DOWNSCALE)
        _emit_image_progress("first_sample", "一采进度", msg=f"MOSS · {width}×{height} · {steps} 步")
        first_samples = _common_ksampler(
            model, seed, steps, cfg, sampler_name, scheduler,
            positive, negative, latent, denoise=denoise,
        )[0]
        first_image = _vae_decode(vae, first_samples)
        # Simplified workflow: the first-draft preview is no longer saved
        # (PreviewImage removed); it only flows into the Krea2 second pass.
        del model, clip, vae, first_samples
        _cleanup_vram(clean_ram_1st, clean_vram_1st)

        # v0.27.3: 二采正向条件与工作流对齐 —— 原工作流 Krea2 链的 CLIPTextEncode
        # text 为空串（纯图像驱动细化），此前整合时误传了用户提示词。
        _emit_image_progress("second_pass", "二采进度", msg="Krea2 图像驱动细化")
        refined = pipeline._krea2_refine(
            first_image, "", seed2, krea2_unet, krea2_clip, krea2_vae,
            unet_weight_dtype=krea2_unet_weight_dtype,
            clip_device=krea2_clip_device,
            upscale_method=krea2_upscale_method,
            upscale_by=krea2_upscale_by,
            steps=krea2_steps,
            cfg=krea2_cfg,
            sampler=krea2_sampler,
            scheduler=krea2_scheduler,
            start_step=krea2_start_step,
            end_step=krea2_end_step,
            denoise=krea2_denoise,
        )
        final = pipeline._post_process(refined)
        hidden = getattr(cls, "hidden", None)
        _emit_image_progress("save", "保存输出", msg=save_prefix or cls.SAVE_PREFIX)
        ui = pipeline._finalise(
            final, save_prefix or cls.SAVE_PREFIX,
            hidden.prompt if hidden else None,
            hidden.extra_pnginfo if hidden else None,
            clean_ram, clean_vram, sound_mode, sound_volume, sound_file,
        )
        _emit_image_progress("done", "生成完成", phase="done")
        return io.NodeOutput(final, ui=ui)


# ---------------------------------------------------------------------------
# xiaoneng_ReferenceImageGen — Krea2 参考生图四视图（吸收 Krea2 四视图 v2.json）
# ---------------------------------------------------------------------------
# 原工作流 17 节点链路（逐字照抄控件值，节点与参数一一对应）：
#   ResolutionSelector(3:4 / 2MP / multiple 8)    [输出 width/height 同时驱动 EmptySD3LatentImage 与 ImageResizeKJv2]
#   -> LoadImage「images (3).jpg」(Body Reference)
#   -> ImageResizeKJv2(width/height 来自 ResolutionSelector / lanczos / resize / 0,0,0 / center / 2 / cpu)
#   -> VAEEncode(resized, vae)                    [source_latent]
#   -> Krea2EditGroundedEncode(中文四视图提示词, grounding_px=0, image=resized)  [positive]
#   -> Krea2EditGroundedEncode("" , grounding_px=768, image=resized)             [negative]
#   -> EmptySD3LatentImage(width, height, 1)      [target latent, 16ch/8x]
#   -> UNETLoader(Krea2-AingmixKrea2Kroma_v10_int8_convrot, default)
#   -> LoraLoaderModelOnly(QuadView_krea2_v1.safetensors, 1.2)
#   -> Krea2EditModelPatch(model, source_latent, ref_boost=1, ref_boost_a=1,
#                          fit_mode=fit, vae, source_image=resized)
#   -> KSampler(seed 698294903734716 / randomize / 8 / cfg 1 / euler / simple / denoise 1)
#   -> VAEDecode -> SaveImage(krea2_identity_edit)
#   -> XB_VRAM_Cleanup(true, true) + PlaySound|pysssss(always, 1, notify.mp3)
# 原工作流节点 24 的中文四视图提示词（Krea2EditGroundedEncode positive，逐字照抄）。
XIAONENG_REFIMG_QUADVIEW_PROMPT_ZH = (
    "将参考图中的主要人物生成一张3:4的白底角色设定图。\n"
    "人物的身份、外貌、发型、服装及配饰严格参考提供图片。\n"
    "真实电影剧照实拍质感，真实相机拍摄（非CG、非渲染、非AI生成感），\n"
    "PBR超写实，可见清晰毛孔与皮肤纹理、细小汗毛。\n"
    "画面分为上下两个区域，纯白背景，画面中不要分割线、字母、编号或任何文字标注： \n"
    "上部1/3分为面部特写二个视图，依次展示正面、左侧90度。\n"
    "下部2/3分为全身三视图，依次展示正面全身到颈部**无头部**、左侧90度全身到颈部**无头部**、背面全身**有头部**。\n"
    "使用干净、均匀的摄影棚灯光，正常色温与白平衡，人物肤色自然准确。"
)

def _image_file_options():
    """LoadImage-style combo options: image files in the input dir."""
    import folder_paths

    input_dir = folder_paths.get_input_directory()
    os.makedirs(input_dir, exist_ok=True)
    files = folder_paths.filter_files_content_types(os.listdir(input_dir), ["image"])
    return sorted(files)


def _load_image_tensor(image_name: str):
    """LoadImage.load_image equivalent -> IMAGE tensor (B,H,W,C)."""
    import folder_paths
    import numpy as np
    from PIL import Image, ImageOps, ImageSequence

    image_path = folder_paths.get_annotated_filepath(image_name)

    import comfy.model_management
    from comfy_api.latest import InputImpl

    dtype = comfy.model_management.intermediate_dtype()
    device = comfy.model_management.intermediate_device()

    components = InputImpl.VideoFromFile(image_path).get_components()
    if components.images.shape[0] > 0:
        return components.images.to(device=device, dtype=dtype)

    img = Image.open(image_path)
    output_images = []
    w, h = None, None
    for i in ImageSequence.Iterator(img):
        i = ImageOps.exif_transpose(i)
        image = i.convert("RGB")
        if len(output_images) == 0:
            w = image.size[0]
            h = image.size[1]
        if image.size[0] != w or image.size[1] != h:
            continue
        image = np.array(image).astype(np.float32) / 255.0
        image = torch.from_numpy(image)[None,]
        output_images.append(image.to(dtype=dtype))
    return torch.cat(output_images, dim=0).to(device=device, dtype=dtype)


def _resize_image_kj(image, width, height, upscale_method, keep_proportion,
                     pad_color, crop_position, divisible_by, device):
    """ImageResizeKJv2.resize equivalent (keep_proportion='resize' path).

    原工作流 keep_proportion="resize"：按较小缩放比等比缩放到目标框内，
    再对齐 divisible_by，最后 common_upscale。pad/crop 等其它分支原工作流未用，
    这里只复刻 "resize" 与 "stretch" 两个常用分支，其余按 "resize" 处理。
    """
    import comfy.utils

    B, H, W, C = image.shape
    if device == "gpu":
        import comfy.model_management
        device = comfy.model_management.get_torch_device()
    else:
        device = torch.device("cpu")

    if keep_proportion == "resize" and width != 0 and height != 0:
        ratio = min(width / W, height / H)
        new_width = round(W * ratio)
        new_height = round(H * ratio)
        width, height = new_width, new_height
    elif width == 0:
        width = W
    elif height == 0:
        height = H

    if divisible_by and divisible_by > 1:
        width = width - (width % divisible_by)
        height = height - (height % divisible_by)

    image = image.to(device)
    out = comfy.utils.common_upscale(image.movedim(-1, 1), width, height, upscale_method, "disabled")
    return out.movedim(1, -1)


def _call_node_method(class_name, method, **kwargs):
    """调用已注册节点的指定方法（V1/V3 均适用），返回结果元组。"""
    import inspect

    import nodes as comfy_nodes

    cls = comfy_nodes.NODE_CLASS_MAPPINGS.get(class_name)
    if cls is None:
        raise RuntimeError(f"[小能参考生图] 找不到依赖节点 {class_name}（请确认对应插件已安装）")
    fn = getattr(cls(), method)
    signature = inspect.signature(fn)
    params = signature.parameters
    has_var_keyword = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    filtered = {k: v for k, v in kwargs.items() if has_var_keyword or k in params}
    result = fn(**filtered)
    args = getattr(result, "args", None)
    if args is not None:
        return tuple(args)
    if isinstance(result, dict):
        return tuple(result.get("result", ()))
    if isinstance(result, tuple):
        return result
    return (result,)


class xiaoneng_ReferenceImageGen(_XiaonengImageBase, io.ComfyNode):
    """Krea2 参考生图四视图，折叠自「Krea2 四视图 v2.json」（17 节点）。

    单参考图 -> 四视图角色设定图：ResolutionSelector 定分辨率 -> LoadImage 读参考图
    -> ImageResizeKJv2 缩放到目标框 -> VAEEncode 得 source_latent ->
    Krea2EditGroundedEncode 正/负向 grounding 编码 -> EmptySD3LatentImage 目标 latent
    -> UNETLoader + LoraLoaderModelOnly(QuadView) + Krea2EditModelPatch(像素通路)
    -> KSampler -> VAEDecode -> SaveImage -> XB_VRAM_Cleanup + PlaySound。
    """

    @classmethod
    def define_schema(cls):
        import comfy.samplers

        return io.Schema(
            node_id="xiaoneng_ReferenceImageGen",
            display_name="小能·参考生图",
            category="xiaoneng/视频整合",
            is_output_node=True,
            description=(
                "Krea2 参考生图四视图（整合自 Krea2 四视图 v2.json）："
                "读参考图 -> 缩放 -> Krea2Edit grounded 编码 + 像素通路 patch"
                "-> KSampler(euler/simple/8步) -> 保存四视图角色设定图 -> 清理 + 提示音。"
            ),
            inputs=[
                io.Combo.Input(
                    "image",
                    options=_image_file_options(),
                    default="images (3).jpg",
                    upload=io.UploadType.image,
                    tooltip="参考图（原工作流 LoadImage「images (3).jpg」Body Reference）；可用输入框右侧按钮直接上传。",
                ),
                io.Combo.Input(
                    "aspect_ratio",
                    options=list(ASPECT_RATIOS.keys()),
                    default="3:4 (Portrait Standard)",
                    tooltip="画幅比例（ResolutionSelector，原工作流 3:4 Portrait Standard）",
                ),
                io.Float.Input("megapixels", default=2.0, min=0.1, max=16.0, step=0.01,
                               tooltip="目标百万像素（ResolutionSelector，原工作流 2.0）"),
                io.Int.Input("multiple", default=8, min=8, max=128, step=4,
                             tooltip="宽高对齐到该倍数（ResolutionSelector，原工作流 8）"),
                io.String.Input(
                    "prompt_zh", multiline=True, default=XIAONENG_REFIMG_QUADVIEW_PROMPT_ZH,
                    tooltip="四视图中文提示词（原工作流节点 24 Krea2EditGroundedEncode 正向，逐字照抄）。",
                ),
                io.String.Input(
                    "negative_prompt", multiline=True, default="",
                    tooltip="负向提示词（原工作流节点 22 为空）。",
                ),
                io.String.Input("unet_name",
                                default=_XiaonengImageBase.KREA2_UNET,
                                tooltip="扩散模型（UNETLoader，原工作流 Krea2-AingmixKrea2Kroma_v10_int8_convrot）"),
                io.Combo.Input("unet_weight_dtype",
                               options=["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"],
                               default="default", advanced=True,
                               tooltip="UNET 权重精度（UNETLoader weight_dtype，原工作流 default）"),
                io.String.Input("clip_name", default=_XiaonengImageBase.KREA2_CLIP,
                                tooltip="文本编码器（CLIPLoader，原工作流 qwen3vl_4b_fp8_scaled）"),
                io.Combo.Input("clip_device", options=["default", "cpu"], default="default",
                               advanced=True, tooltip="CLIPLoader device（原工作流 default）"),
                io.String.Input("vae_name", default=_XiaonengImageBase.KREA2_VAE,
                                tooltip="VAE（VAELoader，原工作流 qwen_image_vae）"),
                io.String.Input("lora_name", default="QuadView_krea2_v1.safetensors",
                                tooltip="LoRA（LoraLoaderModelOnly，原工作流 QuadView_krea2_v1）"),
                io.Float.Input("lora_strength", default=1.2, min=0.0, max=10.0, step=0.01,
                               tooltip="LoRA 强度（原工作流 1.2）"),
                io.Combo.Input("resize_method",
                               options=["nearest-exact", "bilinear", "area", "bicubic", "lanczos"],
                               default="lanczos",
                               tooltip="缩放算法（ImageResizeKJv2 upscale_method，原工作流 lanczos）"),
                io.Combo.Input("resize_keep_proportion",
                               options=["stretch", "resize", "pad", "crop"],
                               default="resize",
                               tooltip="保持比例模式（ImageResizeKJv2 keep_proportion，原工作流 resize）"),
                io.Int.Input("grounding_px", default=0, min=0, max=4096, step=64,
                             tooltip="grounded encode 送入 VLM 的参考图最长边（原工作流节点 24 为 0=原生分辨率；"
                                     "负向节点固定 768）"),
                io.Float.Input("ref_boost", default=1.0, min=0.0, max=1000.0, step=0.01,
                               tooltip="参考保真度（Krea2EditModelPatch ref_boost，原工作流 1.0）"),
                io.Float.Input("ref_boost_a", default=1.0, min=0.0, max=1000.0, step=0.01,
                               tooltip="第二参考保真度（Krea2EditModelPatch ref_boost_a，原工作流 1.0）"),
                io.Combo.Input("fit_mode", options=["fit", "crop (legacy)"], default="fit",
                               tooltip="参考图适配模式（Krea2EditModelPatch fit_mode，原工作流 fit）"),
                io.Int.Input("seed", default=698294903734716, min=0, max=0xFFFFFFFFFFFFFFFF,
                             control_after_generate=True,
                             tooltip="随机种子（KSampler，原工作流 698294903734716 randomize）"),
                io.Int.Input("steps", default=8, min=1, max=150, step=1,
                             tooltip="采样步数（KSampler，原工作流 8）"),
                io.Float.Input("cfg", default=1.0, min=0.0, max=100.0, step=0.1,
                               tooltip="CFG（KSampler，原工作流 1）"),
                io.Combo.Input("sampler_name", options=comfy.samplers.KSampler.SAMPLERS,
                               default="euler", tooltip="采样器（KSampler，原工作流 euler）"),
                io.Combo.Input("scheduler", options=comfy.samplers.KSampler.SCHEDULERS,
                               default="simple", tooltip="调度器（KSampler，原工作流 simple）"),
                io.Float.Input("denoise", default=1.0, min=0.0, max=1.0, step=0.01,
                               tooltip="去噪强度（KSampler，原工作流 1）"),
                io.String.Input("save_prefix", default="krea2_identity_edit",
                                tooltip="保存前缀（SaveImage filename_prefix，原工作流 krea2_identity_edit）"),
                io.Boolean.Input("clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                                 tooltip="完成后执行 Python 垃圾回收（XB_VRAM_Cleanup）"),
                io.Boolean.Input("clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                                 tooltip="完成后卸载模型并清空显存缓存（XB_VRAM_Cleanup）"),
                io.Combo.Input("sound_mode", options=["always", "on empty queue"], default="always",
                               tooltip="提示音播放模式（PlaySound，原工作流 always）"),
                io.Float.Input("sound_volume", default=1.0, min=0.0, max=1.0, step=0.1,
                               tooltip="提示音音量（原工作流 1）"),
                io.String.Input("sound_file", default="notify.mp3",
                                tooltip="提示音文件名（js/assets/notify.mp3）"),
            ],
            outputs=[
                io.Image.Output(display_name="images"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
        )

    @classmethod
    def execute(cls, image, aspect_ratio, megapixels, multiple,
                prompt_zh, negative_prompt,
                unet_name, unet_weight_dtype, clip_name, clip_device, vae_name,
                lora_name, lora_strength,
                resize_method, resize_keep_proportion,
                grounding_px, ref_boost, ref_boost_a, fit_mode,
                seed, steps, cfg, sampler_name, scheduler, denoise,
                save_prefix, clean_ram, clean_vram,
                sound_mode, sound_volume, sound_file):
        from comfy_api.latest import io

        width, height = _resolve_size(aspect_ratio, megapixels, multiple)

        # ① 参考图（LoadImage「images (3).jpg」）
        ref_image = _load_image_tensor(image)

        # ② 缩放参考图（ImageResizeKJv2 宽高直接取 ResolutionSelector 输出，与原工作流连线一致）
        resized = _resize_image_kj(ref_image, width, height,
                                   resize_method, resize_keep_proportion,
                                   "0, 0, 0", "center", 2, "cpu")

        # ③ 加载模型（UNETLoader + LoraLoaderModelOnly）
        _emit_image_progress("model_load", "模型加载", msg="Krea2 UNET / LoRA / CLIP / VAE")
        model = _load_unet(unet_name, unet_weight_dtype)
        model = _load_lora_model_only(model, lora_name, lora_strength)

        # ④ VAE + CLIP（VAELoader / CLIPLoader[krea2]）
        vae = _load_vae(vae_name)
        clip = _load_clip(clip_name, "krea2", clip_device)

        # ⑤ source_latent（VAEEncode(resized, vae)）
        # vae.encode 期望 (B,H,W,C)，内部自行 movedim(-1,1)；resized 已是 (B,H,W,C)。
        source_latent = {"samples": vae.encode(resized)}

        # ⑥ grounded encode：正向（中文四视图提示词, grounding_px）+ 负向（空, 768）
        try:
            from .vendor_nodes import krea2edit
        except Exception:
            import importlib
            krea2edit = importlib.import_module("custom_nodes.comfyui-krea2edit")
        grounded = krea2edit.Krea2EditGroundedEncode()
        positive = grounded.encode(clip, prompt_zh, image=resized,
                                   grounding_px=grounding_px)[0]
        negative = grounded.encode(clip, negative_prompt, image=resized,
                                   grounding_px=768)[0]

        # ⑦ 目标 latent（EmptySD3LatentImage 16ch/8x）
        import comfy.model_management
        target_latent = {"samples": torch.zeros(
            [1, 16, height // 8, width // 8],
            device=comfy.model_management.intermediate_device(),
            dtype=comfy.model_management.intermediate_dtype()),
            "downscale_ratio_spacial": 8}

        # ⑧ Krea2EditModelPatch（像素通路：vae + source_image, fit_mode=fit）
        patch_node = krea2edit.Krea2EditModelPatch()
        model = patch_node.patch(
            model, source_latent, ref_boost=ref_boost, ref_boost_a=ref_boost_a,
            fit_mode=fit_mode, vae=vae, source_image=resized,
        )[0]

        # ⑨ KSampler（euler/simple/8步/cfg1/denoise1）
        _emit_image_progress("first_sample", "参考生图采样", msg=f"参考图 {width}×{height} · {steps} 步")
        samples = _common_ksampler(
            model, seed, steps, cfg, sampler_name, scheduler,
            positive, negative, target_latent, denoise=denoise,
        )[0]

        # ⑩ VAEDecode
        final = _vae_decode(vae, samples)

        # ⑪ 保存 + 清理 + 提示音
        _emit_image_progress("save", "保存输出", msg=save_prefix or "krea2_identity_edit")
        hidden = getattr(cls, "hidden", None)
        pipeline = cls()
        ui = pipeline._finalise(
            final, save_prefix or "krea2_identity_edit",
            hidden.prompt if hidden else None,
            hidden.extra_pnginfo if hidden else None,
            clean_ram, clean_vram, sound_mode, sound_volume, sound_file,
        )
        _emit_image_progress("done", "生成完成", phase="done")
        return io.NodeOutput(final, ui=ui)
