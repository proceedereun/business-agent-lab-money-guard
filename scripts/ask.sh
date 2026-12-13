#!/usr/bin/env bash
# 총괄을 부르는 명령 하나. 질문 하나를 넘기면 총괄의 답이 나온다.
# 쓰는 법: scripts/ask.sh "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
# 지금 로그인된 Claude Code를 쓴다. API 키를 쓰지 않는다. 하는 일은 scripts/ask.py 에 있다.
set -euo pipefail
cd "$(dirname "$0")/.."
# python3 가 없거나(Windows에는 이름만 있고 돌지 않는 빈 껍데기가 있을 수 있다) 돌지 않으면 조용히 끝나지 않고 말하고 끝난다.
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "" >/dev/null 2>&1; then
  echo "python3 명령이 없거나 돌지 않는다 (python3 not found or not working). 파이썬 3을 깔고 python3 라는 이름으로 돌 수 있게 한 뒤 다시 돌린다. 아무것도 하지 않았다." >&2
  exit 127
fi
exec python3 scripts/ask.py "$@"
