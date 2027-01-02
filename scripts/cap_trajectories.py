"""Cap giant strings in saved trajectory files, the way the TB2 adapter now caps command output (_Capped).

A saved run whose command printed gigabytes holds that output as one JSON string; every step of the pipeline that
reads the run (json.loads of the whole file) then needs several times that much memory. This rewrites each string
line longer than 2*keep characters to its first and last `keep` characters around a marker. The original file is kept
next to it as <file>.full (a rename: no extra disk). Files must be the indent-1 JSON the runner writes (one string
value per line).

    python3 scripts/cap_trajectories.py [--keep N] FILE...
"""
import argparse
import json
import os
import re
import sys

LINE = re.compile(rb'^(\s*"[A-Za-z_]+": ")(.*)("(,?)\s*)$', re.S)
MARK = "\n[... {n} characters of output dropped by the environment ...]\n"


def cap_line(line: bytes, keep: int) -> bytes | None:
    m = LINE.match(line)
    if not m:
        return None
    a, b = m.start(2), m.end(2)  # the string body; slices of `line` are taken piecewise (no copy of the whole)
    size = b - a
    if size <= 2 * keep:
        return None

    def at(p: int) -> int:
        return line[a + p]

    def run(p: int) -> int:  # backslashes in a row ending at body position p (inclusive)
        k = 0
        while p - k >= 0 and at(p - k) == 0x5C:
            k += 1
        return k

    def boundary(p: int) -> int:
        """The first position >= p where a JSON escape token starts or plain text resumes (never inside \\x or
        \\uXXXX): an escaping backslash is one that ends an odd run of backslashes."""
        if p > 0 and run(p - 1) % 2:
            return p + (5 if at(p) == 0x75 else 1)
        for j in range(max(0, p - 5), p - 1):
            if at(j) == 0x5C and at(j + 1) == 0x75 and run(j) % 2 and j + 6 > p:
                return j + 6
        return p
    take = 6 * keep  # raw JSON is at most 6 bytes per character
    e = boundary(min(size // 2, take))
    s = boundary(max(size - take, e))  # the tail is read from raw bytes after the head's: the two ends never overlap
    if e <= 0 or s >= size:
        return None
    head = json.loads(b'"' + line[a:a + e] + b'"')[:keep]
    tail = json.loads(b'"' + line[a + s:b] + b'"')[-keep:]
    if len(head) < keep or len(tail) < keep:
        return None
    body = head + MARK.format(n=f"about {size - 2 * keep}") + tail
    return line[:a - 1] + json.dumps(body).encode() + line[b + 1:]


def cap_file(path: str, keep: int) -> int:
    if os.path.exists(path + ".full"):
        return 0  # capped before
    tmp, n = path + ".capping", 0
    with open(path, "rb") as f, open(tmp, "wb") as g:
        for line in f:
            new = cap_line(line, keep) if len(line) > 2 * keep else None
            if new is not None:
                n += 1
                line = new
            g.write(line)
    if not n:
        os.remove(tmp)
        return 0
    with open(tmp, encoding="utf-8") as g:
        json.load(g)  # the rewritten file must parse
    os.rename(path, path + ".full")
    os.rename(tmp, path)
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=int, default=2 << 20)
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()
    for i, p in enumerate(a.files):
        before = os.path.getsize(p)
        n = cap_file(p, a.keep)
        print(f"{i}: {before // 10**6} MB -> {os.path.getsize(p) // 10**6} MB, {n} strings capped", flush=True)


if __name__ == "__main__":
    sys.exit(main())
