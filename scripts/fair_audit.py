"""Were the stored test runs of all methods made under the same settings? Prints totals only (no task names, no contents).
usage: python scripts/fair_audit.py terminal_bench2|appworld|browsecomp_plus"""
import collections, datetime, json, re, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = sys.argv[1]
DIR = ROOT / "results" / ("tb2mid" if BENCH == "terminal_bench2" else "medium_luna6low")


def main():
    seen = collections.defaultdict(list)
    for f in sorted(DIR.glob(f"*_{BENCH}.jsonl")):
        for line in f.open(encoding="utf-8"):
            r = json.loads(line)
            tag = str(r.get("run_tag", ""))
            if "test" not in (r.get("split") or "") and "_test" not in tag and r.get("phase") != "test":
                continue
            m = re.match(r"(h0|b1|b2|b3eval|b3|b4[a-z0-9]*)", tag) or re.match(r"(h0|b1|b2|b3eval|b3|b4[a-z0-9]*)", f.name)
            seen[m[1] if m else f.stem].append(r)
    for name, rs in sorted(seen.items()):
        ok = [r for r in rs if not r.get("error")]
        models, caps, limits, last, wall, calls, steps, times = collections.Counter(), collections.Counter(), set(), 0, [], [], [], []
        for r in ok:
            p = Path(r.get("trajectory_path") or "/none")
            models[str(r.get("model"))] += 1
            steps.append(r.get("steps") or r.get("n_steps") or 0)
            if not p.is_file():
                caps["no file"] += 1
                continue
            times.append(p.stat().st_mtime)
            info = r.get("info") or {}
            last += bool(info.get("timeout"))
            if info.get("agent_s"):
                wall.append(info["agent_s"])
        day = lambda t: datetime.datetime.utcfromtimestamp(t).strftime("%d/%m")
        print(f"{name:12s} runs {len(ok):4d} errors {len(rs) - len(ok):3d} tasks {len({r['task_id'] for r in ok}):3d} models {dict(models)} "
              f"solved {sum(bool(r.get('success')) for r in ok) / max(1, len(ok)):.1%} median steps {statistics.median(steps) if steps else 0} max steps {max(steps, default=0)} "
              f"out of time {last} median agent s {statistics.median(wall) if wall else None} files {day(min(times)) + '-' + day(max(times)) if times else None} {dict(caps)}")


main()
