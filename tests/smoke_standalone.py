"""Smoke test: standalone app page + launcher (no GUI, no engine start).

Run from the ComfyUI root:
    PYTHONPATH=. ./.venv/Scripts/python.exe custom_nodes/xiaoneng-director/tests/smoke_standalone.py
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent


class _Routes:
    def __init__(self) -> None:
        self.get_paths: list[str] = []

    def get(self, path):
        def decorator(handler):
            self.get_paths.append(path)
            return handler

        return decorator


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_standalone_page() -> int:
    routes = _Routes()
    stub = types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=types.SimpleNamespace(routes=routes)))
    sys.modules["server"] = stub
    module = _load("xnd_standalone_app_test", PLUGIN / "standalone_app.py")
    assert sorted(routes.get_paths) == sorted(module.STANDALONE_ROUTES), routes.get_paths
    html = module.standalone_page_html()
    assert "xiaoneng_director=1" in html, "page must embed ComfyUI in standalone mode"
    assert "/system_stats" in html, "page must watch the backend"
    assert html.lstrip().lower().startswith("<!doctype html>"), "page must start with a doctype"
    print(f"[ok] standalone page served at {routes.get_paths}")
    return 3


def check_launcher() -> int:
    module = _load("xnd_launcher_test", PLUGIN / "standalone" / "launcher" / "xiaoneng_director.py")
    config = module.default_config()
    root = Path(config["comfy_root"]) if config["comfy_root"] else None
    assert root is not None and (root / "main.py").is_file(), config
    assert (Path(config["python_exe"])).is_file(), config
    assert "--port" not in config["server_args"], config
    assert "--enable-manager" in config["server_args"], "launcher must reuse the user's start_comfy_vramfix.bat arguments"
    print(f"[ok] launcher detected ComfyUI root + {len(config['server_args'])} server args (reused from bat)")
    mode, exe = module.find_browser("auto")
    assert mode in ("app", "default"), (mode, exe)
    print(f"[ok] launcher window mode: {mode} ({exe or 'system browser'})")
    return 2


def main() -> int:
    passed = check_standalone_page() + check_launcher()
    print(f"smoke_standalone: {passed} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
