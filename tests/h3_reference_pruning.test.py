"""Regression: encode only the reference assets the final prompt addresses.

"异乡除夕" S03 selected 图1/图3/图5 + 音频1, but the board-wide bins still held
图2/图4/音频2 after the sparse merge.  Every bin asset was encoded as an H3
reference, so the mother's red-plaid shirt and voice leaked into the shot.
``_prune_unreferenced_reference_assets`` drops bin assets the final prompt
never mentions, and the encoder localizes labels against that pruned timeline.
"""
import ast
import logging
import pathlib
import re

SRC = pathlib.Path(__file__).resolve().parents[1] / "minimax_h3_timeline_director.py"
source = SRC.read_text(encoding="utf-8")
tree = ast.parse(source)
WANTED = {
    "_asset_global_index", "_audio_mode", "_localize_prompt_references",
    "_prune_unreferenced_reference_assets",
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
    "log": logging.getLogger("h3_reference_pruning_test"),
}
exec(compile(ast.Module(body=consts + funcs, type_ignores=[]), str(SRC), "exec"), ns)
prune = ns["_prune_unreferenced_reference_assets"]
localize = ns["_localize_prompt_references"]

images = [
    {"id": "i1", "name": "图1 · 林远.png", "file": "a/1.png"},
    {"id": "i2", "name": "图2 · 母亲.png", "file": "a/2.png"},
    {"id": "i3", "name": "图3 · 工厂宿舍.png", "file": "a/3.png"},
    {"id": "i4", "name": "图4 · 家乡灶间.png", "file": "a/4.png"},
    {"id": "i5", "name": "图5 · 旧智能手机.png", "file": "a/5.png"},
]
audios = [
    {"id": "a1", "name": "音频1 · 林远.flac", "file": "a/a1.flac", "audioMode": "reference"},
    {"id": "a2", "name": "音频2 · 母亲.flac", "file": "a/a2.flac", "audioMode": "reference"},
]
timeline = {"images": images, "audios": audios}

# 1. S03: prompt addresses 图1/图3/图5 and 音频1 only.
s03_prompt = (
    "<Subject 1> is the man (from <Picture 1>), <Picture 3> the dorm, "
    "<Picture 5> the phone, voice <audio 2>. <d>[zh]你好</d>"
)
kept, dropped = prune(timeline, s03_prompt)
assert [a["id"] for a in kept["images"]] == ["i1", "i3", "i5"], kept["images"]
assert [a["id"] for a in kept["audios"]] == ["a1"], kept["audios"]
assert len(dropped) == 3, dropped
# Source timeline is not mutated.
assert [a["id"] for a in timeline["images"]] == ["i1", "i2", "i3", "i4", "i5"]
assert [a["id"] for a in timeline["audios"]] == ["a1", "a2"]
# Labels are localized against the pruned bins: 图3 -> Picture 2, 图5 -> Picture 3,
# 音频1 -> Audio 1 (and 音频2 never enters the encoder).
localized = localize(s03_prompt, kept)
assert "<Picture 1>" in localized and "<Picture 2>" in localized
assert "<Picture 3>" in localized and "<Picture 5>" not in localized
assert "<Audio 1>" in localized and "<audio 2>" not in localized

# 2. No label of a kind -> that kind is untouched (legacy prompts).
kept, dropped = prune(timeline, "pure text-to-video shot")
assert [a["id"] for a in kept["images"]] == ["i1", "i2", "i3", "i4", "i5"]
assert [a["id"] for a in kept["audios"]] == ["a1", "a2"]
assert dropped == []
# Picture labels without audio labels leave audio bins untouched.
kept, _ = prune(timeline, "<Picture 1> waves")
assert [a["id"] for a in kept["images"]] == ["i1"]
assert [a["id"] for a in kept["audios"]] == ["a1", "a2"]

# 3. Only 音频2 addressed -> only a2 kept and remapped to <Audio 1>.
kept, _ = prune(timeline, "<Picture 1> speaks with <audio 3>")
assert [a["id"] for a in kept["images"]] == ["i1"]
assert [a["id"] for a in kept["audios"]] == ["a2"]
assert "<Audio 1>" in localize("<audio 3>", kept)

# 4. Locked soundtrack is target AV content and is never pruned.
locked = dict(audios[1], id="a3", name="音频3 · 环境底噪.flac", audioMode="locked")
kept, _ = prune({"images": images, "audios": audios + [locked]}, "<audio 2> <Picture 1>")
assert [a["id"] for a in kept["audios"]] == ["a1", "a3"], kept["audios"]

# 5. Unknown-identity assets cannot be addressed and are dropped when labels exist.
unknown = {"id": "u1", "name": "random.png", "file": "a/u.png"}
kept, _ = prune({"images": images + [unknown], "audios": []}, "<Picture 1>")
assert [a["id"] for a in kept["images"]] == ["i1"]

# 6. The encoder prunes with the final prompt and localizes on the same bins.
encode_fn = next(
    n for n in tree.body
    if isinstance(n, ast.FunctionDef) and n.name == "_encode_timeline_plan"
)
encode_src = ast.get_source_segment(source, encode_fn)
assert "_prune_unreferenced_reference_assets(\n        timeline, direct_prompt\n    )" in encode_src
assert "_build_references(\n        reference_timeline, target_width, target_height, length\n    )" in encode_src
assert "_localize_prompt_references(direct_prompt, reference_timeline)" in encode_src
# Side audio outputs still describe the original, unpruned timeline.
assert encode_src.index("_standalone_audio_track(timeline)") < encode_src.index("_prune_unreferenced_reference_assets(")

print("h3_reference_pruning: PASS")
