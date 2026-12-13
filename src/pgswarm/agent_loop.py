"""Generic tool-calling loop shared by the agents."""

import json
from collections.abc import Callable
from typing import Any

from pgswarm.events import Recorder
from pgswarm.llm.base import LLMClient

Execute = Callable[[str, dict[str, Any]], str]


def run_tool_loop(
    llm: LLMClient,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    execute: Execute,
    recorder: Recorder,
    agent: str,
    max_steps: int,
) -> str:
    """Returns the model's final text. At the step limit the model is forced to answer."""
    seen: set[str] = set()
    for _ in range(max_steps):
        response = llm.chat(messages, tools)
        if not response.tool_calls:
            return response.content
        messages.append(
            {
                "role": "assistant",
                "content": response.content,
                "tool_calls": [
                    {"function": {"name": c.name, "arguments": c.arguments}}
                    for c in response.tool_calls
                ],
            }
        )
        for call in response.tool_calls:
            key = f"{call.name}:{json.dumps(call.arguments, sort_keys=True, default=str)}"
            if key in seen:
                result = "Duplicate call. Change the arguments or give your final answer."
            else:
                seen.add(key)
                with recorder.span(agent, "tool", call.name, json.dumps(call.arguments)):
                    try:
                        result = execute(call.name, call.arguments)
                    except Exception as error:  # tool failures go back to the model
                        result = f"Tool error: {error}"
            messages.append({"role": "tool", "tool_name": call.name, "content": result})
    messages.append({"role": "user", "content": "Step limit reached. Give your final answer now."})
    return llm.chat(messages, None).content
