import re
from pathlib import Path

from pgswarm.evaluation import contains_all
from pgswarm.ingest.chunker import chunk_markdown

TEXT = (Path(__file__).parents[1] / "data/demo/lighthouse.md").read_text(encoding="utf-8")


def test_demo_text_has_ten_sentences_in_two_sections() -> None:
    body = "\n".join(line for line in TEXT.splitlines() if not line.startswith("#"))
    assert len(re.findall(r"[.!?](?:\s|$)", body)) == 10
    assert [c.section_path for c in chunk_markdown(TEXT)] == [("History",), ("Visiting",)]


def test_demo_text_contains_the_facts_used_in_the_demo_questions() -> None:
    facts = [
        "1892", "32 meters", "148 steps", "Anna Holt", "28 kilometers",
        "April to October", "6 euros", "first Saturday of June",
    ]  # fmt: skip
    assert contains_all(TEXT, facts)
