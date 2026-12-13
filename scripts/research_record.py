"""연구 에이전트가 낸 답을 판정의 입력 파일에 적고, 인용을 확인하고, 판정 파일을 다시 쓴다.

연구 에이전트는 Claude Code 안에서 부른다 (.claude/agents/researcher.md). 이 코드는 에이전트를
부르지 않는다. 에이전트가 낸 답 글을 받아 적기만 한다. 판정은 고치지 않는다.

주장 하나를 돌리는 순서:

1. 주장 글 뽑기:          python3 scripts/claims.py C03
2. Claude Code에서 `researcher` 에이전트에게 1의 출력(번호, 주장 글, 그 세금의 전제)만 그대로 준다.
3. 에이전트의 답을 글 파일로 저장한다 (저장소 밖이나 private/ 아래. 예: private/research-logs/C03.txt).
4. 연구 판정 적기 + 인용 확인: python3 scripts/research_record.py C03 private/research-logs/C03.txt
   (답을 파일 대신 표준 입력으로 주려면 파일 자리에 - 를 적는다.)
5. 검토 + 실행 기록 검사 + 검토의 인용 확인 + 최종 판정: python3 scripts/codex_review.py C03
6. 판정 보기:             wiki/claims/<세금>-verdicts.md 의 C03 줄

하는 일:
- 답 끝의 JSON을 verdicts.parse_report 로 읽어 입력 파일의 "연구"에 적는다.
- citations.check_report 로 주소를 직접 열어 인용한 문장이 있는지 보고 "연구 인용"에 적는다.
- 그 주장의 지난 "검토", "검토 인용", "실행 기록", "검토 설정"은 지운다. 지난 연구 판정을 보고 한 검토이기 때문이다.
  지난 판정에 붙여 둔 "사용자가 정함"도 지운다. 새 판정은 그 칸을 스스로 적어 온다.
- 답을 읽을 수 없으면(JSON이 없거나 모양이 틀리거나 다른 번호) 판정을 비워 두고 까닭을 적는다.
  그 주장의 연구 판정은 '확인 못 함'이 된다.
- 답 원문은 private/research-logs/ 에 둔다. 커밋하지 않는다.

쓰는 법: python3 scripts/research_record.py <번호> <답 파일 | ->
"""

import sys
from datetime import date, datetime
from pathlib import Path

import citations
import claims
import taxes
import verdicts

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "private" / "research-logs"
USAGE = "쓰는 법: python3 scripts/research_record.py <번호> <답 파일 | ->"


def record_research(number, answer, today, stamp=None, fetch=citations.fetch,
                    inputs_path=None, verdict_path=None, log_dir=None, numbers=None, tax=taxes.OVERSEAS):  # fmt: skip
    """연구 에이전트의 답 하나를 적는다. today 는 '2026-12-08' 모양의 글이다."""
    log_dir = log_dir or LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = stamp or datetime.now().strftime("%Y%m%dT%H%M%S")
    (log_dir / f"{number}-{stamp}.research.txt").write_text(answer, encoding="utf-8")

    inputs = verdicts.load_inputs(inputs_path, tax)
    entry = inputs.setdefault(number, {})
    for key in ("연구", "연구 인용", "검토", "검토 인용", "실행 기록", verdicts.REVIEW_SETTING_KEY, verdicts.USER_KEY):
        entry.pop(key, None)
    try:
        report = verdicts.parse_report(answer)
        if report["번호"] != number:
            raise ValueError("다른 주장의 번호가 적혀 있다")
        entry["연구"] = report
        entry["연구 인용"] = citations.check_report(report, today, fetch=fetch)
    except ValueError as error:
        entry["연구"] = {"번호": number, "판정": "", "읽지 못한 까닭": str(error)}
    verdicts.save_inputs(inputs, inputs_path, tax)
    verdicts.write_verdict_file(inputs_path, verdict_path, numbers, tax)

    citation = entry.get("연구 인용") or {}
    return {
        "번호": number,
        "연구 판정": verdicts.side_verdict("연구", entry["연구"], entry.get("연구 인용"))[0],
        "연구 인용": citation.get("결과", ""),
        "까닭": citation.get("까닭", "") or entry["연구"].get("읽지 못한 까닭", ""),
        "최종 판정": verdicts.decide(entry, tax=tax)[0],
    }


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    if len(sys.argv) != 3:
        sys.exit(USAGE)
    wanted, source = sys.argv[1], sys.argv[2]
    try:
        its_tax, _ = claims.find(wanted)
    except ValueError as error:
        sys.exit(str(error))
    if source == "-":
        text = sys.stdin.read()
    else:
        try:
            text = Path(source).read_text(encoding="utf-8")
        except OSError as error:
            sys.exit(f"답 파일을 읽을 수 없다: {source} ({type(error).__name__})")
    print(record_research(wanted, text, date.today().isoformat(), tax=its_tax))
