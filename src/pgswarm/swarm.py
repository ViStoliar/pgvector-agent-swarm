"""Orchestration: researcher -> programmer (with repair) -> verifier -> deterministic report."""

import re
from dataclasses import dataclass
from typing import Any

from pgswarm.events import Recorder
from pgswarm.llm.base import LLMClient
from pgswarm.report import build_report
from pgswarm.roles import (
    AgentOutputError,
    CodeResult,
    VerifiedClaim,
    program,
    repair,
    research,
    verify,
)
from pgswarm.sandbox import SandboxResult
from pgswarm.tools import SandboxFn, SearchFn, SourceBook, ToolBox

MAX_REPAIRS = 2
_CREATES = re.compile(r"\bCREATE\s+(?:UNIQUE\s+)?(?:TEMP(?:ORARY)?\s+)?(?:TABLE|INDEX)\b", re.I)


def _demonstrates(sql: str, result: SandboxResult) -> SandboxResult:
    """Running without an error is not enough: a script of SELECTed constants proves nothing."""
    if result.ok and not _CREATES.search(re.sub(r"--[^\n]*", "", sql)):
        message = (
            "Script creates no table or index. Demonstrate the feature with real objects "
            "instead of selecting constants."
        )
        return SandboxResult(False, [], [], message)
    return result


@dataclass
class SwarmResult:
    question: str
    report: str
    verified: list[VerifiedClaim]
    code: CodeResult | None
    events: list[dict[str, Any]]


def _code_with_repairs(
    llm: LLMClient,
    question: str,
    claims: list[Any],
    tools: ToolBox,
    sandbox: SandboxFn,
    recorder: Recorder,
    max_steps: int,
) -> CodeResult | None:
    try:
        draft = program(llm, question, claims, tools.book.excerpts(), tools, recorder, max_steps)
    except AgentOutputError:
        return None
    for attempt in range(MAX_REPAIRS + 1):
        # Always re-run the script ourselves: never trust the model's claim that it worked.
        with recorder.span("programmer", "tool", "final_check", draft.sql):
            result = _demonstrates(draft.sql, sandbox(draft.sql))
        if result.ok or attempt == MAX_REPAIRS:
            break
        try:
            draft = repair(llm, question, draft, result.render(), recorder)
        except AgentOutputError:
            break
    return CodeResult(draft.sql, draft.notes, result)


def run_swarm(
    question: str,
    *,
    llm: LLMClient,
    search: SearchFn,
    sandbox: SandboxFn,
    max_steps: int = 8,
    with_code: bool = True,
    recorder: Recorder | None = None,
    verifier_llm: LLMClient | None = None,
) -> SwarmResult:
    recorder = recorder or Recorder()
    book = SourceBook()
    tools = ToolBox(search, sandbox, book)

    found = research(llm, question, tools, recorder, max_steps)
    if not found.answerable or not found.claims:
        searches = sum(e["name"] == "search_docs" for e in recorder.as_dicts())
        report = build_report(question, [], None, book)
        report += (
            f"\n\n(Researcher ran {searches} search(es), retrieved {len(book.items())} excerpt(s).)"
        )
        return SwarmResult(question, report, [], None, recorder.as_dicts())

    code = None
    if with_code:
        code = _code_with_repairs(llm, question, found.claims, tools, sandbox, recorder, max_steps)
    verified = verify(verifier_llm or llm, found.claims, book, recorder, question)
    report = build_report(question, verified, code, book)
    return SwarmResult(question, report, verified, code, recorder.as_dicts())
