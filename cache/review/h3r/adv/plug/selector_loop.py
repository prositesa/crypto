"""pytest plugin (H3 scratch): every asyncio.run in the process uses SelectorEventLoop.

No event loop policy is touched: asyncio.run is wrapped to pass loop_factory. The plugin also
counts the loops it built so the run can prove it was in effect.
"""

import asyncio

_real_run = asyncio.run
BUILT = {"selector_loops": 0}


def _factory() -> asyncio.AbstractEventLoop:
    BUILT["selector_loops"] += 1
    return asyncio.SelectorEventLoop()


def _run(main, *, debug=None, loop_factory=None):  # type: ignore[no-untyped-def]
    return _real_run(main, debug=debug, loop_factory=loop_factory or _factory)


asyncio.run = _run  # type: ignore[assignment]


def pytest_terminal_summary(terminalreporter):  # type: ignore[no-untyped-def]
    terminalreporter.write_line(f"H3 selector plugin: {BUILT['selector_loops']} SelectorEventLoop runs")
