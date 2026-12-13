"""연구 에이전트의 답을 입력 파일에 적는 명령을 확인한다.

연구 에이전트를 실제로 부르지 않고 법제처에도 가지 않는다. 답과 페이지는 모두 지어낸 것이다.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import research_record as r  # noqa: E402
import verdicts  # noqa: E402

URL = "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1"
QUOTE = "가상의 거주자는 지어낸 과세표준을 다음 연도 5월 1일부터 5월 31일까지 신고하여야 한다."
REPORT = {
    "번호": "C99",
    "판정": "통과",
    "근거 조문": "가상법 제1조 제1항",
    "원문 주소": URL,
    "인용한 문장": QUOTE,
    "조문의 시행일": "2026-01-01",
    "시행 예정 개정": "없음",
    "언제까지 맞았는지": "",
    "개정 표시": "<개정 2025. 12. 23.>",
    "예외": "없음",
    "대상": "전제 안",
    "판정한 경우": "주장 그대로",
    "근거의 종류": "직접 말하는 문장",
    "법에 없는 부분": "없음",
}
ANSWER = "풀이: 지어낸 조문을 봤다.\n\n```json\n" + json.dumps(REPORT, ensure_ascii=False, indent=2) + "\n```\n"
TODAY = "2026-12-08"
CITED = {"결과": "확인됨", "까닭": "", "확인한 날": TODAY}


def page(url):
    return url, f"<p>{QUOTE}</p>"


def other_page(url):
    return url, "<p>이 페이지에는 그 문장이 없다. 다른 글만 길게 적혀 있다.</p>"


class RecordResearchTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        base = Path(self.folder.name)
        self.paths = {"inputs_path": base / "inputs.json", "verdict_path": base / "verdicts.md", "log_dir": base / "logs"}

    def record(self, answer, number="C99", fetch=page):
        return r.record_research(number, answer, TODAY, stamp="20261208T000000", fetch=fetch, numbers=["C99"], **self.paths)

    def entry(self):
        return verdicts.load_inputs(self.paths["inputs_path"])["C99"]

    def test_records_the_report_and_the_citation_check(self):
        result = self.record(ANSWER)
        self.assertEqual(self.entry()["연구"], REPORT)
        self.assertEqual(self.entry()["연구 인용"], CITED)
        self.assertEqual(result["번호"], "C99")
        self.assertEqual(result["연구 판정"], "통과")
        self.assertEqual(result["연구 인용"], "확인됨")

    def test_rewrites_the_verdict_file_and_waits_for_the_review(self):
        result = self.record(ANSWER)
        self.assertEqual(result["최종 판정"], "판정 대기")
        text = self.paths["verdict_path"].read_text(encoding="utf-8")
        self.assertIn("| C99 | 통과 |  | 판정 대기 |", text)
        self.assertIn("검토 판정 없음", text)

    def test_quote_that_is_not_on_the_page_becomes_unknown(self):
        result = self.record(ANSWER, fetch=other_page)
        self.assertEqual(self.entry()["연구"]["판정"], "통과")  # 에이전트가 낸 것은 그대로 둔다
        self.assertEqual(self.entry()["연구 인용"]["결과"], "확인 못 함")
        self.assertEqual(result["연구 판정"], "확인 못 함")

    def test_a_new_research_drops_the_review_of_the_old_one(self):
        old = {"연구": REPORT, "연구 인용": CITED, "검토": REPORT, "검토 인용": CITED, "실행 기록": "깨끗함",
               verdicts.REVIEW_SETTING_KEY: {"생각하는 정도": "적지 않음"},
               verdicts.USER_KEY: {"정한 날": "2026-12-09", "대상": "전제 밖"}}  # fmt: skip
        verdicts.save_inputs({"C99": old, "C98": old}, self.paths["inputs_path"])
        result = self.record(ANSWER)
        for key in ["검토", "검토 인용", "실행 기록", verdicts.REVIEW_SETTING_KEY, verdicts.USER_KEY]:
            self.assertNotIn(key, self.entry())
        self.assertEqual(result["최종 판정"], "판정 대기")
        self.assertEqual(verdicts.load_inputs(self.paths["inputs_path"])["C98"], old, "다른 주장은 건드리지 않는다")

    def test_answer_that_cannot_be_read_is_recorded_as_such_and_does_not_pass(self):
        for answer in ["", "판정을 내지 못했다.", "{ 깨진 글"]:
            with self.subTest(answer=answer):
                result = self.record(answer)
                self.assertEqual(self.entry()["연구"]["판정"], "")
                self.assertTrue(self.entry()["연구"]["읽지 못한 까닭"])
                self.assertNotIn("연구 인용", self.entry())
                self.assertEqual(result["연구 판정"], "확인 못 함")
                self.assertEqual(result["최종 판정"], "판정 대기")

    def test_answer_for_another_claim_is_not_recorded_as_a_verdict(self):
        result = self.record(ANSWER, number="C98")
        entry = verdicts.load_inputs(self.paths["inputs_path"])["C98"]
        self.assertEqual(entry["연구"]["판정"], "")
        self.assertIn("번호", entry["연구"]["읽지 못한 까닭"])
        self.assertEqual(result["연구 판정"], "확인 못 함")

    def test_keeps_the_answer_under_the_log_folder(self):
        self.record(ANSWER)
        kept = list(self.paths["log_dir"].glob("C99-*.research.txt"))
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_text(encoding="utf-8"), ANSWER)

    def test_does_not_change_what_the_agent_said(self):
        report = dict(REPORT, 판정="탈락")
        self.record(json.dumps(report, ensure_ascii=False))
        self.assertEqual(self.entry()["연구"], report)


class KeepOutOfTheRepositoryTest(unittest.TestCase):
    def test_answers_go_under_private_which_is_ignored(self):
        self.assertEqual(r.LOG_DIR.relative_to(ROOT).parts[0], "private")
        self.assertIn("private/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())

    def test_script_does_not_read_the_answers_the_user_set(self):
        source = Path(r.__file__).read_text(encoding="utf-8")
        for word in ["expected", "wrong"]:
            with self.subTest(word=word):
                self.assertNotIn(word, source)


class CommandLineTest(unittest.TestCase):
    def run_script(self, *args, text=""):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "research_record.py"), *args],
                              input=text, capture_output=True, text=True, encoding="utf-8")  # fmt: skip

    def test_says_how_to_use_it(self):
        for args in [[], ["C99"], ["C99", "a", "b"]]:
            with self.subTest(args=args):
                done = self.run_script(*args)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("쓰는 법", done.stderr)

    def test_refuses_a_number_that_is_not_a_claim(self):
        done = self.run_script("C999", "-", text=ANSWER)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("없는 주장", done.stderr)

    def test_refuses_an_answer_file_that_does_not_exist(self):
        done = self.run_script("C01", "/없는/폴더/답.txt")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("답 파일", done.stderr)


class DocumentedOrderTest(unittest.TestCase):
    def test_status_tells_the_whole_order_as_commands(self):
        status = (ROOT / "STATUS.md").read_text(encoding="utf-8")
        for command in ["python3 scripts/claims.py C", "python3 scripts/research_record.py C", "python3 scripts/codex_review.py C"]:
            with self.subTest(command=command):
                self.assertIn(command, status)


if __name__ == "__main__":
    unittest.main()
