"""wiki/claims/ 의 주장 표를 읽는다. 주장을 만들거나 고치지 않는다."""

from pathlib import Path

CLAIMS_DIR = Path(__file__).resolve().parent.parent / "wiki" / "claims"
OVERSEAS_FILE = "overseas-stock-capital-gains.md"
WRONG_COLUMN = "틀린 주장으로 고름"


def read_claims(file_name=OVERSEAS_FILE):
    """'번호' 칸이 있는 표의 각 줄을 {칸 이름: 값} 으로 돌려준다."""
    header, rows = None, []
    for line in (CLAIMS_DIR / file_name).read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            header = None  # 표가 끝났다
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif set("".join(cells)) <= set("-: "):
            continue
        elif header[0] == "번호":
            rows.append(dict(zip(header, cells)))
    return rows


def chosen_wrong_claims(rows):
    return [row for row in rows if row[WRONG_COLUMN] == "예"]
