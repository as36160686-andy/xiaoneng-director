"""Built-in ComfyUI-only accelerator patches for the xiaoneng director.

The director canvas used to carry three external plugin nodes for the
ComfyUI engine:

* ``MiniMaxH3TeaCache``   (custom_nodes/ComfyUI-MiniMaxH3-TeaCache)
* ``PathchSageAttentionKJ`` (custom_nodes/comfyui-kjnodes)
* ``BlockSparseAttention``  (ComfyUI core, comfy_extras/nodes_sparse_attention)

They are now implemented (or imported) inside this plugin so the canvas only
ever shows the director nodes plus the user's save-video node. The three
patches are applied in the same order — TeaCache -> SageAttention ->
BlockSparseAttention — and keep the exact same runtime markers so the Tela
eligibility whitelist (``tela_handoff._is_known_teacache_wrapper`` /
``_is_known_block_sparse_patches``) keeps recognising them:

* the TeaCache unet wrapper carries ``_teacache_wrapper = True``;
* the block-sparse patch installs ``patches_replace["dit"][("double_block", i)]``
  plus the ``block_sparse_attention`` callbacks (done by the core helper).

SageAttention sets ``transformer_options["optimized_attention_override"]``,
which the Tela gate never inspects, so it stays eligible either way.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

log = logging.getLogger("xiaoneng_director.accelerators")


# ---------------------------------------------------------------------------
# TeaCache — cross-step output reuse (v0.10.9 constants, kept identical).
# ---------------------------------------------------------------------------

class _TeaCacheState:
    """Rolling state kept across timesteps for a single sampling run.

    Mirrors ``ComfyUI-MiniMaxH3-TeaCache/teacache.TeaCacheState`` including the
    multi-segment guard (timestep jumps up -> fresh window) and the SelfLift
    resolution guard (latent shape change -> fresh window).
    """

    __slots__ = (
        "step_idx", "prev_input", "prev_output", "accumulated",
        "reuse_count", "real_count", "last_timestep",
    )

    def __init__(self) -> None:
        self.step_idx = 0
        self.prev_input = None
        self.prev_output = None
        self.accumulated = 0.0
        self.reuse_count = 0
        self.real_count = 0
        self.last_timestep = None

    def reset(self, keep_timestep: bool = True) -> None:
        self.step_idx = 0
        self.prev_input = None
        self.prev_output = None
        self.accumulated = 0.0
        self.reuse_count = 0
        self.real_count = 0
        if not keep_timestep:
            self.last_timestep = None


def _rel_l1(current, previous) -> float:
    """Relative L1 distance between two tensors (inf on shape mismatch)."""
    import torch

    if tuple(current.shape) != tuple(previous.shape):
        return float("inf")
    diff = (current.float() - previous.float()).abs().mean()
    ref = previous.float().abs().mean().clamp(min=1e-8)
    return (diff / ref).item()


def _should_reuse(state: _TeaCacheState, current_input, thresh: float,
                  start_step: int, end_step: int, total_steps: int) -> bool:
    step = state.step_idx
    if state.prev_output is None or state.prev_input is None:
        return False
    if step < start_step:
        return False
    effective_end = end_step if end_step >= 0 else total_steps + end_step
    if step >= effective_end:
        return False
    delta = _rel_l1(current_input, state.prev_input)
    state.accumulated += delta
    if state.accumulated < thresh:
        return True
    state.accumulated = 0.0
    return False


def _make_teacache_wrapper(state: _TeaCacheState, thresh: float,
                           start_step: int, end_step: int,
                           total_steps: int) -> Callable[..., Any]:
    """A ``unet_wrapper_function`` compatible with ModelPatcher."""

    def wrapper(apply_model, args):
        x = args["input"]
        timestep = args.get("timestep")
        if timestep is not None:
            try:
                if hasattr(timestep, "detach"):
                    t_val = float(timestep.detach().reshape(-1)[0].item())
                else:
                    t_val = float(timestep)
                prev_t = getattr(state, "last_timestep", None)
                if prev_t is not None and t_val > prev_t + 50.0:
                    state.reset()
                state.last_timestep = t_val
            except Exception:
                pass

        if state.prev_input is not None and tuple(x.shape) != tuple(state.prev_input.shape):
            state.reset()

        if _should_reuse(state, x, thresh, start_step, end_step, total_steps):
            state.reuse_count += 1
            state.step_idx += 1
            return state.prev_output

        output = apply_model(x, args["timestep"], **args["c"])
        state.prev_input = x.detach()
        state.prev_output = output.detach()
        state.real_count += 1
        state.step_idx += 1
        return output

    # The Tela whitelist recognises this tag (tela_handoff._is_known_teacache_wrapper).
    wrapper._teacache_wrapper = True
    return wrapper


def apply_teacache(model, *, rel_l1_thresh: float = 0.08,
                   start_step: int = 2, end_step: int = -2,
                   total_steps: int = 8):
    """Patch ``model`` so TeaCache decides reuse-vs-real per step.

    Equivalent to wiring the old ``MiniMaxH3TeaCache`` node between the loader
    and the sampler. Returns a cloned ModelPatcher; the original is untouched.
    """
    state = _TeaCacheState()
    wrapper = _make_teacache_wrapper(
        state,
        thresh=float(rel_l1_thresh),
        start_step=int(start_step),
        end_step=int(end_step),
        total_steps=int(total_steps),
    )
    patched = model.clone()
    patched.set_model_unet_function_wrapper(wrapper)
    # Stash the state so future stats readers can inspect reuse/real counts.
    patched.model_options.setdefault("teacache", {})["state"] = state
    return patched


# ---------------------------------------------------------------------------
# SageAttention — optimized attention override (PathchSageAttentionKJ port).
# ---------------------------------------------------------------------------

_SAGE_MODES = [
    "disabled", "auto",
    "sageattn_qk_int8_pv_fp16_cuda", "sageattn_qk_int8_pv_fp16_triton",
    "sageattn_qk_int8_pv_fp8_cuda", "sageattn_qk_int8_pv_fp8_cuda++",
    "sageattn3", "sageattn3_per_block_mean",
]


def _takes_attn_mask(func) -> bool:
    import inspect

    try:
        return "attn_mask" in inspect.signature(func).parameters
    except (TypeError, ValueError):
        return False


def _get_sage_func(sage_attention: str, allow_compile: bool = False):
    """Return the sage attention override, mirroring kjnodes get_sage_func."""
    import torch
    from comfy.ldm.modules.attention import wrap_attn, attention_pytorch

    mask_ok = False
    if sage_attention == "auto":
        from sageattention import sageattn
        mask_ok = _takes_attn_mask(sageattn)

        def sage_func(q, k, v, is_causal=False, attn_mask=None, tensor_layout="NHD"):
            return sageattn(q, k, v, is_causal=is_causal, attn_mask=attn_mask,
                            tensor_layout=tensor_layout)
    elif sage_attention == "sageattn_qk_int8_pv_fp16_cuda":
        from sageattention import sageattn_qk_int8_pv_fp16_cuda
        mask_ok = _takes_attn_mask(sageattn_qk_int8_pv_fp16_cuda)

        def sage_func(q, k, v, is_causal=False, attn_mask=None, tensor_layout="NHD"):
            return sageattn_qk_int8_pv_fp16_cuda(q, k, v, is_causal=is_causal,
                                                 attn_mask=attn_mask,
                                                 pv_accum_dtype="fp32",
                                                 tensor_layout=tensor_layout)
    elif sage_attention == "sageattn_qk_int8_pv_fp16_triton":
        from sageattention import sageattn_qk_int8_pv_fp16_triton
        mask_ok = _takes_attn_mask(sageattn_qk_int8_pv_fp16_triton)

        def sage_func(q, k, v, is_causal=False, attn_mask=None, tensor_layout="NHD"):
            return sageattn_qk_int8_pv_fp16_triton(q, k, v, is_causal=is_causal,
                                                   attn_mask=attn_mask,
                                                   tensor_layout=tensor_layout)
    elif sage_attention == "sageattn_qk_int8_pv_fp8_cuda":
        from sageattention import sageattn_qk_int8_pv_fp8_cuda
        mask_ok = _takes_attn_mask(sageattn_qk_int8_pv_fp8_cuda)

        def sage_func(q, k, v, is_causal=False, attn_mask=None, tensor_layout="NHD"):
            return sageattn_qk_int8_pv_fp8_cuda(q, k, v, is_causal=is_causal,
                                                attn_mask=attn_mask,
                                                pv_accum_dtype="fp32+fp32",
                                                tensor_layout=tensor_layout)
    elif sage_attention == "sageattn_qk_int8_pv_fp8_cuda++":
        from sageattention import sageattn_qk_int8_pv_fp8_cuda
        mask_ok = _takes_attn_mask(sageattn_qk_int8_pv_fp8_cuda)

        def sage_func(q, k, v, is_causal=False, attn_mask=None, tensor_layout="NHD"):
            return sageattn_qk_int8_pv_fp8_cuda(q, k, v, is_causal=is_causal,
                                                attn_mask=attn_mask,
                                                pv_accum_dtype="fp32+fp16",
                                                tensor_layout=tensor_layout)
    elif "sageattn3" in sage_attention:
        from sageattn3 import sageattn3_blackwell
        mask_ok = _takes_attn_mask(sageattn3_blackwell)

        def sage_func(q, k, v, is_causal=False, attn_mask=None,
                      tensor_layout="NHD", **kwargs):
            q, k, v = [x.transpose(1, 2) if tensor_layout == "NHD" else x
                       for x in (q, k, v)]
            out = sageattn3_blackwell(q, k, v, is_causal=is_causal,
                                      attn_mask=attn_mask,
                                      per_block_mean=(sage_attention == "sageattn3_per_block_mean"))
            return out.transpose(1, 2) if tensor_layout == "NHD" else out
    else:
        raise ValueError(f"unknown sage_attention mode: {sage_attention}")

    if not allow_compile:
        sage_func = torch.compiler.disable()(sage_func)

    @wrap_attn
    def attention_sage(q, k, v, heads, mask=None, attn_precision=None,
                       skip_reshape=False, skip_output_reshape=False, **kwargs):
        if kwargs.get("low_precision_attention", True) is False or (
            mask is not None and not mask_ok
        ):
            return attention_pytorch(q, k, v, heads, mask=mask,
                                     skip_reshape=skip_reshape,
                                     skip_output_reshape=skip_output_reshape,
                                     **kwargs)
        in_dtype = v.dtype
        if q.dtype == torch.float32 or k.dtype == torch.float32 or v.dtype == torch.float32:
            q, k, v = q.to(torch.float16), k.to(torch.float16), v.to(torch.float16)
        if mask is not None and mask.dtype != torch.bool:
            mask = mask.to(q.dtype)
        if skip_reshape:
            b, _, _, dim_head = q.shape
            tensor_layout = "HND"
        else:
            b, _, dim_head = q.shape
            dim_head //= heads
            q, k, v = map(lambda t: t.view(b, -1, heads, dim_head), (q, k, v))
            tensor_layout = "NHD"
        if mask is not None:
            if mask.ndim == 2:
                mask = mask.unsqueeze(0)
            if mask.ndim == 3:
                mask = mask.unsqueeze(1)
        seq_dim = 2 if tensor_layout == "HND" else 1
        if any((t.shape[seq_dim] - 1) * t.stride(seq_dim) >= 2 ** 31 for t in (q, k, v)):
            q, k, v = q.contiguous(), k.contiguous(), v.contiguous()
        out = sage_func(q, k, v, attn_mask=mask, is_causal=False,
                        tensor_layout=tensor_layout).to(in_dtype)
        if tensor_layout == "HND":
            if not skip_output_reshape:
                out = out.transpose(1, 2).reshape(b, -1, heads * dim_head)
        else:
            if skip_output_reshape:
                out = out.transpose(1, 2)
            else:
                out = out.reshape(b, -1, heads * dim_head)
        return out

    return attention_sage


def apply_sage_attention(model, *, sage_attention: str = "auto",
                         allow_compile: bool = False):
    """Patch ``model``'s attention to use SageAttention (PathchSageAttentionKJ port).

    Sets ``transformer_options["optimized_attention_override"]`` — the same
    marker the external KJ node produced, so nothing downstream changes.
    """
    if sage_attention == "disabled":
        return model
    model_clone = model.clone()
    new_attention = _get_sage_func(sage_attention, allow_compile=allow_compile)

    def attention_override_sage(func, *args, **kwargs):
        return new_attention.__wrapped__(*args, **kwargs)

    model_clone.model_options.setdefault("transformer_options", {})[
        "optimized_attention_override"
    ] = attention_override_sage
    return model_clone


# ---------------------------------------------------------------------------
# BlockSparseAttention — reuse the ComfyUI core helper directly.
# ---------------------------------------------------------------------------

def apply_block_sparse(model, *, keep_percent: float = 30.0,
                       start_percent: float = 0.0, end_percent: float = 1.0,
                       dense_blocks: str = "", min_tokens: int = 12288,
                       extra_tokens: int = 256,
                       sink_conditioning: str = "exact_kv_and_rows",
                       verbose: bool = False):
    """Apply the core block-sparse attention patch (same as the old node).

    Imports ``comfy_extras.nodes_sparse_attention.apply_block_sparse_attention``
    so the patch is byte-identical to the ``BlockSparseAttention`` node:
    ``patches_replace["dit"][("double_block", i)]`` + ``block_sparse_attention``
    callbacks, which the Tela whitelist recognises.
    """
    from comfy_extras.nodes_sparse_attention import (
        apply_block_sparse_attention, parse_block_list,
    )

    return apply_block_sparse_attention(
        model,
        tau=1.3,                       # spark-attn ignores tau; core default kept
        topk_ratio=float(keep_percent) / 100.0,
        vsa=False,
        spark_attn=True,
        start_percent=float(start_percent),
        end_percent=float(end_percent),
        min_tokens=int(min_tokens),
        dense_blocks=parse_block_list(dense_blocks),
        sink_conditioning=sink_conditioning,
        extra_tokens=int(extra_tokens),
        verbose=verbose,
    )


__all__ = [
    "apply_teacache",
    "apply_sage_attention",
    "apply_block_sparse",
    "_SAGE_MODES",
]