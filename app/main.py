from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx
import sqlglot
from fastapi import FastAPI, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL
from sqlalchemy.pool import NullPool

from app.database import execute_readonly_sql, get_engine, get_table_columns
from app.local_data import DEFAULT_MART_PATH, render_validated_sql
from app.conversation_store import ConversationNotFoundError, ConversationStore
from app.validator import SQLValidationError, validate_and_limit_sql

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("text2sql")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://text2sql_ro:text2sql_ro_dev@localhost:5432/text2sql",
)
LOCAL_DATA_MODE = DATABASE_URL.startswith("sqlite:")
LOCAL_MART_PATH = Path(os.getenv("LOCAL_MART_PATH", DEFAULT_MART_PATH))
LOCAL_CONVERSATION_PATH = Path(
    os.getenv("LOCAL_CONVERSATION_PATH", LOCAL_MART_PATH.with_name("conversations.sqlite3"))
)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:12b")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "240"))
MAX_ROWS = int(os.getenv("MAX_ROWS", "200"))
QUERY_TIMEOUT_MS = int(os.getenv("QUERY_TIMEOUT_MS", "5000"))
CONVERSATION_DATABASE_URL = os.getenv("CONVERSATION_DATABASE_URL")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

engine: Engine = get_engine()
if LOCAL_DATA_MODE:
    conversation_engine: Engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(LOCAL_CONVERSATION_PATH)),
        poolclass=NullPool,
    )
else:
    conversation_engine = (
        create_engine(CONVERSATION_DATABASE_URL, pool_pre_ping=True, pool_size=2, max_overflow=0)
        if CONVERSATION_DATABASE_URL
        else None
    )
conversation_store = ConversationStore(conversation_engine) if conversation_engine else None
app = FastAPI(title="Assistant BI Text-to-SQL MVP", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class WidgetPlan(BaseModel):
    title: str | None = None
    chart_type: str | None = None
    x_axis: str | None = None
    y_axis: str | None = None
    sql_query: str | None = None


class WidgetOutput(BaseModel):
    id: str
    title: str
    chart_type: str
    x_axis: str
    y_axis: str
    columns: list[str]
    sql_query: str
    data: list[dict[str, Any]] = []
    error: str | None = None


class DashboardResponse(BaseModel):
    summary: str
    widgets: list[WidgetOutput]


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Nouvelle conversation", min_length=1, max_length=120)


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int


class ConversationDetail(ConversationSummary):
    messages: list[dict[str, Any]] = []



SQL_DIALECT = "SQLite" if LOCAL_DATA_MODE else "PostgreSQL"
SQLGLOT_DIALECT = "sqlite" if LOCAL_DATA_MODE else "postgres"
TABLE_REFERENCE = "mart_ventes" if LOCAL_DATA_MODE else "mart.mart_ventes"
ORDER_DATE_TYPE = "texte ISO (AAAA-MM-JJ)" if LOCAL_DATA_MODE else "date"
DATE_GUIDANCE = (
    "Les dates sont du texte ISO (AAAA-MM-JJ). Pour regrouper par mois, utilise "
    "strftime('%Y-%m', order_date)."
    if LOCAL_DATA_MODE
    else ""
)
def build_schema_prompt() -> str:
    try:
        columns = get_table_columns()
    except Exception:
        columns = [
            "order_id",
            "order_date",
            "customer_state",
            "product_category",
            "seller_state",
            "order_status",
            "price",
            "freight_value",
            "review_score",
            "delivery_days",
        ]
    col_list = ", ".join(columns)
    return f"""Tu es un générateur Text-to-SQL {SQL_DIALECT} pour un assistant BI de démonstration.
Réponds uniquement avec le JSON conforme au nouveau contrat.
L'objet doit contenir:
{{
  "summary": "Une phrase courte résumant la réponse",
  "widgets": [
    {{
      "title": "Titre court du graphique",
      "chart_type": "bar | line | pie | scatter | kpi | table",
      "x_axis": "nom_colonne_x",
      "y_axis": "nom_colonne_y",
      "sql_query": "SELECT ..."
    }}
  ]
}}
Règles:
- 1 widget pour une question simple, 2 à 3 widgets maximum si la question demande un dashboard ou une vue d'ensemble.
- Chaque sql_query doit être une seule requête SELECT simple avec des alias explicites (AS nom_colonne) correspondant exactement à x_axis et y_axis.
- Utilise uniquement les colonnes et fonctions autorisées.
- Pour lister des valeurs distinctes, utilise SELECT DISTINCT.
- Le seul objet interrogeable est {TABLE_REFERENCE} avec les colonnes: {col_list}.
"""


def extract_json(payload: dict[str, Any]) -> dict[str, Any]:
    content = payload.get("message", {}).get("content", "")
    try:
        result = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise ValueError("Le modÃ¨le n'a pas renvoyÃ© un objet JSON valide.")
        result = json.loads(match.group(0))
    if not isinstance(result, dict):
        raise ValueError("La rÃ©ponse du modÃ¨le n'est pas un objet JSON.")
    return result


def build_model_messages(
    question: str, history: list[dict[str, str]] | None = None
) -> list[dict[str, str]]:
    messages = [{"role": "system", "content": build_schema_prompt()}]
    for item in (history or [])[-20:]:
        if item.get("role") in {"user", "assistant"} and item.get("content"):
            messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": question})
    return messages


async def generate_sql(question: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    request = {
        "model": OLLAMA_MODEL,
        "messages": build_model_messages(question, history),
        "format": "json",
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_predict": 700, "num_ctx": OLLAMA_NUM_CTX},
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(OLLAMA_TIMEOUT, connect=5.0)) as client:
        response = await client.post(f"{OLLAMA_URL.rstrip('/')}/api/chat", json=request)
        response.raise_for_status()
    return extract_json(response.json())


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _first_text_column(columns: list[str], records: list[dict[str, Any]]) -> str | None:
    for column in columns:
        if any(isinstance(record.get(column), str) for record in records):
            return column
    return columns[0] if columns else None


def _first_numeric_column(columns: list[str], records: list[dict[str, Any]]) -> str | None:
    for column in columns:
        if any(_is_number(record.get(column)) for record in records):
            return column
    return None


def _adjust_widget(
    plan: WidgetPlan,
    columns: list[str],
    records: list[dict[str, Any]],
) -> tuple[str, str, str]:
    x_axis = plan.x_axis if plan.x_axis in columns else _first_text_column(columns, records)
    y_axis = plan.y_axis if plan.y_axis in columns else _first_numeric_column(columns, records)
    if x_axis is None:
        x_axis = columns[0] if columns else ""
    if y_axis is None:
        y_axis = ""

    numeric_columns = [c for c in columns if any(_is_number(r.get(c)) for r in records)]
    text_columns = [c for c in columns if c not in numeric_columns]
    chart_type = plan.chart_type if plan.chart_type in {"bar", "line", "pie", "scatter", "kpi", "table"} else "table"

    if len(records) == 1 and len(numeric_columns) == 1:
        chart_type = "kpi"
    elif not numeric_columns or len(text_columns) > 2:
        chart_type = "table"

    return x_axis, y_axis, chart_type


def _process_widget(plan: WidgetPlan, index: int) -> WidgetOutput:
    sql_query = plan.sql_query or ""
    output = WidgetOutput(
        id=f"w-{index}",
        title=plan.title or "Résultat",
        chart_type=plan.chart_type or "table",
        x_axis=plan.x_axis or "",
        y_axis=plan.y_axis or "",
        columns=[],
        sql_query=sql_query,
        data=[],
        error=None,
    )
    try:
        safe_sql = validate_and_limit_sql(
            sql_query,
            max_rows=MAX_ROWS,
            source_dialect=SQLGLOT_DIALECT,
        )
        safe_sql = render_validated_sql(safe_sql, engine.dialect.name)
        columns, records, _ = execute_readonly_sql(safe_sql, max_rows=MAX_ROWS)
        x_axis, y_axis, chart_type = _adjust_widget(plan, columns, records)
        output.columns = columns
        output.data = records
        output.x_axis = x_axis
        output.y_axis = y_axis
        output.chart_type = chart_type
    except Exception as exc:
        output.error = str(exc)
    return output


def check_ollama_model() -> tuple[bool, bool]:
    """Return whether Ollama is reachable and whether the configured model exists."""
    try:
        with httpx.Client(timeout=httpx.Timeout(2.0, connect=1.0)) as client:
            response = client.get(f"{OLLAMA_URL.rstrip('/')}/api/tags")
            response.raise_for_status()
        models = response.json().get("models", [])
        names = {model.get("name") or model.get("model") for model in models}
        available = OLLAMA_MODEL in names or f"{OLLAMA_MODEL}:latest" in names
        return True, available
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return False, False


@app.get("/health")
def health() -> dict[str, Any]:
    db_ok = False
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        logger.exception("Health check PostgreSQL failed")
    ollama_ok, model_available = check_ollama_model()
    return {
        "status": "ok" if db_ok and model_available else "degraded",
        "database": db_ok,
        "ollama": ollama_ok,
        "model": OLLAMA_MODEL,
        "model_available": model_available,
    }


async def answer_question(question: str, history: list[dict[str, str]] | None = None) -> DashboardResponse:
    started = time.perf_counter()
    try:
        generated = (
            await generate_sql(question, history=history)
            if history is not None
            else await generate_sql(question)
        )
    except httpx.HTTPError as exc:
        logger.warning("Ollama unavailable: %s", exc)
        raise HTTPException(status_code=503, detail="Ollama est inaccessible. Vérifiez le service et le modèle.") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Réponse structurée invalide du modèle.") from exc

    status = generated.get("status")
    if status not in (None, "ok"):
        return DashboardResponse(
            summary=generated.get("clarification_question") or "La demande nécessite une précision ou est hors périmètre.",
            widgets=[],
        )

    plans = generated.get("widgets")
    if not isinstance(plans, list) or not plans:
        return DashboardResponse(
            summary=generated.get("summary") or "Aucun résultat à afficher.",
            widgets=[],
        )

    widgets: list[WidgetOutput] = []
    for index, raw_plan in enumerate(plans[:3], start=1):
        try:
            plan = WidgetPlan.model_validate(raw_plan)
        except Exception as exc:
            widgets.append(
                WidgetOutput(
                    id=f"w-{index}",
                    title="Widget invalide",
                    chart_type="table",
                    x_axis="",
                    y_axis="",
                    columns=[],
                    sql_query="",
                    data=[],
                    error=str(exc),
                )
            )
            continue
        widgets.append(_process_widget(plan, index))

    elapsed = int((time.perf_counter() - started) * 1000)
    logger.info("Dashboard generated in %s ms with %s widgets", elapsed, len(widgets))
    return DashboardResponse(
        summary=generated.get("summary") or "Réponse générée.",
        widgets=widgets,
    )


def require_conversation_store() -> ConversationStore:
    if conversation_store is None:
        raise HTTPException(
            status_code=503,
            detail="La persistance des conversations n'est pas configurÃ©e pour cette base PostgreSQL.",
        )
    return conversation_store


@app.post("/api/ask", response_model=DashboardResponse)
async def ask(request: AskRequest) -> DashboardResponse:
    return await answer_question(request.question.strip())


@app.post("/api/conversations", response_model=ConversationSummary)
def create_conversation(request: CreateConversationRequest) -> ConversationSummary:
    store = require_conversation_store()
    return ConversationSummary.model_validate(store.create(request.title))


@app.get("/api/conversations", response_model=list[ConversationSummary])
def list_conversations() -> list[ConversationSummary]:
    store = require_conversation_store()
    return [ConversationSummary.model_validate(item) for item in store.list()]


@app.get("/api/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str) -> ConversationDetail:
    store = require_conversation_store()
    try:
        return ConversationDetail.model_validate(store.get(conversation_id))
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Conversation introuvable.") from exc


@app.post("/api/conversations/{conversation_id}/ask", response_model=DashboardResponse)
async def ask_in_conversation(conversation_id: str, request: AskRequest) -> DashboardResponse:
    store = require_conversation_store()
    question = request.question.strip()
    try:
        history = store.model_history(conversation_id)
        store.add_message(conversation_id, "user", question)
        response = await answer_question(question, history=history)
        assistant_payload = jsonable_encoder(response)
        assistant_message = store.add_message(
            conversation_id,
            "assistant",
            response.summary,
            payload=assistant_payload,
        )
        return response
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Conversation introuvable.") from exc
