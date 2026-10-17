"""Run another scratch script with every asyncio.run on a SelectorEventLoop (no policy API)."""

import asyncio
import runpy
import sys

_real_run = asyncio.run


def _run(main, *, debug=None, loop_factory=None):  # type: ignore[no-untyped-def]
    return _real_run(main, debug=debug, loop_factory=loop_factory or asyncio.SelectorEventLoop)


asyncio.run = _run  # type: ignore[assignment]
target = sys.argv[1]
sys.argv = sys.argv[1:]
runpy.run_path(target, run_name="__main__")
