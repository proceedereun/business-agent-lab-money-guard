# 테스트가 쓰는 가짜 페이지

주간 실행의 테스트(`tests/test_weekly_run.py`)가 인터넷 없이 돌도록 만들어 둔 가짜 자료다.
채널, 영상, 제목, 조문의 문장은 모두 지어낸 것이다. 실제 영상이나 실제 조문의 글이 아니다.

- `law-page.html` — 가짜 조문 페이지. 지어낸 문장 둘이 들어 있다.
- `law-page-changed.html` — 같은 페이지에서 문장 하나가 바뀐 것.
- `feed-first.xml` — 가짜 채널의 RSS. 영상 셋.
- `feed-later.xml` — 같은 채널의 다음 주 RSS. 앞의 셋에 새 영상 둘이 더 있다.
