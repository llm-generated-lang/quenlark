#!/usr/bin/env python3
"""Compare Quenlark quick benchmarks with CPython and C reference programs.

The CPython references (scripts/reference_cpu.py) implement all ten tasks.
The C references (scripts/reference_c/*.c) implement five tasks where a small
standalone C program is practical. Every output is checked against the same
quick-suite expected output used by benchmarks/run.py. Timings include process
startup and are single quick-size runs, so they are indicative, not official
Benchmarks Game measurements.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.run import EXPECTED, BENCH, QNLK, task_specs  # noqa: E402

REF_PY = Path(__file__).resolve().parent / "reference_cpu.py"
REF_C = Path(__file__).resolve().parent / "reference_c"
C_SOURCES = {
    "spectral-norm": ("spectral_norm.c", ["-lm"]),
    "n-body": ("n_body.c", ["-lm"]),
    "fasta": ("fasta.c", []),
    "binary-trees": ("binary_trees.c", []),
    "mandelbrot": ("mandelbrot.c", []),
}


def run(command, stdin_bytes, timeout):
    started = time.perf_counter()
    proc = subprocess.run(command, input=stdin_bytes, capture_output=True, timeout=timeout)
    elapsed = time.perf_counter() - started
    return proc, elapsed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Compare Quenlark benchmarks against CPython and C references.")
    parser.add_argument("--mode", choices=["quick"], default="quick")
    parser.add_argument("--task", action="append", default=[])
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)
    specs = task_specs("quick")
    names = args.task or list(specs)
    unknown = [name for name in names if name not in specs]
    if unknown:
        parser.error("unknown task(s): " + ", ".join(unknown))
    gcc = shutil.which("gcc")
    rows = []
    failed = False
    with tempfile.TemporaryDirectory(prefix="qnlk-ref-") as tmp:
        tmpdir = Path(tmp)
        for name in names:
            spec = specs[name]
            stdin_data = spec["stdin"].read_bytes() if spec.get("stdin") else None
            check = spec.get("check")
            ql_cmd = [str(QNLK), "run", str(BENCH / f"{name}.qnlk"), *spec.get("args", [])]
            ql_proc, ql_secs = run(ql_cmd, stdin_data, args.timeout)
            ql_ok = ql_proc.returncode == 0 and (check is None or check(ql_proc.stdout))
            py_cmd = [sys.executable, str(REF_PY), name, "quick"]
            py_proc, py_secs = run(py_cmd, stdin_data, args.timeout)
            py_ok = py_proc.returncode == 0 and (check is None or check(py_proc.stdout))
            c_secs = None
            c_status = "-"
            if name in C_SOURCES and gcc:
                source, libs = C_SOURCES[name]
                binary = tmpdir / name.replace("-", "_")
                compile_result = subprocess.run(
                    [gcc, "-O2", str(REF_C / source), "-o", str(binary), *libs],
                    capture_output=True, text=True, timeout=120,
                )
                if compile_result.returncode != 0:
                    c_status = "compile-fail"
                else:
                    c_proc, c_secs = run([str(binary), *spec.get("args", [])], stdin_data, args.timeout)
                    c_ok = c_proc.returncode == 0 and (check is None or check(c_proc.stdout))
                    c_status = "ok" if c_ok else "WRONG"
                    if not c_ok:
                        failed = True
            row = {
                "task": name,
                "quenlark_seconds": ql_secs,
                "quenlark_ok": ql_ok,
                "cpython_seconds": py_secs,
                "cpython_ok": py_ok,
                "c_seconds": c_secs,
                "c_status": c_status,
            }
            rows.append(row)
            if not ql_ok or not py_ok:
                failed = True
    print(f"quick comparison (one run per entry; process startup included)")
    print(f"{'task':20s} {'quenlark':>10s} {'cpython':>10s} {'ql/py':>8s} {'c':>10s} {'ql/c':>8s}  checks")
    for row in rows:
        py = row["cpython_seconds"]
        c = row["c_seconds"]
        ql_py_ratio = row["quenlark_seconds"] / py if py else 0.0
        ql_c_ratio = (row["quenlark_seconds"] / c) if c else None
        c_text = f"{c:10.4f}" if c is not None else f"{row['c_status']:>10s}"
        ratio_text = f"{ql_c_ratio:8.1f}x" if ql_c_ratio is not None else f"{'-':>8s}"
        checks = f"ql={'ok' if row['quenlark_ok'] else 'FAIL'} py={'ok' if row['cpython_ok'] else 'FAIL'} c={row['c_status']}"
        print(f"{row['task']:20s} {row['quenlark_seconds']:10.4f} {py:10.4f} {ql_py_ratio:7.1f}x {c_text} {ratio_text}  {checks}")
    if args.json:
        args.json.write_text(json.dumps({"mode": "quick", "rows": rows}, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
