"""H0 observation: the last command output, truncated head+tail to 8000 chars.

The `tools` module stores each command's output (stdout+stderr + exit code) in `ctx.shared.h0_last_output`;
this module turns it into the text fed back to the LLM, exactly like H0 (`truncate(obs, 8000)`).
"""
from __future__ import annotations

from harbor.agents.terminus_2_modular.protocols import ModuleCtx, ObsResult, ObsState

OBS_CHARS = 8000


def truncate(text: str, limit: int) -> str:
    text = "" if text is None else str(text)
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + f"\n...[truncated {len(text) - limit} chars]...\n" + text[-half:]


class H0Observation:
    NAME = "baseline"
    DESCRIPTION = "H0 observation: last command output (stdout+stderr+exit code), head+tail truncated to 8000 chars."
    PARAMS_SCHEMA = {"max_chars": "int (default 8000)"}
    NICHE = {"source": "last command output"}

    def __init__(self, max_chars: int = OBS_CHARS):
        self.max_chars = max_chars

    async def capture(self, prev: ObsState, ctx: ModuleCtx) -> tuple[ObsResult, ObsState]:
        raw = getattr(ctx.shared, "h0_last_output", "") or ""
        text = truncate(raw, self.max_chars)
        return ObsResult(text=text), ObsState(prev_terminal=raw)


def register(library):
    library.register(
        type_="observation",
        name=H0Observation.NAME,
        factory=lambda params: H0Observation(max_chars=int(params.get("max_chars", OBS_CHARS))),
        description=H0Observation.DESCRIPTION,
        params_schema=H0Observation.PARAMS_SCHEMA,
        niche=H0Observation.NICHE,
    )
