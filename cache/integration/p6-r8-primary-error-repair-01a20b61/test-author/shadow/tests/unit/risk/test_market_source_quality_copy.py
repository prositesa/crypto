"""Original Store-to-Root publication baseline, not latency or ENTRY acceptance.

The full captured catalogue enters the original HTTP parser and registered
producer. Monitoring only counts original synchronous Code; it supplies no
publication, completion, Clock, Source owner or permission. Every published value
is frozen and checked its own fields once when it was built (validate once, OQ1):
the terminal hops return the same values, so nothing here forges or detaches them.
"""

from __future__ import annotations

import json
import sys
from _thread import get_ident
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from types import FunctionType
from typing import TYPE_CHECKING, Any, TypeAliasType, cast, get_args, get_type_hints

import pytest

from tests.unit.binance_market.rest_support import raw_body
from tests.unit.binance_read.scripted import response
from tests.unit.ctl.market_source_support import BTC, NativeWorld, native_world
from tests.unit.marketdata.support import receipt_at, run_async, top_event
from trader.admin.ctl import market_source as bridge
from trader.marketdata.refresh import SCHEDULE_STREAM
from trader.marketdata.state import ApplyResult, SourceClass
from trader.risk import market_source as owned_source
from trader_domain import market_source as quality_source
from trader_domain import quality_publication as quality
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import SessionEvent
from trader_domain.market_source import (
    MarketSourcePublishStatus,
    _copy_quality_update,
    _SourceFamily,
)
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType

    from trader_domain.market_quality import SymbolVerdict


ORIGINAL_WINDOW_COPIES = 0
MAX_WINDOW_COPIES = 64
MONITOR_NAME = "quality-copy-original-baseline"


@dataclass
class _Copies:
    starts: int = 0
    calls: int = 0
    returns: list[object] = field(default_factory=list)
    active: bool = False
    terminal: bool = False
    unwound: bool = False
    unexpected: bool = False
    tool: int = -1


@contextmanager
def _watch_copies(  # noqa: C901, PLR0915 -- One callback/tool ownership lifetime.
    on_start: Callable[[], None] | None = None,
) -> Iterator[_Copies]:
    """Count only the actual synchronous quality-update -> publish interval."""
    monitor = sys.monitoring
    updates = bridge.BinanceMarketSource._quality_updates.__code__
    publish = owned_source.OwnedMarketController._publish.__code__
    copy = quality.copy_quality_pass.__code__
    codes = (updates, publish, copy)
    owner = get_ident()
    observed = _Copies()
    tool = next((value for value in range(5, -1, -1) if monitor.get_tool(value) is None), None)
    if tool is None:
        raise RuntimeError("quality copy observer has no unused monitoring tool")
    observed.tool = tool
    monitor.use_tool_id(tool, MONITOR_NAME)

    def started(code: CodeType, _offset: int) -> None:
        if code not in codes or get_ident() != owner:
            return
        if code is updates:
            observed.starts += 1
            observed.unexpected |= observed.active or observed.starts != 1
            observed.active = True
            if on_start is not None:
                on_start()
        elif observed.active and code is publish:
            observed.terminal = True
        elif observed.active and code is copy:
            if observed.calls == MAX_WINDOW_COPIES:
                observed.unexpected = True
            else:
                observed.calls += 1

    def returned(code: CodeType, _offset: int, value: object) -> None:
        if code not in codes or get_ident() != owner:
            return
        if code is publish and observed.active:
            observed.returns.append(value)
            observed.active = False
            observed.terminal = False

    def unwound(code: CodeType, _offset: int, _error: BaseException) -> None:
        # PY_UNWIND is global-only: reject unrelated Code before thread/state reads.
        if code not in codes:
            return
        if get_ident() == owner and observed.active:
            observed.unwound = True
            observed.active = False
            observed.terminal = False

    callbacks = (
        (monitor.events.PY_START, started),
        (monitor.events.PY_RETURN, returned),
        (monitor.events.PY_UNWIND, unwound),
    )
    previous = []
    try:
        for event, callback in callbacks:
            previous.append((event, monitor.register_callback(tool, event, callback)))
        monitor.set_events(tool, monitor.events.PY_UNWIND)
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield observed
    finally:
        monitor.set_events(tool, 0)
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        for event, callback in reversed(previous):
            monitor.register_callback(tool, event, callback)
        monitor.free_tool_id(tool)


def _captured_world() -> NativeWorld:
    """Use ALL original captured records, not the helper's small listing subset."""
    world = native_world()
    for label, prefix in (("fapi", "/fapi"), ("dapi", "/dapi")):
        world.http.on(
            f"{prefix}/v1/exchangeInfo", response(raw_body(f"exchange_info_{label}.json"))
        )
    world.load()
    frame = world.capture()
    assert {row.listing.venue for row in frame.listings} == {
        ContractVenue.USD_M,
        ContractVenue.COIN_M,
    }
    # These are the complete captured producer inputs; no listing/universe shrink.
    for row in frame.listings:
        label = "fapi" if row.listing.venue is ContractVenue.USD_M else "dapi"
        document = json.loads(raw_body(f"exchange_info_{label}.json"))
        expected = {item["symbol"] for item in document["symbols"]}
        retained = {item.symbol for item in row.listing.records}
        assert retained.isdisjoint(row.listing.skipped_symbols)
        assert retained | set(row.listing.skipped_symbols) == expected
        assert len(row.listing.records) + len(row.listing.skipped_symbols) == len(
            document["symbols"]
        )
    return world


def _final(publication: quality.QualityPassPublication) -> SymbolVerdict:
    return next(row.final for row in publication.rows if row.snapshot.record.symbol == BTC)


def test_original_captured_quality_pass_installs_without_a_terminal_copy() -> None:
    world = _captured_world()
    finance = world.finance()
    with _watch_copies() as observed:
        world.hub._publisher.run_pass()
    assert observed.starts == 1
    assert observed.calls == ORIGINAL_WINDOW_COPIES
    assert observed.returns == [MarketSourcePublishStatus.PUBLISHED]
    assert not observed.active
    assert not observed.unwound
    assert not observed.unexpected
    assert sys.monitoring.get_tool(observed.tool) is None
    frame = world.capture()
    assert frame.quality is not None
    assert len(frame.quality.rows) == len(world.hub._store.snapshots())
    assert world.finance() == finance


def test_genuine_financial_winner_during_terminal_quality_copy_is_not_rebased(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _captured_world()
    repository = world.bundle.repository
    original = _copy_quality_update  # the same function the terminal imports by name
    winner: list[tuple[object, ...]] = []
    with _watch_copies() as observed:

        def terminal_copy(value: object) -> Any:
            if observed.terminal and not winner:
                winner.append(())
                assert repository._publication.acquire(blocking=False)
                repository._publication.release()
                world.financial_commit()
                winner[0] = world.finance()
            return original(value)

        monkeypatch.setattr(owned_source, "_copy_quality_update", terminal_copy)
        world.hub._publisher.run_pass()
    assert winner
    assert observed.returns == [MarketSourcePublishStatus.STALE]
    assert not observed.unexpected
    assert sys.monitoring.get_tool(observed.tool) is None
    assert world.finance() == winner[0]
    frame = world.capture()
    assert frame.quality is None


def test_actual_store_invocation_winner_does_not_publish_the_displaced_candidate() -> None:
    world = _captured_world()
    world.hub._publisher.run_pass()
    store = world.hub._store
    previous_invocation = store._quality_source_invocation
    previous_market = world.bundle.repository._capture_root().market
    assert previous_market is not None
    previous = previous_market.observations.quality
    assert previous_invocation is not None
    assert previous is not None
    finance = world.finance()
    displaced: list[quality_source._ProducerInvocation] = []

    def displace() -> None:
        current = store._quality_source_invocation
        assert type(current) is quality_source._ProducerInvocation
        assert current is not previous_invocation
        # The genuine new pass closes old provenance BEFORE this hostile
        # ended-invocation displacement. It is not a genuine financial winner.
        closed = world.bundle.repository._capture_root().market
        assert closed is not None
        assert closed.observations.quality is None
        assert owned_source._market_blocked(closed, _SourceFamily.QUALITY, ("PASS",))
        displaced.append(current)
        store._quality_source_invocation = previous_invocation

    with _watch_copies(displace) as observed:
        world.hub._publisher.run_pass()
    displaced_market = world.bundle.repository._capture_root().market
    assert displaced_market is not None
    assert displaced_market.observations.quality is None
    assert owned_source._market_blocked(displaced_market, _SourceFamily.QUALITY, ("PASS",))
    fence = displaced_market.fences
    assert type(fence) is owned_source._MarketFence
    assert (fence.closed, fence.kind is quality_source.MarketControlKind.QUALITY_CLOSED) == (
        True,
        True,
    )
    assert (
        observed.starts,
        observed.calls,
        observed.returns,
        observed.terminal,
        observed.unexpected,
    ) == (1, 0, [], False, False)
    assert len(displaced) == 1
    assert (previous_invocation.ended, displaced[0].aborted, displaced[0].ended) == (
        True,
        True,
        True,
    )
    assert world.finance() == finance
    assert store._quality_candidate is None
    assert store._source_operations._active == 0
    assert all(slot.pending is None for slot in store._source_operations._slots.values())
    assert store._source_operations._slots[(_SourceFamily.QUALITY, ("PASS",))].closed
    with _watch_copies() as recovered:
        world.hub._publisher.run_pass()
    restored_market = world.bundle.repository._capture_root().market
    assert restored_market is not None
    assert restored_market.observations.quality is not None
    assert restored_market.observations.quality is not previous
    assert not owned_source._market_blocked(restored_market, _SourceFamily.QUALITY, ("PASS",))
    assert (recovered.calls, recovered.returns, recovered.unexpected) == (
        ORIGINAL_WINDOW_COPIES,
        [MarketSourcePublishStatus.PUBLISHED],
        False,
    )
    assert type(store._quality_source_invocation) is quality_source._ProducerInvocation
    assert (
        store._quality_source_invocation is not previous_invocation,
        store._quality_source_invocation.ended,
        store._quality_source_invocation.aborted,
    ) == (True, True, False)
    assert not store._source_operations._slots[(_SourceFamily.QUALITY, ("PASS",))].closed
    assert world.finance() == finance


def test_original_actual_quality_completion_cannot_be_replayed_or_restaged() -> None:
    world = _captured_world()
    completed: list[quality_source._ProducerCompletion] = []
    code = quality_source._SourceOperations._claim.__code__
    thread = get_ident()
    tool = next(item for item in range(6) if sys.monitoring.get_tool(item) is None)

    def returned(actual: CodeType, _offset: int, value: object) -> None:
        if (
            get_ident() == thread
            and actual is code
            and type(value) is quality_source._ProducerCompletion
        ):
            completed.append(value)

    sys.monitoring.use_tool_id(tool, "quality-original-completion")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
        world.hub._publisher.run_pass()
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
    assert len(completed) == 1
    completion = completed[0]
    assert completion.claimed
    assert completion.invocation.ended
    assert not completion.invocation.operations._valid(completion)
    assert world.capture().quality is not None
    before = world.bundle.repository._capture_root()
    finance = world.finance()
    expected = completion.invocation.expected_root
    assert expected is not None
    result = world.source._controller._publish(
        world.source,
        expected,
        quality_source._MarketDelta(completion, completion.updates),
    )
    assert result is MarketSourcePublishStatus.STALE
    assert (
        completion.invocation.operations._stage(completion.invocation, completion.updates) is None
    )
    assert world.bundle.repository._capture_root() is before
    assert world.finance() == finance
    assert sys.monitoring.get_tool(tool) is None


@dataclass
class _RowCopies:
    active: bool = False
    calls: int = 0
    windows: list[tuple[int, MarketSourcePublishStatus]] = field(default_factory=list)
    delta: quality_source._MarketDelta | None = None
    unexpected: bool = False
    tool: int = -1


@contextmanager
def _watch_row_copies(
    row: str, on_terminal: Callable[[], None] | None = None
) -> Iterator[_RowCopies]:
    updates = (
        bridge.BinanceMarketSource._instrument_updates.__code__
        if row == "instrument"
        else bridge.BinanceMarketSource._schedule_updates.__code__
    )
    constructor = (
        quality_source.OwnedInstrument.__init__.__code__
        if row == "instrument"
        else quality_source.OwnedSchedule.__init__.__code__
    )
    publish = owned_source.OwnedMarketController._publish.__code__
    state = _RowCopies()
    monitor = sys.monitoring
    tool = next((i for i in range(5, -1, -1) if monitor.get_tool(i) is None), None)
    assert tool is not None
    state.tool = tool
    monitor.use_tool_id(tool, "row-pass-original-constructor-count")

    def started(code: CodeType, _offset: int) -> None:
        if code is updates:
            state.unexpected |= state.active
            state.active, state.calls = True, 0
        elif code is constructor and state.active:
            state.calls += 1
            if on_terminal is not None:
                on_terminal()
        elif code is publish and state.active and state.delta is None:
            frame = sys._getframe(1)
            assert frame.f_code is code
            delta = frame.f_locals["delta"]
            assert type(delta) is quality_source._MarketDelta
            state.delta = delta

    def returned(code: CodeType, _offset: int, value: object) -> None:
        if code is publish and state.active:
            assert type(value) is MarketSourcePublishStatus
            assert len(state.windows) < MAX_WINDOW_COPIES
            state.windows.append((state.calls, value))
            state.active = False

    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        for code in (updates, constructor, publish):
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield state
    finally:
        for code in (updates, constructor, publish):
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)


def _drive_row(world: NativeWorld, row: str, *, update_id: int = 100) -> None:
    if row == "instrument":
        event = top_event(update_id=update_id, event_ms=world.clock.now_utc_ns() // 1_000_000)
        assert (
            world.hub._store.apply_book_top(
                event,
                receipt_at(world.clock),
                source_class=SourceClass.REALTIME,
                connection="row-test",
            )
            is ApplyResult.APPLIED
        )
    else:
        assert run_async(world.hub._schedule.read_once())


def _row_points(world: NativeWorld, row: str) -> tuple[object, object, object]:
    root = world.bundle.repository._capture_root()
    assert root.market is not None
    rows = root.market.observations
    if row == "instrument":
        point = rows.instruments[InstrumentKey(ContractVenue.USD_M, BTC)]
        return point, point.snapshot, world.hub._store.snapshot(BTC)
    assert rows.schedule is not None
    return rows.schedule, rows.schedule.schedule, world.hub._schedule._source_schedule


def _assert_row_publication(world: NativeWorld, row: str) -> None:
    point, published, original = _row_points(world, row)
    assert published == original
    first, second = world.capture(), world.capture()
    if row == "instrument":
        public1 = next(item for item in first.instruments if item.snapshot.record.symbol == BTC)
        public2 = next(item for item in second.instruments if item.snapshot.record.symbol == BTC)
        assert point == world.source._instrument(BTC)
        assert public1 == public2 == point
    else:
        assert first.schedule is not None
        assert second.schedule is not None
        assert first.schedule == second.schedule == point
        assert point == world.source._schedule()


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_row_producer_constructs_once_at_terminal_and_publishes_equal_graphs(
    row: str,
) -> None:
    world = _captured_world()
    if row == "schedule":
        # Prime genuine session receipts before measuring one fresh schedule read.
        _drive_row(world, row)
    finance = world.finance()
    with _watch_row_copies(row) as observed:
        _drive_row(world, row)
    assert observed.windows
    assert all(
        count == 1 and result is MarketSourcePublishStatus.PUBLISHED
        for count, result in observed.windows
    )
    assert not observed.unexpected
    assert not observed.active
    assert sys.monitoring.get_tool(observed.tool) is None
    _assert_row_publication(world, row)
    assert world.finance() == finance


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_row_financial_winner_refuses_old_candidate_and_does_not_rebase(row: str) -> None:
    world = _captured_world()
    if row == "schedule":
        _drive_row(world, row)
    winner: list[tuple[object, ...]] = []

    def commit() -> None:
        if not winner:
            winner.append(())
            world.financial_commit()
            winner[0] = world.finance()

    with _watch_row_copies(row, commit) as observed:
        _drive_row(world, row)
    assert winner
    assert observed.windows[0][1] is MarketSourcePublishStatus.STALE
    assert world.finance() == winner[0]
    assert observed.delta is not None
    invocation = observed.delta.completion.invocation
    assert invocation.ended
    assert invocation.operations._active == 0
    assert all(slot.pending is None for slot in invocation.operations._slots.values())
    _drive_row(world, row, update_id=101)
    _row_points(world, row)
    assert world.finance() == winner[0]


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_completed_row_delta_cannot_be_replayed_or_published_by_another_owner(
    row: str,
) -> None:
    world = _captured_world()
    with _watch_row_copies(row) as observed:
        _drive_row(world, row)
    delta = observed.delta
    assert delta is not None
    invocation = delta.completion.invocation
    assert invocation.ended
    root = world.bundle.repository._capture_root()
    finance = world.finance()
    assert (
        world.source._controller._publish(world.source, invocation.expected_root, delta)
        is MarketSourcePublishStatus.STALE
    )
    # Single writer: only the controller's fixed producer publishes into its Root.
    with pytest.raises(TypeError, match="fixed native owner"):
        world.source._controller._publish(object(), invocation.expected_root, delta)
    assert world.bundle.repository._capture_root() is root
    assert world.finance() == finance


def _prepared_row(world: NativeWorld, row: str) -> object:
    if row == "instrument":
        point = world.source._instrument(BTC)
        assert point is not None
        return quality_source._prepare_instrument_pass(
            BTC,
            point.snapshot,
            (point.top_connection, point.mark_connection, point.book_connection),
            (
                point.tracked_since_mono_ns,
                point.activity_rate_per_s,
                point.activity_evaluated_mono_ns,
            ),
        )
    assert run_async(world.hub._schedule.read_once())
    schedule = world.source._schedule()
    assert schedule is not None
    return quality_source._prepare_schedule_pass(
        schedule.schedule,
        schedule.accepted_mono_ns,
        schedule.read_time_basis,
        schedule.selected_sessions,
    )


@pytest.mark.parametrize("absent", ["schedule", "receipt", "both"])
def test_row_schedule_clear_preserves_original_none_semantics_without_publication_grant(
    absent: str,
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, "schedule")
    assert type(prepared) is quality_source._SchedulePassUpdate
    root = world.bundle.repository._capture_root()
    cleared = quality_source._prepare_schedule_pass(
        None if absent in ("schedule", "both") else prepared.schedule,
        None if absent in ("receipt", "both") else prepared.accepted_mono_ns,
        prepared.read_time_basis,
        prepared.selected_sessions,
    )
    result = quality_source._copy_row_pass(cleared)
    assert type(result) is quality_source._ScheduleUpdate
    assert result.value is None
    assert world.bundle.repository._capture_root() is root


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_terminal_row_strict_codec_rejects_bool_and_foreign_payload_without_getters(
    row: str,
) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, row)
    copy_row = quality_source._copy_row_pass
    calls: list[str] = []

    class Donor:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("foreign row getter executed")

    with pytest.raises(TypeError, match="exact original instrument or schedule pass"):
        copy_row(Donor())
    name = "snapshot" if row == "instrument" else "schedule"
    original = getattr(prepared, name)
    object.__setattr__(prepared, name, Donor())
    with pytest.raises((TypeError, ValueError)):
        copy_row(prepared)
    assert calls == []
    object.__setattr__(prepared, name, original)
    scalar = "tracked_since_mono_ns" if row == "instrument" else "accepted_mono_ns"
    original_scalar = getattr(prepared, scalar)
    object.__setattr__(prepared, scalar, True)
    with pytest.raises((TypeError, ValueError)):
        copy_row(prepared)
    object.__setattr__(prepared, scalar, original_scalar)
    assert copy_row(prepared).value is not None


@pytest.mark.parametrize("prepared_row", ["instrument", "schedule"])
def test_a_prepared_row_does_not_block_quality_or_the_other_row(prepared_row: str) -> None:
    world = _captured_world()
    prepared = _prepared_row(world, prepared_row)
    finance = world.finance()
    world.hub._publisher.run_pass()
    assert world.capture().quality is not None
    _drive_row(world, "schedule" if prepared_row == "instrument" else "instrument")
    assert world.finance() == finance
    assert quality_source._copy_row_pass(prepared).value is not None


def test_row_terminal_key_validation_keeps_original_reducer_and_no_data_publication_grant() -> None:
    world = _captured_world()
    point = world.source._instrument(BTC)
    assert point is not None
    prepared = quality_source._prepare_instrument_pass(
        "ETHUSDT",
        point.snapshot,
        (point.top_connection, point.mark_connection, point.book_connection),
        (point.tracked_since_mono_ns, point.activity_rate_per_s, point.activity_evaluated_mono_ns),
    )
    root = world.bundle.repository._capture_root()
    assert root.market is not None
    copied = quality_source._copy_row_pass(prepared)
    with pytest.raises(ValueError, match="instrument original belongs to another native key"):
        owned_source._changed(root.market.observations, copied)
    assert world.bundle.repository._capture_root() is root


def test_unlisted_actual_store_top_keeps_original_no_update_branch_and_finance() -> None:
    world = _captured_world()
    root = world.bundle.repository._capture_root()
    finance = world.finance()
    event = top_event(symbol="NOTLISTEDUSDT", event_ms=world.clock.now_utc_ns() // 1_000_000)
    with _watch_row_copies("instrument") as observed:
        result = world.hub._store.apply_book_top(
            event, receipt_at(world.clock), source_class=SourceClass.REALTIME, connection="row-test"
        )
    assert result is ApplyResult.GHOST
    assert observed.windows == []
    assert observed.calls == 0
    assert world.bundle.repository._capture_root() is root
    assert world.finance() == finance
    assert world.hub._store._source_operations._active == 0


def test_actual_session_producer_without_keeper_schedule_publishes_original_clear_only() -> None:
    world = _captured_world()
    keeper = world.hub._schedule
    assert keeper._source_schedule is None
    schedule = run_async(keeper._rest.fetch_trading_schedule())
    assert schedule.sessions
    finance = world.finance()
    event = SessionEvent(stream=SCHEDULE_STREAM, state=schedule.sessions[0])
    with _watch_row_copies("schedule") as observed:
        world.hub._store.apply_session(event, receipt_at(world.clock))
    assert observed.windows == [(0, MarketSourcePublishStatus.PUBLISHED)]
    assert not observed.active
    assert not observed.unexpected
    assert world.capture().schedule is None
    assert world.finance() == finance
    assert keeper._source_schedule is None


def test_actual_malformed_row_terminal_aborts_staged_invocation_and_fresh_producer_recovers() -> (
    None
):
    world = _captured_world()
    store = world.hub._store
    meta = store._meta[BTC]
    tracked = meta.tracked_since_ns
    finance = world.finance()
    try:
        object.__setattr__(meta, "tracked_since_ns", True)
        with (
            _watch_row_copies("instrument") as observed,
            pytest.raises(TypeError, match="exact original native field type"),
        ):
            _drive_row(world, "instrument")
    finally:
        object.__setattr__(meta, "tracked_since_ns", tracked)
    assert observed.delta is not None
    invocation = observed.delta.completion.invocation
    assert invocation.aborted
    assert invocation.ended
    assert invocation.operations._active == 0
    assert all(slot.pending is None for slot in invocation.operations._slots.values())
    assert invocation.operations._slots[(_SourceFamily.INSTRUMENT, (BTC,))].closed
    assert sys.monitoring.get_tool(observed.tool) is None
    assert world.finance() == finance
    with _watch_row_copies("instrument") as restored:
        _drive_row(world, "instrument", update_id=101)
    assert restored.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not restored.active
    assert not restored.unexpected
    assert world.finance() == finance


@contextmanager
def _watch_original_owned_hint_calls(kind: type[object]) -> Iterator[list[type[object]]]:
    """Observe original stdlib hint resolution without replacing any fenced helper."""
    function = get_type_hints
    assert type(function) is FunctionType
    code = function.__code__
    owner = get_ident()
    calls: list[type[object]] = []
    monitor = sys.monitoring
    tool = next((i for i in range(5, -1, -1) if monitor.get_tool(i) is None), None)
    assert tool is not None
    monitor.use_tool_id(tool, "owned-fresh-annotation-hint-count")
    assert monitor.get_events(tool) == 0
    previous_mask = monitor.get_local_events(tool, code)
    assert previous_mask == 0

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code and get_ident() == owner:
            frame = sys._getframe(1)
            try:
                if frame.f_code is code and frame.f_locals["obj"] is kind:
                    assert len(calls) < MAX_WINDOW_COPIES
                    calls.append(kind)
            finally:
                del frame

    previous = monitor.register_callback(tool, monitor.events.PY_START, entered)
    try:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield calls
    finally:
        monitor.set_local_events(tool, code, previous_mask)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert function.__code__ is code


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution(
    row: str,
) -> None:
    world = _captured_world()
    if row == "schedule":
        # Same genuine fresh-session phase as the original terminal-copy baseline.
        _drive_row(world, row)
        assert world.hub._store._source_sessions
    applied = world.hub._schedule._counters.applied
    kind = quality_source.OwnedInstrument if row == "instrument" else quality_source.OwnedSchedule
    assert kind.__mro__[1] is quality_source._CheckedValue
    for base in kind.__mro__[1:]:
        assert not vars(base).get("__annotations__", {})
    annotations = kind.__annotations__
    fresh = dict(annotations)
    assert fresh is not annotations
    assert fresh == get_type_hints(kind)
    assert set(fresh) == {item.name for item in fields(cast("Any", kind))}
    finance = world.finance()
    with _watch_original_owned_hint_calls(kind) as hints:
        # A real positive observation first; no counter reset hides a callback.
        assert get_type_hints(kind) == fresh
        with _watch_row_copies(row) as copies:
            _drive_row(world, row)
    assert hints == [kind]
    assert world.hub._schedule._counters.applied == applied
    assert copies.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not copies.unexpected
    _assert_row_publication(world, row)
    assert world.finance() == finance
    assert kind.__annotations__ is annotations
    assert fresh == annotations


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_owned_fresh_annotations_keep_strict_own_fields_and_missing_shell_refusal(
    row: str,
) -> None:
    world = _captured_world()
    _drive_row(world, row)
    original, _detached, _stored = _row_points(world, row)
    kind = type(original)
    kwargs = {item.name: getattr(original, item.name) for item in fields(cast("Any", kind))}
    malformed = dict(kwargs)
    malformed["snapshot" if row == "instrument" else "schedule"] = None
    with pytest.raises(TypeError, match="exact original native field type"):
        cast("Callable[..., object]", kind)(**malformed)
    shell = object.__new__(kind)
    with pytest.raises(AttributeError):
        quality_source._checked_fields(shell)
    healthy = cast("Callable[..., object]", kind)(**kwargs)
    assert healthy == original
    assert healthy is not original


@pytest.mark.parametrize(
    "kind",
    quality_source._CheckedValue.__subclasses__(),
    ids=lambda kind: kind.__name__,
)
def test_all_checked_owned_classes_have_fresh_complete_resolved_own_hints(
    kind: type[object],
) -> None:
    original = kind.__annotations__
    fresh = dict(original)
    complete = get_type_hints(kind)
    assert fresh is not original
    assert fresh == complete
    assert set(fresh) == {item.name for item in fields(cast("Any", kind))}
    assert all(not isinstance(value, str) for value in fresh.values())
    for base in kind.__mro__[1:]:
        assert not vars(base).get("__annotations__", {})
    fresh.clear()
    assert kind.__annotations__ is original
    assert original == complete


def test_original_book_level_alias_is_not_expanded_by_full_hint_resolution() -> None:
    kind = cast("type[object]", vars(quality_source)["BookView"])
    original = kind.__annotations__["bids"]
    resolved = get_type_hints(kind)["bids"]
    alias = get_args(original)[0]
    assert type(alias) is TypeAliasType
    assert alias.__name__ == "Level"
    assert get_args(resolved)[0] is alias
    assert resolved == original
    assert get_args(alias.__value__) == (
        vars(quality_source)["Decimal"],
        vars(quality_source)["Decimal"],
    )


@pytest.mark.parametrize("row", ["instrument", "schedule"])
def test_actual_nested_row_publication_avoids_hint_resolution(
    row: str,
) -> None:
    world = _captured_world()
    if row == "schedule":
        _drive_row(world, row)
        assert world.hub._store._source_sessions
    kind = cast(
        "type[object]",
        vars(quality_source)["SymbolSnapshot" if row == "instrument" else "TradingSchedule"],
    )
    applied = world.hub._schedule._counters.applied
    finance = world.finance()
    with _watch_original_owned_hint_calls(kind) as hints:
        assert get_type_hints(kind) == kind.__annotations__
        with _watch_row_copies(row) as copies:
            _drive_row(world, row)
    assert hints == [kind]
    assert copies.windows == [(1, MarketSourcePublishStatus.PUBLISHED)]
    assert not copies.unexpected
    assert not copies.active
    assert world.hub._schedule._counters.applied == applied
    _assert_row_publication(world, row)
    assert world.finance() == finance
