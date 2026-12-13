# pgvector Agent Swarm

A local, fully offline multi-agent RAG demo. A **researcher**, a **programmer** and a **verifier**
cooperate on questions about the [pgvector](https://github.com/pgvector/pgvector) documentation,
using Qwen3 served by Ollama and PostgreSQL + pgvector for retrieval.

> Status: work in progress (step 1 of 6: project skeleton and LLM layer).

## Roadmap

- [x] Project skeleton, typed settings, pluggable LLM layer (Ollama and mock backends)
- [ ] Ingestion: heading-aware chunking, migrations, embeddings
- [ ] Agents: researcher with citations, programmer with sandboxed SQL, verifier
- [ ] Evaluation set and metrics
- [ ] API, simple web UI with execution trace
- [ ] Docker, CI, architecture docs

## Knowledge base

The pgvector README (PostgreSQL License) is vendored in `data/pgvector/`, see `SOURCE.md` there.
