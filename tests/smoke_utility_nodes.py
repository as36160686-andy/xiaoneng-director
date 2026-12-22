"""Smoke test for the director-builtin utility nodes (VRAM cleanup + play sound).

These absorb the last two non-director canvas nodes (XB_VRAM_Cleanup and
PlaySound|pysssss) so the workflow only needs the director plugin plus
XB_SaveVideo.  The cleanup node keeps XB's two-boolean semantics and the
passthrough/MB-report contract; the play-sound node is a NOP whose frontend
hook does the actual playback.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

from aiohttp import web
from server import PromptServer

if not hasattr(PromptServer, "instance"):
    PromptServer.instance = types.SimpleNamespace(routes=web.RouteTableDef())

PLUGIN_DIR = Path(__file__).resolve().parents[1]


def _load_package():
    pkg = "minimax_h3_utility_smoke"
    spec = importlib.util.spec_from_file_location(
        pkg, PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(PLUGIN_DIR)],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[pkg] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


module = _load_package()
dun = sys.modules[f"{module.__name__}.director_utility_nodes"]

# --- registration -----------------------------------------------------------
assert "MiniMaxH3VRAMCleanup" in module.NODE_CLASS_MAPPINGS
assert "MiniMaxH3PlaySound" in module.NODE_CLASS_MAPPINGS
assert module.NODE_DISPLAY_NAME_MAPPINGS["MiniMaxH3VRAMCleanup"] == "MiniMax H3 VRAM Cleanup"
assert module.NODE_DISPLAY_NAME_MAPPINGS["MiniMaxH3PlaySound"] == "MiniMax H3 Play Sound"

# --- VRAM cleanup schema: two booleans + optional any, three outputs --------
schema = dun.MiniMaxH3VRAMCleanup.define_schema()
assert schema.node_id == "MiniMaxH3VRAMCleanup"
assert schema.is_output_node is True
assert schema.category == "MiniMax H3/Utility"
input_ids = [i.id for i in schema.inputs]
assert input_ids == ["clean_ram", "clean_vram", "any_input"], input_ids
assert schema.inputs[2].optional is True, "any_input must be optional"
assert schema.inputs[0].default is True and schema.inputs[1].default is True
output_types = [o.io_type for o in schema.outputs]
assert output_types == ["*", "INT", "INT"], output_types

# --- play sound schema: any socket + mode/volume/file widgets ---------------
schema2 = dun.MiniMaxH3PlaySound.define_schema()
assert schema2.node_id == "MiniMaxH3PlaySound"
assert schema2.is_output_node is True
input_ids2 = [i.id for i in schema2.inputs]
assert input_ids2 == ["any", "mode", "volume", "file"], input_ids2
assert [o.io_type for o in schema2.outputs] == ["*"]

# --- play sound always re-executes (NaN fingerprint) ------------------------
import math
fp = dun.MiniMaxH3PlaySound.fingerprint_inputs()
assert isinstance(fp, float) and math.isnan(fp), "fingerprint must be NaN so the node always runs"

# --- play sound execute: passthrough + ui {"a": []} -------------------------
out = dun.MiniMaxH3PlaySound.execute(any="SENTINEL", mode="always", volume=0.5, file="notify.mp3")
assert out.result == ("SENTINEL",), out.result
assert out.ui == {"a": []}, out.ui

# --- VRAM cleanup execute: passthrough + MB ints + report ui ---------------
out2 = dun.MiniMaxH3VRAMCleanup.execute(clean_ram=True, clean_vram=True, any_input="VIDEO_SENTINEL")
assert out2.result[0] == "VIDEO_SENTINEL", "any_input must pass through"
assert isinstance(out2.result[1], int) and isinstance(out2.result[2], int)
assert "H3占用清理" in out2.ui["text"][0], out2.ui["text"][0]

# --- both toggles off still runs and reports -------------------------------
out3 = dun.MiniMaxH3VRAMCleanup.execute(clean_ram=False, clean_vram=False, any_input=None)
assert out3.result[0] is None
assert "H3占用清理" in out3.ui["text"][0]

print("smoke_utility_nodes.py: ALL CHECKS PASSED")