import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import claim_check as cc


def setup(tmp_path: Path, template: str, results: dict) -> None:
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "m.json").write_text(json.dumps(results), encoding="utf-8")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "r.md.tmpl").write_text(template, encoding="utf-8")
    (tmp_path / "harness.toml").write_text('[claims]\ntemplates = ["reports/**/*.md.tmpl"]\n', encoding="utf-8")


def run(tmp_path: Path, command: str) -> int:
    return cc.main([command, "--root", str(tmp_path)])


def test_render_fills_placeholders_and_check_passes(tmp_path):
    setup(tmp_path, "PR-AUC는 {{ results/m.json#/test/pr_auc | .3f }}입니다.\n", {"test": {"pr_auc": 0.41234}})
    assert run(tmp_path, "render") == 0
    out = (tmp_path / "reports" / "r.md").read_text(encoding="utf-8")
    assert "PR-AUC는 0.412입니다." in out
    assert "results/m.json#/test/pr_auc = 0.412" in out
    assert run(tmp_path, "check") == 0


def test_typed_number_in_template_fails(tmp_path, capsys):
    setup(tmp_path, "정확도는 0.87이다.\n", {})
    assert run(tmp_path, "render") == 0
    assert run(tmp_path, "check") == 1
    assert "typed number '0.87'" in capsys.readouterr().err


def test_korean_counter_is_still_a_claim(tmp_path, capsys):
    setup(tmp_path, "약 100개 고객사를 처리했다.\n", {})
    run(tmp_path, "render")
    assert run(tmp_path, "check") == 1
    assert "'100'" in capsys.readouterr().err


def test_identifiers_dates_versions_code_are_ignored(tmp_path):
    text = (
        "# 3. 결과\n"
        "1. S3와 T4, gpt-6-luna, Recall@1, Qwen3-8B를 썼다.\n"
        "작성일 2026-12-07, 버전 v1.2.3, 2026.12 기준.\n"
        "`ratio = 0.5` 는 코드다. [링크](https://x.com/a/123)\n"
        "```\nprint(42)\n```\n"
    )
    setup(tmp_path, text, {})
    run(tmp_path, "render")
    assert run(tmp_path, "check") == 0


def test_allow_mark_needs_reason(tmp_path, capsys):
    setup(tmp_path, "목록은 1,536자에서 잘린다. <!-- claim:ok 공식 문서 -->\n", {})
    run(tmp_path, "render")
    assert run(tmp_path, "check") == 0
    setup2 = tmp_path / "reports" / "r.md.tmpl"
    setup2.write_text("목록은 1,536자에서 잘린다. <!-- claim:ok -->\n", encoding="utf-8")
    run(tmp_path, "render")
    assert run(tmp_path, "check") == 1


def test_stale_render_fails_after_result_changes(tmp_path, capsys):
    setup(tmp_path, "값 {{ results/m.json#/a }}\n", {"a": 1})
    run(tmp_path, "render")
    (tmp_path / "results" / "m.json").write_text(json.dumps({"a": 2}), encoding="utf-8")
    assert run(tmp_path, "check") == 1
    assert "stale" in capsys.readouterr().err


def test_placeholders_in_code_are_examples(tmp_path):
    text = "예시: `{{ results/x.json#/a }}`\n```\n{{ results/y.json#/b }}\n```\n"
    setup(tmp_path, text, {})
    assert run(tmp_path, "render") == 0
    out = (tmp_path / "reports" / "r.md").read_text(encoding="utf-8")
    assert "{{ results/y.json#/b }}" in out
    assert run(tmp_path, "check") == 0


def test_missing_key_fails(tmp_path, capsys):
    setup(tmp_path, "값 {{ results/m.json#/nope }}\n", {"a": 1})
    assert run(tmp_path, "render") == 1
    assert "key not found" in capsys.readouterr().err
