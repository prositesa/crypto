"""Read-only production99 load; proposed87 derived in memory. Output only bounded/tmp."""
import asyncio, contextlib, hashlib, json, os, sys, tempfile, time, types
from pathlib import Path
from unittest import mock
import websockets
assert websockets.__version__ == '17.2'
BASELINE_SHA = '99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a'
CANDIDATE_SHA = '87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'
BUNDLE_SHA = '00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f'
source_path = Path('/data/recorder/xv_tops.py')
assert source_path.stat().st_size <= 524288
SOURCE = source_path.read_bytes()
assert hashlib.sha256(SOURCE).hexdigest() == BASELINE_SHA
def load(candidate):
    source = SOURCE.decode()
    if candidate:
        old = '    counts = COUNTS.setdefault(venue, [0, 0])\n'
        assert source.count(old) == 1
        source = source.replace(old, old + '    yield_every = 16 if venue == "binance" else 64\n')
        old = '                        if received_since_yield >= 64:\n'
        assert source.count(old) == 1
        source = source.replace(old, '                        if received_since_yield >= yield_every:\n')
    expected = CANDIDATE_SHA if candidate else BASELINE_SHA
    assert hashlib.sha256(source.encode()).hexdigest() == expected
    name = 'diagnostic_candidate16' if candidate else 'diagnostic_baseline64'
    module = types.ModuleType(name)
    module.__file__ = '/tmp/' + name + '.py'  # virtual compiler name; never written
    sys.modules[name] = module
    exec(compile(source, module.__file__, 'exec'), module.__dict__)
    def refused(*args, **kwargs): raise AssertionError('live lock/log/REST forbidden')
    module.take_lock = module.take_legacy_guard = module.setup_logging = refused
    return module
def audit(event, args):
    if event in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','fcntl.flock'}:
        raise AssertionError('network/live locks forbidden')
    if event == 'open':
        path, mode, flags = args
        if isinstance(path, (str, bytes)) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
            if not os.fsdecode(path).startswith('/tmp/binance-yield-'):
                raise AssertionError('write outside diagnostic scratch forbidden')
    if event in {'os.mkdir','os.remove','os.rmdir'}:
        path = os.fsdecode(args[0])
        dir_fd = args[2] if event == 'os.mkdir' else args[1]
        if not os.path.isabs(path) and dir_fd not in (None, -1):
            path = str((Path('/proc/self/fd') / str(dir_fd)).readlink() / path)
        if not path.startswith('/tmp/binance-yield-'):
            raise AssertionError('mutation outside diagnostic scratch forbidden')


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

bundle_path = Path('/data/recorder/xv_replay_frames.json')
assert bundle_path.stat().st_size <= 25*1024*1024
raw = bundle_path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == BUNDLE_SHA
frames = [row['raw'] for row in json.loads(raw)['venues']['binance']['frames']]
sys.addaudithook(audit)
results = [asyncio.run(case(candidate, frames, 120000, Path('/tmp'), Path('/data/tape'))) for candidate in (False, True)]
assert results[0]['semantic_top_calls'] == results[1]['semantic_top_calls']
assert results[0]['semantic_top_sha256'] == results[1]['semantic_top_sha256']
print(json.dumps({'schema':1,'python':sys.version,'websockets':websockets.__version__,
  'bundle_sha256':BUNDLE_SHA,'cases':results,
  'scope':'Actual source99 read-only; proposed87 exact transform in memory. Real Sink/DayFile/fsync/flusher/lag, observational top count/digest subclass (CPU included), genuine ready-only frames. Production reserve constants unchanged and real public /data/tape statvfs checked; writes only/tmp/binance-yield-*. No REST/WebSocket transport/main/live lock/log/maintenance. Lag reporting shortened to .25s; /tmp storage differs from NVMe. Diagnostic does not replace native paced/live acceptance.'}, indent=2))
