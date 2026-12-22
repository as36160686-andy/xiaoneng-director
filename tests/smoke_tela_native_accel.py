"""Smoke test for Tela's *native* acceleration switches.

The user asked for Tela's own runtime speed-ups — no extra LoRA, sampler
unchanged. This test locks that contract down on three levels:

1. **Option rendering** — ``TelaAccelConfig.to_options()`` must emit exactly
   the keys the shipped Tela DLL understands, with ``quant`` as a *repeated*
   key (``quant=dit=int8`` + ``quant=text=int8``), which is the documented
   CLI form.
2. **Plan plumbing** — the director's ``timeline.telaAccel`` block must reach
   the sampler node inputs, and garbage must degrade to the defaults instead
   of breaking a render.
3. **Live parser check** (optional, skipped when the DLL cannot be loaded) —
   the DLL's own option parser is asked to validate the rendered options, so
   a typo in a key name cannot slip through.

Run with the ComfyUI virtualenv:

    PYTHONPATH=<ComfyUI> <ComfyUI>/.venv/Scripts/python.exe \\
        custom_nodes/xiaoneng-director/tests/smoke_tela_native_accel.py
"""
from __future__ import annotations

import ctypes as ct
import importlib.util
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from aiohttp import web
    from server import PromptServer

    if not hasattr(PromptServer, "instance"):
        PromptServer.instance = types.SimpleNamespace(routes=web.RouteTableDef())
except Exception as exc:  # pragma: no cover - only outside ComfyUI
    print(f"  warn  PromptServer stub unavailable: {exc}")

PLUGIN_DIR = Path(__file__).resolve().parents[1]

_pkg = types.ModuleType("minimax_h3_tela_accel_smoke")
_pkg.__path__ = [str(PLUGIN_DIR)]
_pkg.__package__ = "minimax_h3_tela_accel_smoke"
sys.modules[_pkg.__name__] = _pkg

tela_handoff = importlib.import_module("minimax_h3_tela_accel_smoke.tela_handoff")
finite_segments = importlib.import_module(
    "minimax_h3_tela_accel_smoke.minimax_h3_finite_segments"
)

failures: list[str] = []
checks = 0


def check(condition: bool, label: str) -> None:
    global checks
    checks += 1
    if condition:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}")
        failures.append(label)


print("== 1. TelaAccelConfig option rendering ==")
cfg = tela_handoff.TelaAccelConfig()
pairs = [(k, str(v)) for k, v in cfg.to_options()]
print(f"  rendered: {pairs}")

check([k for k, _ in pairs].count("quant") == 2, "quant is emitted as a repeated key")
check(("quant", "dit=int8") in pairs, "quant=dit=int8")
check(("quant", "text=int8") in pairs, "quant=text=int8")
check(("spark", "on") in pairs, "spark=on")
check(("spark-topk", "0.2") in pairs, "spark-topk=0.2")
check(("spark-warmup", "0.2") in pairs, "spark-warmup=0.2")
check(("step-cache", "tea") in pairs, "step-cache=tea")
check(("step-cache-thresh", "0.22") in pairs, "step-cache-thresh=0.22")
check(("reuse", "on") in pairs, "reuse=on")
check(("ref-cache", "auto") in pairs, "ref-cache=auto")
check(("cuda-graph", "auto") in pairs, "cuda-graph=auto")
# ``preview`` is a single-valued key handled by build_engine_options; it must
# never be emitted twice in one option list.
check(
    not any(k == "preview" for k, _ in pairs),
    "to_options() does not emit preview (it would duplicate the key)",
)

off_pairs = [(k, str(v)) for k, v in tela_handoff.TelaAccelConfig.off().to_options()]
check(off_pairs == [], "the legacy off() profile emits no acceleration options")

print("== 2. plan -> config ==")
plan = {
    "source_plan": {
        "timeline": {
            "engineForce": "tela",
            "telaAccel": {
                "enabled": True,
                "spark": True,
                "sparkTopk": 0.35,
                "stepCache": "reuse+tea",
                "stepCacheThresh": 0.3,
                "reuse": True,
                "refCache": "dna",
                "cudaGraph": False,
            },
        }
    }
}
cfg2 = tela_handoff.accel_config_from_plan(plan)
check(abs(cfg2.spark_topk - 0.35) < 1e-9, "plan sparkTopk is read")
check(cfg2.step_cache == "reuse+tea", "plan stepCache is read")
check(cfg2.ref_cache == "dna", "plan refCache is read")
check(cfg2.cuda_graph is False, "plan cudaGraph is read")
check(cfg2.dit_quant == "int8", "ditQuant defaults to int8")

cfg3 = tela_handoff.accel_config_from_plan({"source_plan": {"timeline": {}}})
check(
    cfg3.enabled and cfg3.spark and cfg3.step_cache == "tea",
    "a missing block degrades to the accelerated defaults",
)
cfg4 = tela_handoff.accel_config_from_plan({"source_plan": {"timeline": {"telaAccel": "garbage"}}})
check(cfg4.enabled and cfg4.spark, "a malformed block degrades to the defaults")

print("== 3. plan -> sampler node inputs ==")
settings = finite_segments._tela_accel_settings(plan)
check(settings.get("tela_accel_enabled") is True, "tela_accel_enabled")
check(settings.get("tela_step_cache") == "reuse+tea", "tela_step_cache")
check(settings.get("tela_ref_cache") == "dna", "tela_ref_cache")
check(settings.get("tela_cuda_graph") is False, "tela_cuda_graph")
check(abs(settings.get("tela_spark_topk", 0) - 0.35) < 1e-9, "tela_spark_topk")

print("== 4. merged engine options ==")
merged = [
    (k, str(v))
    for k, v in tela_handoff.build_engine_options(
        "C:/models/h3.safetensors", "euler", (), cfg
    )
]
print(f"  merged: {merged}")
check(merged[0] == ("checkpoint", "C:/models/h3.safetensors"), "checkpoint is first")
check(merged[1] == ("preview", "auto"), "preview=auto keeps the native preview buffer alive")
check(merged[2] == ("sampler", "euler"), "the sampler stays euler")
check(merged[3] == ("lora", "none"), "the LoRA placeholder is preserved")
check(("spark", "on") in merged and ("cuda-graph", "auto") in merged, "accel options are merged")
check([k for k, _ in merged].count("quant") == 2, "quant stays a repeated key after merging")
check(
    [k for k, _ in merged].count("preview") == 1,
    "preview appears exactly once in the final option list",
)

merged_off = [
    (k, str(v))
    for k, v in tela_handoff.build_engine_options(
        "C:/models/h3.safetensors", "euler", (), tela_handoff.TelaAccelConfig.off()
    )
]
check(merged_off[1] == ("preview", "off"), "the legacy off() profile keeps preview=off")
check(
    [k for k, _ in merged_off].count("spark") == 0,
    "disabling the acceleration emits no spark option",
)

# Turning the *master* switch off in the director UI must not silently change
# the weight precision nor kill the low-resolution monitor: only the true
# accelerations (spark / step-cache / reuse / ref-cache / cuda-graph) go away.
disabled_plan = {
    "source_plan": {
        "timeline": {
            "engineForce": "tela",
            "telaAccel": {"enabled": False},
        }
    }
}
disabled_cfg = tela_handoff.accel_config_from_plan(disabled_plan)
merged_disabled = [
    (k, str(v))
    for k, v in tela_handoff.build_engine_options(
        "C:/models/h3.safetensors", "euler", (), disabled_cfg
    )
]
print(f"  merged (master switch off): {merged_disabled}")
check(
    merged_disabled[1] == ("preview", "auto"),
    "the preview survives the master switch (it is a monitor, not an acceleration)",
)
check(
    ("quant", "dit=int8") in merged_disabled
    and ("quant", "text=int8") in merged_disabled,
    "the quantisation format survives the master switch (it is a weight precision)",
)
check(
    not any(
        k in ("spark", "step-cache", "reuse", "ref-cache", "cuda-graph")
        for k, _ in merged_disabled
    ),
    "the master switch removes every real acceleration option",
)

print("== 5. the live Tela parser accepts the rendered options ==")
dll_dir = PLUGIN_DIR / "tela_runtime" / "director"
dll_path = dll_dir / "tela.dll"
if not dll_path.is_file():
    print("  SKIP  the shipped Tela DLL is not present")
else:
    loaded = False
    for extra in (
        r"C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.1/bin/x64",
    ):
        if os.path.isdir(extra):
            os.add_dll_directory(extra)
            os.environ["PATH"] = extra + os.pathsep + os.environ.get("PATH", "")
    try:
        os.add_dll_directory(str(dll_dir))
        dll = ct.CDLL(str(dll_path))
        loaded = True
    except OSError as exc:
        print(f"  SKIP  cannot load the Tela DLL here ({exc})")

    if loaded:
        dll.tela_open.restype = ct.c_void_p
        dll.tela_open.argtypes = [ct.POINTER(ct.c_char_p), ct.c_int]
        dll.tela_close.restype = None
        dll.tela_close.argtypes = [ct.c_void_p]
        dll.tela_error.restype = ct.c_char_p
        dll.tela_error.argtypes = [ct.c_void_p]

        def parser_rejects(options: list[tuple[str, str]]) -> str:
            encoded = [(k + "=" + v).encode("utf-8") for k, v in options]
            handle = dll.tela_open((ct.c_char_p * len(encoded))(*encoded), len(encoded))
            if handle:
                dll.tela_close(handle)
                return ""
            err = dll.tela_error(None)
            return err.decode("utf-8", "replace") if err else ""

        # An unknown key is rejected with "unknown option" — the control case.
        unknown = parser_rejects([("totally-unknown-key", "1")])
        check("unknown option" in unknown, f"the parser rejects unknown keys ({unknown})")

        # Every rendered accel option must NOT be rejected as unknown. The
        # engine still needs a checkpoint, so we assert the message is about
        # the checkpoint rather than about the option itself.
        for key, value in cfg.to_options() + [("preview", cfg.preview)]:
            message = parser_rejects([(key, value)])
            check(
                "unknown option" not in message,
                f"{key}={value} is a known option (parser said: {message or 'accepted'})",
            )

        # Invalid values must produce the documented domain, proving the key
        # really is wired to a value checker and not merely ignored.
        domains = {
            "spark": "on or off",
            "step-cache": "off, reuse, tea, taylor",
            "reuse": "on or off",
            "cuda-graph": "off, on, or auto",
        }
        for key, expected in domains.items():
            message = parser_rejects([(key, "definitely-not-valid")])
            check(expected in message, f"{key} has the documented value domain ({message})")

        quant_message = parser_rejects([("quant", "dit=not-a-format")])
        check(
            "bf16" in quant_message and "int8" in quant_message,
            f"quant accepts the documented formats ({quant_message})",
        )


print()
if failures:
    print(f"{len(failures)}/{checks} CHECKS FAILED:")
    for item in failures:
        print(f"  - {item}")
    raise SystemExit(1)
print(f"all {checks} Tela native-acceleration checks passed")
