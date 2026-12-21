import os
from decimal import Decimal
from uuid import uuid4

import pytest
from psycopg import AsyncConnection, errors, sql
from psycopg.rows import dict_row

from rag_core.chunking.csv import CsvColumn, CsvSchema
from rag_ingest_worker.csv_dataset import CsvDatasetLoader, _dataset_names
from rag_query_api.analytics import PostgresDatasetResolver


DATABASE_URL = os.getenv("RAG_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="set RAG_TEST_DATABASE_URL to a disposable PostgreSQL database with migrations applied",
)


def schema():
    return CsvSchema(
        dataset_name="sales",
        primary_key="order_id",
        columns={
            "order_id": CsvColumn(data_type="string", required=True),
            "amount": CsvColumn(data_type="number", required=True),
            "customer_email": CsvColumn(data_type="string", pii=True),
        },
    )


async def provision_document(tenant_id: str, doc_id: str) -> None:
    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "INSERT INTO tenants (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING",
                (tenant_id,),
            )
            await connection.execute(
                """
                INSERT INTO documents (
                    tenant_id, doc_id, owner_id, filename, source_type
                ) VALUES (%s, %s, %s, %s, 'csv')
                """,
                (tenant_id, doc_id, "integration-user", "sales.csv"),
            )


async def read_view(tenant_id: str, dataset_id: str, view_name: str):
    async with await AsyncConnection.connect(
        DATABASE_URL or "", row_factory=dict_row
    ) as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "SELECT set_config('app.allowed_datasets', %s, true)", (dataset_id,)
            )
            await connection.execute("SET LOCAL ROLE rag_readonly")
            cursor = await connection.execute(
                sql.SQL("SELECT * FROM {}").format(sql.Identifier("public", view_name))
            )
            return await cursor.fetchall()


@pytest.mark.asyncio
async def test_postgres_loader_masks_pii_and_isolates_tenants():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    await provision_document(tenant_id, doc_id)
    loader = CsvDatasetLoader(database_url=DATABASE_URL or "")
    result = await loader.load(
        "order_id,amount,customer_email\nA-1,10.50,private@example.test\n",
        schema(),
        tenant_id=tenant_id,
        dataset_id=doc_id,
        doc_id=doc_id,
        owner_id="integration-user",
        visibility="private",
        schema_version="v1",
    )

    rows = await read_view(tenant_id, doc_id, result.table_name)
    assert len(rows) == 1
    assert rows[0]["order_id"] == "A-1"
    assert rows[0]["amount"] == Decimal("10.50")
    assert rows[0]["customer_email"] is None

    other_tenant_rows = await read_view(f"other-{uuid4().hex}", doc_id, result.table_name)
    assert other_tenant_rows == []

    # A different dataset allowlist must not reveal rows from this tenant's dataset.
    other_dataset_rows = await read_view(tenant_id, f"not-{doc_id}", result.table_name)
    assert other_dataset_rows == []


@pytest.mark.asyncio
async def test_postgres_loader_rolls_back_dataset_replacement_on_registry_failure():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    await provision_document(tenant_id, doc_id)
    loader = CsvDatasetLoader(database_url=DATABASE_URL or "")
    original = "order_id,amount,customer_email\nA-1,10.50,private@example.test\n"
    result = await loader.load(
        original,
        schema(),
        tenant_id=tenant_id,
        dataset_id=doc_id,
        doc_id=doc_id,
        owner_id="integration-user",
        visibility="private",
        schema_version="v1",
    )

    with pytest.raises(errors.ForeignKeyViolation):
        await loader.load(
            "order_id,amount,customer_email\nA-2,20,another@example.test\n",
            schema(),
            tenant_id=tenant_id,
            dataset_id=doc_id,
            doc_id=f"missing-{uuid4().hex}",
            owner_id="integration-user",
            visibility="private",
            schema_version="v1",
        )

    rows = await read_view(tenant_id, doc_id, result.table_name)
    assert [row["order_id"] for row in rows] == ["A-1"]


@pytest.mark.asyncio
async def test_postgres_loader_does_not_grant_base_table_to_readonly_role():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    await provision_document(tenant_id, doc_id)
    loader = CsvDatasetLoader(database_url=DATABASE_URL or "")
    await loader.load(
        "order_id,amount,customer_email\nA-1,10,private@example.test\n",
        schema(),
        tenant_id=tenant_id,
        dataset_id=doc_id,
        doc_id=doc_id,
        owner_id="integration-user",
        visibility="private",
        schema_version="v1",
    )
    base_table, _, _ = _dataset_names(tenant_id, doc_id)

    async with await AsyncConnection.connect(DATABASE_URL or "") as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            await connection.execute(
                "SELECT set_config('app.allowed_datasets', %s, true)", (doc_id,)
            )
            await connection.execute("SET LOCAL ROLE rag_readonly")
            with pytest.raises(errors.InsufficientPrivilege):
                await connection.execute(
                    sql.SQL("SELECT * FROM {}").format(
                        sql.Identifier("public", base_table)
                    )
                )



class StubAclResolver:
    async def resolve(self, tenant_id, principal_id):
        from rag_contracts.ports.interfaces import AclSnapshot

        return AclSnapshot(groups=frozenset({"finance"}), acl_version=1)

    async def can_access(self, tenant_id, principal_id, doc_id):
        return principal_id == "finance-user"


@pytest.mark.asyncio
async def test_postgres_dataset_resolver_lists_only_acl_accessible_masked_views():
    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    await provision_document(tenant_id, doc_id)
    loader = CsvDatasetLoader(database_url=DATABASE_URL or "")
    await loader.load(
        "order_id,amount,customer_email\nA-1,10,private@example.test\n",
        schema(),
        tenant_id=tenant_id,
        dataset_id=doc_id,
        doc_id=doc_id,
        owner_id="owner-1",
        visibility="group",
        allowed_groups=("finance",),
        schema_version="v1",
    )
    resolver = PostgresDatasetResolver(
        database_url=DATABASE_URL or "",
        acl_resolver=StubAclResolver(),
    )
    visible = await resolver.resolve(
        TenantContext(
            issuer="issuer",
            subject="finance-user",
            tenant_id=tenant_id,
            audience="query-api",
            scopes=frozenset({"rag:read"}),
        )
    )
    assert len(visible) == 1
    assert visible[0].dataset_id == doc_id
    assert visible[0].table_name.startswith("csv_dataset_")
    assert "customer_email" not in visible[0].columns
