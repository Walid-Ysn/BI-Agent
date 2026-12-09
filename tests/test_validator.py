import pytest

from app.validator import SQLValidationError, validate_and_limit_sql


def test_select_allowed_and_limit_added():
    sql = validate_and_limit_sql("SELECT product_category, SUM(price) FROM mart.mart_ventes GROUP BY 1")
    assert "LIMIT 200" in sql.upper()


def test_requested_limit_is_capped():
    sql = validate_and_limit_sql("SELECT order_id FROM mart.mart_ventes LIMIT 10000", max_rows=25)
    assert "LIMIT 25" in sql.upper()


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM mart.mart_ventes",
        "INSERT INTO mart.mart_ventes (order_id) VALUES ('x')",
        "SELECT * INTO hacked FROM mart.mart_ventes",
        "SELECT * FROM raw.olist_orders",
        "SELECT * FROM mart.other_table",
        "SELECT pg_sleep(5) FROM mart.mart_ventes",
        "SELECT pg_catalog.pg_sleep(5) FROM mart.mart_ventes",
        "SELECT current_setting('search_path') FROM mart.mart_ventes",
        "SELECT * FROM mart.mart_ventes FOR UPDATE",
        "SELECT 1; DROP TABLE mart.mart_ventes",
    ],
)
def test_unsafe_sql_is_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_and_limit_sql(sql)


def test_select_with_allowed_cte():
    sql = validate_and_limit_sql(
        "WITH monthly AS (SELECT date_trunc('month', order_date) AS m, SUM(price) AS total "
        "FROM mart.mart_ventes GROUP BY 1) SELECT * FROM monthly"
    )
    assert "LIMIT 200" in sql.upper()


def test_cte_with_write_is_rejected():
    with pytest.raises(SQLValidationError):
        validate_and_limit_sql(
            "WITH x AS (DELETE FROM mart.mart_ventes RETURNING *) SELECT * FROM x"
        )
