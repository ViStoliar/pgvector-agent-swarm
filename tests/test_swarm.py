import json

import pytest

from pgswarm.agent_loop import run_tool_loop
from pgswarm.events import Recorder
from pgswarm.llm import LLMResponse, MockLLM, ToolCall
from pgswarm.retrieval import Hit
from pgswarm.roles import AgentOutputError, Claim, Research, parse_json, verify
from pgswarm.sandbox import SandboxResult
from pgswarm.swarm import run_swarm
from pgswarm.tools import SourceBook

HIT = Hit(
    "pgvector README", "HNSW > Index Options", 3, "m is 16 by default; ef_construction 64", 0.1
)


def js(obj: object) -> LLMResponse:
    return LLMResponse(content=json.dumps(obj))


def fake_search(query: str, k: int) -> list[Hit]:
    return [HIT]


def fake_sandbox(sql: str) -> SandboxResult:
    return SandboxResult(True, ["QUERY PLAN"], [["Index Scan"]])


def test_full_run_states_only_verified_claims() -> None:
    llm = MockLLM(
        [
            LLMResponse("", (ToolCall("search_docs", {"query": "hnsw defaults"}),)),
            js(
                {
                    "claims": [
                        {"text": "m is 16", "sources": ["S1"]},
                        {"text": "m is 99", "sources": ["S1"]},
                    ]
                }
            ),
            LLMResponse("", (ToolCall("run_sql", {"sql": "SELECT 1"}),)),
            js({"sql": "CREATE TABLE t (v int)", "notes": "demo"}),
            js({"verdict": "supported", "reason": "stated"}),
            js({"verdict": "contradicted", "reason": "README says 16"}),
        ]
    )
    result = run_swarm("HNSW defaults?", llm=llm, search=fake_search, sandbox=fake_sandbox)
    assert [v.verdict for v in result.verified] == ["supported", "contradicted"]
    answer, not_verified = result.report.split("## Not verified")
    assert "m is 16" in answer and "m is 99" not in answer and "m is 99" in not_verified
    kinds = {(e["agent"], e["kind"], e["name"]) for e in result.events}
    assert {("researcher", "tool", "search_docs"), ("programmer", "tool", "run_sql")} <= kinds


def test_unanswerable_question_stops_early() -> None:
    llm = MockLLM([js({"answerable": False, "claims": []})])
    result = run_swarm("Unrelated?", llm=llm, search=fake_search, sandbox=fake_sandbox)
    assert "Insufficient verified evidence" in result.report and len(llm.calls) == 1


def test_claim_without_valid_source_is_unsupported_without_calling_the_model() -> None:
    llm = MockLLM([])
    out = verify(llm, [Claim(text="x", sources=["S9"])], SourceBook(), Recorder())
    assert out[0].verdict == "unsupported" and llm.calls == []


def test_invalid_verifier_output_fails_closed() -> None:
    book = SourceBook()
    book.add(HIT)
    llm = MockLLM([LLMResponse("garbage"), LLMResponse("still garbage")])
    out = verify(llm, [Claim(text="m is 16", sources=["S1"])], book, Recorder())
    assert out[0].verdict == "unsupported"


def test_parse_json_strips_think_blocks_and_fences() -> None:
    text = '<think>hmm</think>```json\n{"answerable": false}\n```'
    assert parse_json(text, Research).answerable is False
    with pytest.raises(AgentOutputError):
        parse_json("no json here", Research)


def test_tool_loop_forces_a_final_answer_at_the_step_limit() -> None:
    call = LLMResponse("", (ToolCall("search_docs", {"query": "a"}),))
    other = LLMResponse("", (ToolCall("search_docs", {"query": "b"}),))
    llm = MockLLM([call, other, LLMResponse("final")])
    text = run_tool_loop(llm, [], [], lambda n, a: "ok", Recorder(), "researcher", max_steps=2)
    assert text == "final"


def _research_json() -> LLMResponse:
    return js({"claims": [{"text": "m is 16", "sources": []}]})


def test_failed_script_is_repaired_with_the_sandbox_error() -> None:
    results = [SandboxResult(False, [], [], "no operator class"), SandboxResult(True, [], [])]
    seen: list[str] = []

    def sandbox(sql: str) -> SandboxResult:
        seen.append(sql)
        return results.pop(0)

    llm = MockLLM(
        [
            _research_json(),
            js({"sql": "BAD", "notes": "NOTE-TEXT"}),
            js({"sql": "CREATE TABLE good (v int)", "notes": "NOTE-TEXT"}),
        ]
    )
    out = run_swarm("q", llm=llm, search=fake_search, sandbox=sandbox)
    assert (
        seen == ["BAD", "CREATE TABLE good (v int)"] and out.code is not None and out.code.result.ok
    )
    assert "no operator class" in str(llm.calls[-1])  # the error was fed back to the model
    assert "NOTE-TEXT" not in out.report  # model notes are never presented as facts


def test_script_that_never_runs_is_reported_failed_and_notes_are_hidden() -> None:
    fail = SandboxResult(False, [], [], "boom")
    llm = MockLLM(
        [_research_json()] + [js({"sql": s, "notes": "NOTE-TEXT"}) for s in ("A", "B", "C")]
    )
    out = run_swarm("q", llm=llm, search=fake_search, sandbox=lambda sql: fail)
    assert out.code is not None and out.code.sql == "C"
    assert "FAILED" in out.report and "NOTE-TEXT" not in out.report


def test_select_only_script_is_rejected_and_repaired() -> None:
    llm = MockLLM(
        [
            _research_json(),
            js({"sql": "SELECT 16", "notes": ""}),
            js({"sql": "CREATE TABLE t (v vector(3));", "notes": ""}),
        ]
    )
    out = run_swarm("q", llm=llm, search=fake_search, sandbox=fake_sandbox)
    assert out.code is not None and out.code.sql.startswith("CREATE TABLE") and out.code.result.ok
    assert "creates no table or index" in str(llm.calls[-1])


def test_researcher_always_gets_a_prefetched_search() -> None:
    llm = MockLLM([js({"answerable": False, "claims": []})])
    out = run_swarm("Write SQL for x", llm=llm, search=fake_search, sandbox=fake_sandbox)
    assert "[S1]" in str(llm.calls[0])  # excerpts were in the prompt before the model spoke
    assert any(e["name"] == "search_docs" and e["agent"] == "researcher" for e in out.events)


def test_supported_but_irrelevant_claim_is_not_stated_as_an_answer() -> None:
    book = SourceBook()
    book.add(HIT)
    llm = MockLLM([js({"verdict": "supported", "relevant": False, "reason": "other topic"})])
    claim = Claim(text="m is 16", sources=["S1"])
    out = verify(llm, [claim], book, Recorder(), question="What is ef_search?")
    assert out[0].verdict == "irrelevant" and "What is ef_search?" in str(llm.calls[0])


def test_verifier_requests_structured_output_and_reports_why_output_was_invalid() -> None:
    book = SourceBook()
    book.add(HIT)
    llm = MockLLM([LLMResponse("not json"), LLMResponse("still not json")])
    out = verify(llm, [Claim(text="m is 16", sources=["S1"])], book, Recorder())
    assert llm.schemas[0] is not None and "verdict" in llm.schemas[0]["properties"]
    assert out[0].verdict == "unsupported" and "verifier output invalid" in out[0].reason
