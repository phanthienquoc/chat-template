"""PostgreSQL integration coverage for durable document and ACL transactions.

Set RAG_TEST_DATABASE_URL to a disposable database with repository migrations applied.
These tests are authored but are intentionally not executed by the implementation workflow.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from psycopg import AsyncConnection

from rag_clients.document_repository.postgres import PostgresDocumentRepository


@pytest.mark.asyncio
async def test_document_version_and_acl_outbox_are_durable_and_tenant_scoped() -> None:
    database_url = os.getenv("RAG_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("RAG_TEST_DATABASE_URL is not configured")

    tenant_id = f"it-{uuid4().hex}"
    doc_id = f"doc-{uuid4().hex}"
    repository = PostgresDocumentRepository(database_url=database_url)

    await repository.create_document_version(
        tenant_id=tenant_id,
        doc_id=doc_id,
        owner_id="owner-1",
        filename="policy.pdf",
        source_type="pdf",
        object_key=f"{tenant_id}/{doc_id}/policy.pdf",
        version_hash="a" * 64,
        size_bytes=128,
    )

    tenant_epoch, document_revision = await repository.update_acl(
        tenant_id=tenant_id,
        doc_id=doc_id,
        principal_id="owner-1",
        is_admin=False,
        visibility="group",
        allowed_users=("user-2",),
        allowed_groups=("finance",),
        classification="confidential",
    )

    assert tenant_epoch == 1
    assert document_revision == 1

    context = await repository.get_ingest_context(tenant_id, doc_id)
    assert context.acl_revision == 1
    assert context.allowed_users == ("user-2",)
    assert context.allowed_groups == ("finance",)
    assert context.visibility == "group"

    assert await repository.can_access(
        tenant_id, "user-2", doc_id
    )
    assert await repository.can_access(
        tenant_id, "member-1", doc_id, ("finance",)
    )
    assert not await repository.can_access(
        tenant_id, "outsider", doc_id
    )
    assert await repository.get_document(f"{tenant_id}-other", doc_id) is None

    async with await AsyncConnection.connect(database_url) as connection:
        async with connection.transaction():
            await connection.execute(
                "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
            )
            cursor = await connection.execute(
                """
                SELECT event_type, payload
                FROM outbox_events
                WHERE tenant_id = %s AND aggregate_id = %s
                ORDER BY created_at DESC LIMIT 1
                """,
                (tenant_id, doc_id),
            )
            row = await cursor.fetchone()

    assert row is not None
    assert row[0] == "document.acl.sync.requested"
    assert row[1]["acl_revision"] == 1
    assert row[1]["tenant_acl_version"] == 1
    assert row[1]["doc_version_hash"] == "a" * 64
