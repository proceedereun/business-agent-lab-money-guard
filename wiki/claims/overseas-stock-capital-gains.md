# 모아 둔 주장 — 해외주식 양도소득세

영상에서 뽑은 주장이다. 연구·검토 에이전트가 공식 자료와 맞춘 결과는 판정 파일(`overseas-stock-capital-gains-verdicts.md`)에 있다.
이 파일의 주장을 근거로 숫자를 내지 않는다. 검증을 통과하고 문턱을 넘은 것만 `wiki/rules/`의 규칙이 된다.
'검증 상태' 칸은 판정 파일의 최종 판정이다. `scripts/rule_document.py`가 채운다. 손으로 고치지 않는다.

- 주장은 사용자가 자막을 받아 뽑아 주었다 (2026-12-07). 에이전트는 겹치는 주장을 묶고 표로 옮겼다. 영상을 직접 보지는 않았다.
- 영상의 원문은 싣지 않는다. 주장, 링크, 시각만 남긴다.
- 시각은 30초 단위로 묶은 것이다. 그 시각부터 30초 안에 나온다.
- '메모' 칸의 "불분명"은 자동 자막이 깨져 뜻을 확신하지 못한 것이다. 사용자가 붙였다.
- C25는 영상에서 나온 것이 아니라 사용자가 넣은 주장이다.
- C26~C31은 영상에서 나온 것이 아니다. 계산 스크립트가 쓰는 조문(규칙 문서 「법이 정한 것」의 다섯과 국세 세율)을 에이전트가 주장으로 만든 것이다 (2026-12-10).

## 영상

| 영상 | 제목 | 올린 때 (2026-12-07 기준) | 링크 |
| --- | --- | --- | --- |
| 1 | 미국주식, 해외주식 양도소득세 신고하세요 | 4년 전 | https://www.youtube.com/watch?v=IJ3k065b7W0 |
| 2 | 미국 주식 세금 2억이요? 1년 기다리면 0원 | 11개월 전 | https://www.youtube.com/watch?v=i4_ponIAPI4 |
| 3 | 올해까지만 가능한 미국주식 세금 0원 비법 | 2년 전 | https://www.youtube.com/watch?v=bbsevC3Ap_Y |
| 4 | 미국 주식으로 10억 벌고 세금 안 내는 법 | 1년 전 | https://www.youtube.com/watch?v=zWXHx2K154Y |
| 6 | 국내·해외 주식 세금 총정리 | 5개월 전 | https://www.youtube.com/watch?v=BDHNxPwVJBw |
| 8 | ISA 계좌가 쓸모 없어지는 최악의 투자 실수 | 적지 않음 | https://www.youtube.com/watch?v=_ol0_x8BT9I |

영상 5(https://www.youtube.com/watch?v=JBLCsKP-kO8)는 주장이 국외전출세 하나뿐이라 뺐다. 영상 7(https://www.youtube.com/watch?v=rSstRgWJ4yQ)은 영상 6의 예고편이라 주장이 없다.

## 주장

| 번호 | 주장 | 나온 곳 | 메모 | 검증 상태 |
| --- | --- | --- | --- | --- |
| C01 | 해외주식 양도소득은 판 다음 해 5월 말까지 신고한다. 2021년에 판 것은 2022년 5월에 신고한다. | [영상 1 0:30](https://www.youtube.com/watch?v=IJ3k065b7W0&t=30s), [영상 1 6:00](https://www.youtube.com/watch?v=IJ3k065b7W0&t=360s), [영상 6 4:00](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=240s) |  | 통과 |
| C02 | 양도가액에서 취득가액과 제비용을 빼고, 250만원을 공제한 뒤 22%를 곱한다. | [영상 1 4:30](https://www.youtube.com/watch?v=IJ3k065b7W0&t=270s), [영상 6 2:30](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=150s), [영상 8 2:00](https://www.youtube.com/watch?v=_ol0_x8BT9I&t=120s) |  | 통과 |
| C03 | 기본공제 250만원은 1년에 한 번이다. | [영상 1 4:30](https://www.youtube.com/watch?v=IJ3k065b7W0&t=270s) |  | 통과 |
| C04 | 22%는 세율 20%에 지방세 2%를 더한 것이다. | [영상 1 5:00](https://www.youtube.com/watch?v=IJ3k065b7W0&t=300s) |  | 통과 |
| C05 | 홈택스에서는 국세 20%만 계산되고, 지방소득세 2%는 따로 신고하고 낸다. | [영상 1 7:30](https://www.youtube.com/watch?v=IJ3k065b7W0&t=450s) |  | 통과 |
| C06 | 해외주식 양도소득은 종합소득과 합산하지 않고 따로 과세한다. | [영상 1 5:30](https://www.youtube.com/watch?v=IJ3k065b7W0&t=330s) |  | 통과 |
| C07 | 예정신고가 아니라 확정신고를 한다. | [영상 1 7:00](https://www.youtube.com/watch?v=IJ3k065b7W0&t=420s) |  | 통과 |
| C08 | 같은 해의 양도차익과 양도차손은 통산하므로, 손실 난 종목을 팔면 세금이 줄어든다. | [영상 1 8:30](https://www.youtube.com/watch?v=IJ3k065b7W0&t=510s), [영상 6 4:30](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=270s) | 불분명: 영상 1에서 기간이 "10월 31일까지"로 들린다 | 통과 |
| C09 | 500만원 이익과 100만원 손실이면 400만원에서 250만원을 뺀 150만원에 22%를 곱한다. | [영상 6 4:30](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=270s) |  | 통과 |
| C10 | 손실 난 종목을 팔고 바로 다시 사도 통산된다. | [영상 1 9:00](https://www.youtube.com/watch?v=IJ3k065b7W0&t=540s) |  | 통과 |
| C11 | 국내 주식 중 양도세를 내는 것(비상장, 대주주)이 있으면 해외주식 양도차익과 통산한다. | [영상 1 5:00](https://www.youtube.com/watch?v=IJ3k065b7W0&t=300s), [영상 6 5:30](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=330s) | 불분명: 영상 1의 자막이 깨졌다 | 통과 |
| C12 | 소액주주의 국내 주식 손실은 해외주식 이익과 통산되지 않는다. | [영상 6 5:30](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=330s) |  | 통과 |
| C13 | 통산하고 남은 손실은 다음 해로 넘어가지 않는다. | [영상 6 6:00](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=360s) |  | 통과 |
| C14 | 국내 상장주식은 10억 이상 보유하면 대주주다. | [영상 1 5:00](https://www.youtube.com/watch?v=IJ3k065b7W0&t=300s) |  | 지난 기준 |
| C15 | 국내 주식은 종목당 50억을 넘게 갖거나 지분율이 1~4%를 넘으면 대주주다. | [영상 8 1:30](https://www.youtube.com/watch?v=_ol0_x8BT9I&t=90s) |  | 탈락 |
| C16 | 국내 상장주식의 매매차익은 대주주나 비상장 주식이 아니면 비과세다. | [영상 6 2:00](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=120s) |  | 판정 대기 |
| C17 | 국내에 상장된 해외 ETF는 매매차익도 배당소득으로 과세한다. | [영상 6 4:00](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=240s) |  | 통과 |
| C18 | 팔지 않으면 세금을 내지 않는다. 실현되지 않은 이익은 과세 대상이 아니다. | [영상 4 0:00](https://www.youtube.com/watch?v=zWXHx2K154Y&t=0s) |  | 통과 |
| C19 | 배우자에게 증여한 뒤 바로 팔아도 증여받은 금액이 취득가액이 되어 양도세가 0원이다. | [영상 3 0:00](https://www.youtube.com/watch?v=bbsevC3Ap_Y&t=0s), [영상 6 7:30](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=450s) |  | 지난 기준 |
| C20 | 증여받고 1년 안에 팔면 증여한 배우자가 처음 산 가격으로 양도세를 계산한다. 1년이 지나서 팔아야 증여한 금액이 취득가액으로 인정된다. | [영상 2 0:00](https://www.youtube.com/watch?v=i4_ponIAPI4&t=0s), [영상 3 0:30](https://www.youtube.com/watch?v=bbsevC3Ap_Y&t=30s), [영상 6 8:00](https://www.youtube.com/watch?v=BDHNxPwVJBw&t=480s) |  | 통과 |
| C21 | 연말에 손실을 통산하려면 2~3일 전에 팔아야 한다. 결제에 이틀쯤 걸린다. | [영상 8 5:30](https://www.youtube.com/watch?v=_ol0_x8BT9I&t=330s) |  | 통과 |
| C22 | 미국 ETF로 10억을 벌면 22%인 2억 2천만원이 세금이다. | [영상 2 0:00](https://www.youtube.com/watch?v=i4_ponIAPI4&t=0s) |  | 탈락 |
| C23 | 1억에 사서 5억이 되면 양도차익 4억에 양도소득세가 8,800만원이다. | [영상 8 6:00](https://www.youtube.com/watch?v=_ol0_x8BT9I&t=360s) |  | 탈락 |
| C24 | 해외주식을 팔고 국내 주식을 사면 양도소득세를 깎아 주는 계좌(RIA)가 있다. 5월 말까지 팔면 100%, 7월 말까지 80%, 연내 50%이고 한도는 5천만원이다. | [영상 8 8:30](https://www.youtube.com/watch?v=_ol0_x8BT9I&t=510s) |  | 통과 |
| C25 | 기본공제 250만원은 증권사 계좌마다 따로 받는다. | 사용자가 넣음 |  | 탈락 |
| C26 | 해외주식의 양도가액과 필요경비는 수령하거나 지출한 날 현재의 기준환율 또는 재정환율로 원화로 환산한다. | 계산 단계에서 에이전트가 만든 주장 |  | 판정 대기 |
| C27 | 양도한 자산의 취득시기가 분명하지 않으면 먼저 취득한 자산을 먼저 양도한 것으로 본다. | 계산 단계에서 에이전트가 만든 주장 |  | 판정 대기 |
| C28 | 배우자에게 증여받은 해외주식을 증여받은 날부터 1년 안에 양도하면, 증여한 배우자가 그 주식을 취득한 때의 가액을 취득가액으로 한다. | 계산 단계에서 에이전트가 만든 주장 |  | 판정 대기 |
| C29 | 국세의 과세표준을 계산할 때 1원 미만의 끝수는 버린다. | 계산 단계에서 에이전트가 만든 주장 |  | 판정 대기 |
| C30 | 국고금의 수입에서 10원 미만의 끝수는 버린다. | 계산 단계에서 에이전트가 만든 주장 |  | 판정 대기 |
| C31 | 해외주식 양도소득의 과세표준에 적용하는 양도소득세의 세율은 100분의 20이다. | 계산 단계에서 에이전트가 만든 주장 |  | 판정 대기 |

## 뺀 주장

해외주식 양도소득세와 멀어서 뺐다.

- 부부는 10년 동안 6억까지 증여세 없이 증여할 수 있다. (영상 2)
- 이민을 가면 주식을 팔지 않아도 국외전출세를 낸다. (영상 5)
- 판 돈이 증여한 사람에게 다시 돌아가면 다시 과세될 수 있다. (영상 6)
