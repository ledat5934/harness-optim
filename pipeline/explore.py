"""Steps 2a.2, 3b, 4b, 4c, 4d: where nothing is known about what would help on the unsolved tasks, every group of components is tried with fresh programs,
measured again, and only then given depth.

  broad      FRESH programs per group, written without seeing each other; stored runs sort out search programs (4b) and final steps (4c); one roll each
  again      the best TOP of every group and the present harness get AGAIN new rolls; the value of a group comes from these alone
  depth      DEEP programs for the best two groups: two thirds fresh, one third revisions of leaders with at least SURE rolls
  winners    up to WINNERS programs whose estimate lies above the present harness; the sealed part decides about them (decide.py)
"""
from __future__ import annotations

import json
import os
import random
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import harness as HN
from pipeline import places as PL
from pipeline.tasks import G, SEED, Tasks, mean, say, shares
from baselines import b4_evolve as V

FRESH, TOP, AGAIN, DEEP, SURE, WINNERS = 4, 2, 2, 12, 3, 2
DRAFTS = {"search": 8, "answer": 4}   # written for these kinds, before stored runs choose
SHRINK = 25                           # runs whose weight the present harness has in an estimate
PAPER_CALLS, NOTES = 12, 60
WANT = {"core": ["This program must define `Loop`; it may define the other classes too.", "This program must define `Context`; it may define the other classes too.",
                 "This program must define `Memory`; it may define the other classes too.", "This program must define `Tools`; it may define the other classes too."]}
ROLLS = threading.BoundedSemaphore(int(os.environ.get("PIPE_MEASURE", "4")))   # programs in complete runs at the same time


class Notebook:
    """Every edit that was tried, over all cycles: what it was, how it was measured, why it was kept or dropped (step 5)."""

    def __init__(self, f: Path):
        self.f, self.lock = f, threading.Lock()
        self.rows = json.loads(f.read_text()) if f.exists() else []

    def add(self, **k):
        with self.lock:
            self.rows = [r for r in self.rows if r["id"] != k["id"]] + [k]
            self.f.write_text(json.dumps(self.rows, ensure_ascii=False, indent=1))

    def text(self, before=None, n=NOTES) -> str:
        """`before`: only what was tried in earlier cycles"""
        rows = [r for r in self.rows if before is None or r["cycle"] < before][-n:]
        return "\n".join(f"- [{r['what']}] {r['name']}: {r['result']}" for r in rows) or "None yet."

    def times(self, group) -> int:
        return sum(r["group"] == group for r in self.rows)


class Explore:
    def __init__(self, tk: Tasks, cycle: int, host: list[dict], rows, raw, notes: Notebook, papers, leaks=None, tag=""):
        """`rows`, `raw`: the runs of the present harness on the search part, described and as the runner wrote them"""
        self.tk, self.c, self.notes, self.papers, self.host = tk, cycle, notes, papers, host
        self.d = tk.d / f"cycle{cycle}"
        self.d.mkdir(parents=True, exist_ok=True)
        self.rows0, self.open, self.guards = rows, *tk.open_and_guards(rows, cycle)
        self.ids, self.out, self.lock = self.open + self.guards, self.d / "runs.jsonl", threading.RLock()
        self.f = self.d / "programs.json"
        self.programs = json.loads(self.f.read_text()) if self.f.exists() else {}
        self.ideas = self.programs.setdefault("ideas", {})
        _, self.root0 = HN.fitting(host, tk.d / "roots")
        self.places = {k: PL.Place(k, tk, host, self.root0, rows, self.d / k, leaks) for ks in PL.kinds(tk.bench).values() for k in ks}
        for p in self.places.values():
            p.raw0 = raw
        self.group = {k: g for g, ks in PL.kinds(tk.bench).items() for k in ks}

    # ------------------------------------------------ what is kept
    def save(self):
        with self.lock:
            self.f.write_text(json.dumps(self.programs, ensure_ascii=False, indent=1))

    def all(self, group=None) -> list[dict]:
        with self.lock:
            return [p for i, p in self.programs.items() if i != "ideas" and p and p.get("code") and (group is None or self.group[p["kind"]] == group)]

    def rolls(self, pid) -> int:
        have = {(r["task"], r["k"]) for r in self.tk.rows(self.out, pid)}
        return next(k for k in range(99) if any((t, k) not in have for t in self.ids))

    def run(self, pid, ks):
        """Complete rolls of a program, or of the present harness (`now`)"""
        root = self.root0 if pid == "now" else HN.fitting(self.places[self.programs[pid]["kind"]].harness(self.programs[pid]["code"], pid), self.tk.d / "roots")[1]

        def roll(k):
            with ROLLS:
                self.tk.runs(pid, root, self.ids, k, self.out, f"v30_{self.tk.bench}_c{self.c}")
        with ThreadPoolExecutor(len(ks)) as ex:
            list(ex.map(roll, ks))
        return self.rows(pid)

    def rows(self, pid, ks=None) -> list[dict]:
        return [r for r in self.tk.rows(self.out, pid) if r["task"] in self.ids and (ks is None or r["k"] in ks)]

    def est(self, pid) -> float:
        """The score, drawn toward the present harness by the weight of SHRINK runs"""
        rows, base = self.rows(pid), mean(self.rows("now"))
        return base + (mean(rows) - base) * len(rows) / (len(rows) + SHRINK)

    def line(self, rows) -> str:
        err = next((r["error"] for r in rows if r.get("error")), "")
        x = f"{mean(rows, 'ok'):.0%} of runs are right (score {mean(rows):.0%}: a wrong run counts up to a quarter for what it moved); {sum(r['steps'] or 0 for r in rows) / max(1, len(rows)):.0f} tool calls " \
            f"and {sum(r['calls'] for r in rows) / max(1, len(rows)):.1f} model calls of the harness's own programs per run; {len(rows)} runs of {len(shares(rows))} tasks"
        if rows and "met" in rows[0]:
            x += f"; the right answer was in what the agent could read in {sum(bool(r['at']) for r in rows) / len(rows):.0%} of the runs, a document with the evidence was listed in {sum(bool(r['met']) for r in rows) / len(rows):.0%}"
        bad = sum(bool(r["errors"] or r["error"]) for r in rows)
        return x + (f"; something raised in {bad / len(rows):.0%} of the runs" if bad else "") + (f"; first error: {err[:200]}" if err else "")

    # ------------------------------------------------ writers
    def chat(self, msgs, role, **k):
        return self.tk.client.chat(msgs, tag=f"b4:{self.tk.bench}:{role}", max_tokens=16000, **k)

    def think(self, kind, source, no, n, tried) -> list[dict]:
        """`n` ideas for programs of one kind, from the runs or from papers"""
        key = f"{kind}.{source}.{no}"
        with self.lock:
            if key in self.ideas:
                return self.ideas[key]
        pl, rng, read = self.places[kind], random.Random(f"{SEED}{self.c}{key}"), source == "papers"
        want = "It may use the model as often as the limits allow, or not at all."
        if kind in WANT:   # each component is thought about once per four programs
            i = {"runs": 0, "papers": 2}[source] + 2 * self.c
            want = " ".join(f"Program {j + 1}: {WANT[kind][(i + j) % 4]}" for j in range(n))
        msgs = [{"role": "user", "content": V.IDEA.format(
            place=pl.text, line=self.line(self.rows0), start=pl.start, tried=tried, wrong=pl.wrong([r for r in self.rows0 if r["task"] in self.open], rng, 3), n=n,
            how=V.FROM_PAPERS.format(calls=PAPER_CALLS) if read else V.FROM_RUNS, want=want)}]
        used, why, tools = 0, "", {"search_papers": self.papers.search_papers, "read_paper": self.papers.read_paper}
        for _ in range(PAPER_CALLS + 6):
            r = self.chat(msgs, "ideas", **({"tools": G.TOOLS} if read and used < PAPER_CALLS else {}))
            if r.tool_calls:
                msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": r.tool_calls})
                for tc in r.tool_calls:
                    used += 1
                    try:
                        t = tools[tc["function"]["name"]](**json.loads(tc["function"].get("arguments") or "{}"))
                    except Exception as e:  # noqa: BLE001
                        t = f"error: {type(e).__name__}: {str(e)[:200]}"
                    msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
                continue
            try:
                xs = V.objects(r.content, n)
                bad = next((w for x in xs for w in [pl.lint_text(" ".join(map(str, x.values())))] if w), "")
                if bad:
                    raise ValueError(f"the text must be general ({bad})")
                break
            except ValueError as e:
                why = str(e)[:300]
                msgs += [{"role": "assistant", "content": r.content or "(no text)"}, {"role": "user", "content": f"Not accepted: {why}. Answer again."}]
        else:
            say(f"  [c{self.c}] no ideas for {key}: {re.sub(r'[^ -~]', ' ', why)[:80]}")
            xs = []
        with self.lock:
            self.ideas[key] = [{**x, "from": source} for x in xs]
            self.save()
        return self.ideas[key]

    def writer(self, pl):
        return V.Search(self.tk.client, pl, None, 0, 0, SEED, self.papers, say)

    def fresh(self, pid, kind, idea, i) -> dict | None:
        """A program written from one idea; the writer sees the place, the present program and the idea only."""
        with self.lock:
            if pid in self.programs:
                return self.programs[pid]
        pl = self.places[kind]
        want = WANT[kind][(i + 2 * self.c) % 4] if kind in WANT else ""
        got = self.writer(pl).write([{"role": "user", "content": V.CODE.format(
            place=pl.text, line=self.line(self.rows0), start=pl.start, goal=V.GOAL, want=want, whole=pl.whole, fixed=pl.fixed, trial=pl.trial, idea=f"{idea['name']}\n{idea['program']}")}],
            random.Random(f"{SEED}{self.c}{pid}"), "coder")
        return self.keep(pid, got and {"id": pid, "kind": kind, "parent": None, "from": idea["from"], "name": idea["name"], "idea": f"{idea['fault']} | {idea['program']}", "code": got[0]})

    def keep(self, pid, p):
        with self.lock:
            self.programs[pid] = p or {}
            self.save()
        if not p:
            say(f"  [c{self.c}] {pid}: no working program")
        return p

    def revised(self, pid, up) -> dict | None:
        """A leader changed in one respect, with its own wrong runs and the results of earlier changes in view"""
        with self.lock:
            if pid in self.programs:
                return self.programs[pid]
        old, pl, rng = self.programs[up], self.places[self.programs[up]["kind"]], random.Random(f"{SEED}{self.c}{pid}")
        tried = [f"- {c['idea'][:500]}\n  result: score {mean(self.rows(c['id'])):.0%} (this program {mean(self.rows(up)):.0%})" for c in self.all() if c["parent"] == up and self.rows(c["id"])]
        got = self.writer(pl).write([{"role": "user", "content": V.CHANGE.format(
            place=pl.text, line=self.line(self.rows(up)), code=old["code"], tried="\n".join(tried[-8:]) or "None yet.", other="", wrong=pl.wrong(self.rows(up), rng, 3), keep=V.KEEP, goal=V.GOAL,
            whole=pl.whole)}], rng, "changer", old=old["code"])
        if got:
            f = {k: (re.search(rf"{k}:\s*(.*?)(?=\n[A-Z]{{4,}}:|\n```|\Z)", got[1], re.S) or ["", ""])[1].strip() for k in ("FAULT", "CHANGE")}
            got = {"id": pid, "kind": old["kind"], "parent": up, "from": "change", "name": (f["CHANGE"] or "change")[:80], "idea": f"{f['FAULT']} | {f['CHANGE']}", "code": got[0]}
        return self.keep(pid, got)

    # ------------------------------------------------ the phases
    def write_group(self, g, phase, n, tried) -> list[str]:
        """Writes the fresh programs of a group: half from the runs, half from papers; the kinds of the group share them. -> ids for complete runs"""
        ks, jobs = PL.kinds(self.tk.bench)[g], []
        for a, kind in enumerate(ks):
            m = DRAFTS.get(kind, 0) or n // len(ks)
            if phase != "broad":
                m = max(n // len(ks), DRAFTS.get(kind, 0) // 2)
            for s, source in enumerate(("runs", "papers")):
                for j in range(m // 2):
                    jobs.append((kind, source, s * 2 + j % 2, j, f"{phase}.{j // 2}"))
        need = sorted({(kind, source, no) for kind, source, _, _, no in jobs})
        with ThreadPoolExecutor(len(need)) as ex:
            ideas = dict(zip(need, ex.map(lambda x: self.think(x[0], x[1], x[2], 2, tried), need)))

        def one(job):
            kind, source, i, j, no = job
            xs = ideas[kind, source, no]
            pid = f"c{self.c}{phase[0]}{kind[0]}{source[0]}{j}"
            return (self.fresh(pid, kind, xs[j % 2], i) or {}).get("id") if len(xs) > j % 2 else None
        with ThreadPoolExecutor(len(jobs)) as ex:
            ids = [i for i in ex.map(one, jobs) if i]
        out = []
        for kind in ks:
            mine = [i for i in ids if self.programs[i]["kind"] == kind]
            out += self.screened(kind, mine, max(1, n // len(ks))) if kind in DRAFTS else mine
        return out

    def screened(self, kind, ids, n) -> list[str]:
        """4b, 4c: the drafts on stored runs; the best `n` that do better there than what the harness has now go on."""
        pl = self.places[kind]
        for i in ids:   # one after another: their indexes are large
            p = self.programs[i]
            if "screen" not in p:
                s = pl.screen(p["code"])
                with self.lock:
                    p["screen"] = s
                    self.save()
                say(f"  [c{self.c}] {i} on stored runs: {s['score']:.3f}, now {s['base']:.3f}")
        good = sorted((i for i in ids if self.programs[i]["screen"]["score"] > self.programs[i]["screen"]["base"]), key=lambda i: -self.programs[i]["screen"]["score"])
        for i in set(ids) - set(good[:n]):
            self.note(i, f"on stored runs {self.programs[i]['screen']['score']:.2f} against {self.programs[i]['screen']['base']:.2f} of the present one; not run")
        return good[:n]

    def note(self, i, result):
        p = self.programs[i]
        self.notes.add(id=i, cycle=self.c, group=self.group[p["kind"]], what=p["kind"], name=p["name"], idea=p["idea"][:300], result=result)

    def once(self, ids):
        with ThreadPoolExecutor(max(1, len(ids) + 1)) as ex:
            fs = [ex.submit(self.run, i, [0]) for i in ["now", *ids]]
            for f in fs:
                f.result()
        for i in ids:
            say(f"  [c{self.c}] {i}: score {mean(self.rows(i, [0])):.1%}, solved {mean(self.rows(i, [0]), 'ok'):.1%}; now {mean(self.rows('now', [0])):.1%}, {mean(self.rows('now', [0]), 'ok'):.1%}")

    def order(self) -> list[str]:
        """Groups by the cheap signals; after the first cycle the least tried group comes first."""
        s = self.tk.signals(self.rows0)
        say(f"  [c{self.c}] signals: " + ", ".join(f"{g} {v:.2f}" for g, v in s.items()))
        return sorted(s, key=lambda g: (self.notes.times(g) if self.c > 1 else 0, -s[g]))

    def go(self) -> list[dict]:
        """-> the parts that go to the sealed part, the best first"""
        done = self.d / "winners.json"
        if done.exists():
            return json.loads(done.read_text())
        groups, tried = self.order(), self.notes.text(before=self.c)
        say(f"  [c{self.c}] {len(self.open)} open tasks and {len(self.guards)} guards; groups in the order {' '.join(groups)}")
        with ThreadPoolExecutor(len(groups)) as ex:
            broad = dict(zip(groups, ex.map(lambda g: self.write_group(g, "broad", FRESH, tried), groups)))
        self.once([i for g in groups for i in broad[g]])
        # again: only these rolls say what a group is worth
        top = {g: sorted(broad[g], key=lambda i: -mean(self.rows(i, [0])))[:TOP] for g in groups}
        ks = list(range(1, 1 + AGAIN))
        with ThreadPoolExecutor(1 + sum(map(len, top.values()))) as ex:
            list(ex.map(lambda i: self.run(i, ks), ["now", *(i for g in groups for i in top[g])]))
        now = mean(self.rows("now", ks))
        value = {g: max((mean(self.rows(i, ks)) - now for i in top[g]), default=-1.0) for g in groups}
        say(f"  [c{self.c}] measured again: now {now:.1%}; " + ", ".join(f"{g} {v:+.1%}" for g, v in value.items()))
        best = sorted(groups, key=lambda g: (-round(value[g], 4), groups.index(g)))[:2]
        for i in (i for g in groups for i in broad[g]):
            self.result(i)
        # depth
        tried = self.notes.text()
        fresh, change = DEEP // 3, DEEP // 6   # per group: 4 and 2

        def deep(g):
            lead = sorted((i for i in broad[g] if self.rolls(i) >= SURE), key=lambda i: -self.est(i))
            with ThreadPoolExecutor(1 + change) as ex:
                a = ex.submit(self.write_group, g, "deep", fresh, tried)
                b = [ex.submit(self.revised, f"c{self.c}r{g}{j}", lead[j % len(lead)]) for j in range(change)] if lead else []
                return a.result() + [p["id"] for x in b for p in [x.result()] if p]
        with ThreadPoolExecutor(2) as ex:
            more = [i for x in ex.map(deep, best) for i in x]
        with ThreadPoolExecutor(max(1, len(more))) as ex:
            list(ex.map(lambda i: self.run(i, [0]), more))
        for _ in range(20):   # nobody goes on with fewer than SURE rolls
            lead = sorted((p["id"] for p in self.all() if self.rows(p["id"])), key=lambda i: -self.est(i))[:WINNERS + 2]
            need = [i for i in lead if self.rolls(i) < SURE]
            if not need:
                break
            with ThreadPoolExecutor(len(need) + 1) as ex:
                list(ex.map(lambda i: self.run(i, range(self.rolls(i), SURE)), need))
        for i in more:
            self.result(i)
        now, won = mean(self.rows("now")), []
        for i in lead:
            say(f"  [c{self.c}] {i} ({self.programs[i]['from']}): estimate {self.est(i):.1%} against {now:.1%}; solved {mean(self.rows(i), 'ok'):.1%} against {mean(self.rows('now'), 'ok'):.1%}, {self.rolls(i)} rolls")
            if self.est(i) > now and len(won) < WINNERS:
                p = self.programs[i]
                won.append({"kind": p["kind"], "id": i, "code": p["code"]})
        done.write_text(json.dumps(won))
        return won

    def result(self, i):
        rows, now = self.rows(i), self.rows("now")
        self.note(i, f"score {mean(rows):.0%} and {mean(rows, 'ok'):.0%} solved in {len(rows)} runs; the harness without it {mean(now):.0%} and {mean(now, 'ok'):.0%}")
