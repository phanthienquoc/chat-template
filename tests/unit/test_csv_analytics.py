import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.ports.interfaces import LlmResult
from rag_query_api.analytics import CsvAnalyticsHandler, DatasetDefinition, PostgresDatasetResolver


class StubLlm:
    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []

    async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        self.prompts.append(prompt)
        return LlmResult(text=self.responses.pop(0), model="stub")


class StubSqlStore:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    async def fetch_readonly(
        self, statement, parameters, *, tenant, allowed_datasets, allowed_tables, max_rows=200
    ):
        self.calls.append((statement, tenant.tenant_id, allowed_datasets, allowed_tables, max_rows))
        return self.rows


class StubDatasetResolver:
    async def resolve(self, tenant):
        assert tenant.tenant_id == "tenant-a"
        return [
            DatasetDefinition(
                dataset_id="sales-dataset",
                display_name="Sales CSV",
                table_name="sales",
                columns=("order_id", "amount", "region"),
            )
        ]


def tenant():
    return TenantContext(
        issuer="issuer", subject="user-a", tenant_id="tenant-a",
        audience="mcp", scopes=frozenset({"rag:read"}),
    )


@pytest.mark.asyncio
async def test_csv_analytics_generates_guarded_sql_and_citations():
    llm = StubLlm([
        "```sql\nSELECT region, SUM(amount) AS total FROM sales GROUP BY region\n```",
        "West generated 1200 in sales.",
    ])
    store = StubSqlStore([{"region": "West", "total": 1200, "row_id": "row-9"}])
    handler = CsvAnalyticsHandler(
        llm=llm, sql_store=store, dataset_resolver=StubDatasetResolver()
    )

    answer, citations = await handler.run("Total sales by region", tenant=tenant(), filters={})

    assert "West generated 1200" in answer
    assert "LIMIT 200" in store.calls[0][0].upper()
    assert store.calls[0][1] == "tenant-a"
    assert store.calls[0][2] == frozenset({"sales-dataset"})
    assert store.calls[0][3] == frozenset({"sales"})
    assert citations[0].dataset == "sales-dataset"
    assert citations[0].row_id == "row-9"


@pytest.mark.asyncio
async def test_csv_analytics_rejects_sql_injection_before_database_call():
    llm = StubLlm(["SELECT * FROM sales; DROP TABLE sales"])
    store = StubSqlStore([])
    handler = CsvAnalyticsHandler(
        llm=llm, sql_store=store, dataset_resolver=StubDatasetResolver()
    )

    from rag_core.sql.guard import SqlGuardError

    with pytest.raises(SqlGuardError):
        await handler.run("Show sales", tenant=tenant(), filters={})
    assert store.calls == []


@pytest.mark.asyncio
async def test_csv_analytics_returns_no_dataset_message_without_llm_calls():
    class EmptyResolver:
        async def resolve(self, tenant):
            return []

    llm = StubLlm([])
    store = StubSqlStore([])
    handler = CsvAnalyticsHandler(llm=llm, sql_store=store, dataset_resolver=EmptyResolver())

    answer, citations = await handler.run("Total sales", tenant=tenant(), filters={})
    assert "No accessible CSV datasets" in answer
    assert citations == ()
    assert llm.prompts == []



def test_postgres_dataset_resolver_applies_owner_user_group_and_public_acl():
    groups = frozenset({"finance"})
    base = {
        "owner_id": "owner-1",
        "visibility": "private",
        "allowed_users": [],
        "allowed_groups": [],
    }
    assert PostgresDatasetResolver._can_access(
        {**base, "owner_id": "user-a"},
        principal_id="user-a",
        groups=groups,
    )
    assert PostgresDatasetResolver._can_access(
        {**base, "allowed_users": ["user-a"]},
        principal_id="user-a",
        groups=groups,
    )
    assert PostgresDatasetResolver._can_access(
        {**base, "visibility": "group", "allowed_groups": ["finance"]},
        principal_id="user-a",
        groups=groups,
    )
    assert PostgresDatasetResolver._can_access(
        {**base, "visibility": "org_public"},
        principal_id="user-a",
        groups=groups,
    )
    assert not PostgresDatasetResolver._can_access(
        base,
        principal_id="user-a",
        groups=groups,
    )


def test_postgres_dataset_resolver_rejects_unsafe_registry_identifiers():
    valid = {
        "dataset_id": "doc-1",
        "display_name": "Sales.csv",
        "table_name": "csv_dataset_abc123",
        "allowed_columns": ["order_id", "amount"],
    }
    assert PostgresDatasetResolver._to_definition(valid) == DatasetDefinition(
        dataset_id="doc-1",
        display_name="Sales.csv",
        table_name="csv_dataset_abc123",
        columns=("order_id", "amount"),
    )
    assert PostgresDatasetResolver._to_definition(
        {**valid, "table_name": "sales; DROP TABLE tenants"}
    ) is None
    assert PostgresDatasetResolver._to_definition(
        {**valid, "allowed_columns": ["amount;SELECT"]}
    ) is None
