"""Command-line interface for the Quenlark reference implementation."""
from __future__ import annotations

import os
import sys
import traceback

from . import __version__
from .errors import ExitRequest, QuenlarkError, RuntimeErrorQL, format_error
from .parser import parse
from .runtime import Runtime
from .values import Builtin, Closure, type_name

USAGE = """\
qnlk — Quenlark reference interpreter

Usage:
  qnlk run FILE [ARG ...]     Run a Quenlark program. Arguments go to main(args).
  qnlk run - [ARG ...]        Read the program from standard input.
  qnlk check FILE ...         Parse and statically check programs; run nothing.
  qnlk version                Print the version.
  qnlk help                   Show this help.

Exit status: 0 success, 1 runtime error, 2 usage/syntax/constraint/file error.
Quenlark programs have no if/match/loop/recursion syntax. Select with choose;
iterate with map, filter, fold, fold_range, iterate, or drive; return errors as
ok(value) and err(reason).
"""


def _read_source(path: str) -> tuple[str, str]:
    if path == "-":
        data = sys.stdin.buffer.read()
        try:
            return data.decode("utf-8"), "<stdin>"
        except UnicodeDecodeError as exc:
            raise QuenlarkError(f"source is not valid UTF-8 (byte {exc.start})") from None
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise QuenlarkError(f"cannot read {path}: {exc}") from None
    try:
        return data.decode("utf-8"), path
    except UnicodeDecodeError as exc:
        raise QuenlarkError(f"{path} is not valid UTF-8 (byte {exc.start})") from None


def _cmd_run(argv: list[str]) -> int:
    if not argv:
        print("qnlk run: missing source file", file=sys.stderr)
        print("usage: qnlk run FILE [ARG ...]", file=sys.stderr)
        return 2
    path, program_args = argv[0], argv[1:]
    try:
        source, filename = _read_source(path)
    except QuenlarkError as exc:
        print(f"qnlk: {exc.message}", file=sys.stderr)
        return 2
    rt = Runtime()
    try:
        tree = rt.check(source, filename)
        main = rt.eval(tree, rt.globals)
        if not isinstance(main, (Closure, Builtin)):
            raise RuntimeErrorQL(
                f"program must evaluate to a function, got {type_name(main)}",
                tree.pos,
                "End the program with `main`. Define `let main = fn(args) => ...;` and put `main` last.",
            )
        rt.call(main, [list(program_args)], tree.pos)
        return 0
    except ExitRequest as exc:
        return exc.code
    except QuenlarkError as exc:
        print(format_error(exc, source, filename), file=sys.stderr)
        return exc.exit_code
    except RecursionError:
        print(f"{filename}: runtime error: evaluation nested too deeply", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        try:
            rt.terminal.leave()
        except Exception:
            pass
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass


def _cmd_check(argv: list[str]) -> int:
    if not argv:
        print("qnlk check: missing source file", file=sys.stderr)
        print("usage: qnlk check FILE ...", file=sys.stderr)
        return 2
    worst = 0
    for path in argv:
        source = ""
        try:
            source, filename = _read_source(path)
            Runtime().check(source, filename)
            print(f"ok: {filename}")
        except QuenlarkError as exc:
            print(format_error(exc, source, path), file=sys.stderr)
            worst = max(worst, exc.exit_code)
        except RecursionError:
            print(f"{path}: constraint error: program nests too deeply", file=sys.stderr)
            worst = max(worst, 2)
    return worst


def main(argv: list[str] | None = None) -> int:
    if sys.getrecursionlimit() < 20000:
        sys.setrecursionlimit(20000)
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("help", "-h", "--help"):
        print(USAGE, end="")
        return 0
    cmd, rest = args[0], args[1:]
    if cmd == "run":
        return _cmd_run(rest)
    if cmd == "check":
        return _cmd_check(rest)
    if cmd in ("version", "--version", "-V"):
        print(f"qnlk {__version__} (Quenlark reference implementation)")
        return 0
    print(f"qnlk: unknown command `{cmd}`", file=sys.stderr)
    print("Run `qnlk help` for usage.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
