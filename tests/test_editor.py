"""Pseudo-terminal tests for the Quenlark terminal editor.

Each test starts the real qnlk-editor launcher on a PTY, sends terminal bytes,
and checks the saved file and the exit status.
"""
from __future__ import annotations

import fcntl
import os
import pty
import select
import signal
import struct
import subprocess
import termios
import time
from pathlib import Path

import pytest

from conftest import ROOT

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the editor targets a POSIX terminal")

EDITOR = ROOT / "subprojects" / "editor"
LAUNCHER = EDITOR / "qnlk-editor"
SOURCE = EDITOR / "src" / "editor.qnlk"

DOWN = "\x1b[B"
UP = "\x1b[A"
RIGHT = "\x1b[C"
LEFT = "\x1b[D"
HOME = "\x1b[H"
END = "\x1b[F"
PGDN = "\x1b[6~"
DELETE = "\x1b[3~"
CTRL_C = "\x03"
CTRL_F = "\x06"
CTRL_G = "\x07"
CTRL_N = "\x0e"
CTRL_P = "\x10"
CTRL_Q = "\x11"
CTRL_S = "\x13"
CTRL_V = "\x16"
CTRL_X = "\x18"
CTRL_Z = "\x1a"
ENTER = "\r"
BACKSPACE = "\x7f"
TAB = "\t"


class EditorSession:
    def __init__(self, file=None, rows=24, cols=80):
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        cmd = [str(LAUNCHER)] + ([str(file)] if file is not None else [])
        self.proc = subprocess.Popen(
            cmd, stdin=slave, stdout=slave, stderr=slave, close_fds=True, start_new_session=True
        )
        os.close(slave)
        self.output = b""

    def _read_once(self, timeout=0.2):
        ready, _, _ = select.select([self.master], [], [], timeout)
        if not ready:
            return b""
        try:
            chunk = os.read(self.master, 65536)
        except OSError:
            return b""
        self.output += chunk
        return chunk

    def wait_for(self, needle: bytes, timeout=8.0, start: int | None = None):
        if start is None:
            start = 0
        deadline = time.monotonic() + timeout
        while needle not in self.output[start:]:
            if time.monotonic() > deadline:
                tail = self.output[start:][-1800:].decode("utf-8", "replace")
                raise AssertionError(f"timed out waiting for {needle!r}; alive={self.proc.poll() is None}\n--- output tail ---\n{tail}")
            if self.proc.poll() is not None and not self._read_once(0.05):
                if needle not in self.output[start:]:
                    tail = self.output[-1800:].decode("utf-8", "replace")
                    raise AssertionError(f"editor exited ({self.proc.returncode}) before {needle!r}\n--- output tail ---\n{tail}")
            self._read_once(0.05)
        return self.output

    def start(self):
        self.wait_for(b"\x1b[?1049h", timeout=10.0)
        time.sleep(0.3)
        self._drain()
        if self.proc.poll() is not None:
            raise AssertionError("editor exited during startup:\n" + self.output[-1800:].decode("utf-8", "replace"))

    def _drain(self, seconds=0.12):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if not self._read_once(0.02):
                time.sleep(0.01)

    def send(self, data, wait=0.22, settle=0.08):
        if isinstance(data, str):
            data = data.encode("utf-8")
        os.write(self.master, data)
        time.sleep(wait)
        self._drain(settle)
        return self

    def mark(self):
        return len(self.output)

    def resize(self, rows, cols):
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        try:
            os.kill(self.proc.pid, signal.SIGWINCH)
        except ProcessLookupError:
            pass
        time.sleep(0.25)
        self._drain(0.2)

    def finish(self, timeout=6.0):
        try:
            code = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.close()
            raise AssertionError("editor did not exit:\n" + self.output[-1800:].decode("utf-8", "replace"))
        self._drain(0.1)
        return code

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=2)
        try:
            os.close(self.master)
        except OSError:
            pass

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


def test_editor_launcher_source_and_readme():
    assert LAUNCHER.exists() and os.access(LAUNCHER, os.X_OK)
    assert SOURCE.exists()
    readme = (EDITOR / "README.md").read_text(encoding="utf-8").lower()
    for feature in ["save as", "replace all", "go to line", "undo", "resize", "unicode"]:
        assert feature in readme


def test_editor_source_passes_static_checker(qnlk):
    result = qnlk("check", SOURCE)
    assert result.returncode == 0, result.stderr.decode()


def test_open_edit_unicode_backspace_save_quit(tmp_path):
    path = tmp_path / "unicode.txt"
    path.write_text("a😀b", encoding="utf-8")  # no final newline: save must preserve that
    with EditorSession(path) as ed:
        ed.send(RIGHT)
        ed.send("é")
        ed.send(END)
        ed.send("!")
        ed.send(BACKSPACE)
        ed.send(BACKSPACE)
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        assert path.read_text(encoding="utf-8") == "aé😀"
        mark = ed.mark()
        ed.send(CTRL_Q)
        ed.wait_for(b"\x1b[?1049l", start=mark)
        assert ed.finish() == 0


def test_home_end_arrows_enter_backspace_delete_tab_and_save(tmp_path):
    path = tmp_path / "nav.txt"
    path.write_text("one\ntwo\nthree\n", encoding="utf-8")
    with EditorSession(path) as ed:
        for key in [END, "!", DOWN, HOME, ">", RIGHT, "X", ENTER, BACKSPACE, DELETE, TAB, "Z"]:
            ed.send(key, wait=0.27)
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", timeout=5.0)
        assert ed.proc.poll() is None
        assert path.read_text(encoding="utf-8") == "one!\n>tX    Zo\nthree\n"
        ed.send(CTRL_Q)
        assert ed.finish() == 0
        assert b"\x1b[?1049l" in ed.output


def test_undo_restores_buffer_and_save(tmp_path):
    path = tmp_path / "undo.txt"
    path.write_text("abc\ndef\n", encoding="utf-8")
    with EditorSession(path) as ed:
        ed.send("XYZ")
        ed.send(CTRL_Z)
        ed.send(CTRL_Z)
        ed.send(CTRL_Z)
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        assert path.read_text(encoding="utf-8") == "abc\ndef\n"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_copy_cut_paste_lines_through_shortcuts(tmp_path):
    path = tmp_path / "lines.txt"
    path.write_text("one\ntwo\nthree\n", encoding="utf-8")
    with EditorSession(path) as ed:
        ed.send(DOWN)
        ed.send(CTRL_X)
        ed.send(UP)
        ed.send(CTRL_V)
        ed.send(UP)
        ed.send(CTRL_C)
        ed.send(CTRL_V)
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        assert path.read_text(encoding="utf-8") == "one\none\ntwo\nthree\n"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_new_buffer_auto_indent_and_popup_save_as(tmp_path):
    path = tmp_path / "created.txt"
    with EditorSession() as ed:
        ed.send("    first")
        ed.send(ENTER)
        ed.send("second")
        ed.send(CTRL_P)
        ed.wait_for(b"Commands: Up/Down")
        ed.send(DOWN, wait=0.3)
        ed.send(ENTER, wait=0.3)
        ed.wait_for(b"Save as:")
        ed.send(str(path), wait=0.1)
        mark = ed.mark()
        ed.send(ENTER, wait=0.3)
        ed.wait_for(b"Saved", start=mark)
        assert path.read_text(encoding="utf-8") == "    first\n    second"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_popup_toggles_auto_indent_and_syntax_colors(tmp_path):
    path = tmp_path / "toggles.txt"
    path.write_text("  base\n", encoding="utf-8")
    with EditorSession(path) as ed:
        ed.send(CTRL_P)
        ed.wait_for(b"Commands: Up/Down")
        ed.send(DOWN * 7, wait=0.4)
        ed.send(ENTER, wait=0.35)
        ed.wait_for(b"Auto-indent off")
        ed.send(END)
        ed.send(ENTER)
        ed.send("next")
        ed.send(CTRL_P)
        ed.wait_for(b"Commands: Up/Down")
        ed.send(DOWN * 8, wait=0.45)
        ed.send(ENTER, wait=0.35)
        ed.wait_for(b"Syntax colors off")
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        assert path.read_text(encoding="utf-8") == "  base\nnext\n"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_find_goto_line_and_replace_all_from_popup(tmp_path):
    path = tmp_path / "search.txt"
    path.write_text("alpha\nbeta\ngamma beta\n", encoding="utf-8")
    with EditorSession(path) as ed:
        ed.send(CTRL_F)
        ed.wait_for(b"Find:")
        ed.send("beta", wait=0.1)
        ed.send(ENTER, wait=0.3)
        ed.send("!", wait=0.3)
        ed.send(CTRL_G)
        ed.wait_for(b"Go to line:")
        ed.send("1", wait=0.1)
        ed.send(ENTER, wait=0.3)
        ed.send(HOME)
        ed.send("#", wait=0.3)
        ed.send(CTRL_P)
        ed.wait_for(b"Commands: Up/Down")
        ed.send(DOWN * 5, wait=0.4)
        ed.send(ENTER, wait=0.3)
        ed.wait_for(b"Find:")
        ed.send("gamma", wait=0.1)
        ed.send(ENTER, wait=0.3)
        ed.wait_for(b"Replace with:")
        ed.send("GAMMA", wait=0.1)
        mark = ed.mark()
        ed.send(ENTER, wait=0.4)
        ed.wait_for(b"Replaced 1", start=mark)
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        assert path.read_text(encoding="utf-8") == "#alpha\n!beta\nGAMMA beta\n"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_unsaved_changes_guard_cancel_discard_and_save(tmp_path):
    path = tmp_path / "guard.txt"
    path.write_text("safe\n", encoding="utf-8")
    with EditorSession(path) as ed:
        ed.send("X")
        ed.send(CTRL_Q)
        ed.wait_for(b"Unsaved changes")
        ed.send("c", wait=0.3)
        assert ed.proc.poll() is None
        assert path.read_text(encoding="utf-8") == "safe\n"
        ed.send(CTRL_Q)
        ed.wait_for(b"Unsaved changes")
        mark = ed.mark()
        ed.send("d", wait=0.3)
        ed.wait_for(b"\x1b[?1049l", start=mark)
        assert ed.finish() == 0
        assert path.read_text(encoding="utf-8") == "safe\n"

    saved_path = tmp_path / "guard-save.txt"
    saved_path.write_text("old\n", encoding="utf-8")
    with EditorSession(saved_path) as ed:
        ed.send("NEW")
        ed.send(CTRL_Q)
        ed.wait_for(b"Unsaved changes")
        mark = ed.mark()
        ed.send("s", wait=0.35)
        ed.wait_for(b"\x1b[?1049l", start=mark)
        assert ed.finish() == 0
        assert saved_path.read_text(encoding="utf-8") == "NEWold\n"


def test_new_guard_discard_then_save_as_keeps_original(tmp_path):
    original = tmp_path / "original.txt"
    target = tmp_path / "fresh.txt"
    original.write_text("keep\n", encoding="utf-8")
    with EditorSession(original) as ed:
        ed.send("X")
        ed.send(CTRL_N)
        ed.wait_for(b"Unsaved changes")
        ed.send("d", wait=0.3)
        ed.send("fresh", wait=0.3)
        ed.send(CTRL_S)
        ed.wait_for(b"Save as:")
        ed.send(str(target), wait=0.1)
        mark = ed.mark()
        ed.send(ENTER, wait=0.35)
        ed.wait_for(b"Saved", start=mark)
        assert original.read_text(encoding="utf-8") == "keep\n"
        assert target.read_text(encoding="utf-8") == "fresh"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_open_file_from_popup_then_edit_and_save(tmp_path):
    source = tmp_path / "source.txt"
    other = tmp_path / "other.txt"
    source.write_text("SRC\n", encoding="utf-8")
    other.write_text("DST line\n", encoding="utf-8")
    with EditorSession(source) as ed:
        ed.send(CTRL_P)
        ed.wait_for(b"Commands: Up/Down")
        ed.send(DOWN, wait=0.3)
        ed.send(DOWN, wait=0.3)
        ed.send(ENTER, wait=0.35)
        ed.wait_for(b"Open file:")
        ed.send(str(other), wait=0.1)
        mark = ed.mark()
        ed.send(ENTER, wait=0.35)
        ed.wait_for(b"Opened", start=mark)
        ed.send(END)
        ed.send("!")
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        assert other.read_text(encoding="utf-8") == "DST line!\n"
        assert source.read_text(encoding="utf-8") == "SRC\n"
        ed.send(CTRL_Q)
        assert ed.finish() == 0


def test_resize_redraw_view_follows_cursor_and_page_keys(tmp_path):
    path = tmp_path / "long.txt"
    path.write_text("\n".join(f"line {i}" for i in range(1, 61)) + "\n", encoding="utf-8")
    with EditorSession(path, rows=24, cols=80) as ed:
        ed.send(PGDN, wait=0.3)
        ed.send(PGDN, wait=0.3)
        ed.send(PGDN, wait=0.3)
        ed.send("X", wait=0.3)
        before = ed.mark()
        ed.resize(rows=8, cols=30)
        ed.wait_for(b"\x1b[8;1H", timeout=5.0, start=before)
        ed.send(END, wait=0.3)
        ed.send("Y", wait=0.3)
        mark = ed.mark()
        ed.send(CTRL_S)
        ed.wait_for(b"Saved", start=mark)
        lines = path.read_text(encoding="utf-8").split("\n")
        assert len(lines) == 61
        assert lines[-1] == "XY" and lines[58] == "line 59"
        assert ed.proc.poll() is None
        ed.send(CTRL_Q)
        assert ed.finish() == 0
