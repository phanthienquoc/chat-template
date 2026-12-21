from __future__ import annotations

import os
from uuid import uuid4

import pytest
from psycopg import AsyncConnection, sql
from psycopg.errors import InsufficientPrivilege

from rag_core.chunking.csv import CsvColumn, CsvSchema
from rag_ingest_worker.csv_dataset_loader import PostgresCsvDatasetLoader, _dataset_names


DATABASE_URL = os.getenv("RAG_TEST_DATABASE_URL")


@pytest.mark.asyncio
@pytest.mark.skipif(not DATABASE_URL, reason="RAG_TEST_DATABASE_URL is required")
async def test_postgres_csv_view_masks_pii_and_enforces_tenant_rls():
    assert DATABASE_URL is not None
    tenant_id = f"test-{uuid4().hex}"
    other_tenant_id = f"test-{uuid4().hex}"
    dataset_id = f"dataset-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    data_table, view_name, _ = _dataset_names(tenant_id, dataset_id)
    schema = CsvSchema(
        dataset_name="customers",
        primary_key="customer_id",
        columns={
            "customer_id": CsvColumn(required=True),
            "name": CsvColumn(required=True),
            "email": CsvColumn(pii=True),
        },
    )

    async with await AsyncConnection.connect(DATABASE_URL) as admin:
        try:
            async with admin.transaction():
                await admin.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (tenant_id,),
                )
                await admin.execute(
                    "INSERT INTO tenants (tenant_id) VALUES (%s)",
                    (tenant_id,),
                )
                await admin.execute(
                    """
                    INSERT INTO documents (tenant_id, doc_id, owner_id, filename, source_type)
                    VALUES (%s, %s, %s, %s, 'csv')
                    """,
                    (tenant_id, doc_id, "integration-user", "customers.csv"),
                )

            async with admin.transaction():
                await admin.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (other_tenant_id,),
                )
                await admin.execute(
                    "INSERT INTO tenants (tenant_id) VALUES (%s)",
                    (other_tenant_id,),
                )

            await PostgresCsvDatasetLoader(database_url=DATABASE_URL).load(
                "customer_id,name,email\nC-1,Ada,ada@example.test\n",
                schema,
                tenant_id=tenant_id,
                dataset_id=dataset_id,
                doc_id=doc_id,
                owner_id="integration-user",
                visibility="private",
                schema_version="v1",
            )

            async with admin.transaction():
                await admin.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (tenant_id,),
                )
                await admin.execute(
                    "SELECT set_config('app.allowed_datasets', %s, true)",
                    (dataset_id,),
                )
                await admin.execute("SET LOCAL ROLE rag_readonly")
                cursor = await admin.execute(
                    sql.SQL("SELECT customer_id, email FROM {}").format(
                        sql.Identifier(view_name)
                    )
                )
                row = await cursor.fetchone()
                assert row == ("C-1", None)
                with pytest.raises(InsufficientPrivilege):
                    async with admin.transaction():
                        await admin.execute(
                            sql.SQL("SELECT * FROM {}").format(sql.Identifier(data_table))
                        )

            async with admin.transaction():
                await admin.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (other_tenant_id,),
                )
                await admin.execute(
                    "SELECT set_config('app.allowed_datasets', %s, true)",
                    (dataset_id,),
                )
                await admin.execute("SET LOCAL ROLE rag_readonly")
                cursor = await admin.execute(
                    sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(view_name))
                )
                assert (await cursor.fetchone())[0] == 0
        finally:
            async with admin.transaction():
                await admin.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (tenant_id,),
                )
                await admin.execute(
                    "DELETE FROM csv_datasets WHERE tenant_id = %s AND dataset_id = %s",
                    (tenant_id, dataset_id),
                )
                await admin.execute(
                    sql.SQL("DROP VIEW IF EXISTS {}").format(sql.Identifier(view_name))
                )
                await admin.execute(
                    sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(data_table))
                )
                await admin.execute(
                    "DELETE FROM documents WHERE tenant_id = %s AND doc_id = %s",
                    (tenant_id, doc_id),
                )
                await admin.execute(
                    "DELETE FROM tenants WHERE tenant_id = %s",
                    (tenant_id,),
                )
                await admin.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (other_tenant_id,),
                )
                await admin.execute(
                    "DELETE FROM tenants WHERE tenant_id = %s",
                    (other_tenant_id,),
                )
