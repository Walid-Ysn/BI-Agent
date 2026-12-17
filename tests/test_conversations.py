from pathlib import Path

from sqlalchemy import create_engine

from app.main import build_model_messages
from app.conversation_store import ConversationStore


def test_conversation_store_persists_messages_and_model_history(tmp_path: Path) -> None:
    database_path = tmp_path / "conversation.sqlite3"
    engine = create_engine(f"sqlite+pysqlite:///{database_path}")
    store = ConversationStore(engine)

    conversation = store.create("Chiffre d’affaires")
    store.add_message(conversation["id"], "user", "Quel est le chiffre d’affaires ?")
    store.add_message(
        conversation["id"],
        "assistant",
        "Résultat calculé.",
        payload={"status": "ok", "sql": "SELECT SUM(price) FROM mart_ventes", "assumptions": []},
    )

    reloaded = ConversationStore(create_engine(f"sqlite+pysqlite:///{database_path}"))
    detail = reloaded.get(conversation["id"])

    assert detail["title"] == "Chiffre d’affaires"
    assert detail["message_count"] == 2
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]
    assert reloaded.model_history(conversation["id"])[1]["role"] == "assistant"
    assert "SUM(price)" in reloaded.model_history(conversation["id"])[1]["content"]


def test_conversation_list_orders_by_recent_activity(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'conversation.sqlite3'}")
    store = ConversationStore(engine)

    first = store.create("Première")
    second = store.create("Deuxième")
    store.add_message(second["id"], "user", "Question récente")

    conversations = store.list()

    assert [item["title"] for item in conversations] == ["Deuxième", "Première"]


def test_model_messages_include_previous_turns_before_new_question() -> None:
    messages = build_model_messages(
        "Et par mois ?",
        [
            {"role": "user", "content": "Quel est le chiffre d’affaires ?"},
            {"role": "assistant", "content": '{"status":"ok","sql":"SELECT SUM(price)"}'},
        ],
    )

    assert messages[-3]["role"] == "user"
    assert messages[-2]["role"] == "assistant"
    assert messages[-1] == {"role": "user", "content": "Et par mois ?"}
