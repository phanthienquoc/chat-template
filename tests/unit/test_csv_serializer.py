import pytest
from pydantic import ValidationError

from rag_core.chunking.csv import CsvColumn, CsvSchema, serialize_csv


def schema():
    return CsvSchema(
        dataset_name="sales",
        primary_key="order_id",
        columns={
            "order_id": CsvColumn(data_type="string", required=True),
            "amount": CsvColumn(data_type="number", required=True),
            "created_at": CsvColumn(data_type="date"),
            "customer_email": CsvColumn(data_type="string", pii=True),
        },
    )


def test_csv_rows_are_serialized_and_pii_is_excluded():
    rows = serialize_csv(
        "order_id,amount,created_at,customer_email\nA-1,10.50,2026-12-01,a@example.com\n",
        schema(),
    )
    assert rows[0].row_id == "A-1"
    assert "amount: 10.5" in rows[0].text
    assert "customer_email" not in rows[0].text
    assert rows[0].metadata["row_id"] == "A-1"


def test_csv_can_include_pii_only_when_explicitly_requested():
    rows = serialize_csv(
        "order_id,amount,customer_email\nA-1,10,a@example.com\n",
        schema(),
        exclude_pii=False,
    )
    assert "customer_email: a@example.com" in rows[0].text


def test_csv_rejects_missing_required_column():
    with pytest.raises(ValueError, match="missing required"):
        serialize_csv("order_id\nA-1\n", schema())


def test_csv_rejects_empty_primary_key():
    with pytest.raises(ValueError, match="empty primary key"):
        serialize_csv("order_id,amount\n,10\n", schema())


def test_schema_rejects_pii_primary_key():
    with pytest.raises(ValidationError):
        CsvSchema(
            dataset_name="users",
            primary_key="email",
            columns={"email": CsvColumn(pii=True)},
        )


def test_csv_rejects_duplicate_normalized_headers():
    with pytest.raises(ValueError, match="duplicate"):
        serialize_csv("Order ID,order-id\n1,2\n", schema())
