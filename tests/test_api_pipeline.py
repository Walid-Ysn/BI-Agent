import pytest

from app import main


@pytest.mark.asyncio
async def test_arbitrary_question_is_executed(monkeypatch):
    async def generate_sql(_question):
        return {
            "status": "ok",
            "sql": "SELECT COUNT(*) FROM mart.mart_ventes",
            "assumptions": [],
            "clarification_question": None,
        }

    def fake_run_readonly_query(sql):
        assert "COUNT(*)" in sql
        return ["COUNT(*)"], [{"COUNT(*)": 42}], False

    monkeypatch.setattr(main, "generate_sql", generate_sql)
    monkeypatch.setattr(main, "run_readonly_query", fake_run_readonly_query)

    response = await main.ask(
        main.AskRequest(question="Show total orders ?")
    )

    assert response.status == "ok"
    assert response.sql is not None
