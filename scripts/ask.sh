#!/usr/bin/env bash
# 총괄을 부르는 명령 하나. 질문 하나를 넘기면 총괄의 답이 나온다.
# 쓰는 법: scripts/ask.sh "김하늘의 2026년 해외주식 양도소득세는 얼마야?"
# 지금 로그인된 Claude Code를 쓴다. API 키를 쓰지 않는다. 하는 일은 scripts/ask.py 에 있다.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 scripts/ask.py "$@"
