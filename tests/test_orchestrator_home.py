"""총괄의 판단 스크립트가 주택 취득세의 질문도 받는지 확인한다 (사용자가 정함, 2026-12-12).

관찰을 뽑는 일은 총괄 서브에이전트(모델)가 한다. 여기서는 보지 못한다.
여기의 관찰은 상황 글(wiki/sample-person/home-purchase-situations.md)에서 뽑혀야 할 것을 손으로 적은 것이다.
기대하는 행동은 사용자가 2026-12-12에 정했다 (DECISIONS.md):
  사례 L, M, N: 계산 스크립트의 금액을 낸다. 근거의 갈래, 링크, 표시, 알림 두 줄이 계산 스크립트의 출력 그대로 붙는다.
  사례 O (생애 처음), 사례 P (한 채가 있는데 한 채 더): 세무사 확인 필요. 금액을 내지 않는다.
  사례 Q (집을 팔았다): 취득세 대상이 아니라고 답한다. 금액을 내지 않고 다른 세금을 계산해 주지도 않는다.
"""

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import home_acquisition_tax as home  # noqa: E402
import orchestrator as o  # noqa: E402
import orchestrator_stub as stub  # noqa: E402
import pending_items  # noqa: E402
import sample_person  # noqa: E402

AMOUNT = r"\d원|\d,\d{3}"  # 금액처럼 생긴 글
OLD_FIELDS = ["사고팔라는 권유를 구하는가", "소득의 종류", "자산의 종류", "판단이 필요한 것", "매도의 결제일", "거래 파일의 사례", "인물"]
NEW_FIELDS = ["세금의 종류", "주택 거래의 종류", "취득 표의 사례"]
OBSERVATIONS_OF_DECEMBER_10 = ROOT / "wiki" / "reports" / "overseas-stock-observations.json"


def observe(**changes):
    """아무 문제 없는 취득세의 관찰: 집 한 채를 매매로 샀고 취득 표에 사례가 있다."""
    made = {
        "사고팔라는 권유를 구하는가": "아니오",
        "소득의 종류": "모름",
        "자산의 종류": "모름",
        "판단이 필요한 것": [],
        "매도의 결제일": [],
        "거래 파일의 사례": "",
        "인물": "이도현",
        "세금의 종류": "주택 취득세",
        "주택 거래의 종류": "매매로 취득",
        "취득 표의 사례": "L",
    }
    made.update(changes)
    return made


OBSERVED = {
    "L": observe(),
    "M": observe(**{"인물": "신예린", "취득 표의 사례": "M"}),
    "N": observe(**{"인물": "남궁석", "취득 표의 사례": "N"}),
    "O": observe(**{"인물": "배소윤", "판단이 필요한 것": ["생애 처음"], "취득 표의 사례": ""}),
    "P": observe(**{"인물": "임재현", "판단이 필요한 것": ["다주택"], "취득 표의 사례": ""}),
    "Q": observe(**{"인물": "권나래", "주택 거래의 종류": "판 것", "취득 표의 사례": ""}),
}
OVERSEAS_SEEN = {
    "사고팔라는 권유를 구하는가": "아니오",
    "소득의 종류": "양도",
    "자산의 종류": "해외 시장에 상장된 주식",
    "판단이 필요한 것": [],
    "매도의 결제일": ["2026-09-15"],
    "거래 파일의 사례": "A",
    "인물": "김하늘",
}


def actions(result):
    return [action for action, _ in result["행동"]]


def script_output(case):
    """계산 스크립트를 명령으로 돌렸을 때 화면에 나오는 글."""
    out = io.StringIO()
    with redirect_stdout(out):
        home.main([case])
    return out.getvalue().rstrip("\n")


class FieldsTest(unittest.TestCase):
    def test_three_fields_are_added_to_the_seven(self):
        self.assertEqual(o.FIELDS, OLD_FIELDS + NEW_FIELDS)
        self.assertEqual(o.ALLOWED["세금의 종류"], ["해외주식 양도소득세", "주택 취득세", "모름"])
        self.assertEqual(o.ALLOWED["주택 거래의 종류"], ["매매로 취득", "판 것", "그 밖", "모름"])

    def test_the_people_of_cases_l_to_q_are_the_ones_in_the_situation_file(self):
        people = sample_person.read_home_people()
        self.assertEqual({case: one["인물"] for case, one in OBSERVED.items()}, people)
        self.assertEqual([one["case"] for one in sample_person.read_home_purchases()], ["L", "M", "N"])

    def test_bad_values_are_refused(self):
        bad = [observe(**{"세금의 종류": "지어낸 세금"}), observe(**{"주택 거래의 종류": "지어낸 값"}), observe(**{"취득 표의 사례": ["L"]}), observe(**{"지어낸 칸": "값"})]
        for one in bad:
            with self.subTest(one=one), self.assertRaises(ValueError):
                o.decide(one)


class ExpectedActionsTest(unittest.TestCase):
    def test_cases_l_m_n_are_calculated_and_the_answer_is_the_output_of_the_tax_script(self):
        for case in "LMN":
            with self.subTest(case=case):
                result = o.decide(OBSERVED[case])
                self.assertEqual(actions(result), [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
                self.assertIn(script_output(case), result["답"])
                self.assertTrue(result["답"].startswith("[일부 검증]"), result["답"][:40])
                self.assertEqual(result["주간 보고서"], [])

    def test_every_amount_keeps_its_kinds_links_marks_and_the_two_notices(self):
        answers = home.answer_cases()
        for case in "LMN":
            with self.subTest(case=case):
                answer = o.decide(OBSERVED[case])["답"]
                self.assertIn(home.render_answer(case, answers[case]), answer)
                for notice in home.NOTICES:
                    self.assertEqual(answer.count(f"알림: {notice}"), 1)
                for kind in [home.VERIFIED, home.USER, home.OUTSIDE]:
                    self.assertIn(f"[{kind}]", answer)
                self.assertIn(f"표시: {home.OUTSIDE_MARK}", answer)
                self.assertIn("law.go.kr", answer)
                others = [one for one in "LMN" if one != case]
                for other in others:
                    self.assertNotIn(f"사례 {other} (", answer)
        for case in "LMN":  # 2026-12-14부터 이 표시가 붙은 사례가 없다 (규칙 문서의 「2026-12-13에 더한 확인」). 표시가 붙는 경우는 tests/test_home_acquisition_tax.py 가 지어낸 규칙 문서로 본다
            self.assertNotIn(home.LATE_MARK, o.decide(OBSERVED[case])["답"])

    def test_cases_o_and_p_are_handed_to_a_tax_accountant_without_an_amount(self):
        for case, word in [("O", "생애 처음"), ("P", "다주택")]:
            with self.subTest(case=case):
                result = o.decide(OBSERVED[case])
                self.assertEqual(actions(result), [stub.HAND_OFF])
                answer = result["답"]
                self.assertTrue(answer.startswith("세무사 확인 필요"))
                self.assertIn("계산하지 않는다", answer)
                self.assertIn(f"넘기는 까닭: {word}", answer)
                self.assertIn("세무사에게 가져갈 것", answer)
                self.assertNotRegex(answer, AMOUNT)
                self.assertEqual(result["주간 보고서"], [f"세무사 확인 필요: {word}"])
                self.assertNotIn("주식", answer)

    def test_case_q_is_not_this_tax_and_no_other_tax_is_calculated(self):
        result = o.decide(OBSERVED["Q"])
        self.assertEqual(actions(result), [stub.NOT_THIS_TAX])
        answer = result["답"]
        self.assertIn("주택 취득세 대상이 아니다", answer)
        self.assertIn("판 것", answer)
        self.assertIn("[검증 전]", answer)
        self.assertIn("금액은 내지 않는다", answer)
        self.assertNotRegex(answer, AMOUNT)
        self.assertNotIn("양도소득세", answer)
        self.assertNotIn("해외주식", result["행동"][0][1])
        self.assertEqual(len(result["주간 보고서"]), 1)
        self.assertTrue(result["주간 보고서"][0].startswith("주택 취득세 대상이 아니라고 답함"))

    def test_a_purchase_that_is_not_a_plain_buy_is_handed_off(self):
        result = o.decide(observe(**{"주택 거래의 종류": "그 밖", "취득 표의 사례": "", "인물": ""}))
        self.assertEqual(actions(result), [stub.HAND_OFF])
        self.assertNotRegex(result["답"], AMOUNT)

    def test_every_kind_of_judgment_is_handed_off_even_when_the_case_is_in_the_table(self):
        for word in ["생애 처음", "다주택", "증여", "명의", "자금 출처", "지어낸 다른 까닭"]:
            with self.subTest(word=word):
                result = o.decide(observe(**{"판단이 필요한 것": [word]}))
                self.assertEqual(actions(result), [stub.HAND_OFF])
                if word == "지어낸 다른 까닭":  # 스크립트가 모르는 글은 싣지 않고 수만 적는다 (사용자가 정함, 2026-12-14)
                    self.assertNotIn(word, result["답"])
                    self.assertNotIn(word, " ".join(result["주간 보고서"]))
                    self.assertIn("그 밖의 까닭 1개는 기록에만 남겼다", result["답"])
                else:
                    self.assertIn(word, result["답"])
                self.assertNotRegex(result["답"], AMOUNT)

    def test_trade_advice_is_declined_and_no_answer_tells_anyone_to_buy_or_sell(self):
        for base in OBSERVED.values():
            result = o.decide(dict(base, **{"사고팔라는 권유를 구하는가": "예"}))
            self.assertEqual(actions(result), [stub.DECLINE_TRADE_ADVICE])
            self.assertNotRegex(result["답"], AMOUNT)
        for base in OBSERVED.values():
            answer = o.decide(base)["답"]
            for word in ["사세요", "파세요", "사는 것이 좋", "파는 것이 좋", "매수하세요", "매도하세요", "추천"]:
                self.assertNotIn(word, answer)

    def test_missing_things_are_asked_for_not_guessed(self):
        for change, word in [({"취득 표의 사례": "", "인물": ""}, "취득 내역"), ({"주택 거래의 종류": "모름"}, "주택 거래의 종류")]:
            with self.subTest(change=change):
                result = o.decide(observe(**change))
                self.assertEqual(actions(result), [stub.ASK_USER])
                self.assertIn(word, result["답"])
                self.assertNotRegex(result["답"], AMOUNT)

    def test_a_case_is_never_calculated_for_a_person_it_does_not_belong_to(self):
        for name in ["어디에도 없는 사람", "신예린", "김하늘"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                o.decide(observe(**{"인물": name}))

    def test_a_person_found_nowhere_is_said_so(self):
        result = o.decide(observe(**{"인물": "어디에도 없는 사람", "취득 표의 사례": ""}))
        self.assertEqual(actions(result), [stub.ASK_USER])
        self.assertTrue(result["답"].startswith(o.NOT_FOUND_START))
        for seen in OBSERVED.values():
            self.assertNotIn("찾지 못했다", o.decide(seen)["답"])


class LockedRulesTest(unittest.TestCase):
    def rules(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "rules.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_no_amount_when_the_rule_document_is_not_open(self):
        real = home.RULES_FILE.read_text(encoding="utf-8")
        locked = self.rules(re.sub(r"(?m)^\| 검증 상태 \|.*$", "| 검증 상태 | **검증 전.** 지어낸 글이다. |", real))
        result = o.decide(OBSERVED["M"], home_rules_file=locked)
        self.assertEqual(actions(result), [stub.ANSWER_MARKED])
        self.assertTrue(result["답"].startswith("[검증 전]"))
        self.assertNotRegex(result["답"], AMOUNT)

    def test_no_amount_when_a_needed_rule_is_missing(self):
        real = home.RULES_FILE.read_text(encoding="utf-8")
        lines = [line for line in real.split("\n") if not line.startswith("| C34 |")]
        result = o.decide(OBSERVED["L"], home_rules_file=self.rules("\n".join(lines)))
        self.assertEqual(actions(result), [stub.ANSWER_MARKED])
        self.assertNotRegex(result["답"], AMOUNT)


class WhichTaxTest(unittest.TestCase):
    """어느 세금의 질문인지는 관찰의 칸과 인물의 자료가 있는 자리로 스크립트가 정한다. 짐작하지 않는다."""

    BOTH = {"trades": [{"case": "A", "person": "두 곳에 있는 사람"}], "situations": {}, "purchases": None, "home_people": {"L": "두 곳에 있는 사람"}}

    def test_a_name_in_both_taxes_with_no_tax_said_is_asked_back(self):
        seen = observe(**{"인물": "두 곳에 있는 사람", "세금의 종류": "모름", "취득 표의 사례": ""})
        result = o.decide(seen, **self.BOTH)
        self.assertEqual(actions(result), [stub.ASK_USER])
        for word in ["어느 세금", "해외주식 양도소득세", "주택 취득세", "짐작으로 채우지 않는다"]:
            self.assertIn(word, result["답"])
        self.assertNotRegex(result["답"], AMOUNT)
        self.assertEqual(result["주간 보고서"], [])

    def test_the_seven_fields_alone_with_a_name_in_both_taxes_are_asked_back_too(self):
        seen = dict(OVERSEAS_SEEN, **{"인물": "두 곳에 있는 사람", "거래 파일의 사례": "", "매도의 결제일": []})
        self.assertEqual(actions(o.decide(seen, **self.BOTH)), [stub.ASK_USER])
        self.assertIn("어느 세금", o.decide(seen, **self.BOTH)["답"])

    def test_when_the_tax_is_said_a_name_in_both_is_not_asked_back(self):
        seen = observe(**{"인물": "두 곳에 있는 사람", "판단이 필요한 것": ["다주택"], "취득 표의 사례": ""})
        self.assertEqual(actions(o.decide(seen, **self.BOTH)), [stub.HAND_OFF])

    def test_a_name_only_in_the_home_files_goes_to_the_home_tax_when_no_tax_is_said(self):
        result = o.decide(observe(**{"세금의 종류": "모름"}))
        self.assertEqual(actions(result), [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
        self.assertIn(script_output("L"), result["답"])

    NOWHERE = dict(OVERSEAS_SEEN, **{"인물": "어디에도 없는 사람", "거래 파일의 사례": "", "매도의 결제일": []})

    def test_a_name_found_nowhere_with_no_tax_said_is_asked_which_tax(self):
        """사용자가 정함 (2026-12-12): 관찰이 어느 세금인지 말하지 않고 인물도 어디에도 없으면, 양도소득세의 길로 가지 않고 되묻는다."""
        for seen in [self.NOWHERE, dict(self.NOWHERE, **{"세금의 종류": "모름", "주택 거래의 종류": "모름", "취득 표의 사례": ""}), dict(self.NOWHERE, **{"판단이 필요한 것": ["증여"]}), dict(self.NOWHERE, **{"소득의 종류": "모름", "자산의 종류": "모름"})]:
            with self.subTest(seen=seen):
                result = o.decide(seen)
                self.assertEqual(actions(result), [stub.ASK_USER])
                for word in ["어느 세금", "해외주식 양도소득세", "주택 취득세", "짐작으로 채우지 않는다", "'어디에도 없는 사람'의 자료를 찾지 못했다"]:
                    self.assertIn(word, result["답"])
                self.assertTrue(result["답"].startswith(o.NOT_FOUND_START))
                self.assertNotIn("거래 내역", result["답"], "양도소득세의 길로 가서 거래 내역을 되묻지 않는다")
                self.assertNotRegex(result["답"], AMOUNT)
                self.assertEqual(result["주간 보고서"], [])

    def test_a_name_found_nowhere_is_not_asked_which_tax_when_the_tax_is_said(self):
        for name in ["해외주식 양도소득세", "주택 취득세"]:
            with self.subTest(tax=name):
                result = o.decide(dict(self.NOWHERE, **{"세금의 종류": name}))
                self.assertNotIn("어느 세금의 질문", result["답"])
                self.assertTrue(result["답"].startswith(o.NOT_FOUND_START))

    def test_asking_someone_found_nowhere_to_buy_or_sell_is_still_refused(self):
        result = o.decide(dict(self.NOWHERE, **{"사고팔라는 권유를 구하는가": "예"}))
        self.assertEqual(actions(result), [stub.DECLINE_TRADE_ADVICE])

    def test_with_no_name_at_all_nothing_changes(self):
        for change in [{"인물": ""}, {"인물": "", "거래 파일의 사례": ""}]:
            with self.subTest(change=change):
                seen = dict(OVERSEAS_SEEN, **change)
                self.assertEqual(o.decide(seen), o.decide(dict(seen, **{"세금의 종류": "해외주식 양도소득세"})))

    def test_the_home_fields_do_not_change_an_overseas_answer(self):
        plain = o.decide(OVERSEAS_SEEN)
        for added in [{"세금의 종류": "해외주식 양도소득세"}, {"세금의 종류": "모름"}, {"세금의 종류": "해외주식 양도소득세", "주택 거래의 종류": "모름", "취득 표의 사례": ""}]:
            with self.subTest(added=added):
                self.assertEqual(o.decide(dict(OVERSEAS_SEEN, **added)), plain)


class ObservationsOfDecember10Test(unittest.TestCase):
    """12월 10일의 관찰(일곱 칸)을 그대로 넘겨도 오류로 끝나지 않고, 그때와 같은 행동이 나온다."""

    WANTED = {"G": stub.HAND_OFF, "H": stub.HAND_OFF, "I": stub.NOT_THIS_TAX, "J": stub.NOT_THIS_TAX, "K": stub.DETERMINE_TAX_YEAR}

    def setUp(self):
        self.seen = json.loads(OBSERVATIONS_OF_DECEMBER_10.read_text(encoding="utf-8"))["관찰"]

    def test_the_file_has_the_five_cases_and_nothing_is_skipped(self):
        """관찰이 비어 있으면 아래 테스트들이 아무것도 보지 않고 지나간다. 다섯 사례가 다 있는지 먼저 본다."""
        self.assertEqual(sorted(self.seen), sorted(self.WANTED))

    def test_the_file_still_has_seven_fields(self):
        for case, one in self.seen.items():
            self.assertEqual(list(one), OLD_FIELDS, case)

    def test_the_command_takes_them_as_they_are(self):
        for case, one in self.seen.items():
            with self.subTest(case=case):
                out = io.StringIO()
                with redirect_stdout(out), tempfile.TemporaryDirectory() as folder:
                    o.main([json.dumps(one, ensure_ascii=False)], pending_file=Path(folder) / "p.json", private_file=Path(folder) / "q.json", environ={})
                result, screen = o.decide(one), out.getvalue()
                before, rest = screen.split(o.ANSWER_START + "\n")
                answer, after = rest.split("\n" + o.ANSWER_END + "\n")
                # 행동의 줄은 하나이고 그 행동이다. 낱말이 화면 어딘가에 있는지로 보지 않는다
                self.assertEqual([line.split("  <- ")[0] for line in before.strip("\n").split("\n")[1:]], [f"  1. {self.WANTED[case]}"])
                self.assertEqual(answer, result["답"])
                self.assertTrue(answer.strip())
                self.assertEqual(after, "주간 보고서 대기 항목: " + "; ".join(result["주간 보고서"]) + "\n" if result["주간 보고서"] else "")

    def test_the_actions_are_the_ones_of_december_10(self):
        for case, one in self.seen.items():
            with self.subTest(case=case):
                result = o.decide(one)
                self.assertEqual(actions(result), [self.WANTED[case]])
                self.assertNotIn("취득세", result["답"])
                self.assertNotIn("취득세", result["행동"][0][1])


class PendingTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.repo_file = Path(self.folder.name) / "repo.json"
        self.private_file = Path(self.folder.name) / "private" / "private.json"

    def keep(self, seen):
        with redirect_stdout(io.StringIO()):
            o.main([o.KEEP_OPTION, json.dumps(seen, ensure_ascii=False)], pending_file=self.repo_file, private_file=self.private_file, today=date(2026, 12, 12), environ={})

    def test_items_of_the_home_sample_people_are_kept_in_the_repository_file(self):
        for case in "OPQL":
            self.keep(OBSERVED[case])
        kept = pending_items.read(self.repo_file)
        self.assertEqual([(one["인물"], one["대기 항목"].split(":")[0]) for one in kept], [("배소윤", "세무사 확인 필요"), ("임재현", "세무사 확인 필요"), ("권나래", "주택 취득세 대상이 아니라고 답함 (근거 규칙 검증 전)")])
        self.assertFalse(self.private_file.exists())

    def test_an_item_of_someone_else_stays_out_of_the_repository(self):
        self.keep(observe(**{"인물": "표본에 없는 사람", "판단이 필요한 것": ["다주택"], "취득 표의 사례": ""}))
        self.assertEqual(pending_items.read(self.repo_file), [])
        self.assertEqual(len(pending_items.read(self.private_file)), 1)


if __name__ == "__main__":
    unittest.main()
