"""Tests for the Quenlark build tool subproject (qnlk-build)."""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

from conftest import ROOT

BUILD_DIR = ROOT / "subprojects" / "build"
LAUNCHER = BUILD_DIR / "qnlk-build"
SOURCE = BUILD_DIR / "src" / "build.qnlk"
COMPILER = ROOT / "subprojects" / "compiler" / "qnlk-compile"
QNLK = ROOT / "qnlk"


def builder(*args, cwd=None, timeout=60):
    return subprocess.run([str(LAUNCHER), *map(str, args)], cwd=cwd or ROOT, capture_output=True, text=True, timeout=timeout)


def make_project(tmp_path: Path, out: str = "out/nested", compiler: str | None = None) -> Path:
    project = tmp_path / "proj"
    (project / "src").mkdir(parents=True)
    (project / "src" / "hello.qnlk").write_text('let main = fn(args) => print("hi from builder");\nmain\n', encoding="utf-8")
    (project / "src" / "other.qnlk").write_text('let main = fn(args) => print("other");\nmain\n', encoding="utf-8")
    manifest = project / "quenlark.qbuild"
    manifest.write_text(
        "# demo manifest\n\n"
        "project demo\n"
        f"compiler {compiler if compiler is not None else COMPILER}\n"
        f"out {out}\n"
        "target hello src/hello.qnlk\n"
        "target other src/other.qnlk\n"
        "target bundle src/hello.qnlk needs hello,other\n",
        encoding="utf-8",
    )
    return manifest


def test_launcher_source_and_readme():
    assert LAUNCHER.exists() and os.access(LAUNCHER, os.X_OK)
    readme = (BUILD_DIR / "README.md").read_text(encoding="utf-8")
    for needle in ("quenlark.qbuild", "--list", "--manifest", "--compiler", "NEEDS", "Built NAME -> OUTPUT"):
        assert needle in readme, needle
    assert "manifest" in SOURCE.read_text(encoding="utf-8")


def test_help_and_usage_errors(tmp_path):
    result = builder("--help")
    assert result.returncode == 0 and "usage: qnlk-build" in result.stdout
    result = builder("--manifest")
    assert result.returncode == 1 and "missing argument after --manifest" in result.stderr
    result = builder("--compiler")
    assert result.returncode == 1 and "missing argument after --compiler" in result.stderr
    result = builder("--bogus")
    assert result.returncode == 1 and "unknown option: --bogus" in result.stderr
    result = builder("--manifest", tmp_path / "missing.qbuild")
    assert result.returncode == 1 and "qnlk-build:" in result.stderr and "Traceback" not in result.stderr


def test_root_manifest_lists_targets():
    result = builder("--list")
    assert result.returncode == 0, result.stderr
    names = result.stdout.splitlines()
    assert names == ["hello", "fizzbuzz", "word_count", "receipt", "bundle"]
    manifest = (ROOT / "quenlark.qbuild").read_text(encoding="utf-8")
    assert "project " in manifest and "target hello examples/hello.qnlk" in manifest


def test_build_all_creates_nested_output_dirs_and_runs_compiler(tmp_path):
    manifest = make_project(tmp_path)
    result = builder("--manifest", manifest)
    assert result.returncode == 0, result.stderr
    out = tmp_path / "proj" / "out" / "nested"
    for name in ("hello", "other", "bundle"):
        target = out / (name + ".qnlk")
        assert target.exists(), name
        run = subprocess.run([str(QNLK), "run", str(target)], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0, run.stderr
        assert run.stdout == ("hi from builder\n" if name != "other" else "other\n")
    assert result.stdout.splitlines() == [
        f"Built hello -> {out / 'hello.qnlk'}",
        f"Built other -> {out / 'other.qnlk'}",
        f"Built bundle -> {out / 'bundle.qnlk'}",
    ]
    listed = builder("--manifest", manifest, "--list")
    assert listed.returncode == 0
    assert listed.stdout.splitlines() == ["hello", "other", "bundle"]


def test_named_target_builds_dependencies_and_skips_other_targets(tmp_path):
    manifest = make_project(tmp_path)
    result = builder("--manifest", manifest, "other")
    assert result.returncode == 0, result.stderr
    out = tmp_path / "proj" / "out" / "nested"
    assert (out / "other.qnlk").exists()
    assert not (out / "hello.qnlk").exists()
    assert result.stdout.strip() == f"Built other -> {out / 'other.qnlk'}"
    result = builder("--manifest", manifest, "bundle")
    assert result.returncode == 0, result.stderr
    assert [line.split()[1] for line in result.stdout.splitlines()] == ["hello", "other", "bundle"]


def test_compiler_override_and_compiler_failure(tmp_path):
    manifest = make_project(tmp_path, compiler="/nonexistent/compiler-that-is-not-there")
    listed = builder("--manifest", manifest, "--list")
    assert listed.returncode == 0 and "hello" in listed.stdout  # --list never runs the compiler
    failed = builder("--manifest", manifest)
    assert failed.returncode == 1
    assert "compiler failed for target `hello`" in failed.stderr
    out = tmp_path / "proj" / "out" / "nested"
    assert not (out / "hello.qnlk").exists() and not (out / "other.qnlk").exists()
    overridden = builder("--manifest", manifest, "--compiler", COMPILER, "hello")
    assert overridden.returncode == 0, overridden.stderr
    assert (out / "hello.qnlk").exists() and not (out / "other.qnlk").exists()


def test_stops_at_first_failing_target(tmp_path):
    manifest = make_project(tmp_path, compiler="/bin/false")
    result = builder("--manifest", manifest)
    assert result.returncode == 1
    assert "compiler failed for target `hello`" in result.stderr
    out = tmp_path / "proj" / "out" / "nested"
    assert not (out / "hello.qnlk").exists() and not (out / "other.qnlk").exists()
    assert "Built" not in result.stdout


def test_manifest_parse_and_validation_errors(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    (proj / "a.qnlk").write_text("1\n", encoding="utf-8")

    def run_manifest(text, *args):
        manifest = proj / "m.qbuild"
        manifest.write_text(text, encoding="utf-8")
        return builder("--manifest", manifest, *args)

    cases = [
        ("out dist\ntarget a a.qnlk\n", "missing a `project NAME` directive"),
        ("project p\nout dist\n", "manifest defines no targets"),
        ("project p\ntarget a a.qnlk\ntarget a a.qnlk\n", "duplicate target `a`"),
        ("project p\nfrobnicate x\n", "unknown directive `frobnicate`"),
        ("project p\ntarget a a.qnlk EXTRA\n", "target syntax is"),
        ("project p\ntarget bad/name a.qnlk\n", "invalid target name"),
        ("project p\ntarget a a.qnlk NEEDS b\ntarget b a.qnlk\n", "not defined earlier"),
        ("project p\ntarget a a.qnlk NEEDS missing\n", "not defined earlier"),
        ("project p\ntarget a\n", "target needs NAME and SOURCE"),
        ("project p extra\n", "project needs exactly one NAME"),
        ("project p\ncompiler\n", "compiler needs exactly one PATH"),
        ("project p\nout a b\n", "out needs exactly one DIR"),
    ]
    for text, expected in cases:
        result = run_manifest(text)
        assert result.returncode == 1, (text, result.stdout, result.stderr)
        assert expected in result.stderr, (text, result.stderr)
        assert "Traceback" not in result.stderr, text
    result = run_manifest("project p\ntarget a a.qnlk\n", "ghost")
    assert result.returncode == 1 and "unknown target: ghost" in result.stderr


def test_manifest_comments_and_absolute_paths(tmp_path):
    out_abs = tmp_path / "abs-out"
    proj = tmp_path / "proj2"
    proj.mkdir()
    (proj / "hello.qnlk").write_text('let main = fn(args) => print("abs");\nmain\n', encoding="utf-8")
    manifest = proj / "quenlark.qbuild"
    manifest.write_text(
        f"project abs # trailing comment\ncompiler {COMPILER}\nout {out_abs}\ntarget hello {proj / 'hello.qnlk'} # source is absolute\n",
        encoding="utf-8",
    )
    result = builder("--manifest", manifest)
    assert result.returncode == 0, result.stderr
    assert (out_abs / "hello.qnlk").exists()


def test_source_passes_static_checker(qnlk):
    result = qnlk("check", SOURCE)
    assert result.returncode == 0, result.stderr.decode()
