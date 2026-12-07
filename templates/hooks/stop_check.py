#!/usr/bin/env python3
"""Stop hook: before Claude finishes, check that documents carry no unsourced numbers.

Exit 2 keeps Claude working and shows the reason. `stop_hook_active` prevents loops:
if Claude is already continuing because of this hook, let it stop.
"""

from __future__ import annotations

import sys
from pathlib import Path

from _common import load_config, project_dir, read_event, run, tail


def main() -> int:
    event = read_event()
    if event.get("stop_hook_active"):
        return 0
    claims = load_config().get("claims", {})
    if not claims.get("check_on_stop", True):
        return 0
    tool = project_dir() / ".claude" / "tools" / "claim_check.py"
    if not tool.exists():
        return 0
    code, output = run(f"python3 {Path(tool)} check", timeout=120)
    if code != 0:
        print(f"끝내기 전에 문서의 숫자 근거를 확인하세요 (claim-check 실패):\n{tail(output)}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
