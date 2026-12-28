"""Static localization smoke checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_NODES = {
    "MiniMaxH3TimelineDirector", "MiniMaxH3TimelinePlanner",
    "MiniMaxH3TimelineEncoder", "MiniMaxH3LoraLoader",
    "MiniMaxH3AddLatentGuide", "MiniMaxH3VisualDifferenceMetrics",
    "MiniMaxH3FiniteSegmentExpansion", "MiniMaxH3FiniteSegmentSampler",
    "MiniMaxH3FiniteLatentContinuation", "MiniMaxH3FiniteSegmentFinalize",
    "MiniMaxH3FiniteAudioTrimTail", "MiniMaxH3FiniteOutputTrim",
    "MiniMaxH3FiniteLoopInitialize", "MiniMaxH3FiniteLoopSegment",
    "MiniMaxH3FiniteLoopPrepare", "MiniMaxH3FiniteLoopAccumulate",
    "MiniMaxH3FiniteLoopOutput",
}


def load(language: str, filename: str) -> dict:
    return json.loads((ROOT / "locales" / language / filename).read_text(encoding="utf-8"))


def main() -> None:
    en_main, zh_main = load("en", "main.json"), load("zh", "main.json")
    en_nodes, zh_nodes = load("en", "nodeDefs.json"), load("zh", "nodeDefs.json")
    en_timeline = en_main["MiniMaxH3TimelineDirector"]["timeline"]
    zh_timeline = zh_main["MiniMaxH3TimelineDirector"]["timeline"]
    assert set(en_timeline) == set(zh_timeline)
    assert set(en_nodes) == EXPECTED_NODES == set(zh_nodes)

    javascript = (ROOT / "js/minimax_h3_timeline_director.js").read_text(encoding="utf-8")
    used_keys = set(re.findall(r'\btr\("([A-Za-z0-9_]+)"', javascript))
    missing = used_keys - set(en_timeline)
    assert not missing, f"Timeline translation keys are missing: {sorted(missing)}"
    assert 'widgetHost.style.setProperty("width", `${hostWidth}px`, "important")' in javascript
    assert 'widgetHost.style.setProperty("min-width", `${hostWidth}px`, "important")' in javascript

    # Chinese UI labels are authoritative in locales/zh; backend console logs
    # and progress messages deliberately stay in Chinese for the shop floor.
    assert zh_timeline["guideFrames"] == "引导帧数"
    assert zh_timeline["guideApplyAll"] == "开启全局引导"
    assert zh_timeline["guideDisableAll"] == "关闭全局引导"
    assert zh_timeline["insertBeforeSegment"] == "＋ 在选中段前插入"
    assert 'data-action="insertSegmentBefore"' in javascript
    assert "this.insertSegment({before: this.activeSegment||0})" in javascript

    # Material Planner is now labelled "MiniMax H3 Director" in both locales
    # and in the frontend fallback; the legacy Director node keeps its own name.
    assert zh_timeline["brandPlanner"] == "MiniMax H3 导演台"
    assert en_timeline["brandPlanner"] == "MiniMax H3 Director"

    # Generation-stage progress panel labels must exist in both locales.
    assert zh_timeline["genStageTitle"] == "生成阶段进度"
    assert en_timeline["genStageTitle"] == "Generation progress"
    for key in ("stageModelLoad", "stageLowSample", "stageHighSample", "stageVaeDecode", "stageDone"):
        assert key in en_timeline and key in zh_timeline, f"stage label missing: {key}"
    assert zh_nodes["MiniMaxH3TimelinePlanner"]["display_name"] == "MiniMax H3 导演台"
    assert en_nodes["MiniMaxH3TimelinePlanner"]["display_name"] == "MiniMax H3 Director"

    # Refresh Page button (formerly New Project): placed before +Video, clears the video page state.
    assert zh_timeline["newProject"] == "⟳ 刷新页面"
    assert en_timeline["newProject"] == "⟳ Refresh Page"
    assert 'data-action="newProject"' in javascript
    assert 'data-action="newProject"' in javascript.split('data-action="video"')[0], \
        "New Project button must appear before the +Video button"
    assert "this.newProject()" in javascript
    assert "async newProject()" in javascript
    assert "normalizeState(emptyState())" in javascript
    assert 'brandPlanner: "MiniMax H3 Director"' in javascript

    # Engine selector: "Engine" is pinned to Chinese "引擎" regardless of UI language.
    for key in ("engineForce", "engineForceAuto", "engineForceTela", "engineForceComfyUI", "engineForceHint"):
        assert key in en_timeline and key in zh_timeline, f"engine label missing: {key}"
    assert en_timeline["engineForce"] == "Engine"
    assert zh_timeline["engineForce"] == "引擎"
    assert zh_timeline["engineForceAuto"] == "自动"
    assert 'const TIMELINE_ENGINE_ZH = {' in javascript
    assert 'engineForce: "引擎"' in javascript
    assert '...TIMELINE_PINNED_ZH' in javascript

    # Segment block label keeps only the drag-to-reorder hint; the redundant
    # "drag edges to resize" hint was removed from all three dictionaries.
    assert zh_timeline["segmentBodyDrag"] == "第{index}段 · 拖动块身排序"
    assert en_timeline["segmentBodyDrag"] == "Segment {index} · drag body to reorder"
    assert "drag edges to resize" not in javascript
    assert "拖动两端调时长" not in (ROOT / "locales/zh/main.json").read_text(encoding="utf-8")
    print("localization smoke test: PASS")


if __name__ == "__main__":
    main()
