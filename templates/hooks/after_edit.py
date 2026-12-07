#!/usr/bin/env python3
"""PostToolUse hook for Write/Edit: run fast checks on the edited file.

On failure, exit 2 so stderr is shown to Claude (the edit itself already happened).
"""

from __future__ import annotations

import sys
from pathlib import Path

from _common import load_config, read_event, run, tail


def main() -> int:
    event = read_event()
    file_path = (event.get("tool_input") or {}).get("file_path", "")
    if not file_path:
        return 0
    cfg = load_config().get("commands", {})
    commands = cfg.get("after_edit", [])
    suffixes = cfg.get("after_edit_suffixes", [".py"])
    if not commands or Path(file_path).suffix not in suffixes:
        return 0
    timeout = int(cfg.get("timeout", 120))
    for template in commands:
        command = template.replace("{file}", file_path)
        code, output = run(command, timeout)
        if code != 0:
            print(f"자동 검사 실패: {command}\n{tail(output)}\n고친 뒤 다시 확인하세요.", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
