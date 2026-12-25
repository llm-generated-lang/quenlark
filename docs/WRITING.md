# Writing Quenlark programs

This guide is practical: how to express ordinary programs without conditional
or loop syntax while keeping them clear and conforming. The normative meaning
of branchless and loopless is in the root `README.md`.

## 1. Program shape

A Quenlark file is a chain of immutable `let` definitions ending in one body
expression. Convention: end with `main`, where `main` is a function receiving
the argument list.

```qnlk
let greeting = fn(name) => "Hello, " + name + "!";

let main = fn(args) =>
  let _ = print(greeting(get(args, 0, "world")));
  null;

main
```

Rules that catch most beginner mistakes:

- `let name = value;` needs a final body after its semicolon. The value of the
  body is the value of the program.
- Definitions are sequential and non-recursive. You cannot call a name that is
  defined later or a function from inside itself.
- `let _ = expr;` discards a value and continues. Use it to sequence printing
  or I/O calls at the top level of a function.
- There is no assignment and no `return`. A function's last expression is its
  result.
- There are no blocks with statements; after a `let`, the rest of the
  expression is the continuation. Indent for readability.
- A semicolon is only valid after a `let` binding, not at the end of the file.

## 2. Values and records

Values are immutable. `put(record, "key", value)` returns a new record; it does
not change the old one. Lists are updated with `with(list, index, value)` or
built with `push(list, item)`; copying is the price of purity.

```qnlk
let item = {name: "tea", price: 2.50, qty: 3};
let priced = put(item, "total", item.price * float(item.qty));
let line = priced.name + ": " + format_fixed(priced.total, 2);
```

Field access `record.name` returns `null` if the field is absent. Use `get`
with a default when optional data is likely:

```qnlk
let qty = get(record, "qty", 0);
```

`get` works on lists and strings for integer keys and records for string keys.
Negative or out-of-range keys return the supplied default (or `null`).

## 3. Selection without branches

Use `choose` only when both alternatives are safe to evaluate:

```qnlk
let label = fn(n) =>
  choose(n % 2 == 0, "even", "odd");
let score = clamp(choose(active, 100, 0), 0, 100);
```

Comparisons (`==`, `!=`, `<`, `<=`, `>`, `>=`) and eager boolean operators
(`&`, `|`, `!`) work on values and booleans:

```qnlk
let in_range = fn(x, lo, hi) => x >= lo & x <= hi;
let even_or_three = fn(n) => n % 2 == 0 | n == 3;
```

Because `&` and `|` never short-circuit, both operands must be total for the
given values. If the second test is only meaningful when the first passes, use
nested `choose` expressions or a `Result` chain.

Always remember: `choose(flag, do_a(), do_b())` calls **both** `do_a()` and
`do_b()`. For effects, use the lazy patterns below.

## 4. Iteration without loops

### Lists and ranges

Prefer the smallest combinator that says what you mean:

```qnlk
let squares = map(range(10), fn(i) => i * i);
let evens = filter(squares, fn(n) => n % 2 == 0);
let total = fold(squares, 0, fn(acc, n) => acc + n);
let indexed = map(enumerate(["a", "b"]), fn(pair) =>
  to_string(get(pair, 0, 0)) + ":" + get(pair, 1, ""));
```

`fold_range(start, end, init, step)` avoids building an intermediate list:

```qnlk
let sum_to = fn(n) => fold_range(0, n, 0, fn(acc, i) => acc + i);
```

`iterate(value, count, fn)` applies a transformation a fixed number of times:

```qnlk
let power_of_two = fn(k) => iterate(1, k, fn(n) => n * 2);
```

`map_range`, `flat_map`, `any`, `all`, `find`, `find_index`, `sort`, `zip`,
`chunks`, and `reverse` cover the rest of the common cases.

### State loops with `drive`

When an iteration cannot be expressed as a single fold over a list, make the
loop state a record and use `drive(state, step)`. The step returns
`ok(next_state)` to continue or `err(final_state)` to stop.

```qnlk
# Collatz steps until 1, written with drive instead of while.
let collatz_steps = fn(start) =>
  let fin = drive({n: start, steps: 0}, fn(s) =>
    choose(s.n == 1, err(s),
      choose(s.n % 2 == 0,
        ok({n: s.n // 2, steps: s.steps + 1}),
        ok({n: 3 * s.n + 1, steps: s.steps + 1}))));
  fin.steps;
```

For multi-phase loops, put a phase field in the state and return
`ok(updated)` with a new phase. For nested loops, either use nested folds or
include stacks/counters in the `drive` state. Stop with `err(final_state)`;
`drive` returns that final state, not an error result.

If a step needs to compute an expensive or side-effecting branch only when
selected, do not write the work inside `choose`. Compute safely, or split the
step into small helper functions returning `Result` and combine with `bind` /
`or_else`.

## 5. Errors and effects as data

File operations, process launching, regex compilation, and terminal calls
return `ok(value)` or `err(reason)`:

```qnlk
let read_or_default = fn(path) =>
  bind(read_text_file(path), fn(text) => ok(text));

let main = fn(args) =>
  let path = get(args, 0, "notes.txt");
  or_else(
    bind(read_text_file(path), fn(text) =>
      let _ = write(text);
      ok(null)),
    fn(reason) =>
      let _ = eprint("could not read " + path + ": " + to_string(reason));
      ok(finish(1)));
```

Useful helpers:

- `bind(result, fn(value) => result)` runs the next step only on `ok`.
- `map_result(result, fn(value))` transforms a success value, keeping `err`.
- `or_else(result, fn(reason) => result)` runs a recovery only on `err`.
- `unwrap_or(result, default)` returns the value or a default.
- `is_ok`, `is_err`, `value(result)`, `error(result)` inspect a result
  (`value(err)` and `error(ok)` return `null`, which is handy for reporting).

For effectful selection, write a local `when_result` / `lazy_state` pair using
the pattern from the README and the subproject sources. This keeps the
unselected branch from running.

## 6. Text and binary data

Strings are Unicode text; `chars(s)` turns a string into a list of characters
and `join(list, sep)` joins them. `split`, `split_whitespace`, `lines`,
`trim`, `upper`, `lower`, `starts_with`, `ends_with`, `replace`, `substr`,
`find_str`, and `format_fixed`/`format_sci` cover most text work.

For binary protocols, use `bytes_of_text`, `text_of_bytes`, `hex_encode` and
`hex_decode`, `crc32`, `band`/`bor`/`bxor`/`bshl`/`bshr` (32-bit bit
operations), `int_to_bytes`/`bytes_to_int` for big-endian fixed-width
integers, and `write_stdout_bytes` for raw standard output. Stdin binary is
available through `read_bytes`.

Remember that `write_stdout_bytes` writes to the underlying binary stream;
do not mix it with text `write`/`print` on the same output unless the order is
intentional and flushed.

## 7. Effects, laziness, and `choose`

A recurring bug in Quenlark code is putting I/O or error-prone computation in
an eager `choose` arm. This fails even when the arm is not selected. Symptoms
are runtime errors such as "got null" or side effects that happen twice.

Rules of thumb:

1. Use `choose` for numbers, strings, records, and lists built from values
   already known to be safe.
2. Use `bind`/`or_else` chains or `when_result`/`lazy_state` for I/O, file
   operations, `run`, and computations that may error on one arm.
3. In folds, if the accumulator is a state with a `failed`/`error` field, check
   it with `lazy_state(acc, acc.failed, fn() => acc, fn() => ...)` rather than
   `choose(acc.failed, acc, ...)`. Otherwise the unused arm still evaluates its
   side effects and may run the next target or compile step after a failure.
4. When indexing, prefer `get(list, i, default)` over `list[i]` if the index
   may be out of range in an eager arm.

## 8. Testing and style

- Run `./qnlk check file.qnlk` after every edit. It catches banned words,
  syntax errors, undefined names, and recursion before runtime.
- Keep definitions small and named for what they return. A `let` chain reads
  top-to-bottom; order helpers so dependencies appear before use.
- Use records as small immutable structs (`{x: 0.0, y: 0.0}`) and `put` to
  update fields. Use `lazy_state` for early-exit fold accumulators.
- Avoid rebuilding large lists with repeated `push`/`concat` when a single
  `map`/`fold_range` produces the final list; the interpreter is a tree walker
  and copies immutable data.
- CLI programs should return `null` from `main` on success and print errors to
  stderr with `eprint`, returning `finish(1)` for a nonzero exit status.
- Add tests for both the happy path and rejection cases: banned words,
  recursion, malformed syntax, errors as data, and exact output bytes.

## 9. Further examples

Read these in order:

1. `examples/hello.qnlk` and `examples/fizzbuzz.qnlk` for basic chains and
   `choose`/`map`.
2. `examples/word_count.qnlk` for folds, records, sorting, and file input.
3. `examples/receipt.qnlk` for nested structured data and formatting.
4. `subprojects/compiler/src/compiler.qnlk` for a long `let` chain organized
   as a lexer/emitter.
5. `subprojects/editor/src/editor.qnlk` for a large state machine with
   `lazy_state`, prompts, and terminal I/O.
6. `subprojects/compressor/src/compress.qnlk` for binary data and `drive`.
7. `benchmarks/*.qnlk` for `drive` algorithms, official output formats, and
   performance-oriented pure code.
