"""Orchestration: researcher -> programmer -> verifier -> deterministic report."""

from dataclasses import dataclass
from typing import Any

from pgswarm.events import Recorder
from pgswarm.llm.base import LLMClient
from pgswarm.report import build_report
from pgswarm.roles import AgentOutputError, CodeResult, VerifiedClaim, program, research, verify
from pgswarm.tools import SandboxFn, SearchFn, SourceBook, ToolBox


@dataclass
class SwarmResult:
    question: str
    report: str
    verified: list[VerifiedClaim]
    code: CodeResult | None
    events: list[dict[str, Any]]


def run_swarm(
    question: str,
    *,
    llm: LLMClient,
    search: SearchFn,
    sandbox: SandboxFn,
    max_steps: int = 8,
    with_code: bool = True,
    recorder: Recorder | None = None,
) -> SwarmResult:
    recorder = recorder or Recorder()
    book = SourceBook()
    tools = ToolBox(search, sandbox, book)

    found = research(llm, question, tools, recorder, max_steps)
    if not found.answerable or not found.claims:
        report = build_report(question, [], None, book)
        return SwarmResult(question, report, [], None, recorder.as_dicts())

    code: CodeResult | None = None
    if with_code:
        try:
            draft = program(llm, question, found.claims, tools, recorder, max_steps)
            # Re-run the final script ourselves: never trust the model's claim that it worked.
            with recorder.span("programmer", "tool", "final_check", draft.sql):
                code = CodeResult(draft.sql, draft.notes, sandbox(draft.sql))
        except AgentOutputError:
            code = None

    verified = verify(llm, found.claims, book, recorder)
    report = build_report(question, verified, code, book)
    return SwarmResult(question, report, verified, code, recorder.as_dicts())
