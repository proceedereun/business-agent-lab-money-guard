"""주택 취득세 계산 스크립트를 확인한다.

여기 숫자는 계산 방식을 보려고 지어낸 것이다. 검산용 값과 같은지는 tests/test_expected_values.py 가 본다.
규칙 문서도 지어낸 것을 쓴다: 근거가 모두 있을 때만 금액이 나오는지 보려는 것이다.
"""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import home_acquisition_tax as tax  # noqa: E402
import rule_document  # noqa: E402

URL = "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1"
ALL_CLAIMS = sorted({key for needs in tax.ALL_NEEDS for where, key in needs if where == tax.FROM_CLAIM})
ALL_METHODS = sorted({key for needs in tax.ALL_NEEDS for where, key in needs if where == tax.FROM_METHOD})


def rules_text(state="**일부 검증.** 지어낸 글이다.", without=(), period="2026-01-01 ~ 2026-12-31"):
    """지어낸 규칙 문서. without 에 적은 주장 번호와 방식 번호는 뺀다."""
    lines = ["| 항목 | 값 |", "| --- | --- |", f"| 검증 상태 | {state} |", f"| 적용 기간 | {period} (잔금을 치른 날 기준) |", ""]
    lines += ["## 검증을 통과한 규칙", "", "| " + " | ".join(rule_document.COLUMNS) + " |", "|" + " --- |" * len(rule_document.COLUMNS)]
    lines += [f"| {number} | 지어낸 규칙 글이다. | 가상법 제1조 | {URL} | 2026-12-10 | 없음 | 없음 |" for number in ALL_CLAIMS if number not in without]
    lines += ["", "## 이 과제의 사례에서 정한 방식 (법이 정한 방식이 아니다)", ""]
    lines += [f"{number}. 지어낸 방식이다." for number in ALL_METHODS if number not in without]
    return "\n".join(lines) + "\n"


def purchase(price, area="84", region="수도권 도시지역", how="매매", homes_after=1, day="2026-05-04", case="Z"):
    return {"case": case, "person": "가상 인물", "date": day, "price": D(price), "area": D(area), "region": region, "how": how, "homes_after": homes_after}


class Base(unittest.TestCase):
    def rules(self, **options):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "rules.md"
        path.write_text(rules_text(**options), encoding="utf-8")
        return path


class RateTest(unittest.TestCase):
    def test_up_to_six_hundred_million_is_one_percent(self):
        self.assertEqual(tax.rate_of(D("300000000")), D("0.01"))
        self.assertEqual(tax.rate_of(D("600000000")), D("0.01"))

    def test_over_nine_hundred_million_is_three_percent(self):
        self.assertEqual(tax.rate_of(D("900000001")), D("0.03"))
        self.assertEqual(tax.rate_of(D("2000000000")), D("0.03"))

    def test_between_is_the_formula_rounded_at_the_fifth_decimal_of_the_ratio(self):
        self.assertEqual(tax.rate_of(D("650000000")), D("0.0133"))  # 0.013333… → 0.0133
        self.assertEqual(tax.rate_of(D("700000000")), D("0.0167"))  # 0.016666… → 0.0167
        self.assertEqual(tax.rate_of(D("900000000")), D("0.03"))

    def test_a_five_at_the_fifth_decimal_goes_up(self):
        self.assertEqual(tax.rate_of(D("600750000")), D("0.0101"))  # 0.01005 → 0.0101

    def test_which_tier(self):
        self.assertEqual([tax.tier_of(D(price)) for price in ("600000000", "600000001", "900000000", "900000001")], [tax.LOW, tax.MIDDLE, tax.MIDDLE, tax.HIGH])


class AmountTest(unittest.TestCase):
    def test_acquisition_tax_is_price_times_rate(self):
        self.assertEqual(tax.compute(purchase("500000000"))[tax.ACQUISITION], D("5000000"))
        self.assertEqual(tax.compute(purchase("1000000000"))[tax.ACQUISITION], D("30000000"))
        self.assertEqual(tax.compute(purchase("700000000"))[tax.ACQUISITION], D("11690000"))

    def test_education_tax_is_price_times_half_the_rate_times_twenty_percent(self):
        self.assertEqual(tax.compute(purchase("500000000"))[tax.EDUCATION], D("500000"))
        self.assertEqual(tax.compute(purchase("700000000"))[tax.EDUCATION], D("1169000"))

    def test_rural_tax_is_two_percent_times_ten_percent_when_taxed(self):
        result = tax.compute(purchase("1000000000", area="120"))
        self.assertEqual(result[tax.RURAL], D("2000000"))
        self.assertEqual(result[tax.EXEMPT], tax.TAXED)
        self.assertEqual(result[tax.TOTAL], D("30000000") + D("3000000") + D("2000000"))

    def test_rural_tax_is_exempt_up_to_the_national_housing_size_and_counts_as_zero(self):
        for area in ("59", "85"):
            result = tax.compute(purchase("500000000", area=area))
            self.assertEqual(result[tax.EXEMPT], tax.EXEMPT_WORD)
            self.assertIsNone(result[tax.RURAL])
            self.assertEqual(result[tax.TOTAL], D("5000000") + D("500000"))
        self.assertEqual(tax.compute(purchase("500000000", area="85.01"))[tax.EXEMPT], tax.TAXED)

    def test_outside_the_capital_area_a_town_that_is_not_an_urban_area_goes_up_to_one_hundred(self):
        region = "수도권 밖 도시지역이 아닌 읍·면"
        self.assertEqual(tax.compute(purchase("500000000", area="100", region=region))[tax.EXEMPT], tax.EXEMPT_WORD)
        self.assertEqual(tax.compute(purchase("500000000", area="100.5", region=region))[tax.EXEMPT], tax.TAXED)
        self.assertEqual(tax.compute(purchase("500000000", area="100", region="수도권 밖 도시지역"))[tax.EXEMPT], tax.TAXED)

    def test_unknown_region_is_an_error(self):
        with self.assertRaises(ValueError):
            tax.compute(purchase("500000000", region="어딘가"))

    def test_each_tax_drops_what_is_below_ten_won(self):
        result = tax.compute(purchase("123456789", area="120"))
        self.assertEqual(result[tax.ACQUISITION], D("1234560"))  # 1,234,567.89
        self.assertEqual(result[tax.EDUCATION], D("123450"))  # 123,456.789
        self.assertEqual(result[tax.RURAL], D("246910"))  # 246,913.578

    def test_no_float(self):
        source = Path(tax.__file__).read_text(encoding="utf-8")
        self.assertNotIn("float(", source)
        self.assertNotIn("expected", source)


class ScopeTest(Base):
    def test_gift_inheritance_and_second_home_are_not_computed(self):
        for one in (purchase("500000000", how="증여"), purchase("500000000", how="상속"), purchase("500000000", homes_after=2)):
            with self.assertRaises(tax.OutOfScope):
                tax.compute_cases([one], rules_file=self.rules())

    def test_day_outside_the_period_is_an_error(self):
        with self.assertRaises(ValueError):
            tax.compute_cases([purchase("500000000", day="2027-01-02")], rules_file=self.rules())
        with self.assertRaises(ValueError):
            tax.compute_cases([purchase("500000000", day="2025-12-31")], rules_file=self.rules())

    def test_first_and_last_day_of_the_period_are_computed(self):
        results = tax.compute_cases([purchase("500000000", day="2026-01-01", case="Y"), purchase("500000000", day="2026-12-31")], rules_file=self.rules())
        self.assertEqual(sorted(results), ["Y", "Z"])

    def test_period_follows_the_rules_document(self):
        results = tax.compute_cases([purchase("500000000", day="2027-03-02")], rules_file=self.rules(period="2027-01-01 ~ 2027-12-31"))
        self.assertIn("Z", results)


class BasisTest(Base):
    def test_no_amounts_while_the_rule_document_is_not_open(self):
        with self.assertRaises(tax.Locked):
            tax.answer_cases([purchase("500000000")], rules_file=self.rules(state="**검증 전.** 지어낸 글이다."))

    def test_every_claim_and_method_is_needed_by_some_case(self):
        cases = [purchase("500000000", case="X"), purchase("700000000", area="120", case="Y"), purchase("1000000000", area="120")]
        for missing in ALL_CLAIMS + ALL_METHODS:
            with self.subTest(missing=missing), self.assertRaises(tax.MissingRule):
                tax.answer_cases(cases, rules_file=self.rules(without=(missing,)))

    def test_a_case_needs_only_the_rules_it_uses(self):
        """6억원 이하 사례는 다른 구간의 주장이 없어도 계산된다. 그 구간의 주장이 없으면 계산되지 않는다."""
        low = [purchase("500000000")]
        answers = tax.answer_cases(low, rules_file=self.rules(without=(tax.RATE_CLAIMS[tax.MIDDLE], tax.RATE_CLAIMS[tax.HIGH], tax.ROUNDING_METHOD)))
        self.assertEqual(answers["Z"]["금액"][tax.ACQUISITION]["값"], D("5000000"))
        with self.assertRaises(tax.MissingRule):
            tax.answer_cases(low, rules_file=self.rules(without=(tax.RATE_CLAIMS[tax.LOW],)))

    def test_every_amount_has_bases_with_kind_and_link(self):
        answers = tax.answer_cases([purchase("700000000", area="120")], rules_file=self.rules())
        for column in tax.COLUMNS:
            one = answers["Z"]["금액"][column]
            if column != tax.TOTAL:  # 합계는 앞의 세 금액을 더한 것이다. 비과세일 때만 따로 근거가 붙는다
                self.assertTrue(one["근거"], column)
            for found in one["근거"]:
                self.assertIn(found["갈래"], (tax.VERIFIED, tax.USER))
                if found["갈래"] == tax.VERIFIED:
                    self.assertEqual(found["링크"], URL)

    def test_exempt_case_says_exempt_and_not_zero_won(self):
        out = io.StringIO()
        with redirect_stdout(out):
            tax.main(purchases=[purchase("500000000", area="59")], rules_file=self.rules())
        text = out.getvalue()
        self.assertIn("농어촌특별세: 비과세", text)
        self.assertNotIn("농어촌특별세: 0원", text)
        self.assertIn("합계: 5,500,000원", text)
        self.assertIn("[검증 통과]", text)
        self.assertIn("[사용자가 정한 방식]", text)

    def test_running_the_script_prints_no_amounts_while_locked_or_missing(self):
        for options in ({"state": "**검증 전.** 지어낸 글이다."}, {"without": (ALL_CLAIMS[0],)}):
            out = io.StringIO()
            with redirect_stdout(out):
                tax.main(purchases=[purchase("500000000")], rules_file=self.rules(**options))
            self.assertNotIn("원", out.getvalue().replace("원문", ""))
            self.assertNotIn("5,000,000", out.getvalue())

    def test_out_of_scope_case_prints_no_amount(self):
        out = io.StringIO()
        with redirect_stdout(out):
            tax.main(purchases=[purchase("500000000", how="증여")], rules_file=self.rules())
        self.assertIn("세무사 확인 필요", out.getvalue())
        self.assertNotIn("5,000,000", out.getvalue())


if __name__ == "__main__":
    unittest.main()
