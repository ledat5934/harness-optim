"""Preserve distinct records in long structured tool observations."""
from __future__ import annotations

import json
import re

from benchmarks.common import truncate


class PreserveResultStructure:
    def __init__(self, max_obs_chars: int = 8000, text_fallback: bool = True):
        self.max_obs_chars = max_obs_chars
        self.text_fallback = text_fallback

    def tools(self, task):
        return task.tools

    def parse(self, resp, task):
        from_default = self._default()
        return from_default.parse(resp, task)

    def _default(self):
        # The registry instance is supplied during construction by the factory.
        return self._delegate

    def format_observation(self, action, result, task):
        text = str(result.observation or "")
        if len(text) < 6000 or len(text) <= self.max_obs_chars:
            return truncate(text, self.max_obs_chars)

        records = _records(text)
        if len(records) < 2:
            return truncate(text, self.max_obs_chars)

        unique = []
        seen = set()
        for record in records:
            key = record.strip()
            if key and key not in seen:
                unique.append(record)
                seen.add(key)
        if len(unique) < 2:
            return truncate(text, self.max_obs_chars)

        budget = self.max_obs_chars
        marker_template = "\n[... {0} distinct records omitted ...]\n"
        selected = []
        left, right = 0, len(unique) - 1
        used = 0

        while left <= right:
            candidates = [unique[left]]
            if right != left:
                candidates.append(unique[right])
            added = sum(len(item) for item in candidates)
            remaining_after = len(unique) - (left + (len(unique) - 1 - right) + len(candidates))
            marker = marker_template.format(max(0, remaining_after))
            separator_cost = 1 if selected else 0
            if used + added + separator_cost + len(marker) > budget:
                break
            selected.extend(candidates)
            used += added + separator_cost
            left += 1
            right -= 1

        omitted = len(unique) - len(selected)
        if not selected or omitted <= 0:
            return truncate(text, self.max_obs_chars)

        marker = marker_template.format(omitted)
        output = "\n".join(selected)
        if len(output) + len(marker) > budget:
            return truncate(text, self.max_obs_chars)
        return output + marker

    def __getattr__(self, name):
        return getattr(self._delegate, name)


def _records(text):
    lines = text.splitlines(keepends=True)
    if len(lines) < 2:
        return []

    records = []
    current = []
    for line in lines:
        stripped = line.strip()
        boundary = (
            not stripped
            or bool(re.match(r"^\s*(?:[-*]\s+|\d+[.)]\s+|\{\s*\"|[\w.-]+\s*[:|])", line))
        )
        if boundary and current:
            records.append("".join(current).rstrip())
            current = []
        if stripped:
            current.append(line)
    if current:
        records.append("".join(current).rstrip())
    return records


def register(reg):
    def factory(config):
        delegate = reg.instantiate("tool_policy", "default", {})
        instance = PreserveResultStructure(
            max_obs_chars=config.get("max_obs_chars", 8000),
            text_fallback=config.get("text_fallback", True),
        )
        instance._delegate = delegate
        return instance

    reg.register(
        "tool_policy",
        "v5_preserve_result_structur",
        factory,
        "Keeps a balanced selection of distinct records in long structured observations.",
    )
