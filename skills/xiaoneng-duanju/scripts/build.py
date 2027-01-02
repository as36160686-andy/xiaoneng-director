# -*- coding: utf-8 -*-
"""通用产物生成器 — 读项目 _构建/data.py，产出：
00故事梗概 / 01剧本 / 02分镜脚本 / 03资产图提示词（Qwen Image 2.1）/ 04音色参考提示词 / 05_H3中文对照（仅供阅读质检）/ 06_H3英文投喂（导出视频生成用）+ 逐镜投喂/*.txt（中文对照副本）
流程：故事梗概（创作初衷锚点）→ 剧本（开场钩子模式可选：旁白/入戏/无）→ 分镜脚本 → 资产图提示词 → 音色参考提示词 → H3 中文对照（参考）+ H3 英文投喂（导出视频生成只用英文版，<d> 台词逐字保中文）。

用法：把本文件与 assets/project_template/ 三个数据文件一起放到项目 _构建/，
      cd _构建 && python build.py
"""
import io, os, re
import data as D
import film_direction as FD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 项目根（_构建 的上一级）

# v1.6.61：分镜时长上限由创作期分辨率档决定（单一真相源 D.RESOLUTION_MP）。
_SEG_CAP = getattr(D, 'MAX_SEG_DUR', 14)
_RES_MP = getattr(D, 'RESOLUTION_MP', 0.5)


def w(name, text):
    p = os.path.join(ROOT, name)
    io.open(p, 'w', encoding='utf-8').write(text)
    return p


def assets_of(s):
    return [D.ASSETS[n]['name'] for n in s['chars'] if n in D.ASSETS]


def roles_in(s):
    return [c for c in s['chars'] if D.ASSETS.get(c, {}).get('type') == '角色']


# ---------- 无资产号发声体（通用能力，不绑定任何具体角色/动物）----------
# 有些剧本存在「不出资产图但要出声」的主体（旁白之外的画外声、动物、灵体、机器等）。
# 统一在 VOICE_LABEL 里用「无资产号」标注其编号；发声体的外观/声线由数据给，
# 脚本只读这些字段，不预设任何具体主体与发声部位。BIRD_* 仅作旧项目向后兼容别名。
def free_speaker_key():
    for k, lab in (getattr(D, 'VOICE_LABEL', None) or {}).items():
        if k == 0:
            continue  # 0 是画外旁白，另有句式
        if '无资产号' in str(lab) or '无参考图' in str(lab):
            return k
    return None


def free_speaker(attr, default):
    """读通用 FREE_SPEAKER_* 字段；未定义时回落旧 BIRD_* 别名，再回落 default。"""
    return (getattr(D, 'FREE_SPEAKER_' + attr, None)
            or getattr(D, 'BIRD_' + attr, None)
            or default)


# ---------- 开场钩子模式（画外旁白不是所有剧本都适用，按剧本内容三选一）----------
# narration = 2–3 镜 speaker=0 画外旁白（先抛结论/悬念再发问）；
# in_scene   = 1–3 镜剧中人物台词或无声动作钩子，全程无画外旁白、无音频0；
# none       = 不设钩子镜，正片第一镜直接开场。
HOOK_MODES = ('narration', 'in_scene', 'none')
HOOK_LABEL = {'narration': '画外旁白钩子', 'in_scene': '入戏钩子（剧中人物/动作）',
              'none': '直接入正片（无钩子镜）'}


def hook_mode():
    m = getattr(D, 'HOOK_MODE', 'narration')
    if m not in HOOK_MODES:
        raise ValueError(f'HOOK_MODE={m!r} 非法，只能是 {HOOK_MODES}')
    return m


def hook_shots():
    """开场钩子镜：tag 以「开场钩子」开头（旁白 / 入戏两种）。"""
    return [s for s in D.SHOTS if str(s.get('tag') or '').startswith('开场钩子')]


def story_shots():
    ids = {id(s) for s in hook_shots()}
    return [s for s in D.SHOTS if id(s) not in ids]


def voice_entries():
    """04/看板要输出的音色条目：非旁白模式不生成音频0_旁白.wav。"""
    return [(n, v) for n, v in D.VOICE_DESC.items()
            if not (n == 0 and hook_mode() != 'narration')]


def scene_of(s):
    return D.ASSETS[s['scene']]['name']


# ---------- 场景陈设零复述（v1.6.45，用户裁定）----------
# 依据 Seedance/即梦/LibTV 官方参考生视频写法：参考图已承载的静态陈设/常驻光线，
# 正文不再复述——「图里已有的东西不用再描述，写多了反而容易跑偏」。
# 视频正文只写「怎么动」：空间关系、人物动作、道具位置、动态光线变化。
# 判据按短句（，；、 切分）逐段判定，只剥离纯静态陈设/光线短句，不误伤空间关系。
_SCENE_STRONG_DECOR = ('天光', '冷光', '暖光', '侧光', '点光', '烛光', '烛火',
                       '油灯', '宫灯', '散射', '暖调', '冷调', '昏黄', '清透', '冷蓝')
_SCENE_DECOR_WORDS = _SCENE_STRONG_DECOR + (
    '墙面', '斑驳墙', '窗棂', '雕花', '屏风', '菱花镜', '妆台', '太师椅',
    '纱帘', '鲛绡帐', '青砖', '青石', '干净虚化', '画面纯净')
_DECOR_TAILS = ('为背景', '作底', '为底', '为前景', '作前景', '铺地', '纵深', '半卷')
_LIGHT_MOTION = ('转暗', '忽转', '骤暗', '摇曳', '流转', '渐亮', '渐暗', '变暗', '亮起',
                 '滑过', '扫过', '掠过', '移过', '照进', '打在', '沿', '浮动',
                 '一挑', '微动', '轻晃', '摇曳')
_RELATION_ACTS = (
    '坐在', '站', '立', '手持', '握', '扶', '推', '绕到', '探出', '欠身', '起身',
    '坐起', '冲', '退', '转身', '回头', '望', '盯', '指', '摸', '拍', '晃', '翕动',
    '并置', '悬于', '停在', '落在', '傍在', '围在', '压在', '在侧', '隔着', '对视',
    '相望', '举', '捂', '示意', '比划', '梳', '啄', '衔', '追', '倒', '睁', '摇',
    '捏', '攥', '靠', '倚', '吹', '掠', '抖', '颤', '笑', '哭', '愣', '怔', '喘',
    '沉默', '发抖', '摸出', '合上', '翻过', '展开', '收于', '抬', '低')


def strip_scene_decor(text):
    """v1.6.45：剥离 frame/action 里复述场景参考图的静态陈设/常驻光线短句。
    保留：景别机位、人物动作、人物与场景/道具的空间关系、道具位置、动态光线变化。
    数据层 frame/action 不动（02 分镜脚本仍需场景信息供人读），只在 07 H3 正文过滤。"""
    if not text:
        return text
    segs = [x.strip() for x in re.split(r'[，；、]', str(text)) if x.strip()]
    kept = []
    for s in segs:
        # ① 动态光线变化（剧情所需：转暗/骤暗/滑过/扫过/摇曳）→ 保留
        if any(w in s for w in _LIGHT_MOTION):
            kept.append(s)
        # ② 强静态光线词（冷光/暖光/天光/宫灯等，即使带「落在脸上/自左斜入」这类弱动作
        #    也是陈设复述，动态变化已在①豁免）→ 剥离
        elif any(w in s for w in _SCENE_STRONG_DECOR):
            continue
        # ③ 人物动作 / 空间关系 → 保留
        elif any(w in s for w in _RELATION_ACTS):
            kept.append(s)
        else:
            # ④ 弱陈设（背景/作底/墙面/屏风等）：去陈设词后残差 ≤4 字（只剩修饰语）→ 剥离
            _residue = s
            for _w in sorted(_SCENE_DECOR_WORDS + _DECOR_TAILS, key=len, reverse=True):
                _residue = _residue.replace(_w, '')
            _is_decor = (s.endswith(_DECOR_TAILS)
                         or any(w in s for w in _SCENE_DECOR_WORDS))
            if not (_is_decor and len(_residue.strip()) <= 4):
                kept.append(s)
    return '，'.join(kept)


def props_of(s):
    return [D.ASSETS[n]['name'] for n in s['props'] if n in D.ASSETS]


def perf(s):
    return D.PERF[s['no']]


# ============ 00 故事梗概（创作初衷锚点，全剧不得偏离）============
def build_synopsis():
    sy = D.SYNOPSIS
    L = [f"# 《{D.TITLE}》故事梗概 · 创作初衷锚点", "",
         f"> {D.SOURCE}｜全 {len(D.SHOTS)} 镜 × {D.DUR}s = {len(D.SHOTS)*D.DUR:.0f}s｜{D.ASPECT}｜原著台词逐字保留", "",
         "## 一句话梗概", "", sy['logline'], "",
         "## 创作初衷", "", sy['intent'], "",
         "## 主题", "", sy['theme'], "",
         "## 分集结构（全剧不得偏离）", ""]
    for name, desc in sy['structure']:
        L += [f"### {name}", "", desc, ""]
    L += ["## 人物弧光", ""]
    for name, desc in sy['arcs']:
        L += [f"- **{name}**：{desc}"]
    L += ["", "## 开场钩子设计", "", sy['hook'], "",
          f"- **开场钩子模式**：`HOOK_MODE={hook_mode()}`（{HOOK_LABEL[hook_mode()]}）。"
          "画外旁白为可选项，按剧本内容选择，不是所有剧本都加旁白。", "",
          "## 改编铁律（校验器锁定）", ""]
    for r in sy['redlines']:
        L.append(f"- {r}")
    slug = getattr(D, 'DIRECTOR_STYLE', None)
    if slug:
        L += ["", "## 导演风格（第零步选择门）", "",
              f"- **选中风格**：{slug}（按故事梗概关键词匹配，见 `references/director-styles.md`）",
              "- **注入方式**：只把镜头 / 光色 / 剪辑 / 表演参数转译进 H3，且按镜型（action / emotion / dialogue / silent）分别注入匹配参数；风格名不进正文。", ""]
        for k, v in (getattr(D, 'STYLE_OVERRIDE', None) or {}).items():
            L.append(f"- **{k}（通用）**：{v}")
        profiles = getattr(D, 'STYLE_SHOT_PROFILES', None) or {}
        if profiles:
            L.append("- **按镜型覆盖**（仅本剧实际出现的镜型列出，其余镜不写该参数）：")
            for typ, po in profiles.items():
                if not any(shot_style_type(s) == typ for s in D.SHOTS):
                    continue
                for k, v in po.items():
                    L.append(f"  - {typ} / {k}：{v}")
        L.append(f"- **实际镜型分布**：{', '.join(f'{t}={sum(1 for s in D.SHOTS if shot_style_type(s)==t)}' for t in SHOT_STYLE_TYPES)}")
    return w("00_故事梗概.md", "\n".join(L) + "\n")


# ============ 01 剧本 ============
def build_script():
    hooks = hook_shots()
    hm = hook_mode()
    opening = (f"开场 {len(hooks)} 镜{HOOK_LABEL[hm]}" if hooks else "无钩子镜，正片直接开场")
    L = [f"# 《{D.TITLE}》短剧剧本 · 七产物管线版", "",
         f"> {D.SOURCE}｜{len(D.SHOTS)} 镜 × {D.DUR}s = {len(D.SHOTS)*D.DUR:.0f}s｜{D.ASPECT}｜台词逐字保留｜{opening}", ""]
    if hooks:
        L += [f"## 开场钩子（{'画外旁白' if hm == 'narration' else '剧中人物/动作'}）", ""]
        for s in hooks:
            if s['speaker'] == 0:
                who, label = '画外旁白', '旁白'
            elif s['speaker']:
                who, label = D.ASSETS[s['speaker']]['name'], '台词'
            else:
                who, label = '动作', '动作'
            L += [f"**[{s['code']}]** 场景：{scene_of(s)}｜{who}",
                  f"- 画面：{s['frame']}", f"- {label}：{s['line'] or s['action']}", ""]
    for ep in D.EPISODE_TITLE:
        L += [f"## 第{ep}集 · {D.EPISODE_TITLE[ep]}", ""]
        for s in [x for x in story_shots() if x['ep'] == ep]:
            L.append(f"**[{s['code']}]** 场景：{scene_of(s)}｜在场：{'、'.join(assets_of(s)) or '无'}")
            L.append(f"- 动作：{s['action']}")
            if s['line']:
                if s['speaker'] == 0:
                    who = '画外旁白'
                else:
                    who = D.ASSETS[s['speaker']]['name'] if s['speaker'] else free_speaker('NAME', '画外发声者')
                L.append(f"- {who}：{s['line']}")
            else:
                L.append(f"- {s['line'] or s['tag']}")
            L.append("")
    return w("01_剧本.md", "\n".join(L))


# ============ 02 分镜脚本 ============
_CAM_FIX_WORDS = ('全程固定机位、', '全程固定机位，', '一镜到底、', '一镜到底',
                  '固定机位一镜到底；', '固定机位一镜到底')


def _strip_fixed(text):
    out = str(text or '')
    for _w in _CAM_FIX_WORDS:
        out = out.replace(_w, '')
    return out.strip()


def storyboard_rows():
    """分镜脚本表 + 看板共用单一真相源：段级行 + 段内 shot 快照（切点/画面/动作/台词）。

    老项目无 _shots 字段时退化为单 shot（一段一镜），不破坏向后兼容。
    """
    rows = []
    for s in D.SHOTS:
        _shs = s.get('_shots') or [s]
        _acc, cells = 0.0, []
        for k, sh in enumerate(_shs, 1):
            tc = f"{_acc:.3f}s"
            fr_full = _strip_fixed(sh.get('frame'))
            fr = _strip_fixed(str(sh.get('frame') or '').split('，', 1)[-1])
            line = sh.get('line') or f"〔{sh.get('tag') or '无台词'}〕"
            cells.append({'k': k, 'tc': tc, 'frame': fr, 'frame_full': fr_full,
                          'line': line, 'action': sh.get('action') or '',
                          'dur': sh.get('dur') or s['dur'],
                          'speaker': sh.get('speaker')})
            _acc += float(sh.get('dur') or s['dur'])
        rows.append({'code': s['code'], 'ep': s['ep'], 'dur': s['dur'], 'n': len(_shs),
                     'sc': scene_of(s), 'ch': '、'.join(assets_of(s)) or '—',
                     'pr': '、'.join(props_of(s)) or '—', 'cells': cells})
    return rows


def build_storyboard():
    L = [f"# 《{D.TITLE}》分镜脚本 · 资产图直接参考生视频", "",
         f"> V8 写法：**段（生成单元，4–{_SEG_CAP}s，分辨率 {_RES_MP}MP 档上限）→ 段内多个 shot（切镜）**。每生成段一条 H3 Ref2VA 提示词，"
         "段内 shot 按剧情切分、各自有景别/画面/动作/台词，切点时刻由累计秒数推导；一段多 shot 时提示词含多个 `[Shot k]`。"
         "相邻同人同场景按「能并则并 → 穿插换人 → 逻辑强绑定登记豁免」处置，避免硬切。", "",
         "| 段号 | 集 | 段时长 | shot数 | 场景 | 在场人物 | 道具 | 段内 shot（切点·画面·台词） |",
         "|---|---|---|---|---|---|---|---|"]
    _rows = storyboard_rows()
    for r in _rows:
        _cells = '<br>'.join(f"**S{c['k']}@{c['tc']}** {c['frame']}｜{c['line']}" for c in r['cells'])
        L.append("| {code} | {ep} | {dur}s | {n} | {sc} | {ch} | {pr} | {cells} |".format(
            code=r['code'], ep=r['ep'], dur=r['dur'], n=r['n'], sc=r['sc'],
            ch=r['ch'], pr=r['pr'], cells=_cells))
    _multi = [r for r in _rows if r['n'] > 1]
    if _multi:
        L += ["", "## 多 shot 段明细（一条提示词 · 段内切镜）", "",
              "> 一段一条 H3 提示词、段内多个 `[Shot k]`；切点为段内累计秒数，"
              "`without a cut` 表示同一生成段内连续画面。", ""]
        for r in _multi:
            L += [f"### {r['code']} · 第{r['ep']}集 · {r['sc']} · {r['dur']}s（{r['n']} shot）", ""]
            for c in r['cells']:
                _who = c['speaker'] if c['speaker'] is not None else '—'
                L += [f"- **Shot {c['k']}** ｜ 切点 {c['tc']} ｜ 时长 {c['dur']}s ｜ 说话人 {_who}",
                      f"  - 画面：{c['frame_full']}",
                      f"  - 动作：{c['action']}",
                      f"  - 台词：{c['line']}", ""]
    # 导演阐述：一个人代替一个剧组——镜头动机 / 动作接点 / 视线轴线 / 摄影 / 光影 / 表演三拍
    L += ["", "## 逐镜导演阐述（自动推断 · 一个人代替一个剧组）", "",
          "> 以下由剧本内容自动推断，供人工复核：镜头动机说明为何切这一镜，入画/出画说明动作接点，"
          "视线与轴线保证同场不越轴，表演三拍把情绪拆成身体与呼吸的连续变化。", ""]
    for i, s in enumerate(D.SHOTS):
        d = FD.direction(s, i, D.SHOTS, D, shot_style_type(s))
        L += [f"### {s['code']} · {scene_of(s)}｜镜型 {shot_style_type(s)}", "",
              FD.board_text(d), ""]
    L += ["## 时长账", "", f"- 总镜数 {len(D.SHOTS)}｜总时长 {sum(s['dur'] for s in D.SHOTS):.0f}s",
          f"- 单段按剧情动态 4–{_SEG_CAP}s（分辨率 {_RES_MP}MP 档上限）：原始单镜 4–5s（台词 ≤ 22 字舒适、23-26 字偏紧、>26 字须拆镜），同场景连续镜尽量合并成多 shot 段（合计 ≤{_SEG_CAP}s、台词 ≤60 字）；"
          "同人物同场景连续段开段间引导（交付默认 39 帧；判定规则不变：换人/换场关引导）保证衔接", ""]
    over = [(s['code'], s['chars_line']) for s in D.SHOTS
            if s['chars_line'] > (40 if s.get('merged') else 26)]
    if over:
        L.append("### 偏紧镜头（需实测口型）")
        for c, n in over:
            L.append(f"- {c}：{n} 字")
    return w("02_分镜脚本.md", "\n".join(L))


# ============ 03 资产图提示词（Qwen Image 2.1 唯一一套 · 来自 OBS_* 事实） ============
ASSET_SETS = (
    ("03_资产图提示词.md", "资产图提示词（Qwen Image 2.1）", "ASSET_PROMPT_QWEN",
     "画种定调句 + 主体细节 + 环境 + 光线镜头 + 末尾一行描述性风格标签；中文与英文等价、"
     "比例不写正文、禁评分型标签、否定改正向陈述。"),
)


def _build_asset_set(fname, model, attr, spec):
    """生成资产图提示词 md（Qwen Image 2.1 唯一一套）。"""
    prompts = getattr(D, attr, None) or D.ASSET_PROMPT
    L = [f"# 《{D.TITLE}》{model}", "",
         f"> 共 {len(D.ASSETS)} 张：角色五视图设定板 + 场景镜头视角空镜 + 道具单张。全部中文，可直接复制粘贴。", "",
         f"> **规范**：{spec}", "",
         "> **角色按用户模板（16:9 横屏 5 View 左中右分区）**：全局锁定 5 张图——"
         "左区头部正面+左下90°侧脸特写（五官10项锁定）；中区无头正面站姿+无头90°侧面站姿"
         "（颈部平整截断、只剩颈部以下）；右区全身背面站姿（有头）。16:9 写进正文，出图节点同步设 16:9。", "",
         "> **场景按视频镜头视角写**：电影摄像机平视机位（贴近人眼高度、真实纵深透视）的无人实景空镜，"
         "不再是 45° 等轴测全景；画面方位与站位锚点一致。", "",
         "> **道具仅单张白底写实照**（全貌+关键细节）；画幅 16:9 在出图节点设置（不写进正文）。", "",
          "> 只保留这一套资产图提示词（Qwen Image 2.1），看板标签与导出按钮统一为「资产图提示词」。", ""]
    for n, a in D.ASSETS.items():
        L += [f"## 图{n} · {a['name']}（{a['type']} · {a['code']}）", "",
              "```text", prompts[n], "```", ""]
    return w(fname, "\n".join(L))


def _build_asset_sets():
    """生成 03 资产图提示词（Qwen Image 2.1 唯一一套）。"""
    return [_build_asset_set(*cfg) for cfg in ASSET_SETS]


def build_assets():
    """向后兼容入口：生成资产图提示词（Qwen Image 2.1 唯一一套）。"""
    return _build_asset_set(*ASSET_SETS[0])


# ============ 06 音色参考提示词（Qwen3-TTS VoiceDesign） ============
def voice_prompt(n):
    """Qwen3-TTS「音色描述」节点拼接顺序：基础音色, 音色质感, 情感状态, 风格场景, 自定义描述."""
    v = D.VOICE_DESC[n]
    return ", ".join([v['base'], v['timbre'], v['emotion'], v['style'], v['custom']]) + "."


def build_voice():
    L = [f"# 《{D.TITLE}》音色参考提示词 · Qwen3-TTS VoiceDesign", "",
         "> 书写格式照 ComfyUI-HAIGC-QwenTTS「Qwen3 TTS 音色描述 / 预设音色」节点："
         "基础音色 → 音色质感 → 情感状态 → 风格场景 → 自定义描述，英文逗号分隔、句末句号；"
         "中文选项由插件 `VOICE_DESC_MAP` 映射为内置英文描述。", "",
         "> 出声节点：模型 `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` +「声音设计」，提示词字段填下方「音色提示词」；"
         "参考音频走「声音克隆 / Base 模型」节点生成 wav 后供 H3 挂载。", "",
         "> **参考音频仅作为声音参考**：H3 只取音色/语气，不照抄词句与节奏、不驱动口型；"
         "台词与逐字口型以 H3 提示词 `<d>` 块为准。", "",
         f"> **开场钩子模式**：`HOOK_MODE={hook_mode()}`（{HOOK_LABEL[hook_mode()]}）；"
         + ("旁白音色见音频0。" if hook_mode() == 'narration'
            else "本剧本不启用画外旁白，故不输出音频0_旁白.wav。"), ""]
    for n, v in voice_entries():
        L += [f"## 音频{n} · {D.VOICE_LABEL[n]}", "",
              f"- **参考音频**：`{v['audio']}`｜**节点选择**：{v['node']}",
              f"- **自定义描述**：{v['custom']}",
              "- **音色提示词**（可直接复制，填入声音设计节点「提示词」）：", "",
              "```text", voice_prompt(n), "```", ""]
    return w("04_音色参考提示词.md", "\n".join(L))


# ============ 07 H3 视频提示词（V8 Ref2VA 六段式 · 资产图参考生视频） ============
def ref_assets_of(s):
    """该镜参考资产图：角色(排除混入的道具号) → 场景 → 道具，去重。
    返回资产图全局号；提示词保留这些全局号，跨镜一致（用户裁定 2026-11-30 晚）。
    v1.6.60：多 shot 段段级 chars 仅首镜，参考资产须覆盖段内所有 shot 的角色，
    否则段内其他说话人无对应资产图槽。生成与校验共用此函数，保证一致。"""
    refs = []
    _all_chars = list(s['chars'])
    for _sh in (s.get('_shots') or []):
        for _c in (_sh.get('chars') or []):
            if _c not in _all_chars:
                _all_chars.append(_c)
    for n in _all_chars:
        if D.ASSETS.get(n, {}).get('type') == '角色' and n not in refs:
            refs.append(n)
    if s['scene'] not in refs:
        refs.append(s['scene'])
    for n in s['props']:
        if D.ASSETS.get(n, {}).get('type') == '道具' and n not in refs:
            refs.append(n)
    for _sh in (s.get('_shots') or []):
        for n in (_sh.get('props') or []):
            if D.ASSETS.get(n, {}).get('type') == '道具' and n not in refs:
                refs.append(n)
    return refs


def renumber_h3(text, refs):
    """★全局递增编号（用户裁定 2026-11-30，图片+音频对称）：
    - <Subject N>/<Picture N>/（SN）保留资产图全局号 N，全片一致（图1..图21）；
    - <audio N>：定义行写的是音色资产号（0-based，0=旁白、1=角色1…），
      H3 的 <audio N>/<Audio N> 是 1-based，故统一 +1 转成全局音频号
      （音色资产号+1，1..21），跨镜一致；导演包音频槽 index=G-1=音色资产号。
    公共参数池挂全部图/音频槽；每镜执行时由导演台 director/global_refs.py
    与 audio_global_refs.py 自动只挑本镜引用到的图<=9 / 音频<=3、
    压缩成 H3 位置编号 <Picture 1..k> / <Audio 1..j>，故 skill 不做段内重排。
    正文靠说话人 ID（SN）绑定音色，不写音频占位符。"""
    a, b = text.find('subject_definitions:'), text.find('\nsummary:')
    if a >= 0 and b > a:
        block = text[a:b]

        def _aud(mm):
            return f'<audio {int(mm.group(1)) + 1}>'

        text = text[:a] + re.sub(r'<audio (\d+)>', _aud, block) + text[b:]
    return text


def lock_desc(n, s=None):
    """retention_analysis 保留锚：角色取该镜外观标志物（按 LOOK_PHASE 阶段），场景/道具取 IMGFX 首段。"""
    a = D.ASSETS[n]
    if a['type'] == '角色':
        look = D.look_of(s, n) if (s is not None and hasattr(D, 'look_of')) else D.LOOK.get(n, '')
        parts = [x for x in look.replace('身穿', '').split('、') if x]
        core = ('、'.join(parts[:-1]) + '与' + parts[-1] if len(parts) > 1
                else (parts[0] if parts else a['name']))
        return core + '全程保留'
    txt = getattr(D, 'IMGFX', {}).get(n) or a.get('short') or a['name']
    return (txt.split('，')[0] if '，' in txt else txt[:24]) + '保留'


def style_name():
    """当前选中风格的中文名（未选返回 None）。"""
    slug = getattr(D, 'DIRECTOR_STYLE', None)
    return slug if slug else None


SHOT_STYLE_TYPES = ('action', 'emotion', 'dialogue', 'silent')
# 只有真正武打/格斗才归 action；断指、取物、翻窗等单体动作不归 action。
ACTION_WORDS = ('对打', '打斗', '格斗', '交手', '缠斗', '搏斗', '厮杀', '过招',
                '拳脚', '兵刃', '挥剑', '拔剑', '刺出', '踢翻', '招架')
EMOTION_WORDS = ('情绪顶点', '抉择', '回首', '动容', '落泪', '凝视良久',
                 '震惊', '惊骇', '惊慌', '决绝', '忍痛', '痛中', '唏嘘', '怔忡',
                 '热泪', '眼眶泛红', '眼眶红')


def shot_style_type(s):
    """本镜风格档：显式 STYLE_SHOT_TYPE 优先，否则按镜头内容判定。
    情绪档按内容（emotion/action/frame/micro 强情绪词）判定，不依赖 dur≥8（时长按剧情 4–{_SEG_CAP}s，仍需内容判定）。"""
    table = getattr(D, 'STYLE_SHOT_TYPE', None) or {}
    t = table.get(s.get('no')) or table.get(s.get('code')) or s.get('style_type')
    if t:
        if t not in SHOT_STYLE_TYPES:
            raise ValueError(f'镜 {s.get("code")} style_type={t!r} 非法，应 {SHOT_STYLE_TYPES}')
        return t
    text = ' '.join(str(s.get(k) or '') for k in ('tag', 'action', 'frame', 'micro', 'emotion'))
    # 无人空镜（含画外旁白镜）优先判 silent：不注入人物身段/眼神/表情类风格参数
    if not (s.get('chars') or []):
        return 'silent'
    if any(w in text for w in ACTION_WORDS):
        return 'action'
    if any(w in text for w in EMOTION_WORDS):
        return 'emotion'
    if not s['line']:
        return 'silent'
    return 'dialogue'


def style_override_for(s):
    """顶层参数 + 本镜档位覆盖（None/空串=本镜删除该参数）。"""
    ov = dict(getattr(D, 'STYLE_OVERRIDE', None) or {})
    profiles = getattr(D, 'STYLE_SHOT_PROFILES', None) or {}
    for k, v in (profiles.get(shot_style_type(s)) or {}).items():
        if v is None or v == '':
            ov.pop(k, None)
        else:
            ov[k] = v
    return ov


def style_line(s=None):
    """v1.6.39：风格只留一句可执行质感；导演参数落在各 shot 机位/光色/动作里，
    不再整段倒进正文（模板堆砌、且与具体机位冲突）。风格名不进正文。"""
    return "真实写实、照片级质感、自然光、真实材质；不卡通、不游戏CG。"


# v1.6.42 景别正向锁脸（用户裁定：问题出在景别；H3 把抽象「中景/近景+低头」执行成下半身）。
# 关键：用正向陈述「头肩完整入画、面部朝镜头」融入画面，禁「不裁切/不切头」否定词
# （否定词被 H3 语义模型执行差，反而把「裁切/半身」激活成画面指令）。
_FACE_LOCK = "人物头肩与面部完整入画、脸正对镜头"
# v1.6.56：远景/中远景是「全身入画、人物在场景中占比小」，再写「头肩与面部完整入画」
# 会让同一句里全身与头肩并存。宽景只锁「全身入画 + 面部朝镜头方向可辨」。
_FACE_LOCK_WIDE = "人物全身入画、面部朝向镜头方向可辨"
_WIDE_FRAMING = ('远景', '中远景')
# v1.6.56：视线已落在画内对话者时禁补「抬眼看镜头」，否则书生既看向青狐又看镜头。
_EYELINE_TO_PARTNER = ('看向对方', '落在对方', '停在对方', '望向对方',
                       '脸上', '看向书生', '看向青狐', '停在书生', '停在青狐',
                       '落在书生', '落在青狐')
_LOW_HEAD = ('低头', '垂眸', '垂下', '避开前方', '低垂', '俯身')


def framing_of(cam, sh):
    """把机位正向化以锁定头脸，仅对「有人物 + 非局部特写」镜生效。"""
    roles = [c for c in (sh.get('chars') or []) if D.ASSETS.get(c, {}).get('type') == '角色']
    if not roles:
        return cam
    field = ' '.join(str(sh.get(k) or '') for k in ('frame', 'eyes', 'expression', 'action'))
    if '特写' in str(cam) and any(w in field for w in ('绣鞋', '瞳孔', '握紧', '鸟喙', '鞋尖')):
        return cam
    if _FACE_LOCK in cam or _FACE_LOCK_WIDE in cam:
        return cam
    if any(w in field for w in ('脸完整入画', '侧脸完整入画', '抬眼直视镜头')):
        return cam
    wide = any(w in str(cam) for w in _WIDE_FRAMING)
    out = f"{_FACE_LOCK_WIDE if wide else _FACE_LOCK}；{cam}"
    eyes = str(sh.get('eyes') or '')
    looking_at_partner = any(w in (eyes + ' ' + field) for w in _EYELINE_TO_PARTNER)
    if (not wide and not looking_at_partner
            and any(w in eyes for w in ('垂下', '避开前方', '低头伏案', '垂眸不语'))):
        out = f"先低头垂眸、随即抬眼看镜头，{out}"
    return out


def _guide_cfg():
    fps = getattr(D, 'FPS', 24)
    frames = getattr(D, 'GUIDE_FRAMES', 0)
    audio_sec = getattr(D, 'AUDIO_GUIDE_SEC',
                        getattr(D, 'AUDIO_GUIDE_FRAMES', 24) / fps)
    margin = getattr(D, 'SILENCE_MARGIN', 0.5)
    repro_sec = getattr(D, 'REPRO_SEC', frames / fps + 0.08 if frames else 0.0)
    return (frames, getattr(D, 'OVERLAP_SEC', audio_sec + margin if frames else 0.0),
            getattr(D, 'OVERLAP_TC', '00:00.000'), fps, audio_sec, margin, repro_sec)


def _first_frame_mode():
    """v7：GUIDE_FRAMES=1 → 首帧锚定（下一段取上一段尾帧作首帧图、不引导音频）。
    插件段间引导新增 1 帧档（continuityOverlapFrames=1 → is_first_frame_mode）。
    老项目无 FIRST_FRAME_MODE 时按 GUIDE_FRAMES==1 推断，向后兼容。"""
    return bool(getattr(D, 'FIRST_FRAME_MODE', getattr(D, 'GUIDE_FRAMES', 0) == 1))


# ---------- v1.6.57 分段续写时间轴（来源：TimelineDirector 分段提示词 Agent 规范）----------
def segment_timeline(s):
    """按参考项目「时间参数先行」规则，从 data.py 四参数派生本段时间轴。
    纯函数、无副作用，供 build 注入正文与 validate 独立对账（两边共用同一算法，
    但 validate 会用规则原文重算，不直接信本函数结果）。

    返回 dict：
      segment_duration_seconds  本段生成时长（整数秒 4–10）
      actual_overlap_frames     向下一段传递的首帧锚定/Latent Guide 帧数
      fps                       帧率
      overlap_seconds           actual_overlap_frames / fps
      overlap_start             duration - overlap_seconds（上段 Guide 尾镜起点）
      overlap_end               duration
      new_content_seconds       第二段起真正的新剧情容量（首段=完整时长）
      is_last                   是否最后一段（末段不强制预留 Guide）
    """
    frames, sec, tc, fps, audio_sec, margin, repro_sec = _guide_cfg()
    dur = float(s.get('dur') or getattr(D, 'DUR', 4))
    ov_sec = float(frames) / float(fps) if frames else 0.0
    shots = getattr(D, 'SHOTS', []) or []
    is_last = bool(shots) and s.get('no', 1) == shots[-1].get('no')
    return {
        'segment_duration_seconds': dur,
        'actual_overlap_frames': frames,
        'fps': fps,
        'overlap_seconds': round(ov_sec, 6),
        'overlap_start': round(max(0.0, dur - ov_sec), 6),
        'overlap_end': dur,
        'new_content_seconds': round(dur if s.get('no', 1) <= 1 else max(0.0, dur - ov_sec), 6),
        'is_last': is_last,
    }


def _is_scenery(s):
    """纯空镜判定（与 data._is_scenery_shot / 空镜 perf 分支同源）：无在场角色 + eyes 含「无视线」。"""
    return not (s.get('chars') or []) and '无视线' in str(s.get('eyes') or '')


def shot_guide(s):
    """v6.1：本镜是否启用段间引导（全局开 + dur≥门槛 + 非首镜 + 与前镜同场景）。
    D.shot_guide 存在时以其为准（模板已内置场景门）；旧数据回退到本地判定。"""
    frames, sec, tc, fps, audio_sec, margin, repro_sec = _guide_cfg()
    if not frames or s.get('no', 1) <= 1:
        return False
    fn = getattr(D, 'shot_guide', None)
    if fn:
        return bool(fn(s))
    _shots = getattr(D, 'SHOTS', []) or []
    _prev = next((x for x in _shots if x.get('no') == s.get('no') - 1), None)
    return True if _prev is None else _prev.get('scene') == s.get('scene')


def guide_head(s):
    """段间引导头（第 2 镜起）：v7/1 帧首帧锚定——首帧承接上段末帧、无复现区无切点；
    旧 22 帧 motion context——[Shot 1] 只复现固定 Guide 区，新剧情 From … without a cut 起。
    ★v6 根治：H3 只认 <d> 驱动说话；此处（无 <d> 的引导头）禁出现任何说话语义词，
    包括「没有台词」这类否定式——见词即激活说话意图却无内容可念 → 模型自编台词。"""
    frames, sec, tc, _, audio_sec, margin, repro_sec = _guide_cfg()
    if not shot_guide(s):
        return ""
    prev = D.SHOTS[s['no'] - 2]
    here = set(ref_assets_of(s))  # 全局编号：只有本镜定义了的主体才能带 <Subject N>
    prev_roles = [c for c in prev['chars'] if D.ASSETS.get(c, {}).get('type') == '角色']
    prev_who = ("、".join(
        f"<Subject {c}>（{D.ASSETS[c]['name']}）" if c in here else D.ASSETS[c]['name']
        for c in prev_roles) if prev_roles else "画面中人物与景物")
    # v1.6.57 逐项复现清单（参考项目 1.3）：上段 Guide 与下段 [Shot 1] 必须在
    # 人物身份/站位/姿势/表情/视线/动作相位/场景道具/摄像机/灯光颜色/声音相位上一致。
    # 注意：清单只列「视觉/声音状态」名词，禁任何说话语义词（否则 H3 自编台词）。
    _repro = ("站位/姿势/手部状态/头部角度/视线/朝向/表情情绪/动作相位/"
              "构图/景别/机位方向/灯光方向与颜色/道具位置与状态/声音相位")
    if _first_frame_mode():
        # v1.6.55：空镜段开引导时，上一段尾帧带人物——首帧承接后镜头沿视线移向空镜主体、
        # 人物自然退出画面（这正是「由人物切到窗/灯」的镜头意图），避免把人物钉在纯空镜开头。
        if _is_scenery(s):
            focus = (getattr(D, 'SCENERY_FOCUS', {}) or {}).get(s['no'], '')
            _who = "、".join(D.ASSETS[c]['name'] for c in prev['chars']
                             if D.ASSETS.get(c, {}).get('type') == '角色')
            move = (f"镜头沿{_who}的视线方向平稳移向{focus}、{_who}自然退出画面" if (focus and _who)
                    else "镜头平稳移向本段空镜主体、画面中人物自然退出")
            return (f"[Shot 1] 于 00:00.000 起：首帧承接上一段最后一帧（{_who or '画面中人物'}仍在画面中），"
                    f"{_repro}与上一段末帧逐项一致、自然连续；随后{move}，"
                    f"转为无人物空镜并在本段内展开下述景物变化。\n")
        return (f"[Shot 1] 于 00:00.000 起：首帧承接上一段最后一帧，"
                f"{prev_who}的{_repro}"
                f"与上一段末帧逐项一致、自然连续，随后在本段内展开下述动作。\n")
    cam = perf(prev)[4]
    return (f"[Shot 1] 于 00:00.000–{tc}（共 {repro_sec} 秒）是上一段末尾的静止画面复现："
            f"{prev_who}的{_repro}"
            f"与上一段最后一帧完全一致（上一段景别机位：{cam}），"
            f"画面像定格照片一样安静，只有自然光与静止的陈设。\n")


def guide_tail(s):
    """段尾画面收势：只写可稳定延续的静止画面，禁任何说话语义词。
    v7/1 帧首帧锚定：下一段取本段最后一帧作首帧图，故段尾留安静定格；旧 22 帧供下段复现。"""
    frames, sec, _, fps, audio_sec, margin, _ = _guide_cfg()
    _scenery = (not (s.get('chars') or []) and '无视线' in str(s.get('eyes') or ''))
    if not shot_guide(s):
        # 引导全局关闭（GUIDE_FRAMES=0）：独立镜不加收势，避免每镜尾部卡顿。
        if not frames:
            return ""
        # 引导开启时的独立镜（换人/换场/首镜）：下一段不 pin 本镜，做 0.5s 普通收势即可。
        return " 末 0.5 秒画面定格收势。"
    return f" 末 {sec} 秒画面收势定格，供下一段取尾帧。"


def speech_window(s):
    """v1.6.34：台词时段窗——只写「时段 + 安静」纯状态词，前置到 <d> 之前。

    旧版 timebox 挂在 <d> 之后、且含「起念/念完/自编话语」等说话语义，
    H3 语音分支会把整句约束当成待念台词（实测 S04 后半段整段乱念）。
    新版不含任何说话语义词；所有有台词镜都写，方便校验器按句计数。"""
    if not s.get('line'):
        return ""
    def _tc(x):
        x = max(0.0, float(x)); return f"00:{int(x):02d}.{int(round((x % 1) * 1000)):03d}"
    start = "00:00.000"
    end = float(s['dur'])
    if shot_guide(s):
        frames, sec, tc, fps, audio_sec, margin, repro_sec = _guide_cfg()
        if end <= sec:
            return ""
        end -= sec
        start = "00:00.000" if _first_frame_mode() else tc
    # v0.44.28：「台词时段」改「人声时段」——「台词」词根紧贴 <d> 会诱导 H3 把台词
    # 画成烧录字幕（词根敏感实证），人声是纯音频域词、无视觉画面歧义。
    return f" 人声时段 {start} 至 {_tc(end)}，其余时间画面安静。"


def h3_prompt(s):
    """看板「③ 投喂提示词原文」六段式：subject_definitions / summary / retention_analysis /
    detailed_description / overall_soundscape / non_diegetic_music。
    定义行 <Subject N>=名（来自 <Picture N>），不复述资产外观（v1.6.43），声音只写参考音频 <audio N>（v1.6.44，不写音色文字）；正文 <Subject N>（名）x==N，
    场景陈设零复述（v1.6.45）：正文只写空间关系/动作/动态光变，静态陈设与常驻光线由参考图承载。"""
    refs = ref_assets_of(s)
    imgfx = getattr(D, 'IMGFX', {})
    # 先定本镜参考音频号：定义段与正文必须用同一个 N（0=旁白、无资产号的鸟单独编号）
    vd = getattr(D, 'VOICE_DESC', {})
    free_key = free_speaker_key()
    # v0.44.28 乱说话根治②：无台词段不声明任何参考音频——参考音频（含人声的 wav）
    # 是 H3 语音分支的激活源之一，无 <d> 段挂了人声参考会被当成待发声内容（异乡除夕
    # E1-S01 无台词却声明 <audio 2> 实证）。定义行/retention 枚举/summary 关系句全部
    # 按「本段有台词」条件输出。
    _seg_has_line = bool(s.get('line')) or any(sh.get('line') for sh in (s.get('_shots') or []))
    audio_n = ((s['speaker'] if s['speaker'] in vd
                else free_key if s['line'] and free_key is not None
                else next((c for c in roles_in(s) if c in vd), None))
               if _seg_has_line else None)

    # ① subject_definitions（v1.6.43 资产图零复述 + v1.6.44 声音零描述）
    # 外观由 <Picture N> 承载、不文字复述（v1.6.43）；声音由 <audio N> 参考音频承载、
    # 不写「音色：…」文字（v1.6.44）——用户裁定「音色、声音采用调用参考音频的方式，
    # 不在视频提示词中单独写」。定义行只保留主体名 + 图号 + 参考音频调用。
    defs = []
    for n in refs:
        a = D.ASSETS[n]
        line = f"<Subject {n}>={a['name']}（来自 <Picture {n}>）。"
        if a['type'] == '角色' and _seg_has_line:
            line += f"参考音频 <audio {n}>（仅作为声音参考）。"
        defs.append(line)
    # 参考音频定义占位符必须写在最前面、与资产图定义写在一起：
    # 有资产图的角色已随其定义行声明；无资产图的旁白/发声体单独补一行。
    if audio_n is not None and not any(f"<audio {audio_n}>" in d for d in defs):
        who = getattr(D, 'VOICE_LABEL', {}).get(audio_n, "画外声音")
        defs.append(f"{who}（无资产参考图）：参考音频 <audio {audio_n}>（仅作为声音参考）。")

    # ② summary
    roles = roles_in(s)
    cited = roles or [s['scene']]
    ctext = "、".join(f"<Subject {n}>" for n in cited)
    e, ex, ey, micro, cam = perf(s)
    _shots = getattr(D, 'SHOTS', [])
    _prev = _shots[s['no'] - 2] if s['no'] > 1 and len(_shots) >= s['no'] else None
    same_scene = _prev is not None and _prev.get('scene') == s.get('scene')
    # 空镜不写「动作」，改为「画面变化」；act 中的人物接触词改为纯景物描述
    _empty = shot_style_type(s) == 'silent' and not (s.get('chars') or [])
    if _empty:
        act_label = "一镜一完整画面变化"
        act = str(s.get('action') or '')
        act = act.replace('手指或衣袖擦过', '风致轻触').replace('指尖或衣料掠过', '风致拂过')
    else:
        act_label = "一镜内连续完成多段动作" if s.get('merged') else "一镜一完整动作"
        act = s['action']
    frames, sec, tc, _, audio_sec, margin, repro_sec = _guide_cfg()
    # v1.6.57 分段续写：summary 保留既有任务类型前缀字符串（validate 逐字门锚点不变），
    # 仅在句尾追加「有效新增时长」与音频关系说明，不引入官方英文正文（本 skill 中文口径）。
    _seg = segment_timeline(s)
    _audio_rel = ("；参考音频仅取声音特征" if _seg_has_line and any(
        D.ASSETS[n].get('type') == '角色' for n in refs) else "")
    if shot_guide(s):
        summary = (f"[video continuation + reference generation] {ctext} 于{scene_of(s)}，"
                   f"{s['dur']} 秒，{e}；首帧承接上一段尾帧，"
                   f"本段有效新增约 {_seg['new_content_seconds']:g} 秒{_audio_rel}。")
    else:
        summary = f"[reference generation] {ctext} 于{scene_of(s)}，{s['dur']} 秒，{e}。{_audio_rel[1:] if _audio_rel else ''}"

    # ③ retention_analysis（v1.6.43：泛指保留锚，不再列具体外观标志物）
    # 外观全由参考图承载，H3 官方 fully_preserved 只需声明「保留」，具体长相看图即可；
    # 写具体标志物既冗余又可能与参考图冲突（如文字写六指、图里是五指）。
    rets = [f"<Subject {n}>（出现于 [Shot 1] 至 [Shot 1]）：fully_preserved - 参考图外观全程保留。"
            for n in refs]
    # v1.6.57 分段续写：官方 ref-en 音频枚举（fully_copy/partially_copy/reference/weak_reference）
    # 本 skill 参考音频一律「仅作为声音参考」→ reference。多 shot 段按实际 shot 数标注出现区间。
    _nsp = len(s.get('_shots') or [s])
    _ret_shots = f"[Shot 1] 至 [Shot {_nsp}]" if _nsp > 1 else "[Shot 1]"
    if _seg_has_line:
        for _an in sorted({n + 1 for n in refs if D.ASSETS[n].get('type') == '角色'} |
                          ({audio_n + 1} if audio_n is not None else set())):
            rets.append(f"<audio {_an}>（出现于 {_ret_shots}）：reference - 仅作为声音参考，不复制原声音内容。")

    def _tc(x):
        x = max(0.0, float(x)); return f"00:{int(x):02d}.{int(round((x % 1) * 1000)):03d}"

    def _tc(x):
        x = max(0.0, float(x)); return f"00:{int(x):02d}.{int(round((x % 1) * 1000)):03d}"

    # ===== 段内多 shot（V8 写法）：一段一条提示词、段内多个 [Shot k] =====
    # s['_shots'] 由 shot_merge.merge_shots 保存的段内原始镜快照；老项目无此字段时退化为单 shot。
    _shots = s.get('_shots') or [s]
    _multi = len(_shots) > 1
    _frames, _sec, _tc0, _, _audio_sec, _margin, _repro_sec = _guide_cfg()

    def _reln(sh, refs_here):
        r = str(sh.get('frame') or '')
        m = re.match(r'^([^，]+)，', r)
        if m and any(k in m.group(1) for k in getattr(D, 'FRAMING', {})):
            r = r[m.end():]
        # v1.6.45 场景陈设零复述：先剥静态陈设/常驻光线，再注入主体标签、
        # 末尾靠兜底句以「背景是/前景可见<Subject N>」补回场景/道具的空间关系。
        r = strip_scene_decor(r)
        a = strip_scene_decor(str(sh.get('action') or ''))
        # 一次性正则替换：防「甲父」替成 <Subject 5>（甲父）后残留「甲」
        # 被二次替换成 <Subject 2>（甲）→ 嵌套占位符，H3 会认错主体。
        _names = {D.ASSETS[n]['name']: n for n in refs_here}
        if _names:
            _pat = re.compile('|'.join(re.escape(x) for x in sorted(_names, key=len, reverse=True)))
            def _tag(m):
                nm = m.group(0)
                return f"<Subject {_names[nm]}>（{nm}）"
            r = _pat.sub(_tag, r)
            a = _pat.sub(_tag, a)
        if _multi:
            for _w in ('全程固定机位、', '全程固定机位，', '一镜到底、', '一镜到底',
                       '固定机位一镜到底；', '固定机位一镜到底'):
                r = r.replace(_w, '')
            a = a.replace('一镜到底、', '')
            # 「一镜到底」先删会留下「固定机位」残尾；机位已在 cam 写明，统一清掉
            r = r.replace('；固定机位', '').replace('，固定机位', '')
            a = a.replace('；固定机位', '').replace('，固定机位', '')
        # 数据源常写「画面中只有X一人，X…」→ 标注三连；保留「只有一人」防多脸约束、去重复标注
        r = re.sub(r'(<Subject \d+>（[^）]+）)一人，\1', '一人，', r)
        return r, a

    def _speech_of(sh, roles_here):
        """v1.6.34：口型锁/闭口锁一律前置，<d> 之后不跟任何中文指令。
        H3 语音分支会把 <d> 后紧邻的中文当成待念文本处理（含「念/话语/续说」尤甚），
        故说话人、唇形、他人闭口全部写在 <d> 之前；台词落在行尾。"""
        line = sh.get('line') or ''
        spk = sh.get('speaker')
        if spk == 0:
            pre = "画外旁白不出镜、不做口型；"
            pre += (f"画面中的{'、'.join(f'<Subject {c}>（{D.ASSETS[c]['name']}）' for c in roles_here)}保持闭口，只做环境反应；"
                    if roles_here else "画面中无人物开口；")
            # v0.44.28 乱说话根治⑤：旁白同样显式绑定音色（人声 <audio 1> = 音色号0+1），
            # 未启用旁白音色时退回旧句式。
            _narr = ("旁白（人声 <audio 1>）开口说话，对口型：" if 0 in vd else "旁白：")
            return pre + _narr + f"<d>[Chinese] {line}</d>"
        if spk:
            pre = f"<Subject {spk}>（S{spk}）严格对口型（lip-sync）；"
            if len(roles_here) >= 2:
                others = "、".join(f"<Subject {c}>（{D.ASSETS[c]['name']}）" for c in roles_here if c != spk)
                pre += f"画面中的{others}保持闭口，只做倾听与表情反应；"
            # v0.44.28 乱说话根治⑤：说话人锚点紧贴 <d> 且显式绑定音色——(SN) 码剥除后
            # H3 只能靠「<d> 前最后提到的主体」猜说话人（倾听者/道具常排最后 → 台词派给
            # 错的人）。<audio {spk+1}> = 角色资产号+1，与定义行 renumber_h3 后的全局号一致；
            # （人声 …）括注已被 _h3_hygiene 负向先行豁免，不会被当裸名括注剥掉。
            if spk in vd:
                return pre + f"<Subject {spk}>（人声 <audio {spk + 1}>）开口说话，对口型：<d>[Chinese] {line}</d>"
            return pre + f"<Subject {spk}> 开口说话，对口型：<d>[Chinese] {line}</d>"
        if line:
            look = free_speaker('LOOK', '画面中的发声体')
            name = free_speaker('NAME', '画外发声者')
            mouth = free_speaker('MOUTH', '口部')
            pre = f"画面中{look}的{mouth}随台词开合、严格对口型（lip-sync）；"
            if roles_here:
                others = "、".join(f"<Subject {c}>（{D.ASSETS[c]['name']}）" for c in roles_here)
                pre += f"画面中的{others}保持闭口，只做倾听反应；"
            # v0.44.28：无资产发声体同样显式绑定音色（<audio {free_key+1}> 全局号）
            _bind = (f"（人声 <audio {free_key + 1}>）开口说话，对口型："
                     if free_key is not None else "：")
            return pre + f"{name}{_bind}<d>[Chinese] {line}</d>"
        # v1.6.56：无人物空镜写「人物保持闭口」语义矛盾（画面根本没有人物）。
        if not roles_here and '无视线' in str(sh.get('eyes') or ''):
            return "画面无人物开口，不做口型动作。"
        return "口型锁定：画面中人物保持闭口，不做说话或口型动作。"

    def _speech_window(sh, is_last, start_sec, dur_sec):
        """多 shot 段台词时间窗（v1.6.34）：前置到 <d> 之前，不含任何说话语义词。"""
        if not (sh.get('line') or ''):
            return ""
        _end = start_sec + float(dur_sec)
        if is_last:
            _end -= sec
        return f" 人声时段 {_tc(start_sec)} 至 {_tc(max(0.0, _end))}，其余时间画面安静。"

    def _shot_block(sh, k, start_sec, first, is_last=False):
        refs_here = sh.get('_refs') or (ref_assets_of(sh) if hasattr(sh, 'get') else refs)
        roles_here = [c for c in (sh.get('chars') or []) if D.ASSETS.get(c, {}).get('type') == '角色']
        r, a = _reln(sh, refs)
        lead = (f"<Subject {roles_here[0]}>（{D.ASSETS[roles_here[0]]['name']}）" if roles_here
                else f"<Subject {sh['scene']}>（{scene_of(sh)}）")
        if r.startswith(lead):
            r = r[len(lead):].lstrip('，'); gap = ''
        else:
            gap = ' '
        _dur = sh.get('dur') or s['dur']
        _se, _ex, _ey, _mi = (sh.get('emotion'), sh.get('expression'), sh.get('eyes'), sh.get('micro'))
        if (shot_style_type(sh) == 'silent' and not (sh.get('chars') or [])
                and '无视线' in str(_ey or '')):
            _exit = "段首人物退出后，" if shot_guide(s) else ""
            perf = f"{_dur} 秒内{_mi}，{_exit}画面无人物入画。"
        else:
            perf = (f"情绪{_se}，表情{_ex}，{_ey}；{_dur} 秒内{_mi}。")
        # v1.6.45：机位字段里的常驻光线（油灯昏黄/宫灯暖光等）也属陈设复述，先剥离
        cam = strip_scene_decor(framing_of(sh.get('camera') or s['camera'], sh))
        core = (f"{cam}，{lead}{gap}{r}。{a}。{perf}")
        if k == 1:
            if shot_guide(s):
                head = guide_head(s) if _first_frame_mode() else (
                    guide_head(s) + f"[Shot 1] From {_tc0}, without a cut, ")
            else:
                head = "[Shot 1] 于 00:00.000 起："
        else:
            head = f"[Shot {k}] 于 {_tc(start_sec)}, without a cut, "
        block = head + core
        # 导演阐述不进 H3 正文：H3 是语义视频模型，镜头调度/表演三拍/物理接触是给人看的
        # 分镜脚本内容（由 build_board 的 board_text 完整承载），塞进正文只会堆砌噪声。
        # v1.6.34：时间窗 + 说话人锁前置到 <d> 之前；台词殿后，杜绝语音分支误念约束句。
        block += _speech_window(sh, is_last, start_sec, _dur)
        block += " " + _speech_of(sh, roles_here)
        return block

    if _multi:
        # v1.6.62：多 shot 段首 shot 有 22 帧复现区时，台词窗须从复现区之后起算，
        # 否则 H3 在复现区（00:00.000–00:00.917 静止画面）内就尝试对口型，
        # 把 detailed_description 的描述文字当台词念 → 「乱说话」。
        _frames_g, _sec_g, _tc_g, _fps_g, _audio_g, _margin_g, _repro_g = _guide_cfg()
        _acc = _repro_g if (shot_guide(s) and not _first_frame_mode()) else 0.0
        _first_line_idx = next((i for i, _sh in enumerate(_shots) if _sh.get('line')), None)
        _blocks = []
        for k, sh in enumerate(_shots, 1):
            _blk = _shot_block(sh, k, _acc, k == 1, k == len(_shots))
            # v1.6.67 静默开场门：首个台词镜之前的所有无台词 shot 必须显式声明
            # 「人声静默 起 至 止，画面安静」，否则 H3 只认后面的 <d> 与发声时间窗，
            # 会从 t=0 起驱动口型 → 无台词分镜乱说话（实测《异乡除夕》E1-S03 Shot 1）。
            if _first_line_idx is not None and k - 1 < _first_line_idx and not sh.get('line'):
                _sil_end = _acc + float(sh.get('dur') or s['dur'])
                _blk += f" 人声静默 {_tc(_acc)} 至 {_tc(_sil_end)}，画面安静。"
            _blocks.append(_blk)
            _acc += float(sh.get('dur') or s['dur'])
        # v1.6.60 多 shot 段尾注铁律：所有段级尾注（背景句/收势/字幕抑制/静默声明）
        # 必须插在末 shot 的 <d> 之前（有台词）或闭口锁之前（无台词），让台词/闭口锁殿后
        # ——否则 H3 语音分支会把 </d> 后的中文尾注当待念文本 → 乱说话。
        _tail_notes = ""
        _scene_lead_override = str(s.get('_scene_lead_override') or '').strip()
        for n in refs:
            if f"<Subject {n}>" not in "\n".join(_blocks):
                lead_in = ('背景是' if D.ASSETS[n]['type'] == '场景'
                           else '前景可见' if D.ASSETS[n]['type'] == '道具' else '画面中可见')
                if _scene_lead_override and D.ASSETS[n]['type'] == '场景':
                    lead_in = _scene_lead_override
                _tail_notes += f" {lead_in}<Subject {n}>（{D.ASSETS[n]['name']}）。"
        _has_line = any(_sh.get('line') for _sh in _shots)
        _tail_notes += guide_tail(s)
        if _has_line:
            # v1.6.64：字幕抑制句改正向写法——旧句「画面不显示任何文字」含否定词根
            # 「文字/显示」，H3 词根敏感会真把台词画成烧录字幕（D26 同型根因）。
            _tail_notes += " 声音仅驱动口型，画面保持纯摄影影像。"
        else:
            _tail_notes += (" 本段没有台词，画面中没有人开口，只保留环境声。"
                            if roles else " 本段没有台词，画面无人物，只保留环境声。")
        _last_block = _blocks[-1]
        if '<d>' in _last_block:
            _head, _tail_d = _last_block.rsplit('<d>', 1)
            # v0.44.28：尾注会隔开 _speech_of 写在 <d> 前的说话人锚点——把锚点从原位
            # 挪到尾注之后，保证「（人声 <audio N>）开口说话，对口型：」永远紧贴 <d>。
            _m_anc = re.search(
                r"(?:<Subject \d+>|[^ \t]+)（人声 <audio \d+>）开口说话，对口型：\s*$|\S+ 开口说话，对口型：\s*$", _head)
            _anc = ''
            if _m_anc:
                _anc = _m_anc.group(0).strip()
                _head = _head[:_m_anc.start()].rstrip()
            _blocks[-1] = _head + _tail_notes + (' ' + _anc if _anc else '') + '<d>' + _tail_d
        else:
            _mouth_marks = ('口型锁定：', '画面无人物开口，不做口型动作。',
                            '画面中无人物开口', '画面无人物开口')
            _cut = len(_last_block)
            for _mk in _mouth_marks:
                _p = _last_block.rfind(_mk)
                if _p >= 0:
                    _cut = min(_cut, _p)
            _blocks[-1] = _last_block[:_cut] + _tail_notes + _last_block[_cut:]
        shot = "\n".join(_blocks)
        detailed = style_line(s) + "\n" + shot
    else:
        # 单 shot：走原有逻辑；v1.6.45 先剥静态陈设/常驻光线，只保留空间关系与动作
        rel, act = s['frame'], s['action']
        m = re.match(r'^([^，]+)，', rel)
        if m and any(k in m.group(1) for k in getattr(D, 'FRAMING', {})):
            rel = rel[m.end():]
        rel = strip_scene_decor(rel)
        act = strip_scene_decor(act)
        # 同上：一次性替换，防包含关系名字产生嵌套占位符
        _names = {D.ASSETS[n]['name']: n for n in refs}
        if _names:
            _pat = re.compile('|'.join(re.escape(x) for x in sorted(_names, key=len, reverse=True)))
            def _tag(m):
                nm = m.group(0)
                return f"<Subject {_names[nm]}>（{nm}）"
            rel = _pat.sub(_tag, rel)
            act = _pat.sub(_tag, act)
        lead = (f"<Subject {roles[0]}>（{D.ASSETS[roles[0]]['name']}）" if roles
                else f"<Subject {s['scene']}>（{scene_of(s)}）")
        if rel.startswith(lead):
            rel = rel[len(lead):].lstrip('，'); gap = ''
        else:
            gap = ' '
        rel = re.sub(r'(<Subject \d+>（[^）]+）)一人，\1', '一人，', rel)
        rel = rel.replace('；固定机位', '').replace('，固定机位', '')
        act = act.replace('；固定机位', '').replace('，固定机位', '')
        longtake = "一镜到底、全程单一连续镜头、不切镜不剪辑；" if s['dur'] >= 8 else ""
        if (shot_style_type(s) == 'silent' and not (s.get('chars') or [])
                and '无视线' in str(s.get('eyes') or '')):
            _exit = "段首人物退出后，" if shot_guide(s) else ""
            perf_line = f"{s['dur']} 秒内{micro}，{_exit}画面无人物入画。"
        else:
            perf_line = (f"情绪{e}，表情{ex}，{ey}；{s['dur']} 秒内{micro}。")
        core = (f"{strip_scene_decor(framing_of(cam, s))}，{longtake}{lead}{gap}{rel}。{act}。{perf_line}")
        if shot_guide(s):
            shot = guide_head(s) + core if _first_frame_mode() else (
                guide_head(s) + f"From {_tc0}, without a cut, " + core)
        else:
            shot = "[Shot 1] " + core
        # 导演阐述不进 H3 正文：见多 shot 分支说明，完整版在分镜脚本 board_text。
        # v1.6.34：与多 shot 同源，约束前置、台词殿后。
        for n in refs:
            if f"<Subject {n}>" not in shot:
                lead_in = ('背景是' if D.ASSETS[n]['type'] == '场景'
                           else '前景可见' if D.ASSETS[n]['type'] == '道具' else '画面中可见')
                shot += f" {lead_in}<Subject {n}>（{D.ASSETS[n]['name']}）。"
        speech = speech_window(s) + " " + _speech_of(s, roles)
        # v1.6.61 人物锚定：非引导段正向锁定「画面中只有N人」，防 H3 幻觉出多余人物；
        # 引导段不写（首帧承接上段，人数由上段锁定）。
        _identity_anchor = ""
        if not shot_guide(s) and roles:
            if len(roles) == 1:
                _identity_anchor = f"画面中只有一个人，<Subject {roles[0]}>（{D.ASSETS[roles[0]]['name']}）是唯一的出场人物。"
            else:
                _names_anchor = "、".join(f"<Subject {c}>（{D.ASSETS[c]['name']}）" for c in roles)
                _identity_anchor = f"画面中只有两个人，{_names_anchor}是全部的出场人物。"
        # v1.6.61 字幕根治：有台词段在 <d> 之前加抑制句，告诉 H3 把 <d> 当音频驱动信号。
        # v1.6.64：改纯正向写法——旧句「画面不显示任何文字」的否定词根「文字/显示」
        # 会被 H3 当真画成烧录字幕（D26 同型根因：写否定词根→画出来）。
        _subtitle_suppress = " 声音仅驱动口型，画面保持纯摄影影像。" if s.get('line') else ""
        # v1.6.61 静默根治：无台词段（含挂了参考音频的段）在 <d> 之前补静默声明，
        # 防 H3 把参考音频/正文当成要念的内容 → 无台词段开口乱说。
        _silence_suppress = ""
        if not s.get('line'):
            _silence_suppress = (" 本段没有台词，画面中没有人开口，只保留环境声。"
                                 if roles else " 本段没有台词，画面无人物，只保留环境声。")
        # v1.6.62 修：单 shot 段尾注（含收势句）必须前置到 <d> 之前，与多 shot 段同源。
        # 旧版把 guide_tail 拼在 speech(含 </d>) 之后 → H3 语音分支把收势句当待念文本 → 乱说话（validate 台词殿后门 FAIL）。
        detailed = (style_line(s) + "\n" + shot + " " + _identity_anchor + " "
                    + guide_tail(s) + " " + _subtitle_suppress + " " + _silence_suppress + " " + speech)


    sound = D.SCENE_SOUND.get(s['scene'], "环境底噪")
    for pid in s['props']:
        if pid in getattr(D, 'PROP_SOUND', {}):
            sound += "、" + D.PROP_SOUND[pid]
    if shot_guide(s) and _first_frame_mode():
        # v1.6.57 跨段音频连续性（参考规范第 8 节）：重叠区环境声/动作声/音乐相位连续，
        # 新声音在首帧之后自然进入；禁重复上段已说完内容 → 用「不重启既有声音状态」纯状态词。
        sound = (f"00:00.000 起承接上一段末尾的环境声、动作声与配乐相位，"
                 f"与上一段末帧自然连续、不重启既有声音状态；"
                 f"{sound}；"
                 f"本段末 {sec} 秒只余环境底噪与配乐相位平稳延续，供下一段取本段尾帧作首帧锚定时衔接。")
    elif shot_guide(s):
        sound = (f"00:00.000–{tc} 环境底噪与上一段无缝延续；"
                 f"{tc} 后{sound}；"
                 f"本段末 {sec} 秒只余环境底噪平稳延续，供下一段衔接。")
    return _h3_hygiene(renumber_h3("\n\n".join([
        "subject_definitions:\n" + "\n".join(defs),
        "summary:\n" + summary,
        "retention_analysis:\n" + "\n".join(rets),
        "detailed_description:\n" + detailed,
        "overall_soundscape:\n" + sound,
        "non_diegetic_music:\n无配器，仅保留" + scene_of(s) + "环境底噪",
    ]), refs))


def _h3_hygiene(p):
    """v1.6.63 提示词卫生：剥除主体标签后的裸名括注与 (SN) 码。
    H3 把「<Subject 1>（陈默）」的括注名字当成无参考图的独立人物锚点，从上下文再实例化
    一个同脸人物（同框两个陈默）；(SN) 码同理被误读为实体。定义行「=名（来自 <Picture N>）」
    与 retention 行「（出现于 …）」长度/位置不同，不受影响。"""
    # （人声 <audio N>）是 v0.44.28 的显式音色绑定，不是裸名括注，负向先行豁免。
    p = re.sub(r"(<Subject \d+>)（(?!人声 )[^）]{1,16}）", r"\1", p)
    p = re.sub(r"(<Subject \d+>)\(S\d+\)", r"\1", p)
    return p


def build_h3():
    L = [f"# 《{D.TITLE}》H3 中文对照 · 仅供阅读与质检（投喂请用 06 H3 英文投喂）", "",
         f"> 共 {len(D.SHOTS)} 条，每镜一条、每段时长取该段 dur（4–{_SEG_CAP}s，分辨率 {_RES_MP}MP 档上限，按剧情动态）；占位符用**全片统一的资产图全局号**（<Subject 11>/<Picture 11> 就是图11），不再每镜从 1 重排。导演台公共参数池挂 21 张资产图，每镜执行时自动只取该镜引用的 <=9 张并压缩成 H3 位置编号。", "",
         f"> **参考音频同样全局编号**：`<audio N>` 的 N=音色资产号+1（旁白=1、角色1=2…，与 <Audio N> 对齐），全片一致、不再按定义行顺序重排；导演台公共参数池挂全部音频槽，每镜执行时只取该镜引用的 <=3 段压缩成 <Audio 1..j>。", "",
          "> 六段式与看板「05 H3 中文对照」一致：subject_definitions / summary / "
         "retention_analysis / detailed_description / overall_soundscape / non_diegetic_music；"
         "定义行 `<Subject N>=名（来自 <Picture N>）`，**不复述资产外观**（外观由参考图承载，见 v1.6.43），N=**资产图全局号**（图1..图21，跨镜一致）；角色只附参考音频、**不写音色文字**（v1.6.44，音色/声音靠调用参考音频承载）；参考音频按 H3 无映射模式写 `<audio N>`（**N=音色资产号+1 全局号**，跨镜一致），只在 subject_definitions 声明（无资产图的发声体单独补行），正文靠说话人 ID (SN) 绑定音色、不再写音频占位符与「以…声说」音色描述；正文 `<Subject N>（名）` 与全局资产号 N 对齐；**场景陈设零复述（v1.6.45）**：正文只写空间关系/动作/动态光变，静态场景陈设与常驻光线（竹窗冷光、旧纸墙面、宫灯暖光等）由场景参考图承载、不文字复述，"
         "台词逐字保留于 <d> 块。", "",
         f"> **开场钩子模式**：`HOOK_MODE={hook_mode()}`（{HOOK_LABEL[hook_mode()]}）；"
         + ("旁白镜用 `VOICE[0]` 出声不出镜。" if hook_mode() == 'narration'
            else "全片无画外旁白、无音频0_旁白.wav，开场钩子由剧中人物/动作或正片承担。"), "",
          "> **参考音频**（见 `04_音色参考提示词.md`）仅作为声音参考：只取音色/语气，不照抄词句与节奏、不驱动口型；"
         "台词与逐字口型以 `<d>` 块为准。", ""]
    frames, sec, tc, fps, audio_sec, margin, repro_sec = _guide_cfg()
    if any(shot_guide(s) for s in D.SHOTS):
        _gc = sum(1 for s in D.SHOTS if shot_guide(s))
        _mode_desc = ("1 帧首帧锚定：下一段取上一段最后一帧作首帧图（keyframe pin），首帧即本段画面起点、即刻念本段台词，"
                      "无静止复现区、无 From 切点" if _first_frame_mode()
                      else f"{frames} 帧 motion context（复现区 {repro_sec}s），新画面从 `From {tc}, without a cut` 起")
        L += [f"> **段间引导（同人物同场景默认开，{_gc} 镜）**：`GUIDE_FRAMES={frames}`（合法档位 1/5/22/39/56，裁切 {frames/fps:.3f}s）。"
              f"同人物+同场景连续镜开引导保证无缝；换人/换场/首镜关引导防串画面。"
              f"音频 pin 仍须在导演台源码 `executor_core.py` 用 `PIN_CONTINUITY_AUDIO=False` 关闭"
              + ("（首帧锚定模式插件强制关音频）" if _first_frame_mode() else "") + "；"
              f"非台词区（summary/引导头/段尾/soundscape）零说话语义词，说话语义只在 `<d>` 那一句；"
              f"引导镜台词加显式时间窗「说完点 = 总时长 − 段尾定格 {sec}s」，使上段结尾闭口、防下段取到说话画面自编台词。"
              f"{_mode_desc}。分镜 4–{_SEG_CAP}s 按剧情动态（分辨率 {_RES_MP}MP 档上限）。", ""]
    else:
        if frames:
            L += [f"> **段间引导：本片无触发段对（规则判定结果，非全局关闭）**：`GUIDE_FRAMES={frames}` 为合法档位，"
                  "但逐镜判定「非首镜 + 同场景 + 同人物集合」后，本片相邻段全部为换人/换场/空镜切换，"
                  "没有任何一段满足引导条件，故导演包 `continuityEnabled=false`、所有段 `continuityFromPrev=false`，"
                  "H3 不写首帧承接声明——这是按规则的正常结果，不是因尾帧叠加故障而关闭。"
                  f"衔接靠同场景固定机位禁推拉保证，独立镜走 0.5s 普通收势；分镜 4–{_SEG_CAP}s 按剧情动态（分辨率 {_RES_MP}MP 档上限）。", ""]
        else:
            L += ["> **段间引导全局关闭（用户裁定 2026-11-30，v1.6.13）**："
                  "尾帧/首帧叠加与声音错乱仍会发生，故 `GUIDE_FRAMES=0`、导演包 `continuityEnabled=false`、"
                  "所有段 `continuityFromPrev=false`；H3 不写复现区/时间窗/段尾定格，每镜独立生成。"
                  "衔接靠固定机位保证：同场景固定机位禁推拉，换场按剧情需要才用推拉（≤15%）；"
                  f"分镜 4–{_SEG_CAP}s 按剧情动态（分辨率 {_RES_MP}MP 档上限，同场景连续镜合并为多 shot 段）。", ""]
    if style_name():
        slug = style_name()
        ov = getattr(D, 'STYLE_OVERRIDE', {}) or {}
        L += [f"> **导演风格覆盖层**：`DIRECTOR_STYLE={slug}`（见 `references/director-styles.md`）。"
              "风格名不进正文，参数按镜型（action 武打 / emotion 情绪顶点 / dialogue 文戏 / silent 空镜）"
              "分别转译进对应镜的 `detailed_description`；无打戏的剧本不会写入快切连打、武戏节奏等动作档参数。"
              "真实写实底、同场景禁推拉、换场推拉 ≤15% 的硬门不受影响。", ""]
        if ov.get('ai'):
            L += [f"> **生成流程偏向**：{ov['ai']}", ""]
    L += ["> **分段续写时间轴（v1.6.57，见 `references/segment-continuation.md`）**："
          "每段写作前先定 `segment_duration_seconds`（本段时长）/ `actual_overlap_frames`（GUIDE_FRAMES）/ "
          "`fps` / `segment_count` 四参数，再派生 `overlap_seconds=frames/fps`、"
          "`overlap_start=duration-overlap_seconds`、`new_content_seconds=duration-overlap_seconds`（首段=完整时长）。"
          "非末段末尾是「可稳定延续、可独立描述」的 Guide 尾镜；下一段 `[Shot 1]` 逐项复现上段 Guide 的"
          "身份/站位/姿势/表情/视线/动作相位/道具/机位/灯光颜色/声音相位，首帧之后才展开新剧情。"
          "参数缺失先向用户确认，不猜测。", ""]
    for s in D.SHOTS:
        _tl = segment_timeline(s)
        L += [f"## {s['code']} · 第{s['ep']}集 · {scene_of(s)}", "",
              f"**参考资产**：{'、'.join(D.ASSETS[n]['name'] for n in ref_assets_of(s))}｜**时长**：{_tl['segment_duration_seconds']:g}s"
              f"｜**有效新增**：{_tl['new_content_seconds']:g}s｜**Guide 起点**：{_tl['overlap_start']:g}s"
              f"（{_tl['actual_overlap_frames']}帧/{_tl['fps']}fps）", "",
              "```text", h3_prompt(s), "```", ""]
    p = w("05_H3中文对照.md", "\n".join(L))
    d = os.path.join(ROOT, "逐镜投喂")
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if f.endswith('.txt'):
            os.remove(os.path.join(d, f))
    for s in D.SHOTS:
        # 逐镜投喂目录沿用 skill 约定存 05 中文对照（供人核对）；实际投喂看板导出/导演包走 06 英文原文
        io.open(os.path.join(d, f"{s['code']}.txt"), 'w', encoding='utf-8').write(h3_prompt(s) + "\n")
    return p


H3_EN_SECTIONS = ("subject_definitions", "summary", "retention_analysis",
                  "detailed_description", "overall_soundscape", "non_diegetic_music")


def h3_en_prompt(s):
    """按 D.H3_EN[<code>] 逐字渲染 06 H3 英文投喂六段正文；缺号直接报错，绝不生成骨架或后期编译。
    D.H3_EN 的六段英文正文由调用本 skill 的 AI 在写故事/分镜时直接撰写。
    """
    code = s['code']
    h3_en = getattr(D, 'H3_EN', None) or {}
    if code not in h3_en or not isinstance(h3_en[code], dict):
        raise ValueError(f"H3_EN missing for {code}: 请在 skill 生成故事时直接撰写英文投喂正文，不依赖后期编译")
    sec = h3_en[code]
    missing = [k for k in H3_EN_SECTIONS if not isinstance(sec.get(k), str) or not sec[k].strip()]
    if missing:
        raise ValueError(f"H3_EN incomplete for {code} (缺段 {', '.join(missing)}): "
                         "请在 skill 生成故事时直接撰写完整英文投喂正文，不依赖后期编译")
    return "\n\n".join(f"{k}:\n{sec[k]}" for k in H3_EN_SECTIONS)


def build_h3_en():
    L = [f"# 《{D.TITLE}》H3 英文投喂版 · 导出视频生成用", "",
         "> 本版由 xiaoneng-duanju skill 生成故事/分镜时直接撰写英文正文（`data.py::H3_EN`），"
         "不经导演台后期编译；<d> 内对白逐字保留中文（除非角色被指定说非中文语言），"
         "<d> 外正文全英文、无中文工程指令与描述性词根；"
         "占位符 <Subject N>/<Picture N>/<audio N> 全局号与「05 H3 中文对照」完全一致。", ""]
    for s in D.SHOTS:
        L += [f"## {s['code']} · 06 H3 英文投喂", "",
              "```text", h3_en_prompt(s), "```", ""]
    return w("06_H3英文投喂.md", "\n".join(L))


if __name__ == "__main__":
    # 产物：00故事梗概 → 01剧本 → 02分镜脚本 → 03资产图提示词 → 04音色参考提示词 → 05H3中文对照 → 06H3英文投喂
    for f in (build_synopsis, build_script, build_storyboard, _build_asset_sets, build_voice, build_h3, build_h3_en):
        r = f()
        names = [os.path.basename(x) for x in r] if isinstance(r, list) else [os.path.basename(r)]
        print("生成", f.__name__, "->", "、".join(names))
