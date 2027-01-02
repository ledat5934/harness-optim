"""I-69 BIG-MOVE search (pre-registered in docs/ideas_backlog.md, I-69).

  python scripts/i69_run.py search R|N|M|MR BENCH   R: researcher with paper search; N: same prompt, no tools;
                                                    M / MR (I-70): N / R + milestones measured with training references
  python scripts/i69_run.py confirm BENCH        winners, H0 and the current pipeline's harness on unused tasks
  python scripts/i69_run.py analyse BENCH
env: I69_WS (default results/i69), I69_WORKERS (per process, default 8). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import contextlib
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import llm as llm_mod  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_milestone as MS  # noqa: E402
from baselines import common as C  # noqa: E402

WS = Path(os.environ.get("I69_WS", C.ROOT / "results" / "i69"))
WORKERS = int(os.environ.get("I69_WORKERS", "8"))
MODEL, SEED = "cx/gpt-6-luna-low", 69
# (new cards, revisions of the best so far, revisions of the second best) per round
ROUNDS = [tuple(map(int, r.split("-"))) for r in os.environ.get("I69_ROUNDS", "6-0-0,3-2-1,2-3-1").split(",")]
N_TRAIN = int(os.environ.get("I69_NTRAIN", "50"))
ROLLS, TOP = 3, 3
N_CONFIRM, CONFIRM_ROLLS = 150, 2
ARMS = ("R", "N", "M", "MR")
CURRENT = {"browsecomp_plus": C.ROOT / "results/medium_luna6low/runs/b4v8/browsecomp_plus/final.json"}


class Meter(llm_mod.LLM):
    used = 0

    def _chat(self, *a, **k):
        r = super()._chat(*a, **k)
        self.used += r.prompt_tokens + r.completion_tokens
        return r


class Designer(Meter):
    """The model that writes the parts, at its own reasoning level"""

    def __init__(self, model, effort):
        super().__init__(model, timeout=900)
        self.effort = effort

    def chat(self, messages, *a, **k):
        k["reasoning"] = k.get("reasoning") or {"effort": self.effort}
        return super().chat(messages, *a, **k)


def rows_of(f):
    return [json.loads(l) for l in open(f)] if Path(f).exists() else []


def acc(rs):
    by = collections.defaultdict(list)
    for r in rs:
        by[r["task_id"]].append(bool(r["success"]))
    return sum(sum(v) / len(v) for v in by.values()) / max(1, len(by))


def limits(r):
    return (r.get("composer_meta") or {}).get("limits") or {}


def stats(rs):
    n = max(1, len(rs))
    st = collections.Counter()
    for r in rs:
        try:
            o = json.loads(Path(r["trajectory_path"]).read_text()).get("outcome")
            st["error" if r.get("error") else (o or {}).get("stopped") or "?"] += 1
        except Exception:
            st["?"] += 1
    s = sorted(limits(r).get("actions", r["steps"]) for r in rs)
    return {"runs": len(rs), "success": round(acc(rs), 4), "actions_median": s[len(s) // 2] if s else 0,
            "calls_mean": round(sum(limits(r).get("calls", 0) for r in rs) / n, 1),
            "tokens_mean": int(sum(limits(r).get("tokens", r["tokens"]) for r in rs) / n), "ends": dict(st)}


class Search:
    def __init__(self, arm, bench):
        self.arm, self.bench = arm, bench
        self.d = WS / bench / arm
        (self.d / "roots").mkdir(parents=True, exist_ok=True)
        self.client = Meter(MODEL)
        self.runs_f, self.cards_f = self.d / "runs.jsonl", self.d / "cands.jsonl"
        self.log = open(self.d / "episodes.log", "a")  # holds task ids: never printed
        self.split, ids = C.protocol_tasks(bench, C.MEDIUM)["train"]
        self.ids, self.train_ids, self.ms = ids[:N_TRAIN], ids, None
        self.h0 = [r for r in rows_of(C.ROOT / "results/medium_luna6low" / f"h0_{bench}.jsonl")
                   if r.get("phase") == "train" and not r.get("error") and r["task_id"] in set(self.ids)]
        P.memo_search(bench)
        self.context()

    def context(self):
        fin = P.B.resolve_finish(self.bench, self.h0)
        ins, tools, budget = [], set(), 0
        for x in self.h0:
            for e in P.V.load_events(x["trajectory_path"]):
                if e["type"] == "task":
                    ins.append(str(e.get("instruction") or ""))
                    budget = max(budget, int(e.get("max_steps") or 0))
                elif e["type"] == "step" and e.get("tool"):
                    tools.add(e["tool"])
        if self.arm in ("M", "MR", "L"):
            self.ms = MS.for_training(self.bench, self.ids, self.train_ids, fin)
        self.linter = P.B.Linter(ins, sorted(set(self.ids)), tools)
        fmap = {x["trajectory_path"]: P.features(x["trajectory_path"], fin) for x in self.h0}
        by = collections.defaultdict(list)
        for x in self.h0:
            by[x["task_id"]].append(bool(x["success"]))
        share = collections.Counter("always" if all(v) else "never" if not any(v) else "sometimes" for v in by.values())
        brief = (P.run_facts(self.h0, fmap, budget) + f"\n  of {len(by)} tasks ({round(len(self.h0) / max(1, len(by)))} runs each) the harness solves "
                 f"{share['always']} always, {share['sometimes']} sometimes, {share['never']} never\n"
                 + (f"  {self.ms.text(self.h0)}\n" if self.ms else "")
                 + "  averages per run:\n" + P.feat_table(self.h0, fmap) + "\n  what the columns mean:\n"
                 + "\n".join(f"  {k}: {v}" for k, v in P.FEATURES.items()))
        self.ctx = {"tree": C.tree_text(C.H0_ROOT, None), "n_runs": len(self.h0), "succ": f"{acc(self.h0):.1%}",
                    "brief": G.mask(brief), "max_steps": budget, "tools": sorted(tools)}

    def lint(self, src):
        P.MAX_LITERAL = G.MAX_LITERAL
        return P.lint_code(src, self.linter, [self.bench, self.bench.split("_")[0]],
                           set().union(*(P.str_consts(f.read_text()) for f in (C.H0_ROOT / "variants").rglob("*.py"))))

    def lint_text(self, t):
        return P.lint_code("X = 1\n# " + " ".join(t.split()), self.linter, [self.bench, self.bench.split("_")[0]])

    def episodes(self, root, ids, tag, out, label):
        with contextlib.redirect_stdout(self.log):
            r = G.evaluate(self.bench, self.split, ids, root, self.client, tag, out, WORKERS, label)
            self.log.flush()
        return r

    def smoke(self, root):
        rng = random.Random(str(root))
        rs = self.episodes(root, rng.sample(self.ids, 3), f"i69_{self.arm}_{Path(root).name}_smoke",
                           self.d / "smoke.jsonl", {"phase": "smoke"})
        bad = [r["error"] for r in rs if r.get("error")]
        if bad:
            tb = ""
            for r in rs:
                if r.get("error"):
                    ev = json.loads(Path(r["trajectory_path"]).read_text())["events"]
                    tb = next((e.get("tb", "") for e in ev if e["type"] == "exception"), "")[-1200:]
            return f"{len(bad)} of 3 real runs raised: {bad[0][:300]}\n{tb}"
        if all(limits(r).get("actions", 0) == 0 for r in rs):
            return "in 3 real runs no tool call was executed"
        return ""

    def of(self, cid):
        return [r for r in rows_of(self.runs_f) if r["cand"] == cid]

    def roll(self, c, k):
        have = {r["task_id"] for r in self.of(c["id"]) if r["k"] == k}
        ids = [t for t in self.ids if t not in have]
        if ids:
            self.episodes(c["root"], ids, f"i69_{self.arm}_{c['id']}_k{k}", self.runs_f,
                          {"phase": "search", "cand": c["id"], "k": k})

    def ranked(self, by_success=False):
        cs = [c for c in rows_of(self.cards_f) if c.get("root") and self.of(c["id"])]
        s = {c["id"]: stats(self.of(c["id"])) for c in cs}
        if self.ms:  # who is measured again and revised: the milestone counts as much as success (less noisy)
            for c in cs:
                s[c["id"]]["milestone"] = self.ms.tally(self.of(c["id"]))
            if by_success:
                return sorted(cs, key=lambda c: (-s[c["id"]]["success"], s[c["id"]]["tokens_mean"])), s
            return sorted(cs, key=lambda c: (-s[c["id"]]["success"] - s[c["id"]]["milestone"]["reached"],
                                             s[c["id"]]["tokens_mean"])), s
        return sorted(cs, key=lambda c: (-s[c["id"]]["success"], s[c["id"]]["tokens_mean"])), s

    def tried(self):
        cs, s = self.ranked()
        built = {c["id"] for c in cs}
        t = [f"- {c['card']['name']}: {c['card']['mechanism'][:260]} -> success {s[c['id']]['success']:.1%}, "
             f"median {s[c['id']]['actions_median']} tool calls, ends {s[c['id']]['ends']}"
             + (f", reference answer in a tool result in {s[c['id']]['milestone']['reached']:.0%} of runs" if self.ms
                else "") for c in cs]
        t += [f"- {c['card']['name']}: {c['card']['mechanism'][:160]} -> could not be programmed"
              for c in rows_of(self.cards_f) if c["id"] not in built and not c.get("root")]
        return "\n".join(t)

    def revise_text(self, c, s, sibs):
        rs = self.of(c["id"])
        h0 = collections.defaultdict(list)
        for r in self.h0:
            h0[r["task_id"]].append(bool(r["success"]))
        by = collections.defaultdict(list)
        for r in rs:
            by[r["task_id"]].append(bool(r["success"]))
        d = [sum(v) / len(v) - sum(h0[t]) / max(1, len(h0[t])) for t, v in by.items()]
        res = (f"Success {s['success']:.1%} (starting harness {self.ctx['succ']}); better on {sum(x > .3 for x in d)} "
               f"tasks, worse on {sum(x < -.3 for x in d)}. Median {s['actions_median']} tool calls of "
               f"{self.ctx['max_steps']}, {s['calls_mean']} model calls, {s['tokens_mean']} tokens per run. "
               f"Runs ended: {s['ends']}.")
        if self.ms:
            res += f"\nFor this version, {self.ms.text(rs)}.\nFor the starting harness, {self.ms.text(self.h0)}."
        fails = [r for r in rs if not r["success"]]
        ex = []
        for r in random.Random(f"{c['id']}{len(sibs)}").sample(fails, min(3, len(fails))):
            t = C.summarize_trajectory(r["trajectory_path"], max_events=26, max_chars=350, task_chars=500)
            ex.append((self.ms.label(r) + "\n" if self.ms else "") + t.replace(f"task={r['task_id']} ", ""))
        other = ("\nOther revisions of it already made (do something different):\n" + "\n".join(sibs)) if sibs else ""
        return G.REVISE.format(result=res, other=other, fails=G.mask("\n\n".join(ex)))

    def make(self, cid, card, rnd, parent=None, outcome=""):
        t0 = self.client.used
        got = G.build(self.client, self.bench, card, self.ctx, Path(parent["root"]) if parent else C.H0_ROOT,
                      self.d / "roots" / cid, self.lint, self.smoke, P.IMPORTS, outcome=outcome)
        note = ""
        if got["root"] and parent:
            t = Path(got["root"] + "_reply.txt").read_text()
            note = " ".join(t.split("### FILE")[0].split())[:400]
        row = {"id": cid, "round": rnd, "card": card, "parent": parent and parent["id"], "change": note, **got}
        with open(self.cards_f, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"  {self.arm} {cid} {card['name']} built={bool(got['root'])} attempts={got['attempts']} "
              f"{(got.get('why') or '')[:160]!r}", flush=True)
        if got["root"]:
            self.roll(row, 0)
            s = stats(self.of(cid)) | ({"milestone": self.ms.tally(self.of(cid))} if self.ms else {})
            print(f"  {self.arm} {cid} {card['name']} parent={row['parent']} {s} (H0 {self.ctx['succ']}) "
                  f"used={self.client.used}", flush=True)

    def plan(self, i, new, a, b, papers):
        cards, why = [], ""
        for t in range(3):
            got = G.research(self.client, self.bench, self.ctx, new, self.tried(), papers, self.lint_text,
                             self.d / f"research{i}_{t}.json")
            if got["cards"]:
                cards = got["cards"]
                break
            print(f"  {self.arm} round {i}: no cards ({got['why'][:200]})", flush=True)
        top = [c["id"] for c in self.ranked()[0][:2]] if i > 1 else []
        return {"cards": cards, "revise": top[:1] * a + top[1:2] * b, "calls": got["calls"]}

    def run(self):
        papers = None
        if self.arm in ("R", "MR"):
            papers = G.Papers(WS / "papers", self.lint_text)
        for i, (new, a, b) in enumerate(ROUNDS, 1):
            f = self.d / f"round{i}.json"
            if f.exists():
                plan = json.loads(f.read_text())
            else:
                plan = self.plan(i, new, a, b, papers)
                f.write_text(json.dumps(plan))
            print(f"{self.arm} round {i}: {[(c['name'], c['sources']) for c in plan['cards']]} "
                  f"paper calls {plan['calls']}, revise {plan['revise']}", flush=True)
            done = {c["id"]: c for c in rows_of(self.cards_f)}
            for j, card in enumerate(plan["cards"], 1):
                cid = f"{self.arm.lower()}{i}n{j}"
                if cid not in done:
                    self.make(cid, card, i, outcome=card.get("handover", ""))
                elif done[cid].get("root"):
                    self.roll(done[cid], 0)
            for j, pid in enumerate(plan["revise"], 1):
                cid = f"{self.arm.lower()}{i}v{j}"
                if cid in done:
                    if done[cid].get("root"):
                        self.roll(done[cid], 0)
                    continue
                cs = {c["id"]: c for c in rows_of(self.cards_f)}
                sibs = [f"- {c['change'][:300]} -> success {stats(self.of(c['id']))['success']:.1%}"
                        for c in cs.values() if c.get("parent") == pid and c.get("root")]
                par = cs[pid]
                self.make(cid, par["card"], i, par, self.revise_text(par, stats(self.of(pid)), sibs))
            for _ in range(TOP * ROLLS):  # the leaders are measured again until they have ROLLS rolls
                cs, _s = self.ranked()
                need = [(c, len({r["k"] for r in self.of(c["id"])})) for c in cs[:TOP]]
                need = [x for x in need if x[1] < ROLLS]
                if not need:
                    break
                c, k = need[0]
                self.roll(c, k)
                print(f"  {self.arm} {c['id']} roll {k}: {stats(self.of(c['id']))}", flush=True)
        cs, s = self.ranked(by_success=True)
        full = [c for c in cs if len({r["k"] for r in self.of(c["id"])}) >= ROLLS]
        win = full[0]
        (self.d / "final.json").write_text(json.dumps({"root": win["root"], "id": win["id"], "train": s[win["id"]],
                                                       "tokens": self.client.used}))
        print(f"DONE {self.arm} winner {win['id']} {win['card']['name']} train {s[win['id']]} "
              f"tokens {self.client.used}", flush=True)


def confirm_ids(bench):
    """Tasks that no train / validation / test set of any experiment holds."""
    assert bench == "browsecomp_plus"
    test = set(C.protocol_tasks(bench, C.MEDIUM)["test"][1])
    pool = [t for t in C.adapter(bench).list_tasks("heldout") if t not in test]
    return "subset", sorted(random.Random(SEED).sample(pool, N_CONFIRM))


def confirm(bench):
    split, ids = confirm_ids(bench)
    P.memo_search(bench)
    out = WS / bench / "confirm.jsonl"
    roots = {"H0": C.H0_ROOT, "current": json.loads(CURRENT[bench].read_text())["root"]}
    roots |= {a: json.loads((WS / bench / a / "final.json").read_text())["root"] for a in ARMS
              if (WS / bench / a / "final.json").exists()}
    client = Meter(MODEL)
    log = open(WS / bench / "confirm.log", "a")
    for k in range(CONFIRM_ROLLS):
        for m, root in roots.items():
            have = {r["task_id"] for r in rows_of(out) if r["method"] == m and r["k"] == k}
            left = [t for t in ids if t not in have]
            if left:
                with contextlib.redirect_stdout(log):
                    G.evaluate(bench, split, left, root, client, f"i69_confirm_{m}_k{k}", out, WORKERS,
                               {"phase": "confirm", "method": m, "k": k})
            print(f"  confirm {m} k{k} done", flush=True)
    print("DONE confirm", flush=True)


def analyse(bench):
    for a in ARMS:
        d = WS / bench / a
        by = collections.defaultdict(list)
        for r in rows_of(d / "runs.jsonl"):
            by[r["cand"]].append(r)
        for c in rows_of(d / "cands.jsonl"):
            print(a, c["id"], c["card"]["name"], "src", c["card"].get("sources"), "parent", c.get("parent"),
                  stats(by[c["id"]]) if by[c["id"]] else "not built")
    rs = rows_of(WS / bench / "confirm.jsonl")
    if not rs:
        return
    t = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rs:
        t[r["method"]][r["task_id"]].append(bool(r["success"]))
    for m in t:
        print(m, stats([r for r in rs if r["method"] == m]))
    rng = random.Random(0)
    for a, b in (("R", "current"), ("N", "current"), ("M", "current"), ("MR", "current"), ("R", "N"), ("M", "N"),
                 ("MR", "R"), ("R", "H0"), ("N", "H0"), ("M", "H0"), ("MR", "H0"), ("L", "current"), ("L", "H0"),
                 ("current", "H0")):
        if a not in t or b not in t:
            continue
        d = [sum(t[a][x]) / len(t[a][x]) - sum(t[b][x]) / len(t[b][x]) for x in t[a] if x in t[b]]
        m = sum(d) / len(d)
        perm = [sum(x if rng.random() < .5 else -x for x in d) / len(d) for _ in range(20000)]
        boot = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(5000))
        print(f"{a} - {b}: {m:+.3f} CI [{boot[125]:+.3f}, {boot[4874]:+.3f}] one-sided p "
              f"{(1 + sum(p >= m - 1e-12 for p in perm)) / 20001:.4f}")


if __name__ == "__main__":
    if sys.argv[1] == "search":
        Search(sys.argv[2], sys.argv[3]).run()
    else:
        {"confirm": confirm, "analyse": analyse}[sys.argv[1]](sys.argv[2])
