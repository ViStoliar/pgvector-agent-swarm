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


def test_transaction_control_is_rejected_before_any_connection() -> None:
    from pgswarm.sandbox import run_sql

    for script in ("BEGIN;\nCREATE TABLE t (a int);\nCOMMIT;", "SELECT 1; commit", "ROLLBACK;"):
        result = run_sql("postgresql://nobody@127.0.0.1:1/none", script)
        assert not result.ok and result.error is not None and "Transaction control" in result.error


def test_ordinary_sql_is_not_mistaken_for_transaction_control() -> None:
    from pgswarm.sandbox import _TRANSACTION_CONTROL

    script = "CREATE TABLE t (a int);\nSELECT CASE WHEN a > 1 THEN 1 END FROM t;"
    assert _TRANSACTION_CONTROL.search(script) is None
