"""총괄을 부르는 명령 하나. 질문 하나를 넘기면 총괄의 답이 나온다.

지금 로그인된 Claude Code를 화면 없이 돌린다 (claude -p). 총괄 서브에이전트의 정의
(.claude/agents/orchestrator.md)를 그 실행의 에이전트로 쓴다 (--agent orchestrator).
API 키를 쓰지 않는다. 키가 환경에 있어도 Claude Code에 넘기지 않는다.

- 허락하는 도구는 둘이다: 파일 읽기, 그리고 판단 스크립트 한 명령. 그 밖의 것은 거절된다.
- 이 명령으로 부르면 대기 항목이 저절로 쌓인다. 총괄은 정의 파일의 명령대로 옵션 없이 판단 스크립트를
  돌리고, 판단 스크립트가 이 명령이 넣어 둔 환경 값을 보고 쌓는다. 사람이 관찰을 다시 넘기지 않는다.
- 답은 Claude Code가 낸 글 그대로다. 이 코드는 답을 고치거나 만들지 않는다.

쓰는 법: scripts/ask.sh "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
"""

import os
import subprocess
import sys
from pathlib import Path

import orchestrator

ROOT = Path(__file__).resolve().parent.parent
AGENT = "orchestrator"
ALLOWED_TOOLS = ["Read", "Bash(python3 scripts/orchestrator.py:*)"]
TIMEOUT_SECONDS = 600
# Claude Code에 넘기지 않는 환경 값: 키와 토큰, 그리고 다른 Claude Code 실행 안에서 불렸을 때 딸려 오는 값
DROPPED = ("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT")
USAGE = '쓰는 법: scripts/ask.sh "<질문 하나>"'


def build_command(question):
    """Claude Code를 화면 없이 돌리는 명령. 질문은 글자 그대로 한 칸에 넣는다 (셸을 거치지 않는다)."""
    return ["claude", "-p", question, "--agent", AGENT, "--output-format", "text", "--strict-mcp-config", "--allowedTools", *ALLOWED_TOOLS]


def build_env(environ=None):
    environ = os.environ if environ is None else environ
    made = {name: value for name, value in environ.items() if not name.startswith(DROPPED)}
    made[orchestrator.KEEP_ENV] = "1"
    return made


def ask(question, runner=subprocess.run, environ=None):
    """질문 하나를 총괄에게 넘기고 답의 글을 돌려준다. 안 되면 까닭을 말하고 끝난다."""
    if not question.strip():
        sys.exit(USAGE)
    try:
        done = runner(build_command(question), cwd=str(ROOT), env=build_env(environ), capture_output=True, text=True, timeout=TIMEOUT_SECONDS, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        sys.exit("claude 명령을 찾지 못했다. Claude Code가 깔려 있고 로그인되어 있어야 한다. 답을 만들지 않았다.")
    except subprocess.TimeoutExpired:
        sys.exit(f"{TIMEOUT_SECONDS}초 안에 끝나지 않았다. 답을 만들지 않았다.")
    if done.returncode != 0 or not done.stdout.strip():
        sys.exit(f"총괄을 부르지 못했다 (끝난 값 {done.returncode}). 답을 만들지 않았다.\n{done.stderr.strip() or done.stdout.strip()}")
    return done.stdout


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(USAGE)
    print(ask(sys.argv[1]), end="")
