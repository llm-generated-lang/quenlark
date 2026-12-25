"""Tests for the self-hosting Quenlark compiler subproject."""
from __future__ import annotations

import subprocess
import sys

from conftest import ROOT

COMPILER_DIR = ROOT / "subprojects" / "compiler"
LAUNCHER = COMPILER_DIR / "qnlk-compile"
SOURCE = COMPILER_DIR / "src" / "compiler.qnlk"
EXAMPLES = ROOT / "examples"
EXPECTED = EXAMPLES / "expected"


def compile_cmd(*args, stdin=None, timeout=60):
    return subprocess.run([str(LAUNCHER), *map(str, args)], input=stdin, capture_output=True, timeout=timeout)


def test_launcher_exists_and_is_executable():
    assert LAUNCHER.exists()
    assert LAUNCHER.stat().st_mode & 0o111


def test_version_and_help_and_usage_error():
    result = compile_cmd("--version")
    assert result.returncode == 0 and result.stdout.decode().strip() == "qnlk-compile 1.0.0"
    result = compile_cmd("--help")
    assert result.returncode == 0 and b"usage: qnlk-compile" in result.stdout
    result = compile_cmd()
    assert result.returncode == 2
    assert b"missing input file" in result.stderr and b"hint:" in result.stderr
    result = compile_cmd("a", "b")
    assert result.returncode == 2 and b"invalid arguments" in result.stderr


def test_compiles_hello_to_canonical_equivalent_source(tmp_path, qnlk):
    result = compile_cmd(EXAMPLES / "hello.qnlk")
    assert result.returncode == 0, result.stderr.decode()
    text = result.stdout.decode()
    assert text.startswith("let main = fn(args) => print(")
    assert text.endswith("main\n")
    compiled = tmp_path / "hello.compiled.qnlk"
    compiled.write_bytes(result.stdout)
    check = qnlk("check", compiled)
    assert check.returncode == 0, check.stderr.decode()
    run = qnlk("run", compiled)
    assert run.returncode == 0
    assert run.stdout == (EXPECTED / "hello.out").read_bytes()


def test_compiles_examples_to_programs_with_identical_golden_output(tmp_path, qnlk):
    for name in ["hello", "fizzbuzz", "word_count", "receipt"]:
        result = compile_cmd(EXAMPLES / f"{name}.qnlk")
        assert result.returncode == 0, (name, result.stderr.decode())
        out_file = tmp_path / f"{name}.qnlk"
        out_file.write_bytes(result.stdout)
        check = qnlk("check", out_file)
        assert check.returncode == 0, (name, check.stderr.decode())
        args = [out_file] + ([EXAMPLES / "words.txt"] if name == "word_count" else [])
        run = qnlk("run", *args)
        assert run.returncode == 0, (name, run.stderr.decode())
        assert run.stdout == (EXPECTED / f"{name}.out").read_bytes(), name


def test_output_option_and_stdin_input(tmp_path):
    out = tmp_path / "out.qnlk"
    result = compile_cmd("-o", out, EXAMPLES / "hello.qnlk")
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""
    assert out.read_text().startswith("let main =")
    result = compile_cmd("-", stdin=b'let x=[1,2,3];\nlet main = fn(args) => print(x[1]);\nmain\n')
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b"let x = [1, 2, 3];\nlet main = fn(args) => print(x[1]);\nmain\n"


def test_canonical_output_is_idempotent(tmp_path):
    first = compile_cmd(EXAMPLES / "receipt.qnlk")
    assert first.returncode == 0
    second = compile_cmd("-", stdin=first.stdout)
    assert second.returncode == 0
    assert second.stdout == first.stdout


def test_compiler_source_passes_checker(qnlk):
    result = qnlk("check", SOURCE)
    assert result.returncode == 0, result.stderr.decode()


def test_self_hosting_fixed_point(tmp_path, qnlk):
    stage1 = compile_cmd(SOURCE, timeout=90)
    assert stage1.returncode == 0, stage1.stderr.decode()
    stage1_file = tmp_path / "stage1.qnlk"
    stage1_file.write_bytes(stage1.stdout)
    check = qnlk("check", stage1_file)
    assert check.returncode == 0, check.stderr.decode()
    stage2 = qnlk("run", stage1_file, SOURCE, timeout=90)
    assert stage2.returncode == 0, stage2.stderr.decode()
    assert stage2.stdout == stage1.stdout
    # The compiled compiler also compiles other programs correctly.
    hello = qnlk("run", stage1_file, EXAMPLES / "fizzbuzz.qnlk")
    assert hello.returncode == 0, hello.stderr.decode()
    direct = compile_cmd(EXAMPLES / "fizzbuzz.qnlk")
    assert hello.stdout == direct.stdout


def test_forbidden_forms_have_positioned_errors(tmp_path):
    cases = [
        ('let main = fn(a) => if a then 1 else 2; main\n', b"branchless", b"choose"),
        ('let main = fn(a) => while a do a; main\n', b"loopless", b"fold"),
        ('let main = fn() => try 1; main\n', b"exceptions", b"ok("),
        ('let main = fn() => true && false; main\n', b"short-circuit", b"&"),
        ('let main = fn() => a -> b; main\n', b"`->`", b"=>"),
        ('let main = fn() => "unterminated; main\n', b"unterminated string", b"double quote"),
        ('let main = fn() => 1 ? 2 : 3; main\n', b"conditional operator", b"choose"),
    ]
    for source, needle, hint in cases:
        path = tmp_path / "bad.qnlk"
        path.write_text(source)
        result = compile_cmd(path)
        assert result.returncode == 2, (source, result.stderr.decode())
        text = result.stderr.decode()
        assert f"{path}:1:" in text, text
        assert "compile error:" in text, text
        assert needle.decode() in text, text
        assert hint.decode() in text, text


def test_unbalanced_delimiters_and_unknown_symbols_are_positioned(tmp_path):
    cases = [
        ("let x = (1 + 2; x\n", b"unclosed `(`", b"hint:"),
        ("let x = [1, 2)); x\n", b"unmatched `)`", b"hint:"),
        ("let x = {a: 1]; x\n", b"unmatched `]`", b"hint:"),
        ("let x = 1 @ 2; x\n", b"unexpected character", b"hint:"),
        ("let x = 'hi'; x\n", b"single-quoted strings", b"double quotes"),
        ("let x = \"\\q\"; x\n", b"unknown or unfinished string escape", b"hint:"),
        ("# only a comment\n", b"empty program", b"hint:"),
    ]
    for source, needle, hint in cases:
        path = tmp_path / "bad.qnlk"
        path.write_text(source)
        result = compile_cmd(path)
        assert result.returncode == 2, (source, result.stderr.decode())
        text = result.stderr.decode()
        assert f"{path}:" in text and "compile error:" in text, text
        assert needle.decode() in text, text
        assert hint.decode() in text, text


def test_missing_input_file_is_an_error(tmp_path):
    result = compile_cmd(tmp_path / "absent.qnlk")
    assert result.returncode == 2
    assert b"compile error:" in result.stderr
    assert b"hint:" in result.stderr
