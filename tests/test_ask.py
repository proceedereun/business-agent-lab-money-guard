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


class GuardTest(unittest.TestCase):
    """총괄이 돌릴 수 있는 셸 명령은 판단 스크립트 하나뿐이다 (사용자가 정함, 2026-12-12).

    네 번째 실행에서 총괄이 grep을 한 번 돌렸고 거절되지 않았다. 정의 파일의 글이 아니라 기계로 막는다:
    Claude Code가 셸 명령을 돌리기 전에 scripts/ask_guard.py 를 부르고, 이 코드가 막으면 명령은 돌지 않는다.
    """

    SEEN = json.dumps({"인물": "김하늘", "판단이 필요한 것": [], "세금의 종류": "모름"}, ensure_ascii=False)
    GOOD = "python3 scripts/orchestrator.py '" + SEEN + "'"

    def guard(self, command, tool="Bash", raw=None, tool_input=None):
        import subprocess

        sent = json.dumps({"tool_name": tool, "tool_input": {"command": command} if tool_input is None else tool_input}, ensure_ascii=False) if raw is None else raw
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "ask_guard.py")], input=sent, capture_output=True, text=True, encoding="utf-8")

    def test_the_one_script_with_observations_is_let_through(self):
        done = self.guard(self.GOOD)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_command_in_the_definition_is_let_through(self):
        text = (ROOT / ".claude" / "agents" / "orchestrator.md").read_text(encoding="utf-8")
        command = next(line for line in text.splitlines() if line.startswith("python3 scripts/orchestrator.py"))
        self.assertEqual(self.guard(command).returncode, 0)

    def test_any_other_command_is_stopped(self):
        others = [
            'grep -n "남궁석" wiki/sample-person/overseas-stock-trades.md',
            "cat tests/expected/overseas-stock-tax.md",
            "ls",
            "python3 scripts/overseas_stock_tax.py",
            "python3 scripts/orchestrator.py",
            "python3 scripts/orchestrator.py --keep-pending '" + self.SEEN + "'",
            "python3 -c 'print(1)'",
            "python3 scripts/orchestrator.py 'not json'",
            "python3 scripts/orchestrator.py '[1, 2]'",
            self.GOOD + "; ls",
            self.GOOD + " && cat docs/requirements.md",
            self.GOOD + " | tee out.txt",
            self.GOOD + " > out.txt",
            self.GOOD + "\nls",
            "ls; " + self.GOOD,
            "cd /tmp && " + self.GOOD,
            'python3 scripts/orchestrator.py "$(cat docs/requirements.md)"',
            "python3 scripts/orchestrator.py '{}' `ls`",
            "python3 scripts/orchestrator.py " + json.dumps('{"인물": "$(ls)"}', ensure_ascii=False),
            "python3  scripts/../scripts/orchestrator.py '{}'",
            "",
        ]
        for command in others:
            with self.subTest(command=command):
                done = self.guard(command)
                self.assertEqual(done.returncode, 2, "막을 때는 끝난 값 2다. Claude Code가 그 명령을 돌리지 않는다")
                self.assertIn("scripts/orchestrator.py", done.stderr)

    def test_input_it_cannot_read_is_stopped_too(self):
        for raw in ["", "not json", "[]", json.dumps({"tool_name": "Bash"}), json.dumps({"tool_name": "Bash", "tool_input": {"command": 3}})]:
            with self.subTest(raw=raw):
                self.assertEqual(self.guard("", raw=raw).returncode, 2)

    def read(self, path, cwd=None):
        """읽기 도구로 path 를 열려 할 때. cwd 는 Claude Code가 함께 넘기는 "지금 있는 폴더"다."""
        asked = {"tool_name": "Read", "tool_input": {"file_path": path}}
        if cwd:
            asked["cwd"] = cwd
        return self.guard("", raw=json.dumps(asked, ensure_ascii=False))

    def test_reading_is_let_through_only_in_the_two_folders(self):
        """사용자가 승인함 (2026-12-12): 읽기 도구로 열 수 있는 자리는 wiki/sample-person/ 과 wiki/rules/ 뿐이다."""
        for path in [
            "wiki/sample-person/home-purchase-situations.md",
            str(ROOT / "wiki" / "sample-person" / "overseas-stock-trades.md"),
            str(ROOT / "wiki" / "rules" / "overseas-stock-capital-gains.md"),
            "wiki/rules/../sample-person/exchange-rates.md",
            "wiki/sample-person/아직-없는-파일.md",
        ]:
            with self.subTest(path=path):
                done = self.read(path)
                self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.read("home-purchase-situations.md", cwd=str(ROOT / "wiki" / "sample-person")).returncode, 0)

    def test_reading_anywhere_else_is_stopped(self):
        others = [
            "tests/expected/wrong-claims.md",
            str(ROOT / "tests" / "expected" / "overseas-stock-capital-gains.md"),
            "tests/test_claims.py",
            "docs/requirements.md",
            "wiki/claims/overseas-stock-capital-gains.md",
            "wiki/claims/overseas-stock-verdicts.md",
            "wiki/reports/overseas-stock-analysis.md",
            "private/ask-log.jsonl",
            "scripts/orchestrator.py",
            ".claude/agents/orchestrator.md",
            "CLAUDE.md",
            "STATUS.md",
            "wiki/sample-person/../claims/overseas-stock-capital-gains.md",
            "wiki/sample-person/../../tests/expected/wrong-claims.md",
            "wiki/rules",
            "wiki/sample-person-other/x.md",
            "/etc/passwd",
            "~/.claude/settings.json",
            "",
        ]
        for path in others:
            with self.subTest(path=path):
                done = self.read(path)
                self.assertEqual(done.returncode, 2)
                self.assertIn("wiki/sample-person/", done.stderr)
        self.assertEqual(self.read("overseas-stock-capital-gains.md", cwd=str(ROOT / "wiki" / "claims")).returncode, 2)
        self.assertEqual(self.guard("", tool="Read", tool_input={}).returncode, 2)
        self.assertEqual(self.guard("", tool="Read", tool_input={"file_path": 3}).returncode, 2)

    def test_a_link_inside_the_folder_that_points_outside_is_stopped(self):
        folder = ROOT / "wiki" / "sample-person"
        link = folder / "test-link-made-by-the-test.md"
        try:
            link.symlink_to(ROOT / "docs" / "requirements.md")
        except OSError:
            self.skipTest("이 컴퓨터에서는 링크를 만들 수 없다")
        self.addCleanup(link.unlink)
        self.assertEqual(self.read(str(link)).returncode, 2)

    def test_any_other_tool_is_stopped(self):
        for tool in ["Grep", "Glob", "Write", "Edit", "WebFetch", "Agent", ""]:
            with self.subTest(tool=tool):
                self.assertEqual(self.guard("", tool=tool, tool_input={"pattern": "x", "path": "tests/"}).returncode, 2)

    def test_the_command_hands_the_guard_to_claude_code_for_every_tool(self):
        command = ask.build_command("질문")
        settings = json.loads(command[command.index("--settings") + 1])
        hooks = settings["hooks"]["PreToolUse"]
        self.assertEqual([one["matcher"] for one in hooks], ["*"])
        run = hooks[0]["hooks"][0]
        self.assertEqual(run["type"], "command")
        self.assertIn(str(ROOT / "scripts" / "ask_guard.py"), run["command"])

    def test_the_guard_reads_nothing_but_its_input(self):
        source = (ROOT / "scripts" / "ask_guard.py").read_text(encoding="utf-8")
        for word in ["open(", "expected", "subprocess", "os.system"]:
            self.assertNotIn(word, source)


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
    def setUp(self):
        # 묻는 기록이 진짜 private/ 에 쌓이지 않게 한다
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "private" / "ask-log.jsonl"
        before = ask.ASK_LOG
        ask.ASK_LOG = self.log
        self.addCleanup(setattr, ask, "ASK_LOG", before)

    def lines(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def test_each_question_leaves_one_line_with_the_day_the_question_and_the_actions(self):
        """사용자가 정함 (2026-12-12): 물은 날짜와 질문, 고른 행동을 커밋되지 않는 자리에 한 줄씩 남긴다. 답의 글은 남기지 않는다."""

        def runner(command, **options):
            # 총괄이 판단 스크립트를 한 번 돌린 것처럼: 판단 스크립트가 환경 값이 가리키는 파일에 고른 행동을 적는다
            with redirect_stdout(io.StringIO()):
                o.main([json.dumps(SEEN, ensure_ascii=False)], pending_file=self.log.parent / "p.json", private_file=self.log.parent / "q.json", environ=options["env"])
            return Done(stdout="총괄의 답: 세무사 확인 필요. 금액 123,456원\n")

        ask.ask(QUESTION, runner=runner, environ={}, today=date(2026, 12, 12))
        ask.ask("둘째 질문", runner=runner, environ={}, today=date(2026, 12, 13))
        lines = self.lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], {"날짜": "2026-12-12", "질문": QUESTION, "행동": ["세무사 확인 필요로 넘김"], "판단 스크립트를 돌린 횟수": 1, "답": "나왔다"})
        self.assertEqual((lines[1]["날짜"], lines[1]["질문"]), ("2026-12-13", "둘째 질문"))
        text = self.log.read_text(encoding="utf-8")
        for word in ["총괄의 답", "123,456", "가져갈 것"]:
            self.assertNotIn(word, text, "답의 글은 남기지 않는다")

    def test_a_run_in_which_the_script_never_ran_is_written_as_such(self):
        ask.ask(QUESTION, runner=lambda *a, **k: Done(stdout="총괄의 답\n"), environ={}, today=date(2026, 12, 12))
        self.assertEqual(self.lines(), [{"날짜": "2026-12-12", "질문": QUESTION, "행동": [], "판단 스크립트를 돌린 횟수": 0, "답": "나왔다"}])

    def test_a_failed_call_leaves_a_line_too_and_an_empty_question_leaves_none(self):
        with self.assertRaises(SystemExit):
            ask.ask(QUESTION, runner=lambda *a, **k: Done(returncode=1, stdout="", stderr="로그인이 필요하다"), environ={}, today=date(2026, 12, 12))
        with self.assertRaises(SystemExit):
            ask.ask("  ", runner=lambda *a, **k: self.fail("부르면 안 된다"), environ={})
        lines = self.lines()
        self.assertEqual([(one["질문"], one["답"]) for one in lines], [(QUESTION, "답 없음")])
        self.assertNotIn("로그인", self.log.read_text(encoding="utf-8"))

    def test_the_real_place_of_the_log_is_never_committed(self):
        real = ROOT / "private" / "ask-log.jsonl"
        self.assertIn("private/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
        source = (ROOT / "scripts" / "ask.py").read_text(encoding="utf-8")
        self.assertIn('ROOT / "private" / "ask-log.jsonl"', source)
        self.assertEqual(real.parent.name, "private")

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

    def test_the_script_writes_the_actions_it_chose_where_the_environment_points_and_nowhere_otherwise(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "actions.jsonl"
        self.run_script({o.ACTIONS_ENV: str(path)})
        self.run_script({o.ACTIONS_ENV: str(path)})
        self.assertEqual([json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()], [{"행동": ["세무사 확인 필요로 넘김"]}] * 2)
        self.run_script({})
        self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)
        self.assertEqual(list(Path(folder.name).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
