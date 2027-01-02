"""I-68 step 0 (pre-registered in docs/ideas_backlog.md): one-call proposer vs investigator at EQUAL proposer+coder tokens.

Arms, all on H0 and the same saved H0 training runs, all reading only half A of the training tasks:
  S  the pipeline's one-call proposer (b4_comp.propose), asked again and again (fresh sample of digests / excerpts)
  A  the investigator agent (b4_investigate), one candidate per investigation
  H  as S with a higher reasoning level: a diagnostic, never a reported method
Each arm spends the same token budget; every valid hypothesis goes through the same coder loop (b4_comp.build, dry
replay on half A). Half B scores each candidate once, by dry replay, with no feedback. No agent run is made.

usage:  python scripts/i68_step0.py prep|S|A|H BENCH     (BENCH: appworld | browsecomp_plus)
        python scripts/i68_step0.py analyse
env: I68_TOKENS (budget per arm and benchmark), I68_WS (workspace). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import llm as llm_mod  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_investigate as I  # noqa: E402
from baselines import common as C  # noqa: E402

BUDGET = int(os.environ.get("I68_TOKENS", "3000000"))
WS = Path(os.environ.get("I68_WS", C.ROOT / "results" / "i68"))
SEED = 68
SPLIT = {"appworld": "train", "browsecomp_plus": "dev"}
MODEL = {"S": "cx/gpt-6-luna-low", "A": "cx/gpt-6-luna-low", "H": "cx/gpt-6-luna-high"}
MIN_FAIL, JACC, GAP = 0.05, 0.70, 0.20


class Meter(llm_mod.LLM):
    """Counts every token the arm sends and receives, repeated calls included."""
    used = 0

    def _chat(self, *a, **k):
        r = super()._chat(*a, **k)
        self.used += r.prompt_tokens + r.completion_tokens
        return r


def halves(bench):
    recs = []
    for l in open(C.ROOT / "results" / "medium_luna6low" / f"h0_{bench}.jsonl"):
        r = json.loads(l)
        if r.get("phase") == "train" and not r.get("error") and Path(r["trajectory_path"]).exists():
            recs.append(r)
    by = collections.defaultdict(list)
    for r in recs:
        by[r["task_id"]].append(r)
    rng = random.Random(SEED)
    # stratified by how many of its runs a task solves, then alternated: both halves hold the same mix
    strata = collections.defaultdict(list)
    for t in sorted(by):
        strata[sum(bool(x["success"]) for x in by[t])].append(t)
    order = []
    for k in sorted(strata):
        rng.shuffle(strata[k])
        order += strata[k]
    a = set(order[::2])
    return [r for r in recs if r["task_id"] in a], [r for r in recs if r["task_id"] not in a]


class Env:
    def __init__(self, bench):
        self.bench = bench
        self.A, self.B = halves(bench)
        self.fin = P.B.resolve_finish(bench, self.A + self.B)
        self._s, self._f = {}, {}
        ins, tools = [], set()
        for x in self.A + self.B:
            for e in P.V.load_events(x["trajectory_path"]):
                if e["type"] == "task":
                    ins.append(str(e.get("instruction") or ""))
                elif e["type"] == "step" and e.get("tool"):
                    tools.add(e["tool"])
        self.tools = tools
        P.TOOLS_SEEN.clear()
        P.TOOLS_SEEN.update(tools)
        self.linter = P.B.Linter(ins, sorted({x["task_id"] for x in self.A + self.B}), tools)
        self.fmap = {x["trajectory_path"]: P.features(x["trajectory_path"], self.fin) for x in self.A}
        P.memo_search(bench)

    def srows(self, p):
        if p not in self._s:
            self._s[p] = P.step_rows(p, self.fin)
        return self._s[p]


def prep(bench):
    """Reviews of runs and failure modes: the same text for every arm, outside every arm's budget."""
    e, c = Env(bench), Meter(MODEL["S"])
    refs = [P.D.reference(bench, SPLIT[bench], x, C.H0_ROOT, P.ref_cache(bench, C.H0_ROOT)) for x in e.A + e.B]
    print(f"{bench}: {sum(r['faithful'] for r in refs)} of {len(refs)} runs replay exactly, "
          f"{sum(bool(r['error']) for r in refs)} errors", flush=True)  # needs the real environment, once
    rng = random.Random(SEED)
    sigs = {x["trajectory_path"]: P.R.trajectory_signals(x["trajectory_path"], e.fin) for x in e.A}
    reps = P.B.reports(c, e.A, sigs, rng, bench)
    lab = [{"task_id": x["task_id"], "label": str(h.get("failure_label") or h.get("why") or "")[:120],
            "why": str(h.get("why") or "")[:200], "cause": h.get("cause"), "rule_modes": x["modes"]}
           for x in reps if not x["success"] for h in [x.get("hindsight") or {}] if h.get("cause")]
    reg = P.G.discover_modes(c, bench, lab, {}, e.tools, P.B._ask_json)
    info = P.G.mode_counts(reg, P.G.mode_tasks(reg, [x for x in e.A if not x["success"]], sigs), set())
    d = WS / bench
    d.mkdir(parents=True, exist_ok=True)
    (d / "prep.json").write_text(json.dumps({
        "modes": "Failure modes (from run reviews): " + json.dumps(info, default=str)[:2500],
        "reports": P.reports_view(reps), "tokens": c.used}))
    print(f"{bench} prep: A {len(e.A)} runs ({C.score(e.A):.3f}), B {len(e.B)} ({C.score(e.B):.3f}), tokens {c.used}")


def prior_text(cands):
    return "\n".join(f"- {c['name']} ({c['slot']}, {c['edit_type']}): when `{c['when']}`; {c['mechanism'][:140]}"
                     for c in cands[-30:])


def footprint(e, client, root, tag):
    recs = P.D.run_diff(e.bench, SPLIT[e.bench], e.B, root, C.H0_ROOT, client, tag, None,
                        P.ref_cache(e.bench, C.H0_ROOT), dry=True, workers=1)
    ok = [(i, x) for i, x in enumerate(recs) if not x.get("unfaithful") and not x.get("error")]
    sh = {}
    for s in (False, True):
        g = [x for _, x in ok if bool(x["src_success"]) is s]
        sh[s] = round(sum(bool(x["branched"]) for x in g) / max(1, len(g)), 4)
    return {"n": len(ok), "errors": sum(bool(x.get("error")) for x in recs), "fail": sh[False], "succ": sh[True],
            "at": [[i, x["fork_call"] if x.get("fork_call") is not None else -1] for i, x in ok if x["branched"]]}


def arm(name, bench):
    d = WS / bench / name
    (d / "roots").mkdir(parents=True, exist_ok=True)
    out = d / "cands.jsonl"
    rows = [json.loads(l) for l in out.read_text().splitlines()] if out.exists() else []
    client = Meter(MODEL[name])
    client.used = rows[-1]["used"] if rows else 0  # resume: a row is written after its candidate is scored
    e = Env(bench)
    pre = json.loads((WS / bench / "prep.json").read_text())
    facts = P.run_facts(e.A, e.fmap)
    base = {"tree": C.tree_text(C.H0_ROOT, None), "n_runs": len(e.A), "succ": f"{C.score(e.A):.1%}",
            "feat_table": P.feat_table(e.A, e.fmap), "modes": pre["modes"], "reports": pre["reports"],
            "tools": e.tools, "step_facts": P.step_facts(e.A, e.srows), "graph": ""}
    runs = I.Runs(e.A, e.srows)
    fails = [x for x in e.A if not x["success"]]
    mixed = {x["task_id"] for x in e.A if x["success"]} & {x["task_id"] for x in fails}
    rng = random.Random(SEED + 1)
    starts, left = [], collections.defaultdict(list)
    for x in rng.sample(fails, len(fails)):
        left[x["task_id"]].append(x)
    while any(left.values()):  # one failed run per task in turn, tasks that some run solved first
        ts = [t for t in left if left[t]]
        rng.shuffle(ts)
        starts += [left[t].pop() for t in sorted(ts, key=lambda t: t not in mixed)]
    cfg = {"workers": 1}
    done = [r["cand"] for r in rows if r.get("cand")]
    r = max([x["round"] for x in rows], default=0)

    def emit(row):
        row.update(arm=name, bench=bench, round=r, used=client.used)
        rows.append(row)
        with open(out, "a") as f:
            f.write(json.dumps(row, default=str) + "\n")

    def code(c):
        cand = {**c, "id": f"{name.lower()}{sum(1 for x in rows if x.get('cand')) + 1}"}
        cand["vname"] = f"{cand['id']}_{cand['name']}"[:60]
        slim = {k: cand[k] for k in ("id", "name", "slot", "edit_type", "when", "when_obs", "behaviour", "direction",
                                     "mechanism", "hypothesis")}
        t0, row = client.used, {"cand": slim, "built": False, "inv": cand.get("inv")}
        try:
            got = P.build(client, bench, SPLIT[bench], cand, C.H0_ROOT, e.A, d, e.linter, cfg, facts=facts)
            row.update(built=True, root=str(got["root"]), attempts=got["attempts"],
                       A={k: got["map"][k] for k in ("n", "touched", "coverage", "touched_failing", "touched_passing")})
            if cand.get("contract"):
                hit = {src["trajectory_path"] for src, x in zip(e.A, got["dry"]) if x.get("branched")}
                row["contract"] = [sum(s["path"] in hit for s in cand["contract"]["must_act"]),
                                   len(cand["contract"]["must_act"])]
            row["B"] = footprint(e, client, got["root"], f"i68_{name}_{bench}_{cand['id']}")
        except P.Reject as ex:
            row["why"] = str(ex)[:300]
        row["code_tokens"] = client.used - t0
        emit(row)
        done.append(slim)
        b = row.get("B") or {}
        print(f"  {name} {bench} {cand['id']} {cand['slot']}/{cand['edit_type']} built={row['built']} "
              f"B fail={b.get('fail')} succ={b.get('succ')} used={client.used}", flush=True)

    while client.used < BUDGET:
        r += 1
        t0 = client.used
        note = prior_text(done)
        if name == "A":
            x = starts[(r - 1) % len(starts)]
            got = I.investigate(client, bench, {**base, "facts": facts}, runs, x, note, log=d / f"inv{r}.json")
            info = {"calls": got["calls"], "submits": got["submits"], "trace": [t["tool"] for t in got["trace"]],
                    "tool_errors": sum(t["error"] for t in got["trace"])}
            if got["cand"] is None:
                emit({"invalid": got["why"], **info})
                print(f"  A {bench} r{r}: no candidate ({got['why'][:80]})", flush=True)
                continue
            got["cand"]["inv"] = info
            print(f"  A {bench} r{r}: {info['calls']} calls {client.used - t0} tokens", flush=True)
            code(got["cand"])
            continue
        rr = random.Random(SEED * 1000 + r)
        dig = rr.sample(fails, min(5, len(fails)))
        ctx = {**base, "facts": facts + ("\n  Already proposed in this search (propose something different):\n" + note
                                         if note else ""),
               "raw": P.raw_view(e.A, SEED * 1000 + r),
               "digests": [C.summarize_trajectory(x["trajectory_path"], max_events=24, max_chars=300, task_chars=400)
                           for x in dig]}
        hyps, why = [], ""
        for ask in range(2):  # the pipeline's own rule: one repair of what was rejected
            ans, bad = P.propose(client, bench, ctx, [], r, d, feedback=why), []
            for h in (ans.get("candidates") or [])[:P.N_HYP + 2]:
                try:
                    c = P.validate_hyp(h, [])
                    P.check_when(c, e.A, e.srows)
                    hyps.append(c)
                except Exception as ex:
                    bad.append(f"- {str((h or {}).get('name'))[:40]}: rejected ({str(ex)[:300]})"
                               if isinstance(h, dict) else "- not an object")
            if not bad and hyps:
                break
            why = "\n".join(bad) or "- no usable candidates"
            if hyps:
                why += ("\nThe other candidates were accepted: answer with corrected versions of the rejected ones "
                        "only, in the same JSON form.")
        print(f"  {name} {bench} r{r}: {len(hyps)} hypotheses {client.used - t0} tokens", flush=True)
        if not hyps:
            emit({"invalid": why[:300]})
        for c in hyps:
            if client.used >= BUDGET:
                break
            code(c)
    print(f"DONE {name} {bench}: {sum(bool(x.get('cand')) for x in rows)} candidates, {client.used} tokens", flush=True)


def usable(row):
    b = row.get("B")
    return bool(row["built"] and b and b["fail"] >= MIN_FAIL and b["fail"] >= b["succ"])


def distinct(rows):
    """Usable candidates whose set of (run, first changed call) overlaps no earlier kept one by JACC or more."""
    kept = []
    for x in rows:
        s = {tuple(a) for a in x["B"]["at"]}
        if all(len(s & t) / max(1, len(s | t)) < JACC for _, t in kept):
            kept.append((x, s))
    return [x for x, _ in kept]


def analyse():
    tot = {}
    for a in MODEL:
        agg = collections.Counter()
        for bench in SPLIT:
            f = WS / bench / a / "cands.jsonl"
            if not f.exists():
                continue
            rows = [json.loads(l) for l in f.read_text().splitlines()]
            c = [x for x in rows if x.get("cand")]
            u = [x for x in c if usable(x)]
            v = {"cands": len(c), "no_cand": len(rows) - len(c), "built": sum(x["built"] for x in c),
                 "reach_fail>=5%": sum(bool(x.get("B")) and x["B"]["fail"] >= MIN_FAIL for x in c),
                 "usable": len(u), "distinct": len(distinct(u)), "tokens": rows[-1]["used"]}
            agg.update(v)
            print(a, bench, v, "usable share", round(len(u) / max(1, len(c)), 3))
        tot[a] = agg
        if agg["cands"]:
            print(a, "BOTH", dict(agg), "usable share", round(agg["usable"] / agg["cands"], 3))
    if tot["A"]["cands"] and tot["S"]["cands"]:
        ps = {a: tot[a]["usable"] / tot[a]["cands"] for a in ("A", "S")}
        gap = ps["A"] - ps["S"]
        se = sum(p * (1 - p) / tot[a]["cands"] for a, p in ps.items()) ** 0.5
        go = gap >= GAP and tot["A"]["distinct"] >= 8
        print(f"A - S usable share {gap:+.3f} (95% about {gap - 1.96 * se:+.3f}..{gap + 1.96 * se:+.3f}); "
              f"A distinct {tot['A']['distinct']} -> {'GO to step 1' if go else 'STOP'}")


if __name__ == "__main__":
    if sys.argv[1] == "analyse":
        analyse()
    elif sys.argv[1] == "prep":
        prep(sys.argv[2])
    else:
        arm(sys.argv[1], sys.argv[2])
