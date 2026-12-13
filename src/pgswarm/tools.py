"""Agent tools, plus the registry that gives every cited chunk a stable id (S1, S2...)."""

from collections.abc import Callable
from typing import Any

from pgswarm.retrieval import Hit
from pgswarm.sandbox import SandboxResult

SearchFn = Callable[[str, int], list[Hit]]
SandboxFn = Callable[[str], SandboxResult]

SEARCH_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "search_docs",
        "description": "Semantic search over the pgvector docs. Returns excerpts with ids.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query, preferably English."},
                "max_results": {"type": "integer", "description": "1-8, default 5."},
            },
            "required": ["query"],
        },
    },
}

SQL_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "run_sql",
        "description": (
            "Run a PostgreSQL script (pgvector installed) in a sandbox schema. "
            "Everything is rolled back afterwards, so include CREATE/INSERT in the same script."
        ),
        "parameters": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "SQL script to execute."}},
            "required": ["sql"],
        },
    },
}


class SourceBook:
    def __init__(self) -> None:
        self._ids: dict[tuple[str, int], str] = {}
        self._hits: dict[str, Hit] = {}

    def add(self, hit: Hit) -> str:
        key = (hit.source, hit.chunk_index)
        if key not in self._ids:
            self._ids[key] = f"S{len(self._ids) + 1}"
            self._hits[self._ids[key]] = hit
        return self._ids[key]

    def get(self, source_id: str) -> Hit | None:
        return self._hits.get(source_id)

    def items(self) -> list[tuple[str, Hit]]:
        return list(self._hits.items())

    def excerpts(self, limit: int = 4000) -> str:
        text = "\n\n".join(f"[{sid}] {h.citation}\n{h.content}" for sid, h in self._hits.items())
        return text[:limit]


class ToolBox:
    def __init__(self, search: SearchFn, sandbox: SandboxFn, book: SourceBook) -> None:
        self._search = search
        self._sandbox = sandbox
        self.book = book

    def run(self, name: str, args: dict[str, Any]) -> str:
        if name == "search_docs":
            query = str(args.get("query", "")).strip()
            if not query:
                raise ValueError("query is required")
            k = max(1, min(int(args.get("max_results", 5)), 8))
            hits = self._search(query, k)
            if not hits:
                return "No results."
            return "\n\n".join(
                f"[{self.book.add(h)}] {h.citation}\n{h.content[:1500]}" for h in hits
            )
        if name == "run_sql":
            sql = str(args.get("sql", "")).strip()
            if not sql:
                raise ValueError("sql is required")
            return self._sandbox(sql[:8000]).render()
        raise ValueError(f"Unknown tool: {name}")
