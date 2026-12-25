"""CLI tests with real files, real arguments, and real subprocess boundaries."""
from __future__ import annotations

import json
import os
from pathlib import Path

from conftest import ROOT


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_version_and_help(qnlk):
    result = qnlk("version")
    assert result.returncode == 0
    assert result.stdout.decode().startswith("qnlk 1.0.0")
    result = qnlk("help")
    assert result.returncode == 0
    assert b"qnlk run FILE" in result.stdout
    assert b"choose" in result.stdout


def test_unknown_command_and_missing_file_are_usage_errors(qnlk):
    result = qnlk("frobnicate")
    assert result.returncode == 2
    assert b"unknown command" in result.stderr
    result = qnlk("run")
    assert result.returncode == 2
    result = qnlk("run", "does-not-exist.qnlk")
    assert result.returncode == 2
    assert b"cannot read" in result.stderr


def test_run_real_file_with_real_arguments_stdin_and_unicode(qnlk, tmp_path):
    source = write(
        tmp_path,
        "echo.qnlk",
        'let main = fn(args) => print(to_string(args) + "|" + unwrap_or(read_text(), ""));\nmain\n',
    )
    result = qnlk("run", source, "hé", "two words", stdin="stdin-é\n".encode("utf-8"))
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode("utf-8") == '["hé", "two words"]|stdin-é\n\n'


def test_run_dash_reads_program_from_stdin(qnlk, tmp_path):
    result = qnlk("run", "-", stdin=b'let main = fn(args) => print("from stdin");\nmain\n')
    assert result.returncode == 0
    assert result.stdout == b"from stdin\n"


def test_check_reports_ok_for_valid_and_errors_for_invalid(qnlk, tmp_path):
    good = write(tmp_path, "good.qnlk", "let x = 1; x\n")
    bad = write(tmp_path, "bad.qnlk", "let main = fn(a) => if a then 1 else 2; main\n")
    result = qnlk("check", good)
    assert result.returncode == 0
    assert result.stdout.decode().strip() == f"ok: {good}"
    result = qnlk("check", bad)
    assert result.returncode == 2
    text = result.stderr.decode()
    assert f"{bad}:1:21: constraint error" in text
    assert "^" in text
    assert "choose" in text
    # check does not run the program
    side = write(tmp_path, "side.qnlk", 'let main = fn(a) => print("ran");\nmain\n')
    result = qnlk("check", side)
    assert result.returncode == 0 and result.stdout == f"ok: {side}\n".encode()


def test_check_continues_after_a_bad_file_and_returns_nonzero(qnlk, tmp_path):
    bad = write(tmp_path, "bad.qnlk", "let x = ; x\n")
    good = write(tmp_path, "good.qnlk", "1\n")
    result = qnlk("check", bad, good)
    assert result.returncode == 2
    assert b"syntax error" in result.stderr
    assert f"ok: {good}".encode() in result.stdout


def test_runtime_error_has_position_and_exit_one(qnlk, tmp_path):
    source = write(tmp_path, "boom.qnlk", 'let main = fn(args) => print(1 + "x");\nmain\n')
    result = qnlk("run", source)
    assert result.returncode == 1
    text = result.stderr.decode()
    assert f"{source}:1:32: runtime error" in text
    assert "operator `+`" in text
    assert result.stdout == b""


def test_finish_sets_process_exit_status(qnlk, tmp_path):
    source = write(tmp_path, "exit.qnlk", "let main = fn(args) => finish(7);\nmain\n")
    result = qnlk("run", source)
    assert result.returncode == 7
    assert result.stderr == b""


def test_source_must_be_utf8(qnlk, tmp_path):
    path = tmp_path / "latin1.qnlk"
    path.write_bytes(b'print("\xff")\n')
    result = qnlk("run", path)
    assert result.returncode == 2
    assert b"not valid UTF-8" in result.stderr


def test_file_io_and_run_builtins_via_cli(qnlk, tmp_path):
    target = tmp_path / "out.txt"
    source = write(
        tmp_path,
        "io.qnlk",
        f'''
let path = {json.dumps(str(target))};
let r = write_text_file(path, "héllo\\n");
let back = read_text_file(path);
let r2 = unwrap_or(run(["/bin/sh", "-c", "printf sub"]), {{status: -1, stdout: "", stderr: ""}});
let _ = print(is_ok(r));
let _ = print(back);
let _ = print(r2.status);
let _ = print(r2.stdout);
''' + "\nlet main = fn(args) => null;\nmain\n",
    )
    result = qnlk("run", source)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode("utf-8").splitlines() == ["true", "ok(\"héllo\\n\")", "0", "sub"]
    assert target.read_text(encoding="utf-8") == "héllo\n"


def test_filesystem_errors_are_results_not_crashes(qnlk, tmp_path):
    missing_path = json.dumps(str(tmp_path / "missing"))
    source = write(
        tmp_path,
        "fs.qnlk",
        f'''
let missing = read_file({missing_path});
let bad = write_file({missing_path}, [300]);
let _ = print(is_err(missing));
let _ = print(is_err(bad));
let _ = print(is_err(read_file("")));
''' + "\nlet main = fn(args) => null;\nmain\n",
    )
    result = qnlk("run", source)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b"true\ntrue\ntrue\n"


def test_launcher_is_executable():
    launcher = ROOT / "qnlk"
    assert os.access(launcher, os.X_OK)
    assert launcher.read_bytes().startswith(b"#!")
