"""Deterministic backend for tests and for running the app without a model."""

import hashlib
import math
import random
from collections.abc import Sequence
from typing import Any

from pgswarm.llm.base import LLMError, LLMResponse


class MockLLM:
    """Replays scripted chat responses; embeddings are deterministic, hash-derived unit vectors."""

    def __init__(self, script: Sequence[LLMResponse] | None = None, dim: int = 768) -> None:
        self._script = list(script) if script is not None else None
        self._dim = dim
        self.calls: list[list[dict[str, Any]]] = []
        self.schemas: list[dict[str, Any] | None] = []

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        self.schemas.append(json_schema)
        if self._script is None:
            return LLMResponse(content="[mock] canned answer")
        if not self._script:
            raise LLMError("MockLLM script exhausted")
        return self._script.pop(0)

    def embed(self, text: str) -> list[float]:
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
        rng = random.Random(seed)
        vector = [rng.uniform(-1, 1) for _ in range(self._dim)]
        norm = math.sqrt(sum(x * x for x in vector))
        return [x / norm for x in vector]
