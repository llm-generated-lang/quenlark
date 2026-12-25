import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quenlark import Runtime  # noqa: E402
from quenlark.errors import ConstraintError, ExitRequest, ParseError, RuntimeErrorQL  # noqa: E402


@pytest.fixture
def qnlk():
    def run(*args, stdin=None, cwd=None, timeout=30):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, str(ROOT / "qnlk"), *map(str, args)],
            input=stdin,
            capture_output=True,
            cwd=cwd or ROOT,
            env=env,
            timeout=timeout,
        )
    return run


class Program:
    """Small helper for in-process interpreter tests."""

    def __init__(self):
        self.out = None
        self.err = None
        self.rt = None

    def run(self, source, args=None):
        import io
        from quenlark.terminal import Terminal

        self.out = io.StringIO()
        self.err = io.StringIO()
        self.rt = Runtime(stdin=io.BytesIO(b""), stdout=self.out, stderr=self.err, terminal=Terminal())
        return self.rt.run(source, args or [])

    def eval(self, source):
        import io
        from quenlark.terminal import Terminal

        self.out = io.StringIO()
        self.err = io.StringIO()
        self.rt = Runtime(stdin=io.BytesIO(b""), stdout=self.out, stderr=self.err, terminal=Terminal())
        return self.rt.evaluate(source)
