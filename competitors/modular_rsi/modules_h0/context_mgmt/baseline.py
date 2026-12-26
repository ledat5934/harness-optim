"""H0 context management: sliding window over the message history, no summarization.

The agent_loop keeps the FULL history in `chat.messages` (OpenAI-format dicts: the first user message, then
assistant turns with their tool / observation replies). `maybe_compress` returns a Chat holding the VIEW to send
this step (the agent_loop prepends the system prompt and does not overwrite its history with it):
- the first user message (instruction + initial observation) is pinned;
- only the last 30 assistant turns are kept, with a note saying how many earlier steps were omitted;
- tool outputs inside the kept turns are capped at 6000 chars.
`force_summarize` (called on a context-length error) returns the same view: H0 has no summarizer.
"""
from __future__ import annotations

from harbor.agents.terminus_2_modular.protocols import CompressResult, ModuleCtx
from harbor.llms.chat import Chat

KEEP_TURNS = 30
CTX_OBS_CHARS = 6000


def window(history: list[dict], keep_turns: int = KEEP_TURNS, obs_chars: int = CTX_OBS_CHARS) -> list[dict]:
    if not history:
        return []
    head, rest = history[0], history[1:]
    groups, cur = [], []
    for m in rest:
        if m.get("role") == "assistant" and cur:
            groups.append(cur)
            cur = []
        cur.append(m)
    if cur:
        groups.append(cur)
    dropped = max(0, len(groups) - keep_turns)
    msgs = [head]
    if dropped:
        msgs.append({"role": "user", "content": f"[{dropped} earlier steps omitted from context]"})
    for g in groups[dropped:]:
        for m in g:
            if m.get("role") == "tool" and len(m.get("content") or "") > obs_chars:
                c = m["content"]
                m = {**m, "content": c[:obs_chars] + f"\n...[truncated {len(c) - obs_chars} chars]"}
            msgs.append(m)
    return msgs


class H0SlidingWindow:
    NAME = "baseline"
    DESCRIPTION = ("H0 sliding window: pinned first message + last 30 assistant turns, tool outputs capped at "
                   "6000 chars; no summarization.")
    PARAMS_SCHEMA = {"keep_turns": "int (default 30)", "obs_chars": "int (default 6000)"}
    NICHE = {"strategy": "sliding window"}

    def __init__(self, keep_turns: int = KEEP_TURNS, obs_chars: int = CTX_OBS_CHARS, **_ignored):
        self.keep_turns = keep_turns
        self.obs_chars = obs_chars

    def _view(self, chat: Chat) -> Chat:
        view = Chat(model=chat._model)
        view._messages = window(list(chat.messages), self.keep_turns, self.obs_chars)
        return view

    async def maybe_compress(self, chat: Chat, original_instruction: str, ctx: ModuleCtx) -> CompressResult:
        return CompressResult(chat=self._view(chat))

    async def force_summarize(self, chat: Chat, original_instruction: str, ctx: ModuleCtx) -> CompressResult:
        return CompressResult(chat=self._view(chat))

    def get_subagent_metrics(self) -> dict:
        return {}


def register(library):
    library.register(
        type_="context_mgmt",
        name=H0SlidingWindow.NAME,
        factory=lambda params: H0SlidingWindow(
            keep_turns=int(params.get("keep_turns", KEEP_TURNS)),
            obs_chars=int(params.get("obs_chars", CTX_OBS_CHARS)),
        ),
        description=H0SlidingWindow.DESCRIPTION,
        params_schema=H0SlidingWindow.PARAMS_SCHEMA,
        niche=H0SlidingWindow.NICHE,
    )
