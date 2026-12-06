"""검산용 값 표가 읽히는지 확인한다.

세액을 맞춰 보는 테스트는 계산 스크립트가 생기는 순서 5번(양도소득세)과 7번(취득세)에서 붙인다.
값이 비어 있으면 '건너뜀'으로 나온다. '통과'로 나오지 않는다.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from expected_values import is_filled, read_expected  # noqa: E402

FILES = ["overseas-stock-capital-gains.md", "home-acquisition-tax.md"]


class ExpectedValuesTest(unittest.TestCase):
    def test_each_table_has_three_case_rows(self):
        for name in FILES:
            with self.subTest(file=name):
                self.assertEqual([row["case"] for row in read_expected(name)], [1, 2, 3])

    def test_overseas_stock_values_are_filled_in_by_user(self):
        if not is_filled(read_expected(FILES[0])):
            self.skipTest("해외주식 양도소득세 검산용 값이 아직 비어 있다 (사용자가 채운다)")

    def test_home_acquisition_values_are_filled_in_by_user(self):
        if not is_filled(read_expected(FILES[1])):
            self.skipTest("주택 취득세 검산용 값이 아직 비어 있다 (사용자가 채운다)")


if __name__ == "__main__":
    unittest.main()
