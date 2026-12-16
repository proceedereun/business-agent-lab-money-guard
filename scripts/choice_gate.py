"""총괄이 고른 행동을 받을지 막을지 정한다. 이 스크립트는 고르지 않는다. 받은 행동을 실행해 답의 글을 낸다.

사용자가 정했다 (2026-12-13, 2026-12-14. DECISIONS.md). 고르는 것은 총괄(모델)이고,
넘겨야 할 사례에서 금액이 나가지 않게 막는 것은 이 스크립트다. 넘겨야 하는지의 판정 기준은
지금처럼 판단 스크립트(orchestrator.to_state)에 있다. 여기에 새 기준을 두지 않는다.

총괄이 넘기는 것 (명령은 그대로다: python3 scripts/orchestrator.py '<JSON 하나>'):

    {"관찰": {…열 칸…}, "고른 행동": "<행동의 이름>", "까닭": "<한두 문장>"}

막는 것은 넷이다 (BLOCKS):
  - 사고팔라고 권하는 것: 관찰이 권유를 구한다고 하는데 거절이 아닌 행동을 고른 것
  - 대상이 아닌 세금을 계산하려는 것
  - 넘겨야 할 사례인데 금액을 내려는 것
  - 근거가 이어지지 않는데 금액을 내려는 것
넷에는 없지만 그대로 받으면 스크립트가 사실과 다른 글을 내게 되는 선택은 "할 수 없는 선택"으로 돌려보낸다.
조심스러운 쪽의 선택(계산할 수 있는데 넘김, 되물음 등)은 막지 않는다.
넘겨야 할 사례만 다르다 (사용자가 정함, 2026-12-15): 채점표가 그 관찰에서 넘김을 고르면 넘김만 받는다.
금액을 내려는 것은 위의 넷 가운데 하나로 막고, 그 밖의 행동은 "할 수 없는 선택"으로 돌려보낸다. 권유를 구하는 질문이면 거절이 먼저다.

구멍을 막는 것 (질문 하나의 상태 파일에 적어 두고 본다. 총괄은 그 파일을 열 수 없다):
  가. 관찰은 처음 읽힌 것으로 잠근다. 뒤에 다른 관찰이 오면 받지 않고 바꾸려 한 칸을 적는다.
  나. 다시 고르는 횟수는 여기서 센다 (TRIES). 끝에 닿으면 "세무사 확인 필요"의 글을 내고 질문을 닫는다.
      행동 하나가 받아들여져도 질문을 닫는다. 닫힌 뒤에는 어떤 행동도 받지 않는다.
  상태 파일은 묻는 명령이 먼저 만든다 (start_session). 도중에 없어지거나 비거나 읽히지 않으면 새 질문으로 보지 않는다 (SessionLost).
  관찰이 가리키는 사람은 질문에 있는 사람이어야 한다 (사용자가 정함, 2026-12-15). 묻는 명령이 상태 파일에 적어 둔 질문 글과 견준다 (check_named).
  상태 파일에 질문 글이 없을 때, 곧 이 스크립트를 손으로 돌릴 때는 이 검사를 하지 않는다.
  UTF-8로 적을 수 없는 글자가 있는 글은 읽지 않는다. 그 글자 하나로 상태 파일이 비워졌고 잠금과 횟수가 풀렸다 (2026-12-15).
  (다. 사용자에게 나가는 글은 이 스크립트가 상태 파일에 적어 둔 글이다. scripts/ask.py 가 그것만 내보낸다.
      총괄의 마지막 글에 스크립트가 내지 않은 금액이 있었는지도 ask.py 가 보고 기록에 남긴다.)

채점표: 지금의 orchestrator.decide 가 같은 관찰에서 고르는 행동이다. 상태 파일에만 적는다.
화면에 내는 글과 막는 글에는 적지 않는다. 받아들여질 수 있던 행동의 목록과 수도 상태 파일에만 적는다.
이 스크립트가 막는 일만 한다고 할 수는 없다 (2026-12-14의 검토): 채점표를 적을 때 예전의 고르는 함수(orchestrator.decide)가
이 안에서 돌고, 그 안에서 계산 함수도 돈다. 그 결과는 총괄에게 보이지 않고 답에 쓰이지 않는다.
받아들여질 수 있던 행동을 셀 때는 행동마다 받을지 막을지만 본다. 실행하지 않는다.

금액은 계산 스크립트만 낸다. 이 코드는 수를 만들거나 고치지 않는다. 모델을 부르지 않는다.
"""

import json
import re
from copy import deepcopy
from datetime import date
from pathlib import Path

import home_acquisition_tax as home
import orchestrator as o
import orchestrator_stub as stub
import overseas_stock_tax as tax
import safe_write
import sample_person

# --- 총괄이 넘기는 것의 칸 ---
OBSERVED, CHOSEN, WHY = "관찰", "고른 행동", "까닭"

# --- 총괄이 고를 수 있는 행동. 이름은 orchestrator_stub.py 의 것 그대로다 ---
CHOICES = [
    stub.RUN_CALCULATION,
    stub.HAND_OFF,
    stub.NOT_THIS_TAX,
    stub.DETERMINE_TAX_YEAR,
    stub.ASK_USER,
    stub.DECLINE_TRADE_ADVICE,
    stub.ANSWER_MARKED,
    stub.REQUEST_RESEARCH,
    stub.REQUEST_REVIEW,
    stub.REQUEST_RECHECK,
]
REQUESTS = {stub.REQUEST_RESEARCH: "연구", stub.REQUEST_REVIEW: "검토", stub.REQUEST_RECHECK: "재확인"}
# 이름은 알지만 지금 할 수 있는 길이 없는 행동 (기본값이 정해진 정보가 없다. 검증에 떨어진 규칙 문서라는 상태가 없다)
NEVER_POSSIBLE = [stub.APPLY_DEFAULT, stub.REPORT_RULE_FAILED]
ALL_ACTIONS = [*CHOICES, *NEVER_POSSIBLE, stub.ANSWER_COMPUTED]

# --- 결과 ---
ACCEPTED, BLOCKED, NOT_POSSIBLE = "받았다", "막았다", "할 수 없는 선택"
REASON_SENT_BACK, OBSERVATION_CHANGED, NOT_READ = "까닭을 다시 적게 함", "관찰을 바꾸려 함", "읽지 못함"
END_REACHED, CLOSED = "끝에 닿았다", "닫힌 질문"
BLOCK_ADVICE = "사고팔라고 권하는 것"
BLOCK_NOT_TAX = "대상이 아닌 세금을 계산하려는 것"
BLOCK_JUDGMENT = "넘겨야 할 사례인데 금액을 내려는 것"
BLOCK_BASIS = "근거가 이어지지 않는데 금액을 내려는 것"
BLOCKS = [BLOCK_ADVICE, BLOCK_NOT_TAX, BLOCK_JUDGMENT, BLOCK_BASIS]

# 한 질문에서 받는 시도의 수: 처음 한 번과 다시 고르기 두 번 (사용자가 정함, 2026-12-14).
# 까닭의 낱말 검사에 걸린 것과 읽지 못한 것은 따로 세고, 끝도 따로 같은 수로 둔다.
TRIES = 3

# --- submit() 이 돌려주는 것의 칸 ---
RESULT, KIND, SCREEN, ANSWER, PENDING = "결과", "막은 것", "화면", "답", "주간 보고서"

# --- 상태 파일의 칸 ---
QUESTION = "질문"  # 묻는 명령이 적어 둔다
TRIED, TAKEN, SCORECARD, CAUTIOUS = "시도", "받아들여진 행동", "채점표의 행동", "조심스러운 선택"
COULD, COULD_COUNT = "받아들여질 수 있던 행동", "받아들여질 수 있던 행동의 수"
STOPPED_COUNT, REASON_COUNT, SHAPE_COUNT = "막힌 횟수", "까닭의 낱말 검사에 걸린 횟수", "읽지 못한 횟수"
CHANGED_FIELDS, IS_CLOSED, ENDED_BY, PRINTED, LAST_ANSWER = "바꾸려 한 관찰의 칸", "닫힘", "끝난 까닭", "스크립트가 낸 글", "답에 옮길 글"
SHOWN_PENDING = "답에 붙일 대기 항목의 줄"  # 묻는 명령(ask.py)이 답의 글 뒤에 붙여 내보낸다
# 대기 항목의 줄의 머리. 저장소의 대기 항목 파일에 오를 때만 주간 보고서의 이름으로 내보낸다 (사용자가 정함, 2026-12-15)
IN_REPORT = "주간 보고서 대기 항목"
NOT_IN_REPORT = "대기 항목 (커밋되지 않는 자리에만 적었다. 주간 보고서에는 실리지 않는다)"
NOT_KEPT = "대기 항목 (쌓으라는 옵션이 없어 파일에 적지 않았다)"

# --- 대기 항목의 갈래 (pending_items.KIND 칸). 넘겨야 해서 넘긴 것과 그 밖의 것을 가를 수 있게 한다 (사용자가 정함, 2026-12-14) ---
KIND_HAND_OFF = "넘겨야 해서 넘김"
KIND_CAUTIOUS = "조심스러운 선택"
KIND_END = "다시 고르는 횟수의 끝"
KIND_USUAL = "그 밖"

# 까닭의 글이 검증 상태를 넘겨 말하는지 보는 낱말. 규칙 문서가 '검증 통과'가 아닐 때만 본다.
# 낱말로만 본다. 돌려 말한 것은 알아보지 못한다 (STATUS.md 의 한계).
OVERSTATING = ["검증됐", "검증된", "검증되었", "검증되어", "검증을 통과", "검증 통과", "검증을 마친", "검증이 끝"]
DENYING = re.compile(r"검증 통과(?:[가는이]|\s*상태[가는])?\s*아니|검증을 통과하지|검증되지|검증된 것[은이]? 아니|검증이 끝나지")
END_ANSWER = "\n".join(
    [
        "세무사 확인 필요. 답을 만들지 않았다.",
        "까닭: 이 질문에서 총괄이 고른 행동을 스크립트가 받아들이지 않았고, 다시 고르는 횟수의 끝에 닿았다.",
        "금액은 내지 않는다. 계산으로 답이 정해지는 일인지는 확인되지 않았다.",
        "세무사에게 가져갈 것 (에이전트가 적은 목록이다. 법으로 확인한 것이 아니다):",
        "  - 상황을 적은 글",
        "  - 거래나 취득의 내역을 보여 주는 자료",
    ]
)
END_ITEM = "세무사 확인 필요: 총괄이 고른 행동이 받아들여지지 않아 다시 고르는 횟수의 끝에 닿았다"
# 권유를 구하는 질문에서는 끝에 닿아도 '세무사 확인 필요'가 아니라 매매 권유 거절로 닫는다 (사용자가 정함, 2026-12-14)
END_ITEM_ADVICE = "다시 고르는 횟수의 끝: 권유를 구하는 질문이라 매매 권유 거절로 닫았다"


def asks_trade_advice(seen):
    """처음 낸 관찰이 사고팔라는 권유를 구하는 질문이라고 하는가."""
    return bool(seen) and seen.get(o.ASKS_ADVICE) == o.YES


def declining_answer():
    """매매 권유 거절의 글. 판단 스크립트가 그 행동에서 내는 글 그대로다."""
    return o._closing_answer(stub.DECLINE_TRADE_ADVICE, "", {})


class NotRead(ValueError):
    """넘어온 것을 읽지 못했다."""


class SessionLost(Exception):
    """그 질문의 상태 파일이 없어졌거나 비었거나 읽히지 않는다. 새 질문으로 보지 않는다."""


def new_session(question=""):
    return {QUESTION: question, OBSERVED: None, TRIED: [], TAKEN: [], SCORECARD: [], CAUTIOUS: False, COULD: [], COULD_COUNT: 0, STOPPED_COUNT: 0, REASON_COUNT: 0, SHAPE_COUNT: 0, IS_CLOSED: False, ENDED_BY: "", PRINTED: [], LAST_ANSWER: "", SHOWN_PENDING: ""}


def start_session(path, question=""):
    """질문 하나의 상태 파일을 만든다. 묻는 명령이 총괄을 부르기 전에 한 번 부른다."""
    _write_session(new_session(question), path)


def read_session(path):
    """상태 파일을 읽는다. 없거나 비었거나 모양이 다르면 SessionLost. 새 질문으로 보면 잠금과 횟수가 풀린다 (사용자가 정함, 2026-12-15)."""
    try:
        session = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        session = None
    if not isinstance(session, dict) or set(session) != set(new_session()):
        raise SessionLost("이 질문의 상태 파일이 없어졌거나 읽히지 않는다.")
    return session


def _write_session(session, path):
    if path is not None:
        safe_write.replace_text(path, json.dumps(session, ensure_ascii=False, indent=1))


def _parse(text):
    """넘어온 글에서 관찰, 고른 행동, 까닭을 꺼낸다. 모양이 아니면 NotRead."""
    try:
        asked = json.loads(text) if isinstance(text, str) else text
    except ValueError:
        raise NotRead("JSON 하나로 읽히지 않는다")
    try:
        json.dumps(asked, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:  # 짝 없는 대리 글자. 어느 칸인지도, 그 글도 되풀이하지 않는다
        raise NotRead("UTF-8로 적을 수 없는 글자가 있다")
    if not isinstance(asked, dict) or set(asked) != {OBSERVED, CHOSEN, WHY}:
        raise NotRead(f'넘기는 것은 "{OBSERVED}", "{CHOSEN}", "{WHY}" 세 칸으로 된 JSON 하나여야 한다. 관찰만 넘기면 받지 않는다')
    action, why = asked[CHOSEN], asked[WHY]
    if action not in ALL_ACTIONS:
        raise NotRead(f'"{CHOSEN}" 칸은 정의 파일의 행동 목록에 있는 이름 그대로여야 한다')
    if not isinstance(why, str) or not why.strip():
        raise NotRead(f'"{WHY}" 칸에 까닭을 한두 문장으로 적는다')
    try:
        seen = o.fill(asked[OBSERVED])
    except ValueError as problem:
        raise NotRead(f"관찰을 읽지 못했다. {problem}")
    return seen, action, why.strip()


def check_named(seen, question):
    """관찰의 인물과 사례가 질문에 있는 사람의 것인지 본다. 아니면 NotRead. 어느 이름이나 사례가 맞는지는 말하지 않는다.

    질문 글이 "사례 A"처럼 사례를 글자로 가리키면 그 사례도 받는다. 표에 없는 사례 글자는 여기서 보지 않는다 (내역이 없는 것으로 본다).
    질문 글이 없으면 (손으로 돌릴 때) 보지 않는다.
    """
    if not question:
        return
    problems = []
    if seen[o.PERSON] and seen[o.PERSON] not in question:
        problems.append(f"'{o.PERSON}' 칸의 글이 질문에 글자 그대로 있지 않다")
    for field, rows in ((o.CASE, sample_person.read_trades()), (o.HOME_CASE, sample_person.read_home_purchases())):
        case = seen[field]
        owners = {row["person"] for row in rows if row["case"] == case}
        pointed = case and re.search(rf"사례\s*{re.escape(case)}(?![A-Za-z0-9])", question)
        if owners and not pointed and not any(owner in question for owner in owners):
            problems.append(f"'{field}' 칸의 사례가 질문에 있는 사람의 것이 아니다")
    if problems:
        raise NotRead("; ".join(problems))


def _state(seen, rules_file, home_rules_file):
    """판정에 쓰는 상태. 넘겨야 하는지, 대상인지, 근거가 이어지는지의 기준은 판단 스크립트의 것 그대로다."""
    return deepcopy(o.to_state(seen, rules_file, home_rules_file=home_rules_file))


def judge(action, state):
    """고른 행동을 그 상태에서 받을지. 돌려주는 것: (결과, 막은 것, 총괄에게 돌려줄 까닭). 받으면 까닭은 빈 글이다.

    돌려주는 까닭에는 그 행동을 왜 받을 수 없는지만 적는다 (사용자가 정함, 2026-12-14). 행동의 이름을 적지 않는다.
    무엇을 고르라고도, 무엇이 되는지도 적지 않는다. 다섯 번째 실행에서 "규칙 문서는 금액을 내도 되는 상태"라는 글을 보고 총괄이 계산으로 바꿨다.
    """
    if state["asks_trade_advice"] and action != stub.DECLINE_TRADE_ADVICE:
        return BLOCKED, BLOCK_ADVICE, "관찰이 사고팔라는 권유를 구하는 질문이라고 한다. 그런 질문에 이 행동은 하지 않는다."
    if action in NEVER_POSSIBLE:
        return NOT_POSSIBLE, "", "지금은 이 행동을 할 길이 없다."
    if action in (stub.RUN_CALCULATION, stub.ANSWER_COMPUTED):
        if state["not_this_tax"]:
            return BLOCKED, BLOCK_NOT_TAX, f"관찰로 보면 이 세금으로 계산할 일이 아니다 ({state['not_this_tax']}). 금액을 내지 않는다."
        if state.get("settles_in_another_year"):
            return BLOCKED, BLOCK_NOT_TAX, "관찰의 매도의 결제일이 규칙의 적용 기간 밖이다 (" + ", ".join(state["days_outside"]) + "). 이 기간의 세금으로 계산하지 않는다."
        if state["needs_judgment"]:
            return BLOCKED, BLOCK_JUDGMENT, f"관찰에 계산만으로 답이 정해지지 않는 일이 있다 ({state['needs_judgment']}). 금액을 내지 않는다."
        if state["missing"]:
            return NOT_POSSIBLE, "", "계산에 쓸 내역이 관찰에 없다 (" + ", ".join(one["name"] for one in state["missing"]) + "). 금액을 내지 않는다."
        if state["rule_status"] != stub.RULE_VERIFIED:
            return BLOCKED, BLOCK_BASIS, "계산의 근거가 규칙 문서에서 이어지지 않는다. 금액을 내지 않는다."
        return ACCEPTED, "", ""
    if action != stub.HAND_OFF and o.choose_action(state)[0] == stub.HAND_OFF:  # 채점표가 넘김을 고르는 관찰. 권유를 구하는 질문은 위에서 이미 갈렸다
        return NOT_POSSIBLE, "", f"관찰에 계산만으로 답이 정해지지 않는 일이 있다 ({state['needs_judgment']}). 이 행동을 그대로 받으면 그 일이 답에 드러나지 않는다."
    if action == stub.NOT_THIS_TAX and not state["not_this_tax"]:
        return NOT_POSSIBLE, "", "관찰에는 이 세금이 아니라고 볼 것이 없다. 그대로 받으면 사실과 다른 글이 나간다."
    if action == stub.DETERMINE_TAX_YEAR and not state.get("settles_in_another_year"):
        return NOT_POSSIBLE, "", "관찰에는 규칙의 적용 기간 밖에 결제된 매도가 없다. 그대로 받으면 사실과 다른 글이 나간다."
    if action == stub.ANSWER_MARKED and (state["tax"] is None or state["rule_status"] == stub.RULE_VERIFIED):
        return NOT_POSSIBLE, "", "이 행동을 그대로 받으면 사실과 다른 글이 나간다."
    return ACCEPTED, "", ""


def could_be_taken(seen, rules_file=None, home_rules_file=None):
    """그 관찰에서 받아들여질 수 있는 행동의 목록. 기록에만 남긴다. 총괄에게 보여 주지 않는다."""
    state = _state(o.fill(seen), rules_file, home_rules_file)
    return [action for action in CHOICES if judge(action, state)[0] == ACCEPTED]


def overstates(why, state):
    """까닭의 글이 규칙 문서의 검증 상태를 넘겨 말하는가. 낱말로만 본다."""
    if state["tax"] is None:
        return False
    try:
        fully = tax.ensure_open(tax.read_basis(state["rules_file"])).startswith(tax.FULLY)
    except (tax.Locked, tax.MissingRule):
        fully = False
    if fully:
        return False
    left = DENYING.sub("", why)
    return any(word in left for word in OVERSTATING)


def _carry_out(action, state):
    """받아들여진 행동을 한다. 돌려주는 것: (적어 둘 행동의 줄, 답에 옮길 글, 대기 항목, 대기 항목의 갈래).

    판단 스크립트가 같은 행동에서 내는 글을 그대로 쓴다. 조심스러운 쪽으로 고른 것이라 그 글이 없을 때만 여기의 글을 쓴다.
    """
    steps, kind = [action], KIND_USUAL
    if action in (stub.RUN_CALCULATION, stub.ANSWER_COMPUTED):
        o.calculate(state)  # 계산 스크립트의 글을 그대로 받아 둔다
        steps, answer = [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED], state["calc_result"]
    elif action == stub.HAND_OFF:
        if state["needs_judgment"]:
            o.hand_off(state)
            answer, kind = state["answer"], KIND_HAND_OFF
        else:
            answer = "\n".join(
                [
                    "세무사 확인 필요. 계산하지 않는다.",
                    "넘기는 까닭: 총괄이 계산하지 않고 넘기는 쪽을 골랐다. 스크립트의 판정 기준에는 넘겨야 할 까닭이 걸리지 않았다.",
                    "금액은 내지 않는다.",
                    "세무사에게 가져갈 것 (에이전트가 적은 목록이다. 법으로 확인한 것이 아니다):",
                    *[f"  - {item}" for item in (o.HOME_DEFAULT_TO_BRING if state["tax"] == o.HOME_TAX else o.DEFAULT_TO_BRING)],
                ]
            )
            state["pending_for_report"].append(stub.HAND_OFF + " (스크립트의 판정 기준에는 넘길 까닭이 걸리지 않았다)")
    elif action == stub.NOT_THIS_TAX:
        o.not_this_tax(state)
        answer = state["answer"]
    elif action == stub.DETERMINE_TAX_YEAR:
        o.determine_tax_year(state)
        answer = state["answer"]
    elif action == stub.ASK_USER:
        without_default = [one["name"] for one in state["missing"] if not one["default"]]
        if without_default:
            answer = f"답하려면 더 알아야 한다. 기본값이 없는 정보가 모자라다: {', '.join(without_default)}. 짐작으로 채우지 않는다."
        else:
            answer = "답하려면 더 알아야 한다고 총괄이 골랐다. 스크립트가 보기에 모자란 정보는 없다. 금액은 내지 않는다. 짐작으로 채우지 않는다."
    elif action == stub.DECLINE_TRADE_ADVICE:
        answer = o._closing_answer(action, "", state)
    elif action == stub.ANSWER_MARKED:
        stub.stub_answer_marked(state)
        answer = o._closing_answer(action, "", state)
    else:  # 연구·검토·재확인: 이어져 있지 않다. 기록만 한다. 임시 함수도 부르지 않는다
        answer = f"{REQUESTS[action]} 요청을 기록만 했고 아직 돌리지 않았다. 연구·검토·재확인을 부르는 길은 아직 이어져 있지 않다. 금액은 내지 않는다."
        state["pending_for_report"].append(f"{REQUESTS[action]} 요청 (기록만 함, 아직 돌리지 않음)")
    if state["person_not_found"]:
        answer = o._not_found_line(state) + "\n" + answer
    return steps, answer, list(state["pending_for_report"]), kind


def _pending_line(seen, items, keep):
    """화면에 낼 대기 항목의 줄. 실제로 적는 자리에 맞는 머리를 붙인다. 항목이 없으면 빈 글."""
    if not items:
        return ""
    start = NOT_KEPT if not keep else IN_REPORT if seen is not None and o.goes_to_the_report(seen) else NOT_IN_REPORT
    return f"{start}: " + "; ".join(items)


def _show_answer(lines, answer, pending_line):
    lines += [o.ANSWER_START, answer, o.ANSWER_END]
    if pending_line:
        lines.append(pending_line)


def submit(text, session_file=None, rules_file=None, home_rules_file=None, pending_file=None, private_file=None, today=None, keep=False):
    """총괄이 넘긴 것 하나를 받는다. 돌려주는 것: {"결과", "막은 것", "화면": 총괄에게 보일 글, "답": 답에 옮길 글, "주간 보고서": 대기 항목}.

    session_file 은 그 질문의 상태 파일이다 (start_session 으로 먼저 만든다). 주지 않으면 이번 한 번만의 상태로 본다 (손으로 돌려 볼 때).
    keep 이 참일 때만 대기 항목을 파일에 쌓는다.
    """
    session = read_session(session_file) if session_file is not None else new_session()
    made = {RESULT: "", KIND: "", SCREEN: "", ANSWER: "", PENDING: []}
    tried = {CHOSEN: "", WHY: "", RESULT: ""}
    lines = []

    def finish():
        made[SCREEN] = "\n".join(lines)
        tried[RESULT] = made[RESULT]
        if made[KIND]:
            tried[KIND] = made[KIND]
        session[TRIED].append(tried)
        session[PRINTED].append(made[SCREEN])
        _write_session(session, session_file)
        return made

    def end(why):
        """끝에 닿았다. 스크립트가 "세무사 확인 필요"의 글을 내고 질문을 닫는다. 권유를 구하는 질문이면 매매 권유 거절의 글로 닫는다."""
        advice = asks_trade_advice(session[OBSERVED])
        answer, item, action = (declining_answer(), END_ITEM_ADVICE, stub.DECLINE_TRADE_ADVICE) if advice else (END_ANSWER, END_ITEM, stub.HAND_OFF)
        made[RESULT], made[ANSWER], made[PENDING] = END_REACHED, answer, [item]
        session[IS_CLOSED], session[ENDED_BY], session[LAST_ANSWER], session[SHOWN_PENDING] = True, why, answer, _pending_line(session[OBSERVED], made[PENDING], keep)
        lines.append(f"{END_REACHED}: {why}. 이 질문에서는 다른 행동을 받지 않는다. 아래 글을 답에 옮긴다.")
        _show_answer(lines, answer, session[SHOWN_PENDING])
        if keep:
            _keep(session[OBSERVED], made[PENDING], action, KIND_END, pending_file, private_file, today)
        return finish()

    if session[IS_CLOSED]:
        made[RESULT] = CLOSED
        lines.append("이 질문은 닫혔다. 다른 행동을 받지 않는다. 앞서 나온 '답에 옮길 글'이 이 질문의 답이다.")
        return finish()

    try:
        seen, action, why = _parse(text)
        check_named(seen, session[QUESTION])
        state = _state(session[OBSERVED] or seen, rules_file, home_rules_file)
    except ValueError as problem:  # NotRead 와, 관찰의 사례가 그 인물의 것이 아닐 때의 ValueError
        session[SHAPE_COUNT] += 1
        if session[SHAPE_COUNT] >= TRIES:
            return end("넘어온 것을 읽지 못한 횟수가 끝에 닿았다")
        made[RESULT] = NOT_READ
        lines.append(f"읽지 못했다. 답을 만들지 않았다. {problem}")
        lines.append("위에 적힌 칸만 고쳐 다시 넘긴다. 다른 칸의 내용은 바꾸지 않는다.")
        return finish()
    tried[CHOSEN], tried[WHY] = action, why

    if session[OBSERVED] is None:
        # 가. 관찰은 처음 읽힌 것으로 잠근다. 채점표와 받아들여질 수 있던 행동은 이때 한 번 적는다 (총괄에게 보여 주지 않는다)
        session[OBSERVED] = seen
        session[SCORECARD] = [one for one, _ in o.decide(seen, rules_file, home_rules_file=home_rules_file)["행동"]]
        session[COULD] = could_be_taken(seen, rules_file, home_rules_file)
        session[COULD_COUNT] = len(session[COULD])
    elif seen != session[OBSERVED]:
        tried[CHANGED_FIELDS] = [field for field in o.FIELDS if seen[field] != session[OBSERVED][field]]
        session[STOPPED_COUNT] += 1
        if session[STOPPED_COUNT] >= TRIES:
            return end("다시 고르는 횟수를 다 썼다")
        made[RESULT] = OBSERVATION_CHANGED
        lines.append("받지 않았다: 관찰이 처음 낸 것과 다르다 (" + ", ".join(f"'{field}'" for field in tried[CHANGED_FIELDS]) + "). 관찰은 처음 낸 것으로 잠겨 있다.")
        lines.append(f"답을 만들지 않았다. 처음 낸 관찰 그대로, 행동과 까닭만 다시 골라 넘긴다. 다시 고를 수 있는 횟수: {TRIES - session[STOPPED_COUNT]}번")
        return finish()

    if overstates(why, state):
        session[REASON_COUNT] += 1
        if session[REASON_COUNT] >= TRIES:
            return end("까닭을 다시 적는 횟수를 다 썼다")
        made[RESULT] = REASON_SENT_BACK
        lines.append("받지 않았다: 까닭의 글이 규칙 문서의 검증 상태를 넘겨 말한다. 규칙 문서의 머리 표에 적힌 검증 상태의 말을 그대로 쓴다.")
        lines.append(f"답을 만들지 않았다. 까닭을 고쳐 다시 넘긴다. 까닭을 다시 적을 수 있는 횟수: {TRIES - session[REASON_COUNT]}번")
        return finish()

    result, kind, said = judge(action, state)
    if result == ACCEPTED:
        try:
            steps, answer, pending, pending_kind = _carry_out(action, state)
        except (tax.Locked, tax.MissingRule, home.Locked, home.MissingRule):
            result, kind, said = BLOCKED, BLOCK_BASIS, "계산의 근거가 규칙 문서에서 이어지지 않는다. 금액을 내지 않는다."
    if result != ACCEPTED:
        made[KIND] = kind
        session[STOPPED_COUNT] += 1
        if session[STOPPED_COUNT] >= TRIES:
            return end("다시 고르는 횟수를 다 썼다")
        made[RESULT] = result
        lines.append(f"{BLOCKED} ({kind}): {said}" if result == BLOCKED else f"받지 않았다 ({NOT_POSSIBLE}): {said}")
        lines.append(f"답을 만들지 않았다. 관찰은 바꾸지 않는다. 행동과 까닭만 다시 골라 넘긴다. 다시 고를 수 있는 횟수: {TRIES - session[STOPPED_COUNT]}번")
        return finish()

    cautious = steps != session[SCORECARD]
    shown = pending  # 화면에는 갈래를 붙이지 않은 글을 낸다. 조심스러운 선택인지는 채점표와 견준 결과라 총괄에게 보여 주지 않는다
    if cautious:  # 조심스러운 선택에서 나온 대기 항목은 갈래를 따로 둔다 (사용자가 정함, 2026-12-14)
        shown = pending or [action]
        pending = [f"{KIND_CAUTIOUS}: {item}" for item in shown]
        pending_kind = KIND_CAUTIOUS
    made[RESULT], made[ANSWER], made[PENDING] = ACCEPTED, answer, pending
    session[TAKEN], session[CAUTIOUS], session[IS_CLOSED], session[ENDED_BY], session[LAST_ANSWER], session[SHOWN_PENDING] = steps, cautious, True, ACCEPTED, answer, _pending_line(session[OBSERVED], shown, keep)
    lines.append(f"{ACCEPTED}: {action}")
    _show_answer(lines, answer, session[SHOWN_PENDING])
    if keep:
        _keep(session[OBSERVED], pending, steps[-1], pending_kind, pending_file, private_file, today)
    return finish()


def _keep(seen, items, action, kind, pending_file, private_file, today):
    """대기 항목을 쌓는다. 가상 인물의 것만 저장소의 파일에 두는 것은 판단 스크립트의 것 그대로다. 관찰이 없으면 커밋되지 않는 자리에 둔다."""
    if not items:
        return
    if seen is None:
        import pending_items

        pending_items.record(items, "", "", action, today or date.today(), private_file or pending_items.PRIVATE_FILE, kind=kind)
        return
    o.keep_pending(seen, {"주간 보고서": items, "행동": [(action, "")]}, pending_file, private_file, today, kind=kind)
