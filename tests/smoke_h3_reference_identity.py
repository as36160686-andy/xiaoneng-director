"""Regression: board-wide H3 prompt labels stay identical and resolve to local slots at encode.

Run with ComfyUI's Python:
    .venv/Scripts/python.exe tests/smoke_h3_reference_identity.py
"""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import types
import zipfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
BASE = PLUGIN.parent.parent  # .../ComfyUI
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import torch  # noqa: E402
from aiohttp import web  # noqa: E402
from server import PromptServer  # noqa: E402


def load_plugin():
    if not hasattr(PromptServer, "instance"):
        PromptServer.instance = types.SimpleNamespace(routes=web.RouteTableDef())
    name = "minimax_h3_reference_identity_smoke"
    spec = importlib.util.spec_from_file_location(
        name, PLUGIN / "__init__.py", submodule_search_locations=[str(PLUGIN)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return name


def test_localize(backend) -> None:
    loc = backend._localize_prompt_references
    # Sparse board numbers 1/3/5 with a duplicate entry (occupies a real slot).
    timeline = {
        "images": [
            {"file": "a.png", "globalIndex": 1},
            {"file": "b.png", "globalIndex": 3},
            {"file": "b2.png", "globalIndex": 3},  # duplicate copy still occupies slot 3
            {"file": "d.png", "globalIndex": 5},
            {"file": "native.png"},  # manual asset without globalIndex
            {"file": "", "globalIndex": 7},  # ignored (no file)
        ],
        "audios": [
            {"file": "v.wav", "globalIndex": 1},
            {"file": "locked.wav", "audioMode": "locked"},  # locked track is not a reference slot
            {"file": "c.wav", "globalIndex": 3},
            {"file": "c2.wav", "globalIndex": 3},
        ],
    }
    prompt = (
        "<Picture 1> then <Picture 3> then <Picture 5> then <Picture 7>\n"
        "<picture 5> lowercase, <Picture 9> unknown, <audio 1> <audio 3> <Audio 3>"
    )
    out = loc(prompt, timeline)
    assert out == (
        "<Picture 1> then <Picture 2> then <Picture 4> then <Picture 7>\n"
        "<Picture 4> lowercase, <Picture 9> unknown, <Audio 1> <Audio 2> <Audio 2>"
    ), out
    # Original timeline untouched, prompt with nothing to map untouched.
    assert timeline["images"][1]["globalIndex"] == 3
    assert loc("plain <Picture 1>", {"images": [{"file": "x"}], "audios": []}) == "plain <Picture 1>"
    assert loc("<Picture 3>", {"images": [], "audios": []}) == "<Picture 3>"
    # Manual / legacy assets without globalIndex keep their positional labels.
    manual = {"images": [{"file": str(i)} for i in range(4)], "audios": []}
    assert loc("<Picture 1> <Picture 3>", manual) == "<Picture 1> <Picture 3>"
    # Caps: images stop at MAX_REF_IMAGES, audios at MAX_REF_AUDIOS.
    many = {"images": [{"file": f"i{i}"} for i in range(30)] + [{"file": "x", "globalIndex": 40}], "audios": []}
    assert loc("<Picture 40>", many) == "<Picture 40>"
    many["images"] = [{"file": f"i{i}"} for i in range(29)] + [{"file": "x", "globalIndex": 40}]
    assert loc("<Picture 40>", many) == "<Picture 30>"


class FakeClip:
    def __init__(self):
        self.prompt = None
        self.ref_items = None

    def tokenize(self, prompt, minimax_ref_items):
        self.prompt = prompt
        self.ref_items = minimax_ref_items
        return {"tokens": prompt}

    @staticmethod
    def encode_from_tokens_scheduled(tokens):
        return [[torch.zeros((1, 1, 1)), {"tokens": tokens}]]


def test_encode_wiring(backend) -> None:
    captured = {}

    def fake_build(timeline, target_width, target_height, length):
        captured["timeline"] = timeline
        return {"ref_image_0": torch.zeros(1)}, {}, {}, {}, []

    def fake_execute(clip, vae, audio_vae, prompt, *args):
        captured["prompt"] = prompt
        return [[torch.zeros((1, 1, 1)), {"ok": True}]], {"latent": True}

    backend._build_references = fake_build
    backend._execute_h3_independent_first = fake_execute
    backend._apply_h3_guides = lambda conditioning, latent, vae, audio_vae, guides: conditioning
    backend._standalone_audio_track = lambda timeline: {"waveform": "standalone"}
    backend.h3_nodes = types.SimpleNamespace()

    timeline = {
        "selection": {"start": 0.0, "duration": 5.0},
        "videoClips": [],
        "images": [{"file": "a.png", "globalIndex": 1}, {"file": "c.png", "globalIndex": 3}],
        "audios": [{"file": "x.wav", "globalIndex": 2}],
    }
    plan = backend._create_timeline_plan(json.dumps(timeline), 640, 384, 5.0)
    clip = FakeClip()
    backend._encode_timeline_plan(
        plan, clip, vae=None, audio_vae=None,
        prompt="<Picture 1> and <Picture 3> with <audio 2>",
        ref_image_size="match",
    )
    assert captured["prompt"] == "<Picture 1> and <Picture 2> with <Audio 1>", captured["prompt"]
    assert captured["timeline"]["images"][1]["globalIndex"] == 3, "stored timeline must stay untouched"


def test_pack_mapping(pkg_name: str) -> None:
    import importlib

    tp = importlib.import_module(f"{pkg_name}.timeline_pack")
    tmp = Path(tempfile.mkdtemp(prefix="m3td_refid_"))
    for name in ("p1.png", "p3.png", "gen.png", "a2.wav"):
        (tmp / name).write_bytes(b"media")

    def fake_copy(extracted, rel, pack_id):
        return f"media/{pack_id}/{Path(rel).name}" if (extracted / rel).is_file() else None

    tp._copy_media_to_input = fake_copy
    src = {
        "global": {
            "prompt": "global",
            "refs": [
                {"index": 0, "imageFile": "p1.png", "fileName": "图1.png"},
                {"index": 2, "imageFile": "p3.png", "fileName": "图3.png"},
                {"index": 4, "imageFile": "", "fileName": "missing"},  # empty slot, no copy
            ],
            "refAudios": [{"index": 1, "audioFile": "a2.wav", "fileName": "音频1_陈默.wav"}],
        },
        "output": {"width": 864, "height": 480, "continuityEnabled": False},
        "segments": [
            {
                "frameCount": 124,
                "prompt": "<Picture 3> and <audio 2>",
                "refs": [{"index": 2, "imageFile": "p3.png", "fileName": "图3.png"}],
                "refAudios": [{"index": 1, "audioFile": "a2.wav", "fileName": "音频1_陈默.wav"}],
                "genImage": {"imageFile": "gen.png"},
            }
        ],
    }
    (tmp / "timeline.json").write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    state = tp._map_director_pack(tmp, "pid")
    img_g = [(a["name"], a.get("globalIndex")) for a in state["images"]]
    assert img_g == [
        ("图1.png", 1), ("图3.png", 3), ("图3.png", 3), ("gen.png", None),
    ], img_g
    aud_g = [(a["name"], a.get("globalIndex")) for a in state["audios"]]
    assert aud_g == [("音频1_陈默.wav", 2), ("音频1_陈默.wav", 2)], aud_g
    seg = state["segmentConfig"]["segments"][0]
    img_by_id = {a["id"]: a for a in state["images"]}
    aud_by_id = {a["id"]: a for a in state["audios"]}
    assert [img_by_id[i].get("globalIndex") for i in seg["images"][1:]] == [3], seg["images"]
    assert img_by_id[seg["images"][0]].get("globalIndex") is None, "genImage is not a prompt picture slot"
    assert [aud_by_id[i].get("globalIndex") for i in seg["audios"]] == [2], seg["audios"]

    # Native export keeps globalIndex in timeline.json (so a roundtrip stays anchored).
    media = tmp / "a.png"
    media.write_bytes(b"png")
    tp._load_media = lambda state_obj, rel: media
    native = {
        "fps": 24, "images": [{"id": "i1", "file": "a.png", "name": "a.png", "globalIndex": 3}],
        "audios": [{"id": "a1", "file": "a.png", "name": "x.wav", "audioMode": "reference", "globalIndex": 2}],
        "videoClips": [], "segmentConfig": {"count": 1, "segments": [{"images": ["i1"], "audios": ["a1"]}]},
    }
    data = tp.build_native_pack(native)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        stored = json.loads(zf.read("timeline.json").decode("utf-8"))
    assert stored["images"][0]["globalIndex"] == 3
    assert stored["audios"][0]["globalIndex"] == 2


def main() -> None:
    pkg = load_plugin()
    backend = sys.modules[f"{pkg}.minimax_h3_timeline_director"]
    test_localize(backend)
    test_encode_wiring(backend)
    test_pack_mapping(pkg)
    api_src = (PLUGIN / "director_project_api.py").read_text(encoding="utf-8")
    assert '"globalIndex": num' in api_src and api_src.count('"globalIndex": num') == 2, "asset-slots must stamp globalIndex"
    print("H3 reference identity smoke test passed")


if __name__ == "__main__":
    main()
