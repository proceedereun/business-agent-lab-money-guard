"""검산용 값 표를 확인한다.

값이 채워진 사례는 값의 모양을 검사한다. 비어 있는 사례는 '건너뜀'으로 나온다.
양도소득세는 계산 스크립트(scripts/overseas_stock_tax.py)의 결과와 맞춰 본다. 취득세 대조는 순서 7번에서 붙인다.
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import expected_values as ev  # noqa: E402
import overseas_stock_tax  # noqa: E402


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
        self.assertIn("http", row[ev.LINK_COLUMN], f"사례 {case}에 출처 링크가 없다")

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
    def test_values_are_filled_in_by_user(self):
        rows = ev.read_table("home-acquisition-tax.md")
        self.assertEqual(len(rows), 3)
        columns = ["사례 내용 (계산에 넣은 값)", "사용자가 계산한 세액 (원)", ev.LINK_COLUMN]
        if not all(ev.is_filled(row, columns) for row in rows):
            self.skipTest("주택 취득세 검산용 값이 아직 비어 있다 (사례는 순서 7번에서 정한다)")


if __name__ == "__main__":
    unittest.main()
