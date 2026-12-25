# mandelbrot report

## Status

Complete for the quick verified suite; official-format output checked at the sizes listed below. The full official input size was not timed, as recorded under Blockers.

## Implementation

Implements the official 50-iteration escape algorithm with `fold_range`, packs bits MSB-first into a PBM P4 header, pads each row to a byte boundary, and writes raw bytes with `write_stdout_bytes`. Default N=16000, optional argument.

## Test commands

```sh
./qnlk check benchmarks/mandelbrot.qnlk
./qnlk run benchmarks/mandelbrot.qnlk 20 > /tmp/mandel.pbm
python3 -m pytest -q tests/test_benchmarks.py -k mandelbrot
python3 scripts/compare_reference.py --task mandelbrot
```

## Observed output

N=20 output is 69 bytes: header `P4\n20 20\n` plus 60 packed bytes, SHA-256 c847f346557038486d02bbc380925f03e13636da8e7915ff2b6828a252b5f927, matching the independent Python PBM reference. Quick run: 0.336 s. Comparison: Quenlark 0.313 s, CPython 0.022 s (~14x), C 0.0006 s (~537x); all checked ok.

## Changed files

`benchmarks/mandelbrot.qnlk`, `benchmarks/agents/mandelbrot.md`; shared harness files including `scripts/reference_c/mandelbrot.c`.

## Blockers

The official N=16000 bitmap run was not completed (too slow under the tree-walking interpreter). N=20 and N=40 reference checks confirm the format, bit packing, and values; full-size timing is unmeasured.

SUBTASK_COMPLETE
