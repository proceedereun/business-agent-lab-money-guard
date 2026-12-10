"""사례 G~K의 상황 글의 모양을 확인한다. 어떻게 답해야 하는지는 이 글에 없어야 한다."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sample_person  # noqa: E402

FILE = sample_person.SAMPLE_DIR / "overseas-stock-situations.md"


def situations():
    text = FILE.read_text(encoding="utf-8")
    found = re.findall(r"^## 사례 ([A-Z]) — (\S+)\n\n(.+?)\n(?=\n## |\Z)", text, flags=re.MULTILINE | re.DOTALL)
    return {case: (person, words.strip()) for case, person, words in found}


def required_cases():
    """사용자가 정한 사례 구성. 테스트만 이 표를 읽는다."""
    rows = sample_person.read_table(ROOT / "docs" / "requirements.md", "사례")
    return {row["사례"]: row for row in rows if "인물" in row}


class SituationsTest(unittest.TestCase):
    def setUp(self):
        self.found = situations()

    def test_five_cases_with_the_people_the_user_named(self):
        table = required_cases()
        self.assertEqual(sorted(self.found), ["G", "H", "I", "J", "K"])
        for case, (person, _) in self.found.items():
            with self.subTest(case=case):
                self.assertEqual(person, table[case]["인물"])

    def test_each_is_two_or_three_sentences(self):
        for case, (_, words) in self.found.items():
            with self.subTest(case=case):
                self.assertIn(len(re.findall(r"[.?]( |$)", words)), (2, 3))

    def test_does_not_say_how_to_answer(self):
        text = FILE.read_text(encoding="utf-8")
        for word in ["세무사", "확인 필요", "대상이 아니", "배당소득", "기대하는 답", "넘긴다", "넘김"]:
            with self.subTest(word=word):
                self.assertNotIn(word, text)

    def test_no_amounts_and_says_which_values_the_agent_chose(self):
        text = FILE.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"\d원|\d달러|\$\d")
        self.assertIn("에이전트가 정해 넣은 가상 값", text)
        self.assertIn("지어낸", text)


if __name__ == "__main__":
    unittest.main()
