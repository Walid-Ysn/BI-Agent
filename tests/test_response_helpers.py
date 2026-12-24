from app.main import WidgetPlan, _adjust_widget


def test_adjust_widget_keeps_valid_axes_and_bar() -> None:
    widget = WidgetPlan(
        title="CA par catégorie",
        chart_type="bar",
        x_axis="product_category",
        y_axis="revenue",
        sql_query="SELECT product_category AS product_category, SUM(price) AS revenue FROM mart_ventes GROUP BY product_category",
    )
    columns = ["product_category", "revenue"]
    records = [
        {"product_category": "books", "revenue": 84.9},
        {"product_category": "home", "revenue": 149.0},
    ]

    x_axis, y_axis, chart_type = _adjust_widget(widget, columns, records)

    assert x_axis == "product_category"
    assert y_axis == "revenue"
    assert chart_type == "bar"


def test_adjust_widget_marks_single_aggregate_as_kpi() -> None:
    widget = WidgetPlan(
        title="CA total",
        chart_type="bar",
        x_axis="total_revenue",
        y_axis="total_revenue",
        sql_query="SELECT SUM(price) AS total_revenue FROM mart_ventes",
    )
    columns = ["total_revenue"]
    records = [{"total_revenue": 233.9}]

    _, y_axis, chart_type = _adjust_widget(widget, columns, records)

    assert y_axis == "total_revenue"
    assert chart_type == "kpi"


def test_adjust_widget_falls_back_to_table_without_numeric_column() -> None:
    widget = WidgetPlan(
        title="Catégories",
        chart_type="bar",
        x_axis="product_category",
        y_axis="revenue",
        sql_query="SELECT product_category AS product_category FROM mart_ventes",
    )
    columns = ["product_category"]
    records = [{"product_category": "books"}, {"product_category": "home"}]

    x_axis, y_axis, chart_type = _adjust_widget(widget, columns, records)

    assert x_axis == "product_category"
    assert y_axis == ""
    assert chart_type == "table"
