from pathlib import Path

p = Path("src/trader_domain/market_ports.py")
s = p.read_text(encoding="utf-8")
old = '''    A test implementation advances a ``ManualClock``; the real one sleeps in the event loop. A
    deadline in the past returns at once. Timers are quantised to about 15.6 ms on Windows.
    """

    async def wait_until(self, deadline_mono_ns: int) -> None:
        """Return when the clock has reached ``deadline_mono_ns`` (or already had)."""
        ...
'''
new = '''    A test implementation advances a ``ManualClock``; the real one sleeps in the event loop.
    Timers are quantised to about 15.6 ms on Windows.

    ``wait_until`` ALWAYS yields to the event loop at least once, even for a deadline that has
    passed. The hub loops are "work; await wait_until(start + period)": when one pass overruns its
    period the deadline is already in the past, and an implementation that returned without a turn
    of the loop would livelock every other task (chunk B concurrency review F5). The production
    waiter does it and a test pins it (``tests/unit/ctl/test_market_real_wiring.py``); a test
    double may count its calls only if its callers are driven by something that yields.
    """

    async def wait_until(self, deadline_mono_ns: int) -> None:
        """Return when the clock has reached ``deadline_mono_ns`` (or already had), after one turn
        of the event loop at the least."""
        ...
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
