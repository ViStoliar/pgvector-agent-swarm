"""Ollama backend (local models only)."""

import json
from typing import Any

import httpx

from pgswarm.llm.base import LLMError, LLMResponse, ToolCall


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        chat_model: str,
        embed_model: str,
        timeout: float = 300.0,
        think: bool = False,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)
        self._chat_model = chat_model
        self._embed_model = embed_model
        self._think = think

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._http.post(path, json=body)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise LLMError(f"Ollama request to {path} failed: {error}") from error
        if not isinstance(data, dict):
            raise LLMError(f"Unexpected response from {path}")
        return data

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self._chat_model,
            "messages": messages,
            "stream": False,
            "think": self._think,
        }
        if tools:
            body["tools"] = tools
        if json_schema:
            body["format"] = json_schema  # structured output: the reply must match the schema
        message = self._post("/api/chat", body).get("message")
        if not isinstance(message, dict):
            raise LLMError("Ollama response has no 'message'")
        calls = tuple(
            ToolCall(call["function"]["name"], _parse_arguments(call["function"].get("arguments")))
            for call in message.get("tool_calls") or []
        )
        return LLMResponse(content=(message.get("content") or "").strip(), tool_calls=calls)

    def embed(self, text: str) -> list[float]:
        data = self._post("/api/embed", {"model": self._embed_model, "input": text})
        try:
            return [float(x) for x in data["embeddings"][0]]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise LLMError("Ollama response has no usable embedding") from error
