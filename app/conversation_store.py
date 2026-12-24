from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Engine, text


class ConversationNotFoundError(LookupError):
    """Raised when a requested conversation does not exist."""


def _timestamp() -> datetime:
    return datetime.now(timezone.utc)


class ConversationStore:
    """Small persistence adapter for conversations and their messages."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.is_sqlite = engine.dialect.name == "sqlite"
        self.schema = "" if self.is_sqlite else "app"
        prefix = f"{self.schema}." if self.schema else ""
        self.conversations_table = f"{prefix}conversations"
        self.messages_table = f"{prefix}conversation_messages"
        self._ready = False

    def ensure_ready(self) -> None:
        if self._ready:
            return

        if self.is_sqlite:
            with self.engine.begin() as connection:
                connection.execute(
                    text(
                        f"""
                        CREATE TABLE IF NOT EXISTS {self.conversations_table} (
                            id TEXT PRIMARY KEY,
                            title TEXT NOT NULL,
                            created_at TEXT NOT NULL,
                            updated_at TEXT NOT NULL
                        )
                        """
                    )
                )
                connection.execute(
                    text(
                        f"""
                        CREATE TABLE IF NOT EXISTS {self.messages_table} (
                            id TEXT PRIMARY KEY,
                            conversation_id TEXT NOT NULL,
                            role TEXT NOT NULL,
                            content TEXT NOT NULL,
                            payload TEXT,
                            created_at TEXT NOT NULL,
                            FOREIGN KEY (conversation_id)
                                REFERENCES {self.conversations_table}(id)
                                ON DELETE CASCADE
                        )
                        """
                    )
                )
                connection.execute(
                    text(
                        f"CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation "
                        f"ON {self.messages_table} (conversation_id, created_at)"
                    )
                )
        else:
            with self.engine.connect() as connection:
                connection.execute(text(f"SELECT 1 FROM {self.conversations_table} LIMIT 1"))

        self._ready = True

    def create(self, title: str) -> dict[str, str | int]:
        self.ensure_ready()
        now = _timestamp()
        conversation_id = str(uuid4())
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    f"INSERT INTO {self.conversations_table} "
                    "(id, title, created_at, updated_at) "
                    "VALUES (:id, :title, :created_at, :updated_at)"
                ),
                {
                    "id": conversation_id,
                    "title": title[:120] or "Nouvelle conversation",
                    "created_at": now,
                    "updated_at": now,
                },
            )
        return self.get(conversation_id)

    def list(self) -> list[dict[str, str | int]]:
        self.ensure_ready()
        with self.engine.connect() as connection:
            rows = connection.execute(
                text(
                    f"""
                    SELECT c.id, c.title, c.created_at, c.updated_at,
                           COUNT(m.id) AS message_count
                    FROM {self.conversations_table} AS c
                    LEFT JOIN {self.messages_table} AS m
                      ON m.conversation_id = c.id
                    GROUP BY c.id, c.title, c.created_at, c.updated_at
                    ORDER BY c.updated_at DESC
                    """
                )
            ).mappings()
            return [self._conversation(row) for row in rows]

    def get(self, conversation_id: str) -> dict[str, str | int | list[dict]]:
        self.ensure_ready()
        with self.engine.connect() as connection:
            row = connection.execute(
                text(
                    f"""
                    SELECT c.id, c.title, c.created_at, c.updated_at,
                           COUNT(m.id) AS message_count
                    FROM {self.conversations_table} AS c
                    LEFT JOIN {self.messages_table} AS m
                      ON m.conversation_id = c.id
                    WHERE c.id = :id
                    GROUP BY c.id, c.title, c.created_at, c.updated_at
                    """
                ),
                {"id": conversation_id},
            ).mappings().first()
            if row is None:
                raise ConversationNotFoundError(conversation_id)
            messages = connection.execute(
                text(
                    f"""
                    SELECT id, role, content, payload, created_at
                    FROM {self.messages_table}
                    WHERE conversation_id = :conversation_id
                    ORDER BY created_at ASC, id ASC
                    """
                ),
                {"conversation_id": conversation_id},
            ).mappings()
            result = self._conversation(row)
            result["messages"] = [self._message(message) for message in messages]
            return result

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        payload: dict | None = None,
    ) -> dict:
        self.ensure_ready()
        if role not in {"user", "assistant"}:
            raise ValueError(f"Unsupported conversation role: {role}")
        # Verify the parent before inserting so clients get a clean 404.
        self.get(conversation_id)
        message_id = str(uuid4())
        now = _timestamp()
        payload_json = json.dumps(payload, ensure_ascii=False) if payload is not None else None
        payload_expression = "CAST(:payload AS JSONB)" if not self.is_sqlite else ":payload"
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    f"""
                    INSERT INTO {self.messages_table}
                        (id, conversation_id, role, content, payload, created_at)
                    VALUES (:id, :conversation_id, :role, :content,
                            {payload_expression}, :created_at)
                    """
                ),
                {
                    "id": message_id,
                    "conversation_id": conversation_id,
                    "role": role,
                    "content": content,
                    "payload": payload_json,
                    "created_at": now,
                },
            )
            connection.execute(
                text(
                    f"UPDATE {self.conversations_table} "
                    "SET updated_at = :updated_at WHERE id = :id"
                ),
                {"updated_at": now, "id": conversation_id},
            )
        return {"id": message_id, "role": role, "content": content, "payload": payload, "created_at": now.isoformat()}

    def model_history(self, conversation_id: str) -> list[dict[str, str]]:
        conversation = self.get(conversation_id)
        history = []
        for message in conversation["messages"][-20:]:
            if message["role"] == "user":
                history.append({"role": "user", "content": message["content"]})
                continue
            payload = message.get("payload") or {"explanation": message["content"]}
            history.append(
                {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "status": payload.get("status"),
                            "sql": payload.get("sql"),
                            "assumptions": payload.get("assumptions", []),
                            "explanation": payload.get("explanation"),
                        },
                        ensure_ascii=False,
                    ),
                }
            )
        return history

    def _conversation(self, row) -> dict[str, str | int]:
        return {
            "id": row["id"],
            "title": row["title"],
            "created_at": self._iso(row["created_at"]),
            "updated_at": self._iso(row["updated_at"]),
            "message_count": int(row.get("message_count", 0) or 0),
        }

    def _message(self, row) -> dict:
        payload = row["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload) if payload else None
        return {
            "id": row["id"],
            "role": row["role"],
            "content": row["content"],
            "payload": payload,
            "created_at": self._iso(row["created_at"]),
        }

    @staticmethod
    def _iso(value) -> str:
        return value.isoformat() if hasattr(value, "isoformat") else str(value)
