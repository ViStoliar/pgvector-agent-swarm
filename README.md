# pgvector Agent Swarm

A fully local multi-agent RAG system that **only states what it can verify**. Three agents (researcher, programmer, verifier) answer questions about the [pgvector](https://github.com/pgvector/pgvector) documentation using Qwen3 served by Ollama and PostgreSQL + pgvector. Every claim in the final report is checked against the excerpt it cites, and every generated SQL script is executed in an isolated sandbox.

It is also a small study in measuring an LLM system instead of trusting it: the repository ships an evaluation harness, its results, and an honest list of where the system still fails.

## What it does

Ask a question or give a task, for example *"What are the HNSW index parameters and their defaults?"* or *"Write SQL that creates an HNSW index with cosine distance on a 3-dimensional vector column and returns the 5 nearest neighbors."*

1. **Researcher** searches the documentation (`search_docs`) and returns atomic claims, each with source ids.
2. **Programmer** (optional: tick the SQL checkbox in the UI or pass `--code` to `pgswarm ask`) writes a PostgreSQL script. The orchestrator runs it in a sandbox, feeds errors back for up to two repairs, and rejects scripts that only `SELECT` constants.
3. **Verifier** compares every claim with its cited excerpt and also judges whether the claim answers the question. It fails closed: anything it cannot confirm is reported as not verified.
4. **Report** is assembled by code, not by a model. Only verified claims appear as facts.

Every agent step and tool call is recorded with timings and shown in the web UI as an execution trace.

### Example (real run, abridged)

````markdown
# Write SQL that creates an HNSW index with cosine distance on a 3-dimensional vector column and returns the 5 nearest neighbors.

## Answer
- CREATE INDEX ON items USING hnsw (embedding vector_cosine_ops); SELECT * FROM items ORDER BY embedding <=> '[3,1,2]' LIMIT 5; [S1, S2]

## Code (executed successfully)
```sql
CREATE TABLE items (id SERIAL PRIMARY KEY, embedding vector(3));
INSERT INTO items (embedding) VALUES ('[1,2,3]'), ('[4,5,6]'), ('[7,8,9]'), ('[10,11,12]'), ('[13,14,15]');
CREATE INDEX ON items USING hnsw (embedding vector_cosine_ops);
SELECT * FROM items ORDER BY embedding <=> '[3,1,2]' LIMIT 5;
```

## Sources
- [S1] pgvector README > HNSW
- [S2] pgvector README > Querying
````

### Example: a wrong claim stopped by the verifier (real run, abridged)

With the fictional text `data/demo/lighthouse.md` ingested (`pgswarm ingest data/demo/lighthouse.md --source "Lighthouse demo"`, questions in `data/demo/questions.md`), *"How tall is the Eiffel Tower?"* is out of scope. The researcher still attached the lighthouse's height to the Eiffel Tower. The verifier rejected the claim, so it never reached the answer:

````markdown
# How tall is the Eiffel Tower?

## Answer
Insufficient verified evidence in the documentation.

## Not verified
- The Eiffel Tower is 32 meters tall. (unsupported: The excerpts describe a lighthouse's height, not the Eiffel Tower's.)
````

## Architecture

```mermaid
flowchart LR
    Q[Question] --> R[Researcher]
    R -- search_docs --> DB[(PostgreSQL + pgvector)]
    R -- claims + source ids --> P[Programmer]
    P -- run_sql --> SB[(Sandbox role, rolled back)]
    R --> V[Verifier]
    P --> V
    V --> REP[Report: verified claims only]
    O[Orchestrator] -. prefetch, re-run SQL, repair .-> R
    O -.-> P
```

| Concern | Where |
|---|---|
| Orchestration (prefetch search, SQL re-run and repair loop) | `src/pgswarm/swarm.py` |
| Agent roles and structured outputs | `src/pgswarm/roles.py`, `agent_loop.py`, `prompts.py` |
| Tools and the source registry (`S1`, `S2`, …) | `src/pgswarm/tools.py` |
| Isolated SQL execution | `src/pgswarm/sandbox.py`, `migrations/0002_sandbox.sql` |
| Heading-aware chunking, idempotent ingestion | `src/pgswarm/ingest/` |
| Web API, persisted runs, UI | `api.py`, `service.py`, `runs.py`, `static/index.html` |
| Evaluation harness | `src/pgswarm/evaluation.py`, `eval/` |

## Quickstart

Prerequisites: Docker, and [Ollama](https://ollama.com) on the host with the models pulled:

```bash
ollama pull qwen3
ollama pull nomic-embed-text
```

**Everything in Docker** (UI on http://localhost:8000):

```bash
docker compose up --build
```

The app container migrates the database, ingests the vendored README and serves the UI. Set `PGSWARM_API_KEY` to require an `X-API-Key` header for starting runs.

**Local development** (Python 3.12+):

```bash
python -m venv .venv && source .venv/bin/activate
make install
make db-up                       # PostgreSQL + pgvector on port 5433
pgswarm migrate && pgswarm ingest
pgswarm ask "What are the HNSW index parameters and their defaults?"
pgswarm serve                    # web UI and API on http://127.0.0.1:8000
```

## Evaluation

The evaluation set (`eval/questions.jsonl`, `eval/verifier_cases.jsonl`) was written against the vendored README, and unit tests check that every piece of ground truth appears verbatim in that document. Results are stored in `docs/eval-results.json`, merged across partial runs, and rendered to [docs/eval-results.md](docs/eval-results.md). The table below is generated from those files by `make readme-results`.

<!-- results:start -->
| Check | Result | Measured |
|---|---|---|
| Retrieval hit@1 / hit@5 | 11/18 (61%) / 17/18 (94%) | 2026-12-20 16:46 CET, embedding model nomic-embed-text |
| Verifier accuracy | 24/25 (96%) | 2026-12-20 10:33 CET, chat model qwen3:latest, verifier thinking on |
| Verifier false accepts | 1/17 (6%) | 2026-12-20 10:33 CET, chat model qwen3:latest, verifier thinking on |
| End to end: fact questions answered correctly | 33/36 (92%) | 2026-12-20 16:45 CET, chat model qwen3:latest, 3 run(s) per question, types: fact, code, unanswerable |
| End to end: code tasks that run and match | 17/18 (94%) | 2026-12-20 16:45 CET, chat model qwen3:latest, 3 run(s) per question, types: fact, code, unanswerable |
| End to end: out-of-scope questions refused | 18/18 (100%) | 2026-12-20 16:45 CET, chat model qwen3:latest, 3 run(s) per question, types: fact, code, unanswerable |
<!-- results:end -->

What is measured:

- **Retrieval:** is the expected section among the top 1 / top 5 hits, for 18 fact and code questions.
- **Verifier:** 25 hand-written claim/excerpt pairs: supported, contradicted (changed numbers or operators), unsupported (not in the excerpt) and irrelevant (true but does not answer the question). *False accepts* are wrong claims the verifier called supported, the dangerous error.
- **End to end:** 12 fact questions, 6 code tasks (the script must run in the sandbox and contain the expected constructs) and 6 out-of-scope questions the system must refuse. Each question can be run several times because a local 8B model is not deterministic.

**Verifier thinking mode.** Qwen3's thinking mode is on for the verifier only (`PGSWARM_VERIFIER_THINK`), measured on the same 25 cases (the first two rows on 2026-12-15, the last row on 2026-12-20; one run each, so a one-case difference is within noise):

| Verifier | Accuracy | False accepts | Irrelevant claims caught | Time per claim |
|---|---|---|---|---|
| thinking off | 80% (20/25) | 29% (5/17) | 0/5 | ~2-3 s |
| thinking on | 92% (23/25) | 12% (2/17) | 3/5 | ~30 s |
| thinking on + structured output (default) | 96% (24/25) | 6% (1/17) | 4/5 | ~15-30 s |

On the 20 simpler cases (supported, contradicted, unsupported) both configurations were perfect, so the difference comes entirely from the relevance cases.

Reproduce:

```bash
pgswarm eval --mode retrieval
pgswarm eval --mode verifier
caffeinate -i pgswarm eval --mode swarm --repeat 3   # long; caffeinate keeps a Mac awake (macOS)
make readme-results
```

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Retrieval first: the orchestrator always runs one search before the researcher answers | In testing, the 8B model sometimes skipped the search tool entirely on task-phrased questions and refused to answer | One extra search per run |
| The report is assembled by code, not by a reporter agent | An earlier prototype's reporter presented proposals as completed work | The wording of the report is fixed and plain |
| The verifier fails closed, with deterministic checks first | A claim without a valid source never reaches the model | Occasional over-rejection |
| Orchestrator re-runs the final SQL and rejects scripts that create nothing | The model did not call the sandbox tool by itself, and a `SELECT 16` "demo" executes fine but proves nothing | The programmer's own tool use is largely redundant |
| Sandbox is a separate login role with its own schema, a statement timeout and a rollback | `SET ROLE` can be reverted by the SQL itself, a separate login cannot | Dev credentials in a migration (see limitations) |
| The sandbox rejects `BEGIN`/`COMMIT`/`ROLLBACK` | An evaluation run left a table behind in the sandbox after a model-written `COMMIT`, which likely made later code tasks fail with `already exists`. After the guard, the sandbox schema was empty after a full run | `DO` blocks are rejected as well |
| Raw SQL migrations instead of Alembic | Three tables and no ORM | No downgrade scripts |
| A fresh database connection per search | A long evaluation run lost its single connection mid-way | Slightly more overhead |
| Everything local: Ollama, no external APIs | Reproducible, private, free to run | A small model limits quality |

## Known limitations

- **The verifier is not reliable on subtle cases.** With thinking on it caught 3 of 5 true-but-irrelevant claims. A known failure is the evaluation question *"maximum number of dimensions of a vector column that can be indexed"*: the system answers 16,000 (the storage limit, from `Vector Type`) instead of 2,000 (the index limit) and the verifier accepts it, because the cited excerpt never mentions indexing.
- **The researcher can misattribute facts**, for example attaching a number from a similar-looking excerpt to a different subject. In the run above the verifier caught it; the verifier is the last line of defense, not the first.
- **The evaluation set is small and written by the author,** not independent. Some fact questions resemble examples used during development, so the numbers are an indicator, not a benchmark. Retrieval hit@1 is only about 60%; the answer is usually in the top five.
- **Results vary between runs.** Single results are noisy; the harness supports repeats for that reason.
- **One document.** The knowledge base is the pgvector README; nothing here shows behavior on large or messy corpora.
- **Claims are sometimes code snippets** rather than statements, which makes the "Answer" section less readable.
- **Latency:** with the verifier's thinking mode on, a question takes roughly one to two minutes on an Apple-silicon Mac with `qwen3:latest` (5.2 GB). Set `PGSWARM_VERIFIER_THINK=false` for a faster, less careful verifier.
- **Occasional request timeouts.** With thinking mode on, a single model request can exceed the 300 s timeout (seen on one code task in two evaluation runs); the run is then recorded as an error instead of being retried.
- **Not hardened for multi-tenant use.** The sandbox role cannot read application tables and every script is rolled back, but its credentials are development defaults, resource use is bounded only by a statement timeout, and the API has one optional key, an in-process queue and runs one job at a time.

## Development

```bash
make check             # lint, types, unit tests
make test-integration  # database tests against a throwaway pgswarm_test database
```

CI (GitHub Actions) runs lint, type checks, tests, the integration tests against PostgreSQL with pgvector, and a Docker build.

## License

MIT, see [LICENSE](LICENSE). The pgvector documentation in `data/pgvector/` is under the PostgreSQL License, see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). No model weights are distributed.
