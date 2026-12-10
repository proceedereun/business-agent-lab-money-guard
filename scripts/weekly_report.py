"""주간 보고서를 쓴다. 첫 줄은 "이번 주 내가 할 일 n건"이다.

읽는 것: 판정 파일(wiki/claims/ 의 판정 표), 규칙 문서(wiki/rules/), 총괄의 대기 항목(pending_items.py 의 파일).
모델을 부르지 않는다. 사용자가 정해 둔 답은 읽지 않는다. 금액은 싣지 않는다. 주장의 글도 싣지 않고 번호만 싣는다.

"내가 할 일"로 세는 것 (사용자가 정함, 2026-12-10):
  1. 최종 판정이 '판정 대기'나 '확인 못 함'인 주장. 주장 하나가 한 건이다.
  2. 세무사 확인으로 넘긴 사례. 사례 하나가 한 건이다. 끝남으로 표시한 것은 세지 않고 "알아 둘 것"에 한 줄로 남긴다.
  3. 연구·검토를 거치지 않은 근거. 조문들과 국세 20% 조문을 한 건으로 묶는다.
  4. "다시 확인할 항목" 표시가 붙은 통과. 표시가 몇 가지든 한 건으로 센다 (사용자가 고쳐 정함, 2026-12-10).
     첫 화면에는 한 줄만 두고, 표시별 주장 번호는 첫 화면 바로 아래의 표에 둔다.
  5. 주간 실행의 조문 대조에서 인용한 문장이 없어진 주장("조문 달라짐")과 페이지를 못 받은 주장("조문 확인 못 함").
     갈래마다 한 건으로 묶고 주장 번호를 나란히 적는다.
  6. 주간 실행이 찾은 새 영상. 몇 개든 한 건이다. 영상의 제목은 싣지 않고 링크와 올라온 시각만 싣는다.
그 밖의 것은 "알아 둘 것"에 둔다.

주간 실행(weekly.py)이 적어 둔 상태 파일이 있으면 5, 6과 "알아 둘 것"의 두 줄을 거기서 읽는다.

쓰는 법: python3 scripts/weekly_report.py [YYYY-MM-DD]   (날짜를 적지 않으면 오늘)
"""

import json
import sys
from datetime import date
from pathlib import Path

import claims
import orchestrator_stub as stub
import overseas_stock_tax as tax
import pending_items
import verdicts

REPORTS = Path(__file__).resolve().parent.parent / "wiki" / "reports"
FILE_END = "-weekly-report.md"
WEEKLY_STATE_FILE = REPORTS / "weekly-run-state.json"  # 주간 실행(weekly.py)이 쓴다
ARTICLE_SAME, ARTICLE_CHANGED, ARTICLE_NOT_CHECKED = "그대로", "조문 달라짐", "조문 확인 못 함"
MARKS_TITLE = "## 다시 확인할 표시"
NOTES_TITLE = "## 알아 둘 것"
DETAILS_TITLE = "## 자세히"
RECHECK = "다시 확인할 항목"
HAND_OFF_START = "세무사 확인 필요"
WAITING = (verdicts.WAITING, verdicts.UNKNOWN)
BASIS_TITLE = "연구·검토를 거치지 않은 근거"


def read_weekly_state(path=None):
    """주간 실행이 적어 둔 상태. 돌린 적이 없으면 빈 것."""
    path = Path(path or WEEKLY_STATE_FILE)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def weekly_items(weekly):
    """주간 실행의 결과에서 나오는 할 일: 달라진 조문, 확인 못 한 조문, 새 영상."""
    items = []
    checked = weekly.get("조문 대조", {})
    said = {ARTICLE_CHANGED: "다시 검증할지 정한다 (인용한 문장이 법제처 페이지에 없다)", ARTICLE_NOT_CHECKED: "다음 실행을 기다릴지 직접 볼지 정한다 (페이지를 받지 못했다)"}
    for kind in (ARTICLE_CHANGED, ARTICLE_NOT_CHECKED):
        found = [one for one in checked.get("결과", []) if one["결과"] == kind]
        if found:
            details = [f"조문 대조를 한 날: {checked.get('확인한 날', '')}. 규칙 문서와 판정은 고치지 않았다. 다시 검증할지는 사용자가 정한다."]
            details += [f"  - 주장 {one['번호']}: {one['까닭']} {one['원문 주소']}".rstrip() for one in found]
            items.append({"한 줄": f"[{kind}] 주장 " + ", ".join(one["번호"] for one in found) + f" — {said[kind]}", "자세히": details})
    new = weekly.get("영상", {}).get("새 영상", [])
    if new:
        # 영상의 제목은 싣지 않는다. 사고팔라는 말이 섞여 있을 수 있다. 제목은 상태 파일에 있다.
        details = [f"지난 실행 뒤에 처음 본 영상이다 (확인한 날 {weekly['영상'].get('확인한 날', '')}). 제목은 싣지 않았다. 제목은 `wiki/reports/{WEEKLY_STATE_FILE.name}`에 있다."]
        details += [f"  - {one['채널']} / 올라온 시각 {one['올라온 시각']} / {one['링크']}" for one in new]
        items.append({"한 줄": f"[새 영상] {len(new)}개 — 주장을 뽑을지 정한다", "자세히": details})
    return items


def weekly_notes(weekly):
    """주간 실행이 한 것과 못 한 것을 "알아 둘 것"에 적는 줄."""
    if not weekly:
        return ["- 주간 실행(조문 대조, 새 영상 확인)의 기록이 없다. 이 보고서는 그 둘을 싣지 않았다."]
    checked, videos = weekly.get("조문 대조", {}), weekly.get("영상", {})
    results = checked.get("결과", [])
    same = [one for one in results if one["결과"] == ARTICLE_SAME]
    lines = [f"- 조문 대조 ({checked.get('확인한 날', '')}): 규칙 문서에 올라간 주장 {len(results)}개 가운데 {len(same)}개가 그대로다 (인용한 문장이 법제처 페이지에 있다)."]
    seen = sum(len(channel["본 영상"]) for channel in videos.get("채널", {}).values())
    line = f"- 새 영상 확인 ({videos.get('확인한 날', '')}): 새 영상 {len(videos.get('새 영상', []))}개. 지금까지 이미 본 것으로 적어 둔 영상은 {seen}개다."
    if videos.get("첫 실행인 채널"):
        line += " 첫 실행인 채널은 지금 있는 영상을 이미 본 것으로만 적었다: " + ", ".join(videos["첫 실행인 채널"]) + "."
    lines.append(line)
    if videos.get("확인 못 한 채널"):
        lines.append("- 새 영상 확인을 하지 못했다: " + ", ".join(one["채널"] for one in videos["확인 못 한 채널"]) + ". 다음 실행에서 다시 본다.")
    return lines


def mark_kind(mark):
    """표시의 이름. 뒤에 붙은 풀이와 누가 적었는지는 뗀다."""
    return mark.split(":")[0].split(" (")[0].strip()


def recheck_marks(verdict_rows):
    """통과한 주장에 붙은 "다시 확인할 항목" 표시를 {표시의 이름: [(주장 번호, 표시 글 전체), …]} 로 모은다."""
    found = {}
    for row in verdict_rows:
        if row["최종 판정"] != verdicts.PASS:
            continue
        for mark in row["표시"].split("; "):
            if RECHECK in mark:
                found.setdefault(mark_kind(mark), []).append((row["번호"], mark))
    return found


COUNT_WORDS = {1: "하나", 2: "둘", 3: "셋", 4: "넷", 5: "다섯", 6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉", 10: "열"}


def count_word(count):
    """개수를 우리말로 적는다. 센 값으로 적는다 (조문이 다섯이면 "다섯")."""
    return COUNT_WORDS.get(count, f"{count}개")


def marks_by_kind(verdict_rows):
    """표시의 이름마다 주장 번호. 한 주장에 같은 표시가 둘이면 번호는 한 번만."""
    return {kind: list(dict.fromkeys(number for number, _ in found)) for kind, found in recheck_marks(verdict_rows).items()}


def rate_claims(basis):
    """산출세액의 근거로 붙는 주장 (국세 20%의 조문이 이 주장의 근거 조문 칸에 있다)."""
    return [(key, basis[where][key]) for where, key in tax.NEEDS[tax.COMPUTED_TAX] if where == tax.FROM_CLAIM and key in basis[where]]


def to_do(verdict_rows=None, basis=None, pending=None, weekly=None):
    """내가 할 일의 목록. 한 항목이 {"한 줄": 첫 화면의 글, "자세히": [아래에 둘 줄들]} 이다."""
    verdict_rows = claims.read_claims(verdicts.VERDICT_FILE.name) if verdict_rows is None else verdict_rows
    basis = tax.read_basis() if basis is None else basis
    pending = pending_items.read() if pending is None else pending
    weekly = read_weekly_state() if weekly is None else weekly
    items = []
    for row in verdict_rows:
        if row["최종 판정"] in WAITING:
            marks = "; ".join(mark for mark in row["표시"].split("; ") if not mark.startswith("실행 기록")) or "표시 없음"
            items.append(
                {
                    "한 줄": f"[{row['최종 판정']}] 주장 {row['번호']} — 어떻게 할지 정한다 ({marks})",
                    "자세히": [f"연구 판정: {row['연구 판정']} / 검토 판정: {row['검토 판정']} / 최종 판정: {row['최종 판정']}", f"표시: {row['표시']}", f"판정 파일: `wiki/claims/{verdicts.VERDICT_FILE.name}`"],
                }
            )
    for one in pending:
        if one[pending_items.ITEM].startswith(HAND_OFF_START) and not pending_items.is_done(one):
            reason = one[pending_items.ITEM].split(":", 1)[-1].strip()
            items.append(
                {
                    "한 줄": f"[세무사 확인] {one[pending_items.PERSON]} — 세무사에게 맡긴다 (넘기는 까닭: {reason})",
                    "자세히": [f"대기 항목: {one[pending_items.ITEM]} (처음 적힌 날 {one[pending_items.DAY]})", "넘기는 까닭과 가져갈 것은 분석 자료의 뒷부분에 있다: `wiki/reports/overseas-stock-analysis.md`"],
                }
            )
    articles = basis[tax.FROM_ARTICLE]
    if articles:
        rates = rate_claims(basis)
        unchecked = [number for number, text in sorted(basis[tax.FROM_METHOD].items()) if tax.UNCHECKED_WORDS in text]
        details = ["에이전트 혼자 법제처 원문과 대조한 조문이다. 연구 에이전트와 검토 에이전트의 한 바퀴를 돌지 않았다:"]
        details += [f"  - {name} (조문의 시행일: {one['시행일']}) {one['링크']}" for name, one in articles.items()]
        details += ["국세 20%의 조문은 따로 주장으로 만들어 돌린 적이 없다. 지금 산출세액의 근거로 붙는 주장과 그 근거 조문 칸:"]
        details += [f"  - 주장 {number}: {one['조문']} {one['링크']}" for number, one in rates]
        if unchecked:
            details.append("함께 알아 둘 것: 사용자가 정한 방식 가운데 법으로 확인하지 않은 것은 방식 " + ", ".join(str(number) for number in unchecked) + "이다.")
        items.append({"한 줄": f"[근거 확인] {BASIS_TITLE} — 주장으로 만들어 연구·검토를 돌린다 (조문 {count_word(len(articles))}, 국세 20% 조문. 한 건으로 묶음)", "자세히": details})
    marks = marks_by_kind(verdict_rows)
    if marks:
        # 표시 뒤에 붙은 풀이는 싣지 않는다. 영상의 말(언제 팔아야 한다 등)이 섞여 있어 권하는 글로 읽힐 수 있다.
        claims_marked = sorted({number for numbers in marks.values() for number in numbers})
        details = [
            f"표시 {len(marks)}가지와 표시마다의 주장 번호는 첫 화면 바로 아래의 표에 있다 (「{MARKS_TITLE.lstrip('# ')}」).",
            f"표시가 하나라도 붙은 통과 주장 {len(claims_marked)}개: " + ", ".join(claims_marked),
            f"주장마다의 표시 글 전체는 판정 파일의 표시 칸에 있다: `wiki/claims/{verdicts.VERDICT_FILE.name}`",
        ]
        items.append({"한 줄": f"[다시 확인] 통과한 주장에 붙은 표시 {len(marks)}가지 (아래 표)", "자세히": details})
    return items + weekly_items(weekly)


def notes(verdict_rows, basis, pending, weekly):
    finals = [row["최종 판정"] for row in verdict_rows]
    lines = [
        f"- 주장 {len(finals)}개의 최종 판정: " + ", ".join(f"{final} {finals.count(final)}개" for final in verdicts.VERDICTS) + ".",
        f"- 규칙 문서에 올라간 주장 {len(basis[tax.FROM_CLAIM])}개: " + ", ".join(basis[tax.FROM_CLAIM]) + ".",
        "- 규칙 문서의 검증 상태: " + basis[tax.STATE_ROW].replace("**", "").split(".")[0] + ".",
    ]
    others = [one for one in pending if not one[pending_items.ITEM].startswith(HAND_OFF_START) and not pending_items.is_done(one)]
    if others:
        lines.append("- 총괄이 금액 없이 답한 것 (할 일로 세지 않았다):")
        lines += [f"  - {one[pending_items.PERSON]}: {one[pending_items.ITEM]}" for one in others]
    done = [one for one in pending if pending_items.is_done(one)]
    if done:
        said = "; ".join(f"{one[pending_items.PERSON]} — {one[pending_items.ITEM]} ({one[pending_items.DONE_DAY]})" for one in done)
        lines.append(f"- 끝남으로 표시한 대기 항목 {len(done)}건 (할 일로 세지 않았다. 괄호 안은 끝난 날): {said}.")
    not_passed = [row["번호"] for row in verdict_rows if row["최종 판정"] not in (verdicts.PASS, *WAITING) and RECHECK in row["표시"]]
    if not_passed:
        lines.append(f"- 통과가 아닌 주장에 붙은 \"{RECHECK}\" 표시는 할 일로 세지 않았다: " + ", ".join(not_passed) + ".")
    lines += weekly_notes(weekly)
    lines.append("- 이 보고서의 인물은 모두 가상 인물이다. 금액은 싣지 않는다. 금액은 분석 자료에 있다: `wiki/reports/overseas-stock-analysis.md`")
    return lines


def render(verdict_rows=None, basis=None, pending=None, today=None, weekly=None):
    verdict_rows = claims.read_claims(verdicts.VERDICT_FILE.name) if verdict_rows is None else verdict_rows
    basis = tax.read_basis() if basis is None else basis
    pending = pending_items.read() if pending is None else pending
    weekly = read_weekly_state() if weekly is None else weekly
    today = today or date.today()
    items = to_do(verdict_rows, basis, pending, weekly)
    lines = [f"# 이번 주 내가 할 일 {len(items)}건", "", f"{today.isoformat()} 주간 보고서 (해외주식 양도소득세, 가상 인물)", ""]
    lines += [f"{number}. {item['한 줄']}" for number, item in enumerate(items, start=1)]
    marks = marks_by_kind(verdict_rows)
    if marks:
        lines += ["", MARKS_TITLE, "", "| 표시 | 통과한 주장 |", "| --- | --- |"]
        lines += [f"| {kind} | {', '.join(numbers)} |" for kind, numbers in marks.items()]
    lines += ["", NOTES_TITLE, "", *notes(verdict_rows, basis, pending, weekly), "", DETAILS_TITLE, "", "이 파일은 `scripts/weekly_report.py`가 쓴다. 손으로 고치지 않는다. 번호는 위의 할 일 번호와 같다.", ""]
    for number, item in enumerate(items, start=1):
        lines += [f"### {number}. {item['한 줄']}", "", *[line if line.startswith("  - ") else f"- {line}" for line in item["자세히"]], ""]
    return "\n".join(lines).rstrip("\n") + "\n"


if __name__ == "__main__":
    day = date.fromisoformat(sys.argv[1]) if sys.argv[1:] else date.today()
    path = REPORTS / (day.isoformat() + FILE_END)
    path.write_text(render(today=day), encoding="utf-8")
    print(f"썼다: {path.name}")
