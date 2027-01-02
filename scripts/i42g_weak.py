"""I-42g: can a component pool be routed by "where the default harness F is weak"? Offline, no model calls.

Data: B4 FEC records (phase fec / fec_ctrl, resample kind) of one benchmark. At a fork state s, edit forks and fresh
control resamples of F start from the same state. Control resamples are split: the first 2 form the gate half (used only to
gate), the rest form the eval half (used only to score), so gating and scoring never share a sample.
  d_es = mean(edit forks at s) - mean(eval-half controls at s)
Tests (per edit, and the cross-half reliability of F's weakness):
  ceiling   gate on the gate-half failure rate of F (uses labels: an upper bound, not deployable)
  features  logistic L2 on the step features GUARD measures at the fork state, 5-fold CV by task, threshold fit on train folds
  disagree  1 - token Jaccard between the next actions of the two gate-half resamples (label-free, ~2 model calls at run time)
  text      task-difficulty kNN (TF-IDF, k=5) learnt on F-like runs of TRAIN tasks (i42_runs.py records), applied to val
            tasks; top 20/33/50% predicted-hard tasks (the fractions were not fixed in advance: read as exploratory)
Only counts and aggregates are printed; no task id or text.

usage: i42g_weak.py BENCH [--train-runs results/<suffix>/i42_<bench>.jsonl]
"""
import collections, glob, json, math, random, re, statistics as st, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
from baselines import b4_branch as V  # noqa: E402
from baselines import b4_guardrt as GRT  # noqa: E402

BENCH = sys.argv[1]
TRAIN = sys.argv[sys.argv.index("--train-runs") + 1] if "--train-runs" in sys.argv else None
FN = ["step", "step_frac", "since_error", "errors_so_far", "same_tool_run", "calls_since_new", "tools_so_far",
      "dup_result", "is_repeat", "new_so_far", "history_chars", "result_chars", "is_error", "no_call_replies",
      "reply_chars"]


def load():
    ef, ctrl, task, seen = collections.defaultdict(list), collections.defaultdict(list), {}, set()
    for f in sorted(glob.glob(str(ROOT / "results" / "**" / "b4*.jsonl"), recursive=True)):
        if "medium_ag2" in f or (Path(f).stem.split("_", 1) + ["?"])[1] != BENCH:
            continue
        for line in open(f, encoding="utf-8"):
            if '"fec' not in line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("phase") not in ("fec", "fec_ctrl") or r.get("error") or not r.get("fork_of"):
                continue
            tp = r.get("trajectory_path")
            if tp in seen:
                continue
            seen.add(tp)
            key = (r["fork_of"], r.get("fork_call"))
            task[key] = r.get("task_id")
            if r["phase"] == "fec":
                ef[key].append((Path(f).name + "|" + str(r.get("cand")), int(bool(r["success"]))))
            else:
                ctrl[key].append((tp, int(bool(r["success"]))))
    return ef, ctrl, task


def corr(x, y):
    mx, my = st.mean(x), st.mean(y)
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) or 1e-12
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / den


def oof(Se, dd, score, task, seeds=30):
    tasks = sorted({task[k] for k in Se})
    res = []
    for seed in range(seeds):
        T = tasks[:]
        random.Random(seed).shuffle(T)
        for i in range(5):
            fold = set(T[i::5])
            tr = [k for k in Se if task[k] not in fold]
            te = [k for k in Se if task[k] in fold]
            if not te or not tr:
                continue
            sc = score(tr) if callable(score) else score
            g = lambda keys, th: sum(dd[k] for k in keys if sc[k] >= th) / max(1, len(keys))  # noqa: E731
            th = max(sorted({sc[k] for k in tr}) + [9e9], key=lambda t: g(tr, t))
            res.append((g(te, th), len(te)))
    return sum(a * n for a, n in res) / max(1, sum(n for _, n in res))


def main():
    ef, ctrl, task = load()
    S = [k for k in ctrl if len(ctrl[k]) >= 3 and k in ef]
    if not S:
        print("no fork states with >= 3 control resamples")
        return
    C, W, NXT, X = {}, {}, {}, {}
    for k in S:
        cs = ctrl[k]
        W[k] = 1 - st.mean(y for _, y in cs[:2])
        C[k] = st.mean(y for _, y in cs[2:])
        n = int(k[1] or 1)
        nxt = []
        for tp, _ in cs[:2]:
            steps = {int(e.get("n") or 0): json.dumps(e.get("args"), sort_keys=True)
                     for e in V.load_events(tp) if e["type"] == "step"}
            nxt.append(set(re.findall(r"\w+", steps.get(n + 1, ""))))
        NXT[k] = 1 - len(nxt[0] & nxt[1]) / max(1, len(nxt[0] | nxt[1]))
        rows = GRT.rows_from_events(V.load_events(k[0]), None)
        row = rows[min(n - 1, len(rows)) - 1] if n > 1 and rows else {}
        X[k] = np.array([float(row.get(f, 0) or 0) for f in FN])
    edits = sorted({e for k in S for e, _ in ef[k]})
    print(f"{BENCH}: fork states {len(S)}, tasks {len({task[k] for k in S})}, edits {len(edits)}")
    print(f"  F weakness, gate half vs eval half: corr {corr([W[k] for k in S], [1 - C[k] for k in S]):+.3f}")
    print(f"  next-action disagreement vs eval-half weakness: corr {corr([NXT[k] for k in S], [1 - C[k] for k in S]):+.3f}")

    def logit_score(tr):
        Xt = np.array([X[k] for k in tr])
        y = np.array([W[k] for k in tr])
        mu, sd = Xt.mean(0), Xt.std(0) + 1e-9
        Z = np.c_[np.ones(len(Xt)), (Xt - mu) / sd]
        w = np.zeros(Z.shape[1])
        for _ in range(500):
            p = 1 / (1 + np.exp(-Z @ w))
            w -= 0.5 * (Z.T @ (p - y) / len(y) + np.r_[0, w[1:]] / len(y))
        return {k: float(1 / (1 + np.exp(-np.r_[1, (X[k] - mu) / sd] @ w))) for k in S}

    qv = None
    if TRAIN:
        WORD = re.compile(r"[a-z][a-z0-9_]{2,}")
        fail, text = collections.defaultdict(list), {}
        for l in open(TRAIN):
            r = json.loads(l)
            fail[r["task_id"]].append(0 if r.get("success") else 1)
            if r["task_id"] not in text:
                text[r["task_id"]] = next((e.get("instruction") or "" for e in V.load_events(r["trajectory_path"])
                                           if e.get("type") == "task"), "")
        for k in S:
            if task[k] not in text:
                text[task[k]] = next((e.get("instruction") or "" for e in V.load_events(k[0]) if e.get("type") == "task"), "")
        train, val = sorted(fail), sorted({task[k] for k in S})
        assert not set(train) & set(val)
        toks = {t: collections.Counter(WORD.findall(text.get(t, "").lower())) for t in train + val}
        df = collections.Counter(w for t in train for w in toks[t])

        def vec(t):
            v = {w: (1 + math.log(c)) * math.log((len(train) + 1) / (df.get(w, 0) + 0.5)) for w, c in toks[t].items()}
            n = math.sqrt(sum(x * x for x in v.values())) or 1
            return {w: x / n for w, x in v.items()}
        Vv = {t: vec(t) for t in train + val}
        cos = lambda a, b: sum(x * Vv[b].get(w, 0) for w, x in Vv[a].items())  # noqa: E731
        q = {t: st.mean(fail[t]) for t in train}
        knn = lambda t, pool: st.mean(q[u] for u in sorted(pool, key=lambda u: -cos(t, u))[:5])  # noqa: E731
        loso = {t: knn(t, [u for u in train if u.split("_")[0] != t.split("_")[0]]) for t in train}
        print(f"  text kNN difficulty, leave-one-scenario-out on train: corr {corr([loso[t] for t in train], [q[t] for t in train]):+.3f}")
        qv = {t: knn(t, train) for t in val}
        Wt = {t: 1 - st.mean(C[k] for k in S if task[k] == t) for t in val}
        print(f"  text kNN difficulty, train -> val vs measured weakness: corr {corr([qv[t] for t in val], [Wt[t] for t in val]):+.3f}")

    for e in edits:
        Se = [k for k in S if any(ee == e for ee, _ in ef[k])]
        if len(Se) < 20:
            continue
        dd = {k: st.mean(y for ee, y in ef[k] if ee == e) - C[k] for k in Se}
        ceil = sum(dd[k] for k in Se if W[k] >= 0.5) / len(Se)
        line = (f"  edit#{edits.index(e):02d} states {len(Se):3d}: always {st.mean(dd.values()):+.3f}  ceiling {ceil:+.3f}  "
                f"features {oof(Se, dd, logit_score, task):+.3f}  disagree {oof(Se, dd, NXT, task):+.3f}")
        if qv:
            qs = sorted(qv.values())
            for frac in (0.2, 0.33, 0.5):
                th = qs[int((1 - frac) * len(qs))]
                line += f"  text{int(frac * 100)}% {sum(dd[k] for k in Se if qv[task[k]] >= th) / len(Se):+.3f}"
        print(line)


if __name__ == "__main__":
    main()
