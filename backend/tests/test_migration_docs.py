from pathlib import Path


def test_p23d2_readme_lists_reserved_range():
    text = Path(__file__).parents[1].joinpath("migrations", "README.md").read_text().lower()
    assert "004" in text and "009" in text
    assert "013" in text and "014" in text
