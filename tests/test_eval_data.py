"""The ground truth is checked against the vendored README, so the eval set cannot drift."""

from collections import Counter
from pathlib import Path

from pgswarm.evaluation import Question, VerifierCase, contains_all, load, normalize

ROOT = Path(__file__).parents[1]
README = normalize((ROOT / "data/pgvector/README.md").read_text(encoding="utf-8"))
QUESTIONS = load(ROOT / "eval/questions.jsonl", Question)
CASES = load(ROOT / "eval/verifier_cases.jsonl", VerifierCase)


def test_ids_are_unique_and_types_are_covered() -> None:
    assert len({q.id for q in QUESTIONS}) == len(QUESTIONS)
    types = Counter(q.type for q in QUESTIONS)
    assert types["fact"] >= 12 and types["code"] >= 6 and types["unanswerable"] >= 6


def test_evidence_is_verbatim_readme_text_and_contains_the_expected_answer() -> None:
    for q in QUESTIONS:
        if q.type == "unanswerable":
            continue
        assert normalize(q.evidence) in README, q.id
        if q.type == "fact":
            assert contains_all(q.evidence, q.must_contain), q.id


def test_unanswerable_questions_really_are_not_covered() -> None:
    for q in QUESTIONS:
        if q.type == "unanswerable":
            assert q.absent_terms and all(t not in README for t in q.absent_terms), q.id


def test_verifier_sources_are_verbatim_and_labels_are_balanced() -> None:
    assert all(normalize(c.source) in README for c in CASES)
    assert len({c.id for c in CASES}) == len(CASES)
    assert all(n >= 5 for n in Counter(c.label for c in CASES).values())
