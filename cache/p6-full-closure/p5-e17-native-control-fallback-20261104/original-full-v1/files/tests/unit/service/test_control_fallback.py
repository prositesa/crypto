"""E16 real private-file mechanics under the tester's measured UID, not Core1001.

ManualClock/business consent are DATA; fsync faults call the real syscall first.
No kernel credentials, read-only mount, durable grant or full service claim.
"""

from __future__ import annotations

import errno
import os
import signal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.control.support import AuditDownError, RecordingAudit, clock, consent, package
from trader.execution.ejournal import EmergencyJournal
from trader.sys.control.authority import AuthorityState, VoidReason
from trader.sys.service.control_fallback import ControlFallback
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from collections.abc import Iterator

LOG, HEAD, TEMP = "control-notes.ejc", ".control-notes.head", ".control-notes.pending"
ACTION = "control.stop_live"


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[tuple[EmergencyJournal, ControlFallback, RecordingAudit]]:
    directory = tmp_path / "actual-ej"
    directory.mkdir(mode=0o700)
    owner = EmergencyJournal(
        directory, "test-boot", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    audit = RecordingAudit()
    fallback = ControlFallback.provision(owner, audit, timeout_ms=500)
    try:
        yield owner, fallback, audit
    finally:
        fallback.close()
        owner.close()


def _note(fallback: ControlFallback, owner: EmergencyJournal) -> None:
    fallback.note(ACTION, {"at_utc_ns": owner.clock.now_utc_ns(), "reason": "STOP_LIVE"}, "HUMAN")


def test_real_fsync_order_detached_readback_and_restart_without_db(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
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
    cast("dict[str, object]", rows[0][1])["reason"] = "mutated detached DATA"
    assert fallback.control_rows()[0][1]["reason"] == "STOP_LIVE"
    assert (directory / owner.file_name).read_bytes() == before_dispatch
    fallback.close()
    owner.close()
    reopened = EmergencyJournal(
        directory, "test-boot", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    recovered = ControlFallback(reopened, timeout_ms=500)
    try:
        assert recovered.control_rows()[0][0] == ACTION
        assert os.fstat(recovered.directory.fd).st_uid == os.geteuid()
    finally:
        recovered.close()
        reopened.close()


def test_actual_authority_drops_before_fallback_and_never_restores_void(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
) -> None:
    owner, fallback, audit = storage
    state = AuthorityState(audit=audit, fallback=fallback, clock=owner.clock)
    built = package()
    record = state.go_live(consent=consent(built), package=built, actor="HUMAN")
    audit.down = True
    receipt = state.void(VoidReason.STOP_LIVE, actor="HUMAN")
    assert receipt.outcome.fallback_noted and not receipt.outcome.audited
    assert not state.live_authorized and state.lva is None
    fallback.close()
    restarted = ControlFallback(owner, timeout_ms=500)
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
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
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
            ControlFallback(owner, timeout_ms=500)
    else:
        reopened = ControlFallback(owner, timeout_ms=500)
        try:
            assert reopened.control_rows()[0][0] == ACTION  # Already durable, no empty reset.
        finally:
            reopened.close()


@pytest.mark.parametrize(
    "damage",
    [
        "log-truncate",
        "log-byte",
        "anchor-loss",
        "anchor-seq",
        "pending",
        "hardlink",
        "symlink",
        "mode",
        "replacement",
    ],
)
def test_corrupt_partial_or_unsafe_files_refuse_without_repair(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
    damage: str,
) -> None:
    owner, fallback, _audit = storage
    _note(fallback, owner)
    directory = fallback.directory.path
    fallback.close()
    log, head = directory / LOG, directory / HEAD
    if damage == "log-truncate":
        os.truncate(log, 1)
    elif damage == "log-byte":
        with log.open("r+b") as stream:
            stream.write(b"!")
    elif damage == "anchor-loss":
        head.unlink()
    elif damage == "anchor-seq":
        value = cast("dict[str, object]", loads_strict(head.read_bytes()))
        head.write_bytes(canonical_bytes({**value, "seq": 0}) + b"\n")
    elif damage == "pending":
        (directory / TEMP).write_bytes(b"uncommitted DATA")
    elif damage == "hardlink":
        os.link(log, directory / "foreign-alias")
    elif damage == "symlink":
        log.rename(directory / "held-old")
        log.symlink_to("held-old")
    elif damage == "mode":
        log.chmod(0o400)
    else:
        old = log.read_bytes()
        log.rename(directory / "held-old")
        log.write_bytes(old)
        log.chmod(0o600)
        assert log.stat().st_ino != (directory / "held-old").stat().st_ino

    def inventory() -> dict[str, tuple[int, ...]]:
        result: dict[str, tuple[int, ...]] = {}
        for entry in directory.iterdir():
            info = entry.lstat()
            result[entry.name] = (
                info.st_dev,
                info.st_ino,
                info.st_uid,
                info.st_gid,
                info.st_mode,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
        return result

    before = inventory()
    with pytest.raises(SinkFailureError, match="CONTROL_FALLBACK_UNAVAILABLE"):
        ControlFallback(owner, timeout_ms=500)
    assert inventory() == before
    with pytest.raises(SinkFailureError, match="CONTROL_PROVISION_REFUSED"):
        ControlFallback.provision(owner, RecordingAudit(), timeout_ms=500)


def test_lifetime_flock_refuses_a_distinct_process_and_releases_after_close(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
) -> None:
    owner, fallback, _audit = storage
    pid = os.fork()
    if pid == 0:
        try:
            ControlFallback(owner, timeout_ms=500)
        except SinkFailureError:
            os._exit(0)
        os._exit(1)
    waited, status = os.waitpid(pid, 0)
    assert waited == pid and os.waitstatus_to_exitcode(status) == 0
    fallback.close()
    subsequent = ControlFallback(owner, timeout_ms=500)
    subsequent.close()


@pytest.mark.parametrize(
    "action,payload,actor",
    [
        ("control.go_live", {"at_utc_ns": 0}, "HUMAN"),
        (ACTION, {"at_utc_ns": True}, "HUMAN"),
        (ACTION, {"at_utc_ns": 0, "live_authorized": True}, "HUMAN"),
        (ACTION, {"at_utc_ns": 0, "data": "x" * 4097}, "HUMAN"),
        (ACTION, {"at_utc_ns": 0}, "not a token"),
    ],
)
def test_closed_reducing_data_and_bounds_never_persist_grants(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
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
        ControlFallback(_owner, timeout_ms=500)


def test_fresh_provision_is_explicit_and_requires_readable_empty_audit(tmp_path: Path) -> None:
    directory = tmp_path / "fresh"
    directory.mkdir(mode=0o700)
    owner = EmergencyJournal(
        directory, "fresh", clock(), owner_uid=os.geteuid(), prealloc_mb=1, spare_files=0
    )
    try:
        before = set(directory.iterdir())
        with pytest.raises(SinkFailureError):
            ControlFallback(owner, timeout_ms=500)
        assert set(directory.iterdir()) == before
        with pytest.raises(AuditDownError, match="core.db unreadable"):
            ControlFallback.provision(owner, RecordingAudit(unreadable=True), timeout_ms=500)
        assert set(directory.iterdir()) == before
        audit = RecordingAudit()
        audit.append(ACTION, {"at_utc_ns": 0}, "HUMAN")
        with pytest.raises(SinkFailureError):
            ControlFallback.provision(owner, audit, timeout_ms=500)
        assert set(directory.iterdir()) == before
        fallback = ControlFallback.provision(owner, RecordingAudit(), timeout_ms=500)
        fallback.close()
        with pytest.raises(SinkFailureError):
            ControlFallback.provision(owner, RecordingAudit(), timeout_ms=500)
    finally:
        owner.close()


def test_isolated_old_log_prefix_cannot_remove_later_committed_note(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
) -> None:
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
        ControlFallback(owner, timeout_ms=500)


def test_real_kill_after_log_fsync_leaves_required_anchor_pending(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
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
    assert waited == pid and os.waitstatus_to_exitcode(status) == -int(signal.SIGKILL)
    fallback.close()
    with pytest.raises(SinkFailureError):
        ControlFallback(owner, timeout_ms=500)


def test_closed_owner_cannot_read_control_history_as_empty(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
) -> None:
    owner, fallback, _audit = storage
    owner.close()
    with pytest.raises(SinkFailureError):
        fallback.control_rows()


def test_capacity_refusal_durably_blocks_reopen_instead_of_losing_void(
    storage: tuple[EmergencyJournal, ControlFallback, RecordingAudit],
) -> None:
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
        ControlFallback(owner, timeout_ms=500)
