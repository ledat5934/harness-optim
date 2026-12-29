"""Steps 2b, 3a, 4a and 5 for small edits: where a run of a task that is sometimes solved goes wrong, one-component edits for such moments, and their effect on
stored runs replayed up to the first call the edit changes.

The parts of the main pipeline do the work (baselines/b4_comp.py, b4_diff.py, b4_fec.py): resampling from milestones, the design of an edit for the located
states, its build with a dry replay, and forks against the present harness at the same moment. What replays badly or changes too much is raced in complete runs."""
from __future__ import annotations

import ast
import json
import math
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import harness as HN
from pipeline.explore import ROLLS
from pipeline.tasks import I, P, SEED, mean, say
from baselines import b4_guard as GD
from baselines import b4_nullcal as NC

DESIGNS, RACE, CHANCE, KEEP = 4, 3, .9, 2   # designs per cycle / rolls of a race / share of chance gains a raced edit must exceed / edits kept per cycle


class Small:
    def __init__(self, tk, cycle, host, raw, sealed_raw, notes, leaks=None):
        """`raw`: runs of the present harness on the search part, `sealed_raw`: on the sealed part, both as the runner wrote them"""
        self.tk, self.c, self.host, self.raw, self.sealed, self.notes = tk, cycle, host, raw, sealed_raw, notes
        self.d, self.leaks = tk.d / f"cycle{cycle}" / "small", leaks or (lambda texts: "")
        self.d.mkdir(parents=True, exist_ok=True)
        _, self.root0 = HN.fitting(host, tk.d / "roots")
        self.cfg, self.forks = {"workers": I.WORKERS}, self.d / "forks.jsonl"
        self.f = self.d / "designs.json"
        self.designs = json.loads(self.f.read_text()) if self.f.exists() else {}

    def save(self):
        self.f.write_text(json.dumps(self.designs, ensure_ascii=False, indent=1))

    # ------------------------------------------------ 2b
    def moments(self) -> dict | None:
        """The states of failed runs from which the present harness still succeeds at times (milestones at 25, 50, 75 %, and 8 % where none of them does)"""
        f = self.d / "moments.json"
        if not f.exists():
            split = self.tk.split_of[self.tk.search[0]]
            f.write_text(json.dumps(P.mc_decisive(self.tk.bench, split, self.raw, self.root0, self.tk.client, self.forks, self.cfg, str(self.c))))
        dec = json.loads(f.read_text())
        s = dec["stats"]
        say(f"  [c{self.c}] milestones: {s['forks']} branches of {s['runs']} failed runs of sometimes solved tasks; {len(dec['cases'])} runs have a state from which it still succeeds; {s.get('v_by_point')}")
        return dec if len(dec["cases"]) >= P.MCV_MIN_CASES else None

    # ------------------------------------------------ 3a
    def design(self, dec):
        """Edits for these states, each written with the earlier ones in view so that they differ, and built until a dry replay shows that they act"""
        sg, evs = P.decisive_sig(dec), [json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))["events"] for r in self.raw]
        head = [e for x in evs for e in x if e["type"] == "task"]
        offered = {t["function"]["name"] for t in P.C.adapter(self.tk.bench).TOOLS}
        P.TOOLS_SEEN.clear()
        P.TOOLS_SEEN.update(offered)
        linter = P.B.Linter(sorted({str(e.get("instruction") or "") for e in head}), self.tk.search, offered | {e["tool"] for x in evs for e in x if e["type"] == "step"})
        split = self.tk.split_of[self.tk.search[0]]
        for j in range(DESIGNS):
            cid = f"c{self.c}s{j}"
            if cid in self.designs:
                continue
            row = {"id": cid, "name": "small edit", "built": False, "why": ""}
            try:
                prior = [d["cand"] for d in self.designs.values() if d.get("cand")]
                cand = P.sig_design(self.tk.client, self.tk.bench, sg, cid, self.root0, self.raw, self.d, None, prior=prior)
                row |= {"cand": {**cand, "_parent": str(cand.get("_parent", self.root0))}, "name": f"{cand['name']} ({cand['slot']})", "idea": f"{cand['hypothesis']} | {cand['mechanism']}"}
                b = P.build(self.tk.client, self.tk.bench, split, cand, self.root0, self.raw, self.d, linter, self.cfg)
                src = GD.code_file(b["root"], cand).read_text(encoding="utf-8")
                bad = self.leaks([n.value for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Constant) and isinstance(n.value, str)])
                if bad:
                    raise ValueError(bad)
                row |= {"built": True, "root": str(b["root"]), "touched": b["map"]["touched"], "of": b["map"]["n"],
                        "part": {"kind": "small", "id": cid, "slot": cand["slot"], "vname": cand["vname"], "on": HN.component(self.root0, cand["slot"]), "code": src}}
            except (ValueError, P.Reject) as e:
                row["why"] = str(getattr(e, "reason", e))[:300]
            self.designs[cid] = row
            self.save()
            say(f"  [c{self.c}] {cid}: " + (f"built, changes {row['touched']} of {row['of']} stored runs" if row["built"] else f"no working edit ({re.sub(r'[^ -~]', ' ', row['why'])[:60]})"))

    # ------------------------------------------------ 4a and 5
    def judge(self) -> list[dict]:
        """-> the parts that are accepted, the best first"""
        f = self.d / "accepted.json"
        if f.exists():
            return json.loads(f.read_text())
        built = {i: d for i, d in self.designs.items() if d["built"]}
        good: dict = {}
        if built and self.sealed:
            split = self.tk.split_of[self.tk.val[0]]
            got = P.fec_judge(self.tk.bench, split, self.sealed, [(i, Path(d["root"])) for i, d in built.items()], self.root0, self.tk.client, self.forks, self.cfg)
            for i, r in got["rows"].items():
                gain, solves = r["score"] - r["base"][0], r["solve"] - r["base"][1]
                ok = i in got["sel"]["passed"] and solves >= 0
                if ok:
                    good[i] = gain
                self.result(i, f"replayed on {got['runs']} unseen runs it changed {got['log'][i]['map']['touched']}; mean gain {gain:+.1%}, needed {r['need']:.1%}", ok)
            rest = [i for i in built if i not in got["rows"]]
            for i in rest:
                m = got["log"][i]["map"]
                say(f"  [c{self.c}] {i}: replays {m['coverage']:.0%} of the runs faithfully and changes {m['share']:.0%} of them, so it is raced in complete runs")
            if rest:
                good |= self.race(rest)
        order, out = sorted(good, key=lambda i: -good[i]), []
        for i in order:
            p = {**built[i]["part"], "gain": good[i]}
            if p["slot"] not in {q["slot"] for q in out} and len(out) < KEEP:
                out.append(p)
        f.write_text(json.dumps(out))
        return out

    def race(self, ids) -> dict:
        """Complete runs beside the present harness on the unseen tasks, up to RACE rolls; half of the edits drop out after each roll."""
        out, tasks, alive = self.d / "race.jsonl", sorted({r["task_id"] for r in self.sealed}), list(ids)

        def roll(x):
            with ROLLS:
                self.tk.runs(x, self.root0 if x == "now" else Path(self.designs[x]["root"]), tasks, k, out, f"v30_{self.tk.bench}_c{self.c}race")
        for k in range(RACE):
            with ThreadPoolExecutor(len(alive) + 1) as ex:
                list(ex.map(roll, ["now", *alive]))
            if k + 1 < RACE:
                alive = sorted(alive, key=lambda i: -mean(self.tk.rows(out, i), "ok"))[:max(1, math.ceil(len(alive) / 2))]
        ref, best = self.tk.raw(out, "now"), max(alive, key=lambda i: mean(self.tk.rows(out, i), "ok"))
        need = NC.threshold(ref, len(ids), RACE, extra=self.sealed, q=CHANCE, seed=SEED, arms=[r for i in ids for r in self.tk.raw(out, i)])
        now, good = mean(self.tk.rows(out, "now"), "ok"), {}
        for i in ids:
            gain = mean(self.tk.rows(out, i), "ok") - now
            ok = i == best and gain > need
            if ok:
                good[i] = gain
            self.result(i, f"complete runs on unseen tasks, {len(self.tk.rows(out, i))}: gain {gain:+.1%}, needed {need:.1%}" + ("" if i in alive else ", dropped on the way"), ok)
        return good

    def result(self, i, text, ok):
        d = self.designs[i]
        say(f"  [c{self.c}] {i}: {text}: {'accepted' if ok else 'rejected'}")
        self.notes.add(id=i, cycle=self.c, group="small", what="small edit", name=d["name"], idea=d.get("idea", "")[:300], result=text)

    def go(self) -> list[dict]:
        dec = self.moments()
        if dec is None:
            say(f"  [c{self.c}] too few such states: no small edit in this cycle")
            return []
        self.design(dec)
        for i, d in self.designs.items():
            if not d["built"]:
                self.notes.add(id=i, cycle=self.c, group="small", what="small edit", name=d["name"], idea=d.get("idea", "")[:300], result=f"not built: {d['why'][:200]}")
        return self.judge()
