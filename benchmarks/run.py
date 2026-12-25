#!/usr/bin/env python3
"""Parallel runner and correctness checker for the Quenlark benchmark ports.

Quick mode (default) runs small inputs that are verified byte-for-byte against
official Benchmarks Game outputs, bundled official fixtures, or independent
reference results. Full mode runs the official N values (very slow under the
reference interpreter) and reports timings without full-output comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(__file__).resolve().parent
QNLK = ROOT / "qnlk"
EXPECTED = BENCH / "expected"
FASTA_INPUT = EXPECTED / "fasta-1000.txt"

EXPECTED_BINARY_TREES_8 = (
    "stretch tree of depth 9\t check: 1023\n"
    "256\t trees of depth 4\t check: 15872\n"
    "64\t trees of depth 6\t check: 16256\n"
    "16\t trees of depth 8\t check: 16352\n"
    "long lived tree of depth 8\t check: 511\n"
)
EXPECTED_PIDIGITS_25 = (
    "3141592653\t:10\n"
    "5897932384\t:20\n"
    "62643     \t:25\n"
)
MANDEL_20_SHA256 = "c847f346557038486d02bbc380925f03e13636da8e7915ff2b6828a252b5f927"


def task_specs(mode: str):
    quick = mode == "quick"
    return {
        "spectral-norm": {
            "args": ["20"] if quick else ["5500"],
            "check": (lambda out: out == b"0.785028045\n") if quick else None,
            "full": False,
        },
        "n-body": {
            "args": ["1000"] if quick else ["50000000"],
            "check": (lambda out: out == b"-0.169075164\n-0.169087605\n") if quick else None,
            "full": False,
        },
        "fannkuch-redux": {
            "args": ["7"] if quick else ["12"],
            "check": (lambda out: out == b"228\nPfannkuchen(7) = 16\n") if quick else None,
        },
        "fasta": {
            "args": ["1000"] if quick else ["25000000"],
            "check": (lambda out: out == EXPECTED.joinpath("fasta-1000.txt").read_bytes()) if quick else None,
            "full": False,
        },
        "binary-trees": {
            "args": ["8"] if quick else ["21"],
            "check": (lambda out: out.decode() == EXPECTED_BINARY_TREES_8) if quick else None,
            "full": False,
        },
        "k-nucleotide": {
            "args": [],
            "stdin": FASTA_INPUT if quick else None,
            "check": (lambda out: out == EXPECTED.joinpath("knucleotide-1000.txt").read_bytes()) if quick else None,
            "full": False,
        },
        "mandelbrot": {
            "args": ["20"] if quick else ["16000"],
            "check": (lambda out: out.startswith(b"P4\n20 20\n") and len(out) == 69 and hashlib.sha256(out).hexdigest() == MANDEL_20_SHA256) if quick else None,
            "full": False,
        },
        "pidigits": {
            "args": ["25"] if quick else ["10000"],
            "check": (lambda out: out.decode() == EXPECTED_PIDIGITS_25) if quick else None,
        },
        "regex-redux": {
            "args": [],
            "stdin": FASTA_INPUT if quick else None,
            "check": (lambda out: out == EXPECTED.joinpath("regexredux-1000.txt").read_bytes()) if quick else None,
            "full": False,
        },
        "reverse-complement": {
            "args": [],
            "stdin": FASTA_INPUT if quick else None,
            "check": (lambda out: out == EXPECTED.joinpath("revcomp-1000.txt").read_bytes()) if quick else None,
            "full": False,
        },
    }


def run_one(name: str, spec: dict, timeout: float):
    command = [str(QNLK), "run", str(BENCH / f"{name}.qnlk"), *spec.get("args", [])]
    stdin = spec.get("stdin")
    data = stdin.read_bytes() if stdin else None
    started = time.perf_counter()
    try:
        proc = subprocess.run(command, input=data, capture_output=True, timeout=timeout)
        elapsed = time.perf_counter() - started
    except subprocess.TimeoutExpired:
        return {"task": name, "ok": False, "seconds": timeout, "status": "timeout"}
    if proc.returncode != 0:
        return {"task": name, "ok": False, "seconds": elapsed, "status": f"exit {proc.returncode}", "stderr": proc.stderr.decode("utf-8", "replace")[:1000]}
    check = spec.get("check")
    if check is not None and not check(proc.stdout):
        return {"task": name, "ok": False, "seconds": elapsed, "status": "wrong output", "bytes": len(proc.stdout)}
    return {"task": name, "ok": True, "seconds": elapsed, "status": "ok", "bytes": len(proc.stdout)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run Quenlark Benchmarks Game ports in parallel.")
    parser.add_argument("--mode", choices=["quick", "full"], default="quick")
    parser.add_argument("--full", action="store_true", help="shorthand for --mode full")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--task", action="append", default=[], help="task name (repeatable)")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--json", type=Path, default=None, help="write results as JSON")
    args = parser.parse_args(argv)
    mode = "full" if args.full else args.mode
    specs = task_specs(mode)
    names = args.task or list(specs)
    unknown = [name for name in names if name not in specs]
    if unknown:
        parser.error("unknown task(s): " + ", ".join(unknown))
    if args.jobs < 1:
        parser.error("--jobs must be at least 1")
    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run_one, name, specs[name], args.timeout): name for name in names}
        for future in as_completed(futures):
            results.append(future.result())
    order = {name: i for i, name in enumerate(specs)}
    results.sort(key=lambda item: order[item["task"]])
    print(f"mode={mode} tasks={len(results)} jobs={args.jobs}")
    print(f"{'task':20s} {'status':12s} {'seconds':>9s} {'bytes':>10s}")
    for item in results:
        print(f"{item['task']:20s} {item['status']:12s} {item['seconds']:9.3f} {item.get('bytes', 0):10d}")
        if not item["ok"] and item.get("stderr"):
            print(item["stderr"].rstrip(), file=sys.stderr)
    if args.json:
        args.json.write_text(json.dumps({"mode": mode, "results": results}, indent=2) + "\n", encoding="utf-8")
    return 0 if all(item["ok"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
