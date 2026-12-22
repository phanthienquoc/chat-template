import pytest

from rag_core.sql.guard import SqlGuardError, guard_readonly_sql


ALLOWED = frozenset({"sales"})


def test_select_is_allowed_and_limit_is_injected():
    result = guard_readonly_sql("SELECT region, SUM(amount) FROM sales GROUP BY region", allowed_tables=ALLOWED)
    assert "LIMIT 200" in result.upper()


def test_limit_is_capped():
    result = guard_readonly_sql("SELECT * FROM sales LIMIT 1000", allowed_tables=ALLOWED)
    assert "LIMIT 200" in result.upper()


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM sales",
        "UPDATE sales SET amount = 0",
        "SELECT * FROM sales; DROP TABLE sales",
        "SELECT * FROM another_tenant_table",
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT * FROM public.sales",
        "SELECT * FROM sales FOR UPDATE",
        "SELECT * FROM sales WHERE pg_sleep(10) IS NULL",
        "SELECT current_setting('app.tenant_id') FROM sales",
        "SELECT * FROM sales CROSS JOIN LATERAL generate_series(1, 100) AS generated",
        "WITH removed AS (DELETE FROM sales RETURNING *) SELECT * FROM removed",
        "SELECT * FROM sales LIMIT ALL",
        "SELECT nextval('invoice_seq') FROM sales",
        "SELECT * FROM sales WHERE id = nextval('invoice_seq')",
        "SELECT * FROM sales WHERE id IN (SELECT nextval('invoice_seq') FROM sales)",
        "WITH seq AS (SELECT nextval('invoice_seq') AS id FROM sales) SELECT * FROM seq",
        "SELECT setval('invoice_seq', 1) FROM sales",
        "SELECT pg_advisory_lock(42) FROM sales",
        "SELECT * FROM sales; SELECT 1",
    ],
)
def test_unsafe_sql_is_rejected(statement):
    with pytest.raises(SqlGuardError):
        guard_readonly_sql(statement, allowed_tables=ALLOWED)


def test_limit_must_be_literal_positive_integer():
    with pytest.raises(SqlGuardError):
        guard_readonly_sql("SELECT * FROM sales LIMIT -1", allowed_tables=ALLOWED)
