"""I-87, before anything is built: how often is at least one of k stored runs of the same harness right? Train and validation questions only, no
model call. The mean over all k-subsets of a question's runs; only questions with at least 5 runs of that harness."""
import collections
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "results/medium_luna6low"
KS = (1, 2, 3, 5)


def rows(f):
    for x in open(f, encoding="utf-8"):
        try:
            yield json.loads(x)
        except ValueError:
            pass


def table(bench):
    cur = json.loads((D / f"runs/b4v8/{bench}/final.json").read_text())["root"] if bench == "browsecomp_plus" else None
    v = {h: collections.defaultdict(list) for h in ("H0", "current")}
    for r in rows(D / f"h0_{bench}.jsonl"):
        if r.get("phase") in ("train", "val") and not r.get("error"):
            v["H0"][r["phase"], r["task_id"]].append(bool(r["success"]))
    f = D / f"b4v8_{bench}.jsonl"
    for r in rows(f) if cur and f.exists() else ():
        if r.get("phase") in ("sig_train", "bakeoff") and str(r["root"]) == cur and not r.get("error"):
            v["current"]["val" if r["phase"] == "bakeoff" else "train", r["task_id"]].append(bool(r["success"]))
    return v


for bench in sys.argv[1:] or ["browsecomp_plus"]:
    for h, by in table(bench).items():
        for split in ("train", "val", "both"):
            xs = [x for (s, _), x in by.items() if split in (s, "both")]
            n = collections.Counter(map(len, xs))
            out = []
            for k in KS:
                use = [x for x in xs if len(x) >= k and (k == 1 or len(x) >= max(k, 3))]
                if use:
                    a = [sum(any(c) for c in itertools.combinations(x, k)) / sum(1 for _ in itertools.combinations(x, k)) for x in use]
                    out.append(f"any of {k}: {sum(a) / len(a):.1%} ({len(use)} q)")
            print(bench, h, split, "runs per question", dict(sorted(n.items())), "|", "; ".join(out))
