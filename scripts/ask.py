"""총괄을 부르는 명령 하나. 질문 하나를 넘기면 총괄의 답이 나온다.

지금 로그인된 Claude Code를 화면 없이 돌린다 (claude -p). 총괄 서브에이전트의 정의
(.claude/agents/orchestrator.md)를 그 실행의 에이전트로 쓴다 (--agent orchestrator).
API 키를 쓰지 않는다. 키가 환경에 있어도 Claude Code에 넘기지 않는다.

- 허락하는 도구는 둘이다: 파일 읽기, 그리고 판단 스크립트 한 명령.
- 도구는 쓰이기 전에 문지기(scripts/ask_guard.py)를 거친다. 셸 명령은 판단 스크립트에 관찰을 넘기는 명령 말고는 돌지 않는다.
  파일 읽기는 wiki/sample-person/ 과 wiki/rules/ 의 파일 말고는 열리지 않는다 (사용자가 승인함, 2026-12-12). 그 밖의 도구는 쓰이지 않는다.
  허락 목록만으로는 읽기만 하는 명령(grep 등)이 거절되지 않았다 (2026-12-12의 네 번째 실행). 그래서 기계로 막는다.
- 이 명령으로 부르면 대기 항목이 저절로 쌓인다. 총괄은 정의 파일의 명령대로 옵션 없이 판단 스크립트를
  돌리고, 판단 스크립트가 이 명령이 넣어 둔 환경 값을 보고 쌓는다. 사람이 관찰을 다시 넘기지 않는다.
- 물을 때마다 물은 날짜, 질문, 판단 스크립트가 고른 행동을 커밋되지 않는 자리(private/ask-log.jsonl)에 한 줄 남긴다.
  답의 글은 남기지 않는다 (사용자가 정함, 2026-12-12).
- 답은 Claude Code가 낸 글 그대로다. 이 코드는 답을 고치거나 만들지 않는다.

쓰는 법: scripts/ask.sh "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
"""

import json
import os
import shlex
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import orchestrator
import utf8

ROOT = Path(__file__).resolve().parent.parent
AGENT = "orchestrator"
GUARD = ROOT / "scripts" / "ask_guard.py"
ASK_LOG = ROOT / "private" / "ask-log.jsonl"  # 커밋되지 않는다 (.gitignore 의 private/)
ANSWERED, NO_ANSWER = "나왔다", "답 없음"
ALLOWED_TOOLS = ["Read", "Bash(python3 scripts/orchestrator.py:*)"]
TIMEOUT_SECONDS = 600
# Claude Code에 넘기지 않는 환경 값: 키와 토큰, 그리고 다른 Claude Code 실행 안에서 불렸을 때 딸려 오는 값
DROPPED = ("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT")
USAGE = '쓰는 법: scripts/ask.sh "<질문 하나>"'


def build_command(question):
    """Claude Code를 화면 없이 돌리는 명령. 질문은 글자 그대로 한 칸에 넣는다 (셸을 거치지 않는다)."""
    return ["claude", "-p", question, "--agent", AGENT, "--output-format", "text", "--strict-mcp-config", "--settings", guard_settings(), "--allowedTools", *ALLOWED_TOOLS]


def guard_settings():
    """Claude Code에 넘기는 설정: 도구를 쓰기 전마다 문지기를 부른다. 문지기가 막으면 그 도구는 쓰이지 않는다."""
    guard = {"type": "command", "command": "python3 " + shlex.quote(str(GUARD))}
    return json.dumps({"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [guard]}]}})


def build_env(environ=None):
    environ = os.environ if environ is None else environ
    made = {name: value for name, value in environ.items() if not name.startswith(DROPPED)}
    made[orchestrator.KEEP_ENV] = "1"
    return utf8.child_env(made)  # 문지기와 판단 스크립트(하위 실행의 파이썬)도 UTF-8로 읽고 쓴다


def keep_log(question, actions_file, answered, today=None):
    """물은 날짜, 질문, 판단 스크립트가 고른 행동을 한 줄 남긴다. 답의 글은 남기지 않는다."""
    lines = [json.loads(line) for line in Path(actions_file).read_text(encoding="utf-8").splitlines() if line.strip()]
    one = {"날짜": (today or date.today()).isoformat(), "질문": question, "행동": lines[-1]["행동"] if lines else [], "판단 스크립트를 돌린 횟수": len(lines), "답": ANSWERED if answered else NO_ANSWER}
    ASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(ASK_LOG, "a", encoding="utf-8") as kept:
        kept.write(json.dumps(one, ensure_ascii=False) + "\n")


def ask(question, runner=subprocess.run, environ=None, today=None):
    """질문 하나를 총괄에게 넘기고 답의 글을 돌려준다. 안 되면 까닭을 말하고 끝난다."""
    if not question.strip():
        sys.exit(USAGE)
    with tempfile.TemporaryDirectory() as folder:
        actions_file = Path(folder) / "actions.jsonl"  # 판단 스크립트가 고른 행동을 적는 자리. 끝나면 지운다
        actions_file.touch()
        env = build_env(environ)
        env[orchestrator.ACTIONS_ENV] = str(actions_file)
        answered = False
        try:
            try:
                done = runner(build_command(question), cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS, stdin=subprocess.DEVNULL)
            except FileNotFoundError:
                sys.exit("claude 명령을 찾지 못했다. Claude Code가 깔려 있고 로그인되어 있어야 한다. 답을 만들지 않았다.")
            except subprocess.TimeoutExpired:
                sys.exit(f"{TIMEOUT_SECONDS}초 안에 끝나지 않았다. 답을 만들지 않았다.")
            if done.returncode != 0 or not done.stdout.strip():
                sys.exit(f"총괄을 부르지 못했다 (끝난 값 {done.returncode}). 답을 만들지 않았다.\n{done.stderr.strip() or done.stdout.strip()}")
            answered = True
            return done.stdout
        finally:
            keep_log(question, actions_file, answered, today)


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    if len(sys.argv) != 2:
        sys.exit(USAGE)
    print(ask(sys.argv[1]), end="")
