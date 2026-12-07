#!/usr/bin/env python3
"""claim-check: every number in a document must trace back to a result file.

Templates (*.md.tmpl) hold placeholders instead of typed numbers:

    {{ results/metrics.json#/test/pr_auc | .3f }}

`render` fills them from JSON files and writes the .md next to the template, with a
hidden provenance comment at the end. `check` fails when
  - a template or scanned file contains a typed number (outside code, dates, versions,
    list markers, identifiers like S3 or gpt-6, or lines marked `<!-- claim:ok reason -->`),
  - a placeholder points to a missing file or key,
  - a rendered .md is stale (its template or sources changed since rendering).

Standard library only. Python 3.11+.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

PLACEHOLDER = re.compile(r"\{\{\s*([^#}\s]+)#(/[^|}]*?)\s*(?:\|\s*([^}]*?)\s*)?\}\}")
PROVENANCE_MARK = "<!-- claim-check provenance"
ALLOW_MARK = re.compile(r"<!--\s*claim:ok\s+\S.*?-->")
ALLOW_MARK_EMPTY = re.compile(r"<!--\s*claim:ok\s*-->")

# A "number" is a run of digits (with , or . inside, optional %) that is not glued to
# ASCII letters, digits, '_', '.', '@', '/', or '-' on either side. Korean counters such
# as "5개" are deliberately still numbers: they are claims.
NUMBER = re.compile(r"(?<![A-Za-z0-9_.@/\-])\d[\d,]*(?:\.\d+)?%?(?![A-Za-z0-9_\-]|\.\d)")

DEFAULT_IGNORE = [
    r"\b\d{4}-\d{2}(-\d{2})?\b",  # dates 2026-12-07, 2026-12
    r"\b\d{4}\.\d{2}(\.\d{2})?\b",  # dates 2026.12, 2026.12.07
    r"\bv?\d+\.\d+\.\d+\b",  # versions 1.2.3
    r"^\s*\d+\.\s",  # ordered list markers
    r"^\s*#{1,6}\s+\d+(\.\d+)*\.?\s",  # numbered headings
    r"^\s*\|?\s*[-:| ]+\|\s*$",  # table separator rows
]


@dataclass
class Finding:
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def load_config(root: Path) -> dict:
    path = root / "harness.toml"
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f).get("claims", {})


def expand(root: Path, patterns: list[str]) -> list[Path]:
    out: list[Path] = []
    for pattern in patterns:
        for p in sorted(glob.glob(str(root / pattern), recursive=True)):
            path = Path(p)
            if path.is_file() and path not in out:
                out.append(path)
    return out


def resolve_pointer(data, pointer: str):
    if pointer in ("", "/"):
        return data
    node = data
    for raw in pointer.lstrip("/").split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            node = node[int(key)]
        elif isinstance(node, dict):
            node = node[key]
        else:
            raise KeyError(key)
    return node


def fmt(value, spec: str | None) -> str:
    if not spec:
        return str(value)
    return format(value, spec)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def render_text(template: str, root: Path) -> tuple[str, list[dict], list[str]]:
    """Return (rendered text, provenance entries, errors)."""
    cache: dict[str, object] = {}
    entries: list[dict] = []
    errors: list[str] = []

    def sub(m: re.Match) -> str:
        src, pointer, spec = m.group(1), m.group(2).strip(), m.group(3)
        path = root / src
        if src not in cache:
            if not path.exists():
                errors.append(f"source not found: {src}")
                return m.group(0)
            cache[src] = json.loads(path.read_text(encoding="utf-8"))
        try:
            value = resolve_pointer(cache[src], pointer)
        except (KeyError, IndexError, ValueError):
            errors.append(f"key not found: {src}#{pointer}")
            return m.group(0)
        try:
            text = fmt(value, spec)
        except (ValueError, TypeError) as e:
            errors.append(f"bad format '{spec}' for {src}#{pointer}: {e}")
            return m.group(0)
        entries.append({"source": src, "pointer": pointer, "value": text, "sha": sha(path)})
        return text

    # Placeholders inside code (fenced blocks or `inline`) are examples, not claims: leave them.
    out_lines: list[str] = []
    in_fence = False
    for line in template.split("\n"):
        if line.strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue
        parts = line.split("`")
        parts = [PLACEHOLDER.sub(sub, p) if i % 2 == 0 else p for i, p in enumerate(parts)]
        out_lines.append("`".join(parts))
    return "\n".join(out_lines), entries, errors


def with_provenance(rendered: str, template_rel: str, entries: list[dict]) -> str:
    lines = [f"{PROVENANCE_MARK} (generated from {template_rel}; do not edit by hand)"]
    for e in entries:
        lines.append(f"{e['source']}#{e['pointer']} = {e['value']} (sha {e['sha']})")
    return rendered.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n-->\n"


def output_path(template: Path) -> Path:
    return template.with_suffix("")  # foo.md.tmpl -> foo.md


def strip_for_scan(text: str) -> list[tuple[int, str]]:
    """Yield (line number, line) with code, comments, links, and placeholders removed."""
    out: list[tuple[int, str]] = []
    in_fence = False
    in_comment = False
    for i, line in enumerate(text.splitlines(), start=1):
        if line.strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if ALLOW_MARK.search(line):
            continue
        if in_comment:
            if "-->" in line:
                in_comment = False
                line = line.split("-->", 1)[1]
            else:
                continue
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            line, in_comment = line.split("<!--", 1)[0], True
        line = PLACEHOLDER.sub("", line)
        line = re.sub(r"`[^`]*`", "", line)  # inline code
        line = re.sub(r"\]\([^)]*\)", "]", line)  # link targets
        line = re.sub(r"<[^>]+>", "", line)  # html tags and attributes
        line = re.sub(r"https?://\S+", "", line)  # bare urls
        out.append((i, line))
    return out


def typed_numbers(text: str, ignore: list[str]) -> list[tuple[int, str]]:
    patterns = [re.compile(p) for p in DEFAULT_IGNORE + ignore]
    found: list[tuple[int, str]] = []
    for lineno, line in strip_for_scan(text):
        for p in patterns:
            line = p.sub(" ", line)
        for m in NUMBER.finditer(line):
            found.append((lineno, m.group(0)))
    return found


def cmd_render(root: Path, cfg: dict) -> int:
    findings: list[Finding] = []
    for tmpl in expand(root, cfg.get("templates", [])):
        rel = str(tmpl.relative_to(root))
        rendered, entries, errors = render_text(tmpl.read_text(encoding="utf-8"), root)
        if errors:
            findings += [Finding(rel, 0, e) for e in errors]
            continue
        output_path(tmpl).write_text(with_provenance(rendered, rel, entries), encoding="utf-8")
        print(f"rendered {rel} -> {output_path(tmpl).relative_to(root)} ({len(entries)} values)")
    for f in findings:
        print(f, file=sys.stderr)
    return 1 if findings else 0


def cmd_check(root: Path, cfg: dict) -> int:
    ignore = cfg.get("ignore_patterns", [])
    findings: list[Finding] = []

    for tmpl in expand(root, cfg.get("templates", [])):
        rel = str(tmpl.relative_to(root))
        text = tmpl.read_text(encoding="utf-8")
        for lineno, token in typed_numbers(text, ignore):
            findings.append(Finding(rel, lineno, f"typed number '{token}' has no source; use a placeholder or mark the line"))
        for lineno, line in enumerate(text.splitlines(), start=1):
            if ALLOW_MARK_EMPTY.search(line):
                findings.append(Finding(rel, lineno, "claim:ok needs a reason, e.g. <!-- claim:ok official docs -->"))
        rendered, entries, errors = render_text(text, root)
        findings += [Finding(rel, 0, e) for e in errors]
        out = output_path(tmpl)
        if not errors:
            expected = with_provenance(rendered, rel, entries)
            if not out.exists():
                findings.append(Finding(str(out.relative_to(root)), 0, "not rendered yet; run claim_check.py render"))
            elif out.read_text(encoding="utf-8") != expected:
                findings.append(Finding(str(out.relative_to(root)), 0, "stale or edited by hand; run claim_check.py render"))

    for path in expand(root, cfg.get("scan", [])):
        rel = str(path.relative_to(root))
        for lineno, token in typed_numbers(path.read_text(encoding="utf-8"), ignore):
            findings.append(Finding(rel, lineno, f"typed number '{token}' has no source"))

    for f in findings:
        print(f, file=sys.stderr)
    if not findings:
        print("claim-check: ok")
    return 1 if findings else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["render", "check"])
    parser.add_argument("--root", default=".", help="project root containing harness.toml")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    cfg = load_config(root)
    return cmd_render(root, cfg) if args.command == "render" else cmd_check(root, cfg)


if __name__ == "__main__":
    sys.exit(main())
