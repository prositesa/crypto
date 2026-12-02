"""Actual endpoint/Store/EJ lifetimes with cooperative cleanup and business DATA.

RecordingAudit/Fallback, ManualClock, package/consent and market/vault ports are
explicit DATA, not native role, LIVE approval or actual production factory proof.
"""

from __future__ import annotations

import asyncio
import io
import os
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.control.support import RecordingAudit, RecordingFallback, consent, package
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_execution_store import actual_ports
from tests.unit.service.test_server import FakePublicHub, health
from trader.execution.ejournal import EmergencyJournal
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.control.authority import AuthorityState
from trader.sys.service import app
from trader.sys.service.server import CoreServer, PublicMarketHub

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader_domain.health_wire import CoreHealth


def test_actual_app_deadline_retains_whole_borrowed_stack_until_cleanup_finishes(  # noqa: PLR0915 -- One complete real-owner lifetime.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path, shutdown_s=1)
    prealloc = settings.values["exec.ejournal.prealloc_mb"]
    spares = settings.values["exec.ejournal.spare_files"]
    assert type(prealloc) is int
    assert type(spares) is int
    events: list[str] = []
    ports = actual_ports(settings, events, io.StringIO())
    assert type(ports.store) is ExecutionStoreRuntime
    store = ports.store
    directory = tmp_path / "emergency-DATA"
    directory.mkdir(mode=0o700)
    captured: list[tuple[CoreServer, AuthorityState, EmergencyJournal]] = []
    stops = {"ej": 0, "store": 0}
    real_store_close = store.close

    def close_store() -> None:
        stops["store"] += 1
        real_store_close()

    monkeypatch.setattr(store, "close", close_store)

    async def case() -> None:  # noqa: PLR0915 -- Keep before/after ownership oracles together.
        stop, release, entered, expired = (asyncio.Event() for _ in range(4))

        def factory(
            hub: PublicMarketHub,
            health: Callable[[], CoreHealth],
            *,
            path: Path,
            socket_gid: int,
            allowed_uids: frozenset[int],
        ) -> CoreServer:
            ej = EmergencyJournal(
                directory,
                "boot-DATA",
                store.clock,
                owner_uid=os.geteuid(),
                prealloc_mb=prealloc,
                spare_files=spares,
            )
            state = AuthorityState(
                audit=RecordingAudit(), fallback=RecordingFallback(), clock=store.clock
            )
            built = package()
            state.go_live(consent=consent(built), package=built, actor="HUMAN")
            server = CoreServer(
                hub, health, path=path, socket_gid=socket_gid, allowed_uids=allowed_uids
            )
            original = server._close_owned

            async def held() -> None:
                entered.set()
                await release.wait()
                await original()

            def dispose() -> None:
                stops["ej"] += 1
                ej.close()

            server.own_shutdown(dispose, before=state.end_lifetime)
            monkeypatch.setattr(server, "_close_owned", held)
            captured.append((server, state, ej))
            return server

        real_write = app.Heartbeat.write

        def pulse(heartbeat: app.Heartbeat, snapshot: CoreHealth) -> None:
            real_write(heartbeat, snapshot)
            stop.set()

        monkeypatch.setattr(app.Heartbeat, "write", pulse)
        service = asyncio.create_task(
            app.run_service(settings, replace(ports, server_factory=factory), stop=stop)
        )
        timer: asyncio.TimerHandle | None = None
        try:
            await entered.wait()
            timer = asyncio.get_running_loop().call_later(
                settings.bootstrap.service.shutdown_timeout_s, expired.set
            )
            await expired.wait()
            for _ in range(8):
                await asyncio.sleep(  # guard-ok: 8 turns; cleanup held
                    0
                )
            assert service.done()
            with pytest.raises(TimeoutError):
                await service
            server, state, ej = captured[0]
            assert server.shutdown_debt
            assert not state.live_authorized
            assert state.lva is None
            assert not ej._closed
            assert os.fstat(ej._file).st_size == ej.capacity
            assert store.core_writer.clock is store.clock
            assert stops == {"ej": 0, "store": 0}
            assert "hub.stop" not in events
            assert "transports.close" not in events
            assert "vault.close" not in events
        finally:
            if timer is not None:
                timer.cancel()
            release.set()
            await asyncio.gather(service, return_exceptions=True)
            if captured:
                await captured[0][0].close()
        server, state, ej = captured[0]
        assert not server.shutdown_debt
        assert not state.live_authorized
        assert ej._closed
        assert stops == {"ej": 1, "store": 1}
        assert "hub.stop" in events
        assert "transports.close" in events
        assert "vault.close" in events
        assert not server.path.exists()
        await server.close()
        assert stops == {"ej": 1, "store": 1}

    asyncio.run(case())


@pytest.mark.parametrize("stage", ["before", "cleanup", "dispose", "tail"])
def test_failed_cleanup_or_disposal_retains_debt_without_repeating_callbacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    server = CoreServer(
        FakePublicHub(), health, path=tmp_path / "fail.sock", socket_gid=os.getgid()
    )
    calls: list[str] = []

    def before() -> None:
        calls.append("end")
        if stage == "before":
            raise OSError("DATA revocation failed")

    def dispose() -> None:
        calls.append("dispose")
        if stage == "dispose":
            raise OSError("DATA disposal failed")

    async def tail() -> None:
        calls.append("tail")
        if stage == "tail":
            raise OSError("DATA tail failed")

    server.own_shutdown(dispose, before=before)
    server.after_quiescence(tail)

    async def case() -> None:
        await server.start()
        original = server._close_owned

        async def cleanup() -> None:
            await original()
            raise OSError("DATA cleanup failed")

        if stage == "cleanup":
            monkeypatch.setattr(server, "_close_owned", cleanup)
        for _ in range(2):
            with pytest.raises(OSError, match="DATA"):
                await server.close()
        assert server.shutdown_debt
        if stage == "before":
            assert server.path.exists()
            await original()  # Release the test endpoint; the failed owner keeps its debt.
        assert not server.path.exists()
        assert (
            calls
            == {
                "before": ["end"],
                "cleanup": ["end"],
                "dispose": ["end", "dispose"],
                "tail": ["end", "dispose", "tail"],
            }[stage]
        )

    asyncio.run(case())
