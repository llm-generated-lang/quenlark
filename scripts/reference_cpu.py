#!/usr/bin/env python3
"""Independent CPython reference implementations for the ten benchmark tasks.

These are straightforward CPython ports of the official algorithms, used only
by scripts/compare_reference.py to check correctness and provide a practical
timing comparison against the Quenlark reference interpreter. They are not
written in Quenlark and do not need to satisfy its constraints.
"""
from __future__ import annotations

import math
import re
import sys
from collections import Counter


def spectral_norm(n: int) -> str:
    def a(i, j):
        s = i + j
        return 1.0 / (s * (s + 1) / 2.0 + i + 1.0)

    def mul(v, transpose=False):
        return [sum((a(j, i) if transpose else a(i, j)) * v[j] for j in range(n)) for i in range(n)]

    def at_a(v):
        return mul(mul(v, True))

    u = [1.0] * n
    v = [1.0] * n
    for _ in range(10):
        v = at_a(u)
        u = at_a(v)
    dot = lambda x, y: sum(p * q for p, q in zip(x, y))
    return f"{math.sqrt(dot(v, u) / dot(u, u)):.9f}\n"


def n_body(steps: int) -> str:
    pi = 3.141592653589793
    solar_mass = 4.0 * pi * pi
    dpy = 365.24
    bodies = [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, solar_mass],
        [4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
         1.66007664274403694e-03 * dpy, 7.69901118419740425e-03 * dpy, -6.90460016972063023e-05 * dpy,
         9.54791938424326609e-04 * solar_mass],
        [8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
         -2.76742510726862411e-03 * dpy, 4.99852801234917238e-03 * dpy, 2.30417297573763929e-05 * dpy,
         2.85885980666130812e-04 * solar_mass],
        [1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
         2.96460137564761618e-03 * dpy, 2.37847173959480950e-03 * dpy, -2.96589568540237556e-05 * dpy,
         4.36624404335156298e-05 * solar_mass],
        [1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
         2.68067772490389322e-03 * dpy, 1.62824170038242295e-03 * dpy, -9.51592254519715870e-05 * dpy,
         5.15138902046611451e-05 * solar_mass],
    ]
    px = sum(b[6] * b[3] for b in bodies)
    py = sum(b[6] * b[4] for b in bodies)
    pz = sum(b[6] * b[5] for b in bodies)
    bodies[0][3] = -px / solar_mass
    bodies[0][4] = -py / solar_mass
    bodies[0][5] = -pz / solar_mass

    def energy():
        e = sum(0.5 * b[6] * (b[3] * b[3] + b[4] * b[4] + b[5] * b[5]) for b in bodies)
        for i in range(5):
            bi = bodies[i]
            for j in range(i + 1, 5):
                bj = bodies[j]
                dx = bi[0] - bj[0]
                dy = bi[1] - bj[1]
                dz = bi[2] - bj[2]
                e -= bi[6] * bj[6] / math.sqrt(dx * dx + dy * dy + dz * dz)
        return e

    before = energy()
    dt = 0.01
    for _ in range(steps):
        for i in range(5):
            bi = bodies[i]
            for j in range(i + 1, 5):
                bj = bodies[j]
                dx = bi[0] - bj[0]
                dy = bi[1] - bj[1]
                dz = bi[2] - bj[2]
                d2 = dx * dx + dy * dy + dz * dz
                mag = dt / (d2 * math.sqrt(d2))
                bi[3] -= dx * bj[6] * mag
                bi[4] -= dy * bj[6] * mag
                bi[5] -= dz * bj[6] * mag
                bj[3] += dx * bi[6] * mag
                bj[4] += dy * bi[6] * mag
                bj[5] += dz * bi[6] * mag
        for b in bodies:
            b[0] += dt * b[3]
            b[1] += dt * b[4]
            b[2] += dt * b[5]
    return f"{before:.9f}\n{energy():.9f}\n"


def fannkuch(n: int) -> str:
    perm1 = list(range(n))
    count = [0] * n
    r = n
    max_flips = 0
    checksum = 0
    perm_count = 0
    while True:
        while r != 1:
            count[r - 1] = r
            r -= 1
        perm = perm1[:]
        flips = 0
        k = perm[0]
        while k != 0:
            perm[:k + 1] = reversed(perm[:k + 1])
            flips += 1
            k = perm[0]
        max_flips = max(max_flips, flips)
        checksum += flips if perm_count % 2 == 0 else -flips
        while True:
            if r == n:
                return f"{checksum}\nPfannkuchen({n}) = {max_flips}\n"
            p0 = perm1[0]
            perm1[:r] = perm1[1:r + 1]
            perm1[r] = p0
            count[r] -= 1
            if count[r] > 0:
                break
            r += 1
        perm_count += 1


def fasta(n: int) -> str:
    im, ia, ic = 139968, 3877, 29573
    alu = ("GGCCGGGCGCGGTGGCTCACGCCTGTAATCCCAGCACTTTGGGAGGCCGAGGCGGGCGGATCACCTGAGGTCAGGAGTTCGAGACCAGCCTGGCCAACATGGTGAAACCCCGTCTCTACTAAAAATACAAAAATTAGCCGGGCGTGGTGGCGCGCGCCTGTAATCCCAGCTACTCGGGAGGCTGAGGCAGGAGAATCGCTTGAACCCGGGAGGCGGAGGTTGCAGTGAGCCGAGATCGCGCCACTGCACTCCAGCCTGGGCGACAGAGCGAGACTCCGTCTCAAAAA")
    iub = "acgtBDHKMNRSVWY"
    iub_p = [0.27, 0.12, 0.12, 0.27] + [0.02] * 11
    hom = "acgt"
    hom_p = [0.3029549426680, 0.1979883004921, 0.1975473066391, 0.3015094502008]

    def wrap(seq):
        return "".join(seq[i:i + 60] + "\n" for i in range(0, len(seq), 60))

    def cumulative(ps):
        total, out = 0.0, []
        for p in ps:
            total += p
            out.append(total)
        return out

    def random_seq(seed, total, table, probs):
        limits = cumulative(probs)
        out = []
        for _ in range(total):
            seed = (seed * ia + ic) % im
            r = seed / im
            i = 0
            while r >= limits[i]:
                i += 1
            out.append(table[i])
        return "".join(out), seed

    text = ">ONE Homo sapiens alu\n" + wrap((alu * (2 * n // len(alu) + 1))[:2 * n])
    seq2, seed = random_seq(42, 3 * n, iub, iub_p)
    text += ">TWO IUB ambiguity codes\n" + wrap(seq2)
    seq3, _ = random_seq(seed, 5 * n, hom, hom_p)
    text += ">THREE Homo sapiens frequency\n" + wrap(seq3)
    return text


def binary_trees(n: int) -> str:
    class Node:
        __slots__ = ("left", "right")

        def __init__(self, left=None, right=None):
            self.left = left
            self.right = right

    def make(depth):
        node = Node()
        for _ in range(depth):
            node = Node(node, node)
        return node

    def check(node):
        stack = [node]
        count = 0
        while stack:
            cur = stack.pop()
            count += 1
            if cur.left is not None:
                stack.append(cur.left)
                stack.append(cur.right)
        return count

    min_depth = 4
    max_depth = max(min_depth + 2, n)
    stretch = max_depth + 1
    lines = [f"stretch tree of depth {stretch}\t check: {check(make(stretch))}"]
    long_lived = make(max_depth)
    for depth in range(min_depth, max_depth + 1, 2):
        iterations = 1 << (max_depth - depth + min_depth)
        total = 0
        for _ in range(iterations):
            total += check(make(depth)) + check(make(depth))
        lines.append(f"{iterations}\t trees of depth {depth}\t check: {total}")
    lines.append(f"long lived tree of depth {max_depth}\t check: {check(long_lived)}")
    return "\n".join(lines) + "\n"


def k_nucleotide(text: str) -> str:
    lines = text.split("\n")
    in_three = taken = False
    parts = []
    for line in lines:
        clean = line[:-1] if line.endswith("\r") else line
        if clean.startswith(">"):
            if in_three:
                in_three, taken = False, True
            elif clean.startswith(">THREE") and not taken:
                in_three = True
        elif in_three:
            parts.append(clean.strip().upper())
    seq = "".join(parts)

    def block(k):
        counts = Counter(seq[i:i + k] for i in range(max(0, len(seq) - k + 1)))
        items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        total = sum(counts.values())
        return "".join(f"{key} {100.0 * count / max(1, total):.3f}\n" for key, count in items)

    queries = ["GGT", "GGTA", "GGTATT", "GGTATTTTAATT", "GGTATTTTAATTTATAGT"]
    counts = "".join(f"{sum(1 for i in range(max(0, len(seq) - len(q) + 1)) if seq[i:i + len(q)] == q)}\t{q}\n" for q in queries)
    return block(1) + "\n" + block(2) + "\n" + counts


def mandelbrot(n: int) -> bytes:
    out = bytearray(f"P4\n{n} {n}\n".encode())
    to_char = [bytes([i]) for i in range(256)]
    for y in range(n):
        ci = 2.0 * y / n - 1.0
        bit_num = 7
        byte_acc = 0
        for x in range(n):
            cr = 2.0 * x / n - 1.5
            zr = zi = tr = ti = 0.0
            for _ in range(50):
                zi = 2.0 * zr * zi + ci
                zr = tr - ti + cr
                tr = zr * zr
                ti = zi * zi
                if tr + ti > 4.0:
                    break
            if tr + ti <= 4.0:
                byte_acc |= 1 << bit_num
            bit_num -= 1
            if bit_num < 0:
                out += to_char[byte_acc]
                byte_acc = 0
                bit_num = 7
        if bit_num != 7:
            out += to_char[byte_acc]
    return bytes(out)


def pidigits(n: int) -> str:
    q, r, t, k, m, x = 1, 0, 1, 1, 3, 3
    digits = []
    while len(digits) < n:
        if 4 * q + r - t < m * t:
            digits.append(str(m))
            q, r, t, k, m, x = 10 * q, 10 * (r - m * t), t, k, (10 * (3 * q + r)) // t - 10 * m, x
        else:
            q, r, t, k, m, x = q * k, (2 * q + r) * x, t * x, k + 1, (q * (7 * k + 2) + r * x) // (t * x), x + 2
    digits = "".join(digits[:n])
    lines = []
    for i in range(0, len(digits), 10):
        lines.append(digits[i:i + 10].ljust(10) + "\t:" + str(min(i + 10, len(digits))))
    return "\n".join(lines) + "\n"


VARIANTS = [
    "agggtaaa|tttaccct",
    "[cgt]gggtaaa|tttaccc[acg]",
    "a[act]ggtaaa|tttacc[agt]t",
    "ag[act]gtaaa|tttac[agt]ct",
    "agg[act]taaa|ttta[agt]cct",
    "aggg[acg]aaa|ttt[cgt]ccct",
    "agggt[cgt]aa|tt[acg]accct",
    "agggta[cgt]a|t[acg]taccct",
    "agggtaa[cgt]|[acg]ttaccct",
]
SUBSTITUTIONS = [
    ("tHa[Nt]", "<4>"),
    ("aND|caN|Ha[DS]|WaS", "<3>"),
    ("a[NSt]|BY", "<2>"),
    ("<[^>]*>", "|"),
    (r"\|[^|][^|]*\|", "-"),
]


def regex_redux(text: str) -> str:
    stripped = re.sub(r">.*\n|\n", "", text)
    lines = [f"{pat} {len(re.findall(pat, stripped))}" for pat in VARIANTS]
    sub = stripped
    for pattern, replacement in SUBSTITUTIONS:
        sub = re.sub(pattern, replacement, sub)
    return "\n".join(lines) + f"\n\n{len(text)}\n{len(stripped)}\n{len(sub)}\n"


def reverse_complement(text: str) -> str:
    src = "ABCDGHKMNRSTUVWY"
    dst = "TVGHCDMKNYSAABWR"
    table = str.maketrans(src + src.lower(), dst + dst)

    def comp(seq):
        return seq.upper().translate(table)[::-1]

    records = []
    header = None
    parts = []
    for line in text.split("\n"):
        clean = line[:-1] if line.endswith("\r") else line
        if clean.startswith(">"):
            if header is not None:
                records.append((header, "".join(parts)))
            header, parts = clean, []
        elif header is not None:
            parts.append(clean)
    if header is not None:
        records.append((header, "".join(parts)))
    out = []
    for head, seq in records:
        out.append(head + "\n")
        c = comp(seq)
        if c:
            out.append("\n".join(c[i:i + 60] for i in range(0, len(c), 60)) + "\n")
    return "".join(out)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    task = argv[0]
    mode = argv[1] if len(argv) > 1 else "quick"
    quick = mode == "quick"
    text_tasks = {"k-nucleotide", "regex-redux", "reverse-complement"}
    stdin_text = sys.stdin.read() if task in text_tasks else None
    if task == "spectral-norm":
        out = spectral_norm(20 if quick else 5500)
    elif task == "n-body":
        out = n_body(1000 if quick else 50000000)
    elif task == "fannkuch-redux":
        out = fannkuch(7 if quick else 12)
    elif task == "fasta":
        out = fasta(1000 if quick else 25000000)
    elif task == "binary-trees":
        out = binary_trees(8 if quick else 21)
    elif task == "k-nucleotide":
        out = k_nucleotide(stdin_text)
    elif task == "mandelbrot":
        sys.stdout.buffer.write(mandelbrot(20 if quick else 16000))
        return 0
    elif task == "pidigits":
        out = pidigits(25 if quick else 10000)
    elif task == "regex-redux":
        out = regex_redux(stdin_text)
    elif task == "reverse-complement":
        out = reverse_complement(stdin_text)
    else:
        raise SystemExit(f"unknown task: {task}")
    sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
