"""Actual keyless GET/budget/clock/error pipeline for P5 E15 mark history."""

import asyncio
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.binance_market.rest_support import scripted_market
from tests.unit.binance_read.scripted import response
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import ExchangeNow
from trader.adapters.binance.market_endpoints import mark_price_klines_endpoint
from trader.adapters.binance.parse_mark_price_klines import parse_mark_price_klines
from trader.adapters.binance.parsing import ParseFailure
from trader_domain.clock import ClockOffsetUnavailableError
from trader_domain.contract_family import ContractVenue
from trader_domain.mark_price_klines import MarkPriceKlinePage
from trader_domain.market_ports import MarketRestError, MarketRestFault


def row(open_ms: int = 0) -> list[object]:
    # All six IGNORE fields deliberately carry non-volume data.
    return [
        open_ms,
        "100",
        "101",
        "99",
        "100",
        {"opaque": True},
        open_ms + 59999,
        None,
        "ignored",
        [],
        False,
        {"new": "field"},
    ]


@pytest.mark.parametrize(
    ("venue", "host", "prefix"),
    [
        (ContractVenue.USD_M, HostKind.FUTURES, "/fapi/v1"),
        (ContractVenue.COIN_M, HostKind.COIN_M, "/dapi/v1"),
    ],
)
@pytest.mark.parametrize(
    ("limit", "weight"),
    [(1, 1), (99, 1), (100, 2), (499, 2), (500, 5), (1000, 5), (1001, 10), (1500, 10)],
)
def test_exact_unsigned_mark_endpoint_and_original_shared_weight_tiers(
    venue: ContractVenue, host: HostKind, prefix: str, limit: int, weight: int
) -> None:
    rig = scripted_market(now_ms=60000)
    path = prefix + "/markPriceKlines"
    rig.scripted.on(path, response([]))
    value = asyncio.run(rig.client.fetch_mark_price_klines(venue, "BTCUSDT", "1m", limit, 59999))
    assert type(value) is MarkPriceKlinePage
    assert value.venue is venue
    assert value.end_ms == 59999
    (req,) = rig.scripted.requests
    assert req.path == path
    assert req.method.value == "GET"
    assert req.headers == ()
    assert rig.queries() == [
        {"symbol": "BTCUSDT", "interval": "1m", "limit": str(limit), "endTime": "59999"}
    ]
    endpoint = mark_price_klines_endpoint(venue, limit)
    assert endpoint.host is host
    assert endpoint.signed is False
    assert endpoint.weight(symbol_given=True) == weight
    assert rig.used() == weight


@pytest.mark.parametrize(("uncertainty", "closed"), [(1, 1), (2, 0)])
def test_price_only_closed_cut_uses_original_pre_request_owned_clock(
    uncertainty: int, closed: int
) -> None:
    reads: list[int] = []

    def clock() -> ExchangeNow:
        reads.append(1)
        return ExchangeNow(now_ms=60000, uncertainty_ms=uncertainty)

    rig = scripted_market(exchange_now=clock, uplink_ms=10, downlink_ms=10)
    rig.scripted.on("/fapi/v1/markPriceKlines", response([row(), row(60000)]))
    value = asyncio.run(
        rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
    )
    assert reads == [1]
    assert len(value.bars) == closed
    assert value.forming_dropped
    assert value.exchange_now_ms == 60000
    assert value.uncertainty_ms == uncertainty
    assert value.fetched_utc_ns == rig.clock.now_utc_ns()
    if closed:
        assert value.bars[0].close == Decimal(100)
        assert not hasattr(value.bars[0], "volume")
    assert "endTime" not in rig.queries()[0]


@pytest.mark.parametrize("bad", [True, 0, 1501, "499"])
def test_invalid_limit_refuses_before_transport_and_budget(bad: object) -> None:
    rig = scripted_market()
    with pytest.raises(MarketRestError):
        asyncio.run(
            rig.client.fetch_mark_price_klines(
                ContractVenue.USD_M, "BTCUSDT", "1m", cast("int", bad), None
            )
        )
    assert rig.scripted.requests == []
    assert rig.used() == 0


def test_unusable_original_exchange_clock_never_falls_back_to_host_time() -> None:
    def unavailable() -> ExchangeNow:
        raise ClockOffsetUnavailableError("no usable clock offset: NO_SAMPLE")

    rig = scripted_market(exchange_now=unavailable)
    with pytest.raises(MarketRestError):
        asyncio.run(
            rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
        )
    assert rig.scripted.requests == []
    assert rig.used() == 0


def test_malformed_price_fails_whole_page_in_original_error_mapping() -> None:
    rig = scripted_market(now_ms=120000)
    bad = row(60000)
    bad[2] = "NaN"
    rig.scripted.on("/fapi/v1/markPriceKlines", response([row(), bad]))
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(
            rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
        )
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert rig.client.diagnostics().unreadable_answers == 1


def test_dapi_mark_throttle_is_shared_with_fapi_without_retry() -> None:
    rig = scripted_market()
    rig.scripted.on(
        "/dapi/v1/markPriceKlines", response({}, status=429, headers=[("Retry-After", "7")])
    )
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(
            rig.client.fetch_mark_price_klines(ContractVenue.COIN_M, "BTCUSD_PERP", "1m", 499, None)
        )
    assert caught.value.fault is MarketRestFault.THROTTLED
    with pytest.raises(MarketRestError):
        asyncio.run(
            rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
        )
    assert len(rig.scripted.requests) == 1
    assert rig.used() == 2


@pytest.mark.parametrize("payload", [[row(), row()], [row(60000), row()], [row()[:-1]], [row(1)]])
def test_duplicate_reversed_short_or_unaligned_rows_are_never_silent_gaps(payload: object) -> None:
    with pytest.raises(ParseFailure):
        parse_mark_price_klines(payload, interval="1m")


def test_public_mark_price_keeps_full_global_coefficient_and_smallest_adjusted_exponent() -> None:
    text = "0." + "0" * 29 + "1" * 40
    assert len(text) == 71
    number = Decimal(text)
    assert len(number.as_tuple().digits) == 40
    assert number.adjusted() == -30
    body = row()
    body[1:5] = [text] * 4
    rig = scripted_market(now_ms=61000)
    rig.scripted.on("/fapi/v1/markPriceKlines", response([body]))
    value = asyncio.run(
        rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, None)
    )
    assert value.bars[0].open == number
    assert value.bars[0].high == number
    assert value.bars[0].low == number
    assert value.bars[0].close == number


@pytest.mark.parametrize("now_ms", [60000, 121000])
def test_public_mark_history_cannot_escape_requested_end_time(now_ms: int) -> None:
    # Both a forming suffix and a fully closed row are outside endTime59999.
    rig = scripted_market(now_ms=now_ms)
    rig.scripted.on("/fapi/v1/markPriceKlines", response([row(60000)]))
    with pytest.raises(MarketRestError) as caught:
        asyncio.run(
            rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, 59999)
        )
    assert caught.value.fault is MarketRestFault.UNREADABLE
    assert rig.client.diagnostics().unreadable_answers == 1
    # endTime binds the open, not the close: a straddling closed bar remains valid.
    value = asyncio.run(
        rig.client.fetch_mark_price_klines(ContractVenue.USD_M, "BTCUSDT", "1m", 499, 60000)
    )
    assert len(value.bars) == (1 if now_ms == 121000 else 0)
    assert value.end_ms == 60000
    assert rig.client.diagnostics().unreadable_answers == 1
