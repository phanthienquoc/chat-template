"""Schema-driven CSV validation and row-to-text serialization."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CsvColumn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source: str | None = None
    data_type: Literal["string", "integer", "number", "date", "boolean"] = "string"
    pii: bool = False
    required: bool = False


class CsvSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    dataset_name: str = Field(min_length=1)
    primary_key: str = Field(min_length=1)
    columns: dict[str, CsvColumn] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_column_mapping(self) -> "CsvSchema":
        if self.primary_key not in self.columns:
            raise ValueError("primary_key must reference a configured column")
        if self.columns[self.primary_key].pii:
            raise ValueError("primary_key cannot be marked as PII")
        normalized_sources = [
            normalize_column_name(column.source or name)
            for name, column in self.columns.items()
        ]
        if len(set(normalized_sources)) != len(normalized_sources):
            raise ValueError("CSV schema maps multiple columns to the same source")
        for name in self.columns:
            normalize_column_name(name)
        return self


class CsvRowDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    row_id: str
    text: str
    metadata: dict[str, str]


def normalize_column_name(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip()).strip("_").lower()
    if not normalized:
        raise ValueError("CSV column names must contain letters or numbers")
    return normalized


def _normalize_value(value: str | None, data_type: str) -> str:
    raw = (value or "").strip()
    if raw.casefold() in {"", "null", "none", "n/a", "na"}:
        return "null"
    if data_type == "integer":
        try:
            return str(int(raw))
        except ValueError as exc:
            raise ValueError(f"invalid integer value: {raw}") from exc
    if data_type == "number":
        try:
            number = Decimal(raw)
            if not number.is_finite():
                raise ValueError(f"invalid numeric value: {raw}")
            return format(number.normalize(), "f")
        except InvalidOperation as exc:
            raise ValueError(f"invalid numeric value: {raw}") from exc
    if data_type == "date":
        try:
            return date.fromisoformat(raw).isoformat()
        except ValueError:
            try:
                return datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat()
            except ValueError as exc:
                raise ValueError(f"invalid date value: {raw}") from exc
    if data_type == "boolean":
        normalized = raw.casefold()
        if normalized in {"true", "1", "yes", "y"}:
            return "true"
        if normalized in {"false", "0", "no", "n"}:
            return "false"
        raise ValueError(f"invalid boolean value: {raw}")
    return raw


def serialize_csv(
    content: bytes | str,
    schema: CsvSchema,
    *,
    exclude_pii: bool = True,
) -> list[CsvRowDocument]:
    try:
        text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc
    if not text.strip():
        raise ValueError("CSV must include a header row")
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if not reader.fieldnames:
            raise ValueError("CSV must include a header row")
        normalized_headers = [normalize_column_name(header) for header in reader.fieldnames]
        if len(set(normalized_headers)) != len(normalized_headers):
            raise ValueError("CSV contains duplicate normalized column names")
        source_to_target = {
            normalize_column_name(column.source or name): name
            for name, column in schema.columns.items()
        }
        available = set(normalized_headers)
        expected_sources = set(source_to_target)
        missing = {
            source for source in expected_sources
            if source not in available and schema.columns[source_to_target[source]].required
        }
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")
        primary_source = normalize_column_name(
            schema.columns[schema.primary_key].source or schema.primary_key
        )
        if primary_source not in available:
            raise ValueError(f"CSV is missing primary key column: {primary_source}")

        rows: list[CsvRowDocument] = []
        seen_ids: set[str] = set()
        for row_number, raw_row in enumerate(reader, start=2):
            if None in raw_row:
                raise ValueError(f"row {row_number} contains more values than the header")
            normalized_row = {
                normalize_column_name(key): value
                for key, value in raw_row.items()
                if key is not None
            }
            values: dict[str, str] = {}
            metadata: dict[str, str] = {"dataset": schema.dataset_name}
            for target_name, column in schema.columns.items():
                source_name = normalize_column_name(column.source or target_name)
                if source_name not in normalized_row:
                    if column.required:
                        raise ValueError(
                            f"row {row_number} is missing required column {source_name}"
                        )
                    continue
                normalized_value = _normalize_value(
                    normalized_row[source_name], column.data_type
                )
                if column.required and normalized_value == "null":
                    raise ValueError(
                        f"row {row_number} has an empty required column {source_name}"
                    )
                if target_name == schema.primary_key:
                    metadata["row_id"] = normalized_value
                if column.pii and exclude_pii:
                    continue
                values[target_name] = normalized_value
            row_id = metadata.get("row_id", "")
            if not row_id or row_id == "null":
                raise ValueError(f"row {row_number} has an empty primary key")
            if row_id in seen_ids:
                raise ValueError(f"row {row_number} has duplicate primary key: {row_id}")
            seen_ids.add(row_id)
            serialized = "\\n".join(f"{key}: {value}" for key, value in values.items())
            rows.append(CsvRowDocument(row_id=row_id, text=serialized, metadata=metadata))
        return rows
    except csv.Error as exc:
        raise ValueError(f"CSV parsing failed near line {reader.line_num}: {exc}") from exc
