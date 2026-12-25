"""Golden-output checks for the example programs, run through the real CLI."""
from pathlib import Path

from conftest import ROOT

EXAMPLES = ROOT / "examples"
EXPECTED = EXAMPLES / "expected"


def test_hello_golden(qnlk):
    result = qnlk("run", EXAMPLES / "hello.qnlk")
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == (EXPECTED / "hello.out").read_bytes()


def test_fizzbuzz_golden(qnlk):
    result = qnlk("run", EXAMPLES / "fizzbuzz.qnlk")
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == (EXPECTED / "fizzbuzz.out").read_bytes()
    lines = result.stdout.decode().splitlines()
    assert len(lines) == 30
    assert lines[14] == "FizzBuzz" and lines[2] == "Fizz" and lines[4] == "Buzz"


def test_word_count_golden_from_file_and_stdin(qnlk):
    expected = (EXPECTED / "word_count.out").read_bytes()
    from_file = qnlk("run", EXAMPLES / "word_count.qnlk", EXAMPLES / "words.txt")
    assert from_file.returncode == 0, from_file.stderr.decode()
    assert from_file.stdout == expected
    from_stdin = qnlk("run", EXAMPLES / "word_count.qnlk", stdin=(EXAMPLES / "words.txt").read_bytes())
    assert from_stdin.returncode == 0, from_stdin.stderr.decode()
    assert from_stdin.stdout == expected


def test_receipt_golden(qnlk):
    result = qnlk("run", EXAMPLES / "receipt.qnlk")
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == (EXPECTED / "receipt.out").read_bytes()


def test_all_examples_pass_the_static_checker(qnlk):
    files = sorted(EXAMPLES.glob("*.qnlk"))
    assert len(files) >= 4
    result = qnlk("check", *files)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode().count("ok: ") == len(files)
