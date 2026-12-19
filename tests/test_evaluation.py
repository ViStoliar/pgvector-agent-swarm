import json

from pgswarm.evaluation import (
    Question,
    RetrievalScore,
    SwarmOutcome,
    VerifierCase,
    VerifierScore,
    contains_all,
    evaluate_retrieval,
    evaluate_swarm,
    evaluate_verifier,
    from_state,
    is_correct,
    render_results,
    to_state,
)
from pgswarm.llm import LLMResponse, MockLLM
from pgswarm.retrieval import Hit
from pgswarm.roles import Claim, CodeResult, VerifiedClaim
from pgswarm.sandbox import SandboxResult
from pgswarm.swarm import SwarmResult


def question(**kw: object) -> Question:
    base: dict[str, object] = {"id": "q", "type": "fact", "question": "?", "sections": ["HNSW"]}
    return Question.model_validate(base | kw)


def result(supported: str = "", code: CodeResult | None = None) -> SwarmResult:
    verified = [VerifiedClaim(Claim(text=supported), "supported", "")] if supported else []
    return SwarmResult("q", "", verified, code, [])


def test_contains_all_supports_alternatives_and_ignores_formatting() -> None:
    assert contains_all("Default is `20000`", ["20,000|20000"])
    assert not contains_all("Default is 5", ["20,000|20000"])


def test_retrieval_counts_first_and_any_hit() -> None:
    def search(query: str, k: int) -> list[Hit]:
        return [Hit("d", "IVFFlat", 0, "", 0.1), Hit("d", "HNSW > Index Options", 1, "", 0.2)]

    questions = [question(), question(id="u", type="unanswerable")]
    assert evaluate_retrieval(questions, search) == RetrievalScore(n=1, hit1=0, hit5=1)


def test_verifier_score_counts_false_accepts() -> None:
    cases = [
        VerifierCase(id="a", source="s", claim="c", label="supported"),
        VerifierCase(id="b", source="s", claim="c", label="contradicted"),
        VerifierCase(id="c", source="s", claim="c", label="unsupported"),
    ]
    verdicts = ["supported", "supported", "unsupported"]
    llm = MockLLM([LLMResponse(json.dumps({"verdict": v})) for v in verdicts])
    score = evaluate_verifier(cases, llm)
    assert (score.correct, score.non_supported, score.false_accepts) == (2, 2, 1)
    assert score.confusion[("contradicted", "supported")] == 1


def test_is_correct_for_each_question_type() -> None:
    fact = question(must_contain=["16"])
    assert is_correct(fact, result("m defaults to 16")) and not is_correct(fact, result())
    assert is_correct(question(type="unanswerable"), result())
    assert not is_correct(question(type="unanswerable"), result("something"))
    code_q = question(type="code", code_must_contain=["hnsw"])
    ok = CodeResult("CREATE INDEX ... USING hnsw", "", SandboxResult(True, [], []))
    failed = CodeResult("CREATE INDEX ... USING hnsw", "", SandboxResult(False, [], [], "x"))
    assert is_correct(code_q, result(code=ok)) and not is_correct(code_q, result(code=failed))


def test_a_crashing_run_is_recorded_not_raised() -> None:
    def run(q: Question) -> SwarmResult:
        raise RuntimeError("boom")

    outcomes = evaluate_swarm([question()], run)
    assert not outcomes[0].correct and outcomes[0].error == "RuntimeError: boom"


def test_render_results_contains_the_headline_numbers() -> None:
    text = render_results(
        {"Chat model": "qwen3"},
        RetrievalScore(10, 8, 10),
        None,
        [SwarmOutcome("q", "fact", True, 12.0)],
    )
    assert "hit@1 | 8/10 (80%)" in text and "| fact | 1/1 (100%) | 12 s |" in text


def test_repeat_runs_every_question_and_reports_unstable_ones() -> None:
    answers = iter([True, False, True])

    def run(q: Question) -> SwarmResult:
        return result("m is 16" if next(answers) else "")

    outcomes = evaluate_swarm([question(must_contain=["16"])], run, repeat=3)
    assert [o.correct for o in outcomes] == [True, False, True]
    assert "q (2/3)" in render_results({}, None, None, outcomes)


def test_partial_runs_can_be_merged_and_restored() -> None:
    first = to_state({"retrieval": "t1"}, RetrievalScore(10, 8, 10), None, None)
    verifier = VerifierScore(
        2, 2, 1, 0, {("supported", "supported"): 1, ("contradicted", "contradicted"): 1}
    )
    second = to_state(
        {"verifier": "t2", "swarm": "t3"}, None, verifier, [SwarmOutcome("q", "fact", True, 1.0)]
    )
    retrieval, restored, outcomes, stamps = from_state(first | second)
    assert retrieval == RetrievalScore(10, 8, 10) and restored == verifier
    assert outcomes is not None and outcomes[0].id == "q"
    assert stamps == {"retrieval": "t1", "verifier": "t2", "swarm": "t3"}
    assert "_Measured: t1_" in render_results({}, retrieval, restored, outcomes, stamps)


def test_summary_table_is_generated_and_spliced_into_the_readme() -> None:
    from pgswarm.evaluation import RESULTS_END, RESULTS_START, render_summary, update_readme

    state = to_state(
        {"retrieval": "t1", "swarm": "t2"},
        RetrievalScore(18, 11, 17),
        None,
        [SwarmOutcome("f", "fact", True, 1.0), SwarmOutcome("f", "fact", False, 1.0)],
    )
    summary = render_summary(state)
    assert "11/18 (61%) / 17/18 (94%)" in summary and "| 1/2 (50%) | t2 |" in summary
    readme = f"intro\n{RESULTS_START}\nold table\n{RESULTS_END}\noutro"
    updated = update_readme(readme, summary)
    assert "old table" not in updated and updated.startswith("intro") and updated.endswith("outro")
