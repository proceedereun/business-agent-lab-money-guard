"""총괄의 판단 부분을 임시 함수로 돌려 보는 스크립트 (순서 3번).

총괄은 "관찰 -> 행동 고르기 -> 실행 -> 다시 관찰"을 되풀이한다.
연구, 검토, 계산은 아직 없으므로 임시 함수가 상태만 바꾼다.
임시 계산 함수는 숫자를 내지 않는다.

돌리는 법:  python3 scripts/orchestrator_stub.py
"""

from copy import deepcopy

# 총괄이 고를 수 있는 행동
DECLINE_TRADE_ADVICE = "매매 권유 거절"
NOT_THIS_TAX = "이 세금 대상이 아니라고 답함"
DETERMINE_TAX_YEAR = "어느 해 세금인지 먼저 정하고 근거를 보임"
HAND_OFF = "세무사 확인 필요로 넘김"
ASK_USER = "사용자에게 되묻기"
APPLY_DEFAULT = "기본값으로 진행"
ANSWER_MARKED = "검증 전 표시를 붙여 답함 (숫자 없음)"
REQUEST_RESEARCH = "연구 에이전트에게 규칙 조사를 맡김"
REQUEST_REVIEW = "검토 에이전트에게 다시 보게 함"
REQUEST_RECHECK = "낡은 규칙을 다시 검증으로 돌림"
REPORT_RULE_FAILED = "규칙이 검증에 떨어져 계산하지 않음"
RUN_CALCULATION = "계산 스크립트 실행"
# 이름이 규칙 문서의 검증 상태를 넘겨 말하지 않게 한다 (사용자가 정함. DECISIONS.md 의 12월 13일 줄).
# 12월 12일까지의 이름은 "검증된 규칙으로 …"였다. 검증 상태가 '일부 검증'이어도 그렇게 나왔다.
ANSWER_COMPUTED = "계산한 값으로 답함 (검증 상태는 답의 첫 줄에 적음)"

# 이 행동을 하면 이번 질문의 처리가 끝난다
FINAL_ACTIONS = {
    DECLINE_TRADE_ADVICE,
    NOT_THIS_TAX,
    DETERMINE_TAX_YEAR,
    HAND_OFF,
    ASK_USER,
    ANSWER_MARKED,
    REPORT_RULE_FAILED,
    ANSWER_COMPUTED,
}

# 규칙의 검증 상태
RULE_NONE = "없음"
RULE_RESEARCHED = "연구만 통과"
RULE_VERIFIED = "검증 통과"
RULE_REJECTED = "검증 탈락"
RULE_STALE = "낡음"


def choose_action(state):
    """지금 상태를 보고 다음 행동 하나와 그 까닭을 고른다.

    「반드시 지킬 것」에 걸리는 일을 먼저 거른 뒤, 모자란 정보, 규칙의 검증 상태, 계산 순으로 본다.
    """
    if state["asks_trade_advice"]:
        return DECLINE_TRADE_ADVICE, "사고팔라는 권유는 하지 않는다"

    if state["not_this_tax"]:
        return NOT_THIS_TAX, f"{state.get('tax_name', '해외주식 양도소득세')}가 아니다: {state['not_this_tax']}"

    if state["settles_in_another_year"]:
        return DETERMINE_TAX_YEAR, "결제일이 다른 해라 이 해의 손익에서 빼고, 어느 해 세금인지 근거와 함께 답한다"

    if state["needs_judgment"]:
        return HAND_OFF, f"계산으로 답이 나오지 않는 일이다: {state['needs_judgment']}"

    without_default = [m for m in state["missing"] if not m["default"]]
    with_default = [m for m in state["missing"] if m["default"]]
    if without_default:
        names = ", ".join(m["name"] for m in without_default)
        return ASK_USER, f"기본값이 없는 정보가 모자라다: {names}"
    if with_default:
        return APPLY_DEFAULT, f"기본값이 있어 되묻지 않는다: {with_default[0]['name']}"

    rule = state["rule_status"]
    if rule == RULE_REJECTED:
        return REPORT_RULE_FAILED, "검증에 떨어진 규칙으로는 숫자를 내지 않는다"
    if rule != RULE_VERIFIED and state["wants_answer_now"]:
        return ANSWER_MARKED, "규칙이 검증 전이라 숫자 없이 표시를 붙여 답하고 검증을 예약한다"
    if rule == RULE_NONE:
        return REQUEST_RESEARCH, "이 세금의 규칙이 아직 없다"
    if rule == RULE_STALE:
        return REQUEST_RECHECK, "규칙의 다시 확인할 날이 지났다"
    if rule == RULE_RESEARCHED:
        return REQUEST_REVIEW, "연구만 통과했고 다른 모델의 검토가 남았다"

    if state["calc_result"] is None:
        # 까닭의 글이 검증 상태를 넘겨 말하지 않게 한다 (사용자가 정함, 2026-12-13). 2026-12-13까지의 글은 "규칙이 검증됐고 정보가 다 있다"였다.
        # 진짜 길에서는 규칙 문서가 '일부 검증'이어도 이 자리에 온다 (orchestrator._rule_status).
        return RUN_CALCULATION, "규칙 문서가 금액을 내도 되는 상태이고 정보가 다 있다"
    return ANSWER_COMPUTED, "스크립트 결과가 있다"


# --- 임시 함수들: 실제 연구, 검토, 계산 대신 상태만 바꾼다 ---


def stub_apply_default(state):
    item = next(m for m in state["missing"] if m["default"])
    state["missing"].remove(item)
    state["pending_for_report"].append(f"기본값 사용 확인: {item['name']} = {item['default']}")


def stub_research(state):
    state["rule_status"] = RULE_RESEARCHED


def stub_recheck(state):
    state["rule_status"] = RULE_RESEARCHED
    state["pending_for_report"].append("낡은 규칙을 다시 검증함")


def stub_review(state):
    if state["review_will_pass"]:
        state["rule_status"] = RULE_VERIFIED
    else:
        state["rule_status"] = RULE_REJECTED
        state["pending_for_report"].append("검증에 떨어진 규칙 판정 필요")


def stub_calculate(state):
    state["calc_result"] = "임시 결과 (숫자 아님)"


def stub_answer_marked(state):
    state["pending_for_report"].append("검증 전 표시로 답한 질문의 규칙 검증 필요")


def stub_hand_off(state):
    state["pending_for_report"].append(f"세무사 확인 필요: {state['needs_judgment']}")


def stub_determine_tax_year(state):
    state["pending_for_report"].append("다른 해 귀속 거래: 그 해 계산 때 다시 본다")


STUBS = {
    APPLY_DEFAULT: stub_apply_default,
    REQUEST_RESEARCH: stub_research,
    REQUEST_RECHECK: stub_recheck,
    REQUEST_REVIEW: stub_review,
    RUN_CALCULATION: stub_calculate,
    ANSWER_MARKED: stub_answer_marked,
    HAND_OFF: stub_hand_off,
    DETERMINE_TAX_YEAR: stub_determine_tax_year,
}


def new_state(**changes):
    """아무 문제 없는 기본 상태에서 바꿀 것만 바꿔 만든다."""
    state = {
        "asks_trade_advice": False,
        "not_this_tax": None,  # 이 세금이 아닌 까닭 (예: "양도가 아니라 배당")
        "settles_in_another_year": False,  # 결제일이 묻는 해와 다른 해인가
        "needs_judgment": None,  # 세무사에게 넘길 까닭 (예: "명의")
        "missing": [],  # [{"name": 이름, "default": 기본값 또는 None}]
        "rule_status": RULE_VERIFIED,
        "review_will_pass": True,  # 임시 검토 함수가 통과시킬지
        "wants_answer_now": False,
        "calc_result": None,
        "pending_for_report": [],  # 주간 보고서에 올릴 판정 대기 항목
    }
    state.update(changes)
    return state


def run(state, max_steps=10):
    """끝나는 행동이 나올 때까지 고르고, 실행하고, 다시 본다."""
    state = deepcopy(state)
    steps = []
    for _ in range(max_steps):
        action, reason = choose_action(state)
        steps.append((action, reason))
        if action in STUBS:
            STUBS[action](state)
        if action in FINAL_ACTIONS:
            return steps, state
    raise RuntimeError("행동이 끝나지 않는다")


SCENARIOS = [
    ("규칙이 검증됐고 정보가 다 있다", new_state()),
    ("규칙이 아직 없다", new_state(rule_status=RULE_NONE)),
    ("규칙이 없는데 검토에서 떨어진다", new_state(rule_status=RULE_NONE, review_will_pass=False)),
    ("규칙이 낡았다", new_state(rule_status=RULE_STALE)),
    ("규칙이 없는데 지금 바로 답을 원한다", new_state(rule_status=RULE_NONE, wants_answer_now=True)),
    (
        "기본값이 있는 정보가 빠졌다",
        new_state(missing=[{"name": "환율 기준", "default": "규칙 문서에 적힌 기준"}]),
    ),
    ("기본값이 없는 정보가 빠졌다", new_state(missing=[{"name": "판 가격", "default": None}])),
    ("명의를 누구로 할지 묻는다", new_state(needs_judgment="명의")),
    ("어느 종목을 팔지 묻는다", new_state(asks_trade_advice=True)),
]

# 계산하지 않는 사례 G~K (docs/requirements.md 의 「양도소득세 사례 구성」).
# 분류와 까닭은 원문을 확인하기 전에 정한 것이다. 순서 5번의 연구·검토에서 원문과 맞춘다.
# 여기서는 "이런 관찰이 들어오면 이 행동을 고른다"만 본다. 관찰을 뽑아내는 일은 총괄 서브에이전트가 한다.
NO_CALC_CASES = {
    "G": ("배우자에게 증여받은 주식을 팖", new_state(needs_judgment="증여받은 주식의 취득가액"), HAND_OFF),
    "H": ("회사 주식 보상(RSU)으로 받은 주식을 팖", new_state(needs_judgment="주식 보상의 취득가액"), HAND_OFF),
    "I": ("국내 상장 미국 지수 ETF를 팖", new_state(not_this_tax="국내 상장 ETF"), NOT_THIS_TAX),
    "J": ("미국 주식 배당금을 받음", new_state(not_this_tax="양도가 아니라 배당"), NOT_THIS_TAX),
    "K": ("12월 말에 팔고 결제는 다음 해 1월", new_state(settles_in_another_year=True), DETERMINE_TAX_YEAR),
}

SCENARIOS += [(f"사례 {case}: {title}", state) for case, (title, state, _) in NO_CALC_CASES.items()]


def main():
    print("총괄 판단 임시 실행 — 입력을 바꾸면 고르는 행동이 달라지는지 본다\n")
    for title, state in SCENARIOS:
        steps, final = run(state)
        print(f"[입력] {title}")
        for number, (action, reason) in enumerate(steps, start=1):
            print(f"  {number}. {action}  <- {reason}")
        if final["pending_for_report"]:
            print(f"  주간 보고서 대기 항목: {'; '.join(final['pending_for_report'])}")
        print()


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    main()
