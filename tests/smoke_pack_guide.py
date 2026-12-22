"""Director-pack import: per-segment guide overlap contract.

Current contract (v0.9.9+): guidance applies only when the pack declares
``output.continuityEnabled`` AND the segment declares ``continuityFromPrev``;
the applied window snaps to a legal 5+17n value. With neither flag set the
import produces hard cuts (no overlap).

Run with ComfyUI's venv python (has aiohttp + torch):
    .venv/Scripts/python.exe tests/smoke_pack_guide.py

Mocks the minimal ComfyUI runtime so timeline_pack can be imported, then
exercises the real _legit_guide_frames and _map_director_pack functions.
"""
import importlib
import json
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve()
PLUGIN = HERE.parent.parent
BASE = PLUGIN.parent.parent  # .../ComfyUI


def _install_mocks():
    class _Routes:
        def _d(self, *a, **k):
            def w(fn):
                return fn
            return w
        post = get = put = delete = _d

    class _Inst:
        routes = _Routes()

    srv = types.ModuleType("server")
    srv.PromptServer = type("PS", (), {"instance": _Inst()})
    srv.__file__ = "server.py"
    sys.modules.setdefault("server", srv)

    class _FP(types.ModuleType):
        def __getattr__(self, n):
            if n.startswith(("get_", "add_")):
                return lambda *a, **k: (os.path.join(str(BASE), "output")
                                        if n == "get_output_directory" else None)
            if n.endswith("_dir"):
                return os.path.join(str(BASE), n)
            return {}

    fp = _FP("folder_paths")
    fp.__file__ = os.path.join(str(BASE), "folder_paths.py")
    fp.models_dir = os.path.join(str(BASE), "models")
    sys.modules["folder_paths"] = fp

    sys.path.insert(0, str(BASE))
    pkg = types.ModuleType("mmh3pkg_test")
    pkg.__path__ = [str(PLUGIN)]
    pkg.__file__ = str(PLUGIN / "__init__.py")
    sys.modules["mmh3pkg_test"] = pkg


def main():
    _install_mocks()
    m = importlib.import_module("mmh3pkg_test.timeline_pack")

    # Alignment: default 39, pack override honoured, snap to 5+17n, cap clamp.
    assert m.DEFAULT_GUIDE_OVERLAP == 39
    assert m._legit_guide_frames(39, 106) == 39
    assert m._legit_guide_frames(22, 106) == 22
    assert m._legit_guide_frames(56, 106) == 56
    assert m._legit_guide_frames(40, 106) == 39
    assert m._legit_guide_frames(39, 20) == 5
    assert m._legit_guide_frames(39, 3) == 1
    assert m._legit_guide_frames(39, 0) == 0

    tmp = Path(tempfile.mkdtemp(prefix="m3td_pkguide_"))

    def write(src):
        (tmp / "timeline.json").write_text(json.dumps(src), encoding="utf-8")

    base_src = {
        "global": {"prompt": "test"},
        "output": {"width": 864, "height": 480},
        "segments": [
            {"frameCount": 124, "prompt": "s1"},
            {"frameCount": 107, "prompt": "s2"},
            {"frameCount": 124, "prompt": "s3"},
        ],
    }

    # Default (no continuity flags at all): hard cuts, no overlap. Guidance
    # requires BOTH the pack master switch and the per-segment flag.
    write(base_src)
    state = m._map_director_pack(tmp, "testid")
    segs = state["segmentConfig"]["segments"]
    assert (segs[0]["startFrame"], segs[0]["endFrame"]) == (0, 124)
    assert (segs[1]["startFrame"], segs[1]["endFrame"]) == (124, 231)
    assert (segs[2]["startFrame"], segs[2]["endFrame"]) == (231, 355)
    seams = [segs[i]["endFrame"] - segs[i + 1]["startFrame"]
             for i in range(len(segs) - 1)]
    assert seams == [0, 0], seams
    assert state["guideOverlapFrames"] == 0

    # Pack-declared overlap alone is not enough without the master switch.
    src2 = dict(base_src)
    src2["output"] = {"width": 864, "height": 480, "continuityOverlapFrames": 22}
    write(src2)
    state2 = m._map_director_pack(tmp, "testid2")
    assert state2["segmentConfig"]["segments"][1]["startFrame"] == 124
    assert state2["guideOverlapFrames"] == 0

    # Master switch + declared overlap: every non-first seam gets the window.
    src2b = dict(base_src)
    src2b["output"] = {
        "width": 864, "height": 480,
        "continuityEnabled": True, "continuityOverlapFrames": 22,
    }
    write(src2b)
    state2b = m._map_director_pack(tmp, "testid2b")
    assert state2b["segmentConfig"]["segments"][1]["startFrame"] == 102
    assert state2b["guideOverlapFrames"] == 22

    # Single segment: no overlap.
    write({"global": {"prompt": "x"}, "output": {},
           "segments": [{"frameCount": 124, "prompt": "only"}]})
    state3 = m._map_director_pack(tmp, "testid3")
    assert state3["guideOverlapFrames"] == 0
    assert state3["segmentConfig"]["segments"][0]["startFrame"] == 0

    # Per-segment continuityFromPrev: pack-declared guide flags are honoured.
    # Simulates the 聊斋 project: S01→S02→S03→S04 all have continuityFromPrev=True
    # (same scene + same character), but S04→S05 has continuityFromPrev=False
    # (character change from 柳生 to 青狐).
    src4 = {
        "global": {"prompt": "test"},
        "output": {
            "width": 864, "height": 480,
            "continuityEnabled": True, "continuityOverlapFrames": 22,
        },
        "segments": [
            {"frameCount": 124, "prompt": "s1", "continuityFromPrev": False},  # first seg
            {"frameCount": 120, "prompt": "s2", "continuityFromPrev": True},   # same char
            {"frameCount": 120, "prompt": "s3", "continuityFromPrev": True},   # same char
            {"frameCount": 124, "prompt": "s4", "continuityFromPrev": False},  # char change
        ],
    }
    write(src4)
    state4 = m._map_director_pack(tmp, "testid4")
    segs4 = state4["segmentConfig"]["segments"]
    # S01: no overlap (first segment)
    assert (segs4[0]["startFrame"], segs4[0]["endFrame"]) == (0, 124)
    # S02: overlap 22 (continuityFromPrev=True)
    assert (segs4[1]["startFrame"], segs4[1]["endFrame"]) == (102, 222)
    # S03: overlap 22 (continuityFromPrev=True)
    assert (segs4[2]["startFrame"], segs4[2]["endFrame"]) == (200, 320)
    # S04: NO overlap (continuityFromPrev=False, char change)
    assert (segs4[3]["startFrame"], segs4[3]["endFrame"]) == (320, 444)
    # Verify seam overlap: only S01→S02 and S02→S03 have overlap
    seams4 = [segs4[i]["endFrame"] - segs4[i + 1]["startFrame"] for i in range(3)]
    assert seams4 == [22, 22, 0], f"Expected [22, 22, 0], got {seams4}"

    print("pack guide overlap: PASS (default hard-cut, master gate, override 22, snap, single-seg, per-seg continuityFromPrev)")


if __name__ == "__main__":
    main()
