"""Service failure-port lifetime over the actual bootstrap and Store.

Public Hub and vault assessment are explicit unit ports, not native readiness.
No exchange connection, credential or financial authority is supplied here.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import FakeWiring, make_ports, settings_at
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("worker", [False, True])
def test_native_failure_halts_service_and_preserves_original_after_owned_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker: bool
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    events: list[str] = []
    ports = replace(make_ports(events, clock=clock), store=store, bootstrap=bootstrap)
    failure = OSError("declared native input failure")
    halted = asyncio.Event()

    async def start() -> None:
        # The real service must register its failure owner before preflight.
        handler = bootstrap._runtime_failure_port
        assert handler is not None, "actual service runtime failure port was never bound"
        notified = asyncio.Event()
        if worker:
            await asyncio.to_thread(handler, failure)
        else:
            handler(failure)
        asyncio.get_running_loop().call_soon(notified.set)
        await notified.wait()

    wiring = cast("FakeWiring", ports.wiring)
    monkeypatch.setattr(wiring.hub, "start", start)

    async def scenario() -> None:
        with pytest.raises(OSError, match="declared native input failure") as caught:
            await asyncio.wait_for(
                app.run_service(settings, ports, stop=halted),
                FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            )
        assert caught.value is failure
        assert halted.is_set()
        assert bootstrap.workers_retired
        assert store._closed
        assert "vault.close" in events

    try:
        asyncio.run(scenario())
    finally:
        # Keep the real preflight/Store owners retired on a failed assertion too.
        asyncio.run(bootstrap.reap())
        store.close()


@pytest.mark.parametrize("native_primary", [False, True])
@pytest.mark.parametrize("late_origin", ["vault", "writer"])
def test_native_error_during_cleanup_remains_visible_with_the_original_primary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    native_primary: bool,
    late_origin: str,
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    events: list[str] = []
    ports = replace(make_ports(events, clock=clock), store=store, bootstrap=bootstrap)
    wiring = cast("FakeWiring", ports.wiring)
    original = OSError("declared original native or startup failure")
    late = OSError("declared native failure during owned cleanup")

    async def start() -> None:
        if not native_primary:
            raise original
        handler = bootstrap._runtime_failure_port
        assert handler is not None
        handler(original)
        notified = asyncio.Event()
        asyncio.get_running_loop().call_soon(notified.set)
        await notified.wait()

    async def scenario() -> None:
        with monkeypatch.context() as patch:
            patch.setattr(wiring.hub, "start", start)
            close = ports.vault.close if late_origin == "vault" else store.close

            def late_close() -> None:
                close()
                handler = bootstrap._runtime_failure_port
                assert handler is not None
                handler(late)

            patch.setattr(ports.vault if late_origin == "vault" else store, "close", late_close)
            with pytest.raises(
                OSError, match="declared original native or startup failure"
            ) as caught:
                await asyncio.wait_for(
                    app.run_service(settings, ports), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
            assert caught.value is original
            cause = original.__cause__
            assert cause is late or (
                isinstance(cause, BaseExceptionGroup) and late in cause.exceptions
            )
            assert bootstrap.workers_retired
            assert store._closed

    try:
        asyncio.run(scenario())
    finally:
        asyncio.run(bootstrap.reap())
        store.close()


def test_native_cleanup_retains_previous_cause_and_group_without_primary_cycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path)
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    bootstrap = ProductionExecutionBootstrap(settings, store)
    ports = replace(make_ports([], clock=clock), store=store, bootstrap=bootstrap)
    wiring = cast("FakeWiring", ports.wiring)
    original = OSError("startup failure")
    previous = ValueError("original cause")
    late = OSError("late native failure")
    cleanup = RuntimeError("vault cleanup failure")

    async def start() -> None:
        raise original from previous

    def close() -> None:
        handler = bootstrap._runtime_failure_port
        assert handler is not None
        handler(late)
        raise ExceptionGroup("actual cleanup failures", [original, cleanup])

    def leaves(error: BaseException) -> list[BaseException]:
        if isinstance(error, BaseExceptionGroup):
            return [leaf for member in error.exceptions for leaf in leaves(member)]
        return [error]

    async def scenario() -> None:
        with monkeypatch.context() as patch:
            patch.setattr(wiring.hub, "start", start)
            patch.setattr(ports.vault, "close", close)
            with pytest.raises(OSError, match="startup failure") as caught:
                await asyncio.wait_for(
                    app.run_service(settings, ports), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
            assert caught.value is original
            cause = original.__cause__
            assert cause is not None
            items = leaves(cause)
            assert len(items) == 3
            assert all(
                any(item is expected for item in items) for expected in (previous, late, cleanup)
            )
            assert all(item is not original for item in items)
            assert bootstrap.workers_retired
            assert store._closed

    try:
        asyncio.run(scenario())
    finally:
        asyncio.run(bootstrap.reap())
        store.close()
