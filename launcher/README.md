# 小能导演台 · 独立启动器

一键拉起 ComfyUI 引擎并打开无边框导演台窗口（看不到节点画布，只有铺满全屏的导演台界面）。
本目录是 `xiaoneng-director` 插件的配套启动器，可独立使用，也可打包成单个 EXE 分发。

## 文件说明

| 文件 | 作用 |
|---|---|
| `xiaoneng_director.py` | 启动器本体（纯标准库，无第三方依赖） |
| `启动小能导演台.vbs` | 推荐入口：完全无窗口静默启动（优先用同目录 EXE，其次用 Python） |
| `启动小能导演台.bat` | 兼容入口，作用同上 |
| `config.example.json` | 配置模板，复制为 `config.json` 后按需修改 |

## 使用方法

1. 把本目录（或打包出的 `XiaonengDirector.exe`）放在任意位置；
2. 若启动器**不在** ComfyUI 安装目录的子树内，把 `config.example.json` 复制为 `config.json`，
   填写 `comfy_root`（ComfyUI 根目录，含 `main.py`）与 `python_exe`（其 `.venv` 里的 `pythonw.exe`）；
   若启动器放在 ComfyUI 目录树内，留空即可——会自动向上探测含 `main.py` + `.venv` 的目录；
3. 双击 `启动小能导演台.vbs`。

启动器行为：引擎未运行时后台静默拉起（日志写入同目录 `logs/`）→ 轮询 `/system_stats` 等待就绪
（默认最长 900 秒，首次加载模型较慢属正常）→ 用 Edge/Chrome 应用模式打开导演台页面。
引擎已在运行则直接开窗口。

## 命令行参数

```
python xiaoneng_director.py              # 静默启动
python xiaoneng_director.py --splash     # 显示启动画面（调试）
python xiaoneng_director.py --no-window  # 只拉引擎不开窗口（调试）
python xiaoneng_director.py --build-exe  # 打包为 dist/XiaonengDirector.exe（自动安装 PyInstaller）
```

## 配置字段（config.json，全部可选）

| 字段 | 默认 | 说明 |
|---|---|---|
| `comfy_root` | 自动探测 | ComfyUI 根目录绝对路径 |
| `python_exe` | 自动探测 | 启动引擎用的 pythonw.exe 路径 |
| `server_args` | `--enable-manager --reserve-vram 0.2 --vram-headroom 0.1` | 追加给 `main.py` 的参数；显存紧张建议保留 `--lowvram` |
| `port` | `8188` | 引擎端口 |
| `browser` | `auto` | `auto` / `edge` / `chrome` / `default` / 浏览器 exe 完整路径 |
| `startup_timeout` | `900` | 等待引擎就绪的秒数上限 |

## 前置要求

- Windows + 已安装的 ComfyUI（含 MiniMax H3 支持）及其 Python 虚拟环境；
- `xiaoneng-director` 插件已装入该 ComfyUI 的 `custom_nodes/`；
- Edge 或 Chrome（用于应用模式窗口）。

## 打包 EXE

```
python xiaoneng_director.py --build-exe
```

自动生成 `dist/XiaonengDirector.exe` 并在本目录留一份副本；EXE 与脚本行为一致，
双击 EXE 即可，无需 Python 环境（但目标机器仍需有 ComfyUI 与其 Python 环境）。