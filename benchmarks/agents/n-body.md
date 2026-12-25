# n-body report

## Status

Complete for the quick verified suite; official-format output checked at the sizes listed below. The full official input size was not timed, as recorded under Blockers.

## Implementation

Implements the official five-body symplectic Euler integration with the official constants, solar mass, offset momentum, pairwise acceleration, and energy calculation in `fold`, `foldi`, `fold_range`, and `drive`-free loops. Default steps=50000000, optional argument for tests; `lazy_state` skips self-interaction branches without eager side effects.

## Test commands

```sh
./qnlk check benchmarks/n-body.qnlk
./qnlk run benchmarks/n-body.qnlk 1000
python3 -m pytest -q tests/test_benchmarks.py -k n_body
python3 scripts/compare_reference.py --task n-body
```

## Observed output

N=1000 prints `-0.169075164` then `-0.169087605`, matching the known official energy values and the CPython/C references. Quick run: 1.184 s. Comparison: Quenlark 1.105 s, CPython 0.026 s (~42x), C 0.0007 s (~1604x); all checked ok.

## Changed files

`benchmarks/n-body.qnlk`, `benchmarks/agents/n-body.md`; shared harness files as listed in `benchmarks/README.md` (including `scripts/reference_c/n_body.c`).

## Blockers

The official 50,000,000-step run was not completed because the reference interpreter is too slow at that scale. Correctness is verified at 1000 steps against the known official energies.

SUBTASK_COMPLETE
