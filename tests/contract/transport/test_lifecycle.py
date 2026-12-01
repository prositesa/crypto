"""Lifecycle and phase-fidelity tests of the two implementations (AR-D-06, AR-RV-06, EX-41).

The contract suite proves what each implementation does with a server that misbehaves. This file
proves what the contract suite cannot reach from outside: the bounds on concurrency, cancellation,
the WRITE phase (a header-only request cannot fail on loopback, so the failure is injected below
the seam), and that nothing is ever written after the caller has given up.
"""

import asyncio
import http.client
import json
import socket
import sys
import threading
from asyncio.trsock import TransportSocket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import cast

import anyio
import httpcore2
import pytest
from anyio._core._eventloop import get_async_backend
from anyio.abc import SocketStream

from tests.contract.transport.conftest import (
    Harness,
    deadlines,
    get,
    run,
    settings_for,
)
from tests.contract.transport.fake_server import (
    Conn,
    LoopbackServer,
    closed_port,
    hold_until_peer_closes,
    respond,
    silence,
    slow_respond,
)
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.base.transport import (
    FaultClass,
    FaultPhase,
    HttpResponse,
    StdlibHttpTransport,
    TransportFault,
    TransportSettings,
)
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport, PhaseTracker
from trader.adapters.base.transport.stdlib_transport import _Job
from trader.adapters.base.transport.wire import prepare_request
from trader_domain.clock import SystemClock

BOUNDED_WAIT_S = 5.0


def test_concurrency_never_exceeds_the_configured_bound(harness: Harness) -> None:
    server = harness.server(slow_respond(0.15))
    bound = 2
    settings = TransportSettings(
        allowed_origins=frozenset({server.origin}),
        max_response_bytes=1_024,
        max_concurrent_requests=bound,
        allow_plaintext_loopback=True,
    )

    async def go() -> list[HttpResponse]:
        transport = harness.transport(settings)
        try:
            return list(
                await asyncio.gather(
                    *(transport.send(get(server.origin), deadlines()) for _ in range(6))
                )
            )
        finally:
            await transport.aclose()

    responses = run(go())
    assert [r.status for r in responses] == [200] * 6
    assert server.connections == 6
    assert 1 <= server.max_active_requests <= bound


def test_cancelling_the_caller_closes_the_connection_and_raises_cancelled(
    harness: Harness,
) -> None:
    server = harness.server(hold_until_peer_closes())

    async def go() -> bool:
        transport = harness.transport(settings_for(server.origin))
        try:
            task = asyncio.ensure_future(
                transport.send(get(server.origin), deadlines(read_ms=5_000, total_ms=9_000))
            )
            assert await asyncio.to_thread(server.request_seen.wait, BOUNDED_WAIT_S)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            return await asyncio.to_thread(server.peer_closed.wait, BOUNDED_WAIT_S)
        finally:
            await transport.aclose()

    assert run(go()) is True


def test_close_while_a_request_is_in_flight_ends_it_with_a_response_or_a_fault(
    harness: Harness,
) -> None:
    server = harness.server(slow_respond(0.3))

    async def go() -> object:
        transport = harness.transport(settings_for(server.origin))
        pending = asyncio.ensure_future(transport.send(get(server.origin), deadlines()))
        assert await asyncio.to_thread(server.request_seen.wait, BOUNDED_WAIT_S)
        await transport.aclose()
        try:
            return await pending
        except TransportFault as fault:
            return fault

    outcome = run(go())
    assert isinstance(outcome, HttpResponse | TransportFault)


def test_total_deadline_in_the_read_phase_reports_read(harness: Harness) -> None:
    server = harness.server(silence())

    async def go() -> None:
        transport = harness.transport(settings_for(server.origin))
        try:
            await transport.send(get(server.origin), deadlines(read_ms=9_000, total_ms=500))
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.phase is FaultPhase.READ
    assert caught.value.fault_class is FaultClass.TIMEOUT


# --- stdlib: phases by construction ----------------------------------------------------------


def _stdlib(harness: Harness, server_origin: str) -> StdlibHttpTransport:
    return StdlibHttpTransport(settings_for(server_origin), SystemClock(), harness.scrubber)


def test_stdlib_write_failure_is_a_write_fault_and_the_server_sees_no_request(
    stdlib_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = stdlib_harness.server(respond())

    def failing_endheaders(
        _self: http.client.HTTPConnection, _message_body: object = None, **_kwargs: object
    ) -> None:
        raise ConnectionResetError

    monkeypatch.setattr(http.client.HTTPConnection, "endheaders", failing_endheaders)

    async def go() -> None:
        transport = _stdlib(stdlib_harness, server.origin)
        try:
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.phase is FaultPhase.WRITE
    assert caught.value.fault_class is FaultClass.RESET
    assert caught.value.request_may_have_been_sent is True
    assert server.requests == []


def test_stdlib_a_write_that_hangs_until_the_total_deadline_is_a_write_timeout(
    stdlib_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = stdlib_harness.server(respond())
    release = threading.Event()

    def stuck_endheaders(
        _self: http.client.HTTPConnection, _message_body: object = None, **_kwargs: object
    ) -> None:
        release.wait(BOUNDED_WAIT_S)  # the write never completes before the deadline

    monkeypatch.setattr(http.client.HTTPConnection, "endheaders", stuck_endheaders)

    async def go() -> TransportFault:
        transport = _stdlib(stdlib_harness, server.origin)
        try:
            with pytest.raises(TransportFault) as caught:
                await transport.send(get(server.origin), deadlines(total_ms=300))
            return caught.value
        finally:
            release.set()
            await transport.aclose()

    fault = run(go())
    assert fault.phase is FaultPhase.WRITE
    assert fault.fault_class is FaultClass.TIMEOUT
    assert fault.request_may_have_been_sent is True


def test_stdlib_never_writes_after_the_caller_gave_up_during_connect(
    stdlib_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = stdlib_harness.server(respond())
    original_connect = http.client.HTTPConnection.connect
    release = threading.Event()

    def slow_connect(self: http.client.HTTPConnection) -> None:
        original_connect(self)  # the TCP connection is up ...
        release.wait(BOUNDED_WAIT_S)  # ... but the caller times out before we may write

    monkeypatch.setattr(http.client.HTTPConnection, "connect", slow_connect)

    async def go() -> TransportFault:
        transport = _stdlib(stdlib_harness, server.origin)
        try:
            with pytest.raises(TransportFault) as caught:
                await transport.send(get(server.origin), deadlines(total_ms=200))
            release.set()
            return caught.value
        finally:
            release.set()
            await transport.aclose()  # joins the worker thread

    fault = run(go())
    assert fault.phase is FaultPhase.CONNECT
    assert fault.fault_class is FaultClass.TIMEOUT
    assert server.requests == []


def test_stdlib_an_abort_after_a_finished_connect_writes_not_one_byte(
    stdlib_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EX-41: the caller gives up in the gap between a finished connect and the first write.

    The connect (and the deadline check that closes it) has succeeded, so ``_remaining_s`` has
    nothing to refuse yet; the abort arrives after that. The worker must be turned away at
    ``begin_write``: no byte reaches the server and the phase the caller reads is CONNECT (nothing
    was sent), not WRITE (which would say "maybe sent").
    """
    received = bytearray()
    finished = threading.Event()

    def count_bytes(conn: Conn) -> None:
        try:
            while piece := conn.sock.recv(4096):
                received.extend(piece)
        except OSError:
            pass
        finally:
            conn.close()
            finished.set()

    server = stdlib_harness.server(count_bytes)
    original_connect = StdlibHttpTransport._connect

    def connect_then_abort(
        self: StdlibHttpTransport, connection: http.client.HTTPConnection, job: _Job
    ) -> None:
        original_connect(self, connection, job)
        job.abort()  # the caller's side gives up right now

    monkeypatch.setattr(StdlibHttpTransport, "_connect", connect_then_abort)

    async def go() -> TransportFault:
        transport = _stdlib(stdlib_harness, server.origin)
        try:
            with pytest.raises(TransportFault) as caught:
                await transport.send(get(server.origin), deadlines())
            return caught.value
        finally:
            await transport.aclose()

    fault = run(go())
    assert finished.wait(BOUNDED_WAIT_S), "the server never saw the connection end"
    assert server.connections == 1  # the connect did happen: the guard was reached for real
    assert bytes(received) == b""
    assert fault.phase is FaultPhase.CONNECT
    assert fault.fault_class is FaultClass.TIMEOUT
    assert fault.request_may_have_been_sent is False


def test_stdlib_connects_once_and_does_not_retry_a_failed_connect(
    stdlib_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = stdlib_harness.server(respond())
    attempts: list[int] = []

    def refusing_connect(_self: http.client.HTTPConnection) -> None:
        attempts.append(1)
        raise ConnectionRefusedError

    monkeypatch.setattr(http.client.HTTPConnection, "connect", refusing_connect)

    async def go() -> None:
        transport = _stdlib(stdlib_harness, server.origin)
        try:
            await transport.send(get(server.origin), deadlines())
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault):
        run(go())
    assert attempts == [1]


# --- httpx2: the phase comes from the trace, the exception only gives the class --------------


def _httpx2(harness: Harness, server_origin: str) -> Httpx2Transport:
    return Httpx2Transport(settings_for(server_origin), SystemClock(), harness.scrubber)


def test_httpx2_a_swallowed_write_error_is_still_a_write_fault(
    httpx2_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """httpcore2 swallows a write error and goes on to read; the trace says it happened."""
    server = httpx2_harness.server(respond())

    async def failing_send_event(_self: object, _event: object, **_kwargs: object) -> None:
        raise httpcore2.WriteError("injected")

    monkeypatch.setattr(
        "httpcore2._async.http11.AsyncHTTP11Connection._send_event", failing_send_event
    )

    async def go() -> None:
        transport = _httpx2(httpx2_harness, server.origin)
        try:
            await transport.send(get(server.origin), deadlines(read_ms=300))
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.phase is FaultPhase.WRITE
    assert caught.value.request_may_have_been_sent is True
    assert server.requests == []


def test_httpx2_a_write_that_hangs_until_the_total_deadline_is_a_write_timeout(
    httpx2_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = httpx2_harness.server(respond())

    async def stuck_send_event(_self: object, _event: object, **_kwargs: object) -> None:
        await asyncio.Event().wait()  # the write never completes before the deadline

    monkeypatch.setattr(
        "httpcore2._async.http11.AsyncHTTP11Connection._send_event", stuck_send_event
    )

    async def go() -> None:
        transport = _httpx2(httpx2_harness, server.origin)
        try:
            await transport.send(get(server.origin), deadlines(total_ms=300))
        finally:
            await transport.aclose()

    with pytest.raises(TransportFault) as caught:
        run(go())
    assert caught.value.phase is FaultPhase.WRITE
    assert caught.value.fault_class is FaultClass.TIMEOUT
    assert server.requests == []


def test_httpx2_a_failed_connect_is_attempted_exactly_once(httpx2_harness: Harness) -> None:
    origin = f"http://127.0.0.1:{closed_port()}"
    settings = settings_for(origin)
    prepared = prepare_request(get(origin), settings)
    tracker = PhaseTracker()

    async def go() -> None:
        transport = Httpx2Transport(settings, SystemClock(), httpx2_harness.scrubber)
        try:
            await transport._exchange(prepared, deadlines(), tracker, 0)
        finally:
            await transport.aclose()

    with pytest.raises(Exception, match=r".*"):
        run(go())
    assert tracker.connect_attempts == 1
    assert tracker.fault_phase() is FaultPhase.CONNECT


def test_httpx2_tracker_moves_connect_write_read_in_order() -> None:
    tracker = PhaseTracker()

    async def feed(names: list[str]) -> None:
        for name in names:
            await tracker.on_event(name, {})

    assert tracker.fault_phase() is FaultPhase.CONNECT
    run(feed(["connection.connect_tcp.started", "connection.connect_tcp.complete"]))
    assert tracker.fault_phase() is FaultPhase.CONNECT
    run(feed(["http11.send_request_headers.started"]))
    assert tracker.fault_phase() is FaultPhase.WRITE
    run(feed(["http11.send_request_headers.complete", "http11.send_request_body.started"]))
    assert tracker.fault_phase() is FaultPhase.WRITE
    run(feed(["http11.send_request_body.complete"]))
    assert tracker.fault_phase() is FaultPhase.READ


def _cleanup_shutdown_race(
    server: LoopbackServer,
    workers: list[threading.Thread],
    peer: socket.socket | None,
    releases: tuple[threading.Event, threading.Event],
    join: Callable[[threading.Thread, float | None], None],
) -> None:
    for event in releases:
        event.set()
    server.stopping.set()
    if peer is not None:
        peer.close()
    if server._threads:
        join(server._threads[0], BOUNDED_WAIT_S)
    for thread in workers:
        join(thread, BOUNDED_WAIT_S)
    if server._listener is not None:
        server._listener.close()
    assert not any(thread.is_alive() for thread in server._threads)


def test_loopback_stop_joins_worker_published_during_acceptor_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A worker started before stop must be joined even if its registration is late."""
    original_start, original_join = threading.Thread.start, threading.Thread.join
    publish_worker = threading.Event()
    worker_started = threading.Event()
    worker_ready = threading.Event()
    release_worker = threading.Event()
    worker_joined = threading.Event()
    workers: list[threading.Thread] = []

    def hold_worker(conn: Conn) -> None:
        worker_ready.set()
        try:
            release_worker.wait()
        finally:
            conn.close()

    server = LoopbackServer(hold_worker)

    def start(thread: threading.Thread) -> None:
        original_start(thread)
        if thread.name == "fake-server-conn-1":
            workers.append(thread)
            worker_started.set()
            assert publish_worker.wait(BOUNDED_WAIT_S), "acceptor was never joined"

    def join(thread: threading.Thread, timeout: float | None = None) -> None:
        if thread.name == "fake-server-accept" and not publish_worker.is_set():
            assert server.stopping.is_set()
            assert worker_started.is_set()
            assert workers[0] not in server._threads
            publish_worker.set()
        if workers and thread is workers[0]:
            assert thread.is_alive()
            worker_joined.set()
            release_worker.set()
        original_join(thread, timeout)

    monkeypatch.setattr(threading.Thread, "start", start)
    monkeypatch.setattr(threading.Thread, "join", join)
    peer: socket.socket | None = None
    try:
        server.start()
        peer = socket.create_connection(("127.0.0.1", server.port), timeout=BOUNDED_WAIT_S)
        assert worker_started.wait(BOUNDED_WAIT_S)
        assert worker_ready.wait(BOUNDED_WAIT_S)
        assert len(server._threads) == 1
        assert workers[0].is_alive()
        server.stop()
        assert worker_joined.is_set()
        assert not workers[0].is_alive()
        assert server.connections == 1
    finally:
        # The old implementation fails before the worker join; always release it.
        _cleanup_shutdown_race(
            server, workers, peer, (publish_worker, release_worker), original_join
        )


async def _httpx2_retirement_outcome(
    httpx2_harness: Harness,
    monkeypatch: pytest.MonkeyPatch,
    server: LoopbackServer,
    peer_eof: threading.Event,
    termination: str,
) -> tuple[bool, bool | None, int]:
    loop = asyncio.get_running_loop()
    original = cast(
        "Callable[..., Awaitable[tuple[asyncio.Transport, asyncio.BaseProtocol]]]",
        loop.create_connection,
    )
    connected: list[asyncio.Transport] = []
    caller: asyncio.Task[HttpResponse] | None = None

    async def connect(
        *args: object, **kwargs: object
    ) -> tuple[asyncio.Transport, asyncio.BaseProtocol]:
        actual = await original(*args, **kwargs)
        connected.append(actual[0])
        if termination == "caller_cancel":
            assert caller is not None
            loop.call_soon(caller.cancel)
        return actual

    monkeypatch.setattr(loop, "create_connection", connect)
    transport = _httpx2(httpx2_harness, server.origin)
    try:
        limits = (
            deadlines(read_ms=9_000, total_ms=500)
            if termination == "total_deadline"
            else deadlines(
                connect_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                read_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                total_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        caller = asyncio.create_task(transport.send(get(server.origin), limits))
        if termination == "caller_cancel":
            with pytest.raises(asyncio.CancelledError):
                await caller
        elif termination == "total_deadline":
            with pytest.raises(TransportFault) as caught:
                await caller
            assert caught.value.phase is FaultPhase.READ
            assert caught.value.fault_class is FaultClass.TIMEOUT
        else:
            response = await caller
            assert response.status == 200
            assert response.body == b'{"ok":true}'
        # Original close must retire the actual client, not just set idle/closed.
        await transport.aclose()
        eof = (
            None
            if termination == "response"
            else await asyncio.to_thread(peer_eof.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
        )
        closed = all(item.is_closing() for item in connected)
        return closed, eof, len(connected)
    finally:
        if caller is not None and not caller.done():
            caller.cancel()
            with pytest.raises(asyncio.CancelledError):
                await caller
        await transport.aclose()
        for item in connected:
            item.close()
        # Complete only the exact transports owned by this local regression.
        await asyncio.sleep(0)


@pytest.mark.parametrize("termination", ["caller_cancel", "total_deadline", "response"])
def test_httpx2_real_connection_is_retired_before_request_completion(
    httpx2_harness: Harness, monkeypatch: pytest.MonkeyPatch, termination: str
) -> None:
    """Actual socket handoff, body deadline and healthy completion retain no live socket.

    Cancellation is scheduled only after the original loop returns its real transport.
    It therefore tests the library's connect-task-group handoff, not a fake client close.
    The recorded pre-cleanup result is the oracle; finally closes only our exact handles
    on a failing baseline so the regression does not add unrelated teardown warnings.
    """
    peer_eof = threading.Event()

    def await_eof(conn: Conn) -> None:
        try:
            conn.sock.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
            while conn.sock.recv(4096):
                pass
            peer_eof.set()
        except TimeoutError:
            pass
        finally:
            conn.close()

    server = httpx2_harness.server(respond() if termination == "response" else await_eof)

    closed, eof, count = run(
        _httpx2_retirement_outcome(httpx2_harness, monkeypatch, server, peer_eof, termination)
    )
    assert count == 1
    assert closed, "original request/client close left its real connection open"
    if termination == "response":
        assert eof is None  # The healthy server initiates close; no peer-EOF claim.
    else:
        assert eof is True, "original request/client close did not deliver EOF to its real peer"
    assert server.connections == 1


@dataclass
class _Httpx2CancelPeer:
    """One real accepted peer; only scalar observations leave this owned case."""

    clock: SystemClock
    eof: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    thread: threading.Thread | None = None
    sock: socket.socket | None = None
    state: dict[str, int | str | None] = field(default_factory=dict)

    def __call__(self, conn: Conn) -> None:
        with self.lock:
            assert self.sock is None, "unexpected second accepted peer"
            self.sock = conn.sock
            self.thread = threading.current_thread()
            self.state.update(
                entered_ns=self.clock.monotonic_ns(),
                terminal_ns=None,
                closed_ns=None,
                terminal="READING",
                recv_calls=0,
                received_bytes=0,
                errno=None,
                fd_before_close=None,
                fd_after_close=None,
            )
        try:
            conn.sock.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
            while True:
                with self.lock:
                    calls = self.state["recv_calls"]
                    assert type(calls) is int
                    self.state["recv_calls"] = calls + 1
                piece = conn.sock.recv(4096)
                if not piece:
                    self._terminal("EOF")
                    self.eof.set()
                    break
                with self.lock:
                    count = self.state["received_bytes"]
                    assert type(count) is int
                    self.state["received_bytes"] = count + len(piece)
        except TimeoutError:
            # Same original peer timeout behaviour; record it rather than
            # silently treating an unobserved EOF as a transport cause.
            self._terminal("TIMEOUT")
        except OSError as error:
            self._terminal("RESET" if isinstance(error, ConnectionResetError) else "OS_ERROR")
            with self.lock:
                self.state["errno"] = error.errno
            raise
        finally:
            with self.lock:
                if self.state["terminal"] == "READING":
                    self.state["terminal"] = "UNWIND_UNKNOWN"
                    self.state["terminal_ns"] = self.clock.monotonic_ns()
                self.state["fd_before_close"] = conn.sock.fileno()
            conn.close()
            with self.lock:
                self.state["closed_ns"] = self.clock.monotonic_ns()
                self.state["fd_after_close"] = conn.sock.fileno()
            self.finished.set()

    def _terminal(self, reason: str) -> None:
        with self.lock:
            self.state["terminal"] = reason
            self.state["terminal_ns"] = self.clock.monotonic_ns()

    def snapshot(self, server: LoopbackServer) -> dict[str, object]:
        with self.lock:
            state = dict(self.state)
            peer, thread = self.sock, self.thread
        with server._lock:
            registered = any(item is thread for item in server._threads)
            workers = len(server._threads) - 1
            active = server._current
            connections = server.connections
        return {
            "state": state,
            "peer_present": peer is not None,
            "peer_fd_now": None if peer is None else peer.fileno(),
            "thread_present": thread is not None,
            "thread_registered": registered,
            "thread_alive": None if thread is None else thread.is_alive(),
            "handler_finished": self.finished.is_set(),
            "actual_eof": self.eof.is_set(),
            "registered_workers": workers,
            "active_workers": active,
            "server_connections": connections,
            "server_stopping": server.stopping.is_set(),
        }


def _httpx2_real_transport_snapshot(transport: asyncio.Transport) -> dict[str, object]:
    original_socket = transport.get_extra_info("socket")
    native_socket = type(original_socket) in (socket.socket, TransportSocket)
    return {
        "is_closing": transport.is_closing(),
        "write_buffer_bytes": transport.get_write_buffer_size(),
        "native_socket_kind": native_socket,
        "socket_fd": (
            cast("socket.socket | TransportSocket", original_socket).fileno()
            if native_socket
            else None
        ),
    }


async def _httpx2_cancel_handoff_observed(
    harness: Harness,
    monkeypatch: pytest.MonkeyPatch,
    server: LoopbackServer,
    peer: _Httpx2CancelPeer,
    capsys: pytest.CaptureFixture[str],
) -> tuple[bool, bool, int]:
    loop = asyncio.get_running_loop()
    original = cast(
        "Callable[..., Awaitable[tuple[asyncio.Transport, asyncio.BaseProtocol]]]",
        loop.create_connection,
    )
    connected: list[asyncio.Transport] = []
    caller: asyncio.Task[HttpResponse] | None = None
    times: dict[str, int] = {"begin_ns": peer.clock.monotonic_ns()}
    outcome = "NOT_SUBMITTED"
    eof: bool | None = None

    async def connect(
        *args: object, **kwargs: object
    ) -> tuple[asyncio.Transport, asyncio.BaseProtocol]:
        actual = await original(*args, **kwargs)
        connected.append(actual[0])
        times["create_connection_return_ns"] = peer.clock.monotonic_ns()
        assert caller is not None
        times["cancel_scheduled_ns"] = peer.clock.monotonic_ns()
        loop.call_soon(caller.cancel)
        return actual

    monkeypatch.setattr(loop, "create_connection", connect)
    transport = _httpx2(harness, server.origin)
    try:
        caller = asyncio.create_task(
            transport.send(
                get(server.origin),
                deadlines(
                    connect_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    read_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    total_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                ),
            )
        )
        outcome = "PENDING"
        with pytest.raises(asyncio.CancelledError):
            await caller
        outcome = "CANCELLED_OBSERVED"
        times["caller_cancel_observed_ns"] = peer.clock.monotonic_ns()
        times["client_aclose_begin_ns"] = peer.clock.monotonic_ns()
        await transport.aclose()
        times["client_aclose_end_ns"] = peer.clock.monotonic_ns()
        times["peer_wait_begin_ns"] = peer.clock.monotonic_ns()
        eof = await asyncio.to_thread(peer.eof.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
        times["peer_wait_return_ns"] = peer.clock.monotonic_ns()
        return all(item.is_closing() for item in connected), eof, len(connected)
    finally:
        try:
            # This is emitted before any corrective owned-handle cleanup below.
            # The observer Clock never enters transport/runtime/deadline inputs.
            times["before_owned_cleanup_ns"] = peer.clock.monotonic_ns()
            observed = {
                "grade": "PRE_OWNED_CLEANUP_OBSERVATION_NOT_PERFORMANCE_ACCEPTANCE",
                "clock_units": "original_SystemClock_monotonic_ns",
                "caller_outcome": outcome,
                "caller_done": None if caller is None else caller.done(),
                "caller_cancelled": None if caller is None else caller.cancelled(),
                "peer_wait_result": eof,
                "loop_closed": loop.is_closed(),
                "connected_count": len(connected),
                "client_rows": [_httpx2_real_transport_snapshot(item) for item in connected[:2]],
                "client_rows_complete": len(connected) <= 2,
                "times": times,
                "peer": peer.snapshot(server),
            }
            with capsys.disabled():
                sys.stdout.write(
                    "HTTPX2_CANCEL_HANDOFF_DIAG " + json.dumps(observed, sort_keys=True) + "\n"
                )
        finally:
            if caller is not None and not caller.done():
                caller.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await caller
            await transport.aclose()
            for item in connected:
                item.close()
            await asyncio.sleep(0)
            cleaned = {
                "grade": "OWNED_CLEANUP_COMPLETED_NOT_PRE_CLEANUP_EOF_PROOF",
                "cleanup_return_ns": peer.clock.monotonic_ns(),
                "client_rows": [_httpx2_real_transport_snapshot(item) for item in connected[:2]],
                "client_rows_complete": len(connected) <= 2,
                "peer": peer.snapshot(server),
            }
            with capsys.disabled():
                sys.stdout.write(
                    "HTTPX2_CANCEL_HANDOFF_CLEANUP " + json.dumps(cleaned, sort_keys=True) + "\n"
                )


def test_httpx2_cancel_handoff_records_real_peer_terminal_before_cleanup(
    httpx2_harness: Harness,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Local closing and actual peer EOF remain separate original observations."""
    peer = _Httpx2CancelPeer(SystemClock())
    server = httpx2_harness.server(peer)
    closed, eof, count = run(
        _httpx2_cancel_handoff_observed(httpx2_harness, monkeypatch, server, peer, capsys)
    )
    assert count == 1
    assert closed, "original request/client close left its real connection open"
    assert eof is True, "original request/client close did not deliver EOF to its real peer"
    assert server.connections == 1


async def _anyio_winning_connection_case(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, *, cancel_after_connect: bool
) -> None:
    """Cancel only after the actual original TCP backend produced its winning socket."""
    peer = _Httpx2CancelPeer(SystemClock())
    server = harness.server(peer)
    backend = get_async_backend()
    original = cast("Callable[..., Awaitable[SocketStream]]", backend.connect_tcp)
    connected: list[SocketStream] = []
    scope = anyio.CancelScope()
    returned: SocketStream | None = None
    closed_before_cleanup = False

    async def connect(*args: object, **kwargs: object) -> SocketStream:
        stream = await original(*args, **kwargs)
        connected.append(stream)
        if cancel_after_connect:
            scope.cancel()
        return stream

    try:
        with monkeypatch.context() as patch:
            patch.setattr(backend, "connect_tcp", connect)
            with anyio.fail_after(FUNCTIONAL_JOURNAL_WAIT_MS / 1_000), scope:
                returned = await anyio.connect_tcp("127.0.0.1", server.port)
        assert backend.connect_tcp == original
        assert len(connected) == 1
        assert scope.cancelled_caught is cancel_after_connect
        if cancel_after_connect:
            assert returned is None
            # A live winner must not escape an outer cancellation before the
            # internal connection task group has handed ownership to its caller.
            try:
                await connected[0].send(b"x")
            except anyio.ClosedResourceError:
                closed_before_cleanup = True
        else:
            assert returned is connected[0]
            await returned.send(b"x")
            await returned.aclose()
        eof_before_cleanup = await asyncio.to_thread(
            peer.eof.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
        )
        if cancel_after_connect:
            assert closed_before_cleanup, ("winning stream remained usable", eof_before_cleanup)
        assert eof_before_cleanup, "winning stream did not deliver peer EOF before owned cleanup"
        assert server.connections == 1
    finally:
        primary = sys.exception()
        try:
            # Retire exactly the handles returned by the original backend. This
            # corrective cleanup never changes the pre-cleanup subject assertion.
            await asyncio.wait_for(
                asyncio.gather(*(stream.aclose() for stream in connected)),
                FUNCTIONAL_JOURNAL_WAIT_MS / 1_000,
            )
            assert await asyncio.to_thread(peer.finished.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
            # A real peer TIMEOUT is not retroactively an EOF after fallback.
            # finished is set only after its exact accepted socket was closed.
            assert peer.sock is not None
            assert peer.sock.fileno() == -1
        except BaseException as cleanup:
            if primary is not None:
                raise BaseExceptionGroup(
                    "winning connection assertion and owned cleanup both failed", [primary, cleanup]
                ) from None
            raise


@pytest.mark.parametrize("cancel_after_connect", [False, True])
def test_anyio_winning_connection_is_closed_if_outer_scope_cancels_before_handoff(
    httpx2_harness: Harness, monkeypatch: pytest.MonkeyPatch, cancel_after_connect: bool
) -> None:
    """A genuine noncancelled positive and the locked dependency's winner-cancel boundary."""
    run(
        _anyio_winning_connection_case(
            httpx2_harness, monkeypatch, cancel_after_connect=cancel_after_connect
        )
    )
<<<<<<< HEAD


def test_lifecycle_pins_its_subject_constants() -> None:
    assert FaultClass.TIMEOUT == "TIMEOUT"
    assert FaultPhase.READ == "READ"
=======
>>>>>>> 52bf72685b20c5be6a90872b6d5e046986bd32c3
