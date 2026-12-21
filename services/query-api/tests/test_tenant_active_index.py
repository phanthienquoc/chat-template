"""Tenant active-index resolution tests."""

import asyncio

from rag_contracts.auth import TenantContext
from rag_core.retrieval.router import QueryIntent
from rag_query_api.service import RagQueryService


class FakeTenantConfig:
    def __init__(self, indexes: dict[str, str]) -> None:
        self.indexes = indexes
        self.requested: list[str] = []

    async def get_active_index(self, tenant_id: str) -> str:
        self.requested.append(tenant_id)
        return self.indexes[tenant_id]


class FakeAclResolver:
    async def resolve(self, tenant_id: str, principal_id: str):
        raise AssertionError("cache is disabled; ACL lookup belongs to retriever")


class FakeRetriever:
    def __init__(self) -> None:
        self.acl_resolver = FakeAclResolver()
        self.received_indexes: list[str] = []

    async def retrieve(self, query: str, *, tenant, top_k, metadata_filters, active_index):
        self.received_indexes.append(active_index)
        return []


class UnusedLlm:
    async def generate(self, *args, **kwargs):
        raise AssertionError("LLM must not run when retrieval returns no documents")


def _tenant(tenant_id: str) -> TenantContext:
    return TenantContext(
        issuer="https://issuer.example",
        subject="user-1",
        tenant_id=tenant_id,
        audience="https://rag.example",
    )


def test_query_resolves_active_index_for_each_authenticated_tenant() -> None:
    async def scenario() -> None:
        config = FakeTenantConfig({"tenant-a": "v2", "tenant-b": "v7"})
        retriever = FakeRetriever()
        service = RagQueryService(
            retriever=retriever,
            llm=UnusedLlm(),
            active_index="legacy-default",
            tenant_config=config,
        )

        first = await service.query("Explain the source document", tenant=_tenant("tenant-a"))
        second = await service.query("Explain the source document", tenant=_tenant("tenant-b"))

        assert first.index_version == "v2"
        assert second.index_version == "v7"
        assert retriever.received_indexes == ["v2", "v7"]
        assert config.requested == ["tenant-a", "tenant-b"]
        assert first.intent is QueryIntent.SEMANTIC

    asyncio.run(scenario())


def test_query_fails_closed_when_tenant_has_no_active_index() -> None:
    async def scenario() -> None:
        class MissingConfig:
            async def get_active_index(self, tenant_id: str) -> str:
                raise LookupError("active index is not configured")

        service = RagQueryService(
            retriever=FakeRetriever(),
            llm=UnusedLlm(),
            tenant_config=MissingConfig(),
        )
        try:
            await service.query("Explain the source document", tenant=_tenant("tenant-missing"))
        except LookupError as exc:
            assert "not configured" in str(exc)
        else:
            raise AssertionError("query must fail when tenant active index is missing")

    asyncio.run(scenario())
