from pgswarm.config import Settings
from pgswarm.llm.base import LLMClient, LLMError, LLMResponse, ToolCall
from pgswarm.llm.mock import MockLLM
from pgswarm.llm.ollama import OllamaClient

__all__ = [
    "LLMClient",
    "LLMError",
    "LLMResponse",
    "MockLLM",
    "OllamaClient",
    "ToolCall",
    "build_llm",
]


def build_llm(settings: Settings) -> LLMClient:
    if settings.llm_backend == "mock":
        return MockLLM()
    return OllamaClient(
        base_url=settings.ollama_url,
        chat_model=settings.chat_model,
        embed_model=settings.embed_model,
        timeout=settings.llm_timeout,
    )
