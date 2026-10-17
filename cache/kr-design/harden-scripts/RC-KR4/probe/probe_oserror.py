"""Probe: does an OSError from the day file in the reconnect path end a venue task for good?"""
import asyncio, json, sys
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/recorder/tests/stub")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/recorder/tests")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO/.cache/recorder")
from unittest import mock
import xv_tops as xv
import test_xv_tops as t

MS = 1_000_000
class FailingFiles(t.FakeFiles):
    def __init__(self, clock, fail_after):
        super().__init__(clock)
        self.fail_after = fail_after
    def write(self, line, at_ms):
        if len(self.lines) >= self.fail_after:
            raise OSError(28, "No space left on device")
        super().write(line, at_ms)

def main():
    start = t.VenueLoopTests.START
    clock = [start * MS]
    files = FailingFiles(clock, 2)
    sink = xv.Sink(files)
    async def scenario():
        stop = asyncio.Event()
        frames = [(start + 1000, t.binance_frame("BTCUSDT", "1", "2")),
                  (start + 1010, t.binance_frame("BTCUSDT", "1", "3")),   # pending (inside 100 ms)
                  (start + 1020, t.binance_frame("ETHUSDT", "5", "6"))]   # write fails here -> reconnect
        socks = [t.FakeSocket(clock, frames), t.FakeSocket(clock, [(start + 9000, t.binance_frame("BTCUSDT", "1", "4"))], stop)]
        fake = t.FakeVenue(socks)
        with mock.patch.object(xv.websockets, "connect", fake.connect), mock.patch.object(xv, "now_ns", lambda: clock[0]), \
                mock.patch.object(xv, "RECONNECT_FIRST_S", 0.0):
            try:
                await asyncio.wait_for(xv.run_venue("binance", t.FixedCheck(["BTCUSDT", "ETHUSDT"]), sink, stop, start - 1), 5)
                print("run_venue returned; connections:", len(fake.urls))
            except Exception as exc:
                print("run_venue DIED:", type(exc).__name__, exc, "connections:", len(fake.urls))
    asyncio.run(scenario())
main()
