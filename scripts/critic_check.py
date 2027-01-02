"""Run the B4 v8 fidelity critic on candidates of an earlier B4 run (default: b4tb2m on tb2mid): does it catch the
defects that run measured (c1 repeats its action at every step, c5 is narrower than its precondition)?
Usage: PYTHONPATH=. python3 scripts/critic_check.py c1 c5"""
import json, os, sys
os.environ.setdefault("B4_PROTOCOL", "tb2mid")
from baselines import common as C
C.MEDIUM = C.PROTOCOLS["tb2mid"]; C.use_protocol(C.MEDIUM)
from baselines import b4_comp as M, b4_v8 as X, b4_diff as D, b4_repertoire as B
from scripts.run_baselines import load_shared
import llm as L
bench = "terminal_bench2"
shared = load_shared(bench, C.MEDIUM, allow_stale=True)
cur = shared["h0_train"]

ws = os.path.abspath("results/tb2mid/runs/b4tb2m/terminal_bench2")
led = json.load(open(os.path.join(ws, "ledger.json")))
client = L.LLM()
B.resolve_finish(bench, cur) if hasattr(B, "resolve_finish") else None
for cid in sys.argv[1:]:
    row = next(e for e in led if e["id"] == cid)
    root = os.path.join(ws, "roots", f"{cid}_a0")
    dry = D.run_diff(bench, "train", cur, root, C.H0_ROOT, client, f"chk_{cid}", None, M.ref_cache(bench, C.H0_ROOT),
                     dry=True, workers=4)
    dmap = D.divergence_map(dry)
    code = open(os.path.join(root, "variants", row["slot"], f"{row['variant']}.py")).read()
    cand = {**row, "when_obs": row.get("when_obs")}
    cv = X.critic(client, bench, cand, code, dry, cur, dmap, M.when_defs(row.get("when")), B._ask_json)
    print("=====", cid, "touched", dmap["touched"], "/", dmap["n"])
    print(X.firings(dry, cur, 2)[:1200])
    print(json.dumps(cv, indent=1))
