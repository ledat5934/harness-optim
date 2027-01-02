"""I-105 SMALL STEPS: a search for one part of the harness when every role is played by the same small model that does the tasks.

One long session in which a small model investigates, designs, programs and learns from its trials did not work: it rewrote its program at every trial and
used almost none of what the interface lets a program do. Here every call has one short job and a clean context, and the search itself remembers:

  ideas    sees wrong runs (or reads papers) and what was already tried, and names several different programs
  coder    writes one of them, sees what it did on stored inputs, corrects it
  changer  sees wrong runs of ONE measured program and the changes that were tried on it, and changes passages of it; the rest must stay

The part that was found before and works (the `place` holds it) cannot be lost: its prepared data is fixed and every line of descent starts from it.

What a program uses of the interface is measured while it runs (`level`). The best program of every level is kept, and first ideas are asked for each level
in turn: a small designer left alone stays where the interface is used least. The pipeline does not know which level is best; the runs say it.

Programs are measured in complete runs, in stages: half of the tasks, all of them, more rolls for those that lead. Scores are differences to the
starting program on the same tasks, pulled towards the parent's score while there are few runs, so that a lucky program does not become everyone's parent.
"""
from __future__ import annotations

import difflib
import json
import random
import re
import threading
import time
from pathlib import Path

ROUNDS = 4          # answers of a coder for one program
KEEP = 0.6          # share of its parent that a changed program must still contain
SHRINK = 25         # runs that weigh as much as the prior
MARGIN, LEAD = 0.08, 0.02   # a program goes on after the first half / gets another roll if it is no further below the best one of its level
FULL = 4            # rolls of a program that is changed further
IDEAS = 4           # programs named in one call
PER_IDEA_TABLE = 60


# A place also says what a coder must hand in (`whole`), what stays as it is (`fixed`, may be empty) and on what a new program is tried (`trial`).


class NoIdeas(RuntimeError):
    pass


# ---------------------------------------------------------------- what is known about the programs
def shares(rows) -> dict:
    """{task: share of right runs, or the mean score where the place gives its runs one}"""
    by: dict = {}
    for r in rows:
        by.setdefault(r["task"], []).append(float(r.get("score", r["ok"])))
    return {t: sum(v) / len(v) for t, v in by.items()}


class Archive:
    """programs: id -> {"id", "parent", "from", "idea", "code", "want"}; runs: id -> rows {"task", "k", "ok", "at", ...} (from the place)."""

    def __init__(self, place, file: Path):
        self.place, self.file, self.lock = place, file, threading.RLock()
        d = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"programs": {}, "ideas": {}, "steps": {}}
        self.programs, self.ideas, self.steps = d["programs"], d["ideas"], d["steps"]
        self.rows = {i: place.rows(i) for i in self.programs}

    def save(self):
        with self.lock:
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"programs": self.programs, "ideas": self.ideas, "steps": self.steps}, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.rename(self.file)

    def add(self, p: dict):
        with self.lock:
            self.programs[p["id"]] = p
            self.rows.setdefault(p["id"], [])
            self.save()

    def runs(self, i, rows):
        with self.lock:
            self.rows[i] = rows

    # -------------------------------------------------------- scores
    def share(self, i) -> dict:
        return shares(self.rows.get(i, []))

    def raw(self, i) -> float:
        """The starting program's share of right runs plus the mean difference to it on the tasks both have run."""
        s, p = self.share("p0"), self.share(i)
        both = [t for t in p if t in s]
        n = len(s) if getattr(self.place, "SAME", False) else len(both)   # SAME: a task left out is one where no program differs
        return sum(s.values()) / max(1, len(s)) + (sum(p[t] - s[t] for t in both) / n if both else 0.0)

    def est(self, i) -> float:
        if i == "p0":
            return self.raw(i)
        n, up = getattr(self.place, "count", len)(self.rows.get(i, [])), self.programs[i].get("parent") or "p0"
        prior = self.est(up) if up in self.programs else self.raw("p0")
        return prior + n / (n + SHRINK) * (self.raw(i) - prior)

    def level(self, i) -> int:
        return self.place.level(self.rows[i]) if self.rows.get(i) else -1

    def measured(self) -> list[str]:
        return [i for i in self.programs if self.rows.get(i)]

    def best(self, ids=None, but=()) -> str | None:
        ids = [i for i in (self.measured() if ids is None else ids) if i not in but]
        return max(ids, key=lambda i: (round(self.est(i), 9), i == "p0"), default=None)

    def elites(self) -> dict:
        by: dict = {}
        for i in self.measured():
            by.setdefault(self.level(i), []).append(i)
        return {v: self.best(x) for v, x in sorted(by.items())}

    def bar(self, i) -> float:
        """What a new program is held against: the best other program of its level; where there is none, somewhat less than the start."""
        rival = self.best([j for j in self.measured() if j != i and self.level(j) == self.level(i)])
        return self.est(rival) if rival else self.raw("p0") - 0.15

    def children(self, i):
        return [p for p in self.programs.values() if p.get("parent") == i]

    def parent(self, rng) -> str:
        """Half of the time the best program, otherwise the best of a random level or one of the six best; many children without a gain make
        a program less attractive."""
        with self.lock:
            tired = lambda i: self.est(i) - 0.01 * sum(self.est(c["id"]) <= self.est(i) for c in self.children(i) if self.rows.get(c["id"]))
            top, x = sorted(self.measured(), key=lambda i: -tired(i)), rng.random()
            return top[0] if x < .5 else rng.choice(sorted(self.elites().values())) if x < .8 else rng.choice(top[:6])

    def gained(self, new, old) -> tuple[int, int]:
        a, b = self.share(new), self.share(old)
        return sum(a[t] > b[t] for t in a if t in b), sum(a[t] < b[t] for t in a if t in b)


# ---------------------------------------------------------------- the texts
HEAD = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. {place}
"""
GOAL = """The only goal is the share of runs that are right on tasks nobody has seen yet. Tokens and model calls cost nothing within the limits."""

IDEA = HEAD + """
## The program the pipeline has now ({line})
```python
{start}
```

## Programs that were tried
{tried}

## Some of its runs that ended wrong
{wrong}

## Your task
Name {n} different programs that could take its place. {how}
- They must differ from each other and from every program above in what they do, not in numbers or wording.
- {want}
- State each for any task this agent may get: nothing of the runs' content, no names of particular things, no benchmark.
- A programmer who has not seen these runs will write it from your description. Say completely what the program does, step by step: what it computes, what
  it asks the model and with which text, what it does with the reply, what it returns.
""" + GOAL + """
Answer with a JSON list of {n} objects {{"name": short name, "fault": what goes wrong in the runs and is answered by this program, "program": the description}}."""
FROM_RUNS = "Start from the runs: what would the program have had to do for them to end right?"
FROM_PAPERS = """You can search research papers and read them ({calls} calls in total). Look for published methods that answer the faults you see in the runs,
open the ones that fit, and take the programs from them. Queries must be general."""

CODE = HEAD + """
## The program the pipeline has now ({line})
```python
{start}
```

## The program you write
{idea}
{want}

Write {whole}{fixed}. You may keep what you need of the program above. Then the pipeline runs it on {trial} and shows you what it did. {goal}
Answer with one ```python block."""

CHANGE = HEAD + """
## The program ({line})
```python
{code}
```

## Changes that were tried on it
{tried}
{other}
## Some of its runs that ended wrong
{wrong}

## Your task
Find one fault that this program could have prevented, and change the program so that it does.
- Change passages; everything else must stay as it is. At least {keep:.0%} of the program must remain.
- The change must hold for any task this agent may get: nothing of the runs' content, no names of particular things, no benchmark.
- Not one of the changes above again.
{goal}
Answer in this form:
FAULT: what goes wrong in the runs, where in the program, and why
CHANGE: what the program does differently now
```python
{whole}, changed
```"""
MEND = HEAD + """
## The program
```python
{code}
```

## Your task
The pipeline does not accept it as it is: {why}. Rewrite only the passages in question, so that they hold for any task this agent may get; everything else
must stay as it is, word for word. Answer with {whole} in one ```python block."""
OTHER = """
## Another program, measured on the same tasks ({line}); it is right more often on {up} tasks and less often on {down}
```python
{code}
```
"""
SEEN = """The pipeline ran your module on {trial}:
{dry}

{ask}"""
FAULTY = "It did not work. Correct it and answer with {whole} in one ```python block."
FINE = """Check every step against what you meant: does each one get the text it needs, does the model's reply contain what the next step reads, does the result help
the agent? If anything is wrong or can be done better, correct it and answer with {whole} in one ```python block. If it is as it should be, answer only: OK"""


def code_of(text: str) -> str:
    m = re.findall(r"^[ \t]*```(?:python|py)?[ \t]*\n(.*?)^[ \t]*```[ \t]*$", text or "", re.S | re.M)   # the end mark stands alone: a program may hold ``` in a string
    m = m or re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", text or "", re.S)
    return m[-1].strip("\n") + "\n" if m else ""


def kept(old: str, new: str) -> float:
    """Share of the old program (by its tokens) that is still in the new one, in order."""
    a, b = (re.findall(r"\w+|[^\w\s]", x) for x in (old, new))
    return sum(m.size for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / max(1, len(a))


def objects(text: str, n: int) -> list[dict]:
    a, b = (text or "").find("["), (text or "").rfind("]")
    xs = json.loads(text[a:b + 1], strict=False) if 0 <= a < b else None
    out = [{k: str(x[k]).strip() for k in ("name", "fault", "program")} for x in xs or [] if isinstance(x, dict) and all(str(x.get(k) or "").strip() for k in ("name", "fault", "program"))]
    if len(out) < n:
        raise ValueError(f"a JSON list of {n} objects with name, fault, program is needed")
    return out[:n]


class Search:
    def __init__(self, client, place, archive: Archive, seeds: int, steps: int, seed: int, papers=None, log=print):
        self.client, self.place, self.a, self.seeds, self.steps, self.seed = client, place, archive, seeds, steps, seed
        self.papers, self.log, self.locks, self.n = papers, log, {}, threading.Lock()
        self.mark = getattr(place, "mark", "right")

    def chat(self, msgs, role, **k):
        return self.client.chat(msgs, tag=f"b4:{self.place.bench}:{role}", max_tokens=16000, **k)

    # -------------------------------------------------------- ideas
    def tried(self) -> str:
        with self.a.lock:
            ids = [i for i in self.a.programs if i != "p0"][-PER_IDEA_TABLE:]
            rows = [f"- {self.a.programs[i]['name']}: " + (f"{self.a.raw(i):.0%} {self.mark}, {self.place.use(self.a.rows[i])}" if self.a.rows.get(i) else "not measured yet") for i in ids]
            named = {self.a.programs[i]["name"] for i in ids}
            rows += [f"- {x['name']}: not measured yet" for v in self.a.ideas.values() for x in v if x["name"] not in named]
        return "\n".join(rows[-PER_IDEA_TABLE:]) or "None yet."

    def idea(self, step: int) -> dict:
        """The idea of a first-phase step; ideas come in batches, every batch for one level, from runs and from papers in turn."""
        batch = step // IDEAS
        with self.n:
            lock = self.locks.setdefault(batch, threading.Lock())
        with lock:
            got = self.a.ideas.get(str(batch))
            if got is None:
                got = self.ask(batch)
                with self.a.lock:
                    self.a.ideas[str(batch)] = got
                    self.a.save()
        return got[step % IDEAS]

    def ask(self, batch: int) -> list[dict]:
        levels, rng = self.place.open_levels, random.Random(f"{self.seed}i{batch}")
        level, read = levels[batch % len(levels)], self.papers is not None and (batch // len(levels)) % 2 == 1
        how = FROM_PAPERS.format(calls=self.place.PAPER_CALLS) if read else FROM_RUNS
        msgs = [{"role": "user", "content": IDEA.format(
            place=self.place.text, line=self.place.line(self.a.rows["p0"]), start=self.place.shown(self.a.programs["p0"]["code"]), tried=self.tried(),
            wrong=self.place.wrong(self.a.rows["p0"], rng, 3), n=IDEAS, how=how, want=self.place.want(level))}]
        from baselines import b4_bigmove as G
        used, why = 0, ""
        for _ in range(self.place.PAPER_CALLS + 6):
            r = self.chat(msgs, "ideas", **({"tools": G.TOOLS} if read and used < self.place.PAPER_CALLS else {}))
            calls = r.tool_calls or []
            if calls:
                msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
                for tc in calls:
                    used += 1
                    try:
                        arg = json.loads(tc["function"].get("arguments") or "{}")
                        t = getattr(self.papers, {"search_papers": "search_papers", "read_paper": "read_paper"}[tc["function"]["name"]])(**arg)
                    except Exception as e:
                        t = f"error: {type(e).__name__}: {str(e)[:200]}"
                    msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
                continue
            try:
                xs = objects(r.content, IDEAS)
                bad = next((w for x in xs for w in [self.place.lint_text(" ".join(x.values()))] if w), "")
                if bad:
                    raise ValueError(f"the text must be general ({bad})")
                return [{**x, "level": level, "from": "papers" if read else "runs"} for x in xs]
            except ValueError as e:
                why = str(e)[:300]
                msgs += [{"role": "assistant", "content": r.content or "(no text)"}, {"role": "user", "content": f"Not accepted: {why}. Answer again."}]
        raise NoIdeas(why)

    # -------------------------------------------------------- programs
    def write(self, msgs, rng, role, old=None, level=None, keep=KEEP, once=False) -> tuple[str, str, str] | None:
        """-> (code, first answer, why the last version was refused); the last version that ran without a fault on stored inputs"""
        good, first, inputs, words = None, "", self.place.inputs(rng), {"whole": self.place.whole, "trial": self.place.trial}
        tried = refused = 0
        while tried < ROUNDS and refused <= ROUNDS:   # an answer that never ran does not use up a trial
            r = self.chat(msgs, role)
            text = r.content or ""
            first = first or text
            code = code_of(text)
            if not code:
                if good:  # OK
                    break
                ask = f"Answer with {self.place.whole} in one ```python block."
                refused += 1
            else:
                why, again = self.place.check(code), False
                if not why and old is not None and kept(old, code) < keep:
                    again = good is None   # it wrote another program and would hold on to it: asked anew
                    why = f"only {kept(old, code):.0%} of the program remains; at least {keep:.0%} must. Change passages and keep the rest."
                if why:
                    ask = f"Not accepted: {why}\nAnswer with {self.place.whole} in one ```python block."
                    print(f"  {role}: refused ({why[:300]})", flush=True)
                    refused += 1
                    if again:
                        msgs, first = msgs[:1], ""
                        continue
                else:
                    tried += 1
                    dry, fault, use = self.place.dry(code, inputs)
                    if not fault:
                        good = code
                        if once:
                            break
                    miss = "" if fault or level is None else self.place.misses(level, use)
                    ask = SEEN.format(dry=dry, trial=self.place.trial, ask=(miss + "\n" if miss else "") + (FAULTY if fault else FINE).format(**words))
            msgs += [{"role": "assistant", "content": text or "(no text)"}, {"role": "user", "content": ask}]
        return (good, first) if good else None

    def mended(self, i, why) -> dict | None:
        """The program without the passages that break a rule; it keeps its parent and is measured anew."""
        p = self.a.programs[i]
        got = self.write([{"role": "user", "content": MEND.format(place=self.place.text, code=self.place.shown(p["code"]), why=why, whole=self.place.whole)}],
                         random.Random(f"{self.seed}m{i}"), "mender", old=p["code"], keep=.9, once=True)
        return got and {**p, "code": got[0]}

    def seed_program(self, i, rng) -> dict | None:
        x = self.idea(i)
        want = self.place.want(x["level"])
        got = self.write([{"role": "user", "content": CODE.format(
            place=self.place.text, line=self.place.line(self.a.rows["p0"]), start=self.place.shown(self.a.programs["p0"]["code"]), goal=GOAL, want=want, whole=self.place.whole, fixed=self.place.fixed, trial=self.place.trial,
            idea=f"{x['name']}\n{x['program']}")}], rng, "coder", level=x["level"])
        return got and {"parent": "p0", "from": x["from"], "name": x["name"], "idea": f"{x['fault']} | {x['program']}", "want": x["level"], "code": got[0]}

    def changed_program(self, i, rng) -> dict | None:
        a = self.a
        up = a.parent(rng)
        with self.n:
            lock = self.locks.setdefault(up, threading.Lock())
        with lock:  # a program that others descend from is measured again first
            if self.place.rolls(up) < FULL:
                a.runs(up, self.place.measure(up, a.programs[up]["code"], more=1))
        with a.lock:
            tried = []
            for c in a.children(up):
                if a.rows.get(c["id"]) and c["from"] == "change":
                    w, l = a.gained(c["id"], up)
                    tried.append(f"- {c['idea'][:500]}\n  result: {a.raw(c['id']):.0%} {self.mark} (this program {a.raw(up):.0%}); better on {w} tasks, worse on {l}")
            other, rest = "", [j for j in a.measured() if j != up and j != a.programs[up].get("parent") and a.gained(j, up)[0] > 0]
            if rest and rng.random() < .5:
                j = max(rng.sample(rest, min(8, len(rest))), key=a.est)
                w, l = a.gained(j, up)
                other = OTHER.format(line=self.place.line(a.rows[j]), up=w, down=l, code=self.place.shown(a.programs[j]["code"], full=False))
            old = a.programs[up]["code"]
            prompt = CHANGE.format(place=self.place.text, line=self.place.line(a.rows[up]), code=self.place.shown(old), tried="\n".join(tried[-8:]) or "None yet.",
                                   other=other, wrong=self.place.wrong(a.rows[up], rng, 3), keep=KEEP, goal=GOAL, whole=self.place.whole)
        got = self.write([{"role": "user", "content": prompt}], rng, "changer", old=old)
        if not got:
            return None
        f = {k: (re.search(rf"{k}:\s*(.*?)(?=\n[A-Z]{{4,}}:|\n```|\Z)", got[1], re.S) or ["", ""])[1].strip() for k in ("FAULT", "CHANGE")}
        return {"parent": up, "from": "change", "name": (f["CHANGE"] or "change")[:80], "idea": f"{f['FAULT']} | {f['CHANGE']}", "want": None, "code": got[0], "saw": bool(other)}

    later = 0   # after the first phase every `later`-th step still writes a new program (0: none)

    def seed_no(self, i: int) -> int | None:
        """Which new program step `i` writes; None: it changes a measured one."""
        if i < self.seeds:
            return i
        return self.seeds + (i - self.seeds) // self.later if self.later and (i - self.seeds) % self.later == 0 else None

    def step(self, i: int):
        if str(i) in self.a.steps or (self.until and time.time() > self.until and f"p{i + 1}" not in self.a.programs):
            return
        rng, name = random.Random(f"{self.seed}s{i}"), f"p{i + 1}"
        if name in self.a.programs:  # interrupted while it was measured
            note = self.raced(name)
        else:
            try:
                new = self.seed_no(i)
                p = self.changed_program(i, rng) if new is None else self.seed_program(new, rng)
            except NoIdeas as e:
                p, note = None, f"no ideas: {e}"
            else:
                note = "no program"
            if p and any(x["code"].strip() == p["code"].strip() for x in list(self.a.programs.values())):
                note = "a program that exists"
            elif p:
                self.a.add({**p, "id": name})
                note = self.raced(name)
        with self.a.lock:
            self.a.steps[str(i)] = note
            self.a.save()
            b = self.a.best()
        self.log(f"  step {i}: {note}; best {b} {self.a.est(b):.1%} (measured {self.a.raw(b):.1%}, {len(self.a.rows[b])} runs)")

    def raced(self, i) -> str:
        try:
            return self.race(i)
        except RuntimeError as e:   # its runs could not be made, again and again: what was measured stands
            return f"{i} from {self.a.programs[i]['parent']}: stopped, {str(e)[:120]}"

    def race(self, i) -> str:
        a, code, part = self.a, self.a.programs[i]["code"], self.place.halves(i)
        a.runs(i, self.place.measure(i, code, tasks=part[0]))
        with a.lock:
            go = a.raw(i) >= a.bar(i) - MARGIN
        if go:
            a.runs(i, self.place.measure(i, code, tasks=part[1]))
            for _ in range(2):
                with a.lock:
                    more = a.raw(i) >= a.bar(i) - LEAD
                if not more:
                    break
                a.runs(i, self.place.measure(i, code, more=1))
        return f"{i} from {a.programs[i]['parent']} ({a.programs[i]['from']}), level {a.level(i)}: {a.raw(i):.1%}, {len(a.rows[i])} runs"

    until = None

    def run(self, at_once: int, until=None):
        """Steps are given out in order; several run at the same time and see what is finished by then. After `until` (a time) none is started."""
        from concurrent.futures import ThreadPoolExecutor
        self.until = until
        with ThreadPoolExecutor(at_once) as ex:
            for f in [ex.submit(self.step, i) for i in range(self.steps)]:
                f.result()
