# 검산용 값 — 해외주식 양도소득세 (2026년 거래)

사례는 모두 지어낸 가상 인물의 가상 거래다. 실제 거래나 실제 금액을 적지 않는다.

이 표는 사용자가 정해 넣는다. 에이전트는 값을 만들거나 고치지 않는다.
A·B·D는 사용자가 계산기로 직접 검산했다. C·E·F는 같은 식으로 계산한 값이고 계산기 검산은 아직이다.
계산 규칙은 `wiki/rules/overseas-stock-capital-gains.md`, 환율은 `wiki/sample-person/exchange-rates.md`에 있다.
사례 D는 산출세액이 0원이라 세액으로는 선입선출을 가릴 수 없다. D는 양도소득금액이 맞는지로 검사한다.
사례 구성은 `docs/requirements.md`의 「양도소득세 사례 구성」을 따른다. A·B·D가 먼저다.
한 줄의 세 값과 링크가 모두 채워진 사례만 검사하고, 비어 있는 사례는 테스트가 '건너뜀'으로 나온다.

| 사례 | 인물 | 양도소득금액 (원) | 과세표준 (원) | 산출세액 (원) | 계산에 쓴 공식 자료 링크 | 계산한 날 |
| --- | --- | --- | --- | --- | --- | --- |
| A | 김하늘 | 4,540,740 | 2,040,740 | 408,148 | https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=300000000001047678&fleSn=923559 | 2026-12-07 |
| B | 이도윤 | 3,318,777 | 818,777 | 163,755.4 | https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=300000000001047678&fleSn=923559 | 2026-12-07 |
| C | 박서연 | 1,309,798 | 0 | 0 | https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=300000000001047678&fleSn=923559 | 2026-12-07 |
| D | 정민재 | 2,369,570 | 0 | 0 | https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=300000000001047678&fleSn=923559 | 2026-12-07 |
| E | 최유나 | -2,247,784 | 0 | 0 | https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=300000000001047678&fleSn=923559 | 2026-12-07 |
| F | 한지호 | 3,281,204 | 781,204 | 156,240.8 | https://taxlaw.nts.go.kr/downloadPDFFile.do?fleId=300000000001047678&fleSn=923559 | 2026-12-07 |
