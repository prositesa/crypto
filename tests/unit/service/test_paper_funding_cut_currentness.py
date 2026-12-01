"""Original live pair at cut0, with later genuine STREAM receptions.

Only the external loopback exchange supplies DATA. The actual public Source,
Clock, HTTP/WS stack and funding owner issue every positive cut. Moved volatile
DATA never invalidates a cut; its age and its settlement period do.
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.sys.service import paper_funding
from trader.sys.service.paper_funding import (
    NativePaperFunding,
    NativePaperFundingCut,
    PaperFundingUnavailableError,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import LinkPhase
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from types import CodeType

    from trader_domain.market_models import SymbolSnapshot


BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
MAX_AGE_NS = 4000 * NS_PER_MS  # Original PAPER mark/cut horizon, never a functional extension.
FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@dataclass
class _PeerInputs:
    predicted: str = "0.00010000"
    next_shift_ms: int = 0


@dataclass
class _Case:
    source: BinanceMarketSource
    owner: NativePaperFunding
    clock: SystemClock
    peer_inputs: _PeerInputs
    advance_settlement: Callable[[], None]


def _published(case: _Case) -> SymbolSnapshot | None:
    market = case.source._controller._capture().market
    row = None if market is None else market.observations.instruments.get(BTC)
    return None if row is None else row.snapshot


@asynccontextmanager
async def _actual_wire(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[_Case]:  # noqa: PLR0915 -- Original public producer lifecycle.
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        assert type(rig.clock) is SystemClock
        peer.serve_rest(rig)
        anchor = rig.clock.now_utc_ns() // NS_PER_MS - 60_000
        period = peer.HOUR_MS  # Explicit synthetic DATA, no program cadence inference.
        rig.futures.respond(
            "/fapi/v1/fundingRate",
            [
                {
                    "symbol": BTC.symbol,
                    "fundingTime": anchor - period,
                    "fundingRate": "0.0003000",
                    "rateType": "Regular",
                },
                {
                    "symbol": BTC.symbol,
                    "fundingTime": anchor,
                    "fundingRate": "-0.0002500",
                    "rateType": "Regular",
                },
            ],
        )
        inputs = _PeerInputs()
        original_frame = peer.synthetic_frame
        last_mark_ns: list[int | None] = [None]

        def external_frame(name: str, now_ms: int, counter: int) -> str | None:
            if name == "!markPrice@arr@1s":
                now_mono = rig.clock.monotonic_ns()
                previous = last_mark_ns[0]
                if counter != 1 and previous is not None and now_mono - previous < NS_PER_S:
                    return None
                last_mark_ns[0] = now_mono
            raw = original_frame(name, now_ms, counter)
            if raw is None or name != "!markPrice@arr@1s":
                return raw
            document = json.loads(raw)
            for mark in document["data"]:
                mark["T"], mark["r"] = anchor + period + inputs.next_shift_ms, inputs.predicted
            return json.dumps(document)

        def advance_settlement() -> None:
            # Change only loopback-exchange DATA. Both forecast and history still arrive
            # through their original STREAM and HTTP owners before validation.
            rig.futures.respond(
                "/fapi/v1/fundingRate",
                [
                    {
                        "symbol": BTC.symbol,
                        "fundingTime": anchor - period,
                        "fundingRate": "0.0003000",
                        "rateType": "Regular",
                    },
                    {
                        "symbol": BTC.symbol,
                        "fundingTime": anchor + 500,
                        "fundingRate": "-0.0002500",
                        "rateType": "Regular",
                    },
                ],
            )
            inputs.next_shift_ms = 1000

        with monkeypatch.context() as patch:
            patch.setattr(peer, "synthetic_frame", external_frame)
            wiring = BinanceMarketWiring(
                production_market_config(),
                rig.settings(),
                stream_origins=streams.origins,
                allow_plaintext_loopback=True,
            )
            async with wiring.runtime(rig.clock) as runtime:
                source = runtime.hub._store._source_operations._sink
                assert type(source) is BinanceMarketSource
                owner = NativePaperFunding(source, (BTC,))
                try:
                    assert (await source._bundle.service.calibrate_adapter()).usable_for_signing
                    await source._bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
                    await runtime.hub.start()
                    deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS
                    while runtime.hub.listing(ContractVenue.USD_M) is None:
                        assert rig.clock.monotonic_ns() < deadline, "original listing unavailable"
                        await asyncio.sleep(0.02)
                    watched = runtime.hub.watch((BTC.symbol,))
                    assert BTC.symbol in (*watched.added, *watched.already)
                    assert (watched.unknown, watched.not_trading, watched.over_limit) == (
                        (),
                        (),
                        (),
                    )
                    while True:
                        market = source._controller._capture().market
                        row = None if market is None else market.observations.instruments.get(BTC)
                        connection = (
                            None
                            if row is None or market is None
                            else market.observations.connections.get(row.mark_connection or "")
                        )
                        if (
                            row is not None
                            and row.snapshot.mark is not None
                            and connection is not None
                            and connection.facts.phase is LinkPhase.LIVE
                            and source._bundle.service.estimate().usable_for_signing
                        ):
                            break
                        assert rig.clock.monotonic_ns() < deadline, (
                            "native published mark unavailable"
                        )
                        await asyncio.sleep(0.02)
                    # One actual history refresh. A failure remains a genuine setup RED.
                    await owner.refresh(BTC, deadline_ns=deadline, max_age_ns=MAX_AGE_NS)
                    yield _Case(source, owner, rig.clock, inputs, advance_settlement)
                finally:
                    owner.close()


async def _later_mark(case: _Case, previous_mono_ns: int) -> SymbolSnapshot:
    deadline = case.clock.monotonic_ns() + FUNCTIONAL_NS
    while True:
        snapshot = _published(case)
        if (
            snapshot is not None
            and snapshot.mark is not None
            and snapshot.mark_received_mono_ns is not None
            and snapshot.mark_received_mono_ns > previous_mono_ns
        ):
            return snapshot
        assert case.clock.monotonic_ns() < deadline, "later original STREAM reception unavailable"
        await asyncio.sleep(0.02)


def _cut(case: _Case) -> NativePaperFundingCut:
    cut = case.owner.capture(max_age_ns=MAX_AGE_NS)
    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
    return cut


@pytest.mark.parametrize("spelling", ["unchanged", "equal_decimal"])
def test_continuous_original_mark_advances_without_retimestamping_the_issued_cut(
    monkeypatch: pytest.MonkeyPatch, spelling: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            original = (
                cut.utc_ns,
                cut.mono_ns,
                tuple(row.model_dump_json() for row in cut.forecasts),
            )
            origin = case.owner._origin
            history = origin.history[BTC]
            observation = history.observation
            if spelling == "equal_decimal":
                case.peer_inputs.predicted = "0.0001"
                after = await _mark_rate(case, Decimal("0.0001"), cut.mono_ns, representation=True)
            else:
                after = await _later_mark(case, cut.mono_ns)
            assert after.mark is not None
            assert after.mark.event_ms * NS_PER_MS > cut.utc_ns
            assert after.mark_received_mono_ns is not None
            assert after.mark_received_mono_ns > cut.mono_ns
            assert after.mark.funding_rate == cut.forecasts[0].predicted_rate
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            assert origin.history[BTC] is history
            assert history.observation is observation
            assert (
                cut.utc_ns,
                cut.mono_ns,
                tuple(row.model_dump_json() for row in cut.forecasts),
            ) == original

    run_async(scenario())


def test_real_same_material_rest_refresh_keeps_a_young_cut_valid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRICE-MOVES: a re-fetched settlement of the same period is not a refusal."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            origin = case.owner._origin
            history = origin.history.pop(BTC)
            try:
                # Missing history asks the ORIGINAL refresh to perform actual HTTP I/O.
                await case.owner.refresh(
                    BTC,
                    deadline_ns=case.clock.monotonic_ns() + FUNCTIONAL_NS,
                    max_age_ns=MAX_AGE_NS,
                )
                replacement = origin.history[BTC]
                assert replacement is not history
                assert replacement.observation is not history.observation
                assert replacement.observation.page == history.observation.page
                assert replacement.observation.page_accepted_mono_ns > cut.mono_ns
                assert case.clock.monotonic_ns() - cut.mono_ns <= MAX_AGE_NS
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            finally:
                origin.history[BTC] = history
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


def _newer_settled_print(case: _Case, changes: list[tuple[object, str, object]]) -> None:
    """A newer settled print for the SAME next settlement: the cadence stays consistent
    (next - last == last - first), so only the settled-print part of the period moves."""
    history = case.owner._origin.history[BTC]
    first, last = history.observation.page.rows
    step_ms = 1000
    changes.extend(
        (
            (first, "funding_time_ms", first.funding_time_ms),
            (last, "funding_time_ms", last.funding_time_ms),
        )
    )
    object.__setattr__(last, "funding_time_ms", last.funding_time_ms + step_ms)
    object.__setattr__(first, "funding_time_ms", first.funding_time_ms + 2 * step_ms)


@contextmanager
def _one_native_material_change(case: _Case, damage: str) -> Iterator[None]:
    root = case.source._controller._capture()
    assert root.market is not None
    row = root.market.observations.instruments[BTC]
    assert row.mark_connection is not None
    connection = root.market.observations.connections[row.mark_connection]
    changes: list[tuple[object, str, object]] = []
    if damage == "generation":
        assert type(connection.generation) is int
        changes.append((connection, "generation", connection.generation))
        object.__setattr__(connection, "generation", connection.generation + 1)
    elif damage == "connection_name":
        # The actual fixture may have just one LIVE native connection. Rename
        # that SAME genuine row only in the refusal payload; keep every other
        # snapshot predicate true so the sealed NAME is the actual subject.
        connections = root.market.observations.connections
        foreign = row.mark_connection + "/FOREIGN"
        assert foreign not in connections
        offered = dict(connections)
        offered[foreign] = connection
        changes.append((root.market.observations, "connections", connections))
        object.__setattr__(root.market.observations, "connections", offered)
        changes.append((row, "mark_connection", row.mark_connection))
        object.__setattr__(row, "mark_connection", foreign)
    elif damage == "same_rates_new_period":
        history = case.owner._origin.history[BTC]
        first, last = history.observation.page.rows
        period = last.funding_time_ms - first.funding_time_ms
        changes.extend(
            (
                (first, "funding_time_ms", first.funding_time_ms),
                (history, "next_funding_ms", history.next_funding_ms),
            )
        )
        object.__setattr__(first, "funding_time_ms", first.funding_time_ms - period)
        object.__setattr__(history, "next_funding_ms", history.next_funding_ms + period)
        raw = case.source._hub_required()._store.snapshot(BTC.symbol)
        assert raw is not None
        for mark in (row.snapshot.mark, raw.mark):
            assert mark is not None
            if any(previous is mark for previous, _field, _value in changes):
                continue
            changes.append((mark, "next_funding_ms", mark.next_funding_ms))
            object.__setattr__(mark, "next_funding_ms", mark.next_funding_ms + period)
    elif damage == "newer_settled_print":
        _newer_settled_print(case, changes)
    else:
        assert damage == "record"
        raw = case.source._hub_required()._store.snapshot(BTC.symbol)
        assert raw is not None
        # Preserve the original Root↔raw equality so the NEW full-record seal is tested.
        for record in (row.snapshot.record, raw.record):
            if any(previous is record for previous, _field, _value in changes):
                continue
            changes.append((record, "tick_size", record.tick_size))
            object.__setattr__(record, "tick_size", record.tick_size + Decimal("0.01"))
    try:
        yield
    finally:
        for target, field, original in reversed(changes):
            object.__setattr__(target, field, original)


_NEW_PERIOD = ("same_rates_new_period", "newer_settled_print")


@pytest.mark.parametrize("damage", ["generation", "connection_name", "record", *_NEW_PERIOD])
def test_moved_native_data_keeps_a_young_cut_but_a_new_settlement_period_refuses(
    monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """PRICE-MOVES: moved connection/record DATA is age-judged; a new period is a stale fact."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            with _one_native_material_change(case, damage):
                if damage in _NEW_PERIOD:
                    with pytest.raises(
                        PaperFundingUnavailableError,
                        match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$",
                    ):
                        case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
                else:
                    assert case.clock.monotonic_ns() - cut.mono_ns <= MAX_AGE_NS
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


async def _mark_rate(
    case: _Case, rate: Decimal, previous_mono: int, *, representation: bool = False
) -> SymbolSnapshot:
    deadline = case.clock.monotonic_ns() + FUNCTIONAL_NS
    while True:
        current = _published(case)
        if (
            current is not None
            and current.mark is not None
            and current.mark_received_mono_ns is not None
            and current.mark_received_mono_ns > previous_mono
            and current.mark.funding_rate == rate
            and (not representation or current.mark.funding_rate.as_tuple() == rate.as_tuple())
        ):
            return current
        assert case.clock.monotonic_ns() < deadline, "actual requested peer rate unavailable"
        await asyncio.sleep(0.02)


def test_changed_real_stream_prediction_never_invalidates_a_young_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRICE-MOVES: a moved predicted rate is volatile DATA; only the cut age judges it."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            original = case.peer_inputs.predicted
            try:
                case.peer_inputs.predicted = "0.00020000"
                changed = await _mark_rate(case, Decimal("0.00020000"), cut.mono_ns)
                assert changed.mark_received_mono_ns is not None
                assert changed.mark is not None
                assert changed.mark.funding_rate != cut.forecasts[0].predicted_rate
                assert case.clock.monotonic_ns() - cut.mono_ns <= MAX_AGE_NS
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            finally:
                case.peer_inputs.predicted = original
            await _mark_rate(case, Decimal(original), changed.mark_received_mono_ns)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


def test_real_original_four_second_cut_horizon_does_not_renew_with_new_marks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            snapshot = case.owner._origin.reader._owner.capture().snapshot
            # This is the actual age subject, not a setup delay or changed budget.
            await asyncio.sleep((MAX_AGE_NS + NS_PER_MS) / NS_PER_S)
            assert case.clock.monotonic_ns() - cut.mono_ns > MAX_AGE_NS
            assert case.owner._origin.reader._owner.capture().snapshot == snapshot
            with pytest.raises(
                PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
            ):
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            fresh = _cut(case)
            assert fresh is not cut
            assert fresh.mono_ns > cut.mono_ns

    run_async(scenario())


def test_a_newer_hub_mark_than_the_published_root_keeps_a_young_cut_valid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRICE-MOVES: the hub store may hold a mark the Root has not published yet; the cut is
    judged on the published Root and its age, never refused because the hub moved on."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            store = case.source._hub_required()._store
            raw, published = store.snapshot(BTC.symbol), _published(case)
            assert raw is not None
            assert raw.mark is not None
            assert raw.mark_received_mono_ns is not None
            assert published is not None
            newer = replace(
                raw,
                mark=replace(raw.mark, event_ms=raw.mark.event_ms + 1),
                mark_received_mono_ns=raw.mark_received_mono_ns + 1,
            )
            # No await until restoration: the hub cannot apply a frame in between.
            store._snapshots[BTC.symbol] = newer
            try:
                assert _published(case) is published
                assert published.mark != newer.mark
                assert case.clock.monotonic_ns() - cut.mono_ns <= MAX_AGE_NS
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
                assert case.owner.capture(max_age_ns=MAX_AGE_NS).periods == cut.periods
            finally:
                store._snapshots[BTC.symbol] = raw
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


@contextmanager
def _republish_root_during_point(case: _Case) -> Iterator[list[object]]:
    """Republish the controller's Root (same content, new identity, as every clock or market
    publication does) while the funding owner is inside _point, after it captured the Root and
    the clock and before its bracket read. Only that one call, on this thread."""
    bracket = SystemClock.read_bracket.__code__
    point = paper_funding._point.__code__
    repository = case.source._controller._repository
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    replaced: list[object] = []

    def started(actual: CodeType, offset: int) -> None:
        del offset
        if actual is not bracket or replaced or sys._getframe(2).f_code is not point:
            return
        with repository._publication:
            before = repository._root
            repository._root = replace(before)
        replaced.append(before)

    sys.monitoring.use_tool_id(tool, "funding-point-root-republication")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, bracket, sys.monitoring.events.PY_START)
        yield replaced
    finally:
        sys.monitoring.set_local_events(tool, bracket, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)


def test_a_root_republished_during_the_point_keeps_the_point_valid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRICE-MOVES: a Root republished while the point is read is not a refusal; the point keeps
    the Root and clock it captured, and the cut stays judged by age and period."""

    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            with _republish_root_during_point(case) as replaced:
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            assert len(replaced) == 1
            assert case.source._controller._capture() is not replaced[0]
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())
