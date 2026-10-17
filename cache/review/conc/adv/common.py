"""Common setup of the concurrency adversary scripts (scratch, review label conc).

Imports resolve to the COPY under .cache/review/conc/work (src and the repo root for `tests`).
"""

import asyncio
import gc
import os
import sys
import warnings

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(ROOT), "work")
for path in (os.path.join(WORK, "src"), WORK):
    if path not in sys.path:
        sys.path.insert(0, path)

warnings.simplefilter("error")


class LoopWatch:
    """Collects what the event loop would only log: unretrieved exceptions, never-awaited."""

    def __init__(self) -> None:
        self.reports: list[str] = []

    def install(self) -> None:
        loop = asyncio.get_running_loop()

        def handler(_loop: asyncio.AbstractEventLoop, context: dict) -> None:
            self.reports.append(f"{context.get('message')}: {context.get('exception')!r}")

        loop.set_exception_handler(handler)


def other_tasks() -> list[asyncio.Task]:
    me = asyncio.current_task()
    return [t for t in asyncio.all_tasks() if t is not me and not t.done()]


def describe(tasks: list[asyncio.Task]) -> list[str]:
    return [t.get_name() for t in tasks]


def run(coro):
    try:
        return asyncio.run(coro)
    finally:
        gc.collect()
