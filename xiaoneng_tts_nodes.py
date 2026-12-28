r"""Xiaoneng TTS integration nodes: xiaoneng_VoiceClone and xiaoneng_VoiceGen.

``xiaoneng_VoiceClone`` folds the ``2.音色克隆.json`` canvas workflow
(7 nodes) into a single ComfyUI node:

* ``easy downloadIndexTTSAndLoadModel`` (model=IndexTTS-2,
  download_from=huggingface) — loads (or downloads) the IndexTTS-2 model.
* ``LoadAudio`` (reference voice ``陆雪琪.mp3``) — exposed as a
  ``reference_voice`` combo populated from the input directory.
* ``easy indexTTSGenerateSimple`` (the workflow text, unload_model=True,
  seed=4242950432, control_after_generate=increment) — the Simple node's
  hard-coded sampling parameters are forwarded to ``indexTTS2Generate``
  exactly as the original does (do_sample=True, temperature=0.8, top_p=0.9,
  top_k=30, num_beams=3, repetition_penalty=10.0, length_penalty=0.0,
  max_mel_tokens=1815, max_tokens_per_sentence=120).
* ``SaveAudioAdvanced`` (prefix ``audio/ComfyUI``, format ``flac``) —
  2026-12-23 工作流更新：原 ``SaveAudio(audio/IndexTTS2)`` 改为
  ``SaveAudioAdvanced``，前缀与格式逐字照抄新工作流。
* ``XB_VRAM_Cleanup`` (true, true) + ``PlaySound|pysssss``
  (always, 1, notify.mp3).

``xiaoneng_VoiceGen`` folds the ``2.音色生成.json`` canvas workflow
(6 nodes):

* ``Qwen3Loader`` (repo Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign, source
  ModelScope, precision bf16, attention auto, local_model_path
  ``E:\\models\\Qwen3\\Qwen3-TTS-12Hz-1.7B-VoiceDesign``).
* ``Qwen3VoiceDesign`` (text 我是旁白参考音频, the workflow's instruct
  string, language Chinese, seed 620835436593296, randomize).
* ``SaveAudioAdvanced`` (prefix ``audio/ComfyUI``, format ``flac``) —
  2026-12-23 工作流更新：原 ``SaveAudio(audio/QwenTTS)`` 改为
  ``SaveAudioAdvanced``，前缀与格式逐字照抄新工作流。
* ``XB_VRAM_Cleanup`` (true, true) + ``PlaySound|pysssss``
  (always, 1, notify.mp3).

All widget values are taken verbatim from the workflow JSONs
(``2.音色生成.json`` / ``2.音色克隆.json`` 2026-12-23 更新版).  Both nodes
follow the plugin conventions: V3 ``io.ComfyNode``, ``is_output_node=True``,
``hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo]``, Chinese
comments/tooltips, and the built-in ``sound_mode`` / ``sound_volume`` /
``sound_file`` controls wired through ``js/director_play_sound.js``.

播放控件：由 ``js/director_audio_preview.js`` 扩展注入 ``audioUI``
播放控件（``beforeRegisterNodeDef`` 声明 + ``nodeCreated`` 补挂），
执行完成与恢复历史输出时该扩展把已保存音频的 ``/view`` 地址写入控件。
0.20.3 的 ``comfyClass`` 伪装实测无效（前端 ``registerNodeDef`` 先覆盖
``prototype.comfyClass`` 再触发扩展，名单只匹配节点 id），0.20.4 移除。
"""

from __future__ import annotations

import hashlib
import inspect
import logging
import os

import torch
from comfy_api.latest import io, ui

log = logging.getLogger("xiaoneng_director.tts_nodes")


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
def _cleanup_vram(clean_ram: bool = True, clean_vram: bool = True):
    """XB_VRAM_Cleanup equivalent: unload models + gc + soft empty cache."""
    import gc

    import comfy.model_management

    if clean_vram:
        try:
            comfy.model_management.unload_all_models()
        except Exception as error:
            log.warning("[小能语音整合] 卸载模型失败: %s", error)
    if clean_ram:
        gc.collect()
    if clean_vram:
        try:
            comfy.model_management.soft_empty_cache()
        except Exception as error:
            log.warning("[小能语音整合] 清空显存缓存失败: %s", error)
            if torch.cuda.is_available():
                torch.cuda.empty_cache()


def _expand_date_tokens(prefix: str) -> str:
    """Expand ``%date:format%`` tokens server-side (idempotent).

    Same rule as XB_ToolBox ``libs/xb_paths.py``: ``%date:...%`` ->
    formatted now(); unresolvable ``%...%`` tokens are dropped.
    """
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


def _call_registered_node(class_name, **kwargs):
    """feimao-tools `_call_node` pattern: call a registered V3 node by name.

    ``io.ComfyNode`` subclasses carry a ``FUNCTION = "EXECUTE_NORMALIZED"``
    classproperty; the bound method accepts the schema's kwargs.  We filter
    kwargs against the real signature and unwrap ``NodeOutput`` to its args.
    """
    import nodes as comfy_nodes

    try:
        cls = comfy_nodes.NODE_CLASS_MAPPINGS[class_name]
    except KeyError as exc:
        raise RuntimeError(
            f"[小能语音整合] 找不到依赖节点 {class_name}（请确认对应插件已安装）"
        ) from exc
    fn = getattr(cls(), cls.FUNCTION)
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


def _audio_file_options():
    """LoadAudio-style combo options: audio/video files in the input dir."""
    import folder_paths

    input_dir = folder_paths.get_input_directory()
    os.makedirs(input_dir, exist_ok=True)
    files = folder_paths.filter_files_content_types(os.listdir(input_dir), ["audio", "video"])
    return sorted(files)


def _load_audio_dict(audio_name: str):
    """LoadAudio.execute equivalent -> {"waveform": (1, C, N), "sample_rate": int}."""
    import folder_paths
    from comfy_extras.nodes_audio import load

    audio_path = folder_paths.get_annotated_filepath(audio_name)
    waveform, sample_rate = load(audio_path)
    return {"waveform": waveform.unsqueeze(0), "sample_rate": sample_rate}


def _fingerprint_audio_file(audio_name):
    """LoadAudio.fingerprint_inputs equivalent (sha256 of the file bytes)."""
    import folder_paths

    audio_path = folder_paths.get_annotated_filepath(audio_name)
    digest = hashlib.sha256()
    with open(audio_path, "rb") as handle:
        digest.update(handle.read())
    return digest.hexdigest()


def _audio_fingerprint(audio):
    """Cache-busting fingerprint for generated audio (avoids V3 output caching)."""
    try:
        waveform = audio["waveform"]
        shape = tuple(waveform.shape)
        return float(waveform.sum().item()) + shape[0] * 0.001 + shape[1] * 1e-6
    except Exception:
        return float("NaN")


class _XiaonengTTSBase(io.ComfyNode):
    """Shared tail: save audio + VRAM cleanup + notification sound UI."""

    @staticmethod
    def _finalise(audio, save_prefix, cls, clean_ram, clean_vram,
                  sound_mode, sound_volume, sound_file):
        saved = ui.AudioSaveHelper.get_save_audio_ui(
            audio,
            filename_prefix=_expand_date_tokens(save_prefix or "audio/ComfyUI"),
            cls=cls,
            format="flac",
        )
        _cleanup_vram(clean_ram, clean_vram)
        result = saved.as_dict()
        # 前端主预览通道（nodeOutputStore）只认 "images" 键；audioUI 播放控件
        # 由 js/director_audio_preview.js 扩展注入。把同一批已保存结果同时放进
        # "images" 键，让节点下方渲染出 <audio> 播放按钮。
        result["images"] = result.get("audio", [])
        result["text"] = [f"小能语音整合完成：{save_prefix}"]
        result["sound"] = [
            {"mode": sound_mode, "volume": sound_volume, "file": sound_file}
        ]
        return result


# ---------------------------------------------------------------------------
# xiaoneng_VoiceClone — IndexTTS2 音色克隆（吸收 2.音色克隆.json）
# ---------------------------------------------------------------------------
class xiaoneng_VoiceClone(_XiaonengTTSBase):
    """IndexTTS2 voice cloning folded into a single node.

    Absorbs the ``2.音色克隆.json`` chain: download/load IndexTTS-2 ->
    reference voice (input-dir combo, default ``陆雪琪.mp3``) ->
    indexTTSGenerateSimple (workflow text verbatim) -> SaveAudio ->
    VRAM cleanup + notification sound.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="xiaoneng_VoiceClone",
            display_name="小能·音色克隆",
            category="xiaoneng/语音整合",
            description=(
                "IndexTTS2 音色克隆整合节点：下载/加载 IndexTTS-2 模型，用参考音频"
                "克隆音色并合成台词，音频自动保存到 output。"
                "吸收自工作流「2.音色克隆」：模型加载 + 参考音频 + 合成 + 保存 + 清理 + 提示音。"
            ),
            is_output_node=True,
            inputs=[
                io.String.Input(
                    "text",
                    multiline=True,
                    default="我没有更大的心愿了，我只想跟我的明天永远在一起，直到天荒地老，海枯石烂，永不分离。",
                    tooltip="合成文本（逐字照抄原工作流）。支持停顿格式：-2s-（停 2 秒）、-0.5s-（停 0.5 秒）。",
                ),
                io.Combo.Input(
                    "reference_voice",
                    options=_audio_file_options(),
                    default="陆雪琪.mp3",
                    upload=io.UploadType.audio,
                    tooltip="参考音色（原工作流 LoadAudio 选择「陆雪琪.mp3」）；可用输入框右侧按钮直接上传音频。",
                ),
                io.Combo.Input(
                    "download_from",
                    options=["huggingface", "modelscope"],
                    default="huggingface",
                    tooltip="IndexTTS-2 模型下载源（原工作流 huggingface）。",
                ),
                io.Int.Input(
                    "seed",
                    default=4242950432,
                    min=0,
                    max=2 ** 32 - 1,
                    control_after_generate=True,
                    tooltip="随机种子（原工作流 4242950432，每次执行后自增）。",
                ),
                io.String.Input(
                    "save_prefix",
                    default="audio/ComfyUI",
                    tooltip="保存前缀（原工作流 SaveAudioAdvanced filename_prefix），支持 %date:...% 令牌。",
                ),
                io.Boolean.Input(
                    "clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                    tooltip="完成后执行 Python 垃圾回收（原工作流 XB_VRAM_Cleanup clean_ram=true）。",
                ),
                io.Boolean.Input(
                    "clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                    tooltip="完成后卸载模型并清空显存缓存（原工作流 XB_VRAM_Cleanup clean_vram=true）。",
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
                io.Audio.Output(display_name="audio"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
        )

    @classmethod
    def fingerprint_inputs(cls, reference_voice, seed):
        # 参考音频内容或种子变化 → 重新执行；音频文件用 sha256 指纹。
        return (_fingerprint_audio_file(reference_voice), int(seed))

    @classmethod
    def execute(cls, text, reference_voice="陆雪琪.mp3", download_from="huggingface",
                seed=4242950432, save_prefix="audio/ComfyUI",
                clean_ram=True, clean_vram=True,
                sound_mode="always", sound_volume=1.0, sound_file="notify.mp3"):
        import nodes as comfy_nodes

        # ① 下载/加载 IndexTTS-2（原工作流 easy downloadIndexTTSAndLoadModel）
        from .xiaoneng_image_nodes import _emit_image_progress

        _emit_image_progress("model_load", "模型加载", msg="IndexTTS-2")
        (indextts_model,) = _call_registered_node(
            "easy downloadIndexTTSAndLoadModel",
            model="IndexTTS-2",
            download_from=download_from,
        )

        # ② 参考音频（原工作流 LoadAudio「陆雪琪.mp3」→ reference_audio 槽）
        reference_audio = _load_audio_dict(reference_voice)

        # ③ 合成（原工作流 easy indexTTSGenerateSimple：文本逐字照抄；
        #    unload_model=true；种子默认 4242950432。
        #    Simple 节点内部硬编码的 9 个采样参数由 indexTTS2Generate.execute 默认值承接。）
        _emit_image_progress("generate", "生成进度", msg="IndexTTS-2 音色克隆")
        audio = _call_registered_node(
            "easy indexTTSGenerateSimple",
            indextts_model=indextts_model,
            text=text,
            unload_model=True,
            seed=int(seed),
            reference_audio=reference_audio,
        )[0]

        # ④⑤⑥ 保存 + 显存清理 + 提示音（原工作流 SaveAudioAdvanced / XB_VRAM_Cleanup / PlaySound）
        _emit_image_progress("save", "保存输出", msg=save_prefix)
        ui = cls._finalise(audio, save_prefix, cls, clean_ram, clean_vram,
                           sound_mode, sound_volume, sound_file)
        _emit_image_progress("done", "生成完成", phase="done")
        return io.NodeOutput(audio, ui=ui)


# ---------------------------------------------------------------------------
# xiaoneng_VoiceGen — Qwen3-TTS 自定义音色（吸收 2.音色生成.json）
# ---------------------------------------------------------------------------
class xiaoneng_VoiceGen(_XiaonengTTSBase):
    """Qwen3-TTS voice design folded into a single node.

    Absorbs the ``2.音色生成.json`` chain: Qwen3Loader ->
    Qwen3VoiceDesign (workflow text/instruct/language/seed verbatim) ->
    SaveAudio -> VRAM cleanup + notification sound.
    """

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="xiaoneng_VoiceGen",
            display_name="小能·自定义音色",
            category="xiaoneng/语音整合",
            description=(
                "Qwen3-TTS 自定义音色整合节点：加载 VoiceDesign 模型，用自然语言描述"
                "设计音色并合成语音，音频自动保存到 output。"
                "吸收自工作流「2.音色生成」：模型加载 + 音色设计 + 保存 + 清理 + 提示音。"
            ),
            is_output_node=True,
            inputs=[
                io.String.Input(
                    "text",
                    multiline=True,
                    default="我是旁白参考音频",
                    tooltip="合成文本（逐字照抄原工作流）。",
                ),
                io.String.Input(
                    "instruct",
                    multiline=True,
                    default=("香港TVB，Middle-aged male voice, Deep, Calm, Storytelling, "
                             "a low, unhurried storyteller voice with a measured speaking rate "
                             "and a suspenseful pause at the end of each line."),
                    tooltip="音色描述指令（逐字照抄原工作流）。",
                ),
                io.Combo.Input(
                    "language",
                    options=["Auto", "Chinese", "English", "Japanese", "Korean", "German",
                             "French", "Russian", "Portuguese", "Spanish", "Italian"],
                    default="Chinese",
                    tooltip="合成语言（原工作流 Chinese）。",
                ),
                io.Combo.Input(
                    "repo_id",
                    options=list(_qwen3_model_ids()),
                    default="Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
                    tooltip="Qwen3-TTS 模型仓库（原工作流 Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign）。",
                ),
                io.Combo.Input(
                    "source",
                    options=["HuggingFace", "ModelScope"],
                    default="ModelScope",
                    tooltip="模型下载源（原工作流 ModelScope）。",
                ),
                io.Combo.Input(
                    "precision",
                    options=["fp16", "bf16", "fp32"],
                    default="bf16",
                    tooltip="模型精度（原工作流 bf16）。",
                ),
                io.Combo.Input(
                    "attention",
                    options=["auto", "flash_attention_2", "sdpa", "eager"],
                    default="auto",
                    tooltip="注意力实现（原工作流 auto）。",
                ),
                io.String.Input(
                    "local_model_path",
                    default="E:\\models\\Qwen3\\Qwen3-TTS-12Hz-1.7B-VoiceDesign",
                    tooltip="本地模型路径（默认 E:\\models\\Qwen3 下 VoiceDesign；目录不存在时自动下载到 models/Qwen3-TTS）。",
                ),
                io.Int.Input(
                    "seed",
                    default=620835436593296,
                    min=1,
                    max=0xFFFFFFFFFFFFFFFF,
                    control_after_generate=True,
                    tooltip="随机种子（原工作流 620835436593296，每次执行后随机）。",
                ),
                io.String.Input(
                    "save_prefix",
                    default="audio/ComfyUI",
                    tooltip="保存前缀（原工作流 SaveAudioAdvanced filename_prefix），支持 %date:...% 令牌。",
                ),
                io.Boolean.Input(
                    "clean_ram", default=True, label_on="内存清理", label_off="内存清理",
                    tooltip="完成后执行 Python 垃圾回收（原工作流 XB_VRAM_Cleanup clean_ram=true）。",
                ),
                io.Boolean.Input(
                    "clean_vram", default=True, label_on="显存清理", label_off="显存清理",
                    tooltip="完成后卸载模型并清空显存缓存（原工作流 XB_VRAM_Cleanup clean_vram=true）。",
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
                io.Audio.Output(display_name="audio"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
        )

    @classmethod
    def execute(cls, text, instruct, language="Chinese",
                repo_id="Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",
                source="ModelScope", precision="bf16", attention="auto",
                local_model_path="E:\\models\\Qwen3\\Qwen3-TTS-12Hz-1.7B-VoiceDesign",
                seed=620835436593296, save_prefix="audio/ComfyUI",
                clean_ram=True, clean_vram=True,
                sound_mode="always", sound_volume=1.0, sound_file="notify.mp3"):
        # ① 加载模型（原工作流 Qwen3Loader：repo_id/source/precision/attention/local_model_path）
        from .xiaoneng_image_nodes import _emit_image_progress

        _emit_image_progress("model_load", "模型加载", msg=repo_id)
        (qwen_model,) = _call_registered_node(
            "Qwen3Loader",
            repo_id=repo_id,
            source=source,
            precision=precision,
            attention=attention,
            local_model_path=local_model_path or "",
        )

        # ② 音色设计合成（原工作流 Qwen3VoiceDesign；seed 逐字照抄）
        _emit_image_progress("generate", "生成进度", msg=f"Qwen3-TTS · {language}")
        torch.manual_seed(int(seed))
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(int(seed))
        gen_lang = language if language != "Auto" else None
        wavs, sr = qwen_model.generate_voice_design(text=text, language=gen_lang, instruct=instruct)
        audio = _qwen3_convert_audio(wavs[0], sr)

        # ③④⑤ 保存 + 显存清理 + 提示音（原工作流 SaveAudioAdvanced / XB_VRAM_Cleanup / PlaySound）
        _emit_image_progress("save", "保存输出", msg=save_prefix)
        ui = cls._finalise(audio, save_prefix, cls, clean_ram, clean_vram,
                           sound_mode, sound_volume, sound_file)
        _emit_image_progress("done", "生成完成", phase="done")
        return io.NodeOutput(audio, ui=ui)


# ---------------------------------------------------------------------------
# Qwen3-TTS plugin helpers (imported lazily so the plugin stays optional)
# ---------------------------------------------------------------------------
def _qwen3_model_ids():
    """List the Qwen3-TTS repo ids offered by the comfyui-qwen3-tts plugin."""
    import nodes as comfy_nodes

    cls = comfy_nodes.NODE_CLASS_MAPPINGS.get("Qwen3Loader")
    if cls is None:
        log.warning("[小能语音整合] 未找到 comfyui-qwen3-tts 插件，repo_id 下拉只含默认项")
        return ["Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"]
    try:
        spec = cls.INPUT_TYPES()
        options = spec["required"]["repo_id"][0]
        if isinstance(options, (list, tuple)) and options:
            return list(options)
    except Exception:
        pass
    return ["Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"]


def _qwen3_convert_audio(wav, sr):
    """Qwen3VoiceDesign's convert_audio equivalent -> ComfyUI audio dict."""
    if isinstance(wav, __import__("numpy").ndarray):
        import numpy as np

        wav_np = wav
    elif isinstance(wav, torch.Tensor):
        wav_np = wav.detach().cpu().numpy()
    else:
        wav_np = np.asarray(wav)
    if wav_np.ndim == 1:
        wav_np = wav_np.reshape(1, -1)
    waveform = torch.from_numpy(wav_np.astype("float32"))
    if waveform.dim() == 2:
        waveform = waveform.unsqueeze(0)  # (1, C, N)
    return {"waveform": waveform, "sample_rate": int(sr)}
