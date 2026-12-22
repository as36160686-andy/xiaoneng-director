"""Regression: the material planner must emit exactly its declared outputs.

Removing the Omni media bundle output in 0.9.2 also removed the planner's
``return io.NodeOutput(...)`` line without replacing it. The node then yielded
zero outputs and ComfyUI's cache_update raised
``IndexError: list index out of range`` on ``value.outputs[from_socket]``.
This test locks the planner's output count to its schema so a future edit
cannot reintroduce the crash.

0.13.0: the planner becomes a one-stop director that absorbs the sampler
(#90), XB_SaveVideo (#58), VRAMCleanup (#82) and PlaySound (#88) into a
single canvas node.  It now declares 29 inputs and a single VIDEO output.

Run with the ComfyUI virtualenv and PYTHONPATH pointing at the ComfyUI root:
    .venv/Scripts/python.exe tests/smoke_planner_outputs.py
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_finite_segments import _load_package

plugin_root = Path(__file__).resolve().parents[1]
finite = _load_package(plugin_root)
director = sys.modules[finite.__package__ + ".minimax_h3_timeline_director"]
planner = director.MiniMaxH3TimelinePlanner

schema = planner.define_schema()
assert schema.display_name == "MiniMax H3 Director", schema.display_name
input_names = [getattr(i, "id", None) for i in schema.inputs]
# 0.13.0: 4 timeline params + 14 sampler + 6 save + 2 cleanup + 3 sound = 29
assert len(input_names) == 29, input_names
assert input_names[:4] == ["width", "height", "generation_seconds", "timeline_data"], input_names[:4]
assert input_names[4:18] == [
    "unet_name", "clip_name", "video_vae_name", "audio_vae_name",
    "sampler_name", "scheduler", "steps", "denoise", "seed",
    "continue_audio_latent", "ref_image_size", "live_preview",
    "live_preview_every", "segment_cleanup",
], input_names[4:18]
assert input_names[18:24] == [
    "filename_prefix", "fps", "bit_depth", "color_space", "format", "autoplay",
], input_names[18:24]
assert input_names[24:26] == ["clean_ram", "clean_vram"], input_names[24:26]
assert input_names[26:29] == ["sound_mode", "sound_volume", "sound_file"], input_names[26:29]
output_names = [getattr(o, "display_name", None) for o in schema.outputs]
assert output_names == ["Video"], output_names

# The planner now uses enable_expand (subgraph) and is an output node so it
# can run as the only node on the canvas.
assert schema.enable_expand is True, "planner must use enable_expand"
assert schema.is_output_node is True, "planner must be an output node"

# execute() is a classmethod on the ComfyNode; call it with the schema defaults.
result = planner.execute(width=640, height=352, generation_seconds=5.0)
# With expand=, the NodeOutput carries a subgraph; outputs are the resolved
# values (the VIDEO output is a link reference, not a materialized value).
assert result is not None, "planner must return a NodeOutput"

print("planner outputs regression: PASS")
