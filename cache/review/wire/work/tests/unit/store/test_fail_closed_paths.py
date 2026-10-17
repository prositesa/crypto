"""Fail-closed paths of the Store that the verification pass found unexecuted by any test.

Source: ARCHITECTURE.md AR-D-07 (SW-1, SW-2, SW-5 and the BLOCKER row of the grade table). The
earlier tests replace ``WriterLock.verify_still_held`` or ``checkpoint_is_refused`` by a stub; the
tests here make the real OS lock go away and the real handle drift, so the detection is shown to
work and not only the reaction to a stubbed answer.

Each test fails if the code under test is changed to accept the faulty state (the verification
pass checked that by mutation on a scratch copy; see docs/evidence/step-1b/gates.md).
"""

import msvcrt
import os
from pathlib import Path

import pytest

from tests.unit.store.damage import run_unfenced
from tests.unit.store.support import windows_only
from trader.store import (
    DatabaseSettings,
    InvariantStatus,
    ReaderConnection,
    SqliteGrade,
    SqliteGradeBlockerError,
    Store,
    WriterLock,
)
from trader.store import store as store_module
from trader.store.constants import LOCK_REGION_LENGTH, LOCK_REGION_OFFSET
from trader_domain.clock import ManualClock

pytestmark = windows_only

AFFECTED_RELEASE = "3.50.4"  # the release this PC bundles (AR-T-04); affected by the WAL-reset bug


def test_a_lock_that_was_really_lost_is_reported_and_the_probe_does_not_keep_it(
    tmp_path: Path, clock: ManualClock
) -> None:
    """``verify_still_held`` is False when the OS lock is gone, and its probe lock is dropped."""
    database = tmp_path / "core.db"
    lock = WriterLock(database, clock)
    lock.acquire()
    held_fd = lock._fd
    assert held_fd is not None
    assert lock.verify_still_held() is True
    # Take the OS lock away behind the object's back (what a lost lock looks like to the object).
    os.lseek(held_fd, LOCK_REGION_OFFSET, os.SEEK_SET)
    msvcrt.locking(held_fd, msvcrt.LK_UNLCK, LOCK_REGION_LENGTH)

    assert lock.verify_still_held() is False

    # The probe took the lock to find that out; it must have given it back, or a new owner is
    # locked out by a check that was only meant to look.
    other = WriterLock(database, clock)
    other.acquire()
    other.release()
    lock.release()


def test_a_reader_that_cannot_prove_the_checkpoint_refusal_is_not_kept_on_an_affected_release(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The BLOCKER row for a violated SW-2 at ``open_reader``: refused, closed, not registered."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: AFFECTED_RELEASE)
    with Store(clock) as store:
        store.open_writer(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(ReaderConnection, "checkpoint_is_refused", lambda _self: False)
            with pytest.raises(SqliteGradeBlockerError) as refused:
                store.open_reader(core_settings)
        assert refused.value.record.grade is SqliteGrade.BLOCKER
        sw2 = store.verify_handles()[1]
        assert sw2.status is InvariantStatus.VERIFIED
        assert sw2.evidence.startswith("0 read-only connection(s)")
        assert store.grade().grade is SqliteGrade.WARN


def test_a_writer_that_was_switched_to_query_only_is_reported_violated(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """Pragma drift on the writer (it would silently stop writing) is seen by the start check."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        run_unfenced(writer, "PRAGMA query_only=ON")
        sw1 = store.verify_handles()[0]
        assert sw1.status is InvariantStatus.VIOLATED
        assert "query_only" in sw1.evidence
        run_unfenced(writer, "PRAGMA query_only=OFF")
        assert store.verify_handles()[0].status is InvariantStatus.VERIFIED
