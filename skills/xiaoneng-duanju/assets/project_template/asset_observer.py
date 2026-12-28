# -*- coding: utf-8 -*-
"""Qwen Image 2.1 文生图规范（observer 视角）资产提示词组装器 — 通用、数据驱动。

项目 data.py 提供三组数据字典，本模块按规范拼成 observer 陈述句：
  OBS_CHAR[n] = dict(age=生命阶段, gender=性别, nationality=国籍/地域, identity=身份,
                     face=面部, hair=发型, hair_acc=发饰, outfit=服装(带材质),
                     accessory=配饰, body_acc=身体标志物,
                     side=侧面, body_side=纯身体侧面, back=背面, aura=气质)
  ★ v1.6.51 规则：gender / nationality 为角色必填字段，三套资产图提示词首句逐字带出。
  ★ v1.6.54 规则：hair / hair_acc 为角色必填字段，三套资产图左区头部特写逐字带出发型与发饰。
  OBS_SCENE[n] = dict(kind=场景类型, tone=色调(带修饰), spots=[方位短语×6], light=光照句, mood=整体构图句)
  OBS_PROP[n]  = dict(name=道具名, look=全貌, detail=关键细节, light=光照句)

规范要点（对齐 system_prompt_t2i）：
  - 现在时第三人称陈述、开头句命名媒介/风格/主体/背景；
  - 分区走位（角色五视图=上下两区、场景按方位、道具单张）；
  - 颜色带材质修饰、年龄用生命阶段、枚举不概括；
  - 光照独立一句、结尾一句整体构图。

角色资产图 = 用户模板 16:9 横屏 5 View 三分区五视图（左：头部正面+90°侧脸；
中：无头正面+90°侧面站姿；右：全身背面站姿有头）。场景=镜头视角空镜，道具=单张白底照。
五步流程无分镜图，资产图直接作 H3 Ref2VA 参考图。
"""
import re as _re
ZERO_TEXT = "画面上不应出现任何文字、水印或乱码符号。"

# ============================================================================
# v1.6.48 用户裁定：所有任务（所有项目）的角色资产图提示词统一按此模板编排。
# 七句骨架逐字保留（16:9 横屏、5 View 三分区 + 手部纪律），细节作为补充句接在对应分区句之后，
# 三套模型（MOSS/H3Image/Qwen）的角色部分完全一致，场景/道具仍按各自规范。
# 全局图片数量锁定为 5 张，故 v1.6.37 的局部特写格自本版起不再注入（crop 入参兼容保留）。
# v1.6.53 规则（用户裁定）：人物手中不拿道具——第七句固定注入，三套模型共用。
# 校验器逐字检查这七句。
# ============================================================================
CHAR_TEMPLATE = [
    "【角色 5 View 资产参考图提示词】全局图片数量锁定：总共5张图片==2张头面部特写+2张无头站姿立绘+1张全身背面站姿图立绘。",
    "画幅：16:9 横屏，全风格通用角色 5 View 资产参考图，白底纯色干净背景，无文字、乱码符号，真人实拍级全身模型拆解。",
    "排版结构：左、中、右分区式专业角色设定图——",
    "左区：大比例头部、面部近景/特写（左区上是头部正面+左下区是头部90°侧脸特写，五官10项锁定）。",
    "中区：无头站姿二联横排（无头正面站姿 + 无头 90°侧面站姿，无头==颈部平整截断，只保留颈部往下的身体，没有头部，画面裁切在颈部，颈部截面干净，完整躯干和服装，高精度服装细节）。",
    "右区：全身背面站姿（角色完整的站立背面图，有头）。",
    "手部空置：全身各视图中双手自然垂放于身体两侧、手指放松不持物，手中不拿任何道具、器物或书写工具；配饰只作穿戴（腕饰/腰饰/发饰），不出现在手中。",
]

def _char_prompt_core(d, outfit, body_acc, body_side, back, crop=None):
    """按用户模板生成角色资产图提示词（七句骨架逐字 + 细节接在对应分区句后）。"""
    # v1.6.54 规则（用户裁定）：左区头面部特写必须写发型 + 发饰（有头视图才写，
    # 中区无头视图禁头部词不变）。三套模型共用本函数，一处注入全链一致；字段缺失
    # 时留空（老项目不崩），由 validate 硬门判 FAIL。
    _hair = d.get('hair') or ''
    _hair_acc = d.get('hair_acc') or ''
    _hair_line = f"发型{_hair}，发饰{_hair_acc}；" if (_hair or _hair_acc) else ''
    face_detail = (f"左区上正面可见{d['face']}；{_hair_line}"
                   "左下区90°侧脸五官比例与正面完全一致、发型与发饰在正侧两面保持一致、可辨认为同一人。")
    body_detail = (f"中区正面站姿身着{outfit}，可见{body_acc}；"
                   f"中区90°侧面站姿{body_side}。")
    back_detail = f"右区背面{back}。"
    # v1.6.51 规则（用户裁定）：人物资产提示词必须带性别 + 国籍描述，三套模型共用本函数，
    # 因此一处注入即全链生效。字段缺失时留空（老项目不崩），由 validate 硬门判 FAIL。
    _gender = d.get('gender') or ''
    _nationality = d.get('nationality') or ''
    _who = (_nationality + _gender) if (_nationality or _gender) else ''
    return "\n".join([
      f"呈现{d['age']}{_who}{d['identity']}，气质{d['aura']}。",
      CHAR_TEMPLATE[0],
      CHAR_TEMPLATE[1],
      CHAR_TEMPLATE[2],
      CHAR_TEMPLATE[3] + face_detail,
      CHAR_TEMPLATE[4] + body_detail,
      CHAR_TEMPLATE[5] + back_detail,
      CHAR_TEMPLATE[6],
      ZERO_TEXT,
    ])

# 无头格剔除服装里混进的头部词（如"头戴软帽"），头部配饰只在背面有头那格。
_HEADWORD = _re.compile(r'[，、]?头戴[^，。；]*|[，、]?戴软帽[^，。；]*|[，、]?软帽[^，。；]*')
def _strip_head(text):
    return _HEADWORD.sub('', text).strip('，、 ')


def obs_char(n, d):
    """角色资产图 = 用户模板：16:9 横屏、5 View 左中右三分区。
    左区：头部正面 + 左下90°侧脸特写（五官10项锁定、可辨认为同一人）。
    中区：无头正面站姿 + 无头90°侧面站姿（颈部平整截断、只剩颈部以下）。
    右区：全身背面站姿（有头）。全局锁定 5 张图。"""
    outfit = _strip_head(d['outfit'])
    body_acc = d.get('body_acc') or d.get('accessory', '')
    body_side = d.get('body_side') or d.get('side', '')
    back = d['back']
    if back.startswith('背面'):
        back = back[2:]
    # v1.6.47：统一走用户模板骨架（六句逐字），细节格作为补充句追加。
    return _char_prompt_core(d, outfit, body_acc, body_side, back, d.get('detail_crop'))


def obs_scene(n, d):
    """场景图按视频镜头视角写：摄像机平视机位的无人实景空镜，有真实纵深与透视，
    不再是 45° 等轴测全景；方位词仍是观众视角的画面方位。"""
    body = "；".join([
      f"这是一张横向的写实实景场景空镜照片，电影摄像机平视机位（贴近人眼高度、真实纵深与透视），呈现{d['kind']}，色调为{d['tone']}"
    ] + d['spots'] + [
      d['light'], "空间陈设位置固定、构图稳定，整体是无人空镜，画面为摄像机视角所见的真实场景"])
    return body + "。" + ZERO_TEXT


def obs_prop(n, d):
    """道具资产图仅保留单张：一张白底写实道具照（全貌 + 关键细节），无分格。"""
    body = "；".join([
      f"这是一张横向的写实道具照片，纯白无缝背景，呈现{d['name']}：{d['look']}",
      f"细节处{d['detail']}", d['light'],
      "单张完整画面、无分格、无手无人展示"])
    return body + "。" + ZERO_TEXT


def build_all(OBS_CHAR, OBS_SCENE, OBS_PROP):
    """返回 {资产号: observer提示词}，按三组数据字典拼装。"""
    out = {}
    for n, d in OBS_CHAR.items():
        out[n] = obs_char(n, d)
    for n, d in OBS_SCENE.items():
        out[n] = obs_scene(n, d)
    for n, d in OBS_PROP.items():
        out[n] = obs_prop(n, d)
    return out


# ============================================================================
# v1.6.46 三套模型提示词规范渲染器（共享同一份 OBS_* 结构化数据）
#   - MOSS-Image：长自然语言、主体+动作→场景→位置构图→光线材质→色调氛围，
#     画面文字用引号；关 Prompt Enhance；排除项以正向句写进正文。
#   - MiniMax H3 Image：描述整张图、每个元素给位置、末尾简短排除清单。
#   - Qwen Image 2.1：画种定调句+主体细节+环境+光线镜头+末尾一行描述性风格标签，
#     中英等价、比例不写正文、禁评分型标签、否定改正向陈述。
# 三套共享 OBS_CHAR/OBS_SCENE/OBS_PROP 与全部结构锚句；只在组织与措辞风格上区分。
# ============================================================================

# v1.6.47：三套模型（Moss/H3Image/Qwen）的角色资产图统一走用户模板骨架，
# 六句逐字一致，仅场景/道具保留各自模型规范。
def _moss_char(n, d):
    outfit = _strip_head(d['outfit'])
    body_acc = d.get('body_acc') or d.get('accessory', '')
    body_side = d.get('body_side') or d.get('side', '')
    back = d['back'][2:] if d['back'].startswith('背面') else d['back']
    return _char_prompt_core(d, outfit, body_acc, body_side, back, d.get('detail_crop'))


def _moss_scene(n, d):
    spots = "；".join(d['spots'])
    return " ".join([
        f"一张16:9横幅的真实写实场景空镜摄影作品，主体是{d['kind']}、色调为{d['tone']}，"
        "电影摄像机贴近人眼高度的平视机位、真实纵深与透视，画面中没有人。",
        f"各元素在画面中的位置依次是：{spots}。",
        d['light'],
        "前景、中景、背景层次分明，空间陈设位置固定、构图稳定，是摄像机视角所见的真实无人空镜，"
        "材质纹理如实还原、不卡通不绘画不渲染。",
        "画面里没有任何需要阅读的文字或标识。",
        ZERO_TEXT,
    ])


def _moss_prop(n, d):
    return " ".join([
        f"一张16:9横幅的真实写实道具照片，纯白无缝背景，画面正中只有{d['name']}：{d['look']}。",
        f"细节上{d['detail']}；道具居中对焦、位置固定、无遮挡、单张完整画面、无分格、无手无人展示。",
        d['light'],
        "材质纹理按实物如实还原、不卡通不绘画不渲染，画面里没有任何需要阅读的文字或标识。",
        ZERO_TEXT,
    ])


def _h3image_char(n, d):
    outfit = _strip_head(d['outfit'])
    body_acc = d.get('body_acc') or d.get('accessory', '')
    body_side = d.get('body_side') or d.get('side', '')
    back = d['back'][2:] if d['back'].startswith('背面') else d['back']
    return _char_prompt_core(d, outfit, body_acc, body_side, back, d.get('detail_crop'))


def _h3image_scene(n, d):
    spots = "；".join(d['spots'])
    return " ".join([
        "一张16:9横幅的真实写实场景空镜照片，电影摄影机平视机位、贴近人眼高度、真实纵深透视，"
        f"呈现{d['kind']}、色调{d['tone']}，画面里没有人。",
        f"元素位置：{spots}。",
        d['light'],
        "各陈设位置固定、构图稳定，是摄像机视角所见的真实无人空镜，材质纹理如实还原、"
        "不卡通不绘画不三维渲染。",
        ZERO_TEXT,
        "不要出现人物，不要出现多余物件，不要剖面墙或建筑剖面。",
    ])


def _h3image_prop(n, d):
    return " ".join([
        f"一张16:9横幅的真实写实道具照片，纯白无缝背景，画面正中位置只有{d['name']}：{d['look']}。",
        f"细节上{d['detail']}；道具居中、单张完整画面、无分格、无手无人展示、位置固定无遮挡。",
        d['light'],
        "材质纹理按实物如实还原，不卡通不绘画不三维渲染。",
        ZERO_TEXT,
        "不要出现手，不要出现人物，不要出现多余道具。",
    ])


def build_all_moss(OBS_CHAR, OBS_SCENE, OBS_PROP):
    """MOSS-Image 规范：长自然语言、位置构图、光线材质、色调氛围、正文内正向排除句。"""
    out = {}
    for n, d in OBS_CHAR.items():
        out[n] = _moss_char(n, d)
    for n, d in OBS_SCENE.items():
        out[n] = _moss_scene(n, d)
    for n, d in OBS_PROP.items():
        out[n] = _moss_prop(n, d)
    return out


def build_all_h3image(OBS_CHAR, OBS_SCENE, OBS_PROP):
    """MiniMax H3 Image 规范：描述整张图+逐元素位置+末尾简短排除清单。"""
    out = {}
    for n, d in OBS_CHAR.items():
        out[n] = _h3image_char(n, d)
    for n, d in OBS_SCENE.items():
        out[n] = _h3image_scene(n, d)
    for n, d in OBS_PROP.items():
        out[n] = _h3image_prop(n, d)
    return out


def build_all_qwen(OBS_CHAR, OBS_SCENE, OBS_PROP):
    """Qwen Image 2.1 规范：画种定调句+五段式+末尾描述性风格标签（即原 build_all）。"""
    return build_all(OBS_CHAR, OBS_SCENE, OBS_PROP)
