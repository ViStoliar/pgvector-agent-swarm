from pgswarm.sandbox import prepare_sql


def test_create_extension_vector_becomes_idempotent() -> None:
    assert prepare_sql("create extension vector;\nSELECT 1") == (
        "CREATE EXTENSION IF NOT EXISTS vector;\nSELECT 1"
    )
    assert prepare_sql("CREATE EXTENSION IF NOT EXISTS vector;") == (
        "CREATE EXTENSION IF NOT EXISTS vector;"
    )


def test_other_sql_is_left_untouched() -> None:
    assert prepare_sql("SELECT 'create extension other'") == "SELECT 'create extension other'"
