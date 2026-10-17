"""H3 review plugin: report what filterwarnings=error cannot see.

* every record of the 'asyncio' logger (task destroyed but pending, exception never retrieved,
  exception in callback, slow callback in debug mode, unclosed transport) with the test id
* every other log record at WARNING or above produced while a test runs
* thread exceptions
* at the end of each test: tasks still alive on no loop are invisible, so the plugin only reports
  records; run with  -X dev  for debug-mode messages.

Usage: python -X utf8 -m pytest -p h3log ...   (PYTHONPATH must contain this directory)
"""

import logging
import os
import sys
import threading
from pathlib import Path

import pytest

RECORDS: list[tuple[str, str, str, str]] = []
THREADS: list[tuple[str, str]] = []
CURRENT = ["<none>"]


class _Handler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = record.getMessage()
        except Exception as error:  # noqa: BLE001
            text = f"<unformattable {error!r}>"
        extra = ""
        if record.exc_info and record.exc_info[1] is not None:
            extra = f" | exc={type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
        RECORDS.append((CURRENT[0], record.name, record.levelname, (text + extra)[:400]))


def pytest_configure(config: pytest.Config) -> None:
    handler = _Handler(level=logging.WARNING)
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    asyncio_logger = logging.getLogger("asyncio")
    asyncio_logger.setLevel(logging.DEBUG if sys.flags.dev_mode else logging.WARNING)

    def hook(args: threading.ExceptHookArgs) -> None:
        THREADS.append((CURRENT[0], f"{args.exc_type.__name__}: {args.exc_value}"))

    threading.excepthook = hook


def pytest_runtest_setup(item: pytest.Item) -> None:
    CURRENT[0] = item.nodeid


def pytest_runtest_call(item: pytest.Item) -> None:
    CURRENT[0] = item.nodeid


def pytest_unconfigure(config: pytest.Config) -> None:
    out = os.environ.get("H3LOG_OUT")
    lines = [f"{len(RECORDS)} log records, {len(THREADS)} thread exceptions"]
    seen: dict[tuple[str, str, str], int] = {}
    for test, name, level, text in RECORDS:
        key = (name, level, text[:160])
        seen[key] = seen.get(key, 0) + 1
    for (name, level, text), count in sorted(seen.items(), key=lambda kv: -kv[1]):
        first = next(t for t, n, lv, tx in RECORDS if (n, lv, tx[:160]) == (name, level, text))
        lines.append(f"{count:5d} {level:8s} {name}: {text}   [first: {first}]")
    for test, text in THREADS:
        lines.append(f"THREAD {test}: {text}")
    if out:
        Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        print("\n".join(lines))
