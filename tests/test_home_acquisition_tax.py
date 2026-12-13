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

import claims  # noqa: E402
import home_acquisition_tax as tax  # noqa: E402
import rule_document  # noqa: E402
import sample_person  # noqa: E402
import taxes  # noqa: E402

URL = "https://www.law.go.kr/LSW/lsLinkCommonInfo.do?lsJoLnkSeq=1"
ALL_CLAIMS = sorted({key for needs in tax.ALL_NEEDS for where, key in needs if where == tax.FROM_CLAIM})
ALL_METHODS = sorted({key for needs in tax.ALL_NEEDS for where, key in needs if where == tax.FROM_METHOD})


def rules_text(state="**일부 검증.** 지어낸 글이다.", without=(), period="2026-01-01 ~ 2026-12-31", outside=None, no_link=()):
    """지어낸 규칙 문서. without 에 적은 주장 번호와 방식 번호는 뺀다.

    outside 는 {주장 번호: 견줄 시행일} 이다. 그 주장은 「검증을 통과한 규칙」이 아니라 저장소 밖 교차 확인의 표에 둔다.
    no_link 에 적은 주장 번호는 줄은 두되 법제처 주소 칸을 비운다.
    """
    outside = outside or {}
    without = tuple(without) + tuple(outside)
    lines = ["| 항목 | 값 |", "| --- | --- |", f"| 검증 상태 | {state} |", f"| 적용 기간 | {period} (잔금을 치른 날 기준) |", ""]
    lines += ["## 검증을 통과한 규칙", "", "| " + " | ".join(rule_document.COLUMNS) + " |", "|" + " --- |" * len(rule_document.COLUMNS)]
    lines += [f"| {number} | 지어낸 규칙 글이다. | 가상법 제1조 | {'' if number in no_link else URL} | 2026-12-10 | 없음 | 없음 |" for number in ALL_CLAIMS if number not in without]
    lines += ["", "## 이 과제의 사례에서 정한 방식 (법이 정한 방식이 아니다)", ""]
    lines += [f"{number}. 지어낸 방식이다." for number in ALL_METHODS if number not in without]
    if outside:
        lines += ["", tax.OUTSIDE_SECTION, "", "| " + " | ".join(tax.OUTSIDE_COLUMNS) + " |", "|" + " --- |" * len(tax.OUTSIDE_COLUMNS)]
        lines += [f"| {number} | 지어낸 규칙 글이다. | 가상법 제2조 (지어낸 판) | {day} | 통과 | 통과 | 판정 대기 | 지어낸 표시 | {'' if number in no_link else URL} |" for number, day in outside.items()]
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
                self.assertIn(found["갈래"], (tax.VERIFIED, tax.USER, tax.OUTSIDE))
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


class MissingLinkTest(Base):
    """주장에서 온 근거는 링크가 비어 있으면 금액을 내지 않고 멈춘다 (사용자가 정함, 2026-12-13)."""

    def check_stops(self, name, **options):
        path = self.rules(**options)
        cases = [purchase("700000000", area="120")]
        with self.assertRaises(tax.MissingRule) as caught:
            tax.answer_cases(cases, rules_file=path)
        self.assertIn("링크", str(caught.exception))
        self.assertIn(name, str(caught.exception))
        out = io.StringIO()
        with redirect_stdout(out):
            tax.main(purchases=cases, rules_file=path)
        self.assertIn("금액을 내지 않는다", out.getvalue())
        self.assertIn(name, out.getvalue())
        self.assertNotIn("원", out.getvalue().replace("원문", ""))

    def test_a_verified_claim_without_a_link_stops_every_amount(self):
        self.check_stops("주장 C32", no_link=("C32",))

    def test_an_outside_checked_claim_without_a_link_stops_every_amount(self):
        self.check_stops("주장 C34", outside={"C34": "2026-01-01"}, no_link=("C34",))

    def test_a_claim_the_case_does_not_use_may_lack_a_link(self):
        """사례가 쓰지 않는 구간의 주장은 지금도 보지 않는다. 링크도 마찬가지다."""
        answers = tax.answer_cases([purchase("500000000")], rules_file=self.rules(no_link=(tax.RATE_CLAIMS[tax.HIGH],)))
        self.assertEqual(answers["Z"]["금액"][tax.ACQUISITION]["값"], D("5000000"))

    def test_methods_set_by_the_user_have_no_link_and_still_give_amounts(self):
        amounts = tax.answer_cases([purchase("700000000", area="120")], rules_file=self.rules())["Z"]["금액"]
        methods = [found for one in amounts.values() for found in one["근거"] if found["갈래"] == tax.USER]
        self.assertTrue(methods)
        self.assertTrue(all(found["링크"] == "" for found in methods))

    def test_every_claim_basis_in_the_real_document_has_a_link(self):
        for answer in tax.answer_cases().values():
            for amount in answer["금액"].values():
                for found in amount["근거"]:
                    if found["갈래"] != tax.USER:
                        self.assertRegex(found["링크"], r"^https?://")


class OutsideCheckTest(Base):
    """저장소 밖 교차 확인 (사용자가 정함)의 갈래. 연구·검토를 통과한 규칙과 섞지 않는다."""

    SIZE_CLAIMS = {"C38": "2026-01-01", "C39": "2026-01-01"}

    def answers(self, outside, **options):
        return tax.answer_cases([purchase("700000000", area="120", **options)], rules_file=self.rules(outside=outside))["Z"]["금액"]

    def test_a_claim_in_the_outside_table_links_the_step_with_its_own_kind(self):
        amounts = self.answers({"C34": "2026-01-01"})
        kinds = {found["근거"]: found["갈래"] for found in amounts[tax.RATE]["근거"]}
        self.assertEqual(kinds["주장 C34"], tax.OUTSIDE)
        self.assertEqual(kinds["주장 C42"], tax.VERIFIED)
        self.assertEqual([found["링크"] for found in amounts[tax.RATE]["근거"] if found["근거"] == "주장 C34"], [URL])

    def test_a_claim_in_neither_table_still_stops_every_amount(self):
        with self.assertRaises(tax.MissingRule):
            tax.answer_cases([purchase("700000000")], rules_file=self.rules(without=("C34",)))

    def test_amounts_that_lean_on_the_outside_kind_carry_its_mark(self):
        amounts = self.answers({"C34": "2026-01-01"})
        for column in (tax.RATE, tax.ACQUISITION, tax.EDUCATION, tax.TOTAL):  # 세율에 기댄 금액과 합계
            self.assertIn(tax.OUTSIDE_MARK + ": C34", amounts[column]["표시"], column)
        self.assertEqual(amounts[tax.RURAL]["표시"], [])

    def test_rural_tax_claims_mark_the_rural_tax_and_the_total_only(self):
        amounts = self.answers({"C37": "2026-01-01", **self.SIZE_CLAIMS})
        self.assertIn(tax.OUTSIDE_MARK + ": C38, C39, C37", amounts[tax.RURAL]["표시"])
        self.assertIn(tax.OUTSIDE_MARK + ": C38, C39, C37", amounts[tax.TOTAL]["표시"])
        for column in (tax.RATE, tax.ACQUISITION, tax.EDUCATION):
            self.assertEqual(amounts[column]["표시"], [])

    def test_no_marks_when_every_basis_is_verified_or_set_by_the_user(self):
        for one in self.answers(None).values():
            self.assertEqual(one["표시"], [])

    def test_a_version_that_took_effect_after_the_day_of_purchase_is_marked(self):
        amounts = self.answers({"C38": "2026-05-12", "C39": "2026-09-08"}, day="2026-06-15")
        late = [mark for mark in amounts[tax.RURAL]["표시"] if mark.startswith(tax.LATE_MARK)]
        self.assertEqual(late, [tax.LATE_MARK + ": C39 (확인한 판의 시행일 2026-09-08, 취득일 2026-06-15)"])
        self.assertEqual(late, [mark for mark in amounts[tax.TOTAL]["표시"] if mark.startswith(tax.LATE_MARK)])
        self.assertFalse([mark for mark in amounts[tax.ACQUISITION]["표시"] if mark.startswith(tax.LATE_MARK)])

    def test_a_version_in_effect_on_the_day_of_purchase_is_not_marked(self):
        amounts = self.answers({"C38": "2026-05-12", "C39": "2026-09-08"}, day="2026-09-08")
        self.assertFalse([mark for mark in amounts[tax.RURAL]["표시"] if mark.startswith(tax.LATE_MARK)])

    def test_the_day_is_read_from_the_document_and_must_be_a_date(self):
        with self.assertRaises(ValueError):
            self.answers({"C34": "모름"})

    def test_the_answer_prints_the_marks_and_the_two_notices(self):
        out = io.StringIO()
        with redirect_stdout(out):
            tax.main(purchases=[purchase("700000000", area="59", day="2026-03-20")], rules_file=self.rules(outside={"C34": "2026-01-01", "C38": "2026-05-12", "C39": "2026-09-08"}))
        text = out.getvalue()
        for piece in ["감면을 반영하지 않는다", "농어촌특별세 비과세는 전용면적만 보고 판단했고 부수 토지의 면적 한도는 보지 않았다", f"[{tax.OUTSIDE}] 주장 C34", "표시: " + tax.OUTSIDE_MARK + ": C38, C39", "표시: " + tax.LATE_MARK + ": C38 (확인한 판의 시행일 2026-05-12, 취득일 2026-03-20)"]:
            with self.subTest(piece=piece):
                self.assertIn(piece, text)


class RealRuleDocumentTest(unittest.TestCase):
    """진짜 규칙 문서의 저장소 밖 교차 확인 갈래. 사용자가 넷에 한해 정한 예외다 (2026-12-10)."""

    def setUp(self):
        self.text = tax.RULES_FILE.read_text(encoding="utf-8")
        self.rows = sample_person.read_table(tax.RULES_FILE, tax.OUTSIDE_COLUMNS[0])
        self.verdicts = {row["번호"]: row for row in claims.read_claims(taxes.HOME.verdict_file.name)}

    def test_only_the_four_claims_the_user_named_are_in_the_outside_table(self):
        self.assertEqual([row[tax.OUTSIDE_COLUMNS[0]] for row in self.rows], ["C34", "C37", "C38", "C39"])

    def test_the_four_are_not_mixed_with_the_rules_that_passed(self):
        passed = [row["주장 번호"] for row in sample_person.read_table(tax.RULES_FILE, "주장 번호")]
        self.assertFalse(set(passed) & {row[tax.OUTSIDE_COLUMNS[0]] for row in self.rows})
        self.assertEqual(passed, rule_document.rewrite(taxes.HOME, only_select=True))

    def test_the_rows_carry_the_records_of_the_verdict_file_as_they_are(self):
        for row in self.rows:
            record = self.verdicts[row[tax.OUTSIDE_COLUMNS[0]]]
            with self.subTest(claim=record["번호"]):
                self.assertEqual(row["규칙 글"], dict((c["번호"], c["주장"]) for c in claims.claim_texts(taxes.HOME.claims_file.name))[record["번호"]])
                self.assertEqual([row["연구 판정"], row["검토 판정"], row["최종 판정"]], [record["연구 판정"], record["검토 판정"], record["최종 판정"]])
                self.assertEqual(row["판정 파일의 표시"], record["표시"])
                self.assertEqual(row["법제처 주소"], record["원문 주소"])
                self.assertNotEqual(record["최종 판정"], "통과")

    def test_the_section_says_it_is_an_exception_and_how_it_was_checked(self):
        section = self.text[self.text.index(tax.OUTSIDE_SECTION):]
        for piece in ["예외", "C34, C37, C38, C39", "사용자만", "ChatGPT", "Perplexity", "사용자가 조문을 직접 열어 보지는 않았다", "주택법의 그 앞 판은 확인하지 않았다"]:
            with self.subTest(piece=piece):
                self.assertIn(piece, section)


if __name__ == "__main__":
    unittest.main()
