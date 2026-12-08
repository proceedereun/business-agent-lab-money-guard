"""주장마다 연구 판정과 검토 판정을 받아 최종 판정을 정하고 판정 파일을 쓴다.

최종 판정은 모델이 아니라 이 코드가 정한다. 같은 입력이면 같은 결과가 나온다.
규칙은 STATUS.md 의 「5-2에서 지킬 조건」이다.

- 입력: wiki/claims/overseas-stock-capital-gains-verdict-inputs.json
  (연구·검토 에이전트가 낸 판정, 인용 확인 결과, 실행 기록 검사 결과)
- 출력: wiki/claims/overseas-stock-capital-gains-verdicts.md (사람이 읽는 표)

판정 파일은 손으로 고치지 않는다. 입력을 고치고 `python3 scripts/verdicts.py` 로 다시 쓴다.
사용자가 정해 둔 답은 이 코드가 읽지 않는다.
"""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import claims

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
    "원문을 확인한 날",
    "시행 예정 개정",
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
]

OFFICIAL_SITES = ("law.go.kr", "nts.go.kr")

CITED, LOG_CLEAN, LOG_CAUGHT = "확인됨", "깨끗함", "걸림"
NO_AMENDMENT = "없음"
MARK_AMENDMENT_UNKNOWN = "시행 예정 개정 확인 못 함: 다시 확인할 항목"
MARK_AMENDMENT_DIFFERS = "시행 예정 개정이 연구와 검토에서 다름: 다시 확인할 항목"

VERDICT_FILE = claims.CLAIMS_DIR / "overseas-stock-capital-gains-verdicts.md"
INPUT_FILE = claims.CLAIMS_DIR / "overseas-stock-capital-gains-verdict-inputs.json"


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


def decide(entry):
    """주장 하나의 입력으로 (최종 판정, 표시 목록)을 정한다."""
    research, review, log = entry.get("연구"), entry.get("검토"), entry.get("실행 기록")
    if log == LOG_CAUGHT:
        return WAITING, ["실행 기록: 걸림"]
    marks = ["실행 기록: 깨끗함"] if log == LOG_CLEAN else []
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
    if research_verdict != review_verdict:
        return WAITING, marks + ["연구와 검토의 판정이 다름"]

    sides = [("연구", research), ("검토", review)]
    if research_verdict == PAST:
        for side, report in sides:
            until = (report.get("언제까지 맞았는지") or "").strip()
            marks.append(f"지난 기준: {until}까지 ({side})" if until else f"지난 기준: 언제까지인지 적지 않음 ({side})")
    if research_verdict != PASS:
        return research_verdict, marks

    # 통과: (ㄱ) 2026년 거래에 적용되는 법과 (ㄴ) 그 시행일이 양쪽에서 확인돼야 한다.
    missing = []
    for side, report in sides:
        if (report.get("근거 조문") or "").strip() in ("", UNKNOWN):
            missing.append(f"{side}: 근거 조문 확인 못 함")
        if not is_official_url(report.get("원문 주소")):
            missing.append(f"{side}: 공식 자료의 원문 주소 없음")
        if not read_date(report.get("조문의 시행일")):
            missing.append(f"{side}: 조문의 시행일 확인 못 함")
    if missing:
        return UNKNOWN, marks + missing
    if read_date(research["조문의 시행일"]) != read_date(review["조문의 시행일"]):
        return WAITING, marks + ["조문의 시행일이 연구와 검토에서 다름"]

    # (ㄷ) 시행 예정 개정은 확인하지 못해도 통과시키되 표시를 붙인다.
    amendments = [read_amendment(report.get("시행 예정 개정")) for _, report in sides]
    if UNKNOWN in amendments:
        marks.append(MARK_AMENDMENT_UNKNOWN)
    elif amendments[0] != amendments[1]:
        marks.append(MARK_AMENDMENT_DIFFERS)
    elif amendments[0] != NO_AMENDMENT:
        marks.append("시행 예정 개정 있음: " + amendments[0])
    return PASS, marks


def make_row(number, entry):
    """판정 파일의 한 줄. 조문, 주소, 문장은 연구 에이전트가 낸 것을 적는다."""
    final, marks = decide(entry)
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
        "원문을 확인한 날": citation.get("확인한 날", "") if citation.get("결과") == CITED else "",
        "시행 예정 개정": research.get("시행 예정 개정", ""),
        "표시": "; ".join(marks),
    }


def _cell(value):
    return " ".join(str(value).split()).replace("|", "&#124;")


HEAD = """# 판정 — 해외주식 양도소득세

`wiki/claims/overseas-stock-capital-gains.md`의 주장마다 연구 판정, 검토 판정, 최종 판정을 적는다.
이 파일은 `scripts/verdicts.py`가 쓴다. 손으로 고치지 않는다.

- 판정은 다섯 가지다: 통과, 탈락, 지난 기준, 판정 대기, 확인 못 함.
- 최종 판정은 스크립트가 정한다. 연구와 검토의 판정이 같고, 적용되는 법과 그 시행일이 확인돼야 통과다.
- 연구 판정과 검토 판정은 인용 확인을 거친 뒤의 판정이다. 인용한 문장이 원문 주소의 페이지에 없으면 '확인 못 함'이다.
- 조문, 주소, 문장은 연구 에이전트가 낸 것이다. 검토 에이전트가 낸 것은 입력 파일에 있다.
- 최종 판정이 '통과'가 아닌 주장으로는 규칙을 만들지 않는다.

"""


def render(inputs, numbers=None):
    """입력에서 판정 파일의 글 전체를 만든다."""
    if numbers is None:
        numbers = [row["번호"] for row in claims.read_claims()]
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + " --- |" * len(COLUMNS)]
    for number in numbers:
        row = make_row(number, inputs.get(number, {}))
        lines.append("| " + " | ".join(_cell(row[column]) for column in COLUMNS) + " |")
    return HEAD + "\n".join(lines) + "\n"


def load_inputs(path=None):
    path = path or INPUT_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_inputs(inputs, path=None):
    path = path or INPUT_FILE
    path.write_text(json.dumps(inputs, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def record(number, key, value, path=None):
    """주장 하나의 입력 한 칸을 적고 저장한다. 판정 파일은 따로 다시 쓴다."""
    if key not in ("연구", "연구 인용", "검토", "검토 인용", "실행 기록"):
        raise ValueError("모르는 칸이다: " + key)
    inputs = load_inputs(path)
    inputs.setdefault(number, {})[key] = value
    save_inputs(inputs, path)
    return inputs


def write_verdict_file(inputs_path=None, verdict_path=None, numbers=None):
    (verdict_path or VERDICT_FILE).write_text(render(load_inputs(inputs_path), numbers), encoding="utf-8")


if __name__ == "__main__":
    write_verdict_file()
    print(f"판정 파일을 다시 썼다: {VERDICT_FILE.name}")
