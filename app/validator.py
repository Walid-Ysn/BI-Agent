from __future__ import annotations

import sqlglot
from sqlglot import exp


class SQLValidationError(ValueError):
    """Raised when generated SQL is outside the read-only allowlist."""


ALLOWED_TABLES = {"mart_ventes"}
ALLOWED_COLUMNS = {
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
}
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
    "TIME_TO_STR",
    "TIMESTAMP_TRUNC",
    "TS_OR_DS_TO_TIMESTAMP",
    "UPPER",
}


def _query_output_columns(query: exp.Expression) -> set[str]:
    if isinstance(query, exp.SetOperation):
        return _query_output_columns(query.this)
    if not isinstance(query, exp.Select):
        return set()
    if any(
        expression.is_star
        or (isinstance(expression, exp.Column) and expression.is_star)
        for expression in query.expressions
    ):
        return ALLOWED_COLUMNS
    return {
        expression.alias_or_name.lower()
        for expression in query.expressions
        if expression.alias_or_name and expression.alias_or_name != "*"
    }


def _validate_columns(tree: exp.Expression, cte_names: set[str]) -> None:
    cte_columns = {}
    for cte in tree.find_all(exp.CTE):
        declared_columns = cte.alias_column_names
        cte_columns[cte.alias_or_name.lower()] = (
            {name.lower() for name in declared_columns}
            if declared_columns
            else _query_output_columns(cte.this)
        )

    relation_columns = {}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if name in cte_names and not table.db and not table.catalog:
            columns = cte_columns.get(name, set())
        else:
            columns = ALLOWED_COLUMNS
        relation_columns[table.alias_or_name.lower()] = columns

    for subquery in tree.find_all(exp.Subquery):
        alias = subquery.alias_or_name
        if alias:
            declared_columns = subquery.alias_column_names
            relation_columns[alias.lower()] = (
                {name.lower() for name in declared_columns}
                if declared_columns
                else _query_output_columns(subquery.this)
            )

    for column in tree.find_all(exp.Column):
        name = column.name.lower()
        if name == "*":
            continue
        if column.catalog:
            raise SQLValidationError("les références cross-database sont interdites")
        if column.db and column.db.lower() != "mart":
            raise SQLValidationError(f"schéma non autorisé : {column.db}")

        qualifier = column.table.lower()
        if qualifier:
            allowed_columns = relation_columns.get(qualifier)
            if allowed_columns is None:
                raise SQLValidationError(f"relation non autorisée : {column.table}")
            if name not in allowed_columns:
                raise SQLValidationError(f"colonne non autorisée : {column.name}")
        else:
            select = column.find_ancestor(exp.Select)
            source_columns = set()
            projection_aliases = set()
            if select is not None:
                from_clause = select.args.get("from_")
                sources = [from_clause.this] if from_clause is not None else []
                sources.extend(join.this for join in select.args.get("joins") or [])
                for source in sources:
                    source_name = source.alias_or_name.lower()
                    source_columns.update(relation_columns.get(source_name, set()))
                projection_aliases = {
                    expression.alias_or_name.lower()
                    for expression in select.expressions
                    if isinstance(expression, exp.Alias) and expression.alias_or_name
                }
            if (
                name not in ALLOWED_COLUMNS
                and name not in source_columns
                and name not in projection_aliases
            ):
                raise SQLValidationError(f"colonne non autorisée : {column.name}")


def validate_and_limit_sql(
    sql: str,
    max_rows: int = 200,
    source_dialect: str = "postgres",
) -> str:
    if not sql or not sql.strip():
        raise SQLValidationError("requête vide")
    if max_rows < 1:
        raise SQLValidationError("limite de lignes invalide")
    if source_dialect not in {"postgres", "sqlite"}:
        raise SQLValidationError("dialecte SQL non pris en charge")
    try:
        statements = sqlglot.parse(sql, read=source_dialect)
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
        if table.name.lower() in cte_names and not table.db and not table.catalog:
            # Une référence à une CTE ne désigne pas une table physique.
            continue
        if table.name.lower() not in ALLOWED_TABLES:
            raise SQLValidationError(f"table non autorisée : {table.name}")
        if table.db and table.db.lower() != "mart":
            raise SQLValidationError(f"schéma non autorisé : {table.db}")
        if table.catalog:
            raise SQLValidationError("les références cross-database sont interdites")

    _validate_columns(tree, cte_names)

    for func in tree.find_all(exp.Func):
        # Seules les fonctions explicitement autorisées peuvent être utilisées.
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
            if requested > max_rows or requested < 0:
                tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
        else:
            tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))

    return tree.sql(dialect=source_dialect)
