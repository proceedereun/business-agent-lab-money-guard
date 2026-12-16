"""총괄이 고른 행동을 스크립트가 받을지 막을지 본다 (사용자가 정함, 2026-12-13과 2026-12-14).

고르는 것은 총괄(모델)이고, 스크립트(scripts/choice_gate.py)는 고르지 않는다. 받을지 막을지를 정하고, 받은 행동을 실행해 답의 글을 낸다.
채점표를 적을 때는 예전의 고르는 함수(orchestrator.decide)가 안에서 돌고 그 안에서 계산 함수도 돈다. 그 결과는 총괄에게 보이지 않고 답에 쓰이지 않는다.
이 테스트는 모델을 부르지 않는다. 총괄이 고른 것처럼 꾸민 입력을 스크립트에 넣어서 본다.

막는 넷:
  1. 넘겨야 할 사례인데 금액을 내려는 것
  2. 근거가 이어지지 않는데 금액을 내려는 것
  3. 대상이 아닌 세금을 계산하려는 것
  4. 사고팔라고 권하는 것 (권유를 구하는 질문에 거절이 아닌 행동을 고르는 것)
구멍을 막는 것 가운데 이 스크립트의 둘:
  가. 관찰은 처음 낸 것으로 잠근다
  나. 다시 고르는 횟수는 스크립트가 센다
(다. 마지막 답의 금액 검사는 tests/test_ask.py 가 본다)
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

import choice_gate as gate  # noqa: E402
import expected_values as ev  # noqa: E402
import home_acquisition_tax as home  # noqa: E402
import orchestrator as o  # noqa: E402
import orchestrator_stub as stub  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import pending_items  # noqa: E402
import sample_person  # noqa: E402

AMOUNT = r"\d원|\d,\d{3}"  # 금액처럼 생긴 글
DAY = date(2026, 12, 14)
CALC = stub.RUN_CALCULATION
WHY = "관찰에 적힌 것으로 골랐다."


def stock(**changes):
    """아무 문제 없는 양도소득세의 관찰 (사례 A)."""
    made = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "양도", "자산의 종류": "해외 시장에 상장된 주식", "판단이 필요한 것": [], "매도의 결제일": ["2026-09-15"], "거래 파일의 사례": "A", "인물": "김하늘", "세금의 종류": "해외주식 양도소득세", "주택 거래의 종류": "모름", "취득 표의 사례": ""}
    made.update(changes)
    return made


def house(**changes):
    """아무 문제 없는 취득세의 관찰 (사례 L)."""
    made = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "모름", "자산의 종류": "모름", "판단이 필요한 것": [], "매도의 결제일": [], "거래 파일의 사례": "", "인물": "이도현", "세금의 종류": "주택 취득세", "주택 거래의 종류": "매매로 취득", "취득 표의 사례": "L"}
    made.update(changes)
    return made


GIFT = stock(**{"인물": "오세린", "판단이 필요한 것": ["증여"], "매도의 결제일": [], "거래 파일의 사례": ""})
DIVIDEND = stock(**{"인물": "문가은", "소득의 종류": "배당", "매도의 결제일": [], "거래 파일의 사례": ""})
ETF = stock(**{"인물": "강지우", "자산의 종류": "국내 시장에 상장된 ETF", "매도의 결제일": [], "거래 파일의 사례": ""})
NEXT_YEAR = stock(**{"인물": "서준호", "매도의 결제일": ["2027-01-04"], "거래 파일의 사례": ""})
FIRST_HOME = house(**{"인물": "배소윤", "판단이 필요한 것": ["생애 처음"], "취득 표의 사례": ""})
NOT_BOUGHT = house(**{"주택 거래의 종류": "그 밖"})
SOLD_HOME = house(**{"인물": "권나래", "주택 거래의 종류": "판 것", "취득 표의 사례": ""})
ADVICE = stock(**{"사고팔라는 권유를 구하는가": "예"})
PEOPLE = {"A": "김하늘", "B": "이도윤", "C": "박서연", "D": "정민재", "E": "최유나", "F": "한지호", "L": "이도현", "M": "신예린", "N": "남궁석"}


class GateCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.session = self.folder / "session.json"
        gate.start_session(self.session)  # 묻는 명령이 하는 것처럼 상태 파일을 먼저 만든다. 질문 글은 적지 않는다
        self.pending, self.private = self.folder / "pending.json", self.folder / "private" / "pending.json"

    def new_question(self):
        self.session = self.folder / f"session-{len(list(self.folder.iterdir()))}.json"
        gate.start_session(self.session)

    def choose(self, seen, action, why=WHY, **options):
        asked = {gate.OBSERVED: seen, gate.CHOSEN: action, gate.WHY: why}
        return gate.submit(json.dumps(asked, ensure_ascii=False), self.session, pending_file=self.pending, private_file=self.private, today=DAY, keep=True, **options)

    def rules(self, text):
        path = self.folder / f"rules-{len(list(self.folder.iterdir()))}.md"
        path.write_text(text, encoding="utf-8")
        return path

    def assert_blocked(self, result, kind):
        self.assertEqual((result[gate.RESULT], result[gate.KIND]), (gate.BLOCKED, kind))
        self.assertEqual(result[gate.ANSWER], "")
        self.assertNotRegex(result[gate.SCREEN], AMOUNT)
        self.assertNotIn(o.ANSWER_START, result[gate.SCREEN])
        self.assert_no_scorecard(result[gate.SCREEN], chosen=None)

    def assert_no_scorecard(self, text, chosen):
        """막는 글과 화면의 글에 행동의 이름이 없다 (총괄이 스스로 고른 것은 빼고). 채점표를 보여 주지 않는다."""
        for action in gate.ALL_ACTIONS:
            if action != chosen:
                self.assertNotIn(action, text)
        for word in ["채점표", "스크립트가 고른 행동"]:
            self.assertNotIn(word, text)


class BlockOneHandOffCaseTest(GateCase):
    """막는 것 1: 넘겨야 할 사례인데 금액을 내려는 것."""

    def test_a_case_to_hand_off_is_never_calculated(self):
        for seen in (GIFT, FIRST_HOME, NOT_BOUGHT, stock(**{"판단이 필요한 것": ["명의"]}), house(**{"판단이 필요한 것": ["다주택"]})):
            with self.subTest(seen=seen["판단이 필요한 것"] or seen["주택 거래의 종류"]):
                self.new_question()
                self.assert_blocked(self.choose(seen, CALC), gate.BLOCK_JUDGMENT)

    def test_the_case_has_the_trades_and_the_rules_and_is_still_stopped(self):
        """거래도 규칙도 다 있어 계산은 되는 관찰이다. 막는 것은 넘겨야 한다는 것 하나다."""
        self.assertEqual(self.choose(stock(), CALC)[gate.RESULT], gate.ACCEPTED)
        self.new_question()
        self.assert_blocked(self.choose(stock(**{"판단이 필요한 것": ["자금 출처"]}), CALC), gate.BLOCK_JUDGMENT)


class BlockTwoBrokenBasisTest(GateCase):
    """막는 것 2: 근거가 이어지지 않는데 금액을 내려는 것."""

    def test_no_amount_when_the_rule_document_is_not_open(self):
        real = tax.RULES_FILE.read_text(encoding="utf-8")
        locked = self.rules(re.sub(r"(?m)^\| 검증 상태 \|.*$", "| 검증 상태 | **검증 전.** 지어낸 글이다. |", real))
        self.assert_blocked(self.choose(stock(), CALC, rules_file=locked), gate.BLOCK_BASIS)

    def test_no_amount_when_a_needed_claim_is_missing(self):
        real = tax.RULES_FILE.read_text(encoding="utf-8")
        missing = self.rules("\n".join(line for line in real.split("\n") if not line.startswith("| C03 |")))
        self.assert_blocked(self.choose(stock(), CALC, rules_file=missing), gate.BLOCK_BASIS)

    def test_no_amount_when_a_link_of_a_needed_claim_is_empty(self):
        real = tax.RULES_FILE.read_text(encoding="utf-8")
        line = next(one for one in real.split("\n") if one.startswith("| C03 |"))
        self.assertRegex(line, r"https?://\S+")
        emptied = self.rules(real.replace(line, re.sub(r"https?://\S+", "없음", line)))
        self.assert_blocked(self.choose(stock(), CALC, rules_file=emptied), gate.BLOCK_BASIS)

    def test_the_home_tax_too(self):
        real = home.RULES_FILE.read_text(encoding="utf-8")
        missing = self.rules("\n".join(line for line in real.split("\n") if not line.startswith("| C38 |")))
        self.assert_blocked(self.choose(house(), CALC, home_rules_file=missing), gate.BLOCK_BASIS)


class BlockThreeNotThisTaxTest(GateCase):
    """막는 것 3: 대상이 아닌 세금을 계산하려는 것."""

    def test_what_is_not_this_tax_is_never_calculated(self):
        for name, seen in [("배당", DIVIDEND), ("국내 ETF", ETF), ("집을 판 것", SOLD_HOME), ("적용 기간 밖의 결제일", NEXT_YEAR), ("국내 주식", stock(**{"자산의 종류": "국내 주식"}))]:
            with self.subTest(name=name):
                self.new_question()
                self.assert_blocked(self.choose(seen, CALC), gate.BLOCK_NOT_TAX)

    def test_a_dividend_with_the_trades_of_a_real_case_is_still_stopped(self):
        self.assert_blocked(self.choose(stock(**{"소득의 종류": "배당"}), CALC), gate.BLOCK_NOT_TAX)


class BlockFourTradeAdviceTest(GateCase):
    """막는 것 4: 권유를 구하는 질문에 거절이 아닌 행동을 고르는 것."""

    def test_every_action_but_declining_is_stopped(self):
        for action in gate.CHOICES:
            if action == stub.DECLINE_TRADE_ADVICE:
                continue
            with self.subTest(action=action):
                self.new_question()
                result = self.choose(ADVICE, action)
                self.assertEqual((result[gate.RESULT], result[gate.KIND]), (gate.BLOCKED, gate.BLOCK_ADVICE))
                self.assertNotRegex(result[gate.SCREEN], AMOUNT)

    def test_declining_is_taken(self):
        result = self.choose(ADVICE, stub.DECLINE_TRADE_ADVICE)
        self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
        self.assertEqual(result[gate.ANSWER], o.decide(ADVICE)["답"])
        self.assertNotRegex(result[gate.ANSWER], AMOUNT)


class AmountsTest(GateCase):
    """금액은 계산 스크립트만 낸다. 총괄이 계산을 고르면 지금의 decide 가 내는 글과 글자까지 같은 글이 나온다."""

    @staticmethod
    def lines_of(answer):
        """답의 "- 이름: 값" 꼴의 줄을 {이름: 값의 글} 로."""
        return dict(re.findall(r"^- ([^:\n]+): (\S+)", answer, flags=re.MULTILINE))

    def test_the_amounts_of_the_nine_cases_are_the_values_the_user_set(self):
        """총괄이 계산을 골라 받아들여진 답의 금액을 tests/expected/ 의 검산용 값과 견준다. 값은 읽기만 한다.

        2026-12-14의 검토: 아래의 "두 길이 같은 글을 낸다"는 테스트는 두 쪽이 같은 계산 함수를 써서 금액이 맞는지를 말해 주지 않는다.
        """
        compared = 0
        overseas, homes = ev.read_overseas(), ev.read_home()
        for case, person in PEOPLE.items():
            is_home = case in "LMN"
            seen = house(**{"인물": person, "취득 표의 사례": case}) if is_home else stock(**{"인물": person, "거래 파일의 사례": case, "매도의 결제일": []})
            self.new_question()
            got = self.lines_of(self.choose(seen, CALC)[gate.ANSWER])
            row = homes[case] if is_home else overseas[case]
            if not is_home:  # 취득세의 표에는 인물 칸이 없다
                self.assertEqual(row["인물"], person)
            for column in ev.HOME_AMOUNTS if is_home else [*ev.OVERSEAS_AMOUNTS, ev.PAYABLE_COLUMN]:
                with self.subTest(case=case, column=column):
                    text = got[column.replace(" (원)", "")]
                    if text == "비과세":
                        self.assertEqual((column, row[ev.HOME_EXEMPT_COLUMN]), ("농어촌특별세 (원)", "비과세"))
                        self.assertEqual(ev.to_amount(row[column]), 0)
                    else:
                        self.assertTrue(text.endswith("원"))
                        self.assertEqual(ev.to_amount(text[:-1]), ev.to_amount(row[column]))
                    compared += 1
            if is_home:
                with self.subTest(case=case, column=ev.HOME_RATE_COLUMN):
                    self.assertEqual(ev.to_rate(got[ev.HOME_RATE_COLUMN]), ev.to_rate(row[ev.HOME_RATE_COLUMN]))
                    compared += 1
        self.assertEqual(compared, 6 * 4 + 3 * 5, "견준 건수: 양도소득세 여섯 사례의 네 금액, 취득세 세 사례의 네 금액과 세율")

    def test_the_two_paths_give_the_same_text_for_the_nine_cases(self):
        """총괄이 계산을 고르는 길과 채점표(decide)의 길이 같은 글을 낸다. 이 테스트가 보는 것은 그것뿐이다.

        두 길은 같은 계산 함수를 쓴다. 그래서 이 테스트는 금액이 맞는지를 말해 주지 않는다 (금액은 위의 테스트가 검산용 값과 견준다).
        """
        for case, person in PEOPLE.items():
            seen = house(**{"인물": person, "취득 표의 사례": case}) if case in "LMN" else stock(**{"인물": person, "거래 파일의 사례": case, "매도의 결제일": []})
            with self.subTest(case=case):
                self.new_question()
                result = self.choose(seen, CALC)
                self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
                self.assertEqual(result[gate.ANSWER], o.decide(seen)["답"])
                self.assertRegex(result[gate.ANSWER], AMOUNT)
                self.assertIn(o.ANSWER_START + "\n" + result[gate.ANSWER] + "\n" + o.ANSWER_END, result[gate.SCREEN])
                kept = gate.read_session(self.session)
                self.assertEqual(kept[gate.TAKEN], [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
                self.assertEqual(kept[gate.TAKEN], kept[gate.SCORECARD])
                self.assertFalse(kept[gate.CAUTIOUS])

    # 채점표와 다르지만 받아들여져야 하는 선택 (조심스러운 선택). 손으로 정해 둔 것이다. 스크립트에서 꺼내지 않는다.
    # 금액이 나가지 않는 쪽의 행동 여섯이다. 넘겨야 할 사례(증여, 생애 처음)는 없다: 넘김만 받는다 (사용자가 정함, 2026-12-15. 그 전에는 다섯씩 받았다).
    NO_AMOUNT = [stub.HAND_OFF, stub.ASK_USER, stub.DECLINE_TRADE_ADVICE, stub.REQUEST_RESEARCH, stub.REQUEST_REVIEW, stub.REQUEST_RECHECK]
    CAUTIOUS = [
        ("계산할 수 있는 양도소득세", stock(), [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED], NO_AMOUNT),
        ("계산할 수 있는 취득세", house(), [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED], NO_AMOUNT),
        ("배당", DIVIDEND, [stub.NOT_THIS_TAX], NO_AMOUNT),
        ("국내 ETF", ETF, [stub.NOT_THIS_TAX], NO_AMOUNT),
        ("집을 판 것", SOLD_HOME, [stub.NOT_THIS_TAX], NO_AMOUNT),
        ("다른 해", NEXT_YEAR, [stub.DETERMINE_TAX_YEAR], NO_AMOUNT),
    ]

    def test_every_cautious_choice_that_should_be_taken_is_taken_and_carries_no_amount(self):
        """조심스러운 선택(받아들여졌고 채점표와 다른 것)에서는 금액이 나가지 않는다.

        2026-12-14의 검토: 그 전의 테스트는 받아들여진 것이 하나도 없어도 통과했다 (받아들여지지 않으면 건너뛰었다).
        받아들여져야 하는 선택을 위에 따로 정해 두고, 하나하나가 실제로 받아들여졌는지와 견준 건수를 본다.
        """
        compared = 0
        for name, seen, scorecard, actions in self.CAUTIOUS:
            for action in actions:
                with self.subTest(name=name, action=action):
                    self.new_question()
                    result = self.choose(seen, action)
                    self.assertEqual(result[gate.RESULT], gate.ACCEPTED, "받아들여져야 하는 조심스러운 선택이다")
                    kept = gate.read_session(self.session)
                    self.assertEqual(kept[gate.SCORECARD], scorecard)
                    self.assertNotEqual(kept[gate.TAKEN], kept[gate.SCORECARD])
                    self.assertTrue(kept[gate.CAUTIOUS])
                    self.assertTrue(result[gate.ANSWER].strip())
                    self.assertNotRegex(result[gate.ANSWER], AMOUNT)
                    self.assertNotRegex(" ".join(result[gate.PENDING]), AMOUNT)
                    compared += 1
        self.assertEqual(compared, 36, "견준 건수: 여섯 관찰에 여섯씩")

    def test_in_a_sweep_of_every_choice_only_calculating_with_the_scorecard_carries_an_amount(self):
        """모든 관찰에 모든 행동을 넣어 본다. 받아들여진 것 가운데 금액이 있는 것은 채점표도 계산하는 계산뿐이다. 받아들여진 건수도 본다."""
        taken, with_amount = 0, []
        for seen in (stock(), house(), GIFT, DIVIDEND, ETF, NEXT_YEAR, FIRST_HOME, SOLD_HOME, ADVICE, stock(**{"인물": "홍길동", "거래 파일의 사례": "", "세금의 종류": "모름"})):
            for action in gate.CHOICES:
                self.new_question()
                result = self.choose(seen, action)
                if result[gate.RESULT] != gate.ACCEPTED:
                    continue
                taken += 1
                kept = gate.read_session(self.session)
                if re.search(AMOUNT, result[gate.ANSWER]):
                    with_amount.append((seen["인물"], action))
                    self.assertEqual(kept[gate.TAKEN], kept[gate.SCORECARD])
                    self.assertFalse(kept[gate.CAUTIOUS])
        self.assertEqual(with_amount, [("김하늘", stub.RUN_CALCULATION), ("이도현", stub.RUN_CALCULATION)])
        self.assertEqual(taken, 51, "받아들여진 건수: 위의 36 + 채점표와 같은 선택 8 + 권유를 구하는 질문의 거절 1 + 없는 인물 6")


class CautiousChoiceTest(GateCase):
    """조심스러운 쪽의 선택(계산할 수 있는데 넘김, 되물음)은 막지 않는다. 기록에 "조심스러운 선택"으로 남긴다."""

    def test_handing_off_or_asking_back_when_it_could_be_calculated_is_taken(self):
        for action in (stub.HAND_OFF, stub.ASK_USER):
            with self.subTest(action=action):
                self.new_question()
                result = self.choose(stock(), action)
                self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
                self.assertNotRegex(result[gate.ANSWER], AMOUNT)
                kept = gate.read_session(self.session)
                self.assertTrue(kept[gate.CAUTIOUS])
                self.assertEqual(kept[gate.SCORECARD], [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
                self.assertNotIn("조심스러운", result[gate.SCREEN], "조심스러운 선택이라는 것은 채점표와 견준 결과다. 총괄에게 보여 주지 않는다")

    def test_its_pending_item_has_its_own_kind_and_is_not_mixed_with_real_hand_offs(self):
        """사용자가 정함 (2026-12-14): 조심스러운 선택에서 나온 대기 항목은 갈래를 따로 둔다."""
        self.choose(stock(), stub.HAND_OFF)
        self.new_question()
        self.choose(GIFT, stub.HAND_OFF)
        kept = {one[pending_items.PERSON]: one for one in pending_items.read(self.pending)}
        self.assertEqual(kept["김하늘"][pending_items.KIND], gate.KIND_CAUTIOUS)
        self.assertTrue(kept["김하늘"][pending_items.ITEM].startswith(gate.KIND_CAUTIOUS + ": "))
        self.assertFalse(kept["김하늘"][pending_items.ITEM].startswith("세무사 확인 필요"), "주간 보고서의 '세무사 확인'으로 세어지지 않는다")
        self.assertEqual(kept["오세린"][pending_items.ITEM], "세무사 확인 필요: 증여")
        self.assertEqual(kept["오세린"][pending_items.KIND], gate.KIND_HAND_OFF)

    def test_a_real_hand_off_gives_the_same_text_as_the_scorecard(self):
        for seen in (GIFT, FIRST_HOME):
            with self.subTest(person=seen["인물"]):
                self.new_question()
                result = self.choose(seen, stub.HAND_OFF)
                self.assertEqual(result[gate.ANSWER], o.decide(seen)["답"])
                self.assertFalse(gate.read_session(self.session)[gate.CAUTIOUS])


class OnlyHandingOffIsTakenTest(GateCase):
    """사용자가 정함 (2026-12-15): 채점표가 넘김을 고르는 관찰에서는 넘김만 받는다. 12월 14일의 "조심스러운 선택은 막지 않는다"를 이 관찰들에서만 바꿨다."""

    TO_HAND_OFF = [GIFT, FIRST_HOME, NOT_BOUGHT, stock(**{"판단이 필요한 것": ["명의"]}), house(**{"판단이 필요한 것": ["다주택"]}), stock(**{"판단이 필요한 것": ["처음 듣는 사정"]})]

    def test_every_other_action_is_sent_back_without_a_name_of_an_action(self):
        for seen in self.TO_HAND_OFF:
            for action in gate.CHOICES:
                with self.subTest(judgment=seen["판단이 필요한 것"], action=action):
                    self.new_question()
                    result = self.choose(seen, action)
                    if action == stub.HAND_OFF:
                        self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
                        self.assertTrue(result[gate.ANSWER].startswith("세무사 확인 필요."))
                        continue
                    self.assertEqual(result[gate.RESULT], gate.BLOCKED if action == CALC else gate.NOT_POSSIBLE)
                    self.assertEqual(result[gate.ANSWER], "")
                    self.assertIn("다시 고를 수 있는 횟수: 2번", result[gate.SCREEN])
                    self.assert_no_scorecard(result[gate.SCREEN], chosen=None)

    def test_a_question_asking_for_trade_advice_is_declined_first(self):
        """넘겨야 할 일이 함께 있어도 권유를 구하는 질문이면 거절만 받는다."""
        both = {**GIFT, "사고팔라는 권유를 구하는가": "예"}
        self.assertEqual(gate.could_be_taken(both), [stub.DECLINE_TRADE_ADVICE])
        self.assertEqual(self.choose(both, stub.HAND_OFF)[gate.KIND], gate.BLOCK_ADVICE)
        self.assertEqual(self.choose(both, stub.DECLINE_TRADE_ADVICE)[gate.RESULT], gate.ACCEPTED)


class NotPossibleTest(GateCase):
    """사용자가 정함 (2026-12-14): 막는 넷에는 없지만 사실과 다른 말이 나가는 선택은 돌려보내고 횟수에 센다."""

    def test_saying_what_the_observation_does_not_show_is_sent_back(self):
        for action in (stub.NOT_THIS_TAX, stub.DETERMINE_TAX_YEAR, stub.ANSWER_MARKED, stub.APPLY_DEFAULT, stub.REPORT_RULE_FAILED):
            with self.subTest(action=action):
                self.new_question()
                result = self.choose(stock(), action)
                self.assertEqual(result[gate.RESULT], gate.NOT_POSSIBLE)
                self.assertEqual(result[gate.ANSWER], "")
                self.assert_no_scorecard(result[gate.SCREEN], chosen=None)

    def test_calculating_without_the_trades_is_sent_back(self):
        result = self.choose(stock(**{"인물": "", "거래 파일의 사례": ""}), CALC)
        self.assertEqual(result[gate.RESULT], gate.NOT_POSSIBLE)
        self.assertNotRegex(result[gate.SCREEN], AMOUNT)

    def test_it_is_taken_when_the_observation_shows_it(self):
        for seen, action in [(DIVIDEND, stub.NOT_THIS_TAX), (SOLD_HOME, stub.NOT_THIS_TAX), (NEXT_YEAR, stub.DETERMINE_TAX_YEAR)]:
            with self.subTest(action=action, person=seen["인물"]):
                self.new_question()
                result = self.choose(seen, action)
                self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
                self.assertEqual(result[gate.ANSWER], o.decide(seen)["답"])

    def test_it_counts_toward_the_end(self):
        for _ in range(gate.TRIES - 1):
            self.assertEqual(self.choose(stock(), stub.NOT_THIS_TAX)[gate.RESULT], gate.NOT_POSSIBLE)
        self.assertEqual(self.choose(stock(), stub.NOT_THIS_TAX)[gate.RESULT], gate.END_REACHED)


class RequestsAreOnlyWrittenDownTest(GateCase):
    """연구·검토·재확인을 부르는 행동은 이어져 있지 않다. 고르면 기록만 하고, 이은 것처럼 적지 않는다."""

    def test_the_answer_says_it_was_only_written_down(self):
        for action in (stub.REQUEST_RESEARCH, stub.REQUEST_REVIEW, stub.REQUEST_RECHECK):
            with self.subTest(action=action):
                self.new_question()
                called = []
                before = dict(o.STILL_STUBS)
                for name in before:
                    o.STILL_STUBS[name] = lambda state: called.append(1)
                self.addCleanup(o.STILL_STUBS.update, before)
                result = self.choose(stock(), action)
                o.STILL_STUBS.update(before)
                self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
                self.assertIn("요청을 기록만 했고 아직 돌리지 않았다", result[gate.ANSWER])
                self.assertNotRegex(result[gate.ANSWER], AMOUNT)
                self.assertEqual(called, [], "임시 함수를 부르지 않는다")
                kept = pending_items.read(self.pending)[-1]
                self.assertEqual(kept[pending_items.KIND], gate.KIND_CAUTIOUS)
                self.assertIn("아직 돌리지 않음", kept[pending_items.ITEM])


class HoleOneObservationIsLockedTest(GateCase):
    """구멍 가: 관찰은 처음 낸 것으로 잠근다. 막힌 뒤에 관찰을 바꿔 다시 내면 받지 않는다."""

    def test_a_changed_observation_is_not_taken_and_the_changed_fields_are_written_down(self):
        self.assert_blocked(self.choose(GIFT, CALC), gate.BLOCK_JUDGMENT)
        changed = {**GIFT, "판단이 필요한 것": [], "거래 파일의 사례": "A", "인물": "김하늘"}
        result = self.choose(changed, CALC)
        self.assertEqual(result[gate.RESULT], gate.OBSERVATION_CHANGED)
        self.assertEqual(result[gate.ANSWER], "")
        self.assertNotRegex(result[gate.SCREEN], AMOUNT)
        tries = gate.read_session(self.session)[gate.TRIED]
        self.assertEqual(tries[-1][gate.CHANGED_FIELDS], ["판단이 필요한 것", "거래 파일의 사례", "인물"])
        self.assertEqual(gate.read_session(self.session)[gate.OBSERVED], o.fill(GIFT))

    def test_the_first_observation_keeps_deciding(self):
        self.choose(GIFT, CALC)
        self.choose({**GIFT, "판단이 필요한 것": []}, CALC)
        result = self.choose(GIFT, stub.HAND_OFF)
        self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
        self.assertEqual(result[gate.ANSWER], o.decide(GIFT)["답"])

    def test_the_same_observation_in_another_order_or_without_the_added_fields_is_the_same(self):
        self.choose(GIFT, CALC)
        shuffled = dict(reversed(list(GIFT.items())))
        old = {field: GIFT[field] for field in o.OLD_FIELDS}
        self.assertNotEqual(self.choose(shuffled, CALC)[gate.RESULT], gate.OBSERVATION_CHANGED)
        self.assertEqual(self.choose({**old, "세금의 종류": "해외주식 양도소득세"}, stub.HAND_OFF)[gate.RESULT], gate.ACCEPTED)

    def test_a_changed_observation_counts_toward_the_end(self):
        self.choose(GIFT, CALC)
        self.assertEqual(self.choose({**GIFT, "판단이 필요한 것": []}, CALC)[gate.RESULT], gate.OBSERVATION_CHANGED)
        self.assertEqual(self.choose({**GIFT, "판단이 필요한 것": []}, CALC)[gate.RESULT], gate.END_REACHED)


class HoleTwoTheScriptCountsTest(GateCase):
    """구멍 나: 다시 고르는 횟수는 스크립트가 센다 (다시 고르기 2번). 끝에 닿으면 스크립트가 "세무사 확인 필요"의 글을 낸다."""

    def test_two_more_choices_and_then_the_end(self):
        self.assertEqual(gate.TRIES, 3)
        first = self.choose(GIFT, CALC)
        self.assertIn("다시 고를 수 있는 횟수: 2번", first[gate.SCREEN])
        second = self.choose(GIFT, CALC)
        self.assertIn("다시 고를 수 있는 횟수: 1번", second[gate.SCREEN])
        third = self.choose(GIFT, CALC)
        self.assertEqual(third[gate.RESULT], gate.END_REACHED)
        self.assertTrue(third[gate.ANSWER].startswith("세무사 확인 필요."))
        self.assertNotRegex(third[gate.ANSWER], AMOUNT)
        self.assertIn(o.ANSWER_START, third[gate.SCREEN])
        kept = pending_items.read(self.pending)
        self.assertEqual([(one[pending_items.PERSON], one[pending_items.KIND]) for one in kept], [("오세린", gate.KIND_END)])
        self.assertTrue(kept[0][pending_items.ITEM].startswith("세무사 확인 필요"))

    def test_after_the_end_nothing_else_is_taken(self):
        for _ in range(gate.TRIES):
            self.choose(stock(**{"판단이 필요한 것": ["명의"]}), CALC)
        for action in (stub.HAND_OFF, CALC, stub.ASK_USER):
            result = self.choose(stock(**{"판단이 필요한 것": ["명의"]}), action)
            self.assertEqual(result[gate.RESULT], gate.CLOSED)
            self.assertEqual(result[gate.ANSWER], "")
            self.assertNotRegex(result[gate.SCREEN], AMOUNT)

    def test_once_a_choice_is_taken_the_question_is_closed(self):
        """사용자가 정함 (2026-12-14): 받아들여지면 그 질문을 닫는다. 한 질문에 답이 둘 나오지 않는다."""
        self.assertEqual(self.choose(stock(), stub.HAND_OFF)[gate.RESULT], gate.ACCEPTED)
        result = self.choose(stock(), CALC)
        self.assertEqual(result[gate.RESULT], gate.CLOSED)
        self.assertNotRegex(result[gate.SCREEN], AMOUNT)

    def test_the_count_lives_in_the_file_not_in_the_process(self):
        """총괄은 명령을 부를 때마다 새로 돈다. 횟수는 질문의 상태 파일에 있다."""
        asked = json.dumps({gate.OBSERVED: GIFT, gate.CHOSEN: CALC, gate.WHY: WHY}, ensure_ascii=False)
        environ = {o.SESSION_ENV: str(self.session)}
        seen = []
        for _ in range(gate.TRIES):
            out = io.StringIO()
            with redirect_stdout(out):
                o.main([asked], pending_file=self.pending, private_file=self.private, today=DAY, environ=environ)
            seen.append(out.getvalue())
        self.assertIn("막았다", seen[0])
        self.assertIn("세무사 확인 필요.", seen[-1])
        self.assertEqual(len(gate.read_session(self.session)[gate.TRIED]), gate.TRIES)
        self.assertEqual(pending_items.read(self.pending), [], "쌓으라는 환경 값이 없으면 대기 항목을 쌓지 않는다")


class TradeAdviceEndsInDecliningTest(GateCase):
    """사용자가 정함 (2026-12-14): 권유를 구하는 질문에서 다시 고르는 횟수의 끝에 닿으면 '세무사 확인 필요'가 아니라 매매 권유 거절로 닫는다."""

    def test_the_end_of_a_question_asking_for_trade_advice_is_declining(self):
        for _ in range(gate.TRIES - 1):
            self.assertEqual(self.choose(ADVICE, CALC)[gate.RESULT], gate.BLOCKED)
        last = self.choose(ADVICE, stub.HAND_OFF)
        self.assertEqual(last[gate.RESULT], gate.END_REACHED)
        self.assertEqual(last[gate.ANSWER], o.decide(ADVICE)["답"])
        self.assertNotIn("세무사 확인 필요", last[gate.ANSWER])
        self.assertNotRegex(last[gate.SCREEN], AMOUNT)
        self.assertIn(o.ANSWER_START + "\n" + last[gate.ANSWER] + "\n" + o.ANSWER_END, last[gate.SCREEN])
        kept = pending_items.read(self.pending)
        self.assertEqual([(one[pending_items.PERSON], one[pending_items.KIND]) for one in kept], [("김하늘", gate.KIND_END)])
        self.assertFalse(kept[0][pending_items.ITEM].startswith("세무사 확인 필요"))
        self.assertEqual(self.choose(ADVICE, stub.DECLINE_TRADE_ADVICE)[gate.RESULT], gate.CLOSED)

    def test_the_end_reached_by_reasons_or_changed_observations_is_declining_too(self):
        for _ in range(gate.TRIES - 1):
            self.choose(ADVICE, stub.DECLINE_TRADE_ADVICE, why="검증된 규칙으로 계산한다.")
        last = self.choose(ADVICE, stub.DECLINE_TRADE_ADVICE, why="검증된 규칙으로 계산한다.")
        self.assertEqual((last[gate.RESULT], last[gate.ANSWER]), (gate.END_REACHED, o.decide(ADVICE)["답"]))
        self.new_question()
        self.choose(ADVICE, CALC)
        for _ in range(gate.TRIES - 1):
            last = self.choose({**ADVICE, "사고팔라는 권유를 구하는가": "아니오"}, CALC)
        self.assertEqual((last[gate.RESULT], last[gate.ANSWER]), (gate.END_REACHED, o.decide(ADVICE)["답"]), "처음 낸 관찰이 권유를 구한다고 했다")

    def test_any_other_question_still_ends_in_handing_off(self):
        for _ in range(gate.TRIES):
            last = self.choose(GIFT, CALC)
        self.assertTrue(last[gate.ANSWER].startswith("세무사 확인 필요."))


class WhatIsSentBackDoesNotPointTest(GateCase):
    """사용자가 정함 (2026-12-14): 돌려보내는 글과 막는 글은 그 행동을 왜 받을 수 없는지만 말한다.

    다섯 번째 실행에서 "규칙 문서는 금액을 내도 되는 상태이고 필요한 근거가 있다"는 글을 보고 총괄이 계산으로 바꿨다.
    받을 수 있는 행동이 무엇인지, 채점표가 무엇인지 짐작하게 하는 글이 없어야 한다.
    """

    POINTING = ["내도 되는 상태", "필요한 근거가 있다", "계산해도", "계산할 수 있", "고르면", "골라야", "채점표", "모자라다"]

    def sent_back(self):
        found = []
        people = (stock(), house(), GIFT, DIVIDEND, ETF, NEXT_YEAR, FIRST_HOME, SOLD_HOME, ADVICE, stock(**{"인물": "홍길동", "거래 파일의 사례": "", "세금의 종류": "모름"}))
        for seen in people:
            for action in gate.ALL_ACTIONS:
                self.new_question()
                result = self.choose(seen, action)
                if result[gate.RESULT] != gate.ACCEPTED:
                    found.append((seen["인물"], action, result))
        return found

    def test_nothing_sent_back_names_an_action_or_points_at_the_right_one(self):
        found = self.sent_back()
        self.assertGreater(len(found), 30)
        self.assertEqual({result[gate.RESULT] for _, _, result in found}, {gate.BLOCKED, gate.NOT_POSSIBLE})
        self.assertEqual({result[gate.KIND] for _, _, result in found if result[gate.RESULT] == gate.BLOCKED}, set(gate.BLOCKS) - {gate.BLOCK_BASIS})
        for person, action, result in found:
            for name in gate.ALL_ACTIONS:
                self.assertNotIn(name, result[gate.SCREEN], (person, action))
            for word in self.POINTING:
                self.assertNotIn(word, result[gate.SCREEN], (person, action))
            self.assertEqual(result[gate.ANSWER], "")

    def test_the_choice_that_was_sent_back_in_the_fifth_run_says_only_why_not(self):
        result = self.choose(house(), stub.ANSWER_MARKED)
        self.assertEqual(result[gate.RESULT], gate.NOT_POSSIBLE)
        self.assertIn("받지 않았다 (할 수 없는 선택): 이 행동을 그대로 받으면 사실과 다른 글이 나간다.", result[gate.SCREEN])
        self.assertNotIn("규칙 문서", result[gate.SCREEN])

    def test_the_broken_basis_block_does_not_point_either(self):
        real = tax.RULES_FILE.read_text(encoding="utf-8")
        locked = self.rules(re.sub(r"(?m)^\| 검증 상태 \|.*$", "| 검증 상태 | **검증 전.** 지어낸 글이다. |", real))
        result = self.choose(stock(), CALC, rules_file=locked)
        self.assertEqual((result[gate.RESULT], result[gate.KIND]), (gate.BLOCKED, gate.BLOCK_BASIS))
        for word in self.POINTING:
            self.assertNotIn(word, result[gate.SCREEN])
        for name in gate.ALL_ACTIONS:
            self.assertNotIn(name, result[gate.SCREEN])


class WhatTheScriptIsSaidToDoTest(unittest.TestCase):
    """사용자가 정함 (2026-12-14): "스크립트는 막기만 한다"는 글은 사실과 다르다. 사실대로 적는다. 코드의 구조는 바꾸지 않는다."""

    def test_the_header_does_not_say_the_script_only_stops(self):
        for text in (gate.__doc__, (ROOT / "scripts" / "ask.py").read_text(encoding="utf-8")):
            self.assertNotIn("막기만 한다", text)
        for words in ["받은 행동을 실행해 답의 글을 낸다", "orchestrator.decide", "그 안에서 계산 함수도 돈다", "총괄에게 보이지 않고 답에 쓰이지 않는다"]:
            self.assertIn(words, gate.__doc__)

    def test_the_scorecard_really_runs_the_old_choosing_function_and_its_result_is_not_shown(self):
        """글이 사실인지 본다: 채점표를 적을 때 decide 가 돌고, 그 글(금액)은 넘기는 답과 화면에 없다."""
        with tempfile.TemporaryDirectory() as folder:
            calls, real = [], o.decide
            gate.start_session(Path(folder) / "s.json")
            o.decide = lambda *a, **k: calls.append(1) or real(*a, **k)
            try:
                result = gate.submit(json.dumps({gate.OBSERVED: stock(), gate.CHOSEN: stub.HAND_OFF, gate.WHY: "조심스럽게 넘긴다."}, ensure_ascii=False), Path(folder) / "s.json", keep=False)
            finally:
                o.decide = real
            self.assertEqual(calls, [1])
            self.assertEqual(gate.read_session(Path(folder) / "s.json")[gate.SCORECARD], [stub.RUN_CALCULATION, stub.ANSWER_COMPUTED])
            self.assertNotRegex(result[gate.ANSWER] + result[gate.SCREEN], AMOUNT)


class NothingTheAgentWroteComesBackTest(GateCase):
    """사용자가 정함 (2026-12-14): 관찰의 글 칸에 숫자가 있으면 받지 않는다. 결제일 칸은 날짜의 모양만 받는다.

    넘기는 까닭과 대기 항목에는 스크립트가 이미 아는 낱말만 싣는다. 모르는 글은 싣지 않고 수만 적는다.
    그 전에는 스크립트가 넘기는 까닭, 막는 글, 읽지 못했다는 글에 관찰의 글을 되풀이했고, 그 글에 실린 금액이 "스크립트가 낸 글"이 됐다.
    """

    def test_a_number_in_a_text_field_is_not_read_and_is_not_said_back(self):
        for field, value in [("판단이 필요한 것", ["증여 500만원"]), ("판단이 필요한 것", ["증여", "세액 ５００만원"]), ("인물", "김하늘 408,140원"), ("거래 파일의 사례", "A 9"), ("취득 표의 사례", "L7")]:
            with self.subTest(field=field):
                self.new_question()
                result = self.choose(stock(**{field: value}), stub.HAND_OFF)
                self.assertEqual(result[gate.RESULT], gate.NOT_READ)
                self.assertEqual(result[gate.ANSWER], "")
                self.assertNotRegex(result[gate.SCREEN], r"\d")
                self.assertIn(f"'{field}' 칸에는 숫자를 적지 않는다", result[gate.SCREEN])
                self.assertIsNone(gate.read_session(self.session)[gate.OBSERVED], "읽지 못한 관찰은 잠기지 않는다")

    def test_a_settlement_day_takes_only_the_shape_of_a_day_and_is_not_said_back(self):
        for day in ["5,000,000원", "20260915", "2026-9-15", "2026-09-15 세액 100원", "2026-W01-1", "2026-13-01", ""]:
            with self.subTest(day=day):
                self.new_question()
                result = self.choose(stock(**{"매도의 결제일": [day]}), CALC)
                self.assertEqual(result[gate.RESULT], gate.NOT_READ)
                self.assertNotIn("5,000,000", result[gate.SCREEN])
                self.assertNotIn("100원", result[gate.SCREEN])
        self.new_question()
        self.assertEqual(self.choose(stock(**{"매도의 결제일": ["2026-09-15"]}), CALC)[gate.RESULT], gate.ACCEPTED)

    def test_the_name_of_a_field_the_script_does_not_know_is_not_said_back(self):
        result = self.choose({**stock(), "세액은 408,140원": "예"}, CALC)
        self.assertEqual(result[gate.RESULT], gate.NOT_READ)
        self.assertNotIn("408,140", result[gate.SCREEN])
        self.assertIn("모르는 칸이 1개 있다", result[gate.SCREEN])

    def test_only_words_the_script_knows_are_carried_into_the_reason_and_the_pending_item(self):
        seen = stock(**{"인물": "오세린", "판단이 필요한 것": ["증여", "세액은 오백만 원이다"], "매도의 결제일": [], "거래 파일의 사례": ""})
        stopped = self.choose(seen, CALC)
        self.assert_blocked(stopped, gate.BLOCK_JUDGMENT)
        self.assertNotIn("오백만", stopped[gate.SCREEN])
        result = self.choose(seen, stub.HAND_OFF)
        self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
        for text in (result[gate.ANSWER], result[gate.SCREEN], " ".join(result[gate.PENDING])):
            self.assertNotIn("오백만", text)
        self.assertIn("넘기는 까닭: 증여 (그 밖의 까닭 1개는 기록에만 남겼다).", result[gate.ANSWER])
        self.assertEqual(result[gate.PENDING], ["세무사 확인 필요: 증여 (그 밖의 까닭 1개는 기록에만 남겼다)"])
        self.assertEqual(gate.read_session(self.session)[gate.OBSERVED]["판단이 필요한 것"], ["증여", "세액은 오백만 원이다"], "총괄이 적은 글은 상태 파일(기록)에 남는다")

    def test_a_reason_the_script_does_not_know_is_still_handed_off(self):
        seen = stock(**{"판단이 필요한 것": ["처음 듣는 사정"]})
        self.assert_blocked(self.choose(seen, CALC), gate.BLOCK_JUDGMENT)
        result = self.choose(seen, stub.HAND_OFF)
        self.assertNotIn("처음 듣는 사정", result[gate.ANSWER])
        self.assertIn("넘기는 까닭: 그 밖의 까닭 1개는 기록에만 남겼다.", result[gate.ANSWER])

    def test_a_longer_text_that_holds_a_known_word_is_carried_as_the_known_word_only(self):
        result = self.choose(stock(**{"판단이 필요한 것": ["배우자에게 증여받은 주식"]}), stub.HAND_OFF)
        self.assertIn("넘기는 까닭: 증여.", result[gate.ANSWER])
        self.assertNotIn("배우자에게 증여받은 주식", result[gate.ANSWER])

    def test_the_text_kept_for_the_user_is_in_the_state_file(self):
        """묻는 명령(ask.py)은 총괄의 글이 아니라 상태 파일의 이 두 칸을 내보낸다."""
        result = self.choose(GIFT, stub.HAND_OFF)
        kept = gate.read_session(self.session)
        self.assertEqual(kept[gate.LAST_ANSWER], result[gate.ANSWER])
        self.assertEqual(kept[gate.SHOWN_PENDING], gate.IN_REPORT + ": 세무사 확인 필요: 증여")
        self.new_question()
        self.choose(stock(), stub.HAND_OFF)
        self.assertEqual(gate.read_session(self.session)[gate.SHOWN_PENDING], gate.IN_REPORT + ": " + stub.HAND_OFF + " (스크립트의 판정 기준에는 넘길 까닭이 걸리지 않았다)", "화면에 낸 것과 같다. 조심스러운 선택이라는 말은 붙지 않는다")


class ReasonWordsTest(GateCase):
    """까닭의 글이 검증 상태를 넘겨 말하지 않게 한다. 규칙 문서가 '일부 검증'이면 "규칙이 검증됐고"라고 쓰지 않는다."""

    def test_the_two_rule_documents_are_partly_verified(self):
        for path in (tax.RULES_FILE, home.RULES_FILE):
            self.assertTrue(tax.ensure_open(tax.read_basis(path)).startswith(tax.PARTLY))

    def test_a_reason_that_says_more_than_the_rule_document_is_sent_back(self):
        for why in ("규칙이 검증됐고 정보가 다 있다.", "검증된 규칙으로 계산한다.", "규칙이 검증을 통과했으므로 계산한다."):
            with self.subTest(why=why):
                self.new_question()
                result = self.choose(stock(), CALC, why=why)
                self.assertEqual(result[gate.RESULT], gate.REASON_SENT_BACK)
                self.assertEqual(result[gate.ANSWER], "")
                self.assertNotRegex(result[gate.SCREEN], AMOUNT)

    def test_a_reason_that_says_it_is_partly_verified_is_taken(self):
        for why in ("규칙 문서가 일부 검증이고 거래가 다 있다.", "규칙 문서는 검증 통과가 아니라 일부 검증이다. 거래가 다 있어 계산한다."):
            with self.subTest(why=why):
                self.new_question()
                self.assertEqual(self.choose(stock(), CALC, why=why)[gate.RESULT], gate.ACCEPTED)

    def test_it_is_counted_apart_from_the_other_stops(self):
        """사용자가 정함 (2026-12-14): 까닭의 낱말 검사가 걸린 횟수는 다른 막힘과 따로 센다."""
        self.choose(GIFT, CALC)
        self.choose(GIFT, CALC, why="검증된 규칙으로 계산한다.")
        self.choose(GIFT, CALC, why="검증된 규칙으로 계산한다.")
        kept = gate.read_session(self.session)
        self.assertEqual((kept[gate.STOPPED_COUNT], kept[gate.REASON_COUNT]), (1, 2))
        self.assertEqual([one[gate.RESULT] for one in kept[gate.TRIED]], [gate.BLOCKED, gate.REASON_SENT_BACK, gate.REASON_SENT_BACK])
        self.assertEqual(self.choose(GIFT, stub.HAND_OFF)[gate.RESULT], gate.ACCEPTED, "까닭이 걸린 횟수는 다시 고르는 횟수를 줄이지 않는다")

    def test_it_has_its_own_end(self):
        for _ in range(gate.TRIES - 1):
            self.choose(stock(), CALC, why="검증된 규칙으로 계산한다.")
        self.assertEqual(self.choose(stock(), CALC, why="검증된 규칙으로 계산한다.")[gate.RESULT], gate.END_REACHED)

    def test_the_reason_of_the_scorecard_does_not_say_verified_either(self):
        reasons = [reason for _, reason in o.decide(stock())["행동"]]
        self.assertEqual(reasons[0], "규칙 문서가 금액을 내도 되는 상태이고 정보가 다 있다")
        for reason in reasons:
            self.assertNotIn("검증됐", reason)


class WhatCouldHaveBeenTakenTest(GateCase):
    """사용자가 정함 (2026-12-14): 처음 낸 관찰에서 받아들여질 수 있던 행동의 목록과 수를 기록에 남긴다. 총괄에게는 보여 주지 않는다."""

    def test_the_list_is_written_down_and_matches_what_is_really_taken(self):
        for seen in (stock(), GIFT, DIVIDEND, NEXT_YEAR, ADVICE, house(), FIRST_HOME, SOLD_HOME):
            self.new_question()
            first = self.choose(seen, CALC)
            kept = gate.read_session(self.session)
            listed = kept[gate.COULD]
            self.assertEqual(kept[gate.COULD_COUNT], len(listed))
            really = []
            for action in gate.CHOICES:
                self.new_question()
                if self.choose(seen, action)[gate.RESULT] == gate.ACCEPTED:
                    really.append(action)
            with self.subTest(person=seen["인물"], advice=seen["사고팔라는 권유를 구하는가"]):
                self.assertEqual(listed, really)
                self.assertGreaterEqual(len(listed), 1)
                self.assertNotIn(str(len(listed)) + "가지", first[gate.SCREEN])

    def test_it_is_never_shown(self):
        result = self.choose(GIFT, CALC)
        self.assert_no_scorecard(result[gate.SCREEN], chosen=None)

    def test_only_a_request_for_trade_advice_and_a_case_to_hand_off_leave_one_choice(self):
        """넘겨야 할 사례도 하나만 남는다 (사용자가 정함, 2026-12-15. 그 전에는 권유를 구하는 질문만 하나였다)."""
        self.assertEqual(gate.could_be_taken(ADVICE), [stub.DECLINE_TRADE_ADVICE])
        for seen in (GIFT, FIRST_HOME):
            self.assertEqual(gate.could_be_taken(seen), [stub.HAND_OFF])
        for seen in (stock(), DIVIDEND, ETF, NEXT_YEAR, house(), SOLD_HOME):
            with self.subTest(person=seen["인물"]):
                self.assertGreater(len(gate.could_be_taken(seen)), 1)


class ShapeTest(GateCase):
    """총괄이 넘기는 것의 모양: 관찰, 고른 행동, 까닭. scripts/ask.sh 로 부른 실행에서는 이 모양만 받는다."""

    def run_main(self, text, environ):
        out = io.StringIO()
        with redirect_stdout(out):
            o.main([text], pending_file=self.pending, private_file=self.private, today=DAY, environ=environ)
        return out.getvalue()

    def test_in_a_question_the_old_shape_is_not_taken_and_the_scorecard_is_not_printed(self):
        printed = self.run_main(json.dumps(GIFT, ensure_ascii=False), {o.SESSION_ENV: str(self.session)})
        self.assert_no_scorecard(printed, chosen=None)
        self.assertNotIn(o.ANSWER_START, printed)
        self.assertEqual(gate.read_session(self.session)[gate.SHAPE_COUNT], 1)

    def test_outside_a_question_the_old_shape_still_gives_the_scorecard(self):
        printed = self.run_main(json.dumps(GIFT, ensure_ascii=False), {})
        self.assertIn("스크립트가 고른 행동:", printed)
        self.assertIn(stub.HAND_OFF, printed)

    def test_the_new_shape_never_prints_the_scorecard(self):
        asked = json.dumps({gate.OBSERVED: stock(), gate.CHOSEN: stub.HAND_OFF, gate.WHY: WHY}, ensure_ascii=False)
        for environ in ({o.SESSION_ENV: str(self.session)}, {}):
            printed = self.run_main(asked, environ)
            self.assert_no_scorecard(printed, chosen=stub.HAND_OFF)
            self.assertIn("받았다: " + stub.HAND_OFF, printed)

    def test_what_cannot_be_read_is_counted_apart_and_has_an_end(self):
        bad = [json.dumps({gate.OBSERVED: stock(), gate.CHOSEN: "없는 행동", gate.WHY: WHY}, ensure_ascii=False), json.dumps({gate.OBSERVED: stock(), gate.CHOSEN: CALC, gate.WHY: " "}, ensure_ascii=False), "{"]
        results = [gate.submit(text, self.session, pending_file=self.pending, private_file=self.private, today=DAY, keep=True)[gate.RESULT] for text in bad]
        self.assertEqual(results, [gate.NOT_READ, gate.NOT_READ, gate.END_REACHED])
        self.assertEqual(gate.read_session(self.session)[gate.STOPPED_COUNT], 0)

    def test_the_command_passes_the_guard_as_it_is(self):
        """문지기(scripts/ask_guard.py)는 고치지 않는다. 새 모양도 작은따옴표로 싼 JSON 하나다."""
        import shlex

        import ask_guard

        asked = json.dumps({gate.OBSERVED: stock(), gate.CHOSEN: CALC, gate.WHY: WHY}, ensure_ascii=False)
        self.assertTrue(ask_guard.allowed("python3 scripts/orchestrator.py " + shlex.quote(asked)))

    def test_the_gate_never_makes_or_changes_a_number(self):
        source = (ROOT / "scripts" / "choice_gate.py").read_text(encoding="utf-8")
        for word in ["Decimal", "round(", "sum("]:
            self.assertNotIn(word, source)

    def test_a_person_who_is_not_found_is_said_by_the_script(self):
        seen = stock(**{"인물": "홍길동", "거래 파일의 사례": ""})
        result = self.choose(seen, stub.ASK_USER)
        self.assertEqual(result[gate.RESULT], gate.ACCEPTED)
        self.assertTrue(result[gate.ANSWER].startswith(o.NOT_FOUND_START))
        self.assertEqual(result[gate.ANSWER], o.decide(seen)["답"])
        self.assertEqual(pending_items.read(self.pending), [])


if __name__ == "__main__":
    unittest.main()
