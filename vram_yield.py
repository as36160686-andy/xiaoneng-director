"""显存仲裁钩子：ComfyUI 加载模型前先让 Basalt 让卡（2026-12-28）。

背景：8GB 卡上 Basalt 常驻占 ~7GB。导演台一键生成/运行视频时，ComfyUI 任务
入队后立刻开始分配显存，而启动器让位看门狗（1.5s 轮询 + 宽限期）追不上这个
~2s 的窗口，出图必 CUDA OOM（用户 12-28 实撞两次）。

做法：统一拦截 comfy.model_management.load_models_gpu——加载模型前若 Basalt
仍在卡上且空闲显存不足，先 POST 18510/unload 让它让卡；Basalt 有在飞请求时
等它收尾再让（最长 120s），卸载后等显存真正释放（最长 60s）再继续加载。
所有节点代码都经模块属性调用 load_models_gpu，故本补丁全覆盖。
"""
import json
import time
import urllib.error
import urllib.request

import torch
import comfy.model_management as mm

BASALT_HEALTH = "http://127.0.0.1:18510/health"
BASALT_UNLOAD = "http://127.0.0.1:18510/unload"
YIELD_FREE_MIB = 6800      # 低于此值 = Basalt 还占着卡，需要让位
BUSY_WAIT_S = 120.0        # 等 Basalt 在飞请求收尾的最长时间
FREE_WAIT_S = 60.0         # 卸载后等显存释放的最长时间
UA = {"User-Agent": "xnd-vram-yield/1.0"}

_orig_load_models_gpu = mm.load_models_gpu


def _basalt_loaded() -> bool:
    try:
        req = urllib.request.Request(BASALT_HEALTH, headers=UA)
        with urllib.request.urlopen(req, timeout=0.6) as r:
            return bool(json.loads(r.read().decode("utf-8", "ignore")).get("loaded"))
    except Exception:
        return False


def _free_mib() -> int:
    try:
        free, _total = torch.cuda.mem_get_info()
        return int(free // (1024 * 1024))
    except Exception:
        return -1


def _yield_basalt() -> None:
    deadline = time.time() + BUSY_WAIT_S
    while time.time() < deadline:
        try:
            req = urllib.request.Request(
                BASALT_UNLOAD, data=b"{}", method="POST",
                headers={**UA, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                r.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 409:      # Basalt 有在飞请求：等它收尾再让
                time.sleep(3.0)
                continue
            break
        except Exception:
            break
    deadline = time.time() + FREE_WAIT_S
    while time.time() < deadline:
        if _free_mib() >= YIELD_FREE_MIB:
            break
        time.sleep(1.0)


def _load_models_gpu_with_yield(models, *args, **kwargs):
    try:
        if _basalt_loaded() and 0 <= _free_mib() < YIELD_FREE_MIB:
            _yield_basalt()
    except Exception:
        pass
    return _orig_load_models_gpu(models, *args, **kwargs)


mm.load_models_gpu = _load_models_gpu_with_yield