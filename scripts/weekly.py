"""주간 실행. 명령 하나(scripts/weekly.sh)로 셋을 차례로 한다. 모델을 부르지 않고 스크립트만으로 돈다.

  가. 조문 대조: 두 세금의 규칙 문서에 올라간 주장과 취득세의 "저장소 밖 교차 확인"의 주장의 법제처 주소를
      다시 받아, 인용한 문장이 그대로 있는지 본다. 인용 확인 스크립트(citations.py)를 그대로 쓴다.
      규칙 문서와 판정은 고치지 않는다. 페이지를 받지 못한 것("조문 확인 못 함")과 받았는데 문장이 없는 것
      ("조문 달라짐")을 가른다. 가르는 것은 이 대조뿐이고 인용 확인 스크립트의 답은 그대로다. 교차 확인의 주장 가운데 판정 파일의 기록으로 보아 처음부터 글자 대조가
      되지 않던 주장은 받아 보지 않고 "대조하지 못함"으로 적는다 (사용자가 정함, 2026-12-12).
  나. 새 영상 확인: 두 채널의 RSS에서 지난 실행 뒤에 올라온 영상의 제목, 링크, 올라온 시각만 가져온다.
      자막과 영상 원문, 설명 글은 받지 않는다. 첫 실행에서는 지금 있는 영상을 "이미 본 것"으로만 적는다.
      새 영상은 주장을 뽑을지 정했다고 표시할 때까지 다음 실행에서도 남는다 (사용자가 정함, 2026-12-12).
  다. 주간 보고서를 그날 날짜로 새로 쓴다 (weekly_report.py). 지난 보고서는 지우지 않는다.

인터넷이 안 되거나 페이지가 안 열려도 멈추지 않는다. 못 한 것은 상태 파일에 적고 보고서가 싣는다.
상태는 wiki/reports/weekly-run-state.json 에 둔다. 손으로 고치지 않는다.

쓰는 법: scripts/weekly.sh [YYYY-MM-DD]   (날짜를 적지 않으면 오늘)
         scripts/weekly.sh decided                      (주장을 뽑을지 정하지 않은 새 영상을 본다)
         scripts/weekly.sh decided 뽑는다 all [YYYY-MM-DD]        (남은 새 영상을 모두 "주장을 뽑는다"로 정했다고 표시한다)
         scripts/weekly.sh decided 뽑지않는다 <영상 ID> … [YYYY-MM-DD]
         (무엇으로 정했는지를 꼭 적는다: 뽑는다 / 뽑지않는다. 사용자가 정함, 2026-12-12)
         (표시하면 그날 날짜의 주간 보고서를 새로 쓴다. 조문 대조와 새 영상 확인은 다시 하지 않는다)
"""

import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import citations
import home_acquisition_tax as home
import overseas_stock_tax as tax
import verdicts
import weekly_report

STATE_FILE = weekly_report.WEEKLY_STATE_FILE
NOTE = "주간 실행(scripts/weekly.sh)이 쓰는 상태 파일이다. 손으로 고치지 않는다. 영상은 제목, 링크, 올라온 시각만 있다."
SAME, CHANGED, NOT_CHECKED = weekly_report.ARTICLE_SAME, weekly_report.ARTICLE_CHANGED, weekly_report.ARTICLE_NOT_CHECKED
NO_TEXT = weekly_report.ARTICLE_NO_TEXT
IN_RULES, CROSS = "검증 통과", weekly_report.CROSS  # 조문 대조가 보는 주장의 갈래
NEVER_MATCHED = "연구 인용 확인 못 함"  # 판정 파일의 표시. 이 표시가 있으면 연구가 인용한 문장이 처음부터 그 페이지에서 확인되지 않은 것이다
NEVER_MATCHED_NOTE = "판정 파일의 기록: 연구가 인용한 문장이 처음부터 그 페이지에서 글자 그대로 확인되지 않았다. 다시 받아 보지 않았다"
DECIDED, ALL = "decided", "all"
WAYS = {"뽑는다": weekly_report.WAY_EXTRACT, "뽑지않는다": weekly_report.WAY_SKIP, "뽑지 않는다": weekly_report.WAY_SKIP}  # 명령에 적는 말 → 남기는 글
USAGE = "쓰는 법: scripts/weekly.sh [YYYY-MM-DD] | scripts/weekly.sh decided | scripts/weekly.sh decided <뽑는다 | 뽑지않는다> <all | 영상 ID …> [YYYY-MM-DD]"
NOT_RECEIVED = "조문의 본문을 받지 못했다"  # 주간 실행의 대조에서만 쓰는 까닭. 판정에 쓰는 인용 확인의 까닭은 그대로다
GONE = "인용한 문장이 그 페이지에 없다"  # 인용 확인 스크립트가 문장을 찾지 못했을 때 내는 까닭
# 채널 ID와 이름 (사용자가 정함, 2026-12-10). 열쇠 없이 받는 RSS이고 최근 15개만 나온다
CHANNELS = {"UCxG-WFQqKbV49KIs5S9T0wA": "한국투자증권 연금", "UC2ByczqyZtt0Lj2DCkQuXJA": "세금전문회계사 김희연"}
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="
ATOM, YT = "{http://www.w3.org/2005/Atom}", "{http://www.youtube.com/xml/schemas/2015}"
TIMEOUT_SECONDS = 30
MAX_FEED_BYTES = 5_000_000


# --- 가. 조문 대조 ---


def claims_in_rules():
    """두 세금의 규칙 문서에서 「검증을 통과한 규칙」에 올라간 주장의 번호."""
    return [*tax.read_basis()[tax.FROM_CLAIM], *tax.read_basis(home.RULES_FILE)[tax.FROM_CLAIM]]


def cross_checked():
    """취득세 규칙 문서의 「저장소 밖 교차 확인 (사용자가 정함)」 표에 있는 주장의 번호."""
    return list(home.read_outside())


def check_articles(verdict_rows, in_rules, today, fetch=citations.fetch, outside=()):
    """올라간 주장과 교차 확인의 주장마다 원문 주소를 다시 받아 인용한 문장이 있는지 본다. 판정은 건드리지 않는다.

    outside 는 교차 확인의 주장이다. 그 가운데 판정 파일의 표시로 보아 처음부터 글자 대조가 되지 않던 주장은
    받아 보지 않고 "대조하지 못함"으로 적는다. 어느 주장이 그런지는 판정 파일의 기록으로 가린다.
    """
    rows = {row["번호"]: row for row in verdict_rows}
    found = []
    for number, kind in [*((number, IN_RULES) for number in in_rules), *((number, CROSS) for number in outside)]:
        row = rows.get(number)
        if row is None:
            found.append({"번호": number, "갈래": kind, "결과": NOT_CHECKED, "까닭": "판정 파일에 이 주장이 없다", "원문 주소": ""})
            continue
        if kind == CROSS and NEVER_MATCHED in row.get("표시", ""):
            found.append({"번호": number, "갈래": kind, "결과": NO_TEXT, "까닭": NEVER_MATCHED_NOTE, "원문 주소": row["원문 주소"]})
            continue
        failed = []  # 이 주장을 대조하는 동안 받지 못한 페이지. 인용 확인은 본문을 받지 못해도 "문장이 없다"고 답한다

        def watched(url, failed=failed):
            try:
                return fetch(url)
            except (OSError, ValueError) as error:
                failed.append(type(error).__name__)
                raise

        outcome = citations.check(row["원문 주소"], row["인용한 문장"], today.isoformat(), fetch=watched)
        reason = outcome["까닭"]
        if outcome["결과"] == verdicts.CITED:
            result = SAME
        elif reason == GONE and not failed:
            result = CHANGED  # 페이지를 다 받았는데 문장이 없다
        else:
            result = NOT_CHECKED
            if reason == GONE:  # 겉 틀은 받았는데 조문의 본문을 받지 못했다. 문장이 달라졌는지는 알 수 없다
                reason = f"{NOT_RECEIVED} ({', '.join(failed)})"
        found.append({"번호": number, "갈래": kind, "결과": result, "까닭": reason, "원문 주소": row["원문 주소"]})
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
    - "새 영상"은 첫 실행 뒤에 처음 본 영상 가운데 주장을 뽑을지 아직 정하지 않은 것이다.
      "정했다"고 표시하기 전에는(mark_decided) 다음 실행에서도 남는다. 표시한 것은 "정한 영상"으로 옮겨 적는다.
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
    decided = json.loads(json.dumps(state.get("정한 영상", [])))
    # 지난 실행에서 넘어온 것. 2026-12-10의 상태 파일에는 "처음 본 날"이 없어 그때 확인한 날로 채운다
    new = [{**one, "처음 본 날": one.get("처음 본 날", state.get("확인한 날", ""))} for one in state.get("새 영상", [])]
    known = {one["영상"] for one in new} | {one["영상"] for one in decided}
    for channel_id, channel in kept.items():
        if channel.get("첫 실행한 날") == day:
            continue
        for video, one in channel["본 영상"].items():
            if one["처음 본 날"] == day and video not in known:
                new.append({"채널": channel["이름"], "영상": video, "제목": one["제목"], "링크": one["링크"], "올라온 시각": one["올라온 시각"], "처음 본 날": day})
    new.sort(key=lambda one: one["올라온 시각"], reverse=True)
    return {"확인한 날": day, "채널": kept, "새 영상": new, "정한 영상": decided, "첫 실행인 채널": first, "확인 못 한 채널": failed}


def mark_decided(wanted, today, state_file=None, reports=None, way=None):
    """새 영상에 "주장을 뽑을지 정했다"고 표시한다. 표시한 영상은 할 일에서 빠진다. 그날 날짜의 주간 보고서를 새로 쓴다.

    way 는 무엇으로 정했는지다: "주장을 뽑는다"나 "주장을 뽑지 않는다". 둘 가운데 하나가 아니면 아무것도 고치지 않고 ValueError.

    wanted 는 영상 ID의 목록이거나 ["all"] 이다. 남아 있는 새 영상이 아닌 ID가 하나라도 있으면 아무것도 고치지 않고 ValueError.
    표시한 영상의 목록을 돌려준다.
    """
    if way not in (weekly_report.WAY_EXTRACT, weekly_report.WAY_SKIP):
        raise ValueError("무엇으로 정했는지 적어야 한다: 뽑는다 / 뽑지않는다")
    state_file, reports = Path(state_file or STATE_FILE), Path(reports or weekly_report.REPORTS)
    state = read_state(state_file)
    videos = state.get("영상", {})
    waiting = videos.get("새 영상", [])
    ids = [one["영상"] for one in waiting] if wanted == [ALL] else list(wanted)
    unknown = [video for video in ids if video not in {one["영상"] for one in waiting}]
    if unknown or not ids:
        raise ValueError("남아 있는 새 영상이 아니다: " + ", ".join(unknown) if unknown else "남아 있는 새 영상이 없다")
    done = [one for one in waiting if one["영상"] in ids]
    videos["새 영상"] = [one for one in waiting if one["영상"] not in ids]
    videos["정한 영상"] = videos.get("정한 영상", []) + [{**one, "정한 날": today.isoformat(), weekly_report.WAY: way} for one in done]
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (reports / (today.isoformat() + weekly_report.FILE_END)).write_text(weekly_report.render(today=today, weekly=state), encoding="utf-8")
    return done


# --- 다. 상태를 적고 보고서를 쓴다 ---


def read_state(path=None):
    return weekly_report.read_weekly_state(path or STATE_FILE)


def run(today, verdict_rows=None, in_rules=None, channels=None, page_fetch=citations.fetch, feed_fetch=fetch_feed, state_file=None, reports=None, outside=None):
    state_file, reports = Path(state_file or STATE_FILE), Path(reports or weekly_report.REPORTS)
    verdict_rows = weekly_report.read_verdicts() if verdict_rows is None else verdict_rows
    if outside is None:  # 올라간 주장을 따로 주었으면 교차 확인의 주장도 준 것만 본다
        outside = cross_checked() if in_rules is None else []
    in_rules = claims_in_rules() if in_rules is None else in_rules
    before = read_state(state_file)

    print("가. 조문 대조")
    articles = check_articles(verdict_rows, in_rules, today, fetch=page_fetch, outside=outside)
    same = [one for one in articles if one["결과"] == SAME]
    print(f"  규칙 문서에 올라간 주장 {len(in_rules)}개와 교차 확인의 주장 {len(outside)}개, 모두 {len(articles)}개 가운데 {len(same)}개가 그대로다.")
    for one in articles:
        if one["결과"] != SAME:
            print(f"  [{one['결과']}] 주장 {one['번호']}: {one['까닭']}")

    print("나. 새 영상 확인")
    videos = check_videos(before.get("영상", {}), today, channels, fetch=feed_fetch)
    if videos["첫 실행인 채널"]:
        print("  첫 실행인 채널 (지금 있는 영상을 이미 본 것으로만 적었다): " + ", ".join(videos["첫 실행인 채널"]))
    print(f"  주장을 뽑을지 정하지 않은 새 영상 {len(videos['새 영상'])}개.")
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


def main(arguments, today=None, state_file=None, reports=None):
    """명령으로 불렸을 때. 첫 칸이 decided 이면 새 영상에 표시하고, 아니면 주간 실행을 한다."""
    today = today or date.today()
    if arguments[:1] != [DECIDED]:
        try:
            day = date.fromisoformat(arguments[0]) if arguments else today
        except ValueError:
            sys.exit(USAGE)
        if len(arguments) > 1:
            sys.exit(USAGE)
        return run(day, state_file=state_file, reports=reports)
    rest = arguments[1:]
    try:
        today, rest = date.fromisoformat(rest[-1]), rest[:-1]
    except (IndexError, ValueError):
        pass
    waiting = read_state(state_file).get("영상", {}).get("새 영상", [])
    if not rest:
        print(f"주장을 뽑을지 정하지 않은 새 영상 {len(waiting)}개.")
        for one in waiting:
            print(f"  {one['영상']}  {one['채널']} / 올라온 시각 {one['올라온 시각']} / {one['링크']}")
        print("정했으면: scripts/weekly.sh decided 뽑는다 all  또는  scripts/weekly.sh decided 뽑지않는다 <영상 ID> …")
        return None
    if rest[0] not in WAYS or not rest[1:]:
        sys.exit("고치지 않았다. 무엇으로 정했는지와 어느 영상인지 적어야 한다: scripts/weekly.sh decided <뽑는다 | 뽑지않는다> <all | 영상 ID …>")
    way = WAYS[rest[0]]
    try:
        done = mark_decided(rest[1:], today, state_file, reports, way=way)
    except ValueError as problem:
        sys.exit(f"고치지 않았다. {problem} (쓰는 법: scripts/weekly.sh decided <뽑는다 | 뽑지않는다> <all | 영상 ID …>)")
    print(f"\"{way}\"로 정했다고 표시했다: {len(done)}개 ({today.isoformat()}). 남은 새 영상은 {len(waiting) - len(done)}개다.")
    print(f"썼다: {today.isoformat()}{weekly_report.FILE_END}")
    return done


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    main(sys.argv[1:])
