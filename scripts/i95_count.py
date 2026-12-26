"""I-95, zero-token count on stored TRAIN runs of AppWorld: how many failures leave a trace that a tool could have shown?

  python scripts/i95_count.py

Runs = the replayed train runs of I-83 (results/i83/appworld/base.jsonl, set 'base'). Static reading of the code each run executed; every sign is counted in failed runs
and in solved runs of the SAME tasks, because a sign that solved runs show as often explains nothing. My own probe: aggregate numbers only, never shown to an agent."""
from __future__ import annotations

import ast
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"api_docs", "supervisor"}
READ = re.compile(r"^(show|search|get|login|download|logout|check|list|view)")


def calls(code):
    """[(app, api, keyword names)] in source order; aliases of `apis` are not followed."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Attribute):
            app, base = n.func.value.attr, n.func.value.value
            if isinstance(base, ast.Name) and base.id == "apis":
                out.append((n.lineno, app, n.func.attr, {k.arg for k in n.keywords}, {k.arg: k.value.value for k in n.keywords if isinstance(k.value, ast.Constant)}))
    return [x[1:] for x in sorted(out, key=lambda x: x[0])]


def signs(path):
    t = json.loads(Path(path).read_text())
    docs, paged, used, wrote, last_write, last_read, errors, err_last, cut, i = set(), {}, set(), set(), -1, -1, 0, False, False, 0
    for e in t["events"]:
        if e["type"] != "step":
            continue
        obs, cs = str(e.get("observation") or ""), calls(str((e.get("args") or {}).get("code") or ""))
        bad = "Traceback" in obs or "Response status code is" in obs or "Exception" in obs
        errors, err_last = errors + bad, bad
        cut |= "truncated" in obs[-400:].lower()
        for app, api, kw, const in cs:
            i += 1
            if app == "api_docs":
                if api == "show_api_doc":
                    docs.add((const.get("app_name"), const.get("api_name")))
                    if "page_index" in obs:
                        paged.setdefault((const.get("app_name"), const.get("api_name")), False)
            elif app not in SKIP:
                used.add((app, api))
                if "page_index" in kw:
                    paged[app, api] = True
                if READ.match(api):
                    last_read = i
                else:
                    wrote.add((app, api)); last_write = i
    return {"used": used, "wrote": wrote, "nodoc": bool({u for u in used if not u[1] == "login"} - docs), "onepage": any(not v and k in used for k, v in paged.items()),
            "errors": errors > 0, "manyerrors": errors >= 3, "lasterror": err_last, "cut": cut, "blindwrite": bool(wrote) and last_write > last_read, "info": t.get("eval_info") or {}}


def main():
    rows = [json.loads(l) for l in open(ROOT / "results/i83/appworld/base.jsonl")]
    by = collections.defaultdict(list)
    for r in rows:
        if r["before"] == r["ok"]:
            by[r["task"]].append((r["ok"], signs(r["path"])))
    mixed = {t: v for t, v in by.items() if 0 < sum(ok for ok, _ in v) < len(v)}
    F = [(t, s) for t, v in by.items() for ok, s in v if not ok]
    print(f"{len(by)} tasks, {sum(map(len, by.values()))} runs, {len(F)} failed; tasks with both kinds: {len(mixed)} ({sum(1 for t, _ in F if t in mixed)} failed runs)")
    for k in ("onepage", "nodoc", "errors", "manyerrors", "lasterror", "cut", "blindwrite"):
        bad = [s[k] for t, s in F]
        f = [sum(s[k] for ok, s in v if not ok) / sum(not ok for ok, _ in v) for v in mixed.values()]
        g = [sum(s[k] for ok, s in v if ok) / sum(ok for ok, _ in v) for v in mixed.values()]
        print(f"  {k:<11} all failed runs {sum(bad) / len(bad):4.0%} | same tasks: failed {sum(f) / len(f):4.0%}, solved {sum(g) / len(g):4.0%}")
    miss = extra = both = 0
    n = 0
    for t, v in mixed.items():
        good = [s["wrote"] for ok, s in v if ok]
        core, seen = set.intersection(*good), set.union(*good)
        for ok, s in v:
            if not ok:
                n += 1
                m, x = bool(core - s["wrote"]), bool(s["wrote"] - seen)
                miss += m; extra += x; both += m or x
    print(f"  state-changing APIs, {n} failed runs of mixed tasks: lacks one that every solved run used {miss / n:.0%}; uses one that no solved run used {extra / n:.0%}; either {both / n:.0%}")
    info = [s["info"] for _, s in F]
    print("  keys of eval_info:", collections.Counter(k for i in info for k in i).most_common(8))


if __name__ == "__main__":
    main()
