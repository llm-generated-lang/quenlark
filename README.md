# Quenlark

Quenlark is a small functional programming language that is **branchless** and
**loopless**, with a reference interpreter, a command-line tool, tests,
examples, and four subprojects written in Quenlark itself.

| Name | Value |
| --- | --- |
| Language | Quenlark |
| Command-line tool | `qnlk` |
| Source files | `*.qnlk` |
| Reference package | `quenlark/` (Python 3.14, no dependencies) |
| Compiler subproject | `qnlk-compile` (`subprojects/compiler`) |
| Editor subproject | `qnlk-editor` (`subprojects/editor`) |
| Compressor subproject | `qnlk-pack` (`subprojects/compressor`) |
| Build tool subproject | `qnlk-build` (`subprojects/build`) |

The name, tool, extension, package, and subproject names are used consistently
throughout this repository. No other existing tool or extension is required.

## Quick start

```sh
./qnlk run examples/hello.qnlk
./qnlk run examples/fizzbuzz.qnlk
./qnlk run examples/word_count.qnlk examples/words.txt
./qnlk run examples/receipt.qnlk
./qnlk check examples/hello.qnlk
python3 -m pytest -q
```

`qnlk run FILE [args...]` evaluates FILE and calls the function it evaluates
to (normally `main`) with the list of program arguments. `qnlk check FILE`
parses and statically checks without running. `qnlk version` and `qnlk help`
print the version and usage. Usage or source errors exit with status 2; runtime
errors and nonzero `finish` calls exit with status 1; a normal run exits 0.

## The branchless and loopless definition

This section is the normative definition for this project. A program either
conforms to it or the implementation rejects it with an error that names the
alternative.

### Branchless

A Quenlark program has **no conditional control flow**. There is no `if`,
`then`, `else`, `match`, `case`, `switch`, `cond`, `unless`, `when`, ternary
operator, or short-circuit boolean operator.

Selection is a total expression over values:

- `choose(mask, yes, no)` is an **ordinary eager function**. It evaluates both
  `yes` and `no` before choosing one value. It has no jump and no skipped side
  effects. It is suitable for pure expressions, such as selecting a string or
  a number.
- The eager boolean operators are `&` (and), `|` (or), and `!` (not). They work
  on booleans and never short-circuit. `and`, `or`, and `not` are forbidden
  words.
- When only one branch should perform an effect or risky computation, do not
  put it inside `choose`. Use a `Result` (`ok(value)` / `err(reason)`) and
  select lazily with `bind`, `map_result`, or `or_else`. The helper pattern
  used by the subprojects is:

  ```qnlk
  let when_result = fn(mask, yes_fn, no_fn) =>
    bind(
      or_else(
        bind(choose(mask, ok("yes"), err("no")), fn(ignored) => ok({arm: "yes", value: yes_fn()})),
        fn(ignored) => ok({arm: "no", value: no_fn()})),
      fn(tagged) => tagged.value);
  ```

  `yes_fn` or `no_fn` is called only when its branch is selected. A
  `lazy_state(fallback, mask, yes_fn, no_fn)` wrapper built on this is used in
  programs with state and I/O.
- Reaching the end of a process is still possible: the host builtins `finish`
  and `exit`-like behavior are outside the language's value flow; conforming
  library code returns `err(reason)` instead of silently stopping. CLI entry
  points may call `finish(1)` after reporting an error.

There is no assignment, mutation, variable declaration, or reassignment
syntax. `let name = expr;` creates an immutable binding whose scope is the
rest of the expression chain. `=` outside `let` is rejected as a constraint
error, and bindings cannot self-reference.

### Loopless

A Quenlark program has **no loop or recursion syntax**. There is no `while`,
`for`, `do`, `loop`, `repeat`, `until`, `rec`, user-defined recursive
function, `break`, `continue`, or `return`. Every `let` definition is
sequential and non-recursive. The resolver rejects undefined forward names and
self-references statically; closures also capture an environment snapshot, so
a function cannot see a later or currently-being-defined binding.

Iteration is expressed only through total, finite list combinators and the
progress driver:

| combinator | behavior |
| --- | --- |
| `map(list, fn)` | transform each element |
| `filter(list, predicate)` | keep elements whose predicate is truthy |
| `fold(list, init, fn(acc, item))` | left fold over a list |
| `foldi(list, init, fn(acc, item, index))` | left fold with 0-based index |
| `fold_range(start, end, init, fn(acc, i))` | left fold over integers `start..end-1` |
| `map_range(start, end, fn(i))` | map over integers `start..end-1` |
| `flat_map(list, fn)` | concatenate mapped lists |
| `iterate(value, count, fn(value))` | apply a function `count` times |
| `any`, `all`, `find`, `find_index` | finite search predicates |
| `sort(list, less)` | functional sort with a comparator |
| `drive(state, step)` | repeat `step` until it returns `err(final_state)` |

`drive(state, step)` is the only unbounded-looking iteration primitive. Its
step receives the current state and returns `ok(next_state)` to continue or
`err(final_state)` to stop. It has a default limit of 10,000,000 steps, can be
given a lower explicit limit as a third argument, and raises a runtime error
(with a hint) if the limit is reached. It cannot skip steps or jump out; the
step produces the next state and the stop condition is data.

Combining these primitives is enough for the compiler, editor, compressor,
builder, and all ten benchmarks. There is no general user-defined `while`
replacement hidden behind syntax.

### Grammar (what is allowed and forbidden)

A source file is one expression chain ending in a body expression:

```
program  := expr EOF
expr     := "let" IDENT "=" expr ";" expr
          | "fn" "(" params ")" "=>" expr
          | binary-expression
atom     := NUMBER | STRING | "true" | "false" | "null" | IDENT
          | "(" expr ")" | "[" items "]" | "{" fields "}"
postfix  := atom { "(" args ")" | "." IDENT | "[" expr "]" }
binary   := "|" (lowest), "&", comparisons, "+" / "-", "*" / "/" / "//" / "%"
unary    := "-" | "!"
```

Comments begin with `#` and run to the end of the line. Identifiers are
Unicode-aware names; strings support `\n`, `\t`, `\r`, `\\`, `\"`, `\0`,
`\xHH`, `\uHHHH`, and `\UHHHHHHHH`; numbers include decimal, hexadecimal
`0x`, binary `0b`, octal `0o`, floats, and exponents. Records have fields
`{name: value}` accessed as `record.name` or `get(record, "name", default)`;
lists use `[a, b, c]` and `get`/`index`.

The lexer and parser reject, with an explanation of the alternative:

- branch words (`if`, `then`, `else`, `match`, `case`, `switch`, `when`,
  `cond`, `unless`, and similar) — branchless; use `choose` or `Result`
  selection;
- loop words (`while`, `for`, `do`, `loop`, `repeat`, `until`) — loopless; use
  the finite combinators or `drive`;
- `break`, `continue`, `return` — no early control flow; use `err` in a
  `drive` step or `bind`;
- `try`, `catch`, `throw`, `raise`, `except`, `finally` — errors are data;
  return `ok`/`err`;
- `and`, `or`, `not` — operators are eager `&`, `|`, `!`;
- `rec`, `recursive`, `recur` — recursion is forbidden;
- `import`, `include`, `module`, `class`, `struct`, `enum`, `interface`,
  `trait` — a program is one file;
- assignment outside `let`, self-reference, undefined names, and forward
  references;
- reserved punctuation/operators that are not part of the expression grammar.

### Value model

Values are dynamically typed and immutable: `null`, booleans, arbitrary-size
integers, IEEE-754 floats, UTF-8 strings, lists, records, functions/closures,
and `Result` values `ok(value)` / `err(reason)`. There is no observable
mutation; list and record operations return new values. Closures capture the
environment at definition time. Integer division by zero and float division by
zero are totalized to `0` / an explicit total definition rather than raising a
host exception; invalid types and out-of-range operations are reported as
runtime errors with source position and a hint. Side-effecting host builtins
generally return a `Result` where failure is expected (file I/O, process
spawning, terminal operations, binary stdout).

### Effects and selection

Pure selection uses `choose`. Effectful selection uses `Result`:

- `ok(v)`, `err(reason)`, `is_ok`, `is_err`, `value`, `error`, `unwrap_or`
- `bind(result, fn(value) => result)` chains the success path
- `map_result(result, fn)` maps a success value
- `or_else(result, fn(reason) => result)` handles an error lazily

Because `bind` does not call its function for `err`, and `or_else` does not
call its handler for `ok`, these provide lazy sequencing without conditional
syntax. A common style is a chain of `bind` calls for files and process steps,
with `choose` used only for total value selection.

### Conforming programs and the boundary

A conforming program is a single `.qnlk` file that uses only the grammar above,
contains no banned word or self-reference, calls no user-defined function
recursively, and performs all repetition with finite combinators or `drive`.
Its `main` function receives the argument list and returns a value; it may
print, write files, or return results.

The boundary of the interpretation is deliberate:

- The **reference interpreter, builtins, terminal bridge, and compiler
  emitter** are written in Python and may use ordinary loops, branches, and
  host control flow. They are the implementation of the language's finite
  combinators and host interface, not Quenlark programs.
- The language gives up conditional syntax and early exit. Cost and
  non-termination are expressed as data: a recursive-looking algorithm must be
  rewritten as a `drive` state machine or a fold, and a failed operation must
  be represented in a `Result`.
- `choose` is eager by definition. Writing `choose(cond, print("a"), print("b"))`
  performs both prints; that is a misuse of `choose` for effects, not a hidden
  branch. Use `Result` sequencing (`when_result`/`lazy_state` patterns) when
  one side must not run.
- `drive` is the one sanctioned iterative driver, bounded by a step limit so a
  non-progressing program becomes an error rather than an infinite loop.
- Host calls such as `run`, `read_text`, `term_key`, `finish`, and
  `write_stdout_bytes` are explicit externals. They may fail; conforming code
  handles their `Result` values. `finish` is an escape hatch for process exit
  codes at the top level, not a control-flow construct inside library logic.
- Text handling is UTF-8; `len`/`chars` count Unicode characters, and
  `bytes_of_text`/`text_of_bytes`, `write_stdout_bytes`, and byte conversions
  cover binary protocols.

## Examples

- `examples/hello.qnlk` — hello world.
- `examples/fizzbuzz.qnlk` — iteration and selection end to end (1..30).
- `examples/word_count.qnlk` — punctuation stripping and sorted word counts;
  takes a file path and reads `examples/words.txt` when given no argument.
- `examples/receipt.qnlk` — structured receipt records, line items, tax, and
  formatted totals.

Golden outputs are in `examples/expected/` and checked by
`tests/test_examples.py`.

## Standard library summary

The builtins are registered in `quenlark/builtins.py`; this is the complete
surface used by the subprojects and benchmarks:

- **values/records:** `type_of`, `to_string`, `display_width`, `len`, `get`,
  `push`, `concat`, `slice`, `reverse`, `take`, `drop`, `keys`, `values`,
  `has`, `put`, `delete`, `merge`, `with`, `sort`, `zip`, `enumerate`,
  `chunks`.
- **results:** `ok`, `err`, `is_ok`, `is_err`, `value`, `error`, `unwrap_or`,
  `bind`, `map_result`, `or_else`.
- **iteration:** `range`, `range_from`, `map`, `map_range`, `filter`, `fold`,
  `foldi`, `fold_range`, `iterate`, `flat_map`, `any`, `all`, `find`,
  `find_index`, `drive`.
- **numbers:** `abs`, `min`, `max`, `floor`, `ceil`, `round`, `sqrt`, `pow`,
  `int`, `float`, `is_int`, `is_float`, `is_number`, `is_nan`, `is_infinite`,
  `clamp`, `format_fixed`, `format_sci`.
- **text:** `chars`, `join`, `split`, `split_whitespace`, `lines`, `trim`,
  `trim_start`, `trim_end`, `starts_with`, `ends_with`, `contains`, `replace`,
  `upper`, `lower`, `ord`, `chr`, `substr`, `find_str`, `repeat_str`,
  `pad_left`, `pad_right`, `parse_int`, `parse_float`, `regex_count`,
  `regex_replace_all`.
- **bytes/bits:** `bytes_of_text`, `text_of_bytes`, `hex_encode`,
  `hex_decode`, `crc32`, `int_to_bytes`, `bytes_to_int`, `write_stdout_bytes`,
  `band`, `bor`, `bxor`, `bshl`, `bshr`.
- **I/O and host:** `print`, `write`, `eprint`, `read_bytes`, `read_text`,
  `read_file`, `read_text_file`, `write_file`, `write_text_file`,
  `write_file_atomic`, `path_exists`, `is_dir`, `is_file`, `make_dir`,
  `list_dir`, `remove_file`, `rename_file`, `path_join`, `dirname`, `basename`,
  `getenv`, `run`, `finish`, `clock_ms`, `monotonic_ms`, `sleep_ms`.
- **terminal (editor bridge):** `term_enter`, `term_leave`, `term_size`,
  `term_key`, `term_write`.

`regex_count` and `regex_replace_all` use Python-syntax regular expressions;
invalid patterns return `err(...)` and are handleable as data. They were added
as core builtins with tests when regex-redux needed regex matching.

All input and output is handled as data where practical: `read_file` returns
`Result` with bytes, `read_text_file` returns `Result` with text, `run` returns
`Result` with `{status, stdout, stderr}`, and file mutators return `Result`.
`print`/`write` return `null`; `write_stdout_bytes` returns a `Result`.

## Subprojects

Each subproject is an independent git repository linked into this repository
as a git submodule at `subprojects/<name>`, written in Quenlark, and tested
through its real command-line interface.

### `subprojects/compiler` — `qnlk-compile`

A self-contained lexer and canonical **Core Quenlark** emitter written in
Quenlark. It accepts the conforming subset (a `let` chain of literals, lambdas,
calls, records, lists, operators, and the core builtins), rejects banned
words, malformed escapes, unbalanced delimiters, unknown symbols, and empty
programs, and reports `file:line:col` diagnostics. Compiling the compiler with
itself reaches a fixed point (`stage1 == stage2`). See
`subprojects/compiler/README.md` for exactly what it accepts, what it rejects,
and the limits of canonical source emission versus bytecode/native backends.

### `subprojects/editor` — `qnlk-editor`

A modeless, full-screen POSIX terminal editor written as a Quenlark state
machine using immutable lines and raw ANSI alternate-screen output. Features:
open/save/save-as/new with unsaved-changes guards; cursor movement with
arrows, Home/End, PageUp/PageDown; typing, Enter, Backspace, Delete, Tab, and
optional auto-indent; undo; line cut/copy/paste; find and replace-all;
goto-line; settings toggles for auto-indent and syntax colors; Quenlark syntax
highlighting; resize redraw; and a discoverable `Ctrl-P` popup command menu.
Prompts and confirmations are in-screen overlays. UTF-8 text and final-newline
bytes are preserved on save. `tests/test_editor.py` drives the real editor
through a pseudo-terminal.

### `subprojects/compressor` — `qnlk-pack`

A lossless compressor and decompressor for project files with a **QZP1**
format: `magic "QZP1"` + big-endian u32 original length + chunks + big-endian
u32 CRC-32. Chunks are literal runs (tag 0, LEB128 length, bytes) and repeated
byte runs (tag 1, LEB128 count >= 3, byte). Limits: original length at most
5,000,000 bytes, bounded varints and chunk expansion, and CRC verification.
Commands support files and `-` for stdin/stdout; existing outputs are refused
unless `-f`/`--force` is given. Damaged, truncated, bad-magic, bad-checksum,
or invalid input is returned as a data error and reported with exit status 1,
never a crash. Full layout and test vectors are in
`subprojects/compressor/README.md`.

### `subprojects/build` — `qnlk-build`

A build tool reading `quenlark.qbuild` manifests. Directives: `project NAME`,
optional `compiler PATH`, optional `out DIR`, and `target NAME SOURCE
[NEEDS dep1,dep2]`. It validates the manifest with line numbers, creates output
directories, invokes `qnlk-compile` with an argv list (never a shell), stops at
the first failure, and uses `OUT/NAME.qnlk` outputs. Target names allow letters,
digits, `_`, `-`, `.`; dependencies must be defined earlier. `--list` prints
target names without compiling; `TARGET ...` builds selected targets and their
dependencies in manifest order. The repository's own `quenlark.qbuild` builds
the examples. See `subprojects/build/README.md`.

## Benchmarks

`benchmarks/` contains ten pure-Quenlark ports of Benchmarks Game tasks:
`spectral-norm`, `n-body`, `fannkuch-redux`, `fasta`, `binary-trees`,
`k-nucleotide`, `mandelbrot`, `pidigits`, `regex-redux`, and
`reverse-complement`. Each conforms to the branchless/loopless definition and
uses the official algorithm and output format.

- `python3 benchmarks/run.py` runs the quick verified suite in parallel.
- `python3 benchmarks/run.py --full` runs the official N values (not practical
  under the reference interpreter).
- `python3 scripts/compare_reference.py` checks and times the quick suite
  against CPython reference implementations (all ten tasks) and compiled C
  references (five tasks: spectral-norm, n-body, fasta, binary-trees,
  mandelbrot).
- Official fixture files used for verification are bundled in
  `benchmarks/expected/`: fasta N=1000 is both the fasta expected output and
  stdin for k-nucleotide, regex-redux, and reverse-complement, with the
  official output files for those three tasks.
- Per-task reports are in `benchmarks/agents/<task>.md`, each ending with
  `SUBTASK_COMPLETE`.

The quick suite verifies byte-for-byte official outputs where they exist and
independent reference outputs otherwise. Full official sizes are too slow for
the Python tree-walking interpreter; reports state this limit honestly rather
than claiming full-size measurements.

## Limits and design notes

- One file per program; there is no import/module system. Shared code is a
  prefix `let` chain.
- Dynamic typing with runtime type errors carrying position and hints; there
  is no static type checker beyond name/recursion checks.
- Tree-walking interpreter; performance is far below compiled C and CPython.
  The benchmark comparison quantifies this on quick sizes.
- `choose` is eager; use `Result` chains for effects. This is intentional: a
  hidden lazy jump would reintroduce branching control flow.
- `drive` is bounded (10M steps by default). Programs that need more iterations
  should pass an explicit larger limit, or use a finite combinator.
- The subprojects use only the Quenlark surface described above; where a
  language gap appeared (bit/byte helpers, `or_else`, regex, stdout bytes), it
  was added to the core with tests rather than worked around in the subproject.
- No C engine is used, so no `banned.h` is present. If a C backend is added
  later, the ban-header from the project brief must be placed beside those C
  sources.

## License

MIT. See `LICENSE`.
