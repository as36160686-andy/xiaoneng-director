# Changelog

All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This project is released under GPL-3.0.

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
