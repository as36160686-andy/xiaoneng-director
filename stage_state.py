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
from collections import deque

_lock = threading.Lock()
_STATE = {
    "seq": 0,
    "stage": "",
    "stage_label": "",
    "phase": "",
    "msg": "",
    "ts": 0.0,
}
# 2026-12-29：事件环——WS 主路径之外再给前端一条按 seq 补漏的轮询通道。
# 嵌入代理环境里 WS 可能丢事件或中途断连，只靠「最新一条」快照补不回
# 中间错过的段进度/阶段日志；环里保留最近 N 条完整 payload，前端用
# after=<lastSeq> 拉差量、按 seq 去重，两个界面（启动器浏览器 / DSH 面板）
# 因此看到同一份事实源。
_RING: deque = deque(maxlen=400)


def push_event(payload: dict) -> int:
    """把一条完整阶段/段进度事件入环并更新单态快照，返回单调序号。"""
    with _lock:
        _STATE["seq"] += 1
        seq = _STATE["seq"]
        event = dict(payload or {})
        event["seq"] = seq
        event["ts"] = time.time()
        _RING.append(event)
        _STATE["stage"] = str(event.get("stage") or "")
        _STATE["stage_label"] = str(event.get("stage_label") or "")
        _STATE["phase"] = str(event.get("phase") or "stage")
        _STATE["msg"] = str(event.get("msg") or "")
        _STATE["ts"] = event["ts"]
        return seq


def record(stage: str, stage_label: str, phase: str = "stage", msg: str = "") -> int:
    """记录一次阶段广播，返回新的单调序号（供前端去重）。"""
    return push_event(
        {"stage": stage, "stage_label": stage_label, "phase": phase, "msg": msg}
    )


def push_info(stage_label: str, msg: str) -> int:
    """记录一条信息性事件（phase="info"、stage=""），返回单调序号。

    2026-12-29：信息性事件不点亮任何阶段行，只用于在采样开始前的静默期
    （参考图/文本编码进度、跳段警告、选择运行汇总等）给前端「系统活着」
    的反馈——此前这些时刻面板完全静止，用户以为点了运行没反应。payload
    结构与阶段事件一致，WS 主路径与 /stage-events 轮询补漏两条通道都能
    原样投递；两个前端各自按 seq 去重。
    """
    return push_event(
        {"stage": "", "stage_label": stage_label, "phase": "info", "msg": msg}
    )


def snapshot() -> dict:
    """返回当前阶段状态的浅拷贝。"""
    with _lock:
        return dict(_STATE)


def events_after(after: int, limit: int = 120) -> list:
    """返回 seq 大于 after 的最近事件（升序），供前端补漏轮询。"""
    with _lock:
        return [dict(e) for e in _RING if int(e.get("seq", 0)) > int(after)][-limit:]


def install_routes() -> None:
    """把 /xiaoneng-director/stage-state 挂到 ComfyUI 路由上（幂等由导入保证）。"""
    try:
        from aiohttp import web
        from server import PromptServer

        @PromptServer.instance.routes.get("/xiaoneng-director/stage-state")
        async def _stage_state(_request):
            return web.json_response({"ok": True, **snapshot()})

        @PromptServer.instance.routes.get("/xiaoneng-director/stage-events")
        async def _stage_events(request):
            try:
                after = int(request.query.get("after", "-1"))
            except (TypeError, ValueError):
                after = -1
            return web.json_response({"ok": True, "events": events_after(after)})
    except Exception:  # pragma: no cover - 路由注册失败不应阻断插件加载
        pass


install_routes()
