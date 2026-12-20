"""HTTP API and the single-page web UI."""

import secrets
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from pgswarm.config import Settings, get_settings
from pgswarm.events import Recorder
from pgswarm.llm import build_embedder, build_llm
from pgswarm.retrieval import make_search
from pgswarm.runs import PgRunStore, RunStore
from pgswarm.sandbox import run_sql
from pgswarm.service import RunService
from pgswarm.swarm import SwarmResult, run_swarm

INDEX = Path(__file__).parent / "static" / "index.html"


class RunRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    with_code: bool = False  # only useful for SQL tasks


def create_app(store: RunStore, service: RunService, api_key: str | None = None) -> FastAPI:
    app = FastAPI(title="pgvector Agent Swarm", docs_url="/api/docs", redoc_url=None)

    def check_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
        if api_key and not secrets.compare_digest(x_api_key or "", api_key):
            raise HTTPException(401, "Invalid or missing API key")

    @app.post("/api/runs", status_code=202, dependencies=[Depends(check_key)])
    def create_run(request: RunRequest) -> dict[str, str]:
        run_id = service.submit(request.question.strip(), request.with_code)
        if run_id is None:
            raise HTTPException(429, "Too many pending runs, try again shortly")
        return {"id": run_id}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        run = store.get(run_id)
        if run is None:
            raise HTTPException(404, "Run not found")
        return run

    @app.get("/api/runs")
    def recent_runs() -> list[dict[str, Any]]:
        return store.recent()

    @app.delete("/api/runs/{run_id}", status_code=204, dependencies=[Depends(check_key)])
    def delete_run(run_id: str) -> None:
        run = store.get(run_id)
        if run is None:
            raise HTTPException(404, "Run not found")
        if run["status"] in ("queued", "running"):
            raise HTTPException(409, "Run is still in progress")
        store.delete(run_id)

    @app.delete("/api/runs", dependencies=[Depends(check_key)])
    def clear_runs() -> dict[str, int]:
        return {"deleted": store.clear()}  # finished runs only

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(INDEX)

    return app


def create_default_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    store = PgRunStore(settings.database_url)
    store.recover_interrupted()  # runs that were in flight when the server stopped
    llm = build_llm(settings)
    verifier_llm = build_llm(settings, think=settings.verifier_think)
    search = make_search(settings.database_url, build_embedder(settings))

    def runner(question: str, with_code: bool, recorder: Recorder) -> SwarmResult:
        return run_swarm(
            question,
            llm=llm,
            verifier_llm=verifier_llm,
            search=search,
            sandbox=lambda sql: run_sql(settings.sandbox_database_url, sql),
            max_steps=settings.max_agent_steps,
            with_code=with_code,
            recorder=recorder,
        )

    return create_app(store, RunService(store, runner), settings.api_key)
