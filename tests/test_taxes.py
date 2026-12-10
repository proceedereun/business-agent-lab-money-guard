"""세금마다 따로 두는 것(전제, 예시, 파일의 자리)을 확인한다. 판정 규칙과 문턱은 세금에 따라 달라지지 않는다."""

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import claims  # noqa: E402
import codex_review  # noqa: E402
import taxes  # noqa: E402
import verdicts as v  # noqa: E402

URL = "https://www.law.go.kr/법령/지어낸법/제1조"
CLAIM = {"번호": "C90", "주장": "지어낸 주장 하나다."}
REPORT = {
    "번호": "C90", "판정": "통과", "근거 조문": "지어낸법 제1조", "원문 주소": URL, "인용한 문장": "지어낸 문장이 여기에 스무 자보다 길게 적혀 있다.",
    "조문의 시행일": "2026-01-01", "시행 예정 개정": "없음", "언제까지 맞았는지": "", "개정 표시": "없음", "예외": "없음",
    "대상": "전제 안", "판정한 경우": "주장 그대로", "근거의 종류": "직접 말하는 문장", "법에 없는 부분": "없음",
}  # fmt: skip
END = date(2026, 12, 31)


def entry(**changes):
    cited = {"결과": "확인됨", "확인한 날": "2026-12-10"}
    return {"연구": dict(REPORT, **changes), "검토": dict(REPORT, **changes), "연구 인용": cited, "검토 인용": cited, "실행 기록": "깨끗함"}


class PremiseTest(unittest.TestCase):
    def test_premises_are_the_sentences_the_user_set(self):
        self.assertEqual(taxes.OVERSEAS.premise, "국내에 사는 개인이 해외 시장에 상장된 일반 주식을 2026년에 판 경우")
        self.assertEqual(taxes.HOME.premise, "개인이 2026년에 주택 한 채를 매매로 취득했고, 취득한 뒤 그 세대의 주택이 한 채인 경우")
        self.assertEqual(v.PREMISE, taxes.OVERSEAS.premise)

    def test_overseas_examples_are_the_ones_used_before(self):
        self.assertEqual(taxes.OVERSEAS.exception_example, "다른 세율이 적용되는 주식")
        self.assertEqual(taxes.OVERSEAS.outside_examples, "국내 주식, 국내 상장 ETF")

    def test_each_tax_has_its_own_files(self):
        for tax in taxes.TAXES:
            names = [tax.claims_file.name, tax.input_file.name, tax.verdict_file.name]
            self.assertEqual(names, [f"{tax.key}.md", f"{tax.key}-verdict-inputs.json", f"{tax.key}-verdicts.md"])
            self.assertEqual(tax.rules_file, ROOT / "wiki" / "rules" / f"{tax.key}.md")
        self.assertEqual(len({tax.key for tax in taxes.TAXES}), len(taxes.TAXES))


class RequestAndPromptTest(unittest.TestCase):
    def test_request_gives_number_claim_and_that_taxs_premise_only(self):
        text = claims.request_text(CLAIM, taxes.HOME)
        self.assertEqual(text.splitlines()[:2], ["번호: C90", "주장: 지어낸 주장 하나다."])
        self.assertIn(f"전제: {taxes.HOME.premise}.", text)
        self.assertIn(taxes.HOME.outside_examples, text)
        self.assertNotIn(taxes.OVERSEAS.premise, text)
        self.assertEqual(len(text.splitlines()), 5)

    def test_codex_prompt_differs_between_taxes_only_in_premise_and_examples(self):
        ours = codex_review.build_prompt(CLAIM, REPORT, taxes.OVERSEAS)
        theirs = codex_review.build_prompt(CLAIM, REPORT, taxes.HOME)
        back = theirs.replace(taxes.HOME.premise, taxes.OVERSEAS.premise)
        back = back.replace(taxes.HOME.exception_example, taxes.OVERSEAS.exception_example)
        back = back.replace(taxes.HOME.outside_examples, taxes.OVERSEAS.outside_examples)
        self.assertEqual(back, ours)
        self.assertNotIn("주식", theirs)
        self.assertEqual(codex_review.build_prompt(CLAIM, REPORT), ours)

    def test_prompt_does_not_tell_what_the_user_set_for_the_calculation(self):
        prompt = codex_review.build_prompt(CLAIM, REPORT, taxes.HOME) + claims.request_text(CLAIM, taxes.HOME)
        for word in ["반올림", "넷째 자리", "0.0153", "위택스", "사용자가 정한", "검산"]:
            with self.subTest(word=word):
                self.assertNotIn(word, prompt)


class VerdictsPerTaxTest(unittest.TestCase):
    def test_same_input_gives_the_same_verdict_for_every_tax(self):
        cases = [entry(), entry(판정="탈락"), entry(대상="전제 밖"), entry(**{"근거의 종류": "막는 조문이 없음"})]
        for case in cases:
            results = [v.decide(case, END, tax) for tax in taxes.TAXES]
            self.assertEqual({final for final, _ in results}, {results[0][0]})
            self.assertEqual({len(marks) for _, marks in results}, {len(results[0][1])})

    def test_out_of_premise_mark_names_that_taxs_rule_document(self):
        final, marks = v.decide(entry(대상="전제 밖"), END, taxes.HOME)
        self.assertEqual(final, "통과")
        self.assertTrue(any(mark.startswith(v.out_of_premise_mark(taxes.HOME)) for mark in marks))
        self.assertIn("주택 취득세 규칙 문서", v.out_of_premise_mark(taxes.HOME))
        self.assertFalse(v.goes_to_rule_document(final, marks))
        self.assertEqual(v.MARK_OUT_OF_PREMISE, "전제 밖: 그 대상의 법으로 판정함. 통과해도 해외주식 규칙 문서에 올리지 않음")

    def test_verdict_file_head_says_that_taxs_premise(self):
        head = v.head(taxes.HOME)
        self.assertIn("# 판정 — 주택 취득세", head)
        self.assertIn(taxes.HOME.premise, head)
        self.assertNotIn("해외주식", head)
        self.assertEqual(v.head(), v.HEAD)
        self.assertEqual(v.head(taxes.HOME).count("\n"), v.HEAD.count("\n"))

    def test_claim_numbers_do_not_collide_between_taxes(self):
        seen = []
        for tax in taxes.TAXES:
            if tax.claims_file.exists():
                seen += [claim["번호"] for claim in claims.claim_texts(tax.claims_file.name)]
        self.assertEqual(len(seen), len(set(seen)))


if __name__ == "__main__":
    unittest.main()
