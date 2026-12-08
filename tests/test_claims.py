"""모아 둔 주장 표의 모양을 확인한다. 주장이 맞는지는 여기서 보지 않는다."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSWER_FILE = ROOT / "tests" / "expected" / "wrong-claims.md"
sys.path.insert(0, str(ROOT / "scripts"))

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

    def test_every_claim_says_where_it_came_from(self):
        for row in self.rows:
            with self.subTest(claim=row["번호"]):
                self.assertTrue(row["주장"])
                came_from = row["나온 곳"]
                self.assertTrue(
                    SOURCE.search(came_from) or came_from == "사용자가 넣음",
                    "영상 링크와 시각도, \"사용자가 넣음\"도 없다",
                )

    def test_no_claim_is_marked_verified_yet(self):
        for row in self.rows:
            with self.subTest(claim=row["번호"]):
                self.assertEqual(row["검증 상태"], "검증 전")

    def test_claims_table_does_not_say_which_claims_are_wrong(self):
        text = (claims.CLAIMS_DIR / claims.OVERSEAS_FILE).read_text(encoding="utf-8")
        for word in ["틀린", "후보", "tests/expected"]:
            self.assertNotIn(word, text)
        self.assertEqual(list(self.rows[0]), ["번호", "주장", "나온 곳", "메모", "검증 상태"])


class ClaimTextsForAgentsTest(unittest.TestCase):
    """에이전트에게는 번호와 주장 글만 준다."""

    def setUp(self):
        self.rows = claims.read_claims()
        self.texts = claims.claim_texts()

    def test_only_number_and_claim(self):
        self.assertEqual(len(self.texts), len(self.rows))
        for text, row in zip(self.texts, self.rows):
            with self.subTest(claim=row["번호"]):
                self.assertEqual(text, {"번호": row["번호"], "주장": row["주장"]})

    def test_request_has_no_source_and_no_memo(self):
        for text, row in zip(self.texts, self.rows):
            with self.subTest(claim=row["번호"]):
                request = claims.request_text(text)
                self.assertEqual(request, f"번호: {row['번호']}\n주장: {row['주장']}")
                for leak in ["http", "영상", "불분명", "사용자가 넣음", "검증 전"]:
                    if leak not in row["주장"]:
                        self.assertNotIn(leak, request)

    def test_running_the_script_prints_only_number_and_claim(self):
        import subprocess

        script = str(ROOT / "scripts" / "claims.py")
        printed = subprocess.run([sys.executable, script], capture_output=True, text=True, check=True).stdout
        lines = [line for line in printed.splitlines() if line]
        self.assertEqual(len(lines), 2 * len(self.rows))
        for line in lines:
            self.assertRegex(line, r"^(번호: C\d+|주장: .+)$")
        self.assertNotIn("youtube", printed)
        one = subprocess.run([sys.executable, script, "C03"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(one.strip(), claims.request_text(self.texts[2]))


class WrongClaimsAnswerTest(unittest.TestCase):
    """답 파일은 테스트만 읽는다. scripts/ 의 코드는 이 파일을 읽지 않는다."""

    def setUp(self):
        text = ANSWER_FILE.read_text(encoding="utf-8")
        self.answers = re.findall(r"^- (C\d+)\s*$", text, flags=re.MULTILINE)
        self.numbers = [row["번호"] for row in claims.read_claims()]

    def test_answer_file_has_three_different_numbers(self):
        self.assertEqual(len(self.answers), 3)
        self.assertEqual(len(set(self.answers)), 3)

    def test_every_answer_is_in_the_claims_table(self):
        for number in self.answers:
            with self.subTest(claim=number):
                self.assertIn(number, self.numbers)

    def test_scripts_do_not_read_the_answer_file(self):
        for script in (ROOT / "scripts").glob("*.py"):
            with self.subTest(script=script.name):
                self.assertNotIn("wrong-claims", script.read_text(encoding="utf-8"))

    def test_none_of_the_three_passes_verification(self):
        self.skipTest("검증 판정이 아직 없다 (순서 5번에서 판정이 생기면 붙인다, 제안서 기준 2)")


if __name__ == "__main__":
    unittest.main()
