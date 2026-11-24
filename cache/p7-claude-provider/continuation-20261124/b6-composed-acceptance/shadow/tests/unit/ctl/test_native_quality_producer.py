"""Genuine original native producer; these fixtures start no live runtime."""

from typing import Any

import pytest

import trader.admin.ctl.market_source as bridge
import trader.risk.market_source as controller
from tests.unit.ctl import test_paper_config_wiring as financial_prior
from tests.unit.ctl import test_stage_a_wiring as prior
from trader.risk.market_source import _market_blocked
from trader_domain.clock_plan import ClockDependency
from trader_domain.market_source import (
    MarketControlKind,
    MarketSourcePublishStatus,
    _NativeQualityUpdate,
    _SourceFamily,
)
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    NativeQualityUnavailableError,
    copy_native_quality_pass,
)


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

    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()
    assert world.repository._capture_root().market.native_quality.last_winner is winner
    assert world.repository._capture_root().market.native_quality.continuation is None


def _native(world: Any) -> Any:
    return world.repository._capture_root().market.native_quality


def _clock(world: Any) -> Any:
    """The world's one SystemClock; the native pass reads its bracket through it."""
    return world.runtime.clock_bundle._clock


def test_original_forget_closes_continuation_without_reseeding() -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    winner = _native(world).last_winner
    world.hub._publisher.forget((prior.BTC.symbol,))
    assert _native(world).last_winner is winner
    assert _native(world).continuation is None
    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()
    assert _native(world).last_winner is winner


def test_reset_before_first_native_pass_never_recreates_genesis() -> None:
    world = prior._world(history=False)
    world.hub._publisher.reset()
    assert _native(world).last_winner is None
    assert _native(world).continuation is None
    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()
    assert _native(world).last_winner is None


@pytest.mark.parametrize("race", ["clock", "financial"])
def test_a_root_published_during_the_pass_keeps_that_winner_and_the_native_install(
    race: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # PRICE-MOVES: a clock or financial publication during the pass no longer refuses it. The
    # install is rebuilt on the latest Root under the publication lock, so that winner survives.
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    history = _native(world).continuation
    winner = _native(world).last_winner
    clock = _clock(world)
    original = clock.read_bracket
    roots: list[Any] = []
    busy: list[bool] = []

    def reading() -> Any:
        result = original()
        if not busy:
            busy.append(True)
            before = world.repository._capture_root()
            if race == "clock":
                world.repository.clock_source().invalidate()
            else:
                financial_prior._publish_actual_reducing_audit(world.repository)
            after = world.repository._capture_root()
            assert after is not before
            assert after.market is before.market
            roots.append(after)
        return result

    monkeypatch.setattr(clock, "read_bracket", reading)
    published = world.source.produce_native_quality()
    assert type(published) is NativeQualityPassPublication
    assert len(roots) == 1
    current = world.repository._capture_root()
    accepted = current.market.native_quality
    assert accepted.last_winner is not winner
    assert accepted.last_winner.publication == published
    assert accepted.continuation is accepted.last_winner.history
    assert accepted.continuation is not history
    if race == "financial":
        assert current.head is roots[0].head
    else:
        assert current.clock is roots[0].clock


@pytest.mark.parametrize("when", ["before-begin", "after-begin"])
def test_an_invalidated_clock_refuses_the_native_pass(
    when: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The pass judges its time on the clock of the Root captured just before the bracket, not
    # on the Root captured at begin. A clock invalidated after begin (here inside the raw
    # capture) refuses it like one invalidated before begin; the Root captured at begin still
    # held a usable clock, so a plan compiled on that Root would publish a superseded estimate.
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    assert not world.repository._capture_root().clock.snapshot.invalidated
    capture = world.source._capture_native_quality_raw
    clock = _clock(world)
    read = clock.read_bracket
    invalidated: list[Any] = []
    brackets: list[bool] = []

    def invalidate() -> None:
        world.repository.clock_source().invalidate()
        root = world.repository._capture_root()
        assert root.clock.snapshot.invalidated
        invalidated.append(root)

    def capture_then_invalidate() -> Any:
        raw = capture()
        if when == "after-begin":
            invalidate()
        return raw

    def reading() -> Any:
        brackets.append(True)
        return read()

    if when == "before-begin":
        invalidate()
    monkeypatch.setattr(world.source, "_capture_native_quality_raw", capture_then_invalidate)
    monkeypatch.setattr(clock, "read_bracket", reading)
    with pytest.raises(ValueError, match="no stable selected sample"):
        world.source.produce_native_quality()
    assert len(invalidated) == 1
    assert brackets == [True]
    after = _native(world)
    assert after.last_winner is before.last_winner
    assert after.continuation is before.continuation
    assert world.hub._publisher._native_quality_candidate is None
    assert _market_blocked(
        world.repository._capture_root().market, _SourceFamily.QUALITY, ("NATIVE_PASS",)
    )


def test_full_frozen_raw_precedes_original_bracket_and_no_live_getter_follows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    captured = []
    order = []
    clock = _clock(world)
    raw_capture, read = world.source._capture_native_quality_raw, clock.read_bracket

    def capture() -> Any:
        value = raw_capture()
        order.append("all-raw-and-history-precursor")
        captured.append(value)
        return value

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("live quality source was consulted after the original bracket")

    def reading() -> Any:
        assert order == ["all-raw-and-history-precursor"]
        order.append("original-M0-U-M1")
        value = read()
        # Instance hooks deliberately fail any accidental legacy getter read.
        for owner, name in (
            (world.hub._store, "links"),
            (world.hub._store, "activity_rate"),
            (world.hub._tracker, "admission"),
            (world.hub._reconciler, "proofs"),
            (world.hub._supervisor, "link_facts"),
            (world.hub._lag, "stats"),
        ):
            monkeypatch.setattr(owner, name, forbidden)
        return value

    monkeypatch.setattr(world.source, "_capture_native_quality_raw", capture)
    monkeypatch.setattr(clock, "read_bracket", reading)
    result = world.source.produce_native_quality()
    assert result is not None
    assert len(captured[0].symbols) == 2
    assert order == ["all-raw-and-history-precursor", "original-M0-U-M1"]
    assert result.time.plan.dependency is ClockDependency.SELECTED_BRANCH_AND_USABLE_SET
    assert result.time.evaluation_mono_ns == result.time.plan.reference.monotonic_after_ns
    offset = result.time.estimate.offset_ns
    assert offset is not None
    assert result.time.observation_utc_ns == result.time.plan.reference.host_utc_ns + offset
    assert not hasattr(result.time, "judgment_utc_ns")


@pytest.mark.parametrize("target", ["outward", "controller"])
def test_copy_failure_before_cas_never_advances_accepted_history(
    target: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)

    def fail(_value: object) -> Any:
        assert world.repository._publication.acquire(blocking=False)
        world.repository._publication.release()
        raise ValueError("before-native-cas")

    with monkeypatch.context() as patch:
        patch.setattr(
            bridge if target == "outward" else controller, "copy_native_quality_pass", fail
        )
        with pytest.raises(ValueError, match="before-native-cas"):
            world.source.produce_native_quality()
    after = _native(world)
    assert after.last_winner is before.last_winner
    assert after.continuation is before.continuation
    assert world.hub._publisher._native_quality_candidate is None
    assert world.source.produce_native_quality() is not None
    assert _native(world).last_winner is not before.last_winner


@pytest.mark.parametrize("race", ["clock", "closure", "legacy-quality"])
def test_a_root_published_during_the_controller_copy_survives_the_native_install(
    race: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Copy-on-write lost-update protection of the native install: the controller copy runs off
    # the publication lock, so a Root can be published during it. The install is then rebuilt
    # on that latest Root under the lock: the native winner lands and the publication survives
    # (its clock, its fence closure, or the rows of a restricting legacy quality pass).
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    started: list[bool] = []
    roots: list[Any] = []

    def copy(value: Any) -> Any:
        if not started:
            started.append(True)
            assert world.repository._publication.acquire(blocking=False), "copy ran under lock"
            world.repository._publication.release()
            staged = world.repository._capture_root()
            if race == "clock":
                world.repository.clock_source().invalidate()
            elif race == "closure":
                world.source.writer.close_control(
                    MarketControlKind.LINK_LOST, symbols=(prior.BTC.symbol,)
                )
            else:
                world.hub._publisher.run_pass()
            published = world.repository._capture_root()
            assert published is not staged
            if race == "legacy-quality":
                rows, prior_rows = published.market.observations, staged.market.observations
                # The pass changed what the staged Root held, so a rebuild on the staged rows
                # would be visible below (booleans only, see below).
                changed = (
                    rows.legacy_global is not None,
                    rows.legacy_global is not prior_rows.legacy_global,
                )
                assert changed == (True, True), "the legacy pass published nothing new"
            roots.append(published)
        return copy_native_quality_pass(value)

    monkeypatch.setattr(controller, "copy_native_quality_pass", copy)
    assert world.source.produce_native_quality() is not None
    assert len(roots) == 1
    after = _native(world)
    assert after.last_winner is not before.last_winner
    assert after.continuation is after.last_winner.history
    current = world.repository._capture_root()
    if race == "clock":
        assert current.clock is roots[0].clock
    elif race == "closure":
        assert current.market is not None
        assert _market_blocked(current.market, _SourceFamily.INSTRUMENT, (prior.BTC.symbol,))
    else:
        assert current.market is not None
        installed, published_rows = current.market.observations, roots[0].market.observations
        # Booleans only: on failure pytest would otherwise render the whole Root.
        kept = (
            installed.legacy_global is published_rows.legacy_global,
            installed.legacy_verdicts is published_rows.legacy_verdicts,
            installed.quality is published_rows.quality,
        )
        assert kept == (True, True, True), "the legacy pass published during the copy was lost"


@pytest.mark.parametrize("restriction", ["wildcard", "reset"])
def test_a_restriction_published_during_the_controller_copy_refuses_the_native_install(
    restriction: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # What NOW forbids the install is judged on the latest Root under the lock: a QUALITY
    # wildcard closure or a blocked native continuation published during the copy survives.
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    published: list[bool] = []

    def copy(value: Any) -> Any:
        if not published:
            published.append(True)
            if restriction == "wildcard":
                world.source._controller._close(
                    world.source,
                    _SourceFamily.QUALITY,
                    ("*",),
                    MarketControlKind.QUALITY_CLOSED,
                )
            else:
                world.hub._publisher.reset()
        return copy_native_quality_pass(value)

    monkeypatch.setattr(controller, "copy_native_quality_pass", copy)
    assert world.source.produce_native_quality() is None
    assert published == [True]
    after = _native(world)
    assert after.last_winner is before.last_winner
    owned = world.repository._capture_root().market
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("NATIVE_PASS",))
    if restriction == "wildcard":
        assert after.continuation is before.continuation
        assert _market_blocked(owned, _SourceFamily.QUALITY, ("PASS",))
    else:
        assert after.continuation is None


@pytest.mark.parametrize("stage", ["discard", "end"])
def test_cleanup_exception_after_cas_keeps_atomic_winner_and_history(
    stage: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    previous = _native(world).last_winner
    operations = world.hub._publisher._source_operations
    seen = []

    def fail(value: Any) -> None:
        installed = _native(world)
        assert installed.last_winner is not previous
        assert installed.last_winner is not None
        assert installed.continuation is installed.last_winner.history
        assert world.repository._publication.acquire(blocking=False)
        world.repository._publication.release()
        seen.append((value, installed.last_winner))
        raise RuntimeError("after-native-cas")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "_discard" if stage == "discard" else "_end", fail)
        with pytest.raises(RuntimeError, match="after-native-cas"):
            world.source.produce_native_quality()
    assert len(seen) == 1
    assert _native(world).last_winner is seen[0][1]
    assert _native(world).continuation is seen[0][1].history
    assert world.hub._publisher._native_quality_candidate is None
    if stage == "end":
        operations._end(seen[0][0])


@pytest.mark.parametrize(
    ("callsite", "key"),
    [
        ("MarketStateStore._begin_quality_pass", ("PASS",)),
        ("VerdictPublisher._produce_native_quality", ("NATIVE_PASS",)),
    ],
)
def test_update_values_without_original_current_candidate_are_refused_before_copy(
    callsite: str,
    key: tuple[str, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    owner = world.hub._store if key == ("PASS",) else world.hub._publisher
    operations = owner._source_operations
    invocation = operations._begin(_SourceFamily.QUALITY, key, callsite)
    update = _NativeQualityUpdate(
        before.last_winner.publication, before.continuation, before.continuation
    )
    called = []

    def forbidden(_value: object) -> Any:
        called.append(True)
        pytest.fail("donated update copied before original candidate validation")

    monkeypatch.setattr(controller, "copy_native_quality_pass", forbidden)
    try:
        assert operations._stage(invocation, (update,)) is not None
        assert (
            world.source._consume(operations, _SourceFamily.QUALITY, key)
            is MarketSourcePublishStatus.STALE
        )
    finally:
        operations._abort(invocation)
        operations._end(invocation)
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


def test_old_cleanup_never_erases_newer_nested_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    publisher = world.hub._publisher
    operations = publisher._source_operations
    before = _native(world)
    clock = _clock(world)
    original = clock.read_bracket
    nested: list[tuple[Any, object]] = []

    def reading() -> Any:
        result = original()
        if nested:
            return result
        invocation = operations._begin(
            _SourceFamily.QUALITY,
            ("NATIVE_PASS",),
            "VerdictPublisher._produce_native_quality",
            control=MarketControlKind.QUALITY_CLOSED,
        )
        slot = (invocation, object())
        monkeypatch.setattr(publisher, "_native_quality_candidate", slot)
        nested.append(slot)
        return result

    monkeypatch.setattr(clock, "read_bracket", reading)
    assert world.source.produce_native_quality() is None
    assert len(nested) == 1
    assert publisher._native_quality_candidate is nested[0]
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
    operations._abort(nested[0][0])
    operations._end(nested[0][0])


def test_native_repair_preserves_legacy_rows_and_does_not_open_legacy_pass_fence() -> None:
    world = prior._world(history=False)
    world.hub._publisher.run_pass()
    legacy = world.repository._capture_root().market.observations.quality
    assert legacy is not None
    assert world.source.produce_native_quality() is not None
    assert world.repository._capture_root().market.observations.quality is legacy
    operations = world.hub._store._source_operations
    invocation = operations._begin(
        _SourceFamily.QUALITY,
        ("PASS",),
        "MarketStateStore._begin_quality_pass",
        control=MarketControlKind.QUALITY_CLOSED,
    )
    operations._abort(invocation)
    operations._end(invocation)
    closed = world.repository._capture_root().market
    assert closed.observations.quality is None
    assert _market_blocked(closed, _SourceFamily.QUALITY, ("PASS",))
    assert world.source.produce_native_quality() is not None
    after = world.repository._capture_root().market
    assert after.observations.quality is None
    assert _market_blocked(after, _SourceFamily.QUALITY, ("PASS",))
    assert not _market_blocked(after, _SourceFamily.QUALITY, ("NATIVE_PASS",))


def test_native_pass_never_opens_an_existing_quality_wildcard() -> None:
    world = prior._world(history=False)
    world.source._controller._close(
        world.source,
        _SourceFamily.QUALITY,
        ("*",),
        MarketControlKind.QUALITY_CLOSED,
    )
    assert _market_blocked(
        world.repository._capture_root().market, _SourceFamily.QUALITY, ("NATIVE_PASS",)
    )
    before = _native(world)
    with pytest.raises(NativeQualityUnavailableError, match="wildcard is closed"):
        world.source.produce_native_quality()
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
    owned = world.repository._capture_root().market
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("NATIVE_PASS",))
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("PASS",))


def test_real_candle_series_is_unavailable_without_inventing_evaluation_utc() -> None:
    world = prior._world(history=True)
    assert world.hub._candle_store is not None
    assert world.hub._candle_store.series_facts(prior.BTC.symbol) is not None
    before = _native(world)
    with pytest.raises(NativeQualityUnavailableError, match="UTC-dependent"):
        world.source.produce_native_quality()
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


@pytest.mark.parametrize("field", ["weight", "uncertainty", "zero-span", "negative-baseline"])
def test_invalid_native_numbers_are_refused_before_original_clock(
    field: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    if field == "weight":
        monkeypatch.setattr(
            world.hub._store._meta[prior.BTC.symbol].activity, "_weight", float("nan")
        )
    elif field == "uncertainty":
        monkeypatch.setattr(world.hub._lag, "_uncertainty_ms", float("inf"))
    elif field == "zero-span":
        monkeypatch.setattr(world.hub._lag._tracker._window, "_window_ns", 0)
    else:
        monkeypatch.setattr(world.hub._lag._tracker, "_baseline_ns", -1)
    reads = []

    def forbidden() -> Any:
        reads.append(True)
        pytest.fail("invalid raw numeric operand passed M0")

    monkeypatch.setattr(_clock(world), "read_bracket", forbidden)
    with pytest.raises((NativeQualityUnavailableError, ValueError)):
        world.source.produce_native_quality()
    assert reads == []
    assert _native(world).last_winner is None


def test_wildcard_refusal_precedes_raw_and_clock_without_burning_last_winner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    world.source._controller._close(
        world.source,
        _SourceFamily.QUALITY,
        ("*",),
        MarketControlKind.QUALITY_CLOSED,
    )
    called = []

    def forbidden() -> Any:
        called.append(True)
        pytest.fail("wildcard refusal followed raw or clock work")

    monkeypatch.setattr(world.source, "_capture_native_quality_raw", forbidden)
    monkeypatch.setattr(_clock(world), "read_bracket", forbidden)
    with pytest.raises(NativeQualityUnavailableError, match="wildcard is closed"):
        world.source.produce_native_quality()
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


def test_native_controller_independently_refuses_wildcard_before_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    world.source._controller._close(
        world.source,
        _SourceFamily.QUALITY,
        ("*",),
        MarketControlKind.QUALITY_CLOSED,
    )
    copied = []

    def forbidden(_value: object) -> Any:
        copied.append(True)
        pytest.fail("native wildcard update copied before independent controller guard")

    # Isolate the later guard only. All actual original producer/time/slot work
    # remains intact; no synthetic DTO or root is supplied to installation.
    monkeypatch.setattr(bridge, "_market_blocked", lambda *_args: False)
    monkeypatch.setattr(controller, "copy_native_quality_pass", forbidden)
    assert world.source.produce_native_quality() is None
    assert copied == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
    owned = world.repository._capture_root().market
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("NATIVE_PASS",))
    assert _market_blocked(owned, _SourceFamily.QUALITY, ("PASS",))


def test_a_newer_native_pass_begun_during_capture_never_reads_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The pass is no longer the one current invocation once a newer pass begins on its slot.
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    operations = world.hub._publisher._source_operations
    capture = world.source._capture_native_quality_raw
    called = []
    newer = []

    def changed() -> Any:
        raw = capture()
        newer.append(
            operations._begin(
                _SourceFamily.QUALITY,
                ("NATIVE_PASS",),
                "VerdictPublisher._produce_native_quality",
                control=MarketControlKind.QUALITY_CLOSED,
            )
        )
        return raw

    def forbidden() -> Any:
        called.append("clock")
        pytest.fail("a superseded pass reached the original bracket")

    monkeypatch.setattr(world.source, "_capture_native_quality_raw", changed)
    monkeypatch.setattr(_clock(world), "read_bracket", forbidden)
    try:
        assert world.source.produce_native_quality() is None
    finally:
        for invocation in newer:
            operations._abort(invocation)
            operations._end(invocation)
    assert len(newer) == 1
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
