"""PROPOSAL_UNAPPLIED: causal native-seam observations; no mode or phase acceptance.

The original loopback fixtures exercise actual Httpx2Transport and HttpSession. Roles describe
test operation scopes only; these controls issue no PAPER execution, calibration or LIVE grant.
"""

import asyncio
import threading
from collections.abc import Awaitable, Callable

import pytest

from tests.contract.transport.conftest import Harness, deadlines, get, settings_for
from tests.contract.transport.fake_server import (
    Conn,
    LoopbackServer,
    hold_until_peer_closes,
    http_response,
    keep_alive,
    reset_after_read,
    respond,
)
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.shadow import RUN, Sink, study
from tests.unit.shadow import clock as shadow_clock
from tests.unit.shadow import engine as shadow_engine
from trader.adapters.base.transport import (
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.base.transport.httpx2_transport import Httpx2Transport
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.transport_spy import IncompleteTraceError, TransportSpy
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.phase13_exit_facts import RequestOrigin

WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
PAPER = RequestOrigin.PAPER
SHADOW = RequestOrigin.SHADOW


def run[T](operation: Callable[[], Awaitable[T]]) -> T:
    async def bounded() -> T:
        async with asyncio.timeout(WAIT_SECONDS):
            return await operation()

    return asyncio.run(bounded())


def test_original_resource_direct_and_session_keep_their_connections(
    httpx2_harness: Harness,
) -> None:
    direct = httpx2_harness.server(respond(body=b"direct"))
    kept = httpx2_harness.server(keep_alive(lambda _: b"session"))

    async def scenario() -> None:
        clock = SystemClock()
        transport = Httpx2Transport(
            settings_for(direct.origin, kept.origin), clock, httpx2_harness.scrubber
        )
        spy = TransportSpy(max_requests=3)
        capture = spy.observe_native(transport)
        limit = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def actual_direct(_deadline: int) -> bytes:
            return (await transport.send(get(direct.origin, "/direct"), deadlines())).body

        async def actual_session(_deadline: int) -> tuple[bytes, bytes]:
            session = transport.open_session(kept.origin)
            try:
                first = await session.send(get(kept.origin, "/first"), deadlines())
                second = await session.send(get(kept.origin, "/second"), deadlines())
                return first.body, second.body
            finally:
                await session.aclose()

        try:
            assert (
                await capture.operation(
                    PAPER, clock=clock, deadline_ns=limit, operation=actual_direct
                ).run()
                == b"direct"
            )
            # The role scope did not close or replace the resource needed by the next caller.
            assert await capture.operation(
                SHADOW, clock=clock, deadline_ns=limit, operation=actual_session
            ).run() == (b"session", b"session")
            assert [row.origin for row in spy.requests] == [PAPER, SHADOW, SHADOW]
            assert all(row.policy_allowed is True for row in spy.requests)
            assert kept.requests[0].connection == kept.requests[1].connection
            assert kept.connections == 1
            assert capture.error is None
        finally:
            capture.close()
            await transport.aclose()

    run(scenario)


def test_task_local_roles_and_unattributed_peer_on_same_original_resource(
    httpx2_harness: Harness,
) -> None:
    entered, release = threading.Event(), threading.Event()

    def delayed(connection: Conn) -> None:
        connection.read_head()
        entered.set()
        if not release.wait(WAIT_SECONDS):
            raise TimeoutError("functional fixture release missing")
        connection.send(http_response(200, "OK", b"first"))

    first = httpx2_harness.server(delayed)
    second = httpx2_harness.server(respond(body=b"second"))

    async def scenario() -> None:
        clock = SystemClock()
        transport = Httpx2Transport(
            settings_for(first.origin, second.origin), clock, httpx2_harness.scrubber
        )
        spy = TransportSpy(max_requests=4)
        capture = spy.observe_native(transport)
        limit = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def actual_first(_deadline: int) -> bytes:
            return (await transport.send(get(first.origin, "/paper"), deadlines())).body

        async def actual_second(_deadline: int) -> bytes:
            return (await transport.send(get(second.origin, "/shadow"), deadlines())).body

        try:
            async with asyncio.TaskGroup() as group:
                pending = group.create_task(
                    capture.operation(
                        PAPER, clock=clock, deadline_ns=limit, operation=actual_first
                    ).run()
                )
                assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
                assert (
                    await capture.operation(
                        SHADOW, clock=clock, deadline_ns=limit, operation=actual_second
                    ).run()
                    == b"second"
                )
                release.set()
                assert await pending == b"first"
            assert [(row.origin, row.path) for row in spy.requests] == [
                (PAPER, "/paper"),
                (SHADOW, "/shadow"),
            ]
            # This peer is deliberately outside either actual operation scope. The wire still
            # works, but the request is not relabelled as the most recently completed role.
            assert (
                await transport.send(get(second.origin, "/unattributed"), deadlines())
            ).body == b"second"
            assert len(spy.requests) == 2
            assert not spy.complete
            assert capture.error is not None
            assert capture.error.exception_type == "IncompleteTraceError"
            assert spy.audit_requests(WRITE_TABLE).for_origin(SHADOW).non_allowlisted is None
        finally:
            release.set()
            capture.close()
            await transport.aclose()

    run(scenario)


def test_policy_refusal_is_original_and_has_no_connection(httpx2_harness: Harness) -> None:
    allowed = httpx2_harness.server(respond())
    refused = httpx2_harness.server(respond())

    async def scenario() -> None:
        clock = SystemClock()
        transport = Httpx2Transport(settings_for(allowed.origin), clock, httpx2_harness.scrubber)
        spy = TransportSpy(max_requests=1)
        capture = spy.observe_native(transport)

        async def original(_deadline: int) -> None:
            await transport.send(get(refused.origin), deadlines())

        try:
            with pytest.raises(RequestRefusedError, match="allowed origins"):
                await capture.operation(
                    PAPER,
                    clock=clock,
                    deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
                    operation=original,
                ).run()
            assert refused.connections == 0
            assert spy.requests[0].policy_allowed is False
        finally:
            capture.close()
            await transport.aclose()

    run(scenario)


@pytest.mark.parametrize("path", ["/ordinary", "/a%2Fb"])
def test_native_recording_overflow_or_path_loss_keeps_wire_result(
    httpx2_harness: Harness, path: str
) -> None:
    server = httpx2_harness.server(respond(body=b"unchanged"))

    async def scenario() -> None:
        clock = SystemClock()
        transport = Httpx2Transport(settings_for(server.origin), clock, httpx2_harness.scrubber)
        spy = TransportSpy(max_requests=1)
        capture = spy.observe_native(transport)
        limit = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def actual(_deadline: int) -> bytes:
            first = await transport.send(get(server.origin, path), deadlines())
            second = await transport.send(get(server.origin, path), deadlines())
            assert first.body == second.body == b"unchanged"
            return second.body

        owned = capture.operation(PAPER, clock=clock, deadline_ns=limit, operation=actual)
        try:
            with pytest.raises(IncompleteTraceError):
                await owned.run()
            assert owned.result == b"unchanged"
            assert len(server.requests) == 2
            assert not spy.complete
            assert capture.error is not None
            assert capture.error.exception_type == "IncompleteTraceError"
            assert spy.audit_requests(WRITE_TABLE).for_origin(PAPER).non_allowlisted is None
        finally:
            capture.close()
            await transport.aclose()

    run(scenario)


def test_observer_error_is_retained_and_never_replaces_original_response_or_fault(
    httpx2_harness: Harness,
) -> None:
    success = httpx2_harness.server(respond(body=b"original"))
    reset = httpx2_harness.server(reset_after_read())
    original_error = RuntimeError("synthetic metadata observer failure")

    class FailingObserver:
        def attempt_started(self) -> None:
            return None

        def observe_attempt(self, *, method: str, path: str, policy_allowed: bool | None) -> None:
            del method, path, policy_allowed
            raise original_error

        def attempt_finished(self) -> None:
            return None

    async def scenario() -> None:
        transport = Httpx2Transport(
            settings_for(success.origin, reset.origin), SystemClock(), httpx2_harness.scrubber
        )
        observation = transport.observe_attempts(FailingObserver())
        try:
            assert (await transport.send(get(success.origin), deadlines())).body == b"original"
            with pytest.raises(TransportFault):
                await transport.send(get(reset.origin), deadlines())
            assert observation.error is not None
            assert observation.error.exception_type == "RuntimeError"
            assert observation.error.event == "POLICY_VERDICT"
            assert len(success.requests) == len(reset.requests) == 1
        finally:
            observation.close()
            await transport.aclose()

    run(scenario)


def test_busy_and_closed_session_refusals_are_not_fabricated_policy_denials(
    httpx2_harness: Harness,
) -> None:
    entered, release = threading.Event(), threading.Event()

    def delayed(connection: Conn) -> None:
        connection.read_head()
        entered.set()
        if not release.wait(WAIT_SECONDS):
            raise TimeoutError("functional fixture release missing")
        connection.send(http_response(200, "OK", b"first", connection="keep-alive"))

    server = httpx2_harness.server(delayed)

    async def scenario() -> None:
        transport = Httpx2Transport(
            settings_for(server.origin), SystemClock(), httpx2_harness.scrubber
        )
        captured: list[bool | None] = []

        class Observer:
            def attempt_started(self) -> None:
                return None

            def observe_attempt(
                self, *, method: str, path: str, policy_allowed: bool | None
            ) -> None:
                del method, path
                captured.append(policy_allowed)

            def attempt_finished(self) -> None:
                return None

        observation = transport.observe_attempts(Observer())
        session = transport.open_session(server.origin)
        try:
            async with asyncio.TaskGroup() as group:
                first = group.create_task(session.send(get(server.origin), deadlines()))
                assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
                with pytest.raises(RequestRefusedError, match="one request"):
                    await session.send(get(server.origin), deadlines())
                assert len(server.requests) == 1
                release.set()
                await first
            await session.aclose()
            with pytest.raises(TransportClosedError):
                await session.send(get(server.origin), deadlines())
            assert captured == [True, None, None]
        finally:
            release.set()
            await session.aclose()
            observation.close()
            await transport.aclose()

    run(scenario)


def test_cancellation_keeps_original_request_retirement(httpx2_harness: Harness) -> None:
    server = httpx2_harness.server(hold_until_peer_closes())

    async def scenario() -> None:
        clock = SystemClock()
        transport = Httpx2Transport(settings_for(server.origin), clock, httpx2_harness.scrubber)
        spy = TransportSpy(max_requests=1)
        capture = spy.observe_native(transport)

        async def original(_deadline: int) -> None:
            await transport.send(get(server.origin), deadlines())

        observed = capture.operation(
            PAPER,
            clock=clock,
            deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            operation=original,
        )
        try:
            async with asyncio.TaskGroup() as group:
                pending = group.create_task(observed.run())
                assert await asyncio.to_thread(server.request_seen.wait, WAIT_SECONDS)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            assert await asyncio.to_thread(server.peer_closed.wait, WAIT_SECONDS)
            assert spy.audit_requests(WRITE_TABLE).for_origin(PAPER).non_allowlisted is None
        finally:
            capture.close()
            await transport.aclose()

    run(scenario)


def test_actual_local_shadow_scope_can_complete_without_http_or_closing_shared_transport(
    httpx2_harness: Harness,
) -> None:
    server = httpx2_harness.server(respond(body=b"still-open"))

    async def scenario() -> None:
        native_clock = SystemClock()
        transport = Httpx2Transport(
            settings_for(server.origin), native_clock, httpx2_harness.scrubber
        )
        spy = TransportSpy(max_requests=1)
        capture = spy.observe_native(transport)
        clock, sink = shadow_clock(), Sink()
        shadow = shadow_engine(sink, clock)
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

        async def local(original_deadline: int) -> int:
            try:
                assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
                return len(shadow.snapshot("champion").orders)
            finally:
                await shadow.close(clock, deadline_ns=original_deadline)

        try:
            assert (
                await capture.operation(
                    SHADOW, clock=clock, deadline_ns=deadline, operation=local
                ).run()
                == 0
            )
            assert len(sink.batches[0].registrations) == 2
            assert spy.audit_requests(WRITE_TABLE).for_origin(SHADOW).non_allowlisted == 0
            assert spy.requests == ()
        finally:
            capture.close()  # Observation only, not the native shared-resource owner.
        try:
            assert (await transport.send(get(server.origin), deadlines())).body == b"still-open"
        finally:
            await transport.aclose()

    run(scenario)


async def _late_capture_scenario(
    httpx2_harness: Harness,
    session_send: bool,
    server: LoopbackServer,
    entered: threading.Event,
    release: threading.Event,
) -> None:
    transport = Httpx2Transport(settings_for(server.origin), SystemClock(), httpx2_harness.scrubber)
    session = transport.open_session(server.origin) if session_send else None
    spy = TransportSpy(max_requests=1)
    clock, sink = shadow_clock(), Sink()
    shadow = shadow_engine(sink, clock)
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

    async def original_send() -> bytes:
        request = get(server.origin, "/already-started")
        response = (
            await transport.send(request, deadlines())
            if session is None
            else await session.send(request, deadlines())
        )
        return response.body

    async def actual_local_shadow(original_deadline: int) -> int:
        try:
            assert await shadow.start(study(), clock, RUN, deadline_ns=original_deadline)
            return len(shadow.snapshot("champion").orders)
        finally:
            await shadow.close(clock, deadline_ns=original_deadline)

    try:
        async with asyncio.TaskGroup() as group:
            pending = group.create_task(original_send())
            try:
                assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
                capture = spy.observe_native(transport)
                try:
                    diagnostic = capture.error
                    assert diagnostic is not None
                    assert diagnostic.exception_type == "IncompleteTraceError"
                    assert diagnostic.event == "ATTACHED_DURING_ACTIVE_ATTEMPT"
                    assert not spy.complete
                    with pytest.raises(IncompleteTraceError):
                        spy.audit_requests(WRITE_TABLE)
                    operation = capture.operation(
                        SHADOW,
                        clock=clock,
                        deadline_ns=deadline,
                        operation=actual_local_shadow,
                    )
                    with pytest.raises(IncompleteTraceError):
                        await operation.run()
                    assert (
                        operation.result,
                        len(sink.batches[0].registrations),
                        spy.requests,
                        spy.complete,
                    ) == (0, 2, (), False)
                    assert (
                        spy.audit_requests(WRITE_TABLE).for_origin(SHADOW).non_allowlisted is None
                    )
                    release.set()
                    assert await pending == b"original"
                    assert len(server.requests) == 1
                    assert capture.error is diagnostic
                    assert (
                        spy.audit_requests(WRITE_TABLE).for_origin(SHADOW).non_allowlisted is None
                    )
                finally:
                    capture.close()
            finally:
                release.set()
    finally:
        if session is not None:
            await session.aclose()
        await transport.aclose()


@pytest.mark.parametrize("session_send", [False, True])
def test_late_native_capture_keeps_actual_local_shadow_unknown_after_existing_send_finishes(
    httpx2_harness: Harness, session_send: bool
) -> None:
    entered, release = threading.Event(), threading.Event()

    def delayed(connection: Conn) -> None:
        connection.read_head()
        entered.set()
        if not release.wait(WAIT_SECONDS):
            raise TimeoutError("functional fixture release missing")
        connection.send(http_response(200, "OK", b"original"))

    server = httpx2_harness.server(delayed)

    async def scenario() -> None:
        await _late_capture_scenario(httpx2_harness, session_send, server, entered, release)

    run(scenario)
