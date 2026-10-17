"""Run every asyncio.run of the tests on the Selector loop instead of the Proactor loop."""
import asyncio
_orig = asyncio.run
def _run(main, *, debug=None, loop_factory=None):
    return _orig(main, debug=debug, loop_factory=loop_factory or asyncio.SelectorEventLoop)
asyncio.run = _run
def pytest_report_header(config):
    return "H3: asyncio.run forced onto SelectorEventLoop"
