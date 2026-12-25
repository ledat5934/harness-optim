"""I-81, kill test without model calls: does choosing by questions a session never saw pick better search tools than the rule used in I-76?

  python scripts/i81_choice.py score BENCH     every tool the I-76 sessions measured, replayed on the stored queries of H0 on the 300
                                               confirmation tasks (and per task on the 50 training tasks); only after I-76 is confirmed
  python scripts/i81_choice.py decide BENCH    the registered rule (docs/ideas_backlog.md, I-81); prints aggregates only
Nothing of this is shown to any agent. The tool of I-76 is chosen and confirmed before this runs, and is not changed by it.
"""
from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i76_run as R  # noqa: E402
from baselines import b4_tool as T  # noqa: E402

WS = R.C.ROOT / "results" / "i81"
METRICS, DRAWS, GAIN, LOSS = ("met", "answer"), 2000, 0.01, -0.01


def confirmed(bench):
    rs = {(r["method"], r["k"], r["task_id"]) for r in R.I.rows_of(R.WS / bench / "confirm.jsonl")
          if "LLMError: the gateway" not in (r.get("error") or "") and r["method"] in ("H0", "H0+tool", "current", "current+tool")}
    return len(rs) == 4 * R.CONFIRM_ROLLS * len(R.confirm_ids(bench)[1])


def confirm_runs(bench):
    """Stored H0 runs on the confirmation tasks, made by I-69 and I-71 before any tool existed."""
    from baselines.b4_oracle import bcp_refs
    ids = R.confirm_ids(bench)[1]
    ev = {t: x["evidence"] for t, x in bcp_refs(ids).items()}
    runs = []
    for f in ("i69", "i71"):
        for r in R.I.rows_of(R.C.ROOT / "results" / f / bench / "confirm.jsonl"):
            if r["method"] == "H0" and not r.get("error"):
                qs = R.queries(r["trajectory_path"], ev[r["task_id"]])[1]
                if qs:
                    runs.append({"task": r["task_id"], "queries": qs})
    c = T.bcp_corpus()
    return runs, {"evidence": ev, "answers": R.C.adapter(bench).references(ids), "short": {x: len(c.text(x) or "") for v in ev.values() for x in v}}


def per_task(runs, out, D):
    """task -> {metric: share of its runs}"""
    by = {}
    for r, o in zip(runs, out):
        s = T.score([r], [o], D["evidence"], D["answers"], D["short"])
        by.setdefault(r["task"], []).append([s[m] for m in METRICS])
    return {t: dict(zip(METRICS, (sum(c) / len(c) for c in zip(*v)))) for t, v in by.items()}


def score(bench):
    assert confirmed(bench), "the confirmation of I-76 comes first"
    WS.mkdir(parents=True, exist_ok=True)
    f, D = WS / "scores.json", json.loads((R.WS / "data.json").read_text())
    have = json.loads(f.read_text()) if f.exists() else {}
    cruns, CD = confirm_runs(bench)
    tools = {"original": T.BASE}
    for s in range(1, R.SESSIONS + 1):
        for t in json.loads((R.WS / bench / "L" / f"tool_session{s}.json").read_text())["done"]:
            tools[f"s{s}t{t['i']}"] = t["code"]
    for i, code in tools.items():
        if i not in have:
            # one call after the other over both sets: the time limit of a replay is a mean over its calls
            a, b = (T.replay_procs(code, [r["queries"] for r in rs], R.PROCS) for rs in (D["runs"], cruns))
            train = per_task(D["runs"], a, D)
            have[i] = {"fit": {t: train[t] for t in D["fit"] if t in train}, "hidden": {t: train[t] for t in D["select"] if t in train},
                       "confirm": per_task(cruns, b, CD)}
            f.write_text(json.dumps(have))
            print(f"  {i} scored", flush=True)
    print("DONE score", flush=True)


# ---------------------------------------------------------------- the choice rules
def gains(S, i, part, m):
    b = S["original"][part]
    return {t: S[i][part][t][m] - b[t][m] for t in b}


def z(x):
    """mean gain in units of its standard error; the error has a floor, so a gain on one task alone is not certain"""
    n, mean = len(x), sum(x) / len(x)
    var = (sum((v - mean) ** 2 for v in x) + .25) / (n - 1)
    return mean / (var / n) ** .5


def rule_a(G, fit, hidden):
    """I-76: the best two of each session by the sum on the questions it saw, dropped if not better on the hidden ones; the best sum wins"""
    tot = lambda i, part, ts: sum(G[i][part][m][t] for m in METRICS for t in ts) / len(ts)
    out = []
    for s in {i.split("t")[0] for i in G}:
        mine = sorted((i for i in G if i.split("t")[0] == s and tot(i, "fit", fit) > 0), key=lambda i: -tot(i, "fit", fit))[:R.PER_SESSION]
        out += [i for i in mine if tot(i, "hidden", hidden) > 0]
    return max(sorted(out), key=lambda i: tot(i, "fit", fit), default=None)


def rule_b(G, fit, hidden):
    """I-81: hidden questions only, the two scores never added: the tool whose worse score is the best one, if that is above zero"""
    worst = {i: min(z([G[i]["hidden"][m][t] for t in hidden]) for m in METRICS) for i in sorted(G)}
    i = max(worst, key=worst.get, default=None)
    return i if i is not None and worst[i] > 0 else None


def rule_met(G, fit, hidden):
    """description only: hidden questions, the share of runs that met an evidence document"""
    v = {i: sum(G[i]["hidden"]["met"][t] for t in hidden) for i in sorted(G)}
    i = max(v, key=v.get, default=None)
    return i if i is not None and v[i] > 0 else None


def ranks(x):
    o = sorted(x)
    return [(o.index(v) + len(o) - 1 - o[::-1].index(v)) / 2 for v in x]


def spearman(x, y):
    a, b = ranks(x), ranks(y)
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    d = (sum((v - ma) ** 2 for v in a) * sum((v - mb) ** 2 for v in b)) ** .5
    return sum((v - ma) * (w - mb) for v, w in zip(a, b)) / d if d else 0.0


def verdict(b_minus_a):
    return max(b_minus_a.values()) >= GAIN and min(b_minus_a.values()) >= LOSS


def table(S, seed=81, draws=DRAWS):
    """rule -> metric -> mean gain on the confirmation tasks of the tool it picks, over redrawn training questions (no pick = no gain)"""
    G = {i: {p: {m: gains(S, i, p, m) for m in METRICS} for p in ("fit", "hidden", "confirm")} for i in S if i != "original"}
    C = {i: {m: sum(G[i]["confirm"][m].values()) / len(G[i]["confirm"][m]) for m in METRICS} for i in G}
    fit, hidden, rng = (*(sorted(S["original"][p]) for p in ("fit", "hidden")), random.Random(seed))
    rules = {"A": rule_a, "B": rule_b, "met only": rule_met}
    got = {k: {**{m: 0.0 for m in METRICS}, "none": 0.0} for k in rules}  # none: share of the draws in which a rule picks no tool
    for _ in range(draws):
        a, b = rng.choices(fit, k=len(fit)), rng.choices(hidden, k=len(hidden))
        for k, rule in rules.items():
            i = rule(G, a, b)
            got[k]["none"] += (i is None) / draws
            for m in METRICS:
                got[k][m] += (C[i][m] if i else 0) / draws
    return G, C, got, {k: rule(G, fit, hidden) for k, rule in rules.items()}


def decide(bench):
    S = json.loads((WS / "scores.json").read_text())
    G, C, got, pick = table(S)
    ids, mean = sorted(G), lambda x: sum(x.values()) / len(x)
    print(f"{len(ids)} tools, {len(S['original']['confirm'])} confirmation tasks")
    for m in METRICS:
        print(f"{m}: original {mean({t: v[m] for t, v in S['original']['confirm'].items()}):.1%}; gain over the tools {min(C[i][m] for i in ids):+.1%} to "
              f"{max(C[i][m] for i in ids):+.1%}; rank agreement with the confirmation tasks: seen questions "
              f"{spearman([mean(G[i]['fit'][m]) for i in ids], [C[i][m] for i in ids]):+.2f}, hidden questions "
              f"{spearman([mean(G[i]['hidden'][m]) for i in ids], [C[i][m] for i in ids]):+.2f}")
    for k in got:
        print(f"rule {k}: picks {pick[k]}; expected gain on the confirmation tasks " + ", ".join(f"{m} {got[k][m]:+.1%}" for m in METRICS) + f"; picks nothing in {got[k]['none']:.0%} of the draws")
    d = {m: got["B"][m] - got["A"][m] for m in METRICS}
    print("B - A: " + ", ".join(f"{m} {v:+.1%}" for m, v in d.items()) + (": I-81 goes on" if verdict(d) else ": I-81 is dropped"))


if __name__ == "__main__":
    {"score": score, "decide": decide}[sys.argv[1]](sys.argv[2])
    os._exit(0)
