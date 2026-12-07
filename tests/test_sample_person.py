"""가상 인물 상황 파일의 모양을 확인한다. 세금 계산은 여기서 보지 않는다."""

import sys
import unittest
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sample_person as sp  # noqa: E402

PEOPLE = {"A": "김하늘", "B": "이도윤", "C": "박서연", "D": "정민재", "E": "최유나", "F": "한지호"}


class OverseasStockTradesTest(unittest.TestCase):
    def setUp(self):
        self.trades = sp.read_trades()
        self.rates = sp.read_rates()

    def test_cases_a_to_f_each_have_one_person(self):
        people = defaultdict(set)
        for trade in self.trades:
            people[trade["case"]].add(trade["person"])
        self.assertEqual({case: {name} for case, name in PEOPLE.items()}, dict(people))

    def test_side_is_buy_or_sell(self):
        for trade in self.trades:
            self.assertIn(trade["side"], [sp.BUY, sp.SELL])

    def test_amount_is_shares_times_price(self):
        for number, trade in enumerate(self.trades, 1):
            with self.subTest(row=number, case=trade["case"]):
                self.assertEqual(trade["amount"], trade["shares"] * trade["price"])

    def test_amounts_are_read_without_float(self):
        for trade in self.trades:
            self.assertIsInstance(trade["amount"], Decimal)
            self.assertIsInstance(trade["fee"], Decimal)

    def test_every_settlement_day_has_a_given_exchange_rate(self):
        for trade in self.trades:
            with self.subTest(case=trade["case"], date=trade["date"]):
                self.assertTrue(trade["date"].startswith("2026-"))
                self.assertIn(trade["date"], self.rates)

    def test_nothing_is_sold_before_it_is_bought(self):
        held = defaultdict(Decimal)
        ordered = sorted(self.trades, key=lambda t: (t["date"], t["side"] == sp.SELL))
        for trade in ordered:
            key = (trade["case"], trade["account"], trade["stock"])
            held[key] += trade["shares"] if trade["side"] == sp.BUY else -trade["shares"]
            self.assertGreaterEqual(held[key], 0, f"{key}: 가진 것보다 많이 팔았다")

    def test_file_says_the_people_are_made_up(self):
        text = (sp.SAMPLE_DIR / sp.TRADES_FILE).read_text(encoding="utf-8")
        self.assertIn("가상", text)


if __name__ == "__main__":
    unittest.main()
