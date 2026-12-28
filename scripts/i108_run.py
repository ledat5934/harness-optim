"""I-108: the small-step search (baselines/b4_evolve.py) for a program that accompanies the whole run (baselines/b4_beside.py), on Terminal-Bench 2, one
model in every role, from H0. Rules: docs/ideas_backlog.md. New against I-106, all of it in the pipeline:

  tasks    the training tasks are grouped by how often the pipeline's earlier training runs solved them and how many checks they passed. The search runs where
           a change can show (sometimes solved, or never solved but partly passed) plus a few that are always solved. The other training tasks are never
           shown to a designer and serve the choice together with the validation tasks; those where no run passed any check are left out.
  score    in the search a wrong run counts for the checks it passed beyond those that pass on the untouched state (weight 1 - SOLVED); the choice counts solved runs only
  checks   the designers read which checks of a TRAINING run failed and why; no program may contain names from them or from the tasks
  pairs    a wrong run is shown next to a right run of the same program on the same task, where there is one

  python scripts/i108_run.py start      groups the tasks and grades every untouched state once (no model call)
  python scripts/i108_run.py search     until I108_UNTIL (UTC, "2026-12-27T22:30")
  python scripts/i108_run.py choose     finalists in H0 and in the main pipeline's harness on tasks no designer has seen -> final.json
  python scripts/i108_run.py test       the new version on the official test tasks, once
Task ids and texts are never printed.
"""
from __future__ import annotations

import ast
import collections
import contextlib
import datetime
import fcntl
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
os.environ.setdefault("I106_WS", str(Path(__file__).resolve().parents[1] / "results" / "i108"))

import i106_run as R  # noqa: E402
import fair_test as F  # noqa: E402

BS, C, E, G, H, I, L, N, P, V = R.BS, R.C, R.E, R.G, R.H, R.I, R.L, R.N, R.P, R.V
BENCH, WS, SEED = "terminal_bench2", R.WS, 108
SEEDS, STEPS, TOGETHER = int(os.environ.get("I108_SEEDS", "16")), int(os.environ.get("I108_STEPS", "120")), int(os.environ.get("I108_TOGETHER", "13"))
SOLVED = 0.75                      # weight of a solved run in the score of the search
SURE = 0.8                         # solved at least this often by earlier versions: nothing to gain there
GUARDS, UNSEEN = 4, 5              # always-solved tasks in the search / open tasks kept away from the designers
LEADERS, FINALISTS, KEPT, VAL_ROLLS, TEST_ROLLS = 6, 3, 2, 4, 8
STAY = 2                           # versions besides the main one that get the second half of the rolls in the choice
ALPHA, LEAST = 0.025, 3           # the test: one-sided level; rolls that are made whatever the time
AHEAD = [("main", 0), ("H0", 0), ("main", 1), ("H0", 1), ("main", 2), ("main", 3)]
V.ROUNDS, V.LEAD, V.MARGIN = 3, 0.05, 0.05
V.Search.later = 4                 # after the first 16 steps every 4th writes a new program (ideas from papers), the others change measured ones
SETTLED = (5, 10)                  # programs / runs after which a task on which every run ended the same tells programs apart no more
R.MOST = 6
say = R.say


def counts(info) -> tuple[int, int]:
    t = (info or {}).get("tests") or {}
    p = t.get("passed", 0)
    return p, p + t.get("failed", 0) + t.get("error", 0) + t.get("errors", 0)


WORD = re.compile(r"(?<![\w/.\-])[A-Za-z][\w.]*[A-Za-z0-9_](?![\w/])")


def idents(s: str) -> set[str]:
    """Words that look like code: with an underscore, a dot inside, a capital inside or a digit."""
    return {w.lower() for w in WORD.findall(s) if re.search(r"[a-z0-9]_|_[a-z0-9]|[A-Za-z]\.[a-z_]|[a-z][A-Z]|[A-Za-z]\d", w)}


CAPITALS = re.compile(r"(?<![\w/.\-])[A-Z][A-Za-z]*[A-Z][A-Za-z]*(?![\w/])")


def capitals(s: str) -> set[str]:
    """Words of three letters or more with at least two capitals: names of formats, programs and protocols, and words written in capitals for weight."""
    return {w.lower() for w in CAPITALS.findall(s) if len(w) >= 3}


def ordinary() -> set[str]:
    """Words that at least two of the papers read so far write in small letters."""
    n = collections.Counter()
    for f in Path(R.PAPERS).rglob("*"):
        if f.is_file():
            n.update(set(re.findall(r"(?<![\w/.\-])[a-z]{3,}(?![\w/])", f.read_text(encoding="utf-8", errors="replace"))))
    return {w for w, k in n.items() if k >= 2}


def large(t) -> bool:
    """Its grading fills the disk of this machine: such gradings go one at a time and hold up all the others, so the search and the choice leave the task out."""
    from benchmarks.terminal_bench2 import adapter as A
    return A.large(t)


def local() -> list[str]:
    """The training tasks whose image is on this machine."""
    from benchmarks.terminal_bench2 import adapter as A
    have = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"], capture_output=True, text=True).stdout.split()
    return sorted(t for t in C.protocol_tasks(BENCH, E.CFG[BENCH])["train"][1] if A.task_config(t)["environment"]["docker_image"] in have)


def earlier() -> dict:
    """{training task: [(solved, share of checks passed)]} over the stored training runs of the pipeline (H0 and every version it tried)."""
    ids, seen, out = set(local()), set(), collections.defaultdict(list)
    for f in (E.TB2 / f"h0_{BENCH}.jsonl", E.MAIN[BENCH][1], C.ROOT / f"results/i100/{BENCH}/R/runs.jsonl"):
        for r in I.rows_of(f):
            if r.get("task_id") in ids and not r.get("error") and E.BY_HAND not in str(r.get("root")) and r["trajectory_path"] not in seen:
                seen.add(r["trajectory_path"])
                p, n = counts((r.get("extra") or {}).get("eval_info"))
                out[r["task_id"]].append((bool(r["success"]), 1.0 if r["success"] else p / n if n else 0.0))
    return out


def start():
    from benchmarks.terminal_bench2.adapter import TB2Env
    f = WS / "start.json"
    old = json.loads(f.read_text()) if f.exists() else {}

    def grade(t):
        env = TB2Env(t)
        try:
            env.reset()
            return counts(env.evaluate()[1])
        finally:
            env.close()
    todo = [t for t in local() if t not in old]
    with ThreadPoolExecutor(6) as ex:
        for t, x in zip(todo, ex.map(grade, todo)):
            old[t] = x
            f.write_text(json.dumps(old))
    m, g, rng = (lambda x: sum(x) / len(x)), {"open": [], "sure": [], "closed": []}, random.Random(SEED)
    for t, v in earlier().items():
        s, p, (p0, n0) = m([a for a, _ in v]), m([b for _, b in v]), old[t]
        g["sure" if s >= SURE else "open" if s > 0 or p > (p0 / n0 if n0 else 0) + .02 else "closed"].append((s, p, t))
    away = lambda xs, n: {xs[int((j + rng.random()) * len(xs) / n)][2] for j in range(n)}   # spread over the range from never to nearly always
    op, su = sorted(g["open"]), sorted(g["sure"])
    hidden, guard = away(op, UNSEEN), away(su, GUARDS)
    inner = sorted([t for *_, t in op if t not in hidden] + list(guard))
    d = {"search": inner, "unseen": sorted(t for *_, t in op + su if t not in inner), "closed": sorted(t for *_, t in g["closed"])}
    (WS / "tasks.json").write_text(json.dumps(d))
    say(f"DONE start: { {k: len(v) for k, v in g.items()} }; search on {len(inner)} tasks ({len(op) - UNSEEN} open, {GUARDS} sure), {len(d['unseen'])} kept for the choice, {len(d['closed'])} not used; untouched states: "
        f"{sum(x[1] == 0 for x in old.values())} without counts, {sum(x[0] > 0 for x in old.values())} pass some checks")


class Place(R.Place):
    tag, mark, PAPER_CALLS, SAME = "i108", "of the score", 12, True

    def __init__(self, bench=BENCH, ws=WS, host=C.H0_ROOT):
        self.first = json.loads((WS / "start.json").read_text())
        super().__init__(bench, ws, host)
        self.ids = json.loads((WS / "tasks.json").read_text())["search"]
        self.size, self.no = len(self.ids), {t: i for i, t in enumerate(random.Random(SEED).sample(self.ids, len(self.ids)), 1)}
        self.names, self.rare, self.rare_names = self.particular(), set(), set()
        self.ids = [t for t in self.ids if not large(t)]
        self.size = len(self.ids)

    # ------------------------------------------------ the score
    def describe(self, r) -> dict:
        d = super().describe(r)
        p, n = counts((r.get("extra") or {}).get("eval_info"))
        p0, n0 = self.first.get(r["task_id"]) or (0, 0)
        s0 = p0 / n0 if n0 else 0.0
        part = 1.0 if d["ok"] else max(0.0, (p / n - s0) / (1 - s0)) if n and s0 < 1 else 0.0
        return {**d, "part": part, "score": SOLVED * d["ok"] + (1 - SOLVED) * part}

    def line(self, rows) -> str:
        return super().line(rows).replace(" of runs are right;", f" of runs are right (score {sum(V.shares(rows).values()) / max(1, len(V.shares(rows))):.0%}: a wrong run counts up to "
                                          f"{1 - SOLVED:.0%} for the checks it passed);", 1)

    known = (0.0, set())

    def settled(self) -> set:
        """Tasks that every run of every program so far solved, or none: they are run only for the programs that are close to the best."""
        if time.time() - self.known[0] < 30:
            return self.known[1]
        ok, who = collections.defaultdict(list), collections.defaultdict(set)
        for f in (self.d / "runs").glob("p*.jsonl"):
            for r in self.rows(f.stem):
                ok[r["task"]].append(bool(r["ok"]))
                who[r["task"]].add(f.stem)
        self.known = (time.time(), {t for t, x in ok.items() if len(set(x)) == 1 and len(who[t]) >= SETTLED[0] and len(x) >= SETTLED[1]})
        return self.known[1]

    def rows(self, i) -> list[dict]:
        return [r for r in super().rows(i) if r["task"] in self.ids]

    def ahead(self, i, code, n) -> list[dict]:
        """The next `n` rolls of a program, all at the same time."""
        full = self.rolls(i)
        ks = range(full, min(full + n, R.MOST))
        with ThreadPoolExecutor(max(1, len(ks))) as ex:
            list(ex.map(lambda k: N.episodes(self.bench, self.split, self.todo(i, k), self.root(code), self.client, f"{self.tag}_{self.bench}_{i}_{k}", self.file(i), i, k), ks))
        return self.rows(i)

    def halves(self, i):
        done = self.settled()
        return [t for t in self.ids if t not in done], [t for t in self.ids if t in done]

    def todo(self, i, k):
        ts = super().todo(i, k)
        if i == "p0" or k == 0:
            return ts
        done = self.settled()
        return [t for t in ts if t not in done]

    def count(self, rows) -> float:
        """Runs behind a measurement, as if the settled tasks had been run as often as the others."""
        done = self.settled()
        return sum(r["task"] not in done for r in rows) * len(self.ids) / max(1, len(self.ids) - len(done))

    # ------------------------------------------------ what the designers see
    def wrong(self, rows, rng, n) -> str:
        """Wrong runs of different tasks; next to the first that has one, a right run of the same program on the same task."""
        by = collections.defaultdict(list)
        for r in rng.sample(rows, len(rows)):
            by[r["task"]].append(r)
        bad = [t for t in by if any(not r["ok"] for r in by[t])]
        both = [t for t in bad if any(r["ok"] for r in by[t])]
        bad = both[:1] + [t for t in bad if t not in both[:1]]
        out = []
        for i, t in enumerate(bad[:n], 1):
            out.append(f"--- run {i}\n" + G.mask(L.show(next(r for r in by[t] if not r["ok"]), chars=12000)))
            if t in both[:1]:
                out.append(f"--- for comparison: another run of the same program on the same task as run {i}, which ended right\n" + G.mask(L.show(next(r for r in by[t] if r["ok"]), chars=8000)))
        return "\n\n".join(out) or "None."

    # ------------------------------------------------ nothing particular in a program
    def particular(self) -> set:
        """Names of files and paths that only one or two of the tasks mention."""
        from benchmarks.terminal_bench2 import adapter as A
        n = collections.Counter()
        for t in self.ids:
            x = (A.TASK_ROOT / t / "instruction.md").read_text(encoding="utf-8")
            n.update({w.rstrip(".") for w in re.findall(r"/[\w.\-]+(?:/[\w.\-]+)+|\b[\w\-]{3,}\.[A-Za-z]\w{0,6}\b", x)})
        return {w.lower() for w, k in n.items() if k <= 2 and len(w) >= 6}

    def learn_rare(self):
        """Code words that occur in the start's runs of only one or two tasks: a program that tells the agent about them is made for those tasks."""
        from benchmarks.terminal_bench2 import adapter as A
        by, caps = collections.defaultdict(set), collections.defaultdict(set)
        for t in self.ids:
            caps[t] |= capitals((A.TASK_ROOT / t / "instruction.md").read_text(encoding="utf-8"))
        for r in super().rows("p0"):
            x = L.show(r, chars=10 ** 7)
            by[r["task"]] |= idents(x)
            caps[r["task"]] |= capitals(x)
        few = lambda d: {w for w, k in collections.Counter(w for s in d.values() for w in s).items() if k <= 2}
        self.rare, self.rare_names = few(by), few(caps) - ordinary()

    def leaks(self, texts) -> str:
        checks = {m for r in list(self.seen.values()) for m in re.findall(r"check ([\w.\[\]:-]+) failed", r.get("objects") or "")}
        checks = {x.split("[")[0].split(".")[-1].lower() for x in checks}
        for s in texts:
            w = set(re.findall(r"/?[\w.\-]+(?:/[\w.\-]+)*", s.lower()))
            w |= {x.split("/")[-1] for x in w}
            hit = sorted((w & self.names) | (w & {c for c in checks if len(c) >= 8}) | (idents(s) & self.rare | set(re.findall(r"(?<![\w/.\-])[a-z]{3,}(?![\w/])", s.lower())) & self.rare_names if " " in s else set()))
            if hit:
                return f"it names something particular from the runs ({hit[0]}); say what holds for any task"
        return ""

    def lint_text(self, t):
        return super().lint_text(t) or self.leaks([t])

    def check(self, code) -> str:
        bad = super().check(code)
        if bad:
            return bad
        return self.leaks([n.value for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Constant) and isinstance(n.value, str)] + re.findall(r"#(.*)", code))


def search():
    os.environ["TB2_TRAIN_CHECKS"] = "1"
    place = Place()
    a = V.Archive(place, place.d / "archive.json")
    if "p0" not in a.programs:
        a.add({"id": "p0", "parent": None, "from": "start", "name": "nothing", "idea": "", "want": 0, "code": R.START})
    a.runs("p0", place.measure("p0", R.START, more=max(0, V.FULL - place.rolls("p0"))))
    say(f"  start: {place.line(a.rows['p0'])}")
    place.learn_rare()
    lead = lambda n: sorted((i for i in a.measured() if i != "p0"), key=lambda i: -a.est(i))[:n]
    find = V.Search(place.client, place, a, SEEDS, STEPS, SEED, G.Papers(R.PAPERS, place.lint_text), say)
    for i, p in list(a.programs.items()):   # written before a rule: its runs do not count any more
        why = i != "p0" and place.leaks([n.value for n in ast.walk(ast.parse(p["code"])) if isinstance(n, ast.Constant) and isinstance(n.value, str)])
        if not why:
            continue
        new = None
        if i in lead(LEADERS):   # one of the leaders: the words in question are taken out, and what comes of it is measured as a new program
            new = find.mended(i, why)
        place.file(i).exists() and place.file(i).rename(place.file(i).with_suffix(".refused.txt"))
        with a.lock:
            a.programs.pop(i)
            a.rows.pop(i, None)
        if new:
            a.add({**new, "id": f"{i}m"})
        say(f"  {i}: names something of one or two tasks only, taken out{', written again without it' if new else ''}")
    a.save()
    f = WS / "until"   # a time written there counts instead of the one in the environment
    until = datetime.datetime.fromisoformat(f.read_text().strip() if f.exists() else os.environ["I108_UNTIL"]).replace(tzinfo=datetime.timezone.utc).timestamp()
    with ThreadPoolExecutor(LEADERS) as ex:
        again = [ex.submit(find.raced, i) for i in a.programs if i.endswith("m")]
        find.run(TOGETHER, until)
        for f in again:
            say(f"  {f.result()}")
    for _ in range(LEADERS * R.MOST):
        need = [i for i in lead(LEADERS) if place.rolls(i) < R.MOST]
        if not need:
            break
        with ThreadPoolExecutor(TOGETHER) as ex:   # about half of the missing rolls at once, then a new look at who leads
            for i, rows in zip(need, ex.map(lambda i: place.ahead(i, a.programs[i]["code"], max(2, (R.MOST - place.rolls(i) + 1) // 2)), need)):
                a.runs(i, rows)
    for i in lead(LEADERS):
        say(f"  {i} from {a.programs[i]['parent']} ({a.programs[i]['from']}), level {a.level(i)}, estimate {a.est(i):.1%} against {a.est('p0'):.1%}: {place.line(a.rows[i])}")
    final = [i for i in lead(FINALISTS) if a.est(i) > a.est("p0")]
    (place.d / "final.json").write_text(json.dumps([{"id": i, "code": a.programs[i]["code"]} for i in final]))
    say(f"DONE search, {len(a.programs) - 1} programs, {sum(map(len, a.rows.values()))} runs, {len(final)} go on, tokens {place.client.used}")


def groups() -> list[tuple[str, list]]:
    """The tasks of the choice: training tasks no designer has seen, then the validation tasks in two parts (their images do not fit on the disk together)."""
    split, val = C.protocol_tasks(BENCH, E.CFG[BENCH])["val"]
    parts = [("train", json.loads((WS / "tasks.json").read_text())["unseen"]), (split, val[::2]), (split, val[1::2])]
    return [(s, [t for t in ids if not large(t) and t not in never_fits()]) for s, ids in parts]


def never_fits() -> set:
    """Tasks of the choice whose containers grow until the disk of this machine is full: at least five runs were ended for that, and more than came to
    a result. Left out for every version; settled once, before the versions that the search found are run."""
    f = WS / "left_out.json"
    if not f.exists():
        ended, done = collections.Counter(), collections.Counter()
        for r in I.rows_of(WS / "choice.jsonl"):
            if re.search(r"No such container|RWLayer|disk was full", str(r.get("error") or "")):
                ended[r["task_id"]] += 1
            elif not r.get("error"):
                done[r["task_id"]] += 1
        f.write_text(json.dumps(sorted(t for t, n in ended.items() if n >= 5 and n > done[t])))
    return set(json.loads(f.read_text()))


def drop(ids):
    from benchmarks.terminal_bench2 import adapter as A
    for t in ids:
        subprocess.run(["docker", "rmi", A.task_config(t)["environment"]["docker_image"]], capture_output=True)


@contextlib.contextmanager
def alone():
    """Held by `ahead` while it works; the choice waits here before it looks at the same runs."""
    with open(WS / "ahead.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def ahead():
    """The runs of the choice that do not depend on what the search finds: H0 and the harness of today on the unseen training tasks."""
    os.environ.pop("TB2_TRAIN_CHECKS", None)
    (split, ids), client = groups()[0], I.Meter(I.MODEL)
    with alone(), ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda x: N.episodes(BENCH, split, ids, {"H0": C.H0_ROOT, "main": E.current(BENCH)}[x[0]], client, f"i108v_{x[0]}_{x[1]}", WS / "choice.jsonl", *x), AHEAD))
    say(f"DONE ahead, tokens {client.used}")


def second():
    """What is missing of the first half (runs that a full disk broke off), then the second half of the choice on the training part, beside `choose`, which is then waiting for the last runs of the validation part: the same versions
    by the same rule. Prints counts only."""
    os.environ.pop("TB2_TRAIN_CHECKS", None)
    out, client, parts, half = WS / "choice.jsonl", I.Meter(I.MODEL), groups(), VAL_ROLLS // 2
    final = json.loads((WS / BENCH / "L" / "final.json").read_text())
    roots = {t["id"]: WS / "roots" / t["id"] for t in final} | {f"{t['id']} main": WS / "roots" / f"{t['id']}_main" for t in final[:KEPT]} | {"H0": C.H0_ROOT}

    def acc(a):
        rs = [r for r in H.clean(I.rows_of(out)) if r["cand"] == a and r["k"] < half]
        assert len(rs) == half * sum(len(ids) for _, ids in parts), "the first half is not complete"
        return sum(V.shares([{"task": r["task_id"], "ok": r["success"]} for r in rs]).values()) / len({r["task_id"] for r in rs})
    roots["main"] = E.current(BENCH)
    split, ids = parts[0]
    list(ThreadPoolExecutor(4).map(lambda x: N.episodes(BENCH, split, ids, roots[x[0]], client, f"i108v_{x[0]}_{x[1]}", out, *x), AHEAD[:4]))   # whatever is still missing of the first half
    good = sorted(roots_in_order(final), key=lambda a: -acc(a))[:STAY]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda x: N.episodes(BENCH, split, ids, roots[x[1]], client, f"i108v_{x[1].replace(' ', '_')}_{x[0]}", out, x[1], x[0]),
                    [(k, a) for k in range(half, VAL_ROLLS) for a in good]))
    say("DONE second")


def roots_in_order(final) -> list[str]:
    """The versions of the choice besides the main one, in the order `choose` lists them (it settles ties)"""
    return ["H0"] + [t["id"] for t in final] + [f"{t['id']} main" for t in final if t["id"] in [x["id"] for x in final][:KEPT]]


def choose():
    os.environ.pop("TB2_TRAIN_CHECKS", None)
    out, client, parts = WS / "choice.jsonl", I.Meter(I.MODEL), groups()
    final = json.loads((WS / BENCH / "L" / "final.json").read_text())
    if not final:
        return say("DONE choose: no program beats the start")
    est, main = [t["id"] for t in final], E.current(BENCH)
    arms = {"H0": C.H0_ROOT, "main": main} | {t["id"]: BS.root_of(t["code"], WS / "roots" / t["id"], C.H0_ROOT) for t in final} | {
        f"{t['id']} main": BS.root_of(t["code"], WS / "roots" / f"{t['id']}_main", main) for t in final if t["id"] in est[:KEPT]}
    seen, half = set(parts[0][1]), VAL_ROLLS // 2

    def acc(a, keep=lambda t: True, below=VAL_ROLLS):
        rs = [r for r in H.clean(I.rows_of(out)) if r["cand"] == a and keep(r["task_id"]) and r["k"] < below]
        return sum(V.shares([{"task": r["task_id"], "ok": r["success"]} for r in rs]).values()) / max(1, len({r["task_id"] for r in rs}))

    def rolls(names, ks, parts, last=None):
        for split, ids in parts:
            def run(x):
                if split == "train" and x[::-1] in AHEAD:
                    with alone():
                        pass
                N.episodes(BENCH, split, ids, arms[x[1]], client, f"i108v_{x[1].replace(' ', '_')}_{x[0]}", out, x[1], x[0])
            with ThreadPoolExecutor(12) as ex:
                list(ex.map(run, [(k, a) for k in ks for a in names]))
            say(f"  choice: {split} part of {len(ids)} tasks, rolls {ks[0] + 1} to {ks[-1] + 1} of {len(names)} versions done")
            if split != "train" and ids != last:
                drop(ids)

    rolls(list(arms), range(half), parts, last=parts[-1][1])
    good = ["main"] + sorted((a for a in arms if a != "main"), key=lambda a: -acc(a, below=half))[:STAY]   # the others stop after half of the rolls
    rolls(good, range(half, VAL_ROLLS), parts[::-1])
    for a in sorted(arms, key=lambda a: (a not in good, -acc(a))):
        say(f"  {a}: {acc(a):.1%} (unseen training tasks {acc(a, lambda t: t in seen):.1%}, validation tasks {acc(a, lambda t: t not in seen):.1%}), {VAL_ROLLS if a in good else half} rolls")
    win = max(good, key=lambda a: (round(acc(a), 9), a == "main"))
    (WS / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    say(f"DONE choose, winner {win}, tokens {client.used}")


def new_version() -> dict:
    """The version the choice delivers; when it keeps the harness in use, the best new one of the choice is measured, and reported as not delivered."""
    won = json.loads((WS / "final.json").read_text())
    if won["id"] not in ("main", "H0"):
        return {**won, "delivered": True}
    rows = [r for r in H.clean(I.rows_of(WS / "choice.jsonl")) if r["cand"] not in ("main", "H0")]
    n, most = collections.Counter(r["cand"] for r in rows), collections.defaultdict(list)
    for r in rows:
        most[r["cand"]].append({"task": r["task_id"], "ok": r["success"]})
    full = [a for a in most if n[a] > .8 * max(n.values())]            # those that got all the rolls of the choice
    a = max(sorted(full), key=lambda a: (lambda v: sum(v) / len(v))(list(V.shares(most[a]).values())))
    return {"id": a, "root": str(WS / "roots" / a.replace(" ", "_")), "delivered": False}


def test():
    """The new version alone on the official test tasks, under one lock of the settings (scripts/fair_test.py); compared with the stored runs of the others."""
    os.environ.pop("TB2_TRAIN_CHECKS", None)
    os.environ["TB2_SEATS_FILE"] = str(WS / "seats_test")   # fewer containers at once than in the search: the stored runs had two or three, and a busy machine uses up a run's time
    split, ids = C.protocol_tasks(BENCH, E.CFG[BENCH])["test"]
    won, d = new_version(), WS / "fair"
    say(f"  measured: {won['id']}, " + ("delivered by the choice" if won["delivered"] else "the best new version of the choice, which kept the harness in use"))
    last = datetime.datetime.fromisoformat((WS / "test_until").read_text().strip()).replace(tzinfo=datetime.timezone.utc).timestamp()   # set before the first test run
    F.Test(BENCH, split, ids, {"new": (Path(won["root"]), None)}, I.Meter(I.MODEL), d, "i108f", I.WORKERS, say).run(TEST_ROLLS, LEAST, last)
    report(ids)
    say("DONE test")


def report(ids):
    """The registered comparison, once: the new runs against the stored runs of the harness in use and of H0."""
    rows, tb2 = F.rows_of(WS / "fair" / "test.jsonl"), C.ROOT / "results" / "tb2mid"
    ks = F.whole(rows, ["new"], ids)
    rows += [{"cand": "main", "k": k, "task_id": t, "success": ok} for t, v in N.control(BENCH).items() for k, ok in enumerate(v)]
    for f in ("h0", "rerun"):
        for r in I.rows_of(tb2 / f"{f}_{BENCH}.jsonl"):
            m = re.fullmatch(rf"h0_{BENCH}_test(?:_r(\d+))?", str(r.get("run_tag")))
            if m or (f == "h0" and r.get("phase") == "test"):
                rows.append({**r, "cand": "H0", "k": int(m[1]) if m and m[1] else 1})
    say(f"  new: {len(ks)} rolls of {len(ids)} test tasks, {sum(F.share(rows, 'new', ks).values()) / len(ids):.1%}")
    for b, ks_b, what in (("main", range(99), "harness in use, 8 stored rolls"), ("H0", range(1, 6), "H0, its 5 rolls of the table"), ("H0", range(1, 99), "H0, all stored rolls")):
        say("  " + F.text("new", what, F.compare(rows, "new", b, ks, ks_b=ks_b), ALPHA if b == "main" else None))


if __name__ == "__main__":
    cmd = sys.argv[1]
    (WS / BENCH).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sys.stdout = open(WS / f"{cmd}.log", "a", buffering=1)  # what the runs print holds task ids: into a file that is never shown
    {"start": start, "search": search, "ahead": ahead, "second": second, "choose": choose, "test": test}[cmd]()
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
