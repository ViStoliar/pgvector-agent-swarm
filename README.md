# pgvector Agent Swarm

A local, fully offline multi-agent RAG demo. A **researcher**, a **programmer** and a **verifier**
cooperate on questions about the [pgvector](https://github.com/pgvector/pgvector) documentation,
using Qwen3 served by Ollama and PostgreSQL + pgvector for retrieval.

> Status: work in progress (step 4 of 6: evaluation).

## Roadmap

- [x] Project skeleton, typed settings, pluggable LLM layer (Ollama and mock backends)
- [x] Ingestion: heading-aware chunking, SQL migrations, embeddings, cited search
- [x] Agents: researcher with citations, programmer with sandboxed SQL, verifier
- [x] Evaluation set and metrics
- [ ] API, simple web UI with execution trace
- [ ] Docker, CI, architecture docs

## Quickstart

```bash
make install
make db-up                       # PostgreSQL + pgvector in Docker, port 5433
pgswarm migrate
pgswarm ingest                   # embeds data/pgvector/README.md with nomic-embed-text
pgswarm search "how do I tune an hnsw index"
pgswarm ask "What are the HNSW index parameters and their defaults?"   # runs the swarm
```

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
