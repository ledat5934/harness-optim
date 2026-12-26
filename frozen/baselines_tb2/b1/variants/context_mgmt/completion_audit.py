"""context_mgmt/completion_audit: sliding window with an end-of-task deliverables audit.

Adds a general instruction to verify every requested deliverable against the task requirements before
calling the finish tool, and to fix any discrepancies found.
"""
from __future__ import annotations


class SlidingWindow:
    def __init__(self, keep_turns: int = 30, max_obs_chars: int = 6000, extra_system: str = ""):
        self.keep_turns, self.max_obs_chars, self.extra_system = keep_turns, max_obs_chars, extra_system

    def build(self, system, task, history, memory_notes):
        sys_parts = [system]
        if task.guidance:
            sys_parts.append(task.guidance)
        if self.extra_system:
            sys_parts.append(self.extra_system)
        sys_parts.append(
            "Before calling the finish tool, audit the task requirements: verify each requested deliverable "
            "against the explicit acceptance criteria, fix any discrepancies you find, and finish only when "
            "the deliverables satisfy those requirements."
        )
        if memory_notes:
            sys_parts.append("Notes from previous experience:\n" + memory_notes)
        msgs = [{"role": "system", "content": "\n\n".join(sys_parts)}]
        if not history:
            return msgs
        head, rest = history[0], history[1:]
        # Keep assistant turns with their replies so native tool-call pairing stays valid.
        groups, cur = [], []
        for m in rest:
            if m["role"] == "assistant" and cur:
                groups.append(cur)
                cur = []
            cur.append(m)
        if cur:
            groups.append(cur)
        dropped = max(0, len(groups) - self.keep_turns)
        kept = groups[dropped:]
        msgs.append(head)
        if dropped:
            msgs.append({"role": "user", "content": f"[{dropped} earlier steps omitted from context]"})
        for group in kept:
            for message in group:
                if message["role"] == "tool" and len(message.get("content") or "") > self.max_obs_chars:
                    content = message["content"]
                    message = {
                        **message,
                        "content": content[: self.max_obs_chars]
                        + f"\n...[truncated {len(content) - self.max_obs_chars} chars]",
                    }
                msgs.append(message)
        return msgs


def register(reg):
    reg.register(
        "context_mgmt",
        "completion_audit",
        lambda c: SlidingWindow(**c),
        "Sliding window with pinned task and an end-of-task audit of requested deliverables and acceptance criteria.",
        config_schema={
            "keep_turns": "int (default 30)",
            "max_obs_chars": "int (default 6000)",
            "extra_system": "str appended to the system prompt (default empty)",
        },
        niche={"strategy": "sliding_window", "summarize": "no", "audit": "deliverables"},
    )
