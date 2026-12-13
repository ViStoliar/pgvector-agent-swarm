"""Run LLM-written SQL as a low-privilege role; everything is rolled back afterwards."""

from dataclasses import dataclass

import psycopg


@dataclass(frozen=True)
class SandboxResult:
    ok: bool
    columns: list[str]
    rows: list[list[str]]
    error: str | None = None

    def render(self) -> str:
        if not self.ok:
            return f"ERROR: {self.error}"
        if not self.columns:
            return "OK (no result set)"
        lines = [" | ".join(self.columns)] + [" | ".join(row) for row in self.rows]
        return "\n".join(lines)


def run_sql(url: str, sql: str, max_rows: int = 20) -> SandboxResult:
    """Connects as the sandbox role (own login, so SET ROLE tricks cannot escalate)."""
    columns: list[str] = []
    rows: list[list[str]] = []
    try:
        with psycopg.connect(url, autocommit=True, connect_timeout=5) as conn:
            with conn.transaction(force_rollback=True):
                cur = conn.execute(sql)
                while True:
                    if cur.description:
                        columns = [c.name for c in cur.description]
                        rows = [[str(v)[:200] for v in r] for r in cur.fetchmany(max_rows)]
                    if not cur.nextset():
                        break
    except psycopg.Error as error:
        return SandboxResult(False, [], [], str(error).strip())
    return SandboxResult(True, columns, rows)
