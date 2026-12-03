"""UNRUN candidate controls for the original existing-Core production opener."""

import os
import sqlite3
import sys
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.support import local_disk_mounts
from trader.store import (
    Store,
    StoreError,
    StoreRefusal,
    WriterLockHeldError,
    core_database_settings,
)
from trader.store.migrate import migrate, observe_schema
from trader_domain.clock import NS_PER_MS, ManualClock


def _seed(directory: Path, clock: ManualClock) -> None:
    with Store(clock, mounts=local_disk_mounts(directory)) as original:
        migrate(original.open_writer(core_database_settings(directory)), clock)


def test_existing_core_pin_is_never_closed_while_original_sqlite_is_alive(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed(data_dir, clock)
    settings = core_database_settings(data_dir)
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    events: list[str] = []
    pin_fds: set[int] = set()
    native_open, native_close, native_connect = os.open, os.close, sqlite3.connect

    class ObservedConnection(sqlite3.Connection):
        opened_database: str

        def close(self) -> None:
            super().close()
            events.append("sqlite-closed:" + self.opened_database.rsplit("mode=", 1)[-1])

    def connect(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        connection = native_connect(
            database, uri=uri, timeout=timeout, autocommit=autocommit, factory=ObservedConnection
        )
        assert isinstance(connection, ObservedConnection)
        connection.opened_database = database
        return connection

    def opened(path: str | os.PathLike[str], flags: int, mode: int = 0o777) -> int:
        fd = native_open(path, flags, mode)
        if Path(path) == settings.path:
            pin_fds.add(fd)
            events.append("pin-opened")
            assert not flags & os.O_CREAT
        return fd

    def closed(fd: int) -> None:
        is_pin = fd in pin_fds
        native_close(fd)
        if is_pin:
            events.append("pin-closed")
            pin_fds.remove(fd)

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", connect)
        patch.setattr(os, "open", opened)
        patch.setattr(os, "close", closed)
        original = Store(clock, mounts=local_disk_mounts(data_dir))
        try:
            writer = original.open_existing_core(
                settings, wait_for_dead_holder=True, check=lambda: None, deadline_ns=deadline
            )
            assert events == ["pin-opened", "sqlite-closed:ro"]
            with writer.existing_core_startup(lambda: None, deadline_ns=deadline):
                assert observe_schema(writer, clock) is not None
                assert writer.query("PRAGMA synchronous") == [(2,)]
            assert events == ["pin-opened", "sqlite-closed:ro"]
            original.close()
            assert events == ["pin-opened", "sqlite-closed:ro", "sqlite-closed:rw", "pin-closed"]
            assert not pin_fds
            assert not original.existing_core_debt
            assert writer.closed
        finally:
            original.close()


def test_original_transaction_checks_same_absolute_deadline_before_commit(
    data_dir: Path, clock: ManualClock
) -> None:
    _seed(data_dir, clock)
    settings = core_database_settings(data_dir)
    allowance = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    deadline = clock.monotonic_ns() + allowance
    expired = TimeoutError("original startup deadline")

    def current() -> None:
        if clock.monotonic_ns() >= deadline:
            raise expired

    original = Store(clock, mounts=local_disk_mounts(data_dir))
    writer = original.open_existing_core(
        settings, wait_for_dead_holder=True, check=current, deadline_ns=deadline
    )

    def original_startup_transaction() -> None:
        with writer.existing_core_startup(current, deadline_ns=deadline), writer.transaction():
            writer.execute("CREATE TABLE startup_deadline_control(v INTEGER) STRICT")
            clock.advance_ns(allowance)

    retired: TimeoutError | None = None
    try:
        with pytest.raises(TimeoutError, match="original startup deadline") as caught:
            original_startup_transaction()
    finally:
        primary = sys.exception()
        try:
            original.close()
        except TimeoutError as error:
            if primary is not None and primary is not error:
                raise BaseExceptionGroup(
                    "control and actual retirement failed", [primary, error]
                ) from None
            retired = error
    # Ordinary deadline expiry is not fatal storage poison: actual cleanup completes.
    assert caught.value is expired
    assert retired is None
    assert not original.existing_core_debt
    assert writer.closed
    with Store(clock, mounts=local_disk_mounts(data_dir)) as observer:
        reader = observer.open_reader(settings)
        assert (
            reader.query("SELECT name FROM sqlite_schema WHERE name='startup_deadline_control'")
            == []
        )


@pytest.mark.parametrize("empty_file", [True, False])
def test_unversioned_core_is_not_initialized_by_normal_existing_open(
    data_dir: Path, clock: ManualClock, empty_file: bool
) -> None:
    settings = core_database_settings(data_dir)
    with Store(clock, mounts=local_disk_mounts(data_dir)) as legacy:
        writer = legacy.open_writer(settings)
        if not empty_file:
            writer.execute("CREATE TABLE preserved_old_fact(v INTEGER) STRICT")
            writer.execute("INSERT INTO preserved_old_fact VALUES(7)")
    body = settings.path.read_bytes()
    original = Store(clock, mounts=local_disk_mounts(data_dir))
    retired: StoreError | None = None
    try:
        with pytest.raises(StoreError) as caught:
            original.open_existing_core(
                settings,
                wait_for_dead_holder=True,
                check=lambda: None,
                deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
            )
    finally:
        primary = sys.exception()
        try:
            original.close()
        except StoreError as error:
            if primary is not None and primary is not error:
                raise BaseExceptionGroup(
                    "control and actual retirement failed", [primary, error]
                ) from None
            retired = error
    assert caught.value.refusal is StoreRefusal.DATABASE_MISSING
    assert retired is None
    assert not original.existing_core_debt
    assert settings.path.read_bytes() == body
    with Store(clock, mounts=local_disk_mounts(data_dir)) as observer:
        reader = observer.open_reader(settings)
        assert observe_schema(reader, clock) is None
        if not empty_file:
            assert reader.query("SELECT v FROM preserved_old_fact") == [(7,)]


def test_contended_same_process_owner_never_opens_an_extra_core_descriptor(
    data_dir: Path, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = core_database_settings(data_dir)
    core_fds: list[int] = []
    native_open = os.open

    def opened(path: str | os.PathLike[str], flags: int, mode: int = 0o777) -> int:
        fd = native_open(path, flags, mode)
        if Path(path) == settings.path:
            core_fds.append(fd)
        return fd

    with Store(clock, mounts=local_disk_mounts(data_dir)) as owner:
        writer = owner.open_writer(settings)
        migrate(writer, clock)
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", opened)
            refused = Store(clock, mounts=local_disk_mounts(data_dir))
            retired: WriterLockHeldError | None = None
            try:
                with pytest.raises(WriterLockHeldError) as caught:
                    refused.open_existing_core(
                        settings,
                        wait_for_dead_holder=False,
                        check=lambda: None,
                        deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
                    )
                # A close of such an extra FD could clear the actual owner's
                # SQLite POSIX locks, despite its separate flock remaining held.
                assert core_fds == []
                assert writer.query("PRAGMA synchronous") == [(2,)]
            finally:
                primary = sys.exception()
                try:
                    refused.close()
                except WriterLockHeldError as error:
                    if primary is not None and primary is not error:
                        raise BaseExceptionGroup(
                            "control and actual retirement failed", [primary, error]
                        ) from None
                    retired = error
            assert isinstance(caught.value, WriterLockHeldError)
            assert retired is None
            assert not refused.existing_core_debt
            assert core_fds == []
            assert writer.lock_still_held()
            assert writer.query("PRAGMA synchronous") == [(2,)]
