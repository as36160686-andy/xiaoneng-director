"""独立软件模式的 HTTP 入口。

访问 ``/xiaoneng-director`` 返回 :mod:`xiaoneng_director.standalone.app` 页面：
它内嵌 ComfyUI 前端并让其进入「只显示导演台」的独立模式，供启动器
（``standalone/launcher``，可打包为 EXE）直接打开。

页面文件在每次请求时读取，修改 ``app.html`` 后刷新即可生效。
"""

from __future__ import annotations

import logging
from pathlib import Path

from aiohttp import web

from server import PromptServer

log = logging.getLogger(__name__)

STANDALONE_PAGE_PATH = Path(__file__).parent / "standalone" / "app.html"
STANDALONE_ROUTES = ("/xiaoneng-director", "/xiaoneng-director/app")
# v0.44.16：独立模式自动载入用 —— 随包导演台工作流（与 DSH 面板插件
# client.js 拉取的 /xiaoneng-director-workflow 同源）。浏览器新配置里
# localStorage 没有已存工作流时，独立页据此挂载导演台节点，不再卡在启动画面。
WORKFLOW_PATH = Path(__file__).parent / "example_workflows" / "0.MiniMax H3导演台.json"

_NO_STORE = {"Cache-Control": "no-store"}


def standalone_page_html() -> str:
    """Return the standalone shell page (UTF-8 text)."""
    return STANDALONE_PAGE_PATH.read_text(encoding="utf-8")


async def standalone_app(_request: web.Request) -> web.Response:
    return web.Response(
        text=standalone_page_html(),
        content_type="text/html",
        charset="utf-8",
        headers=_NO_STORE,
    )


def _fill_blank_model_widgets(workflow: dict) -> None:
    """Fill empty model selector widgets with the installed defaults.

    随包工作流在不同机器上打开时，模型下拉可能为空字符串，ComfyUI 校验
    ``Value not in list`` 会导致点运行无反应。用节点自身的默认模型探测函数
    补齐，保证独立模式自动载入的工作流始终可直接运行。
    """
    try:
        import importlib

        m = importlib.import_module("minimax_h3_timeline_director")
        defaults = {
            4: m._fs_default_unet(),
            5: m._fs_default_clip(),
            6: m._fs_default_video_vae(),
            7: m._fs_default_audio_vae(),
        }
    except Exception:
        log.exception("xiaoneng-director: cannot resolve default models for bundled workflow")
        return
    for node in workflow.get("nodes") or []:
        if node.get("type") != "MiniMaxH3TimelinePlanner":
            continue
        values = node.get("widgets_values")
        if not isinstance(values, list) or len(values) < 8:
            continue
        for idx, default in defaults.items():
            if values[idx] in ("", None) and default:
                values[idx] = default


async def director_workflow(_request: web.Request) -> web.Response:
    """Return the bundled director workflow JSON (for standalone auto-mount)."""
    try:
        text = WORKFLOW_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        return web.Response(text=str(exc), status=404)
    try:
        import json

        data = json.loads(text)
        _fill_blank_model_widgets(data)
        text = json.dumps(data, ensure_ascii=False)
    except Exception:
        log.exception("xiaoneng-director: failed to patch bundled workflow defaults")
    return web.Response(
        text=text, content_type="application/json", charset="utf-8", headers=_NO_STORE
    )


def register(routes) -> int:
    """Register the standalone page on ``routes``; returns the number of paths bound."""
    bound = 0
    for path in STANDALONE_ROUTES:
        routes.get(path)(standalone_app)
        bound += 1
    routes.get("/xiaoneng-director-workflow")(director_workflow)
    bound += 1
    return bound


try:
    register(PromptServer.instance.routes)
except Exception:  # pragma: no cover - 路由注册失败不应阻断插件加载
    log.exception("xiaoneng-director: standalone page route registration failed")
