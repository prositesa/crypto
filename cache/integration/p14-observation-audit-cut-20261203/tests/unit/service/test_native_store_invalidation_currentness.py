"""Actual Store/controller invalidation lifecycle; no source or health donation.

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
    assert (
        _global_refusal(old_quality, receipt.at_mono_ns, moment, maximum) == "QUALITY_INVALIDATED"
    )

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
