# Evaluation results

- **Chat model:** qwen3:latest
- **Embedding model:** nomic-embed-text
- **Date:** 2026-12-13 20:26 CET
- **Knowledge base:** pgvector README (pinned, see data/pgvector/SOURCE.md)
- **Questions / verifier cases:** 24 / 20

## End to end

| Type | Correct | Median time |
|---|---|---|
| fact | 33/36 (92%) | 7 s |
| code | 15/18 (83%) | 22 s |

Runs per question: 3
Questions not always answered correctly: f08 (0/3), c04 (2/3), c05 (2/3), c06 (2/3)

Runs that raised an error: 2
- c05: OperationalError: consuming input failed: server closed the connection unexpectedly
	This probably means the server terminated abnormally
	before or while processing the request.
- c06: OperationalError: the connection is closed
