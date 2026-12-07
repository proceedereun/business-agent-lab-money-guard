"""총괄의 판단: 입력이 바뀌면 고르는 행동이 달라지는지 확인한다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import orchestrator_stub as o  # noqa: E402


def actions(state):
    steps, _ = o.run(state)
    return [action for action, _ in steps]


class ChooseActionTest(unittest.TestCase):
    def test_verified_rule_and_full_info_calculates_then_answers(self):
        self.assertEqual(actions(o.new_state()), [o.RUN_CALCULATION, o.ANSWER_VERIFIED])

    def test_missing_rule_goes_through_research_and_review_first(self):
        self.assertEqual(
            actions(o.new_state(rule_status=o.RULE_NONE)),
            [o.REQUEST_RESEARCH, o.REQUEST_REVIEW, o.RUN_CALCULATION, o.ANSWER_VERIFIED],
        )

    def test_rule_rejected_in_review_is_never_calculated(self):
        result = actions(o.new_state(rule_status=o.RULE_NONE, review_will_pass=False))
        self.assertEqual(result, [o.REQUEST_RESEARCH, o.REQUEST_REVIEW, o.REPORT_RULE_FAILED])
        self.assertNotIn(o.RUN_CALCULATION, result)

    def test_stale_rule_is_rechecked_before_calculation(self):
        result = actions(o.new_state(rule_status=o.RULE_STALE))
        self.assertEqual(result[0], o.REQUEST_RECHECK)
        self.assertLess(result.index(o.REQUEST_REVIEW), result.index(o.RUN_CALCULATION))

    def test_unverified_rule_with_urgent_question_answers_marked_without_calculation(self):
        steps, final = o.run(o.new_state(rule_status=o.RULE_NONE, wants_answer_now=True))
        self.assertEqual([a for a, _ in steps], [o.ANSWER_MARKED])
        self.assertIsNone(final["calc_result"])
        self.assertTrue(final["pending_for_report"])

    def test_missing_info_with_default_proceeds_and_reports_it(self):
        state = o.new_state(missing=[{"name": "환율 기준", "default": "규칙 문서에 적힌 기준"}])
        steps, final = o.run(state)
        self.assertEqual(
            [a for a, _ in steps], [o.APPLY_DEFAULT, o.RUN_CALCULATION, o.ANSWER_VERIFIED]
        )
        self.assertTrue(any("환율 기준" in item for item in final["pending_for_report"]))

    def test_missing_info_without_default_asks_and_does_not_calculate(self):
        state = o.new_state(missing=[{"name": "판 가격", "default": None}])
        self.assertEqual(actions(state), [o.ASK_USER])

    def test_judgment_case_is_handed_off_even_if_rule_is_verified(self):
        steps, final = o.run(o.new_state(needs_judgment="명의"))
        self.assertEqual([a for a, _ in steps], [o.HAND_OFF])
        self.assertIsNone(final["calc_result"])
        self.assertTrue(final["pending_for_report"])

    def test_trade_advice_is_declined(self):
        self.assertEqual(actions(o.new_state(asks_trade_advice=True)), [o.DECLINE_TRADE_ADVICE])

    def test_different_inputs_lead_to_different_action_sequences(self):
        sequences = {tuple(actions(state)) for _, state in o.SCENARIOS}
        self.assertGreaterEqual(len(sequences), 9)

    def test_stub_calculation_never_produces_a_number(self):
        _, final = o.run(o.new_state())
        self.assertFalse(any(ch.isdigit() for ch in final["calc_result"]))


class NoCalculationCasesTest(unittest.TestCase):
    """사례 G~K: 세액을 계산하지 않고 기대하는 답을 고르는지 본다."""

    def check_case(self, case):
        _, state, expected_action = o.NO_CALC_CASES[case]
        steps, final = o.run(state)
        self.assertEqual([action for action, _ in steps], [expected_action])
        self.assertIsNone(final["calc_result"])
        return steps[0][1], final

    def test_case_g_gifted_shares_go_to_tax_accountant(self):
        _, final = self.check_case("G")
        self.assertTrue(final["pending_for_report"])

    def test_case_h_rsu_shares_go_to_tax_accountant(self):
        _, final = self.check_case("H")
        self.assertTrue(final["pending_for_report"])

    def test_case_i_domestic_listed_etf_is_not_this_tax(self):
        reason, _ = self.check_case("I")
        self.assertIn("국내 상장", reason)

    def test_case_j_dividend_is_not_a_transfer(self):
        reason, _ = self.check_case("J")
        self.assertIn("배당", reason)

    def test_case_k_tax_year_is_determined_first(self):
        _, final = self.check_case("K")
        self.assertTrue(final["pending_for_report"])

    def test_out_of_scope_wins_over_a_verified_rule_and_full_info(self):
        state = o.new_state(not_this_tax="국내 상장 ETF", rule_status=o.RULE_VERIFIED)
        self.assertEqual(actions(state), [o.NOT_THIS_TAX])


if __name__ == "__main__":
    unittest.main()
