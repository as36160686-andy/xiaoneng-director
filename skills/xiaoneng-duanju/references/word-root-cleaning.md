# 词根清洗纪律（H3 Lexicon Cleanup · v1.6.63 落地，适配七产物管线）

> **原理**：H3 不是在"理解导演意图"，是在**按词逐个找视觉元素**。
> 你写"不看她"，它丢掉"不"，去找"她"——然后画"看她"。
> 你写"气质阴郁"，它丢掉"气质"，去找"阴郁"——然后给你一张通用阴沉脸。
> 你写"亮着的手机屏幕"+ 台词，它把台词渲染成屏幕上的字幕（⑨ 类，实测见 diagnose.md D26b）。
>
> **所以：任何进入正文的词，都必须是能被画出来的东西；任何入画的物体，都要想一遍"它会不会替模型承载文字"。**

---

## 零、一条分界线：镜行头 vs 镜行正文

```
[Shot 2] Medium shot, 45-degree side angle, slow push in; she walks three steps to the desk.
         └────────── 镜行头（允许镜头语法）──────────┘ └──── 镜行正文（只许人和物）────┘
```

| 区域 | 允许 | 禁止 |
|---|---|---|
| **镜行头**（第一个分号之前） | 景别 / 机位角度 / 运镜 / static | 形容词、情绪词、比喻 |
| **镜行正文**（分号之后） | 人物动作、表情肌肉、道具状态、空间位置、光的方向 | **任何镜头术语、摄影术语、抽象评价、心理动词、比喻、声音词、否定词、文字载体诱导** |

这条线是**可机检的**。守住它，80% 的词根污染就没了。

---

## 零之二、豁免区一：风格底行

本管线（v1.6.45）风格底行**独立于 [Shot] 只写一次**（动态光变除外），是唯一允许出现摄影术语的地方：它不进镜行、不参与逐镜渲染，只定整体质感。

**豁免边界（三条，缺一条就不豁免）**

| 条件 | 说明 |
|---|---|
| 只讲**整体质感** | `shallow depth of field` / `fine film grain` / 色温 / 胶片颗粒 → 放行 |
| **不掺否定根** | `no grain` / `without distortion` → 照样清，词根会被渲染 |
| **不掺元描述根** | `composition` / `framing` / `axis` → 照样清，会画出框和线 |

**豁免是默认放行，不是永久许可——以实测为准**：某术语若被实测会硬做效果（`depth of field` 全片死虚焦），降级为硬根，改用等效可见事实。

---

## 零之三、豁免区二：抑制句（不得清洗）

以下句子是官方规范必需的**抑制句**，不是画面污染，清洗时**原样保留**（与 SKILL.md §一.1k 豁免区一致）：

| 抑制句 | 作用 |
|---|---|
| 口型锁「不做口型 / lips remain completely closed」 | 画外声闭口证据 |
| 闭口锁「画面中人物保持闭口」 | 无台词段静默 |
| 空镜「画面无人物开口」 | 空镜段 |
| 人数锚「画面中只有一人」 | 防分身 |
| 字幕抑制句（v1.6.64 正向写法） | 防烧字幕 |
| 时间窗「其余时间画面安静 / the rest of the shot quiet」 | 对白窗口隔离 |

**注意**：抑制句挡得住"措辞级"字幕根（写了文字词），**挡不住"构图级"字幕根（⑨ 类）**——那是画面内容的诱导，必须改构图，不能靠加句子。

---

## 一、否定根（最高危 · FAIL 级）

| 禁写 | H3 会怎么做 | 改成 |
|---|---|---|
| 不要越轴 / 禁止越轴 | 丢掉"不要"，画出轴线 | 段首正向不变式 |
| 没有眼泪 | 丢掉"没有"，给眼泪 | `her eyes are dry, her face still` |
| 不看她 | 丢掉"不"，给"看她" | `her eyes stay on the window` |
| 不要出现手机 | 丢掉"不要"，给你一部手机 | 只写出场物：`a teacup, a folded letter` |
| `no zoom` / `without moving` / `never smiles` | 丢掉否定词，去找动词 | `he holds still` / `her mouth stays flat` |
| `nothing on the desk` | 丢掉 nothing | `the desk is bare wood` |

**总原则**：**只写"存在的"。要表达"没有 X"，就写"有什么"来占满那个位置。**

---

## 二、元描述根（FAIL 级）

| 禁写（出现在镜行正文里） | 原因 |
|---|---|
| 轴线 / 180度 / 越轴 / 轴线锁定 | 会被画成一条线 |
| 构图 / 取景 / 画幅 / 景别（作为叙述词） | 抽象，模型无从落笔 |
| 焦平面 / 景深 / 焦外 / 光位 / 色温 / 镜头质感 | 摄影说明书，会被当画面内容 |
| 分镜 / 镜号 / 镜头切至 / 转场 | 工作流词，非画面 |
| 为了表现… / 用来突出… / 意图是… | 意图不是画面 |

> 景别与机位角度**写在镜行头里是合法的**；写在正文里就是污染。

**换法**：把"想达到的效果"翻译成"看得见的结果"——浅景深突出她 → 镜行头写 `close-up`，正文写 `the bookshelf behind her blurs into flat brown`。

---

## 三、抽象评价根（WARN 级 · 毁质感）

| 类 | 词根 | H3 的默认落法 | 改成 |
|---|---|---|---|
| 质感 | 电影感 / 高级感 / 唯美 / 氛围感 / 质感 | 套一个通用滤镜 | 写出可见要素：光从哪来、什么颜色、有什么在动 |
| 气场 | 气势 / 气场 / 压迫感 / 威严 / 阴险 / 城府 | 皱眉+阴影+眯眼（刻板脸） | `he sits, everyone else stands` |
| 情绪 | 悲伤 / 绝望 / 孤独 / 宿命 / 压抑 / 暧昧 | 夸张表情 | 生理证据（见 §四） |
| 判断 | 显然是 / 看得出 / 似乎 / 大概 | 无视觉 | 删 |

**唯一有效的换算**：**抽象词 → 谁在什么位置 / 谁做了什么 / 光落在哪 / 什么东西在动。**

---

## 四、心理与不可见动作根（WARN 级 · 最容易变成表情包）

| 禁写 | 改成（生理证据） |
|---|---|
| 她很紧张 | `her breathing turns shallow, her thumb presses into her index finger` |
| 他犹豫了 | `his hand stops halfway to the cup, then pulls back` |
| 她心里一沉 | `her shoulders drop a centimetre, her chin lowers` |
| 他强压怒火 | `his jaw shifts once, his nostrils widen, he exhales through the nose` |
| 她回忆起往事 | `her eyes lose focus on the letter, her thumb stops on the fold` |
| 他试图开口 | `his mouth opens, no sound, he closes it` |

**换算公式**：**心理词 → 三个以下的身体部位的具体变化。**
呼吸、喉结、下颌、鼻翼、眼睑、指尖、肩线、重心——这八个部位能表达 90% 的情绪。

---

## 五、比喻与程度根（WARN 级 · 喻体会被画出来）

| 禁写 | 原因 | 改成 |
|---|---|---|
| 像被抽走灵魂 / 如坠冰窟 / 宛如石像 | 喻体被画出来 | `she stands without moving, her arms loose at her sides` / `her hands go white at the knuckles` |
| 仿佛时间静止 | 可能给你定格 | `no one in the room moves; the lamp flame stands straight` |
| 非常慢 / 猛地 / 微微 | 程度空转 | `twelve centimetres in three seconds` / `in one motion` / `a centimetre` |

**英文同源陷阱**：`as if` / `like a` / `seems to` / `appears to` —— 全部删掉，改直陈。

---

## 六、声音词混进画面段（FAIL 级）

| 禁写（在镜行正文里） | H3 会怎么做 |
|---|---|
| 声音 / 响声 / 传来 / 回荡 / 响起 | 诱发人物张嘴、或凭空加字幕/音效字 |
| `a sound of…` / `is heard` / `echoes` | 同上 |

**规则**：声音只进 `overall_soundscape`，画面段只写**声源动作**：
- ❌ `外面传来雨声` → ✅ 画面 `water runs down the window glass`；声音 `rain on roof tiles, steady`
- ❌ `门响了` → ✅ 画面 `the door swings inward`；声音 `a hinge creaks once`

---

## 七、光效词叠在反光物上（WARN 级）

| 禁写 | 改成 |
|---|---|
| 玉牌闪着光 / 光斑落在镯子上 | 只写材质本色+位置朝向：`the jade pendant, pale green, turned toward the window` |
| 刀锋寒光一闪 | `the blade edge catches a thin white line of daylight` |

要让"闪"，就写**谁转动了它、朝向哪里**，不写"光"这个词。

---

## 八、群体与不定指（WARN 级）

| 禁写 | 改成 |
|---|---|
| 众人 / 大家 / 人群 / 有人 / 某人 | 数量+位置+状态：`three servants in grey stand along the wall, still` |
| `someone` / `people` / `a crowd` | 同上；或让它**不入画** |

**具名上限**：一段里外观被描述的角色 ≤3 人；第 4 人起只给"数量+位置+状态"。全景逐个点名在场 `<Subject N>`（SKILL.md §一.1m ③）。

---

## 九、文字载体共镜根（★ v1.6.66 新增 · 构图级字幕诱导 · 实测 FAIL 级）

**原理**：手机/纸张/招牌/电视/黑板这类**可承载文字的物体**一旦与说话人**同框且在说话窗口内**，H3 会把 `<d>` 台词**路由到该物体表面渲染成字幕/文字**——即使全稿零字幕字样、抑制句齐全也拦不住（抑制句是措辞层，这是构图层诱导）。

**实测案例**（《异乡除夕》段3）：主角举亮屏旧手机正对镜头说"妈，我在这儿挺好的"→ 画面底部烧出字幕；同片段1（亮屏但无对白）、段2（有对白无亮屏）均干净。唯一结构性差异 = **亮屏 + 对白 + 说话窗口同框**。

| 场景 | 风险 | 处方 |
|---|---|---|
| 说话人举着亮屏手机/平板说话（视频通话构图） | **极高**——台词被画上屏幕或烧成底部字幕 | 对白窗口把屏幕**请出画面**：`he has just set the phone face-down on the table, its glow fading at the frame edge`；先拍看屏镜（无对白），切正脸镜说台词 |
| 说话镜头背景有电视/招牌/黑板/纸条 | 高 | 说话窗口内让载体**熄屏/背对/虚化出焦点**，或挪到对白结束后的镜头 |
| 屏幕转开但仍在手里发光 | 中——仍是画面内发光载体 | 不彻底；与"请出画面"**二选一，不可叠加**（会写出自相矛盾的细节） |
| 看手机/读信但**不开口**的镜头 | 低 | 可以保留亮屏；若段内其后有台词，用时间窗隔开或下一镜再说话 |

**铁律一句话**：**说话窗口的画面里只留人脸和背景；任何可承载文字的物体，要么提前一镜展示，要么等台词说完再入画。**

---

## 十、改写九公式（背下来就够用）

| # | 公式 | 例 |
|---|---|---|
| 1 | **否定 → 正向占位** | 不要抬头 → `his head stays down` |
| 2 | **心理 → 生理** | 她很紧张 → `her breathing turns shallow` |
| 3 | **抽象 → 物理证据** | 他很威严 → `he sits, everyone else stands` |
| 4 | **比喻 → 直陈** | 如坠冰窟 → `her knuckles go white` |
| 5 | **程度 → 量词** | 非常慢 → `twelve centimetres in three seconds` |
| 6 | **声音 → 声源** | 传来哭声 → 画面写声源动作，声音进 soundscape |
| 7 | **群体 → 计数** | 众人哗然 → `three people turn their heads at once` |
| 8 | **元描述 → 可见结果** | 用浅景深 → 镜行头 `close-up` + 正文 `the shelf behind her blurs into flat brown` |
| 9 | **被动 → 主动** | 她被推倒 → `he shoves her shoulder, she falls back onto the chair` |

---

## 十一、清洗流程（六遍，顺序不能换）

```
第 1 遍 · 删否定：所有 不/没/无/未/别/勿/避免/禁止 + no/not/never/without/avoid
第 2 遍 · 删元描述：轴线/构图/景别/焦平面/景深/分镜/镜号/为了表现
第 3 遍 · 换抽象：情绪/气场/氛围/质感/判断词 → 物理证据
第 4 遍 · 心理转生理：想/觉得/意识/犹豫/压抑 → 八个部位的具体变化
第 5 遍 · 拆比喻与程度：像/如/仿佛/非常/微微 → 直陈 + 量词
第 6 遍 · 清文字载体：说话窗口内的亮屏手机/纸张/招牌/电视 → 请出画面或挪出对白窗口（§九）
```

每遍过完，把稿子当"陌生人能不能照着画出来"读一次。**画不出来的句子，就是污染；会替模型"展示文字"的物体，就是字幕温床。**

---

## 十二、可搜索黑名单（直接 Ctrl+F 用）

**中文**
```
不要 禁止 避免 切勿 勿 别 无需 不准 不许
没有 无 未 非 否
轴线 180度 越轴 构图 景别 机位 焦平面 景深 焦外 光位 色温 分镜 镜号 画幅
电影感 高级感 唯美 氛围 质感 张力 气场 气势 压迫感 宿命 孤独 压抑 暧昧
情绪 内心 心理 回忆 往事 心如死灰 阴险 城府 深沉 沧桑
想 觉得 意识到 明白 回忆起 犹豫 挣扎 不甘 假装 故作 克制 试图 尝试
像 如 似 仿佛 宛如 犹如
非常 极其 十分 格外 略显 微微 略微 突然 猛地 渐渐 缓缓
声音 响声 传来 回荡 响起
光斑 受光 照耀 亮起 闪烁 反光 映出
众人 大家 人群 有人 某人 远处的人
```

**英文**
```
no not never without avoid lack none nothing nobody
axis line frame (作名词时) composition framing depth of field focal plane
cinematic high-end atmospheric vibe tension aura presence
as if like a seems appears
very extremely slightly somewhat suddenly slowly (作程度副词时)
a sound of is heard echoes
someone people a crowd
```

> `slowly` 在**运镜**里合法（`slowly pushes in`），在**动作**里是程度空转。
> 屏幕词（`screen / display / glowing phone`）不是禁词——**对白窗口外的看屏镜合法**；但对白窗口内与说话人同框即触发 §九，改构图而不是删词。

---

## 十三、自检（每段必过）

- [ ] 正文分号后**没有一个**镜头/摄影术语
- [ ] 正文**没有一个**否定词（`no/not/never/without` 全清）
- [ ] 正文**没有一个**"像/如/仿佛/as if"
- [ ] 心理动词全部换成了身体部位动作
- [ ] 声音词全部在 `overall_soundscape`，画面只有声源动作
- [ ] 反光道具没有"光"字
- [ ] 群体都有数量
- [ ] **每个含 `<d>` 台词的 [Shot]，画面里没有亮屏/纸张/招牌等文字载体（§九）**
- [ ] 每个形容词都能回答"镜头里看到的是什么"
