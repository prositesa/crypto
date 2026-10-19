"""Deterministic eager-recv fairness/no-loss controls using genuine captured frames.

No timing threshold or transport yield is used. A call_soon heartbeat must progress before
the queue drains. Disabling only production sleep(0) must make that same control fail.
"""
import asyncio
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "stub"))
sys.path.insert(0, str(HERE.parent))
import xv_tops as xv
from tests.test_xv_tops import FakeFiles, FixedCheck


class ReadyWire:
    def __init__(self, frames, target=1024):
        self.frames, self.target, self.count = frames, target, 0
        self.done = asyncio.Event()
        self.response = type("Response", (), {"headers": {}})()
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return False
    async def send(self, raw):
        pass
    async def recv(self):
        if self.count == self.target:
            self.done.set()
            await asyncio.Future()
        raw = self.frames[self.count % len(self.frames)]
        self.count += 1
        return raw  # deliberately ALWAYS ready, with no transport-side scheduler yield


class ReadyQueueTests(unittest.TestCase):
    def test_every_receive_path_yields_and_disabled_yield_is_detected_without_losing_frames(self):
        captured = json.loads((HERE.parent / "test-inputs/ready-burst-frames.json").read_text())
        books = [frame["raw"] for frame in captured["books"]]
        modes = (("book", books), ("control", [captured["control"]["raw"]]),
                 ("malformed", ["not JSON", "pong"]), ("handler-error", books))
        for name, frames in modes:
            for disabled in (False, True):
                with self.subTest(mode=name, disable_yield=disabled):
                    async def run():
                        wire, progress = ReadyWire(frames), []
                        stop = asyncio.Event()
                        loop = asyncio.get_running_loop()
                        xv.LAG_FRAMES["binance"] = 0
                        def heartbeat():
                            if 0 < wire.count < wire.target:
                                progress.append(wire.count)
                            if not wire.done.is_set():
                                loop.call_soon(heartbeat)
                        original_sleep = asyncio.sleep
                        async def sleep(delay, *args, **kwargs):
                            if disabled and delay == 0:
                                return None
                            return await original_sleep(delay, *args, **kwargs)
                        handler = xv.BinanceFeed.handle
                        def handle(feed, *args):
                            if name == "handler-error":
                                raise ValueError("injected malformed frame")
                            return handler(feed, *args)
                        with mock.patch.object(xv.websockets, "connect", lambda *args, **kwargs: wire), \
                             mock.patch.object(xv.asyncio, "sleep", sleep), \
                             mock.patch.object(xv.BinanceFeed, "handle", handle), \
                             mock.patch.object(xv, "COUNTS", {v: [0, 0] for v in xv.VENUES}), \
                             mock.patch.object(xv, "LAG_FRAMES", {v: 0 for v in xv.VENUES}), \
                             mock.patch.object(xv.log, "disabled", True):
                            loop.call_soon(heartbeat)
                            task = asyncio.create_task(xv.run_venue("binance", FixedCheck([row["binance"] for row in xv.NAME_TABLE.values()]),
                                                       xv.Sink(FakeFiles()), stop, 1))
                            await asyncio.wait_for(wire.done.wait(), 5)
                            stop.set()
                            task.cancel()
                            result = await asyncio.gather(task, return_exceptions=True)
                            processed = xv.LAG_FRAMES["binance"]
                        self.assertEqual(wire.count, wire.target)
                        self.assertEqual(processed, wire.target)
                        self.assertTrue(all(not isinstance(item, BaseException) or isinstance(item, asyncio.CancelledError) for item in result))
                        self.assertEqual(bool(progress), not disabled, progress)
                        if progress:
                            self.assertLessEqual(max(b - a for a, b in zip([0, *progress], [*progress, wire.target])), 64)
                    asyncio.run(run())
