# -*- coding: utf-8 -*-
"""新项目单一真相源模板 — 复制到项目 _构建/ 后按剧填写
所有 md / txt / HTML 由 build.py + build_board.py 从本文件生成，禁止手改产物。

资产图提示词只保留 Qwen Image 2.1 一套并改名为「资产图提示词」：填 OBS_CHAR / OBS_SCENE / OBS_PROP 三组数据字典，
由 asset_observer 的 build_all_qwen 组装成 ASSET_PROMPT_QWEN（ASSET_PROMPT 为兼容别名）。
角色资产图=16:9 横屏 5 View 左中右分区（2头面特写+2无头站姿+1全身背面）；场景=镜头视角无人空镜；道具=单张白底照。
七产物流程（故事梗概→剧本→分镜脚本→03 资产图提示词→04 音色参考提示词→05 H3 中文对照→06 H3 英文投喂），
无分镜图环节：资产图直接作 H3 V8 Ref2VA 参考图；IMGFX 提供每张资产图的丰富描述（subject_definitions 用）。

文件名与字段均为通用示例，按你的剧本替换全部内容即可。
"""
from asset_observer import build_all_qwen as obs_build_qwen

# ---------- 项目元信息 ----------
TITLE = "示例剧名"
SOURCE = "改编示例"
ASPECT = "16:9"
DUR = 4.5
EPISODE_TITLE = {1: "第一集标题", 2: "第二集标题"}

# ---------- 立项锁台账（开工硬门 · 九项必填，validate.py 交付门机检）----------
# ★ 下方是「格式样例」，不是你的真实勾选！开工必须逐项弹卡问用户，把用户勾选原文
#   填进 ev（含「」/勾选/用户回等凭证标记）、ts 填实际日期；src 只能是 user。
#   缺项 / src=default / 无凭证 / 无时间戳 → validate.py FAIL，不允许交付。
#   也可另建 00_立项包.md 写同样台账；本常量优先。机检：python check_locks.py --self-test
LOCK_LEDGER = """<!-- LOCK-LEDGER:BEGIN -->
[LOCK] name=SRC | value=改编（示例，按用户原话改） | src=user | ev=卡片勾选「改编（需原著）」 | ts=2026-01-01T09:00
[LOCK] name=MODEL | value=MiniMax H3 V8 Ref2VA | src=user | ev=卡片勾选「MiniMax H3 V8 Ref2VA（本管线固定）」 | ts=2026-01-01T09:00
[LOCK] name=ASPECT | value=16:9 | src=user | ev=卡片勾选「16:9 横屏」 | ts=2026-01-01T09:00
[LOCK] name=DELIVERY | value=单文件 HTML 工作台 | src=user | ev=卡片勾选「单文件 HTML 工作台（本管线固定）」 | ts=2026-01-01T09:00
[LOCK] name=SEAM | value=末 0.5 秒定格收势 | src=user | ev=卡片勾选「末 0.5 秒定格收势」 | ts=2026-01-01T09:00
[LOCK] name=CHAR_BOARD | value=16:9 横屏 5 View 三分区五视图 | src=user | ev=卡片勾选「16:9 横屏 5 View 三分区五视图（本管线固定）」 | ts=2026-01-01T09:00
[LOCK] name=SCENE | value=镜头视角空镜一张 | src=user | ev=卡片勾选「镜头视角空镜（本管线固定）」 | ts=2026-01-01T09:00
[LOCK] name=STYLE | value=真实写实风格 | src=user | ev=卡片勾选「真实写实风格（本管线固定）」 | ts=2026-01-01T09:00
[LOCK] name=CONFIRM | value=自动续跑 | src=user | ev=卡片勾选「自动续跑」 | ts=2026-01-01T09:00
<!-- LOCK-LEDGER:END -->"""

# ---------- 00 故事梗概（创作初衷锚点，必填；全剧不得偏离）----------
# 生成 00_故事梗概.md 与看板 t0 标签；改剧情先改这里，再重建全部产物。
# structure / arcs / redlines 均为 (标题, 描述) 或字符串列表。
SYNOPSIS = {
 "logline": "一句话讲清主角、目标与最大阻碍。",
 "intent": "创作初衷：要讲什么、不能跑偏到哪去；改编尺度和写实底线写在这里。",
 "theme": "一句话主题。",
 "structure": [("第1集 标题", "本集主线与结尾钩子。"), ("第2集 标题", "本集主线与结尾钩子。")],
 "arcs": [("主角", "起点 → 转折 → 终点。"), ("对手", "立场与变化。")],
 "hook": "开场钩子设计：写明本剧采用哪种开场（旁白先抛结论再发问 / 剧中人物入戏 / 直接入正片），以及观众带着什么问题往下看。",
 "redlines": ["原著台词逐字保留", "真实写实，不卡通不CG", "风格名不进提示词正文"],
}

# ---------- 开场钩子模式（画外旁白可选，按剧本内容三选一；v1.6.16 起）----------
# narration = 2–3 镜画外旁白（speaker=0 + 音频0_旁白.wav），先抛结论/悬念再发问；
#             适用：大跨度叙事、回忆视角、原著本身有说书/评述口吻、悬念需旁人点破。
# in_scene  = 1–3 镜剧中人物台词或无声动作（tag=开场钩子·入戏），全片零画外旁白；
#             适用：开篇即强冲突对白、第一人称独白已在原著、写实生活流、旁白会破坏沉浸。
# none      = 不设钩子镜，正片第一镜直接开场；适用：开篇本身即是名场面/强悬念，无需外加钩子。
# ★ 选定后 SHOTS 里的钩子镜 tag / speaker 必须与本值一致，validate.py 有硬门。
HOOK_MODE = "narration"

# ---------- 导演风格（可选覆盖层，默认 None = 写实底不变）----------
# 用 scripts/select_director.py --script "剧情..." 得到候选，或 --style <slug> 得到参数块。
# DIRECTOR_STYLE = "wong_kar_wai"
# STYLE_OVERRIDE = {'camera': ..., 'light': ..., 'edit': ..., 'perf': ..., 'ai': ...}
# 铁律：风格只覆盖镜头/光色/剪辑/表演尺度，不得改真实写实质感、不得抬高推镜占比（≤15%）。
DIRECTOR_STYLE = None
STYLE_OVERRIDE = None

# ---------- 段间引导：同场景内同人物 / 人物↔空镜切换 开 1 帧首帧锚定（用户裁定 2026-12-01，v1.6.55 扩展）----------
# 导演台新增 1 帧引导（continuityOverlapFrames=1 → is_first_frame_mode）：下一段直接取
# 上一段最后一帧作本段首帧图（keyframe pin），画面严丝合缝、插件强制关音频 pin。
#   同人物 + 同场景连续镜开引导（判定规则不变；看板交付默认 39 帧，合法档 1/5/22/39/56；
#   创作期 GUIDE_FRAMES 仅用于提示词书写层，与交付档解耦）；
#   v1.6.55：同场景「人物→空镜 / 空镜→人物」也开引导——保证空镜段与主镜段空间连续，
#     否则空镜段另用场景资产图独立生成会漂移（实测窗/案/灯相对位置变了）。
#     ★前提：空镜前的人物段尾镜须把镜头移向空镜主体、尾帧落在干净空镜上，避免把人带进空镜开头。
#   换人（不同角色）/ 换场 / 首镜关引导（独立镜），避免把上一个人的画面 pin 进来串画面。
# 1 帧首帧锚定**没有**静止复现区/From 切点：本段从 00:00.000 起即新画面、首帧与上段末帧连续。
# 旧 22 帧 motion context 模式仍可用（GUIDE_FRAMES=22）：段首复现 0.917s + From 切点 + 段尾定格 1.0s。
# 全局档位：continuityOverlapFrames 是 timeline.output 级、段级只有连续性布尔开关，故帧数全片统一。
# 防对话混乱四件套（缺一不可）：① 源码 PIN_CONTINUITY_AUDIO=False 关音频 pin；
#   ② 台词限时收尾使上段结尾闭口；③ 非 <d> 区零说话语义；④ 段尾闭口定格供下段取尾帧。
# 导演台设置：引导 ON（同人物同场景段）、上下文 1 帧、引导+重绘 0.10、保完整开。
FPS = 24
CONTEXT_FRAME_CHOICES = (1, 5, 22, 39, 56)  # 导演台 snap_context_frames 合法档位（v7 加 1）
GUIDE_FRAMES = 1                             # 1=首帧锚定（推荐）；22=旧 motion context 复现区
FIRST_FRAME_MODE = GUIDE_FRAMES == 1
AUDIO_GUIDE_FRAMES = 24                      # 导演台写死的音频引导窗口（仅留档，已不参与 pin）
AUDIO_GUIDE_SEC = AUDIO_GUIDE_FRAMES / FPS
AUDIO_PIN_DISABLED = True                    # 源码补丁位；False 时校验要求裁切 > 音频窗口
SILENCE_MARGIN = 0.0
REPRO_SEC = round(GUIDE_FRAMES / FPS, 3) if GUIDE_FRAMES else 0.0   # 0.042（1 帧；首帧模式不用作复现区）
OVERLAP_SEC = 1.0 if GUIDE_FRAMES else 0.0   # 段尾定格（供下段取闭口尾帧作首帧锚定）
OVERLAP_TC = f"00:{int(REPRO_SEC):02d}.{int(round((REPRO_SEC % 1) * 1000)):03d}"  # 00:00.042

# ---------- 相邻同人同场景穿插豁免（v1.6.29，创作源头规则的例外登记）----------
# 相邻同场景段默认要求：能并则并（≤MAX_SEG_DUR/≤60字/同场景连续镜合并成段内多 shot，不要求同人物同说话人）、
# 不能并则穿插换人/换场镜。仅当台词逻辑强绑定、硬插会毁逻辑时在此登记豁免：
#   ① 破折号/省略号续句（上段以破折号/省略号收尾未完，下段接后半句）
#   ② 同一话轮的连续问答两半（前半问/后半答被拆成两段）
#   ③ 直接情感应答（表白/质问→下段即时反应）
#   ④ 因果连续动作（许愿→化身）
#   ⑤ 指代依赖（后段的「他/这话」需前段作先行词）
# 格式：{(前段code, 后段code): "豁免理由"}，理由 ≥4 字。空表表示无豁免。
# 注意：穿插要按完整语义单元拆（A1→B1→A2→B2），禁止把 B 整段搬到 A 后（没问先答）
#       或把一句话从中间截断。validate.py 对「相邻同人同场景且未合并未登记」FAIL。
INTERLEAVE_EXEMPT = {}

# ---------- 创作期分辨率（生成前弹卡问用户；v1.6.61 单一真相源，决定分镜时长上限）----------
# 用户裁定 2026-12-20：生成前先问用户选分辨率，五档对应单段时长上限（H3 16:9 实测时长
# 向下取整到整数秒，H3 只收整数秒）：
#   0.9→≤8s(实测8.71) / 0.8→≤9s(9.42) / 0.7→≤10s(10.83) / 0.6→≤12s(12.25) / 0.5→≤14s(14.38)
# 先镜头后分镜：一个场景/剧情单元落一段、换场景或换人物（硬切）才分段；时长服从内容、
# 不预先固定，但不得超过所选分辨率档上限。改这里会联动合并上限、看板默认分辨率、校验时长门。
RESOLUTION_MP = 0.5       # 生成前问用户的落点；五档 0.5/0.6/0.7/0.8/0.9
from shot_merge import cap_for_mp as _cap_for_mp
MAX_SEG_DUR = _cap_for_mp(RESOLUTION_MP)   # 分辨率档 → 单段时长上限（整数秒）

# ---------- 导演包默认分辨率 / 画面比例（看板导出时可下拉覆盖）----------
# PACK_ASPECT 合法值：1:1 (方形)/2:3 (竖版照片)/3:2 (横版照片)/3:4 (竖版标准)/
#   4:3 (标准)/9:16 (竖屏)/16:9 (宽屏)/21:9 (超宽)
# PACK_MEGAPIXELS 跟随 RESOLUTION_MP（创作期选定档），看板导出时可下拉覆盖到 H3 官方全 14 档。
PACK_ASPECT = '16:9 (宽屏)'
PACK_MEGAPIXELS = RESOLUTION_MP

# ---------- 时长 4–{分辨率档上限}s 按剧情动态（上限由 RESOLUTION_MP 决定）----------
# 原始单镜 4 或 5s：台词 ≤10字→4s、>10字→5s；动作顶点取 5s。H3 帧网格 17k+5@24fps 由导演台对齐。
# 同集/同场景连续镜且合计 ≤MAX_SEG_DUR（由分辨率档派生，见上）、台词 ≤60 字 → 合并成一段多 shot（段内多个 [Shot k]，说话人各归各 <d>）。
# 相邻同人同场景「能并则并→穿插换人换场→逻辑强绑定豁免 INTERLEAVE_EXEMPT」，未合并的连续镜靠 1 帧首帧锚定引导衔接。
# 单镜口型舒适上限 26 字、合并段 ≤60 字；换场或超限不合并。
DUR = 4
DUR_BY_NO = {}                               # {镜号: 整数秒}，空则全镜用 DUR
GUIDE_MIN_DUR = 4
def _is_scenery_shot(s):
    """纯空镜判定：无在场角色 + PERF eyes 含「无视线」。与 build.py 的空镜判定同源。"""
    return not (s.get('chars') or []) and '无视线' in str(s.get('eyes') or '')


def shot_guide(s):
    """用户裁定（v1.6.55 扩展）：同场景 + {人物集合相同 或 人物↔空镜切换} 开段间引导。
    - 同人物同场景连续镜：开（保证衔接无缝）。
    - 人物→空镜 / 空镜→人物（同场景）：开（保证场景空间连续，防空镜段另起构图漂移）。
      ★前提：空镜前的那个人物段尾镜须把镜头移向空镜主体、尾帧落在空镜上（见 SKILL 6d），
       这样 pin 过去的尾帧本身就是干净空镜，不会把人物带进空镜段开头。
    - 换人（不同角色）/ 换场：关（防把上一个角色的画面 pin 进来串场）。
    2026-12-20 起看板交付默认 39 帧段间引导（判定规则不变：同场景、人物连续分镜才开）；历史 1 帧首帧锚定仍可用。"""
    if not GUIDE_FRAMES or s.get('no', 1) <= 1:
        return False
    _prev = next((x for x in SHOTS if x.get('no') == s.get('no') - 1), None)
    if _prev is None or _prev.get('scene') != s.get('scene'):
        return False
    _p, _c = set(_prev.get('chars') or []), set(s.get('chars') or [])
    if _p == _c:
        return True
    # v1.6.55：同场景人物↔空镜切换也开引导（空镜须为纯空镜）。
    return (_is_scenery_shot(s) and bool(_p)) or (_is_scenery_shot(_prev) and bool(_c))


# v1.6.55：纯空镜段的「空镜主体」——人物→空镜开引导时，首帧承接上段尾帧（带人），
# 镜头沿上段人物视线移向此主体、人物自然退出。键=镜号；未登记的引导空镜走通用措辞。
# 例：{2: "窗纸竹影与案上油灯", 8: "爆开的灯花与窗纸竹影"}
SCENERY_FOCUS = {}

# 道具连续性：props 挂载的道具必须在正文被提及，否则 H3 可能凭空画出。
# 值为该道具的正文关键词任一命中即可；开场钩子蒙太奇（意象预告）豁免。
PROP_KEYWORDS = {}                           # {道具号: [正文关键词, ...]}

# ---------- 资产图号总表 ----------
# type 只能是 角色 / 场景 / 道具；lock 仅角色填（双人镜 H3 定位说话人；分镜图双人消歧用 LOOK 首段）
ASSETS = {
 1: dict(code="@CHR-01", name="角色甲", type="角色", short="清瘦"),
 2: dict(code="@CHR-02", name="角色乙", type="角色", short="明艳"),
 3: dict(code="@SCN-01", name="室内场景", type="场景", short="一桌一椅"),
 4: dict(code="@PRP-01", name="旧信", type="道具", short="泛黄"),
}
# ---------- 资产图 observer 数据（Qwen Image 2.1 文生图规范）----------
# 角色：age 用生命阶段（"二十出头""年方十五"），不要"22岁"；face/outfit/accessory 带材质与颜色修饰；
#       side/back 描述侧面背面可见信息；aura 写气质。四视图结构与零文字末行由 asset_observer 自动加。
# ★ v1.6.51 规则：每个角色必须填写 gender（性别）与 nationality（国籍/地域）；
#   资产图提示词首句自动带出，validate.py 逐字硬门检查，缺字段或提示词缺描述即 FAIL。
# ★ v1.6.54 规则：每个角色必须填写 hair（发型）与 hair_acc（发饰）；
#   资产图提示词左区头部特写自动带出，validate.py 逐字硬门检查，缺字段或提示词缺描述即 FAIL。
OBS_CHAR = {
 1: dict(age="二十出头的", gender="男性", nationality="中国", identity="普通青年",
   face="一张清瘦长脸，颧骨略高、下颌线收窄、两颊微凹；细淡的眉、眉眼距偏窄，细长的眼睛眼尾微垂，挺直的鼻梁收向略尖的鼻头，薄而色淡的唇，面色略显苍白",
   hair="黑色短发向后梳拢、发际线清楚、鬓角修短",
   hair_acc="无发饰",
   outfit="一件洗得发白、袖口磨毛的灰色上衣，交领右衽，布面起球泛白，腰间系一条旧布带，同色布鞋鞋面有磨损",
   accessory="发间一支素木簪束起发髻，鬓角碎发贴服；左袖口有一处洗不掉的淡色磨痕",
   body_acc="左袖口淡色磨痕、腰间一条旧布带",
   side="身形清瘦微驼、肩窄腿长，侧过去时上衣下摆与袖口的磨白纹理更明显",
   body_side="身形清瘦微驼、肩窄腿长，上衣下摆与袖口的磨白纹理明显",
   back="背面衣裙平整、腰间旧布带打结，木簪固定的发髻轮廓清楚，双手自然垂在身侧",
   aura="安静内敛、性情温吞，眉宇间透着一股执拗"),
 2: dict(age="年方十八的", gender="女性", nationality="中国", identity="青年女子",
   face="一张饱满的鹅蛋脸，颧骨平顺、下颌圆润收尖；眉形、眼型、鼻唇按本剧角色设定如实描述，取一处可复现的记忆点，肤色如实",
   hair="长发按本剧角色设定如实描述（披肩/松挽/双髻等），发际线与鬓角处理一致",
   hair_acc="发饰按本剧角色设定如实描述（簪/钗/步摇或无），正侧两面保持一致",
   outfit="服装按本剧角色设定如实描述：材质、颜色、剪裁、标志物可复现；不手持任何道具",
   accessory="发型与饰物按本剧角色设定填写；身体标志物（如腕饰）写入 body_acc 供无头视图使用",
   body_acc="腕间饰物、服装标志物等纯身体可见信息",
   side="身形与体态如实描述，侧身时服装与标志物的可见层次",
   body_side="身形与体态如实描述，服装与标志物的可见层次",
   back="背面发型/服装轮廓与标志物可复现，服装后背平整无褶",
   aura="按本剧角色气质填写"),
}
# 场景：spots 为 6 条方位短语（上/左/中/右/下/角落），light 独立光照句，mood 整体构图句。
OBS_SCENE = {
 3: dict(kind="简洁的室内", tone="冷调的青灰与旧木褐色",
   spots=["画面上部是一面斑驳的旧墙，墙面有岁月留下的浅色剥落",
          "画面左侧靠窗摆一张旧木桌，桌面有磨损的木纹，桌旁一把木椅",
          "画面中心那张旧木桌上放着一封旧信与一方砚台，纸页泛黄",
          "画面右侧的窗户透进柔和天光，窗棂投下细密的影子",
          "画面下部是青砖地面，砖缝清晰、色泽沉稳",
          "角落里摞着几只旧木箱，除此之外无多余陈设"],
   light="光线是自窗户斜入的柔和自然天光，在桌面与地面留下真实而柔和的明暗过渡",
   mood="空间布局规整、陈设位置固定，整体是无人、通顶高墙封闭无剖面的场景母版"),
}
# 道具：单张白底写实照；look=全貌、detail=关键细节、light=独立光照句。
OBS_PROP = {
 4: dict(name="一封旧信", look="泛黄的纸页与素色信封，封口有火漆残痕",
         detail="泛黄纸页的纸纤维与火漆裂纹清晰",
         light="光线是均匀的自然光，纸页与布纹的质感如实呈现"),
}

# 资产图提示词（Qwen Image 2.1，唯一一套）：来自 OBS_* 外观事实
ASSET_PROMPT_QWEN = obs_build_qwen(OBS_CHAR, OBS_SCENE, OBS_PROP)      # 03 资产图提示词
ASSET_PROMPT = ASSET_PROMPT_QWEN  # 兼容别名：旧代码/旧校验读 ASSET_PROMPT 即资产图提示词

# ---------- 声线（仅 H3 正文「以…声说」使用，非档案字段）----------
# 0 = 画外旁白（开场钩子专用）：出声不出镜、不做口型；其余按资产号。
VOICE = {0: "低沉舒缓的中年男声、语速从容、叙述感、句尾留悬念",
         1: "温润清亮的青年男声、语速偏慢、咬字文气", 2: "清亮灵动的青年女声、语速轻快"}
# ---------- 音色参考提示词（ComfyUI-HAIGC-QwenTTS / Qwen3-TTS VoiceDesign） ----------
# 节点拼接顺序：基础音色 → 音色质感 → 情感状态 → 风格场景 → 自定义描述，英文逗号分隔、句末句号。
# 词表取插件 constants.py VOICE_DESC_MAP；audio=参考音频文件名（H3 仅取声音，不驱动台词/口型）。
# 新项目按角色改本表；编号可用资产号，无资产号的特殊发声者单独编号。
VOICE_DESC = {
 0: dict(node="成熟男 / 低沉 / 平静 / 讲故事",
         base="Middle-aged male voice", timbre="Deep", emotion="Calm", style="Storytelling",
         custom="a low, unhurried storyteller voice with a measured speaking rate and a suspenseful pause at the end of each line",
         audio="音频0_旁白.wav"),
 1: dict(node="青年男 / 明亮 / 沉稳 / 自然对话",
         base="Young adult male voice", timbre="Bright", emotion="Calm", style="Natural conversation",
         custom="a gentle, slightly reserved young man's voice with a slow speaking rate and careful articulation",
         audio="音频1_角色甲.wav"),
 2: dict(node="青年女 / 明亮 / 俏皮 / 自然对话",
         base="Young adult female voice", timbre="Bright", emotion="Playful", style="Natural conversation",
         custom="a clear and lively young woman's voice with a quick speaking rate and a teasing upward inflection",
         audio="音频2_角色乙.wav"),
}
BIRD_NAME = "旁白"  # 画外音/旁白镜在看板上的署名（build_board 引用）
VOICE_LABEL = {0: "旁白（画外音）", 1: "角色甲", 2: "角色乙"}

# ---------- 无资产号发声体（可选，按剧本需要启用）----------
# 若剧本有「不出资产图但要出声」的主体（动物、灵体、机器、画外人群…）：
# ① 在 VOICE_LABEL 里给它一个编号并标注「无资产号」（脚本据此识别，不写死具体主体）；
# ② 在 VOICE_DESC/VOICE 里补对应音色与音频文件；
# ③ 填下面四个字段（外观、名称、声线、发声部位）。没有此类主体就整段不填。
# 示例（以一只鸟为例，仅示范格式，可按任意主体改写）：
# VOICE_LABEL[3] = "小鸟（无资产号）"
# VOICE_DESC[3] = dict(node="…", base="…", timbre="…", emotion="…", style="…", custom="…", audio="音频3_发声体.wav")
# FREE_SPEAKER_LOOK = "一只羽色鲜亮的小鸟"   # 画面中如何描述它
# FREE_SPEAKER_NAME = "小鸟"                  # 剧本里"谁"在说
# FREE_SPEAKER_VOICE = "清亮灵动的声线"        # 以…声说
# FREE_SPEAKER_MOUTH = "喙部"                  # 口型锁写的发声部位

# ---------- 跨镜视觉连续性：角色外观阶段覆盖（防穿帮）----------
# 角色外观常随剧情变化（受伤/伤痕、换装、成长、道具得失）。若只用一份 LOOK/IMGFX 基准，
# 会出现「受伤后主体定义仍写旧身体特征全程保留」「数年后仍写初始衣着」这类跨镜自相矛盾。
# 用法：按镜号给角色登记后期外观，主体定义与 retention 统一走 look_of(s,n)/imgfx_of(s,n)。
# 格式：{角色号: [(起始镜号, IMGFX覆盖文本或None=沿用基准, LOOK覆盖文本或None=沿用基准), ...]}
#   例：1: [(12, "…左颊带伤…", "…左颊带伤…"), (48, "…后期正装…", "…后期正装…")]
#   手持物阶段示例：3: [(8, None, "…（不持该物件）")]
# 空表=全片基准外观，不启用阶段覆盖。
LOOK_PHASE = {}

def _phase_for(s, n):
    best = None
    for start, img, look in LOOK_PHASE.get(n, []):
        if s.get('no', 1) >= start and (best is None or start >= best[0]):
            best = (start, img, look)
    return best

def look_of(s, n):
    """该镜角色短外观锚：有阶段覆盖取覆盖，否则基准 LOOK。"""
    p = _phase_for(s, n)
    if p and p[2] is not None:
        return p[2]
    return LOOK[n]

def imgfx_of(s, n):
    """该镜角色丰富外观：有阶段覆盖取覆盖，否则基准 IMGFX。"""
    p = _phase_for(s, n)
    if p and p[1] is not None:
        return p[1]
    return IMGFX[n]

# ---------- 外观锚 ----------
# LOOK：双人镜 H3 正文定位说话人，分镜图双人镜取其首段作最简穿着消歧词
# 示例仅示范"穿着+标志物+体态"的写法，新项目按本剧角色改写。
LOOK = {
 1: "身穿素色上衣、袖口磨痕、清瘦微驼",
 2: "身穿浅色衣裙、腕间饰物、身姿挺拔",
}

# ---------- 资产图丰富描述（H3 subject_definitions 用 <Subject N> 逐资产绑定）----------
# 每条对应一张资产图，编号=资产号；未填时 build.py 自动用 name+short 兜底。
# 以下为格式示例（人/场景/道具各一），新项目按本剧资产改写。
IMGFX = {
 1: "一名清瘦青年东亚男，脸型轮廓、五官记忆点、发色发型如实描述，上衣材质颜色与磨损、腰带与标志物可复现，体态特征明确",
 2: "一名青年东亚女，脸型轮廓、五官记忆点、发色发型如实描述，服装材质颜色与标志物可复现，体态特征明确",
 3: "简洁室内，靠窗一张桌与一把椅，桌上放着主要道具，墙面与窗户透进柔和天光（视频镜头视角无人场景空镜）",
 4: "一件主要道具，材质与关键细节清晰（单张白底道具图）",
}

# ---------- 风格底（写实，三端共用）----------
STYLE = "真实写实风格、照片级实拍质感；真实人物与真实场景按现实物理质感如实还原，自然光线、真实色彩与真实材质纹理细节清晰；不卡通、不绘画、不游戏CG渲染、不风格化夸张"
DIRECTOR = "真实纪实影像质感、自然真实光线、如实还原人物与场景，镜头运动克制贴合现实、无风格化渲染与夸张特效"

# ---------- 站位与场景比例（分镜图用；与 OBS_SCENE 六方位一致）----------
# 每项 (frame 关键词列表, 画面方位+物件)；按 frame 中最先出现者取，无命中落默认中心位。
SCENE_ANCHOR = {
 3: [ (["旧木桌","桌子","桌旁","桌前"],"画面左侧靠窗的旧木桌旁"),
      (["旧信","砚台","纸页","书信"],"画面中心的旧木桌桌面"),
      (["窗户","窗"],"画面右侧的窗前"),
      (["墙","斑驳墙"],"画面上部的斑驳墙前") ],
}
SCENE_DEFAULT_POS = {3: "画面中心的旧木桌前"}
# 景别 → 取景范围与人物占画面比例（分镜图首帧与 H3 视频首帧构图一致）
FRAMING = {
 "腰部以上中近景":"腰部以上入画", "中近景":"腰部以上入画",
 "近景":"肩部以上入画、头部约占画面三分之一",
 "中景":"膝盖以上入画、人物约占画面高度三分之二",
 "远景":"全身入画、人物在场景中占比小", "中远景":"人物全身入画、以环境为主、人物占比小",
 "特写":"头肩占画面大半、眼神与细节清晰",
}

# ---------- 场景声景 / 道具声 ----------
SCENE_SOUND = {3: "纸页翻动声、砚台轻响、窗外远处市井人声"}
PROP_SOUND = {}

# ---------- 镜头表 ----------
# S(集, [在场资产号], 场景号, [道具号], frame首帧画面, action动作, speaker, line台词, tag空镜标记)
# speaker=0 = 画外旁白（仅 narration 模式的开场钩子镜可用）：出声不出镜、不做口型。
# 其余镜 speaker 用角色资产号；无声动作镜 speaker=None、line=""。
SHOTS = []
def S(ep, chars, scene, props, frame, action, speaker=None, line="", tag=""):
    SHOTS.append(dict(ep=ep, chars=chars, scene=scene, props=props, frame=frame,
                      action=action, speaker=speaker, line=line, tag=tag, dur=DUR))

# 开场钩子按 HOOK_MODE 三选一（下面的示例是 narration；切换时整段替换）：
# ① narration：2–3 镜画外旁白，先抛结论/悬念再发问
S(1, [], 3, [4], "中远景，简洁室内旧木桌与旧信，窗户天光", "信纸被风翻动一角，砚台静置", 0, "有个人，把一句承诺当真了。", "开场钩子·旁白")
S(1, [], 3, [4], "近景，旧信与砚台并置，窗户冷光", "冷光扫过泛黄纸页", 0, "他到底失去了什么？", "开场钩子·旁白")
# ② in_scene：1–3 镜入戏钩子（说话人是剧中角色，绝不用 speaker=0；无声动作也可）
# S(1, [1], 3, [4], "近景正面，角色甲低头读信，窗户天光", "角色甲把信纸攥出一道折痕", 1, "这封信，我不该拆。", "开场钩子·入戏")
# ③ none：删掉上面所有 S(...钩子...)，正片第一镜直接开场

S(1, [1], 3, [4], "近景正面，角色甲低头读信、左袖压住纸页，窗户天光", "缓缓合上信纸，目视前方不抬头", 1, "我自会试上一试。")
S(1, [1, 2], 3, [], "中景双人，角色甲与角色乙隔桌相对，旧信与窗户为背景", "角色乙探身凑近，角色甲抬头迎上目光", 2, "你倒是有胆。")
S(2, [1], 3, [], "特写，角色甲指尖在信封轻叩、室内空寂", "指尖在信封轻叩一下", None, "", "无台词·沉思")

EPISODE_TITLE.update({})  # 保持示例集数与 SHOTS 一致（本例 1、2 集）

# ---------- 派生字段 ----------
from perf_data import PERF as _PERF_BASE
# 开场钩子镜单独给表演/镜头，原 PERF 顺延（不改 perf_data.py 的键）。
# 数量须 ≥ 实际钩子镜数；in_scene 模式改成对应剧中人物/动作的表演，none 模式可留空表。
HOOK_PERF = [
 ("悬念铺设", "无人物，空镜静穆", "视线落向旧信与砚台", "信纸微动、光线轻移", "中远景稳定机位、平视、浅景深"),
 ("悬念抛出", "无人物，气氛沉静", "视线停在泛黄纸页", "冷光沿纸面滑过、无跳切", "近景固定机位、平视、浅景深"),
]
_n_hook = len([s for s in SHOTS if str(s.get('tag') or '').startswith('开场钩子')])
assert len(HOOK_PERF) >= _n_hook, f"HOOK_PERF 仅 {len(HOOK_PERF)} 条，钩子镜有 {_n_hook} 镜"
PERF_RAW = {i: p for i, p in enumerate(HOOK_PERF[:_n_hook], 1)}
for i, p in enumerate(_PERF_BASE.values(), 1):
    PERF_RAW[i + _n_hook] = p
# 兜底：SHOTS 数超过 HOOK_PERF+PERF 覆盖时（LLM 合并镜头后常出现），缺号用通用表演补，
# 避免 build_board 直接 KeyError 崩掉整块看板。
_PERF_FALLBACK = ("情绪平稳、呼吸均匀", "自然神态", "视线跟随动作落点", "细微的呼吸与眨眼节奏", "中景固定机位、平视、浅景深")
_perf_missing = [i for i in range(1, len(SHOTS) + 1) if i not in PERF_RAW]
if _perf_missing:
    print(f"[data.py] WARN PERF_RAW 缺镜 {_perf_missing}，已用兜底表演补齐", flush=True)
    for i in _perf_missing:
        PERF_RAW[i] = _PERF_FALLBACK
for i, s in enumerate(SHOTS, 1):
    s['no'] = i
    s['code'] = f"E{s['ep']}-S{i:02d}"
    # 时长：DUR_BY_NO 单一真相源（可空），缺省用 DUR；必须 4–MAX_SEG_DUR（分辨率档上限）。
    s['dur'] = DUR_BY_NO.get(i, DUR)
    assert isinstance(s['dur'], int) and 4 <= s['dur'] <= MAX_SEG_DUR, f"{s['code']} 时长非法 {s['dur']}（分辨率 {RESOLUTION_MP}MP 档上限 {MAX_SEG_DUR}s）"
    s['emotion'], s['expression'], s['eyes'], s['micro'], s['camera'] = PERF_RAW[i]
    s['chars_line'] = len(s['line'].replace('「', '').replace('」', '')) if s['line'] else 0

# ---------- 严格合并 + 同场景去推拉（派生，单一真相源 SHOTS）----------
# 合并上限按分辨率档传入（v1.6.61）：0.9→8s / 0.8→9s / 0.7→10s / 0.6→12s / 0.5→14s。
from shot_merge import merge_shots, strip_push, is_push_camera
SHOTS, _ORIG_TO_NEW = merge_shots(SHOTS, max_dur=MAX_SEG_DUR)
PERF, DUR_BY_NO = {}, {}
for i, s in enumerate(SHOTS, 1):
    p = PERF_RAW[s['_orig_no']]
    s['emotion'], s['expression'], s['eyes'], s['micro'], s['camera'] = p
    # 同场景镜固定机位；换场首镜按剧情需要保留原运镜
    if i > 1 and SHOTS[i - 2]['scene'] == s['scene']:
        s['camera'] = strip_push(s['camera'])
    PERF[i] = (s['emotion'], s['expression'], s['eyes'], s['micro'], s['camera'])
    DUR_BY_NO[i] = s['dur']

# ---------- 06 H3 英文投喂正文（skill 直接撰写，单一真相源；不经导演台后期编译）----------
# ★ 调用 xiaoneng-duanju skill 的 AI 在写故事/分镜时直接按最终 SHOTS 的 s['code'] 逐镜撰写英文正文，
#   填入本字典；build.py::build_h3_en() 与 build_board.py 看板 t5 并排左栏 .card.h3-en 逐字输出本字典，不做任何骨架/编译/改写。
#   缺镜号 → build.py 抛 ValueError，validate.py 对应门 FAIL 并点名缺号。
# 契约：键 = 最终镜号 code（严格合并后的 s['code']，如 "E1-S01"）；
#       值 = 六段字典（键固定、顺序固定，段间空行由 build.py 渲染，勿在值内重复写段名）：
#         "subject_definitions": "英文定义行；<Subject N> / <Picture N> 与 05 中文版同全局号，角色附 <audio N>（timbre-only voice reference）。",
#         "summary": "英文一句任务摘要（reference generation / video continuation + reference generation）。",
#         "retention_analysis": "英文保留分析，<Subject N>: fully_preserved ... / <audio N>: reference - timbre-only voice reference.",
#         "detailed_description": "英文正文主体（≥60 英文实词）：按 [Shot k] 写动作因果链/站位/机位/光线/口型锁；<d>[Chinese] ...</d> 台词逐字保中文。",
#         "overall_soundscape": "英文画面内真实声景。",
#         "non_diegetic_music": "英文画外配乐（默认无配器、仅保留环境底噪）。"
# 硬门：<d> 内台词逐字与 05 中文对照一致（除非角色被指定说非中文语言）；<d> 外零汉字；
#       <Subject N>/<Picture N>/<audio N>/(SN) 编号集合与 05 逐字一致；无中文工程指令与描述性词根。
# 填写示例（请按实际镜号与中文 05 版本逐镜替换，不要留骨架）：
# H3_EN = {
#   "E1-S01": {
#       "subject_definitions": "<Subject 1> = Lin Wan (from <Picture 1>), <audio 2>: reference - timbre-only voice reference guiding newly generated speech.",
#       "summary": "[reference generation] <Subject 1>, 4 s, visual action carried by the reference image.",
#       "retention_analysis": "<Subject 1>: fully_preserved - appearance carried by the reference image.\n<audio 2>: reference - timbre-only voice reference.",
#       "detailed_description": "[Shot 1] 00:00.000 <Subject 1> (S1) sits beside the old wooden desk in a 16:9 medium shot, ..., lip-sync tightly matched; <d>[Chinese] 我自会试上一试。</d>",
#       "overall_soundscape": "Soft daylight room tone, faint paper rustle, no extra voices.",
#       "non_diegetic_music": "No instrumental music, only the natural ambient bed.",
#   },
# }
H3_EN = {}
