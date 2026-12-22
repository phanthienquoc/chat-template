from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from rag_core.chunking.csv import CsvColumn, CsvSchema
from rag_ingest_worker.csv_dataset import (
    CsvDatasetLoader,
    _coerce_value,
    _column_type,
    _dataset_names,
    _typed_rows,
    _validated_columns,
)


def schema():
    return CsvSchema(
        dataset_name="sales",
        primary_key="order_id",
        columns={
            "order_id": CsvColumn(data_type="string", required=True),
            "order_date": CsvColumn(data_type="date", required=True),
            "amount": CsvColumn(data_type="number", required=True),
            "customer_email": CsvColumn(data_type="string", pii=True),
        },
    )


def test_loader_requires_a_postgresql_database_url():
    with pytest.raises(ValueError, match="database_url"):
        CsvDatasetLoader(database_url="")
    with pytest.raises(ValueError, match="PostgreSQL"):
        CsvDatasetLoader(database_url="sqlite:///rag.db")


def test_dataset_objects_use_deterministic_server_generated_identifiers():
    first = _dataset_names("tenant-a", "doc-1")
    assert first == _dataset_names("tenant-a", "doc-1")
    assert first != _dataset_names("tenant-b", "doc-1")
    assert all(name.startswith(("csv_data_", "csv_dataset_", "csv_policy_")) for name in first)
    assert all(name.isascii() and name.replace("_", "").isalnum() for name in first)


def test_sql_types_are_allowlisted_and_not_user_controlled():
    assert _column_type("number") == "numeric"
    assert _column_type("date") == "timestamptz"
    with pytest.raises(ValueError, match="unsupported"):
        _column_type("text; DROP TABLE documents")


@pytest.mark.parametrize(
    ("raw", "kind", "expected"),
    [
        ("12", "integer", 12),
        ("12.50", "number", Decimal("12.50")),
        ("YES", "boolean", True),
        ("no", "boolean", False),
        ("", "string", None),
        ("null", "integer", None),
    ],
)
def test_column_values_are_typed_and_null_normalized(raw, kind, expected):
    assert _coerce_value(raw, kind) == expected


def test_date_values_are_timezone_aware():
    value = _coerce_value("2026-12-22", "date")
    assert value == datetime(2026, 12, 22, tzinfo=timezone.utc)
    assert value.tzinfo == timezone.utc


@pytest.mark.parametrize(
    ("raw", "kind"),
    [("NaN", "number"), ("not-an-int", "integer"), ("maybe", "boolean"), ("bad-date", "date")],
)
def test_invalid_values_fail_before_opening_database(raw, kind):
    with pytest.raises(ValueError):
        _coerce_value(raw, kind)


def test_schema_column_names_cannot_shadow_tenant_isolation_columns():
    unsafe = CsvSchema(
        dataset_name="sales",
        primary_key="tenant_id",
        columns={"tenant_id": CsvColumn(required=True)},
    )
    with pytest.raises(ValueError, match="reserved"):
        _validated_columns(unsafe)


def test_schema_rejects_pii_primary_key():
    with pytest.raises(ValidationError):
        CsvSchema(
            dataset_name="customers",
            primary_key="email",
            columns={"email": CsvColumn(pii=True)},
        )



def test_typed_rows_preserve_pii_only_for_the_relational_base_table():
    columns = _validated_columns(schema())
    names, rows = _typed_rows(
        "order_id,order_date,amount,customer_email\n"
        "A-1,2026-12-22,10.50,private@example.test\n",
        schema(),
        columns,
    )
    assert names == ["order_id", "order_date", "amount", "customer_email"]
    assert rows[0][0] == "A-1"
    assert rows[0][1] == datetime(2026, 12, 22, tzinfo=timezone.utc)
    assert rows[0][2] == Decimal("10.50")
    assert rows[0][3] == "private@example.test"


@pytest.mark.asyncio
async def test_loader_rejects_identifier_injection_before_database_access():
    loader = CsvDatasetLoader(database_url="postgresql://unreachable/rag")
    with pytest.raises(ValueError, match="dataset_id"):
        await loader.load(
            "order_id,order_date,amount,customer_email\n",
            schema(),
            tenant_id="tenant-a",
            dataset_id="sales; DROP TABLE tenants",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )


@pytest.mark.asyncio
async def test_loader_rejects_duplicate_primary_keys_before_database_access():
    loader = CsvDatasetLoader(database_url="postgresql://unreachable/rag")
    with pytest.raises(ValueError, match="duplicate primary key"):
        await loader.load(
            "order_id,order_date,amount,customer_email\n"
            "A-1,2026-12-22,10,one@example.test\n"
            "A-1,2026-12-23,20,two@example.test\n",
            schema(),
            tenant_id="tenant-a",
            dataset_id="doc-a",
            doc_id="doc-a",
            owner_id="user-a",
            visibility="private",
            schema_version="v1",
        )

@pytest.mark.parametrize(
    "raw",
    ["NA", "N/A", "null", "none", "  NA  "],
)
def test_string_columns_preserve_null_like_business_literals(raw):
    assert _coerce_value(raw, "string") == raw.strip()


@pytest.mark.parametrize("raw", ["null", "NONE", "N/A", "na"])
def test_typed_non_string_columns_normalize_null_markers(raw):
    assert _coerce_value(raw, "integer") is None
