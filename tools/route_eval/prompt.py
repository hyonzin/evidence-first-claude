"""Build the routing prompt the way Claude Code exposes skills: name + description only."""

from __future__ import annotations

import json
import re

SYSTEM = """You are the skill router of a coding agent.
The agent can invoke at most one skill before it starts working. You see the user's request
and the list of available skills (name and description only, the same listing the agent sees).

Pick the ONE skill the agent should invoke first. If no skill clearly fits, pick none.
Answer with JSON only, no prose: {"skill": "<skill name exactly as listed>"} or {"skill": null}"""


def listing(skills) -> str:
    return "\n".join(f"- {s.qualified}: {s.listing_text}" for s in skills if s.model_invocable)


def user_message(skills, request: str) -> str:
    return f"Available skills:\n{listing(skills)}\n\nUser request:\n{request}"


def parse_choice(text: str, valid: set[str]) -> tuple[str | None, bool]:
    """Return (skill or None, parsed_ok). Unknown names count as a parse failure."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None, False
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None, False
    value = data.get("skill")
    if value is None or (isinstance(value, str) and value.strip().lower() in ("", "none", "null")):
        return None, True
    name = str(value).strip().lstrip("/")
    return (name, True) if name in valid else (name, False)
