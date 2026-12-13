"""Execution trace: every agent run and tool call is recorded with its duration."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Event:
    agent: str
    kind: str  # "agent" or "tool"
    name: str
    detail: str
    start_ms: int
    duration_ms: int


class Recorder:
    def __init__(self) -> None:
        self._t0 = time.perf_counter()
        self.events: list[Event] = []

    @contextmanager
    def span(self, agent: str, kind: str, name: str, detail: str = "") -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            end = time.perf_counter()
            self.events.append(
                Event(
                    agent, kind, name, detail[:300],
                    int((start - self._t0) * 1000), int((end - start) * 1000),
                )
            )  # fmt: skip

    def as_dicts(self) -> list[dict[str, Any]]:
        return [asdict(e) for e in sorted(self.events, key=lambda e: e.start_ms)]
