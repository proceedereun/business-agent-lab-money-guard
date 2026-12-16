"""검산용 값 표를 확인한다.

값이 채워진 사례는 값의 모양을 검사한다.
양도소득세는 계산 스크립트(scripts/overseas_stock_tax.py)의 결과와 맞춰 본다. 검산용 값이 비어 있는 사례가 있으면
그 테스트는 '건너뜀'으로 나온다. 지금은 사례 A~F가 모두 채워져 있어 건너뛰는 것이 없다.
취득세도 계산 스크립트(scripts/home_acquisition_tax.py)의 결과와 맞춰 본다. 취득세 쪽에는 '건너뜀'이 없다:
표에 빈 칸이 있거나 스크립트가 금액을 내지 않으면(근거나 링크가 빠졌을 때 등) 테스트가 실패한다 (2026-12-10에 바꿈).
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import expected_values as ev  # noqa: E402
import home_acquisition_tax  # noqa: E402
import overseas_stock_tax  # noqa: E402
import verdicts  # noqa: E402


class ReadAmountTest(unittest.TestCase):
    """표의 글자를 수로 읽는 법. 검산용 값이 아닌, 모양만 같은 임의의 수로 본다."""

    def test_commas(self):
        self.assertEqual(ev.to_amount("1,234,567"), Decimal("1234567"))

    def test_negative(self):
        self.assertEqual(ev.to_amount("-1,234,567"), Decimal("-1234567"))

    def test_negative_with_long_minus_sign(self):
        self.assertEqual(ev.to_amount("\u22121,234,567"), Decimal("-1234567"))

    def test_decimal_point_is_kept_exactly(self):
        self.assertEqual(ev.to_amount("123,456.7"), Decimal("123456.7"))

    def test_zero(self):
        self.assertEqual(ev.to_amount("0"), Decimal("0"))

    def test_blank_or_text_is_not_a_number(self):
        self.assertIsNone(ev.to_amount(""))
        self.assertIsNone(ev.to_amount("모름"))


class OverseasStockExpectedValuesTest(unittest.TestCase):
    def setUp(self):
        self.rows = ev.read_overseas()

    def test_table_has_cases_a_to_f(self):
        self.assertEqual(list(self.rows), ev.OVERSEAS_CASES)

    def test_table_has_payable_tax_column_right_after_computed_tax(self):
        header = list(self.rows["A"])
        self.assertEqual(header.index(ev.PAYABLE_COLUMN), header.index("산출세액 (원)") + 1)

    def test_payable_tax_is_filled_for_every_case(self):
        for case, row in self.rows.items():
            with self.subTest(case=case):
                self.assertIn(ev.PAYABLE_COLUMN, row)
                self.assertTrue(row[ev.PAYABLE_COLUMN], f"사례 {case}의 납부할 세액이 비어 있다")

    def check_case(self, case):
        row = self.rows[case]
        if not ev.overseas_is_filled(row):
            self.skipTest(f"사례 {case}의 검산용 값이 아직 비어 있다 (사용자가 채운다)")
        amounts = {column: ev.to_amount(row[column]) for column in ev.OVERSEAS_AMOUNTS}
        for column, amount in amounts.items():
            self.assertIsNotNone(amount, f"사례 {case}의 {column} 칸이 수가 아니다")
        self.assertGreaterEqual(amounts["과세표준 (원)"], 0)
        self.assertGreaterEqual(amounts["산출세액 (원)"], 0)
        links = row[ev.LINK_COLUMN].split()
        self.assertTrue(links, f"사례 {case}에 출처 링크가 없다")
        for link in links:
            self.assertTrue(verdicts.is_official_url(link), f"사례 {case}의 출처가 법제처나 국세청의 주소가 아니다")

    def test_case_a(self):
        self.check_case("A")

    def test_case_b(self):
        self.check_case("B")

    def test_case_c(self):
        self.check_case("C")

    def test_case_d(self):
        self.check_case("D")

    def test_case_e(self):
        self.check_case("E")

    def test_case_f(self):
        self.check_case("F")

    def test_case_d_can_check_first_in_first_out(self):
        row = self.rows["D"]
        if not ev.overseas_is_filled(row):
            self.skipTest("사례 D의 검산용 값이 아직 비어 있다 (사용자가 채운다)")
        self.assertEqual(ev.KEY_COLUMN["D"], "양도소득금액 (원)")
        self.assertEqual(ev.to_amount(row["산출세액 (원)"]), 0)
        self.assertGreater(ev.to_amount(row["양도소득금액 (원)"]), 0)

    def test_script_results_match_expected_values(self):
        """여섯 사례의 네 칸이 스크립트 결과와 같은지 본다. 사례 D는 양도소득금액으로 선입선출이 가려진다."""
        results = overseas_stock_tax.compute_cases()
        for case in ev.OVERSEAS_CASES:
            row = self.rows[case]
            if not ev.overseas_is_filled(row):
                self.skipTest(f"사례 {case}의 검산용 값이 아직 비어 있다 (사용자가 채운다)")
            self.assertEqual(results[case]["인물"], row["인물"])
            for column in ev.OVERSEAS_AMOUNTS + [ev.PAYABLE_COLUMN]:
                with self.subTest(case=case, column=column):
                    expected, got = ev.to_amount(row[column]), results[case][column]
                    self.assertEqual(
                        got, expected, f"사례 {case} {column}: 스크립트 {got}, 검산 값 {expected}, 차이 {got - expected}"
                    )


class HomeAcquisitionExpectedValuesTest(unittest.TestCase):
    """주택 취득세의 검산용 값 표 (사례 L, M, N). 사용자가 2026-12-10에 정한 값이다.

    여기서는 표의 모양만 본다. 값이 맞는지 따지지 않는다 (더하거나 곱해 보지 않는다).
    """

    def setUp(self):
        self.rows = ev.read_home()

    def test_table_has_cases_l_m_n(self):
        self.assertEqual(list(self.rows), ev.HOME_CASES)

    def test_table_has_the_columns_the_user_set(self):
        self.assertEqual(list(self.rows["L"]), ["사례", "취득가액 (원)", "전용면적 (㎡)", ev.HOME_RATE_COLUMN, *ev.HOME_AMOUNTS[:3], ev.HOME_EXEMPT_COLUMN, ev.HOME_TOTAL_COLUMN, ev.LINK_COLUMN])

    def test_every_case_is_filled_and_reads_as_numbers(self):
        for case, row in self.rows.items():
            with self.subTest(case=case):
                self.assertTrue(ev.home_is_filled(row), f"사례 {case}에 빈 칸이 있다")
                for column in ["취득가액 (원)", "전용면적 (㎡)", *ev.HOME_AMOUNTS]:
                    self.assertIsNotNone(ev.to_amount(row[column]), f"사례 {case}의 {column} 칸이 수가 아니다")
                    self.assertGreaterEqual(ev.to_amount(row[column]), 0)
                self.assertIsNotNone(ev.to_rate(row[ev.HOME_RATE_COLUMN]), f"사례 {case}의 세율 칸을 읽지 못했다")
                self.assertIn(row[ev.HOME_EXEMPT_COLUMN], ev.HOME_EXEMPT_VALUES)
                self.assertTrue(row[ev.LINK_COLUMN].startswith("https://www.law.go.kr/"), f"사례 {case}의 출처가 법제처 주소가 아니다")

    def test_the_file_says_where_the_values_came_from_and_how_the_rate_of_case_m_was_set(self):
        text = (ev.EXPECTED_DIR / ev.HOME_FILE).read_text(encoding="utf-8")
        for piece in ["사용자가 2026-12-10에 정한 값", "위택스 「지방세 미리계산」", "저장소 밖의 Claude가 2026-12-13에 공식 사이트 화면에서 읽음 (사용자가 전함)", "사람이 직접 확인한 것은 아니다", "소수점 다섯째 자리를 반올림", "조문은 두 가지로 읽히고", "사용자가 정한 방식"]:
            with self.subTest(piece=piece):
                self.assertIn(piece, text)

    def test_script_results_match_expected_values(self):
        """세 사례의 세율, 네 금액, 비과세 여부가 스크립트 결과와 같은지 본다.

        스크립트는 규칙 문서에 근거가 모두 이어져 있을 때만 금액을 낸다. 금액을 내지 않으면 이 테스트는 실패한다.
        """
        answers = home_acquisition_tax.answer_cases()
        for case in ev.HOME_CASES:
            row, amounts = self.rows[case], answers[case]["금액"]
            with self.subTest(case=case, column=ev.HOME_RATE_COLUMN):
                self.assertEqual(amounts[home_acquisition_tax.RATE]["값"], ev.to_rate(row[ev.HOME_RATE_COLUMN]))
            with self.subTest(case=case, column=ev.HOME_EXEMPT_COLUMN):
                self.assertEqual(answers[case][home_acquisition_tax.EXEMPT], row[ev.HOME_EXEMPT_COLUMN])
            for column in ev.HOME_AMOUNTS:
                with self.subTest(case=case, column=column):
                    got = amounts[column]["값"]
                    got = Decimal("0") if got is None else got  # 비과세는 합계에 0으로 넣는다 (사용자가 정함)
                    expected = ev.to_amount(row[column])
                    self.assertEqual(got, expected, f"사례 {case} {column}: 스크립트 {got}, 검산 값 {expected}, 차이 {got - expected}")


class ReadRateTest(unittest.TestCase):
    """세율 칸의 글자를 수로 읽는 법. 검산용 값이 아닌 임의의 수로 본다."""

    def test_percent_is_read_exactly(self):
        self.assertEqual(ev.to_rate("2%"), Decimal("0.02"))
        self.assertEqual(ev.to_rate("2.75%"), Decimal("0.0275"))

    def test_blank_or_text_is_not_a_rate(self):
        for text in ["", "2", "모름%", "비과세"]:
            self.assertIsNone(ev.to_rate(text))


if __name__ == "__main__":
    unittest.main()
