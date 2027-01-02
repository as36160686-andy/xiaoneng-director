"""小能导演台 · 视频剪辑模块后端 API（v0.33.0）。

提供「视频剪辑」板块所需的四个接口：
  · GET  /xiaoneng-director/edit/list    扫描输出目录里的视频（含项目目录，
                                          因为打开项目后 ComfyUI 输出目录会切到项目目录）
  · POST /xiaoneng-director/edit/import  multipart 上传本地视频入库
  · POST /xiaoneng-director/edit/delete  删除某个视频文件
  · POST /xiaoneng-director/edit/cut     用 ffmpeg 按起止秒裁切片段（可选能力）

所有路径都限制在 ComfyUI output 目录内，避免越界读写。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
from pathlib import Path

from aiohttp import web
from server import PromptServer

from director_physical_delete import UnsafeDeletePath, delete_file

log = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv", ".avi"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS
_IMPORT_DIR = "video/imported"
_CUT_DIR = "video/cuts"
LANG_NAME = {"zh": "中文", "en": "英语", "ja": "日语", "ko": "韩语"}
_WHISPER_CACHE: dict[str, object] = {}
_LAST_MIX_ERR = ""


def _get_whisper(model_name: str):
    """faster-whisper 模型缓存（首次使用自动下载权重）。"""
    if model_name not in _WHISPER_CACHE:
        from faster_whisper import WhisperModel  # noqa: PLC0415
        _WHISPER_CACHE[model_name] = WhisperModel(model_name, device="cpu", compute_type="int8")
    return _WHISPER_CACHE[model_name]


def _mix_wav(videos: list[dict], audios: list[dict], mode: str, ffmpeg: str) -> Path | None:
    """把时间线各片段音频按 at/顺序混成一条 16k 单声道 wav，供语音识别。"""
    cmd: list[str] = [ffmpeg, "-y"]
    inputs: list[tuple[int, list[str]]] = []
    parts: list[str] = []
    alabs: list[str] = []
    idx = 0
    cum_v = 0.0
    cum_a = 0.0
    for v in videos:
        src = _safe_rel(str(v["rel"]))
        i = idx
        if src is not None:
            inputs.append((i, ["-ss", f"{float(v.get('in') or 0):.3f}",
                               "-to", f"{float(v.get('out') or 0):.3f}", "-i", str(src)]))
            idx += 1
        d = max(0.1, float(v.get("out") or 0) - float(v.get("in") or 0))
        at = float(v.get("at") or 0) if mode != "pack" else cum_v
        cum_v += d
        if src is not None and _has_audio(src):
            vol = max(0.0, min(2.0, float(v.get("vol") or 1)))
            ms = int(round(at * 1000))
            parts.append(f"[{i}:a]asetpts=PTS-STARTPTS,volume={vol:.2f},adelay=delays={ms}:all=1[mv{i}]")
            alabs.append(f"mv{i}")
    for a in audios:
        src = _safe_rel(str(a["rel"]))
        i = idx
        if src is not None:
            inputs.append((i, ["-ss", f"{float(a.get('in') or 0):.3f}",
                               "-to", f"{float(a.get('out') or 0):.3f}", "-i", str(src)]))
            idx += 1
        d = max(0.1, float(a.get("out") or 0) - float(a.get("in") or 0))
        at = float(a.get("at") or 0) if mode != "pack" else cum_a
        cum_a += d
        if src is not None and _has_audio(src):
            vol = max(0.0, min(2.0, float(a.get("vol") or 1)))
            ms = int(round(at * 1000))
            parts.append(f"[{i}:a]asetpts=PTS-STARTPTS,volume={vol:.2f},adelay=delays={ms}:all=1[ma{i}]")
            alabs.append(f"ma{i}")
    if not alabs:
        return None
    for _, args in inputs:
        cmd += args
    parts.append("".join(f"[{x}]" for x in alabs) + f"amix=inputs={len(alabs)}:normalize=0:duration=longest[amix]")
    cut_dir = _out_root() / _CUT_DIR
    cut_dir.mkdir(parents=True, exist_ok=True)
    wav = cut_dir / "_subs_mix.wav"
    cmd += ["-filter_complex", ";".join(parts), "-map", "[amix]", "-ar", "16000", "-ac", "1", str(wav)]
    proc = subprocess.run(cmd, capture_output=True, timeout=600, cwd=str(_out_root()))
    global _LAST_MIX_ERR
    _LAST_MIX_ERR = (proc.stderr or b"").decode("utf-8", "replace")[-400:]
    return wav if proc.returncode == 0 and wav.exists() else None


async def _translate_cues(cues: list[dict], lang: str, api: dict) -> list[dict]:
    """用 Agent API 把识别结果整批翻译为目标语言。"""
    from .director_agent_api import _call_llm, _resolved_llm_api  # noqa: PLC0415
    numbered = "\n".join(f"{i + 1}. {c['text']}" for i, c in enumerate(cues))
    prompt = (
        "把以下字幕逐行翻译为" + LANG_NAME.get(lang, lang) + "。\n"
        "保持编号与行数一一对应，只输出一个 JSON 字符串数组，不要任何解释。\n" + numbered
    )
    content = await _call_llm(api, [{"role": "user", "content": prompt}])
    m = re.search(r"\[.*\]", content, re.S)
    arr = json.loads(m.group(0)) if m else []
    if isinstance(arr, list) and len(arr) == len(cues):
        for c, t in zip(cues, arr):
            if isinstance(t, str) and t.strip():
                c["text"] = t.strip()
    return cues


def _out_root() -> Path:
    try:
        import folder_paths  # noqa: PLC0415
        return Path(folder_paths.output_directory)
    except Exception:  # pragma: no cover - 兜底
        return Path(__file__).parent.parent / "output"


def _safe_rel(rel: str) -> Path | None:
    """把相对路径解析到 output 目录内；越界返回 None。"""
    root = _out_root().resolve()
    target = (root / str(rel).replace("\\", "/")).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target


def _rel_under(path: Path, root: Path | None = None) -> str:
    """path 相对输出根的路径；两侧都 resolve，兼容盘符 junction（如 D:\\DSH → E:\\…\\workspace）。"""
    r = (root or _out_root()).resolve()
    try:
        return path.relative_to(r).as_posix()
    except ValueError:
        return path.resolve().relative_to(r).as_posix()


def _item(path: Path, root: Path | None = None) -> dict:
    rel = _rel_under(path, root)
    sub, _, name = rel.rpartition("/")
    stat = path.stat()
    return {
        "name": path.name,
        "rel": rel,
        "url": f"/view?type=output&filename={name}&subfolder={sub}",
        "size": stat.st_size,
        "mtime": int(stat.st_mtime),
        "audio": path.suffix.lower() in AUDIO_EXTS,
    }


def _scan() -> list[dict]:
    root = _out_root()
    items: list[Path] = []
    video_dir = root / "video"
    if video_dir.is_dir():
        for p in sorted(video_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in MEDIA_EXTS:
                items.append(p)
    for p in sorted(root.glob("*.mp4")):
        items.append(p)
    audio_dir = root / "audio"
    if audio_dir.is_dir():
        for p in sorted(audio_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in MEDIA_EXTS:
                items.append(p)
    for p in sorted(root.iterdir()):
        if p.is_file() and p.suffix.lower() in MEDIA_EXTS and p not in items:
            items.append(p)
    seen: set[str] = set()
    out = []
    for p in items:
        try:
            item = _item(p, root)
        except ValueError:
            # 跨盘符残留路径（项目搬移后旧绝对路径混入）直接跳过
            continue
        if item["rel"] in seen:
            continue
        seen.add(item["rel"])
        out.append(item)
    out.sort(key=lambda x: (-x["mtime"], x["name"]))
    return out


def _wav_rms(path: Path) -> float:
    """16k 单声道 s16le WAV 的归一化 RMS，用于判断 VAD 全滤是否误杀。"""
    import array  # noqa: PLC0415
    import wave  # noqa: PLC0415
    try:
        with wave.open(str(path), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
        arr = array.array("h")
        arr.frombytes(raw[:len(raw) - len(raw) % 2])
        if not arr:
            return 0.0
        return (sum(int(x) * int(x) for x in arr) / len(arr)) ** 0.5 / 32768.0
    except Exception:  # pragma: no cover
        return 0.0


@PromptServer.instance.routes.get("/xiaoneng-director/edit/list")
async def xnd_edit_list(_request: web.Request) -> web.Response:
    try:
        return web.json_response({"ok": True, "items": _scan()})
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit list failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/edit/import")
async def xnd_edit_import(request: web.Request) -> web.Response:
    try:
        reader = await request.multipart()
        field = None
        while True:
            part = await reader.next()
            if part is None:
                break
            if getattr(part, "name", "") == "file":
                field = part
                break
        if field is None:
            return web.json_response({"ok": False, "error": "缺少 file 字段"}, status=400)
        name = Path(str(field.filename or "import.mp4")).name
        if Path(name).suffix.lower() not in MEDIA_EXTS:
            return web.json_response({"ok": False, "error": f"不支持的媒体格式：{name}"}, status=400)
        dest_dir = _out_root() / _IMPORT_DIR
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / name
        counter = 1
        while dest.exists():
            dest = dest_dir / f"{Path(name).stem}_{counter}{Path(name).suffix}"
            counter += 1
        data = await field.read(decode=False)
        dest.write_bytes(data)
        return web.json_response({"ok": True, "item": _item(dest)})
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit import failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/edit/delete")
async def xnd_edit_delete(request: web.Request) -> web.Response:
    try:
        body = await request.json()
        rel = str(body.get("rel") or "")
        target = _safe_rel(rel)
        if target is None or not target.is_file():
            return web.json_response({"ok": False, "error": f"文件不存在：{rel}"}, status=404)
        outcome = delete_file(target, _out_root().resolve())
        if not outcome["ok"]:
            return web.json_response({
                "ok": False,
                "error": f"物理删除失败：{outcome['error']}",
                "failed": [{"path": rel, "error": outcome["error"]}],
            }, status=500)
        return web.json_response({"ok": True, "deleted": rel})
    except UnsafeDeletePath as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit delete failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/edit/cut")
async def xnd_edit_cut(request: web.Request) -> web.Response:
    try:
        body = await request.json()
        src = _safe_rel(str(body.get("rel") or ""))
        if src is None or not src.is_file():
            return web.json_response({"ok": False, "error": "源视频不存在"}, status=404)
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return web.json_response(
                {"ok": False, "error": "本机未找到 ffmpeg，无法裁切片段。"}, status=501
            )
        start = max(0.0, float(body.get("start") or 0))
        end = float(body.get("end") or 0)
        if end <= start:
            return web.json_response({"ok": False, "error": "结束时间必须大于开始时间"}, status=400)
        cut_dir = _out_root() / _CUT_DIR
        cut_dir.mkdir(parents=True, exist_ok=True)
        out = cut_dir / f"{src.stem}_cut_{int(start)}-{int(end)}.mp4"
        cmd = [
            ffmpeg, "-y", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
            "-i", str(src), "-c", "copy", str(out),
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=600)
        if proc.returncode != 0 or not out.exists():
            tail = (proc.stderr or b"").decode("utf-8", "replace")[-400:]
            return web.json_response({"ok": False, "error": "ffmpeg 裁切失败：" + tail}, status=500)
        return web.json_response({"ok": True, "item": _item(out)})
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit cut failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.get("/xiaoneng-director/edit/thumb")
async def xnd_edit_thumb(request: web.Request) -> web.Response:
    """视频轨片段缩略图：ffmpeg 抽帧（默认第 1 秒），按 rel 哈希缓存到 output/video/.thumbs。"""
    try:
        rel = str(request.query.get("rel") or "")
        src = _safe_rel(rel)
        if src is None or not src.is_file():
            return web.Response(status=404, text="not found")
        at = float(request.query.get("at") or 1.0)
        cache = _thumb_file(rel, src, at)
        if cache is None:
            return web.Response(status=500, text="thumb failed")
        return web.FileResponse(str(cache), headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Type": "image/jpeg",
        })
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit thumb failed")
        return web.Response(status=500, text=str(exc))


def _thumb_file(rel: str, src: Path, at: float) -> Path | None:
    """抽单帧并缓存；返回缓存路径，失败返回 None。"""
    import hashlib  # noqa: PLC0415
    cache_dir = _out_root() / "video" / ".thumbs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]
    cache = cache_dir / f"{digest}_{int(at)}.jpg"
    if cache.exists():
        return cache
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    subprocess.run(
        [ffmpeg, "-y", "-ss", f"{max(0.0, at):.3f}", "-i", str(src),
         "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "4", str(cache)],
        capture_output=True, timeout=60,
    )
    return cache if cache.exists() else None


def _probe_duration(src: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(src)],
        capture_output=True, timeout=60,
    )
    try:
        return float((proc.stdout or b"").decode().strip() or 0)
    except ValueError:
        return 0.0


@PromptServer.instance.routes.get("/xiaoneng-director/edit/strip")
async def xnd_edit_strip(request: web.Request) -> web.Response:
    """时间线胶片条：沿源片时长均匀抽 n 帧，返回缩略图 URL 列表（lossless-cut 同款 filmstrip）。"""
    try:
        rel = str(request.query.get("rel") or "")
        src = _safe_rel(rel)
        if src is None or not src.is_file():
            return web.json_response({"ok": False, "error": "not found"}, status=404)
        n = max(2, min(16, int(request.query.get("n") or 8)))
        dur = _probe_duration(src)
        if dur <= 0:
            return web.json_response({"ok": True, "urls": []})
        urls = []
        for i in range(n):
            at = (dur * (i + 0.5)) / n
            cache = _thumb_file(rel, src, at)
            if cache is not None:
                urls.append(f"/xiaoneng-director/edit/thumb?rel={urllib.parse.quote(rel)}&at={int(at)}")
        return web.json_response({"ok": True, "urls": urls})
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit strip failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.get("/xiaoneng-director/edit/wave")
async def xnd_edit_wave(request: web.Request) -> web.Response:
    """音频波形峰值：ffmpeg 解码单声道 8kHz PCM → RMS 峰值数组（0~1），按文件缓存。"""
    try:
        rel = str(request.query.get("rel") or "")
        src = _safe_rel(rel)
        if src is None or not src.is_file():
            return web.json_response({"ok": False, "error": "not found"}, status=404)
        buckets = max(32, min(512, int(request.query.get("buckets") or 240)))
        stat = src.stat()
        import hashlib  # noqa: PLC0415
        cache_dir = _out_root() / "video" / ".thumbs"
        cache_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha1(f"{rel}|{stat.st_mtime_ns}|{stat.st_size}".encode()).hexdigest()[:16]
        cache = cache_dir / f"wave_{digest}.json"
        if cache.exists():
            return web.json_response({"ok": True, "peaks": json.loads(cache.read_text(encoding="utf-8"))})
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return web.json_response({"ok": False, "error": "no ffmpeg"}, status=501)
        proc = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "8000",
             "-f", "s16le", "-"],
            capture_output=True, timeout=300,
        )
        raw = proc.stdout or b""
        if len(raw) < 2:
            return web.json_response({"ok": True, "peaks": [], "hasAudio": False})
        import array  # noqa: PLC0415
        samples = array.array("h")
        samples.frombytes(raw[: len(raw) // 2 * 2])
        per = max(1, len(samples) // buckets)
        peaks = []
        top = 1
        for b in range(buckets):
            chunk = samples[b * per:(b + 1) * per]
            if not chunk:
                peaks.append(0.0)
                continue
            rms = (sum(s * s for s in chunk) / len(chunk)) ** 0.5
            peaks.append(rms)
            top = max(top, rms)
        peaks = [round(min(1.0, p / top), 3) for p in peaks]
        cache.write_text(json.dumps(peaks), encoding="utf-8")
        return web.json_response({"ok": True, "peaks": peaks, "hasAudio": True})
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit wave failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


# 滤镜预设 → ffmpeg eq/colorbalance/colorchannelmixer/vignette 表达式（与前端 FILTERS 对应）
_EQ = {
    "bw": "eq=saturation=0",
    "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
    "vivid": "eq=saturation=1.4:contrast=1.1",
    "night": "eq=brightness=-0.08:saturation=0.8",
    "hk_film": ("eq=contrast=1.14:saturation=1.22:brightness=0.02,"
                "colorbalance=rs=0.06:gs=0.01:bs=-0.06:rm=0.04:gm=0.02:bm=-0.03,"
                "rh=0.08:gh=0.02:bh=-0.08,vignette=PI/5"),
    "shaw": ("eq=contrast=1.22:saturation=1.38:brightness=0.02,"
             "colorbalance=rs=0.10:gs=0.03:bs=-0.10:rm=0.06:gm=0.02:bm=-0.06,"
             "rh=0.12:gh=0.04:bh=-0.10,vignette=PI/4.5"),
    "wong": ("eq=contrast=1.18:saturation=1.32:brightness=-0.10,"
             "colorbalance=rs=0.05:gs=-0.02:bs=0.09:rm=0.03:gm=0.01:bm=0.05,"
             "rh=0.06:gh=0.01:bh=0.09,vignette=PI/4.8"),
    "zhang": ("eq=contrast=1.22:saturation=1.55:brightness=0.03,"
              "colorbalance=rs=0.05:gs=0.02:bs=-0.04:rm=0.03:gm=0.01:bm=-0.02"),
    "film_retro": ("colorchannelmixer=.42:.70:.16:0:.36:.62:.14:0:.28:.48:.11,"
                   "eq=contrast=.92:saturation=.85:brightness=0.03,vignette=PI/5.5"),
    "teal_orange": ("eq=contrast=1.12:saturation=1.22,"
                    "colorbalance=rs=0.08:gs=0.02:bs=-0.09:rm=0.04:gm=0.01:bm=-0.05,"
                    "rh=0.09:gh=0.02:bh=-0.10,vignette=PI/5"),
    "noir": "eq=saturation=0:contrast=1.45:brightness=-0.10,vignette=PI/4.5",
    "cyber": ("eq=contrast=1.22:saturation=1.55:brightness=-0.04,"
              "colorbalance=rs=0.10:gs=-0.02:bs=0.12:rm=0.05:gm=0.01:bm=0.08,"
              "rh=0.07:gh=0.00:bh=0.12,vignette=PI/5"),
    "jp_fresh": "eq=brightness=0.08:contrast=.90:saturation=.92,colorbalance=rs=0.03:gs=0.01:bs=0.02",
    "western": ("colorchannelmixer=.49:.72:.16:0:.40:.64:.13:0:.30:.50:.12,"
                "eq=contrast=1.12:saturation=1.10:brightness=0.02,vignette=PI/5"),
    "suspense": ("eq=brightness=-0.12:contrast=1.20:saturation=.78,"
                 "colorbalance=rs=-0.05:gs=0.00:bs=0.09:rm=-0.03:bm=0.05,"
                 "rh=-0.04:bh=0.08,vignette=PI/4.5"),
    "dream": ("eq=contrast=.88:saturation=1.08:brightness=0.08,"
              "colorbalance=rs=0.04:gs=0.01:bs=0.04"),
}


def _trans_entry(entry) -> tuple[str, float, float]:
    """兼容旧格式（字符串 / {name,d}）与新格式（{name,d,delay}）。"""
    if isinstance(entry, dict):
        name = str(entry.get("name") or "fade")
        d = float(entry.get("d") or 0)
        delay = max(0.0, float(entry.get("delay") or 0))
    else:
        name = "fade"
        d = float(entry or 0)
        delay = 0.0
    if name == "none":
        return "none", 0.0, 0.0
    return name, max(0.0, d), delay


def _srt_text(cues: list[dict]) -> str:
    def stamp(sec: float) -> str:
        ms = int(round(float(sec) * 1000))
        h, rem = divmod(ms, 3600000)
        m, rem = divmod(rem, 60000)
        s, ms = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = []
    for i, cue in enumerate(cues, 1):
        blocks.append(f"{i}\n{stamp(cue.get('start', 0))} --> {stamp(cue.get('end', 0))}\n{cue.get('text', '')}\n")
    return "\n".join(blocks)


def _has_audio(src: Path) -> bool:
    """源文件是否含音频流（按路径+mtime 缓存）。"""
    try:
        stat = src.stat()
        import hashlib  # noqa: PLC0415
        cache_dir = _out_root() / "video" / ".thumbs"
        cache_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha1(f"{src}|{stat.st_mtime_ns}".encode()).hexdigest()[:16]
        flag = cache_dir / f"aud_{digest}.txt"
        if flag.exists():
            return flag.read_text(encoding="utf-8") == "1"
        ffprobe = shutil.which("ffprobe")
        has = False
        if ffprobe:
            proc = subprocess.run(
                [ffprobe, "-v", "error", "-select_streams", "a",
                 "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(src)],
                capture_output=True, timeout=60,
            )
            has = bool((proc.stdout or b"").strip())
        flag.write_text("1" if has else "0", encoding="utf-8")
        return has
    except Exception:  # pragma: no cover
        return True


def _probe_size(src: Path) -> tuple[int, int, str]:
    """首帧视频的分辨率与帧率，供空隙黑场填充对齐。"""
    try:
        proc = subprocess.run(
            [shutil.which("ffprobe"), "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(src)],
            capture_output=True, timeout=60,
        )
        parts = (proc.stdout or b"").decode().strip().split(",")
        w, h = int(parts[0]), int(parts[1])
        fps = parts[2] if len(parts) > 2 else "24"
        if "/" in fps:
            num, den = fps.split("/")
            fps = f"{float(num) / max(1.0, float(den)):.6f}".rstrip("0").rstrip(".")
        return w, h, fps
    except Exception:  # pragma: no cover
        return 1280, 720, "24"


async def _export_free(videos, audios, subs, trans, filt, ffmpeg):
    """snap/free 放置导出：按 at 排序、空隙补黑场+静音、adelay 定位混音。"""
    vsorted = sorted(videos, key=lambda v: float(v.get("at") or 0))
    asorted = sorted(audios, key=lambda a: float(a.get("at") or 0))
    first = _safe_rel(str(vsorted[0]["rel"]))
    w, h, fps = _probe_size(first) if first is not None else (1280, 720, "24")
    cmd: list[str] = [ffmpeg, "-y"]
    for v in vsorted:
        src = _safe_rel(str(v["rel"]))
        cmd += ["-ss", f"{float(v.get('in') or 0):.3f}", "-to", f"{float(v.get('out') or 0):.3f}", "-i", str(src)]
    n_v = len(vsorted)
    for a in asorted:
        src = _safe_rel(str(a["rel"]))
        cmd += ["-ss", f"{float(a.get('in') or 0):.3f}", "-to", f"{float(a.get('out') or 0):.3f}", "-i", str(src)]
    sub_path: Path | None = None
    if subs:
        cut_dir = _out_root() / _CUT_DIR
        cut_dir.mkdir(parents=True, exist_ok=True)
        sub_path = cut_dir / "_timeline_subs.srt"
        sub_path.write_text(_srt_text(subs), encoding="utf-8")
        cmd += ["-i", str(sub_path)]
    # 段序列：vclip 之间若 at 有空隙则插黑场填充段
    segs: list[dict] = []
    cursor = 0.0
    ci = -1
    for i, v in enumerate(vsorted):
        at = float(v.get("at") or 0)
        d = max(0.1, float(v.get("out") or 0) - float(v.get("in") or 0))
        if at > cursor + 0.02:
            segs.append({"kind": "gap", "dur": at - cursor})
        ci += 1
        segs.append({"kind": "vclip", "vi": i, "ci": ci, "d": d})
        cursor = max(cursor, at) + d
    gi = n_v + len(asorted) + (1 if sub_path is not None else 0)
    parts: list[str] = []
    eq = _EQ.get(filt)
    vlabels: list[str] = []
    for k, s in enumerate(segs):
        if s["kind"] == "gap":
            cmd += ["-f", "lavfi", "-t", f"{s['dur']:.3f}", "-i", f"color=c=black:s={w}x{h}:r={fps}"]
            parts.append(f"[{gi}:v]setpts=PTS-STARTPTS[vs{k}]")
            gi += 1
        else:
            chain = f"[{s['vi']}:v]setpts=PTS-STARTPTS"
            if eq:
                chain += "," + eq
            chain += f"[vs{k}]"
            parts.append(chain)
        vlabels.append(f"vs{k}")
    acc = vlabels[0]
    cum = segs[0].get("d", 0.0)
    for k in range(1, len(segs)):
        cur = segs[k]
        prev = segs[k - 1]
        dur_k = cur.get("d", cur.get("dur", 0.0))
        tname, d = "none", 0.0
        delay = 0.0
        if cur["kind"] == "vclip" and prev["kind"] == "vclip" and cur["ci"] >= 1:
            tname, d, delay = _trans_entry(trans[cur["ci"] - 1] if cur["ci"] - 1 < len(trans) else None)
        if d > 0 and delay > 0:
            parts.append(f"[{acc}]tpad=stop_mode=clone:stop_duration={delay:.3f}[tp{k}]")
            acc = f"tp{k}"
            cum += delay
        if d > 0:
            offset = max(0.0, cum - d)
            parts.append(f"[{acc}][vs{k}]xfade=transition={tname}:duration={d:.3f}:offset={offset:.3f}[xf{k}]")
            cum = offset + dur_k
            acc = f"xf{k}"
        else:
            parts.append(f"[{acc}][vs{k}]concat=n=2:v=1:a=0[cc{k}]")
            cum += dur_k
            acc = f"cc{k}"
    v_out = acc
    # 音频：每路 adelay 到各自 at，amix 混音（normalize=0 保电平）
    alabs: list[str] = []
    for i, v in enumerate(vsorted):
        src = _safe_rel(str(v["rel"]))
        if src is None or not _has_audio(src):
            continue
        vol = max(0.0, min(2.0, float(v.get("vol") or 1)))
        ms = int(round(float(v.get("at") or 0) * 1000))
        parts.append(f"[{i}:a]asetpts=PTS-STARTPTS,volume={vol:.2f},adelay=delays={ms}:all=1[av{i}]")
        alabs.append(f"av{i}")
    for j, a in enumerate(asorted):
        vol = max(0.0, min(2.0, float(a.get("vol") or 1)))
        ms = int(round(float(a.get("at") or 0) * 1000))
        parts.append(f"[{n_v + j}:a]asetpts=PTS-STARTPTS,volume={vol:.2f},adelay=delays={ms}:all=1[aw{j}]")
        alabs.append(f"aw{j}")
    a_out = None
    if alabs:
        parts.append("".join(f"[{x}]" for x in alabs) + f"amix=inputs={len(alabs)}:normalize=0:duration=longest[amix]")
        a_out = "amix"
    if sub_path is not None:
        sp = _rel_under(sub_path)
        parts.append(f"[{v_out}]subtitles={sp}:force_style='FontSize=18'[vsub]")
        v_out = "vsub"
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{v_out}]"]
    if a_out:
        cmd += ["-map", f"[{a_out}]"]
    cut_dir = _out_root() / _CUT_DIR
    cut_dir.mkdir(parents=True, exist_ok=True)
    out = cut_dir / f"timeline_{int(__import__('time').time())}.mp4"
    cmd += ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast"]
    if a_out:
        cmd += ["-c:a", "aac"]
    cmd.append(str(out))
    proc = subprocess.run(cmd, capture_output=True, timeout=900, cwd=str(_out_root()))
    if proc.returncode != 0 or not out.exists():
        tail = (proc.stderr or b"").decode("utf-8", "replace")[-500:]
        return web.json_response({"ok": False, "error": "ffmpeg 导出失败：" + tail}, status=500)
    return web.json_response({"ok": True, "item": _item(out)})


@PromptServer.instance.routes.post("/xiaoneng-director/edit/export")
async def xnd_edit_export(request: web.Request) -> web.Response:
    """按时间线导出成片：trim + xfade/concat + 滤镜 + 字幕烧录（ffmpeg 重编码）。"""
    try:
        body = await request.json()
        videos = [v for v in (body.get("video") or []) if _safe_rel(str(v.get("rel") or ""))]
        audios = [a for a in (body.get("audio") or []) if _safe_rel(str(a.get("rel") or ""))]
        subs = body.get("subs") or []
        trans = body.get("trans") or []
        filt = str(body.get("filter") or "none")
        if not videos:
            return web.json_response({"ok": False, "error": "视频轨为空"}, status=400)
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return web.json_response({"ok": False, "error": "本机未找到 ffmpeg，无法导出。"}, status=501)
        mode = str(body.get("mode") or "pack")
        if mode != "pack":
            return await _export_free(videos, audios, subs, trans, filt, ffmpeg)

        cmd: list[str] = [ffmpeg, "-y"]
        for v in videos:
            src = _safe_rel(str(v["rel"]))
            cmd += ["-ss", f"{float(v.get('in') or 0):.3f}", "-to", f"{float(v.get('out') or 0):.3f}", "-i", str(src)]
        n_v = len(videos)
        for a in audios:
            src = _safe_rel(str(a["rel"]))
            cmd += ["-ss", f"{float(a.get('in') or 0):.3f}", "-to", f"{float(a.get('out') or 0):.3f}", "-i", str(src)]

        sub_path: Path | None = None
        if subs:
            cut_dir = _out_root() / _CUT_DIR
            cut_dir.mkdir(parents=True, exist_ok=True)
            sub_path = cut_dir / "_timeline_subs.srt"
            sub_path.write_text(_srt_text(subs), encoding="utf-8")
            cmd += ["-i", str(sub_path)]

        parts: list[str] = []
        eq = _EQ.get(filt)
        labels: list[str] = []
        alabs_v: list[str] = []
        for i, v in enumerate(videos):
            chain = f"[{i}:v]setpts=PTS-STARTPTS"
            if eq:
                chain += "," + eq
            chain += f"[v{i}]"
            parts.append(chain)
            labels.append(f"v{i}")
            # 视频自带音轨（剪映式：片段携带声音）；无音轨用静音填充保证 concat/acrossfade 对齐
            dur_i = max(0.1, float(v.get("out") or 0) - float(v.get("in") or 0))
            vol_i = max(0.0, min(2.0, float(v.get("vol") or 1)))
            src_i = _safe_rel(str(v["rel"]))
            if src_i is not None and _has_audio(src_i):
                parts.append(f"[{i}:a]asetpts=PTS-STARTPTS,volume={vol_i:.2f}[a{i}]")
            else:
                parts.append(
                    f"anullsrc=r=44100:cl=stereo,atrim=0:{dur_i:.3f},asetpts=PTS-STARTPTS[a{i}]"
                )
            alabs_v.append(f"a{i}")
        # 相邻片段衔接：转场>0 用 xfade 交叉溶解，否则 concat 硬切
        acc = labels[0]
        accA = alabs_v[0]
        cum = float(videos[0].get("out") or 0) - float(videos[0].get("in") or 0)
        for k in range(1, len(videos)):
            dur_k = max(0.1, float(videos[k].get("out") or 0) - float(videos[k].get("in") or 0))
            tname, d, delay = _trans_entry(trans[k - 1] if k - 1 < len(trans) else None)
            # 转场延迟：前段画面定格 + 静音保持 delay 秒，再开始转场
            if d > 0 and delay > 0:
                parts.append(f"[{acc}]tpad=stop_mode=clone:stop_duration={delay:.3f}[tp{k}]")
                parts.append(f"[{accA}]apad=pad_dur={delay:.3f}[ap{k}]")
                acc, accA = f"tp{k}", f"ap{k}"
                cum += delay
            if d > 0:
                offset = max(0.0, cum - d)
                new = f"xf{k}"
                parts.append(f"[{acc}][v{k}]xfade=transition={tname}:duration={d:.3f}:offset={offset:.3f}[{new}]")
                parts.append(f"[{accA}][a{k}]acrossfade=d={d:.3f}:c1=tri:c2=tri[xa{k}]")
                cum = offset + dur_k
                accA = f"xa{k}"
            else:
                new = f"cc{k}"
                parts.append(f"[{acc}][v{k}]concat=n=2:v=1:a=0[{new}]")
                parts.append(f"[{accA}][a{k}]concat=n=2:v=0:a=1[ca{k}]")
                cum += dur_k
                accA = f"ca{k}"
            acc = new
        v_out = acc
        a_vout = accA
        if sub_path is not None:
            # 用相对输出根的路径，避开 ffmpeg filtergraph 对盘符冒号的二次解析
            sp = _rel_under(sub_path)
            parts.append(f"[{v_out}]subtitles={sp}:force_style='FontSize=18'[vsub]")
            v_out = "vsub"
        a_out = a_vout
        if audios:
            alabs = []
            for j in range(len(audios)):
                src_j = _safe_rel(str(audios[j]["rel"]))
                if src_j is None or not _has_audio(src_j):
                    continue
                vol_j = max(0.0, min(2.0, float(audios[j].get("vol") or 1)))
                parts.append(f"[{n_v + j}:a]asetpts=PTS-STARTPTS,volume={vol_j:.2f}[b{j}]")
                alabs.append(f"b{j}")
            # 音频轨与视频自带音轨混音（剪映式多轨混音）
            inputs = [a_vout] + alabs
            parts.append(
                "".join(f"[{x}]" for x in inputs)
                + f"amix=inputs={len(inputs)}:normalize=0:duration=longest[amix]"
            )
            a_out = "amix"
        cmd += ["-filter_complex", ";".join(parts), "-map", f"[{v_out}]"]
        if a_out:
            cmd += ["-map", f"[{a_out}]"]
        cut_dir = _out_root() / _CUT_DIR
        cut_dir.mkdir(parents=True, exist_ok=True)
        out = cut_dir / f"timeline_{int(__import__('time').time())}.mp4"
        cmd += ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast"]
        if a_out:
            cmd += ["-c:a", "aac"]
        cmd.append(str(out))
        proc = subprocess.run(cmd, capture_output=True, timeout=900, cwd=str(_out_root()))
        if proc.returncode != 0 or not out.exists():
            tail = (proc.stderr or b"").decode("utf-8", "replace")[-500:]
            return web.json_response({"ok": False, "error": "ffmpeg 导出失败：" + tail}, status=500)
        return web.json_response({"ok": True, "item": _item(out)})
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: edit export failed")
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


@PromptServer.instance.routes.post("/xiaoneng-director/edit/subs-auto")
async def xnd_edit_subs_auto(request: web.Request) -> web.Response:
    """自动字幕：时间线音频 faster-whisper 识别；语言不符时用 Agent API 翻译。"""
    try:
        body = await request.json()
    except Exception:  # pragma: no cover
        body = {}
    lang = str(body.get("lang") or "zh")
    if lang not in LANG_NAME:
        lang = "zh"
    videos = [v for v in (body.get("video") or []) if isinstance(v, dict) and v.get("rel")]
    audios = [a for a in (body.get("audio") or []) if isinstance(a, dict) and a.get("rel")]
    mode = str(body.get("mode") or "pack")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return web.json_response({"ok": False, "error": "本机未找到 ffmpeg。"}, status=501)
    wav = _mix_wav(videos, audios, mode, ffmpeg)
    if wav is None:
        return web.json_response(
            {"ok": False, "error": "混音失败：" + (_LAST_MIX_ERR or "时间线上没有可识别的音频。")},
            status=400,
        )
    model_name = str(body.get("model") or "small")
    try:
        model = _get_whisper(model_name)
        segments, info = model.transcribe(str(wav), language=None, vad_filter=True)
        cues = [
            {"start": round(float(s.start), 2), "end": round(float(s.end), 2),
             "text": (s.text or "").strip()}
            for s in segments if (s.text or "").strip()
        ]
        # Silero VAD 默认阈值 0.5 会把低能量对白/背景音乐整段剔除，导致 0 条字幕；
        # 非静音音频被全滤时关闭 VAD 重跑一次，避免「自动字幕不能用」。
        if not cues and _wav_rms(wav) > 0.005:
            log.warning("xiaoneng-director: VAD filtered all speech from non-silent audio, retry without VAD")
            segments, info = model.transcribe(str(wav), language=None, vad_filter=False)
            cues = [
                {"start": round(float(s.start), 2), "end": round(float(s.end), 2),
                 "text": (s.text or "").strip()}
                for s in segments if (s.text or "").strip()
            ]
    except Exception as exc:
        log.exception("xiaoneng-director: subs-auto asr failed")
        return web.json_response({"ok": False, "error": "语音识别失败：" + str(exc)[:300]}, status=500)
    detected = getattr(info, "language", None)
    translated = False
    api_in = body.get("api")
    if cues and detected and detected != lang and isinstance(api_in, dict) and api_in:
        api = _resolved_llm_api(body.get("api"))
        if str(api.get("baseUrl") or "").strip() and str(api.get("model") or "").strip():
            try:
                cues = await _translate_cues(cues, lang, api)
                translated = True
            except Exception as exc:
                log.warning("xiaoneng-director: subs-auto translate failed: %s", exc)
    return web.json_response({"ok": True, "cues": cues, "detected": detected, "translated": translated})


# ---------------------------------------------------------------------------
# v0.41.0 · Remotion 编排导出：把时间线转成 Remotion 工程并本机渲染 MP4
# ---------------------------------------------------------------------------

REMOTION_FPS = 30
REMOTION_VERSION = "4.0.545"


def _ffprobe_dims(path: Path) -> tuple[int, int]:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(path)],
            capture_output=True, timeout=60)
        try:
            w, h = proc.stdout.decode().strip().split("x")[:2]
            return int(w), int(h)
        except Exception:  # pragma: no cover
            pass
    return 1920, 1080


async def _remotion_plan(body: dict, videos: list[dict], subs: list[dict]) -> dict:
    """Agent 编排决策：片头标题卡 + 字幕主题；无 API 或失败时用默认值。"""
    plan = {"titleCard": {"enabled": False, "text": ""}, "captionTheme": "bold-white"}
    api = _resolved_llm_api(body.get("api"))
    if not (str(api.get("baseUrl") or "").strip() and str(api.get("model") or "").strip()):
        return plan
    try:
        from .director_agent_api import _call_llm, _resolved_llm_api  # noqa: PLC0415
        brief = {
            "videoClips": len(videos),
            "totalSeconds": round(sum(max(0.1, float(v.get("out") or 0) - float(v.get("in") or 0)) for v in videos), 1),
            "subtitleSample": [c.get("text", "") for c in subs[:6]],
        }
        prompt = (
            "你是口播视频的编排导演。根据时间线简报决定成片结构，只输出一个 JSON：\n"
            '{"titleCard":{"enabled":true或false,"text":"片头标题（<=16字）"},'
            '"captionTheme":"bold-white|soft-black|karaoke-yellow"}\n'
            "有旁白/口播且需要强调开场时 enabled=true，否则 false。\n简报：" + json.dumps(brief, ensure_ascii=False)
        )
        content = await _call_llm(api, [{"role": "user", "content": prompt}])
        m = re.search(r"\{.*\}", content, re.S)
        got = json.loads(m.group(0)) if m else {}
        tc = got.get("titleCard") or {}
        if isinstance(tc, dict):
            plan["titleCard"] = {"enabled": bool(tc.get("enabled")), "text": str(tc.get("text") or "")[:24]}
        theme = str(got.get("captionTheme") or "")
        if theme in ("bold-white", "soft-black", "karaoke-yellow"):
            plan["captionTheme"] = theme
    except Exception as exc:
        log.warning("xiaoneng-director: remotion plan failed: %s", exc)
    return plan


def _build_remotion_project(proj: Path, videos: list[dict], audios: list[dict],
                            subs: list[dict], plan: dict, width: int, height: int,
                            trans: list | None = None) -> None:
    fps = REMOTION_FPS
    media = proj / "public" / "media"
    media.mkdir(parents=True, exist_ok=True)
    title_dur = 2.0 if plan.get("titleCard", {}).get("enabled") else 0.0

    def copy_media(rel: str, prefix: str) -> str | None:
        src = _safe_rel(str(rel))
        if src is None or not src.exists():
            return None
        dst = media / f"{prefix}_{src.name}"
        if not dst.exists():
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)
        return dst.name

    v_items = []
    for i, v in enumerate(videos):
        name = copy_media(v["rel"], f"v{i}")
        if name is None:
            continue
        start = float(v.get("at") or 0) + title_dur
        v_items.append({
            "file": f"media/{name}", "start": round(start, 3),
            "in": round(float(v.get("in") or 0), 3),
            "dur": round(max(0.1, float(v.get("out") or 0) - float(v.get("in") or 0)), 3),
            "vol": round(max(0.0, min(2.0, float(v.get("vol") or 1))), 2),
            "fade": 0,
        })
    # v0.43.0：段间交叉淡化——trans[k-1] 为第 k-1/k 段边界；后段提前 d 秒入画并淡入。
    # 重叠判定用原始排布（用户时间线上相邻即视为有边界），避免前一段被提前后出现假间隙。
    trans = trans or []
    v_sorted = sorted(range(len(v_items)), key=lambda k: v_items[k]["start"])
    orig_start = {k: v_items[k]["start"] for k in range(len(v_items))}
    prev_end = None
    prev_orig_end = None
    for k in v_sorted:
        item = v_items[k]
        if prev_end is not None and k - 1 < len(trans) and prev_orig_end is not None:
            d, delay = (lambda t: (t[1], t[2]))(_trans_entry(trans[k - 1]))
            if d > 0 and orig_start[k] <= prev_orig_end + 0.001:
                # 延迟：前段保持 delay 秒定格后再进入转场
                item["start"] = round(max(0.0, prev_end + delay - d), 3)
                item["fade"] = max(1, int(round(d * fps)))
        prev_end = item["start"] + item["dur"]
        prev_orig_end = orig_start[k] + item["dur"]
    a_items = []
    for i, a in enumerate(audios):
        name = copy_media(a["rel"], f"a{i}")
        if name is None:
            continue
        a_items.append({
            "file": f"media/{name}", "start": round(float(a.get("at") or 0) + title_dur, 3),
            "in": round(float(a.get("in") or 0), 3),
            "dur": round(max(0.1, float(a.get("out") or 0) - float(a.get("in") or 0)), 3),
            "vol": round(max(0.0, min(2.0, float(a.get("vol") or 1))), 2),
        })
    s_items = [{"start": round(float(s.get("start") or 0) + title_dur, 3),
                "end": round(float(s.get("end") or 0) + title_dur, 3),
                "text": str(s.get("text") or "")} for s in subs]
    total = max([it["start"] + it["dur"] for it in v_items + a_items] or [0.0])
    data = {
        "fps": fps, "titleCard": plan.get("titleCard") or {"enabled": False, "text": ""},
        "captionTheme": plan.get("captionTheme") or "bold-white",
        "video": v_items, "audio": a_items, "subs": s_items,
    }
    (proj / "src").mkdir(parents=True, exist_ok=True)
    (proj / "package.json").write_text(json.dumps({
        "name": "xnd-remotion-project", "private": True,
        "dependencies": {
            "@remotion/cli": REMOTION_VERSION, "remotion": REMOTION_VERSION,
            "react": "19.0.0", "react-dom": "19.0.0",
        },
    }, indent=2), encoding="utf-8")
    (proj / "src" / "index.ts").write_text(
        'import { registerRoot } from "remotion";\n'
        'import { RemotionRoot } from "./Root";\n'
        'registerRoot(RemotionRoot);\n', encoding="utf-8")
    (proj / "src" / "Root.tsx").write_text(
        'import React from "react";\n'
        'import { Composition } from "remotion";\n'
        'import { Timeline } from "./Timeline";\n'
        'export const RemotionRoot: React.FC = () => (\n'
        f'  <Composition id="Timeline" component={{Timeline}} durationInFrames={{{max(1, int(round(total * fps)))}}} fps={{{fps}}} width={{{width}}} height={{{height}}} />\n'
        ');\n', encoding="utf-8")
    timeline_tsx = _TIMELINE_TSX.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    (proj / "src" / "Timeline.tsx").write_text(timeline_tsx, encoding="utf-8")


_TIMELINE_TSX = """import React from "react";
import { AbsoluteFill, Audio, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";

const FPS = 30;
const DATA = __DATA__;

const FadeIn: React.FC<{ frames: number; children: React.ReactNode }> = ({ frames, children }) => {
  const f = useCurrentFrame();
  const opacity = interpolate(f, [0, Math.max(1, frames)], [0, 1], { extrapolateRight: "clamp" });
  return <AbsoluteFill style={{ opacity }}>{children}</AbsoluteFill>;
};

const capStyle: React.CSSProperties = {
  position: "absolute", bottom: "8%", left: "50%", transform: "translateX(-50%)",
  maxWidth: "92%", padding: "6px 14px", borderRadius: 8, fontSize: 42, lineHeight: 1.4,
  textAlign: "center", whiteSpace: "pre-wrap",
  ...(DATA.captionTheme === "karaoke-yellow"
    ? { background: "rgba(0,0,0,.55)", color: "#ffe14d" }
    : DATA.captionTheme === "soft-black"
      ? { background: "rgba(0,0,0,.45)", color: "#ffffff" }
      : { background: "transparent", color: "#ffffff", textShadow: "0 2px 8px rgba(0,0,0,.9)" }),
};

export const Timeline: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: "#000000" }}>
    {DATA.titleCard.enabled ? (
      <Sequence durationInFrames={Math.round(2 * FPS)}>
        <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", display: "flex" }}>
          <div style={{ fontSize: 76, color: "#ffffff", padding: 40, textAlign: "center", fontWeight: 700 }}>
            {DATA.titleCard.text}
          </div>
        </AbsoluteFill>
      </Sequence>
    ) : null}
    {DATA.video.map((c, i) => (
      <Sequence key={"v" + i} from={Math.round(c.start * FPS)} durationInFrames={Math.max(1, Math.round(c.dur * FPS))}>
        {c.fade ? (
          <FadeIn frames={c.fade}>
            <OffthreadVideo src={staticFile(c.file)} startFrom={Math.round(c.in * FPS)} volume={c.vol}
              style={{ width: "100%", height: "100%", objectFit: "contain" }} />
          </FadeIn>
        ) : (
          <OffthreadVideo src={staticFile(c.file)} startFrom={Math.round(c.in * FPS)} volume={c.vol}
            style={{ width: "100%", height: "100%", objectFit: "contain" }} />
        )}
      </Sequence>
    ))}
    {DATA.audio.map((c, i) => (
      <Sequence key={"a" + i} from={Math.round(c.start * FPS)} durationInFrames={Math.max(1, Math.round(c.dur * FPS))}>
        <Audio src={staticFile(c.file)} volume={c.vol} />
      </Sequence>
    ))}
    {DATA.subs.map((s, i) => (
      <Sequence key={"s" + i} from={Math.round(s.start * FPS)} durationInFrames={Math.max(1, Math.round((s.end - s.start) * FPS))}>
        <div style={capStyle}>{s.text}</div>
      </Sequence>
    ))}
  </AbsoluteFill>
);
"""


def _node_env(node_bin: str) -> dict:
    """子进程（esbuild 等 postinstall 会调 cmd /c node …）需要 node 在 PATH 里；
    服务进程的 PATH 可能被宿主裁剪，这里无条件补齐 node 与系统目录。"""
    env = dict(os.environ)
    node_dir = str(Path(node_bin).parent)
    extra = [node_dir, os.environ.get("SystemRoot", r"C:\Windows") + r"\system32",
             os.environ.get("SystemRoot", r"C:\Windows")]
    seen_dirs: set[str] = set()
    path_parts: list[str] = []
    for part in extra + env.get("PATH", "").split(os.pathsep):
        key = part.strip().lower()
        if part and key not in seen_dirs:
            seen_dirs.add(key)
            path_parts.append(part)
    env["PATH"] = os.pathsep.join(path_parts)
    return env


# v0.42.0：Remotion 渲染改为后台任务，受顶栏「运行/停止」统一控制
_REMOTION_JOBS: dict[str, dict] = {}


def _remotion_worker(jid: str, proj: Path, out: Path, env: dict) -> None:
    job = _REMOTION_JOBS[jid]
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    node_bin = shutil.which("node")
    try:
        p = subprocess.Popen([npm, "install", "--no-audit", "--no-fund", "--loglevel=error"],
                             cwd=str(proj), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        job["proc"] = p
        tail = p.communicate(timeout=1800)[0].decode("utf-8", "replace")
        if p.returncode != 0:
            # 兜底：跳过脚本安装，再手动跑 esbuild 的 postinstall
            p = subprocess.Popen([npm, "install", "--no-audit", "--no-fund", "--loglevel=error", "--ignore-scripts"],
                                 cwd=str(proj), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
            job["proc"] = p
            p.communicate(timeout=1800)
            esb = proj / "node_modules" / "esbuild" / "install.js"
            if not esb.exists():
                raise RuntimeError("npm install 失败：" + tail[-400:])
            p = subprocess.Popen([node_bin, str(esb)], cwd=str(proj / "node_modules" / "esbuild"),
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
            job["proc"] = p
            tail = p.communicate(timeout=600)[0].decode("utf-8", "replace")
            if p.returncode != 0:
                raise RuntimeError("npm install 失败：" + tail[-400:])
        # 渲染器往系统 Temp 写 pre-encode 帧时可能撞权限；改到工程内临时目录
        tmp_dir = proj / ".tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        env["TMP"] = str(tmp_dir)
        env["TEMP"] = str(tmp_dir)
        p = subprocess.Popen([npx, "remotion", "render", "src/index.ts", "Timeline", str(out), "--log=error"],
                             cwd=str(proj), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        job["proc"] = p
        tail = p.communicate(timeout=3600)[0].decode("utf-8", "replace")
        job["log"] = tail[-300:]
        if p.returncode == 0 and out.exists():
            job["status"] = "done"
            # 用路由时刻的根目录解析产物，避免渲染期间项目切换导致 relative_to 崩溃
            job["item"] = _item(out, Path(job.get("root") or _out_root()))
        else:
            job["status"] = "failed"
            job["error"] = "remotion render 失败：" + tail[-500:]
    except subprocess.TimeoutExpired:
        job["status"] = "failed"
        job["error"] = "渲染超时。"
    except Exception as exc:  # pragma: no cover
        log.exception("xiaoneng-director: remotion worker failed")
        job["status"] = "failed"
        job["error"] = str(exc)[:500]
    finally:
        job["proc"] = None


@PromptServer.instance.routes.post("/xiaoneng-director/edit/remotion-export")
async def xnd_edit_remotion_export(request: web.Request) -> web.Response:
    """Remotion 编排导出：时间线 → React 工程 → 后台任务渲染 MP4（顶栏可停）。"""
    try:
        body = await request.json()
    except Exception:  # pragma: no cover
        body = {}
    videos = [v for v in (body.get("video") or []) if isinstance(v, dict) and _safe_rel(str(v.get("rel") or ""))]
    audios = [a for a in (body.get("audio") or []) if isinstance(a, dict) and _safe_rel(str(a.get("rel") or ""))]
    subs = [s for s in (body.get("subs") or []) if isinstance(s, dict)]
    if not videos:
        return web.json_response({"ok": False, "error": "视频轨为空，无法编排。"}, status=400)
    node_bin = shutil.which("node")
    if not node_bin:
        return web.json_response({"ok": False, "error": "本机未找到 Node.js，无法渲染 Remotion 工程。"}, status=501)
    plan = await _remotion_plan(body, videos, subs)
    first = _safe_rel(str(videos[0]["rel"]))
    width, height = _ffprobe_dims(first) if first else (1920, 1080)
    stamp = int(__import__("time").time())
    proj = _out_root() / "remotion" / f"xnd_{stamp}"
    proj.mkdir(parents=True, exist_ok=True)
    _build_remotion_project(proj, videos, audios, subs, plan, width, height, body.get("trans") or [])
    cut_dir = _out_root() / _CUT_DIR
    cut_dir.mkdir(parents=True, exist_ok=True)
    out = cut_dir / f"remotion_{stamp}.mp4"
    jid = f"r{stamp}"
    _REMOTION_JOBS[jid] = {
        "status": "running", "started": stamp, "proc": None,
        "log": "", "error": "", "item": None, "project": str(proj),
        "root": str(_out_root()),
    }
    threading.Thread(target=_remotion_worker, args=(jid, proj, out, _node_env(node_bin)), daemon=True).start()
    return web.json_response({"ok": True, "jobId": jid, "project": str(proj), "plan": plan})


@PromptServer.instance.routes.get("/xiaoneng-director/edit/remotion-status")
async def xnd_edit_remotion_status(request: web.Request) -> web.Response:
    jid = str(request.query.get("id") or "")
    job = _REMOTION_JOBS.get(jid)
    if job is None:
        return web.json_response({"ok": False, "error": "任务不存在"}, status=404)
    return web.json_response({
        "ok": True, "status": job["status"], "error": job["error"],
        "logTail": job["log"][-200:], "item": job["item"],
        "elapsed": int(__import__("time").time()) - int(job["started"]),
    })


@PromptServer.instance.routes.post("/xiaoneng-director/edit/remotion-stop")
async def xnd_edit_remotion_stop(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:  # pragma: no cover
        body = {}
    jid = str(body.get("id") or "")
    job = _REMOTION_JOBS.get(jid)
    if job is None:
        return web.json_response({"ok": False, "error": "任务不存在"}, status=404)
    proc = job.get("proc")
    if proc is not None and proc.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=60)
    if job["status"] == "running":
        job["status"] = "cancelled"
    return web.json_response({"ok": True, "status": job["status"]})
