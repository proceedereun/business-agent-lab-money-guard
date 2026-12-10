"""주간 실행. 명령 하나(scripts/weekly.sh)로 셋을 차례로 한다. 모델을 부르지 않고 스크립트만으로 돈다.

  가. 조문 대조: 규칙 문서에 올라간 주장의 법제처 주소를 다시 받아, 인용한 문장이 그대로 있는지 본다.
      인용 확인 스크립트(citations.py)를 그대로 쓴다. 규칙 문서와 판정은 고치지 않는다.
  나. 새 영상 확인: 두 채널의 RSS에서 지난 실행 뒤에 올라온 영상의 제목, 링크, 올라온 시각만 가져온다.
      자막과 영상 원문, 설명 글은 받지 않는다. 첫 실행에서는 지금 있는 영상을 "이미 본 것"으로만 적는다.
  다. 주간 보고서를 그날 날짜로 새로 쓴다 (weekly_report.py). 지난 보고서는 지우지 않는다.

인터넷이 안 되거나 페이지가 안 열려도 멈추지 않는다. 못 한 것은 상태 파일에 적고 보고서가 싣는다.
상태는 wiki/reports/weekly-run-state.json 에 둔다. 손으로 고치지 않는다.

쓰는 법: scripts/weekly.sh [YYYY-MM-DD]   (날짜를 적지 않으면 오늘)
"""

import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import citations
import claims
import overseas_stock_tax as tax
import verdicts
import weekly_report

STATE_FILE = weekly_report.WEEKLY_STATE_FILE
NOTE = "주간 실행(scripts/weekly.sh)이 쓰는 상태 파일이다. 손으로 고치지 않는다. 영상은 제목, 링크, 올라온 시각만 있다."
SAME, CHANGED, NOT_CHECKED = weekly_report.ARTICLE_SAME, weekly_report.ARTICLE_CHANGED, weekly_report.ARTICLE_NOT_CHECKED
GONE = "인용한 문장이 그 페이지에 없다"  # 인용 확인 스크립트가 문장을 찾지 못했을 때 내는 까닭
# 채널 ID와 이름 (사용자가 정함, 2026-12-10). 열쇠 없이 받는 RSS이고 최근 15개만 나온다
CHANNELS = {"UCxG-WFQqKbV49KIs5S9T0wA": "한국투자증권 연금", "UC2ByczqyZtt0Lj2DCkQuXJA": "세금전문회계사 김희연"}
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="
ATOM, YT = "{http://www.w3.org/2005/Atom}", "{http://www.youtube.com/xml/schemas/2015}"
TIMEOUT_SECONDS = 30
MAX_FEED_BYTES = 5_000_000


# --- 가. 조문 대조 ---


def claims_in_rules():
    """규칙 문서에 올라간 주장의 번호."""
    return list(tax.read_basis()[tax.FROM_CLAIM])


def check_articles(verdict_rows, in_rules, today, fetch=citations.fetch):
    """올라간 주장마다 원문 주소를 다시 받아 인용한 문장이 있는지 본다. 판정은 건드리지 않는다."""
    rows = {row["번호"]: row for row in verdict_rows}
    found = []
    for number in in_rules:
        row = rows.get(number)
        if row is None:
            found.append({"번호": number, "결과": NOT_CHECKED, "까닭": "판정 파일에 이 주장이 없다", "원문 주소": ""})
            continue
        outcome = citations.check(row["원문 주소"], row["인용한 문장"], today.isoformat(), fetch=fetch)
        if outcome["결과"] == verdicts.CITED:
            result = SAME
        elif outcome["까닭"] == GONE:
            result = CHANGED
        else:
            result = NOT_CHECKED
        found.append({"번호": number, "결과": result, "까닭": outcome["까닭"], "원문 주소": row["원문 주소"]})
    return found


# --- 나. 새 영상 확인 ---


def feed_url(channel_id):
    return FEED + channel_id


def fetch_feed(channel_id):
    """채널의 RSS를 받는다. 안 열리면 OSError."""
    request = urllib.request.Request(feed_url(channel_id), headers={"User-Agent": citations.USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read(MAX_FEED_BYTES).decode("utf-8", errors="replace")


def read_feed(text):
    """RSS에서 영상마다 제목, 링크, 올라온 시각만 꺼낸다. 설명 글은 읽지 않는다. RSS가 아니면 ValueError."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as problem:
        raise ValueError(f"RSS를 읽지 못했다 ({problem})") from None
    if root.tag != ATOM + "feed":
        raise ValueError("RSS가 아니다")
    videos = []
    for entry in root.findall(ATOM + "entry"):
        video, title, published = entry.findtext(YT + "videoId"), entry.findtext(ATOM + "title"), entry.findtext(ATOM + "published")
        link = next((one.get("href") for one in entry.findall(ATOM + "link") if one.get("rel") == "alternate"), None)
        if video and link:
            videos.append({"영상": video, "제목": (title or "").strip(), "링크": link, "올라온 시각": (published or "").strip()})
    return videos


def check_videos(state, today, channels=None, fetch=fetch_feed):
    """채널마다 RSS를 받아 처음 보는 영상을 가린다. 영상 쪽의 새 상태를 돌려준다.

    - 채널을 처음 보는 실행에서는 그때 있는 영상을 모두 "이미 본 것"으로만 적는다.
    - "새 영상"은 이번 실행한 날에 처음 본 영상이다. 같은 날 다시 돌려도 남는다. 다음 실행에서는 빠진다.
    - RSS를 못 받은 채널은 "확인 못 한 채널"에 적고, 전에 본 것은 그대로 둔다.
    """
    channels = CHANNELS if channels is None else channels
    day = today.isoformat()
    kept = json.loads(json.dumps(state.get("채널", {})))  # 넘겨받은 상태는 고치지 않는다
    first, failed = [], []
    for channel_id, name in channels.items():
        try:
            videos = read_feed(fetch(channel_id))
        except (OSError, ValueError) as problem:
            failed.append({"채널": name, "까닭": f"{type(problem).__name__}: {problem}"[:200]})
            continue
        is_first = channel_id not in kept or kept[channel_id].get("첫 실행한 날") == day
        channel = kept.setdefault(channel_id, {"이름": name, "첫 실행한 날": day, "본 영상": {}})
        if is_first:
            first.append(name)
        for video in videos:
            if video["영상"] not in channel["본 영상"]:
                channel["본 영상"][video["영상"]] = {"제목": video["제목"], "링크": video["링크"], "올라온 시각": video["올라온 시각"], "처음 본 날": day}
    new = []
    for channel_id, channel in kept.items():
        if channel.get("첫 실행한 날") == day:
            continue
        for video, one in channel["본 영상"].items():
            if one["처음 본 날"] == day:
                new.append({"채널": channel["이름"], "영상": video, "제목": one["제목"], "링크": one["링크"], "올라온 시각": one["올라온 시각"]})
    new.sort(key=lambda one: one["올라온 시각"], reverse=True)
    return {"확인한 날": day, "채널": kept, "새 영상": new, "첫 실행인 채널": first, "확인 못 한 채널": failed}


# --- 다. 상태를 적고 보고서를 쓴다 ---


def read_state(path=None):
    return weekly_report.read_weekly_state(path or STATE_FILE)


def run(today, verdict_rows=None, in_rules=None, channels=None, page_fetch=citations.fetch, feed_fetch=fetch_feed, state_file=None, reports=None):
    state_file, reports = Path(state_file or STATE_FILE), Path(reports or weekly_report.REPORTS)
    verdict_rows = claims.read_claims(verdicts.VERDICT_FILE.name) if verdict_rows is None else verdict_rows
    in_rules = claims_in_rules() if in_rules is None else in_rules
    before = read_state(state_file)

    print("가. 조문 대조")
    articles = check_articles(verdict_rows, in_rules, today, fetch=page_fetch)
    same = [one for one in articles if one["결과"] == SAME]
    print(f"  올라간 주장 {len(articles)}개 가운데 {len(same)}개가 그대로다.")
    for one in articles:
        if one["결과"] != SAME:
            print(f"  [{one['결과']}] 주장 {one['번호']}: {one['까닭']}")

    print("나. 새 영상 확인")
    videos = check_videos(before.get("영상", {}), today, channels, fetch=feed_fetch)
    if videos["첫 실행인 채널"]:
        print("  첫 실행인 채널 (지금 있는 영상을 이미 본 것으로만 적었다): " + ", ".join(videos["첫 실행인 채널"]))
    print(f"  새 영상 {len(videos['새 영상'])}개.")
    for one in videos["확인 못 한 채널"]:
        print(f"  확인하지 못했다: {one['채널']} ({one['까닭']})")

    state = {"설명": NOTE, "실행한 날": today.isoformat(), "조문 대조": {"확인한 날": today.isoformat(), "결과": articles}, "영상": videos}
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("다. 주간 보고서")
    path = reports / (today.isoformat() + weekly_report.FILE_END)
    text = weekly_report.render(today=today, weekly=state)
    path.write_text(text, encoding="utf-8")
    print(f"  썼다: {path.name} — {text.splitlines()[0].lstrip('# ')}")
    return state


if __name__ == "__main__":
    try:
        day = date.fromisoformat(sys.argv[1]) if sys.argv[1:] else date.today()
    except ValueError:
        sys.exit("쓰는 법: scripts/weekly.sh [YYYY-MM-DD]")
    run(day)
