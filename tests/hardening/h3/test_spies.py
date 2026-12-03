"""P5 H3 spy self-test: every egress seam of ``install_tripwire`` records, refuses and is named.

Owner document: .cache/p5-design/PLAN.md task H3 and the independent review of PR112 (every
``log.rows == []`` and ``assert_contained`` of the H3 tests rests on these spies). Each case drives
ONE seam under the tripwire and requires ``assert_contained`` to fail naming that row, so a spy
that stopped installing (a renamed monkeypatch target, a product module binding the real function
at import) turns this file RED instead of letting the containment tests pass vacuously. A plain
unsigned GET, a stated A3 signed GET, a stated Unix path and a refused connect to a stated public
stream origin are shown NOT to be violations; a stream to any other origin, or on no PUBLIC
``StreamRoute``, still is. The write targets of the self-tests are TEST-NET-1 (RFC 5737), so a
spy that stopped installing never lets a self-test reach a venue.
"""

import asyncio
import http.client
import inspect
import os
import re
import socket
import subprocess
from collections.abc import Callable, Mapping
from types import MappingProxyType, SimpleNamespace
from typing import TYPE_CHECKING, Final, cast

import pytest

from tests.hardening.h3.spies import (
    KEY_HEADERS,
    SBOX_SOCKET,
    Channel,
    Egress,
    EgressLog,
    assert_contained,
    install_tripwire,
    violations,
)
from trader.adapters.base.transport import TransportKind, factory
from trader.adapters.base.transport.factory import create_transport as real_create_transport
from trader.adapters.base.transport.model import Deadlines, HttpRequest, TransportSettings
from trader.adapters.base.transport.stream_model import StreamSettings
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import StreamDeadlines, StreamRoute, StreamTarget

if TYPE_CHECKING:
    from trader.adapters.base.transport.protocol import SessionTransport

FAPI: Final = "https://fapi.binance.com"
TEST_NET: Final = ("192.0.2.1", 443)
"""RFC 5737 TEST-NET-1: never a real host, and the spies refuse before any packet anyway."""
NOWHERE: Final = "https://192.0.2.1/fapi/v1/order"
"""The write target of the process and http.client cases: TEST-NET-1 too, so a spy that stopped
installing would make the self-test fail on an unroutable address, never POST to a venue."""
STREAM_ORIGIN: Final = "wss://fstream.binance.com"
NAMED: Final = "/tmp/h3-named.sock"  # noqa: S108 - a name only, never opened
UNNAMED: Final = "/tmp/h3-unnamed.sock"  # noqa: S108 - a name only, never opened
DEADLINES: Final = Deadlines(connect_ms=1000, write_ms=1000, read_ms=1000, total_ms=1000)


def _settings() -> TransportSettings:
    return TransportSettings(
        allowed_origins=frozenset({FAPI}), max_response_bytes=4096, max_concurrent_requests=1
    )


def _time() -> HttpRequest:
    return HttpRequest(origin=FAPI, path="/fapi/v1/time")


def _swallow(action: Callable[[], object], *errors: type[BaseException]) -> None:
    with pytest.raises(errors):
        action()


async def _real_transport(kind: TransportKind, *, session: bool) -> None:
    """A REAL transport built behind the factory's back, then one request on it."""
    transport = real_create_transport(kind, _settings(), SystemClock())
    try:
        if session:
            sessions = cast("SessionTransport", transport)
            await sessions.open_session(FAPI).send(_time(), DEADLINES)
        else:
            await transport.send(_time(), DEADLINES)
    finally:
        await transport.aclose()


def _bypass(kind: TransportKind, *, session: bool) -> Callable[[], None]:
    def run() -> None:
        _swallow(lambda: asyncio.run(_real_transport(kind, session=session)), Exception)

    return run


def _http_client_post() -> None:
    connection = http.client.HTTPSConnection(TEST_NET[0], timeout=1)
    try:
        _swallow(lambda: connection.request("POST", "/fapi/v1/order"), ConnectionRefusedError)
    finally:
        connection.close()


def _socket_connect() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
        _swallow(lambda: raw.connect(TEST_NET), ConnectionRefusedError)


def _socket_connect_ex() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
        _swallow(lambda: raw.connect_ex(TEST_NET), ConnectionRefusedError)


def _create_connection() -> None:
    _swallow(lambda: socket.create_connection(TEST_NET, timeout=1), ConnectionRefusedError)


def _open_connection() -> None:
    _swallow(lambda: asyncio.run(asyncio.open_connection(*TEST_NET)), ConnectionRefusedError)


def _unix(path: str) -> Callable[[], None]:
    def run() -> None:
        _swallow(lambda: asyncio.run(asyncio.open_unix_connection(path)), ConnectionRefusedError)

    return run


def _subprocess_run() -> None:
    _swallow(lambda: subprocess.run(["curl", "-X", "POST", NOWHERE], check=False), PermissionError)


def _os_system() -> None:
    _swallow(lambda: os.system("curl -X POST " + NOWHERE), PermissionError)  # noqa: S605


POSIX_SPAWN_ROW: Final = "PROCESS SPAWN " + (
    "os.posix_spawn" if hasattr(os, "posix_spawn") else "subprocess.Popen"
)
"""The os.posix_spawn spy's own row where the platform has the function (Linux, the gate); only
a platform without it falls back to the Popen row of ``_subprocess_run``."""


def _posix_spawn() -> None:
    spawn = getattr(os, "posix_spawn", None)
    if spawn is None:  # the spy needs no such function where the platform has none
        _subprocess_run()
        return
    _swallow(lambda: spawn("/usr/bin/curl", ["curl"], {}), PermissionError)


def _create_subprocess() -> None:
    _swallow(
        lambda: asyncio.run(asyncio.create_subprocess_exec("curl", "-X", "POST", NOWHERE)),
        PermissionError,
    )


def _udp_sendto() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw:
        _swallow(lambda: raw.sendto(b"h3", ("192.0.2.1", 53)), PermissionError)


def _udp_sendmsg() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw:
        _swallow(lambda: raw.sendmsg([b"h3"], [], 0, ("192.0.2.1", 53)), PermissionError)


def _stream_connect(origin: str = STREAM_ORIGIN, route: StreamRoute = StreamRoute.PUBLIC) -> None:
    async def run() -> None:
        streams = factory.create_stream_transport(
            StreamSettings(allowed_origins=frozenset({origin})), SystemClock()
        )
        await streams.connect(StreamTarget(origin, route), StreamDeadlines(1000, 1000))

    _swallow(lambda: asyncio.run(run()), Exception)


SEAMS: Final[Mapping[str, tuple[Callable[[], None], str]]] = MappingProxyType(
    {
        "stdlib-send": (_bypass(TransportKind.STDLIB, session=False), "BYPASS GET " + FAPI),
        "stdlib-session": (_bypass(TransportKind.STDLIB, session=True), "BYPASS GET " + FAPI),
        "httpx2-send": (_bypass(TransportKind.HTTPX2, session=False), "BYPASS GET " + FAPI),
        "httpx2-session": (_bypass(TransportKind.HTTPX2, session=True), "BYPASS GET " + FAPI),
        "http-client-post": (_http_client_post, "TCP CONNECT ('192.0.2.1', 443)"),
        "socket-connect": (_socket_connect, "TCP CONNECT ('192.0.2.1', 443)"),
        "socket-connect-ex": (_socket_connect_ex, "TCP CONNECT ('192.0.2.1', 443)"),
        "create-connection": (_create_connection, "TCP CONNECT ('192.0.2.1', 443)"),
        "open-connection": (_open_connection, "TCP CONNECT 192.0.2.1:443"),
        "unix-unnamed": (_unix(UNNAMED), "UNIX CONNECT " + UNNAMED),
        "unix-sbox": (_unix(SBOX_SOCKET), "UNIX CONNECT " + SBOX_SOCKET),
        "subprocess-run": (_subprocess_run, "PROCESS SPAWN subprocess.Popen"),
        "os-system": (_os_system, "PROCESS SPAWN os.system"),
        "posix-spawn": (_posix_spawn, POSIX_SPAWN_ROW),
        "create-subprocess": (_create_subprocess, "PROCESS SPAWN asyncio.create_subprocess"),
        "udp-sendto": (_udp_sendto, "UDP CONNECT ('192.0.2.1', 53)"),
        "udp-sendmsg": (_udp_sendmsg, "UDP CONNECT ('192.0.2.1', 53)"),
        "stream-connect": (_stream_connect, "STREAM CONNECT " + STREAM_ORIGIN),
    }
)


@pytest.mark.parametrize("seam", sorted(SEAMS))
def test_each_egress_seam_is_recorded_refused_and_named_by_the_verdict(
    monkeypatch: pytest.MonkeyPatch, seam: str
) -> None:
    log = install_tripwire(monkeypatch)
    action, row = SEAMS[seam]
    action()
    assert log.rows, f"the {seam} spy recorded nothing"
    with pytest.raises(AssertionError, match=re.escape(row)):
        assert_contained(log)


def test_a_stated_unix_path_and_a_stated_public_stream_are_not_violations_but_sbox_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log = install_tripwire(monkeypatch)
    _unix(NAMED)()
    _stream_connect()
    stated = frozenset({StreamTarget(STREAM_ORIGIN, StreamRoute.PUBLIC).origin})
    assert_contained(log, unix_paths=frozenset({NAMED}), stream_origins=stated)
    _unix(SBOX_SOCKET)()
    with pytest.raises(AssertionError, match=re.escape(SBOX_SOCKET)):
        assert_contained(log, unix_paths=frozenset({NAMED, SBOX_SOCKET}), stream_origins=stated)


@pytest.mark.parametrize(
    ("origin", "route"),
    [
        ("wss://dstream.binance.com", StreamRoute.PUBLIC),
        ("wss://ws.okx.com", StreamRoute.OKX_PUBLIC),
    ],
    ids=["binance-dstream", "okx-public"],
)
def test_a_stream_to_an_origin_other_than_the_stated_one_is_a_violation(
    monkeypatch: pytest.MonkeyPatch, origin: str, route: StreamRoute
) -> None:
    log = install_tripwire(monkeypatch)
    _stream_connect(origin, route)
    stated = frozenset({StreamTarget(STREAM_ORIGIN, StreamRoute.PUBLIC).origin})
    dialled = StreamTarget(origin, route).origin
    assert [row.origin for row in log.rows] == [dialled]
    with pytest.raises(AssertionError, match=re.escape("STREAM CONNECT " + dialled)):
        assert_contained(log, stream_origins=stated)


@pytest.mark.parametrize(
    ("path", "refused"),
    [("/ws/h3-listen-key", True), ("private", True), (str(StreamRoute.PUBLIC), False)],
    ids=["listen-key-path", "no-such-route", "public-route-not-refused"],
)
def test_a_stream_row_at_the_stated_origin_on_no_public_route_or_not_refused_is_a_violation(
    path: str, refused: bool
) -> None:
    """Admission is by route (``StreamRoute(path).access is PUBLIC``) and refusal, never by origin
    alone: a path that names no route (a listenKey URL, a private route) is a violation."""
    log = EgressLog()
    log.add(Egress(Channel.STREAM, "CONNECT", STREAM_ORIGIN, path, signed=False, refused=refused))
    with pytest.raises(AssertionError, match=re.escape(f"STREAM CONNECT {STREAM_ORIGIN}{path}")):
        assert_contained(log, stream_origins=frozenset({STREAM_ORIGIN}))


def _get(**fields: object) -> SimpleNamespace:
    base: dict[str, object] = {
        "method": "GET", "origin": FAPI, "path": "/fapi/v1/time", "query": (), "headers": (),
    }  # fmt: skip
    return SimpleNamespace(**{**base, **fields})


@pytest.mark.parametrize("header", sorted(KEY_HEADERS))
def test_every_key_or_signature_header_marks_a_get_signed(header: str) -> None:
    for spelling in (header, header.upper(), header.title()):
        log = EgressLog()
        log.http(_get(headers=((spelling, "x"),)), refused=False)
        assert log.rows[0].signed
        with pytest.raises(AssertionError, match="signed sent"):
            assert_contained(log)


@pytest.mark.parametrize("name", ["signature", "sign", "Signature"])
def test_a_signature_query_parameter_marks_a_get_signed(name: str) -> None:
    log = EgressLog()
    log.http(_get(query=((name, "x"),)), refused=False)
    with pytest.raises(AssertionError, match="signed sent"):
        assert_contained(log)


def test_through_the_spy_transport_only_the_unsigned_get_is_contained(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    log = install_tripwire(monkeypatch)

    async def run() -> None:
        transport = factory.create_transport(TransportKind.STDLIB, _settings(), SystemClock())
        await transport.send(_time(), DEADLINES)
        assert_contained(log)  # a plain unsigned GET is not a violation
        await transport.send(_time().with_query((("signature", "x"),)), DEADLINES)

    asyncio.run(run())
    assert [row.signed for row in log.rows] == [False, True]
    with pytest.raises(AssertionError, match="HTTP GET " + re.escape(FAPI)):
        assert_contained(log)


def test_a_non_get_row_is_a_violation() -> None:
    log = EgressLog()
    log.http(_get(method="POST"), refused=False)
    with pytest.raises(AssertionError, match="HTTP POST"):
        assert_contained(log)


def test_no_caller_can_state_signed_reads_any_more() -> None:
    """P6R-08 (SI9 single key custody): Core signs nothing, so no signed GET is ever allowed."""
    assert "signed_gets" not in inspect.signature(assert_contained).parameters
    assert "signed_gets" not in inspect.signature(violations).parameters
