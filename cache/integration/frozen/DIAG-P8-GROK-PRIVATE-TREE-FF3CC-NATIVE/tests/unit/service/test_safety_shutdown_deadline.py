"""Configured total shutdown deadline, actual server lifecycle, cooperative DATA hold.

No native role/authority proof. The frozen close method is not replaced; its real
owned cleanup is held at an Event before forwarding, then released for leak-free
finalization even when the deadline assertion fails.
"""

import asyncio
import os
from pathlib import Path

import pytest

from tests.unit.service.test_app import settings_at
from tests.unit.service.test_server import FakePublicHub, health
from trader.sys.service.server import CoreServer


def test_configured_shutdown_deadline_returns_before_cooperative_cleanup_is_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = settings_at(tmp_path, shutdown_s=1)
    budget = settings.bootstrap.service.shutdown_timeout_s
    assert budget == 1
    path = Path(settings.bootstrap.paths.run_dir) / "deadline.sock"
    server = CoreServer(FakePublicHub(), health, path=path, socket_gid=os.getgid())
    disposed: list[tuple[int, int, bool]] = []

    def dispose() -> None:
        disposed.append((server.active_clients, len(server._writers), path.exists()))

    server.own_shutdown(dispose)

    async def case() -> None:
        await server.start()
        started, release, expired = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original = server._close_owned

        async def held_cleanup() -> None:
            started.set()
            await release.wait()
            await original()

        monkeypatch.setattr(server, "_close_owned", held_cleanup)
        deadline = asyncio.timeout(budget)

        async def shutdown() -> None:
            async with deadline:
                await server.close()

        closing = asyncio.create_task(shutdown())
        timer: asyncio.TimerHandle | None = None
        try:
            await started.wait()
            when = deadline.when()
            assert when is not None
            timer = asyncio.get_running_loop().call_at(when, expired.set)
            await expired.wait()
            for _ in range(8):
                await asyncio.sleep(  # guard-ok: 8 turns; cleanup held
                    0
                )  # Exactly finite loop turns, no added grace period.
            assert deadline.expired()
            assert not release.is_set()
            assert disposed == []  # No resource disposal before actual task quiescence.
            assert closing.done()  # Total service deadline must not wait for this Event.
            with pytest.raises(TimeoutError):
                await closing
        finally:
            if timer is not None:
                timer.cancel()
            release.set()
            await asyncio.gather(closing, return_exceptions=True)
            await server.close()
            assert server.active_clients == 0
            assert not server._writers
            assert not path.exists()
            assert disposed == [(0, 0, False)]

    asyncio.run(case())
