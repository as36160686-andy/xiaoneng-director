"""Regression: the material planner must emit exactly its declared outputs.

Removing the Omni media bundle output in 0.9.2 also removed the planner's
``return io.NodeOutput(...)`` line without replacing it. The node then yielded
zero outputs and ComfyUI's cache_update raised
``IndexError: list index out of range`` on ``value.outputs[from_socket]``.
This test locks the planner's output count to its schema so a future edit
cannot reintroduce the crash. 0.9.4 removes the unused Prompt Index input and
Material Plan output; only Segment Plan (slot 0) remains.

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
assert input_names == ["width", "height", "generation_seconds", "timeline_data"], input_names
output_names = [getattr(o, "display_name", None) for o in schema.outputs]
assert output_names == ["Segment Plan"], output_names

# execute() is a classmethod on the ComfyNode; call it with the schema defaults.
result = tuple(planner.execute(width=640, height=352, generation_seconds=5.0))
assert len(result) == len(schema.outputs) == 1, (
    "Planner returned %d values for %d declared outputs; ComfyUI will raise "
    "IndexError on value.outputs[from_socket]" % (len(result), len(schema.outputs))
)
segment_plan = result[0]
assert segment_plan["type"] == "MINIMAX_H3_TIMELINE_PLAN"

print("planner outputs regression: PASS")
