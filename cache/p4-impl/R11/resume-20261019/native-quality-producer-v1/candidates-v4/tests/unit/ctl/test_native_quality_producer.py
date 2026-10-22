"""Genuine original native producer; these fixtures start no live runtime."""

from tests.unit.ctl import test_stage_a_wiring as prior
from trader_domain.quality_publication import NativeQualityPassPublication


def test_original_nonempty_native_producer_and_second_history_winner() -> None:
    world = prior._world(history=False)
    repository = world.repository
    publisher, store = world.hub._publisher, world.hub._store
    old = (
        store._quality,
        publisher._hysteresis,
        publisher._seen,
        publisher._shown,
        publisher._last_global,
        publisher._passes,
    )
    before = repository._capture_root()
    first = world.source.produce_native_quality()
    assert type(first) is NativeQualityPassPublication
    assert len(first.rows) == 2
    after = repository._capture_root()
    assert after is not before
    accepted = after.market.native_quality
    assert accepted.last_winner.publication == first
    assert accepted.last_winner.publication is not first
    assert accepted.continuation is accepted.last_winner.history
    assert accepted.continuation.tracks
    assert first.time.evaluation_mono_ns == first.time.plan.reference.monotonic_after_ns
    assert not hasattr(first.time, "judgment_utc_ns")
    second = world.source.produce_native_quality()
    assert type(second) is NativeQualityPassPublication
    final = repository._capture_root().market.native_quality
    assert final is not accepted
    assert final.last_winner.history is final.continuation
    assert final.continuation is not accepted.continuation
    assert final.continuation.symbols == accepted.continuation.symbols
    assert second.time.evaluation_mono_ns >= first.time.evaluation_mono_ns
    assert (
        store._quality,
        publisher._hysteresis,
        publisher._seen,
        publisher._shown,
        publisher._last_global,
        publisher._passes,
    ) == old
    assert publisher._native_quality_candidate is None
    assert not world.hub.running
    assert world.hub.live_tasks == 0
    assert world.streams.connect_attempts == 0


def test_actual_reset_blocks_native_continuation_without_erasing_winner() -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    winner = world.repository._capture_root().market.native_quality.last_winner
    world.hub._publisher.reset()
    blocked = world.repository._capture_root().market.native_quality
    assert blocked.last_winner is winner
    assert blocked.continuation is None
    import pytest

    from trader_domain.quality_publication import NativeQualityUnavailableError

    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()
    assert world.repository._capture_root().market.native_quality.last_winner is winner
    assert world.repository._capture_root().market.native_quality.continuation is None
