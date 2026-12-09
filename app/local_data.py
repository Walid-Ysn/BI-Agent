from __future__ import annotations

import csv
import os
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path

import sqlglot
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL
from sqlalchemy.pool import NullPool

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_MART_PATH = DEFAULT_DATA_DIR / "olist_mart.sqlite3"

REQUIRED_CSV_FILES = (
    "olist_customers_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
)

CREATE_MART_SQL = """
CREATE TABLE mart_ventes (
    order_id TEXT NOT NULL,
    order_date TEXT NOT NULL,
    customer_state TEXT,
    product_category TEXT,
    seller_state TEXT,
    order_status TEXT NOT NULL,
    price REAL NOT NULL,
    freight_value REAL NOT NULL,
    review_score REAL,
    delivery_days INTEGER
);
CREATE INDEX idx_mart_ventes_order_date ON mart_ventes(order_date);
CREATE INDEX idx_mart_ventes_category ON mart_ventes(product_category);
"""

INSERT_MART_SQL = """
INSERT INTO mart_ventes (
    order_id, order_date, customer_state, product_category, seller_state,
    order_status, price, freight_value, review_score, delivery_days
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def _read_rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from csv.DictReader(source)


def _date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def build_local_mart(data_dir: Path, output_path: Path) -> int:
    data_dir = data_dir.resolve()
    output_path = output_path.resolve()
    missing = [name for name in REQUIRED_CSV_FILES if not (data_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Fichiers CSV Olist manquants dans {data_dir}: {', '.join(missing)}"
        )

    translations = {
        row["product_category_name"]: row["product_category_name_english"]
        for row in _read_rows(data_dir / "product_category_name_translation.csv")
    }
    customers = {
        row["customer_id"]: row["customer_state"] or None
        for row in _read_rows(data_dir / "olist_customers_dataset.csv")
    }
    products = {}
    for row in _read_rows(data_dir / "olist_products_dataset.csv"):
        category = row["product_category_name"] or None
        products[row["product_id"]] = translations.get(category, category) if category else None
    sellers = {
        row["seller_id"]: row["seller_state"] or None
        for row in _read_rows(data_dir / "olist_sellers_dataset.csv")
    }

    orders = {}
    for row in _read_rows(data_dir / "olist_orders_dataset.csv"):
        purchased = _date(row["order_purchase_timestamp"])
        if purchased is None:
            raise ValueError(f"Date de commande manquante pour l'identifiant {row['order_id']}.")
        delivered = _date(row["order_delivered_customer_date"])
        delivery_days = (delivered.date() - purchased.date()).days if delivered else None
        orders[row["order_id"]] = (
            purchased.date().isoformat(),
            row["customer_id"],
            row["order_status"],
            delivery_days,
        )

    review_totals: dict[str, int] = defaultdict(int)
    review_counts: dict[str, int] = defaultdict(int)
    for row in _read_rows(data_dir / "olist_order_reviews_dataset.csv"):
        if row["review_score"]:
            review_totals[row["order_id"]] += int(row["review_score"])
            review_counts[row["order_id"]] += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name(output_path.name + ".tmp")
    if temporary_path.exists():
        temporary_path.unlink()

    row_count = 0

    def item_rows():
        nonlocal row_count
        for item in _read_rows(data_dir / "olist_order_items_dataset.csv"):
            order_id = item["order_id"]
            order = orders.get(order_id)
            if order is None:
                raise ValueError(f"Commande introuvable pour un article de la commande {order_id}.")
            order_date, customer_id, order_status, delivery_days = order
            review_count = review_counts.get(order_id, 0)
            review_score = (
                review_totals[order_id] / review_count if review_count else None
            )
            row_count += 1
            yield (
                order_id,
                order_date,
                customers.get(customer_id),
                products.get(item["product_id"]),
                sellers.get(item["seller_id"]),
                order_status,
                float(item["price"]),
                float(item["freight_value"]),
                review_score,
                delivery_days,
            )

    try:
        with closing(sqlite3.connect(temporary_path)) as connection:
            with connection:
                connection.executescript(CREATE_MART_SQL)
                connection.executemany(INSERT_MART_SQL, item_rows())
        os.replace(temporary_path, output_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    return row_count


def create_readonly_local_engine(database_path: Path) -> Engine:
    database_path = database_path.resolve()
    if not database_path.is_file():
        raise FileNotFoundError(
            f"Datamart local introuvable : {database_path}. "
            "Exécutez `python -m scripts.import_olist` avant de démarrer l'API."
        )

    engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(database_path)),
        poolclass=NullPool,
        connect_args={"timeout": 5},
    )

    @event.listens_for(engine, "connect")
    def set_read_only(dbapi_connection, _connection_record) -> None:
        dbapi_connection.execute("PRAGMA query_only = ON").close()
        dbapi_connection.execute("SELECT 1 FROM mart_ventes LIMIT 0").close()

    return engine


def render_validated_sql(sql: str, dialect: str) -> str:
    if dialect != "sqlite":
        return sql

    tree = sqlglot.parse_one(sql, read="postgres")
    for total in tree.find_all(sqlglot.exp.Sum):
        if (
            isinstance(total.this, sqlglot.exp.Column)
            and total.this.name.lower() in {"price", "freight_value"}
        ):
            total.replace(
                sqlglot.exp.Round(
                    this=total.copy(),
                    decimals=sqlglot.exp.Literal.number(2),
                )
            )
    for table in tree.find_all(sqlglot.exp.Table):
        table.set("db", None)
        table.set("catalog", None)
    return tree.sql(dialect="sqlite")
