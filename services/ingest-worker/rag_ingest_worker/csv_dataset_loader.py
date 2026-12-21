"""Transactional PostgreSQL loader for tenant-scoped CSV analytical datasets."""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from psycopg import AsyncConnection, sql

from rag_core.chunking.csv import CsvSchema, normalize_column_name


_SQL_TYPES = {
    "string": "text",
    "integer": "bigint",
    "number": "numeric",
    "date": "timestamptz",
    "boolean": "boolean",
}
_RESERVED_COLUMNS = frozenset({"tenant_id", "dataset_id", "row_id"})


@dataclass(frozen=True, slots=True)
class CsvDatasetLoadResult:
    tenant_id: str
    dataset_id: str
    table_name: str
    row_count: int
    columns: tuple[str, ...]
    masked_columns: tuple[str, ...]


def _dataset_names(tenant_id: str, dataset_id: str) -> tuple[str, str, str]:
    digest = hashlib.sha256(f"{tenant_id}\0{dataset_id}".encode("utf-8")).hexdigest()[:48]
    return f"csv_data_{digest}", f"csv_{digest}", f"csv_policy_{digest}"


def _column_names(schema: CsvSchema) -> tuple[str, ...]:
    names = tuple(normalize_column_name(name) for name in schema.columns)
    if len(set(names)) != len(names):
        raise ValueError("CSV schema contains duplicate normalized target columns")
    if any(len(name) > 63 for name in names):
        raise ValueError("CSV schema column names must not exceed 63 characters")
    reserved = set(names) & _RESERVED_COLUMNS
    if reserved:
        raise ValueError(f"CSV schema uses reserved columns: {', '.join(sorted(reserved))}")
    return names


def _coerce_value(value: str | None, data_type: str) -> Any:
    raw = (value or "").strip()
    if raw.casefold() in {"", "null", "none", "n/a", "na"}:
        return None
    if data_type == "integer":
        try:
            return int(raw)
        except ValueError as exc:
            raise ValueError(f"invalid integer value: {raw}") from exc
    if data_type == "number":
        try:
            number = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(f"invalid numeric value: {raw}") from exc
        if not number.is_finite():
            raise ValueError(f"invalid numeric value: {raw}")
        return number
    if data_type == "date":
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            try:
                return datetime.combine(date.fromisoformat(raw), datetime.min.time())
            except ValueError as exc:
                raise ValueError(f"invalid date value: {raw}") from exc
    if data_type == "boolean":
        normalized = raw.casefold()
        if normalized in {"true", "1", "yes", "y"}:
            return True
        if normalized in {"false", "0", "no", "n"}:
            return False
        raise ValueError(f"invalid boolean value: {raw}")
    return raw


def _parse_rows(
    content: bytes | str,
    schema: CsvSchema,
) -> tuple[tuple[str, ...], list[tuple[Any, ...]]]:
    try:
        text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc
    if not text.strip():
        raise ValueError("CSV must include a header row")

    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row")
    headers = tuple(normalize_column_name(header) for header in reader.fieldnames)
    if len(set(headers)) != len(headers):
        raise ValueError("CSV contains duplicate normalized column names")

    source_to_target = {
        normalize_column_name(column.source or target): target
        for target, column in schema.columns.items()
    }
    missing = {
        source for source, target in source_to_target.items()
        if source not in headers and schema.columns[target].required
    }
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")

    primary_source = normalize_column_name(
        schema.columns[schema.primary_key].source or schema.primary_key
    )
    if primary_source not in headers:
        raise ValueError(f"CSV is missing primary key column: {primary_source}")

    rows: list[tuple[Any, ...]] = []
    seen_ids: set[str] = set()
    target_names = _column_names(schema)
    for row_number, raw_row in enumerate(reader, start=2):
        if None in raw_row:
            raise ValueError(f"row {row_number} contains more values than the header")
        normalized = {
            normalize_column_name(key): value
            for key, value in raw_row.items()
            if key is not None
        }
        values: dict[str, Any] = {}
        for target, column in schema.columns.items():
            source = normalize_column_name(column.source or target)
            if source not in normalized:
                values[normalize_column_name(target)] = None
                continue
            value = _coerce_value(normalized[source], column.data_type)
            if column.required and value is None:
                raise ValueError(f"row {row_number} has an empty required column {source}")
            values[normalize_column_name(target)] = value

        row_id = values[normalize_column_name(schema.primary_key)]
        if row_id is None or str(row_id) == "":
            raise ValueError(f"row {row_number} has an empty primary key")
        row_key = str(row_id)
        if row_key in seen_ids:
            raise ValueError(f"row {row_number} has duplicate primary key: {row_key}")
        seen_ids.add(row_key)
        rows.append(tuple(values[name] for name in target_names))

    return target_names, rows


class PostgresCsvDatasetLoader:
    def __init__(self, *, database_url: str) -> None:
        if not database_url:
            raise ValueError("database_url is required")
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
        if not tenant_id or not dataset_id or not doc_id or not owner_id:
            raise ValueError("tenant_id, dataset_id, doc_id and owner_id are required")
        if "," in dataset_id:
            raise ValueError("dataset_id cannot contain the allowed-dataset delimiter")
        if visibility not in {"private", "group", "org_public"}:
            raise ValueError("unsupported dataset visibility")
        if not schema_version:
            raise ValueError("schema_version is required")

        try:
            columns, rows = _parse_rows(content, schema)
        except csv.Error as exc:
            raise ValueError(f"CSV parsing failed: {exc}") from exc
        data_table, view_name, policy_name = _dataset_names(tenant_id, dataset_id)
        primary_key = normalize_column_name(schema.primary_key)
        column_defs = [
            sql.SQL("{} {}").format(
                sql.Identifier(normalize_column_name(name)),
                sql.SQL(_SQL_TYPES[schema.columns[name].data_type]),
            )
            for name in schema.columns
        ]
        table_columns = [
            sql.SQL("tenant_id text NOT NULL"),
            sql.SQL("dataset_id text NOT NULL"),
            sql.SQL("row_id text NOT NULL"),
            *column_defs,
            sql.SQL("PRIMARY KEY (tenant_id, dataset_id, row_id)"),
        ]
        selected_columns = [
            sql.SQL("tenant_id"),
            sql.SQL("dataset_id"),
            sql.SQL("row_id"),
        ]
        masked_columns: list[str] = []
        for name, column in schema.columns.items():
            normalized_name = normalize_column_name(name)
            if column.pii:
                masked_columns.append(normalized_name)
                selected_columns.append(
                    sql.SQL("NULL::{} AS {}").format(
                        sql.SQL(_SQL_TYPES[column.data_type]),
                        sql.Identifier(normalized_name),
                    )
                )
            else:
                selected_columns.append(sql.Identifier(normalized_name))

        insert_columns = ["tenant_id", "dataset_id", "row_id", *columns]
        placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in insert_columns)
        insert_statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(data_table),
            sql.SQL(", ").join(sql.Identifier(name) for name in insert_columns),
            placeholders,
        )
        parameters = [
            (tenant_id, dataset_id, str(row[columns.index(primary_key)]), *row)
            for row in rows
        ]

        async with await AsyncConnection.connect(self.database_url) as connection:
            async with connection.transaction():
                await connection.execute(
                    "SELECT set_config('app.tenant_id', %s, true)",
                    (tenant_id,),
                )
                await connection.execute(
                    "SELECT set_config('app.allowed_datasets', %s, true)",
                    (dataset_id,),
                )
                await connection.execute(
                    sql.SQL("DROP VIEW IF EXISTS {}").format(sql.Identifier(view_name))
                )
                await connection.execute(
                    sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(data_table))
                )
                await connection.execute(
                    sql.SQL("CREATE TABLE {} ({})").format(
                        sql.Identifier(data_table),
                        sql.SQL(", ").join(table_columns),
                    )
                )
                await connection.execute(
                    sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(
                        sql.Identifier(data_table)
                    )
                )
                await connection.execute(
                    sql.SQL("ALTER TABLE {} FORCE ROW LEVEL SECURITY").format(
                        sql.Identifier(data_table)
                    )
                )
                await connection.execute(
                    sql.SQL(
                        "CREATE POLICY {} ON {} USING "
                        "(tenant_id = current_setting('app.tenant_id', true) "
                        "AND dataset_id = ANY(string_to_array("
                        "current_setting('app.allowed_datasets', true), ','))) "
                        "WITH CHECK (tenant_id = current_setting('app.tenant_id', true) "
                        "AND dataset_id = ANY(string_to_array("
                        "current_setting('app.allowed_datasets', true), ',')))"
                    ).format(sql.Identifier(policy_name), sql.Identifier(data_table))
                )
                await connection.execute(
                    sql.SQL(
                        "CREATE VIEW {} WITH (security_barrier = true) AS "
                        "SELECT {} FROM {} WHERE "
                        "tenant_id = current_setting('app.tenant_id', true) "
                        "AND dataset_id = ANY(string_to_array("
                        "current_setting('app.allowed_datasets', true), ','))"
                    ).format(
                        sql.Identifier(view_name),
                        sql.SQL(", ").join(selected_columns),
                        sql.Identifier(data_table),
                    )
                )
                await connection.execute(
                    sql.SQL("REVOKE ALL ON TABLE {} FROM PUBLIC, rag_readonly").format(
                        sql.Identifier(data_table)
                    )
                )
                await connection.execute(
                    sql.SQL("GRANT SELECT ON TABLE {} TO rag_readonly").format(
                        sql.Identifier(view_name)
                    )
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
                        list(columns),
                        masked_columns,
                    ),
                )
                if parameters:
                    await connection.executemany(insert_statement, parameters)

        return CsvDatasetLoadResult(
            tenant_id=tenant_id,
            dataset_id=dataset_id,
            table_name=view_name,
            row_count=len(rows),
            columns=columns,
            masked_columns=tuple(masked_columns),
        )
