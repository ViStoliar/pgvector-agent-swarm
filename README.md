# pgvector Agent Swarm

A local, fully offline multi-agent RAG demo. A **researcher**, a **programmer** and a **verifier**
cooperate on questions about the [pgvector](https://github.com/pgvector/pgvector) documentation,
using Qwen3 served by Ollama and PostgreSQL + pgvector for retrieval.

> Status: work in progress (step 2 of 6: ingestion and retrieval).

## Roadmap

- [x] Project skeleton, typed settings, pluggable LLM layer (Ollama and mock backends)
- [x] Ingestion: heading-aware chunking, SQL migrations, embeddings, cited search
- [ ] Agents: researcher with citations, programmer with sandboxed SQL, verifier
- [ ] Evaluation set and metrics
- [ ] API, simple web UI with execution trace
- [ ] Docker, CI, architecture docs

## Quickstart

```bash
make install
make db-up                       # PostgreSQL + pgvector in Docker, port 5433
pgswarm migrate
pgswarm ingest                   # embeds data/pgvector/README.md with nomic-embed-text
pgswarm search "how do I tune an hnsw index"
```

## Knowledge base

The pgvector README (PostgreSQL License) is vendored in `data/pgvector/`, see `SOURCE.md` there.
