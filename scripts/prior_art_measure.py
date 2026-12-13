"""I-29 PRIOR-ART read-out (collab A-0060, B-0068, A-0061): signature-round designs with and without prior art.

With B4_PRIOR_ART=alt the designs of each signature alternate between an arm that is shown retrieved prior art and an
arm that is not, so both arms are built, dry-replayed and screened on the same saved runs in the same hours. This
script reads one or more runs offline (0 new runs) and reports, per arm, the three pre-registered measures:

  m1  share of designs that were built AND changed at least one saved run in the dry replay (touched > 0); a design
      that was not built counts as 0;
  m2  screen outcome per design: raw W - L of its training forks, and the mean PEER-adjusted fork outcome
      d(c, s) = y(c, s) - mean over the other designs c' of the same round that forked s of y(c', s)
      (y graded with --graded, as the screen reads it under B4_DENSE); the screen's own control-paired delta is shown
      when the run has it;
  m3  share of prior-art designs that declared using at least one retrieved snippet.

Arms are compared over designs with a permutation test stratified by signature (labels shuffled only among the designs
of one signature, as the alternation assigned them), one-sided for prior art > none. With 7-9 designs per arm this is a
direction, not proof; val and test decide the B4-R column.

The arm of a design is read from its `prior_art.arm` (any of on/off, true/false, yes/no, with/without, pa/none). A run
with no `prior_art` field anywhere is a run without the flag: all its designs are arm "none" (e.g. the paired run
b4tb2v8j). --derive-alt assigns arms from the alternation rule instead (signature j, design d: prior art iff j + d is
even), for designs that carry no field.

Usage: python scripts/prior_art_measure.py <sigboost.json> <records.jsonl> [<sigboost.json> <records.jsonl> ...]
           [--graded] [--derive-alt] [--traj-timeouts] [--json]
--traj-timeouts also reads each fork's trajectory file for the agent time-limit marker (TB2 keeps it there only).
"""
from __future__ import annotations

import itertools
import json
import random
import re
import sys
from collections import defaultdict

sys.path.insert(0, ".")

ON = {"on", "true", "yes", "with", "pa", "prior", "prior_art", "1"}
OFF = {"off", "false", "no", "without", "none", "0", ""}
ID = re.compile(r"^([a-z])(\d+)([a-z])(\d*)$")  # l1a, l1a2, s2b3: pool letter, round, signature, design index


def parse_id(cid: str) -> tuple[str, int, int] | None:
    """(signature key, signature index j, design index d) of a design id, or None."""
    m = ID.match(cid or "")
    if not m:
        return None
    d = int(m.group(4)) - 1 if m.group(4) else 0
    return f"{m.group(1)}{m.group(2)}{m.group(3)}", ord(m.group(3)) - 97, d


def norm_arm(v) -> str | None:
    if isinstance(v, bool):
        return "pa" if v else "none"
    s = str(v).strip().lower() if v is not None else None
    if s in ON:
        return "pa"
    if s in OFF:
        return "none"
    return None


def arm_of(entry: dict, has_pa: bool, derive: bool) -> tuple[str, bool]:
    """(arm, derived) of one design entry."""
    pa = entry.get("prior_art")
    if isinstance(pa, dict) and norm_arm(pa.get("arm")) is not None:
        return norm_arm(pa.get("arm")), False
    if derive:
        p = parse_id(entry.get("id"))
        if p is not None:
            return ("pa" if (p[1] + p[2]) % 2 == 0 else "none"), True
    if not has_pa:
        return "none", False
    return "unknown", False


def used_of(entry: dict) -> int | None:
    pa = entry.get("prior_art")
    if not isinstance(pa, dict) or "used" not in pa:
        return None
    u = pa["used"]
    return len(u) if isinstance(u, (list, tuple, set, dict)) else int(bool(u)) if isinstance(u, bool) else int(u or 0)


def shown_of(entry: dict) -> int | None:
    pa = entry.get("prior_art")
    if not isinstance(pa, dict) or "shown" not in pa:
        return None
    v = pa["shown"]
    return len(v) if isinstance(v, (list, tuple, set, dict)) else int(v or 0)


def verbatim_of(entry: dict) -> float | None:
    pa = entry.get("prior_art")
    if not isinstance(pa, dict):
        return None
    for k in ("verbatim", "similarity", "copy"):
        if isinstance(pa.get(k), (int, float)):
            return float(pa[k])
    return None


def designs(sig: dict, derive: bool = False) -> list[dict]:
    """One row per design attempted in the signature rounds of a sigboost.json."""
    rounds = sig.get("rounds") or []
    has_pa = any(isinstance(e.get("prior_art"), dict) for r in rounds for e in
                 (r.get("built") or []) + (r.get("not_built") or []))
    out = []
    for r in rounds:
        scr = r.get("screen") or {}
        for built, entries in ((True, r.get("built") or []), (False, r.get("not_built") or [])):
            for e in entries:
                arm, derived = arm_of(e, has_pa, derive)
                p = parse_id(e.get("id"))
                row = {"id": e.get("id"), "round": r.get("round"), "sig": f"{r.get('round')}:{p[0] if p else e.get('id')}",
                       "arm": arm, "derived": derived, "built": built,
                       "touched": int(e.get("touched") or 0) if built else 0, "n": e.get("n"),
                       "used": used_of(e), "shown": shown_of(e), "verbatim": verbatim_of(e),
                       "first": bool(p) and p[2] == 0}
                s = scr.get(e.get("id"))
                if isinstance(s, dict):
                    raw = s.get("raw") or s
                    row.update(screened=True, W=raw.get("W", 0), L=raw.get("L", 0), forks=s.get("forks"),
                               delta=s.get("delta"), passed=bool(s.get("pass")))
                else:
                    row.update(screened=False)
                row["m1"] = 1.0 if built and row["touched"] > 0 else 0.0
                out.append(row)
    return out


def outcome(x: dict, graded: bool) -> float:
    if graded:
        from baselines import b4_v8 as X
        return X.score_rec(x)
    return float(bool(x.get("success")))


def fork_rows(recs, graded: bool = False, traj: bool = False) -> list[dict]:
    """Signature-screen forks that branched (the screen's treatment arm)."""
    rows = []
    for x in recs:
        if x.get("phase") != "sig_screen" or not x.get("branched") or x.get("error") or x.get("unfaithful"):
            continue
        rows.append({"cand": x.get("cand"), "src": x.get("fork_of"), "y": outcome(x, graded),
                     "timeout": is_timeout(x, traj)})
    return rows


TRAJ_TIMEOUT = re.compile(r"\[agent time limit of|agent time limit exceeded", re.I)


def traj_timeout(path) -> bool:
    """The run hit the agent time limit, as its trajectory says (TB2 writes the marker there, not in the record)."""
    try:
        return bool(path) and bool(TRAJ_TIMEOUT.search(open(path, encoding="utf-8", errors="replace").read()))
    except OSError:
        return False


def is_timeout(x: dict, traj: bool = False) -> bool:
    if traj and traj_timeout(x.get("trajectory_path")):
        return True
    info = (x.get("extra") or {}).get("eval_info") or {}
    blob = " ".join(str(v) for v in (x.get("error"), x.get("stop_reason"), x.get("finish_reason"),
                                     info.get("failure_mode"), info.get("timed_out")) if v)
    return bool(x.get("timeout") or x.get("timed_out") or info.get("timed_out") is True or
                re.search(r"time ?out|timed out", blob, re.I))


def peer_adjust(rows: list[dict], round_of: dict) -> dict:
    """cand -> list of d(c, s) over the saved runs it shares with another design of the same round."""
    by = defaultdict(lambda: defaultdict(list))  # (round, src) -> cand -> ys
    for r in rows:
        by[(round_of.get(r["cand"]), r["src"])][r["cand"]].append(r["y"])
    out = defaultdict(list)
    for _, cs in by.items():
        for c, ys in cs.items():
            others = [sum(v) / len(v) for c2, v in cs.items() if c2 != c]
            if others:
                out[c].append(sum(ys) / len(ys) - sum(others) / len(others))
    return out


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def perm_p(rows: list[dict], key: str, n: int = 20000, seed: int = 0) -> float | None:
    """One-sided p for mean(key | pa) - mean(key | none) > 0, labels shuffled within each signature."""
    rows = [r for r in rows if r["arm"] in ("pa", "none") and r.get(key) is not None]
    groups = defaultdict(list)
    for r in rows:
        groups[r["sig"]].append(r)
    groups = {k: g for k, g in groups.items() if len({r["arm"] for r in g}) == 2}  # a stratum with one arm: no info
    if not groups:
        return None

    def stat(assign):
        a = [v for g, lab in assign for v, l in zip((r[key] for r in g), lab) if l == "pa"]
        b = [v for g, lab in assign for v, l in zip((r[key] for r in g), lab) if l == "none"]
        return (sum(a) / len(a) - sum(b) / len(b)) if a and b else 0.0

    gl = list(groups.values())
    obs = stat([(g, [r["arm"] for r in g]) for g in gl])
    choices = []
    for g in gl:
        k = sum(1 for r in g if r["arm"] == "pa")
        labs = set()
        for idx in itertools.combinations(range(len(g)), k):
            labs.add(tuple("pa" if i in idx else "none" for i in range(len(g))))
        choices.append(sorted(labs))
    total = 1
    for c in choices:
        total *= len(c)
    if total <= n:
        hit = sum(1 for combo in itertools.product(*choices) if stat(list(zip(gl, combo))) >= obs - 1e-12)
        return hit / total
    rng = random.Random(seed)
    hit = sum(1 for _ in range(n) if stat([(g, rng.choice(c)) for g, c in zip(gl, choices)]) >= obs - 1e-12)
    return hit / n


def _m2(g: list[dict]) -> float:
    v = mean([d["adj"] for d in g])
    return v if v is not None else (mean([d["net"] for d in g]) or 0.0)


def holds(rows: list[dict]) -> bool:
    """The pre-registered direction rule: m1 and m2 both strictly higher with prior art."""
    a = [d for d in rows if d["arm"] == "pa"]
    b = [d for d in rows if d["arm"] == "none"]
    return bool(a and b) and mean([d["m1"] for d in a]) > mean([d["m1"] for d in b]) and _m2(a) > _m2(b)


def null_pass(rows: list[dict], n: int = 20000, seed: int = 0) -> float | None:
    """A/A calibration: share of within-signature relabelings of these designs under which the direction rule holds.
    Under no effect of prior art every relabeling is as likely as the observed one, so this is the rule's false-pass
    rate on this run (run it on the paired run without the flag, with --derive-alt, before reading the real one)."""
    rows = [r for r in rows if r["arm"] in ("pa", "none")]
    groups = defaultdict(list)
    for r in rows:
        groups[r["sig"]].append(r)
    gl = [g for g in groups.values() if len({r["arm"] for r in g}) == 2]
    if not gl:
        return None
    fixed = [r for g in groups.values() if len({r["arm"] for r in g}) < 2 for r in g]
    choices = []
    for g in gl:
        k = sum(1 for r in g if r["arm"] == "pa")
        choices.append(sorted({tuple("pa" if i in idx else "none" for i in range(len(g)))
                               for idx in itertools.combinations(range(len(g)), k)}))

    def run(combo):
        rel = list(fixed)
        for g, lab in zip(gl, combo):
            rel += [{**r, "arm": l} for r, l in zip(g, lab)]
        return holds(rel)

    total = 1
    for c in choices:
        total *= len(c)
    if total <= n:
        return sum(run(c) for c in itertools.product(*choices)) / total
    rng = random.Random(seed)
    return sum(run([rng.choice(c) for c in choices]) for _ in range(n)) / n


def measure(runs: list[tuple[dict, list]], graded: bool = False, derive: bool = False, traj: bool = False) -> dict:
    """runs: [(sigboost dict, records list)] -> per-design rows and per-arm summary."""
    allrows = []
    for ri, (sig, recs) in enumerate(runs):
        ds = designs(sig, derive)
        round_of = {d["id"]: d["round"] for d in ds}
        fr = fork_rows(recs, graded, traj)
        adj = peer_adjust([r for r in fr if r["cand"] in round_of], round_of)
        errs = defaultdict(lambda: [0, 0])  # cand -> [errored screen forks, errored control forks] (A-0067)
        for x in recs:
            if x.get("error") and x.get("phase") in ("sig_screen", "sig_screen_ctrl"):
                errs[x.get("cand")][x["phase"] == "sig_screen_ctrl"] += 1
        tout = defaultdict(lambda: [0, 0])
        for r in fr:
            tout[r["cand"]][0] += r["timeout"]
            tout[r["cand"]][1] += 1
        for d in ds:
            d["run"] = ri
            d["sig"] = f"{ri}:{d['sig']}"
            d["adj"] = mean(adj.get(d["id"], []))
            d["adj_n"] = len(adj.get(d["id"], []))
            d["net"] = (d["W"] - d["L"]) if d.get("screened") else None
            d["timeouts"], d["live_forks"] = tout[d["id"]]
            d["errored"] = list(errs[d["id"]])
            allrows.append(d)
    arms = {}
    for a in ("pa", "none", "unknown"):
        g = [d for d in allrows if d["arm"] == a]
        if not g:
            continue
        pa_used = [d["used"] for d in g if d["used"] is not None]
        pa_shown = [d["used"] for d in g if d["used"] is not None and (d.get("shown") or 0) > 0]
        first = [d for d in g if d.get("first")]
        arms[a] = {"designs": len(g), "built": sum(d["built"] for d in g),
                   "m1": round(mean([d["m1"] for d in g]), 3),
                   "screened": sum(1 for d in g if d.get("screened")),
                   "m2_net_mean": _r(mean([d["net"] for d in g])), "m2_net_sum": sum(d["net"] or 0 for d in g),
                   "m2_adj_mean": _r(mean([d["adj"] for d in g])),
                   "m2_adj_forks": sum(d["adj_n"] for d in g),
                   "delta_mean": _r(mean([d.get("delta") for d in g])),
                   "passed": sum(1 for d in g if d.get("passed")),
                   "timeouts": [sum(d["timeouts"] for d in g), sum(d["live_forks"] for d in g)],
                   # left out of W/L (the screen's tally skips them) and of the PEER adjustment
                   "errored_forks": {"screen": sum(d["errored"][0] for d in g),
                                     "control": sum(d["errored"][1] for d in g)},
                   **({"m3": round(sum(1 for u in pa_used if u > 0) / len(pa_used), 3), "m3_n": len(pa_used)}
                      if a == "pa" and pa_used else {}),
                   **({"m3_when_shown": round(sum(1 for u in pa_shown if u > 0) / len(pa_shown), 3),
                       "m3_when_shown_n": len(pa_shown)} if a == "pa" and pa_shown else {}),
                   # B-0070 (b): the first design of a signature never sees a design of the other arm
                   "first": {"designs": len(first), "m1": _r(mean([d["m1"] for d in first])),
                             "m2_adj_mean": _r(mean([d["adj"] for d in first])),
                             "m2_net_mean": _r(mean([d["net"] for d in first]))},
                   **({"verbatim_mean": _r(mean([d["verbatim"] for d in g]))}
                      if any(d["verbatim"] is not None for d in g) else {})}
    test = {k: perm_p(allrows, k) for k in ("m1", "net", "adj")}
    pa, no = arms.get("pa"), arms.get("none")
    verdict = None
    if pa and no:
        m3 = pa.get("m3")
        if m3 is not None and m3 < 0.30:
            verdict = "retrieval is the bottleneck (m3 < 30%): fix retrieval before judging I-29"
        elif holds(allrows):
            verdict = "direction holds: m1 and m2 higher with prior art" + ("" if m3 is not None else " (m3 not recorded)")
        else:
            verdict = "direction not shown: m1 or m2 not higher with prior art"
    return {"designs": allrows, "arms": arms, "perm_p": test, "derived_arms": sum(d["derived"] for d in allrows),
            "verdict": verdict, "null_pass": null_pass(allrows)}


def _r(v):
    return None if v is None else round(v, 3)


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    paths = [a for a in argv if not a.startswith("--")]
    if len(paths) < 2 or len(paths) % 2:
        sys.exit(__doc__)
    runs = []
    for sp, rp in zip(paths[::2], paths[1::2]):
        sig = json.load(open(sp, encoding="utf-8"))
        recs = [json.loads(l) for l in open(rp, encoding="utf-8") if l.strip()]
        runs.append((sig, recs))
    res = measure(runs, graded="--graded" in flags, derive="--derive-alt" in flags, traj="--traj-timeouts" in flags)
    if "--json" in flags:
        print(json.dumps(res, indent=1, default=str))
        return
    print(f"{'run':>3} {'id':6} {'arm':5} {'built':5} {'touch':>5} {'W':>2} {'L':>2} {'adj':>7} {'n':>3} "
          f"{'delta':>6} {'used':>4} {'tout':>5}")
    for d in res["designs"]:
        print(f"{d['run']:>3} {d['id']:6} {d['arm']:5} {str(d['built']):5} {d['touched']:>5} "
              f"{d.get('W', '-')!s:>2} {d.get('L', '-')!s:>2} {('%.3f' % d['adj']) if d['adj'] is not None else '-':>7} "
              f"{d['adj_n']:>3} {('%.2f' % d['delta']) if d.get('delta') is not None else '-':>6} "
              f"{d['used'] if d['used'] is not None else '-'!s:>4} {d['timeouts']}/{d['live_forks']}")
    for a, s in res["arms"].items():
        print(a, json.dumps(s))
    print("perm p (pa > none, stratified by signature):", res["perm_p"])
    if res["derived_arms"]:
        print(f"arms derived from the alternation rule for {res['derived_arms']} designs")
    print("verdict:", res["verdict"], "| A/A false-pass rate of the rule on these designs:", res["null_pass"])


if __name__ == "__main__":
    main(sys.argv[1:])
