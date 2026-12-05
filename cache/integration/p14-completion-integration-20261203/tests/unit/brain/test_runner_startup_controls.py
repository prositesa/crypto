"""Composition lifecycle DATA, not a native HELLO/HOME/provider success proof.

Admission/installed observations are explicitly bypassed only in bootstrap
ordering units. Kernel uid is never forged. One test uses actual Unix EOF with
a declared unconfirmed cleanup port; it certifies local IO retirement only.
"""

from __future__ import annotations

import asyncio
import dataclasses
import os
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.brain.test_control_worker import code, relay, start
from tests.unit.brain.test_invocation_session import session, transport
from tests.unit.brain.test_runner import PINNED
from tests.unit.brain.test_wire import ACCOUNT, TREE
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import LinkFrame, RunnerHello, SignInState
from trader_domain.clock import SystemClock
from trader_harness.supervisor import startup
from trader_harness.supervisor.control_worker import (
    ControlWorker,
    ControlWorkerError,
    RelayEvent,
    RelayReason,
    SignInConnection,
)
from trader_harness.supervisor.invocation import (
    InvocationSession,
    InvocationTransport,
    RunnerInstallation,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.clock import Clock

NATIVE = "unit-r7-context"
URL = "https://claude.ai/oauth/authorize"


def run_unit(operation: Awaitable[None]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(5):
            await operation

    asyncio.run(bounded())


class UnitR7:
    """Declared synthetic relay with explicit cleanup/EOF ordering barriers."""

    session_id = NATIVE

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.incoming: asyncio.Queue[RelayEvent | None] = asyncio.Queue()
        self.incoming.put_nowait(RelayEvent(NATIVE, SignInState.STARTING))
        self.reading = asyncio.Event()
        self.cancel_entered, self.cancel_release = asyncio.Event(), asyncio.Event()
        self.cancel_release.set()
        self.refuse_cleanup = False
        self.cleaned = False
        self.cancel_calls = 0
        self.cancelled_reader_before_cleanup = False
        self.closed = asyncio.Event()

    async def receive(self) -> RelayEvent:
        self.reading.set()
        try:
            value = await self.incoming.get()
        except asyncio.CancelledError:
            self.cancelled_reader_before_cleanup = not self.cleaned
            raise
        if value is None:
            raise ControlWorkerError("unit_transport_eof_not_cleanup")
        return value

    async def code(self, pasted: str) -> None:
        del pasted
        self.incoming.put_nowait(RelayEvent(NATIVE, SignInState.CODE_SUBMITTED))

    async def cancel(self) -> RelayEvent:
        self.cancel_calls += 1
        self.events.append("r7_cancel_started")
        self.cancel_entered.set()
        await self.cancel_release.wait()
        self.cleaned = not self.refuse_cleanup
        self.events.append("r7_cleanup_refused" if self.refuse_cleanup else "r7_terminal_cleanup")
        return RelayEvent(
            NATIVE,
            SignInState.FAILED if self.refuse_cleanup else SignInState.CANCELLED,
            reason=RelayReason.CLEANUP_REFUSED if self.refuse_cleanup else RelayReason.CANCELLED,
        )

    async def aclose(self) -> None:
        if not self.closed.is_set():
            self.events.append("r7_transport_close")
            self.closed.set()
            self.incoming.put_nowait(None)


class UnitTransport:
    def __init__(self, connection: SignInConnection) -> None:
        self.connection = connection
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()
        self.accounts: list[str] = []

    async def start(self, account_id: str) -> SignInConnection:
        self.accounts.append(account_id)
        self.entered.set()
        await self.release.wait()
        return self.connection


class UnitCore:
    """A unit receive pump and channel, explicitly without Core authentication."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.wire: asyncio.Queue[LinkFrame | str] = asyncio.Queue()
        self.controls: asyncio.Queue[LinkFrame] = asyncio.Queue()
        self.outputs: asyncio.Queue[LinkFrame] = asyncio.Queue()
        self.started, self.closed = asyncio.Event(), asyncio.Event()
        self.finished = asyncio.Event()

    async def run(self) -> None:
        self.events.append("pump_started")
        self.started.set()
        try:
            while True:
                value = await self.wire.get()
                if isinstance(value, str):
                    if value == "raise":
                        raise OSError("foreign-error-must-not-escape")
                    if value == "group":
                        raise ExceptionGroup("foreign group", [ValueError("foreign child")])
                    if value == "cancel":
                        raise asyncio.CancelledError
                    return
                self.controls.put_nowait(value)
        finally:
            self.finished.set()

    async def next_control(self) -> LinkFrame:
        return await self.controls.get()

    async def send_control(self, frame: LinkFrame) -> None:
        self.outputs.put_nowait(frame)

    async def aclose(self) -> None:
        if not self.closed.is_set():
            self.events.append("core_closed")
            self.closed.set()
            self.wire.put_nowait("closed")

    async def next(self) -> LinkFrame:
        async with asyncio.timeout(1):
            return await self.outputs.get()


def wiring(
    monkeypatch: pytest.MonkeyPatch,
    *,
    milliseconds: int = 1000,
    connection: SignInConnection | None = None,
) -> tuple[InvocationSession, ControlWorker, UnitCore, UnitTransport, UnitR7, list[str]]:
    events: list[str] = []
    native = session()
    core = UnitCore(events)
    r7 = UnitR7(events)
    port = UnitTransport(r7 if connection is None else connection)
    monkeypatch.setattr(native, "run", core.run)
    monkeypatch.setattr(native, "next_control", core.next_control)
    monkeypatch.setattr(native, "send_control", core.send_control)
    monkeypatch.setattr(native, "aclose", core.aclose)
    worker = ControlWorker(
        native,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        frame_timeout_ms=milliseconds,
        cancel_timeout_ms=milliseconds,
        transport=port,
    )
    return native, worker, core, port, r7, events


def assert_retired(worker: ControlWorker) -> None:
    assert worker._next is None
    assert worker._runner is not None
    assert worker._runner.done()
    if worker._pair is not None:
        for task in (worker._pair.opening, worker._pair.event, worker._pair.closing):
            if task is not None:
                assert task.done()


def test_single_pump_delivers_control_and_cancellation_cleans_r7_before_core_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        native, worker, core, port, r7, events = wiring(monkeypatch)
        serving = asyncio.create_task(
            startup._serve_connected(native, worker, cancel_timeout_ms=1000)
        )
        await core.started.wait()
        core.wire.put_nowait(start())
        assert relay(await core.next()).state is SignInState.STARTING
        r7.incoming.put_nowait(RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True))
        await core.next()
        core.wire.put_nowait(code())
        assert relay(await core.next()).state is SignInState.CODE_SUBMITTED
        assert port.accounts == [ACCOUNT]
        r7.cancel_release.clear()
        serving.cancel()
        await r7.cancel_entered.wait()
        assert not core.closed.is_set()
        assert not r7.closed.is_set()
        assert not r7.cancelled_reader_before_cleanup
        r7.cancel_release.set()
        with pytest.raises(asyncio.CancelledError):
            await serving
        assert events.index("r7_terminal_cleanup") < events.index("core_closed")
        assert core.finished.is_set()
        assert r7.cancel_calls == 1
        assert not r7.cancelled_reader_before_cleanup
        assert_retired(worker)

    run_unit(exercise())


@pytest.mark.parametrize("mode", ["return", "raise", "cancel", "group"])
def test_unexpected_pump_completion_is_fixed_held_and_joins_control_consumer(
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        native, worker, core, _port, _r7, _events = wiring(monkeypatch)
        serving = asyncio.create_task(
            startup._serve_connected(native, worker, cancel_timeout_ms=1000)
        )
        await core.started.wait()
        core.wire.put_nowait(mode)
        with pytest.raises(startup.StartupHeldError) as caught:
            await serving
        assert caught.value.code is startup.StartupCode.CORE_LINK_UNAVAILABLE
        assert "foreign" not in str(caught.value)
        assert core.closed.is_set()
        assert_retired(worker)

    run_unit(exercise())


@pytest.mark.parametrize("mode", ["return", "raise", "cancel"])
def test_unexpected_control_completion_cannot_leave_a_live_pump(
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        native, worker, core, _port, _r7, _events = wiring(monkeypatch)
        entered = asyncio.Event()

        async def synthetic_completion() -> None:
            entered.set()
            if mode == "raise":
                raise ControlWorkerError("unit_failure")
            if mode == "cancel":
                raise asyncio.CancelledError

        monkeypatch.setattr(worker, "run", synthetic_completion)
        with pytest.raises(startup.StartupHeldError) as caught:
            await startup._serve_connected(native, worker, cancel_timeout_ms=1000)
        assert entered.is_set()
        assert caught.value.code is startup.StartupCode.CONTROL_WORKER_UNAVAILABLE
        assert core.closed.is_set()
        assert core.finished.is_set()

    run_unit(exercise())


def test_repeated_caller_cancellation_does_not_cancel_the_r7_cleanup_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        native, worker, core, _port, r7, events = wiring(monkeypatch)
        serving = asyncio.create_task(
            startup._serve_connected(native, worker, cancel_timeout_ms=1000)
        )
        await core.started.wait()
        core.wire.put_nowait(start())
        await core.next()
        r7.cancel_release.clear()
        serving.cancel()
        await r7.cancel_entered.wait()
        serving.cancel()
        assert worker._shutdown_task is not None
        assert not worker._shutdown_task.cancelled()
        assert not core.closed.is_set()
        r7.cancel_release.set()
        with pytest.raises(asyncio.CancelledError):
            await serving
        assert events.index("r7_terminal_cleanup") < events.index("core_closed")
        assert not r7.cancelled_reader_before_cleanup
        assert_retired(worker)

    run_unit(exercise())


def test_shared_shutdown_callers_reuse_one_cleanup_and_keep_pending_start_owned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        _native, worker, core, port, r7, _events = wiring(monkeypatch)
        port.release.clear()
        running = asyncio.create_task(worker.run())
        core.controls.put_nowait(start())
        await port.entered.wait()
        assert worker._pair is not None
        opening = worker._pair.opening
        r7.cancel_release.clear()
        first = asyncio.create_task(worker.shutdown())
        port.release.set()
        await r7.cancel_entered.wait()
        owner = worker._shutdown_task
        assert owner is not None
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert not owner.cancelled()
        assert not opening.cancelled()
        second = asyncio.create_task(worker.shutdown())
        r7.cancel_release.set()
        await second
        await running
        assert worker._shutdown_task is owner
        assert r7.cancel_calls == 1
        assert_retired(worker)

    run_unit(exercise())


@pytest.mark.parametrize("failure", ["refusal", "timeout"])
def test_failed_cleanup_is_held_and_local_io_is_retired_without_clean_helper_claim(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        native, worker, core, _port, r7, _events = wiring(monkeypatch, milliseconds=10)
        serving = asyncio.create_task(
            startup._serve_connected(native, worker, cancel_timeout_ms=10)
        )
        await core.started.wait()
        core.wire.put_nowait(start())
        await core.next()
        if failure == "refusal":
            r7.refuse_cleanup = True
        else:
            r7.cancel_release.clear()
        serving.cancel()
        with pytest.raises(startup.StartupHeldError) as caught:
            await serving
        assert caught.value.code is startup.StartupCode.SHUTDOWN_UNCONFIRMED
        assert worker.last_refusal == "signin_cleanup_unconfirmed"
        assert not r7.cleaned
        assert r7.closed.is_set()
        assert core.closed.is_set()
        assert not r7.cancelled_reader_before_cleanup  # The failure close delivered EOF instead.
        assert_retired(worker)
        assert worker._pair is not None  # Diagnostic debt is retained; no fake clean state.
        assert r7.cancel_calls == 1

    run_unit(exercise())


class UnixUnconfirmed:
    """Actual Unix IO, with no helper cleanup/official login backend at all."""

    session_id = NATIVE

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader, self.writer = reader, writer
        self.initial = True
        self.started = asyncio.Event()
        self.eof = asyncio.Event()

    async def receive(self) -> RelayEvent:
        if self.initial:
            self.initial = False
            return RelayEvent(NATIVE, SignInState.STARTING)
        self.started.set()
        if await self.reader.read(1) == b"":
            self.eof.set()
        raise ControlWorkerError("actual_local_eof_is_not_helper_cleanup")

    async def code(self, pasted: str) -> None:
        del pasted
        raise ControlWorkerError("no_unit_code_backend")

    async def cancel(self) -> RelayEvent:
        raise ControlWorkerError("no_helper_cleanup_backend")

    async def aclose(self) -> None:
        self.writer.close()
        await self.writer.wait_closed()


def test_actual_unix_failure_close_delivers_eof_and_never_claims_helper_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        peer_eof, finished = asyncio.Event(), asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                assert await reader.read(1) == b""
                peer_eof.set()
            finally:
                writer.close()
                await writer.wait_closed()
                finished.set()

        listener = await asyncio.start_unix_server(server, str(tmp_path / "unit-r7.sock"))
        reader, writer = await asyncio.open_unix_connection(str(tmp_path / "unit-r7.sock"))
        connection = UnixUnconfirmed(reader, writer)
        native, worker, core, _port, _r7, _events = wiring(
            monkeypatch, milliseconds=20, connection=connection
        )
        serving = asyncio.create_task(
            startup._serve_connected(native, worker, cancel_timeout_ms=20)
        )
        try:
            await core.started.wait()
            core.wire.put_nowait(start())
            await core.next()
            await connection.started.wait()
            serving.cancel()
            with pytest.raises(startup.StartupHeldError) as caught:
                await serving
            assert caught.value.code is startup.StartupCode.SHUTDOWN_UNCONFIRMED
            assert worker.last_refusal == "signin_cleanup_unconfirmed"
            assert writer.is_closing()
            await peer_eof.wait()
            assert connection.eof.is_set()
            assert_retired(worker)
        finally:
            writer.close()
            await writer.wait_closed()
            listener.close()
            await listener.wait_closed()
            await finished.wait()

    run_unit(exercise())


def _bootstrap_admission(
    monkeypatch: pytest.MonkeyPatch,
    settings: startup.StartupSettings,
    spec: ProviderSpec,
    native_clock: SystemClock,
    events: list[str],
) -> None:
    def process_guard_bypass() -> None:
        events.append("declared_guard_bypass")

    def actual_uid_only(_provider: ProviderId) -> int:
        events.append("declared_uid_admission_bypass")
        return os.geteuid()  # ACTUAL test uid, never a forged production uid.

    def clock() -> SystemClock:
        events.append("one_clock")
        return native_clock

    def observe(
        provider: ProviderId,
        *,
        now_mono_ns: int,
        max_age_ms: int,
    ) -> startup.InstalledCliObservation:
        assert provider is settings.provider
        assert now_mono_ns > 0
        assert max_age_ms == settings.observation_max_age_ms
        events.append("declared_installed_data")
        return startup.InstalledCliObservation(spec, spec.version_pin, TREE)

    monkeypatch.setattr(startup, "guard_process", process_guard_bypass)
    monkeypatch.setattr(startup, "require_runner_uid", actual_uid_only)
    monkeypatch.setattr(startup, "SystemClock", clock)
    monkeypatch.setattr(startup, "installed_cli", observe)


def bootstrap_wiring(
    monkeypatch: pytest.MonkeyPatch,
    *,
    acknowledge: bool,
) -> tuple[
    startup.StartupSettings,
    list[str],
    asyncio.Event,
    asyncio.Event,
    list[InvocationSession],
    list[ControlWorker],
    asyncio.Event,
]:
    events: list[str] = []
    entered, released = asyncio.Event(), asyncio.Event()
    pump_started = asyncio.Event()
    if acknowledge:
        released.set()
    sessions: list[InvocationSession] = []
    workers: list[ControlWorker] = []
    spec = dataclasses.replace(PINNED, tree_sha256=TREE)
    settings = startup.StartupSettings(ProviderId.CLAUDE_CLI, transport(), 1000)
    native_clock = SystemClock()

    def make_session(
        installation: RunnerInstallation,
        hello: RunnerHello,
        owner_clock: Clock,
        configuration: InvocationTransport,
    ) -> InvocationSession:
        assert owner_clock is native_clock
        assert installation.spec is spec
        assert configuration is settings.transport
        native = InvocationSession(installation, hello, owner_clock, configuration)
        core = UnitCore(events)
        core.started = pump_started

        async def connect() -> None:
            events.append("connect")
            entered.set()
            await released.wait()
            if not acknowledge:
                raise OSError("unit_ack_failed")
            events.append("declared_ack")

        monkeypatch.setattr(native, "connect", connect)
        monkeypatch.setattr(native, "run", core.run)
        monkeypatch.setattr(native, "next_control", core.next_control)
        monkeypatch.setattr(native, "send_control", core.send_control)
        monkeypatch.setattr(native, "aclose", core.aclose)
        sessions.append(native)
        return native

    def make_worker(
        native: InvocationSession,
        selected: ProviderSpec,
        *,
        frame_timeout_ms: int,
        cancel_timeout_ms: int,
    ) -> ControlWorker:
        assert "declared_ack" in events
        assert native is sessions[0]
        assert selected is spec
        assert frame_timeout_ms == settings.transport.core_frame_timeout_ms
        assert cancel_timeout_ms == settings.transport.cancel_timeout_ms
        events.append("worker_constructed")
        worker = ControlWorker(
            native,
            selected,
            frame_timeout_ms=frame_timeout_ms,
            cancel_timeout_ms=cancel_timeout_ms,
            transport=UnitTransport(UnitR7(events)),
        )
        workers.append(worker)
        return worker

    _bootstrap_admission(monkeypatch, settings, spec, native_clock, events)
    monkeypatch.setattr(startup, "InvocationSession", make_session)
    monkeypatch.setattr(startup, "ControlWorker", make_worker)
    return settings, events, entered, released, sessions, workers, pump_started


@pytest.mark.parametrize("failure", ["refused", "cancelled"])
def test_bootstrap_never_starts_service_tasks_before_the_actual_connect_boundary_returns(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        settings, events, entered, released, sessions, workers, _pump_started = bootstrap_wiring(
            monkeypatch, acknowledge=False
        )
        running = asyncio.create_task(startup.bootstrap(settings))
        await entered.wait()
        assert workers == []
        assert "pump_started" not in events
        if failure == "refused":
            released.set()
            with pytest.raises(OSError, match="unit_ack_failed"):
                await running
        else:
            running.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running
        assert len(sessions) == 1
        assert workers == []
        assert events.count("connect") == 1
        assert events.count("core_closed") == 1

    run_unit(exercise())


def test_bootstrap_uses_one_clock_hello_session_and_existing_finite_budgets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        settings, events, entered, _released, sessions, workers, pump_started = bootstrap_wiring(
            monkeypatch, acknowledge=True
        )
        running = asyncio.create_task(startup.bootstrap(settings))
        await entered.wait()
        # The receive pump starts after the worker is constructed, without a
        # second connect, clock or fake active-account producer.
        await pump_started.wait()
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert len(sessions) == 1
        assert len(workers) == 1
        assert events.count("one_clock") == 1
        assert events.count("connect") == 1
        assert events.count("worker_constructed") == 1
        assert events.count("core_closed") == 1
        assert events.index("declared_ack") < events.index("worker_constructed")
        assert workers[0]._session is sessions[0]
        assert_retired(workers[0])

    run_unit(exercise())


@pytest.mark.parametrize("failure", ["group", "cleanup_refused"])
def test_main_keeps_held_diagnostics_fixed_without_exception_group_tracebacks(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = startup.StartupSettings(ProviderId.CLAUDE_CLI, transport(), 1000)

    async def held(_settings: startup.StartupSettings) -> None:
        native, worker, core, _port, r7, _events = wiring(monkeypatch, milliseconds=20)
        serving = asyncio.create_task(
            startup._serve_connected(native, worker, cancel_timeout_ms=20)
        )
        if failure == "cleanup_refused":
            core.wire.put_nowait(start())
            await core.next()
            r7.refuse_cleanup = True
        core.wire.put_nowait("group")
        await serving

    monkeypatch.setattr(startup, "guard_process", lambda: None)
    monkeypatch.setattr(startup, "parse_settings", lambda _argv: settings)
    monkeypatch.setattr(startup, "bootstrap", held)
    assert startup.main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    expected = "SHUTDOWN_UNCONFIRMED" if failure == "cleanup_refused" else "CORE_LINK_UNAVAILABLE"
    assert captured.err == "HELD:" + expected + "\n"


def test_constructor_failure_closes_the_connected_session_before_service_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        settings, events, _entered, _released, sessions, workers, _started = bootstrap_wiring(
            monkeypatch, acknowledge=True
        )

        def failed(
            native: InvocationSession,
            selected: ProviderSpec,
            *,
            frame_timeout_ms: int,
            cancel_timeout_ms: int,
        ) -> ControlWorker:
            del native, selected, frame_timeout_ms, cancel_timeout_ms
            raise ControlWorkerError("foreign-constructor-detail")

        monkeypatch.setattr(startup, "ControlWorker", failed)
        with pytest.raises(startup.StartupHeldError) as caught:
            await startup.bootstrap(settings)
        assert caught.value.code is startup.StartupCode.CONTROL_WORKER_UNAVAILABLE
        assert len(sessions) == 1
        assert workers == []
        assert "pump_started" not in events
        assert events.count("core_closed") == 1

    run_unit(exercise())
