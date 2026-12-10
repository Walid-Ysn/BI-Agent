import pytest

from app import main


@pytest.mark.asyncio
async def test_metric_mismatch_is_returned_without_executing_sql(monkeypatch):
    async def generate_sql(_question):
        return {
            "status": "ok",
            "sql": "SELECT SUM(freight_value) FROM mart.mart_ventes",
            "assumptions": [],
            "clarification_question": None,
        }

    def fail_if_executed(_sql):
        pytest.fail("SQL execution must not run when metric intent does not match")

    monkeypatch.setattr(main, "generate_sql", generate_sql)
    monkeypatch.setattr(main, "run_readonly_query", fail_if_executed)

    response = await main.ask(
        main.AskRequest(question="Quel est le chiffre d'affaires des articles ?")
    )

    assert response.status == "needs_clarification"
    assert response.sql is None
