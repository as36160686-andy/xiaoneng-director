"""v0.45.0 regression: board-wide asset numbers stay stable across segments.

The "异乡除夕" run exposed a chain of silent failures when segments were
exported with sparse reference bins:
  1. manually imported assets carried no ``globalIndex``, so ``<Picture N>`` /
     ``<audio N>`` lost their anchor to the encoded reference insertion order;
  2. ``_merge_indexed_segment_assets`` overwrote library slots by array
     position, so a segment carrying only ``[图3]`` erased ``图1/林远`` from
     slot 0 of every later segment;
  3. unresolvable ``<audio N>`` labels were left verbatim in the prompt and
     leaked into the generated frame as burned-in subtitle text.
"""
import ast
import logging
import pathlib
import re
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "minimax_h3_timeline_director.py"
tree = ast.parse(SRC.read_text(encoding="utf-8"))
WANTED = {
    "_asset_global_index", "_audio_mode", "_merge_indexed_segment_assets",
    "_localize_prompt_references",
}
funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in WANTED]
assert len(funcs) == len(WANTED), f"missing helpers: {WANTED - {n.name for n in funcs}}"
consts = [
    n for n in tree.body if isinstance(n, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == "_H3_PROMPT_REFERENCE_RE" for t in n.targets)
]
assert len(consts) == 1, "missing _H3_PROMPT_REFERENCE_RE"
ns = {
    "Any": object, "re": re, "MAX_REF_IMAGES": 30, "MAX_REF_AUDIOS": 20,
    "log": logging.getLogger("h3_global_slots_test"),
}
exec(compile(ast.Module(body=consts + funcs, type_ignores=[]), str(SRC), "exec"), ns)

asset_global_index = ns["_asset_global_index"]
merge_slots = ns["_merge_indexed_segment_assets"]
localize = ns["_localize_prompt_references"]

# 1. globalIndex from either explicit metadata or the project asset filename.
assert asset_global_index({"globalIndex": 4}) == 4
assert asset_global_index({"name": "图1 · 林远_00001_.png"}) == 1
assert asset_global_index({"name": "stage/图5_旧智能手机.png"}) == 5
assert asset_global_index({"name": "音频1 · 林远_00001.flac"}) == 2
assert asset_global_index({"name": "音频2 · 母亲_00001.flac"}) == 3
assert asset_global_index({"name": "random.png"}) is None

# 2. A sparse [图3] segment bin must not overwrite slot 0 (图1/林远).
images = [
    {"id": "i1", "name": "图1 · 林远.png", "file": "a/1.png"},
    {"id": "i2", "name": "图2 · 母亲.png", "file": "a/2.png"},
    {"id": "i3", "name": "图3 · 工厂宿舍.png", "file": "a/3.png"},
    {"id": "i4", "name": "图4 · 家乡灶间.png", "file": "a/4.png"},
    {"id": "i5", "name": "图5 · 旧智能手机.png", "file": "a/5.png"},
]
seg3 = merge_slots(images, ["i3"], 9)
assert [a["id"] for a in seg3] == ["i1", "i2", "i3", "i4", "i5"], seg3
assert localize("<Picture 1> <Picture 3>", {"images": seg3, "audios": []}) == "<Picture 1> <Picture 3>"

# A sparse [图2] segment bin lands in slot 1, keeping 图1 intact.
seg2 = merge_slots(images, ["i2"], 9)
assert [a["id"] for a in seg2] == ["i1", "i2", "i3", "i4", "i5"], seg2

# Explicit globalIndex takes priority over position (e.g. reordered manual bin).
indexed = [{"id": f"g{n}", "globalIndex": n, "file": f"a/{n}.png"} for n in (1, 2, 3)]
assert [a["id"] for a in merge_slots(indexed, ["g3"], 9)] == ["g1", "g2", "g3"]

# 3. Audio bin numbering: 音频1 -> <audio 2>, 音频2 -> <audio 3>.
audios = [
    {"id": "a1", "name": "音频1 · 林远.flac", "file": "a/a1.flac", "audioMode": "reference"},
    {"id": "a2", "name": "音频2 · 母亲.flac", "file": "a/a2.flac", "audioMode": "reference"},
]
assert [a["id"] for a in merge_slots(audios, ["a2"], 3, skip_locked_audio=True)] == ["a1", "a2"]
assert localize("<audio 2> <audio 3>", {"images": [], "audios": audios}) == "<Audio 1> <Audio 2>"
# Dangling <audio 3> is stripped rather than remaining as literal prompt text.
assert localize("<Picture 1> <audio 2> <audio 3>", {"images": images[:1], "audios": audios[:1]}).strip() == "<Picture 1> <Audio 1>"

print("h3_global_slots: PASS")
