"""HttpSession contract suite (ARCHITECTURE.md AR-D-06): a kept connection, still read-only, safe.

A session exists so that a clock probe can measure the request alone, without the DNS, TCP and TLS
set-up a fresh connection puts inside the round trip (BX-DC-10). What it must keep from the seam:
GET only, the origin allow-list, the same head except for ``Connection``, the same response checks,
no retry, and no connection that has seen trouble ever used again (a late answer to an earlier
request must never be read as the answer to a later one). Every test runs against ``httpx2`` and
against stdlib ``http.client`` (the ``harness`` fixture) on the loopback fault-injecting server; the
expected outcome of each case is written here and never derived from the implementation.
"""

import asyncio
import http.client
import json
import socket
import threading
from collections.abc import Awaitable, Callable
from typing import cast

import pytest

from tests.contract.transport.conftest import (
    Harness,
    deadlines,
    get,
    run,
    settings_for,
)
from tests.contract.transport.fake_server import (
    Behaviour,
    Conn,
    LoopbackServer,
    RecordedRequest,
    by_connection,
    close_when_idle,
    echo_head,
    http_response,
    keep_alive,
    read_then_close,
    respond,
    silence,
    slow_respond,
)
from tests.contract.transport.tls_material import TlsMaterial
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    HttpRequest,
    HttpResponse,
    HttpSession,
    RequestRefusedError,
    SessionTransport,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.base.transport.httpx2_transport import _Httpx2Session
from trader.adapters.base.transport.model import TransportSettings
from trader.adapters.base.transport.stdlib_transport import _is_clean, _StdlibSession

BOUNDED_WAIT_S = 5.0
PEER_GONE = {FaultReason.PEER_CLOSED, FaultReason.CONNECTION_RESET}


def body_is_target(request: RecordedRequest) -> bytes:
    """The answer says which target it answers: a stale answer is recognised by its body."""
    return request.target.encode("ascii")


def in_session[T](
    harness: Harness,
    server: LoopbackServer,
    scenario: Callable[[HttpSession], Awaitable[T]],
    *,
    settings: TransportSettings | None = None,
) -> T:
    """Run ``scenario`` with a session to ``server``; close the session and the transport."""

    async def go() -> T:
        transport = harness.transport(settings or settings_for(server.origin))
        assert isinstance(transport, SessionTransport)
        session = transport.open_session(server.origin)
        try:
            return await scenario(session)
        finally:
            await session.aclose()
            await transport.aclose()

    return run(go())


def with_query(server: LoopbackServer) -> HttpRequest:
    """A GET for ``/same?a=1`` on ``server``."""
    return HttpRequest(origin=server.origin, path="/same", query=(("a", "1"),))


def at(server: LoopbackServer, path: str) -> HttpRequest:
    """A GET for ``path`` on ``server``."""
    return get(server.origin, path)


# --- one connection ----------------------------------------------------------------------------


def test_requests_of_a_session_share_one_connection(harness: Harness) -> None:
    server = harness.server(keep_alive(body_is_target))

    async def scenario(session: HttpSession) -> list[bytes]:
        answers = [await session.send(at(server, f"/t{n}"), deadlines()) for n in range(4)]
        return [answer.body for answer in answers]

    assert in_session(harness, server, scenario) == [b"/t0", b"/t1", b"/t2", b"/t3"]
    assert server.connections == 1
    assert [request.connection for request in server.requests] == [1, 1, 1, 1]
    assert {request.method for request in server.requests} == {"GET"}


def test_opening_a_session_connects_nothing_and_the_first_request_pays_for_the_connection(
    harness: Harness,
) -> None:
    server = harness.server(keep_alive())

    async def scenario(session: HttpSession) -> None:
        assert server.connections == 0
        await session.send(get(server.origin), deadlines())
        assert server.connections == 1

    in_session(harness, server, scenario)


def test_a_session_over_tls_shares_one_handshake(
    harness: Harness, tls_materials: dict[str, TlsMaterial]
) -> None:
    material = tls_materials["good"]
    server = harness.server(keep_alive(body_is_target), tls=material)
    settings = settings_for(server.origin, trust_anchor_file=material.ca_file)

    async def scenario(session: HttpSession) -> list[bytes]:
        return [(await session.send(at(server, f"/s{n}"), deadlines())).body for n in range(3)]

    assert in_session(harness, server, scenario, settings=settings) == [b"/s0", b"/s1", b"/s2"]
    assert server.connections == 1
    assert server.tls_failures == 0


def test_a_plain_send_is_unchanged_one_connection_per_request_and_connection_close(
    harness: Harness,
) -> None:
    server = harness.server(respond())

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))
        try:
            await transport.send(get(server.origin), deadlines())
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    run(go())
    assert server.connections == 2
    assert [request.header("connection") for request in server.requests] == ["close", "close"]


def test_the_head_of_a_session_request_differs_from_a_plain_one_only_in_connection(
    harness: Harness,
) -> None:
    plain = harness.server(echo_head())
    kept = harness.server(keep_alive(lambda request: request.raw_head))

    async def go() -> tuple[HttpResponse, HttpResponse]:
        transport = harness.transport(settings_for(plain.origin, kept.origin))
        assert isinstance(transport, SessionTransport)
        session = transport.open_session(kept.origin)
        try:
            return (
                await transport.send(with_query(plain), deadlines()),
                await session.send(with_query(kept), deadlines()),
            )
        finally:
            await session.aclose()
            await transport.aclose()

    plain_response, session_response = run(go())

    def head(response: HttpResponse) -> dict[str, str]:
        lines = response.body.decode("latin-1").split("\r\n")[1:]
        pairs = [line.split(":", 1) for line in lines if ":" in line]
        return {name.lower(): value.strip() for name, value in pairs}

    plain_head, session_head = head(plain_response), head(session_response)
    assert plain_head.pop("connection") == "close"
    assert session_head.pop("connection") == "keep-alive"
    plain_head.pop("host")
    session_head.pop("host")
    assert plain_head == session_head
    assert plain_response.body.startswith(b"GET /same?a=1 HTTP/1.1")
    assert session_response.body.startswith(b"GET /same?a=1 HTTP/1.1")


# --- a connection that ended is replaced -------------------------------------------------------


def test_a_response_that_says_connection_close_is_followed_by_a_new_connection_not_a_fault(
    harness: Harness,
) -> None:
    server = harness.server(keep_alive(body_is_target, serve=2))

    async def scenario(session: HttpSession) -> list[bytes]:
        return [(await session.send(at(server, f"/c{n}"), deadlines())).body for n in range(3)]

    assert in_session(harness, server, scenario) == [b"/c0", b"/c1", b"/c2"]
    assert server.connections == 2
    assert [request.connection for request in server.requests] == [1, 1, 2]


def test_a_connection_the_server_closed_while_idle_is_replaced_before_the_next_request(
    harness: Harness,
) -> None:
    closed = threading.Event()
    server = harness.server(keep_alive(body_is_target, serve=1, then=close_when_idle(closed)))

    async def scenario(session: HttpSession) -> list[bytes]:
        first = await session.send(at(server, "/before"), deadlines())
        assert await asyncio.to_thread(closed.wait, BOUNDED_WAIT_S)
        second = await session.send(at(server, "/after"), deadlines())
        return [first.body, second.body]

    assert in_session(harness, server, scenario) == [b"/before", b"/after"]
    assert server.connections == 2


def test_a_peer_that_dies_during_a_request_is_a_read_fault_and_the_next_request_is_served(
    harness: Harness,
) -> None:
    server = harness.server(
        by_connection(
            keep_alive(body_is_target, serve=1, then=read_then_close()),
            keep_alive(body_is_target),
        )
    )

    async def scenario(session: HttpSession) -> tuple[TransportFault, bytes]:
        assert (await session.send(at(server, "/one"), deadlines())).body == b"/one"
        with pytest.raises(TransportFault) as caught:
            await session.send(at(server, "/two"), deadlines())
        third = await session.send(at(server, "/three"), deadlines())
        return caught.value, third.body

    fault, body = in_session(harness, server, scenario)
    assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.RESET)
    assert fault.reason in PEER_GONE
    assert fault.request_may_have_been_sent is True
    assert body == b"/three"
    assert [request.connection for request in server.requests] == [1, 1, 2]


# --- a connection that saw trouble is never used again -----------------------------------------


def stale_then_fresh() -> Behaviour:
    """Connection 1 answers its first request LATE, with a body that does not belong to later ones.

    A client that reused connection 1 after giving up on that first request would read this
    answer as the answer to its next request.
    """

    def late(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.wait_for_stop(1.0)
            conn.send(http_response(200, "OK", b"STALE", connection="keep-alive"))
            if conn.read_head() is not None:
                conn.send(http_response(200, "OK", b"STALE-AGAIN", connection="keep-alive"))
        conn.close()

    return by_connection(late, keep_alive(body_is_target))


def test_a_late_answer_is_never_read_as_the_answer_to_the_next_request(harness: Harness) -> None:
    server = harness.server(stale_then_fresh())

    async def scenario(session: HttpSession) -> tuple[TransportFault, bytes]:
        with pytest.raises(TransportFault) as caught:
            await session.send(at(server, "/slow"), deadlines(read_ms=250))
        return caught.value, (await session.send(at(server, "/next"), deadlines())).body

    fault, body = in_session(harness, server, scenario)
    assert (fault.phase, fault.fault_class) == (FaultPhase.READ, FaultClass.TIMEOUT)
    assert body == b"/next"
    assert server.connections == 2


def test_a_cancelled_request_ends_the_connection_and_the_next_one_gets_a_fresh_answer(
    harness: Harness,
) -> None:
    server = harness.server(by_connection(silence(), keep_alive(body_is_target)))

    async def scenario(session: HttpSession) -> bytes:
        pending = asyncio.ensure_future(
            session.send(at(server, "/never"), deadlines(read_ms=9_000, total_ms=9_500))
        )
        assert await asyncio.to_thread(server.request_seen.wait, BOUNDED_WAIT_S)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        return (await session.send(at(server, "/after"), deadlines())).body

    assert in_session(harness, server, scenario) == b"/after"
    assert server.connections == 2


def test_the_session_itself_lets_go_of_a_connection_that_saw_a_fault(harness: Harness) -> None:
    """The guarantee must not rest on the HTTP library alone (INV-08: a young library, AR-T-05).

    After a good answer the session holds its connection; after a fault it holds nothing, whether
    or not the library would have noticed the connection was spoiled.
    """
    server = harness.server(by_connection(silence(), keep_alive(body_is_target)))

    def held(session: HttpSession) -> object | None:
        if isinstance(session, _Httpx2Session):
            return session._holder.client
        assert isinstance(session, _StdlibSession)
        return session._holder.connection

    async def scenario(session: HttpSession) -> tuple[bool, bool, bool]:
        with pytest.raises(TransportFault):
            await session.send(at(server, "/slow"), deadlines(read_ms=250))
        after_fault = held(session) is None
        await session.send(at(server, "/good"), deadlines())
        after_answer = held(session) is not None
        await session.aclose()
        return after_fault, after_answer, held(session) is None

    assert in_session(harness, server, scenario) == (True, True, True)


def test_an_answer_refused_by_the_checks_leaves_its_unread_body_behind_a_closed_connection(
    harness: Harness,
) -> None:
    """The head of the first answer is refused (too large) with its body still on the wire."""
    server = harness.server(
        keep_alive(lambda request: b"x" * 500 if request.target == "/big" else b"ok")
    )
    settings = settings_for(server.origin, cap=100)

    async def scenario(session: HttpSession) -> tuple[TransportFault, bytes]:
        with pytest.raises(TransportFault) as caught:
            await session.send(at(server, "/big"), deadlines())
        return caught.value, (await session.send(at(server, "/small"), deadlines())).body

    fault, body = in_session(harness, server, scenario, settings=settings)
    assert fault.reason is FaultReason.RESPONSE_TOO_LARGE
    assert body == b"ok"
    assert server.connections == 2


def test_no_cookie_travels_from_one_session_request_to_the_next(harness: Harness) -> None:
    server = harness.server(keep_alive(headers=[("Set-Cookie", "session=abc; Path=/")]))

    async def scenario(session: HttpSession) -> None:
        for _ in range(3):
            await session.send(get(server.origin), deadlines())

    in_session(harness, server, scenario)
    assert len(server.requests) == 3
    assert all("cookie" not in request.header_names for request in server.requests)


# --- the local rules of the seam still apply ---------------------------------------------------


def test_a_request_for_another_origin_is_refused_and_nothing_is_sent(harness: Harness) -> None:
    home = harness.server(keep_alive())
    other = harness.server(keep_alive())

    async def go() -> None:
        transport = harness.transport(settings_for(home.origin, other.origin))
        assert isinstance(transport, SessionTransport)
        session = transport.open_session(home.origin)
        try:
            with pytest.raises(RequestRefusedError):
                await session.send(get(other.origin), deadlines())
        finally:
            await session.aclose()
            await transport.aclose()

    run(go())
    assert home.connections == 0
    assert other.connections == 0


@pytest.mark.parametrize(
    "origin", ["https://not-in-the-list.example.invalid", "http://203.0.113.9", "not an origin"]
)
def test_a_session_to_an_origin_outside_the_allow_list_is_refused_when_opened(
    harness: Harness, origin: str
) -> None:
    server = harness.server(keep_alive())

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))
        assert isinstance(transport, SessionTransport)
        try:
            with pytest.raises(RequestRefusedError):
                transport.open_session(origin)
        finally:
            await transport.aclose()

    run(go())
    assert server.connections == 0


def test_a_second_request_while_one_is_in_flight_is_refused_and_the_first_still_completes(
    harness: Harness,
) -> None:
    server = harness.server(slow_respond(0.3, b"slow"))

    async def scenario(session: HttpSession) -> bytes:
        first = asyncio.ensure_future(session.send(get(server.origin), deadlines()))
        assert await asyncio.to_thread(server.request_seen.wait, BOUNDED_WAIT_S)
        with pytest.raises(RequestRefusedError):
            await session.send(get(server.origin), deadlines())
        return (await first).body

    assert in_session(harness, server, scenario) == b"slow"
    assert len(server.requests) == 1


def test_a_closed_session_and_a_session_of_a_closed_transport_refuse_to_send(
    harness: Harness,
) -> None:
    server = harness.server(keep_alive())

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))
        assert isinstance(transport, SessionTransport)
        ended = transport.open_session(server.origin)
        await ended.send(get(server.origin), deadlines())
        await ended.aclose()
        await ended.aclose()  # idempotent
        with pytest.raises(TransportClosedError):
            await ended.send(get(server.origin), deadlines())
        orphan = transport.open_session(server.origin)
        await transport.aclose()
        with pytest.raises(TransportClosedError):
            await orphan.send(get(server.origin), deadlines())
        with pytest.raises(TransportClosedError):
            transport.open_session(server.origin)

    run(go())
    assert server.connections == 1


def test_the_response_body_is_the_declared_body_of_a_json_answer(harness: Harness) -> None:
    """A smoke test of the whole path with the shape the clock probe reads."""
    server = harness.server(keep_alive(lambda _request: json.dumps({"serverTime": 1}).encode()))

    async def scenario(session: HttpSession) -> int:
        answer = await session.send(get(server.origin, "/fapi/v1/time"), deadlines())
        payload: dict[str, int] = json.loads(answer.body)
        return payload["serverTime"]

    assert in_session(harness, server, scenario) == 1


# --- the test a kept connection must pass before it is written on again (stdlib) ---------------


class _TlsStandIn:
    """What ``_is_clean`` sees of a TLS socket: a file descriptor and a count of decrypted bytes.

    ``select`` is given the quiet end of a socket pair (nothing arrived on the wire), and
    ``pending`` says how many already decrypted bytes the TLS layer holds, which ``select`` cannot
    see. Python 3.14's buffered reader takes a whole TLS record in one read, so a loopback exchange
    never leaves bytes pending (tried with 100 to 300000 unsolicited bytes behind an answer: the
    small tails vanish inside the reader, the large ones show on the wire); the check is for a
    reader that takes less, and is tested here directly.
    """

    def __init__(self, quiet_end: socket.socket, pending: int) -> None:
        self._quiet_end = quiet_end
        self._pending = pending

    def fileno(self) -> int:
        return self._quiet_end.fileno()

    def pending(self) -> int:
        return self._pending


def _connection_on(sock: object) -> http.client.HTTPConnection:
    """A connection object whose socket is ``sock`` (nothing is connected or sent)."""
    connection = http.client.HTTPConnection("127.0.0.1")
    connection.sock = cast("socket.socket", sock)
    return connection


@pytest.mark.parametrize(
    ("pending", "clean"),
    [
        (0, True),  # nothing on the wire and nothing decrypted: a connection to write on
        (5, False),  # decrypted bytes that nobody asked for (the late tail of an answer)
        (1, False),  # even one byte
    ],
)
def test_an_idle_tls_connection_with_decrypted_bytes_pending_is_not_clean(
    pending: int, clean: bool
) -> None:
    quiet, _peer = socket.socketpair()
    with quiet, _peer:
        assert _is_clean(_connection_on(_TlsStandIn(quiet, pending))) is clean


def test_an_idle_connection_that_the_peer_wrote_to_or_closed_is_not_clean() -> None:
    quiet, peer = socket.socketpair()
    with quiet, peer:
        assert _is_clean(_connection_on(quiet)) is True  # a plain socket has no ``pending``
        peer.sendall(b"HTTP/1.1 200 OK\r\n\r\n")  # an answer nobody asked for
        assert _is_clean(_connection_on(quiet)) is False
    ended, other = socket.socketpair()
    with ended:
        other.close()  # the peer ended the connection: end of stream is readable
        assert _is_clean(_connection_on(ended)) is False


def test_a_connection_without_a_socket_or_with_a_closed_one_is_not_clean() -> None:
    assert _is_clean(http.client.HTTPConnection("127.0.0.1")) is False
    quiet, peer = socket.socketpair()
    peer.close()
    quiet.close()
    assert _is_clean(_connection_on(quiet)) is False
