# -*- coding: utf-8 -*-
"""生成阶段状态存储 + HTTP 查询路由（v0.44.16）。

WebSocket 通道（``xiaoneng_image_progress`` / ``minimax_h3_timeline_progress``）
是「生成阶段进度」与「生成日志」的主路径；但嵌入代理环境（DSH 工作台 iframe
经 ``/xiaoneng-comfy-proxy`` 转发）里 WS 握手可能失败或收不到事件，前端一个
阶段事件都拿不到 —— 阶段面板与日志静止，只有轮询兜底的「生成中 Ns」。

这里把最近一次阶段广播保存在内存（带单调递增 seq 与时间戳），并暴露
``GET /xiaoneng-director/stage-state``。前端在已有的 /history 轮询循环里顺带
轮询该端点：只要 ``ts`` 不早于本次任务提交时刻就应用，从而在 WS 缺失时也让
阶段进度与日志同真实生成阶段（模型加载 / 一采 / 二采 / 保存输出）同步。
所有写入 best-effort，绝不影响生成本身。
"""
from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_STATE = {
    "seq": 0,
    "stage": "",
    "stage_label": "",
    "phase": "",
    "msg": "",
    "ts": 0.0,
}


def record(stage: str, stage_label: str, phase: str = "stage", msg: str = "") -> int:
    """记录一次阶段广播，返回新的单调序号（供前端去重）。"""
    with _lock:
        _STATE["seq"] += 1
        _STATE["stage"] = str(stage or "")
        _STATE["stage_label"] = str(stage_label or "")
        _STATE["phase"] = str(phase or "stage")
        _STATE["msg"] = str(msg or "")
        _STATE["ts"] = time.time()
        return _STATE["seq"]


def snapshot() -> dict:
    """返回当前阶段状态的浅拷贝。"""
    with _lock:
        return dict(_STATE)


def install_routes() -> None:
    """把 /xiaoneng-director/stage-state 挂到 ComfyUI 路由上（幂等由导入保证）。"""
    try:
        from aiohttp import web
        from server import PromptServer

        @PromptServer.instance.routes.get("/xiaoneng-director/stage-state")
        async def _stage_state(_request):
            return web.json_response({"ok": True, **snapshot()})
    except Exception:  # pragma: no cover - 路由注册失败不应阻断插件加载
        pass


install_routes()