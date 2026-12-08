"""서브에이전트 정의 파일의 모양을 확인한다."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import verdicts  # noqa: E402

AGENTS = ROOT / ".claude" / "agents"


def read_agent(name):
    text = (AGENTS / f"{name}.md").read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in front.strip().splitlines())
    return fields, body


class ResearcherAgentTest(unittest.TestCase):
    def setUp(self):
        self.fields, self.body = read_agent("researcher")

    def test_tools_are_web_search_and_web_page_reading_only(self):
        tools = [tool.strip() for tool in self.fields["tools"].split(",")]
        self.assertEqual(tools, ["WebSearch", "WebFetch"])
        self.assertEqual(self.fields["name"], "researcher")

    def test_is_not_pointed_at_answers_or_decisions(self):
        for word in ["tests/", "expected", "DECISIONS", "wrong", "STATUS", "wiki/"]:
            with self.subTest(word=word):
                self.assertNotIn(word, self.body)

    def test_answer_shape_matches_what_the_script_reads(self):
        for field in verdicts.REPORT_FIELDS:
            with self.subTest(field=field):
                self.assertIn(f'"{field}"', self.body)
        for verdict in ["통과", "탈락", "지난 기준", "확인 못 함"]:
            self.assertIn(f"`{verdict}`", self.body)

    def test_says_the_three_checks_and_no_answers_from_memory(self):
        for words in ["(ㄱ)", "(ㄴ)", "(ㄷ)", "기억으로 답하지 않는다", "2026년 거래에 적용되는 법", "law.go.kr", "nts.go.kr"]:
            with self.subTest(words=words):
                self.assertIn(words, self.body)


if __name__ == "__main__":
    unittest.main()
