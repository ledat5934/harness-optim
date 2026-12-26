"""I-68 retro check (0 calls): did designs that were SHOWN same-state contrast pairs do better than designs of the same
pipeline run that were not? Screen (12 forks, small) vs FEC (fork-everything, controlled). Aggregates only."""
import collections, glob, hashlib, json, os, random, statistics as st

rows, seen = [], set()
for s in sorted(glob.glob("results/*/runs/b4*/*/sigboost.json")):
    p = os.path.dirname(s)
    for r in json.load(open(s))["rounds"]:
        built = {x["id"]: x for x in r.get("built", [])}
        nb = {x["id"]: x for x in r.get("not_built", [])}
        for i in list(built) + list(nb):
            f = f"{p}/{i}_design_prompt.txt"
            if not os.path.exists(f):
                continue
            t = open(f, errors="ignore").read()
            sc = (r.get("screen") or {}).get(i) or {}
            key = (hashlib.md5(t.encode()).hexdigest(), str(sc.get("delta")), i in built)
            if key in seen:  # runs that share a cached round
                continue
            seen.add(key)
            est = (((r.get("fec") or {}).get("rows") or {}).get(i) or {}).get("est") or {}
            rows.append({"run": p, "pair": "Continuation B" in t, "built": i in built, "W": sc.get("W"), "L": sc.get("L"),
                         "raw": sc.get("raw") or {},
                         "fec": 100 * est["delta_runs"] / est["n"] if est.get("n") and est.get("delta_runs") is not None else None,
                         "passed": i in ((r.get("fec") or {}).get("passed") or [])})


def within(key):
    g = collections.defaultdict(lambda: {True: [], False: []})
    for x in rows:
        v = key(x)
        if v is not None:
            g[x["run"]][x["pair"]].append(v)
    d = [st.mean(v[True]) - st.mean(v[False]) for v in g.values() if v[True] and v[False]]
    random.seed(0)
    b = sorted(st.mean(random.choices(d, k=len(d))) for _ in range(10000))
    return f"{len(d)} runs, mean {st.mean(d):+.2f} [{b[250]:+.2f}, {b[9749]:+.2f}]"


for g in (True, False):
    R = [x for x in rows if x["pair"] == g]
    S = [x for x in R if x["W"] is not None]
    F = [x["fec"] for x in R if x["fec"] is not None]
    print("pairs shown" if g else "not shown  ", "designs", len(R), "built", sum(x["built"] for x in R), "| screen W/L",
          sum(x["W"] for x in S), sum(x["L"] for x in S), "raw", sum(x["raw"].get("W", 0) for x in S),
          sum(x["raw"].get("L", 0) for x in S), "| FEC n", len(F), "mean pp", round(st.mean(F), 2), "median",
          round(st.median(F), 2), "passed", sum(x["passed"] for x in R))
print("within-run, screen net per design:", within(lambda x: None if x["W"] is None else x["W"] - x["L"]))
print("within-run, FEC effect in pp     :", within(lambda x: x["fec"]))
both = [(x["W"] - x["L"], x["fec"]) for x in rows if x["W"] is not None and x["fec"] is not None]
print("screen net vs FEC effect: n", len(both), "Pearson", round(st.correlation(*zip(*both)), 2))
