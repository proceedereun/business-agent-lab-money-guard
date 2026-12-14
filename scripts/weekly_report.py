"""주간 보고서를 쓴다. 첫 줄은 "이번 주 내가 할 일 n건"이다. 두 세금(해외주식 양도소득세, 주택 취득세)을 함께 싣는다.

읽는 것: 두 세금의 판정 파일(wiki/claims/ 의 판정 표), 규칙 문서(wiki/rules/), 총괄의 대기 항목(pending_items.py 의 파일),
취득세 계산 스크립트가 금액에 붙인 표시(금액은 읽어 옮기지 않는다).
모델을 부르지 않는다. 사용자가 정해 둔 답은 읽지 않는다. 금액은 싣지 않는다. 주장의 글도 싣지 않고 번호만 싣는다.

"내가 할 일"로 세는 것 (사용자가 정함, 2026-12-10. 2026-12-12에 취득세를 이으며 고쳐 정함):
  1. 최종 판정이 '판정 대기'나 '확인 못 함'인 주장. 주장 하나가 한 건이다. 아래 2로 묶이는 주장은 여기서 세지 않는다.
  2. 취득세 규칙 문서의 "저장소 밖 교차 확인"에 기댄 주장. 몇 개든 한 건으로 묶는다: 사용자가 원문을 직접 볼 것.
  3. 세무사 확인으로 넘긴 사례. 인물 하나가 한 건이다. 끝남으로 표시한 것은 세지 않고 "알아 둘 것"에 한 줄로 남긴다.
  4. 연구·검토를 거치지 않은 근거. 계산 스크립트가 '조문 확인, 연구·검토 전' 갈래로 쓰는 조문을 한 건으로 묶는다.
     그 조문의 주장이 1에서 판정 대기로 세어졌으면 여기서 뺀다. 남는 조문이 없으면 이 건은 없다.
  5. "다시 확인할 항목" 표시가 붙은 통과. 표시가 몇 가지든 한 건으로 센다. 두 세금의 표시를 한 표에 모으고,
     계산 스크립트가 붙인 "취득일보다 뒤에 시행된 판으로 확인함"도 그 표에 넣는다.
     첫 화면에는 한 줄만 두고, 표시별 주장 번호는 첫 화면 바로 아래의 표에 둔다.
  6. 주간 실행의 조문 대조에서 인용한 문장이 없어진 주장("조문 달라짐")과 페이지를 못 받은 주장("조문 확인 못 함").
     갈래마다 한 건으로 묶고 주장 번호를 나란히 적는다. 처음부터 글자 대조가 되지 않던 교차 확인의 주장은 올리지 않는다.
     교차 확인의 주장은 달라졌든 받지 못했든 여기에 따로 올리지 않고 2의 한 건 안에 적는다 (사용자가 정함, 2026-12-12와 2026-12-13).
  7. 주간 실행이 찾은 새 영상. 몇 개든 한 건이다. 주장을 뽑을지 정했다고 표시할 때까지 남는다.
     영상의 제목은 싣지 않고 링크와 올라온 시각만 싣는다.
같은 주장을 두 건으로 세지 않는다. 그 밖의 것은 "알아 둘 것"에 둔다.

주간 실행(weekly.py)이 적어 둔 상태 파일이 있으면 6, 7과 "알아 둘 것"의 두 줄을 거기서 읽는다.

쓰는 법: python3 scripts/weekly_report.py [YYYY-MM-DD]   (날짜를 적지 않으면 오늘)
"""

import json
import sys
from datetime import date
from pathlib import Path

import claims
import home_acquisition_tax as home
import overseas_stock_tax as tax
import pending_items
import taxes
import verdicts

REPORTS = Path(__file__).resolve().parent.parent / "wiki" / "reports"
FILE_END = "-weekly-report.md"
WEEKLY_STATE_FILE = REPORTS / "weekly-run-state.json"  # 주간 실행(weekly.py)이 쓴다
ARTICLE_SAME, ARTICLE_CHANGED, ARTICLE_NOT_CHECKED = "그대로", "조문 달라짐", "조문 확인 못 함"
ARTICLE_NO_TEXT = "대조하지 못함"  # 처음부터 글자 대조가 되지 않던 교차 확인의 주장. 할 일로 따로 올리지 않는다
TAX = "세금"  # 판정 파일의 줄에 이 코드가 붙이는 칸: 어느 세금의 판정 파일에서 읽었는지
OVERSEAS_NAME, HOME_NAME = taxes.OVERSEAS.name, taxes.HOME.name
CROSS, LATE, HOME_BASIS = "교차 확인", "뒤에 시행된 판", "근거"  # read_home() 이 돌려주는 것의 이름
ANALYSIS = "`wiki/reports/overseas-stock-analysis.md`"
ITEMS_TITLE = "## 할 일마다의 까닭"
WAY, WAY_EXTRACT, WAY_SKIP = "정한 것", "주장을 뽑는다", "주장을 뽑지 않는다"  # 새 영상에 표시할 때 남기는 것 (사용자가 정함, 2026-12-12)
WAY_NOT_WRITTEN = "무엇으로 정했는지 적혀 있지 않다"
MARKS_TITLE = "## 다시 확인할 표시"
NOTES_TITLE = "## 알아 둘 것"
DETAILS_TITLE = "## 자세히"
RECHECK = "다시 확인할 항목"
HAND_OFF_START = "세무사 확인 필요"
# 넘겨야 해서 넘긴 "[세무사 확인]"과 섞지 않고 갈래마다 할 일 한 줄로 센다. 사용자가 봐야 풀리는 일이다. 0건인 갈래는 싣지 않는다 (사용자가 정함, 2026-12-14)
APART_SAID = {
    "다시 고르는 횟수의 끝": "총괄이 고른 행동이 받아들여지지 않아 답을 내지 못했다. 물은 기록을 보고 어떻게 할지 정한다",
    "금액 검사에 걸림": "총괄의 마지막 글에 스크립트가 내지 않은 금액이 있었다. 그 글은 나가지 않았고 스크립트의 글이 나갔다. 물은 기록을 보고 어떻게 할지 정한다",
    "행동을 고르지 않음": "총괄이 행동을 고르지 않고 답을 써서 내보내지 않았다. 물은 기록을 보고 어떻게 할지 정한다",
}
WAITING = (verdicts.WAITING, verdicts.UNKNOWN)
BASIS_TITLE = "연구·검토를 거치지 않은 근거"


def read_weekly_state(path=None):
    """주간 실행이 적어 둔 상태. 돌린 적이 없으면 빈 것."""
    path = Path(path or WEEKLY_STATE_FILE)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def read_verdicts():
    """두 세금의 판정 파일의 줄을 모두, 세금의 순서대로. 줄마다 어느 세금의 것인지 붙인다. 주장 번호는 두 세금에 걸쳐 겹치지 않는다."""
    rows = []
    for one in taxes.TAXES:
        if one.verdict_file.exists():
            rows += [{**row, TAX: one.name} for row in claims.read_claims(one.verdict_file.name)]
    return rows


def tax_of(row):
    """그 줄이 어느 세금의 것인지. 적혀 있지 않으면 해외주식 양도소득세로 본다 (2026-12-10까지는 그 세금뿐이었다)."""
    return row.get(TAX, OVERSEAS_NAME)


def verdict_file_of(row):
    return next(one.verdict_file.name for one in taxes.TAXES if one.name == tax_of(row))


def late_claims():
    """취득세 계산 스크립트가 "취득일보다 뒤에 시행된 판으로 확인함" 표시를 붙인 주장을 {주장 번호: [사례 글자, …]} 로 모은다.

    표시의 글은 계산 스크립트가 만든 것을 읽기만 한다. 금액은 읽어 옮기지 않는다. 스크립트가 금액을 내지 않는 상태이면 빈 것이다.
    """
    try:
        answers = home.answer_cases()
    except (home.Locked, home.MissingRule):
        return {}
    start, found = home.LATE_MARK + ": ", {}
    for case in sorted(answers):
        for one in answers[case]["금액"].values():
            for mark in one["표시"]:
                if mark.startswith(start):
                    cases = found.setdefault(mark[len(start) :].split(" ")[0], [])
                    if case not in cases:
                        cases.append(case)
    return found


def read_home():
    """취득세 쪽에서 보고서가 읽는 것: 규칙 문서의 근거, 저장소 밖 교차 확인의 표, 뒤에 시행된 판의 표시가 붙은 주장."""
    return {HOME_BASIS: tax.read_basis(home.RULES_FILE), CROSS: home.read_outside(), LATE: late_claims()}


def claims_to_check(basis, home_facts):
    """지금 조문 대조가 보아야 하는 주장: 두 규칙 문서에 올라간 주장과 저장소 밖 교차 확인의 주장."""
    return [*basis[tax.FROM_CLAIM], *home_facts[HOME_BASIS][tax.FROM_CLAIM], *home_facts[CROSS]]


def item(kind, what, name, reason, details):
    """할 일 하나. "갈래"와 "이름"은 첫 화면의 묶은 줄에, "한 줄"(갈래, 무엇, 까닭)은 그 아래 표와 「자세히」에 쓰인다."""
    return {"갈래": f"[{kind}]", "무엇": what, "이름": name, "까닭": reason, "한 줄": f"[{kind}] {what}" + (f" — {reason}" if reason else ""), "자세히": details}


IN_CROSS_ITEM = (ARTICLE_CHANGED, ARTICLE_NOT_CHECKED)
IN_CROSS_SAID = {ARTICLE_CHANGED: "인용한 문장이 법제처 페이지에 없다", ARTICLE_NOT_CHECKED: "조문 페이지를 받지 못했다"}


def in_cross_item(one):
    """조문 대조의 결과 가운데 따로 올리지 않고 "[교차 확인]"의 한 건 안에 적는 것.

    교차 확인의 주장의 문장이 달라진 것 (사용자가 정함, 2026-12-12)과 조문 페이지를 받지 못한 것 (사용자가 정함, 2026-12-13).
    같은 주장을 두 건으로 세지 않는다.
    """
    return one.get("갈래") == CROSS and one["결과"] in IN_CROSS_ITEM


def weekly_items(weekly):
    """주간 실행의 결과에서 나오는 할 일: 달라진 조문, 확인 못 한 조문, 새 영상."""
    items = []
    checked = weekly.get("조문 대조", {})
    said = {ARTICLE_CHANGED: "다시 검증할지 정한다 (인용한 문장이 법제처 페이지에 없다)", ARTICLE_NOT_CHECKED: "다음 실행을 기다릴지 직접 볼지 정한다 (페이지를 받지 못했다)"}
    for kind in (ARTICLE_CHANGED, ARTICLE_NOT_CHECKED):
        found = [one for one in checked.get("결과", []) if one["결과"] == kind and not in_cross_item(one)]
        if found:
            details = [f"조문 대조를 한 날: {checked.get('확인한 날', '')}. 규칙 문서와 판정은 고치지 않았다. 다시 검증할지는 사용자가 정한다."]
            details += [f"  - 주장 {one['번호']}: {one['까닭']} {one['원문 주소']}".rstrip() for one in found]
            numbers = ", ".join(one["번호"] for one in found)
            items.append(item(kind, f"주장 {numbers}", numbers, said[kind], details))
    new = weekly.get("영상", {}).get("새 영상", [])
    if new:
        # 영상의 제목은 싣지 않는다. 사고팔라는 말이 섞여 있을 수 있다. 제목은 상태 파일에 있다.
        details = [
            f"주장을 뽑을지 아직 정하지 않은 영상이다 (마지막으로 확인한 날 {weekly['영상'].get('확인한 날', '')}). 제목은 싣지 않았다. 제목은 `wiki/reports/{WEEKLY_STATE_FILE.name}`에 있다.",
            "정했으면 무엇으로 정했는지와 함께 표시한다: `scripts/weekly.sh decided 뽑는다 all`(모두), `scripts/weekly.sh decided 뽑지않는다 <영상 ID>`. 표시하기 전에는 다음 주에도 할 일에 남는다.",
        ]
        details += [f"  - {one['채널']} / 올라온 시각 {one['올라온 시각']} / 처음 본 날 {one.get('처음 본 날', '')} / 영상 ID {one['영상']} / {one['링크']}" for one in new]
        items.append(item("새 영상", f"{len(new)}개", f"{len(new)}개", "주장을 뽑을지 정한다", details))
    return items


def weekly_notes(weekly, to_check=()):
    """주간 실행이 한 것과 못 한 것을 "알아 둘 것"에 적는 줄. to_check 는 지금 조문 대조가 보아야 하는 주장이다."""
    if not weekly:
        return ["- 주간 실행(조문 대조, 새 영상 확인)의 기록이 없다. 이 보고서는 그 둘을 싣지 않았다."]
    checked, videos = weekly.get("조문 대조", {}), weekly.get("영상", {})
    results = checked.get("결과", [])
    same = [one for one in results if one["결과"] == ARTICLE_SAME]
    crossed = [one for one in results if one.get("갈래") == CROSS]
    line = f"- 조문 대조 ({checked.get('확인한 날', '')}): 주장 {len(results)}개 가운데 {len(same)}개가 그대로다 (인용한 문장이 법제처 페이지에 있다)."
    line += f" 본 것은 규칙 문서에 올라간 주장 {len(results) - len(crossed)}개와 저장소 밖 교차 확인의 주장 {len(crossed)}개다."
    lines = [line]
    no_text = [one["번호"] for one in results if one["결과"] == ARTICLE_NO_TEXT]
    if no_text:
        lines.append(f"- 조문 대조를 하지 못하는 주장 {len(no_text)}개: " + ", ".join(no_text) + ". 판정 파일의 기록으로는 처음부터 인용한 문장이 그 페이지에서 글자 그대로 확인되지 않았다. 교차 확인의 한 건에 들어 있어 따로 올리지 않았다.")
    seen_numbers = {one["번호"] for one in results}
    not_yet = [number for number in to_check if number not in seen_numbers]
    if not_yet:
        lines.append(f"- 지난 조문 대조가 보지 않은 주장 {len(not_yet)}개는 아직 대조하지 않았다 (그 뒤에 규칙 문서에 올라갔거나 그때는 보지 않던 갈래다): " + ", ".join(not_yet) + ". 다음 주간 실행에서 본다.")
    seen = sum(len(channel["본 영상"]) for channel in videos.get("채널", {}).values())
    line = f"- 새 영상 확인 ({videos.get('확인한 날', '')}): 주장을 뽑을지 정하지 않은 새 영상 {len(videos.get('새 영상', []))}개. 지금까지 이미 본 것으로 적어 둔 영상은 {seen}개다."
    if videos.get("첫 실행인 채널"):
        line += " 첫 실행인 채널은 지금 있는 영상을 이미 본 것으로만 적었다: " + ", ".join(videos["첫 실행인 채널"]) + "."
    lines.append(line)
    if videos.get("정한 영상"):
        ways = [one.get(WAY, WAY_NOT_WRITTEN) for one in videos["정한 영상"]]
        counted = ", ".join(f"{way} {ways.count(way)}개" for way in (WAY_EXTRACT, WAY_SKIP, WAY_NOT_WRITTEN) if way in ways)
        lines.append(f"- 주장을 뽑을지 정했다고 표시한 영상은 {len(ways)}개다: {counted} (할 일로 세지 않았다).")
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


def marks_by_kind(verdict_rows, late=None):
    """표시의 이름마다 주장 번호. 한 주장에 같은 표시가 둘이면 번호는 한 번만.

    late 는 계산 스크립트가 "취득일보다 뒤에 시행된 판으로 확인함"을 붙인 주장이다. 있으면 표의 한 줄로 더한다.
    """
    marks = {kind: list(dict.fromkeys(number for number, _ in found)) for kind, found in recheck_marks(verdict_rows).items()}
    if late:
        marks[home.LATE_MARK] = list(late)
    return marks


def waiting_rows(verdict_rows, crossed):
    """주장마다 한 건으로 세는 줄: 판정 대기나 확인 못 함이고, 교차 확인의 한 건으로 묶이지 않는 주장."""
    return [row for row in verdict_rows if row["최종 판정"] in WAITING and row["번호"] not in crossed]


def articles_in_use(basis, verdict_rows, counted):
    """계산 스크립트가 '조문 확인, 연구·검토 전' 갈래로 쓰는 조문과, 그 조문을 근거 조문으로 적은 주장.

    counted 는 이미 판정 대기 한 건으로 센 주장 번호다. 그런 주장이 있는 조문은 "뺀 것"으로 보낸다.
    돌려주는 것: (남는 조문들, 뺀 조문들). 조문 하나가 {"조문", "시행일", "링크", "주장": [판정 파일의 줄, …]} 이다.
    """
    used = dict.fromkeys(key for needs in tax.NEEDS.values() for where, key in needs if where == tax.FROM_ARTICLE)
    left, dropped = [], []
    for name in used:
        article = basis[tax.FROM_ARTICLE].get(name)
        if not article:
            continue
        found = [row for row in verdict_rows if tax_of(row) == OVERSEAS_NAME and name in row.get("근거 조문", "")]
        one = {"조문": name, "시행일": article["시행일"], "링크": article["링크"], "주장": found}
        (dropped if any(row["번호"] in counted for row in found) else left).append(one)
    return left, dropped


def to_do(verdict_rows=None, basis=None, pending=None, weekly=None, home_facts=None):
    """내가 할 일의 목록. 한 항목이 {"한 줄": 첫 화면의 글, "자세히": [아래에 둘 줄들]} 이다."""
    verdict_rows = read_verdicts() if verdict_rows is None else verdict_rows
    basis = tax.read_basis() if basis is None else basis
    pending = pending_items.read() if pending is None else pending
    weekly = read_weekly_state() if weekly is None else weekly
    home_facts = read_home() if home_facts is None else home_facts
    crossed = home_facts[CROSS]
    items = []
    waiting = waiting_rows(verdict_rows, crossed)
    for row in waiting:
        marks = "; ".join(mark for mark in row["표시"].split("; ") if not mark.startswith("실행 기록")) or "표시 없음"
        details = [f"세금: {tax_of(row)}", f"연구 판정: {row['연구 판정']} / 검토 판정: {row['검토 판정']} / 최종 판정: {row['최종 판정']}", f"표시: {row['표시']}", f"판정 파일: `wiki/claims/{verdict_file_of(row)}`"]
        items.append(item(row["최종 판정"], f"주장 {row['번호']}", row["번호"], f"어떻게 할지 정한다 ({marks})", details))
    if crossed:
        results = {one["번호"]: one for one in weekly.get("조문 대조", {}).get("결과", [])}
        details = [
            f"{HOME_NAME} 규칙 문서의 「저장소 밖 교차 확인 (사용자가 정함)」에 있는 주장이다. 연구·검토를 통과하지 않았고, 사용자가 예외로 정했다. 사용자가 조문을 직접 열어 보지는 않았다.",
            "할 일: 아래 조문의 원문을 사용자가 직접 본다. 판정과 규칙 문서는 이 보고서가 고치지 않는다.",
        ]
        for number, row in crossed.items():
            details.append(f"  - 주장 {number}: {row['확인한 조문과 판']} / 최종 판정 {row['최종 판정']} / {row['법제처 주소']}")
            if number in home_facts[LATE]:
                details.append(f"  - 주장 {number}: 사례 {', '.join(home_facts[LATE][number])}의 금액에 \"{home.LATE_MARK}\" 표시가 붙는다 (견줄 시행일 {row['견줄 시행일']}). 어느 판을 읽었고 왜 표시가 남았는지는 규칙 문서의 「저장소 밖 교차 확인」에 있다.")
            if number in results:
                details.append(f"  - 주장 {number}: 주간 실행의 조문 대조 결과는 '{results[number]['결과']}'이다.")
        bound = f"{count_word(len(crossed))}을 한 건으로 묶음" if len(crossed) > 1 else "한 건"
        said = ""
        for kind in IN_CROSS_ITEM:  # 달라진 것과 받지 못한 것을 따로 올리지 않고 이 한 건 안에 적는다
            found = [number for number in crossed if number in results and in_cross_item(results[number]) and results[number]["결과"] == kind]
            if found:
                said += f". {kind}: {', '.join(found)}"
                details.append(f"{kind}: 주장 {', '.join(found)} — {IN_CROSS_SAID[kind]}. 이 한 건에 들어 있어 따로 올리지 않았다.")
        items.append(item("교차 확인", f"주장 {', '.join(crossed)}", f"{', '.join(crossed)} ({bound}{said})", f"원문을 직접 본다 (저장소 밖 교차 확인에 기댄 주장 {count_word(len(crossed))}. 한 건으로 묶음{said})", details))
    handed = {}
    for one in pending:
        if one[pending_items.ITEM].startswith(HAND_OFF_START) and not pending_items.is_done(one) and not pending_items.is_apart(one):
            handed.setdefault(one[pending_items.PERSON], []).append(one)
    for person, found in handed.items():  # 인물 하나가 한 건이다. 넘기는 까닭이 여럿이면 한 줄에 나란히 적는다
        reasons = ", ".join(one[pending_items.ITEM].split(":", 1)[-1].strip() for one in found)
        details = [f"대기 항목: {one[pending_items.ITEM]} (처음 적힌 날 {one[pending_items.DAY]})" for one in found]
        items.append(item("세무사 확인", person, person, f"세무사에게 맡긴다 (넘기는 까닭: {reasons})", details + [f"넘기는 까닭과 가져갈 것은 분석 자료의 뒷부분에 있다: {ANALYSIS}"]))
    for kind in pending_items.KINDS_APART:
        found = [one for one in pending if one.get(pending_items.KIND) == kind and not pending_items.is_done(one)]
        if found:
            people = ", ".join(dict.fromkeys(one[pending_items.PERSON] or "이름 없는 질문" for one in found))
            details = [f"대기 항목: {one[pending_items.ITEM]} ({one[pending_items.PERSON] or '이름 없는 질문'}, 처음 적힌 날 {one[pending_items.DAY]})" for one in found]
            items.append(item(kind, people, f"{people} ({len(found)}건을 한 줄로 묶음)", f"{APART_SAID[kind]} ({len(found)}건)", details))
    left, dropped = articles_in_use(basis, verdict_rows, {row["번호"] for row in waiting})
    if left:
        in_rules = basis[tax.FROM_CLAIM]
        unchecked = [number for number, text in sorted(basis[tax.FROM_METHOD].items()) if tax.UNCHECKED_WORDS in text]
        details = [f"{OVERSEAS_NAME} 계산 스크립트가 '조문 확인, 연구·검토 전' 갈래로 쓰는 조문 가운데, 그 조문의 주장이 판정 대기로 세어지지 않은 것이다:"]
        for one in left:
            details.append(f"  - {one['조문']} (조문의 시행일: {one['시행일']}) {one['링크']}")
            for row in one["주장"]:
                where = "규칙 문서에 올라가 있다" if row["번호"] in in_rules else "규칙 문서에 올라가지 않았다"
                kinds = ", ".join(dict.fromkeys(mark_kind(mark) for mark in row["표시"].split("; ") if not mark.startswith("실행 기록"))) or "없음"
                details.append(f"  - 이 조문을 근거 조문으로 적은 주장 {row['번호']}: 최종 판정 {row['최종 판정']}, {where} (표시의 이름: {kinds})")
            if not one["주장"]:
                details.append("  - 이 조문을 근거 조문으로 적은 주장이 판정 파일에 없다")
        for one in dropped:
            numbers = ", ".join(row["번호"] for row in one["주장"])
            details.append(f"여기서 뺀 조문: {one['조문']}. 이 조문의 주장 {numbers}을 위에서 판정 대기 한 건으로 셌다. 같은 주장을 두 건으로 세지 않는다.")
        if unchecked:
            details.append("함께 알아 둘 것: 사용자가 정한 방식 가운데 법으로 확인하지 않은 것은 방식 " + ", ".join(str(number) for number in unchecked) + "이다.")
        names = ", ".join(one["조문"] for one in left)
        items.append(item("근거 확인", BASIS_TITLE, names, f"어떻게 할지 정한다 (조문 {count_word(len(left))}: {names}. 한 건으로 묶음)", details))
    marks = marks_by_kind(verdict_rows, home_facts[LATE])
    if marks:
        # 표시 뒤에 붙은 풀이는 싣지 않는다. 영상의 말(언제 팔아야 한다 등)이 섞여 있어 권하는 글로 읽힐 수 있다.
        claims_marked = sorted({number for numbers in marks_by_kind(verdict_rows).values() for number in numbers})
        details = [
            f"표시 {len(marks)}가지와 표시마다의 주장 번호는 첫 화면 바로 아래의 표에 있다 (「{MARKS_TITLE.lstrip('# ')}」). 두 세금의 표시를 한 표에 모았다.",
            f"표시가 하나라도 붙은 통과 주장 {len(claims_marked)}개: " + ", ".join(claims_marked),
        ]
        if home_facts[LATE]:
            details.append(f"\"{home.LATE_MARK}\"은 판정 파일의 표시가 아니다. {HOME_NAME} 계산 스크립트가 금액에 붙인 표시이고, 붙은 주장은 통과한 주장이 아니라 교차 확인한 주장이다: " + ", ".join(f"{number} (사례 {', '.join(cases)})" for number, cases in home_facts[LATE].items()))
        details.append("주장마다의 표시 글 전체는 판정 파일의 표시 칸에 있다: " + ", ".join(f"`wiki/claims/{one.verdict_file.name}`" for one in taxes.TAXES))
        what = f"주장에 붙은 표시 {len(marks)}가지 (아래 표)"
        items.append(item("다시 확인", what, what, "", details))
    return items + weekly_items(weekly)


def notes(verdict_rows, basis, pending, weekly, home_facts):
    lines = []
    by_tax = {}
    for row in verdict_rows:
        by_tax.setdefault(tax_of(row), []).append(row["최종 판정"])
    for name, finals in by_tax.items():
        lines.append(f"- {name}: 주장 {len(finals)}개의 최종 판정: " + ", ".join(f"{final} {finals.count(final)}개" for final in verdicts.VERDICTS) + ".")
    for name, one in [(OVERSEAS_NAME, basis), (HOME_NAME, home_facts[HOME_BASIS])]:
        lines.append(f"- {name}: 규칙 문서에 올라간 주장 {len(one[tax.FROM_CLAIM])}개: " + ", ".join(one[tax.FROM_CLAIM]) + ". 규칙 문서의 검증 상태: " + one[tax.STATE_ROW].replace("**", "").split(".")[0] + ".")
    if home_facts[CROSS]:
        lines.append(f"- {HOME_NAME}: 저장소 밖 교차 확인 (사용자가 정함) 갈래의 주장 {len(home_facts[CROSS])}개: " + ", ".join(home_facts[CROSS]) + ". 최종 판정은 그대로이고 연구·검토를 통과한 규칙과 섞지 않는다. 판정 대기의 건수에 넣지 않고 한 건으로 묶었다.")
    others = [one for one in pending if not one[pending_items.ITEM].startswith(HAND_OFF_START) and not pending_items.is_done(one) and not pending_items.is_apart(one)]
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
    lines += weekly_notes(weekly, claims_to_check(basis, home_facts))
    lines.append(f"- 이 보고서의 인물은 모두 가상 인물이다. 금액은 싣지 않는다. 금액은 분석 자료에 있다: {ANALYSIS}")
    return lines


def cell(text):
    """표의 한 칸에 넣을 글. 세로줄은 칸을 가르지 않게 적는다."""
    return text.replace("|", "\\|")


def render(verdict_rows=None, basis=None, pending=None, today=None, weekly=None, home_facts=None):
    verdict_rows = read_verdicts() if verdict_rows is None else verdict_rows
    basis = tax.read_basis() if basis is None else basis
    pending = pending_items.read() if pending is None else pending
    weekly = read_weekly_state() if weekly is None else weekly
    home_facts = read_home() if home_facts is None else home_facts
    today = today or date.today()
    items = to_do(verdict_rows, basis, pending, weekly, home_facts)
    lines = [f"# 이번 주 내가 할 일 {len(items)}건", "", f"{today.isoformat()} 주간 보고서 ({OVERSEAS_NAME}와 {HOME_NAME}, 가상 인물)", ""]
    for kind in dict.fromkeys(one["갈래"] for one in items):  # 첫 화면: 갈래마다 한 줄. 건수는 그 갈래의 할 일 수다
        mine = [one for one in items if one["갈래"] == kind]
        lines.append(f"- {kind} {len(mine)}건 — " + ", ".join(one["이름"] for one in mine))
    if items:
        lines += ["", ITEMS_TITLE, "", "| # | 할 일 | 까닭 |", "| --- | --- | --- |"]
        lines += [f"| {number} | {cell(one['갈래'] + ' ' + one['무엇'])} | {cell(one['까닭'])} |" for number, one in enumerate(items, start=1)]
    marks = marks_by_kind(verdict_rows, home_facts[LATE])
    if marks:
        lines += ["", MARKS_TITLE, "", "| 표시 | 주장 |", "| --- | --- |"]
        lines += [f"| {kind} | {', '.join(numbers)} |" for kind, numbers in marks.items()]
    lines += ["", NOTES_TITLE, "", *notes(verdict_rows, basis, pending, weekly, home_facts), "", DETAILS_TITLE, "", f"이 파일은 `scripts/weekly_report.py`가 쓴다. 손으로 고치지 않는다. 번호는 위의 표(「{ITEMS_TITLE.lstrip('# ')}」)의 번호와 같다.", ""]
    for number, one in enumerate(items, start=1):
        lines += [f"### {number}. {one['한 줄']}", "", *[line if line.startswith("  - ") else f"- {line}" for line in one["자세히"]], ""]
    return "\n".join(lines).rstrip("\n") + "\n"


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    day = date.fromisoformat(sys.argv[1]) if sys.argv[1:] else date.today()
    path = REPORTS / (day.isoformat() + FILE_END)
    path.write_text(render(today=day), encoding="utf-8")
    print(f"썼다: {path.name}")
