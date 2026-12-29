"""The cycles (steps 1 to 6) and step 7."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import harness as HN
from pipeline.decide import Sealed
from pipeline.explore import ROLLS, Explore, Notebook
from pipeline.places import PAPERS, Leaks
from pipeline.small import Small
from pipeline.tasks import C, E, G, I, P, ROOT, TESTS, Tasks, mean, protocol, say

CYCLES, STEP1 = 2, 2   # cycles at most / rolls of a new harness on the search part before its runs are read


def step1(tk, cycle, host) -> list[dict]:
    """The runs of the present harness on the search part, as the runner wrote them: the stored ones of H0, new ones of every later harness"""
    if not host:
        return tk.h0(tk.search)
    out, root = tk.d / f"cycle{cycle}" / "step1.jsonl", HN.assemble(host, tk.d / "roots")
    out.parent.mkdir(parents=True, exist_ok=True)

    def roll(k):
        with ROLLS:
            tk.runs(HN.key(host), root, tk.search, k, out, f"v30_{tk.bench}_c{cycle}step1")
    with ThreadPoolExecutor(STEP1) as ex:
        list(ex.map(roll, range(STEP1)))
    return tk.raw(out, HN.key(host))


def unseen(tk, sealed: Sealed, host) -> list[dict]:
    """The runs of the present harness on the sealed part on which small edits are replayed"""
    raw = tk.h0(tk.sealed) if not host else tk.raw(sealed.out, HN.key(host))
    here = set(sealed.batches()[0][0])   # only tasks whose image stays on this machine
    return [r for r in raw if r["task_id"] in here]


def optimise(bench, ws):
    tk = Tasks(bench, ws)
    P.memo_search(bench)
    P.B.TAG, P.B.RESUME, P.MAX_LITERAL = "v30", True, G.MAX_LITERAL
    sealed, notes = Sealed(tk), Notebook(tk.d / "notebook.json")
    f = tk.d / "state.json"
    st = json.loads(f.read_text()) if f.exists() else {"cycle": 1, "host": [], "parts": [], "final": None}
    save = lambda: f.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    say(f"{bench}: {len(tk.search)} tasks to search on, {len(tk.sealed)} sealed; one model in every role: {I.MODEL}")
    while st["cycle"] <= CYCLES and not st["final"]:
        c, host = st["cycle"], st["host"]
        raw = step1(tk, c, host)
        rows = [tk.describe(r) for r in raw]
        k = tk.classes(rows)
        say(f"cycle {c}: {HN.name(host)}, {len(rows)} runs, {mean(rows, 'ok'):.1%} solved; never {len(k['never'])}, sometimes {len(k['sometimes'])}, always {len(k['always'])} tasks")
        leaks = Leaks(tk, [tk.describe(r) for r in tk.h0(tk.search)]) if bench == "terminal_bench2" else None
        left = unseen(tk, sealed, host)
        tk.references(raw + left, HN.assemble(host, tk.d / "roots"))
        papers = G.Papers(PAPERS, None)
        look = Explore(tk, c, host, rows, raw, notes, papers, leaks)
        papers.check = next(iter(look.places.values())).lint_text   # no query may name something from the tasks
        with ThreadPoolExecutor(2) as ex:
            big, little = ex.submit(look.go), ex.submit(Small(tk, c, host, raw, left, notes, leaks).go)
            big, little = big.result(), little.result()
        fits = lambda p: HN.fitting(HN.put(host, p), tk.d / "roots")[0]
        new = sealed.accept(host, [fits(p) for p in big])
        for p in big:
            x, now = sealed.seen[HN.key(fits(p))]["ok"], sealed.seen[HN.key(host)]["ok"]
            p["gain"] = x - now
            q = next(r for r in notes.rows if r["id"] == p["id"])
            notes.add(**{**q, "result": q["result"] + f"; on unseen tasks {p['gain']:+.0%}: {'accepted' if p['gain'] >= .03 - 1e-9 else 'rejected'}"})
        kept = [p for p in big if p["gain"] >= .03 - 1e-9]
        if little:   # the accepted small edits together with the accepted large one
            top = max(kept, key=lambda p: p["gain"], default=None)
            both = HN.put(host + little, top) if top else host + little   # a core goes on top of the components that are there
            if sealed.left() > 0 and HN.assemble(both, tk.d / "roots") is not None:
                t = sealed.table([both], new)
                new = max([new, both], key=lambda h: (round(t[HN.key(h)], 9), -len(h)))
        st["parts"] += little + kept
        st["host"], st["cycle"] = [{**p, "gain": next((q.get("gain") for q in st["parts"] if q["id"] == p["id"]), None)} for p in new], c + 1
        say(f"cycle {c} done: accepted {', '.join(p['id'] for p in kept + little) or 'nothing'}; the harness is now {HN.name(new)}; {sealed.left()} looks left; tokens {tk.client.used}")
        save()
    if not st["final"]:
        say("merge")
        h = sealed.merge(st["parts"], st["host"]) if st["parts"] else []
        h = sealed.prune(h) if h else h
        st["final"] = {"parts": h, "root": str(HN.assemble(h, tk.d / "roots")), "at": time.strftime("%F %T")}
        save()
    say(f"DONE search {bench}: {HN.name(st['final']['parts'])}, tokens {tk.client.used}")


def stored_tests(bench, ids) -> list[dict]:
    """The stored test runs of H0, every roll"""
    d, out = ROOT / "results" / ("tb2mid" if bench == "terminal_bench2" else "medium_luna6low"), []
    for f in ("h0", "rerun"):
        for r in I.rows_of(d / f"{f}_{bench}.jsonl"):
            m = re.fullmatch(rf"h0_{bench}_test(?:_r(\d+))?", str(r.get("run_tag")))
            if r["task_id"] in ids and (m or (f == "h0" and r.get("phase") == "test")):
                out.append({**r, "cand": "H0", "k": int(m[1]) if m and m[1] else 1})
    return out


def test(bench, ws, until=None):
    """Step 7: the frozen harness on the test tasks, under one lock of the settings; nothing goes back."""
    import fair_test as F
    d = Path(ws) / bench
    final = json.loads((d / "state.json").read_text())["final"]
    split, ids = protocol(bench)["test"]
    P.memo_search(bench)
    if not final["parts"]:
        return say(f"DONE test {bench}: the pipeline found nothing that holds; its harness is H0")
    root = Path(final["root"])
    say(f"{bench}: test of {HN.name(final['parts'])}, {TESTS[bench]} rolls of {len(ids)} tasks")
    from pipeline.tasks import alive
    import contextlib
    with contextlib.ExitStack() as st:
        for src in Tasks.searchers(root):
            st.enter_context(alive(src))
        F.Test(bench, split, ids, {"new": (root, None)}, I.Meter(I.MODEL), d / "fair", "v30f", I.WORKERS, say).run(TESTS[bench], TESTS[bench], until or time.time() + 10 ** 6)
    rows = F.rows_of(d / "fair" / "test.jsonl")
    ks = F.whole(rows, ["new"], ids)
    say(f"  new: {sum(F.share(rows, 'new', ks).values()) / len(ids):.1%} ({len(ks)} rolls)")
    old = stored_tests(bench, set(ids))
    say("  " + F.text("new", "H0, stored rolls", F.compare(rows + old, "new", "H0", ks, ks_b=range(1, 99)), None))
    say(f"DONE test {bench}")
