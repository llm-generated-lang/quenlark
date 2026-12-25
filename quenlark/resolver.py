"""Static scope and recursion checks.

Quenlark definitions are sequential and non-recursive. Closures capture a
snapshot of the environment, so a definition cannot see itself. This pass turns
such self-references into constraint errors with a useful explanation.
"""
from __future__ import annotations

from .ast import Binary, Call, Expr, Field, Index, Lambda, Let, ListLit, Literal, RecordLit, Unary, Var
from .errors import ConstraintError


def resolve(expr: Expr, builtin_names: frozenset[str]) -> None:
    """Check that every variable is in lexical scope and no definition is recursive."""
    _walk(expr, frozenset(builtin_names), frozenset(), builtin_names)


def _walk(expr: Expr, bound: frozenset[str], defining: frozenset[str], builtin_names: frozenset[str]) -> None:
    if isinstance(expr, Literal):
        return
    if isinstance(expr, Var):
        if expr.name in bound:
            return
        if expr.name in defining:
            raise ConstraintError(
                f"recursive reference to `{expr.name}`: definitions cannot call themselves",
                expr.pos,
                "Quenlark is loopless and non-recursive. Use a finite combinator such as fold, fold_range, map, or drive.",
            )
        hint = "Bind it with `let name = ...;` before this point. Definitions are sequential."
        if expr.name in builtin_names:
            hint = "This name is only available as a builtin; check the spelling."
        raise ConstraintError(f"undefined name `{expr.name}`", expr.pos, hint)
    if isinstance(expr, ListLit):
        for item in expr.items:
            _walk(item, bound, defining, builtin_names)
        return
    if isinstance(expr, RecordLit):
        for _, value in expr.fields:
            _walk(value, bound, defining, builtin_names)
        return
    if isinstance(expr, Lambda):
        # Keep `defining` so a lambda in a binding's own value still cannot refer
        # to that binding. Parameters shadow guarded names through `bound`.
        inner = bound | frozenset(expr.params)
        _walk(expr.body, inner, defining, builtin_names)
        return
    if isinstance(expr, Call):
        _walk(expr.callee, bound, defining, builtin_names)
        for arg in expr.args:
            _walk(arg, bound, defining, builtin_names)
        return
    if isinstance(expr, Field):
        _walk(expr.target, bound, defining, builtin_names)
        return
    if isinstance(expr, Index):
        _walk(expr.target, bound, defining, builtin_names)
        _walk(expr.index, bound, defining, builtin_names)
        return
    if isinstance(expr, Unary):
        _walk(expr.operand, bound, defining, builtin_names)
        return
    if isinstance(expr, Binary):
        _walk(expr.left, bound, defining, builtin_names)
        _walk(expr.right, bound, defining, builtin_names)
        return
    if isinstance(expr, Let):
        _walk(expr.value, bound, defining | {expr.name}, builtin_names)
        _walk(expr.body, bound | {expr.name}, defining, builtin_names)
        return
    raise AssertionError(f"unknown AST node {type(expr).__name__}")
