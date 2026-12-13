"""출력과 하위 실행의 인코딩을 UTF-8로 맞춘다 (사용자가 정함, DECISIONS.md 의 12월 13일 줄).

Windows는 설정이 없으면 화면이 아닌 출력(파일이나 다른 프로그램으로 가는 글)을 UTF-8이 아닌 코드 페이지로 적는다.
그러면 한글이나 줄표를 적다가 멈추거나, 받는 쪽이 글을 잘못 읽는다. 명령으로 돌릴 수 있는 스크립트는
맨 먼저 use_utf8() 을 부른다. 다른 파이썬을 하위 실행으로 부를 때는 child_env() 의 환경 값을 넘긴다.
세법 규칙도 계산도 여기에는 없다.
"""

import sys

CHILD_SETTINGS = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}


def use_utf8():
    """표준 입력, 표준 출력, 표준 오류를 UTF-8로 맞춘다. 맞출 수 없는 흐름(테스트가 바꿔 끼운 것 등)은 그대로 둔다."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


def child_env(env):
    """하위 실행에 넘길 환경 값. 그 안에서 도는 파이썬도 UTF-8로 읽고 쓰게 한다. 넘겨받은 것은 고치지 않는다."""
    return {**env, **CHILD_SETTINGS}
