"""Evaluation: retrieval quality, verifier accuracy and end-to-end swarm behaviour."""

import re
import statistics
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import psycopg
from pydantic import BaseModel

from pgswarm.config import Settings
from pgswarm.events import Recorder
from pgswarm.llm import build_embedder, build_llm
from pgswarm.llm.base import LLMClient
from pgswarm.retrieval import Hit, search_docs
from pgswarm.roles import Claim, verify
from pgswarm.sandbox import run_sql
from pgswarm.swarm import SwarmResult, run_swarm
from pgswarm.tools import SearchFn, SourceBook

LABELS = ("supported", "contradicted", "unsupported")


class Question(BaseModel):
    id: str
    type: Literal["fact", "code", "unanswerable"]
    question: str
    evidence: str = ""
    sections: list[str] = []
    must_contain: list[str] = []
    code_must_contain: list[str] = []
    absent_terms: list[str] = []


class VerifierCase(BaseModel):
    id: str
    source: str
    claim: str
    label: Literal["supported", "contradicted", "unsupported"]


def load[T: BaseModel](path: Path, model: type[T]) -> list[T]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(line) for line in lines if line.strip()]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("`", "")).strip().lower()


def contains_all(text: str, required: list[str]) -> bool:
    """Every entry must appear; an entry like "20,000|20000" accepts either spelling."""
    haystack = normalize(text)
    return all(any(normalize(o) in haystack for o in item.split("|")) for item in required)


@dataclass(frozen=True)
class RetrievalScore:
    n: int
    hit1: int
    hit5: int


def evaluate_retrieval(questions: list[Question], search: SearchFn, k: int = 5) -> RetrievalScore:
    n = hit1 = hit5 = 0
    for q in questions:
        if q.type == "unanswerable":
            continue
        flags = [
            any(s.lower() in h.citation.lower() for s in q.sections) for h in search(q.question, k)
        ]
        n += 1
        hit1 += bool(flags and flags[0])
        hit5 += any(flags)
    return RetrievalScore(n, hit1, hit5)


@dataclass(frozen=True)
class VerifierScore:
    n: int
    correct: int
    non_supported: int
    false_accepts: int  # wrong claims the verifier called "supported": the dangerous error
    confusion: dict[tuple[str, str], int]


def evaluate_verifier(cases: list[VerifierCase], llm: LLMClient) -> VerifierScore:
    confusion: Counter[tuple[str, str]] = Counter()
    for case in cases:
        book = SourceBook()
        source_id = book.add(Hit("eval", case.id, 0, case.source, 0.0))
        claim = Claim(text=case.claim, sources=[source_id])
        verdict = verify(llm, [claim], book, Recorder())[0].verdict
        confusion[(case.label, verdict)] += 1
    correct = sum(v for (label, got), v in confusion.items() if label == got)
    non_supported = sum(v for (label, _), v in confusion.items() if label != "supported")
    false_accepts = (
        confusion[("contradicted", "supported")] + confusion[("unsupported", "supported")]
    )
    return VerifierScore(len(cases), correct, non_supported, false_accepts, dict(confusion))


@dataclass(frozen=True)
class SwarmOutcome:
    id: str
    type: str
    correct: bool
    seconds: float
    error: str | None = None


def is_correct(q: Question, result: SwarmResult) -> bool:
    supported = " ".join(v.claim.text for v in result.verified if v.verdict == "supported")
    if q.type == "unanswerable":
        return not supported
    if q.type == "fact":
        return contains_all(supported, q.must_contain)
    code = result.code
    return code is not None and code.result.ok and contains_all(code.sql, q.code_must_contain)


def evaluate_swarm(
    questions: list[Question],
    run: Callable[[Question], SwarmResult],
    progress: Callable[[str], None] | None = None,
) -> list[SwarmOutcome]:
    outcomes: list[SwarmOutcome] = []
    for i, q in enumerate(questions, 1):
        start = time.perf_counter()
        correct, error = False, None
        try:
            correct = is_correct(q, run(q))
        except Exception as exc:  # one broken run must not abort the whole evaluation
            error = f"{type(exc).__name__}: {exc}"
        outcomes.append(SwarmOutcome(q.id, q.type, correct, time.perf_counter() - start, error))
        if progress:
            progress(f"[{i}/{len(questions)}] {q.id} {'ok' if correct else 'FAIL'}")
    return outcomes


def _pct(part: int, total: int) -> str:
    return f"{part}/{total} ({100 * part / total:.0f}%)" if total else "n/a"


def render_results(
    meta: dict[str, str],
    retrieval: RetrievalScore | None,
    verifier: VerifierScore | None,
    outcomes: list[SwarmOutcome] | None,
) -> str:
    out = ["# Evaluation results", "", *(f"- **{k}:** {v}" for k, v in meta.items()), ""]
    if retrieval:
        out += ["## Retrieval", "", "| Metric | Score |", "|---|---|"]
        out += [f"| hit@1 | {_pct(retrieval.hit1, retrieval.n)} |"]
        out += [f"| hit@5 | {_pct(retrieval.hit5, retrieval.n)} |", ""]
    if verifier:
        out += ["## Verifier", "", "| Metric | Score |", "|---|---|"]
        out += [f"| accuracy | {_pct(verifier.correct, verifier.n)} |"]
        out += [f"| false accepts | {_pct(verifier.false_accepts, verifier.non_supported)} |", ""]
        out += ["| expected \\ verdict | " + " | ".join(LABELS) + " |", "|---|---|---|---|"]
        for label in LABELS:
            cells = " | ".join(str(verifier.confusion.get((label, got), 0)) for got in LABELS)
            out.append(f"| {label} | {cells} |")
        out.append("")
    if outcomes:
        out += ["## End to end", "", "| Type | Correct | Median time |", "|---|---|---|"]
        for kind in ("fact", "code", "unanswerable"):
            rows = [o for o in outcomes if o.type == kind]
            if rows:
                median = statistics.median(o.seconds for o in rows)
                out.append(
                    f"| {kind} | {_pct(sum(o.correct for o in rows), len(rows))} | {median:.0f} s |"
                )
        errors = [o for o in outcomes if o.error]
        out += ["", f"Runs that raised an error: {len(errors)}"]
        out += [f"- {o.id}: {o.error}" for o in errors]
    return "\n".join(out) + "\n"


def run_evaluation(
    mode: str,
    questions_path: Path,
    cases_path: Path,
    out_path: Path,
    settings: Settings,
    conn: psycopg.Connection[Any],
) -> str:
    questions = load(questions_path, Question)
    cases = load(cases_path, VerifierCase)
    llm, embedder = build_llm(settings), build_embedder(settings)

    def search(query: str, k: int) -> list[Hit]:
        return search_docs(conn, embedder, query, k)

    def run(q: Question) -> SwarmResult:
        return run_swarm(
            q.question,
            llm=llm,
            search=search,
            sandbox=lambda sql: run_sql(settings.sandbox_database_url, sql),
            max_steps=settings.max_agent_steps,
            with_code=q.type == "code",
        )

    retrieval = evaluate_retrieval(questions, search) if mode in ("retrieval", "all") else None
    verifier = evaluate_verifier(cases, llm) if mode in ("verifier", "all") else None
    outcomes = None
    if mode in ("swarm", "all"):
        outcomes = evaluate_swarm(questions, run, progress=lambda m: print(m, flush=True))
    meta = {
        "Chat model": settings.chat_model,
        "Embedding model": settings.embed_model,
        "Date": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z"),
        "Knowledge base": "pgvector README (pinned, see data/pgvector/SOURCE.md)",
        "Questions / verifier cases": f"{len(questions)} / {len(cases)}",
    }
    text = render_results(meta, retrieval, verifier, outcomes)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    return text
