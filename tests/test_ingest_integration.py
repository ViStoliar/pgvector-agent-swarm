"""Needs a disposable PostgreSQL with pgvector; skipped unless PGSWARM_TEST_DATABASE_URL is set.

These tests TRUNCATE tables, so the database name must end in "_test". Use `make test-integration`.
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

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
    dbname = str(conninfo_to_dict(URL).get("dbname", ""))
    if not dbname.endswith("_test"):
        pytest.fail(f"Refusing to TRUNCATE non-test database {dbname!r}: name must end in _test")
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
    from pgswarm.sandbox import run_sql

    assert URL is not None
    url = URL.replace("pgswarm:pgswarm@", "pgswarm_sandbox:pgswarm_sandbox@")
    ok = run_sql(
        url, "CREATE TABLE t (v vector(3)); INSERT INTO t VALUES ('[1,2,3]'); SELECT * FROM t"
    )
    assert ok.ok and ok.rows == [["[1,2,3]"]]
    assert run_sql(url, "SELECT * FROM t").ok is False  # rolled back
    assert run_sql(url, "SELECT * FROM public.chunks").ok is False  # no access to app data


def test_pg_run_store_roundtrip(conn: psycopg.Connection[Any]) -> None:
    from pgswarm.events import Event
    from pgswarm.runs import PgRunStore

    assert URL is not None
    store = PgRunStore(URL)
    run_id = store.create("What is m?", True)
    store.set_status(run_id, "running")
    store.add_event(run_id, Event("researcher", "tool", "search_docs", "q", 5, 12))
    store.finish(run_id, "# report")
    run = store.get(run_id)
    assert run is not None and run["status"] == "done" and run["report"] == "# report"
    assert run["events"][0]["name"] == "search_docs"
    stuck = store.create("stuck", False)
    assert store.recover_interrupted() >= 1
    recovered = store.get(stuck)
    assert recovered is not None and recovered["status"] == "failed"
    assert any(r["id"] == run_id for r in store.recent(50))


def test_pg_run_store_delete_and_clear(conn: psycopg.Connection[Any]) -> None:
    from pgswarm.runs import PgRunStore

    assert URL is not None
    store = PgRunStore(URL)
    done, active = store.create("done run", False), store.create("active run", False)
    store.finish(done, "# report")
    store.set_status(active, "running")
    assert store.delete(active) is False  # active runs are kept
    assert store.delete(done) is True and store.get(done) is None
    finished = store.create("another", False)
    store.finish(finished, "# report")
    assert store.clear() >= 1 and store.get(active) is not None
