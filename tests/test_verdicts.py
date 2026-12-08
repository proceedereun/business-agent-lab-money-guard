"""최종 판정을 정하는 규칙과 판정 파일의 모양을 확인한다.

여기 조문, 주소, 문장은 규칙을 보려고 지어낸 것이다. 실제 판정이 아니다.
"""

import copy
import itertools
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import claims  # noqa: E402
import verdicts as v  # noqa: E402

URL = "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1"
CHECKED = {"결과": "확인됨", "까닭": "", "확인한 날": "2026-12-08"}
NOT_CHECKED = {"결과": "확인 못 함", "까닭": "인용한 문장이 페이지에 없다", "확인한 날": "2026-12-08"}


def report(verdict="통과", **changes):
    made = {
        "번호": "C99",
        "판정": verdict,
        "근거 조문": "가상법 제1조 제1항",
        "원문 주소": URL,
        "인용한 문장": "지어낸 문장으로 규칙의 모양만 본다고 적어 둔 것이다.",
        "조문의 시행일": "2026-01-01",
        "시행 예정 개정": "없음",
        "언제까지 맞았는지": "",
    }
    made.update(changes)
    return made


def entry(research="통과", review="통과", log="깨끗함", **changes):
    made = {
        "연구": report(research),
        "연구 인용": dict(CHECKED),
        "검토": report(review),
        "검토 인용": dict(CHECKED),
        "실행 기록": log,
    }
    made.update(changes)
    return made


class OfficialUrlTest(unittest.TestCase):
    def test_official_sites_and_addresses_under_them(self):
        for url in [
            "https://law.go.kr/법령/소득세법",
            "https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=1",
            "http://www.law.go.kr/x",
            "https://nts.go.kr/nts/cm/cntnts/cntntsView.do?mi=2312",
            "https://www.nts.go.kr/x",
            "https://taxlaw.nts.go.kr/qt/USEQTA002P.do",
        ]:
            with self.subTest(url=url):
                self.assertTrue(v.is_official_url(url))

    def test_everything_else_is_not_evidence(self):
        for url in [
            "",
            None,
            "확인 못 함",
            "law.go.kr/x",
            "ftp://law.go.kr/x",
            "https://law.go.kr.example.com/x",
            "https://example.com/law.go.kr",
            "https://law.go.kr@example.com/x",
            "https://fakelaw.go.kr/x",
            "https://www.hometax.go.kr/x",
            "https://blog.naver.com/x",
            "https://www.youtube.com/watch?v=x",
        ]:
            with self.subTest(url=url):
                self.assertFalse(v.is_official_url(url))


class FinalVerdictTest(unittest.TestCase):
    def test_there_are_exactly_five_verdicts(self):
        self.assertEqual(v.VERDICTS, ("통과", "탈락", "지난 기준", "판정 대기", "확인 못 함"))

    def test_pass_when_both_agree_and_everything_is_confirmed(self):
        final, marks = v.decide(entry())
        self.assertEqual(final, "통과")
        self.assertEqual(marks, ["실행 기록: 깨끗함"])

    def test_no_pass_without_source_address(self):
        for side in ["연구", "검토"]:
            for url in ["", "확인 못 함", "https://blog.example.com/x"]:
                with self.subTest(side=side, url=url):
                    case = entry()
                    case[side]["원문 주소"] = url
                    final, marks = v.decide(case)
                    self.assertEqual(final, "확인 못 함")
                    self.assertTrue(any("원문 주소" in mark for mark in marks))

    def test_no_pass_without_article(self):
        case = entry()
        case["연구"]["근거 조문"] = "확인 못 함"
        self.assertEqual(v.decide(case)[0], "확인 못 함")

    def test_no_pass_without_effective_date(self):
        for value in ["", "확인 못 함", "2026년 1월 1일", "2026-13-01"]:
            with self.subTest(value=value):
                case = entry()
                case["검토"]["조문의 시행일"] = value
                final, marks = v.decide(case)
                self.assertEqual(final, "확인 못 함")
                self.assertTrue(any("시행일" in mark for mark in marks))

    def test_waits_when_effective_dates_differ(self):
        case = entry()
        case["검토"]["조문의 시행일"] = "2025-01-01"
        self.assertEqual(v.decide(case)[0], "판정 대기")

    def test_waits_when_verdicts_differ(self):
        for research, review in itertools.permutations(["통과", "탈락", "지난 기준", "확인 못 함"], 2):
            with self.subTest(research=research, review=review):
                final, marks = v.decide(entry(research, review))
                self.assertEqual(final, "판정 대기")
                self.assertIn("연구와 검토의 판정이 다름", marks)

    def test_same_verdict_other_than_pass_stays(self):
        for verdict in ["탈락", "지난 기준", "확인 못 함", "판정 대기"]:
            with self.subTest(verdict=verdict):
                self.assertEqual(v.decide(entry(verdict, verdict))[0], verdict)

    def test_past_standard_says_until_when(self):
        case = entry("지난 기준", "지난 기준")
        case["연구"]["언제까지 맞았는지"] = "2024-12-31"
        final, marks = v.decide(case)
        self.assertEqual(final, "지난 기준")
        self.assertIn("지난 기준: 2024-12-31까지 (연구)", marks)

    def test_passes_with_a_mark_when_only_upcoming_amendment_is_unknown(self):
        for side in ["연구", "검토"]:
            for value in ["확인 못 함", "", "아마 없음"]:
                with self.subTest(side=side, value=value):
                    case = entry()
                    case[side]["시행 예정 개정"] = value
                    final, marks = v.decide(case)
                    self.assertEqual(final, "통과")
                    self.assertIn(v.MARK_AMENDMENT_UNKNOWN, marks)

    def test_upcoming_amendment_is_marked(self):
        case = entry()
        amendment = "2027-01-01 https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=2"
        case["연구"]["시행 예정 개정"] = amendment
        case["검토"]["시행 예정 개정"] = amendment
        final, marks = v.decide(case)
        self.assertEqual(final, "통과")
        self.assertIn("시행 예정 개정 있음: " + amendment, marks)

    def test_amendment_with_unofficial_address_counts_as_unknown(self):
        case = entry()
        case["연구"]["시행 예정 개정"] = "2027-01-01 https://news.example.com/x"
        final, marks = v.decide(case)
        self.assertEqual(final, "통과")
        self.assertIn(v.MARK_AMENDMENT_UNKNOWN, marks)

    def test_marks_when_two_sides_see_different_amendments(self):
        case = entry()
        case["검토"]["시행 예정 개정"] = "2027-01-01 https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=2"
        final, marks = v.decide(case)
        self.assertEqual(final, "통과")
        self.assertIn(v.MARK_AMENDMENT_DIFFERS, marks)

    def test_quote_not_found_turns_that_side_into_not_confirmed(self):
        final, marks = v.decide(entry(**{"연구 인용": dict(NOT_CHECKED)}))
        self.assertEqual(final, "판정 대기")  # 연구는 확인 못 함, 검토는 통과
        self.assertIn("연구 인용 확인 못 함: 인용한 문장이 페이지에 없다", marks)
        final, _ = v.decide(entry(**{"연구 인용": dict(NOT_CHECKED), "검토 인용": dict(NOT_CHECKED)}))
        self.assertEqual(final, "확인 못 함")

    def test_quote_not_checked_yet_cannot_pass(self):
        for missing in ["연구 인용", "검토 인용"]:
            with self.subTest(missing=missing):
                case = entry()
                del case[missing]
                self.assertNotEqual(v.decide(case)[0], "통과")

    def test_failed_quote_check_also_stops_a_fail_verdict(self):
        case = entry("탈락", "탈락", **{"연구 인용": dict(NOT_CHECKED), "검토 인용": dict(NOT_CHECKED)})
        self.assertEqual(v.decide(case)[0], "확인 못 함")

    def test_waits_when_log_check_caught_something(self):
        final, marks = v.decide(entry(log="걸림"))
        self.assertEqual(final, "판정 대기")
        self.assertEqual(marks, ["실행 기록: 걸림"])

    def test_waits_when_log_was_not_checked(self):
        for log in [None, "", "모름"]:
            with self.subTest(log=log):
                final, marks = v.decide(entry(log=log))
                self.assertEqual(final, "판정 대기")
                self.assertIn("실행 기록 검사 없음", marks)

    def test_waits_when_a_side_is_missing(self):
        self.assertEqual(v.decide({}), ("판정 대기", ["연구 판정 없음"]))
        case = entry()
        del case["검토"]
        final, marks = v.decide(case)
        self.assertEqual(final, "판정 대기")
        self.assertIn("검토 판정 없음", marks)

    def test_same_input_gives_same_result_and_input_is_untouched(self):
        case = entry()
        case["검토"]["시행 예정 개정"] = "확인 못 함"
        before = copy.deepcopy(case)
        first = v.decide(case)
        self.assertEqual(case, before)
        for _ in range(5):
            self.assertEqual(v.decide(copy.deepcopy(before)), first)

    def test_pass_only_when_both_say_pass_and_log_is_clean(self):
        logs = ["깨끗함", "걸림", None]
        checks = [CHECKED, NOT_CHECKED, None]
        for research, review, log, check in itertools.product(v.VERDICTS, v.VERDICTS, logs, checks):
            case = entry(research, review, log)
            case["연구 인용"] = check
            final, _ = v.decide(case)
            self.assertIn(final, v.VERDICTS)
            if final == "통과":
                self.assertEqual((research, review, log, check), ("통과", "통과", "깨끗함", CHECKED))


class ReportShapeTest(unittest.TestCase):
    def test_reads_the_report_out_of_an_answer(self):
        import json

        answer = "찾아본 결과입니다.\n```json\n" + json.dumps(report(), ensure_ascii=False) + "\n```\n끝."
        self.assertEqual(v.parse_report(answer), report())

    def test_refuses_a_sixth_verdict(self):
        self.assertTrue(v.report_problems(report("대체로 맞음")))

    def test_refuses_missing_fields(self):
        broken = report()
        del broken["원문 주소"]
        self.assertTrue(v.report_problems(broken))
        with self.assertRaises(ValueError):
            v.parse_report("{}")
        with self.assertRaises(ValueError):
            v.parse_report("답이 없다")

    def test_good_report_has_no_problems(self):
        self.assertEqual(v.report_problems(report()), [])
        self.assertEqual(v.report_problems(report("확인 못 함", **{"원문 주소": "", "인용한 문장": ""})), [])


class VerdictFileTest(unittest.TestCase):
    def setUp(self):
        self.text = v.VERDICT_FILE.read_text(encoding="utf-8")
        self.rows = claims.read_claims(v.VERDICT_FILE.name)
        self.inputs = v.load_inputs()

    def test_columns(self):
        self.assertEqual(
            v.COLUMNS,
            [
                "번호",
                "연구 판정",
                "검토 판정",
                "최종 판정",
                "근거 조문",
                "원문 주소",
                "인용한 문장",
                "조문의 시행일",
                "원문을 확인한 날",
                "시행 예정 개정",
                "표시",
            ],
        )
        self.assertEqual(list(self.rows[0]), v.COLUMNS)

    def test_one_row_for_every_claim(self):
        self.assertEqual([row["번호"] for row in self.rows], [row["번호"] for row in claims.read_claims()])

    def test_only_five_verdicts_appear(self):
        for row in self.rows:
            with self.subTest(claim=row["번호"]):
                self.assertIn(row["최종 판정"], v.VERDICTS)
                for column in ["연구 판정", "검토 판정"]:
                    self.assertIn(row[column], v.VERDICTS + ("",))

    def test_file_is_what_the_script_makes_from_the_inputs(self):
        self.assertEqual(self.text, v.render(self.inputs))

    def test_inputs_only_hold_known_claims(self):
        numbers = [row["번호"] for row in claims.read_claims()]
        for number in self.inputs:
            self.assertIn(number, numbers)

    def test_passed_rows_have_official_address_and_effective_date(self):
        for row in self.rows:
            if row["최종 판정"] == "통과":
                with self.subTest(claim=row["번호"]):
                    self.assertTrue(v.is_official_url(row["원문 주소"]))
                    self.assertTrue(v.read_date(row["조문의 시행일"]))
                    self.assertTrue(row["원문을 확인한 날"])

    def test_rendering_a_filled_entry(self):
        text = v.render({"C01": entry()}, numbers=["C01", "C02"])
        rows = [line for line in text.splitlines() if line.startswith("| C")]
        self.assertEqual(len(rows), 2)
        self.assertIn("| C01 | 통과 | 통과 | 통과 | 가상법 제1조 제1항 | " + URL, rows[0])
        self.assertIn("| 2026-01-01 | 2026-12-08 | 없음 | 실행 기록: 깨끗함 |", rows[0])
        self.assertIn("| C02 |  |  | 판정 대기 |", rows[1])

    def test_table_bars_inside_values_do_not_break_the_table(self):
        case = entry()
        case["연구"]["인용한 문장"] = "앞 | 뒤\n다음 줄"
        text = v.render({"C01": case}, numbers=["C01"])
        row = [line for line in text.splitlines() if line.startswith("| C01")][0]
        self.assertEqual(len(row.strip("|").split("|")), len(v.COLUMNS))

    def test_script_does_not_read_expected_values(self):
        self.assertNotIn("expected", Path(v.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
