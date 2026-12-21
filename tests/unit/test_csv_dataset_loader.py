from __future__ import annotations

from typing import Any

import pytest

import rag_ingest_worker.csv_dataset_loader as loader_module
from rag_core.chunking.csv import CsvColumn, CsvSchema
from rag_ingest_worker.csv_dataset_loader import PostgresCsvDatasetLoader


class FakeTransaction:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> FakeTransaction:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> bool:
        self.connection.rolled_back = exc_type is not None
        self.connection.committed = exc_type is None
        return False


class FakeConnection:
    instances: list[FakeConnection] = []
    fail_insert = False

    def __init__(self) -> None:
        self.statements: list[tuple[Any, Any]] = []
        self.inserted: list[tuple[Any, ...]] = []
        self.committed = False
        self.rolled_back = False
        self.__class__.instances.append(self)

    @classmethod
    async def connect(cls, database_url: str) -> FakeConnection:
        assert database_url == "postgresql://test"
        return cls()

    async def __aenter__(self) -> FakeConnection:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> bool:
        return False

    def transaction(self) -> FakeTransaction:
        return FakeTransaction(self)

    async def execute(self, statement: Any, parameters: Any = None) -> None:
        self.statements.append((statement, parameters))

    async def executemany(self, statement: Any, parameters: list[tuple[Any, ...]]) -> None:
        self.statements.append((statement, None))
        self.inserted.extend(parameters)
        if self.__class__.fail_insert:
            raise RuntimeError("simulated insert failure")


@pytest.fixture(autouse=True)
def fake_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeConnection.instances.clear()
    FakeConnection.fail_insert = False
    monkeypatch.setattr(loader_module, "AsyncConnection", FakeConnection)


def csv_schema() -> CsvSchema:
    return CsvSchema(
        dataset_name="sales",
        primary_key="order_id",
        columns={
            "order_id": CsvColumn(required=True),
            "amount": CsvColumn(data_type="number", required=True),
            "email": CsvColumn(pii=True),
        },
    )


@pytest.mark.asyncio
async def test_loader_creates_scoped_table_masked_view_and_registry():
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")
    result = await loader.load(
        "order_id,amount,email\nA-1,12.50,person@example.com\n",
        csv_schema(),
        tenant_id="tenant-a",
        dataset_id="sales-2026",
        doc_id="doc-a",
        owner_id="user-a",
        visibility="private",
        schema_version="v1",
    )

    connection = FakeConnection.instances[0]
    statements = [repr(statement) for statement, _ in connection.statements]
    assert result.row_count == 1
    assert result.masked_columns == ("email",)
    assert result.table_name.startswith("csv_")
    assert any("ENABLE ROW LEVEL SECURITY" in statement for statement in statements)
    assert any("FORCE ROW LEVEL SECURITY" in statement for statement in statements)
    assert any("NULL::text" in statement and "email" in statement for statement in statements)
    assert any("current_setting('app.tenant_id'" in statement for statement in statements)
    assert any("app.allowed_datasets" in statement for statement in statements)
    assert any("GRANT SELECT" in statement for statement in statements)
    assert any(
        "rag_readonly" in statement and "REVOKE ALL" in statement
        for statement in statements
    )
    assert connection.inserted[0][:3] == ("tenant-a", "sales-2026", "A-1")
    assert connection.inserted[0][-1] == "person@example.com"
    assert connection.committed
    assert not connection.rolled_back


@pytest.mark.asyncio
async def test_dataset_identifier_input_never_becomes_sql_identifier():
    malicious_dataset = 'sales"; DROP TABLE tenants; --'
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")
    result = await loader.load(
        "order_id,amount,email\nA-1,12.50,person@example.com\n",
        csv_schema(),
        tenant_id="tenant-a",
        dataset_id=malicious_dataset,
        doc_id="doc-a",
        owner_id="user-a",
        visibility="private",
        schema_version="v1",
    )

    statements = " ".join(
        repr(statement) for statement, _ in FakeConnection.instances[0].statements
    )
    assert malicious_dataset not in statements
    assert result.table_name.startswith("csv_")


@pytest.mark.asyncio
async def test_loader_rejects_duplicate_primary_keys_before_opening_database():
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")
    with pytest.raises(ValueError, match="duplicate primary key"):
        await loader.load(
            "order_id,amount,email\nA-1,12.50,a@example.com\nA-1,13,b@example.com\n",
            csv_schema(),
            tenant_id="tenant-a",
            dataset_id="sales",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )
    assert FakeConnection.instances == []


@pytest.mark.asyncio
async def test_loader_rolls_back_registry_and_dataset_when_insert_fails():
    FakeConnection.fail_insert = True
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")

    with pytest.raises(RuntimeError, match="simulated insert failure"):
        await loader.load(
            "order_id,amount,email\nA-1,12.50,a@example.com\n",
            csv_schema(),
            tenant_id="tenant-a",
            dataset_id="sales",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )

    connection = FakeConnection.instances[0]
    assert connection.rolled_back
    assert not connection.committed


@pytest.mark.asyncio
async def test_loader_rejects_reserved_column_names():
    schema = CsvSchema(
        dataset_name="sales",
        primary_key="tenant_id",
        columns={"tenant_id": CsvColumn(required=True)},
    )
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")

    with pytest.raises(ValueError, match="reserved"):
        await loader.load(
            "tenant_id\ntenant-a\n",
            schema,
            tenant_id="tenant-a",
            dataset_id="sales",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )


@pytest.mark.asyncio
async def test_loader_rejects_dataset_ids_that_break_acl_delimiter():
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")
    with pytest.raises(ValueError, match="delimiter"):
        await loader.load(
            "order_id,amount,email\nA-1,12.50,a@example.com\n",
            csv_schema(),
            tenant_id="tenant-a",
            dataset_id="sales,other-tenant-dataset",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )
    assert FakeConnection.instances == []


@pytest.mark.asyncio
async def test_loader_rejects_malformed_csv_quotes():
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")
    with pytest.raises(ValueError, match="CSV parsing failed"):
        await loader.load(
            'order_id,amount,email\nA-1,"12.50,a@example.com\n',
            csv_schema(),
            tenant_id="tenant-a",
            dataset_id="sales",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )
    assert FakeConnection.instances == []


@pytest.mark.asyncio
async def test_loader_rejects_identifiers_that_postgres_would_truncate():
    long_column = "c" * 64
    schema = CsvSchema(
        dataset_name="sales",
        primary_key=long_column,
        columns={long_column: CsvColumn(required=True)},
    )
    loader = PostgresCsvDatasetLoader(database_url="postgresql://test")

    with pytest.raises(ValueError, match="63 characters"):
        await loader.load(
            f"{long_column}\nvalue-1\n",
            schema,
            tenant_id="tenant-a",
            dataset_id="sales",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )
    assert FakeConnection.instances == []
