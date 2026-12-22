"""End-to-end check: director UI JSON -> finite plan -> engine options.

This is the test that would have caught a silent "the switch does nothing"
bug. It walks the *real* production path:

    frontend state (JSON in the timeline widget)
      -> _parse_timeline
      -> _create_timeline_plan
      -> _prepare_finite_plan / _prepare_timeline_segments
      -> _tela_accel_settings
      -> build_engine_options

and asserts the acceleration switches actually reach the option list.
"""
from __future__ import annotations

import importlib.util
import json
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
except Exception as exc:  # pragma: no cover
    print(f"  warn  PromptServer stub unavailable: {exc}")

PLUGIN_DIR = Path(__file__).resolve().parents[1]
_pkg = types.ModuleType("minimax_h3_tela_accel_e2e")
_pkg.__path__ = [str(PLUGIN_DIR)]
_pkg.__package__ = "minimax_h3_tela_accel_e2e"
sys.modules[_pkg.__name__] = _pkg

director = importlib.import_module("minimax_h3_tela_accel_e2e.minimax_h3_timeline_director")
finite_mod = importlib.import_module("minimax_h3_tela_accel_e2e.minimax_h3_finite_segments")
tela_handoff = importlib.import_module("minimax_h3_tela_accel_e2e.tela_handoff")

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


# The exact JSON the front-end writes into the timeline_data widget.
FRONTEND_STATE = {
    "version": 10,
    "fps": 24,
    "globalPrompt": "a cat walks",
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
    "selection": {"start": 0, "duration": 5},
    "segmentConfig": {"count": 1, "activeIndex": 0, "mode": "legacy", "segments": []},
}

print("== 1. the front-end JSON survives the plan builders ==")
plan = director._create_timeline_plan(
    json.dumps(FRONTEND_STATE, ensure_ascii=False), 1280, 736, 5.0, None
)
check(plan["timeline"].get("engineForce") == "tela", "engineForce survives")
check("telaAccel" in plan["timeline"], "telaAccel survives into the material plan")
check(
    plan["timeline"].get("telaAccel", {}).get("stepCache") == "reuse+tea",
    "the acceleration values survive unchanged",
)

print("== 2. the finite plan keeps the acceleration block ==")
finite = finite_mod._prepare_finite_plan(plan, "a cat walks", 1, 0, False)
check(
    finite["source_plan"]["timeline"].get("telaAccel", {}).get("stepCache") == "reuse+tea",
    "finite.source_plan.timeline.telaAccel is present",
)

print("== 3. the sampler node inputs carry the switches ==")
settings = finite_mod._tela_accel_settings(finite)
expected = {
    "tela_accel_enabled": True,
    "tela_spark": True,
    "tela_spark_topk": 0.35,
    "tela_step_cache": "reuse+tea",
    "tela_step_cache_thresh": 0.3,
    "tela_reuse": True,
    "tela_ref_cache": "dna",
    "tela_cuda_graph": False,
}
for key, value in expected.items():
    check(settings.get(key) == value, f"{key} == {value!r} (got {settings.get(key)!r})")

print("== 4. the engine options carry the switches ==")
cfg = tela_handoff.accel_config_from_plan(finite)
options = [
    (k, str(v))
    for k, v in tela_handoff.build_engine_options(
        "C:/models/h3.safetensors", "euler", (), cfg
    )
]
print(f"  options: {options}")
for key, value in [
    ("spark", "on"),
    ("spark-topk", "0.35"),
    ("step-cache", "reuse+tea"),
    ("step-cache-thresh", "0.3"),
    ("reuse", "on"),
    ("ref-cache", "dna"),
    ("preview", "auto"),
]:
    check((key, value) in options, f"option {key}={value} is present")
check(("cuda-graph", "auto") not in options, "cuda-graph=off is NOT emitted")
check(("sampler", "euler") in options, "the sampler stays euler")

print("== 5. turning the master switch off disables everything ==")
off_state = json.loads(json.dumps(FRONTEND_STATE))
off_state["telaAccel"]["enabled"] = False
off_plan = director._create_timeline_plan(
    json.dumps(off_state, ensure_ascii=False), 1280, 736, 5.0, None
)
off_finite = finite_mod._prepare_finite_plan(off_plan, "a cat walks", 1, 0, False)
off_settings = finite_mod._tela_accel_settings(off_finite)
check(off_settings.get("tela_accel_enabled") is False, "the master switch is off")
off_cfg = tela_handoff.accel_config_from_plan(off_finite)
off_options = [
    (k, str(v))
    for k, v in tela_handoff.build_engine_options(
        "C:/models/h3.safetensors", "euler", (), off_cfg
    )
]
print(f"  off options: {off_options}")
check(not any(k == "spark" for k, _ in off_options), "no spark option")
check(not any(k == "step-cache" for k, _ in off_options), "no step-cache option")
check(
    ("preview", "auto") in off_options,
    "the preview survives the master switch (it is a monitor, not an acceleration)",
)
check(
    ("quant", "dit=int8") in off_options and ("quant", "text=int8") in off_options,
    "the quantisation format survives the master switch (it is a weight precision)",
)
check(("sampler", "euler") in off_options, "the sampler is still euler")

print("== 6. a legacy workflow without the block still accelerates ==")
legacy_state = json.loads(json.dumps(FRONTEND_STATE))
legacy_state.pop("telaAccel")
legacy_plan = director._create_timeline_plan(
    json.dumps(legacy_state, ensure_ascii=False), 1280, 736, 5.0, None
)
legacy_finite = finite_mod._prepare_finite_plan(legacy_plan, "a cat walks", 1, 0, False)
legacy_settings = finite_mod._tela_accel_settings(legacy_finite)
check(
    legacy_settings.get("tela_accel_enabled") is True,
    "a workflow saved before this release still gets the acceleration",
)
check(
    legacy_settings.get("tela_step_cache") == "tea",
    "a legacy workflow uses the default step-cache mode",
)

print()
if failures:
    print(f"{len(failures)}/{checks} CHECKS FAILED:")
    for item in failures:
        print(f"  - {item}")
    raise SystemExit(1)
print(f"all {checks} end-to-end acceleration checks passed")
