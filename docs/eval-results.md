# Evaluation results

- **Chat model:** qwen3:latest
- **Embedding model:** nomic-embed-text
- **Date:** 2026-12-13 20:09 CET
- **Knowledge base:** pgvector README (pinned, see data/pgvector/SOURCE.md)
- **Questions / verifier cases:** 24 / 20

## Retrieval

| Metric | Score |
|---|---|
| hit@1 | 11/18 (61%) |
| hit@5 | 17/18 (94%) |

## Verifier

| Metric | Score |
|---|---|
| accuracy | 20/20 (100%) |
| false accepts | 0/12 (0%) |

| expected \ verdict | supported | contradicted | unsupported |
|---|---|---|---|
| supported | 8 | 0 | 0 |
| contradicted | 0 | 7 | 0 |
| unsupported | 0 | 0 | 5 |

## End to end

| Type | Correct | Median time |
|---|---|---|
| fact | 11/12 (92%) | 7 s |
| code | 4/6 (67%) | 42 s |
| unanswerable | 6/6 (100%) | 3 s |

Runs that raised an error: 0
