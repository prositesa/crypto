"""pytest plugin (scratch): every asyncio.run in the test process uses the Selector loop."""

import asyncio

_real_run = asyncio.run


def _selector_run(main, *, debug=None, loop_factory=None):  # type: ignore[no-untyped-def]
    return _real_run(main, debug=debug, loop_factory=loop_factory or asyncio.SelectorEventLoop)


asyncio.run = _selector_run  # type: ignore[assignment]


def pytest_report_header() -> str:
    return "H3 scratch: asyncio.run forced to SelectorEventLoop"
