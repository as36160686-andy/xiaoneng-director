"""Vendored XB-ToolBox video nodes."""
from .nodes_load_video import XB_LoadVideo
from .nodes_long_video_vsr import XB_LongVideoVSRUpscale
from .nodes_batch_video_merge import XB_BatchVideoMerge
from .nodes_batch_save_video import XB_BatchSaveVideo
from .nodes_batch_video_slicer import XB_BatchVideoSlice

NODE_CLASS_MAPPINGS = {
    "XB_LoadVideo": XB_LoadVideo,
    "XB_LongVideoVSRUpscale": XB_LongVideoVSRUpscale,
    "XB_BatchVideoMerge": XB_BatchVideoMerge,
    "XB_BatchSaveVideo": XB_BatchSaveVideo,
    "XB_BatchVideoSlice": XB_BatchVideoSlice,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "XB_LoadVideo": "XB-BOX - 加载视频",
    "XB_LongVideoVSRUpscale": "XB-BOX - 长视频逐段放大保存（RelayVSR）",
    "XB_BatchVideoMerge": "XB-BOX - 视频批量拼接",
    "XB_BatchSaveVideo": "XB-BOX - 视频批量保存",
    "XB_BatchVideoSlice": "XB-BOX - 视频批量切片",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
