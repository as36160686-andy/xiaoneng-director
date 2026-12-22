"""Xiaoneng Director for ComfyUI."""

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
from . import standalone_app  # noqa: F401  独立软件模式页面 /xiaoneng-director
from . import agent_api  # noqa: F401  Agent API 同源代理 /xiaoneng-director/agent/*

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
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MiniMaxH3TimelineDirector": "Xiaoneng Director",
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
}

WEB_DIRECTORY = "./js"

# 启动自检：打印 Tela 运行时、加速 patch 白名单、加速节点安装状态与环境开关，
# 让「这次到底能不能走 Tela」在控制台一眼可见。
try:
    from .self_check import run_startup_self_check

    run_startup_self_check()
except Exception:  # pragma: no cover - 自检失败不应阻断插件加载
    pass

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
