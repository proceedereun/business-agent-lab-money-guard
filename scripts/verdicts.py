"""주장마다 연구 판정과 검토 판정을 받아 최종 판정을 정하고 판정 파일을 쓴다.

최종 판정은 모델이 아니라 이 코드가 정한다. 같은 입력이면 같은 결과가 나온다.
규칙은 STATUS.md 의 「5-2에서 지킬 조건」이다 (12월 8일에 사용자가 셋을 더 정했다: 인용은
법제처 조문 페이지에서, 시행일이 달라도 통과를 막지 않고 개정 표시를 견줌, 판정의 전제).
12월 9일에 사용자가 여섯을 더 정했다 (DECISIONS.md 의 2026-12-09 줄):
전제 밖의 대상, 대상을 좁히지 않은 주장, '지난 기준'과 '탈락'이 갈릴 때, 법에 없는 부분,
서로 다른 조문의 개정 표시, 막는 조문이 없다는 것이 근거인 통과.

- 입력: wiki/claims/<세금>-verdict-inputs.json
  (연구·검토 에이전트가 낸 판정, 인용 확인 결과, 실행 기록 검사 결과)
- 출력: wiki/claims/<세금>-verdicts.md (사람이 읽는 표)

세금마다 따로 두는 것은 전제 문장과 전제 밖의 예시, 파일의 자리뿐이다 (taxes.py, 사용자가 승인 2026-12-10).
판정 규칙과 문턱은 세금에 따라 달라지지 않는다. tax 를 주지 않으면 해외주식 양도소득세다.

판정 파일은 손으로 고치지 않는다. 입력을 고치고 `python3 scripts/verdicts.py` 로 다시 쓴다.
사용자가 정해 둔 답은 이 코드가 읽지 않는다.
"""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import claims
import overseas_stock_tax
import taxes

PASS, FAIL, PAST, WAITING, UNKNOWN = "통과", "탈락", "지난 기준", "판정 대기", "확인 못 함"
VERDICTS = (PASS, FAIL, PAST, WAITING, UNKNOWN)

COLUMNS = [
    "번호",
    "연구 판정",
    "검토 판정",
    "최종 판정",
    "근거 조문",
    "원문 주소",
    "인용한 문장",
    "조문의 시행일",
    "개정 표시",
    "원문을 확인한 날",
    "시행 예정 개정",
    "예외",
    "표시",
]

# 에이전트가 내는 판정의 모양. 연구와 검토가 같은 모양으로 낸다.
REPORT_FIELDS = [
    "번호",
    "판정",
    "근거 조문",
    "원문 주소",
    "인용한 문장",
    "조문의 시행일",
    "시행 예정 개정",
    "언제까지 맞았는지",
    "개정 표시",
    "예외",
    "대상",
    "판정한 경우",
    "근거의 종류",
    "법에 없는 부분",
]
# 12월 8일에 더한 칸. 이 칸이 없는 판정은 전제를 받지 않고 낸 옛 판정이다.
NEW_FIELDS = ["개정 표시", "예외"]
# 12월 9일에 더한 칸. 지난 판정에 이 칸이 없다는 까닭만으로는 '판정 대기'로 돌리지 않는다.
JUDGEMENT_FIELDS = ["대상", "판정한 경우", "근거의 종류", "법에 없는 부분"]
IN_PREMISE, OUT_OF_PREMISE = "전제 안", "전제 밖"
AS_CLAIMED, COMMON_CASE = "주장 그대로", "가장 흔한 경우"
DIRECT_SENTENCE, NOTHING_FORBIDS = "직접 말하는 문장", "막는 조문이 없음"
# 지난 판정에는 12월 9일의 칸이 없다. 사용자가 주장 번호를 짚어 정해 준 것을 입력 파일의 이 칸에 둔다.
USER_KEY = "사용자가 정함"
REVIEW_SETTING_KEY = "검토 설정"  # Codex를 부를 때 쓴 설정. 지난 25개는 "적지 않음"이다

# 판정의 전제 (사용자가 정함, 2026-12-08). 연구·검토 에이전트 둘 다에게 같은 문장을 준다.
# 세금마다 전제가 따로 있다 (taxes.py). 이 이름은 해외주식 양도소득세의 전제다.
PREMISE = taxes.OVERSEAS.premise

OFFICIAL_SITES = ("law.go.kr", "nts.go.kr")
LAW_SITE = "law.go.kr"  # 인용하는 문장과 원문 주소는 법제처의 조문 페이지에서만 낸다

CITED, LOG_CLEAN, LOG_CAUGHT = "확인됨", "깨끗함", "걸림"
NO_AMENDMENT = "없음"
MARK_AMENDMENT_UNKNOWN = "시행 예정 개정 확인 못 함: 다시 확인할 항목"
MARK_AMENDMENT_DIFFERS = "시행 예정 개정이 연구와 검토에서 다름: 다시 확인할 항목"
MARK_DATE_DIFFERS = "시행일 표시 다름: 다시 확인할 항목"
MARK_REVISION_DIFFERS = "개정 표시가 연구와 검토에서 다름"
MARK_REVISION_UNKNOWN = "개정 표시 확인 못 함: 다시 확인할 항목"
MARK_OLD_SHAPE = "옛 양식의 판정 (전제와 개정 표시가 없던 때): 다시 돌려야 함"
# 12월 9일에 사용자가 정한 여섯 가지의 표시. 모두 주간 보고서의 다시 확인할 항목이다.
RECHECK = ": 다시 확인할 항목"
OUT_OF_PREMISE_START = "전제 밖: 그 대상의 법으로 판정함."


def out_of_premise_mark(tax=taxes.OVERSEAS):
    return f"{OUT_OF_PREMISE_START} 통과해도 {tax.rule_name} 규칙 문서에 올리지 않음"


MARK_OUT_OF_PREMISE = out_of_premise_mark()  # 해외주식 양도소득세의 표시
MARK_COMMON_CASE = "대상을 좁히지 않은 주장: 가장 흔한 경우로 판정함"
MARK_MAYBE_PAST = "지난 기준일 수 있음"
MARK_NOT_IN_LAW = "법에 없음 (규칙 문서에 올리지 않음)"
MARK_DIFFERENT_ARTICLES = "서로 다른 조문 인용: 개정 표시를 견주지 않음"
MARK_NOTHING_FORBIDS = "없다는 것이 근거: 직접 말하는 문장이 아니라 막는 조문이 없다는 것이 근거임"

VERDICT_FILE = taxes.OVERSEAS.verdict_file
INPUT_FILE = taxes.OVERSEAS.input_file


def is_official_url(url):
    """법제처(law.go.kr), 국세청(nts.go.kr)과 그 아래 주소만 근거로 친다."""
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    return any(host == site or host.endswith("." + site) for site in OFFICIAL_SITES)


def is_law_article_url(url):
    """인용의 원문 주소로 받는 것: 법제처(law.go.kr)의 페이지이고 PDF가 아닌 것."""
    if not is_official_url(url):
        return False
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if not (host == LAW_SITE or host.endswith("." + LAW_SITE)):
        return False
    return "pdf" not in (parts.path + "?" + parts.query).lower()


def read_revision(text):
    """조문 끝의 개정 표시를 견줄 수 있게 읽는다. 날짜만 본다 (꺾쇠, 띄어쓰기, 순서는 보지 않는다).

    '없음'은 조문에 개정 표시가 없다는 답이다. 적지 않았거나 읽을 수 없으면 None 이다.
    """
    text = text.strip() if isinstance(text, str) else ""
    days = set()
    for year, month, day in re.findall(r"(\d{4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", text):
        try:
            days.add(date(int(year), int(month), int(day)).isoformat())
        except ValueError:
            return None
    if days:
        return tuple(sorted(days))
    return (NO_AMENDMENT,) if text == NO_AMENDMENT else None


def first_article(text):
    """근거 조문 칸의 맨 앞에 적힌 조문을 (법 이름, 조, 조의 가지 번호)로 읽는다. 못 읽으면 None.

    항·호·목은 보지 않는다. 띄어쓰기는 견주지 않는다.
    """
    text = text if isinstance(text, str) else ""
    found = re.search(r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?", text)
    law = re.sub(r"\s+", "", text[: found.start()]) if found else ""
    return (law, found.group(1), found.group(2) or "") if law else None


def period_end_day(tax=taxes.OVERSEAS):
    """그 세금의 규칙 문서의 적용 기간이 끝나는 날. 값은 그 문서의 머리 표에만 적혀 있다."""
    return overseas_stock_tax.read_period(tax.rules_file)[1]


def read_date(text):
    """'2026-01-01' 모양만 날짜로 읽는다. 아니면 None."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text.strip()):
        return None
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def read_amendment(text):
    """시행 예정 개정 칸을 읽는다: '없음', '확인 못 함', 또는 '시행일 주소'.

    모양이 맞지 않거나 주소가 공식 자료가 아니면 '확인 못 함'으로 본다.
    """
    text = (text or "").strip() if isinstance(text, str) else ""
    if text == NO_AMENDMENT:
        return NO_AMENDMENT
    pieces = text.split()
    if len(pieces) == 2 and read_date(pieces[0]) and is_official_url(pieces[1]):
        return pieces[0] + " " + pieces[1]
    return UNKNOWN


def report_problems(report):
    """에이전트가 낸 판정이 정해진 모양인지 본다. 문제를 글로 돌려준다."""
    if not isinstance(report, dict):
        return ["판정이 정해진 모양이 아니다"]
    problems = [f"'{field}' 칸이 없다" for field in REPORT_FIELDS if field not in report]
    problems += [f"'{field}' 칸이 글이 아니다" for field in REPORT_FIELDS if not isinstance(report.get(field, ""), str)]
    if problems:
        return problems
    if not re.fullmatch(r"C\d+", report["번호"]):
        problems.append("번호가 C01 같은 모양이 아니다")
    if report["판정"] not in VERDICTS:
        problems.append("판정이 다섯 가지 가운데 하나가 아니다: " + report["판정"])
    return problems


def parse_report(answer):
    """에이전트의 답에서 판정(JSON 하나)을 꺼낸다. 모양이 틀리면 ValueError."""
    start, end = answer.find("{"), answer.rfind("}")
    if start < 0 or end < start:
        raise ValueError("답에 판정이 없다")
    try:
        report = json.loads(answer[start : end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"판정을 읽을 수 없다: {error}") from None
    problems = report_problems(report)
    if problems:
        raise ValueError("; ".join(problems))
    return {field: report[field].strip() for field in REPORT_FIELDS}


def side_verdict(side, report, citation):
    """한쪽(연구 또는 검토)의 판정. 인용이 확인되지 않았으면 '확인 못 함'으로 내린다."""
    verdict = report.get("판정")
    if verdict not in VERDICTS:
        return UNKNOWN, [f"{side} 판정이 정해진 모양이 아님"]
    if verdict in (UNKNOWN, WAITING):
        return verdict, []
    if not citation:
        return UNKNOWN, [f"{side} 인용 확인 전"]
    if citation.get("결과") != CITED:
        return UNKNOWN, [f"{side} 인용 확인 못 함: {citation.get('까닭', '')}".rstrip(": ")]
    return verdict, []


def _old_shape(report):
    """전제와 개정 표시를 묻기 전의 양식으로 낸 판정인지. 읽지 못한 답은 따로 다룬다."""
    return bool(report) and "읽지 못한 까닭" not in report and any(field not in report for field in NEW_FIELDS)


def _who(sides, entry):
    names = [f"사용자가 정함 {(entry.get(USER_KEY) or {}).get('정한 날', '')}".strip() if side == "사용자" else side for side in sides]
    return " (" + ", ".join(names) + ")"


def _says_none(text):
    """'없음'이라고 답했는지. "없음. 다만 …"처럼 없음이라고 답하고 말을 덧붙인 것도 없음으로 읽는다."""
    return re.match(NO_AMENDMENT + r"(\s|[.,;:(]|$)", text) is not None


def judgement_marks(entry, final, tax=taxes.OVERSEAS):
    """12월 9일에 더한 칸(대상, 판정한 경우, 근거의 종류, 법에 없는 부분)에서 나오는 표시.

    연구와 검토가 적은 것을 보고, 지난 판정처럼 칸이 없으면 사용자가 정해 준 것을 본다.
    한쪽이라도 적었으면 표시를 붙인다. 칸이 아예 없으면 아무 표시도 붙이지 않는다.
    """
    said = {field: [] for field in JUDGEMENT_FIELDS}
    for side, key in [("연구", "연구"), ("검토", "검토"), ("사용자", USER_KEY)]:
        source = entry.get(key) or {}
        for field in JUDGEMENT_FIELDS:
            if isinstance(source.get(field), str):
                said[field].append((side, source[field].strip()))
    marks = []

    def one_of(field, quiet, loud, mark, starts=False):
        hit = [side for side, text in said[field] if (text.startswith(loud) if starts else text == loud)]
        if hit and mark:
            marks.append(mark + _who(hit, entry) + RECHECK)
        for side, text in said[field]:
            if text != quiet and side not in hit:
                marks.append(f"'{field}' 칸을 읽지 못함 ({side})" + RECHECK)

    one_of("대상", IN_PREMISE, OUT_OF_PREMISE, out_of_premise_mark(tax))
    one_of("판정한 경우", AS_CLAIMED, COMMON_CASE, MARK_COMMON_CASE, starts=True)
    # "없다는 것이 근거"는 통과에만 붙인다 (사용자가 정함: 통과로 두고 표시를 붙인다).
    one_of("근거의 종류", DIRECT_SENTENCE, NOTHING_FORBIDS, MARK_NOTHING_FORBIDS if final == PASS else "")
    for side, text in said["법에 없는 부분"]:
        if text == "":
            marks.append(f"'법에 없는 부분' 칸을 읽지 못함 ({side})" + RECHECK)
        elif not _says_none(text):
            marks.append(f"{MARK_NOT_IN_LAW}: {text} ({side})" + RECHECK)
    return marks


def goes_to_rule_document(final, marks):
    """규칙 문서에 올릴 수 있는 주장인지. 통과했어도 전제 밖의 주장은 올리지 않는다."""
    return final == PASS and not any(mark.startswith(OUT_OF_PREMISE_START) for mark in marks)


def decide(entry, period_end=None, tax=taxes.OVERSEAS):
    """주장 하나의 입력으로 (최종 판정, 표시 목록)을 정한다.

    period_end 는 규칙 문서의 적용 기간이 끝나는 날이다. 주지 않으면 그 세금의 규칙 문서에서 읽는다.
    세금에 따라 달라지는 것은 그 날짜를 읽는 문서와 "전제 밖" 표시에 적는 규칙 문서의 이름뿐이다.
    """
    research, review, log = entry.get("연구"), entry.get("검토"), entry.get("실행 기록")
    if log == LOG_CAUGHT:
        return WAITING, ["실행 기록: 걸림"]
    marks = ["실행 기록: 깨끗함"] if log == LOG_CLEAN else []
    if _old_shape(research) or _old_shape(review):
        return WAITING, marks + [MARK_OLD_SHAPE]
    if not research:
        return WAITING, marks + ["연구 판정 없음"]
    research_verdict, research_marks = side_verdict("연구", research, entry.get("연구 인용"))
    marks += research_marks
    if not review:
        return WAITING, marks + ["검토 판정 없음"]
    review_verdict, review_marks = side_verdict("검토", review, entry.get("검토 인용"))
    marks += review_marks
    if log != LOG_CLEAN:
        return WAITING, marks + ["실행 기록 검사 없음"]
    sides = [("연구", research), ("검토", review)]
    if {research_verdict, review_verdict} == {PAST, FAIL}:
        # '지난 기준'과 '탈락'으로 갈리면 최종은 '탈락'이고, 지난 기준일 수 있다는 것과 그 날짜를 표시한다.
        side, report = sides[0] if research_verdict == PAST else sides[1]
        until = (report.get("언제까지 맞았는지") or "").strip()
        marks.append(f"{MARK_MAYBE_PAST}: {until or '언제까지인지 적지 않음'}{'까지' if until else ''} ({side})" + RECHECK)
        return FAIL, marks + judgement_marks(entry, FAIL, tax)
    if research_verdict != review_verdict:
        return WAITING, marks + ["연구와 검토의 판정이 다름"]

    if research_verdict == PAST:
        for side, report in sides:
            until = (report.get("언제까지 맞았는지") or "").strip()
            marks.append(f"지난 기준: {until}까지 ({side})" if until else f"지난 기준: 언제까지인지 적지 않음 ({side})")
    if research_verdict != PASS:
        return research_verdict, marks + judgement_marks(entry, research_verdict, tax)

    # 통과: (ㄱ) 2026년 거래에 적용되는 법과 (ㄴ) 그 시행일이 양쪽에서 확인돼야 한다.
    missing = []
    for side, report in sides:
        if (report.get("근거 조문") or "").strip() in ("", UNKNOWN):
            missing.append(f"{side}: 근거 조문 확인 못 함")
        if not is_law_article_url(report.get("원문 주소")):
            missing.append(f"{side}: 법제처 조문 페이지의 원문 주소 없음")
        if not read_date(report.get("조문의 시행일")):
            missing.append(f"{side}: 조문의 시행일 확인 못 함")
    if missing:
        return UNKNOWN, marks + missing

    # 시행일은 양쪽 모두 적용 기간이 끝나는 날보다 앞이어야 한다. 서로 달라도 통과는 막지 않는다.
    # (법제처는 법 전체의 판마다 시행일을 따로 보여 줘서 같은 조문도 연 페이지에 따라 날짜가 다르다.)
    period_end = period_end or period_end_day(tax)
    late = [f"{side}: 조문의 시행일이 적용 기간이 끝나는 날({period_end.isoformat()})보다 앞이 아님"
            for side, report in sides if read_date(report["조문의 시행일"]) >= period_end]  # fmt: skip
    if late:
        return UNKNOWN, marks + late

    # 조문 끝의 개정 표시: 양쪽이 다르면 판정 대기, 한쪽이라도 못 적었으면 표시를 붙인다.
    # 같은 조문을 인용했을 때만 견준다. 맨 앞에 적은 조문이 서로 다르면 판정 대기로 보내지 않고 표시만 붙인다.
    revisions = [read_revision(report.get("개정 표시")) for _, report in sides]
    if None not in revisions and revisions[0] != revisions[1]:
        articles = [first_article(report.get("근거 조문")) for _, report in sides]
        if None in articles or articles[0] == articles[1]:
            return WAITING, marks + [MARK_REVISION_DIFFERS]
        marks.append(MARK_DIFFERENT_ARTICLES + RECHECK)
    if read_date(research["조문의 시행일"]) != read_date(review["조문의 시행일"]):
        marks.append(MARK_DATE_DIFFERS)
    if None in revisions:
        marks.append(MARK_REVISION_UNKNOWN)

    # (ㄷ) 시행 예정 개정은 확인하지 못해도 통과시키되 표시를 붙인다.
    amendments = [read_amendment(report.get("시행 예정 개정")) for _, report in sides]
    if UNKNOWN in amendments:
        marks.append(MARK_AMENDMENT_UNKNOWN)
    elif amendments[0] != amendments[1]:
        marks.append(MARK_AMENDMENT_DIFFERS)
    elif amendments[0] != NO_AMENDMENT:
        marks.append("시행 예정 개정 있음: " + amendments[0])
    return PASS, marks + judgement_marks(entry, PASS, tax)


def _exceptions(research, review):
    """예외 칸: 연구와 검토가 적은 것을 둘 다 보여 준다. 판정은 바꾸지 않는다."""
    sides = [("연구", research.get("예외", "")), ("검토", review.get("예외", ""))]
    written = [(side, text.strip()) for side, text in sides if isinstance(text, str) and text.strip()]
    if len(written) == 2 and written[0][1] == written[1][1]:
        return written[0][1]
    return " / ".join(f"{side}: {text}" for side, text in written)


def _amendments(research, review):
    """시행 예정 개정 칸: 검토가 연구와 다르게 적었으면 둘 다 보여 준다. 판정과 표시는 바꾸지 않는다."""
    ours, theirs = [text.strip() if isinstance(text, str) else "" for text in (research.get("시행 예정 개정", ""), review.get("시행 예정 개정", ""))]
    if not theirs or ours == theirs:
        return ours
    return " / ".join(f"{side}: {text}" for side, text in [("연구", ours), ("검토", theirs)] if text)


def make_row(number, entry, tax=taxes.OVERSEAS):
    """판정 파일의 한 줄. 조문, 주소, 문장은 연구 에이전트가 낸 것을 적는다."""
    final, marks = decide(entry, tax=tax)
    research, review = entry.get("연구") or {}, entry.get("검토") or {}
    citation = entry.get("연구 인용") or {}
    return {
        "번호": number,
        "연구 판정": side_verdict("연구", research, entry.get("연구 인용"))[0] if research else "",
        "검토 판정": side_verdict("검토", review, entry.get("검토 인용"))[0] if review else "",
        "최종 판정": final,
        "근거 조문": research.get("근거 조문", ""),
        "원문 주소": research.get("원문 주소", ""),
        "인용한 문장": research.get("인용한 문장", ""),
        "조문의 시행일": research.get("조문의 시행일", ""),
        "개정 표시": research.get("개정 표시", ""),
        "원문을 확인한 날": citation.get("확인한 날", "") if citation.get("결과") == CITED else "",
        "시행 예정 개정": _amendments(research, review),
        "예외": _exceptions(research, review),
        "표시": "; ".join(marks),
    }


def _cell(value):
    return " ".join(str(value).split()).replace("|", "&#124;")


HEAD_TEMPLATE = """# 판정 — {name}

`wiki/claims/{key}.md`의 주장마다 연구 판정, 검토 판정, 최종 판정을 적는다.
이 파일은 `scripts/verdicts.py`가 쓴다. 손으로 고치지 않는다.

- 판정은 다섯 가지다: 통과, 탈락, 지난 기준, 판정 대기, 확인 못 함.
- 판정의 전제: {premise}. 이 전제에서 맞으면 통과이고, 예외가 있으면 판정은 그대로 두고 예외 칸에 적는다. 전제 안의 주장이 범위를 넘겨 전제 밖의 일까지 맞다고 분명히 말하면 탈락이다.
- 주장이 말하는 대상이 전제 밖이면({outside_examples} 등) 그 대상의 법으로 판정하고 "전제 밖" 표시를 붙인다. 전제 밖 주장은 통과해도 {rule_name} 규칙 문서에 올리지 않는다.
- 주장이 대상을 좁혀 말하지 않았으면 그 주장이 가리키는 가장 흔한 경우에 맞는지로 판정하고, 맞지 않는 경우는 예외 칸에 적는다.
- 연구와 검토가 '지난 기준'과 '탈락'으로 갈리면 최종 판정은 '탈락'이고 "지난 기준일 수 있음"과 그 날짜를 표시한다.
- 주장의 일부가 법에 없는 숫자나 사실이면 법으로 확인되는 부분만으로 판정하고 나머지는 "법에 없음"으로 적는다. 법에 없는 부분은 규칙 문서에 올리지 않는다.
- 근거가 "막는 조문이 없다"인 통과에는 "없다는 것이 근거" 표시를 붙인다.
- 위 다섯 줄의 표시와 "서로 다른 조문 인용" 표시는 사용자가 정했고 (2026-12-09), 모두 주간 보고서의 다시 확인할 항목이다. 표시 끝에 "사용자가 정함"이라고 적힌 것은 지난 판정에 그 칸이 없어 사용자가 주장 번호를 짚어 정해 준 것이다.
- 최종 판정은 스크립트가 정한다. 연구와 검토의 판정이 같고, 적용되는 법과 그 시행일이 확인돼야 통과다.
- 연구 판정과 검토 판정은 인용 확인을 거친 뒤의 판정이다. 인용한 문장이 원문 주소의 페이지에 없으면 '확인 못 함'이다. 인용은 법제처(law.go.kr)의 조문 페이지에서만 받는다. PDF와 국세청 자료는 인용 근거로 받지 않는다.
- 조문의 시행일은 양쪽 모두 규칙 문서의 적용 기간이 끝나는 날보다 앞이어야 한다. 서로 달라도 통과는 막지 않고 "시행일 표시 다름" 표시를 붙인다. 법제처는 법 전체의 판마다 시행일을 따로 보여 줘서 같은 조문도 연 페이지에 따라 날짜가 다르기 때문이다.
- 조문 끝의 개정 표시가 연구와 검토에서 다르면 '판정 대기'다. 한쪽이라도 적지 못했으면 통과시키되 표시를 붙인다. 개정 표시는 양쪽이 같은 조문을 인용했을 때만 견준다. 근거 조문 칸의 맨 앞에 적은 조문이 서로 다르면 판정 대기로 보내지 않고 "서로 다른 조문 인용" 표시만 붙인다.
- 조문, 주소, 문장, 시행일, 개정 표시는 연구 에이전트가 낸 것이다. 검토 에이전트가 낸 것은 입력 파일에 있다. 예외 칸에는 양쪽이 적은 것을 함께 적는다. 시행 예정 개정 칸에는 검토가 연구와 다르게 적었으면 둘 다 적는다.
- "옛 양식의 판정"이라는 표시가 붙은 줄은 전제와 개정 표시를 묻기 전에 받은 판정이다. 다시 돌리기 전에는 '판정 대기'다.
- 최종 판정이 '통과'가 아닌 주장으로는 규칙을 만들지 않는다.

"""


def head(tax=taxes.OVERSEAS):
    """판정 파일의 머리글. 세금에 따라 달라지는 것은 이름, 주장 표의 자리, 전제 문장, 전제 밖의 예시다."""
    return HEAD_TEMPLATE.format(name=tax.name, key=tax.key, premise=tax.premise, outside_examples=tax.outside_examples, rule_name=tax.rule_name)


HEAD = head()  # 해외주식 양도소득세의 머리글


def render(inputs, numbers=None, tax=taxes.OVERSEAS):
    """입력에서 판정 파일의 글 전체를 만든다."""
    if numbers is None:
        numbers = [row["번호"] for row in claims.read_claims(tax.claims_file.name)]
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + " --- |" * len(COLUMNS)]
    for number in numbers:
        row = make_row(number, inputs.get(number, {}), tax)
        lines.append("| " + " | ".join(_cell(row[column]) for column in COLUMNS) + " |")
    counts = count_finals(inputs, numbers, tax)
    tail = ["", "## 최종 판정별 개수", "", ", ".join(f"{verdict} {counts[verdict]}" for verdict in VERDICTS)]
    if no_pass_warning(counts):
        tail += ["", no_pass_warning(counts)]
    return head(tax) + "\n".join(lines + tail) + "\n"


def count_finals(inputs, numbers=None, tax=taxes.OVERSEAS):
    """최종 판정별 개수. 다섯 판정이 모두 들어 있고, 없는 판정은 0이다."""
    if numbers is None:
        numbers = [row["번호"] for row in claims.read_claims(tax.claims_file.name)]
    counts = {verdict: 0 for verdict in VERDICTS}
    for number in numbers:
        counts[decide(inputs.get(number, {}), tax=tax)[0]] += 1
    return counts


def no_pass_warning(counts):
    """통과가 0개면 경고 글을, 아니면 빈 글을 돌려준다."""
    if counts.get(PASS, 0) == 0:
        return "경고: 통과한 주장이 0개다. 규칙이 너무 좁거나 입력이 비었는지 확인한다."
    return ""


def load_inputs(path=None, tax=taxes.OVERSEAS):
    path = path or tax.input_file
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_inputs(inputs, path=None, tax=taxes.OVERSEAS):
    path = path or tax.input_file
    path.write_text(json.dumps(inputs, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def record(number, key, value, path=None):
    """주장 하나의 입력 한 칸을 적고 저장한다. 판정 파일은 따로 다시 쓴다."""
    if key not in ("연구", "연구 인용", "검토", "검토 인용", "실행 기록", USER_KEY, REVIEW_SETTING_KEY):
        raise ValueError("모르는 칸이다: " + key)
    inputs = load_inputs(path)
    inputs.setdefault(number, {})[key] = value
    save_inputs(inputs, path)
    return inputs


def write_verdict_file(inputs_path=None, verdict_path=None, numbers=None, tax=taxes.OVERSEAS):
    (verdict_path or tax.verdict_file).write_text(render(load_inputs(inputs_path, tax), numbers, tax), encoding="utf-8")


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    import sys

    for one_tax in taxes.TAXES:
        if not one_tax.claims_file.exists():
            continue
        write_verdict_file(tax=one_tax)
        print(f"판정 파일을 다시 썼다: {one_tax.verdict_file.name}")
        totals = count_finals(load_inputs(tax=one_tax), tax=one_tax)
        print("최종 판정별 개수: " + ", ".join(f"{verdict} {totals[verdict]}" for verdict in VERDICTS))
        if no_pass_warning(totals):
            print(no_pass_warning(totals), file=sys.stderr)
