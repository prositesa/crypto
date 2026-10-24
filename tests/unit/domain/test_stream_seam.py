"""The stream seam vocabulary at L0 (ARCHITECTURE.md AR-D-06; Phase 3 task T2).

Every expectation is written from the plan and from the captured wire shapes (Appendix C of the
Phase 3 plan: the control frame texts are the ones the exchange accepted live on 2026-10-10), not
derived from the code under test. The behavioural suite that every implementation of the seam must
pass is in tests/contract/stream; this file covers the pure parts: value types, the control-frame
encoder, the rate limiter and the fault vocabulary.
"""

import ast
import dataclasses
import inspect
import json
import re
import typing
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import stream_seam
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    CLOSE_CODE_ABNORMAL,
    CLOSE_CODE_NORMAL,
    CONTROL_FRAMES_PER_SECOND,
    DEFAULT_CLOSE_MS,
    DEFAULT_CONNECT_MS,
    DIALECT_METHODS,
    MAX_CONTROL_FRAMES_PER_SECOND,
    MAX_DETAIL_CHARS,
    MAX_PARAM_CHARS,
    MAX_PARAMS_PER_FRAME,
    MAX_REQUEST_ID,
    REFUSED_CONTROL_RATE,
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    CloseInfo,
    CloseInitiator,
    ControlDialect,
    ControlMethod,
    ControlRateLimiter,
    StreamAccess,
    StreamClosedError,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    StreamFrame,
    StreamRefusedError,
    StreamRoute,
    StreamSession,
    StreamTarget,
    StreamTransport,
    encode_control,
    normalize_stream_origin,
)

SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "stream_seam.py"
START_UTC_NS = 1_791_619_681_137 * NS_PER_MS
FSTREAM = "wss://fstream.binance.com"
BOOK_TICKER = "btcusdt@bookTicker"
FRAME_TEXT = '{"stream":"btcusdt@bookTicker"}'
CHINESE_SYMBOL_STREAM = "币安人生usdt@bookTicker"


def subscribe(*params: str, request_id: int = 1) -> StreamControl:
    return StreamControl(ControlMethod.SUBSCRIBE, tuple(params), request_id)


# --- route, access, target -------------------------------------------------------------------


def test_route_has_exactly_the_planned_members_and_their_paths() -> None:
    # Phase 3: the two Binance Futures routes; multi-venue plan MV5 appends the Bybit linear and
    # the two OKX public routes (and nothing private: that is task MV19); Kraken plan KR4 appends
    # the one Kraken Derivatives route (DOC: wss://futures.kraken.com/ws/v1).
    assert [member.name for member in StreamRoute] == [
        "PUBLIC",
        "MARKET",
        "BYBIT_LINEAR_PUBLIC",
        "OKX_PUBLIC",
        "OKX_BUSINESS",
        "KRAKEN_PUBLIC",
    ]
    assert StreamRoute.PUBLIC.path == "/public/stream"
    assert StreamRoute.MARKET.path == "/market/stream"
    assert StreamRoute.BYBIT_LINEAR_PUBLIC.path == "/v5/public/linear"
    assert StreamRoute.OKX_PUBLIC.path == "/ws/v5/public"
    assert StreamRoute.OKX_BUSINESS.path == "/ws/v5/business"
    assert StreamRoute.KRAKEN_PUBLIC.path == "/ws/v1"
    assert len({member.path for member in StreamRoute}) == len(StreamRoute)


def test_no_route_can_name_a_private_or_legacy_path() -> None:
    binance = [route for route in StreamRoute if route.dialect is ControlDialect.BINANCE]
    assert binance == [StreamRoute.PUBLIC, StreamRoute.MARKET]
    for member in StreamRoute:
        assert "private" not in member.path
        assert "ws-fapi" not in member.path
        assert "login" not in member.path
        assert member.path != "/ws"
        assert member.path != "/stream"
    for member in binance:
        assert member.path.endswith("/stream")


def test_every_route_has_exactly_one_dialect() -> None:
    assert {route: route.dialect for route in StreamRoute} == {
        StreamRoute.PUBLIC: ControlDialect.BINANCE,
        StreamRoute.MARKET: ControlDialect.BINANCE,
        StreamRoute.BYBIT_LINEAR_PUBLIC: ControlDialect.BYBIT,
        StreamRoute.OKX_PUBLIC: ControlDialect.OKX,
        StreamRoute.OKX_BUSINESS: ControlDialect.OKX,
        StreamRoute.KRAKEN_PUBLIC: ControlDialect.KRAKEN,
    }


def test_access_has_exactly_one_member_and_every_route_uses_it() -> None:
    assert [member.name for member in StreamAccess] == ["PUBLIC"]
    assert {route.access for route in StreamRoute} == {StreamAccess.PUBLIC}


@pytest.mark.parametrize(
    ("text", "canonical"),
    [
        (FSTREAM, FSTREAM),
        ("WSS://FStream.Binance.COM", FSTREAM),
        ("wss://fstream.binance.com:443", FSTREAM),
        ("wss://fstream.binance.com/", FSTREAM),
        ("wss://dstream.binance.com", "wss://dstream.binance.com"),
        ("wss://stream.example.test:8443", "wss://stream.example.test:8443"),
        ("ws://127.0.0.1:8080", "ws://127.0.0.1:8080"),
        ("ws://127.0.0.1:80", "ws://127.0.0.1"),
        ("ws://localhost", "ws://localhost"),
        ("ws://[::1]:9000", "ws://[::1]:9000"),
    ],
)
def test_origin_is_normalised(text: str, canonical: str) -> None:
    assert normalize_stream_origin(text) == canonical
    assert normalize_stream_origin(canonical) == canonical


@pytest.mark.parametrize(
    "text",
    [
        "",
        "fstream.binance.com",
        "//fstream.binance.com",
        "https://fstream.binance.com",
        "http://fstream.binance.com",
        "wss://",
        "wss://user@fstream.binance.com",
        "wss://user:secret@fstream.binance.com",
        "wss://fstream.binance.com/public/stream",
        "wss://fstream.binance.com/private",
        "wss://fstream.binance.com?streams=a",
        "wss://fstream.binance.com#frag",
        "wss://fstream.binance.com:0",
        "wss://fstream.binance.com:",
        "wss://fstream.binance.com:99999",
        "wss://fstream.binance.com:abc",
        "wss://fstream binance.com",
        "wss://fstream.binance.com\\x",
        "wss://fstream.binance.com\n",
        "wss://-bad.example",
        "wss://bad_host.example",
        "wss://fstream.binance.com.",
        "wss://" + "a" * 300,
    ],
)
def test_origin_with_a_path_credentials_or_odd_syntax_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match=r"origin|port"):
        normalize_stream_origin(text)


@pytest.mark.parametrize("route", list(StreamRoute))
def test_target_url_is_origin_plus_route_path(route: StreamRoute) -> None:
    target = StreamTarget("WSS://FStream.Binance.com:443", route)
    assert target.origin == FSTREAM
    assert target.url == f"{FSTREAM}{route.path}"


def test_targets_that_differ_only_in_spelling_are_equal_and_hash_alike() -> None:
    first = StreamTarget(FSTREAM, StreamRoute.PUBLIC)
    second = StreamTarget("wss://FSTREAM.binance.com:443/", StreamRoute.PUBLIC)
    assert first == second
    assert len({first, second}) == 1
    assert first != StreamTarget(FSTREAM, StreamRoute.MARKET)


@pytest.mark.parametrize(
    "route", ["/private/ws", "/public/stream", "PUBLIC", "public", "", None, 1]
)
def test_a_target_accepts_only_a_route_member_never_a_path_or_a_string(route: Any) -> None:
    with pytest.raises(TypeError, match="StreamRoute"):
        StreamTarget(FSTREAM, route)


def test_the_target_signature_has_origin_and_route_only_and_the_route_type_is_the_enum() -> None:
    hints = typing.get_type_hints(StreamTarget)
    assert hints == {"origin": str, "route": StreamRoute}
    assert [field.name for field in dataclasses.fields(StreamTarget)] == ["origin", "route"]


def test_a_target_is_frozen() -> None:
    target = StreamTarget(FSTREAM, StreamRoute.PUBLIC)
    with pytest.raises(dataclasses.FrozenInstanceError):
        target.route = StreamRoute.MARKET  # type: ignore[misc]


# --- control messages: validation ------------------------------------------------------------


def test_the_bounds_are_the_planned_ones() -> None:
    assert MAX_PARAMS_PER_FRAME == 50
    assert MAX_PARAM_CHARS == 128
    assert CONTROL_FRAMES_PER_SECOND == 4
    assert MAX_CONTROL_FRAMES_PER_SECOND == 10


def test_there_are_exactly_four_control_methods_and_binance_keeps_its_three() -> None:
    assert [member.value for member in ControlMethod] == [
        "SUBSCRIBE",
        "UNSUBSCRIBE",
        "LIST_SUBSCRIPTIONS",
        "PING",
    ]
    assert DIALECT_METHODS[ControlDialect.BINANCE] == {
        ControlMethod.SUBSCRIBE,
        ControlMethod.UNSUBSCRIBE,
        ControlMethod.LIST_SUBSCRIPTIONS,
    }


@pytest.mark.parametrize("method", [ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE])
@pytest.mark.parametrize(
    "params",
    [
        (BOOK_TICKER,),
        ("!bookTicker",),
        ("!markPrice@arr@1s", "tradingsession"),
        (CHINESE_SYMBOL_STREAM,),
        ("btcusdt_261225@depth@100ms",),
        ("a",),
        ("a" * 128,),
        tuple(f"s{i}usdt@bookTicker" for i in range(50)),
        ("btcusdt@bookTicker", "btcusdt@bookTicker"),
    ],
    ids=[
        "bookticker",
        "all-bookticker",
        "two-names",
        "chinese-symbol",
        "delivery-depth",
        "one-char",
        "128-chars",
        "50-names",
        "duplicate-is-allowed",
    ],
)
def test_valid_subscribe_and_unsubscribe_are_accepted(
    method: ControlMethod, params: tuple[str, ...]
) -> None:
    control = StreamControl(method, params, 7)
    assert control.params == params
    assert control.request_id == 7


@pytest.mark.parametrize("method", [ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE])
@pytest.mark.parametrize(
    "params",
    [
        (),
        ("",),
        (BOOK_TICKER, ""),
        ("a" * 129,),
        tuple(f"s{i}usdt@bookTicker" for i in range(51)),
        ("btc usdt@bookTicker",),
        (" btcusdt@bookTicker",),
        ("btcusdt@bookTicker ",),
        ("btcusdt\t@bookTicker",),
        ("btcusdt@bookTicker\n",),
        ("btcusdt\r@bookTicker",),
        ("btcusdt@book\x0bTicker",),
        ("btcusdt@book\x00Ticker",),
        ("btcusdt@book\x7fTicker",),
        ("btcusdt\u00a0@bookTicker",),
        ("btcusdt\u2003@bookTicker",),
        ("btcusdt\u2028@bookTicker",),
        ("btcusdt\u200b@bookTicker",),
        ("btcusdt\ue000@bookTicker",),
        ("btcusdt\ud800@bookTicker",),
        ('btcusdt"@bookTicker',),
        ("btcusdt\\@bookTicker",),
        ('"',),
    ],
    ids=[
        "empty-list",
        "empty-string",
        "one-empty-among-two",
        "129-chars",
        "51-names",
        "space-inside",
        "space-leading",
        "space-trailing",
        "tab",
        "newline",
        "carriage-return",
        "vertical-tab",
        "nul",
        "del",
        "no-break-space",
        "em-space",
        "line-separator",
        "zero-width-space",
        "private-use",
        "lone-surrogate",
        "double-quote",
        "backslash",
        "only-a-quote",
    ],
)
def test_invalid_subscribe_and_unsubscribe_are_refused(
    method: ControlMethod, params: tuple[str, ...]
) -> None:
    with pytest.raises(ValueError, match=r"parameter|frame carries"):
        StreamControl(method, params, 1)


@pytest.mark.parametrize("value", [1, b"btcusdt@bookTicker", None, 1.5])
def test_a_parameter_must_be_a_string(value: Any) -> None:
    with pytest.raises(ValueError, match="not a string"):
        StreamControl(ControlMethod.SUBSCRIBE, (BOOK_TICKER, value), 1)


@pytest.mark.parametrize(
    "params",
    [BOOK_TICKER, [BOOK_TICKER], {BOOK_TICKER}, None, b"x", iter([BOOK_TICKER])],
    ids=["bare-string", "list", "set", "none", "bytes", "iterator"],
)
def test_params_must_be_a_tuple(params: Any) -> None:
    with pytest.raises(ValueError, match="tuple"):
        StreamControl(ControlMethod.SUBSCRIBE, params, 1)


def test_list_subscriptions_carries_no_parameters() -> None:
    assert StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 9).params == ()
    with pytest.raises(ValueError, match="no parameters"):
        StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (BOOK_TICKER,), 9)


@pytest.mark.parametrize("request_id", [0, -1, True, False, 1.0, "1", None, MAX_REQUEST_ID + 1])
def test_request_id_must_be_a_real_int_from_one(request_id: Any) -> None:
    with pytest.raises(ValueError, match="request_id"):
        StreamControl(ControlMethod.SUBSCRIBE, (BOOK_TICKER,), request_id)


@pytest.mark.parametrize("request_id", [1, 2, 4_000_000, MAX_REQUEST_ID])
def test_request_id_bounds_are_inclusive(request_id: int) -> None:
    assert subscribe(BOOK_TICKER, request_id=request_id).request_id == request_id


@pytest.mark.parametrize("method", ["SUBSCRIBE", "subscribe", "PING", "", None, 1])
def test_the_method_must_be_a_member_never_a_string(method: Any) -> None:
    with pytest.raises(TypeError, match="ControlMethod"):
        StreamControl(method, (BOOK_TICKER,), 1)


def test_a_control_is_frozen_and_hashable() -> None:
    control = subscribe(BOOK_TICKER)
    with pytest.raises(dataclasses.FrozenInstanceError):
        control.request_id = 2  # type: ignore[misc]
    assert control == subscribe(BOOK_TICKER)
    assert len({control, subscribe(BOOK_TICKER)}) == 1


# --- control messages: the exact bytes -------------------------------------------------------


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        (
            StreamControl(ControlMethod.SUBSCRIBE, (BOOK_TICKER,), 1),
            '{"method":"SUBSCRIBE","params":["btcusdt@bookTicker"],"id":1}',
        ),
        (
            StreamControl(ControlMethod.SUBSCRIBE, ("!bookTicker", "!markPrice@arr@1s"), 12),
            '{"method":"SUBSCRIBE","params":["!bookTicker","!markPrice@arr@1s"],"id":12}',
        ),
        (
            StreamControl(ControlMethod.UNSUBSCRIBE, ("ethusdt@depth@100ms",), 3),
            '{"method":"UNSUBSCRIBE","params":["ethusdt@depth@100ms"],"id":3}',
        ),
        (
            StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 2),
            '{"method":"LIST_SUBSCRIPTIONS","id":2}',
        ),
        (
            StreamControl(ControlMethod.SUBSCRIBE, (CHINESE_SYMBOL_STREAM,), 5),
            '{"method":"SUBSCRIBE","params":["币安人生usdt@bookTicker"],"id":5}',
        ),
    ],
    ids=["subscribe", "two-streams", "unsubscribe", "list", "chinese-raw-utf8"],
)
def test_encode_control_is_the_exact_compact_text(control: StreamControl, expected: str) -> None:
    assert encode_control(control) == expected


def test_encode_control_keeps_utf8_raw_and_never_escapes_it() -> None:
    text = encode_control(subscribe(CHINESE_SYMBOL_STREAM, request_id=5))
    assert "\\u" not in text
    assert text.encode("utf-8") == (
        b'{"method":"SUBSCRIBE","params":["\xe5\xb8\x81\xe5\xae\x89\xe4\xba\xba\xe7\x94\x9f'
        b'usdt@bookTicker"],"id":5}'
    )


BINANCE_METHODS = [
    method for method in ControlMethod if method in DIALECT_METHODS[ControlDialect.BINANCE]
]


@pytest.mark.parametrize("method", BINANCE_METHODS)
def test_encode_control_round_trips_and_keeps_key_order(method: ControlMethod) -> None:
    params = () if method is ControlMethod.LIST_SUBSCRIPTIONS else (BOOK_TICKER, "!bookTicker")
    text = encode_control(StreamControl(method, params, 8))
    decoded = json.loads(text)
    assert list(decoded) == (["method", "id"] if not params else ["method", "params", "id"])
    assert decoded["method"] == method.value
    assert decoded["id"] == 8
    assert tuple(decoded.get("params", ())) == params
    assert " " not in text


# --- the rate limiter ------------------------------------------------------------------------


def make_limiter(
    per_second: int = CONTROL_FRAMES_PER_SECOND,
) -> tuple[ControlRateLimiter, ManualClock]:
    clock = ManualClock(START_UTC_NS, start_monotonic_ns=5 * NS_PER_S)
    return ControlRateLimiter(clock, per_second), clock


def test_the_fifth_frame_inside_one_second_is_refused_and_the_window_reopens_at_one_second() -> (
    None
):
    limiter, clock = make_limiter()
    assert [limiter.try_acquire() for _ in range(4)] == [True, True, True, True]
    assert limiter.try_acquire() is False
    assert limiter.try_acquire() is False
    clock.advance_ns(NS_PER_S - 1)
    assert limiter.try_acquire() is False
    clock.advance_ns(1)
    assert [limiter.try_acquire() for _ in range(5)] == [True, True, True, True, False]


def test_the_default_limit_is_four_per_second_by_literal() -> None:
    limiter, _ = make_limiter()
    assert limiter.max_per_second == 4
    grants = sum(limiter.try_acquire() for _ in range(10))
    assert grants == 4


def test_the_window_slides_and_a_refusal_does_not_extend_it() -> None:
    limiter, clock = make_limiter()
    for _ in range(4):
        assert limiter.try_acquire()
        clock.advance_ns(300 * NS_PER_MS)
    # grants at 0, 300, 600, 900 ms; now at 1200 ms: the grant at 0 has expired
    assert limiter.try_acquire() is True
    assert limiter.try_acquire() is False
    clock.advance_ns(99 * NS_PER_MS)  # 1299 ms: the grant at 300 ms expires at 1300 ms
    assert limiter.try_acquire() is False
    clock.advance_ns(NS_PER_MS)
    assert limiter.try_acquire() is True


def test_a_wall_clock_step_does_not_reopen_the_window() -> None:
    limiter, clock = make_limiter()
    assert [limiter.try_acquire() for _ in range(4)] == [True] * 4
    clock.step_utc_ns(3600 * NS_PER_S)
    assert limiter.try_acquire() is False
    clock.step_utc_ns(-7200 * NS_PER_S)
    assert limiter.try_acquire() is False


@pytest.mark.parametrize("per_second", [1, 2, 4, 10])
def test_the_limiter_honours_its_configured_rate(per_second: int) -> None:
    limiter, clock = make_limiter(per_second)
    assert sum(limiter.try_acquire() for _ in range(20)) == per_second
    clock.advance_ns(NS_PER_S)
    assert sum(limiter.try_acquire() for _ in range(20)) == per_second


@pytest.mark.parametrize("per_second", [0, -1, 11, True, 4.0, "4", None])
def test_the_limiter_refuses_a_bad_rate(per_second: Any) -> None:
    clock = ManualClock(START_UTC_NS)
    with pytest.raises(ValueError, match="max_per_second"):
        ControlRateLimiter(clock, per_second)


# --- frames ----------------------------------------------------------------------------------


def make_frame(**overrides: Any) -> StreamFrame:
    fields: dict[str, Any] = {
        "text": FRAME_TEXT,
        "received_mono_ns": 10,
        "received_utc_ns": START_UTC_NS,
        "sequence": 1,
        "size_bytes": len(FRAME_TEXT.encode("utf-8")),
    }
    fields.update(overrides)
    return StreamFrame(**fields)


def test_a_frame_holds_what_it_was_given() -> None:
    frame = make_frame()
    assert frame.sequence == 1
    assert frame.size_bytes == len(frame.text.encode("utf-8"))


def test_size_bytes_is_the_utf8_length_not_the_character_count() -> None:
    text = '{"s":"币安人生usdt"}'
    frame = make_frame(text=text, size_bytes=len(text.encode("utf-8")))
    assert frame.size_bytes > len(text)
    with pytest.raises(ValueError, match="size_bytes"):
        make_frame(text=text, size_bytes=len(text))


@pytest.mark.parametrize(
    "overrides",
    [
        {"text": b"{}", "size_bytes": 2},
        {"text": None, "size_bytes": 0},
        {"sequence": 0},
        {"sequence": -1},
        {"sequence": True},
        {"sequence": 1.0},
        {"received_mono_ns": -1},
        {"received_mono_ns": 1.5},
        {"received_utc_ns": -1},
        {"received_utc_ns": None},
        {"size_bytes": -1},
        {"size_bytes": len(FRAME_TEXT) + 1},
        {"size_bytes": True},
    ],
    ids=[
        "bytes-text",
        "none-text",
        "sequence-0",
        "sequence-negative",
        "sequence-bool",
        "sequence-float",
        "mono-negative",
        "mono-float",
        "utc-negative",
        "utc-none",
        "size-negative",
        "size-wrong",
        "size-bool",
    ],
)
def test_a_frame_that_no_receiver_could_have_produced_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"text|sequence|received|size"):
        make_frame(**overrides)


def test_an_empty_text_frame_is_a_frame_with_zero_bytes() -> None:
    assert make_frame(text="", size_bytes=0).size_bytes == 0


# --- faults and refusals ---------------------------------------------------------------------

P = StreamFaultPhase
C = StreamFaultClass
R = StreamFaultReason

# Every legal (phase, class, reason, required keyword arguments), written from the plan.
LEGAL_FAULTS: list[tuple[StreamFaultPhase, StreamFaultClass, StreamFaultReason, dict[str, int]]] = [
    (P.CONNECT, C.TIMEOUT, R.OPEN_TIMEOUT, {}),
    (P.HANDSHAKE, C.TIMEOUT, R.OPEN_TIMEOUT, {}),
    (P.CONNECT, C.RESET, R.TCP_REFUSED, {}),
    (P.CONNECT, C.TLS, R.TLS_VERIFY, {}),
    (P.HANDSHAKE, C.TLS, R.TLS_VERIFY, {}),
    (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {"http_status": 429}),
    (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {"http_status": 418, "retry_after_s": 120}),
    # "Retry-After: 0" is a legal header (retry at once): a minimum of 1 would turn it into a
    # ValueError that escapes the transport instead of a typed fault
    (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {"http_status": 429, "retry_after_s": 0}),
    (P.HANDSHAKE, C.REFUSED, R.REDIRECT_REFUSED, {"http_status": 301}),
    (P.LIVE, C.RESET, R.PEER_EOF, {"close_code": CLOSE_CODE_ABNORMAL}),
    (P.LIVE, C.RESET, R.PEER_RESET, {}),
    (P.CONNECT, C.RESET, R.PEER_RESET, {}),
    (P.LIVE, C.SERVER_CLOSE, R.SERVER_CLOSE_CODE, {"close_code": 1008}),
    (P.LIVE, C.PROTOCOL, R.BAD_FRAME, {"close_code": 1007}),
    (P.LIVE, C.PROTOCOL, R.FRAME_TOO_LARGE, {"close_code": 1009}),
    (P.LIVE, C.PROTOCOL, R.PROTOCOL_ERROR, {"close_code": 1002}),
    (P.HANDSHAKE, C.PROTOCOL, R.PROTOCOL_ERROR, {}),
    (P.CLOSE, C.RESET, R.LOCAL_CLOSE, {}),
]


def test_the_vocabulary_has_the_planned_members() -> None:
    assert {member.name for member in StreamFaultPhase} == {"CONNECT", "HANDSHAKE", "LIVE", "CLOSE"}
    assert {member.name for member in StreamFaultClass} == {
        "TIMEOUT",
        "RESET",
        "PROTOCOL",
        "TLS",
        "SERVER_CLOSE",
        "REFUSED",
    }
    assert {member.name for member in StreamFaultReason} == {
        "OPEN_TIMEOUT",
        "TCP_REFUSED",
        "TLS_VERIFY",
        "HTTP_STATUS",
        "REDIRECT_REFUSED",
        "PEER_EOF",
        "PEER_RESET",
        "SERVER_CLOSE_CODE",
        "BAD_FRAME",
        "FRAME_TOO_LARGE",
        "PROTOCOL_ERROR",
        "LOCAL_CLOSE",
    }


def test_every_reason_has_a_rule_and_a_legal_example() -> None:
    assert set(stream_seam._FAULT_RULES) == set(StreamFaultReason)
    assert {reason for _, _, reason, _ in LEGAL_FAULTS} == set(StreamFaultReason)


@pytest.mark.parametrize(("phase", "fault_class", "reason", "extra"), LEGAL_FAULTS)
def test_a_legal_fault_is_built_and_carries_its_fields(
    phase: StreamFaultPhase,
    fault_class: StreamFaultClass,
    reason: StreamFaultReason,
    extra: dict[str, int],
) -> None:
    fault = StreamFault(phase, fault_class, reason, "short note", **extra)
    assert (fault.phase, fault.fault_class, fault.reason) == (phase, fault_class, reason)
    assert fault.detail == "short note"
    assert fault.close_code == extra.get("close_code")
    assert fault.http_status == extra.get("http_status")
    assert fault.retry_after_s == extra.get("retry_after_s")
    assert str(fault) == f"{phase.value}/{fault_class.value}/{reason.value}: short note"
    assert isinstance(fault, Exception)


def test_every_reason_belongs_to_exactly_one_class() -> None:
    classes: dict[StreamFaultReason, set[StreamFaultClass]] = {}
    for _, fault_class, reason, _ in LEGAL_FAULTS:
        classes.setdefault(reason, set()).add(fault_class)
    assert all(len(found) == 1 for found in classes.values())


@pytest.mark.parametrize(
    ("phase", "fault_class", "reason", "extra"),
    [
        (P.LIVE, C.TIMEOUT, R.PEER_EOF, {}),
        (P.LIVE, C.PROTOCOL, R.SERVER_CLOSE_CODE, {"close_code": 1000}),
        (P.LIVE, C.RESET, R.BAD_FRAME, {}),
        (P.LIVE, C.TLS, R.TLS_VERIFY, {}),
        (P.LIVE, C.RESET, R.TCP_REFUSED, {}),
        (P.CONNECT, C.REFUSED, R.HTTP_STATUS, {"http_status": 403}),
        (P.LIVE, C.SERVER_CLOSE, R.SERVER_CLOSE_CODE, {}),
        (P.CONNECT, C.SERVER_CLOSE, R.SERVER_CLOSE_CODE, {"close_code": 1000}),
        (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {}),
        (P.HANDSHAKE, C.REFUSED, R.REDIRECT_REFUSED, {}),
        (P.HANDSHAKE, C.REFUSED, R.REDIRECT_REFUSED, {"http_status": 200}),
        (P.HANDSHAKE, C.REFUSED, R.REDIRECT_REFUSED, {"http_status": 400}),
        (P.LIVE, C.RESET, R.LOCAL_CLOSE, {}),
        (P.CLOSE, C.PROTOCOL, R.LOCAL_CLOSE, {}),
        (P.LIVE, C.RESET, R.PEER_EOF, {"retry_after_s": 5}),
        (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {"http_status": 429, "retry_after_s": -1}),
        (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {"http_status": 99}),
        (P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, {"http_status": 600}),
        (P.LIVE, C.SERVER_CLOSE, R.SERVER_CLOSE_CODE, {"close_code": 999}),
        (P.LIVE, C.SERVER_CLOSE, R.SERVER_CLOSE_CODE, {"close_code": 5000}),
    ],
    ids=[
        "timeout-class-for-eof",
        "protocol-class-for-close-code",
        "reset-class-for-bad-frame",
        "tls-class-for-verify-while-live",
        "refused-tcp-while-live",
        "http-status-while-connecting",
        "close-code-missing",
        "close-code-while-connecting",
        "http-status-missing",
        "redirect-status-missing",
        "redirect-with-200",
        "redirect-with-400",
        "local-close-while-live",
        "local-close-as-protocol",
        "retry-after-without-http",
        "retry-after-negative",
        "status-99",
        "status-600",
        "close-code-999",
        "close-code-5000",
    ],
)
def test_an_incoherent_fault_is_refused(
    phase: StreamFaultPhase,
    fault_class: StreamFaultClass,
    reason: StreamFaultReason,
    extra: dict[str, int],
) -> None:
    with pytest.raises(
        ValueError, match=r"not a stream fault|carries|Retry-After|out of range|int"
    ):
        StreamFault(phase, fault_class, reason, "x", **extra)


@pytest.mark.parametrize("bad", [True, 1.0, "1000"])
def test_fault_numbers_must_be_real_ints(bad: Any) -> None:
    with pytest.raises(ValueError, match="close_code"):
        StreamFault(P.LIVE, C.SERVER_CLOSE, R.SERVER_CLOSE_CODE, close_code=bad)
    with pytest.raises(ValueError, match="http_status"):
        StreamFault(P.HANDSHAKE, C.REFUSED, R.HTTP_STATUS, http_status=bad)


def test_the_detail_is_short_ascii_and_printable_whatever_it_held() -> None:
    long_text = "x" * (MAX_DETAIL_CHARS * 3)
    fault = StreamFault(P.LIVE, C.PROTOCOL, R.BAD_FRAME, long_text)
    assert len(fault.detail) == MAX_DETAIL_CHARS
    dirty = StreamFault(P.LIVE, C.PROTOCOL, R.BAD_FRAME, "line1\nline2\t\x00币安\x7f")
    assert dirty.detail == "line1?line2" + "?" * 5
    assert "\n" not in str(dirty)
    assert str(dirty).isascii()
    empty = StreamFault(P.LIVE, C.PROTOCOL, R.BAD_FRAME)
    assert str(empty) == "LIVE/PROTOCOL/BAD_FRAME"


def test_a_refusal_is_a_value_error_with_a_rule_and_a_clean_text() -> None:
    refusal = StreamRefusedError(REFUSED_CONTROL_RATE, "5th frame\nin 1 s")
    assert isinstance(refusal, ValueError)
    assert refusal.rule == "control-rate"
    assert str(refusal) == "refused by control-rate: 5th frame?in 1 s"
    assert str(StreamRefusedError(REFUSED_ORIGIN)) == "refused by origin-not-allowed"
    assert {REFUSED_CONTROL_RATE, REFUSED_ORIGIN, REFUSED_SESSION_CEILING} == {
        "control-rate",
        "origin-not-allowed",
        "session-ceiling",
    }


def test_closed_error_is_a_runtime_error_and_separate_from_a_fault() -> None:
    assert issubclass(StreamClosedError, RuntimeError)
    assert not issubclass(StreamClosedError, StreamFault)
    assert not issubclass(StreamFault, StreamRefusedError)
    assert not issubclass(StreamRefusedError, StreamFault)


# --- close info and deadlines ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "initiator", "clean"),
    [
        (CLOSE_CODE_NORMAL, CloseInitiator.LOCAL, True),
        (1001, CloseInitiator.PEER, True),
        (CLOSE_CODE_ABNORMAL, CloseInitiator.PEER, False),
        (None, CloseInitiator.LOCAL, False),
        (4000, CloseInitiator.PEER, True),
    ],
)
def test_close_info_accepts_coherent_values(
    code: int | None, initiator: CloseInitiator, clean: bool
) -> None:
    info = CloseInfo(code, initiator, clean)
    assert (info.code, info.initiator, info.clean) == (code, initiator, clean)
    assert info == CloseInfo(code, initiator, clean)


@pytest.mark.parametrize(
    ("code", "clean"),
    [
        (None, True),
        (999, False),
        (5000, False),
        (True, False),
        (1000.0, False),
        (1000, 1),
        (1000, None),
    ],
)
def test_close_info_refuses_incoherent_values(code: Any, clean: Any) -> None:
    with pytest.raises(ValueError, match=r"code|clean"):
        CloseInfo(code, CloseInitiator.LOCAL, clean)


def test_deadlines_have_bounds_and_the_defaults_are_inside_them() -> None:
    assert DEFAULT_CONNECT_MS == 10_000
    assert DEFAULT_CLOSE_MS == 2_000
    deadlines = StreamDeadlines(DEFAULT_CONNECT_MS, DEFAULT_CLOSE_MS)
    assert (deadlines.connect_ms, deadlines.close_ms) == (10_000, 2_000)
    assert StreamDeadlines(100, 100).connect_ms == 100
    assert StreamDeadlines(120_000, 120_000).close_ms == 120_000


@pytest.mark.parametrize("bad", [0, 99, -1, 120_001, True, 1000.0, "1000", None])
def test_deadlines_refuse_values_outside_the_bounds(bad: Any) -> None:
    with pytest.raises(ValueError, match="connect_ms"):
        StreamDeadlines(bad, 2_000)
    with pytest.raises(ValueError, match="close_ms"):
        StreamDeadlines(2_000, bad)


# --- the Protocols and the source ------------------------------------------------------------


def public_members(protocol: type) -> set[str]:
    return {name for name in vars(protocol) if not name.startswith("_")}


def test_the_protocols_have_exactly_the_planned_members() -> None:
    assert public_members(StreamSession) == {
        "frames_received",
        "bytes_received",
        "negotiated_compression",
        "receive",
        "send_control",
        "close",
        "abort",
    }
    assert public_members(StreamTransport) == {"connect", "aclose"}


def test_abort_is_synchronous_and_everything_else_on_the_session_can_wait() -> None:
    assert not inspect.iscoroutinefunction(StreamSession.abort)
    for name in ("receive", "send_control", "close"):
        assert inspect.iscoroutinefunction(getattr(StreamSession, name)), name
    for name in ("connect", "aclose"):
        assert inspect.iscoroutinefunction(getattr(StreamTransport, name)), name


def imported_modules() -> set[str]:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            found.add(node.module)
    return found


def test_the_seam_is_pure_it_imports_only_the_standard_library_and_the_clock() -> None:
    assert imported_modules() == {
        "json",
        "re",
        "unicodedata",
        "collections",
        "dataclasses",
        "enum",
        "types",
        "typing",
        "urllib.parse",
        "trader_domain.clock",
    }


def test_the_seam_source_names_nothing_it_must_not() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert not re.search(
        r"listen_?key|userdatastream|leverage|\bopen\(|def open\b|asyncio", text, re.IGNORECASE
    )
    assert not re.search(r"def send\(|\.sleep\(", text)
    names = {
        node.name for node in ast.walk(ast.parse(text)) if isinstance(node, ast.AsyncFunctionDef)
    }
    assert names <= {"receive", "send_control", "close", "connect", "aclose"}


def test_the_session_has_no_raw_send_and_the_transport_has_no_open() -> None:
    assert not hasattr(StreamSession, "send")
    assert not hasattr(StreamSession, "send_text")
    assert not hasattr(StreamTransport, "open")
    assert hasattr(StreamTransport, "connect")
    assert Path(stream_seam.__file__) == SOURCE
