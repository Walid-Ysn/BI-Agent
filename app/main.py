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
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.local_data import DEFAULT_MART_PATH, create_readonly_local_engine, render_validated_sql
from app.query_intent import find_metric_mismatches
from app.validator import SQLValidationError, validate_and_limit_sql

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("text2sql")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://text2sql_ro:text2sql_ro_dev@localhost:5432/text2sql",
)
LOCAL_DATA_MODE = DATABASE_URL.startswith("sqlite:")
LOCAL_MART_PATH = Path(os.getenv("LOCAL_MART_PATH", DEFAULT_MART_PATH))
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
MAX_ROWS = int(os.getenv("MAX_ROWS", "200"))
QUERY_TIMEOUT_MS = int(os.getenv("QUERY_TIMEOUT_MS", "5000"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

if LOCAL_DATA_MODE:
    engine: Engine = create_readonly_local_engine(LOCAL_MART_PATH)
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=0)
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


class AskResponse(BaseModel):
    status: str
    sql: str | None = None
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    truncated: bool = False
    explanation: str | None = None
    assumptions: list[str] = []
    duration_ms: int
    model: str


MODEL_CONTRACT = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "needs_clarification", "out_of_scope"]},
        "sql": {"type": ["string", "null"]},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "clarification_question": {"type": ["string", "null"]},
    },
    "required": ["status", "sql", "assumptions", "clarification_question"],
}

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
SYSTEM_PROMPT = f"""Tu es un générateur Text-to-SQL {SQL_DIALECT} pour un assistant BI de démonstration.
Réponds uniquement avec le JSON conforme au schéma fourni. N'exécute jamais d'action.
Le seul objet interrogeable est {TABLE_REFERENCE} avec les colonnes:
order_id (texte), order_date ({ORDER_DATE_TYPE}), customer_state (texte), product_category (texte),
seller_state (texte), order_status (texte), price (numérique), freight_value (numérique),
review_score (numérique nullable), delivery_days (entier nullable).
Définitions: chiffre d'affaires des articles = SUM(price); frais de port = SUM(freight_value);
nombre de commandes = COUNT(DISTINCT order_id); délai moyen = AVG(delivery_days);
note moyenne = AVG(review_score).
Une ligne représente un article de commande. Ne joins pas de tables supplémentaires.
Si la demande est ambiguë ou hors ventes/livraisons/satisfaction, demande une précision ou refuse.
{DATE_GUIDANCE}
Le champ sql doit contenir une seule requête SELECT {SQL_DIALECT}. Ne réponds pas avec des blocs Markdown.
"""


def extract_json(payload: dict[str, Any]) -> dict[str, Any]:
    content = payload.get("message", {}).get("content", "")
    try:
        result = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise ValueError("Le modèle n'a pas renvoyé un objet JSON valide.")
        result = json.loads(match.group(0))
    if not isinstance(result, dict):
        raise ValueError("La réponse du modèle n'est pas un objet JSON.")
    return result


async def generate_sql(question: str) -> dict[str, Any]:
    request = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        "format": MODEL_CONTRACT,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_predict": 700, "num_ctx": OLLAMA_NUM_CTX},
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=5.0)) as client:
        response = await client.post(f"{OLLAMA_URL.rstrip('/')}/api/chat", json=request)
        response.raise_for_status()
    return extract_json(response.json())


def run_readonly_query(sql: str) -> tuple[list[str], list[dict[str, Any]], bool]:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            if engine.dialect.name == "postgresql":
                connection.execute(text("SET TRANSACTION READ ONLY"))
                connection.execute(text(f"SET LOCAL statement_timeout = '{QUERY_TIMEOUT_MS}ms'"))
            result = connection.execute(text(sql))
            columns = list(result.keys())
            rows = [dict(row._mapping) for row in result.fetchmany(MAX_ROWS + 1)]
            truncated = len(rows) > MAX_ROWS
            if truncated:
                rows = rows[:MAX_ROWS]
            transaction.commit()
            return columns, rows, truncated
        except Exception:
            transaction.rollback()
            raise


@app.get("/health")
def health() -> dict[str, Any]:
    db_ok = False
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        logger.exception("Health check PostgreSQL failed")
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "model": OLLAMA_MODEL}


@app.post("/api/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
    started = time.perf_counter()
    try:
        generated = await generate_sql(request.question.strip())
    except httpx.HTTPError as exc:
        logger.warning("Ollama unavailable: %s", exc)
        raise HTTPException(status_code=503, detail="Ollama est inaccessible. Vérifiez le service et le modèle.") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail="Réponse structurée invalide du modèle.") from exc

    status = generated.get("status")
    assumptions = generated.get("assumptions") or []
    if status != "ok":
        elapsed = int((time.perf_counter() - started) * 1000)
        return AskResponse(
            status=status if status in {"needs_clarification", "out_of_scope"} else "out_of_scope",
            explanation=generated.get("clarification_question") or "La demande nécessite une précision ou est hors périmètre.",
            assumptions=assumptions,
            duration_ms=elapsed,
            model=OLLAMA_MODEL,
        )

    sql = generated.get("sql")
    if not isinstance(sql, str) or not sql.strip():
        raise HTTPException(status_code=502, detail="Le modèle n'a pas fourni de requête SQL.")
    try:
        safe_sql = validate_and_limit_sql(
            sql,
            max_rows=MAX_ROWS,
            source_dialect=SQLGLOT_DIALECT,
        )
        metric_mismatches = find_metric_mismatches(
            request.question.strip(),
            safe_sql,
            dialect=SQLGLOT_DIALECT,
        )
        if metric_mismatches:
            elapsed = int((time.perf_counter() - started) * 1000)
            logger.info("Generated SQL does not match requested metrics: %s", metric_mismatches)
            return AskResponse(
                status="needs_clarification",
                explanation=(
                    "La requête ne correspond pas clairement aux indicateurs demandés "
                    f"({', '.join(metric_mismatches)}). Pouvez-vous préciser votre demande ?"
                ),
                assumptions=assumptions,
                duration_ms=elapsed,
                model=OLLAMA_MODEL,
            )
        safe_sql = render_validated_sql(safe_sql, engine.dialect.name)
        columns, rows, truncated = run_readonly_query(safe_sql)
    except SQLValidationError as exc:
        logger.info("Generated SQL rejected: %s", exc)
        raise HTTPException(status_code=400, detail=f"Requête bloquée par le validateur : {exc}") from exc
    except Exception as exc:
        logger.exception("SQL execution failed")
        raise HTTPException(status_code=422, detail="La requête validée n'a pas pu être exécutée.") from exc

    elapsed = int((time.perf_counter() - started) * 1000)
    source = "le datamart local importé depuis les CSV Olist" if LOCAL_DATA_MODE else "mart.mart_ventes"
    explanation = f"Résultat calculé depuis {source}."
    if not rows:
        explanation += " Aucun résultat ne correspond aux filtres."
    return AskResponse(
        status="ok",
        sql=safe_sql,
        columns=columns,
        rows=rows,
        truncated=truncated,
        explanation=explanation,
        assumptions=assumptions,
        duration_ms=elapsed,
        model=OLLAMA_MODEL,
    )
