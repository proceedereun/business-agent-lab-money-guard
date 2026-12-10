"""총괄을 부르는 명령 하나(scripts/ask.sh)를 확인한다. 이 테스트는 Claude Code를 부르지 않는다.

명령은 지금 로그인된 Claude Code를 화면 없이 돌려 총괄 서브에이전트의 정의로 질문 하나에 답하게 한다.
API 키를 쓰지 않는다. 이 명령으로 부르면 대기 항목이 저절로 쌓인다.
"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ask  # noqa: E402
import orchestrator as o  # noqa: E402
import pending_items  # noqa: E402

QUESTION = "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
SEEN = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "양도", "자산의 종류": "해외 시장에 상장된 주식", "판단이 필요한 것": ["증여"], "매도의 결제일": [], "거래 파일의 사례": "", "인물": "오세린"}


class Done:
    def __init__(self, returncode=0, stdout="답\n", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.command = ask.build_command(QUESTION)

    def test_runs_claude_code_without_a_screen_as_the_orchestrator(self):
        self.assertEqual(self.command[0], "claude")
        self.assertIn("-p", self.command)
        self.assertEqual(self.command[self.command.index("--agent") + 1], "orchestrator")
        self.assertTrue((ROOT / ".claude" / "agents" / "orchestrator.md").exists())

    def test_the_question_goes_in_whole_as_one_argument(self):
        self.assertEqual(self.command.count(QUESTION), 1)
        tricky = "질문에 '따옴표'와 $(명령) 과 --agent 가 있어도; 그대로 간다"
        self.assertEqual(ask.build_command(tricky).count(tricky), 1)

    def test_only_reading_and_the_one_script_are_allowed(self):
        allowed = self.command[self.command.index("--allowedTools") + 1 :]
        allowed = allowed[: next((i for i, one in enumerate(allowed) if one.startswith("--")), len(allowed))]
        self.assertEqual(sorted(allowed), sorted(["Read", "Bash(python3 scripts/orchestrator.py:*)"]))

    def test_permission_checks_are_not_switched_off(self):
        text = " ".join(self.command)
        for word in ["dangerously", "bypassPermissions", "--bare"]:
            self.assertNotIn(word, text)

    def test_the_command_in_the_definition_is_the_one_that_is_allowed(self):
        text = (ROOT / ".claude" / "agents" / "orchestrator.md").read_text(encoding="utf-8")
        self.assertIn("\npython3 scripts/orchestrator.py '", text)


class EnvironmentTest(unittest.TestCase):
    def test_no_api_key_reaches_claude_code(self):
        made = ask.build_env({"PATH": "/bin", "HOME": "/home/x", "ANTHROPIC_API_KEY": "k", "ANTHROPIC_AUTH_TOKEN": "t", "CLAUDE_CODE_SESSION_ID": "s", "CLAUDECODE": "1"})
        for name in ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_SESSION_ID", "CLAUDECODE"]:
            self.assertNotIn(name, made)
        self.assertEqual((made["PATH"], made["HOME"]), ("/bin", "/home/x"))

    def test_the_environment_tells_the_script_to_keep_pending_items(self):
        self.assertEqual(ask.build_env({})[o.KEEP_ENV], "1")

    def test_the_source_never_reads_a_key(self):
        source = Path(ask.__file__).read_text(encoding="utf-8")
        for word in ["api_key", "x-api-key", "anthropic.com", "import anthropic"]:
            self.assertNotIn(word, source.lower())


class AskTest(unittest.TestCase):
    def test_prints_what_claude_code_printed(self):
        calls = []

        def runner(command, **options):
            calls.append((command, options))
            return Done(stdout="총괄의 답\n")

        self.assertEqual(ask.ask(QUESTION, runner=runner, environ={}), "총괄의 답\n")
        command, options = calls[0]
        self.assertEqual(command, ask.build_command(QUESTION))
        self.assertEqual(Path(options["cwd"]), ROOT)
        self.assertEqual(options["env"][o.KEEP_ENV], "1")

    def test_an_empty_question_is_not_sent(self):
        for question in ["", "   "]:
            with self.subTest(question=question), self.assertRaises(SystemExit):
                ask.ask(question, runner=lambda *a, **k: self.fail("부르면 안 된다"), environ={})

    def test_a_failure_is_reported_and_no_answer_is_made_up(self):
        with self.assertRaises(SystemExit) as stopped:
            ask.ask(QUESTION, runner=lambda *a, **k: Done(returncode=1, stdout="", stderr="로그인이 필요하다"), environ={})
        self.assertIn("로그인이 필요하다", str(stopped.exception))

        def missing(*a, **k):
            raise FileNotFoundError("claude")

        with self.assertRaises(SystemExit) as stopped:
            ask.ask(QUESTION, runner=missing, environ={})
        self.assertIn("claude", str(stopped.exception))

    def test_the_shell_command_exists_and_can_be_run(self):
        path = ROOT / "scripts" / "ask.sh"
        self.assertTrue(os.access(path, os.X_OK))
        self.assertIn("ask.py", path.read_text(encoding="utf-8"))


class KeepThroughEnvironmentTest(unittest.TestCase):
    """명령(ask.sh)으로 부르면 총괄이 옵션 없이 돌린 판단 스크립트가 대기 항목을 쌓는다."""

    def run_script(self, environ):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        repo, private = Path(folder.name) / "repo.json", Path(folder.name) / "private" / "p.json"
        with redirect_stdout(io.StringIO()):
            o.main([json.dumps(SEEN, ensure_ascii=False)], pending_file=repo, private_file=private, today=date(2026, 12, 10), environ=environ)
        return pending_items.read(repo)

    def test_kept_when_the_environment_says_so(self):
        kept = self.run_script({o.KEEP_ENV: "1"})
        self.assertEqual([(one["인물"], one["대기 항목"]) for one in kept], [("오세린", "세무사 확인 필요: 증여")])

    def test_not_kept_otherwise(self):
        for environ in ({}, {o.KEEP_ENV: ""}, {o.KEEP_ENV: "0"}):
            with self.subTest(environ=environ):
                self.assertEqual(self.run_script(environ), [])


if __name__ == "__main__":
    unittest.main()
