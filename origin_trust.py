# -*- coding: utf-8 -*-
"""v0.44.17：放行 DSH 工作台嵌入源的 Origin（修「阶段进度/日志与实际不同步」根因）。

DSH 面板经 ``/xiaoneng-comfy-proxy`` 同源代理内嵌导演台，页面源是自定义协议
``dsh-app://app``。浏览器给该页发出的每个 HTTP 请求与 WebSocket 握手都带
``Origin: dsh-app://app``；而 ComfyUI 核心的 ``origin_only_middleware``
（server.py）拿 Origin 的 netloc（``app``）与 Host（``127.0.0.1``）比对，
不一致一律 403 —— 于是嵌入页的 ``/ws`` 握手永远失败（前端按指数退避反复重连，
日志里每 30s 一条 ``non matching host and origin 127.0.0.1 != app``），
阶段事件 / execution_start / progress / executed 等实时通道全灭：
视频模块（只走 WS）阶段面板与状态彻底静止，图像模块只剩 v0.44.16 的轮询兜底，
错误/中断路径也收不到事件 —— 用户看到的就是「进度和日志与实际不同步」。

v0.44.16 的 WS 直连改写（xnd-launcher-bundle 的 WS_DIRECT_SCRIPT）只解决了
「WS 路径被宿主接走」的问题，解决不了 Origin 校验：直连 8188 后 Origin 仍是
``dsh-app://app``，照样 403。

这里在插件加载时（早于 ``prompt_server.setup()`` 冻结中间件链）把核心那条
origin 中间件替换为本实现：保留全部 DNS-rebinding 防护语义，额外信任
**非 http(s) 自定义协议源**（``dsh-app://`` 等只可能来自本机应用壳，
随机网站发不出这种 Origin）。不改动 ComfyUI 核心文件，升级不丢。
"""
from __future__ import annotations

import urllib.parse


def install() -> None:
    try:
        from aiohttp import web
        from server import PromptServer, is_loopback

        srv = getattr(PromptServer, "instance", None)
        app = getattr(srv, "app", None) if srv is not None else None
        if app is None:
            return
        middlewares = app.middlewares  # FrozenList，setup() 前仍可改
        for i, mw in enumerate(middlewares):
            if getattr(mw, "__name__", "") == "origin_only_middleware":
                middlewares[i] = _make_replacement(web, is_loopback)
                break
    except Exception:  # pragma: no cover - 安装失败不应阻断插件加载
        pass


def _make_replacement(web, is_loopback):
    @web.middleware
    async def xnd_origin_only_middleware(request, handler):
        # ── 以下与 ComfyUI 核心 origin_only_middleware 同语义 ──
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            return web.Response(status=403)
        host = request.headers.get("Host")
        origin = request.headers.get("Origin")
        if host and origin:
            parsed = urllib.parse.urlparse(origin)
            scheme = (parsed.scheme or "").lower()
            # v0.44.17：自定义协议源（dsh-app:// 等）＝本机应用壳，直接放行。
            if scheme and scheme not in ("http", "https"):
                return await handler(request)
            host_domain = host.lower()
            origin_domain = parsed.netloc.lower()
            host_split = urllib.parse.urlsplit("//" + host_domain)
            loopback = is_loopback(host_split.hostname)
            if parsed.port is None:
                host_domain = host_split.hostname
            if host_split.port is None:
                origin_domain = parsed.hostname
            # v0.44.17：Host 与 Origin 主机名相同、仅端口不同时放行
            # （DSH 浏览器 GUI 在 127.0.0.1:6378 内嵌本页，WS 直连 8188 时
            # Origin 带 6378 端口）。按主机名而非 netloc 比对，DNS-rebinding
            # 攻击的 Origin 域名（evil.com）仍与 127.0.0.1 不等 → 照旧 403。
            same_host_any_port = (
                host_split.hostname is not None
                and parsed.hostname is not None
                and host_split.hostname.lower() == parsed.hostname.lower()
            )
            if (
                loopback
                and not same_host_any_port
                and host_domain is not None
                and origin_domain is not None
                and len(host_domain) > 0
                and len(origin_domain) > 0
                and host_domain != origin_domain
            ):
                return web.Response(status=403)
        if request.method == "OPTIONS":
            return web.Response()
        return await handler(request)

    return xnd_origin_only_middleware


install()