"""Desktop language preference and translations of application-owned strings."""

import locale
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

_language = "zh"


def get_language() -> str:
    return _language


def _preference(directory: Path | None) -> Path:
    if directory is None:
        from ..desktop_profile import data_directory

        directory = data_directory()
    return directory / "language.txt"


def load_language(directory: Path | None = None) -> str:
    try:
        value = _preference(directory).read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        value = ""
    if value not in ("zh", "en"):
        try:
            language = locale.getlocale()[0] or ""
        except (ValueError, locale.Error):
            language = ""
        value = "en" if language.lower().startswith("en") else "zh"
    set_language(value, persist=False)
    return value


def set_language(language: str, directory: Path | None = None, *, persist: bool = True) -> None:
    global _language
    if language not in ("zh", "en"):
        raise ValueError("Unsupported language")
    if persist:
        path = _preference(directory)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=".language-")
        try:
            with os.fdopen(fd, "w", encoding="ascii") as output:
                output.write(language)
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)
    _language = language


@contextmanager
def using_language(language: str) -> Iterator[None]:
    previous = get_language()
    set_language(language, persist=False)
    try:
        yield
    finally:
        set_language(previous, persist=False)


@lru_cache(maxsize=1)
def _english() -> dict[str, str]:
    from .desktop import MESSAGES as desktop
    from .messages import MESSAGES as messages
    from .runtime import MESSAGES as runtime
    from .tools import MESSAGES as tools
    from .tk import MESSAGES as tk

    return {**tk, **tools, **runtime, **messages, **desktop}


def variants(key: str) -> tuple[str, str]:
    """Recognize app-generated labels in older records, independently of display language."""
    return key, _english().get(key, key)


def prefixes(key: str) -> tuple[str, str]:
    """Match fixed prefixes in legacy tool errors without interpreting their details."""
    zh, en = variants(key)
    return zh.partition("{0}")[0], en.partition("{0}")[0]


def tr(key: str, /, *args: object, **kwargs: object) -> str:
    """Only pass source literals or known keys. User input belongs in arguments."""
    template = _english().get(key, key) if _language == "en" else key
    return template.format(*args, **kwargs) if args or kwargs else template
