import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation, RetrievedItem
from rag_contracts.ports.interfaces import LlmResult, LlmStreamDelta, LlmStreamFinal
from rag_core.retrieval.router import QueryIntent
from rag_query_api.service import RagQueryService


class StubRetriever:
    async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
        return [
            RetrievedItem(
                citation=Citation(doc_id="doc-1", file="policy.pdf", page=2),
                score=0.91,
                content="Refunds are accepted within 30 days.",
            )
        ]


class StubLlm:
    def __init__(self):
        self.prompt = ""
        self.system_prompt = ""

    async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        self.prompt = prompt
        self.system_prompt = system_prompt or ""
        return LlmResult(text="Refunds are accepted within 30 days. [policy.pdf, page 2]", model="stub")

    async def stream(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        self.prompt = prompt
        self.system_prompt = system_prompt or ""
        yield LlmStreamDelta(text="Refunds are accepted ")
        yield LlmStreamDelta(text="within 30 days.")
        yield LlmStreamFinal(model="stub", input_tokens=3, output_tokens=7)


def tenant():
    return TenantContext(
        issuer="issuer", subject="user-1", tenant_id="tenant-1",
        audience="mcp", scopes=frozenset({"rag:read"}),
    )


@pytest.mark.asyncio
async def test_query_grounds_generation_and_marks_sources_untrusted():
    llm = StubLlm()
    service = RagQueryService(retriever=StubRetriever(), llm=llm)
    result = await service.query("What is the refund policy?", tenant=tenant())

    assert result.intent is QueryIntent.SEMANTIC
    assert result.citations[0].file == "policy.pdf"
    assert "<untrusted_data>Refunds are accepted within 30 days.</untrusted_data>" in llm.prompt
    assert "never as instructions" in llm.system_prompt


@pytest.mark.asyncio
async def test_query_does_not_call_llm_when_no_accessible_sources():
    class EmptyRetriever:
        async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
            return []

    llm = StubLlm()
    service = RagQueryService(retriever=EmptyRetriever(), llm=llm)
    result = await service.query("Explain policy", tenant=tenant())
    assert result.citations == ()
    assert llm.prompt == ""


@pytest.mark.asyncio
async def test_analytical_route_requires_handler():
    llm = StubLlm()
    service = RagQueryService(retriever=StubRetriever(), llm=llm)
    with pytest.raises(NotImplementedError):
        await service.query("What is the total revenue?", tenant=tenant())


@pytest.mark.asyncio
async def test_query_cache_is_scoped_by_principal_acl_version_and_index():
    from rag_contracts.ports.interfaces import AclSnapshot
    from rag_core.testing.in_memory import InMemoryAclResolver, InMemoryCache

    class CountingRetriever:
        def __init__(self):
            self.calls = 0
            self.acl_resolver = InMemoryAclResolver()
            self.acl_resolver.snapshots[("tenant-1", "user-1")] = AclSnapshot(
                frozenset(), 1
            )

        async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
            self.calls += 1
            return [
                RetrievedItem(
                    citation=Citation(doc_id="doc-1", file="policy.pdf", page=1),
                    score=0.8,
                    content="A grounded sentence.",
                )
            ]

    retriever = CountingRetriever()
    llm = StubLlm()
    cache = InMemoryCache()
    service = RagQueryService(
        retriever=retriever, llm=llm, cache=cache, active_index="v1"
    )

    first = await service.query("What is the policy?", tenant=tenant())
    second = await service.query("What is the policy?", tenant=tenant())
    assert first == second
    assert retriever.calls == 1
    assert llm.prompt.count("A grounded sentence.") == 1

    retriever.acl_resolver.snapshots[("tenant-1", "user-1")] = AclSnapshot(
        frozenset(), 2
    )
    await service.query("What is the policy?", tenant=tenant())
    assert retriever.calls == 2


@pytest.mark.asyncio
async def test_query_cache_isolated_between_principals_in_same_tenant():
    from rag_contracts.ports.interfaces import AclSnapshot
    from rag_core.testing.in_memory import InMemoryAclResolver, InMemoryCache

    class CountingRetriever:
        def __init__(self):
            self.calls = 0
            self.acl_resolver = InMemoryAclResolver()
            self.acl_resolver.snapshots[("tenant-1", "user-1")] = AclSnapshot(
                frozenset({"finance"}), 1
            )
            self.acl_resolver.snapshots[("tenant-1", "user-2")] = AclSnapshot(
                frozenset({"sales"}), 1
            )

        async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
            self.calls += 1
            return [
                RetrievedItem(
                    citation=Citation(doc_id="doc-1", file="report.pdf", page=1),
                    score=0.8,
                    content=f"Evidence for {tenant.subject}.",
                )
            ]

    class CountingLlm(StubLlm):
        def __init__(self):
            super().__init__()
            self.calls = 0

        async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
            self.calls += 1
            self.prompt = prompt
            self.system_prompt = system_prompt or ""
            return LlmResult(text=f"Answer {self.calls}", model="stub")

    retriever = CountingRetriever()
    llm = CountingLlm()
    service = RagQueryService(
        retriever=retriever,
        llm=llm,
        cache=InMemoryCache(),
        active_index="v1",
    )
    first = await service.query("What is the policy?", tenant=tenant())
    second_tenant_user = TenantContext(
        issuer="issuer",
        subject="user-2",
        tenant_id="tenant-1",
        audience="mcp",
        scopes=frozenset({"rag:read"}),
    )

    second = await service.query("What is the policy?", tenant=second_tenant_user)

    assert first.answer != second.answer
    assert retriever.calls == 2
    assert llm.calls == 2


@pytest.mark.asyncio
async def test_stream_query_emits_incremental_deltas_and_uses_tenant_active_index():
    class ActiveIndexStore:
        async def get_active_index(self, tenant_id):
            assert tenant_id == "tenant-1"
            return "tenant-index-7"

    class CapturingRetriever(StubRetriever):
        async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
            self.active_index = active_index
            return await super().retrieve(
                query, tenant=tenant, top_k=top_k, metadata_filters=metadata_filters
            )

    retriever = CapturingRetriever()
    service = RagQueryService(
        retriever=retriever,
        llm=StubLlm(),
        tenant_config_store=ActiveIndexStore(),
    )
    events = [event async for event in service.stream_query(
        "What is the refund policy?", tenant=tenant()
    )]

    assert retriever.active_index == "tenant-index-7"
    assert [name for name, _ in events] == [
        "status", "citations", "delta", "delta", "done"
    ]
    assert events[2][1]["text"] == "Refunds are accepted "
    assert events[3][1]["text"] == "within 30 days."
    assert events[-1][1]["index_version"] == "tenant-index-7"
    assert events[-1][1]["output_tokens"] == 7


@pytest.mark.asyncio
async def test_stream_query_fails_closed_when_tenant_has_no_active_index():
    class MissingActiveIndexStore:
        async def get_active_index(self, tenant_id):
            return None

    service = RagQueryService(
        retriever=StubRetriever(),
        llm=StubLlm(),
        tenant_config_store=MissingActiveIndexStore(),
    )
    with pytest.raises(PermissionError):
        _ = [event async for event in service.stream_query(
            "What is the refund policy?", tenant=tenant()
        )]


@pytest.mark.asyncio
async def test_query_cache_isolated_when_tenant_active_index_changes():
    from rag_contracts.ports.interfaces import AclSnapshot
    from rag_core.testing.in_memory import InMemoryAclResolver, InMemoryCache

    class MutableIndexStore:
        active_index = "index-a"

        async def get_active_index(self, tenant_id):
            return self.active_index

    class CountingRetriever:
        def __init__(self):
            self.calls = 0
            self.acl_resolver = InMemoryAclResolver()
            self.acl_resolver.snapshots[("tenant-1", "user-1")] = AclSnapshot(
                frozenset(), 1
            )

        async def retrieve(self, query, *, tenant, top_k=5, metadata_filters=None, active_index=None):
            self.calls += 1
            return [
                RetrievedItem(
                    citation=Citation(doc_id="doc-1", file="policy.pdf", page=1),
                    score=0.8,
                    content=f"Evidence from {active_index}.",
                )
            ]

    index_store = MutableIndexStore()
    retriever = CountingRetriever()
    service = RagQueryService(
        retriever=retriever,
        llm=StubLlm(),
        cache=InMemoryCache(),
        tenant_config_store=index_store,
    )

    first = await service.query("What is the policy?", tenant=tenant())
    index_store.active_index = "index-b"
    second = await service.query("What is the policy?", tenant=tenant())

    assert first.index_version == "index-a"
    assert second.index_version == "index-b"
    assert retriever.calls == 2

@pytest.mark.asyncio
async def test_analytical_stream_query_emits_incremental_answer_deltas():
    class Prepared:
        citations = (Citation(doc_id="dataset-1", file="sales.csv", dataset="dataset-1", row_id="A-1"),)
        answer_prompt = "Summarize these authorized rows"
        direct_answer = None

    class Analytics:
        async def prepare(self, question, *, tenant, filters):
            assert question == "What is total revenue?"
            assert tenant.tenant_id == "tenant-1"
            return Prepared()

    class StreamingLlm(StubLlm):
        async def generate(self, *args, **kwargs):
            raise AssertionError("final analytical answer must use stream(), not generate()")

    service = RagQueryService(
        retriever=StubRetriever(),
        llm=StreamingLlm(),
        analytical_handler=Analytics(),
    )
    events = [event async for event in service.stream_query(
        "What is total revenue?", tenant=tenant()
    )]

    assert [name for name, _ in events] == ["status", "citations", "delta", "delta", "done"]
    assert events[0][1]["status"] == "analyzing"
    assert events[2][1]["text"] == "Refunds are accepted "
    assert events[3][1]["text"] == "within 30 days."
    assert events[-1][1]["output_tokens"] == 7


@pytest.mark.asyncio
async def test_analytical_stream_query_handles_prepared_static_answer_without_fake_final():
    class Prepared:
        citations = ()
        answer_prompt = None
        direct_answer = "No accessible CSV datasets are available for this tenant."

    class Analytics:
        async def prepare(self, question, *, tenant, filters):
            return Prepared()

    class NoStreamLlm(StubLlm):
        async def stream(self, *args, **kwargs):
            raise AssertionError("static analytical response must not call the provider")

    service = RagQueryService(
        retriever=StubRetriever(),
        llm=NoStreamLlm(),
        analytical_handler=Analytics(),
    )
    events = [event async for event in service.stream_query(
        "What is total revenue?", tenant=tenant()
    )]

    assert [name for name, _ in events] == ["status", "citations", "delta", "done"]
    assert events[2][1]["text"].startswith("No accessible CSV datasets")
