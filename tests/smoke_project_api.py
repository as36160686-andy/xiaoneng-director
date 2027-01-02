# -*- coding: utf-8 -*-
"""冒烟测试：全局项目管理 / 故事看板后端 API（不启动 ComfyUI，用桩替代 server 与 folder_paths）。

运行：python tests/smoke_project_api.py
"""

import asyncio
import json
import os
import sys
import tempfile
import types
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

TMP = Path(tempfile.mkdtemp(prefix="xnd_project_test_"))
os.environ["XIAONENG_DIRECTOR_HOME"] = str(TMP / "home")


class DummyRoutes:
    def __init__(self):
        self.items = {}

    def _reg(self, method, path):
        def deco(fn):
            self.items[(method, path)] = fn
            return fn
        return deco

    def get(self, path):
        return self._reg("GET", path)

    def post(self, path):
        return self._reg("POST", path)


routes = DummyRoutes()
server_mod = types.ModuleType("server")
server_mod.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=routes))
sys.modules["server"] = server_mod

FS = {"out": str(TMP / "default_output"), "in": str(TMP / "input")}
fake_fp = types.ModuleType("folder_paths")
fake_fp.get_output_directory = lambda: FS["out"]
fake_fp.set_output_directory = lambda value: FS.__setitem__("out", value)
fake_fp.get_input_directory = lambda: FS["in"]
sys.modules["folder_paths"] = fake_fp

import director_project_api as api  # noqa: E402


class FakeRequest:
    def __init__(self, body=None, query=None, match_info=None):
        self._body = body or {}
        self.query = query or {}
        self.match_info = match_info or {}
        self.can_read_body = True

    async def json(self):
        return self._body


def body_of(response):
    return json.loads(response.body.decode("utf-8"))


def main():
    assert FS["out"] == str(TMP / "default_output"), "initial output dir should stay original"

    # ── 1. 故事看板列表 / 数据 / 看板 HTML ────────────────────────────────
    sb = api.storyboards_dir() / "测试剧"
    sb.mkdir(parents=True)
    (sb / "board.html").write_text("<html><nav><button data-t='t0'>00 故事梗概</button></nav></html>", encoding="utf-8")
    (sb / "storyboard.json").write_text(json.dumps({
        "id": "测试剧", "title": "测试剧", "boardTitle": "测试剧短剧看板",
        "updatedAt": "2026-12-25T10:00:00", "stats": {"shots": 2, "total": 12},
        "assets": {"moss": [{"name": "图1 · 角色甲", "prompt": "MOSS P1"}],
                   "qwen": [{"name": "图1 · 角色甲", "prompt": "QWEN P1"}]},
        "voices": [{"name": "音频1 · 旁白", "prompt": "VOICE P1"}],
    }, ensure_ascii=False), encoding="utf-8")

    listed = body_of(asyncio.run(api.xnd_storyboard_list(FakeRequest())))
    assert listed["ok"] and len(listed["storyboards"]) == 1, listed
    item = listed["storyboards"][0]
    assert item["id"] == "测试剧" and item["mossCount"] == 1 and item["qwenCount"] == 1 and item["voiceCount"] == 1, item

    data = body_of(asyncio.run(api.xnd_storyboard_data(FakeRequest(match_info={"storyboard_id": "测试剧"}))))
    assert data["ok"] and data["storyboard"]["assets"]["moss"][0]["prompt"] == "MOSS P1", data
    assert data["storyboard"]["assets"]["qwen"][0]["name"] == "图1 · 角色甲", data

    bad = asyncio.run(api.xnd_storyboard_data(FakeRequest(match_info={"storyboard_id": "../evil"})))
    assert bad.status == 404, "path traversal should be rejected"

    board = asyncio.run(api.xnd_storyboard_board(FakeRequest(match_info={"storyboard_id": "测试剧"})))
    assert board.status == 200 and Path(board._path) == sb / "board.html", board

    # ── 2. 新建项目：建子目录 + 输出目录切换 ─────────────────────────────
    proj = TMP / "项目A"
    res = body_of(asyncio.run(api.xnd_project_new(FakeRequest(body={"dir": str(proj)}))))
    assert res["ok"] and res["name"] == "项目A" and res["dir"] == str(proj.resolve()), res
    for sub in ("images", "audio", "video", "_media"):
        assert (proj / sub).is_dir(), f"missing subdir {sub}"
    assert FS["out"] == str(proj.resolve()), FS["out"]
    assert api.active_project()["dir"] == str(proj.resolve())

    # ── 3. 保存项目：快照写入 + 素材复制到 _media + 故事看板备份 ────────────
    input_dir = Path(FS["in"]) / "minimax_h3_timeline_director"
    input_dir.mkdir(parents=True)
    (input_dir / "a.png").write_bytes(b"PNG-A")
    (input_dir / "v.wav").write_bytes(b"WAV-A")
    snapshot = {
        "name": "项目A",
        "storage": {"xnd.gen.params.v1": json.dumps({"p": 1}), "xnd.gen.presets.v1": "{}"},
        "video": {
            "timeline": {
                "images": [{"name": "a", "file": "minimax_h3_timeline_director/a.png"}],
                "audios": [{"file": "minimax_h3_timeline_director/v.wav"}],
                "videoClips": [],
            },
            "widgets": {"width": 960, "height": 544},
        },
        "storyboard": {"id": "测试剧", "title": "测试剧"},
    }
    saved = body_of(asyncio.run(api.xnd_project_save(FakeRequest(body={"snapshot": snapshot}))))
    assert saved["ok"] and saved["mediaCopied"] == 2, saved
    snapshot_file = proj / "xiaoneng_project.json"
    assert snapshot_file.is_file(), "project snapshot file missing"
    assert (proj / "_media" / "minimax_h3_timeline_director" / "a.png").read_bytes() == b"PNG-A"
    assert (proj / "_media" / "minimax_h3_timeline_director" / "v.wav").read_bytes() == b"WAV-A"
    assert (proj / "storyboard" / "board.html").is_file(), "storyboard backup missing"

    # ── 4. 项目文件列表（images/audio/video 子目录，经 /view?type=output 访问）──
    (proj / "images" / "图1 · 角色甲_00001_.png").write_bytes(b"IMG")
    (proj / "audio" / "音频1 · 旁白_00001_.wav").write_bytes(b"WAV")
    (proj / "video" / "S01-S05_00001_.mp4").write_bytes(b"MP4")
    img_files = body_of(asyncio.run(api.xnd_project_files(FakeRequest(query={"kind": "image"}))))
    assert [f["filename"] for f in img_files["files"]] == ["图1 · 角色甲_00001_.png"], img_files
    assert img_files["files"][0]["subfolder"] == "images" and img_files["files"][0]["type"] == "output"
    vid_files = body_of(asyncio.run(api.xnd_project_files(FakeRequest(query={"kind": "video"}))))
    assert [f["filename"] for f in vid_files["files"]] == ["S01-S05_00001_.mp4"], vid_files

    # ── 4b. 生成文件删除：项目目录优先；旧产物落在 ComfyUI 原始输出目录也能删 ──
    del_target = proj / "images" / "待删图片_00001_.png"
    del_target.write_bytes(b"DEL")
    deleted = body_of(asyncio.run(api.xnd_project_file_delete(
        FakeRequest(body={"filename": del_target.name, "subfolder": "images"}))))
    assert deleted["ok"] and deleted["deleted"] == "images/待删图片_00001_.png" and not del_target.exists(), deleted
    original_out = TMP / "default_output"
    (original_out / "legacy").mkdir(parents=True, exist_ok=True)
    legacy_file = original_out / "legacy" / "旧产物.png"
    legacy_file.write_bytes(b"OLD")
    # 活动项目是 项目A（当前输出目录=项目A），但旧产物在启动时原始输出目录：仍要删掉
    deleted_legacy = body_of(asyncio.run(api.xnd_project_file_delete(
        FakeRequest(body={"filename": "旧产物.png", "subfolder": "legacy"}))))
    assert deleted_legacy["ok"] and deleted_legacy["deleted"] == "legacy/旧产物.png" and not legacy_file.exists(), deleted_legacy
    bad_name = asyncio.run(api.xnd_project_file_delete(FakeRequest(body={"filename": "../逃逸.png"})))
    assert bad_name.status == 400, bad_name.status
    bad_sub = asyncio.run(api.xnd_project_file_delete(FakeRequest(body={"filename": "x.png", "subfolder": "../../"})))
    assert bad_sub.status == 400, bad_sub.status
    missing_del = asyncio.run(api.xnd_project_file_delete(FakeRequest(body={"filename": "不存在.png"})))
    assert missing_del.status == 404, missing_del.status

    # ── 5. 打开项目：清空/切回原始输出目录 → 还原素材与状态 ────────────────
    asyncio.run(api.xnd_project_clear_active(FakeRequest()))
    assert FS["out"] == str(TMP / "default_output"), "clearing project should restore original output dir"
    no_proj_file = Path(FS["out"]) / "无项目产物_00001_.png"
    no_proj_file.write_bytes(b"X")
    deleted_no_proj = body_of(asyncio.run(api.xnd_project_file_delete(FakeRequest(body={"filename": no_proj_file.name}))))
    assert deleted_no_proj["ok"] and not no_proj_file.exists(), deleted_no_proj
    (input_dir / "a.png").unlink()
    (input_dir / "v.wav").unlink()
    (sb / "storyboard.json").unlink()  # 共享目录丢一份也能从项目恢复
    opened = body_of(asyncio.run(api.xnd_project_open(FakeRequest(body={"dir": str(proj)}))))
    assert opened["ok"] and opened["mediaRestored"] == 2, opened
    reloaded = opened["snapshot"]
    assert reloaded["storage"]["xnd.gen.params.v1"] == json.dumps({"p": 1}), reloaded
    assert reloaded["video"]["timeline"]["images"][0]["file"] == "minimax_h3_timeline_director/a.png"
    assert reloaded["video"]["widgets"]["width"] == 960
    assert reloaded["storyboard"]["id"] == "测试剧"
    assert (input_dir / "a.png").read_bytes() == b"PNG-A", "media should be restored into input dir"
    assert (input_dir / "v.wav").read_bytes() == b"WAV-A"
    assert (sb / "storyboard.json").is_file(), "storyboard should be restored from project backup"
    assert FS["out"] == str(proj.resolve()), "opened project should own the output dir"

    # ── 6. 新建第二个项目：输出目录跟随切换，不混用旧项目 ──────────────────
    proj2 = TMP / "项目B"
    res2 = body_of(asyncio.run(api.xnd_project_new(FakeRequest(body={"dir": str(proj2), "name": "自定义名"}))))
    assert res2["ok"] and res2["name"] == "自定义名", res2
    assert FS["out"] == str(proj2.resolve()) and (proj2 / "images").is_dir()
    files2 = body_of(asyncio.run(api.xnd_project_files(FakeRequest(query={"kind": "image"}))))
    assert files2["files"] == [], files2

    # ── 7. 打开不存在项目 / 保存缺少快照等错误分支 ─────────────────────────
    missing = asyncio.run(api.xnd_project_open(FakeRequest(body={"dir": str(TMP / "不存在")})))
    assert missing.status == 404, missing.status
    bad_save = asyncio.run(api.xnd_project_save(FakeRequest(body={})))
    assert bad_save.status == 400, bad_save.status

    print("smoke_project_api: all checks passed")


if __name__ == "__main__":
    main()
