import csv
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.local_data import (
    build_local_mart,
    create_readonly_local_engine,
    render_validated_sql,
)
from app.validator import validate_and_limit_sql


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def olist_csv_dir(tmp_path: Path) -> Path:
    write_csv(
        tmp_path / "product_category_name_translation.csv",
        ["product_category_name", "product_category_name_english"],
        [{"product_category_name": "casa", "product_category_name_english": "home"}],
    )
    write_csv(
        tmp_path / "olist_customers_dataset.csv",
        ["customer_id", "customer_state"],
        [{"customer_id": "customer-1", "customer_state": "SP"}],
    )
    write_csv(
        tmp_path / "olist_orders_dataset.csv",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_delivered_customer_date",
        ],
        [
            {
                "order_id": "order-1",
                "customer_id": "customer-1",
                "order_status": "delivered",
                "order_purchase_timestamp": "2018-01-01 10:00:00",
                "order_delivered_customer_date": "2018-01-03 10:00:00",
            },
            {
                "order_id": "order-2",
                "customer_id": "customer-1",
                "order_status": "canceled",
                "order_purchase_timestamp": "2018-02-01 10:00:00",
                "order_delivered_customer_date": "",
            },
        ],
    )
    write_csv(
        tmp_path / "olist_order_items_dataset.csv",
        ["order_id", "product_id", "seller_id", "price", "freight_value"],
        [
            {
                "order_id": "order-1",
                "product_id": "product-1",
                "seller_id": "seller-1",
                "price": "25.50",
                "freight_value": "4.00",
            },
            {
                "order_id": "order-2",
                "product_id": "product-2",
                "seller_id": "seller-1",
                "price": "10.00",
                "freight_value": "2.00",
            },
        ],
    )
    write_csv(
        tmp_path / "olist_order_reviews_dataset.csv",
        ["order_id", "review_score"],
        [{"order_id": "order-1", "review_score": "5"}],
    )
    write_csv(
        tmp_path / "olist_products_dataset.csv",
        ["product_id", "product_category_name"],
        [
            {"product_id": "product-1", "product_category_name": "casa"},
            {"product_id": "product-2", "product_category_name": ""},
        ],
    )
    write_csv(
        tmp_path / "olist_sellers_dataset.csv",
        ["seller_id", "seller_state"],
        [{"seller_id": "seller-1", "seller_state": "RJ"}],
    )
    return tmp_path


def test_build_local_mart_joins_olist_csvs(olist_csv_dir: Path, tmp_path: Path) -> None:
    database_path = tmp_path / "olist_mart.sqlite3"

    row_count = build_local_mart(olist_csv_dir, database_path)

    assert row_count == 2
    with closing(sqlite3.connect(database_path)) as connection:
        rows = connection.execute(
            "SELECT order_id, order_date, customer_state, product_category, seller_state, "
            "order_status, price, freight_value, review_score, delivery_days "
            "FROM mart_ventes ORDER BY order_id"
        ).fetchall()
    assert rows == [
        ("order-1", "2018-01-01", "SP", "home", "RJ", "delivered", 25.5, 4.0, 5.0, 2),
        ("order-2", "2018-02-01", "SP", None, "RJ", "canceled", 10.0, 2.0, None, None),
    ]


def test_local_engine_is_read_only(olist_csv_dir: Path, tmp_path: Path) -> None:
    database_path = tmp_path / "olist_mart.sqlite3"
    build_local_mart(olist_csv_dir, database_path)
    engine = create_readonly_local_engine(database_path)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT COUNT(*) FROM mart_ventes")).scalar_one() == 2

        def delete_row() -> None:
            with engine.begin() as connection:
                connection.execute(text("DELETE FROM mart_ventes"))

        with pytest.raises(SQLAlchemyError):
            delete_row()
    finally:
        engine.dispose()


def test_validated_postgres_sql_renders_for_local_sqlite() -> None:
    sql = validate_and_limit_sql(
        "SELECT strftime('%Y-%m', order_date), SUM(price), SUM(freight_value) "
        "FROM mart.mart_ventes GROUP BY 1"
    )

    rendered = render_validated_sql(sql, "sqlite")

    assert "FROM mart_ventes" in rendered
    assert "STRFTIME" in rendered.upper()
    assert "ROUND(SUM(PRICE), 2)" in rendered.upper()
    assert "ROUND(SUM(FREIGHT_VALUE), 2)" in rendered.upper()
