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


ROUTING_START, ROUTING_END = "<!-- routing:start -->", "<!-- routing:end -->"
LATEST = "eval/latest.json"


def routing_block(root: Path) -> str:
    """Routing eval results as claim-check placeholders, so every number comes from eval/latest.json."""
    path = root / LATEST
    if not path.exists():
        return "_아직 실제 모델로 실행하기 전입니다. Actions 탭에서 routing-eval을 실행하면 이 자리가 채워집니다._"
    data = json.loads(path.read_text(encoding="utf-8"))
    models, errors = data["models"], data.get("errors", [])

    def ph(pointer: str, spec: str = "") -> str:
        return f"{{{{ {LATEST}#{pointer}{' | ' + spec if spec else ''} }}}}"

    lines = [
        f"![routing eval](https://img.shields.io/badge/routing%20eval-{ph('/badge/message')}-{ph('/badge/color')})",
        "",
        f"마지막 실행 {ph('/run_at')} · 커밋 {ph('/commit')} · 평가 요청 {ph('/cases')}개 · 목록에 올린 스킬 {ph('/skills')}개",
        "",
        "| 모델 | 정답 스킬 선택 | 불필요한데 호출 | 필요한데 안 부름 | 형식 오류 | 관문 |",
        "|---|---|---|---|---|---|",
    ]
    for i in range(len(models)):
        p = f"/models/{i}"
        lines.append(
            f"| {ph(p + '/model')} | {ph(p + '/accuracy', '.1%')} | {ph(p + '/false_trigger_rate', '.1%')} | "
            f"{ph(p + '/miss_rate', '.1%')} | {ph(p + '/invalid')} | {ph(p + '/gate')} |"
        )
    for i in range(len(errors)):
        p = f"/errors/{i}"
        lines.append(f"| {ph(p + '/model')} | 실행 오류: {ph(p + '/error')} | | | | ERROR |")
    return "\n".join(lines)


def build(root: Path) -> dict[Path, str]:
    tmpl_path = root / "README.md.tmpl"
    tmpl = tmpl_path.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    new_tmpl = pattern.sub(lambda _: f"{START}\n{skills_table(root)}\n{END}", tmpl)
    routing = re.compile(re.escape(ROUTING_START) + r".*?" + re.escape(ROUTING_END), re.DOTALL)
    new_tmpl = routing.sub(lambda _: f"{ROUTING_START}\n{routing_block(root)}\n{ROUTING_END}", new_tmpl)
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
