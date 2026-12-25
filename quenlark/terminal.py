"""POSIX terminal primitives used by the editor builtins.

The host decodes bytes into a small key record. Editor logic, drawing, and
state transitions remain in Quenlark.
"""
from __future__ import annotations

import os
import select
import sys
import termios
import tty
from typing import Any

from .errors import RuntimeErrorQL


CSI_KEYS = {
    "A": "up", "B": "down", "C": "right", "D": "left",
    "H": "home", "F": "end", "Z": "shift-tab",
}
TILDE_KEYS = {
    "1": "home", "2": "insert", "3": "delete", "4": "end",
    "5": "pgup", "6": "pgdn", "7": "home", "8": "end",
}


def _key(name: str, ch: str = "") -> dict[str, str]:
    return {"key": name, "ch": ch}


class Terminal:
    def __init__(self) -> None:
        self.saved: list[Any] | None = None
        self.active = False
        self.fd: int | None = None
        self.pending = bytearray()

    def _fd(self) -> int:
        if self.fd is None:
            self.fd = sys.stdin.fileno()
        return self.fd

    def enter(self) -> None:
        if self.active:
            return
        self.fd = sys.stdin.fileno()
        self.saved = termios.tcgetattr(self.fd)
        tty.setraw(self.fd)
        self.active = True
        self.pending.clear()

    def leave(self) -> None:
        if not self.active:
            return
        try:
            if self.saved is not None:
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)
        finally:
            self.active = False
            self.saved = None

    def size(self) -> dict[str, int]:
        try:
            size = os.get_terminal_size(self._fd())
            return {"rows": size.lines, "cols": size.columns}
        except (OSError, ValueError, AttributeError):
            return {"rows": 24, "cols": 80}

    def _fill(self, timeout: float | None) -> bool:
        if self.pending:
            return True
        fd = self._fd()
        ready, _, _ = select.select([fd], [], [], timeout)
        if not ready:
            return False
        try:
            chunk = os.read(fd, 1)
        except OSError:
            return False
        if not chunk:
            return False
        self.pending.extend(chunk)
        return True

    def _byte(self, timeout: float | None) -> int | None:
        if not self._fill(timeout):
            return None
        value = self.pending[0]
        del self.pending[0]
        return value

    def key(self, timeout_ms: int | None = None) -> dict[str, str]:
        timeout = None if timeout_ms is None else max(0, timeout_ms) / 1000.0
        first = self._byte(timeout)
        if first is None:
            return _key("timeout")
        if first == 0x1B:
            second = self._byte(0.05)
            if second is None:
                return _key("escape")
            if second not in (ord("["), ord("O")):
                return _key("alt", chr(second))
            params = bytearray()
            while True:
                nxt = self._byte(0.5)
                if nxt is None:
                    return _key("escape")
                if 0x40 <= nxt <= 0x7E:
                    final = chr(nxt)
                    break
                if len(params) > 32:
                    return _key("unknown")
                params.extend(bytes([nxt]))
            ptext = params.decode("ascii", "ignore")
            if final in CSI_KEYS:
                return _key(CSI_KEYS[final])
            if final == "~":
                num = ptext.split(";")[0]
                return _key(TILDE_KEYS.get(num, "unknown"))
            return _key("unknown")
        if first in (0x0D, 0x0A):
            return _key("enter")
        if first == 0x09:
            return _key("tab")
        if first in (0x08, 0x7F):
            return _key("backspace")
        if first == 0x00:
            return _key("ctrl-space")
        if 1 <= first <= 26:
            return _key("ctrl-" + chr(ord("a") + first - 1))
        if 0x20 <= first <= 0x7E:
            return _key("char", chr(first))
        if first >= 0x80:
            if first < 0xC2:
                return _key("unknown")
            need = 1 if first < 0xE0 else (2 if first < 0xF0 else 3)
            raw = bytearray([first])
            for _ in range(need):
                nxt = self._byte(0.2)
                if nxt is None:
                    return _key("unknown")
                raw.append(nxt)
            try:
                ch = bytes(raw).decode("utf-8")
            except UnicodeDecodeError:
                return _key("unknown")
            return _key("char", ch)
        return _key("unknown")


def guard_text(value: Any, pos, what: str = "term_write") -> str:
    if not isinstance(value, str):
        raise RuntimeErrorQL(f"{what} expects a string", pos)
    return value
