#!/usr/bin/env python3
"""Lint skills so that the library stays easy to route as it grows.

Errors (exit 1):
  - frontmatter name missing, not kebab-case, or different from its folder name
  - description missing
  - description + when_to_use longer than the listing limit (it would be cut off)
  - SKILL.md longer than the line limit
  - two skills in the same layer with the same name
  - two model-invocable descriptions more similar than --fail-at
Warnings:
  - a pack skill whose short name equals a core skill (works, but confuses routing)
  - two descriptions more similar than --warn-at
  - a description that never says when to use the skill
"""

from __future__ import annotations

import argparse
import itertools
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skills import LISTING_LIMIT, load_skills, similarity

MAX_LINES = 500
WHEN_HINTS = ("때 쓴다", "요청받았을 때", "use when", "when to use")


def lint(root: Path, warn_at: float, fail_at: float) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    skills = load_skills(root)

    for s in skills:
        where = str(s.path.relative_to(root))
        if not s.name:
            errors.append(f"{where}: missing name")
        elif not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", s.name):
            errors.append(f"{where}: name '{s.name}' must be kebab-case")
        elif s.name != s.path.parent.name:
            errors.append(f"{where}: name '{s.name}' differs from folder '{s.path.parent.name}'")
        if not s.description.strip():
            errors.append(f"{where}: missing description")
        if s.raw_listing_length > LISTING_LIMIT:
            errors.append(f"{where}: description + when_to_use is {s.raw_listing_length} chars; listing cuts at {LISTING_LIMIT}")
        if s.body_lines > MAX_LINES:
            errors.append(f"{where}: {s.body_lines} lines; keep SKILL.md under {MAX_LINES}")
        text = (s.description + " " + s.when_to_use).lower()
        if s.model_invocable and not any(h in text for h in WHEN_HINTS):
            warnings.append(f"{where}: description does not say when to use it")

    seen: dict[tuple[str, str], Path] = {}
    for s in skills:
        key = (s.layer, s.name)
        if key in seen:
            errors.append(f"duplicate skill '{s.qualified}': {seen[key]} and {s.path}")
        seen[key] = s.path
    core_names = {s.name for s in skills if s.layer == "core"}
    for s in skills:
        if s.layer != "core" and s.name in core_names:
            warnings.append(f"pack skill '{s.qualified}' shares its short name with core '/{s.name}'")

    invocable = [s for s in skills if s.model_invocable]
    for a, b in itertools.combinations(invocable, 2):
        sim = similarity(a.listing_text, b.listing_text)
        pair = f"'{a.qualified}' vs '{b.qualified}' similarity {sim:.2f}"
        if sim >= fail_at:
            errors.append(f"descriptions too similar: {pair}; merge them or sharpen when_to_use")
        elif sim >= warn_at:
            warnings.append(f"descriptions close: {pair}")
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint core and pack skills")
    parser.add_argument("--root", default=".")
    parser.add_argument("--warn-at", type=float, default=0.45)
    parser.add_argument("--fail-at", type=float, default=0.70)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    errors, warnings = lint(root, args.warn_at, args.fail_at)
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    print(f"skill-lint: {len(load_skills(root))} skills, {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
