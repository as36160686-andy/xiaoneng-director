"""Xiaoneng Director for ComfyUI."""

# ComfyUI 的 load_custom_node（nodes.py）用 spec_from_file_location 加载本包，
# 不把本目录放进 sys.path；子模块里的 flat 兄弟导入（如
# `from director_physical_delete import ...`）会因此 ModuleNotFoundError，
# 导致整包 IMPORT FAILED、顶栏入口按钮与导演台路由全部消失。
# 这里在首次相对导入之前把目录补进 sys.path，保证新旧两种加载方式都可用。
import os as _os
import sys as _sys

_PKG_DIR = _os.path.dirname(_os.path.abspath(__file__))
if _PKG_DIR not in _sys.path:
    _sys.path.insert(0, _PKG_DIR)

from .minimax_h3_timeline_director import (
    MiniMaxH3DirectorSaveVideo,
    MiniMaxH3TimelineDirector,
    MiniMaxH3TimelineEncoder,
    MiniMaxH3TimelinePlanner,
)
from .minimax_h3_finite_segments import (
    MiniMaxH3FiniteLatentContinuation,
    MiniMaxH3FiniteAudioTrimTail,
    MiniMaxH3FiniteLoopAccumulate,
    MiniMaxH3FiniteLoopInitialize,
    MiniMaxH3FiniteLoopOutput,
    MiniMaxH3FiniteLoopPrepare,
    MiniMaxH3FiniteLoopSegment,
    MiniMaxH3FiniteOutputTrim,
    MiniMaxH3FiniteSegmentFinalize,
    MiniMaxH3FiniteSegmentSampler,
    MiniMaxH3InternalSampler,
    MiniMaxH3LockedAudioSlice,
    MiniMaxH3SilentAudioSlice,
    MiniMaxH3LockAudioLatent,
    MiniMaxH3LockedAudioMaster,
    MiniMaxH3SilentAudioMaster,
    MiniMaxH3SegmentLatentCacheSave,
    MiniMaxH3SegmentLatentCacheLoad,
    MiniMaxH3SegmentIndexCacheLoad,
    MiniMaxH3SegmentAudioFill,
    MiniMaxH3SegmentAudioRestore,
    MiniMaxH3SegmentVRAMCleanup,
    MiniMaxH3SegmentProgress,
    MiniMaxH3SegmentPreviewPush,
)
from .selflift_runtime import SelfLiftH3Sampler
from .tela_handoff import MiniMaxH3LoraLoader, install_builtin_lora_tracker
from .director_utility_nodes import MiniMaxH3VRAMCleanup, MiniMaxH3PlaySound
from .xiaoneng_image_nodes import xiaoneng_Qwen2_1, xiaoneng_Moss, xiaoneng_ReferenceImageGen
from .xiaoneng_tts_nodes import xiaoneng_VoiceClone, xiaoneng_VoiceGen
from .xiaoneng_video_nodes import xiaoneng_FrameInterpUpscale

# 音频播放按钮：由 js/director_audio_preview.js 扩展注入 audioUI 播放控件。
# 0.20.3 曾尝试把两个语音整合节点的 comfyClass 设为 "SaveAudioAdvanced"，
# 借核心前端 Comfy.AudioWidget 的 6 节点名单（LoadAudio/SaveAudio/
# PreviewAudio/SaveAudioMP3/SaveAudioOpus/SaveAudioAdvanced）自动获得控件；
# 0.20.4 CDP 实测该伪装无效——registerNodeDef 里 prototype.comfyClass 先被
# 赋为节点 id 再触发 beforeRegisterNodeDef，名单匹配的是节点 id 而非伪装名。
# 主通道即自写扩展：beforeRegisterNodeDef 声明 required.audioUI，nodeCreated
# 补挂控件并修正 seed 附加控件 control_after_generate 的顶层 serialize
# （修复 loadGraphData 加载工作流时的控件值错位，见 CHANGELOG 0.20.4）。

install_builtin_lora_tracker()
from .segment_video_sampler import (
    MiniMaxH3FiniteSegmentVideoSampler,
    MiniMaxH3SegmentVideoArchive,
    MiniMaxH3SegmentVideoInitialize,
    MiniMaxH3SegmentVideoOutput,
)
# Register director-pack import/export and segment-cache HTTP routes (side effects).
from . import timeline_pack  # noqa: F401
from . import segment_cache_api  # noqa: F401
from . import latest_output  # noqa: F401  输出目录最新成片查询（/history 重启后清空时的兜底）
from . import director_project_api  # noqa: F401  全局项目管理 / 故事看板 API
from . import director_agent_api  # noqa: F401  仅保留 _call_llm（字幕翻译复用）；内置 Agent 对话路由已停用
from . import director_edit_api  # noqa: F401  视频剪辑模块 API（v0.33.0）
from . import standalone_app  # noqa: F401  独立软件模式页面 /xiaoneng-director
from . import xiaoneng_model_api  # noqa: F401  图像模块模型目录浏览 API（设置面板）
from . import stage_state  # noqa: F401  生成阶段状态存储 + /xiaoneng-director/stage-state 路由
from . import origin_trust  # noqa: F401  v0.44.17 放行 dsh-app:// 嵌入源 Origin（修 WS 403）

NODE_CLASS_MAPPINGS = {
    "MiniMaxH3TimelineDirector": MiniMaxH3TimelineDirector,
    "MiniMaxH3TimelinePlanner": MiniMaxH3TimelinePlanner,
    "MiniMaxH3TimelineEncoder": MiniMaxH3TimelineEncoder,
    "MiniMaxH3DirectorSaveVideo": MiniMaxH3DirectorSaveVideo,
    "MiniMaxH3FiniteSegmentSampler": MiniMaxH3FiniteSegmentSampler,
    "MiniMaxH3FiniteLoopInitialize": MiniMaxH3FiniteLoopInitialize,
    "MiniMaxH3FiniteLoopSegment": MiniMaxH3FiniteLoopSegment,
    "MiniMaxH3FiniteLoopPrepare": MiniMaxH3FiniteLoopPrepare,
    "MiniMaxH3FiniteLoopAccumulate": MiniMaxH3FiniteLoopAccumulate,
    "MiniMaxH3FiniteLoopOutput": MiniMaxH3FiniteLoopOutput,
    "MiniMaxH3FiniteAudioTrimTail": MiniMaxH3FiniteAudioTrimTail,
    "MiniMaxH3FiniteOutputTrim": MiniMaxH3FiniteOutputTrim,
    "MiniMaxH3FiniteLatentContinuation": MiniMaxH3FiniteLatentContinuation,
    "MiniMaxH3FiniteSegmentFinalize": MiniMaxH3FiniteSegmentFinalize,
    "MiniMaxH3LockedAudioSlice": MiniMaxH3LockedAudioSlice,
    "MiniMaxH3SilentAudioSlice": MiniMaxH3SilentAudioSlice,
    "MiniMaxH3LockAudioLatent": MiniMaxH3LockAudioLatent,
    "MiniMaxH3LockedAudioMaster": MiniMaxH3LockedAudioMaster,
    "MiniMaxH3SilentAudioMaster": MiniMaxH3SilentAudioMaster,
    "MiniMaxH3SegmentLatentCacheSave": MiniMaxH3SegmentLatentCacheSave,
    "MiniMaxH3SegmentLatentCacheLoad": MiniMaxH3SegmentLatentCacheLoad,
    "MiniMaxH3SegmentIndexCacheLoad": MiniMaxH3SegmentIndexCacheLoad,
    "MiniMaxH3SegmentAudioFill": MiniMaxH3SegmentAudioFill,
    "MiniMaxH3SegmentAudioRestore": MiniMaxH3SegmentAudioRestore,
    "MiniMaxH3SegmentVRAMCleanup": MiniMaxH3SegmentVRAMCleanup,
    "MiniMaxH3SegmentProgress": MiniMaxH3SegmentProgress,
    "MiniMaxH3SegmentPreviewPush": MiniMaxH3SegmentPreviewPush,
    "MiniMaxH3InternalSampler": MiniMaxH3InternalSampler,
    "MiniMaxH3LoraLoader": MiniMaxH3LoraLoader,
    "MiniMaxH3TimelineSelfLiftSampler": SelfLiftH3Sampler,
    "MiniMaxH3FiniteSegmentVideoSampler": MiniMaxH3FiniteSegmentVideoSampler,
    "MiniMaxH3SegmentVideoInitialize": MiniMaxH3SegmentVideoInitialize,
    "MiniMaxH3SegmentVideoArchive": MiniMaxH3SegmentVideoArchive,
    "MiniMaxH3SegmentVideoOutput": MiniMaxH3SegmentVideoOutput,
    "MiniMaxH3VRAMCleanup": MiniMaxH3VRAMCleanup,
    "MiniMaxH3PlaySound": MiniMaxH3PlaySound,
    "xiaoneng_Qwen2.1": xiaoneng_Qwen2_1,
    "xiaoneng_Moss": xiaoneng_Moss,
    "xiaoneng_ReferenceImageGen": xiaoneng_ReferenceImageGen,
    "xiaoneng_VoiceClone": xiaoneng_VoiceClone,
    "xiaoneng_VoiceGen": xiaoneng_VoiceGen,
    "xiaoneng_FrameInterpUpscale": xiaoneng_FrameInterpUpscale,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MiniMaxH3TimelineDirector": "小能·导演台",
    "MiniMaxH3TimelinePlanner": "MiniMax H3 Director",
    "MiniMaxH3TimelineEncoder": "MiniMax H3 Plan Encoder",
    "MiniMaxH3DirectorSaveVideo": "MiniMax H3 Director Save Video (Internal)",
    "MiniMaxH3FiniteSegmentSampler": "MiniMax H3 Finite Segment Sampler",
    "MiniMaxH3FiniteLoopInitialize": "MiniMax H3 Initialize Segment Loop",
    "MiniMaxH3FiniteLoopSegment": "MiniMax H3 Select Loop Segment",
    "MiniMaxH3FiniteLoopPrepare": "MiniMax H3 Prepare Loop Segment",
    "MiniMaxH3FiniteLoopAccumulate": "MiniMax H3 Accumulate Loop Segment",
    "MiniMaxH3FiniteLoopOutput": "MiniMax H3 Finish Segment Loop",
    "MiniMaxH3FiniteAudioTrimTail": "MiniMax H3 Finite Audio Tail Trim (Internal)",
    "MiniMaxH3FiniteOutputTrim": "MiniMax H3 Finite Output Trim (Internal)",
    "MiniMaxH3FiniteLatentContinuation": "MiniMax H3 Finite Latent Continuation (Internal)",
    "MiniMaxH3FiniteSegmentFinalize": "MiniMax H3 Finite Segment Finalize (Internal)",
    "MiniMaxH3LockedAudioSlice": "MiniMax H3 Locked Audio Slice (Internal)",
    "MiniMaxH3SilentAudioSlice": "MiniMax H3 Silent Audio Slice (Internal)",
    "MiniMaxH3LockAudioLatent": "MiniMax H3 Lock Audio Latent (Internal)",
    "MiniMaxH3LockedAudioMaster": "MiniMax H3 Locked Audio Master (Internal)",
    "MiniMaxH3SilentAudioMaster": "MiniMax H3 Silent Audio Master (Internal)",
    "MiniMaxH3SegmentLatentCacheSave": "MiniMax H3 Cache Segment Latent (Internal)",
    "MiniMaxH3SegmentLatentCacheLoad": "MiniMax H3 Load Cached Segment Latent (Internal)",
    "MiniMaxH3SegmentIndexCacheLoad": "MiniMax H3 Load Segment Index Cache (Internal)",
    "MiniMaxH3SegmentAudioFill": "MiniMax H3 Segment Audio Fill (Internal)",
    "MiniMaxH3SegmentAudioRestore": "MiniMax H3 Segment Audio Restore (Internal)",
    "MiniMaxH3SegmentVRAMCleanup": "MiniMax H3 Segment VRAM Cleanup (Internal)",
    "MiniMaxH3SegmentProgress": "MiniMax H3 Segment Progress (Internal)",
    "MiniMaxH3SegmentPreviewPush": "MiniMax H3 Segment Preview Push (Internal)",
    "MiniMaxH3InternalSampler": "MiniMax H3 Internal Sampler",
    "MiniMaxH3LoraLoader": "MiniMax H3 Load LoRA",
    "MiniMaxH3TimelineSelfLiftSampler": "MiniMax H3 Two-Stage Sampler",
    "MiniMaxH3FiniteSegmentVideoSampler": "MiniMax H3 Finite Segment Video Sampler (Low VRAM)",
    "MiniMaxH3SegmentVideoInitialize": "MiniMax H3 Initialize Temporary Segment Video",
    "MiniMaxH3SegmentVideoArchive": "MiniMax H3 Archive Temporary Segment Video",
    "MiniMaxH3SegmentVideoOutput": "MiniMax H3 Finish Temporary Segment Video",
    "MiniMaxH3VRAMCleanup": "MiniMax H3 VRAM Cleanup",
    "MiniMaxH3PlaySound": "MiniMax H3 Play Sound",
    "xiaoneng_Qwen2.1": "小能·Qwen2.1",
    "xiaoneng_Moss": "小能·moss",
    "xiaoneng_ReferenceImageGen": "小能·参考生图",
    "xiaoneng_VoiceClone": "小能·音色克隆",
    "xiaoneng_VoiceGen": "小能·自定义音色",
    "xiaoneng_FrameInterpUpscale": "小能·插帧&放大",
}

# 内嵌外部依赖节点：让导演台不依赖其他 custom_nodes 插件即可运行全部功能。
# 上游许可证见 vendor_nodes/LICENSE.*
try:
    from .vendor_nodes import (
        NODE_CLASS_MAPPINGS as _VENDOR_NODES,
        NODE_DISPLAY_NAME_MAPPINGS as _VENDOR_NAMES,
    )
    for _name, _cls in _VENDOR_NODES.items():
        if _name not in NODE_CLASS_MAPPINGS:
            NODE_CLASS_MAPPINGS[_name] = _cls
    for _name, _label in _VENDOR_NAMES.items():
        if _name not in NODE_DISPLAY_NAME_MAPPINGS:
            NODE_DISPLAY_NAME_MAPPINGS[_name] = _label
    print(f"[xiaoneng-director] vendored nodes registered: {len(_VENDOR_NODES)}")
except Exception as _exc:
    print(f"[xiaoneng-director] vendor_nodes registration failed: {_exc}")

WEB_DIRECTORY = "./js"

# 启动自检：打印 Tela 运行时、加速 patch 白名单、加速节点安装状态与环境开关，
# 让「这次到底能不能走 Tela」在控制台一眼可见。
try:
    from .self_check import run_startup_self_check

    run_startup_self_check()
except Exception:  # pragma: no cover - 自检失败不应阻断插件加载
    pass

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
