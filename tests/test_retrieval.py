from pgswarm.db import vector_literal
from pgswarm.llm import MockLLM
from pgswarm.retrieval import Hit


def test_vector_literal() -> None:
    assert vector_literal([1.0, 2.5]) == "[1.0,2.5]"


def test_hit_citation() -> None:
    hit = Hit("pgvector README", "HNSW > Index Options", 3, "text", 0.1)
    assert hit.citation == "pgvector README > HNSW > Index Options"


def test_mock_embeddings_are_deterministic_unit_vectors() -> None:
    llm = MockLLM(dim=16)
    first, second = llm.embed("hnsw"), llm.embed("hnsw")
    assert first == second and len(first) == 16
    assert abs(sum(x * x for x in first) - 1.0) < 1e-9
    assert llm.embed("ivfflat") != first
