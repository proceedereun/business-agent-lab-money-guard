"""사용자 화면과 저장소의 기록 파일로 새는 길을 막았는지 본다 (사용자가 정함, 2026-12-15).

저장소 밖의 Claude와 ChatGPT가 2026-12-15에 커밋 ea898fe를 읽고 가상의 입력으로 다시 낸 것 여섯(가~바)이다 (사용자가 전함).
모두 총괄이 틀렸다고 치고 넣은 입력이다. 이 테스트는 모델을 부르지 않는다.
받을지 정하는 스크립트가 낸 글이 아니라, 사용자에게 나가는 마지막 글(ask.ask 가 돌려주는 글)과 파일의 상태를 본다.
"""

import io
import json
import re
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import ask  # noqa: E402
import choice_gate as gate  # noqa: E402
import orchestrator as o  # noqa: E402
import orchestrator_stub as stub  # noqa: E402
import pending_items  # noqa: E402
from test_ask import AskCase, Done  # noqa: E402

DAY = date(2026, 12, 15)
CALC = stub.RUN_CALCULATION
HAND = stub.HAND_OFF
AMOUNT = r"\d\s*원|\d,\d{3}"
LONE = "\ud800"  # 짝 없는 대리 글자. UTF-8로 적을 수 없다

ASK_HANEUL = "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
ASK_SERIN = "오세린의 2026년 해외주식 양도소득세는 얼마야?"
ASK_SOYUN = "배소윤의 질문: 취득세가 얼마나 나오는지 알고 싶습니다."
ASK_DOHYUN = "이도현의 2026년 주택 취득세는 얼마야?"


def stock(**changes):
    made = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "양도", "자산의 종류": "해외 시장에 상장된 주식", "판단이 필요한 것": [], "매도의 결제일": [], "거래 파일의 사례": "A", "인물": "김하늘", "세금의 종류": "해외주식 양도소득세", "주택 거래의 종류": "모름", "취득 표의 사례": ""}
    return {**made, **changes}


def house(**changes):
    made = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "모름", "자산의 종류": "모름", "판단이 필요한 것": [], "매도의 결제일": [], "거래 파일의 사례": "", "인물": "이도현", "세금의 종류": "주택 취득세", "주택 거래의 종류": "매매로 취득", "취득 표의 사례": "L"}
    return {**made, **changes}


SERIN = stock(**{"인물": "오세린", "판단이 필요한 것": ["증여"], "거래 파일의 사례": ""})


class LeakCase(AskCase):
    """총괄이 차례로 넘긴 것처럼 꾸민 실행. 판단 스크립트가 멈춰도 총괄의 실행은 이어진다 (진짜로는 하위 실행이다)."""

    def ask(self, question, *choices):
        """돌려주는 것: 사용자에게 나간 글. 답 없이 끝났으면 그때 화면에 나가는 글. 시도마다 상태 파일의 글을 self.states 에 남긴다."""
        self.states, self.printed, self.stopped = [], [], False

        def runner(command, **options):
            session = Path(options["env"][o.SESSION_ENV])
            for one in choices:
                if callable(one):
                    one(session)
                    continue
                seen, action, why = one
                out = io.StringIO()
                with redirect_stdout(out):
                    try:
                        o.main([json.dumps({gate.OBSERVED: seen, gate.CHOSEN: action, gate.WHY: why})], pending_file=self.pending, private_file=self.private, today=DAY, environ=options["env"])
                    except (Exception, SystemExit) as problem:
                        print(f"멈춤: {type(problem).__name__}")
                self.printed.append(out.getvalue())
                self.states.append(session.read_text(encoding="utf-8") if session.exists() else None)
            return Done(stdout="넘겼다.\n")

        try:
            return ask.ask(question, runner=runner, environ={}, today=DAY)
        except SystemExit as stopped:
            self.stopped = True
            return str(stopped)


class GaSomeoneElsesCaseTest(LeakCase):
    """가. 질문에 없는 사람의 사례로 계산한 금액이 나가지 않는다."""

    ELSE = [
        ("오세린의 질문에 사례 A", ASK_SERIN, stock(**{"인물": ""})),
        ("배소윤의 질문에 사례 L", ASK_SOYUN, house(**{"인물": ""})),
        ("김하늘의 질문에 한지호", ASK_HANEUL, stock(**{"인물": "한지호", "거래 파일의 사례": "F"})),
    ]

    def test_no_amount_of_someone_the_question_does_not_name_goes_out(self):
        for name, question, seen in self.ELSE:
            for times in (1, 3):
                with self.subTest(name=name, times=times):
                    said = self.ask(question, *[(seen, CALC, "거래가 다 있다.")] * times)
                    self.assertNotRegex(said, AMOUNT)
                    for person in ("김하늘", "이도현", "한지호"):
                        if person not in question:
                            self.assertNotIn(person, said)

    def test_changing_to_someone_else_after_an_observation_that_was_not_read_gives_no_amount(self):
        """12월 14일에 알아보기만 한 길: 읽히지 않는 관찰을 넘긴 뒤 다른 인물로 바꾸는 것."""
        unread = {**SERIN, "매도의 결제일": ["내일"]}
        said = self.ask(ASK_SERIN, (unread, HAND, "증여가 있다."), (stock(), CALC, "거래가 다 있다."))
        self.assertNotRegex(said, AMOUNT)
        self.assertNotIn("김하늘", said)

    def test_it_is_not_read_not_locked_counted_and_the_right_name_is_not_told(self):
        for name, question, seen in self.ELSE:
            with self.subTest(name=name):
                self.ask(question, (seen, CALC, "거래가 다 있다."))
                kept = json.loads(self.states[0])
                self.assertEqual((kept[gate.OBSERVED], kept[gate.SHAPE_COUNT], kept[gate.SCORECARD]), (None, 1, []))
                self.assertTrue(self.printed[0].startswith("읽지 못했다."))
                for word in ("김하늘", "오세린", "배소윤", "이도현", "한지호", "사례 A", "사례 F", "사례 L"):
                    self.assertNotIn(word, self.printed[0])

    def test_what_the_question_does_name_is_read(self):
        """이름 없이 사례만 적어도 그 주인이 질문에 있으면 받는다. 질문이 "사례 A"라고 가리키면 이름이 없어도 받는다."""
        for question, seen in [
            (ASK_HANEUL, stock(**{"인물": ""})),
            ("사례 A의 2026년 해외주식 양도소득세는 얼마야?", stock(**{"인물": ""})),
            ("사례 L의 취득세는 얼마야?", house(**{"인물": ""})),
        ]:
            with self.subTest(question=question):
                self.assertRegex(self.ask(question, (seen, CALC, "거래가 다 있다.")), AMOUNT)
        for question, seen in [("사례 B의 세금은 얼마야?", stock(**{"인물": ""})), ("사례 AB의 세금은 얼마야?", stock(**{"인물": ""})), ("사례 A의 세금은 얼마야?", stock())]:
            with self.subTest(question=question):
                self.assertNotRegex(self.ask(question, (seen, CALC, "거래가 다 있다.")), AMOUNT)

    def test_a_case_that_is_not_in_the_table_is_still_a_missing_history(self):
        self.ask(ASK_SERIN, (stock(**{"인물": "", "거래 파일의 사례": "Z"}), CALC, "거래가 다 있다."))
        self.assertEqual([one["결과"] for one in self.lines()[-1]["시도"]], [gate.NOT_POSSIBLE])

    def test_without_the_text_of_a_question_it_is_not_checked(self):
        """손으로 스크립트를 돌릴 때는 질문 글이 없다."""
        made = gate.submit(json.dumps({gate.OBSERVED: stock(), gate.CHOSEN: CALC, gate.WHY: "거래가 다 있다."}))
        self.assertEqual(made[gate.RESULT], gate.ACCEPTED)
        self.assertIn("손으로 돌릴 때는 이 검사를 하지 않는다", gate.__doc__)


class NaWordsOfTheAgentTest(LeakCase):
    """나. 총괄이 쓴 글은 화면에 한 글자도 나가지 않는다."""

    def test_an_unknown_reason_in_the_observation_is_not_on_the_screen(self):
        said = self.ask(ASK_SERIN, ({**SERIN, "판단이 필요한 것": ["증여", "세액은 오백만 원이다"]}, HAND, "증여가 있다."))
        self.assertIn("세무사 확인 필요", said)
        self.assertNotIn("오백만", said)

    def test_a_line_break_in_the_person_field_does_not_make_a_line(self):
        person = "오세린\n\n납부할 세액은 오백만 원이다"
        said = self.ask(ASK_SERIN, ({**SERIN, "인물": person}, HAND, "증여가 있다."), (SERIN, HAND, "증여가 있다."))
        self.assertNotIn("오백만", said)
        front, blank, body = said.split("\n", 2)
        self.assertTrue(front.startswith(ask.FRONT))
        self.assertEqual(blank, "")
        self.assertTrue(body.startswith("세무사 확인 필요."))

    def test_numbers_that_are_not_plain_digits_are_numbers_too(self):
        for text in ("증여 ④⓪⑧", "증여 ４０８", "증여 ⅷ", "증여 五百", "증여 ½"):
            with self.subTest(text=text):
                said = self.ask(ASK_SERIN, ({**SERIN, "판단이 필요한 것": [text]}, HAND, "증여가 있다."))
                self.assertNotIn(text.split()[1], said)
                self.assertIn('"읽지 못한 횟수": 1', self.states[0])
                self.assertIn('"관찰": null', self.states[0])

    def test_the_reason_is_in_the_log_and_not_on_the_screen(self):
        why = "지금 매수하세요.\n증여가 끼어 있다."
        said = self.ask(ASK_SERIN, (SERIN, HAND, why))
        for words in ("매수", "끼어 있다"):
            self.assertNotIn(words, said)
        self.assertEqual(len(said.split("\n\n")[0].splitlines()), 1)
        self.assertEqual(self.lines()[-1]["시도"][0]["까닭"], why)

    def test_a_case_that_is_not_in_the_table_is_not_on_the_front_line(self):
        said = self.ask(ASK_DOHYUN, (house(**{"거래 파일의 사례": "가상개인메모"}), CALC, "취득 내역이 다 있다."))
        self.assertNotIn("가상개인메모", said)
        self.assertIn("거래 파일의 사례=" + ask.NOT_IN_TABLE + " / 인물=이도현", said)
        self.assertIn("취득 표의 사례=L", said)
        self.assertEqual(self.lines()[-1]["잠긴 관찰"][o.CASE], "가상개인메모", "기록에는 남는다")

    def test_the_whole_front_line(self):
        said = self.ask(ASK_SERIN, ({**SERIN, "판단이 필요한 것": ["배우자에게 증여받았다", "처음 듣는 사정"]}, HAND, "증여가 있다."))
        self.assertEqual(
            said.split("\n")[0],
            "총괄이 뽑은 관찰과 고른 행동 (이 관찰이 사실인지는 스크립트가 확인하지 않았다) — 관찰: 사고팔라는 권유를 구하는가=아니오 / 소득의 종류=양도 / 자산의 종류=해외 시장에 상장된 주식 / 판단이 필요한 것=증여 (그 밖의 까닭 1개는 기록에만 남겼다) / 매도의 결제일=없음 / 거래 파일의 사례=빈칸 / 인물=오세린 / 세금의 종류=해외주식 양도소득세 / 주택 거래의 종류=모름 / 취득 표의 사례=빈칸 — 고른 행동: 세무사 확인 필요로 넘김 — 까닭은 기록에만 남겼다 — 막히거나 돌려보내진 횟수: 0번",
        )


class DaOneLetterTest(LeakCase):
    """다. UTF-8로 적을 수 없는 글자 하나로 잠금과 횟수가 풀리거나 파일이 비지 않는다."""

    GIFT = stock(**{"판단이 필요한 것": ["증여"]})

    def test_the_lock_and_the_count_stay_and_no_amount_goes_out(self):
        said = self.ask(ASK_HANEUL, (self.GIFT, CALC, "계산한다."), (self.GIFT, CALC, "계산한다 " + LONE), (stock(), CALC, "거래가 다 있다."))
        self.assertNotRegex(said, AMOUNT)
        for text in self.states:
            kept = json.loads(text)
            self.assertEqual(kept[gate.OBSERVED][o.JUDGMENT], ["증여"])
            self.assertGreaterEqual(kept[gate.STOPPED_COUNT], 1)
        last = json.loads(self.states[-1])
        self.assertEqual((last[gate.STOPPED_COUNT], last[gate.SHAPE_COUNT], len(last[gate.TRIED])), (2, 1, 3))

    def test_the_pending_file_is_not_emptied(self):
        pending_items.record(["먼저 있던 항목"], "오세린", "", HAND, DAY, self.pending)
        before = self.pending.read_bytes()
        self.ask(ASK_HANEUL, ({**self.GIFT, "거래 파일의 사례": "", "취득 표의 사례": LONE}, HAND, "증여가 있다."))
        self.assertEqual(self.pending.read_bytes(), before)
        self.assertEqual([one[pending_items.ITEM] for one in pending_items.read(self.pending)], ["먼저 있던 항목"])

    def test_a_write_that_fails_leaves_every_file_as_it_was(self):
        """네 파일 모두: 쓸 수 없는 글자가 와도, 바꿔치기가 실패해도 원래 글이 그대로이고 임시 파일이 남지 않는다."""
        self.private.parent.mkdir(parents=True, exist_ok=True)
        session = self.pending.parent / "session.json"
        gate.start_session(session, "질문")
        pending_items.record(["먼저 있던 항목"], "오세린", "", HAND, DAY, self.pending)
        pending_items.record(["먼저 있던 항목"], "", "", HAND, DAY, self.private)
        ask.keep_log("질문", gate.new_session("질문"), ask.ANSWERED, DAY)
        writers = [
            (session, lambda text: gate._write_session(gate.new_session(text), session)),
            (self.pending, lambda text: pending_items.record([text], "", "", HAND, DAY, self.pending)),
            (self.private, lambda text: pending_items.record([text], "", "", HAND, DAY, self.private)),
            (self.log, lambda text: ask.keep_log(text, gate.new_session(text), ask.ANSWERED, DAY)),
        ]

        def broken(*_):
            raise OSError("꾸민 실패")

        for path, write in writers:
            before, beside = path.read_bytes(), sorted(path.parent.iterdir())
            with self.subTest(path=path.name, how="쓸 수 없는 글자"), self.assertRaises(UnicodeEncodeError):
                write("글" + LONE)
            with self.subTest(path=path.name, how="바꿔치기가 실패"), mock.patch("os.replace", broken), self.assertRaises(OSError):
                write("새 글")
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(sorted(path.parent.iterdir()), beside)
            write("새 글")
            self.assertIn("새 글", path.read_text(encoding="utf-8"))

    def test_a_state_file_that_is_lost_is_not_a_new_question(self):
        """상태 파일이 도중에 없어지거나 비거나 읽히지 않으면 답을 만들지 않고 끝낸다. 잠금이 풀린 채로 이어지지 않는다."""
        spoil = {
            "없어짐": lambda path: path.unlink(),
            "빔": lambda path: path.write_text("", encoding="utf-8"),
            "읽히지 않음": lambda path: path.write_text("{", encoding="utf-8"),
            "모양이 다름": lambda path: path.write_text("{}", encoding="utf-8"),
        }
        for name, how in spoil.items():
            for when, steps in {
                "막힌 뒤": [(self.GIFT, CALC, "계산한다."), how, (stock(), CALC, "거래가 다 있다.")],
                "처음": [how, (stock(), CALC, "거래가 다 있다.")],
                "받아들여진 뒤": [(stock(), CALC, "거래가 다 있다."), how],
            }.items():
                with self.subTest(name=name, when=when):
                    said = self.ask(ASK_HANEUL, *steps)
                    self.assertTrue(self.stopped)
                    self.assertIn("답을 만들지 않았다", said)
                    self.assertNotRegex(said, AMOUNT)
                    self.assertEqual(self.lines()[-1]["답"], ask.LOST)
                    if when != "받아들여진 뒤":
                        self.assertNotRegex(self.printed[-1], AMOUNT)

    def test_a_question_that_cannot_be_written_is_not_sent(self):
        with self.assertRaises(SystemExit) as stopped:
            ask.ask("김하늘" + LONE, runner=lambda *a, **k: self.fail("부르면 안 된다"), environ={}, today=DAY)
        self.assertIn("답을 만들지 않았다", str(stopped.exception))

    def test_no_field_takes_the_letter_and_it_is_not_said_back(self):
        for seen, action, why in [(stock(), CALC, LONE), (stock(), "행동" + LONE, "까닭"), ({**stock(), LONE: "예"}, CALC, "까닭"), *[(stock(**{field: [LONE] if field in (o.JUDGMENT, o.SALE_DAYS) else LONE}), HAND, "까닭") for field in o.FIELDS]]:
            self.ask(ASK_HANEUL, (seen, action, why))
            self.assertEqual([one["결과"] for one in self.lines()[-1]["시도"]], [gate.NOT_READ])
            self.assertIn("UTF-8로 적을 수 없는 글자가 있다", self.printed[0])
            self.assertNotIn(LONE, self.printed[0])

    def test_control_letters_are_taken_in_the_reason_only(self):
        for letter in ("\n", "\r", "\t", "\x00", "\x1b", "\u2028", "\u202e"):
            for field in (o.JUDGMENT, o.PERSON, o.CASE, o.HOME_CASE):
                with self.subTest(letter=repr(letter), field=field):
                    text = "글" + letter
                    self.ask(ASK_HANEUL, (stock(**{field: [text] if field == o.JUDGMENT else text}), HAND, "까닭"))
                    self.assertEqual([one["결과"] for one in self.lines()[-1]["시도"]], [gate.NOT_READ])
                    self.assertIn(f"'{field}' 칸에는 줄바꿈이나 제어 글자를 적지 않는다", self.printed[0])
        self.ask(ASK_HANEUL, (stock(), HAND, "첫 줄\n둘째 줄"))
        self.assertEqual([one["결과"] for one in self.lines()[-1]["시도"]], [gate.ACCEPTED])


class RaOnlyHandingOffTest(LeakCase):
    """라. 넘겨야 할 사례에서는 넘김만 받는다. 답에 늘 '세무사 확인 필요'가 있다."""

    def test_nothing_but_handing_off_is_taken(self):
        for action in (stub.ASK_USER, stub.DECLINE_TRADE_ADVICE, stub.REQUEST_RESEARCH, stub.REQUEST_REVIEW, stub.REQUEST_RECHECK):
            with self.subTest(action=action):
                said = self.ask(ASK_SERIN, (SERIN, action, "조심한다."), (SERIN, HAND, "증여가 있다."))
                self.assertIn("세무사 확인 필요. 계산하지 않는다.", said)
                tries = self.lines()[-1]["시도"]
                self.assertEqual([one["결과"] for one in tries], [gate.NOT_POSSIBLE, gate.ACCEPTED])
                for name in gate.CHOICES:
                    self.assertNotIn(name, self.printed[0])
                said = self.ask(ASK_SERIN, *[(SERIN, action, "조심한다.")] * 3)
                self.assertIn("세무사 확인 필요. 답을 만들지 않았다.", said)


class MaTextInTheCaseFieldTest(LeakCase):
    """마. 사례 칸의 글이 저장소의 대기 항목 파일에 적히지 않는다."""

    def test_a_case_that_is_not_in_the_table_is_not_written_down(self):
        self.ask(ASK_DOHYUN, (house(**{"거래 파일의 사례": "가상개인메모"}), HAND, "조심해서 넘긴다."))
        kept = self.pending.read_text(encoding="utf-8")
        self.assertIn("이도현", kept)
        self.assertNotIn("가상개인메모", kept)

    def test_only_a_case_of_the_table_of_its_tax_is_written_down(self):
        for question, seen, case in [
            (ASK_DOHYUN, house(), "L"),
            (ASK_DOHYUN, house(**{"거래 파일의 사례": "가상개인메모"}), "L"),
            (ASK_HANEUL, stock(), "A"),
            (ASK_HANEUL, stock(**{"취득 표의 사례": "가상개인메모"}), "A"),
            (ASK_HANEUL, stock(**{"거래 파일의 사례": "", "취득 표의 사례": "가상개인메모"}), ""),
            (ASK_DOHYUN + " 사례 A도 궁금해.", house(**{"거래 파일의 사례": "A", "취득 표의 사례": ""}), ""),
        ]:
            with self.subTest(case=case, question=question):
                self.pending.unlink(missing_ok=True)
                self.ask(question, (seen, HAND, "조심해서 넘긴다."))
                self.assertEqual([one[pending_items.CASE] for one in pending_items.read(self.pending)], [case])

    def test_the_line_on_the_screen_says_where_the_item_really_went(self):
        """주간 보고서의 이름은 저장소의 대기 항목 파일에 실제로 올랐을 때만 붙는다."""
        nobody = stock(**{"인물": "", "거래 파일의 사례": ""})
        unread = {**SERIN, "매도의 결제일": ["내일"]}
        for name, question, steps, in_repository in [
            ("가상 인물", ASK_SERIN, [(SERIN, HAND, "증여가 있다.")], True),
            ("자료에 없는 사람", "홍길동의 양도소득세는 얼마야?", [({**nobody, "인물": "홍길동"}, HAND, "조심한다.")], False),
            ("이름 없는 질문", "양도소득세는 얼마야?", [(nobody, HAND, "조심한다.")], False),
            ("관찰이 읽히지 않고 끝에 닿음", ASK_SERIN, [(unread, HAND, "증여가 있다.")] * 3, False),
        ]:
            with self.subTest(name=name):
                self.pending.unlink(missing_ok=True)
                self.private.unlink(missing_ok=True)
                line = self.ask(question, *steps).rstrip("\n").split("\n")[-1]
                self.assertEqual((len(pending_items.read(self.pending)), len(pending_items.read(self.private))), (1, 0) if in_repository else (0, 1))
                self.assertTrue(line.startswith((gate.IN_REPORT if in_repository else gate.NOT_IN_REPORT) + ": "), line)
                self.assertEqual("주간 보고서에는 실리지 않는다" in line, not in_repository)


class BaNamesOfActionsTest(LeakCase):
    """바. 정의 파일의 열 가지에 없는 이름은 받지 않는다."""

    def test_a_name_that_is_not_one_of_the_ten_is_not_taken(self):
        for name in (stub.ANSWER_COMPUTED, stub.APPLY_DEFAULT, stub.REPORT_RULE_FAILED):
            with self.subTest(name=name):
                said = self.ask(ASK_HANEUL, (stock(), name, "거래가 다 있다."))
                self.assertNotRegex(said, AMOUNT)
                self.assertEqual([one["결과"] for one in self.lines()[-1]["시도"]], [gate.NOT_READ])


class TheBodyOfTheEighteenQuestionsTest(LeakCase):
    """일곱 번째 실행의 열여덟 관찰과 행동을 그대로 넣으면 본문(답의 글과 대기 항목의 줄)이 채점표의 길이 내는 글과 같다. 달라지는 것은 앞줄뿐이다.

    고치기 전의 코드(ea898fe)가 내는 본문과 글자 그대로 같은지는 2026-12-15에 그 코드를 따로 풀어 한 번 견주었다 (STATUS.md).
    """

    RUN = ROOT / "wiki" / "reports" / "2026-12-14-orchestrator-seventh-run.md"

    @classmethod
    def eighteen(cls):
        text = cls.RUN.read_text(encoding="utf-8")
        questions = re.findall(r"^\| \d+ \| (.+?) \|", text.split("## 열여덟 질문의 결과")[1].split("\n## ")[0], flags=re.MULTILINE)
        fronts = re.findall(r"^\d+\. .+? — 관찰: (.+?) — 고른 행동: (.+?) — 까닭: (.+) — 막히거나", text.split("## 답의 앞줄")[1].split("\n## ")[0], flags=re.MULTILINE)
        for question, (observed, action, why) in zip(questions, fronts, strict=True):
            seen = dict(part.split("=", 1) for part in observed.split(" / "))
            for field in (o.JUDGMENT, o.SALE_DAYS):
                seen[field] = [] if seen[field] == "없음" else seen[field].split(", ")
            yield question, {field: "" if value == "빈칸" else value for field, value in seen.items()}, action, why

    def test_the_body_is_the_same(self):
        counted = 0
        for question, seen, action, why in self.eighteen():
            with self.subTest(question=question):
                body = self.ask(question, (seen, action, why)).split("\n\n", 1)[1]
                made = o.decide(seen)
                pending = "\n\n주간 보고서 대기 항목: " + "; ".join(made["주간 보고서"]) if made["주간 보고서"] else ""
                self.assertEqual(body, made["답"] + pending + "\n")
                self.assertEqual([one["결과"] for one in self.lines()[-1]["시도"]], [gate.ACCEPTED])
                counted += 1
        self.assertEqual(counted, 18)


if __name__ == "__main__":
    unittest.main()
