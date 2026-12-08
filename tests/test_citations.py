"""인용 확인 스크립트를 확인한다. 인터넷에 나가지 않는다. 페이지는 지어낸 것이다."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import citations as c  # noqa: E402

URL = "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1"
QUOTE = "가상의 거주자는 지어낸 과세표준을 다음 연도 5월 1일부터 5월 31일까지 신고하여야 한다."
PAGE = """<html><head><title>가상법</title>
<style>p { color: red }</style><script>var hidden = "숨은 글은 보이는 글이 아니라고 적어 둔 문장이다.";</script>
</head><body>
<p>[시행 2026. 1. 1.]</p>
<p>① 가상의 거주자는 지어낸 <a href="#">과세표준</a>을 다음 연도
   5월 1일부터&nbsp;5월 31일까지 신고하여야 한다. &lt;개정 2025. 12. 23.&gt;</p>
</body></html>"""
TODAY = "2026-12-08"


def serve(page=PAGE, final_url=None):
    calls = []

    def fetch(url):
        calls.append(url)
        return final_url or url, page

    fetch.calls = calls
    return fetch


def broken(url):
    raise OSError("열리지 않는다")


class CitationCheckTest(unittest.TestCase):
    def test_quote_on_the_page_is_confirmed(self):
        result = c.check(URL, QUOTE, TODAY, fetch=serve())
        self.assertEqual(result, {"결과": "확인됨", "까닭": "", "확인한 날": TODAY})

    def test_spaces_line_breaks_and_links_inside_the_sentence_do_not_matter(self):
        quote = "가상의 거주자는  지어낸 과세표준을 다음 연도 5월 1일부터 5월 31일까지\n신고하여야 한다."
        self.assertEqual(c.check(URL, quote, TODAY, fetch=serve())["결과"], "확인됨")

    def test_quote_not_on_the_page(self):
        for quote in [
            "가상의 거주자는 지어낸 과세표준을 다음 연도 6월 1일부터 6월 30일까지 신고하여야 한다.",
            "가상의 거주자는 지어낸 과세표준을 … 5월 31일까지 신고하여야 한다.",
            "숨은 글은 보이는 글이 아니라고 적어 둔 문장이다.",
        ]:
            with self.subTest(quote=quote):
                result = c.check(URL, quote, TODAY, fetch=serve())
                self.assertEqual(result["결과"], "확인 못 함")
                self.assertEqual(result["까닭"], "인용한 문장이 그 페이지에 없다")

    def test_address_that_does_not_open(self):
        result = c.check(URL, QUOTE, TODAY, fetch=broken)
        self.assertEqual(result["결과"], "확인 못 함")
        self.assertIn("주소가 열리지 않는다", result["까닭"])

    def test_other_sites_are_not_even_fetched(self):
        for url in ["", "https://blog.example.com/x", "https://law.go.kr.example.com/x"]:
            with self.subTest(url=url):
                fetch = serve()
                result = c.check(url, QUOTE, TODAY, fetch=fetch)
                self.assertEqual(result["결과"], "확인 못 함")
                self.assertEqual(result["까닭"], c.NOT_A_LAW_PAGE)
                self.assertEqual(fetch.calls, [])

    def test_quotes_come_from_law_article_pages_only(self):
        """국세청 페이지와 PDF는 인용 근거로 받지 않는다 (사용자가 정함, 2026-12-08). 열어 보지도 않는다."""
        for url in [
            "https://www.nts.go.kr/nts/cm/cntnts/cntntsView.do?mi=2312",
            "https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=1&fleSn=2#page=10",
            "https://www.law.go.kr/LSW/lsPdfPrint.do?lsiSeq=1&efYd=20260701#page=62",
        ]:
            with self.subTest(url=url):
                fetch = serve()
                result = c.check(url, QUOTE, TODAY, fetch=fetch)
                self.assertEqual(result["결과"], "확인 못 함")
                self.assertEqual(result["까닭"], c.NOT_A_LAW_PAGE)
                self.assertEqual(fetch.calls, [])
        self.assertIn("법제처", c.NOT_A_LAW_PAGE)

    def test_page_that_moved_to_the_tax_office_or_a_pdf_does_not_count(self):
        for final_url in ["https://www.nts.go.kr/x", "https://www.law.go.kr/LSW/lsPdfPrint.do?lsiSeq=1"]:
            with self.subTest(final_url=final_url):
                self.assertEqual(c.check(URL, QUOTE, TODAY, fetch=serve(final_url=final_url))["결과"], "확인 못 함")

    def test_page_that_moved_to_another_site_does_not_count(self):
        result = c.check(URL, QUOTE, TODAY, fetch=serve(final_url="https://example.com/x"))
        self.assertEqual(result["결과"], "확인 못 함")

    def test_too_short_a_quote_does_not_count(self):
        for quote in ["", "신고하여야 한다.", "5월 31일까지"]:
            with self.subTest(quote=quote):
                fetch = serve()
                result = c.check(URL, quote, TODAY, fetch=fetch)
                self.assertEqual(result["결과"], "확인 못 함")
                self.assertEqual(fetch.calls, [])

    def test_law_page_shell_is_followed_to_its_body_on_the_same_site(self):
        shell = '<html><body><input type="hidden" id="frm_lsiSeq" name="lsiSeq" value="123" /><input type="hidden" id="frm_efYd" name="efYd" value="20260101" /></body></html>'
        body_url = "https://www.law.go.kr/LSW/lsInfoR.do?lsiSeq=123&efYd=20260101&chrClsCd=010202"
        pages = {URL: shell, body_url: PAGE}
        calls = []

        def fetch(url):
            calls.append(url)
            return url, pages[url]

        self.assertEqual(c.check(URL, QUOTE, TODAY, fetch=fetch)["결과"], "확인됨")
        self.assertEqual(calls, [URL, body_url])
        pages[body_url] = "<p>다른 글</p>"
        self.assertEqual(c.check(URL, QUOTE, TODAY, fetch=fetch)["결과"], "확인 못 함")

    def test_only_law_site_shells_are_followed(self):
        shell = '<input type="hidden" id="frm_lsiSeq" name="lsiSeq" value="123" /><input type="hidden" id="frm_efYd" name="efYd" value="20260101" />'
        self.assertIsNone(c.law_body_url("https://www.nts.go.kr/x", shell))
        self.assertIsNone(c.law_body_url(URL, "<p>번호가 없는 페이지</p>"))

    def test_korean_letters_in_an_address_are_encoded(self):
        self.assertEqual(c.ascii_url("https://www.law.go.kr/법령/가?a=1&b=2"), "https://www.law.go.kr/%EB%B2%95%EB%A0%B9/%EA%B0%80?a=1&b=2")
        self.assertEqual(c.ascii_url("https://www.law.go.kr/%EB%B2%95?a=1"), "https://www.law.go.kr/%EB%B2%95?a=1")

    def test_check_report_uses_the_address_and_quote_of_the_report(self):
        report = {"판정": "통과", "원문 주소": URL, "인용한 문장": QUOTE}
        self.assertEqual(c.check_report(report, TODAY, fetch=serve())["결과"], "확인됨")
        report["인용한 문장"] = "페이지에 없는 문장을 길게 지어내서 넣어 본 것이다."
        self.assertEqual(c.check_report(report, TODAY, fetch=serve())["결과"], "확인 못 함")

    def test_result_feeds_the_final_verdict(self):
        import verdicts

        good = {
            "번호": "C99", "판정": "통과", "근거 조문": "가상법 제1조", "원문 주소": URL,
            "인용한 문장": QUOTE, "조문의 시행일": "2026-01-01", "시행 예정 개정": "없음", "언제까지 맞았는지": "",
            "개정 표시": "<개정 2025. 12. 23.>", "예외": "없음",
        }
        entry = {"연구": good, "검토": dict(good), "실행 기록": "깨끗함"}
        entry["연구 인용"] = c.check_report(good, TODAY, fetch=serve())
        entry["검토 인용"] = c.check_report(good, TODAY, fetch=serve())
        self.assertEqual(verdicts.decide(entry)[0], "통과")
        entry["연구 인용"] = c.check_report(good, TODAY, fetch=broken)
        entry["검토 인용"] = c.check_report(good, TODAY, fetch=broken)
        self.assertEqual(verdicts.decide(entry)[0], "확인 못 함")

    def test_visible_text_drops_scripts_and_styles(self):
        text = c.visible_text(PAGE)
        self.assertIn("신고하여야 한다.", text)
        self.assertIn("<개정 2025. 12. 23.>", text)
        self.assertNotIn("hidden", text)
        self.assertNotIn("color", text)

    def test_script_does_not_read_expected_values(self):
        self.assertNotIn("expected", Path(c.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
