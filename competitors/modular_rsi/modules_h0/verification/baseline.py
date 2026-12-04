"""H0 verification: accept the first `finish` call (no extra confirmation)."""
from __future__ import annotations

from harbor.agents.terminus_2_modular.protocols import AgentLoopState, ModuleCtx


class H0AcceptFinish:
    NAME = "baseline"
    DESCRIPTION = "H0 verification: terminate as soon as the agent calls finish once."
    PARAMS_SCHEMA = {"required_consecutive": "int (default 1)"}
    NICHE = {"strictness": "accept first finish"}

    def __init__(self, required_consecutive: int = 1):
        self.required = max(1, required_consecutive)

    async def should_terminate(self, state: AgentLoopState, ctx: ModuleCtx) -> tuple[bool, str]:
        consec = getattr(state, "consecutive_complete_signals", 0)
        if consec >= self.required:
            return True, "finish called"
        return False, ""


def register(library):
    library.register(
        type_="verification",
        name=H0AcceptFinish.NAME,
        factory=lambda params: H0AcceptFinish(required_consecutive=int(params.get("required_consecutive", 1))),
        description=H0AcceptFinish.DESCRIPTION,
        params_schema=H0AcceptFinish.PARAMS_SCHEMA,
        niche=H0AcceptFinish.NICHE,
    )
