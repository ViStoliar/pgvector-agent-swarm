"""Idempotent ingestion: unchanged documents are skipped, changed ones are replaced atomically."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from pgswarm.db import vector_literal
from pgswarm.ingest.chunker import CHUNKER_VERSION, chunk_markdown
from pgswarm.llm.base import Embedder


@dataclass(frozen=True)
class IngestResult:
    source: str
    chunks: int
    skipped: bool


def ingest_markdown(
    conn: psycopg.Connection[Any],
    embedder: Embedder,
    path: Path,
    source: str,
    embed_model: str,
) -> IngestResult:
    text = path.read_text(encoding="utf-8")
    sha = hashlib.sha256(f"chunker-v{CHUNKER_VERSION}\n{text}".encode()).hexdigest()
    row = conn.execute(
        "SELECT sha256, embed_model FROM documents WHERE source = %s", (source,)
    ).fetchone()
    if row == (sha, embed_model):
        return IngestResult(source, 0, skipped=True)

    chunks = chunk_markdown(text)
    # Embed before opening the write transaction so it stays short.
    vectors = [embedder.embed(f"{c.title}\n\n{c.content}") for c in chunks]

    with conn.transaction():
        conn.execute("DELETE FROM documents WHERE source = %s", (source,))
        inserted = conn.execute(
            "INSERT INTO documents (source, sha256, embed_model) VALUES (%s, %s, %s) RETURNING id",
            (source, sha, embed_model),
        ).fetchone()
        assert inserted is not None
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks (document_id, chunk_index, section_path, content, embedding) "
                "VALUES (%s, %s, %s, %s, %s::vector)",
                [
                    (inserted[0], c.index, c.title, c.content, vector_literal(v))
                    for c, v in zip(chunks, vectors, strict=True)
                ],
            )
    return IngestResult(source, len(chunks), skipped=False)
