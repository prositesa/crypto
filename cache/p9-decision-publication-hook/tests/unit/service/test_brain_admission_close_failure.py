"""Actual factory close joins retain the original failure and retire real owners.

Only the existing installation/identity ownership profile is synthetic DATA.
Errors are injected after each selected original close has run; this tests the
service's exception/lifetime branches, not native STATUS or a paid CLI call.
"""

from __future__ import annotations

import asyncio
import errno
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as records
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Original bounded Unix-path fixture.
from tests.unit.service import test_brain_admission_factory as admission_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual tester-owned files; no protected production read.
from tests.unit.service.test_brain_account_production import _released
from trader.sys.service import brain
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from trader.config.settings import Settings


CleanupFault = Literal["none", "installation", "listener"]


@dataclass(slots=True)
class FailureData:
    primary: RuntimeError = field(
        default_factory=lambda: RuntimeError("declared original current owner close failure")
    )
    secondary: OSError = field(
        default_factory=lambda: OSError("declared secondary existing owner cleanup failure")
    )
    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)
    finished: list[str] = field(default_factory=list)


def _fail_after_close(
    original: Callable[[], Awaitable[None]], point: str, data: FailureData
) -> Callable[[], Awaitable[None]]:
    async def close() -> None:
        await original()
        data.finished.append(point)
        raise data.secondary

    return close


def _inject_failures(
    service: brain.BrainService,
    point: CleanupFault,
    data: FailureData,
    patch: pytest.MonkeyPatch,
) -> None:
    current, _canary = admission_data._assert_factory_owners(service)
    original = CurrentStatusOwner.close

    async def current_close(owner: CurrentStatusOwner) -> None:
        assert owner is current
        assert owner._closed
        assert service._canary is not None
        assert service._canary._closed
        data.entered.set()
        await data.release.wait()
        await original(owner)
        data.finished.append("current")
        raise data.primary

    patch.setattr(CurrentStatusOwner, "close", current_close)
    if point == "installation":
        installation = service._installation
        assert installation is not None
        patch.setattr(
            installation,
            "close",
            _fail_after_close(installation.close, "installation", data),
        )
    elif point == "listener":
        listener = service._status_listener
        assert listener is not None
        patch.setattr(listener, "close", _fail_after_close(listener.close, "listener", data))


def _assert_existing_owners_retired(
    service: brain.BrainService,
    tasks: tuple[asyncio.Task[None], ...],
    status_directory_fd: int,
    settings: Settings,
    clock: ManualClock,
    root: Path,
) -> None:
    current, canary = admission_data._assert_factory_owners(service)
    installation, listener = service._installation, service._status_listener
    assert installation is not None
    assert listener is not None
    assert current._closed
    assert canary._closed
    assert installation._closed
    assert installation._task is None
    assert installation._operation is None
    assert service.runtime._closed
    assert service.runtime._task is None
    assert service.runtime.journal._closed
    assert service.order_authorities is not None
    assert service.order_authorities._closed
    assert service._packs is not None
    assert service._packs._fd is None
    assert service._settings_file is not None
    assert service._settings_file._fd is None
    assert service.server.closing
    assert service.server._server is None
    assert not service.server._tasks
    assert not service.server._writers
    assert not service.server._connections
    assert not service.server._retirements
    assert not service.server._cleanups
    assert not service.server._peers
    assert listener._closed
    assert listener._socket is not None
    assert listener._socket.fileno() == -1
    with pytest.raises(OSError) as closed_fd:  # noqa: PT011 -- Native errno below, independent of locale text.
        os.fstat(status_directory_fd)
    assert closed_fd.value.errno == errno.EBADF
    for task in tasks:
        assert task.done()
        if not task.cancelled():
            assert task.result() is None
    assert not service.server._path.exists()
    assert not (root / "status" / "status-current.sock").exists()
    _released(settings, clock)  # Actual PackStore/Journal/SettingsFile locks can be acquired again.


def _active_owner_resources(
    service: brain.BrainService,
) -> tuple[tuple[asyncio.Task[None], ...], int]:
    installation, listener = service._installation, service._status_listener
    assert installation is not None
    assert listener is not None
    runtime_task, installation_task = service.runtime._task, installation._task
    acceptor, directory = listener.rpc._acceptor, listener._directory
    assert runtime_task is not None
    assert installation_task is not None
    assert acceptor is not None
    assert directory is not None
    return (runtime_task, installation_task, acceptor), directory.fd


async def _join_public_close(service: brain.BrainService, entered: asyncio.Event) -> None:
    entered.set()
    await service.close()


@pytest.mark.parametrize("secondary", ["none", "installation", "listener"])
def test_original_current_close_failure_survives_all_cleanup_and_concurrent_repeated_joins(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    secondary: CleanupFault,
) -> None:
    async def run() -> None:
        settings = factory_data._settings(tmp_path, monkeypatch)
        clock = ManualClock(records.AT_NS, NS_PER_S)
        admission_data._installation_bytes(tmp_path, clock, monkeypatch)
        service = brain.production_brain(settings, clock, factory_data.Log())
        data = FailureData()
        callers: list[asyncio.Task[None]] = []
        try:
            await service.start()
            tasks, directory_fd = _active_owner_resources(service)
            with monkeypatch.context() as faults:
                _inject_failures(service, secondary, data, faults)
                callers.append(asyncio.create_task(service.close()))
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await data.entered.wait()
                retained = service._closing_task
                assert retained is not None
                assert not retained.done()
                joining = asyncio.Event()
                callers.append(asyncio.create_task(_join_public_close(service, joining)))
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await joining.wait()
                assert service._closing_task is retained
                assert not callers[0].done()
                assert not callers[1].done()
                data.release.set()
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    results = await asyncio.gather(*callers, return_exceptions=True)
                assert results[0] is data.primary
                assert results[1] is data.primary
                assert retained.done()
                assert retained.exception() is data.primary
                with pytest.raises(RuntimeError) as repeated:
                    await service.close()
                assert repeated.value is data.primary
                assert service._closing_task is retained
                assert data.finished == (
                    ["current"] if secondary == "none" else ["current", secondary]
                )
                assert data.primary.__cause__ is (None if secondary == "none" else data.secondary)
                _assert_existing_owners_retired(
                    service, tasks, directory_fd, settings, clock, owned_status_files
                )
        finally:
            data.release.set()
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await asyncio.gather(*callers, return_exceptions=True)
                if not service.runtime.journal._closed:
                    # Only after the subject assertions: original ports, with fault
                    # patches retired, finish any own resources of a failing control.
                    await service._close_installation_components()

    asyncio.run(run())
