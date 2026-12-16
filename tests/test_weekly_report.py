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

import home_acquisition_tax as home  # noqa: E402
import orchestrator as o  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import pending_items  # noqa: E402
import sample_person  # noqa: E402
import taxes  # noqa: E402
import verdicts  # noqa: E402
import weekly_report as report  # noqa: E402

DAY = date(2026, 12, 10)
REAL_STATE_FILE = report.WEEKLY_STATE_FILE  # 주간 실행이 쓰는 진짜 상태 파일. 저장소의 보고서와 견주는 테스트 하나만 읽는다
FIRST_LINE = r"^# 이번 주 내가 할 일 (\d+)건$"


def rows():
    """두 세금의 판정 파일의 줄 모두."""
    return report.read_verdicts()


def cross_checked():
    """취득세 규칙 문서의 「저장소 밖 교차 확인 (사용자가 정함)」 표에 있는 주장."""
    return list(home.read_outside())


def waiting_claims():
    """판정 대기나 확인 못 함인 주장 가운데 교차 확인의 한 건으로 묶이지 않는 것."""
    return [row["번호"] for row in rows() if row["최종 판정"] in (verdicts.WAITING, verdicts.UNKNOWN) and row["번호"] not in cross_checked()]


def late_claims():
    """계산 스크립트의 출력에서 테스트가 따로 모은 것: "취득일보다 뒤에 시행된 판으로 확인함" 표시가 붙은 주장."""
    found = []
    for answer in home.answer_cases().values():
        for one in answer["금액"].values():
            for mark in one["표시"]:
                number = re.match(rf"{re.escape(home.LATE_MARK)}: (C\d\d) ", mark)
                if number and number.group(1) not in found:
                    found.append(number.group(1))
    return found


def articles_still_unverified():
    """양도소득세 계산 스크립트가 '조문 확인, 연구·검토 전' 갈래로 쓰는 조문 가운데, 그 조문의 주장이 판정 대기로 세어지지 않은 것."""
    used = list(dict.fromkeys(key for needs in tax.NEEDS.values() for where, key in needs if where == tax.FROM_ARTICLE))
    overseas = [row for row in rows() if row["세금"] == taxes.OVERSEAS.name]
    left = []
    for name in used:
        numbers = [row["번호"] for row in overseas if name in row["근거 조문"]]
        if not any(number in waiting_claims() for number in numbers):
            left.append((name, numbers))
    return left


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


def wanted_marks(verdict_rows, with_late=True):
    """판정 파일에서 테스트가 따로 모은 것: 통과한 주장에 붙은 "다시 확인할 항목" 표시와 그 주장 번호.

    계산 스크립트가 붙인 "취득일보다 뒤에 시행된 판으로 확인함"도 한 줄로 든다 (사용자가 정함, 2026-12-12).
    """
    wanted = {}
    for row in verdict_rows:
        if row["최종 판정"] != verdicts.PASS:
            continue
        for mark in row["표시"].split("; "):
            if "다시 확인할 항목" in mark:
                numbers = wanted.setdefault(mark.split(":")[0].split(" (")[0].strip(), [])
                if row["번호"] not in numbers:
                    numbers.append(row["번호"])
    if with_late and late_claims():
        wanted[home.LATE_MARK] = late_claims()
    return wanted


def count_in_first_line(text):
    return int(re.match(FIRST_LINE, text.splitlines()[0]).group(1))


def numbered(text):
    """할 일 하나하나: 첫 화면 바로 아래 표(「할 일마다의 까닭」)의 줄을 "번호. 할 일 — 까닭"으로 읽는다."""
    if report.ITEMS_TITLE not in text:
        return []
    found = []
    for line in text.split(report.ITEMS_TITLE)[1].split("\n## ")[0].splitlines():
        cells = [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if len(cells) == 3 and cells[0].isdigit():
            found.append(f"{cells[0]}. {cells[1]}" + (f" — {cells[2]}" if cells[2] else ""))
    return found


def grouped(text):
    """첫 화면의 줄: [(갈래, 건수, 이름들의 글), …]. 갈래마다 한 줄이다 (사용자가 정함, 2026-12-12)."""
    found = []
    for line in first_screen(text).splitlines():
        match = re.match(r"- (\[[^\]]+\]) (\d+)건 — (.+)$", line)
        if match:
            found.append((match.group(1), int(match.group(2)), match.group(3)))
    return found


def a_week():
    """테스트가 지어낸 주간 실행의 상태: 조문은 모두 그대로이고, 지어낸 채널에 새 영상이 하나 있다.

    보고서의 테스트는 진짜 상태 파일이 아니라 이것을 읽는다. 그날의 주간 실행이 무엇을 적었든
    (인터넷이 안 돼 "조문 확인 못 함"이 가득 적혔든) 테스트의 결과가 달라지지 않게 한다 (2026-12-13).
    """
    in_rules = [*tax.read_basis()[tax.FROM_CLAIM], *tax.read_basis(home.RULES_FILE)[tax.FROM_CLAIM]]
    results = [{"번호": number, "갈래": "검증 통과", "결과": report.ARTICLE_SAME, "까닭": "", "원문 주소": ""} for number in in_rules]
    results += [{"번호": number, "갈래": report.CROSS, "결과": report.ARTICLE_SAME, "까닭": "", "원문 주소": ""} for number in cross_checked()]
    video = {"채널": "지어낸 채널", "영상": "fake0000001", "제목": "지어낸 제목", "링크": "https://www.youtube.com/watch?v=fake0000001", "올라온 시각": "2026-12-09T00:00:00+00:00", "처음 본 날": "2026-12-10"}
    channel = {"이름": "지어낸 채널", "첫 실행한 날": "2026-12-03", "본 영상": {video["영상"]: {key: video[key] for key in ("제목", "링크", "올라온 시각", "처음 본 날")}}}
    videos = {"확인한 날": DAY.isoformat(), "채널": {"UCfake000000000000000000": channel}, "새 영상": [video], "정한 영상": [], "첫 실행인 채널": [], "확인 못 한 채널": []}
    return {"설명": "테스트가 지어낸 상태", "실행한 날": DAY.isoformat(), "조문 대조": {"확인한 날": DAY.isoformat(), "결과": results}, "영상": videos}


def extra_row(number, final):
    return {**rows()[0], "번호": number, "최종 판정": final, "표시": "실행 기록: 깨끗함"}


class WeeklyReportTest(unittest.TestCase):
    def setUp(self):
        """보고서가 읽는 주간 실행의 상태를 지어낸 것(a_week)으로 바꿔 둔다. 진짜 상태 파일은 그날의 실행에 따라 달라진다."""
        from unittest import mock

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        state_file = Path(folder.name) / "weekly-run-state.json"
        state_file.write_text(json.dumps(a_week(), ensure_ascii=False), encoding="utf-8")
        patch = mock.patch.object(report, "WEEKLY_STATE_FILE", state_file)
        patch.start()
        self.addCleanup(patch.stop)
        self.text = report.render(today=DAY)
        self.screen = first_screen(self.text)

    def test_first_line_says_how_many_things_i_have_to_do(self):
        self.assertRegex(self.text.splitlines()[0], FIRST_LINE)

    def test_the_number_in_the_first_line_is_the_number_of_items_below(self):
        self.assertEqual(count_in_first_line(self.text), len(numbered(self.text)))
        self.assertEqual(count_in_first_line(self.text), len(report.to_do()))
        self.assertGreater(count_in_first_line(self.text), 0)

    def test_the_first_screen_has_one_line_for_each_kind_of_thing_to_do(self):
        """사용자가 정함 (2026-12-12): 첫 화면은 갈래마다 한 줄. 세는 법과 첫 줄의 n은 그대로다."""
        groups = grouped(self.text)
        kinds = [kind for kind, _, _ in groups]
        self.assertEqual(len(kinds), len(set(kinds)), "같은 갈래가 두 줄이다")
        items = report.to_do()
        self.assertEqual(kinds, list(dict.fromkeys(item["갈래"] for item in items)))
        self.assertEqual(sum(count for _, count, _ in groups), count_in_first_line(self.text))
        for kind, count, names in groups:
            mine = [item for item in items if item["갈래"] == kind]
            self.assertEqual(count, len(mine))
            self.assertEqual(names, ", ".join(item["이름"] for item in mine))
        by_kind = {kind: names for kind, _, names in groups}
        self.assertEqual(by_kind["[판정 대기]"], ", ".join(waiting_claims()))
        self.assertRegex(self.screen, r"\n- \[판정 대기\] 4건 — C16, C26, C43, C45\n")
        people = list(dict.fromkeys(one["인물"] for one in pending_items.read() if one["대기 항목"].startswith("세무사 확인 필요") and not one.get("끝난 날")))
        self.assertEqual(by_kind["[세무사 확인]"], ", ".join(people))
        for number in cross_checked():
            self.assertIn(number, by_kind["[교차 확인]"])

    def test_the_reason_of_each_thing_to_do_is_in_the_table_right_below_the_first_screen(self):
        after = self.text[len(self.screen) :].lstrip("\n")
        self.assertTrue(after.startswith(report.ITEMS_TITLE), after[:80])
        lines = numbered(self.text)
        self.assertEqual(len(lines), count_in_first_line(self.text))
        self.assertEqual([int(line.split(". ")[0]) for line in lines], list(range(1, len(lines) + 1)))
        self.assertEqual([line.split(". ", 1)[1] for line in lines], [item["한 줄"] for item in report.to_do()])
        for row in rows():
            if row["번호"] in waiting_claims():
                line = next(line for line in lines if re.search(rf"\b{row['번호']}\b", line))
                for mark in row["표시"].split("; "):
                    if not mark.startswith("실행 기록"):
                        self.assertIn(mark, line)
                        self.assertNotIn(mark, self.screen, "주장마다의 까닭은 첫 화면이 아니라 아래 표에 둔다")

    def test_first_screen_holds_only_the_things_to_do(self):
        lines = [line for line in self.screen.splitlines()[1:] if line.strip()]
        others = [line for line in lines if not re.match(r"- \[", line)]
        self.assertLessEqual(len(others), 2, others)  # 날짜 줄과 가상 인물이라는 줄까지
        self.assertIn(report.NOTES_TITLE, self.text)
        self.assertLess(self.text.index(report.NOTES_TITLE), self.text.index(report.DETAILS_TITLE))

    def test_the_second_line_names_both_taxes(self):
        second = [line for line in self.text.splitlines() if line.strip()][1]
        self.assertIn("2026-12-10 주간 보고서", second)
        self.assertIn(taxes.OVERSEAS.name, second)
        self.assertIn(taxes.HOME.name, second)

    def test_every_claim_waiting_for_a_verdict_is_in_the_report_exactly_once(self):
        waiting = [row["번호"] for row in rows() if row["최종 판정"] in (verdicts.WAITING, verdicts.UNKNOWN)]
        self.assertTrue(waiting, "판정 파일에 판정 대기가 하나도 없다. 이 테스트가 아무것도 보지 못한다")
        self.assertTrue({row["세금"] for row in rows() if row["번호"] in waiting} == {taxes.OVERSEAS.name, taxes.HOME.name})
        for number in waiting:
            with self.subTest(number=number):
                self.assertEqual(len([line for line in numbered(self.text) if re.search(rf"\b{number}\b", line)]), 1, "같은 주장을 두 건으로 세지 않는다")

    def test_the_four_cross_checked_claims_are_one_item(self):
        """사용자가 정함 (2026-12-12): "저장소 밖 교차 확인"에 기댄 주장은 한 건으로 묶는다. 사용자가 원문을 직접 볼 것."""
        four = cross_checked()
        self.assertEqual(four, ["C34", "C37", "C38", "C39"])
        lines = [line for line in numbered(self.text) if "[교차 확인]" in line]
        self.assertEqual(len(lines), 1)
        self.assertEqual(re.findall(r"C\d\d", lines[0]), four)
        self.assertIn("원문을 직접 본다", lines[0])
        for number in four:
            self.assertEqual(len([line for line in numbered(self.text) if number in line]), 1)
        self.assertEqual([line for line in numbered(self.text) if "[판정 대기]" in line and any(number in line for number in four)], [])
        details = self.text.split(report.DETAILS_TITLE)[1]
        for number, row in home.read_outside().items():
            self.assertIn(row["확인한 조문과 판"], details)

    def test_a_changed_sentence_of_a_cross_checked_claim_is_written_inside_the_one_item(self):
        """사용자가 정함 (2026-12-12): 교차 확인의 주장의 문장이 달라지면 따로 한 건으로 올리지 않고 그 한 건 안에 적는다."""

        def state(*numbers):
            kind = {"C38": report.CROSS, "C34": report.CROSS}
            return {"조문 대조": {"확인한 날": "2026-12-12", "결과": [{"번호": number, "갈래": kind.get(number, "검증 통과"), "결과": report.ARTICLE_CHANGED, "까닭": "인용한 문장이 그 페이지에 없다", "원문 주소": ""} for number in numbers]}}

        base = report.render(today=DAY, weekly={})
        only = report.render(today=DAY, weekly=state("C38"))
        self.assertEqual(count_in_first_line(only), count_in_first_line(base))
        self.assertEqual([line for line in numbered(only) if "[조문 달라짐]" in line], [])
        cross = next(line for line in numbered(only) if "[교차 확인]" in line)
        self.assertIn("조문 달라짐: C38", cross)
        self.assertIn("조문 달라짐: C38", next(names for kind, _, names in grouped(only) if kind == "[교차 확인]"))
        self.assertNotIn("조문 달라짐", next(line for line in numbered(base) if "[교차 확인]" in line))
        both = report.render(today=DAY, weekly=state("C01", "C38", "C34"))
        self.assertEqual(count_in_first_line(both), count_in_first_line(base) + 1)
        changed = [line for line in numbered(both) if "[조문 달라짐]" in line]
        self.assertEqual(len(changed), 1)
        self.assertIn("C01", changed[0])
        self.assertNotRegex(changed[0], r"C3[48]")
        self.assertIn("조문 달라짐: C34, C38", next(line for line in numbered(both) if "[교차 확인]" in line))
        for number in ("C34", "C38"):
            self.assertEqual(len([line for line in numbered(both) if "[다시 확인]" not in line and number in line]), 1)

    def test_a_cross_checked_claim_whose_page_did_not_come_is_written_inside_the_one_item(self):
        """사용자가 정함 (2026-12-13): 교차 확인의 주장은 조문 페이지를 받지 못한 경우에도 따로 올리지 않고 그 한 건 안에 적는다."""

        def state(*numbers):
            kind = {"C38": report.CROSS, "C34": report.CROSS, "C39": report.CROSS}
            return {"조문 대조": {"확인한 날": "2026-12-13", "결과": [{"번호": number, "갈래": kind.get(number, "검증 통과"), "결과": report.ARTICLE_NOT_CHECKED, "까닭": "페이지를 받지 못했다", "원문 주소": ""} for number in numbers]}}

        base = report.render(today=DAY, weekly={})
        only = report.render(today=DAY, weekly=state("C38"))
        self.assertEqual(count_in_first_line(only), count_in_first_line(base), "같은 주장을 두 건으로 세지 않는다")
        self.assertEqual([line for line in numbered(only) if "[조문 확인 못 함]" in line], [])
        self.assertIn("조문 확인 못 함: C38", next(line for line in numbered(only) if "[교차 확인]" in line))
        self.assertIn("조문 확인 못 함: C38", next(names for kind, _, names in grouped(only) if kind == "[교차 확인]"))
        self.assertIn("받지 못했다", only.split(report.DETAILS_TITLE)[1].split("### ")[[index for index, line in enumerate(numbered(only), start=1) if "[교차 확인]" in line][0]])
        self.assertEqual(len([line for line in numbered(only) if "[다시 확인]" not in line and "C38" in line]), 1)
        # 인터넷이 끊긴 날: 올라간 주장은 "[조문 확인 못 함]" 한 건, 교차 확인의 셋은 그 한 건 안에
        everything = report.render(today=DAY, weekly=state("C01", "C33", "C34", "C38", "C39"))
        self.assertEqual(count_in_first_line(everything), count_in_first_line(base) + 1)
        not_checked = [line for line in numbered(everything) if "[조문 확인 못 함]" in line]
        self.assertEqual(len(not_checked), 1)
        self.assertEqual(re.findall(r"C\d\d", not_checked[0]), ["C01", "C33"])
        self.assertIn("조문 확인 못 함: C34, C38, C39", next(line for line in numbered(everything) if "[교차 확인]" in line))
        for number in ("C34", "C38", "C39"):
            self.assertEqual(len([line for line in numbered(everything) if "[다시 확인]" not in line and number in line]), 1)

    def test_changed_and_not_checked_cross_claims_are_both_written_inside_the_one_item(self):
        weekly = {"조문 대조": {"확인한 날": "2026-12-13", "결과": [
            {"번호": "C34", "갈래": report.CROSS, "결과": report.ARTICLE_CHANGED, "까닭": "인용한 문장이 그 페이지에 없다", "원문 주소": ""},
            {"번호": "C38", "갈래": report.CROSS, "결과": report.ARTICLE_NOT_CHECKED, "까닭": "페이지를 받지 못했다", "원문 주소": ""},
        ]}}  # fmt: skip
        text = report.render(today=DAY, weekly=weekly)
        self.assertEqual(count_in_first_line(text), count_in_first_line(report.render(today=DAY, weekly={})))
        cross = next(line for line in numbered(text) if "[교차 확인]" in line)
        self.assertIn("조문 달라짐: C34", cross)
        self.assertIn("조문 확인 못 함: C38", cross)

    def test_a_cross_checked_claim_that_stops_waiting_is_still_in_the_one_item_only(self):
        changed = [{**row, "최종 판정": verdicts.PASS, "표시": "실행 기록: 깨끗함"} if row["번호"] == "C38" else row for row in rows()]
        more = report.render(verdict_rows=changed, today=DAY)
        self.assertEqual(count_in_first_line(more), count_in_first_line(self.text))
        self.assertEqual(len([line for line in numbered(more) if "C38" in line]), 1)

    def test_one_tax_accountant_item_per_person_however_many_reasons(self):
        """사용자가 정함 (2026-12-12): 세무사 확인은 인물마다 한 건이다."""
        people = list(dict.fromkeys(one["인물"] for one in pending_items.read() if one["대기 항목"].startswith("세무사 확인 필요") and not one.get("끝난 날")))
        self.assertEqual(people, ["오세린", "윤태경", "배소윤", "임재현"])
        lines = [line for line in numbered(self.text) if "[세무사 확인]" in line]
        self.assertEqual([line.split("] ")[1].split(" — ")[0] for line in lines], people)
        pending = pending_items.read() + [{"날짜": "2026-12-12", "인물": "배소윤", "사례": "", "대기 항목": "세무사 확인 필요: 명의", "행동": o.stub.HAND_OFF}]
        more = report.render(pending=pending, today=DAY)
        self.assertEqual(count_in_first_line(more), count_in_first_line(self.text))
        line = next(line for line in numbered(more) if "배소윤" in line)
        self.assertIn("생애 처음", line)
        self.assertIn("명의", line)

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
                self.assertEqual(len([line for line in numbered(more) if "주장 C99" in line]), 1)
                group = next(names for kind, _, names in grouped(more) if kind == f"[{final}]")
                self.assertIn("C99", group.split(", "))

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
        self.assertRegex(lines[0], rf"^\d+\. \[다시 확인\] 주장에 붙은 표시 {len(wanted)}가지 \(아래 표\)$")
        self.assertNotRegex(lines[0], r"C\d\d", "표시별 주장 번호는 첫 화면이 아니라 아래 표에 둔다")

    def test_the_table_of_marks_has_the_home_tax_marks_and_the_late_version_mark(self):
        """사용자가 정함 (2026-12-12): 취득세의 표시와 "취득일보다 뒤에 시행된 판으로 확인함"도 그 표에 넣는다."""
        table = marks_table(self.text)
        # C39의 표시는 2026-12-13에, C38의 표시는 2026-12-14에 풀렸다 (규칙 문서의 「2026-12-13에 더한 확인」). 지금은 이 표시가 붙은 주장이 없다.
        self.assertEqual(late_claims(), [])
        self.assertNotIn(home.LATE_MARK, table)
        self.assertNotIn(home.LATE_MARK, self.text)
        # 표시가 붙은 주장이 생기면 표의 한 줄로 든다 (지어낸 경우: C38, 사례 L).
        made_up = report.render(today=DAY, home_facts={**report.read_home(), report.LATE: {"C38": ["L"]}})
        self.assertEqual(marks_table(made_up)[home.LATE_MARK], ["C38"])
        self.assertEqual(count_in_first_line(made_up), count_in_first_line(self.text))
        home_passed = [row["번호"] for row in rows() if row["세금"] == taxes.HOME.name and row["최종 판정"] == verdicts.PASS and "다시 확인할 항목" in row["표시"]]
        self.assertTrue(home_passed)
        in_table = {number for numbers in table.values() for number in numbers}
        for number in home_passed:
            self.assertIn(number, in_table)

    def test_the_table_of_marks_sits_right_below_the_first_screen(self):
        self.assertLess(self.text.index(report.ITEMS_TITLE), self.text.index(report.MARKS_TITLE))
        between = self.text.split(report.ITEMS_TITLE)[1].split(report.MARKS_TITLE)[0]
        self.assertNotIn("\n## ", between, "두 표 사이에 다른 것이 없다")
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
        less = report.render(verdict_rows=plain, today=DAY, home_facts={**report.read_home(), "뒤에 시행된 판": {}})
        self.assertEqual(count_in_first_line(less), count_in_first_line(self.text) - 1)
        self.assertNotIn("[다시 확인]", less)
        self.assertNotIn(report.MARKS_TITLE, less)

    def test_the_things_to_do_match_the_verdict_files_the_rule_documents_and_the_pending_file_with_nothing_left_out_or_over(self):
        """할 일이 두 세금의 판정 파일, 규칙 문서의 갈래, 대기 항목과 빠짐없이 맞는다. 같은 주장을 두 건으로 세지 않는다."""
        waiting = waiting_claims()
        self.assertEqual(waiting, ["C16", "C26", "C43", "C45"])
        still_open = [one for one in pending_items.read() if not one.get("끝난 날")]
        handed = [one for one in still_open if one["대기 항목"].startswith("세무사 확인 필요")]
        people = list(dict.fromkeys(one["인물"] for one in handed))
        others = [one for one in still_open if not one["대기 항목"].startswith("세무사 확인 필요")]
        lines = numbered(self.text)
        self.assertEqual([re.search(r"주장 (C\d\d)", line).group(1) for line in lines if "[판정 대기]" in line or "[확인 못 함]" in line], waiting)
        self.assertEqual([re.findall(r"C\d\d", line) for line in lines if "[교차 확인]" in line], [cross_checked()])
        self.assertEqual([line.split("] ")[1].split(" — ")[0] for line in lines if "[세무사 확인]" in line], people)
        for one in handed:
            line = next(line for line in lines if "[세무사 확인]" in line and one["인물"] in line)
            self.assertIn(one["대기 항목"].split(": ", 1)[1], line)
        left = articles_still_unverified()
        basis_lines = [line for line in lines if "[근거 확인]" in line]
        self.assertEqual(len(basis_lines), 1 if left else 0)
        for name, _ in left:
            self.assertIn(name, basis_lines[0])
        self.assertEqual(len([line for line in lines if "[다시 확인]" in line]), 1 if wanted_marks(rows()) else 0)
        from_weekly_run = report.weekly_items(report.read_weekly_state())  # 주간 실행이 올린 것 (달라진 조문, 새 영상)
        self.assertEqual(len(lines), len(waiting) + 1 + len(people) + len(basis_lines) + 1 + len(from_weekly_run))
        for item in from_weekly_run:
            self.assertEqual(len([line for line in lines if line.endswith(item["한 줄"])]), 1)
        counted = [number for line in lines if "[다시 확인]" not in line for number in re.findall(r"C\d\d", line)]
        for number in waiting + cross_checked():
            self.assertEqual(counted.count(number), 1, f"{number}: 같은 주장을 두 건으로 세지 않는다")
        notes = self.text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        for one in others:  # 할 일로 세지 않는 대기 항목도 빠지지 않는다
            with self.subTest(person=one["인물"]):
                self.assertEqual(notes.count(f"- {one['인물']}: {one['대기 항목']}"), 1)
                self.assertNotIn(one["인물"], self.screen)
        self.assertEqual([one["인물"] for one in others], ["강지우", "문가은", "서준호", "권나래"])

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

    def test_answers_that_did_not_go_out_are_things_to_do_one_line_for_each_kind(self):
        """사용자가 정함 (2026-12-14): 횟수의 끝, 금액 검사에 걸림, 행동을 고르지 않음은 "[세무사 확인]"과 섞지 않는다.
        할 일로 센다. 갈래마다 한 줄이다. 사용자가 봐야 풀리는 일이기 때문이다. 0건인 갈래는 싣지 않는다."""
        import ask
        import choice_gate as gate

        self.assertEqual(pending_items.KINDS_APART, [gate.KIND_END, ask.KIND_HELD, pending_items.KIND_NOT_CHOSEN])
        more = [
            {"날짜": "2026-12-14", "인물": "박서연", "사례": "C", "대기 항목": ask.HELD_ITEM, "행동": o.stub.HAND_OFF, "갈래": ask.KIND_HELD},
            {"날짜": "2026-12-14", "인물": "한지호", "사례": "F", "대기 항목": ask.HELD_ITEM, "행동": o.stub.HAND_OFF, "갈래": ask.KIND_HELD},
            {"날짜": "2026-12-14", "인물": "이도현", "사례": "L", "대기 항목": ask.NOT_CHOSEN_ITEM, "행동": "", "갈래": pending_items.KIND_NOT_CHOSEN},
        ]
        text = report.render(pending=pending_items.read() + more, today=DAY)
        self.assertEqual(count_in_first_line(text), count_in_first_line(self.text) + 2, "갈래마다 한 줄이다. 0건인 갈래는 싣지 않는다")
        self.assertEqual(count_in_first_line(text), len(numbered(text)))
        handed = [line for line in numbered(text) if "[세무사 확인]" in line]
        self.assertEqual([line.split(". ", 1)[1] for line in handed], [line.split(". ", 1)[1] for line in numbered(self.text) if "[세무사 확인]" in line])
        held = [line for line in numbered(text) if f"[{ask.KIND_HELD}]" in line]
        self.assertEqual(len(held), 1)
        self.assertIn("박서연, 한지호", held[0])
        self.assertIn("2건", held[0])
        not_chosen = [line for line in numbered(text) if f"[{pending_items.KIND_NOT_CHOSEN}]" in line]
        self.assertEqual(len(not_chosen), 1)
        self.assertIn("이도현", not_chosen[0])
        self.assertNotIn(f"[{gate.KIND_END}]", text)
        screen = first_screen(text)
        self.assertIn(f"- [{ask.KIND_HELD}] 1건 — ", screen)
        self.assertIn(f"- [{pending_items.KIND_NOT_CHOSEN}] 1건 — ", screen)
        notes = text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        self.assertNotIn(ask.NOT_CHOSEN_ITEM, notes)
        self.assertNotIn(ask.HELD_ITEM, notes)
        for one in more:
            self.assertIn(f"대기 항목: {one['대기 항목']}", text.split(report.DETAILS_TITLE)[1])

    def test_an_item_of_such_a_kind_that_is_done_is_not_a_thing_to_do(self):
        import choice_gate as gate

        more = [{"날짜": "2026-12-14", "인물": "김하늘", "사례": "A", "대기 항목": gate.END_ITEM, "행동": o.stub.HAND_OFF, "갈래": gate.KIND_END, "끝난 날": "2026-12-14"}]
        text = report.render(pending=pending_items.read() + more, today=DAY)
        self.assertEqual(count_in_first_line(text), count_in_first_line(self.text))
        self.assertNotIn(f"[{gate.KIND_END}]", text)

    def test_without_such_items_the_report_says_nothing_about_them(self):
        for kind in pending_items.KINDS_APART:
            self.assertNotIn(f"[{kind}]", self.text)

    def test_basis_that_skipped_research_and_review_follows_the_verdicts_of_today(self):
        """사용자가 정함 (2026-12-12): 낡은 "[근거 확인]"은 지금 판정에 맞춘다. 판정 대기로 센 주장은 "[근거 확인]"에서 뺀다."""
        lines = [line for line in numbered(self.text) if "[근거 확인]" in line]
        left = articles_still_unverified()
        self.assertEqual(left, [("국고금 관리법 제47조 제1항", ["C30"])])
        self.assertEqual(len(lines), 1)
        self.assertIn("조문 하나", lines[0])
        self.assertIn("국고금 관리법 제47조 제1항", lines[0])
        for words in ["조문 다섯", "조문 넷", "국세 20% 조문", "제178조의5"]:
            self.assertNotIn(words, lines[0])
        self.assertNotIn("C26", lines[0])
        details = self.text.split(report.DETAILS_TITLE)[1].split("### ")
        mine = next(part for part in details if part.startswith(lines[0]))
        for words in ["C30", "통과", "C26", "판정 대기", "소득세법 시행령 제178조의5 제1항"]:
            self.assertIn(words, mine)

    def test_the_basis_item_goes_away_when_every_article_in_use_has_a_claim_counted_as_waiting(self):
        changed = [{**row, "최종 판정": verdicts.WAITING} if row["번호"] == "C30" else row for row in rows()]
        more = report.render(verdict_rows=changed, today=DAY)
        self.assertEqual([line for line in numbered(more) if "[근거 확인]" in line], [])
        self.assertEqual(len([line for line in numbered(more) if re.search(r"\bC30\b", line)]), 1)

    def test_notes_say_the_counts_and_the_claims_in_the_rule_documents_of_both_taxes(self):
        notes = self.text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        for one, basis in [(taxes.OVERSEAS, tax.read_basis()), (taxes.HOME, tax.read_basis(home.RULES_FILE))]:
            finals = [row["최종 판정"] for row in rows() if row["세금"] == one.name]
            line = next(line for line in notes.splitlines() if line.startswith(f"- {one.name}: 주장 {len(finals)}개의 최종 판정"))
            for final in (verdicts.PASS, verdicts.FAIL, verdicts.PAST, verdicts.WAITING):
                with self.subTest(tax=one.key, final=final):
                    self.assertIn(f"{final} {finals.count(final)}개", line)
            line = next(line for line in notes.splitlines() if line.startswith(f"- {one.name}: 규칙 문서에 올라간 주장 {len(basis[tax.FROM_CLAIM])}개"))
            for number in basis[tax.FROM_CLAIM]:
                self.assertIn(number, line)
        self.assertIn("저장소 밖 교차 확인", notes)

    def test_the_file_in_the_repository_is_what_the_script_writes(self):
        files = sorted(report.REPORTS.glob("*" + report.FILE_END))
        self.assertTrue(files)
        day = date.fromisoformat(files[-1].name[:10])
        self.assertEqual(files[-1].read_text(encoding="utf-8"), report.render(today=day, weekly=report.read_weekly_state(REAL_STATE_FILE)))

    def test_the_guide_in_the_reports_folder_is_not_taken_for_a_weekly_report(self):
        """가장 새 주간 보고서는 이름의 끝으로 찾는다. 같은 폴더의 길잡이(README.md)가 거기 걸리면 안 된다."""
        guide = report.REPORTS / "README.md"
        self.assertTrue(guide.is_file())
        found = list(report.REPORTS.glob("*" + report.FILE_END))
        self.assertNotIn(guide, found)
        for path in found:
            with self.subTest(path=path.name):
                self.assertRegex(path.name, r"^\d{4}-\d{2}-\d{2}-weekly-report\.md$")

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


class DoesNotLeanOnTheRunOfTheDayTest(unittest.TestCase):
    """주간 실행이 그날 상태 파일에 무엇을 적었든 주간 보고서의 테스트가 통과해야 한다 (사용자가 정함, 2026-12-13).

    인터넷이 안 되는 날에 주간 실행을 돌리면 상태 파일에 "조문 확인 못 함"이 가득 적힌다.
    그런 상태 파일을 지어낸 자리에 만들어 놓고 위의 테스트를 그대로 다시 돌려 본다. 진짜 상태 파일은 쓰지 않는다.
    """

    def run_the_tests_with(self, state_file):
        from unittest import mock

        suite = unittest.defaultTestLoader.loadTestsFromTestCase(WeeklyReportTest)
        result = unittest.TestResult()
        with mock.patch.object(report, "WEEKLY_STATE_FILE", state_file):
            suite.run(result)
        return [str(test).split(" ")[0] for test, _ in result.failures + result.errors]

    def offline_state(self, folder):
        """인터넷이 안 되는 날의 주간 실행이 쓰는 상태 파일. 진짜 실행과 같은 코드로 지어낸 자리에 쓴다."""
        import weekly

        def no_internet(_):
            raise OSError("인터넷이 안 된다 (테스트가 지어낸 오류)")

        state_file = Path(folder) / "weekly-run-state.json"
        with redirect_stdout(io.StringIO()):
            weekly.run(date(2026, 12, 13), page_fetch=no_internet, feed_fetch=no_internet, state_file=state_file, reports=folder)
        return state_file

    def test_the_tests_pass_after_a_weekly_run_without_internet(self):
        with tempfile.TemporaryDirectory() as folder:
            state_file = self.offline_state(folder)
            results = json.loads(state_file.read_text(encoding="utf-8"))["조문 대조"]["결과"]
            self.assertTrue(any(one["결과"] == report.ARTICLE_NOT_CHECKED and one["갈래"] == report.CROSS for one in results))
            self.assertEqual(self.run_the_tests_with(state_file), [])

    def test_the_tests_pass_when_the_weekly_run_has_never_run(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.run_the_tests_with(Path(folder) / "no-such-file.json"), [])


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
        self.run_script(self.seen(**{"인물": "표본에 없는 사람", "세금의 종류": "해외주식 양도소득세"}))  # 세금을 말하지 않으면 되묻고 대기 항목이 없다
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
        people = set(sample_person.read_situation_people().values()) | {trade["person"] for trade in sample_person.read_trades()} | set(sample_person.read_home_people().values())
        kept = pending_items.read()
        self.assertTrue(kept)
        for one in kept:
            self.assertIn(one["인물"], people)

    def test_the_private_place_is_not_committed(self):
        self.assertEqual(pending_items.PRIVATE_FILE.parent.name, "private")
        self.assertIn("private/", (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())


if __name__ == "__main__":
    unittest.main()
