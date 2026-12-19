# pgvector Agent Swarm

A local, fully offline multi-agent RAG demo. A **researcher**, a **programmer** and a **verifier**
cooperate on questions about the [pgvector](https://github.com/pgvector/pgvector) documentation,
using Qwen3 served by Ollama and PostgreSQL + pgvector for retrieval.

> Status: work in progress (step 5 of 6: API, UI, Docker, CI).

## Roadmap

- [x] Project skeleton, typed settings, pluggable LLM layer (Ollama and mock backends)
- [x] Ingestion: heading-aware chunking, SQL migrations, embeddings, cited search
- [x] Agents: researcher with citations, programmer with sandboxed SQL, verifier
- [x] Evaluation set and metrics
- [x] API with persisted runs, simple web UI with execution trace
- [x] Docker and CI
- [ ] Documentation polish: architecture, results, limitations

## Quickstart

```bash
make install
make db-up                       # PostgreSQL + pgvector in Docker, port 5433
pgswarm migrate
pgswarm ingest                   # embeds data/pgvector/README.md with nomic-embed-text
pgswarm search "how do I tune an hnsw index"
pgswarm ask "What are the HNSW index parameters and their defaults?"   # runs the swarm
pgswarm serve                    # web UI and API on http://127.0.0.1:8000
```

## Docker

```bash
docker compose up --build   # UI on http://localhost:8000; Ollama must run on the host
```

The app container migrates the database, ingests the vendored README and serves the UI.
Set `PGSWARM_API_KEY` to require an `X-API-Key` header for starting runs.

## Development

```bash
make check             # lint, types, unit tests
make test-integration  # runs the DB tests against a throwaway pgswarm_test database
```

## How the swarm works

1. **Researcher** searches the docs (`search_docs`) and returns atomic claims with source ids.
2. **Programmer** writes SQL and tests it with `run_sql`: a sandbox role, its own schema, a statement
   timeout, everything rolled back. The orchestrator re-runs the final script itself.
3. **Verifier** checks every claim against the cited excerpts and fails closed.
4. **Report** is assembled deterministically: only verified claims are stated as facts.

Every agent step and tool call is recorded with timings (`--- trace ---` in the CLI output).

## Evaluation

```bash
pgswarm eval --mode retrieval   # seconds
pgswarm eval --mode verifier    # a minute or two
pgswarm eval --mode swarm       # ~15 minutes with a local 8B model
pgswarm eval                    # everything, written to docs/eval-results.md
```

The ground truth (`eval/questions.jsonl`, `eval/verifier_cases.jsonl`) is checked against the
vendored README by unit tests, so the evaluation set cannot silently drift from the documents.

## Knowledge base

The pgvector README (PostgreSQL License) is vendored in `data/pgvector/`, see `SOURCE.md` there.
