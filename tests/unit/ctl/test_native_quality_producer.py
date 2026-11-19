"""Genuine original native producer; these fixtures start no live runtime."""

from collections.abc import Callable
from typing import Any, cast

import pytest

import trader.admin.ctl.market_source as bridge
import trader.risk.market_source as controller
from tests.unit.ctl import test_paper_config_wiring as financial_prior
from tests.unit.ctl import test_stage_a_wiring as prior
from trader.marketdata.state import MarketStateStore
from trader.marketdata.universe import UniverseTracker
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
    _copy_native_history,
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

    with pytest.raises(NativeQualityUnavailableError, match="continuation unavailable"):
        world.source.produce_native_quality()
    assert world.repository._capture_root().market.native_quality.last_winner is winner
    assert world.repository._capture_root().market.native_quality.continuation is None


def _native(world: Any) -> Any:
    return world.repository._capture_root().market.native_quality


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
def test_genuine_other_root_winner_stales_native_pass_even_with_same_market_leaf(
    race: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    history = _native(world).continuation
    winner = _native(world).last_winner
    original = bridge._READ_BRACKET
    roots = []

    def reading(clock: Any) -> Any:
        result = original(clock)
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

    monkeypatch.setattr(bridge, "_READ_BRACKET", reading)
    assert world.source.produce_native_quality() is None
    assert len(roots) == 1
    assert _native(world).last_winner is winner
    assert _native(world).continuation is history
    if race == "financial":
        assert world.repository._capture_root().head is roots[0].head
    else:
        assert world.repository._capture_root().clock is roots[0].clock


def test_full_frozen_raw_precedes_original_bracket_and_no_live_getter_follows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    captured = []
    order = []
    raw_capture, read = bridge._NQ_CAPTURE, bridge._READ_BRACKET

    def capture(owner: Any) -> Any:
        value = raw_capture(owner)
        order.append("all-raw-and-history-precursor")
        captured.append(value)
        return value

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("live quality source was consulted after the original bracket")

    def reading(clock: Any) -> Any:
        assert order == ["all-raw-and-history-precursor"]
        order.append("original-M0-U-M1")
        value = read(clock)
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

    monkeypatch.setattr(bridge, "_NQ_CAPTURE", capture)
    monkeypatch.setattr(bridge, "_READ_BRACKET", reading)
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


@pytest.mark.parametrize("race", ["clock", "closure"])
def test_a_root_published_during_the_controller_copy_survives_the_native_install(
    race: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Copy-on-write lost-update protection of the native install: the candidate is built from
    # the staged Root, and the controller copy runs off the publication lock after every earlier
    # currentness check, so only the install CAS can refuse a Root published during it.
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    roots: list[Any] = []

    def copy(value: Any) -> Any:
        if not roots:
            assert world.repository._publication.acquire(blocking=False), "copy ran under lock"
            world.repository._publication.release()
            staged = world.repository._capture_root()
            if race == "clock":
                world.repository.clock_source().invalidate()
            else:
                world.source.writer.close_control(
                    MarketControlKind.LINK_LOST, symbols=(prior.BTC.symbol,)
                )
            published = world.repository._capture_root()
            assert published is not staged
            roots.append(published)
        return copy_native_quality_pass(value)

    monkeypatch.setattr(controller, "copy_native_quality_pass", copy)
    assert world.source.produce_native_quality() is None
    assert len(roots) == 1
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
    current = world.repository._capture_root()
    if race == "clock":
        assert current.clock is roots[0].clock
    else:
        assert current.market is not None
        assert _market_blocked(current.market, _SourceFamily.INSTRUMENT, (prior.BTC.symbol,))


@pytest.mark.parametrize("stage", ["discard", "end"])
def test_cleanup_exception_after_cas_keeps_atomic_winner_and_history(
    stage: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    previous = _native(world).last_winner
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
        if stage == "discard":

            def action(slot: Any, completed: Any) -> Callable[[], None]:
                def discard() -> None:
                    fail((slot, completed))

                return discard

            patch.setattr(bridge, "_nq_discard_action", action)
        else:
            patch.setattr(bridge, "_NQ_END", fail)
        with pytest.raises(RuntimeError, match="after-native-cas"):
            world.source.produce_native_quality()
    assert len(seen) == 1
    assert _native(world).last_winner is seen[0][1]
    assert _native(world).continuation is seen[0][1].history
    assert world.hub._publisher._native_quality_candidate is None
    if stage == "end":
        seen[0][0][bridge._NQ_L_END]()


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
    original = bridge._READ_BRACKET
    nested = []

    def reading(clock: Any) -> Any:
        result = original(clock)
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

    monkeypatch.setattr(bridge, "_READ_BRACKET", reading)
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


class _Foreign:
    def __init__(self) -> None:
        self.called: list[str] = []

    def __iter__(self) -> Any:
        self.called.append("iter")
        raise AssertionError("foreign iterator")

    def __bool__(self) -> bool:
        self.called.append("bool")
        raise AssertionError("foreign truth value")

    def __float__(self) -> float:
        self.called.append("float")
        raise AssertionError("foreign number")

    def __getattr__(self, _name: str) -> Any:
        self.called.append("getattr")
        raise AssertionError("foreign field")

    def __hash__(self) -> int:
        self.called.append("hash")
        return 1


@pytest.mark.parametrize(
    "field",
    [
        "snapshots",
        "metadata",
        "activity",
        "weight",
        "top-link",
        "rtt-hosts",
        "lag-samples",
        "lag-baseline",
        "proof-ledger",
        "runner",
        "book-target",
        "candles",
    ],
)
def test_foreign_raw_operands_are_never_called_and_refused_before_m0(
    field: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    donor = _Foreign()
    hub = world.hub
    meta = hub._store._meta[prior.BTC.symbol]
    fields = {
        "snapshots": (hub._store, "_snapshots"),
        "metadata": (hub._store, "_meta"),
        "activity": (meta, "activity"),
        "weight": (meta.activity, "_weight"),
        "top-link": (meta, "top_connection"),
        "rtt-hosts": (hub._publisher._rtt, "_hosts"),
        "lag-samples": (hub._lag._tracker._window, "_samples"),
        "lag-baseline": (hub._lag._tracker, "_baseline_ns"),
        "proof-ledger": (hub._reconciler, "_ledger"),
    }
    if field in fields:
        owner, name = fields[field]
        monkeypatch.setattr(owner, name, donor)
    elif field == "runner":
        cast("Any", hub._supervisor._runners)["foreign"] = donor
    elif field == "book-target":
        hub._tracker.watch((prior.BTC.symbol,))
        cast("Any", hub._sync._targets)[prior.BTC.symbol] = donor
    else:
        monkeypatch.setattr(hub, "_candles", donor)
    before = _native(world)
    read = []

    def forbidden(_clock: Any) -> Any:
        read.append(True)
        pytest.fail("clock bracket preceded complete finite raw validation")

    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    with pytest.raises((NativeQualityUnavailableError, TypeError, ValueError)):
        world.source.produce_native_quality()
    assert donor.called == []
    assert read == []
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

    def forbidden(_clock: Any) -> Any:
        reads.append(True)
        pytest.fail("invalid raw numeric operand passed M0")

    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    with pytest.raises((NativeQualityUnavailableError, ValueError)):
        world.source.produce_native_quality()
    assert reads == []
    assert _native(world).last_winner is None


class _Descriptor:
    def __init__(self) -> None:
        self.called = False

    def __get__(self, _instance: object, _owner: object) -> Any:
        self.called = True
        raise AssertionError("donated source descriptor")


@pytest.mark.parametrize(
    ("owner", "name"),
    [
        (MarketStateStore, "book_view"),
        (UniverseTracker, "listing_max_age_ns"),
        (bridge.BinanceMarketSource, "_native_quality_prepared"),
    ],
)
def test_source_descriptor_replacement_is_refused_without_binding_it(
    owner: type[Any],
    name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    donor = _Descriptor()
    monkeypatch.setattr(owner, name, donor)
    with pytest.raises(NativeQualityUnavailableError, match="original methods changed"):
        world.source.produce_native_quality()
    assert not donor.called
    assert _native(world).last_winner is None


def test_foreign_dictionary_key_is_not_hashed_or_compared_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    key = _Foreign()
    bad = {key: None}
    key.called.clear()
    monkeypatch.setattr(world.hub._store, "_snapshots", bad)
    with pytest.raises(NativeQualityUnavailableError, match="dictionary key"):
        world.source.produce_native_quality()
    assert key.called == []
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

    def forbidden(_owner: object) -> Any:
        called.append(True)
        pytest.fail("wildcard refusal followed raw or clock work")

    monkeypatch.setattr(bridge, "_NQ_CAPTURE", forbidden)
    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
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


@pytest.mark.parametrize("attack", ["class-current-descriptor", "instance-valid-callable"])
def test_late_operation_replacement_never_dispatches_donor_or_publishes(
    attack: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import MethodType  # noqa: PLC0415 - preserved causal regression local dependency

    from trader_domain.market_source import _SourceOperations  # noqa: PLC0415 - preserved causal regression local dependency

    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    operations = world.hub._publisher._source_operations
    original_current = vars(_SourceOperations)["_current"]
    original_valid = vars(_SourceOperations)["_valid"]
    original_copy = _copy_native_history
    called = []

    def record() -> None:
        acquired = world.repository._publication.acquire(blocking=False)
        if acquired:
            world.repository._publication.release()
        called.append({"under_publication_lock": not acquired})

    class Descriptor:
        def __get__(self, instance: Any, owner: Any) -> Any:
            if instance is None:
                return self
            record()
            return MethodType(original_current, instance)

    def donated_valid(completed: Any) -> bool:
        record()
        return bool(original_valid(operations, completed))

    def copy(value: object) -> Any:
        result = original_copy(value)
        if attack == "class-current-descriptor":
            monkeypatch.setattr(_SourceOperations, "_current", Descriptor())
        else:
            monkeypatch.setattr(operations, "_valid", donated_valid)
        return result

    monkeypatch.setattr(controller, "_copy_native_history", copy)
    result = world.source.produce_native_quality()
    assert called == [], f"late operation donor dispatched: {called}"
    assert result is None
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


@pytest.mark.parametrize("name", ["_current", "_valid", "_discard", "_end"])
def test_operation_instance_donor_is_refused_before_raw_or_clock(
    name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    before = world.repository._capture_root()
    called = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append("donor")
        pytest.fail("operation instance donor was dispatched")

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        called.append("raw-or-clock")
        pytest.fail("refused operation metadata reached raw/clock")

    monkeypatch.setattr(world.hub._publisher._source_operations, name, donor)
    monkeypatch.setattr(bridge, "_NQ_CAPTURE", forbidden)
    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    with pytest.raises(NativeQualityUnavailableError):
        world.source.produce_native_quality()
    assert called == []
    assert world.repository._capture_root() is before


def test_initial_invocation_header_changed_during_capture_never_reads_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    capture = bridge._NQ_CAPTURE
    called = []

    def changed(owner: Any) -> Any:
        raw = capture(owner)
        invocation = world.hub._publisher._source_operations._slots[
            (_SourceFamily.QUALITY, ("NATIVE_PASS",))
        ].active[0]
        invocation.revision += 1
        return raw

    def forbidden(*_args: Any) -> Any:
        called.append("clock")
        pytest.fail("changed initial invocation reached original bracket")

    monkeypatch.setattr(bridge, "_NQ_CAPTURE", changed)
    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    assert world.source.produce_native_quality() is None
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


@pytest.mark.parametrize(
    "attack",
    [
        "slot-map",
        "revision",
        "key",
        "family",
        "callsite",
        "expected-root",
        "completion-updates",
        "operations-storage",
        "controller-storage",
        "controller-registry",
        "repository-storage",
        "completion-descriptor",
        "invocation-descriptor",
        "slot-descriptor",
        "controller-descriptor",
        "repository-descriptor",
        "source-storage",
        "source-controller",
        "source-hub",
        "source-bundle",
    ],
)
def test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate(
    attack: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader_domain.market_source import _ProducerCompletion, _ProducerInvocation, _ProducerSlot  # noqa: PLC0415 - adversarial metadata types

    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    old_root = world.repository._capture_root()
    operations = world.hub._publisher._source_operations
    compact = controller._compact_fences
    donated = []
    mutated: list[str] = []
    copied: list[bool] = []
    original_copy = vars(controller)["_copy_native_history"]
    assert original_copy is _copy_native_history

    class Descriptor:
        def __get__(self, _instance: Any, _owner: Any) -> Any:
            donated.append(attack)
            pytest.fail("late native metadata descriptor was dispatched")

        def __set__(self, _instance: Any, _value: Any) -> None:
            donated.append("descriptor-set")
            pytest.fail("native metadata data descriptor was dispatched")

    with monkeypatch.context() as patch:

        def copied_history(value: Any) -> Any:
            result = original_copy(value)
            copied.append(True)
            return result

        patch.setattr(controller, "_copy_native_history", copied_history)

        def changed(fences: Any) -> Any:
            result = compact(fences)
            if not copied or mutated:
                return result
            slot = operations._slots[(_SourceFamily.QUALITY, ("NATIVE_PASS",))]
            if slot.pending is None:
                return result
            invocation, completed = slot.active[0], slot.pending
            assert completed is not None
            _alter_late_native_metadata(
                world,
                attack,
                patch,
                old_root,
                Descriptor(),
                (invocation, completed),
                (_ProducerSlot, _ProducerCompletion, _ProducerInvocation),
            )
            mutated.append(attack)
            return result

        patch.setattr(controller, "_compact_fences", changed)
        result = world.source.produce_native_quality()
    assert copied == [True]
    assert mutated == [attack]
    assert donated == []
    assert result is None
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


def _alter_late_native_metadata(
    world: Any,
    attack: str,
    patch: pytest.MonkeyPatch,
    old_root: Any,
    descriptor: Any,
    records: tuple[Any, Any],
    kinds: tuple[Any, Any, Any],
) -> None:
    invocation, completed = records
    slot_type, completion_type, invocation_type = kinds
    operations = world.hub._publisher._source_operations
    if attack == "slot-map":
        operations._slots[(_SourceFamily.QUALITY, ("NATIVE_PASS",))] = slot_type()
        return
    changes = {
        "revision": (invocation, "revision", invocation.revision + 1),
        "key": (invocation, "key", ("PASS",)),
        "family": (invocation, "family", _SourceFamily.BOOK),
        "callsite": (invocation, "callsite", "VerdictPublisher.run_pass"),
        "expected-root": (invocation, "expected_root", old_root),
        "completion-updates": (completed, "updates", tuple(item for item in completed.updates)),
        "operations-storage": (operations, "__dict__", dict(vars(operations))),
        "source-storage": (world.source, "__dict__", dict(vars(world.source))),
        "source-controller": (world.source, "_controller", object()),
        "source-hub": (world.source, "_hub", object()),
        "source-bundle": (world.source, "_bundle", object()),
        "controller-storage": (
            world.source._controller,
            "__dict__",
            dict(vars(world.source._controller)),
        ),
        "controller-registry": (
            world.source._controller,
            "_operations",
            frozenset(list(world.source._controller._operations)),
        ),
        "repository-storage": (world.repository, "__dict__", dict(vars(world.repository))),
        "completion-descriptor": (completion_type, "invocation", descriptor),
        "invocation-descriptor": (invocation_type, "revision", descriptor),
        "slot-descriptor": (slot_type, "pending", descriptor),
        "controller-descriptor": (type(world.source._controller), "_owner", descriptor),
        "repository-descriptor": (type(world.repository), "_root", descriptor),
    }
    target, name, value = changes[attack]
    patch.setattr(target, name, value, raising=False)


@pytest.mark.parametrize("target", ["controller", "repository"])
def test_context_descriptor_changed_during_raw_capture_never_dispatches_or_reads_clock(
    target: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    capture = bridge._NQ_CAPTURE
    called = []

    class Descriptor:
        def __get__(self, _instance: Any, _owner: Any) -> Any:
            called.append("descriptor")
            pytest.fail("changed context descriptor was dispatched")

        def __set__(self, _instance: Any, _value: Any) -> None:
            called.append("descriptor-set")
            pytest.fail("native metadata data descriptor was dispatched")

    def forbidden(*_args: Any) -> Any:
        called.append("clock")
        pytest.fail("changed context reached original clock")

    with monkeypatch.context() as patch:

        def changed(owner: Any) -> Any:
            raw = capture(owner)
            if target == "controller":
                patch.setattr(
                    type(world.source._controller), "_repository", Descriptor(), raising=False
                )
            else:
                patch.setattr(type(world.repository), "_root", Descriptor(), raising=False)
            return raw

        patch.setattr(bridge, "_NQ_CAPTURE", changed)
        patch.setattr(bridge, "_READ_BRACKET", forbidden)
        assert world.source.produce_native_quality() is None
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
