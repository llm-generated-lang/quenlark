"""Correctness tests for the ten Benchmarks Game ports in pure Quenlark."""
from __future__ import annotations

import hashlib
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import ROOT

BENCH = ROOT / "benchmarks"
EXPECTED = BENCH / "expected"
QNLK = ROOT / "qnlk"
TASKS = [
    "spectral-norm", "n-body", "fannkuch-redux", "fasta", "binary-trees",
    "k-nucleotide", "mandelbrot", "pidigits", "regex-redux", "reverse-complement",
]

FASTA_INPUT = EXPECTED / "fasta-1000.txt"
EXPECTED_PIDIGITS_25 = (
    "3141592653\t:10\n"
    "5897932384\t:20\n"
    "62643     \t:25\n"
)
EXPECTED_BINARY_TREES_8 = (
    "stretch tree of depth 9\t check: 1023\n"
    "256\t trees of depth 4\t check: 15872\n"
    "64\t trees of depth 6\t check: 16256\n"
    "16\t trees of depth 8\t check: 16352\n"
    "long lived tree of depth 8\t check: 511\n"
)
MANDEL_20_SHA256 = "c847f346557038486d02bbc380925f03e13636da8e7915ff2b6828a252b5f927"


def run_task(task, *args, stdin=None, timeout=90):
    return subprocess.run(
        [str(QNLK), "run", str(BENCH / (task + ".qnlk")), *map(str, args)],
        input=stdin, capture_output=True, timeout=timeout,
    )


def test_all_benchmark_sources_pass_the_constraint_checker():
    for task in TASKS:
        result = subprocess.run([str(QNLK), "check", str(BENCH / (task + ".qnlk"))], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, (task, result.stderr)


def test_fasta_matches_official_output_at_n_1000():
    result = run_task("fasta", 1000)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == EXPECTED.joinpath("fasta-1000.txt").read_bytes()


def test_k_nucleotide_matches_official_output():
    result = run_task("k-nucleotide", stdin=FASTA_INPUT.read_bytes())
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == EXPECTED.joinpath("knucleotide-1000.txt").read_bytes()


def test_regex_redux_matches_official_output():
    result = run_task("regex-redux", stdin=FASTA_INPUT.read_bytes())
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == EXPECTED.joinpath("regexredux-1000.txt").read_bytes()


def test_reverse_complement_matches_official_output():
    result = run_task("reverse-complement", stdin=FASTA_INPUT.read_bytes())
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == EXPECTED.joinpath("revcomp-1000.txt").read_bytes()


def test_spectral_norm_matches_independent_reference_at_n_20():
    result = run_task("spectral-norm", 20)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b"0.785028045\n"


def test_n_body_matches_official_known_energy_at_1000_steps():
    result = run_task("n-body", 1000)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b"-0.169075164\n-0.169087605\n"


def test_fannkuch_redux_matches_official_output_at_n_7():
    result = run_task("fannkuch-redux", 7)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b"228\nPfannkuchen(7) = 16\n"


def test_binary_trees_matches_reference_checks_at_n_8():
    result = run_task("binary-trees", 8)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode() == EXPECTED_BINARY_TREES_8


def test_mandelbrot_matches_independent_pbm_reference_at_n_20():
    result = run_task("mandelbrot", 20)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.startswith(b"P4\n20 20\n")
    assert len(result.stdout) == 69
    assert hashlib.sha256(result.stdout).hexdigest() == MANDEL_20_SHA256


def test_pidigits_matches_pi_digits_and_padding_at_25():
    result = run_task("pidigits", 25)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode() == EXPECTED_PIDIGITS_25


def test_benchmark_runner_quick_mode_runs_in_parallel():
    result = subprocess.run(
        ["python3", str(BENCH / "run.py"), "--jobs", "2", "--task", "pidigits", "--task", "fannkuch-redux"],
        capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "ok" in result.stdout and "pidigits" in result.stdout and "fannkuch-redux" in result.stdout
