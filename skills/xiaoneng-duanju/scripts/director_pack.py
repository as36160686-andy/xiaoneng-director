# -*- coding: utf-8 -*-
"""MiniMax H3 导演包生成（与 ComfyUI_MiniMaxH3_Director/director/pack.py 对齐）。

输出 *.mmxpack.zip：
  pack.json / shared_params/shared_params.json / timeline.json
  shared_params/PictureN.<ext>：资产图本体（导入导演台后公共参数池直接挂载）
  shared_params/AudioN.<ext>：参考音频本体（音色资产号+1；公共池直接挂载）
  asset_groups/NN/group.json：每镜提示词、时长、帧数、素材槽

★全局递增编号（2026-11-30 用户裁定）：
  - 资产图 图1..图21 对应 H3 提示词 `<Subject N>` / `<Picture N>`，全片一致；
  - 参考音频 音频1..音频21 对应 H3 提示词 `<audio N>`（N=音色资产号+1），全片一致；
  - 公共参数 enabled，shared_params 与 timeline.global.refs/refAudios 放全部槽；
  - 每镜 refs/refAudios 只挂本镜实际引用的全局槽（图<=9、音频<=3）；
  - H3 官方节点单次最多 9 图 / 3 音频、<Picture N>/<Audio N> 按插入顺序编号，
    压缩由导演台 `director/global_refs.py` + `audio_global_refs.py` 执行前完成，
    skill 不做段内重排。

资产图文件查找顺序（命中即停止，未命中的槽保留空位）：
  1. data.py 的 ASSET_IMAGES[n]（绝对路径，或相对项目根）
  2. data.py 的 ASSET_IMAGE_DIR 目录下 图N/pictureN/asset_N + 常见图片扩展名
  3. 项目根/资产图、项目根/asset_images、项目根/assets
  4. 环境变量 MINIMAX_ASSET_IMAGE_DIR 指向的目录
把 Qwen Image 生成的图按 `图1.png … 图21.png` 放进上述任一目录，重新 build 即可
在导演台导入包后直接看到公共参数里 21 个资产槽已挂好图，无需逐镜上传。

build_board.py 会把本 zip 内嵌为 base64，看板头部「导出导演包」一键下载；
切分辨率档位时浏览器端按 PACK_FILES_B64 重建 zip（二进制以 {__b64__:...} 传递）。
"""
import io
import json
import math
import os
import re
import zipfile

FORMAT = 'minimax-h3-director-pack'
VERSION = 1
TASK_KEY = 'r2v'
TASK_LABEL = 'r2v — 参考主体生视频(Reference to Video)'

# 公共池最多 21 槽；H3 单次生成最多 9 图 / 3 音频，执行前由导演台压缩。
MAX_SHARED_REFERENCE_IMAGES = 30
OFFICIAL_MAX_REFERENCE_IMAGES = 9
MAX_SHARED_REFERENCE_AUDIOS = 30
OFFICIAL_MAX_REFERENCE_AUDIOS = 3
ASSET_IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
ASSET_AUDIO_EXTS = ('.wav', '.mp3', '.flac', '.ogg', '.m4a')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 与导演台 minimax_gen_timeline.js 的 ResolutionSelector 一致：label / 宽比 / 高比
ASPECTS = [
    ('1:1 (方形)', 1, 1),
    ('2:3 (竖版照片)', 2, 3),
    ('3:2 (横版照片)', 3, 2),
    ('3:4 (竖版标准)', 3, 4),
    ('4:3 (标准)', 4, 3),
    ('9:16 (竖屏)', 9, 16),
    ('16:9 (宽屏)', 16, 9),
    ('21:9 (超宽)', 21, 9),
]
# MiniMax H3 官方参考图分辨率表（16:9，multiple=32）全 14 档，逐档开放给看板选择
MP_OPTIONS = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.98, 1.0, 1.2, 1.5, 1.8, 2.0]
OFFICIAL_16_9_MP_OUTPUTS = (
    (0.2, 608, 352), (0.3, 736, 416), (0.4, 864, 480), (0.5, 960, 544),
    (0.6, 1056, 608), (0.7, 1152, 640), (0.8, 1216, 672), (0.9, 1280, 736),
    (0.98, 1344, 768), (1.0, 1376, 768), (1.2, 1504, 832), (1.5, 1664, 928),
    (1.8, 1824, 1024), (2.0, 1920, 1088),
)
DEFAULT_ASPECT = '16:9 (宽屏)'
DEFAULT_MP = 0.5
# 段间引导帧数档位（全局档，timeline.output.continuityOverlapFrames）。
# 仅作用于段级 continuityFromPrev=true（需要引导）的段；其余段保持 0 帧独立镜。
# 1=首帧锚定、22/39=motion context（均为 H3 合法 5+17n 或首帧档）。
GUIDE_OPTIONS = [1, 22, 39]
DEFAULT_GUIDE = 39
CANVAS_MULTIPLE = 32
MINIMAX_CANVAS_MULTIPLE = 32


def _js_round(x):
    """JS Math.round（half-up），与导演台 resolutionFromSelector 逐位对齐。"""
    return math.floor(x + 0.5)


def resolution_from_selector(aspect=DEFAULT_ASPECT, megapixels=DEFAULT_MP, multiple=CANVAS_MULTIPLE):
    """导演台 resolutionFromSelector：aspect + megapixels + 32 倍数 → width/height。"""
    row = next((r for r in ASPECTS if r[0] == aspect), None)
    if row is None:
        raise ValueError(f'未知画面比例：{aspect}')
    _, wr, hr = row
    mp = float(megapixels)
    if not (0.1 <= mp <= 16):
        raise ValueError(f'百万像素越界（0.1–16）：{mp}')
    mult = max(8, int(multiple))
    scale = math.sqrt(mp * 1024 * 1024 / (wr * hr))
    return {
        'width': _js_round(wr * scale / mult) * mult,
        'height': _js_round(hr * scale / mult) * mult,
        'aspectRatio': row[0], 'megapixels': mp, 'multiple': mult, 'mode': 'fixed',
    }


def duration_to_frames(sec, fps=24):
    """导演台 durationToMiniMaxFrames：max(5, round(sec*fps)) 上吸附到 17k+5。"""
    n = max(5, int(round(float(sec) * fps)))
    return n + ((5 - (n % 17)) % 17)


def _data_module():
    """pack 脚本同时被 skill 模板与项目 _构建 使用；兼容 data.py / v2_data.py。"""
    for name in ('data', 'v2_data'):
        try:
            return __import__(name)
        except ImportError:
            continue
    return None


def asset_image_map(root=None, data=None):
    """{资产全局号: 图片绝对路径}；只返回真实存在的文件。"""
    D = data if data is not None else _data_module()
    root = root or ROOT
    found = {}
    if D is None:
        return found
    explicit = getattr(D, 'ASSET_IMAGES', None) or {}
    dirs = []
    d = getattr(D, 'ASSET_IMAGE_DIR', None)
    if d:
        dirs.append(d)
    env_dir = os.environ.get('MINIMAX_ASSET_IMAGE_DIR')
    if env_dir:
        dirs.append(env_dir)
    dirs += [os.path.join(root, '资产图'), os.path.join(root, 'asset_images'),
             os.path.join(root, 'assets')]

    def _abs(p):
        return p if os.path.isabs(p) else os.path.join(root, p)

    for n in sorted(D.ASSETS):
        p = explicit.get(n)
        candidates = [_abs(p)] if p else []
        for d0 in dirs:
            base = _abs(d0)
            for stem in (f'图{n}', f'Picture{n}', f'picture{n}', f'asset_{n}'):
                candidates += [os.path.join(base, stem + e) for e in ASSET_IMAGE_EXTS]
        for c in candidates:
            if os.path.isfile(c):
                found[n] = os.path.abspath(c)
                break
    return found


def audio_asset_map(root=None, data=None):
    """{音色资产号(0-based): 音频绝对路径}；只返回真实存在的文件。

    音色资产号即 data.py 的 VOICE / VOICE_DESC 键（0=旁白、1..N=角色/发声体）；
    H3 提示词里的 `<audio N>` 用 N=音色资产号+1（1-based，与 <Audio N> 对齐）。
    文件名约定：音频0_旁白.wav / 音频N_角色名.wav / 音频N.* / AudioN.* / N.*。
    查找顺序与 asset_image_map 对称：显式 VOICE_AUDIOS → VOICE_AUDIO_DIR /
    环境变量 → 项目根/音频、项目根/audio、项目根/资产图。
    """
    D = data if data is not None else _data_module()
    root = root or ROOT
    found = {}
    if D is None:
        return found
    explicit = getattr(D, 'VOICE_AUDIOS', None) or {}
    voices = getattr(D, 'VOICE_DESC', None) or getattr(D, 'VOICE', None) or {}
    dirs = []
    d = getattr(D, 'VOICE_AUDIO_DIR', None)
    if d:
        dirs.append(d)
    env_dir = os.environ.get('MINIMAX_VOICE_AUDIO_DIR') or os.environ.get('MINIMAX_ASSET_AUDIO_DIR')
    if env_dir:
        dirs.append(env_dir)
    dirs += [os.path.join(root, '音频'), os.path.join(root, 'audio'),
             os.path.join(root, '资产图')]

    def _abs(p):
        return p if os.path.isabs(p) else os.path.join(root, p)

    for n in sorted(voices):
        n = int(n)
        if n < 0 or n >= MAX_SHARED_REFERENCE_AUDIOS:
            continue
        p = explicit.get(n)
        candidates = [_abs(p)] if p else []
        for d0 in dirs:
            base = _abs(d0)
            for stem in (f'音频{n}', f'Audio{n+1}', f'audio{n+1}', f'{n}'):
                candidates += [os.path.join(base, stem + e) for e in ASSET_AUDIO_EXTS]
            # 中文角色名文件名：音频N_任意名.wav
            try:
                import glob
                for e in ASSET_AUDIO_EXTS:
                    candidates += glob.glob(os.path.join(base, f'音频{n}_*{e}'))
                    candidates += glob.glob(os.path.join(base, f'音频{n}_*{e.upper()}'))
            except Exception:
                pass
        for c in candidates:
            if os.path.isfile(c):
                found[n] = os.path.abspath(c)
                break
    return found


def _slots_from_prompt(prompt):
    """从 H3 提示词反推全局图片槽号与全局音频号。

    图片：<Subject G>= 的定义号即资产图全局号 G（不再段内重排）；
    音频：<audio G> 的 G 即全局音频号（=音色资产号+1，不再段内重排）。
    两者都只查重复、不要求数值连续（跨资产出现顺序本就不定序）；
    每镜引用数必须 图<=9 / 音频<=3（H3 官方硬限制），执行前由导演台压缩，
    skill 侧也做门检，避免把整池素材塞进一镜。
    """
    defs = prompt.split('subject_definitions:')[1].split('summary:')[0]
    pics = [int(x) for x in re.findall(r'<Subject (\d+)\s*>=', defs)]
    if not pics:
        pics = [int(x) for x in re.findall(r'<Picture (\d+)\s*>', defs)]
    if len(pics) != len(set(pics)):
        raise ValueError(f'图片全局槽重复：{pics}')
    if len(pics) > OFFICIAL_MAX_REFERENCE_IMAGES:
        raise ValueError(f'单镜引用资产图 {len(pics)} 张 > H3 上限 {OFFICIAL_MAX_REFERENCE_IMAGES}：{pics}')
    auds = [int(x) for x in re.findall(r'<audio (\d+)\s*>', defs)]
    if len(auds) != len(set(auds)):
        raise ValueError(f'音频全局槽重复：{auds}')
    if len(auds) > OFFICIAL_MAX_REFERENCE_AUDIOS:
        raise ValueError(f'单镜参考音频 {len(auds)} > H3 上限 {OFFICIAL_MAX_REFERENCE_AUDIOS}：{auds}')
    return pics, auds


def _make_ref(n, pack_rel, ext, name):
    return {
        'index': n - 1,
        'imageFile': pack_rel,
        'fileName': name,
        'type': 'input',
        'subfolder': 'shared_params',
        'imageB64': '',
    }


def _make_audio_ref(v, pack_rel, ext, name):
    """v=音色资产号(0-based)；导演包 index 与 H3 <audio v+1> 对齐（index=G-1=v）。"""
    return {
        'index': v,
        'audioFile': pack_rel,
        'fileName': name,
        'type': 'input',
        'subfolder': 'shared_params',
    }


def build_pack_files(shots, fps=24, width=None, height=None, guide_frames=5,
                     aspect=DEFAULT_ASPECT, megapixels=DEFAULT_MP,
                     asset_root=None):
    """生成导演包各文件内容；返回 (files dict, timeline dict, res dict)。

    files 的值可以是 str（JSON/文本）或 bytes（资产图二进制）；
    build_pack 直接写 zip，build_board 把 bytes 编码为 {__b64__: ...} 内嵌。
    """
    D = _data_module()
    if D is None:
        raise ValueError('导演包需要项目 _构建/data.py（提供 ASSETS）')
    assets = sorted(D.ASSETS)
    if not assets or max(assets) > MAX_SHARED_REFERENCE_IMAGES:
        raise ValueError(f'资产图全局号须在 1..{MAX_SHARED_REFERENCE_IMAGES}，实际 {assets}')
    image_map = asset_image_map(asset_root or ROOT, D)

    # 全局公共池：21 槽；有图的写入 imageFile + zip 二进制，没图的保留空槽。
    shared_refs, shared_files = [], {}
    manifest = {}
    for n in assets:
        a = D.ASSETS[n]
        manifest[str(n)] = {'name': a['name'], 'type': a['type']}
        if n in image_map:
            src = image_map[n]
            ext = os.path.splitext(src)[1].lower()
            if ext not in ASSET_IMAGE_EXTS:
                ext = '.png'
            name = f'Picture{n}{ext}'
            rel = f'shared_params/{name}'
            shared_refs.append(_make_ref(n, rel, ext, name))
            shared_files[rel] = io.open(src, 'rb').read()
        else:
            shared_refs.append({'index': n - 1})
    shared_refs.sort(key=lambda r: r['index'])

    # 参考音频公共池：音色资产号 0..N（0=旁白…，H3 <audio 音色号+1>）；
    # 有 wav 的写入 audioFile + zip 二进制，没图的保留空槽（只有 index）。
    # 与图片对称：导演台导入后公共参数音频槽直接挂好，无需逐镜上传。
    audio_map = audio_asset_map(asset_root or ROOT, D)
    voices = getattr(D, 'VOICE_DESC', None) or getattr(D, 'VOICE', None) or {}
    voice_labels = getattr(D, 'VOICE_LABEL', None) or {}
    shared_ref_audios = []
    for v in sorted(int(x) for x in voices):
        if v < 0 or v >= MAX_SHARED_REFERENCE_AUDIOS:
            continue
        label = voice_labels.get(v, '')
        manifest.setdefault('audios', {})[str(v)] = {'name': label, 'type': '音色'}
        if v in audio_map:
            src = audio_map[v]
            ext = os.path.splitext(src)[1].lower()
            if ext not in ASSET_AUDIO_EXTS:
                ext = '.wav'
            name = f'Audio{v + 1}{ext}'
            rel = f'shared_params/{name}'
            shared_ref_audios.append(_make_audio_ref(v, rel, ext, name))
            shared_files[rel] = io.open(src, 'rb').read()
        else:
            shared_ref_audios.append({'index': v})
    shared_ref_audios.sort(key=lambda r: r['index'])

    guide_on = bool(guide_frames) and any(bool(sh.get('guide')) for sh in shots)
    res = resolution_from_selector(aspect, megapixels)
    if width is not None:
        res['width'] = int(width)
    if height is not None:
        res['height'] = int(height)

    segments, groups = [], []
    cursor = 0
    ref_by_n = {r['index'] + 1: r for r in shared_refs}
    audio_by_g = {r['index'] + 1: r for r in shared_ref_audios}  # G=v+1 → ref
    for i, sh in enumerate(shots, 1):
        prompt = sh['prompt']
        pics, auds = _slots_from_prompt(prompt)
        frames = duration_to_frames(sh['dur'], fps)
        seg_refs = [dict(ref_by_n[g]) for g in pics if g in ref_by_n]
        # auds = 本镜引用的全局音频号 G(1-based)；index = G-1 = 音色资产号
        seg_ref_audios = [dict(audio_by_g[g]) for g in auds if g in audio_by_g]
        if not seg_ref_audios:
            seg_ref_audios = [{'index': g - 1} for g in auds]
        seg = {
            'id': sh['code'], 'start': cursor, 'length': frames, 'frameCount': frames,
            'durationSec': int(sh['dur']), 'prompt': prompt, 'negativePrompt': '',
            'taskType': TASK_LABEL,
            'refs': seg_refs,
            'refAudios': seg_ref_audios,
            # 段级「引用上段」：全局引导关闭时一律 false；重开时按 D.shot_guide 判定
            'refVideos': [], 'continuityFromPrev': bool(sh.get('guide', False)), 'refImageSize': 'match',
            'loras': [], 'genImage': {'imageFile': ''}, 'imageFile': '',
            'startImage': None, 'endImage': None,
        }
        segments.append(seg)
        groups.append((i, seg))
        cursor += frames

    output = {
        'mode': 'fixed', 'width': res['width'], 'height': res['height'],
        'aspectRatio': aspect, 'megapixels': float(megapixels), 'multiple': CANVAS_MULTIPLE,
        'exportMode': 'all', 'audioMode': 'generate', 'refImageSize': 'match',
        # 全局默认关闭段间引导：GUIDE_FRAMES=0 时导演台不会 pin 任何上一帧/上一段音频
        'continuityEnabled': guide_on,
        'continuityOverlapFrames': int(guide_frames) if guide_on else 0,
        'continuityMode': 'guide', 'continuityRedraw': 0.10, 'continuityKeepTail': True,
        'frameRate': fps,
    }
    global_block = {
        'taskType': TASK_LABEL, 'prompt': '', 'commonEnabled': True,
        'commonCollapsed': False, 'refs': shared_refs, 'refAudios': shared_ref_audios, 'refVideos': [],
        'referenceVideo': {}, 'continuousReference': False,
        'genImage': {'imageFile': ''},
    }
    timeline = {
        'version': 5, 'timelineMode': 'prompt_batch', 'editMode': 'segment',
        'frameRate': fps, 'totalFrames': cursor, 'global': global_block,
        'output': output, 'segments': segments,
        'video': {'fileName': '', 'videoFile': '', 'subfolder': '', 'type': 'input',
                  'frames': [], 'frameMap': []},
        'videoClips': [], 'runSelectEnabled': False, 'runSelection': [],
    }
    pack_meta = {
        'format': FORMAT, 'formatVersion': VERSION, 'taskType': TASK_KEY,
        'widgets': {'task_type': TASK_LABEL}, 'output': output,
    }
    shared = {'commonEnabled': True, 'commonCollapsed': False, 'prompt': '',
              'refs': shared_refs, 'refAudios': shared_ref_audios, 'refVideos': []}
    files = {
        'pack.json': pack_meta,
        'shared_params/shared_params.json': shared,
        'timeline.json': timeline,
        'shared_params/asset_manifest.json': manifest,
    }
    files = {k: json.dumps(v, ensure_ascii=False, indent=2) + '\n' for k, v in files.items()}
    files.update(shared_files)
    for idx, seg in groups:
        files[f'asset_groups/{idx:02d}/group.json'] = json.dumps({
            'id': seg['id'], 'prompt': seg['prompt'], 'negativePrompt': '',
            'durationSec': seg['durationSec'], 'frameCount': seg['frameCount'],
            'length': seg['length'], 'start': seg['start'], 'taskType': TASK_LABEL,
            'refs': seg['refs'], 'refAudios': seg['refAudios'], 'refVideos': [],
            'continuityFromPrev': bool(seg['continuityFromPrev']), 'refImageSize': 'match', 'loras': [],
            'genImage': {'imageFile': ''}, 'imageFile': '',
            'startImage': None, 'endImage': None,
        }, ensure_ascii=False, indent=2) + '\n'
    return files, timeline, res


def build_pack(shots, fps=24, width=None, height=None, guide_frames=5,
               aspect=DEFAULT_ASPECT, megapixels=DEFAULT_MP, asset_root=None):
    """shots: [{code, dur, prompt}]；返回 (zip bytes, timeline dict)。"""
    files, timeline, _res = build_pack_files(
        shots, fps=fps, width=width, height=height, guide_frames=guide_frames,
        aspect=aspect, megapixels=megapixels, asset_root=asset_root)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            # 固定时间戳 → 每次构建字节一致（看板内嵌包与磁盘包可逐字节对账）
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            data = content.encode('utf-8') if isinstance(content, str) else content
            zf.writestr(info, data)
    return buf.getvalue(), timeline


if __name__ == '__main__':
    D = _data_module()
    if D is None:
        raise SystemExit('需要 data.py 或 v2_data.py')
    try:
        from build import h3_prompt
    except ImportError:
        from build_v2 import h3_prompt
    shots = [{'code': s['code'], 'dur': s['dur'], 'prompt': h3_prompt(s),
              'guide': D.shot_guide(s)} for s in D.SHOTS]
    data, tl = build_pack(shots, guide_frames=getattr(D, 'GUIDE_FRAMES', 5))
    # 剧名只从数据文件读；缺失时统一用通用文件名，不预设任何具体剧目
    title = getattr(D, 'TITLE', None) or getattr(D, 'SYNOPSIS', {}).get('title', '短剧')
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       f'{title}_导演包.mmxpack.zip')
    with open(out, 'wb') as f:
        f.write(data)
    print(out, len(data), 'bytes', len(tl['segments']), 'segments', tl['totalFrames'], 'frames')
