"""Needs a disposable PostgreSQL with pgvector; skipped unless PGSWARM_TEST_DATABASE_URL is set.

PGSWARM_TEST_DATABASE_URL=postgresql://pgswarm:pgswarm@localhost:5433/pgswarm make test
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from pgswarm.db import migrate
from pgswarm.ingest.pipeline import ingest_markdown
from pgswarm.llm import MockLLM
from pgswarm.retrieval import search_docs

URL = os.environ.get("PGSWARM_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(URL is None, reason="PGSWARM_TEST_DATABASE_URL not set")

DOC = "# Title\n\nintro\n\n## A\n\ntext a\n\n## B\n\ntext b\n"


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    assert URL is not None
    connection = psycopg.connect(URL)
    migrate(connection)
    connection.execute("TRUNCATE documents CASCADE")
    connection.commit()
    yield connection
    connection.close()


def test_ingest_is_idempotent_and_search_finds_the_chunk(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    path = tmp_path / "doc.md"
    path.write_text(DOC, encoding="utf-8")
    embedder = MockLLM()

    first = ingest_markdown(conn, embedder, path, "demo", "mock")
    assert (first.chunks, first.skipped) == (3, False)
    assert ingest_markdown(conn, embedder, path, "demo", "mock").skipped

    hit = search_docs(conn, embedder, "A\n\ntext a", k=1)[0]
    assert hit.citation == "demo > A" and hit.distance < 1e-6


def test_sandbox_runs_sql_in_isolation(conn: psycopg.Connection[Any]) -> None:
    from pgswarm.config import Settings
    from pgswarm.sandbox import run_sql

    url = Settings(_env_file=None).sandbox_database_url
    ok = run_sql(
        url, "CREATE TABLE t (v vector(3)); INSERT INTO t VALUES ('[1,2,3]'); SELECT * FROM t"
    )
    assert ok.ok and ok.rows == [["[1,2,3]"]]
    assert run_sql(url, "SELECT * FROM t").ok is False  # rolled back
    assert run_sql(url, "SELECT * FROM public.chunks").ok is False  # no access to app data
