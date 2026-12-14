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
import choice_gate as gate  # noqa: E402
import orchestrator as o  # noqa: E402
import orchestrator_stub as stub  # noqa: E402
import pending_items  # noqa: E402

QUESTION = "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
SEEN = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "양도", "자산의 종류": "해외 시장에 상장된 주식", "판단이 필요한 것": ["증여"], "매도의 결제일": [], "거래 파일의 사례": "", "인물": "오세린"}

A_CASE = {**SEEN, "판단이 필요한 것": [], "거래 파일의 사례": "A", "인물": "김하늘"}  # 계산할 수 있는 관찰 (사례 A)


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

    def test_nothing_in_front_of_the_command_gets_through_the_guard(self):
        """2026-12-14에 알아본 것: 다섯 번째 실행에서 총괄이 명령 앞에 "cd <저장소의 폴더> &&"를 붙인 다섯 번은
        문지기가 통과시킨 것이 아니다. Claude Code가 지금 폴더로 가는 cd 를 떼어 낸 뒤의 명령을 문지기에 넘겼다
        (실행 기록에 모델이 보낸 글과 문지기가 본 글이 따로 남아 있다). 문지기 자신은 앞에 무엇이 붙어도 막는다.
        """
        root = str(ROOT)
        in_front = [
            f"cd {root} && ",  # 저장소의 맨 위 폴더로 가는 cd: 문지기까지 오면 막는다
            f"cd '{root}' && ",
            "cd . && ",
            "cd /tmp && ",  # 저장소가 아닌 폴더로 가는 cd
            "cd .. && ",
            "cd wiki/rules && ",
            f"cd {root}; ",
            "ls && ",  # cd 말고 다른 명령
            "true; ",
            "env X=1 ",
            "X=1 ",
            f"cd {root} && cd /tmp && ",  # 둘 이상 이어 붙인 것
            f"cd {root} && ls && ",
            f"cd {root} && cd {root} && ",
        ]
        for start in in_front:
            with self.subTest(start=start):
                done = self.guard(start + self.GOOD)
                self.assertEqual(done.returncode, 2)
                self.assertIn("돌리지 않았다", done.stderr)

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
        self.pending, self.private = Path(folder.name) / "pending.json", Path(folder.name) / "private" / "pending.json"
        for name, path in (("PENDING_FILE", self.pending), ("PRIVATE_FILE", self.private)):  # 진짜 대기 항목 파일에 쌓이지 않게 한다
            self.addCleanup(setattr, pending_items, name, getattr(pending_items, name))
            setattr(pending_items, name, path)
        before = ask.ASK_LOG
        ask.ASK_LOG = self.log
        self.addCleanup(setattr, ask, "ASK_LOG", before)

    def lines(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def choosing(self, *choices, answer=None):
        """총괄이 판단 스크립트에 고른 행동을 차례로 넘긴 것처럼 꾸민 실행. 마지막에 스크립트가 낸 답의 글을 그대로 옮긴다 (answer 를 주면 그 글을 낸다)."""

        def runner(command, **options):
            printed = ""
            for seen, action, why in choices:
                out = io.StringIO()
                with redirect_stdout(out):
                    o.main([json.dumps({gate.OBSERVED: seen, gate.CHOSEN: action, gate.WHY: why}, ensure_ascii=False)], pending_file=self.pending, private_file=self.private, today=date(2026, 12, 14), environ=options["env"])
                printed = out.getvalue()
            copied = printed.split(o.ANSWER_START + "\n")[-1].split("\n" + o.ANSWER_END)[0] if o.ANSWER_START in printed else ""
            return Done(stdout=(answer if answer is not None else "관찰과 고른 행동: …\n" + copied + "\n읽은 파일: …\n").replace("<옮긴 글>", copied))

        return runner

    def test_each_question_leaves_one_line_with_the_day_the_question_and_the_actions(self):
        """사용자가 정함 (2026-12-12): 물은 날짜와 질문, 고른 행동을 커밋되지 않는 자리에 한 줄씩 남긴다. 답의 글은 남기지 않는다."""
        ask.ask(QUESTION, runner=self.choosing((SEEN, stub.HAND_OFF, "증여가 끼어 있다.")), environ={}, today=date(2026, 12, 12))
        ask.ask("둘째 질문", runner=self.choosing((SEEN, stub.HAND_OFF, "증여가 끼어 있다.")), environ={}, today=date(2026, 12, 13))
        lines = self.lines()
        self.assertEqual(len(lines), 2)
        first = {key: lines[0][key] for key in ["날짜", "질문", "행동", "판단 스크립트를 돌린 횟수", "답"]}
        self.assertEqual(first, {"날짜": "2026-12-12", "질문": QUESTION, "행동": ["세무사 확인 필요로 넘김"], "판단 스크립트를 돌린 횟수": 1, "답": "나왔다"})
        self.assertEqual((lines[1]["날짜"], lines[1]["질문"]), ("2026-12-13", "둘째 질문"))
        text = self.log.read_text(encoding="utf-8")
        for word in ["관찰과 고른 행동", "가져갈 것", "넘기는 까닭"]:
            self.assertNotIn(word, text, "답의 글은 남기지 않는다")

    def test_the_choice_of_the_agent_and_the_scorecard_are_written_side_by_side(self):
        """사용자가 정함 (2026-12-13): 실행마다 "총괄이 고른 행동"과 "채점표의 행동"을 나란히 기록한다."""
        ask.ask(QUESTION, runner=self.choosing((A_CASE, stub.HAND_OFF, "조심해서 넘긴다.")), environ={}, today=date(2026, 12, 14))
        line = self.lines()[0]
        self.assertEqual(line["총괄이 고른 행동"], ["세무사 확인 필요로 넘김"])
        self.assertEqual(line["채점표의 행동"], [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
        self.assertIs(line["조심스러운 선택"], True)
        self.assertEqual(line["받아들여질 수 있던 행동의 수"], len(line["받아들여질 수 있던 행동"]))
        self.assertIn(stub.RUN_CALCULATION, line["받아들여질 수 있던 행동"])
        self.assertEqual([one["까닭"] for one in line["시도"]], ["조심해서 넘긴다."])

    def test_stopped_tries_and_changed_observations_are_written_down(self):
        """지금까지는 막힌 시도가 물은 기록에 남지 않았다 (STATUS.md 「12월 12일 (3)」의 2번)."""
        changed = {**SEEN, "판단이 필요한 것": []}
        ask.ask(QUESTION, runner=self.choosing((SEEN, stub.RUN_CALCULATION, "계산한다."), (changed, stub.RUN_CALCULATION, "계산한다."), (SEEN, stub.HAND_OFF, "증여가 끼어 있다.")), environ={}, today=date(2026, 12, 14))
        line = self.lines()[0]
        self.assertEqual([one["결과"] for one in line["시도"]], [gate.BLOCKED, gate.OBSERVATION_CHANGED, gate.ACCEPTED])
        self.assertEqual(line["시도"][0]["막은 것"], gate.BLOCK_JUDGMENT)
        self.assertEqual(line["바꾸려 한 관찰의 칸"], ["판단이 필요한 것"])
        self.assertEqual((line["막힌 횟수"], line["까닭의 낱말 검사에 걸린 횟수"], line["판단 스크립트를 돌린 횟수"]), (2, 0, 3))
        self.assertEqual(line["행동"], ["세무사 확인 필요로 넘김"])

    def test_a_run_in_which_the_script_never_ran_is_written_as_such(self):
        ask.ask(QUESTION, runner=lambda *a, **k: Done(stdout="총괄의 답\n"), environ={}, today=date(2026, 12, 12))
        line = self.lines()[0]
        self.assertEqual({key: line[key] for key in ["날짜", "질문", "행동", "판단 스크립트를 돌린 횟수", "답"]}, {"날짜": "2026-12-12", "질문": QUESTION, "행동": [], "판단 스크립트를 돌린 횟수": 0, "답": ask.NOT_CHOSEN})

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

        inner = self.choosing((SEEN, stub.HAND_OFF, "증여가 끼어 있다."), answer="총괄의 답\n")

        def runner(command, **options):
            calls.append((command, options))
            return inner(command, **options)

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


class HoleThreeNumbersInTheLastAnswerTest(AskTest):
    """구멍 다: 마지막 답을 내보내기 전에 본다. 답에 든 금액과 쉼표가 든 수가 모두 그 실행에서 스크립트가 낸 글에 있는가.

    스크립트가 내지 않은 것이 하나라도 있으면 답을 내보내지 않고, 무엇이 걸렸는지 기록하고 "세무사 확인 필요"로 넘긴다.
    """

    CALCULATED = (A_CASE, stub.RUN_CALCULATION, "거래가 다 있어 계산한다.")

    def test_an_answer_that_only_copies_the_script_goes_out_as_it_is(self):
        answer = ask.ask(QUESTION, runner=self.choosing(self.CALCULATED), environ={}, today=date(2026, 12, 14))
        self.assertIn(o.decide(A_CASE)["답"], answer)
        self.assertRegex(answer, r"\d,\d{3}원")
        line = self.lines()[0]
        self.assertEqual((line["답"], line["걸린 금액"], line["옮긴 글이 그대로 있는가"]), ("나왔다", [], True))

    def test_an_amount_the_script_did_not_give_stops_the_answer(self):
        for added in ("지방소득세 40,814원을 더 낸다.", "모두 448,954원이다.", "약 41만원이다.", "세금은 4억원을 넘지 않는다.", "합치면 448,954 이다."):
            with self.subTest(added=added):
                self.log.unlink(missing_ok=True)
                self.pending.unlink(missing_ok=True)
                answer = ask.ask(QUESTION, runner=self.choosing(self.CALCULATED, answer="<옮긴 글>\n" + added + "\n"), environ={}, today=date(2026, 12, 14))
                self.assertTrue(answer.startswith("세무사 확인 필요."))
                self.assertNotRegex(answer, r"\d원|\d,\d{3}|\d만")
                self.assertNotIn("납부할 세액", answer, "총괄의 답은 한 글자도 내보내지 않는다")
                line = self.lines()[0]
                self.assertEqual(line["답"], ask.HELD)
                self.assertEqual(len(line["걸린 금액"]), 1)
                self.assertIn(line["걸린 금액"][0].replace(" ", ""), added.replace(" ", ""))
                kept = pending_items.read(self.pending)
                self.assertEqual([(one[pending_items.PERSON], one[pending_items.KIND]) for one in kept], [("김하늘", ask.KIND_HELD)])
                self.assertTrue(kept[0][pending_items.ITEM].startswith("세무사 확인 필요"))

    def test_an_amount_written_another_way_is_stopped_too(self):
        """스크립트가 낸 금액을 다르게 적은 것도 스크립트가 낸 글에 없는 글이다 (한 글자도 바꾸지 않는다)."""
        answer = ask.ask(QUESTION, runner=self.choosing(self.CALCULATED, answer="납부할 세액은 40만 8,140원이다.\n"), environ={}, today=date(2026, 12, 14))
        self.assertTrue(answer.startswith("세무사 확인 필요."))

    def test_an_amount_without_any_run_of_the_script_never_goes_out(self):
        answer = ask.ask(QUESTION, runner=lambda *a, **k: Done(stdout="세금은 408,140원이다.\n"), environ={}, today=date(2026, 12, 14))
        self.assertNotIn("408,140", answer)
        self.assertEqual(self.lines()[0]["걸린 금액"], ["408,140원"])

    def test_an_amount_that_is_only_in_the_question_is_stopped(self):
        """사용자가 정함 (2026-12-14): 질문에 적힌 금액을 답이 되풀이해도 걸리게 둔다."""
        question = "7억 5,000만원짜리 집을 사면 취득세가 얼마야?"
        answer = ask.ask(question, runner=self.choosing((A_CASE, stub.ASK_USER, "더 알아야 한다."), answer="7억 5,000만원짜리 집이라고 하셨다.\n<옮긴 글>\n"), environ={}, today=date(2026, 12, 14))
        self.assertTrue(answer.startswith("세무사 확인 필요."))

    def test_amounts_from_a_stopped_try_and_a_taken_one_are_both_from_the_script(self):
        answer = ask.ask(QUESTION, runner=self.choosing((A_CASE, stub.NOT_THIS_TAX, "대상이 아닌 것 같다."), self.CALCULATED), environ={}, today=date(2026, 12, 14))
        self.assertIn(o.decide(A_CASE)["답"], answer)

    def test_in_a_question_asking_for_trade_advice_a_stopped_answer_is_closed_by_declining(self):
        """사용자가 정함 (2026-12-14): 권유를 구하는 질문에서 금액 검사에 걸렸을 때도 거절로 닫는다."""
        advice = {**A_CASE, "사고팔라는 권유를 구하는가": "예"}
        runner = self.choosing((advice, stub.DECLINE_TRADE_ADVICE, "권유를 구한다."), answer="<옮긴 글>\n다만 지금 팔면 세금이 408,140원쯤 나온다.\n")
        answer = ask.ask(QUESTION, runner=runner, environ={}, today=date(2026, 12, 14))
        self.assertEqual(answer, o.decide(advice)["답"] + "\n")
        self.assertNotIn("세무사 확인 필요", answer)
        self.assertNotIn("408,140", answer)
        line = self.lines()[0]
        self.assertEqual((line["답"], line["걸린 금액"]), (ask.HELD, ["408,140원"]))
        kept = pending_items.read(self.pending)
        self.assertEqual([(one[pending_items.PERSON], one[pending_items.KIND]) for one in kept], [("김하늘", ask.KIND_HELD)])
        self.assertFalse(kept[0][pending_items.ITEM].startswith("세무사 확인 필요"))

    def test_what_the_check_reads_as_a_number(self):
        script = "납부할 세액: 408,140원\n기본공제 250만원, 2,500,000원"
        for text, caught in [
            ("납부할 세액: 408,140원", []),
            ("기본공제 250만원", []),
            ("408,140 원", []),
            ("408140원", []),
            ("408,141원", ["408,141원"]),
            ("250만 원이 아니라 300만 원", ["300만 원"]),
            ("12,345주를 팔았다", ["12,345"]),
            ("2026년 5월 31일까지, 세율 20%", []),
            ("사백팔만 원", []),
        ]:
            with self.subTest(text=text):
                self.assertEqual(ask.numbers_not_from_the_script(text, [script]), caught)


class NoChoiceNoAnswerTest(AskTest):
    """사용자가 정함 (2026-12-14): 총괄이 행동을 고르지 않고 쓴 답은 내보내지 않는다.

    판단 스크립트를 한 번도 부르지 않은 경우와, 부르기는 했지만 받아들여진 행동이 없고 끝에도 닿지 않은 채로 답을 쓴 경우가 같다.
    """

    def assert_not_chosen(self, answer, ran):
        self.assertEqual(answer, ask.NOT_CHOSEN_ANSWER + "\n")
        self.assertTrue(answer.startswith("총괄이 행동을 고르지 않았다. 답을 만들지 않았다."))
        self.assertNotIn("총괄이 지어낸 답", answer)
        line = self.lines()[0]
        self.assertEqual((line["답"], line["판단 스크립트를 돌린 횟수"], line["행동"]), (ask.NOT_CHOSEN, ran, []))

    def test_an_answer_written_without_running_the_script_does_not_go_out(self):
        answer = ask.ask(QUESTION, runner=lambda *a, **k: Done(stdout="총괄이 지어낸 답이다. 세금은 걱정하지 않아도 된다.\n"), environ={}, today=date(2026, 12, 14))
        self.assert_not_chosen(answer, ran=0)
        kept = pending_items.read(self.private)
        self.assertEqual([(one[pending_items.PERSON], one[pending_items.KIND]) for one in kept], [("", pending_items.KIND_NOT_CHOSEN)], "관찰이 없으면 커밋되지 않는 자리에 둔다")
        self.assertEqual(pending_items.read(self.pending), [])

    def test_an_answer_written_after_only_stopped_tries_does_not_go_out(self):
        runner = self.choosing((SEEN, stub.RUN_CALCULATION, "계산한다."), (SEEN, stub.NOT_THIS_TAX, "대상이 아니다."), answer="총괄이 지어낸 답이다.\n")
        answer = ask.ask(QUESTION, runner=runner, environ={}, today=date(2026, 12, 14))
        self.assert_not_chosen(answer, ran=2)
        kept = pending_items.read(self.pending)
        self.assertEqual([(one[pending_items.PERSON], one[pending_items.KIND]) for one in kept], [("오세린", pending_items.KIND_NOT_CHOSEN)])
        self.assertFalse(kept[0][pending_items.ITEM].startswith("세무사 확인 필요"))

    def test_an_answer_after_the_end_is_reached_goes_out(self):
        tries = [(SEEN, stub.RUN_CALCULATION, "계산한다.")] * gate.TRIES
        answer = ask.ask(QUESTION, runner=self.choosing(*tries), environ={}, today=date(2026, 12, 14))
        self.assertIn(gate.END_ANSWER, answer)
        self.assertEqual(self.lines()[0]["답"], "나왔다")

    def test_an_answer_after_a_taken_choice_goes_out(self):
        answer = ask.ask(QUESTION, runner=self.choosing((SEEN, stub.HAND_OFF, "증여가 끼어 있다.")), environ={}, today=date(2026, 12, 14))
        self.assertIn(o.decide(SEEN)["답"], answer)


class PendingListShowsKindsTest(unittest.TestCase):
    """사용자가 정함 (2026-12-14): 대기 항목을 볼 때도 갈래를 따로 센다."""

    def test_the_list_shows_the_kind_of_each_item_and_counts_by_kind(self):
        import io
        from contextlib import redirect_stdout

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pending.json"
            day = date(2026, 12, 14)
            pending_items.record(["세무사 확인 필요: 증여"], "오세린", "", stub.HAND_OFF, day, path)
            pending_items.record([gate.END_ITEM], "김하늘", "A", stub.HAND_OFF, day, path, kind=gate.KIND_END)
            pending_items.record([ask.HELD_ITEM], "박서연", "C", stub.HAND_OFF, day, path, kind=ask.KIND_HELD)
            pending_items.record([ask.NOT_CHOSEN_ITEM], "한지호", "F", "", day, path, kind=pending_items.KIND_NOT_CHOSEN)
            out = io.StringIO()
            with redirect_stdout(out):
                pending_items.main([], path)
        said = out.getvalue()
        self.assertIn(f"김하늘: {gate.END_ITEM} (처음 적힌 날 2026-12-14, 갈래: {gate.KIND_END})", said)
        self.assertIn("오세린: 세무사 확인 필요: 증여 (처음 적힌 날 2026-12-14)\n", said)
        self.assertIn(f"남아 있는 항목의 갈래별 수: {pending_items.NO_KIND} 1건, {gate.KIND_END} 1건, {ask.KIND_HELD} 1건, {pending_items.KIND_NOT_CHOSEN} 1건", said)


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
