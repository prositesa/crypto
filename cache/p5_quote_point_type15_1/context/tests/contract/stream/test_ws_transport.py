"""The WebSocket stream transport against loopback servers (Phase 3, task T3): suite, policy, wire.

``TestWebSocketTransport`` runs every test of the shared behavioural suite (suite.py) on the real
transport; the same class runs on the fake in test_fake_transport.py, so what one passes and the
other fails is a bug in one of them. The tests after it are what only the real transport can show
about the URL, the policy at the transport, the upgrade request, compression, TCP options, the
proxy environment, TLS and a refused or failed upgrade. How a live connection ends, closing, flow
control and logging are in test_ws_transport_live.py.

Every server is on 127.0.0.1; every scenario runs in a fresh event loop; a refused connect to a
closed port is never made (it would test the operating system: Linux refuses one on loopback in
0.03 to 0.16 ms, measured 2026-10-15; Windows took two seconds). Texts are SYNTHETIC.
"""

import asyncio
import socket
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from websockets.datastructures import Headers
from websockets.http11 import Response

from tests.contract.stream.loopback_kit import (
    LOOPBACK_DEADLINES,
    SHORT_CONNECT_DEADLINES,
    START_MONO_NS,
    START_UTC_NS,
    fault_of_connect,
    fault_of_receive,
    library_keepalive,
    library_limits,
    loopback,
    raw_socket,
    run,
    settings_for,
    subscribe,
    uses_tls,
)
from tests.contract.stream.scripted_server import (
    OP_TEXT,
    RawMode,
    RawWsServer,
    ScriptedWsServer,
    raw_frame,
    redirect_from,
    refusal,
)
from tests.contract.stream.suite import (
    StreamTransportSuite,
    StreamWorld,
)
from tests.contract.transport.tls_material import TlsMaterial
from trader.adapters.base.transport import StreamSettings, create_stream_transport
from trader.adapters.base.transport.constants import DEFAULT_USER_AGENT
from trader.adapters.base.transport.stream_model import DEFAULT_MAX_FRAME_BYTES
from trader.adapters.base.transport.stream_policy import (
    REFUSED_CONTROL_TYPE,
    REFUSED_CONTROL_VALUE,
    REFUSED_ROUTE,
    REFUSED_TARGET,
    REFUSED_TLS_CONTEXT,
)
from trader.adapters.base.transport.ws_transport import (
    MAX_QUEUE_HIGH,
    MAX_QUEUE_LOW,
    SETTLE_S,
    TCP_PROTOCOL_NUMBER,
    WebSocketStreamTransport,
)
from trader_domain.clock import ManualClock
from trader_domain.stream_seam import (
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    StreamClosedError,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
    StreamTransport,
)

INVALID_UTF8_PAYLOAD = b"\xff\xfe\xfa"
ONE_MIB = 1024 * 1024
TEN_MB = 10_000_000
PUBLIC_PATH = "/public/stream"
MARKET_PATH = "/market/stream"
OTHER_TRUSTED_NAMES = ("other_ca", "wrong_host")


class RealWorld(StreamWorld):
    """The suite's world on the real transport: a scripted server that never answers by itself."""

    def __init__(self) -> None:
        self._clock = ManualClock(START_UTC_NS, start_monotonic_ns=START_MONO_NS)
        self.server = ScriptedWsServer()
        self.elsewhere = ScriptedWsServer()
        self._transport: StreamTransport | None = None

    async def start(self) -> None:
        await self.server.start()
        await self.elsewhere.start()
        self._transport = create_stream_transport(settings_for(self.server.origin), self._clock)

    async def stop(self) -> None:
        await self.transport.aclose()
        await self.server.stop()
        await self.elsewhere.stop()

    @property
    def clock(self) -> ManualClock:
        return self._clock

    @property
    def transport(self) -> StreamTransport:
        assert self._transport is not None
        return self._transport

    @property
    def target(self) -> StreamTarget:
        return StreamTarget(self.server.origin, StreamRoute.PUBLIC)

    @property
    def unlisted_target(self) -> StreamTarget:
        return StreamTarget(self.elsewhere.origin, StreamRoute.PUBLIC)

    async def deliver_text(self, text: str) -> None:
        await self.server.latest.send_text(text)

    async def deliver_binary(self, data: bytes) -> None:
        await self.server.latest.send_binary(data)

    async def deliver_invalid_utf8_text(self) -> None:
        self.server.latest.write_raw(raw_frame(OP_TEXT, INVALID_UTF8_PAYLOAD))

    async def peer_close(self, code: int) -> None:
        await self.server.latest.close(code)

    async def peer_kill_tcp(self) -> None:
        self.server.latest.abort()

    async def received_controls(self, count: int) -> list[str]:
        return await self.server.latest.wait_received(count)

    async def hold_connects(self) -> None:
        self.server.hold_upgrades()

    async def wait_connect_held(self) -> None:
        await self.server.wait_requests(1)

    def accepted_connections(self) -> int:
        return len(self.server.peers)

    def unlisted_hits(self) -> int:
        return len(self.elsewhere.requests)


class TestWebSocketTransport(StreamTransportSuite):
    def make_world(self) -> StreamWorld:
        return RealWorld()


# --- the factory and the types ---------------------------------------------------------------


def test_the_factory_builds_the_websocket_transport_as_a_stream_transport() -> None:
    async def scenario() -> None:
        transport = create_stream_transport(settings_for("ws://127.0.0.1:1"), ManualClock(0))
        assert isinstance(transport, WebSocketStreamTransport)
        as_protocol: StreamTransport = transport
        await as_protocol.aclose()

    run(scenario())


def test_an_empty_allow_list_refuses_every_connect_before_any_io() -> None:
    async def scenario() -> None:
        server = ScriptedWsServer()
        await server.start()
        transport = WebSocketStreamTransport(StreamSettings(), ManualClock(0))
        try:
            with pytest.raises(StreamRefusedError) as caught:
                await transport.connect(
                    StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES
                )
            assert caught.value.rule == REFUSED_ORIGIN
            assert server.requests == []
        finally:
            await transport.aclose()
            await server.stop()

    run(scenario())


# --- the URL, the route and the policy at the transport ---------------------------------------


@pytest.mark.parametrize(
    ("route", "path"),
    [(StreamRoute.PUBLIC, PUBLIC_PATH), (StreamRoute.MARKET, MARKET_PATH)],
)
def test_the_url_is_the_origin_plus_the_route_path_and_nothing_else(
    route: StreamRoute, path: str
) -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            await kit.connect(route)
            [request] = kit.server.requests
            assert request.path == path
            assert "?" not in request.path

    run(scenario())


def test_a_route_forged_into_a_string_is_refused_before_any_io() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            target = StreamTarget(kit.server.origin, StreamRoute.PUBLIC)
            object.__setattr__(target, "route", "/private/ws")
            with pytest.raises(StreamRefusedError) as caught:
                await kit.transport.connect(target, LOOPBACK_DEADLINES)
            assert caught.value.rule == REFUSED_ROUTE
            assert kit.server.requests == []

    run(scenario())


def test_the_session_ceiling_counts_open_sessions_and_a_closed_one_frees_its_place() -> None:
    async def scenario() -> None:
        async with loopback(max_sessions=2) as kit:
            first = await kit.connect()
            await kit.connect()
            with pytest.raises(StreamRefusedError) as caught:
                await kit.connect()
            assert caught.value.rule == REFUSED_SESSION_CEILING
            assert len(kit.server.requests) == 2  # the refused connect never reached the server
            await first.close()
            await kit.connect()
            assert len(kit.server.requests) == 3

    run(scenario())


def test_connects_that_are_under_way_count_against_the_ceiling() -> None:
    async def scenario() -> None:
        server = ScriptedWsServer(hold_upgrade=True, accept_after_hold=True)
        async with loopback(server, max_sessions=1) as kit:
            first = asyncio.create_task(kit.connect())
            await server.wait_requests(1)
            with pytest.raises(StreamRefusedError) as caught:
                await kit.connect()
            assert caught.value.rule == REFUSED_SESSION_CEILING
            server.release()
            session = await first
            assert session.frames_received == 0

    run(scenario())


def test_a_raw_text_is_not_a_control_message_and_nothing_reaches_the_wire() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            with pytest.raises(StreamRefusedError) as caught:
                await session.send_control('{"method":"SUBSCRIBE"}')  # type: ignore[arg-type]
            assert caught.value.rule == REFUSED_CONTROL_TYPE
            await session.send_control(subscribe("btcusdt@bookTicker", 1))
            received = await kit.server.latest.wait_received(1)
            assert received == ['{"method":"SUBSCRIBE","params":["btcusdt@bookTicker"],"id":1}']

    run(scenario())


def test_a_control_forged_around_its_constructor_never_reaches_the_wire() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            forged = subscribe("btcusdt@bookTicker", 1)
            object.__setattr__(forged, "params", ("btcusdt@bookTicker",) * 51)
            with pytest.raises(StreamRefusedError) as caught:
                await session.send_control(forged)
            assert caught.value.rule == REFUSED_CONTROL_VALUE
            await session.send_control(subscribe("ethusdt@bookTicker", 2))
            received = await kit.server.latest.wait_received(1)
            assert received == ['{"method":"SUBSCRIBE","params":["ethusdt@bookTicker"],"id":2}']

    run(scenario())


class PrivatePathTarget(StreamTarget):
    """A target whose ``url`` is a private stream path (the review attack of 2026-10-10)."""

    @property
    def url(self) -> str:
        return "ws://127.0.0.1:1/private/ws?listenKey=abc"


def test_a_target_subclass_that_overrides_the_url_never_reaches_any_server() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            forged = PrivatePathTarget(kit.server.origin, StreamRoute.PUBLIC)
            with pytest.raises(StreamRefusedError) as caught:
                await kit.transport.connect(forged, LOOPBACK_DEADLINES)
            assert caught.value.rule == REFUSED_TARGET
            assert kit.server.requests == []

    run(scenario())


def test_the_url_that_is_connected_is_the_origin_and_the_route_path_and_nothing_else() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            await kit.connect(StreamRoute.MARKET)
            [request] = kit.server.requests
            assert request.path == MARKET_PATH

    run(scenario())


@pytest.mark.parametrize(
    "forge",
    [
        lambda settings: settings.model_copy(update={"max_sessions": 100}),
        lambda settings: settings.model_copy(update={"control_rate_per_second": 100}),
        lambda settings: settings.model_copy(update={"max_frame_bytes": 10**12}),
        lambda settings: settings.model_copy(update={"user_agent": "bad\r\nheader: x"}),
        lambda _settings: StreamSettings.model_construct(
            allowed_origins=frozenset({"ws://example.org"}), allow_plaintext_loopback=True
        ),
    ],
    ids=["sessions 100", "control rate 100", "frame cap 10**12", "header injection", "remote ws"],
)
def test_settings_that_skipped_their_validators_are_refused_when_the_transport_is_made(
    forge: Any,
) -> None:
    """Review finding F4: ``model_copy(update=...)`` kept 100 sessions and 100 frames a second."""
    forged = forge(settings_for("wss://fstream.binance.com"))
    with pytest.raises(ValidationError):
        WebSocketStreamTransport(forged, ManualClock(0))


# --- what goes on the wire at the upgrade -----------------------------------------------------


def test_the_user_agent_is_the_setting_and_no_origin_cookie_or_credential_is_sent() -> None:
    async def scenario() -> None:
        async with loopback(user_agent="trader-test/9") as kit:
            await kit.connect()
            [request] = kit.server.requests
            assert request.headers["user-agent"] == "trader-test/9"
            assert not {"origin", "cookie", "authorization", "sec-websocket-protocol"} & set(
                request.headers
            )

    run(scenario())


def test_the_default_user_agent_is_the_project_name() -> None:
    async def scenario() -> None:
        async with loopback() as kit:
            await kit.connect()
            assert kit.server.requests[0].headers["user-agent"] == DEFAULT_USER_AGENT

    run(scenario())


@pytest.mark.parametrize("compression", [True, False])
def test_compression_is_offered_and_negotiated_only_when_the_settings_say_so(
    compression: bool,
) -> None:
    text = "a" * 2_000

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(compression=True), compression=compression) as kit:
            session = await kit.connect()
            [request] = kit.server.requests
            offered = "permessage-deflate" in request.headers.get("sec-websocket-extensions", "")
            assert offered is compression
            assert session.negotiated_compression is compression
            await kit.server.latest.send_text(text)
            frame = await session.receive()
            assert (frame.text, frame.size_bytes) == (text, len(text))  # the inflated size
            assert session.bytes_received == len(text)

    run(scenario())


@pytest.mark.parametrize(
    ("cap", "inflated"),
    [
        (64 * 1024, 500_000),  # between the cap and the library default of 1 MiB
        (DEFAULT_MAX_FRAME_BYTES, TEN_MB),  # the 10 MB bomb against the default cap
    ],
)
def test_a_compressed_bomb_is_rejected_at_the_frame_cap_as_frame_too_large(
    cap: int, inflated: int
) -> None:
    async def scenario() -> None:
        async with loopback(ScriptedWsServer(compression=True), max_frame_bytes=cap) as kit:
            session = await kit.connect()
            await kit.server.latest.send_text("0" * inflated)  # a few KB on the wire
            fault = await fault_of_receive(session)
            assert (fault.phase, fault.fault_class) == (
                StreamFaultPhase.LIVE,
                StreamFaultClass.PROTOCOL,
            )
            assert (fault.reason, fault.close_code) == (StreamFaultReason.FRAME_TOO_LARGE, 1009)
            assert (await fault_of_receive(session)).reason is StreamFaultReason.FRAME_TOO_LARGE
            with pytest.raises(StreamClosedError):
                await session.send_control(subscribe("btcusdt@bookTicker", 1))
            assert session.frames_received == 0

    run(scenario())


@pytest.mark.parametrize("compression", [True, False])
def test_a_message_larger_than_the_library_default_but_within_the_cap_is_accepted(
    compression: bool,
) -> None:
    text = "7" * (2 * ONE_MIB)  # the library default cap is 1 MiB; the setting here is 4 MiB

    async def scenario() -> None:
        async with loopback(
            ScriptedWsServer(compression=compression), max_frame_bytes=4 * ONE_MIB
        ) as kit:
            session = await kit.connect()
            await kit.server.latest.send_text(text)
            frame = await session.receive()
            assert frame.size_bytes == len(text)

    run(scenario())


def test_a_frame_that_announces_a_gigantic_length_is_rejected_before_it_is_read() -> None:
    async def scenario() -> None:
        async with loopback(max_frame_bytes=1_000) as kit:
            session = await kit.connect()
            kit.server.latest.write_raw(raw_frame(OP_TEXT, b"", length_override=2**40))
            fault = await fault_of_receive(session)
            assert (fault.reason, fault.close_code) == (StreamFaultReason.FRAME_TOO_LARGE, 1009)

    run(scenario())


def test_a_plain_message_over_the_cap_is_frame_too_large() -> None:
    async def scenario() -> None:
        async with loopback(max_frame_bytes=1_000) as kit:
            session = await kit.connect()
            await kit.server.latest.send_text("x" * 5_000)
            assert (await fault_of_receive(session)).reason is StreamFaultReason.FRAME_TOO_LARGE

    run(scenario())


def test_tcp_nodelay_is_on_when_the_host_is_a_name(monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        resolve = loop.getaddrinfo

        async def ipv4_with_the_asked_protocol(*args: Any, **kwargs: Any) -> Any:
            # Two changes to the real answer. ``localhost`` answers ::1 first, which nobody serves,
            # and the addresses of a name are tried in turn (never raced, see
            # test_ws_transport_cancel.py): ::1 is dropped so the test does not depend on IPv6 in
            # the runner (Linux refuses it in about 0.3 ms; Windows needed 2 s). And the protocol
            # number is the one the caller asked for, 0 if it asked for none, as the Windows
            # resolver answered: glibc answers 6 either way (measured 2026-10-15), which would hide
            # a transport that no longer asks for TCP, and asyncio sets TCP_NODELAY only for 6.
            found = await resolve(*args, **kwargs)
            asked = kwargs.get("proto", 0)
            ipv4 = [info for info in found if info[0] == socket.AF_INET] or found
            return [(family, kind, asked, name, address) for family, kind, _, name, address in ipv4]

        monkeypatch.setattr(loop, "getaddrinfo", ipv4_with_the_asked_protocol)
        server = ScriptedWsServer()
        await server.start()
        origin = f"ws://localhost:{server.port}"  # a name, so the resolver's answer is used
        async with loopback(server, origin=origin, start=False) as kit:
            session = await kit.connect(origin=origin)
            sock = raw_socket(session)
            assert sock is not None
            assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY) == 1

    run(scenario())


def test_the_queue_marks_and_the_connect_constants_are_the_documented_numbers() -> None:
    assert (MAX_QUEUE_HIGH, MAX_QUEUE_LOW) == (64, 16)
    assert TCP_PROTOCOL_NUMBER == 6  # IANA protocol number of TCP (asyncio sets TCP_NODELAY)
    assert SETTLE_S == 1.0


def test_the_library_keepalive_is_off_and_the_queue_and_size_limits_are_ours() -> None:
    """The library would close with 1011 when OUR consumer is slow (decision D6)."""

    async def scenario() -> None:
        async with loopback(max_frame_bytes=123_456) as kit:
            session = await kit.connect()
            assert library_keepalive(session) == (None, None, False)
            assert library_limits(session) == (123_456, (64, 16))  # the numbers, not the names

    run(scenario())


def test_a_proxy_in_the_environment_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "WSS_PROXY", "WS_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")  # a closed port: a proxy would be refused
        monkeypatch.setenv(name.lower(), "http://127.0.0.1:1")

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            await kit.server.latest.send_text("direct")
            assert (await session.receive()).text == "direct"

    run(scenario())


# --- TLS ---------------------------------------------------------------------------------------


def test_wss_with_the_project_ca_connects_and_carries_frames(
    tls_materials: dict[str, TlsMaterial],
) -> None:
    good = tls_materials["good"]

    async def scenario() -> None:
        server = ScriptedWsServer(tls=good)
        async with loopback(server, trust_anchor_file=good.ca_file) as kit:
            assert kit.server.origin.startswith("wss://")
            session = await kit.connect()
            await kit.server.latest.send_text("secure")
            assert (await session.receive()).text == "secure"
            assert uses_tls(session)

    run(scenario())


@pytest.mark.parametrize("certificate", OTHER_TRUSTED_NAMES)
def test_an_untrusted_certificate_or_one_for_another_host_is_a_tls_fault(
    tls_materials: dict[str, TlsMaterial], certificate: str
) -> None:
    async def scenario() -> None:
        server = ScriptedWsServer(tls=tls_materials[certificate])
        async with loopback(server, trust_anchor_file=tls_materials["good"].ca_file) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.phase, fault.fault_class, fault.reason) == (
                StreamFaultPhase.CONNECT,
                StreamFaultClass.TLS,
                StreamFaultReason.TLS_VERIFY,
            )
            assert kit.server.peers == []

    run(scenario())


def test_a_plaintext_server_facing_a_tls_client_is_a_tls_fault(
    tls_materials: dict[str, TlsMaterial],
) -> None:
    raw = RawWsServer(RawMode.PLAINTEXT_ANSWER)
    raw.start()
    origin = f"wss://127.0.0.1:{raw.port}"
    trust = tls_materials["good"].ca_file

    async def scenario() -> StreamFault:
        async with loopback(ScriptedWsServer(), origin=origin, trust_anchor_file=trust) as kit:
            return await fault_of_connect(kit, origin=origin)

    fault = run(scenario())
    raw.join()
    assert (fault.phase, fault.fault_class, fault.reason) == (
        StreamFaultPhase.CONNECT,
        StreamFaultClass.TLS,
        StreamFaultReason.TLS_VERIFY,
    )


def test_an_unreadable_trust_anchor_is_refused_before_any_io(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-ca.pem"

    async def scenario() -> None:
        server = ScriptedWsServer()
        await server.start()
        origin = f"wss://127.0.0.1:{server.port}"
        transport = WebSocketStreamTransport(
            settings_for(origin, trust_anchor_file=missing), ManualClock(0)
        )
        try:
            with pytest.raises(StreamRefusedError) as caught:
                await transport.connect(
                    StreamTarget(origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES
                )
            assert caught.value.rule == REFUSED_TLS_CONTEXT
            assert server.requests == []
        finally:
            await transport.aclose()
            await server.stop()

    run(scenario())


# --- the upgrade is refused or fails ---------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "header", "expected_retry"),
    [
        (403, None, None),
        (418, "120", 120),
        (429, "30", 30),
        (429, "0", 0),  # a legal "retry at once": a typed fault with 0, not a ValueError
        (429, "Wed, 21 Oct 2015 07:28:00 GMT", None),
        (429, "-5", None),
        (500, None, None),
    ],
)
def test_a_refused_upgrade_is_http_status_with_the_status_and_the_retry_after_seconds(
    status: int, header: str | None, expected_retry: int | None
) -> None:
    headers = {} if header is None else {"Retry_After": header}

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(script=refusal(status, **headers))) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.phase, fault.fault_class, fault.reason) == (
                StreamFaultPhase.HANDSHAKE,
                StreamFaultClass.REFUSED,
                StreamFaultReason.HTTP_STATUS,
            )
            assert (fault.http_status, fault.retry_after_s) == (status, expected_retry)
            assert kit.server.peers == []
            assert len(kit.server.requests) == 1  # nothing was retried

    run(scenario())


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (300, StreamFaultReason.REDIRECT_REFUSED),
        (301, StreamFaultReason.REDIRECT_REFUSED),
        (399, StreamFaultReason.REDIRECT_REFUSED),
        (400, StreamFaultReason.HTTP_STATUS),
        (403, StreamFaultReason.HTTP_STATUS),
        (500, StreamFaultReason.HTTP_STATUS),
    ],
)
def test_the_redirect_range_is_exactly_300_to_399(status: int, reason: StreamFaultReason) -> None:
    """Mutants W37 and W38 of the A mutation sweep: 300 and 399 are redirects, 400 is not."""

    def answer(connection: Any, request: Any) -> Response:
        """Any status number, valid for the library or not (399 is no ``HTTPStatus``)."""
        del connection, request
        headers = Headers([("Content-Length", "2"), ("Content-Type", "text/plain")])
        return Response(status, "Test", headers, b"x\n")

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(script=answer)) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.reason, fault.http_status) == (reason, status)

    run(scenario())


def test_a_redirect_is_never_followed() -> None:
    async def scenario() -> None:
        script = redirect_from(PUBLIC_PATH, MARKET_PATH)
        async with loopback(ScriptedWsServer(script=script)) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.reason, fault.http_status) == (StreamFaultReason.REDIRECT_REFUSED, 301)
            assert fault.fault_class is StreamFaultClass.REFUSED
            assert [request.path for request in kit.server.requests] == [PUBLIC_PATH]
            assert kit.server.peers == []  # the target of the redirect was never asked

    run(scenario())


def test_an_upgrade_that_is_never_answered_ends_at_the_connect_deadline() -> None:
    async def scenario() -> None:
        async with loopback(ScriptedWsServer(hold_upgrade=True)) as kit:
            clock = asyncio.get_running_loop()
            started = clock.time()
            fault = await fault_of_connect(kit, deadlines=SHORT_CONNECT_DEADLINES)
            elapsed = clock.time() - started
            assert (fault.phase, fault.fault_class, fault.reason) == (
                StreamFaultPhase.CONNECT,
                StreamFaultClass.TIMEOUT,
                StreamFaultReason.OPEN_TIMEOUT,
            )
            assert 0.25 <= elapsed < 3.0

    run(scenario())


@pytest.mark.parametrize(
    ("mode", "reason", "fault_class"),
    [
        (RawMode.CLOSE_BEFORE_UPGRADE, StreamFaultReason.PEER_EOF, StreamFaultClass.RESET),
        (RawMode.GARBAGE_ANSWER, StreamFaultReason.PROTOCOL_ERROR, StreamFaultClass.PROTOCOL),
        (RawMode.BAD_ACCEPT, StreamFaultReason.PROTOCOL_ERROR, StreamFaultClass.PROTOCOL),
    ],
)
def test_a_broken_upgrade_answer_is_a_handshake_fault(
    mode: RawMode, reason: StreamFaultReason, fault_class: StreamFaultClass
) -> None:
    raw = RawWsServer(mode)
    raw.start()

    async def scenario() -> StreamFault:
        async with loopback(ScriptedWsServer(), origin=raw.origin) as kit:
            return await fault_of_connect(kit, origin=raw.origin)

    fault = run(scenario())
    raw.join()
    assert (fault.phase, fault.fault_class, fault.reason) == (
        StreamFaultPhase.HANDSHAKE,
        fault_class,
        reason,
    )
