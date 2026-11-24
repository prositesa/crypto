"""Actual Store/EJ integration under tester UID; Clock/consent are declared DATA.

No Core1001, authenticated HUMAN, deployment or full service lifetime proof.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from collections.abc import Mapping
from contextlib import ExitStack, closing, contextmanager
from threading import Event, Thread
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.control.support import START_NS, RecordingAudit, clock, consent, package
from tests.unit.service.test_app import settings_at
from trader.config.keys import default_registry
from trader.execution.ejournal import EmergencyJournal
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.control.authority import (
    AuthorityRefusedError,
    AuthorityState,
    LiveAuthorization,
    VoidReason,
)
from trader.sys.service.admin_wiring import StoreControlAudit
from trader.sys.service.control_fallback import ControlFallback
from trader.sys.service.control_fallback_codec import encode_note, initial
from trader.sys.service.control_fallback_files import HEAD, LOG, ControlFiles
from trader.sys.service.control_runtime import ControlRuntime
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection

type Owners = tuple[ExecutionStoreRuntime, EmergencyJournal, ManualClock]


@contextmanager
def _history_native_owners(
    directory: Path, utc_delta: int, *, fresh: bool = False
) -> Iterator[Owners]:
    """Actual native owners on public files; restart UTC/boot/consent remain declared DATA.

    Each lifetime gets one Clock shared by Store, EJ and ControlRuntime from construction.
    No clock is swapped in a live owner, and the host clock is never changed.
    """
    at = ManualClock(START_NS + utc_delta, 10)
    with ExitStack() as owned:
        store = ExecutionStoreRuntime(at, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        owned.callback(store.close)
        store.open_writer(core_database_settings(directory / "db"), wait_for_dead_holder=True)
        ej = EmergencyJournal(
            directory / "ej",
            "history-boot-DATA",
            at,
            owner_uid=os.geteuid(),
            prealloc_mb=1,
            spare_files=0,
            existing_only=not fresh,
        )
        owned.callback(ej.close)
        if fresh:
            audit = StoreControlAudit(store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            provisioned = ControlFallback.provision(
                ej, audit, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            provisioned.close()
        yield store, ej, at


def _history_sequence(store: ExecutionStoreRuntime) -> int:
    return store.core_writer.call(
        lambda writer: AuditLog(writer, store.clock).head().sequence,
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def _history_bytes(directory: Path) -> dict[str, bytes]:
    return {
        name: (directory / "ej" / name).read_bytes()
        for name in ("control-notes.ejc", ".control-notes.head", "history-boot-DATA.ejl")
    }


def _native_history_fixture(directory: Path, *, older_note: bool = False) -> LiveAuthorization:
    """A real sealed DB/EJ prefix, not a supplied decoded-row or permission flag."""
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)

    def seed(writer: WriterConnection, at: ManualClock) -> None:
        with writer.transaction():
            audit = AuditLog(writer, at)
            for index in range(20_000):
                audit.append_pending(
                    "history.public.DATA", {"index": index}, AuditContext("SYSTEM", "history")
                )

    def mint(
        store: ExecutionStoreRuntime, ej: EmergencyJournal, at: ManualClock
    ) -> LiveAuthorization:
        with closing(ControlRuntime(store, ej, at)) as runtime:
            built = package()
            return runtime.authority.go_live(
                consent=consent(built, pressed_ns=at.now_utc_ns()), package=built, actor="HUMAN"
            )

    with _history_native_owners(directory, 200 if older_note else 300, fresh=True) as (
        store,
        ej,
        at,
    ):
        store.core_writer.call(
            lambda writer: seed(writer, at), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        record = None if older_note else mint(store, ej, at)

    # Core/Store is physically closed. The real fallback writer records the same
    # idless global-note fields used by emergency_mode._mark, without opening DB.
    note_clock = ManualClock(START_NS + 200, 20)
    with (
        closing(
            EmergencyJournal(
                directory / "ej",
                "history-boot-DATA",
                note_clock,
                owner_uid=os.geteuid(),
                prealloc_mb=1,
                spare_files=0,
                existing_only=True,
            )
        ) as emergency,
        closing(ControlFallback(emergency, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)) as fallback,
    ):
        payload = {
            "command": "STOP",
            "run_id": "run_history_DATA",
            "lva_id": None,
            "at_utc_ns": note_clock.now_utc_ns(),
        }
        fallback.note("control.emergency_mode", payload, "ROOT")
        assert fallback.control_rows() == (("control.emergency_mode", payload),)

    if older_note:
        # This control's new HUMAN authorization really follows the old note;
        # it does not mislabel a later physical STOP as an older harmless row.
        with _history_native_owners(directory, 300) as (store, ej, at):
            record = mint(store, ej, at)
    assert record is not None
    return record


@pytest.mark.parametrize("operation", ["restore", "go-live"])
def test_actual_stored_future_history_cannot_grant_after_reopen(
    tmp_path: Path, operation: str
) -> None:
    """20k real audit rows/native file reads; UTC rollback is DATA, not a real reboot."""
    directory = tmp_path / "future-history"
    record = _native_history_fixture(directory)
    before_files = _history_bytes(directory)
    with _history_native_owners(directory, 100) as (store, ej, at):
        before = _history_sequence(store)
        # Structural history MUST actually decode and reopen before the permission
        # assertion. An early decoder/constructor refusal is not a remedy pass.
        with closing(ControlRuntime(store, ej, at)) as runtime:
            state = runtime.authority
            assert runtime._fallback is not None
            rows = runtime._fallback.control_rows()
            assert len(rows) == 1
            assert rows[0][1]["at_utc_ns"] == START_NS + 200
            assert at.now_utc_ns() < rows[0][1]["at_utc_ns"] < record.minted_utc_ns
            if operation == "restore":
                assert not state.restore(
                    record, recovery_passed=True, current_consent_id=record.consent_id
                )
            else:
                built = package()
                with pytest.raises(AuthorityRefusedError, match=r"^CONSENT_VOIDED$"):
                    state.go_live(
                        consent=consent(built, pressed_ns=START_NS + 300),
                        package=built,
                        actor="HUMAN",
                    )
            assert (state.live_authorized, state.lva) == (False, None)
            assert _history_sequence(store) == before
            assert _history_bytes(directory) == before_files
    assert _history_bytes(directory) == before_files


def test_actual_older_note_then_new_authorization_still_restores(tmp_path: Path) -> None:
    directory = tmp_path / "older-history"
    record = _native_history_fixture(directory, older_note=True)
    before_files = _history_bytes(directory)
    with _history_native_owners(directory, 400) as (store, ej, at):
        before = _history_sequence(store)
        with closing(ControlRuntime(store, ej, at)) as runtime:
            state = runtime.authority
            assert state.restore(record, recovery_passed=True, current_consent_id=record.consent_id)
            assert (state.live_authorized, state.lva) == (True, record)
            assert _history_sequence(store) == before + 1
            assert _history_bytes(directory) == before_files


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
    assert (
        tuple(StoreControlAudit(writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).control_rows()) == ()
    )
    runtime.close()
    runtime.close()
    with pytest.raises(RuntimeError, match="CONTROL_RUNTIME_CLOSED"):
        _ = runtime.authority
    assert store.core_writer is writer
    reopened = ControlFallback(  # guard-ok: ManualClock fsync budget
        ej, timeout_ms=500
    )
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
        audit = StoreControlAudit(store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        rows = tuple(audit.control_rows())
        assert runtime._fallback is not None
        prefix = runtime._fallback.prefix_snapshot()
        assert rows == (("control.go_live", {**record.payload(), "fallback_prefix": prefix}),)
        # Preserve the original exact LVA payload oracle independently of its new companion.
        assert tuple(
            (action, {k: v for k, v in row.items() if k != "fallback_prefix"})
            for action, row in rows
        ) == (("control.go_live", record.payload()),)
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
    reopened = ControlFallback(  # guard-ok: ManualClock fsync budget
        ej, timeout_ms=500
    )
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
    fallback = ControlFallback(  # guard-ok: ManualClock fsync budget
        ej, timeout_ms=500
    )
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


def test_physical_stop_after_grant_refuses_old_authorization_after_clock_recovery(
    tmp_path: Path,
) -> None:
    """Real stored chronology; recovered UTC/recovery flag are DATA, not E13 proof."""
    directory = tmp_path / "recovered-clock-history"
    record = _native_history_fixture(directory, older_note=False)
    before_files = _history_bytes(directory)
    with _history_native_owners(directory, 400) as (store, ej, at):
        before = _history_sequence(store)
        with closing(ControlRuntime(store, ej, at)) as runtime:
            state = runtime.authority
            assert runtime._fallback is not None
            rows = runtime._fallback.control_rows()
            assert len(rows) == 1
            assert rows[0][1]["command"] == "STOP"
            assert rows[0][1]["lva_id"] is None
            assert rows[0][1]["at_utc_ns"] == START_NS + 200
            assert rows[0][1]["at_utc_ns"] < record.minted_utc_ns < at.now_utc_ns()
            restored = state.restore(
                record, recovery_passed=True, current_consent_id=record.consent_id
            )
            after = _history_sequence(store)
            after_files = _history_bytes(directory)
            # Evaluate all actual observations before the expected permission refusal.
            assert after_files == before_files
            assert not restored, (restored, state.live_authorized, after - before)
            assert (state.live_authorized, state.lva) == (False, None)
            assert after == before
    assert _history_bytes(directory) == before_files


@pytest.mark.parametrize("damage", ["truncate", "replace", "corrupt"])
def test_native_prefix_custody_or_chain_damage_never_restores(tmp_path: Path, damage: str) -> None:
    directory = tmp_path / "damaged-native-prefix"
    _native_history_fixture(directory, older_note=True)
    path = directory / "ej" / "control-notes.ejc"
    original = path.read_bytes()
    if damage == "truncate":
        path.write_bytes(original[:-1])
    elif damage == "replace":
        replacement = directory / "ej" / "replacement-DATA"
        replacement.write_bytes(original)
        replacement.replace(path)
    else:
        path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    damaged = path.read_bytes()
    with _history_native_owners(directory, 400) as (store, ej, at):
        before = _history_sequence(store)
        with pytest.raises(SinkFailureError, match="CONTROL_FALLBACK_UNAVAILABLE"):
            ControlRuntime(store, ej, at)
        assert _history_sequence(store) == before
        assert path.read_bytes() == damaged


def test_actual_stop_remains_writable_while_native_grant_database_callback_is_blocked(  # noqa: PLR0915 -- One physical barrier/retirement schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Barrier only delays the actual native Writer callback; no authority guard is mocked."""
    directory = tmp_path / "stop-during-native-grant"
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)
    entered, release, noted = Event(), Event(), Event()
    original = AuditLog.append
    failures: list[Exception] = []

    def held_append(
        self: AuditLog, action: str, payload: object, context: AuditContext
    ) -> AuditHead:
        if action == "control.go_live":
            entered.set()
            assert release.wait(10)
        return original(self, action, payload, context)

    monkeypatch.setattr(AuditLog, "append", held_append)
    with (
        _history_native_owners(directory, 300, fresh=True) as (store, ej, at),
        closing(ControlRuntime(store, ej, at)) as runtime,
    ):
        state = runtime.authority
        fallback = runtime._fallback
        assert fallback is not None
        built = package()

        def grant() -> None:
            try:
                state.go_live(
                    consent=consent(built, pressed_ns=at.now_utc_ns()),
                    package=built,
                    actor="HUMAN",
                )
            except Exception as error:  # noqa: BLE001 -- Retain worker failure for parent assertions.
                failures.append(error)

        def stop() -> None:
            try:
                fallback.note(
                    "control.emergency_mode",
                    {
                        "command": "STOP",
                        "run_id": "run_barrier_DATA",
                        "lva_id": None,
                        "at_utc_ns": at.now_utc_ns(),
                    },
                    "ROOT",
                )
                noted.set()
            except Exception as error:  # noqa: BLE001 -- Retain worker failure for parent assertions.
                failures.append(error)

        granting, stopping = Thread(target=grant), Thread(target=stop)
        granting.start()
        try:
            assert entered.wait(10)
            stopping.start()
            assert noted.wait(10), "STOP must not wait for the native database callback"
        finally:
            release.set()
            granting.join(10)
            if stopping.ident is not None:
                stopping.join(10)
        assert not granting.is_alive()
        assert not stopping.is_alive()
        assert len(failures) == 1
        assert isinstance(failures[0], AuthorityRefusedError)
        assert (state.live_authorized, state.lva) == (False, None)
        rows = tuple(
            StoreControlAudit(
                store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            ).control_rows()
        )
        assert len(rows) == 1
        assert rows[0][0] == "control.go_live"
        prefix = rows[0][1]["fallback_prefix"]
        assert isinstance(prefix, Mapping)
        assert fallback.prefix_suffix(prefix)[0][0] == "control.emergency_mode"


def test_physically_closed_native_prefix_owner_cannot_publish_permission(tmp_path: Path) -> None:
    directory = tmp_path / "closed-native-prefix"
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)
    with (
        _history_native_owners(directory, 300, fresh=True) as (store, ej, at),
        closing(ControlRuntime(store, ej, at)) as runtime,
    ):
        state = runtime.authority
        assert runtime._fallback is not None
        runtime._fallback.close()
        before = _history_sequence(store)
        built = package()
        with pytest.raises(AuthorityRefusedError, match="CONTROL_PREFIX_UNAVAILABLE"):
            state.go_live(
                consent=consent(built, pressed_ns=at.now_utc_ns()), package=built, actor="HUMAN"
            )
        assert (state.live_authorized, state.lva) == (False, None)
        assert _history_sequence(store) == before
        assert store.core_writer.clock is at


def test_identical_native_go_live_commits_bind_the_same_prefix_without_regranting_after_stop(
    tmp_path: Path,
) -> None:
    """Actual DB commits, not duplicate DATA-list convenience; Clock/consent still DATA."""
    directory = tmp_path / "identical-native-grants"
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)
    with _history_native_owners(directory, 300, fresh=True) as (store, ej, at):
        built = package()
        pressed = consent(built, pressed_ns=at.now_utc_ns())
        before = _history_sequence(store)
        before_files = _history_bytes(directory)
        with closing(ControlRuntime(store, ej, at)) as runtime:
            state = runtime.authority
            record = state.go_live(consent=pressed, package=built, actor="HUMAN")
            assert _history_sequence(store) == before + 1
            repeated = state.go_live(consent=pressed, package=built, actor="HUMAN")
            assert repeated == record
            assert _history_sequence(store) == before + 2
            audit = StoreControlAudit(store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            rows = tuple(audit.control_rows())
            assert len(rows) == 2
            assert rows[0] == rows[1]
            assert rows[0][0] == "control.go_live"
            assert rows[0][1]["lva_id"] == record.lva_id
            assert runtime._fallback is not None
            assert rows[0][1]["fallback_prefix"] == runtime._fallback.prefix_snapshot()
        with closing(ControlRuntime(store, ej, at)) as reopened:
            state = reopened.authority
            assert state.restore(record, recovery_passed=True, current_consent_id=record.consent_id)
            assert _history_sequence(store) == before + 3
            receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
            assert receipt.outcome.audited
            stopped = _history_sequence(store)
        with closing(ControlRuntime(store, ej, at)) as stopped_runtime:
            state = stopped_runtime.authority
            assert not state.restore(
                record, recovery_passed=True, current_consent_id=record.consent_id
            )
            assert (state.live_authorized, state.lva) == (False, None)
            assert _history_sequence(store) == stopped
        assert _history_bytes(directory) == before_files


def test_actual_audit_stop_after_last_grant_read_cannot_be_cleared_by_ram_publication(  # noqa: PLR0915 -- One indivisible native causal schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Native class scheduling DATA; not a deployed GO_LIVE/E13 ingress proof."""
    directory = tmp_path / "audit-stop-publication"
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)
    reached, release = Event(), Event()
    original = ControlFallback.prefix_guard
    returned: list[LiveAuthorization] = []
    failures: list[Exception] = []

    @contextmanager
    def held_guard(self: ControlFallback, prefix: Mapping[str, object]) -> Iterator[None]:
        # Actual go_live reaches this only AFTER its final native own-grant audit read.
        reached.set()
        assert release.wait(10)
        with original(self, prefix):
            yield

    monkeypatch.setattr(ControlFallback, "prefix_guard", held_guard)
    with (
        _history_native_owners(directory, 300, fresh=True) as (store, ej, at),
        closing(ControlRuntime(store, ej, at)) as runtime,
    ):
        state = runtime.authority
        built = package()
        before = _history_sequence(store)
        before_files = _history_bytes(directory)

        def grant() -> None:
            try:
                returned.append(
                    state.go_live(
                        consent=consent(built, pressed_ns=at.now_utc_ns()),
                        package=built,
                        actor="HUMAN",
                    )
                )
            except Exception as error:  # noqa: BLE001 -- Surface exact owned worker failure.
                failures.append(error)

        worker = Thread(target=grant)
        worker.start()
        try:
            assert reached.wait(10), "last actual own-grant audit read was not reached"
            stopped = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
            assert stopped.outcome.audited
            assert not stopped.outcome.fallback_noted
            assert state.stop_live_active
            audit = StoreControlAudit(store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            assert [action for action, _ in audit.control_rows()] == [
                "control.go_live",
                "control.lva_void",
            ]
            assert _history_sequence(store) == before + 2
            assert _history_bytes(directory) == before_files
        finally:
            release.set()
            worker.join(10)
        assert not worker.is_alive()
        observed = (state.live_authorized, state.stop_live_active, len(returned), len(failures))
        assert not state.live_authorized, observed
        assert state.stop_live_active
        assert state.lva is None
        assert returned == []
        assert len(failures) == 1
        assert isinstance(failures[0], AuthorityRefusedError)
        assert _history_sequence(store) == before + 2
        assert _history_bytes(directory) == before_files


def test_actual_audit_stop_after_last_restore_read_cannot_revive_ram_permission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "audit-stop-restore-publication"
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)
    reached, release = Event(), Event()
    returned: list[bool] = []
    failures: list[Exception] = []
    original = ControlFallback.prefix_guard

    @contextmanager
    def held_guard(self: ControlFallback, prefix: Mapping[str, object]) -> Iterator[None]:
        reached.set()
        assert release.wait(10)
        with original(self, prefix):
            yield

    with _history_native_owners(directory, 300, fresh=True) as (store, ej, at):
        built = package()
        with closing(ControlRuntime(store, ej, at)) as first:
            record = first.authority.go_live(
                consent=consent(built, pressed_ns=at.now_utc_ns()), package=built, actor="HUMAN"
            )
        monkeypatch.setattr(ControlFallback, "prefix_guard", held_guard)
        with closing(ControlRuntime(store, ej, at)) as runtime:
            state = runtime.authority
            before = _history_sequence(store)
            before_files = _history_bytes(directory)

            def restore() -> None:
                try:
                    returned.append(
                        state.restore(
                            record, recovery_passed=True, current_consent_id=record.consent_id
                        )
                    )
                except Exception as error:  # noqa: BLE001 -- Surface the owned worker failure.
                    failures.append(error)

            worker = Thread(target=restore)
            worker.start()
            try:
                assert reached.wait(10)
                stopped = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
                assert stopped.outcome.audited
                assert state.stop_live_active
                assert _history_sequence(store) == before + 2
            finally:
                release.set()
                worker.join(10)
            assert not worker.is_alive()
            assert failures == []
            assert returned == [False]
            assert (state.live_authorized, state.lva) == (False, None)
            assert state.stop_live_active
            assert _history_sequence(store) == before + 2
            assert _history_bytes(directory) == before_files


def test_actual_ram_stop_is_immediate_while_native_database_grant_callback_is_blocked(  # noqa: PLR0915 -- One physical RAM/DB/retirement schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real Writer wait cannot own the RAM decision lock; harness time is not product authority."""
    directory = tmp_path / "ram-stop-during-native-db"
    directory.mkdir(mode=0o700)
    (directory / "db").mkdir(mode=0o700)
    (directory / "ej").mkdir(mode=0o700)
    entered, release, ram_reduced = Event(), Event(), Event()
    failures: list[Exception] = []
    stopped: list[bool] = []
    original = AuditLog.append
    original_control_append = StoreControlAudit.append

    def held_append(
        self: AuditLog, action: str, payload: object, context: AuditContext
    ) -> AuditHead:
        if action == "control.go_live":
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        return original(self, action, payload, context)

    def observed_append(
        self: StoreControlAudit, action: str, payload: Mapping[str, object], actor: str
    ) -> None:
        if action == "control.lva_void":
            with state._decision_lock:
                assert state._stop_live
                assert not state._live_authorized
                assert state._lva is None
            ram_reduced.set()
        original_control_append(self, action, payload, actor)

    monkeypatch.setattr(StoreControlAudit, "append", observed_append)
    monkeypatch.setattr(AuditLog, "append", held_append)
    with (
        _history_native_owners(directory, 300, fresh=True) as (store, ej, at),
        closing(ControlRuntime(store, ej, at)) as runtime,
    ):
        state = runtime.authority
        built = package()
        before = _history_sequence(store)
        startup = store.core_writer.call(
            lambda writer: (
                AuditLog(writer, at).verify(),
                writer.query("SELECT action FROM audit_log WHERE seq=?", (before,)),
                AuditLog(writer, at).payload(before),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert startup[0].sequence == before
        assert startup[1] == [("SQLITE_STARTUP_GRADE",)]
        assert startup[2]["ts_utc_ns"] == at.now_utc_ns()
        audit = StoreControlAudit(store.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert tuple(audit.control_rows()) == ()
        assert _history_sequence(store) == before

        def grant() -> None:
            try:
                state.go_live(
                    consent=consent(built, pressed_ns=at.now_utc_ns()), package=built, actor="HUMAN"
                )
            except Exception as error:  # noqa: BLE001 -- Preserve actual owned worker failure.
                failures.append(error)

        def stop() -> None:
            result = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
            stopped.append(result.outcome.audited)

        granting, stopping = Thread(target=grant), Thread(target=stop)
        granting.start()
        try:
            assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            stopping.start()
            assert ram_reduced.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), (
                "RAM STOP blocked behind actual database IO"
            )
            with state._decision_lock:
                assert state._stop_live
                assert not state._live_authorized
                assert state._lva is None
            assert stopping.is_alive(), "native audit cannot finish before Writer release"
        finally:
            release.set()
            granting.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if stopping.ident is not None:
                stopping.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not granting.is_alive()
        assert not stopping.is_alive()
        assert stopped == [True]
        assert len(failures) == 1
        assert isinstance(failures[0], AuthorityRefusedError)
        assert (state.live_authorized, state.lva) == (False, None)
        assert state.stop_live_active
        assert _history_sequence(store) == before + 2
        rows = tuple(audit.control_rows())
        assert [action for action, _ in rows] == ["control.go_live", "control.lva_void"]
        assert rows[1][1] == {
            "reason": "STOP_LIVE",
            "lva_id": None,
            "consent_id": None,
            "at_utc_ns": at.now_utc_ns(),
        }


def test_real_system_clock_default_16mib_prefix_and_stop_observation(  # noqa: PLR0915 -- One closed native measurement/cleanup record.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Raw native observation only; no read-budget, Root/CLOCK, issuer or phase approval."""
    registry = default_registry()
    prealloc = registry.resolve("exec.ejournal.prealloc_mb").default.value
    spares = registry.resolve("exec.ejournal.spare_files").default.value
    timeout = registry.resolve("exec.journal.db_timeout_ms").default.value
    assert type(prealloc) is int
    assert type(spares) is int
    assert type(timeout) is int
    assert prealloc == 16
    directory = tmp_path / "real-clock-prefix16-DATA"
    directory.mkdir(mode=0o700)
    at = SystemClock()
    metrics: dict[str, object] = {
        "format": "p5.control-prefix.read-observation.v1",
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "owner_uid": os.geteuid(),
        "clock": type(at).__name__,
        "capacity_bytes": prealloc * 1024 * 1024,
        "spare_files": spares,
        "declared_historical_rows": 2048,
        "captured_product_timeout_ms": timeout,
        "timeout_purpose": (
            "original note post-fsync deadline includes its read, excludes mutex wait; "
            "no prefix-only read deadline"
        ),
        "prefix_read_deadline_ns": None,
        "setup_wait_ms": FUNCTIONAL_JOURNAL_WAIT_MS,
        "history_loading": "PUBLIC DATA original codec batch, not per-note producer proof",
        "software_approval": False,
        "phase_accepted": False,
    }
    row_count = 2048

    def load_public_history(owner: EmergencyJournal) -> None:
        # Batch DATA setup avoids measuring quadratic per-note seeding work. The
        # actual native LOG inode/length/custody is retained, and the ORIGINAL
        # codec constructs every closed row and the original-format HEAD.
        provisioned = ControlFallback.provision(
            owner, RecordingAudit(), timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        provisioned.close()
        files = ControlFiles(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            with files._mutex, owner._mutex:
                info = os.fstat(files._file)
                head = initial(info.st_dev, info.st_ino, owner.capacity)
                chunks: list[bytes] = []
                end = 0
                captured = at.now_utc_ns()
                for index in range(row_count):
                    row, raw = encode_note(
                        head,
                        "control.user_stop_trip",
                        {"index": index, "at_utc_ns": captured},
                        "TEST.DATA",
                        captured,
                    )
                    chunks.append(raw)
                    end += len(raw)
                    head = {**head, "seq": row["seq"], "head": row["hash"], "end": end}
                data = b"".join(chunks)
                assert len(data) < owner.capacity
                assert os.pwrite(files._file, data, 0) == len(data)
                os.fsync(files._file)
                anchor = canonical_bytes(head) + b"\n"
                assert os.pwrite(files._anchor_fd, anchor, 0) == len(anchor)
                os.ftruncate(files._anchor_fd, len(anchor))
                os.fsync(files._anchor_fd)
                files.directory.file_check(LOG, files._file)
                files.directory.file_check(HEAD, files._anchor_fd)
                assert os.fstat(files._file).st_size == owner.capacity
                metrics["fixture_prefix_bytes"] = len(data)
                metrics["fixture_prefix_sha256"] = hashlib.sha256(data).hexdigest()
        finally:
            files.close()

    try:
        started = at.monotonic_ns()
        with closing(
            EmergencyJournal(
                directory,
                "read16_DATA",
                at,
                owner_uid=os.geteuid(),
                prealloc_mb=prealloc,
                spare_files=spares,
            )
        ) as emergency:
            metrics["EJ_construction_ns"] = at.monotonic_ns() - started
            load_public_history(emergency)
            started = at.monotonic_ns()
            with closing(ControlFallback(emergency, timeout_ms=timeout)) as fallback:
                metrics["fallback_construction_ns"] = at.monotonic_ns() - started
                started = at.monotonic_ns()
                prefix = fallback.prefix_snapshot()
                metrics["snapshot_ns"] = at.monotonic_ns() - started
                assert prefix["seq"] == row_count
                assert prefix["capacity"] == prealloc * 1024 * 1024
                started = at.monotonic_ns()
                with fallback.prefix_guard(prefix):
                    metrics["guard_entry_ns"] = at.monotonic_ns() - started
                started = at.monotonic_ns()
                assert fallback.prefix_suffix(prefix) == ()
                metrics["suffix_ns"] = at.monotonic_ns() - started
                metrics["before_prefix"] = dict(prefix)
                entered = Event()
                failures: list[Exception] = []
                original_read = ControlFiles._read

                def observed_read(self: ControlFiles, name: str, fd: int, maximum: int) -> bytes:
                    # No delay and no substituted bytes; signal only a real LOG
                    # read under the original prefix owner's actual mutex.
                    if self is fallback._files and name == LOG:
                        entered.set()
                    return original_read(self, name, fd, maximum)

                monkeypatch.setattr(ControlFiles, "_read", observed_read)

                def reader() -> None:
                    started = at.monotonic_ns()
                    try:
                        assert fallback.prefix_snapshot() == prefix
                    except Exception as error:  # noqa: BLE001 -- Preserve real read failure.
                        failures.append(error)
                    finally:
                        metrics["contended_snapshot_ns"] = at.monotonic_ns() - started

                def stop() -> None:
                    try:
                        assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                        beginning = at.monotonic_ns()
                        with fallback._files._mutex:
                            acquired = at.monotonic_ns()
                            metrics["stop_mutex_wait_ns"] = acquired - beginning
                            try:
                                fallback.note(
                                    "control.emergency_mode",
                                    {
                                        "command": "STOP",
                                        "run_id": "read16_DATA",
                                        "lva_id": None,
                                        "at_utc_ns": at.now_utc_ns(),
                                    },
                                    "TEST.DATA",
                                )
                                metrics["stop_durable_note_returned"] = True
                            finally:
                                ending = at.monotonic_ns()
                                metrics["stop_original_note_io_ns"] = ending - acquired
                                metrics["stop_total_ns"] = ending - beginning
                    except Exception as error:  # noqa: BLE001 -- Refusal is data, never permission.
                        metrics["stop_error"] = type(error).__name__ + ":" + str(error)
                        failures.append(error)

                observer, stopper = Thread(target=reader), Thread(target=stop)
                stopper.start()
                observer.start()
                observer.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                stopper.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert not observer.is_alive()
                assert not stopper.is_alive()
                if failures:
                    raise failures[0]  # noqa: TRY301 -- Re-raise the actual owned worker failure.
                current = fallback.prefix_snapshot()
                metrics["after_prefix"] = dict(current)
                assert current["seq"] == row_count + 1
                rows = fallback.control_rows()
                assert len(rows) == row_count + 1
                assert rows[-1][0] == "control.emergency_mode"
                assert rows[-1][1]["command"] == "STOP"
                metrics["structural_observation_complete"] = True
    except Exception as error:  # Print original real failure before re-raising.
        metrics["observation_error"] = type(error).__name__ + ":" + str(error)
        raise
    finally:
        with capsys.disabled():
            print(  # noqa: T201 -- Preserve the public actual timing record in original native raw output.
                "PREFIX16M-OBSERVATION "
                + json.dumps(metrics, sort_keys=True, separators=(",", ":")),
                flush=True,
            )
