"""Deterministic backend for tests and for running the app without a model."""

from collections.abc import Sequence
from typing import Any

from pgswarm.llm.base import LLMError, LLMResponse


class MockLLM:
    """Replays a scripted list of responses; without a script it returns a canned answer."""

    def __init__(self, script: Sequence[LLMResponse] | None = None) -> None:
        self._script = list(script) if script is not None else None
        self.calls: list[list[dict[str, Any]]] = []

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
    ) -> LLMResponse:
        self.calls.append(list(messages))
        if self._script is None:
            return LLMResponse(content="[mock] canned answer")
        if not self._script:
            raise LLMError("MockLLM script exhausted")
        return self._script.pop(0)
