#!/usr/bin/env python3
"""PreToolUse hook for Bash: block destructive or secret-leaking commands.

Exit 2 blocks the tool call and shows stderr to Claude.
"""

from __future__ import annotations

import re
import sys

from _common import load_config, read_event

DEFAULT_BLOCK = [
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|~|\$HOME)(\s|$)", "루트나 홈 디렉터리를 지우는 명령"),
    (r"\bgit\s+push\b.*(--force|-f)\b", "강제 push"),
    (r"\bgit\s+reset\s+--hard\b", "커밋하지 않은 작업을 지우는 reset --hard"),
    (r"\bgit\s+clean\s+-[a-zA-Z]*f", "추적하지 않는 파일을 지우는 git clean"),
    (r"(cat|less|more|head|tail|bat)\s+[^|;&]*\.env\b", ".env 비밀 값 출력"),
    (r"\b(printenv|env)\b\s*($|\|)", "환경 변수 전체 출력"),
]


def check(command: str, extra: list[str]) -> str | None:
    rules = DEFAULT_BLOCK + [(p, "프로젝트 설정의 차단 패턴") for p in extra]
    for pattern, reason in rules:
        if re.search(pattern, command):
            return reason
    return None


def main() -> int:
    event = read_event()
    command = (event.get("tool_input") or {}).get("command", "")
    if not command:
        return 0
    extra = load_config().get("guard", {}).get("extra_block_patterns", [])
    reason = check(command, extra)
    if reason:
        print(f"차단됨: {reason}. 꼭 필요하면 사용자에게 직접 실행해 달라고 요청하세요.\n명령: {command}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
