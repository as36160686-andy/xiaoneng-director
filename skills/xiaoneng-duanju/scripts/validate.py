# -*- coding: utf-8 -*-
"""全量校验器 — 七产物管线（00故事梗概 + 资产图提示词(Qwen 2.1) + 音色 + H3 中文对照 + H3 英文投喂，资产图直接参考生视频 V8 Ref2VA）
校验：故事梗概锚点 / 开场钩子模式（旁白 / 入戏 / 无，画外旁白可选）/ 导演风格转译 / 逐镜 txt / H3 六段式 / 图号对齐(Sx=x==N) /
      口型 / 表演镜头 / 角色五视图 / 场景镜头视角 / 道具单张 / 无分镜图残留 / 禁用字段 /
       HTML 六标签与 H3 中英并排同步（t0..t5，t5 左英右中、仅英文导出）。
用法：cd _构建 && python validate.py   退出码 0 = 全部通过
"""
import io, os, sys, re, json, base64, zipfile, html as _html
import data as D
import film_direction as FD
from build import (ROOT, h3_prompt, h3_en_prompt, H3_EN_SECTIONS, voice_prompt, ref_assets_of,
                   hook_mode, hook_shots, voice_entries, HOOK_MODES,
                   style_line, shot_style_type, ACTION_WORDS, free_speaker_key,
                   _SCENE_STRONG_DECOR, _SCENE_DECOR_WORDS, _DECOR_TAILS,
                   _LIGHT_MOTION, _RELATION_ACTS, strip_scene_decor, framing_of)
from director_pack import (ASPECTS, MP_OPTIONS, DEFAULT_ASPECT,
                           GUIDE_OPTIONS, DEFAULT_GUIDE,
                           OFFICIAL_16_9_MP_OUTPUTS, resolution_from_selector,
                           _slots_from_prompt, asset_image_map, audio_asset_map)
from shot_merge import can_merge, is_push_camera, adjacent_unmerged_pairs, cap_for_mp, MP_DUR_CAP
try:
    import check_locks
except ImportError:
    check_locks = None

# v1.6.61：分镜时长上限由用户生成前选定的分辨率档决定（单一真相源 D.RESOLUTION_MP）。
# 0.9→8s / 0.8→9s / 0.7→10s / 0.6→12s / 0.5→14s（H3 16:9 实测时长向下取整）。
_MP = float(getattr(D, 'RESOLUTION_MP', getattr(D, 'PACK_MEGAPIXELS', 0.5)))
_SEG_CAP = cap_for_mp(_MP)

SIX = ['subject_definitions:', 'summary:', 'retention_analysis:', 'detailed_description:',
       'overall_soundscape:', 'non_diegetic_music:']
FIVEVIEW = ['16:9 横屏', '5 View 资产参考图', '总共5张图片', '左区', '中区', '右区',
            '颈部平整截断', '无头正面站姿', '无头 90°侧面站姿', '全身背面站姿', '五官10项锁定']
# v1.6.48 用户模板：所有任务角色资产图提示词逐字套用这七句骨架（三套模型一致）。
CHAR_TEMPLATE_LINES = [
    '【角色 5 View 资产参考图提示词】全局图片数量锁定：总共5张图片==2张头面部特写+2张无头站姿立绘+1张全身背面站姿图立绘。',
    '画幅：16:9 横屏，全风格通用角色 5 View 资产参考图，白底纯色干净背景，无文字、乱码符号，真人实拍级全身模型拆解。',
    '排版结构：左、中、右分区式专业角色设定图——',
    '左区：大比例头部、面部近景/特写（左区上是头部正面+左下区是头部90°侧脸特写，五官10项锁定）。',
    '中区：无头站姿二联横排（无头正面站姿 + 无头 90°侧面站姿，无头==颈部平整截断，只保留颈部往下的身体，没有头部，画面裁切在颈部，颈部截面干净，完整躯干和服装，高精度服装细节）。',
    '右区：全身背面站姿（角色完整的站立背面图，有头）。',
    '手部空置：全身各视图中双手自然垂放于身体两侧、手指放松不持物，手中不拿任何道具、器物或书写工具；配饰只作穿戴（腕饰/腰饰/发饰），不出现在手中。',
]
# v1.6.53 规则（用户裁定）：人物资产提示词中人物手中不拿道具。
# 骨架第七句逐字必带；这三类词会诱导图像模型画出「持物/握笔/拿道具」，硬禁。
HAND_PROP_BANNED = ('手持道具', '手中拿', '手里拿', '握笔', '执笔', '握着笔', '拿着笔', '手持书卷', '手持折扇')


def check_h3_en(D, tbl, md_text=None, html_text=None):
    """06 H3 英文投喂直出门：D.H3_EN 逐字直出 / 06 md 与 HTML 看板 t5 左栏 .h3-en 同步 / 六段 / <d> 逐字 /
    占位符全局号 / <d> 外零汉字 / detailed_description 实词≥60 / 禁止骨架与编译字样。
    """
    errs = []
    tag = '06 H3 英文投喂'
    h3_en = getattr(D, 'H3_EN', None) or {}
    codes = [s['code'] for s in D.SHOTS]
    if not isinstance(h3_en, dict):
        errs.append((tag, 'D.H3_EN 必须是 {镜号code: 六段字典}；请在 skill 生成故事时直接撰写英文投喂正文，不依赖后期编译'))
        return errs
    missing = [c for c in codes if c not in h3_en or not isinstance(h3_en[c], dict)]
    if missing:
        hint = '（旧项目无 H3_EN，须补写英文投喂正文）' if not h3_en else ''
        errs.append((tag, f'H3_EN missing for {", ".join(missing)}{hint}: '
                          '请在 skill 生成故事时直接撰写英文投喂正文，不依赖后期编译'))
    if md_text is None:
        fp = os.path.join(ROOT, '06_H3英文投喂.md')
        md_text = io.open(fp, encoding='utf-8').read() if os.path.exists(fp) else ''
    if not md_text:
        errs.append((tag, '06_H3英文投喂.md 缺失或为空'))
    md_blocks = {m.group(1): m.group(2) for m in re.finditer(
        r'^##\s+(E\d+-S\d+)\s+·\s+06 H3 英文投喂\s*\n+```text\n(.*?)\n```', md_text, re.S | re.M)}
    if html_text is None:
        hp = os.path.join(ROOT, '00_新管线工作台.html')
        html_text = io.open(hp, encoding='utf-8').read() if os.path.exists(hp) else ''
    t6_blocks = {}
    if html_text:
        pm = re.search(r'const P=(\[.*?\]);\n', html_text, re.S)
        if not pm:
            errs.append((tag, 'HTML 找不到 const P，无法核对 t5 左栏英文投喂卡片'))
        else:
            try:
                for x in json.loads(pm.group(1)):
                    if '06 H3 英文投喂' in x.get('t', ''):
                        t6_blocks[x['t'].split(' · ')[0]] = x.get('p', '')
            except Exception as exc:
                errs.append((tag, f'HTML const P 解析失败 {exc}'))
    for bad in ('英文骨架', '正在编译', 'LLM 不可用', 'compile-en'):
        if bad in md_text:
            errs.append((tag, f'06 md 残留后期编译/骨架字样「{bad}」'))
        if bad in html_text:
            errs.append((tag, f'看板残留后期编译/骨架字样「{bad}」'))

    place_re = r'<(Subject|Picture|audio)\s+(\d+)>|[（(]S(\d+)[）)]'

    def _slots(text):
        out = {'Subject': set(), 'Picture': set(), 'audio': set(), 'S': set()}
        for m in re.finditer(place_re, text, re.I):
            kind = m.group(1)
            if kind:
                key = 'audio' if kind.lower() == 'audio' else kind.capitalize()
                out[key].add(int(m.group(2)))
            else:
                out['S'].add(int(m.group(3)))
        return out

    for code in codes:
        want = None
        if code in h3_en and isinstance(h3_en[code], dict):
            sec = h3_en[code]
            miss_sec = [k for k in H3_EN_SECTIONS if not isinstance(sec.get(k), str) or not sec[k].strip()]
            if miss_sec:
                errs.append((code, f'H3_EN 缺段 {", ".join(miss_sec)}：请在 skill 生成故事时直接撰写完整英文投喂正文'))
            extra_sec = sorted(set(sec) - set(H3_EN_SECTIONS))
            if extra_sec:
                errs.append((code, f'H3_EN 含非法段 {extra_sec}：六段固定不可增删'))
            if not miss_sec:
                want = h3_en_prompt({'code': code})
        got_md = md_blocks.get(code)
        got_t6 = t6_blocks.get(code)
        if got_md is None:
            errs.append((code, '06_H3英文投喂.md 缺该镜 ```text 正文块'))
        elif want is not None and got_md != want:
            errs.append((code, '06 md 正文与 D.H3_EN 不逐字一致（禁止编译/改写）'))
        if got_t6 is None:
            errs.append((code, 'HTML t5 左栏缺该镜英文投喂卡片'))
        elif want is not None and got_t6 != want:
            errs.append((code, 'HTML t5 左栏英文卡片与 D.H3_EN 不逐字一致（禁止编译/改写）'))
        if got_md is not None and got_t6 is not None and got_md != got_t6:
            errs.append((code, '06 md 与 HTML t5 左栏英文不同步'))
        body = got_md if got_md is not None else (got_t6 or '')
        if not body:
            continue
        keys = re.findall(r'^(subject_definitions|summary|retention_analysis|detailed_description|'
                          r'overall_soundscape|non_diegetic_music):\s*$', body, re.M)
        if keys != list(H3_EN_SECTIONS):
            errs.append((code, f'06 英文投喂六段缺失或顺序错乱：{keys}'))
        dlgs = re.findall(r'<d>[^<]*</d>', body)
        cn_dlgs = re.findall(r'<d>[^<]*</d>', tbl.get(code, ''))
        if dlgs != cn_dlgs:
            errs.append((code, f'06 <d> 台词未逐字与 05 中文版一致：{dlgs} != {cn_dlgs}'))
        en_slots, cn_slots = _slots(body), _slots(tbl.get(code, ''))
        for key in ('Subject', 'Picture', 'audio', 'S'):
            if en_slots[key] != cn_slots[key]:
                errs.append((code, f'06 <{key}>/说话人号集合与 05 不一致：'
                                   f'{sorted(en_slots[key])} != {sorted(cn_slots[key])}'))
        outside = re.sub(r'<d>[^<]*</d>', '', body)
        cjk = sorted(set(re.findall(r'[\u3400-\u4dbf\u4e00-\u9fff]', outside)))
        if cjk:
            errs.append((code, f'06 <d> 外残留汉字 {"".join(cjk)}'))
        dd = re.search(r'^detailed_description:\s*\n([\s\S]*?)(?=^overall_soundscape:\s*$)', body, re.M)
        dd_text = re.sub(r'<d>[^<]*</d>', '', dd.group(1)) if dd else ''
        words = re.findall(r"[A-Za-z][A-Za-z'-]*", dd_text)
        if len(words) < 60:
            errs.append((code, f'06 detailed_description 英文实词 {len(words)} < 60'
                               '（疑似英文骨架/空壳，须直接撰写英文正文）'))
    return errs


def check():
    errs = []
    # 引导是否真的生效：只看逐镜开关，不只看 GUIDE_FRAMES 档位
    _gf = getattr(D, 'shot_guide', None)
    guided_any = any(bool(_gf(s)) for s in D.SHOTS) if _gf else False

    # ★ v1.6.57 分段续写时间轴门（来源：TimelineDirector 分段 Agent 规范 §1.1–1.4）：
    #   四参数先行 + overlap_seconds/overlap_start/new_content 按规则原文独立重算，
    #   不调用 build.segment_timeline（防生成链与校验共用函数导致规则错也一起错）。
    _fps = getattr(D, 'FPS', 24)
    _frames = getattr(D, 'GUIDE_FRAMES', 0)
    if not _fps or _fps <= 0:
        errs.append(('分段时间轴', f'FPS 非法：{_fps}（须正数）'))
    if _frames and _frames not in (1, 5, 22, 39, 56):
        errs.append(('分段时间轴', f'GUIDE_FRAMES={_frames} 非法（应 1/5/22/39/56 或 0）'))
    for _i, _s in enumerate(D.SHOTS):
        _dur = float(_s.get('dur') or getattr(D, 'DUR', 4))
        if _dur < 4 or _dur > _SEG_CAP or abs(_dur - round(_dur)) > 1e-9:
            errs.append((_s['code'], f'分段时长 {_dur}s 非整数 4–{_SEG_CAP}s（分辨率 {_MP}MP 档上限 {_SEG_CAP}s，H3 工作流只收整数秒）'))
        if _frames:
            _ov = _frames / float(_fps)
            _ovs = round(_dur - _ov, 6)
            if _ovs < 0:
                errs.append((_s['code'], f'段长 {_dur}s < overlap_seconds {_ov:.3f}s → Guide 尾镜无空间'))
            # 有效新增时长：首段=完整时长，后续段=duration-overlap；用于剧情密度门。
            _new = _dur if _i == 0 else round(_dur - _ov, 6)
            _talk = str(_s.get('line') or '')
            if _talk and len(_talk) > (_new * 6):
                errs.append((_s['code'], f'剧情密度超标：有效新增 {_new:.3f}s 容不下 {len(_talk)} 字台词'
                              '（>6字/秒，收窄到一个核心事件或拆镜）'))

    # v1.6.55 独立规则门：不调用 D.shot_guide，按规则原文独立算一遍期望值再逐段对账。
    # 防止「生成链与校验器共用同一函数→规则写错却一起错」的假通过。
    def _expect_guide(idx, seq):
        if idx <= 0 or not getattr(D, 'GUIDE_FRAMES', 0):
            return False
        cur, prev = seq[idx], seq[idx - 1]
        if cur.get('scene') != prev.get('scene'):
            return False
        _sc = lambda x: (not (x.get('chars') or []) and '无视线' in str(x.get('eyes') or ''))
        pc, cc = set(prev.get('chars') or []), set(cur.get('chars') or [])
        if pc == cc:
            return True
        return (_sc(cur) and bool(pc)) or (_sc(prev) and bool(cc))
    for _i, _s in enumerate(D.SHOTS):
        _want = _expect_guide(_i, D.SHOTS)
        _got = bool(_gf(_s)) if _gf else False
        if _want != _got:
            errs.append((_s['code'], f'shot_guide 违反 v1.6.55 规则：期望 {_want}，实际 {_got}'
                          '（同场景同人物 / 人物↔空镜开，换人换场关）'))
        # 空镜段开引导须登记 SCENERY_FOCUS（镜头移向的空镜主体），否则措辞泛化、空间锚不清。
        if _got and (not (_s.get('chars') or []) and '无视线' in str(_s.get('eyes') or '')):
            if _i > 0 and (D.SHOTS[_i - 1].get('chars') or []):
                if not (getattr(D, 'SCENERY_FOCUS', {}) or {}).get(_s.get('no')):
                    errs.append((_s['code'], '人物→空镜开引导但缺 SCENERY_FOCUS[镜号]（空镜主体锚）'))

    roles = {n for n, a in D.ASSETS.items() if a['type'] == '角色'}
    txt_dir = os.path.join(ROOT, '逐镜投喂')

    # -1) 立项锁台账门（开工硬门机检，v1.6.11）：九项锁须 user 勾选 + 凭证 + 时间戳。
    #     台账取 data.py 的 LOCK_LEDGER 常量；无常量则回退读项目根 00_立项包.md。
    #     check_locks.py 未随项目部署时，按缺机检能力 FAIL，不允许静默跳过。
    _ledger = getattr(D, 'LOCK_LEDGER', None)
    if not _ledger:
        _p = os.path.join(ROOT, '00_立项包.md')
        _ledger = io.open(_p, encoding='utf-8').read() if os.path.exists(_p) else None
    if check_locks is None:
        errs.append(('立项锁', '缺 check_locks.py，无法机检九项锁凭证（禁止跳过立项锁门）'))
    elif not _ledger:
        errs.append(('立项锁', '缺 LOCK_LEDGER 台账（data.py 常量或 00_立项包.md）——无台账=无法证明锁来自用户'))
    else:
        _lp, _lf, _lw = check_locks.audit_text(_ledger)
        for _m in _lf:
            errs.append(('立项锁', _m))

    # 0) 00 故事梗概（创作初衷锚点）
    sy = getattr(D, 'SYNOPSIS', None)
    if not sy:
        errs.append(('故事梗概', '缺 SYNOPSIS 数据'))
    else:
        sp = os.path.join(ROOT, '00_故事梗概.md')
        if not os.path.exists(sp):
            errs.append(('故事梗概', '缺 00_故事梗概.md'))
        else:
            st = io.open(sp, encoding='utf-8').read()
            for k in ('一句话梗概', '创作初衷', '主题', '改编铁律', '开场钩子'):
                if k not in st:
                    errs.append(('故事梗概', f'缺段 {k}'))
        for k in ('logline', 'intent', 'theme', 'structure', 'arcs', 'hook', 'redlines'):
            if k not in sy:
                errs.append(('故事梗概', f'SYNOPSIS 缺键 {k}'))
    # 0b) 开场钩子模式门（画外旁白为可选项，按剧本内容三选一）
    try:
        hm = hook_mode()
    except ValueError as e:
        hm = 'narration'
        errs.append(('HOOK_MODE', str(e)))
    hooks = hook_shots()
    narr_shots = [s for s in D.SHOTS if s['speaker'] == 0]
    _vpath = os.path.join(ROOT, '04_音色参考提示词.md')
    _vtext = io.open(_vpath, encoding='utf-8').read() if os.path.exists(_vpath) else ''
    if hm == 'narration':
        if not (2 <= len(hooks) <= 3):
            errs.append(('开场钩子', f'narration 模式需 2–3 镜钩子，实际 {len(hooks)}'))
        for s in hooks:
            if s.get('tag') != '开场钩子·旁白':
                errs.append((s['code'], 'narration 钩子须 tag=开场钩子·旁白'))
            if s['speaker'] != 0:
                errs.append((s['code'], '开场钩子须用 speaker=0 画外旁白'))
            if not s['line']:
                errs.append((s['code'], '开场钩子缺旁白词'))
        for s in narr_shots:
            if s not in hooks:
                errs.append((s['code'], '非开场钩子镜不得用 speaker=0 画外旁白'))
        for k in ('VOICE', 'VOICE_DESC', 'VOICE_LABEL'):
            if 0 not in getattr(D, k, {}):
                errs.append(('旁白音色', f'{k} 缺 0 号画外旁白'))
        if '## 音频0 ·' not in _vtext:
            errs.append(('旁白音色', '06 音色缺 音频0 旁白条目'))
    elif hm == 'in_scene':
        if not (1 <= len(hooks) <= 3):
            errs.append(('开场钩子', f'in_scene 模式需 1–3 镜钩子，实际 {len(hooks)}'))
        for s in hooks:
            if s.get('tag') != '开场钩子·入戏':
                errs.append((s['code'], 'in_scene 钩子须 tag=开场钩子·入戏'))
            if s['speaker'] == 0:
                errs.append((s['code'], 'in_scene 模式禁用画外旁白（speaker=0）'))
            if s['speaker'] and D.ASSETS.get(s['speaker'], {}).get('type') != '角色':
                errs.append((s['code'], '入戏钩子说话人须为角色资产号'))
            if not s['line'] and not s['action']:
                errs.append((s['code'], '入戏钩子须有台词或动作'))
        if narr_shots:
            errs.append(('开场钩子', 'in_scene 模式全片不得有 speaker=0 画外旁白'))
        if '## 音频0 ·' in _vtext:
            errs.append(('旁白音色', 'in_scene 模式 04 不得输出 音频0 旁白条目'))
    else:  # none
        if hooks:
            errs.append(('开场钩子', f'none 模式不得有钩子镜，实际 {len(hooks)}'))
        if narr_shots:
            errs.append(('开场钩子', 'none 模式全片不得有 speaker=0 画外旁白'))
        if '## 音频0 ·' in _vtext:
            errs.append(('旁白音色', 'none 模式 04 不得输出 音频0 旁白条目'))
    if hm != 'narration':
        for s in D.SHOTS:
            fp = os.path.join(txt_dir, s['code'] + '.txt')
            if os.path.exists(fp) and '画外旁白以' in io.open(fp, encoding='utf-8').read():
                errs.append((s['code'], f'{hm} 模式 H3 残留画外旁白句式'))
    _want_voices = {f'## 音频{n} ·' for n, _ in voice_entries()}
    for _h in _want_voices:
        if _h not in _vtext:
            errs.append(('音色', f'04 缺音色条目 {_h}'))

    # 1) 逐镜 txt 存在且完整
    files = set(os.path.splitext(f)[0] for f in os.listdir(txt_dir)) if os.path.isdir(txt_dir) else set()
    want = set(s['code'] for s in D.SHOTS)
    if files != want:
        errs.append(('TXT', f'缺失={sorted(want-files)} 多余={sorted(files-want)}'))

    # 4e 全局反套模板门：整片不得所有镜都用同一套默认表演三拍（题材通用，不绑定情绪词库）
    _beats = [FD.direction(x, i, D.SHOTS, D, shot_style_type(x))['beats']
              for i, x in enumerate(D.SHOTS)]
    if len(D.SHOTS) >= 4 and all(b == FD.DEFAULT_BEATS for b in _beats):
        errs.append(('导演决策层', '全片表演三拍 identical=默认档 → 属套模板，须按情绪/镜型分化'))
    _dirs = [FD.direction(x, i, D.SHOTS, D, shot_style_type(x)) for i, x in enumerate(D.SHOTS)]
    if len(D.SHOTS) >= 4 and len(set(d['beats'] for d in _dirs)) < 2:
        errs.append(('导演决策层', '全片表演三拍只有 1 种 → 套模板，须按情绪分化'))
    if len(D.SHOTS) >= 4 and len(set(d['leave'] for d in _dirs)) < 3:
        errs.append(('导演决策层', '全片出画句不足 3 种 → 套模板，须按情绪/动作分化'))

    tbl = {}
    for s in D.SHOTS:
        fp = os.path.join(txt_dir, s['code'] + '.txt')
        if not os.path.exists(fp):
            continue
        t = io.open(fp, encoding='utf-8').read()
        tbl[s['code']] = t

        # 2) 看板六段式 + 段序 + 时长 ≤5
        for k in SIX:
            if k not in t:
                errs.append((s['code'], '缺六段字段 ' + k))
        pos = [t.find(k) for k in SIX]
        if pos != sorted(pos) or -1 in pos:
            errs.append((s['code'], '六段顺序错乱'))
        # 整数秒门：4–{分辨率档上限}s，且与 DUR_BY_NO 单一真相源一致（模板可空）
        if not isinstance(s['dur'], int) or not (4 <= s['dur'] <= _SEG_CAP):
            errs.append((s['code'], f'时长 {s["dur"]}s 非 4–{_SEG_CAP}s 整数秒（分辨率 {_MP}MP 档上限 {_SEG_CAP}s）'))
        _dbn = getattr(D, 'DUR_BY_NO', {})
        if s.get('no') and s['no'] in _dbn and s['dur'] != _dbn[s['no']]:
            errs.append((s['code'], f'时长 {s["dur"]}s != DUR_BY_NO[{s["no"]}]={_dbn[s["no"]]}'))
        # 一镜到底门：仅段内单 shot 的长镜(≥8s)才标「一镜到底」；段内多 shot（V8 多切镜）靠
        # [Shot k] 切点衔接，不写也不得写「一镜到底」。
        _nshots = len(s.get('_shots') or [s])
        if _nshots == 1:
            if s['dur'] >= 8 and '一镜到底' not in t:
                errs.append((s['code'], '长镜缺「一镜到底」标注'))
            if s['dur'] < 8 and '一镜到底' in t:
                errs.append((s['code'], '非长镜却带「一镜到底」标注'))
        else:
            if f'[Shot {_nshots}]' not in t:
                errs.append((s['code'], f'段内 {_nshots} shot 但缺 [Shot {_nshots}]'))
            if '一镜到底' in t:
                errs.append((s['code'], '段内多 shot 却残留「一镜到底」'))
        # 单人镜召唤第二人门（v1.6.34）：单人镜画面区若朝向虚设对象做接触/指向/等待反应，
        # H3 会凭空生成不存在的第二人（实测 S04 多出一张脸）。双人对戏镜（对方已挂 <Subject>）豁免。
        _SUMMON = ('空座', '空位', '等她反应', '等他反应', '等对方', '找反应', '等追问', '静候对方')
        for _sh in (s.get('_shots') or [s]):
            _roles_here = [c for c in (_sh.get('chars') or []) if D.ASSETS.get(c, {}).get('type') == '角色']
            if len(_roles_here) > 1:
                continue  # 双人对戏：看向在场对象是合法调度
            _field = ' '.join(str(_sh.get(k) or '') for k in ('frame', 'action', 'eyes', 'expression', 'micro'))
            for _w in _SUMMON:
                if _w in _field:
                    errs.append((s['code'], f'单人镜召唤虚设对象[{_w}] → 画面多出第二人'))
                    break
        # 有台词镜「俯拍+不抬头」门（v1.6.36）：俯拍机位叠加绝不抬头/头也不抬，
        # H3 会把脸完全藏住（实测人物不露脸且台词口型无从对应）。无台词空镜、背身情绪镜豁免。
        _NO_FACE = ('绝不抬头', '不抬头', '头也不抬', '始终低头', '低头伏案')
        for _sh in (s.get('_shots') or [s]):
            if not (_sh.get('line') or ''):
                continue  # 无台词镜/空镜
            _roles_here = [c for c in (_sh.get('chars') or []) if D.ASSETS.get(c, {}).get('type') == '角色']
            if not _roles_here:
                continue
            _field = ' '.join(str(_sh.get(k) or '') for k in
                              ('frame', 'action', 'eyes', 'expression', 'camera', 'micro'))
            if '俯拍' in _field and any(_w in _field for _w in _NO_FACE):
                errs.append((s['code'], '俯拍+不抬头 → 人物不露脸，改平视并抬眼'))
        # 景别正向锁脸门（v1.6.42）：人物出镜段须有「正向锁脸」表达（头肩/脸完整入画、
        # 面部朝镜头/抬眼直视镜头等），否则 H3 把抽象「中景/近景+低头」执行成下半身出镜。
        # 关键：只认正向陈述；禁 v1.6.41 旧负向句（「不裁切/不切头/不裁成半身」会被
        # H3 语义模型反向激活成画面指令）。局部特写（绣鞋/瞳孔/握手）与纯空镜豁免。
        _seg_roles = [c for c in (s.get('chars') or []) if D.ASSETS.get(c, {}).get('type') == '角色']
        _NEG_FRAMING = ('不裁切', '不切头', '不裁成半身', '取景保护：')
        if any(w in t for w in _NEG_FRAMING):
            errs.append((s['code'], '残留负向取景句 → H3 反向激活裁切，改正向「头肩完整入画」'))
        _FACE_OK = ('头肩与面部完整入画', '脸完整入画', '抬眼直视镜头',
                    '脸正对镜头', '面部完整', '脸完整',
                    # v1.6.56：远景/中远景是全身入画，锁脸走宽景句而非头肩句
                    '人物全身入画', '面部朝向镜头方向可辨')
        if _seg_roles:
            _local_closeup = ('特写' in t and any(w in t for w in ('绣鞋', '瞳孔', '握紧', '鸟喙')))
            if not _local_closeup and not any(w in t for w in _FACE_OK):
                errs.append((s['code'], '人物出镜段缺正向锁脸句 → 近景/低头易裁成下半身'))
        # 道具连续性门：props 挂载道具须在正文被提及；数据正文禁非规范英文残留
        _pkw = getattr(D, 'PROP_KEYWORDS', {})
        if not str(s.get('tag') or '').startswith('开场钩子'):
            _body = s['frame'] + s['action'] + s['micro'] + s['line']
            for _p in s['props']:
                if _p in _pkw and not any(k in _body for k in _pkw[_p]):
                    errs.append((s['code'], f'props[{_p}] 正文零提及→道具凭空出现'))
        for _f in ('frame','action','micro','expression','eyes','camera'):
            _en = [w for w in re.findall(r'[A-Za-z]{3,}', str(s.get(_f,''))) if w.lower() != 'fps']
            if _en:
                errs.append((s['code'], f'字段 {_f} 含英文残留 {sorted(set(_en))}'))
        # 资产图零复述门（v1.6.43）+ 声音零描述门（v1.6.44，用户裁定）：
        # 外观全由 <Picture N> 承载、声音全由 <audio N> 参考音频承载，提示词只写「引用哪张图/
        # 哪段音频」，不复述外观、不写音色文字。定义行只允许「名（来自 <Picture N>）+ 参考音频」，
        # retention 只允许泛指「参考图外观全程保留」。凡复述外观、列具体标志物、写「音色：…」
        # 或正文写「以…声说」音色描述即 FAIL。
        # 撤销 v1.6.7 的 LOOK_PHASE 文字锚门：其前提（提示词写外观）已不成立，
        # 跨镜外观一致性现在完全靠阶段对应的参考图，不靠文字。
        _defs = t.split('subject_definitions:')[1].split('summary:')[0] if 'subject_definitions:' in t else ''
        _ret = t.split('retention_analysis:')[1].split('detailed_description:')[0] if 'retention_analysis:' in t else ''
        # 新格式：<Subject N>=名（来自 <Picture N>）。旧格式在「名」与「（来自」之间有
        # 「：外观描述」。精确判定：名之后的第一个字符必须是「（」，不得是「：」+长描述。
        for _ln in _defs.splitlines():
            _ln = _ln.strip()
            if not _ln.startswith('<Subject '):
                continue
            _head = _ln.split('=', 1)[-1]  # 名（来自 <Picture N>）。参考音频 <audio N>…
            # 允许「名」后直接「（来自」；若出现「名：…（来自」即旧格式外观复述
            if re.match(r'^[^（：]+：', _head):
                errs.append((s['code'], '定义行复述资产图外观 → 只写「名（来自 <Picture N>）」+参考音频'))
        for _ln in _ret.splitlines():
            if 'fully_preserved' in _ln and '参考图外观全程保留' not in _ln:
                errs.append((s['code'], 'retention 列了具体标志物 → 改为泛指「参考图外观全程保留」'))
        # 声音零描述门（v1.6.44）：提示词里不写音色文字，声音靠 <audio N> 参考音频调用。
        # 定义行「音色：…」、正文「以…声说/以{D.VOICE}说」、任何声线文字复述均 FAIL。
        if '音色：' in t or '音色:' in t:
            errs.append((s['code'], '提示词残留「音色：…」文字 → 只保留「参考音频 <audio N>」'))
        if re.search(r'以[^，。；]{1,40}(?:声|音色|嗓音|声音)[^，。；]{0,20}说[：:]', t):
            errs.append((s['code'], '正文残留「以…声说」音色文字 → 声音靠 <audio N> 调用'))
        # 数据层声线描述串（D.VOICE[n]）若原样出现在提示词即 FAIL（更严，防换皮写法）
        for _n, _voice in (getattr(D, 'VOICE', {}) or {}).items():
            if _voice and len(str(_voice)) >= 4 and str(_voice) in t:
                errs.append((s['code'], f'提示词复述声线文字（VOICE[{_n}]）→ 只保留参考音频调用'))
                break
        # 场景陈设零复述门（v1.6.45，用户裁定）：参考生视频时场景图已承载静态陈设与常驻光线，
        # 正文只写空间关系/动作/动态光变。扫描 detailed_description 正文短句，
        # 纯静态陈设短句（含陈设词、无动作/空间关系/动态光变信号）即 FAIL。
        # 兜底句「背景是/前景可见<Subject N>」是空间关系、且含 <Subject> 标签，不在此列。
        _detail = t.split('detailed_description:')[1].split('overall_soundscape:')[0] \
            if 'detailed_description:' in t else ''
        for _seg in re.split(r'[，；。\n]', _detail):
            _sg = _seg.strip()
            if not _sg or '<Subject' in _sg or '<d>' in _sg or '[' in _sg:
                continue
            if any(w in _sg for w in _LIGHT_MOTION):
                continue
            # 强静态光线词（动态变化已豁免）→ 陈设复述
            if any(w in _sg for w in _SCENE_STRONG_DECOR):
                errs.append((s['code'], f'正文残留静态光线陈设「{_sg[:24]}」→ 参考图承载，不文字复述'))
                continue
            if any(w in _sg for w in _RELATION_ACTS):
                continue
            # 弱陈设（背景/作底/墙面/屏风等）：去陈设词后残差 ≤4 字即纯陈设。
            _residue = _sg
            for _w in sorted(_SCENE_DECOR_WORDS + _DECOR_TAILS, key=len, reverse=True):
                _residue = _residue.replace(_w, '')
            _is_decor = (_sg.endswith(_DECOR_TAILS)
                         or any(w in _sg for w in _SCENE_DECOR_WORDS))
            if _is_decor and len(_residue.strip()) <= 4:
                errs.append((s['code'], f'正文残留静态场景陈设「{_sg[:24]}」→ 参考图承载，只写空间关系/动作'))
        # 无 I2VA / 旧协议残留（<Picture N> 是新格式合法 token，不能整串禁）
        for k in ['For the target video', 'integrated_multimodal_description:',
                  '严格按照 <Picture 1>', 'duration_seconds:', 'Reference assets (<=9):', '=@']:
            if k in t:
                errs.append((s['code'], '残留旧字段 ' + k))

        # 3) 图号对齐（用户裁定 2026-11-30 晚）：定义号/retention 号 == 资产图全局号，
        #    跨镜一致，不再「每镜从 1 重排」；导演台执行前自动压缩到 H3 位置 1..k。
        refs = ref_assets_of(s)
        loc = {g: g for g in refs}  # 全局号恒等映射，兼容后续说话人/音色门
        slots = list(refs)
        defs_block = t.split('subject_definitions:')[1].split('summary:')[0]
        defs = re.findall(r'<Subject (\d+)>=', defs_block)
        if [int(x) for x in defs] != slots:
            errs.append((s['code'], f'定义号 {defs} != 资产图全局号 {slots}（每镜重排已禁用）'))
        if len(slots) > 9:
            errs.append((s['code'], f'单镜引用资产图 {len(slots)} 张 > H3 上限 9：{slots}'))
        # v0.44.28：本段是否真的有台词（多 shot 段任一 shot 有 line 即算）。
        # 无台词段不再声明参考音频（build.py 同步），音频相关门全部按此条件放宽——
        # 无 <d> 段挂人声参考会激活 H3 语音分支 → 无台词段开口乱说。
        _seg_has_line = bool(s.get('line')) or any(sh.get('line') for sh in (s.get('_shots') or []))
        for n, line in zip(slots, defs_block.strip().split('\n')):
            if f'（来自 <Picture {n}>）' not in line:
                errs.append((s['code'], f'定义缺 <Picture {n}>（须为全局资产号）'))
            # <audio N> 是全局号 = 音色资产号+1 = 角色资产号+1（renumber_h3 统一 +1）
            if (D.ASSETS[n]['type'] == '角色' and _seg_has_line
                    and f'参考音频 <audio {n + 1}>' not in line):
                errs.append((s['code'], f'角色定义缺参考音频调用 <audio {n + 1}>（音色不写文字，靠参考音频）'))
        ret_block = t.split('retention_analysis:')[1].split('detailed_description:')[0]
        rets = re.findall(r'<Subject (\d+)>（出现于', ret_block)
        if [int(x) for x in rets] != slots:
            errs.append((s['code'], f'retention号 {rets} != 资产图全局号 {slots}'))
        if 'fully_preserved' not in ret_block:
            errs.append((s['code'], 'retention 缺 fully_preserved'))
        # ★v1.6.57 音频关系行门（官方 ref-en §4.2）：本镜实际启用的每个参考音频
        #   须在 retention 用音频枚举单独一行；本 skill 一律 reference（仅作声音参考）。
        _vd = getattr(D, 'VOICE_DESC', {})
        _want_audio = set()
        if _seg_has_line:
            _want_audio = {n + 1 for n in slots if D.ASSETS[n].get('type') == '角色'}
            _fk = free_speaker_key()
            # v1.6.60：多 shot 段每个说话人各挂各自参考音频，期望值覆盖段内所有
            # 有台词的 shot 的说话人（段级 speaker 仅首镜，不足以覆盖）。
            _speakers = [s['speaker']]
            for _sh in (s.get('_shots') or []):
                if _sh.get('speaker') is not None:
                    _speakers.append(_sh.get('speaker'))
            for _spk in _speakers:
                _cand = (_spk if _spk in _vd else
                         _fk if _fk is not None
                         else next((c for c in (s.get('chars') or []) if c in _vd), None))
                if _cand is not None:
                    _want_audio.add(_cand + 1)
        _got_audio_ret = {int(x) for x in re.findall(r'<audio (\d+)>（出现于', ret_block)}
        if _got_audio_ret != _want_audio:
            errs.append((s['code'], f'retention 音频行 {sorted(_got_audio_ret)} != 本镜启用音频 {sorted(_want_audio)}'
                          '（须每个音频一行、reference 枚举）'))
        for _ln in ret_block.strip().split('\n'):
            if re.match(r'<audio \d+>', _ln) and 'reference -' not in _ln:
                errs.append((s['code'], f'retention 音频枚举非法（应 reference）：{_ln[:40]}'))
        # v1.6.63：(SN) 码已剥除，说话人改以「<Subject N>严格对口型」点名对账
        for mm in re.finditer(r'<Subject (\d+)>严格对口型', t):
            if int(mm.group(1)) not in slots:
                errs.append((s['code'], f'说话人 <Subject {mm.group(1)}> 未挂本镜资产图 {slots}'))

        # 4) 表演 / 镜头语言 / 台词 / 口型
        e, ex, ey, micro, cam = D.PERF[s['no']]
        # 纯景物空镜（无在场主体且 PERF 标「无视线」）走景物文案，豁免表情/眼神逐字对账
        _scenery = (not (s.get('chars') or []) and '无视线' in str(ey))
        # v1.6.39：H3 正文改用精简四元组「情绪X，表情Y，Z；N秒内…」，景物空镜不再写情绪/表情/眼神
        perf_keys = ([] if _scenery else [f'情绪{e}', f'表情{ex}', f'{ey}'])
        # 多 shot 段：每个 shot 用自己的 dur/表演，段级 "{dur}秒内{micro}" 不再逐字进 H3，
        # 改逐 shot 对账；单 shot 段维持原逐字门。
        _shots_h = s.get('_shots') or [s]
        if len(_shots_h) > 1:
            _dur_keys = [f"{sh.get('dur')} 秒内{sh.get('micro')}" for sh in _shots_h
                         if sh.get('micro')]
            _perf_keys = perf_keys  # 段级情绪/表情/眼神仍首 shot 对账
        else:
            _dur_keys = [f"{s['dur']} 秒内{micro}"]
            _perf_keys = perf_keys
        # v1.6.49：build.py 写正文时机位经 framing_of（正向锁脸）+ strip_scene_decor 规范化，
        # 段级 PERF cam 是原文（顿号分隔），逐字比对必然 FAIL。按同一规范化后再对账。
        # v1.6.60：多 shot 段每个 shot 机位独立（段级 cam 仅首镜），须逐 shot 对账每个
        # shot 的 camera 都进正文；单 shot 段维持段级 cam 门。
        if len(_shots_h) > 1:
            _cam_keys = []
            for _sh in _shots_h:
                _c = _sh.get('camera') or _sh.get('micro') or ''
                if _c:
                    _cam_keys.append(strip_scene_decor(framing_of(_c, _sh)))
        else:
            _cam_keys = [strip_scene_decor(framing_of(cam, s))]
        for k in _perf_keys + _dur_keys + ['[Shot 1]'] + _cam_keys:
            if k not in t:
                errs.append((s['code'], 'H3缺 ' + k[:20]))
        if s['line']:
            # 多 shot 段：台词逐 shot 进各自 <d>，段级整句拼串不再连续出现。
            _dshots = s.get('_shots') or [s]
            if len(_dshots) > 1:
                for _sh in _dshots:
                    if _sh.get('line') and f"<d>[Chinese] {_sh['line']}</d>" not in t:
                        errs.append((s['code'], f"台词未逐字进<d>（段内原镜{_sh.get('_shot_no')}）"))
            elif f"<d>[Chinese] {s['line']}</d>" not in t:
                errs.append((s['code'], '台词未逐字进<d>'))
            # v1.6.34 台词隔离门：时间窗/口型锁必须前置到 <d> 之前，台词后不得跟中文指令。
            # 根因：H3 语音分支把 <d> 后紧邻的「起念/念完/话语/续说」等中文当成待念台词。
            _n_lines = sum(1 for _sh in _dshots if _sh.get('line')) if len(_dshots) > 1 else (1 if s.get('line') else 0)
            if _n_lines:
                # v0.44.28：「台词时段」改「人声时段」，旧看板兼容双计数
                _n_tb = t.count('人声时段 ') + t.count('台词时段 ')
                _n_quiet = t.count('其余时间画面安静')
                if _n_tb < _n_lines:
                    errs.append((s['code'], f'台词时间窗缺失或未前置（需{_n_lines}实{_n_tb}）→ 易自编'))
                if _n_quiet < _n_lines:
                    errs.append((s['code'], f'台词安静收束缺失（需{_n_lines}实{_n_quiet}）'))
            # v1.6.59：台词殿后铁律——</d> 后只允许空白/收尾标点，任何中文实质指令
            # （含收势句「末 X 秒画面收势定格」）都会被 H3 语音分支当待念文本 → 乱说话。
            for _m in re.finditer(r'</d>([^\n]{0,80})', t):
                _after = _m.group(1).strip()
                if re.search(r'[\u4e00-\u9fff]', _after):
                    errs.append((s['code'], f'</d> 后跟中文指令「{_after[:24]}」→ H3 语音分支误念乱说话'))
                    break
            if s['speaker'] != 0 and '严格对口型（lip-sync）' not in t:
                errs.append((s['code'], '缺口型锁'))
            if s['speaker'] == 0:
                if '旁白不出镜' not in t:
                    errs.append((s['code'], '旁白未声明不出镜'))
                # v0.44.28 乱说话根治⑤：旁白也须显式绑定音色并紧贴 <d>
                if (s['line'] and 0 in (getattr(D, 'VOICE_DESC', {}) or {})
                        and '旁白（人声 <audio 1>）开口说话，对口型：<d>' not in t):
                    errs.append((s['code'], '旁白锚点缺「（人声 <audio 1>）开口说话，对口型：<d>」绑定'))
            elif s['speaker']:
                sp = D.ASSETS[s['speaker']]['name']
                if s['speaker'] not in loc or f"<Subject {loc[s['speaker']]}>严格对口型" not in t:
                    errs.append((s['code'], '未以<Subject N>严格对口型点名说话人 ' + sp))
                # v0.44.28：说话人锚点须显式绑定音色（（人声 <audio N>））并紧贴 <d>，
                # 防「<d> 前最后主体是倾听者/道具」时台词派错人。
                if (s['speaker'] in (getattr(D, 'VOICE_DESC', {}) or {})
                        and f"（人声 <audio {s['speaker'] + 1}>）开口说话，对口型：<d>" not in t):
                    errs.append((s['code'],
                                 f'说话人锚点缺「（人声 <audio {s["speaker"] + 1}>）开口说话，对口型：<d>」绑定'))
                for c in roles:
                    if c in s['chars'] and c != s['speaker'] and c in loc:
                        if f"<Subject {loc[c]}>" not in t or '保持闭口' not in t:
                            errs.append((s['code'], '未锁另一人 ' + D.ASSETS[c]['name']))
        else:
            # v1.6.56：无人物空镜写「人物保持闭口」语义矛盾（画面无人物可闭口）。
            _empty_here = (not (s.get('chars') or [])
                           and '无视线' in str(s.get('eyes') or ''))
            if _empty_here:
                if '无人物开口' not in t:
                    errs.append((s['code'], '无人物空镜缺「无人物开口」声明'))
                if '保持闭口，不做说话或口型动作' in t:
                    errs.append((s['code'], '无人物空镜残留「人物保持闭口」→ 语义矛盾'))
            elif '保持闭口，不做说话或口型动作' not in t:
                errs.append((s['code'], '无台词镜缺闭口锁'))
            # v1.6.61 静默根治门：无台词段必须带「本段没有台词…只保留环境声」静默声明，
            # 防 H3 把参考音频/正文当成要念的内容 → 无台词段开口乱说。
            if '本段没有台词' not in t:
                errs.append((s['code'], '无台词段缺静默声明（本段没有台词）→ 易开口乱说'))
        # v1.6.61 人物锚定门：非引导段带角色时须写「画面中只有N人」正向锁定，防幻觉多余人物。
        # v1.6.60：多 shot 段的段级 chars 仅首镜，不能代表整段在场人物，改用逐 shot 对账
        # （景别/机位门已覆盖），此处只对单 shot 段执行，避免误伤合并段。
        if _seg_roles and not D.shot_guide(s) and len(_shots_h) == 1:
            if len(_seg_roles) == 1:
                if f"画面中只有一个人，<Subject {loc[_seg_roles[0]]}>是唯一的出场人物。" not in t:
                    errs.append((s['code'], '非引导单人段缺人物锚定（画面中只有一个人）'))
            else:
                _nm = "、".join(f"<Subject {c}>" for c in _seg_roles if c in loc)
                if f"画面中只有两个人，{_nm}是全部的出场人物。" not in t:
                    errs.append((s['code'], '非引导双人段缺人物锚定（画面中只有两个人）'))

        # 4d) 风格参数按镜型匹配门（v1.6.17）：不得一股脑把同一套参数塞进所有镜
        _typ = shot_style_type(s)
        _expect_style = style_line(s)
        _detail0 = t.split('detailed_description:', 1)[-1].lstrip('\n')
        if not _detail0.startswith(_expect_style + '\n'):
            errs.append((s['code'], f'风格参数未按镜型 {_typ} 注入（与 style_line 不一致）'))
        if _typ != 'action':
            for w in ('快切连打', '武戏节奏', '拳脚', '格斗', '对打', '兵刃相接'):
                if w in t:
                    errs.append((s['code'], f'非武打镜残留动作档词「{w}」'))
        else:
            # 反错配：标了 action 档但本镜正文无武打内容 → 属于套模板，FAIL
            body = ' '.join(str(s.get(k) or '') for k in ('tag', 'action', 'frame', 'micro'))
            if not any(w in body for w in ACTION_WORDS):
                errs.append((s['code'], '标 action 档但分镜正文无武打内容（应按内容判镜型）'))

        # 导演阐述不进 H3 正文（v1.6.32 起）：镜头调度/表演三拍/物理接触属给人看的
        # 分镜脚本内容，由 build_board 的 board_text 承载，不塞进给 H3 的正文。
        # 反套模板门已上移到数据层（见上方对 FD.direction() 的多样性检查），不依赖 H3 文本。

        # 4a) 段间引导安全模式 v6：音频 pin 已源码关闭 + 合法帧档位 + 非 <d> 区零说话语义
        frames = getattr(D, 'GUIDE_FRAMES', 0)
        sec = getattr(D, 'OVERLAP_SEC', 0.0)
        tc = getattr(D, 'OVERLAP_TC', '00:00.000')
        fps = getattr(D, 'FPS', 24)
        audio_sec = getattr(D, 'AUDIO_GUIDE_SEC', getattr(D, 'AUDIO_GUIDE_FRAMES', 24) / fps)
        margin = getattr(D, 'SILENCE_MARGIN', 0.0)
        repro_sec = getattr(D, 'REPRO_SEC', frames / fps if frames else 0.0)
        first_frame_mode = bool(getattr(D, 'FIRST_FRAME_MODE', frames == 1))
        choices = getattr(D, 'CONTEXT_FRAME_CHOICES', (1, 5, 22, 39, 56))
        _guide_fn = getattr(D, 'shot_guide', None)
        guided = (_guide_fn(s) if _guide_fn else (bool(frames) and s['no'] > 1))
        if guided_any:
            crop_sec = frames / fps
            # v6 硬门①：音频 pin 须已源码关闭；否则裁切须 > 音频窗口（旧物理约束复活）
            if not getattr(D, 'AUDIO_PIN_DISABLED', False) and crop_sec <= audio_sec + 1e-6:
                errs.append(('GUIDE', f'音频pin未关且裁切 {crop_sec:.3f}s ≤ 音频窗口 {audio_sec}s → 开头残留旧音频'))
            # v6 硬门②：帧数须在导演台合法档位
            if frames not in choices:
                errs.append(('GUIDE', f'GUIDE_FRAMES={frames} 非法档位（应 {choices}）'))
            # v6 硬门③：段尾定格须 ≥ 裁切点，保证下段 pin 到闭口区
            if sec < crop_sec - 1e-6:
                errs.append(('GUIDE', f'段尾定格 {sec}s < 裁切 {crop_sec:.3f}s → 下段可能 pin 到说话画面'))
            if guided and f'末 {sec} 秒画面收势定格' not in t:
                errs.append((s['code'], '缺段尾画面定格收势'))
            if guided:
                if '[video continuation + reference generation]' not in t:
                    errs.append((s['code'], '非首段缺续接前缀'))
                sum_block = t.split('summary:')[1].split('retention_analysis:')[0]
                detail = t.split('detailed_description:')[1].split('overall_soundscape:')[0]
                # ★v1.6.57 逐项复现清单门（参考规范 §1.3）：Guide 承接区须逐项覆盖
                #   身份/站位/姿势/表情/视线/动作相位/构图/机位/灯光颜色/道具/声音相位；
                #   用规则原文重算，不调用 build.guide_head。清单用「/」分隔，逐项核对 token。
                _repro_tokens = ('站位', '姿势', '表情', '视线', '动作相位', '构图',
                                 '灯光', '道具', '声音相位')
                _anchor_zone = (detail.split('首帧承接上一段最后一帧')[1].split('随后')[0]
                                if '首帧承接上一段最后一帧' in detail
                                else detail.split('静止画面复现区')[1].split(f'From {tc}')[0]
                                if '静止画面复现区' in detail else '')
                if _anchor_zone:
                    _miss = [k for k in _repro_tokens if k not in _anchor_zone]
                    if _miss:
                        errs.append((s['code'], f'Guide 承接区缺逐项复现要素 {_miss}'
                                      '（身份/站位/姿势/表情/视线/动作相位/构图/机位/灯光颜色/道具/声音相位）'))
                if first_frame_mode:
                    # v7/1 帧首帧锚定：段首声明「首帧承接上一段末帧」，无复现区、无 From 切点。
                    if '首帧承接上一段最后一帧' not in detail:
                        errs.append((s['code'], '引导镜缺首帧锚定承接声明'))
                    if '静止画面复现区' in sum_block or '静止画面复现区' in detail:
                        errs.append((s['code'], '1 帧模式不应残留静止复现区'))
                    if f'From {tc}, without a cut' in detail:
                        errs.append((s['code'], '1 帧模式不应残留 From 切点'))
                    if '首帧承接上一段最后一帧' in detail:
                        anchor = detail.split('首帧承接上一段最后一帧')[1].split('随后')[0]
                        if '<d>' in anchor:
                            errs.append((s['code'], '首帧锚定区出现台词 <d>'))
                else:
                    # v1.6.60：兼容两代写法——skill 通用底座把复现区写在 detail
                    # （「上一段末尾的静止画面复现」/「共 X 秒」），项目侧 v1.6.58
                    # 改为纯语义「稳定复现区」。两者都算复现区声明，避免自产自检失配。
                    if ('静止画面复现区' not in sum_block
                            and '静止画面复现' not in detail
                            and '稳定复现区' not in detail):
                        errs.append((s['code'], '段首缺静止画面复现区'))
                    if f'共 {repro_sec} 秒' not in t:
                        errs.append((s['code'], '段首复现区缺秒数标注'))
                    if f'From {tc}, without a cut' not in detail:
                        errs.append((s['code'], '新剧情缺 From … without a cut 起点（与 Guide 抢时间窗）'))
                    else:
                        repro = detail.split(f'00:00.000–{tc}')[1].split(f'From {tc}, without a cut')[0]
                        if '<d>' in repro:
                            errs.append((s['code'], '复现区内出现台词 <d>'))
                        if s['line'] and not re.search(r'From [\d:.]+, without a cut,[\s\S]*?<d>', detail):
                            errs.append((s['code'], '台词未落在 From 新剧情段'))
            # ★硬门③（提示词层·本次根治）：非台词区零说话语义词。
            # H3 只认 <d> 驱动说话；summary/复现区/段尾/soundscape 出现「台词/补说/尾字/开口…」
            # 即使否定式也会激活说话意图却无 <d> 内容 → 模型自编台词 → 开头乱说。
            # 只扫三个「非台词区」（台词段含 <d> 与紧邻的口型锁，完全不碰，避免误伤）。
            banned = ('台词', '说话', '开口', '发声', '收音', '尾字', '新起句', '补说', '续说',
                      '口型', '闭口', '喙', '嘴唇', '发声部位', '新音节', '音节', '吞咽',
                      '混响', '无残留人声',
                      # v1.6.31 隐晦说话词：rewrite_data/film_direction 注入的文案里
                      # 「接话/话头/抛出/把话…」虽不含「说」字，仍激活 H3 说话意图 → 非 <d> 区自编台词。
                      '接话', '话头', '回话', '搭话', '问话', '对白', '旁白', '台辞',
                      '把话', '撩到', '抛出名字', '话语', '话音', '话锋', '话里', '话外',
                      # v1.6.38 隐晦说话词第二批：情绪/动作标签里的「说服/说合/传话/吩咐/逼问/
                      # 语塞/说完时/数说/低语/喃喃自语/激将的话…」同样激活 H3 说话意图（S06 乱说根因），
                      # 这些是「情绪或动作」而非台词，必须换成纯视觉描述。
                      '说服', '说合', '传话', '吩咐', '逼问', '问话', '答话',
                      '语塞', '语无伦次', '低语', '自语', '喃喃', '说完时', 
                      '的话', '笑着问', '不容分说')

            # v1.6.61：skill 自己注入的正向抑制句含「台词/说话/开口」字眼，但是合法的
            # 「不出声」声明，非 H3 自编台词。扫描前剔除，避免误伤（多 shot 段尾注常见）。
            _LEGAL_SUPPRESS = (
                '声音仅驱动口型，画面保持纯摄影影像',
                '台词仅驱动口型，画面保持纯摄影影像',
                '台词仅驱动口型，画面不显示任何文字',
                '本段没有台词，画面中没有人开口，只保留环境声',
                '本段没有台词，画面无人物，只保留环境声',
                '口型锁定：画面中人物保持闭口，不做说话或口型动作',
                '画面中人物保持闭口，不做说话或口型动作',
                '画面无人物开口，不做口型动作',
                '画面中无人物开口',
            )

            def _scan(zname, zone):
                _z = zone
                for _legal in _LEGAL_SUPPRESS:
                    _z = _z.replace(_legal, '')
                for w in banned:
                    if w in _z:
                        i = _z.index(w)
                        errs.append((s['code'], f'{zname}非台词区含说话语义词[{w}] → 开头乱说：{_z[max(0,i-12):i+12]}'))
                        return

            _scan('summary', t.split('summary:')[1].split('retention_analysis:')[0])
            _scan('soundscape', t.split('overall_soundscape:')[1].split('non_diegetic_music:')[0])
            detail = t.split('detailed_description:')[1].split('overall_soundscape:')[0]
            if guided and first_frame_mode and '首帧承接上一段最后一帧' in detail:
                _scan('首帧锚定区', detail.split('首帧承接上一段最后一帧')[1].split('随后')[0])
            elif guided and f'From {tc}, without a cut' in detail:
                _scan('复现区', detail.split(f'From {tc}, without a cut')[0])
            # v1.6.59：收势句已前置到台词之前（有台词段），故段尾 = 最后一个 </d> 之后，
            # 不再是「收势句之后」。台词区（台词时段/口型锁）是合法豁免，只扫 </d> 之后的尾巴。
            if '<d>' in detail:
                _scan('段尾', detail.rsplit('</d>', 1)[1])
            else:
                tail_mark = f'末 {sec} 秒画面收势定格'
                if tail_mark in detail:
                    _scan('段尾', detail.split(tail_mark)[1])
            # v1.6.31 盲区补齐：detailed_description 的画面/表演区（<d> 之前）也必须零说话语义词。
            # 旧项目 S04 就是在 rewrite_data 的表演描述里写「等对方接话/把话头递给…」，
            # 因不在上面四个扫描区而漏检 → Shot1 生成时自编台词。
            # 只扫第一个 <d> 之前的正文（含风格底/画面/表演），不碰 <d> 与口型锁。
            # 注意剔除紧邻 <d> 的合法台词引导句（旧格式「画外旁白以…说：」/「<Subject N>（SN）以…声说：」，
            # v1.6.44 起正文不再写「以…声说」音色，正则保留仅为兼容旧项目）与无资产发声体口型锁，避免误伤。
            if '<d>' in detail:
                # v1.6.39 门漏洞修复：旧版只取第一个 <d> 之前的画面区，
                # 多 shot 段 Shot 2+ 的 frame/action/emotion 完全漏检
                # （实测「不由分说」「一字一句逼问」带病 0 错通过）。改为逐 <d> 扫每个画面区。
                _zones = []
                _pos = 0
                for _m in re.finditer(r'<d>.*?</d>', detail, re.S):
                    _zones.append(detail[_pos:_m.start()])
                    _pos = _m.end()
                _hidden = ('接话', '话头', '回话', '搭话', '问话', '对白', '台辞',
                           '把话', '撩到', '抛出名字', '话语', '话音', '话锋', '话里', '话外',
                           # v1.6.38 第二批 + v1.6.39 补「不由分说」
                           '说服', '说合', '传话', '吩咐', '逼问',
                           '语塞', '语无伦次', '低语', '自语', '喃喃', '说完时',
                           '的话',
                           '不由分说', '不容分说', '话卡在', '尖叫', '失声')
                for _pre in _zones:
                    _lead = re.findall(r'(?:画外旁白以[^，。；]{0,40}说：|<Subject \d+>（S\d+）以[^，。；]{0,60}说：)', _pre)
                    if _lead:
                        _pre = _pre[:_pre.rfind(_lead[-1])]
                    if not _pre.strip():
                        continue
                    for w in _hidden:
                        if w in _pre:
                            i = _pre.index(w)
                            errs.append((s['code'], f'画面表演区含隐晦说话词[{w}] → 开头乱说：{_pre[max(0,i-12):i+12]}'))
                            break

        # 4b) 参考音频：仅作声音参考，不驱动台词/口型
        vd = getattr(D, 'VOICE_DESC', {})
        free_key = free_speaker_key()
        roles_here = [c for c in s['chars'] if D.ASSETS.get(c, {}).get('type') == '角色']
        audio_n = (s['speaker'] if s['speaker'] in vd
                   else free_key if s['line'] and free_key is not None
                   else next((c for c in roles_here if c in vd), None)) if _seg_has_line else None
        # 参考音频全局号（用户裁定 2026-11-30 音频对称）：<audio G> 的 G=音色资产号+1，
        # 跨镜一致、不再按定义行顺序重排；导演包音频槽 index=G-1，执行前压成 <Audio 1..j>。
        # 期望集合 = 本镜角色资产的音色号+1（角色音色号==资产图号）+ 无资产发声体 audio_n+1。
        want_set = set()
        for g in refs:
            if _seg_has_line and D.ASSETS[g]['type'] == '角色' and g in vd:
                want_set.add(g + 1)
        if _seg_has_line and audio_n is not None:
            want_set.add(audio_n + 1)
        got_audio = [int(x) for x in re.findall(r'<audio (\d+)>', defs_block)]
        if len(got_audio) != len(set(got_audio)):
            errs.append((s['code'], f'音频全局槽重复：{got_audio}'))
        if set(got_audio) != want_set:
            errs.append((s['code'], f'音频全局号 {sorted(set(got_audio))} != 期望 {sorted(want_set)}'))
        if len(got_audio) > 3:
            errs.append((s['code'], f'单镜参考音频 {len(got_audio)} > H3 上限 3：{got_audio}'))
        if got_audio and '仅作为声音参考' not in defs_block:
            errs.append((s['code'], '参考音频未声明仅作声音参考'))
        body_block = t.split('detailed_description:')[-1]
        # v0.44.28：说话人锚点的「（人声 <audio N>）」是合法显式音色绑定，探针剔除后再查残留
        _body_probe = re.sub(r'人声 <audio \d+>', '', body_block)
        if re.search(r'<audio \d+>', _body_probe) or re.search(r'@音频\d+', _body_probe):
            errs.append((s['code'], '正文残留音频占位符（应只在定义段声明，正文靠 (SN) 绑定音色）'))

        # 4c) 引导全局关闭：H3 不得残留引导语义；但段内多 shot 的 [Shot 2+]
        # 用 without a cut 作同一生成段内的切镜承接（V8 写法），不算引导残留。
        if not guided_any:
            _nshots = len(s.get('_shots') or [s])
            _frames = getattr(D, 'GUIDE_FRAMES', 0)
            _banned = ['静止画面复现区', '时间限定：', '起念、至']
            # v1.6.50：GUIDE_FRAMES=1 但本片无同人同场景相邻段对时，独立镜仍走
            # build.guide_tail 的 0.5s 普通收势（SKILL 6d 明文），不得当引导残留误禁。
            if not _frames:
                _banned.append('末 0.5 秒画面定格收势')
            if _nshots == 1:
                _banned.append('without a cut')
            for w in _banned:
                if w in t:
                    errs.append((s['code'], f'引导未生效但 H3 残留「{w}」'))
            if getattr(D, 'shot_guide', lambda *_: False)(s):
                errs.append((s['code'], 'shot_guide 为真但全片无引导镜（判定不一致）'))

    # 5) 资产图提示词：只保留 Qwen Image 2.1 一套（来自 OBS_* 事实），
    #    过角色五视图 / 场景镜头视角 / 道具单张 / 零文字末行硬门。
    ASSET_SETS_FOR_CHECK = (
        ('资产图提示词', getattr(D, 'ASSET_PROMPT_QWEN', None) or D.ASSET_PROMPT),
    )
    # v1.6.51 规则（用户裁定）：人物资产提示词必须带性别 + 国籍。
    # OBS_CHAR[n].gender / nationality 为必填字段，资产图首句逐字带出。
    for n, a in D.ASSETS.items():
        if a['type'] != '角色':
            continue
        _d = (getattr(D, 'OBS_CHAR', {}) or {}).get(n, {})
        if not _d.get('gender') or not _d.get('nationality'):
            errs.append((f'图{n}', '角色缺 gender/nationality 字段（v1.6.51 规则必填）'))
        # v1.6.54 规则（用户裁定）：角色必须填写发型 hair + 发饰 hair_acc。
        if not _d.get('hair') or not _d.get('hair_acc'):
            errs.append((f'图{n}', '角色缺 hair/hair_acc 字段（v1.6.54 规则必填）'))
    for label, pmap in ASSET_SETS_FOR_CHECK:
        for n, a in D.ASSETS.items():
            p = pmap.get(n, '')
            if a['type'] == '角色':
                for k in FIVEVIEW:
                    if k not in p:
                        errs.append((f'图{n}/{label}', f'角色五视图缺 {k}'))
                # v1.6.48 用户模板硬门：七句骨架逐字出现在每张角色图里。
                for _line in CHAR_TEMPLATE_LINES:
                    if _line not in p:
                        errs.append((f'图{n}/{label}', '角色图缺用户模板句：' + _line[:18]))
                # v1.6.53 规则（用户裁定）：人物手中不拿道具——禁手持道具诱导词。
                for _w in HAND_PROP_BANNED:
                    if _w in p:
                        errs.append((f'图{n}/{label}', f'角色资产图残留手持道具诱导词「{_w}」（v1.6.53 规则）'))
                if '背面背面' in p:
                    errs.append((f'图{n}/{label}', '背面重复'))
                if re.search(r'\d+岁', p):
                    errs.append((f'图{n}/{label}', '残留数字年龄'))
                # v1.6.51：性别 + 国籍逐字出现在角色资产图里（_char_prompt_core 首句注入）。
                _d = (getattr(D, 'OBS_CHAR', {}) or {}).get(n, {})
                for _field, _name in (('gender', '性别'), ('nationality', '国籍')):
                    _v = _d.get(_field)
                    if _v and _v not in p:
                        errs.append((f'图{n}/{label}', f'角色资产图缺{_name}描述「{_v}」'))
                # v1.6.54：发型 + 发饰逐字出现在角色资产图左区头部特写（_char_prompt_core 注入）。
                for _field, _name in (('hair', '发型'), ('hair_acc', '发饰')):
                    _v = _d.get(_field)
                    if _v and _v not in p:
                        errs.append((f'图{n}/{label}', f'角色资产图缺{_name}描述「{_v}」'))
            elif a['type'] == '场景':
                for k in ('平视机位', '无人空镜', '真实纵深'):
                    if k not in p:
                        errs.append((f'图{n}/{label}', f'场景缺镜头视角锚 {k}'))
                if '等轴测' in p or '四十五度' in p:
                    errs.append((f'图{n}/{label}', '场景残留等轴测'))
            elif a['type'] == '道具':
                for k in ('单张完整画面', '无分格', '无手无人展示'):
                    if k not in p:
                        errs.append((f'图{n}/{label}', f'道具缺单张锚 {k}'))
                if '四格' in p:
                    errs.append((f'图{n}/{label}', '道具残留多格'))
            if '画面上不应出现任何文字、水印或乱码符号' not in p:
                errs.append((f'图{n}/{label}', '缺零文字末行'))

    # 5b) 04 音色参考提示词：Qwen3-TTS 节点拼接顺序 + wav 文件名
    for n, v in getattr(D, 'VOICE_DESC', {}).items():
        p = voice_prompt(n)
        want = ", ".join([v['base'], v['timbre'], v['emotion'], v['style'], v['custom']]) + '.'
        if p != want:
            errs.append((f'音频{n}', '音色提示词拼接顺序不符'))
        if not v['audio'].endswith('.wav'):
            errs.append((f'音频{n}', '参考音频文件名非 wav'))

    # 6) 禁用字段全局扫描（无分镜图文件）
    files = ['00_故事梗概.md', '01_剧本.md', '02_分镜脚本.md',
             '03_资产图提示词.md',
             '04_音色参考提示词.md', '05_H3中文对照.md', '06_H3英文投喂.md', '00_新管线工作台.html']
    for obsolete in ('03_资产图提示词_MOSS-Image.md', '04_资产图提示词_H3Image.md', '05_资产图提示词_QwenImage21.md'):
        if os.path.exists(os.path.join(ROOT, obsolete)):
            errs.append((obsolete, '残留已废弃的 Moss/H3Image 资产图提示词产物'))
    files += ['逐镜投喂/' + f for f in os.listdir(txt_dir)] if os.path.isdir(txt_dir) else []
    for name in files:
        fp = os.path.join(ROOT, name)
        if not os.path.exists(fp):
            errs.append((name, '文件缺失'))
            continue
        t = io.open(fp, encoding='utf-8').read()
        for k in ['negative prompt', '音色档案', '【负向】']:
            if k.lower() in t.lower():
                errs.append((name, '残留禁用字段 ' + k))
    # 分镜图残留检查（不应再生成）
    if os.path.exists(os.path.join(ROOT, '04_分镜图提示词.md')):
        errs.append(('流程', '仍有 04_分镜图提示词.md（五步流程应无分镜图）'))

    # 6b) 导演阐述落位门（v1.6.32）：导演阐述只进分镜脚本、不进 H3 正文。
    #     逐镜 board_text 必须在 02_分镜脚本.md 逐字存在（给人看）；反套模板由数据层门保证。
    _board_fp = os.path.join(ROOT, '02_分镜脚本.md')
    if os.path.exists(_board_fp):
        _board = io.open(_board_fp, encoding='utf-8').read()
        for i, s in enumerate(D.SHOTS):
            _d = FD.direction(s, i, D.SHOTS, D, shot_style_type(s))
            if FD.board_text(_d).strip() not in _board:
                errs.append((s['code'], '分镜脚本缺导演阐述 board_text（逐字对账）'))
            # v1.6.56 空镜材质门（独立重算，不复用 FD 的选型函数）：
            # 火焰/灯花靠灯芯形变与热气，不是悬挂板面；套「吊挂/板面/绕轴/摆幅」即 FAIL。
            if _d.get('empty'):
                _focus = (getattr(D, 'SCENERY_FOCUS', {}) or {}).get(s.get('no'), '')
                _sub_text = str(_focus) + str(s.get('frame') or '') + str(s.get('action') or '')
                if any(k in _sub_text for k in ('灯花', '火焰', '烛火', '焰', '火苗', '灯焰', '灯芯', '烛芯')):
                    if any(w in FD.board_text(_d) for w in ('吊挂', '板面', '绕轴', '摆幅')):
                        errs.append((s['code'], '火焰空镜套用机械悬挂受力（吊挂/板面/绕轴/摆幅）'))
                # 单焦点门：特写只容得下一个焦点主体，不得让远景窗纸竹影同时动作。
                if '特写' in str(s.get('frame') or ''):
                    _field = str(s.get('frame') or '') + str(s.get('action') or '')
                    if re.search(r'(窗纸|竹影|窗格|窗外)[^，。；]{0,12}(晃|摇|动|掀)', _field):
                        errs.append((s['code'], '特写空镜让远景窗纸竹影同时动作 → 单焦点失效'))
            # v1.6.56 景别-锁脸一致门 + 视线方向门：读逐镜 txt 产物核对。
            _tp = os.path.join(txt_dir, s['code'] + '.txt')
            _t = io.open(_tp, encoding='utf-8').read() if os.path.exists(_tp) else ''
            # v1.6.60：多 shot 段段级 camera/frame 仅首镜，段内其他 shot 景别独立；
            # 「头肩面部完整入画」出现在近景/中近景 shot 是正常的，段级整段模式会误伤。
            # 多 shot 段改由景别门（7c）逐 shot 对账 framing_of，此处只对单 shot 段检查。
            _is_multi = len(s.get('_shots') or []) > 1
            if not _is_multi and (any(w in (str(s.get('camera') or '') + str(s.get('frame') or ''))
                      for w in ('远景', '中远景')) and '人物头肩与面部完整入画' in _t):
                errs.append((s['code'], '远景/中远景却写「头肩与面部完整入画」→ 景别自相矛盾'))
            if (any(w in str(s.get('eyes') or '') for w in
                    ('看向对方', '落在对方', '停在对方', '望向对方', '脸上'))
                    and '抬眼看镜头' in _t):
                errs.append((s['code'], '视线朝画内对话者却写「抬眼看镜头」→ 视线方向矛盾'))

    # 7) 时长账：单镜口型上限 26 字；合并段（多 shot 多说话人）上限 60 字（用户裁定 2026-12-20）
    over = [(s['code'], s['chars_line']) for s in D.SHOTS
            if s['chars_line'] > (60 if s.get('merged') else 26)]
    if over:
        errs.append(('时长账', f'超字数未拆镜（单镜>26/合并段>60）: {over}'))

    # 7b) 按镜头合并门（v1.6.61）：同场景连续镜尽量合并；能合并而未合并 FAIL
    #     合并上限按分辨率档（_SEG_CAP）传入，与 data.py 的 merge_shots 同源。
    for a, b in zip(D.SHOTS, D.SHOTS[1:]):
        if can_merge(a, b, max_dur=_SEG_CAP):
            errs.append(('合并', f'{a["code"]}+{b["code"]} 同集/同场景且'
                                 f'{a["dur"] + b["dur"]}s、{a["chars_line"] + b["chars_line"]}字，应合并成一段'))

    # 7b-2) 相邻同人同场景穿插门（v1.6.29，创作源头规则）：合并不掉的相邻同场景同人物段，
    #        必须在写作阶段穿插换人/换场镜；因台词逻辑强绑定不能穿插的，须在 data.py
    #        的 INTERLEAVE_EXEMPT = {(前code, 后code): "理由"} 登记，理由非空。
    _exempt = getattr(D, 'INTERLEAVE_EXEMPT', {}) or {}
    for a, b in adjacent_unmerged_pairs(D.SHOTS, max_dur=_SEG_CAP):
        key = (a['code'], b['code'])
        reason = _exempt.get(key)
        if reason:
            if not isinstance(reason, str) or len(reason.strip()) < 4:
                errs.append(('穿插豁免', f'{key[0]}+{key[1]} 豁免理由过短（需说明台词逻辑绑定）'))
            continue
        errs.append(('穿插', f'{a["code"]}+{b["code"]} 相邻同场景同人物且合并不掉'
                             f'（{a["dur"]}+{b["dur"]}s），须穿插换人/换场镜，'
                             f'或在 data.py INTERLEAVE_EXEMPT 登记台词逻辑豁免理由'))

    # 7b-3) 空间站位连续性门（v1.6.56，规则级）：
    #  ① 人物「已不见/消失/凭空出现」必须给方向锚（窗/门/退/离/转身/走近），否则空间跳变；
    #  ② 同场景相邻段从「面向窗外/背身离案」翻到「隔案相对」必须有回身承接动作。
    for s in D.SHOTS:
        _body = str(s.get('frame') or '') + str(s.get('action') or '')
        if any(w in _body for w in ('已不见', '不见了', '消失了', '凭空出现', '突然出现')):
            if not any(w in _body for w in ('窗', '门', '退', '离', '转身', '走出', '走近', '自', '从')):
                errs.append((s['code'], '人物出现/消失无方向锚（窗/门/退/离/转身）→ 空间跳变'))
    for a, b in zip(D.SHOTS, D.SHOTS[1:]):
        if a.get('scene') != b.get('scene'):
            continue
        _fa = str(a.get('frame') or '') + str(a.get('action') or '')
        _fb = str(b.get('frame') or '') + str(b.get('action') or '')
        if (any(w in _fa for w in ('面向窗外', '背向镜头', '侧身背', '起身离案'))
                and any(w in _fb for w in ('隔案相对', '相对而坐', '案前相对'))
                and not any(w in _fb for w in ('回身', '转身', '走回', '回到案', '自窗前', '走近'))):
            errs.append((b['code'], '上段面向窗外/离案、本段隔案相对，缺回身承接 → 站位跳变'))

    # 7c) 镜头语言门：同场景禁推拉、换场推拉 ≤15%、景别覆盖 ≥4 类、frame 首段与 camera 对齐
    LEVELS = ['特写', '中远景', '远景', '中景', '中近景', '近景']
    push_no = [i for i, s in enumerate(D.SHOTS, 1) if is_push_camera(D.PERF[i][4])]
    for i in push_no:
        if i > 1 and D.SHOTS[i - 2]['scene'] == D.SHOTS[i - 1]['scene']:
            errs.append((D.SHOTS[i - 1]['code'], f'同场景推拉镜「{D.PERF[i][4]}」→ 应改固定机位'))
    push_ratio = len(push_no) / len(D.SHOTS)
    if push_ratio > 0.15:
        errs.append(('镜头', f'推拉 {len(push_no)}/{len(D.SHOTS)}={push_ratio:.0%} >15% 需按剧情克制'))
    level_set = set()
    for i, s in enumerate(D.SHOTS, 1):
        # v1.6.60：多 shot 段每个 shot 景别独立，段级 PERF cam 仅首镜。
        # 景别覆盖与 frame/camera 对齐门都按段内所有 shot 逐一对账。
        _shs = s.get('_shots') or [s]
        _cam_frames = []
        for _sh in _shs:
            _c = _sh.get('camera') or (D.PERF[i][4] if _sh is s else '')
            _f = str(_sh.get('frame') or '')
            if _c and _f:
                _cam_frames.append((_c, _f))
        if not _cam_frames:
            _cam_frames.append((D.PERF[i][4], s['frame']))
        for _cam, _frame in _cam_frames:
            lv = next((L for L in LEVELS if _cam.startswith(L)), None)
            if lv:
                level_set.add(lv)
                first = _frame.split('，')[0]
                if not first.startswith(lv):
                    errs.append((s['code'], f'frame景别「{first[:6]}」≠camera「{lv}」'))
    need_levels = min(4, len(D.SHOTS))
    if len(level_set) < need_levels:
        errs.append(('镜头', f'景别仅 {len(level_set)} 类 {level_set} <{need_levels}'))

    # 7b) 导演风格覆盖层：选了风格则参数必须注入、禁风格名入正文；未选则不得污染
    slug = getattr(D, 'DIRECTOR_STYLE', None)
    ov = getattr(D, 'STYLE_OVERRIDE', None)
    if slug:
        if not ov:
            errs.append(('风格', f'DIRECTOR_STYLE={slug} 但缺 STYLE_OVERRIDE'))
        else:
            for k in ('camera', 'light', 'edit', 'perf'):
                if not ov.get(k):
                    errs.append(('风格', f'STYLE_OVERRIDE 缺 {k}'))
            for code, t in tbl.items():
                _s = next((s for s in D.SHOTS if s['code'] == code), None)
                if _s is None:
                    continue
                _detail0 = t.split('detailed_description:', 1)[-1].lstrip('\n')
                if not _detail0.startswith(style_line(_s) + '\n'):
                    errs.append((code, '缺风格参数行或未按镜型注入'))
                # v1.6.39：导演风格参数不再整段倒进 H3 正文（模板堆砌且与具体机位冲突），
                # 只由风格底行承载；此处只校验底行一致，不再要求 ov[k] 字面出现在正文。
        # 风格名（中文或英文 slug）不得出现在单镜正文
        import importlib.util
        sp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'select_director.py')
        name = slug
        if os.path.exists(sp):
            spec = importlib.util.spec_from_file_location('select_director', sp)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            name = mod.STYLES.get(slug, {}).get('name', slug)
        for code, t in tbl.items():
            if name in t or slug in t:
                errs.append((code, f'风格名 {name} 进了正文（应只写参数）'))
    else:
        for code, t in tbl.items():
            if '导演风格要求' in t:
                errs.append((code, '未选风格却出现风格参数行'))

    # 3b) 06 H3 英文投喂直出门（不依赖后期编译）：逐字同步 / 六段 / 台词 / 占位符 / 零汉字 / 防骨架
    errs.extend(check_h3_en(D, tbl))

    # 8) HTML 与逐镜 txt 同步
    hp = os.path.join(ROOT, '00_新管线工作台.html')
    if os.path.exists(hp):
        h = io.open(hp, encoding='utf-8').read()
        m = re.search(r'const P=(\[.*?\]);\n', h, re.S)
        if not m:
            errs.append(('HTML', '找不到 const P'))
        else:
            p = json.loads(m.group(1))
            h3 = [x for x in p if '05 H3 中文对照' in x['t']]
            for tag in ('t0', 't1', 't2', 't3', 't4', 't5'):
                if f'data-t="{tag}"' not in h:
                    errs.append(('HTML', f'缺标签 {tag}'))
            # 05 H3 中英并排对照页：同一页面左英右中，t5 内每段一个 .h3-pair（.h3-en + .h3-zh）
            pairs = h.count('<div class="h3-pair"')
            if pairs != len(D.SHOTS):
                errs.append(('HTML', f'中英并排对照段数不一致：HTML {pairs} vs 分镜 {len(D.SHOTS)}'))
            for s in D.SHOTS:
                code = s['code']
                en_t = _html.escape(f'{code} · 06 H3 英文投喂')
                zh_t = _html.escape(f'{code} · 05 H3 中文对照')
                if en_t not in h or zh_t not in h:
                    errs.append(('HTML', f'{code} 并排对照缺英文或中文栏'))
                want_en = _html.escape(h3_en_prompt(s))
                want_zh = _html.escape(h3_prompt(s))
                if want_en not in h:
                    errs.append(('HTML', f'{code} 左栏英文 pre 与 06 英文投喂不逐字一致'))
                if want_zh not in h:
                    errs.append(('HTML', f'{code} 右栏中文 pre 与 05 中文对照不逐字一致'))
            # 资产图提示词（Qwen Image 2.1）在看板 P 数组里，且不得残留 Moss/H3Image
            if 'Qwen Image 2.1' not in h:
                errs.append(('HTML', '缺资产图提示词规范标签 Qwen Image 2.1'))
            for key in ('MOSS-Image', 'Moss资产图', 'H3Image资产图', 'MiniMax H3 Image 规范'):
                if key in h:
                    errs.append(('HTML', f'残留已废弃资产图标签 {key}'))
            en = [x for x in p if '06 H3 英文投喂' in x['t']]
            if len(en) != len(h3):
                errs.append(('HTML', f'H3 英文投喂段数不一致：{len(en)} vs 中文 {len(h3)}'))
            for x in en:
                body = re.sub(r'<d>[^<]*</d>', '', x['p'])
                if re.search(r'[\u4e00-\u9fff]', body):
                    errs.append(('HTML', f'{x["t"]} <d> 外残留汉字'))
            unsync = [x['t'] for x in h3
                      if x['p'] != tbl.get(x['t'].split(' · ')[0], '').rstrip('\n')]
            if unsync:
                errs.append(('HTML', f'H3不同步 {len(unsync)}: {unsync[:3]}'))
            # v1.6.58 看板 6i 时间轴门：H3 卡片头 meta 须含有效新增/Guide 起点，t5 说明须含分段续写时间轴。
            for x in h3:
                for _needle in ('有效新增', 'Guide 起点', '帧/', 'fps'):
                    if _needle not in x['m']:
                        errs.append(('HTML', f'{x["t"]} 卡片头缺 6i 元信息「{_needle}」'))
            if '分段续写时间轴' not in h:
                errs.append(('HTML', 't5 说明缺「分段续写时间轴」（v1.6.58）'))
            # 固定导航 + 仅内容滚动（用户裁定 2026-11-30，SKILL.md §3.1 第8条）
            for needle, msg in (
                ('html,body{height:100%}', '缺 html,body 高度 100%'),
                ('display:flex;flex-direction:column;overflow:hidden', '缺 body flex 纵向布局'),
                ('header{flex:0 0 auto', 'header 未固定'),
                ('nav{flex:0 0 auto', 'nav 未固定'),
                ('main{flex:1 1 auto', 'main 未占满剩余高度'),
                ('min-height:0;overflow-y:auto', 'main 缺独立滚动'),
                ("document.querySelector('main').scrollTop=0", '切 tab 未归零 main 滚动'),
            ):
                if needle not in h:
                    errs.append(('HTML', f'布局门：{msg}'))
            # 深浅主题切换（用户裁定 2026-11-30）：双主题变量 + 头部按钮 + localStorage 记忆 + 无硬编码浅色底
            for needle, msg in (
                ('html[data-theme="dark"]', '缺深色主题变量块'),
                ('id="themeBtn"', '缺头部主题切换按钮'),
                ("localStorage.getItem('duanju-theme')", '缺主题持久化读取'),
                ("localStorage.setItem('duanju-theme',t)", '缺主题持久化写入'),
                ("document.documentElement.dataset.theme==='dark'?'light':'dark'", '缺主题切换逻辑'),
                ('background:var(--pre)', 'pre 背景未走主题变量'),
                ('background:var(--note-bg)', 'note 提示背景未走主题变量'),
            ):
                if needle not in h:
                    errs.append(('HTML', f'主题门：{msg}'))
            # 导演包导出门：看板按钮 + 内嵌 mmxpack.zip 与逐镜 txt 逐字一致
            for needle, msg in (
                ('id="packBtn"', '缺头部「导出导演包」按钮'),
                ('导出导演包', '缺导出导演包按钮文案'),
                ("const PACK_B64='", '看板未内嵌导演包 zip'),
                ('function b64ToBytes(', '缺 base64 解码下载逻辑'),
            ):
                if needle not in h:
                    errs.append(('HTML', f'导演包门：{msg}'))
            # 分辨率/画面比例门：两个下拉 + 8 比例 + H3 官方 14 MP 档 + 浏览器端重建 JS
            for needle, msg in (
                ('id="aspectSel"', '缺画面比例下拉'),
                ('id="mpSel"', '缺分辨率下拉'),
                ('id="guideSel"', '缺段间引导帧数下拉'),
                ("const PACK_FILES_B64='", '缺导演包文件源 base64（无法动态重建）'),
                ('function resolutionFor(', '缺 ResolutionSelector 宽高算法'),
                ('function makeZip(', '缺浏览器端 zip 重建器'),
                ('o.output.aspectRatio=ar', '导出未写 aspectRatio'),
                ('o.output.megapixels=mp', '导出未写 megapixels'),
                ('o.output.multiple=32', '导出未写 32 倍数'),
                ("['pack.json','timeline.json']", '导出未同步 patch pack.json/timeline.json'),
                ('o.output.continuityOverlapFrames=gd', '导出未写段间引导帧数档'),
                ('const gd=parseInt(document.getElementById(\'guideSel\').value,10)', '导出未读取段间引导下拉值'),
            ):
                if needle not in h:
                    errs.append(('HTML', f'档位门：{msg}'))
            for a, _, _ in ASPECTS:
                if f'<option value="{a}"' not in h:
                    errs.append(('HTML', f'画面比例缺选项 {a}'))
            for m in MP_OPTIONS:
                if f'<option value="{m:g}"' not in h:
                    errs.append(('HTML', f'分辨率缺选项 {m:g} MP'))
            # 段间引导帧数门：1/22/39 三档、默认 39 帧选中；内嵌包按默认档生成。
            for g in GUIDE_OPTIONS:
                if f'<option value="{g}"' not in h:
                    errs.append(('HTML', f'段间引导缺选项 {g} 帧'))
            if f'<option value="{DEFAULT_GUIDE}" selected>{DEFAULT_GUIDE} 帧</option>' not in h:
                errs.append(('HTML', f'段间引导默认档应为 {DEFAULT_GUIDE} 帧并选中'))
            if f'const DEF_GUIDE={DEFAULT_GUIDE};' not in h:
                errs.append(('HTML', f'DEF_GUIDE 常量应为 {DEFAULT_GUIDE}'))
            # 引导帧数只改全局帧数、不改段级 continuityFromPrev（仅引导段生效）。
            if 'o.output.continuityEnabled=(o.output.continuityEnabled&&gd>0)' not in h:
                errs.append(('HTML', '导出未同步 continuityEnabled 与引导档'))
            # 官方 16:9 分辨率表逐档对账（14 档），档位缺漏或公式漂移一律 FAIL
            if len(MP_OPTIONS) != len(OFFICIAL_16_9_MP_OUTPUTS) or \
                    set(MP_OPTIONS) != {row[0] for row in OFFICIAL_16_9_MP_OUTPUTS}:
                errs.append(('导演包', '分辨率档位与 H3 官方 16:9 表不一致'))
            for mp, ow, oh in OFFICIAL_16_9_MP_OUTPUTS:
                r = resolution_from_selector(DEFAULT_ASPECT, mp)
                if (r['width'], r['height']) != (ow, oh):
                    errs.append(('导演包', f'{mp:g}MP 官方 {ow}x{oh}，实算 {r["width"]}x{r["height"]}'))
            pm = re.search(r"const PACK_B64='([A-Za-z0-9+/=]+)'", h)
            if not pm:
                errs.append(('导演包', '看板缺内嵌 base64'))
            else:
                try:
                    with zipfile.ZipFile(io.BytesIO(base64.b64decode(pm.group(1)))) as zf:
                        names = set(zf.namelist())
                        need = {'pack.json', 'shared_params/shared_params.json', 'timeline.json'}
                        need |= {f'asset_groups/{i:02d}/group.json' for i in range(1, len(D.SHOTS) + 1)}
                        if not need <= names:
                            errs.append(('导演包', f'缺文件 {sorted(need - names)}'))
                        meta = json.loads(zf.read('pack.json'))
                        if meta.get('format') != 'minimax-h3-director-pack' or meta.get('formatVersion') != 1:
                            errs.append(('导演包', 'pack.json 格式/版本不符'))
                        # v1.6.62：导演包默认档须跟随项目选定的 RESOLUTION_MP/PACK_ASPECT，
                        # 不能写死 0.5（0.9 档项目会被误报 width/height/mp 不符）。
                        _want_aspect = getattr(D, 'PACK_ASPECT', DEFAULT_ASPECT)
                        want_res = resolution_from_selector(_want_aspect, _MP)
                        for key, want in want_res.items():
                            if (meta.get('output') or {}).get(key) != want:
                                errs.append(('导演包', f'output.{key}={(meta.get("output") or {}).get(key)!r} 应为 {want!r}'))
                        tl = json.loads(zf.read('timeline.json'))
                        for key, want in want_res.items():
                            if (tl.get('output') or {}).get(key) != want:
                                errs.append(('导演包', f'时间轴 output.{key} 与默认档位不符'))
                        # ★21 图公共池 + 全局编号门：公共参数必须启用，共享槽位 = 全部资产图，
                        #   每镜 refs 只能引用该镜 prompt 的全局号（<=9），且图文件真在包里。
                        shared = json.loads(zf.read('shared_params/shared_params.json'))
                        if shared.get('commonEnabled') is not True or (tl.get('global') or {}).get('commonEnabled') is not True:
                            errs.append(('导演包', '公共参数未启用（commonEnabled 须为 true）'))
                        want_idx = sorted(n - 1 for n in D.ASSETS)  # 资产号可跳号，按全局号入槽
                        for label, arr in (('shared_params', shared.get('refs')),
                                           ('timeline.global', (tl.get('global') or {}).get('refs'))):
                            got = [int(r.get('index', -1)) for r in arr or [] if isinstance(r, dict)]
                            if got != want_idx:
                                errs.append(('导演包', f'{label} 公共池槽位 {got} != {want_idx}'))
                        if len(D.ASSETS) > 21:
                            errs.append(('导演包', f'资产图 {len(D.ASSETS)} 张 > 公共池上限 21'))
                        image_map = asset_image_map(ROOT, D)
                        by_idx = {int(r['index']): r for r in shared.get('refs') or [] if isinstance(r, dict)}
                        for n, path in image_map.items():
                            ref = by_idx.get(n - 1) or {}
                            rel = ref.get('imageFile') or ''
                            if not rel.startswith('shared_params/Picture'):
                                errs.append((f'图{n}', f'公共池未挂资产图 {rel!r}'))
                            elif rel not in names or not zf.read(rel):
                                errs.append((f'图{n}', f'导演包缺资产图文件 {rel}'))
                        # ★21 音频公共池门：共享槽位 = 全部音色资产号(0-based)，
                        #   wav 文件真在包里；每镜 refAudios index=G-1=音色号。
                        vd_all = getattr(D, 'VOICE_DESC', {}) or getattr(D, 'VOICE', {})
                        want_aidx = sorted(int(v) for v in vd_all if 0 <= int(v) < 21)
                        for label, arr in (('shared_params.refAudios', shared.get('refAudios')),
                                           ('timeline.global.refAudios', (tl.get('global') or {}).get('refAudios'))):
                            got = [int(r.get('index', -1)) for r in arr or [] if isinstance(r, dict)]
                            if got != want_aidx:
                                errs.append(('导演包', f'{label} 音频公共池槽位 {got} != {want_aidx}'))
                        audio_map = audio_asset_map(ROOT, D)
                        aidx = {int(r['index']): r for r in shared.get('refAudios') or [] if isinstance(r, dict)}
                        for v, path in audio_map.items():
                            ref = aidx.get(v) or {}
                            rel = ref.get('audioFile') or ''
                            if not rel.startswith('shared_params/Audio'):
                                errs.append((f'音频{v}', f'公共池未挂参考音频 {rel!r}'))
                            elif rel not in names or not zf.read(rel):
                                errs.append((f'音频{v}', f'导演包缺参考音频文件 {rel}'))
                        for i, s in enumerate(D.SHOTS, 1):
                            pics, _auds = _slots_from_prompt(tbl.get(s['code'], ''))
                            gseg = json.loads(zf.read(f'asset_groups/{i:02d}/group.json'))
                            got = [int(r.get('index', -1)) for r in gseg.get('refs') or [] if isinstance(r, dict)]
                            if got != [g - 1 for g in pics]:
                                errs.append((s['code'], f'导演包段级槽位 {got} != 提示词全局号 {[g-1 for g in pics]}'))
                            for r in gseg.get('refs') or []:
                                n = int(r.get('index', -1)) + 1
                                if r.get('imageFile') != by_idx.get(n - 1, {}).get('imageFile'):
                                    errs.append((s['code'], f'段级图片 {n} 与公共池挂载不一致'))
                            # 段级音频槽位 = 该镜 prompt 全局音频号-1，按出现顺序（与 <Audio j> 插入序一致）
                            got_a = [int(r.get('index', -1)) for r in gseg.get('refAudios') or [] if isinstance(r, dict)]
                            want_a = [g - 1 for g in _auds]
                            if got_a != want_a:
                                errs.append((s['code'], f'导演包段级音频槽 {got_a} != 提示词全局音频号 {want_a}'))
                        if not guided_any:
                            if (meta.get('output') or {}).get('continuityEnabled') is not False:
                                errs.append(('导演包', '引导全局关闭但 output.continuityEnabled 非 false'))
                            if (meta.get('output') or {}).get('continuityOverlapFrames') != 0:
                                errs.append(('导演包', '引导全局关闭但 continuityOverlapFrames != 0'))
                            if any(sg.get('continuityFromPrev') is not False for sg in tl.get('segments') or []):
                                errs.append(('导演包', '引导全局关闭但仍有段 continuityFromPrev=true'))
                        else:
                            # 内嵌包按看板默认引导档生成；切档由浏览器端改写，段级标记不动。
                            if (meta.get('output') or {}).get('continuityOverlapFrames') != DEFAULT_GUIDE:
                                errs.append(('导演包', f'内嵌包引导帧数应为默认档 {DEFAULT_GUIDE}'))
                            if (tl.get('output') or {}).get('continuityOverlapFrames') != DEFAULT_GUIDE:
                                errs.append(('导演包', f'时间轴引导帧数应为默认档 {DEFAULT_GUIDE}'))
                        if len(tl.get('segments') or []) != len(D.SHOTS):
                            errs.append(('导演包', f'时间轴 {len(tl.get("segments") or [])} 镜 != {len(D.SHOTS)}'))
                        for i, s in enumerate(D.SHOTS, 1):
                            gj = json.loads(zf.read(f'asset_groups/{i:02d}/group.json'))
                            # 导演包/视频生成投喂 06 英文原文；逐镜 txt 与 t5 为 05 中文参考
                            if gj.get('prompt') != h3_en_prompt(s):
                                errs.append((s['code'], '导演包提示词与 06 英文投喂不一致'))
                            if gj.get('durationSec') != s['dur']:
                                errs.append((s['code'], '导演包时长与数据不一致'))
                            # 段级引导门：全局关闭时全 false；显式重开时与 shot_guide 逐镜对账
                            want_guide = D.shot_guide(s)
                            if gj.get('continuityFromPrev') is not want_guide:
                                errs.append((s['code'], f'导演包段级引导 {gj.get("continuityFromPrev")!r} != {want_guide}'))
                            if tl['segments'][i - 1].get('continuityFromPrev') is not want_guide:
                                errs.append((s['code'], '时间轴段级引导标志不一致'))
                            if i > 1 and D.SHOTS[i - 2]['scene'] != s['scene'] and gj.get('continuityFromPrev'):
                                errs.append((s['code'], '换场景镜仍开段间引导（会串场景）'))
                except Exception as exc:
                    errs.append(('导演包', f'解析失败 {exc}'))
            # 动态导出源：内嵌 PACK_FILES 与内嵌 zip 逐文件逐字一致
            mf = re.search(r"const PACK_FILES_B64='([A-Za-z0-9+/=]+)'", h)
            if not mf:
                errs.append(('导演包', '缺内嵌文件源 PACK_FILES_B64'))
            elif pm:
                try:
                    embedded = json.loads(base64.b64decode(mf.group(1)).decode('utf-8'))
                    with zipfile.ZipFile(io.BytesIO(base64.b64decode(pm.group(1)))) as zf:
                        disk = {n: zf.read(n) for n in zf.namelist()}

                    def _norm(v):
                        # bytes 在 HTML 里编码为 {'__b64__': ...}，还原后与 zip 原始字节比对
                        if isinstance(v, dict) and isinstance(v.get('__b64__'), str):
                            return base64.b64decode(v['__b64__'])
                        return v.encode('utf-8') if isinstance(v, str) else v

                    if set(embedded) != set(disk):
                        errs.append(('导演包', '内嵌文件源与内嵌 zip 文件清单不一致'))
                    else:
                        for n in disk:
                            if _norm(embedded[n]) != disk[n]:
                                errs.append(('导演包', f'内嵌文件源 {n} 与内嵌 zip 不一致'))
                                break
                except Exception as exc:
                    errs.append(('导演包', f'内嵌文件源解析失败 {exc}'))
    return errs


if __name__ == "__main__":
    errs = check()
    talk = [s for s in D.SHOTS if s['line']]
    print(f"项目《{D.TITLE}》: {len(D.SHOTS)}镜 台词镜{len(talk)} 资产{len(D.ASSETS)}")
    print(f"校验错误数: {len(errs)}")
    for e in errs[:20]:
        print("  ", e)
    sys.exit(0 if not errs else 1)
