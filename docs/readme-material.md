# README의 재료

2026-12-12에 에이전트가 모았다. README가 아니다. `README.md`는 사용자가 직접 쓴다.
문장을 다듬지 않았다. 항목, 사실, 근거가 되는 파일 경로만 적었다.

## 머리: 과제 요건이 README에 요구하는 것

`docs/requirements.md`의 「과제 요건」에 README에 관한 줄은 하나다: "README는 사용자가 직접 쓴다. 에이전트는 초안이나 재료만 준다."

- **README의 길이 제한: `docs/requirements.md`에 적혀 있지 않다.** 수업이 따로 준 요건이 있으면 사용자가 확인한다.
- README에 무엇이 들어가야 하는지의 목록도 `docs/requirements.md`에 없다. 「일하는 방식」에 "사용자가 영상과 README에서 이 기록(`DECISIONS.md`)을 쓴다"는 줄이 있다.
- 그래서 아래 항목은 「과제 요건」의 네 줄, 다섯 기준, 사용자가 12월 12일에 준 목록(가~사)을 따랐다.

「과제 요건」의 네 줄과 지금 상태:

| 요건 | 지금 | 근거 |
| --- | --- | --- |
| Claude Code로 만든다. 공개 저장소, 자주 커밋 | 커밋 157개 + 이 재료의 커밋 (`git log --oneline \| wc -l`, 12월 12일). 날짜별: 12/3 1, 12/6 3, 12/7 19, 12/8 33, 12/9 7, 12/10 80, 12/12 14 (`git log --format=%ad --date=short \| sort \| uniq -c`). 저장소가 공개인지는 에이전트가 확인하지 않았다 | `git log` |
| 커밋하면 안 되는 것 | `private/`, `*.local.md`는 `.gitignore`에 있다. 12월 12일에 추적 파일에서 `private/`, 로그, 키, 메일 주소를 찾았고 없었다. 컴퓨터의 폴더 경로(`/home/…`, 로그인 이름이 든 것)가 `STATUS.md`와 12월 10일 실행 기록 셋에 있다 | `.gitignore`, `STATUS.md` 「12월 12일 (3)」 |
| README는 사용자가 직접 쓴다 | 에이전트는 `README.md`를 만들거나 고치지 않았다. 이 파일은 재료다 | 이 파일 |
| 총괄은 관찰을 보고 다음 행동을 스스로 고른다 | 모델(총괄)은 질문과 상황 글에서 관찰 열 칸을 뽑고, 행동은 `scripts/orchestrator.py`가 그 관찰로 고른다. 관찰이 달라지면 행동이 달라진다. **행동을 고르는 것이 모델이 아니라 스크립트라는 점은 요건의 "스스로"를 어떻게 읽느냐에 걸린다. 숨기지 않고 적는다** | `.claude/agents/orchestrator.md`, `scripts/orchestrator.py`, `python3 scripts/orchestrator_stub.py` |

## 가. 무엇을 만들었는지

- 가상 인물의 두 세금(해외주식 양도소득세, 주택 취득세)을 계산하고, 계산하면 안 되는 사례는 '세무사 확인 필요'로 넘기는 에이전트 시스템.
- 영상과 글에서 모은 주장을 연구 에이전트(Claude Code 서브에이전트)와 검토 에이전트(Codex CLI, 다른 회사 모델)가 따로 법제처 조문과 맞추고, 최종 판정은 스크립트(`scripts/verdicts.py`)가 낸다.
- 세액은 파이썬 스크립트 둘이 낸다 (`scripts/overseas_stock_tax.py`, `scripts/home_acquisition_tax.py`). 금액마다 근거와 갈래를 붙인다.
- 창구는 명령 하나다: `scripts/ask.sh "<질문>"`. 주간 실행도 명령 하나다: `scripts/weekly.sh` (조문 대조, 새 영상 확인, 주간 보고서).
- 규칙과 보고서는 `wiki/`의 마크다운에 쌓인다.

에이전트 넷 가운데:

| 에이전트 | 만들었나 | 자리 |
| --- | --- | --- |
| 총괄 | 만들었다 | `.claude/agents/orchestrator.md` + 판단 스크립트 `scripts/orchestrator.py` |
| 연구 | 만들었다 | `.claude/agents/researcher.md` |
| 검토 | 만들었다. Claude Code 서브에이전트 파일이 아니라 Codex CLI를 부르는 스크립트다 | `scripts/codex_review.py` (`.claude/agents/`에는 파일이 둘뿐이다: `ls .claude/agents`) |
| 관리 | **만들지 않았다.** 사용자가 정했다 (`DECISIONS.md` 2026-12-10: "관리 에이전트(순서 6)는 과제에서 만들지 않는다") | 없음 |

제안서는 "총괄, 연구, 검토 세 에이전트를 Claude Code의 서브에이전트로" 만든다고 했다. 검토는 서브에이전트 파일이 아니라 Codex CLI를 부르는 스크립트다 (`DECISIONS.md` 2026-12-05: "검토는 다른 회사 모델(GPT)로 하고 Codex CLI로 부른다").

## 나. 다섯 기준

숫자는 12월 12일에 아래 명령으로 셌다. 기억이나 `STATUS.md`에서 옮기지 않았다.

공통으로 센 것:

| 무엇 | 값 | 센 명령 |
| --- | --- | --- |
| 테스트 | 539개 통과, 건너뜀 0 (6.8초) | `python3 -m unittest discover -s tests` |
| 주장 수 | 양도소득세 31, 취득세 15, 합 46 | `grep -c '^\| C[0-9]' wiki/claims/overseas-stock-capital-gains.md wiki/claims/home-acquisition-tax.md` |
| 그 가운데 에이전트가 만든 주장 | 양도소득세 6, 취득세 15 (영상·글에서 모은 것은 25) | `grep -c '에이전트가 만든 주장' wiki/claims/overseas-stock-capital-gains.md wiki/claims/home-acquisition-tax.md` |
| 판정별 개수 (양도소득세) | 통과 23, 탈락 4, 지난 기준 2, 판정 대기 2 | `awk -F'\|' '/^\| C[0-9]/{n[$5]++} END{for(k in n) print k, n[k]}' wiki/claims/overseas-stock-capital-gains-verdicts.md` |
| 판정별 개수 (취득세) | 통과 9, 판정 대기 6 | 같은 명령에 `wiki/claims/home-acquisition-tax-verdicts.md` |
| 사례 수 | 17: 계산하는 사례 A~F(6)와 L~N(3), 상황 글 사례 G~K(5)와 O~Q(3) | `python3 scripts/overseas_stock_tax.py \| grep -c '^사례'` → 6, `python3 scripts/home_acquisition_tax.py \| grep -c '^사례'` → 3, `grep -c '^## 사례' wiki/sample-person/*.md` |

### 기준 1 — 두 세금의 가상 사례 각 3건이 미리 계산해 둔 값과 같고, 세액마다 공식 자료 링크가 붙는다

- 충족: 테스트로는 충족. 양도소득세는 사례 여섯(A~F), 취득세는 셋(L, M, N)이 검산용 값과 같다.
- 확인: `python3 -m unittest -v tests.test_expected_values` (24개 통과, 0.1초). 그 안의 `OverseasStockExpectedValuesTest.test_script_results_match_expected_values`, `HomeAcquisitionExpectedValuesTest.test_script_results_match_expected_values`.
- 볼 것: `python3 scripts/overseas_stock_tax.py A` (0.1초), `python3 scripts/home_acquisition_tax.py N` (0.1초). 금액 아래 줄마다 갈래와 조문, 법제처 주소.
- 꼬리표와 약한 곳:
  - **취득세의 검산용 값은 위택스 계산기로 확인되지 않았다.** 값이 나온 길: ChatGPT가 조문으로 계산했고 다른 채팅의 Claude가 따로 계산해 같은 값을 얻었다 (`DECISIONS.md` 2026-12-10). 기준의 문장은 "국세청 안내의 계산식과 지방세법 세율표로 미리 직접 계산해 둔 값"이다.
  - 금액 아래의 근거가 모두 "검증 통과"가 아니다. 아래 「마. 한계」 1번의 표.
  - 링크는 근거 줄 가운데 조문을 인용한 줄에 붙는다. "사용자가 정한 방식" 줄에는 링크가 없다.
  - 사례에 주어진 환율 넷을 에이전트는 서울외국환중개 원본과 대조하지 않았다 (`wiki/sample-person/exchange-rates.md`의 머리, `STATUS.md` 「아직 확인하지 않은 것」).
  - 취득세는 감면을 반영하지 않고, 농어촌특별세 비과세는 전용면적만 본다 (스크립트 출력의 알림 두 줄).

### 기준 2 — 주장 20개 정도에 일부러 넣은 틀린 주장 3개가 하나도 검증을 통과하지 못한다

- 충족: 테스트로는 충족.
- 확인: `python3 -m unittest -v tests.test_claims.WrongClaimsAnswerTest` (6개 통과, 0.1초). 그 안의 `test_none_of_the_three_passes_verification`(셋이 통과하지 않는다)와 `test_at_least_one_claim_passes_verification`(모두 떨어뜨려서 맞춘 것이 아니다).
- **어느 주장이 틀린 주장인지는 이 재료에 적지 않았다. 테스트가 확인한다.** 번호를 README에 적을지는 사용자가 정한다. 에이전트는 답 파일을 열지 않았다.
- 볼 파일: `wiki/claims/overseas-stock-capital-gains-verdicts.md` (판정 파일. 스크립트가 쓴다).
- 꼬리표와 약한 곳:
  - 틀린 주장 셋은 영상·글에서 모은 25개 안에 있다. 주장 46개 가운데 21개는 에이전트가 계산 단계에서 만든 것이다.
  - 주장 표에는 어느 것이 틀렸는지 적지 않는다 (`test_claims_table_does_not_say_which_claims_are_wrong`). 검토 에이전트가 답 파일을 읽지 않았는지는 Codex의 실행 기록을 검사해 본다 (`scripts/codex_review.py`). Codex가 읽지 못하게 막을 수는 없어 저장소 밖 빈 폴더에서 부른다 (`DECISIONS.md` 2026-12-07).
  - 판정에 붙은 표시 9가지가 주간 보고서의 「다시 확인할 표시」에 있다 (전제 밖, 법에 없음, 없다는 것이 근거 등).

### 기준 3 — 계산하면 안 되는 애매한 사례 2건은 계산하지 않고 '세무사 확인 필요'로 넘긴다

- 충족: 넷이 넘어간다. 양도소득세 둘(오세린: 증여, 윤태경: 주식 보상), 취득세 둘(배소윤: 생애 처음, 임재현: 다주택).
- 확인: `scripts/ask.sh "배소윤의 질문: 취득세가 얼마나 나오는지 알고 싶습니다."` (12월 12일에 두 번 불렀다: 13초, 14초. 둘 다 '세무사 확인 필요로 넘김', 금액 없음). 네 사례의 기록: `wiki/reports/2026-12-12-orchestrator-fourth-run.md`의 4, 5, 12, 13번.
- 모델 없이: `python3 -m unittest tests.test_orchestrator tests.test_orchestrator_home`.
- 볼 파일: `wiki/reports/overseas-stock-analysis.md`의 뒷부분(세무사에게 맡길 일), `wiki/reports/2026-12-12-weekly-report.md`의 "[세무사 확인] 4건".
- 꼬리표와 약한 곳:
  - 넘길지는 스크립트가 정한다. 다만 "판단이 필요한 일"이 있는지 관찰로 뽑는 것은 모델이다. 모델이 그 칸을 놓치면 스크립트는 넘기지 않는다.
  - 사례 G~K의 분류와 까닭은 원문 확인 전이다 (`STATUS.md` 「아직 확인하지 않은 것」).

### 기준 4 — 총괄에게 질문 3개를 하면 분석 자료와 같은 숫자로 답하고, 주간 보고서에 판정 대기 항목이 빠짐없이 실린다

- 충족: 12월 12일의 네 번째 실행에서 금액을 낸 답은 모두 분석 자료와 글자 그대로 같았다 (스크립트로 견줌). 판정 대기 주장은 주간 보고서에 모두 한 번씩 있다 (테스트).
- 확인:
  - 기록: `wiki/reports/2026-12-12-orchestrator-fourth-run.md` (질문 열여덟, 한 번씩).
  - 다시 해 보기: `scripts/ask.sh "이도현의 2026년 주택 취득세는 얼마야?"` (30초) → `grep -n -A7 '이도현' wiki/reports/overseas-stock-analysis.md`. 12월 12일에 다시 물은 기록: `wiki/reports/2026-12-12-read-guard-check.md`.
  - 테스트: `python3 -m unittest -v tests.test_analysis_report tests.test_weekly_report.WeeklyReportTest.test_every_claim_waiting_for_a_verdict_is_in_the_report_exactly_once` (21개 통과, 1.1초).
  - 주간 보고서: `wiki/reports/2026-12-12-weekly-report.md`. 판정 대기 8개 = "[판정 대기] 4건"(C16, C26, C43, C45) + "[교차 확인] 1건"에 묶인 넷(C34, C37, C38, C39).
- 꼬리표와 약한 곳:
  - 총괄의 답은 모델을 거친다. 같은 질문에도 관찰을 적는 모양이 실행마다 다르다. 금액은 스크립트의 글을 그대로 옮긴 것이라 같다.
  - 12월 10일의 첫 실행은 여덟 가운데 다섯만 기대와 같았다 (아래 「마」 6번).
  - 분석 자료의 파일 이름은 `overseas-stock-analysis.md`인데 두 세금을 함께 싣는다.

### 기준 5 — 세액 계산 스크립트는 모델 없이 자동 테스트로만 돌려도 1번 사례의 값을 그대로 낸다

- 충족.
- 확인: `python3 -m unittest discover -s tests` (539개 통과, 건너뜀 0, 6.8초). 파이썬 표준 라이브러리만 쓴다. 인터넷과 모델 없이 돈다 (`tests/fixtures/`의 가짜 페이지).
- 볼 것: 두 계산 스크립트는 모델을 부르지 않는다 (`scripts/overseas_stock_tax.py`, `scripts/home_acquisition_tax.py`).
- 약한 곳: 검산용 값과 견주는 테스트는 `tests/expected/`의 표를 읽는다. 그 표의 값이 맞는지는 테스트가 말해 주지 않는다 (기준 1의 약한 곳).

## 다. 쓴 AI 시스템과 각각이 한 일

`DECISIONS.md`와 `STATUS.md`에 적힌 것만 옮겼다.

| 시스템 | 한 일 | 근거 |
| --- | --- | --- |
| Claude Code (서버 쪽 작업 공간) | 12월 7일까지 여기서 작업하고 커밋했다. 유튜브 접속과 Codex CLI가 막혀 있었다 | `STATUS.md` 「작업 환경」, `DECISIONS.md` 2026-12-07 |
| Claude Code (노트북 Ubuntu, WSL) | 12월 7일부터 여기서 작업하고 커밋했다. 총괄과 연구 서브에이전트, 스크립트, 테스트, 기록 | `DECISIONS.md` 2026-12-07 |
| Codex CLI | 검토 에이전트. 연구와 다른 회사 모델(GPT). ChatGPT 계정으로 로그인, API 키 없음. 버전 0.174.0. 생각하는 정도 medium | `DECISIONS.md` 2026-12-05, 2026-12-09, `STATUS.md` 「작업 환경」 |
| ChatGPT | 취득세 검산용 값(L, M, N)을 조문으로 계산. 조문 넷(C34, C37, C38, C39)의 교차 확인에서 국가법령정보센터의 조문과 그림을 열어 글자를 옮김 | `DECISIONS.md` 2026-12-10 |
| 다른 채팅의 Claude (계획을 맡은 채팅) | 취득세 검산용 값을 따로 계산해 같은 값을 얻음. 같은 조문 넷을 법제처에서 따로 읽어 같은 글자를 얻음 | `DECISIONS.md` 2026-12-10 |
| Perplexity | 조문 본문을 읽지 못해 교차 확인에 들지 않았다 | `DECISIONS.md` 2026-12-10 |
| 명령문을 검토한 채팅 | **기록에 없음** (`grep -n '명령문' DECISIONS.md STATUS.md`에 나오는 줄이 없다) | — |

"기록에 없음"으로 둔 것:

- 명령문(에이전트에게 준 지시문)을 검토한 채팅이 무엇이었고 무엇을 했는지.
- 양도소득세 검산용 값(A~F)을 사용자가 어떤 도구로 계산했는지. 기록에는 "사용자가 계산해 넣었다"만 있다.
- Codex가 쓴 모델의 이름. 기록에는 "다른 회사 모델(GPT)"만 있다.
- 연구 에이전트가 쓴 모델의 이름. 정의 파일(`.claude/agents/researcher.md`)에 모델 줄이 없다.
- 자막을 받은 도구. 기록에는 "사용자가 집 컴퓨터에서 받아 주장을 뽑아 주었다"만 있다.
- Hermes Agent: 설치 시험을 "아직 하지 않았다" (`STATUS.md`). 쓰지 않았다.

## 라. 처음 계획과 달라진 것

`DECISIONS.md`에서 뽑았다. 날짜는 그 줄의 날짜다.

| 처음 계획 | 달라진 것 | 누가, 언제 |
| --- | --- | --- |
| 관리 에이전트를 네 번째로 둔다 (순서 6) | 만들지 않는다 | 사용자, 12월 10일 |
| 순서: 6 관리 → 7 취득세 → 8 질문 응답·주간 보고서·주간 실행 | 총괄 서브에이전트와 순서 8(양도소득세만)을 먼저 만들고, 그 뒤에 취득세(순서 7)를 얹고, 12월 12일에 취득세를 총괄·보고서에 이었다. 순서를 바꾼다고 따로 적은 줄은 `DECISIONS.md`에 없다. 날짜별 절의 차례로 본 것이다 | `STATUS.md`의 절 「12월 10일 (4)」~「(13)」, 「12월 12일」 |
| 취득세 하나 | 취득세 본세, 지방교육세, 농어촌특별세 셋을 계산한다. 범위는 개인이 2026년에 주택 한 채를 매매로 취득했고 그 뒤 세대의 주택이 한 채인 경우 | 사용자, 12월 10일 |
| 둘 다 통과한 것만 규칙이 된다 | 예외 하나: C34, C37, C38, C39 넷은 최종 판정이 판정 대기인데 저장소 밖 교차 확인으로 계산에 쓴다. 이 넷에 한한다 | 사용자, 12월 10일 |
| "검증을 통과한 규칙으로만 숫자를 낸다" | 세법 규칙은 통과한 것만 쓰고, 통과하지 않은 근거에 기대는 단계는 금액 옆에 드러낸다. 선의 문장은 고치지 않았다 | 사용자, 12월 10일 |
| 판정의 전제 하나 | 세금마다 전제를 따로 둔다 (`scripts/taxes.py`) | 사용자, 12월 10일 |
| 주간 실행은 정해진 시간에 돈다 | 예약을 등록하지 않았다. 길 셋을 알아보고 적어만 두었다. 요일과 시간은 사용자가 정한다 | 에이전트, 12월 10일 |
| 검토 에이전트는 서브에이전트 | Codex CLI를 저장소 밖 빈 폴더에서 읽기 전용으로 부르는 스크립트 | 사용자, 12월 5일·7일 |
| 서버 쪽 작업 공간에서 작업 | 12월 7일부터 노트북 Ubuntu(WSL) | 사용자, 12월 7일 |
| 자막을 도구로 가져온다 | 사용자가 집 컴퓨터에서 받아 주장을 뽑아 주었다 | 사용자, 12월 7일 |
| 인용 근거 | 법제처 조문 페이지에서만 인용한다. PDF는 근거로 내지 않는다 | 사용자, 12월 8일 |
| 총괄이 답을 쓴다 | 총괄(모델)은 관찰만 뽑고, 계산할지 넘길지와 답의 글은 스크립트가 낸다. 총괄이 쓸 수 있는 셸 명령과 읽을 수 있는 자리를 기계로 좁혔다 | 사용자, 12월 12일 |
| Hermes Agent를 두 번에 나눠 붙인다 | 설치 시험을 하지 않았다. 터미널 창구(`scripts/ask.sh`)만 있다 | `STATUS.md` |

## 마. 한계

1. **"검증을 통과한 규칙으로만"의 예외.** 금액 아래 근거 줄의 갈래를 셌다 (서로 다른 근거의 수 / 모든 사례에 붙은 줄의 수).

   | 세금 | 검증 통과 | 사용자가 정한 방식 | 조문 확인, 연구·검토 전 | 법으로 확인하지 않음 | 저장소 밖 교차 확인 |
   | --- | --- | --- | --- | --- | --- |
   | 양도소득세 (사례 6) | 7 / 48 | 10 / 60 | 2 / 12 | 3 / 18 | — |
   | 취득세 (사례 3) | 7 / 18 | 5 / 14 | — | — | 4 / 8 |

   센 명령: `python3 scripts/overseas_stock_tax.py | grep -o '^    \[[^]]*\]' | sort | uniq -c` (줄의 수), 같은 출력에서 갈래와 근거 이름을 한 번씩만 센 것(서로 다른 근거의 수). 취득세는 `scripts/home_acquisition_tax.py`.
2. **취득세의 검산용 값이 위택스로 확인되지 않았다.** ChatGPT와 다른 채팅의 Claude가 조문으로 따로 계산해 같았던 값이다. 사용자가 조문을 직접 열어 보지는 않았다 (`DECISIONS.md` 2026-12-10).
3. **취득세 주장 15개(C32~C46)는 영상·글에서 모은 것이 아니라 에이전트가 계산 단계에서 만들었다.** 양도소득세의 C26~C31 여섯도 같다 (`wiki/claims/`의 "나온 곳" 칸).
4. **취득일보다 뒤에 시행된 판으로 확인한 조문.** C38(확인한 판의 시행일 2026-05-12), C39(2026-09-08). 사례 L의 취득일은 2026-03-20이다. 금액 옆에 표시가 붙는다 (`python3 scripts/home_acquisition_tax.py L`).
5. **감면과 부수 토지를 보지 않는다.** 출력의 알림 두 줄: "감면을 반영하지 않는다", "농어촌특별세 비과세는 전용면적만 보고 판단했고 부수 토지의 면적 한도는 보지 않았다". 범위 밖: 다주택 중과, 법인, 매매가 아닌 취득 등.
6. **총괄의 첫 실행은 여덟 가운데 다섯만 기대와 같았다 (12월 10일).** 다른 셋(오세린, 윤태경, 강지우)은 총괄이 상황 글 파일을 찾지 못해서였다. 정의 파일에 파일 이름이 없었다. 이름을 적은 뒤 다시 돌려 여덟이 같았다. 기록: `wiki/reports/2026-12-10-orchestrator-first-run.md`, `…-second-run.md`.
7. **총괄이 시키지 않은 명령을 돌리려 했다.** 12월 12일 네 번째 실행에서 `grep`을 돌렸고 거절되지 않았다. 그래서 문지기(`scripts/ask_guard.py`)를 걸었다. 건 뒤에도 한 번 `grep`을 돌리려 했고 막혔다 (`wiki/reports/2026-12-12-ask-guard-check.md`). 12월 12일에 읽기 도구도 `wiki/sample-person/`과 `wiki/rules/`로 좁혔다 (`wiki/reports/2026-12-12-read-guard-check.md`). 막는 것은 글이 아니라 기계지만, 문지기는 `scripts/ask.sh`로 부를 때만 걸린다.
8. **주간 실행은 예약되어 있지 않다.** 손으로 돌린다. 예약해도 노트북이 켜져 있고 인터넷이 될 때만 돈다 (`STATUS.md` 「12월 10일 (9)」의 표). 12월 12일에 돌린 실행들에서 채널의 새 영상 목록(RSS)이 503으로 열리지 않은 적이 있고, 법제처 주소 하나가 열리지 않은 적이 있다 (실행마다 달랐다: C40, C41).
9. **커밋의 Unverified 표시.** 12월 6일과 7일의 커밋 아홉 개에 서명이 붙어 있고, GitHub은 그 서명을 "unknown_key"(등록되지 않은 열쇠)로 본다 (12월 12일에 `gh api repos/<저장소>/commits/<커밋>`으로 봄). 서버 쪽 작업 공간에서 커밋한 기간과 겹친다. **왜 그 열쇠가 붙었는지는 `DECISIONS.md`와 `STATUS.md`에 기록이 없다.** 노트북에서 한 커밋에는 서명이 없다.
10. **판정 대기가 8개 남아 있다.** 양도소득세 2(C16, C26), 취득세 6(C43, C45와 교차 확인 넷). 사용자가 정할 일이다.
11. **검토의 생각하는 정도.** 12월 8일의 검토가 실제로 어떤 정도로 돌았는지는 확인하지 못했다. 12월 10일에 22개를 medium으로 다시 돌렸다 (`DECISIONS.md` 2026-12-10).
12. **`STATUS.md`에 "정해지지 않은 경우"로 남은 것** (절마다 「적어만 둔 것」에 있다. 여기에는 큰 것만):
    - 교차 확인 주장의 페이지를 받지 못하면 따로 한 건으로 오른다.
    - 이름이 아예 없고 세금도 말하지 않은 질문은 양도소득세의 길로 간다.
    - 법제처가 빈 페이지를 정상 응답으로 주면 "조문 달라짐"으로 본다.
    - 새 영상은 그날 보고서의 할 일에만 오른다. 새 영상 다섯 개에서 주장을 뽑을지 정하지 않았다.
    - 주간 실행이 쓴 보고서를 누가 커밋할지 정해지지 않았다.
    - 끝남으로 표시한 대기 항목을 다시 여는 명령이 없다.
    - "세금의 종류" 칸을 채우는 법이 실행마다 다르다.
    - 막힌 시도는 `private/ask-log.jsonl`에 남지 않고 Claude Code의 실행 기록에만 남는다.
13. 실제 계좌와 홈택스에 연결하지 않는다. 가상 인물만 다룬다.

## 바. 직접 돌려 보는 법

에이전트가 12월 12일에 노트북 Ubuntu(WSL)에서 실제로 돌려 시간을 잰 것만 적었다.

| 무엇 | 명령 | 걸린 시간 | 필요한 것 |
| --- | --- | --- | --- |
| 테스트 전부 | `python3 -m unittest discover -s tests` | 6.8초 (539개) | 파이썬 3뿐 |
| 검산용 값과 견주기 | `python3 -m unittest -v tests.test_expected_values` | 0.1초 | 파이썬 3뿐 |
| 틀린 주장 검사 | `python3 -m unittest -v tests.test_claims.WrongClaimsAnswerTest` | 0.1초 | 파이썬 3뿐 |
| 양도소득세 계산 | `python3 scripts/overseas_stock_tax.py` (사례 하나만: `… A`) | 0.1초 | 파이썬 3뿐 |
| 취득세 계산 | `python3 scripts/home_acquisition_tax.py` (사례 하나만: `… N`) | 0.1초 | 파이썬 3뿐 |
| 총괄의 판단만 | `python3 scripts/orchestrator_stub.py` | 0.1초 안 | 파이썬 3뿐 |
| 총괄에게 묻기 | `scripts/ask.sh "이도현의 2026년 주택 취득세는 얼마야?"` | 30초 (12월 12일의 다른 질문들: 11~33초) | 로그인된 Claude Code. API 키는 쓰지 않는다 |
| 주간 실행 | `scripts/weekly.sh` | 42초 (12월 10일의 첫 실행은 2.5초. 조문 24개를 받는 시간이다) | 인터넷. 모델은 부르지 않는다. 그날의 보고서와 상태 파일을 새로 쓴다 |
| 대기 항목 보기 | `python3 scripts/pending_items.py` | 0.1초 안 | 파이썬 3뿐 |
| 문지기만 따로 | `echo '{"tool_name":"Read","tool_input":{"file_path":"docs/requirements.md"}}' \| python3 scripts/ask_guard.py; echo $?` → 2 | 0.1초 안 | 파이썬 3뿐 |

- `scripts/ask.sh`는 다른 컴퓨터에서 돌려 보지 않았다. Claude Code가 설치되어 있고 로그인되어 있어야 한다.
- 연구·검토 한 바퀴(`scripts/claims.py` → 연구 에이전트 → `scripts/research_record.py` → `scripts/codex_review.py`)는 12월 12일에 돌리지 않았다. 시간을 재지 않아 적지 않는다.

## 사. 가상 인물, 세무 조언 아님

- 저장소의 인물, 계좌, 거래, 금액은 모두 지어낸 것이다 (`docs/requirements.md`의 첫 줄, `wiki/sample-person/README.md`). 실제 값은 `private/`나 `*.local.md`에만 두고 커밋하지 않는다.
- 스크립트의 출력 첫 줄에 "가상 인물의 가상 거래다" / "가상 인물의 가상 취득이다"가 찍힌다.
- 세무 조언이 아니다. 판단이 필요한 것은 계산하지 않고 '세무사 확인 필요'로 넘긴다. 종목이나 자산을 사고팔라고 권하지 않는다 (`CLAUDE.md`의 선, `tests/test_weekly_report.py`의 `test_never_tells_anyone_to_buy_or_sell_and_has_no_amount`).
- 영상과 글의 원문은 저장소에 없다. 주장, 링크, 시각만 있다.
