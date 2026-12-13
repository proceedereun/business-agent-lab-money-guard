"""검증을 통과한 주장을 규칙 문서에 올리고, 주장 표의 검증 상태 칸을 최종 판정에 맞춘다.

문턱 (사용자가 정함, 2026-12-10): 최종 판정이 '통과'이고 "전제 밖", "없다는 것이 근거",
"서로 다른 조문 인용", "법에 없음" 표시가 하나도 없는 주장만 올린다.

- 어느 주장이 문턱을 넘는지는 이 코드가 판정 파일(wiki/claims/…-verdicts.md)에서 골라낸다.
  주장 번호를 이 코드에 적어 넣지 않는다.
- 규칙 글은 주장 표의 주장 글 그대로다. 조문, 주소, 확인한 날, 표시, 예외는 판정 파일의 것 그대로다.
  이 코드는 세법 내용을 보태지 않는다. 모델을 부르지 않는다.
- 규칙 문서에서는 시작 표시와 끝 표시 사이만 다시 쓴다. 그 밖의 글은 건드리지 않는다.
- 사용자가 정해 둔 답은 이 코드가 읽지 않는다.

쓰는 법:
  python3 scripts/rule_document.py 고르기   (문턱을 넘는 번호만 보여 준다. 아무것도 쓰지 않는다)
  python3 scripts/rule_document.py          (규칙 문서와 주장 표를 다시 쓴다)
"""

import sys

import claims
import taxes
import verdicts

# 세금을 주지 않으면 해외주식 양도소득세의 파일이다. 세금마다 파일의 자리만 다르다 (taxes.py).
RULES_FILE = taxes.OVERSEAS.rules_file
CLAIMS_FILE = taxes.OVERSEAS.claims_file
# 이 표시가 하나라도 있으면 통과했어도 올리지 않는다 (사용자가 정함, 2026-12-10).
KEEP_OUT = ["전제 밖", "없다는 것이 근거", "서로 다른 조문 인용", "법에 없음"]
LOG_MARK = "실행 기록: " + verdicts.LOG_CLEAN  # 남아 있는 표시에는 적지 않는다. 통과한 줄에는 늘 있다
COLUMNS = ["주장 번호", "규칙 글", "근거 조문", "법제처 주소", "원문을 확인한 날", "남아 있는 표시", "예외"]
START = "<!-- 검증을 통과한 규칙: 여기부터 scripts/rule_document.py 가 쓴다. 손으로 고치지 않는다 -->"
END = "<!-- 검증을 통과한 규칙: 여기까지 -->"
STATE_COLUMN = "검증 상태"


def over_the_threshold(row):
    """판정 파일의 한 줄이 문턱을 넘는지."""
    return row.get("최종 판정") == verdicts.PASS and not any(word in row.get("표시", "") for word in KEEP_OUT)


def select(verdict_rows):
    """판정 파일의 줄 가운데 문턱을 넘는 것만, 판정 파일의 순서대로."""
    return [row for row in verdict_rows if over_the_threshold(row)]


def _marks_left(row):
    marks = [mark for mark in row.get("표시", "").split("; ") if mark and mark != LOG_MARK]
    return "; ".join(marks) or "없음"


def render_section(verdict_rows, claim_texts):
    """규칙 문서의 「검증을 통과한 규칙」 표를 만든다. 규칙 글은 주장 글 그대로다."""
    texts = {claim["번호"]: claim["주장"] for claim in claim_texts}
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + " --- |" * len(COLUMNS)]
    for row in select(verdict_rows):
        if row["번호"] not in texts:
            raise ValueError(f"{row['번호']}: 주장 표에 없는 주장이다")
        cells = [row["번호"], texts[row["번호"]], row["근거 조문"], row["원문 주소"], row["원문을 확인한 날"], _marks_left(row), row["예외"] or "없음"]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_rule_document(verdict_rows, claim_texts, path=None):
    """규칙 문서의 시작 표시와 끝 표시 사이만 다시 쓴다."""
    path = path or RULES_FILE
    text = path.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError(f"{path.name}: 검증을 통과한 규칙을 적을 자리(시작 표시와 끝 표시)가 없다")
    head, rest = text.split(START)
    tail = rest.split(END)[1]
    path.write_text(head + START + "\n" + render_section(verdict_rows, claim_texts) + END + tail, encoding="utf-8")


def write_claim_states(verdict_rows, path=None):
    """주장 표의 검증 상태 칸을 최종 판정으로 바꾼다. 다른 칸과 표 밖의 글은 그대로 둔다."""
    path = path or CLAIMS_FILE
    finals = {row["번호"]: row["최종 판정"] for row in verdict_rows}
    lines, column = [], None
    for line in path.read_text(encoding="utf-8").split("\n"):
        cells = line.strip().strip("|").split("|") if line.startswith("|") else None
        if cells is None:
            column = None
        elif column is None:
            names = [cell.strip() for cell in cells]
            column = names.index(STATE_COLUMN) if names[0] == "번호" and STATE_COLUMN in names else -1
        elif column >= 0 and cells[0].strip() in finals:
            cells[column] = f" {finals[cells[0].strip()]} "
            line = "|" + "|".join(cells) + "|"
        lines.append(line)
    path.write_text("\n".join(lines), encoding="utf-8")


def rewrite(tax=taxes.OVERSEAS, only_select=False):
    """그 세금의 판정 파일에서 문턱을 넘는 주장을 골라 규칙 문서와 주장 표를 다시 쓴다. 고른 번호를 돌려준다."""
    rows = claims.read_claims(tax.verdict_file.name)
    chosen = [row["번호"] for row in select(rows)]
    if not only_select:
        write_rule_document(rows, claims.claim_texts(tax.claims_file.name), tax.rules_file)
        write_claim_states(rows, tax.claims_file)
    return chosen


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    only = sys.argv[1:] == ["고르기"]
    for one_tax in taxes.TAXES:
        if not (one_tax.claims_file.exists() and one_tax.verdict_file.exists() and one_tax.rules_file.exists()):
            continue
        numbers = rewrite(one_tax, only_select=only)
        print(f"{one_tax.name}: 문턱을 넘는 주장 {len(numbers)}개: " + ", ".join(numbers))
        if not only:
            print(f"다시 썼다: {one_tax.rules_file.name} 의 「검증을 통과한 규칙」, {one_tax.claims_file.name} 의 검증 상태 칸")
