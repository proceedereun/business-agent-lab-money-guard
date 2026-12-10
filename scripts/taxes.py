"""세금마다 따로 두는 것: 판정의 전제, 전제 밖의 예시, 주장 표·입력 파일·판정 파일·규칙 문서의 자리.

판정 규칙과 문턱은 세금에 따라 달라지지 않는다 (verdicts.py, rule_document.py). 여기에는 세법 규칙을 두지 않는다.
전제는 사용자가 정했다: 해외주식 양도소득세 2026-12-08, 주택 취득세 2026-12-10.
"""

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAIMS_DIR = ROOT / "wiki" / "claims"
RULES_DIR = ROOT / "wiki" / "rules"


@dataclass(frozen=True)
class Tax:
    key: str  # 파일 이름의 앞머리
    name: str  # 세금의 이름
    rule_name: str  # "… 규칙 문서"라고 부를 때의 이름
    premise: str  # 판정의 전제. 연구·검토 에이전트 둘 다에게 같은 문장을 준다
    exception_example: str  # 전제 안에서 다르게 정해진 경우의 예
    outside_examples: str  # 전제 밖인 대상의 예

    @property
    def claims_file(self):
        return CLAIMS_DIR / f"{self.key}.md"

    @property
    def input_file(self):
        return CLAIMS_DIR / f"{self.key}-verdict-inputs.json"

    @property
    def verdict_file(self):
        return CLAIMS_DIR / f"{self.key}-verdicts.md"

    @property
    def rules_file(self):
        return RULES_DIR / f"{self.key}.md"


OVERSEAS = Tax(
    key="overseas-stock-capital-gains",
    name="해외주식 양도소득세",
    rule_name="해외주식",
    premise="국내에 사는 개인이 해외 시장에 상장된 일반 주식을 2026년에 판 경우",
    exception_example="다른 세율이 적용되는 주식",
    outside_examples="국내 주식, 국내 상장 ETF",
)
HOME = Tax(
    key="home-acquisition-tax",
    name="주택 취득세",
    rule_name="주택 취득세",
    premise="개인이 2026년에 주택 한 채를 매매로 취득했고, 취득한 뒤 그 세대의 주택이 한 채인 경우",
    exception_example="다른 세율이 적용되는 주택",
    outside_examples="취득한 뒤 그 세대의 주택이 두 채 이상인 경우, 증여나 상속으로 취득한 주택, 법인이 취득한 주택",
)
TAXES = (OVERSEAS, HOME)
