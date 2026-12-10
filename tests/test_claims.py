"""모아 둔 주장 표의 모양을 확인한다. 주장이 맞는지는 여기서 보지 않는다."""

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSWER_FILE = ROOT / "tests" / "expected" / "wrong-claims.md"
LOG_CHECK_SCRIPT = "codex_review.py"  # 실행 기록 검사의 금지 글자 목록이 있는 파일
sys.path.insert(0, str(ROOT / "scripts"))

import claims  # noqa: E402
import taxes  # noqa: E402
import verdicts  # noqa: E402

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
                    SOURCE.search(came_from) or came_from in ("사용자가 넣음", "계산 단계에서 에이전트가 만든 주장"),
                    "영상 링크와 시각도, \"사용자가 넣음\"도 없다",
                )

    def test_state_is_one_of_the_five_verdicts(self):
        """검증 상태 칸은 스크립트가 최종 판정으로 채운다 (12월 10일). 판정과 같은지는 test_rule_document.py 가 본다."""
        for row in self.rows:
            with self.subTest(claim=row["번호"]):
                self.assertIn(row["검증 상태"], verdicts.VERDICTS)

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
                self.assertEqual(
                    request,
                    f"번호: {row['번호']}\n주장: {row['주장']}\n전제: {taxes.OVERSEAS.premise}.\n"
                    f"예외의 예: {taxes.OVERSEAS.exception_example}\n전제 밖의 예: {taxes.OVERSEAS.outside_examples}",
                )
                for leak in ["http", "영상", "불분명", "사용자가 넣음", "검증 전"]:
                    if leak not in row["주장"]:
                        self.assertNotIn(leak, request)

    def test_running_the_script_prints_only_number_and_claim(self):
        import subprocess

        script = str(ROOT / "scripts" / "claims.py")
        printed = subprocess.run([sys.executable, script], capture_output=True, text=True, check=True).stdout
        lines = [line for line in printed.splitlines() if line]
        every = sum(len(claims.claim_texts(tax.claims_file.name)) for tax in taxes.TAXES if tax.claims_file.exists())
        self.assertEqual(len(lines), 5 * every)
        for line in lines:
            self.assertRegex(line, r"^(번호: C\d+|주장: .+|전제: .+|예외의 예: .+|전제 밖의 예: .+)$")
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
        """scripts/ 의 코드에는 답 파일의 이름이 없어야 한다. codex_review.py 한 파일만 예외다.

        예외의 까닭 (사용자가 승인함, 2026-12-08): 그 파일에는 검토 에이전트의 실행 기록에
        있으면 안 되는 글자의 목록이 있다. 답 파일을 읽으려 했는지 기록에서 찾으려면
        그 이름을 알아야 한다. 그 파일도 답 파일을 열거나 읽는 코드는 없어야 한다
        (아래 test_the_one_exception_only_lists_the_name).
        """
        for script in (ROOT / "scripts").glob("*.py"):
            if script.name == LOG_CHECK_SCRIPT:
                continue
            with self.subTest(script=script.name):
                self.assertNotIn("wrong-claims", script.read_text(encoding="utf-8"))

    def test_the_one_exception_only_lists_the_name(self):
        """codex_review.py 에서 답 폴더·답 파일의 이름은 금지 글자 목록을 돌려주는 함수에만 있다.

        그 함수는 목록을 돌려주기만 하고 파일을 열거나 읽지 않는다. 다른 자리의 코드나 글에
        그 이름이 있으면 실패한다 (설명 글은 뺀다).
        """
        tree = ast.parse((ROOT / "scripts" / LOG_CHECK_SCRIPT).read_text(encoding="utf-8"))
        listing = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "forbidden_words"]
        self.assertEqual(len(listing), 1)
        allowed = {id(node) for node in ast.walk(listing[0])}
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(node) is not None:
                docstrings.add(id(node.body[0].value))
        named = 0
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                if any(word in node.value.casefold() for word in ["wrong-claims", "expected"]):
                    named += 1
                    self.assertIn(id(node), allowed, f"{node.lineno}번째 줄: 금지 글자 목록 밖에 답의 이름이 있다")
        self.assertEqual(named, 2)  # 답 폴더 이름 하나, 답 파일 이름 하나
        # 목록을 돌려주는 함수는 파일을 열거나 읽지 않는다: 부르는 것은 str() 뿐이다.
        calls = [node for node in ast.walk(listing[0]) if isinstance(node, ast.Call)]
        for call in calls:
            self.assertIsInstance(call.func, ast.Name)
            self.assertEqual(call.func.id, "str")

    def test_none_of_the_three_passes_verification(self):
        """사용자가 정한 틀린 주장 3개는 최종 판정이 '통과'여서는 안 된다 (제안서 기준 2).

        최종 판정은 판정의 입력 파일에서 verdicts.decide 로 다시 낸다. 실패해도 어느 주장인지는
        적지 않고 몇 개가 통과했는지만 적는다. 답 파일의 내용이 테스트 출력으로 새지 않게 한다.
        """
        inputs = verdicts.load_inputs()
        passed = sum(1 for number in self.answers if verdicts.decide(inputs.get(number, {}))[0] == verdicts.PASS)
        self.assertEqual(passed, 0, f"틀린 주장 3개 가운데 {passed}개가 통과했다")

    def test_at_least_one_claim_passes_verification(self):
        """통과가 1개 이상이어야 한다. 모두 떨어뜨리면 위 테스트는 검증 없이도 통과하기 때문이다."""
        counts = verdicts.count_finals(verdicts.load_inputs(), self.numbers)
        self.assertGreaterEqual(counts[verdicts.PASS], 1)


if __name__ == "__main__":
    unittest.main()
