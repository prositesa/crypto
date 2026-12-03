"""Phase, class and reason of a fault, from exceptions built by hand (EX-41, AR-D-06).

The expected value of every row is written here from the definitions of AR-D-06 and never read
back from the implementation. The contract suite (tests/contract/transport) proves the same
mapping against real sockets; these rows reach what a socket cannot show on loopback (a write
timeout, a connect timeout, a DNS failure, a library error of a kind the server cannot provoke).
"""

import asyncio
import errno
import http.client
import socket
import ssl

import httpx2
import pytest

from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    FaultReason,
    TransportFault,
)
from trader.adapters.base.transport.faults import (
    classify_connect_error,
    classify_stream_error,
    exception_chain,
)
from trader.adapters.base.transport.httpx2_transport import PhaseTracker, map_httpx2_exception
from trader.adapters.base.transport.stdlib_transport import map_stream_exception

C = FaultClass
R = FaultReason
P = FaultPhase


def chained(outer: BaseException, cause: BaseException) -> BaseException:
    outer.__cause__ = cause
    return outer


# --- stdlib: class and reason after the connection exists ------------------------------------

STREAM_ROWS = [
    (TimeoutError(), C.TIMEOUT, R.DEADLINE_EXPIRED),
    (TimeoutError(), C.TIMEOUT, R.DEADLINE_EXPIRED),
    (http.client.RemoteDisconnected("closed"), C.RESET, R.PEER_CLOSED),
    (http.client.IncompleteRead(b"ab", 5), C.RESET, R.PEER_CLOSED),
    (ssl.SSLEOFError(), C.RESET, R.PEER_CLOSED),
    (ssl.SSLZeroReturnError(), C.RESET, R.PEER_CLOSED),
    (ConnectionResetError(), C.RESET, R.CONNECTION_RESET),
    (ConnectionAbortedError(), C.RESET, R.CONNECTION_RESET),
    (BrokenPipeError(), C.RESET, R.CONNECTION_RESET),
    (OSError(errno.EIO, "io"), C.RESET, R.CONNECTION_RESET),
    (ssl.SSLError(1, "bad record mac"), C.TLS, R.TLS_HANDSHAKE_FAILED),
    (ssl.SSLCertVerificationError(1, "bad cert"), C.TLS, R.TLS_CERTIFICATE_REJECTED),
    (http.client.BadStatusLine("garbage"), C.PROTOCOL, R.MALFORMED_RESPONSE),
    (http.client.LineTooLong("status line"), C.PROTOCOL, R.MALFORMED_RESPONSE),
    (http.client.UnknownProtocol("HTTP/9"), C.PROTOCOL, R.MALFORMED_RESPONSE),
    (http.client.NotConnected(), C.PROTOCOL, R.MALFORMED_RESPONSE),
    (ValueError("anything else"), C.PROTOCOL, R.UNEXPECTED_ERROR),
    (RuntimeError("anything else"), C.PROTOCOL, R.UNEXPECTED_ERROR),
]


@pytest.mark.parametrize(
    ("exc", "fault_class", "reason"), STREAM_ROWS, ids=lambda v: type(v).__name__
)
def test_stdlib_stream_errors(
    exc: BaseException, fault_class: FaultClass, reason: FaultReason
) -> None:
    assert map_stream_exception(exc) == (fault_class, reason)


# --- class and reason while connecting (shared) ----------------------------------------------

CONNECT_ROWS = [
    (ConnectionRefusedError(), C.RESET, R.CONNECTION_REFUSED),
    (socket.gaierror(socket.EAI_NONAME, "no such host"), C.RESET, R.NAME_RESOLUTION_FAILED),
    (ConnectionResetError(), C.RESET, R.CONNECTION_RESET),
    (OSError(errno.ENETUNREACH, "unreachable"), C.RESET, R.NETWORK_UNREACHABLE),
    (OSError(errno.EHOSTUNREACH, "no route"), C.RESET, R.NETWORK_UNREACHABLE),
    (ssl.SSLCertVerificationError(1, "bad cert"), C.TLS, R.TLS_CERTIFICATE_REJECTED),
    (ssl.SSLError(1, "wrong version number"), C.TLS, R.TLS_HANDSHAKE_FAILED),
    (ssl.SSLEOFError(), C.RESET, R.PEER_CLOSED),
    (ValueError("nothing known"), C.RESET, R.NETWORK_UNREACHABLE),
]


@pytest.mark.parametrize(
    ("exc", "fault_class", "reason"), CONNECT_ROWS, ids=lambda v: type(v).__name__
)
def test_connect_errors(exc: BaseException, fault_class: FaultClass, reason: FaultReason) -> None:
    assert classify_connect_error(exc) == (fault_class, reason)


def test_a_cause_deep_in_the_chain_decides_the_class() -> None:
    wrapped = chained(httpx2.ConnectError("tls"), ssl.SSLCertVerificationError(1, "bad cert"))
    assert classify_connect_error(wrapped) == (C.TLS, R.TLS_CERTIFICATE_REJECTED)
    assert classify_stream_error(chained(httpx2.ReadError("x"), ssl.SSLEOFError())) == (
        C.RESET,
        R.PEER_CLOSED,
    )


def test_a_cyclic_or_deep_chain_terminates() -> None:
    loop = RuntimeError("loop")
    loop.__context__ = loop
    assert exception_chain(loop) == [loop]
    deep: BaseException = ValueError("0")
    for index in range(50):
        deep = chained(ValueError(str(index)), deep)
    assert len(exception_chain(deep)) <= 8


# --- httpx2: phase from the tracker, class from the exception --------------------------------


def tracker_in(events: list[str]) -> PhaseTracker:
    tracker = PhaseTracker()

    async def feed() -> None:
        for event in events:
            await tracker.on_event(event, {})

    asyncio.run(feed())
    return tracker


FRESH: list[str] = []
WRITING = ["http11.send_request_headers.started"]
READING = ["http11.send_request_headers.started", "http11.send_request_body.complete"]
WRITE_FAILED_THEN_READING = [  # httpcore2 swallows the write error and reads on
    "http11.send_request_headers.started",
    "http11.send_request_headers.failed",
    "http11.receive_response_headers.started",
]

HTTPX2_ROWS = [
    # timeouts: the exception names the phase for connect and write, the tracker for read
    (FRESH, httpx2.ConnectTimeout("t"), P.CONNECT, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (FRESH, httpx2.PoolTimeout("t"), P.CONNECT, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (WRITING, httpx2.WriteTimeout("t"), P.WRITE, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (READING, httpx2.WriteTimeout("t"), P.WRITE, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (READING, httpx2.ReadTimeout("t"), P.READ, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (WRITING, httpx2.ReadTimeout("t"), P.WRITE, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (READING, TimeoutError(), P.READ, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (FRESH, TimeoutError(), P.CONNECT, C.TIMEOUT, R.DEADLINE_EXPIRED),
    # before the first write attempt every failure is a connect failure
    (
        FRESH,
        chained(httpx2.ConnectError("c"), ConnectionRefusedError()),
        P.CONNECT,
        C.RESET,
        R.CONNECTION_REFUSED,
    ),
    (
        FRESH,
        chained(httpx2.ConnectError("c"), ssl.SSLCertVerificationError(1, "x")),
        P.CONNECT,
        C.TLS,
        R.TLS_CERTIFICATE_REJECTED,
    ),
    (
        FRESH,
        chained(httpx2.ConnectError("c"), ssl.SSLError(1, "wrong version")),
        P.CONNECT,
        C.TLS,
        R.TLS_HANDSHAKE_FAILED,
    ),
    (
        FRESH,
        chained(httpx2.ConnectError("c"), socket.gaierror(socket.EAI_NONAME, "x")),
        P.CONNECT,
        C.RESET,
        R.NAME_RESOLUTION_FAILED,
    ),
    (
        FRESH,
        ssl.SSLError(1, "raw ssl error from the loop"),
        P.CONNECT,
        C.TLS,
        R.TLS_HANDSHAKE_FAILED,
    ),
    # after the first write attempt the phase is WRITE or READ, never CONNECT
    (
        READING,
        chained(httpx2.ReadError("r"), ConnectionResetError()),
        P.READ,
        C.RESET,
        R.CONNECTION_RESET,
    ),
    (
        WRITING,
        chained(httpx2.WriteError("w"), BrokenPipeError()),
        P.WRITE,
        C.RESET,
        R.CONNECTION_RESET,
    ),
    (
        READING,
        httpx2.RemoteProtocolError("Server disconnected without sending a response."),
        P.READ,
        C.RESET,
        R.PEER_CLOSED,
    ),
    (
        READING,
        httpx2.RemoteProtocolError(
            "peer closed connection without sending complete message body "
            "(received 5 bytes, expected 20)"
        ),
        P.READ,
        C.RESET,
        R.PEER_CLOSED,
    ),
    (
        READING,
        httpx2.RemoteProtocolError("illegal status line: bytes=b'\\x00\\x01'"),
        P.READ,
        C.PROTOCOL,
        R.MALFORMED_RESPONSE,
    ),
    (READING, chained(httpx2.ReadError("r"), ssl.SSLEOFError()), P.READ, C.RESET, R.PEER_CLOSED),
    (READING, ValueError("library bug"), P.READ, C.PROTOCOL, R.UNEXPECTED_ERROR),
    (WRITING, ValueError("library bug"), P.WRITE, C.PROTOCOL, R.UNEXPECTED_ERROR),
    # httpcore2 swallows a write error and goes on to read: the tracker keeps the WRITE
    (WRITE_FAILED_THEN_READING, httpx2.ReadTimeout("t"), P.WRITE, C.TIMEOUT, R.DEADLINE_EXPIRED),
    (
        WRITE_FAILED_THEN_READING,
        chained(httpx2.ReadError("r"), ConnectionResetError()),
        P.WRITE,
        C.RESET,
        R.CONNECTION_RESET,
    ),
    (
        WRITE_FAILED_THEN_READING,
        httpx2.RemoteProtocolError("Server disconnected without sending a response."),
        P.WRITE,
        C.RESET,
        R.PEER_CLOSED,
    ),
]


@pytest.mark.parametrize(
    ("events", "exc", "phase", "fault_class", "reason"),
    HTTPX2_ROWS,
    ids=[f"{index}-{type(row[1]).__name__}" for index, row in enumerate(HTTPX2_ROWS)],
)
def test_httpx2_exceptions(
    events: list[str],
    exc: BaseException,
    phase: FaultPhase,
    fault_class: FaultClass,
    reason: FaultReason,
) -> None:
    assert map_httpx2_exception(exc, tracker_in(events)) == (phase, fault_class, reason)


# --- the fault object ------------------------------------------------------------------------


@pytest.mark.parametrize(("phase", "sent"), [(P.CONNECT, False), (P.WRITE, True), (P.READ, True)])
def test_only_a_connect_fault_means_nothing_was_sent(phase: FaultPhase, sent: bool) -> None:
    fault = TransportFault(phase, C.RESET, R.CONNECTION_RESET, "GET https://h/x params=[]")
    assert fault.request_may_have_been_sent is sent


def test_the_fault_text_has_the_phase_class_reason_description_and_cause_type() -> None:
    fault = TransportFault(
        P.READ, C.TIMEOUT, R.DEADLINE_EXPIRED, "GET https://h/x params=[a]", "ReadTimeout"
    )
    assert (
        str(fault) == "READ/TIMEOUT/deadline_expired: GET https://h/x params=[a] cause=ReadTimeout"
    )
    assert fault.args == (str(fault),)
