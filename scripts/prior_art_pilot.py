"""I-29 pilot (A-0074, B-0084): do designers use retrieved prior art, and is what is retrieved relevant?

LLM calls only, no docker. For each signature-round design of a finished run that went through the arm's step (its
design prompt and answer are in the workspace), every variant is asked `--samples` times with the real client (no
replay cache, so each sample is a new call):
  now       query = slot + edit_type + hypothesis + mechanism, prior art shown after the design (as b4tb2v8k);
  nomech    query = slot + edit_type + hypothesis, shown after the design;
  designer  query written by the designer (baselines/b4_pa_query.py), shown after the design;
  design    query written by the designer from the design prompt alone, prior art in the design prompt.
The designer's query is drawn again for each sample (it is part of the path); an empty one falls back to `full`
(counted; at design time a query naming JSON keys such as `mechanism` or `edit_type` counts too: the designer
answered with a design instead of search words, B-0086). A design uses prior art under a variant when it cites at least one shown item in at least 2 of 3 samples. A blind
judge (b4_pa_query.judge) rates each shown item for relevance to the problem (the design prompt and the original
hypothesis, not its mechanism), once per (design, item), without knowing the variant.
Gate (written before the run): at least 3 of the designs use prior art and at least 50% of the shown items are
relevant. Ties go to the cheaper variant: now = nomech, then designer, then design (B-0085). Recorded besides, not
gated: the 4-gram trace of each cited item in the revised design's text (does a citation leave a mark?).
Prints counts only.

  PYTHONPATH=. python scripts/prior_art_pilot.py <ws> --designs l1a,l1a2 [--variants now,nomech,designer,design]
      [--samples 3] [--out results/tb2mid/pilot_pa] [--bench terminal_bench2] [--no-judge]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_prior_art as PA  # noqa: E402

VARIANTS = ("now", "nomech", "designer", "design")
COST = {"now": 0, "nomech": 0, "designer": 1, "design": 2}  # tie order, written before the run (B-0085)


def problem_of(prompt: str, d0: dict) -> str:
    """What the judge reads: the original hypothesis and the signature part of the design prompt (before the
    harness listing), the same string for every variant, so one label per (design, item) serves all of them."""
    head = prompt.split("\n## The current harness", 1)[0]
    return "Hypothesis of the design: " + str(d0.get("hypothesis") or "") + "\n\n" + head


def original(ws: Path, cid: str) -> tuple[str, dict | None]:
    """The design prompt and the design the arm's step started from (the last answer the precondition check kept)."""
    prompt = (ws / f"{cid}_design_prompt.txt").read_text(encoding="utf-8")
    for suf in ("9", "8", "7", "6", "5", "4", "3", "2", "1", ""):
        f = ws / f"{cid}_design_reply{suf}.txt"
        if f.exists():
            d = M.extract_json(f.read_text(encoding="utf-8"), key="mechanism")
            if isinstance(d, dict):
                d.pop("prior_art", None)
                return prompt, d
    return prompt, None


def sample(client, bench: str, variant: str, prompt: str, d0: dict) -> dict:
    if variant == "design":
        q, fb = PA.query(None, "designer", client, prompt)
        items = PA.retrieve(q, bench=bench) if q else []
        msgs = [{"role": "user", "content": prompt + (PA.DESIGN_TIME.format(items=PA.render(items)) if items
                                                       else PA.DESIGN_TIME_NONE)}]
    else:
        q, fb = PA.query(d0, {"now": "full"}.get(variant, variant), client, prompt)
        items = PA.retrieve(q, bench=bench) if q else []
        kw = PA.KEEP_WHEN if d0.get("when") else ""
        ask = PA.DESIGN.format(items=PA.render(items), keep_when=kw) if items else PA.SECOND_LOOK.format(keep_when=kw)
        msgs = [{"role": "user", "content": prompt}, {"role": "assistant", "content": json.dumps(d0, ensure_ascii=False)},
                {"role": "user", "content": ask}]
    r = client.chat(msgs, tag=f"b4pilot:{bench}:{variant}", max_tokens=4000, fallback_no_reasoning=True)
    d = M.extract_json(r.content or "", key="mechanism")
    shown = [it["id"] for it in items]
    used = [i for i in ((d or {}).get("prior_art") or []) if isinstance(i, str) and i in shown]
    text = " ".join(str((d or {}).get(k) or "") for k in ("name", "hypothesis", "mechanism"))
    trace = PA.similarity(text, [it for it in items if it["id"] in used]) if used else {}
    return {"variant": variant, "query": q[:300], "fallback": fb, "shown": shown, "used": used,
            "parsed": isinstance(d, dict), "trace": trace, "reply": r.content or ""}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("ws")
    ap.add_argument("--designs", required=True)
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--out", default="results/tb2mid/pilot_pa")
    ap.add_argument("--bench", default="terminal_bench2")
    ap.add_argument("--par", type=int, default=2)
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args(argv)
    import llm as llm_mod
    client = llm_mod.LLM()
    ws, out = Path(a.ws), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    variants = [v for v in a.variants.split(",") if v]
    assert all(v in VARIANTS for v in variants), variants
    designs = {}
    for cid in a.designs.split(","):
        prompt, d0 = original(ws, cid)
        if d0 is None:
            print(f"{cid}: no usable design answer; left out")
            continue
        designs[cid] = (prompt, d0)
    jobs = [(cid, v, s) for cid in designs for v in variants for s in range(a.samples)
            if not (out / v / f"{cid}_s{s}.json").exists()]

    def run(job):
        cid, v, s = job
        prompt, d0 = designs[cid]
        try:
            res = sample(client, a.bench, v, prompt, d0)
        except Exception as e:  # noqa: BLE001 - a failed sample is recorded, not retried silently
            res = {"variant": v, "error": f"{type(e).__name__}: {e}"[:300], "shown": [], "used": []}
        (out / v).mkdir(exist_ok=True)
        (out / v / f"{cid}_s{s}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    with ThreadPoolExecutor(a.par) as ex:
        list(ex.map(run, jobs))
    res = {v: {cid: [json.loads((out / v / f"{cid}_s{s}.json").read_text(encoding="utf-8"))
                     for s in range(a.samples) if (out / v / f"{cid}_s{s}.json").exists()]
               for cid in designs} for v in variants}
    rel = {}
    jf = out / "judge.jsonl"
    if jf.exists():
        for line in jf.read_text(encoding="utf-8").splitlines():
            x = json.loads(line)
            rel[(x["cid"], x["id"])] = x["relevant"]
    if not a.no_judge:
        from baselines import b4_pa_query as PQ
        want = sorted({(cid, i) for v in variants for cid, ss in res[v].items() for x in ss for i in x["shown"]} - set(rel))
        items = {}
        for cid, i in want:
            items.setdefault(i, (PA.by_id([i], bench=a.bench) or [None])[0])

        def judge(key):
            cid, i = key
            prompt, d0 = designs[cid]
            problem = problem_of(prompt, d0)
            try:
                return key, PQ.judge(client, problem, items[i]) if items[i] else None
            except Exception:  # noqa: BLE001
                return key, None
        with ThreadPoolExecutor(a.par) as ex:
            for (cid, i), r in ex.map(judge, want):
                rel[(cid, i)] = r
                with jf.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"cid": cid, "id": i, "relevant": r}) + "\n")
    summary = {}
    for v in variants:
        uses = {cid: sum(bool(x["used"]) for x in ss) for cid, ss in res[v].items()}
        need = max(1, -(-2 * a.samples // 3))  # 2 of 3
        n_use = sum(u >= need for u in uses.values())
        pairs = {(cid, i) for cid, ss in res[v].items() for x in ss for i in x["shown"]}
        judged = [rel[p] for p in pairs if rel.get(p) is not None]
        share = sum(judged) / len(judged) if judged else None
        errs = sum(1 for ss in res[v].values() for x in ss if x.get("error"))
        fbs = sum(1 for ss in res[v].values() for x in ss if x.get("fallback") or
                  (v == "design" and re.search(r"\bmechanism\b|\bedit_type\b", x.get("query") or "", re.I)))
        tr = [t for ss in res[v].values() for x in ss for t in (x.get("trace") or {}).values()]
        unparsed = sum(1 for ss in res[v].values() for x in ss if not x.get("error") and not x.get("parsed"))
        summary[v] = {"designs": len(uses), "use_2of3": n_use, "uses_per_design": uses,
                      "shown_pairs": len(pairs), "judged": len(judged),
                      "relevant_share": None if share is None else round(share, 3),
                      "errors": errs, "unparsed": unparsed, "query_fallbacks": fbs,
                      "cited_trace_mean": round(sum(tr) / len(tr), 3) if tr else None,
                      "gate": bool(n_use >= 3 and share is not None and share >= 0.5)}
        print(v, json.dumps(summary[v]))
    passed = [v for v in variants if summary[v]["gate"]]
    pick = max(passed, key=lambda v: (summary[v]["use_2of3"], -COST[v])) if passed else None
    print("passes the gate:", passed or "none", "| chosen:", pick)
    (out / "summary.json").write_text(json.dumps({"variants": summary, "passed": passed, "chosen": pick}, indent=1),
                                      encoding="utf-8")


if __name__ == "__main__":
    main()
