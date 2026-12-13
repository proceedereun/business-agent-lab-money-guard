"""분석 자료를 쓴다: 두 세금의 가상 인물.
해외주식 양도소득세는 여섯(사례 A~F)과 다섯(사례 G~K), 주택 취득세는 셋(사례 L~N)과 셋(사례 O~Q)이다.

앞부분은 "직접 챙길 일", 뒷부분은 "세무사에게 맡길 일"이다.

- 금액은 계산 스크립트(overseas_stock_tax.py, home_acquisition_tax.py)가 낸 글을 그대로 옮긴다.
  이 코드는 금액을 만들거나 고치지 않는다. 취득세는 계산 스크립트를 돌렸을 때 화면에 나오는 글을 받아 머리글과 사례로 나눠 싣는다.
- 사례 G~K와 O~Q는 관찰 파일(wiki/reports/ 의 …-observations.json)의 관찰을 판단 스크립트(orchestrator.py)에
  넘겨 받은 행동과 글을 옮긴다. 어느 부분에 실을지는 스크립트가 고른 행동으로 정한다. 사례 글자로 정하지 않는다.
- 모델을 부르지 않는다. 사용자가 정해 둔 답은 읽지 않는다.
- 파일 이름은 해외주식 양도소득세만 다루던 때의 것 그대로다 (다른 파일들이 이 이름을 가리킨다).

쓰는 법: python3 scripts/analysis_report.py   (wiki/reports/overseas-stock-analysis.md 를 다시 쓴다)
"""

import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import home_acquisition_tax as home
import orchestrator
import orchestrator_stub as stub
import overseas_stock_tax as tax

REPORTS = Path(__file__).resolve().parent.parent / "wiki" / "reports"
ANALYSIS_FILE = REPORTS / "overseas-stock-analysis.md"
OBSERVATIONS_FILE = REPORTS / "overseas-stock-observations.json"
HOME_OBSERVATIONS_FILE = REPORTS / "home-acquisition-observations.json"  # 사례 O, P, Q. 2026-12-12에 에이전트가 적어 넣었다
OVERSEAS_NAME, HOME_NAME = orchestrator.OVERSEAS_TAX, orchestrator.HOME_TAX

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


def home_screen(rules_file=None):
    """취득세 계산 스크립트를 돌렸을 때 화면에 나오는 글을 (머리글, {사례 글자: 그 사례의 글}) 로 나눠 돌려준다. 글자는 고치지 않는다."""
    out = io.StringIO()
    with redirect_stdout(out):
        home.main([], rules_file=rules_file)
    header, *cases = out.getvalue().strip("\n").split("\n\n")
    answers = home.answer_cases(rules_file=rules_file)  # 잠겨 있으면 여기서 멈춘다. 금액 없는 분석 자료를 쓰지 않는다
    blocks = {case: block for case in sorted(answers) for block in cases if block.startswith(f"사례 {case} (")}
    if sorted(blocks) != sorted(answers) or len(cases) != len(answers):
        raise ValueError("취득세 계산 스크립트의 출력을 사례로 나누지 못했다")
    return header, {case: {"인물": answers[case]["인물"], "글": blocks[case]} for case in blocks}


def render(rules_file=None, observations=None, home_rules_file=None, home_observations=None):
    answers = tax.answer_cases(rules_file=rules_file)
    home_header, home_cases = home_screen(home_rules_file)
    home_observations = read_observations(HOME_OBSERVATIONS_FILE) if home_observations is None else home_observations
    judged = judge(observations, rules_file) + [
        {"사례": case, "인물": seen[orchestrator.PERSON], **{key: value for key, value in zip(("행동", "답", "대기 항목"), _decided(seen, home_rules_file))}}
        for case, seen in sorted(home_observations.items())
    ]
    handed = [one for one in judged if one["행동"] == stub.HAND_OFF]
    others = [one for one in judged if one["행동"] != stub.HAND_OFF]
    lines = [
        f"# 분석 자료 — {OVERSEAS_NAME}와 {HOME_NAME}",
        "",
        f"이 파일은 `scripts/analysis_report.py`가 쓴다. 손으로 고치지 않는다. 두 세금({OVERSEAS_NAME}, {HOME_NAME})의 가상 인물을 다룬다. 인물과 거래, 취득, 금액은 모두 지어낸 것이다.",
        "",
        f"**{OVERSEAS_NAME}** — 계산 스크립트가 답의 머리에 붙이는 글:",
        "",
        *_block("\n".join(tax.render_header(rules_file))),
        f"**{HOME_NAME}** — 계산 스크립트가 답의 머리에 붙이는 글:",
        "",
        *_block(home_header),
        f"- 금액을 계산한 인물 {len(answers) + len(home_cases)}명({OVERSEAS_NAME} {len(answers)}명, {HOME_NAME} {len(home_cases)}명)은 앞부분에 있다. 금액은 계산 스크립트가 낸 글 그대로다.",
        f"- 금액을 내지 않는 인물 {len(others)}명은 앞부분의 끝에 한 줄씩 있다.",
        f"- 세무사에게 맡길 인물 {len(handed)}명은 뒷부분에 있다.",
        "",
        FRONT_TITLE,
        "",
    ]
    for case in sorted(answers):
        lines += [f"### {answers[case]['인물']} (사례 {case}) — {OVERSEAS_NAME}", "", *_block(tax.render_answer(case, answers[case]))]
    for case in sorted(home_cases):
        lines += [f"### {home_cases[case]['인물']} (사례 {case}) — {HOME_NAME}", "", *_block(home_cases[case]["글"])]
    lines += [NO_AMOUNT_TITLE, "", "물은 세금으로 계산하지 않는 사례다. 금액은 없다.", ""]
    for one in others:
        notes = "; ".join(one["대기 항목"]) or one["행동"]
        lines.append(f"- {one['인물']} (사례 {one['사례']}): {notes}")
    lines += ["", BACK_TITLE, "", "계산으로 답이 정해지지 않아 계산하지 않은 사례다. 넘기는 까닭과 세무사에게 가져갈 것을 적는다. 금액은 없다.", ""]
    for one in handed:
        lines += [f"### {one['인물']} (사례 {one['사례']})", "", *_block(one["답"])]
    return "\n".join(lines).rstrip("\n") + "\n"


def _decided(seen, home_rules_file=None):
    """취득세의 관찰 하나를 판단 스크립트에 넘겨 (마지막 행동, 답, 대기 항목) 을 받는다."""
    result = orchestrator.decide(seen, home_rules_file=home_rules_file)
    return result["행동"][-1][0], result["답"], result["주간 보고서"]


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    ANALYSIS_FILE.write_text(render(), encoding="utf-8")
    print(f"다시 썼다: {ANALYSIS_FILE.name}")
