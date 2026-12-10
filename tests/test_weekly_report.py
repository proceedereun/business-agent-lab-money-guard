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
    """첫 화면: 첫 줄부터 첫 번째 작은 제목(표시의 표나 알아 둘 것) 앞까지."""
    return text.split("\n## ")[0]


def marks_table(text):
    """첫 화면 바로 아래의 표: {표시의 이름: [주장 번호, …]}. 표가 없으면 빈 것."""
    if report.MARKS_TITLE not in text:
        return {}
    part = text.split(report.MARKS_TITLE)[1].split("\n## ")[0]
    found = {}
    for line in part.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 2 and re.search(r"C\d\d", cells[1]):
            assert cells[0] not in found, "같은 표시가 표에 두 줄이다"
            found[cells[0]] = cells[1].split(", ")
    return found


def wanted_marks(verdict_rows):
    """판정 파일에서 테스트가 따로 모은 것: 통과한 주장에 붙은 "다시 확인할 항목" 표시와 그 주장 번호."""
    wanted = {}
    for row in verdict_rows:
        if row["최종 판정"] != verdicts.PASS:
            continue
        for mark in row["표시"].split("; "):
            if "다시 확인할 항목" in mark:
                numbers = wanted.setdefault(mark.split(":")[0].split(" (")[0].strip(), [])
                if row["번호"] not in numbers:
                    numbers.append(row["번호"])
    return wanted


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

    def test_marks_to_check_again_are_one_item_however_many_marks_there_are(self):
        wanted = wanted_marks(rows())
        self.assertGreater(len(wanted), 1, "판정 파일에 표시가 둘 이상 있어야 이 테스트가 뜻이 있다")
        lines = [line for line in numbered(self.text) if "[다시 확인]" in line]
        self.assertEqual(len(lines), 1, "표시가 몇 가지든 한 건이다")
        self.assertRegex(lines[0], rf"^\d+\. \[다시 확인\] 통과한 주장에 붙은 표시 {len(wanted)}가지 \(아래 표\)$")
        self.assertNotRegex(self.screen, r"C\d\d.*C\d\d", "표시별 주장 번호는 첫 화면이 아니라 아래 표에 둔다")

    def test_the_table_of_marks_sits_right_below_the_first_screen(self):
        after = self.text[len(self.screen) :].lstrip("\n")
        self.assertTrue(after.startswith(report.MARKS_TITLE), after[:80])
        self.assertLess(self.text.index(report.MARKS_TITLE), self.text.index(report.NOTES_TITLE))

    def test_no_mark_and_no_claim_number_is_missing_from_the_table(self):
        wanted = wanted_marks(rows())
        self.assertTrue(wanted)
        self.assertEqual(marks_table(self.text), wanted)

    def test_one_more_kind_of_mark_does_not_change_the_number_of_things_to_do(self):
        new = {**rows()[0], "번호": "C99", "최종 판정": verdicts.PASS, "표시": "실행 기록: 깨끗함; 다시 확인할 항목: 지어낸 표시 (테스트가 적음)"}
        kind = next(iter(wanted_marks([new])))
        more = report.render(verdict_rows=rows() + [new], today=DAY)
        self.assertEqual(count_in_first_line(more), count_in_first_line(self.text))
        self.assertIn(f"표시 {len(wanted_marks(rows())) + 1}가지", first_screen(more))
        self.assertEqual(marks_table(more)[kind], ["C99"])

    def test_without_any_mark_there_is_no_item_and_no_table(self):
        plain = [{**row, "표시": "실행 기록: 깨끗함"} for row in rows()]
        less = report.render(verdict_rows=plain, today=DAY)
        self.assertEqual(count_in_first_line(less), count_in_first_line(self.text) - 1)
        self.assertNotIn("[다시 확인]", less)
        self.assertNotIn(report.MARKS_TITLE, less)

    def test_the_things_to_do_match_the_verdict_file_and_the_pending_file_with_nothing_left_out_or_over(self):
        waiting = [row["번호"] for row in rows() if row["최종 판정"] in (verdicts.WAITING, verdicts.UNKNOWN)]
        still_open = [one for one in pending_items.read() if not one.get("끝난 날")]
        handed = [one for one in still_open if one["대기 항목"].startswith("세무사 확인 필요")]
        others = [one for one in still_open if not one["대기 항목"].startswith("세무사 확인 필요")]
        lines = numbered(self.text)
        self.assertEqual([re.search(r"주장 (C\d\d)", line).group(1) for line in lines if "[판정 대기]" in line or "[확인 못 함]" in line], waiting)
        self.assertEqual([line.split("] ")[1].split(" — ")[0] for line in lines if "[세무사 확인]" in line], [one["인물"] for one in handed])
        for one, line in zip(handed, [line for line in lines if "[세무사 확인]" in line]):
            self.assertIn(one["대기 항목"].split(": ", 1)[1], line)
        self.assertEqual(len([line for line in lines if "[근거 확인]" in line]), 1 if tax.read_basis()[tax.FROM_ARTICLE] else 0)
        self.assertEqual(len([line for line in lines if "[다시 확인]" in line]), 1 if wanted_marks(rows()) else 0)
        from_weekly_run = report.weekly_items(report.read_weekly_state())  # 주간 실행이 올린 것 (달라진 조문, 새 영상)
        self.assertEqual(len(lines), len(waiting) + len(handed) + 2 + len(from_weekly_run))
        for item in from_weekly_run:
            self.assertEqual(len([line for line in lines if line.endswith(item["한 줄"])]), 1)
        notes = self.text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        for one in others:  # 할 일로 세지 않는 대기 항목도 빠지지 않는다
            with self.subTest(person=one["인물"]):
                self.assertEqual(notes.count(f"- {one['인물']}: {one['대기 항목']}"), 1)
                self.assertNotIn(one["인물"], self.screen)

    def test_an_item_marked_done_leaves_the_things_to_do_and_stays_as_one_line_in_the_notes(self):
        pending = [dict(one) for one in pending_items.read()]
        done = next(one for one in pending if one["인물"] == "오세린")
        done["끝난 날"] = "2026-12-12"
        less = report.render(pending=pending, today=DAY)
        self.assertEqual(count_in_first_line(less), count_in_first_line(self.text) - 1)
        self.assertNotIn("오세린", first_screen(less))
        self.assertIn("윤태경", first_screen(less))
        notes = less.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        lines = [line for line in notes.splitlines() if "오세린" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("끝남", lines[0])
        self.assertIn("2026-12-12", lines[0])
        self.assertNotIn("오세린", less.split(report.DETAILS_TITLE)[1])

    def test_done_items_of_every_kind_share_one_line_in_the_notes(self):
        pending = [{**one, "끝난 날": "2026-12-12"} for one in pending_items.read()]
        less = report.render(pending=pending, today=DAY)
        notes = less.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        lines = [line for line in notes.splitlines() if "끝남" in line]
        self.assertEqual(len(lines), 1, "끝난 항목은 한 줄로 남긴다")
        for one in pending:
            self.assertIn(one["인물"], lines[0])
        self.assertNotIn("총괄이 금액 없이 답한 것", notes)
        self.assertNotIn("[세무사 확인]", less)

    def test_basis_that_skipped_research_and_review_is_one_item(self):
        lines = [line for line in numbered(self.text) if "연구·검토를 거치지 않은 근거" in line]
        self.assertEqual(len(lines), 1)
        self.assertEqual(len(tax.read_basis()[tax.FROM_ARTICLE]), 5)
        self.assertIn("조문 다섯", lines[0])
        self.assertNotIn("조문 넷", self.text)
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
    """판단 스크립트가 낸 "주간 보고서 대기 항목"은 쌓으라는 옵션을 줄 때만 파일에 쌓인다. 가상 인물의 것만 저장소에 둔다."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.repo_file = Path(self.folder.name) / "repo.json"
        self.private_file = Path(self.folder.name) / "private" / "private.json"

    def run_script(self, seen, keep=True, option_first=True):
        arguments = [json.dumps(seen, ensure_ascii=False)]
        if keep:
            arguments.insert(0 if option_first else 1, o.KEEP_OPTION)
        out = io.StringIO()
        with redirect_stdout(out):
            o.main(arguments, pending_file=self.repo_file, private_file=self.private_file, today=DAY, environ={})
        return out.getvalue()

    def test_just_running_the_script_keeps_nothing(self):
        said = self.run_script(self.seen(), keep=False)
        self.run_script(self.seen(**{"인물": "표본에 없는 사람"}), keep=False)
        self.assertFalse(self.repo_file.exists())
        self.assertFalse(self.private_file.exists())
        self.assertIn("주간 보고서 대기 항목: 세무사 확인 필요: 증여", said)  # 답에 붙일 줄은 그대로 낸다

    def test_the_command_in_the_definition_of_the_orchestrator_keeps_nothing(self):
        text = (ROOT / ".claude" / "agents" / "orchestrator.md").read_text(encoding="utf-8")
        commands = re.findall(r"^python3 scripts/orchestrator\.py (.+)$", text, flags=re.MULTILINE)
        self.assertEqual(len(commands), 1)
        self.assertNotIn(o.KEEP_OPTION, text)
        self.assertTrue(commands[0].startswith("'{") and commands[0].endswith("}'"), "정의 파일의 명령은 관찰 하나만 넘긴다")

    def test_the_answer_is_the_same_with_and_without_the_option(self):
        self.assertEqual(self.run_script(self.seen(), keep=False), self.run_script(self.seen()))

    def test_the_option_may_come_before_or_after_the_observations(self):
        self.run_script(self.seen(), option_first=False)
        self.assertEqual(len(pending_items.read(self.repo_file)), 1)

    def test_the_same_item_of_the_same_person_is_kept_once_even_on_another_day_or_with_another_case(self):
        self.run_script(self.seen())
        with redirect_stdout(io.StringIO()):
            o.main([o.KEEP_OPTION, json.dumps(self.seen(**{"소득의 종류": "모름"}), ensure_ascii=False)], pending_file=self.repo_file, private_file=self.private_file, today=date(2026, 12, 17), environ={})
        kept = pending_items.read(self.repo_file)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["날짜"], "2026-12-10")  # 처음 적힌 날을 남긴다

    def test_an_option_the_script_does_not_know_stops_it(self):
        with self.assertRaises(SystemExit):
            o.main(["--모르는-옵션", json.dumps(self.seen(), ensure_ascii=False)], pending_file=self.repo_file, private_file=self.private_file, today=DAY, environ={})
        self.assertFalse(self.repo_file.exists())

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

    def fill(self):
        self.run_script(self.seen())
        self.run_script(self.seen(**{"인물": "윤태경", "판단이 필요한 것": ["주식 보상"]}))
        self.run_script(self.seen(**{"판단이 필요한 것": ["명의"]}))

    def done(self, *arguments):
        out = io.StringIO()
        with redirect_stdout(out):
            pending_items.main(["done", *arguments], path=self.repo_file, today=date(2026, 12, 12))
        return out.getvalue()

    def test_marking_an_item_done_writes_the_day_and_deletes_nothing(self):
        self.fill()
        said = self.done("윤태경")
        kept = pending_items.read(self.repo_file)
        self.assertEqual(len(kept), 3)
        self.assertEqual([one.get("끝난 날") for one in kept], [None, "2026-12-12", None])
        self.assertIn("윤태경", said)
        self.assertEqual(kept[1]["날짜"], "2026-12-10")  # 처음 적힌 날은 그대로다

    def test_the_day_can_be_given(self):
        self.fill()
        self.done("윤태경", "2026-12-11")
        self.assertEqual(pending_items.read(self.repo_file)[1]["끝난 날"], "2026-12-11")

    def test_a_person_with_two_open_items_needs_words_of_the_item(self):
        self.fill()
        with self.assertRaises(SystemExit):
            self.done("오세린")
        self.assertFalse(any(one.get("끝난 날") for one in pending_items.read(self.repo_file)))
        self.done("오세린", "명의")
        kept = pending_items.read(self.repo_file)
        self.assertEqual([one["대기 항목"] for one in kept if one.get("끝난 날")], ["세무사 확인 필요: 명의"])

    def test_nothing_changes_when_no_open_item_matches(self):
        self.fill()
        before = self.repo_file.read_text(encoding="utf-8")
        for arguments in (["표본에 없는 사람"], ["오세린", "없는 글"], []):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                self.done(*arguments)
        self.done("윤태경")
        with self.assertRaises(SystemExit):  # 이미 끝난 것을 또 끝낼 수 없다
            self.done("윤태경", "2026-12-20")
        self.assertEqual(pending_items.read(self.repo_file)[1]["끝난 날"], "2026-12-12")
        self.assertNotEqual(before, self.repo_file.read_text(encoding="utf-8"))

    def test_an_item_marked_done_is_not_kept_again(self):
        self.fill()
        self.done("윤태경")
        self.run_script(self.seen(**{"인물": "윤태경", "판단이 필요한 것": ["주식 보상"]}))
        kept = pending_items.read(self.repo_file)
        self.assertEqual(len(kept), 3)
        self.assertEqual(kept[1]["끝난 날"], "2026-12-12")

    def test_listing_shows_which_items_are_open_and_which_are_done(self):
        self.fill()
        self.done("윤태경")
        out = io.StringIO()
        with redirect_stdout(out):
            pending_items.main([], path=self.repo_file)
        lines = out.getvalue().splitlines()
        self.assertEqual(len([line for line in lines if "끝남" in line]), 1)
        self.assertEqual(len([line for line in lines if "남아 있음" in line]), 2)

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
