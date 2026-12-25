"""Runtime value types and display rules for Quenlark."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Ok:
    value: Any


@dataclass(frozen=True)
class Err:
    error: Any


@dataclass(frozen=True)
class Closure:
    params: tuple[str, ...]
    body: Any
    env: dict[str, Any]
    pos: Any = None


@dataclass(frozen=True)
class Builtin:
    name: str
    fn: Callable
    min_args: int = 0
    max_args: int | None = None


def is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def type_name(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "record"
    if isinstance(v, Closure):
        return "function"
    if isinstance(v, Builtin):
        return "builtin"
    if isinstance(v, Ok):
        return "ok"
    if isinstance(v, Err):
        return "err"
    return type(v).__name__


def truthy(v: Any) -> bool:
    """Truth rule used by choose, filter, any, and all."""
    if v is None or v is False:
        return False
    if v is True:
        return True
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, (str, list, dict)):
        return len(v) != 0
    if isinstance(v, Ok):
        return True
    if isinstance(v, Err):
        return False
    return True


def values_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if is_number(a) and is_number(b):
        return a == b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(values_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(values_equal(a[k], b[k]) for k in a)
    if isinstance(a, Ok) and isinstance(b, Ok):
        return values_equal(a.value, b.value)
    if isinstance(a, Err) and isinstance(b, Err):
        return values_equal(a.error, b.error)
    if isinstance(a, (Closure, Builtin)) and isinstance(b, (Closure, Builtin)):
        return a is b
    return False


def quote_string(s: str) -> str:
    out = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\0":
            out.append("\\0")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _float_text(v: float) -> str:
    if math.isnan(v):
        return "nan"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return repr(v)


def display(v: Any, nested: bool = False) -> str:
    """Human-readable value text. Top-level strings have no quotes."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return _float_text(v)
    if isinstance(v, str):
        return quote_string(v) if nested else v
    if isinstance(v, list):
        return "[" + ", ".join(display(x, True) for x in v) + "]"
    if isinstance(v, dict):
        parts = []
        for k, val in v.items():
            key = k if isinstance(k, str) and k.isidentifier() else quote_string(str(k))
            parts.append(f"{key}: {display(val, True)}")
        return "{" + ", ".join(parts) + "}"
    if isinstance(v, Closure):
        return "<fn/" + str(len(v.params)) + ">"
    if isinstance(v, Builtin):
        return "<builtin " + v.name + ">"
    if isinstance(v, Ok):
        return "ok(" + display(v.value, True) + ")"
    if isinstance(v, Err):
        return "err(" + display(v.error, True) + ")"
    return str(v)
