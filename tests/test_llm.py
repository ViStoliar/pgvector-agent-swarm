import json

import httpx
import pytest

from pgswarm.config import Settings
from pgswarm.llm import LLMError, LLMResponse, MockLLM, OllamaClient, ToolCall, build_llm


def _client(handler: httpx.MockTransport) -> OllamaClient:
    return OllamaClient("http://ollama.test", "qwen3:latest", "nomic-embed-text", transport=handler)


def test_chat_parses_tool_calls() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["think"] is False and body["stream"] is False
        message = {
            "content": "",
            "tool_calls": [
                {"function": {"name": "search_docs", "arguments": {"query": "hnsw m"}}},
                {"function": {"name": "search_docs", "arguments": '{"query": "ivfflat"}'}},
            ],
        }
        return httpx.Response(200, json={"message": message})

    response = _client(httpx.MockTransport(handler)).chat([{"role": "user", "content": "hi"}])
    assert response.tool_calls == (
        ToolCall("search_docs", {"query": "hnsw m"}),
        ToolCall("search_docs", {"query": "ivfflat"}),
    )


def test_embed_returns_floats() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"embeddings": [[1, 2.5]]}))
    assert _client(transport).embed("text") == [1.0, 2.5]


def test_http_error_becomes_llm_error() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(500))
    with pytest.raises(LLMError):
        _client(transport).chat([{"role": "user", "content": "hi"}])


def test_mock_script_and_exhaustion() -> None:
    llm = MockLLM([LLMResponse(content="one")])
    assert llm.chat([]).content == "one"
    with pytest.raises(LLMError):
        llm.chat([])


def test_factory_selects_backend() -> None:
    assert isinstance(build_llm(Settings(_env_file=None, llm_backend="mock")), MockLLM)
    assert isinstance(build_llm(Settings(_env_file=None)), OllamaClient)


def test_think_flag_is_forwarded_to_ollama() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["think"] is True
        return httpx.Response(200, json={"message": {"content": "ok"}})

    client = OllamaClient(
        "http://ollama.test", "m", "e", think=True, transport=httpx.MockTransport(handler)
    )
    assert client.chat([{"role": "user", "content": "hi"}]).content == "ok"


def test_json_schema_is_sent_as_ollama_format() -> None:
    schema = {"type": "object", "properties": {"verdict": {"type": "string"}}}

    def handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["format"] == schema
        return httpx.Response(200, json={"message": {"content": "{}"}})

    client = OllamaClient("http://ollama.test", "m", "e", transport=httpx.MockTransport(handler))
    assert client.chat([{"role": "user", "content": "hi"}], json_schema=schema).content == "{}"
