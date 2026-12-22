"""Agent API 接口调用（独立软件模式 · 设置面板）。

导演台顶栏「设置」里有一个 Agent API 区块：用户填写接口地址与密钥后，
可以点「测试调用」验证连通性。浏览器直连外部接口常被 CORS 拦截，因此
这里提供一个同源代理路由：

    POST /xiaoneng-director/agent/call
    {
      "url":    "https://api.example.com/v1/chat",   # 必填
      "apiKey": "sk-...",                              # 选填，转成 Bearer 头
      "method": "GET",                                # 选填，默认 GET
      "body":   { ... }                               # 选填，JSON 请求体
    }

返回 ``{ok, status, statusText, body}``，body 为截断到 4 KB 的响应文本。
另外 ``GET /xiaoneng-director/agent/status`` 报告本机 ComfyUI 内置
comfy-agent（``/api/agent``）是否可用，便于前端提示。
"""

from __future__ import annotations

import logging
import urllib.parse

from aiohttp import ClientTimeout, web

from server import PromptServer

log = logging.getLogger("xiaoneng_director.AgentAPI")

MAX_BODY_CHARS = 4096
CALL_TIMEOUT_SECONDS = 30


async def agent_call(request: web.Request) -> web.Response:
    """同源代理：把设置里的 Agent API 地址转发出去，绕开浏览器 CORS。"""
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    payload = payload if isinstance(payload, dict) else {}

    url = str(payload.get("url") or "").strip()
    if not url:
        return web.json_response({"ok": False, "error": "缺少接口地址 url"}, status=400)
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        return web.json_response({"ok": False, "error": f"仅支持 http/https：{parsed.scheme or '(空)'}"}, status=400)

    headers = {"Accept": "application/json, text/plain, */*"}
    api_key = str(payload.get("apiKey") or "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    method = str(payload.get("method") or "GET").strip().upper() or "GET"
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"):
        method = "GET"
    body = payload.get("body")
    if body is not None and not isinstance(body, (str, bytes)):
        import json as _json
        body = _json.dumps(body, ensure_ascii=False)

    try:
        import aiohttp

        timeout = ClientTimeout(total=CALL_TIMEOUT_SECONDS, connect=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.request(method, url, headers=headers, data=body) as response:
                text = await response.text(errors="replace")
        truncated = len(text) > MAX_BODY_CHARS
        return web.json_response({
            "ok": 200 <= response.status < 400,
            "status": response.status,
            "statusText": str(response.reason or ""),
            "body": text[:MAX_BODY_CHARS],
            "truncated": truncated,
        })
    except Exception as exc:  # 网络错误/超时/证书问题等
        log.warning("Agent API call failed: %s", exc)
        return web.json_response({
            "ok": False,
            "status": 0,
            "statusText": "",
            "body": "",
            "error": f"{type(exc).__name__}: {exc}",
        })


async def agent_status(_request: web.Request) -> web.Response:
    """报告 ComfyUI 内置 agent 特性开关（--enable-agent 时才有 /api/agent）。"""
    from comfy_api import feature_flags

    flags = dict(feature_flags.SERVER_FEATURE_FLAGS or {})
    agent = flags.get("agent")
    return web.json_response({
        "ok": True,
        "builtinAgentEnabled": isinstance(agent, dict) and agent.get("state") == "ready",
        "builtinAgent": agent,
    })


try:
    PromptServer.instance.routes.post("/xiaoneng-director/agent/call")(agent_call)
    PromptServer.instance.routes.get("/xiaoneng-director/agent/status")(agent_status)
except Exception:  # pragma: no cover - 路由注册失败不应阻断插件加载
    log.exception("xiaoneng-director: agent API route registration failed")

__all__ = ["agent_call", "agent_status"]