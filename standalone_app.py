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


def register(routes) -> int:
    """Register the standalone page on ``routes``; returns the number of paths bound."""
    bound = 0
    for path in STANDALONE_ROUTES:
        routes.get(path)(standalone_app)
        bound += 1
    return bound


try:
    register(PromptServer.instance.routes)
except Exception:  # pragma: no cover - 路由注册失败不应阻断插件加载
    log.exception("xiaoneng-director: standalone page route registration failed")
