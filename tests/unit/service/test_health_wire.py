"""L8 read-only wire boundaries; no socket or service composition is required."""

from typing import cast

import pytest
from pydantic import ValidationError

from tests.unit.domain.market_support import make_record
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    READ_ONLY_VERBS,
    CoreHealth,
    CoreRequest,
    HealthReply,
    HealthRequest,
    MarketHealth,
    MarketRow,
    MarketUpdate,
    SnapshotReply,
    SnapshotRequest,
    Subscribed,
    SubscribeRequest,
    WireError,
    decode_reply,
    decode_request,
    encode_reply,
    encode_request,
    frame_length,
    health_http_request,
    health_http_state,
    market_channel_ack,
    market_channel_request,
    market_channel_update,
)
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import aggregate_global, excluded_verdict


def health() -> CoreHealth:
    return CoreHealth(
        ts_utc_ns=10,
        ts_mono_ns=20,
        service_state="RUNNING",
        store_state="UNVERIFIED",
        vault_state="KEY_MISSING",
        preflight_state="WARN",
        non_flat=None,
        last_protect_verified_ns=None,
    )


def raw_frame(payload: bytes) -> bytes:
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def test_the_public_verb_list_is_exact_and_contains_no_write_path() -> None:
    assert READ_ONLY_VERBS == (
        "health",
        "market.snapshot",
        "market.subscribe",
        "trade.universe",
        "trade.detail",
    )


@pytest.mark.parametrize(
    "message",
    [
        HealthRequest(v=1, request_id="req-1", verb="health"),
        SnapshotRequest(v=1, request_id="req-2", verb="market.snapshot", symbols=("BTCUSDT",)),
        SubscribeRequest(
            v=1, request_id="req-3", verb="market.subscribe", symbols=("BTCUSDT", "ETHUSDT")
        ),
    ],
)
def test_request_round_trip_retains_the_exact_native_type(message: CoreRequest) -> None:
    encoded = encode_request(message)
    decoded = decode_request(encoded)
    assert type(decoded) is type(message)
    assert decoded == message
    assert encode_request(decoded) == encoded


@pytest.mark.parametrize("version", [True, 1.0, "1", 0, 2])
def test_version_is_an_integer_one_with_no_bool_or_coercion(version: object) -> None:
    with pytest.raises(ValidationError):
        HealthRequest.model_validate({"v": version, "request_id": "a", "verb": "health"})


@pytest.mark.parametrize(
    "payload",
    [
        b'{"request_id":"a","v":1,"verb":"trade"}',
        b'{"private":false,"request_id":"a","v":1,"verb":"health"}',
        b'{"request_id":"a","request_id":"b","v":1,"verb":"health"}',
        b'{"request_id":"a", "v":1,"verb":"health"}',
        b'{"request_id":"a","v":1.0,"verb":"health"}',
        b'{"request_id":"a","v":NaN,"verb":"health"}',
        b'{"v":1,"verb":"health"}',
        b"\xef\xbb\xbf{}",
        b"[]",
    ],
)
def test_untrusted_requests_refuse_unknown_duplicate_missing_or_noncanonical_fields(
    payload: bytes,
) -> None:
    with pytest.raises(WireError):
        decode_request(raw_frame(payload))


@pytest.mark.parametrize(
    "symbols", [(), ("BTCUSDT", "BTCUSDT"), ("BTC USDT",), tuple(f"SYMBOL{i}" for i in range(65))]
)
def test_symbol_filters_are_nonempty_unique_bounded_and_have_no_spaces(
    symbols: tuple[str, ...],
) -> None:
    with pytest.raises(ValidationError):
        SnapshotRequest(v=1, request_id="s", verb="market.snapshot", symbols=symbols)


def test_size_is_rejected_from_the_header_without_a_body() -> None:
    for size in (0, MAX_FRAME_BYTES + 1):
        with pytest.raises(WireError):
            frame_length(size.to_bytes(FRAME_HEADER_BYTES, "big"))
    with pytest.raises(WireError):
        decode_request(b"\x00\x00\x00\x02{")
    with pytest.raises(WireError):
        frame_length(b"\x00")


def test_health_round_trip_preserves_locked_vault_and_unverified_store() -> None:
    reply = HealthReply(
        v=1,
        request_id="health",
        verb="health",
        health=health(),
        market=MarketHealth(
            as_of_mono_ns=20,
            connections=0,
            parse_errors=0,
            unknown_events=0,
            dropped=1,
            conflated=2,
            rejected=3,
        ),
    )
    result = decode_reply(encode_reply(reply))
    assert result == reply
    assert isinstance(result, HealthReply)
    assert result.health.vault_state == "KEY_MISSING"
    assert result.health.store_state == "UNVERIFIED"
    assert result.market.dropped == 1
    field = "service_state"
    with pytest.raises(ValidationError):
        setattr(result.health, field, "STOPPING")


def test_snapshot_round_trip_retains_native_records_decimals_and_closed_verdicts() -> None:
    native = SymbolSnapshot(record=make_record())
    row = MarketRow(
        symbol=native.record.symbol,
        snapshot=native,
        verdict=excluded_verdict(native.record.symbol, 20),
    )
    reply = SnapshotReply(
        v=1,
        request_id="snapshot",
        verb="market.snapshot",
        rows=(row,),
        global_verdict=aggregate_global([], [], None, 20),
    )
    result = decode_reply(encode_reply(reply))
    assert result == reply
    assert isinstance(result, SnapshotReply)
    assert isinstance(result.rows[0].snapshot, SymbolSnapshot)
    assert result.rows[0].snapshot.record == native.record
    assert result.rows[0].verdict.gate_open is False
    assert result.global_verdict.allows_entries is False


def test_native_model_copy_cannot_smuggle_invalid_version_past_encoder() -> None:
    corrupted = HealthRequest(v=1, request_id="a", verb="health").model_copy(update={"v": True})
    with pytest.raises(WireError):
        encode_request(cast("CoreRequest", corrupted))


def test_e16_heartbeat_fields_are_required_strict_and_none_when_unknown() -> None:
    fields = health().model_dump()
    assert (fields["non_flat"], fields["last_protect_verified_ns"]) == (None, None)
    known = CoreHealth.model_validate(fields | {"non_flat": True, "last_protect_verified_ns": 7})
    assert (known.non_flat, known.last_protect_verified_ns) == (True, 7)
    for name in ("non_flat", "last_protect_verified_ns"):
        missing = {key: value for key, value in fields.items() if key != name}
        with pytest.raises(ValidationError):
            CoreHealth.model_validate(missing)
    for bad in ({"non_flat": 1}, {"non_flat": "true"}, {"last_protect_verified_ns": -1},
                {"last_protect_verified_ns": True}, {"last_protect_verified_ns": 1.5}):  # fmt: skip
        with pytest.raises(ValidationError):
            CoreHealth.model_validate(fields | bad)


def test_health_schema_refuses_secret_extra_fields_and_boolean_clocks() -> None:
    fields = health().model_dump()
    with pytest.raises(ValidationError):
        CoreHealth.model_validate(fields | {"vault_key": "fixture-only"})
    with pytest.raises(ValidationError):
        CoreHealth.model_validate(fields | {"ts_utc_ns": True})
    body = canonical_bytes(
        {
            "request_id": "a",
            "v": 1,
            "verb": "market.subscribe",
            "symbols": ["BTCUSDT"],
            "allowed_uid": 0,
        }
    )
    with pytest.raises(WireError):
        decode_request(raw_frame(body))


def test_http_health_wire_preserves_closed_family_and_request_correlation() -> None:
    request_id = "health-current"
    assert decode_request(health_http_request(request_id)) == HealthRequest(
        v=1, request_id=request_id, verb="health"
    )
    reply = HealthReply(
        v=1,
        request_id=request_id,
        verb="health",
        health=health(),
        market=MarketHealth(
            as_of_mono_ns=20,
            connections=0,
            parse_errors=0,
            unknown_events=0,
            dropped=1,
            conflated=2,
            rejected=3,
        ),
    )
    frame = encode_reply(reply)
    assert health_http_state(frame, request_id) == "RUNNING"
    with pytest.raises(ValueError, match="invalid message"):
        health_http_state(frame, "another-request")
    with pytest.raises(ValueError, match="invalid message"):
        market_channel_ack(frame, request_id)


def test_market_wire_preserves_symbol_filter_and_correlated_ack_update_families() -> None:
    request_id = "market-current"
    symbols = ("BTCUSDT", "ETHUSDT")
    assert decode_request(market_channel_request(symbols, request_id)) == SubscribeRequest(
        v=1, request_id=request_id, verb="market.subscribe", symbols=symbols
    )
    ack = encode_reply(Subscribed(v=1, request_id=request_id, verb="market.subscribe"))
    market_channel_ack(ack, request_id)
    with pytest.raises(ValueError, match="invalid message"):
        market_channel_ack(ack, "another-request")
    with pytest.raises(ValueError, match="invalid message"):
        health_http_state(ack, request_id)
    update = MarketUpdate(
        v=1,
        request_id=request_id,
        verb="market.update",
        sequence=1,
        kind="GLOBAL",
        as_of_mono_ns=20,
        row=None,
        global_verdict=aggregate_global([], [], None, 20),
        dropped=0,
        conflated=0,
        rejected=0,
    )
    frame = encode_reply(update)
    assert market_channel_update(frame, request_id) == update
    with pytest.raises(ValueError, match="invalid message"):
        market_channel_update(frame, "another-request")
    with pytest.raises(ValueError, match="invalid message"):
        market_channel_update(ack, request_id)
