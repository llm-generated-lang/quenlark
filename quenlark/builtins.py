"""Standard library builtins for Quenlark.

All iteration lives here, in finite host loops over built-in combinators. User
code cannot write a loop or a recursive call. Builtins raise RuntimeErrorQL for
type or host misuse; recoverable I/O and text failures return Ok/Err values.
"""
from __future__ import annotations

import functools
import math
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import zlib
from typing import Any

from .errors import ExitRequest, RuntimeErrorQL
from .values import Builtin, Closure, Err, Ok, display, is_number, truthy, type_name, values_equal


def _fail(message: str, pos, hint: str | None = None):
    raise RuntimeErrorQL(message, pos, hint)


def _bytes_from(value: Any, pos) -> bytes:
    if isinstance(value, str):
        return value.encode("utf-8")
    if isinstance(value, list) and all(isinstance(b, int) and not isinstance(b, bool) and 0 <= b <= 255 for b in value):
        return bytes(value)
    _fail(f"expected a byte list or string, got {type_name(value)}", pos, "A byte list contains integers from 0 to 255.")
    raise AssertionError


def _int_arg(value: Any, pos, what: str = "argument") -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    _fail(f"{what} must be an int, got {type_name(value)}", pos)
    raise AssertionError


def _seq(value: Any, pos, what: str = "value") -> Any:
    if isinstance(value, (list, str)):
        return value
    _fail(f"{what} must be a list or string, got {type_name(value)}", pos)
    raise AssertionError


def _fs_result(fn):
    """Turn OSError into Err(text) rather than a crash."""
    try:
        return Ok(fn())
    except OSError as exc:
        return Err(str(exc))


def make_builtins(rt: Any) -> dict[str, Builtin]:
    b: dict[str, Builtin] = {}

    def add(name: str, min_args: int, max_args: int | None = None):
        def deco(fn):
            b[name] = Builtin(name, fn, min_args, max_args)
            return fn
        return deco

    # ------------------------------------------------------------------ core
    @add("choose", 3, 3)
    def _choose(args, pos):
        mask, when_true, when_false = args
        return when_true if truthy(mask) else when_false

    @add("type_of", 1, 1)
    def _type_of(args, pos):
        return type_name(args[0])

    @add("to_string", 1, 1)
    def _to_string(args, pos):
        return display(args[0])

    @add("display_width", 1, 1)
    def _display_width(args, pos):
        """Approximate terminal cell width of text (wide/combining aware)."""
        s = args[0]
        if not isinstance(s, str):
            _fail(f"display_width expects a string, got {type_name(s)}", pos)
        width = 0
        for c in s:
            if unicodedata.combining(c) or c in ("\u200b", "\u200c", "\u200d", "\ufeff"):
                continue
            code = ord(c)
            if code < 32 or 0x7F <= code < 0xA0:
                continue
            width += 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
        return width

    @add("len", 1, 1)
    def _len(args, pos):
        x = args[0]
        if isinstance(x, (list, str, dict)):
            return len(x)
        _fail(f"len expects a list, string, or record, got {type_name(x)}", pos)
        raise AssertionError

    @add("get", 2, 3)
    def _get(args, pos):
        container, key = args[0], args[1]
        default = args[2] if len(args) == 3 else None
        if isinstance(container, list):
            if isinstance(key, int) and not isinstance(key, bool):
                return container[key] if 0 <= key < len(container) else default
            return default
        if isinstance(container, str):
            if isinstance(key, int) and not isinstance(key, bool):
                return container[key] if 0 <= key < len(container) else default
            return default
        if isinstance(container, dict):
            return container.get(key, default) if isinstance(key, str) else default
        return default

    @add("push", 2, 2)
    def _push(args, pos):
        xs, value = args
        if not isinstance(xs, list):
            _fail(f"push expects a list, got {type_name(xs)}", pos)
        return [*xs, value]

    @add("concat", 2, 2)
    def _concat(args, pos):
        a, c = args
        if isinstance(a, list) and isinstance(c, list):
            return [*a, *c]
        if isinstance(a, str) and isinstance(c, str):
            return a + c
        _fail(f"concat expects two lists or two strings, got {type_name(a)} and {type_name(c)}", pos)
        raise AssertionError

    @add("slice", 3, 3)
    def _slice(args, pos):
        seq = _seq(args[0], pos, "first argument to slice")
        start = _int_arg(args[1], pos, "slice start")
        end = _int_arg(args[2], pos, "slice end")
        lo = max(0, min(len(seq), start))
        hi = max(lo, min(len(seq), end))
        return seq[lo:hi]

    @add("reverse", 1, 1)
    def _reverse(args, pos):
        seq = _seq(args[0], pos, "argument to reverse")
        return seq[::-1]

    @add("take", 2, 2)
    def _take(args, pos):
        seq = _seq(args[0], pos, "first argument to take")
        n = max(0, _int_arg(args[1], pos, "take count"))
        return seq[:n]

    @add("drop", 2, 2)
    def _drop(args, pos):
        seq = _seq(args[0], pos, "first argument to drop")
        n = max(0, _int_arg(args[1], pos, "drop count"))
        return seq[n:]

    # ------------------------------------------------------------- records
    @add("keys", 1, 1)
    def _keys(args, pos):
        if not isinstance(args[0], dict):
            _fail(f"keys expects a record, got {type_name(args[0])}", pos)
        return list(args[0].keys())

    @add("values", 1, 1)
    def _values(args, pos):
        if not isinstance(args[0], dict):
            _fail(f"values expects a record, got {type_name(args[0])}", pos)
        return list(args[0].values())

    @add("has", 2, 2)
    def _has(args, pos):
        rec, key = args
        return isinstance(rec, dict) and isinstance(key, str) and key in rec

    @add("put", 3, 3)
    def _put(args, pos):
        rec, key, value = args
        if not isinstance(rec, dict):
            _fail(f"put expects a record, got {type_name(rec)}", pos)
        if not isinstance(key, str):
            _fail(f"record key must be a string, got {type_name(key)}", pos)
        out = dict(rec)
        out[key] = value
        return out

    @add("delete", 2, 2)
    def _delete(args, pos):
        rec, key = args
        if not isinstance(rec, dict):
            _fail(f"delete expects a record, got {type_name(rec)}", pos)
        out = dict(rec)
        if isinstance(key, str):
            out.pop(key, None)
        return out

    @add("merge", 2, 2)
    def _merge(args, pos):
        a, c = args
        if not isinstance(a, dict) or not isinstance(c, dict):
            _fail("merge expects two records", pos)
        out = dict(a)
        out.update(c)
        return out

    @add("with", 3, 3)
    def _with(args, pos):
        """Return a copy of a list with one index replaced; out of range appends."""
        xs, index, value = args
        if not isinstance(xs, list):
            _fail(f"with expects a list, got {type_name(xs)}", pos)
        i = _int_arg(index, pos, "index")
        out = list(xs)
        if 0 <= i < len(out):
            out[i] = value
        elif i >= len(out):
            out.extend([None] * (i - len(out)))
            out.append(value)
        return out

    # -------------------------------------------------------------- results
    @add("ok", 1, 1)
    def _ok(args, pos):
        return Ok(args[0])

    @add("err", 1, 1)
    def _err(args, pos):
        return Err(args[0])

    @add("is_ok", 1, 1)
    def _is_ok(args, pos):
        return isinstance(args[0], Ok)

    @add("is_err", 1, 1)
    def _is_err(args, pos):
        return isinstance(args[0], Err)

    @add("value", 1, 1)
    def _value(args, pos):
        x = args[0]
        if not isinstance(x, (Ok, Err)):
            _fail(f"value expects an ok or err result, got {type_name(x)}", pos)
        return x.value if isinstance(x, Ok) else None

    @add("error", 1, 1)
    def _error(args, pos):
        x = args[0]
        if not isinstance(x, (Ok, Err)):
            _fail(f"error expects an ok or err result, got {type_name(x)}", pos)
        return x.error if isinstance(x, Err) else None

    @add("unwrap_or", 2, 2)
    def _unwrap_or(args, pos):
        x, default = args
        if isinstance(x, Ok):
            return x.value
        if isinstance(x, Err):
            return default
        _fail(f"unwrap_or expects an ok or err result, got {type_name(x)}", pos)
        raise AssertionError

    @add("bind", 2, 2)
    def _bind(args, pos):
        x, fn = args
        if isinstance(x, Ok):
            return rt.call(fn, [x.value], pos)
        if isinstance(x, Err):
            return x
        _fail(f"bind expects an ok or err result as its first argument, got {type_name(x)}", pos)
        raise AssertionError

    @add("map_result", 2, 2)
    def _map_result(args, pos):
        x, fn = args
        if isinstance(x, Ok):
            return Ok(rt.call(fn, [x.value], pos))
        if isinstance(x, Err):
            return x
        _fail(f"map_result expects an ok or err result as its first argument, got {type_name(x)}", pos)
        raise AssertionError

    @add("or_else", 2, 2)
    def _or_else(args, pos):
        """Call fn(reason) only when the first argument is err; otherwise keep ok."""
        x, fn = args
        if isinstance(x, Ok):
            return x
        if isinstance(x, Err):
            return rt.call(fn, [x.error], pos)
        _fail(f"or_else expects an ok or err result as its first argument, got {type_name(x)}", pos)
        raise AssertionError

    # -------------------------------------------------------- list iteration
    def _list_arg(x, pos, name="first argument"):
        if not isinstance(x, list):
            _fail(f"{name} must be a list, got {type_name(x)}", pos, "Use chars(string) before mapping over text.")
        return x

    @add("range", 1, 1)
    def _range(args, pos):
        n = max(0, _int_arg(args[0], pos, "range count"))
        if n > 2_000_000:
            _fail("range count is too large for a list", pos, "Use iterate(n, init, step) for large numeric reductions.")
        return list(range(n))

    @add("range_from", 2, 2)
    def _range_from(args, pos):
        a = _int_arg(args[0], pos, "range start")
        c = _int_arg(args[1], pos, "range end")
        if max(0, c - a) > 2_000_000:
            _fail("range is too large for a list", pos, "Use fold_range(a, b, init, step) or iterate(n, init, step).")
        return list(range(a, c))

    @add("map", 2, 2)
    def _map(args, pos):
        xs = _list_arg(args[0], pos)
        out = []
        for x in xs:
            out.append(rt.call(args[1], [x], pos))
        return out

    @add("map_range", 3, 3)
    def _map_range(args, pos):
        start = _int_arg(args[0], pos, "map_range start")
        end = _int_arg(args[1], pos, "map_range end")
        if end - start > 2_000_000:
            _fail("map_range is too large for a list", pos)
        out = []
        for i in range(start, end):
            out.append(rt.call(args[2], [i], pos))
        return out

    @add("filter", 2, 2)
    def _filter(args, pos):
        xs = _list_arg(args[0], pos)
        return [x for x in xs if truthy(rt.call(args[1], [x], pos))]

    @add("fold", 3, 3)
    def _fold(args, pos):
        xs = _list_arg(args[0], pos)
        acc = args[1]
        fn = args[2]
        for x in xs:
            acc = rt.call(fn, [acc, x], pos)
        return acc

    @add("foldi", 3, 3)
    def _foldi(args, pos):
        xs = _list_arg(args[0], pos)
        acc = args[1]
        fn = args[2]
        for i, x in enumerate(xs):
            acc = rt.call(fn, [acc, x, i], pos)
        return acc

    @add("fold_range", 4, 4)
    def _fold_range(args, pos):
        start = _int_arg(args[0], pos, "fold_range start")
        end = _int_arg(args[1], pos, "fold_range end")
        acc = args[2]
        fn = args[3]
        for i in range(start, end):
            acc = rt.call(fn, [acc, i], pos)
        return acc

    @add("iterate", 3, 3)
    def _iterate(args, pos):
        n = max(0, _int_arg(args[0], pos, "iterate count"))
        acc = args[1]
        fn = args[2]
        for i in range(n):
            acc = rt.call(fn, [acc, i], pos)
        return acc

    @add("flat_map", 2, 2)
    def _flat_map(args, pos):
        xs = _list_arg(args[0], pos)
        out = []
        for x in xs:
            part = rt.call(args[1], [x], pos)
            if not isinstance(part, list):
                _fail(f"flat_map function must return a list, got {type_name(part)}", pos)
            out.extend(part)
        return out

    @add("any", 2, 2)
    def _any(args, pos):
        xs = _list_arg(args[0], pos)
        # Every predicate result is computed eagerly; no short-circuit semantics.
        results = [truthy(rt.call(args[1], [x], pos)) for x in xs]
        return any(results)

    @add("all", 2, 2)
    def _all(args, pos):
        xs = _list_arg(args[0], pos)
        results = [truthy(rt.call(args[1], [x], pos)) for x in xs]
        return all(results)

    @add("find", 2, 2)
    def _find(args, pos):
        xs = _list_arg(args[0], pos)
        for x in xs:
            if truthy(rt.call(args[1], [x], pos)):
                return x
        return None

    @add("find_index", 2, 2)
    def _find_index(args, pos):
        xs = _list_arg(args[0], pos)
        for i, x in enumerate(xs):
            if truthy(rt.call(args[1], [x], pos)):
                return i
        return None

    @add("sort", 2, 2)
    def _sort(args, pos):
        xs = _list_arg(args[0], pos)
        less = args[1]

        def cmp(a, c):
            ab = truthy(rt.call(less, [a, c], pos))
            ba = truthy(rt.call(less, [c, a], pos))
            if ab and not ba:
                return -1
            if ba and not ab:
                return 1
            return 0

        try:
            return sorted(xs, key=functools.cmp_to_key(cmp))
        except ValueError as exc:
            _fail(f"sort comparator is inconsistent: {exc}", pos)
            raise AssertionError

    @add("zip", 2, 2)
    def _zip(args, pos):
        a = _list_arg(args[0], pos)
        c = _list_arg(args[1], pos, "second argument")
        return [[x, y] for x, y in zip(a, c)]

    @add("enumerate", 1, 1)
    def _enumerate(args, pos):
        xs = _list_arg(args[0], pos)
        return [[i, x] for i, x in enumerate(xs)]

    @add("chunks", 2, 2)
    def _chunks(args, pos):
        xs = _list_arg(args[0], pos)
        n = _int_arg(args[1], pos, "chunk size")
        if n <= 0:
            return []
        return [xs[i : i + n] for i in range(0, len(xs), n)]

    @add("drive", 2, 3)
    def _drive(args, pos):
        """Run step(state) until it returns err(final_state)."""
        state = args[0]
        step = args[1]
        limit = _int_arg(args[2], pos, "drive limit") if len(args) == 3 else 10_000_000
        if limit < 0:
            limit = 0
        for _ in range(limit):
            result = rt.call(step, [state], pos)
            if isinstance(result, Err):
                return result.error
            if not isinstance(result, Ok):
                _fail(
                    f"drive step must return ok(next_state) or err(final_state), got {type_name(result)}",
                    pos,
                    "Return ok(next_state) to continue, or err(final_state) to stop.",
                )
            state = result.value
        _fail(f"drive did not stop within {limit} steps", pos, "Return err(final_state) from the step, or raise the third argument, the step limit.")
        raise AssertionError

    # -------------------------------------------------------------- numbers
    @add("abs", 1, 1)
    def _abs(args, pos):
        x = args[0]
        if not is_number(x):
            _fail(f"abs expects a number, got {type_name(x)}", pos)
        return abs(x)

    @add("min", 2, 2)
    def _min(args, pos):
        a, c = args
        if not is_number(a) or not is_number(c):
            _fail("min expects two numbers", pos)
        return a if a <= c else c

    @add("max", 2, 2)
    def _max(args, pos):
        a, c = args
        if not is_number(a) or not is_number(c):
            _fail("max expects two numbers", pos)
        return a if a >= c else c

    @add("floor", 1, 1)
    def _floor(args, pos):
        if not is_number(args[0]):
            _fail(f"floor expects a number, got {type_name(args[0])}", pos)
        return math.floor(args[0])

    @add("ceil", 1, 1)
    def _ceil(args, pos):
        if not is_number(args[0]):
            _fail(f"ceil expects a number, got {type_name(args[0])}", pos)
        return math.ceil(args[0])

    @add("round", 1, 1)
    def _round(args, pos):
        if not is_number(args[0]):
            _fail(f"round expects a number, got {type_name(args[0])}", pos)
        return round(args[0])

    @add("sqrt", 1, 1)
    def _sqrt(args, pos):
        if not is_number(args[0]):
            _fail(f"sqrt expects a number, got {type_name(args[0])}", pos)
        if args[0] < 0:
            return float("nan")
        return math.sqrt(args[0])

    @add("pow", 2, 2)
    def _pow(args, pos):
        if not is_number(args[0]) or not is_number(args[1]):
            _fail("pow expects two numbers", pos)
        try:
            return args[0] ** args[1]
        except (OverflowError, ValueError, ZeroDivisionError):
            return float("nan")

    @add("int", 1, 1)
    def _int(args, pos):
        x = args[0]
        if not is_number(x):
            _fail(f"int expects a number, got {type_name(x)}", pos, "Use parse_int(text) to parse a string into an ok/err result.")
        try:
            return int(x)
        except (OverflowError, ValueError):
            return 0

    @add("float", 1, 1)
    def _float(args, pos):
        x = args[0]
        if not is_number(x):
            _fail(f"float expects a number, got {type_name(x)}", pos, "Use parse_float(text) to parse a string into an ok/err result.")
        return float(x)

    @add("is_int", 1, 1)
    def _is_int(args, pos):
        return isinstance(args[0], int) and not isinstance(args[0], bool)

    @add("is_float", 1, 1)
    def _is_float(args, pos):
        return isinstance(args[0], float)

    @add("is_number", 1, 1)
    def _is_number(args, pos):
        return is_number(args[0])

    @add("is_nan", 1, 1)
    def _is_nan(args, pos):
        return isinstance(args[0], float) and math.isnan(args[0])

    @add("is_infinite", 1, 1)
    def _is_infinite(args, pos):
        return isinstance(args[0], float) and math.isinf(args[0])

    @add("clamp", 3, 3)
    def _clamp(args, pos):
        x, lo, hi = args
        if not (is_number(x) and is_number(lo) and is_number(hi)):
            _fail("clamp expects three numbers", pos)
        return lo if x < lo else (hi if x > hi else x)

    @add("format_fixed", 2, 2)
    def _format_fixed(args, pos):
        x = args[0]
        if not is_number(x):
            _fail("format_fixed expects a number and a digit count", pos)
        digits = _int_arg(args[1], pos, "digit count")
        if not 0 <= digits <= 60:
            _fail("format_fixed digit count must be between 0 and 60", pos)
        return f"{float(x):.{digits}f}"

    @add("format_sci", 2, 2)
    def _format_sci(args, pos):
        x = args[0]
        if not is_number(x):
            _fail("format_sci expects a number and a digit count", pos)
        digits = _int_arg(args[1], pos, "digit count")
        if not 0 <= digits <= 60:
            _fail("format_sci digit count must be between 0 and 60", pos)
        return f"{float(x):.{digits}e}"

    # -------------------------------------------------------------- strings
    @add("chars", 1, 1)
    def _chars(args, pos):
        if not isinstance(args[0], str):
            _fail(f"chars expects a string, got {type_name(args[0])}", pos)
        return list(args[0])

    @add("join", 2, 2)
    def _join(args, pos):
        xs, sep = args
        if not isinstance(xs, list) or not isinstance(sep, str):
            _fail("join expects a list of strings and a separator string", pos)
        if not all(isinstance(x, str) for x in xs):
            _fail("join expects a list of strings", pos, "Convert items first with to_string or a formatter.")
        return sep.join(xs)

    @add("split", 2, 2)
    def _split(args, pos):
        s, sep = args
        if not isinstance(s, str) or not isinstance(sep, str):
            _fail("split expects two strings", pos)
        if sep == "":
            return list(s)
        return s.split(sep)

    @add("split_whitespace", 1, 1)
    def _split_whitespace(args, pos):
        if not isinstance(args[0], str):
            _fail("split_whitespace expects a string", pos)
        return args[0].split()

    @add("lines", 1, 1)
    def _lines(args, pos):
        if not isinstance(args[0], str):
            _fail("lines expects a string", pos)
        return args[0].splitlines()

    @add("trim", 1, 1)
    def _trim(args, pos):
        if not isinstance(args[0], str):
            _fail("trim expects a string", pos)
        return args[0].strip()

    @add("trim_start", 1, 1)
    def _trim_start(args, pos):
        if not isinstance(args[0], str):
            _fail("trim_start expects a string", pos)
        return args[0].lstrip()

    @add("trim_end", 1, 1)
    def _trim_end(args, pos):
        if not isinstance(args[0], str):
            _fail("trim_end expects a string", pos)
        return args[0].rstrip()

    @add("starts_with", 2, 2)
    def _starts_with(args, pos):
        if not isinstance(args[0], str) or not isinstance(args[1], str):
            _fail("starts_with expects two strings", pos)
        return args[0].startswith(args[1])

    @add("ends_with", 2, 2)
    def _ends_with(args, pos):
        if not isinstance(args[0], str) or not isinstance(args[1], str):
            _fail("ends_with expects two strings", pos)
        return args[0].endswith(args[1])

    @add("contains", 2, 2)
    def _contains(args, pos):
        hay, needle = args
        if isinstance(hay, str) and isinstance(needle, str):
            return needle in hay
        if isinstance(hay, list):
            return any(values_equal(x, needle) for x in hay)
        _fail("contains expects a string and a string, or a list and a value", pos)
        raise AssertionError

    @add("replace", 3, 3)
    def _replace(args, pos):
        s, old, new = args
        if not isinstance(s, str) or not isinstance(old, str) or not isinstance(new, str):
            _fail("replace expects three strings", pos)
        if old == "":
            return s
        return s.replace(old, new)

    @add("upper", 1, 1)
    def _upper(args, pos):
        if not isinstance(args[0], str):
            _fail("upper expects a string", pos)
        return args[0].upper()

    @add("lower", 1, 1)
    def _lower(args, pos):
        if not isinstance(args[0], str):
            _fail("lower expects a string", pos)
        return args[0].lower()

    @add("ord", 1, 1)
    def _ord(args, pos):
        s = args[0]
        if not isinstance(s, str) or len(s) != 1:
            _fail("ord expects a string of exactly one Unicode character", pos)
        return ord(s)

    @add("chr", 1, 1)
    def _chr(args, pos):
        n = _int_arg(args[0], pos, "code point")
        if not (0 <= n <= 0x10FFFF) or 0xD800 <= n <= 0xDFFF:
            _fail("chr expects a Unicode scalar value (0..0x10FFFF, excluding surrogates)", pos)
        return chr(n)

    @add("substr", 3, 3)
    def _substr(args, pos):
        s = args[0]
        if not isinstance(s, str):
            _fail("substr expects a string", pos)
        start = _int_arg(args[1], pos, "start")
        length = max(0, _int_arg(args[2], pos, "length"))
        lo = max(0, min(len(s), start))
        return s[lo : lo + length]

    @add("find_str", 2, 2)
    def _find_str(args, pos):
        s, needle = args
        if not isinstance(s, str) or not isinstance(needle, str):
            _fail("find_str expects two strings", pos)
        return s.find(needle)

    @add("repeat_str", 2, 2)
    def _repeat_str(args, pos):
        s = args[0]
        if not isinstance(s, str):
            _fail("repeat_str expects a string", pos)
        n = _int_arg(args[1], pos, "repeat count")
        if n < 0 or len(s) * n > 5_000_000:
            _fail("repeat_str result is too large", pos)
        return s * n

    @add("pad_left", 3, 3)
    def _pad_left(args, pos):
        s, width, pad = args
        if not isinstance(s, str) or not isinstance(pad, str) or len(pad) != 1:
            _fail("pad_left expects a string, a width, and one padding character", pos)
        w = _int_arg(width, pos, "width")
        return s.rjust(w, pad) if w > len(s) else s

    @add("pad_right", 3, 3)
    def _pad_right(args, pos):
        s, width, pad = args
        if not isinstance(s, str) or not isinstance(pad, str) or len(pad) != 1:
            _fail("pad_right expects a string, a width, and one padding character", pos)
        w = _int_arg(width, pos, "width")
        return s.ljust(w, pad) if w > len(s) else s

    def _char_pred(name: str, fn):
        def pred(args, pos):
            s = args[0]
            if not isinstance(s, str):
                _fail(f"{name} expects a string", pos)
            return len(s) == 1 and fn(s)
        b[name] = Builtin(name, pred, 1, 1)

    _char_pred("is_digit", lambda c: c.isdigit() and c.isascii())
    _char_pred("is_alpha", lambda c: c.isalpha())
    _char_pred("is_alnum", lambda c: c.isalnum())
    _char_pred("is_space", lambda c: c.isspace())
    _char_pred("is_upper", lambda c: c.isupper())
    _char_pred("is_lower", lambda c: c.islower())

    @add("parse_int", 1, 1)
    def _parse_int(args, pos):
        s = args[0]
        if not isinstance(s, str):
            return Err("parse_int expects a string")
        text = s.strip()
        digits = text[1:] if text[:1] in ("+", "-") else text
        if not digits or not digits.isdigit() or not digits.isascii():
            return Err("not a base-10 integer: " + s)
        try:
            return Ok(int(text, 10))
        except ValueError:
            return Err("integer has too many digits")

    @add("parse_float", 1, 1)
    def _parse_float(args, pos):
        s = args[0]
        if not isinstance(s, str):
            return Err("parse_float expects a string")
        text = s.strip()
        if text == "" or any(c not in "0123456789+-.eE" for c in text):
            return Err("not a finite decimal number: " + s)
        try:
            value = float(text)
        except ValueError:
            return Err("not a finite decimal number: " + s)
        if not math.isfinite(value):
            return Err("number is out of range: " + s)
        return Ok(value)

    # --------------------------------------------------------------- bytes
    @add("bytes_of_text", 1, 1)
    def _bytes_of_text(args, pos):
        if not isinstance(args[0], str):
            _fail("bytes_of_text expects a string", pos)
        try:
            return list(args[0].encode("utf-8"))
        except UnicodeEncodeError as exc:
            _fail(f"text cannot be encoded as UTF-8: {exc}", pos)
            raise AssertionError

    @add("text_of_bytes", 1, 1)
    def _text_of_bytes(args, pos):
        try:
            data = _bytes_from(args[0], pos)
        except RuntimeErrorQL as exc:
            return Err(exc.message)
        try:
            return Ok(data.decode("utf-8"))
        except UnicodeDecodeError as exc:
            return Err(f"invalid UTF-8 at byte {exc.start}")

    @add("hex_encode", 1, 1)
    def _hex_encode(args, pos):
        return _bytes_from(args[0], pos).hex()

    @add("hex_decode", 1, 1)
    def _hex_decode(args, pos):
        s = args[0]
        if not isinstance(s, str):
            return Err("hex_decode expects a string")
        if len(s) % 2 != 0 or any(c not in "0123456789abcdefABCDEF" for c in s):
            return Err("invalid hexadecimal text")
        return Ok(list(bytes.fromhex(s)))

    @add("crc32", 1, 1)
    def _crc32(args, pos):
        return zlib.crc32(_bytes_from(args[0], pos)) & 0xFFFFFFFF

    def _bits(name: str, fn):
        def impl(args, pos):
            a = _int_arg(args[0], pos, name + " first argument")
            b = _int_arg(args[1], pos, name + " second argument")
            if a < 0 or b < 0:
                _fail(f"{name} expects non-negative integers", pos)
            return fn(a, b)
        b[name] = Builtin(name, impl, 2, 2)

    _bits("band", lambda a, c: a & c)
    _bits("bor", lambda a, c: a | c)
    _bits("bxor", lambda a, c: a ^ c)
    _bits("bshl", lambda a, c: a << c)
    def _shr(a, c):
        return a >> c
    _bits("bshr", _shr)

    @add("int_to_bytes", 2, 2)
    def _int_to_bytes(args, pos):
        n = _int_arg(args[0], pos, "integer")
        width = _int_arg(args[1], pos, "byte width")
        if not 1 <= width <= 8:
            _fail("int_to_bytes width must be between 1 and 8", pos)
        if n < 0 or n >= (1 << (8 * width)):
            _fail(f"int_to_bytes cannot store {n} in {width} byte(s)", pos)
        return list(n.to_bytes(width, "big"))

    @add("bytes_to_int", 1, 1)
    def _bytes_to_int(args, pos):
        raw = _bytes_from(args[0], pos)
        return int.from_bytes(raw, "big")

    @add("regex_count", 2, 2)
    def _regex_count(args, pos):
        """Count non-overlapping matches of a Python-syntax regular expression."""
        text, pattern = args
        if not isinstance(text, str) or not isinstance(pattern, str):
            _fail("regex_count expects two strings", pos)
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            return Err("invalid regular expression: " + str(exc))
        return Ok(len(compiled.findall(text)))

    @add("regex_replace_all", 3, 3)
    def _regex_replace_all(args, pos):
        """Replace every non-overlapping match of a Python-syntax regular expression."""
        text, pattern, replacement = args
        if not isinstance(text, str) or not isinstance(pattern, str) or not isinstance(replacement, str):
            _fail("regex_replace_all expects three strings", pos)
        try:
            compiled = re.compile(pattern)
            return Ok(compiled.sub(replacement, text))
        except re.error as exc:
            return Err("invalid regular expression: " + str(exc))

    @add("write_stdout_bytes", 1, 1)
    def _write_stdout_bytes(args, pos):
        try:
            raw = _bytes_from(args[0], pos)
        except RuntimeErrorQL as exc:
            return Err(exc.message)
        target = getattr(rt.stdout, "buffer", None)
        if target is None:
            return Err("stdout has no binary buffer")
        try:
            target.write(raw)
            target.flush()
        except OSError as exc:
            return Err(str(exc))
        return Ok(None)

    # --------------------------------------------------------- input/output
    @add("print", 1, 1)
    def _print(args, pos):
        rt.stdout.write(display(args[0]) + "\n")
        return None

    @add("write", 1, 1)
    def _write(args, pos):
        rt.stdout.write(display(args[0]))
        return None

    @add("eprint", 1, 1)
    def _eprint(args, pos):
        rt.stderr.write(display(args[0]) + "\n")
        return None

    @add("read_bytes", 0, 0)
    def _read_bytes(args, pos):
        try:
            return Ok(list(rt.read_stdin_bytes()))
        except OSError as exc:
            return Err(str(exc))

    @add("read_text", 0, 0)
    def _read_text(args, pos):
        try:
            data = rt.read_stdin_bytes()
        except OSError as exc:
            return Err(str(exc))
        try:
            return Ok(data.decode("utf-8"))
        except UnicodeDecodeError as exc:
            return Err(f"invalid UTF-8 at byte {exc.start}")

    # -------------------------------------------------------------- filesystem
    @add("read_file", 1, 1)
    def _read_file(args, pos):
        path = args[0]
        if not isinstance(path, str):
            return Err("path must be a string")

        def go():
            with open(path, "rb") as fh:
                return list(fh.read())
        return _fs_result(go)

    @add("read_text_file", 1, 1)
    def _read_text_file(args, pos):
        path = args[0]
        if not isinstance(path, str):
            return Err("path must be a string")
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError as exc:
            return Err(str(exc))
        try:
            return Ok(data.decode("utf-8"))
        except UnicodeDecodeError as exc:
            return Err(f"invalid UTF-8 in {path} at byte {exc.start}")

    @add("write_file", 2, 2)
    def _write_file(args, pos):
        path, data = args
        if not isinstance(path, str):
            return Err("path must be a string")
        try:
            raw = _bytes_from(data, pos)
        except RuntimeErrorQL as exc:
            return Err(exc.message)

        def go():
            with open(path, "wb") as fh:
                fh.write(raw)
            return None
        return _fs_result(go)

    @add("write_text_file", 2, 2)
    def _write_text_file(args, pos):
        path, text = args
        if not isinstance(path, str):
            return Err("path must be a string")
        if not isinstance(text, str):
            return Err("write_text_file expects text as its second argument")
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError as exc:
            return Err(f"text cannot be encoded as UTF-8: {exc}")

        def go():
            with open(path, "wb") as fh:
                fh.write(raw)
            return None
        return _fs_result(go)

    @add("write_file_atomic", 2, 2)
    def _write_file_atomic(args, pos):
        path, data = args
        if not isinstance(path, str):
            return Err("path must be a string")
        try:
            raw = _bytes_from(data, pos)
        except RuntimeErrorQL as exc:
            return Err(exc.message)

        def go():
            directory = os.path.dirname(os.path.abspath(path)) or "."
            mode = 0o644
            try:
                mode = stat.S_IMODE(os.stat(path).st_mode)
            except OSError:
                pass
            fd, tmp = tempfile.mkstemp(prefix=".qnlk-save-", dir=directory)
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(raw)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.chmod(tmp, mode)
                os.replace(tmp, path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            return None
        return _fs_result(go)

    @add("path_exists", 1, 1)
    def _path_exists(args, pos):
        return isinstance(args[0], str) and os.path.exists(args[0])

    @add("is_dir", 1, 1)
    def _is_dir(args, pos):
        return isinstance(args[0], str) and os.path.isdir(args[0])

    @add("is_file", 1, 1)
    def _is_file(args, pos):
        return isinstance(args[0], str) and os.path.isfile(args[0])

    @add("make_dir", 1, 1)
    def _make_dir(args, pos):
        path = args[0]
        if not isinstance(path, str):
            return Err("path must be a string")

        def go():
            os.makedirs(path, exist_ok=True)
            return None
        return _fs_result(go)

    @add("list_dir", 1, 1)
    def _list_dir(args, pos):
        path = args[0]
        if not isinstance(path, str):
            return Err("path must be a string")

        def go():
            return sorted(os.listdir(path))
        return _fs_result(go)

    @add("remove_file", 1, 1)
    def _remove_file(args, pos):
        path = args[0]
        if not isinstance(path, str):
            return Err("path must be a string")

        def go():
            os.unlink(path)
            return None
        return _fs_result(go)

    @add("rename_file", 2, 2)
    def _rename_file(args, pos):
        old, new = args
        if not isinstance(old, str) or not isinstance(new, str):
            return Err("rename_file expects two path strings")

        def go():
            os.replace(old, new)
            return None
        return _fs_result(go)

    @add("path_join", 2, 2)
    def _path_join(args, pos):
        a, c = args
        if not isinstance(a, str) or not isinstance(c, str):
            _fail("path_join expects two strings", pos)
        return os.path.join(a, c)

    @add("dirname", 1, 1)
    def _dirname(args, pos):
        if not isinstance(args[0], str):
            _fail("dirname expects a string", pos)
        return os.path.dirname(args[0])

    @add("basename", 1, 1)
    def _basename(args, pos):
        if not isinstance(args[0], str):
            _fail("basename expects a string", pos)
        return os.path.basename(args[0])

    @add("getenv", 1, 1)
    def _getenv(args, pos):
        name = args[0]
        if not isinstance(name, str):
            return Err("getenv expects a string")
        value = os.environ.get(name)
        return Err("environment variable is not set: " + name) if value is None else Ok(value)

    @add("run", 1, 2)
    def _run(args, pos):
        """Run an argv list without a shell. Optional second argument is stdin text."""
        argv = args[0]
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            return Err("run expects a non-empty list of argument strings")
        input_bytes = None
        if len(args) == 2:
            if not isinstance(args[1], str):
                return Err("run's second argument must be stdin text")
            input_bytes = args[1].encode("utf-8", "surrogatepass")
        try:
            proc = subprocess.run(argv, input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)
        except OSError as exc:
            return Err(str(exc))
        return Ok({
            "status": proc.returncode,
            "stdout": proc.stdout.decode("utf-8", "replace"),
            "stderr": proc.stderr.decode("utf-8", "replace"),
        })

    @add("finish", 1, 1)
    def _finish(args, pos):
        code = _int_arg(args[0], pos, "exit code")
        raise ExitRequest(code)

    # ------------------------------------------------------------ time/term
    @add("clock_ms", 0, 0)
    def _clock_ms(args, pos):
        return int(time.time() * 1000)

    @add("monotonic_ms", 0, 0)
    def _monotonic_ms(args, pos):
        return int(time.monotonic() * 1000)

    @add("sleep_ms", 1, 1)
    def _sleep_ms(args, pos):
        ms = _int_arg(args[0], pos, "sleep duration")
        if ms > 0:
            time.sleep(min(ms, 60_000) / 1000.0)
        return None

    @add("term_enter", 0, 0)
    def _term_enter(args, pos):
        return rt.call_terminal("enter", [], pos)

    @add("term_leave", 0, 0)
    def _term_leave(args, pos):
        return rt.call_terminal("leave", [], pos)

    @add("term_size", 0, 0)
    def _term_size(args, pos):
        return rt.call_terminal("size", [], pos)

    @add("term_key", 0, 1)
    def _term_key(args, pos):
        return rt.call_terminal("key", list(args), pos)

    @add("term_write", 1, 1)
    def _term_write(args, pos):
        return rt.call_terminal("write", list(args), pos)

    return b
