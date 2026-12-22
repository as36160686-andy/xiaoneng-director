# 4 个问题修复说明 (2026-12-21)

## 修复内容

### 1. 引擎灯在任务结束后熄灭 ✓
**问题**: 任务完成后引擎指示灯仍然亮着  
**修复**: 在 `setGenProgress` 的 `phase === "finish"` 分支中添加 `this.setEngine("")` 清除引擎灯  
**文件**: `js/minimax_h3_timeline_director.js` 第2042行

### 2. Tela 引擎生成阶段进度不显示 ✓
**问题**: 使用 Tela 引擎时，前端不显示生成阶段进度（模型加载/低清采样等）  
**修复**: 
- 给 `MiniMaxH3InternalSampler` 添加 `stage_segment` 和 `stage_total` 输入参数
- 在 `execute()` 中推送 `STAGE_MODEL_LOAD` 阶段
- 在 Tela 采样完成后推送 `STAGE_LOW_SAMPLE` 阶段
- 在图展开时传递 `stage_segment` 和 `stage_total` 给 `MiniMaxH3InternalSampler`  
**文件**: 
- `minimax_h3_finite_segments.py` 第2354-2450行（`MiniMaxH3InternalSampler` 类）
- `minimax_h3_finite_segments.py` 第2672-2679行和第2709-2716行（图展开调用）

### 3. 一阶段采样停止响应慢 ✓
**问题**: Tela 的 `render()` 是阻塞的 C 调用，Python 层无法中断，用户按停止需要等待很长时间  
**修复**: 使用 `ThreadPoolExecutor` 在后台线程执行 `render()`，主线程每 0.5 秒检查中断标志  
**原理**: 虽然底层 C++ 线程无法被强制中断，但 Python 层可以更快响应中断信号，UI 会更快更新  
**文件**: `tela_handoff.py` 第837-890行（`run_packed_request` 函数）

### 4. 关闭二采 auto 模式 Tela 一采卡死（诊断增强）
**问题**: 关闭 SelfLift 后走 auto 模式，Tela 引擎可能卡死  
**修复**: 添加详细诊断日志，帮助定位卡死位置  
**新增日志点**:
- `extract_tela_loras` 返回 None 时打印警告
- `unload_comfy_vram()` 前后打印日志
- `open_director_engine()` 前后打印日志
- `DirectorEngine.__init__` 中 `_open` 调用前后打印日志  
**文件**: 
- `tela_handoff.py` 第1019-1045行（`sample_single_stage_tela` 函数）
- `tela_handoff.py` 第447-454行（`DirectorEngine.__init__`）

## 测试建议

1. **引擎灯测试**: 生成视频，观察任务完成后引擎灯是否熄灭
2. **阶段进度测试**: 使用 Tela 引擎生成，观察前端是否显示"模型加载"和"低清采样"阶段
3. **停止响应测试**: 生成过程中按停止，观察 UI 响应速度
4. **卡死诊断**: 如果仍然卡死，查看 ComfyUI 控制台日志，定位卡死在哪个步骤

## 注意事项

- 修复 4 添加了详细日志，如果卡死问题仍然存在，日志会帮助定位具体位置
- 修复 3 的线程池方案不能强制中断 C++ 线程，但能让 Python 层更快响应
- 所有修改都是向后兼容的，不影响现有功能
