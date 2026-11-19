"""Original live pair at cut0, with later genuine STREAM receptions.

Only the external loopback exchange supplies DATA. The actual public Source,
Clock, HTTP/WS stack and funding owner issue every positive cut. Private DATA
mutation is a refusal subject, restored before the same original cut is checked
again; a Clock/stale setup failure cannot stand in for that refusal.
"""

from __future__ import annotations

import asyncio
import copy
import json
import sys
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal, DecimalTuple
from pathlib import Path
from textwrap import dedent
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.sys.service import paper_funding
from trader.sys.service.paper_funding import (
    NativePaperFunding,
    NativePaperFundingCut,
    PaperFundingUnavailableError,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_ports import MarketRestError
from trader_domain.market_quality import LinkPhase
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator, Sequence

    from trader_domain.market_models import SymbolSnapshot


BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
MAX_AGE_NS = 4000 * NS_PER_MS  # Original PAPER mark/cut horizon, never a functional extension.
FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
# The original Hub 24h statistics completion pins vars(ContractRecord) and its exact MRO
# tuple; the funding owner's link check reaches that guard before its own pair guard
# (measured DIAG-M24-35d3-A: owner=ContractRecord, added/changed key or MRO).
_HUB_DEFINING_DATA_REFUSAL = r"^24h statistics defining DATA changed$"


@dataclass
class _PeerInputs:
    predicted: str = "0.00010000"


@dataclass
class _Case:
    source: BinanceMarketSource
    owner: NativePaperFunding
    clock: SystemClock
    peer_inputs: _PeerInputs


def _published(case: _Case) -> SymbolSnapshot | None:
    market = case.source._controller._capture().market
    row = None if market is None else market.observations.instruments.get(BTC)
    return None if row is None else row.snapshot


@asynccontextmanager
async def _actual_wire(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[_Case]:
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
                mark["T"], mark["r"] = anchor + period, inputs.predicted
            return json.dumps(document)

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
                    yield _Case(source, owner, rig.clock, inputs)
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


def _composed_record_refusal(
    case: _Case, cut: NativePaperFundingCut, snapshot: SymbolSnapshot
) -> None:
    """Changed ContractRecord DATA: keep the composed refusal, prove the funding guard apart.

    The earlier original Hub guard refuses first on the same ``validate`` path, so that
    exact refusal is retained; the funding consumer's own pair guard is then proven on the
    same actual published snapshot. Neither refusal is weakened or counted for the other.
    """
    with pytest.raises(MarketRestError, match=_HUB_DEFINING_DATA_REFUSAL):
        case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
    with pytest.raises(
        PaperFundingUnavailableError, match=r"^PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED$"
    ):
        paper_funding._snapshot_record_body(snapshot)


def _restore_exact_bases(kind: type, bases: tuple[type, ...], mro: tuple[type, ...]) -> None:
    """Restore ``kind.__bases__`` AND the identical original ``__mro__`` tuple object.

    A plain ``__bases__`` assignment recomputes an equal but NEW MRO tuple; the original Hub
    guard pins the tuple by identity, so every later Hub of this interpreter would refuse
    (measured DIAG-M24-35d3-A: mro_same=False, mro_elem_same=True). For a metaclass other
    than ``type`` CPython takes the MRO from the metaclass ``mro`` and keeps an exact tuple
    result, so a temporary ``mro`` returning the captured tuple restores it exactly.
    """
    meta = type(kind)
    assert meta is not type
    assert "mro" not in vars(meta)

    def original_mro(cls: type) -> Sequence[type]:
        return mro if cls is kind else type.mro(cls)

    type.__setattr__(meta, "mro", original_mro)
    try:
        kind.__bases__ = bases
    finally:
        type.__delattr__(meta, "mro")
    assert "mro" not in vars(meta)
    assert kind.__bases__ is bases
    assert kind.__mro__ is mro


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
            origin = case.owner._origin()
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


@contextmanager
def _one_history_change(case: _Case, damage: str) -> Iterator[None]:
    origin = case.owner._origin()
    history = origin.history[BTC]
    observation = history.observation
    target: object | None = None
    field = ""
    old: object = None
    new: object
    if damage == "history_copy":
        origin.history[BTC] = copy.copy(history)
    elif damage == "observation_copy":
        target, field = history, "observation"
        old = observation
        object.__setattr__(target, field, copy.copy(observation))
    else:
        if damage == "page_copy":
            target, field, new = observation, "page", copy.copy(observation.page)
        elif damage == "request_limit":
            target, field = observation.page.request, "limit"
            new = observation.page.request.limit + 1
        elif damage == "row_mark_price":
            target, field, new = observation.page.rows[-1], "mark_price", Decimal(20001)
        elif damage == "row_rate_representation":
            target, field = observation.page.rows[-1], "funding_rate"
            new = observation.page.rows[-1].funding_rate.quantize(Decimal("0.000000000"))
        elif damage == "body_hash":
            target, field, new = observation, "body_sha256", "f" * 64
        elif damage == "body_available":
            target, field = observation, "body_available_mono_ns"
            new = observation.body_available_mono_ns - 1
        else:
            assert damage == "accepted_time"
            target, field = observation, "page_accepted_mono_ns"
            accepted = observation.page_accepted_mono_ns - 1
            assert accepted >= observation.body_available_mono_ns
            new = accepted
        old = getattr(target, field)
        object.__setattr__(target, field, new)
    try:
        yield
    finally:
        origin.history[BTC] = history
        if target is not None:
            object.__setattr__(target, field, old)


@pytest.mark.parametrize(
    "damage",
    [
        "history_copy",
        "observation_copy",
        "page_copy",
        "request_limit",
        "row_mark_price",
        "row_rate_representation",
        "body_hash",
        "body_available",
        "accepted_time",
    ],
)
def test_original_history_reference_and_entire_body_remain_sealed(
    monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            with (
                _one_history_change(case, damage),
                pytest.raises(
                    PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
                ),
            ):
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            # The SAME old issued cut, not a newly refreshed positive substitute.
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


def test_real_same_material_rest_refresh_cannot_replace_the_issued_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            origin = case.owner._origin()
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
                with pytest.raises(
                    PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
                ):
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            finally:
                origin.history[BTC] = history
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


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
        history = case.owner._origin().history[BTC]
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


@pytest.mark.parametrize(
    "damage", ["generation", "connection_name", "record", "same_rates_new_period"]
)
def test_native_connection_name_generation_and_full_record_cannot_drift(
    monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            with (
                _one_native_material_change(case, damage),
                pytest.raises(
                    PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
                ),
            ):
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


def test_changed_real_stream_prediction_refuses_then_same_cut_restores_with_original_material(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            original = case.peer_inputs.predicted
            try:
                case.peer_inputs.predicted = "0.00020000"
                changed = await _mark_rate(case, Decimal("0.00020000"), cut.mono_ns)
                assert changed.mark_received_mono_ns is not None
                with pytest.raises(
                    PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
                ):
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            finally:
                case.peer_inputs.predicted = original
            await _mark_rate(case, Decimal(original), changed.mark_received_mono_ns)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


@pytest.mark.parametrize("target", ["history_slot", "record_serializer", "record_field"])
def test_original_data_slots_refuse_before_a_donated_property_and_restore(
    monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            snapshot = _published(case)
            assert snapshot is not None
            called: list[bool] = []

            def donated(_owner: object) -> object:
                called.append(True)
                raise AssertionError("donated funding DATA property executed")

            kind, name = {
                "history_slot": (paper_funding._History, "observation"),
                "record_serializer": (ContractRecord, "model_dump_json"),
                "record_field": (ContractRecord, "tick_size"),
            }[target]
            with monkeypatch.context() as patch:
                patch.setattr(kind, name, property(donated), raising=False)
                if kind is ContractRecord:
                    _composed_record_refusal(case, cut, snapshot)
                else:
                    with pytest.raises(
                        PaperFundingUnavailableError,
                        match=r"^PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED$",
                    ):
                        case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
                assert called == []
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            assert called == []

    run_async(scenario())


def test_changed_issued_snapshot_data_cannot_replace_the_original_clock_equality(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            point = paper_funding._ISSUED[cut].point
            original = point.clock_snapshot
            # An invalid opaque proof is only a refusal payload, never a Clock owner.
            offered = replace(original, samples=(), invalidated=True)
            try:
                object.__setattr__(point, "clock_snapshot", offered)
                with pytest.raises(
                    PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
                ):
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            finally:
                object.__setattr__(point, "clock_snapshot", original)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


def test_real_original_four_second_cut_horizon_does_not_renew_with_new_marks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            snapshot = paper_funding._ISSUED[cut].point.clock_snapshot
            # This is the actual age subject, not a setup delay or changed budget.
            await asyncio.sleep((MAX_AGE_NS + NS_PER_MS) / NS_PER_S)
            assert case.clock.monotonic_ns() - cut.mono_ns > MAX_AGE_NS
            assert case.owner._origin().reader._owner.capture().snapshot == snapshot
            with pytest.raises(
                PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
            ):
                case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            fresh = _cut(case)
            assert fresh is not cut
            assert fresh.mono_ns > cut.mono_ns

    run_async(scenario())


_COLD_RECORD_SERIALIZER = dedent(
    """
    import asyncio
    import sys
    from pathlib import Path

    root = Path(sys.argv[2])
    sys.path[:0] = [str(root), str(root / "src")]
    from trader_domain.contract_family import ContractRecord
    assert "trader.sys.service.paper_funding" not in sys.modules
    absent = object()
    old = vars(ContractRecord).get("model_dump_json", absent)
    called = []

    def donor(*args, **kwargs):
        called.append(True)
        raise AssertionError("cold ContractRecord serializer executed")

    setattr(ContractRecord, "model_dump_json",
            property(donor) if sys.argv[1] == "property" else donor)
    try:
        import pytest
        from tests.unit.service.test_paper_funding_cut_currentness import (
            MAX_AGE_NS, _actual_wire, _cut,
        )

        async def scenario():
            with pytest.MonkeyPatch.context() as patch:
                async with _actual_wire(patch) as case:
                    cut = _cut(case)
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
                    assert called == []

        asyncio.run(scenario())
        assert called == []
    finally:
        if old is absent:
            delattr(ContractRecord, "model_dump_json")
        else:
            setattr(ContractRecord, "model_dump_json", old)
    assert vars(ContractRecord).get("model_dump_json", absent) is old
    print("COLD_RECORD_SERIALIZER_DONOR_ZERO_RESTORED", flush=True)
    """
)


@pytest.mark.parametrize("mutation", ["alias", "property"])
def test_cold_contract_record_serializer_is_not_executed_by_native_material(
    monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    completed = run_bounded(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            _COLD_RECORD_SERIALIZER,
            mutation,
            str(root),
        ],
        cwd=root,
        env=None,
        timeout_s=180,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "COLD_RECORD_SERIALIZER_DONOR_ZERO_RESTORED" in completed.stdout

    # This interpreter's original class was never poisoned; a new actual owner
    # graph still issues/validates after the isolated cold mutation is retired.
    async def restored() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(restored())


def test_native_record_body_contains_all_twenty_original_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            row = _published(case)
            assert row is not None
            record = row.record
            expected = (
                record.venue,
                record.symbol,
                record.pair,
                record.contract_type_raw,
                record.status_raw,
                record.underlying_raw,
                record.base_asset,
                record.quote_asset,
                record.margin_asset,
                record.delivery_ms,
                record.onboard_ms,
                record.tick_size.as_tuple(),
                record.step_size.as_tuple(),
                record.min_price.as_tuple(),
                record.max_price.as_tuple(),
                None if record.contract_size is None else record.contract_size.as_tuple(),
                None if record.percent_price_up is None else record.percent_price_up.as_tuple(),
                None if record.percent_price_down is None else record.percent_price_down.as_tuple(),
                None if record.min_notional is None else record.min_notional.as_tuple(),
                None if record.contract_value is None else record.contract_value.as_tuple(),
            )
            body = paper_funding._record_body(record)
            assert len(body) == 20
            assert body == expected
            assert paper_funding._ISSUED[cut].pairs[0].material[0] == expected
            # Scalar identity alone would miss quantum/representation mutation.
            original = record.tick_size
            try:
                parts = original.as_tuple()
                assert type(parts.exponent) is int
                same_value = Decimal((parts.sign, (*parts.digits, 0), parts.exponent - 1))
                assert same_value == original
                object.__setattr__(record, "tick_size", same_value)
                assert paper_funding._record_body(record) != expected
                with pytest.raises(
                    PaperFundingUnavailableError, match=r"^PAPER_FUNDING_CUT_NO_LONGER_CURRENT$"
                ):
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            finally:
                object.__setattr__(record, "tick_size", original)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)

    run_async(scenario())


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "extra_key",
        "foreign_key",
        "extra_slot",
        "private_slot",
        "foreign_symbol",
        "decimal_subclass",
        "bool_integer",
        "foreign_venue",
    ],
)
def test_native_record_storage_rejects_non_native_body_before_foreign_callbacks(
    monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            row = _published(case)
            assert row is not None
            record = row.record
            calls: list[bool] = []

            class Foreign:
                def __hash__(self) -> int:
                    calls.append(True)
                    return 123

                def __eq__(self, _other: object) -> bool:
                    calls.append(True)
                    raise AssertionError("foreign record equality executed")

                def __str__(self) -> str:
                    calls.append(True)
                    raise AssertionError("foreign record conversion executed")

            class ForeignDecimal(Decimal):
                def as_tuple(self) -> DecimalTuple:
                    calls.append(True)
                    raise AssertionError("foreign Decimal conversion executed")

            storage = paper_funding._RECORD_STORAGE
            raw = storage[0][2].__get__(record, ContractRecord)
            original = raw.copy()
            previous_extra = storage[1][2].__get__(record, ContractRecord)
            previous_private = storage[2][2].__get__(record, ContractRecord)
            replacements = {
                "extra_key": ("unknown", "not a native field"),
                "foreign_symbol": ("symbol", Foreign()),
                "decimal_subclass": ("tick_size", ForeignDecimal("0.01")),
                "bool_integer": ("onboard_ms", True),
                "foreign_venue": ("venue", Foreign()),
            }
            try:
                if damage == "missing":
                    raw.pop("pair")
                elif damage == "foreign_key":
                    raw[Foreign()] = "not a native key"
                elif damage == "extra_slot":
                    storage[1][2].__set__(record, {})
                elif damage == "private_slot":
                    storage[2][2].__set__(record, {})
                else:
                    name, offered = replacements[damage]
                    raw[name] = offered
                calls.clear()  # Inserting the negative dict key is not the subject.
                with pytest.raises(
                    PaperFundingUnavailableError,
                    match=r"^PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED$",
                ):
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
                assert calls == []
            finally:
                raw.clear()
                raw.update(original)
                storage[1][2].__set__(record, previous_extra)
                storage[2][2].__set__(record, previous_private)
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            assert calls == []

    run_async(scenario())


@pytest.mark.parametrize("slot", ["__dict__", "__pydantic_extra__", "__pydantic_private__"])
def test_nearer_native_record_storage_property_refuses_before_getter_then_restores(
    monkeypatch: pytest.MonkeyPatch, slot: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            snapshot = _published(case)
            assert snapshot is not None
            calls: list[bool] = []

            def donated(_record: object) -> object:
                calls.append(True)
                raise AssertionError("shadowed native storage getter executed")

            bases = ContractRecord.__bases__
            mro = ContractRecord.__mro__
            with monkeypatch.context() as patch:
                try:
                    if slot == "__dict__":
                        # type.__dict__ cannot be reassigned. Insert the same
                        # donated property in a nearer real model base instead.
                        nearer = type(
                            "FundingNearerNativeDictionary",
                            (bases[0],),
                            {"__module__": __name__, "__dict__": property(donated)},
                        )
                        ContractRecord.__bases__ = (nearer,)
                        assert ContractRecord.__mro__[1] is nearer
                    else:
                        patch.setattr(ContractRecord, slot, property(donated), raising=False)
                    _composed_record_refusal(case, cut, snapshot)
                    assert calls == []
                finally:
                    if slot == "__dict__":
                        # __bases__ belongs to type, not vars(ContractRecord).
                        # MonkeyPatch would try deleting the inherited slot.
                        _restore_exact_bases(ContractRecord, bases, mro)
            assert ContractRecord.__bases__ is bases
            assert ContractRecord.__mro__ is mro
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            assert calls == []

    run_async(scenario())


@pytest.mark.parametrize("damage", ["foreign_scalar", "foreign_key", "record_property"])
def test_hub_only_record_is_qualified_before_the_original_equality(
    monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with _actual_wire(monkeypatch) as case:
            cut = _cut(case)
            row = _published(case)
            store = case.source._hub_required()._store
            original = store.snapshot(BTC.symbol)
            assert row is not None
            assert original is not None
            original_record = original.record
            calls: list[bool] = []

            class Foreign:
                def __hash__(self) -> int:
                    calls.append(True)
                    return 123

                def __eq__(self, _other: object) -> bool:
                    calls.append(True)
                    raise AssertionError("Hub-only record equality executed")

            class ForeignSnapshot:
                @property
                def record(self) -> ContractRecord:
                    calls.append(True)
                    return original_record

            if damage == "record_property":
                offered: object = ForeignSnapshot()
            else:
                record = original.record.model_copy()
                assert record is not row.record
                offered = replace(original, record=record)
                storage = paper_funding._RECORD_STORAGE[0][2].__get__(record, ContractRecord)
                if damage == "foreign_scalar":
                    storage["symbol"] = Foreign()
                else:
                    assert damage == "foreign_key"
                    storage[Foreign()] = "not a native key"
            try:
                # Only the original Hub's raw DATA operand is replaced; the
                # genuine private Root, cut, record and permissions stay held.
                store._snapshots[BTC.symbol] = cast("SymbolSnapshot", offered)
                assert _published(case) is row
                calls.clear()
                with pytest.raises(
                    PaperFundingUnavailableError,
                    match=r"^PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED$",
                ):
                    case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
                assert calls == []
            finally:
                store._snapshots[BTC.symbol] = original
            case.owner.validate(cut, max_age_ns=MAX_AGE_NS)
            assert calls == []

    run_async(scenario())
