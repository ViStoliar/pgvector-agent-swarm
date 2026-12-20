"""Run persistence: PostgreSQL in production, an in-memory store for tests."""

import threading
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Protocol

from pgswarm.db import connect
from pgswarm.events import Event


class RunStore(Protocol):
    def create(self, question: str, with_code: bool) -> str: ...
    def set_status(self, run_id: str, status: str, error: str | None = None) -> None: ...
    def add_event(self, run_id: str, event: Event) -> None: ...
    def finish(self, run_id: str, report: str) -> None: ...
    def get(self, run_id: str) -> dict[str, Any] | None: ...
    def recent(self, limit: int = 10) -> list[dict[str, Any]]: ...
    def recover_interrupted(self) -> int: ...
    def delete(self, run_id: str) -> bool: ...
    def clear(self) -> int: ...


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class MemoryRunStore:
    def __init__(self) -> None:
        self._runs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, question: str, with_code: bool) -> str:
        run_id = new_id()
        with self._lock:
            self._runs[run_id] = {
                "id": run_id, "question": question, "with_code": with_code, "status": "queued",
                "report": None, "error": None, "events": [],
                "created_at": datetime.now(UTC).isoformat(),
            }  # fmt: skip
        return run_id

    def set_status(self, run_id: str, status: str, error: str | None = None) -> None:
        with self._lock:
            self._runs[run_id].update(status=status, error=error)

    def add_event(self, run_id: str, event: Event) -> None:
        with self._lock:
            self._runs[run_id]["events"].append(asdict(event))

    def finish(self, run_id: str, report: str) -> None:
        with self._lock:
            self._runs[run_id].update(status="done", report=report)

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is None:
                return None
            return {**run, "events": sorted(run["events"], key=lambda e: e["start_ms"])}

    def recent(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            runs = sorted(self._runs.values(), key=lambda r: r["created_at"], reverse=True)
            keys = ("id", "question", "status", "created_at")
            return [{k: r[k] for k in keys} for r in runs[:limit]]

    def recover_interrupted(self) -> int:
        with self._lock:
            stuck = [r for r in self._runs.values() if r["status"] in ("queued", "running")]
            for run in stuck:
                run.update(status="failed", error="interrupted by restart")
            return len(stuck)

    def delete(self, run_id: str) -> bool:
        """Deletes a finished run; queued or running ones are kept."""
        with self._lock:
            run = self._runs.get(run_id)
            if run is None or run["status"] in ("queued", "running"):
                return False
            del self._runs[run_id]
            return True

    def clear(self) -> int:
        with self._lock:
            finished = [k for k, r in self._runs.items() if r["status"] in ("done", "failed")]
            for key in finished:
                del self._runs[key]
            return len(finished)


class PgRunStore:
    def __init__(self, database_url: str) -> None:
        self._url = database_url

    def create(self, question: str, with_code: bool) -> str:
        run_id = new_id()
        with connect(self._url) as conn:
            conn.execute(
                "INSERT INTO runs (id, question, with_code) VALUES (%s, %s, %s)",
                (run_id, question, with_code),
            )
        return run_id

    def set_status(self, run_id: str, status: str, error: str | None = None) -> None:
        with connect(self._url) as conn:
            conn.execute(
                "UPDATE runs SET status = %s, error = %s WHERE id = %s", (status, error, run_id)
            )

    def add_event(self, run_id: str, event: Event) -> None:
        with connect(self._url) as conn:
            conn.execute(
                "INSERT INTO run_events (run_id, agent, kind, name, detail, start_ms, duration_ms) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (run_id, event.agent, event.kind, event.name, event.detail,
                 event.start_ms, event.duration_ms),
            )  # fmt: skip

    def finish(self, run_id: str, report: str) -> None:
        with connect(self._url) as conn:
            conn.execute(
                "UPDATE runs SET status = 'done', report = %s, finished_at = now() WHERE id = %s",
                (report, run_id),
            )

    def get(self, run_id: str) -> dict[str, Any] | None:
        with connect(self._url) as conn:
            row = conn.execute(
                "SELECT id, question, with_code, status, report, error, created_at "
                "FROM runs WHERE id = %s",
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            events = conn.execute(
                "SELECT agent, kind, name, detail, start_ms, duration_ms "
                "FROM run_events WHERE run_id = %s ORDER BY start_ms, id",
                (run_id,),
            ).fetchall()
        keys = ("agent", "kind", "name", "detail", "start_ms", "duration_ms")
        return {
            "id": row[0], "question": row[1], "with_code": row[2], "status": row[3],
            "report": row[4], "error": row[5], "created_at": row[6].isoformat(),
            "events": [dict(zip(keys, e, strict=True)) for e in events],
        }  # fmt: skip

    def recent(self, limit: int = 10) -> list[dict[str, Any]]:
        with connect(self._url) as conn:
            rows = conn.execute(
                "SELECT id, question, status, created_at FROM runs "
                "ORDER BY created_at DESC LIMIT %s",
                (limit,),
            ).fetchall()
        return [
            {"id": r[0], "question": r[1], "status": r[2], "created_at": r[3].isoformat()}
            for r in rows
        ]

    def recover_interrupted(self) -> int:
        with connect(self._url) as conn:
            cur = conn.execute(
                "UPDATE runs SET status = 'failed', error = 'interrupted by restart' "
                "WHERE status IN ('queued', 'running')"
            )
            return cur.rowcount

    def delete(self, run_id: str) -> bool:
        with connect(self._url) as conn:
            cur = conn.execute(
                "DELETE FROM runs WHERE id = %s AND status IN ('done', 'failed')", (run_id,)
            )
            return cur.rowcount > 0

    def clear(self) -> int:
        with connect(self._url) as conn:
            return conn.execute("DELETE FROM runs WHERE status IN ('done', 'failed')").rowcount
