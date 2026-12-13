"""총괄이 도구를 쓰기 직전에 보는 문지기. scripts/ask.py 가 Claude Code에 걸어 둔다.

Claude Code는 도구를 쓰기 직전마다 이 코드를 부르고 (PreToolUse), 쓰려는 도구와 넘길 값을 JSON으로 넘긴다.

셸 명령: 허락하는 명령은 하나다. 판단 스크립트에 관찰을 넘기는 명령.

    python3 scripts/orchestrator.py '<관찰을 적은 JSON>'

  읽기만 하는 명령(grep, cat, ls)도 막는다. 2026-12-12의 네 번째 실행에서 총괄이 grep을 돌렸고 거절되지 않았다.

파일 읽기: 열 수 있는 자리는 둘이다 (사용자가 승인함, 2026-12-12). wiki/sample-person/ 과 wiki/rules/ 의 파일.
  경로는 ".."과 링크를 다 푼 뒤의 자리로 본다. 그 밖(tests/, docs/, wiki/claims/, private/, 저장소 밖 등)은 막는다.

그 밖의 도구: 모두 막는다. 총괄에게 준 도구는 파일 읽기와 셸 둘뿐이다.

막을 때는 끝난 값 2로 끝난다. Claude Code는 그 도구를 쓰지 않고, 아래의 글을 총괄에게 돌려준다.
넘어온 것을 읽지 못해도 막는다. 이 코드는 넘어온 글과 경로가 가리키는 자리만 본다. 파일의 글을 읽지 않고 아무것도 돌리지 않는다.
"""

import json
import os
import shlex
import sys

ALLOWED_START = ["python3", "scripts/orchestrator.py"]
STOP = 2
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
READABLE = ["wiki/sample-person", "wiki/rules"]  # 읽기 도구로 열 수 있는 폴더. 저장소의 맨 위에서 본 자리다
SAID_READ = "이 파일은 열지 않았다. 읽기 도구로 열 수 있는 자리는 둘이다: wiki/sample-person/ 과 wiki/rules/ 의 파일"
SAID_OTHER = "이 도구는 쓰지 않았다. 쓸 수 있는 도구는 둘이다: wiki/sample-person/ 과 wiki/rules/ 의 파일을 여는 읽기 도구, 그리고 셸 명령 python3 scripts/orchestrator.py '<관찰을 적은 JSON>'"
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


def readable(path, cwd=None):
    """읽기 도구로 열어도 되는 자리인가. 경로는 ".."과 링크를 다 푼 뒤의 자리로 본다. 폴더 자체는 받지 않는다."""
    if not isinstance(path, str) or not path.strip() or path.startswith("~"):
        return False
    base = cwd if isinstance(cwd, str) and cwd else ROOT
    real = os.path.realpath(os.path.join(base, path))
    return any(real.startswith(os.path.realpath(os.path.join(ROOT, folder)) + os.sep) for folder in READABLE)


def main(text):
    said = SAID_OTHER
    try:
        asked = json.loads(text)
        tool = asked["tool_name"]
        if tool == "Bash":
            said = SAID
            ok = allowed(asked["tool_input"]["command"])
        elif tool == "Read":
            said = SAID_READ
            ok = readable(asked["tool_input"]["file_path"], asked.get("cwd"))
        else:
            ok = False
    except Exception:  # 읽지 못한 것은 막는다
        ok = False
    if ok:
        return 0
    print(said, file=sys.stderr)
    return STOP


if __name__ == "__main__":
    try:
        import utf8

        utf8.use_utf8()  # Claude Code가 주는 글은 UTF-8이다. 맞추지 못해도 아래에서 막는다
        code = main(sys.stdin.read())
    except BaseException:
        print(SAID_OTHER, file=sys.stderr)
        code = STOP
    sys.exit(code)
