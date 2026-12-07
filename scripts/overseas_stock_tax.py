"""해외주식 양도소득세를 계산한다. 모델을 부르지 않는 순수 파이썬이다.

입력: wiki/sample-person/ 의 거래 파일과 사례에 주어진 환율.
방식: wiki/rules/overseas-stock-capital-gains.md 의 「이 과제의 사례에서 정한 방식」.

세율과 기본공제는 아직 검증 전이다. 이 스크립트의 결과는 테스트 대조에만 쓴다.
검증이 끝나기 전에는 사용자에게 주는 답으로 내보내지 않는다.

검산용 값은 읽지 않는다. 대조는 테스트가 한다. 금액은 모두 Decimal 이다.
"""

import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_FLOOR, Decimal
from pathlib import Path

import sample_person

RULES_FILE = Path(__file__).resolve().parent.parent / "wiki" / "rules" / "overseas-stock-capital-gains.md"
PERIOD_ROW = "적용 기간"  # 규칙 문서 머리 표의 줄 이름. 기간의 값은 그 문서에만 적는다.
BASIC_DEDUCTION = Decimal("2500000")  # 연 250만원, 한 사람에 한 번 (검증 전)
TAX_RATE = Decimal("0.2")  # 20% (검증 전)

GAIN, TAX_BASE, COMPUTED_TAX, PAYABLE_TAX = (
    "양도소득금액 (원)",
    "과세표준 (원)",
    "산출세액 (원)",
    "납부할 세액 (원)",
)
COLUMNS = [GAIN, TAX_BASE, COMPUTED_TAX, PAYABLE_TAX]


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


def to_won(dollars, rate):
    """달러 금액 하나를 원화로 바꾸고 원 미만을 버린다 (방식 1)."""
    return (dollars * rate).to_integral_value(rounding=ROUND_FLOOR)


def total_gain(trades, rates):
    """한 사람의 한 해 양도차익을 종목과 계좌를 가리지 않고 합친다.

    같은 계좌의 같은 종목 안에서는 먼저 산 것을 먼저 판 것으로 본다 (방식 3).
    일부만 팔린 매수분은 대금과 수수료를 주식 수 비율로 달러에서 먼저 나눈다 (방식 2).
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
                    amount = bought["amount"] * used / bought["shares"]
                    fee = bought["fee"] * used / bought["shares"]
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


def main():
    cases = compute_cases()
    print("[검증 전] 사례 " + ", ".join(sorted(cases)) + "를 계산했다.")
    print("세율과 기본공제가 아직 검증 전이라 금액은 화면에 내지 않는다.")
    print("검산 값과의 대조는 테스트가 한다: python -m unittest discover -s tests")


if __name__ == "__main__":
    main()
