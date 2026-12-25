"""Error types and source-location formatting for Quenlark."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Pos:
    line: int
    col: int
    index: int = 0


class QuenlarkError(Exception):
    """Base class for every user-facing Quenlark error."""

    kind = "error"
    exit_code = 1

    def __init__(self, message: str, pos: Pos | None = None, hint: str | None = None):
        super().__init__(message)
        self.message = message
        self.pos = pos
        self.hint = hint


class ParseError(QuenlarkError):
    kind = "syntax error"
    exit_code = 2


class ConstraintError(QuenlarkError):
    kind = "constraint error"
    exit_code = 2


class RuntimeErrorQL(QuenlarkError):
    kind = "runtime error"
    exit_code = 1


class ExitRequest(Exception):
    """Controlled process exit requested by the finish builtin."""

    def __init__(self, code: int):
        super().__init__(code)
        self.code = code


def format_error(err: QuenlarkError, source: str, filename: str) -> str:
    """Return a diagnostic with a source line and caret."""
    out = []
    if err.pos is None:
        out.append(f"{filename}: {err.kind}: {err.message}")
    else:
        out.append(f"{filename}:{err.pos.line}:{err.pos.col}: {err.kind}: {err.message}")
        lines = source.splitlines()
        if 1 <= err.pos.line <= len(lines):
            text = lines[err.pos.line - 1]
            out.append("  " + text)
            # Tabs are expanded to four spaces so the caret lines up in terminals.
            prefix = text[: max(0, err.pos.col - 1)].replace("\t", "    ")
            out.append("  " + " " * len(prefix) + "^")
    if err.hint:
        out.append("  hint: " + err.hint)
    return "\n".join(out)
