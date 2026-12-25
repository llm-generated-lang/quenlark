"""Core language tests: syntax, constraints, values, combinators, builtins."""
from __future__ import annotations

import io

import pytest

from conftest import Program
from quenlark import Runtime
from quenlark.errors import ConstraintError, ParseError, RuntimeErrorQL
from quenlark.parser import parse
from quenlark.resolver import resolve
from quenlark.terminal import Terminal
from quenlark.values import Err, Ok, display


@pytest.fixture
def prog():
    return Program()


MAIN_PRINT = 'let main = fn(args) => print("%s");\nmain\n'


def wrap_print(expr: str) -> str:
    return f'let main = fn(args) => print({expr});\nmain\n'


def eval_expr(prog, expr):
    return prog.eval(expr)


# ---------------------------------------------------------------- grammar/constraints
@pytest.mark.parametrize("word", ["if", "then", "else", "elif", "match", "case", "switch", "when", "cond", "unless"])
def test_branch_words_are_rejected_with_choose_hint(word):
    src = f"let main = fn(args) => {word} true; main\n"
    with pytest.raises(ConstraintError) as err:
        Runtime().check(src)
    assert "branchless" in str(err.value)
    assert "choose" in (err.value.hint or "")


@pytest.mark.parametrize("word", ["while", "for", "do", "loop", "repeat", "until"])
def test_loop_words_are_rejected_with_combinator_hint(word):
    src = f"let main = fn(args) => {word} true; main\n"
    with pytest.raises(ConstraintError) as err:
        Runtime().check(src)
    assert "loopless" in str(err.value)
    assert any(name in (err.value.hint or "") for name in ("fold", "map", "iterate", "drive"))


@pytest.mark.parametrize("word", ["break", "continue", "return"])
def test_early_exit_words_are_rejected(word):
    src = f"let main = fn(args) => {word} 1; main\n"
    with pytest.raises(ConstraintError) as err:
        Runtime().check(src)
    assert "early control flow" in str(err.value)


@pytest.mark.parametrize("word", ["try", "catch", "throw", "raise", "except", "finally"])
def test_exception_words_are_rejected_with_result_hint(word):
    src = f"let main = fn(args) => {word} 1; main\n"
    with pytest.raises(ConstraintError) as err:
        Runtime().check(src)
    assert "exceptions" in str(err.value)
    assert "ok(" in (err.value.hint or "") or "err(" in (err.value.hint or "")


@pytest.mark.parametrize("word", ["and", "or", "not"])
def test_short_circuit_boolean_words_are_rejected(word):
    with pytest.raises(ConstraintError) as err:
        Runtime().check(f"let x = true {word} false; x\n")
    assert "short-circuit" in str(err.value)


@pytest.mark.parametrize("op", ["&&", "||"])
def test_short_circuit_symbols_are_rejected(op):
    with pytest.raises(ConstraintError) as err:
        Runtime().check(f"let x = true {op} false; x\n")
    assert "short-circuit" in str(err.value)


def test_conditional_operator_is_rejected():
    with pytest.raises(ConstraintError) as err:
        Runtime().check("let x = true ? 1 : 2; x\n")
    assert "choose" in (err.value.hint or "")


def test_assignment_and_update_operators_are_rejected():
    for src in ["let x = 1; x = 2\n", "let x = 1; x += 2; x\n", "let x = 1; x++\n"]:
        with pytest.raises((ConstraintError, ParseError)) as err:
            Runtime().check(src)
        assert "immutable" in (err.value.hint or "") or "not allowed" in err.value.message


def test_rec_keyword_and_direct_recursion_are_rejected():
    with pytest.raises(ConstraintError) as err:
        Runtime().check("let rec f = fn(n) => n; f\n")
    assert "loopless" in str(err.value)
    with pytest.raises(ConstraintError) as err:
        Runtime().check("let f = fn(n) => f(n - 1); f(3)\n")
    assert "recursive reference" in err.value.message
    assert "fold" in (err.value.hint or "")


def test_recursion_through_nested_lambda_and_local_let_is_rejected():
    src = "let f = fn(n) => let g = fn(x) => f(x); g(n); f(1)\n"
    with pytest.raises(ConstraintError) as err:
        Runtime().check(src)
    assert "recursive reference" in err.value.message


def test_mutual_recursion_is_rejected_as_undefined_forward_name():
    src = "let even = fn(n) => choose(n == 0, true, odd(n - 1)); let odd = fn(n) => choose(n == 0, false, even(n - 1)); even(4)\n"
    with pytest.raises(ConstraintError) as err:
        Runtime().check(src)
    assert "undefined name `odd`" in err.value.message
    assert "sequential" in (err.value.hint or "")


def test_a_previous_definition_can_be_reused_under_the_same_name():
    # The right-hand side sees the earlier f, not itself. This is not recursion.
    out = Program().eval("let f = fn(x) => x + 1; let f = fn(x) => f(x) * 2; f(3)\n")
    assert out == 8


def test_undefined_name_is_a_constraint_error():
    with pytest.raises(ConstraintError) as err:
        Runtime().check("let x = nope + 1; x\n")
    assert "undefined name `nope`" in err.value.message


def test_let_definition_syntax_errors():
    for src in ["let f(x) = x; f\n", "let x = 1\n", "let x = ; x\n", "let = 1; 2\n"]:
        with pytest.raises(ParseError):
            parse(src)


def test_forbidden_words_cannot_be_record_fields_or_names():
    with pytest.raises(ConstraintError):
        Runtime().check("let r = {if: 1}; r\n")
    with pytest.raises(ConstraintError):
        Runtime().check("let while = 1; while\n")


def test_string_key_allows_forbidden_word_but_field_access_does_not():
    assert Program().eval('let r = {"if": 3}; r["if"]\n') == 3


def test_arrow_question_and_single_quote_have_targeted_errors():
    with pytest.raises(ConstraintError):
        Runtime().check("let f = fn(x) -> x; f\n")
    with pytest.raises(ParseError) as err:
        Runtime().check("let x = 'hi'; x\n")
    assert "double quotes" in (err.value.hint or "")


def test_no_imports_or_modules_in_single_file_language():
    with pytest.raises(ConstraintError) as err:
        Runtime().check("import foo; 1\n")
    assert "same file" in (err.value.hint or "")


def test_empty_program_and_trailing_semicolon_are_parse_errors():
    with pytest.raises(ParseError):
        parse("")
    with pytest.raises(ParseError) as err:
        parse("let x = 1; x;\n")
    assert "only a let binding" in err.value.message


def test_non_utf8_escape_and_unterminated_string():
    for src in ['let s = "\\q"; s\n', 'let s = "unterminated;\n']:
        with pytest.raises(ParseError):
            parse(src)


# ------------------------------------------------------------------ evaluation
def test_literals_operators_and_precedence(prog):
    assert prog.eval("1 + 2 * 3\n") == 7
    assert prog.eval("(1 + 2) * 3\n") == 9
    assert prog.eval("10 - 3 - 2\n") == 5
    assert prog.eval("7 / 2\n") == 3.5
    assert prog.eval("7 // 2\n") == 3
    assert prog.eval("7 % 4\n") == 3
    assert prog.eval("-3 + 5\n") == 2
    assert prog.eval("1 < 2 & 3 >= 3\n") is True
    assert prog.eval("true & false | true\n") is True
    assert prog.eval("1_000 + 2\n") == 1002
    assert prog.eval("2.5e1\n") == 25.0


def test_division_and_remainder_by_zero_are_total(prog):
    assert prog.eval("8 / 0\n") == 0
    assert prog.eval("8.0 / 0\n") == 0.0
    assert prog.eval("8 // 0\n") == 0
    assert prog.eval("8 % 0\n") == 0


def test_strings_lists_records_and_total_access(prog):
    assert prog.eval('"qu" + "en" + "lark"\n') == "quenlark"
    assert prog.eval("[1, 2] + [3]\n") == [1, 2, 3]
    assert prog.eval('len("héllo")\n') == 5  # Unicode code points, not UTF-8 bytes
    assert prog.eval('let s = "héllo"; s[1]\n') == "é"
    assert prog.eval('let s = "hé"; s[99]\n') is None
    assert prog.eval('let r = {name: "Ada", total: 3}; r.name\n') == "Ada"
    assert prog.eval("let r = {a: 1}; r.missing\n") is None
    assert prog.eval("let xs = [10]; xs[5]\n") is None
    assert prog.eval("let xs = [10]; xs[-1]\n") is None
    assert prog.eval("let x = 3; x.field\n") is None


def test_unicode_escapes_and_chars(prog):
    assert prog.eval('"\\u00e9\\U0001f600"\n') == "é😀"
    assert prog.eval('chars("aé😀")\n') == ["a", "é", "😀"]
    assert prog.eval('ord("é")\n') == 233
    assert prog.eval("chr(0x1F600)\n") == "😀"


def test_comparison_and_equality_are_type_safe(prog):
    assert prog.eval("1 == 1.0\n") is True
    assert prog.eval("1 == true\n") is False
    assert prog.eval("[1, {a: 2}] == [1, {a: 2}]\n") is True
    assert prog.eval("null == null\n") is True
    assert prog.eval("true == 1\n") is False


def test_ordering_mixed_types_is_a_runtime_error(prog):
    with pytest.raises(RuntimeErrorQL):
        prog.eval('1 < "2"\n')


def test_every_operator_evaluates_both_operands(prog):
    prog.run('let main = fn(args) => print(true | print("right"));\nmain\n')
    assert prog.out.getvalue() == "right\ntrue\n"
    prog.run('let main = fn(args) => print(choose(true, print("yes"), print("no")));\nmain\n')
    assert prog.out.getvalue() == "yes\nno\nnull\n"
    prog.run('let main = fn(args) => print(false & print("right"));\nmain\n')
    assert prog.out.getvalue() == "right\nfalse\n"


def test_choose_is_a_total_value_selector(prog):
    src = """
let grade = fn(n) =>
  choose(n >= 90, "A",
    choose(n >= 80, "B",
      choose(n >= 70, "C", "F")));
let grades = map([95, 83, 71, 12], grade);
let _ = print(join(grades, ","));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue() == "A,B,C,F\n"


def test_choose_accepts_any_truthy_mask(prog):
    assert prog.eval("choose(0, 1, 2)\n") == 2
    assert prog.eval("choose([], 1, 2)\n") == 2
    assert prog.eval('choose("x", 1, 2)\n') == 1


def test_closures_capture_values_and_shadowing(prog):
    src = """
let make_adder = fn(n) => fn(x) => x + n;
let add3 = make_adder(3);
let x = 10;
let shadow = let x = 2; fn(y) => x + y;
let _ = print(add3(4));
let _ = print(shadow(5));
let _ = print(x);
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue() == "7\n7\n10\n"


def test_closure_cannot_see_its_own_binding_even_if_check_is_bypassed(prog):
    # The resolver rejects this; the snapshot capture is the second line of defence.
    tree = parse("let f = fn(n) => f(n - 1); f(3)\n")
    rt = Runtime(stdin=io.BytesIO(b""), stdout=io.StringIO(), stderr=io.StringIO(), terminal=Terminal())
    with pytest.raises(RuntimeErrorQL):
        rt.eval(tree, rt.globals)


def test_higher_order_combinators(prog):
    src = """
let xs = [1, 2, 3, 4, 5];
let double = fn(x) => x * 2;
let _ = print(map(xs, double));
let _ = print(filter(xs, fn(x) => x % 2 == 1));
let _ = print(fold(xs, 0, fn(acc, x) => acc + x));
let _ = print(foldi(["a", "b"], "", fn(acc, x, i) => acc + to_string(i) + x));
let _ = print(fold_range(1, 5, [], fn(acc, i) => push(acc, i * i)));
let _ = print(iterate(4, 1, fn(acc, i) => acc * (i + 1)));
let _ = print(flat_map([1, 2], fn(x) => [x, x * 10]));
let _ = print(any(xs, fn(x) => x > 4));
let _ = print(all(xs, fn(x) => x > 0));
let _ = print(find(xs, fn(x) => x > 3));
let _ = print(find_index(xs, fn(x) => x == 4));
let _ = print(chunks(xs, 2));
let _ = print(zip([1, 2], ["a", "b"]));
let _ = print(enumerate(["a", "b"]));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == [
        "[2, 4, 6, 8, 10]",
        "[1, 3, 5]",
        "15",
        "0a1b",
        "[1, 4, 9, 16]",
        "24",
        "[1, 10, 2, 20]",
        "true",
        "true",
        "4",
        "3",
        "[[1, 2], [3, 4], [5]]",
        "[[1, \"a\"], [2, \"b\"]]",
        "[[0, \"a\"], [1, \"b\"]]",
    ]


def test_sort_take_drop_reverse(prog):
    assert prog.eval("sort([3, 1, 2], fn(a, b) => a < b)\n") == [1, 2, 3]
    assert prog.eval("sort([3, 1, 2], fn(a, b) => a > b)\n") == [3, 2, 1]
    assert prog.eval("reverse([1, 2, 3])\n") == [3, 2, 1]
    assert prog.eval("take([1, 2, 3], 2)\n") == [1, 2]
    assert prog.eval("drop([1, 2, 3], 2)\n") == [3]
    assert prog.eval("slice([0, 1, 2, 3], -4, 99)\n") == [0, 1, 2, 3]
    assert prog.eval("slice([0, 1, 2, 3], 3, 1)\n") == []


def test_array_helpers_are_persistent(prog):
    src = """
let xs = [1, 2, 3];
let ys = with(xs, 1, 9);
let zs = push(xs, 4);
let _ = print(xs);
let _ = print(ys);
let _ = print(zs);
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == ["[1, 2, 3]", "[1, 9, 3]", "[1, 2, 3, 4]"]


def test_record_helpers(prog):
    src = """
let r = {a: 1, b: 2};
let s = put(r, "c", 3);
let t = delete(s, "a");
let _ = print(keys(t));
let _ = print(values(t));
let _ = print(has(t, "b"));
let _ = print(merge(r, {b: 9}));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == ["[\"b\", \"c\"]", "[2, 3]", "true", "{a: 1, b: 9}"]


def test_drive_stops_on_err_and_returns_final_state(prog):
    src = """
let step = fn(state) =>
  choose(state.n >= 5, err(state), ok({n: state.n + 1, total: state.total + state.n}));
let final = drive({n: 0, total: 0}, step);
let _ = print(final.total);
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue() == "10\n"


def test_drive_validates_step_result_and_limit(prog):
    with pytest.raises(RuntimeErrorQL) as err:
        prog.eval("drive(0, fn(s) => s + 1)\n")
    assert "ok(next_state)" in (err.value.hint or "")
    with pytest.raises(RuntimeErrorQL) as err:
        prog.eval("drive(0, fn(s) => ok(s + 1), 5)\n")
    assert "did not stop" in err.value.message


def test_drive_does_not_reject_loops_in_host_but_caps_runaway_steps(prog):
    # A never-ending driver is a runtime error, not a hang.
    with pytest.raises(RuntimeErrorQL):
        prog.eval("drive(0, fn(s) => ok(s + 1), 0)\n")


def test_results_bind_map_helpers(prog):
    src = """
let safe_div = fn(a, b) => choose(b == 0, err("divide by zero"), ok(a // b));
let plus1 = fn(x) => ok(x + 1);
let _ = print(safe_div(9, 3));
let _ = print(safe_div(9, 0));
let _ = print(is_ok(safe_div(9, 3)));
let _ = print(is_err(safe_div(9, 0)));
let _ = print(value(safe_div(9, 3)));
let _ = print(error(safe_div(9, 0)));
let _ = print(unwrap_or(safe_div(9, 0), -1));
let _ = print(bind(safe_div(8, 2), plus1));
let _ = print(bind(safe_div(8, 0), plus1));
let _ = print(map_result(safe_div(8, 2), fn(x) => x * 10));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == [
        "ok(3)", "err(\"divide by zero\")", "true", "true", "3", "divide by zero",
        "-1", "ok(5)", "err(\"divide by zero\")", "ok(40)",
    ]


def test_err_is_falsey_and_ok_is_truthy(prog):
    assert prog.eval("choose(err(\"x\"), 1, 2)\n") == 2
    assert prog.eval("choose(ok(0), 1, 2)\n") == 1


def test_number_and_string_builtins(prog):
    src = """
let _ = print(abs(-3));
let _ = print(min(2, 5));
let _ = print(max(2.5, 2));
let _ = print(floor(2.9));
let _ = print(ceil(2.1));
let _ = print(round(2.5));
let _ = print(sqrt(9));
let _ = print(pow(2, 10));
let _ = print(int(2.9));
let _ = print(float(2));
let _ = print(clamp(12, 0, 10));
let _ = print(format_fixed(3.14159, 3));
let _ = print(format_sci(1234.5, 2));
let _ = print(parse_int("-42"));
let _ = print(parse_int("4x"));
let _ = print(parse_float("1.25"));
let _ = print(parse_float("nan"));
let _ = print(is_int(2));
let _ = print(is_float(2.0));
let _ = print(is_number(true));
let _ = print(is_nan(sqrt(-1)));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == [
        "3", "2", "2.5", "2", "3", "2", "3.0", "1024", "2", "2.0", "10",
        "3.142", "1.23e+03", "ok(-42)", "err(\"not a base-10 integer: 4x\")",
        "ok(1.25)", "err(\"not a finite decimal number: nan\")",
        "true", "true", "false", "true",
    ]


def test_string_builtins(prog):
    src = """
let _ = print(split("a,b,,c", ","));
let _ = print(split("abc", ""));
let _ = print(split_whitespace("  one\\ttwo\\nthree "));
let _ = print(lines("a\\nb\\r\\nc"));
let _ = print(trim("  hi  "));
let _ = print(starts_with("quenlark", "quen"));
let _ = print(ends_with("quenlark", "lark"));
let _ = print(contains("quenlark", "lark"));
let _ = print(contains([1, 2], 2));
let _ = print(replace("a-b-a", "a", "xy"));
let _ = print(upper("héllo"));
let _ = print(lower("HÉLLO"));
let _ = print(substr("héllo", 1, 3));
let _ = print(find_str("héllo", "l"));
let _ = print(repeat_str("ab", 3));
let _ = print(pad_left("7", 3, "0"));
let _ = print(pad_right("hi", 4, "."));
let _ = print(is_digit("7"));
let _ = print(is_alpha("é"));
let _ = print(is_alnum("é"));
let _ = print(is_space("\\t"));
let _ = print(is_upper("É"));
let _ = print(is_lower("é"));
let _ = print(join(["a", "b"], "::"));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == [
        "[\"a\", \"b\", \"\", \"c\"]",
        "[\"a\", \"b\", \"c\"]",
        "[\"one\", \"two\", \"three\"]",
        "[\"a\", \"b\", \"c\"]",
        "hi", "true", "true", "true", "true", "xy-b-xy", "HÉLLO", "héllo", "éll",
        "2", "ababab", "007", "hi..", "true", "true", "true", "true", "true", "true",
        "a::b",
    ]


def test_bytes_and_unicode_roundtrip(prog):
    src = """
let bs = bytes_of_text("hé😀");
let _ = print(bs);
let _ = print(text_of_bytes(bs));
let _ = print(text_of_bytes([255]));
let _ = print(hex_encode([0, 15, 255]));
let _ = print(hex_decode("00fF"));
let _ = print(hex_decode("0"));
let _ = print(crc32(bytes_of_text("123456789")));
"""
    prog.run(src + "\nlet main = fn(args) => null;\nmain\n")
    assert prog.out.getvalue().splitlines() == [
        "[104, 195, 169, 240, 159, 152, 128]",
        "ok(\"hé😀\")",
        "err(\"invalid UTF-8 at byte 0\")",
        "000fff", "ok([0, 255])", "err(\"invalid hexadecimal text\")", "3421780262",
    ]


def test_bit_and_binary_helpers(prog):
    assert prog.eval("bxor(5, 3)\n") == 6
    assert prog.eval("band(6, 3)\n") == 2
    assert prog.eval("bor(4, 1)\n") == 5
    assert prog.eval("bshl(1, 8)\n") == 256
    assert prog.eval("bshr(256, 4)\n") == 16
    assert prog.eval("int_to_bytes(66051, 4)\n") == [0, 1, 2, 3]
    assert prog.eval("bytes_to_int([0, 1, 2, 3])\n") == 66051
    assert prog.eval("bytes_to_int([])\n") == 0
    with pytest.raises(RuntimeErrorQL):
        prog.eval("bshl(1, -1)\n")
    with pytest.raises(RuntimeErrorQL):
        prog.eval("int_to_bytes(256, 1)\n")


def test_type_errors_are_runtime_errors_with_positions(prog):
    for src in ["1 + \"a\"\n", "len(3)\n", "map(\"abc\", fn(x) => x)\n", "1(2)\n"]:
        with pytest.raises(RuntimeErrorQL) as err:
            prog.eval(src)
        assert err.value.pos is not None
    with pytest.raises(RuntimeErrorQL) as err:
        prog.eval("(fn(x) => x)(1, 2)\n")
    assert err.value.pos is not None


def test_wrong_arity_for_user_function(prog):
    with pytest.raises(RuntimeErrorQL) as err:
        prog.eval("(fn(x, y) => x + y)(1)\n")
    assert "expects 2 argument" in err.value.message


def test_wrong_arity_for_builtin(prog):
    with pytest.raises(RuntimeErrorQL) as err:
        prog.eval("choose(1, 2)\n")
    assert "choose" in err.value.message and "3" in err.value.message


def test_main_receives_argument_list_and_program_must_end_in_function(prog):
    prog.run('let main = fn(args) => print(join(args, "|") + ":" + to_string(len(args)));\nmain\n', ["one", "two"])
    assert prog.out.getvalue() == "one|two:2\n"
    with pytest.raises(RuntimeErrorQL) as err:
        Runtime(stdin=io.BytesIO(b""), stdout=io.StringIO(), stderr=io.StringIO(), terminal=Terminal()).run("1 + 2\n")
    assert "program must evaluate to a function" in err.value.message


def test_finish_requests_exit_code(prog):
    from quenlark.errors import ExitRequest

    with pytest.raises(ExitRequest) as exc:
        prog.run('let main = fn(args) => finish(7);\nmain\n')
    assert exc.value.code == 7


def test_stdin_reading_returns_text_and_bytes():
    rt = Runtime(stdin=io.BytesIO("héllo\n".encode()), stdout=io.StringIO(), stderr=io.StringIO(), terminal=Terminal())
    assert rt.evaluate("read_text()\n") == Ok("héllo\n")
    rt = Runtime(stdin=io.BytesIO(b"\xff"), stdout=io.StringIO(), stderr=io.StringIO(), terminal=Terminal())
    result = rt.evaluate("read_text()\n")
    assert isinstance(result, Err) and "invalid UTF-8" in result.error


def test_print_display_forms(prog):
    src = 'let _ = print([1, "a", true, null, ok(2), err("x"), {k: "v"}]);\nlet main = fn(args) => null;\nmain\n'
    prog.run(src)
    assert prog.out.getvalue() == "[1, \"a\", true, null, ok(2), err(\"x\"), {k: \"v\"}]\n"
    assert display("plain") == "plain"


def test_display_width_handles_wide_and_combining_characters(prog):
    assert prog.eval('display_width("abc")\n') == 3
    assert prog.eval('display_width("é")\n') == 1
    assert prog.eval('display_width("😀")\n') == 2
    assert prog.eval('display_width("e\\u0301")\n') == 1
    with pytest.raises(RuntimeErrorQL):
        prog.eval("display_width(3)\n")


def test_regex_count_and_replace_all(prog):
    assert prog.eval('unwrap_or(regex_count("agggtaaa|tttaccct agggtaaa", "agggtaaa|tttaccct"), -1)\n') == 2
    assert prog.eval('unwrap_or(regex_count("aaaa", "aa"), -1)\n') == 2
    assert prog.eval('unwrap_or(regex_count("abc123def45", "[0-9]+"), -1)\n') == 2
    assert prog.eval('unwrap_or(regex_replace_all(">ONE x\\nACGT\\n>TWO y\\nTTTT\\n", ">.*\\n|\\n", ""), "?")\n') == "ACGTTTTT"
    assert prog.eval('unwrap_or(regex_replace_all("a\tb", "a", "<A>"), "?") + unwrap_or(regex_replace_all("x y", " ", "-"), "?")\n') == "<A>\tb-x-y"
    assert prog.eval('or_else(regex_count("x", "("), fn(reason) => choose(starts_with(reason, "invalid regular expression"), "error", "other"))\n') == "error"
    assert prog.eval('or_else(regex_replace_all("x", "[", "y"), fn(reason) => "bad")\n') == "bad"
    with pytest.raises(RuntimeErrorQL) as excinfo:
        prog.eval("regex_count(1, \"a\")\n")
    assert "expects two strings" in str(excinfo.value)


def test_or_else_and_bind_select_effects_lazily(prog):
    src = """
let read_or = fn(flag) =>
  bind(
    choose(flag, ok("first"), err("missing")),
    fn(text) => ok("file:" + text));
let load = fn(flag) => or_else(read_or(flag), fn(reason) => ok("fallback:" + reason));
let _ = print(unwrap_or(load(true), "?"));
let _ = print(unwrap_or(load(false), "?"));
let _ = print(unwrap_or(or_else(ok(7), fn(reason) => finish(9)), -1));
let main = fn(args) => null;
main
"""
    prog.run(src)
    assert prog.out.getvalue() == "file:first\nfallback:missing\n7\n"
    with pytest.raises(RuntimeErrorQL):
        prog.eval("or_else(1, fn(x) => ok(x))\n")
