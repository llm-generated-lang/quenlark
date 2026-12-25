# fasta report

## Status

Complete for the quick verified suite; official-format output checked at the sizes listed below. The full official input size was not timed, as recorded under Blockers.

## Implementation

Implements the official single-threaded fasta algorithm: repeat the alu sequence for 2N bases, then weighted IUB (3N) and Homo sapiens (5N) sequences using the official LCG (IM=139968, IA=3877, IC=29573, seed 42), cumulative probability tables, and 60-character wrapping. All loops are folds over ranges.

## Test commands

```sh
./qnlk check benchmarks/fasta.qnlk
./qnlk run benchmarks/fasta.qnlk 1000 > /tmp/fasta.out
cmp /tmp/fasta.out benchmarks/expected/fasta-1000.txt
python3 -m pytest -q tests/test_benchmarks.py -k fasta
python3 scripts/compare_reference.py --task fasta
```

## Observed output

N=1000 output is byte-for-byte identical to the official Benchmarks Game fasta N=1000 output (10,245 bytes). Quick run: 0.263 s. Comparison: Quenlark 0.235 s, CPython 0.021 s (~11x), C 0.0007 s (~340x); all checked ok.

## Changed files

`benchmarks/fasta.qnlk`, `benchmarks/agents/fasta.md`; shared fixture `benchmarks/expected/fasta-1000.txt` (official output, also stdin for the three sequence tasks) and shared harness files including `scripts/reference_c/fasta.c`.

## Blockers

The official N=25,000,000 run was not completed under the tree-walking interpreter. Correctness is verified byte-for-byte at the official N=1000 check input/output.

SUBTASK_COMPLETE
