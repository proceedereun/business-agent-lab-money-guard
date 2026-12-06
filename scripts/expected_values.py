"""tests/expected/ 의 검산용 값 표를 읽는다.

값은 사용자가 직접 채운다. 이 파일은 읽기만 하고, 값을 만들거나 고치지 않는다.
"""

from pathlib import Path

EXPECTED_DIR = Path(__file__).resolve().parent.parent / "tests" / "expected"


def read_expected(file_name):
    """표의 각 줄을 {사례, 내용, 세액, 링크, 계산한 날} 로 돌려준다. 빈 칸은 빈 글자다."""
    rows = []
    for line in (EXPECTED_DIR / file_name).read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 5 or not cells[0].isdigit():
            continue  # 머리줄과 구분줄은 건너뛴다
        rows.append(
            {
                "case": int(cells[0]),
                "inputs": cells[1],
                "tax_won": cells[2],
                "source_link": cells[3],
                "calculated_on": cells[4],
            }
        )
    return rows


def is_filled(rows):
    """세 사례 모두 내용, 세액, 링크가 적혀 있을 때만 참이다."""
    return len(rows) >= 3 and all(
        row["inputs"] and row["tax_won"] and row["source_link"] for row in rows
    )
