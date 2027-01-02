"""I-69 BIG-MOVE: whole-run mechanisms, found by a literature-searching agent, judged by full runs.

The local stage of the pipeline (b4_comp) asks for one step condition and one component edit. This stage asks for a
mechanism that may span components and act on the whole run:

  brief      code turns the training runs of H0 into benchmark-neutral facts
  research   an agent looks for mechanisms (arm R: paper search tools; arm N: the same prompt without tools) and
             submits mechanism cards
  architect  one card -> a full harness root (any components), gated: registry, leak lint, a few real episodes
  tune       a tried mechanism, its measured outcome and its failed runs -> a revised version of the SAME mechanism

The prompts say what to investigate and what the answer must contain; they never name, suggest or rank a mechanism.
Every mechanism in a final harness comes from the model or from the papers it found. Search queries and results are
stripped of the names of our benchmarks. The action budget of the environment is enforced here by code.
"""
from __future__ import annotations

import html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from baselines import common as C
from baselines.proposer_io import apply_files, gate_hint, reply_files
from benchmarks.common import StepResult

MAX_CALLS = 16          # paper-tool calls of one research session
PER_TURN = 3            # calls executed per reply: later searches must be able to use earlier results
CALLS_PER_STEP = 4      # model calls a run may make per allowed environment action
MAX_LITERAL = 1500      # longest string constant: a mechanism may carry instructions of its own
OUT_CHARS = 7000
NAMES = re.compile(r"browse\W*comp(?:\W*plus)?|bcp\b|app\W*world|terminal\W*bench(?:\W*2)?|alf\W*world|tb2?\b", re.I)
SLOTS = "agent_loop|context_mgmt|tool_policy|memory|verifier"
ALLOWED = re.compile(rf"^(variants/({SLOTS})/[a-z0-9_]+\.py|bundle\.json|system_prompt\.txt)$")


# ---------------------------------------------------------------- running a candidate under the benchmark's rules
class CallCap(RuntimeError):
    pass


def _limits(env, llm, task, stats, calls=None):
    """(env, llm) as a component may see them: the action budget holds whatever the loop does, the number of model
    calls is bounded, and nothing of the environment but `step` is reachable by name."""
    cap = calls or CALLS_PER_STEP * task.max_steps
    fin = getattr(task, "finish_tool", "") or None

    class Env:
        def step(self, tool, args):
            if tool != fin and stats["actions"] >= task.max_steps:
                stats["refused"] += 1
                return StepResult("The action budget of this task is used up; no further tool call is executed."
                                  + (f" Only `{fin}` is still accepted." if fin else ""))
            stats["actions"] += tool != fin
            return env.step(tool, args)

    class Llm:
        model = getattr(llm, "model", None)

        def chat(self, *a, **k):
            if stats["calls"] >= cap:
                raise CallCap(f"more than {cap} model calls in one run")
            stats["calls"] += 1
            r = llm.chat(*a, **k)
            stats["tokens"] += r.prompt_tokens + r.completion_tokens
            if not (getattr(r, "content", "x") or "").strip() and not getattr(r, "tool_calls", None):  # e.g. a history the provider does not accept
                stats["empty"] = stats.get("empty", 0) + 1
            return r
    return Env(), Llm()


class Guarded:
    """harness_factory for baselines.common.evaluate."""

    def __init__(self, root, budget=None):  # budget = (tool calls, model calls) of a run instead of the benchmark's
        from h0.compose import LazyHarness
        self.h, self.last, self.budget = LazyHarness(root), None, budget

    def run(self, task, env, llm, rec):
        stats = {"actions": 0, "refused": 0, "calls": 0, "tokens": 0}
        if self.budget:
            task.max_steps = self.budget[0]
            rec.note("budget", tool_calls=self.budget[0], model_calls=self.budget[1])
        from baselines import b4_answer as A
        from baselines import b4_beside as BS
        from baselines import b4_close as CL
        from baselines import b4_newtool as NT
        from baselines import b4_tool as T
        from baselines import b4_seeker as S
        seek = S.attach(self.h.root, task, env, llm, rec)  # a harness with its own search agent (I-85) ...
        env, own = (seek, seek.n) if seek else T.attach(self.h.root, task, env)  # ... or its own search tool (I-76)
        env = part = A.attach(self.h.root, task, env, llm, rec)  # ... and its own last part (I-77), with its own call limit
        e, m = _limits(env, llm, task, stats, self.budget and self.budget[1])
        new = NT.source(self.h.root)  # ... and tools it answers itself (v30)
        new = new and NT.NewTools(new, task, e, m, rec, lambda: stats["actions"], own=llm)
        e = new.env if new else e
        src = CL.source(self.h.root)
        w = src and CL.Watch(e, m)  # ... and a part that goes on, with the tools, where the loop ended (I-83)
        closing, (he, hm) = {}, (w.env, w.llm) if w else (e, m)
        side = BS.source(self.h.root)  # ... and one that accompanies the whole run (I-104)
        side = side and BS.Beside(side, task, he, hm, rec, lambda: stats["actions"], own=llm)
        try:
            out = self.h.run(task, side.env if side else he, side.llm if side else hm, rec)
            if side:
                closing = {"beside_" + k: v for k, v in side.finish().items()}
            if new:
                closing |= {"newtool_" + k: v for k, v in new.finish().items()}
            if w:
                closing |= {"closing_" + k: v for k, v in CL.apply(src, task, w.steps, env, llm, rec, max(0, task.max_steps - stats["actions"])).items()}
            return out
        finally:
            if seek:
                seek.close()
            self.last = self.h.last
            if self.last is not None:
                self.last.meta = {**(self.last.meta or {}), "limits": {**stats, **(own or {}), **(part.n if isinstance(part, A.AnswerEnv) else {}),
                                                                             **closing}}


def evaluate(bench, split, ids, root, client, tag, out, workers, label, budget=None):
    def factory():
        return Guarded(root, budget)
    factory.proc_spec = {"guarded": True, "budget": budget}
    return C.evaluate(bench, split, ids, root, client, tag, out, workers=workers, label=label, harness_factory=factory)


# ---------------------------------------------------------------- paper tools
def mask(text: str) -> str:
    return NAMES.sub("[a benchmark]", text)


def _plain(t: str) -> str:
    t = re.sub(r"(?s)<(script|style|math|annotation)\b.*?</\1>", " ", t)
    t = re.sub(r"(?i)</(p|h[1-6]|li|section|tr|figcaption)>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n", t))


class Papers:
    """search_papers / read_paper over public services, cached on disk; ids seen are the only valid sources."""
    lock, last = threading.Lock(), [0.0]

    def __init__(self, cache: Path, check_query=None):
        self.cache, self.seen, self.read, self.check = Path(cache), {}, set(), check_query
        self.cache.mkdir(parents=True, exist_ok=True)

    def _get(self, url: str) -> str:
        import hashlib
        f = self.cache / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".txt")
        if f.exists():
            return f.read_text(encoding="utf-8")
        for k in range(4):
            with self.lock:  # the public arXiv API asks for one request every three seconds
                time.sleep(max(0.0, 3.1 - (time.time() - self.last[0])))
                self.last[0] = time.time()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "research-script/1.0"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    t = r.read().decode("utf-8", "replace")
                f.write_text(t, encoding="utf-8")
                return t
            except Exception as e:
                err = e
                time.sleep(4 * 2 ** k)
        raise RuntimeError(f"not available now ({type(err).__name__})")

    def search_papers(self, query: str = "", **_) -> str:
        q = str(query).strip()
        if not q:
            return "error: empty query"
        if NAMES.search(q):
            return "error: describe the problem or the mechanism; a benchmark's name is not allowed in a query"
        bad = self.check(q) if self.check else None
        if bad:
            return f"error: the query must be general ({bad})"
        words = re.findall(r"[A-Za-z][A-Za-z\-]+", q)[:8]
        found = {}
        urls = ["https://huggingface.co/api/papers/search?" + urllib.parse.urlencode({"q": q}),
                "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
                    {"search_query": " AND ".join(f"all:{w}" for w in words), "max_results": 8,
                     "sortBy": "relevance"})]
        errs = []
        for i, u in enumerate(urls):
            try:
                t = self._get(u)
                if i == 0:
                    for x in json.loads(t)[:8]:
                        p = x.get("paper") or {}
                        found.setdefault(str(p.get("id")), (p.get("title") or "", p.get("summary") or ""))
                else:
                    for e in re.findall(r"(?s)<entry>(.*?)</entry>", t):
                        m = re.search(r"arxiv\.org/abs/([0-9.]+)", e)
                        if m:
                            g = [html.unescape((re.search(rf"(?s)<{k}>(.*?)</{k}>", e) or [0, ""])[1])
                                 for k in ("title", "summary")]
                            found.setdefault(m[1], (g[0], g[1]))
            except Exception as e:
                errs.append(str(e))
        if not found:
            return "no papers found" + (f" ({'; '.join(errs)})" if errs else "")
        rows = []
        for i, (t, s) in list(found.items())[:10]:
            self.seen[i] = mask(" ".join(t.split()))
            rows.append(f"[{i}] {self.seen[i]}\n    {mask(' '.join(s.split()))[:520]}")
        return "\n".join(rows)[:OUT_CHARS]

    def read_paper(self, paper_id: str = "", about: str = "", **_) -> str:
        i = str(paper_id).strip().strip("[]").split("v")[0]
        if i not in self.seen:
            return "error: give the id of a paper that a search returned"
        try:
            t = _plain(self._get(f"https://arxiv.org/html/{i}"))
        except Exception as e:
            return f"error: the full text is {e}; read another paper"
        self.read.add(i)
        t = t.split("\nReferences\n")[0]
        ps = [p.strip() for p in t.split("\n") if len(p.strip()) > 120]
        ws = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", about or "")}
        rank = sorted(range(len(ps)), key=lambda k: (-sum(w in ps[k].lower() for w in ws), k))[:9]
        return mask(f"{self.seen[i]} [{i}]: passages about '{about}'\n" + "\n...\n".join(
            ps[k][:900] for k in sorted(rank)))[:OUT_CHARS]


def _tool(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": req}}}


_S = {"type": "string"}
TOOLS = [
    _tool("search_papers", "Search research papers by topic. Returns ids, titles and abstracts.", {"query": _S}, ["query"]),
    _tool("read_paper", "Passages of a paper's full text about a topic.", {"paper_id": _S, "about": _S},
          ["paper_id", "about"])]
FIELDS = {
    "name": "short snake_case name",
    "mechanism": "what the harness does during a run, step by step, complete enough to be programmed: what is "
                 "computed or asked, when, with which inputs, and what happens with the result",
    "addresses": "which fact of the brief it is meant to change",
    "why": "why this mechanism should change that fact for this agent",
    "components": "which components it needs",
    "parameters": "its parameters with starting values",
    "expected": "what should be seen in the runs if it works, and what would show that it does not",
    "cost": "extra model calls and actions per run",
}
SUBMIT = _tool("submit", "Submit the mechanism cards.", {"cards": {"type": "array", "items": {
    "type": "object", "properties": {**{k: {"type": "string", "description": v} for k, v in FIELDS.items()},
                                     "sources": {"type": "array", "items": _S,
                                                 "description": "ids of the papers it is taken from, or empty"}},
    "required": list(FIELDS)}}}, ["cards"])

RESEARCH = """An automatic pipeline improves the harness of an LLM agent: the program around the model that builds its context,
offers tools, runs the loop and decides when a run ends. The model itself is fixed. Your job is to find {n} candidate
MECHANISMS for this harness. A mechanism is something the harness does over the whole run; it may need several
components to change together. Small wording changes are not mechanisms.

## The harness now
{tree}

## What its runs on the training tasks look like ({n_runs} runs, {succ} successful)
{brief}

## Rules of the environment (enforced by code, no mechanism can change them)
- A run may execute at most {max_steps} tool calls; after that only the final answer is accepted.
- A run may make at most {max_calls} model calls. Every model call goes to the same fixed model.
- The harness never learns during a run whether its answer is right.
- Tools offered by the environment: {tools}

## Already tried in this search (success on the training tasks; the harness above has {succ})
{tried}

## How to work
{how}
- Start from the facts above: which of them separates failed runs from successful ones, and what would have to be
  different in a run for it to succeed?
- The {n} cards must be different mechanisms, not versions of one, and different from what was already tried.
- State each mechanism for any task this agent may get. Do not mention a benchmark, a dataset or a particular task.
- Describe it so completely that a programmer who has not read your sources can build it.
Finish by calling `submit` with exactly {n} cards."""
HOW_R = """- You have two tools: `search_papers` and `read_paper`, {calls} calls in total. Search for work on the failures you see in the
  facts, open the papers whose mechanism could change them, read how it works, and choose the ones that fit THIS harness
  and THESE facts. At most {per_turn} calls are executed per reply, so let later searches build on what earlier ones
  returned. Every card must be taken from at least one paper you opened: give the ids in `sources`."""
HOW_N = "- Work from what you know."


def _cards(args: dict, n: int, papers: Papers | None, check) -> list[dict]:
    cs = args.get("cards")
    if isinstance(cs, str):
        cs = json.loads(cs)
    if not isinstance(cs, list) or len(cs) < n:
        raise ValueError(f"`cards` must be a list of {n} cards")
    out = []
    for c in cs[:n]:
        if not isinstance(c, dict):
            raise ValueError("every card must be an object")
        miss = [k for k in FIELDS if not str(c.get(k) or "").strip()]
        if miss:
            raise ValueError(f"card {c.get('name')!r} lacks {miss}")
        if len(str(c["mechanism"])) < 200:
            raise ValueError(f"card {c['name']!r}: `mechanism` is too short to be programmed")
        text = " ".join(str(c[k]) for k in FIELDS)
        if NAMES.search(text):
            raise ValueError(f"card {c['name']!r} names a benchmark")
        bad = check(text) if check else None
        if bad:
            raise ValueError(f"card {c['name']!r}: {bad}")
        src = [str(s).strip("[] ").split("v")[0] for s in c.get("sources") or []]
        c = {k: str(c[k]) for k in FIELDS}
        c["name"] = re.sub(r"[^a-z0-9]+", "_", c["name"].lower()).strip("_")[:40] or "card"
        c["sources"] = [s for s in src if papers is not None and s in papers.read]
        if papers is not None and not c["sources"]:
            raise ValueError(f"card {c['name']!r} is not taken from a paper you opened with `read_paper` "
                             f"(opened: {sorted(papers.read)}, sources given: {src})")
        out.append(c)
    return out


def research(client, bench: str, ctx: dict, n: int, tried: str, papers: Papers | None, check=None, log=None) -> dict:
    """One session -> {"cards": [...], "calls": n, "why": last rejection}. papers=None is the arm without search."""
    prompt = RESEARCH.format(n=n, tried=tried or "nothing yet", max_calls=CALLS_PER_STEP * ctx["max_steps"],
                             how=HOW_R.format(calls=MAX_CALLS, per_turn=PER_TURN) if papers is not None else HOW_N,
                             **{k: ctx[k] for k in ("tree", "n_runs", "succ", "brief", "max_steps", "tools")})
    msgs, used, sub, why, cards = [{"role": "user", "content": prompt}], 0, 0, "", []
    for _ in range(MAX_CALLS + 10):
        last = papers is None or used >= MAX_CALLS
        r = client.chat(msgs, tools=[SUBMIT] if last else TOOLS + [SUBMIT], tag=f"b4:{bench}:research", max_tokens=12000,
                        tool_choice={"type": "function", "function": {"name": "submit"}} if last else None)
        calls = r.tool_calls or []
        if not calls:
            msgs += [{"role": "assistant", "content": r.content or "(no text)"},
                     {"role": "user", "content": "Use a tool, or submit."}]
            continue
        msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
        ran = 0
        for tc in calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
                assert isinstance(args, dict)
            except Exception:
                args, res = None, "error: the arguments are not a JSON object"
            if args is None:
                sub += name == "submit"
            elif name == "submit":
                sub += 1
                try:
                    cards, res = _cards(args, n, papers, check), "accepted"
                except Exception as e:
                    why = str(e)[:500]
                    res = f"rejected: {why}\nCorrect it and submit all {n} cards again."
            elif papers is None or used >= MAX_CALLS or name not in ("search_papers", "read_paper"):
                res = "not available: submit"
            elif ran >= PER_TURN:
                res = f"not executed: at most {PER_TURN} calls per reply; decide after reading the results above"
            else:
                used, ran = used + 1, ran + 1
                res = getattr(papers, name)(**args) + f"\n({MAX_CALLS - used} calls left)"
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": res})
        if cards or sub >= 4:
            break
    if log is not None:
        Path(log).write_text(json.dumps(msgs, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return {"cards": cards, "calls": used, "submits": sub, "why": "" if cards else why or "no submission"}


# ---------------------------------------------------------------- code
BUILD = """You program one mechanism into the harness of an LLM agent. The model is fixed; only the harness changes.

## Interfaces
```python
{protocols}
```
`env.step(tool, args)` returns a StepResult. `llm.chat(messages, tools=None, tag="...", tool_choice=None, temperature=None,
max_tokens=None)` returns an object with `.content` (text) and `.tool_calls` (native calls); pass every response the run
uses to `rec.llm(resp, step=state.step)` and every executed tool call to `rec.step(tool, args, observation)`.

## The harness you start from
{code}

## The mechanism to program
{card}
{outcome}
## What saved runs of the harness look like
{brief}

## Rules
- Answer with the complete content of every file you add or replace, each as
### FILE: <path>
```python
...
```
  Paths: `variants/<component>/<new_name>.py` for the components agent_loop, context_mgmt, tool_policy, memory, verifier;
  `bundle.json` (which variant each component uses, e.g. {{"agent_loop": {{"name": "x", "config": {{}}}}}}; components not
  named stay "default"); optionally `system_prompt.txt`. Never replace a file named default.py. `bundle.json` is required.
- Every variant file ends with `def register(reg): reg.register("<component>", "<name>", lambda c: Class(**c), "...")`.
- At most {max_steps} tool calls are executed per run (enforced outside your code) and at most {max_calls} model calls; a run that
  makes more model calls fails. A task may have no `finish_tool` (then the environment ends the run).
- Message histories must stay valid: every native tool call is answered by one tool message with its id.
- Program the whole mechanism, not a reduced form of it. It must work on any task: no task content, no benchmark names, no
  facts about particular tasks. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access. No attribute named `evaluate`.
{feedback}"""
REVISE = """
## This mechanism was already programmed and run (its files are above)
{result}
Improve THIS mechanism; do not replace it by another one. From the result and the failed runs below, decide what keeps it
from working better: a parameter, a condition, the wording of what the model is asked, the order of its steps, a step that
is missing or one that hurts. Change that and keep what works. State the change in the first lines of your answer.{other}

### Failed runs of this version (shortened)
{fails}
"""


def protocols_text() -> str:
    t = (C.ROOT / "h0" / "protocols.py").read_text(encoding="utf-8")
    return t[t.find("@dataclass"):t.find("SLOTS =")]


def card_text(c: dict) -> str:
    return "\n".join(f"- {k}: {c[k]}" for k in FIELDS)


def used_files(root: Path) -> str:
    """The files in force of a root plus the defaults they may build on."""
    b = json.loads((root / "bundle.json").read_text()) if (root / "bundle.json").exists() else {}
    names = {s: (v if isinstance(v, str) else v.get("name")) for s, v in b.items()}
    fs = [root / "variants" / s / f"{n}.py" for s, n in names.items() if n != "default"]
    fs += [p for p in (root / "bundle.json", root / "system_prompt.txt") if p.exists()]
    fs += sorted((root / "variants").glob("*/default.py"))
    return "\n\n".join(f"### FILE: {f.relative_to(root).as_posix()}\n{f.read_text(encoding='utf-8')}"
                       for f in fs if f.exists())


def lint_root(root: Path, parent: Path, lint) -> str:
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if f.suffix == ".py":
            if (parent / rel).exists() and (parent / rel).read_bytes() == f.read_bytes():
                continue
            why = lint(f.read_text(encoding="utf-8"))
        elif f.name == "system_prompt.txt":
            why = lint("X = (" + "\n".join(repr(l) for l in f.read_text(encoding="utf-8").splitlines() or [""]) + ")")
        else:
            continue
        if why:
            return f"{rel.as_posix()}: {why}"
    return ""


def build(client, bench: str, card: dict, ctx: dict, parent: Path, dest: Path, lint, smoke, imports, tries: int = 4,
          outcome: str = "") -> dict:
    """Card -> gated root. `smoke(root)` runs a few real episodes and returns a problem or ''."""
    why = ""
    for k in range(tries):
        root = Path(f"{dest}_t{k}")
        prompt = BUILD.format(protocols=protocols_text(), code=used_files(parent), card=card_text(card), outcome=outcome,
                              brief=ctx["brief"], max_steps=ctx["max_steps"], max_literal=MAX_LITERAL,
                              max_calls=CALLS_PER_STEP * ctx["max_steps"], imports=", ".join(sorted(imports)),
                              feedback=why)
        C.new_candidate(root, C.H0_ROOT, {"method": "bigmove", "card": card["name"]})
        r = client.chat([{"role": "user", "content": prompt}], tag=f"b4:{bench}:architect", max_tokens=24000,
                        fallback_no_reasoning=True)
        (root.parent / f"{root.name}_reply.txt").write_text(r.content or "", encoding="utf-8")
        files = {p: t for p, t in reply_files(r).items() if not p.endswith("/default.py")}
        written, rejected = apply_files(root, files, ALLOWED)
        why = ""
        if not (root / "bundle.json").exists() or not any(p.endswith(".py") for p in written):
            why = f"the answer must contain bundle.json and at least one variant file (got {sorted(files)}, refused {rejected})"
        if not why:
            why = lint_root(root, C.H0_ROOT, lint)
        if not why:
            ok, glog = C.static_gate(root)
            if not ok:
                why = "it does not load or fails an offline toy run:\n" + glog[-1500:] + gate_hint(glog)
        if not why:
            why = smoke(root)
        if not why:
            return {"root": str(root), "attempts": k + 1}
        prev = "\n\n".join(f"### FILE: {p}\n{t}" for p, t in files.items())[:40000]
        why = f"\n## Your previous attempt was rejected\n{why[:2500]}\n\nThat attempt:\n{prev}\n"
    return {"root": None, "attempts": tries, "why": why[:700]}
