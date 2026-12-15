from pgswarm.config import Settings
from pgswarm.llm.base import Embedder, LLMClient, LLMError, LLMResponse, ToolCall
from pgswarm.llm.mock import MockLLM
from pgswarm.llm.ollama import OllamaClient

__all__ = [
    "Embedder",
    "LLMClient",
    "LLMError",
    "LLMResponse",
    "MockLLM",
    "OllamaClient",
    "ToolCall",
    "build_embedder",
    "build_llm",
]


def _build(settings: Settings, think: bool = False) -> MockLLM | OllamaClient:
    if settings.llm_backend == "mock":
        return MockLLM(dim=settings.embed_dim)
    return OllamaClient(
        base_url=settings.ollama_url,
        chat_model=settings.chat_model,
        embed_model=settings.embed_model,
        timeout=settings.llm_timeout,
        think=think,
    )


def build_llm(settings: Settings, think: bool = False) -> LLMClient:
    return _build(settings, think)


def build_embedder(settings: Settings) -> Embedder:
    return _build(settings)
