"""Old-API causal Core boot fixture; actual kernel facts, private test files only.

The declared previous UUID is fixture DATA, not an attested Router boot. Only the
emergency directory input is redirected to a private fixture; UID, inode, native
flock, current kernel boot, SystemClock, SQL and filesystem checks are unchanged.
"""

import asyncio
import os
from contextlib import closing
from pathlib import Path
from types import MethodType

import pytest

from tests.unit.execution.test_ejournal import safety_record
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_server import FakePublicHub, health
from trader.config.settings import Settings
from trader.execution.ejournal import EmergencyJournal
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.control_fallback import ControlFallback
from trader.sys.service.kernel_boot import kernel_boot_id
from trader.sys.service.safety_runtime import SafetyRuntime
from trader.sys.service.server import CORE_PEER_UIDS, CoreServer
from trader_domain.clock import SystemClock

PRIOR_UUID = "00000000-0000-4000-8000-000000000001"


def _previous_boot(
    settings: Settings, store: ExecutionStoreRuntime, directory: Path, *, torn: bool
) -> tuple[bytes, bytes]:
    """Construct previous-format native files through only existing4c producers."""
    budget = settings.values["exec.journal.db_timeout_ms"]
    prealloc = settings.values["exec.ejournal.prealloc_mb"]
    spares = settings.values["exec.ejournal.spare_files"]
    assert type(budget) is int
    assert type(prealloc) is int
    assert type(spares) is int
    directory.mkdir(mode=0o700)
    with closing(
        EmergencyJournal(
            directory,
            PRIOR_UUID,
            store.clock,
            owner_uid=os.geteuid(),
            prealloc_mb=prealloc,
            spare_files=spares,
        )
    ) as prior:
        ControlFallback.provision(
            prior, StoreControlAudit(store.core_writer, timeout_ms=budget), timeout_ms=budget
        ).close()
        prior.reserve(safety_record())
    previous = directory / (PRIOR_UUID + ".ejl")
    original = previous.read_bytes()
    prefix = original.split(b"\0", 1)[0]
    if torn:
        with previous.open("r+b") as native:
            native.seek(len(prefix))
            native.write(b'{"incomplete":')
            native.flush()
            os.fsync(native.fileno())
        original = previous.read_bytes()
    return original, prefix


@pytest.mark.parametrize("torn", [False, True])
def test_original_factory_restores_previous_history_for_actual_current_boot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, torn: bool
) -> None:
    settings = settings_at(tmp_path)
    budget = settings.values["exec.journal.db_timeout_ms"]
    assert type(budget) is int
    actual_boot = kernel_boot_id()
    assert actual_boot != PRIOR_UUID
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=budget)
    built: CoreServer | None = None
    try:
        store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        directory = settings.bootstrap.data_path() / "emergency"
        original, prefix = _previous_boot(settings, store, directory, torn=torn)
        previous = directory / (PRIOR_UUID + ".ejl")
        current = directory / (actual_boot + ".ejl")
        assert not current.exists()
        # A filesystem DATA path seam, not an injected positive native observation.
        monkeypatch.setattr(composition, "EMERGENCY_DIRECTORY", directory)
        built = composition.AdminServerFactory(store, settings=settings)(
            FakePublicHub(),
            health,
            path=directory.parent / "causal.sock",
            socket_gid=os.getgid(),
            allowed_uids=CORE_PEER_UIDS,
        )
        owned = built._owned_shutdown
        assert isinstance(owned, MethodType)
        safety = owned.__self__
        assert type(safety) is SafetyRuntime
        assert safety.boot_id == actual_boot == kernel_boot_id()
        assert safety.emergency.clock is clock
        assert not safety.control.authority.live_authorized
        assert current.exists()
        archived = directory / "archive" / (PRIOR_UUID + ".merged.ejl")
        assert archived.read_bytes().startswith(prefix)
        assert not previous.exists()
        rows = store.core_writer.call(lambda writer: writer.query("SELECT state FROM dispatch"))
        assert rows == [("CREATED",)]
        if torn:
            raw = list((directory / "archive").glob(PRIOR_UUID + ".raw-*.ejl"))
            assert len(raw) == 1
            assert raw[0].read_bytes() == original
    finally:
        try:
            if built is not None:
                asyncio.run(built.close())
        finally:
            store.close()
