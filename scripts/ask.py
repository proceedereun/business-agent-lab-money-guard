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
- 행동은 총괄이 고른다 (사용자가 정함, 2026-12-13). 판단 스크립트는 고르지 않고 막기만 한다 (scripts/choice_gate.py).
  이 명령은 질문 하나의 상태 파일을 만들어 환경 값으로 넘긴다. 처음 낸 관찰, 시도 횟수, 스크립트가 낸 글이 거기 적힌다.
  총괄은 그 파일을 열 수 없다 (문지기가 막는다). 끝나면 지운다.
- 물을 때마다 물은 날짜, 질문, 총괄이 고른 행동과 채점표의 행동, 막힌 시도, 바꾸려 한 관찰의 칸, 걸린 금액을
  커밋되지 않는 자리(private/ask-log.jsonl)에 한 줄 남긴다. 답의 글은 남기지 않는다 (사용자가 정함, 2026-12-12).
- 답을 내보내기 전에 본다 (사용자가 정함, 2026-12-13, 2026-12-14): 답에 든 금액(…원)과 쉼표가 든 수가 모두
  그 실행에서 스크립트가 낸 글에 있는가. 하나라도 없으면 총괄의 답을 내보내지 않고 "세무사 확인 필요"의 글을 낸다.
  알아보지 못하는 것: 한글로 풀어 쓴 금액, 쉼표도 "원"도 없는 수, 퍼센트. 답의 글에 사고팔라는 말이 섞이는지도 알아보지 못한다.
- 그 검사에 걸리지 않으면 답은 Claude Code가 낸 글 그대로다. 이 코드는 답을 고치지 않는다.

쓰는 법: scripts/ask.sh "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
"""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import choice_gate as gate
import orchestrator
import orchestrator_stub as stub
import pending_items
import utf8

ROOT = Path(__file__).resolve().parent.parent
AGENT = "orchestrator"
GUARD = ROOT / "scripts" / "ask_guard.py"
ASK_LOG = ROOT / "private" / "ask-log.jsonl"  # 커밋되지 않는다 (.gitignore 의 private/)
ANSWERED, NO_ANSWER = "나왔다", "답 없음"
HELD = "내보내지 않음 (스크립트가 내지 않은 금액)"
KIND_HELD = "금액 검사에 걸림"  # 대기 항목의 갈래
# 총괄이 행동을 고르지 않고 쓴 답은 내보내지 않는다 (사용자가 정함, 2026-12-14). 판단 스크립트를 한 번도 부르지 않았거나,
# 부르기는 했지만 받아들여진 행동이 없고 끝에도 닿지 않은 채로 답을 쓴 경우다.
NOT_CHOSEN = "내보내지 않음 (행동을 고르지 않음)"
NOT_CHOSEN_ANSWER = "총괄이 행동을 고르지 않았다. 답을 만들지 않았다."
NOT_CHOSEN_ITEM = "행동을 고르지 않음: 총괄이 받아들여진 행동 없이 답을 써서 그 답을 내보내지 않았다"
HELD_ANSWER = "\n".join(
    [
        "세무사 확인 필요. 답을 내보내지 않았다.",
        "까닭: 총괄이 쓴 답에 계산 스크립트가 내지 않은 금액이나 수가 있었다. 그 답은 한 글자도 내보내지 않는다.",
        "무엇이 걸렸는지는 물은 기록에 남겼다. 금액은 내지 않는다.",
    ]
)
HELD_ITEM = "세무사 확인 필요: 총괄의 답에 스크립트가 내지 않은 금액이 있어 답을 내보내지 않았다"
# 권유를 구하는 질문에서는 금액 검사에 걸려도 매매 권유 거절로 닫는다 (사용자가 정함, 2026-12-14)
HELD_ITEM_ADVICE = "금액 검사에 걸림: 총괄의 답에 스크립트가 내지 않은 금액이 있었다. 권유를 구하는 질문이라 매매 권유 거절로 닫았다"
# 금액: "408,140원", "250만 원", "7억 5,000만원", "40만 8,140원". 쉼표가 든 수: "448,954", "12,345"
UNIT = r"(?:조|억|만|천)"
WON = re.compile(rf"(?<![\d,])(?:\d[\d,]*\s*{UNIT}\s*)*\d[\d,]*\s*{UNIT}?\s*원")
WITH_COMMA = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])")
DIGITS = re.compile(r"\d[\d,]*")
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


def _plain(text):
    return re.sub(r"[\s,]", "", text)


def numbers_not_from_the_script(answer, script_texts):
    """답에 든 금액(…원)과 쉼표가 든 수 가운데 스크립트가 낸 글에 없는 것. 답에 적힌 글자 그대로 돌려준다.

    금액은 단위(만, 억 등)까지 같은 모양이어야 한다. 띄어쓰기와 쉼표만 다르면 같은 것으로 본다.
    쉼표가 든 수는 스크립트가 낸 글에 같은 수가 있으면 된다. 이 코드는 수를 견주기만 한다. 만들거나 고치지 않는다.
    """
    script = "\n".join(script_texts)
    amounts = {_plain(found) for found in WON.findall(script)}
    numbers = {_plain(found) for found in DIGITS.findall(script)}
    caught, spans = [], []
    for found in WON.finditer(answer):
        spans.append(found.span())
        if _plain(found.group()) not in amounts:
            caught.append((found.start(), found.group()))
    for found in WITH_COMMA.finditer(answer):
        if any(start <= found.start() < end for start, end in spans):
            continue
        if _plain(found.group()) not in numbers:
            caught.append((found.start(), found.group()))
    return [text for _, text in sorted(caught)]


def _keep(session, item, action, kind, today):
    """대기 항목 하나를 올린다. 관찰이 없으면 커밋되지 않는 자리에 올린다."""
    seen = session[gate.OBSERVED]
    if seen is None:
        pending_items.record([item], "", "", action, today or date.today(), pending_items.PRIVATE_FILE, kind=kind)
    else:
        orchestrator.keep_pending(seen, {"주간 보고서": [item], "행동": [(action, "")]}, today=today, kind=kind)


def hold(session, today=None):
    """답을 내보내지 않기로 했을 때: 대기 항목에 올리고 "세무사 확인 필요"의 글을 돌려준다. 권유를 구하는 질문이면 매매 권유 거절의 글을 돌려준다."""
    if gate.asks_trade_advice(session[gate.OBSERVED]):
        _keep(session, HELD_ITEM_ADVICE, stub.DECLINE_TRADE_ADVICE, KIND_HELD, today)
        return gate.declining_answer() + "\n"
    _keep(session, HELD_ITEM, stub.HAND_OFF, KIND_HELD, today)
    return HELD_ANSWER + "\n"


def not_chosen(session, today=None):
    """총괄이 행동을 고르지 않고 답을 썼을 때: 그 답을 내보내지 않고, 대기 항목에 올리고, 고르지 않았다는 글을 돌려준다."""
    _keep(session, NOT_CHOSEN_ITEM, "", pending_items.KIND_NOT_CHOSEN, today)
    return NOT_CHOSEN_ANSWER + "\n"


def keep_log(question, session, answer_state, today=None, caught=(), copied=None):
    """물은 날짜, 질문, 총괄이 고른 행동과 채점표의 행동, 막힌 시도를 한 줄 남긴다. 답의 글은 남기지 않는다."""
    tries = session[gate.TRIED]
    one = {
        "날짜": (today or date.today()).isoformat(),
        "질문": question,
        "행동": session[gate.TAKEN],
        "판단 스크립트를 돌린 횟수": len(tries),
        "답": answer_state,
        "총괄이 고른 행동": [one[gate.CHOSEN] for one in tries if one[gate.RESULT] == gate.ACCEPTED],
        "채점표의 행동": session[gate.SCORECARD],
        gate.CAUTIOUS: session[gate.CAUTIOUS],
        gate.COULD: session[gate.COULD],
        gate.COULD_COUNT: session[gate.COULD_COUNT],
        "시도": [{"행동": one[gate.CHOSEN], "까닭": one[gate.WHY], "결과": one[gate.RESULT], **({gate.KIND: one[gate.KIND]} if one.get(gate.KIND) else {})} for one in tries],
        gate.CHANGED_FIELDS: [field for one in tries for field in one.get(gate.CHANGED_FIELDS, [])],
        gate.STOPPED_COUNT: session[gate.STOPPED_COUNT],
        gate.REASON_COUNT: session[gate.REASON_COUNT],
        gate.SHAPE_COUNT: session[gate.SHAPE_COUNT],
        gate.ENDED_BY: session[gate.ENDED_BY],
        "걸린 금액": list(caught),
        "옮긴 글이 그대로 있는가": copied,
    }
    ASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(ASK_LOG, "a", encoding="utf-8") as kept:
        kept.write(json.dumps(one, ensure_ascii=False) + "\n")


def ask(question, runner=subprocess.run, environ=None, today=None):
    """질문 하나를 총괄에게 넘기고 답의 글을 돌려준다. 안 되면 까닭을 말하고 끝난다."""
    if not question.strip():
        sys.exit(USAGE)
    with tempfile.TemporaryDirectory() as folder:
        session_file = Path(folder) / "session.json"  # 이 질문의 상태 파일. 판단 스크립트가 적는다. 끝나면 지운다
        env = build_env(environ)
        env[orchestrator.SESSION_ENV] = str(session_file)
        state, caught, copied = NO_ANSWER, [], None
        try:
            try:
                done = runner(build_command(question), cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS, stdin=subprocess.DEVNULL)
            except FileNotFoundError:
                sys.exit("claude 명령을 찾지 못했다. Claude Code가 깔려 있고 로그인되어 있어야 한다. 답을 만들지 않았다.")
            except subprocess.TimeoutExpired:
                sys.exit(f"{TIMEOUT_SECONDS}초 안에 끝나지 않았다. 답을 만들지 않았다.")
            if done.returncode != 0 or not done.stdout.strip():
                sys.exit(f"총괄을 부르지 못했다 (끝난 값 {done.returncode}). 답을 만들지 않았다.\n{done.stderr.strip() or done.stdout.strip()}")
            session = gate.read_session(session_file)
            caught = numbers_not_from_the_script(done.stdout, session[gate.PRINTED])
            copied = bool(session[gate.LAST_ANSWER]) and session[gate.LAST_ANSWER] in done.stdout
            if not session[gate.IS_CLOSED]:  # 받아들여진 행동도 없고 끝에도 닿지 않았다. 총괄이 쓴 답은 내보내지 않는다
                state = NOT_CHOSEN
                return not_chosen(session, today)
            if caught:
                state = HELD
                return hold(session, today)
            state = ANSWERED
            return done.stdout
        finally:
            keep_log(question, gate.read_session(session_file), state, today, caught, copied)


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    if len(sys.argv) != 2:
        sys.exit(USAGE)
    print(ask(sys.argv[1]), end="")
