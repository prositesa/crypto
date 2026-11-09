from pathlib import Path
import ast
import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, replace
import hashlib
import inspect
import json
import subprocess
import sys
import threading
from time import perf_counter_ns
from types import CodeType, FrameType, SimpleNamespace
from typing import Iterator

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-initial-clock-writer-probe'
sys.path.insert(0, str(W / 'src'))
from trader_domain.clock import ClockOffsetPolicy, ClockOffsetSnapshot, OffsetSample  # noqa: E402

p = W / 'tests/unit/service/test_native_paper_initial_state.py'
raw = p.read_bytes()
tree = ast.parse(raw.decode('utf-8'))
names = {'_clock_snapshot_facts', '_stored_cut_clock', 'observe_original_setup_failure'}
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
assert len(nodes) == 3

@dataclass
class ClockSourceView:
    snapshot: ClockOffsetSnapshot

@dataclass
class ClockProbeInstalled:
    view: ClockSourceView

@dataclass
class ClockInstallStale:
    pass

@dataclass
class Point:
    clock_snapshot: ClockOffsetSnapshot

@dataclass
class Issued:
    point: Point
    origin: object

class OwnedClockController:
    result: object
    async def probe_once(self) -> object:
        return self.result
    def invalidate(self) -> object:
        return self.result

class NativePaperFunding:
    async def refresh(self) -> None:
        pass
    def capture(self) -> None:
        pass
    def validate(self) -> None:
        pass

class NativePaperFinancialSource:
    async def bootstrap(self) -> None:
        pass

class BinanceMarketClient:
    async def fetch_usdm_funding_history_observed(self) -> None:
        pass

class OwnedMarketController:
    def _capture(self) -> None:
        pass

def gate_history() -> None:
    def reply() -> None:
        pass
    _ = reply

async def drain_peer() -> None:
    pass

def native_mark() -> None:
    pass

def point() -> None:
    pass

class PaperFundingUnavailableError(ValueError):
    pass

env = dict(globals())
env.update(original_funding=SimpleNamespace(_point=point, _Issued=Issued, _Point=Point,
    _NQ_CONTROLLER_CAPTURE=OwnedMarketController._capture),
    original_bootstrap=SimpleNamespace(_gate_original_history=gate_history,
    _drain_original_peer=drain_peer, _actual_native_mark=native_mark),
    _stored_point_flags=lambda _frame: {}, _returned_root_flags=lambda _pair: {})
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(p), 'exec'), env)
facts = env['_clock_snapshot_facts']
delta = env['_stored_cut_clock']
observe = env['observe_original_setup_failure']
policy = ClockOffsetPolicy()
sample = OffsetSample(offset_ns=0, rtt_ns=2, uncertainty_ns=1,
    anchor_utc_ns=1_000_000, anchor_mono_ns=1_000, server_time_ms=1)
a = ClockOffsetSnapshot(policy=policy, samples=(sample,), invalidated=False)
b = ClockOffsetSnapshot(policy=policy, samples=(replace(sample, anchor_mono_ns=1_001),), invalidated=False)
c = ClockOffsetSnapshot(policy=policy, samples=(), invalidated=True)
checks = []
def check(name: str, condition: bool) -> None:
    assert condition, name
    checks.append(name)

check('same_exact_native_snapshot_deterministic', facts(a) == facts(a))
check('sample_change_fingerprint', facts(a)['sha256'] != facts(b)['sha256'])
check('invalidation_fingerprint', facts(c)['invalidated'] is True and facts(c)['sample_count'] == 0)
calls = []
class Foreign:
    @property
    def policy(self) -> object:
        calls.append('foreign policy getter')
        raise AssertionError('foreign getter ran')
check('foreign_snapshot_getter_zero', facts(Foreign()) == {'grade': 'UNKNOWN'} and calls == [])
over = object.__new__(ClockOffsetSnapshot)
object.__setattr__(over, 'policy', policy)
object.__setattr__(over, 'samples', (sample,) * 65)
object.__setattr__(over, 'invalidated', False)
check('oversized_snapshot_unknown', facts(over) == {'grade': 'UNKNOWN'})

owner = OwnedClockController()
other = OwnedClockController()
rows = [(id(owner), 'CLOCK_PROBE', 1, 2, facts(b)), (id(other), 'CLOCK_PROBE', 1, 3, facts(a))]
def actual_frame_delta() -> dict:
    issued = Issued(Point(a), SimpleNamespace(reader=SimpleNamespace(_owner=owner)))
    current = Point(b)
    frame = inspect.currentframe()
    assert frame is not None
    # Keep these actual immutable DATA locals live for the exact helper interface.
    assert issued.point.clock_snapshot is a and current.clock_snapshot is b
    return delta(frame, rows)
d = actual_frame_delta()
check('failed_frame_exact_delta_fields', d['same_policy'] is True and d['same_samples'] is False and d['same_invalidated'] is True)
check('writer_same_original_owner_join', [r['same_original_owner'] for r in d['original_writer_returns']] == [True, False])
check('no_raw_owner_identity_in_serialized_note', 'owner_identity' not in json.dumps(d) and str(id(owner)) not in json.dumps(d))

before_tools = tuple(sys.monitoring.get_tool(i) for i in range(6))
error = RuntimeError('same original failure')
captured_rows = None
try:
    manager = observe()
    with manager:
        generator_frame = manager.gen.gi_frame
        assert generator_frame is not None
        records = generator_frame.f_locals['clock_writes']
        owner.result = ClockProbeInstalled(ClockSourceView(b))
        asyncio.run(owner.probe_once())
        check('actual_monitor_probe_return_fingerprint', records[-1][0] == id(owner) and records[-1][-1] == facts(b))
        owner.result = ClockSourceView(c)
        owner.invalidate()
        check('actual_monitor_invalidation_return', records[-1][1] == 'CLOCK_INVALIDATE' and records[-1][-1] == facts(c))
        owner.result = ClockInstallStale()
        asyncio.run(owner.probe_once())
        check('actual_monitor_stale_not_installed', records[-1][-1] == {'grade': 'STALE_NOT_INSTALLED'})
        owner.result = Foreign()
        asyncio.run(owner.probe_once())
        check('unknown_return_no_getter', records[-1][-1] == {'grade': 'UNKNOWN'} and calls == [])
        for _ in range(65):
            owner.invalidate()
        check('bounded_rows_overflow', len(records) == 64 and generator_frame.f_locals['overflow'] is True)
        captured_rows = records
        raise error
except RuntimeError as caught:
    check('original_exception_identity_and_unknown_overflow_note', caught is error and '"overflow":true' in caught.__notes__[-1])
check('all_monitor_tools_restored', tuple(sys.monitoring.get_tool(i) for i in range(6)) == before_tools)
check('writer_records_retired', captured_rows == [])
for number, old in enumerate(before_tools):
    if old is None:
        check(f'free_tool_{number}_no_global_mask', sys.monitoring.get_events(number) == 0)
check('source_unchanged_during_mechanism_run', p.read_bytes() == raw)
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1/initial-clock-writer-v1'
O.mkdir(exist_ok=True)
result = {'grade': 'HOST_MECHANISM_ONLY_NOT_PRODUCT_NATIVE_OR_PERFORMANCE_ACCEPTANCE', 'source_sha256': hashlib.sha256(raw).hexdigest(), 'python': sys.version.split()[0], 'checks': checks, 'count': len(checks), 'project_imports': 'Only pure trader_domain.clock from explicit frozen-author source; NO Linux project/service/test imports. Original observer AST executed with declared stand-ins for Code targets, not production ownership.', 'original_error_retained': True, 'tools_restored': True, 'source_held': True}
(O / 'HOST_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('HOST_CLOCK_WRITER_MECHANISM_CLEAN', len(checks), hashlib.sha256(raw).hexdigest())
