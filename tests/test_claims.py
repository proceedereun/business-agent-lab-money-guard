"""모아 둔 주장 표의 모양을 확인한다. 주장이 맞는지는 여기서 보지 않는다."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import claims  # noqa: E402

SOURCE = re.compile(r"\[영상 \d+ \d+:\d\d\]\(https://www\.youtube\.com/watch\?v=[\w-]+&t=\d+s\)")


class OverseasStockClaimsTest(unittest.TestCase):
    def setUp(self):
        self.rows = claims.read_claims()

    def test_there_are_about_twenty_claims(self):
        self.assertGreaterEqual(len(self.rows), 20)

    def test_numbers_are_unique(self):
        numbers = [row["번호"] for row in self.rows]
        self.assertEqual(len(numbers), len(set(numbers)))

    def test_every_claim_has_a_link_with_a_time(self):
        for row in self.rows:
            with self.subTest(claim=row["번호"]):
                self.assertTrue(row["주장"])
                self.assertTrue(SOURCE.search(row["나온 곳"]), "영상 링크와 시각이 없다")

    def test_no_claim_is_marked_verified_yet(self):
        for row in self.rows:
            with self.subTest(claim=row["번호"]):
                self.assertEqual(row["검증 상태"], "검증 전")

    def test_user_has_chosen_three_wrong_claims(self):
        chosen = claims.chosen_wrong_claims(self.rows)
        if not chosen:
            self.skipTest("틀린 주장 3개를 아직 고르지 않았다 (사용자가 고른다)")
        self.assertEqual(len(chosen), 3)


if __name__ == "__main__":
    unittest.main()
