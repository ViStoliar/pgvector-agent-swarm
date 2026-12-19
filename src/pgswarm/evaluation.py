"""Evaluation: retrieval quality, verifier accuracy and end-to-end swarm behaviour."""

import json
import re
import statistics
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from pgswarm.config import Settings
from pgswarm.events import Recorder
from pgswarm.llm import build_embedder, build_llm
from pgswarm.llm.base import LLMClient
from pgswarm.retrieval import Hit, make_search
from pgswarm.roles import Claim, verify
from pgswarm.sandbox import run_sql
from pgswarm.swarm import SwarmResult, run_swarm
from pgswarm.tools import SearchFn, SourceBook

LABELS = ("supported", "contradicted", "unsupported", "irrelevant")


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
    label: Literal["supported", "contradicted", "unsupported", "irrelevant"]
    question: str = ""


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
        verdict = verify(llm, [claim], book, Recorder(), case.question)[0].verdict
        confusion[(case.label, verdict)] += 1
    correct = sum(v for (label, got), v in confusion.items() if label == got)
    non_supported = sum(v for (label, _), v in confusion.items() if label != "supported")
    false_accepts = sum(
        v for (label, got), v in confusion.items() if got == "supported" and label != "supported"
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
    repeat: int = 1,
) -> list[SwarmOutcome]:
    """Runs every question `repeat` times: small local models are not deterministic."""
    outcomes: list[SwarmOutcome] = []
    for round_no in range(1, repeat + 1):
        for i, q in enumerate(questions, 1):
            start = time.perf_counter()
            correct, error = False, None
            try:
                correct = is_correct(q, run(q))
            except Exception as exc:  # one broken run must not abort the whole evaluation
                error = f"{type(exc).__name__}: {exc}"
            outcomes.append(SwarmOutcome(q.id, q.type, correct, time.perf_counter() - start, error))
            if progress:
                status = "ok" if correct else "FAIL"
                progress(f"[run {round_no}/{repeat}] [{i}/{len(questions)}] {q.id} {status}")
    return outcomes


def _pct(part: int, total: int) -> str:
    return f"{part}/{total} ({100 * part / total:.0f}%)" if total else "n/a"


def _stamp(stamps: dict[str, str], key: str) -> list[str]:
    return [f"_Measured: {stamps[key]}_", ""] if stamps.get(key) else []


def render_results(
    meta: dict[str, str],
    retrieval: RetrievalScore | None,
    verifier: VerifierScore | None,
    outcomes: list[SwarmOutcome] | None,
    stamps: dict[str, str] | None = None,
) -> str:
    stamps = stamps or {}
    out = ["# Evaluation results", "", *(f"- **{k}:** {v}" for k, v in meta.items()), ""]
    if retrieval:
        out += ["## Retrieval", ""] + _stamp(stamps, "retrieval")
        out += ["| Metric | Score |", "|---|---|"]
        out += [f"| hit@1 | {_pct(retrieval.hit1, retrieval.n)} |"]
        out += [f"| hit@5 | {_pct(retrieval.hit5, retrieval.n)} |", ""]
    if verifier:
        out += ["## Verifier", ""] + _stamp(stamps, "verifier")
        out += ["| Metric | Score |", "|---|---|"]
        out += [f"| accuracy | {_pct(verifier.correct, verifier.n)} |"]
        out += [f"| false accepts | {_pct(verifier.false_accepts, verifier.non_supported)} |", ""]
        out += [
            "| expected \\ verdict | " + " | ".join(LABELS) + " |",
            "|---" * (len(LABELS) + 1) + "|",
        ]
        for label in LABELS:
            cells = " | ".join(str(verifier.confusion.get((label, got), 0)) for got in LABELS)
            out.append(f"| {label} | {cells} |")
        out.append("")
    if outcomes:
        out += ["## End to end", ""] + _stamp(stamps, "swarm")
        out += ["| Type | Correct | Median time |", "|---|---|---|"]
        for kind in ("fact", "code", "unanswerable"):
            rows = [o for o in outcomes if o.type == kind]
            if rows:
                median = statistics.median(o.seconds for o in rows)
                correct = _pct(sum(o.correct for o in rows), len(rows))
                out.append(f"| {kind} | {correct} | {median:.0f} s |")
        by_id: dict[str, list[bool]] = {}
        for o in outcomes:
            by_id.setdefault(o.id, []).append(o.correct)
        unstable = [f"{i} ({sum(r)}/{len(r)})" for i, r in by_id.items() if not all(r)]
        out += ["", f"Runs per question: {max(len(r) for r in by_id.values())}"]
        out += [f"Questions not always answered correctly: {', '.join(unstable) or 'none'}"]
        errors = [o for o in outcomes if o.error]
        out += ["", f"Runs that raised an error: {len(errors)}"]
        out += [f"- {o.id}: {o.error}" for o in errors]
    return "\n".join(out) + "\n"


def to_state(
    stamps: dict[str, str],
    retrieval: RetrievalScore | None,
    verifier: VerifierScore | None,
    outcomes: list[SwarmOutcome] | None,
) -> dict[str, Any]:
    """JSON-serialisable results, so a partial run (one mode) can be merged into the report."""
    state: dict[str, Any] = {}
    if retrieval:
        state["retrieval"] = {"stamp": stamps["retrieval"], **asdict(retrieval)}
    if verifier:
        data = asdict(verifier)
        data["confusion"] = [[a, b, n] for (a, b), n in verifier.confusion.items()]
        state["verifier"] = {"stamp": stamps["verifier"], **data}
    if outcomes is not None:
        state["swarm"] = {"stamp": stamps["swarm"], "outcomes": [asdict(o) for o in outcomes]}
    return state


def from_state(
    state: dict[str, Any],
) -> tuple[RetrievalScore | None, VerifierScore | None, list[SwarmOutcome] | None, dict[str, str]]:
    stamps = {key: str(value.get("stamp", "")) for key, value in state.items()}
    r, v, s = state.get("retrieval"), state.get("verifier"), state.get("swarm")
    retrieval = RetrievalScore(r["n"], r["hit1"], r["hit5"]) if r else None
    verifier = None
    if v:
        confusion = {(a, b): n for a, b, n in v["confusion"]}
        verifier = VerifierScore(
            v["n"], v["correct"], v["non_supported"], v["false_accepts"], confusion
        )
    outcomes = [SwarmOutcome(**o) for o in s["outcomes"]] if s else None
    return retrieval, verifier, outcomes, stamps


def run_evaluation(
    mode: str,
    questions_path: Path,
    cases_path: Path,
    out_path: Path,
    settings: Settings,
    repeat: int = 1,
    types: tuple[str, ...] = ("fact", "code", "unanswerable"),
) -> str:
    questions = load(questions_path, Question)
    cases = load(cases_path, VerifierCase)
    llm, embedder = build_llm(settings), build_embedder(settings)
    verifier_llm = build_llm(settings, think=settings.verifier_think)
    search = make_search(settings.database_url, embedder)

    def run(q: Question) -> SwarmResult:
        return run_swarm(
            q.question,
            llm=llm,
            verifier_llm=verifier_llm,
            search=search,
            sandbox=lambda sql: run_sql(settings.sandbox_database_url, sql),
            max_steps=settings.max_agent_steps,
            with_code=q.type == "code",
        )

    retrieval = evaluate_retrieval(questions, search) if mode in ("retrieval", "all") else None
    verifier = evaluate_verifier(cases, verifier_llm) if mode in ("verifier", "all") else None
    outcomes = None
    if mode in ("swarm", "all"):
        chosen = [q for q in questions if q.type in types]
        outcomes = evaluate_swarm(
            chosen, run, progress=lambda m: print(m, flush=True), repeat=repeat
        )
    now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    base = f"{now}, chat model {settings.chat_model}"
    stamps = {
        "retrieval": f"{now}, embedding model {settings.embed_model}",
        "verifier": f"{base}, verifier thinking {'on' if settings.verifier_think else 'off'}",
        "swarm": f"{base}, {repeat} run(s) per question, types: {', '.join(types)}",
    }
    state_path = out_path.with_suffix(".json")
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    state |= to_state(stamps, retrieval, verifier, outcomes)  # keep sections from earlier runs
    meta = {
        "Knowledge base": "pgvector README (pinned, see data/pgvector/SOURCE.md)",
        "Questions / verifier cases": f"{len(questions)} / {len(cases)}",
    }
    text = render_results(meta, *from_state(state))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    out_path.write_text(text, encoding="utf-8")
    return text


RESULTS_START = "<!-- results:start -->"
RESULTS_END = "<!-- results:end -->"
_E2E_LABELS = {
    "fact": "End to end: fact questions answered correctly",
    "code": "End to end: code tasks that run and match",
    "unanswerable": "End to end: out-of-scope questions refused",
}


def render_summary(state: dict[str, Any]) -> str:
    """Compact results table for the README, generated from the stored evaluation state."""
    retrieval, verifier, outcomes, stamps = from_state(state)
    rows = ["| Check | Result | Measured |", "|---|---|---|"]
    if retrieval:
        score = f"{_pct(retrieval.hit1, retrieval.n)} / {_pct(retrieval.hit5, retrieval.n)}"
        rows.append(f"| Retrieval hit@1 / hit@5 | {score} | {stamps['retrieval']} |")
    if verifier:
        rows.append(
            f"| Verifier accuracy | {_pct(verifier.correct, verifier.n)} | {stamps['verifier']} |"
        )
        fa = _pct(verifier.false_accepts, verifier.non_supported)
        rows.append(f"| Verifier false accepts | {fa} | {stamps['verifier']} |")
    for kind, label in _E2E_LABELS.items():
        runs = [o for o in outcomes or [] if o.type == kind]
        if runs:
            rows.append(
                f"| {label} | {_pct(sum(o.correct for o in runs), len(runs))} | {stamps['swarm']} |"
            )
    return "\n".join(rows)


def update_readme(readme: str, summary: str) -> str:
    """Replaces the generated block between the result markers; everything else is untouched."""
    start = readme.index(RESULTS_START) + len(RESULTS_START)
    return readme[:start] + "\n" + summary + "\n" + readme[readme.index(RESULTS_END) :]
