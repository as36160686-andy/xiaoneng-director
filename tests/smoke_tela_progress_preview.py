"""Smoke test for the Tela live-preview bridge and the engine-lamp lifecycle.

Covers the three fixes shipped with this release:

1. Tela live preview — ``TelaProgressBridge`` turns native
   ``TELA_STAGE_STEP_X0`` events into preview pushes, and the ABI guard
   rejects a mismatched ``tela_progress_event`` layout.
2. Engine lamp — the frontend must clear the lamp on ``finish`` (the
   ``stage="done"`` early-return bug) and on the cancel/interrupt fallback.
3. Engine dropdown — the ``engineForce`` select must carry the widened class.
"""
from __future__ import annotations

import ctypes as ct
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

import torch
from aiohttp import web

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import PromptServer  # noqa: E402

if not hasattr(PromptServer, "instance"):
    PromptServer.instance = types.SimpleNamespace(routes=web.RouteTableDef())

PLUGIN_DIR = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# load the plugin modules under test
# ---------------------------------------------------------------------------
# tela_handoff.py uses relative imports, so the package has to be imported as a
# package (the same trick the existing whitelist smoke test uses).
_spec = importlib.util.spec_from_file_location(
    "minimax_h3_tela_progress_smoke",
    PLUGIN_DIR / "__init__.py",
    submodule_search_locations=[str(PLUGIN_DIR)],
)
_pkg = importlib.util.module_from_spec(_spec)
sys.modules["minimax_h3_tela_progress_smoke"] = _pkg
_spec.loader.exec_module(_pkg)

live_preview = importlib.import_module("minimax_h3_tela_progress_smoke.live_preview")
tela_handoff = importlib.import_module("minimax_h3_tela_progress_smoke.tela_handoff")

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


print("== 1. Tela progress ABI ==")
check(
    hasattr(tela_handoff, "_ProgressEvent"),
    "tela_handoff exposes _ProgressEvent",
)
check(
    ct.sizeof(tela_handoff._ProgressEvent) > 0,
    f"_ProgressEvent has a concrete size ({ct.sizeof(tela_handoff._ProgressEvent)} bytes)",
)
for name in ("TELA_STAGE_STEP_X0", "TELA_STAGE_ENCODE_START", "TELA_STAGE_DONE"):
    check(hasattr(tela_handoff, name), f"tela_handoff exposes {name}")

print("== 2. TelaProgressBridge ==")
check(
    hasattr(tela_handoff, "TelaProgressBridge"),
    "TelaProgressBridge exists",
)
bridge = tela_handoff.TelaProgressBridge(
    segment=1, segment_total=9, preview_every=1, stage="low_sample", engine="tela"
)
check(bridge.segment == 1 and bridge.segment_total == 9, "bridge stores segment info")
check(bridge.preview_every == 1, "bridge stores preview_every")
check(bridge.engine == "tela", "bridge stores engine")
check(hasattr(bridge, "install") and hasattr(bridge, "close"), "bridge exposes install/close")
check(
    hasattr(bridge, "preview_frames_sent"),
    "bridge counts pushed preview frames",
)

# The ABI guard: a fake engine reporting a wrong size must be refused.
class _FakeEngineWrong:
    def __init__(self):
        self._fn_progress_event_bytes = lambda: 12345  # wrong on purpose
        self._fn_set_progress = lambda *a: None

    def supports_progress(self):
        return True

    def set_progress_callback(self, cb):
        return True


bad = tela_handoff.TelaProgressBridge(segment=1, segment_total=1)
check(
    bad.install(_FakeEngineWrong()) is False,
    "bridge refuses an ABI-mismatched Tela build (falls back to end-of-stage preview)",
)
check(
    tela_handoff.progress_abi_matches(12345) is False,
    "progress_abi_matches rejects a mismatched struct size",
)
check(
    tela_handoff.progress_abi_matches(ct.sizeof(tela_handoff._ProgressEvent)) is True,
    "progress_abi_matches accepts the matching struct size",
)

# A fake engine with the correct size must be accepted.
class _FakeEngineOk:
    def __init__(self):
        self._fn_progress_event_bytes = lambda: ct.sizeof(tela_handoff._ProgressEvent)
        self._fn_set_progress = lambda *a: None
        self.callback = None

    def supports_progress(self):
        return True

    def set_progress_callback(self, cb):
        self.callback = cb
        return True


ok = tela_handoff.TelaProgressBridge(segment=1, segment_total=1)
ok_engine = _FakeEngineOk()
check(ok.install(ok_engine) is True, "bridge accepts a matching Tela build")
check(ok_engine.callback is not None, "bridge installed the native callback")

print("== 3. RGB preview payload ==")
check(
    hasattr(live_preview, "push_rgb_preview"),
    "live_preview exposes push_rgb_preview",
)
import numpy as np  # noqa: E402

frames = (np.random.rand(4, 64, 96, 3) * 255).astype(np.uint8)
sent: list[dict] = []


class _FakeServer:
    def __init__(self):
        self.client_id = None

    def send_sync(self, event, payload, client_id=None):
        sent.append({"event": event, "payload": payload})
        return None


server_mod = sys.modules["server"]
server_mod.PromptServer.instance = _FakeServer()
ok_flag = live_preview.push_rgb_preview(
    frames, segment=1, segment_total=9, step=0, total_steps=8, fps=24.0
)
check(ok_flag, "push_rgb_preview sends an event for valid RGB frames")
if sent:
    check(
        sent[-1]["event"] == "minimax_h3_timeline_preview",
        "RGB preview rides the preview channel",
    )
    check(sent[-1]["payload"].get("live") is True, "RGB preview is flagged as live")
    check(
        sent[-1]["payload"].get("image_b64", "").startswith("data:image") is False
        and bool(sent[-1]["payload"].get("image_b64")),
        "RGB preview carries a base64 image",
    )

sent.clear()
check(
    live_preview.push_rgb_preview(
        np.zeros((2, 8, 8, 3), dtype=np.uint8),
        segment=1, segment_total=9, step=1, total_steps=8, preview_every=2,
    ) is False,
    "preview_every=2 skips the odd step",
)

print("== 4. Engine lamp lifecycle (frontend) ==")
js_path = PLUGIN_DIR / "js" / "minimax_h3_timeline_director.js"
js = js_path.read_text(encoding="utf-8")

match = re.search(r"setGenProgress\(detail\)\s*\{(.*?)\n  \}\n  clearGenProgress", js, re.S)
check(match is not None, "frontend setGenProgress block found")
if match:
    block = match.group(1)
    finish_at = block.find('phase === "finish"')
    stage_at = block.find('detail.stage === "done"')
    check(finish_at != -1, "finish branch present")
    check(stage_at != -1, "stage==done branch present")
    check(
        finish_at != -1 and stage_at != -1 and finish_at < stage_at,
        "finish branch is evaluated BEFORE the stage==done early return",
    )
    # the finish branch must clear the lamp
    finish_body = block[finish_at:]
    finish_body = finish_body[: finish_body.find("\n    }")]
    check(
        'this.setEngine("")' in finish_body,
        "finish branch clears the engine lamp",
    )

clear_match = re.search(r"clearGenProgress\(\)\s*\{(.*?)\n  \}\n", js, re.S)
check(clear_match is not None, "frontend clearGenProgress block found")
if clear_match:
    check(
        'this.setEngine("")' in clear_match.group(1),
        "clearGenProgress clears the engine lamp (cancel/interrupt path)",
    )

print("== 5. Engine dropdown width ==")
check(
    ".m3td-engine-select" in js,
    "engine dropdown carries the widened CSS class",
)
css_match = re.search(r"\.m3td-field \.m3td-engine-select\s*\{\s*width:\s*(\d+)px", js)
check(css_match is not None, "engine dropdown width rule exists")
if css_match:
    width = int(css_match.group(1))
    check(width >= 100, f"engine dropdown is wide enough for 'ComfyUI' ({width}px)")
check(
    'class="m3td-engine-select" data-field="engineForce"' in js,
    "engineForce select uses the widened class",
)

print()
if failures:
    print(f"smoke_tela_progress_preview: FAIL ({len(failures)}/{checks} checks failed)")
    for item in failures:
        print(f"  - {item}")
    raise SystemExit(1)
print(f"smoke_tela_progress_preview: PASS ({checks} checks)")
