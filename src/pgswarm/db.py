"""Database helpers: connection, a minimal SQL migration runner and vector formatting."""

from importlib import resources
from typing import Any

import psycopg


def connect(url: str) -> psycopg.Connection[Any]:
    return psycopg.connect(url)


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"


def migrate(conn: psycopg.Connection[Any]) -> list[str]:
    """Apply pending migrations/*.sql in filename order; returns the names applied."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    applied = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
    files = sorted(
        (f for f in resources.files("pgswarm.migrations").iterdir() if f.name.endswith(".sql")),
        key=lambda f: f.name,
    )
    done: list[str] = []
    for file in files:
        if file.name in applied:
            continue
        conn.execute(file.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.name,))
        done.append(file.name)
    conn.commit()
    return done
