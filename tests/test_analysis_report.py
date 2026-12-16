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
import home_acquisition_tax as home  # noqa: E402
import orchestrator as o  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import sample_person  # noqa: E402
import verdicts  # noqa: E402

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
        """금액 하나하나의 아래를 따로 본다: 근거의 줄마다 갈래가 있고, 주장과 조문의 줄마다 공식 자료의 주소가 있고, 금액마다 그런 줄이 하나는 있다."""
        kinds = [tax.VERIFIED, tax.ARTICLE, tax.USER, tax.UNCHECKED]
        shown = set()
        for case in "ABCDEF":
            block = self.front.split(f"사례 {case} (")[1].split(report.FENCE)[0]  # 제목의 줄은 "(사례 A)"라서 걸리지 않는다
            parts = block.split("\n- ")[1:]
            self.assertEqual([part.split(":")[0] for part in parts], [column.replace(" (원)", "") for column in tax.COLUMNS])
            for part in parts:
                amount, *lines = part.strip("\n").split("\n")
                with self.subTest(case=case, amount=amount.split(":")[0]):
                    linked = 0
                    for line in lines:
                        kind = line.strip()[1:].split("]")[0]
                        self.assertIn(kind, kinds)
                        shown.add(kind)
                        if kind in (tax.VERIFIED, tax.ARTICLE):
                            self.assertTrue(verdicts.is_official_url(line.split(" ")[-1]), line)
                            linked += 1
                    self.assertGreaterEqual(linked, 1, "공식 자료의 주소가 붙은 근거가 하나도 없다")
        self.assertEqual(shown, set(kinds))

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

    def test_the_overseas_part_did_not_change_when_the_home_tax_was_added(self):
        """2026-12-10의 분석 자료에 있던 사례 A~K의 글이 그대로 있다."""
        for case, answer in tax.answer_cases().items():
            self.assertEqual(self.front.count(tax.render_answer(case, answer)), 1)
        for one in report.judge():
            if one["행동"] == o.stub.HAND_OFF:
                self.assertEqual(self.back.count(one["답"]), 1)
            else:
                self.assertEqual(self.no_amount.count(f"- {one['인물']} (사례 {one['사례']}): {'; '.join(one['대기 항목'])}"), 1)


class HomeTaxPartTest(unittest.TestCase):
    """분석 자료의 주택 취득세 부분 (사용자가 정함, 2026-12-12).

    사례 L, M, N의 금액은 계산 스크립트에서 받아 넣는다. 사례 O, P는 "세무사에게 맡길 일"에, 사례 Q는 금액 없이 한 줄로 넣는다.
    """

    def setUp(self):
        self.text = report.render()
        self.head = self.text.split(report.FRONT_TITLE)[0]
        self.front, self.back = self.text.split(report.BACK_TITLE)
        self.front, self.no_amount = self.front.split(report.NO_AMOUNT_TITLE)
        self.people = sample_person.read_home_people()

    def test_the_title_and_the_second_line_name_both_taxes(self):
        lines = [line for line in self.text.splitlines() if line.strip()]
        for line in lines[:2]:
            self.assertIn("해외주식 양도소득세", line)
            self.assertIn("주택 취득세", line)
        self.assertTrue(lines[0].startswith("# 분석 자료"))

    def test_amounts_of_cases_l_m_n_are_the_output_of_the_tax_script(self):
        answers = home.answer_cases()
        self.assertEqual(sorted(answers), list("LMN"))
        for case, answer in answers.items():
            with self.subTest(case=case):
                self.assertEqual(self.front.count(home.render_answer(case, answer)), 1)
                self.assertNotIn(self.people[case], self.no_amount + self.back)

    def test_the_whole_screen_of_the_tax_script_is_in_the_file_piece_by_piece(self):
        import io
        from contextlib import redirect_stdout

        out = io.StringIO()
        with redirect_stdout(out):
            home.main([])
        pieces = out.getvalue().strip("\n").split("\n\n")
        self.assertEqual(len(pieces), 4)  # 머리글과 사례 셋
        self.assertEqual(self.head.count(pieces[0]), 1)
        for piece in pieces[1:]:
            self.assertEqual(self.front.count(piece), 1)

    def test_the_two_notices_kinds_and_marks_come_with_the_amounts(self):
        for notice in home.NOTICES:
            self.assertEqual(self.head.count(f"알림: {notice}"), 1)
        self.assertIn("규칙 문서의 검증 상태: 일부 검증", self.head.split("주택 취득세 계산")[1])
        for kind in [home.VERIFIED, home.USER, home.OUTSIDE]:
            self.assertIn(f"[{kind}]", self.front.split("사례 L (")[1])
        self.assertIn(f"표시: {home.OUTSIDE_MARK}", self.front)
        self.assertNotIn(home.LATE_MARK, self.front)  # 2026-12-14부터 이 표시가 붙은 사례가 없다 (규칙 문서의 「2026-12-13에 더한 확인」)

    def test_cases_o_and_p_are_in_the_back_part_without_an_amount(self):
        for case, word in [("O", "생애 처음"), ("P", "다주택")]:
            with self.subTest(case=case):
                self.assertEqual(self.back.count(f"### {self.people[case]} (사례 {case})"), 1)
                self.assertIn(f"넘기는 까닭: {word}", self.back)
                self.assertNotIn(self.people[case], self.front + self.no_amount)
        self.assertNotRegex(self.back, AMOUNT)

    def test_case_q_is_one_line_without_an_amount(self):
        lines = [line for line in self.text.splitlines() if self.people["Q"] in line]
        self.assertEqual(len(lines), 1)
        self.assertIn(lines[0], self.no_amount)
        self.assertIn("주택 취득세 대상이 아니라고 답함", lines[0])
        self.assertIn("판 것", lines[0])
        self.assertNotRegex(self.no_amount, AMOUNT)

    def test_the_home_observations_are_cases_o_p_q_and_say_who_wrote_them(self):
        seen = report.read_observations(report.HOME_OBSERVATIONS_FILE)
        self.assertEqual(sorted(seen), list("OPQ"))
        for case, one in seen.items():
            self.assertEqual(one[o.PERSON], self.people[case])
            self.assertEqual(list(one), o.FIELDS)
            self.assertEqual(one[o.HOME_CASE], "")
        import json

        note = json.loads(report.HOME_OBSERVATIONS_FILE.read_text(encoding="utf-8"))["설명"]
        self.assertIn("총괄 서브에이전트가 상황 글을 읽고 판단 스크립트에 넘긴 값 그대로다", note)  # 2026-12-12의 네 번째 실행 뒤로

    def test_the_counts_in_the_head_are_counted(self):
        for words in ["금액을 계산한 인물 9명", "금액을 내지 않는 인물 4명", "세무사에게 맡길 인물 4명"]:
            self.assertIn(words, self.head)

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
