"""주간 실행(scripts/weekly.sh)을 확인한다. 인터넷 없이 돈다: 저장해 둔 가짜 RSS와 가짜 조문 페이지를 쓴다.

주간 실행은 셋을 차례로 한다. 모델을 부르지 않는다.
  가. 조문 대조: 규칙 문서에 올라간 주장의 법제처 주소를 다시 받아, 인용한 문장이 그대로 있는지 본다.
  나. 새 영상 확인: 두 채널의 RSS에서 지난 실행 뒤에 올라온 영상의 제목, 링크, 올라온 시각만 가져온다.
  다. 주간 보고서를 그날 날짜로 새로 쓴다.
"""

import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import citations  # noqa: E402
import home_acquisition_tax as home  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
import taxes  # noqa: E402
import verdicts  # noqa: E402
import weekly  # noqa: E402
import weekly_report as report  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PAGE = (FIXTURES / "law-page.html").read_text(encoding="utf-8")
CHANGED = (FIXTURES / "law-page-changed.html").read_text(encoding="utf-8")
FEED_FIRST = (FIXTURES / "feed-first.xml").read_text(encoding="utf-8")
FEED_LATER = (FIXTURES / "feed-later.xml").read_text(encoding="utf-8")
FIRST_DAY, NEXT_DAY = date(2026, 12, 10), date(2026, 12, 17)
URL_ONE, URL_TWO = "https://www.law.go.kr/fake/one", "https://www.law.go.kr/fake/two"
QUOTE_ONE = "이 문장은 테스트를 위해 지어낸 것이며 실제 법령의 글이 아니다라는 것을 밝혀 둔다."
QUOTE_TWO = "둘째 문장도 테스트를 위해 지어낸 것이고 백분의 이십이라는 말이 들어 있다."
ROWS = [
    {"번호": "C01", "원문 주소": URL_ONE, "인용한 문장": QUOTE_ONE, "최종 판정": "통과", "표시": ""},
    {"번호": "C02", "원문 주소": URL_TWO, "인용한 문장": QUOTE_TWO, "최종 판정": "통과", "표시": ""},
    {"번호": "C03", "원문 주소": URL_TWO, "인용한 문장": "규칙 문서에 올라가지 않은 주장의 문장은 받아 보지 않는다는 것을 본다.", "최종 판정": "통과", "표시": ""},
]
IN_RULES = ["C01", "C02"]
# 교차 확인의 주장 둘. C81은 판정 파일의 표시로 보아 처음부터 글자 대조가 되지 않던 주장이다
OUTSIDE_ROWS = [
    {"번호": "C80", "원문 주소": URL_ONE, "인용한 문장": QUOTE_ONE, "최종 판정": "판정 대기", "표시": "실행 기록: 깨끗함; 연구와 검토의 판정이 다름"},
    {"번호": "C81", "원문 주소": URL_TWO, "인용한 문장": QUOTE_TWO, "최종 판정": "판정 대기", "표시": "실행 기록: 깨끗함; 연구 인용 확인 못 함: 인용한 문장이 그 페이지에 없다; 연구와 검토의 판정이 다름"},
]
OUTSIDE = ["C80", "C81"]
CHANNELS = {"UCfake000000000000000000": "지어낸 채널"}


def pages(page=PAGE, broken=()):
    def fetch(url):
        if url in broken:
            raise OSError("인터넷이 안 된다")
        return url, page

    return fetch


def feeds(text=FEED_FIRST, fail=False):
    def fetch(channel_id):
        if fail:
            raise OSError("인터넷이 안 된다")
        return text

    return fetch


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


class ArticleCheckTest(unittest.TestCase):
    def check(self, **options):
        return weekly.check_articles(ROWS, IN_RULES, FIRST_DAY, fetch=pages(**options))

    def test_only_claims_in_the_rule_document_are_checked(self):
        self.assertEqual([one["번호"] for one in self.check()], IN_RULES)

    def test_a_sentence_still_on_the_page_is_unchanged(self):
        self.assertEqual([one["결과"] for one in self.check()], [weekly.SAME, weekly.SAME])

    def test_a_sentence_gone_from_the_page_is_changed(self):
        found = self.check(page=CHANGED)
        self.assertEqual([one["결과"] for one in found], [weekly.SAME, weekly.CHANGED])

    def test_a_page_that_does_not_open_is_not_checked_and_the_run_goes_on(self):
        found = self.check(broken=(URL_ONE,))
        self.assertEqual([one["결과"] for one in found], [weekly.NOT_CHECKED, weekly.SAME])
        self.assertTrue(found[0]["까닭"])

    FRAME = '<html><body><input name="lsiSeq" value="123456"><input name="efYd" value="20260101"><p>겉 틀에는 조문의 글이 없다.</p></body></html>'

    def framed(self, body=None):
        """겉 틀만 주는 주소. 조문의 글은 본문의 주소에 있다. body 가 None 이면 본문의 주소가 열리지 않는다."""
        called = []

        def fetch(url):
            called.append(url)
            if "lsInfoR.do" not in url:
                return url, self.FRAME
            if body is None:
                raise OSError("본문을 받는 중에 끊겼다")
            return url, body

        return fetch, called

    def test_a_page_whose_body_does_not_come_is_not_checked_rather_than_changed(self):
        """사용자가 정함 (2026-12-12): 페이지를 받지 못했으면 "[조문 확인 못 함]", 받았는데 문장이 없으면 "[조문 달라짐]"."""
        fetch, called = self.framed(body=None)
        found = weekly.check_articles(ROWS, ["C01"], FIRST_DAY, fetch=fetch)
        self.assertEqual(len(called), 2, "겉 틀과 본문을 한 번씩 받으려 했다")
        self.assertEqual(found[0]["결과"], weekly.NOT_CHECKED)
        self.assertIn("받지 못했다", found[0]["까닭"])
        self.assertIn("OSError", found[0]["까닭"])

    def test_a_body_that_comes_without_the_sentence_is_changed(self):
        fetch, _ = self.framed(body=CHANGED)
        found = weekly.check_articles(ROWS, ["C02"], FIRST_DAY, fetch=fetch)
        self.assertEqual(found[0]["결과"], weekly.CHANGED)
        fetch, _ = self.framed(body=PAGE)
        self.assertEqual(weekly.check_articles(ROWS, ["C02"], FIRST_DAY, fetch=fetch)[0]["결과"], weekly.SAME)

    def test_the_citation_check_used_for_verdicts_still_answers_as_before(self):
        """가르는 것은 주간 실행의 대조뿐이다. 판정에 쓰는 인용 확인은 같은 경우에 지금까지와 같은 결과와 까닭을 낸다."""
        fetch, _ = self.framed(body=None)
        outcome = citations.check(URL_ONE, QUOTE_ONE, FIRST_DAY.isoformat(), fetch=fetch)
        self.assertEqual((outcome["결과"], outcome["까닭"]), (verdicts.UNKNOWN, "인용한 문장이 그 페이지에 없다"))
        outcome = citations.check(URL_ONE, QUOTE_ONE, FIRST_DAY.isoformat(), fetch=pages(broken=(URL_ONE,)))
        self.assertEqual((outcome["결과"], outcome["까닭"]), (verdicts.UNKNOWN, "주소가 열리지 않는다 (OSError)"))
        self.assertEqual(citations.check(URL_ONE, QUOTE_ONE, FIRST_DAY.isoformat(), fetch=pages())["결과"], verdicts.CITED)

    def test_a_claim_missing_from_the_verdict_file_is_not_checked(self):
        found = weekly.check_articles(ROWS, ["C01", "C77"], FIRST_DAY, fetch=pages())
        self.assertEqual([(one["번호"], one["결과"]) for one in found], [("C01", weekly.SAME), ("C77", weekly.NOT_CHECKED)])

    def test_the_real_list_is_the_claims_in_the_two_rule_documents_and_the_cross_checked_four(self):
        """사용자가 정함 (2026-12-12): 취득세 규칙 문서에 올라간 주장과 교차 확인 넷도 본다."""
        overseas, home_tax = list(tax.read_basis()[tax.FROM_CLAIM]), list(tax.read_basis(home.RULES_FILE)[tax.FROM_CLAIM])
        self.assertTrue(overseas and home_tax)
        self.assertEqual(weekly.claims_in_rules(), overseas + home_tax)
        self.assertEqual(weekly.cross_checked(), ["C34", "C37", "C38", "C39"])
        rows = {row["번호"]: row for row in report.read_verdicts()}
        for number in weekly.claims_in_rules() + weekly.cross_checked():
            self.assertIn(number, rows)

    def test_which_cross_checked_claim_cannot_be_compared_is_told_by_the_verdict_file(self):
        called = []

        def fetch(url):
            called.append(url)
            return url, PAGE

        found = weekly.check_articles(report.read_verdicts(), [], FIRST_DAY, fetch=fetch, outside=weekly.cross_checked())
        cannot = [one["번호"] for one in found if one["결과"] == weekly.NO_TEXT]
        rows = {row["번호"]: row for row in report.read_verdicts()}
        self.assertEqual(cannot, [number for number in weekly.cross_checked() if "연구 인용 확인 못 함" in rows[number]["표시"]])
        self.assertEqual(cannot, ["C37"])
        self.assertNotIn(rows["C37"]["원문 주소"], called)  # 받아 보지 않는다

    def test_a_cross_checked_claim_that_never_matched_is_written_down_and_not_fetched(self):
        called = []

        def fetch(url):
            called.append(url)
            return url, CHANGED

        found = weekly.check_articles(ROWS + OUTSIDE_ROWS, IN_RULES, FIRST_DAY, fetch=fetch, outside=OUTSIDE)
        self.assertEqual([(one["번호"], one["갈래"], one["결과"]) for one in found][2:], [("C80", weekly.CROSS, weekly.SAME), ("C81", weekly.CROSS, weekly.NO_TEXT)])
        self.assertEqual(called.count(URL_TWO), 1)  # C02 한 번뿐이다. C81은 받지 않았다
        self.assertTrue(found[3]["까닭"])

    def test_the_same_mark_on_a_claim_in_the_rule_document_does_not_skip_the_check(self):
        rows = [{**ROWS[0], "표시": "연구 인용 확인 못 함: 지어낸 글"}, ROWS[1]]
        found = weekly.check_articles(rows, IN_RULES, FIRST_DAY, fetch=pages())
        self.assertEqual([one["결과"] for one in found], [weekly.SAME, weekly.SAME])


class FeedTest(unittest.TestCase):
    def test_only_title_link_and_time_are_taken(self):
        videos = weekly.read_feed(FEED_FIRST)
        self.assertEqual(len(videos), 3)
        self.assertEqual(videos[0], {"영상": "fakeold0003", "제목": "지어낸 영상 셋", "링크": "https://www.youtube.com/watch?v=fakeold0003", "올라온 시각": "2026-12-01T09:00:00+00:00"})
        self.assertNotIn("설명 글", json.dumps(videos, ensure_ascii=False))

    def test_the_feed_address_is_youtube_and_needs_no_key(self):
        url = weekly.feed_url("UCxG-WFQqKbV49KIs5S9T0wA")
        self.assertEqual(url, "https://www.youtube.com/feeds/videos.xml?channel_id=UCxG-WFQqKbV49KIs5S9T0wA")
        self.assertEqual(sorted(weekly.CHANNELS), ["UC2ByczqyZtt0Lj2DCkQuXJA", "UCxG-WFQqKbV49KIs5S9T0wA"])

    def test_a_broken_feed_is_an_error_not_an_empty_list(self):
        with self.assertRaises(ValueError):
            weekly.read_feed("<html>차단됨</html>")

    def test_first_run_only_remembers_what_is_there(self):
        state = weekly.check_videos({}, FIRST_DAY, CHANNELS, fetch=feeds())
        self.assertEqual(state["새 영상"], [])
        self.assertEqual(len(state["채널"]["UCfake000000000000000000"]["본 영상"]), 3)
        self.assertEqual(state["첫 실행인 채널"], ["지어낸 채널"])

    def test_later_run_finds_only_the_videos_not_seen_before(self):
        state = weekly.check_videos({}, FIRST_DAY, CHANNELS, fetch=feeds())
        state = weekly.check_videos(state, NEXT_DAY, CHANNELS, fetch=feeds(FEED_LATER))
        self.assertEqual([one["영상"] for one in state["새 영상"]], ["fakenew0002", "fakenew0001"])
        self.assertEqual(state["새 영상"][0]["제목"], "지어낸 새 영상 둘 & 기호")
        self.assertEqual(state["새 영상"][0]["채널"], "지어낸 채널")
        self.assertEqual(state["첫 실행인 채널"], [])
        self.assertEqual(len(state["채널"]["UCfake000000000000000000"]["본 영상"]), 5)

    def test_running_again_on_the_same_day_keeps_the_new_videos_of_that_day(self):
        state = weekly.check_videos({}, FIRST_DAY, CHANNELS, fetch=feeds())
        state = weekly.check_videos(state, NEXT_DAY, CHANNELS, fetch=feeds(FEED_LATER))
        again = weekly.check_videos(state, NEXT_DAY, CHANNELS, fetch=feeds(FEED_LATER))
        self.assertEqual([one["영상"] for one in again["새 영상"]], ["fakenew0002", "fakenew0001"])

    def test_new_videos_stay_on_later_runs_until_they_are_marked_decided(self):
        """사용자가 정함 (2026-12-12): 새 영상은 주장을 뽑을지 사용자가 정할 때까지 할 일에 남긴다."""
        state = weekly.check_videos({}, FIRST_DAY, CHANNELS, fetch=feeds())
        state = weekly.check_videos(state, NEXT_DAY, CHANNELS, fetch=feeds(FEED_LATER))
        later = weekly.check_videos(state, date(2026, 12, 24), CHANNELS, fetch=feeds(FEED_LATER))
        self.assertEqual([one["영상"] for one in later["새 영상"]], ["fakenew0002", "fakenew0001"])
        self.assertEqual({one["처음 본 날"] for one in later["새 영상"]}, {"2026-12-17"})
        offline = weekly.check_videos(later, date(2026, 12, 31), CHANNELS, fetch=feeds(fail=True))
        self.assertEqual(len(offline["새 영상"]), 2)

    def test_a_state_written_before_december_12_is_still_read(self):
        old = {"확인한 날": "2026-12-17", "채널": {}, "새 영상": [{"채널": "지어낸 채널", "영상": "fakenew0009", "제목": "지어낸 영상", "링크": "https://www.youtube.com/watch?v=fakenew0009", "올라온 시각": "2026-12-12T09:00:00+00:00"}], "첫 실행인 채널": [], "확인 못 한 채널": []}
        state = weekly.check_videos(old, date(2026, 12, 24), {}, fetch=feeds())
        self.assertEqual([(one["영상"], one["처음 본 날"]) for one in state["새 영상"]], [("fakenew0009", "2026-12-17")])
        self.assertEqual(state["정한 영상"], [])

    def test_a_feed_that_cannot_be_read_is_written_down_and_nothing_is_forgotten(self):
        state = weekly.check_videos({}, FIRST_DAY, CHANNELS, fetch=feeds())
        after = weekly.check_videos(state, NEXT_DAY, CHANNELS, fetch=feeds(fail=True))
        self.assertEqual(len(after["확인 못 한 채널"]), 1)
        self.assertEqual(after["확인 못 한 채널"][0]["채널"], "지어낸 채널")
        self.assertEqual(len(after["채널"]["UCfake000000000000000000"]["본 영상"]), 3)
        first = weekly.check_videos({}, FIRST_DAY, CHANNELS, fetch=feeds(fail=True))
        self.assertEqual(first["채널"], {})  # 첫 실행에서 못 받았으면 다음 실행이 첫 실행이다


class RunTest(unittest.TestCase):
    """명령 하나가 셋을 차례로 하고 상태와 보고서를 쓴다."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.reports = Path(self.folder.name)
        self.state_file = self.reports / "weekly-run-state.json"

    def run_week(self, day, page_fetch, feed_fetch, outside=None):
        out = io.StringIO()
        with redirect_stdout(out):
            weekly.run(day, verdict_rows=ROWS + OUTSIDE_ROWS, in_rules=IN_RULES, channels=CHANNELS, page_fetch=page_fetch, feed_fetch=feed_fetch, state_file=self.state_file, reports=self.reports, outside=outside)
        return out.getvalue(), (self.reports / f"{day.isoformat()}-weekly-report.md").read_text(encoding="utf-8")

    def decided(self, *arguments, day=date(2026, 12, 18)):
        out = io.StringIO()
        with redirect_stdout(out):
            weekly.main(["decided", *arguments], today=day, state_file=self.state_file, reports=self.reports)
        return out.getvalue()

    def test_a_cross_checked_claim_that_cannot_be_compared_is_noted_and_never_goes_up_as_a_thing_to_do(self):
        said, text = self.run_week(FIRST_DAY, pages(page=CHANGED), feeds(), outside=OUTSIDE)
        lines = numbered(text)
        self.assertEqual(len([line for line in lines if "[조문 달라짐]" in line]), 1)
        self.assertEqual(len([line for line in lines if "[조문 확인 못 함]" in line]), 0)
        self.assertNotIn("C81", "".join(line for line in lines if "[조문" in line))
        self.assertIn("C02", next(line for line in lines if "[조문 달라짐]" in line))
        notes = text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        line = next(line for line in notes.splitlines() if "조문 대조를 하지 못하는 주장 1개" in line)
        self.assertIn("C81", line)
        self.assertIn("4개 가운데 2개가 그대로", notes)
        self.assertIn("올라간 주장 2개와 저장소 밖 교차 확인의 주장 2개", notes)
        self.assertIn("대조하지 못함", said)

    def test_marking_new_videos_decided_takes_them_off_the_things_to_do_and_writes_a_report_for_that_day(self):
        self.run_week(FIRST_DAY, pages(), feeds())
        _, before = self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        listed = self.decided()
        self.assertIn("fakenew0001", listed)
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["영상"]["정한 영상"], [])  # 보기만 해서는 바뀌지 않는다
        self.decided("뽑는다", "fakenew0001")
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual([one["영상"] for one in state["영상"]["새 영상"]], ["fakenew0002"])
        self.assertEqual([(one["영상"], one["정한 날"], one["정한 것"]) for one in state["영상"]["정한 영상"]], [("fakenew0001", "2026-12-18", "주장을 뽑는다")])
        text = (self.reports / "2026-12-18-weekly-report.md").read_text(encoding="utf-8")
        self.assertEqual(len([line for line in numbered(text) if "[새 영상] 1개" in line]), 1)
        self.assertEqual((self.reports / "2026-12-17-weekly-report.md").read_text(encoding="utf-8"), before)  # 지난 보고서는 그대로다
        self.decided("뽑지않는다", "all", "2026-12-19")
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual([(one["영상"], one["정한 것"]) for one in state["영상"]["정한 영상"]], [("fakenew0001", "주장을 뽑는다"), ("fakenew0002", "주장을 뽑지 않는다")])
        text = (self.reports / "2026-12-19-weekly-report.md").read_text(encoding="utf-8")
        notes = text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        line = next(line for line in notes.splitlines() if "정했다고 표시한 영상은 2개" in line)
        self.assertIn("주장을 뽑는다 1개", line)
        self.assertIn("주장을 뽑지 않는다 1개", line)
        self.assertEqual([line for line in numbered(text) if "[새 영상]" in line], [])
        self.assertEqual(len(numbered(text)), len(numbered(before)) - 1)
        _, later = self.run_week(date(2026, 12, 24), pages(), feeds(FEED_LATER))
        self.assertEqual([line for line in numbered(later) if "[새 영상]" in line], [])  # 정한 영상은 다시 올라오지 않는다

    def test_new_videos_not_marked_are_still_a_thing_to_do_next_week(self):
        self.run_week(FIRST_DAY, pages(), feeds())
        self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        _, later = self.run_week(date(2026, 12, 24), pages(), feeds(FEED_LATER))
        self.assertEqual(len([line for line in numbered(later) if "[새 영상] 2개" in line]), 1)
        self.assertIn("scripts/weekly.sh decided", later)

    def test_marking_a_video_that_is_not_waiting_changes_nothing(self):
        self.run_week(FIRST_DAY, pages(), feeds())
        self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        before = self.state_file.read_text(encoding="utf-8")
        for arguments in (["뽑는다", "fakeold0001"], ["뽑는다", "fakenew0001", "없는영상"]):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                self.decided(*arguments)
        self.assertEqual(self.state_file.read_text(encoding="utf-8"), before)
        self.decided("뽑는다", "all")
        with self.assertRaises(SystemExit):
            self.decided("뽑는다", "all")

    def test_marking_needs_to_say_which_way_it_was_decided(self):
        """사용자가 정함 (2026-12-12): "주장을 뽑는다"와 "뽑지 않는다" 가운데 무엇으로 정했는지도 남긴다."""
        self.run_week(FIRST_DAY, pages(), feeds())
        self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        before = self.state_file.read_text(encoding="utf-8")
        for arguments in (["all"], ["fakenew0001"], ["뽑는다"], ["뽑지않는다"], ["all", "뽑는다"], ["정했다", "all"]):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit) as stopped:
                self.decided(*arguments)
            self.assertIn("뽑는다", str(stopped.exception))
        self.assertEqual(self.state_file.read_text(encoding="utf-8"), before)
        self.assertEqual(list(self.reports.glob("2026-12-18*")), [])
        self.decided("뽑지 않는다", "fakenew0002")  # 띄어 쓴 것도 받는다
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual([(one["영상"], one["정한 것"]) for one in state["영상"]["정한 영상"]], [("fakenew0002", "주장을 뽑지 않는다")])

    def test_a_video_marked_before_the_way_was_kept_is_counted_as_not_written(self):
        old = {"영상": {"확인한 날": "2026-12-17", "채널": {}, "새 영상": [], "정한 영상": [{"영상": "fakenew0009", "정한 날": "2026-12-12"}], "첫 실행인 채널": [], "확인 못 한 채널": []}}
        notes = report.render(today=FIRST_DAY, weekly=old).split(report.NOTES_TITLE)[1]
        self.assertIn("무엇으로 정했는지 적혀 있지 않다 1개", notes)

    def test_a_quiet_first_week_adds_nothing_to_do(self):
        said, text = self.run_week(FIRST_DAY, pages(), feeds())
        self.assertEqual(text, report.render(today=FIRST_DAY, weekly=json.loads(self.state_file.read_text(encoding="utf-8"))))
        self.assertEqual(numbered(text), numbered(report.render(today=FIRST_DAY, weekly={})))
        notes = text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        self.assertIn("2개 가운데 2개가 그대로", notes)
        self.assertIn("이미 본 것", notes)
        self.assertIn("2개 가운데 2개가 그대로", said)

    def test_a_changed_article_and_one_that_did_not_open_go_up_as_things_to_do(self):
        _, text = self.run_week(FIRST_DAY, pages(page=CHANGED, broken=(URL_ONE,)), feeds())
        lines = numbered(text)
        changed = [line for line in lines if "[조문 달라짐]" in line]
        unknown = [line for line in lines if "[조문 확인 못 함]" in line]
        self.assertEqual((len(changed), len(unknown)), (1, 1))
        self.assertIn("C02", changed[0])
        self.assertIn("C01", unknown[0])
        self.assertEqual(int(re.match(r"# 이번 주 내가 할 일 (\d+)건", text).group(1)), len(lines))
        self.assertEqual(len(lines), len(numbered(report.render(today=FIRST_DAY, weekly={}))) + 2)

    def test_new_videos_are_one_thing_to_do_with_links_and_times_below(self):
        self.run_week(FIRST_DAY, pages(), feeds())
        _, text = self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        lines = [line for line in numbered(text) if "[새 영상]" in line]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"\[새 영상\] 2개 — 주장을 뽑을지 정한다")
        details = text.split(report.DETAILS_TITLE)[1]
        for piece in ["https://www.youtube.com/watch?v=fakenew0001", "https://www.youtube.com/watch?v=fakenew0002", "2026-12-12T09:00:00+00:00"]:
            self.assertIn(piece, details)
        self.assertNotIn("fakeold", text)

    def test_last_weeks_report_is_still_there(self):
        self.run_week(FIRST_DAY, pages(), feeds())
        before = (self.reports / "2026-12-10-weekly-report.md").read_text(encoding="utf-8")
        self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        self.assertEqual((self.reports / "2026-12-10-weekly-report.md").read_text(encoding="utf-8"), before)
        self.assertEqual(len(list(self.reports.glob("*-weekly-report.md"))), 2)

    def test_without_the_internet_the_run_finishes_and_says_what_it_could_not_do(self):
        said, text = self.run_week(FIRST_DAY, pages(broken=(URL_ONE, URL_TWO)), feeds(fail=True))
        self.assertEqual(len([line for line in numbered(text) if "[조문 확인 못 함]" in line]), 1)
        notes = text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        self.assertIn("새 영상 확인을 하지 못했다", notes)
        self.assertIn("지어낸 채널", notes)
        self.assertIn("못", said)

    def test_the_run_changes_neither_the_rule_document_nor_the_verdicts(self):
        watched = [path for one in taxes.TAXES for path in (one.rules_file, one.verdict_file, one.input_file)]
        self.assertEqual(len(watched), 6)
        before = [path.read_bytes() for path in watched]
        self.run_week(FIRST_DAY, pages(page=CHANGED), feeds())
        self.assertEqual([path.read_bytes() for path in watched], before)

    def test_no_original_text_of_a_video_is_kept(self):
        self.run_week(FIRST_DAY, pages(), feeds())
        self.run_week(NEXT_DAY, pages(), feeds(FEED_LATER))
        kept = self.state_file.read_text(encoding="utf-8")
        self.assertNotIn("설명 글", kept)
        for video in json.loads(kept)["영상"]["채널"]["UCfake000000000000000000"]["본 영상"].values():
            self.assertEqual(sorted(video), sorted(["제목", "링크", "올라온 시각", "처음 본 날"]))


class ShapeTest(unittest.TestCase):
    def test_the_shell_command_exists_and_runs_the_three_steps_without_a_model(self):
        path = ROOT / "scripts" / "weekly.sh"
        self.assertTrue(os.access(path, os.X_OK))
        self.assertIn("weekly.py", path.read_text(encoding="utf-8"))
        source = Path(weekly.__file__).read_text(encoding="utf-8")
        for word in ["claude", "codex", "expected", "requirements", "subprocess"]:
            self.assertNotIn(word, source)

    def test_the_state_file_in_the_repository_is_not_newer_than_the_latest_report(self):
        state = weekly.read_state()
        if not state:
            self.skipTest("주간 실행을 아직 돌린 적이 없다")
        latest = sorted(report.REPORTS.glob("*" + report.FILE_END))[-1]
        self.assertLessEqual(state["실행한 날"], latest.name[:10])
        checked = [one["번호"] for one in state["조문 대조"]["결과"]]
        self.assertEqual(len(checked), len(set(checked)))

    def test_claims_put_into_a_rule_document_after_the_last_run_do_not_break_anything_and_the_report_says_so(self):
        """규칙 문서에 주장을 올릴 때마다 상태 파일이 어긋나 테스트가 떨어지던 것 (2026-12-12에 고침).

        상태 파일은 그때 본 주장을 적은 기록이다. 그 뒤에 규칙 문서에 올라간 주장은 보고서가 "아직 대조하지 않았다"고 말한다.
        """
        now = weekly.claims_in_rules() + weekly.cross_checked()
        old = {"실행한 날": "2026-12-10", "조문 대조": {"확인한 날": "2026-12-10", "결과": [{"번호": number, "결과": weekly.SAME, "까닭": "", "원문 주소": ""} for number in now[:-3]]}, "영상": {}}
        text = report.render(today=FIRST_DAY, weekly=old)
        notes = text.split(report.NOTES_TITLE)[1].split(report.DETAILS_TITLE)[0]
        line = next(line for line in notes.splitlines() if "아직 대조하지 않았다" in line)
        self.assertIn("3개", line)
        for number in now[-3:]:
            self.assertIn(number, line)
        self.assertEqual(numbered(text), numbered(report.render(today=FIRST_DAY, weekly={})))
        full = dict(old, **{"조문 대조": {"확인한 날": "2026-12-10", "결과": [{"번호": number, "결과": weekly.SAME, "까닭": "", "원문 주소": ""} for number in now]}})
        self.assertNotIn("아직 대조하지 않았다", report.render(today=FIRST_DAY, weekly=full))


if __name__ == "__main__":
    unittest.main()
