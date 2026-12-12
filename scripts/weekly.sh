#!/usr/bin/env bash
# 주간 실행. 조문 대조 → 새 영상 확인 → 주간 보고서 쓰기를 차례로 한다. 모델을 부르지 않는다.
# 쓰는 법: scripts/weekly.sh [YYYY-MM-DD]   (날짜를 적지 않으면 오늘)
#          scripts/weekly.sh decided                                                (정하지 않은 새 영상을 본다)
#          scripts/weekly.sh decided <뽑는다 | 뽑지않는다> <all | 영상 ID …> [YYYY-MM-DD]   (새 영상에 무엇으로 정했는지 표시한다)
# 하는 일은 scripts/weekly.py 에 있다.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 scripts/weekly.py "$@"
