"""총괄의 대기 항목이 쌓이는 자리.

판단 스크립트(orchestrator.py)가 낸 "주간 보고서 대기 항목"을 파일에 적어 둔다.
판단 스크립트를 돌리기만 해서는 쌓이지 않는다. 쌓으라는 옵션(--keep-pending)이나 환경 값
(MONEY_GUARD_KEEP_PENDING=1, scripts/ask.sh가 넣는다)이 있을 때만 쌓는다 (사용자가 정함, 2026-12-10).
주간 보고서를 쓰는 스크립트(weekly_report.py)가 이 파일을 읽는다.

- 가상 인물(wiki/sample-person/ 에 이름이 있는 사람)의 것만 저장소의 파일에 둔다.
- 그 밖의 사람이나 이름이 없는 질문의 것은 private/ 아래에 둔다. 그 폴더는 커밋되지 않는다.
- 같은 사람의 같은 항목은 한 번만 적는다. 처음 적힌 날을 남긴다.
- 끝난 항목은 지우지 않고 끝난 날을 적는다 (사용자가 정함, 2026-12-10). 끝난 항목은 주간 보고서의 할 일에서 빠진다.
- 끝난 항목과 같은 인물의 같은 항목이 다시 와도 새로 쌓지 않는다. 다시 열지는 정해지지 않았다.

쓰는 법: python3 scripts/pending_items.py                              (목록을 본다)
         python3 scripts/pending_items.py done <인물> [항목 글의 일부] [YYYY-MM-DD]
         (그 인물의 남아 있는 항목 하나에 끝난 날을 적는다. 날짜를 적지 않으면 오늘.
          그 인물의 남아 있는 항목이 둘 이상이면 항목 글의 일부를 적어 하나로 좁힌다)
"""

import json
import sys
from datetime import date
from pathlib import Path

import safe_write

ROOT = Path(__file__).resolve().parent.parent
PENDING_FILE = ROOT / "wiki" / "reports" / "orchestrator-pending.json"
PRIVATE_FILE = ROOT / "private" / "orchestrator-pending.json"
NOTE = "총괄의 판단 스크립트(scripts/orchestrator.py)가 낸 주간 보고서 대기 항목이 쌓이는 파일이다. 쌓으라는 옵션(--keep-pending)이나 환경 값(MONEY_GUARD_KEEP_PENDING=1, scripts/ask.sh가 넣는다)이 있을 때만 스크립트가 쓴다. 손으로 고치지 않는다. 가상 인물의 것만 있다."
DAY, PERSON, CASE, ITEM, ACTION = "날짜", "인물", "사례", "대기 항목", "행동"
# 대기 항목의 갈래 (2026-12-14). 총괄이 고른 행동을 받는 스크립트(choice_gate.py)와 묻는 명령(ask.py)이 적는다.
# 넘겨야 해서 넘긴 것, 조심스러운 선택, 다시 고르는 횟수의 끝, 금액 검사에 걸린 것을 이 칸으로 가른다. 그 전에 쌓인 항목에는 이 칸이 없다.
KIND = "갈래"
KIND_NOT_CHOSEN = "행동을 고르지 않음"  # 총괄이 행동을 고르지 않고 답을 써서 그 답을 내보내지 않았다 (ask.py)
# 넘겨야 해서 넘긴 것과 섞지 않고 따로 세는 갈래 (사용자가 정함, 2026-12-14). 글이 "세무사 확인 필요"로 시작해도 주간 보고서의 "[세무사 확인]"에 넣지 않는다.
# 앞의 둘은 choice_gate.KIND_END, ask.KIND_HELD 와 같은 글이다 (테스트가 본다).
KINDS_APART = ["다시 고르는 횟수의 끝", "금액 검사에 걸림", KIND_NOT_CHOSEN]
NO_KIND = "갈래 칸 없음"


def is_apart(one):
    return one.get(KIND) in KINDS_APART


def count_by_kind(items):
    """갈래마다 몇 건인지. 처음 나온 차례대로 [(갈래, 수)]."""
    counted = {}
    for one in items:
        name = one.get(KIND) or NO_KIND
        counted[name] = counted.get(name, 0) + 1
    return list(counted.items())
DONE_DAY = "끝난 날"  # 이 칸이 있으면 끝난 항목이다
USAGE = "쓰는 법: python3 scripts/pending_items.py [done <인물> [항목 글의 일부] [YYYY-MM-DD]]"


def read(path=None):
    path = Path(path or PENDING_FILE)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["항목"]


def _write(kept, path):
    safe_write.replace_text(path, json.dumps({"설명": NOTE, "항목": kept}, ensure_ascii=False, indent=2) + "\n")


def record(items, person, case, action, day, path=None, kind=None):
    """대기 항목들을 파일에 더한다. 이미 있는 (인물, 항목)은 다시 적지 않는다. 더한 개수를 돌려준다. kind 를 주면 갈래 칸에 적는다."""
    path = Path(path or PENDING_FILE)
    kept = read(path)
    known = {(one[PERSON], one[ITEM]) for one in kept}
    new = [{DAY: day.isoformat(), PERSON: person, CASE: case, ITEM: item, ACTION: action, **({KIND: kind} if kind else {})} for item in items if (person, item) not in known]
    if new:
        _write(kept + new, path)
    return len(new)


def is_done(one):
    return bool(one.get(DONE_DAY))


def mark_done(person, words="", day=None, path=None):
    """그 인물의 남아 있는 항목 하나에 끝난 날을 적는다. 지우지 않는다. 고친 항목을 돌려준다.

    맞는 항목이 없거나 둘 이상이면 아무것도 고치지 않고 ValueError.
    """
    path = Path(path or PENDING_FILE)
    kept = read(path)
    matches = [one for one in kept if one[PERSON] == person and not is_done(one) and words in one[ITEM]]
    if not matches:
        raise ValueError(f"'{person}'의 남아 있는 항목 가운데 맞는 것이 없다")
    if len(matches) > 1:
        raise ValueError(f"'{person}'의 남아 있는 항목이 {len(matches)}개다. 항목 글의 일부를 적어 하나로 좁힌다: " + " / ".join(one[ITEM] for one in matches))
    matches[0][DONE_DAY] = (day or date.today()).isoformat()
    _write(kept, path)
    return matches[0]


def main(arguments, path=None, today=None):
    path = Path(path or PENDING_FILE)
    if not arguments:
        for one in read(path):
            state = f"끝남 ({one[DONE_DAY]})" if is_done(one) else "남아 있음"
            kind = f", 갈래: {one[KIND]}" if one.get(KIND) else ""
            print(f"[{state}] {one[PERSON]}: {one[ITEM]} (처음 적힌 날 {one[DAY]}{kind})")
        still_open = [one for one in read(path) if not is_done(one)]
        if any(one.get(KIND) for one in still_open):
            print("남아 있는 항목의 갈래별 수: " + ", ".join(f"{name} {count}건" for name, count in count_by_kind(still_open)))
        return
    if arguments[0] != "done" or not 2 <= len(arguments) <= 4:
        sys.exit(USAGE)
    rest, day = arguments[1:], today
    try:
        day = date.fromisoformat(rest[-1])
        rest = rest[:-1]
    except ValueError:
        pass
    if not 1 <= len(rest) <= 2:
        sys.exit(USAGE)
    try:
        done = mark_done(rest[0], rest[1] if len(rest) == 2 else "", day, path)
    except ValueError as problem:
        sys.exit(f"고치지 않았다. {problem}")
    print(f"끝남으로 적었다: {done[PERSON]}: {done[ITEM]} (끝난 날 {done[DONE_DAY]})")


if __name__ == "__main__":
    import utf8

    utf8.use_utf8()
    main(sys.argv[1:])
