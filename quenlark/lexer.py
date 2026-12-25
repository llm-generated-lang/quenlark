"""Lexer for Quenlark.

The lexer enforces part of the branchless/loopless definition directly: words
that name conditional or looping control flow become constraint errors before
the parser ever sees them.
"""
from __future__ import annotations

from dataclasses import dataclass

from .errors import ConstraintError, ParseError, Pos


@dataclass(frozen=True)
class Token:
    kind: str
    value: object
    pos: Pos


KEYWORDS = {
    "let": "LET",
    "fn": "FN",
    "true": "TRUE",
    "false": "FALSE",
    "null": "NULL",
}

BRANCH_WORDS = {"if", "then", "else", "elif", "match", "case", "switch", "when", "cond", "unless"}
LOOP_WORDS = {"while", "for", "do", "loop", "repeat", "until"}
EXIT_WORDS = {"break", "continue", "return"}
EFFECT_WORDS = {"try", "catch", "throw", "raise", "except", "finally"}
BOOLEAN_WORDS = {"and", "or", "not"}
RECURSION_WORDS = {"rec", "recursive", "recur"}
MODULE_WORDS = {"import", "include", "module", "class", "struct", "enum", "interface", "trait"}

TWO_CHAR = {
    "==": "EQEQ",
    "!=": "NE",
    "<=": "LE",
    ">=": "GE",
    "=>": "ARROW",
    "//": "FLOORDIV",
}
ONE_CHAR = {
    "(": "LPAREN",
    ")": "RPAREN",
    "[": "LBRACKET",
    "]": "RBRACKET",
    "{": "LBRACE",
    "}": "RBRACE",
    ",": "COMMA",
    ":": "COLON",
    ";": "SEMI",
    ".": "DOT",
    "+": "PLUS",
    "-": "MINUS",
    "*": "STAR",
    "/": "SLASH",
    "%": "PERCENT",
    "<": "LT",
    ">": "GT",
    "=": "EQUAL",
    "&": "AMP",
    "|": "PIPE",
    "!": "BANG",
    "[": "LBRACKET",
    "]": "RBRACKET",
}


def _banned_hint(word: str) -> tuple[str, str]:
    """Return (message, hint) for a reserved-but-forbidden word."""
    if word in BRANCH_WORDS:
        return (
            f"`{word}` is not allowed: Quenlark is branchless",
            "Use choose(condition, when_true, when_false). It is an ordinary function: "
            "both value arguments are evaluated and there is no conditional jump.",
        )
    if word in LOOP_WORDS:
        return (
            f"`{word}` is not allowed: Quenlark is loopless",
            "Use a finite combinator instead: map, filter, fold, fold_range, "
            "iterate, or drive. There is no loop or jump syntax.",
        )
    if word in EXIT_WORDS:
        return (
            f"`{word}` is not allowed: Quenlark has no early control flow",
            "Use bind on a Result, or return err(final_state) from a drive step.",
        )
    if word in EFFECT_WORDS:
        return (
            f"`{word}` is not allowed: Quenlark has no exceptions",
            "Return ok(value) or err(reason), then use bind, map_result, or unwrap_or.",
        )
    if word in BOOLEAN_WORDS:
        return (
            f"`{word}` is not allowed: Quenlark operators never short-circuit",
            "Use `&`, `|`, and `!`. Both operands of `&` and `|` are evaluated.",
        )
    if word in RECURSION_WORDS:
        return (
            f"`{word}` is not allowed: Quenlark is loopless",
            "Recursion is forbidden. Every definition is non-recursive; iterate with map, fold, fold_range, or drive.",
        )
    if word in MODULE_WORDS:
        return (
            f"`{word}` is not supported: a Quenlark program is one file",
            "Put shared definitions earlier in the same file as a let chain.",
        )
    return (f"`{word}` is not part of Quenlark", "")


def _decode_escape(src: str, i: int, pos: Pos) -> tuple[str, int]:
    """Decode one escape after a backslash; i points at the escape letter."""
    if i >= len(src):
        raise ParseError("unfinished escape in string", pos, "Add the escape letter before the closing quote.")
    c = src[i]
    simple = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}
    if c in simple:
        return simple[c], i + 1
    if c in ("u", "U"):
        width = 4 if c == "u" else 8
        digits = src[i + 1 : i + 1 + width]
        if len(digits) != width or any(d not in "0123456789abcdefABCDEF" for d in digits):
            raise ParseError(
                f"invalid \\{c} escape", pos,
                f"Use exactly {width} hexadecimal digits, for example " + ("\\u00e9" if width == 4 else "\\U0001f600") + ".",
            )
        code = int(digits, 16)
        if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
            raise ParseError("escape is not a Unicode scalar value", pos, "Use a code point in U+0000..U+10FFFF, excluding surrogates.")
        return chr(code), i + 1 + width
    if c == "x":
        digits = src[i + 1 : i + 3]
        if len(digits) != 2 or any(d not in "0123456789abcdefABCDEF" for d in digits):
            raise ParseError("invalid \\x escape", pos, "Use exactly two hexadecimal digits, for example \\x41.")
        return chr(int(digits, 16)), i + 3
    raise ParseError(f"unknown escape `\\{c}`", pos, "Use \\n, \\t, \\r, \\\\, \\\", \\0, \\xHH, \\uHHHH, or \\UHHHHHHHH; double a backslash for a literal one.")


def tokenize(src: str) -> list[Token]:
    """Tokenize source. The returned list always ends with an EOF token."""
    tokens: list[Token] = []
    i = 0
    line = 1
    col = 1
    n = len(src)

    def pos_now() -> Pos:
        return Pos(line, col, i)

    def advance_char() -> None:
        nonlocal i, line, col
        if src[i] == "\n":
            line += 1
            col = 1
        else:
            col += 1
        i += 1

    while i < n:
        c = src[i]
        if c in " \t\r\n":
            advance_char()
            continue
        if c == "#":
            while i < n and src[i] != "\n":
                advance_char()
            continue
        p = pos_now()
        # Forbidden operators get dedicated explanations.
        if src.startswith("&&", i) or src.startswith("||", i):
            op = src[i : i + 2]
            raise ConstraintError(
                f"`{op}` is not allowed: Quenlark boolean operators never short-circuit",
                p,
                "Use `&` or `|`. Both operands are always evaluated.",
            )
        if src.startswith("->", i):
            raise ConstraintError("`->` is not allowed", p, "Write function types with `=>`: fn(x) => expression.")
        if src.startswith("?->", i) or c == "?":
            raise ConstraintError(
                "`?` is not allowed: Quenlark has no conditional operator",
                p,
                "Use choose(condition, when_true, when_false); both alternatives are evaluated.",
            )
        if src.startswith("++", i) or src.startswith("--", i):
            op = src[i : i + 2]
            raise ConstraintError(
                f"`{op}` is not allowed",
                p,
                "Values are immutable. Use `+ 1` and bind the result with let.",
            )
        if src.startswith(("+=", "-=", "*=", "/=", "%="), i):
            op = src[i : i + 2]
            raise ConstraintError(
                f"assignment operator `{op}` is not allowed",
                p,
                "Bindings are immutable. Use `let name = expression;` for a new value.",
            )
        if c == "'":
            raise ParseError("single-quoted strings are not supported", p, 'Use double quotes: "text".')
        if c == '"':
            advance_char()
            out: list[str] = []
            while True:
                if i >= n or src[i] == "\n":
                    raise ParseError("unterminated string", p, "Close the string with a double quote on the same line, or use \\n.")
                ch = src[i]
                if ch == '"':
                    advance_char()
                    break
                if ch == "\\":
                    esc_pos = pos_now()
                    advance_char()
                    decoded, i = _decode_escape(src, i, esc_pos)
                    # The decoded text does not contain newlines in source; column advance
                    # is based on the consumed escape characters, not the value.
                    col += 0
                    out.append(decoded)
                    # Recompute col from i is awkward after _decode_escape, so count consumed chars.
                    consumed = (i - esc_pos.index) - 1
                    col += consumed
                    continue
                out.append(ch)
                advance_char()
            tokens.append(Token("STRING", "".join(out), p))
            continue
        if c.isdigit():
            if c == "0" and i + 1 < n and src[i + 1] in "xXbBoO":
                mark = src[i + 1].lower()
                base, valid = {"x": (16, "0123456789abcdefABCDEF"), "b": (2, "01"), "o": (8, "01234567")}[mark]
                j = i + 2
                while j < n and (src[j] in valid or src[j] == "_"):
                    j += 1
                raw = src[i:j]
                digits = raw[2:]
                if not digits or digits.startswith("_") or digits.endswith("_") or "__" in digits:
                    raise ParseError(f"invalid base-{base} number `{raw}`", p, f"Write digits of base {base} directly after 0{mark}, for example 0{mark}10.")
                try:
                    value = int(digits.replace("_", ""), base)
                except ValueError:
                    raise ParseError(f"invalid base-{base} number `{raw}`", p) from None
                while i < j:
                    advance_char()
                tokens.append(Token("NUMBER", value, p))
                continue
            j = i
            while j < n and (src[j].isdigit() or src[j] == "_"):
                j += 1
            is_float = False
            if j < n and src[j] == "." and j + 1 < n and src[j + 1].isdigit():
                is_float = True
                j += 1
                while j < n and (src[j].isdigit() or src[j] == "_"):
                    j += 1
            if j < n and src[j] in "eE":
                k = j + 1
                if k < n and src[k] in "+-":
                    k += 1
                if k < n and src[k].isdigit():
                    is_float = True
                    j = k
                    while j < n and (src[j].isdigit() or src[j] == "_"):
                        j += 1
            raw = src[i:j]
            text = raw.replace("_", "")
            if text.endswith("_") or "__" in raw:
                raise ParseError("misplaced underscore in number", p, "Use underscores only between digits, for example 1_000.")
            try:
                value: object = float(text) if is_float else int(text, 10)
            except ValueError:
                raise ParseError(f"invalid number `{raw}`", p) from None
            while i < j:
                advance_char()
            tokens.append(Token("NUMBER", value, p))
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            word = src[i:j]
            if word in BRANCH_WORDS or word in LOOP_WORDS or word in EXIT_WORDS or word in EFFECT_WORDS or word in BOOLEAN_WORDS or word in RECURSION_WORDS or word in MODULE_WORDS:
                msg, hint = _banned_hint(word)
                raise ConstraintError(msg, p, hint)
            kind = KEYWORDS.get(word, "IDENT")
            while i < j:
                advance_char()
            tokens.append(Token(kind, word, p))
            continue
        two = src[i : i + 2]
        if two in TWO_CHAR:
            advance_char()
            advance_char()
            tokens.append(Token(TWO_CHAR[two], two, p))
            continue
        if c in ONE_CHAR:
            advance_char()
            tokens.append(Token(ONE_CHAR[c], c, p))
            continue
        raise ParseError(f"unexpected character `{c}`", p, "Remove it, or write it inside a double-quoted string.")
    tokens.append(Token("EOF", None, Pos(line, col, n)))
    return tokens
