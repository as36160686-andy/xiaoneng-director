# -*- coding: utf-8 -*-
"""离线回归测试：后端强制物理删除 helper 与全部删除路由。

用临时目录夹具 + server/folder_paths 桩运行，不启动 ComfyUI、不提交 8188、
不触碰真实用户资产。

运行：<ComfyUI>/standalone-env/python.exe tests/test_physical_delete.py
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN))

TMP = Path(tempfile.mkdtemp(prefix="xnd_physical_delete_test_"))
os.environ["XIAONENG_DIRECTOR_HOME"] = str(TMP / "home")
os.environ.pop("XIAONENG_DIRECTOR_PROJECT_ROOTS", None)


class DummyRoutes:
    def __init__(self):
        self.items: dict[tuple[str, str], object] = {}

    def _reg(self, method, path):
        def deco(fn):
            self.items[(method, path)] = fn
            return fn
        return deco

    def get(self, path):
        return self._reg("GET", path)

    def post(self, path):
        return self._reg("POST", path)


ROUTES = DummyRoutes()
server_mod = types.ModuleType("server")
server_mod.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=ROUTES))
sys.modules["server"] = server_mod

FS = {"out": str(TMP / "default_output"), "in": str(TMP / "input")}
folder_paths = types.ModuleType("folder_paths")
folder_paths.get_output_directory = lambda: FS["out"]
folder_paths.set_output_directory = lambda value: FS.__setitem__("out", value)
folder_paths.get_input_directory = lambda: FS["in"]
sys.modules["folder_paths"] = folder_paths

# 轻量桩：仅满足 minimax_h3_timeline_director 模块导入期的依赖
def _install_timeline_stubs():
    def mod(name, **attrs):
        stub = types.ModuleType(name)
        for key, value in attrs.items():
            setattr(stub, key, value)
        sys.modules[name] = stub
        return stub

    mod("av")
    mod("numpy", ndarray=object)
    mod("torch", Tensor=object)
    pil = mod("PIL")
    pil.Image = mod("PIL.Image", Image=object)
    pil.ImageOps = mod("PIL.ImageOps")
    mod("node_helpers")
    cli = mod("comfy")
    cli.cli_args = mod("comfy.cli_args", args=types.SimpleNamespace())
    comfy_api = mod("comfy_api")
    comfy_api.input_impl = mod("comfy_api.input_impl", VideoFromFile=object)
    comfy_api.input = mod("comfy_api.input", VideoInput=object)
    latest = mod(
        "comfy_api.latest", InputImpl=object, Types=object,
        io=types.SimpleNamespace(Custom=lambda *a, **k: object(), ComfyNode=object),
    )
    latest.ui = types.SimpleNamespace(_api_ui=object())
    mod("comfy_api.latest._input_impl")
    mod("comfy_api.latest._input_impl.video_types", conformed_frame_indices=lambda *a, **k: None)
    mod("comfy_execution")
    mod("comfy_execution.graph_utils", GraphBuilder=object)
    extras = mod("comfy_extras")
    extras.nodes_minimax_h3 = mod("comfy_extras.nodes_minimax_h3")
    video_inputs = [types.SimpleNamespace(id="fps", default=30.0, tooltip="", options=[])]
    save_inputs = [types.SimpleNamespace(id="format", default="mp4", tooltip="", options=[])]
    extras.nodes_video = mod(
        "comfy_extras.nodes_video",
        CreateVideo=types.SimpleNamespace(define_schema=lambda: types.SimpleNamespace(inputs=video_inputs)),
        SaveVideo=types.SimpleNamespace(define_schema=lambda: types.SimpleNamespace(inputs=save_inputs)),
    )


_install_timeline_stubs()

import director_physical_delete as pd  # noqa: E402
import director_project_api as project_api  # noqa: E402
import director_edit_api as edit_api  # noqa: E402
import minimax_h3_timeline_director as timeline_api  # noqa: E402

pkg = types.ModuleType("xiaoneng-director")
pkg.__path__ = [str(PLUGIN)]
sys.modules["xiaoneng-director"] = pkg
finite_segments = types.ModuleType("xiaoneng-director.minimax_h3_finite_segments")
finite_segments.SEGMENT_CACHE_FOLDER = "minimax_h3_segment_cache"
finite_segments._reset_segment_cache_indexes = lambda: None
sys.modules["xiaoneng-director.minimax_h3_finite_segments"] = finite_segments
cache_api = importlib.import_module("xiaoneng-director.segment_cache_api")


class FakeRequest:
    def __init__(self, body=None, query=None, match_info=None):
        self._body = body or {}
        self.query = query or {}
        self.match_info = match_info or {}
        self.can_read_body = True

    async def json(self):
        return self._body


def call(fn, body=None, **kwargs):
    return asyncio.run(fn(FakeRequest(body, **kwargs)))


def body_of(response):
    return json.loads(response.body.decode("utf-8"))


def win32_lock(exc):
    err = PermissionError("WinError 32: The process cannot access the file")
    err.winerror = 32
    raise err


class PhysicalDeleteHelperTests(unittest.TestCase):
    def setUp(self):
        self.root = TMP / "helper_root"
        self.root.mkdir(parents=True, exist_ok=True)

    def test_delete_file_unlinks_and_reports_missing(self):
        target = self.root / "a.mp4"
        target.write_bytes(b"VIDEO")
        outcome = pd.delete_file(target, self.root, delay=0)
        self.assertTrue(outcome["ok"] and outcome["deleted"])
        self.assertFalse(target.exists())
        missing = pd.delete_file(target, self.root, delay=0)
        self.assertTrue(missing["ok"] and not missing["deleted"])

    def test_delete_file_retries_transient_win32_handle(self):
        target = self.root / "locked.mp4"
        target.write_bytes(b"LOCK")
        real_unlink = Path.unlink
        attempts = {"count": 0}

        def flaky(self, *args, **kwargs):
            if self == target and attempts["count"] < 2:
                attempts["count"] += 1
                win32_lock(None)
            return real_unlink(self, *args, **kwargs)

        with mock.patch.object(Path, "unlink", autospec=True, side_effect=flaky):
            outcome = pd.delete_file(target, self.root, retries=4, delay=0.001)
        self.assertTrue(outcome["ok"], outcome)
        self.assertEqual(outcome["attempts"], 3)
        self.assertFalse(target.exists())

    def test_delete_file_permanent_lock_fails_explicitly(self):
        target = self.root / "stuck.mp4"
        target.write_bytes(b"STUCK")
        with mock.patch.object(Path, "unlink", autospec=True, side_effect=lambda self, *a, **k: win32_lock(None)):
            outcome = pd.delete_file(target, self.root, retries=2, delay=0)
        self.assertFalse(outcome["ok"])
        self.assertIn("32", outcome["error"])
        self.assertEqual(outcome["attempts"], 2)
        self.assertTrue(target.exists(), "失败时不得声称已删除")

    def test_reject_traversal_symlink_and_root(self):
        outside = TMP / "outside.txt"
        outside.write_bytes(b"KEEP")
        with self.assertRaises(pd.UnsafeDeletePath):
            pd.resolve_delete_target("../outside.txt", self.root)
        with self.assertRaises(pd.UnsafeDeletePath):
            pd.resolve_delete_target(str(outside), self.root)
        with self.assertRaises(pd.UnsafeDeletePath):
            pd.resolve_delete_target(self.root, self.root)
        link = self.root / "escape.txt"
        link.write_bytes(b"LINK")
        real_is_symlink = Path.is_symlink
        with mock.patch.object(Path, "is_symlink", autospec=True,
                               side_effect=lambda self: self == link or real_is_symlink(self)):
            with self.assertRaises(pd.UnsafeDeletePath):
                pd.resolve_delete_target(link, self.root)
        self.assertTrue(outside.exists())

    def test_delete_tree_recursive_and_reports_per_file_failure(self):
        tree = self.root / "folder"
        nested = tree / "sub"
        nested.mkdir(parents=True)
        good = tree / "good.txt"
        bad = nested / "bad.txt"
        good.write_bytes(b"G")
        bad.write_bytes(b"B")
        outcome = pd.delete_tree(tree, self.root, delay=0)
        self.assertTrue(outcome["ok"], outcome)
        self.assertFalse(tree.exists())

        tree.mkdir()
        good.write_bytes(b"G")
        bad.parent.mkdir(parents=True)
        bad.write_bytes(b"B")
        real_unlink = os.unlink

        def locked_only(self, *args, **kwargs):
            if Path(self) == bad:
                win32_lock(None)
            return real_unlink(self, *args, **kwargs)

        with mock.patch.object(pd.os, "unlink", autospec=True, side_effect=locked_only):
            failed = pd.delete_tree(tree, self.root, retries=1, delay=0)
        self.assertFalse(failed["ok"])
        self.assertTrue(any(entry["path"] == str(bad) and "32" in entry["error"] for entry in failed["failed"]), failed)
        self.assertTrue(tree.exists())


class RoutePhysicalDeleteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = TMP / "home"
        cls.out = TMP / "default_output"
        cls.inp = TMP / "input"
        for path in (cls.home, cls.out, cls.inp):
            path.mkdir(parents=True, exist_ok=True)

    def setUp(self):
        self.proj = TMP / f"项目_{id(self)}"
        self.addCleanup(self._cleanup)
        self._orig_out = FS["out"]
        FS["out"] = str(self.proj)

    def _cleanup(self):
        FS["out"] = self._orig_out
        project_api.active_project_file().unlink(missing_ok=True)
        project_api.projects_registry_file().unlink(missing_ok=True)

    def _register_project(self, directory: Path, name: str = "P"):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "xiaoneng_project.json").write_text(json.dumps({"name": name}), encoding="utf-8")
        project_api._registry_upsert(directory, name)
        return directory

    def test_edit_delete_physically_removes_and_reports_lock(self):
        root = Path(edit_api._out_root()).resolve()
        target = root / "video" / "clip.mp4"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"MP4")
        fn = ROUTES.items[("POST", "/xiaoneng-director/edit/delete")]
        ok = body_of(call(fn, {"rel": "video/clip.mp4"}))
        self.assertTrue(ok["ok"] and not target.exists())

        target.write_bytes(b"MP4")
        with mock.patch.object(Path, "unlink", autospec=True, side_effect=lambda self, *a, **k: win32_lock(None)):
            resp = call(fn, {"rel": "video/clip.mp4"})
        data = body_of(resp)
        self.assertEqual(resp.status, 500)
        self.assertFalse(data["ok"] and not data.get("failed"))
        self.assertIn("32", data["error"])
        self.assertTrue(target.exists())

    def test_project_file_delete_removes_all_copies_and_input_assets(self):
        self._register_project(self.proj)
        project_api._set_active_project(self.proj, "项目")
        active_copy = self.proj / "images" / "same.png"
        orig_copy = Path(project_api._ORIGINAL_OUTPUT_DIR) / "images" / "same.png"
        active_copy.parent.mkdir(parents=True, exist_ok=True)
        orig_copy.parent.mkdir(parents=True, exist_ok=True)
        active_copy.write_bytes(b"A")
        orig_copy.write_bytes(b"B")
        fn = ROUTES.items[("POST", "/xiaoneng-director/project/file-delete")]
        resp = call(fn, {"filename": "same.png", "subfolder": "images"})
        data = body_of(resp)
        self.assertEqual(resp.status, 200, data)
        self.assertTrue(data["ok"])
        self.assertFalse(active_copy.exists() and not orig_copy.exists(), "同一文件的两个磁盘副本都必须删除")

        with mock.patch.object(Path, "unlink", autospec=True, side_effect=lambda self, *a, **k: win32_lock(None)):
            active_copy.write_bytes(b"A")
            locked = call(fn, {"filename": "same.png", "subfolder": "images"})
        self.assertEqual(locked.status, 500, locked.status)
        self.assertFalse(body_of(locked)["ok"])
        self.assertTrue(active_copy.exists())

        upload = Path(FS["in"]) / "minimax_h3_timeline_director" / "asset.png"
        upload.parent.mkdir(parents=True, exist_ok=True)
        upload.write_bytes(b"PNG")
        inp = call(fn, {"filename": "asset.png", "type": "input"})
        self.assertEqual(inp.status, 200, inp.status)
        self.assertFalse(upload.exists())

    def test_project_delete_whitelist_and_real_rmtree(self):
        self._register_project(self.proj)
        project_api._set_active_project(self.proj, "项目")
        (self.proj / "storyboard").mkdir()
        (self.proj / "storyboard" / "board.html").write_text("<html/>", encoding="utf-8")
        (self.proj / "storyboard" / "storyboard.json").write_text(
            json.dumps({"id": "board-x"}), encoding="utf-8")
        lib = project_api.storyboards_dir() / "board-x"
        lib.mkdir(parents=True, exist_ok=True)
        (lib / "board.html").write_text("<html/>", encoding="utf-8")

        fn = ROUTES.items[("POST", "/xiaoneng-director/project/delete")]
        foreign = TMP / "not_a_project"
        foreign.mkdir(exist_ok=True)
        (foreign / "keep.txt").write_bytes(b"KEEP")
        bad = call(fn, {"dirs": [str(foreign)]})
        self.assertEqual(bad.status, 500, bad.status)
        self.assertTrue((foreign / "keep.txt").exists(), "未注册任意目录必须拒绝删除")

        ok = call(fn, {"dirs": [str(self.proj)]})
        self.assertEqual(ok.status, 200, ok.status)
        self.assertTrue(body_of(ok)["ok"])
        self.assertFalse(self.proj.exists())
        self.assertFalse(lib.exists(), "绑定孤儿看板也应物理删除")
        self.assertFalse(project_api.active_project_file().exists(), "活动指针必须清理")

    def test_storyboard_delete_removes_all_registered_project_copies(self):
        sb_id = "multi-copy-board"
        lib = project_api.storyboards_dir() / sb_id
        lib.mkdir(parents=True, exist_ok=True)
        (lib / "board.html").write_text("<html/>", encoding="utf-8")
        (lib / "storyboard.json").write_text(json.dumps({"id": sb_id}), encoding="utf-8")
        copies = []
        for idx in range(2):
            proj = self._register_project(TMP / f"sbproj_{id(self)}_{idx}")
            local = proj / "storyboard"
            local.mkdir(exist_ok=True)
            (local / "board.html").write_text("<html/>", encoding="utf-8")
            (local / "storyboard.json").write_text(json.dumps({"id": sb_id}), encoding="utf-8")
            copies.append(local)
        fn = ROUTES.items[("POST", "/xiaoneng-director/storyboards/delete")]
        ok = call(fn, {"id": sb_id})
        self.assertEqual(ok.status, 200, ok.status)
        self.assertFalse(lib.exists())
        for local in copies:
            self.assertFalse(local.exists(), "所有注册项目的看板副本都必须物理删除，防止复活")

    def test_delete_boards_reports_copy_failures(self):
        sb_id = "orphan-board"
        lib = project_api.storyboards_dir() / sb_id
        lib.mkdir(parents=True, exist_ok=True)
        (lib / "board.html").write_text("<html/>", encoding="utf-8")
        proj = self._register_project(TMP / "board_fail_proj")
        local = proj / "storyboard"
        local.mkdir(exist_ok=True)
        (local / "board.html").write_text("<html/>", encoding="utf-8")
        (local / "storyboard.json").write_text(json.dumps({"id": sb_id}), encoding="utf-8")
        fn = ROUTES.items[("POST", "/xiaoneng-director/project/delete-boards")]
        with mock.patch.object(pd.shutil, "rmtree", autospec=True, side_effect=lambda *a, **k: win32_lock(None)):
            resp = call(fn, {"ids": [sb_id]})
        self.assertEqual(resp.status, 500)
        self.assertFalse(body_of(resp)["ok"])
        self.assertTrue(lib.exists() and local.exists())

    def test_cache_clear_physically_removes_pt_and_reports_lock(self):
        root = Path(FS["out"]) / "minimax_h3_segment_cache"
        root.mkdir(parents=True, exist_ok=True)
        entry = root / "seg_0001.pt"
        entry.write_bytes(b"CACHE")
        fn = ROUTES.items[("POST", "/minimax_h3_timeline/cache/clear")]
        ok = call(fn, {"scope": "all"})
        self.assertEqual(ok.status, 200, ok.status)
        self.assertTrue(body_of(ok)["ok"] and body_of(ok)["deleted"] == 1)
        self.assertFalse(entry.exists())

        entry.write_bytes(b"CACHE")
        with mock.patch.object(Path, "unlink", autospec=True, side_effect=lambda self, *a, **k: win32_lock(None)):
            resp = call(fn, {"scope": "all"})
        self.assertEqual(resp.status, 500)
        self.assertFalse(body_of(resp)["ok"])
        self.assertTrue(entry.exists())

    def test_asset_delete_removes_uploads_proxy_and_rejects_traversal(self):
        upload = Path(FS["in"]) / timeline_api.UPLOAD_SUBDIR
        upload.mkdir(parents=True, exist_ok=True)
        image = upload / "hero.png"
        image.write_bytes(b"PNG")
        video = upload / "clip.mp4"
        video.write_bytes(b"MP4")
        fingerprint = timeline_api.hashlib.sha1(
            f"{video.resolve()}|{video.stat().st_size}|{video.stat().st_mtime_ns}|v1".encode("utf-8")
        ).hexdigest()[:16]
        proxy = timeline_api._preview_root() / f"{timeline_api._safe_name(video.stem)[:80]}_{fingerprint}.mp4"
        proxy.write_bytes(b"PROXY")
        outside = Path(FS["in"]) / "secret.png"
        outside.write_bytes(b"SECRET")

        fn = ROUTES.items[("POST", "/minimax_h3_timeline/asset-delete")]
        bad = call(fn, {"files": ["../secret.png"]})
        self.assertEqual(bad.status, 500)
        self.assertFalse(body_of(bad)["ok"])
        self.assertTrue(outside.exists())

        ok = call(fn, {"files": [f"{timeline_api.UPLOAD_SUBDIR}/hero.png", f"{timeline_api.UPLOAD_SUBDIR}/clip.mp4"]})
        self.assertEqual(ok.status, 200, ok.status)
        self.assertTrue(body_of(ok)["ok"], ok.text)
        self.assertFalse(image.exists() and not video.exists() and not proxy.exists())

        locked = upload / "locked.png"
        locked.write_bytes(b"PNG")
        with mock.patch.object(Path, "unlink", autospec=True, side_effect=lambda self, *a, **k: win32_lock(None)):
            resp = call(fn, {"files": [f"{timeline_api.UPLOAD_SUBDIR}/locked.png"]})
        self.assertEqual(resp.status, 500)
        data = body_of(resp)
        self.assertFalse(data["ok"])
        self.assertIn("32", data["error"])
        self.assertTrue(locked.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
