"""Load skills from the harness layout: core/skills/* and packs/*/skills/*."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

LISTING_LIMIT = 1536  # Claude Code truncates description + when_to_use at this length


@dataclass
class Skill:
    name: str  # as written in frontmatter
    layer: str  # "core" or pack name
    path: Path
    description: str
    when_to_use: str = ""
    model_invocable: bool = True
    body_lines: int = 0
    meta: dict = field(default_factory=dict)

    @property
    def qualified(self) -> str:
        """Name as invoked: /spec for core, /data-analysis:sql-hypothesis for packs."""
        return self.name if self.layer == "core" else f"{self.layer}:{self.name}"

    @property
    def listing_text(self) -> str:
        text = self.description.strip()
        if self.when_to_use.strip():
            text += " " + self.when_to_use.strip()
        return text[:LISTING_LIMIT]

    @property
    def raw_listing_length(self) -> int:
        return len(self.description.strip()) + len(self.when_to_use.strip())


def parse_skill(path: Path, layer: str) -> Skill:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        raise ValueError(f"{path}: missing YAML frontmatter")
    meta = yaml.safe_load(m.group(1)) or {}
    return Skill(
        name=str(meta.get("name", "")),
        layer=layer,
        path=path,
        description=str(meta.get("description", "")),
        when_to_use=str(meta.get("when_to_use", "")),
        model_invocable=not bool(meta.get("disable-model-invocation", False)),
        body_lines=len(text.splitlines()),
        meta=meta,
    )


def load_skills(root: Path) -> list[Skill]:
    skills: list[Skill] = []
    for p in sorted((root / "core" / "skills").glob("*/SKILL.md")):
        skills.append(parse_skill(p, "core"))
    for manifest in sorted((root / "packs").glob("*/.claude-plugin/plugin.json")):
        pack_dir = manifest.parent.parent
        pack_name = json.loads(manifest.read_text(encoding="utf-8"))["name"]
        for p in sorted((pack_dir / "skills").glob("*/SKILL.md")):
            skills.append(parse_skill(p, pack_name))
    return skills


def _trigrams(text: str) -> Counter:
    text = re.sub(r"\s+", " ", text.lower())
    return Counter(text[i : i + 3] for i in range(max(len(text) - 2, 0)))


def similarity(a: str, b: str) -> float:
    """Character-trigram cosine similarity. Works for Korean and English without a tokenizer."""
    ca, cb = _trigrams(a), _trigrams(b)
    dot = sum(ca[k] * cb[k] for k in ca.keys() & cb.keys())
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    return dot / (na * nb) if na and nb else 0.0
