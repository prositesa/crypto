"""Actual production constructor audit binding; synthetic Store and group DATA.

No native vault state, protected files, accepted peer, installed IMAGE or
production budget is asserted. The actual NativeVault remains unopened.
"""

import asyncio
import grp
import io
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.security.log_support import core_diagnostic_sinks as core_diagnostic_sinks  # noqa: PLC0414 -- Opt-in original NativeVault.close fixture.
from tests.security.test_audit_runtime_binding import _retire, _seed
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_production_execution_inputs import VaultStateData
from trader.admin.audit.verification import AuditVerification
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import app
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import Clock


@pytest.fixture
def core_group_data(monkeypatch: pytest.MonkeyPatch) -> None:
    def group(name: str) -> SimpleNamespace:
        assert name == "coresock"
        return SimpleNamespace(gr_gid=os.getgid())

    monkeypatch.setattr(grp, "getgrnam", group)


@pytest.mark.parametrize("configured", [False, True])
@pytest.mark.usefixtures("core_group_data", "core_diagnostic_sinks")
def test_actual_production_constructor_keeps_absence_or_publishes_same_native_owner(
    tmp_path: Path, configured: bool
) -> None:
    async def scenario() -> None:
        settings = settings_at(tmp_path)
        anchors = tmp_path / "anchors"
        if configured:
            anchors.mkdir(mode=0o700)
        descriptor = app.KeyDescriptor(None)
        ports = app.production_ports(
            settings,
            descriptor,
            app.JsonLog(io.StringIO()),
            audit_verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS if configured else None,
            audit_anchor_directory=anchors if configured else None,
            audit_anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS if configured else None,
            audit_mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS if configured else None,
        )
        store, bootstrap = ports.store, ports.bootstrap
        assert type(store) is ExecutionStoreRuntime
        assert type(bootstrap) is ProductionExecutionBootstrap
        assert ports.wiring is bootstrap
        assert ports.protection is bootstrap
        assert bootstrap.metadata_audit() is None
        vault_data = VaultStateData()
        vault_data.release.set()
        try:
            await bootstrap.prepare(vault_data)
            writer = await asyncio.to_thread(lambda: store.core_writer)
            verifier = bootstrap.metadata_audit()
            if configured:
                assert type(verifier) is AuditVerification
                assert verifier.core_owner is writer
                await asyncio.to_thread(_seed, writer)
                receipt = await verifier.verify(full=True)
                assert receipt.full
                assert receipt.head.sequence >= 1
                assert bootstrap.metadata_audit() is verifier
                assert verifier.retained_failure is None
            else:
                assert verifier is None
                assert bootstrap._audit_config is None
                assert not anchors.exists()
            assert type(ports.vault) is app.NativeVault
            assert ports.vault._production is None
            assert descriptor.value is None
        finally:
            try:
                await _retire(bootstrap, store)
            finally:
                ports.vault.close()
        assert bootstrap.workers_retired
        assert bootstrap.metadata_audit() is None

    asyncio.run(scenario())


@pytest.mark.parametrize("present", range(1, 15))
@pytest.mark.usefixtures("core_group_data")
def test_partial_original_constructor_inputs_refuse_before_vault_or_key_intake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, present: int
) -> None:
    settings = settings_at(tmp_path)
    descriptor = app.KeyDescriptor(None)
    created: list[app.NativeVault] = []
    consumed: list[app.KeyDescriptor] = []
    original_init = app.NativeVault.__init__
    original_take = app.KeyDescriptor.take

    def construct(
        vault: app.NativeVault,
        clock: Clock,
        supplied: app.KeyDescriptor,
        log: app.JsonLog,
    ) -> None:
        created.append(vault)
        original_init(vault, clock, supplied, log)

    def take(value: app.KeyDescriptor) -> int | None:
        consumed.append(value)
        return original_take(value)

    monkeypatch.setattr(app.NativeVault, "__init__", construct)
    monkeypatch.setattr(app.KeyDescriptor, "take", take)
    with pytest.raises(ValueError, match="AUDIT_RUNTIME_INPUTS_REQUIRED"):
        app.production_ports(
            settings,
            descriptor,
            app.JsonLog(io.StringIO()),
            audit_verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS if present & 1 else None,
            audit_anchor_directory=tmp_path / "anchors" if present & 2 else None,
            audit_anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS if present & 4 else None,
            audit_mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS if present & 8 else None,
        )
    assert created == []
    assert consumed == []
    assert not (tmp_path / "anchors").exists()
