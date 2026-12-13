"""에이전트가 낸 원문 주소를 직접 받아, 인용한 문장이 그 페이지에 실제로 있는지 본다.

까닭: 에이전트의 웹 읽기 도구는 작은 모델이 페이지를 옮겨 주는 방식이다.
옮기다 글자가 바뀔 수 있으므로, 인용이 원문과 같은지는 이 코드가 따로 확인한다.

- 법제처(law.go.kr)의 조문 페이지 주소만 받는다. 그 밖의 주소는 열어 보지도 않는다.
  국세청 자료와 PDF는 인용 근거로 받지 않는다 (사용자가 정함, 2026-12-08).
- 문장이 없거나 주소가 열리지 않으면 '확인 못 함'이다. 그 판정은 scripts/verdicts.py 가 '확인 못 함'으로 내린다.
- 띄어쓰기와 줄바꿈은 견주지 않는다. 그 밖의 글자는 모두 같아야 한다.
- 법제처의 법령 페이지는 겉 틀만 먼저 오고 조문은 같은 사이트의 본문 주소에서 따로 온다.
  겉 틀에 문장이 없으면 그 틀에 적힌 번호로 본문 주소를 한 번 더 받아서 본다.

써 보기: python3 scripts/citations.py <주소> "<인용한 문장>"
"""

import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import date
from html.parser import HTMLParser

from verdicts import CITED, UNKNOWN, is_law_article_url, is_official_url

NOT_A_LAW_PAGE = "법제처 조문 페이지의 주소가 아니다 (PDF와 국세청 자료는 인용 근거로 받지 않는다)"

MIN_QUOTE_LENGTH = 20  # 띄어쓰기를 뺀 글자 수. 이보다 짧으면 어느 페이지에나 있을 수 있다.
MAX_PAGE_BYTES = 10_000_000
TIMEOUT_SECONDS = 30
USER_AGENT = "Mozilla/5.0 (citation-check)"
QUOTE_MARKS = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pieces, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.pieces.append(data)


def visible_text(html):
    """페이지에서 화면에 보이는 글만 꺼낸다."""
    parser = _Text()
    parser.feed(html)
    parser.close()
    return "".join(parser.pieces)


def squeeze(text):
    """견주기 전에 띄어쓰기와 줄바꿈을 없애고 글자 모양을 하나로 맞춘다."""
    text = unicodedata.normalize("NFKC", text).translate(QUOTE_MARKS)
    return "".join(text.split())


class _OfficialOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_official_url(newurl):
            raise OSError("공식 자료가 아닌 주소로 넘어간다")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def ascii_url(url):
    """주소에 든 한글을 받아 올 수 있는 모양(%EB…)으로 바꾼다. 이미 바뀐 것은 그대로 둔다."""
    return urllib.parse.quote(url.strip(), safe="%/:=&?~#+!$,;'@()*[]")


def law_body_url(page_url, html):
    """법제처 법령 페이지의 겉 틀에서 조문 본문의 주소를 만든다. 겉 틀이 아니면 None."""
    parts = urllib.parse.urlsplit(page_url)
    host = (parts.hostname or "").lower()
    if not (host == "law.go.kr" or host.endswith(".law.go.kr")):
        return None
    law = re.search(r'name="lsiSeq"\s+value="(\d+)"', html)
    effective = re.search(r'name="efYd"\s+value="(\d{8})"', html)
    if not (law and effective):
        return None
    query = f"lsiSeq={law.group(1)}&efYd={effective.group(1)}&chrClsCd=010202"
    return f"{parts.scheme}://{parts.netloc}/LSW/lsInfoR.do?{query}"


def fetch(url):
    """주소를 직접 받아 (마지막 주소, 페이지 글)을 돌려준다. 안 열리면 OSError."""
    request = urllib.request.Request(ascii_url(url), headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(_OfficialOnly)
    with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_PAGE_BYTES)
        charset = response.headers.get_content_charset() or "utf-8"
        final_url = response.geturl()
    try:
        return final_url, raw.decode(charset)
    except (UnicodeDecodeError, LookupError):
        return final_url, raw.decode("utf-8", errors="replace")


def _result(found, reason, today):
    return {"결과": CITED if found else UNKNOWN, "까닭": reason, "확인한 날": today}


def check(url, quote, today, fetch=fetch):
    """인용한 문장이 그 주소의 페이지에 있는지 본다. today 는 '2026-12-08' 모양의 글이다."""
    if not is_law_article_url(url):
        return _result(False, NOT_A_LAW_PAGE, today)
    wanted = squeeze(quote or "")
    if len(wanted) < MIN_QUOTE_LENGTH:
        return _result(False, "인용한 문장이 없거나 너무 짧다", today)
    try:
        final_url, html = fetch(url.strip())
    except (OSError, ValueError) as error:
        return _result(False, f"주소가 열리지 않는다 ({type(error).__name__})", today)
    if not is_law_article_url(final_url):
        return _result(False, "법제처 조문 페이지가 아닌 주소로 넘어간다", today)
    if wanted in squeeze(visible_text(html)):
        return _result(True, "", today)
    body_url = law_body_url(final_url, html)
    if body_url:
        try:
            body_final_url, body = fetch(body_url)
        except (OSError, ValueError):
            return _result(False, "인용한 문장이 그 페이지에 없다", today)
        if is_law_article_url(body_final_url) and wanted in squeeze(visible_text(body)):
            return _result(True, "", today)
    return _result(False, "인용한 문장이 그 페이지에 없다", today)


def check_report(report, today, fetch=fetch):
    """에이전트가 낸 판정 하나의 주소와 문장을 확인한다."""
    return check(report.get("원문 주소", ""), report.get("인용한 문장", ""), today, fetch=fetch)


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    if len(sys.argv) != 3:
        sys.exit('쓰는 법: python3 scripts/citations.py <주소> "<인용한 문장>"')
    outcome = check(sys.argv[1], sys.argv[2], date.today().isoformat())
    print(outcome["결과"], outcome["까닭"])
