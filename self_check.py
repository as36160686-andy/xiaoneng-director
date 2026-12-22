"""Startup and runtime self-check for xiaoneng_director.

Two layers:

* **Startup self-check** — runs once when the plugin is imported. Reports whether
  the Tela runtime was found, whether the ComfyUI accelerator nodes are
  installed, whether the accelerator-patch whitelist is active, and which
  environment switches are set. Printed as one compact block so a single glance
  at the console tells you what the engine can and cannot do.
* **Engine decision log** — logs the resolved engine together with the reason
  behind it every time an engine choice is made, so "why did it fall back?"
  never needs to be reverse engineered from scattered messages.
"""

from __future__ import annotations

import logging
import os
from typing import Any

log = logging.getLogger("xiaoneng_director.self_check")

_STARTUP_DONE = False

# The ComfyUI accelerator stack is now built into this plugin
# (comfyui_accelerators.py), so no external plugin nodes are required. These
# are the runtime libraries the built-in patches depend on.
_ACCEL_LIBS = ("sageattention", "comfy_kitchen")

_ENV_FLAGS = (
    ("TIMELINE_DIRECTOR_DISABLE_TELA", "关闭 Tela 引擎"),
    ("TIMELINE_DIRECTOR_TELA_LIB", "指定 Tela 运行时库路径"),
    ("TIMELINE_DIRECTOR_TELA_STRICT_ACCEL", "严格模式：拒绝已知加速 patch（白名单关闭）"),
    ("TELA_VRAM_BUDGET", "Tela 显存预算"),
)


def _accelerator_nodes_status() -> tuple[list[str], list[str]]:
    """Return ``(available, missing)`` for the built-in ComfyUI accelerators.

    The three patches (TeaCache / SageAttention / BlockSparseAttention) now
    live inside this plugin, so the question is no longer "are the external
    plugin nodes registered?" but "are the runtime libraries they need
    importable?". A missing library degrades gracefully at runtime; the report
    just names it.
    """
    installed: list[str] = []
    missing: list[str] = []
    for name in _ACCEL_LIBS:
        try:
            __import__(name)
            installed.append(name)
        except Exception:
            missing.append(name)
    return installed, missing


def accelerator_nodes_ready() -> tuple[bool, list[str]]:
    """Return ``(all_ready, missing)`` for the built-in accelerator libraries."""
    installed, missing = _accelerator_nodes_status()
    return (not missing, missing)


def builtin_loader_status() -> tuple[bool, list[str]]:
    """Return ``(any_model_found, missing)`` for the built-in model loaders.

    The UNETLoader / CLIPLoader / VAELoader subgraph was absorbed into the
    director node: the sampler now loads model / clip / VAE from its own
    dropdowns. The dropdown options come from ``folder_paths`` at schema-build
    time, so an empty model library would leave the user with no sensible
    default. This check only reports health — it never blocks a run.
    """
    try:
        from . import minimax_h3_finite_segments as finite
    except Exception:
        return False, ["minimax_h3_finite_segments"]
    missing: list[str] = []
    for folder in ("diffusion_models", "text_encoders", "vae"):
        try:
            import folder_paths

            if not folder_paths.get_filename_list(folder):
                missing.append(folder)
        except Exception:
            missing.append(folder)
    return (not missing, missing)


def _tela_runtime_status() -> tuple[str, str]:
    """Return ``(state, detail)`` describing the Tela runtime availability."""
    try:
        from . import tela_handoff
    except Exception as exc:  # pragma: no cover - defensive
        return "不可用", f"tela_handoff 导入失败: {exc}"
    if tela_handoff.tela_disabled():
        return "已禁用", "TIMELINE_DIRECTOR_DISABLE_TELA 已设置"
    try:
        lib = tela_handoff.find_director_library()
    except Exception as exc:
        return "不可用", f"运行时探测异常: {exc}"
    if lib is None:
        return "未找到", "未找到带交接接口的 Tela 运行时库"
    try:
        size_mb = lib.stat().st_size / (1024 * 1024)
    except Exception:
        size_mb = 0.0
    return "可用", f"{lib.name} ({size_mb:.0f} MB)"


def _whitelist_status() -> tuple[str, str]:
    try:
        from . import tela_handoff
    except Exception:
        return "未知", "tela_handoff 不可用"
    if tela_handoff._tela_accel_whitelist_enabled():
        return "已启用", "TeaCache / BlockSparse / SageAttention 可通过 Tela 资格检查"
    return "已关闭", "严格模式：已知加速 patch 也会拒绝 Tela"


def run_startup_self_check() -> None:
    """Print the one-shot startup report. Safe to call more than once."""
    global _STARTUP_DONE
    if _STARTUP_DONE:
        return
    _STARTUP_DONE = True

    try:
        from . import tela_handoff

        version = _read_plugin_version()
    except Exception:
        tela_handoff = None
        version = "unknown"

    tela_state, tela_detail = _tela_runtime_status()
    whitelist_state, whitelist_detail = _whitelist_status()
    installed, missing = _accelerator_nodes_status()
    if installed:
        accel_line = f"内建加速(依赖库 {installed})" + (f" | 缺失 {missing}" if missing else "")
    else:
        accel_line = f"依赖库未就绪 {missing}"

    loader_ready, loader_missing = builtin_loader_status()
    loader_line = (
        "模型库正常（加载器已内建进导演台）"
        if loader_ready
        else f"模型库为空/缺失 {loader_missing} — 请在模型目录放入 H3 模型文件"
    )

    lines = [
        "[xiaoneng_director] ===== 启动自检 =====",
        f"[xiaoneng_director] 插件版本: {version}",
        f"[xiaoneng_director] Tela 运行时: {tela_state} — {tela_detail}",
        f"[xiaoneng_director] 加速 patch 白名单: {whitelist_state} — {whitelist_detail}",
        f"[xiaoneng_director] ComfyUI 加速: {accel_line}",
        f"[xiaoneng_director] 内建加载器: {loader_line}",
    ]

    env_lines = []
    for key, desc in _ENV_FLAGS:
        value = os.environ.get(key, "").strip()
        if value:
            env_lines.append(f"{key}={value} ({desc})")
    lines.append(
        f"[xiaoneng_director] 环境开关: {'; '.join(env_lines) if env_lines else '无'}"
    )
    lines.append("[xiaoneng_director] =======================")

    for line in lines:
        # 启动自检用 warning 级别，确保在 root logger 只配到 WARNING 的环境下也能看到。
        log.warning(line)


def _read_plugin_version() -> str:
    try:
        from pathlib import Path

        pyproject = Path(__file__).resolve().parent / "pyproject.toml"
        if pyproject.is_file():
            for raw in pyproject.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line.startswith("version"):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:
        pass
    return "unknown"


def log_engine_decision(
    engine_force: str,
    resolved_engine: str,
    *,
    reason: str = "",
    detail: str = "",
    segment: int = 0,
    segment_total: int = 0,
) -> None:
    """Log one engine decision with the full reason chain.

    ``engine_force`` is the director's user selection, ``resolved_engine`` the
    engine that will actually run. Also reports whether the ComfyUI
    accelerator nodes are present, which is the usual reason a run silently
    ends up on the ComfyUI path.
    """
    where = f"段 {segment}/{segment_total}" if segment_total else ""
    extra = f" | {detail}" if detail else ""
    ready, missing = accelerator_nodes_ready()
    accel = "内建加速齐备" if ready else f"加速依赖缺失 {missing}"
    log.warning(
        "[xiaoneng_director] 引擎决策%s: 选择=%s → 实际=%s | %s%s%s",
        f"（{where}）" if where else "",
        engine_force,
        resolved_engine,
        accel,
        f" | 原因: {reason}" if reason else "",
        extra,
    )


def describe_engine_state(engine_force: str, *, segment: int = 0, segment_total: int = 0) -> str:
    """Return a short human-readable summary of the current engine capability."""
    tela_state, tela_detail = _tela_runtime_status()
    ready, missing = accelerator_nodes_ready()
    accel = "齐备" if ready else f"缺失 {missing}"
    if str(engine_force).strip().lower() == "comfyui":
        return f"ComfyUI 原生采样（加速节点 {accel}）"
    if str(engine_force).strip().lower() == "tela":
        return f"强制 Tela（运行时 {tela_state}：{tela_detail}）"
    return f"自动选择（Tela 运行时 {tela_state}；ComfyUI 加速节点 {accel}）"


__all__ = [
    "run_startup_self_check",
    "log_engine_decision",
    "describe_engine_state",
    "builtin_loader_status",
]
