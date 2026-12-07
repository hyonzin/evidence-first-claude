import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from route_eval import run  # noqa: E402
from route_eval.metrics import score  # noqa: E402
from route_eval.prompt import parse_choice  # noqa: E402

VALID = {"spec", "review", "data-analysis:sql-hypothesis"}


def test_parse_choice_variants():
    assert parse_choice('{"skill": "spec"}', VALID) == ("spec", True)
    assert parse_choice('Sure!\n{"skill": "/review"}', VALID) == ("review", True)
    assert parse_choice('{"skill": null}', VALID) == (None, True)
    assert parse_choice('{"skill": "none"}', VALID) == (None, True)
    assert parse_choice('{"skill": "made-up"}', VALID) == ("made-up", False)
    assert parse_choice("no json here", VALID) == (None, False)


def test_score_handles_lists_and_none():
    rows = [
        {"id": "1", "expected": "spec", "predicted": "spec", "parsed": True},
        {"id": "2", "expected": ["review", "spec"], "predicted": "spec", "parsed": True},
        {"id": "3", "expected": None, "predicted": "review", "parsed": True},
        {"id": "4", "expected": "review", "predicted": None, "parsed": True},
    ]
    m = score(rows)
    assert m["accuracy"] == 0.5
    assert m["false_trigger_rate"] == 1.0
    assert m["miss_rate"] == 1 / 3


def test_end_to_end_with_mock_models(tmp_path):
    out = tmp_path / "results"
    code = run.main(["--models", "mock:oracle", "--out", str(out), "--baseline", str(tmp_path / "b.json"), "--no-cache"])
    assert code == 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["models"][0]["metrics"]["accuracy"] == 1.0
    assert (out / "summary.md").exists()


def test_gate_fails_on_regression(tmp_path):
    baseline = tmp_path / "b.json"
    baseline.write_text(json.dumps({"mock:none": 0.9}))
    code = run.main(["--models", "mock:none", "--out", str(tmp_path / "r"), "--baseline", str(baseline), "--no-cache"])
    assert code == 1


def test_publish_writes_readme_facing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "abc1234def")
    latest = tmp_path / "latest.json"
    run.main(
        [
            "--models",
            "mock:oracle",
            "mock:none",
            "--out",
            str(tmp_path / "r"),
            "--baseline",
            str(tmp_path / "b.json"),
            "--no-cache",
            "--publish",
            str(latest),
        ]
    )
    data = json.loads(latest.read_text(encoding="utf-8"))
    assert data["commit"] == "abc1234"
    assert data["evaluated"] == 2 and data["passed"] == 1
    assert data["badge"] == {"message": "1%2F2%20models%20pass", "color": "red"}
    assert [m["gate"] for m in data["models"]] == ["pass", "FAIL"]


def test_publish_keeps_previous_file_when_nothing_ran(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    latest = tmp_path / "latest.json"
    latest.write_text('{"keep": true}')
    run.main(
        [
            "--models",
            "anthropic:claude-haiku-5-5",
            "--out",
            str(tmp_path / "r"),
            "--baseline",
            str(tmp_path / "b.json"),
            "--no-cache",
            "--publish",
            str(latest),
        ]
    )
    assert json.loads(latest.read_text()) == {"keep": True}


def test_missing_key_is_skipped_not_failed(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    code = run.main(
        [
            "--models",
            "anthropic:claude-haiku-5-5",
            "--out",
            str(tmp_path / "r"),
            "--baseline",
            str(tmp_path / "b.json"),
            "--no-cache",
        ]
    )
    assert code == 0
    code = run.main(
        [
            "--models",
            "anthropic:claude-haiku-5-5",
            "--out",
            str(tmp_path / "r"),
            "--baseline",
            str(tmp_path / "b.json"),
            "--no-cache",
            "--require-all",
        ]
    )
    assert code == 1


def test_broken_model_does_not_hide_others(tmp_path):
    latest = tmp_path / "latest.json"
    code = run.main(
        [
            "--models",
            "mock:oracle",
            "mock:error",
            "--out",
            str(tmp_path / "r"),
            "--baseline",
            str(tmp_path / "b.json"),
            "--no-cache",
            "--publish",
            str(latest),
        ]
    )
    assert code == 1
    data = json.loads(latest.read_text(encoding="utf-8"))
    assert [m["model"] for m in data["models"]] == ["mock:oracle"]
    assert data["errors"][0]["model"] == "mock:error"
    assert data["errors"][0]["error"].startswith("TypeError")
    assert data["badge"]["message"] == "1%2F2%20models%20pass"
    assert "ERROR" in (tmp_path / "r" / "summary.md").read_text(encoding="utf-8")


def test_only_transient_errors_are_retried():
    from route_eval.providers import is_transient

    class E(Exception):
        def __init__(self, status):
            self.status_code = status

    assert is_transient(E(429)) and is_transient(E(529)) and is_transient(E(408))
    assert not is_transient(E(400)) and not is_transient(E(401)) and not is_transient(TypeError("x"))
    assert is_transient(type("APITimeoutError", (Exception,), {})())
