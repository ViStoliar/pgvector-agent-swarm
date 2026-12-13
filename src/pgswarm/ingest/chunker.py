"""Heading-aware markdown chunking: every chunk knows its section path, for citations."""

import re
from dataclasses import dataclass

CHUNKER_VERSION = 2  # bump when chunking changes; forces re-ingestion
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(frozen=True)
class Chunk:
    index: int
    section_path: tuple[str, ...]
    content: str

    @property
    def title(self) -> str:
        return " > ".join(self.section_path)


def _is_fence(line: str) -> bool:
    return line.lstrip().startswith("```")


def _blocks(body: str) -> list[str]:
    """Split on blank lines, never inside a fenced code block."""
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False
    for line in body.splitlines():
        if _is_fence(line):
            in_fence = not in_fence
        if not line.strip() and not in_fence:
            if current:
                blocks.append("\n".join(current))
                current = []
        else:
            current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _pack(body: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for block in _blocks(body):
        if current and len(current) + 2 + len(block) > max_chars:
            pieces.append(current)
            current = block
        else:
            current = f"{current}\n\n{block}" if current else block
    if current:
        pieces.append(current)
    return pieces


def chunk_markdown(text: str, max_chars: int = 1800) -> list[Chunk]:
    sections: list[tuple[tuple[str, ...], list[str]]] = []
    stack: list[tuple[int, str]] = []
    path: tuple[str, ...] = ()
    lines: list[str] = []
    in_fence = False
    h1_count = 0
    for line in text.splitlines():
        if _is_fence(line):
            in_fence = not in_fence
        match = None if in_fence else _HEADING.match(line)
        if match:
            sections.append((path, lines))
            level = len(match.group(1))
            h1_count += level == 1
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, match.group(2)))
            path = tuple(title for _, title in stack)
            lines = []
        else:
            lines.append(line)
    sections.append((path, lines))

    chunks: list[Chunk] = []
    drop_root = h1_count == 1  # a lone document title adds nothing to citations
    for section_path, section_lines in sections:
        if drop_root and len(section_path) > 1:
            section_path = section_path[1:]
        body = "\n".join(section_lines).strip()
        for piece in _pack(body, max_chars) if body else []:
            chunks.append(Chunk(len(chunks), section_path, piece))
    return chunks
