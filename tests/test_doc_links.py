"""Keep interview walkthrough links pinned to the intended code, not stale line numbers."""

import pytest

from scripts.doc_links import LINK, ROOT, refresh


@pytest.mark.parametrize("page", ["demo", "learn", "run"])
def test_walkthrough_links_land_on_current_source(page):
    text = (ROOT / "docs" / (page + ".md")).read_text()
    assert LINK.search(text)
    assert refresh(text) == text, "请运行 python scripts/doc_links.py --write"


def test_fix_only_line_numbers_and_refuse_to_guess(tmp_path):
    folder = tmp_path / "app"
    folder.mkdir()
    path = folder / "sample.py"
    link = "[sample.answer](../app/sample.py#L1) [全文](guide.md)"
    path.write_text("# a comment\n\ndef answer():\n    pass\n")
    assert refresh(link, tmp_path) == link.replace("#L1", "#L3")
    path.write_text("def unrelated(): pass\n")
    with pytest.raises(ValueError, match="定位到 0 行"):
        refresh(link, tmp_path)
    path.write_text("def answer(): pass\n" * 2)
    with pytest.raises(ValueError, match="定位到 2 行"):
        refresh(link, tmp_path)
