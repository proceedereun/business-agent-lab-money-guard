"""분석 자료를 확인한다: 금액은 계산 스크립트의 출력 그대로이고, 사례 G~K에는 금액이 없다.

분석 자료는 scripts/analysis_report.py 가 쓴다. 손으로 쓰지 않는다.
기대하는 답은 사용자가 정한 사례 표(docs/requirements.md)에서 가져온다. 테스트만 그 표를 읽는다.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import analysis_report as report  # noqa: E402
import orchestrator as o  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import sample_person  # noqa: E402

AMOUNT = r"\d원|\d,\d{3}"  # 금액처럼 생긴 글


def case_table():
    rows = sample_person.read_table(ROOT / "docs" / "requirements.md", "사례")
    return {row["사례"]: row for row in rows if "기대하는 답" in row}


class AnalysisReportTest(unittest.TestCase):
    def setUp(self):
        self.text = report.render()
        self.front, self.back = self.text.split(report.BACK_TITLE)
        self.front, self.no_amount = self.front.split(report.NO_AMOUNT_TITLE)
        self.table = case_table()

    def test_the_file_in_the_repository_is_what_the_script_writes(self):
        self.assertEqual(report.ANALYSIS_FILE.read_text(encoding="utf-8"), self.text)

    def test_two_parts_in_order(self):
        self.assertLess(self.text.index(report.FRONT_TITLE), self.text.index(report.BACK_TITLE))
        self.assertEqual(self.text.count(report.FRONT_TITLE), 1)
        self.assertEqual(self.text.count(report.BACK_TITLE), 1)

    def test_the_state_of_the_rule_document_comes_first(self):
        head = self.text.split(report.FRONT_TITLE)[0]
        self.assertIn("규칙 문서의 검증 상태: 일부 검증", head)
        self.assertIn("지방소득세는 내지 않는다", head)

    def test_amounts_are_the_output_of_the_tax_script(self):
        answers = tax.answer_cases()
        self.assertEqual(sorted(answers), list("ABCDEF"))
        for case, answer in answers.items():
            with self.subTest(case=case):
                self.assertIn(tax.render_answer(case, answer), self.front)
                for column in tax.COLUMNS:
                    line = f"- {column.replace(' (원)', '')}: {tax._won(answer['금액'][column]['값'])}"
                    self.assertIn(line, self.front.split(f"사례 {case} (")[1])

    def test_every_amount_carries_kinds_of_basis_and_an_official_link(self):
        for kind in [tax.VERIFIED, tax.ARTICLE, tax.USER, tax.UNCHECKED]:
            self.assertIn(f"[{kind}]", self.front)
        self.assertIn("law.go.kr", self.front)

    def test_cases_g_to_k_have_no_amount(self):
        self.assertNotRegex(self.no_amount, AMOUNT)
        self.assertNotRegex(self.back, AMOUNT)
        for case in "GHIJK":
            with self.subTest(case=case):
                self.assertNotIn(self.table[case]["인물"], self.front)

    def test_cases_handed_to_a_tax_accountant_are_in_the_back_part(self):
        handed = [row["인물"] for row in self.table.values() if "세무사 확인 필요" in row["기대하는 답"]]
        self.assertEqual(len(handed), 2)
        for person in handed:
            with self.subTest(person=person):
                self.assertIn(person, self.back)
                self.assertNotIn(person, self.no_amount)
        for words in ["세무사 확인 필요", "넘기는 까닭: 증여", "넘기는 까닭: 주식 보상", "세무사에게 가져갈 것"]:
            self.assertIn(words, self.back)

    def test_other_cases_get_one_line_each_without_amount(self):
        others = [row["인물"] for case, row in self.table.items() if case in "IJK"]
        for person in others:
            with self.subTest(person=person):
                lines = [line for line in self.no_amount.splitlines() if person in line]
                self.assertEqual(len(lines), 1)
                self.assertNotIn(person, self.back)

    def test_which_part_a_case_goes_to_follows_the_action_the_script_chose(self):
        seen = report.read_observations()
        self.assertEqual(sorted(seen), list("GHIJK"))
        for case, one in seen.items():
            self.assertEqual(one[o.PERSON], self.table[case]["인물"])
            self.assertEqual(one[o.CASE], "")

    def test_never_tells_anyone_to_buy_or_sell(self):
        for words in ["매수하", "매도하세요", "사세요", "파세요", "사는 것이 좋", "파는 것이 좋", "추천"]:
            with self.subTest(words=words):
                self.assertNotIn(words, self.text)

    def test_script_does_not_read_the_answers_the_user_set(self):
        source = Path(report.__file__).read_text(encoding="utf-8")
        for word in ["expected", "requirements", "tests/"]:
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
