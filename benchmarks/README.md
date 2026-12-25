# Quenlark benchmarks

Ten ports of The Computer Language Benchmarks Game tasks, written in pure
Quenlark (only the core language and its builtins, with no imperative
extensions). Each program conforms to the branchless and loopless rules: no
conditional or loop syntax, no recursion; iteration uses folds, maps, and
`drive`, and effect selection uses `Result` chains.

| task | file | default N (official) | quick verified N |
| --- | --- | --- | --- |
| spectral-norm | `spectral-norm.qnlk` | 5500 | 20 |
| n-body | `n-body.qnlk` | 50000000 | 1000 |
| fannkuch-redux | `fannkuch-redux.qnlk` | 12 | 7 |
| fasta | `fasta.qnlk` | 25000000 | 1000 |
| binary-trees | `binary-trees.qnlk` | 21 | 8 |
| k-nucleotide | `k-nucleotide.qnlk` | stdin FASTA | official 10 KB input (N=1000) |
| mandelbrot | `mandelbrot.qnlk` | 16000 | 20 |
| pidigits | `pidigits.qnlk` | 10000 | 25 |
| regex-redux | `regex-redux.qnlk` | stdin FASTA | official 10 KB input (N=1000) |
| reverse-complement | `reverse-complement.qnlk` | stdin FASTA | official 10 KB input (N=1000) |

The four stdin tasks read standard input; the others take an optional integer
argument and use the official default when it is omitted. Full official sizes
are not practical under the Python reference interpreter, so verification uses
the quick sizes above. The 10 KB input is the official fasta N=1000 output,
and the three expected output files for k-nucleotide, regex-redux, and
reverse-complement are the official Benchmarks Game download files. The fasta
program at N=1000 reproduces the official output byte-for-byte; the two other
fixtures are derived from the same input.

`run.py` is the parallel runner:

```
python3 benchmarks/run.py                  # quick suite, verifies every output
python3 benchmarks/run.py --jobs 4         # choose parallelism
python3 benchmarks/run.py --task fasta     # one task
python3 benchmarks/run.py --full           # official N values (very slow)
```

`scripts/compare_reference.py` runs CPython reference implementations (and
compiled C references where gcc is available) on the same quick inputs to
compare timings; see the files in `scripts/`.

Per-task reports are in `benchmarks/agents/<task>.md`.
