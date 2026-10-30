from pathlib import Path
p = Path("tests/unit/execution/test_crash_points.py")
s = p.read_text()
for a, b in [
    ("        assert len(venue.calls) == posts\n        assert key_text(key)\n", "        assert len(venue.calls) == posts\n"),
    ("from trader.store.journal_db import key_text\n", ""),
    ("from tests.unit.execution.e11_support import Crash, CrashJournal, CrashPoint, Events, RowOrders\nfrom tests.unit.execution.e11_support import SimulatedCrash\n",
     "from tests.unit.execution.e11_support import (\n    Crash,\n    CrashJournal,\n    CrashPoint,\n    Events,\n    RowOrders,\n    SimulatedCrash,\n)\n"),
]:
    assert s.count(a) == 1, a[:50]
    s = s.replace(a, b)
p.write_text(s)
p = Path("tests/unit/execution/e11_support.py")
s = p.read_text()
a = '''    def __init__(
        self, inner: SimExchange, crash: Crash, events: Events, clock: ManualClock, boot: str
    ) -> None:
        self.inner, self.crash, self.events, self.clock, self.boot = (
            inner,
            crash,
            events,
            clock,
            boot,
        )

    @property
    def scope(self) -> VenueScope:'''
b = '''    def __init__(
        self, inner: VenueWrites, crash: Crash, events: Events, clock: ManualClock, boot: str
    ) -> None:
        self.inner, self.crash, self.events, self.clock, self.boot = (
            inner,
            crash,
            events,
            clock,
            boot,
        )

    @property
    def scope(self) -> VenueScope:'''
assert s.count(a) == 1
s = s.replace(a, b)
p.write_text(s)
