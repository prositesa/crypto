"""Original-owner selective forget on the genuine native world; no live runtime starts.

Only requested symbols already absent from genuine raw snapshots may leave the native
continuation. The historical winner never changes, and every refused attempt keeps the history
closed exactly as the original forget did. No new Clock read or UTC authority is involved.
"""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest

import trader.admin.ctl.market_source as bridge
import trader.risk.market_source as controller
from tests.unit.ctl import test_stage_a_wiring as prior
from trader.marketdata.publisher import VerdictPublisher
from trader_domain.market_models import Listing
from trader_domain.market_source import MarketSourcePublishStatus
from trader_domain.quality_publication import NativeQualityUnavailableError, _copy_native_history


def _native(world: Any) -> Any:
    return world.repository._capture_root().market.native_quality


def _world() -> Any:
    world = prior._world(history=False)
    first = world.source.produce_native_quality()
    assert first is not None
    assert len(first.rows) == 2
    assert _native(world).continuation is _native(world).last_winner.history
    assert _native(world).continuation.tracks
    return world


def _remove_original_snapshot(world: Any) -> tuple[Any, Any]:
    listing = world.hub._tracker.listing(prior.USD)
    assert listing is not None
    reduced = Listing(
        venue=listing.venue,
        records=tuple(record for record in listing.records if record.symbol != prior.BTC.symbol),
        fetched_utc_ns=listing.fetched_utc_ns,
        skipped_symbols=listing.skipped_symbols,
    )
    update = world.hub._tracker.update(reduced, world.runtime.clock_bundle._clock.monotonic_ns())
    applied = world.hub._store.set_listing(reduced)
    assert applied.removed == (prior.BTC.symbol,)
    assert world.hub._store.snapshot(prior.BTC.symbol) is None
    assert world.hub._store.snapshot(prior.ETH.symbol) is not None
    assert any(change.symbol == prior.BTC.symbol for change in update.changes)
    return update, applied


def _inert(world: Any) -> bool:
    # A refused offer leaves at most a record whose original invocation already ended.
    pending = _native(world).pending_forget
    return pending is None or pending.invocation.ended is True


def test_original_removed_symbol_preserves_remaining_and_global_history() -> None:
    world = _world()
    old = _native(world)
    before = old.continuation
    assert any(row[0] == prior.BTC.symbol for row in before.tracks)
    _remove_original_snapshot(world)
    world.hub._publisher.forget((prior.BTC.symbol,))
    after = _native(world)
    assert after.last_winner is old.last_winner
    assert after.pending_forget is None
    assert after.continuation is not None
    assert after.continuation is not before
    assert after.continuation.symbols == (prior.ETH.symbol,)
    assert after.continuation.tracks == tuple(
        row for row in before.tracks if row[0] != prior.BTC.symbol
    )
    assert after.continuation.seen == tuple(
        row for row in before.seen if row[0] != prior.BTC.symbol
    )
    assert after.continuation.resume_epoch == before.resume_epoch
    assert after.continuation.resume_since_ns == before.resume_since_ns
    assert after.continuation.backward_steps == before.backward_steps
    assert world.hub._publisher._native_forget_candidate is None
    assert world.source.produce_native_quality() is not None
    assert _native(world).continuation.symbols == (prior.ETH.symbol,)
    assert world.hub.live_tasks == 0
    assert world.streams.connect_attempts == 0


def test_unknown_noop_restores_same_original_history_without_new_winner() -> None:
    world = _world()
    before = _native(world)
    world.hub._publisher.forget(("UNKNOWNUSDT",))
    after = _native(world)
    assert after.last_winner is before.last_winner
    assert after.continuation is before.continuation
    assert after.pending_forget is None
    assert world.hub._publisher._native_forget_candidate is None


def test_still_present_requested_symbol_cannot_gain_new_history() -> None:
    world = _world()
    winner = _native(world).last_winner
    world.hub._publisher.forget((prior.BTC.symbol,))
    assert _native(world).last_winner is winner
    assert _native(world).continuation is None
    assert _native(world).pending_forget is None
    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()


def test_reset_then_forget_cannot_resurrect_previous_winner_history() -> None:
    world = _world()
    winner = _native(world).last_winner
    world.hub._publisher.reset()
    _remove_original_snapshot(world)
    world.hub._publisher.forget((prior.BTC.symbol,))
    assert _native(world).last_winner is winner
    assert _native(world).continuation is None
    assert _native(world).pending_forget is None


def test_failed_iterator_preserves_active_control_identity_and_burns_history() -> None:
    world = _world()
    _remove_original_snapshot(world)
    winner = _native(world).last_winner
    failure = KeyboardInterrupt("same-original-control")

    def symbols() -> Iterator[str]:
        assert _native(world).continuation is None
        assert _native(world).last_winner is winner
        yield prior.BTC.symbol
        raise failure

    with pytest.raises(KeyboardInterrupt) as caught:
        world.hub._publisher.forget(symbols())
    assert caught.value is failure
    assert _native(world).continuation is None
    assert _native(world).pending_forget is None
    assert _native(world).last_winner is winner
    assert world.hub._publisher._native_forget_candidate is None


def test_inflight_forget_cannot_publish_or_revive_after_overlapping_pass() -> None:
    world = _world()
    _remove_original_snapshot(world)
    winner = _native(world).last_winner

    def symbols() -> Iterator[str]:
        assert _native(world).continuation is None
        with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
            world.source.produce_native_quality()
        yield prior.BTC.symbol

    world.hub._publisher.forget(symbols())
    assert _native(world).continuation is None
    assert _native(world).pending_forget is None
    assert _native(world).last_winner is winner


def test_other_root_winner_during_history_copy_stales_control_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    _remove_original_snapshot(world)
    winner = _native(world).last_winner
    original = _copy_native_history
    copied: list[object] = []

    def copy(value: object) -> Any:
        result = original(value)
        copied.append(value)
        world.repository.clock_source().invalidate()
        return result

    monkeypatch.setattr(controller, "_copy_native_history", copy)
    world.hub._publisher.forget((prior.BTC.symbol,))
    assert len(copied) == 1
    assert _native(world).continuation is None
    assert _native(world).pending_forget is None
    assert _native(world).last_winner is winner


def test_successful_completion_is_consumed_once_and_ended_replay_is_stale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _world()
    _remove_original_snapshot(world)
    original = bridge._NQ_STAGE
    invocations: list[Any] = []

    def stage(operations: Any, invocation: Any, updates: Any) -> Any:
        invocations.append(invocation)
        return original(operations, invocation, updates)

    monkeypatch.setattr(bridge, "_NQ_STAGE", stage)
    world.hub._publisher.forget((prior.BTC.symbol,))
    assert len(invocations) == 1
    assert invocations[0].ended
    assert _native(world).continuation.symbols == (prior.ETH.symbol,)
    before = world.repository._capture_root()
    gone = (prior.BTC.symbol,)
    assert bridge._NQ_FORGET(world.source, invocations[0], gone) is MarketSourcePublishStatus.STALE
    called: list[object] = []

    def donor(*args: object) -> MarketSourcePublishStatus:
        called.extend(args)
        return MarketSourcePublishStatus.PUBLISHED

    # The original completion has no caller-supplied publish or reader parameter.
    with pytest.raises(TypeError, match="positional arguments"):
        bridge._NQ_FORGET(world.source, invocations[0], gone, donor)
    assert called == []
    assert world.repository._capture_root() is before
    assert _native(world).pending_forget is None


@pytest.mark.parametrize("descriptor", [False, True])
def test_callback_donation_is_refused_before_any_foreign_dispatch(
    monkeypatch: pytest.MonkeyPatch,
    descriptor: bool,
) -> None:
    world = _world()
    _remove_original_snapshot(world)
    winner = _native(world).last_winner
    called: list[str] = []

    def donor(*_args: object) -> object:
        called.append("call")
        raise AssertionError("foreign completion must never run")

    class Descriptor:
        def __get__(self, _owner: object, _kind: object) -> object:
            called.append("descriptor")
            return donor

    monkeypatch.setattr(
        bridge.BinanceMarketSource, "_complete_native_forget", Descriptor() if descriptor else donor
    )
    world.hub._publisher.forget((prior.BTC.symbol,))
    assert called == []
    assert _native(world).continuation is None
    assert _native(world).last_winner is winner
    assert world.hub._publisher._native_forget_candidate is None
    assert _inert(world)


def test_clone_publisher_cannot_borrow_original_operations_for_history_promotion() -> None:
    world = _world()
    _remove_original_snapshot(world)
    winner = _native(world).last_winner
    clone = object.__new__(VerdictPublisher)
    clone.__dict__.update(world.hub._publisher.__dict__)
    clone.forget((prior.BTC.symbol,))
    assert _native(world).last_winner is winner
    assert _native(world).continuation is None
    assert world.hub._publisher._native_forget_candidate is None
    assert clone._native_forget_candidate is None
    assert _inert(world)


def test_utc_dependent_listing_removal_keeps_legacy_forget_and_burns_history() -> None:
    world = prior._world(history=True)
    before = _native(world)
    assert before.continuation is not None
    update, applied = _remove_original_snapshot(world)
    # The original hub listing handler completes: native unavailability never escapes forget.
    asyncio.run(world.hub._on_listing(update, applied))
    after = _native(world)
    assert after.last_winner is before.last_winner
    assert after.continuation is None
    assert after.pending_forget is None
    assert world.hub._publisher._native_forget_candidate is None
    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()
