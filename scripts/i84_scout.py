"""I-84, before any design: does the start of a laboratory tell which place of the harness is worth the budget? Stored laboratories only: no run, training tasks only, means only.
  python scripts/i84_scout.py"""
import json
from pathlib import Path
from statistics import mean

R = Path(__file__).resolve().parents[1] / "results"
B = "browsecomp_plus"
# place, sessions, share of right runs without the part (None: the sessions store it)
base_h0 = [json.loads(x) for x in open(R / "i85" / B / "L/runs.jsonl")] if (R / "i85" / B / "L/runs.jsonl").exists() else []
h0 = [bool(r["success"]) for r in base_h0 if r.get("cand") in ("H0", "base", "host")]
LABS = [("BCP, search tool that may call the model, strong designer", [R / f"i85/{B}/L/seek_session{s}.json" for s in (7, 8, 9)]),
        ("BCP, search tool that may call the model, small designer", [R / f"i85/{B}/L/seek_session{s}.json" for s in range(1, 7)]),
        ("BCP, final answer, small designer", sorted((R / f"i77/{B}/L").glob("answer_session*.json"))),
        ("AppWorld, end of the run, small designer", sorted((R / "i83/appworld").glob("session*.json"))),
        ("AppWorld, end of the run, strong designer", sorted((R / "i103/appworld").glob("session*.json"))),
        ("TB2, end of the run, small designer", sorted((R / "i83/terminal_bench2").glob("session*.json"))),
        ("TB2, end of the run, strong designer", sorted((R / "i103/terminal_bench2").glob("session*.json")))]
print("place | sessions x trials | gain after the first trial | after two | after all (best of each session, mean over sessions; points, laboratory tasks)")
for name, files in LABS:
    ss = [[t["stats"] for t in json.loads(f.read_text())["done"]] for f in files if f.exists()]
    ss = [s for s in ss if s]
    b = lambda s: s[0].get("before", mean(h0) if h0 else 0.163)
    g = lambda n: 100 * mean(max(x["solved"] for x in s[:n]) - b(s) for s in ss)
    print(f"{name} | {len(ss)} x {'/'.join(str(len(s)) for s in ss)} | {g(1):+.1f} | {g(2):+.1f} | {g(99):+.1f}")
print("base of the search laboratories:", f"{mean(h0):.3f} from {len(h0)} runs" if h0 else "0.163, H0 on the 45 unseen questions")
