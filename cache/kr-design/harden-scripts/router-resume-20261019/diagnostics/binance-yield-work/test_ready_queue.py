"""Binance16 and other64 ready-receive fairness, no-loss and real due-timer controls.

No wall-time assertion: a virtual clock advances100us per received frame for the due-timer
control. Network and live locks are never opened. All genuine fixture bytes stay unchanged.
"""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'stub'))
sys.path.insert(0, str(HERE.parent))
import xv_tops as xv


class Files:
    def __init__(self): self.rows = []
    def write(self, row, at_ms): self.rows.append(json.loads(row))
    def sync(self, force=False): pass
    def close(self): pass

class ReadyWire:
    def __init__(self, frames, target):
        self.frames, self.target, self.count = frames, target, 0
        self.done = asyncio.Event()
        self.response = type('Response', (), {'headers': {}})()
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def send(self, text): pass
    async def recv(self):
        if self.count == self.target:
            self.done.set()
            await asyncio.Future()
        raw = self.frames[self.count % len(self.frames)]
        self.count += 1
        return raw

def names(xv):
    class Names:
        async def accepted(self, venue, stop):
            return [row[venue] for row in xv.NAME_TABLE.values()]
    return Names()

async def control(xv, venue, frames, *, disabled=False, handler_error=False, target=1024, virtual_timer=False):
    wire, progress, files = ReadyWire(frames, target), [], Files()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    original_sleep = asyncio.sleep
    original_clock = loop.time
    timer_observed = None
    timer_task = None
    if virtual_timer:
        epoch = original_clock()
        loop.time = lambda: epoch + wire.count * .0001
        async def observer():
            await original_sleep(.010)
            return wire.count
        timer_task = asyncio.create_task(observer())
        await original_sleep(0)  # arm the real due-timer callback before producing frames
    async def sleep(delay, *args, **kwargs):
        if disabled and delay == 0: return None
        return await original_sleep(delay, *args, **kwargs)
    def heartbeat():
        if 0 < wire.count < target: progress.append(wire.count)
        if not wire.done.is_set(): loop.call_soon(heartbeat)
    class AuditedSink(xv.Sink):
        def __init__(self):
            super().__init__(files)
            self.calls, self.digest = 0, hashlib.sha256()
        def top(self, venue, symbol, state, exchange_ts, rt_ns):
            self.calls += 1
            self.digest.update(json.dumps([venue, symbol, state, exchange_ts], separators=(',', ':')).encode())
            return super().top(venue, symbol, state, exchange_ts, rt_ns)
    sink = AuditedSink()
    feed_class = xv.FEEDS[venue]
    original_handle = feed_class.handle
    def handle(feed, *args):
        if handler_error: raise ValueError('injected malformed frame')
        return original_handle(feed, *args)
    with mock.patch.object(xv.websockets, 'connect', lambda *a, **k: wire), \
         mock.patch.object(xv.asyncio, 'sleep', sleep), \
         mock.patch.object(feed_class, 'handle', handle), \
         mock.patch.object(xv, 'COUNTS', {v: [0, 0] for v in xv.VENUES}), \
         mock.patch.object(xv, 'LAG_FRAMES', {v: 0 for v in xv.VENUES}), \
         mock.patch.object(xv.log, 'disabled', True):
        loop.call_soon(heartbeat)
        task = asyncio.create_task(xv.run_venue(venue, names(xv), sink, stop, 1))
        await asyncio.wait_for(wire.done.wait(), 5)
        if timer_task is not None: timer_observed = await timer_task
        stop.set(); task.cancel()
        results = await asyncio.gather(task, return_exceptions=True)
        sink.close(xv.now_ns())
        processed = xv.LAG_FRAMES[venue]
    loop.time = original_clock
    gaps = [b-a for a,b in zip([0, *progress], [*progress, target])]
    return {'received':wire.count, 'processed':processed, 'progress':bool(progress),
            'max_frame_gap':max(gaps), 'due_timer_received_count':timer_observed,
            'top_calls':sink.calls, 'top_semantic_sha256':sink.digest.hexdigest(),
            'top_rows':sum('bid' in row for row in files.rows),
            'errors':[str(r) for r in results if isinstance(r, BaseException) and not isinstance(r, asyncio.CancelledError)]}

class ReadyQueueTests(unittest.TestCase):
    def modes(self):
        fixture = json.loads((HERE.parent / 'test-inputs/ready-burst-frames.json').read_bytes())
        books = [row['raw'] for row in fixture['books']]
        return [('book', books, False), ('control', [fixture['control']['raw']], False),
                ('malformed', ['not JSON', 'pong'], False), ('handler-error', books, True)]

    def test_every_receive_path_yields_and_bypass_is_detected_without_loss(self):
        for name, frames, handler_error in self.modes():
            with self.subTest(mode=name):
                new = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error))
                disabled = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error, disabled=True))
                for result in (new, disabled):
                    self.assertEqual((result['received'], result['processed']), (1024, 1024))
                    self.assertEqual(result['errors'], [])
                self.assertTrue(new['progress'])
                self.assertLessEqual(new['max_frame_gap'], 16)
                self.assertFalse(disabled['progress'])
                self.assertEqual(new['top_calls'], disabled['top_calls'])
                self.assertEqual(new['top_semantic_sha256'], disabled['top_semantic_sha256'])
                if name == 'book':
                    self.assertEqual(new['top_calls'], 1024)
                    self.assertGreater(new['top_rows'], 0)

    def test_other_venues_keep_exact64_progress_bound(self):
        for venue in ('bybit', 'okx', 'kraken'):
            with self.subTest(venue=venue):
                result = asyncio.run(control(xv, venue, ['not JSON', 'pong']))
                self.assertEqual((result['received'], result['processed']), (1024, 1024))
                self.assertEqual(result['max_frame_gap'], 64)
                self.assertEqual(result['errors'], [])

    def test_newly_due_real_sleep_timer_has_bounded_frame_delay(self):
        for name, frames, handler_error in self.modes():
            with self.subTest(mode=name):
                new = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error, virtual_timer=True))
                disabled = asyncio.run(control(xv, 'binance', frames, handler_error=handler_error, virtual_timer=True, disabled=True))
                self.assertLessEqual(new['due_timer_received_count'], 148)
                self.assertEqual(disabled['due_timer_received_count'], 1024)
                self.assertEqual((new['received'], new['processed']), (1024, 1024))
                self.assertEqual(new['errors'], [])
                self.assertEqual(new['top_semantic_sha256'], disabled['top_semantic_sha256'])


if __name__ == '__main__': unittest.main()
