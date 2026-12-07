#!/usr/bin/env python3
"""Keep README facts generated, not typed.

1. Rebuilds the skills table between <!-- skills:start --> and <!-- skills:end --> in
   README.md.tmpl from each SKILL.md frontmatter.
2. Writes docs/stats.json (counts of skills, packs, hooks, eval cases and models), which
   README.md.tmpl reads through claim-check placeholders.

`--check` exits 1 if either would change (CI uses this).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skills import load_skills

START, END = "<!-- skills:start -->", "<!-- skills:end -->"


def first_sentence(text: str) -> str:
    text = text.strip().replace("\n", " ")
    m = re.match(r"(.+?[.다])(\s|$)", text)
    return (m.group(1) if m else text).strip()


def when(skill) -> str:
    """Short 'use it when' phrase: the quoted request examples if present."""
    quotes = re.findall(r"\"([^\"]+)\"", skill.description)
    return ", ".join(f"“{q}”" for q in quotes[:3]) if quotes else first_sentence(skill.when_to_use)


def skills_table(root: Path) -> str:
    rows = ["| 이럴 때 | 스킬 | 층 | 하는 일 |", "|---|---|---|---|"]
    for s in load_skills(root):
        link = s.path.relative_to(root).as_posix()
        layer = "Core" if s.layer == "core" else f"Pack: {s.layer}"
        auto = "" if s.model_invocable else " (수동 전용)"
        rows.append(f"| {when(s)} | [`/{s.qualified}`]({link}){auto} | {layer} | {first_sentence(s.description)} |")
    return "\n".join(rows)


def stats(root: Path) -> dict:
    skills = load_skills(root)
    cases_path = root / "eval" / "routing_cases.jsonl"
    cases = [line for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()] if cases_path.exists() else []
    models_path = root / "eval" / "models.toml"
    models = tomllib.loads(models_path.read_text(encoding="utf-8")).get("model", []) if models_path.exists() else []
    settings = json.loads((root / "templates" / "settings.json").read_text(encoding="utf-8"))
    hooks = sum(len(entry["hooks"]) for entries in settings["hooks"].values() for entry in entries)
    return {
        "core_skills": sum(s.layer == "core" for s in skills),
        "packs": len({s.layer for s in skills if s.layer != "core"}),
        "pack_skills": sum(s.layer != "core" for s in skills),
        "total_skills": len(skills),
        "hooks": hooks,
        "eval_cases": len(cases),
        "eval_models": len(models),
    }


def build(root: Path) -> dict[Path, str]:
    tmpl_path = root / "README.md.tmpl"
    tmpl = tmpl_path.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    new_tmpl = pattern.sub(f"{START}\n{skills_table(root)}\n{END}", tmpl)
    new_stats = json.dumps(stats(root), ensure_ascii=False, indent=2) + "\n"
    return {tmpl_path: new_tmpl, root / "docs" / "stats.json": new_stats}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    changed = []
    for path, content in build(root).items():
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current != content:
            changed.append(path.relative_to(root))
            if not args.check:
                path.write_text(content, encoding="utf-8")
    if args.check and changed:
        print(f"out of date: {', '.join(map(str, changed))}; run tools/gen_readme.py", file=sys.stderr)
        return 1
    print("gen-readme: " + ("up to date" if not changed else f"updated {', '.join(map(str, changed))}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
