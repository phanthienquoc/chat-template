"""AST-based SQL allowlist guard for tenant-scoped analytical queries."""

from __future__ import annotations

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError


class SqlGuardError(ValueError):
    """Raised when generated SQL is outside the read-only query contract."""


_FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter,
    exp.Command, exp.Copy, exp.Merge, exp.Transaction, exp.Commit, exp.Rollback,
)
_FORBIDDEN_FUNCTION_NODE_NAMES = frozenset({"nextvalue"})


_ALLOWED_ANONYMOUS_FUNCTIONS = {
    "abs", "ceil", "coalesce", "date_part", "date_trunc", "floor", "greatest",
    "least", "lower", "nullif", "round", "substring", "trim", "upper",
}


def guard_readonly_sql(
    statement: str,
    *,
    allowed_tables: frozenset[str],
    max_rows: int = 200,
) -> str:
    """Accept one SELECT, restrict relations/functions, and cap its LIMIT."""
    if not statement.strip():
        raise SqlGuardError("SQL statement must not be empty")
    if not allowed_tables:
        raise SqlGuardError("at least one allowed dataset table is required")
    if not 1 <= max_rows <= 200:
        raise SqlGuardError("max_rows must be between 1 and 200")
    try:
        parsed = sqlglot.parse(statement, read="postgres")
    except ParseError as exc:
        raise SqlGuardError("SQL could not be parsed") from exc
    if len(parsed) != 1 or parsed[0] is None:
        raise SqlGuardError("exactly one SQL statement is allowed")
    tree = parsed[0]
    if not isinstance(tree, exp.Select):
        raise SqlGuardError("only SELECT statements are allowed")
    nodes = tuple(tree.walk())
    if any(isinstance(node, _FORBIDDEN_NODES) for node in nodes):
        raise SqlGuardError("mutating or administrative SQL is forbidden")
    # SQLGlot represents PostgreSQL nextval() as a dedicated expression node,
    # not exp.Anonymous; it mutates sequence state despite appearing in SELECT.
    if any(
        type(node).__name__.casefold() in _FORBIDDEN_FUNCTION_NODE_NAMES
        for node in nodes
    ):
        raise SqlGuardError("side-effecting sequence functions are forbidden")
    if tree.args.get("locks") or tree.args.get("into"):
        raise SqlGuardError("locking clauses and SELECT INTO are forbidden")

    cte_names = {
        cte.alias_or_name.casefold()
        for cte in tree.find_all(exp.CTE)
        if cte.alias_or_name
    }
    normalized_allowed = {name.casefold() for name in allowed_tables}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise SqlGuardError("table-valued functions are forbidden")
        if table.catalog or table.db:
            raise SqlGuardError("qualified cross-schema table access is forbidden")
        table_name = table.name.casefold()
        if table_name not in normalized_allowed and table_name not in cte_names:
            raise SqlGuardError(f"table is not in the dataset allowlist: {table.name}")

    for function in tree.find_all(exp.Anonymous):
        if function.name.casefold() not in _ALLOWED_ANONYMOUS_FUNCTIONS:
            raise SqlGuardError(f"function is not allowed: {function.name}")

    limit = tree.args.get("limit")
    if limit is None:
        tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
    else:
        expression = limit.expression
        if not isinstance(expression, exp.Literal) or not expression.is_int:
            raise SqlGuardError("LIMIT must be a positive integer literal")
        requested = int(expression.this)
        if requested < 1:
            raise SqlGuardError("LIMIT must be positive")
        if requested > max_rows:
            limit.set("expression", exp.Literal.number(max_rows))
    return tree.sql(dialect="postgres")
