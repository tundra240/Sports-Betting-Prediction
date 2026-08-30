"""Derives DuckDB table DDL directly from a Pydantic v2 contract model, and
provides matching row (de)serialization. The schema is never hand-copied
anywhere else — it's read straight off the model's fields every time DDL
is generated or a row is written/read — so a contract and its table can
never drift apart the way two independently maintained schemas could.

Fields that are themselves a nested BaseModel, a list of BaseModel, or a
dict are stored as a JSON string column: DuckDB has no generic way to
express an arbitrary nested Pydantic model as native column types, and
round-tripping through JSON is exact for anything `model_dump(mode="json")`
can already produce. Scalar fields and (arbitrarily nested) lists of
scalars map to native DuckDB types instead, since those are what the
simulation/feature code actually queries in bulk.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from types import UnionType
from typing import Annotated, Any, Union, get_args, get_origin
from uuid import UUID

from pydantic import BaseModel

_SCALAR_DUCKDB_TYPES: dict[Any, str] = {
    str: "VARCHAR",
    int: "BIGINT",
    float: "DOUBLE",
    bool: "BOOLEAN",
    Decimal: "DECIMAL(18,4)",
    # TIMESTAMPTZ, not TIMESTAMP: every datetime field in the contracts is
    # timezone-aware, and TIMESTAMP would silently drop that on round-trip.
    datetime: "TIMESTAMPTZ",
    date: "DATE",
    UUID: "UUID",
}


def _unwrap(annotation: Any) -> tuple[Any, bool]:
    """Strip Annotated[...] metadata and Optional/Union[None] wrappers, in
    whatever order they're nested, returning (bare_type, nullable).
    """
    nullable = False
    while True:
        origin = get_origin(annotation)
        if origin is Annotated:
            annotation = get_args(annotation)[0]
            continue
        if origin in (Union, UnionType):
            args = [a for a in get_args(annotation) if a is not type(None)]
            if len(args) == 1:
                nullable = True
                annotation = args[0]
                continue
        break
    return annotation, nullable


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    duckdb_type: str
    nullable: bool
    is_json: bool  # stored as a JSON string; needs (de)serializing at the boundary


def _column_spec(field_name: str, annotation: Any) -> ColumnSpec:
    inner, nullable = _unwrap(annotation)

    if isinstance(inner, type) and issubclass(inner, Enum):
        return ColumnSpec(field_name, "VARCHAR", nullable, is_json=False)

    if inner in _SCALAR_DUCKDB_TYPES:
        return ColumnSpec(field_name, _SCALAR_DUCKDB_TYPES[inner], nullable, is_json=False)

    if get_origin(inner) is list:
        (item_type,) = get_args(inner)
        item_spec = _column_spec(field_name, item_type)
        if not item_spec.is_json:
            return ColumnSpec(field_name, f"{item_spec.duckdb_type}[]", nullable, is_json=False)

    # dicts, nested BaseModels, and lists of BaseModels round-trip as JSON.
    return ColumnSpec(field_name, "VARCHAR", nullable, is_json=True)


def _field_specs(model: type[BaseModel]) -> list[ColumnSpec]:
    return [
        _column_spec(name, field_info.annotation) for name, field_info in model.model_fields.items()
    ]


def table_ddl(model: type[BaseModel], table_name: str) -> str:
    columns = []
    for spec in _field_specs(model):
        not_null = "" if spec.nullable else " NOT NULL"
        columns.append(f"    {spec.name} {spec.duckdb_type}{not_null}")
    columns_sql = ",\n".join(columns)
    return f"CREATE TABLE IF NOT EXISTS {table_name} (\n{columns_sql}\n)"


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    return value


def model_to_row(instance: BaseModel) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for field_name, field_info in type(instance).model_fields.items():
        spec = _column_spec(field_name, field_info.annotation)
        value = getattr(instance, field_name)
        if value is None:
            row[field_name] = None
        elif spec.is_json:
            row[field_name] = json.dumps(_to_jsonable(value))
        elif isinstance(value, Enum):
            row[field_name] = value.value
        elif isinstance(value, UUID):
            row[field_name] = str(value)
        else:
            row[field_name] = value
    return row


def row_to_model(model: type[BaseModel], row: dict[str, Any]) -> BaseModel:
    data: dict[str, Any] = {}
    for field_name, field_info in model.model_fields.items():
        spec = _column_spec(field_name, field_info.annotation)
        value = row[field_name]
        if value is not None and spec.is_json:
            value = json.loads(value)
        data[field_name] = value
    return model.model_validate(data)
