"""Semantic search over ingested chunks, returning citable hits."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import psycopg

from pgswarm.db import connect, vector_literal
from pgswarm.llm.base import Embedder


@dataclass(frozen=True)
class Hit:
    source: str
    section: str
    chunk_index: int
    content: str
    distance: float

    @property
    def citation(self) -> str:
        return f"{self.source} > {self.section}"


def search_docs(
    conn: psycopg.Connection[Any], embedder: Embedder, query: str, k: int = 5
) -> list[Hit]:
    vector = vector_literal(embedder.embed(query))
    rows = conn.execute(
        "SELECT d.source, c.section_path, c.chunk_index, c.content, c.embedding <=> %s::vector "
        "FROM chunks c JOIN documents d ON d.id = c.document_id "
        "ORDER BY c.embedding <=> %s::vector LIMIT %s",
        (vector, vector, k),
    ).fetchall()
    return [Hit(r[0], r[1], r[2], r[3], float(r[4])) for r in rows]


def make_search(database_url: str, embedder: Embedder) -> Callable[[str, int], list[Hit]]:
    """Opens a fresh connection per search, so a dropped connection cannot poison a long run."""

    def search(query: str, k: int) -> list[Hit]:
        with connect(database_url) as conn:
            return search_docs(conn, embedder, query, k)

    return search
