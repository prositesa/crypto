"""MV8 real fixture goldens, dimensional controls and closed public-seam refusals."""

import asyncio
from collections import Counter
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.adapters.okx.support import READ_UTC_NS, capture, payload, response, rig
from trader.adapters.base.transport.constants import MAX_DEADLINE_MS
from trader.adapters.okx import endpoints as ep
from trader.adapters.okx import market_client as implementation
from trader.adapters.okx.budget import BudgetRefusal, RequestBudget
from trader.adapters.okx.outcomes import classify_okx_read
from trader.adapters.okx.parse_instruments import (
    ExclusionReason,
    admission,
    parse_instrument,
    parse_instruments,
)
from trader.adapters.okx.parse_market import (
    parse_candles,
    parse_funding,
    parse_funding_history,
    parse_marks,
    parse_open_interest,
    parse_orderbook,
    parse_position_tiers,
    parse_price_limit,
    parse_server_time,
    parse_system_status,
    parse_tickers,
    parse_trades,
)
from trader.adapters.okx.parsing import (
    JsonError,
    ParseFailure,
    decimal_value,
    decode_json,
    integer_value,
)
from trader.adapters.okx.settings import OkxReadSettings
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractFamily, QuantityUnit
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.outcomes import ExchangeReadError, OutcomeClass
from trader_domain.risk_inputs import BracketBasis, BracketSource
from trader_domain.stream_seam import StreamRoute


def test_full_rules_projection_admits_exactly_485_and_preserves_unknown_families() -> None:
    raw = capture("instruments_swap_all_rules.json")
    rows = [dict(zip(raw["columns"], values, strict=True)) for values in raw["rows"]]
    admitted = [row for row in rows if admission(row) is None]
    assert len(rows) == 505
    assert len(admitted) == 485
    assert Counter(row["instCategory"] for row in admitted) == {"1": 286, "3": 190, "4": 9}
    assert Counter(admission(row) for row in rows) == {
        None: 485,
        ExclusionReason.NOT_USDT: 16,
        ExclusionReason.NOT_NORMAL: 4,
    }


def test_selected_listing_uses_native_contract_and_risk_models_without_dropping_pending_facts() -> (
    None
):
    listing = parse_instruments(
        payload("instruments_swap_all_selected.json"), as_of_utc_ns=READ_UTC_NS
    )
    assert listing.rejected == 0, listing.samples
    assert listing.instruments
    assert any(item.pending_changes for item in listing.instruments)
    assert {item.record.family for item in listing.instruments} == {
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.UNKNOWN,
    }
    assert len(listing.listing.records) == len(listing.instruments)
    assert len(listing.risk_listing.specs) == len(listing.instruments)
    assert all(
        item.risk.quantity_unit is QuantityUnit.CONTRACT_LINEAR for item in listing.instruments
    )
    assert all(type(item.inst_id_code) is int for item in listing.instruments)


def test_contract_value_is_exact_product_with_host_decimal_precision_irrelevant() -> None:
    row = payload("instruments_swap_btc.json")["data"][0]
    row["ctVal"], row["ctMult"] = "0.1234567890123456789", "1.9876543210987654321"
    with localcontext() as context:
        context.prec = 5
        instrument = parse_instrument(row, as_of_utc_ns=READ_UTC_NS)
    assert instrument.record.contract_value is not None
    assert Fraction(instrument.record.contract_value) == Fraction(row["ctVal"]) * Fraction(
        row["ctMult"]
    )
    assert instrument.record.contract_value == instrument.risk.contract_value
    assert instrument.risk.step == Decimal("0.01")
    assert instrument.risk.market_max_qty == Decimal(35000)
    assert instrument.max_limit_amount == Decimal(20000000)
    assert instrument.coin_listing().coin_text == "BTC"


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("instType", "FUTURES", ExclusionReason.NOT_SWAP),
        ("settleCcy", "USDC", ExclusionReason.NOT_USDT),
        ("ctType", "inverse", ExclusionReason.NOT_LINEAR),
        ("state", "preopen", ExclusionReason.NOT_LIVE),
        ("ruleType", "pre_market", ExclusionReason.NOT_NORMAL),
        ("instId", "币安人生-USDT-SWAP", ExclusionReason.NON_ASCII_SYMBOL),
    ],
)
def test_admission_never_widens_to_future_fv_segments(
    key: str, value: str, reason: ExclusionReason
) -> None:
    row = payload("instruments_swap_btc.json")["data"][0]
    row[key] = value
    assert admission(row) is reason


def test_listing_reports_unreadable_admitted_rows_and_rejects_duplicates() -> None:
    body = payload("instruments_swap_btc.json")
    body["data"][0]["ctMult"] = ""
    listing = parse_instruments(body, as_of_utc_ns=READ_UTC_NS)
    assert listing.rejected == 1
    assert listing.skipped_symbols == ("BTC-USDT-SWAP",)
    body["data"] *= 2
    with pytest.raises(ParseFailure, match="duplicate_symbol"):
        parse_instruments(body, as_of_utc_ns=READ_UTC_NS)


def test_saved_market_goldens_keep_distinct_units_and_time_sources() -> None:
    assert parse_server_time(payload("time.json")) == int(payload("time.json")["data"][0]["ts"])
    ticker = parse_tickers(payload("ticker_btc.json")).value[0]
    raw = payload("ticker_btc.json")["data"][0]
    assert ticker.volume_usd is not None
    assert Fraction(ticker.volume_usd) == Fraction(raw["volCcy24h"]) * Fraction(raw["last"])
    assert ticker.volume_contracts == Decimal(raw["vol24h"])
    interest = parse_open_interest(payload("open_interest_btc.json")).value[0]
    assert interest.contracts == Decimal(payload("open_interest_btc.json")["data"][0]["oi"])
    assert interest.coin != interest.contracts
    assert parse_marks(payload("mark_price_btc.json")).rejected == 0
    limits = parse_price_limit(payload("price_limit_btc.json"), symbol="BTC-USDT-SWAP")
    assert limits.enabled
    assert limits.buy_limit is not None
    assert limits.sell_limit is not None
    assert limits.buy_limit > limits.sell_limit
    assert parse_system_status(payload("system_status.json")).value == ()


def test_funding_any_retains_variable_intervals_and_counts_non_swap_refusals() -> None:
    result = parse_funding(payload("funding_rate_any_selected.json"))
    assert result.rejected > 0
    assert {row.interval_ms for row in result.value} >= {2 * 3600_000, 4 * 3600_000, 8 * 3600_000}
    history = parse_funding_history(
        payload("funding_rate_history_h100_l10.json"), symbol="H100-USDT-SWAP"
    )
    assert {after.time_ms - before.time_ms for before, after in pairwise(history)} == {
        2 * 3600_000,
        4 * 3600_000,
    }


def test_book_contract_sizes_candles_confirmation_and_trade_order_are_not_lost() -> None:
    book = parse_orderbook(payload("books_btc_sz50.json"), requested_limit=50)
    raw = payload("books_btc_sz50.json")["data"][0]
    assert book.bids[0][1] == Decimal(raw["bids"][0][1])
    assert book.last_update_id == int(raw["seqId"])
    bars = parse_candles(
        payload("candles_btc_1m_l10.json"), timeframe=Timeframe.M1, requested_limit=10
    )
    assert bars[0].start_ms < bars[-1].start_ms
    assert bars[0].confirmed
    assert not bars[-1].confirmed
    assert bars[-1].volume_contracts == Decimal(payload("candles_btc_1m_l10.json")["data"][0][5])
    trades = parse_trades(payload("trades_btc_l20.json"), symbol="BTC-USDT-SWAP")
    assert trades[0].ts_ms <= trades[-1].ts_ms
    with pytest.raises(ParseFailure, match="wrong_symbol"):
        parse_trades(payload("trades_btc_l20.json"), symbol="ETH-USDT-SWAP")


def test_position_tiers_are_public_contract_quantities_with_fractional_leverage_floored() -> None:
    body = payload("position_tiers_btc_isolated.json")
    result = parse_position_tiers(
        body,
        symbol="BTC-USDT-SWAP",
        inst_family="BTC-USDT",
        quantity_step=Decimal("0.01"),
        as_of_utc_ns=READ_UTC_NS,
    )
    table = result.table
    assert table.source is BracketSource.VENUE_PUBLIC_READ
    assert table.basis is BracketBasis.QUANTITY
    assert len(table.tiers) == 99
    assert table.tiers[0].cap == Decimal(1000)
    assert table.tiers[-1].max_leverage == 2
    assert len(result.raw_tiers) == 99
    assert result.raw_tiers[1].minimum == Decimal("1000.01")
    body["data"][1]["minSz"] = "999"
    with pytest.raises(ParseFailure):
        parse_position_tiers(
            body,
            symbol="BTC-USDT-SWAP",
            inst_family="BTC-USDT",
            quantity_step=Decimal("0.01"),
            as_of_utc_ns=READ_UTC_NS,
        )


@pytest.mark.parametrize(
    "value", [True, 1.2, 12, "1e2", "NaN", "Infinity", " 1", "\u0661", "-1", None]
)
def test_financial_decimal_never_guesses_a_wire_value(value: object) -> None:
    with pytest.raises(ParseFailure):
        decimal_value(value, "field")


@pytest.mark.parametrize("value", [True, 1.0, "1.0", "-1", " 1", "\u0661", None, 2**63])
def test_identifiers_and_times_refuse_noninteger_or_overflow(value: object) -> None:
    with pytest.raises(ParseFailure):
        integer_value(value, "field")


@pytest.mark.parametrize("wire", [b'{"value":NaN}', b'{"value":Infinity}', b"\xff", b"{"])
def test_bad_json_has_no_vendor_value_in_error(wire: bytes) -> None:
    with pytest.raises(JsonError, match="unreadable JSON"):
        decode_json(wire)


def test_settings_pin_443_public_business_and_finite_native_deadlines() -> None:
    settings = OkxReadSettings()
    assert settings.rest_origin == "https://openapi.okx.com"
    assert settings.stream_target().route is StreamRoute.OKX_PUBLIC
    assert settings.stream_target(business=True).route is StreamRoute.OKX_BUSINESS
    assert settings.stream_origin.endswith(":443")
    assert (
        settings.stream_target().origin == "wss://ws.okx.com"
    )  # native default-port normalization
    for overrides in (
        {"stream_origin": "wss://ws.okx.com:8443"},
        {"total_ms": MAX_DEADLINE_MS + 1},
        {"connect_ms": True},
    ):
        with pytest.raises(ValidationError):
            OkxReadSettings(**overrides)


def test_every_endpoint_pool_has_own_documented_capacity_and_rolling_boundary() -> None:
    clock = ManualClock(start_utc_ns=READ_UTC_NS, start_monotonic_ns=0)
    budget = RequestBudget(clock)
    for endpoint in ep.READ_ENDPOINTS.values():
        for _ in range(endpoint.requests_per_window):
            budget.admit(endpoint)
        with pytest.raises(BudgetRefusal, match="pool_full"):
            budget.admit(endpoint)
    clock.advance_ns(2 * NS_PER_S)
    budget.admit(ep.TICKERS)
    with pytest.raises(BudgetRefusal) as failure:
        budget.admit(ep.SYSTEM_STATUS)
    assert failure.value.retry_after_ns == 3 * NS_PER_S
    clock.advance_ns(3 * NS_PER_S)
    budget.admit(ep.SYSTEM_STATUS)


def test_ws_connect_budget_shares_public_business_attempts_and_uses_rolling_seconds() -> None:
    test = rig()
    for _ in range(3):
        test.budget.admit_connect()
    with pytest.raises(BudgetRefusal, match="connect_pool_full"):
        test.budget.admit_connect()
    test.clock.advance_ns(NS_PER_S)
    test.budget.admit_connect()


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (200, 0, OutcomeClass.ACCEPTED),
        (200, 50011, OutcomeClass.RATE_LIMITED),
        (200, 51001, OutcomeClass.REJECTED),
        (400, 51000, OutcomeClass.REJECTED),
        (200, 50102, OutcomeClass.AUTH_OR_CLOCK),
        (200, 999999, OutcomeClass.INDETERMINATE),
        (404, 0, OutcomeClass.INDETERMINATE),
        (429, 0, OutcomeClass.RATE_LIMITED),
        (503, 0, OutcomeClass.RETRYABLE_FAILURE),
    ],
)
def test_outcomes_never_use_unknown_codes_or_non200_as_success(
    status: int, code: int, expected: OutcomeClass
) -> None:
    assert classify_okx_read(http_status=status, code=code).outcome_class is expected


def test_pipeline_refuses_forged_rows_and_query_smuggling_before_spending() -> None:
    test = rig()

    async def probe() -> None:
        for endpoint, params in (
            (replace(ep.SERVER_TIME), ()),
            (ep.INSTRUMENTS, (("instType", "SWAP"), ("unknown", "x"))),
            (ep.INSTRUMENTS, (("instType", "SWAP"), ("instType", "SWAP"))),
            (ep.INSTRUMENTS, ()),
        ):
            with pytest.raises(ExchangeReadError):
                await test.read.get(endpoint, params)

    asyncio.run(probe())
    assert test.transport.requests == []


@pytest.mark.parametrize(
    ("status", "body"), [(429, b"{broken"), (200, {"code": "50011", "data": []})]
)
def test_rate_response_holds_another_client_endpoint_and_never_shortens_wait(
    status: int, body: object
) -> None:
    test = rig()
    test.transport.answer = response(body, status=status, headers=(("retry-after", "9"),))

    async def probe() -> None:
        with pytest.raises(MarketRestError) as first:
            await test.client.fetch_server_time()
        assert first.value.fault is MarketRestFault.THROTTLED
        assert first.value.retry_after_ns == 9 * NS_PER_S
        test.budget.record_throttle(1)
        with pytest.raises(BudgetRefusal) as later:
            test.budget.admit(ep.TICKERS)
        assert later.value.retry_after_ns == 9 * NS_PER_S

    asyncio.run(probe())
    assert len(test.transport.requests) == 1


def test_market_port_uses_worktree_code_and_native_unsigned_get() -> None:
    expected = Path(__file__).resolve().parents[4] / "src/trader/adapters/okx/market_client.py"
    assert Path(implementation.__file__).resolve() == expected
    test = rig()
    test.transport.answer = response(payload("time.json"))
    assert asyncio.run(test.client.fetch_server_time()) == parse_server_time(payload("time.json"))
    request = test.transport.requests[0]
    assert request.path == ep.SERVER_TIME.path
    assert request.headers == ()
    assert request.query == ()
