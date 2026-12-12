"""B4 I-17 ORACLE: the training tasks' references localise where a failed run went wrong.

A training task of these benchmarks ships a reference that the harness never sees: BrowseComp-Plus lists the
documents that hold the answer and its evidence (gold and evidence documents, by id); AppWorld keeps the API calls
of the task's reference solution. The pipeline aligns each saved training run with its task's reference, step by
step (how far the run has got towards the reference), and gives every failed run a CATEGORY and a HURT STEP: what
went wrong and where. Only the pipeline reads these labels:
  - only training task ids are loaded (`refs` reads the ids it is given and no others: the caller passes the
    training split's ids; held-out and test ids are never passed);
  - a harness never sees a reference; a design is still a condition the harness checks on the running trajectory;
  - a design whose code holds a reference string (a document id, an API path of a reference solution) is refused
    (`leaks`).
Uses:
  1. `profile`: what went wrong in the failed runs a signature flags (category shares), shown to the designer;
  2. `timed`: oracle-timed actionability: in a flagged failed run the condition must first hold no later than the
     run's hurt step (one step later at most) with steps left, i.e. while the damage can still be prevented;
  3. `lookahead`: progress as a proxy outcome, for a cheap screen that forks a run at the divergence point for
     one (or a few) model calls (b4_diff.run_diff(lookahead=...)) and scores the progress the new steps make
     against the saved run's own steps from that point.
Progress (the proxy) is checked against outcomes on the current harness's own runs (`proxy_strength`) before it is
trusted: on BrowseComp-Plus H0 training runs, P(solved | an evidence document was opened) = 0.76 against 0.026
otherwise (B-0014).
"""
from __future__ import annotations

import json
import os
import random
import re
from collections import Counter
from pathlib import Path

ORACLE = os.environ.get("B4_ORACLE", "0") == "1"           # oracle-located states as a SIGBOOST source
LOOKAHEAD = int(os.environ.get("B4_ORACLE_LOOKAHEAD", "0"))  # model calls per lookahead fork (0: no lookahead)
# categories whose hurt step is a located state (A-0024: found_not_read first; read_not_solved when there are enough)
CATS = tuple(x.strip() for x in os.environ.get("B4_ORACLE_CATS", "found_not_read").split(",") if x.strip())
# A-0026 control: the same runs and number of states, each moved to a step drawn at random (no localisation)
PLACEBO = os.environ.get("B4_ORACLE_PLACEBO", "0") == "1"
SLACK = 1                                                   # steps after the hurt step at which acting still counts
MIN_LEFT = int(os.environ.get("B4_SIG_MIN_LEFT", "3"))     # as b4_signatures: steps left to act on

# categories: generic names, no task content
CATEGORIES = {
    "browsecomp_plus": {
        "not_found": "no document holding the answer or its evidence ever appeared in a search result",
        "found_not_read": "such a document appeared in a result list but was never opened",
        "read_not_solved": "such a document was opened, yet the final answer was wrong",
    },
    "appworld": {
        "missing_call": "the run never called an API that the task's reference solution calls",
        "calls_made_not_solved": "the run called every API the reference solution calls, yet the task failed",
    },
}
# what a task's reference is, and what the pipeline found at a located state (shown to the designer; generic)
REFERENCE = {
    "browsecomp_plus": "the documents that hold its answer and its evidence (by id)",
    "appworld": "the API calls of a reference solution",
}
STATE = {
    "found_not_read": "In the last result list above, the result at rank {rank} is a document that holds the answer or "
                      "its evidence. The run never opened it.",
    "read_not_solved": "By this point the run had opened a document that holds the answer or its evidence; its final "
                       "answer was still wrong.",
}
_DOCID = re.compile(r'"docid"\s*:\s*"([^"]+)"')
_APICALL = re.compile(r"\bapis\.(\w+)\.(\w+)\s*\(")
_SKIP_APPS = {"api_docs", "supervisor"}  # documentation and task bookkeeping: not the work itself


# ---------------------------------------------------------------- references (training ids only)
def bcp_refs(task_ids, files=None, decrypt=None) -> dict[str, dict]:
    """{task id: {"gold": [doc ids], "evidence": [doc ids]}} for exactly `task_ids`, read from the dataset shards.
    Only the document ids are decrypted; no question, answer or document text is kept."""
    import pyarrow.parquet as pq
    if decrypt is None:
        from benchmarks.browsecomp_plus.prepare_subset import _decrypt as decrypt
    if files is None:
        from benchmarks.browsecomp_plus.prepare_subset import DATA
        files = sorted((DATA / "dataset").glob("*.parquet"))
    ids, out = {str(t) for t in task_ids}, {}
    for f in files:
        pf = pq.ParquetFile(f)
        for g in range(pf.num_row_groups):
            for row in pf.read_row_group(g, columns=["query_id", "gold_docs", "evidence_docs"]).to_pylist():
                q = str(row["query_id"])
                if q in ids and q not in out:
                    out[q] = {k: sorted({decrypt(d["docid"]) for d in row.get(f"{k}_docs") or []})
                              for k in ("gold", "evidence")}
        if len(out) == len(ids):
            break
    return out


def _templates(root: Path) -> list[tuple[str, re.Pattern, str, str]]:
    """(method, path pattern, app, api) of every documented AppWorld API."""
    out = []
    for f in sorted((root / "data" / "api_docs" / "standard").glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for x in (d.values() if isinstance(d, dict) else d):
            if isinstance(x, dict) and x.get("path") and x.get("app_name") and x.get("api_name"):
                pat = re.compile("^" + re.sub(r"\\\{[^}]*\\\}", r"[^/]+", re.escape(str(x["path"]))) + "/?$")
                out.append((str(x.get("method") or "").upper(), pat, x["app_name"], x["api_name"]))
    return out


def aw_refs(task_ids, root=None) -> dict[str, dict]:
    """{task id: {"apis": ["app.api", ...]}} for exactly `task_ids`: the APIs the reference solution calls (by the
    documented method and path of each call it makes), apart from documentation and task bookkeeping."""
    root = Path(root or os.environ.get("APPWORLD_ROOT", "/root/appworld_root"))
    tmpl, out = _templates(root), {}
    for t in task_ids:
        f = root / "data" / "tasks" / str(t) / "ground_truth" / "api_calls.json"
        if not f.exists():
            continue
        try:
            calls = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        apis = set()
        for c in calls if isinstance(calls, list) else []:
            url, m = str(c.get("url") or ""), str(c.get("method") or "").upper()
            hit = next((f"{a}.{n}" for mm, p, a, n in tmpl if (not mm or mm == m) and p.match(url)), None)
            if hit and hit.split(".")[0] not in _SKIP_APPS:
                apis.add(hit)
        out[str(t)] = {"apis": sorted(apis)}
    return out


def refs(bench: str, task_ids, forbid=()) -> dict[str, dict]:
    """References of exactly `task_ids` (the caller passes training ids only); {} for a benchmark without them.
    `forbid`: the held-out and test ids of the split (ids only, nothing is read for them); asking for any of them
    raises (A-0025)."""
    bad = {str(t) for t in task_ids} & {str(t) for t in forbid}
    if bad:
        raise ValueError(f"references asked for {len(bad)} held-out or test task(s); only training tasks may be read")
    if bench == "browsecomp_plus":
        return bcp_refs(task_ids)
    if bench == "appworld":
        return aw_refs(task_ids)
    return {}


# ---------------------------------------------------------------- alignment of one run with its reference
def _steps(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("type") == "step"]


def bcp_progress(events: list[dict], ref: dict) -> dict:
    """Per executed step: 0 (no reference document seen yet), 1 (one appeared in a search result), 2 (one was
    opened); cumulative. Also where each first happened (1-based step numbers) and the rank it first appeared at."""
    docs = set(ref.get("gold") or []) | set(ref.get("evidence") or [])
    prog, level, seen, opened, rank = [], 0, None, None, None
    for i, e in enumerate(_steps(events), 1):
        tool = str(e.get("tool") or "")
        if tool == "get_document" and str((e.get("args") or {}).get("docid")) in docs:
            level, opened = 2, opened or i
        else:
            got = _DOCID.findall(str(e.get("observation") or "")) if tool != "get_document" else []
            hit = [j for j, d in enumerate(got) if d in docs]
            if hit and seen is None:
                seen, rank = i, hit[0] + 1
            level = max(level, 1 if hit else 0)
        if level == 2 and seen is None:
            seen = opened
        prog.append(level)
    return {"progress": prog, "seen": seen, "opened": opened, "rank": rank}


def aw_progress(events: list[dict], ref: dict) -> dict:
    """Per executed step: the share of the reference solution's APIs called so far (cumulative), read from the code
    the run executed."""
    want, called, prog = set(ref.get("apis") or []), set(), []
    for e in _steps(events):
        called |= {f"{a}.{n}" for a, n in _APICALL.findall(json.dumps(e.get("args"), default=str))}
        prog.append(len(want & called) / len(want) if want else 1.0)
    return {"progress": prog, "missing": sorted(want - called)}


def label(bench: str, events: list[dict], ok: bool, ref: dict | None) -> dict | None:
    """{"category", "hurt" (1-based step), "progress"} of a failed run; None for a solved run or without reference."""
    steps = _steps(events)
    if ok or ref is None or not steps:
        return None
    last = len(steps)
    if bench == "browsecomp_plus":
        p = bcp_progress(events, ref)
        if p["opened"] is not None:
            cat, hurt = "read_not_solved", last
        elif p["seen"] is not None:
            cat, hurt = "found_not_read", p["seen"]
        else:
            cat, hurt = "not_found", last
        return {"category": cat, "hurt": hurt, "progress": p["progress"], "rank": p["rank"]}
    if bench == "appworld":
        p = aw_progress(events, ref)
        cat = "missing_call" if p["missing"] else "calls_made_not_solved"
        return {"category": cat, "hurt": last, "progress": p["progress"], "missing": len(p["missing"])}
    return None


def progress_of(bench: str, events: list[dict], ref: dict) -> list[float]:
    if bench == "browsecomp_plus":
        return [float(x) for x in bcp_progress(events, ref)["progress"]]
    if bench == "appworld":
        return aw_progress(events, ref)["progress"]
    return []


def labels(bench: str, recs: list[dict], references: dict, load_events) -> dict[str, dict]:
    """{trajectory path: label} for the failed runs of `recs` whose task has a reference."""
    out = {}
    for r in recs:
        ref = references.get(str(r.get("task_id")))
        if ref is None or r.get("success") or r.get("error"):
            continue
        lab = label(bench, load_events(r["trajectory_path"]), False, ref)
        if lab is not None:
            out[r["trajectory_path"]] = lab
    return out


# ---------------------------------------------------------------- uses
def proxy_strength(bench: str, recs: list[dict], references: dict, load_events, top: float | None = None) -> dict:
    """Is the end-of-run progress a proxy of the outcome on these runs? P(solved | progress reached `top`) against
    P(solved | not): `top` is 2 (a document opened) on BrowseComp-Plus, 1.0 (every reference API called) on
    AppWorld."""
    top = top if top is not None else (2.0 if bench == "browsecomp_plus" else 1.0)
    cell = Counter()
    for r in recs:
        ref = references.get(str(r.get("task_id")))
        if ref is None or r.get("error"):
            continue
        p = progress_of(bench, load_events(r["trajectory_path"]), ref)
        cell[(bool(p) and p[-1] >= top, bool(r.get("success")))] += 1
    rate = lambda reached: (cell[(reached, True)] / max(1, cell[(reached, True)] + cell[(reached, False)]))  # noqa: E731
    return {"reached": cell[(True, True)] + cell[(True, False)], "not_reached": cell[(False, True)] + cell[(False, False)],
            "p_solved_reached": round(rate(True), 3), "p_solved_not": round(rate(False), 3)}


def calibration(bench: str, recs: list[dict], references: dict, load_events) -> dict | None:
    """BrowseComp-Plus: solve rates of runs by what they did with a reference document (B-0015): it appeared in a
    result list and the run opened it at its next call, opened it later, or never opened it; or it never appeared.
    {group: {"runs", "solved", "rate"}}; None for another benchmark."""
    if bench != "browsecomp_plus":
        return None
    cell = {k: [0, 0] for k in ("opened_next", "opened_later", "seen_not_opened", "never_seen")}
    for r in recs:
        ref = references.get(str(r.get("task_id")))
        if ref is None or r.get("error"):
            continue
        p = bcp_progress(load_events(r["trajectory_path"]), ref)
        k = ("never_seen" if p["seen"] is None else "seen_not_opened" if p["opened"] is None else
             "opened_next" if p["opened"] <= p["seen"] + 1 else "opened_later")
        cell[k][0] += 1
        cell[k][1] += bool(r.get("success"))
    return {k: {"runs": n, "solved": v, "rate": round(v / n, 3) if n else None} for k, (n, v) in cell.items()}


def calibration_text(cal: dict | None) -> str:
    """The calibration as the designer reads it (counts only)."""
    if not cal:
        return ""
    g = lambda k: f"{cal[k]['solved']} of {cal[k]['runs']}"  # noqa: E731
    return ("Solved runs, by what the run did with a document that holds the answer or its evidence: it appeared in a "
            f"result list and the agent opened it at its very next call: {g('opened_next')}; opened it later: "
            f"{g('opened_later')}; never opened it: {g('seen_not_opened')}. No such document ever appeared in a "
            f"result list: {g('never_seen')}.")


def profile(paths, labs: dict[str, dict], bench: str) -> dict:
    """Category shares among the labelled failed runs of `paths` (a signature's flagged runs)."""
    c = Counter(labs[p]["category"] for p in paths if p in labs)
    n = sum(c.values())
    return {"labelled": n, "categories": {k: c[k] for k in CATEGORIES.get(bench, {}) if c[k]}}


def profile_text(prof: dict, bench: str) -> str:
    """The profile as the designer reads it (category descriptions and counts only)."""
    if not prof.get("labelled"):
        return ""
    lines = [f"- {v} of {prof['labelled']}: {CATEGORIES[bench][k]}" for k, v in
             sorted(prof["categories"].items(), key=lambda kv: -kv[1])]
    return ("What went wrong in the failed training runs this condition flags, measured against each task's "
            "reference (which a harness never sees: a component cannot test for it, and must not try):\n"
            + "\n".join(lines))


def timed(pairs, labs: dict[str, dict]) -> float | None:
    """Oracle-timed actionability. pairs: (run info with "path" and "ok", step row where the condition first holds
    or None). Share of the flagged, labelled failed runs where the condition first holds no later than SLACK steps
    after the hurt step, with MIN_LEFT steps left. None when no flagged failed run is labelled."""
    act = [r["step"] <= labs[x["path"]]["hurt"] + SLACK and r["steps_left"] >= MIN_LEFT
           for x, r in pairs if r is not None and not x["ok"] and x["path"] in labs]
    return sum(act) / len(act) if act else None


def _literals(code: str) -> list:
    """The constants of a design's code (parsed; a code that does not parse gives its quoted strings)."""
    import ast
    try:
        return [n.value for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Constant)
                and isinstance(n.value, (str, int)) and not isinstance(n.value, bool)]
    except SyntaxError:
        return re.findall(r"""["']([^"'\n]{1,200})["']""", code)


_TITLE = re.compile(r"title:\s*([^\n\\]{4,160})")


def observed(recs: list[dict], load_events) -> dict:
    """What a designer may have read in these runs and must not hard-code: every document id and title in their
    results ({"ids": set, "titles": set of lower-cased titles})."""
    ids, titles = set(), set()
    for r in recs:
        for e in _steps(load_events(r["trajectory_path"])):
            o = str(e.get("observation") or "")
            ids |= set(_DOCID.findall(o))
            titles |= {t.strip().lower() for t in _TITLE.findall(o) if len(t.strip()) >= 4}
    return {"ids": ids, "titles": titles}


def leaks(code: str, references: dict, seen: dict | None = None) -> list[str]:
    """Constants of a design's code that come from the data: a reference document id (a string, or a number of 4+
    digits),
    a document id or title of the training runs' results (`seen`, from `observed`: strings only, since small
    numbers are thresholds). Titles: equal, or a literal of 20+ characters inside one."""
    docs = {str(d) for ref in references.values() for d in set(ref.get("gold") or []) | set(ref.get("evidence") or [])}
    seen = seen or {"ids": set(), "titles": set()}
    found = set()
    for v in _literals(code):
        t = str(v).strip()
        if (t in docs and (isinstance(v, str) or abs(v) >= 1000)) or (isinstance(v, str) and t in seen["ids"]):
            found.add(t)
        elif isinstance(v, str) and len(t) >= 4 and (t.lower() in seen["titles"] or (
                len(t) >= 20 and any(t.lower() in x for x in seen["titles"]))):
            found.add(t)
    return sorted(found)


_DOCID_FIELD = re.compile(r'("docid"\s*:\s*)"[^"]*"')
_DOCID_ESC = re.compile(r'(\\"docid\\"\s*:\s*)\\"[^"\\]*\\"')
_TITLE_FIELD = re.compile(r"(title:\s*)[^\n\\]{1,160}")
_MASK_TITLE_MIN = 12  # titles at least this long are masked wherever they appear (shorter ones are common words)
_LEAK_TITLE_MIN = 20  # as `leaks`: a title this long left in the text is a leak


def _ref_docs(references: dict) -> set[str]:
    return {str(d) for ref in references.values() for d in set(ref.get("gold") or []) | set(ref.get("evidence") or [])}


def mask(text: str, references: dict, seen: dict | None = None) -> str:
    """An excerpt of saved runs as the oracle design prompt may show it (A-0025): every document id field and title
    field is masked, and so is a document id (of a reference or of a result) or a result title anywhere else."""
    seen = seen or {"ids": set(), "titles": set()}
    t = _DOCID_ESC.sub(r'\1\\"<id>\\"', _DOCID_FIELD.sub(r'\1"<id>"', text))
    t = _TITLE_FIELD.sub(r"\1<title>", t)
    low = t.lower()
    for x in sorted(seen["titles"], key=len, reverse=True):
        if len(x) >= _MASK_TITLE_MIN and x in low:
            t = re.sub(re.escape(x), "<title>", t, flags=re.IGNORECASE)
            low = t.lower()
    ids = _ref_docs(references) | {str(x) for x in seen["ids"]}
    return re.sub(r"[\w-]+", lambda m: "<id>" if m.group(0) in ids else m.group(0), t)


def text_leaks(text: str, references: dict, seen: dict | None = None) -> list[str]:
    """What of the data is still in an excerpt (after `mask`, a guard): document ids as whole words, an unmasked id
    or title field, a result title of `_LEAK_TITLE_MIN`+ characters. Kinds only, never the values."""
    seen = seen or {"ids": set(), "titles": set()}
    words, low, out = set(re.findall(r"[\w-]+", text)), text.lower(), []
    if words & _ref_docs(references):
        out.append("reference document id")
    if words & {str(x) for x in seen["ids"]}:
        out.append("result document id")
    if any(not m.group(0).endswith('"<id>"') for m in _DOCID_FIELD.finditer(text)):
        out.append("document id field")
    if any(not m.group(0)[len(m.group(1)):].startswith("<title>") for m in _TITLE_FIELD.finditer(text)):
        out.append("title field")
    if any(len(x) >= _LEAK_TITLE_MIN and x in low for x in seen["titles"]):
        out.append("result title")
    return out


# ---------------------------------------------------------------- oracle decisive states (category b, then c)
def _call_after_step(events: list[dict], s: int) -> int | None:
    """Index of the first agent call made after the run's s-th executed step (None: the run ended there)."""
    calls = steps = 0
    for e in events:
        if e.get("type") == "llm" and "check" not in e:
            if steps >= s:
                return calls
            calls += 1
        elif e.get("type") == "step":
            steps += 1
    return None


def cases(recs: list[dict], labs: dict[str, dict], load_events, categories=("found_not_read",)) -> list[dict]:
    """Oracle decisive states, in the shape of b4_comp.mc_decisive's cases: for each failed run of `categories`,
    the agent call right after its hurt step (`at`) and the next one (`next_at`): the window where an edit must act
    (b4_comp.decisive_window). Found without any model call or fork."""
    out = []
    for r in recs:
        lab = labs.get(r["trajectory_path"])
        if not lab or lab["category"] not in categories:
            continue
        ev = load_events(r["trajectory_path"])
        at = _call_after_step(ev, lab["hurt"])
        if at is None:  # the hurt step ended the run (its commit): the state is the call that made it
            at = _call_after_step(ev, lab["hurt"] - 1)
        if at is None:
            continue
        n = sum(1 for e in ev if e.get("type") == "llm" and "check" not in e)
        out.append({"src": r, "at": at, "next_at": at + 1 if at + 1 < n else None, "category": lab["category"],
                    "hurt": lab["hurt"], "rank": lab.get("rank"), "n_calls": n})
    out.sort(key=lambda c: (str(c["src"]["task_id"]), c["src"]["trajectory_path"]))
    return out


def placebo(cs: list[dict], load_events, seed: str = "placebo") -> list[dict]:
    """The placebo control of A-0026: the same failed runs and categories, each state moved to an executed step drawn
    at random away from its located one (more than one step before or after it), the rank kept. What the design
    prompt says at such a state is then false: a design built from these states measures what one more design adds
    without the localisation. A run too short to move its state in is left out."""
    rng, out = random.Random(seed), []
    for c in cs:
        ev = load_events(c["src"]["trajectory_path"])
        far = [s for s in range(1, len(_steps(ev))) if abs(s - c["hurt"]) > 1]
        if not far:
            continue
        s = rng.choice(far)
        at = _call_after_step(ev, s)
        if at is None:
            continue
        out.append({**c, "at": at, "next_at": at + 1 if at + 1 < c["n_calls"] else None, "hurt": s, "placebo": True})
    return out


def halves(cs: list[dict]) -> tuple[list[dict], list[dict]]:
    """Cross-fitting (A-0024): the cases of one half of the training tasks are shown to the designer, the others
    only check the precondition it writes (b4_signatures' split of tasks)."""
    from baselines.b4_signatures import _half
    return ([c for c in cs if _half(c["src"]["task_id"]) == 0], [c for c in cs if _half(c["src"]["task_id"]) == 1])


def oracle_sig(cs: list[dict], bench: str, n_runs: int) -> dict:
    """The oracle cases as a localisation source of the signature stage (family "oracle"), as b4_comp.decisive_sig."""
    c = Counter(x["category"] for x in cs)
    text = "; ".join(f"in {v} failed training runs, {CATEGORIES[bench][k]}" for k, v in c.most_common())
    return {"family": "oracle", "text": text, "runs": [x["src"]["trajectory_path"] for x in cs], "cases": cs,
            "stats": {"cases": len(cs), "tasks": len({str(x["src"]["task_id"]) for x in cs}), "runs": n_runs,
                      "categories": dict(c)},
            "score": len(cs), "code": None, "when": None}


def state_precision(holds, recs: list[dict], references: dict, srows, load_events) -> dict:
    """BrowseComp-Plus: of the step rows of `recs` where a precondition holds (`holds(row)`), the share where a
    reference document is in the results so far and not yet opened (where opening it is the progress to make).
    Reported, not a gate: what the precondition would also fire on."""
    n = pos = 0
    for r in recs:
        ref = references.get(str(r.get("task_id")))
        if ref is None:
            continue
        p = bcp_progress(load_events(r["trajectory_path"]), ref)["progress"]
        for i, row in enumerate(srows(r["trajectory_path"])):
            try:
                ok = bool(holds(row))
            except Exception:
                ok = False
            if ok:
                n += 1
                pos += i < len(p) and p[i] == 1
    return {"holds": n, "positive": pos, "precision": round(pos / n, 3) if n else None}


def lookahead(bench: str, forks: list[dict], references: dict, load_events) -> dict:
    """Progress the lookahead forks of one design make against the saved runs they fork, from the fork point on.
    A fork's new steps (at most a few) are compared with the same number of the saved run's steps from that point:
    +1 when the fork gets further than the saved run did by then, -1 when it falls short, 0 otherwise.
    Returns {"n", "up", "down", "net", "mean"} over forks with a reference and at least one new step."""
    up = down = n = 0
    for x in forks:
        ref = references.get(str(x.get("task_id")))
        if ref is None or not x.get("branched") or x.get("error") or not x.get("trajectory_path"):
            continue
        new, old = load_events(x["trajectory_path"]), load_events(x["fork_of"])
        pn, po = progress_of(bench, new, ref), progress_of(bench, old, ref)
        at = _fork_step(old, x.get("fork_call"))
        k = len(pn) - at
        if k <= 0:
            continue
        a = pn[-1]
        b = po[min(len(po), at + k) - 1] if po else 0.0
        n += 1
        up, down = up + (a > b), down + (a < b)
    return {"n": n, "up": up, "down": down, "net": up - down, "mean": round((up - down) / n, 3) if n else 0.0}


def _fork_step(events: list[dict], fork_call) -> int:
    """Executed steps of the saved run before its agent call `fork_call` (the fork shares those)."""
    calls = n = 0
    for e in events:
        if e.get("type") == "llm" and "check" not in e:
            if fork_call is not None and calls >= int(fork_call):
                return n
            calls += 1
        elif e.get("type") == "step":
            n += 1
    return n
