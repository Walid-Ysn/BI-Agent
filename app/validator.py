from __future__ import annotations

import sqlglot
from sqlglot import exp


class SQLValidationError(ValueError):
    """Raised when generated SQL is outside the read-only allowlist."""


ALLOWED_TABLES = {"mart_ventes"}
FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.Command,
    exp.Merge,
)
ALLOWED_FUNCTIONS = {
    "ABS",
    "AVG",
    "CEIL",
    "CEILING",
    "COALESCE",
    "COUNT",
    "DATE_PART",
    "DATE_TRUNC",
    "EXTRACT",
    "FLOOR",
    "LOWER",
    "MAX",
    "MIN",
    "NULLIF",
    "ROUND",
    "SUM",
    "STRFTIME",
    "TIMESTAMP_TRUNC",
    "UPPER",
}


def validate_and_limit_sql(sql: str, max_rows: int = 200) -> str:
    if not sql or not sql.strip():
        raise SQLValidationError("requête vide")
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SQLValidationError("syntaxe SQL invalide") from exc
    statements = [statement for statement in statements if statement is not None]
    if len(statements) != 1:
        raise SQLValidationError("une seule instruction est autorisée")

    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise SQLValidationError("seules les requêtes de lecture sont autorisées")
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SQLValidationError("la racine doit être un SELECT")
    if any(tree.find(node_type) for node_type in FORBIDDEN_NODES):
        raise SQLValidationError("opération d'écriture ou commande interdite")
    if tree.find(exp.Into):
        raise SQLValidationError("SELECT INTO est interdit")
    if tree.find(exp.Lock):
        raise SQLValidationError("FOR UPDATE/SHARE est interdit")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        # A CTE reference is a named query result, not a physical relation.
        if table.name.lower() in cte_names and not table.db and not table.catalog:
            continue
        if table.name.lower() not in ALLOWED_TABLES:
            raise SQLValidationError(f"table non autorisée : {table.name}")
        if table.db and table.db.lower() != "mart":
            raise SQLValidationError(f"schéma non autorisé : {table.db}")
        if table.catalog:
            raise SQLValidationError("les références cross-database sont interdites")

    for func in tree.find_all(exp.Func):
        # Only explicitly reviewed scalar/aggregate functions are accepted.
        # Anonymous PostgreSQL or extension functions must not slip through.
        name = (func.name if isinstance(func, exp.Anonymous) else func.sql_name()).upper()
        if name not in ALLOWED_FUNCTIONS:
            raise SQLValidationError(f"fonction non autorisée : {name}")

    limit = tree.args.get("limit")
    if limit is None:
        tree = tree.limit(max_rows)
    else:
        limit_value = limit.expression
        if isinstance(limit_value, exp.Literal) and not limit_value.is_string:
            try:
                requested = int(limit_value.this)
            except (TypeError, ValueError):
                requested = max_rows
            if requested > max_rows:
                tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
        else:
            tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))

    return tree.sql(dialect="postgres")
