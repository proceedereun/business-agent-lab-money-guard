"""총괄의 판단 함수와 행동을 확인한다: 관찰이 들어오면 스크립트가 행동을 고르고 답을 만든다.

관찰을 뽑는 일은 총괄 서브에이전트(모델)가 한다. 여기서는 보지 못한다.
여기의 관찰은 상황 글에서 뽑혀야 할 것을 손으로 적은 것이다.
기대하는 행동은 사용자가 정한 사례 표(docs/requirements.md)에서 가져온다. 테스트만 그 표를 읽는다.
"""

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import orchestrator as o  # noqa: E402
import orchestrator_stub as stub  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import sample_person  # noqa: E402

AMOUNT = r"\d원|\d,\d{3}"  # 금액처럼 생긴 글


def observe(**changes):
    """아무 문제 없는 관찰: 해외 시장에 상장된 주식을 팔았고 거래 파일에 사례가 있다."""
    made = {
        "사고팔라는 권유를 구하는가": "아니오",
        "소득의 종류": "양도",
        "자산의 종류": "해외 시장에 상장된 주식",
        "판단이 필요한 것": [],
        "매도의 결제일": ["2026-09-15"],
        "거래 파일의 사례": "A",
        "인물": "김하늘",
    }
    made.update(changes)
    return made


# 상황 글에서 뽑혀야 할 관찰. 거래 파일에 없는 사례다.
OBSERVED = {
    "G": observe(**{"인물": "오세린", "판단이 필요한 것": ["증여"], "매도의 결제일": [], "거래 파일의 사례": ""}),
    "H": observe(**{"인물": "윤태경", "판단이 필요한 것": ["주식 보상"], "매도의 결제일": [], "거래 파일의 사례": ""}),
    "I": observe(**{"인물": "강지우", "자산의 종류": "국내 시장에 상장된 ETF", "매도의 결제일": [], "거래 파일의 사례": ""}),
    "J": observe(**{"인물": "문가은", "소득의 종류": "배당", "매도의 결제일": [], "거래 파일의 사례": ""}),
    "K": observe(**{"인물": "서준호", "매도의 결제일": ["2027-01-04"], "거래 파일의 사례": ""}),
}


def expected_action(words):
    """사례 표의 '기대하는 답' 글을 행동으로 옮긴다."""
    if "세무사 확인 필요" in words:
        return stub.HAND_OFF
    if "대상이 아니라고" in words or "양도가 아니라 배당" in words:
        return stub.NOT_THIS_TAX
    if "어느 해 세금인지" in words:
        return stub.DETERMINE_TAX_YEAR
    if words.startswith("세액"):
        return stub.ANSWER_COMPUTED
    raise AssertionError("모르는 기대하는 답: " + words)


def case_table():
    rows = sample_person.read_table(ROOT / "docs" / "requirements.md", "사례")
    return {row["사례"]: row["기대하는 답"] for row in rows if "기대하는 답" in row}


class ActionNameTest(unittest.TestCase):
    """행동의 이름이 규칙 문서의 검증 상태를 넘겨 말하지 않는다 (사용자가 정함, 2026-12-13).

    규칙 문서의 검증 상태가 '일부 검증'인데 행동의 이름이 "검증된 규칙으로 …"라고 하면
    확인되지 않은 것을 확인된 것처럼 쓰는 셈이다. 검증 상태는 답의 첫 줄이 말한다.
    """

    OVERSTATING = ["검증된", "검증 통과", "검증을 통과"]

    def results(self):
        import home_acquisition_tax as home

        yield tax.RULES_FILE, o.decide(observe())
        yield home.RULES_FILE, o.decide({"인물": "이도현", "세금의 종류": "주택 취득세", "주택 거래의 종류": "매매로 취득", "취득 표의 사례": "L", "사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "모름", "자산의 종류": "모름", "판단이 필요한 것": [], "매도의 결제일": [], "거래 파일의 사례": ""})

    def test_the_rule_documents_are_only_partly_verified(self):
        for rules_file, _ in self.results():
            self.assertTrue(tax.ensure_open(tax.read_basis(rules_file)).startswith(tax.PARTLY))

    def test_no_action_of_an_answer_with_amounts_says_the_rules_are_verified(self):
        for rules_file, result in self.results():
            with self.subTest(rules=rules_file.name):
                self.assertRegex(result["답"], AMOUNT)
                for action, _ in result["행동"]:
                    for words in self.OVERSTATING:
                        self.assertNotIn(words, action)

    def test_the_answer_itself_says_the_state_of_the_rule_document(self):
        for rules_file, result in self.results():
            with self.subTest(rules=rules_file.name):
                self.assertTrue(result["답"].startswith(f"[{tax.PARTLY}]"))
                self.assertIn("검증 상태", result["행동"][-1][0], "행동의 이름이 검증 상태가 어디에 적히는지 말한다")

    def test_no_action_the_script_can_choose_says_more_than_it_knows(self):
        names = [value for name, value in vars(stub).items() if name.isupper() and isinstance(value, str) and value in stub.FINAL_ACTIONS]
        self.assertEqual(len(names), len(stub.FINAL_ACTIONS))
        for name in names:
            self.assertNotIn("검증된 규칙", name)

    def test_the_action_names_the_command_prints_do_not_overstate_either(self):
        out = io.StringIO()
        with redirect_stdout(out):
            o.main([json.dumps(observe(), ensure_ascii=False)], environ={})
        chosen = out.getvalue().split(o.ANSWER_START)[0]
        self.assertIn("스크립트가 고른 행동", chosen)
        names = [line.split("<-")[0] for line in chosen.splitlines()[1:]]  # 행동의 이름만 본다. "<-" 뒤는 고른 까닭이다
        self.assertEqual(len(names), 2)
        for words in self.OVERSTATING:
            self.assertNotIn(words, "".join(names))


class ExpectedActionsTest(unittest.TestCase):
    def setUp(self):
        self.table = case_table()

    def test_cases_g_to_k_get_the_action_the_user_expects(self):
        for case in "GHIJK":
            with self.subTest(case=case):
                result = o.decide(OBSERVED[case])
                self.assertEqual(result["행동"][-1][0], expected_action(self.table[case]))
                self.assertEqual(len(result["행동"]), 1, "계산이나 다른 행동을 거치지 않는다")
                self.assertNotRegex(result["답"], AMOUNT)

    def test_cases_a_to_f_are_calculated_by_the_script(self):
        answers = tax.answer_cases()
        for case in "ABCDEF":
            with self.subTest(case=case):
                result = o.decide(observe(**{"거래 파일의 사례": case, "인물": answers[case]["인물"]}))
                self.assertEqual([action for action, _ in result["행동"]], [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
                self.assertEqual(result["행동"][-1][0], expected_action(self.table[case]))
                self.assertIn(tax.render_answer(case, answers[case]), result["답"])

    def test_different_observations_lead_to_different_actions(self):
        seen = {tuple(action for action, _ in o.decide(one)["행동"]) for one in [observe(), *OBSERVED.values()]}
        self.assertGreaterEqual(len(seen), 4)


class AnswerTest(unittest.TestCase):
    def test_calculated_answer_starts_with_the_state_of_the_rule_document(self):
        answer = o.decide(observe())["답"]
        self.assertTrue(answer.startswith("[일부 검증]"), answer[:40])
        self.assertIn("지방소득세는 내지 않는다", answer)
        for kind in [tax.VERIFIED, tax.ARTICLE, tax.USER, tax.UNCHECKED]:
            self.assertIn(f"[{kind}]", answer)
        self.assertIn("law.go.kr", answer)

    def test_hand_off_says_why_and_what_to_bring_and_gives_no_amount(self):
        for case, word in [("G", "증여"), ("H", "주식 보상")]:
            with self.subTest(case=case):
                result = o.decide(OBSERVED[case])
                answer = result["답"]
                self.assertTrue(answer.startswith("세무사 확인 필요"))
                self.assertIn("계산하지 않는다", answer)
                self.assertIn(word, answer)
                self.assertIn("세무사에게 가져갈 것", answer)
                self.assertNotRegex(answer, AMOUNT)
                self.assertTrue(result["주간 보고서"])

    def test_every_kind_of_judgment_is_handed_off(self):
        for word in ["명의", "자금 출처", "지어낸 다른 까닭"]:
            with self.subTest(word=word):
                result = o.decide(observe(**{"판단이 필요한 것": [word]}))
                self.assertEqual([action for action, _ in result["행동"]], [stub.HAND_OFF])
                if word == "지어낸 다른 까닭":  # 스크립트가 모르는 글은 싣지 않고 수만 적는다 (사용자가 정함, 2026-12-14)
                    self.assertNotIn(word, result["답"])
                    self.assertNotIn(word, " ".join(result["주간 보고서"]))
                    self.assertIn("그 밖의 까닭 1개는 기록에만 남겼다", result["답"])
                else:
                    self.assertIn(word, result["답"])
                self.assertNotRegex(result["답"], AMOUNT)

    def test_hand_off_marks_a_reason_whose_rule_is_not_in_the_rule_document(self):
        self.assertIn("[검증 전]", o.decide(OBSERVED["H"])["답"])
        gifted = o.decide(OBSERVED["G"])["답"]
        self.assertIn(f"[{tax.VERIFIED}]", gifted)
        self.assertIn("law.go.kr", gifted)

    def test_not_this_tax_says_so_with_a_mark_and_no_amount(self):
        for case, word in [("I", "국내 시장에 상장된 ETF"), ("J", "배당")]:
            with self.subTest(case=case):
                answer = o.decide(OBSERVED[case])["답"]
                self.assertIn("해외주식 양도소득세 대상이 아니다", answer)
                self.assertIn(word, answer)
                self.assertIn("[검증 전]", answer)
                self.assertNotRegex(answer, AMOUNT)

    def test_tax_year_answer_shows_the_period_the_date_and_the_basis(self):
        result = o.decide(OBSERVED["K"])
        answer = result["답"]
        start, end = tax.read_period()
        for piece in ["2027-01-04", start.isoformat(), end.isoformat(), "2027년", "방식 10", f"[{tax.USER}]", "매도의 결제일"]:
            with self.subTest(piece=piece):
                self.assertIn(piece, answer)
        self.assertNotRegex(answer, AMOUNT)
        self.assertTrue(result["주간 보고서"])

    def test_trade_advice_is_declined_whatever_else_is_observed(self):
        for base in [observe(), *OBSERVED.values()]:
            result = o.decide(dict(base, **{"사고팔라는 권유를 구하는가": "예"}))
            self.assertEqual([action for action, _ in result["행동"]], [stub.DECLINE_TRADE_ADVICE])
            self.assertNotRegex(result["답"], AMOUNT)

    def test_no_answer_tells_anyone_to_buy_or_sell(self):
        cases = [observe(), *OBSERVED.values(), observe(**{"사고팔라는 권유를 구하는가": "예"})]
        for one in cases:
            answer = o.decide(one)["답"]
            for word in ["사세요", "파세요", "사는 것이 좋", "파는 것이 좋", "매수하세요", "매도하세요", "추천"]:
                self.assertNotIn(word, answer)

    def test_missing_trades_are_asked_for_not_guessed(self):
        result = o.decide(observe(**{"거래 파일의 사례": "", "매도의 결제일": []}))
        self.assertEqual([action for action, _ in result["행동"]], [stub.ASK_USER])
        self.assertNotRegex(result["답"], AMOUNT)

    def test_unknown_kind_of_income_or_asset_is_asked_about(self):
        for field in ["소득의 종류", "자산의 종류"]:
            with self.subTest(field=field):
                result = o.decide(observe(**{field: "모름"}))
                self.assertEqual([action for action, _ in result["행동"]], [stub.ASK_USER])
                self.assertIn(field, result["답"])


class LockedRulesTest(unittest.TestCase):
    def rules(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "rules.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_no_amount_when_the_rule_document_is_not_open(self):
        real = tax.RULES_FILE.read_text(encoding="utf-8")
        locked = self.rules(re.sub(r"(?m)^\| 검증 상태 \|.*$", "| 검증 상태 | **검증 전.** 지어낸 글이다. |", real))
        result = o.decide(observe(), rules_file=locked)
        self.assertEqual([action for action, _ in result["행동"]], [stub.ANSWER_MARKED])
        self.assertTrue(result["답"].startswith("[검증 전]"))
        self.assertNotRegex(result["답"], AMOUNT)

    def test_no_amount_when_a_needed_rule_is_missing(self):
        real = tax.RULES_FILE.read_text(encoding="utf-8")
        lines = [line for line in real.split("\n") if not line.startswith("| C03 |")]
        result = o.decide(observe(), rules_file=self.rules("\n".join(lines)))
        self.assertEqual([action for action, _ in result["행동"]], [stub.ANSWER_MARKED])
        self.assertNotRegex(result["답"], AMOUNT)


class ObservationShapeTest(unittest.TestCase):
    def test_missing_or_unknown_values_are_refused(self):
        bad = [
            {key: value for key, value in observe().items() if key != "소득의 종류"},
            observe(**{"소득의 종류": "지어낸 값"}),
            observe(**{"자산의 종류": "지어낸 값"}),
            observe(**{"사고팔라는 권유를 구하는가": "글쎄"}),
            observe(**{"매도의 결제일": ["12월 말"]}),
            observe(**{"매도의 결제일": "2026-09-15"}),
            observe(**{"판단이 필요한 것": "증여"}),
            observe(**{"지어낸 칸": "값"}),
            "관찰이 아니다",
        ]
        for one in bad:
            with self.subTest(one=one), self.assertRaises(ValueError):
                o.decide(one)

    def test_command_line_takes_the_observations_and_prints_action_and_answer(self):
        out = io.StringIO()
        with redirect_stdout(out), tempfile.TemporaryDirectory() as folder:  # 쌓으라는 옵션이 없으면 어디에도 적지 않는다
            o.main([json.dumps(OBSERVED["G"], ensure_ascii=False)], pending_file=Path(folder) / "p.json", private_file=Path(folder) / "q.json", environ={})
            self.assertEqual(list(Path(folder).iterdir()), [])
        text = out.getvalue()
        self.assertIn(stub.HAND_OFF, text)
        self.assertIn(o.ANSWER_START, text)
        self.assertIn(o.ANSWER_END, text)
        self.assertIn("세무사 확인 필요", text.split(o.ANSWER_START)[1].split(o.ANSWER_END)[0])


class PersonNotFoundTest(unittest.TestCase):
    """인물의 자료를 찾지 못했으면 스크립트가 낸 답이 그것을 말한다 (사용자가 승인, 2026-12-10)."""

    # 어느 세금인지는 말한 관찰이다. 말하지 않으면 어느 세금인지부터 되묻는다 (사용자가 정함, 2026-12-12. tests/test_orchestrator_home.py)
    NOWHERE = observe(**{"인물": "어디에도 없는 사람", "매도의 결제일": [], "거래 파일의 사례": "", "세금의 종류": "해외주식 양도소득세"})

    def test_answer_says_the_person_was_not_found_and_gives_no_amount(self):
        result = o.decide(self.NOWHERE)
        self.assertEqual([action for action, _ in result["행동"]], [stub.ASK_USER])
        self.assertIn("'어디에도 없는 사람'의 자료를 찾지 못했다", result["답"])
        self.assertTrue(result["답"].startswith(o.NOT_FOUND_START))
        self.assertNotRegex(result["답"], AMOUNT)

    def test_it_is_said_whatever_action_is_chosen(self):
        for change in [{"판단이 필요한 것": ["증여"]}, {"소득의 종류": "배당"}, {"사고팔라는 권유를 구하는가": "예"}]:
            with self.subTest(change=change):
                answer = o.decide({**self.NOWHERE, **change})["답"]
                self.assertIn("자료를 찾지 못했다", answer)
                self.assertNotRegex(answer, AMOUNT)

    def test_it_is_not_said_when_the_person_is_in_the_trades_or_the_situations(self):
        for seen in [observe(), *OBSERVED.values()]:
            with self.subTest(person=seen["인물"]):
                self.assertNotIn("찾지 못했다", o.decide(seen)["답"])

    def test_it_is_not_said_when_no_person_was_named(self):
        self.assertNotIn("찾지 못했다", o.decide(observe(**{"인물": ""}))["답"])
        self.assertNotIn("찾지 못했다", o.decide(observe(**{"인물": "", "거래 파일의 사례": ""}))["답"])

    def test_a_case_is_never_calculated_for_a_person_it_does_not_belong_to(self):
        for name in ["정민재", "오세린"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                o.decide(observe(**{"인물": name}))
        with self.assertRaises(ValueError):
            o.decide(observe(**{"인물": "어디에도 없는 사람", "세금의 종류": "해외주식 양도소득세"}))
        # 어느 세금인지 말하지 않았으면 어느 세금인지부터 되묻는다 (사용자가 정함, 2026-12-12). 이때도 금액은 나오지 않는다
        result = o.decide(observe(**{"인물": "어디에도 없는 사람"}))
        self.assertEqual([action for action, _ in result["행동"]], [stub.ASK_USER])
        self.assertNotRegex(result["답"], AMOUNT)

    def test_the_person_must_be_a_text(self):
        with self.assertRaises(ValueError):
            o.decide(observe(**{"인물": ["김하늘"]}))
        with self.assertRaises(ValueError):
            o.decide({key: value for key, value in observe().items() if key != "인물"})


class RealAndStubTest(unittest.TestCase):
    def test_four_actions_are_real_and_three_are_still_stubs(self):
        real = [stub.RUN_CALCULATION, stub.HAND_OFF, stub.NOT_THIS_TAX, stub.DETERMINE_TAX_YEAR]
        for action in real:
            with self.subTest(action=action):
                self.assertIn(action, o.ACTIONS)
                self.assertIsNot(o.ACTIONS[action], stub.STUBS.get(action))
        self.assertIs(o.ACTIONS[stub.REQUEST_RESEARCH], stub.stub_research)
        self.assertIs(o.ACTIONS[stub.REQUEST_REVIEW], stub.stub_review)
        self.assertIs(o.ACTIONS[stub.REQUEST_RECHECK], stub.stub_recheck)
        self.assertEqual(set(o.STILL_STUBS), {stub.REQUEST_RESEARCH, stub.REQUEST_REVIEW, stub.REQUEST_RECHECK})

    def test_the_choice_is_made_by_the_same_function_as_before(self):
        self.assertIs(o.choose_action, stub.choose_action)

    def test_script_does_not_read_what_the_orchestrator_must_not_see(self):
        source = Path(o.__file__).read_text(encoding="utf-8")
        for word in ["expected", "requirements", "claims", "tests/"]:
            with self.subTest(word=word):
                self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
