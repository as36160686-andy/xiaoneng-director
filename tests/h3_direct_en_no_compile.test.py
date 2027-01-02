"""Guard: English H3 feed is authored directly at skill time; Chinese stays reference-only."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_no_post_compile_in_engine():
    src = (ROOT / "minimax_h3_timeline_director.py").read_text(encoding="utf-8")
    assert "compile_h3_prompt_en" not in src
    assert "compile-en" not in src
    assert "direct_prompt = prompt if isinstance(prompt, str) else \"\"" in src
    # Labels are localized against the pruned reference timeline (same bins the encoder receives).
    assert "_localize_prompt_references(direct_prompt, reference_timeline)" in src


def test_no_compiler_route_or_module():
    assert not (ROOT / "h3_prompt_compiler.py").exists()
    for path in [ROOT / "js" / "director_storyboard.js", ROOT / "js" / "director_generation.js"]:
        js = path.read_text(encoding="utf-8")
        assert "/xiaoneng-director/h3/compile-en" not in js, path
        assert "ensureEnglishPrompts" not in js, path
    api = (ROOT / "director_edit_api.py").read_text(encoding="utf-8")
    assert "/xiaoneng-director/h3/compile-en" not in api
    assert "qwen4-35b-a3b-abliterated-ud-iq4_xs" not in api


def test_skill_outputs_english_feed_and_chinese_reference():
    skill = ROOT / "skills" / "xiaoneng-duanju"
    build = (skill / "scripts" / "build.py").read_text(encoding="utf-8")
    board = (skill / "scripts" / "build_board.py").read_text(encoding="utf-8")
    validate = (skill / "scripts" / "validate.py").read_text(encoding="utf-8")
    skill_md = (skill / "SKILL.md").read_text(encoding="utf-8")
    js = (ROOT / "js" / "director_storyboard.js").read_text(encoding="utf-8")
    # Skill scripts: English direct-written feed + Chinese comparison reference.
    assert "H3_EN_SECTIONS" in build and "build_h3_en" in build
    assert "06_H3英文投喂.md" in build and "05_H3中文对照.md" in build
    assert "h3_en_prompt" in board and "06 H3 英文投喂" in board and "05 H3 中文对照" in board
    assert 'class="h3-pair"' in board and "pair_card" in board
    assert 'data-t="t6"' not in board
    assert "def check_h3_en" in validate and "06_H3英文投喂.md" in validate
    assert 'version: "1.7.1"' in skill_md and "06_H3英文投喂" in skill_md
    # Director: reads the bilingual board's left English card, never silently falls back to Chinese.
    assert "new6pair" in js and 'card.h3-en' in js and 'source: "pair"' in js
    assert "missingEnglishFeed" in js and "missingChineseFeed" not in js
    assert "removeEnglishFeedTab" not in js  # no longer fabricates or deletes tabs


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"{name}: OK")
