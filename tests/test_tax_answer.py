"""계산 스크립트가 금액을 내도 되는지, 금액마다 근거와 갈래를 붙이는지 확인한다.

금액이 검산용 값과 같은지는 tests/test_expected_values.py 가 본다. 여기서는 금액을 적지 않는다.
"""

import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import overseas_stock_tax as tax  # noqa: E402
import sample_person  # noqa: E402

REAL = tax.RULES_FILE.read_text(encoding="utf-8")
KINDS = {tax.VERIFIED, tax.ARTICLE, tax.USER, tax.UNCHECKED}


def lines_without(text, start):
    """start 로 시작하는 줄 하나를 뺀 글. 그런 줄이 꼭 하나 있어야 한다."""
    lines = text.split("\n")
    hits = [line for line in lines if line.startswith(start)]
    assert len(hits) == 1, (start, len(hits))
    return "\n".join(line for line in lines if not line.startswith(start))


class Base(unittest.TestCase):
    def rules(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "rules.md"
        path.write_text(text, encoding="utf-8")
        return path

    def printed(self, *args, **options):
        out = io.StringIO()
        with redirect_stdout(out):
            tax.main(*args, **options)
        return out.getvalue()


class LockTest(Base):
    def locked_rules(self):
        return self.rules(re.sub(r"(?m)^\| 검증 상태 \|.*$", "| 검증 상태 | **검증 전.** 지어낸 글이다. |", REAL))

    def test_no_amounts_while_the_rule_document_says_not_verified(self):
        with self.assertRaises(tax.Locked):
            tax.answer_cases(rules_file=self.locked_rules())

    def test_running_the_script_prints_no_amounts_while_locked(self):
        text = self.printed(rules_file=self.locked_rules())
        self.assertIn("검증 전", text)
        self.assertFalse(any(ch.isdigit() for ch in text))

    def test_other_states_that_are_not_open_stay_locked(self):
        for state in ["다시 검증 필요", "", "지어낸 상태"]:
            with self.subTest(state=state), self.assertRaises(tax.Locked):
                tax.answer_cases(rules_file=self.rules(re.sub(r"(?m)^\| 검증 상태 \|.*$", f"| 검증 상태 | {state} |", REAL)))

    def test_state_comes_from_the_document_not_the_code(self):
        source = Path(tax.__file__).read_text(encoding="utf-8")
        self.assertNotIn("RULES_VERIFIED = True", source)
        self.assertTrue(tax.answer_cases())  # 진짜 규칙 문서로는 금액이 나온다


class MissingRuleTest(Base):
    def test_no_amounts_when_a_needed_rule_is_not_in_the_document(self):
        missing = {
            "검증을 통과한 주장 하나": "| C03 |",
            "조문 하나": "| 국고금의 수입은 10원 미만을 버린다.",
            "정한 방식 하나": "6. 납부할 세액은",
            "법으로 확인하지 않은 방식 하나": "12. 같은 날에",
        }
        for name, start in missing.items():
            with self.subTest(what=name):
                path = self.rules(lines_without(REAL, start))
                with self.assertRaises(tax.MissingRule):
                    tax.answer_cases(rules_file=path)
                text = self.printed(rules_file=path)
                self.assertNotRegex(text, r"\d{4,}|\d,\d{3}|\d원", "금액처럼 생긴 수가 있으면 안 된다")

    def test_every_needed_rule_is_in_the_real_document(self):
        basis = tax.read_basis()
        for column in tax.COLUMNS:
            self.assertTrue(tax.bases_of(column, basis))


class MissingLinkTest(Base):
    """주장과 조문에서 온 근거는 링크가 비어 있으면 금액을 내지 않고 멈춘다 (사용자가 정함, 2026-12-13).

    규칙 문서를 지어낸 자리에 베껴 링크만 지운다. 진짜 규칙 문서는 건드리지 않는다.
    """

    CLAIM_LINK = "https://law.go.kr/LSW/lsLawLinkInfo.do?lsJoLnkSeq=1000383716&chrClsCd=010202"  # C03 의 줄
    ARTICLE_LINK = "[조문](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1031453575)"  # 국고금 관리법 제47조 제1항의 줄

    def without_link(self, link, instead="", start="| C03 |"):
        """start 로 시작하는 한 줄에서만 링크를 지운다."""
        lines = REAL.split("\n")
        hits = [index for index, line in enumerate(lines) if line.startswith(start) and link in line]
        self.assertEqual(len(hits), 1)
        lines[hits[0]] = lines[hits[0]].replace(link, instead)
        return self.rules("\n".join(lines))

    def check_stops(self, path, name):
        with self.assertRaises(tax.MissingRule) as caught:
            tax.answer_cases(rules_file=path)
        self.assertIn("링크", str(caught.exception))
        self.assertIn(name, str(caught.exception))
        text = self.printed(rules_file=path)
        self.assertIn("금액을 내지 않는다", text)
        self.assertIn(name, text)
        self.assertNotRegex(text, r"\d{4,}|\d,\d{3}|\d원", "금액처럼 생긴 수가 있으면 안 된다")

    def test_a_claim_without_a_link_stops_every_amount(self):
        self.check_stops(self.without_link(self.CLAIM_LINK), "주장 C03")

    def test_an_article_without_a_link_stops_every_amount(self):
        self.check_stops(self.without_link(self.ARTICLE_LINK, "조문", start="| 국고금의 수입은"), "국고금 관리법 제47조 제1항")

    def test_words_that_are_not_a_link_do_not_count_as_a_link(self):
        self.check_stops(self.without_link(self.CLAIM_LINK, "없음"), "주장 C03")

    def test_methods_set_by_the_user_have_no_link_and_still_give_amounts(self):
        answers = tax.answer_cases()
        methods = [one for answer in answers.values() for amount in answer["금액"].values() for one in amount["근거"] if one["갈래"] in (tax.USER, tax.UNCHECKED)]
        self.assertTrue(methods)
        self.assertTrue(all(one["링크"] == "" for one in methods))

    def test_every_claim_and_article_basis_in_the_real_document_has_a_link(self):
        for answer in tax.answer_cases().values():
            for amount in answer["금액"].values():
                for one in amount["근거"]:
                    if one["갈래"] in (tax.VERIFIED, tax.ARTICLE):
                        self.assertRegex(one["링크"], r"^https?://")


class PeriodTest(Base):
    def test_no_amounts_for_a_sale_outside_the_period(self):
        _, end = tax.read_period()
        day = (end + timedelta(days=1)).isoformat()
        base = dict(case="X", person="가상", account="계좌1", stock="종목1", shares=D(1), price=D(100), fee=D(0))
        trades = [dict(base, side="매수", date=day, amount=D(100)), dict(base, side="매도", date=day, amount=D(200))]
        with self.assertRaises(ValueError):
            tax.answer_cases(trades, {day: D("1000")})


class BasisTest(Base):
    def setUp(self):
        self.answers = tax.answer_cases()

    def test_six_cases_with_the_same_amounts_as_the_computation(self):
        computed = tax.compute_cases()
        self.assertEqual(sorted(self.answers), ["A", "B", "C", "D", "E", "F"])
        for case, answer in self.answers.items():
            for column in tax.COLUMNS:
                with self.subTest(case=case, column=column):
                    self.assertEqual(answer["금액"][column]["값"], computed[case][column])

    def test_every_amount_has_bases_with_a_kind_and_an_official_link(self):
        for case, answer in self.answers.items():
            for column in tax.COLUMNS:
                with self.subTest(case=case, column=column):
                    bases = answer["금액"][column]["근거"]
                    self.assertTrue(bases)
                    for one in bases:
                        self.assertIn(one["갈래"], KINDS)
                        self.assertTrue(one["근거"])
                    links = [one["링크"] for one in bases if one["링크"]]
                    self.assertTrue(links, "공식 자료의 링크가 하나도 없다")
                    for link in links:
                        self.assertRegex(link, r"^https?://(www\.)?law\.go\.kr/")

    def test_only_claims_in_the_verified_table_are_called_verified(self):
        basis = tax.read_basis()
        for column in tax.COLUMNS:
            for (where, key), one in zip(tax.NEEDS[column], tax.bases_of(column, basis)):
                with self.subTest(column=column, key=key):
                    if where == tax.FROM_CLAIM:
                        self.assertEqual(one["갈래"], tax.VERIFIED)
                        self.assertIn(key, basis["주장"])
                    elif where == tax.FROM_ARTICLE:
                        self.assertEqual(one["갈래"], tax.ARTICLE)
                    else:
                        self.assertIn(one["갈래"], {tax.USER, tax.UNCHECKED})

    def test_an_article_or_a_method_cannot_be_asked_for_as_a_verified_claim(self):
        """조문이나 정한 방식을 '검증 통과' 자리에서 찾으면 없다고 나온다. 표에 올라간 주장만 그 자리에 있다."""
        basis = tax.read_basis()
        for key in ["국고금 관리법 제47조 제1항", "소득세법 시행령 제162조 제5항", "5", 5]:
            with self.subTest(key=key), self.assertRaises(tax.MissingRule):
                tax.find_basis(tax.FROM_CLAIM, key, basis)

    def test_methods_marked_as_not_checked_against_the_law_say_so(self):
        basis = tax.read_basis()
        kinds = {number: tax.find_basis(tax.FROM_METHOD, number, basis)["갈래"] for number in basis["방식"]}
        self.assertEqual({number for number, kind in kinds.items() if kind == tax.UNCHECKED}, {11, 12, 13})
        self.assertEqual(kinds[1], tax.USER)

    def test_printed_answer_shows_amounts_links_kinds_and_national_tax_only(self):
        text = self.printed(["A"])
        self.assertIn("사례 A", text)
        self.assertNotIn("사례 B", text)
        self.assertIn("국세", text)
        self.assertIn("지방소득세는 내지 않는다", text)
        for column in tax.COLUMNS:
            self.assertIn(column.replace(" (원)", ""), text)
        for kind in KINDS:
            self.assertIn(kind, text)
        self.assertIn("law.go.kr", text)
        self.assertEqual(len(self.printed().split("사례 ")) - 1 >= 6, True)


class HeadStateTest(unittest.TestCase):
    def setUp(self):
        self.basis = tax.read_basis()
        self.state = self.basis["검증 상태"]

    def test_state_does_not_claim_the_whole_document_is_verified(self):
        self.assertTrue(self.state.lstrip("*").startswith(tax.PARTLY))
        self.assertNotIn("검증 통과", self.state)

    def test_state_says_how_many_claims_went_up_and_what_was_not_reviewed(self):
        said = re.search(r"주장은 (\d+)개", self.state)
        self.assertTrue(said)
        self.assertEqual(int(said.group(1)), len(self.basis["주장"]))
        for piece in ["연구·검토를 거치지 않은", "사용자가 정한 방식", "법으로 확인하지 않"]:
            self.assertIn(piece, self.state)

    def test_state_says_the_real_number_of_articles_and_names_each_of_them(self):
        articles = self.basis["조문"]
        words = {4: "넷", 5: "다섯", 6: "여섯"}
        said = re.findall(r"조문 (하나|둘|셋|넷|다섯|여섯|일곱|\d+개)", self.state)
        self.assertTrue(said)
        self.assertEqual(set(said), {words[len(articles)]}, "검증 상태 글의 조문 수가 「법이 정한 것」의 조문 수와 다르다")
        for name in articles:
            for number in re.findall(r"제\d+조(?:의\d+)?", name):
                with self.subTest(name=name):
                    self.assertIn(number, self.state)


if __name__ == "__main__":
    unittest.main()
