"""I-80 check on the measurement itself: is the last step's gain an effect of judging again, or of answers that name several candidates?

In I-80 an unchanged run keeps its stored verdict and a rewritten answer is judged once. Here both answers of every run, the one handed in and
the rewritten one, are judged PASSES more times by the same judge, and asked whether they commit to one final answer. Nothing is chosen by this.

  python scripts/i80_rejudge.py BENCH HOST...      e.g. table:H0 table:DiffFork
"""
from __future__ import annotations

import collections
import hashlib
import json
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import i80_test as M

PASSES = 2
ONE = """Below is a response to a question that has exactly one answer. Does the response commit to exactly one final answer?
Reply with one word: ONE if it commits to a single final answer, SEVERAL if it names two or more alternatives as its final answer, NONE if it
gives no final answer or says that the answer cannot be determined.

[response]: {response}"""


def verdicts(ad, client, task, text, i):
    env = ad.BCPEnv(task, client)
    env.answer = text
    return bool(env.evaluate()[0])


def commits(client, text):
    r = client.chat([{"role": "user", "content": ONE.format(response=text)}], tag="judge:i80_one", max_tokens=1024)
    m = re.findall(r"\b(ONE|SEVERAL|NONE)\b", r.content or "")
    return m[-1] if m else "?"


def runs_of(bench, host):
    """The host's valid runs, so that rows judged on files another run had overwritten are left out of the report."""
    return M.table_runs(bench).get(host, []) + [r for (m, _, _), r in M.clean(M.I.rows_of(M.WS / bench / "runs.jsonl")).items() if m == host]


def measure(bench, host, have, out, lock, client, runs):
    ad = M.C.adapter(bench)
    src = M.stage(bench)
    h = hashlib.sha256(src.encode()).hexdigest()[:12]
    new = {r["key"]: r for r in M.I.rows_of(M.WS / bench / "answer.jsonl") if r["code"] == h and r["host"] == host}
    todo = []
    for r in runs:
        c = M.A.case(r, "finish")
        if not c or c["path"] not in new:
            continue
        for side, text in (("draft", c["draft"]), ("new", new[c["path"]]["text"])):
            for i in range(PASSES + 1):
                k = [host, c["path"], side, i]
                if tuple(k) not in have:
                    todo.append((k, r["task_id"], text, new[c["path"]]))

    def one(x):
        k, task, text, n = x
        v = commits(client, text) if k[3] == PASSES else verdicts(ad, client, task, text, k[3])
        row = {"k": k, "task": task, "v": v, "first": n["before"] if k[2] == "draft" else n["ok"]}
        with lock:
            have[tuple(k)] = row
            with open(out, "a") as f:
                f.write(json.dumps(row) + "\n")

    with ThreadPoolExecutor(20) as ex:
        list(ex.map(one, todo))


def report(host, have, paths=None):
    rows = collections.defaultdict(dict)
    for (h, path, side, i), r in have.items():
        if h == host and (paths is None or path in paths):
            rows[path][side, i] = r
    n = len(rows)
    share = lambda f: sum(f(r) for r in rows.values()) / n
    print(f"{host}: {n} runs")
    for side in ("draft", "new"):
        ps = [share(lambda r: r[side, i]["v"]) for i in range(PASSES)]
        print(f"  {side:5} first verdict {share(lambda r: r[side, 0]['first']):.1%}, judged again " + " ".join(f"{p:.1%}" for p in ps)
              + f"; verdict differs from the first in {sum(r[side, i]['v'] != r[side, i]['first'] for r in rows.values() for i in range(PASSES)) / n / PASSES:.1%}"
              + "; commits to " + str(dict(collections.Counter(r[side, PASSES]["v"] for r in rows.values()))))
    d = collections.defaultdict(list)
    strict = collections.defaultdict(list)
    for r in rows.values():
        m = lambda s: sum(r[s, i]["v"] for i in range(PASSES)) / PASSES
        ok = lambda s: r[s, PASSES]["v"] != "SEVERAL"
        d[r["new", 0]["task"]].append(m("new") - m("draft"))
        strict[r["new", 0]["task"]].append(m("new") * ok("new") - m("draft") * ok("draft"))
    for name, g in (("judged again on both sides", d), ("and an answer naming several counts as wrong", strict)):
        x = [sum(v) / len(v) for v in g.values()]
        rng = random.Random(80)
        bs = sorted(sum(rng.choice(x) for _ in x) / len(x) for _ in range(5000))
        print(f"  gain, {name}: {sum(x) / len(x):+.1%} (95% {bs[125]:+.1%} to {bs[4874]:+.1%})")
    gained = [r for r in rows.values() if r["new", 0]["first"] and not r["draft", 0]["first"]]
    print(f"  wrong to right {len(gained)}: the answer handed in was " + str(dict(collections.Counter(r["draft", PASSES]["v"] for r in gained)))
          + ", the rewritten one " + str(dict(collections.Counter(r["new", PASSES]["v"] for r in gained))))


if __name__ == "__main__":
    bench, hosts = sys.argv[1], sys.argv[2:]
    out, lock, client = M.WS / bench / "rejudge.jsonl", threading.Lock(), M.I.Meter(M.I.MODEL)
    have = {tuple(r["k"]): r for r in M.I.rows_of(out)}
    for h in hosts:
        runs = runs_of(bench, h)
        measure(bench, h, have, out, lock, client, runs)
        report(h, have, {r["trajectory_path"] for r in runs})
    print("DONE rejudge", flush=True)
