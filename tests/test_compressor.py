"""Tests for the Quenlark lossless compressor subproject (qnlk-pack)."""
from __future__ import annotations

import os
import struct
import subprocess
import zlib
from pathlib import Path

from conftest import ROOT

PACK_DIR = ROOT / "subprojects" / "compressor"
LAUNCHER = PACK_DIR / "qnlk-pack"
SOURCE = PACK_DIR / "src" / "compress.qnlk"


def pack(*args, stdin=None, timeout=60):
    return subprocess.run([str(LAUNCHER), *map(str, args)], input=stdin, capture_output=True, timeout=timeout)


def sample_bytes() -> bytes:
    return (b"aaaaabbbcccd aaaaabbbcccd\n\n\n" + b"x" * 300 + bytes(range(256)) + b"tail")


def compress_bytes(data: bytes) -> bytes:
    result = pack("compress", "-", stdin=data)
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout


def test_launcher_source_and_readme():
    assert LAUNCHER.exists() and os.access(LAUNCHER, os.X_OK)
    text = (PACK_DIR / "README.md").read_text(encoding="utf-8")
    assert "QZP1" in text and "CRC-32" in text and "LEB128" in text
    assert "QZP1" in SOURCE.read_text(encoding="utf-8")


def test_help_and_usage_errors():
    result = pack("--help")
    assert result.returncode == 0
    assert b"usage: qnlk-pack" in result.stdout
    result = pack()
    assert result.returncode == 1
    assert b"missing command" in result.stderr and b"Traceback" not in result.stderr
    result = pack("compress", "-o")
    assert result.returncode == 1 and b"missing argument after -o" in result.stderr


def test_roundtrip_file_to_file(tmp_path):
    source = tmp_path / "input.bin"
    packed = tmp_path / "input.qzp"
    restored = tmp_path / "restored.bin"
    data = sample_bytes()
    source.write_bytes(data)
    result = pack("compress", source, "-o", packed)
    assert result.returncode == 0, result.stderr.decode()
    assert packed.read_bytes().startswith(b"QZP1")
    assert len(packed.read_bytes()) < len(data)  # repeated runs compress
    result = pack("decompress", packed, "-o", restored)
    assert result.returncode == 0, result.stderr.decode()
    assert restored.read_bytes() == data


def test_roundtrip_stdin_stdout_pipes():
    data = sample_bytes() + b"\x00\xff" * 50
    packed = pack("compress", stdin=data)
    assert packed.returncode == 0, packed.stderr.decode()
    restored = pack("decompress", "-", stdin=packed.stdout)
    assert restored.returncode == 0, restored.stderr.decode()
    assert restored.stdout == data
    # "compress" with no input argument also means stdin.
    packed2 = pack("compress", stdin=data)
    assert packed2.stdout == packed.stdout


def test_empty_and_incompressible_inputs_roundtrip(tmp_path):
    for name, data in [("empty.bin", b""), ("allbytes.bin", bytes(range(256)) * 3), ("one.bin", b"Z"), ("two.bin", b"AA")]:
        source = tmp_path / name
        packed = tmp_path / (name + ".qzp")
        restored = tmp_path / (name + ".back")
        source.write_bytes(data)
        result = pack("compress", source, "-o", packed)
        assert result.returncode == 0, (name, result.stderr.decode())
        result = pack("decompress", packed, "-o", restored)
        assert result.returncode == 0, (name, result.stderr.decode())
        assert restored.read_bytes() == data, name


def test_default_output_names(tmp_path):
    source = tmp_path / "data.txt"
    source.write_bytes(b"line one\nline one\nline one\n")
    result = pack("compress", source)
    assert result.returncode == 0, result.stderr.decode()
    default_packed = tmp_path / "data.txt.qzp"
    assert default_packed.exists() and default_packed.read_bytes().startswith(b"QZP1")
    # A .qzp input loses the suffix for default output; the original exists, so guard applies.
    result = pack("decompress", default_packed)
    assert result.returncode == 1 and b"refusing to overwrite" in result.stderr
    result = pack("decompress", default_packed, "-f")
    assert result.returncode == 0, result.stderr.decode()
    assert source.read_bytes() == b"line one\nline one\nline one\n"
    # Without a .qzp suffix, decompress defaults to NAME.out.
    archive = tmp_path / "archive"
    archive.write_bytes(default_packed.read_bytes())
    result = pack("decompress", archive)
    assert result.returncode == 0, result.stderr.decode()
    assert (tmp_path / "archive.out").read_bytes() == source.read_bytes()


def test_refuses_overwrite_without_force_and_force_replaces(tmp_path):
    source = tmp_path / "src.bin"
    out = tmp_path / "out.qzp"
    source.write_bytes(b"A" * 100)
    out.write_bytes(b"do not replace")
    result = pack("compress", source, "-o", out)
    assert result.returncode == 1
    assert b"refusing to overwrite" in result.stderr
    assert out.read_bytes() == b"do not replace"
    result = pack("compress", source, "-o", out, "--force")
    assert result.returncode == 0, result.stderr.decode()
    assert out.read_bytes().startswith(b"QZP1")
    result = pack("decompress", out, "-o", source)  # exists
    assert result.returncode == 1 and b"refusing to overwrite" in result.stderr
    result = pack("decompress", out, "-o", source, "-f")
    assert result.returncode == 0
    assert source.read_bytes() == b"A" * 100


def test_cli_errors_are_clean(tmp_path):
    result = pack("compress", tmp_path / "missing.bin")
    assert result.returncode == 1
    assert b"qnlk-pack:" in result.stderr and b"Traceback" not in result.stderr
    result = pack("compress", EXAMPLES_BAD := tmp_path / "none")
    assert EXAMPLES_BAD.exists() is False and result.returncode == 1
    result = pack("compress", "a", "b")
    assert result.returncode == 1 and b"unexpected argument" in result.stderr


def test_every_damaged_encoding_is_reported_as_an_error_result(tmp_path):
    valid = compress_bytes(b"abc" * 20 + b"\n\n\n" + bytes(range(32)))
    assert valid[:4] == b"QZP1"
    assert len(valid) >= 12
    assert valid[-4:] == struct.pack(">I", zlib.crc32(b"abc" * 20 + b"\n\n\n" + bytes(range(32))) & 0xFFFFFFFF)

    def mutate(mutator):
        return bytearray(mutator(bytearray(valid)))

    cases = {
        "too-short": valid[:5],
        "empty": b"",
        "bad-magic": mutate(lambda b: b.__setitem__(slice(0, 4), b"QZP2") or b),
        "huge-declared-size": mutate(lambda b: b.__setitem__(slice(4, 8), b"\xff\xff\xff\xff") or b),
        "bad-tag": mutate(lambda b: b.__setitem__(8, 9) or b),
        "corrupt-crc": mutate(lambda b: b.__setitem__(-1, b[-1] ^ 0xFF) or b),
        "truncated-chunk": bytes(valid[:12] + valid[16:-4] + valid[-4:]),
        "trailing-bytes": bytes(valid[:-4] + b"\x00\x01\x02\x03" + valid[-4:]),
        "bad-varint": bytes(valid[:8] + b"\x00" + b"\x80" * 8 + valid[-4:]),
    }
    for name, payload in cases.items():
        result = pack("decompress", "-", stdin=bytes(payload))
        assert result.returncode == 1, (name, result.stdout, result.stderr)
        assert b"qnlk-pack:" in result.stderr, (name, result.stderr)
        assert b"Traceback" not in result.stderr, (name, result.stderr)
        assert result.stdout == b"", name


def test_reference_encoding_is_accepted_and_exact():
    """Confirm the documented byte layout with an independent encoder/decoder."""
    data = b"AAAABBBBBB\nC" * 4
    # One literal chunk followed by a run, constructed directly from the README.
    payload = bytes([0, 1, ord("A"), 1, 3, ord("A")]) + bytes([0, len(data) - 4]) + data[4:]
    blob = b"QZP1" + struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(data) & 0xFFFFFFFF)
    result = pack("decompress", "-", stdin=blob)
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == data


def test_source_passes_static_checker(qnlk):
    result = qnlk("check", SOURCE)
    assert result.returncode == 0, result.stderr.decode()
