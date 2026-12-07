import json
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "templates" / "hooks"


def call(script: str, event: dict, project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        check=False,
        env={"CLAUDE_PROJECT_DIR": str(project), "PATH": "/usr/bin:/bin"},
    )


def bash(cmd: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


def test_guard_blocks_dangerous(tmp_path):
    for cmd in ["rm -rf ~", "git push --force origin main", "git reset --hard HEAD~1", "cat .env"]:
        r = call("guard_bash.py", bash(cmd), tmp_path)
        assert r.returncode == 2, cmd
        assert "차단됨" in r.stderr


def test_guard_allows_normal(tmp_path):
    for cmd in ["pytest -q", "git status", "rm -rf build/", "ls -la"]:
        assert call("guard_bash.py", bash(cmd), tmp_path).returncode == 0, cmd


def test_guard_extra_patterns(tmp_path):
    (tmp_path / "harness.toml").write_text('[guard]\nextra_block_patterns = ["kaggle\\\\s+competitions\\\\s+submit"]\n')
    assert call("guard_bash.py", bash("kaggle competitions submit -c x"), tmp_path).returncode == 2


def test_after_edit_reports_failure(tmp_path):
    (tmp_path / "harness.toml").write_text('[commands]\nafter_edit = ["false"]\nafter_edit_suffixes = [".py"]\n')
    event = {"tool_name": "Edit", "tool_input": {"file_path": str(tmp_path / "a.py")}}
    r = call("after_edit.py", event, tmp_path)
    assert r.returncode == 2 and "자동 검사 실패" in r.stderr
    event["tool_input"]["file_path"] = str(tmp_path / "notes.md")
    assert call("after_edit.py", event, tmp_path).returncode == 0


def test_stop_hook_does_not_loop(tmp_path):
    assert call("stop_check.py", {"stop_hook_active": True}, tmp_path).returncode == 0
