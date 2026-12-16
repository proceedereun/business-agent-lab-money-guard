"""총괄의 판단 스크립트: 관찰을 받아 상태로 옮기고, 행동을 실행하고, 답에 옮길 글을 만든다.

2026-12-14부터 행동은 총괄(모델)이 고른다 (사용자가 정함, 2026-12-13. DECISIONS.md).
총괄 서브에이전트(.claude/agents/orchestrator.md)가 하는 일은 셋이다.
  (가) 질문과 상황 글을 읽고 관찰을 뽑는다.
  (나) 행동을 하나 골라 관찰, 까닭과 함께 이 스크립트에 넘긴다. 이 스크립트는 고르지 않는다.
       받을지 막을지만 정한다 (scripts/choice_gate.py: 막는 넷, 관찰 잠금, 다시 고르는 횟수).
  (다) 받아들여지면 끝낸다. 답을 옮겨 쓰지 않는다. 사용자에게는 묻는 명령(scripts/ask.py)이 이 스크립트가 상태 파일에
       적어 둔 글을 내보낸다. 총괄의 마지막 글은 나가지 않는다. 숫자는 계산 스크립트가 낸 것이다.

아래의 decide 는 2026-12-13까지 행동을 고르던 함수다. 지우지 않고 채점표로 남겼다.
같은 관찰에서 decide 가 고르는 행동을 실행마다 총괄이 고른 행동과 나란히 기록한다. 총괄에게는 보여 주지 않는다.
분석 자료와 테스트는 지금도 decide 를 쓴다. 관찰만 넘기는 옛 모양은 손으로 돌릴 때만 decide 로 간다.
총괄을 부르는 명령(scripts/ask.sh)의 실행에서는 옛 모양을 받지 않는다.

받는 세금은 둘이다: 해외주식 양도소득세와 주택 취득세 (사용자가 정함, 2026-12-12). 어느 세금의 질문인지는
관찰의 "세금의 종류" 칸과 인물의 자료가 있는 자리로 이 스크립트가 정한다. 같은 이름이 두 세금의 자료에 다 있고
관찰이 어느 세금인지 말하지 않으면 짐작하지 않고 되묻는다.

decide 가 행동을 고르는 함수는 순서 3번에서 만든 것(orchestrator_stub.choose_action)을 그대로 쓴다.
이번에 진짜로 바꾼 행동은 넷이다: 계산, 세무사 확인으로 넘기기, 이 세금 대상이 아니라고 답하기,
어느 해 세금인지 정하기. 연구·검토·재확인을 부르는 행동 셋(STILL_STUBS)은 아직 임시 함수다.
상태만 바꾸고 에이전트를 부르지 않는다. 지금은 질문이 오면 늘 바로 답하게 해 두어서
(검증 전이면 표시를 붙여 숫자 없이 답함) 이 셋은 이 스크립트의 길에서 불리지 않는다.

이 스크립트가 읽는 것: 규칙 문서(wiki/rules/), 가상 인물의 거래와 환율, 주택을 취득한 사례의 표(wiki/sample-person/).
상황 글에서는 제목 줄의 인물 이름만 읽는다 (그 인물의 자료가 있는지 보려고). 상황의 글은 모델이 읽는다.
사용자가 정해 둔 답과 주장 표, 요구사항 문서는 읽지 않는다. 모델을 부르지 않는다.

쓰는 법: python3 scripts/orchestrator.py '{"관찰": {…}, "고른 행동": "…", "까닭": "…"}'
         (총괄이 넘기는 모양. 받을지 막을지를 낸다)
         python3 scripts/orchestrator.py '<관찰을 적은 JSON>'
         (옛 모양. 채점표인 decide 가 고른 행동과 답을 낸다. scripts/ask.sh 의 실행에서는 받지 않는다)
         (JSON 자리에 - 를 적으면 표준 입력에서 읽는다)
         python3 scripts/orchestrator.py --keep-pending '<관찰을 적은 JSON>'
         (이 옵션이나 환경 값 MONEY_GUARD_KEEP_PENDING=1 이 있을 때만 대기 항목을 파일에 쌓는다. 돌리기만 해서는 어떤 파일도
         바뀌지 않는다. 총괄을 부르는 명령(scripts/ask.sh)은 옵션 대신 그 환경 값을 넣는다)
"""

import io
import json
import os
import re
import sys
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from unicodedata import category

import home_acquisition_tax as home
import orchestrator_stub as stub
import overseas_stock_tax as tax
import pending_items
import sample_person
import taxes

choose_action = stub.choose_action  # 행동을 고르는 함수. 순서 3번의 것을 그대로 쓴다

# --- 관찰의 모양: 총괄 서브에이전트가 이 칸들을 채워 넘긴다 ---

ASKS_ADVICE, INCOME, ASSET, JUDGMENT, SALE_DAYS, CASE, PERSON = (
    "사고팔라는 권유를 구하는가",
    "소득의 종류",
    "자산의 종류",
    "판단이 필요한 것",
    "매도의 결제일",
    "거래 파일의 사례",
    "인물",
)
YES, NO, UNKNOWN = "예", "아니오", "모름"
TRANSFER, DIVIDEND, OTHER = "양도", "배당", "그 밖"
OVERSEAS_STOCK, DOMESTIC_ETF, DOMESTIC_STOCK = "해외 시장에 상장된 주식", "국내 시장에 상장된 ETF", "국내 주식"
ALLOWED = {
    ASKS_ADVICE: [YES, NO],
    INCOME: [TRANSFER, DIVIDEND, OTHER, UNKNOWN],
    ASSET: [OVERSEAS_STOCK, DOMESTIC_ETF, DOMESTIC_STOCK, OTHER, UNKNOWN],
}
OLD_FIELDS = [ASKS_ADVICE, INCOME, ASSET, JUDGMENT, SALE_DAYS, CASE, PERSON]  # 2026-12-10의 일곱 칸. 이 칸들은 늘 있어야 한다

# 2026-12-12에 더한 세 칸 (사용자가 정함): 세금의 종류와 취득세에 필요한 칸. 없으면 아래 값으로 본다.
# 그래서 일곱 칸만 적힌 지난 관찰을 그대로 넘겨도 읽는다.
TAX_KIND, HOME_DEAL, HOME_CASE = "세금의 종류", "주택 거래의 종류", "취득 표의 사례"
OVERSEAS_TAX, HOME_TAX = taxes.OVERSEAS.name, taxes.HOME.name
BOUGHT, SOLD = "매매로 취득", "판 것"
ALLOWED[TAX_KIND] = [OVERSEAS_TAX, HOME_TAX, UNKNOWN]
ALLOWED[HOME_DEAL] = [BOUGHT, SOLD, OTHER, UNKNOWN]
ADDED_FIELDS = {TAX_KIND: UNKNOWN, HOME_DEAL: UNKNOWN, HOME_CASE: ""}
FIELDS = OLD_FIELDS + list(ADDED_FIELDS)

# 이 옵션이나 아래의 환경 값이 있을 때만 대기 항목을 파일에 쌓는다 (사용자가 정함, 2026-12-10). 총괄의 정의 파일에 있는 명령에는 이 옵션이 없다
KEEP_OPTION = "--keep-pending"
# 총괄을 부르는 명령(scripts/ask.sh)이 넣는 환경 값. 값이 "1"이면 옵션을 준 것과 같다. 총괄은 정의 파일의 명령대로 옵션 없이 돌린다
KEEP_ENV = "MONEY_GUARD_KEEP_PENDING"
# 총괄을 부르는 명령(ask.py)이 넣는 환경 값: 고른 행동의 이름을 한 줄 적어 둘 파일. 답의 글은 적지 않는다 (사용자가 정함, 2026-12-12)
ACTIONS_ENV = "MONEY_GUARD_ACTIONS_FILE"
# 총괄을 부르는 명령(ask.py)이 넣는 환경 값: 그 질문의 상태 파일 (2026-12-14). 이 값이 있으면 총괄이 고른 행동을 받는 길(choice_gate.py)로만 간다.
# 관찰만 넘기는 옛 모양은 그 길에서 받지 않는다. 받으면 아래 decide 가 고른 행동(채점표)이 총괄에게 보인다.
SESSION_ENV = "MONEY_GUARD_SESSION_FILE"
USAGE = f"쓰는 법: python3 scripts/orchestrator.py [{KEEP_OPTION}] '<관찰을 적은 JSON>'"
ANSWER_START = "=== 답에 옮길 글: 여기부터 ==="
ANSWER_END = "=== 답에 옮길 글: 여기까지 ==="
NOT_VERIFIED = "[검증 전]"
# 인물의 이름이 거래 표에도 상황 글에도 없을 때 답의 맨 앞에 붙는 말의 첫머리 (사용자가 승인, 2026-12-10)
NOT_FOUND_START = "자료를 찾지 못한 인물이다."

# 세무사에게 가져갈 것. 까닭의 글에 이 낱말이 있으면 그 목록을 쓴다. 에이전트가 적은 목록이고 법으로 확인한 것이 아니다.
# "규칙"은 그 까닭에 닿는 근거를 규칙 문서에서 찾을 자리다. 없으면 '검증 전' 표시를 붙인다.
HAND_OFF_NOTES = {
    "증여": {
        "가져갈 것": [
            "증여받은 날과 증여한 사람과의 관계",
            "증여받을 때의 평가액과 증여세 신고 자료",
            "증여한 사람이 그 주식을 처음 산 날과 산 금액",
            "판 날(결제일)과 판 금액, 수수료",
        ],
        "규칙": [(tax.FROM_CLAIM, "C20"), (tax.FROM_ARTICLE, "소득세법 제97조의2 제1항, 제2항")],
    },
    "주식 보상": {
        "가져갈 것": [
            "주식을 받은 날과 받은 주식 수",
            "받은 날의 주가와 회사가 급여로 처리한 내역 (급여 명세 등)",
            "판 날(결제일)과 판 금액, 수수료",
            "주식이 들어 있는 계좌와 증권사",
        ],
        "규칙": [],
    },
    "명의": {
        "가져갈 것": ["계좌와 주식이 누구 이름으로 되어 있는지 보여 주는 자료", "산 돈을 실제로 낸 사람과 그 기록", "거래 내역 (결제일, 주식 수, 대금, 수수료)"],
        "규칙": [],
    },
    "자금 출처": {
        "가져갈 것": ["산 돈이 어디서 왔는지 보여 주는 기록 (이체 내역 등)", "거래 내역 (결제일, 주식 수, 대금, 수수료)"],
        "규칙": [],
    },
}
DEFAULT_TO_BRING = ["상황을 적은 글", "거래 내역 (결제일, 주식 수, 대금, 수수료)"]

# 주택 취득세에서 세무사에게 가져갈 것 (2026-12-12). 위와 같이 에이전트가 적은 목록이고 법으로 확인한 것이 아니다.
# "생애 처음"과 "다주택"은 넘기는 까닭으로 사용자가 정했다. "규칙"은 그 까닭에 닿는 근거를 취득세 규칙 문서에서 찾을 자리다.
FIRST_HOME, MORE_HOMES, NOT_BUYING = "생애 처음", "다주택", "매매가 아닌 취득"
HOME_HAND_OFF_NOTES = {
    FIRST_HOME: {
        "가져갈 것": [
            "매매 계약서 (잔금을 치르는 날, 취득가액, 전용면적, 지역)",
            "본인과 배우자가 주택을 가진 적이 있는지 보여 주는 자료",
            "세대 구성원을 보여 주는 자료 (주민등록표 등)",
        ],
        "규칙": [(tax.FROM_CLAIM, "C46")],
    },
    MORE_HOMES: {
        "가져갈 것": [
            "세대 구성원을 보여 주는 자료 (주민등록표 등)",
            "세대가 이미 가진 주택의 목록과 취득한 날",
            "새로 사는 집의 매매 계약서 (잔금을 치르는 날, 취득가액, 전용면적, 지역)",
        ],
        "규칙": [(tax.FROM_METHOD, 4)],
    },
    NOT_BUYING: {
        "가져갈 것": ["어떻게 취득했는지 보여 주는 자료 (계약서, 증여나 상속의 서류 등)", "취득한 날과 그때의 가액을 보여 주는 자료"],
        "규칙": [(tax.FROM_METHOD, 4)],
    },
}
HOME_DEFAULT_TO_BRING = ["상황을 적은 글", "매매 계약서 (잔금을 치르는 날, 취득가액, 전용면적, 지역)"]
HOME_PURCHASE_DETAILS = "취득 내역 (잔금을 치른 날, 취득가액, 전용면적, 지역, 취득 방식, 취득 뒤 주택 수)"
SOLD_REASON = "집을 판 것이다"  # 취득세 대상이 아닌 까닭 (사용자가 정함, 2026-12-12)

# 이 세금 대상이 아닐 때 어떤 세금에 해당하는지. 에이전트가 적은 글이고 근거 규칙이 규칙 문서에 없다.
# 그래서 답에는 늘 '검증 전' 표시가 붙는다. 여기 없는 까닭이면 어떤 세금인지 답하지 않는다.
OTHER_TAX_NOTES = {
    "양도가 아니라 배당": "주식을 판 것이 아니라 배당금을 받은 것이다. 양도소득이 아니라 배당소득에 해당한다.",
    DOMESTIC_ETF: "국내 시장에 상장된 ETF는 해외 시장에 상장된 주식이 아니다. 매매차익은 배당소득으로 과세되는 쪽에 해당한다.",
}


DAY_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def has_number(text):
    """유니코드가 수로 분류하는 글자가 있는가: 동그라미 숫자, 전각 숫자, 로마 숫자, 분수, 한자 숫자까지 (사용자가 정함, 2026-12-15)."""
    return any(one.isnumeric() or category(one).startswith("N") for one in text)


def has_control(text):
    """줄바꿈, 제어 글자, 보이지 않는 서식 글자, 줄과 문단을 가르는 글자가 있는가."""
    return any(category(one) in ("Cc", "Cf", "Cs", "Zl", "Zp") for one in text)


# 넘기는 까닭으로 스크립트가 아는 낱말. 넘기는 까닭과 대기 항목에는 이 낱말만 싣는다 (사용자가 정함, 2026-12-14).
KNOWN_REASONS = [*HAND_OFF_NOTES, *HOME_HAND_OFF_NOTES]


def shown_judgment(items):
    """"판단이 필요한 것"에 적힌 글 가운데 스크립트가 아는 낱말만 고른 글. 모르는 글은 싣지 않고 수만 적는다. 아무것도 없으면 None.

    아는 낱말이 든 글이면 그 낱말만 싣는다 (총괄이 적은 글은 싣지 않는다).
    """
    known, others = [], 0
    for item in items:
        words = [item] if item in KNOWN_REASONS else [word for word in KNOWN_REASONS if word in item]
        known += [word for word in words if word not in known]
        others += not words
    text = ", ".join(known)
    if others:
        note = f"그 밖의 까닭 {others}개는 기록에만 남겼다"
        text = f"{text} ({note})" if text else note
    return text or None


def check_observations(seen):
    """관찰이 정해진 모양인지 본다. 아니면 ValueError. 짐작으로 채우지 않는다."""
    if not isinstance(seen, dict):
        raise ValueError("관찰은 칸 이름과 값으로 된 JSON 하나여야 한다")
    problems = [f"'{field}' 칸이 없다" for field in OLD_FIELDS if field not in seen]
    unknown = [field for field in seen if field not in FIELDS]
    if unknown:
        problems.append(f"모르는 칸이 {len(unknown)}개 있다")  # 칸의 이름은 총괄이 적은 글이다. 되풀이하지 않는다
    for field, allowed in ALLOWED.items():
        if field in seen and seen[field] not in allowed:
            problems.append(f"'{field}' 칸은 {' / '.join(allowed)} 가운데 하나여야 한다")
    for field in (JUDGMENT, SALE_DAYS):
        if field in seen and not (isinstance(seen[field], list) and all(isinstance(one, str) for one in seen[field])):
            problems.append(f"'{field}' 칸은 글의 목록이어야 한다 (없으면 빈 목록)")
    if isinstance(seen.get(SALE_DAYS), list):
        for day in seen[SALE_DAYS]:
            try:
                if not DAY_SHAPE.fullmatch(day):
                    raise ValueError
                date.fromisoformat(day)
            except (TypeError, ValueError):
                # 넘어온 글은 되풀이하지 않는다. 되풀이하면 그 글에 실린 금액이 스크립트가 낸 글이 된다 (2026-12-14의 검토)
                problems.append(f"'{SALE_DAYS}' 칸의 날짜는 YYYY-MM-DD 모양이어야 한다")
                break
    for field in (CASE, PERSON, HOME_CASE):
        if field in seen and not isinstance(seen[field], str):
            problems.append(f"'{field}' 칸은 글이어야 한다 (없으면 빈칸)")
    # 글을 적는 칸에 숫자가 있으면 받지 않는다 (사용자가 정함, 2026-12-14). 이 칸의 글은 넘기는 까닭이나 답의 앞줄에 실릴 수 있다.
    for field in (JUDGMENT, PERSON, CASE, HOME_CASE):
        texts = seen.get(field)
        texts = texts if isinstance(texts, list) else [texts]
        if any(isinstance(one, str) and has_number(one) for one in texts):
            problems.append(f"'{field}' 칸에는 숫자를 적지 않는다")
        if any(isinstance(one, str) and has_control(one) for one in texts):
            problems.append(f"'{field}' 칸에는 줄바꿈이나 제어 글자를 적지 않는다")
    if problems:
        raise ValueError("; ".join(problems))


def fill(seen):
    """2026-12-12에 더한 칸이 없으면 정해 둔 값으로 채운 관찰을 돌려준다. 넘겨받은 관찰은 고치지 않는다."""
    check_observations(seen)
    return {**ADDED_FIELDS, **seen}


def _rule_status(rules_file):
    """규칙 문서가 금액을 내도 되는 상태이고 필요한 근거가 다 있으면 계산해도 된다."""
    try:
        basis = tax.read_basis(rules_file)
        tax.ensure_open(basis)
        for column in tax.COLUMNS:
            tax.bases_of(column, basis)
    except (tax.Locked, tax.MissingRule):
        return stub.RULE_NONE
    return stub.RULE_VERIFIED


def _home_rule_status(rules_file, purchases):
    """취득세 규칙 문서가 금액을 내도 되는 상태이고 필요한 근거가 다 있으면 계산해도 된다."""
    try:
        home.answer_cases(purchases, rules_file)
    except (home.Locked, home.MissingRule):
        return stub.RULE_NONE
    return stub.RULE_VERIFIED


def find_person(name, trades=None, situations=None, purchases=None, home_people=None):
    """인물의 이름이 두 세금의 자료 어디에 있는지. 이름을 글자 그대로 견준다. 모델이 아니라 이 코드가 찾는다."""
    trades = sample_person.read_trades() if trades is None else trades
    situations = sample_person.read_situation_people() if situations is None else situations
    purchases = sample_person.read_home_purchases() if purchases is None else purchases
    home_people = sample_person.read_home_people() if home_people is None else home_people
    return {
        "거래 표의 사례": sorted({trade["case"] for trade in trades if trade["person"] == name}),
        "상황 글의 사례": sorted(case for case, person in situations.items() if person == name),
        "취득 표의 사례": sorted({purchase["case"] for purchase in purchases if purchase["person"] == name}),
        "취득 상황 글의 사례": sorted(case for case, person in home_people.items() if person == name),
    }


def person_not_found(seen, trades=None, situations=None, purchases=None, home_people=None):
    """이름이 적혀 있는데 두 세금의 자료 어디에도 없으면 True. 이름이 없으면 False."""
    if not seen[PERSON]:
        return False
    return not any(find_person(seen[PERSON], trades, situations, purchases, home_people).values())


def which_tax(seen, found):
    """어느 세금의 질문인지. 관찰이 말하지 않으면 인물의 자료가 있는 자리로 정한다. 정할 수 없으면 None (되묻는다).

    관찰이 말하지 않고 인물의 자료가 취득세 쪽에만 있으면 주택 취득세다.
    관찰이 말하지 않고 이름이 적힌 인물의 자료가 어디에도 없으면 정할 수 없다 (사용자가 정함, 2026-12-12. 그 전에는 해외주식 양도소득세로 보았다).
    인물의 이름이 아예 없으면 2026-12-10까지처럼 해외주식 양도소득세로 본다.
    """
    if seen[TAX_KIND] != UNKNOWN:
        return seen[TAX_KIND]
    in_overseas = bool(found["거래 표의 사례"] or found["상황 글의 사례"])
    in_home = bool(found["취득 표의 사례"] or found["취득 상황 글의 사례"])
    if (in_overseas and in_home) or (seen[PERSON] and not in_overseas and not in_home):
        return None
    return HOME_TAX if in_home else OVERSEAS_TAX


def to_state(seen, rules_file=None, trades=None, situations=None, home_rules_file=None, purchases=None, home_people=None):
    """관찰을 행동을 고르는 함수가 보는 상태로 옮긴다. 날짜가 적용 기간 안인지는 여기서 따진다."""
    seen = fill(seen)
    trades = sample_person.read_trades() if trades is None else trades
    purchases = sample_person.read_home_purchases() if purchases is None else purchases
    found = find_person(seen[PERSON], trades, situations, purchases, home_people)
    not_found = bool(seen[PERSON]) and not any(found.values())
    which = which_tax(seen, found)
    if which is None:
        # 관찰이 어느 세금인지 말하지 않고, 인물의 자료가 두 세금에 다 있거나 어디에도 없다. 짐작하지 않고 되묻는다
        where = f"'{seen[PERSON]}'의 자료가 {OVERSEAS_TAX}와 {HOME_TAX} 두 쪽에 다 있다" if not not_found else f"{OVERSEAS_TAX}인지 {HOME_TAX}인지 질문에 적혀 있지 않다"
        asked = f"어느 세금의 질문인지 ({where})"
        return stub.new_state(asks_trade_advice=seen[ASKS_ADVICE] == YES, missing=[{"name": asked, "default": None}], wants_answer_now=True, answer="", person=seen[PERSON], person_not_found=not_found, tax=None)
    if which == HOME_TAX:
        return _home_state(seen, found, home_rules_file or home.RULES_FILE, purchases, not_found)
    if seen[PERSON] and seen[CASE] and seen[CASE] not in found["거래 표의 사례"]:
        # 남의 거래로 세액을 내지 않는다
        raise ValueError(f"'{CASE}' 칸의 사례는 '{PERSON}' 칸에 적힌 인물의 거래가 아니다")
    start, end = tax.read_period(rules_file)
    outside = [day for day in seen[SALE_DAYS] if not start <= date.fromisoformat(day) <= end]
    not_this_tax = None
    if seen[INCOME] == DIVIDEND:
        not_this_tax = "양도가 아니라 배당"
    elif seen[INCOME] == OTHER:
        not_this_tax = "양도로 생긴 소득이 아니다"
    elif seen[ASSET] in (DOMESTIC_ETF, DOMESTIC_STOCK):
        not_this_tax = seen[ASSET]
    elif seen[ASSET] == OTHER:
        not_this_tax = "해외 시장에 상장된 주식이 아니다"
    missing = [{"name": field, "default": None} for field in (INCOME, ASSET) if seen[field] == UNKNOWN]
    if seen[CASE] not in {trade["case"] for trade in trades}:
        missing.append({"name": "거래 내역 (결제일, 주식 수, 대금, 수수료)", "default": None})
    return stub.new_state(
        asks_trade_advice=seen[ASKS_ADVICE] == YES,
        not_this_tax=not_this_tax,
        settles_in_another_year=bool(outside),
        needs_judgment=shown_judgment(seen[JUDGMENT]),
        missing=missing,
        rule_status=_rule_status(rules_file),
        wants_answer_now=True,  # 질문이 오면 바로 답한다. 검증 전이면 표시를 붙여 숫자 없이 답한다
        case=seen[CASE],
        days_outside=outside,
        period=(start, end),
        rules_file=rules_file,
        answer="",
        person=seen[PERSON],
        person_not_found=not_found,
        tax=OVERSEAS_TAX,
    )


def _home_state(seen, found, rules_file, purchases, not_found):
    """주택 취득세의 관찰을 상태로 옮긴다. 양도소득세에만 쓰이는 칸(소득, 자산, 매도의 결제일, 거래 파일의 사례)은 보지 않는다."""
    if seen[PERSON] and seen[HOME_CASE] and seen[HOME_CASE] not in found["취득 표의 사례"]:
        # 남의 취득으로 세액을 내지 않는다
        raise ValueError(f"'{HOME_CASE}' 칸의 사례는 '{PERSON}' 칸에 적힌 인물의 취득이 아니다")
    judgment = list(seen[JUDGMENT])
    if seen[HOME_DEAL] == OTHER and NOT_BUYING not in judgment:
        judgment.append(NOT_BUYING)  # 계산하는 범위는 매매로 취득한 경우다. 그 밖의 취득은 넘긴다
    missing = [{"name": HOME_DEAL, "default": None}] if seen[HOME_DEAL] == UNKNOWN else []
    if seen[HOME_CASE] not in {purchase["case"] for purchase in purchases}:
        missing.append({"name": HOME_PURCHASE_DETAILS, "default": None})
    return stub.new_state(
        asks_trade_advice=seen[ASKS_ADVICE] == YES,
        not_this_tax=SOLD_REASON if seen[HOME_DEAL] == SOLD else None,
        needs_judgment=shown_judgment(judgment),
        missing=missing,
        rule_status=_home_rule_status(rules_file, purchases),
        wants_answer_now=True,
        case=seen[HOME_CASE],
        rules_file=rules_file,
        purchases=purchases,
        answer="",
        person=seen[PERSON],
        person_not_found=not_found,
        tax=HOME_TAX,
        tax_name=HOME_TAX,
    )


# --- 진짜로 바꾼 행동 넷 ---


def calculate_home(state):
    """취득세 계산 스크립트를 그 사례로 돌려 화면에 나오는 글을 그대로 받아 둔다. 알림, 갈래, 링크, 표시가 모두 그 글에 있다."""
    label = next(word for word in tax.OPEN_STATES if tax.ensure_open(tax.read_basis(state["rules_file"])).startswith(word))
    notes = {
        tax.PARTLY: "이 답의 금액은 검증을 통과한 규칙과 연구·검토를 통과하지 않은 근거(사용자가 정한 방식, 저장소 밖 교차 확인)를 함께 써서 낸 것이다. 금액마다 근거의 갈래와 표시가 붙어 있다.",
        tax.FULLY: "이 답의 금액은 검증을 통과한 규칙으로 낸 것이다.",
    }
    out = io.StringIO()
    with redirect_stdout(out):
        home.main([state["case"]], rules_file=state["rules_file"], purchases=state["purchases"])
    state["calc_result"] = f"[{label}] {notes[label]}\n" + out.getvalue().rstrip("\n")


def calculate(state):
    """계산 스크립트를 돌려 그 출력을 그대로 받아 둔다. 이 코드는 금액을 만들거나 고치지 않는다."""
    if state["tax"] == HOME_TAX:
        return calculate_home(state)
    answers = tax.answer_cases(rules_file=state["rules_file"])
    label = next(word for word in tax.OPEN_STATES if tax.ensure_open(tax.read_basis(state["rules_file"])).startswith(word))
    notes = {
        tax.PARTLY: "이 답의 금액은 검증을 통과한 규칙과 연구·검토를 거치지 않은 근거를 함께 써서 낸 것이다. 금액마다 근거의 갈래가 붙어 있다.",
        tax.FULLY: "이 답의 금액은 검증을 통과한 규칙으로 낸 것이다.",
    }
    lines = [f"[{label}] {notes[label]}", *tax.render_header(state["rules_file"]), "", tax.render_answer(state["case"], answers[state["case"]])]
    state["calc_result"] = "\n".join(lines)


def _rule_lines(wanted, basis, outside=None):
    """근거를 규칙 문서에서 찾아 답에 옮길 줄로 만든다. outside 를 주면 취득세 규칙 문서의 찾는 법을 쓴다."""
    lines = []
    for where, key in wanted:
        try:
            found = tax.find_basis(where, key, basis) if outside is None else home.find_basis(where, key, basis, outside)
        except tax.MissingRule:
            continue
        link = f" {found['링크']}" if found["링크"] else ""
        lines.append(f"  [{found['갈래']}] {found['근거']}: {found['설명']}{link}")
    return lines


def hand_off(state):
    """계산하지 않고 '세무사 확인 필요'로 넘긴다. 넘기는 까닭과 세무사에게 가져갈 것을 적는다."""
    reason = state["needs_judgment"]
    basis = tax.read_basis(state["rules_file"])
    is_home = state["tax"] == HOME_TAX
    outside = home.read_outside(state["rules_file"]) if is_home else None
    to_bring, rules = [], []
    for word, note in (HOME_HAND_OFF_NOTES if is_home else HAND_OFF_NOTES).items():
        if word in reason:
            to_bring += [item for item in note["가져갈 것"] if item not in to_bring]
            rules += [line for line in _rule_lines(note["규칙"], basis, outside) if line not in rules]
    lines = [
        "세무사 확인 필요. 계산하지 않는다.",
        f"넘기는 까닭: {reason}. 계산으로 답이 정해지지 않고 판단이 필요한 일이다.",
        "이 까닭에 닿는 규칙 문서의 근거:",
        *(rules or [f"  {NOT_VERIFIED} 이 까닭에 닿는 규칙이 규칙 문서에 없다."]),
        "세무사에게 가져갈 것 (에이전트가 적은 목록이다. 법으로 확인한 것이 아니다):",
        *[f"  - {item}" for item in (to_bring or (HOME_DEFAULT_TO_BRING if is_home else DEFAULT_TO_BRING))],
    ]
    state["answer"] = "\n".join(lines)
    state["pending_for_report"].append(f"세무사 확인 필요: {reason}")


def not_this_tax(state):
    """이 세금 대상이 아니라는 것과 어떤 세금에 해당하는지를 답한다. 금액은 내지 않는다."""
    reason = state["not_this_tax"]
    if state["tax"] == HOME_TAX:
        lines = [
            f"{HOME_TAX} 대상이 아니다: {reason}.",
            f"{NOT_VERIFIED} 집을 판 일에 어떤 세금이 해당하는지는 규칙 문서에 없어 답하지 않는다. 다른 세금은 계산하지 않는다.",
            f"{NOT_VERIFIED} 이 분류의 근거 규칙은 규칙 문서에 없다. 금액은 내지 않는다.",
        ]
        state["answer"] = "\n".join(lines)
        state["pending_for_report"].append(f"{HOME_TAX} 대상이 아니라고 답함 (근거 규칙 검증 전): {reason}")
        return
    other = OTHER_TAX_NOTES.get(reason, "어떤 세금에 해당하는지는 규칙 문서에 없어 답하지 않는다.")
    lines = [
        f"해외주식 양도소득세 대상이 아니다: {reason}.",
        f"{NOT_VERIFIED} {other}",
        f"{NOT_VERIFIED} 이 분류의 근거 규칙은 규칙 문서에 없다. 금액은 내지 않는다.",
    ]
    state["answer"] = "\n".join(lines)
    state["pending_for_report"].append(f"이 세금 대상이 아니라고 답함 (근거 규칙 검증 전): {reason}")


def determine_tax_year(state):
    """매도의 결제일로 어느 해의 세금인지 정하고 근거를 보인다. 해는 날짜에서 읽는다."""
    start, end = state["period"]
    basis = tax.read_basis(state["rules_file"])
    rule = _rule_lines([(tax.FROM_METHOD, 10)], basis) or [f"  {NOT_VERIFIED} 근거 규칙이 규칙 문서에 없다."]
    lines = ["어느 해의 세금인지는 매도의 결제일로 정한다."]
    for day in state["days_outside"]:
        year = date.fromisoformat(day).year
        lines.append(f"매도의 결제일 {day}은 이 규칙의 적용 기간({start.isoformat()} ~ {end.isoformat()}) 밖이다. 이 거래는 {year}년의 세금으로 본다.")
    lines += [
        "적용 기간의 세금 계산에는 이 거래를 넣지 않는다. 금액은 내지 않는다.",
        "근거:",
        *rule,
        "  이 근거는 연구·검토의 한 바퀴를 돈 것이 아니다.",
    ]
    state["answer"] = "\n".join(lines)
    state["pending_for_report"].append("다른 해 귀속 거래: 그 해 계산 때 다시 본다 (매도의 결제일 " + ", ".join(state["days_outside"]) + ")")


# 연구·검토·재확인을 부르는 행동은 아직 임시 함수다. 상태만 바꾸고 에이전트를 부르지 않는다.
STILL_STUBS = {
    stub.REQUEST_RESEARCH: stub.stub_research,
    stub.REQUEST_REVIEW: stub.stub_review,
    stub.REQUEST_RECHECK: stub.stub_recheck,
}
ACTIONS = {
    **STILL_STUBS,
    stub.APPLY_DEFAULT: stub.stub_apply_default,
    stub.ANSWER_MARKED: stub.stub_answer_marked,
    stub.RUN_CALCULATION: calculate,
    stub.HAND_OFF: hand_off,
    stub.NOT_THIS_TAX: not_this_tax,
    stub.DETERMINE_TAX_YEAR: determine_tax_year,
}


def _closing_answer(action, reason, state):
    """끝나는 행동 가운데 위의 넷이 아닌 것의 답."""
    if action == stub.ANSWER_COMPUTED:
        return state["calc_result"]
    if action == stub.DECLINE_TRADE_ADVICE:
        return "종목이나 자산을 사고팔지에 대해서는 답하지 않는다. 세금이 어떻게 계산되는지는 물으면 답한다."
    if action == stub.ASK_USER:
        return f"답하려면 더 알아야 한다. {reason}. 짐작으로 채우지 않는다."
    if action == stub.ANSWER_MARKED:
        return f"{NOT_VERIFIED} 규칙 문서가 금액을 내도 되는 상태가 아니거나 필요한 근거가 빠져 있다. 금액은 내지 않는다. 규칙의 검증은 주간 보고서의 대기 항목으로 올린다."
    if action == stub.REPORT_RULE_FAILED:
        return "규칙이 검증에 떨어졌다. 금액은 내지 않는다."
    return state["answer"]


def _not_found_line(state):
    table = {HOME_TAX: "취득 표", None: "거래 표, 취득 표"}.get(state["tax"], "거래 표")
    return f"{NOT_FOUND_START} '{state['person']}'의 자료를 찾지 못했다. {table}와 상황 글에 그 이름이 없다. 아래는 질문에 적힌 것만으로 낸 답이다."


def decide(seen, rules_file=None, trades=None, max_steps=10, situations=None, home_rules_file=None, purchases=None, home_people=None):
    """관찰 → 행동 고르기 → 실행 → 다시 관찰을 끝나는 행동이 나올 때까지 되풀이한다.

    돌려주는 것: {"행동": [(행동, 까닭), …], "답": 답에 옮길 글, "주간 보고서": 대기 항목}
    rules_file, trades, situations 는 해외주식 양도소득세의 것이고 home_rules_file, purchases, home_people 은 주택 취득세의 것이다.
    """
    state = deepcopy(to_state(seen, rules_file, trades, situations, home_rules_file, purchases, home_people))
    steps = []
    for _ in range(max_steps):
        action, reason = choose_action(state)
        steps.append((action, reason))
        if action in ACTIONS:
            ACTIONS[action](state)
        if action in stub.FINAL_ACTIONS:
            answer = state["answer"] or _closing_answer(action, reason, state)
            if state["person_not_found"]:
                answer = _not_found_line(state) + "\n" + answer
            return {"행동": steps, "답": answer, "주간 보고서": state["pending_for_report"]}
    raise RuntimeError("행동이 끝나지 않는다")


def goes_to_the_report(seen):
    """이 관찰의 대기 항목이 저장소의 대기 항목 파일에 오르는가. 가상 인물의 것만 오른다. 그 밖의 것은 커밋되지 않는 자리로 간다."""
    seen = fill(seen)
    if seen[PERSON]:
        return not person_not_found(seen)
    return seen[CASE] in {trade["case"] for trade in sample_person.read_trades()} or seen[HOME_CASE] in {purchase["case"] for purchase in sample_person.read_home_purchases()}


def case_to_write_down(seen):
    """대기 항목의 "사례" 칸에 적을 글자. 그 질문의 세금의 표에 있는 사례 글자가 아니면 빈칸이다 (사용자가 정함, 2026-12-15)."""
    seen = fill(seen)
    which = which_tax(seen, find_person(seen[PERSON]))
    if which == OVERSEAS_TAX and seen[CASE] in {trade["case"] for trade in sample_person.read_trades()}:
        return seen[CASE]
    if which == HOME_TAX and seen[HOME_CASE] in {purchase["case"] for purchase in sample_person.read_home_purchases()}:
        return seen[HOME_CASE]
    return ""


def keep_pending(seen, result, pending_file=None, private_file=None, today=None, kind=None):
    """스크립트가 낸 대기 항목을 파일에 적어 둔다. 가상 인물의 것만 저장소의 파일에 둔다.

    가상 인물인지는 이름이 두 세금의 표나 상황 글에 있는지로 본다. 이름이 없으면 거래 표나 취득 표의 사례가 적혀 있어야 한다.
    그 밖의 것은 커밋되지 않는 자리에 둔다.
    """
    if not result["주간 보고서"]:
        return
    path = (pending_file or pending_items.PENDING_FILE) if goes_to_the_report(seen) else (private_file or pending_items.PRIVATE_FILE)
    pending_items.record(result["주간 보고서"], seen[PERSON], case_to_write_down(seen), result["행동"][-1][0], today or date.today(), path, kind=kind)


def _is_a_choice(text):
    """넘어온 글이 총괄이 고른 행동을 담은 모양인가 ("고른 행동" 칸이 있는 JSON)."""
    try:
        asked = json.loads(text)
    except ValueError:
        return False
    return isinstance(asked, dict) and "고른 행동" in asked


def main(arguments, pending_file=None, private_file=None, today=None, environ=None):
    options = [one for one in arguments if one.startswith("--")]
    rest = [one for one in arguments if not one.startswith("--")]
    if len(rest) != 1 or any(one != KEEP_OPTION for one in options):
        sys.exit(USAGE)
    text = sys.stdin.read() if rest[0] == "-" else rest[0]
    environ = os.environ if environ is None else environ
    if environ.get(SESSION_ENV) or _is_a_choice(text):
        # 총괄이 관찰과 함께 고른 행동을 넘겼다. 이 스크립트는 고르지 않고, 받을지 막을지만 정한다 (사용자가 정함, 2026-12-13)
        import choice_gate

        keep = bool(options) or environ.get(KEEP_ENV) == "1"
        try:
            made = choice_gate.submit(text, environ.get(SESSION_ENV) or None, pending_file=pending_file, private_file=private_file, today=today, keep=keep)
        except choice_gate.SessionLost as problem:
            sys.exit(f"{problem} 답을 만들지 않았다. 이 질문은 여기서 끝낸다.")
        print(made[choice_gate.SCREEN])
        return
    try:
        seen = json.loads(text)
        result = decide(seen)
    except ValueError as problem:
        sys.exit(f"관찰을 읽지 못했다. 답을 만들지 않았다. {problem}")
    if options or environ.get(KEEP_ENV) == "1":
        keep_pending(seen, result, pending_file, private_file, today)
    if environ.get(ACTIONS_ENV):
        with open(environ[ACTIONS_ENV], "a", encoding="utf-8") as kept:
            kept.write(json.dumps({"행동": [action for action, _ in result["행동"]]}, ensure_ascii=False) + "\n")
    print("스크립트가 고른 행동:")
    for number, (action, reason) in enumerate(result["행동"], start=1):
        print(f"  {number}. {action}  <- {reason}")
    print(ANSWER_START)
    print(result["답"])
    print(ANSWER_END)
    if result["주간 보고서"]:
        print("주간 보고서 대기 항목: " + "; ".join(result["주간 보고서"]))


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    main(sys.argv[1:])
