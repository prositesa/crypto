"""UNRUN service power binding over actual Store/records; public transport ports are explicit."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from threading import Event, get_ident
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import FakeWiring, make_ports, settings_at
from trader.config.keys import RUNTIME_HEARTBEAT_INTERVAL_S
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.alive import read_power_alive
from trader.sys.power.crash_log import read_crash_log
from trader.sys.power.power_start import PowerClock, StartStamps
from trader.sys.power.runtime import PowerRecords
from trader.sys.service import app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.retained_job import RetainedJob
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from contextvars import Context
    from pathlib import Path
    from threading import Lock

    from trader.store.connection import WriterConnection
    from trader.store.migrate import SchemaFact
    from trader.store.settings import DatabaseSettings
    from trader_domain.health_wire import CoreHealth

_BOOT = "123e4567-e89b-12d3-a456-426614174000"
_UTC = 1_800_000_000_000_000_000
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _errors(error: BaseException) -> tuple[BaseException, ...]:
    pending, result, seen = [error], [], set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        result.append(current)
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
        if current.__cause__ is not None:
            pending.append(current.__cause__)
    return tuple(result)


def _ports(events: list[str], clock: ManualClock, store: ExecutionStoreRuntime) -> app.ServicePorts:
    return replace(
        make_ports(events, clock=clock),
        store=store,
        power_clock=PowerClock(utc_ns=clock.now_utc_ns, mono_ns=clock.monotonic_ns),
    )


def _open(store: ExecutionStoreRuntime, directory: Path) -> None:
    store.open_writer(core_database_settings(directory), wait_for_dead_holder=True)


def _clean(directory: Path) -> bool:
    log = read_crash_log(directory, owner_uid=os.geteuid())
    assert log is not None
    return log.entries[-1].clean_stop


def _records(resources: app._ResourceClose) -> PowerRecords | None:
    return resources.power


def test_system_boottime_is_separate_and_preserves_original_monotonic_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def boottime(clock_id: int) -> int:
        calls.append(clock_id)
        return 987_654_321

    monkeypatch.setattr(time, "clock_gettime_ns", boottime)
    monkeypatch.setattr(time, "monotonic_ns", lambda: 123)
    clock = SystemClock()
    assert clock.boottime_ns() == 987_654_321
    assert calls == [time.CLOCK_BOOTTIME]
    assert clock.monotonic_ns() == 123

    def unavailable(_clock_id: int) -> int:
        raise OSError("BOOTTIME unavailable")

    monkeypatch.setattr(time, "clock_gettime_ns", unavailable)
    with pytest.raises(OSError, match="BOOTTIME unavailable"):
        clock.boottime_ns()
    assert clock.monotonic_ns() == 123


def test_captured_start_is_propagated_without_reading_a_later_clock_pair(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    start = StartStamps(boot_id=_BOOT, utc_ns=_UTC, mono_ns=100 * NS_PER_S)

    def later_read() -> int:
        pytest.fail("captured start must not be replaced by a later clock read")

    records = PowerRecords(
        tmp_path,
        owner_uid=os.geteuid(),
        boot_id=_BOOT,
        clock=PowerClock(utc_ns=later_read, mono_ns=later_read),
        precision_s=5,
        start=start,
    )
    try:
        log = read_crash_log(tmp_path, owner_uid=os.geteuid())
        assert log is not None
        assert log.entries[-1].start_utc_ns == start.utc_ns
        assert log.entries[-1].start_mono_ns == start.mono_ns
        assert records.evidence.restart.boot_class is None
        assert records.evidence.restart.window is None
    finally:
        records.close(clean_stop=False)


def test_binding_uses_actual_validated_core_directory_and_original_start_stamps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path / "configured")
    actual = tmp_path / "actual-state"
    actual.mkdir(mode=0o700)
    clock = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    resources = app._ResourceClose(_ports([], clock, store))
    monkeypatch.setattr(app, "read_boot_id", lambda: _BOOT)
    try:
        resources.capture_power_start()
        clock.advance_ns(17 * NS_PER_S)  # Supplied fixture time, not a measured wait or policy.
        with pytest.raises(RuntimeError, match="VALIDATED_CORE_DIRECTORY"):
            resources.bind_power(precision_s=settings.get(RUNTIME_HEARTBEAT_INTERVAL_S))
        assert not (actual / "crashes.json").exists()
        _open(store, actual)
        resources.bind_power(precision_s=settings.get(RUNTIME_HEARTBEAT_INTERVAL_S))
        assert resources.power is not None
        resources.power_tick()
        assert not (settings.bootstrap.data_path() / "crashes.json").exists()
        log = read_crash_log(actual, owner_uid=os.geteuid())
        alive = read_power_alive(actual, owner_uid=os.geteuid())
        assert log is not None
        assert alive is not None
        assert log.entries[-1].start_utc_ns == _UTC
        assert log.entries[-1].start_mono_ns == 100 * NS_PER_S
        assert alive.ts_utc_ns == _UTC + 17 * NS_PER_S
        assert alive.ts_mono_ns == 117 * NS_PER_S
        assert not _clean(actual)
        asyncio.run(resources.close())
        assert _clean(actual)
        assert store._closed
    finally:
        store.close()


def test_service_captures_before_real_preflight_and_ticks_only_after_storage_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path)
    directory = settings.bootstrap.data_path()
    clock = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    events: list[str] = []
    ports = _ports(events, clock, store)
    original_open, original_beat = ExecutionStoreRuntime.open_writer, app.Heartbeat.write
    halted = asyncio.Event()
    monkeypatch.setattr(app, "read_boot_id", lambda: _BOOT)

    def opened(
        actual: ExecutionStoreRuntime, proposed: DatabaseSettings, *, wait_for_dead_holder: bool
    ) -> SchemaFact:
        assert not (directory / "crashes.json").exists()
        assert not (directory / "alive.json").exists()
        clock.advance_ns(17 * NS_PER_S)
        result = original_open(actual, proposed, wait_for_dead_holder=wait_for_dead_holder)
        events.append("validated.core")
        return result

    def beat(heartbeat: app.Heartbeat, health: CoreHealth) -> None:
        assert "validated.core" in events
        assert read_power_alive(directory, owner_uid=os.geteuid()) is not None
        original_beat(heartbeat, health)
        halted.set()

    monkeypatch.setattr(ExecutionStoreRuntime, "open_writer", opened)
    monkeypatch.setattr(app.Heartbeat, "write", beat)
    try:
        assert asyncio.run(app.run_service(settings, ports, stop=halted)) == 0
        log = read_crash_log(directory, owner_uid=os.geteuid())
        assert log is not None
        assert log.entries[-1].start_utc_ns == _UTC
        assert log.entries[-1].start_mono_ns == 100 * NS_PER_S
        assert log.entries[-1].clean_stop
        assert events[-1] == "vault.close"
        assert store._closed
    finally:
        store.close()


def test_retained_preflight_has_no_power_files_until_actual_original_store_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    clock = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    ports = _ports([], clock, store)
    entered, release = Event(), Event()
    monkeypatch.setattr(app, "read_boot_id", lambda: _BOOT)

    async def scenario() -> None:
        resources = app._ResourceClose(ports)
        resources.capture_power_start()
        job = RetainedJob[None](clock, wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        resources.market.push_async_callback(job.reap)

        def preflight() -> None:
            entered.set()
            assert release.wait(_WAIT_S)
            _open(store, tmp_path)

        job.start(
            preflight,
            deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        )

        async def startup() -> None:
            await job.quiesce()
            resources.bind_power(precision_s=5)

        resources.startup = asyncio.create_task(startup())
        try:
            assert await asyncio.to_thread(entered.wait, _WAIT_S)
            resources.power_tick()  # The existing optional tick while startup is retained.
            assert _records(resources) is None
            assert not (tmp_path / "alive.json").exists()
            assert not (tmp_path / "crashes.json").exists()
            release.set()
            await resources.startup
            assert _records(resources) is not None
            resources.power_tick()
            await resources.close()
            assert job.physical_reaped
            assert store._closed
            assert _clean(tmp_path)
        finally:
            release.set()
            await resources.close()

    try:
        asyncio.run(scenario())
    finally:
        store.close()


def test_clean_stop_waits_for_actual_pulse_completion_without_another_heartbeat_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    clock = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    ports = _ports([], clock, store)
    _open(store, tmp_path)
    monkeypatch.setattr(app, "read_boot_id", lambda: _BOOT)
    native_pulse = app._pulse

    async def scenario() -> None:
        resources = app._ResourceClose(ports)
        resources.capture_power_start()
        resources.bind_power(precision_s=5)
        stop, entered, returned, release = (asyncio.Event() for _ in range(4))

        async def retained_pulse(
            halted: asyncio.Event,
            heartbeat: app.Heartbeat,
            health: app.HealthState,
            interval_s: int,
            *,
            power_tick: Callable[[], None] | None = None,
        ) -> None:
            entered.set()
            await native_pulse(halted, heartbeat, health, interval_s, power_tick=power_tick)
            returned.set()
            await release.wait()

        monkeypatch.setattr(app, "_pulse", retained_pulse)
        with closing(app.Heartbeat(tmp_path)) as heartbeat:
            pulse = asyncio.create_task(resources.pulse(stop, heartbeat, app.HealthState(ports), 5))
            close_observer: asyncio.Task[None] | None = None
            try:
                await entered.wait()
                close_observer = asyncio.create_task(resources.close())
                await returned.wait()
                assert stop.is_set()
                assert resources._task is not None
                assert not resources._task.done()
                assert not _clean(tmp_path)
                assert not store._closed
                release.set()
                await pulse
                await close_observer
                assert _clean(tmp_path)
            finally:
                release.set()
                stop.set()
                await pulse
                if close_observer is not None:
                    await close_observer

    try:
        asyncio.run(scenario())
    finally:
        store.close()


def test_cancelled_close_observer_does_not_mark_clean_before_actual_writer_join(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path.chmod(0o700)
    clock = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    ports = _ports([], clock, store)
    _open(store, tmp_path)
    writer = store.core_writer
    entered, release, close_entered = Event(), Event(), Event()
    native_close = ExecutionStoreRuntime.close
    monkeypatch.setattr(app, "read_boot_id", lambda: _BOOT)

    def blocked(_writer: object) -> None:
        entered.set()
        assert release.wait(_WAIT_S)

    def close(actual: ExecutionStoreRuntime) -> None:
        close_entered.set()
        native_close(actual)

    monkeypatch.setattr(ExecutionStoreRuntime, "close", close)

    async def scenario() -> None:
        resources = app._ResourceClose(ports)
        resources.capture_power_start()
        resources.bind_power(precision_s=5)
        resources.power_tick()
        borrowed = asyncio.get_running_loop().run_in_executor(None, writer.call, blocked)
        try:
            assert await asyncio.to_thread(entered.wait, _WAIT_S)
            observer = asyncio.create_task(resources.close())
            assert await asyncio.to_thread(close_entered.wait, _WAIT_S)
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer
            assert not _clean(tmp_path)
            assert resources._task is not None
            assert not resources._task.done()
            release.set()
            await borrowed
            await resources._task
            assert _clean(tmp_path)
            assert writer._writer is None
            assert all(not thread.is_alive() for thread in writer._executor._threads)
        finally:
            release.set()
            await borrowed
            await resources.close()

    try:
        asyncio.run(scenario())
    finally:
        native_close(store)


def test_actual_primary_and_all_independent_cleanup_failures_keep_unclean_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path)
    clock = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    ports = _ports([], clock, store)
    wiring = cast("FakeWiring", ports.wiring)
    primary = OSError("actual service body failure")
    store_error, vault_error, power_error = (
        RuntimeError("reported after actual Store close"),
        ValueError("vault close failure"),
        OSError("reported after actual power descriptor closes"),
    )
    original_store, original_power = ExecutionStoreRuntime.close, PowerRecords.close
    requested: list[bool] = []

    async def start() -> None:
        raise primary

    def store_close(actual: ExecutionStoreRuntime) -> None:
        original_store(actual)
        raise store_error

    def vault_close() -> None:
        raise vault_error

    def power_close(records: PowerRecords, *, clean_stop: bool) -> object:
        requested.append(clean_stop)
        original_power(records, clean_stop=clean_stop)
        raise power_error

    monkeypatch.setattr(app, "read_boot_id", lambda: _BOOT)
    monkeypatch.setattr(wiring.hub, "start", start)
    monkeypatch.setattr(ExecutionStoreRuntime, "close", store_close)
    monkeypatch.setattr(ports.vault, "close", vault_close)
    monkeypatch.setattr(PowerRecords, "close", power_close)
    try:
        with pytest.raises(OSError, match="actual service body failure") as caught:
            asyncio.run(app.run_service(settings, ports))
        assert caught.value is primary
        errors = _errors(caught.value)
        assert all(error in errors for error in (store_error, vault_error, power_error))
        assert requested == [False]
        assert not _clean(settings.bootstrap.data_path())
        assert store._closed
    finally:
        original_store(store)


def test_actual_worker_report_is_retained_before_its_loop_callback_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    ports = replace(
        make_ports([], clock=clock),
        store=store,
        bootstrap=bootstrap,
        power_clock=PowerClock(utc_ns=clock.now_utc_ns, mono_ns=clock.boottime_ns),
    )
    wiring = cast("FakeWiring", ports.wiring)
    primary, late = OSError("actual startup failure"), RuntimeError("actual joined worker report")
    native_store_close, native_power_close = ExecutionStoreRuntime.close, PowerRecords.close
    requested: list[bool] = []

    async def start() -> None:
        raise primary

    def store_close(actual: ExecutionStoreRuntime) -> None:
        native_store_close(actual)
        handler = bootstrap._runtime_failure_port
        assert handler is not None
        handler(late)  # The real Store-close worker reports before its actual return/join.

    def power_close(records: PowerRecords, *, clean_stop: bool) -> object:
        requested.append(clean_stop)
        return native_power_close(records, clean_stop=clean_stop)

    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        native_schedule = loop.call_soon_threadsafe
        queued: list[tuple[Callable[..., object], tuple[object, ...]]] = []
        notified = asyncio.Event()

        def schedule(
            callback: Callable[..., object], *args: object, context: Context | None = None
        ) -> asyncio.Handle:
            if getattr(callback, "__name__", None) == "receive_failure":
                queued.append((callback, args))
                return native_schedule(notified.set, context=context)
            return native_schedule(callback, *args, context=context)

        with monkeypatch.context() as patch:
            patch.setattr(loop, "call_soon_threadsafe", schedule)
            patch.setattr(wiring.hub, "start", start)
            patch.setattr(ExecutionStoreRuntime, "close", store_close)
            patch.setattr(PowerRecords, "close", power_close)
            with pytest.raises(OSError, match="actual startup failure") as caught:
                await asyncio.wait_for(app.run_service(settings, ports), _WAIT_S)
            assert caught.value is primary
            assert queued  # Its original loop-owned receive_failure has NOT executed.
            assert late in _errors(caught.value)
            assert requested == [False]
            assert not _clean(settings.bootstrap.data_path())
            assert bootstrap.workers_retired
            assert store._closed
            for callback, args in queued:
                callback(*args)

    try:
        asyncio.run(scenario())
    finally:
        native_store_close(store)


def test_next_due_power_tick_is_not_admitted_after_actual_core_worker_failure(  # noqa: PLR0915 -- Keep the actual service, worker report and both durable tick observations in one causal control.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The receiver remains queued: stopping=False cannot hide the admission race."""
    settings = settings_at(tmp_path)
    precision_ns = settings.get(RUNTIME_HEARTBEAT_INTERVAL_S) * NS_PER_S
    core_clock = SystemClock()
    power_input = ManualClock(_UTC, 100 * NS_PER_S)
    store = ExecutionStoreRuntime(core_clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    ports = replace(
        make_ports([], clock=core_clock),
        store=store,
        bootstrap=bootstrap,
        power_clock=PowerClock(utc_ns=power_input.now_utc_ns, mono_ns=power_input.monotonic_ns),
    )
    wiring = cast("FakeWiring", ports.wiring)
    captured: list[app._ResourceClose] = []
    failures: list[sqlite3.DatabaseError] = []
    native_init = app._ResourceClose.__init__
    native_fsync = os.fsync

    def created(
        resources: app._ResourceClose,
        actual: app.ServicePorts,
        *,
        halted: asyncio.Event | None = None,
        runtime_failures: Sequence[BaseException] = (),
        failure_lock: Lock | None = None,
    ) -> None:
        native_init(
            resources,
            actual,
            halted=halted,
            runtime_failures=runtime_failures,
            failure_lock=failure_lock,
        )
        captured.append(resources)

    async def scenario() -> None:  # noqa: PLR0915 -- The same service loop owns the queued report and all physical joins.
        loop = asyncio.get_running_loop()
        native_schedule = loop.call_soon_threadsafe
        queued: list[tuple[Callable[..., object], tuple[object, ...]]] = []
        report_queued = asyncio.Event()
        halted = asyncio.Event()

        def schedule(
            callback: Callable[..., object], *args: object, context: Context | None = None
        ) -> asyncio.Handle:
            if failures and args and args[0] is failures[0]:
                queued.append((callback, args))
                # Deliver only the test's observation event. The original bound
                # receive_failure remains retained, so it cannot set stopping yet.
                return native_schedule(report_queued.set, context=context)
            return native_schedule(callback, *args, context=context)

        async def start() -> None:  # noqa: PLR0915 -- Positive durable tick, actual worker report, then blocked due tick before its receiver.
            assert len(captured) == 1
            resources = captured[0]
            assert isinstance(resources.power, PowerRecords)
            assert not resources.stopping
            assert not resources._failure_snapshot()
            assert not halted.is_set()
            path = settings.bootstrap.data_path() / "alive.json"
            assert not path.exists()
            sync_calls: list[int] = []

            def sync(fd: int) -> None:
                sync_calls.append(fd)
                native_fsync(fd)

            with monkeypatch.context() as tick_patch:
                tick_patch.setattr(os, "fsync", sync)
                power_input.advance_ns(precision_ns)
                resources.power_tick()  # Positive real file+directory durable write.
                assert len(sync_calls) >= 2
                previous = read_power_alive(path.parent, owner_uid=os.geteuid())
                assert previous is not None
                assert previous.ts_mono_ns == power_input.monotonic_ns()
                assert previous.ts_utc_ns == power_input.now_utc_ns()
                body = path.read_bytes()
                before = path.stat()
                names = {entry.name for entry in path.parent.iterdir()}
                handler = bootstrap._runtime_failure_port
                assert handler is not None
                owner = store.core_writer

                def fail_and_report(writer: WriterConnection) -> sqlite3.DatabaseError:
                    assert get_ident() == owner._owner
                    try:
                        writer.query("SELECT * FROM p19_absent_power_admission_probe")
                    except sqlite3.DatabaseError as error:
                        failures.append(error)
                        handler(error)  # Actual SQLite error from the original Core worker.
                        return error
                    pytest.fail("the real SQLite missing-table read did not fail")

                try:
                    actual = await asyncio.wait_for(
                        asyncio.to_thread(
                            owner.call,
                            fail_and_report,
                            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        ),
                        _WAIT_S,
                    )
                    await asyncio.wait_for(report_queued.wait(), _WAIT_S)
                    assert actual is failures[0]
                    assert queued
                    assert resources._failure_snapshot() == (actual,)
                    assert not resources.stopping
                    assert not halted.is_set()
                    power_input.advance_ns(precision_ns)
                    assert power_input.monotonic_ns() == previous.ts_mono_ns + precision_ns
                    assert power_input.now_utc_ns() == previous.ts_utc_ns + precision_ns
                    blocked_start = len(sync_calls)
                    resources.power_tick()  # Next DUE tick before the receive callback runs.
                    assert len(sync_calls) == blocked_start
                    assert path.read_bytes() == body
                    after = path.stat()
                    assert (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) == (
                        before.st_dev,
                        before.st_ino,
                        before.st_size,
                        before.st_mtime_ns,
                    )
                    assert {entry.name for entry in path.parent.iterdir()} == names
                    assert read_power_alive(path.parent, owner_uid=os.geteuid()) == previous
                    assert not resources.stopping
                finally:
                    for callback, args in queued:
                        callback(*args)

        with monkeypatch.context() as patch:
            patch.setattr(app._ResourceClose, "__init__", created)
            patch.setattr(loop, "call_soon_threadsafe", schedule)
            patch.setattr(wiring.hub, "start", start)
            try:
                with pytest.raises(sqlite3.DatabaseError, match="no such table") as caught:
                    await asyncio.wait_for(app.run_service(settings, ports, stop=halted), _WAIT_S)
                assert caught.value is failures[0]
                assert captured[0].closed
                assert bootstrap.workers_retired
                assert store._closed
                assert not _clean(settings.bootstrap.data_path())
            finally:
                await asyncio.wait_for(bootstrap.reap(), _WAIT_S)
                await asyncio.to_thread(store.close)

    try:
        asyncio.run(scenario())
    finally:
        store.close()
