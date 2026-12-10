"""주간 보고서와 총괄의 대기 항목이 쌓이는 자리를 확인한다.

보고서는 scripts/weekly_report.py 가 쓴다. 손으로 쓰지 않는다.
세무사 확인으로 넘겨야 하는 사례는 사용자가 정한 사례 표(docs/requirements.md)에서 가져온다. 테스트만 그 표를 읽는다.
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

import claims  # noqa: E402
import orchestrator as o  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import pending_items  # noqa: E402
import sample_person  # noqa: E402
import verdicts  # noqa: E402
import weekly_report as report  # noqa: E402

DAY = date(2026, 12, 10)
FIRST_LINE = r"^# 이번 주 내가 할 일 (\d+)건$"


def rows():
    return claims.read_claims(verdicts.VERDICT_FILE.name)


def first_screen(text):
    return text.split("\n" + report.NOTES_TITLE)[0]


def count_in_first_line(text):
    return int(re.match(FIRST_LINE, text.splitlines()[0]).group(1))


def numbered(text):
    return [line for line in first_screen(text).splitlines() if re.match(r"\d+\. ", line)]


def extra_row(number, final):
    return {**rows()[0], "번호": number, "최종 판정": final, "표시": "실행 기록: 깨끗함"}


class WeeklyReportTest(unittest.TestCase):
    def setUp(self):
        self.text = report.render(today=DAY)
        self.screen = first_screen(self.text)

    def test_first_line_says_how_many_things_i_have_to_do(self):
        self.assertRegex(self.text.splitlines()[0], FIRST_LINE)

    def test_the_number_in_the_first_line_is_the_number_of_items_below(self):
        self.assertEqual(count_in_first_line(self.text), len(numbered(self.text)))
        self.assertEqual(count_in_first_line(self.text), len(report.to_do()))
        self.assertGreater(count_in_first_line(self.text), 0)

    def test_first_screen_holds_only_the_things_to_do(self):
        lines = [line for line in self.screen.splitlines()[1:] if line.strip()]
        others = [line for line in lines if not re.match(r"\d+\. ", line)]
        self.assertLessEqual(len(others), 2, others)  # 날짜 줄과 가상 인물이라는 줄까지
        self.assertIn(report.NOTES_TITLE, self.text)
        self.assertLess(self.text.index(report.NOTES_TITLE), self.text.index(report.DETAILS_TITLE))

    def test_every_claim_waiting_for_a_verdict_is_in_the_report(self):
        waiting = [row["번호"] for row in rows() if row["최종 판정"] in (verdicts.WAITING, verdicts.UNKNOWN)]
        self.assertTrue(waiting, "판정 파일에 판정 대기가 하나도 없다. 이 테스트가 아무것도 보지 못한다")
        for number in waiting:
            with self.subTest(number=number):
                self.assertEqual(len([line for line in numbered(self.text) if re.search(rf"주장 {number}\b", line)]), 1)

    def test_every_case_handed_to_a_tax_accountant_is_in_the_report(self):
        table = sample_person.read_table(ROOT / "docs" / "requirements.md", "사례")
        handed = [row["인물"] for row in table if "세무사 확인 필요" in row.get("기대하는 답", "")]
        self.assertEqual(len(handed), 2)
        for person in handed:
            with self.subTest(person=person):
                self.assertEqual(len([line for line in numbered(self.text) if person in line and "세무사" in line]), 1)

    def test_one_more_waiting_claim_makes_the_number_one_larger(self):
        for final in (verdicts.WAITING, verdicts.UNKNOWN):
            with self.subTest(final=final):
                more = report.render(verdict_rows=rows() + [extra_row("C99", final)], today=DAY)
                self.assertEqual(count_in_first_line(more), count_in_first_line(self.text) + 1)
                self.assertEqual(count_in_first_line(more), len(numbered(more)))
                self.assertIn("주장 C99", first_screen(more))

    def test_one_more_case_handed_off_makes_the_number_one_larger(self):
        pending = pending_items.read() + [{"날짜": "2026-12-10", "인물": "지어낸 사람", "사례": "", "대기 항목": "세무사 확인 필요: 명의", "행동": o.stub.HAND_OFF}]
        more = report.render(pending=pending, today=DAY)
        self.assertEqual(count_in_first_line(more), count_in_first_line(self.text) + 1)
        self.assertIn("지어낸 사람", first_screen(more))

    def test_a_passed_claim_does_not_count_unless_it_carries_a_mark_to_check_again(self):
        more = report.render(verdict_rows=rows() + [extra_row("C99", verdicts.PASS)], today=DAY)
        self.assertEqual(count_in_first_line(more), count_in_first_line(self.text))

    def test_marks_to_check_again_on_passed_claims_are_one_line_per_mark_with_the_numbers(self):
        wanted = {}
        for row in rows():
            if row["최종 판정"] != verdicts.PASS:
                continue
            for mark in row["표시"].split("; "):
                if "다시 확인할 항목" in mark:
                    wanted.setdefault(mark.split(":")[0].split(" (")[0].strip(), []).append(row["번호"])
        self.assertTrue(wanted)
        for kind, numbers in wanted.items():
            with self.subTest(kind=kind):
                lines = [line for line in numbered(self.text) if kind in line]
                self.assertEqual(len(lines), 1, "같은 표시는 한 줄로 묶는다")
                self.assertEqual(re.findall(r"C\d\d", lines[0]), list(dict.fromkeys(numbers)))

    def test_basis_that_skipped_research_and_review_is_one_item(self):
        lines = [line for line in numbered(self.text) if "연구·검토를 거치지 않은 근거" in line]
        self.assertEqual(len(lines), 1)
        details = self.text.split(report.DETAILS_TITLE)[1]
        for article in tax.read_basis()[tax.FROM_ARTICLE]:
            with self.subTest(article=article):
                self.assertIn(article, details)
        self.assertIn("소득세법 제104조 제1항 제12호 나목", details)

    def test_notes_say_the_counts_and_the_claims_in_the_rule_document(self):
        notes = self.text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        finals = [row["최종 판정"] for row in rows()]
        for final in (verdicts.PASS, verdicts.FAIL, verdicts.PAST):
            with self.subTest(final=final):
                self.assertIn(f"{final} {finals.count(final)}개", notes)
        for number in tax.read_basis()[tax.FROM_CLAIM]:
            self.assertIn(number, notes)

    def test_the_file_in_the_repository_is_what_the_script_writes(self):
        files = sorted(report.REPORTS.glob("*" + report.FILE_END))
        self.assertTrue(files)
        day = date.fromisoformat(files[-1].name[:10])
        self.assertEqual(files[-1].read_text(encoding="utf-8"), report.render(today=day))

    def test_never_tells_anyone_to_buy_or_sell_and_has_no_amount(self):
        for words in ["매수하", "매도하세요", "사세요", "파세요", "사는 것이 좋", "파는 것이 좋", "팔면", "팔아야", "사야", "추천"]:
            with self.subTest(words=words):
                self.assertNotIn(words, self.text)
        self.assertNotRegex(self.text, r"\d원|\d,\d{3}")

    def test_script_does_not_read_the_answers_the_user_set(self):
        for module in (report, pending_items):
            source = Path(module.__file__).read_text(encoding="utf-8")
            for word in ["expected", "requirements", "tests/"]:
                self.assertNotIn(word, source)


class PendingItemsTest(unittest.TestCase):
    """판단 스크립트가 낸 "주간 보고서 대기 항목"이 파일에 쌓인다. 가상 인물의 것만 저장소에 둔다."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.repo_file = Path(self.folder.name) / "repo.json"
        self.private_file = Path(self.folder.name) / "private" / "private.json"

    def run_script(self, seen):
        with redirect_stdout(io.StringIO()):
            o.main([json.dumps(seen, ensure_ascii=False)], pending_file=self.repo_file, private_file=self.private_file, today=DAY)

    def seen(self, **changes):
        made = {"사고팔라는 권유를 구하는가": "아니오", "소득의 종류": "양도", "자산의 종류": "해외 시장에 상장된 주식", "판단이 필요한 것": ["증여"], "매도의 결제일": [], "거래 파일의 사례": "", "인물": "오세린"}
        made.update(changes)
        return made

    def test_an_item_of_a_sample_person_is_kept_with_the_person_and_the_day(self):
        self.run_script(self.seen())
        kept = pending_items.read(self.repo_file)
        self.assertEqual(len(kept), 1)
        self.assertEqual((kept[0]["인물"], kept[0]["날짜"], kept[0]["대기 항목"]), ("오세린", "2026-12-10", "세무사 확인 필요: 증여"))
        self.assertFalse(self.private_file.exists())

    def test_the_same_item_is_not_kept_twice(self):
        self.run_script(self.seen())
        self.run_script(self.seen())
        self.assertEqual(len(pending_items.read(self.repo_file)), 1)

    def test_an_item_of_someone_who_is_not_a_sample_person_stays_out_of_the_repository(self):
        self.run_script(self.seen(**{"인물": "표본에 없는 사람"}))
        self.run_script(self.seen(**{"인물": ""}))
        self.assertEqual(pending_items.read(self.repo_file), [])
        self.assertEqual(len(pending_items.read(self.private_file)), 2)

    def test_nothing_is_kept_when_the_script_gives_no_item(self):
        self.run_script(self.seen(**{"판단이 필요한 것": [], "거래 파일의 사례": "A", "인물": "김하늘", "매도의 결제일": ["2026-09-15"]}))
        self.assertEqual(pending_items.read(self.repo_file), [])

    def test_everyone_in_the_repository_file_is_a_sample_person(self):
        people = set(sample_person.read_situation_people().values()) | {trade["person"] for trade in sample_person.read_trades()}
        kept = pending_items.read()
        self.assertTrue(kept)
        for one in kept:
            self.assertIn(one["인물"], people)

    def test_the_private_place_is_not_committed(self):
        self.assertEqual(pending_items.PRIVATE_FILE.parent.name, "private")
        self.assertIn("private/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
