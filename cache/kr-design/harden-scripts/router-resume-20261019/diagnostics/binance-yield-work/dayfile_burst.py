"""Compare frozen64 vs proposed Binance16 with real Sink/DayFile/flusher/lag.

Offline genuine ready-only frames; scratch filesystem is reported. This is a scoped
diagnostic, not the native paced benchmark or live/NVMe acceptance.
"""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yield_controls import BASE, BASELINE_SHA, CANDIDATE_SHA, ReadyWire, load, names

BUNDLE_SHA = '00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f'


async def case(candidate, frames, target, directory, guard_path=None):
    xv = load(candidate)
    with tempfile.TemporaryDirectory(prefix='binance-yield-', dir=directory) as temp:
        root = Path(temp)
        xv.ROOT = root
        guard = xv.ReserveGuard(path_of=lambda: guard_path) if guard_path is not None else None
        files = xv.DayFile(root / 'xv/binance', guard)
        class AuditedSink(xv.Sink):
            def __init__(self):
                super().__init__(files, guard=guard)
                self.top_calls, self.semantic_digest = 0, hashlib.sha256()
            def top(self, venue, symbol, state, exchange_ts, rt_ns):
                self.top_calls += 1
                self.semantic_digest.update(repr((venue, symbol, state, exchange_ts)).encode())
                return super().top(venue, symbol, state, exchange_ts, rt_ns)
        sink, stop = AuditedSink(), asyncio.Event()
        wire, delays, progress, active = ReadyWire(frames, target), [], [], True
        async def sampler():
            while active:
                before = time.perf_counter()
                await asyncio.sleep(.010)
                delays.append(max(0, (time.perf_counter()-before-.010)*1000))
        async def sentinel():
            while active:
                await asyncio.sleep(.001)
                progress.append(wire.count)
        with mock.patch.object(xv.websockets, 'connect', lambda *a, **k: wire), \
             mock.patch.object(xv.log, 'disabled', True):
            tasks = [asyncio.create_task(sampler()), asyncio.create_task(sentinel()),
                     asyncio.create_task(xv.flusher(sink, stop)),
                     asyncio.create_task(xv.lag_reporter(sink, 'binance', stop, every_s=.25))]
            await asyncio.sleep(0)
            begin, cpu = time.perf_counter(), xv.cpu_seconds()
            task = asyncio.create_task(xv.run_venue('binance', names(xv), sink, stop, xv.now_ms()))
            tasks.append(task)
            await asyncio.wait_for(wire.done.wait(), 30)
            elapsed, used = time.perf_counter()-begin, xv.cpu_seconds()-cpu
            await asyncio.sleep(.025)  # retain terminal delayed timer sample
            active = False; stop.set()
            for task in tasks: task.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            sink.close(xv.now_ns())  # final production flush/fsync before readback
        rows, total_bytes = [], 0
        for path in (root / 'xv/binance').glob('*.jsonl'):
            total_bytes += path.stat().st_size
            rows.extend(json.loads(line) for line in path.read_text().splitlines())
        lag = [row for row in rows if row.get('lag') == 'binance']
        top = [row for row in rows if 'bid' in row]
        processed = sum(row['frames'] for row in lag) + xv.LAG_FRAMES.get('binance', 0)
        required = {row['binance'] for row in xv.NAME_TABLE.values()}
        symbols = {row['symbol'] for row in top}
        errors = [str(r) for r in results if isinstance(r, BaseException) and not isinstance(r, asyncio.CancelledError)]
        stat = os.statvfs(root)
        result = {'source_sha256':CANDIDATE_SHA if candidate else BASELINE_SHA,
                  'binance_yield_every':16 if candidate else 64, 'received':wire.count, 'processed':processed,
                  'target':target, 'delivery_s':elapsed, 'cpu_s':used, 'cpu_cores':used/elapsed,
                  'sampler_p99_ms':xv.percentile(delays,99), 'sampler_max_ms':max(delays), 'sampler_samples':len(delays),
                  'progress_ticks_during_delivery':sum(0 < count < target for count in progress),
                  'production_lag_p99_ms':[row['loop_p99_ms'] for row in lag], 'production_lag_window_s':.25,
                  'semantic_top_calls':sink.top_calls, 'semantic_top_sha256':sink.semantic_digest.hexdigest(),
                  'reserve_guard':{'path':str(guard_path), 'paused':guard.paused} if guard is not None else None,
                  'top_rows_readback':len(top), 'symbol_coverage':sorted(symbols),
                  'scratch_bytes':total_bytes, 'task_errors':errors,
                  'storage':{'path':str(root), 'device':root.stat().st_dev, 'fsid':stat.f_fsid,
                             'block_size':stat.f_bsize, 'fsync_every_s':xv.FSYNC_EVERY_S}}
        assert wire.count == processed == target and symbols == required and not errors, result
        return result


def deny_network(event, args):
    if event in {'socket.connect', 'socket.bind', 'socket.sendto', 'socket.getaddrinfo'}:
        raise AssertionError('network forbidden')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frames', type=int, default=120000)
    parser.add_argument('--output-root', type=Path)
    args = parser.parse_args()
    if not 30000 <= args.frames <= 1000000: parser.error('bounded frame count required')
    raw = (BASE / 'harness-work/xv_replay_frames.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BUNDLE_SHA
    frames = [row['raw'] for row in json.loads(raw)['venues']['binance']['frames']]
    sys.addaudithook(deny_network)
    results = [asyncio.run(case(candidate, frames, args.frames, args.output_root)) for candidate in (False, True)]
    assert results[0]['semantic_top_calls'] == results[1]['semantic_top_calls']
    assert results[0]['semantic_top_sha256'] == results[1]['semantic_top_sha256']
    print(json.dumps({'schema':1,'python':sys.version,'bundle_sha256':BUNDLE_SHA,'cases':results,
        'scope':'Production Sink/DayFile/fsync/flusher/lag code with observational top-call count/digest subclass; observer CPU included. Ready-only transport, fixed accepted names, no network/locks/main/maintenance. Shortened lag reporting windows are explicit. Scratch filesystem differs from live NVMe. No live failure is waived.'}, indent=2))


if __name__ == '__main__': main()
