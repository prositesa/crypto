"""StreamSettings and the pure checks that run before any stream I/O (Phase 3, task T3).

No socket, no event loop, no library: the allow-list, the plaintext-loopback rule, the route and
origin checks of ``check_target``, the ceiling, the control-type check, the Retry-After reader and
the mapping of connection-setup errors to the stream fault vocabulary. The same rules against a real
server are in tests/contract/stream. Origins are SYNTHETIC except the two production stream hosts.
"""

import socket
import ssl

import pytest
from pydantic import ValidationError

from trader.adapters.base.transport import StreamSettings
from trader.adapters.base.transport.constants import DEFAULT_USER_AGENT
from trader.adapters.base.transport.faults import classify_stream_open_error, is_peer_reset
from trader.adapters.base.transport.stream_model import (
    DEFAULT_MAX_FRAME_BYTES,
    DEFAULT_PROTOCOL_PING_S,
    MAX_FRAME_BYTES_CEILING,
    MAX_PROTOCOL_PING_S,
    MAX_SESSIONS_CEILING,
    MIN_PROTOCOL_PING_S,
    origin_host,
)
from trader.adapters.base.transport.stream_policy import (
    MAX_RETRY_AFTER_DIGITS,
    REFUSED_CONTROL_TYPE,
    REFUSED_CONTROL_VALUE,
    REFUSED_PLAINTEXT,
    REFUSED_ROUTE,
    REFUSED_TARGET,
    check_session_ceiling,
    check_target,
    is_secure,
    keepalive_interval_s,
    parse_retry_after,
    require_control,
)
from trader_domain.stream_seam import (
    CONTROL_FRAMES_PER_SECOND,
    KRAKEN_MAX_CONNECTIONS,
    KRAKEN_MAX_REQUESTS_PER_SECOND,
    KRAKEN_PING_MARGIN_MS,
    KRAKEN_SERVER_PING_LIMIT_MS,
    MAX_CONTROL_FRAMES_PER_SECOND,
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    ControlDialect,
    ControlMethod,
    StreamControl,
    StreamFaultClass,
    StreamFaultReason,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
    encode_control,
)

FSTREAM = "wss://fstream.binance.com"
DSTREAM = "wss://dstream.binance.com"
LOOPBACK_WS = "ws://127.0.0.1:9000"


def settings(*origins: str, **options: object) -> StreamSettings:
    values: dict[str, object] = {"allowed_origins": frozenset(origins)}
    values.update(options)
    return StreamSettings.model_validate(values)


# --- StreamSettings -------------------------------------------------------------------------


def test_the_defaults_refuse_everything_and_use_the_engineering_bounds() -> None:
    default = StreamSettings()
    assert default.allowed_origins == frozenset()
    assert default.allow_plaintext_loopback is False
    assert default.trust_anchor_file is None
    assert default.user_agent == DEFAULT_USER_AGENT
    assert default.compression is True
    assert default.max_frame_bytes == DEFAULT_MAX_FRAME_BYTES == 1024 * 1024
    assert MAX_FRAME_BYTES_CEILING == 8 * 1024 * 1024
    assert default.max_sessions == MAX_SESSIONS_CEILING == 8
    assert default.control_rate_per_second == CONTROL_FRAMES_PER_SECOND == 4
    assert default.protocol_ping_s == DEFAULT_PROTOCOL_PING_S == 30  # venue.kraken.ws_ping_s (KR4)


def test_the_settings_have_no_field_for_a_path_query_header_proxy_or_sub_protocol() -> None:
    assert set(StreamSettings.model_fields) == {
        "allowed_origins",
        "allow_plaintext_loopback",
        "trust_anchor_file",
        "user_agent",
        "compression",
        "max_frame_bytes",
        "max_sessions",
        "control_rate_per_second",
        "protocol_ping_s",
    }


def test_origins_are_normalised_so_spelling_does_not_matter() -> None:
    value = settings("WSS://FSTREAM.Binance.com:443", "wss://dstream.binance.com/")
    assert value.allowed_origins == frozenset({FSTREAM, DSTREAM})


def test_two_spellings_of_one_origin_are_an_error_not_a_silent_merge() -> None:
    with pytest.raises(ValidationError, match="twice"):
        settings(FSTREAM, "WSS://fstream.binance.com:443")


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "wss://",
        "fstream.binance.com",
        "ftp://fstream.binance.com",
        "http://fstream.binance.com",
        "wss://user:pass@fstream.binance.com",
        "wss://fstream.binance.com/public/stream",
        "wss://fstream.binance.com?x=1",
        "wss://fstream.binance.com#fragment",
        "wss://fstream binance.com",
        "wss://fstream.binance.com:0",
        "wss://fstream.binance.com:99999",
        "wss://fstream.binance.com\\evil",
    ],
)
def test_an_origin_that_is_not_scheme_host_port_only_is_refused(origin: str) -> None:
    with pytest.raises(ValidationError):
        settings(origin)


@pytest.mark.parametrize("origin", [LOOPBACK_WS, "ws://localhost:9000", "ws://[::1]:9000"])
def test_a_plaintext_origin_needs_the_loopback_switch_and_a_loopback_host(origin: str) -> None:
    with pytest.raises(ValidationError, match="plaintext"):
        settings(origin)
    assert settings(origin, allow_plaintext_loopback=True).allowed_origins == frozenset({origin})


@pytest.mark.parametrize(
    "origin", ["ws://example.org", "ws://fstream.binance.com", "ws://10.0.0.1"]
)
def test_a_plaintext_origin_that_is_not_loopback_is_refused_even_with_the_switch(
    origin: str,
) -> None:
    with pytest.raises(ValidationError, match="plaintext"):
        settings(origin, allow_plaintext_loopback=True)


def test_the_switch_does_not_make_a_tls_origin_plaintext() -> None:
    assert settings(FSTREAM, allow_plaintext_loopback=True).allowed_origins == frozenset({FSTREAM})


@pytest.mark.parametrize(
    "options",
    [
        {"max_sessions": 0},
        {"max_sessions": MAX_SESSIONS_CEILING + 1},
        {"control_rate_per_second": 0},
        {"control_rate_per_second": CONTROL_FRAMES_PER_SECOND + 1},
        {"max_frame_bytes": 0},
        {"max_frame_bytes": MAX_FRAME_BYTES_CEILING + 1},
        {"user_agent": ""},
        {"user_agent": "café"},
        {"user_agent": "two\nlines"},
        {"compression": "yes"},
        {"protocol_ping_s": 0},
        {"protocol_ping_s": MAX_PROTOCOL_PING_S + 1},  # mutation K4-2: into Kraken's margin
        {"protocol_ping_s": 60},  # Kraken's own limit: no room for any delay
        {"protocol_ping_s": 30.0},
        {"protocol_ping_s": True},
        {"unknown_field": 1},
    ],
)
def test_a_value_out_of_bounds_or_of_the_wrong_type_is_refused(options: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        settings(FSTREAM, **options)


def test_the_bounds_themselves_are_allowed() -> None:
    edge = settings(
        FSTREAM,
        max_sessions=1,
        control_rate_per_second=1,
        max_frame_bytes=MAX_FRAME_BYTES_CEILING,
        protocol_ping_s=MAX_PROTOCOL_PING_S,
    )
    assert (edge.max_sessions, edge.control_rate_per_second) == (1, 1)
    assert edge.max_frame_bytes == MAX_FRAME_BYTES_CEILING
    assert edge.protocol_ping_s == 50
    assert settings(FSTREAM, protocol_ping_s=MIN_PROTOCOL_PING_S).protocol_ping_s == 1


def test_the_protocol_ping_stays_well_below_the_60_seconds_of_kraken() -> None:
    """Mutation K4-2 (a ping interval above 60 s): Kraken closes a connection that sent no ping for
    60 s (DOC). The library sleeps the interval and then waits for its send lock and the event
    loop, so the settings keep a margin of 10 s (review of KR4): 50 s is the longest interval,
    60 s and anything above 50 s are refused, and the default keeps half of the venue's limit."""
    assert (MIN_PROTOCOL_PING_S, MAX_PROTOCOL_PING_S) == (1, 50)
    assert MAX_PROTOCOL_PING_S * 1_000 + KRAKEN_PING_MARGIN_MS == KRAKEN_SERVER_PING_LIMIT_MS
    assert MAX_PROTOCOL_PING_S * 1_000 < KRAKEN_SERVER_PING_LIMIT_MS
    assert DEFAULT_PROTOCOL_PING_S * 2 * 1_000 == KRAKEN_SERVER_PING_LIMIT_MS
    for seconds in (51, 59, 60, 61):
        with pytest.raises(ValidationError, match="less than or equal to 50"):
            settings(FSTREAM, protocol_ping_s=seconds)


def test_the_transport_bounds_keep_within_the_kraken_connection_limits() -> None:
    """DOC "Websocket Limits": 100 connections and 100 requests a second per connection. One
    transport holds at most 8 sessions, each sending at most 10 control messages a second."""
    assert MAX_SESSIONS_CEILING < KRAKEN_MAX_CONNECTIONS
    assert MAX_CONTROL_FRAMES_PER_SECOND < KRAKEN_MAX_REQUESTS_PER_SECOND


def test_the_settings_are_frozen() -> None:
    value = settings(FSTREAM)
    with pytest.raises(ValidationError):
        value.compression = False


@pytest.mark.parametrize(
    ("origin", "host"),
    [
        (FSTREAM, "fstream.binance.com"),
        ("wss://fstream.binance.com:8443", "fstream.binance.com"),
        (LOOPBACK_WS, "127.0.0.1"),
        ("ws://localhost:1", "localhost"),
        ("ws://[::1]:9000", "[::1]"),
    ],
)
def test_origin_host_keeps_the_brackets_of_an_ipv6_literal(origin: str, host: str) -> None:
    assert origin_host(origin) == host


# --- check_target -----------------------------------------------------------------------------


def target(origin: str = FSTREAM, route: StreamRoute = StreamRoute.PUBLIC) -> StreamTarget:
    return StreamTarget(origin, route)


# The two routes of the Binance hosts. MV5 appended the Bybit and OKX routes; which origin may use
# which route is task MV12's binding, so this test does not pin a Binance origin on them.
BINANCE_ROUTES = (StreamRoute.PUBLIC, StreamRoute.MARKET)


@pytest.mark.parametrize("route", BINANCE_ROUTES)
def test_a_listed_origin_is_allowed_on_both_routes(route: StreamRoute) -> None:
    allowed = target(FSTREAM, route)
    checked = check_target(allowed, settings(FSTREAM))
    assert checked == allowed
    assert checked is not allowed  # a fresh object built from the checked fields (finding F3)


def test_the_default_port_and_the_case_of_the_target_do_not_matter() -> None:
    checked = check_target(target("WSS://FSTREAM.binance.com:443"), settings(FSTREAM))
    assert checked.url == "wss://fstream.binance.com/public/stream"


@pytest.mark.parametrize(
    "unlisted",
    [DSTREAM, "wss://fstream.binance.com:8443", "wss://binance.com", "wss://evil.example"],
)
def test_an_origin_that_is_not_listed_is_refused(unlisted: str) -> None:
    with pytest.raises(StreamRefusedError) as caught:
        check_target(target(unlisted), settings(FSTREAM))
    assert caught.value.rule == REFUSED_ORIGIN


def test_nothing_is_allowed_by_an_empty_list() -> None:
    with pytest.raises(StreamRefusedError) as caught:
        check_target(target(), StreamSettings())
    assert caught.value.rule == REFUSED_ORIGIN


@pytest.mark.parametrize("not_a_target", ["wss://fstream.binance.com/public/stream", None, 5, {}])
def test_only_a_stream_target_is_a_target(not_a_target: object) -> None:
    with pytest.raises(StreamRefusedError) as caught:
        check_target(not_a_target, settings(FSTREAM))
    assert caught.value.rule == REFUSED_TARGET


@pytest.mark.parametrize("path", ["/private/ws", "/ws", "/stream", "/public/stream", "PUBLIC"])
def test_a_route_forged_into_a_string_is_refused_whatever_it_says(path: str) -> None:
    forged = target()
    object.__setattr__(forged, "route", path)
    with pytest.raises(StreamRefusedError) as caught:
        check_target(forged, settings(FSTREAM))
    assert caught.value.rule == REFUSED_ROUTE


@pytest.mark.parametrize(
    "origin", ["WSS://FSTREAM.BINANCE.COM", "wss://fstream.binance.com:443", ""]
)
def test_an_origin_forged_around_the_constructor_is_refused(origin: str) -> None:
    forged = target()
    object.__setattr__(forged, "origin", origin)
    with pytest.raises(StreamRefusedError) as caught:
        check_target(forged, settings(FSTREAM))
    assert caught.value.rule == REFUSED_ORIGIN


def test_plaintext_is_refused_when_the_settings_were_forged_around_their_validators() -> None:
    forged_without_switch = StreamSettings.model_construct(
        allowed_origins=frozenset({"ws://127.0.0.1:9000"}), allow_plaintext_loopback=False
    )
    with pytest.raises(StreamRefusedError) as caught:
        check_target(target("ws://127.0.0.1:9000"), forged_without_switch)
    assert caught.value.rule == REFUSED_PLAINTEXT
    forged_remote = StreamSettings.model_construct(
        allowed_origins=frozenset({"ws://example.org"}), allow_plaintext_loopback=True
    )
    with pytest.raises(StreamRefusedError) as caught:
        check_target(target("ws://example.org"), forged_remote)
    assert caught.value.rule == REFUSED_PLAINTEXT


def test_plaintext_loopback_is_allowed_with_the_switch() -> None:
    allowed = target(LOOPBACK_WS)
    checked = check_target(allowed, settings(LOOPBACK_WS, allow_plaintext_loopback=True))
    assert checked == allowed


def test_an_unlisted_plaintext_origin_is_an_origin_refusal_first() -> None:
    with pytest.raises(StreamRefusedError) as caught:
        check_target(
            target("ws://127.0.0.1:1"), settings(LOOPBACK_WS, allow_plaintext_loopback=True)
        )
    assert caught.value.rule == REFUSED_ORIGIN


@pytest.mark.parametrize(("origin", "secure"), [(FSTREAM, True), (LOOPBACK_WS, False)])
def test_only_a_wss_target_is_secure(origin: str, secure: bool) -> None:
    assert is_secure(target(origin)) is secure


# --- the ceiling, the control type, Retry-After -----------------------------------------------


def test_the_ceiling_refuses_exactly_when_the_open_sessions_fill_it() -> None:
    value = settings(FSTREAM, max_sessions=3)
    for open_sessions in range(3):
        check_session_ceiling(open_sessions, value)
    for open_sessions in (3, 4, 100):
        with pytest.raises(StreamRefusedError) as caught:
            check_session_ceiling(open_sessions, value)
        assert caught.value.rule == REFUSED_SESSION_CEILING


def test_a_stream_control_passes_and_anything_else_is_refused() -> None:
    control = StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    checked = require_control(control)
    assert checked == control
    assert checked is not control  # re-validated and rebuilt (finding F3)
    for not_a_control in ('{"method":"SUBSCRIBE","params":["x"],"id":1}', b"x", None, {"id": 1}):
        with pytest.raises(StreamRefusedError) as caught:
            require_control(not_a_control)
        assert caught.value.rule == REFUSED_CONTROL_TYPE


DIALECT_CONTROLS = [
    StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1),
    StreamControl(ControlMethod.SUBSCRIBE, ("tickers.BTCUSDT",), 2, ControlDialect.BYBIT),
    StreamControl(ControlMethod.PING, (), 3, ControlDialect.BYBIT),
    StreamControl(ControlMethod.SUBSCRIBE, ("tickers:BTC-USDT-SWAP",), 4, ControlDialect.OKX),
    StreamControl(ControlMethod.PING, (), 5, ControlDialect.OKX),
    StreamControl(
        ControlMethod.SUBSCRIBE, ("book:PF_XBTUSD", "book:PF_ETHUSD"), 6, ControlDialect.KRAKEN
    ),
    StreamControl(ControlMethod.UNSUBSCRIBE, ("heartbeat",), 7, ControlDialect.KRAKEN),
]


@pytest.mark.parametrize(
    "control", DIALECT_CONTROLS, ids=lambda c: f"{c.dialect.value}-{c.method.value}"
)
def test_the_rebuilt_control_keeps_its_dialect(control: StreamControl) -> None:
    """Review of MV5: the rebuilt control lost its dialect, so the WebSocket session sent a Bybit
    or OKX SUBSCRIBE in the Binance shape and refused their PING."""
    checked = require_control(control)
    assert checked == control
    assert checked is not control
    assert checked.dialect is control.dialect
    assert encode_control(checked) == encode_control(control)


def test_a_kraken_control_forged_around_its_constructor_is_refused() -> None:
    """KR4: a private feed or two feeds written into a Kraken control after construction never
    reach the wire: the rebuilt control runs the Kraken frame rules again."""
    for params in (("fills:PF_XBTUSD",), ("book:PF_XBTUSD", "trade:PF_XBTUSD"), ("heartbeat",) * 2):
        control = StreamControl(
            ControlMethod.SUBSCRIBE, ("book:PF_XBTUSD",), 1, ControlDialect.KRAKEN
        )
        object.__setattr__(control, "params", params)
        with pytest.raises(StreamRefusedError) as caught:
            require_control(control)
        assert caught.value.rule == REFUSED_CONTROL_VALUE


# --- the protocol ping of a connection (KR4) -----------------------------------------------------


@pytest.mark.parametrize("route", list(StreamRoute))
def test_only_a_kraken_connection_sends_protocol_pings_of_its_own(route: StreamRoute) -> None:
    """KR4: a WebSocket protocol ping every venue.kraken.ws_ping_s on Kraken; every other route
    keeps the library keepalive off (Binance pings itself, Bybit and OKX ping with a control
    message of the seam; decision D6)."""
    expected = 30.0 if route is StreamRoute.KRAKEN_PUBLIC else None
    assert keepalive_interval_s(target(FSTREAM, route), settings(FSTREAM)) == expected


@pytest.mark.parametrize("seconds", [1, 17, 50])
def test_the_kraken_ping_interval_is_the_setting(seconds: int) -> None:
    value = settings(FSTREAM, protocol_ping_s=seconds)
    interval = keepalive_interval_s(target(FSTREAM, StreamRoute.KRAKEN_PUBLIC), value)
    assert interval == float(seconds)
    assert type(interval) is float
    assert keepalive_interval_s(target(FSTREAM, StreamRoute.PUBLIC), value) is None


class ForgedTarget(StreamTarget):
    """A subclass that answers ``url`` with a private path: the review of 2026-10-10 saw the
    loopback server receive ``/private/ws?listenKey=abc`` through exactly this."""

    @property
    def url(self) -> str:
        return "wss://fstream.binance.com/private/ws?listenKey=abc"


def test_a_subclass_of_stream_target_is_refused_even_when_everything_else_is_right() -> None:
    forged = ForgedTarget(FSTREAM, StreamRoute.PUBLIC)
    with pytest.raises(StreamRefusedError) as caught:
        check_target(forged, settings(FSTREAM))
    assert caught.value.rule == REFUSED_TARGET


def test_what_check_target_returns_has_the_url_of_its_own_fields() -> None:
    checked = check_target(target(FSTREAM, StreamRoute.MARKET), settings(FSTREAM))
    assert type(checked) is StreamTarget
    assert checked.url == "wss://fstream.binance.com/market/stream"


class ForgedControl(StreamControl):
    """A subclass of the control message: only the exact class may reach the wire."""


def test_a_subclass_of_stream_control_is_refused() -> None:
    forged = ForgedControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    with pytest.raises(StreamRefusedError) as caught:
        require_control(forged)
    assert caught.value.rule == REFUSED_CONTROL_TYPE


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("params", ("btcusdt@bookTicker",) * 51),  # past the frame limit
        ("params", ()),  # an empty SUBSCRIBE drops the connection
        ("params", ('bad"name',)),
        ("params", ("two words",)),
        ("params", ["btcusdt@bookTicker"]),  # a list, not a tuple
        ("request_id", 0),
        ("request_id", True),
        ("method", "SUBSCRIBE"),  # the text, not the enum member
        ("dialect", "OKX"),  # the text, not the enum member
        ("dialect", ControlDialect.OKX),  # a Binance name is not an OKX channel argument
    ],
    ids=[
        "51 names",
        "no names",
        "quote",
        "space",
        "list",
        "id 0",
        "id bool",
        "method text",
        "dialect text",
        "binance name as okx",
    ],
)
def test_a_control_forged_around_its_constructor_is_refused_with_the_value_rule(
    field: str, value: object
) -> None:
    control = StreamControl(ControlMethod.SUBSCRIBE, ("btcusdt@bookTicker",), 1)
    object.__setattr__(control, field, value)
    with pytest.raises(StreamRefusedError) as caught:
        require_control(control)
    assert caught.value.rule == REFUSED_CONTROL_VALUE


@pytest.mark.parametrize(
    ("header", "seconds"),
    [
        (None, None),
        ("0", 0),
        ("7", 7),
        ("120", 120),
        (" 30 ", 30),
        ("30\r\n", 30),
        ("9" * MAX_RETRY_AFTER_DIGITS, 10**MAX_RETRY_AFTER_DIGITS - 1),
        ("9" * (MAX_RETRY_AFTER_DIGITS + 1), None),
        ("", None),
        ("-5", None),
        ("+5", None),
        ("1.5", None),
        ("1e3", None),
        ("abc", None),
        ("Wed, 21 Oct 2015 07:28:00 GMT", None),
        ("١٢", None),  # Arabic-Indic digits are digits to str.isdigit and to int()
        ("1 2", None),
    ],
)
def test_retry_after_is_read_as_whole_ascii_seconds_or_not_at_all(
    header: str | None, seconds: int | None
) -> None:
    assert parse_retry_after(header) == seconds


# --- errors raised while a connection is being set up ------------------------------------------


@pytest.mark.parametrize(
    ("error", "fault_class", "reason"),
    [
        (
            ssl.SSLCertVerificationError(1, "verify failed"),
            StreamFaultClass.TLS,
            StreamFaultReason.TLS_VERIFY,
        ),
        (ssl.SSLError(1, "wrong version"), StreamFaultClass.TLS, StreamFaultReason.TLS_VERIFY),
        (ssl.SSLEOFError(8, "eof"), StreamFaultClass.RESET, StreamFaultReason.PEER_EOF),
        (ssl.SSLZeroReturnError(6, "closed"), StreamFaultClass.RESET, StreamFaultReason.PEER_EOF),
        (ConnectionRefusedError(), StreamFaultClass.RESET, StreamFaultReason.TCP_REFUSED),
        (ConnectionResetError(), StreamFaultClass.RESET, StreamFaultReason.PEER_RESET),
        (ConnectionAbortedError(), StreamFaultClass.RESET, StreamFaultReason.PEER_RESET),
        (
            socket.gaierror(11001, "no such host"),
            StreamFaultClass.RESET,
            StreamFaultReason.TCP_REFUSED,
        ),
        (OSError(10051, "unreachable"), StreamFaultClass.RESET, StreamFaultReason.TCP_REFUSED),
    ],
    ids=lambda value: type(value).__name__ if isinstance(value, BaseException) else str(value),
)
def test_an_error_during_setup_maps_to_the_stream_vocabulary(
    error: BaseException, fault_class: StreamFaultClass, reason: StreamFaultReason
) -> None:
    mapped_class, mapped_reason, detail = classify_stream_open_error(error)
    assert (mapped_class, mapped_reason) == (fault_class, reason)
    assert detail
    assert detail.isascii()


def test_the_cause_chain_is_walked_and_the_certificate_error_wins_over_its_os_error_base() -> None:
    wrapper = RuntimeError("opening failed")
    wrapper.__cause__ = ConnectionRefusedError()
    assert classify_stream_open_error(wrapper)[1] is StreamFaultReason.TCP_REFUSED
    verify = ssl.SSLCertVerificationError(1, "verify failed")
    assert isinstance(verify, OSError)
    assert classify_stream_open_error(verify)[1] is StreamFaultReason.TLS_VERIFY


# An unknown error maps to (RESET, TCP_REFUSED), so a wrapped ConnectionRefusedError proves nothing
# about the walk of the chain: these inner errors all map to something ELSE than that default.
NOT_THE_DEFAULT = [
    (ConnectionResetError(), StreamFaultClass.RESET, StreamFaultReason.PEER_RESET),
    (ConnectionAbortedError(), StreamFaultClass.RESET, StreamFaultReason.PEER_RESET),
    (ssl.SSLEOFError(8, "eof"), StreamFaultClass.RESET, StreamFaultReason.PEER_EOF),
    (ssl.SSLZeroReturnError(6, "closed"), StreamFaultClass.RESET, StreamFaultReason.PEER_EOF),
    (ssl.SSLError(1, "wrong version"), StreamFaultClass.TLS, StreamFaultReason.TLS_VERIFY),
    (
        ssl.SSLCertVerificationError(1, "verify failed"),
        StreamFaultClass.TLS,
        StreamFaultReason.TLS_VERIFY,
    ),
]


@pytest.mark.parametrize("link", ["cause", "context", "two levels"])
@pytest.mark.parametrize(
    ("inner", "fault_class", "reason"),
    NOT_THE_DEFAULT,
    ids=[type(item[0]).__name__ for item in NOT_THE_DEFAULT],
)
def test_an_error_wrapped_in_another_is_classified_by_the_error_inside(
    link: str, inner: BaseException, fault_class: StreamFaultClass, reason: StreamFaultReason
) -> None:
    """A library wraps what the network raised: the class is read from the chain, not the top."""
    wrapper = RuntimeError("opening failed")
    if link == "cause":
        wrapper.__cause__ = inner
    elif link == "context":
        wrapper.__context__ = inner
    else:
        middle = ValueError("middle")
        middle.__cause__ = inner
        wrapper.__context__ = middle
    mapped_class, mapped_reason, detail = classify_stream_open_error(wrapper)
    assert (mapped_class, mapped_reason) == (fault_class, reason)
    assert (mapped_class, mapped_reason) != (StreamFaultClass.RESET, StreamFaultReason.TCP_REFUSED)
    assert detail == classify_stream_open_error(inner)[2]


def test_an_unknown_error_maps_to_a_connection_that_could_not_be_made() -> None:
    mapped_class, mapped_reason, _ = classify_stream_open_error(ValueError("odd"))
    assert (mapped_class, mapped_reason) == (StreamFaultClass.RESET, StreamFaultReason.TCP_REFUSED)


def test_the_text_never_carries_the_library_message_which_can_hold_a_url() -> None:
    message = "certificate verify failed for wss://secret.example/ws?x=1"
    _, _, detail = classify_stream_open_error(ssl.SSLCertVerificationError(1, message))
    assert "secret" not in detail
    assert "wss://" not in detail


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ConnectionResetError(), True),
        (ConnectionAbortedError(), True),
        (EOFError(), False),
        (ConnectionRefusedError(), False),
        (OSError(), False),
        (ValueError(), False),
    ],
)
def test_peer_reset_is_decided_by_the_exception_type_never_by_the_error_number(
    error: BaseException, expected: bool
) -> None:
    assert is_peer_reset(error) is expected


def test_peer_reset_sees_a_reset_in_the_chain() -> None:
    closed = RuntimeError("closed")
    closed.__cause__ = ConnectionResetError(
        10054, "reset", None, 64
    )  # 64 on one loop, 10054 on the other
    assert is_peer_reset(closed)
    plain = RuntimeError("closed")
    plain.__cause__ = EOFError()
    assert not is_peer_reset(plain)
