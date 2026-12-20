"""Load synthetic CSV datasets into DuckDB and write CSV files."""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from pathlib import Path

import duckdb
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pme_finance_mcp.data.schema import COLUMNS, DDL, MONTH_PATTERN, TABLES

_METADATA_KEYS = ("data_version", "start_month", "end_month", "opening_balance_cents")


class DatasetError(Exception):
    """Raised when a dataset cannot be loaded."""


class Metadata(BaseModel):
    """Dataset metadata."""

    model_config = ConfigDict(frozen=True)

    company: dict[str, str]
    seed: int
    start_month: str = Field(pattern=MONTH_PATTERN)
    end_month: str = Field(pattern=MONTH_PATTERN)
    months: int
    opening_balance_cents: int
    data_version: str


def load_metadata(data_dir: Path) -> Metadata:
    """Read and validate metadata.json from a dataset directory."""
    path = data_dir / "metadata.json"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise DatasetError(f"missing metadata file: {path}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DatasetError(f"invalid metadata file {path}: {exc}") from exc
    try:
        return Metadata.model_validate(payload)
    except ValidationError as exc:
        raise DatasetError(f"invalid metadata file {path}: {exc}") from exc


def connect(data_dir: Path, database: str = ":memory:") -> duckdb.DuckDBPyConnection:
    """Create an in-memory or file-backed DuckDB database loaded with a dataset."""
    metadata = load_metadata(data_dir)
    connection = duckdb.connect(database)
    try:
        for table in TABLES:
            connection.execute(DDL[table])
        for table in TABLES:
            path = data_dir / f"{table}.csv"
            if not path.is_file():
                raise DatasetError(f"missing CSV file for table {table}: {path}")
            types = dict(
                connection.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_name = ?",
                    [table],
                ).fetchall()
            )
            columns = ", ".join(f"'{column}': '{types[column]}'" for column in COLUMNS[table])
            columns_clause = "{" + columns + "}"
            statement = (
                f"INSERT INTO {table} SELECT * FROM read_csv(?, header = true, "  # noqa: S608 - table and column names come from module constants
                f"nullstr = '', delim = ',', auto_detect = false, columns = {columns_clause})"
            )
            connection.execute(statement, [str(path)])
        connection.execute("CREATE TABLE metadata (key VARCHAR, value VARCHAR)")
        for key in _METADATA_KEYS:
            connection.execute(
                "INSERT INTO metadata (key, value) VALUES (?, ?)",
                [key, str(getattr(metadata, key))],
            )
    except Exception:
        connection.close()
        raise
    return connection


def _csv_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    return str(value)


def write_csv(path: Path, table: str, rows: Sequence[BaseModel]) -> None:
    """Write rows to a CSV file in the canonical column order."""
    try:
        columns = COLUMNS[table]
    except KeyError as exc:
        raise ValueError(f"unknown table: {table}") from exc
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            values = row.model_dump(mode="json")
            writer.writerow([_csv_value(values[column]) for column in columns])
