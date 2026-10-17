"""Errors raised by Python itself reach the caller as they are (review findings F7 and SWSC-07).

``_is_authorization_error`` read ``exc.sqlite_errorcode``, which an error raised by the ``sqlite3``
module itself does not have (``ProgrammingError`` for a wrong binding count or for several
statements in one string). The caller got an ``AttributeError`` and lost the real cause.
"""

import sqlite3
from typing import cast

import pytest

from tests.unit.store.support import windows_only
from trader.store import (
    DatabaseSettings,
    ReaderConnection,
    ReadOnlyViolationError,
    Store,
    StoreError,
    StoreRefusal,
)
from trader.store import connection as connection_module
from trader_domain.clock import ManualClock

pytestmark = windows_only

PYTHON_LEVEL_ERRORS = [
    ("SELECT 1; SELECT 2", ()),  # several statements in one string
    ("SELECT ?", ()),  # too few bindings
    ("SELECT 1", (1,)),  # too many bindings
    ("SELECT :name", {}),  # a named binding that is missing
]


@pytest.mark.parametrize(("sql", "params"), PYTHON_LEVEL_ERRORS)
def test_the_reader_passes_a_python_level_error_through(
    clock: ManualClock, core_settings: DatabaseSettings, sql: str, params: object
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        reader = store.open_reader(core_settings)
        with pytest.raises(sqlite3.ProgrammingError) as raised:
            reader.query(sql, cast("tuple[int, ...]", params))
        assert not isinstance(raised.value, StoreError)
        assert reader.query("SELECT 1") == [(1,)], "and the handle is still usable"


@pytest.mark.parametrize(("sql", "params"), PYTHON_LEVEL_ERRORS)
def test_the_writer_passes_a_python_level_error_through(
    clock: ManualClock, core_settings: DatabaseSettings, sql: str, params: object
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        with pytest.raises(sqlite3.ProgrammingError):
            writer.query(sql, cast("tuple[int, ...]", params))
        with pytest.raises(sqlite3.ProgrammingError):
            writer.execute(sql, cast("tuple[int, ...]", params))
        assert writer.query("SELECT 1") == [(1,)]


def test_a_real_refusal_is_still_a_typed_refusal(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
        reader = store.open_reader(core_settings)
        with pytest.raises(ReadOnlyViolationError) as refused:
            reader.query("INSERT INTO t DEFAULT VALUES")
        assert refused.value.refusal is StoreRefusal.READ_ONLY_VIOLATION


class RaisesOnExecute:
    """Stands in for a ``sqlite3.Connection`` whose ``execute`` raises a prepared error."""

    def __init__(self, error: sqlite3.Error) -> None:
        self.error = error

    def execute(self, _sql: str) -> None:
        raise self.error


def test_the_checkpoint_probe_survives_an_error_without_a_sqlite_code(
    core_settings: DatabaseSettings,
) -> None:
    """A probe that cannot be answered is reported as "not refused" (False), not as a crash."""
    stub = cast("sqlite3.Connection", RaisesOnExecute(sqlite3.ProgrammingError("raised by Python")))
    assert ReaderConnection(core_settings, stub).checkpoint_is_refused() is False


def test_the_checkpoint_probe_recognises_the_authorizer_refusal(
    core_settings: DatabaseSettings,
) -> None:
    refusal = sqlite3.DatabaseError("authorization denied")
    refusal.sqlite_errorcode = sqlite3.SQLITE_AUTH
    stub = cast("sqlite3.Connection", RaisesOnExecute(refusal))
    assert ReaderConnection(core_settings, stub).checkpoint_is_refused() is True


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (sqlite3.ProgrammingError("You can only execute one statement at a time."), False),
        (sqlite3.DatabaseError("not authorized"), True),  # a refused function call: no code
        (sqlite3.OperationalError("unable to open database file"), False),
    ],
)
def test_authorization_errors_are_recognised_with_or_without_an_error_code(
    error: sqlite3.DatabaseError, expected: bool
) -> None:
    assert connection_module._is_authorization_error(error) is expected


def test_authorization_errors_are_recognised_by_their_code() -> None:
    coded = sqlite3.DatabaseError("authorization denied")
    coded.sqlite_errorcode = sqlite3.SQLITE_AUTH
    assert connection_module._is_authorization_error(coded) is True
    other = sqlite3.OperationalError("database is locked")
    other.sqlite_errorcode = sqlite3.SQLITE_BUSY
    assert connection_module._is_authorization_error(other) is False
