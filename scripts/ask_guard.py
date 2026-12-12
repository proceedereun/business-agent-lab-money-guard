"""총괄이 돌리려는 셸 명령을 돌리기 전에 보는 문지기. scripts/ask.py 가 Claude Code에 걸어 둔다.

Claude Code는 셸 명령을 돌리기 직전에 이 코드를 부르고 (PreToolUse), 돌리려는 명령을 JSON으로 넘긴다.
허락하는 명령은 하나다: 판단 스크립트에 관찰을 넘기는 명령.

    python3 scripts/orchestrator.py '<관찰을 적은 JSON>'

그 밖의 명령은 끝난 값 2로 막는다. Claude Code는 그 명령을 돌리지 않고, 아래의 글을 총괄에게 돌려준다.
읽기만 하는 명령(grep, cat, ls)도 막는다. 2026-12-12의 네 번째 실행에서 총괄이 grep을 돌렸고 거절되지 않았다.
넘어온 것을 읽지 못해도 막는다. 이 코드는 넘어온 글만 본다. 파일을 읽지 않고 아무것도 돌리지 않는다.
"""

import json
import shlex
import sys

ALLOWED_START = ["python3", "scripts/orchestrator.py"]
STOP = 2
SAID = "이 명령은 돌리지 않았다. 돌릴 수 있는 셸 명령은 하나다: python3 scripts/orchestrator.py '<관찰을 적은 JSON>' (작은따옴표로 싼 JSON 하나. 다른 명령을 잇거나 앞뒤에 붙이지 않는다)"


def allowed(command):
    """판단 스크립트에 JSON 하나를 넘기는 명령인가. 적는 모양도 하나만 받는다 (작은따옴표로 싼 것). 셸이 풀어 쓰는 글자가 끼어들 틈을 두지 않는다."""
    if not isinstance(command, str):
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    if len(words) != 3 or words[:2] != ALLOWED_START:
        return False
    try:
        seen = json.loads(words[2])
    except ValueError:
        return False
    return isinstance(seen, dict) and command.strip() == " ".join(ALLOWED_START) + " " + shlex.quote(words[2])


def main(text):
    try:
        asked = json.loads(text)
        if asked["tool_name"] != "Bash":
            return 0
        ok = allowed(asked["tool_input"]["command"])
    except Exception:  # 읽지 못한 것은 막는다
        ok = False
    if ok:
        return 0
    print(SAID, file=sys.stderr)
    return STOP


if __name__ == "__main__":
    try:
        code = main(sys.stdin.read())
    except BaseException:
        print(SAID, file=sys.stderr)
        code = STOP
    sys.exit(code)
