from __future__ import annotations

import getpass
import os
from pathlib import Path

import psycopg
from psycopg import sql

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INIT_SQL = PROJECT_ROOT / "db" / "init" / "001_demo.sql"
DEFAULT_DB = "text2sql"


def main() -> int:
    host = os.getenv("PGHOST", "localhost")
    port = int(os.getenv("PGPORT", "5432"))
    admin_user = os.getenv("PGUSER", "postgres")
    db_name = os.getenv("APP_DB", DEFAULT_DB)
    password = os.getenv("PGPASSWORD")
    if not password:
        password = getpass.getpass(f"Mot de passe PostgreSQL pour {admin_user}@{host} : ")

    if not INIT_SQL.exists():
        print(f"Fichier d'initialisation introuvable : {INIT_SQL}")
        return 1

    try:
        # CREATE DATABASE must run outside a transaction. psycopg's Identifier
        # safely quotes a database name supplied through the environment.
        with psycopg.connect(
            host=host,
            port=port,
            user=admin_user,
            password=password,
            dbname="postgres",
            autocommit=True,
        ) as admin_conn:
            exists = admin_conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
            ).fetchone()
            if not exists:
                admin_conn.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name))
                )
                print(f"Base PostgreSQL créée : {db_name}")
            else:
                print(f"Base PostgreSQL déjà présente : {db_name}")

        with psycopg.connect(
            host=host,
            port=port,
            user=admin_user,
            password=password,
            dbname=db_name,
        ) as conn:
            is_initialized = conn.execute(
                "SELECT to_regclass('mart.mart_ventes') IS NOT NULL"
            ).fetchone()[0]
            if is_initialized:
                print("Le schéma mart.mart_ventes existe déjà : aucune donnée n'a été modifiée.")
                return 0

            init_sql = INIT_SQL.read_text(encoding="utf-8")
            # No parameters are passed; prepare=False uses the simple protocol,
            # which accepts the multi-statement initialization SQL file.
            conn.execute(init_sql, prepare=False)

        print("Initialisation terminée : rôle read-only et 6 lignes de démonstration créés.")
        print("Ces données sont synthétiques ; les CSV Olist ne sont pas encore importés.")
        return 0

    except psycopg.OperationalError as exc:
        print("Connexion à PostgreSQL impossible.")
        print("Vérifiez que PostgreSQL est démarré, le port, le nom d'utilisateur et le mot de passe administrateur.")
        print(f"Détail : {exc}")
        return 2
    except psycopg.Error as exc:
        print("L'initialisation PostgreSQL a échoué ; aucune base existante n'a été supprimée.")
        print(f"Détail : {exc}")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
