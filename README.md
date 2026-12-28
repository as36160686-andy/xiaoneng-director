# xiaoneng_Director 导演台（V9.0）

一个 ComfyUI 自定义节点包：把参考视频、配对原声、固定 Guide、独立图片 / 音频集中到一条可编辑时间线上，驱动 MiniMax H3 生成从单镜到任意长度的分段视频，并支持**选段运行 + 缓存拼接**、音画同步、逐段进度与低清预览。

- 当前版本：**0.10.4（V9.0）**，发布日期 2026-12-21，完整变更见 [CHANGELOG.md](CHANGELOG.md)。
- 配套 skill：[xiaoneng-duanju v1.6.59](https://github.com/as36160686-andy/xiaoneng-duanju) — 从剧本产出八提示词与 `.mmxpack.zip` 导演包，导入本导演台即可生成。
- 项目定位：xiaoneng_Director 是独立的 ComfyUI 自定义节点包，重点在选段运行语义、音画同步、时间线分段管理、按槽素材合并与拖拽排序、运行可观测性。

[简体中文](README_CN.md) · [English](README_EN.md)

---

## 快速上手（新用户指南）

**三个前提（本仓库不包含，需自备）：**

| # | 需要什么 | 从哪来 | 放到哪 |
|---|----------|--------|--------|
| 1 | 含原生 MiniMax H3 节点的新版 ComfyUI（Python 3.10+） | [ComfyUI 官方下载页](https://www.comfy.org/download) | 机器上任意位置 |
| 2 | H3 Ref2VA 底模 + Qwen3-VL 文本编码器 + 视频 VAE + 音频 VAE | 按 [ComfyUI 官方 H3 教程](https://docs.comfy.org/tutorials/video/minimax/minimax-h3) 下载 | 分别放入 `models/diffusion_models/`、`models/text_encoders/`、`models/vae/` |
| 3 | NVIDIA 显卡 | — | 显存紧张时给 ComfyUI 加 `--lowvram` 启动 |

**三步开始：**

1. 克隆进 custom_nodes 并重启 ComfyUI：

   ```bash
   cd ComfyUI/custom_nodes
   git clone https://github.com/as36160686-andy/xiaoneng-director.git
   ```

2. 把随包工作流 `example_workflows/0.MiniMax H3导演台.json` 拖进 ComfyUI（或搜索 `MiniMax H3` 自建）。
3. 拖入参考图 / 视频 / 音频 → 设定 GEN 区间 → 运行。详见下方[基本使用](#基本使用)。

**一键启动（可选）**：双击 `launcher/启动小能导演台.vbs`。启动器在 ComfyUI 目录树内时自动向上寻找 `.venv` / `python_embeded`，零配置；单独放在别处时，把 `launcher/config.example.json` 复制为 `config.json` 填写 `comfy_root` 与 `python_exe`（见 [launcher/README.md](launcher/README.md)）。

**可选增强（缺失均自动降级，不阻断任何功能）：**

| 文件 | 放置位置 | 作用 |
|------|----------|------|
| `taeh3.safetensors`（约 22.7MB） | `models/vae_approx/` | 高清实时监看（缺失时降级为色块预览） |
| H3 latent upscaler | `models/latent_upscale_models/` | 两阶段二采（高清阶段） |
| Tela 运行时库 | `tela_runtime/director/tela.dll` | 加速（见下文 Tela 节） |
| 复制 `skills/xiaoneng-duanju/` 到 `~/.dsh/skills/` | — | DSH Agent 一键生成（见下文「随包技能」） |

---

## 最近改动（v0.9.4 → v0.10.0，2026-12-21）

- **刷新页面**（原「新建项目」）：顶部工具栏「⟳ 刷新页面」一键清空当前视频页面的时间线、素材、提示词与分段缓存（不影响已保存的全局项目，带防误触确认）。
- **全局项目管理**：导演台标题后新增「新建项目 / 保存项目 / 打开项目」，项目目录选定后所有模块保存路径跟随（`images/` `audio/` `video/`），保存/打开时全量快照各模块状态与素材，打开时自动清空现有资源再恢复。
- **故事看板模块**：导演台第一位模块，自动挂载 xiaoneng-duanju 生成的故事看板（无需先打开导演台），隐藏 H3Image 资产图并重排序号，Moss/Qwen/音色提示词一键导出到图像/音频生成的预设提示词区。
- **节点精简与改名**：`MiniMax H3 素材规划台` 更名为 **MiniMax H3 导演台**；删除无人连接的「提示词序号」输入与「素材规划」输出，现在只保留一个 **分段规划（Segment Plan）** 输出直连有限分段采样（slot 0）。旧工作流里的「导入预设」僵尸槽位也已清理。
- **生成阶段进度**：低清视频监看区新增「生成阶段进度」面板，依次显示①模型加载 ②低清采样（N/6 步）③高清采样（N/2 步）④VAE 解码，当前阶段圆点闪烁、完成打勾；步数为采样器真实广播，WebSocket 异常绝不影响成片。面板已靠左与文字对齐，并去掉了「当前没有可预览的视频」提示文字和「播放预览」按钮。
- **时间线交互**：段落块文字精简为「第 N 段 · 拖动块身排序」；运行时下方分段时间与提示词的对应段落按钮同步闪烁；导出方式与全选分段靠左相邻；支持顶部工具栏「在选中段前插入」。
- **段间引导**：单段引导帧数支持 `1/5/22/39/56` 五档，控件已中文化为「引导帧数」「开启/关闭全局引导」，与 `xiaoneng-duanju` skill 导包契约对齐。
- **配套 skill**：`xiaoneng-duanju` 升至 v1.6.67，同步五档引导帧与导演包四字段契约。
- 工作流：正式改名为 `0.MiniMax H3导演台.json`（仓库唯一示例，分段提示词完整），已同步到新节点定义；旧 `导演台V9.0.json`、`3.导演台V9.0.json` 已从仓库移除。
- **项目描述统一**：正文与 About 描述统一为 xiaoneng_Director，不再出现外部来源项目信息；致谢章节按原样保留。

> 后端节点定义与采样器改动需**重启 ComfyUI** 生效；纯前端调整硬刷新界面即可。完整逐项说明见 [CHANGELOG.md](CHANGELOG.md)。

---

## 本机实测配置与分辨率 / 时长参考

以下数据来自作者本机实测环境，供同类 8GB 显存机器参考；不同显卡、驱动或驻留进程会有差异。

- **显卡**：NVIDIA RTX 4070 Laptop GPU，8GB 显存
- **系统内存**：64GB RAM
- **软件**：ComfyUI + 本插件 + MiniMax H3；两阶段高 / 低分辨率为 2 + 6 步
- **关键设置**：高分辨率分块（`highres_tiling`）关闭；段间显存清理按需切换档位（`auto` / `off` / `light` / `full`）

显存预算可近似为 **面积(MP) × 单段视频时长(s) ≈ 8**（面积 = 宽 × 高 ÷ 1e6）。超出这个乘积，二采阶段容易卡死或点停止迟迟无响应。下表为作者本机实测的干净状态数据（尺寸均为 32 的倍数，无显存抖动）：

| 分辨率 (MP) | 实测尺寸 (16:9) | 理论上限 | 建议安全值 | 实测视频时长 | 生成耗时 |
| --- | --- | --- | --- | --- | --- |
| 0.5 | 960×544 | 16s | 13–14s | 14.38s | 249s |
| 0.6 | 1056×608 | 13s | 11s | 12.25s | 258s |
| 0.7 | 1152×640 | 11s | 9–10s | 10.83s | 273s |
| 0.8 | 1216×672 | 10s | 8s | 9.42s | 275s |
| 0.9 | 1280×736 | 9s | 7s | 8.71s | 299s |

五组的「面积 × 视频时长」落在 7.5–8.2，与预算常数吻合；生成耗时随分辨率单调递增（249→299s）。表中时长为**单段**视频时长，理论上限为临界值、建议值约为其 85%，适合作为起步档。测试时请保持干净状态（重启后起步、清理档位设为 `full`），否则显存抖动会让耗时翻倍、数据失真。

需要更长成片时，建议用导演台把时长拆成多段（例如 3×5s、每段约 0.9MP），而不是降低分辨率硬扛；每段独立采样后拼接，同样总时长下清晰度更高、也更稳。

---

## 它做什么

- **一条时间线覆盖多种任务**：文生视频、图生视频、音频参考生成、参考视频编辑、角色替换、动作迁移、数字人口型、多段长视频——用同一个「全能导演台」工作流，无需重连采样链。
- **有限分段直接续接**：把目标时长切成连续的段，一次 ComfyUI 执行内逐段采样完成后拼接。段间直接延续 AV latent 尾帧，配合 Drift-Control 动态前缀掩码与 Soft AV 音频过渡，去掉重叠区后合成，避免 RGB 反复解码编码导致的模糊与接缝。
- **长视频数字人**：独立音频可设为「锁定原声」，源波形在时间线切片后经原生 AV mask/sigma 路径注入，口型由音频驱动，成片音轨保持上传录音不变。
- **两阶段渐进分辨率**：75% 低分辨率 + 25% 高分辨率，后期段同时携带低分辨率尾帧与高分辨率上下文，避免反复缩放的质量损失。运行时已内置，无需另装 `comfyui-SelfLift`。
- **Tela 加速**：采样链路原生支持 Tela 引擎，工作流零改动即可加速单阶段与两阶段采样；缺少运行时或检测到不支持的选项时自动回退到原生 ComfyUI。
- **引擎联动加速栈**：TeaCache / SageAttention / BlockSparseAttention 已由插件内部编排。选择「引擎 = ComfyUI」时自动注入并加速原生路径；选择「引擎 = Tela / 自动」时不注入，确保 Tela 资格检查通过。Tela 与 SelfLift 二采可同时开启，互不冲突。
- **二采可随时停止 + 高分辨率显存保护**：两阶段高分辨率阶段在每一次去噪调用最前面都检查「停止」标志（包装模型 `model_function_wrapper`，保留 TeaCache 等已有包装），并在采样前主动预加载高分辨率模型、重置 DynamicVRAM 水位。解决 1280×736 等大分辨率下高分辨率第一步卡在 DynamicVRAM 首次初始化、点停止无响应的问题。两项默认开启，可用环境变量 `H3_SELFLIFT_INTERRUPT_WRAPPER=0` / `H3_SELFLIFT_PRELOAD_HIGH=0` 关闭。注意：若模型链接了 TeaCache 等注入 `model_function_wrapper` 的节点，Tela 会被禁用并回退到原生 ComfyUI（这是 Tela 的安全策略，非故障）。
- **段间显存清理档位开关**：两个有限分段采样器节点均有「段间显存清理」下拉：`auto`（默认，跟随环境变量 `H3_SEGMENT_CLEANUP`，缺省 light）/ `off` / `light`（gc + 清缓存 + 重置 aimdo 水位）/ `full`（再卸载所有模型，显存最省、每段多耗几秒）。在子图节点里即可切换，无需改环境变量重启。8GB 显卡在大分辨率二采阶段卡死时可切到 `full` 试试；高分辨率分块（`highres_tiling`）默认关闭、不受此项影响。

---

## V9.0 重点改造

这一版围绕「选段运行」重新梳理了 xiaoneng_Director 的 `segments` 决策语义，并补齐音画同步与运行可观测性。

### 1. 选段运行 = xiaoneng_Director `segments` 决策架构

勾选段重新采样；未勾选段按以下优先级填充，**绝不强制重采样未勾选段**：

1. 当前分辨率匹配的精确段缓存；
2. stale 缓存（只要没换源视频可用）；
3. 源视频透传（仅 v2v / r2v，gen 类不透传）；
4. 都没有则**跳过该段，不让整轮失败**（构图式插件在构图阶段就不为该段建节点，剩余段按参与位置 `compose_index` 首尾相接）。

工具栏新增**清理缓存**按钮，点击后先统计段缓存文件数与体积并弹确认，确认后清理顶层 `*.pt`（保留 `_polluted_backup_*` 等备份目录）并重置内存索引。还有「全选」复选框：勾选则全部重采样，取消则全部走缓存填充，部分选中显示半选态。

### 2. 音频不再丢失、长视频不再音画漂移

- 缓存段的音轨其实藏在 AV latent（NestedTensor 的 video+audio）里，新增 `MiniMaxH3SegmentAudioRestore`：从每段的 AV latent 解出真实音频，重采样统一到 44.1 kHz、单声道转立体声，再按本段贡献的画面帧数 `round(out_frames/24*sr)` pad/trim，用与画面相同的重叠头裁切方式对齐。无音轨时才静音回退。
- 主循环所有段（新采样 + 缓存填充）统一走该节点；finalize 不再二次裁音频头，逐段 join 的 `AudioTrimTail` 已移除。无跳段时保留整片 `OutputTrim` 最终对齐。

### 3. 逐段进度与低清生成预览

- 新增 `MiniMaxH3SegmentProgress`（执行链内透传节点）：采样前 / 缓存填充后上报，控制台打印 `[H3生成进度] 正在生成第 N/M 段`，并通过 WebSocket `minimax_h3_timeline_progress` 广播。时间线上当前生成段的 `GEN N` 徽章亮起闪烁，进度条推进，整轮结束自动熄灭。
- 新增 `MiniMaxH3SegmentPreviewPush`：每段 VAEDecode 之后抽 ≤16 帧、缩到 ≤768px，编码为循环 animated WebP（质量 92）广播 `minimax_h3_timeline_preview`，复用「低清视频监看」面板逐段显示刚生成的画面，整轮结束切回源视频预览。预览失败不影响成片。
- **采样中实时监看**：两阶段采样的低分辨率阶段（本工作流为前 6 步）会从当前 `x0` 解码画面推到「低清视频监看」，不必等整段解码完成。清晰度优先级：把官方 `taeh3.safetensors`（madebyollin 时序 TAEHV，约 22.7MB，SHA256 `4fd022bf…863d4c13`）放到 `models/vae_approx/` 即可走真正的 TAE 解码、画面清晰；无该模型时自动回退到 Latent2RGB 色块预览（仅示意）。二采节点通过 `live_preview_segment/_total/_every` 三个可选输入接线，`live_preview_segment=0` 时不推送。
- **预览开关与开销控制**：两个分段采样器节点（`MiniMax H3 Finite Segment Sampler` / 低内存版）末尾新增 **低清实时预览**（默认开）与 **预览间隔(步)**（默认 2）两个输入。关闭开关后采样器完全跳过 TAE 解码 + WebP 编码 + 推送，开销归零；默认每 2 步推一张（前 6 步共 3 张），视觉几乎无感但预览开销减半。需要逐帧监看时把间隔设为 1，追求最快生成速度时直接关掉开关。

> 实现要点：本插件是构图式 `GraphBuilder` + `enable_expand`，进度与预览必须串在**执行期的节点链**里；在构图函数里上报只会在点队列瞬间一次性打完。

### 4. 分段素材按槽合并

分段图片 / 音频箱现在是真实的生成输入，按 xiaoneng_Director 的按槽合并语义（`director.plan.merge_indexed_refs`）合并：分段箱按拖拽顺序覆盖独立素材池的同槽位，其余槽保留独立素材，`<Picture N>` / `<Audio N>` 对未覆盖项保持稳定；空箱不改变任何行为（兼容老工作流）。失效 id 跳过；`audioMode=locked` 的锁定原声槽不参与覆盖，避免分段音频挤掉锁定音轨导致跨段音轨断裂。前端标签计数用同一套按槽合并逻辑镜像。

### 5. 导演包导入

导入 `.mmxpack.zip` 时按包内 `output.continuityOverlapFrames` 设置段间引导重叠（缺省 39 帧，对齐到 H3 合法帧窗口），并尊重每段的 `continuityFromPrev` 布尔——只有标记 `true` 的段才应用引导，解决「所有段都有引导」的问题。分辨率（宽 / 高）随包同步到时间线。段间引导帧数在配套 skill 的看板上可选 1 / 22 / 39 帧。

---

## 主要节点

| 节点 | 作用 |
| --- | --- |
| **Xiaoneng Director** | 可编辑参考媒体时间线（主 UI）。 |
| **MiniMax H3 Director** | 编辑素材与 segment 时间窗，只输出一个 `Segment Plan` 连接有限分段采样。 |
| **MiniMax H3 Plan Encoder** | 把 plan 编码为采样所需结构（原生 Loop 工作流可显式放入循环体）。 |
| **MiniMax H3 Finite Segment Sampler** | 有限分段主采样：构图展开、段续接、掩码、缓存填充、拼接。 |
| **MiniMax H3 Low-Memory Segment Video Sampler** | 低内存版本：逐段解码→编码到临时视频→释放，最后拼接为 `VIDEO` 直连 `SaveVideo`。 |
| **MiniMax H3 native-loop 节点组** | Initialize / Select / Prepare / Accumulate / Finish，供 ComfyUI `Start Loop / End Loop` 自由编排。 |
| **MiniMax H3 Load LoRA** | 加载 H3 LoRA，`auto`/`branch`/`fold`/`ref` 模式，可串联，自动 Tela 透传 + ComfyUI 回退。 |
| **MiniMax H3 Two-Stage Sampler** | 内置 SelfLift 两阶段渐进分辨率采样。 |
| **导演包导入 / 导出** | 规划台工具栏按钮，打包/恢复时间线编排、逐段提示词、引导帧与引用素材。 |

内部节点（缓存读写、音频恢复 / 填充、显存清理、进度、预览、输出裁剪等）随主节点自动接入，不需要手动连线。

---

## 工作流示例

`example_workflows/` 下提供一个工作流：

- **0.MiniMax H3导演台**（`0.MiniMax H3导演台.json`）——本仓库唯一的导演台工作流：以 MiniMax H3 Timeline Planner 为入口，串联 H3 采样子图与 XB_VRAM_Cleanup 显存清理，最终由 XB_SaveVideo 输出，导入 ComfyUI 后即可运行。

---

## 安装

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/as36160686-andy/xiaoneng-director.git
```

重启 ComfyUI 后搜索 `MiniMax H3`。

- 两阶段运行时已内置，**不要**另行安装 `comfyui-SelfLift`；两阶段采样仍需在 `ComfyUI/models/latent_upscale_models/` 放置兼容的 H3 latent upscaler 权重。
- Tela 加速需要运行时库：Windows x64 预编译包与 Linux 源码构建说明见 [tela](https://github.com/sfumato-ai/tela) 官方发布页；大二进制不入库，放到 `tela_runtime/director/tela.dll` 后重启。用 `TELA_VRAM_BUDGET` 限制显存，`TIMELINE_DIRECTOR_DISABLE_TELA=1` 强制原生采样做对比。
- 源码 UI 为英文，简体中文通过 ComfyUI 官方本地化系统提供，切换语言后需重启或刷新前端。

**要求**：支持原生 MiniMax H3 节点的新版 ComfyUI（用 Guide 时还需 `MiniMaxH3AddGuide`）；MiniMax H3 Ref2VA 模型 + CLIP + 视频 VAE + 音频 VAE；Python 3.10+；用于低清预览代理的 `imageio-ffmpeg`。无额外 pip 依赖（PyAV / Pillow / NumPy / PyTorch / torchaudio / aiohttp / imageio-ffmpeg 由兼容的 ComfyUI 提供）；清晰的高清实时监看需可选放置 `models/vae_approx/taeh3.safetensors`（约 22.7MB，缺失时自动降级为 Latent2RGB 色块预览）。

### 随包技能 xiaoneng-duanju（可选）

仓库自带短剧创作技能 `skills/xiaoneng-duanju/`（MIT 许可，v1.6.64）：剧本/小说 → 八产物提示词包（故事梗概、剧本、分镜脚本、三套资产图提示词、音色参考、H3 Ref2VA 视频提示词），最终交付单文件离线 HTML 看板——正是本插件 Agent API 的上游创作层（`director_agent_api.py` 的前置锁提问与看板协议按名引用它）。安装：把该目录复制到 `~/.dsh/skills/`，或设环境变量 `XIAONENG_DUANJU_SKILL` 指向它；不用 DSH 的用户也可直接阅读其中规则投喂任意 LLM。仓库内副本为发布快照，版本号见 `SKILL.md` frontmatter。

---

## 基本使用

1. 设置 `width`、`height`、`generation_seconds`。
2. 用工具栏或直接拖入添加视频 / 图片 / 音频。
3. 移动、裁切或切分视频片段，把青色 GEN 区间放到要生成的区间。
4. 为每段视频指定用途：`Fixed Guide`（按生成帧位置锁定重叠）、`Editable Reference`（作为 `<Video N>` 不硬锁原主体）、`Boundary Only`（只锁首尾重叠帧）。
5. 按需要开关配对原声；用「选段运行」只重采样勾选段，其余走缓存。
6. 核对底部引用标签后运行。

视频按与 GEN 区间的交集从左到右编号；独立图片 / 音频按可见箱顺序编号，拖拽排序会立即更新 H3 顺序。

**选段运行提示**：本插件以完整时间线为拼接目标。若未勾选段没有当前分辨率的缓存，该段会被跳过（成片可能短于完整时间线），不会中断整轮。想得到完整时间线，先全选跑一次建立全部段缓存，之后再选段运行即可快速拼接。生成日志会打印当前段号，时间线 `GEN N` 同步高亮。

---

## 分段续写与无限长视频

按重叠段生成长视频：把上一段的收尾镜作为下一段开场 Guide，重叠区写成下一段的 `Shot 1` 再展开新内容，拼接时去掉后段重复的 Guide 区间。完整流程见 [中文 Agent 指南](docs/AGENT_LONG_VIDEO_GUIDE_CN.md)。

有限分段直接续接把上一段采样得到的 AV latent 尾帧直接带入下一段开场，避免 RGB 解码 / 重编码往返；Drift-Control 常开、无用户档位选择器。请求的重叠帧会向下对齐到 H3 合法时间网格（如 24→22、48→39），同一实际值驱动 latent 续接、解码裁切与拼接。掩码同时适配对齐后重叠区的视频 token 数与采样器的 sigma 调度（含 4 步 / 8 步加速）；音频续接时最后 8 个 audio-latent tick 用半余弦 Soft AV 掩码释放到新生成声音。所有段使用采样节点上显示的同一个 seed。

Drift-Control AV 改编自 [ComfyUI-MiniMaxH3-Contex-Loop](https://github.com/ethanfel/ComfyUI-MiniMaxH3-Contex-Loop)（GPL-3.0），仍属实验特性，适用于同镜长链对比。

---

## 测试

`tests/` 下含 8 个 Node 守护测试与若干 smoke 脚本，覆盖选段决策、缓存填充、音频帧对齐、进度 / 预览上报、分段素材按槽合并、素材槽位分配与窗口逻辑：

```bash
cd tests && for f in *.test.mjs; do node "$f" || break; done
```

---

## English

The full English version of this README is maintained in [README_EN.md](README_EN.md) (English is the source language of the plugin's in-app UI; Simplified Chinese is also provided through ComfyUI's official localization system). The companion skill is [xiaoneng-duanju](https://github.com/as36160686-andy/xiaoneng-duanju). See the Acknowledgements section below for credits.

---

## 致谢

- [@Songssx](https://github.com/Songssx) — ComfyUI-MiniMaxH3-TimelineDirector 啦啦啦的小黄瓜
- [@AIMixer](https://github.com/AIMixer) — ComfyUI_MiniMaxH3_Director AI搅拌手
- [@wjluoxiao](https://github.com/wjluoxiao) — XB_ToolBox 机智罗_LX

## 许可证

[GPL-3.0](LICENSE)
