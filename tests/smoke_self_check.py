"""Smoke test for the xiaoneng_director startup / engine-decision self-check."""
from __future__ import annotations

import importlib.util
import logging
import sys
import types
from pathlib import Path

from aiohttp import web

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import PromptServer  # noqa: E402

if not hasattr(PromptServer, "instance"):
    PromptServer.instance = types.SimpleNamespace(routes=web.RouteTableDef())

PLUGIN_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "minimax_h3_self_check_smoke",
    PLUGIN_DIR / "__init__.py",
    submodule_search_locations=[str(PLUGIN_DIR)],
)
mod = importlib.util.module_from_spec(spec)
sys.modules["minimax_h3_self_check_smoke"] = mod
spec.loader.exec_module(mod)
sc = sys.modules["minimax_h3_self_check_smoke.self_check"]


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)


def main():
    logger = logging.getLogger("xiaoneng_director.self_check")
    capture = _Capture()
    logger.addHandler(capture)
    logger.setLevel(logging.WARNING)

    # 1. Startup report runs and contains the key fields.
    sc._STARTUP_DONE = False
    sc.run_startup_self_check()
    text = "\n".join(r.getMessage() for r in capture.records)
    for token in ("启动自检", "插件版本", "Tela 运行时", "加速 patch 白名单", "内建加载器", "环境开关"):
        assert token in text, (token, text)

    # 2. Running it twice does not duplicate the report.
    before = len(capture.records)
    sc.run_startup_self_check()
    assert len(capture.records) == before, "startup report must be one-shot"

    # 3. Engine decision log carries selection, result, accelerator state and reason.
    capture.records.clear()
    sc.log_engine_decision(
        "auto",
        "comfyui",
        reason="回退 ComfyUI（低清: model_options has model_function_wrapper）",
        segment=1,
        segment_total=9,
    )
    assert capture.records, "engine decision must be logged"
    msg = capture.records[-1].getMessage()
    for token in ("引擎决策", "auto", "comfyui", "原因"):
        assert token in msg, (token, msg)

    # 4. describe_engine_state returns a non-empty summary for every engine value.
    for engine in ("auto", "tela", "comfyui"):
        state = sc.describe_engine_state(engine)
        assert isinstance(state, str) and state.strip(), engine

    # 5. The built-in accelerator report degrades when a runtime library is
    #    missing (the accelerators live inside this plugin now, so the check
    #    is about libraries, not external node registrations).
    saved_libs = sc._ACCEL_LIBS
    try:
        sc._ACCEL_LIBS = ("definitely_not_a_library_xyz",)
        ready, missing = sc.accelerator_nodes_ready()
        assert ready is False
        assert missing == ["definitely_not_a_library_xyz"]
    finally:
        sc._ACCEL_LIBS = saved_libs
    # With both libraries present the report says ready.
    ready, missing = sc.accelerator_nodes_ready()
    assert ready is True and missing == []

    print("smoke_self_check: PASS")


if __name__ == "__main__":
    main()
