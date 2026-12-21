"""Regression guard: the removed preset/Omni interfaces must stay gone."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = (
    "MiniMaxH3PresetLoader",
    "MiniMaxH3PresetExporter",
    "MiniMaxH3OmniPromptBridge",
    "minimax_h3_timeline_preset_applied",
    "import_preset",
    "Omni Media Bundle",
)
SOURCES = [
    ROOT / "__init__.py",
    ROOT / "minimax_h3_timeline_director.py",
    ROOT / "minimax_h3_finite_segments.py",
    ROOT / "timeline_pack.py",
    *sorted((ROOT / "js").glob("*.js")),
    *sorted((ROOT / "js").glob("*.mjs")),
    *sorted((ROOT / "locales").glob("*/main.json")),
    *sorted((ROOT / "locales").glob("*/nodeDefs.json")),
    *sorted((ROOT / "example_workflows").glob("*.json")),
]


def main() -> None:
    hits: list[str] = []
    for path in SOURCES:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if token in text:
                hits.append(f"{path.relative_to(ROOT)}: {token}")
    assert not hits, f"Removed preset/Omni interfaces reappeared: {hits}"
    assert not (ROOT / "preset_nodes.py").exists(), "preset_nodes.py must stay removed"
    api = (ROOT / "minimax_h3_timeline_director.py").read_text(encoding="utf-8")
    assert not re.search(r"minimax_h3_timeline/presets", api)
    print("preset/Omni removal guard: PASS")


if __name__ == "__main__":
    main()
