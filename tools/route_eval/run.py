#!/usr/bin/env python3
"""Run the skill routing eval for every model in eval/models.toml.

    python -m tools.route_eval.run                      # all models, gate on thresholds
    python -m tools.route_eval.run --models mock:oracle  # dry run, no API keys
    python -m tools.route_eval.run --update-baseline     # accept current scores as baseline

Writes eval/results/<model>.json, eval/results/summary.json and eval/results/summary.md.
Exit 1 if a model is below its min_accuracy or drops more than `tolerance` below baseline.
Models whose SDK or API key is missing are skipped (exit 1 only with --require-all).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from skills import load_skills  # noqa: E402

from route_eval.metrics import score  # noqa: E402
from route_eval.prompt import SYSTEM, parse_choice, user_message  # noqa: E402
from route_eval.providers import Unavailable, make_provider  # noqa: E402


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def safe_name(model_id: str) -> str:
    return model_id.replace(":", "__").replace("/", "_")


def evaluate(model_id: str, options: dict, skills, cases, cache_dir: Path | None) -> dict:
    provider = make_provider(model_id, options, cache_dir)
    valid = {s.qualified for s in skills if s.model_invocable}
    rows = []
    for case in cases:
        text = provider.complete(SYSTEM, user_message(skills, case["request"]), case)
        predicted, parsed = parse_choice(text, valid)
        rows.append(
            {
                "id": case["id"],
                "expected": case.get("expected"),
                "predicted": predicted,
                "parsed": parsed,
                "raw": text.strip()[:300],
            }
        )
    return {"model": model_id, "metrics": score(rows), "rows": rows}


def markdown_summary(summary: dict) -> str:
    lines = [
        "# Skill routing eval",
        "",
        f"Run at {summary['run_at']} · cases: {summary['cases']} · skills listed: {summary['skills']}",
        "",
        "| Model | Accuracy | False trigger | Miss | Invalid | Baseline | Gate |",
        "|---|---|---|---|---|---|---|",
    ]
    for m in summary["models"]:
        if m.get("skipped"):
            lines.append(f"| `{m['model']}` | skipped: {m['skipped']} | | | | | |")
            continue
        if m.get("error"):
            lines.append(f"| `{m['model']}` | error: {m['error']} | | | | | ERROR |")
            continue
        met = m["metrics"]
        base = f"{m['baseline']:.1%}" if m.get("baseline") is not None else "-"
        lines.append(
            f"| `{m['model']}` | {met['accuracy']:.1%} | {met['false_trigger_rate']:.1%} | "
            f"{met['miss_rate']:.1%} | {met['invalid']} | {base} | {'pass' if m['pass'] else 'FAIL'} |"
        )
    for m in summary["models"]:
        if m.get("skipped") or m.get("error") or not m["metrics"]["top_confusions"]:
            continue
        lines += ["", f"**Top confusions: `{m['model']}`**", ""]
        lines += [f"- expected `{c['expected']}` → got `{c['predicted']}` ({c['count']})" for c in m["metrics"]["top_confusions"]]
    return "\n".join(lines) + "\n"


def publish(summary: dict, path: Path) -> bool:
    """Write the README-facing results file. Keeps the previous file if no model actually ran."""
    attempted = [m for m in summary["models"] if not m.get("skipped")]
    if not attempted:
        print(f"publish skipped: no model ran, keeping {path}")
        return False
    ran = [m for m in attempted if not m.get("error")]
    errors = [{"model": m["model"], "error": m["error"]} for m in attempted if m.get("error")]
    passed = sum(m["pass"] for m in ran)
    message = quote(f"{passed}/{len(attempted)} models pass".replace("-", "--"), safe="")
    color = "brightgreen" if passed == len(attempted) else "red"
    data = {
        "run_at": summary["run_at"],
        "commit": os.environ.get("GITHUB_SHA", "local")[:7],
        "cases": summary["cases"],
        "skills": summary["skills"],
        "evaluated": len(attempted),
        "passed": passed,
        "badge": {"message": message, "color": color},
        "models": [
            {
                "model": m["model"],
                "accuracy": m["metrics"]["accuracy"],
                "false_trigger_rate": m["metrics"]["false_trigger_rate"],
                "miss_rate": m["metrics"]["miss_rate"],
                "invalid": m["metrics"]["invalid"],
                "gate": "pass" if m["pass"] else "FAIL",
            }
            for m in ran
        ],
        "errors": errors,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"published {path}")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(ROOT / "eval" / "models.toml"))
    parser.add_argument("--cases", default=str(ROOT / "eval" / "routing_cases.jsonl"))
    parser.add_argument("--out", default=str(ROOT / "eval" / "results"))
    parser.add_argument("--baseline", default=str(ROOT / "eval" / "baseline.json"))
    parser.add_argument("--models", nargs="*", help="override the model list")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--require-all", action="store_true", help="fail if any model is skipped")
    parser.add_argument("--publish", help="write a compact, committed results file (e.g. eval/latest.json) for the README")
    args = parser.parse_args(argv)

    config = tomllib.loads(Path(args.config).read_text(encoding="utf-8"))
    tolerance = float(config.get("gate", {}).get("tolerance", 0.03))
    default_min = float(config.get("gate", {}).get("min_accuracy", 0.0))
    entries = config.get("model", [])
    if args.models:
        known = {e["id"]: e for e in entries}
        entries = [known.get(m, {"id": m}) for m in args.models]

    skills = load_skills(ROOT)
    cases = load_cases(Path(args.cases))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    baseline_path = Path(args.baseline)
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.exists() else {}
    cache_dir = None if args.no_cache else ROOT / "eval" / ".cache"

    summary = {
        "run_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "cases": len(cases),
        "skills": sum(s.model_invocable for s in skills),
        "models": [],
    }
    failed = False
    for entry in entries:
        model_id = entry["id"]
        options = {k: v for k, v in entry.items() if k not in ("id", "min_accuracy")}
        try:
            result = evaluate(model_id, options, skills, cases, cache_dir)
        except Unavailable as e:
            print(f"skip {model_id}: {e}")
            summary["models"].append({"model": model_id, "skipped": str(e)})
            failed |= args.require_all
            continue
        except Exception as e:  # one broken model must not hide the others' results
            message = f"{type(e).__name__}: {e}".splitlines()[0][:160]
            print(f"error {model_id}: {message}")
            summary["models"].append({"model": model_id, "error": message})
            failed = True
            continue
        (out / f"{safe_name(model_id)}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        acc = result["metrics"]["accuracy"]
        base = baseline.get(model_id)
        min_acc = float(entry.get("min_accuracy", default_min))
        ok = acc >= min_acc and (base is None or acc >= base - tolerance)
        failed |= not ok
        summary["models"].append(
            {"model": model_id, "metrics": result["metrics"], "baseline": base, "min_accuracy": min_acc, "pass": ok}
        )
        print(
            f"{model_id}: accuracy {acc:.1%} (min {min_acc:.0%}, baseline {base if base is not None else '-'}) {'pass' if ok else 'FAIL'}"
        )

    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "summary.md").write_text(markdown_summary(summary), encoding="utf-8")
    if args.publish:
        publish(summary, Path(args.publish))

    if args.update_baseline:
        for m in summary["models"]:
            if not m.get("skipped") and not m["model"].startswith("mock:"):
                baseline[m["model"]] = round(m["metrics"]["accuracy"], 4)
        baseline_path.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"baseline updated: {baseline_path}")
        return 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
