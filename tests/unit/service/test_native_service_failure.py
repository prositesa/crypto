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
