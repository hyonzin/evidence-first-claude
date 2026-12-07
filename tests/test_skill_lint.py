import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import skill_lint

ROOT = Path(__file__).resolve().parents[1]


def write_skill(root: Path, folder: str, name: str, description: str, layer: str = "core") -> None:
    if layer == "core":
        d = root / "core" / "skills" / folder
    else:
        (root / "packs" / layer / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (root / "packs" / layer / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": layer}))
        d = root / "packs" / layer / "skills" / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n---\nbody\n", encoding="utf-8")


def test_repo_skills_pass():
    errors, _ = skill_lint.lint(ROOT, 0.45, 0.70)
    assert errors == []


def test_name_must_match_folder(tmp_path):
    write_skill(tmp_path, "spec", "specs", "명세를 쓴다. 새 기능을 시작할 때 쓴다.")
    errors, _ = skill_lint.lint(tmp_path, 0.45, 0.70)
    assert any("differs from folder" in e for e in errors)


def test_too_long_description(tmp_path):
    write_skill(tmp_path, "long", "long", "가" * 1600 + " 때 쓴다")
    errors, _ = skill_lint.lint(tmp_path, 0.45, 0.70)
    assert any("listing cuts" in e for e in errors)


def test_near_duplicate_descriptions_fail(tmp_path):
    desc = "리포트에 숫자를 넣을 때 결과 파일에서 채우고 검사한다. 리포트 작성을 요청받았을 때 쓴다."
    write_skill(tmp_path, "a", "a", desc)
    write_skill(tmp_path, "b", "b", desc + " 추가")
    errors, _ = skill_lint.lint(tmp_path, 0.45, 0.70)
    assert any("too similar" in e for e in errors)


def test_pack_name_shadowing_core_warns(tmp_path):
    write_skill(tmp_path, "review", "review", "코드를 검토한다. 리뷰를 요청받았을 때 쓴다.")
    write_skill(tmp_path, "review", "review", "데이터 품질을 점검한다. 데이터 점검을 요청받았을 때 쓴다.", layer="data")
    errors, warnings = skill_lint.lint(tmp_path, 0.45, 0.70)
    assert errors == []
    assert any("shares its short name" in w for w in warnings)
