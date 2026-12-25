"""Recursive-descent parser for Quenlark.

The grammar is intentionally tiny and contains no conditional or loop forms:

    program  := expr EOF
    expr     := "let" IDENT "=" expr ";" expr
              | binary expression
    atom     := NUMBER | STRING | "true" | "false" | "null"
              | IDENT | "(" expr ")" | list | record
              | "fn" "(" params ")" "=>" expr
    postfix  := atom { "(" args ")" | "." IDENT | "[" expr "]" }
"""
from __future__ import annotations

from .ast import Binary, Call, Expr, Field, Index, Lambda, Let, ListLit, Literal, RecordLit, Unary, Var
from .errors import ConstraintError, ParseError
from .lexer import Token, tokenize

# Higher number binds tighter.
PRECEDENCE = {
    "PIPE": 1,
    "AMP": 2,
    "EQEQ": 3, "NE": 3, "LT": 3, "LE": 3, "GT": 3, "GE": 3,
    "PLUS": 4, "MINUS": 4,
    "STAR": 5, "SLASH": 5, "FLOORDIV": 5, "PERCENT": 5,
}
BIN_TEXT = {
    "PIPE": "|", "AMP": "&", "EQEQ": "==", "NE": "!=", "LT": "<", "LE": "<=",
    "GT": ">", "GE": ">=", "PLUS": "+", "MINUS": "-", "STAR": "*",
    "SLASH": "/", "FLOORDIV": "//", "PERCENT": "%",
}


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0

    @property
    def cur(self) -> Token:
        return self.tokens[self.i]

    def at(self, kind: str) -> bool:
        return self.cur.kind == kind

    def take(self, kind: str, what: str) -> Token:
        if not self.at(kind):
            self.fail(f"expected {what}", self.cur)
        tok = self.cur
        self.i += 1
        return tok

    def fail(self, message: str, tok: Token | None = None, hint: str | None = None):
        tok = tok or self.cur
        seen = "end of file" if tok.kind == "EOF" else f"`{tok.value}`"
        raise ParseError(f"{message}; found {seen}", tok.pos, hint)

    def parse_program(self) -> Expr:
        if self.at("EOF"):
            raise ParseError(
                "empty program",
                self.cur.pos,
                "A program is one expression. For example: let main = fn(args) => print(\"hello\"); main",
            )
        expr = self.parse_expr(0)
        if not self.at("EOF"):
            tok = self.cur
            if tok.kind == "EQUAL":
                raise ConstraintError(
                    "assignment is not allowed: bindings are immutable",
                    tok.pos,
                    "Use `let name = expression;` and continue with a body expression.",
                )
            if tok.kind == "SEMI":
                raise ParseError(
                    "unexpected `;`: only a let binding may be followed by `;`",
                    tok.pos,
                    "A program ends with one expression. Remove the final `;`, or add `let name = ...;` before it.",
                )
            self.fail("unexpected token after the program expression", tok)
        return expr

    def parse_expr(self, min_prec: int) -> Expr:
        if self.at("LET"):
            left = self.parse_let()
        elif self.at("FN"):
            left = self.parse_lambda()
        elif self.at("MINUS") or self.at("BANG"):
            op_tok = self.cur
            self.i += 1
            operand = self.parse_expr(6)
            if self.at("EQUAL"):
                raise ConstraintError(
                    "assignment is not allowed: bindings are immutable",
                    self.cur.pos,
                    "Use `let name = expression;` for a new binding.",
                )
            left = Unary(op_tok.pos, op_tok.value, operand)
        else:
            left = self.parse_atom()
        left = self.parse_postfix(left)
        while True:
            tok = self.cur
            if tok.kind == "EQUAL":
                raise ConstraintError(
                    "assignment is not allowed: bindings are immutable",
                    tok.pos,
                    "Use `let name = expression;` for a new binding.",
                )
            prec = PRECEDENCE.get(tok.kind)
            if prec is None or prec < min_prec:
                break
            self.i += 1
            right = self.parse_expr(prec + 1)
            left = Binary(tok.pos, BIN_TEXT[tok.kind], left, right)
        return left

    def parse_let(self) -> Expr:
        let_tok = self.take("LET", "`let`")
        if self.at("IDENT") and self.cur.value == "rec":
            raise ConstraintError(
                "recursive definitions are not allowed: Quenlark is loopless",
                self.cur.pos,
                "Every definition is non-recursive. Use map, fold, fold_range, or drive for repetition.",
            )
        name_tok = self.take("IDENT", "a name after `let`")
        if self.at("LPAREN"):
            raise ParseError(
                "`let name(...)` is not a definition form",
                self.cur.pos,
                "Bind a function value instead: let name = fn(args) => expression;",
            )
        self.take("EQUAL", "`=` after the binding name")
        value = self.parse_expr(0)
        self.take("SEMI", "`;` after the binding expression")
        if self.at("EOF"):
            raise ParseError(
                f"binding `{name_tok.value}` has no body",
                self.cur.pos,
                "A let binding needs a following expression. End the program with a body such as `main`.",
            )
        body = self.parse_expr(0)
        return Let(let_tok.pos, str(name_tok.value), value, body)

    def parse_lambda(self) -> Expr:
        fn_tok = self.take("FN", "`fn`")
        self.take("LPAREN", "`(` after `fn`")
        params: list[str] = []
        if not self.at("RPAREN"):
            while True:
                tok = self.take("IDENT", "a parameter name")
                if tok.value in params:
                    raise ParseError(f"duplicate parameter `{tok.value}`", tok.pos, "Give each parameter a distinct name.")
                params.append(str(tok.value))
                if self.at("COMMA"):
                    self.i += 1
                    if self.at("RPAREN"):
                        break
                    continue
                break
        self.take("RPAREN", "`)` after parameters")
        if not self.at("ARROW"):
            self.fail("expected `=>` after function parameters", self.cur, "A function is `fn(x) => expression`.")
        self.i += 1
        body = self.parse_expr(0)
        return Lambda(fn_tok.pos, tuple(params), body)

    def parse_atom(self) -> Expr:
        tok = self.cur
        if tok.kind == "NUMBER":
            self.i += 1
            return Literal(tok.pos, tok.value)
        if tok.kind == "STRING":
            self.i += 1
            return Literal(tok.pos, tok.value)
        if tok.kind == "TRUE":
            self.i += 1
            return Literal(tok.pos, True)
        if tok.kind == "FALSE":
            self.i += 1
            return Literal(tok.pos, False)
        if tok.kind == "NULL":
            self.i += 1
            return Literal(tok.pos, None)
        if tok.kind == "IDENT":
            self.i += 1
            return Var(tok.pos, str(tok.value))
        if tok.kind == "LPAREN":
            self.i += 1
            inner = self.parse_expr(0)
            self.take("RPAREN", "`)` to close the parenthesized expression")
            return inner
        if tok.kind == "LBRACKET":
            return self.parse_list()
        if tok.kind == "LBRACE":
            return self.parse_record()
        if tok.kind == "LET":
            return self.parse_let()
        if tok.kind == "FN":
            return self.parse_lambda()
        if tok.kind == "SEMI":
            raise ParseError("unexpected `;`", tok.pos, "A let binding is `let name = expression; next_expression`.")
        self.fail("expected an expression", tok)
        raise AssertionError("unreachable")

    def parse_list(self) -> Expr:
        start = self.take("LBRACKET", "`[`")
        items: list[Expr] = []
        if not self.at("RBRACKET"):
            while True:
                items.append(self.parse_expr(0))
                if self.at("COMMA"):
                    self.i += 1
                    if self.at("RBRACKET"):
                        break
                    continue
                break
        self.take("RBRACKET", "`]` to close the list")
        return ListLit(start.pos, tuple(items))

    def parse_record(self) -> Expr:
        start = self.take("LBRACE", "`{`")
        fields: list[tuple[str, Expr]] = []
        seen: set[str] = set()
        if not self.at("RBRACE"):
            while True:
                ktok = self.cur
                if ktok.kind not in ("IDENT", "STRING"):
                    self.fail("expected a field name in the record", ktok, "Use a record such as {name: \"Ada\", total: 3}.")
                self.i += 1
                key = str(ktok.value)
                if key in seen:
                    raise ParseError(f"duplicate record field `{key}`", ktok.pos, "Each field name may appear once in a record literal.")
                seen.add(key)
                self.take("COLON", "`:` after the field name")
                fields.append((key, self.parse_expr(0)))
                if self.at("COMMA"):
                    self.i += 1
                    if self.at("RBRACE"):
                        break
                    continue
                break
        self.take("RBRACE", "`}` to close the record")
        return RecordLit(start.pos, tuple(fields))

    def parse_postfix(self, expr: Expr) -> Expr:
        while True:
            if self.at("LPAREN"):
                tok = self.cur
                self.i += 1
                args: list[Expr] = []
                if not self.at("RPAREN"):
                    while True:
                        args.append(self.parse_expr(0))
                        if self.at("COMMA"):
                            self.i += 1
                            if self.at("RPAREN"):
                                break
                            continue
                        break
                self.take("RPAREN", "`)` to close the argument list")
                expr = Call(tok.pos, expr, tuple(args))
            elif self.at("DOT"):
                tok = self.cur
                self.i += 1
                name = self.take("IDENT", "a field name after `.`")
                expr = Field(tok.pos, expr, str(name.value))
            elif self.at("LBRACKET"):
                tok = self.cur
                self.i += 1
                idx = self.parse_expr(0)
                self.take("RBRACKET", "`]` after the index expression")
                expr = Index(tok.pos, expr, idx)
            else:
                return expr


def parse(source: str) -> Expr:
    """Tokenize and parse one Quenlark program."""
    return Parser(tokenize(source)).parse_program()
