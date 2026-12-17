from decimal import Decimal

from app.main import build_chart_hint


def test_chart_hint_suggests_bar_for_dimension_and_measure() -> None:
    hint = build_chart_hint(
        ["product_category", "revenue"],
        [
            {"product_category": "books", "revenue": Decimal("84.90")},
            {"product_category": "home", "revenue": Decimal("149.00")},
        ],
    )

    assert hint == {
        "type": "bar",
        "x": "product_category",
        "y": ["revenue"],
        "reason": "Une dimension et une ou plusieurs mesures numériques sont disponibles.",
    }


def test_chart_hint_suggests_kpi_for_single_aggregate() -> None:
    hint = build_chart_hint(["total_revenue"], [{"total_revenue": Decimal("233.90")}])

    assert hint is not None
    assert hint["type"] == "kpi"
    assert hint["value"] == "total_revenue"


def test_chart_hint_is_absent_when_result_has_no_numeric_measure() -> None:
    assert build_chart_hint(["product_category"], [{"product_category": "books"}]) is None
