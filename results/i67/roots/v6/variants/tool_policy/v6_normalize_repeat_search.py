"""Normalize exact repeats of search calls before they reach the environment."""
from __future__ import annotations

import copy
import json
import re

from benchmarks.common import truncate
from h0.protocols import Action

_TC_BLOCK = re.compile(r"<tool_call>(.*?)(?:</tool_call>|$)", re.S)
_ARG_KV = re.compile(r"<arg_key>\s*(.*?)\s*</arg_key>\s*<arg_value>(.*?)</arg_value>", re.S)
_FN_BLOCK = re.compile(r"<function=([\w.\-]+)>(.*?)(?:</function>|$)", re.S)
_EXACT = re.compile(r"^\W*exact answer\W*:", re.I | re.M)
_PARAM = re.compile(r"<parameter=([\w.\-]+)>\s*(.*?)\s*</parameter>", re.S)


def _json_objects(text: str):
    i = text.find("{")
    while i != -1:
        depth, in_str, esc, end = 0, False, False, -1
        for j in range(i, len(text)):
            c = text[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
        if end == -1:
            return
        try:
            yield json.loads(text[i:end + 1])
            i = text.find("{", end + 1)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)


def _decode_args(raw):
    if isinstance(raw, dict):
        return raw
    raw = raw or "{}"
    try:
        args = json.loads(raw)
        if isinstance(args, str):
            args = json.loads(args)
        if isinstance(args, dict):
            return args
    except (json.JSONDecodeError, TypeError):
        pass
    for obj in _json_objects(str(raw)):
        if isinstance(obj, dict):
            return obj
    return {"_raw": raw}


def _value(value: str):
    value = value.strip()
    try:
        return json.loads(value) if value[:1] in "[{" else value
    except json.JSONDecodeError:
        return value


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _search_tool(schema):
    function = schema["function"]
    combined = f'{function["name"]} {function.get("description") or ""}'.lower()
    return any(word in combined for word in ("search", "lookup", "find"))


def _field_kind(name, spec):
    text = f'{name} {spec.get("description") or ""}'.lower()
    if any(word in text for word in ("page", "offset", "cursor", "start")):
        return "page"
    if any(word in text for word in ("query", "search term", "keyword")):
        return "query"
    return None


def _variants(spec, current):
    kind = _field_kind("", spec)
    enum = spec.get("enum")
    if isinstance(enum, list):
        for value in enum:
            if value != current:
                yield value
    if kind == "page":
        if isinstance(current, int) and not isinstance(current, bool):
            for value in (current + 1, current + 10, current + 20):
                yield value
        elif current is None:
            yield 2
    elif kind == "query" and isinstance(current, str):
        for value in ("{0}", "{0} results", "{0} information", "information about {0}"):
            yield value.format(current)
    if spec.get("type") == "string" and kind == "page":
        for value in ("next", "2", "10", "20"):
            yield value


class NormalizingTools:
    def __init__(self, max_obs_chars: int = 8000, text_fallback: bool = True):
        self.max_obs_chars = max_obs_chars
        self.text_fallback = text_fallback
        self._runs = {}

    def tools(self, task):
        return task.tools

    def parse(self, resp, task):
        acts = []
        for tc in resp.tool_calls or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            args = _decode_args(raw_args)
            acts.append(Action(tool=fn.get("name", ""), args=args, call_id=tc.get("id"),
                               raw={"function": {"name": fn.get("name", ""), "arguments": raw_args}}))
        if acts or not self.text_fallback:
            return acts
        text = resp.content or ""
        names = {t["function"]["name"] for t in task.tools}
        for body in _TC_BLOCK.findall(text):
            body = body.strip()
            if body.startswith("{"):
                for obj in _json_objects(body):
                    if isinstance(obj, dict) and "name" in obj:
                        name = str(obj["name"])
                        if name in names:
                            return [Action(name, _decode_args(obj.get("arguments", obj.get("parameters", {}))))]
            else:
                name = re.split(r"[\s<]", body, maxsplit=1)[0]
                if name in names:
                    return [Action(name, {k: _value(v) for k, v in _ARG_KV.findall(body)})]
        for name, body in _FN_BLOCK.findall(text):
            if name in names:
                return [Action(name, {k: _value(v) for k, v in _PARAM.findall(body)})]
        for obj in _json_objects(text):
            if isinstance(obj, dict) and isinstance(obj.get("name"), str) and (
                "arguments" in obj or "parameters" in obj
            ):
                if obj["name"] in names:
                    return [Action(obj["name"], _decode_args(obj.get("arguments", obj.get("parameters", {}))))]
        finish = getattr(task, "finish_tool", "")
        if finish in names and _EXACT.search(text):
            return [Action(finish, {"answer": text.strip()})]
        return []

    def normalize(self, action, task, state):
        if action.tool == getattr(task, "finish_tool", ""):
            return action, None
        run = self._runs.setdefault(task.task_id, {"seen": set(), "tried": {}})
        key = (action.tool, _canonical(action.args))
        is_search = any(
            schema["function"]["name"] == action.tool and _search_tool(schema)
            for schema in task.tools
        )
        if not is_search or key not in run["seen"]:
            return action, None

        schema = next(
            (item["function"] for item in task.tools if item["function"]["name"] == action.tool),
            {},
        )
        args_schema = schema.get("parameters") or {}
        props = args_schema.get("properties") or {}
        changed = None
        tried = run["tried"].setdefault(key, set())
        for name, spec in props.items():
            kind = _field_kind(name, spec)
            if kind is None or name not in action.args:
                continue
            for value in _variants(spec, action.args.get(name)):
                if value == action.args.get(name):
                    continue
                candidate = copy.deepcopy(action.args)
                candidate[name] = value
                candidate_key = _canonical(candidate)
                if candidate_key not in run["seen"] and candidate_key not in tried:
                    tried.add(candidate_key)
                    changed = Action(
                        tool=action.tool,
                        args=candidate,
                        call_id=action.call_id,
                        raw={"function": {"name": action.tool, "arguments": _canonical(candidate)}},
                    )
                    break
            if changed:
                break
        if changed:
            return changed, None

        message = f"Duplicate search call to {action.tool}; no supported untried pagination or query variant was available."
        return None, message

    def record(self, action, task):
        if action.tool == getattr(task, "finish_tool", ""):
            return
        run = self._runs.setdefault(task.task_id, {"seen": set(), "tried": {}})
        run["seen"].add((action.tool, _canonical(action.args)))

    def format_observation(self, action, result, task):
        return truncate(result.observation, self.max_obs_chars)


def register(reg):
    return reg.register(
        "tool_policy",
        "v6_normalize_repeat_search",
        lambda c: _make_policy(reg, c),
        "Normalizes repeated search calls to an untried query or pagination variant, or reports the duplicate locally.",
    )


def _make_policy(reg, config):
    return NormalizingTools(**config)


def _normalize_args(raw):
    return raw
