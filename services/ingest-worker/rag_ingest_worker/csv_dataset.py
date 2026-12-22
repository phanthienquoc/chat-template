"""Transactional PostgreSQL loader for tenant-scoped CSV datasets."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

from psycopg import AsyncConnection, sql

from rag_core.chunking.csv import CsvSchema, normalize_column_name, serialize_csv


_SQL_TYPES = {
    "string": "text",
    "integer": "bigint",
    "number": "numeric",
    # A single timestamp type supports both date-only and ISO-8601 timestamp values.
    "date": "timestamptz",
    "boolean": "boolean",
}
_RESERVED_COLUMNS = frozenset({"tenant_id", "dataset_id", "row_id"})


@dataclass(frozen=True, slots=True)
class CsvDatasetLoadResult:
    tenant_id: str
    dataset_id: str
    dataset_name: str
    table_name: str
    rows_loaded: int
    allowed_columns: tuple[str, ...]
    masked_columns: tuple[str, ...]


def _dataset_names(tenant_id: str, dataset_id: str) -> tuple[str, str, str]:
    digest = hashlib.sha256(f"{tenant_id}\0{dataset_id}".encode("utf-8")).hexdigest()[:24]
    return (
        f"csv_data_{digest}",
        f"csv_dataset_{digest}",
        f"csv_policy_{digest}",
    )


def _column_type(data_type: str) -> str:
    try:
        return _SQL_TYPES[data_type]
    except KeyError as exc:
        raise ValueError(f"unsupported CSV column type: {data_type}") from exc


def _coerce_value(value: str | None, data_type: str) -> Any:
    raw = (value or "").strip()
    if not raw:
        return None
    # Sentinel spellings are null markers only for typed non-string columns.
    # Preserve legitimate string values such as "NA", "N/A" and "null".
    if data_type == "string":
        return raw
    if raw.casefold() in {"null", "none", "n/a", "na"}:
        return None
    if data_type == "integer":
        try:
            return int(raw)
        except ValueError as exc:
            raise ValueError(f"invalid integer value: {raw}") from exc
    if data_type == "number":
        try:
            result = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(f"invalid numeric value: {raw}") from exc
        if not result.is_finite():
            raise ValueError(f"invalid numeric value: {raw}")
        return result
    if data_type == "date":
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed_date = date.fromisoformat(raw)
            except ValueError as exc:
                raise ValueError(f"invalid date value: {raw}") from exc
            return datetime.combine(parsed_date, time.min, tzinfo=timezone.utc)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    if data_type == "boolean":
        normalized = raw.casefold()
        if normalized in {"true", "1", "yes", "y"}:
            return True
        if normalized in {"false", "0", "no", "n"}:
            return False
        raise ValueError(f"invalid boolean value: {raw}")
    raise ValueError(f"unsupported CSV column type: {data_type}")


def _validated_columns(schema: CsvSchema) -> list[tuple[str, Any]]:
    columns: list[tuple[str, Any]] = []
    names: set[str] = set()
    for configured_name, column in schema.columns.items():
        name = normalize_column_name(configured_name)
        if name in _RESERVED_COLUMNS:
            raise ValueError(f"CSV column name is reserved: {name}")
        if name in names:
            raise ValueError(f"CSV schema has duplicate normalized column: {name}")
        names.add(name)
        _column_type(column.data_type)
        columns.append((name, column))
    return columns


def _typed_rows(
    content: bytes | str,
    schema: CsvSchema,
    columns: list[tuple[str, Any]],
) -> tuple[list[str], list[tuple[Any, ...]]]:
    # Reuse the canonical serializer for UTF-8, header, required-value, duplicate-key,
    # malformed-CSV and numeric/date validation before building relational rows.
    documents = serialize_csv(content, schema, exclude_pii=True)
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row")
    rows: list[tuple[Any, ...]] = []
    for document, raw_row in zip(documents, reader, strict=True):
        normalized_row = {
            normalize_column_name(key): value
            for key, value in raw_row.items()
            if key is not None
        }
        values: list[Any] = []
        for name, column in columns:
            source_name = normalize_column_name(column.source or name)
            if source_name not in normalized_row:
                values.append(None)
            else:
                values.append(_coerce_value(normalized_row[source_name], column.data_type))
        rows.append((document.row_id, *values))
    if len(rows) != len(documents):
        raise ValueError("CSV row count changed during relational parsing")
    return [name for name, _ in columns], rows


class CsvDatasetLoader:
    """Atomically replace one CSV dataset and publish only its masked view."""

    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
        parsed = urlparse(database_url)
        if parsed.scheme not in {"postgres", "postgresql"}:
            raise ValueError("database_url must use PostgreSQL")
        self.database_url = database_url

    async def load(
        self,
        content: bytes | str,
        schema: CsvSchema,
        *,
        tenant_id: str,
        dataset_id: str,
        doc_id: str,
        owner_id: str,
        visibility: str,
        allowed_users: tuple[str, ...] = (),
        allowed_groups: tuple[str, ...] = (),
        schema_version: str,
    ) -> CsvDatasetLoadResult:
        for name, value in (
            ("tenant_id", tenant_id),
            ("dataset_id", dataset_id),
            ("doc_id", doc_id),
            ("owner_id", owner_id),
            ("schema_version", schema_version),
        ):
            if not value:
                raise ValueError(f"{name} is required")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", dataset_id):
            raise ValueError("dataset_id must contain only letters, numbers, '_' or '-'")
        if visibility not in {"private", "group", "org_public"}:
            raise ValueError("visibility is invalid")

        columns = _validated_columns(schema)
        column_names, rows = _typed_rows(content, schema, columns)
        table_name, view_name, policy_name = _dataset_names(tenant_id, dataset_id)
        pii_columns = tuple(name for name, column in columns if column.pii)
        allowed_columns = tuple(name for name, column in columns if not column.pii)

        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await connection.execute(
                    "SELECT set_config('app.tenant_id', %s, true)", (tenant_id,)
                )
                await connection.execute(
                    "SELECT set_config('app.allowed_datasets', %s, true)", (dataset_id,)
                )
                await connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (f"{tenant_id}:{dataset_id}",),
                )

                base_table = sql.Identifier("public", table_name)
                masked_view = sql.Identifier("public", view_name)
                await connection.execute(
                    sql.SQL("DROP VIEW IF EXISTS {}").format(masked_view)
                )
                await connection.execute(
                    sql.SQL("DROP TABLE IF EXISTS {}").format(base_table)
                )

                definitions = [
                    sql.SQL("tenant_id text NOT NULL"),
                    sql.SQL("dataset_id text NOT NULL"),
                    sql.SQL("row_id text NOT NULL"),
                ]
                definitions.extend(
                    sql.SQL("{} {}").format(
                        sql.Identifier(name), sql.SQL(_column_type(column.data_type))
                    )
                    for name, column in columns
                )
                definitions.append(
                    sql.SQL("PRIMARY KEY (tenant_id, dataset_id, row_id)")
                )
                await connection.execute(
                    sql.SQL("CREATE TABLE {} ({})").format(
                        base_table, sql.SQL(", ").join(definitions)
                    )
                )
                await connection.execute(
                    sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(base_table)
                )
                await connection.execute(
                    sql.SQL("ALTER TABLE {} FORCE ROW LEVEL SECURITY").format(base_table)
                )
                await connection.execute(
                    sql.SQL(
                        "CREATE POLICY {} ON {} USING ("
                        "tenant_id = current_setting('app.tenant_id', true) AND "
                        "dataset_id = ANY(string_to_array("
                        "COALESCE(current_setting('app.allowed_datasets', true), ''), ','))"
                        ") WITH CHECK ("
                        "tenant_id = current_setting('app.tenant_id', true) AND "
                        "dataset_id = ANY(string_to_array("
                        "COALESCE(current_setting('app.allowed_datasets', true), ''), ','))"
                        ")"
                    ).format(sql.Identifier(policy_name), base_table)
                )

                insert_columns = [
                    sql.Identifier("tenant_id"),
                    sql.Identifier("dataset_id"),
                    sql.Identifier("row_id"),
                    *(sql.Identifier(name) for name in column_names),
                ]
                insert_statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    base_table,
                    sql.SQL(", ").join(insert_columns),
                    sql.SQL(", ").join(sql.Placeholder() for _ in insert_columns),
                )
                bound_rows = [
                    (tenant_id, dataset_id, row_id, *values)
                    for row_id, *values in rows
                ]
                async with connection.cursor() as cursor:
                    await cursor.executemany(insert_statement, bound_rows)

                view_columns = [
                    sql.SQL("tenant_id"),
                    sql.SQL("dataset_id"),
                    sql.SQL("row_id"),
                ]
                for name, column in columns:
                    if column.pii:
                        view_columns.append(
                            sql.SQL("NULL::{} AS {}").format(
                                sql.SQL(_column_type(column.data_type)),
                                sql.Identifier(name),
                            )
                        )
                    else:
                        view_columns.append(sql.Identifier(name))
                await connection.execute(
                    sql.SQL(
                        "CREATE VIEW {} WITH (security_barrier = true) AS "
                        "SELECT {} FROM {} WHERE "
                        "tenant_id = current_setting('app.tenant_id', true) AND "
                        "dataset_id = ANY(string_to_array("
                        "COALESCE(current_setting('app.allowed_datasets', true), ''), ','))"
                    ).format(
                        masked_view,
                        sql.SQL(", ").join(view_columns),
                        base_table,
                    )
                )
                await connection.execute(
                    sql.SQL("REVOKE ALL ON TABLE {} FROM PUBLIC, rag_readonly").format(
                        base_table
                    )
                )
                await connection.execute(
                    sql.SQL("REVOKE ALL ON TABLE {} FROM PUBLIC").format(masked_view)
                )
                await connection.execute(
                    sql.SQL("GRANT SELECT ON TABLE {} TO rag_readonly").format(masked_view)
                )
                await connection.execute(
                    """
                    INSERT INTO csv_datasets (
                        tenant_id, dataset_id, doc_id, owner_id, visibility,
                        allowed_users, allowed_groups, schema_version, table_name,
                        allowed_columns, masked_columns
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, dataset_id) DO UPDATE SET
                        doc_id = EXCLUDED.doc_id,
                        owner_id = EXCLUDED.owner_id,
                        visibility = EXCLUDED.visibility,
                        allowed_users = EXCLUDED.allowed_users,
                        allowed_groups = EXCLUDED.allowed_groups,
                        schema_version = EXCLUDED.schema_version,
                        table_name = EXCLUDED.table_name,
                        allowed_columns = EXCLUDED.allowed_columns,
                        masked_columns = EXCLUDED.masked_columns
                    """,
                    (
                        tenant_id,
                        dataset_id,
                        doc_id,
                        owner_id,
                        visibility,
                        list(allowed_users),
                        list(allowed_groups),
                        schema_version,
                        view_name,
                        list(allowed_columns),
                        list(pii_columns),
                    ),
                )

        return CsvDatasetLoadResult(
            tenant_id=tenant_id,
            dataset_id=dataset_id,
            dataset_name=schema.dataset_name,
            table_name=view_name,
            rows_loaded=len(rows),
            allowed_columns=allowed_columns,
            masked_columns=pii_columns,
        )
