r"""Xiaoneng video integration node: xiaoneng_FrameInterpUpscale.

``xiaoneng_FrameInterpUpscale`` folds the ``4.插帧放大.json`` canvas
workflow (9 nodes) into a single ComfyUI node:

* ``XB_LoadVideo`` (video file + force_rate/custom_width/custom_height/
  frame_load_cap/skip_first_frames/select_every_nth/autoplay — all verbatim).
* ``RIFE VFI`` (ckpt_name rife49.pth, clear_cache_after_n_frames 8,
  multiplier 2, fast_mode true, ensemble false, scale_factor 1, dtype
  float32, torch_compile false, batch_size 1) — 插帧.
* ``CreateVideo`` (fps 48, bit_depth auto, color_space sRGB,
  chroma_subsampling auto, codec none) — 整合 (the source video's audio is
  re-attached here, mirroring link [39,26,1,16,2,AUDIO]).
* ``XB_LongVideoVSRUpscale`` (relayvsr_x2_lightx2v_int8_convrot.safetensors,
  unet_weight_dtype default, relayvsr_flash_vae_x2_fp32.safetensors,
  start_time 0, duration 5, count 1000, steps 1, cfg 1, euler, simple,
  seed 76553601729982, seed_increment true, detail 1, segment prefix
  ``视频/RelayVSR/RelayVSR分段``, bit_depth auto, color_space sRGB,
  chroma_subsampling auto, format auto/auto) — 分段放大.
* ``XB_BatchVideoMerge`` (merge true, keep_segments false, prefix
  ``视频/RelayVSR/RelayVSR合并``, format auto/auto) — 合并.
* ``XB_VRAM_Cleanup`` ×2 (true, true) + ``PlaySound|pysssss``
  (always, 1, notify.mp3).

The two ``XB_VRAM_Cleanup`` nodes are folded into the built-in cleanup:
the first one fires after CreateVideo (exposed as ``clean_ram_1st`` /
``clean_vram_1st``), the second one after the merge (exposed as the
``clean_ram`` / ``clean_vram`` controls), matching the plugin convention
established by ``xiaoneng_Qwen2.1`` / ``xiaoneng_Moss``.

The V1 nodes (``RIFE VFI``) and the XB_ToolBox nodes are invoked through the
feimao-tools ``_call_node`` reflection pattern; ``optional_interpolation_states``
is deliberately left unset (the original workflow never linked it).

All widget values are taken verbatim from ``4.插帧放大.json``
(``_audit_wf3_out.txt``).
"""

from __future__ import annotations

import inspect
import logging
import os

import torch
from comfy_api.latest import io, ui, InputImpl, Types

log = logging.getLogger("xiaoneng_director.video_nodes")


# ---------------------------------------------------------------------------
# feimao-tools `_call_node` pattern (V3 nodes carry FUNCTION="EXECUTE_NORMALIZED")
# ---------------------------------------------------------------------------
def _call_registered_node(class_name, **kwargs):
    import nodes as comfy_nodes

    try:
        cls = comfy_nodes.NODE_CLASS_MAPPINGS[class_name]
    except KeyError as exc:
        raise RuntimeError(
            f"[小能插帧放大整合] 找不到依赖节点 {class_name}（请确认对应插件已安装）"
        ) from exc
    fn_name = getattr(cls, "FUNCTION", None)
    if not fn_name:
        raise RuntimeError(f"[小能插帧放大整合] 节点 {class_name} 没有 FUNCTION")
    fn = getattr(cls(), fn_name)
    signature = inspect.signature(fn)
    params = signature.parameters
    has_var_keyword = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    filtered = {k: v for k, v in kwargs.items() if has_var_keyword or k in params}
    result = fn(**filtered)
    args = getattr(result, "args", None)
    if args is not None:
        return tuple(args)
    if isinstance(result, dict):
        return tuple(result.get("result", ()))
    return result


def _video_files():
    """XB_LoadVideo-style combo options: video files in the input dir."""
    import folder_paths

    input_dir = folder_paths.get_input_directory()
    files = [f for f in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, f))]
    return sorted(folder_paths.filter_files_content_types(files, ["video"]))


def _cleanup_vram(clean_ram: bool = True, clean_vram: bool = True):
    """XB_VRAM_Cleanup equivalent: unload models + gc + soft empty cache."""
    import gc

    import comfy.model_management

    if clean_vram:
        try:
            comfy.model_management.unload_all_models()
        except Exception as error:
            log.warning("[小能插帧放大整合] 卸载模型失败: %s", error)
    if clean_ram:
        gc.collect()
    if clean_vram:
        try:
            comfy.model_management.soft_empty_cache()
        except Exception as error:
            log.warning("[小能插帧放大整合] 清空显存缓存失败: %s", error)
            if torch.cuda.is_available():
                torch.cuda.empty_cache()


def _expand_date_tokens(prefix: str) -> str:
    """Expand ``%date:format%`` tokens server-side (idempotent)."""
    if not isinstance(prefix, str) or "%" not in prefix:
        return prefix
    import re
    import datetime as _dt

    now = _dt.datetime.now()

    def _replace(match):
        token = match.group(1)
        if not token.lower().startswith("date"):
            return match.group(0)
        try:
            return now.strftime(token.split(":", 1)[1])
        except Exception:
            return ""

    return re.sub(r"%([^%]+)%", _replace, prefix)


def _rife_ckpt_options():
    """RIFE_VFI ckpt_name options: the plugin's full checkpoint list.

    Mirrors ``vfi_models.rife.CKPT_NAME_VER_DICT`` (same order: sorted by
    parsed version), falling back to the verbatim default if the plugin is
    not installed.
    """
    import nodes as comfy_nodes

    cls = comfy_nodes.NODE_CLASS_MAPPINGS.get("RIFE VFI")
    if cls is not None:
        try:
            options = cls.INPUT_TYPES()["required"]["ckpt_name"][0]
            if isinstance(options, (list, tuple)) and options:
                return list(options)
        except Exception:
            pass
    try:
        from .vendor_nodes.frame_interpolation.vfi_models.rife import CKPT_NAME_VER_DICT
        from packaging import version

        return sorted(CKPT_NAME_VER_DICT.keys(),
                      key=lambda name: version.parse(CKPT_NAME_VER_DICT[name]))
    except Exception:
        return ["rife49.pth"]


def _as_video_list(value):
    """XB_LongVideoVSRUpscale returns a LIST of videos; merge expects a list."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        flat = []
        for item in value:
            if isinstance(item, (list, tuple)):
                flat.extend(item)
            else:
                flat.append(item)
        return flat
    return [value]


def _emit_enhance_progress(stage: str, stage_label: str, phase: str = "stage", msg: str = ""):
    """Broadcast frame-interpolation / upscale stages to the workbench panel.

    Shares the ``xiaoneng_image_progress`` WebSocket channel with the three
    image nodes; the client routes rows by the active mode's stage set.
    """
    # v0.44.16：同图像节点 —— 写入内存阶段状态供前端轮询兜底。
    seq = 0
    try:
        from . import stage_state
        seq = stage_state.record(stage, stage_label, phase, msg)
    except Exception:  # pragma: no cover - telemetry never breaks generation
        pass
    try:
        from server import PromptServer

        srv = PromptServer.instance
        srv.send_sync(
            "xiaoneng_image_progress",
            {"stage": stage, "stage_label": stage_label, "phase": phase, "msg": msg, "seq": seq},
            getattr(srv, "client_id", None),
        )
    except Exception:  # pragma: no cover - telemetry never breaks generation
        pass

class xiaoneng_FrameInterpUpscale(io.ComfyNode):
    """Frame interpolation + RelayVSR upscale folded into a single node.

    Absorbs the ``4.插帧放大.json`` chain: XB_LoadVideo -> RIFE VFI ->
    CreateVideo -> XB_LongVideoVSRUpscale -> XB_BatchVideoMerge ->
    two XB_VRAM_Cleanup + PlaySound.  Memory stays constant thanks to the
    upstream segment loop inside XB_LongVideoVSRUpscale.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="xiaoneng_FrameInterpUpscale",
            display_name="小能·插帧&放大",
            category="xiaoneng/视频整合",
            description=(
                "插帧放大整合节点：加载视频 → RIFE 插帧 → 合并音视频 → RelayVSR 分段放大 → "
                "批量拼接 → 清理 + 提示音。"
                "吸收自工作流「4.插帧&放大」：加载视频 + 插帧 + 整合 + 逐段放大 + 拼接 + 清理 + 提示音。"
            ),
            is_output_node=True,
            inputs=[
                io.Combo.Input(
                    "video_file",
                    options=_video_files(),
                    display_name="视频文件",
                    upload=io.UploadType.video,
                    tooltip="input 目录下的视频文件（原工作流选 1796924011152_7861af_canvas_refine_1796924011146.mp4）；"
                            "可用输入框右侧按钮直接上传视频。",
                ),
                io.Float.Input(
                    "force_rate", default=0.0, min=0.0, max=60.0, step=1.0,
                    display_name="强制帧率",
                    tooltip="XB_LoadVideo：0=保持原帧率；大于 0 按该帧率重采样（原工作流 0）。",
                ),
                io.Int.Input(
                    "custom_width", default=0, min=0, max=8192,
                    display_name="输出宽度",
                    tooltip="XB_LoadVideo：0=保持原始宽度（原工作流 0）。",
                ),
                io.Int.Input(
                    "custom_height", default=0, min=0, max=8192,
                    display_name="输出高度",
                    tooltip="XB_LoadVideo：0=保持原始高度（原工作流 0）。",
                ),
                io.Int.Input(
                    "frame_load_cap", default=0, min=0, max=2 ** 53 - 1, step=1,
                    display_name="帧数上限",
                    tooltip="XB_LoadVideo：0=不限制（原工作流 0）。",
                ),
                io.Int.Input(
                    "skip_first_frames", default=0, min=0, max=2 ** 53 - 1,
                    display_name="跳过帧数",
                    tooltip="XB_LoadVideo：从第几帧开始读取（原工作流 0）。",
                ),
                io.Int.Input(
                    "select_every_nth", default=1, min=1, max=2 ** 53 - 1,
                    display_name="间隔取帧",
                    tooltip="XB_LoadVideo：每隔 N 帧取一帧（原工作流 1）。",
                ),
                io.Boolean.Input(
                    "autoplay", default=True, label_on="开", label_off="关",
                    display_name="自动播放",
                    tooltip="XB_LoadVideo：加载后是否自动播放预览（原工作流 开）。",
                ),
                io.Combo.Input(
                    "ckpt_name",
                    options=_rife_ckpt_options(),
                    default="rife49.pth",
                    display_name="RIFE模型",
                    tooltip="RIFE VFI 插帧模型（原工作流 rife49.pth）。",
                ),
                io.Int.Input(
                    "clear_cache_after_n_frames", default=8, min=1, max=1000,
                    display_name="清缓存帧数",
                    tooltip="RIFE VFI：每处理 N 帧清空一次显存缓存（原工作流 8）。",
                ),
                io.Int.Input(
                    "multiplier", default=2, min=1,
                    display_name="插帧倍数",
                    tooltip="RIFE VFI：每两帧之间插入几帧（原工作流 2）。",
                ),
                io.Boolean.Input(
                    "fast_mode", default=True, label_on="开", label_off="关",
                    display_name="快速模式",
                    tooltip="RIFE VFI：快速模式（原工作流 开）。",
                ),
                io.Boolean.Input(
                    "ensemble", default=False, label_on="开", label_off="关",
                    display_name="集成模式",
                    tooltip="RIFE VFI：集成模式（原工作流 关）。",
                ),
                io.Combo.Input(
                    "scale_factor", options=[0.25, 0.5, 1.0, 2.0, 4.0], default=1.0,
                    display_name="缩放系数",
                    tooltip="RIFE VFI：插帧前的缩放系数（原工作流 1）。",
                ),
                io.Combo.Input(
                    "dtype", options=["float32", "float16", "bfloat16"], default="float32",
                    display_name="推理精度",
                    tooltip="RIFE VFI：插帧推理精度（原工作流 float32）。",
                ),
                io.Boolean.Input(
                    "torch_compile", default=False, label_on="开", label_off="关",
                    display_name="torch编译",
                    tooltip="RIFE VFI：用 torch.compile 加速（原工作流 关）。",
                ),
                io.Int.Input(
                    "batch_size", default=1, min=1, max=64,
                    display_name="批大小",
                    tooltip="RIFE VFI：每次 GPU 调用处理的插帧任务数（原工作流 1）。",
                ),
                io.Float.Input(
                    "fps", default=48.0, min=1.0, max=120.0, step=1.0,
                    display_name="输出帧率",
                    tooltip="CreateVideo：输出视频帧率（原工作流 48）。",
                ),
                io.String.Input(
                    "unet_name",
                    default="relayvsr_x2_lightx2v_int8_convrot.safetensors",
                    display_name="主模型",
                    tooltip="RelayVSR 放大模型（diffusion_models 目录，原工作流同名）。",
                ),
                io.Combo.Input(
                    "unet_weight_dtype",
                    options=["default", "fp8_e4m3fn", "fp8_e4m3fn_fast", "fp8_e5m2"],
                    default="default", display_name="模型精度", advanced=True,
                    tooltip="XB_LongVideoVSRUpscale：主模型权重精度（原工作流 default）。",
                ),
                io.String.Input(
                    "vae_name",
                    default="relayvsr_flash_vae_x2_fp32.safetensors",
                    display_name="VAE",
                    tooltip="RelayVSR 解码 VAE（vae 目录，原工作流同名）。",
                ),
                io.Float.Input(
                    "start_time", default=0.0, min=0.0, max=1e5, step=0.001,
                    display_name="起始时间",
                    tooltip="从第几秒开始放大（原工作流 0）。",
                ),
                io.Float.Input(
                    "duration", default=5.0, min=0.1, max=1e5, step=0.001,
                    display_name="每段时长",
                    tooltip="每段几秒（原工作流 5）。",
                ),
                io.Int.Input(
                    "count", default=1000, min=1, max=1000,
                    display_name="段落数量",
                    tooltip="处理多少段，到片尾自动停止（原工作流 1000）。",
                ),
                io.Int.Input(
                    "steps", default=1, min=1, max=10000,
                    display_name="步数",
                    tooltip="RelayVSR 采样步数（原工作流 1）。",
                ),
                io.Float.Input(
                    "cfg", default=1.0, min=0.0, max=100.0, step=0.1,
                    display_name="CFG",
                    tooltip="RelayVSR 采样 CFG（原工作流 1）。",
                ),
                io.Int.Input(
                    "seed", default=76553601729982, min=0, max=0xFFFFFFFFFFFFFFFF,
                    control_after_generate=True,
                    display_name="种子",
                    tooltip="XB_LongVideoVSRUpscale 种子（原工作流 76553601729982，每段递增）。",
                ),
                io.Boolean.Input(
                    "seed_increment", default=True, label_on="开", label_off="关",
                    display_name="每段递增种子",
                    tooltip="开：每段 seed+1，避免各段噪声完全一致（原工作流 开）。",
                ),
                io.Float.Input(
                    "detail", default=1.0, min=0.0, max=1.0, step=0.01,
                    display_name="细节强度",
                    tooltip="VSR 解码保留多少模型补充的细节（原工作流 1）。",
                ),
                io.String.Input(
                    "segment_prefix", default="视频/RelayVSR/RelayVSR分段",
                    display_name="分段前缀",
                    tooltip="分段视频保存前缀（原工作流 视频/RelayVSR/RelayVSR分段），支持 %date:...% 令牌。",
                ),
                io.Boolean.Input(
                    "keep_segments", default=False, label_on="开", label_off="关",
                    display_name="保留分段",
                    tooltip="拼接成功后是否保留分段文件（原工作流 关=只留完整视频）。",
                ),
                io.String.Input(
                    "merged_prefix", default="视频/RelayVSR/RelayVSR合并",
                    display_name="合并前缀",
                    tooltip="完整视频保存前缀（原工作流 视频/RelayVSR/RelayVSR合并），支持 %date:...% 令牌。",
                ),
                io.Boolean.Input(
                    "clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                    tooltip="完成后执行 Python 垃圾回收（原工作流末尾 XB_VRAM_Cleanup clean_ram=true）。",
                ),
                io.Boolean.Input(
                    "clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                    tooltip="完成后卸载模型并清空显存缓存（原工作流末尾 XB_VRAM_Cleanup clean_vram=true）。",
                ),
                io.Boolean.Input(
                    "clean_ram_1st", default=True, advanced=True,
                    label_on="整合后内存清理", label_off="整合后内存清理",
                    tooltip="CreateVideo 之后的 XB_VRAM_Cleanup：内存清理（原工作流 true）。",
                ),
                io.Boolean.Input(
                    "clean_vram_1st", default=True, advanced=True,
                    label_on="整合后显存清理", label_off="整合后显存清理",
                    tooltip="CreateVideo 之后的 XB_VRAM_Cleanup：显存清理（原工作流 true）。",
                ),
                io.Combo.Input(
                    "sound_mode", options=["always", "on empty queue"], default="always",
                    tooltip="提示音播放模式（原工作流 PlaySound mode=always）。",
                ),
                io.Float.Input(
                    "sound_volume", default=1.0, min=0.0, max=1.0, step=0.1,
                    tooltip="提示音音量（原工作流 PlaySound volume=1）。",
                ),
                io.String.Input(
                    "sound_file", default="notify.mp3",
                    tooltip="提示音文件名（原工作流 PlaySound file=notify.mp3，js/assets/notify.mp3）。",
                ),
            ],
            outputs=[
                io.Video.Output(display_name="完整视频", tooltip="拼接后的完整视频（指向 output 目录文件）。"),
            ],
        )

    @classmethod
    def execute(cls, video_file, force_rate=0.0, custom_width=0, custom_height=0,
                frame_load_cap=0, skip_first_frames=0, select_every_nth=1, autoplay=True,
                ckpt_name="rife49.pth", clear_cache_after_n_frames=8, multiplier=2,
                fast_mode=True, ensemble=False, scale_factor=1.0, dtype="float32",
                torch_compile=False, batch_size=1,
                fps=48.0,
                unet_name="relayvsr_x2_lightx2v_int8_convrot.safetensors",
                unet_weight_dtype="default",
                vae_name="relayvsr_flash_vae_x2_fp32.safetensors",
                start_time=0.0, duration=5.0, count=1000, steps=1, cfg=1.0,
                seed=76553601729982, seed_increment=True, detail=1.0,
                segment_prefix="视频/RelayVSR/RelayVSR分段",
                keep_segments=False, merged_prefix="视频/RelayVSR/RelayVSR合并",
                clean_ram=True, clean_vram=True,
                clean_ram_1st=True, clean_vram_1st=True,
                sound_mode="always", sound_volume=1.0, sound_file="notify.mp3"):
        # ① 加载视频（原工作流 XB_LoadVideo；autoplay 仅供前端预览，后端忽略）
        _emit_enhance_progress("model_load", "模型加载", msg="RIFE / RelayVSR 模型")
        images, audio, out_rate, bit_depth, color_space = _call_registered_node(
            "XB_LoadVideo",
            file=video_file,
            force_rate=force_rate,
            custom_width=custom_width,
            custom_height=custom_height,
            frame_load_cap=frame_load_cap,
            skip_first_frames=skip_first_frames,
            select_every_nth=select_every_nth,
            autoplay=autoplay,
        )[:5]

        # ② RIFE 插帧（原工作流 RIFE VFI；optional_interpolation_states 未连线，沿用节点默认）
        _emit_enhance_progress("interpolate", "插帧进度", msg=f"RIFE {ckpt_name} · ×{multiplier}")
        (frames,) = _call_registered_node(
            "RIFE VFI",
            ckpt_name=ckpt_name,
            frames=images,
            clear_cache_after_n_frames=clear_cache_after_n_frames,
            multiplier=multiplier,
            fast_mode=fast_mode,
            ensemble=ensemble,
            scale_factor=scale_factor,
            dtype=dtype,
            torch_compile=torch_compile,
            batch_size=batch_size,
        )

        # ③ 整合音视频（原工作流 CreateVideo：fps 48 / sRGB / auto / codec none）
        from comfy_extras.nodes_video import CreateVideo

        _emit_enhance_progress("combine", "整合进度", msg=f"CreateVideo · {fps} fps")
        video = CreateVideo.execute(
            frames,
            fps=float(fps),
            audio=audio,
            bit_depth="auto",
            color_space="sRGB",
            chroma_subsampling="auto",
            codec="none",
        )[0]

        # ④ 整合后清理（原工作流第一个 XB_VRAM_Cleanup，挂在 CreateVideo 输出之后）
        _cleanup_vram(clean_ram_1st, clean_vram_1st)

        # ⑤ 分段放大（原工作流 XB_LongVideoVSRUpscale；format=auto/auto 固化为 "auto"，
        #    _resolve_save_settings 把裸字符串 "auto" 解析为 (auto, auto, None)）
        _emit_enhance_progress("upscale", "放大进度", msg=f"RelayVSR · {segment_prefix}")
        batch_videos, saved_paths = _call_registered_node(
            "XB_LongVideoVSRUpscale",
            video=video,
            unet_name=unet_name,
            unet_weight_dtype=unet_weight_dtype,
            vae_name=vae_name,
            start_time=start_time,
            duration=duration,
            count=count,
            steps=steps,
            cfg=cfg,
            sampler_name="euler",
            scheduler="simple",
            seed=int(seed),
            seed_increment=seed_increment,
            detail=detail,
            filename_prefix=_expand_date_tokens(segment_prefix),
            bit_depth="auto",
            color_space="sRGB",
            chroma_subsampling="auto",
            format="auto",
        )

        # ⑥ 批量拼接（原工作流 XB_BatchVideoMerge：merge=true / keep_segments=false）
        _emit_enhance_progress("save", "保存输出", msg=merged_prefix)
        merged_video, merged_path = _call_registered_node(
            "XB_BatchVideoMerge",
            videos=_as_video_list(batch_videos),
            merge=True,
            keep_segments=keep_segments,
            filename_prefix=_expand_date_tokens(merged_prefix),
            format="auto",
        )[:2]

        # ⑦ 完成后清理 + 提示音（原工作流第二个 XB_VRAM_Cleanup + PlaySound）
        _cleanup_vram(clean_ram, clean_vram)
        previews = []
        try:
            # 优先使用内嵌的 XB-ToolBox 视频节点子集，无需外部 XB_ToolBox 插件
            from .vendor_nodes.xb_toolbox.nodes.video.nodes_batch_video_merge import _saved_result

            if merged_path:
                previews = [r for r in (_saved_result(merged_path),) if r is not None]
        except Exception as error:
            log.warning("[小能插帧放大整合] 预览结果构建失败: %s", error)

        report = (
            f"小能插帧放大整合完成：{merged_path or '（未生成文件）'}"
            f"（分段 {len(saved_paths) if saved_paths else 0} 个）"
        )
        log.info(report)
        # 与 xiaoneng 图像/语音整合节点同款：ui 字典里带 text/sound，
        # 前端 js/director_play_sound.js 按 PLAY_SOUND_PARENTS 命中本节点后播放提示音。
        ui_dict = dict(ui.PreviewVideo(previews).as_dict())
        ui_dict["text"] = [report]
        ui_dict["sound"] = [
            {"mode": sound_mode, "volume": sound_volume, "file": sound_file}
        ]
        _emit_enhance_progress("done", "生成完成", phase="done")
        return io.NodeOutput(merged_video, merged_path, ui=ui_dict)
