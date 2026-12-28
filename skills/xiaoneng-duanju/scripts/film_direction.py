# -*- coding: utf-8 -*-
"""导演决策层 — 从剧本数据自动推断镜头动机、表演曲线、摄影与光影。

定位：使用者只交剧本，本模块承担导演 / 摄影 / 表演指导 / 剪辑四份工作。
输出供 build.py 写入 02 分镜脚本的「逐镜导演阐述」（供人工复核）。
v1.6.32 起导演阐述不再注入 H3 正文：H3 只需主体+动作+机位+光线+台词的干净六要素，
镜头调度/表演三拍/物理接触属给人看的排练级信息，塞进 H3 是堆砌噪声且模型执行不了。

硬约束（不得破坏既有管线）：
1. 不产生任何说话语义词（说 / 开口 / 口型 / 嘴唇 / 闭口 / 发声 / 台词 / 音节 / 吞咽 / 混响），
   避免 H3 在非 <d> 区被激活说话意图而自编内容。
2. 不写推 / 拉 / 推进 / 拉近等同场景推拉语义；同场景只用固定机位、焦段、机位高度表达。
3. 不写导演风格名、slug 或英文；全部中文可执行描述。
4. 全部规则按镜型 / 情绪 / 前后镜关系推断，不绑定任何具体剧目、人物或道具。
"""
import re

# ---------- 表演三拍规则库 ----------
# 结构：(匹配词, (第一拍 起, 第二拍 承, 第三拍 转))
# 按优先级排列：特殊情绪在前，通用叙述在后；命中第一个即止。
PERF_BEATS = (
    (('悬念', '静穆', '屏息', '留白'),
     ('注意力先落在画面深处的细节上、呼吸放轻',
      '光线或物件有一次极缓慢的位移、焦点不变',
      '画面停在那个细节上、留出空白让观众自己想')),
    (('轻盈', '魂', '梦', '迷离', '归魂', '出窍', '恍惚', '神秘', '出神'),
     ('呼吸变浅、身体重心微微上提',
      '衣袂与发丝先动、视线落在远处虚空',
      '动作收在一个悬停的姿态上、目光慢慢回焦')),
    # v1.6.31 拆分：冷艳/克制的决绝 ≠ 刚烈/忍痛的决绝。
    # 旧档把「决绝」一律写成剧痛反应（身体剧震/气力泄尽），用在冷艳陈述上会画成剧痛。
    (('冷艳', '冷厉', '凛然', '一字一顿', '一字一句', '清冷', '淡然', '平静而坚定'),
     ('呼吸放平、下颌微抬、指节轻轻收拢',
      '目光定住不移、睫毛轻眨一次、肩线保持不动',
      '气声平稳收住、视线仍锁在原处、姿态毫不松懈')),
    (('忍痛', '刚烈', '狠厉', '决绝', '决然', '下定', '坚定', '不容置疑', '倔强'),
     ('呼吸先屏住、指节收紧到发白',
      '发力瞬间脖颈绷直、眼睑猛闭又睁、身体剧震',
      '气力泄尽肩塌下去、视线落在自己手上')),
    (('暴怒', '气急', '怒', '逼问', '嗔怪', '拂袖', '恨铁', '语塞', '强硬', '愤', '恼', '厉声',
      '急切', '命令', '不容分说'),
     ('眉心拧起、重心前移',
      '手指朝对方方向一顿、上身压低、呼吸变重',
      '胸膛起伏两次后骤然停住、目光不移开')),
    (('怔', '惊', '错愕', '呆', '愣', '难以置信', '毛骨', '心悸', '僵住'),
     ('动作停在半途、手悬在空中',
      '瞳孔微缩、头部微后仰、呼吸断了一拍',
      '喉结轻动、目光重新聚焦、手指慢慢收回')),
    (('动容', '心软', '眼眶', '泛红', '痴', '疼', '心被击中', '会心', '珍重', '温柔'),
     ('目光先避开、睫毛快速眨两下',
      '下颌绷紧又松开、喉结轻动、手指蜷起又展平',
      '抬手停在半空又放下、视线最终落回对方身上')),
    (('戏谑', '促狭', '调侃', '打趣', '揶揄', '玩味', '得意', '调皮', '憨笑', '忍俊', '激将', '嘲',
      '尴尬', '噎住', '神神叨叨', '神秘兮兮'),
     ('目光先绕对方半圈、下巴微抬',
      '单侧嘴角先动、上身前倾半寸、手指轻叩身侧',
      '笑意收住一半、目光仍停在对方脸上等反应')),
    (('犹疑', '迟疑', '犹豫', '徘徊', '自我怀疑', '心事', '苦涩', '自嘲', '妥协'),
     ('目光先落在近处物件上停住、肩线微收',
      '手指在物件边缘来回两次、呼吸浅而短',
      '视线抬起又立刻垂下、重心向后移半寸')),
    (('喜', '畅快', '兴奋', '称奇', '大笑', '惊喜'),
     ('眉先抬起、脚步顿住',
      '眼睛睁大、上身前倾、手指抓住身旁物件',
      '笑意从眼角漫开、呼气变长、身体微微后仰')),
    (('压抑', '克制', '隐忍', '震动', '唏嘘', '自量', '认命', '歉', '赔笑', '不容分说',
      '禀报', '传话', '陈述', '正色', '说服', '气喘', '郑重'),
     ('下颌微收、双手在身前叠放',
      '呼吸放慢、指尖压住掌心、肩线纹丝不动',
      '目光越过对方看向远处、面部下半有一瞬极轻的抽动')),
    (('沉思', '思索', '盘算', '冷静', '追忆', '病中', '疑惑', '寻思'),
     ('目光落在桌面某处、呼吸平稳',
      '头部微偏、手指缓慢摩挲物件边缘',
      '视线收回、身体保持原姿态不动')),
)
DEFAULT_BEATS = ('目光先有明确落点、呼吸平稳',
                 '头部微偏、手指有一次细微动作',
                 '视线平稳收回、身体停在一次完整的姿态上')

# 无角色空镜的景物运动三拍（禁身体/呼吸/视线/手指等拟人词）
EMPTY_BEATS = (('主体静止悬置、天光在表面缓慢移动',
                '一阵风掠过、主体沿受力方向摆出第一道弧线',
                '风力收住、主体回摆并停在一次更小的余振上'),
               ('轮廓先被侧光勾出、画面其余保持虚化',
                '受风面绕轴轻转、板面向外荡开一线',
                '受风物件停在半开的角度、余下的晃动交给寂静'),
               ('空无一物的内部先入画、边缘竹条清晰',
                '风从画面外掠入、吊点轻微受力下垂',
                '吊点回弹、主体归于静穆只余细响'))


# v1.6.56：空镜主体材质分类。火焰/灯花靠热气与灯芯形变，不是悬挂板面，
# 禁「吊挂点受力 / 板面绕轴 / 摆幅收住」这类机械悬挂受力套到火焰上。
FIRE_WORDS = ('灯花', '火焰', '烛火', '焰', '火苗', '灯焰', '灯芯', '烛芯')
PAPER_WORDS = ('书', '页', '卷', '纸页')
HANG_WORDS = ('悬', '吊', '帘', '旗', '幡')
FIRE_BEATS = ('灯焰先被气流压低、灯芯的白光点聚起',
              '灯芯爆出一朵灯花、火苗骤然蹿高',
              '火苗回弹、余焰在灯芯上轻晃后归于稳定')
PAPER_BEATS = ('风掀动薄页、纸页逐张翻起',
               '翻起的纸页在空中停住一角',
               '纸页落回桌面、旁边物件静置不动')


def _empty_subject_kind(s, D=None):
    """空镜主体材质 → fire / paper / wind / hanging / static。
    SCENERY_FOCUS 登记的镜头移向目标优先于 frame 里的前景道具。"""
    text = str(s.get('frame') or '') + str(s.get('action') or '')
    focus = (getattr(D, 'SCENERY_FOCUS', {}) or {}).get(s.get('no')) if D else None
    if focus:
        text = str(focus) + text
    if any(k in text for k in FIRE_WORDS):
        return 'fire'
    if any(k in text for k in PAPER_WORDS):
        return 'paper'
    if '风' in text:
        return 'wind'
    if any(k in text for k in HANG_WORDS):
        return 'hanging'
    return 'static'


def _empty_beats(emotion, s=None, D=None):
    """v1.6.56：先按主体材质选景物运动三拍，材质不明才按情绪兜底保留多样性。"""
    if s is not None:
        kind = _empty_subject_kind(s, D)
        if kind == 'fire':
            return FIRE_BEATS
        if kind == 'paper':
            return PAPER_BEATS
        if kind == 'wind':
            return EMPTY_BEATS[1]
        if kind == 'hanging':
            return EMPTY_BEATS[2]
    text = str(emotion or '')
    if any(k in text for k in ('惊', '异', '突', '骤')):
        return EMPTY_BEATS[1]
    if any(k in text for k in ('静', '穆', '悬念', '空')):
        return EMPTY_BEATS[0]
    return EMPTY_BEATS[2]

# ---------- 景别 → 焦段 ----------
FRAMING_LENS = (('特写', '85mm'), ('近景', '85mm'), ('中近景', '50mm'),
                ('中景', '35mm'), ('中远景', '24mm'), ('远景', '24mm'))


def _perf(s, D):
    """兼容两套数据：项目内嵌五元组（emotion/expression/eyes/micro/camera）
    与 skill 模板 D.PERF[s['no']] 五元组。"""
    if all(k in s for k in ('emotion', 'expression', 'eyes', 'micro', 'camera')):
        return (s['emotion'], s['expression'], s['eyes'], s['micro'], s['camera'])
    pf = getattr(D, 'PERF', {}) or {}
    return pf.get(s['no'], ('平静', '自然', '有焦点', '姿态稳定', '中景固定机位'))


def _beats(emotion):
    text = str(emotion or '')
    for keys, beats in PERF_BEATS:
        if any(k in text for k in keys):
            return beats
    return DEFAULT_BEATS


def _camera_plan(s, pf, typ, D):
    """摄影：焦段 / 机位高度 / 支撑方式 / 前景遮挡 / 焦点。禁推拉语义。空镜焦点落物件轮廓。"""
    cam = str(pf[4])
    lv = next((name for name, _ in FRAMING_LENS if cam.startswith(name)), None)
    lens = dict(FRAMING_LENS).get(lv, '50mm')
    if '低机位' in cam or '仰' in cam:
        height = '机位略低于眼平、轻微仰角'
    elif '俯' in cam:
        height = '机位略高于眼平、俯角'
    else:
        height = '眼平机位'
    if typ == 'action':
        support = '肩扛跟拍、保留细微呼吸感'
    elif typ == 'emotion' or s['dur'] >= 8:
        support = '固定机位、画面无抖动'
    elif _is_empty(s, D):
        support = ('固定机位、仅有灯焰自身形变造成的轻微画面变化'
                   if _empty_subject_kind(s, D) == 'fire' else
                   '固定机位、仅有风致造成的轻微画面变化')
    else:
        support = '固定机位、仅呼吸级微幅变化'
    parts = [f'{lens}焦段', height, support]
    m = re.search(r'前景([^，。；]+)', str(s.get('frame') or ''))
    if m:
        parts.append(f'前景{m.group(1)}虚化遮挡画面一侧')
    if _is_empty(s, D):
        focus = ('焦点落在灯焰轮廓与灯花爆点上、锁定火苗边缘'
                 if _empty_subject_kind(s, D) == 'fire' else
                 '焦点落在画面主体上、锁定物件轮廓与边缘')
    else:
        focus = '焦点落在主体手部动作上' if typ == 'action' else '焦点落在主体眼部'
    parts.append(focus)
    return '、'.join(parts)


def _light_plan(s, D):
    """光影：实光源 / 来向 / 色温 / 暗部层次。用画面内真实材料，不做调色覆盖。"""
    text = str(s.get('frame') or '') + str(s.get('action') or '')
    if '烛' in text:
        src = '画面内烛火'
    elif '油灯' in text:
        src = '画面内油灯'
    elif '宫灯' in text:
        src = '画面内宫灯'
    elif '窗' in text:
        src = '窗外天光'
    elif '天光' in text:
        src = '现场天光'
    elif '灯' in text:
        src = '画面内灯具'
    else:
        src = '现场自然光'
    if '自左' in text or '左侧' in text:
        direction = '光自画面左侧斜入'
    elif '自右' in text or '右侧' in text:
        direction = '光自画面右侧斜入'
    elif '逆光' in text:
        direction = '逆光勾出轮廓'
    elif _is_empty(s, D):
        direction = '侧光勾出主体轮廓、明暗落在物件材质上'
    else:
        direction = '侧光落在主体面部'
    if '冷' in text:
        tone = '冷调偏青'
    elif '暖' in text:
        tone = '暖调偏琥珀'
    else:
        tone = '色温克制'
    return f'{src}为实光源、{direction}、{tone}、暗部保留细节不过曝'


def _is_empty(s, D):
    """纯景物空镜：无在场主体且 PERF 明确标「无视线」，表演/接触/视线走景物语义。
    画外旁白镜的 PERF 仍写「视线…」时（历史数据），按人物表演处理，不改其文案。"""
    if s.get('chars') or []:
        return False
    pf = _perf(s, D)
    return '无视线' in str(pf[2])


def _contact(s, D):
    """物理接触点：动作落在真实物件上，避免人物在虚空里比划的生成感。
    空镜走景物受力分支：风/重力作用在物件上，不写手指、衣袖、身体。"""
    if _is_empty(s, D):
        if _empty_subject_kind(s, D) == 'fire':
            return '动作有真实受力：热气上升托起灯焰、灯芯爆出一朵灯花、余焰随气流轻晃后回稳'
        text = str(s.get('frame') or '') + str(s.get('action') or '')
        if any(k in text for k in ('书', '页', '卷')):
            return '动作有真实受力：风掀动薄页、纸页逐张翻起、旁边物件静置不动'
        if '风' in text:
            return '动作有真实受力：风持续作用在悬空主体与板面上、主体摆幅逐次收住、板面绕轴转开'
        return '动作有真实受力：重力与惯性作用在主体上、吊挂点轻微受力、摆幅逐次收住'
    names = [D.ASSETS[n]['name'] for n in (s.get('props') or [])
             if n in D.ASSETS and D.ASSETS[n].get('type') == '道具']
    frame = str(s.get('frame') or '')
    if names:
        n = names[0]
        return f'动作有真实接触：手指或衣袖擦过{n}、物件随力有极轻位移'
    for kw in ('桌', '窗', '椅', '墙', '帘', '案', '榻', '地'):
        if kw in frame:
            return f'动作有真实接触：指尖或衣料掠过身旁的{kw}、留下可看见的受力反应'
    return '动作有真实落点：身体重心压在支撑面上、衣料随惯性有一次自然回摆'


def _eyeline(s, roles, D):
    names = [D.ASSETS[n]['name'] for n in roles if n in D.ASSETS]
    if not roles:
        return '注意力焦点由画面里唯一在动的物件承担'
    if len(names) >= 2:
        return f'{"与".join(names)}保持左右位置关系一致、视线朝画内对方、反打不越轴'
    if s.get('line'):
        return f'{names[0]}目光有明确落点、不游移'
    return f'{names[0]}视线落在身前物件上、有清晰落点'


def _in_out(s, pf, idx, same_scene, same_roles, D):
    """动作接点：入画承接、出画留给下一镜。每镜独立生成，故写「本镜起/末」而非跨镜指令。"""
    action = str(s.get('action') or '')
    if idx == 0:
        enter = '本镜起：空间与人物关系一次交代清楚、给观众进入点'
    elif same_scene and same_roles:
        enter = f'本镜起：承接上镜未收的那段动作，人物已在本镜位置、{action}顺势继续'
    elif same_scene:
        enter = '本镜起：视线从画外收回落到本镜主体上、情绪接续上镜'
    else:
        enter = '本镜起：人物已在新场景位置、动作从上镜末态直接接续'
    emo = str(pf[0])
    # 出画句按本镜情绪档与动作性质分化，避免全片同一句收尾模板
    if any(k in emo for k in ('决绝', '忍痛', '刚烈', '暴怒', '气急', '怒', '逼问', '强硬')):
        leave = '本镜末：发力后的余势慢慢卸掉、重心沉在支撑面上、目光不移开'
    elif any(k in emo for k in ('惊', '怔', '错愕', '难以置信', '毛骨')):
        leave = '本镜末：视线重新聚焦、手从半途慢慢收回、留出反应余量'
    elif any(k in emo for k in ('动容', '痴', '疼', '心软', '眼眶', '温柔', '会心')):
        leave = '本镜末：手停在半空又轻轻放下、目光落在对方身上不再移开'
    elif any(k in emo for k in ('戏谑', '促狭', '调侃', '得意', '玩味', '激将')):
        leave = '本镜末：笑意收住一半、下巴微抬停在原处、等对方的反应'
    elif any(k in emo for k in ('轻盈', '魂', '梦', '迷离', '出窍')):
        leave = '本镜末：动作悬在一个未落定的姿态上、衣料仍在缓慢回摆'
    # v1.6.60：合并段后段级情绪单一化，补常见文戏情绪档，避免全片落默认档套模板。
    elif any(k in emo for k in ('沉郁', '沉', '郁', '低落', '怅', '读不进', '心事')):
        leave = '本镜末：指尖停在半翻的纸角上、呼吸轻顿后画面安静收束、余韵留在灯影里'
    elif any(k in emo for k in ('警觉', '警惕', '戒备', '凝神', '紧张')):
        leave = '本镜末：肩背仍绷着、视线钉在方才的方向、身子停在将动未动的姿态上'
    elif any(k in emo for k in ('轻笑', '坦然', '从容', '淡', '释然', '自在')):
        leave = '本镜末：唇角那点笑意慢慢收住、目光安稳地停住、衣袖余动未散'
    elif '悬念' in emo or not s.get('line'):
        leave = '本镜末：画面停在那个细节上、光线与物件继续微动、留出空白'
    else:
        # 有台词的文戏：收在对方脸上的反应，而非一律「倾听姿态」
        leave = '本镜末：目光从对方脸上移开一寸、身体停在这一段情绪收束后的姿态上'
    return enter, leave


def _subject_of(s, D):
    """表演三拍归属镜：优先说话人，其次第一个在场角色，空镜用画面主体。"""
    roles = [c for c in s['chars'] if D.ASSETS.get(c, {}).get('type') == '角色']
    sp = s.get('speaker')
    if sp in roles:
        return D.ASSETS[sp]['name']
    if roles:
        return D.ASSETS[roles[0]]['name']
    # v1.6.56：空镜主体取 SCENERY_FOCUS 登记的目标，不再泛称「画面主体」。
    focus = (getattr(D, 'SCENERY_FOCUS', {}) or {}).get(s.get('no'))
    return str(focus) if focus else '画面主体'


def direction(s, idx, shots, D, typ='dialogue'):
    """自动推断一镜的导演决策，返回 dict。idx 为 0-based 全片序号。"""
    pf = _perf(s, D)
    prev = shots[idx - 1] if idx > 0 and len(shots) >= idx else None
    same_scene = prev is not None and prev.get('scene') == s.get('scene')
    same_roles = prev is not None and set(prev.get('chars') or []) == set(s.get('chars') or [])
    roles = [c for c in s['chars'] if D.ASSETS.get(c, {}).get('type') == '角色']
    empty = _is_empty(s, D)
    enter, leave = _in_out(s, pf, idx, same_scene, same_roles, D)
    if empty:
        motive = '建立镜头：先把空镜主体与空间立住、让观众看清画面里唯一在动的物件'
        enter = ('本镜起：空镜主体一次交代清楚、给观众进入点' if idx == 0 else
                 '本镜起：画面空间与灯焰形变关系一次交代清楚、让观众看清本镜唯一在动的灯花'
                 if _empty_subject_kind(s, D) == 'fire' else
                 '本镜起：画面空间与风致受力关系一次交代清楚、让观众看清本镜唯一在动的物件')
        leave = ('本镜末：余焰回到灯芯上、光线继续微动、留出空白'
                 if _empty_subject_kind(s, D) == 'fire' else
                 '本镜末：风止后物件停在余振里、光线继续微动、留出空白'
                 if '风' in str(s.get('action') or '') else
                 '本镜末：画面停在那个细节上、光线与物件继续微动、留出空白')
    elif idx == 0:
        motive = '建立镜头：先立住空间与人物关系，让观众知道这一场发生在哪里'
    elif same_scene and same_roles:
        motive = '同一场戏往内收一层：把注意力从上镜的动作收到本镜的反应上'
    elif same_scene:
        motive = '同一场戏转到另一侧：交代另一方听到后的反应'
    else:
        motive = '场景切换承接叙事：用人物动作把上一场的情绪带进新空间'
    beats = s.get('_beats_override') or (_empty_beats(pf[0], s, D) if empty else _beats(pf[0]))
    if s.get('_motive_override'):
        motive = s['_motive_override']
    if s.get('_enter_override'):
        enter = s['_enter_override']
    if s.get('_leave_override'):
        leave = s['_leave_override']
    tempo = ('长镜内让呼吸走完一次、三次微变化依次展开，不在中途换气点切碎'
             if s['dur'] >= 8 else
             '两次微变化落在中段、末段留出半拍静止，节奏不匀不飘')
    return dict(
        subject=_subject_of(s, D),
        empty=empty,
        motive=motive,
        enter=enter,
        leave=leave,
        eyeline=_eyeline(s, roles, D),
        framing=str(pf[4]),
        camera=_camera_plan(s, pf, typ, D),
        light=_light_plan(s, D),
        contact=_contact(s, D),
        beats=beats,
        tempo=tempo,
    )


def film_text(d):
    """[v1.6.32 起 build/validate 不再调用，保留仅供外部脚本兼容]
    紧凑导演阐述（中文、无说话语义、无推拉）。导演阐述现只走 board_text 写入分镜脚本。"""
    b = d['beats']
    if d.get('empty'):
        beats_label = f"景物运动三拍（{d['subject']}）"
        tempo = '风来风止的两段式节奏、余振比主摆更轻，不在中途切断运动'
    else:
        beats_label = f"表演三拍（{d['subject']}的身体与呼吸）"
        tempo = d['tempo']
    return (f" 镜头调度：{d['motive']}；{d['enter']}；{d['eyeline']}；"
            f"{d['camera']}；{d['light']}。 "
            f"{beats_label}：①{b[0]}；②{b[1]}；③{b[2]}；{tempo}；{d['leave']}。"
            f" {d['contact']}。")


def board_text(d):
    """注入 02 分镜脚本的逐镜导演阐述（分点、供人工复核）。"""
    b = d['beats']
    beats_label = f"景物运动三拍（{d['subject']}）" if d.get('empty') else f"表演三拍（{d['subject']}）"
    return (f"- 镜头动机：{d['motive']}\n"
            f"- 入画 / 出画：{d['enter']}；{d['leave']}\n"
            f"- 视线与轴线：{d['eyeline']}\n"
            f"- 摄影：{d['framing']}；{d['camera']}\n"
            f"- 光影：{d['light']}\n"
            f"- 物理接触：{d['contact']}\n"
            f"- {beats_label}：①{b[0]} ②{b[1]} ③{b[2]}\n"
            f"- 节奏：{d['tempo']}")
