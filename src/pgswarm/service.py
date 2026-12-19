"""Background execution of swarm runs, one at a time: a local model serves one request well."""

import threading
from collections.abc import Callable

from pgswarm.events import Recorder
from pgswarm.runs import RunStore
from pgswarm.swarm import SwarmResult

Runner = Callable[[str, bool, Recorder], SwarmResult]


class RunService:
    def __init__(self, store: RunStore, runner: Runner, max_pending: int = 5) -> None:
        self._store = store
        self._runner = runner
        self._max_pending = max_pending
        self._pending = 0
        self._lock = threading.Lock()
        self._slot = threading.Semaphore(1)

    def submit(self, question: str, with_code: bool) -> str | None:
        """Returns the run id, or None when too many runs are already waiting."""
        with self._lock:
            if self._pending >= self._max_pending:
                return None
            self._pending += 1
        run_id = self._store.create(question, with_code)
        threading.Thread(target=self._work, args=(run_id, question, with_code), daemon=True).start()
        return run_id

    def _work(self, run_id: str, question: str, with_code: bool) -> None:
        try:
            with self._slot:
                self._store.set_status(run_id, "running")
                recorder = Recorder(on_event=lambda event: self._store.add_event(run_id, event))
                result = self._runner(question, with_code, recorder)
                self._store.finish(run_id, result.report)
        except Exception as error:
            self._store.set_status(run_id, "failed", f"{type(error).__name__}: {error}")
        finally:
            with self._lock:
                self._pending -= 1
