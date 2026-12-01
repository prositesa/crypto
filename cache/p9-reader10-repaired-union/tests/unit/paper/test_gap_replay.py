"""P5 E15 actual GET/clock/shared-budget history inputs; no invented replay fills."""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.binance_market.rest_support import scripted_market
from tests.unit.binance_read.scripted import response
from trader.adapters.paper.gap_replay import PaperGapHistoryLoader
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_gap import PaperGapHistoryUnavailableError, PaperGapRange
from trader_domain.venues import InstrumentKey


def contract_row(open_ms: int) -> list[object]:
    return [open_ms, "100", "102", "98", "101", "3", open_ms + 59_999, "301", 3, "1", "100", "0"]


def mark_row(open_ms: int) -> list[object]:
    return [open_ms, "99", "101", "97", "100", None, open_ms + 59_999, None, None, None, None, None]


@pytest.mark.parametrize(
    ("segment", "symbol", "prefix"),
    [
        (ContractVenue.USD_M, "BTCUSDT", "/fapi/v1"),
        (ContractVenue.COIN_M, "BTCUSD_PERP", "/dapi/v1"),
    ],
)
def test_gap_history_uses_both_original_unsigned_reads_and_real_shared_budget(
    segment: ContractVenue, symbol: str, prefix: str
) -> None:
    rig = scripted_market(now_ms=181_000)
    rig.scripted.on(prefix + "/klines", response([contract_row(t) for t in (0, 60_000, 120_000)]))
    rig.scripted.on(
        prefix + "/markPriceKlines", response([mark_row(t) for t in (0, 60_000, 120_000)])
    )
    window = PaperGapRange(InstrumentKey(segment, symbol), 0, 180_000)
    history = asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    assert history.window == window
    assert len(history.bars) == 3
    assert [bar.contract.open_time_ms for bar in history.bars] == [0, 60_000, 120_000]
    assert all(bar.contract.volume == Decimal(3) for bar in history.bars)
    assert all(bar.contract.close == Decimal(101) for bar in history.bars)
    assert all(bar.mark.close == Decimal(100) for bar in history.bars)
    assert all(not hasattr(bar.mark, "volume") for bar in history.bars)
    assert len(rig.scripted.requests) == 2
    assert all(req.method.value == "GET" and req.headers == () for req in rig.scripted.requests)
    assert rig.used() == 4
    assert (
        rig.queries()
        == [{"symbol": symbol, "interval": "1m", "limit": "499", "endTime": "179999"}] * 2
    )


def test_gap_history_pages_backwards_without_skipping_the_boundary_minute() -> None:
    rig = scripted_market(now_ms=30_001_000)
    contract_pages = iter(
        [response([contract_row(t * 60_000) for t in range(1, 500)]), response([contract_row(0)])]
    )
    mark_pages = iter(
        [response([mark_row(t * 60_000) for t in range(1, 500)]), response([mark_row(0)])]
    )
    rig.scripted.on("/fapi/v1/klines", lambda _req: next(contract_pages))
    rig.scripted.on("/fapi/v1/markPriceKlines", lambda _req: next(mark_pages))
    window = PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 0, 30_000_000)
    history = asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    assert len(history.bars) == 500
    assert history.bars[0].contract.open_time_ms == 0
    assert history.bars[-1].mark.close_time_ms == 29_999_999
    assert [q["endTime"] for q in rig.queries()] == ["29999999", "59999"] * 2
    assert rig.used() == 8


def test_empty_gap_window_needs_no_transport_or_budget() -> None:
    rig = scripted_market()
    window = PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 60_000, 60_000)
    assert asyncio.run(PaperGapHistoryLoader(rig.client).read(window)).bars == ()
    assert rig.scripted.requests == []
    assert rig.used() == 0


@pytest.mark.parametrize("bad", [True, -1, 1, "60000"])
def test_non_native_negative_or_partial_minute_range_is_refused(bad: object) -> None:
    with pytest.raises(ValueError, match="gap"):
        PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), cast("int", bad), 120_000)


def test_missing_contract_minute_never_becomes_a_shortened_success_or_mark_retry() -> None:
    rig = scripted_market(now_ms=181_000)
    rig.scripted.on("/fapi/v1/klines", response([contract_row(0), contract_row(120_000)]))
    window = PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 0, 180_000)
    with pytest.raises(PaperGapHistoryUnavailableError, match="contract gap history"):
        asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    assert len(rig.scripted.requests) == 1
    assert rig.used() == 2


def test_missing_mark_history_does_not_use_contract_prices_or_invent_mark_volume() -> None:
    rig = scripted_market(now_ms=61_000)
    rig.scripted.on("/fapi/v1/klines", response([contract_row(0)]))
    rig.scripted.on("/fapi/v1/markPriceKlines", response([]))
    window = PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 0, 60_000)
    with pytest.raises(PaperGapHistoryUnavailableError, match="complete mark"):
        asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    assert len(rig.scripted.requests) == 2
    assert rig.used() == 4


def test_forming_mark_bar_at_owned_uncertainty_cut_remains_unavailable() -> None:
    rig = scripted_market(now_ms=60_000)
    rig.scripted.on("/fapi/v1/klines", response([contract_row(0)]))
    rig.scripted.on("/fapi/v1/markPriceKlines", response([mark_row(0)]))
    window = PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 0, 60_000)
    with pytest.raises(PaperGapHistoryUnavailableError, match="complete contract"):
        asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    assert len(rig.scripted.requests) == 1


def test_final_aligned_history_rejects_regression_and_a_detached_changed_bar() -> None:
    rig = scripted_market(now_ms=121_000)
    rig.scripted.on("/fapi/v1/klines", response([contract_row(0), contract_row(60_000)]))
    rig.scripted.on("/fapi/v1/markPriceKlines", response([mark_row(0), mark_row(60_000)]))
    window = PaperGapRange(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), 0, 120_000)
    history = asyncio.run(PaperGapHistoryLoader(rig.client).read(window))
    with pytest.raises(PaperGapHistoryUnavailableError, match="duplicate, hole or regression"):
        replace(history, bars=tuple(reversed(history.bars)))
    with pytest.raises(PaperGapHistoryUnavailableError, match="identities differ"):
        replace(history.bars[0], mark=history.bars[1].mark)
