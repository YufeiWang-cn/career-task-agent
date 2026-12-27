"""在隔离目录内复现会话临时文件写完、发布前的并发操作。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch


@contextmanager
def during_session_write(
    directory: Path, session_id: str, intervene: Callable[[], object],
) -> Iterator[None]:
    """仅在目标会话的第一次临时写入后介入，允许另一实例正常保存。"""
    write = Path.write_text
    pattern = f".{session_id}.*.tmp"
    intervened = False

    def write_then_intervene(path, *args, **kwargs):
        nonlocal intervened
        result = write(path, *args, **kwargs)
        if not intervened and path.parent == directory and path.match(pattern):
            intervened = True
            intervene()
        return result

    with patch.object(Path, "write_text", new=write_then_intervene):
        yield
    if not intervened:
        raise AssertionError("未进入目标会话的临时写入阶段")
    if any(directory.glob(pattern)):
        raise AssertionError("目标会话的临时文件未清理")
