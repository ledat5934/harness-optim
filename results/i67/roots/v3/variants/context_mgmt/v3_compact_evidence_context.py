"""Context management with a compact digest of evidence from older history."""
from __future__ import annotations

import re


class CompactEvidenceContext:
    def __init__(
        self,
        keep_turns: int = 30,
        max_obs_chars: int = 6000,
        extra_system: str = "",
        history_threshold: int = 40000,
        digest_chars: int = 6000,
    ):
        self.keep_turns = keep_turns
        self.max_obs_chars = max_obs_chars
        self.extra_system = extra_system
        self.history_threshold = history_threshold
        self.digest_chars = digest_chars

    def build(self, system, task, history, memory_notes):
        sys_parts = [system]
        if task.guidance:
            sys_parts.append(task.guidance)
        if self.extra_system:
            sys_parts.append(self.extra_system)
        if memory_notes:
            sys_parts.append("Notes from previous experience:\n" + memory_notes)

        messages = [{"role": "system", "content": "\n\n".join(sys_parts)}]
        if not history:
            return messages

        head, rest = history[0], history[1:]
        groups, current = [], []
        for message in rest:
            if message["role"] == "assistant" and current:
                groups.append(current)
                current = []
            current.append(message)
        if current:
            groups.append(current)

        # The loop appends each executed result to history, so this reflects
        # the run's accumulated result text, including the current observation.
        history_chars = sum(
            len(str(message.get("content") or ""))
            for message in rest
            if message["role"] in ("tool", "user")
        )
        compact = history_chars >= self.history_threshold and len(groups) > self.keep_turns
        dropped = max(0, len(groups) - self.keep_turns)
        kept = groups[dropped:]

        messages.append(head)
        if dropped:
            if compact:
                digest = self._digest(groups[:dropped])
                omitted = f"[{dropped} earlier steps omitted from context]"
                if digest:
                    omitted += "\nCompact evidence from omitted steps:\n" + digest
                messages.append({"role": "user", "content": omitted})
            else:
                messages.append({
                    "role": "user",
                    "content": f"[{dropped} earlier steps omitted from context]",
                })

        for group in kept:
            for message in group:
                if message["role"] == "tool" and len(message.get("content") or "") > self.max_obs_chars:
                    content = message["content"]
                    message = {
                        **message,
                        "content": content[: self.max_obs_chars]
                        + f"\n...[truncated {len(content) - self.max_obs_chars} chars]",
                    }
                messages.append(message)
        return messages

    def _digest(self, groups):
        seen = set()
        entries = []
        for group_index, group in enumerate(groups, 1):
            for message in group:
                content = str(message.get("content") or "").strip()
                if not content:
                    continue
                if message["role"] == "tool":
                    kind = "source"
                    label = message.get("name") or message.get("tool_call_id") or "tool"
                elif message["role"] == "user":
                    kind = "result"
                    label = "observation"
                else:
                    continue

                normalized = re.sub(r"\s+", " ", content)
                key = (kind, normalized.casefold())
                if key in seen:
                    continue
                seen.add(key)
                entry = f"[older step {group_index}; {kind}: {label}] {normalized}"
                entries.append(entry)

        marker = "[older detail omitted; repeated evidence deduplicated]"
        if not entries:
            return marker
        output = []
        used = len(marker)
        for entry in entries:
            remaining = self.digest_chars - used
            if remaining <= 0:
                break
            if len(entry) > remaining:
                entry = entry[:remaining]
            output.append(entry)
            used += len(entry) + 1
        return "\n".join(output) + "\n" + marker


def register(reg):
    reg.register(
        "context_mgmt",
        "v3_compact_evidence_context",
        lambda c: CompactEvidenceContext(**c),
        "Pins the task and recent turns; when accumulated history is large, summarizes distinct evidence from omitted turns.",
    )
