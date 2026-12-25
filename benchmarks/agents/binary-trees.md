# binary-trees report

## Status

Complete for the quick verified suite; official-format output checked at the sizes listed below. The full official input size was not timed, as recorded under Blockers.

## Implementation

Allocates perfect immutable binary trees as nested records with `fold_range`, checks node counts by walking trees with a `drive` stack (no recursion), and prints the official stretch, per-depth, and long-lived tree lines. Default depth argument 21, optional argument.

## Test commands

```sh
./qnlk check benchmarks/binary-trees.qnlk
./qnlk run benchmarks/binary-trees.qnlk 8
python3 -m pytest -q tests/test_benchmarks.py -k binary_trees
python3 scripts/compare_reference.py --task binary-trees
```

## Observed output

N=8 prints the five official-format lines: stretch depth 9 check 1023; 256 trees of depth 4 check 15872; 64 trees of depth 6 check 16256; 16 trees of depth 8 check 16352; long lived depth 8 check 511. Quick run: 0.855 s. Comparison: Quenlark 0.807 s, CPython 0.022 s (~37x), C 0.0008 s (~1036x); all checked ok.

## Changed files

`benchmarks/binary-trees.qnlk`, `benchmarks/agents/binary-trees.md`; shared harness files including `scripts/reference_c/binary_trees.c`.

## Blockers

The official depth-21 run was not completed (too slow and memory-heavy under the reference interpreter). Values are verified at depth 8 against the independent formula/reference; immutable records mean there is no explicit free phase, unlike the C allocator stress test.

SUBTASK_COMPLETE
