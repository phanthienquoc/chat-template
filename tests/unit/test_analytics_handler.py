import pytest

from rag_contracts.auth import TenantContext
from rag_contracts.models import Citation
from rag_contracts.ports.interfaces import LlmResult
from rag_query_api.analytics import CsvAnalyticsHandler, DatasetDefinition


class FakeResolver:
    def __init__(self, datasets):
        self.datasets = datasets

    async def resolve(self, tenant):
        return self.datasets


class FakeLlm:
    async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        if prompt.startswith("Generate one PostgreSQL SELECT"):
            return LlmResult(
                text="SELECT region FROM csv_dataset_0123456789abcdef01234567",
                model="sql-test",
            )
        return LlmResult(text="West region revenue is 42.", model="answer-test")

    async def stream(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        from rag_contracts.ports.interfaces import LlmStreamDelta, LlmStreamFinal

        yield LlmStreamDelta(text="West region ")
        yield LlmStreamDelta(text="revenue is 42.")
        yield LlmStreamFinal(model="answer-test", input_tokens=12, output_tokens=8)


class FakeSqlStore:
    async def fetch_readonly(
        self, statement, parameters, *, tenant, allowed_datasets, allowed_tables, max_rows=200
    ):
        assert tenant.tenant_id == "tenant-1"
        assert allowed_datasets == frozenset({"dataset-1"})
        assert allowed_tables == frozenset({"csv_dataset_0123456789abcdef01234567"})
        return [{"row_id": "row-1", "region": "west", "revenue": 42}]


def tenant():
    return TenantContext(
        issuer="issuer", subject="user-1", tenant_id="tenant-1",
        audience="query-api", scopes=frozenset({"rag:read"}),
    )


def dataset():
    return DatasetDefinition(
        dataset_id="dataset-1",
        display_name="sales.csv",
        table_name="csv_dataset_0123456789abcdef01234567",
        columns=("region", "revenue"),
    )


@pytest.mark.asyncio
async def test_analytics_prepare_returns_authorized_citations_and_answer_prompt():
    handler = CsvAnalyticsHandler(
        llm=FakeLlm(),
        sql_store=FakeSqlStore(),
        dataset_resolver=FakeResolver([dataset()]),
    )
    prepared = await handler.prepare("What is revenue by region?", tenant=tenant(), filters={})

    assert prepared.direct_answer is None
    assert "<untrusted_data>" in prepared.answer_prompt
    assert prepared.citations == (
        Citation(
            doc_id="dataset-1", file="sales.csv", dataset="dataset-1", row_id="row-1"
        ),
    )


@pytest.mark.asyncio
async def test_analytics_prepare_returns_static_answer_when_no_dataset_is_accessible():
    class NoCallLlm:
        async def generate(self, *args, **kwargs):
            raise AssertionError("LLM must not run without an accessible dataset")

    handler = CsvAnalyticsHandler(
        llm=NoCallLlm(),
        sql_store=FakeSqlStore(),
        dataset_resolver=FakeResolver([]),
    )
    prepared = await handler.prepare("What is revenue?", tenant=tenant(), filters={})

    assert prepared.citations == ()
    assert prepared.answer_prompt is None
    assert prepared.direct_answer == "No accessible CSV datasets are available for this tenant."
