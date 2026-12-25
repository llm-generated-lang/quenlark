# spectral-norm report

## Status

Complete for the quick verified suite; official-format output checked at the sizes listed below. The full official input size was not timed, as recorded under Blockers.

## Implementation

Implements the official A(i,j) = 1/((i+j)(i+j+1)/2+i+1) operator, multiply/transpose, ten iterations of u -> A^T A u, and sqrt(v.u/u.u) with `map`, `fold_range`, and `fold`. Uses only pure folds and eager `choose`; default N=5500, optional N argument.

## Test commands

```sh
./qnlk check benchmarks/spectral-norm.qnlk
./qnlk run benchmarks/spectral-norm.qnlk 20
python3 -m pytest -q tests/test_benchmarks.py -k spectral
python3 scripts/compare_reference.py --task spectral-norm
```

## Observed output

N=20 prints `0.785028045` (12 bytes), matching the independent Python reference `0.785028045`. Quick run: 0.248 s under the parallel runner. Comparison: Quenlark 0.247 s, CPython 0.021 s (~12x), C 0.0006 s (~389x); all three checked ok.

## Changed files

`benchmarks/spectral-norm.qnlk`, `benchmarks/agents/spectral-norm.md`; shared harness added for the suite (`benchmarks/run.py`, `benchmarks/expected/`, `scripts/compare_reference.py`, `scripts/reference_cpu.py`, `scripts/reference_c/spectral_norm.c`, `tests/test_benchmarks.py`).

## Blockers

The official N=5500 run was not completed: it is far too slow under the Python tree-walking interpreter (quick N=20 already takes about 0.25 s). Official output format `%.9f` and algorithm are implemented; only the full-size timing is unmeasured.

SUBTASK_COMPLETE
