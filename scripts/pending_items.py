"""총괄의 대기 항목이 쌓이는 자리.

판단 스크립트(orchestrator.py)가 낸 "주간 보고서 대기 항목"을 파일에 적어 둔다.
판단 스크립트를 돌리기만 해서는 쌓이지 않는다. 쌓으라는 옵션(--keep-pending)을 줄 때만 쌓는다 (사용자가 정함, 2026-12-10).
주간 보고서를 쓰는 스크립트(weekly_report.py)가 이 파일을 읽는다.

- 가상 인물(wiki/sample-person/ 에 이름이 있는 사람)의 것만 저장소의 파일에 둔다.
- 그 밖의 사람이나 이름이 없는 질문의 것은 private/ 아래에 둔다. 그 폴더는 커밋되지 않는다.
- 같은 사람의 같은 항목은 한 번만 적는다. 처음 적힌 날을 남긴다.
- 끝난 항목을 지우는 방법은 아직 정해지지 않았다. 이 코드는 지우지 않는다.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PENDING_FILE = ROOT / "wiki" / "reports" / "orchestrator-pending.json"
PRIVATE_FILE = ROOT / "private" / "orchestrator-pending.json"
NOTE = "총괄의 판단 스크립트(scripts/orchestrator.py)가 낸 주간 보고서 대기 항목이 쌓이는 파일이다. 쌓으라는 옵션(--keep-pending)을 줄 때만 스크립트가 쓴다. 손으로 고치지 않는다. 가상 인물의 것만 있다."
DAY, PERSON, CASE, ITEM, ACTION = "날짜", "인물", "사례", "대기 항목", "행동"


def read(path=None):
    path = Path(path or PENDING_FILE)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["항목"]


def record(items, person, case, action, day, path=None):
    """대기 항목들을 파일에 더한다. 이미 있는 (인물, 항목)은 다시 적지 않는다. 더한 개수를 돌려준다."""
    path = Path(path or PENDING_FILE)
    kept = read(path)
    known = {(one[PERSON], one[ITEM]) for one in kept}
    new = [{DAY: day.isoformat(), PERSON: person, CASE: case, ITEM: item, ACTION: action} for item in items if (person, item) not in known]
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"설명": NOTE, "항목": kept + new}, ensure_ascii=False, indent=2)
        path.write_text(text + "\n", encoding="utf-8")
    return len(new)
