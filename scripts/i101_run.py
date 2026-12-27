"""I-101: what the first complete program of a strong designer is worth on questions no session saw, while its laboratory goes on. Rules: docs/ideas_backlog.md.

  python scripts/i101_run.py unseen BENCH    the first trial of each session of the strong designer that is there, in the harness of the session, on the 45
                                             questions of every choice; it is also the control "written once, no laboratory"
  python scripts/i101_run.py blind BENCH     the control "written without data": the same designer gets the words of session 9 on what may be written and nothing
                                             of the laboratory (no question, no run, no figure); three programs, the same 45 questions
  python scripts/i101_run.py blindwide BENCH the same three programs on the 250 confirmation questions of I-85, against the harness it delivers, after its confirmation
  python scripts/i101_run.py test BENCH      session 7's first program on the official test questions, if it beat the merged harness on the 45
  python scripts/i101_run.py versus BENCH    what I-85 delivers next to the three repeats of B1 with the same rights and the same designer, on the official test
                                             questions, side by side; waits for all of them, one verdict when every run is there
Nothing measured here goes back to a session, and no version is chosen, changed or stopped by the test. Task ids and texts are never printed.
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i85_run as X  # noqa: E402
import i91_test as N  # noqa: E402

S, U, C, I, Z = X.S, X.U, X.C, X.I, N.Z
WS = Path(os.environ.get("I101_WS", C.ROOT / "results" / "i101"))
LAB, ROLLS, TEST_ROLLS, EARLY, DRAFTS = X.WS, 2, Z.ROLLS, "first_s7", 3
B1K = ("", "s1", "s2")  # the folders of the repeats: b1k, b1ks1, b1ks2


def firsts(bench) -> dict:
    """name -> root of the first trial of every session of the strong designer, frozen the first time it is seen"""
    out = {}
    for s in sorted(X.DESIGNER):
        d, f = WS / bench / "roots" / f"first_s{s}", LAB / bench / "L" / f"seek_session{s}.json"
        done = json.loads(f.read_text())["done"] if f.exists() else []
        if not d.is_dir() and done:
            S.root_of(done[0]["code"], d, X.A.root_of(X.reader(bench), WS / bench / "roots" / "host", C.H0_ROOT))
        if d.is_dir():
            out[f"first_s{s}"] = d
    return out


def merged_unseen(bench) -> dict:
    """question -> verdicts of the merged harness in the choice of the merge step"""
    won = json.loads((U.WS / bench / "final.json").read_text())["id"]
    return U.verdicts(bench, U.WS / bench / "unseen.jsonl", U.parts(bench)[2], I.Meter(I.MODEL))[won]


def unseen(bench):
    split, ids, out = C.protocol_tasks(bench, C.MEDIUM)["train"][0], X.R.unseen_ids(bench), WS / bench / "unseen.jsonl"
    X.seek_rolls(bench, split, ids, firsts(bench), range(ROLLS), out, "i101u", I.Meter(I.MODEL))
    ref = merged_unseen(bench)
    print(f"  merged harness, stored: {U.solved(ref):.1%} ({sum(map(len, ref.values()))} runs)", flush=True)
    for a, v in sorted(X.verdicts(out).items()):
        s = X.spent(X.of(out, a))
        print(f"  {a}: {U.solved(v):.1%} ({sum(map(len, v.values()))} runs); per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls", flush=True)
    print(f"DONE unseen {len(firsts(bench))}", flush=True)


GOAL = ("The only goal is the share of questions that the agent answers right. Tokens and model calls cost nothing within the limits.\n\n"
        "Answer with the complete module in one ```python block.")


def blind_prompt(seen: str) -> str:
    """The first message of a session without what the laboratory adds: the runs so far, the programs and the trials."""
    runs, what, lab = (seen.index(h) for h in ("## The agent's runs so far", "## What you write", "## Your laboratory"))
    return seen[:runs] + seen[what:lab] + GOAL


def draft(writer, prompt, refuse, tries=X.SENT_BACK + 1) -> tuple[str, str]:
    """(program, why it was refused in the end or ''); a refusal is sent back with its reason, as in the laboratory"""
    msgs, code, why = [{"role": "user", "content": prompt}], "", ""
    for _ in range(tries):
        r = writer.chat(msgs, tag="b4:i101:blind", max_tokens=32000).content or ""
        m = re.findall(r"```(?:python)?\n(.*?)```", r, re.S)
        code = m[-1] if m else r
        why = refuse(code)
        if not why:
            break
        msgs += [{"role": "assistant", "content": r}, {"role": "user", "content": f"Not accepted: {why}\nAnswer with the complete corrected module."}]
    return code, why


def refusal(bench, lab, code, client) -> str:
    """The checks a module of the laboratory has to pass before it is a trial; only the error goes back, nothing about the questions"""
    why = S.check(code, X.P.IMPORTS, lab["lint"], lab["docids"])
    if why:
        return why
    try:
        S.live(code)
    except S.Dead as e:
        return str(e)
    name = "try_" + X.hashlib.sha256(code.encode()).hexdigest()[:8]
    root = S.root_of(code, WS / bench / "roots" / name, X.A.root_of(X.reader(bench), WS / bench / "roots" / "host", C.H0_ROOT))
    out = WS / bench / "blind_try.jsonl"
    X.seek_rolls(bench, lab["split"], random.Random(name).sample(lab["ids"], X.SMOKE), {name: root}, [0], out, "i101z", client)
    rows = [S.reading(r["trajectory_path"], [], "") for r in X.of(out, name)]
    bad = next((r["error"] for r in rows if r["error"]), "")
    return bad and f"{sum(r['errors'] for r in rows)} of {sum(r['searches'] for r in rows)} searches of the first {X.SMOKE} runs raised; the first: {bad}"


def blind(bench):
    f, d = WS / bench / "blind.json", LAB / bench / "L"
    have = json.loads(f.read_text()) if f.exists() else []
    if len(have) < DRAFTS:
        L = X.Lab(bench)
        lab = {"lint": L.lint, "docids": L.docids, "split": L.split, "ids": L.ids35}
        prompt = blind_prompt(json.loads((d / "seek_session9.json").read_text())["msgs"][0]["content"])
        while len(have) < DRAFTS:
            code, why = draft(I.Designer(*X.DESIGNER[9]), prompt, lambda c: refusal(bench, lab, c, L.client))
            have.append({"id": f"blind_{len(have) + 1}", "code": code, "why": why})
            f.write_text(json.dumps(have, ensure_ascii=False, indent=1))
            print(f"  {have[-1]['id']}: {len(code)} characters, {'refused: ' + why[:160] if why else 'accepted'}", flush=True)
    host = X.A.root_of(X.reader(bench), WS / bench / "roots" / "host", C.H0_ROOT)
    arms = {h["id"]: host if h["why"] else S.root_of(h["code"], WS / bench / "roots" / h["id"], host) for h in have}  # a refused one counts as no module
    split, ids, out = C.protocol_tasks(bench, C.MEDIUM)["train"][0], X.R.unseen_ids(bench), WS / bench / "blind.jsonl"
    X.seek_rolls(bench, split, ids, arms, range(ROLLS), out, "i101b", I.Meter(I.MODEL))
    v = X.verdicts(out)
    for a in arms:
        s = X.spent(X.of(out, a))
        print(f"  {a}: {U.solved(v[a]):.1%} ({sum(map(len, v[a].values()))} runs); per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls", flush=True)
    print(f"  mean {sum(U.solved(v[a]) for a in arms) / len(arms):.1%}\nDONE blind", flush=True)


def blindwide(bench):
    """The same three programs, once each, on the confirmation questions of I-85, against what I-85 delivers there: are the trials of the laboratory worth
    more than the designer's knowledge written down once?"""
    (split, ids), lab = X.confirm_ids(bench), LAB / bench / "confirm.jsonl"
    done = X.verdicts(lab).get("agent", {}) if lab.exists() else {}
    if not all(len(done.get(t, [])) == X.CONFIRM_ROLLS for t in ids):
        return print("not yet: the confirmation of I-85 is not complete", flush=True)
    host = X.A.root_of(X.reader(bench), WS / bench / "roots" / "host", C.H0_ROOT)
    arms = {h["id"]: host if h["why"] else S.root_of(h["code"], WS / bench / "roots" / h["id"], host) for h in json.loads((WS / bench / "blind.json").read_text())}
    won, out = json.loads((LAB / bench / "final.json").read_text())["id"].replace(X.IN_H0, ""), WS / bench / "blindwide.jsonl"
    same = won + X.IN_H0  # the delivered program where the three were written for: the same harness around all four
    X.seek_rolls(bench, split, ids, arms | {same: LAB / bench / "roots" / same.replace(" ", "_")}, [0], out, "i101w", I.Meter(I.MODEL))
    v = X.verdicts(out)
    if any(len(v[a].get(t, [])) != 1 for a in (*arms, same) for t in ids):
        return print("not complete: no verdict", flush=True)
    for a in (*arms, same):
        s = X.spent(X.of(out, a))
        print(f"  {a}: {U.solved(v[a]):.1%}; per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens", flush=True)
    ok = True
    for name, x in (("delivered by the pipeline", done), (f"its program alone, {same}", v[same])):  # the second counts only if the first passes
        m, lo, hi, p, w, l = Z.compare(x, pooled(v, arms, ids), ids)
        ok = ok and p <= Z.ALPHA
        print(f"  {name} {U.solved(x):.1%} - mean of the {len(arms)} programs written once: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, "
              f"one-sided p {p:.4f}: {'pass' if ok else 'no'}", flush=True)
    print("DONE blindwide", flush=True)


def test(bench):
    v, ids = X.verdicts(WS / bench / "unseen.jsonl")[EARLY], X.R.unseen_ids(bench)
    assert all(len(v[t]) == ROLLS for t in ids), "the 45 questions first"
    if U.solved(v) <= U.solved(merged_unseen(bench)):
        return print("DONE test: not better than the merged harness on the unseen questions, so not measured", flush=True)
    split, qs = Z.test_ids(bench)
    out = WS / bench / "test.jsonl"
    X.seek_rolls(bench, split, qs, {EARLY: firsts(bench)[EARLY]}, range(TEST_ROLLS), out, "i101t", I.Meter(I.MODEL))
    analyse(bench)


def analyse(bench):
    qs, new = Z.test_ids(bench)[1], X.verdicts(WS / bench / "test.jsonl")[EARLY]
    old = dict(N.table(bench))
    Z.WS = N.MERGED
    old["merged"] = Z.table(bench)["merged+answer"]
    if any(len(v.get(t, [])) != TEST_ROLLS for v in (new, old["H0"], old["merged"]) for t in qs):
        return print("not complete: no verdict", flush=True)
    share = lambda v: sum(sum(v[t]) / len(v[t]) for t in qs) / len(qs)
    print(f"{EARLY}: {share(new):.1%}; H0 {share(old['H0']):.1%}; merged harness {share(old['merged']):.1%}")
    res, ok = sorted(((Z.compare(new, old[b], qs), b) for b in ("H0", "merged")), key=lambda x: x[0][3]), True
    for j, ((m, lo, hi, p, w, l), b) in enumerate(res):
        ok = ok and p <= Z.ALPHA / (len(res) - j)
        print(f"{EARLY} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}: {'pass' if ok else 'no'}")
    print("DONE test", flush=True)


def rivals(bench) -> dict:
    """name -> root: the harness I-85 delivers and the final harness of every repeat of B1; empty while one of them is missing"""
    f = [LAB / bench / "final.json"] + [C.RUNS / (f"b1k{s}") / bench / "final.json" for s in B1K]
    if not all(x.exists() for x in f):
        return {}
    return {"lab": Path(json.loads(f[0].read_text())["root"])} | {f"b1{s}": Path(json.loads(x.read_text())["final_root"]) for s, x in zip(B1K, f[1:])}


def pooled(v, arms, ids) -> dict:
    """question -> the verdicts of these arms together: all repeats count the same"""
    return {t: [x for a in arms for x in v[a][t]] for t in ids}


def versus(bench):
    C.use_protocol(C.MEDIUM)
    split, qs = Z.test_ids(bench)
    arms, out = rivals(bench), WS / bench / "versus.jsonl"
    if not arms:
        return print("not yet: the delivered harness or a repeat of B1 is missing", flush=True)
    X.seek_rolls(bench, split, qs, arms, range(TEST_ROLLS), out, "i101v", I.Meter(I.MODEL))
    v, b1 = X.verdicts(out), [a for a in arms if a != "lab"]
    if any(len(v[a].get(t, [])) != TEST_ROLLS for a in arms for t in qs):
        return print("not complete: no verdict", flush=True)
    for a in arms:
        s = X.spent(X.of(out, a))
        print(f"  {a}: {U.solved(v[a]):.1%}; per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls", flush=True)
    m, lo, hi, p, w, l = Z.compare(v["lab"], pooled(v, b1, qs), qs)
    print(f"lab - mean of the {len(b1)} repeats of B1: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}: "
          f"{'pass' if p <= Z.ALPHA else 'no: the gain comes from the right and the designer'}\nDONE versus", flush=True)


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    {"unseen": unseen, "blind": blind, "blindwide": blindwide, "test": test, "analyse": analyse, "versus": versus}[cmd](bench)
    sys.stdout.flush()
    os._exit(0)  # the module processes end with this one
