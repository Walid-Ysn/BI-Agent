from __future__ import annotations

import os
import re
from functools import lru_cache
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from app.local_data import DEFAULT_MART_PATH, create_readonly_local_engine

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://text2sql_ro:text2sql_ro_dev@localhost:5432/text2sql",
)
MAX_ROWS = int(os.getenv("MAX_ROWS", "200"))

_READONLY_START = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
_FORBIDDEN_KEYWORDS = ("DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE")


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the reusable read-only engine for the configured database."""
    if DATABASE_URL.startswith("sqlite:"):
        local_path = Path(os.getenv("LOCAL_MART_PATH", DEFAULT_MART_PATH))
        return create_readonly_local_engine(local_path)
    return create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=0,
    )


def is_readonly_sql(query: str) -> bool:
    """Check that the query is a single read-only statement."""
    if not _READONLY_START.match(query):
        return False
    for keyword in _FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{keyword}\b", query, re.IGNORECASE):
            return False
    return True


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def execute_readonly_sql(query: str, max_rows: int = MAX_ROWS) -> tuple[list[str], list[dict[str, Any]], bool]:
    """Execute a read-only query and return columns, JSON-safe records and truncation flag."""
    if not is_readonly_sql(query):
        raise ValueError("Requête non autorisée")

    engine = get_engine()
    with engine.connect() as connection:
        result = connection.execute(text(query))
        columns = list(result.keys())
        rows = result.fetchmany(max_rows + 1)
        truncated = len(rows) > max_rows
        rows = rows[:max_rows]
        records = [
            {column: _json_safe(value) for column, value in zip(columns, row)}
            for row in rows
        ]
        return columns, records, truncated


def get_table_columns(table_name: str = "mart_ventes") -> list[str]:
    """Return the column names of a table using SQLAlchemy inspector."""
    engine = get_engine()
    inspector = inspect(engine)
    return [column["name"] for column in inspector.get_columns(table_name)]
