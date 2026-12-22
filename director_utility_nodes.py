"""Director-builtin utility nodes: VRAM/RAM cleanup and execution notification.

These two nodes absorb the last two non-director canvas nodes from the
``0.MiniMax H3导演台`` workflow so the canvas only needs the director plugin
plus ``XB_SaveVideo``:

* ``MiniMaxH3VRAMCleanup`` — built-in replacement for ``XB_ToolBox``'s
  ``XB_VRAM_Cleanup``.  Keeps the reference node's two-boolean semantics
  (``clean_ram`` / ``clean_vram``), passes ``any_input`` through to
  ``any_output``, and reports free-VRAM before/after in MB.
* ``MiniMaxH3PlaySound`` — built-in replacement for pysssss'
  ``PlaySound|pysssss``.  The backend is a NOP that always re-executes; the
  frontend hook (``js/director_play_sound.js``) plays the audio when the
  node's ``executed`` event arrives.

Both follow the plugin's existing conventions: ``io.ComfyNode`` (V3),
``log.warning`` for diagnostics, and no LoRA involvement.
"""

from __future__ import annotations

import gc
import logging
import time

import torch
from comfy_api.latest import io

log = logging.getLogger("xiaoneng_director.utility_nodes")


# ---------------------------------------------------------------------------
# VRAM / RAM statistics helpers (mirrors XB_ToolBox's nodes_vram.py).
# ---------------------------------------------------------------------------
def _gb(n: float) -> str:
    return f"{n / (1024 ** 3):.2f}GB"


def _vram_stats():
    """Return (free bytes, total bytes, torch allocated, torch reserved)."""
    free = total = alloc = reserved = 0
    try:
        import comfy.model_management as mm

        free = mm.get_free_memory()
    except Exception:
        pass
    try:
        if torch.cuda.is_available():
            free_dev, total = torch.cuda.mem_get_info()
            if not free:
                free = free_dev
            alloc = torch.cuda.memory_allocated()
            reserved = torch.cuda.memory_reserved()
    except Exception:
        pass
    return free, total, alloc, reserved


def _ram_used():
    try:
        import psutil

        return psutil.virtual_memory().used, psutil.virtual_memory().total
    except Exception:
        return 0, 0


def _loaded_model_names():
    try:
        import comfy.model_management as mm

        return [
            type(m.model.model).__name__
            for m in mm.current_loaded_models
            if m.model is not None
        ]
    except Exception:
        return []


def _aimdo_control():
    """Return the DynamicVRAM (comfy-aimdo) control module, or None."""
    try:
        import comfy.memory_management

        if not getattr(comfy.memory_management, "aimdo_enabled", False):
            return None
        import comfy_aimdo.control

        return comfy_aimdo.control
    except Exception:
        return None


def _aimdo_trim_vram() -> bool:
    """Let aimdo recompute its watermark so pinned pages can be freed."""
    try:
        import comfy_aimdo.model_vbar

        comfy_aimdo.model_vbar.vbars_reset_watermark_limits()
        return True
    except Exception:
        return False


def _aimdo_vram_usage():
    ctl = _aimdo_control()
    if ctl is None:
        return None
    try:
        return ctl.get_total_vram_usage()
    except Exception:
        return None


class MiniMaxH3VRAMCleanup(io.ComfyNode):
    """Free VRAM/RAM after the workflow finishes, passing its input through.

    Two independent switches (kept identical to ``XB_VRAM_Cleanup``):

    * ``clean_ram`` — ``gc.collect()`` to reclaim CPU memory held by
      intermediate variables / reference cycles.
    * ``clean_vram`` — unload all loaded models + ``soft_empty_cache()``;
      when DynamicVRAM (comfy-aimdo) is active it also resets the VBAR
      watermark so aimdo's pinned pages can be released.  Cost: the next
      inference has to reload the models.

    Cleanup order is unload models -> gc -> empty cache so tensors are
    actually freed before the cache blocks are reclaimed.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3VRAMCleanup",
            display_name="MiniMax H3 VRAM Cleanup",
            category="MiniMax H3/Utility",
            is_output_node=True,
            description=(
                "清理内存/显存占用后把输入原样输出。可单独作为流程末尾的清理动作，"
                "也可串在流程中间作为触发节点。（内建，替代 XB_VRAM_Cleanup）"
            ),
            inputs=[
                io.Boolean.Input(
                    "clean_ram",
                    default=True,
                    label_on="内存清理",
                    label_off="内存清理",
                    tooltip="内存清理：Python 垃圾回收，释放被中间变量/引用环占住的 CPU 内存",
                ),
                io.Boolean.Input(
                    "clean_vram",
                    default=True,
                    label_on="显存清理",
                    label_off="显存清理",
                    tooltip="显存清理：卸载所有已加载模型并清空显存缓存（回收最多，下次使用需重新加载模型）",
                ),
                io.AnyType.Input(
                    "any_input",
                    optional=True,
                    tooltip="任意输入，清理后原样从 any_output 输出（仅作触发/直通）",
                ),
            ],
            outputs=[
                io.AnyType.Output(display_name="any_output"),
                io.Int.Output(display_name="free_before_mb"),
                io.Int.Output(display_name="free_after_mb"),
            ],
        )

    @classmethod
    def execute(cls, clean_ram=True, clean_vram=True, any_input=None):
        t0 = time.perf_counter()
        free_before, total, alloc_before, reserved_before = _vram_stats()
        ram_before, _ = _ram_used()
        models_before = _loaded_model_names()
        aimdo_enabled = _aimdo_control() is not None
        aimdo_before = _aimdo_vram_usage() if clean_vram else None

        unloaded = 0
        if clean_vram and models_before:
            try:
                import comfy.model_management as mm

                mm.unload_all_models()
                unloaded = len(models_before)
            except Exception as error:
                log.warning("[H3占用清理] 卸载模型失败: %s", error)

        if clean_ram:
            gc.collect()

        aimdo_trimmed = False
        if clean_vram:
            try:
                import comfy.model_management as mm

                mm.soft_empty_cache()
            except Exception as error:
                log.warning("[H3占用清理] 清空显存缓存失败: %s", error)
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            # DynamicVRAM keeps pages behind its VBAR cache; torch's cache
            # alone will not release them, so notify aimdo explicitly.
            if aimdo_enabled:
                aimdo_trimmed = _aimdo_trim_vram()

        free_after, _, alloc_after, reserved_after = _vram_stats()
        ram_after, _ = _ram_used()
        models_after = _loaded_model_names()
        aimdo_after = _aimdo_vram_usage() if clean_vram else None

        freed_vram = max(0, free_after - free_before)
        freed_ram = max(0, ram_before - ram_after)

        lines = [f"H3占用清理（{time.perf_counter() - t0:.2f}s）"]
        if clean_ram:
            lines.append(
                f"内存：已用 {_gb(ram_before)} -> {_gb(ram_after)}（释放 {_gb(freed_ram)}）"
            )
        if clean_vram:
            lines.append(
                f"显存：空闲 {_gb(free_before)} -> {_gb(free_after)}（释放 {_gb(freed_vram)}）"
            )
            lines.append(
                f"    torch 已分配 {_gb(alloc_before)} -> {_gb(alloc_after)}，"
                f"预留 {_gb(reserved_before)} -> {_gb(reserved_after)}"
            )
            if unloaded:
                lines.append(f"已加载模型：{len(models_before)} -> {len(models_after)}")
            if aimdo_enabled:
                if aimdo_before is not None and aimdo_after is not None:
                    lines.append(f"    aimdo 占用 {_gb(aimdo_before)} -> {_gb(aimdo_after)}")
                if not aimdo_trimmed:
                    lines.append("    （aimdo 水位重置不可用，已跳过）")
        report = "\n".join(lines)
        log.info(report)

        return io.NodeOutput(
            any_input,
            int(free_before / (1024 ** 2)),
            int(free_after / (1024 ** 2)),
            ui={"text": [report]},
        )


class MiniMaxH3PlaySound(io.ComfyNode):
    """Play a notification sound when the workflow (or queue) finishes.

    The backend is a deliberate NOP that always re-executes (``NaN``
    fingerprint), so the node runs once per prompt.  The frontend hook in
    ``js/director_play_sound.js`` listens for the ``executed`` event and plays
    the audio, honouring ``mode`` (always / on empty queue), ``volume`` and
    ``file``.  ``any`` is a wildcard passthrough used only to mount the node
    onto the execution chain.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="MiniMaxH3PlaySound",
            display_name="MiniMax H3 Play Sound",
            category="MiniMax H3/Utility",
            is_output_node=True,
            description=(
                "工作流执行提示音（内建，替代 PlaySound|pysssss）。"
                "always：每次执行都播放；on empty queue：仅当整个队列跑完后播放一次。"
            ),
            inputs=[
                io.AnyType.Input(
                    "any",
                    tooltip="任意类型输入，仅用于挂载到工作流执行链上（数据原样透传）",
                ),
                io.Combo.Input(
                    "mode",
                    options=["always", "on empty queue"],
                    default="always",
                    tooltip="always: 每次执行都播放；on empty queue: 仅当整个队列跑完后播放一次（批量出图只响一次）",
                ),
                io.Float.Input(
                    "volume",
                    default=0.5,
                    min=0.0,
                    max=1.0,
                    step=0.1,
                    tooltip="播放音量 (0.0 ~ 1.0)",
                ),
                io.String.Input(
                    "file",
                    default="notify.mp3",
                    tooltip="音频文件名（默认读取 js/assets/notify.mp3）；可填 子目录/xx.wav 或 https:// 完整网址",
                ),
            ],
            outputs=[
                io.AnyType.Output(display_name="any"),
            ],
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        # Always report "changed" so the node re-executes every prompt — the
        # notification must fire every time, exactly like pysssss' IS_CHANGED.
        return float("NaN")

    @classmethod
    def execute(cls, any=None, mode="always", volume=0.5, file="notify.mp3"):
        del mode, volume, file  # consumed by the frontend onExecuted hook
        return io.NodeOutput(any, ui={"a": []})