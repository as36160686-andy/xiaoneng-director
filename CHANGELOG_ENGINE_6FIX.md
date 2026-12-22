# 六项引擎问题修复说明 (2026-12-21)

## 背景
针对工作流 `0.MiniMax H3导演台.json` 与插件 `xiaoneng-director` 的 6 项确认/修复。
修复前备份目录：`_backup_before_engine_20261221_214553/`。

## 修复内容

### 1. 引擎自由切换真正生效（engineForce 接线）
**问题**：导演台 UI 有 `Engine` 下拉框（auto/tela/comfyui），但 Python 后端没有任何代码读取 `engineForce`，下拉框是装饰性的，切换无效。
**修复**：
- `minimax_h3_finite_segments.py` 新增 `resolve_engine_force(finite)`，从 `source_plan.timeline.engineForce` 读取选择（缺省/非法值降级为 auto）。
- `MiniMaxH3FiniteSegmentSampler.execute()` 把 `engine_force` 通过 `selflift_settings` 传给 SelfLift 采样器；单阶段构图在 `engine_force == "comfyui"` 时跳过 Tela 分支，强制原生采样。
- `SelfLiftH3Sampler` 新增可选输入 `engine_force`；`progressive_sample()` 增加 `engine_force` 参数：`comfyui` 完全跳过 Tela 资格检查，`tela` 优先 Tela 且不合格时告警并回退，`auto` 维持原行为。
- 工作流 JSON 的 timeline state 补上 `engineForce:"auto"` 默认值。

### 2. 引擎指示灯不亮（根因：后端从未广播 engine 字段）
**问题**：前端 `setEngine()` 依赖 `detail.engine`，但所有后端 progress 广播载荷都没有 `engine` 字段，灯从未被点亮。
**修复**：
- `live_preview.py` 新增 `push_engine()`，并给 `push_stage()` 增加可选 `engine` 参数。
- `MiniMaxH3SegmentProgress` 新增 `engine` 输入并写入 progress 载荷，构图时按 `engine_force` + 资格预判填入引擎名。
- `MiniMaxH3InternalSampler.execute()` 在 Tela 成功/回退时分别广播 `tela`/`comfyui`。
- `progressive_sample()` 在二采资格检查后、以及低清/高清运行时回退时广播真实引擎。
- 前端 finish 分支已有 `setEngine("")` 清灯逻辑，任务结束自动熄灭。

### 3. 生成阶段进度同步
**问题**：Tela 路径渲染是整块阻塞调用，没有逐步回调，阶段面板缺少低清/高清采样阶段。
**修复**：
- `MiniMaxH3InternalSampler.execute()` 推送 `STAGE_MODEL_LOAD` 与 `STAGE_LOW_SAMPLE`。
- `progressive_sample()` 的 Tela 低清/高清完成后补发 `STAGE_LOW_SAMPLE`/`STAGE_HIGH_SAMPLE`（带 engine 字段）。
- ComfyUI 原生路径原有阶段推送保持不变。

### 4. 低清视频监看预览同步
**问题**：Tela 二采低清路径只调了原生 latent callback，没有把低清动图推到导演台监看面板。
**修复**：`progressive_sample()` 的 Tela 低清分支按 `live_preview` 开关调用 `push_step_preview()`，与 ComfyUI 原生路径一致。

## 验证
- 全部修改文件通过 `py_compile` 与 `node --check`。
- 冒烟测试：`push_engine`/`push_stage` 载荷含正确 `engine` 字段；`resolve_engine_force` 对 auto/tela/comfyui/缺省/非法值均返回预期结果。

## 补充：Engine 标签固定中文（2026-12-21 21:58）
- 用户要求把界面上的 `Engine` 改为中文「引擎」。
- 前端新增 `TIMELINE_ENGINE_ZH` 固定中文字典，并把 `engineForce` / `engineForceHint` 合并进 `TIMELINE_PINNED_ZH`；`tr()` 最优先读取固定字典，因此无论 ComfyUI 界面语言或语言包状态如何，标签都显示「引擎」，悬停提示也固定为中文。
- `locales/en/main.json` 与 `locales/zh/main.json` 同步补齐 5 个 engineForce 词条（zh 标签为「引擎」、选项为「自动 / Tela / ComfyUI」），`tests/smoke_i18n.py` 增加对应断言。
- 备份：`_backup_before_engine_label_20261221_2158/`（JS、两份语言包、smoke 测试）。
- 验证：`node --check` + `smoke_i18n.py` PASS。纯前端改动，硬刷新界面/重开标签页即可生效。

## 补充：加速栈按引擎联动（v0.10.2，2026-12-21 22:08）
- 用户要求把 TeaCache / PathchSageAttentionKJ / BlockSparseAttention 编排进 xiaoneng-director，并在选 Tela 时自动关闭、选 ComfyUI 时开启。
- 实现：`minimax_h3_finite_segments.py` 新增 `wrap_model_with_comfy_accelerators()`，在有限分段图展开阶段按 `engineForce` 注入三节点链。`comfyui` 注入；`tela` / `auto` 跳过，保证 Tela 资格检查不因 `model_function_wrapper` / `patches_replace` 被拒。`segment_video_sampler.py` 同步接入，并把 `engine_force` 传给 SelfLift。
- 段缓存键加入 `engine_force` / `comfy_accelerators`，避免切换引擎后复用旧缓存。
- 工作流 V2：节点 70「加速插件」设为 Bypass（mode=4），模型加载直连采样子图；V1 归档到 `_workflow_versions/0.MiniMax H3导演台_V1.json`，版本清单与 MD5 已写入 `VERSIONS.md`；插件 example_workflows 同步。
- 再次确认：Tela 与 SelfLift 可同时开启；Tela 路径模型无 Python 补丁，SelfLift 低清/高清两阶段仍由 Tela 执行。
- 验证：定向测试确认 comfyui 出现 3 个加速节点、tela/auto 均不出现，缓存键随引擎变化；`py_compile`、`node --check`、`smoke_i18n.py` PASS。`smoke_finite_segments.py` 在原有历史断言处失败（备份文件对照同失败），与本改动无关。
- 备份：`_backup_before_accel_orchestration_20261221_2208/`。

## 补充：Tela 加速 patch 白名单（v0.10.3，2026-12-21 23:05）
- 实机发现：即使磁盘工作流已恢复 V2（节点 70 Bypass），浏览器的 `auto` 仍回退 ComfyUI，日志为 `two-stage fallback to ComfyUI (low=model_options has model_function_wrapper, high=...)`。
- 用 ComfyUI history API 查后端实际提交的图，确认浏览器提交的是前端缓存的旧图：`UNETLoader → TeaCache → SageAttention → BlockSparse → FiniteSegmentSampler` 三节点仍串联启用。改磁盘文件无法更新已打开的标签页，localStorage 会反复恢复旧图。
- 采用治本方案 B（后端白名单）：`tela_handoff.check_tela_eligibility()` 精确放行三类已知 patch——TeaCache 的 `_teacache_wrapper`、BlockSparse 的 `dit/double_block` `patches_replace` + `block_sparse_attention` callback、SageAttention 的 `optimized_attention_override`。Tela 由 C++ DLL `engine.render(req_path)` 直接渲染，不调用 Python denoiser，这些 patch 在 Tela 路径下是死代码，放行安全；选 ComfyUI 时加速照常生效。
- 安全网不撤：未知 wrapper / 未知 patch 名称或块 / 未知 callback key 仍拒绝；新增 `TIMELINE_DIRECTOR_TELA_STRICT_ACCEL=1` 恢复严格模式。
- 验证：新增 `tests/smoke_tela_whitelist.py`，9 项用例全过（放行三类已知、拒绝未知 wrapper/patch/callback、严格模式开关）；`py_compile` PASS。
- 备份：`_backup_before_tela_whitelist_20261221_2305/`（tela_handoff.py）。
- 生效：需重启 ComfyUI（后端 Python 改动）。重启后即便前端是旧图，`auto` 也应能走 Tela。
- 推荐说明：对比路径 A（手动重载工作流）不可靠，采用路径 B 治本；两者可叠加。

## 补充：放行三个加速节点是否与 Tela 自身加速冲突（源码核查 23:08）
- 用户问：放行 TeaCache/BlockSparse/SageAttention 会不会与 Tela 自身加速冲突。结论：**不会冲突，也不会叠加——Tela 路径下这三个 patch 是死代码，不执行。**
- 三个 patch 的加速逻辑都只在 ComfyUI Python 采样循环里触发：
  - TeaCache：`model_function_wrapper` 由 `comfy/samplers.py:333/535` 在每次 `calc_cond_batch` 调用 `apply_model` 时执行 rel-L1 缓存判断。
  - BlockSparse：`patches_replace["dit"]["double_block"]` 由 transformer block 前向执行；`ON_PREPARE_STATE` callback 由 `comfy/samplers.py:258/407` 在每步 `prepare_state` 触发。
  - SageAttention：`optimized_attention_override` 由 attention 前向执行。
- Tela 路径全程不进入 Python 采样循环：SelfLift 的 `use_tela` 分支（`selflift_runtime/nodes.py:768-886` 低清、`:1019-1073` 高清）只有 `build_director_request` → `run_packed_request` → C++ `engine.render(req_path)`；`comfy.samplers.sample()` 只在 `not use_tela` 分支（`:888-893`）调用。Tela 只从 Python model 读取元数据（`model_sampling` 的 shift/audio_shift、`latent_format`、`get_model_object`），不做任何 denoiser forward。
- 因此：Tela 渲染 = Tela 自己的 C++ 加速独立生效；三个 Python patch 挂着但永不执行，既不会帮倒忙也不会抢资源。选 ComfyUI 时三条 patch 照常生效。两条路径的加速互不干扰。
- 唯一副作用：`unload_comfy_vram()` 会触发 BlockSparse 的 `ON_CLEANUP` → `patch.reset()`，仅重置缓存状态，无加速逻辑，无害。

## 补充：启动自检日志 + 品牌名统一（v0.10.4，2026-12-21 23:20）
- 用户要求：① 给 V2 加启动自检日志；② 把插件/日志中的 `TimelineDirector` 字样改为 `xiaoneng_director`。
- **启动自检**：新增 `self_check.py`，在插件 `__init__.py` 导入时输出报告（版本 / Tela 运行时 / 加速 patch 白名单 / 加速节点 / 环境开关）。加速节点探测有个坑：ComfyUI 在 `init_extra_nodes()` 才把外部节点写入 `NODE_CLASS_MAPPINGS`，而插件导入更早，因此启动期只显示「节点表尚未载入，将在首次引擎决策时复核」，真正的判定放在引擎决策时（此时映射表已完整）。
- **引擎决策日志**：`log_engine_decision()` 打印「选择=… → 实际=… | 加速节点状态 | 原因」。SelfLift 二阶段（`selflift_runtime/nodes.py`）与单阶段（`tela_handoff.py`）均接入，且与 `push_engine` 指示灯广播共用同一判定结果。
- 日志级别用 `warning` 而非 `info`：root logger 可能只配到 WARNING，info 会被静默丢弃。
- **品牌改名范围**：32 处 Python 日志前缀 + 3 个 logger 名 + 9 处前端 `console.*` 全部改为 `xiaoneng_director`；另有 1 处 `TimelineDirector:` 漏网前缀一并修正。**节点类型名 `MiniMaxH3TimelineDirector` / `MiniMaxH3TimelinePlanner` 保持不变**（API 标识符，改了会破坏工作流与语言包）；语言包 `locales/*/main.json` 的同名键亦保持不变；README 中上游致谢链接按原样保留。
- 备份：`_backup_before_rename_20261221_2317/`。
- 验证：`py_compile` 全文件 OK、`node --check` OK、`smoke_self_check.py` PASS、`smoke_tela_whitelist.py` PASS(9)、`smoke_i18n.py` PASS；自检三场景实测输出正确。

## 未做（需实机确认）
- 未在实机跑完整生成（无运行环境），速度对比与画面效果需用户实机验证。
- 未推送 GitHub（用户未要求）。按长期规则，推送到 GitHub 时需同步更新 CHANGELOG.md 并创建 Release。

---

# 五项引擎问题实机核查与修复 (v0.10.5，2026-12-22)

修复前备份目录：`_backup_before_tela_progress_20261222_0300/`。

## 问题 1：4 次运行实际用了什么引擎（核查结论，非缺陷）
从 `user/comfyui.log` 逐条提取的实机证据：

| # | 时间窗 | 引擎 | 路径 | 耗时 |
|---|---|---|---|---|
| 1 | 01:58:32–02:01:25 | **Tela** | SelfLift 二阶段（低清 6 步 + 高清 2 步） | 低清 81.7s / 高清 87.0s / 总计 237.18s |
| 2 | 02:03:38–02:09:12 | **Tela** | 单阶段 8 步 | 334.4s / 总计 397.69s |
| 3 | 02:10:14–02:13:32 | **ComfyUI** | 原生采样 | 198.79s |
| 4 | 02:14:08–02:18:31 | **ComfyUI** | 原生采样（进度条 `8/8 [02:41<00:00, 32.09s/it]`） | 262.92s |

**重要事实澄清**：用户描述为「4 段视频」，但日志显示这 4 次运行**每次只实际生成了第 1 段**（`正在生成第 1/9 段 · 重新采样 · Segment 1`、`勾选段 [1] 已采样；参与成片 1/9 段`）。「全部 9 段生成完成」只是收尾广播，不代表 9 段都跑了。其余 8 段未勾选、未执行。

**生成参数核对**：分辨率 1280x736，latent 形状 `(1,24,37,24,40)`（低清）/ `(1,24,37,46,80)`（高清），低清 6 步 + 高清 2 步共 8 步。Tela 与 ComfyUI 两条路径共用同一份 sigma 调度与 latent 形状，参数一致且正确。

**速度结论（RTX 4070 Laptop 8GB）**：本机实测 ComfyUI 原生略快于 Tela（单段 198–263s vs Tela 单阶段 334s）。但 Tela 二阶段 237s 已接近 ComfyUI，且 Tela 显存占用更低（`unload_comfy_vram()` 主动释放 ComfyUI 模型）。Tela 的真正优势在 8GB 显存下不 OOM，以及未来版本 Tela 继续优化。

## 问题 2：Tela 路径低清监看无预览（已修复）
**根因**：内置 `tela.dll` v0.5.22 **本来就导出** `tela_set_progress` / `tela_progress_event_bytes` / `tela_get_preview_frames`（Tela ABI v2 起提供），但插件此前完全没接。Tela 路径只调用 `engine.render(req_path)` 一次性阻塞渲染，插件只能在**整块渲染结束后**推一次预览 —— 所以一采/二采过程中监看面板是空的。
**修复**（v0.10.5）：
- `tela_handoff.py` 新增 `_ProgressEvent` 结构体（逐字段对齐 `native/include/tela/engine.h`，`sizeof=200`），运行时用 `tela_progress_event_bytes()` 做 ABI 校验，不匹配即降级。
- 新增 `DirectorEngine.set_progress_callback()` / `preview_frames()` 与 `TelaProgressBridge` 桥接类，把 `TELA_STAGE_STEP_X0` 事件转成监看面板推送。
- `live_preview.py` 新增 `push_rgb_preview()`，把 Tela 的 RGB24 引擎缓冲转成 WebP 动图。
- 三条 Tela 路径全部接入：单阶段、SelfLift 二阶段低清、SelfLift 二阶段高清。

## 问题 3：引擎指示灯任务结束不熄灭（已修复）
**根因**：前端 `setGenProgress()` 的判断顺序错了 —— 后端 finish 事件同时带 `stage="done"`，代码先命中 `if (detail.stage === "done") return;` 提前返回，导致后面 `phase === "finish"` 分支里的 `this.setEngine("")` **永远执行不到**。
**修复**（v0.10.5）：把 `phase === "finish"` 判断提到函数最前，finish 必定清灯；`stage === "done"` 分支也补清灯；`clearGenProgress()` 兜底路径同样清灯。

## 问题 4：引擎选项框太小、文字显示不全（已修复）
**根因**：`.m3td-field select` 通用宽度仅 72px，装不下「ComfyUI」。
**修复**（v0.10.5）：新增 `.m3td-field .m3td-engine-select { width:112px }`，挂到 `engineForce` 下拉框。

## 问题 5：点击运行后要等约 30 秒才启动（已定位并加日志）
**根因**：不是引擎慢，是「点击运行 → 第一段进度」之间的 **VAE/文本编码静默区**：
- `minimax_h3_timeline_director.py:_encode_timeline_plan()` → `_execute_h3_independent_first()`：4 张参考图逐张 `h3_nodes._resize()` + `vae.encode()`，随后 `clip.tokenize()` + `clip.encode_from_tokens_scheduled()`（Qwen3-VL 文本编码）。
- 实测：01:58:02.649 打印 `Encoding planned H3 refs at 1280x736: 4 images...` → 01:58:32.250 才打印 `正在生成第 1/9 段`，中间 **29.6 秒无任何日志**。ComfyUI 路径同样有 31.8 秒等待。
- 该耗时与引擎无关（Tela 与 ComfyUI 都一样），是参考图 VAE 编码 + 提示词编码的固有成本。
**修复**（v0.10.5）：在这两个环节补逐步日志，让等待过程可见。日志级别用 `warning`（root logger 停在 WARNING，`info` 会被静默丢弃）。
**后续可选优化**：参考图 latent 与提示词 conditioning 做缓存（同一批参考图 + 同一提示词可复用），可把这 30 秒压到接近 0；本次未做，留待用户确认。

## 验证
- `py_compile`（5 个改动文件）OK；`node --check`（前端 JS）OK。
- `_ProgressEvent` 结构体与 C 头文件**逐字段偏移/尺寸比对一致**（sizeof=200, align=8）。
- `tests/smoke_tela_progress_preview.py` PASS(33 项)：Tela 进度 ABI 守卫、RGB 预览载荷、finish 先于 stage==done 的判断顺序、引擎下拉框宽度。
- `tests/smoke_tela_whitelist.py` PASS(9)、`tests/smoke_i18n.py` PASS 未受影响。

---

# Tela 慢于 ComfyUI 的根因与原生加速方案（v0.10.6）

## 事实澄清（此前两处判断有误，已更正）
1. **量化不是差异来源**：Tela 与 ComfyUI 用的都是同一份 INT8 权重（`_int8_convrot.safetensors`）。日志里的 `torch.bfloat16` 是 **Qwen3-VL 文本编码器**的精度，不是 DiT。插件此前压根没传过 `quant` 选项，Tela 默认就是 `dit=int8`。
2. **ComfyUI 那三个加速节点在 Tela 路径上是死代码**：TeaCache / BlockSparseAttention / SageAttention 都是 Python 层的 model patch，只在 ComfyUI 的 PyTorch 采样循环里触发。Tela 由 C++ DLL 直接 `engine.render()`，根本不进那个循环 —— 所以 ComfyUI 侧开着加速，Tela 侧一点都吃不到。

## 真正的差距：Tela 原生加速一个都没开
插件只给 `tela_open` 传了 4 个选项（`checkpoint` / `preview` / `sampler` / `lora`）。Tela 的 `--spark` 默认是 **off**（只有走 `default.txt` preset 才 on），而 C API 走的是 `parse_c_options → parse_with_auto_preset` 同一套解析器，但**我们绕过了 preset**，所以这些原生加速全部没生效：

| Tela 原生开关 | ComfyUI 侧对应物 | 作用 |
|---|---|---|
| `spark` + `spark-topk` + `spark-warmup` | BlockSparseAttention | Spark-H3 块稀疏注意力 |
| `step-cache` + `step-cache-thresh` | TeaCache | 跨步 x0 缓存复用 |
| `reuse` | （无） | 块级 KV 跨步复用 |
| `ref-cache` | （无） | 参考图 source-KV 缓存 |
| `cuda-graph` | （无） | 静态形状 CUDA Graph 捕获/重放 |
| `quant dit=int8` / `text=int8` | （无） | 显式量化格式 |

## 为什么不加 LoRA、也不换采样器
- **LoRA**：用户明确拒绝。少步蒸馏 LoRA（AnyFlow2 / Pika / pi-H3）虽能 8→4/6 步，但用户 checkpoint 是社区微调版 `Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_int8_convrot.safetensors`，蒸馏 LoRA 不保证兼容；而且上述原生加速**全部是纯运行时优化，不需要任何 LoRA**。
- **采样器**：必须保持 `euler`。SelfLift 在低清/高清之间切分 sigma 调度（`sigmas[:transition_step+1]` / `sigmas[transition_step:]`），且请求里 sigma 是逐值传递的（`"sigmas": sigmas_cpu`）。多历史槽采样器（`dpmpp_2m` / `res_multistep` / `er_sde` / `dpmpp_3m_sde`）依赖前一步的历史状态，在切分处会断链；Tela 官方文档也警告多步采样器与窗口切换不兼容。且所有候选的 NFE/step 都不低于 euler，不会更快。

## 实测验证（用内置 `tela.dll` v0.5.22 的真实解析器）
直接调用 `tela_open` 试探每个选项，解析器会对未知键报 `unknown option`、对非法值报取值域，因此可以逐项确认拼写与取值：

```
unknown option 'totally-unknown-key'                 ← 对照组
spark=bogus       → spark=bogus: on or off
step-cache=bogus  → off, reuse, tea, taylor, reuse+tea or reuse+taylor
reuse=bogus       → reuse=bogus: on or off
cuda-graph=bogus  → off, on, or auto
quant=dit=bogus   → must be one of bf16 int8 w4a4 w4a8 nvfp4 nvfp4a8
spark-topk=99     → must be in (0, 1)
preview=tae       → must be auto, on, off, linear, vae, or a .safetensors path/URL
quant=dit=int8,text=int8   → wanted <part>=<type>   ← 逗号合并写法被拒绝
```

**结论**：`quant` 必须是**重复键**（`quant=dit=int8` + `quant=text=int8`），这正是 CLI 的写法；`preview` 的合法值里包含 `auto`，而插件此前用的是 `off`。

## 顺带发现：`preview=off` 就是预览失效的真正根因
Tela 在 `preview=off` 时**根本不生成解码后的预览缓冲**，`tela_get_preview_frames` 必然返回空。所以即便 v0.10.5 接上了原生进度回调，画面也推不出来。v0.10.6 把默认改为 `preview=auto`（保留在选项链 index 1 的原位置，布局与旧版一致），并保持加速总开关关闭时为 `off`，可一键回退对照。

## 实施内容（v0.10.6）
- `tela_handoff.py`：新增 `TelaAccelConfig`（`to_options()` / `off()` / `describe()`）、`accel_config_from_plan()`；`build_engine_options()` 增加 `accel` 参数并把 `preview` 固定在 index 1；`open_director_engine()` / `sample_single_stage_tela()` 透传 accel。
- `minimax_h3_finite_segments.py`：新增 `_tela_accel_settings()`（plan → 节点输入映射）；`MiniMaxH3InternalSampler` 增加 8 个 `tela_*` 输入。
- `selflift_runtime/nodes.py`：`SelfLiftH3Sampler` 增加 8 个 `tela_*` 可选输入；`progressive_sample()` 增加 `tela_accel` 参数，两处 Tela engine 打开点透传；引擎决策日志追加加速摘要。
- `segment_video_sampler.py`：构图时把 accel 配置注入 SelfLift 采样节点与单阶段采样节点。
- 前端：新增「Tela 原生加速」面板（planner 视图、紧邻引擎选择框、总开关关闭时置灰），配置经 `timeline.telaAccel` 传给后端；中英文词条同步。

## 验证
- `tests/smoke_tela_native_accel.py` PASS(**51 项**)：选项渲染、`quant` 重复键、plan → config → 节点输入全链路、合并后选项布局、**对真实 DLL 解析器的取值域实测**。
- `tests/tela_native_accel.test.mjs` PASS：前端面板契约（仅 planner 可见、无采样器控件、默认值、状态序列化、关闭时置灰）。
- `tests/smoke_tela_lora.py` PASS、`tests/smoke_tela_progress_preview.py` PASS(33)、`tests/smoke_i18n.py` PASS 未受影响。
- 已知既有失败（与本次改动无关，已用 git HEAD 版本复核确认）：`tests/smoke_finite_segments.py`、`tests/prompt_asset_assignment.test.mjs`、`tests/segment_selective_run.test.mjs`。

## 尚未实施（需要实机对比后再决定）
- **`tela serve` 常驻模式**：Tela 官方的持久化服务能把 DiT 权重 + codecs + Qwen3-VL KV prefix cache 常驻（0 MiB VRAM drift），并提供异步视频队列、SSE 事件流与预览端点，官方也提供了 ComfyUI 节点包。收益随段数放大（用户是 9 段场景），但属于架构级改造，需单独评估。
- **实机速度对比**：本轮只验证了「选项被 Tela 解析器正确接受」，**尚未跑完一整段真实生成来测量加速后的实际耗时与画质差异**。`step-cache tea` 会轻微改变画面质量（这正是加速的代价），需要用户对比确认 `topk=0.2 / thresh=0.22` 是否是可接受的平衡点。
