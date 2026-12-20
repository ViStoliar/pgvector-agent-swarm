# Evaluation results

- **Knowledge base:** pgvector README (pinned, see data/pgvector/SOURCE.md)
- **Questions / verifier cases:** 24 / 25

## Retrieval

_Measured: 2026-12-20 16:46 CET, embedding model nomic-embed-text_

| Metric | Score |
|---|---|
| hit@1 | 11/18 (61%) |
| hit@5 | 17/18 (94%) |

## Verifier

_Measured: 2026-12-20 10:33 CET, chat model qwen3:latest, verifier thinking on_

| Metric | Score |
|---|---|
| accuracy | 24/25 (96%) |
| false accepts | 1/17 (6%) |

| expected \ verdict | supported | contradicted | unsupported | irrelevant |
|---|---|---|---|---|
| supported | 8 | 0 | 0 | 0 |
| contradicted | 0 | 7 | 0 | 0 |
| unsupported | 0 | 0 | 5 | 0 |
| irrelevant | 1 | 0 | 0 | 4 |

## End to end

_Measured: 2026-12-20 16:45 CET, chat model qwen3:latest, 3 run(s) per question, types: fact, code, unanswerable_

| Type | Correct | Median time |
|---|---|---|
| fact | 33/36 (92%) | 16 s |
| code | 17/18 (94%) | 47 s |
| unanswerable | 18/18 (100%) | 3 s |

Runs per question: 3
Questions not always answered correctly: f08 (0/3), c03 (2/3)

Runs that raised an error: 1
- c03: LLMError: Ollama request to /api/chat failed: timed out
