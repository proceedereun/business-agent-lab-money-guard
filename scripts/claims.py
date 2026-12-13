"""wiki/claims/ 의 주장 표를 읽는다. 주장을 만들거나 고치지 않는다.

tests/expected/ 는 읽지 않는다. 어느 주장이 틀렸는지는 이 코드가 알지 못한다.
"""

import taxes

CLAIMS_DIR = taxes.CLAIMS_DIR
OVERSEAS_FILE = taxes.OVERSEAS.claims_file.name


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


def claim_texts(file_name=OVERSEAS_FILE):
    """연구·검토 에이전트에게 줄 것만 돌려준다: 번호와 주장 글. 나온 곳과 메모는 주지 않는다."""
    return [{"번호": row["번호"], "주장": row["주장"]} for row in read_claims(file_name)]


def find(number):
    """주장 번호가 어느 세금의 주장 표에 있는지 찾아 (세금, {번호, 주장})을 돌려준다. 없으면 ValueError."""
    for tax in taxes.TAXES:
        if tax.claims_file.exists():
            for claim in claim_texts(tax.claims_file.name):
                if claim["번호"] == number:
                    return tax, claim
    raise ValueError("주장 표에 없는 주장이다: " + number)


def request_text(claim, tax=taxes.OVERSEAS):
    """연구 에이전트에게 건넬 글. 번호, 주장 글, 그 세금의 판정 전제만 들어 있다."""
    return (
        f"번호: {claim['번호']}\n주장: {claim['주장']}\n전제: {tax.premise}.\n"
        f"예외의 예: {tax.exception_example}\n전제 밖의 예: {tax.outside_examples}"
    )


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    import sys

    wanted = sys.argv[1:]
    for one_tax in taxes.TAXES:
        if one_tax.claims_file.exists():
            for claim in claim_texts(one_tax.claims_file.name):
                if not wanted or claim["번호"] in wanted:
                    print(request_text(claim, one_tax) + "\n")
