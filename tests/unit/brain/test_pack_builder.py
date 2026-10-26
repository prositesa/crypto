"""B8 actual pack construction: synthetic market seam data, no authenticated feed/READY claim."""

import asyncio
import os
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.brain.score_builders import T0, alternating_closes, candle, hours
from tests.unit.brain.test_runtime import owner
from tests.unit.domain.market_support import book_top, make_record, mark_tick
from tests.unit.marketdata.hubrig import make_hub
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuilder, PackPolicy, PackRefusedError
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_market import HubFacts
from trader.sys.service.server import BrainServer
from trader_domain.brain_pack import (
    PACK_TIMEFRAMES,
    EvidencePack,
    PackSession,
    SeriesStatus,
    pack_bytes,
)
from trader_domain.brain_targets import HOUR_MS, frozen_targets_of
from trader_domain.candles import Candle, Timeframe
from trader_domain.clock import ClockOffsetUnavailableError, ManualClock
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_models import SessionState, SessionType, SymbolSnapshot
from trader_domain.market_quality import DataState, SymbolVerdict

CUT = T0 + 200 * HOUR_MS
COUNTS = (24, 32, 48, 30, 30)


class Facts:
    def __init__(self) -> None:
        self.value = SymbolSnapshot(
            record=make_record(),
            top=book_top(event_ms=CUT - 1, tx_ms=CUT - 1),
            top_received_mono_ns=0,
            mark=mark_tick(event_ms=CUT - 1),
            mark_received_mono_ns=0,
        )
        self.quality = SymbolVerdict(
            symbol="BTCUSDT",
            family=ContractFamily.CRYPTO_PERPETUAL,
            session_group=SessionGroup.NONE,
            state=DataState.FRESH,
            own_state=DataState.FRESH,
            excluded=False,
            provisional=False,
            inputs=(),
            reasons=(),
            gate_open=True,
            ntc_codes=(),
            as_of_mono_ns=0,
        )
        self.rows: dict[Timeframe, tuple[Candle, ...]] = dict.fromkeys(PACK_TIMEFRAMES, ())
        self.rows[Timeframe.H1] = tuple(hours(alternating_closes(200), end_ms=CUT))

    def snapshot(self, _symbol: str) -> SymbolSnapshot | None:
        return self.value

    def verdict(self, _symbol: str) -> SymbolVerdict:
        return self.quality

    def closed_candles(
        self, _symbol: str, timeframe: Timeframe, count: int, _until_exch_ms: int
    ) -> tuple[Candle, ...]:
        return self.rows[timeframe][-count:] if count else ()


def built(facts: Facts, counts: tuple[int, ...] = COUNTS) -> EvidencePack:
    result = PackBuilder(facts, PackPolicy(counts)).build(CUT, ("BTCUSDT",))
    assert not result.skipped
    assert result.pack is not None
    return result.pack


def test_actual_closed_pack_contains_native_market_fields_and_existing_b3_targets() -> None:
    facts = Facts()
    result = built(facts)
    row = result.symbols[0]
    targets = frozen_targets_of(facts.rows[Timeframe.H1], CUT)
    assert targets is not None
    assert row.stats == targets.stats
    assert row.regime == targets.regime
    assert row.session is PackSession.CONTINUOUS
    assert row.mark.mark == Decimal("82786.24767391")
    assert row.funding.rate == Decimal("-0.00000500")
    assert result.account is None
    assert len(row.bars[2].rows) == 48
    assert row.bars[0].status is SeriesStatus.INSUFFICIENT_DATA
    assert b"balance" not in pack_bytes(result)


def test_forming_and_future_bar_values_cannot_change_the_original_cut_pack_bytes() -> None:
    facts = Facts()
    future = candle(CUT, ("100", "102", "99", "101"), timeframe=Timeframe.H1)
    facts.rows[Timeframe.H1] += (future,)
    first = built(facts)
    facts.rows[Timeframe.H1] = (
        *facts.rows[Timeframe.H1][:-1],
        replace(future, high=Decimal(99999)),
    )
    assert pack_bytes(built(facts)) == pack_bytes(first)
    facts.rows[Timeframe.H1] = (*facts.rows[Timeframe.H1][:-1], replace(future, closed=False))
    assert pack_bytes(built(facts)) == pack_bytes(first)
    assert first.symbols[0].bars[2].end_ms == CUT


def test_gap_is_insufficient_data_and_zero_requested_is_not_missing() -> None:
    facts = Facts()
    rows = facts.rows[Timeframe.H1]
    facts.rows[Timeframe.H1] = rows[:-3] + rows[-2:]
    result = built(facts, (0, 32, 48, 30, 30))
    assert result.symbols[0].bars[0].status is SeriesStatus.NOT_REQUESTED
    assert result.symbols[0].bars[2].status is SeriesStatus.INSUFFICIENT_DATA
    assert result.symbols[0].stats is None
    assert result.symbols[0].regime is None


@pytest.mark.parametrize(
    "change",
    [
        "unknown",
        "closed_gate",
        "excluded",
        "provisional",
        "unknown_funding",
        "future_top",
        "mutated_price",
        "foreign_candle",
    ],
)
def test_missing_or_forged_facts_are_skips_and_never_a_pack(change: str) -> None:
    facts = Facts()
    if change == "unknown":
        facts.quality = replace(facts.quality, state=DataState.UNKNOWN)
    elif change == "closed_gate":
        facts.quality = replace(facts.quality, gate_open=False)
    elif change == "excluded":
        facts.quality = replace(facts.quality, excluded=True)
    elif change == "provisional":
        facts.quality = replace(facts.quality, provisional=True)
    elif change == "unknown_funding":
        facts.value = replace(facts.value, mark=mark_tick(event_ms=CUT - 1, funding_rate=None))
    elif change == "future_top":
        facts.value = replace(facts.value, top=book_top(event_ms=CUT + 1, tx_ms=CUT - 1))
    elif change == "mutated_price":
        object.__setattr__(facts.value.mark, "mark", True)
    else:
        facts.rows[Timeframe.H1] = (replace(facts.rows[Timeframe.H1][0], symbol="ETHUSDT"),)
    result = PackBuilder(facts, PackPolicy(COUNTS)).build(CUT, ("BTCUSDT",))
    assert result.pack is None
    assert len(result.skipped) == 1
    assert result.skipped[0].symbol == "BTCUSDT"


@pytest.mark.parametrize(
    "state", [None, SessionType.UNKNOWN, SessionType.NO_TRADING, SessionType.REGULAR]
)
def test_tradfi_requires_current_matching_native_open_session(state: SessionType | None) -> None:
    facts = Facts()
    record = make_record(underlying_raw="COMMODITY", contract_type_raw="TRADIFI_PERPETUAL")
    assert record.family is ContractFamily.TRADIFI_PERPETUAL
    session = (
        None
        if state is None
        else SessionState(
            group=SessionGroup.COMMODITY, session_type=state, start_ms=CUT - 1000, end_ms=CUT + 1000
        )
    )
    facts.value = replace(
        facts.value,
        record=record,
        session=session,
        session_received_mono_ns=None if session is None else 0,
    )
    facts.quality = replace(
        facts.quality, family=ContractFamily.TRADIFI_PERPETUAL, session_group=SessionGroup.COMMODITY
    )
    result = PackBuilder(facts, PackPolicy(COUNTS)).build(CUT, ("BTCUSDT",))
    if state is SessionType.REGULAR:
        assert result.pack is not None
        assert result.pack.symbols[0].session is PackSession.REGULAR
    else:
        assert result.pack is None
        assert result.skipped[0].code == "SESSION_NOT_OPEN"


@pytest.mark.parametrize(
    "counts", [(True, 32, 48, 30, 30), (24, 32, 201, 30, 30), (24, 32, 48, 30)]
)
def test_policy_rejects_bool_out_of_range_and_missing_timeframe(counts: tuple[int, ...]) -> None:
    with pytest.raises(PackRefusedError, match="PACK_POLICY_REFUSED"):
        PackPolicy(counts)


def test_privileged_bridge_uses_actual_hub_and_unknown_feed_is_not_green(tmp_path: Path) -> None:
    rig = make_hub()
    hub = rig.hub
    facts = HubFacts(hub)
    assert facts.snapshot("BTCUSDT") is None
    assert not facts.verdict("BTCUSDT").gate_open
    assert facts.closed_candles("BTCUSDT", Timeframe.H1, 48, CUT) == ()
    clock = ManualClock(CUT * 1000000)

    class Log:
        def emit(self, event: str, **fields: str | int | None) -> None:
            pass

    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        runtime = owner(journal, clock)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid()),
            journal,
            Log(),
        )
        service.bind_market(hub, PackPolicy(COUNTS), rig.parts.clock_service.exchange_time)
        assert service.pack_builder is not None
        with pytest.raises(ClockOffsetUnavailableError):
            service.build_current_pack(("BTCUSDT",))
        result = service.pack_builder.build(CUT, ("BTCUSDT",))
        assert result.pack is None
        assert runtime.budget.view(runtime.settings.budgets[0].provider_id).hour == 0
        with pytest.raises(RuntimeError, match="ALREADY_BOUND"):
            service.bind_market(hub, PackPolicy(COUNTS), rig.parts.clock_service.exchange_time)

        async def stop(given: BrainService) -> None:
            await given.close()
            assert given.pack_builder is None

        asyncio.run(stop(service))
        with pytest.raises(RuntimeError, match="CLOSED"):
            service.bind_market(hub, PackPolicy(COUNTS), rig.parts.clock_service.exchange_time)


@pytest.mark.parametrize("reading", [True, -1, 2**63])
def test_current_pack_rejects_forged_exchange_time_before_a_pack_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reading: int
) -> None:
    rig = make_hub()
    facade = rig.parts.clock_service.exchange_time
    monkeypatch.setattr(type(facade), "corrected_utc_ns", lambda _self: reading)
    clock = ManualClock(CUT * 1000000)

    class Log:
        def emit(self, event: str, **fields: str | int | None) -> None:
            pass

    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        runtime = owner(journal, clock)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=0),
            journal,
            Log(),
        )
        service.bind_market(rig.hub, PackPolicy(COUNTS), facade)
        with pytest.raises(RuntimeError, match="EXCHANGE_CLOCK_READING_REFUSED"):
            service.build_current_pack(("BTCUSDT",))
        asyncio.run(service.close())
