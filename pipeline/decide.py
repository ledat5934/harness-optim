"""Steps 5 and 6: complete runs on the sealed part, which no designer sees; the merge of everything that was accepted; pruning with fresh runs."""
from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

from pipeline import harness as HN
from pipeline.explore import ROLLS
from pipeline.tasks import mean, say

ROLLS_EACH, GAIN, LOOKS = 4, 0.03, 8   # rolls of a version / share of solved tasks a large edit must add / versions the sealed part may judge in all
PULLED = int(os.environ.get("PIPE_PULLED", "2"))   # Terminal-Bench 2: tasks whose images are fetched together and removed again afterwards


class Sealed:
    def __init__(self, tk):
        self.tk, self.f, self.out = tk, tk.d / "looks.json", tk.d / "sealed.jsonl"
        self.seen = json.loads(self.f.read_text()) if self.f.exists() else {}

    def left(self) -> int:
        return LOOKS - sum(x["look"] for x in self.seen.values())

    def batches(self) -> list[tuple[list, bool]]:
        """(tasks, are their images fetched for this only?)"""
        if self.tk.bench != "terminal_bench2":
            return [(self.tk.sealed, False)]
        f = self.tk.d / "here.json"   # fixed once: images that were here before stay
        if not f.exists():
            have = self.tk.images()
            f.write_text(json.dumps([t for t in self.tk.sealed if self.tk.image(t) in have]))
        here = json.loads(f.read_text())
        away = [t for t in self.tk.sealed if t not in here]
        return [(here, False)] + [(away[i:i + PULLED], True) for i in range(0, len(away), PULLED)]

    def rolls(self, hs: dict, out, ks, tag):
        """`ks` rolls of every harness, side by side"""
        roots = {n: HN.assemble(h, self.tk.d / "roots") for n, h in hs.items()}
        for tasks, fetched in self.batches():
            have = {(r["cand"], r["k"], r["task_id"]) for r in self.tk.raw(out)}
            todo = [(n, k) for k in ks for n in hs if any((n, k, t) not in have for t in tasks)]
            if not todo:
                continue

            def one(x):
                with ROLLS:
                    self.tk.runs(x[0], roots[x[0]], tasks, x[1], out, f"v30_{self.tk.bench}_{tag}")
            with ThreadPoolExecutor(len(todo)) as ex:
                list(ex.map(one, todo))
            if fetched:
                for t in tasks:
                    subprocess.run(["docker", "rmi", self.tk.image(t)], capture_output=True)
        return {n: [r for r in self.tk.rows(out, n) if r["k"] in ks] for n in hs}

    def table(self, hs: list[list[dict]], base: list[dict]) -> dict:
        """{key: share of solved tasks} of these harnesses, measured beside `base`; every new one uses up a look"""
        hs = {HN.key(h): h for h in [base, *hs] if HN.assemble(h, self.tk.d / "roots") is not None}
        rows = self.rolls(hs, self.out, range(ROLLS_EACH), "sealed")
        for n, h in hs.items():
            new = n not in self.seen
            self.seen[n] = {"name": HN.name(h), "ok": mean(rows[n], "ok"), "score": mean(rows[n]), "look": self.seen[n]["look"] if not new else n != HN.key(base), "parts": h}
            say(f"  sealed part: {HN.name(h)} solves {self.seen[n]['ok']:.1%} ({len(rows[n])} runs)")
        self.f.write_text(json.dumps(self.seen, ensure_ascii=False))
        return {n: self.seen[n]["ok"] for n in hs}

    def accept(self, base, new: list[list[dict]]) -> list[dict]:
        """Step 5 for large edits: the best version that solves at least GAIN more than the present harness, or the present harness"""
        t = self.table(new, base)
        good = [h for h in new if t.get(HN.key(h), 0) >= t[HN.key(base)] + GAIN - 1e-9]
        return max(good, key=lambda h: (round(t[HN.key(h)], 9), -len(h)), default=base)

    def merge(self, parts: list[dict], base) -> list[dict]:
        """Step 6: every combination of the accepted parts, as far as the looks reach (those whose parts gained most alone first), with H0 in the table"""
        hs = [h for h in HN.subsets(parts) if HN.key(h) not in self.seen and HN.assemble(h, self.tk.d / "roots") is not None]
        hs = sorted(hs, key=lambda h: -sum(p.get("gain") or 0 for p in h))[:max(0, self.left())]
        if hs:
            self.table(hs, base)
        ids = {p["id"] for p in parts}
        table = [x for x in self.seen.values() if {p["id"] for p in x["parts"]} <= ids]   # what holds a rejected part is not in it
        for x in sorted(table, key=lambda x: -x["ok"]):
            say(f"  {x['name']}: {x['ok']:.1%}")
        return max(table, key=lambda x: (round(x["ok"], 9), -len(x["parts"])))["parts"]

    def prune(self, h: list[dict]) -> list[dict]:
        """Fresh runs of the harness and of each version with one thing less; what brings nothing goes, one thing at a time."""
        for n in range(6):
            less = [(w, g) for w, g in HN.smaller(h) if HN.assemble(g, self.tk.d / "roots") is not None]
            if not less:
                break
            rows = self.rolls({HN.key(g): g for g in [h, *(g for _, g in less)]}, self.tk.d / f"prune{n}.jsonl", range(ROLLS_EACH), f"prune{n}")
            me, ok = rows[HN.key(h)], []
            say(f"  pruning {n + 1}: {HN.name(h)} solves {mean(me, 'ok'):.1%}, score {mean(me):.1%}")
            for w, g in less:
                x = rows[HN.key(g)]
                say(f"    without {w}: {mean(x, 'ok'):.1%}, score {mean(x):.1%}")
                if mean(x, "ok") >= mean(me, "ok") - 1e-9 and mean(x) >= mean(me) - 1e-9:
                    ok.append((mean(x, "ok"), mean(x), w, g))
            if not ok:
                break
            _, _, w, h = max(ok, key=lambda x: x[:2])
            say(f"    {w} is taken out")
        return h
