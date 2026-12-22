"""One-shot surgery: replace XB_VRAM_Cleanup(82) and PlaySound|pysssss(88)
with the director-builtin MiniMaxH3VRAMCleanup / MiniMaxH3PlaySound nodes.

The two nodes are terminal sinks hanging off XB_SaveVideo's output.  Their
topology (links 113/126), position, size and user title are preserved; only
the node type, input/output widget structure and properties change.  Node 86
(MarkdownNote) is left untouched per the user's ruling.

Run from the ComfyUI root:
    PYTHONPATH=. ./.venv/Scripts/python.exe \
        custom_nodes/xiaoneng-director/tests/surgery_absorb_utility_nodes.py
"""

from __future__ import annotations

import json
from pathlib import Path

# Director plugin identity (matches node 11's properties).
AUX_ID = "as36160686-andy/xiaoneng-director"


def _director_properties(node_id: int, title: str | None) -> dict:
    props = {
        "Node name for S&R": None,  # filled per-node below
        "aux_id": AUX_ID,
    }
    return props


def surgery(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in data["nodes"]}

    # ---- Node 82: XB_VRAM_Cleanup -> MiniMaxH3VRAMCleanup ----------------
    n82 = nodes[82]
    assert n82["type"] == "XB_VRAM_Cleanup", f"node 82 type drift: {n82['type']}"
    n82["type"] = "MiniMaxH3VRAMCleanup"
    n82["properties"] = {
        "Node name for S&R": "MiniMaxH3VRAMCleanup",
        "aux_id": AUX_ID,
    }
    # inputs: clean_ram / clean_vram (widget) + any_input (optional socket)
    n82["inputs"] = [
        {
            "localized_name": "clean_ram",
            "name": "clean_ram",
            "type": "BOOLEAN",
            "widget": {"name": "clean_ram"},
            "link": None,
        },
        {
            "localized_name": "clean_vram",
            "name": "clean_vram",
            "type": "BOOLEAN",
            "widget": {"name": "clean_vram"},
            "link": None,
        },
        {
            "localized_name": "any_input",
            "name": "any_input",
            "shape": 7,
            "type": "*",
            "link": 113,
        },
    ]
    n82["outputs"] = [
        {"localized_name": "any_output", "name": "any_output", "type": "*", "links": []},
        {"localized_name": "free_before_mb", "name": "free_before_mb", "type": "INT", "links": []},
        {"localized_name": "free_after_mb", "name": "free_after_mb", "type": "INT", "links": []},
    ]
    n82["widgets_values"] = [True, True]
    n82["widgets_values_named"] = {"clean_ram": True, "clean_vram": True}

    # ---- Node 88: PlaySound|pysssss -> MiniMaxH3PlaySound ----------------
    n88 = nodes[88]
    assert n88["type"] == "PlaySound|pysssss", f"node 88 type drift: {n88['type']}"
    n88["type"] = "MiniMaxH3PlaySound"
    n88["properties"] = {
        "Node name for S&R": "MiniMaxH3PlaySound",
        "aux_id": AUX_ID,
    }
    # inputs: any (socket) + mode/volume/file (widget)
    n88["inputs"] = [
        {"localized_name": "any", "name": "any", "type": "*", "link": 126},
        {
            "localized_name": "mode",
            "name": "mode",
            "type": "COMBO",
            "widget": {"name": "mode"},
            "link": None,
        },
        {
            "localized_name": "volume",
            "name": "volume",
            "type": "FLOAT",
            "widget": {"name": "volume"},
            "link": None,
        },
        {
            "localized_name": "file",
            "name": "file",
            "type": "STRING",
            "widget": {"name": "file"},
            "link": None,
        },
    ]
    n88["outputs"] = [
        {"localized_name": "*", "name": "*", "shape": 6, "type": "*", "links": []},
    ]
    # Preserve the user's chosen title ("提示音📢") and widget values.
    n88["widgets_values"] = ["always", 1, "notify.mp3"]
    n88["widgets_values_named"] = {"mode": "always", "volume": 1, "file": "notify.mp3"}

    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"surgeored: {path}")


def main() -> None:
    plugin_root = Path(__file__).resolve().parents[1]  # custom_nodes/xiaoneng-director
    comfy_root = plugin_root.parents[1]  # <ComfyUI root>
    targets = [
        plugin_root / "example_workflows" / "0.MiniMax H3导演台.json",
        comfy_root / "user" / "default" / "workflows" / "0.MiniMax H3导演台.json",
    ]
    for target in targets:
        if not target.exists():
            print(f"SKIP (missing): {target}")
            continue
        surgery(target)


if __name__ == "__main__":
    main()