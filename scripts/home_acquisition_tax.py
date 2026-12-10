"""주택 취득세(취득세 본세, 지방교육세, 농어촌특별세)를 계산한다. 모델을 부르지 않는 순수 파이썬이다.

입력: wiki/sample-person/home-purchase-situations.md 의 사례 표.
규칙: wiki/rules/home-acquisition-tax.md 의 「검증을 통과한 규칙」과 「이 과제의 사례에서 정한 방식」.

금액을 내도 되는지는 규칙 문서가 정한다. 이 코드에 상태를 적어 두지 않는다.
- 규칙 문서 머리 표의 검증 상태가 '일부 검증'이나 '검증 통과'로 시작해야 한다. 아니면 금액을 내지 않는다.
- 사례가 쓰는 계산 단계마다 근거(검증을 통과해 올라간 주장이나 사용자가 정한 방식)가 규칙 문서에
  있어야 한다. 하나라도 없으면 어느 사례의 금액도 내지 않는다.
- 금액 옆에 근거와 법제처 링크, 근거의 갈래를 붙인다.
- 계산하는 범위는 개인이 주택 한 채를 매매로 취득했고 취득한 뒤 그 세대의 주택이 한 채인 경우다.
  범위 밖(증여, 상속, 한 채 더)은 계산하지 않고 '세무사 확인 필요'로 넘긴다.

검산용 값은 읽지 않는다. 대조는 테스트가 한다. 금액은 모두 Decimal 이다.

쓰는 법: python3 scripts/home_acquisition_tax.py [L N …]   (사례를 적지 않으면 모두)
"""

from datetime import date
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

import overseas_stock_tax as common
import sample_person
import taxes

RULES_FILE = taxes.HOME.rules_file
Locked, MissingRule = common.Locked, common.MissingRule
VERIFIED, USER = common.VERIFIED, common.USER
FROM_CLAIM, FROM_METHOD = common.FROM_CLAIM, common.FROM_METHOD

RATE, ACQUISITION, EDUCATION, RURAL, TOTAL = "취득세율", "취득세 (원)", "지방교육세 (원)", "농어촌특별세 (원)", "합계 (원)"
EXEMPT = "농어촌특별세 비과세"
COLUMNS = [RATE, ACQUISITION, EDUCATION, RURAL, TOTAL]
EXEMPT_WORD, TAXED = "비과세", "과세"
BUYING = "매매"

LOW, MIDDLE, HIGH = "6억원 이하", "6억원 초과 9억원 이하", "9억원 초과"
SIX, NINE = Decimal("600000000"), Decimal("900000000")
LOW_RATE, HIGH_RATE = Decimal("0.01"), Decimal("0.03")
EDUCATION_SHARE, EDUCATION_RATE = Decimal("0.5"), Decimal("0.2")  # 취득세율 × 50%, 그 금액의 20%
RURAL_BASE_RATE, RURAL_RATE = Decimal("0.02"), Decimal("0.1")  # 표준세율을 2%로 한 취득세액의 10%
SIZE, SIZE_OUTSIDE_TOWN = Decimal("85"), Decimal("100")  # 국민주택규모 (㎡)

# 계산 단계와 근거. 주장 번호는 wiki/claims/home-acquisition-tax.md 의 것이다.
RATE_CLAIMS = {LOW: "C33", MIDDLE: "C34", HIGH: "C35"}
ROUNDING_METHOD = 1  # 6억원 초과 9억원 이하 구간의 세율을 반올림하는 자리 (사용자가 정한 방식)
SCOPE_NEEDS = [(FROM_METHOD, 4), (FROM_METHOD, 5), (FROM_CLAIM, "C42")]  # 범위, 적용 기간, 취득한 날
ACQUISITION_NEEDS = [(FROM_CLAIM, "C32"), (FROM_CLAIM, "C40")]  # 과세표준, 지방세의 끝수
EDUCATION_NEEDS = [(FROM_CLAIM, "C36"), (FROM_METHOD, 2), (FROM_CLAIM, "C40")]
SIZE_NEEDS = [(FROM_CLAIM, "C38"), (FROM_CLAIM, "C39")]  # 비과세인지 가르는 데 쓴다
RURAL_TAXED_NEEDS = [(FROM_CLAIM, "C37"), (FROM_CLAIM, "C41")]
EXEMPT_NEEDS = [(FROM_METHOD, 3)]  # 출력에 "비과세"로 적고 합계에는 0으로 넣는다
ALL_NEEDS = [
    [(FROM_CLAIM, number) for number in RATE_CLAIMS.values()], [(FROM_METHOD, ROUNDING_METHOD)],
    SCOPE_NEEDS, ACQUISITION_NEEDS, EDUCATION_NEEDS, SIZE_NEEDS, RURAL_TAXED_NEEDS, EXEMPT_NEEDS,
]  # fmt: skip


class OutOfScope(ValueError):
    """계산하는 범위 밖의 취득이다. 계산하지 않고 '세무사 확인 필요'로 넘긴다."""


def tier_of(price):
    return LOW if price <= SIX else MIDDLE if price <= NINE else HIGH


def rate_of(price):
    """취득세율. 가운데 구간은 계산식의 값을 100으로 나눈 뒤 소수점 다섯째 자리에서 반올림한다 (방식 1)."""
    tier = tier_of(price)
    if tier == LOW:
        return LOW_RATE
    if tier == HIGH:
        return HIGH_RATE
    raw = (price * 2 / Decimal("300000000") - 3) / 100
    return raw.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def size_limit(region):
    """그 지역의 국민주택규모 (㎡). 지역 글을 읽지 못하면 ValueError."""
    if "수도권 밖" not in region and "수도권" in region:
        return SIZE
    if "도시지역이 아닌" in region and ("읍" in region or "면" in region):
        return SIZE_OUTSIDE_TOWN
    if "도시지역" in region:
        return SIZE
    raise ValueError(f"지역을 읽지 못했다: {region}")


def drop_below_ten(amount):
    return (amount / 10).to_integral_value(rounding=ROUND_FLOOR) * 10


def compute(purchase):
    """사례 하나의 세율과 세액. 범위와 근거는 여기서 보지 않는다."""
    price, rate = purchase["price"], rate_of(purchase["price"])
    exempt = purchase["area"] <= size_limit(purchase["region"])
    acquisition = drop_below_ten(price * rate)
    education = drop_below_ten(price * (rate * EDUCATION_SHARE) * EDUCATION_RATE)
    rural = None if exempt else drop_below_ten(price * RURAL_BASE_RATE * RURAL_RATE)
    return {
        RATE: rate, ACQUISITION: acquisition, EDUCATION: education, RURAL: rural,
        EXEMPT: EXEMPT_WORD if exempt else TAXED,
        TOTAL: acquisition + education + (rural or Decimal("0")),
    }  # fmt: skip


def check_scope(purchase, period):
    if purchase["how"] != BUYING or purchase["homes_after"] != 1:
        raise OutOfScope(f"사례 {purchase['case']}: 계산하는 범위 밖이다 (취득 방식 {purchase['how']}, 취득 뒤 주택 수 {purchase['homes_after']})")
    start, end = period
    if not start <= date.fromisoformat(purchase["date"]) <= end:
        raise ValueError(f"사례 {purchase['case']}: 잔금을 치른 날 {purchase['date']}은 이 규칙의 적용 기간({start} ~ {end}) 밖이다")


def compute_cases(purchases=None, rules_file=None):
    """{사례 글자: 결과}. 범위 밖이면 OutOfScope, 적용 기간 밖이면 ValueError."""
    purchases = sample_person.read_home_purchases() if purchases is None else purchases
    period = common.read_period(rules_file or RULES_FILE)
    results = {}
    for purchase in purchases:
        check_scope(purchase, period)
        results[purchase["case"]] = dict(compute(purchase), 인물=purchase["person"])
    return results


def needs_of(result, price):
    """사례 하나의 금액마다 그 금액에서 쓰인 근거의 자리."""
    tier = tier_of(price)
    rate_needs = [(FROM_CLAIM, RATE_CLAIMS[tier])] + ([(FROM_METHOD, ROUNDING_METHOD)] if tier == MIDDLE else [])
    exempt = result[EXEMPT] == EXEMPT_WORD
    return {
        RATE: SCOPE_NEEDS + rate_needs,
        ACQUISITION: ACQUISITION_NEEDS,
        EDUCATION: EDUCATION_NEEDS,
        RURAL: SIZE_NEEDS + (EXEMPT_NEEDS if exempt else RURAL_TAXED_NEEDS),
        TOTAL: EXEMPT_NEEDS if exempt else [],
    }


def answer_cases(purchases=None, rules_file=None):
    """사례마다 금액과 근거. 잠겨 있거나 근거가 하나라도 빠졌으면 어느 금액도 돌려주지 않는다."""
    purchases = sample_person.read_home_purchases() if purchases is None else purchases
    basis = common.read_basis(rules_file or RULES_FILE)
    common.ensure_open(basis)
    prices = {purchase["case"]: purchase["price"] for purchase in purchases}
    answers = {}
    for case, result in compute_cases(purchases, rules_file).items():
        amounts = {}
        for column, needs in needs_of(result, prices[case]).items():
            amounts[column] = {"값": result[column], "근거": [common.find_basis(where, key, basis) for where, key in needs]}
        answers[case] = {"인물": result["인물"], EXEMPT: result[EXEMPT], "금액": amounts}
    return answers


def _show(column, value):
    if column == RATE:
        return f"{(value * 100).normalize():f}%"
    return EXEMPT_WORD if value is None else f"{value:,}원"


def render_answer(case, answer):
    lines = [f"사례 {case} ({answer['인물']}, 가상 인물)"]
    for column in COLUMNS:
        one = answer["금액"][column]
        lines.append(f"- {column.replace(' (원)', '')}: {_show(column, one['값'])}")
        for found in one["근거"]:
            link = f" {found['링크']}" if found["링크"] else ""
            lines.append(f"    [{found['갈래']}] {found['근거']}: {found['설명']}{link}")
    return "\n".join(lines)


def main(wanted=None, rules_file=None, purchases=None):
    try:
        answers = answer_cases(purchases, rules_file)
    except Locked:
        print("[검증 전] 규칙 문서의 검증 상태가 금액을 내도 되는 상태가 아니다. 금액은 화면에 내지 않는다.")
        return
    except MissingRule as missing:
        print(f"금액을 내지 않는다. {missing}")
        return
    except OutOfScope as outside:
        print(f"세무사 확인 필요. 금액을 내지 않는다. {outside}")
        return
    state = common.ensure_open(common.read_basis(rules_file or RULES_FILE)).replace("**", "")
    print("주택 취득세 계산 — 가상 인물의 가상 취득이다")
    print(f"규칙 문서의 검증 상태: {state}")
    print("금액 아래의 줄은 그 금액에서 쓰인 근거다. 대괄호 안은 근거의 갈래다:")
    for kind in (VERIFIED, USER):
        print(f"  [{kind}] {common.KIND_NOTES[kind]}")
    for case in sorted(answers):
        if not wanted or case in wanted:
            print()
            print(render_answer(case, answers[case]))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
