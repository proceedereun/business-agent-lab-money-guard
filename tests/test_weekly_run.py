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

import claims  # noqa: E402
import overseas_stock_tax as tax  # noqa: E402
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
    return [line for line in text.split("\n## ")[0].splitlines() if re.match(r"\d+\. ", line)]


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

    def test_a_claim_missing_from_the_verdict_file_is_not_checked(self):
        found = weekly.check_articles(ROWS, ["C01", "C77"], FIRST_DAY, fetch=pages())
        self.assertEqual([(one["번호"], one["결과"]) for one in found], [("C01", weekly.SAME), ("C77", weekly.NOT_CHECKED)])

    def test_the_real_list_is_the_claims_in_the_rule_document(self):
        self.assertEqual(weekly.claims_in_rules(), list(tax.read_basis()[tax.FROM_CLAIM]))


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
        later = weekly.check_videos(again, date(2026, 12, 24), CHANNELS, fetch=feeds(FEED_LATER))
        self.assertEqual(later["새 영상"], [])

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

    def run_week(self, day, page_fetch, feed_fetch):
        out = io.StringIO()
        with redirect_stdout(out):
            weekly.run(day, verdict_rows=ROWS, in_rules=IN_RULES, channels=CHANNELS, page_fetch=page_fetch, feed_fetch=feed_fetch, state_file=self.state_file, reports=self.reports)
        return out.getvalue(), (self.reports / f"{day.isoformat()}-weekly-report.md").read_text(encoding="utf-8")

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
        watched = [tax.RULES_FILE, verdicts.VERDICT_FILE, verdicts.INPUT_FILE]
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

    def test_the_state_file_in_the_repository_matches_the_latest_report(self):
        state = weekly.read_state()
        if not state:
            self.skipTest("주간 실행을 아직 돌린 적이 없다")
        latest = sorted(report.REPORTS.glob("*" + report.FILE_END))[-1]
        self.assertEqual(latest.name[:10], state["실행한 날"])
        checked = [one["번호"] for one in state["조문 대조"]["결과"]]
        self.assertEqual(checked, weekly.claims_in_rules())


if __name__ == "__main__":
    unittest.main()
