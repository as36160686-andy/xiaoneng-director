# V9 规则底座继承与 H3 适配索引

本 skill 的**规则底座**已由 `v8-manju-laoli`（V8.2.0-SLIM）升级为 **`manju-laoli-skill` V9.0.0**（<https://github.com/lixiaoxiao9888-create/manju-laoli-skill>，MIT），**产出管线不变**：「资产图直接参考生视频」七产物 + MiniMax H3 Ref2VA + 单文件离线 HTML 工作台（`{剧名}短剧看板`），看板格式锁定见 `SKILL.md` §3.1。

> **升级原则**：底座升级只升「规则、门禁、导演思考、检索与预算纪律」，**不回退本 skill 已裁定的七产物格式、H3 六段式、全局资产号、分辨率选择门（1a）、段间引导默认 39 帧（6d）、镜头优先合并（6e）与看板锁定结构**。V9 中与 Seedance 绑定、与 H3 Ref2VA 冲突的条目按本文件「适配边界」改写，不照搬。
> 历史 V8 索引见 `references/v8-inheritance.md`（归档）。

## 一、V9 相对 V8 的底座升级项

| # | V9 能力 | 权威来源（V9 仓库内） | 在本 skill 的落位 |
|---|---|---|---|
| 1 | **三组 8 项 + D 段缝 = 9 项必选锁**，锁凭证 `src=user` 机检断言（L1~L7，禁代填/禁回显/禁摘要当源头） | `short-drama-director/SKILL.md` §〇、`scripts/check_locks.py` | `SKILL.md` §一.1 + `scripts/check_locks.py` / `validate.py` 首门；九项锁的 H3 值见 §三 |
| 2 | **9 条烧钱 P0 硬红线**（代码级 `FAIL`，出稿前逐条过目） | `short-drama-director/SKILL.md` §「出稿前 9 条烧钱 P0 硬红线」、README | `SKILL.md` §一.1m；逐条 H3 适配口径见 §二 |
| 3 | **双前置导演思考门**（剧本前 D1~D5 戏核思考单 ≤150 字；分镜前 V1~V5 视听意图单 ≤200 字，只读继承 D1~D5，末尾落位核销） | `short-drama-director/SKILL.md` §「V9.0.0 双前置导演思考门」 | 与 `SKILL.md` §一.1j 导演前置可拍性思考门合流；写入 `SYNOPSIS` 与分镜脚本，**不进 H3 正文** |
| 4 | **动态精简指令编译**（开场锁齐备后编译 ≤6,000 字零分支本集执行指令，实时同步 9 条 P0 与单张影调卡） | `short-drama-director/scripts/compile_episode_brief.py` | 本 skill 以 `data.py` 单一真相源 + `build.py` 编译七产物承担等价职责；长剧集按阶段只加载 `references/` 当前所需切片 |
| 5 | **LLM Wiki 检索导航律**（根 `WIKI_INDEX.md` + `wiki_engine.py --query`，先精准召回 3~5 份原子词条，严禁首轮全量灌上下文） | `WIKI_INDEX.md`、`short-drama-director/scripts/wiki_engine.py` | 见 §五；需要 V9 细则时按 `short-drama-director/references/` 路径按需读取，禁止一次全量载入 55 份规则库 |
| 6 | **三防铁律 + 预算铁律**（开工建交付契约 checklist / 回权威源落字 / 交付契约核销；单批 ≤8,000 token、按结构切批、落盘即验、打断不重开） | `short-drama-director/SKILL.md` §「三防铁律」「预算铁律」 | `SKILL.md` §一.4 单一真相源 + §6 交付前总检；对应 `data.py` → `build.py`/`build_board.py` → `validate.py` 闭环 |
| 7 | **唯一权威归属表 + 4 条元规则**（同概念单一权威 / 挂载即生效 / 禁令必须配供给 / 断言只锁唯一权威常量） | `short-drama-director/SKILL.md` §一、§「现行规则域总览」 | 本文件 §六；本 skill 规则域冲突时按 §六裁决顺序 |
| 8 | **C1~C41 机检分组与 V9 核心工业法则**（法则 17 镜长由剧情倒推 / 法则 20·★ 节奏服务剧情 / 法则 22 禁令三改法 / 法则 23 首镜单主体锚定） | `short-drama-director/SKILL.md` §三、`references/master-handbook.md` | 可机检项按 §二与 §五吸收进 `validate.py`；文案纪律与 §一.1k 词根清洗合流 |
| 9 | **规则库 55 份 / 1 总控 + 10 子技能 / 四层纵深** | `short-drama-director/references/`、`sd-*-engine/` | 作为**按需查阅的外围参考库**，不替代本 skill 的七产物格式规范（`references/prompt-formats.md` 等） |

## 二、9 条烧钱 P0 硬红线 · H3 Ref2VA 适配表

9 条均为 V9 出稿前硬门禁；下表给出本管线的执行口径与边界。**「采用」= 已由 `SKILL.md` 铁律或 `scripts/validate.py` 覆盖/应覆盖；「适配」= 按 H3 契约改写；「不采用」= 与已锁定 H3/用户裁定冲突。**

| # | V9 码 | V9 原文红线 | 本管线 H3 适配口径 | 状态 |
|---|---|---|---|---|
| 1 | `C1b-SUBTITLE-BRACKET` | 禁字幕括号：台词写 `台词：@角色（语气）：“……”`，严禁外层套 `【】` | 本管线台词统一 `<d>[Chinese] …</d>`，外层禁套 `【】`；画面禁字句仅用「画面不显示任何文字、水印或乱码符号」（资产图末行 / 正文抑制句豁免区），不得写进台词包装 | 采用 |
| 2 | `C1b-HARDCUT-FREEZE` | 硬切禁定格/余量：D 锁①换机位硬切演满末帧直接切，禁写 `末 0.5s 稳停定格` | 本管线 D 锁为「尾帧定格承接 / 段间引导」：仅 `shot_guide(s)=true` 的承接段写末 0.5s 定格收势；**换场/换人硬切段、独立镜禁写 0.5s 稳停定格或接口余量** | 适配 |
| 3 | `C1b-WIDE-MISSING-CHR` | 全景全员点名：全景/大全景/远景逐个点名全部在场角色及方位，禁「众人/两翼/几人」 | 同口径：全景/远景/大远景镜须逐一点名在场 `<Subject N>` 并给画面方位，禁模糊群称（与 6h 空间站位、单人镜禁召唤虚设对象互补） | 采用 |
| 4 | `C86-FREEZERUN` | 打斗禁哑巴站桩：禁连续 ≥3 镜（≥6.0s）无攻防无台词 | 同口径：打斗段禁连续 ≥3 镜（≥6s）既无攻防动作又无 `<d>` 台词；同时受 1a 分辨率档单段时长上限约束 | 采用 |
| 5 | `C1b-COMBAT-SLOW` / `C1b-OPEN-EMPTY` | 文武双轨时钟：打斗起步 ~1.0s + 瞬击 0.2–0.5s；文戏 2.5–4.5s；开篇禁连切 ≥2 个空镜 | 武戏镜短促、文戏镜按剧情（4–分辨率档上限，见 1a/6e）；**开篇前 2 镜禁连切 ≥2 个纯空镜**，黄金钩子落在首镜 | 适配 |
| 6 | `C1b-DLG-MISMATCH` | 口播硬上限：>1.2s 镜头台词 ≤6.0 字/秒且活人口语 | 与既有「单镜 ≤22 字舒适 / 23–26 偏紧 / >26 必须拆镜」「合并镜 ≤60 字」取**更严者**；台词须口语，禁书面腔与怪词 | 采用 |
| 7 | `C24d-BAN-OVERLOAD` | 段 7 极简 4 项：只锁画面禁字幕/禁水印，音频禁 BGM/禁旁白；禁堆负面词 | 对应 §一.1k 词根清洗与 §四.5 禁用字段：禁项只留必需抑制句，禁止把影调负面词或「禁分身/禁变形」堆进正文（防止词根被画出来） | 采用 |
| 8 | `A2-OUTDOOR-219` | 室外 16:9 / 横屏大中型室内 21:9 | **不采用 21:9**：本管线 B 锁画幅为 16:9（默认）/ 9:16，场景资产图随 B 锁；仅吸收「室外大场景保完整天际线、禁顶部补马赛克」 | 不采用（口径继承） |
| 9 | `A4-LAYOUT` / `A6-ONE-PROP` | 角色四格 1×4 横排 / 道具默认 16:9 单体静物 | **不采用四格/八格**：本管线角色资产图锁定 16:9 横屏 5 View 左中右分区（§四.2），道具单张白底照且人物手中不持道具（v1.6.53）；吸收「道具单实例锁、跨镜不重置」 | 不采用（口径继承） |

## 三、V9 九项锁 ↔ 本管线九项锁对照

V9 开场锁 = **三组 8 项 + D 段缝（仅多段）= 9 项**，交付形态已取消前置锁；本管线在九项锁之外另设分辨率选择门（1a）与导演风格/钩子门（1b/1c），属创作期附加门，不占 V9 锁台账九项。

| 组 | V9 锁 | 本管线 `LOCK_LEDGER` 对应项与 H3 值 |
|---|---|---|
| 立项方向 | 发行市场与合规轨 | 并入 `SRC`（如「原创·国内精品」/「改编·海外发行」），逐项用户勾选 |
| 立项方向 | 〇·1 素材来源 | `SRC` = 原创 / 改编（需原著）/ 对标爆款 / 热点速成 |
| 成片规格 | A 模型版本 | `MODEL` = **MiniMax H3 Ref2VA**（V9 A 锁为 Seedance 2.6/2.5/2.0，本管线 H3 固定；不采用 Seedance 模型锁） |
| 成片规格 | B 画幅 | `ASPECT` = 16:9 横屏（默认）/ 9:16 竖屏；不开放 V9 的 21:9 |
| 成片规格 | D 段缝衔接（多段） | `SEAM` = 末 0.5 秒定格收势；段间引导默认 39 帧按 6d 判定，换人/换场/首镜独立 |
| 视觉预演 | 角色资产板式 | `CHAR_BOARD` = 16:9 横屏 5 View 左中右分区（全局锁定 5 张） |
| 视觉预演 | 场景图方案 | `SCENE` = 场景只出镜头视角空镜一张（平视、真实纵深透视、无人），直接作 H3 参考图 |
| 视觉预演 | 黑白素描故事板 | 本管线**取消分镜图环节**（用户裁定），不设此项；对应的导演预演由 1j + D1~D5/V1~V5 思考单承担 |
| 视觉预演 | I 画风锁 | `STYLE` = 真实写实风格（默认，21 位导演风格镜片按 1b 弹卡或自动匹配后转译，风格名不进正文） |
| 流程 | 确认策略（本管线附加） | `CONFIRM` = 自动续跑 / 逐批确认 |

九项全部 `src=user` + 用户凭证原文 `ev` + 时间戳 `ts`，禁止代填、禁止「按推荐走」跳过、禁止用阶段门停的「继续」充当锁确认、禁止用摘要当凭证。格式见 `SKILL.md` 与 `scripts/check_locks.py --format`。

## 四、V9 双前置导演思考门 · 本管线落位

与 `SKILL.md` §一.1j「导演前置可拍性思考门」合流，分两个时点执行，**均不进 H3 投喂正文**（与 1k 词根清洗、工程语言不外泄一致）：

1. **写 `SYNOPSIS` 之前：《导演戏核思考单 D1~D5》**（≤150 字）：`D1` 3 秒视觉钩子 / `D2` 权力与情绪翻转 / `D3` 去台词视觉点（1~2 处动作·道具·眼神直演）/ `D4` 空间动线与位移（拒绝站桩干聊）/ `D5` 断章留钩。`SYNOPSIS` 末尾附 1 行「D1~D5 落位核销」，缺一项退回补戏。
2. **写 `SHOTS` 之前：《分镜导演视听意图单 V1~V5》**（≤200 字，只读继承 D1~D5）：`V1` 叙事视角 POV（承 D2）/ `V2` 空间权力布局与轴线（承 D4，直传 `frame` 与 `SCENE_ANCHOR`）/ `V3` 核心镜头动机 Why（承 D1/D3）/ `V4` 动静与声音节奏 / `V5` 段缝衔接意图（承 D5 与 6d）。分镜脚本末尾附 1 行「V1~V5 落位映射」。
3. **P4 编译强继承 + 零污染隔离**：`build.py` 把 V1~V5 兑现为纯画面/动作/空间/声音描写，**剥离 D1~D5 / V1~V5 编号与元思考解释词**；`validate.py` 复核落位，防止「思考单写一套、提示词写另一套」。

## 五、V9 检索、机检与预算纪律 · 本管线落位

- **机检口径**：本 skill 仍走 `scripts/validate.py`（立项锁九项门 + 8 产物格式门 + V9 P0 适配门 + 分段续写门，见 `SKILL.md` §五）；**不走 V9 `validate_prompt.py` 的 C1~C41 Seedance 七段式门**（那是 Seedance 2.6/2.5/2.0 口径）。V9 C 系分组仅作语义风险参照：C16~C20（语义鲁棒性）、C17a~f（人物账与跨段站位）、C18a~p（首镜锚定与视线指派）、C19a~e（禁令污染与栏目纪律）、C20a~m（首镜单主体与具象化）、C27a~d（对话密度与开口）、C35~C40（穿帮防治与群像行为）。
- **按需检索（Wiki 导航律）**：开工只盯九项锁 + `SKILL.md` + 本索引；写 H3 正文才读 `references/h3-prompt-guide.md` / `word-root-cleaning.md`；多段续写才读 `references/segment-continuation.md`；废片诊改才读 `references/diagnose.md`。需要 V9 细则时按 V9 仓库 `short-drama-director/references/` 的**原子文件**精准查阅（如 `asset-spatial-ledger.md`、`blocking-direction.md`、`acting-direction.md`、`blooper-prevention-playbook.md`、`duration-and-pacing-law.md`、`style-bible/`），**严禁首轮全量灌入 55 份规则库**。
- **三防与预算**：`data.py` 单一真相源 = 交付契约；`build.py` / `build_board.py` 回权威源落字，禁止手改 md/HTML；`validate.py` 错误数 0 才可交付；长剧集按「集 > 场 > 段」结构切批，单批输出 ≤8,000 token，落盘即验、打断不重开，已完成的批次禁止重放。

## 六、唯一权威归属表与 4 条元规则（H3 适配版）

| 规则域 | 唯一权威（本管线） | 其余文件边界 |
|---|---|---|
| 立项锁与验收 | `SKILL.md` §一.1 + `scripts/check_locks.py` | 本文件 §三只做 V9 对照 |
| 七产物格式与看板 | `SKILL.md` §三/§3.1 + `references/prompt-formats.md` | V9 七段式/迷你工作台不覆盖 |
| H3 提示词书写 | `references/h3-prompt-guide.md` | V9 `model-adapters.md` §5 仅参照语义风险 |
| 分段续写 | `references/segment-continuation.md` | V9 `segment-splicing.md` 仅参照 D 锁思路 |
| 导演前置与词根清洗 | `references/director-prethinking.md` + `references/word-root-cleaning.md` | V9 D1~D5/V1~V5 与本文件 §四合流 |
| 废片诊改 | `references/diagnose.md` | V9 `blooper-prevention-playbook.md` 仅作归因补充 |
| 机检断言 | `scripts/validate.py` | 本文件 §二只定口径，不改脚本判据时不同步数值 |

**冲突裁决顺序**：① 本管线已裁定的用户铁律与 `SKILL.md` §3.1 看板锁定 → ② 本文件「适配边界」→ ③ V9 仓库唯一权威文件 → ④ 示例/演示产物。**示例永远不覆盖规则。**

**4 条元规则（V9 继承）**：
1. **同概念单一权威**：同一概念在包内出现 ≥2 处必须指定唯一权威，其余写指针。
2. **挂载即生效**：新增/修改规则必须同步落入 `SKILL.md` 执行规则或 `scripts/validate.py` 机检门；只写文件不挂载 = 不生效。
3. **禁令必须配供给**：把禁令整句删掉后执行者仍知道怎么做 → 边界加固型，可裸写；否则必须同时补正向方法/示例/量化标准。
4. **断言只锁唯一权威常量**：机检断言不得写死字面数字/字面串，改为引用单一真相源常量，避免真值变化后断言为错值背书。

## 七、版本锚点

- 底座参考：**manju-laoli-skill V9.0.0**（2026-12-22），<https://github.com/lixiaoxiao9888-create/manju-laoli-skill>（MIT），主分支 `main`；核心文件 `short-drama-director/SKILL.md`、`short-drama-director/README.md`、`README.md`、`WIKI_INDEX.md`。
- 本 skill 产出管线版本：xiaoneng-duanju v1.7.1（七产物 + MiniMax H3 Ref2VA + 英文唯一投喂 + 六标签中英并排 HTML 工作台）；规则底座为 V9。
