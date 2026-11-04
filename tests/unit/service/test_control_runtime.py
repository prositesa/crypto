"""Actual Store/EJ integration under tester UID; Clock/consent are declared DATA.

No Core1001, authenticated HUMAN, deployment or full service lifetime proof.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from tests.unit.control.support import clock, consent, package
from tests.unit.service.test_app import settings_at
from trader.execution.ejournal import EmergencyJournal
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.control.authority import AuthorityRefusedError, AuthorityState, VoidReason
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.control_fallback import ControlFallback
from trader.sys.service.control_runtime import ControlRuntime
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader_domain.clock import ManualClock


type Owners = tuple[ExecutionStoreRuntime, EmergencyJournal, ManualClock]


@pytest.fixture
def owners(tmp_path: Path) -> Iterator[Owners]:
    settings = settings_at(tmp_path)
    at = clock()
    budget = settings.values["exec.journal.db_timeout_ms"]
    assert type(budget) is int
    assert budget == 500
    store = ExecutionStoreRuntime(at, journal_timeout_ms=budget)
    store.open_writer(
        core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
    )
    directory = settings.bootstrap.data_path() / "ej-DATA"
    directory.mkdir(mode=0o700)
    ej = EmergencyJournal(
        directory, "boot-DATA", at, owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    try:
        audit = StoreControlAudit(store.core_writer, timeout_ms=budget)
        provisioned = ControlFallback.provision(ej, audit, timeout_ms=budget)
        provisioned.close()
        yield store, ej, at
    finally:
        ej.close()
        store.close()


def sequence(store: ExecutionStoreRuntime) -> int:
    return store.core_writer.call(
        lambda writer: AuditLog(writer, store.clock).head().sequence, wait_timeout_ms=500
    )


def test_same_actual_writer_readonly_startup_and_owned_only_close(owners: Owners) -> None:
    store, ej, at = owners
    writer, before = store.core_writer, sequence(store)
    runtime = ControlRuntime(store, ej, at)
    state = runtime.authority
    assert type(state) is AuthorityState
    assert not state.live_authorized
    assert state.lva is None
    assert sequence(store) == before
    assert store.core_writer is writer
    assert tuple(StoreControlAudit(writer, timeout_ms=500).control_rows()) == ()
    runtime.close()
    runtime.close()
    with pytest.raises(RuntimeError, match="CONTROL_RUNTIME_CLOSED"):
        _ = runtime.authority
    assert store.core_writer is writer
    reopened = ControlFallback(ej, timeout_ms=500)
    try:
        assert reopened.control_rows() == ()
    finally:
        reopened.close()


def test_actual_audit_precedes_grant_and_normal_close_never_voids_durable_consent(
    owners: Owners,
) -> None:
    store, ej, at = owners
    runtime = ControlRuntime(store, ej, at)
    try:
        state = runtime.authority
        built = package()
        record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
        audit = StoreControlAudit(store.core_writer, timeout_ms=500)
        rows = tuple(audit.control_rows())
        assert rows == (("control.go_live", record.payload()),)
        assert (state.live_authorized, state.lva) == (True, record)
        before = sequence(store)
        runtime.close()
        assert tuple(audit.control_rows()) == rows
        assert sequence(store) == before
        # Actual captured reference is now permanently ended, without a durable void.
        assert (state.live_authorized, state.lva) == (False, None)
        with pytest.raises(RuntimeError, match="CONTROL_RUNTIME_CLOSED"):
            _ = runtime.authority
    finally:
        runtime.close()


def test_closed_actual_writer_cannot_grant_even_on_borrowed_authority(owners: Owners) -> None:
    store, ej, at = owners
    runtime = ControlRuntime(store, ej, at)
    try:
        state = runtime.authority
        # Keep real history readable, but deny the actual audit INSERT first.
        store.core_writer.call(
            lambda writer: writer.execute(
                "CREATE TEMP TRIGGER control_runtime_test_deny_audit "
                "BEFORE INSERT ON main.audit_log BEGIN "
                "SELECT RAISE(ABORT, 'DATA control append failure'); END"
            )
        )
        built = package()
        with pytest.raises(AuthorityRefusedError, match="AUDIT_FAILED"):
            state.go_live(consent=consent(built), package=built, actor="HUMAN")
        assert not state.live_authorized
        store.close()
        # Fully lost history must refuse before the append-only grant stage.
        with pytest.raises(AuthorityRefusedError, match="CONSENT_VOIDED"):
            state.go_live(consent=consent(built), package=built, actor="HUMAN")
        assert not state.live_authorized
        with pytest.raises(WriterClosedError):
            _ = runtime.authority
        with pytest.raises(RuntimeError, match="CONTROL_RUNTIME_CLOSED"):
            _ = runtime.authority
    finally:
        runtime.close()


@pytest.mark.parametrize("failure", ["different-clock", "store-closed", "ej-closed"])
def test_constructor_refuses_real_closed_or_divergent_borrowed_owners(
    owners: Owners, failure: str
) -> None:
    store, ej, at = owners
    if failure == "different-clock":
        at = clock()  # Same value, distinct actual Clock instance: not a match.
    elif failure == "store-closed":
        store.close()
    else:
        ej.close()
    with pytest.raises((ValueError, WriterClosedError, SinkFailureError)):
        ControlRuntime(store, ej, at)


def test_existing_companion_required_without_automatic_provision(
    owners: Owners, tmp_path: Path
) -> None:
    store, _ej, at = owners
    directory = tmp_path / "unprovisioned-ej"
    directory.mkdir(mode=0o700)
    unprovisioned = EmergencyJournal(
        directory, "empty-DATA", at, owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    try:
        before = {p.name for p in directory.iterdir()}
        with pytest.raises(SinkFailureError):
            ControlRuntime(store, unprovisioned, at)
        assert {p.name for p in directory.iterdir()} == before
    finally:
        unprovisioned.close()


def test_native_custody_loss_permanently_closes_only_control_owner(owners: Owners) -> None:
    store, ej, at = owners
    runtime = ControlRuntime(store, ej, at)
    directory = ej._directory.path  # Actual borrowed EJ DATA path, no metadata fiction.
    moved = directory.with_name("moved-ej-DATA")
    directory.rename(moved)
    try:
        with pytest.raises(FileNotFoundError):
            _ = runtime.authority
    finally:
        moved.rename(directory)
    with pytest.raises(RuntimeError, match="CONTROL_RUNTIME_CLOSED"):
        _ = runtime.authority
    assert store.core_writer.clock is at
    reopened = ControlFallback(ej, timeout_ms=500)
    reopened.close()


def test_real_db_down_reducing_note_survives_control_owner_close(owners: Owners) -> None:
    store, ej, at = owners
    runtime = ControlRuntime(store, ej, at)
    state = runtime.authority
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    store.close()
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert receipt.outcome.fallback_noted
    assert not receipt.outcome.audited
    assert not state.live_authorized
    runtime.close()
    fallback = ControlFallback(ej, timeout_ms=500)
    try:
        rows = fallback.control_rows()
        assert rows[0][0] == "control.lva_void"
        assert rows[0][1]["lva_id"] == record.lva_id
        assert rows[0][1]["consent_id"] == record.consent_id
    finally:
        fallback.close()


def test_real_ej_close_revokes_getter_and_leaves_borrowed_store_open(owners: Owners) -> None:
    store, ej, at = owners
    runtime = ControlRuntime(store, ej, at)
    ej.close()
    with pytest.raises((OSError, SinkFailureError)):
        _ = runtime.authority
    with pytest.raises(RuntimeError, match="CONTROL_RUNTIME_CLOSED"):
        _ = runtime.authority
    assert store.core_writer.clock is at
