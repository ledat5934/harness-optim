"""I-77 kill test. usage: i77_answer_headroom.py N OUT.jsonl ; train only, aggregates printed only.
Stored runs of the main pipeline's search: one model call re-reads everything the run had read and answers again. How many lost answers
come back, and how many good ones are lost? My probe: neither it nor its numbers enter a harness or an agent's prompt."""
import collections, json, random, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path[:0] = ['.', 'scripts']
import i69_run as I, i76_run as R
from baselines import b4_tool as T
from baselines.b4_milestone import norm
from benchmarks.browsecomp_plus import adapter as A
from benchmarks.common import truncate
N, OUT = int(sys.argv[1]), Path(sys.argv[2])
D = json.loads(Path('results/i76/data.json').read_text()); ids = set(D['evidence'])
kinds = collections.defaultdict(lambda: collections.defaultdict(list))
for r in R.stored('browsecomp_plus', ids)[1]:
    tx, ans = [], False
    for e in json.loads(Path(r['trajectory_path']).read_text())['events']:
        if e['type'] == 'step' and e['tool'] in ('search', 'get_document'):
            o = truncate(str(e.get('observation') or ''), T.READ); tx.append(json.dumps(e.get('args'), ensure_ascii=False) + '\n' + o)
            ref = norm(D['answers'][r['task_id']]); ans |= bool(ref) and ref in norm(o)
    kinds['shown, failed' if ans and not r['success'] else 'shown, solved' if ans else 'not shown'][r['task_id']].append((r['trajectory_path'], tx))
rng, jobs = random.Random(77), []
for k, by in kinds.items():  # spread over tasks
    pool = [(rng.random(), j, t, x) for t, v in sorted(by.items()) for j, x in enumerate(rng.sample(v, len(v)))]
    jobs += [(k, t, x) for _, _, t, x in sorted(pool, key=lambda z: (z[1], z[0]))[:N if k != 'not shown' else N // 4]]
client, lock = I.Meter(I.MODEL), threading.Lock()
def one(j):
    k, t, (path, tx) = j
    body = '\n\n'.join(f'### Result {i}\n{x}' for i, x in enumerate(tx, 1))[:400000]
    m = f"Question: {D['question'][t]}\n\nBelow is everything that searches in a document collection returned.\n\n{body}\n\nAnswer the question from these results. Go through the possible answers and compare each with every condition of the question; give the best one even if not every condition can be checked. End with a line `Exact Answer: ...`."
    r = client.chat([{'role': 'user', 'content': m}], tag='h:browsecomp_plus', max_tokens=8000)
    env = A.BCPEnv(t, client); env.answer = r.content or ''
    ok = env.evaluate()[0]
    with lock: open(OUT, 'a').write(json.dumps({'kind': k, 'task': t, 'ok': ok, 'tokens': r.prompt_tokens + r.completion_tokens}) + '\n')
with ThreadPoolExecutor(8) as ex: list(ex.map(one, jobs))
rows = [json.loads(l) for l in open(OUT)]
print('runs of each kind', {k: sum(map(len, v.values())) for k, v in kinds.items()})
for k in kinds:
    by = collections.defaultdict(list)
    for r in rows:
        if r['kind'] == k: by[r['task']].append(r['ok'])
    n = sum(map(len, by.values()))
    print(f"{k}: {n} runs on {len(by)} tasks, right after re-reading {sum(map(sum, by.values())) / max(1, n):.0%}, mean over tasks {sum(sum(v) / len(v) for v in by.values()) / max(1, len(by)):.0%}")
print('tokens', client.used)
