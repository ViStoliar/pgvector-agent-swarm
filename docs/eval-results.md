# Evaluation results

- **Knowledge base:** pgvector README (pinned, see data/pgvector/SOURCE.md)
- **Questions / verifier cases:** 24 / 25

## Retrieval

_Measured: 2026-12-15 20:04 CET, embedding model nomic-embed-text_

| Metric | Score |
|---|---|
| hit@1 | 11/18 (61%) |
| hit@5 | 17/18 (94%) |

## Verifier

_Measured: 2026-12-15 20:21 CET, chat model qwen3:latest, verifier thinking on_

| Metric | Score |
|---|---|
| accuracy | 23/25 (92%) |
| false accepts | 2/17 (12%) |

| expected \ verdict | supported | contradicted | unsupported | irrelevant |
|---|---|---|---|---|
| supported | 8 | 0 | 0 | 0 |
| contradicted | 0 | 7 | 0 | 0 |
| unsupported | 0 | 0 | 5 | 0 |
| irrelevant | 2 | 0 | 0 | 3 |

## End to end

_Measured: 2026-12-15 20:58 CET, chat model qwen3:latest, 3 run(s) per question, types: fact, code_

| Type | Correct | Median time |
|---|---|---|
| fact | 33/36 (92%) | 16 s |
| code | 10/18 (56%) | 55 s |

Runs per question: 3
Questions not always answered correctly: f08 (0/3), c01 (2/3), c03 (1/3), c04 (2/3), c05 (1/3), c06 (1/3)

Runs that raised an error: 1
- c03: LLMError: Ollama request to /api/chat failed: timed out
