"""Execution trace: every agent run and tool call is recorded with its duration."""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class Event:
    agent: str
    kind: str  # "agent" or "tool"
    name: str
    detail: str
    start_ms: int
    duration_ms: int


class Recorder:
    def __init__(self, on_event: Callable[[Event], None] | None = None) -> None:
        self._t0 = time.perf_counter()
        self._on_event = on_event  # lets the API persist the trace while the run is in progress
        self.events: list[Event] = []

    @contextmanager
    def span(self, agent: str, kind: str, name: str, detail: str = "") -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            end = time.perf_counter()
            start_ms, duration_ms = int((start - self._t0) * 1000), int((end - start) * 1000)
            event = Event(agent, kind, name, detail[:300], start_ms, duration_ms)
            self.events.append(event)
            if self._on_event:
                try:
                    self._on_event(event)
                except Exception:  # a failing trace sink must not abort the run
                    log.warning("could not persist trace event", exc_info=True)

    def as_dicts(self) -> list[dict[str, Any]]:
        return [asdict(e) for e in sorted(self.events, key=lambda e: e.start_ms)]
