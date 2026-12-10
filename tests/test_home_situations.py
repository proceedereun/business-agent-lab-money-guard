"""주택 취득세 사례 L~Q의 상황 글과 사례 L~N의 표의 모양을 확인한다.

인물과 값은 사용자가 2026-12-10에 정한 구성이다 (DECISIONS.md). 어떻게 답해야 하는지는 이 글에 없어야 한다.
이 표에는 세율과 세액을 적지 않는다.
"""

import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import expected_values as ev  # noqa: E402
import sample_person  # noqa: E402

FILE = sample_person.SAMPLE_DIR / sample_person.HOME_FILE
# 사용자가 정한 구성 (2026-12-10): 사례 글자와 인물
PEOPLE = {"L": "이도현", "M": "신예린", "N": "남궁석", "O": "배소윤", "P": "임재현", "Q": "권나래"}
# 사용자가 정한 구성 (2026-12-10): 계산하는 사례의 잔금을 치른 날, 취득가액, 전용면적
GIVEN = {
    "L": ("2026-03-20", "450,000,000", "59"),
    "M": ("2026-06-15", "680,000,000", "84"),
    "N": ("2026-09-10", "1,200,000,000", "114"),
}
COLUMNS = ["사례", "인물", "잔금을 치른 날", "취득가액 (원)", "전용면적 (㎡)", "지역", "취득 방식", "취득 뒤 주택 수"]


def situations():
    text = FILE.read_text(encoding="utf-8")
    found = re.findall(r"^## 사례 ([A-Z]) — (\S+)\n\n(.+?)\n(?=\n## |\Z)", text, flags=re.MULTILINE | re.DOTALL)
    return {case: (person, words.strip()) for case, person, words in found}


class HomeSituationsTest(unittest.TestCase):
    def setUp(self):
        self.text = FILE.read_text(encoding="utf-8")
        self.found = situations()

    def test_six_cases_with_the_people_the_user_named(self):
        self.assertEqual({case: person for case, (person, _) in self.found.items()}, PEOPLE)
        self.assertEqual(sample_person.read_situation_people(FILE), PEOPLE)

    def test_each_is_two_to_four_sentences_and_ends_with_a_question(self):
        for case, (_, words) in self.found.items():
            with self.subTest(case=case):
                self.assertIn(len(re.findall(r"[.?]( |$)", words)), (2, 3, 4))
                self.assertTrue(words.endswith("알고 싶습니다."))

    def test_does_not_say_how_to_answer(self):
        for word in ["세무사", "확인 필요", "취득세가 아니", "대상이 아니", "기대하는 답", "넘긴다", "넘김", "비과세", "세율", "지방교육세", "농어촌특별세", "감면", "중과"]:
            with self.subTest(word=word):
                self.assertNotIn(word, self.text)

    def test_says_the_people_are_made_up_and_which_words_the_agent_chose(self):
        self.assertIn("지어낸", self.text)
        self.assertIn("에이전트가 정해 넣은", self.text)

    def test_cases_to_calculate_say_the_values_the_user_gave(self):
        for case, (day, price, area) in GIVEN.items():
            words = self.found[case][1]
            year, month, date_ = (int(piece) for piece in day.split("-"))
            with self.subTest(case=case):
                self.assertIn(f"{year}년 {month}월 {date_}일", words)
                self.assertIn(f"{price}원", words)
                self.assertIn(f"{area}㎡", words)

    def test_the_other_cases_carry_no_amount_and_no_date(self):
        for case in ("O", "P", "Q"):
            with self.subTest(case=case):
                self.assertNotRegex(self.found[case][1], r"\d원|\d월|\d일|㎡")


class HomePurchaseTableTest(unittest.TestCase):
    def setUp(self):
        self.rows = sample_person.read_table(FILE, "사례")
        self.purchases = sample_person.read_home_purchases()

    def test_table_has_the_columns_the_user_listed_and_nothing_about_tax(self):
        self.assertEqual(list(self.rows[0]), COLUMNS)
        for column in COLUMNS:
            self.assertNotIn("세", column.replace("세대", ""))

    def test_three_cases_with_the_values_the_user_gave(self):
        self.assertEqual([row["사례"] for row in self.rows], list(GIVEN))
        for row in self.rows:
            with self.subTest(case=row["사례"]):
                self.assertEqual(row["인물"], PEOPLE[row["사례"]])
                self.assertEqual((row["잔금을 치른 날"], row["취득가액 (원)"], row["전용면적 (㎡)"]), GIVEN[row["사례"]])
                self.assertEqual((row["지역"], row["취득 방식"], row["취득 뒤 주택 수"]), ("수도권 도시지역", "매매", "1"))

    def test_the_reader_gives_numbers_without_changing_them(self):
        self.assertEqual([one["case"] for one in self.purchases], list(GIVEN))
        first = self.purchases[0]
        self.assertEqual((first["person"], first["date"], first["price"], first["area"]), ("이도현", "2026-03-20", Decimal("450000000"), Decimal("59")))
        self.assertEqual((first["region"], first["how"], first["homes_after"]), ("수도권 도시지역", "매매", 1))

    def test_the_table_and_the_values_to_check_against_are_about_the_same_purchases(self):
        """상황 표의 취득가액과 전용면적이 검산용 값 표의 같은 칸과 같은 글자인지 본다. 세액은 견주지 않는다."""
        expected = ev.read_home()
        self.assertEqual(list(expected), [row["사례"] for row in self.rows])
        for row in self.rows:
            with self.subTest(case=row["사례"]):
                self.assertEqual(row["취득가액 (원)"], expected[row["사례"]]["취득가액 (원)"])
                self.assertEqual(row["전용면적 (㎡)"], expected[row["사례"]]["전용면적 (㎡)"])

    def test_the_reader_does_not_read_the_values_to_check_against(self):
        source = Path(sample_person.__file__).read_text(encoding="utf-8")
        self.assertNotIn("expected", source)


if __name__ == "__main__":
    unittest.main()
