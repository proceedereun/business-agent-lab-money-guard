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
        printed = subprocess.run([sys.executable, script], capture_output=True, text=True, encoding="utf-8", check=True).stdout
        lines = [line for line in printed.splitlines() if line]
        every = sum(len(claims.claim_texts(tax.claims_file.name)) for tax in taxes.TAXES if tax.claims_file.exists())
        self.assertEqual(len(lines), 5 * every)
        for line in lines:
            self.assertRegex(line, r"^(번호: C\d+|주장: .+|전제: .+|예외의 예: .+|전제 밖의 예: .+)$")
        self.assertNotIn("youtube", printed)
        one = subprocess.run([sys.executable, script, "C03"], capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.assertEqual(one.strip(), claims.request_text(self.texts[2]))


DECIDED = (verdicts.FAIL, verdicts.PAST)  # 검증해서 통과시키지 않은 최종 판정 둘
AGENT_VERDICTS = (verdicts.PASS, verdicts.FAIL, verdicts.PAST, verdicts.UNKNOWN)  # 에이전트가 고르는 판정 넷


def wrong_claim_problems(answers, inputs, verdict_rows):
    """틀린 주장들이 판정을 실제로 받았고 통과하지 못했는지 본다. 문제를 글로 돌려준다.

    - 입력 파일에 연구 에이전트가 낸 판정과 검토 에이전트가 낸 판정이 있어야 한다.
    - 판정 파일에 그 주장의 줄이 있고, 최종 판정 칸이 다섯 판정 가운데 하나이며
      입력에서 다시 낸 최종 판정과 같아야 한다.
    - 최종 판정이 '통과'여서는 안 된다.
    - 최종 판정이 '탈락'이나 '지난 기준'이어야 한다. '판정 대기'와 '확인 못 함'은 아직 정하지 못한 것이지
      검증해서 떨어뜨린 것이 아니다 (연구와 검토가 갈림, 인용 확인 전, 실행 기록에 걸림. 2026-12-16).

    판정 기록이 없는 주장은 '판정 대기'가 되어 통과하지 못한 것으로 세어진다. 그것을 검증해서
    떨어뜨린 것으로 치지 않으려고 기록이 있는지를 따로 본다 (2026-12-13).
    글에는 몇 개인지만 넣고 주장 번호는 넣지 않는다. 답 파일의 내용이 테스트 출력으로 새지 않게 한다.
    """
    rows = {row.get("번호"): row for row in verdict_rows}
    total = len(answers)
    no_research = no_review = no_final = passed = undecided = 0
    for number in answers:
        entry = inputs.get(number) or {}
        if (entry.get("연구") or {}).get("판정") not in AGENT_VERDICTS:
            no_research += 1
        if (entry.get("검토") or {}).get("판정") not in AGENT_VERDICTS:
            no_review += 1
        final = verdicts.decide(entry)[0]
        written = (rows.get(number) or {}).get("최종 판정")
        if written not in verdicts.VERDICTS or written != final:
            no_final += 1
        if final == verdicts.PASS or written == verdicts.PASS:
            passed += 1
        elif final not in DECIDED:
            undecided += 1
    problems = []
    if no_research:
        problems.append(f"틀린 주장 {total}개 가운데 {no_research}개에 연구 판정이 없다")
    if no_review:
        problems.append(f"틀린 주장 {total}개 가운데 {no_review}개에 검토 판정이 없다")
    if no_final:
        problems.append(f"틀린 주장 {total}개 가운데 {no_final}개는 판정 파일에 최종 판정이 없거나 입력에서 다시 낸 것과 다르다")
    if passed:
        problems.append(f"틀린 주장 {total}개 가운데 {passed}개가 통과했다")
    if undecided:
        problems.append(f"틀린 주장 {total}개 가운데 {undecided}개는 탈락도 지난 기준도 아니다 (아직 정하지 못했다)")
    return problems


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

        셋 각각에 연구 판정, 검토 판정, 최종 판정이 실제로 있는지도 본다 (2026-12-13).
        최종 판정은 판정의 입력 파일에서 verdicts.decide 로 다시 낸다. 실패해도 어느 주장인지는
        적지 않고 몇 개인지만 적는다. 답 파일의 내용이 테스트 출력으로 새지 않게 한다.
        """
        problems = wrong_claim_problems(self.answers, verdicts.load_inputs(), claims.read_claims(verdicts.VERDICT_FILE.name))
        self.assertEqual(problems, [])

    def test_at_least_one_claim_passes_verification(self):
        """통과가 1개 이상이어야 한다. 모두 떨어뜨리면 위 테스트는 검증 없이도 통과하기 때문이다."""
        counts = verdicts.count_finals(verdicts.load_inputs(), self.numbers)
        self.assertGreaterEqual(counts[verdicts.PASS], 1)


class WrongClaimsCheckTest(unittest.TestCase):
    """틀린 주장을 보는 검사 자체를 가짜 자료로 본다 (2026-12-13). 진짜 판정 파일과 답 파일은 쓰지 않는다.

    판정 기록이 없는 주장은 최종 판정이 '판정 대기'라서 "통과하지 못했다"로 세어진다.
    기록이 없어서 통과하지 못한 것을 검증해서 떨어뜨린 것처럼 지나가게 두면 안 된다.
    """

    FAKE = ["C901", "C902", "C903"]  # 주장 표에 없는 가짜 번호

    def _entry(self, verdict=verdicts.FAIL):
        report = {field: "" for field in verdicts.REPORT_FIELDS}
        report["판정"] = verdict
        cited = {"결과": verdicts.CITED, "까닭": "", "확인한 날": "2026-01-01"}
        return {"연구": dict(report), "검토": dict(report), "연구 인용": dict(cited), "검토 인용": dict(cited), "실행 기록": verdicts.LOG_CLEAN}

    def _rows(self, inputs, numbers):
        return [verdicts.make_row(number, inputs.get(number, {})) for number in numbers]

    def test_fake_claims_with_every_record_have_no_problem(self):
        inputs = {number: self._entry() for number in self.FAKE}
        self.assertEqual(wrong_claim_problems(self.FAKE, inputs, self._rows(inputs, self.FAKE)), [])

    def test_no_records_at_all_is_a_problem(self):
        problems = wrong_claim_problems(self.FAKE, {}, [])
        self.assertTrue(problems, "판정 기록이 하나도 없는데 문제가 없다고 나왔다")

    def test_a_missing_research_verdict_is_a_problem(self):
        inputs = {number: self._entry() for number in self.FAKE}
        del inputs["C902"]["연구"]
        problems = wrong_claim_problems(self.FAKE, inputs, self._rows(inputs, self.FAKE))
        self.assertEqual(len(problems), 2)  # 판정이 없고, 그래서 정하지 못했다
        self.assertIn("연구 판정", problems[0])
        self.assertIn("1개", problems[0])

    def test_a_missing_review_verdict_is_a_problem(self):
        inputs = {number: self._entry() for number in self.FAKE}
        del inputs["C901"]["검토"]
        inputs["C903"]["검토"]["판정"] = ""
        problems = wrong_claim_problems(self.FAKE, inputs, self._rows(inputs, self.FAKE))
        self.assertEqual(len(problems), 2)
        self.assertIn("검토 판정", problems[0])
        self.assertIn("2개", problems[0])

    def test_a_missing_row_in_the_verdict_file_is_a_problem(self):
        inputs = {number: self._entry() for number in self.FAKE}
        problems = wrong_claim_problems(self.FAKE, inputs, self._rows(inputs, self.FAKE[:2]))
        self.assertEqual(len(problems), 1)
        self.assertIn("최종 판정", problems[0])

    def test_an_empty_final_verdict_in_the_verdict_file_is_a_problem(self):
        inputs = {number: self._entry() for number in self.FAKE}
        rows = self._rows(inputs, self.FAKE)
        rows[0]["최종 판정"] = ""
        problems = wrong_claim_problems(self.FAKE, inputs, rows)
        self.assertEqual(len(problems), 1)
        self.assertIn("최종 판정", problems[0])

    def test_a_claim_that_was_never_decided_is_a_problem(self):
        """두 쪽 다 '확인 못 함'이거나, 갈리거나, 인용이 확인되지 않았거나, 실행 기록에 걸린 것은 검증해서 떨어뜨린 것이 아니다."""
        split, uncited, caught = self._entry(), self._entry(), self._entry()
        split["검토"]["판정"] = verdicts.PASS
        uncited["연구 인용"]["결과"] = uncited["검토 인용"]["결과"] = "확인 못 함"
        caught["실행 기록"] = verdicts.LOG_CAUGHT
        for name, entry in {"확인 못 함": self._entry(verdicts.UNKNOWN), "갈림": split, "인용": uncited, "실행 기록": caught}.items():
            with self.subTest(name=name):
                inputs = {"C901": self._entry(), "C902": entry, "C903": self._entry(verdicts.PAST)}
                problems = wrong_claim_problems(self.FAKE, inputs, self._rows(inputs, self.FAKE))
                self.assertEqual(len(problems), 1)
                self.assertIn("1개는 탈락도 지난 기준도 아니다", problems[0])

    def test_problems_never_name_the_claims(self):
        inputs = {"C901": self._entry(verdicts.PASS)}
        for problem in wrong_claim_problems(self.FAKE, inputs, []):
            for number in self.FAKE:
                self.assertNotIn(number, problem)
            self.assertNotRegex(problem, r"C\d")


if __name__ == "__main__":
    unittest.main()
