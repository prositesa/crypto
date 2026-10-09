"""The open-time pragma checks of both handle kinds can fail (review finding F3 items b, c, d).

On a fixed SQLite release the grade is PASS without looking at the invariants
(``grade_release``), so the check inside ``_configure_writer`` and ``_configure_reader`` is the
only guard against a handle with a wrong ``synchronous``, ``foreign_keys``, ``busy_timeout``,
``wal_autocheckpoint``, ``query_only`` or hardening. On this PC's affected release (3.50.4) the
grade-time re-check masks a missing open-time check, which is why no earlier test noticed. Every
test below therefore fakes a fixed release and damages the handle for real (a pragma changed on the
live connection, the hardening not applied), then expects the open to be refused.
"""

import sqlite3

import pytest

from tests.unit.store.damage import raw_connection
from tests.unit.store.support import windows_only
from trader.store import (
    DatabaseSettings,
    InvariantStatus,
    Store,
    StoreError,
    StoreRefusal,
    WriterLock,
)
from trader.store import connection as connection_module
from trader.store import store as store_module
from trader.store.authorizer import read_only_authorizer
from trader_domain.clock import ManualClock

pytestmark = windows_only

FIXED_RELEASE = "3.51.3"  # carries the WAL-reset fix: the grade is PASS whatever the invariants say

# Pragma name -> a statement that damages it on the live connection.
WRITER_DAMAGE = {
    "synchronous": "PRAGMA synchronous=0",
    "foreign_keys": "PRAGMA foreign_keys=0",
    "busy_timeout": "PRAGMA busy_timeout=1",
    "wal_autocheckpoint": "PRAGMA wal_autocheckpoint=7",
    "query_only": "PRAGMA query_only=1",
}
READER_DAMAGE = {
    "foreign_keys": "PRAGMA foreign_keys=0",
    "busy_timeout": "PRAGMA busy_timeout=1",
    "query_only": "PRAGMA query_only=0",
}


def damage_when_read(patch: pytest.MonkeyPatch, pragma: str, statement: str) -> None:
    """Make ``_scalar(conn, pragma)`` damage the connection first, then read it for real.

    The authorizer of the connection is lifted for the damage: it would refuse the statement.
    """
    real_scalar = connection_module._scalar

    def damaging(conn: sqlite3.Connection, name: str) -> connection_module.SqlValue:
        if name == pragma:
            conn.set_authorizer(None)
            conn.execute(statement).close()
        return real_scalar(conn, name)

    patch.setattr(connection_module, "_scalar", damaging)


def assert_lock_is_free(core_settings: DatabaseSettings, clock: ManualClock) -> None:
    """A refused open gives the writer lock back."""
    with WriterLock(core_settings.path, clock) as lock:
        assert lock.held


@pytest.mark.parametrize("pragma", WRITER_DAMAGE)
def test_a_writer_whose_pragma_drifts_during_the_open_is_refused_on_a_fixed_release(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
    pragma: str,
) -> None:
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: FIXED_RELEASE)
    with Store(clock) as store:
        with monkeypatch.context() as patch:
            damage_when_read(patch, pragma, WRITER_DAMAGE[pragma])
            with pytest.raises(StoreError) as refused:
                store.open_writer(core_settings)
        assert refused.value.refusal is StoreRefusal.PRAGMA_MISMATCH
        assert f"PRAGMA {pragma} is" in refused.value.message
        assert store.verify_handles()[0].evidence.startswith("0 read-write connection(s)")
    assert_lock_is_free(core_settings, clock)


def test_a_writer_without_the_hardening_is_refused_on_a_fixed_release(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The DBCONFIG read-back of the writer (item d): DEFENSIVE must be on, TRUSTED_SCHEMA off."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: FIXED_RELEASE)
    monkeypatch.setattr(connection_module, "_apply_hardening", lambda _conn: None)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.PRAGMA_MISMATCH
    assert "SQLITE_DBCONFIG_DEFENSIVE is not on" in refused.value.message
    assert_lock_is_free(core_settings, clock)


def test_a_live_writer_that_lost_its_hardening_is_reported(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        conn = raw_connection(writer)
        assert writer.pragma_problems() == []
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, False)  # noqa: FBT003
        assert writer.pragma_problems() == ["SQLITE_DBCONFIG_DEFENSIVE is not on"]
        sw1 = store.verify_handles()[0]
        assert sw1.status is InvariantStatus.VIOLATED
        assert "SQLITE_DBCONFIG_DEFENSIVE" in sw1.evidence
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)  # noqa: FBT003
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, True)  # noqa: FBT003
        assert writer.pragma_problems() == ["SQLITE_DBCONFIG_TRUSTED_SCHEMA is not off"]
        conn.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)  # noqa: FBT003
        assert writer.pragma_problems() == []


@pytest.mark.parametrize("pragma", READER_DAMAGE)
def test_a_reader_whose_pragma_drifts_during_the_open_is_refused_on_a_fixed_release(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
    pragma: str,
) -> None:
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: FIXED_RELEASE)
    with Store(clock) as store:
        store.open_writer(core_settings)
        with monkeypatch.context() as patch:
            damage_when_read(patch, pragma, READER_DAMAGE[pragma])
            with pytest.raises(StoreError) as refused:
                store.open_reader(core_settings)
        assert refused.value.refusal is StoreRefusal.PRAGMA_MISMATCH
        assert f"PRAGMA {pragma} is" in refused.value.message
        assert store.verify_handles()[1].evidence.startswith("0 read-only connection(s)")


def test_a_reader_without_the_hardening_is_refused_on_a_fixed_release(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: FIXED_RELEASE)
    with Store(clock) as store:
        store.open_writer(core_settings)
        monkeypatch.setattr(connection_module, "_apply_hardening", lambda _conn: None)
        with pytest.raises(StoreError) as refused:
            store.open_reader(core_settings)
    assert refused.value.refusal is StoreRefusal.PRAGMA_MISMATCH
    assert "SQLITE_DBCONFIG_DEFENSIVE is not on" in refused.value.message


def test_a_live_reader_with_another_busy_timeout_is_reported(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """Item c: the reader compares ``busy_timeout``, and it is the only difference reported."""
    with Store(clock) as store:
        store.open_writer(core_settings)
        reader = store.open_reader(core_settings)
        assert reader.pragma_problems() == []
        conn = reader._connection()
        conn.set_authorizer(None)  # the authorizer would refuse the setter: damage it for real
        conn.execute("PRAGMA busy_timeout=1").close()
        conn.set_authorizer(read_only_authorizer)
        problems = reader.pragma_problems()
        assert len(problems) == 1
        assert "busy_timeout" in problems[0]
        sw2 = store.verify_handles()[1]
        assert sw2.status is InvariantStatus.VIOLATED
        assert "busy_timeout" in sw2.evidence


def test_a_live_writer_with_another_busy_timeout_is_reported(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        conn = raw_connection(writer)
        conn.set_authorizer(None)
        conn.execute("PRAGMA busy_timeout=1").close()
        problems = writer.pragma_problems()
        assert len(problems) == 1
        assert "busy_timeout" in problems[0]
        conn.execute(f"PRAGMA busy_timeout={core_settings.busy_timeout_ms}").close()
        assert writer.pragma_problems() == []
