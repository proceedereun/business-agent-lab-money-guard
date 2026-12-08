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
        "개정 표시": "<개정 2024. 12. 31.>",
        "예외": "없음",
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


class LawArticleUrlTest(unittest.TestCase):
    """인용의 원문 주소는 법제처의 조문 페이지여야 한다 (사용자가 정함, 2026-12-08)."""

    def test_law_site_pages(self):
        for url in [URL, "https://law.go.kr/LSW/lsLawLinkInfo.do?lsJoLnkSeq=1&chrClsCd=010202", "https://www.law.go.kr/법령/소득세법/제110조"]:
            with self.subTest(url=url):
                self.assertTrue(v.is_law_article_url(url))

    def test_tax_office_pages_and_pdf_files_are_not_quoted_from(self):
        for url in [
            "",
            None,
            "https://www.nts.go.kr/x",
            "https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=1&fleSn=2#page=10",
            "https://www.law.go.kr/LSW/lsPdfPrint.do?lsiSeq=1&efYd=20260701#page=62",
            "https://www.law.go.kr/LSW/flDownload.do?flSeq=1&name=x.pdf",
            "https://www.law.go.kr/x.PDF",
            "https://blog.example.com/x",
        ]:
            with self.subTest(url=url):
                self.assertFalse(v.is_law_article_url(url))


class RevisionMarkTest(unittest.TestCase):
    """조문 끝의 개정 표시는 날짜만 견준다. 꺾쇠와 띄어쓰기는 견주지 않는다."""

    def test_same_dates_read_the_same(self):
        first = v.read_revision("<개정 2024. 12. 31.>")
        self.assertIsNotNone(first)
        for text in ["개정 2024.12.31.", "＜개정 2024. 12. 31.＞", " <개정  2024. 12. 31.> "]:
            with self.subTest(text=text):
                self.assertEqual(v.read_revision(text), first)
        self.assertEqual(v.read_revision("<개정 2017. 12. 19., 2020. 12. 29.>"), v.read_revision("<개정 2020. 12. 29., 2017. 12. 19.>"))

    def test_different_dates_read_differently(self):
        self.assertNotEqual(v.read_revision("<개정 2024. 12. 31.>"), v.read_revision("<개정 2023. 12. 31.>"))
        self.assertNotEqual(v.read_revision("<개정 2024. 12. 31.>"), v.read_revision("없음"))

    def test_no_mark_on_the_article_is_an_answer(self):
        self.assertIsNotNone(v.read_revision("없음"))

    def test_not_written_is_unknown(self):
        for text in ["", None, "확인 못 함", "최근에 개정됨", "2024-13-45"]:
            with self.subTest(text=text):
                self.assertIsNone(v.read_revision(text))


PERIOD_END = v.read_date("2026-12-31")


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

    def test_no_pass_when_the_address_is_not_a_law_article_page(self):
        for url in ["https://www.nts.go.kr/x", "https://www.law.go.kr/LSW/lsPdfPrint.do?lsiSeq=1"]:
            with self.subTest(url=url):
                case = entry()
                case["검토"]["원문 주소"] = url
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

    def test_different_effective_dates_pass_with_a_mark(self):
        """법제처는 법 전체의 판마다 시행일을 따로 보여 줘서 같은 조문도 연 페이지에 따라 날짜가 다르다."""
        case = entry()
        case["검토"]["조문의 시행일"] = "2026-07-01"
        final, marks = v.decide(case)
        self.assertEqual(final, "통과")
        self.assertIn(v.MARK_DATE_DIFFERS, marks)
        self.assertIn("다시 확인할 항목", v.MARK_DATE_DIFFERS)
        self.assertNotIn(v.MARK_DATE_DIFFERS, v.decide(entry())[1])

    def test_effective_date_must_be_before_the_end_of_the_period(self):
        for side in ["연구", "검토"]:
            for day, passes in [("2026-12-30", True), ("2026-12-31", False), ("2027-01-01", False)]:
                with self.subTest(side=side, day=day):
                    case = entry()
                    case[side]["조문의 시행일"] = day
                    final, marks = v.decide(case, period_end=PERIOD_END)
                    self.assertEqual(final, "통과" if passes else "확인 못 함")
                    if not passes:
                        self.assertTrue(any("적용 기간" in mark for mark in marks))

    def test_end_of_the_period_comes_from_the_rule_document(self):
        import overseas_stock_tax

        end = overseas_stock_tax.read_period()[1]
        case = entry()
        case["연구"]["조문의 시행일"] = end.isoformat()
        self.assertEqual(v.decide(case)[0], "확인 못 함")
        self.assertEqual(v.decide(case, period_end=v.read_date("2099-01-01"))[0], "통과")

    def test_waits_when_revision_marks_differ(self):
        case = entry()
        case["검토"]["개정 표시"] = "<개정 2023. 12. 31.>"
        final, marks = v.decide(case)
        self.assertEqual(final, "판정 대기")
        self.assertIn(v.MARK_REVISION_DIFFERS, marks)

    def test_same_revision_mark_written_differently_still_passes(self):
        case = entry()
        case["검토"]["개정 표시"] = "개정 2024.12.31."
        self.assertEqual(v.decide(case), ("통과", ["실행 기록: 깨끗함"]))

    def test_passes_with_a_mark_when_a_revision_mark_is_not_written(self):
        for side in ["연구", "검토"]:
            for value in ["", "확인 못 함"]:
                with self.subTest(side=side, value=value):
                    case = entry()
                    case[side]["개정 표시"] = value
                    final, marks = v.decide(case)
                    self.assertEqual(final, "통과")
                    self.assertIn(v.MARK_REVISION_UNKNOWN, marks)
                    self.assertIn("다시 확인할 항목", v.MARK_REVISION_UNKNOWN)

    def test_exceptions_do_not_change_the_verdict(self):
        case = entry()
        case["연구"]["예외"] = "지어낸 예외: 다른 세율이 적용되는 주식"
        self.assertEqual(v.decide(case), ("통과", ["실행 기록: 깨끗함"]))

    def test_reports_in_the_old_shape_wait_for_a_new_run(self):
        """전제와 개정 표시가 없던 때의 판정은 새 규칙으로 통과시키지 않는다."""
        for side in ["연구", "검토"]:
            for field in ["개정 표시", "예외"]:
                with self.subTest(side=side, field=field):
                    case = entry()
                    del case[side][field]
                    final, marks = v.decide(case)
                    self.assertEqual(final, "판정 대기")
                    self.assertIn(v.MARK_OLD_SHAPE, marks)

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
        for field in ["개정 표시", "예외"]:
            broken = report()
            del broken[field]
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
                "개정 표시",
                "원문을 확인한 날",
                "시행 예정 개정",
                "예외",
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
                    self.assertTrue(v.is_law_article_url(row["원문 주소"]))
                    self.assertTrue(v.read_date(row["조문의 시행일"]))
                    self.assertTrue(row["원문을 확인한 날"])

    def test_rendering_a_filled_entry(self):
        text = v.render({"C01": entry()}, numbers=["C01", "C02"])
        rows = [line for line in text.splitlines() if line.startswith("| C")]
        self.assertEqual(len(rows), 2)
        self.assertIn("| C01 | 통과 | 통과 | 통과 | 가상법 제1조 제1항 | " + URL, rows[0])
        self.assertIn("| 2026-01-01 | <개정 2024. 12. 31.> | 2026-12-08 | 없음 | 없음 | 실행 기록: 깨끗함 |", rows[0])
        self.assertIn("| C02 |  |  | 판정 대기 |", rows[1])

    def test_exceptions_of_both_sides_are_shown(self):
        case = entry()
        case["연구"]["예외"] = "지어낸 예외 하나"
        row = [line for line in v.render({"C01": case}, numbers=["C01"]).splitlines() if line.startswith("| C01")][0]
        self.assertIn("| 연구: 지어낸 예외 하나 / 검토: 없음 |", row)

    def test_file_says_the_premise(self):
        self.assertIn(v.PREMISE, self.text)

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
