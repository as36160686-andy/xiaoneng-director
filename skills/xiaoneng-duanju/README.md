# 小能短剧 · xiaoneng-duanju

[English](README_EN.md)

把小说 / 剧本改编成可直接投喂 **MiniMax H3 V8 Ref2VA** 的短剧提示词包，交付一个可双击打开的**单文件离线 HTML 工作台**，并可一键导出能直接导入 ComfyUI 导演台的 `.mmxpack.zip`。

> **配套导演台：V9.0（插件版本 0.9.0）** — https://github.com/as36160686-andy/ComfyUI-MiniMaxH3-TimelineDirector
>
> 本 skill 产出的导演包与 V9.0 对齐：公共素材池、段间引导、分辨率档位、分段素材槽均按导演台 V9.0 的语义生成。导入后资产图与参考音频随包挂好，无需逐镜上传。

**当前版本 v1.6.63**（2026-12-20）：参考 forest-laoli-h3 补三大能力——导演前置可拍性思考、词根清洗纪律、废片诊改与卡死排查（均为写作/归因纪律，不改八产物与看板结构）。完整版本要点见文末与 `CHANGELOG.md`。

---

## 工作流程图

```mermaid
flowchart TD
    A[输入：剧本 / 小说原文] --> B[立项锁逐项弹卡<br/>九项锁 src=user + 勾选凭证 + 时间戳]
    B --> C[导演风格选择门<br/>点名 / 三候选 / 写实默认]
    C --> D[开场钩子选择门<br/>旁白 / 入戏 / 无钩子]
    D --> E["唯一真相源 _构建/data.py<br/>SYNOPSIS 七要素 + 镜头表 + 资产表 + LOOK_PHASE"]
    E --> F[perf_data.py 逐镜表演]
    E --> G[build.py 生成八产物]
    F --> G
    G --> H["单文件离线 HTML 工作台<br/>t0..t7 八标签 / 深浅主题 / 一键复制"]
    G --> I[director_pack.py 导出 .mmxpack.zip]
    H --> J[validate.py 确定性质量门<br/>EXIT=0 才可交付]
    I --> J
    J --> K[导入 ComfyUI 导演台 V9.0]
    K --> L[公共池自动挂好资产图与参考音频 → 生成视频]
```

---

## 它解决什么问题

| 痛点 | 本 skill 的做法 |
| --- | --- |
| 改编时剧情跑偏、忘了创作初衷 | `00 故事梗概` 写死 `SYNOPSIS` 七要素作为全剧锚点，后续所有产物不得偏离 |
| 短剧开头留不住人 | 开场钩子按剧本内容三选一：画外旁白 / 剧中人物入戏 / 无钩子；旁白非必选 |
| 资产图生成后还要做分镜图，耗时且没用 | **取消分镜图环节**，资产图直接作 H3 参考图 |
| H3 逐镜粘贴、逐镜设时长 | 看板一键导出导演包，导入后全片提示词 / 时长 / 帧数 / 素材槽一次成形 |
| 段间引导带来尾帧叠加、声音错乱 | 只对「同场景连续且合并不掉」的段开首帧锚定引导；换人 / 换场 / 首镜关引导 |
| 同场景同人物被拆成多镜、切镜生硬 | 同场景连续镜合并成不超过分辨率档上限（0.9→8s/0.8→9s/0.7→10s/0.6→12s/0.5→14s）的多 shot 段，未合并的同人物同场景段开 39 帧引导 |
| 角色受伤后旧特征仍在、换装后仍是初始衣着 | `LOOK_PHASE` 按镜号阶段切换参考图，不靠文字复述外观 |
| 多人镜口型错乱 | `<Subject N>（SN）` 点名说话人、双人镜锁另一人闭口、台词逐字进 `<d>` 块 |

---

## 八产物管线（顺序不可跳步）

| 步 | 产物 | 说明 |
| --- | --- | --- |
| 00 | `00_故事梗概.md` | `SYNOPSIS` 七要素：一句话梗概 / 创作初衷 / 主题 / 分集结构 / 人物弧光 / 开场钩子 / 改编铁律 |
| 01 | `01_剧本.md` | 原著台词逐字保留；`HOOK_MODE` 三选一 |
| 02 | `02_分镜脚本.md` | 先镜头后分镜、每段 4–分辨率档上限（生成前选 0.5–0.9MP 定档，见 SKILL.md 1a）；单镜 ≤26 字 / 合并段 ≤60 字；含逐镜导演阐述 |
| 03 | `03_资产图提示词_MOSS-Image.md` | MOSS-Image：长自然语言五决策 |
| 04 | `04_资产图提示词_H3Image.md` | MiniMax H3 Image：整图描述 + 逐元素位置 + 排除清单 |
| 05 | `05_资产图提示词_QwenImage21.md` | Qwen Image 2.1：画种定调 + 五段式 + 风格标签行 |
| 06 | `06_音色参考提示词.md` | Qwen3-TTS VoiceDesign 格式 |
| 07 | `07_H3视频提示词.md` + `逐镜投喂/*.txt` | MiniMax H3 V8 Ref2VA 六段式投喂原文 |

三套资产图提示词共享同一份 `OBS_CHAR / OBS_SCENE / OBS_PROP` 外观事实，只在组织与措辞上区分，不产生互相矛盾的长相。

---

## 离线 HTML 工作台

`00_新管线工作台.html`：八标签固定顺序 `t0 故事梗概 → t1 剧本 → t2 分镜 → t3 Moss资产图 → t4 H3Image资产图 → t5 Qwen资产图 → t6 音色 → t7 H3 投喂原文`，默认打开 `t0`。标题与标签栏固定、只内容区滚动；每条提示词一键复制；深浅主题切换写入 `localStorage`，首屏无闪烁。无外链 CSS/JS，`file://` 直接可用，格式已锁定、校验器有硬门。

---

## 一键导出导演包

看板头部有三个下拉：**画面比例**（8 档）、**分辨率**（H3 官方 16:9 全 14 档，默认 0.5MP = 960×544）、**段间引导帧数**（1 / 22 / 39 帧，默认 39 帧）。点「导出导演包」生成：

```text
{TITLE}_导演包.mmxpack.zip
├── pack.json
├── shared_params/shared_params.json
├── shared_params/PictureN.<ext>     # 资产图本体（导入后公共池直接挂好）
├── shared_params/AudioN.<ext>       # 参考音频本体（N = 音色资产号+1）
├── asset_groups/NN/group.json       # 提示词、时长、帧数、该镜素材槽、段级引导开关
└── timeline.json                    # 完整时间轴 + 全局引导参数
```

公共参数 `commonEnabled=true`，图 / 音频各 30 槽随包挂好；每镜只引用本镜用到的全局号（图 ≤9、音频 ≤3），导演台执行前自动压缩成 H3 位置编号。没找到的槽留空位。

**随包挂载素材**：把资产图按 `图1.png … 图N.png` 放进项目根 `资产图/`，参考音频按 `音频0_旁白.wav … 音频N_角色名.wav` 放进 `音频/`；也可在 `data.py` 用 `ASSET_IMAGE_DIR / VOICE_AUDIO_DIR` 指定。重新构建即写入 `shared_params/`。

**段间引导只作用于需要引导的段落**：帧数下拉改写的是全局 `output.continuityOverlapFrames`，段级 `continuityFromPrev` 布尔一律不动。导演台只对标记为 `true` 的段应用该帧数，换人 / 换场 / 首镜仍是 0 帧独立镜。创作期 `data.py` 的 `GUIDE_FRAMES` 与看板交付档位解耦。

---

## 核心规则速览

- **全局递增编号**：`<Subject N>` / `<Picture N>` / `(SN)` 的 N 是资产图全局号（全片一致、跨镜不重排）；`<audio N>` 的 N = 音色资产号+1。单镜图 ≤9 / 音频 ≤3。
- **资产零复述 / 声音零描述 / 场景陈设零复述**：视频正文只写「引用哪张图」、靠 `<audio N>` 调声音、只写空间关系与动态光变；静态外观与陈设交给参考图。
- **按剧情合并**：同集 / 同场景连续镜且合计 ≤分辨率档上限（0.9→8s…0.5→14s）、台词 ≤60 字 → 合并成一段多 shot（`[Shot k]` 按累计秒数切点，台词各归各的 `<d>`）。
- **段间引导**：同场景连续且合并不掉的段之间默认 39 帧（判定规则不变：同场景、人物连续分镜才开；换人 / 换场 / 首镜关）；音频 pin 源码关闭。
- **顺滑衔接**：同场景固定机位禁推拉（换场推拉 ≤15%）；相邻同人同场景在源头穿插开（能并则并 / 穿插换人换场 / 台词强绑定登记 `INTERLEAVE_EXEMPT` 豁免）。
- **跨镜连续性**：`LOOK_PHASE` 按镜号阶段切换角色受伤 / 换装 / 持物 / 站位对应的参考图。
- **导演风格**：内置 21 位导演风格镜片与情绪 / 打戏 / 类型片技巧库，只把参数转译成可执行描述注入提示词，风格名不进正文。
- **确定性质量门**：`validate.py` 首门是立项锁九项凭证门；其余覆盖台词逐字、口型锁、五视图、槽位对齐、合并 / 穿插 / 禁推拉 / 引导判定、三套资产图各自硬门、HTML 与导演包门。任一失败退出码非 0。

完整规则见 `SKILL.md`，硬门细节见 `scripts/validate.py`，H3 书写见 `references/h3-prompt-guide.md`。

---

## 快速开始

```bash
# 1. 安装：解压到 WorkBuddy 的 skill 目录
#    ~/.workbuddy/skills/xiaoneng-duanju/

# 2. 复制模板到项目构建目录，改 data.py / perf_data.py（单一真相源）
cp ~/.workbuddy/skills/xiaoneng-duanju/assets/project_template/*.py <项目>/_构建/
cd <项目>/_构建

# 3. 导演风格选择（可选）
python <skill目录>/scripts/select_director.py --script "<故事梗概>"

# 4. 生成全部产物 + 看板内嵌导演包
python build.py && python build_board.py

# 5. 交付前全量校验（退出码 0 才算完成）
python validate.py
```

在 WorkBuddy 中说「用 xiaoneng-duanju 做短剧」并贴入剧本即可走完整管线。所有产物**不要在 Markdown / txt 里手改**——改 `data.py` / `perf_data.py` 后整体重建。

拿到导演包后：在看板点「导出导演包」下载 zip → 导入 ComfyUI 导演台 V9.0 → 公共池资产自动挂好 → 按包内引导设置生成。

---

## 目录结构

```text
xiaoneng-duanju/
├── SKILL.md                       # 执行规则、立项锁、八产物管线、看板格式、铁律
├── scripts/
│   ├── select_director.py         # 21 位导演风格选择门
│   ├── build.py                   # 八产物 + 逐镜 txt 生成器
│   ├── build_board.py             # 八标签离线看板生成器
│   ├── director_pack.py           # .mmxpack.zip 生成器（档位单一真相源）
│   ├── shot_merge.py              # 严格合并 + 同场景去推拉
│   ├── check_locks.py             # 立项锁九项凭证机检
│   └── validate.py                # 全量确定性校验器
├── assets/project_template/       # 新项目数据模板
├── dist/                          # 版本分发包（含 md5 校验清单）
└── references/                    # 格式规范 / 风格库 / H3 指南 / 踩坑库
```

---

## 依赖与配套

| 环节 | 依赖 |
| --- | --- |
| 管线编排 | WorkBuddy + 本 skill（纯 Python 脚本，无 API key） |
| 资产图 | ComfyUI + Qwen Image 2.1 |
| 参考音频 | ComfyUI + Qwen3-TTS VoiceDesign |
| 视频生成 | **ComfyUI-MiniMaxH3-TimelineDirector V9.0**（MiniMax H3 V8 Ref2VA） |
| 帧网格 | 24 FPS，4–分辨率档上限（0.5–0.9MP 定档）按剧情动态，帧数对齐 `17k+5` |

---

## 版本要点

- **v1.6.63**（2026-12-20）：参考开源项目 forest-laoli-h3 补三大能力，全部按中文正文适配、不回退既有铁律：
  - `references/director-prethinking.md` — 导演前置可拍性思考（写剧本/分镜前的物理容器校验、动作可拍性转译、画幅排布、导演五步决策、舞台状态卡、自检三问）。
  - `references/word-root-cleaning.md` — 词根清洗纪律（H3 按词找画面；八类禁根 + 改写九公式 + 五遍清洗；口型/闭口/旁白/人数锚/字幕/时间窗等抑制句豁免）。
  - `references/diagnose.md` — 废片逆向诊改（D01–D50 码 + 卡死四维排查树 + 稿子病/渲染端责任田分流）。
  - 三套均为写作/归因纪律，非 validate 硬门，不改八产物格式与看板八标签锁定结构。
- **v1.6.62**：修复单 shot 段收势句位置错（台词殿后）+ 导演包分辨率校验写死 0.5 两处 latent bug（青狐剧 0.9MP 档重编暴露）。
- **v1.6.61**：分辨率联动分镜时长（0.9→8s … 0.5→14s）+ 先镜头后分镜、按剧情合并多 shot 段。
- **v1.6.60**：看板交付默认段间引导 39 帧（合法档 1/5/22/39/56）。
- **v1.6.59**（2026-12-19）：看板新增「段间引导帧数」下拉（1 / 22 / 39 帧，默认 39），只改全局 `continuityOverlapFrames`，段级 `continuityFromPrev` 不动；与创作期 `GUIDE_FRAMES` 解耦。配套导演台升到 V9.0。
- **v1.6.58**：H3 看板卡片头补「有效新增 / Guide 起点」元信息，与 6i 分段续写时间轴逐字对账。
- **v1.6.57**：新增分段续写提示词规范（`references/segment-continuation.md`）：四参数先行、Guide 尾镜逐项复现、剧情密度与 retention 音频枚举硬门。
- **v1.6.56**：空间站位与空镜合理性七条硬规则 + 七道机检门（空镜材质 / 单焦点 / 景别锁脸 / 视线 / 口型锁 / 站位承接 / 出入方向锚）。
- **v1.6.55**：同场景「人物↔空镜」切换也开段间引导，防空间漂移。
- 更早版本的详细沿革见 `SKILL.md` 与历史分发包；本文件只保留近期要点，避免说明堆砌。

MIT License.
