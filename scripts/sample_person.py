"""wiki/sample-person/ 의 상황 파일을 읽는다: 사례의 거래와 사례에 주어진 환율, 주택을 취득한 사례의 값.

값을 만들거나 고치지 않는다. 계산도 하지 않는다. 검산용 값 폴더는 읽지 않는다.
"""

from decimal import Decimal
from pathlib import Path

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "wiki" / "sample-person"
TRADES_FILE = "overseas-stock-trades.md"
RATES_FILE = "exchange-rates.md"
SITUATIONS_FILE = "overseas-stock-situations.md"
HOME_FILE = "home-purchase-situations.md"  # 주택 취득세 사례 L~Q의 상황 글과 사례 L~N의 표

BUY, SELL = "매수", "매도"


def read_table(path, first_column):
    """첫 칸 이름이 first_column 인 표의 각 줄을 {칸 이름: 값} 으로 돌려준다."""
    header, rows = None, []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            header = None  # 표가 끝났다
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif set("".join(cells)) <= set("-: "):
            continue  # 구분줄
        elif header[0] == first_column:
            rows.append(dict(zip(header, cells)))
    return rows


def to_decimal(text):
    """'10,000.00' 같은 글자를 Decimal 로 바꾼다. float 을 거치지 않는다."""
    return Decimal(text.replace(",", "").strip())


def read_trades(path=None):
    """거래를 파일에 적힌 순서대로 돌려준다."""
    trades = []
    for row in read_table(path or SAMPLE_DIR / TRADES_FILE, "사례"):
        trades.append(
            {
                "case": row["사례"],
                "person": row["인물"],
                "account": row["계좌"],
                "stock": row["종목"],
                "side": row["구분"],
                "date": row["결제일"],
                "shares": to_decimal(row["주식 수"]),
                "price": to_decimal(row["단가 (달러)"]),
                "amount": to_decimal(row["대금 (달러)"]),
                "fee": to_decimal(row["수수료 (달러)"]),
            }
        )
    return trades


def read_situation_people(path=None):
    """상황 글의 제목 줄('## 사례 G — 이름')에서 {사례 글자: 인물} 을 돌려준다. 상황의 글은 읽어 옮기지 않는다."""
    people = {}
    for line in Path(path or SAMPLE_DIR / SITUATIONS_FILE).read_text(encoding="utf-8").splitlines():
        if line.startswith("## 사례 ") and " — " in line:
            case, person = line[len("## 사례 "):].split(" — ", 1)
            people[case.strip()] = person.strip()
    return people


def read_home_people(path=None):
    """주택 취득세 상황 글의 제목 줄('## 사례 L — 이름')에서 {사례 글자: 인물} 을 돌려준다. 상황의 글은 읽어 옮기지 않는다."""
    return read_situation_people(path or SAMPLE_DIR / HOME_FILE)


def read_home_purchases(path=None):
    """주택을 취득한 사례(L~N)를 표에 적힌 순서대로 돌려준다. 세율과 세액은 이 표에 없다."""
    purchases = []
    for row in read_table(path or SAMPLE_DIR / HOME_FILE, "사례"):
        purchases.append(
            {
                "case": row["사례"],
                "person": row["인물"],
                "date": row["잔금을 치른 날"],
                "price": to_decimal(row["취득가액 (원)"]),
                "area": to_decimal(row["전용면적 (㎡)"]),
                "region": row["지역"],
                "how": row["취득 방식"],
                "homes_after": int(row["취득 뒤 주택 수"]),
            }
        )
    return purchases


def read_rates(path=None):
    """{결제일: 1달러당 원화} 로 돌려준다."""
    rows = read_table(path or SAMPLE_DIR / RATES_FILE, "결제일")
    return {row["결제일"]: to_decimal(row["1달러당 원화 (원)"]) for row in rows}
