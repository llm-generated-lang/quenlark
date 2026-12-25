# fannkuch-redux report

## Status

Complete for the quick verified suite; official-format output checked at the sizes listed below. The full official input size was not timed, as recorded under Blockers.

## Implementation

Implements the official perm1/Tompkins-Paige permutation walk, prefix-reversal flip counting, maximum flips, and alternating-sign checksum using `drive`, `slice`, `reverse`, `concat`, and list updates with `with`. No recursive helper; default N=12, optional argument.

## Test commands

```sh
./qnlk check benchmarks/fannkuch-redux.qnlk
./qnlk run benchmarks/fannkuch-redux.qnlk 7
python3 -m pytest -q tests/test_benchmarks.py -k fannkuch
python3 scripts/compare_reference.py --task fannkuch-redux
```

## Observed output

N=7 prints `228` then `Pfannkuchen(7) = 16`, matching the official output file exactly. Quick run: 0.840 s. Comparison: Quenlark 0.777 s, CPython 0.025 s (~32x); no standalone C reference was added for this task in the quick comparison.

## Changed files

`benchmarks/fannkuch-redux.qnlk`, `benchmarks/agents/fannkuch-redux.md`; shared harness files as listed in `benchmarks/README.md`.

## Blockers

The official N=12 run (12! permutations) was not completed under the tree-walking interpreter; N=7 (the official correctness output) and N=8 were tested, with N=7 used in the quick suite.

SUBTASK_COMPLETE
