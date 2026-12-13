from pgswarm.ingest.chunker import chunk_markdown

DOC = (
    "# Title\n\nintro\n\n## A\n\ntext a\n\n### A1\n\n```sql\n# not a heading\nSELECT 1;\n```\n\n"
    "## B\n\ntext b\n"
)


def test_section_paths_follow_heading_hierarchy() -> None:
    paths = [c.section_path for c in chunk_markdown(DOC)]
    assert paths == [("Title",), ("Title", "A"), ("Title", "A", "A1"), ("Title", "B")]


def test_hash_inside_code_fence_is_not_a_heading() -> None:
    chunk = chunk_markdown(DOC)[2]
    assert "# not a heading" in chunk.content and chunk.title == "Title > A > A1"


def test_long_sections_are_split_on_paragraph_boundaries() -> None:
    body = "\n\n".join(f"paragraph {i} " + "x" * 100 for i in range(10))
    chunks = chunk_markdown("# T\n\n" + body, max_chars=300)
    assert len(chunks) > 1 and all(len(c.content) <= 300 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_code_block_is_never_split() -> None:
    code = "```sql\n" + "\n".join(f"SELECT {i};" for i in range(50)) + "\n```"
    chunks = chunk_markdown(f"# T\n\n{code}", max_chars=100)
    assert len(chunks) == 1 and chunks[0].content == code
