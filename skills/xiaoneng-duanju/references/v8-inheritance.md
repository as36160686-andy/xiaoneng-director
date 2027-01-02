# V8 继承内容索引（历史归档）

> ⚠️ **现行底座已升级为 V9**：本 skill 的规则底座现继承 `manju-laoli-skill` V9.0.0（<https://github.com/lixiaoxiao9888-create/manju-laoli-skill>），现行权威索引见 `references/v9-inheritance.md`。本文件仅留作沿革查阅，其「五步」等旧口径已被七产物管线与 V9 适配口径取代。

本文件记录旧版底座 `v8-manju-laoli`（V8.2.0-SLIM）的继承路径；**产出管线**为「资产图直接参考生视频」七产物（00 故事梗概 → 剧本 → 分镜脚本 → 资产图提示词提示词 → 音色参考提示词 → H3 V8 Ref2VA 视频提示词 → 单文件 HTML 工作台），无分镜图环节。文件不重复搬运，需要时按下列路径读取 V8 原文。

## 一、从 V8 继承什么

| 能力 | V8 原文路径（相对 `C:/Users/36160/.workbuddy/skills/v8-manju-laoli/`） | 在本 skill 的用途 |
|---|---|---|
| 立项锁系统 | `short-drama-director/SKILL.md`（锁系统章节） | 开工九项锁的定义、台账格式、`check_locks.py` |
| 锁台账检查 | 本 skill `scripts/check_locks.py`（v1.6.11 内置精简版，源自 `short-drama-director/scripts/check_locks.py`） | 九项锁 src=user + 凭证 + 时间戳机检，`validate.py` 交付首门；V8 原脚本在 `v8-manju-laoli` 目录，本管线不依赖它 | |
| 剧本六阶段 | `sd-script-engine/SKILL.md` + `references/` | P1 编剧链、五席圆桌、台词拟人化 |
| 台词诊断/语速 | `short-drama-director/references/dialogue-doctor-7d.md`、`dialogue-speed-check.md`、`duration-and-pacing-law.md` | 台词字数与时长账（本管线 4.5s/镜） |
| 画风库 | `short-drama-director/references/style-bible/`（8 份：director-param-library / director-style-catalog-74 / style-lock-protocol 等） | 画风锁 I 的候选卡；本管线默认写实风格，用户另选时查库 |
| 角色四视图 | `sd-asset-engine/references/character-portrait-templates.md`（「角色四格纯图板」） | 角色资产图四视图格式（本 skill `prompt-formats.md` 有精简版） |
| 场景母版 | `short-drama-director/references/asset-spatial-ledger.md`（场景只出母版口径） | 场景只出一张 45° 等轴测母版 |
| 镜头语言 | `sd-storyboard-engine/references/short-drama-camera-system.md`、`camera-specs-15rules.md`（V8 总控 references 下） | 逐镜 camera 字段的景别/机位/运镜词库 |
| 表演/微表情 | `short-drama-director/references/facs-emotion-recipes.md`、`facs-micro-expression.md`、`wenxi-micro-expression.md` | 逐镜表演五元组的情绪/表情/眼神设计 |
| 连续性/声音 | `sd-qc-engine/references/`（连续性、声音设计、BGM Cue Sheet） | 场景声景 `SCENE_SOUND` 与末帧承接 |
| 质量门脚本 | `short-drama-director/scripts/`（check_locks / audit_contract / check_asset_blocks 等） | 规则层机检（I2VA 稿不走 gate_check 的 Seedance 模型锁） |

## 二、与 V8 的三处关键差异

1. **产出管线不同**：V8 是 T2VA/T2V 七段式投喂稿（`<Subject N>=@名` 定义行、正文零人名）；本 skill 是 V8 Ref2VA 逐镜稿（资产图作参考图、六段式、逐镜 4.5s、正文中文+英文占位符）。二者不可混用。本 skill 早期沿用 V8 的 `<Subject N>=@名` 资产图号契约，v1.6.8 曾改为段内槽位契约；v1.6.19 起回到**全局资产号契约**——`<Subject N>/<Picture N>` 用图1..图30 的全局号、跨镜一致，导演台公共池挂 30 张、执行前压缩到 H3 的 ≤9 张位置编号，导演包导入即挂好资产；v1.6.20 参考音频对称——`<audio N>` 的 N=音色资产号+1 全局号、跨镜一致，公共池音频槽 30、执行前压缩到 H3 的 ≤3 段 `<Audio 1..j>`，导演包随包挂好音频。段结构与字数仍按"每镜一条"收敛。
2. **模型锁固定**：V8 的 A 锁二选一（Seedance 2.5/2.0）；本管线锁定 MiniMax H3 V8 Ref2VA，`gate_check.py` 的 Seedance 模型锁不适用。
3. **校验器口径**：本 skill 用自己的 `scripts/validate.py` 做五步格式对账（六段齐全 / 时长≤5 / `<Subject N>` 与 `(Sx)` 对齐 / 台词逐字 / 口型锁 / 五视图 / 禁用字段 / HTML 同步）。不走 V8 `validate_prompt.py` 的 H 系列 WARN 标准。

## 三、锁台账格式（沿用 V8）

```markdown
<!-- LOCK-LEDGER -->
- [LOCK] SRC = 改编某某小说 [src=user, 原文="改编", ts=...]
- [LOCK] MODEL = MiniMax H3 V8 Ref2VA [src=user, ...]
- [LOCK] ASPECT = 16:9 [src=user, ...]
- [LOCK] DELIVERY = HTML工作台 [src=user, ...]
- [LOCK] SEAM = 末帧定格承接 [src=user, ...]
- [LOCK] CHAR_BOARD = 四视图 [src=user, ...]
- [LOCK] SCENE = 母版一张 [src=user, ...]
- [LOCK] STYLE = 真实写实 [src=user, ...]
- [LOCK] CONFIRM = 自动续跑 [src=user, ...]
<!-- /LOCK-LEDGER -->
```

九项全部 `src=user`、带用户凭证原文与时间戳，禁止 AI 代填。
