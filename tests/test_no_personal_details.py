"""추적 파일에 사용자 개인과 관련된 글자가 없는지 본다 (사용자가 정함, 2026-12-13).

잡는 것:
- 홈 폴더 아래의 사용자 경로. 이름을 적어 두지 않고 모양으로 잡는다. `<저장소>`, `<사용자>` 같은 자리 표시는 통과한다.
- 메일 주소. 커밋에 붙는 noreply 주소와, 테스트가 지어낸 예시 도메인(example.com, .invalid)의 주소는 통과한다.
- claude.ai 링크.
- 기기를 가리키는 낱말.

WSL과 Windows는 여기서 보지 않는다. 그 둘은 기술 설명에도 쓰여서 사람이 문장을 읽고 가린다.
이 파일은 낱말 목록을 담고 있어 검사에서 뺀다. 실패해도 줄의 글은 찍지 않고 파일과 줄 번호만 찍는다.
"""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve().relative_to(ROOT).as_posix()

HOME_PATH = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+/")
MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
MAIL_LET_THROUGH = re.compile(r"^noreply@|@example\.(?:com|org|net)$|\.invalid$")
CLAUDE_AI_LINK = re.compile(r"claude\.ai/")
DEVICE_WORDS = ("노트북", "데스크톱", "데스크탑", "집 컴퓨터", "서버 쪽 작업 공간")


def problems_in(text):
    """글에서 걸리는 것의 (줄 번호, 갈래)를 돌려준다. 줄의 글은 돌려주지 않는다."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        if HOME_PATH.search(line):
            found.append((number, "홈 폴더 아래의 경로"))
        if any(not MAIL_LET_THROUGH.search(mail) for mail in MAIL.findall(line)):
            found.append((number, "메일 주소"))
        if CLAUDE_AI_LINK.search(line):
            found.append((number, "claude.ai 링크"))
        if any(word in line for word in DEVICE_WORDS):
            found.append((number, "기기 낱말"))
    return found


def tracked_files():
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout
    return [name for name in listed.split("\0") if name and name != THIS_FILE]


class CheckItselfTest(unittest.TestCase):
    """검사가 잡을 것을 잡고 보낼 것을 보내는지, 지어낸 글로 본다."""

    def test_a_path_under_a_home_folder_is_caught(self):
        self.assertEqual(problems_in("읽은 파일: /home/" + "someone" + "/work/a.md"), [(1, "홈 폴더 아래의 경로")])

    def test_a_placeholder_is_let_through(self):
        self.assertEqual(problems_in("`<저장소>/scripts/weekly.sh` 를 `-u <사용자>` 로 돌린다. `/home/…` 꼴"), [])

    def test_a_mail_address_is_caught_but_the_commit_one_is_not(self):
        self.assertEqual(problems_in("a.person" + "@" + "mail.test.kr"), [(1, "메일 주소")])
        self.assertEqual(problems_in("Co-Authored-By: Claude <noreply@anthropic.com>"), [])
        self.assertEqual(problems_in('user.email="nobody@example.invalid"'), [])

    def test_a_claude_ai_link_is_caught(self):
        self.assertEqual(problems_in("https://claude" + ".ai/artifact/x"), [(1, "claude.ai 링크")])

    def test_each_device_word_is_caught(self):
        for word in DEVICE_WORDS:
            self.assertEqual(problems_in(f"둘째 줄\n그때 {word}에서 했다")[0], (2, "기기 낱말"), word)

    def test_wsl_and_windows_are_not_looked_at(self):
        self.assertEqual(problems_in("Windows에서는 돌려 보지 않았다. WSL 안의 cron"), [])


class TrackedFilesTest(unittest.TestCase):
    def test_no_tracked_file_has_personal_details(self):
        if shutil.which("git") is None or not (ROOT / ".git").exists():
            self.skipTest("git 저장소가 아니거나 git 이 없다")
        found = []
        for name in tracked_files():
            try:
                text = (ROOT / name).read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            found += [f"{name}:{number} ({kind})" for number, kind in problems_in(text)]
        self.assertEqual(found, [], f"걸린 줄 {len(found)}개")


if __name__ == "__main__":
    unittest.main()
