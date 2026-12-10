import pytest

from app.validator import SQLValidationError, validate_and_limit_sql


def test_select_allowed_and_limit_added():
    sql = validate_and_limit_sql("SELECT product_category, SUM(price) FROM mart.mart_ventes GROUP BY 1")
    assert "LIMIT 200" in sql.upper()


def test_requested_limit_is_capped():
    sql = validate_and_limit_sql("SELECT order_id FROM mart.mart_ventes LIMIT 10000", max_rows=25)
    assert "LIMIT 25" in sql.upper()


def test_negative_limit_is_replaced_with_safe_limit():
    sql = validate_and_limit_sql(
        "SELECT order_id FROM mart.mart_ventes LIMIT -1",
        max_rows=25,
    )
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


def test_known_columns_through_table_alias_are_allowed():
    sql = validate_and_limit_sql(
        "SELECT v.product_category, SUM(v.price) FROM mart.mart_ventes AS v "
        "GROUP BY v.product_category"
    )
    assert "MART_VENTES AS V" in sql.upper()


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT missing_column FROM mart.mart_ventes",
        "SELECT v.missing_column FROM mart.mart_ventes AS v",
    ],
)
def test_unknown_columns_are_rejected(sql):
    with pytest.raises(SQLValidationError, match="colonne non autorisée"):
        validate_and_limit_sql(sql)


def test_cte_output_columns_are_validated():
    sql = validate_and_limit_sql(
        "WITH monthly AS (SELECT order_date AS month, SUM(price) AS revenue "
        "FROM mart.mart_ventes GROUP BY 1) SELECT monthly.revenue FROM monthly"
    )
    assert "MONTHLY.REVENUE" in sql.upper()


def test_unqualified_cte_projection_column_is_allowed():
    sql = validate_and_limit_sql(
        "WITH orders AS (SELECT order_date FROM mart.mart_ventes) "
        "SELECT order_date FROM orders"
    )
    assert "SELECT ORDER_DATE FROM ORDERS" in sql.upper()


def test_cte_wildcard_exposes_only_allowlisted_columns():
    sql = validate_and_limit_sql(
        "WITH orders AS (SELECT * FROM mart.mart_ventes) "
        "SELECT order_id FROM orders"
    )
    assert "SELECT ORDER_ID FROM ORDERS" in sql.upper()


def test_unknown_cte_output_column_is_rejected():
    with pytest.raises(SQLValidationError, match="colonne non autorisée"):
        validate_and_limit_sql(
            "WITH monthly AS (SELECT order_date AS month FROM mart.mart_ventes) "
            "SELECT monthly.secret FROM monthly"
        )


def test_sqlite_dialect_is_used_for_local_queries():
    sql = validate_and_limit_sql(
        "SELECT strftime('%Y-%m', order_date), SUM(price) "
        "FROM mart_ventes GROUP BY 1",
        source_dialect="sqlite",
    )
    assert "STRFTIME" in sql.upper()
    assert "LIMIT 200" in sql.upper()


def test_cte_with_write_is_rejected():
    with pytest.raises(SQLValidationError):
        validate_and_limit_sql(
            "WITH x AS (DELETE FROM mart.mart_ventes RETURNING *) SELECT * FROM x"
        )
