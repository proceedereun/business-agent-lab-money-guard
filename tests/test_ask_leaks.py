"""사용자 화면과 저장소의 기록 파일로 새는 길을 막았는지 본다 (사용자가 정함, 2026-12-15).

저장소 밖의 Claude와 ChatGPT가 2026-12-15에 커밋 ea898fe를 읽고 가상의 입력으로 다시 낸 것 여섯(가~바)이다 (사용자가 전함).
모두 총괄이 틀렸다고 치고 넣은 입력이다. 이 테스트는 모델을 부르지 않는다.
받을지 정하는 스크립트가 낸 글이 아니라, 사용자에게 나가는 마지막 글(ask.ask 가 돌려주는 글)과 파일의 상태를 본다.
"""

import io
import json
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


class NaWordsOfTheAgentTest(LeakCase):
    """나. 총괄이 쓴 글은 화면에 한 글자도 나가지 않는다."""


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


if __name__ == "__main__":
    unittest.main()
