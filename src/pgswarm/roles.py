"""The three LLM roles: researcher, programmer, verifier."""

import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from pgswarm import prompts
from pgswarm.agent_loop import run_tool_loop
from pgswarm.events import Recorder
from pgswarm.llm.base import LLMClient
from pgswarm.sandbox import SandboxResult
from pgswarm.tools import SEARCH_TOOL, SQL_TOOL, SourceBook, ToolBox


class AgentOutputError(RuntimeError):
    """The model did not return the JSON structure that was requested."""


class Claim(BaseModel):
    text: str
    sources: list[str] = []


class Research(BaseModel):
    answerable: bool = True
    claims: list[Claim] = []


class Program(BaseModel):
    sql: str
    notes: str = ""


class Verdict(BaseModel):
    verdict: Literal["supported", "unsupported", "contradicted"]
    relevant: bool = True
    reason: str = ""


@dataclass(frozen=True)
class VerifiedClaim:
    claim: Claim
    verdict: str
    reason: str


@dataclass(frozen=True)
class CodeResult:
    sql: str
    notes: str
    result: SandboxResult


def parse_json[T: BaseModel](text: str, model: type[T]) -> T:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise AgentOutputError(f"No JSON object in model output: {text[:120]!r}")
    try:
        return model.model_validate(json.loads(text[start : end + 1]))
    except ValueError as error:  # JSON errors and pydantic ValidationError
        raise AgentOutputError(str(error)) from error


def _finalize[T: BaseModel](
    llm: LLMClient, messages: list[dict[str, object]], text: str, model: type[T]
) -> T:
    try:
        return parse_json(text, model)
    except AgentOutputError:
        messages += [
            {"role": "assistant", "content": text},
            {"role": "user", "content": "Reply with the JSON object only, no other text."},
        ]
        return parse_json(llm.chat(messages).content, model)


def research(
    llm: LLMClient, question: str, tools: ToolBox, recorder: Recorder, max_steps: int
) -> Research:
    with recorder.span("researcher", "agent", "research", question):
        # Retrieval first: small models sometimes skip the tool, so one search is guaranteed.
        with recorder.span("researcher", "tool", "search_docs", f"prefetch: {question}"):
            seed = tools.run("search_docs", {"query": question})
        messages: list[dict[str, object]] = [
            {"role": "system", "content": prompts.RESEARCHER},
            {
                "role": "user",
                "content": f"{question}\n\nInitial search results "
                f"(search again if they are not enough):\n{seed}",
            },
        ]
        text = run_tool_loop(
            llm, messages, [SEARCH_TOOL], tools.run, recorder, "researcher", max_steps
        )
        return _finalize(llm, messages, text, Research)


def program(
    llm: LLMClient,
    question: str,
    facts: list[Claim],
    references: str,
    tools: ToolBox,
    recorder: Recorder,
    max_steps: int,
) -> Program:
    facts_text = "\n".join(f"- {c.text}" for c in facts)
    task = (
        f"Task: {question}\n\nFacts from the docs:\n{facts_text}"
        f"\n\nReference excerpts (copy their syntax):\n{references}"
    )
    messages: list[dict[str, object]] = [
        {"role": "system", "content": prompts.PROGRAMMER},
        {"role": "user", "content": task},
    ]
    with recorder.span("programmer", "agent", "program", question):
        text = run_tool_loop(
            llm, messages, [SQL_TOOL], tools.run, recorder, "programmer", max_steps
        )
        return _finalize(llm, messages, text, Program)


def repair(
    llm: LLMClient, question: str, draft: Program, error: str, recorder: Recorder
) -> Program:
    """One repair round: the sandbox error goes back to the model, which returns a new script."""
    messages: list[dict[str, object]] = [
        {"role": "system", "content": prompts.PROGRAMMER},
        {"role": "user", "content": f"Task: {question}"},
        {"role": "assistant", "content": draft.model_dump_json()},
        {"role": "user", "content": f"The script failed in the sandbox:\n{error}\nFix it."},
    ]
    with recorder.span("programmer", "agent", "repair", error):
        return _finalize(llm, messages, llm.chat(messages).content, Program)


def verify(
    llm: LLMClient,
    claims: list[Claim],
    book: SourceBook,
    recorder: Recorder,
    question: str = "",
) -> list[VerifiedClaim]:
    """Fails closed. A claim that is supported but does not answer the question is "irrelevant"."""
    results: list[VerifiedClaim] = []
    for claim in claims:
        known = [(sid, hit) for sid in claim.sources if (hit := book.get(sid)) is not None]
        if not known:
            results.append(VerifiedClaim(claim, "unsupported", "no valid source cited"))
            continue
        context = "\n\n".join(f"[{sid}] {hit.content[:1500]}" for sid, hit in known)
        asked = f"Question: {question}\n\n" if question else ""
        messages: list[dict[str, object]] = [
            {"role": "system", "content": prompts.VERIFIER},
            {"role": "user", "content": f"{asked}Excerpts:\n{context}\n\nClaim: {claim.text}"},
        ]
        with recorder.span("verifier", "agent", "verify", claim.text):
            try:
                verdict = _finalize(
                    llm,
                    messages,
                    llm.chat(messages, json_schema=Verdict.model_json_schema()).content,
                    Verdict,
                )
            except AgentOutputError as error:
                reason = f"verifier output invalid ({str(error)[:100]})"
                verdict = Verdict(verdict="unsupported", reason=reason)
        label = (
            "irrelevant"
            if verdict.verdict == "supported" and not verdict.relevant
            else verdict.verdict
        )
        results.append(VerifiedClaim(claim, label, verdict.reason))
    return results
