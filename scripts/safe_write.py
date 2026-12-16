"""파일을 통째로 바꿔 쓴다. 쓰다가 실패하면 원래 파일이 그대로 남는다 (사용자가 정함, 2026-12-15).

같은 폴더의 임시 파일에 끝까지 쓴 뒤 이름을 바꿔치기한다. UTF-8로 적을 수 없는 글자가 있으면 아무 파일도 건드리지 않고 멈춘다.
상태 파일, 대기 항목 파일 둘, 묻는 명령의 기록이 이 길로 쓴다. 세법 규칙도 계산도 여기에는 없다.
"""

import os
import uuid
from pathlib import Path


def replace_text(path, text):
    _replace(path, text.encode("utf-8"))


def add_line(path, line):
    """파일의 끝에 한 줄을 더한다. 있던 글은 읽은 그대로 다시 쓴다."""
    new = line.encode("utf-8") + b"\n"
    path = Path(path)
    before = path.read_bytes() if path.exists() else b""
    if before and not before.endswith(b"\n"):
        before += b"\n"
    _replace(path, before + new)


def _replace(path, content):
    path = Path(os.path.realpath(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(part, "xb") as out:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        if path.exists():
            os.chmod(part, path.stat().st_mode & 0o777)
        os.replace(part, path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
