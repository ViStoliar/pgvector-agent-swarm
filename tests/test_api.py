import threading
import time
from typing import Any

from fastapi.testclient import TestClient

from pgswarm.api import create_app
from pgswarm.events import Event, Recorder
from pgswarm.runs import MemoryRunStore
from pgswarm.service import Runner, RunService
from pgswarm.swarm import SwarmResult


def fake_runner(question: str, with_code: bool, recorder: Recorder) -> SwarmResult:
    with recorder.span("researcher", "tool", "search_docs", question):
        pass
    report = f"# {question}\n\n## Answer\n- ok"
    return SwarmResult(question, report, [], None, recorder.as_dicts())


def make_client(
    runner: Runner = fake_runner, api_key: str | None = None, max_pending: int = 5
) -> tuple[TestClient, MemoryRunStore]:
    store = MemoryRunStore()
    return TestClient(create_app(store, RunService(store, runner, max_pending), api_key)), store


def wait_until_finished(client: TestClient, run_id: str) -> dict[str, Any]:
    for _ in range(200):
        run: dict[str, Any] = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("done", "failed"):
            return run
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def test_run_lifecycle_returns_report_and_trace() -> None:
    client, _ = make_client()
    response = client.post("/api/runs", json={"question": "HNSW defaults?"})
    assert response.status_code == 202
    run = wait_until_finished(client, response.json()["id"])
    assert run["status"] == "done" and "## Answer" in run["report"]
    assert [(e["agent"], e["name"]) for e in run["events"]] == [("researcher", "search_docs")]
    assert client.get("/api/runs").json()[0]["id"] == run["id"]


def test_validation_and_unknown_run() -> None:
    client, _ = make_client()
    assert client.post("/api/runs", json={"question": "hi"}).status_code == 422
    assert client.post("/api/runs", json={"question": "x" * 501}).status_code == 422
    assert client.get("/api/runs/nope").status_code == 404
    assert client.get("/health").json() == {"status": "ok"}
    assert "pgvector Agent Swarm" in client.get("/").text


def test_api_key_protects_run_creation_only() -> None:
    client, _ = make_client(api_key="secret")
    body = {"question": "HNSW defaults?"}
    assert client.post("/api/runs", json=body).status_code == 401
    assert client.post("/api/runs", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    ok = client.post("/api/runs", json=body, headers={"X-API-Key": "secret"})
    assert ok.status_code == 202
    assert client.get("/api/runs").status_code == 200


def test_failing_run_is_reported_as_failed() -> None:
    def broken(question: str, with_code: bool, recorder: Recorder) -> SwarmResult:
        raise RuntimeError("model is down")

    client, _ = make_client(broken)
    run_id = client.post("/api/runs", json={"question": "HNSW defaults?"}).json()["id"]
    run = wait_until_finished(client, run_id)
    assert run["status"] == "failed" and run["error"] == "RuntimeError: model is down"


def test_too_many_pending_runs_are_rejected() -> None:
    release = threading.Event()

    def slow(question: str, with_code: bool, recorder: Recorder) -> SwarmResult:
        release.wait(5)
        return fake_runner(question, with_code, recorder)

    client, _ = make_client(slow, max_pending=1)
    first = client.post("/api/runs", json={"question": "first question"})
    assert first.status_code == 202
    assert client.post("/api/runs", json={"question": "second question"}).status_code == 429
    release.set()
    assert wait_until_finished(client, first.json()["id"])["status"] == "done"


def test_interrupted_runs_are_marked_failed_on_recovery() -> None:
    store = MemoryRunStore()
    run_id = store.create("q", True)
    store.set_status(run_id, "running")
    assert store.recover_interrupted() == 1
    run = store.get(run_id)
    assert run is not None and run["status"] == "failed"


def test_recorder_streams_events_and_survives_a_broken_sink() -> None:
    seen: list[Event] = []
    recorder = Recorder(on_event=seen.append)
    with recorder.span("verifier", "agent", "verify"):
        pass
    assert [e.agent for e in seen] == ["verifier"]

    def broken(event: Event) -> None:
        raise OSError("db down")

    with Recorder(on_event=broken).span("verifier", "agent", "verify"):
        pass  # must not raise


def test_code_generation_is_off_by_default() -> None:
    seen: list[bool] = []

    def runner(question: str, with_code: bool, recorder: Recorder) -> SwarmResult:
        seen.append(with_code)
        return fake_runner(question, with_code, recorder)

    client, _ = make_client(runner)
    run_id = client.post("/api/runs", json={"question": "HNSW defaults?"}).json()["id"]
    wait_until_finished(client, run_id)
    assert seen == [False]


def test_finished_runs_can_be_deleted_but_active_ones_cannot() -> None:
    release = threading.Event()

    def slow(question: str, with_code: bool, recorder: Recorder) -> SwarmResult:
        release.wait(5)
        return fake_runner(question, with_code, recorder)

    client, _ = make_client(slow)
    run_id = client.post("/api/runs", json={"question": "first question"}).json()["id"]
    assert client.delete(f"/api/runs/{run_id}").status_code == 409
    release.set()
    wait_until_finished(client, run_id)
    assert client.delete(f"/api/runs/{run_id}").status_code == 204
    assert client.get(f"/api/runs/{run_id}").status_code == 404
    assert client.delete(f"/api/runs/{run_id}").status_code == 404


def test_clearing_removes_finished_runs_and_respects_the_api_key() -> None:
    client, _ = make_client(api_key="secret")
    headers = {"X-API-Key": "secret"}
    for question in ("first question", "second question"):
        run_id = client.post("/api/runs", json={"question": question}, headers=headers).json()["id"]
        wait_until_finished(client, run_id)
    assert client.delete("/api/runs").status_code == 401
    assert client.delete("/api/runs", headers=headers).json() == {"deleted": 2}
    assert client.get("/api/runs").json() == []
