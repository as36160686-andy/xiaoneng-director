"""Guard: H3 prompt is authored directly in English at skill time; no post-compile."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_no_post_compile_in_engine():
    src = (ROOT / "minimax_h3_timeline_director.py").read_text(encoding="utf-8")
    assert "compile_h3_prompt_en" not in src
    assert "compile-en" not in src
    assert "direct_prompt = prompt if isinstance(prompt, str) else \"\"" in src
    assert "_localize_prompt_references(direct_prompt, timeline)" in src


def test_no_compiler_route_or_module():
    assert not (ROOT / "h3_prompt_compiler.py").exists()
    for path in [ROOT / "js" / "director_storyboard.js", ROOT / "js" / "director_generation.js"]:
        js = path.read_text(encoding="utf-8")
        assert "/xiaoneng-director/h3/compile-en" not in js, path
        assert "ensureEnglishPrompts" not in js, path


def test_skill_authors_english_directly():
    skill = ROOT / "skills" / "xiaoneng-duanju"
    build = (skill / "scripts" / "build.py").read_text(encoding="utf-8")
    board = (skill / "scripts" / "build_board.py").read_text(encoding="utf-8")
    validate = (skill / "scripts" / "validate.py").read_text(encoding="utf-8")
    assert "H3_EN_SECTIONS" in build and "H3_EN missing for" in build
    assert "english_feed_scaffold" not in build
    assert "h3_en_prompt" in board
    assert "def check_h3_en" in validate
    assert "H3_EN = {}" in (skill / "assets" / "project_template" / "data.py").read_text(encoding="utf-8")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"{name}: OK")
