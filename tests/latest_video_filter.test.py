"""扫盘兜底过滤：excluded 插帧放大产物不回灌，preferred 导演台成片优先。"""
import os
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 无 ComfyUI 环境下桩掉 aiohttp / server 以导入纯函数
aiohttp = types.ModuleType("aiohttp")
aiohttp.web = types.SimpleNamespace(Request=object, Response=object, json_response=lambda *a, **k: None)
server = types.ModuleType("server")
server.PromptServer = types.SimpleNamespace(
    instance=types.SimpleNamespace(routes=types.SimpleNamespace(get=lambda *a, **k: (lambda fn: fn)))
)
sys.modules.setdefault("aiohttp", aiohttp)
sys.modules.setdefault("server", server)

import latest_output  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "video"
        root.mkdir()
        director = root / "S01-S02.mp4"
        enhance = root / "RelayVSR合并_00001_.mp4"
        director.write_bytes(b"1")
        enhance.write_bytes(b"2")
        now = time.time()
        os.utime(director, (now - 100, now - 100))
        os.utime(enhance, (now, now))  # 插帧放大产物更新

        key_d = "output|video|S01-S02.mp4"
        key_e = "output|video|RelayVSR合并_00001_.mp4"

        base = Path(tmp)
        assert latest_output.find_latest_video(base)["filename"] == enhance.name
        assert latest_output.find_latest_video(base, exclude=[key_e])["filename"] == director.name
        assert latest_output.find_latest_video(base, prefer=[key_d])["filename"] == director.name
        assert latest_output.find_latest_video(base, exclude=[key_e, key_d]) is None
    print("latest_video_filter: OK")


if __name__ == "__main__":
    main()
