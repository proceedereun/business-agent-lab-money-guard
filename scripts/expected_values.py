"""tests/expected/ 의 검산용 값 표를 읽는다.

값은 사용자가 직접 채운다. 이 파일은 읽기만 하고, 값을 만들거나 고치지 않는다.
"""

from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_DIR = Path(__file__).resolve().parent.parent / "tests" / "expected"

OVERSEAS_FILE = "overseas-stock-capital-gains.md"
OVERSEAS_CASES = ["A", "B", "C", "D", "E", "F"]
OVERSEAS_FIRST = ["A", "B", "D"]  # 제안서 기준 1, 5에 걸린 사례
OVERSEAS_AMOUNTS = ["양도소득금액 (원)", "과세표준 (원)", "산출세액 (원)"]
PAYABLE_COLUMN = "납부할 세액 (원)"
LINK_COLUMN = "계산에 쓴 공식 자료 링크"

# 주택 취득세 (사례 L, M, N). 사용자가 2026-12-10에 정한 표다
HOME_FILE = "home-acquisition-tax.md"
HOME_CASES = ["L", "M", "N"]
HOME_RATE_COLUMN = "취득세율"
HOME_TOTAL_COLUMN = "합계 (원)"
HOME_AMOUNTS = ["취득세 (원)", "지방교육세 (원)", "농어촌특별세 (원)", HOME_TOTAL_COLUMN]
HOME_EXEMPT_COLUMN = "농어촌특별세 비과세"
HOME_EXEMPT_VALUES = ("비과세", "과세")  # 비과세인 사례는 출력에 0원이 아니라 "비과세"로 적는다 (사용자가 정함)

# 사례마다 스크립트 결과와 맞춰 볼 때 꼭 봐야 하는 칸 (순서 5번에서 쓴다).
# D는 산출세액이 0원이라 세액으로는 선입선출을 가릴 수 없다. 양도소득금액으로 본다.
KEY_COLUMN = {case: "산출세액 (원)" for case in OVERSEAS_CASES}
KEY_COLUMN["D"] = "양도소득금액 (원)"


def read_table(file_name):
    """표의 각 줄을 {칸 이름: 값} 으로 돌려준다. 빈 칸은 빈 글자다."""
    header, rows = None, []
    for line in (EXPECTED_DIR / file_name).read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif set("".join(cells)) <= set("-: "):
            continue  # 구분줄
        else:
            rows.append(dict(zip(header, cells)))
    return rows


def read_overseas():
    """{사례 글자: 줄} 로 돌려준다."""
    return {row["사례"]: row for row in read_table(OVERSEAS_FILE)}


def read_home():
    """{사례 글자: 줄} 로 돌려준다."""
    return {row["사례"]: row for row in read_table(HOME_FILE)}


def home_is_filled(row):
    return is_filled(row, ["취득가액 (원)", "전용면적 (㎡)", HOME_RATE_COLUMN, *HOME_AMOUNTS, HOME_EXEMPT_COLUMN, LINK_COLUMN])


def to_rate(text):
    """'1.53%' 같은 글자를 비율(0.0153)로 바꾼다. 글자에 적힌 자리까지만 읽고 반올림하지 않는다. 아니면 None."""
    cleaned = text.replace(" ", "")
    if not cleaned.endswith("%"):
        return None
    try:
        return Decimal(cleaned[:-1]) / 100
    except InvalidOperation:
        return None


def is_filled(row, columns):
    return all(row.get(column, "") for column in columns)


def overseas_is_filled(row):
    return is_filled(row, OVERSEAS_AMOUNTS + [PAYABLE_COLUMN, LINK_COLUMN])


def to_amount(text):
    """'408,148' 이나 '163,755.4' 같은 글자를 수로 바꾼다. 수가 아니면 None."""
    cleaned = text.replace(",", "").replace("원", "").replace("\u2212", "-").replace(" ", "")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None
