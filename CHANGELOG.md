# Changelog

All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This project is released under GPL-3.0.

## [Unreleased]

## [0.44.30] - 2027-01-02

### Fixed

- **生成的成片实时进插帧放大「素材视频」栏（用户报：视频生成完成后素材加载区没有新片）**：成片归类只在切模块/手动刷新/打开项目时由 `refreshResults` 按 `/history` 来源补挂，生成完成的当场不进栏；独立工作台（iframe）生成的成片写进 localStorage 后本页也从不重读。现补两条实时通路：① 视频生成模块 `runGeneration` 完成时对成片立即 `pushSourceVideo`（进素材栏并从生成结果摘除，批次记录改用其返回的新产物，避免成片被误记为 0 个结果）；② 视频生成页监听 `storage` 事件，独立工作台跨上下文写入 `xnd.gen.sourceVideos.v1` / `xnd.gen.finalVideos.v1` 时实时并入本页素材列表并重绘。
- **README_CN 残留两处 `tela_handoff.patch` 死链**（补丁文件已在 v0.44.28 随仓库精简移除）：自行编译说明改为指向上游发布页，并注明大二进制不入库、缺兼容运行时库时自动回退 ComfyUI 原生采样。

### Added

- **vendor_nodes 内置节点源码随仓库分发（可移植性收尾）**：moss 生图（spectrum_moss）、Krea 图像编辑、Qwen3-TTS、RIFE 插帧放大（frame_interpolation）、视频合并/切片（xb_toolbox）、IndexTTS2 音色克隆（easy_indextts2，含随包资源 `bst.t7`）共 232 个源文件入库，RIFE 插帧权重 `rife49.pth`（20MB，未超 GitHub 单文件 100MB 上限）亦强制入库——`git clone` 安装即为完整功能、无需联网补权重；RIFE 权重缺失时仍保留经 `load_file_from_github_release` 首次使用自动下载的兜底。同步清理 6 个 `.ipynb_checkpoints` 冗余文件。

## [0.44.29] - 2027-01-02

### Changed

- **H3 英文唯一投喂，中文对照仅作参考**：故事看板升级为六标签、`t5 H3 中英对照（左英 · 右中）` 同页逐段并排（skill v1.7.1 直出 `D.H3_EN`，导出与导演包只读取左栏英文）；`js/director_storyboard.js` 同步支持六标签并排新看板（读 `.card.h3-en`）、七标签英文看板（读 `t6`）与旧八标签看板（读 `t8`），一律只导出英文；删除旧六标签纯中文看板导出时的「中文回退/后期编译」路径与 `t8` 空标签注入，缺英文投喂时抛出 `当前故事看板缺少由 xiaoneng-duanju skill 直接生成的英文投喂版，请用该技能重新生成故事看板`；`nodeHost`/`customizeOldBoard` 不再改写旧看板提示词。
- **段间承接指令按提示词语言注入**：`minimax_h3_finite_segments.py` 的 `_inject_continuity_instruction` 按提示词（剔除 `<d>` 后）中文字符数选择中文或英文注入，避免英文 H3 提示词里混入中文指令造成词根冲突。
- **配套 skill `skills/xiaoneng-duanju` 升至 v1.7.1**：`scripts/build.py` 输出 05 中文对照（质检用）+ 06 英文投喂（`H3_EN` 直出逐字导出），`build_board.py` 输出六标签 t0..t5、t5 左英右中并排并只导出英文；`validate.py` 新增 `check_h3_en` 硬门（英文六段齐全、06 与看板英文逐字同步、`<d>` 台词与中文版逐字一致、`<d>` 外零汉字、禁后期编译/骨架），README/SKILL/版本对齐；同步词根清洗第⑨类、D26b、i2va 首帧/尾帧跨语言规则。

### Added

- **H3 参考素材按引用精简**：`minimax_h3_timeline_director.py` 的 `_prune_unreferenced_reference_assets` 只编码最终提示词实际引用的 `<Picture N>` / `<audio N>`，未被引用的图片与独立音频不再进入编码器（锁定原声轨始终保留）；编码与占位符本地化使用同一精简后时间线，避免序号漂移与串脸/串声；新增 `tests/h3_reference_pruning.test.py`。
- **剪辑转场延迟**：`director_edit_api.py` / `js/director_edit.js` 转场条目支持 `{name,d,delay}`，`delay` 秒内前段画面定格（`tpad clone`）并保持静音（`apad`）后再转场，前端同步时间轴/导出；兼容旧字符串与 `{name,d}` 格式。
- **电影滤镜预设**：新增港风、邵氏、王家卫、老胶片、青橙、黑白、赛博、日系清新、西部、悬疑、梦境滤镜（前端预设与后端 ffmpeg `eq/colorbalance/colorchannelmixer/vignette` 表达式一一对应）。
- **自动字幕 VAD 回退**：Silero VAD 将非静音音频（RMS > 0.005）整段过滤为 0 条字幕时自动关闭 VAD 重试一次，避免「自动字幕不可用」；仅在用户传入 API 配置时做语言不一致自动重译，默认本地 Whisper 路径不再误触发外部调用。
- **模板 H3 段长对齐**：`js/director_generation.js` 模板时长按 `5 + 17×n` 帧对齐，与后端 `_aligned_h3_length` 一致；同镜内叠加的闭口/静默/定格结构锁去重。

### Fixed

- **转场延迟时间轴**：`director_edit_api.py` 输出时间轴/导出中，转场延迟将前段结束时间与后续累计时间正确计入；`js/director_edit.js` 轨道与预览同步延迟。
- **无台词段人声参考误驱动（乱说话）**：无 `<d>` 台词的段不声明/不编码参考音频；说话人显式音色绑定并紧贴 `<d>`；`_h3_hygiene` 与 JS 兼容层保留 `（人声 …）` 绑定，不被当裸名括注剥离。
- **烧录字幕词根**：中英并排英文直出消除中文工程词根混排；保留的兼容层仅对旧中文看板做规则规范化并剥离否定词根，不删除说话人/闭口/定格锁。

## [0.44.28] - 2027-01-02

### Removed

- **精简仓库，移除与当前功能无关的部分**（功能零变化，插件仍由 ComfyUI 正常加载）：
  - `launcher/` 整目录——一键启动器（含 PyInstaller 便携版产物）已弃用，用户直接用 ComfyUI 加载插件；`tests/smoke_standalone.py` 对启动器的检查本就有缺失自动跳过逻辑，不受影响。
  - `CHANGELOG_4FIX.md`、`CHANGELOG_ENGINE_6FIX.md`——2026-12-21 的历史修复说明散页，内容早已并入主 `CHANGELOG.md`。
  - `tela_handoff.patch`——Tela 加速补丁的中间产物，代码已全部合入 `tela_handoff.py`。
  - 三份 README 同步移除「一键启动」段落；`.gitignore` 移除已无意义的 launcher 构建产物条目（保留 `vendor_nodes/`，该包是磁盘上存在、不随源码发布的第三方节点）。

## [0.44.27] - 2027-01-02

### Changed

- **H3 英文投喂改为 xiaoneng-duanju skill 生成时直出，导演台与引擎彻底移除后期编译**：skill 在写故事/分镜时直接撰写 `D.H3_EN` 六段英文正文（`<d>` 台词逐字保中文、全局占位符与 05 中文对照一致），`build.py` 逐字生成 `06_H3英文投喂.md` 与看板 `#t6`，缺 `H3_EN` 即报错/FAIL，不留英文骨架。故事看板移除 `ensureEnglishPrompts` / `strictEnglishFallback` 与 `/xiaoneng-director/h3/compile-en` 调用，H3 导出一律逐字读取英文投喂 tab（新七标签 `#t6`、旧八标签 `#t8`）的 `<pre>` 原文，中文对照 tab 仅留质检；若英文投喂版缺失或为空，报错提示「当前故事看板缺少由 xiaoneng-duanju skill 直接生成的英文投喂版，请用该技能重新生成故事看板」。引擎 `_encode_timeline_plan` 不再调用 `compile_h3_prompt_en`，`h3_prompt_compiler.py` 与 `/xiaoneng-director/h3/compile-en` 路由已删除，只保留 `_localize_prompt_references` 的全局号→本段槽位映射；遇到旧看板中文正文仅告警提示重生成。

### Added

- **生成结果卡片只认「导入素材」按钮**：点卡片任意位置不再静默导入导演台素材库，缩略图悬停提示同步改为引导点右下角「导入素材」；避免误触把尚未挑选的结果混进参考槽。
- **导演台视频生成·左侧素材栏单选/全选/批量删除**：图片与音频素材卡新增独立复选框（音频选择集与图片、分段选择互不影响），标题栏新增「全选」（部分选中时显示半选态）、「删除选中 (n)」，无选中时禁用。删除仅移除当前栏，且只物理删除未被另一列表（生成结果/素材视频）引用的文件；选中集合按素材 id 维护，素材被 x 删除或清空后自动从选中集合收敛。
- **H3 投喂原文导出到视频生成保持全局占位符编号**：故事看板「H3 投喂原文」导出、导演包导入与手传素材现在都带 `globalIndex`（投喂原文的全局资产图号/音频号），导出时不再把 `<Picture 3>`/`<audio 2>` 改写成段内 `<Picture 1>`/`<audio 1>`；提示词文本与投喂原文逐字同号（含素材池按全局号去重排序、@ 菜单与左侧素材库标签同号显示）。运行时由后端 `_localize_prompt_references` 在编码前按 `globalIndex` 把全局号映射到本段实际编码引用槽位（图片/音频各自独立坐标，沿用插入序、上限与锁定音频跳过规则），H3 实际参考不偏移。
- **中文提示词参考（v0.45.3，台词不改英文；已被本版「直出英文」取代）**：该版曾由引擎 `h3_prompt_compiler.py` 后期编译为英文并在故事看板「06 H3 投喂原文」新增可折叠「中文提示词参考」，视频生成页每段不展示中文对照、不写 `promptZh`、`<d>` 内台词保留中文原话；现改为 xiaoneng-duanju skill 生成故事时直接撰写英文正文（见本版 Changed），中文对照保留作质检，后期编译器与路由已移除。

### Fixed

- **standalone 完成日志分支顺序（完成时间/总耗时缺失）**：`xndStageApply` 此前把「finish 载荷（带 `stage` 字段的收尾事件）」拦进运行中分支，`done` 分支永远等不到、完成时间与总耗时无法回填；改为 `if (d.phase === "done" || d.phase === "finish" || d.stage === "done")` 先判完成，finish 载荷直接落完成态。
- **段3 烧字幕根治（异乡除夕 S03 实测）**：xiaoneng-duanju skill 落地词根清洗**第⑨类「文字载体共镜根」**（说话窗口内亮屏手机/纸张/招牌与说话人同框，台词被路由成烧字幕；抑制句拦不住、必须改构图）与诊改 **D26b 构图级烧字幕码**（`references/word-root-cleaning.md` / `references/diagnose.md`，v1.6.66→v1.7.0）；本段按 D26b 处方改第三镜翻拍构图——对白窗口只留人脸+背景，文字载体提前一镜展示。同步内置 skill 副本到 v1.7.0（七产物 + H3_EN 直出 + director-prethinking.md）。
- **生成日志不再停在旧状态/显示半截残片（「只生成 1/3 段、没有生成时间」根因）**：standalone 工作台日志此前只订阅 `minimax_h3_timeline_progress` WebSocket——页面没开着或 WS 断链时日志永远不更新，而 localStorage 持久化又会把上次被中断运行（如整夜关机杀死的任务）的半截日志恢复成永久显示，且「阶段耗时」要等下一个阶段事件才倒填、被杀死的运行永远等不到。现改由 `/xiaoneng-director/stage-events` 轮询单一通道驱动（开屏按事件环重放最近历史、按载荷 ts 精确还原每阶段耗时与总耗时，此后每 2 秒按单调 seq 拉差量补漏；断档 >90 秒自动分轮）；事件环里所有日志相关载荷本就带 `seq`+`ts` 入环，纯前端修改，刷新页面即生效。
- **段槽按数组下标覆盖导致人物/音色错位（异乡除夕 S03 林远变母亲的根因）**：`_merge_indexed_segment_assets` 改为按资产的全局号（`globalIndex`，或手传素材文件名 `图N`/`音频N`，音频号 N→`<audio N+1>`）落到同号库槽，不再用段槽数组位置覆盖库前几槽。此前 S03 段槽只有 `[图3 宿舍]`，按位置覆盖了库槽 0，把 `图1 林远` 从 `<Picture 1>` 抹掉，却保留 `图2 母亲` 与延续的母亲声线，于是林远段被画成母亲说话。
- **悬空 `<audio N>` 与中文工程词根烧录字幕**：`_localize_prompt_references` 不再把无映射的 `<Picture N>`/`<audio N>` 原样留在提示词里，改为剥除并写警告；`_create_timeline_plan` 对无 `<d>` 台词的段不编码独立参考音频（无台词段挂人声参考会被 H3 语音分支念出样本内容）。导出侧做词根级清洗，删除「人声时段/其余时间画面安静/严格对口型/声音仅驱动口型/本段没有台词/口型锁定/仅作为声音参考/不复制原声音内容」等中文指令，只保留 `<Subject N>`、`<Picture N>`、`<audio N>` 与 `<d>` 结构并保留全局占位符原号；换音色段自动关闭 `continuityFromPrev`/`guideFrames`。asset-slots 端点失败时不再静默留空槽，改为按本地池全局号重建并显式报错提示缺资产。
- **H3 乱说话根治三连（异乡除夕案例复盘）**：① 无台词段不再声明任何参考音频——`build.py` 按「本段有台词」条件输出角色定义行的 `参考音频 <audio N>`、summary 的声音关系句与 retention 的音频枚举；含人声的参考音频是 H3 语音分支的激活源，无 `<d>` 段挂上人声参考会被当成待发声内容（异乡除夕 E1-S01 无台词却声明 `<audio 2>` 实证）。`validate.py` 音频相关门同步按段内是否真有台词（含多 shot 任一 shot 有台词）放宽。② 说话人显式绑定音色并紧贴 `<d>`：`_speech_of` 三分支（旁白/角色/无资产发声体）改为「`<Subject N>（人声 <audio N+1>）开口说话，对口型：<d>…`」，`(SN)` 码剥除后 H3 只能靠「`<d>` 前最后提到的主体」猜说话人，倾听者/道具排最后时台词会派错人；多 shot 段尾注插入时把锚点从原位挪到尾注之后，保证永远紧贴 `<d>`。`validate.py` 新增旁白/说话人锚点绑定硬门；正文音频占位符探针剔除合法 `人声 <audio N>` 绑定后再查残留。③ `_h3_hygiene` 与 JS 兼容层的裸名括注剥除加负向先行豁免 `（人声 …）`，显式音色绑定不会被当裸名括注剥掉。
- **H3 烧录字幕词根二次清洗**：「台词时段 」改「人声时段 」（build.py 两处 + JS 旧看板兼容替换）、「台词仅驱动口型，画面保持纯摄影影像」改「声音仅驱动口型…」——「台词」词根紧贴 `<d>` 实测仍会诱导 H3 把台词画成烧录字幕，「人声/声音」是纯音频域词根无视觉画面歧义。`validate.py` 白名单收录新句并保留旧句兼容（旧看板导出仍可过门）。
- **导演包导入 refAudios 为单对象时引用整段丢失**：部分导演包把 `refAudios`/`refs` 写成 `{"index": 1}` 而非数组（异乡除夕包实证）——`timeline_pack.py` 直接 for 迭代 dict 得到字符串键、`isinstance dict` 判 False，音频/图片引用被静默丢弃、段素材槽全空。新增 `_ref_list` 归一化（dict→[dict]）；同时修复 `add_image/add_audio` 的 `if global_index:` 把全局号 0 丢掉的问题（改 `is not None`）。
- **导入导演包后「一键导入」仍可把新生成素材挂入视频生成分段**：原先只在分段素材槽为空时才能挂入，导入导演包后段槽已带参考图/参考音，生成的图像/音频只进素材库不落分段。现改为按看板顺序把生成结果追加挂入对应分段的素材槽（同 id 已在槽内不重复，超上限/无对应分段的如实计入状态提示），导演包原有参考素材保留不动。
- **生成结果删除不再「只删结果」——整链路同步**：被删除的生成结果写入持久化隐藏集合（`xnd.gen.hiddenResults.v1`），同时从一键生成批次记录 `batchResults` 移除并清掉「已导入」映射；此后刷新/重新拉取结果与页面重载都不会复活，一键导入（含残留旧批次记录）与直接导入一律跳过已删除项并给出「已跳过已删除」提示；同名文件重新生成后可作为新结果再次导入。Windows 下文件被已展示的预览短暂占用（WinError 32）时，等结果卡片摘除后短延时重试 4 次，尽量完成物理删除；即使物理删除失败，结果与链路仍保持已删除状态。
- **视频生成成片只进插帧放大的「素材视频」，不再串入「生成结果」**：按 `/history` 的产出节点来源区分项目 `video/` 目录中的视频（导演台节点 `MiniMaxH3TimelinePlanner`/`MiniMaxH3TimelineDirector`/`MiniMaxH3DirectorSaveVideo` → 成片；`xiaoneng_FrameInterpUpscale` → 插帧放大产物），并持久化来源登记 `xnd.gen.finalVideos.v1` / `xnd.gen.enhanceOutputs.v1`（随项目快照保存、随项目清空重置）；成片轮询只认导演台成片节点输出，扫盘兜底 `/minimax_h3_timeline/latest_video` 支持 `exclude`/`prefer` 过滤，插帧放大产物不再被回灌成素材视频；删除素材视频时同步清掉成片登记，刷新不会复活。
- **整时间线分段计划补上「无台词段剥参考音频」防护（v0.45.3）**：原先仅在选中单段导出时剥除无 `<d>` 台词段的独立人声参考，整时间线 `_plan_for_segment` 漏检；现抽出 `_omit_silent_segment_ref_audio` 并在两条路径统一调用，保留 `audioMode:"locked"` 轨道，避免无台词段被样本语音激活乱说话。

## [0.44.26] - 2026-12-31

### Fixed

- **点导演台右上角 X 不再关闭/刷新页面**：`CloseClickGuard` 低级鼠标钩子命中窗口关闭按钮区域后吃掉这次点击并弹出询问框。修正了 DPI 坐标量纲错配（低级钩子 `pt` 恒为物理像素，而本进程 DPI 无感知时 `GetWindowRect` 为虚拟化逻辑坐标、`DwmGetWindowAttribute` 外框已为物理像素）：判定点与可见外框统一折算为物理像素比较，`WindowFromPoint` 仍按本进程 DPI 清单传入对应坐标，并兼容感知/无感知两种清单。
- **询问框第二次弹出时创建失败导致误退出**：原先每次都 `RegisterClassW` 同一个类名（第二次报 1410 被忽略，沿用上一次的窗口过程闭包，状态已返回）；且 `CreateWindowExW` 失败时 `ask_close_choice` 返回 `False`，被当成「彻底关闭」直接 `shutdown_all()` 杀引擎退出。现每次弹框用唯一类名注册并常驻窗口过程回调；创建/注册失败一律返回 `None`（取消，页面保持打开）。`_director_windows()` 按类名前缀排除所有询问框窗口。
- **询问框从后台线程弹出可能被其他窗口挡住**：创建后临时置顶（`HWND_TOPMOST`）+ 抢前台 + 置焦点到「是」，随后恢复 `HWND_NOTOPMOST`；正文条目间加空行、高度加大，避免行距挤在一起。
- 实测：X 点击 → 钩子拦截（窗口不关不重载、询问框弹出并到前台）→ 询问框 X/Esc 取消保留页面；再 X →「是（最小化到托盘）」→ 驻留托盘 → 托盘双击重开（不再弹框）；再 X →「否（彻底关闭）」→ 引擎停止、启动器退出。

## [0.44.25] - 2026-12-31

### Fixed

- **托盘双击重开失效的根因修复（线程消息队列错配）**：托盘隐藏消息窗原先在调用线程（主线程）创建，而 GetMessageW 消息循环跑在另一条 daemon 线程上——PostMessage 进的是「创建窗口的线程」的队列，于是双击/右键消息永远躺在主线程队列里没人取。现改为在 run_loop 线程内部创建窗口（install() 移入 run_loop 开头，调用方以 `_ready` Event＋`_install_ok` 等待并判定成败），窗口、队列、泵三者同线程。
- **托盘重开后二次 X 关闭不再弹询问框**：watcher 把窗口句柄缓存在局部变量里，托盘重开换新 HWND 后局部副本仍指旧句柄，IsWindow 恒 False 且 last_present 已为 False → 静默跳过。现每 tick 重读 `self._ui_hwnd`，并在用户选「最小化到托盘」时同步置空 `self._ui_hwnd`，重开后由 watcher 重新捕获新句柄。
- 主屏全链路实测通过：启动→X 关闭→是→驻留托盘→双击重开→再 X 关闭→否→进程退出；另加 tray 诊断日志（CreateWindowExW hwnd / Shell_NotifyIcon 结果 / 每条托盘消息）。

## [0.44.24] - 2026-12-31

### Added

- **启动器 X 关闭拦截 + 系统托盘**：点导演台窗口的 X 不再「直接消失」——看门线程枚举轮询发现窗口 HWND 被销毁（与最小化区分：最小化时 HWND 仍在）后弹询问框：**是＝最小化到托盘（默认按钮）**，程序继续后台运行；**否＝彻底关闭**，停引擎并退出启动器。新增 Shell_NotifyIcon 托盘图标（零第三方依赖，与管理平台 tray.pyw 同一套 ctypes 写法）：双击托盘图标重新打开导演台窗口，右键菜单含 打开导演台 / 重启生成引擎 / 彻底关闭。仅持有单实例锁的主实例创建托盘与拦截线程；`--no-window` 模式不建托盘。

## [0.44.23] - 2026-12-31

### Added

- 出图提交前 best-effort 卸载 Basalt-Ada 让位显存：前端 `yieldBasaltForImage()`（30 秒节流）**await 让位确认**——等后端返回"已卸载"（上限 8s）再额外等 1.5s 驱动层显存释放稳定期，然后才提交 prompt，确保完全让出后才开始出图；中转路由 `POST /xiaoneng/image_yield_basalt` 由后端转发 `127.0.0.1:18510/v1/unload`（浏览器直连会被 Basalt Origin 白名单 403）。8GB 卡上 Basalt 驻留约 6.8GB 与 ComfyUI Qwen↔MOSS 切换峰值叠加导致 dxgmms2.sys 蓝屏（四份 minidump 全指向显存管理器）；卸载后下一次 LLM 请求自动懒加载回来。任何失败（Basalt 未启动/忙/超时）静默跳过，不阻断出图。

## [0.44.22] - 2026-12-31

### Fixed

- **跨模块参数污染修复（「提示词与图不符合」根因之一）**：`collectParams()` 此前以 `currentToolType()`（当前选中的子标签）为参数缓存键，而一键生成期间表单渲染的是批次锁定的工具——批次中途切换子标签后，批次工具的提示词/种子/save_prefix 被写进当前所看模块的键里，切回该模块手动生成时表单里静默躺着上一个模块的旧提示词。现改以 `renderedFormType`（表单实际所属工具）为存储键。
- **提交前种子自动随机**：`control_after_generate` 只在 ComfyUI 原生前端生效；导演台直接 POST `/prompt`，固定种子使连续生成产出逐字节相同的重复图（实测 `Qwen_image_2.1_00028.png`==`00029.png`）。现每次提交前为 schema 标记 randomize 的字段（seed/seed2 等）滚动新随机值并写回表单与参数缓存，需要复现时把种子抄回来即可。

## [0.44.21] - 2026-12-28

### Fixed

- **启动页永停「正在载入导演台界面…」的根因修复**：Edge 默认 profile 磁盘缓存损坏会使前端扩展模块 import 失败（`error_loading_extension AggregateError`），iframe 内外壳不挂载、等不到 `xiaoneng_director_ready`。启动器现默认给导演台窗口一个专属浏览器 profile（`%LOCALAPPDATA%\xiaoneng-director\edge-profile`，`--user-data-dir`），把缓存损坏隔离在导演台自身；config.json 新增 `browser_profile_dir`（填 `"default"` 回退旧行为，填路径则用该路径）。
- ~~**视频生成中途引擎断开（CUDA OOM 硬崩溃）加固**：`vram_yield.py` v2~~ **已于 2026-12-30 移除**：用户不再与 Basalt-Ada 混合使用，显存让位钩子及其不可中断等待循环全部删除；导演台独占显卡。
- **图像生成中途「停止」迟钝修复**：将 v0.9.1 仅用于视频侧 `selflift_runtime/nodes.py` 的中断检查移植到 `xiaoneng_image_nodes.py`——在两条采样入口包装 `model_function_wrapper`，每步（含 AIMDO 首步）进入 `model()` 前调用 `throw_exception_if_processing_interrupted()`，保留既有 wrapper 链；停止按钮改为等待 `execution_interrupted` 后再报停，避免提前假报「已停止」。
- **启动器子进程 GBK 编码炸启动修复**：中文 Windows 下引擎子进程默认 stderr/文件编码为 GBK，自定义节点导入告警一旦带 ✅/emoji 等非 GBK 字符，`logging` 写日志抛 `UnicodeEncodeError: 'gbk' codec can't encode character '\u2705'` 直接把一次启动尝试炸掉（2026-12-28 实测）。`start_server` 现给子进程注入 `PYTHONIOENCODING=utf-8`＋`PYTHONUTF8=1`，stderr 与默认文件编码统一 UTF-8。

### Added

- **启动器常驻看门狗**：引擎就绪后启动器进程不再退出，而是驻留监控 8188；引擎崩溃/退出后自动重启（5s 轮询＋3s 宽限复查，连续 5 次失败才放弃），前端「与生成引擎的连接已断开，正在等待恢复…」由此获得真正的恢复路径。单实例锁（固定端口 bind）防多开重复监控；事件写 `logs/launcher-watchdog.log`；config.json 可用 `engine_watchdog: false` 关闭。

## [0.44.20] - 2026-12-28

### Added

- **三份 README 顶部新增「快速上手」节**：新用户清单——三个前提（ComfyUI 本体 / H3 模型权重及下载来源与目标目录 / NVIDIA 显卡）、三步开始、一键启动器说明、可选增强项表（taeh3 / latent upscaler / Tela / xiaoneng-duanju 技能），看着说明即可上手。

### Fixed

- **启动器 bat/vbs 不再硬编码本机 Python 路径**：改为从启动器目录向上最多 8 层寻找 `.venv\Scripts\pythonw.exe`，其次 `python_embeded\python(w).exe`，最后回退 PATH 上的 `pythonw.exe`——在其他机器上双击即可用（此前无该 D:\ 路径且 PATH 无 Python 的机器会静默失败）。

## [0.44.19] - 2026-12-28

### Added

- **随包短剧创作技能 `skills/xiaoneng-duanju/`**（v1.6.64，MIT）：把「剧本/小说 → 八产物提示词包 → 单文件 HTML 看板」的上游创作层收进仓库，与本插件的 Agent API 形成完整链路——`director_agent_api.py` 本就按名扫描 `~/.dsh/skills/xiaoneng-duanju`（前置锁提问、看板协议均引用该技能），此前下游用户只装插件时这些指令空转。安装方式：复制到 `~/.dsh/skills/` 或设 `XIAONENG_DUANJU_SKILL` 环境变量；不用 DSH 的用户可直接阅读规则投喂任意 LLM。仓库副本为发布快照（27 文件 / 0.6MB），README 安装节已加说明。

## [0.44.18] - 2026-12-28

### Added

- **随包独立启动器 `launcher/`**：把「小能导演台」一键启动器（`xiaoneng_director.py`，纯标准库）收进仓库——后台静默拉起 ComfyUI 引擎、等待就绪后用 Edge/Chrome 应用模式打开无边框导演台窗口；配置驱动（`config.example.json` 模板，留空自动向上探测含 `main.py`+`.venv` 的 ComfyUI 根目录），支持 `--build-exe` 一键打包单文件 EXE。附 `launcher/README.md` 使用说明。下游用户 clone 仓库即得插件＋启动器完整套件。

### Changed

- **仓库纯净化**：清理全部本地编辑备份（`*.bak-*` 共 11 个，移出仓库归档）；`.gitignore` 增加 `*.bak-*` 规则；补齐 v0.17.1 之后未入库的全部源码模块（Agent/编辑/项目 API、图像/TTS/视频节点、stage_state、origin_trust、vram_yield、latest_output、独立工作台前端等 30 个文件），使远端与本地 v0.44.18 功能对齐。

### Fixed

- **选择运行「缓存填充」不校验时长 → 改段长后成片帧数不足硬报错**（用户报：`Generated output has only 491 frames; cannot restore a 729-frame source duration`）：时间线从每段 124 帧改为 3×243 帧（目标 729 帧）后只重采样第 1 段，第 2、3 段从旧 `seg_XXXX.pt` 缓存填充——缓存可用性检查（`_segment_has_usable_cache` / `MiniMaxH3SegmentIndexCacheLoad` / 回退扫描策略 1）只比对分辨率（latent H/W），不比对时间维，旧 124 帧 latent（37 token）被静默填进 243 帧槽位，成片 243+124+124=491 帧，最后一步 `MiniMaxH3FiniteOutputTrim` 按 729 帧裁剪时报错。新增 `_duration_compatible()`：用 `_video_length_to_latent_frames`（5+17n 格点与 latent token 精确互逆，T=5·((n−5)/17)+2，FRAME_PER_TOKEN=(1,4,4,4,4) 下解码回 n 帧）比对缓存 latent 时间维与当前计划段长；三处加载路径（按段号缓存 / 内容哈希缓存 / 元数据回退）全部加校验，不符即拒绝并打印 `[H3缓存跳过] …时长…与当前计划的 N 帧不符`，构图期 `_segment_has_usable_cache` 同步拒绝 → 该段走既有「无可用缓存→跳过+醒目警告」语义，不再产出短于时间线的坏成片；最终报错信息附「旧缓存时长不符」提示。实测：seg_0000.pt(72 token)↔243 帧通过、↔124 帧拒绝；seg_0001.pt(37 token)↔124 帧通过、↔243 帧拒绝；NestedTensor 与 None/0 期望值行为正确。

## [0.44.17] - 2026-12-28

### Fixed

- **「生成阶段进度/日志与实际不同步」根因修复（DSH 嵌入源被 403）**：DSH 面板经 `/xiaoneng-comfy-proxy` 内嵌导演台，页面源为自定义协议 `dsh-app://app`；浏览器给该页的每个 HTTP 请求与 WS 握手都带 `Origin: dsh-app://app`，而 ComfyUI 核心 `origin_only_middleware`（server.py）拿 Origin netloc（`app`）与 Host（`127.0.0.1`）比对不一致 → 一律 403。实测嵌入页 `/ws` 握手永远失败（前端指数退避重连，日志每 30s 一条 `non matching host and origin 127.0.0.1 != app`），阶段事件 / execution_start / progress / executed 实时通道全灭：视频模块（只走 WS）阶段面板与状态彻底静止，图像模块只剩 v0.44.16 轮询兜底、错误/中断路径无事件 —— 即用户所见「进度和日志与实际不同步」。v0.44.16 的 WS 直连改写只解决了路径问题，解决不了 Origin 校验。新增 `origin_trust.py`：插件加载时（早于 `prompt_server.setup()` 冻结中间件链）把核心 origin 中间件替换为同语义实现，额外信任 ① 非 http(s) 自定义协议源（`dsh-app://` 等只可能来自本机应用壳）② Host 与 Origin 主机名相同仅端口不同（浏览器 GUI `127.0.0.1:6378` 内嵌场景）；DNS-rebinding 防护不变（`evil.com` 仍 403）。不改 ComfyUI 核心文件，升级不丢。实测：`dsh-app://app` 与 `http://127.0.0.1:6378` 握手通过、`https://evil.example.com` 仍 403；带 `Origin: dsh-app://app` 的 WS 下提交真实生成收齐 5 个阶段事件（模型加载→一采→二采→保存→完成）。

## [0.44.16] - 2026-12-28

### Fixed / Added

- **「生成阶段进度」与真实生成阶段同步（不再依赖 WebSocket）**（用户报：阶段进度没有与模型加载/一采/二采/保存图片同步）：根因是 DSH 工作台经 `/xiaoneng-comfy-proxy` 同源代理嵌入时 WS 事件可能收不到，阶段面板与日志静止。新增内存阶段状态存储 `stage_state.py`（单调 seq + 时间戳）与 `GET /xiaoneng-director/stage-state`；图像/插帧/音频节点的 `_emit_image_progress`、视频路径 `live_preview.push_stage` 全部写入该存储并在 WS 载荷附带 seq。前端 `applyStageEvent()` 统一消费 WS 与轮询两条来源（seq 去重），`runGeneration` 的 /history 轮询循环每轮顺带拉取 stage-state（ts 过滤只应用本次任务的事件）——WS 缺失时阶段行仍按 模型加载→一采→二采→保存输出 逐段点亮。
- **生成日志内容修正**（用户报：日志显示的不是之前要求的内容）：WS 缺失时日志只剩「开始 / 进度·生成中Ns / 完成」占位行；现在阶段事件经轮询兜底后恢复为规格内容（时间戳/标签/消息/耗时行：开始→各阶段→阶段耗时→完成），且阶段事件正常流动时不再每 5 秒刷「生成中 Ns」占位行（仅超过 20 秒无阶段事件才补一行）。页脚仍只保留「总耗时」（v0.44.7 裁定）。
- **浅色模式下「生成阶段进度」不可见**（用户报）：面板原版硬编码深色（近白标题 `#dce8f8` 压在浅色底上＝看不见）。`director_standalone.js` 浅色主题块补齐 `.m3td-gen-stage-head/-row/-name/-state/-dot` 及进行中/完成态覆盖（变量配色 + 绿色状态色），视频模块与图像/音频/插帧模块共用类名一处修复两处生效。
- **队列显示总任务数与完成进度**（用户指令：一键生成 5 张时生成第一张显示 1/5）：`xnd_global.mjs` 新增 `batch {active,done,total}` 与 `setBatch()`；一键生成按条更新 i/N，单条任务显示 1/1；顶栏队列药丸在批次期间显示「生成中 mm:ss · 模块 · i/N」（批次间隙显示「模块 · i/N」），全部完成回到「队列空闲」。
- **独立模式自动载入导演台工作流**：浏览器新配置 localStorage 无已存工作流时，独立页图上没有导演台节点会一直卡在启动画面（实测复现）。`standalone_app.py` 新增 `GET /xiaoneng-director-workflow`（随包示例工作流）；`director_standalone.js` 启动 6 秒后仍无导演台节点即自动 `loadGraphData` 挂载，watchLoop 随即发 ready 收起启动画面。DSH 面板插件 client.js 的同源拉取路径不受影响。

## [0.44.15] - 2026-12-28

### Added

- **顶栏「⟳ 刷新」按钮**（用户指令：修改东西以后没办法刷新页面）：等同 Ctrl+F5。点击后向独立启动页（/xiaoneng-director 外壳）发送 `xiaoneng_director_refresh` 消息，外壳重新显示启动画面并以带 `_xnd_r` 时间戳的地址重载内嵌 iframe（绕开一切缓存）；未被内嵌时 iframe 直接自刷新。ComfyUI 对 .js/.css 一律返回 Cache-Control:no-store，重载即拿到最新代码；外壳若为未处理该消息的旧版本，iframe 600ms 后兜底自刷新。

## [0.44.14] - 2026-12-27

### Changed

- **Agent 改为自由 Agent＋技能按需加载**（用户指令：不再写死 xiaoneng-duanju）：系统提示词默认是自由对话人格；启动时扫描 ~/.dsh/skills 生成技能目录（名称＋描述）注入提示词，用户点名调用某技能才进入该技能工作流。调用 xiaoneng-duanju 时先逐项弹前置锁提问、禁止跳问直出；构建后自动跑 validate.py 机检并把结果附回回复。
- **写看板协议**：仅当用户显式调用「生成看板」且回复带 BOARD: YES 标记时才构建发布到故事看板；其余轮次纯对话不写看板。data.py 模板与硬规则只在历史中出现看板意图时附加（普通闲聊保持轻量）。
- 前端 Agent 面板文案同步（自由 Agent／技能按需／写看板条件）。
## [0.44.13] - 2026-12-27

### Added

- **图像/音频模块一键生成＋一键导入**（用户指令）：素材/预设栏头部新增「一键生成」——按故事看板导出顺序逐条填入提示词与保存名称、串行提交生成直到全部完成，并记录每条产物；「一键导入」把记录的全部结果按看板顺序导入导演台素材库，并按顺序填入空的分段图片/音频槽位。importToDirector 改为返回素材 id 以支持批量导入。
- **生成结果全选**（用户指令）：生成结果栏头部新增「全选」按钮——一键选中/取消当前全部结果卡片，配合既有选择框与批量删除使用。
## [0.44.12] - 2026-12-27

### Fixed / Added

- **素材视频全屏播放**（用户指令）：素材视频卡片双击后除打开预览窗外直接 requestFullscreen 进全屏；预览窗内双击画面可切换全屏/退出；全屏态下预览盒铺满整屏（CSS :fullscreen）。
- **清理测试污染成片**：删除 S01_00004_.mp4 / S01_00005_.mp4——两条为验证字幕修复时的测试产物，测试脚本把看板分段元信息行（「E1-S02 · 07 H3 投喂原文｜…｜段间引导关」）误并入提示词，被 H3 画成画面文字。产品导出路径（collectItems 读 pre.textContent）本就干净，不受影响。
## [0.44.11] - 2026-12-27

### Fixed / Added

- **提示音双响根治**（用户报「视频生成完成为什么会有两个提示音」）：导演台节点的 onExecuted 对每个归并输出各触发一次（SaveVideo 一次＋PlaySound 一次）→ 一次运行响两声。director_play_sound.js 改为只认携带提示音载荷的输出（整合节点 ui.sound 键／MiniMaxH3PlaySound 成员 ui.a 键），其余归并输出不响；另加 600ms 去抖防成员派发与归并派发重复。
- **素材视频 / 生成结果 选中删除**（用户指令）：插帧放大「素材视频」栏与「生成结果」栏卡片加选择框＋单卡 × 删除＋批量「删除选中」条；删除走新增服务端路由 POST /xiaoneng-director/project/file-delete（先按 subfolder 再回退项目根，只删文件）。视频成片自动传入素材视频栏的链路（installFinalVideoAutoLoad→pushSourceVideo）保持不变。
## [0.44.10] - 2026-12-27

### Fixed

- **生成视频烧录字幕根治**（用户报「生成的视频有字幕，规则不允许」）：根因＝技能字幕抑制句「台词仅驱动口型，画面不显示任何文字。」含否定词根「文字/显示」，H3 词根敏感把台词真画成烧录字幕（forest-laoli-h3 D26 同型：写否定词根→画出来；实测 S02 台词段逐帧确认字幕＝<d> 台词原文）。技能 v1.6.64 改正向写法「台词仅驱动口型，画面保持纯摄影影像。」（build.py 两处＋validate 白名单同步）；插件导出清洗加旧句→新句替换兼容旧看板；五个看板重建。
- **成品播放区不更新新生成分段**：executing(null)（队列结束）在全部 onExecuted 之后才到，clearAllGenPreview 里的 clearFinalVideo 会把刚放进播放区的分段视频立刻抹掉 → 移除该清空调用，旧视频由下一次 showFinalVideo 覆盖。
## [0.44.9] - 2026-12-27

### Changed

- **源头修复：xiaoneng-duanju 技能 v1.6.63 提示词卫生**（用户报「看板导出名字还有括号」）：build.py 新增 _h3_hygiene()，在 h3_prompt 返回前剥除主体标签后的裸名括注与 (SN) 码（H3 把括注名字当无参考图的独立人物锚点 → 同框两个陈默；(SN) 码同理误读）；validate.py 同步改按新格式对账（说话人改以「<Subject N>严格对口型」点名、人物锚定句去括注）。五个在库 Agent 项目看板全部用新脚本重建（rc=0），board.html/storyboard.json 括注命中 0。
- 插件侧 v0.44.8 的导出清洗保留为双保险（旧看板未重建时仍生效）。
## [0.44.8] - 2026-12-27

### Fixed

- **第 2 段开头两个陈默＋第 2/3 段乱说话**（用户报，v0.44.6 后仍存）：提示词卫生清洗三类残留——
  · 主体标签后裸名括注（<Subject 1>（陈默）、<Subject 2>(S2)）被 H3 当成无参考图的独立人物/声音锚点，从上下文再实例化一个陈默 → 导出时统一剥除（定义行「=陈默（来自 <Picture 1>）」保留名字不受影响）；
  · 单人镜头机位误标「双人」（S02 Shot1 中景双人但镜块仅 1 个人物主体）→ H3 硬补第二人又抄陈默的脸；镜块人物主体 ≤1 且无第二人线索（她/各自/同时/一起/相碰/对坐/并肩）时降为单人；有线索的双人镜（两人隔桌对坐/并肩举碗）保持不动；
  · 台词 <d> 前最后提到的主体常是「保持闭口」的倾听者或道具，H3 把台词派错人 → 在 <d> 前插「<Subject N> 开口说话，对口型：」锚定说话人（N 取该镜「严格对口型」标签）。
- 实测导出：seg1 Shot1＝中景单人＋锚点 Subject 2；seg2 四处两人表述全保留＋锚点 Subject 1；seg0 旁白段无锚点 ✓。
## [0.44.7] - 2026-12-27

### Changed

- **生成日志底部只保留总耗时**（用户裁定）：图像/音频/插帧放大模块与视频/剪辑模块的生成日志页脚移除「完成时间／整片完成时间」与逐阶段耗时明细，仅显示「总耗时：<值>」；渲染函数对已移除元素空安全跳过，历史日志恢复不受影响。
## [0.44.6] - 2026-12-27

### Fixed

- **「最后一秒的跨年」人物重复/台词混乱第二层根因**：H3 按「段内插入序」解析 <Picture N>/<audio N>（merge_indexed_refs：段素材箱按拖拽顺序逐槽覆盖全局库），而看板提示词写全局资产号——稀疏引用（S01 只引 图1/图3/图4）使 <Picture 3> 落到第 3 槽＝图4，脸/道具错位；素材池里同一资产的重复导入副本各占一槽＝同脸双份＝人物重复。
  · 导出时把每段提示词的全局号重写为段内连续局部号（<Picture G>→段内序、<audio M>→段内序，含 subject_definitions 里的引用）；
  · 素材池按资产号去重＋升序规范化（同编号只留被段引用或最新的一份，无编号条目排尾），消除同脸双槽与乱序槽位；
  · 修复 v0.44.4 遗留作用域 bug：refs 在 try 块内声明导致重写块 ReferenceError 静默跳过。
- 实测导出 dump：seg0 refs=[1,2,3]↔[图1,图3,图4]＋arefs=[1,2]↔[音频0 旁白,音频1 陈默]；seg1 refs=[1..5]↔[图1,图2,图3,图5,图6]；seg2 refs=[1..4]↔[图1,图2,图3,图6] ✓ 局部号与段槽逐位对齐。
## [0.44.5] - 2026-12-27

### Changed

- **视频生成默认值（用户裁定）**：二采默认开启＋BF16 潜空间放大模型（minimax_h3_latent_upscaler_3d_bf16.safetensors，已确认在 E:\models\latent_upscale_models）＋高清采样步数 2；引擎默认改为 ComfyUI——本机实测同分辨率同时长单段：ComfyUI（TeaCache/Sage/BlockSparse 加速注入）128.6s vs 选 Tela 时显存预检 OOM 回退原生 242.7s，Tela 真渲染历史实测亦不占优（单阶段 334s／二阶段 237s），其优势仅在 8G 卡显存余量。
- asset-slots 音频时长探测加 torchaudio 回退（flac/ogg/m4a 此前 wave 读不了返回 0）。
## [0.44.4] - 2026-12-27

### Fixed

- **「最后一秒的跨年」生成视频人物混乱/台词混乱根因＝资产导入过程**（看板规则与 H3 节点均无问题）：故事看板导出到视频生成只带提示词，各段参考图/参考音频槽全空——H3 拿不到资产图与音色，脸和声音逐段漂移；且历史运行里段槽错配（seg0 拿到图2–图6、后两段全空）。
  · 新增 POST /xiaoneng-director/project/asset-slots：按提示词全局资产号（图N／<audio N>）在项目 images/ audio/ 定位素材（取最新 mtime），复制进 input/minimax_h3_timeline_director/ 并返回池条目（含宽高/时长）；
  · exportH3Prompts 改为 async：解析每段 <Picture N>/<audio N> 去重升序 → 调端点 → 合并进 state.images/audios（按 file 去重）→ 挂到各段 images/audios（≤9 图 ≤3 音）后再 reflow；
  · 音色号对齐：<audio N> 为 1 基插入序＝VOICE 0 基音色号 N-1（0 旁白/1 陈默/2 小满），项目文件按「音频{音色号}_」命名，查表用 num-1（此前差一位导致旁白镜配成陈默声等台词混乱）。
- 实测（最后一秒的跨年看板导出）：seg0 槽=[图1 陈默,图3 场景,图4 泡面碗]＋[音频0 旁白,音频1 陈默]；seg1=[图1,图2 小满,图3,图5,图6]＋[音频1,音频2]；seg2=[图1,图2,图3,图6]＋[音频1,音频2] ✓ 与提示词定义逐条对齐。
## [0.44.3] - 2026-12-27

### Changed

- **段间引导裁定改按 xiaoneng-duanju 规则执行，不再固定/沿用旧档**：
  · 技能 build_board.py 的 H3 卡片元信息追加「段间引导开/关」＝ D.shot_guide(s)（同场景＋人物集合相同或人物↔空镜切换才开；换人/换场/首镜关），帧档仍为 segment_timeline 的 actual_overlap_frames；
  · 前端 collectItems(h3) 解析开/关与帧档；exportH3Prompts 对「关」的缝显式写 continuityFromPrev=false、guideFrames=0（覆盖旧状态残留档位），「开」的缝写规则帧档；旧看板无标记时回退按帧数判定；
  · 五个在库 Agent 项目看板全部用新模板重建（含「段间引导」标记）。
- 实测：末班电梯看板两段（换场）导出后时间线 = 0–124 / 124–248 全硬切 ✓；同场景连续剧导出后缝上按规则帧档重叠 ✓。
## [0.44.2] - 2026-12-27

### Fixed

- **故事看板导出到视频生成的时间线段间重叠错误**（两处根因）：
  · exportH3Prompts 把每段 startFrame 一律写 0，createWindows 的 legacy 分支把「start=0」误读为与前面所有段重叠，每个缝都吃到最大重叠档、时间线整体压缩错位；改为按看板每段时长排连续链（start=上一段 end），段级引导开关仍由旧字段保留、UI 可调。
  · 看板 .cm 元信息里的缝引导档（如「1帧/24fps」首帧锚定）此前在导出时丢失；现在 collectItems(h3) 解析 guideFrames 并写入段级 continuityFromPrev/guideFrames，createWindows 按看板意图排重叠。
- 实测：看板 2 段（5s＋5s、缝上 1 帧引导）导出后时间线 = 段1 0–124、段2 123–247（1 帧重叠生效）✓。
## [0.44.1] - 2026-12-27

### Fixed

- **Qwen Image 等外部工作流的产物进不了生成结果列表**：
  · /project/files 只扫项目子目录一层——改为子目录递归＋项目根目录顶层（原生 SaveImage 默认空 subfolder，产物落根目录也能列出），并返回真实相对 subfolder 供 /view 取流；
  · 前端 refreshResults 的活动项目判定以服务端 /project/active 为准（localStorage 标志丢失或滞后时回退查询），不再因本地标志缺失走历史匹配分支而漏掉项目目录里的图。
- 实测：活动项目「测试」images/ 下 7 张 Qwen2.1 产物全部出现在图像生成结果列表且缩略图加载成功 ✓。
## [0.44.0] - 2026-12-27

### Added

- **图片查看器**：导演台内双击任意生成图（图像生成缩略图、看板内嵌图等）放大全屏查看；滚轮以光标为中心缩放（0.2×–8×）、拖拽平移、双击/Esc/点背景关闭。故事看板 iframe 内的图片同样接管（同源文档直接挂捕获监听）。捕获阶段拦截，不与卡片自带的 dblclick（视频源卡等）冲突。
## [0.43.1] - 2026-12-27

### Fixed

- **Agent 故事看板构建崩溃**（build_board 非零退出）两处根因：
  · data.py 派生段 PERF_RAW 覆盖镜数不足时直接 KeyError（LLM 合并镜头后 SHOTS 多于 HOOK_PERF+PERF 条数）——模板与生成文件增加兜底：缺号镜用通用表演补齐并打 WARN，不再崩整块看板；
  · 技能 scripts/build_board.py 引用 D.BIRD_NAME 而模板 data.py 未定义——模板补 BIRD_NAME（旁白署名），系统提示词内嵌模板随之带上该变量。
- 受影响项目「最后一秒的跨年」已就地修复并重建看板成功（exit 0）。
## [0.43.0] - 2026-12-27

### Added

- **Remotion 管线段间交叉淡化**：时间线「转场」设置（trans）现在对 Remotion 编排出片生效——每个设了时长的边界，后一段提前 d 秒入画并以不透明度淡入（FadeIn 组件），总时长相应缩短；重叠判定基于原始排布，连续链多边界同时生效。实测 3×5s＋两个 0.5s 边界 → 成片 14.0s ✓。

### Fixed

- **盘符 junction 兼容**：D:\DSH 实为 E:\本地部署AI\DSH\workspace 的 junction，导致「路径不在输出根子路径内」系列崩溃（素材列表 500、Remotion 产物登记失败）。新增 _rel_under() 两侧 resolve 后再求相对路径，_item / 字幕 filtergraph 路径全部改用它；渲染任务同时记录路由时刻的输出根，杜绝渲染期间项目切换造成的错配。
- 修复交叉淡化边界索引越界判断（k < len(trans) → k-1 < len(trans)），最后一个边界此前被跳过。
## [0.42.0] - 2026-12-27

### Changed

- **Remotion 渲染纳入顶栏「运行/停止」控制**：此前 Remotion 导出是一个同步 HTTP 请求，跑在 ComfyUI 队列之外，顶栏运行/停止管不到它（点停止没反应、运行按钮也不显示忙）。现在改为后台任务模型：
  · 新增 /edit/remotion-status（轮询进度/日志尾/结果）与 /edit/remotion-stop（taskkill 进程树急停）；
  · 渲染期间顶栏「运行」锁定并显示忙、「停止」可用，点停止即杀 npm/npx/chrome 进程树并回报「已停止」；
  · 剪辑模块下顶栏「运行」委派为按当前出片管线导出（普通剪辑 / Remotion 编排），全模块统一由顶栏驱动。
- 素材列表对跨盘符残留路径（项目搬移后旧绝对路径混入扫描结果）跳过而非整表 500；_item 复用扫描时的根目录，避免根目录切换瞬间的 relative_to 崩溃。
- 服务启动脚本补 PYTHONIOENCODING=utf-8，日志里的 emoji 不再触发 gbk 编码错误刷屏。
## [0.41.0] - 2026-12-26

### Added

- **Remotion 编排出片管线**：剪辑面板新增「出片」开关——普通剪辑（ffmpeg 重编码）/ Remotion 编排。选 Remotion 后点「导出成片」会把时间线（视频轨+音频轨+字幕）生成一个真正的 Remotion React 工程（package.json / src/index.ts / Root.tsx / Timeline.tsx，remotion 4.0.545），素材硬链接进 public/media，本机 npm install + remotion render 出 MP4；工程保留在输出目录 remotion/ 下可继续改源码再渲。
- **Agent 编排决策**：Remotion 渲染前调用设置里的 Agent API，由大模型决定片头标题卡（开/关+文案）与字幕主题（bold-white / soft-black / karaoke-yellow）；无 API 或失败时回退默认（无标题卡、白字描边）。
- 素材库扫描扩展到根目录与 audio/ 目录的全部音视频格式（TTS 产物直接入库）。
- 渲染子进程 PATH 无条件补齐 node 目录（宿主裁剪 PATH 时 esbuild postinstall 找不到 node 的兜底），npm install 失败自动降级 --ignore-scripts + 手动跑 esbuild install.js；渲染临时目录改到工程内 .tmp（规避系统 Temp 权限问题）。
## [0.40.1] - 2026-12-26

### Changed

- **段间吸附重做为磁吸链**：按用户定义「段与段之间自动吸附，不会重叠或分开」实现——snap 模式下时间线是一条连续链：拖拽任一片段时相邻片段实时让位（剪映式磁吸），任意时刻段与段齐平相接，既不重叠也不留缝；松手即定型。切换到 snap、重复点击「段间吸附」（一键对齐）、分割、删除片段、新片段入轨后都会自动重排成连续链，杜绝残留空隙/叠压。吸头与随意放置两档行为不变。
## [0.40.0] - 2026-12-26

### Added

- **自动字幕**：头部新增「字幕语言」选择（中文 / English / 日本語 / 한국어）与「自动生字幕」按钮。点击后把时间线全部音频（视频自带音轨 + 音频轨，按 at/顺序混音为 16k 单声道）交 faster-whisper（small, int8, VAD）识别生成带时间戳的字幕块；识别语言与所选不符时经 Agent API（设置里的 baseUrl/model）整批翻译为目标语言，未配置或翻译失败则保留原文并提示。
- 素材库支持音频文件（mp3/wav/flac/m4a/ogg/aac）：TTS 产物可直接进音频轨；纯音频条目不显示「＋视」。导入上传同样接受音频格式。
- 混音/导出对无音轨源更稳：音频轨片段无音频流时跳过该路而不是让 ffmpeg 报 "matches no streams"。
## [0.39.0] - 2026-12-26

### Added

- **放置模式三档开关**（工具栏「放置」）：吸头（片段从开头顺序排满，旧行为）/ 段间吸附（拖拽磁吸相邻片段边缘与播放头，允许留空与重叠）/ 随意放置（完全自由定位）。模式随时间线持久化。
- 片段新增绝对位置 t；snap/free 模式下布局、播放、分割、导出全部按 at 定位。
- 边缘磁吸升级：除片段起点外，自身右缘对齐目标左/右缘的派生位置也参与吸附（8px 阈值），字幕调时长同样受益。
- **自由放置导出**：按 at 排序、空隙补黑场+静音填充段、各路音频 adelay 定位后 amix 混音；转场仅作用于无空隙的相邻片段。实测 4s 片段 + 4s 空隙 + 3s 片段导出 11s 成片、音轨落在 8s 处。
## [0.38.0] - 2026-12-26

### Added

- **剪映式时间线缩放与横向滚动**：Ctrl+滚轮 / +/- 键缩放（像素/秒制布局），轨道标签 sticky 固定，刻度间隔随缩放自适应。
- **播放头分割**：✂ 按钮或 S 键在播放头处分割片段；优先分割播放头所在片段（视频/音频/字幕），转场数组同步插入硬切点。
- **撤销 / 重做**：↶↷ 按钮 + Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z，60 步快照栈，覆盖加片、分割、裁剪、移动、删除、字幕编辑、转场、SRT 导入等全部变更。
- **磁吸 snapping**：拖拽裁剪与字幕调时长吸附相邻片段边界与播放头（8px 阈值）。
- **快捷键**：空格播放/停、S 分割、Del 删除选中、←/→ 移播放头（Shift ×10）、+/− 缩放。
- **每片段音量**：选中视频/音频片段时工具栏出现音量滑杆（0~2），预览实时生效；导出端视频自带音轨按 vol 衰减、无音轨源补静音填充，转场处 acrossfade 同步交叉淡化，音频轨与视频音轨 amix 混音。

### Fixed

- 导出字幕烧录路径含盘符冒号被 ffmpeg filtergraph 二次解析报错：改为相对输出根路径 + cwd 定位。
## [0.37.1] - 2026-12-26

### Changed

- **字幕手动输入改为剪映式交互**：双击字幕轨空白处在该时刻新建字幕并立即进入块内联输入框（回车/失焦提交、Esc 取消）；双击已有字幕块直接改文字；字幕块新增左右边缘拖拽调起止时长；「＋字幕」按钮建 cue 后自动弹出内联输入框。工具栏入/出/文字框保留为备用编辑通道。
## [0.37.0] - 2026-12-26

### Added

- **视频轨胶片条（filmstrip）**：后端新增 GET /edit/strip（沿源片时长均匀抽 n 帧、复用缩略图缓存），前端片段块多帧平铺，整段画面一眼看全；并支持悬停刮擦预览（鼠标在片段上移动时播放器跳到对应时刻）。
- **音频轨波形**：后端新增 GET /edit/wave（ffmpeg 解码单声道 8kHz PCM → RMS 峰值数组、按文件 mtime+size 缓存），前端 canvas 绘制琥珀色波形条；源片无音轨时画虚线中线并标注「无音轨」。
- 对照 lossless-cut 官方 features.md 确认：时间线视频缩略图与音频波形、字幕查看/导入均为其既有功能，本模块补齐。

### Changed

- 字幕块文字改为居中、11px、深色底衬，轨道上一眼可读。
## [0.36.0] - 2026-12-25

### Added

- **视频轨预览缩略图**：后端新增 GET /xiaoneng-director/edit/thumb（ffmpeg 抽帧第 1 秒、320px 宽、按 rel 哈希缓存到 output/video/.thumbs），前端片段块以缩略图作背景、底部渐变条显示文件名与入出点。
- **字幕手动输入**：头部「＋字幕」在播放头处新建 cue；点选字幕块后在工具栏编辑文字与起止时间并「应用」；字幕块同步显示文字。
- **轨道加高**：视频轨 64px、音频/字幕轨 44px，缩略图可见可辨。

### Changed

- **UI 与项目原版同构**：外壳浮层几何、头部条（.xnd-gen-head/.xnd-gen-subtabs/.xnd-gen-spacer/.xnd-gen-status）、按钮（.xnd-btn）、输入控件样式全部复用 director_generation.js 原始类与变量（含 --xshadow、focus 青色描边、浅色主题覆盖），剪辑模块不再自带独立配色。
## [0.35.0] - 2026-12-25

### Changed

- **视频剪辑时间线交互版**（用户指令）：片段支持点选、拖拽移动重排、拖左右边缘实时裁剪；点标尺定位播放头。
- **转场扩充到 24 种**（ffmpeg xfade 同名映射：交叉溶解/噪点溶解/四向擦除/四向滑入/圆形开合/像素化/径向/平滑/白闪/黑闪/水平模糊/四角擦除），预览用双视频层按类型实时合成（opacity/clip-path/transform/闪白闪黑），导出走 xfade=transition=<name>；实测两段 5s + 0.6s wipeleft 导出时长 9.4167s（重叠生效）。
- **UI 完全沿用项目体系**：按钮一律 .xnd-btn，颜色全部走 --xb/--xb2/--xb3/--xt/--xm/--xl/--xl2/--xbtn/--xnd-cyan 变量与 color-mix，深浅主题自动一致，不再自带硬编码配色。
- **时间线按项目持久化**：localStorage 键含当前项目目录，切板块/切项目自动恢复。
## [0.34.0] - 2026-12-25

### Added

- **视频剪辑升级时间线版**（用户指令）：参考 lossless-cut 的多轨交互——时间线标尺 + 视频轨 / 音频轨 / 字幕轨三轨；素材一键入轨、片段裁剪（in/out）、左右排序、删除；字幕轨导入 .srt 并在播放时按时间轴叠加；相邻视频片段间转场（交叉溶解 0.5s / 1s，无则硬切 concat）；全局滤镜预设（黑白 / 旧照 / 浓艳 / 夜戏，预览 CSS、导出 ffmpeg eq/colorchannelmixer）；时间线播放引擎（视频/音频顺序拼接、字幕同步、播放头）。
- **导出成片接口** `POST /xiaoneng-director/edit/export`：ffmpeg filter_complex 组装 trim + xfade/concat + 滤镜 + subtitles 烧录，重编码 h264/aac 输出到项目 `video/cuts/`。实测 5s 裁剪 + 黑白滤镜导出时长精确 5.000s。

## [0.33.0] - 2026-12-25

### Added

- **视频剪辑板块**（用户指令，顶栏「插帧放大」之后新增）：左侧素材列表（扫描 ComfyUI 输出目录；打开项目后输出目录即项目目录）、右侧播放器、导入本地视频（multipart 上传入库到 `video/imported/`）、删除视频、按起止秒 ffmpeg `-c copy` 裁切片段（`video/cuts/`）。交互参考 lossless-cut 的轻量实现。新后端 `director_edit_api.py`（list / import / delete / cut 四接口，路径限制在 output 内）。

### Changed

- **停止按钮最大限度清理**（用户指令）：顶栏「停止」在中断 + 清队列之后追加 `POST /free {unload_all, unload_all_models, free_memory}`，卸载全部模型并清空显存/内存缓存，日志同步说明。
- **队列状态显示在跑板块**（用户指令）：顶栏队列胶囊在生成中时追加当前模块标签（如「生成中 1:23 · 视频生成 · 队列 1」），取自全局运行态 XND_GLOBAL.label/source。
- **顶栏不再显示项目名称**（用户指令）：项目胶囊改为「项目已打开」指示（tooltip 保留目录）；项目快照名称以当前选中故事看板标题为准。
- **故事看板主题同步导演台**（用户指令）：外壳主题切换时广播 `xnd-theme` 事件，故事看板 iframe 同步写入 `data-theme` 并更新看板主题按钮文案；看板加载完成后也立即同步一次。

## [0.32.3] - 2026-12-25

### Fixed

- **新建项目未清空视频生成等内容**（用户反馈）：新建项目在原有「清 localStorage + 重置视频时间线」之外，追加清空 ComfyUI 服务端 `/history`（各模块结果画廊的旧成品图/视频来源），并立即刷新结果列表；成功提示明确标注「资产 / 提示词 / 时间线 / 画廊已清空」。实测（用户真实工作流 9 段提示词 + 4 图 + 2 音频）：新建后全部归零。

## [0.32.2] - 2026-12-25

### Changed

- **Agent 页面美化**（用户反馈「太丑、输入框太小」）：头部加渐变 AI 标识与标题区；对话改为带发送者标签的气泡布局（用户右侧青蓝渐变、Agent 左侧卡片色、系统居中虚线胶囊）；无消息时显示居中空状态引导文案；底部输入框加大到最小 112px 高、可拖拽至 260px，聚焦青色描边；发送按钮改为渐变大按钮并独立成行。面板改为覆盖层布局铺满顶栏以下区域；修复对话区鼠标滚轮不滚动（`scroll-behavior:smooth` 使外壳接管滚轮的 scrollTop 赋值在内嵌 iframe 中失效，改回即时滚动）。

## [0.32.1] - 2026-12-25

### Added

- **故事看板「H3 投喂原文」标签增加导出按钮**（用户指令）：与 Moss/Qwen/音色 页同样的注入式导出条，一键把全部 H3 六段式投喂原文按顺序写入视频生成的分段提示词（每镜一段，含卡片元信息里的段时长，经 `_reflowSegments` 重建连续时间线几何），不再需要「导出导演包 → 视频生成导入导演包」的往返。

## [0.32.0] - 2026-12-25

### Added

- **Agent 对话模块**（用户指令：故事看板之前增加一个 Agent）：顶栏在「故事看板」前新增「Agent」入口，面板为聊天界面；对话历史存 localStorage。
- **设置 · Agent API**：设置弹窗新增「Agent API」分组（接口地址 / API 密钥 / 模型名，OpenAI 兼容 `/chat/completions`），改动即时存 localStorage（`xnd.agent.api.v1`）。
- **对话生成故事看板**（`director_agent_api.py`，`POST /xiaoneng-director/agent/chat`）：后端把 xiaoneng-duanju 技能（模板 `data.py` + 硬性规则摘要）内嵌进系统提示词调用所配置 LLM；回复中的 `data.py` 代码块写入 `~/.xiaoneng-director/agent_projects/<剧名>/_构建/`，连同技能脚本跑 `build_board.py`，由技能自带 `publish_to_director` 发布 `board.html` + `storyboard.json` 到故事看板共享目录；前端收到看板 id 后自动切到「故事看板」并选中显示。多轮对话可迭代修改同一部剧的看板。

## [0.31.3] - 2026-12-25

### Changed

- **文件夹选择框不再弹黑色命令行窗口**（用户反馈）：`_pick_folder_dialog` 改为优先用 `pythonw.exe` 起子进程（GUI 进程里起 `python.exe` 会附带控制台黑窗；子进程只写临时文件、不依赖 stdout/stderr），并叠加 `CREATE_NO_WINDOW` 双保险；实测对话框正常弹出且桌面上无任何 ConsoleWindowClass 窗口。

## [0.31.2] - 2026-12-25

### Fixed

- **新建 / 保存 / 打开项目报「无法打开文件夹选择框」**：Comfy Desktop 冻结启动器在环境里留下 `TCL_LIBRARY` / `TK_LIBRARY`，指向 PyInstaller 的 `_MEIxxxx` 临时目录；目录被清理后子进程继承该变量，tkinter 报「Can't find a usable init.tcl」，原生文件夹选择框弹不出来。`_pick_folder_dialog` 现在先剔除指向不存在目录的这两个变量（新增 `_clean_tcl_env`），仍失败时再整体丢弃重试一次；实测对话框正常弹出、取消返回 ok。

## [0.31.1] - 2026-12-25

### Changed

- **插帧放大「保存视频」移到主表单**（用户指令）：原「设置 · 插帧放大设置 · 放大与保存」分组中的合并前缀控件（`merged_prefix`，完整成片保存路径）移出设置，改放在插帧放大主表单「上传视频文件」正下方，标签为「保存视频」；旧值（设置缓存中已保存的合并前缀）在首次以新位置渲染时一次性迁移进表单参数，自定义保存路径不丢失。分段前缀 / 保留分段仍留在设置中。

## [0.31.0] - 2026-12-25

### Added

- **全局项目管理（标题后：新建项目 / 保存项目 / 打开项目）**：
  - 新建项目：服务端弹出 Windows 原生文件夹选择框选项目保存目录，项目目录下自动建立 `images/`、`audio/`、`video/`、`_media/` 子目录；同时清空所有模块页面资源并立即写入初始 `xiaoneng_project.json`。
  - 保存项目：把全部模块状态（图像/音频/插帧参数与预设提示词、视频时间线 `timeline_data` 与节点控件、故事看板选择、已导入素材等）写入 `<项目目录>/xiaoneng_project.json`；视频引用的素材自动复制到 `<项目目录>/_media/`，故事看板备份到 `<项目目录>/storyboard/`。
  - 打开项目：自动清空所有页面现有资源，读取项目快照并还原素材（复制回 ComfyUI input）、视频状态、生成模块参数与预设提示词、故事看板，并自动进入故事看板首页。
  - 后端新增 `director_project_api.py`（`/xiaoneng-director/project/*`、`/xiaoneng-director/storyboards/*`）；活动项目目录通过 `folder_paths.set_output_directory()` 接管 ComfyUI 输出目录，重启后自动恢复，所有模块保存路径跟随项目目录；各模块产物落盘到项目内的 `images/`、`audio/`、`video/` 子目录。
- **故事看板模块**（新模块第一位，启动默认进入）：读取 xiaoneng-duanju 技能构建时写入 `~/.xiaoneng-director/storyboards/<id>/` 的 `board.html` 与 `storyboard.json`，在导演台内嵌显示；隐藏 MiniMax H3 Image 资产图标签并把导航序号重排为 00~06；在 Moss 资产图、Qwen 资产图、音色参考提示词页注入「导出提示词」按钮，按顺序导出到图像生成（moss 图像 / Qwen2.1 图像）与音频生成（自定义音色）。
- **图像 / 音频生成模块预设提示词区**：上半部分为「预设提示词」（每个资产/音色一个提示词框，右下角「+」按钮点击后把提示词填入正向提示词/提示词输入框，并把保存名称改为该提示词名称），下半部分为「生成结果」；生成资产按提示词名称保存（打开项目时自动落到项目 `images/` / `audio/` 子目录）。
- **视频成片自动命名**：打开项目后，单段输出命名 `video/S01`、`video/S02`…，多段输出按段范围命名 `video/S01-S05`。

### Changed

- **模块顺序调整**：故事看板 → 图像生成 → 音频生成 → 视频生成 → 插帧放大；启动后首先进入故事看板。
- **视频生成「新建项目」改名「刷新页面」**：按钮文案、悬停提示、确认弹窗与中英文 locale 同步改为刷新页面语义（清空当前视频页面的时间线/素材/提示词，不影响已保存项目）。
- **xiaoneng-duanju 技能看板构建 (`build_board.py`)**：生成 `00_新管线工作台.html` 的同时，自动写出 `storyboard.json` 与 `board.html` 到导演台故事看板共享目录，因此无需先打开导演台也会被挂载（两份技能副本均已同步）。

## [0.30.5] - 2026-12-24

### Changed

- **顶栏「引擎已连接」「队列空闲」状态胶囊移到左侧**（用户指令）：由 `.xnd-spacer` 右侧改到品牌与模式切换之后、弹性空白之前，并取消文字省略号，确保后面文字完整显示。

## [0.30.4] - 2026-12-24

### Changed

- **打开软件时不自动播放成片视频**（用户指令）：`showFinalVideo(entry, options)` 支持 `options.autoplay=false`，独立工作台的 `showFinalVideo` 包装层强制传入该选项，因此启动载入/轮询到成片时仅显示首帧暂停状态，需用户点击播放器 ▶ 才播放；原节点 `autoplay` 控件值保持不变。

## [0.30.3] - 2026-12-24

### Added

- **「高清采样步数」后新增「启用lora」复选框**（用户指令）：选中时生成视频使用「设置」里配置的 LoRA 加载链；未选中时即使设置里已添加 LoRA，提交前临时清空导演台节点 `lora_stack` 控件，使本次生成不加载任何 LoRA，提交后恢复原控件值，不影响设置内容。复选框状态随 `timeline_data` 持久化（默认不启用），中英文 locale 已补齐。

## [0.30.2] - 2026-12-24

### Changed

- **音频生成阶段进度改为 3 段**（用户指令）：音色克隆与自定义音色不再显示二采，改为「模型加载 / 生成进度 / 保存输出」；`xiaoneng_tts_nodes.py` 在两个节点执行的关键节点广播 `model_load` / `generate` / `save` / `done`（复用 `xiaoneng_image_progress` 通道）。前端 `STAGE_DEFS.audio` 按模式渲染 3 行。

## [0.30.1] - 2026-12-24

### Changed

- **生成阶段进度按模式区分，并给下方进度/日志区加 10px 间距**（用户指令）：
  - 插帧放大专用 5 段：模型加载 / 插帧进度 / 整合进度 / 放大进度 / 保存输出；`xiaoneng_video_nodes.py` 新增 `_emit_enhance_progress()`，在 RIFE VFI / CreateVideo / XB_LongVideoVSRUpscale / XB_BatchVideoMerge 前广播（复用 `xiaoneng_image_progress` 通道）。
  - 图像生成 4 段标签改为「模型加载 / 一采进度 / 二采进度 / 保存输出」，后端广播文案同步调整。
  - `.xnd-gen-foot` 增加 `margin-top:10px`，与上方表单框分离；阶段行按模式动态渲染，事件只在非视频模式下处理。

## [0.30.0] - 2026-12-24

### Changed

- **插帧放大页面布局重排 + 素材视频联动**（用户指令）：
  - 左列纵向：上传视频文件 → 生成阶段进度 → 生成日志（其它模式仍保持底部横向阶段/日志布局）。
  - 右列上下两块（各占约一半高度）：上半「素材视频」、下半「生成结果」。
  - 视频生成模块产生的新成片通过 `pushSourceVideo()` 自动传入「素材视频」（持久化在 `localStorage["xnd.gen.sourceVideos.v1"]`）；双击素材视频卡片弹出大播放器，点卡片「+」将视频经 `/view` → `/upload/image` 复制到 input 目录并自动写入插帧放大的「上传视频文件」下拉。

## [0.29.3] - 2026-12-24

### Changed

- **插帧放大表单只保留「上传视频文件」，其余 38 项全归「插帧放大设置」**（用户指令）：设置框分 4 个子区——模型加载 4 项（RIFE ckpt / UNET / 精度 / VAE）、视频加载与插帧 16 项、放大与保存 11 项、清理与提示音 7 项；视频文件上传控件保留在表单首栏。

## [0.29.2] - 2026-12-24

### Changed

- **自定义音色表单精简为 4 项并改中文名，其余参数归「自定义音色设置」**（用户指令）：表单保留「台词」（`text`）、「提示词」（`instruct`）、「台词语言」（`language`）、「保存音频」（`save_prefix`）；其余 11 项归入设置弹窗新增的「自定义音色设置」框（「模型与种子」6 项：repo_id / source / precision / attention / local_model_path / seed；「清理与提示音」5 项）。

## [0.29.1] - 2026-12-24

### Changed

- **音色克隆表单精简为 4 项并改中文名，其余参数归「音色克隆设置」**（用户指令）：表单保留「台词」（`text`）、「参考音色」（`reference_voice`，含上传按钮）、「种子」（`seed`）、「保存音频」（`save_prefix`）；其余 6 项（`download_from`、内存/显存清理 2 项、提示音 3 项）归入设置弹窗新增的「音色克隆设置」框（「音频克隆参数」子区）。
- 同时修复设置面板中同名字段（如 `clean_ram` / `sound_mode`）跨模块回填时 `modal.querySelector` 命中第一个分区的串区问题，改为限定在当前分区内查找控件。

## [0.29.0] - 2026-12-24

### Added

- **图像生成三个模块下方新增「生成阶段进度」与「生成日志」**（用户指令，尺寸与要求参考视频生成）：
  - 阶段进度框 250px 宽、4 行（模型加载 / 一采生成 / 二采放大 / 保存输出），复用视频同款 `.m3td-gen-stage` 样式与待机/进行中/完成状态；参考生图为单段管线，无二采时该行标「跳过」。
  - 生成日志 168px 高、可上下拖动调整（110–520px），含时间戳/标签/消息/耗时行、一键清空、完成时间与总耗时/阶段耗时汇总，并持久化到 `localStorage["xnd.gen.runlog.v1"]`。
  - 后端 `xiaoneng_image_nodes.py` 新增 `_emit_image_progress()`，在三个图像节点执行的关键阶段通过独立 WebSocket 通道 `xiaoneng_image_progress` 广播（best-effort，不影响生成），与视频的 `minimax_h3_timeline_progress` 互不干扰；前端同步订阅执行开始/成功/错误/中断事件。

## [0.28.7] - 2026-12-24

### Changed

- **moss 图像与参考生图按 Qwen2.1 的表单精简规则调整，其余参数全部归入各自设置**（用户指令）：
  - `moss 图像` 表单同 Qwen2.1 的 7 项与顺序（比例 / 分辨率 / 正向提示词 / 负向提示词 / 一采种子 / 二采种子 / 图像命名），其余 41 项归入「moss 设置」（模型加载 10 + 生成控制 24 + 清理与提示音 7）。
  - `参考生图` 表单第一栏为「上传参考图」（`image` 下拉 + 上传按钮），随后为比例 / 分辨率 / 正向提示词 / 负向提示词 / 种子 / 图像命名（该节点无二采种子），其余 24 项归入「参考生图设置」（模型加载 6 + 生成控制 13 + 清理与提示音 5）。
  - 三个模块设置框统一为「Qwen2.1 设置」「moss 设置」「参考生图设置」，均含模型加载 / 生成控制 / 清理与提示音三个子区；后端字段与默认值不变。

## [0.28.6] - 2026-12-24

### Changed

- **Qwen2.1 生成表单 7 项按指定顺序排列并改为纯中文标签**（用户指令）：比例 → 分辨率 → 正向提示词 → 负向提示词 → 一采种子 → 二采种子 → 图像命名；隐藏原来的英文字段名代码显示，后端提交字段名不变。前端改动，刷新页面即生效。

## [0.28.5] - 2026-12-24

### Changed

- **Qwen2.1 的 `sigmas` 与全部高级参数移入「Qwen2.1 设置」，设置里显式分出「生成控制」分组**（用户指令）：
  - 原因查明：此前 `sampler_name`/`cfg` 及全部二采采样参数在节点 schema 里都标了 `advanced=True`，被折叠在表单底部的「高级参数」折叠区里，因此表单上看不到「生成控制」；现连同 `sigmas` 一并移出表单并归入设置中的「生成控制」子区。
  - 表单最终仅保留 7 项：正向/负向提示词、比例、像素、种子 `seed`/`seed2`、保存命名；「高级参数」折叠区不再出现。
  - 「Qwen2.1 设置」结构：模型加载（12 项）+ 生成控制（14 项：sigmas / multiple / text_resolution / sampler_name / cfg / 二采 9 项）+ 清理与提示音（7 项）。

## [0.28.4] - 2026-12-24

### Changed

- **Qwen2.1 生成表单精简为 20 项，其余参数全归「Qwen2.1 设置」**（用户指令，按用户确认的范围）：
  - 表单保留：正向/负向提示词、比例 `aspect_ratio`、像素 `megapixels`/`multiple`、种子 `seed`/`seed2`、一采生成控制 `sigmas`/`sampler_name`/`cfg`、二采生成控制 `krea2_upscale_method`/`krea2_upscale_by`/`krea2_steps`/`krea2_cfg`/`krea2_sampler`/`krea2_scheduler`/`krea2_start_step`/`krea2_end_step`/`krea2_denoise`、保存命名 `save_prefix`。
  - 「设置」中的「Qwen2.1 图像 · 模型加载」改名为「Qwen2.1 设置」，内含「模型加载」（12 项）与「其他参数」（`text_resolution`、一采/整合后共 4 项内存显存清理、提示音 3 项）两个子区，控件按 `/object_info` 类型动态生成，提交时合并进节点 inputs。moss 与参考生图表单未动。

## [0.28.3] - 2026-12-24

### Changed

- **成片播放区下方三个冗余按钮删除**（用户指令）：「▶ 播放」（播放器内已有 ▶/❚❚ 控件）、「清除」、「↻ 最新成片」。保留「⛶ 全屏」按钮及播放器自带的播放/暂停、进度、静音、音量控件；内部 `clearFinalVideo()` / `toggleFinalPlayback()` 逻辑保留，不影响新成片替换与内部状态清理。前端改动，刷新页面即生效。

## [0.28.2] - 2026-12-24

### Changed

- **「拖动片段/播放头 · 边缘自动吸附 · 选区时长=生成时长」提示文字移到参考视频下方「未选中片段：…」所在的信息栏，紧跟其后**（用户指令）：不再占据成品播放区上方的时间线控制条；`renderInspector()` 的未选中/已选中片段两种状态均保留该提示，`.m3td-help` 样式改为左对齐、不强行撑满整行。前端改动，刷新页面即生效。

## [0.28.1] - 2026-12-24

### Changed

- **导演台的模型加载与参数汇总到「设置」里的一个框**（用户指令，与图像生成方式一致）：原 7 个分散分组（模型加载路径 / 种子 / 生成控制 / 低清预览 / 段间清理显存 / 视频输出 / 视频保存路径）及 LoRA 加载区合并为单个边框分区「导演台 · 模型加载与参数」，组内以小标题分区保持可读性。
- 导演台 4 个模型字段（扩散模型 / 文本编码器 / 视频 VAE / 音频 VAE）与图像模块一样支持手动输入、ComfyUI 模型文件自动补全、内嵌文件浏览器点选；新增「模型目录（默认 ComfyUI）」+ 浏览目录 / ComfyUI 默认（本地缓存 `xnd.standalone.directorModelRoot.v1`），「恢复默认」同步重置。
- `xiaoneng_model_api.py` 抽出公共 `resolve_model_path()`；`minimax_h3_finite_segments.py` 的 UNET / CLIP / VAE 加载改用该函数，支持绝对路径模型（与图像节点一致）。

## [0.28.0] - 2026-12-24

### Added / Changed

- **图像生成三个模块的「模型加载」移入顶栏「设置」，按模块分开，模型地址可手动选择（默认 ComfyUI 模型地址）**（用户指令）：
  - 生成表单不再显示任何模型加载字段（Qwen2.1 40→28 项、moss、参考生图同），提交时由设置中的模型地址/加载选项合并进单节点 inputs。
  - 「设置」新增三个独立分区：「Qwen2.1 图像 · 模型加载」「moss 图像 · 模型加载」「参考生图 · 模型加载」。每区含「模型目录」（默认 `__COMFYUI__` = ComfyUI 模型目录，支持浏览目录 / 一键恢复 ComfyUI 默认），以及该模块全部模型文件地址（UNET / CLIP / VAE / LoRA）和加载选项（weight_dtype / clip_device / cache_device / cache_dtype）。
  - 模型地址支持三种方式：直接输入、ComfyUI 模型文件自动补全（`<datalist>`）、内嵌文件浏览器手动点选（快捷根目录来自 `folder_paths`，并优先给出 ComfyUI 相对路径；目录外模型保存绝对路径）。设置保存在 `localStorage["xnd.gen.imageModels.v1"]`，「恢复默认」一并重置。
  - 后端新增 `xiaoneng_model_api.py`：`GET /xiaoneng-director/model-roots`、`GET /xiaoneng-director/model-browser?dir=...`；`xiaoneng_image_nodes.py` 新增 `_resolve_model_path()` 与 `_load_lora_model_only()`，支持绝对路径模型（ComfyUI 的 `folder_paths` 在 Windows 会剥离盘符，故需先处理绝对路径）。原有相对路径与工作流默认行为完全不变。

## [0.27.5] - 2026-12-24

### Changed

- **音频生成标签改名**（用户指令）：「TTS2 音色克隆」→「音色克隆」、「QwenTTS 自定义音色」→「自定义音色」。同步修改 `js/director_generation.js` 模式标签、`__init__.py` NODE_DISPLAY_NAME_MAPPINGS、`xiaoneng_tts_nodes.py` 两个节点的 display_name（「小能·音色克隆」/「小能·自定义音色」）及 `js/director_audio_preview.js` 头注释。节点 id 不变，已保存工作流不受影响。

### Verified

- 逐参数核对 `user/default/workflows/2.音色生成.json` 与 `xiaoneng_VoiceGen`：**全部一致，无差异**。Qwen3Loader（repo `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` / ModelScope / bf16 / auto / 本地路径 `E:\models\Qwen3\Qwen3-TTS-12Hz-1.7B-VoiceDesign`）、Qwen3VoiceDesign（text「我是旁白参考音频」、instruct 英文描述逐字符相同、language Chinese、seed 620835436593296 随机化）、SaveAudioAdvanced（`audio/ComfyUI` / flac）、XB_VRAM_Cleanup true/true、PlaySound always/1/notify.mp3。

## [0.27.4] - 2026-12-24

### Changed

- **图像生成标签「参考生图（四视图）」改名为「参考生图」**（用户指令）。仅 `js/director_generation.js` 的模式标签；节点 display_name 本就是「小能·参考生图」，未动。前端改动，刷新页面即生效。

### Verified

- 逐参数核对 `user/default/workflows/Krea2 四视图 v2.json` 与 `xiaoneng_ReferenceImageGen`：**全部一致，无差异**。一采链：ResolutionSelector 3:4 / 2MP / 倍数 8、LoadImage `images (3).jpg`、ImageResizeKJv2（宽高取 ResolutionSelector 输出 / lanczos / resize / pad 0,0,0 / center / divisible_by 2 / cpu）、UNETLoader Krea2-AingmixKrea2Kroma_v10 + default、LoraLoaderModelOnly QuadView_krea2_v1 ×1.2、VAELoader qwen_image_vae、CLIPLoader qwen3vl_4b_fp8_scaled + krea2 + default、VAEEncode→source_latent、Krea2EditGroundedEncode 正向（中文四视图提示词逐字符相同含尾部空格 / grounding_px 0 / system_prompt ""）与负向（空串 / 固定 768）、EmptySD3LatentImage 16ch/8x batch 1、Krea2EditModelPatch ref_boost 1 / ref_boost_a 1 / fit_mode fit、KSampler 8 步 / cfg 1 / euler / simple / denoise 1 / 种子随机化、SaveImage `krea2_identity_edit`、XB_VRAM_Cleanup true/true、PlaySound always/1/notify.mp3。

## [0.27.3] - 2026-12-24

### Fixed

- **`xiaoneng_Moss` 二采正向条件与参考工作流不一致**（用户要求逐参数核对 `user/default/workflows/1.MOSS-Image.json` 后发现，与 0.27.2 的 Qwen 修复同款）：原工作流 Krea2 二采链的 `CLIPTextEncode`（#75）`text` 为**空字符串**，整合节点却把用户提示词传进 `_krea2_refine()`。现改为传空串，与工作流一致。
- 同次核对确认其余全部参数一致：一采（16:9 / 2MP / 倍数 **16**、`Moss-dirtyMoss_int8_convrot` + default、`qwen3.5_9b_int8_convrot` + moss_image + default、`flux2-vae_small`、SpectrumMOSSImageAdaptive 九项控件值 7/1/1/2/2.0/0.5/main_device/1/0.75、KSampler 25 步 / cfg 2.5 / er_sde / simple / denoise 1、负面提示词含尾部双换行逐字符相同、种子每次随机、latent 128ch/16x 与核心 EmptyLatentImage+`fix_empty_latent_channels` 校正等价）；二采（Krea2 三模型、bicubic×1.2、8 步 / 1.0 / er_sde / beta / start 4 / end 99、add_noise enable + leftover disable、种子随机化）；尾部（保存前缀、两次 XB_VRAM_Cleanup true/true、提示音 always/1/notify.mp3）。工作流一采后另挂的 `easy cleanGpuUsed` 由整合节点的 `_cleanup_vram`（unload + gc + soft_empty_cache）功能覆盖，无参数可对齐。

## [0.27.2] - 2026-12-24

### Fixed

- **`xiaoneng_Qwen2.1` 二采正向条件与参考工作流不一致**（用户要求逐参数核对 `user/default/workflows/1.Qwen image 2.1.json` 后发现）：原工作流 Krea2 二采链的 `CLIPTextEncode`（#519）`text` 为**空字符串**（纯图像驱动细化），整合节点却把用户提示词传进了 `_krea2_refine()` 作为二采正向条件。cfg=1.0 时负向条件数学上不起作用，但正向条件直接决定细化方向，故出图行为与工作流不同。现改为传空串，与工作流完全一致（`xiaoneng_Moss` 不在本次核对范围，保持原样）。
- 同次核对确认其余全部参数一致：一采（16:9 / 2MP / 倍数 8、`qwen_image_2.1_turbo_bf16` + default、`qwen3vl_8b_int8_convrot` + qwen_image + default、`qwen_image_2.1_vae_bf16`、negative ""、resolution 1024、ManualSigmas 8 步表逐字符相同、euler、CFG 1.0、QwenImage21Cache auto/default、种子每次随机、latent 64ch/16x 与核心 EmptyLatentImage+`fix_empty_latent_channels` 校正等价）；二采（Krea2 三模型、bicubic×1.2、8 步 / 1.0 / er_sde / beta / start 4 / end 99、add_noise enable + leftover disable、种子随机化）；尾部（保存前缀 `Krea2-2ST-%date:yyyyMMddhhmmss%`、两次 XB_VRAM_Cleanup true/true、提示音 always/1/notify.mp3）。

## [0.27.1] - 2026-12-24

### Fixed

- **提示词框内滚动条出现后鼠标滚轮无法滚动**（用户反馈，0.27.0 的后续修复）。两处吞滚轮的监听器：
  - `js/director_standalone.js` `installIndependentWheel()`：外壳捕获阶段用**固定选择器列表**匹配 `.m3td-segments` 等容器，`stopPropagation + preventDefault` 后手动滚 `target.scrollTop`。0.27.0 把 segments 改成 `overflow:hidden` 后，手动滚它无效，且 stopPropagation 挡住滚轮到达内层提示词框。改为从事件目标向上找第一个**真正可滚动**（overflow auto/scroll 且内容超出）的祖先手动滚动；时间线视口仍走横向滚动特例。
  - `js/minimax_h3_timeline_director.js` `forwardWheelEvent()`：只认 `textarea`，contenteditable 提示词框不匹配 → 一律 `preventDefault` 转发给画布缩放。增加同样的"可滚动祖先"检查：滚轮落在可滚动容器内时直接放行（返回 false，不 preventDefault），时间线视口/舞台除外（滚轮仍归画布缩放）。

### Verified

- 无头浏览器实测（CDP，真实页面派发 WheelEvent）：长提示词下对提示词框发 deltaY=300 的滚轮事件，`scrollTop` 实际推进 **300px**（修复前为 0）；时间线视口与右列在无溢出时行为不变。
- 两个 JS 文件经 `node --check` ESM 解析通过。

## [0.27.0] - 2026-12-24

### Changed

- **「分段时间与提示词」的滚动条移进提示词框，分段标题/标签常驻可见**（用户指令：把区块右侧滚动条转移到提示词框内，提示词框缩到屏幕可见，超出部分在框内滚动，这样段落按钮不会因滚动条消失）。
  - 此前是**反过来的**：`.m3td-segments` 负责滚动，`.xnd-prompt-rich` 用 `overflow:visible` + `min-height:clamp(120px,16vh,200px)` 随内容长高 —— 提示词一长，整块被撑高，右侧长出滚动条，一滚动「运行 第 N 段」标签和「本段提示词」标题就滚出视野。
  - 现在：`.m3td-segments`（时间线模式）改为 `overflow:hidden` + flex 列，分段列表与段卡片依次 `flex:1 1 auto; min-height:0`，剩余高度一路传到提示词框；`.xnd-prompt-rich` 改为 `flex:1 1 auto; max-height:100%; overflow-y:auto`，**高度永远不超过可见区域，超出部分在框内滚动**。
  - 用 `:has(.m3td-prompt-label)` 限定作用域：只有带提示词框的时间线模式才改成新行为；「按提示词分配」模式（多张分段卡片、无提示词框）仍由 `.m3td-segments` 自己滚动，不受影响。

### Verified

- 无头浏览器实测（CDP）：
  - 长提示词（40 行）场景：`.m3td-segments` `scrollHeight == clientHeight`、`scrollable:false`（**外层无滚动条**）；`.xnd-prompt-rich` 高 422px、内容 `scrollHeight=808 > clientHeight=420`、`scrollable:true`（**框内滚动条出现**）；分段标题、「运行 第 1 段」标签、头部控件全部在可视区内。
  - 空提示词场景：提示词框占满可用空间（422px），外层同样不滚动。
  - 两种分段模式对照：时间线模式 `segments.overflowY=hidden` + `rich.overflowY=auto`；按提示词分配模式 `segments.overflowY=auto`（保持原行为）。
- 7 个 JS/MJS 文件经 `node --check` 以 ESM 解析全部通过。

## [0.26.0] - 2026-12-24

### Changed

- **「@ 引用素材」按钮从分段提示词框下方移到「导出方式」选项后面**（用户指令）。
  - `js/director_standalone.js` 的 `xndBindPromptEditor()`：按钮不再 append 到提示词编辑器的 wrap，而是挂进 `.m3td-segment-head` 的末尾（紧跟「导出方式」下拉框），尺寸改为 22px 高的小按钮，与头部其它控件协调；同时补上 pointerdown/keydown/keyup/wheel 的 `stopPropagation`，避免事件冒泡到画布。
  - 换分段时先移除旧按钮再挂新的（时间线模式下同一时刻只显示一个分段，所以任何时候只有一个按钮，始终对应当前分段的编辑器）。

### Fixed

- **独立工作台只占屏幕约 44%，右侧一大片空白**（视口 1898px 时工作台仅 840px 宽，中列被压到 238px，分段头部因此挤成两行）。
  - 根因在 `js/minimax_h3_timeline_director.js`：面板尺寸钉定逻辑取 `this.root.closest(".dom-widget") || this.root.parentElement`。独立工作台里面板已被搬进 `.xnd-main`（主区），`closest(".dom-widget")` 落空后回退到 `parentElement` —— 也就是**主容器**，于是把节点宽度（`node.size[0] - 20` = 840px）带 `!important` 钉到了主区上。
  - 修复：宿主位于 `#xnd-shell` 内（独立工作台）时不做尺寸钉定，只对真正的 `.dom-widget` 节点宿主生效 —— 经典模式（画布内节点）行为完全不变。
  - 配套加固：`js/director_standalone.js` 新增 `xndPinMainWidth()`，在每轮自愈中摘掉 ComfyUI 异步写回主区的内联 `width`/`min-width`（样式表里的 `!important` 压不过带 `!important` 的内联值，只能由 JS 定期清理），并给 `.xnd-main` 补上显式的 `width:100% !important; min-width:0 !important`。
  - 修复后主区撑满窗口，中列由 238px 变为自适应（1fr），时间线与分段词区域获得完整可用宽度。

### Verified

- 无头浏览器实测（CDP）：修复后 `.xnd-main` 宽度由 840px 变为视口全宽 1898px，`.xnd-workspace` 同步撑满；「@ 引用素材」按钮实测位于「导出方式」下拉框**右侧同一行**（按钮 x=623 vs 下拉框右边缘 611，y 均为 358/360），提示词框下方已无残留按钮（`totalAtBtns=1`、`atBtnInWrap=[false]`）。
- 7 个 JS/MJS 文件经 `node --check` 以 ESM 解析全部通过。

## [0.25.0] - 2026-12-24

### Fixed

- **成片播放区"视频加载不出来"（视频其实一直在播，却只露出 2 像素）**：右列 `.m3td-preview` 用的是 `grid-template-rows: auto auto minmax(0,1fr)`，而监看（190px）+ 阶段进度（134px）已超出右列可用高度，第三行 `minmax(0,1fr)` 的下限是 0 → 成片区容器被压到 **22px**，其内的 `.m3td-final-screen` 再被 `flex-shrink:1` 压到 **2px**。视频正常解码、正常推进时间轴，却因为只有 2px 高而完全看不见（用户描述为"生成后播放区没有加载进来"）。
  - 修复：右列改为**整列纵向滚动**（`overflow-y:auto`），`.m3td-preview` 改用 flex 列 + 子项 `flex:none`，按内容高度排布，装不下就滚动而不是压扁；`.m3td-final-screen` 显式 `flex:none; height:190px`。
  - 同时把**成片播放区置顶**（`order:0`，监看 `order:1`，阶段进度 `order:2`）——生成完成后第一眼就能看到成片，而不是要往下翻。
- **成片音量默认为 0（等于静音）**：音量偏好读取时 `Number(localStorage.getItem(...))` 在**没有保存记录**时得到 `Number(null) === 0`，被当作合法音量写进 `video.volume`，于是成片永远无声。修复为先判空（`raw !== null && raw !== ""`），无记录时用默认音量 1。
- **成片加载只认 `/history`，服务端重启后成片永远找不到**：ComfyUI 的 history 只存在内存，重启即清空，而成片文件还在输出目录里。现改为**三级兜底**：`/history`（本次会话刚生成）→ `localStorage`（本机记住的最后一个成片）→ **后端扫输出目录**（新增 `GET /minimax_h3_timeline/latest_video`，跨重启有效）。`/history` 查询窗口也从 `max_items=12` 提到 64，避免成片被挤出。
- **有声自动播放被浏览器拦截时静默失败**：改为在状态栏明确提示"浏览器拦截了有声自动播放，请点 ▶ 播放"。

### Added

- **成片播放控制条：播放/暂停、时间、进度拖动、静音、音量调节**（此前成片只有"播放/清除"两个按钮，既无音量也无法拖动进度）。
  - 控制条放在 `.m3td-final-screen` **内部**，因此**全屏时随视频一起放大**，全屏下同样具备播放/暂停与音量调节（此前全屏只有画面、没有任何控件）。
  - 音量偏好记入 `localStorage`（`xnd.finalVolume`），跨会话保留；静音按钮与音量滑块双向联动；进度条随 `timeupdate` 刷新、拖动时暂停跟随、松手恢复。
  - 换片/清空时复位进度与时间显示。

### Verified

- **新增无头浏览器端到端验证能力**：用 Chrome DevTools Protocol（Node 24 内置 WebSocket）驱动无头 Chrome，在真实时间下（不使用 virtual-time）打开 `/xiaoneng-director`、在 iframe 内创建导演台节点、等待面板挂载，再读取 DOM/几何/媒体状态并截图——本次三个问题均由此定位与复验。
- 实测数据：成片 `ComfyUI_00045_.mp4` 自动载入并**自动播放**（`readyState=4`、`duration=38.23`、`1280×736`、`currentTime` 持续推进、`error=null`）；音量滑块写入 `volume=0.4` 生效；静音按钮 `🔇`↔`🔊` 双向切换正确；`video.volume` 初始值由 0 修正为 **1**。
- 全屏实测：真实鼠标点击「⛶ 全屏」→ `document.fullscreenElement === .m3td-final-screen`，视频 `800×460` 铺满，控制条 `800×54` 贴底可见，`❚❚`/进度条/音量滑块均在（先前该按钮在 iframe 内因缺用户激活而报 Permissions check failed，属测试方式限制；iframe 的 `allow="... fullscreen ..."` 本身是齐备的）。
- 布局实测：`.m3td-final-screen` 高度由 **2px 恢复为 190px**，`video` 高 188px，控制条高 33px，成片区容器 276px。
- 服务端复核：`/view` 返回 `200 / video/mp4 / Accept-Ranges: bytes`，Range 请求返回 `206`，文件头 `ftyp isom` 合法，ffprobe 复核 h264 1280×736 / 30fps / 1147 帧 / 38.233s —— 文件与服务端均无问题，问题纯在前端布局与状态管理。
- 新增后端路由 `GET /minimax_h3_timeline/latest_video` 实测返回 `{"filename":"ComfyUI_00045_.mp4","subfolder":"video","type":"output","size":14854596,"modified":"2026-12-24 10:26:34"}`；扫描逻辑单测通过（取到输出目录最新视频且 subfolder 正确）。

## [0.24.0] - 2026-12-24

### Changed

- **图像生成 / 音频生成 / 插帧放大模块的「生成」按钮撤除，运行与停止全部收归顶栏全局按钮**（用户要求：「都用全局运行按钮统一管理了」）。
  - `js/director_generation.js` 移除生成面板头部的 `▶ 生成` 按钮（`.xnd-gen-run`）及其全部配套逻辑（`runBtn` 引用、按钮点击绑定、表单渲染期的按钮禁用、`.xnd-gen-run` 样式一并退场）。
  - 模块内的**运行锁定提示**改为面板头部的一枚状态标签 `.xnd-gen-lock`：别的模块在跑时显示「运行中（其它模块）· 请用顶栏停止」，本模块在跑时隐藏（生成进度仍显示在状态栏）。切换模块不会解锁，与顶栏运行锁一致。
  - 模块的生成/停止改由顶栏驱动：`xndGlobalRun()` 按当前模块委派到 `generationCtl.run()`；顶栏「■ 停止」在全局 `interrupt + clear` 之前先调用 `generationCtl.stop()`，让当前模块能立刻收尾（排队中的任务走 `POST /queue {delete:[prompt_id]}` 精确删除，不牵连其它任务）。

### Fixed

- **撤除模块内停止按钮后的收尾空洞**：任务还排在队列里时被顶栏「停止」清掉，并不会触发 `execution_interrupted`（该事件只在**正在执行**时广播），生成模式的前端会一直轮询 `/history` 直到 **45 分钟超时**才判定失败。现新增「任务消失检测」：轮询时若 `/history/<prompt_id>` 无记录、且 `/queue` 里也查不到该 id（提交超过 5 秒的宽限期后），即判定任务已被取消并立即退出等待，状态栏提示「任务已被取消（已从队列移除）」。

### Removed

- 生成面板头部的「▶ 生成」按钮与 `.xnd-gen-run` 样式（改由顶栏「▶ 运行」统一驱动）。

### Verified

- 7 个 JS/MJS 文件经 `node --check` 以 ESM 解析全部通过；`director_generation.js` 内 `runBtn` / `gen-run` / `paintRunBtn` 残留引用为 0。
- 真机验证「任务消失检测」所依赖的服务端行为：提交 A（执行中）与 B（排队中）→ B 在 `/queue` 中、`/history` 无记录（前端判定"仍在队列"）→ 执行 `interrupt + clear` → B 既不在 `/queue` 也不在 `/history`（前端判定"已取消"并退出等待）→ 队列确认清空。全部通过，测试产物已清理。

## [0.23.0] - 2026-12-24

### Added

- **顶栏成为唯一的全局控制中枢：取消红色 ✕，「▶ 运行 / ■ 停止」上提为全局唯一一对按钮**（用户反馈：点红色 ✕ 提示关闭但实际关不掉；四个模块各有一套运行入口、状态互不相通）。
  - **移除顶栏红色 ✕ 按钮**（`data-action="close"` 与其样式一并退场）。关闭导演台窗口请用窗口原生 × 或 Alt+F4。
  - **顶栏「▶ 运行」**：按当前所在模块委派——视频生成 → 运行导演台工作流（`app.queuePrompt`）；图像 / 音频 / 插帧放大 → 运行该模块的生成任务。视频模式原先插在工具条里的「▶ 运行」按钮**不再插入**，运行器改为注册在 `ui.__xndRunner` 供顶栏调用，全局只有这一个运行入口。
  - **顶栏「■ 停止」**（v0.22.0 已有）保持全局语义：任何页面点它都能停掉当前正在跑的任务；停止后释放全局运行锁。
  - **跨模块运行锁定**：视频页点了运行，切到图像 / 音频 / 插帧放大页时，这些模块的生成按钮保持锁定（禁用并显示「运行中（其它模块）」），直到任务真正结束或被停止。
  - **状态文字 + 进度条上提**：原在导演台工具条里的 `.m3td-status`（初始文案「就绪」）与 `.m3td-progress` 被**搬运**（不克隆）到顶栏「队列空闲」药丸之后，切到任何模块都可见；面板内 `setStatus(message, progress)` 绑定照旧生效。
  - 新增共享模块 `js/xnd_global.mjs`：全局运行状态中枢（纯状态 + 广播，不碰 DOM），`director_standalone.js` 与 `director_generation.js` 共同 import，彻底摆脱 window 全局变量。
    - `setGlobalBusy(busy, source, label)` / `isGlobalBusy(queueBusy, count)` / `onGlobalChange(fn)` / `releaseIfQueueIdle(queueBusy)`。
    - 解锁采用「队列先忙后空」判定：提交瞬间队列尚未反映时不会误解锁；任务结束后队列转空自动释放本地锁。
    - 任务正常结束由 `execution_success` 事件释放；被中断由 `execution_interrupted` 释放；生成模块自身在 `finally` 里释放。
  - 运行/停止按钮的可用状态统一由 `xndPaintGlobalButtons()` 维护（本地标志 + 服务端队列双保险，别处提交的任务也会让运行键锁定、停止键可用）。

### Removed

- 顶栏红色 ✕「关闭导演台窗口」按钮（`window.close()` 在 Edge Beta 的 app 窗口里常被浏览器拦截，用户反馈"点了没反应"）；原「关闭确认弹窗」相关代码保留但不再有入口。

### Verified

- 7 个 JS/MJS 文件经 `node --check` 以 ESM 解析全部通过。
- 新增共享状态机单测 24 项断言全部通过，覆盖用户描述的核心场景：视频模块置忙后，图像 / 音频 / 插帧三个模块各自读到的 `locked` 均为 `true`；提交瞬间队列未忙不误解锁；队列先忙后空自动解锁并清空 source/label；订阅者异常不影响其它订阅者。
- 服务器实测下发 `GET /extensions/xiaoneng-director/xnd_global.mjs` → 200 / `Content-Type: text/javascript`（与既有 `segment_windows.mjs` 一致），导出 `setGlobalBusy` 等符号完整。

## [0.22.0] - 2026-12-24

### Added

- **停止按钮：顶栏全局急停 + 生成面板模块级停止**（用户反馈「只有生成没有停止」，并确认原有红色 ✕ 只是关闭入口）。
  - 现状澄清：顶栏红色 ✕ 是「关闭导演台窗口」，点开后弹出确认框；框内的「停止任务并关闭」才是停止，且实现只有 `POST /interrupt` + `POST /queue {clear:true}`——两者都是 **ComfyUI 服务端全局接口**，不区分视频/图像/声音/插帧哪个模块提交的，一按就全停，还会顺带关掉窗口。
  - 新增 `js/director_standalone.js` 顶栏「■ 停止」按钮（设置键右侧、红色 ✕ 左侧）：全局急停，**不关闭导演台窗口**；空闲时自动置灰，仅在有排队/运行任务时可用（由 `bindStatus` 的 `paintQueue` 同步）。
  - 新增 `js/director_generation.js` 生成面板内模块级停止：生成中「▶ 生成」按钮就地变成红色「■ 停止」。
    - 任务仍在**等待队列**里 → `POST /queue {delete:[prompt_id]}` 精确删除该条，**其它模块与其它排队任务不受影响**（ComfyUI `server.py` 支持 `delete`）。
    - 任务已在**执行** → ComfyUI 服务端不提供单任务中断，只能 `POST /interrupt`（如实提示"该任务正在执行，已被中断"）。
  - 停止后立即复位按钮（`▶ 生成`）、清 `currentPromptId`、状态栏给出结果说明（区分"队列移除"与"执行中被中断"）。

### Fixed

- **`execution_interrupted` 事件此前无人监听**：被 `/interrupt` 中断后，生成模式的前端会一直轮询 `/history` 直到 **45 分钟超时**才判定失败，用户看不到任何反馈。现两个文件都监听该事件（ComfyUI `execution.py:793` 在 `InterruptProcessingException` 时广播，带 `prompt_id`/`node_id`/`node_type`）：
  - `js/director_generation.js`：命中当前 `prompt_id` 即置停止标记，等待循环在下一轮立即退出，状态栏提示「任务已被中断（可能是顶栏停止或关闭弹窗的停止操作）」，不再傻等。
  - `js/director_standalone.js`：运行日志记一条「中断」并刷新队列状态，避免顶栏一直显示"生成中"。

### Verified

- 四个 JS 文件经 `node --check` 以 ESM 解析全部通过。
- ComfyUI 源码复核：`server.py:1256-1260` 支持 `POST /queue {"delete":[prompt_id]}` 精确删除等待中的任务；`execution.py:786-793` 确认中断时广播 `execution_interrupted`（含 `prompt_id`），前端据此精准判定是不是自己那个任务。
- `POST /queue {"clear":true}`（server.py:1253）与 `POST /interrupt` 的全局语义保持不变，顶栏停止与旧「停止任务并关闭」行为一致。
- **真机端到端实测**（对运行中的 ComfyUI 提交 A、B 两个真实 KSampler 任务）：A 进入 running、B 停在 pending → `POST /queue {"delete":[B]}` 后 **B 从队列消失、而 A 仍在 running 未受影响**（精确删除不牵连其它任务）；随后 `POST /interrupt` → running 由 1 变 0；再 `POST /queue {"clear":true}` → pending/running 均为 0。三条路径全部验证通过，测试产物已清理。

## [0.21.0] - 2026-12-24

### Added

- **设置面板「恢复默认」按钮**：一键把所有设置项重置回节点 schema 默认值，并清除本地缓存（此前改错只能逐项手改）。
  - `js/director_standalone.js` 新增 `resetSettingsToDefaults()`：实时拉取 `/object_info/MiniMaxH3TimelinePlanner` 的 `input.required[*][1].default` 作为权威默认值，逐项写回节点 widget（含 `widget.callback` 触发与 `setDirtyCanvas`），并对不在 schema 里的 `control_after_generate` 单独回退到 `randomize`。
  - LoRA 加载区一并清空（隐藏字段 + 行 DOM + 节点 widget）；`timeline_data` 等分段配置**不在**设置项白名单内，重置不会动用户已排好的分段。
  - 底部按钮组重排为「恢复默认 / 完成」（新增 `.xnd-settings-actions`），重置后提示条显示已恢复项数。
- **生成错误醒目横幅**：`execution_error` 原先只写进运行日志，屏幕上看不到；现在在顶栏下方弹出红色横幅（错误摘要 + 「复制」+ 关闭）。
  - 新增 `xndShowError()` / `xndFallbackCopy()`；复制优先 `navigator.clipboard`，不可用时回退 `execCommand("copy")` 临时 textarea。
  - 独立页的 `execution_error` 监听（`installRunLog`）同步接入横幅，与生成模式内的错误捕获并存。
- **顶栏生成实时计时**：队列状态药丸从「生成中 · 队列 N」改为「生成中 M:SS · 队列 N」，本轮生成起算（忙→闲时归零，下一轮重新计时），每秒重绘，不额外增加 `/queue` 轮询频率。
- **素材库名称搜索过滤**：左栏素材区上方新增搜索框，按名称过滤图片/音频卡片并在输入时显示「命中/总数」。
  - 过滤状态由 `MutationObserver` 跟踪，`renderAssets()` 重绘（增删素材、拖拽排序）后自动重新应用，不丢过滤。
- **成片预览加载态 + 失败重试**：预览视频加载中显示转圈遮罩，加载失败显示「预览加载失败」并提供「重试」按钮（`v.load()` 重新拉流）。
  - `js/director_video_preview.js` 新增并导出 `setVideoOverlay()` / `hookVideoOverlayEvents()`，遮罩盖在视频父容器（`.m3td-final-screen` 已是 `position:relative`）上，不拦截鼠标，只有重试按钮可点。
  - `js/director_standalone.js` 新增 `installFinalVideoOverlay()`：给独立工作台的 `.m3td-final-video` 挂上同一套遮罩，并包装 `showFinalVideo` 以在每次推片后同步状态（面板重绘导致 video 元素被替换时自动重挂）。

### Fixed

- 预览遮罩初版有个致命前置条件：`setVideoOverlay()` / `hookVideoOverlayEvents()` 都要求视频元素已有 `__dirVideoPreview` 状态，否则直接返回——而独立工作台的成片 `<video class="m3td-final-video">` 从不经过 `setupDirectorPreview()`（那管的是 ComfyUI 节点内的视频），遮罩因此永远不生成。现改为两者在缺状态时自行补 `{src:"",autoplay:null}`，两条路径都能生效。

### Verified

- 四个 JS 文件（`director_standalone.js` / `director_video_preview.js` / `minimax_h3_timeline_director.js` / `director_generation.js`）经 `node --check` 以 ESM 解析全部通过。
- ComfyUI 重启后实测 `/extensions/xiaoneng-director/director_standalone.js` 下发内容含 `xnd-err-banner`、`xnd-asset-search`、`installAssetSearch`、`resetSettingsToDefaults`、`settings-reset`、`fmtElapsed`、`installFinalVideoOverlay`；`director_video_preview.js` 含 `hookVideoOverlayEvents`、`setVideoOverlay`、`xnd-vp-overlay`（UTF-8 中文正常）。
- `/object_info/MiniMaxH3TimelinePlanner` 复核：31 个 required 字段均带 `default`，含 `fps=24.0`、`steps=8`、`seed=0`，可作为「恢复默认」权威来源；`timeline_data` 不在设置白名单，重置不影响分段。
- 预览遮罩逻辑用最小 DOM mock 单测覆盖 20 项断言全部通过：loading 态建遮罩、canplay 隐藏、`readyState>=3` 不误报加载中、error 显示失败+重试、点重试调用 `v.load()` 并回到加载中、空 src 的 error 不误报、样式只注入一次。

## [0.20.10] - 2026-12-24

### Fixed

- **成片音画不同步根因修复：保存帧率 30fps 只重打时间戳、不做时基重采样**（用户报告 `ComfyUI_00045_.mp4` 音画不同步）。
  - 根因：H3 全链路按原生 24fps 时间轴工作（`H3_FPS=24`；分段帧数 124/192/107、39 帧重叠裁剪、逐段音频 `round(frames/24×sr)` 对齐、前端时间线 `fps:24`），但导演台 `fps` 控件复用核心 `CreateVideo` schema 的默认值 **30.0**，且该控件属于默认隐藏的 13 个高级控件、用户无从改起。`MiniMaxH3DirectorSaveVideo` 遂把 1147 帧按 `Fraction(30)` 顺序编码（无 24→30 重采样），comfy_api `save_to` 又把音频截断到 `ceil(44100/30×1147)=1,686,090` 采样 → 画面比声音快 25%（口型每过 1 秒领先 0.2 秒、线性累积），末尾约 9.56 秒音频被截掉；两条流总时长"恰好一致"（均 38.233s）掩盖了问题。
  - 修复① `minimax_h3_timeline_director.py`：`MiniMaxH3DirectorSaveVideo.execute` 编码前先按 `_h3_source_fps()`（惰性读取 `H3_FPS`，回退模块常量 `FPS=24`）到目标帧率做 `conformed_frame_indices` 最近邻重采样——帧率相同为恒等映射零开销，不同则复制/丢帧保持总时长，音频截断随之与重采样后帧数自然对齐，任意 fps 取值都不再错位。
  - 修复② `fps` 控件不再复用 `CreateVideo` 的 30.0 默认：新增 `_FPS_INPUT`（深拷贝后覆盖 `default=24.0` + 中文 tooltip 说明重采样行为），同时用于 `MiniMaxH3DirectorSaveVideo` 与 `MiniMaxH3TimelinePlanner` 两处 schema；`execute` 签名默认值同步 30.0→24.0。
  - 修复③ 前端 `js/director_standalone.js`：设置弹窗新增「视频输出」分组，暴露 `fps` 控件（节点上仍隐藏、值保留照常序列化）；修改写回节点 widget 并记入 localStorage，与其它设置项同一机制。

### Verified

- venv `py_compile` 通过；mock `PromptServer.instance` 后整包导入成功，两个 schema 的 `fps` 输入均为 `default=24.0 / min=1 / max=120` 且带新 tooltip；`_h3_source_fps()=24`。
- `conformed_frame_indices(1147, 24, 30)` → 1434 帧、总时长 47.8s ≈ 原 1147/24=47.79s（时长保持）；`(1147, 24, 24)` 为恒等映射；torch 张量按索引重采样正常。
- 旧成片数字复核：1147 帧@30fps=38.233s、音频 1,686,090 采样=38.233s，与 `save_to` 截断公式完全吻合，证实根因。

## [0.20.9] - 2026-12-23

### Added

- **小能导演台独立工作台顶端功能切换：视频生成 / 图像生成 / 音频生成 / 插帧放大**（用户指令：把插件包新增的六个整合节点编排进 `XiaonengDirector.exe` 导演台，生成结果点选即可导入导演台素材）。
  - 新增 `js/director_generation.js`：在 `#xnd-shell .xnd-top` 品牌后插入模式标签栏，切换时仅隐藏/显示原导演台面板（不卸载 DOM、不破坏原版事件绑定与 `repairMount` 自愈）；模式与选中工具、各节点参数分别持久化到 `localStorage`。
  - 六个节点全部接入：图像 `xiaoneng_Qwen2.1` / `xiaoneng_Moss` / `xiaoneng_ReferenceImageGen`；音频 `xiaoneng_VoiceClone` / `xiaoneng_VoiceGen`；插帧放大 `xiaoneng_FrameInterpUpscale`。表单由 `/object_info/<node>` 实时生成（普通参数与高级参数分区，COMBO 上传按钮、seed 随机按钮、tooltip 与原默认值全部保留），与后端 schema 永远同步，不硬编码控件。
  - 生成任务以单节点 prompt 直接提交 `/prompt`，轮询 `/history/<prompt_id>` 取输出并实时捕获 `execution_error`；`/history?max_items=50` 自动载入近期整合节点输出，重开窗口后仍可点选导入。表单异步渲染期间禁用「生成」按钮，避免空参数提交。
  - **点选导入素材**：点击图片/音频/视频卡片或「导入素材」→ `/view` 取文件 → `/upload/image` 写入 `input/minimax_h3_timeline_director` → `/minimax_h3_timeline/media_info` 校验 → 直接 push 到导演台 `ui.state.images` / `ui.state.audios` / `ui.state.videoClips`（单段项目自动挂到首段），调用 `ui.sync(); ui.render()` 左侧素材库即时显示，卡片标「已导入」防重复。
- `js/director_standalone.js`：导入并挂载 `installGenerationModes`，滚轮拦截列表补 `.xnd-gen-form` / `.xnd-gen-gallery`，头部版本升为 v0.20.9；`pyproject.toml` 版本升为 0.20.9。

### Verified

- CDP 实测四个顶端模式切换：视频模式仅显示导演台面板，图像/音频/插帧放大模式仅显示生成面板；动态表单字段数与 `/object_info` 逐项一致（`xiaoneng_Qwen2.1` 40、`xiaoneng_Moss` 48、`xiaoneng_ReferenceImageGen` 35、`xiaoneng_VoiceClone` 10、`xiaoneng_VoiceGen` 15、`xiaoneng_FrameInterpUpscale` 39）。
- 实测 `xiaoneng_VoiceGen` 从 UI 提交生成到出结果（`ComfyUI_00008.flac`），点选「导入素材」后导演台左栏音频素材出现 `<Audio 1> ComfyUI_00008.flac`，卡片显示「已导入」且状态写入本地；图片经 `/view → /upload/image → /minimax_h3_timeline/media_info` 校验返回正确宽高（888×1184）。

## [0.20.8] - 2026-12-23

### Changed

- **「小能·参考生图」与 `Krea2 四视图 v2.json` 完全对齐**：删除 4 个原工作流不存在的多余参数输入框与 2 个不再使用的提示词常量（35 → 31 项输入）。
  - 删 `prompt`（原工作流节点 35 英文长词，现已从工作流移除）与 `XIAONENG_REFIMG_QUADVIEW_PROMPT` 常量；
  - 删 `alt_prompt`（原工作流节点 36 备用英文词，现已从工作流移除）与 `XIAONENG_REFIMG_ALT_PROMPT` 常量；
  - 删 `resize_width` / `resize_height`：原工作流 `ImageResizeKJv2` 的宽/高由 `ResolutionSelector` 输出直接连线驱动（`37[0]→18[1]`、`37[1]→18[2]`），并非独立控件；execute 改为直接把 `_resolve_size()` 的 `width, height` 传给 `_resize_image_kj`，与 `EmptySD3LatentImage` 共用同一对尺寸（默认 3:4 / 2MP / 8 → 1256×1672，参考图等比缩放为 1174×1672）。
- 自动化逐字核对：31 项输入默认值与工作流 17 个节点控件值 **31/31 完全一致**；固定不暴露的控件值（`crop='0, 0, 0'`、`center`、`2`、`cpu`、`krea2`、`batch_size=1`、`system_prompt=''`、`negative grounding_px=768`、`control_after_generate='randomize'`）亦逐字一致。

## [0.20.7] - 2026-12-23

### Added

- **新增整合节点「小能·参考生图」（`xiaoneng_ReferenceImageGen`）**：把 `Krea2 四视图 v2.json` 的 20 节点画布折叠为单个 V3 `io.ComfyNode`，category `xiaoneng/视频整合`。管线十一 步：读参考图（默认 `images (3).jpg`，combo 下拉 + 上传按钮）→ ImageResizeKJv2 等价缩放 → LoraLoaderModelOnly（QuadView lora 1.2）→ Krea2EditGroundedEncode（中文 prompt_zh + 英文 prompt 双通道 grounded 编码）→ 目标空 latent → Krea2EditModelPatch（fit 像素通路，vae + source_image）→ KSampler(euler/simple/8步/cfg1.0) → VAE 解码 → 保存 `krea2_identity_edit_*.png` + 清理 + 提示音。35 项控件默认值逐字照抄原工作流控件值。

### Changed

- **`xiaoneng_image_nodes.py` 追加 3 个提示词常量 + 4 个 helper + 1 个节点类**：`XIAONENG_REFIMG_QUADVIEW_PROMPT`（节点 35 长英文词）、`XIAONENG_REFIMG_QUADVIEW_PROMPT_ZH`（节点 24 中文词）、`XIAONENG_REFIMG_ALT_PROMPT`（节点 36 备用）；helper `_image_file_options`（输入目录图片下拉）、`_load_image_tensor`（LoadImage 等价）、`_resize_image_kj`（ImageResizeKJv2 resize 分支等价）、`_call_node_method`（V1/V3 通用节点调用）。
- **`__init__.py` 注册三处**：import、NODE_CLASS_MAPPINGS、NODE_DISPLAY_NAME_MAPPINGS「小能·参考生图」。
- **`image` 控件用 `io.Combo.Input` 而非 `io.String.Input`**：V3 `io.String.Input` 签名无 `options`/`upload` 参数（实测 `TypeError`），`io.Combo.Input` 支持 `options` + `upload=io.UploadType.image`，与 TTS 节点 `reference_voice` 写法一致。

### Fixed

- **`source_latent` 的 `vae.encode` 维度**：`comfy.sd.VAE.encode` 内部会自行 `movedim(-1, 1)`，期望输入为 `(B, H, W, C)`；原实现多转了一次 `resized.movedim(-1, 1)` 导致 conv 报 `padded input size (2 x 1538)`。改为直接传 `resized`，Krea2Edit `pixel path ACTIVE (fit_mode=fit)` 正常激活。
- **收尾 `_finalise` 调用实例方法误用 `cls`**：`_XiaonengImageBase._finalise(self, ...)` 是实例方法，原写法 `cls._finalise(...)` 把类对象当作 `self`，导致跑完整 8 步采样后报 `TypeError: _finalise() missing 1 required positional argument: 'sound_file'`。改为 `pipeline = cls(); pipeline._finalise(...)`，与其他图像整合节点一致。
- **`extra_model_paths.yaml` 模型库路径 D 盘 → E 盘**：`D:/models` 已不存在，模型全部迁至 `E:/models`，同步更正 diffusion_models/text_encoders/vae/checkpoints/loras/clip 路径，保证 Krea2 等模型可被 UNETLoader/CLIPLoader 发现。

## [0.20.6] - 2026-12-23

### Changed

- **导演台节点改名 + 移入 `xiaoneng/视频整合` 分类**：`MiniMaxH3TimelineDirector` 显示名 "Xiaoneng Director" → 「小能·导演台」，四处同步：`define_schema` display_name、`__init__.py` NODE_DISPLAY_NAME_MAPPINGS、`locales/zh/nodeDefs.json`、`locales/en/nodeDefs.json`（前端实际显示名来源是 `/i18n` 端点读取的 locale `nodeDefs`，`CustomNodeManager.build_translations` 带 `lru_cache`，改 locale 后需重启服务）。category 由 `model/conditioning/minimax` 改为 `xiaoneng/视频整合`（与 `xiaoneng_VoiceClone` 等语音整合节点同级的菜单结构）。独立模式页面标题同步：`standalone/app.html`（title 与 splash）、`js/director_standalone.js` 顶栏品牌、启动器 `APP_TITLE`。前端按节点 id `MiniMaxH3TimelineDirector` 引用（`TIMELINE_NODE_NAMES` 等），改名不影响画布 UI 逻辑。CDP 实测：创建节点标题为「小能·导演台」，`/i18n` en/zh 均为「小能·导演台」，`object_info` category 为 `xiaoneng/视频整合`。

## [0.20.5] - 2026-12-23

### Changed

- **`xiaoneng_VoiceGen` 模型路径默认值改为 `E:\models\Qwen3\Qwen3-TTS-12Hz-1.7B-VoiceDesign`**：用户指明本机 Qwen3-TTS 模型位于 `E:\models\Qwen3`（VoiceDesign 与 CustomVoice 两个仓库均已完整下载，`model.safetensors` 3.83GB）。`local_model_path` 控件默认值与 `execute` 签名默认值同步改为 E 盘路径，tooltip 更新。工作流文件 `2.音色生成.json` 中 Qwen3Loader 的 `local_model_path`（widgets_values 与 widgets_values_named 两处）同步改为 E 盘路径。原 `D:\models\Qwen3\...` 路径在本机不存在，执行时 Qwen3Loader 找不到 `speech_tokenizer` 会回落到 `models/Qwen3-TTS/` 并触发下载；此前该目录只有 804MB 中断残留（`model.safetensors.incomplete`），已移入回收站。
- **音频播放功能端到端验证通过（0.20.5 实测）**：CDP 实测 `xiaoneng_VoiceClone`（执行 167.16s）与 `xiaoneng_VoiceGen`（E 盘模型加载 71.15s）执行完成后，`audioUI` 控件 `src` 均写入 `/view?filename=ComfyUI_0000X.flac&type=output&subfolder=audio`（分别 34946B / 72894B，HTTP 200），`<audio>` 播放条可直接播放。控件值错位修复（0.20.4）在真实提交链路上生效：`graphToPrompt` 输出 10 项控件值全部正确，后端校验零错误。

## [0.20.4] - 2026-12-23

### Fixed

- **控件值错位修复：`control_after_generate` 附加控件占用恢复槽位**：CDP 实测定位——从工作流文件加载节点（`app.loadGraphData`）时，`xiaoneng_VoiceClone`/`xiaoneng_VoiceGen` 的 `save_prefix`/`clean_ram`/`clean_vram`/`sound_mode`/`sound_volume`/`sound_file` 六个控件值整体后移一位（如 `sound_mode` 拿到 `1`、`sound_volume` 拿到 `"notify.mp3"`），前端提交被后端校验拒绝（`sound_mode: 1 not in ['always','on empty queue']`、`sound_volume: notify.mp3 could not convert string to float`）。根因：seed 控件的附加控件 `control_after_generate`（`useIntWidget` 对 `seed`/`noise_seed` 自动附加）由 `addValueControlWidget` 创建，只设了 `options.serialize=false`，**顶层 `serialize` 为 `undefined`**；而前端 `LGraphNode.configure` 的 widgets 值恢复循环与 `captureWidgetRestorationSlots` 的跳过判据都是 `w.serialize === false`（顶层），`undefined` 逃过判据 → 该控件占用一个恢复槽位 → 后续值全部错位。`LiteGraph.createNode` 直建路径（`node.configure`）不受影响，仅 `loadGraphData` 路径触发。修复：`js/director_audio_preview.js` 的 `nodeCreated` 钩子给 `control_after_generate` 控件补顶层 `serialize = false`，与核心 `Comfy.AudioWidget` 的 `audioUI` 控件写法对齐。
- **移除无效的 `comfyClass` 伪装**：`__init__.py` 删除 `xiaoneng_VoiceClone.comfyClass = "SaveAudioAdvanced"` / `xiaoneng_VoiceGen.comfyClass = "SaveAudioAdvanced"` 两行。CDP 实测 `registerNodeDef` 里 `i.prototype.comfyClass = n.name` 先于 `invokeExtensionsAsync("beforeRegisterNodeDef")` 执行，核心 `Comfy.AudioWidget` 的 6 节点名单匹配的是节点 id 而非伪装名（实测 `match: false`），`audioUI` 控件实际一直由 `js/director_audio_preview.js` 的 `beforeRegisterNodeDef` 声明注入。0.20.3 CHANGELOG 中「伪装有效」的表述已在该章节追加更正说明。
- **注释/文档与实测对齐**：`__init__.py` 音频按钮注释、`xiaoneng_tts_nodes.py` 模块 docstring 与 `_finalise` 注释、`js/director_audio_preview.js` 头注释全部改为「自写扩展是 audioUI 主通道」的正确描述，并补充错位根因说明。

## [0.20.3] - 2026-12-23

### Changed

- **按用户更新后的两个工作流同步语音整合节点（保存节点升级为 SaveAudioAdvanced）**：用户 2026-12-23 更新 `2.音色克隆.json`（7 节点）与 `2.音色生成.json`（6 节点），两个工作流的保存节点均由 `SaveAudio` 改为核心 `SaveAudioAdvanced`（前缀 `audio/ComfyUI`、格式 flac）。逐节点对账后同步：
  - **`xiaoneng_VoiceClone`**：`save_prefix` 默认值 `audio/IndexTTS2` → `audio/ComfyUI`（schema 控件 + execute 签名默认值 + tooltip 注释同步）；其余控件值与新工作流逐字一致（文本/参考音频陆雪琪.mp3/seed=4242950432/清理/提示音均不变），`_finalise` 本就按 `format="flac"` 保存，与新工作流一致。
  - **`xiaoneng_VoiceGen`**：`save_prefix` 默认值 `audio/QwenTTS` → `audio/ComfyUI`（同上）；Qwen3Loader / Qwen3VoiceDesign 各控件值与新工作流逐字一致（repo_id/source/precision/attention/本地路径/文本/instruct/语言/seed 均不变）。
  - 模块头注释与类 docstring 同步为「吸收 SaveAudioAdvanced(audio/ComfyUI, flac)」描述。

### Fixed

- **音频播放按钮主通道切换：comfyClass 伪装重新启用并验证有效**：逐字核对前端 `Comfy.AudioWidget` 扩展源码，其 `beforeRegisterNodeDef` 读取的是 `nodeType.prototype.comfyClass`——该值在 `registerNodeDef` 里被覆盖为节点 id **之前**读取，因此插件里给整合节点设置 `comfyClass = "SaveAudioAdvanced"` 即可命中 6 节点名单（此前 0.20.1 的判断「名单匹配失效」有误：失效的是后端 `class GetNode` 路径，前端路径有效）。修复：
  1. `__init__.py`：`xiaoneng_VoiceClone.comfyClass = "SaveAudioAdvanced"`、`xiaoneng_VoiceGen.comfyClass = "SaveAudioAdvanced"`，由核心扩展注入 `audioUI` 播放控件，执行完成 / 恢复历史输出时核心扩展自动写入 `/view` 地址。
  2. `js/director_audio_preview.js` 收敛为兜底通道（去掉全部诊断代码）：`beforeRegisterNodeDef` 在核心名单未命中时自行声明 `required.audioUI`；`nodeCreated` 控件缺失时手动补挂；`onNodeOutputsUpdated` 同步历史输出。三重保障任何情况下播放控件都存在。
  - **0.20.4 更正**：CDP 实测该伪装无效——`registerNodeDef` 里 `prototype.comfyClass = n.name` 在 `beforeRegisterNodeDef` **之前**执行，核心扩展读到的是节点 id，名单永不命中。控件实际由 `js/director_audio_preview.js` 注入，`comfyClass` 两行已在 0.20.4 移除。
- **`NODE_DISPLAY_NAME_MAPPINGS` 三个整合节点显示名补齐中文**：`xiaoneng_VoiceClone`→「小能·TTS2音色克隆」、`xiaoneng_VoiceGen`→「小能·QwenTTS自定义音色」、`xiaoneng_FrameInterpUpscale`→「小能·插帧&放大」（与 0.20.1 图像节点中文显示名口径一致）。

## [0.20.2] - 2026-12-23

### Fixed

- **音频播放按钮方案改为自写前端扩展（取代 0.20.1 的 comfyClass 伪装）**：0.20.1 给 `xiaoneng_VoiceClone`/`xiaoneng_VoiceGen` 设置 `comfyClass = "SaveAudioAdvanced"` 借 `Comfy.AudioWidget` 的 6 节点名单触发注入，但前端 `registerNodeDef` 在调用 `beforeRegisterNodeDef` 之前执行 `prototype.comfyClass = n.name`（节点 id），把伪装值覆盖回 `xiaoneng_VoiceClone`/`xiaoneng_VoiceGen`，名单匹配失效。修复：
  1. 新增 `js/director_audio_preview.js`：注册 `Xiaoneng.Director.AudioWidget` 扩展，为两个整合节点注入 `audioUI` 自定义控件（`<audio controls>`），`onExecuted` 与 `onNodeOutputsUpdated` 双通道把已保存音频的 `/view` 地址写入控件，覆盖执行完成、切换任务、恢复历史输出三种场景。
  2. `__init__.py`：移除失效的 `comfyClass = "SaveAudioAdvanced"` 两行（保留注释说明改走自写扩展）。

## [0.20.1] - 2026-12-23

### Fixed

- **小能·TTS2音色克隆 / 小能·QwenTTS自定义音色执行后节点下方无音频播放按钮**：根因是前端 `Comfy.AudioWidget` 扩展只为 6 个核心音频节点（LoadAudio/SaveAudio/PreviewAudio/SaveAudioMP3/SaveAudioOpus/SaveAudioAdvanced）注入 `audioUI` 播放控件，整合节点不在名单内；且前端主预览通道（nodeOutputStore `_t`）只认 `images` 键，音频输出键 `audio` 不进该通道。修复：
  1. `__init__.py`：给 `xiaoneng_VoiceClone`/`xiaoneng_VoiceGen` 设置 `comfyClass = "SaveAudioAdvanced"`，触发前端注入 `audioUI` 控件。（0.20.2 已改为自写前端扩展，见上）
  2. `xiaoneng_tts_nodes.py` `_finalise`：把已保存音频结果同时写入 `result["images"]` 键，让前端主预览通道也能渲染播放内容（`.flac` 无 `animated` 键时被判为 image，实际播放控件由 `audioUI` 通道提供）。

### Changed

- **`xiaoneng_Moss` / `xiaoneng_Qwen2.1` 显示名改中文**：`xiaoneng_image_nodes.py` 两个 schema 的 `display_name` 改为「小能·moss」「小能·Qwen2.1」（V3 节点显示名来自 schema，`NODE_DISPLAY_NAME_MAPPINGS` 对 V3 无效，故直接改 schema；`__init__.py` 的映射同步更新）。

## [0.20.0] - 2026-12-23

### Added

- **三个新整合节点，把「2.音色克隆 / 2.音色生成 / 4.插帧放大」三个画布工作流各折叠为单节点**（用户指令：三个工作流按既有规则整合，并入 `xiaoneng-director`，节点以 `xiaoneng_` 开头；控件值逐字照抄 `_audit_wf3_out.txt`）：
  - **`xiaoneng_VoiceClone`（小能·TTS2音色克隆，10 项输入）**：吸收 `easy downloadIndexTTSAndLoadModel(IndexTTS-2, huggingface)` + `LoadAudio(陆雪琪.mp3)` + `easy indexTTSGenerateSimple(原文文本, unload_model=true, seed=4242950432)` + `SaveAudio(audio/IndexTTS2)` + `XB_VRAM_Cleanup(true,true)` + `PlaySound(always,1,notify.mp3)`。参考音频改为 input 目录音频下拉（默认陆雪琪.mp3，支持上传），Simple 节点硬编码的 9 个采样参数原样保留。
  - **`xiaoneng_VoiceGen`（小能·QwenTTS自定义音色，15 项输入）**：吸收 `Qwen3Loader(Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign, ModelScope, bf16, auto, D:\models\Qwen3\Qwen3-TTS-12Hz-1.7B-VoiceDesign)` + `Qwen3VoiceDesign(我是旁白参考音频, 原 instruct 全文, Chinese, seed=620835436593296)` + `SaveAudio(audio/QwenTTS)` + `XB_VRAM_Cleanup` + `PlaySound`。本地路径不存在时由 Qwen3Loader 自动下载。
  - **`xiaoneng_FrameInterpUpscale`（小能·插帧&放大，39 项输入）**：吸收 `XB_LoadVideo(8 项)` + `RIFE VFI(rife49.pth, 清缓存8, 倍数2, fast=true, ensemble=false, scale=1, float32, compile=false, batch=1)` + `CreateVideo(fps=48, sRGB, codec none)` + `XB_LongVideoVSRUpscale(relayvsr_x2_lightx2v_int8_convrot, relayvsr_flash_vae_x2_fp32, 0/5/1000/1/1, euler/simple, seed=76553601729982, 每段递增, detail=1, 分段前缀)` + `XB_BatchVideoMerge(merge=true, keep_segments=false, 合并前缀)` + 两个 `XB_VRAM_Cleanup` + `PlaySound`。两个清理节点按插件惯例折叠为 `clean_ram_1st/clean_vram_1st`（整合后）与 `clean_ram/clean_vram`（完成后）。
- 新文件：`xiaoneng_tts_nodes.py`（497 行）、`xiaoneng_video_nodes.py`（509 行）。`__init__.py` 注册三节点（NODE_CLASS_MAPPINGS + NODE_DISPLAY_NAME_MAPPINGS）。
- `js/director_play_sound.js`：三个新 node_id 加入 `PLAY_SOUND_PARENTS`，提示音经内建 `sound_mode/sound_volume/sound_file` 控件触发。
- 依赖调用沿用 feimao-tools `_call_node` 反射模式（V3 `FUNCTION="EXECUTE_NORMALIZED"` 签名过滤 + `NodeOutput.args` 解包；V1 `Qwen3Loader`/`RIFE VFI` 按 `INPUT_TYPES` 补默认值后反射调用）。

### Verified

- `ast.parse` 语法通过；schema↔execute 逐参数对齐：`xiaoneng_VoiceClone` 10=10、`xiaoneng_VoiceGen` 15=15、`xiaoneng_FrameInterpUpscale` 39=39（含 `cls`）。
- ComfyUI 真实环境（`.venv` torch 2.13.0+cu130）加载五个相关插件后三节点全部注册：category `xiaoneng/语音整合` / `xiaoneng/视频整合`，output_node=True，输出 AUDIO/AUDIO/VIDEO。
- 下拉选项逐字核对：download_from=[huggingface,modelscope]、repo_id/source/precision/attention/language 与 Qwen3Loader 原控件一致、ckpt_name=RIFE 插件全量清单（rife49.pth 在列）、scale_factor/dtype/unet_weight_dtype/sound_mode 与原控件一致；`陆雪琪.mp3` 在参考音频下拉中。
- **环境注意**：`D:/models/IndexTTS-2`、`D:/models/Qwen3-TTS`、`D:/models/diffusion_models`、`D:/models/vae` 目前为空，`D:/models/Qwen3/` 不存在——三节点端到端 GPU 复测需先就位模型（IndexTTS-2 约 8 文件、Qwen3-TTS-VoiceDesign、RelayVSR 两件套）；原工作流输入视频 `1796924011152_7861af_canvas_refine_1796924011146.mp4` 不在 input 目录，冒烟测试可用 `dkSW29Rl_ref_video_1.mp4` 替代。

### Fixed

- **端到端复测暴露并修复 3 个运行时缺陷**（8189 实测）：
  1. **`_call_registered_node` 参数过滤失效**（`xiaoneng_tts_nodes.py`）：V3 节点 `EXECUTE_NORMALIZED` 的真实签名只有 `*args/**kwargs`，旧实现 `k in signature.parameters` 把所有 kwargs 全部滤掉 → `DownloadAndLoadIndexTTSModel.execute()` 报 `missing 2 required positional arguments: 'model' and 'download_from'`。补 `has_var_keyword` 判断（与 `xiaoneng_video_nodes.py` 同款）：签名含 `**kwargs` 时不再过滤。
  2. **`_finalise` 绑定方式错误**：普通实例方法被 `cls._finalise(...)` 调用，`cls` 被当成 `self` → `missing 1 required positional argument: 'sound_file'`。改为 `@staticmethod`。
  3. **`_finalise` 局部变量遮蔽模块级 `ui`**：`ui = saved.as_dict()` 使函数内 `ui` 成为局部变量，前面的 `ui.AudioSaveHelper...` 引用未绑定 → `UnboundLocalError: cannot access local variable 'ui'`。局部变量改名 `result`。
  4. **`xiaoneng_video_nodes.py` 预览导入路径错误**：`from XB_ToolBox.nodes.video... import _saved_result` 在运行时 `No module named 'XB_ToolBox'`（插件以 `custom_nodes.XB_ToolBox` 命名空间加载，绝对路径不可用）→ 改为 `from custom_nodes.XB_ToolBox.nodes.video...`，合并视频的前端预览恢复生成。

### Verified

- **三节点端到端 GPU 复测全部通过**（8189 实例，`--input-directory E:/数字资产/input --output-directory E:/数字资产/output`，模型库 `E:/models`）：
  - `xiaoneng_FrameInterpUpscale`：`dkSW29Rl_ref_video_1.mp4` → RIFE 插帧 247 帧 → RelayVSR 放大 2 段 → 合并 `E:\数字资产\output\视频\RelayVSR\RelayVSR合并_merged_00002_.mp4`（1728x960 @48fps，5.15s），99.9s，status=success，history 含 PreviewVideo + text + sound。
  - `xiaoneng_VoiceClone`：陆雪琪.mp3 参考音频 → `E:\数字资产\output\audio\IndexTTS2_00001.flac`（189KB），模型从 `ComfyUI/models/IndexTTS-2` 完整加载（w2v-bert-2.0/semantic_codec/campplus/bigvgan 子模型全部就位），status=success。
  - `xiaoneng_VoiceGen`：`local_model_path=E:\models\Qwen3\Qwen3-TTS-12Hz-1.7B-VoiceDesign`（完整含 speech_tokenizer，避免下载）→ `E:\数字资产\output\audio\QwenTTS_00001.flac`（71KB），status=success。
- 模型库实际位置更正：IndexTTS-2 与 Qwen3-TTS-VoiceDesign 都在 **`E:/models`**（Comfy Desktop 实例配置），`ComfyUI/models/IndexTTS-2` 本地副本也完整（easy-indextts2 的 `folder_paths.models_dir` 即此目录）；`E:/models/Qwen3/` 不存在（Qwen3 模型实际在 `E:/models/Qwen3-TTS` 与 `E:/models/Qwen3/` 视安装而定——实测 VoiceGen 走 `local_model_path` 显式路径加载成功）。

## [0.19.0] - 2026-12-23

### Changed

- **按用户简化后的两个工作流，重新精简 `xiaoneng_Qwen2.1` 与 `xiaoneng_Moss` 两个整合节点**（用户 13:43 更新了 `1.Qwen image 2.1.json`（29 节点）与 `1.MOSS-Image.json`（28 节点），逐节点对账后同步删改插件）：
  - **`xiaoneng_Qwen2.1`**（44 → 43 项输入）：
    - **删除 `filename_prefix`**：简化工作流已移除一采初稿的 SaveImageAdvanced，一采图像不再存盘，直接流入 Krea2 二采；execute 中对应删除 `_save_images(...)` 调用。
    - **新增 `clean_ram_1st` / `clean_vram_1st`**（advanced 布尔，默认 true）：一采完成后（VAEDecode 后、二采前）的 `XB_VRAM_Cleanup` 控件 `[true, true]` 由硬编码改为可配置。
  - **`xiaoneng_Moss`**（62 → 51 项输入）：
    - **删除提示词增强子图全部 11 项**：`enhance_prompt` 布尔 + `enhance_max_length` / `enhance_temperature` / `enhance_top_k` / `enhance_top_p` / `enhance_min_p` / `enhance_repetition_penalty` / `enhance_presence_penalty` / `enhance_use_default_template` / `enhance_system_prompt` / `enhance_mtp`——简化工作流已整体删除 TextGenerate 增强子图，`prompt` 直接送入 CLIPTextEncode 正向条件。
    - **一采预览不再保存**：简化工作流移除了 PreviewImage，execute 删除 `_save_preview(first_image)` 调用（一采图像只流入二采）。
    - **新增 `clean_ram_1st` / `clean_vram_1st`**（与 Qwen 节点同款）：一采后 `XB_VRAM_Cleanup` 由硬编码 `(True, True)` 改为可配置。
- **第二轮逐项比对（用户复核后追加）**：对照 13:43 版工作流再次逐节点审计，发现并删除精简前残留：
  - **`xiaoneng_Qwen2.1`（43 → 38 项）与 `xiaoneng_Moss`（51 → 46 项）各删 5 项调色参数**：`temperature` / `tint` / `saturation` / `vibrance` / `contrast`——简化工作流已删除 Colour Adjustment（GLSLShader）子图与 AdjustContrast 节点，二采出图直接保存，不再调色/加对比度。
  - **死代码清理（追加）**：`COLOUR_GLSL_SHADER`（78 行 GLSL 着色器）、`DEFAULT_TEMPERATURE/TINT/SATURATION/VIBRANCE/CONTRAST` 5 个常量、`_render_colour_shader()`、`_adjust_contrast()`、`QWEN_REWRITE_SYSTEM_PROMPT`（10.3KB「Image Prompt Rewriting Expert」模板，简化工作流一采提示词直送、无改写子图）。`_post_process()` 保留为直通（两节点共用调用点）。
  - 模块头注释、两个类的 docstring 与 schema description 同步改为简化后结构描述（一采不存盘、无增强/预览/调色/对比度）。
- 文件体积 86605 → 54181 字节（-32.4KB），行数 1553 → 1084。

### Fixed

- **`xiaoneng_Qwen2.1` 简化改写时误删 `hidden = getattr(cls, "hidden", None)` 赋值**（端到端首跑暴露 `NameError: name 'hidden' is not defined` @ execute；MOSS 节点同位置赋值完好、一次通过）。补回赋值后重启复测通过。
- **第一轮精简后仍残留 5 项调色参数**（用户复核发现「插件参数中还有一些精简前的参数」）：`temperature`/`tint`/`saturation`/`vibrance`/`contrast` 来自简化前工作流的 Colour Adjustment 子图与 AdjustContrast 节点，13:43 版两个工作流已无对应节点。第二轮逐项比对后全部删除（见上方 Changed 第二轮条目）。

### Verified

- `ast.parse` 语法通过；schema↔execute 逐参数对齐（第一轮）：`xiaoneng_Qwen2.1` 45=45、`xiaoneng_Moss` 53=53（含 `cls`）。
- 重启 8189 后 `/object_info` 加载正常（第一轮：Qwen 45 / MOSS 53 项输入，`filename_prefix` 与 11 项 `enhance_*` 已消失，`clean_ram_1st`/`clean_vram_1st` 已就位）；两节点 API 端到端复测均 `status: success`——MOSS `Krea2-2ST-20261223135932_00001_.png`、Qwen（修复 `hidden` 后）`Krea2-2ST-20261223140729_00001_.png`。
- 第二轮（删调色 5 项后）：schema↔execute 对齐 `xiaoneng_Qwen2.1` 40=40、`xiaoneng_Moss` 48=48（含 `cls`，即 required 38/46）；重启 8189 复测两节点 API 端到端。
- **环境注意**：Comfy Desktop 模型路径配置已从 `C:/Users/36160/AppData/Roaming/ComfyDesktop/instance-model-paths/` 迁移到 `.../Comfy Desktop/instance-model-paths/`（带空格），旧路径启动会 `FileNotFoundError`。

## [0.18.10] - 2026-12-23

### Fixed

- **`xiaoneng_Qwen2.1` 与 `xiaoneng_Moss` 的 Krea2 二采（KSamplerAdvanced 阶段）双双 `IndexError: list index out of range`**（GPU 端到端首次实跑暴露；一采均成功：Qwen 8 步 17 秒出图、MOSS 25 步 32 秒）。
  - 根因：`_conditioning_zero_out()`（`xiaoneng_image_nodes.py`）在返回列表时**多套了一层括号**，把官方 `nodes.py::ConditioningZeroOut.zero_out` 的扁平结构 `[zeros, dict]` 写成了嵌套 `[[zeros, dict]]`。于是 `comfy.sample.sample` → `CFGGuider.set_conds` → `inner_set_conds` → `comfy.sampler_helpers.cond_has_hooks` 遍历 negative 时，拿到的 `c` 是单元素的 `[(zeros_tensor, dict)]`，执行 `temp = c[1]` 直接越界抛 `IndexError`（崩溃点 `comfy/sampler_helpers.py:73`）。
  - 为什么只有二采崩：整条链路里**只有二采的 negative 是手工重构的 cond**（一采的 positive/negative 都来自 `encode_from_tokens_scheduled`，结构天然正确），所以一采全绿、二采全崩，且两个节点同因同崩。
  - 修复：`_conditioning_zero_out` 按官方 `zero_out` 逐键对齐重写 —— 返回**扁平列表** `[torch.zeros_like(cond), d]`，并完整保留官方对 `pooled_output` / `conditioning_lyrics` / `conditioning_scale` / `direct_context` 的置零语义，同时 `.copy()` 保留 dict 中的 `hooks`/`control` 键，使 `cond_has_hooks` 与 `convert_cond` 均能正常消费。
  - 验证：`ast.parse` 语法通过；结构与官方 `ConditioningZeroOut` 逐行对照一致。
  - **追加修复（同次 GPU 实跑暴露）**：`_krea2_refine()` 把 `_common_ksampler()` 的返回**元组** `(out,)` 整个传给 `_vae_decode()`（后者期望 `{"samples": tensor}` dict），报 `TypeError: tuple indices must be integers or slices, not str`。一采处（`xiaoneng_Moss.execute`）正确用了 `[0]`，唯独二采漏了。修复：`refined_latent = _common_ksampler(...)[0]` 再 `_vae_decode`，并顺手把误导性的变量名 `noise`（实为采样结果 latent）改为 `refined_latent`。
- **保存文件名 `%date:...%` 令牌不展开**（同次 GPU 实跑暴露）：二采出图成功，但输出目录出现 0 字节的 `Krea2-2ST-%date` 目录——ComfyUI 核心保存节点**不做** `%date:...%` 替换，真正干活的是前端扩展 `Comfy.SaveImageExtraOutput`（排队前给白名单节点展开），自定义节点不在白名单，字面量前缀原样到服务端。修复：新增 `_expand_date_tokens()`（与 XB_ToolBox `libs/xb_paths.py` 同规则：`%date:...%` → 当前时间格式化；无法解析的 `%...%` 令牌丢弃；幂等），`_save_images()` 入口先展开。验证：`Krea2-2ST-%date:yyyyMMddhhmmss%` → `Krea2-2ST-20261223123437`，幂等/其他令牌丢弃/纯文本透传均通过。

## [0.18.9] - 2026-12-23

### Added

- **逐节点全量参数审计后补齐剩余缺失输入点**（应「两个插件节点参数还是没有完全按照原来工作流copy过来，还是缺少参数」）。对 `1.Qwen image 2.1.json` 与 `1.MOSS-Image.json` 的每一个节点（含子图内部节点、子图实例暴露接口、`links[]` 连线）做了逐控件对账，把此前仍被硬编码的控件全部暴露为输入（新增项默认值逐项等于原工作流控件值）：
  - `xiaoneng_Qwen2.1`（25 → 44 项）：
    - `clip_device` / `krea2_clip_device`（CLIPLoader `device`，默认 `default`）；
    - `negative_prompt`（TextEncodeQwenImage21 负面提示词，原工作流为空串）；
    - `text_resolution`（TextEncodeQwenImage21 `resolution`，默认 1024）；
    - `sigmas`（ManualSigmas 字符串，默认即 Qwen-Image-2.1-Turbo 8 步调度表）；
    - `sampler_name`（KSamplerSelect，默认 `euler`）、`cfg`（CFGGuider，默认 1.0）；
    - `filename_prefix`（SaveImageAdvanced，默认 `Qwen_image_2.1`）、`save_prefix`（SaveImage，默认 `Krea2-2ST-%date:yyyyMMddhhmmss%`）；
    - **Krea2 二采全链**：`krea2_unet_weight_dtype`、`krea2_upscale_method`（bicubic）、`krea2_upscale_by`（1.2）、`krea2_steps`（8）、`krea2_cfg`（1.0）、`krea2_sampler`（er_sde）、`krea2_scheduler`（beta）、`krea2_start_step`（4）、`krea2_end_step`（99）、`krea2_denoise`（1.0）。
  - `xiaoneng_Moss`（46 → 62 项）：
    - `clip_device` / `krea2_clip_device`（CLIPLoader `device`，默认 `default`）；
    - `enhance_use_default_template`（TextGenerate `use_default_template`，默认 true）、`enhance_system_prompt`（系统提示词，默认即原工作流 8398 字符提示词工程师模板）、`enhance_mtp`（TextGenerate `mtp`，默认 `auto`）；
    - `save_prefix`（SaveImage，默认 `Krea2-2ST-%date:yyyyMMddhhmmss%`）；
    - **Krea2 二采全链**（与 Qwen 节点同一组 10 个参数，默认值相同）。

### Changed

- `MOSS_NEGATIVE_PROMPT` 常量改为逐字等于原工作流 `CLIPTextEncode[26]` 控件值，**补上此前丢失的两个结尾换行符**（`"...jpeg artifact\n\n"`）。
- `_load_clip()` 增加 `device` 参数（`default`/`cpu`），对齐 CLIPLoader 的 advanced `device` 控件；`cpu` 时写入 `model_options["load_device"/"offload_device"]`。
- `_XiaonengImageBase._krea2_refine()` 全参数化：`unet_weight_dtype`、`clip_device`、`upscale_method`、`upscale_by`、`steps`、`cfg`、`sampler`、`scheduler`、`start_step`、`end_step`、`denoise`，默认值即原工作流控件值。
- `_enhance_moss_prompt()` 增加 `use_default_template` 与 `mtp` 参数，语义对齐 `comfy_extras/nodes_textgen.py::TextGenerateV2.execute`：`use_default_template=False` 时清空系统提示词并传 `skip_template=True`；`mtp` 按 `{"off": False, "auto": True}` 映射，其余值透传。
- `xiaoneng_Qwen2_1.execute` 一采改为使用暴露的 `negative_prompt` / `sigmas` / `sampler_name` / `cfg`（此前硬编码空负面、固定 euler、CFG 1.0、固定 sigma 表）。
- 两个 `execute()` 签名同步扩充（V3 按关键字调用，顺序无关，但已保持与 schema 顺序一致）。

### 校验

- `py_compile` 通过；经 ComfyUI 真实 `load_custom_node` 加载（`PromptServer` mock），两节点注册成功（`category=xiaoneng/图像整合`，`output_node=True`）。
- schema ↔ `execute()` 逐一对齐：Qwen 44/44、MOSS 62/62，顺序一致，无缺漏、无多余。
- 全部新增默认值与原工作流控件值逐项核对一致（含 `negative_prompt=""`、`sigmas` 字符串、`text_resolution=1024`、`filename_prefix`、`save_prefix`、Krea2 全链 10 项、Spectrum 9 项、TextGenerate 全部采样项）。
- `enhance_system_prompt` 默认值与工作流子图 `PrimitiveStringMultiline[300]` 的 8398 字符系统提示词逐字节一致；`QWEN_REWRITE_SYSTEM_PROMPT` 与子图 `[475]` 的 10308 字符系统提示词逐字节一致。

## [0.18.8] - 2026-12-23

### Fixed

- **`xiaoneng_Moss` 速度特别慢**（`xiaoneng_image_nodes.py::xiaoneng_Moss.execute`）：
  - 根因：MOSS-Image 的 latent 格式是 **Flux2：128 通道 / 16 倍下采样**（`comfy/latent_formats.py::Flux2`，`supported_models.MOSSImage` 引用），但一采 latent 用了 `_empty_latent` 的默认 **4 通道 / 8 倍下采样**。`comfy.sample.fix_empty_latent_channels` 只把通道 4 复制成 128，**几何尺寸仍停留在 8 倍下采样**，模型拿到的 latent 比可消费尺寸大一倍。与 Qwen 2.1 的卡死是同一类缺陷，只是在 25 步 + Spectrum 自适应调度下表现为「特别慢」而非硬报错。
  - 修复：新增模块常量 `MOSS_LATENT_CHANNELS = 128` / `MOSS_DOWNSCALE = 16`，一采 latent 改为按此构造。1920×1080 下实测形状由 `(1, 4, 135, 240)` 修正为 `(1, 128, 67, 120)`。

### Added

- **补齐原工作流的参数输入点**（应「原来工作流的参数输入点没有在新插件中都体现出来」）：整合节点此前把若干原工作流控件硬编码，现已全部暴露为**高级（advanced）输入**，默认值与原工作流逐项一致：
  - `xiaoneng_Qwen2.1`（22 → 25 项）：
    - `unet_weight_dtype`（UNETLoader `weight_dtype`，默认 `default`）；
    - `cache_device` / `cache_dtype`（**QwenImage21Cache**，默认 `auto` / `default`）。此前整合节点**完全跳过了 QwenImage21Cache 这一步**（模型直接从 UNETLoader 进采样器），现已补上 `_apply_qwen_cache()`，把 KV 缓存位置/精度写入 `transformer_options["qwen_image21_cache"]`，供 `model_base.get_writable_model` 与 `ldm/qwen_image21/model.py` 读取；默认 `auto`/`default` 与原工作流一致（功能等价无操作），低显存用户可改 `cpu`/`int8`/`int4`。
  - `xiaoneng_Moss`（29 → 46 项）：
    - `unet_weight_dtype`（UNETLoader `weight_dtype`，默认 `default`）；
    - **SpectrumMOSSImageAdaptive** 9 个控件：`spectrum_warmup_steps=7`、`spectrum_detail_guard_steps=1`、`spectrum_tail_actual_steps=1`、`spectrum_post_guard_cap=2`、`spectrum_window_size=2.0`、`spectrum_flex_window=0.5`、`spectrum_cache_device=main_device`、`spectrum_debug=true`、`spectrum_error_tolerance=0.75`；
    - **提示词增强（TextGenerate）** 7 个采样控件：`enhance_max_length=4096`、`enhance_temperature=0.7`、`enhance_top_k=64`、`enhance_top_p=0.95`、`enhance_min_p=0.05`、`enhance_repetition_penalty=1.0`、`enhance_presence_penalty=1.0`。
  - 新增 `_apply_qwen_cache()` 辅助函数；`_load_unet()` 增加 `weight_dtype` 参数；`_apply_moss_spectrum()` 与 `_enhance_moss_prompt()` 的全部参数改为可传入（默认值即原工作流控件值）。

### 说明

- 本次仅补输入点与修 MOSS latent，未改动任何模型文件名、采样参数、GLSL 调色值、系统提示词与提示音设置；两个节点已有输入的默认值保持不变。
- `TextEncodeQwenImage21.resolution`（默认 1024）**未**暴露：它只影响参考图（reference image）的缩放置，本工作流不使用参考图（`images=[]`），属功能无操作，故按默认固化。
- 校验：`py_compile` 通过；经 ComfyUI 真实 `load_custom_node` 加载，两节点 schema 与 `execute()` 签名逐一对齐（Qwen 25/25、MOSS 46/46，顺序一致），所有新增默认值与原工作流控件值核对一致。

## [0.18.7] - 2026-12-23

### Fixed

- **`xiaoneng_Moss` 报 `AttributeError: 'NoneType' object has no attribute '__dict__'`**（`xiaoneng_image_nodes.py::_apply_moss_spectrum`）：
  - 根因：用 `importlib.util.spec_from_file_location` 动态加载 `comfyui-spectrum-moss/nodes.py` 时，模块**没有在 `exec_module` 之前注册进 `sys.modules`**。该文件顶部对 `SpectrumConfig` 等类使用 `@dataclass(frozen=True)`，`dataclasses._is_type` 内部执行 `sys.modules.get(cls.__module__).__dict__`，此时模块名查不到 → 返回 `None` → 报 `__dict__` 属性错误。
  - 修复：加载前先把模块登记到 `sys.modules["xiaoneng_spectrum_moss_nodes"]`，`exec_module` 失败时回滚该登记。实测该错误消失（改为在传入 `None` 假模型时报预期的 `clone` 错误）。
- **`xiaoneng_Qwen2.1` 卡死无输出**（`xiaoneng_image_nodes.py::execute`）：
  - 根因：一采 latent 用了 `_empty_latent` 的默认 **4 通道 / 8 倍下采样**，但 Qwen Image 2.1 的 latent 格式是 **64 通道 / 16 倍下采样**（`comfy/latent_formats.py::QwenImage21`）。`comfy.sample.fix_empty_latent_channels` 只把通道 4 复制成 64，**几何尺寸仍停留在 8 倍下采样**，模型拿到的 latent 比可消费的尺寸大一倍，采样器始终不收敛 → 界面无输出、日志停在进度条。
  - 修复：新增模块常量 `QWEN21_LATENT_CHANNELS = 64` / `QWEN21_DOWNSCALE = 16`，一采 latent 改为按此构造。1920×1080 下实测形状由 `(1, 4, 135, 240)` 修正为 `(1, 64, 67, 120)`。
  - 同时补回上一次编辑中被覆盖的 `sigmas = _parse_sigmas(QWEN_TURBO_SIGMAS)` 一行（否则 `NameError`）。
- **模块顶部缺 `import sys`**：`_apply_moss_spectrum` 新增的 `sys.modules` 登记依赖它，已补入导入列表。

### 说明

- 本次仅修复上述两处执行期缺陷，未改动任何模型文件名、采样参数、GLSL 调色值与系统提示词；`xiaoneng_Qwen2.1` / `xiaoneng_Moss` 的 schema 输入与默认值保持不变。
- Krea2 二采不受影响：其 latent 来自 `VAEEncode`（通道数由 VAE 决定），不走 `_empty_latent`。

## [0.18.6] - 2026-12-23

### Changed

- **全局只加载一个导演台（硬约束）**（`js/director_standalone.js`）：
  - `ensureDirectorNode()` 不再在任何时机自动新建导演台节点，独立模式只等待并加载工作流中已有的导演台，彻底消除启动竞态产生的空白节点。
  - 新增 `directorNodes()` / `enforceSingleDirector()`：锁定唯一主导演台（`mountedUI` → 主节点 id → 按时间线数据长度降序/id 升序），其余导演台节点面板一律标记 `data-xnd-inactive=1` 并隐藏、绝不放进外壳；`mount()` / `repairMount()` / `watchLoop()` 每轮强制收敛为单实例，`__xndDirectorInstances` 记录节点总数与激活数。
  - 清理主区时改为移除所有非当前 `.m3td` 直接子节点，CSS 保险同步收紧为「主区只显示第一个面板 + 非主节点强制隐藏」。

## [0.18.5] - 2026-12-23

### Added

- **关闭窗口前的任务运行提醒**（`js/director_standalone.js`）：顶栏新增「✕ 关闭」按钮，并每 2 秒轮询 `/queue` 获取 `queue_running` / `queue_pending` 实时状态。有任务运行时关闭会弹出不透明确认框，明确说明「关闭窗口不会停止 ComfyUI 服务、任务会继续在后台跑完并保存」，提供「继续等待 / 仍要关闭（后台继续跑）/ 停止任务并关闭」三个选项（后者调用 `/interrupt` + `/queue clear`）；直接点浏览器原生 × 或 Alt+F4 时通过 `beforeunload` 拦截提醒。
- **生成日志本地持久化**：日志行、阶段耗时汇总、整片完成时间与总耗时写入 `localStorage`（`xnd.standalone.runlog.v1`），重开导演台自动恢复本轮日志与汇总，不再因关闭窗口丢失；新一轮 `execution_start` 自动清空上一轮日志，点「清空」同步清除本地缓存。

## [0.18.4] - 2026-12-23

### Fixed

- **独立模式出现上下两套导演台界面**（`js/director_standalone.js`）：启动早期 `app.graph` 尚未载入工作流时，`ensureDirectorNode()` 会预先自动新建一个空白 `MiniMaxH3TimelinePlanner` 节点并挂载；工作流加载完成后真实导演台节点出现，`mount()` 又把第二套面板追加进 `.xnd-main` 而未清理旧面板，形成上下两套界面（一套无分段列表的空白节点面板、一套带完整分段与成片区的真实面板）。修复：
  - 工作流加载期间（启动 8 秒内且图为空）不再自动创建空导演台节点；仅当启动 8 秒后图中已有其他节点却完全没有导演台时才兜底创建。
  - `findDirectorNode()` 固定优先沿用已挂载节点，多个导演台节点按 node.id 升序稳定选取，避免切换目标。
  - `mount()` / `repairMount()` 清空主区中除当前面板外的所有残留面板，并新增 CSS 保险规则，主区永远只显示一套面板；`__xndBuild.panels` 记录面板数量便于核验。

## [0.18.3] - 2026-12-23

### Added

- **单节点图像整合**：新增 `xiaoneng_image_nodes.py`，把两张多节点画布工作流各自折叠为一个 ComfyUI V3 节点，并在 `__init__.py` 注册：
  - `xiaoneng_Qwen2.1`（整合自 `1.Qwen image 2.1.json`）：ResolutionSelector → Qwen2.1 一采（UNET/CLIP/VAE 加载、`TextEncodeQwenImage21` 语义、`ManualSigmas` 8 步 euler + CFG 1.0 + `QwenImage21Cache` 默认参数）→ 保存初稿 → Krea2 二采细化（1.2x bicubic + er_sde/beta 8 步 start 4/end 99）→ GLSL 调色 → AdjustContrast(0.8) → 保存 → 显存清理 + 提示音。
  - `xiaoneng_Moss`（整合自 `1.MOSS-Image.json`）：ResolutionSelector → MOSS 一采（`SpectrumMOSSImageAdaptive` 自适应加速 + er_sde/simple 25 步 CFG 2.5 + 可选 Switch 控制的提示词增强）→ 预览 → Krea2 二采细化 → GLSL 调色 → AdjustContrast(0.8) → 保存 → 显存清理 + 提示音。
  - 全部模型文件名、采样参数、GLSL 调色值、系统提示词与提示音设置均取自原工作流默认值；`js/director_play_sound.js` 同步接入两个新节点，完成执行后按 `sound_mode`/`sound_volume`/`sound_file` 播放提示音。

## [0.18.2] - 2026-12-23

### Added

- **成片自动载入**（`js/director_standalone.js`）：独立模式下导演台作为子图 OUTPUT_NODE 运行，`save_video` 输出不会按 `display_node` 归并回导演台节点，原版 `onExecuted` 因此不触发 `showFinalVideo`。新增 `/history` 轮询自动提取最新成片推入成片区，并在成片工具条增加「↻ 最新成片」按钮。
- **生成日志区**（`js/director_standalone.js`）：成品播放下方新增可拖动高度的日志面板，订阅 `minimax_h3_timeline_progress` / `execution_start` / `execution_error` 记录各阶段开始与耗时、阶段耗时汇总、成片文件名及「整片完成时间 / 总耗时」，支持一键清空。
- **LoRA 加载链**：
  - 后端 `minimax_h3_finite_segments.py` 新增 `apply_builtin_loras()` 与 `lora_stack` 输入，在 UNET（或外部 MODEL）之后按可选数量串接 LoRA，ComfyUI 与 Tela 原生加速（`record_tela_lora`）双路径生效；导演台节点 `minimax_h3_timeline_director.py` 透传 `lora_stack` 至内部采样器。
  - WebUI「设置 → 模型加载路径」最下方新增「LoRA 加载区」，可动态增删多行（LoRA 文件 / 强度 / 应用模式 auto·branch·fold·ref / 启用），点「完成」写入节点与本地并随工作流保存。

### Changed

- **百万像素改为仅下拉选择**（`js/director_standalone.js`）：禁用手动输入，只提供 `0.4 / 0.5 / 0.6 / 0.7 / 0.8 / 0.9 / 1.0` MP 七档；保留 `data-field="megapixels"`，原版分辨率联动照常生效；旧工作流或导演包中超出范围的数值自动规整到最近档位并显示。

### Fixed

- **时间线参考视频 / 视频原声分格边界**：生成选区与分段窗口高度由 144px 收紧为 94px（仅覆盖「26px 标尺 + 94px 参考视频轨」），不再侵入下方 50px 的「视频原声」轨，与左侧标签按同一水平线分界。
- **提示词区双层滚动条与滚轮失效**：去掉富文本层内层滚动条，高度随内容自适应，只保留外层段列表一条滚动条；在 `#xnd-shell` 捕获阶段接管滚轮，阻止原版 `forwardWheel` 把滚轮转发给 ComfyUI 画布，滚动条直接响应鼠标滚轮。
- **成片播放窗口偏小**：成片视频窗口由 150px 放大到 190px，与低清监看同高。
- **生成过程中工作台内容突然消失**：新增 `repairMount()` + MutationObserver 运行期自愈，检测面板根节点被移出 `.xnd-main`、被写入 `display:none !important` / `height:0px` / `opacity:0` 或三栏结构被重建时立即恢复挂载与增强。
- **设置窗口背景完全不透明**：遮罩改为实色 `#070a10`（浅色 `#e6ecf5`），面板与页眉页脚全部强制实色，移除半透明与模糊；`installShellStyle()` 每次启动刷新样式内容，避免旧版 style 残留。

## [0.18.1] - 2026-12-23

### Added

- **工具条「▶ 运行」按钮**（`js/director_standalone.js`）：放在 ComfyUI 引擎指示灯后，点击直接调用 `app.queuePrompt(0, 1)` 提交当前导演台工作流。
- **提示词占位符缩略图化**：段提示词中的 `<Picture N>` / `<Audio N>` 自动渲染为带缩略图（图片）/音符图标（音频）的引用 chip；支持直接输入 `@` 或点「@ 引用素材」手动插入图片/音频，双击 chip 可移除。编辑层与隐藏的原生 textarea 实时同步，后端收到的仍是原样占位符文本，功能零改动。

### Changed

- **「提示词编号」标签下移**：从右栏底部搬到中栏提示词输入框下方。
- **去掉段内参考图片/音频加载区**，提示词富文本编辑区占满段卡片并进一步增大。

### Fixed

- **设置弹窗背景透明**：弹窗原先挂在 `document.body` 下，取不到定义在 `#xnd-shell` 上的配色变量导致面板透明、文字看不清；现改挂到 `#xnd-shell` 内并在弹窗自身兜底定义实色变量，遮罩加深为不透明深灰（浅色主题同步适配）。
- **「视频原声」标签格对齐**：显式锁定标签列顶部 26px 偏移与标尺高度 26px 一致，标签列加宽到 118px 并禁止文字/开关换行；时间线默认高度由 246px 收紧到 176px，消除轨道下方多余空白，使视频原声轨与标签格紧贴时间线下方对齐（仍可上下拖动调高）。

## [0.18.0] - 2026-12-23

### Changed

- **独立软件模式 WebUI 重编排为「工作室三栏」**（`js/director_standalone.js`）：所有原版 DOM 区块仍在 `ui.root` 内搬运，事件绑定与面板逻辑零改动。
  - **外壳顶栏**：只保留品牌「小能导演台」、引擎连接 / 队列状态、深浅主题切换与「设置」；删除品牌后的「MiniMax H3 · Workbench」副标题。
  - **主工具条**：按「项目/包/分段操作 → 画幅 → 引擎 → Tela/ComfyUI 运行指示灯 → 状态/进度」分组；「引擎（自动 / Tela / ComfyUI）」紧邻 Tela 指示灯之前，保留「引擎」字样；删除「Tela 加速」文字描述、「播放头分段」与「匹配最近空隙」按钮。
  - **左栏**：独立参考图片与独立参考音频纵向堆叠，列表超出自动出滚动条；删除素材框内拖拽排序等说明文字。
  - **中栏**：时间线（含参考视频轨、视频原声轨、叠加的分段窗口与段间引导接缝芯片）＋ 检查器，与分段提示词区之间新增可上下拖动的分隔条；删除「分段列表」多余文字。
  - **右栏**：低清监看（时间码/片段名 HUD）＋ 生成阶段进度（恢复显示，此前被 CSS 隐藏）＋ 成片播放三张独立卡。
- **段间引导以各段设定为准**：删除全局「引导帧数 默认 39」控件；「开启全局引导」按各段自身 `guideFrames` 恢复，导入导演包时以包内 `continuityFromPrev` / `guideFrames` 为准，统一 39 不再覆盖单段设置。

### Added

- **深浅双主题**：顶栏 `◐` 一键切换，选择保存在浏览器本地。
- **设置「完成」持久化**：点「完成」把当前设置写回导演台节点并记入浏览器本地，下次打开自动回填，无需先手动保存工作流。
- **成片全屏播放**：成片控制条新增「⛶ 全屏」，用原生 Fullscreen API 按视频分辨率等比自适应窗口。

## [0.17.1] - 2026-12-22

### Removed

- **删除 Agent API 接口**：设置面板移除 Agent API 区块（接口地址、API 密钥、测试调用按钮），同步移除后端同源代理 `agent_api.py`（`POST /xiaoneng-director/agent/call`、`GET /xiaoneng-director/agent/status`）及 `__init__.py` 中的注册。设置面板现仅保留 6 个分组：模型加载路径、种子、生成控制、低清预览、段间清理显存、视频保存路径。

## [0.17.0] - 2026-12-22

### Added

- **顶栏「打开 ComfyUI」改为「设置」**：独立软件模式不再提供回到完整 ComfyUI 界面的按钮，改为打开一个集中管理全部生成参数的设置面板（模态框）。
  - **模型加载路径**：扩散模型、文本编码器、视频 VAE、音频 VAE 四个下拉，选项实时读取自节点控件（即后端模型目录），当前值不在列表里时自动补选。
  - **种子**：种子数值 + 「生成后」控制模式（固定 / 随机 / 递增 / 递减 / 递增循环）。控制模式控件不随工作流序列化，因此额外记入节点 `properties`，重新载入后自动恢复。
  - **生成控制**：采样器、调度器、采样步数、去噪强度。
  - **低清预览**：低清实时预览开关 + 预览间隔步数。
  - **段间清理显存**：auto / off / light / full。
  - **视频保存路径**：保存前缀（支持 `%date%` / `%节点名.控件名%` 标记展开）。
  - 所有修改即时写回导演台节点控件（与面板 `_setWidgetValue` 同一写入路径），随工作流一起保存；Esc 或点击遮罩关闭。
- **Agent API 接口调用**：设置面板新增 Agent API 区块，可填写接口地址与 API 密钥（保存在浏览器本地），并提供「测试调用」按钮验证连通性。
  - 新增后端同源代理 `agent_api.py`：`POST /xiaoneng-director/agent/call` 转发请求（绕开浏览器 CORS，支持 Bearer 鉴权、自定义方法/请求体、响应截断到 4 KB）；`GET /xiaoneng-director/agent/status` 报告 ComfyUI 内置 comfy-agent 是否可用。

### Changed

- 设置面板与工作台同色系深色主题，分组卡片式布局，窄屏自动适配。

## [0.16.0] - 2026-12-22

### Changed

- **独立软件模式改为「工作台」布局**：不再把面板原样铺满整屏，而是按功能重新编排为三栏工作台，并加上顶部品牌栏。
  - **左栏 · 素材与分段**：参考图片/参考音频/独立参考视频槽位、分段与提示词编辑。
  - **中栏 · 主舞台**：工具栏（新建/导入/导出/清理、分段与引导帧操作）、生成设置（引擎、比例、百万像素、选区、二采等）、时间线、选区检查器、低清预览。
  - **右栏 · 成片与提示词**：成片播放区、提示词标签。
  - **顶栏**：品牌标识、引擎连接 / 队列状态、「打开 ComfyUI」按钮；窄窗口下次要文字自动收起。
  - 各区块统一为圆角卡片（深色主题），工具栏与设置栏在窄列内自动换行；窗口 ≤ 800px 时中栏独占一行、左右两栏并排换行，≤ 560px 时全部单栏。
  - 实现方式不变：仍把已渲染的面板 DOM 搬进外壳（`js/director_standalone.js` 的 `restructure()`，幂等，工作流重载后自动重挂），面板逻辑与交互全部保留。

### Fixed

- **工作台被钉成 840px 宽（右侧大面积留白）**：面板的节点布局逻辑会继续给面板的 DOM 宿主写入 `width / min-width / height !important` 内联样式，面板被搬进工作台后宿主变成了工作台主区域，导致整个工作台被钉在节点宽度。现在挂载时及每次轮询都会清除宿主上的这些内联尺寸（`releaseHostSizing()`），并恢复宿主的滚动与点击能力。

## [0.15.0] - 2026-12-22

### Added

- **方案 3：独立软件模式（EXE 启动器）**：ComfyUI 继续在后台承担生成引擎，用户只看到铺满全屏的「小能导演台」窗口；节点画布、菜单、侧栏全部隐藏。不是 PySide6 原生重写，现有 HTML/JS 面板与全部功能原样复用。
  - **独立页面 `/xiaoneng-director`**：带品牌的启动画面 + 内嵌 ComfyUI 独立模式 + 引擎连接/队列状态指示 + 掉线提示 + 一键返回 ComfyUI 完整界面。
  - **全屏面板壳**：新增 `js/director_standalone.js`，自动查找（没有则新建）`MiniMaxH3TimelinePlanner` 节点，将已渲染的导演台 DOM 整体搬进全屏外壳；工作流重载后自动重新挂载。独立模式下时间轴 240px、预览区最高 76vh，宽屏优先。
  - **启动器 `standalone/launcher/xiaoneng_director.py`**：双击 EXE 后，若引擎未运行则用 ComfyUI 自带的 Python 无窗口后台启动（复用 `start_comfy_vramfix.bat` 的参数），就绪后通过 Edge/Chrome app 模式打开无边框窗口；引擎脱离启动器持续运行。
  - **已打包 `standalone/launcher/XiaonengDirector.exe`**（约 34 MB，含图标），另有免打包的 `启动小能导演台.bat`。启动器自动向上探测 ComfyUI 根目录；可用同目录 `config.json` 覆盖路径、端口和浏览器。
  - **冒烟测试**：`tests/smoke_standalone.py` 验证页面路由、页面内容、引擎路径探测与窗口模式。

### Fixed

- 「选区起点 / 参考时长」调整为「选区起点 / 选区终点」，顺序为起点在前、终点在后；终点框现在显示和接受 `起点 + 时长`，写回内部仍保存 duration。
- 补齐 0.14.0 分辨率选择器与成片播放区遗漏的 13 个中英文词条；本地化冒烟测试通过。
- 独立软件模式跳过节点高度同步，避免面板被节点尺寸逻辑干扰。

## [0.14.1] - 2026-12-22

### Changed

- 隐藏旧的「生成时长」原生控件，在设置栏内提供生成时长输入，并放在选区起点之前；宽/高原生控件继续隐藏，由比例 + 百万像素选择器驱动。

## [0.14.0] - 2026-12-22

### Added

- **分辨率选择器（移植自 AIMixer/ComfyUI_MiniMaxH3_Director）**：导演台不再手动输入宽/高，改为在设置栏选择「比例 + 百万像素」，宽和高自动计算并对齐到 32 的倍数。
  - **新增 `js/resolution_selector.mjs`**：8 个比例预设（1:1 方形 / 2:3 竖版照片 / 3:2 横版照片 / 3:4 竖版标准 / 4:3 标准 / 9:16 竖屏 / 16:9 宽屏 / 21:9 超宽）+「自定义」。默认 16:9 @ 0.4 MP = 864×480（官方模板默认）。像素预算范围 0.1–16 MP。公式：`scale=√(MP×1024²/(w比例×h比例))`，宽高各自 `round(dim×scale/32)×32`。
  - **前端集成**：设置栏新增比例下拉、百万像素输入、自定义宽×高输入与实时分辨率读数。选预设时显示百万像素框，选「自定义」时显示宽×高框。计算结果写回节点 `width`/`height` 控件（后端实际消费的就是这两个控件）。选择持久化到 `timeline_data` 的 `resolution` 字段，随工作流保存/还原。
  - **旧工作流兼容**：载入时若状态无可用选择，从节点当前 `width`/`height` 反推比例（吸附到 32 后比例会有偏移，故反推用相对容差 `2% + 32/短边`）；预设导入（`applyPresetPayload`）同样按预设宽高重新同步选择器。
  - **后端兜底**：`MiniMaxH3TimelinePlanner.execute()` 新增 `_resolve_selection_size()`——时间线状态带预设比例时以「比例+百万像素」重算宽高（与前端同一公式的 Python 移植），防止过期的 width/height 控件值覆盖用户选择；自定义/无选择/API 直连时沿用传入宽高。
  - 39 项前端数学检查 + 41 项后端检查通过（含逐预设×多 MP 的前后端公式一致性验证）。

## [0.13.2] - 2026-12-22

### Changed

- **导演台高级参数隐藏范围扩大**：`MiniMaxH3TimelinePlanner` 的隐藏控件由 13 项增至 18 项——追加 `sampler_name`（采样器）、`scheduler`（调度器）、`steps`（采样步数），以及 `format` 动态下拉的两个子控件 `format.codec`（编解码器）与 `format.codec.encoding`（编码模式）。全部**值保留、照常随工作流序列化**；画布上仍可见的控件仅剩：`width` / `height` / `generation_seconds` / `timeline_data` / 四个模型文件 / `seed` / `live_preview` / `live_preview_every` / `segment_cleanup` / `filename_prefix`。
- **format 子项前缀匹配**：动态下拉子控件的序列化名为点号嵌套形式，隐藏器改用 `/^format\./` 前缀匹配（`js/director_video_preview.js` 的 `HIDDEN_WIDGET_NAME_PATTERN`），同时覆盖 `format.codec`、`format.codec.encoding` 及潜在的 `format.*.crf`。
- **400ms 轮询兜底隐藏**：`setupDirectorPreview` 的 `apply()` 轮询中追加幂等隐藏调用，确保用户切换 `format` 选项导致子控件重建后，子控件也在一个轮询周期内重新收起（此前仅依赖 `onNodeCreated` / `onResize` / `onConfigure` 钩子）。

## [0.13.1] - 2026-12-22

### Added

- **导演台成片播放区**：在「低清视频监看」面板右侧新增独立的成片播放区（`.m3td-preview-final`）。渲染完成后（子图 OUTPUT_NODE 的 `executed` 事件按 `display_node` 归并进导演台节点），`onExecuted` 钩子自动把保存的视频放进该播放区并支持自动播放（受 `autoplay` 控件控制）、手动播放/暂停、一键清除；队列结束或新建项目时自动清空。监看栏网格由 2 列改为 3 列（低清监看 / 信息栏 / 成片播放）。
- **高级参数控件隐藏**：`MiniMaxH3TimelinePlanner` 上 13 个控件默认收起（`denoise`、`continue_audio_latent`、`ref_image_size`、`fps`、`bit_depth`、`color_space`、`format`、`autoplay`、`clean_ram`、`clean_vram`、`sound_mode`、`sound_volume`、`sound_file`），**值保留、照常随工作流序列化**。隐藏器与 `timeline_data` 同样幂等，在 `onNodeCreated` / `onResize` / `onConfigure` 后反复执行（Nodes 2.0 会在布局时重建 DOM 部件）。
  - 保留可见的控件：`width` / `height` / `generation_seconds` / `timeline_data` / 四个模型文件 / `sampler_name` / `scheduler` / `steps` / `seed` / `live_preview` / `live_preview_every` / `segment_cleanup` / `filename_prefix`。
  - 实现于 `js/director_video_preview.js` 的 `hideDirectorAdvancedWidgets()`，由 `setupDirectorPreview` 与主扩展的生命周期钩子调用。

## [0.13.0] - 2026-12-22

### Added

- **导演台一站式整合（#11 吸收 #58/#82/#88/#90，画布单插件单节点）**：`MiniMaxH3TimelinePlanner` 升级为「一站式导演台」——在画布上只保留这一个节点即可完成时间线编辑 → 采样 → 保存视频 → 显存清理 → 播放提示音的完整流程，不再需要 `XB_ToolBox` 插件。
  - **`enable_expand=True` 子图架构**：`execute()` 用 `GraphBuilder` 构建子图 `FiniteSegmentSampler → DirectorSaveVideo → VRAMCleanup → PlaySound` 串行执行。采样器输出（Merged Frames / Merged Audio）经连线喂给内建保存节点；清理与提示音串在保存之后。
  - **内建保存节点 `MiniMaxH3DirectorSaveVideo`**（`is_output_node=True, is_dev_only=True`）：完整吸收 `XB_SaveVideo` 的保存逻辑（`VideoFromComponents` → 解析容器/编解码/CRF → `resolve_filename_prefix` 日期标记展开 → `folder_paths.get_save_image_path` → `video.save_to` → `ui.PreviewVideo`）。因父节点 `output_ui` 在子图完成时被清空（`execution.py:510`），视频预览挂在子图内这个 OUTPUT_NODE 上，前端按 `display_node` 归并回导演台节点。
  - **#11 吸收 25 个控件**：采样器 14 项（模型文件/文本编码器/视频 VAE/音频 VAE/采样器/调度器/步数/去噪/种子/续接音频/参考图尺寸/实时预览/预览间隔/段间清理）+ 保存 6 项（文件名前缀/fps/位深/色彩空间/编码格式/自动播放）+ 清理 2 项（内存清理/显存清理）+ 提示音 3 项（模式/音量/文件）。`is_output_node=True` 保证单节点工作流下它进入初始执行列表。
  - **文件名前缀标记展开移植**：`resolve_filename_prefix` 及配套 `%date:yyyy-MM-dd%` / `%节点名.控件名%` 展开（源自 `XB_ToolBox/libs/xb_paths.py`）内建到导演台模块。

### Changed

- **前端整合（Task #35）**：新增 `js/director_video_preview.js`，吸收 `XB_ToolBox` 的 `xb_video_preview.js` / `xb_preview_restore.js` / `xb_save_video.js` 三个模块——自动播放/悬停出声、节点尺寸钉住（`directorPinnedSize`）、输出记忆与还原（properties + `/history` 双通道）、文件名前缀标记展开。导演台节点 `onNodeCreated` 时挂载预览控制，`onExecuted` 记录输出，`onConfigure` 还原预览。
  - **提示音钩子扩展**：`js/director_play_sound.js` 现在同时监听 `MiniMaxH3TimelinePlanner`（`display_node` 归并后其 `onExecuted` 触发）与独立的 `MiniMaxH3PlaySound`，控件值从画布节点读取（`sound_mode`/`sound_volume`/`sound_file`）。
  - **dev-only 节点跳过**：`MiniMaxH3DirectorSaveVideo` 加入 `DEV_ONLY_NODE_NAMES`，`beforeRegisterNodeDef` 直接 return，不出现在画布节点菜单。
- **工作流 JSON 手术（Task #34）**：`user/default/workflows/0.MiniMax H3导演台.json` 与 `example_workflows/` 同名文件重排为单节点拓扑——删除 #58/#82/#88/#90，#11 的 `widgets_values` 重排为 29 项新控件序列；旧配置（种子 666、段间清理 full、四个模型文件、保存参数、提示音音量等）全部迁移到 #11 的新控件位，零丢失。`MarkdownNote`（#86）按用户裁定保留未动。

### Fixed

- **`copy` 未定义 bug**：`_timeline_for_prompt_index` 中 `copy.deepcopy` 误用裸名（文件内别名为 `_copy`），导致 `#11.execute()` 在空时间线下抛 `NameError`。已修正为 `_copy.deepcopy`。

### Verified

- Python 全链验证：插件加载 36 个节点；`#11` schema（`is_output_node=True`、`enable_expand=True`、29 控件、输出 `VIDEO`）；dry-run 子图四节点（sampler/save_video/cleanup/sound）class_type 全部可解析且注册；`MiniMaxH3DirectorSaveVideo` schema 正确。
- 前端验证：`director_video_preview.js` / `director_play_sound.js` / `minimax_h3_timeline_director.js` / `segment_windows.mjs` 全部通过 `node --check`。
- 前端机制实证：核心前端 `executed` 监听器按 `display_node || node` 查找节点（`getNodeByExecutionId`）→ 写 `nodeOutputs[display_node]` → 触发该节点 `onExecuted`，确认子图 OUTPUT_NODE 的预览自动归并到 #11。

## [0.12.0] - 2026-12-22

### Added

- **显存/内存清理与执行提示音整体内建**：新增 `director_utility_nodes.py`，导演台自带两个 utility 节点，画布不再需要 `XB_ToolBox` 的 `XB_VRAM_Cleanup` 与 `comfyui-custom-scripts` 的 `PlaySound|pysssss`。
  - **`MiniMaxH3VRAMCleanup`**：逐行镜像 `XB_VRAM_Cleanup` 的双布尔语义（`clean_ram` / `clean_vram` 默认全开）与 `any_input` → `any_output` 直通；清理链路完整保留——卸载已加载模型（`unload_all_models`）、`gc.collect()`、`soft_empty_cache()`，并支持 AIMDO 水位重置（`vbars_reset_watermark_limits`）。额外输出 `free_before_mb` / `free_after_mb` 两个 INT，返回中文五维报告（内存 / 显存空闲 / torch 已分配与预留 / 已加载模型数 / aimdo 占用）。
  - **`MiniMaxH3PlaySound`**：后端为 NOP 节点，`fingerprint_inputs()` 返回 `float("NaN")` 保证每次执行都不命中缓存；`execute()` 直通输入并回 `ui={"a": []}` 触发前端 `onExecuted`。保留 pysssss 的三个控件语义（`mode` = always / on empty queue、`volume`、`file`）。
  - **前端播放钩子** `js/director_play_sound.js`：以 `XB_ToolBox` 的 `xb_play_sound.js` 为蓝本实现——`Audio` 元素 Map 缓存复用、`app.ui.lastQueueSize` 非数值容错、`audio.currentTime = 0` 支持重复播放、`play()` 的 Promise 拦截失败给出中文提示（浏览器自动播放策略需先与页面交互一次）。
  - **自带音频资产** `js/assets/notify.mp3`（74396 字节）：经 `/extensions/xiaoneng-director/assets/notify.mp3` 提供服务（ComfyUI `server.py` 的 `web.static` 服务整个插件目录）。`file` 控件可填裸文件名、`子目录/xx.wav` 或 `https://` 完整网址。

### Changed

- **两份示例工作流手术：节点 82 / 88 换为导演台内建节点**：`example_workflows/0.MiniMax H3导演台.json` 与用户 `user/default/workflows/0.MiniMax H3导演台.json` 中——
  - 节点 82 `XB_VRAM_Cleanup` → `MiniMaxH3VRAMCleanup`，输入改为 `clean_ram`/`clean_vram`/`any_input`，输出改为 `any_output`/`free_before_mb`/`free_after_mb`；
  - 节点 88 `PlaySound|pysssss` → `MiniMaxH3PlaySound`，输入改为 `any`/`mode`/`volume`/`file`，输出为 `*`；
  - 两者的位置、尺寸、标题（「提示音📢」）、`pos`/`size` 与全部连线（link 113、link 126）逐字保留；节点 86 `MarkdownNote` 按用户裁定**保留未动**；`last_node_id`(89) 与 `last_link_id`(130) 不变。
- **画布只剩两个插件**：至此画布上仅需导演台插件（`xiaoneng-director`）+ `XB_ToolBox` 的 `XB_SaveVideo`（外加保留的 `MarkdownNote`）。

### Verified

- 两份工作流完整性校验 **零错误**：无悬挂连线、`last_link_id` 一致、「采样」子图（`2ab34d65-…`，1 inputs / 13 inputs / 15 links）与实例子节点 72 未受波及、未涉及节点逐字节保留。
- 全量回归：**16 个 Python smoke 测试全部通过**（含新增 `smoke_utility_nodes.py`：schema / 双开关 / NaN 指纹 / 直通 / MB 报告断言）；**10 个 mjs 前端测试 9 PASS**（含新增 `utility_nodes_absorb.test.mjs`：后端类与注册、前端钩子、工作流手术四组断言），`prompt_asset_assignment` 为既有失败（HEAD 中测试期望 `segmentNoteGlobal` 而 JS 用 `segmentNote`，与本改动无关）。

## [0.11.0] - 2026-12-22

### Added

- **模型加载器整体内建进导演台采样节点**：`MiniMaxH3FiniteSegmentSampler` 新增四个自带下拉控件——「模型文件」（`unet_name`，等价 `UNETLoader`）、「文本编码器」（`clip_name`，等价 `CLIPLoader`，H3 用 `minimax` 类型）、「视频 VAE」（`video_vae_name`）、「音频 VAE」（`audio_vae_name`）。扩散模型 / 文本编码器 / VAE 的加载全部收进导演台节点，工作流不再需要任何加载器节点。
  - 新增 `load_builtin_unet()` / `load_builtin_clip()` / `load_builtin_vae()`：下拉选项在 `define_schema()` 阶段从 `folder_paths` 实时枚举（`diffusion_models` / `text_encoders` / `vae`），默认值按文件名智能挑选（优先含 `minimax`/`h3` 者）。`load_builtin_clip` 走 `comfy.sd.load_clip(clip_type=MINIMAX)`，`load_builtin_vae` 支持 `pixel_space` 伪文件。
  - **向后兼容**：`model` / `clip` / `vae` / `audio_vae` 四个类型输入改为 `optional`。外部连线优先——旧工作流接了加载器时仍用外部对象；未连线时用内建下拉加载。空下拉给出明确中文 `ValueError` 指引，而非费解的 `FileNotFoundError`。
  - 采样节点输入槽 17 → 21，与前端 `compressWidgetInputSlots` 按输入数组位置重算 `target_slot` 的序列化契约一致。

### Changed

- **两份示例工作流移除「模型」子图**：`example_workflows/0.MiniMax H3导演台.json` 与用户 `user/default/workflows/0.MiniMax H3导演台.json` 删除「模型」子图定义（`61f46ce8-…`，内含 `UNETLoader`/`CLIPLoader`/`VAELoader`×2）及其顶层实例节点 69、四条 MODEL/CLIP/VAE 连线。「采样」子图外部输入 9 → 13（在 `finite_plan` 后插入四个 COMBO 控件），实例节点 72 同步暴露四个模型下拉并写入原加载器的文件名。子图内连线 `target_slot` 按新输入数组位置重算（seed/live_preview/live_preview_every/segment_cleanup 各 +4），新增四条 `-10→68` 的 COMBO 转发连线。画布上现在只需导演台插件 + `XB_SaveVideo` 两个插件。

### Fixed

- **Python 源文件行尾回归**：本会话若干 Python 写回操作把 13 个 `.py` 文件从 LF 改成了 CRLF（Windows 默认换行），导致 `segment_selective_run.test.mjs` 的 `continue\n` 断言失配。统一归一化回 LF，与 git HEAD 一致；该测试恢复 PASS。

### Verified

- 两份工作流 JSON 通过完整性校验：无悬挂连线（顶层 + 子图 + 实例子节点）、`last_link_id` 一致、未涉及节点（规划器/保存视频/显存清理/备注/提示音）逐字节保留。
- 全量回归：16 个 Python smoke 测试 + 9 个 mjs 前端测试。`segment_selective_run` 由 FAIL 转 PASS；`prompt_asset_assignment` 为既有失败（HEAD 中测试期望 `segmentNoteGlobal` 而 JS 用 `segmentNote`，与本改动无关）。
- 内建加载器下拉默认值实测解析到 `E:\models\…` 真实文件，与原「模型」子图加载器控件值逐字一致。

## [0.10.9] - 2026-12-22

### Added

- **采样节点内建编排进导演台**：`MiniMaxH3FiniteSegmentSampler` 新增四个自带控件——「采样器」（`sampler_name`，等价 `KSamplerSelect`，默认 `euler`）、「调度器」（`scheduler`，等价 `BasicScheduler`，默认 `simple`）、「采样步数」（`steps`，默认 8）、「去噪强度」（`denoise`，默认 1.0）。采样栈整体内建进导演台节点，工作流不再需要手动摆 `KSamplerSelect`/`BasicScheduler`。
  - 新增 `build_builtin_sampler()`（`comfy.samplers.sampler_object`）与 `build_builtin_sigmas()`（逐行复刻 `BasicScheduler.execute`：`denoise<1` 时按 `steps/denoise` 生成完整调度再切片 `[-(steps+1):]`，`denoise<=0` 返回空张量）。
  - **向后兼容**：原 `sampler`/`sigmas` 输入改为 `optional`。外部连线优先——旧工作流接了 `KSamplerSelect`/`BasicScheduler` 时仍用外部对象；未连线时用内建控件构造。三条采样路径（SelfLift / Tela `MiniMaxH3InternalSampler` / 原生 `SamplerCustomAdvanced`）消费解析后的 sampler/sigmas 不变。
  - 保留全部生成控制选项：种子（`seed` + `control_after_generate`）、续接音频（`continue_audio_latent`）、参考图尺寸（`ref_image_size`）、低清实时预览（`live_preview`/`live_preview_every`）、段间显存清理（`segment_cleanup`）。

### Changed

- **示例工作流与工作流实例同步内建**：`example_workflows/0.MiniMax H3导演台.json` 与用户 `user/default/workflows/0.MiniMax H3导演台.json` 的「采样」子图移除手动 `KSamplerSelect`(66)/`BasicScheduler`(67) 及其连线，导演台采样节点直接暴露内建控件；同时移除冗余的「加速插件」子图实例（加速已由 `wrap_model_with_comfy_accelerators()` 在 `engineForce=comfyui` 时自动注入），模型改为从「模型」子图直连「采样」子图。子图内连线 `target_slot` 按新输入数组位置重算，与前端 `compressWidgetInputSlots` 的序列化契约一致。

### Fixed

- **`tests/smoke_timeline_segments.py` 两处过时断言**：
  - `MiniMaxH3FiniteAudioTrimTail==1` 是旧「双裁头」方案遗留，现行方案为 `MiniMaxH3SegmentAudioRestore` 逐段裁头 + `AudioConcat` 拼接；改为断言 `AudioRestore==3`、`TrimTail==0`、`AudioConcat==2`。
  - 两阶段上采样器 mock 只覆盖了 `get_filename_list`，但 `checkpoint_is_h3_compatible()` 会按 `folder_paths.get_folder_paths` + `os.path.isfile` + safetensors 头查真实磁盘；mock 名改为磁盘上真实存在的 `h3_upscaler_lms_v0.1.safetensors`。
- **`tests/smoke_pack_guide.py` 契约过时**：断言「默认每缝 39 帧引导」，但 v0.9.9 起引导需同时满足包级 `continuityEnabled` 主开关与段级 `continuityFromPrev`，缺省为硬切；按现行契约改写用例（缺省硬切、仅 overlap 不足、主开关+overlap 生效、逐段 `continuityFromPrev`）。

### Verified

- 全量 16 个 smoke 测试回归通过：`smoke_finite_segments`、`smoke_tela_native_accel`(54)、`smoke_tela_accel_e2e`(29)、`smoke_i18n`、`smoke_tela_whitelist`(9)、`smoke_timeline_segments`、`smoke_pack_guide`、`smoke_drift_control`、`smoke_latent_guide`、`smoke_planner_outputs`、`smoke_presets`、`smoke_self_check`、`smoke_tela_lora`、`smoke_tela_progress_preview`(33)、`smoke_text_to_video`。
- 内建采样路径实测：`sampler=None`/`sigmas=None` 时正确构图 `3×SamplerCustomAdvanced` + `3×MiniMaxH3TimelineEncoder`；外部显式传参的旧路径不受影响。

## [0.10.8] - 2026-12-22

### Fixed

- **`tests/smoke_finite_segments.py` 三处过时断言修复**（此前遮挡了加速编排断言的执行）：
  - 第 181 行 `images` 数量期望 `[2,1,1]`、第 182 行 `audios` 期望 `[1,1,0]` 是旧的「段 bin 独占槽位」语义遗留。现行 `_merge_indexed_segment_assets()` 是 AIMixer `merge_indexed_refs` 语义——段 bin 只覆盖同槽位，未占槽位保留库资产；库有 2 图 2 音，故每段合并后都是 `[2,2,2]`/`[2,2,2]`。改为实测值。
  - 第 198/233 行 `MiniMaxH3FiniteAudioTrimTail` 断言是旧「双裁头」方案遗留：该节点已被 `MiniMaxH3SegmentAudioRestore` 内的逐段裁头对齐取代（见 `minimax_h3_finite_segments.py` 2968-2970 行注释）。改为断言 `AudioConcat` 数量（3 段拼 2 次）与 `AudioRestore` 数量（3 段）。
  - 修复后第 253-284 行的「引擎驱动 ComfyUI 加速栈」断言得以真正执行并通过：`engineForce=comfyui` 注入三个加速节点、`tela`/`auto` 不注入、缓存键按引擎隔离。
- **加速注入日志在控制台不可见**：`wrap_model_with_comfy_accelerators()` 的两条 `logging.info` 在 ComfyUI root logger（WARNING 级）下被丢弃，用户看不到「加速已注入/已存在跳过」。改为 `logging.warning`。同类问题一并修复：`selflift_runtime/nodes.py`（7 处）与 `tela_handoff.py`（8 处）中所有用户可见的状态日志（阶段开始/完成、引擎回退、资格放行、预览推送统计）从 `logging.info` 升为 `logging.warning`；`logging.debug` 的逐帧计时/调试明细保持不变。

### Verified

- **三个 ComfyUI 加速节点的运行时可解析性**（此前只是静态核查，本次实测确认）：
  - `BlockSparseAttention`（ComfyUI 核心 `comfy_extras/nodes_sparse_attention.py`，经 `BlockSparseAttentionExtension` 注册）在 `init_extra_nodes()` 后进入 `NODE_CLASS_MAPPINGS`，`execution.py` 可解析。
  - `MiniMaxH3TeaCache`（`custom_nodes/ComfyUI-MiniMaxH3-TeaCache`）与 `PathchSageAttentionKJ`（`custom_nodes/comfyui-kjnodes`）经 `load_custom_node()` 加载后均进入 `NODE_CLASS_MAPPINGS`。
  - `BlockSparseAttention` 的 `DynamicCombo` 扁平点键 `"selection.keep_percent"` 经 `get_finalized_class_inputs()` + `build_nested_inputs()` 正确展开为 `{"keep_percent": 30, "selection": "spark-attn"}`，与 `execute()` 期望的 dict 匹配。
  - `sageattention` 库已安装（`PathchSageAttentionKJ` 的运行时依赖）。

### Changed

- **「Tela 原生加速」面板隐藏，加速随引擎选择自动切换**（用户裁定）：
  - 导演台引擎选择框旁的 8 项手动开关（总开关、Spark、Spark 保留比例、跨步缓存、缓存阈值、块级 KV 复用、参考图 KV 缓存、CUDA Graph）全部移除，替换为一行状态标签：引擎选 **Tela/自动** 时显示「Tela 原生加速：自动」，选 **ComfyUI** 时显示「ComfyUI 加速：自动」，悬停可见该方案的具体内容。
  - 后端分流逻辑本来就是引擎驱动的，本次未改后端：`engineForce=tela`（或 auto 判定走 Tela）→ 8 项原生加速按默认值自动生效；`engineForce=comfyui` → 原生开关自动失效，改由 `wrap_model_with_comfy_accelerators()` 注入 TeaCache + SageAttention + BlockSparseAttention 三个加速插件。
  - `timeline.telaAccel` 配置块保留：老工作流里的取值依然被读取并作为默认值生效（不破坏已保存的工作流）。
  - 前端契约测试 `tests/tela_native_accel.test.mjs` 按新语义重写（面板已移除、状态标签随引擎切换）；i18n 中英文字典同步替换为 4 个新键（`accelAutoTela/accelAutoComfy` + 各自 Hint）与切换提示 `accelEngineHint`。

## [0.10.7] - 2026-12-22

### Fixed

- **关闭「原生加速」总开关会连带关掉低清视频监看**: `build_engine_options()` 此前写成 `("preview", accel.preview if accel.enabled else "off")`——把「预览」当成了加速手段。可预览缓冲是 Tela 的**监视功能**（是否保留解码后的 RGB 缓冲），与是否加速无关。关闭总开关本是为了做 A/B 对照，结果把监看面板一起弄没了、无法对比。现在预览与加速总开关**解耦**，`preview` 恒等于用户在面板上选的档位（默认 `auto`）。
- **关闭「原生加速」总开关会连带丢掉量化格式，DiT/文本精度与 ComfyUI 侧不一致**: `to_options()` 此前以 `if not self.enabled: return []` 开头，把 `quant dit=` / `quant text=` 一并丢弃——但量化格式描述的是**Tela 加载的权重精度**，不是加速手段。丢掉后 Tela 回落到自己的默认精度，显存占用与出片结果都会变，A/B 对照的基准就不成立了。现在量化键**无条件保留**，只由 `TelaAccelConfig.off()` 这个「完全复刻旧行为」的构造器显式清空。
- **`TelaAccelConfig.__init__` 会把显式的空量化格式回填成 `int8`**: `self.dit_quant = str(dit_quant or "int8")` 中的 `or` 让 `dit_quant=""` 被静默改写成 `"int8"`，导致上面 `off()` 的清空语义完全失效。改为仅在参数为 `None` 时才取默认值，显式空串原样保留。
- **随附 Tela DLL 不支持 `step-cache=liteca`**（原计划项已撤销）: 用随附 `tela.dll`（`tela_build_v0522`）的**真实解析器**逐键实测，`step-cache` 的合法值域为 `off / reuse / tea / taylor / reuse+tea / reuse+taylor`，报 `step-cache=liteca: off, reuse, tea, taylor, reuse+tea or reuse+taylor`；DLL 字符串表中亦不存在 `liteca`。插件前后端现有的取值列表与 DLL **完全一致**，无需改动。

### Changed

- 版本号升至 `0.10.7`；工作流文件本身无需改动。
- 测试同步：`tests/smoke_tela_native_accel.py`（54 项）、`tests/smoke_tela_accel_e2e.py`（29 项）新增「关闭总开关后 `preview` 与 `quant` 依然保留、且五个真加速项全部消失」的断言。

## [0.10.6] - 2026-12-22

### Added

- **Tela 原生加速（用户明确方案：只要原生加速，不要 LoRA）**: 新增 `TelaAccelConfig`（`tela_handoff.py`），把 Tela 自带的运行时加速接到引擎选项链上。**不加任何 LoRA，采样器保持 `euler` 不变**——这是 Tela 侧与 ComfyUI 侧三个 Python 加速 patch 等价的真正手段（那三个 patch 只在 ComfyUI 的 PyTorch 采样循环里生效，走 Tela 的 C++ 渲染时是死代码）。
  - 开启的开关：`spark on` + `spark-topk` + `spark-warmup`（Spark-H3 块稀疏注意力）、`step-cache tea` + `step-cache-thresh`（跨步 x0 缓存，等价于 TeaCache）、`reuse on`（块级 KV 跨步复用）、`ref-cache auto`（参考图 source-KV 缓存）、`cuda-graph auto`（静态形状 CUDA Graph）、`quant dit=int8` + `quant text=int8`。
  - `quant` 在 Tela 里是**可重复键**（`--quant dit=int8 --quant text=int8`），已用内置 `tela.dll` v0.5.22 的真实解析器实测确认；合并写法 `quant=dit=int8,text=int8` 会被解析器拒绝。
  - 导演台前端新增「Tela 原生加速」面板（紧邻引擎选择框，planner 视图可见），可逐项开关，总开关关闭时面板置灰。配置随 `timeline.telaAccel` 传入后端，经 `_tela_accel_settings()` 映射到采样节点的 `tela_*` 输入。
  - 加速生效时引擎决策日志会追加一行摘要（如 `Tela 原生加速=Spark(topk=0.2,warmup=0.2)、step-cache=tea、reuse、ref-cache=auto、cuda-graph、quant=int8`）。
  - 新增 `tests/smoke_tela_native_accel.py`（51 项检查，含对真实 DLL 解析器的取值域实测）与 `tests/tela_native_accel.test.mjs`（前端面板契约）。

### Fixed

- **Tela 路径「一采/二采过程中不显示预览」的真正根因**: 插件此前给 Tela 传的是 `preview=off`，Tela 因此完全不生成解码后的预览缓冲，`tela_get_preview_frames` 拿不到任何帧——所以即使接上了原生进度回调，画面也推不出来。现在默认改为 `preview=auto`（保留在选项链 index 1 的原位置，与旧版布局一致），预览缓冲随渲染实时更新。加速总开关关闭时仍是 `preview=off`，可一键回退对照。

### Changed

- 版本号升至 `0.10.6`；工作流文件本身无需改动（加速配置走 `timeline_data` 里的 JSON，不新增节点端口）。

## [0.10.5] - 2026-12-22

### Added

- **Tela 原生进度回调与实时预览（问题 2 的根治方案）**: 内置 `tela.dll`（v0.5.22）本就导出 `tela_set_progress` / `tela_progress_event_bytes` / `tela_get_preview_frames`，但插件此前完全没用上——Tela 路径只能「整块阻塞渲染完才推一次预览」，所以「低清视频监看」在一采/二采过程中始终是空的。现在：
  - `tela_handoff.py` 新增 `_ProgressEvent`（逐字段对齐 Tela 公共头文件 `native/include/tela/engine.h`，`sizeof=200`，运行时用 `tela_progress_event_bytes()` 做 ABI 校验）、`progress_abi_matches()` 守卫、`DirectorEngine.supports_progress()` / `set_progress_callback()` / `preview_frames()`，以及 `TelaProgressBridge` 桥接类。
  - `live_preview.py` 新增 `push_rgb_preview()`：把 Tela 的 RGB24 引擎缓冲转成 WebP 动图推送到监看面板。
  - 三条 Tela 路径全部接入：单阶段 Tela、SelfLift 二阶段低清、SelfLift 二阶段高清。渲染过程中按 `TELA_STAGE_STEP_X0` 事件逐步推送画面，`live_preview_every` 间隔语义与 ComfyUI 原生路径一致。
  - ABI 不匹配时自动降级为「阶段结束时推一次」，绝不崩溃。
- **等待期进度日志（问题 5）**: 参考图 VAE 编码与提示词 Qwen3-VL 编码是「点击运行 → 第一段进度」之间约 30 秒的静默区。现在逐步打印「正在编码 N 张参考图（VAE）…」「参考图 k/N 已编码为 WxH」「正在编码提示词（Qwen3-VL 文本编码）…」「提示词与参考素材编码完成，开始采样」。日志级别用 `warning`（ComfyUI root logger 停在 WARNING，`info` 会被丢弃）。
- 新增 `tests/smoke_tela_progress_preview.py`（33 项检查）。

### Fixed

- **引擎指示灯任务结束不熄灭（问题 3）**: 根因是前端 `setGenProgress()` 先命中 `stage === "done"` 的提前 `return`，导致 `phase === "finish"` 分支里的 `setEngine("")` 永远执行不到——后端 finish 事件同时带 `stage="done"`，两条路径撞车。现在把 `phase === "finish"` 判断提到最前，finish 必定清灯；`stage === "done"` 分支也补上清灯。另在 `clearGenProgress()`（队列取消/中断兜底路径）中补 `setEngine("")`。
- **引擎选项框过小（问题 4）**: 通用 `.m3td-field select` 宽度只有 72px，选中「ComfyUI」时文字显示不全。新增 `.m3td-engine-select { width:112px }` 并挂到 `engineForce` 下拉框上。

### Changed

- 版本号升至 `0.10.5`；工作流与插件行为同步（工作流文件本身无需改动）。

## [0.10.4] - 2026-12-21

### Added

- **启动自检日志**: 插件加载时输出一段自检报告，一眼看清当前能力边界：插件版本、Tela 运行时（是否找到 `tela.dll` 及体积）、加速 patch 白名单状态（启用/严格模式）、ComfyUI 加速节点安装情况、当前生效的环境开关（`TIMELINE_DIRECTOR_DISABLE_TELA` / `TIMELINE_DIRECTOR_TELA_LIB` / `TIMELINE_DIRECTOR_TELA_STRICT_ACCEL` / `TELA_VRAM_BUDGET`）。
- **引擎决策日志**: 每次引擎决策都会打印「选择 → 实际 → 加速节点状态 → 原因」一行，SelfLift 二阶段与单阶段路径均已接入。该日志与导演台指示灯共用同一判定结果，杜绝「灯与日志说法不一致」。
- 新增 `self_check.py` 与 `tests/smoke_self_check.py`。

### Changed

- **日志与 logger 名统一为 `xiaoneng_director`**: 全部 Python 日志前缀由 `[TimelineDirector ...]` 改为 `[xiaoneng_director ...]`，logger 名由 `MiniMaxH3TimelineDirector*` 改为 `xiaoneng_director*`，前端 `console.*` 输出同步改名。节点类型名（如 `MiniMaxH3TimelineDirector` / `MiniMaxH3TimelinePlanner`）属 API 标识符，为保证工作流与语言包兼容**保持不变**；上游项目致谢链接按原样保留。

## [0.10.3] - 2026-12-21

### Fixed

- **Tela 资格检查放行已知加速 patch（治本）**: 即使浏览器前端提交了缓存的旧工作流（加速子图仍启用、三个加速节点串在模型链上），`auto` / `tela` 也不再被 `model_function_wrapper` 打断而回退 ComfyUI。`check_tela_eligibility()` 现在精确放行三类带标记的已知 patch：TeaCache 的 `_teacache_wrapper`、BlockSparse 的 `dit/double_block` `patches_replace` + `block_sparse_attention` callback、SageAttention 的 `optimized_attention_override`。Tela 由 C++ DLL 直接 `engine.render()` 渲染，不调用 Python denoiser，这些 patch 在 Tela 路径下是死代码，放行安全；选 ComfyUI 时加速照常生效。
- **安全网不撤**: 未知 wrapper、未知 patch 名称/块、未知 callback key 仍一律拒绝；新增环境变量 `TIMELINE_DIRECTOR_TELA_STRICT_ACCEL=1` 可恢复旧的严格行为。
- **验证**: 新增 `tests/smoke_tela_whitelist.py`（9 项用例全过）：放行三类已知 patch、拒绝未知 wrapper/patch/callback、严格模式开关生效。

## [0.10.2] - 2026-12-21

### Added

- **引擎联动的 ComfyUI 加速栈**: 将 TeaCache、PathchSageAttentionKJ、BlockSparseAttention 三个 Python 侧加速节点编排进插件的图展开阶段。仅当导演台 `engineForce=comfyui` 时，按 `TeaCache → SageAttention → BlockSparseAttention` 顺序注入到采样模型链；`tela` / `auto` 一律跳过，使模型不携带 `model_function_wrapper` / `patches_replace`，Tela 资格检查可以通过。有限分段采样器与低显存视频采样器均已接入。
- **SelfLift + Tela 保持可用**: Tela 路径下模型保持干净，SelfLift 二阶段仍可由 Tela 执行低清 6 步与高清 2 步；加速栈只在 ComfyUI 原生路径生效，两条路径互不干扰。

### Changed

- **工作流升级 V2**: 原工作流中的「加速插件」子图（节点 70）设为 Bypass，模型加载直连采样子图；插件内 `example_workflows/0.MiniMax H3导演台.json` 同步。段缓存键加入 `engine_force` 与 `comfy_accelerators`，避免切换引擎/加速状态后复用旧缓存。
- **引擎控制界面与状态同步**: `engineForce` 后端接线、Tela/ComfyUI 指示灯、生成阶段进度、Tela 低清预览，以及固定中文「引擎」标签一并纳入本版本。
- **说明文件**: 新增 `CHANGELOG_ENGINE_6FIX.md`；本版本说明同时覆盖上述引擎相关改动。

### Fixed

- 避免上游旧工作流仍挂着加速子图时与内部注入重复叠加：`_model_has_python_accelerators()` 检测到已有 wrapper/patches 时跳过内部注入。

## [0.10.1] - 2026-12-21

### Changed

- **项目描述统一为 xiaoneng_Director**: 按用户要求，三份 README 正文与本仓库 About 描述不再出现 AIMixer / 搅拌手导演台 / 时间线导演台 / `AIMixer/ComfyUI_MiniMaxH3_Director` / `Songssx/ComfyUI-MiniMaxH3-TimelineDirector` 相关信息；项目定位、选段/按槽合并语义一律表述为 xiaoneng_Director 自身能力，标题统一为「xiaoneng_Director 导演台」。致谢章节（作者与来源致谢）按要求原样保留。
- **资源链接去来源化**: Tela 预编译包改指向 `sfumato-ai/tela` 官方发布页；安装 `git clone` 改指向本仓库 `as36160686-andy/xiaoneng-director`；案例展示段去掉指向外部仓库 Release 的视频链接，保留案例文字说明；功能更新时间线去掉指向外部仓库的 PR 链接，保留贡献者致谢。示例工作流文件名 `0.MiniMax H3导演台.json` 是用户正式命名的产品名，不属于来源项目信息，保持不变。
- `docs/AGENT_LONG_VIDEO_GUIDE_CN.md` 标题与正文中的「时间线导演台」同步改为 xiaoneng_Director 导演台。

## [0.10.0] - 2026-12-21

### Added

- **新建项目按钮**: 在顶部工具栏「＋ 视频」前新增「＋ 新建项目」（danger 样式）。点击后弹一次确认，随后把所有编辑器状态重置为全新空状态——清空时间线视频片段、全部参考图片/音频、所有分段窗口与逐段提示词、全局提示词、选区与导出模式；同时清除生成高亮、阶段进度面板和监看预览。确认后静默清理旧分段缓存（`skipConfirm`，不再二次弹窗），避免新任务错误复用旧帧。中英文语言包、前端回退字典与回归断言同步更新。

### Changed

- **新建项目文案固定中文**: 「新建项目」按钮、悬停提示、确认弹窗、取消/完成状态栏统一走中文常量 `TIMELINE_NEW_PROJECT_ZH`，`tr()` 最高优先级读取；即使 ComfyUI 界面语言为英文或语言包未加载，也始终显示中文，避免关键危险操作出现中英混杂。
- **示例工作流统一为 `0.MiniMax H3导演台.json`**: 删除仓库中原有的 `导演台V9.0.json` 与 `3.导演台V9.0.json`，改用正式改名的唯一工作流 `0.MiniMax H3导演台.json`（8 节点 / 10 连线，导演台节点状态、分段提示词完整）。三份 README 的下载入口与说明同步改指向新文件；旧工作流可从 git 历史与本地备份恢复。

## [0.9.9] - 2026-12-21

### Removed

- **预览面板精简**: 去掉低清视频监看区的「当前没有可预览的视频」提示文字和「▶ 播放预览」按钮。文件名行（`preview-name`）仅在有片段时显示片段名，无片段时为空且不占空间（`:empty` 隐藏）；播放按钮的点击/播放/暂停/结束事件绑定一并清理。语言包词条保留未删（供兼容节点与回退使用），不影响界面。

## [0.9.8] - 2026-12-21

### Changed

- **生成阶段进度面板左对齐**: 面板宽度由 `width:100%`（撑满右侧列、右缘离文字远）改为按内容宽度（`width:auto; max-width:100%`），面板头部标题与「第 N/M 段」改为靠左相邻排列（`justify-content:flex-start`），使进度面板与左侧的标题/时间/文件名文字在同一左边界对齐。纯布局调整，功能与阶段广播逻辑不变。

## [0.9.7] - 2026-12-21

### Added

- **低清视频监看 · 生成阶段进度面板**: 在监看面板右侧空白区新增「生成阶段进度」列表，依次显示 ① 模型加载 ② 低清采样（N/6 步）③ 高清采样（N/2 步）④ VAE 解码。当前阶段圆点闪烁高亮，已完成阶段打勾，空闲时显示「等待生成」；片头显示「第 N/M 段」，全部结束显示「生成完成」。占用原有空白区，不影响低清画面/播放预览。
- **后端阶段广播（AIMixer 同款文字进度）**: 新增 `live_preview.push_stage()`，复用 `minimax_h3_timeline_progress` 事件并附加 `stage`/`step`/`step_total` 字段，不新增 WebSocket 通道。广播点：`progressive_sample` 入口 → `model_load`（模型加载）、`callback_low` 每步 → `low_sample`、`callback_high` 每步 → `high_sample`、`MiniMaxH3SegmentPreviewPush`（紧跟 VAEDecode）→ `vae_decode`、`progress_finish` → `done`。采样器新增内部可选输入 `stage_segment`/`stage_total`，与低清预览开关解耦（关闭预览也显示阶段）。所有广播 best-effort，WebSocket 失败绝不影响成片。
- 中英文语言包与前端内联回退字典新增 `genStage*` / `stage*` 词条；`segment_progress.test.mjs`、`smoke_i18n.py` 新增阶段门断言。

## [0.9.6] - 2026-12-21

### Changed

- **时间线段落块文字精简**: `segmentBodyDrag` 由「第{index}段 · 拖动块身排序 · 拖动两端调时长」改为「第{index}段 · 拖动块身排序」（英文 `Segment {index} · drag body to reorder`），三处字典（zh/en 语言包 + 前端内联回退）同步；拖动两端调时长的功能不变，只去掉提示文字。
- **下方段落按钮随运行段闪烁**: `setGenProgress` / `clearGenProgress` 现在通过轻量 `syncGenTabHighlight()` 给下方「分段时间与提示词」里对应的 `m3td-segment-tab-btn` 切换 `gen-running` 类（不重建 DOM，不打断正在编辑的提示词）；新增闪烁样式，与时间线上运行中的 GEN N 块同步高亮。`renderSegments()` 渲染时也按 `genSegment` 预置该类。
- **导出方式与全选分段靠左相邻**: `.m3td-segment-head` 由 `space-between` 改为 `flex-start`（+ `flex-wrap`），标题、全选分段、导出方式依次靠左排列，全选与导出紧挨。
- 版本升至 0.9.6；`smoke_i18n.py` 与 `segment_progress.test.mjs` 新增对应回归断言。

## [0.9.5] - 2026-12-21

### Changed

- **节点默认名改为「MiniMax H3 导演台」**: `MiniMaxH3TimelinePlanner` 的 `display_name` 由 `MiniMax H3 Material Planner` 改为 `MiniMax H3 Director`；中文 `nodeDefs.json` / `brandPlanner` 改为 `MiniMax H3 导演台`，英文同步为 `MiniMax H3 Director`，前端未加载语言包时的回退字符串也一并更新。`__init__.py` 显示名映射、中英文 README 节点表、i18n/规划台回归门同步。旧兼容节点 `MiniMaxH3TimelineDirector` 仍显示「Xiaoneng 导演台 / Xiaoneng Director」，两者不重名；节点内部 ID 与工作流连线不受影响。

## [0.9.4] - 2026-12-21

### Changed

- **素材规划台只保留一个输出**: 删除未接线的 `Prompt Index`（提示词序号）输入与 `Material Plan`（素材规划）输出。`MiniMaxH3TimelinePlanner` 现在只声明 `Segment Plan`（slot 0），`execute()` 只返回这一个规划；`prompt_index` 的选择逻辑不再从节点输入取值，采样器内部仍按段独立处理。中英文 `nodeDefs.json`、示例工作流、`3.导演台V9.0.json` 与 V1 快照同步——下游连线起点从 slot 1 改为 slot 0。
- **旧工作流僵尸槽位清理**: 删除 `3.导演台V9.0.json` 里保存的 `import_preset` 输入（v0.9.2 已从代码移除）和重复的第二个 `Segment Plan` 输出（Omni 输出移除残留）。

### Fixed

- `tests/smoke_planner_outputs.py` 更新为锁定「4 个输入 + 单一 Segment Plan 输出」；`tests/smoke_timeline_segments.py` 的旧三返回值断言同步为单返回值。后端节点定义改动需重启 ComfyUI 才生效。

## [0.9.3] - 2026-12-20

### Added

- **插入段落按钮放回顶部工具栏（选中段前插入）**: The lower segment panel stays selection/prompt only. A `＋ 在选中段前插入` / `＋ Insert before selected segment` button now sits immediately after `✕ 删除选中段`; click a segment first, then the button inserts an empty segment **in front of** that segment (or at position 0 for the first segment), keeping prompt/assets/colour with their original segments. `segment_windows.mjs` exports `insertIndex()` (`{before:index}` / `{after:index}` / `start` / `end`, legacy numeric = insert after) shared by the toolbar and tests. EN/ZH locales and the inline dictionary updated; nothing was added back to the segment cards.

### Changed

- **工具栏控件顺序**: 分段工具栏现在是「全选分段」在前、「导出方式」在后（`m3td-segment-head` 中两个 label 对调），仅调整显示顺序，勾选/导出逻辑与事件绑定不变。
- **引导控件中文文案**: `Guide frames` → `引导帧数`, `Apply guide to all` → `开启全局引导`, `Disable all guides` → `关闭全局引导` in `locales/zh/main.json`. The English locale keeps its English wording. The dead `minimax_h3_timeline_preset_applied` frontend listener (left over from the removed preset interface) was deleted.

### Fixed

- **素材规划台运行崩溃（IndexError: list index out of range）**: v0.9.2 删除 Omni 素材包输出时，把 `MiniMaxH3TimelinePlanner.execute()` 末尾的 `return io.NodeOutput(...)` 一并删掉且未补回；节点声明了 2 个输出却返回空值，ComfyUI 在 `cache_update` 里取 `value.outputs[from_socket]` 时越界，队列一运行就报错。现已补回 `return io.NodeOutput(selected_plan, complete_plan)`，顺序与 `define_schema()` 的 `Material Plan` / `Segment Plan` 一致；工作流连线引用的 slot 1（Segment Plan）无需改动。新增 `tests/smoke_planner_outputs.py` 把「execute 返回值数量 == schema 声明输出数量」锁成回归门，并用 AST 扫描确认所有节点 `execute` 均有值返回。
- **Stale test fixtures**:`tests/smoke_i18n.py` now expects the current node set (no Preset/Omni nodes), validates the new Chinese labels and the insert button binding, and no longer asserts that backend console logs must be English-only. `tests/segment_windows.test.mjs` was rewritten for switch-driven geometry (39-frame seams, five legal windows, insert position) instead of the pre-guide overlap defaults. `tests/smoke_presets.py` is now a removal guard (asserts Preset/Omni interfaces never reappear) instead of a test for deleted nodes. Verified: `node --test tests/segment_windows.test.mjs`, `python tests/smoke_i18n.py`, `python tests/smoke_presets.py`, `node --check` on both JS modules and `py_compile` on all touched Python modules — all pass.

## [0.9.2] - 2026-12-20

### Added

- **单段段间引导帧档位（1/5/22/39/56）+ 全选/单段设置**: The seam guidance switch is upgraded from a fixed 39-frame overlap to five selectable H3-legal windows (1 = first-frame anchor, 5/22/39/56 = motion context), matching AIMixer's `CONTEXT_FRAME_CHOICES`. Each seam chip now displays its frame count and opens a per-segment menu (Off / 1 / 5 / 22 / 39 / 56) via `openGuideMenu()` / `setSegmentGuide()`; the settings bar gained a frame dropdown plus 「全选应用引导」/「关闭全部引导」 buttons via `applyGuideToAll()`. `segment_windows.mjs` adds `GUIDE_FRAME_CHOICES`, `guideFramesFor()` (per-segment `guideFrames`, fallback 39) and `setGuideFrames()` (batch or single seam without touching prompts/assets); `createWindows()` now derives each seam's overlap from its own `guideFrames`. Backend `_as_segment_continuity_flag()` also reads `guideFrames` (0 = explicit off). EN/ZH locales + inline dictionary updated (194-key parity). Verified: 18 geometry assertions, syntax checks, i18n parity — all pass.

### Fixed

- **导入导演包后段间引导方式与插件不匹配（根因修复）**: `timeline_pack.py::_map_director_pack()` previously applied the guide overlap to geometry but **dropped the per-segment `continuityFromPrev` flag** when writing `mapped_segments`, so every imported seam fell back to the legacy "all on" path in the frontend and backend. The import now follows the full AIMixer director-pack contract: `output.continuityEnabled` master switch (default off), `output.continuityOverlapFrames` frame window, `segments[i].continuityFromPrev` per-seam switch (missing = true for legacy packs), and persists both `continuityFromPrev` and `guideFrames` into each imported segment. Verified end-to-end with a synthetic pack: segment 1 off (no overlap), segment 2 on with 39 frames (`start=85=124-39`), segment 3 off — all correct. The `xiaoneng-duanju` skill's `director_pack.py` was taught the same contract (five guide options, master switch, per-segment flags, `guideFrames`), `segment-continuation.md` documents the 4-field import contract, and `validate.py` language updated.

### Changed

- **下方段落区只保留选择与提示词**: Removed the ✕ delete, ＋ insert-after, ＋ 开头插入 / ＋ 结尾追加 buttons and the explanatory note text (segment timeline help / ops help / plan hint / global note / boundary note) from the lower segment panel. Insert, delete and reorder are now exclusively performed on the timeline blocks (mixer style) plus the top toolbar's split/delete buttons. EN/ZH locales cleaned accordingly.

- **删除导入预设接口与 Omni 素材包接口及其相关节点**: Removed the planner's `import_preset` input and `Omni Media Bundle` output (Segment Plan slot_index 2→1, workflow links updated), the `MiniMaxH3PresetLoader` / `MiniMaxH3PresetExporter` / `MiniMaxH3OmniPromptBridge` nodes and their `preset_nodes.py` implementation, the preset API routes (`/minimax_h3_timeline/presets/{list,load}`), all dead Omni helper functions/constants, the frontend preset button/methods/node hook and all related i18n keys in both locales and `nodeDefs.json`. Both the in-use workflow (`3.导演台V9.0.json`) and bundled example were updated; V1 snapshots archived as `*_V1_20261220_230318.json` before editing. Static checks confirm zero production-code references remain.

## [0.9.1] - 2026-12-20

### Changed

- **段落操作改为真正的搅拌手式：时间轴直接拖段落块排序 + 接缝↔逐段引导开关（前后端解耦）**: The previous change was based on a misreading of AIMixer — its segments are reordered by dragging the block **on the timeline** (body drag past a 6px threshold → reorder by drop rank, edges resize duration), and inter-segment guidance is an explicit per-segment `continuityFromPrev` (引用上段) switch drawn as a ↔ chip at each seam, **not** derived from segments overlapping on the timeline. This change realigns both layers. Frontend: the timeline segment block body is now the reorder handle (`beginSegmentReorderDrag`, `segment-pending`→`segment-reorder` at 6px) with `reorderDropRank()` computing the final insertion slot after removing the source (mixer's midpoint rule, so forward moves never collapse); the dragged block dims, the target block gets a green dashed outline and a drop guide. Left/right edges resize duration only, via `resizeWindow()`, keeping every seam switch-driven. A ↔ chip per seam toggles `continuityFromPrev` (`toggleSegmentGuide()`), green=on/grey=off. The lower tab cards are now selection/prompt/insert/delete only — their `⋮⋮` drag source and card-swap bindings were removed. `segment_windows.mjs` rewritten: overlap is derived from the explicit flag (guide ON = fixed H3-legal `GUIDE_OVERLAP` 39; OFF = 0, seam touches), legacy segments without the flag keep their geometric overlap once and materialise the flag. Backend: `_as_segment_continuity_flag()` added and `_prepare_timeline_segments()` now treats the switch as authoritative — OFF forces overlap 0 and shifts the window to `previous_end`, so guidance is decoupled from geometry while existing plans stay compatible (the loop only ever pinned when `overlap > 0`, so this needs no sampling-node rewrite). EN/ZH locales updated (`segmentBodyDrag`, `contJointHelp`, `contGuideOn/Off`, `reorderDropHere`; 193 keys parity). Verified: `node --check` JS/mjs, Python AST parse, i18n parity, 15 geometry assertions (flag ON/OFF/mixed, legacy migration, drop rank forward/backward/self/end, prompt+asset+hue travel, resize) and 7 backend flag assertions — all pass. Workflow MD5 unchanged. Backup: `D:/WorkBuddy/spaces/2026_12_10_23-26-02/_backup_before_timeline_drag_20261220_215459/`.

- **段落操作改为搅拌手（AIMixer）式卡片交互，移除时间线拖拽**: Follow-up to the earlier reorder feature — the user asked that segment insert / reorder / delete follow the AIMixer director's approach and stop using the `⇄` drag handle attached to the timeline windows (the "locked drag" behind the reference video). Reworked the segment tab bar into mixer-style cards: only the `⋮⋮` title is a drag source (card itself is not draggable, so checkbox/＋/✕ clicks stay intact), the dragged card dims (`.dragging`) and the hovered card gets a highlight outline (`.drop-target`), and dropping one title on another now **swaps the two whole segment objects in place** via the new `swapSegments()` — mirroring AIMixer's `swapFl2vShots()` (prompt / assets / run / hue travel with the segment). Removed all timeline-window drag code: the `⇄` handle element, `beginReorderDrag()`, `_reorderDropTime()`, the reorder branch in pointermove/pointerup, the `drag-source`/`drop-target`/`m3td-reorder-guide` CSS and guide element. Timeline windows now only display segment ranges plus the original GEN move / left / right range handles — they no longer perform any segment operation. EN/ZH locale strings updated (`segmentOpsHelp`, `dragSegmentOrder`) with key parity intact (191 each); the `⇄` glyph is fully gone. Verified: `node --check`, i18n parity, and a logic test over `createWindows` covering swap (far/adjacent/self), delete (first/middle/last), insert (start/middle/end) and contiguous geometry — all pass. Plugin-only change; workflow files untouched. Backup before change: `D:/WorkBuddy/spaces/2026_12_10_23-26-02/_backup_before_mixer_ui_20261220_214448/`.

### Added

- **项目改名 xiaoneng-director（插件目录 / GitHub 仓库 / 工作流关联）**: Renamed the custom-node folder from `ComfyUI-MiniMaxH3-TimelineDirector` to `xiaoneng-director` and the GitHub repository to `as36160686-andy/xiaoneng-director` (old URLs keep redirecting). Updated `pyproject.toml` package name and DisplayName, `publish_release.py` REPO constant, `__init__.py` module docstring and primary node display name, the `app.registerExtension` id, all three README titles/self-repo links, and the two `aux_id` entries in both the in-use and example director workflows so they point at the new repo. Deliberately unchanged: node type identifiers (`MiniMaxH3…`) — changing them would invalidate every existing workflow — and the hard-coded uploaded-asset subdirectory `minimax_h3_timeline_director`, so existing material paths in workflow JSON keep resolving. The upstream attribution link to `Songssx/ComfyUI-MiniMaxH3-TimelineDirector` is preserved as historical provenance. Pre-rename backup: `D:/WorkBuddy/spaces/2026_12_10_23-26-02/_backup_before_rename_20261220_213800/` (full plugin incl. `.git` plus in-use workflow).
- **分段操作可视化改进：颜色跟随段落 + 时间线直接拖拽重排**: Follow-up to the segment-management feature after feedback that the old UI was unintuitive — segment colours were derived from the *position index* (`(i*97+175)%360`), so reordering left the palette in place and the user could not tell which segment moved. Each segment now owns a stable `hue` field (assigned once via `_segHue()` and preserved by `_reflowSegments()`), so its colour travels with the segment object in the tab bar, on the timeline window border and after delete/insert/reorder. Added a `⇄` drag handle to every timeline window: dragging it reorders segments directly on the timeline (in addition to the existing `⋮⋮` tab handle). Drop logic mirrors AIMixer's drop-rank behaviour — insertion slot is computed against each remaining segment's midpoint after removing the source, so forward moves do not collapse; the dragged window dims, the target window gets a green dashed outline with an `Insert here` badge, and a green guide line marks the insertion frame. Extra i18n keys `dragTimelineSegment` / `reorderDropHere` added to both locales and the inline EN dictionary (191 keys each, parity verified). Verified: `node --check`, en/zh JSON parse + key parity, logic test covering hue-follows-segment, forward/backward drop slots, end-of-list drop and contiguous geometry — all pass. Plugin-only change; workflow MD5 unchanged.
- **完整分段管理：任意段删除 / 插入 / 拖拽排序 (segment delete / insert / drag-reorder)**: Reintroduced full segment management, superseding the earlier removed `删除分段` / `删除片段` buttons. In the segment tab bar each segment now has a `⋮⋮` drag handle, a `＋` insert-after button and a `✕` delete button, plus `＋ 开头插入` / `＋ 结尾追加` buttons at the two ends; the top toolbar also gained a `✕ 删除选中段` button. Operations: (1) **delete any segment** — first, middle or last — removes the whole segment object so its prompt and asset assignments are deleted with it (refuses to drop below 1 segment); (2) **insert** a new empty segment at the start, after any segment, or at the end; (3) **drag-reorder** by dropping the `⋮⋮` handle on another tab — the whole segment object moves, so its prompt/assignments follow it to the new position. All three go through the new `_reflowSegments()` helper, which reuses `createWindows()` to recompute `startFrame/endFrame` so windows stay contiguous with no gaps and preserve each segment's prompt/images/audios/run — identical geometry rules to the existing `更新分段` action, so the sampler/back-end prompt-index contract is unchanged. Modeled on AIMixer's delete/insert/drag-reorder UX but adapted to this fork's contiguous-window model. EN/ZH locale strings plus the inline EN dictionary updated in lockstep (189 keys each, parity verified). Verified: `node --check` on JS + mjs, unit test over `createWindows` covering delete-first/middle/last, insert-start/middle/end and reorder (all contiguous, prompts and assets retained/moved correctly), en/zh JSON parse + key parity. Backups before change: full plugin + in-use workflow copied to `D:/WorkBuddy/spaces/2026_12_10_23-26-02/_backup_TimelineDirector_20261220_210914/` (workflow MD5 unchanged — feature is JS-only, no workflow edit needed).
- **低清视频前 6 步实时监看 (live step preview)**: Ported AIMixer's `director/tae_preview.py` into a new top-level `live_preview.py` (TAE `taeh3.safetensors` when present, `Latent2RGB` fallback). The two-stage (SelfLift) sampler now decodes a handful of temporal frames from the live `x0` at every low-resolution step — for this workflow that is the first 6 steps (8 total − 2 high-res) — into a looping animated WebP and pushes it over WebSocket (`minimax_h3_timeline_preview`, `live:true`) to the existing 「低清视频监看」 panel. Operators now see frames while the low-res prefix is being sampled instead of waiting for the whole segment to finish VAEDecode. The final per-segment preview (`live:false`) still fires after decode as before. The frontend de-duplicates identical base64 frames so the animation does not restart every step, and tags the monitor with `data-live`. Segment number/total/every are passed through three new optional inputs on `MiniMaxH3TimelineSelfLiftSampler` (`live_preview_segment` / `_total` / `_every`), wired by both graph builders (`minimax_h3_finite_segments.py`, `segment_video_sampler.py`); `live_preview_segment=0` keeps the node's standalone behaviour unchanged (no preview). EN/ZH locale strings added. Backup before change: `*.bak_20261220_091806_livepreview`.
- **实时监看清晰度升级 (TAEHV)**: The live preview now uses ComfyUI's native temporal `comfy.taesd.taehv.TAEHV` (24-ch H3 decoder) with the official `models/vae_approx/taeh3.safetensors` (madebyollin, 22.7MB, SHA256 `4fd022bf…863d4c13`), so step previews show a genuinely legible picture instead of flat Latent2RGB color blocks. Previously the plugin rejected temporal TAEHV weights and always fell back to Latent2RGB; the machine had no `vae_approx` model at all. Decoder priority: TAEHV → legacy flat 2D TinyVAE → Latent2RGB; sampler latent dtype is matched to decoder weights before decode. Preview cap raised 480→768px and WebP quality 80→92. Verified with the real `.venv`: strict state-dict load, float32/bf16 latent decode to `[3,T,H,W]` frames, WebP encode all pass with no fallback. Backup before change: `live_preview.py.bak_20261220_1020_taehv`.
- **预览开关与默认降频 (preview toggle / 2-step interval)**: Added `低清实时预览 / live_preview` (BOOLEAN, default on) and `预览间隔(步) / live_preview_every` (INT, default **2**, was effectively 1) to both `MiniMaxH3FiniteSegmentSampler` and `MiniMaxH3FiniteSegmentVideoSampler` schemas. Both inputs are appended at the end of the schema, so existing workflows that store widget values by name (`widgets_values_named`) keep all their current values and cannot be shifted. Switching the preview off passes `live_preview_segment=0` into SelfLift, which skips TAEHV decode + WebP encode + WebSocket push entirely (preview overhead drops to zero); the interval controls how many low-res steps are skipped between previews (default: 3 previews across the 6 low-res steps instead of 6). `SelfLiftH3Sampler`'s own `live_preview_every` default was also changed 1→2. Verified end-to-end on the real `.venv`: both schemas expose the two inputs with correct defaults; default run emits `segment=1..3, every=2`; switch-off emits `segment=0`; custom `every=5` is forwarded correctly. Backup before change: `*.bak_20261220_1040_previewtoggle`.
- **工作流快照同步 (example_workflows/导演台V9.0.json)**: Replaced the bundled example workflow with the current in-use `3.导演台V9.0.json` (12 segments, `secondPass=true`, 8 steps with 2 high-res → 6 low-res steps). Its sampler node now carries the new `live_preview=true` / `live_preview_every=2` named widget values, so opening the bundled workflow already has the low-res live monitor enabled at the reduced refresh rate. The previous snapshot remains recoverable from git history (commit `3a22df6`).
- **文案规范化 (naming cleanup)**: Replaced the informal Chinese aliases used throughout docs, comments, locale strings and tests with the project's formal name `AIMixer`, at the user's request. The three credits in the `## 致谢` / `## Acknowledgements` sections (Songssx's nickname, AIMixer's nickname, and wjluoxiao's nickname) are intentionally preserved. Source-string-dependent test assertions were updated in lockstep; all 8 `.test.mjs` suites, `node --check` and `py_compile` pass.
- **段间显存清理开关 (segment cleanup tier widget)**: Promoted the segment-boundary VRAM cleanup tier from the `H3_SEGMENT_CLEANUP` environment variable (which required a ComfyUI restart to change) to a `段间显存清理 / segment_cleanup` dropdown on both `MiniMaxH3FiniteSegmentSampler` and `MiniMaxH3FiniteSegmentVideoSampler`: `auto` (default — follows the env var, default light), `off`, `light` (gc + cache clear + aimdo watermark reset), `full` (also `unload_all_models()`, frees the most VRAM at the cost of a few seconds per segment). A concrete tier overrides the env var, so the user can switch tiers live in the subgraph without restarting. The `MiniMaxH3SegmentVRAMCleanup` internal node gained a `mode` input and an `AnyType` passthrough output; the low-memory video sampler now inserts this cleanup node too (previously it had none). High-resolution tiling stays OFF as requested. Useful when 8 GB cards stall in the high-res pass: try `full`. Appended at schema end, so named widget values in existing workflows are unaffected. Verified on the real `.venv`: tier resolution (explicit overrides env, auto follows env), both schemas expose the widget, and expanded graphs carry `mode=auto/full/off` on every cleanup node for both samplers; all 8 tests + JS/i18n checks pass. Backup before change: `*.bak_20261220_1220_cleanupswitch`.

- **导演包导入默认开启二采 (director-pack import defaults)**: `timeline_pack.py::_map_director_pack` previously hard-coded `secondPass=False`, `secondPassModel=""`, `secondPassHighSteps=4` and ignored any second-pass fields carried in the pack, so every AIMixer `.mmxpack.zip` import reset the operator's two-stage configuration. Defaults are now `secondPass=True`, `secondPassModel="minimax_h3_latent_upscaler_3d_bf16.safetensors"`, `secondPassHighSteps=2`, applied unconditionally so a pack that omits or disables the field still opens in the preferred two-stage setup (still adjustable afterwards). Native `.m3tdpack.zip` packs keep their own stored state and are unaffected. Verified with a synthetic director-pack zip through the real `import_pack`: imported state reads back `True / minimax_h3_latent_upscaler_3d_bf16.safetensors / 2`; `py_compile` passes. Note: the frontend's `shouldRepairUpscalerSelection` will fall back to an available local `latent_upscale_models` checkpoint when the bf16 file is not installed, so the UI may display `h3_upscaler_lms_v0.1.safetensors` until the bf16 model is placed in the model folder. Backup before change: `timeline_pack.py.bak_20261220_200230_defaultsecondpass`.
- **导入导演包后提示清理旧缓存 (post-import cache prompt)**: After a director pack is imported and applied, the frontend now checks the segment cache via the existing `/minimax_h3_timeline/cache/stats` endpoint and, if any files exist, asks whether to clear them (`packImportClearCacheConfirm`) before proceeding — old caches from the previous timeline can mismatch the new one and cause unchecked segments to be skipped or wrongly filled. `clearSegmentCache()` was generalised to accept `{confirmMessage, silentCancel, quiet}` so the toolbar button keeps its original behaviour while the import path reuses the very same stats/confirm/clear logic; with no cache files it stays silent, on cancel it stays quiet, and on success it reports `packImportCacheCleared`. EN/ZH locale strings plus the inline EN dictionary updated in lockstep (key parity verified). Verified: `node --check`, both JSON locales parse, en/zh key sets identical, all 8 `.test.mjs` suites pass, and a targeted source check covers all five branches (options/no-cache/custom-confirm/silent-cancel/quiet). Backups before change: `js/minimax_h3_timeline_director.js.bak_20261220_202925_importcacheprompt`, `locales/{en,zh}/main.json.bak_20261220_202925_importcacheprompt`.

- **首页 README 增本机配置与分辨率 / 时长对照**: Added a 「本机实测配置与分辨率 / 时长参考」 section to the front-page `README.md`, documenting the author's tested machine (RTX 4070 Laptop 8 GB VRAM, 64 GB RAM, ComfyUI + MiniMax H3, 2+6 two-stage steps, `highres_tiling` off) and a per-resolution max-duration table (0.5–0.9 MP, one decimal place) with theoretical limits and safe values. The table is derived from three real measurements (0.5 MP × 15 s runs, 0.6 MP × 15 s stalls, 0.98 MP × 5 s runs) via the approx. `area(MP) × duration(s) ≈ 8` VRAM budget, with safe values at ~85% of the limit. Includes the recommendation to split long films into multiple ~0.9 MP / 5 s segments instead of lowering resolution. Docs only — no code or workflow change.
- **分辨率 / 时长表改为干净状态实测数据**: Replaced the estimated reference sizes and single "依据" column in the front-page table with five clean-state measurements read back from `comfyui.log` (all 32-multiple sizes, no VRAM thrash, high-res step 53–65 s/it): 0.5 MP 960×544 / 14.38 s video / 249 s wall; 0.6 MP 1056×608 / 12.25 s / 258 s; 0.7 MP 1152×640 / 10.83 s / 273 s; 0.8 MP 1216×672 / 9.42 s / 275 s; 0.9 MP 1280×736 / 8.71 s / 299 s. Added 「实测视频时长」 and 「生成耗时」 columns; the measured `area × duration` products land in 7.5–8.2 (confirming the ≈8 budget) and wall time rises monotonically with resolution (249→299 s), dispelling an apparent "even-decimal is slower" artefact caused by unequal sample durations. Corrected an earlier mis-labelled 0.9 MP row that was actually a 1216×672 run. Docs only — no code or workflow change.

- **导入导演包清缓存提示的最终行为 (post-import cache prompt — final behaviour)**: The post-import cache prompt fires only when `/cache/stats` detects at least one cached segment; the dialog reports how many files were found (`{count}`) and asks whether to clear them. When there is no cache, the check is skipped silently with no dialog — the user explicitly preferred this over the briefly-tried "always prompt even at 0 files" behaviour. The toolbar clear-cache button is unchanged. Confirm wording ("{count} segment cache file(s) detected") in the inline EN dictionary and both EN/ZH locales is kept count-neutral. Verified after the revert: `node --check`, en/zh key parity, all 8 `.test.mjs` suites, and a targeted source check confirming the no-cache early return applies to the import path too and the `{count}` placeholder is present in all three dictionaries. Backup before revert: `js/minimax_h3_timeline_director.js.bak_20261220_204601_revertimportprompt`.

### Fixed

- **实时监看只显示开头约 29% / 看不到整段内容**: Root cause: TAEHV decodes the whole video latent in one pass and temporally upscales it — a 16-frame latent decodes to ~56 frames (~3.5x). The preview picked its 16 sample indices against the **latent** frame count and then used those indices to address the **decoded** frame array, so it always landed in the first ~29% of the clip; the looping WebP only ever showed the opening of each segment. Fix: in `live_preview.py::_tae_frames`, re-pick the temporal indices against the decoded frame count (`out.shape[1]`) before sampling, so the 16 preview frames are spread across the entire segment (0..100%). Verified with the real `taeh3.safetensors`: old indices 0..15 covered 16/56 = 29%, new indices 0..55 cover 56/56 = 100%, 16 frames still emitted; Latent2RGB fallback and index-helper boundaries also pass, all 8 `.test.mjs` suites pass. Backup before change: `live_preview.py.bak_20261220_1457_previewspan`.

### Changed

- **示例工作流同步为当前在用版本 (导演台V9.0.json)**: Replaced the bundled `example_workflows/导演台V9.0.json` with the operator's current in-use workflow (10 root nodes / 12 root links / 3 subgraphs). Notable differences from the previous snapshot: TeaCache `end_step` corrected from `29` back to `-2` (semantically negative-offset so it auto-follows step count); sampler gains `segment_cleanup=auto` plus `live_preview=true` / `live_preview_every=2`; the previous snapshot's extra export/upscale nodes (`XB_LongVideoVSRUpscale`, `XB_BatchVideoMerge`, duplicate VRAM cleanup and beep nodes) are not in this version. MD5 of bundled file now matches the in-use `user/default/workflows/3.导演台V9.0.json` (`2c6bd15d…`). Only the user's own repo was touched; the three companion plugins whose remotes belong to other accounts (TeaCache / JZL-MiniMax-H3 / XB_ToolBox) were deliberately left alone. Old example backup: `D:/tmp/导演台V9.0.example.bak_20261220_172951.json`; also recoverable from git history. Docs/workflow only — no plugin source change.

### Removed

- **删除分段按钮已撤销**: The `删除分段 / Delete segment` segment-toolbar button briefly added in this 0.9.1 cycle has been removed at the user's request — it overlaps with the existing segment update/rebuild workflow. Its EN/ZH locale keys, event wiring, `deleteSelectedSegment()` method and `tests/segment_delete.test.mjs` were all removed; the toolbar is back to just `导出方式` + `全选分段`. This function was never released to GitHub.
- **顶栏「删除片段 / Delete Clip」按钮移除**: At the user's request the top-toolbar `删除片段` button (which deleted the selected video clip) has now been removed too — it is redundant with the existing segment update workflow. Its HTML button (`data-action="delete"`), click wiring, `deleteSelected()` method and the `deleteClip` locale key were all removed from the inline EN dictionary and both EN/ZH locales; the adjacent `在播放头分段 / Split at Playhead` button is untouched. Verified: no `deleteClip` / `data-action="delete"` / `deleteSelected` references remain in the JS or locales, en/zh key sets still match, `node --check` and all 8 `.test.mjs` suites pass. Note: `tests/smoke_i18n.py` has a pre-existing hard-coded `EXPECTED_NODES` (19) that is out of sync with `locales/{en,zh}/nodeDefs.json` (20) — unrelated to this change (only `main.json` timeline strings were edited). Backups before change: `js/minimax_h3_timeline_director.js.bak_20261220_203451_delclip_forcecache`, `locales/{en,zh}/main.json.bak_20261220_203451_delclip_forcecache`.

### Fixed

- **1280×736 二采高分辨率首步卡死且点停止无效 (high-res hang + uninterruptible stop)**: Root cause: with comfy-aimdo/DynamicVRAM enabled, the high-resolution pass's first `denoised = model(...)` call performs the model's one-time host-buffer/VBAR initialization. At large latent sizes on an 8 GB card this stalls for many minutes ("Model Initializing ..." stuck at 0/2), and because all interrupt checks lived in `callback_high` (which only fires *after* a denoiser evaluation) the UI "stop" flag was set but never checked — the run looked dead. The log's `two-stage fallback ... model_function_wrapper` also shows TeaCache injected a wrapper, which disables Tela by design (not a bug). Fix, two layers: **(1)** every high-res denoiser call now passes through a `model_function_wrapper` that checks the interrupt flag *before* entering `model()` — it wraps (does not replace) any existing wrapper such as TeaCache, so caching still works and "stop" is honoured from the very first step; **(2)** before sampling, the high-res model is pre-loaded via `load_models_gpu` and the aimdo watermark is given a chance to settle, moving DynamicVRAM first-call initialization out of the sampler loop into a visible, interrupt-checked point. Both default on and controlled by `H3_SELFLIFT_INTERRUPT_WRAPPER` / `H3_SELFLIFT_PRELOAD_HIGH` env vars (`0` disables). Verified on the real `.venv`: wrapper preserves an existing wrapper and short-circuits on interrupt, bare-model fallback works, preload honours the interrupt flag, clone keeps all `model_options`, all 8 `.test.mjs` suites and the preview-toggle harness still pass. Backup before change: `selflift_runtime/nodes.py.bak_20261220_1150_interrupt2`.
- **采样 / 二采过程中无法停止打断**: Added explicit `comfy.model_management.throw_exception_if_processing_interrupted()` checks inside the SelfLift low-resolution callback, the high-resolution callback, and at both boundaries of the pure-torch resolution transition (after the low pass, and right before the high pass). The transition does latent upscale + VAE encode/decode that bypass `comfy.ops`, so previously the queue "stop / interrupt" button appeared unresponsive while sampling or entering the second pass; these checkpoints make the interrupt effective throughout both stages. `InterruptProcessingException` derives from `BaseException`, so the existing `except Exception` preview/cleanup guards cannot swallow it. One-stage `SamplerCustomAdvanced` and the Tela `MiniMaxH3InternalSampler` paths already honour interrupts via `comfy.ops` / `run_packed_request`. Verified with a real `.venv` (torch 2.13) targeted harness: module import, sampler signature, 4 interrupt checkpoints, and per-segment `live_preview_*` inputs on an expanded two-stage graph all pass.

## [0.9.0] - 2026-12-19

### Added

- **Export mode (分段导出 / 全部导出)**: Ported the AIMixer `exportMode` architecture. Two modes are now available via a dropdown in the Material Planner toolbar:
  - **全部导出 (all)** — current behavior: unchecked segments are filled from disk cache, output is the complete timeline.
  - **分段导出 (segments)** — unchecked segments are skipped entirely (no cache lookup, no cache fill). Only checked segments are sampled and composed into the output. Solves the pain point of "always loading previous caches" when re-running a few segments.
  Implementation: `_resolve_export_mode()` reads `exportMode` from the timeline JSON and normalizes to `"all"` or `"segments"`. The value is passed through `_prepare_timeline_segments()` into the finite plan dict. In the sampler's main loop, when `segments_export` is true, unchecked segments are skipped without consulting `_segment_has_usable_cache()` — matching AIMixer's `if plan.export_mode != "all": continue` at `executor_core.py:1862`. A distinct `[H3分段导出]` console report is printed for segments mode. Front end adds `exportMode` to `emptyState()`/`normalizeState()`, a `<select>` dropdown in the planner toolbar, and EN/ZH locale strings. Four new test guards added to `segment_selective_run.test.mjs`.

### Fixed

- Skipped segments are now loudly reported instead of silently vanishing, and an all-skipped run hard-errors. Root cause of the「改提示词后点运行、视频不重新生成、日志只 0.01 秒完成」report: every segment carried `run: false` while the segment-cache directory was empty, so the unchecked-no-cache branch skipped **all** segments with a single low-key `print` that got buried under the asset-seeder log — the run looked successful but produced nothing. Diffed against AIMixer `director/executor_core.py` 1924–1961 and ported its three-part reporting: **(1)** each skipped segment now prints a highlighted `[H3跳过警告] ⚠ Segment N/M` block with the remedy (check it and re-run, or select-all once to populate the cache), `flush=True` so it survives log buffering; **(2)** an end-of-run `[H3汇总]` block lists every skipped segment number, states how many of M segments actually reached the film, and repeats the remedy; **(3)** when `composed_indices` is empty the sampler now raises `[H3空跑]` with the cause and both remedies instead of emitting an empty film — mirroring AIMixer's `if not output_chunks and not segment_outputs: raise ValueError("Director plan produced no segments.")`. Added three source guards to `tests/segment_selective_run.test.mjs` (`[H3跳过警告]`, `[H3汇总]`, `if not composed_indices:` / `[H3空跑]`). Also fixed `example_workflows/导演台V9.0.json`, whose 12 segments all shipped with `run: false` (backup: `导演台V9.0.json.bak_runflags_20261219_213100`).

- Removed the explanatory/hint text added to the node UI in earlier changes: status-bar progress wording (`genRunning`/`genFinish`), generation-preview captions (`genPreviewLabel`/`genPreviewTime`), the long selective-run description and its tooltips (`runSelectionHint`, `selectAllSegmentsHint`, `runSelectionStatus`, `clearCacheHint`). The underlying features are untouched: the timeline `GEN N` highlight/glow, the advancing progress bar, the generated preview image, the clear-cache button with its confirmation dialog, RUN/SKIP badges and console progress logs still work. Status bar text is now blanked during a run while the progress bar keeps advancing. Removed the matching keys from `TIMELINE_EN` and both EN/ZH locales; updated `tests/segment_progress.test.mjs` and `tests/segment_preview.test.mjs` to assert the text keys are gone. Backup before change: `_bak_20261219_142605_rmhinttext`.

### Added

- Per-segment image/audio bins are now a real generation input, merged by slot with AIMixer `director.plan.merge_indexed_refs` semantics. Previously `minimax_h3_timeline_director.py::_timeline_for_prompt_index` explicitly discarded the segment bins ("Segment-level material bins are no longer a generation input") and passed the whole independent library through to every segment. Now a segment's bin overrides the matching slot of the independent library (bin drag order = slot index) while every other slot keeps its independent asset in upload order, so `<Picture N>` / `<Audio N>` stay stable for everything not overridden and an empty bin changes nothing. Stale bin ids are ignored, ids beyond the slot limit may fill earlier slots, and locked soundtrack slots (`audioMode=locked`) are excluded from the merge so the locked audio stays continuous across segments. Front-end tag counts mirror the same slot merge. Added `tests/segment_ref_merge.test.mjs` (source guards + behavioural merge checks) and updated `tests/prompt_asset_assignment.test.mjs`, which was still asserting the old passthrough semantics. Backup before change: `_bak_20261219_140845_segreffmerge`.
- Per-segment low-resolution generation preview, reusing the existing "低清视频监看" panel (mirrors AIMixer `report_director_segment_preview` → `minimax_director_preview` → live-sample panel). New internal pass-through node `MiniMaxH3SegmentPreviewPush` is spliced right after each segment's `VAEDecode`: on execution it evenly samples up to 16 frames, shrinks to ≤480px, encodes a looping animated WebP (single frame → JPEG) and broadcasts `minimax_h3_timeline_preview` over WebSocket; preview failures never fail the run. Front end adds a generated-preview `<img>` to the monitor panel, listens for the event, and shows the just-generated segment while pausing the source-video preview and hiding the play button; `clearGenPreview` restores source-video preview on `finish` or queue end/cancel, and `updatePreview` yields while a generation preview is active. Added `tests/segment_preview.test.mjs` (source guards + frame-sampling math). Backup before change: `_bak_20261219_132939_genpreview`.
- Live per-segment generation progress, matching AIMixer `report_director_progress`. The finite-plan sampler expands into a static acyclic graph (`enable_expand`), so progress cannot be reported while the plan is composed — it must be reported by a node ComfyUI actually executes. New internal pass-through node `MiniMaxH3SegmentProgress` is spliced into every segment's execution chain (before sampling for checked segments, after cache load for cache-filled segments) plus a final `finish` node on the output chain; on execution it prints `[H3生成进度] 正在生成第 N/M 段 · …` to the console and broadcasts `minimax_h3_timeline_progress` over WebSocket. Front end listens for the event, lights up/flashes the corresponding timeline `GEN N` badge (`gen-running` CSS glow animation) and writes the segment into the status bar/progress bar (`genRunning`/`genFinish`, EN/ZH locales); the highlight clears on `finish` or when the queue ends/gets cancelled. Added `tests/segment_progress.test.mjs` (source guards). Backup before change: `_bak_20261219_125028_segprogress`.

### Fixed

- Selective run no longer drops previously rendered segments' audio, and long videos no longer drift out of A/V sync. Two root causes, both found by diffing against AIMixer `director/executor_core.py` 1865–1912 (cache fill via `load_segment_audio`) and `director/audio_export.py` 441–494 (`_merge_generated_segment_audios`): **(1)** unselected/cache-filled segments were wired to `MiniMaxH3SegmentAudioFill`, which produced an all-zero silent waveform — so after checking only a few segments, the audio of every cached segment vanished. The audio track actually travels inside the cached AV latent (nested video+audio), so it was being discarded. **(2)** each segment's raw `VAEDecodeAudio` sample count was concatenated as-is and the audio head was trimmed in a different place than the picture (`AudioTrimTail` trimmed the *previous* segment's tail while finalize trimmed the *current* segment's picture head), so per-segment rounding and mismatched sample rates (generated audio often 32 kHz vs. 44.1 kHz silence fill) accumulated into visible A/V drift on long videos. Fix: new internal node `MiniMaxH3SegmentAudioRestore` decodes the real audio from every segment's AV latent (freshly sampled or disk-cached), resamples all pieces to one 44.1 kHz rate, aligns mono→stereo, then pads/trims to the exact picture frame count (`round(out_frames/24*sr)`) with the *same* overlap-head trim as the picture. The main loop now routes all segments through this node, wires `trim_audio_head=False` in finalize (no double trim), and removes the per-join `AudioTrimTail`; the final whole-timeline `OutputTrim` alignment is retained for the no-skip path (matching AIMixer's `frame_count=total_frames` final trim). Unselected segments with no audio stream still fall back to silence. Added `tests/segment_audio_sync.test.mjs` (source guards + numeric frame-alignment mirror); refreshed the stale `tests/segment_selective_run.test.mjs` to assert the current AIMixer cache-fill/skip semantics. Backup before change: `_bak_20261219_123400_audiosync`.
- Selective run now fully implements the AIMixer `segments` **decision architecture** (not a partial copy). The previous version stopped force-sampling unselected segments but then **hard-errored** with `ValueError: Segment N has no cache at the current resolution` whenever an unchecked segment lacked a cache — after a cache clear, checking only segment 1 failed the entire run, contradicting the "selective run + cache stitching" promise. Re-read the official source end-to-end (`director/executor_core.py` 1798–1945): selected segments are re-sampled; unselected segments fall back exact cache → stale cache → source passthrough → **skip the slot (`do not fail the run`)**, and the output is the stitched timeline of participating segments only (may be shorter than the full timeline). Ported this architecture to the graph-builder (compose-time) design: at composition time, an unchecked segment with no resolution-compatible cache is **skipped** — no nodes are built for it, it is not re-sampled, and it does not fail the run. Remaining segments are stitched by `compose_index` (participating-segment position) so overlap trimming and continuation chain correctly across gaps; when a sampled segment's previous participating slot was skipped, continuity degrades to an independent start (matches AIMixer skipping inter-segment guidance past a passthrough/no-cache slot). When any segment is skipped, `OutputTrim` and the locked/silent audio master are bypassed (a shorter stitched output would otherwise fail the frame-count trim or get an over-long soundtrack). When no segments are skipped, behaviour is unchanged: complete timeline, full-duration trim and audio master. EN/ZH UI hints updated to the skip semantics. Logic simulation covers: only-seg-1 with empty cache (resample [1], skip [2..12], no error), partial caches, resolution-mismatched cache (skip, never crash), full cache (complete timeline). Backup before change: `_bak_20261219_1109xx`.
- Selective run now strictly honors the AIMixer `segments` semantics: **only checked segments are re-sampled; unselected segments are NEVER force-sampled**. A previous change had added an "auto-resample when no cache exists at the current resolution" rule in the composition stage; after clearing the cache, checking only segment 1 caused segments 2–12 to be silently re-sampled (full-film run), violating the core "run only selected" promise. Verified against the official AIMixer source (`director/executor_core.py`): `run_list = sorted(run_indices)` iterates only selected segments, with the explicit comment "never force-sample unselected segments"; unselected segments are filled at merge/export time from cache (exact → stale) or source passthrough, and skipped (not re-sampled) if neither exists. The composition decision now uses `is_selected = index in selected_set` as the sole criterion; unselected segments always go through `MiniMaxH3SegmentIndexCacheLoad` (3-tier cache fallback + resolution check) and report a clear error if no cache exists instead of silently re-sampling. Status report and EN/ZH UI hints updated. Backup before change: `_bak_20261219_105424`.
- SelfLift two-stage sampling no longer fails with `ValueError: SelfLift requires the standard Euler sampler` under ComfyUI 0.49. The old check used Python object identity (`sampler.sampler_function is comfy.k_diffusion.sampling.sample_euler`), which breaks when ComfyUI's v3 io SAMPLER plumbing / dynamic-subgraph execution or accelerator wrappers re-bind the Euler kernel: the function is still standard Euler but is a different object. `_validate_sampling` now accepts Euler by identity **or** by its stable canonical name `__name__ == "sample_euler"`, while still rejecting non-Euler kernels and `s_churn != 0`. Added an info log with the resolved kernel/identity/name for diagnosis. Backup before change: `_backup_selflift_20261218_2230/`.
- Director-pack import now lays out inter-segment guide overlap following the director-pack convention, defaulting to 39 frames (an H3-legal 5+17n window). Previously `_map_director_pack` stacked segments flush (overlap 0), so imported packs had hard cuts instead of continuation guides. The overlap is read from the pack's `output.continuityOverlapFrames` / `continuity_overlap_frames` when present (default 39), snapped down to the nearest legal frame count and capped by the shorter adjoining segment; the applied value is stored as `state.guideOverlapFrames` so re-export preserves the seams. **v2**: per-segment `continuityFromPrev` field is now honoured — when a pack declares this field (True/False) on a segment, the import respects it instead of applying the global overlap uniformly. This fixes the「所有段落都有段间引导」bug where character-change seams (e.g. 柳生→青狐) incorrectly received guide overlap. Packs without the field fall back to the uniform behaviour (backward-compatible). Test: `smoke_pack_guide.py` (added per-seg continuityFromPrev test case).
- Complete rewrite of「选择运行」to fully match AIMixer (ComfyUI_MiniMaxH3_Director) `segments` semantics: only checked segments are re-sampled; unchecked segments are filled from a stable per-segment-index disk cache (`seg_XXXX.pt`), and the output is always the **complete timeline** — not just the checked segments. Key changes:
  - **New `MiniMaxH3SegmentIndexCacheLoad` node**: loads an unselected segment's latent from `seg_{index:04d}.pt` by segment position only, so it works across runs even after prompt/material edits.
  - **New `MiniMaxH3SegmentAudioFill` node**: generates a duration-matched silent audio waveform for unselected segments, keeping the `AudioConcat` chain frame-aligned.
  - **`MiniMaxH3SegmentLatentCacheSave` dual-write**: every sampled segment now writes both a content-fingerprint file (exact reuse) and a per-index file (cross-run fill).
  - **Segment loop iterates all segments**: the loop covers every segment in the timeline. Selected segments go through the full encode→continue→sample→cache-save path; unselected segments load from the index cache. `iteration` uses the original segment index (not a re-indexed `seq`), so overlap trimming and continuation are correct for every segment position.
  - **Output trim and audio master restored for selective runs**: `MiniMaxH3FiniteOutputTrim`, `MiniMaxH3LockedAudioMaster`, and `MiniMaxH3SilentAudioMaster` now run unconditionally, so the output is always the full source-media duration regardless of which segments were checked.
  - **Status report updated**: reports which segments were re-sampled vs. disk-filled, and confirms the output is the complete timeline.

### Changed

- Add automatic segment-boundary VRAM/RAM cleanup to `MiniMaxH3FiniteSegmentSampler`, modelled on AIMixer's `XB_VRAM_Cleanup`. An internal passthrough node runs between segments (after finalize, before the next continuation): `gc.collect()` + `soft_empty_cache()` + DynamicVRAM/comfy-aimdo VBAR watermark reset. Controlled by env `H3_SEGMENT_CLEANUP` = `off` | `light` (default) | `full`; `full` additionally calls `unload_all_models()` for maximum reclaim at the cost of a model reload per segment. Latent data is passed through unchanged.
- Raised independent reference limits to 30 images and 20 standalone audios (from 9 / 3) across the timeline director backend/UI and the MiniMax H3 Autogrow node inputs. Locked audio still takes no ordinal. Note: higher counts increase VRAM use at encode time; 8 GB GPUs should scale back in practice.
- Independent reference materials are now global across all segments: a segment prompt's `<Picture N>` / `<Audio N>` addresses the Nth asset in the global library, and segment-level material bins no longer affect generation. Removed the prompt→segment auto-assignment and its "Reassign from prompts" button.

### Added

- Add a **Clear cache** button to the timeline director toolbar (next to Export Pack). Clicking it queries `POST /minimax_h3_timeline/cache/stats`, then asks for confirmation showing the number of segment cache files and their total size; only after confirmation does it call `POST /minimax_h3_timeline/cache/clear` to delete all top-level `*.pt` segment caches (`seg_XXXX.pt` index caches plus content-hash caches), reset the in-memory fallback cache indexes, and report how many files were removed and how much space was freed. Backup subdirectories (e.g. `_polluted_backup_*`) are never touched. After a clear, the next selective run re-samples every segment, rebuilds both cache files, and stitches the complete timeline with inter-segment guides. EN/ZH strings added, and the stale selective-run hint (which still claimed unchecked segments were never generated) is corrected to match the actual AIMixer semantics. Backup before change: `_bak_20261219_102802`.
- Add a "Select all" checkbox in the segment panel: checking it runs every segment, clearing it caches every segment; the checkbox shows a partial state when only some segments are selected.
- Upgrade internal Tela bridge (`tela_handoff.py`) and `tela_handoff.patch` to upstream Tela `v0.5.22` (`tela.dll` / `libtela.so` and `tela_*` C API with native UTF-8 Windows paths, CUDA Graph + PDL, Windows WDDM VRAM guardrails, unpruned Comfy-Org checkpoints, and `res_2s` sampler support) while maintaining backward compatibility with legacy `h3.dll` (`v0.5.18`).
- Add transparent internal Tela acceleration (`tela_handoff.py` and `tela_handoff.patch`) for MiniMax H3 one-stage and SelfLift two-stage (e.g. 6+2) sampling, preserving Drift-Control dynamic prefix masks, Soft AV audio continuation, and locked audio without changing existing example workflows. Falls back automatically to native ComfyUI sampling when Tela is unavailable or unsupported model patches are active; supports `TELA_VRAM_BUDGET`, `TIMELINE_DIRECTOR_TELA_LIB`, and `TIMELINE_DIRECTOR_DISABLE_TELA=1`.
- Add `MiniMaxH3LoraLoader` (**MiniMax H3 Load LoRA**) supporting Tela `auto`/`branch`/`fold`/`ref` modes (auto-promoting adapter-override LoRAs like Acc-8Step/pi-H3 to `fold`) and multi-LoRA chaining, plus automatic Tela LoRA passthrough for ComfyUI's built-in `LoraLoader` and `LoraLoaderModelOnly`.
- Add independent per-video reference width and height controls. Values are aligned to H3's 32-pixel grid and flow through reference-video and Guide decoding without changing the generated-video canvas.
- Add a low-memory finite segment VIDEO sampler that encodes each decoded segment to ComfyUI's temporary directory and joins encoded sources without retaining the full RGB timeline. It saves no latent checkpoints and cleans temporary spill files.
- Add a matching all-in-one low-memory example workflow that connects the sampler's `VIDEO` output directly to `SaveVideo`.
- Add local configuration-only and complete-media preset folders, a preset browser/loader node, an export node accepting either Material Plan or Segment Plan, and an editable preset-import input on Material Planner.
- Persist an executed preset back into the Material Planner UI so imported materials, segment timing, prompts, and assignments remain editable after disconnecting the loader.
- Add a native ComfyUI `Start Loop` / `End Loop` workflow path with public nodes for loop-state initialization, per-iteration segment selection, continuation preparation, overlap-aware accumulation, and final output resolution.
- Expose per-segment two-stage settings so native Loop workflows can freely choose ordinary sampling, the bundled H3 two-stage sampler, previews, saves, or custom processing inside the loop body.

### Changed

- New video uploads default to Editable Reference. Remove the Material Planner's Global Prompt textarea in favor of the per-segment prompt editors while retaining old serialized prompt data for workflow compatibility.
- Make the H3 Plan Encoder and bundled H3 Two-Stage Sampler visible for explicit native Loop workflow construction.
- Keep the original Finite Segment Sampler as a backward-compatible one-node workflow path.

### Fixed

- Resolve `<Picture N>` / `<Audio N>` placeholders into each segment's reference slots on workflow reload, director-pack/preset import and new asset upload (previously only while typing a prompt), and add an explicit "Reassign from prompts" button in the segment panel. Manual drops are preserved unless a prompt is edited or reassign is clicked.
- Keep uploaded image/audio removal controls above thumbnails and drag surfaces so their delete buttons remain clickable.
- Reset the active segment before applying imported preset widget values, allowing repeated imports when the next preset has fewer segments than the previous one.
- Prefer and auto-repair selection to a structurally compatible MiniMax H3 latent upscaler when the shared model directory also contains LTX upscalers; reject incompatible checkpoints before low-resolution sampling and report the selected filename clearly.
- [spill-seg-offload] Evict per-segment decoded frames and the superseded accumulated tensor after merge in FiniteSegmentFinalize; sampled latent, merged output and audio untouched. Prevents RAM OOM on long multi-segment sampler jobs. Set H3_MERGED_FP16=1 to store merged frames in float16 (halves retained bytes; blind-tested, no perceivable difference).

## [Unreleased]

## [0.8.0] - 2026-09-17

### Added

- Bundle the MiniMax H3 progressive-resolution runtime so two-stage segmented generation works without a separate `comfyui-SelfLift` installation.
- Support locked-audio long-video digital humans through the native AV mask/sigma path while preserving low- and high-resolution continuation state between segments.
- Add Material Planner controls for enabling two-stage sampling, selecting any checkpoint from `models/latent_upscale_models`, and choosing the number of high-resolution steps.

### Changed

- In both one-stage and two-stage reference-video generation, enabling Video Original Audio now promotes the edited soundtrack to the locked native AV path: every segment receives the exact timeline slice with a zero audio denoise mask, and final output uses the continuous original waveform. Disabling it fixes the AV audio stream and final master to silence instead of asking H3 to generate replacement sound; an explicitly uploaded locked audio asset still takes priority.
- Reduce routine two-stage timing, memory, upscaler, and tiling messages to debug logging.
- Give the retained side of a learned 3D latent lift real low-resolution predecessor context, eliminating the fixed dark/bright pulse at a trimmed segment boundary without restoring a high-resolution latent paste.
- Preserve both native low-resolution tails and final high-resolution Drift-Control anchors across every segmented generation mode, including text, image, audio, image-plus-audio, reference video, and digital-human workflows.

### Fixed

- Eliminate progressive blur, white flashes, and visible joins at two-stage long-video boundaries by applying continuation consistently at both resolution stages.
- Keep locked digital-human audio on the native AV mask/sigma path through both SelfLift stages and restore one continuous original waveform during final assembly.
- Preserve the PR #9 DOM-widget host width pin while integrating the two-stage Material Planner UI.

## [0.7.0] - 2026-09-15

### Added

- Add a compact all-in-one workflow covering material-free T2V, image/audio reference generation, editable-video reference, character replacement, motion transfer, digital humans, and manually segmented long-form generation.
- Support user-authored GEN windows, global or per-segment prompts, per-segment media assignments, seam overlap calculation, and final tail trimming directly in Material Planner plans.
- Add locked-original-audio generation for long-form digital humans and singing avatars. Source audio is sliced per segment, injected through the native AV-latent mask/sigma path for lip-sync guidance, and restored unchanged during final assembly.
- Remove global upload-count limits from the standalone image and audio libraries. Each generated segment continues to enforce MiniMax H3's native maximum of 9 reference images and 3 reference audio clips.

### Changed

- Simplify the primary long-video architecture to Material Planner → Finite Segment Sampling. Remove Long Reference Auto Segmentation, keep all segment boundaries user-authored, and hide Plan Encoder from the new-node menu while retaining it for internal expanded graphs and legacy workflows.
- Consolidate the shipped examples to the all-in-one workflow and the Omni prompt-generation workflow, and rewrite both READMEs around these two entry points.
- Make adaptive Drift-Control the only finite-segment video continuation path and remove the public continuation-mode selector. The mask derives its temporal prefix from the H3-aligned overlap selected by the user, preserves up to four clean-boundary taper steps, and follows the connected external sigma schedule, including accelerated 4-step and 8-step configurations. Continued audio uses Soft AV: its final eight latent ticks follow a half-cosine release, and assembly gives the incoming segment ownership of the same aligned overlap so the transition reaches the final soundtrack.
- Use English as the base language for node definitions, tooltips, status messages, and the custom timeline UI. Add official ComfyUI `locales/en` and `locales/zh` resources; the dynamic timeline follows the active ComfyUI locale and safely falls back to English.
- Simplify finite-segment sampling by removing the per-segment seed-increment and Guide-mask switches. Every segment now reuses the same seed.

### Fixed

- Merge community Pull Request #9 to keep the timeline DOM-widget host width pinned to the current node width after ComfyUI frontend layout passes.

### Security

- Replace the plugin-owned network-reachable chunk writer with ComfyUI's official `/upload/image` endpoint and keep all timeline uploads in a fixed input subfolder.
- Restrict media inspection and preview generation to direct Timeline Director uploads, change both helpers to POST, and add file-size, duration, dimension, concurrency, timeout, and proxy-cache limits.
- Keep detailed decoder/FFmpeg failures in server logs while returning only bounded public errors to browser clients.

## [0.6.0] - 2026-09-01

### Added

- Add optional `提示词序号` input to the material planner for per-segment image/audio selection.
- Add an explicit segment-count setup flow and drag-and-drop per-segment material boards; Picture/Audio ordinals restart from 1 inside every segment.
- Add a Chinese Agent specification for writing parseable finite-segment prompts.

### Compatibility

- Existing workflows with no prompt-index connection or a segment count of 0 continue to use the complete reference library.

### Fixed

- Restore full timeline editing under Nodes 2.0: timeline presses are captured before canvas gestures, active pointers remain captured outside the node, video clips explicitly select their host node, and the cyan generation range now has a full-width move rail plus in-bounds resize handles.
- Allow an empty material plan to run as native MiniMax H3 text-to-video instead of raising “no reference materials”. Empty plans now tokenize only the prompt, create the normal empty AV latent, and skip the Guide dependency entirely.
- Keep timeline dragging and preview playback responsive in Nodes 2.0 by updating only the active clip, generation range, playhead, snap guide, and paired audio geometry during animation frames; the expensive timeline/media DOM rebuild now happens once after drag release.
- Stop the cyan generation-range overlay from stealing pointer input from overlapping video clips. Video bodies and trim handles remain directly draggable, while the `GEN` grip, cyan edge handles, and empty cyan area move or resize the generation range.
- Remove stale invisible DOM hit areas after node resizing or segment-panel contraction: the director now measures natural content height, shrinks as well as grows, and leaves unused DOM-widget space transparent to ComfyUI canvas pointer events.
- Keep the hidden `timeline_data` multiline widget hidden after ComfyUI recreates or resets its DOM wrapper during resize/configure. Its real `.dom-widget` host is now collapsed to zero and cannot intercept canvas drags.
- Allow independent image/audio cards to be copied into per-prompt segment bins while retaining move-based reordering inside the source library. This fixes drag-over highlighting followed by a cancelled drop.
- Lay out multiple image/audio cards horizontally inside each per-prompt segment bin.
- Keep the custom director DOM host at its measured content height and retain a stable node-chrome allowance, preventing Nodes 2.0 from shrinking the node to half-height after selection or resize.

### Changed

- Split the finite long-video path into a pure `MiniMax H3 有限分段展开` planning node and a separate `MiniMax H3 有限分段采样` graph-expansion node. Sampler, scheduler, model, CLIP, and VAEs are no longer inputs of the planning node.

### Removed

- Remove the old generic-loop helper nodes, Loop-dependent workflows/tests/docs, and the ComfyUI PR #15923 runtime dependency.

### Experimental

- Add plugin-owned finite planning and sampling for known segment counts. It performs per-segment selection/encoding/sampling, direct AV-latent continuation, linear temporal masking, overlap removal, and ordered image/audio assembly.
- Add `MiniMax时间线插件内置有限分段工作流.json`, using standard sampler/scheduler/video nodes around the two finite nodes.
- Verify the finite path end to end at 512x288: two 56-frame segments with a 22-frame overlap produced exactly 90 frames at 24 fps with audio.
- Add a dynamic 0→1 linear temporal noise mask to latent-loop continuation. The mask length follows the aligned overlap frames, directly places the previous sampled AV-latent tail at the next segment's opening, and progressively releases video/audio denoising toward the end of the overlap.
- Add an opt-in `MiniMax H3 Direct Latent Guide` node for controlled continuation tests that reuse a sampled H3 video-latent tail without an RGB decode/encode round trip.
- Add an objective video-difference node and a reproducible API workflow comparing native RGB Guide, direct latent Guide, and a single VAE round trip. Production planner, encoder, and compatibility-director behavior is unchanged.

## [0.4.1] - 2026-08-27

### Fixed

- Keep the director DOM fully inside the node after manual width/height resizing by measuring wrapped content, accounting for ComfyUI DOM-widget chrome, and automatically enforcing the resulting minimum node height.
- Allow narrow layouts to wrap settings and inspector controls as complete fields instead of squeezing Chinese labels into vertical characters.

## [0.4.0] - 2026-08-27

### Added

- Split workflow architecture with `MiniMax H3 Material Planner` and `MiniMax H3 Plan Encoder`, removing the dependency cycle when timeline media is inspected by `MiniMax-H3 Prompt Rewriter Omni`.
- Compact `MINIMAX_H3_OMNI_MEDIA_BUNDLE` connection that carries exact Picture, Video, standalone Audio, and paired video-soundtrack order through one socket.
- `MiniMax H3 Omni Media-Bundle Prompt Bridge`, which calls the installed Prompt Rewriter Omni backend and returns only `rewritten_prompt`.

### Changed

- Material Planner outputs were reduced from 23 sockets to two: the H3 plan and the ordered Omni media bundle.
- Every reference video is now strictly cropped to its intersection with the cyan generation range. Outside source frames no longer enter prompt rewriting, H3 video-reference encoding, or per-clip Guides.
- Intersecting videos are numbered left-to-right on the timeline, and the same interval plan is shared by the Omni bridge and final H3 encoder.
- The original monolithic Timeline Director remains available as a backward-compatible node.

### Documentation

- Added a Chinese operational guide for video-generation agents covering long-video segmentation, fixed-Guide overlap, H3 prompt alignment, audio continuity, reference ordering, and deduplicated assembly.
- Added three lightweight example workflows for the compatibility timeline, split planner/encoder, and Prompt Rewriter Omni pipeline.
- Reworked the Chinese and English READMEs into a shorter quick-start guide with compressed workflow screenshots, explicit Prompt Rewriter dependency information, and project credits.

## [0.3.2] - 2026-08-27

### Added

- Video, image, and audio picker buttons now support selecting and importing multiple files in one operation.

### Fixed

- Mouse-wheel events over the director DOM are forwarded to the ComfyUI canvas so canvas zoom continues to work under the cursor.
- Reduced the director DOM widget height from 750 to its 674-pixel content height and removed the forced oversized node height.

## [0.3.1] - 2026-08-26

### Added

- Drop image, audio, and video files directly anywhere inside the director widget to upload them to the correct media collection.
- A full-widget drop overlay provides clear visual feedback during external file dragging.

### Fixed

- External file drops are captured inside the director and prevented from reaching ComfyUI's canvas handlers, avoiding unwanted Load Image nodes or embedded-workflow loading.

## [0.3.0] - 2026-08-26

### Added

- Per-clip video-purpose selector with `Fixed Guide`, `Editable Reference`, and `Boundary Only` modes.
- Editable-reference mode for character, clothing, and style replacement: the selected overlap becomes `<Video N>` without any hard guide.
- Boundary-only mode keeps the overlap as `<Video N>` while anchoring only its first and last frames.
- Drag-and-drop reordering for standalone image and audio bins; prompt ordinals and backend `ref_image_N` / `ref_audio_N` inputs update immediately.

### Compatibility

- Existing workflows and newly uploaded clips default to `Fixed Guide`, preserving the 0.2 behavior until the user explicitly changes a clip mode.

## [0.2.0] - 2026-08-26

### Added

- Native `MiniMaxH3AddGuide` integration for fixed image, video-clip, and optional soundtrack guides at generated-frame positions.
- Timeline visualization of legal fixed-guide frame counts.

### Changed

- Video overlap inside the cyan range is now hard-anchored as a guide; only source context outside crossed edges becomes an ordinary `<Video N>` reference.
- Empty gaps now anchor the nearest left/right stills at the generated first/last frame without consuming `<Picture>` slots.
- Multi-frame guides follow H3's official `5 + 17n` constraint; legal batches plus single-frame guides preserve every source frame (24 frames become `22 + 1 + 1`).
- Long fixed overlaps are decoded in bounded 15-second windows at the node canvas resolution to avoid materializing an oversized source-frame tensor.

## [0.1.1] - 2026-08-24

### Added

- Global video-soundtrack reference toggle on the original-audio track. Disabling it keeps video references active while omitting `ref_video_audio_N` inputs.

### Fixed

- Do not create automatic boundary frames when the cyan selection fully contains a reference video or exactly matches its edges.
- Keep the front-end reference-label preview consistent with the backend boundary-frame rules.

## [0.1.0] - 2026-08-23

### Added

- Editable multi-video reference timeline for MiniMax H3 Ref2VA.
- Bound original-audio waveform track for uploaded videos.
- Clip move, trim, split, delete, and precision editing controls.
- Draggable red playhead with low-resolution proxy monitoring.
- Cached `480×270 / 12fps` silent preview proxies.
- Cyan generation range with move, resize, snapping, and gap matching.
- Bidirectional synchronization between the cyan range and `generation_seconds`.
- Partial-overlap reference extraction with paired soundtrack timing.
- Automatic selection-edge boundary frames and empty-gap bridging.
- Standalone reference image and audio bins with independent numbering from 1.
- H3 presentation ordering that keeps independent media labels stable.
- Reference-media resizing to the node output canvas during decoding.
- Chunked media upload endpoints.
- `视频原声合并` timeline-mixed audio output.
- `独立音频合并` concatenated standalone-audio output.
- Workflow JSON persistence, example workflow, and media smoke tests.
- English and Simplified Chinese documentation.
