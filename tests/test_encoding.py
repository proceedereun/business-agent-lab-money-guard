"""스크립트와 테스트가 UTF-8이 아닌 환경에서도 인코딩 오류로 멈추지 않는지 확인한다 (사용자가 정함, 2026-12-13).

Windows는 설정이 없으면 화면이 아닌 출력과 하위 실행의 글을 UTF-8이 아닌 코드 페이지(한국어 Windows는 cp949)로 다룬다.
이 테스트는 Windows를 실제로 돌리지 않는다. 두 가지로 흉내 낸다:
  - "ASCII 환경": 환경 값으로 로캘을 C로 두고 파이썬의 UTF-8 모드를 끈다. 한글을 하나도 적지 못하는 환경이다.
  - "cp949 출력": 환경 값 PYTHONIOENCODING 으로 표준 입출력만 cp949 로 둔다. 줄표(—) 같은 글자를 적지 못한다.
흉내일 뿐이다. Windows에서 된다는 것을 이 테스트가 보여 주지는 않는다.
"""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

ASCII = {"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C", "LANG": "C"}
CP949 = {"PYTHONIOENCODING": "cp949"}
SET_BY_US = ("PYTHONUTF8", "PYTHONCOERCECLOCALE", "PYTHONIOENCODING", "LC_ALL", "LC_CTYPE", "LANG")


def run_script(name, *args, setting, stdin=b""):
    """스크립트 하나를 흉내 낸 환경에서 돌린다. 출력은 바이트로 받는다 (받는 쪽의 인코딩에 기대지 않는다)."""
    env = {key: value for key, value in os.environ.items() if key not in SET_BY_US}
    env.update(setting)
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args], input=stdin, capture_output=True, env=env, cwd=str(ROOT), timeout=120)


class ScriptsPrintUtf8Test(unittest.TestCase):
    """스크립트는 환경이 무엇이든 UTF-8로 적는다. 인코딩 오류로 멈추지 않는다."""

    # 파일을 쓰지 않는 명령만 돌린다: (스크립트, 인자, 나와야 하는 글, 끝난 값, 글이 나오는 곳)
    READ_ONLY = [
        ("overseas_stock_tax.py", [], "양도소득금액", 0, "stdout"),
        ("home_acquisition_tax.py", [], "취득세", 0, "stdout"),
        ("claims.py", ["C03"], "주장:", 0, "stdout"),
        ("pending_items.py", [], "", 0, "stdout"),
        ("weekly.py", ["decided"], "새 영상", 0, "stdout"),
        ("ask.py", [], "쓰는 법", 1, "stderr"),
        ("research_record.py", [], "", None, "stderr"),
    ]

    def check(self, setting):
        for name, args, wanted, code, where in self.READ_ONLY:
            with self.subTest(script=name):
                done = run_script(name, *args, setting=setting)
                both = done.stdout + done.stderr
                self.assertNotIn(b"UnicodeEncodeError", both)
                self.assertNotIn(b"UnicodeDecodeError", both)
                self.assertNotIn(b"Traceback", both)
                if code is not None:
                    self.assertEqual(done.returncode, code, both.decode("utf-8", "replace")[-300:])
                text = getattr(done, where).decode("utf-8")  # UTF-8이 아니면 여기서 실패한다
                self.assertIn(wanted, text)
                self.assertRegex(text, "[가-힣]", "한글이 한 글자도 없다")

    def test_in_a_place_that_cannot_write_korean_at_all(self):
        self.check(ASCII)

    def test_with_output_set_to_cp949(self):
        self.check(CP949)

    def test_amounts_are_the_same_whatever_the_place(self):
        """금액이 든 화면의 글은 환경이 달라도 글자까지 같다."""
        for name in ("overseas_stock_tax.py", "home_acquisition_tax.py"):
            with self.subTest(script=name):
                usual = run_script(name, setting={}).stdout
                self.assertEqual(run_script(name, setting=ASCII).stdout, usual)
                self.assertEqual(run_script(name, setting=CP949).stdout, usual)
                self.assertIn("원", usual.decode("utf-8"))

    def test_the_guard_reads_korean_from_standard_input(self):
        """문지기는 Claude Code가 표준 입력으로 준 글(UTF-8)을 읽는다. 한글이 든 명령도 읽어야 한다."""
        import json

        command = "python3 scripts/orchestrator.py '" + json.dumps({"인물": "김하늘"}, ensure_ascii=False) + "'"
        sent = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}, ensure_ascii=False).encode("utf-8")
        usual = run_script("ask_guard.py", setting={}, stdin=sent)
        for setting in (ASCII, CP949):
            with self.subTest(setting=setting):
                done = run_script("ask_guard.py", setting=setting, stdin=sent)
                self.assertEqual(done.returncode, usual.returncode)
                self.assertEqual(done.stderr.decode("utf-8"), usual.stderr.decode("utf-8"))

    def test_every_script_that_can_be_run_sets_its_output_to_utf8_first(self):
        """명령으로 돌릴 수 있는 스크립트(`if __name__ == "__main__":`)는 모두 맨 먼저 출력을 UTF-8로 맞춘다."""
        runnable = 0
        for path in sorted(SCRIPTS.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            mains = [node for node in tree.body if isinstance(node, ast.If) and "__main__" in ast.unparse(node.test)]
            if not mains:
                continue
            runnable += 1
            with self.subTest(script=path.name):
                calls = sorted((node for node in ast.walk(mains[0]) if isinstance(node, ast.Call)), key=lambda node: (node.lineno, node.col_offset))
                self.assertEqual(ast.unparse(calls[0]), "utf8.use_utf8()", "맨 먼저 부르는 것이 출력을 UTF-8로 맞추는 줄이 아니다")
        self.assertGreaterEqual(runnable, 10)


class NothingLeansOnTheEncodingOfThePlaceTest(unittest.TestCase):
    """scripts/ 와 tests/ 의 코드는 파일과 하위 실행의 글을 그 컴퓨터의 기본 인코딩으로 읽고 쓰지 않는다."""

    def calls(self):
        for folder in ("scripts", "tests"):
            for path in sorted((ROOT / folder).glob("*.py")):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if isinstance(node, ast.Call):
                        yield path, node, {keyword.arg: keyword.value for keyword in node.keywords}

    def test_a_child_process_read_as_text_names_utf8(self):
        found = 0
        for path, node, keywords in self.calls():
            as_text = isinstance(keywords.get("text"), ast.Constant) and keywords["text"].value is True
            if as_text or "capture_output" in keywords:
                found += 1
                with self.subTest(file=path.name, line=node.lineno):
                    self.assertFalse(as_text and "encoding" not in keywords, "text=True 만 있고 encoding 이 없다. 그 컴퓨터의 기본 인코딩으로 읽게 된다")
        self.assertGreaterEqual(found, 5)

    def test_files_are_opened_with_utf8_named(self):
        found = 0
        for path, node, keywords in self.calls():
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            is_file_call = name in ("read_text", "write_text") or (isinstance(node.func, ast.Name) and name == "open")
            if not is_file_call:
                continue
            found += 1
            binary = any(isinstance(arg, ast.Constant) and isinstance(arg.value, str) and "b" in arg.value for arg in node.args[1:2])
            with self.subTest(file=path.name, line=node.lineno):
                self.assertTrue(binary or "encoding" in keywords, "encoding 이 없다")
        self.assertGreaterEqual(found, 50)


class ShellCommandsSayWhatIsMissingTest(unittest.TestCase):
    """scripts/ask.sh 와 scripts/weekly.sh 는 python3 가 없으면 조용히 끝나지 않고 무엇이 없는지 말하고 끝난다."""

    COMMANDS = ("ask.sh", "weekly.sh")

    def setUp(self):
        self.bash = shutil.which("bash")
        if not self.bash or not shutil.which("dirname"):
            self.skipTest("bash 나 dirname 이 없는 컴퓨터다")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bin = Path(folder.name)
        try:
            os.symlink(shutil.which("dirname"), self.bin / "dirname")
        except OSError:
            self.skipTest("이 컴퓨터에서는 링크를 만들 수 없다")

    def run_command(self, name):
        env = {"PATH": str(self.bin), "HOME": str(self.bin)}
        return subprocess.run([self.bash, str(SCRIPTS / name), "question"], capture_output=True, env=env, timeout=60, stdin=subprocess.DEVNULL)

    def check_says_python3_is_missing(self, done):
        self.assertNotEqual(done.returncode, 0)
        said = done.stderr.decode("utf-8")
        self.assertIn("python3", said)
        self.assertIn("없거나 돌지 않는다", said)
        self.assertEqual(done.stdout, b"")

    def test_no_python3_at_all(self):
        for name in self.COMMANDS:
            with self.subTest(command=name):
                self.check_says_python3_is_missing(self.run_command(name))

    def test_a_python3_that_is_only_a_stub_and_ends_without_a_word(self):
        """Windows에는 깔려 있지 않아도 python3 라는 이름의 빈 껍데기가 있을 수 있다. 그것이 말없이 끝나는 경우를 흉내 낸다."""
        stub = self.bin / "python3"
        stub.write_text("#!" + self.bash + "\nexit 9\n", encoding="utf-8")
        stub.chmod(0o755)
        for name in self.COMMANDS:
            with self.subTest(command=name):
                self.check_says_python3_is_missing(self.run_command(name))


class WhereALinkCannotBeMadeTest(unittest.TestCase):
    """링크를 만들 수 없는 곳(Windows에서 권한이 없을 때의 WinError 1314)에서는 위의 테스트가 오류로 떨어지지 않고 건너뛴다.

    Windows를 돌린 것이 아니다. 링크를 만드는 함수가 OSError 를 내게 바꿔서 흉내 낸다.
    """

    def test_the_shell_command_tests_are_skipped_not_broken(self):
        refused = OSError(22, "A required privilege is not held by the client")
        refused.winerror = 1314
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ShellCommandsSayWhatIsMissingTest)
        if not shutil.which("bash") or not shutil.which("dirname"):
            self.skipTest("bash 나 dirname 이 없는 컴퓨터다")
        result = unittest.TestResult()
        with mock.patch("os.symlink", side_effect=refused):
            suite.run(result)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(len(result.skipped), result.testsRun)
        self.assertGreaterEqual(result.testsRun, 2)


if __name__ == "__main__":
    unittest.main()
