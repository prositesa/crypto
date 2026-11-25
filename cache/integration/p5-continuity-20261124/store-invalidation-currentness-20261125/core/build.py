"""Exact36 CACHE proposals only; Root owns tracked adoption and runtime."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='36bd8beda58923e756033f625fb96e0abd87dc32'
paths=['src/trader/marketdata/state.py','src/trader/admin/ctl/market_source.py',
       'src/trader/risk/market_source.py','src/trader/risk/commit_admission.py']
changes={}

def replace_once(text,old,new):
    assert text.count(old)==1, old[:120]
    return text.replace(old,new)

for relative in paths:
    before=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==before
    original=before.decode('utf-8')
    text=original
    if relative.endswith('/state.py'):
        old='''                epoch=self._epoch,
            )
            return len(self._meta)
'''
        new='''                epoch=self._epoch,
            )
            self._source_operations._complete(source_operation)  # noqa: SLF001 - publish actual invalidation without repairing its scope
            return len(self._meta)
'''
        text=replace_once(text,old,new)
        scopes=['MarketStateStore.invalidate_all']
    elif relative=='src/trader/admin/ctl/market_source.py':
        text=replace_once(text,'"MarketStateStore.invalidate_all": (_SourceFamily.INSTRUMENT, "all", False)',
                               '"MarketStateStore.invalidate_all": (_SourceFamily.INSTRUMENT, "all", True)')
        text=replace_once(text,'''    def _instrument_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        symbol = invocation.key[0]
''','''    def _instrument_updates(self, invocation: _ProducerInvocation) -> tuple[_MarketUpdate, ...]:
        if invocation.callsite == "MarketStateStore.invalidate_all":
            return self._invalidation_updates()
        symbol = invocation.key[0]
''')
        old='''        rows: list[_MarketUpdate] = [_prepare_quality_pass(candidate)]
        invalidation = store.last_invalidation
        if invalidation is not None:
            rows.append(
                _InvalidationUpdate(
                    OwnedInvalidation(
                        invalidation.reason,
                        invalidation.at_mono_ns,
                        invalidation.symbols,
                        invalidation.epoch,
                    ),
                    store.epoch,
                )
            )
        return tuple(rows)
'''
        new='''        return (_prepare_quality_pass(candidate), *self._invalidation_updates())

    def _invalidation_updates(self) -> tuple[_MarketUpdate, ...]:
        """Copy the Store's actual invalidation receipt; this is never source repair."""
        store = self._store()
        invalidation = store.last_invalidation
        if invalidation is None:
            return ()
        return (
            _InvalidationUpdate(
                OwnedInvalidation(
                    invalidation.reason,
                    invalidation.at_mono_ns,
                    invalidation.symbols,
                    invalidation.epoch,
                ),
                store.epoch,
            ),
        )
'''
        text=replace_once(text,old,new)
        scopes=['_CALLSITES','BinanceMarketSource._instrument_updates','BinanceMarketSource._quality_updates','BinanceMarketSource._invalidation_updates']
    elif relative=='src/trader/risk/market_source.py':
        old='''        blocked = _index_blocked(fences, invocation.family, invocation.key)
        if blocked:
'''
        new='''        blocked = _index_blocked(fences, invocation.family, invocation.key)
        # The invalidation receipt describes removed data. Publishing that receipt
        # cannot reopen its instrument scope; a genuine later row repairs its symbol.
        invalidates_instruments = invocation.family is _SourceFamily.INSTRUMENT and any(
            type(patch) is _InvalidationUpdate for patch in delta.updates
        )
        if blocked and not invalidates_instruments:
'''
        text=replace_once(text,old,new)
        scopes=['OwnedMarketController._publish']
    else:
        text=replace_once(text,'''fences: only the RISK_LISTING closure is a restriction here; a routine QUALITY or SERIES pass
closes and reopens its own scope, and the published verdicts that survive that window carry the
data-quality judgement (2a/2b).''','''fences: an unresolved instrument invalidation or RISK_LISTING closure restricts its symbol.
A routine QUALITY or SERIES pass closes and reopens its own scope, and the published verdicts
that survive that window carry the data-quality judgement (2a/2b).''')
        old='''    global_now, symbol_now = found
    invalidation = market.observations.last_invalidation
'''
        new='''    global_now, symbol_now = found
    if _market_blocked(market, _SourceFamily.INSTRUMENT, (key.symbol,)):
        return "QUALITY_INVALIDATED"
    invalidation = market.observations.last_invalidation
'''
        text=replace_once(text,old,new)
        scopes=['module docstring','_quality_refusal']
    ast.parse(text,filename=relative)
    for prefix,data in (('before',before),('candidate',text.encode('utf-8'))):
        path=OUT/prefix/relative
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    changes[relative]={'before_sha256':hashlib.sha256(before).hexdigest(),
        'candidate_sha256':hashlib.sha256(text.encode()).hexdigest(),'scopes':scopes}

relative='tests/unit/service/test_native_store_invalidation_currentness.py'
assert not (ROOT/relative).exists()
text='''"""Actual Store/controller invalidation lifecycle; no source or health donation.

The existing native-world fixture owns its controllable clock, HTTP decoders,
Store and source bridge. These controls use that clock and the real producer
APIs. They do not certify whole-service admission or replace a no-trade verdict.
"""

import pytest

from tests.unit.ctl.market_source_support import BTC, ETH, NativeWorld, native_world
from tests.unit.marketdata.support import mark_event, receipt_at, run_async, tick, top_event
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk.commit_admission import _global_refusal, commit_moment
from trader.risk.market_source import _market_blocked
from trader_domain.clock import NS_PER_MS
from trader_domain.market_source import _SourceFamily


def _blocked(world: NativeWorld, symbol: str = BTC) -> bool:
    market = world.bundle.repository._capture_root().market
    assert market is not None
    return _market_blocked(market, _SourceFamily.INSTRUMENT, (symbol,))


def _fresh_row(world: NativeWorld, producer: str) -> None:
    store = world.hub._store
    event_ms = world.clock.now_utc_ns() // NS_PER_MS
    receipt = receipt_at(world.clock)
    if producer == "top":
        top_result = store.apply_book_top(
            top_event(event_ms=event_ms),
            receipt,
            source_class=SourceClass.REALTIME,
            connection="fstream/public",
        )
        assert top_result is ApplyResult.APPLIED
    else:
        assert producer == "mark"
        mark_result = store.apply_mark(
            mark_event(tick(event_ms=event_ms)), receipt, connection="fstream/market"
        )
        assert mark_result.applied == 1


@pytest.mark.parametrize("producer", ["top", "mark"])
def test_actual_invalidation_metadata_quality_and_row_recovery(producer: str) -> None:
    world = native_world()
    world.load()
    assert run_async(world.bundle.service.calibrate_adapter()).usable_for_signing
    old_quality = world.hub._publisher.run_pass().global_verdict
    store = world.hub._store
    before_epoch = store.epoch
    assert not _blocked(world)
    count = store.invalidate_all("native Store lifecycle control")
    actual = store.last_invalidation
    assert actual is not None
    frame = world.capture()
    receipt = frame.last_invalidation
    assert receipt is not None
    assert (receipt.reason, receipt.at_mono_ns, receipt.symbols, receipt.epoch) == (
        actual.reason,
        actual.at_mono_ns,
        count,
        before_epoch + 1,
    )
    assert frame.store_epoch == actual.epoch == before_epoch + 1
    assert frame.quality is None
    assert _blocked(world)
    assert _blocked(world, ETH)

    # A real QUALITY completion also carries the receipt. It repairs only QUALITY.
    world.hub._publisher.run_pass()
    market = world.bundle.repository._capture_root().market
    assert market is not None
    assert not _market_blocked(market, _SourceFamily.QUALITY, ("PASS",))
    assert _blocked(world)
    assert world.capture().last_invalidation == receipt

    # A genuinely accepted row repairs only that symbol, retaining the stamp that
    # still invalidates the earlier verdict. There is no Root-pointer test.
    _fresh_row(world, producer)
    assert not _blocked(world)
    assert _blocked(world, ETH)
    assert world.capture().last_invalidation == receipt
    moment = commit_moment(world.bundle.repository._capture_root(), world.clock)
    assert moment is not None
    maximum = world.case[5].method.verdict_max_age_ms * NS_PER_MS
    assert _global_refusal(old_quality, receipt.at_mono_ns, moment, maximum) == "QUALITY_INVALIDATED"

    # The original fixture clock advances, then a real new pass crosses the
    # receipt. Missing feed data still yields the producer's own NO_TRADE result.
    world.clock.advance_ns(NS_PER_MS)
    fresh = world.hub._publisher.run_pass().global_verdict
    assert fresh.as_of_mono_ns > receipt.at_mono_ns
    moment = commit_moment(world.bundle.repository._capture_root(), world.clock)
    assert moment is not None
    assert _global_refusal(fresh, receipt.at_mono_ns, moment, maximum) == "GLOBAL_NO_TRADE"
    assert not _blocked(world)
    assert world.capture().last_invalidation == receipt

    store.invalidate_all("second genuine invalidation")
    repeated = world.capture()
    assert repeated.last_invalidation is not None
    assert repeated.last_invalidation.epoch == receipt.epoch + 1
    assert _blocked(world)
    assert _blocked(world, ETH)


def test_routine_instrument_ticks_and_quality_passes_do_not_close_the_source() -> None:
    world = native_world()
    world.load()
    assert world.capture().last_invalidation is None
    for producer in ("top", "mark"):
        assert not _blocked(world)
        _fresh_row(world, producer)
        assert not _blocked(world)
        world.hub._publisher.run_pass()
        assert not _blocked(world)
        assert world.capture().last_invalidation is None
'''
ast.parse(text,filename=relative)
target=OUT/'candidate'/relative
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text(text,encoding='utf-8',newline='')
changes[relative]={'new':True,'scopes':['new genuine lifecycle controls'],'candidate_sha256':hashlib.sha256(text.encode()).hexdigest()}
paths.append(relative)
(OUT/'AUTHORING.json').write_text(json.dumps({'base':BASE,'decision':'D-P5-STORE-INVALIDATED-CURRENTNESS-20261125','scope':'CACHE_ONLY_NO_RUNTIME_TRACKED_WRITES','paths':paths,'changes':changes},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'paths':len(paths),'base':BASE,'output':str(OUT)}))
