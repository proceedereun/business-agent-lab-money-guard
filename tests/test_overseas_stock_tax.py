"""해외주식 양도소득세 계산 스크립트의 계산 방식을 확인한다.

여기 숫자는 검산용 값이 아니다. 방식만 보려고 암산하기 쉽게 지어낸 수다.
검산용 값과의 대조는 tests/test_expected_values.py 가 한다.
"""

import sys
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal as D
from fractions import Fraction
from math import floor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import overseas_stock_tax as tax  # noqa: E402

RATES = {"d1": D("1000"), "d2": D("1100"), "d3": D("1200.5")}


def trade(side, date, shares, amount, fee="0", account="계좌1", stock="종목1"):
    return {
        "case": "X",
        "person": "가상",
        "account": account,
        "stock": stock,
        "side": side,
        "date": date,
        "shares": D(shares),
        "price": D(amount) / D(shares),
        "amount": D(amount),
        "fee": D(fee),
    }


class ToWonTest(unittest.TestCase):
    def test_drops_below_one_won(self):
        self.assertEqual(tax.to_won(D("3.33"), D("1000.5")), D("3331"))  # 3,331.665

    def test_does_not_round_up(self):
        self.assertEqual(tax.to_won(D("1.999"), D("1000")), D("1999"))

    def test_exact_value_stays(self):
        self.assertEqual(tax.to_won(D("10.00"), D("1200.5")), D("12005"))


class GainTest(unittest.TestCase):
    def test_simple_buy_and_sell(self):
        trades = [trade("매수", "d1", 10, "100", "1"), trade("매도", "d2", 10, "200", "2")]
        # 220,000 - 100,000 - 1,000 - 2,200
        self.assertEqual(tax.total_gain(trades, RATES), D("116800"))

    def test_amount_and_fee_are_converted_separately(self):
        """합쳐서 바꾸면 다른 값이 나오는 수로 본다. 살 때와 팔 때를 따로 본다."""
        bought = [trade("매수", "d3", 1, "1", "1"), trade("매도", "d3", 1, "4", "0")]
        # 4,802 - 1,200(대금 1,200.5) - 1,200(수수료 1,200.5). 대금과 수수료를 합쳐 바꾸면 4,802 - 2,401 = 2,401
        self.assertEqual(tax.total_gain(bought, RATES), D("2402"))
        sold = [trade("매수", "d3", 1, "2", "0"), trade("매도", "d3", 1, "4", "1")]
        # 4,802 - 1,200(수수료 1,200.5) - 2,401. 수수료를 뺀 3달러를 바꾸면 3,601 - 2,401 = 1,200
        self.assertEqual(tax.total_gain(sold, RATES), D("1201"))

    def test_first_in_first_out_with_partly_sold_lot(self):
        trades = [
            trade("매수", "d1", 10, "100", "1"),
            trade("매수", "d2", 20, "400", "3"),
            trade("매도", "d3", 15, "600", "0"),
        ]
        # 매도 600×1200.5 = 720,300
        # 먼저 산 10주 전부: 100,000 + 1,000
        # 다음 20주 가운데 5주: 대금 400×5/20=100 → 110,000, 수수료 3×5/20=0.75 → 825
        self.assertEqual(tax.total_gain(trades, RATES), D("720300") - D("101000") - D("110825"))

    def test_last_in_first_out_would_give_a_different_number(self):
        trades = [
            trade("매수", "d1", 10, "100"),
            trade("매수", "d2", 10, "400"),
            trade("매도", "d3", 10, "1000"),
        ]
        self.assertEqual(tax.total_gain(trades, RATES), D("1200500") - D("100000"))

    def test_partly_sold_lot_is_split_in_dollars_before_converting(self):
        trades = [trade("매수", "d1", 3, "1.00"), trade("매도", "d2", 1, "1.00")]
        # 1.00×1/3 달러를 먼저 나눈 뒤 바꾼다: 333.33… → 333. 매도 1,100
        self.assertEqual(tax.total_gain(trades, RATES), D("767"))

    def test_rest_of_a_partly_sold_lot_is_used_by_the_next_sale(self):
        trades = [
            trade("매수", "d1", 4, "400"),
            trade("매도", "d2", 1, "200"),
            trade("매도", "d2", 3, "600"),
        ]
        # 220,000 - 100,000 과 660,000 - 300,000
        self.assertEqual(tax.total_gain(trades, RATES), D("120000") + D("360000"))

    def test_stocks_and_accounts_do_not_share_lots(self):
        trades = [
            trade("매수", "d1", 10, "100", stock="종목1"),
            trade("매수", "d1", 10, "500", stock="종목2"),
            trade("매도", "d2", 10, "600", stock="종목2"),
            trade("매수", "d1", 10, "300", account="계좌2"),
            trade("매도", "d2", 10, "400", account="계좌2"),
        ]
        # 종목2: 660,000-500,000, 계좌2: 440,000-300,000. 종목1은 팔지 않았다
        self.assertEqual(tax.total_gain(trades, RATES), D("160000") + D("140000"))

    def test_gain_and_loss_of_one_person_are_added_up(self):
        trades = [
            trade("매수", "d1", 1, "100", stock="종목1"),
            trade("매도", "d1", 1, "400", stock="종목1"),
            trade("매수", "d1", 1, "300", account="계좌2"),
            trade("매도", "d1", 1, "200", account="계좌2"),
        ]
        self.assertEqual(tax.total_gain(trades, RATES), D("300000") - D("100000"))

    def test_selling_more_than_held_is_an_error(self):
        trades = [trade("매수", "d1", 1, "100"), trade("매도", "d2", 2, "400")]
        with self.assertRaises(ValueError):
            tax.total_gain(trades, RATES)

    def test_missing_exchange_rate_is_an_error(self):
        trades = [trade("매수", "d1", 1, "100"), trade("매도", "없는 날", 1, "400")]
        with self.assertRaises(KeyError):
            tax.total_gain(trades, RATES)


def gain_by_fractions(buys, sells, rates):
    """한 계좌 한 종목의 양도차익을 분수로 따로 계산한다. 저장소의 계산 함수를 쓰지 않는다 (2026-12-16).

    buys, sells 는 (날짜, 주식 수, 대금, 수수료) 의 목록이고 이미 날짜 순서다. 금액 하나하나를 원화로 바꿔 원 미만을 버린다.
    """
    won = lambda dollars, day: floor(dollars * Fraction(str(rates[day])))  # noqa: E731
    total, left = 0, [[Fraction(n), day, Fraction(n), Fraction(amount), Fraction(fee)] for day, n, amount, fee in buys]
    for day, n, amount, fee in sells:
        total += won(Fraction(amount), day) - won(Fraction(fee), day)
        need = Fraction(n)
        while need:
            lot = left[0]
            used = min(need, lot[0])
            total -= won(lot[3] * used / lot[2], lot[1]) + won(lot[4] * used / lot[2], lot[1])
            need, lot[0] = need - used, lot[0] - used
            if not lot[0]:
                left.pop(0)
    return total


class ExactSplitTest(unittest.TestCase):
    """일부만 팔린 매수분의 몫을 끝수 없이 계산한다 (사용자가 정함, 2026-12-15).

    소수로 먼저 나누면 5 × 10 ÷ 11 이 조금 작게 잘려, 환율을 곱한 값이 딱 떨어질 때 1원이 모자란다.
    """

    GIVEN = {"2026-09-15": D("1345.30"), "2026-11-10": D("1355.70")}  # 사례에 주어진 환율

    def run_script(self, buys, sells, rates):
        rows = [trade("매수", day, n, amount, fee) for day, n, amount, fee in buys]
        return tax.total_gain(rows + [trade("매도", day, n, amount, fee) for day, n, amount, fee in sells], rates)

    def test_the_fee_of_ten_out_of_eleven_shares(self):
        buys, sells = [("2026-09-15", 11, "1100", "5")], [("2026-11-10", 10, "3020", "0")]
        self.assertEqual(floor(Fraction(5) * 10 / 11 * Fraction("1345.30")), 6115)
        wanted = gain_by_fractions(buys, sells, self.GIVEN)
        got = self.run_script(buys, sells, self.GIVEN)
        self.assertEqual(got, wanted)
        # 공제 250만원을 뺀 값의 20%에서 10원 미만을 버린다. 여기서도 분수로 따로 계산한다
        payable = floor(Fraction(wanted - 2500000) / 5 / 10) * 10
        self.assertEqual(tax.tax_from_gain(got)["납부할 세액 (원)"], payable)

    def test_many_partial_sales_match_the_fractions(self):
        rates = dict(RATES, **self.GIVEN)
        for day in self.GIVEN:
            for bought in range(2, 40):
                for sold in range(1, bought):
                    buys, sells = [(day, bought, "1234.56", "5")], [("2026-11-10", sold, "3020.10", "1.23")]
                    with self.subTest(day=day, bought=bought, sold=sold):
                        self.assertEqual(self.run_script(buys, sells, rates), gain_by_fractions(buys, sells, rates))

    def test_several_lots_and_several_sales_match_the_fractions(self):
        buys = [("2026-09-15", 11, "1100", "5"), ("2026-09-15", 7, "900.07", "3.33"), ("2026-11-10", 13, "1300", "6.5")]
        sells = [("2026-11-10", 10, "3020", "1"), ("2026-11-10", 5, "1500.55", "2"), ("2026-11-10", 9, "2700", "3")]
        self.assertEqual(self.run_script(buys, sells, self.GIVEN), gain_by_fractions(buys, sells, self.GIVEN))


class TaxFromGainTest(unittest.TestCase):
    def test_deduction_is_taken_once_from_the_total(self):
        result = tax.tax_from_gain(D("3500000"))
        self.assertEqual(result["과세표준 (원)"], D("1000000"))
        self.assertEqual(result["산출세액 (원)"], D("200000"))
        self.assertEqual(result["납부할 세액 (원)"], D("200000"))

    def test_tax_base_is_zero_when_gain_is_below_deduction(self):
        result = tax.tax_from_gain(D("2499999"))
        self.assertEqual(result["과세표준 (원)"], D("0"))
        self.assertEqual(result["산출세액 (원)"], D("0"))
        self.assertEqual(result["납부할 세액 (원)"], D("0"))

    def test_loss_keeps_its_sign_but_tax_base_is_zero(self):
        result = tax.tax_from_gain(D("-700000"))
        self.assertEqual(result["양도소득금액 (원)"], D("-700000"))
        self.assertEqual(result["과세표준 (원)"], D("0"))

    def test_computed_tax_keeps_decimals_and_payable_drops_below_ten_won(self):
        result = tax.tax_from_gain(D("2500117"))
        self.assertEqual(result["과세표준 (원)"], D("117"))
        self.assertEqual(result["산출세액 (원)"], D("23.4"))
        self.assertEqual(result["납부할 세액 (원)"], D("20"))


class ApplicablePeriodTest(unittest.TestCase):
    """적용 기간은 규칙 문서의 머리 표에만 적는다. 스크립트는 그 줄을 읽어 쓴다."""

    def write_rules(self, period_line):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "rules.md"
        path.write_text("# 규칙\n\n| 항목 | 값 |\n| --- | --- |\n| 검증 상태 | 검증 전 |\n" + period_line, encoding="utf-8")
        return path

    def one_day_trades(self, day):
        day = day.isoformat()
        return [trade("매수", day, 1, "100"), trade("매도", day, 1, "200")], {day: D("1000")}

    def test_period_is_read_from_the_given_rules_document(self):
        path = self.write_rules("| 적용 기간 | 2031-02-03 ~ 2031-11-30 (결제일 기준) |\n")
        self.assertEqual(tax.read_period(path), (date(2031, 2, 3), date(2031, 11, 30)))

    def test_period_in_the_real_rules_document_is_the_one_used(self):
        start, end = tax.read_period()
        text = tax.RULES_FILE.read_text(encoding="utf-8")
        self.assertIn(f"| 적용 기간 | {start.isoformat()} ~ {end.isoformat()}", text)
        self.assertLessEqual(start, end)

    def test_rules_document_without_a_period_is_an_error(self):
        with self.assertRaises(ValueError):
            tax.read_period(self.write_rules(""))

    def test_period_that_is_not_two_dates_is_an_error(self):
        for line in ["| 적용 기간 | 2031년 |\n", "| 적용 기간 | 2031-12-31 ~ 2031-01-01 |\n"]:
            with self.subTest(line=line), self.assertRaises(ValueError):
                tax.read_period(self.write_rules(line))

    def test_first_and_last_day_of_the_period_are_computed(self):
        for day in tax.read_period():
            trades, rates = self.one_day_trades(day)
            self.assertEqual(tax.compute_cases(trades, rates)["X"][tax.GAIN], D("100000"))

    def test_sale_settled_outside_the_period_is_an_error(self):
        start, end = tax.read_period()
        for day in [start - timedelta(days=1), end + timedelta(days=1)]:
            trades, rates = self.one_day_trades(day)
            with self.subTest(day=day), self.assertRaises(ValueError):
                tax.compute_cases(trades, rates)

    def test_sale_after_the_period_is_an_error_even_if_bought_inside(self):
        _, end = tax.read_period()
        inside, after = end.isoformat(), (end + timedelta(days=1)).isoformat()
        trades = [trade("매수", inside, 1, "100"), trade("매도", after, 1, "200")]
        with self.assertRaises(ValueError):
            tax.compute_cases(trades, {inside: D("1000"), after: D("1000")})

    def old_buy_and_sale_inside(self):
        """적용 기간이 시작되기 한 해쯤 전에 사서 기간의 첫날에 판 거래."""
        start, _ = tax.read_period()
        before, inside = (start - timedelta(days=300)).isoformat(), start.isoformat()
        trades = [trade("매수", before, 1, "100", "1"), trade("매도", inside, 1, "200", "2")]
        return trades, before, inside

    def test_bought_before_the_period_and_sold_inside_is_computed(self):
        trades, before, inside = self.old_buy_and_sale_inside()
        results = tax.compute_cases(trades, {before: D("900"), inside: D("1000")})
        # 매도 200,000 - 2,000, 매수는 산 날의 환율로 90,000 + 900
        self.assertEqual(results["X"][tax.GAIN], D("198000") - D("90900"))

    def test_old_buy_without_an_exchange_rate_is_an_error(self):
        trades, _, inside = self.old_buy_and_sale_inside()
        with self.assertRaises(KeyError):
            tax.compute_cases(trades, {inside: D("1000")})

    def test_old_buy_that_was_never_sold_does_not_stop_the_computation(self):
        trades, before, inside = self.old_buy_and_sale_inside()
        trades.append(trade("매수", before, 5, "700", stock="종목2"))
        results = tax.compute_cases(trades, {before: D("900"), inside: D("1000")})
        self.assertEqual(results["X"][tax.GAIN], D("198000") - D("90900"))

    def test_period_follows_the_rules_document_not_the_code(self):
        path = self.write_rules("| 적용 기간 | 2031-02-03 ~ 2031-11-30 (결제일 기준) |\n")
        trades, rates = self.one_day_trades(date(2031, 2, 3))
        self.assertEqual(tax.compute_cases(trades, rates, rules_file=path)["X"][tax.GAIN], D("100000"))
        start, _ = tax.read_period()
        trades, rates = self.one_day_trades(start)
        with self.assertRaises(ValueError):
            tax.compute_cases(trades, rates, rules_file=path)

    def test_script_does_not_write_the_year_itself(self):
        source = (ROOT / "scripts" / "overseas_stock_tax.py").read_text(encoding="utf-8")
        start, end = tax.read_period()
        for year in {str(start.year), str(end.year)}:
            self.assertNotIn(year, source)


class ScriptRulesTest(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "scripts" / "overseas_stock_tax.py").read_text(encoding="utf-8")

    def test_script_does_not_read_expected_values(self):
        self.assertNotIn("expected", self.source)

    def test_script_does_not_use_float(self):
        self.assertNotIn("float", self.source)

    def test_all_six_cases_are_computed_from_repository_files(self):
        results = tax.compute_cases()
        self.assertEqual(sorted(results), ["A", "B", "C", "D", "E", "F"])
        for case, result in results.items():
            with self.subTest(case=case):
                self.assertEqual(set(result), set(tax.COLUMNS) | {"인물"})
                for column in tax.COLUMNS:
                    self.assertIsInstance(result[column], D)

    # 잠겨 있을 때 금액을 내지 않는지는 tests/test_tax_answer.py 가 본다 (12월 10일에 옮김).


if __name__ == "__main__":
    unittest.main()
