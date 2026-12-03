"""V2 transports native page identity through the original bounded canonical frame."""

from typing import cast

import pytest
from pydantic import ValidationError

from tests.unit.marketdata.test_candles_read import KEY, MINUTE, bar, request
from trader_domain.admin_wire import (
    PortalRefusalCode,
    Row,
    decode_portal_request,
    encode_portal_request,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError
from trader_domain.portal_market_wire import (
    MarketCandlesRefusedV2,
    MarketCandlesReplyV2,
    MarketCandlesRequestV2,
    decode_market_reply,
    decode_market_request,
    encode_market_reply,
    encode_market_request,
    validate_market_response,
)
from trader_domain.portal_rows import candle_row
from trader_domain.venues import InstrumentKey


def market_request(key: InstrumentKey = KEY) -> MarketCandlesRequestV2:
    return MarketCandlesRequestV2(
        v=2,
        request_id="native-chart-1",
        verb="market.candles",
        instrument=key,
        tf=Timeframe.M1,
        before_ms=3 * MINUTE,
        limit=2,
    )


def frame(payload: bytes) -> bytes:
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def reply() -> MarketCandlesReplyV2:
    candle = Candle.from_bar(
        symbol=KEY.symbol,
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        bar=bar(MINUTE),
        closed=True,
    )
    return MarketCandlesReplyV2(
        v=2,
        request_id="native-chart-1",
        verb="market.candles",
        instrument=KEY,
        tf=Timeframe.M1,
        before_ms=3 * MINUTE,
        limit=2,
        as_of_utc_ns=900_000_000,
        rows=cast("tuple[Row, ...]", (candle_row(candle),)),
    )


@pytest.mark.parametrize(
    "key",
    [
        KEY,
        InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
        InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP"),
        InstrumentKey(ContractVenue.KRAKEN_PF, "PF_XBTUSD"),
        InstrumentKey(ContractVenue.USD_M, "币安人生USDT"),
    ],
)
def test_native_instrument_survives_the_canonical_round_trip(key: InstrumentKey) -> None:
    query = market_request(key)
    encoded = encode_market_request(query)
    assert decode_market_request(encoded) == query
    assert decode_market_request(encoded).instrument is not key
    assert b'"instrument":' + canonical_bytes(key.text) in encoded
    with pytest.raises(WireError):
        decode_portal_request(encoded)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v", True),
        ("v", 1),
        ("instrument", "BTCUSDT"),
        ("instrument", "USD_M:btcusdt"),
        ("instrument", "OKX_SWAP:BTC-USDT-SWAP "),
        ("instrument", "COIN_M:BTCUSD_PERP"),
        ("instrument", {"segment": "USD_M", "symbol": "BTCUSDT"}),
        ("instrument", "UNKNOWN:BTCUSDT"),
        ("tf", "2m"),
        ("before_ms", True),
        ("before_ms", -1),
        ("before_ms", 2**63),
        ("limit", 0),
        ("limit", 1001),
        ("limit", "2"),
        ("request_id", "bad request"),
        ("request_id", "x" * 65),
        ("verb", "orders.manual.submit"),
        ("verb", "market.watch"),
        ("uid", 1002),
        ("deadline_ns", 900_000_000),
        ("reference_symbol", "BTCUSDT"),
    ],
)
def test_closed_request_refuses_coercion_authority_and_unbound_context(
    field: str, value: object
) -> None:
    payload = market_request().model_dump(mode="python")
    payload[field] = value
    with pytest.raises(WireError):
        decode_market_request(frame(canonical_bytes(payload)))


@pytest.mark.parametrize(
    "payload",
    [
        b'{"v":2,"v":2}',
        b'{ "v":2}',
        b'{"before_ms":1.0}',
        b'{"before_ms":1e2}',
        b'{"v":NaN}',
    ],
)
def test_common_json_rules_reject_duplicate_float_and_noncanonical_text(payload: bytes) -> None:
    with pytest.raises(WireError):
        decode_market_request(frame(payload))


def test_original_frame_bound_and_exact_length_remain_in_force() -> None:
    encoded = encode_market_request(market_request())
    for invalid in (
        encoded[:-1],
        encoded + b"x",
        b"\0\0\0\0",
        (MAX_FRAME_BYTES + 1).to_bytes(FRAME_HEADER_BYTES, "big"),
    ):
        with pytest.raises(WireError):
            decode_market_request(invalid)
    with pytest.raises(WireError):
        decode_market_request(encode_portal_request(request()))
    assert decode_portal_request(encode_portal_request(request())) == request()


def test_reply_and_fixed_refusal_retain_the_version_and_page_identity() -> None:
    answer = reply()
    validate_market_response(market_request(), answer)
    assert decode_market_reply(encode_market_reply(answer)) == answer
    refused = MarketCandlesRefusedV2(
        v=2, request_id=answer.request_id, verb="refused", code=PortalRefusalCode.UNAVAILABLE
    )
    assert decode_market_reply(encode_market_reply(refused)) == refused
    validate_market_response(market_request(), refused)


def test_response_for_another_venue_or_request_is_not_the_requested_page() -> None:
    answer = reply()
    other_venue = market_request(InstrumentKey(ContractVenue.BYBIT_LINEAR, KEY.symbol))
    with pytest.raises(WireError, match="native page context differs"):
        validate_market_response(other_venue, answer)
    unrelated = MarketCandlesRefusedV2(
        v=2, request_id="another-call", verb="refused", code=PortalRefusalCode.UNAVAILABLE
    )
    with pytest.raises(WireError, match="request identity differs"):
        validate_market_response(market_request(), unrelated)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("symbol", "ETHUSDT"),
        ("timeframe", "5m"),
        ("candle_kind", "MARK"),
        ("closed", 0),
        ("open_time_ms", 0),
        ("close_time_ms", 0),
    ],
)
def test_reply_rows_cannot_change_native_symbol_timeframe_or_closed_page(
    field: str, value: str | int
) -> None:
    answer = reply()
    changed = tuple((name, value if name == field else held) for name, held in answer.rows[0])
    with pytest.raises(ValidationError):
        MarketCandlesReplyV2(
            v=2,
            request_id=answer.request_id,
            verb="market.candles",
            instrument=answer.instrument,
            tf=answer.tf,
            before_ms=answer.before_ms,
            limit=answer.limit,
            as_of_utc_ns=answer.as_of_utc_ns,
            rows=(changed,),
        )


def test_reply_rows_are_bounded_by_the_requested_page_and_opening_cursor() -> None:
    answer = reply()
    payload = answer.model_dump(mode="python")
    payload["before_ms"] = MINUTE
    with pytest.raises(WireError):
        decode_market_reply(frame(canonical_bytes(payload)))
    payload = answer.model_dump(mode="python")
    payload["rows"] = answer.rows * 3
    with pytest.raises(WireError):
        decode_market_reply(frame(canonical_bytes(payload)))
