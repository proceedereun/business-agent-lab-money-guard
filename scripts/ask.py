"""총괄을 부르는 명령 하나. 질문 하나를 넘기면 판단 스크립트가 낸 답의 글이 나온다.

지금 로그인된 Claude Code를 화면 없이 돌린다 (claude -p). 총괄 서브에이전트의 정의
(.claude/agents/orchestrator.md)를 그 실행의 에이전트로 쓴다 (--agent orchestrator).
API 키를 쓰지 않는다. 키가 환경에 있어도 Claude Code에 넘기지 않는다.

- 허락하는 도구는 둘이다: 파일 읽기, 그리고 판단 스크립트 한 명령.
- 도구는 쓰이기 전에 문지기(scripts/ask_guard.py)를 거친다. 셸 명령은 판단 스크립트에 관찰을 넘기는 명령 말고는 돌지 않는다.
  파일 읽기는 wiki/sample-person/ 과 wiki/rules/ 의 파일 말고는 열리지 않는다 (사용자가 승인함, 2026-12-12). 그 밖의 도구는 쓰이지 않는다.
  허락 목록만으로는 읽기만 하는 명령(grep 등)이 거절되지 않았다 (2026-12-12의 네 번째 실행). 그래서 기계로 막는다.
- 이 명령으로 부르면 대기 항목이 저절로 쌓인다. 총괄은 정의 파일의 명령대로 옵션 없이 판단 스크립트를
  돌리고, 판단 스크립트가 이 명령이 넣어 둔 환경 값을 보고 쌓는다. 사람이 관찰을 다시 넘기지 않는다.
- 행동은 총괄이 고른다 (사용자가 정함, 2026-12-13). 판단 스크립트는 고르지 않는다. 받을지 막을지를 정하고, 받은 행동을 실행해 답의 글을 낸다 (scripts/choice_gate.py).
  이 명령은 질문 글을 적은 상태 파일을 만들어 환경 값으로 넘긴다. 관찰이 가리키는 사람이 질문에 있는지를 판단 스크립트가 그 글과 견준다. 처음 낸 관찰, 시도 횟수, 스크립트가 낸 글이 거기 적힌다.
  총괄은 그 파일을 열 수 없다 (문지기가 막는다). 끝나면 지운다.
- 물을 때마다 물은 날짜, 질문, 총괄이 고른 행동과 채점표의 행동, 막힌 시도, 바꾸려 한 관찰의 칸, 걸린 금액을
  커밋되지 않는 자리(private/ask-log.jsonl)에 한 줄 남긴다. 답의 글은 남기지 않는다 (사용자가 정함, 2026-12-12).
- 사용자에게 내보내는 글은 총괄(모델)이 쓴 글이 아니다 (사용자가 정함, 2026-12-14). 판단 스크립트가 상태 파일에 적어 둔
  "답에 옮길 글"과 대기 항목의 줄을 글자 그대로 내보낸다. 총괄이 마지막에 쓴 글은 한 글자도 내보내지 않는다.
  그 앞에 한 줄을 붙인다: 총괄이 뽑은 관찰, 고른 행동, 막힌 횟수. 상태 파일에서 꺼내되 스크립트가 정해 둔 값만 싣는다
  (사용자가 정함, 2026-12-15). 총괄이 쓴 글은 이 줄에도 없다. 까닭은 기록에만 남긴다. 관찰과 행동은 총괄이 정한 것이고,
  그 관찰이 사실인지는 스크립트가 확인하지 않았다고 그 줄에 적는다.
- 총괄의 마지막 글에 든 금액(…원)과 쉼표가 든 수가 모두 그 실행에서 스크립트가 낸 글에 있었는지는 기록에 남긴다.
  없던 것이 있으면 대기 항목에도 올린다. 답은 스크립트의 글이 나가므로 그 때문에 답을 내보내지 않는 일은 없다.
  이 검사가 알아보지 못하는 것: 한글로 풀어 쓴 금액, 쉼표도 "원"도 없는 수(₩500000 같은 것), 퍼센트, 스크립트가 낸 수를 다른 뜻으로 쓴 것.
- 상태 파일이 실행 도중에 없어지거나 비거나 읽히지 않으면 새 질문으로 보지 않고 답 없이 끝낸다 (사용자가 정함, 2026-12-15).
- 총괄을 부르지 못했으면 끝난 값과 까닭만 말한다. 총괄이 쓴 글은 내보내지 않는다.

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
import safe_write
import sample_person
import utf8

ROOT = Path(__file__).resolve().parent.parent
AGENT = "orchestrator"
GUARD = ROOT / "scripts" / "ask_guard.py"
ASK_LOG = ROOT / "private" / "ask-log.jsonl"  # 커밋되지 않는다 (.gitignore 의 private/)
ANSWERED, NO_ANSWER, LOST = "나왔다", "답 없음", "답 없음 (상태 파일을 잃음)"
KIND_HELD = "금액 검사에 걸림"  # 대기 항목의 갈래
# 총괄이 행동을 고르지 않고 쓴 답은 내보내지 않는다 (사용자가 정함, 2026-12-14). 판단 스크립트를 한 번도 부르지 않았거나,
# 부르기는 했지만 받아들여진 행동이 없고 끝에도 닿지 않은 채로 답을 쓴 경우다.
NOT_CHOSEN = "내보내지 않음 (행동을 고르지 않음)"
NOT_CHOSEN_ANSWER = "총괄이 행동을 고르지 않았다. 답을 만들지 않았다."
NOT_CHOSEN_ITEM = "행동을 고르지 않음: 총괄이 받아들여진 행동 없이 답을 써서 그 답을 내보내지 않았다"
# 총괄의 마지막 글에 스크립트가 내지 않은 금액이 있었을 때의 대기 항목. 그 글은 나가지 않았다. 나간 것은 스크립트의 글이다.
HELD_ITEM = "금액 검사에 걸림: 총괄의 마지막 글에 스크립트가 내지 않은 금액이 있었다. 그 글은 내보내지 않았고 스크립트의 글이 나갔다"
# 답의 앞줄의 머리. 값은 스크립트가 정해 둔 것만 싣지만, 어느 값인지는 총괄이 정했다.
FRONT = "총괄이 뽑은 관찰과 고른 행동 (이 관찰이 사실인지는 스크립트가 확인하지 않았다)"
NOT_IN_TABLE = "표에 없는 글 (기록에만 남겼다)"
WHY_KEPT_BACK = "까닭은 기록에만 남겼다"
NOTHING_TAKEN = "받아들여진 것 없음"
SAW_ORDERS = "지시처럼 보이는 글: 봤다"  # 총괄이 마지막 글에 이렇게 적었는지를 기록에 남긴다
STDERR_SHOWN = 300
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


def shown_observation(seen):
    """잠긴 관찰을 앞줄에 실을 글로 바꾼다. 스크립트가 정해 둔 값만 싣는다. 총괄이 쓴 글은 되풀이하지 않는다.

    - 선택지가 정해진 칸과 결제일: 읽을 때 값과 모양을 이미 확인했다 (orchestrator.check_observations)
    - 판단이 필요한 것: 스크립트가 아는 낱말만. 모르는 글은 개수만
    - 사례 칸: 그 세금의 표에 있는 사례 글자일 때만
    - 인물: 읽을 때 질문에 글자 그대로 있는지 확인한 이름이다 (choice_gate.check_named)
    """
    tables = {
        orchestrator.CASE: {row["case"] for row in sample_person.read_trades()},
        orchestrator.HOME_CASE: {row["case"] for row in sample_person.read_home_purchases()},
    }
    shown = {
        **{field: seen[field] for field in orchestrator.ALLOWED},
        orchestrator.JUDGMENT: orchestrator.shown_judgment(seen[orchestrator.JUDGMENT]) or "없음",
        orchestrator.SALE_DAYS: ", ".join(seen[orchestrator.SALE_DAYS]) or "없음",
        orchestrator.PERSON: seen[orchestrator.PERSON] or "빈칸",
        **{field: (seen[field] if seen[field] in table else NOT_IN_TABLE) if seen[field] else "빈칸" for field, table in tables.items()},
    }
    return " / ".join(f"{field}={shown[field]}" for field in orchestrator.FIELDS)


def front_line(session):
    """답의 앞줄: 총괄이 뽑은 관찰, 고른 행동, 막힌 횟수. 상태 파일에서만 꺼낸다. 줄바꿈 없는 한 줄이다. 까닭은 싣지 않는다."""
    seen, tries = session[gate.OBSERVED], session[gate.TRIED]
    taken = [one for one in tries if one[gate.RESULT] == gate.ACCEPTED]
    # 관찰이 한 번도 읽히지 않은 채 횟수의 끝에 닿을 수 있다. 그때는 잠긴 관찰이 없다
    parts = [FRONT, "관찰: " + (shown_observation(seen) if seen else "읽힌 것 없음")]
    parts.append("고른 행동: " + (taken[-1][gate.CHOSEN] if taken else NOTHING_TAKEN))
    if taken:
        parts.append(WHY_KEPT_BACK)
    parts.append(f"막히거나 돌려보내진 횟수: {len(tries) - len(taken)}번")
    return " ".join(" — ".join(parts).split())


def what_goes_out(session):
    """사용자에게 내보내는 글. 앞줄(스크립트가 정해 둔 값만 싣는다), 판단 스크립트가 상태 파일에 적어 둔 "답에 옮길 글", 대기 항목의 줄. 총괄의 마지막 글은 쓰지 않는다."""
    lines = [front_line(session), "", session[gate.LAST_ANSWER]]
    if session[gate.SHOWN_PENDING]:
        lines += ["", "주간 보고서 대기 항목: " + "; ".join(session[gate.SHOWN_PENDING])]
    return "\n".join(lines) + "\n"


def why_it_failed(done):
    """총괄을 부르지 못한 까닭. 총괄이 쓴 글(표준 출력)은 싣지 않는다. Claude Code가 오류로 낸 글도 숫자가 있으면 싣지 않는다."""
    said = " ".join(done.stderr.split())
    if not said:
        return "Claude Code가 오류의 글을 내지 않았다."
    if re.search(r"\d", said):
        return "Claude Code가 낸 오류의 글에 숫자가 있어 싣지 않았다."
    return "Claude Code가 낸 오류의 글: " + said[:STDERR_SHOWN]


def not_chosen(session, today=None):
    """총괄이 행동을 고르지 않고 답을 썼을 때: 그 답을 내보내지 않고, 대기 항목에 올리고, 고르지 않았다는 글을 돌려준다."""
    _keep(session, NOT_CHOSEN_ITEM, "", pending_items.KIND_NOT_CHOSEN, today)
    return NOT_CHOSEN_ANSWER + "\n"


def keep_log(question, session, answer_state, today=None, caught=(), copied=None, saw_orders=None):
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
        "잠긴 관찰": session[gate.OBSERVED],  # 처음 읽힌 관찰이다. 앞줄에 싣지 않은 것도 여기에는 남는다
        "총괄이 지시처럼 보이는 글을 봤다고 적었는가": saw_orders,
    }
    safe_write.add_line(ASK_LOG, json.dumps(one, ensure_ascii=False))


def ask(question, runner=subprocess.run, environ=None, today=None):
    """질문 하나를 총괄에게 넘기고, 판단 스크립트가 상태 파일에 적어 둔 답의 글을 돌려준다. 안 되면 까닭을 말하고 끝난다."""
    if not question.strip():
        sys.exit(USAGE)
    try:
        question.encode("utf-8")
    except UnicodeEncodeError:
        sys.exit("질문에 UTF-8로 적을 수 없는 글자가 있다. 답을 만들지 않았다.")
    with tempfile.TemporaryDirectory() as folder:
        session_file = Path(folder) / "session.json"  # 이 질문의 상태 파일. 여기서 만들고 판단 스크립트가 적는다. 끝나면 지운다
        gate.start_session(session_file, question)
        session = gate.new_session(question)
        env = build_env(environ)
        env[orchestrator.SESSION_ENV] = str(session_file)
        state, caught, copied, saw_orders = NO_ANSWER, [], None, None
        try:
            try:
                done = runner(build_command(question), cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS, stdin=subprocess.DEVNULL)
            except FileNotFoundError:
                sys.exit("claude 명령을 찾지 못했다. Claude Code가 깔려 있고 로그인되어 있어야 한다. 답을 만들지 않았다.")
            except subprocess.TimeoutExpired:
                sys.exit(f"{TIMEOUT_SECONDS}초 안에 끝나지 않았다. 답을 만들지 않았다.")
            if done.returncode != 0:  # 총괄이 쓴 글은 내보내지 않는다. 끝난 값과 까닭만 말한다
                sys.exit(f"총괄을 부르지 못했다 (끝난 값 {done.returncode}). 답을 만들지 않았다.\n{why_it_failed(done)}")
            try:
                session = gate.read_session(session_file)
            except gate.SessionLost as problem:
                state = LOST
                sys.exit(f"{problem} 답을 만들지 않았다.")
            # 총괄의 마지막 글은 내보내지 않는다. 기록에 남길 것만 본다
            caught = numbers_not_from_the_script(done.stdout, session[gate.PRINTED])
            copied = bool(session[gate.LAST_ANSWER]) and session[gate.LAST_ANSWER] in done.stdout
            saw_orders = SAW_ORDERS in done.stdout
            if not session[gate.IS_CLOSED]:  # 받아들여진 행동도 없고 끝에도 닿지 않았다
                state = NOT_CHOSEN
                return not_chosen(session, today)
            if caught:
                _keep(session, HELD_ITEM, (session[gate.TAKEN] or [""])[-1], KIND_HELD, today)
            state = ANSWERED
            return what_goes_out(session)
        finally:
            if state != LOST:
                try:
                    session = gate.read_session(session_file)
                except gate.SessionLost:
                    pass  # 남길 것이 질문뿐이다
            keep_log(question, session, state, today, caught, copied, saw_orders)


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    if len(sys.argv) != 2:
        sys.exit(USAGE)
    print(ask(sys.argv[1]), end="")
