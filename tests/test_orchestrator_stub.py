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
        steps, final = o.run(o.new_state(needs_judgment=True))
        self.assertEqual([a for a, _ in steps], [o.HAND_OFF])
        self.assertIsNone(final["calc_result"])
        self.assertTrue(final["pending_for_report"])

    def test_trade_advice_is_declined(self):
        self.assertEqual(actions(o.new_state(asks_trade_advice=True)), [o.DECLINE_TRADE_ADVICE])

    def test_different_inputs_lead_to_different_action_sequences(self):
        sequences = {tuple(actions(state)) for _, state in o.SCENARIOS}
        self.assertEqual(len(sequences), len(o.SCENARIOS))

    def test_stub_calculation_never_produces_a_number(self):
        _, final = o.run(o.new_state())
        self.assertFalse(any(ch.isdigit() for ch in final["calc_result"]))


if __name__ == "__main__":
    unittest.main()
