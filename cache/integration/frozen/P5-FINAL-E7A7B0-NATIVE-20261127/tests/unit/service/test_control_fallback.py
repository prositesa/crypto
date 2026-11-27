"""E16 real private-file mechanics under the tester's measured UID, not Core1001.

ManualClock/business consent are DATA; fsync faults call the real syscall first.
No kernel credentials, read-only mount, durable grant or full service claim.
"""

from __future__ import annotations

import errno
import os
import signal
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.control.support import AuditDownError, RecordingAudit, clock, consent, package
from trader.execution.ejournal import EmergencyJournal
from trader.sys.control.authority import AuthorityState, VoidReason
from trader.sys.service.control_fallback import ControlFallback
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from os import PathLike
    from pathlib import Path

    from trader_domain.clock import ManualClock

LOG, HEAD, TEMP = "control-notes.ejc", ".control-notes.head", ".control-notes.pending"
ACTION = "control.stop_live"

type Storage = tuple[EmergencyJournal, ControlFallback, RecordingAudit]


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[Storage]:
    directory = tmp_path / "actual-ej"
    directory.mkdir(mode=0o700)
    owner = EmergencyJournal(
        directory, "test-boot", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    audit = RecordingAudit()
    fallback = ControlFallback.provision(  # guard-ok: ManualClock fsync budget
        owner, audit, timeout_ms=500
    )
    try:
        yield owner, fallback, audit
    finally:
        fallback.close()
        owner.close()


def _note(fallback: ControlFallback, owner: EmergencyJournal) -> None:
    fallback.note(ACTION, {"at_utc_ns": owner.clock.now_utc_ns(), "reason": "STOP_LIVE"}, "HUMAN")


def test_real_fsync_order_detached_readback_and_restart_without_db(
    storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, fallback, _audit = storage
    directory = fallback.directory.path
    before_dispatch = (directory / owner.file_name).read_bytes()
    real_sync = os.fsync
    events: list[tuple[int, object, object]] = []

    def synced(fd: int) -> None:
        real_sync(fd)
        head = cast("dict[str, object]", loads_strict((directory / HEAD).read_bytes()))
        events.append((os.fstat(fd).st_ino, head["pending"], head["seq"]))

    monkeypatch.setattr(os, "fsync", synced)
    _note(fallback, owner)
    log_inode = (directory / LOG).stat().st_ino
    assert len(events) == 5
    assert events[2] == (log_inode, True, 0)
    assert events[-1] == (directory.stat().st_ino, False, 1)
    rows = fallback.control_rows()
    assert rows == ((ACTION, {"at_utc_ns": owner.clock.now_utc_ns(), "reason": "STOP_LIVE"}),)
    rows[0][1]["reason"] = "mutated detached DATA"
    assert fallback.control_rows()[0][1]["reason"] == "STOP_LIVE"
    assert (directory / owner.file_name).read_bytes() == before_dispatch
    fallback.close()
    owner.close()
    reopened = EmergencyJournal(
        directory, "test-boot", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    recovered = ControlFallback(  # guard-ok: ManualClock fsync budget
        reopened, timeout_ms=500
    )
    try:
        assert recovered.control_rows()[0][0] == ACTION
        assert os.fstat(recovered.directory.fd).st_uid == os.geteuid()
    finally:
        recovered.close()
        reopened.close()


def test_actual_authority_drops_before_fallback_and_never_restores_void(storage: Storage) -> None:
    owner, fallback, audit = storage
    state = AuthorityState(audit=audit, fallback=fallback, clock=owner.clock)
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    audit.down = True
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert receipt.outcome.fallback_noted
    assert not receipt.outcome.audited
    assert not state.live_authorized
    assert state.lva is None
    fallback.close()
    restarted = ControlFallback(  # guard-ok: ManualClock fsync budget
        owner, timeout_ms=500
    )
    try:
        audit.down = False
        restored = AuthorityState(audit=audit, fallback=restarted, clock=owner.clock)
        assert not restored.restore(
            record, recovery_passed=True, current_consent_id=record.consent_id
        )
        assert not restored.live_authorized
    finally:
        restarted.close()


@pytest.mark.parametrize("fault_at", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("fault_kind", ["failed", "late"])
def test_every_fsync_failure_or_late_return_latches_and_never_reopens_empty(
    storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
    fault_at: int,
    fault_kind: str,
) -> None:
    owner, fallback, _audit = storage
    real_sync, count = os.fsync, 0

    def fault(fd: int) -> None:
        nonlocal count
        real_sync(fd)
        count += 1
        if count == fault_at:
            if fault_kind == "failed":
                raise OSError(errno.EROFS, "test-only fsync fault after actual syscall")
            cast("ManualClock", owner.clock).advance_ns(501_000_000)

    monkeypatch.setattr(os, "fsync", fault)
    with pytest.raises(SinkFailureError, match="CONTROL_FALLBACK_HELD"):
        _note(fallback, owner)
    assert count == fault_at
    with pytest.raises(SinkFailureError, match="CONTROL_FALLBACK_HELD"):
        fallback.control_rows()
    monkeypatch.setattr(os, "fsync", real_sync)
    fallback.close()
    if fault_at < 5:
        with pytest.raises(SinkFailureError, match="CONTROL_FALLBACK_UNAVAILABLE"):
            ControlFallback(  # guard-ok: ManualClock fsync budget
                owner, timeout_ms=500
            )
    else:
        reopened = ControlFallback(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )
        try:
            assert reopened.control_rows()[0][0] == ACTION  # Already durable, no empty reset.
        finally:
            reopened.close()


@pytest.mark.parametrize(
    ("action", "payload", "actor"),
    [
        ("control.go_live", {"at_utc_ns": 0}, "HUMAN"),
        (ACTION, {"at_utc_ns": True}, "HUMAN"),
        (ACTION, {"at_utc_ns": 0, "live_authorized": True}, "HUMAN"),
        (ACTION, {"at_utc_ns": 0, "data": "x" * 4097}, "HUMAN"),
        (ACTION, {"at_utc_ns": 0}, "not a token"),
    ],
)
def test_closed_reducing_data_and_bounds_never_persist_grants(
    storage: Storage,
    action: str,
    payload: dict[str, object],
    actor: str,
) -> None:
    _owner, fallback, _audit = storage
    before = {p.name: p.read_bytes() for p in fallback.directory.path.iterdir()}
    with pytest.raises(SinkFailureError):
        fallback.note(action, payload, actor)
    assert (fallback.directory.path / LOG).read_bytes() == before[LOG]
    head = cast("dict[str, object]", loads_strict((fallback.directory.path / HEAD).read_bytes()))
    assert head["pending"] is True
    assert head["seq"] == 0
    with pytest.raises(SinkFailureError):
        fallback.control_rows()
    fallback.close()
    with pytest.raises(SinkFailureError):
        ControlFallback(  # guard-ok: ManualClock fsync budget
            _owner, timeout_ms=500
        )


def test_fresh_provision_is_explicit_and_requires_readable_empty_audit(tmp_path: Path) -> None:
    directory = tmp_path / "fresh"
    directory.mkdir(mode=0o700)
    owner = EmergencyJournal(
        directory, "fresh", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    try:
        before = set(directory.iterdir())
        with pytest.raises(SinkFailureError):
            ControlFallback(  # guard-ok: ManualClock fsync budget
                owner, timeout_ms=500
            )
        assert set(directory.iterdir()) == before
        with pytest.raises(AuditDownError, match=r"core\.db unreadable"):
            ControlFallback.provision(  # guard-ok: ManualClock fsync budget
                owner, RecordingAudit(unreadable=True), timeout_ms=500
            )
        assert set(directory.iterdir()) == before
        audit = RecordingAudit()
        audit.append(ACTION, {"at_utc_ns": 0}, "HUMAN")
        with pytest.raises(SinkFailureError):
            ControlFallback.provision(  # guard-ok: ManualClock fsync budget
                owner, audit, timeout_ms=500
            )
        assert set(directory.iterdir()) == before
        fallback = ControlFallback.provision(  # guard-ok: ManualClock fsync budget
            owner, RecordingAudit(), timeout_ms=500
        )
        fallback.close()
        with pytest.raises(SinkFailureError):
            ControlFallback.provision(  # guard-ok: ManualClock fsync budget
                owner, RecordingAudit(), timeout_ms=500
            )
    finally:
        owner.close()


def test_isolated_old_log_prefix_cannot_remove_later_committed_note(storage: Storage) -> None:
    owner, fallback, _audit = storage
    _note(fallback, owner)
    log = fallback.directory.path / LOG
    prefix = log.read_bytes()
    _note(fallback, owner)
    fallback.close()
    with log.open("r+b") as stream:
        assert stream.write(prefix) == len(prefix)
        stream.flush()
        os.fsync(stream.fileno())
    with pytest.raises(SinkFailureError):
        ControlFallback(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )


def test_real_kill_after_log_fsync_leaves_required_anchor_pending(
    storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, fallback, _audit = storage
    real_sync = os.fsync
    log_inode = (fallback.directory.path / LOG).stat().st_ino

    def kill_after_log(fd: int) -> None:
        real_sync(fd)
        if os.fstat(fd).st_ino == log_inode:
            os.kill(os.getpid(), signal.SIGKILL)

    pid = os.fork()
    if pid == 0:
        monkeypatch.setattr(os, "fsync", kill_after_log)
        _note(fallback, owner)
        os._exit(1)
    waited, status = os.waitpid(pid, 0)
    assert waited == pid
    assert os.waitstatus_to_exitcode(status) == -int(signal.SIGKILL)
    fallback.close()
    with pytest.raises(SinkFailureError):
        ControlFallback(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )


def test_capacity_refusal_durably_blocks_reopen_instead_of_losing_void(storage: Storage) -> None:
    owner, fallback, _audit = storage
    for _ in range(owner.capacity // 3000 + 1):
        try:
            fallback.note(
                ACTION, {"at_utc_ns": owner.clock.now_utc_ns(), "DATA": "x" * 3000}, "HUMAN"
            )
        except SinkFailureError:
            break
    else:
        pytest.fail("actual registered preallocation limit was not reached")
    assert (fallback.directory.path / LOG).stat().st_size == owner.capacity
    fallback.close()
    with pytest.raises(SinkFailureError):
        ControlFallback(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )


def test_first_temp_allocation_failure_cannot_revive_actual_voided_authority(
    storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, fallback, audit = storage
    state = AuthorityState(audit=audit, fallback=fallback, clock=owner.clock)
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    original, attempts = os.open, 0

    def fail_first_temp(
        path: str | bytes | PathLike[str] | PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal attempts
        if path == ".control-notes.pending" and flags & os.O_EXCL and not attempts:
            attempts += 1
            raise OSError(errno.ENOSPC, "DATA first TEMP allocation failure")
        return original(path, flags, mode, dir_fd=dir_fd)

    audit.down = True
    monkeypatch.setattr(os, "open", fail_first_temp)
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert not state.live_authorized
    assert not receipt.outcome.fallback_noted
    assert attempts == 1
    fallback.close()
    audit.down = False
    try:
        restarted_fallback = ControlFallback(  # guard-ok: ManualClock fsync budget
            owner, timeout_ms=500
        )
    except SinkFailureError:
        return  # Genuine startup history refusal cannot construct a restoring owner.
    try:
        restarted = AuthorityState(audit=audit, fallback=restarted_fallback, clock=owner.clock)
        assert not restarted.restore(
            record, recovery_passed=True, current_consent_id=record.consent_id
        )
        assert not restarted.live_authorized
    finally:
        restarted_fallback.close()
