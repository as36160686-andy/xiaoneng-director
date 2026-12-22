"""Smoke test for the Tela accelerator-patch whitelist.

Verifies that check_tela_eligibility allows only the three known ComfyUI
accelerator patches (TeaCache wrapper, BlockSparse dit/double_block patches,
SageAttention attention override) while still rejecting unknown patches, and
that TIMELINE_DIRECTOR_TELA_STRICT_ACCEL=1 restores the strict behaviour.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path

import torch
from aiohttp import web

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import PromptServer  # noqa: E402

if not hasattr(PromptServer, "instance"):
    PromptServer.instance = types.SimpleNamespace(routes=web.RouteTableDef())

PLUGIN_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "minimax_h3_tela_whitelist_smoke",
    PLUGIN_DIR / "__init__.py",
    submodule_search_locations=[str(PLUGIN_DIR)],
)
mod = importlib.util.module_from_spec(spec)
sys.modules["minimax_h3_tela_whitelist_smoke"] = mod
spec.loader.exec_module(mod)
th = sys.modules["minimax_h3_tela_whitelist_smoke.tela_handoff"]

# --- stub out the environment-dependent gates so we can reach the patch checks ---
th.tela_disabled = lambda: False
th.find_director_library = lambda: "stub_tela.dll"
th._is_minimax_h3_model = lambda model: True
th._extract_checkpoint_path = lambda model: "stub.safetensors"
th.extract_tela_loras = lambda model: ()
th._resolve_sampler_name = lambda sampler: "euler"

# A valid-looking H3 positive conditioning entry.
POSITIVE = [(torch.zeros(1, 4, 5120), {})]


class FakeModel:
    def __init__(self, options=None, callbacks=None):
        self.model_options = options or {}
        self.callbacks = callbacks or {}


def make_teacache_wrapper(tagged=True):
    def wrapper(*args, **kwargs):
        return None

    if tagged:
        setattr(wrapper, "_teacache_wrapper", True)
    return wrapper


def make_patches_replace():
    # BlockSparse layout: patches_replace["dit"][("double_block", i)] = patch
    return {"dit": {("double_block", i): object() for i in range(4)}}


def make_block_sparse_callbacks():
    return {"ON_PREPARE_STATE": {"block_sparse_attention": []},
            "ON_CLEANUP": {"block_sparse_attention": []}}


def eligibility(model):
    return th.check_tela_eligibility(model, POSITIVE, object(), cfg=1.0)


def main():
    os.environ.pop(th._TELA_STRICT_ACCEL_ENV, None)

    # Helper-level checks.
    assert th._tela_accel_whitelist_enabled() is True
    assert th._is_known_teacache_wrapper(make_teacache_wrapper(True)) is True
    assert th._is_known_teacache_wrapper(make_teacache_wrapper(False)) is False
    assert th._is_known_block_sparse_patches(make_patches_replace(), FakeModel(callbacks=make_block_sparse_callbacks())) is True

    # 1. Clean model -> eligible.
    _, _, reason = eligibility(FakeModel())
    assert reason == "ok", reason

    # 2. TeaCache tagged wrapper -> allowed.
    m = FakeModel({"model_function_wrapper": make_teacache_wrapper(True)})
    _, _, reason = eligibility(m)
    assert reason == "ok", reason

    # 3. Untagged wrapper -> rejected (unknown wrapper stays blocked).
    m = FakeModel({"model_function_wrapper": make_teacache_wrapper(False)})
    _, _, reason = eligibility(m)
    assert reason == "model_options has model_function_wrapper", reason

    # 4. SageAttention optimized_attention_override alone -> eligible (never gated).
    m = FakeModel({"transformer_options": {"optimized_attention_override": object()}})
    _, _, reason = eligibility(m)
    assert reason == "ok", reason

    # 5. BlockSparse known patches + callbacks -> allowed.
    m = FakeModel(
        {"transformer_options": {"patches_replace": make_patches_replace(),
                                 "optimized_attention_override": object()}},
        callbacks=make_block_sparse_callbacks(),
    )
    _, _, reason = eligibility(m)
    assert reason == "ok", reason

    # 6. Unknown patch name -> rejected.
    m = FakeModel(
        {"transformer_options": {"patches_replace": {"attn1": {("input", 0): object()}}}},
    )
    _, _, reason = eligibility(m)
    assert reason == "model has transformer_options patches", reason

    # 7. Known name but unknown block -> rejected.
    m = FakeModel(
        {"transformer_options": {"patches_replace": {"dit": {("self_attn", 0): object()}}}},
    )
    _, _, reason = eligibility(m)
    assert reason == "model has transformer_options patches", reason

    # 8. Unknown callback key -> rejected.
    m = FakeModel(
        {"transformer_options": {"patches_replace": make_patches_replace()}},
        callbacks={"ON_PREPARE_STATE": {"unknown_patch": []}},
    )
    _, _, reason = eligibility(m)
    assert reason == "model has transformer_options patches", reason

    # 9. Strict mode -> everything with a known patch is rejected again.
    os.environ[th._TELA_STRICT_ACCEL_ENV] = "1"
    assert th._tela_accel_whitelist_enabled() is False
    m = FakeModel({"model_function_wrapper": make_teacache_wrapper(True)})
    _, _, reason = eligibility(m)
    assert reason == "model_options has model_function_wrapper", reason
    m = FakeModel(
        {"transformer_options": {"patches_replace": make_patches_replace()}},
        callbacks=make_block_sparse_callbacks(),
    )
    _, _, reason = eligibility(m)
    assert reason == "model has transformer_options patches", reason
    os.environ.pop(th._TELA_STRICT_ACCEL_ENV, None)

    print("smoke_tela_whitelist: PASS (9 cases)")


if __name__ == "__main__":
    main()
