from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import Scope, traverse_scope

from app.validator import ALLOWED_COLUMNS, ALLOWED_TABLES


@dataclass(frozen=True)
class MetricRequirement:
    label: str
    pattern: re.Pattern[str]
    column: str
    aggregate: str | None = None
    distinct: bool = False


METRIC_REQUIREMENTS = (
    MetricRequirement(
        "chiffre d'affaires",
        re.compile(
            r"\b(?:chiffre\s+d[' ]affaires|ca|revenu(?:s)?|revenue(?:s)?|sales\s+revenue|"
            r"total\s+sales|sales\s+amount|montant\s+(?:total\s+)?des\s+ventes)\b"
        ),
        "price",
        "SUM",
    ),
    MetricRequirement(
        "frais de port",
        re.compile(r"\b(?:frais\s+de\s+(?:port|livraison)|freight|shipping)\b"),
        "freight_value",
        "SUM",
    ),
    MetricRequirement(
        "nombre de commandes",
        re.compile(
            r"\b(?:how\s+many|number\s+of|count(?:\s+of)?|orders?\s+count)\s+orders?\b"
            r"|\b(?:combien\s+de|nombre\s+de|compter\s+(?:les\s+)?|count\s+(?:of\s+)?)commandes?\b"
        ),
        "order_id",
        "COUNT",
        distinct=True,
    ),
    MetricRequirement(
        "délai moyen de livraison",
        re.compile(
            r"\b(?:average|avg|mean)\s+(?:delivery|shipping)(?:\s+(?:time|days?|delay))?\b"
            r"|\b(?:delai|temps)\s+moyen(?:ne)?\s+de\s+livraison\b"
            r"|\bmoyenne\s+des\s+delais\s+de\s+livraison\b"
            r"|\bdelais?\s+moyens?\b"
        ),
        "delivery_days",
        "AVG",
    ),
    MetricRequirement(
        "moyenne des notes",
        re.compile(
            r"\b(?:average|avg|mean)\s+(?:review\s+)?(?:scores?|ratings?)\b"
            r"|\b(?:review\s+scores?|ratings?)\s+(?:average|mean)\b"
            r"|\bnote\s+moyenne(?:\s+des\s+avis)?\b"
            r"|\bmoyenne\s+des\s+notes(?:\s+des\s+avis)?\b"
            r"|\bscore\s+moyen\s+des\s+avis\b"
        ),
        "review_score",
        "AVG",
    ),
    MetricRequirement(
        "notes et avis",
        re.compile(r"\b(?:review\s+scores?|ratings?|avis|notes?\s+des\s+avis)\b"),
        "review_score",
    ),
)


def _normalize_question(question: str) -> str:
    normalized = unicodedata.normalize("NFKD", question.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char)).replace("’", "'")


def _matches_aggregate(
    expression: exp.Expression,
    scope_expression: exp.Expression,
    aggregate_name: str,
    column_name: str,
    distinct: bool,
) -> bool:
    for aggregate in expression.find_all(exp.AggFunc):
        if aggregate.find_ancestor(exp.Select) is not scope_expression:
            continue
        if aggregate.sql_name().upper() != aggregate_name:
            continue
        argument = aggregate.this
        if distinct:
            if not isinstance(argument, exp.Distinct):
                continue
            if any(
                isinstance(column, exp.Column) and column.name.lower() == column_name
                for column in argument.find_all(exp.Column)
            ):
                return True
        elif isinstance(argument, exp.Column) and argument.name.lower() == column_name:
            return True
    return False


def _scope_projections(scope: Scope, name: str | None) -> list[exp.Expression]:
    query = scope.expression
    if isinstance(query, exp.Select):
        queries = [query]
    elif isinstance(query, exp.SetOperation):
        queries = [query.this, query.expression]
    else:
        return []

    projections = [
        projection
        for select in queries
        if isinstance(select, exp.Select)
        for projection in select.expressions
    ]
    if name is None:
        return projections
    return [
        projection
        for projection in projections
        if projection.alias_or_name and projection.alias_or_name.lower() == name
    ]


def _expression_matches_metric(
    expression: exp.Expression,
    scope: Scope,
    aggregate_name: str | None,
    column_name: str,
    distinct: bool,
    visited: set[tuple[int, int]],
) -> bool:
    if aggregate_name:
        if _matches_aggregate(
            expression,
            scope.expression,
            aggregate_name,
            column_name,
            distinct,
        ):
            return True
    elif any(
        column.name.lower() == column_name
        and column.find_ancestor(exp.Select) is scope.expression
        for column in expression.find_all(exp.Column)
    ):
        return True

    marker = (id(scope.expression), id(expression))
    if marker in visited:
        return False
    visited.add(marker)

    stars = [expression] if isinstance(expression, exp.Star) else []
    stars.extend(column for column in expression.find_all(exp.Column) if column.is_star)
    for star in stars:
        qualifier = star.table.lower() if isinstance(star, exp.Column) else ""
        if qualifier in scope.sources:
            sources = [scope.sources[qualifier]]
        else:
            sources = [source for _, source in scope.selected_sources.values()]
        for source in sources:
            if isinstance(source, Scope):
                if any(
                    _expression_matches_metric(
                        projection,
                        source,
                        aggregate_name,
                        column_name,
                        distinct,
                        visited,
                    )
                    for projection in _scope_projections(source, None)
                ):
                    return True
            elif (
                aggregate_name is None
                and isinstance(source, exp.Table)
                and source.name.lower() in ALLOWED_TABLES
                and column_name in ALLOWED_COLUMNS
            ):
                return True

    for column in expression.find_all(exp.Column):
        if column.find_ancestor(exp.Select) is not scope.expression:
            continue
        if column.is_star:
            continue
        qualifier = column.table.lower()
        if qualifier in scope.sources:
            source_scopes = [scope.sources[qualifier]]
        else:
            source_scopes = [
                source
                for _, source in scope.selected_sources.values()
                if isinstance(source, Scope)
                and _scope_projections(source, column.name.lower())
            ]
        for source in source_scopes:
            if not isinstance(source, Scope):
                continue
            projections = _scope_projections(
                source,
                None if column.is_star else column.name.lower(),
            )
            if any(
                _expression_matches_metric(
                    projection,
                    source,
                    aggregate_name,
                    column_name,
                    distinct,
                    visited,
                )
                for projection in projections
            ):
                return True
    return False


def find_metric_mismatches(
    question: str,
    sql: str,
    dialect: str = "postgres",
) -> list[str]:
    tree = sqlglot.parse_one(sql, read=dialect)
    normalized_question = _normalize_question(question)
    mismatches = []
    scopes = list(traverse_scope(tree))
    if isinstance(tree, exp.Select):
        result_scopes = [scope for scope in scopes if scope.expression is tree]
    elif isinstance(tree, exp.SetOperation):
        result_scopes = [
            scope
            for scope in scopes
            if scope.expression is tree.this or scope.expression is tree.expression
        ]
    else:
        result_scopes = []

    for requirement in METRIC_REQUIREMENTS:
        if not requirement.pattern.search(normalized_question):
            continue
        matches = bool(result_scopes) and all(
            any(
                _expression_matches_metric(
                    projection,
                    scope,
                    requirement.aggregate,
                    requirement.column,
                    requirement.distinct,
                    set(),
                )
                for projection in scope.expression.expressions
            )
            for scope in result_scopes
        )
        if not matches:
            mismatches.append(requirement.label)

    return mismatches
