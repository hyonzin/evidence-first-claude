"""Routing metrics. A prediction is correct if it is one of the case's acceptable skills
(or None when the case expects no skill)."""

from __future__ import annotations

from collections import Counter, defaultdict


def acceptable(expected) -> list:
    if expected is None:
        return [None]
    return list(expected) if isinstance(expected, list) else [expected]


def score(rows: list[dict]) -> dict:
    """rows: {"id", "expected", "predicted", "parsed"} -> metrics dict."""
    n = len(rows)
    correct = [r for r in rows if r["parsed"] and r["predicted"] in acceptable(r["expected"])]
    per_skill_total: Counter = Counter()
    per_skill_hit: Counter = Counter()
    confusions: Counter = Counter()
    none_cases = [r for r in rows if r["expected"] is None]
    skill_cases = [r for r in rows if r["expected"] is not None]
    for r in rows:
        primary = acceptable(r["expected"])[0]
        label = primary if primary is not None else "(none)"
        per_skill_total[label] += 1
        if r in correct:
            per_skill_hit[label] += 1
        else:
            got = r["predicted"] if r["parsed"] else f"invalid:{r['predicted']}"
            confusions[(label, got if got is not None else "(none)")] += 1
    false_trigger = sum(1 for r in none_cases if r["predicted"] is not None)
    missed = sum(1 for r in skill_cases if r["parsed"] and r["predicted"] is None)
    by_skill = defaultdict(dict)
    for label, total in per_skill_total.items():
        by_skill[label] = {"cases": total, "correct": per_skill_hit[label], "recall": per_skill_hit[label] / total}
    return {
        "cases": n,
        "correct": len(correct),
        "accuracy": len(correct) / n if n else 0.0,
        "invalid": sum(1 for r in rows if not r["parsed"]),
        "false_trigger_rate": false_trigger / len(none_cases) if none_cases else 0.0,
        "miss_rate": missed / len(skill_cases) if skill_cases else 0.0,
        "by_skill": dict(sorted(by_skill.items())),
        "top_confusions": [{"expected": e, "predicted": p, "count": c} for (e, p), c in confusions.most_common(5)],
    }
