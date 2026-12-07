"""Shared helpers for evidence-first hooks. Standard library only (Python 3.11+)."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd()))


def load_config() -> dict:
    path = project_dir() / "harness.toml"
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def read_event() -> dict:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def run(command: str, timeout: int) -> tuple[int, str]:
    """Run a command in the project dir; return (exit code, combined output)."""
    try:
        proc = subprocess.run(
            shlex.split(command),
            cwd=project_dir(),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as e:
        return 127, f"command not found: {e}"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s: {command}"
    return proc.returncode, (proc.stdout + proc.stderr)


def tail(text: str, lines: int = 40) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])
