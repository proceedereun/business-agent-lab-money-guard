"""통과한 주장을 규칙 문서에 올리는 스크립트를 확인한다.

문턱 (사용자가 정함, 2026-12-10): 최종 판정이 '통과'이고 "전제 밖", "없다는 것이 근거",
"서로 다른 조문 인용", "법에 없음" 표시가 하나도 없는 주장만 올린다.
여기 줄들은 문턱을 보려고 지어낸 것이다. 실제 판정이 아니다.
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import claims  # noqa: E402
import rule_document as rd  # noqa: E402
import verdicts  # noqa: E402

URL = "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1"


def row(number="C91", final="통과", marks="실행 기록: 깨끗함", **changes):
    made = {
        "번호": number,
        "연구 판정": final,
        "검토 판정": final,
        "최종 판정": final,
        "근거 조문": "가상법 제1조 제1항",
        "원문 주소": URL,
        "인용한 문장": "지어낸 문장으로 문턱의 모양만 본다고 적어 둔 것이다.",
        "조문의 시행일": "2026-01-01",
        "개정 표시": "없음",
        "원문을 확인한 날": "2026-12-08",
        "시행 예정 개정": "없음",
        "예외": "없음",
        "표시": marks,
    }
    made.update(changes)
    return made


CLAIMS = [{"번호": "C91", "주장": "지어낸 주장 하나다."}, {"번호": "C92", "주장": "지어낸 주장 둘이다."}]


class ThresholdTest(unittest.TestCase):
    def test_plain_pass_goes_up(self):
        self.assertTrue(rd.over_the_threshold(row()))

    def test_only_a_pass_goes_up(self):
        for final in ["탈락", "지난 기준", "판정 대기", "확인 못 함", ""]:
            with self.subTest(final=final):
                self.assertFalse(rd.over_the_threshold(row(final=final)))

    def test_four_marks_keep_a_pass_out(self):
        marks = [
            verdicts.MARK_OUT_OF_PREMISE + " (검토)" + verdicts.RECHECK,
            verdicts.MARK_NOTHING_FORBIDS + " (검토)" + verdicts.RECHECK,
            verdicts.MARK_DIFFERENT_ARTICLES + verdicts.RECHECK,
            verdicts.MARK_NOT_IN_LAW + ": 지어낸 날수 (연구)" + verdicts.RECHECK,
        ]
        self.assertEqual(len(rd.KEEP_OUT), 4)
        for mark in marks:
            with self.subTest(mark=mark):
                self.assertFalse(rd.over_the_threshold(row(marks="실행 기록: 깨끗함; " + mark)))

    def test_other_marks_do_not_keep_a_pass_out(self):
        others = [verdicts.MARK_DATE_DIFFERS, verdicts.MARK_AMENDMENT_UNKNOWN, verdicts.MARK_COMMON_CASE + " (검토)" + verdicts.RECHECK]
        self.assertTrue(rd.over_the_threshold(row(marks="실행 기록: 깨끗함; " + "; ".join(others))))

    def test_selection_keeps_the_order_of_the_verdict_file(self):
        rows = [row("C92"), row("C93", final="탈락"), row("C91"), row("C94", marks=verdicts.MARK_OUT_OF_PREMISE)]
        self.assertEqual([one["번호"] for one in rd.select(rows)], ["C92", "C91"])


class SectionTest(unittest.TestCase):
    def setUp(self):
        marks = "실행 기록: 깨끗함; " + verdicts.MARK_DATE_DIFFERS
        self.text = rd.render_section([row("C91", marks=marks, 예외="지어낸 예외"), row("C92", final="탈락")], CLAIMS)

    def test_one_line_for_each_selected_claim_with_the_asked_columns(self):
        self.assertEqual(rd.COLUMNS, ["주장 번호", "규칙 글", "근거 조문", "법제처 주소", "원문을 확인한 날", "남아 있는 표시", "예외"])
        lines = [line for line in self.text.splitlines() if line.startswith("| C")]
        self.assertEqual(len(lines), 1)
        self.assertEqual(
            lines[0],
            f"| C91 | 지어낸 주장 하나다. | 가상법 제1조 제1항 | {URL} | 2026-12-08 | {verdicts.MARK_DATE_DIFFERS} | 지어낸 예외 |",
        )

    def test_rule_text_is_the_claim_text_and_nothing_else(self):
        self.assertIn("지어낸 주장 하나다.", self.text)
        self.assertNotIn("지어낸 주장 둘이다.", self.text)

    def test_no_marks_left_is_written_as_none(self):
        text = rd.render_section([row("C91")], CLAIMS)
        self.assertIn("| 2026-12-08 | 없음 | 없음 |", text)

    def test_claim_missing_from_the_claims_table_is_an_error(self):
        with self.assertRaises(ValueError):
            rd.render_section([row("C99")], CLAIMS)


class WriteTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "rules.md"

    def test_only_the_marked_place_is_rewritten(self):
        self.path.write_text(f"머리\n\n{rd.START}\n옛 글\n{rd.END}\n\n꼬리\n", encoding="utf-8")
        rd.write_rule_document([row("C91")], CLAIMS, self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("머리\n\n" + rd.START + "\n"))
        self.assertTrue(text.endswith(rd.END + "\n\n꼬리\n"))
        self.assertNotIn("옛 글", text)
        self.assertIn("| C91 |", text)

    def test_document_without_the_place_is_an_error(self):
        self.path.write_text("머리\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            rd.write_rule_document([row("C91")], CLAIMS, self.path)

    def test_states_in_the_claims_table_follow_the_final_verdicts(self):
        table = "글\n\n| 번호 | 주장 | 나온 곳 | 메모 | 검증 상태 |\n| --- | --- | --- | --- | --- |\n| C91 | 지어낸 주장 하나다. | 사용자가 넣음 |  | 검증 전 |\n| C92 | 지어낸 주장 둘이다. | 사용자가 넣음 | 메모 | 검증 전 |\n\n꼬리\n"
        self.path.write_text(table, encoding="utf-8")
        rd.write_claim_states([row("C91"), row("C92", final="판정 대기")], self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("| C91 | 지어낸 주장 하나다. | 사용자가 넣음 |  | 통과 |", text)
        self.assertIn("| C92 | 지어낸 주장 둘이다. | 사용자가 넣음 | 메모 | 판정 대기 |", text)
        self.assertTrue(text.startswith("글\n\n| 번호 |") and text.endswith("\n\n꼬리\n"))


class RealFilesTest(unittest.TestCase):
    def setUp(self):
        self.verdict_rows = claims.read_claims(verdicts.VERDICT_FILE.name)
        self.rule_text = rd.RULES_FILE.read_text(encoding="utf-8")

    def test_rule_document_holds_what_the_script_makes_from_the_verdict_file(self):
        section = rd.render_section(self.verdict_rows, claims.claim_texts())
        self.assertIn(rd.START + "\n" + section + rd.END, self.rule_text)

    def test_every_rule_has_a_law_page_and_the_day_it_was_checked(self):
        chosen = rd.select(self.verdict_rows)
        self.assertTrue(chosen)
        for one in chosen:
            with self.subTest(claim=one["번호"]):
                self.assertTrue(verdicts.is_law_article_url(one["원문 주소"]))
                self.assertTrue(verdicts.read_date(one["원문을 확인한 날"]))

    def test_claims_table_states_are_the_final_verdicts(self):
        finals = {one["번호"]: one["최종 판정"] for one in self.verdict_rows}
        for one in claims.read_claims():
            with self.subTest(claim=one["번호"]):
                self.assertEqual(one["검증 상태"], finals[one["번호"]])

    def test_script_names_no_claim_and_reads_no_answers(self):
        source = Path(rd.__file__).read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"C\d\d", source), [], "주장 번호를 손으로 적어 넣지 않는다")
        self.assertNotIn("expected", source)


if __name__ == "__main__":
    unittest.main()
