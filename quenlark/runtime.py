"""Tree-walking interpreter for Quenlark."""
from __future__ import annotations

import io
import sys
from typing import Any

from .ast import Binary, Call, Expr, Field, Index, Lambda, Let, ListLit, Literal, RecordLit, Unary, Var
from .builtins import make_builtins
from .errors import QuenlarkError, RuntimeErrorQL
from .parser import parse
from .resolver import resolve
from .terminal import Terminal, guard_text
from .values import Builtin, Closure, Err, Ok, display, is_number, truthy, type_name, values_equal


class Runtime:
    def __init__(self, *, stdin: Any = None, stdout: Any = None, stderr: Any = None, terminal: Terminal | None = None):
        self.stdin = stdin
        self.stdout = stdout if stdout is not None else sys.stdout
        self.stderr = stderr if stderr is not None else sys.stderr
        self.terminal = terminal if terminal is not None else Terminal()
        self.builtins = make_builtins(self)
        self.builtin_names = frozenset(self.builtins)
        self.globals: dict[str, Any] = dict(self.builtins)

    # --------------------------------------------------------------- host IO
    def read_stdin_bytes(self) -> bytes:
        if self.stdin is None:
            return sys.stdin.buffer.read()
        data = self.stdin.read()
        if isinstance(data, str):
            return data.encode("utf-8")
        return data

    def call_terminal(self, method: str, args: list[Any], pos) -> Any:
        term = self.terminal
        if method == "enter":
            try:
                term.enter()
            except Exception as exc:  # termios.error and OSError are not import-friendly across platforms
                raise RuntimeErrorQL(f"cannot enter terminal mode: {exc}", pos, "term_enter needs an interactive POSIX terminal on stdin.") from None
            return None
        if method == "leave":
            term.leave()
            return None
        if method == "size":
            size = term.size()
            return {"rows": size["rows"], "cols": size["cols"]}
        if method == "write":
            text = guard_text(args[0], pos)
            try:
                self.stdout.write(text)
                self.stdout.flush()
            except OSError as exc:
                raise RuntimeErrorQL(f"terminal write failed: {exc}", pos) from None
            return None
        if method == "key":
            timeout = None
            if args:
                if not isinstance(args[0], int) or isinstance(args[0], bool) or args[0] < 0:
                    raise RuntimeErrorQL("term_key timeout must be a non-negative integer number of milliseconds", pos)
                timeout = args[0]
            return term.key(timeout)
        raise AssertionError(method)

    # ------------------------------------------------------------ public API
    def check(self, source: str, filename: str = "<input>") -> Expr:
        tree = parse(source)
        resolve(tree, self.builtin_names)
        return tree

    def evaluate(self, source: str, filename: str = "<input>") -> Any:
        tree = self.check(source, filename)
        return self.eval(tree, self.globals)

    def run(self, source: str, args: list[str] | None = None, filename: str = "<input>") -> Any:
        """Evaluate a program and call the function it evaluates to with args."""
        tree = self.check(source, filename)
        main = self.eval(tree, self.globals)
        if not isinstance(main, (Closure, Builtin)):
            raise RuntimeErrorQL(
                f"program must evaluate to a function, got {type_name(main)}",
                tree.pos,
                "End the program with `main`, where `let main = fn(args) => ...;` is defined. The function receives the argument list.",
            )
        return self.call(main, [list(args or [])], tree.pos)

    # ------------------------------------------------------------ evaluation
    def eval(self, expr: Expr, env: dict[str, Any]) -> Any:
        if isinstance(expr, Literal):
            return expr.value
        if isinstance(expr, Var):
            try:
                return env[expr.name]
            except KeyError:
                raise RuntimeErrorQL(f"undefined name `{expr.name}`", expr.pos) from None
        if isinstance(expr, ListLit):
            return [self.eval(item, env) for item in expr.items]
        if isinstance(expr, RecordLit):
            return {key: self.eval(value, env) for key, value in expr.fields}
        if isinstance(expr, Lambda):
            # Snapshot: the closure cannot see its own binding or any later ones.
            return Closure(expr.params, expr.body, dict(env), expr.pos)
        if isinstance(expr, Let):
            value = self.eval(expr.value, env)
            inner = dict(env)
            inner[expr.name] = value
            return self.eval(expr.body, inner)
        if isinstance(expr, Call):
            callee = self.eval(expr.callee, env)
            # All arguments are evaluated before the call. There is no lazy form.
            args = [self.eval(arg, env) for arg in expr.args]
            return self.call(callee, args, expr.pos)
        if isinstance(expr, Field):
            target = self.eval(expr.target, env)
            if isinstance(target, dict):
                return target.get(expr.name)
            return None
        if isinstance(expr, Index):
            target = self.eval(expr.target, env)
            index = self.eval(expr.index, env)
            if isinstance(target, (list, str)):
                if isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(target):
                    return target[index]
                return None
            if isinstance(target, dict):
                return target.get(index) if isinstance(index, str) else None
            return None
        if isinstance(expr, Unary):
            operand = self.eval(expr.operand, env)
            if expr.op == "-":
                if not is_number(operand):
                    raise RuntimeErrorQL(f"unary `-` expects a number, got {type_name(operand)}", expr.pos)
                return -operand
            if expr.op == "!":
                return not truthy(operand)
            raise AssertionError(expr.op)
        if isinstance(expr, Binary):
            # Eager evaluation: both operands are always computed, for every operator.
            left = self.eval(expr.left, env)
            right = self.eval(expr.right, env)
            return self.binary(expr.op, left, right, expr.pos)
        raise AssertionError(type(expr).__name__)

    def binary(self, op: str, a: Any, c: Any, pos) -> Any:
        if op == "==":
            return values_equal(a, c)
        if op == "!=":
            return not values_equal(a, c)
        if op in ("<", "<=", ">", ">="):
            if not ((is_number(a) and is_number(c)) or (isinstance(a, str) and isinstance(c, str))):
                raise RuntimeErrorQL(
                    f"operator `{op}` expects two numbers or two strings, got {type_name(a)} and {type_name(c)}",
                    pos,
                )
            if op == "<":
                return a < c
            if op == "<=":
                return a <= c
            if op == ">":
                return a > c
            return a >= c
        if op in ("&", "|"):
            ab, cb = truthy(a), truthy(c)
            return (ab and cb) if op == "&" else (ab or cb)
        if op == "+":
            if is_number(a) and is_number(c):
                return a + c
            if isinstance(a, str) and isinstance(c, str):
                return a + c
            if isinstance(a, list) and isinstance(c, list):
                return [*a, *c]
            raise RuntimeErrorQL(
                f"operator `+` expects two numbers, two strings, or two lists, got {type_name(a)} and {type_name(c)}",
                pos,
            )
        if op in ("-", "*", "/", "//", "%"):
            if not (is_number(a) and is_number(c)):
                raise RuntimeErrorQL(
                    f"operator `{op}` expects two numbers, got {type_name(a)} and {type_name(c)}",
                    pos,
                )
            if op == "-":
                return a - c
            if op == "*":
                return a * c
            if c == 0:
                # Total arithmetic: division and remainder by zero yield zero.
                return 0.0 if op == "/" and (isinstance(a, float) or isinstance(c, float)) else 0
            if op == "/":
                return a / c
            if op == "//":
                return a // c
            return a % c
        raise AssertionError(op)

    def call(self, fn: Any, args: list[Any], pos) -> Any:
        if isinstance(fn, Builtin):
            if len(args) < fn.min_args or (fn.max_args is not None and len(args) > fn.max_args):
                if fn.max_args is None:
                    expected = f"at least {fn.min_args}"
                elif fn.min_args == fn.max_args:
                    expected = str(fn.min_args)
                else:
                    expected = f"{fn.min_args} to {fn.max_args}"
                raise RuntimeErrorQL(f"builtin `{fn.name}` expects {expected} argument(s), got {len(args)}", pos)
            return fn.fn(args, pos)
        if isinstance(fn, Closure):
            if len(args) != len(fn.params):
                raise RuntimeErrorQL(
                    f"function expects {len(fn.params)} argument(s), got {len(args)}",
                    pos,
                    "Quenlark has no optional parameters or overloading. Pass every argument explicitly.",
                )
            inner = dict(fn.env)
            inner.update(zip(fn.params, args))
            return self.eval(fn.body, inner)
        raise RuntimeErrorQL(
            f"cannot call a value of type {type_name(fn)}",
            pos,
            "Only functions can be called. Check the expression before `(`.",
        )
