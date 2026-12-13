#!/usr/bin/env bash
# 주간 실행. 조문 대조 → 새 영상 확인 → 주간 보고서 쓰기를 차례로 한다. 모델을 부르지 않는다.
# 쓰는 법: scripts/weekly.sh [YYYY-MM-DD]   (날짜를 적지 않으면 오늘)
#          scripts/weekly.sh decided                                                (정하지 않은 새 영상을 본다)
#          scripts/weekly.sh decided <뽑는다 | 뽑지않는다> <all | 영상 ID …> [YYYY-MM-DD]   (새 영상에 무엇으로 정했는지 표시한다)
# 하는 일은 scripts/weekly.py 에 있다.
set -euo pipefail
cd "$(dirname "$0")/.."
# python3 가 없거나(Windows에는 이름만 있고 돌지 않는 빈 껍데기가 있을 수 있다) 돌지 않으면 조용히 끝나지 않고 말하고 끝난다.
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "" >/dev/null 2>&1; then
  echo "python3 명령이 없거나 돌지 않는다 (python3 not found or not working). 파이썬 3을 깔고 python3 라는 이름으로 돌 수 있게 한 뒤 다시 돌린다. 아무것도 하지 않았다." >&2
  exit 127
fi
exec python3 scripts/weekly.py "$@"
