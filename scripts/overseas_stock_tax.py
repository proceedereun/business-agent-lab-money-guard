"""해외주식 양도소득세를 계산한다. 모델을 부르지 않는 순수 파이썬이다.

입력: wiki/sample-person/ 의 거래 파일과 사례에 주어진 환율.
방식: wiki/rules/overseas-stock-capital-gains.md 의 「이 과제의 사례에서 정한 방식」.

금액을 내도 되는지는 규칙 문서가 정한다. 이 코드에 상태를 적어 두지 않는다.
- 규칙 문서 머리 표의 검증 상태가 '일부 검증'이나 '검증 통과'로 시작해야 한다. 아니면 금액을 내지 않는다.
- 금액마다 필요한 근거(NEEDS)가 규칙 문서에 모두 있어야 한다. 하나라도 없으면 금액을 내지 않는다.
- 주장과 조문에서 온 근거는 공식 자료의 링크가 있어야 한다. 링크가 비어 있으면 금액을 내지 않는다
  (사용자가 정함. DECISIONS.md). 사용자가 정한 방식은 원래 링크가 없다.
- 금액 옆에 근거와 공식 자료의 링크, 근거의 갈래를 붙인다. 갈래는 근거가 규칙 문서의 어느 자리에 있는지로 정한다:
  「검증을 통과한 규칙」의 주장만 '검증 통과'다. 「법이 정한 것」의 조문은 '조문 확인, 연구·검토 전',
  「이 과제의 사례에서 정한 방식」은 '사용자가 정한 방식'이나 '법으로 확인하지 않음'이다.
- 국세(양도소득세)만 낸다. 지방소득세는 내지 않는다.

검산용 값은 읽지 않는다. 대조는 테스트가 한다. 금액은 모두 Decimal 이다.
일부만 팔린 매수분의 몫은 원화로 바꿔 버릴 때까지 분수로 둔다.

쓰는 법: python3 scripts/overseas_stock_tax.py [A F …]   (사례를 적지 않으면 모두)
"""

import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_FLOOR, Decimal
from fractions import Fraction
from math import floor
from pathlib import Path

import sample_person

RULES_FILE = Path(__file__).resolve().parent.parent / "wiki" / "rules" / "overseas-stock-capital-gains.md"
PERIOD_ROW = "적용 기간"  # 규칙 문서 머리 표의 줄 이름. 기간의 값은 그 문서에만 적는다.
STATE_ROW = "검증 상태"  # 규칙 문서 머리 표의 줄 이름. 상태의 값도 그 문서에만 적는다.
BASIC_DEDUCTION = Decimal("2500000")  # 연 250만원, 한 사람에 한 번
TAX_RATE = Decimal("0.2")  # 20%. 국세만이다

GAIN, TAX_BASE, COMPUTED_TAX, PAYABLE_TAX = (
    "양도소득금액 (원)",
    "과세표준 (원)",
    "산출세액 (원)",
    "납부할 세액 (원)",
)
COLUMNS = [GAIN, TAX_BASE, COMPUTED_TAX, PAYABLE_TAX]

# 검증 상태가 이 낱말로 시작할 때만 금액을 낸다.
PARTLY, FULLY = "일부 검증", "검증 통과"
OPEN_STATES = (PARTLY, FULLY)
# 근거의 갈래
VERIFIED, ARTICLE, USER, UNCHECKED = "검증 통과", "조문 확인, 연구·검토 전", "사용자가 정한 방식", "법으로 확인하지 않음"
KIND_NOTES = {
    VERIFIED: "연구 에이전트와 검토 에이전트의 한 바퀴를 돌아 규칙 문서에 올라간 주장",
    ARTICLE: "에이전트 혼자 법제처 원문과 대조한 조문. 연구·검토를 거치지 않았다",
    USER: "사용자가 정한 계산 방식. 연구·검토를 거치지 않았다",
    UNCHECKED: "사용자가 정한 계산 방식이고 법으로 확인하지 않았다",
}
# 근거를 찾을 자리: 「검증을 통과한 규칙」, 「법이 정한 것」, 「이 과제의 사례에서 정한 방식」
FROM_CLAIM, FROM_ARTICLE, FROM_METHOD = "주장", "조문", "방식"
METHOD_SECTION = "## 이 과제의 사례에서 정한 방식"
UNCHECKED_WORDS = "법으로 확인하지 않음"
# 금액마다 그 금액에서 새로 쓰이는 근거. 뒤의 금액은 앞의 금액의 근거에도 기댄다.
# 표로 풀어 쓴 것은 wiki/reports/ 의 「계산 단계와 근거」에 있다.
NEEDS = {
    GAIN: [
        (FROM_METHOD, 10),  # 어느 해의 세금인지는 매도의 결제일로
        (FROM_METHOD, 3), (FROM_METHOD, 11), (FROM_METHOD, 12),  # 선입선출과 그 묶음
        (FROM_CLAIM, "C27"),  # 취득시기가 분명하지 않으면 먼저 취득한 것을 먼저 양도
        (FROM_ARTICLE, "소득세법 시행령 제178조의5 제1항"), (FROM_METHOD, 4),  # 원화 환산
        (FROM_METHOD, 1),  # 원 미만 버림
        (FROM_METHOD, 2), (FROM_METHOD, 13),  # 일부만 팔린 매수분
        (FROM_CLAIM, "C02"),  # 양도가액에서 취득가액과 제비용을 뺀다
        (FROM_CLAIM, "C08"), (FROM_METHOD, 7),  # 같은 해의 손익을 합친다
    ],
    TAX_BASE: [
        (FROM_CLAIM, "C02"), (FROM_CLAIM, "C03"), (FROM_METHOD, 8),  # 기본공제
        (FROM_METHOD, 9),  # 0보다 작으면 0
        (FROM_CLAIM, "C29"),  # 과세표준의 1원 미만 버림
    ],
    COMPUTED_TAX: [(FROM_CLAIM, "C31"), (FROM_CLAIM, "C04"), (FROM_METHOD, 5)],  # 세율, 끝수 처리 없음
    PAYABLE_TAX: [(FROM_ARTICLE, "국고금 관리법 제47조 제1항"), (FROM_METHOD, 6)],  # 10원 미만 버림
}  # fmt: skip


class Locked(ValueError):
    """규칙 문서의 검증 상태가 금액을 내도 되는 상태가 아니다."""


class MissingRule(ValueError):
    """금액에 필요한 근거가 규칙 문서에 없다."""


class MissingLink(MissingRule):
    """주장이나 조문에서 온 근거의 링크가 비어 있다. 근거가 없는 것과 같이 다룬다."""


def need_link(name, link):
    """주장과 조문에서 온 근거의 링크. http(s) 주소가 아니면 MissingLink."""
    link = (link or "").strip()
    if not re.match(r"https?://\S+$", link):
        raise MissingLink(f"근거의 링크가 비어 있다: {name}")
    return link


def read_period(rules_file=None):
    """규칙 문서 머리 표의 적용 기간을 (첫날, 끝날) 로 돌려준다. 매도의 결제일 기준이다."""
    path = Path(rules_file or RULES_FILE)
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 2 and cells[0] == PERIOD_ROW:
            days = re.findall(r"\d{4}-\d{2}-\d{2}", cells[1])
            if len(days) != 2:
                raise ValueError(f"{path.name}: 적용 기간에 날짜가 둘이 아니다 ({cells[1]})")
            start, end = (date.fromisoformat(day) for day in days)
            if start > end:
                raise ValueError(f"{path.name}: 적용 기간의 첫날이 끝날보다 늦다 ({cells[1]})")
            return start, end
    raise ValueError(f"{path.name}: 머리 표에 적용 기간 줄이 없다")


def read_basis(rules_file=None):
    """규칙 문서에서 검증 상태와 근거 셋(올라간 주장, 조문, 정한 방식)을 읽는다."""
    path = Path(rules_file or RULES_FILE)
    text = path.read_text(encoding="utf-8")
    state = ""
    for row in sample_person.read_table(path, "항목"):
        if row.get("항목") == STATE_ROW:
            state = row.get("값", "")
    claims = {
        row["주장 번호"]: {"조문": row.get("근거 조문", ""), "링크": row.get("법제처 주소", "")}
        for row in sample_person.read_table(path, "주장 번호")
    }
    articles = {}
    for row in sample_person.read_table(path, "내용"):
        link = re.search(r"\((https?://[^)\s]+)\)", row.get("확인한 원문", ""))
        articles[row.get("조문", "")] = {
            "내용": row["내용"],
            "시행일": row.get("조문의 시행일", ""),
            "링크": link.group(1) if link else "",
        }
    methods, inside = {}, False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith(METHOD_SECTION)
        numbered = re.match(r"(\d+)\.\s+(.+)", line) if inside else None
        if numbered:
            methods[int(numbered.group(1))] = numbered.group(2).strip()
    return {STATE_ROW: state, FROM_CLAIM: claims, FROM_ARTICLE: articles, FROM_METHOD: methods}


def find_basis(where, key, basis):
    """근거 하나를 규칙 문서에서 찾아 {갈래, 근거, 설명, 링크}로 돌려준다. 없으면 MissingRule.

    주장과 조문에서 온 근거는 링크가 비어 있으면 MissingLink 다. 정한 방식은 링크가 없다.

    갈래는 근거가 있는 자리로 정한다. '검증 통과'는 「검증을 통과한 규칙」에 올라간 주장에만 붙는다.
    """
    found = basis[where].get(key)
    if not found:
        raise MissingRule(f"필요한 근거가 규칙 문서에 없다: {where} {key}")
    if where == FROM_CLAIM:
        return {"갈래": VERIFIED, "근거": f"주장 {key}", "설명": found["조문"], "링크": need_link(f"주장 {key}", found["링크"])}
    if where == FROM_ARTICLE:
        note = f"{found['내용']} (조문의 시행일: {found['시행일']})"
        return {"갈래": ARTICLE, "근거": key, "설명": note, "링크": need_link(f"조문 {key}", found["링크"])}
    kind = UNCHECKED if UNCHECKED_WORDS in found else USER
    return {"갈래": kind, "근거": f"방식 {key}", "설명": found, "링크": ""}


def bases_of(column, basis):
    """금액 하나에 붙일 근거 목록. 필요한 근거가 하나라도 없으면 MissingRule."""
    return [find_basis(where, key, basis) for where, key in NEEDS[column]]


def ensure_open(basis):
    """규칙 문서의 검증 상태가 금액을 내도 되는 상태인지 본다. 아니면 Locked."""
    state = basis[STATE_ROW].lstrip("* ")
    if not state.startswith(OPEN_STATES):
        raise Locked("규칙 문서의 검증 상태가 금액을 내도 되는 상태가 아니다")
    return state


def answer_cases(trades=None, rates=None, rules_file=None):
    """사례마다 금액과 그 근거를 돌려준다. 잠겨 있거나 근거가 빠졌으면 금액을 계산하기 전에 멈춘다."""
    basis = read_basis(rules_file)
    ensure_open(basis)
    bases = {column: bases_of(column, basis) for column in COLUMNS}
    answers = {}
    for case, result in compute_cases(trades, rates, rules_file).items():
        amounts = {column: {"값": result[column], "근거": bases[column]} for column in COLUMNS}
        answers[case] = {"인물": result["인물"], "금액": amounts}
    return answers


def to_won(dollars, rate):
    """달러 금액 하나를 원화로 바꾸고 원 미만을 버린다 (방식 1).

    분수로 정확히 곱한 뒤에 한 번만 버린다. 달러 금액은 Decimal 이나 분수(주식 수로 나눈 몫)다.
    """
    return Decimal(floor(Fraction(dollars) * Fraction(rate)))


def total_gain(trades, rates):
    """한 사람의 한 해 양도차익을 종목과 계좌를 가리지 않고 합친다.

    같은 계좌의 같은 종목 안에서는 먼저 산 것을 먼저 판 것으로 본다 (방식 3).
    일부만 팔린 매수분은 대금과 수수료를 주식 수 비율로 달러에서 먼저 나눈다 (방식 2).
    나눈 몫은 분수로 둔다. 소수로 적으면 나누어떨어지지 않는 자리에서 잘려 원화가 1원 모자랄 수 있다.
    """
    groups = defaultdict(list)
    for trade in trades:
        groups[(trade["account"], trade["stock"])].append(trade)

    total = Decimal("0")
    for key, group in groups.items():
        # 결제일 순서. 같은 날이면 매수를 먼저 둔다. 그 밖에는 파일에 적힌 순서다.
        ordered = sorted(group, key=lambda t: (t["date"], t["side"] == sample_person.SELL))
        lots = []  # 아직 팔리지 않은 매수분: [남은 주식 수, 매수 거래]
        for trade in ordered:
            if trade["side"] == sample_person.BUY:
                lots.append([trade["shares"], trade])
                continue
            if trade["side"] != sample_person.SELL:
                raise ValueError(f"구분을 알 수 없다: {trade['side']}")
            rate = rates[trade["date"]]
            gain = to_won(trade["amount"], rate) - to_won(trade["fee"], rate)
            to_sell = trade["shares"]
            while to_sell > 0:
                if not lots:
                    raise ValueError(f"{key}: 가진 것보다 많이 팔았다")
                left, bought = lots[0]
                used = min(left, to_sell)
                buy_rate = rates[bought["date"]]
                if used == bought["shares"]:
                    amount, fee = bought["amount"], bought["fee"]
                else:
                    part = Fraction(used) / Fraction(bought["shares"])
                    amount, fee = Fraction(bought["amount"]) * part, Fraction(bought["fee"]) * part
                gain -= to_won(amount, buy_rate) + to_won(fee, buy_rate)
                to_sell -= used
                if used == left:
                    lots.pop(0)
                else:
                    lots[0][0] = left - used
            total += gain
    return total


def tax_from_gain(gain):
    """합친 양도소득금액에서 기본공제를 한 번 빼고 세액을 낸다 (방식 5, 6)."""
    tax_base = max(gain - BASIC_DEDUCTION, Decimal("0"))
    tax_base = tax_base.to_integral_value(rounding=ROUND_FLOOR)  # 과세표준은 1원 미만을 버린다
    computed = tax_base * TAX_RATE  # 끝수 처리 없이 둔다
    payable = (computed / 10).to_integral_value(rounding=ROUND_FLOOR) * 10  # 10원 미만을 버린다
    return {GAIN: gain, TAX_BASE: tax_base, COMPUTED_TAX: computed, PAYABLE_TAX: payable}


def compute_cases(trades=None, rates=None, rules_file=None):
    """{사례 글자: 결과} 로 돌려준다. 사례 하나가 한 사람의 한 해다.

    어느 해 세금인지는 판 날로 정해진다. 매도의 결제일이 규칙 문서의 적용 기간 밖이면
    계산하지 않고 오류를 낸다. 매수의 결제일은 기간 밖이어도 된다. 다만 팔린 매수분의
    결제일에 주어진 환율이 없으면 오류가 난다.
    """
    trades = sample_person.read_trades() if trades is None else trades
    rates = sample_person.read_rates() if rates is None else rates
    start, end = read_period(rules_file)
    by_case = defaultdict(list)
    for trade in trades:
        if trade["side"] == sample_person.SELL and not start <= date.fromisoformat(trade["date"]) <= end:
            raise ValueError(
                f"사례 {trade['case']}: 매도 결제일 {trade['date']}은 이 규칙의 적용 기간({start} ~ {end}) 밖이다"
            )
        by_case[trade["case"]].append(trade)
    results = {}
    for case, case_trades in by_case.items():
        people = {trade["person"] for trade in case_trades}
        if len(people) != 1:
            raise ValueError(f"사례 {case}에 사람이 여럿이다: {sorted(people)}")
        result = tax_from_gain(total_gain(case_trades, rates))
        result["인물"] = people.pop()
        results[case] = result
    return results


def _won(amount):
    whole = amount.to_integral_value()
    return f"{whole if amount == whole else amount:,}원"


def render_answer(case, answer):
    """사례 하나의 답. 금액마다 근거의 갈래, 근거, 공식 자료의 링크를 붙인다."""
    lines = [f"사례 {case} ({answer['인물']}, 가상 인물)"]
    for index, column in enumerate(COLUMNS):
        one = answer["금액"][column]
        also = " (앞 금액의 근거에도 함께 기댄다)" if index else ""
        lines.append(f"- {column.replace(' (원)', '')}: {_won(one['값'])}{also}")
        for found in one["근거"]:
            link = f" {found['링크']}" if found["링크"] else ""
            lines.append(f"    [{found['갈래']}] {found['근거']}: {found['설명']}{link}")
    return "\n".join(lines)


def render_header(rules_file=None):
    """답의 머리에 붙는 줄들: 규칙 문서의 검증 상태, 국세만 낸다는 것, 갈래의 뜻."""
    state = ensure_open(read_basis(rules_file))
    lines = [
        "해외주식 양도소득세 계산 — 가상 인물의 가상 거래다",
        f"규칙 문서의 검증 상태: {state.replace('**', '')}",
        "이 스크립트는 국세(양도소득세)만 낸다. 지방소득세는 내지 않는다.",
        "금액 아래의 줄은 그 금액에서 새로 쓰인 근거다. 대괄호 안은 근거의 갈래다:",
    ]
    return lines + [f"  [{kind}] {note}" for kind, note in KIND_NOTES.items()]


def main(wanted=None, rules_file=None):
    try:
        answers = answer_cases(rules_file=rules_file)
    except Locked:
        print("[검증 전] 규칙 문서의 검증 상태가 금액을 내도 되는 상태가 아니다. 금액은 화면에 내지 않는다.")
        return
    except MissingRule as missing:
        print(f"금액을 내지 않는다. {missing}")
        return
    print("\n".join(render_header(rules_file)))
    for case in sorted(answers):
        if not wanted or case in wanted:
            print()
            print(render_answer(case, answers[case]))


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    import sys

    main(sys.argv[1:])
