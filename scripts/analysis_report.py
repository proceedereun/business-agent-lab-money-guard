"""분석 자료를 쓴다: 가상 인물 여섯(사례 A~F)과 다섯(사례 G~K).

앞부분은 "직접 챙길 일", 뒷부분은 "세무사에게 맡길 일"이다.

- 금액은 계산 스크립트(overseas_stock_tax.py)가 낸 글을 그대로 옮긴다. 이 코드는 금액을 만들거나 고치지 않는다.
- 사례 G~K는 관찰 파일(wiki/reports/overseas-stock-observations.json)의 관찰을 판단 스크립트(orchestrator.py)에
  넘겨 받은 행동과 글을 옮긴다. 어느 부분에 실을지는 스크립트가 고른 행동으로 정한다. 사례 글자로 정하지 않는다.
- 모델을 부르지 않는다. 사용자가 정해 둔 답은 읽지 않는다.

쓰는 법: python3 scripts/analysis_report.py   (wiki/reports/overseas-stock-analysis.md 를 다시 쓴다)
"""

import json
from pathlib import Path

import orchestrator
import orchestrator_stub as stub
import overseas_stock_tax as tax

REPORTS = Path(__file__).resolve().parent.parent / "wiki" / "reports"
ANALYSIS_FILE = REPORTS / "overseas-stock-analysis.md"
OBSERVATIONS_FILE = REPORTS / "overseas-stock-observations.json"

FRONT_TITLE = "## 앞부분 — 직접 챙길 일"
NO_AMOUNT_TITLE = "### 금액을 내지 않는 사례"
BACK_TITLE = "## 뒷부분 — 세무사에게 맡길 일"
FENCE = "```"


def read_observations(path=None):
    """{사례 글자: 관찰} 을 돌려준다."""
    return json.loads(Path(path or OBSERVATIONS_FILE).read_text(encoding="utf-8"))["관찰"]


def judge(observations=None, rules_file=None):
    """관찰마다 판단 스크립트가 고른 마지막 행동, 답, 대기 항목을 돌려준다."""
    observations = read_observations() if observations is None else observations
    judged = []
    for case in sorted(observations):
        result = orchestrator.decide(observations[case], rules_file)
        judged.append(
            {
                "사례": case,
                "인물": observations[case][orchestrator.PERSON],
                "행동": result["행동"][-1][0],
                "답": result["답"],
                "대기 항목": result["주간 보고서"],
            }
        )
    return judged


def _block(text):
    return [FENCE + "text", text, FENCE, ""]


def render(rules_file=None, observations=None):
    answers = tax.answer_cases(rules_file=rules_file)
    judged = judge(observations, rules_file)
    handed = [one for one in judged if one["행동"] == stub.HAND_OFF]
    others = [one for one in judged if one["행동"] != stub.HAND_OFF]
    lines = [
        "# 분석 자료 — 해외주식 양도소득세",
        "",
        "이 파일은 `scripts/analysis_report.py`가 쓴다. 손으로 고치지 않는다. 인물과 거래, 금액은 모두 지어낸 것이다.",
        "",
        *_block("\n".join(tax.render_header(rules_file))),
        f"- 금액을 계산한 인물 {len(answers)}명은 앞부분에 있다. 금액은 계산 스크립트가 낸 글 그대로다.",
        f"- 금액을 내지 않는 인물 {len(others)}명은 앞부분의 끝에 한 줄씩 있다.",
        f"- 세무사에게 맡길 인물 {len(handed)}명은 뒷부분에 있다.",
        "",
        FRONT_TITLE,
        "",
    ]
    for case in sorted(answers):
        lines += [f"### {answers[case]['인물']} (사례 {case})", "", *_block(tax.render_answer(case, answers[case]))]
    lines += [NO_AMOUNT_TITLE, "", "이 세금으로 계산하지 않는 사례다. 금액은 없다.", ""]
    for one in others:
        notes = "; ".join(one["대기 항목"]) or one["행동"]
        lines.append(f"- {one['인물']} (사례 {one['사례']}): {notes}")
    lines += ["", BACK_TITLE, "", "계산으로 답이 정해지지 않아 계산하지 않은 사례다. 넘기는 까닭과 세무사에게 가져갈 것을 적는다. 금액은 없다.", ""]
    for one in handed:
        lines += [f"### {one['인물']} (사례 {one['사례']})", "", *_block(one["답"])]
    return "\n".join(lines).rstrip("\n") + "\n"


if __name__ == "__main__":
    ANALYSIS_FILE.write_text(render(), encoding="utf-8")
    print(f"다시 썼다: {ANALYSIS_FILE.name}")
