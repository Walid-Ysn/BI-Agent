import pytest

from app import main


@pytest.mark.asyncio
async def test_widget_plan_is_executed_and_corrected(monkeypatch):
    async def generate_sql(_question):
        return {
            "summary": "Chiffre d'affaires par état.",
            "widgets": [
                {
                    "title": "CA par état",
                    "chart_type": "bar",
                    "x_axis": "state",
                    "y_axis": "revenue",
                    "sql_query": (
                        "SELECT customer_state AS state, SUM(price) AS revenue "
                        "FROM mart.mart_ventes GROUP BY customer_state"
                    ),
                }
            ],
        }

    def fake_execute_readonly_sql(sql, max_rows=200):
        assert "customer_state" in sql
        return (
            ["customer_state", "revenue"],
            [{"customer_state": "SP", "revenue": 42.0}],
            False,
        )

    monkeypatch.setattr(main, "generate_sql", generate_sql)
    monkeypatch.setattr(main, "execute_readonly_sql", fake_execute_readonly_sql)

    response = await main.ask(main.AskRequest(question="CA par état ?"))

    assert response.summary == "Chiffre d'affaires par état."
    assert len(response.widgets) == 1
    widget = response.widgets[0]
    assert widget.id == "w-1"
    assert widget.x_axis == "customer_state"
    assert widget.y_axis == "revenue"
    assert widget.data == [{"customer_state": "SP", "revenue": 42.0}]
    assert widget.error is None
