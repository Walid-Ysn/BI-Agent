import pytest

from app.query_intent import find_metric_mismatches


@pytest.mark.parametrize(
    ("question", "sql"),
    [
        (
            "Quel est le chiffre d’affaires par catégorie ?",
            "SELECT product_category, SUM(price) FROM mart.mart_ventes GROUP BY 1",
        ),
        (
            "Show sales revenue by category",
            "SELECT product_category, SUM(price) FROM mart.mart_ventes GROUP BY 1",
        ),
        (
            "Quels sont les frais de port par état ?",
            "SELECT customer_state, SUM(freight_value) FROM mart.mart_ventes GROUP BY 1",
        ),
        (
            "How many orders were placed by month?",
            "SELECT DATE_TRUNC('month', order_date), COUNT(DISTINCT order_id) "
            "FROM mart.mart_ventes GROUP BY 1",
        ),
        (
            "Quel est le délai moyen de livraison par état ?",
            "SELECT customer_state, AVG(delivery_days) FROM mart.mart_ventes GROUP BY 1",
        ),
        (
            "What is the average review score?",
            "SELECT AVG(review_score) FROM mart.mart_ventes",
        ),
        (
            "What are the average review scores?",
            "SELECT AVG(review_score) FROM mart.mart_ventes",
        ),
    ],
)
def test_matching_metric_intents_are_accepted(question, sql):
    assert find_metric_mismatches(question, sql) == []


@pytest.mark.parametrize(
    ("question", "sql", "expected_mismatch"),
    [
        (
            "Quel est le chiffre d’affaires par catégorie ?",
            "SELECT product_category, SUM(freight_value) "
            "FROM mart.mart_ventes GROUP BY 1",
            "chiffre d'affaires",
        ),
        (
            "How many orders were placed?",
            "SELECT COUNT(*) FROM mart.mart_ventes",
            "nombre de commandes",
        ),
        (
            "What is the average delivery time?",
            "SELECT AVG(price) FROM mart.mart_ventes",
            "délai moyen de livraison",
        ),
        (
            "Quelle est la note moyenne des avis ?",
            "SELECT AVG(price) FROM mart.mart_ventes",
            "moyenne des notes",
        ),
        (
            "Show review scores by category",
            "SELECT product_category FROM mart.mart_ventes GROUP BY 1",
            "notes et avis",
        ),
    ],
)
def test_metric_intent_mismatches_are_reported(question, sql, expected_mismatch):
    assert expected_mismatch in find_metric_mismatches(question, sql)


def test_unrecognized_metric_phrase_does_not_create_false_mismatch():
    sql = "SELECT order_status, COUNT(*) FROM mart.mart_ventes GROUP BY 1"
    assert find_metric_mismatches("Show orders by status", sql) == []


def test_sqlite_dialect_is_supported_for_metric_checks():
    sql = "SELECT strftime('%Y-%m', order_date), SUM(price) FROM mart_ventes GROUP BY 1"
    assert find_metric_mismatches("Sales revenue by month", sql, dialect="sqlite") == []


def test_metric_selected_from_cte_is_checked_through_its_output():
    sql = (
        "WITH revenue AS (SELECT SUM(price) AS total FROM mart.mart_ventes) "
        "SELECT total FROM revenue"
    )
    assert find_metric_mismatches("What is the revenue?", sql) == []


def test_unused_cte_metric_does_not_satisfy_requested_intent():
    sql = (
        "WITH revenue AS (SELECT SUM(price) AS total FROM mart.mart_ventes), "
        "freight AS (SELECT SUM(freight_value) AS total FROM mart.mart_ventes) "
        "SELECT total FROM freight"
    )
    assert "chiffre d'affaires" in find_metric_mismatches("What is the revenue?", sql)
