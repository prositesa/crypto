"""One file, one name, one lock (ARCHITECTURE.md AR-D-07 SW-1; review findings F2 and SWSC-01).

The writer lock and the ``-wal`` and ``-shm`` names used to derive from the SPELLING of the
database path, so a second name for the same file got its own lock and its own WAL: two read-write
connections on one database, the corruption precondition AR-D-07 exists to prevent. Every test
here fails against that behaviour (the verification pass reproduced it with ``os.link`` and with
the trailing dot, the trailing space and the 8.3 short name).
"""

import _winapi
import ctypes
import os
import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.unit.store.support import windows_only
from trader.store import (
    DatabaseFile,
    DatabaseSettings,
    InvariantStatus,
    SqliteGrade,
    Store,
    StoreError,
    StoreRefusal,
    SynchronousMode,
    WriterLock,
    WriterLockHeldError,
    lock_path_for,
    resolve_database_file,
)
from trader.store import database_file as database_file_module
from trader.store import store as store_module
from trader_domain.clock import ManualClock

pytestmark = windows_only

AFFECTED_RELEASE = "3.50.4"  # the release this PC bundles (AR-T-04); affected by the WAL-reset bug


def settings_for(path: Path) -> DatabaseSettings:
    """``core.db`` style settings (``synchronous=FULL``) for ``path``."""
    return DatabaseSettings(path=path, synchronous=SynchronousMode.FULL)


def short_name_of(path: Path) -> Path | None:
    """The 8.3 short form of an existing ``path``, or None when the volume has none."""
    buffer = ctypes.create_unicode_buffer(1024)
    length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    if not length or buffer.value.lower() == str(path).lower():
        return None
    return Path(buffer.value)


def names_in(directory: Path) -> list[str]:
    """Sorted entry names of ``directory``."""
    return sorted(entry.name for entry in directory.iterdir())


# -- a hard link: a second real name for the file ------------------------------------------------


def test_a_hard_link_to_a_database_held_by_another_store_cannot_become_a_second_writer(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    """F2, as reproduced: ``os.link`` needs no privilege and used to open a second writer."""
    alias = data_dir / "alias.db"
    with Store(clock) as first, Store(clock) as second:
        first.open_writer(core_settings)
        os.link(core_settings.path, alias)
        with pytest.raises(StoreError) as refused:
            second.open_writer(settings_for(alias))
        assert refused.value.refusal is StoreRefusal.PATH_INVALID
        assert "hard link" in refused.value.message
        assert not lock_path_for(alias).exists(), "no second lock file may come into being"
        assert not alias.with_name("alias.db-wal").exists(), "and no second WAL"
        assert second.verify_handles()[0].evidence.startswith("0 read-write connection(s)")
        alias.unlink()
        assert first.verify_handles()[0].status is InvariantStatus.VERIFIED


def test_a_file_that_already_has_two_names_is_refused_under_both(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    alias = data_dir / "alias.db"
    core_settings.path.write_bytes(b"")
    os.link(core_settings.path, alias)
    with Store(clock) as store:
        for path in (core_settings.path, alias):
            with pytest.raises(StoreError) as refused:
                store.open_writer(settings_for(path))
            assert refused.value.refusal is StoreRefusal.PATH_INVALID
        with pytest.raises(StoreError):
            store.open_reader(settings_for(alias))
    assert names_in(data_dir) == ["alias.db", "core.db"], "nothing was created beside the files"


def test_the_maintenance_tool_lock_refuses_a_hard_linked_database_too(
    clock: ManualClock, data_dir: Path
) -> None:
    """SW-5: ``ctl restore`` takes ``WriterLock`` directly, without a Store."""
    database = data_dir / "core.db"
    database.write_bytes(b"")
    os.link(database, data_dir / "alias.db")
    with pytest.raises(StoreError) as refused:
        WriterLock(data_dir / "alias.db", clock).acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert not lock_path_for(data_dir / "alias.db").exists()


def test_a_hard_link_made_while_the_writer_runs_is_a_violation_of_sw1(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The WARN grade must stop reporting SW-1 VERIFIED once the file has a second name."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: AFFECTED_RELEASE)
    alias = data_dir / "alias.db"
    with Store(clock) as store:
        store.open_writer(core_settings)
        assert store.grade().grade is SqliteGrade.WARN
        os.link(core_settings.path, alias)
        sw1 = store.verify_handles()[0]
        assert sw1.status is InvariantStatus.VIOLATED
        assert "hard link" in sw1.evidence
        assert store.grade().grade is SqliteGrade.BLOCKER
        alias.unlink()
        assert store.verify_handles()[0].status is InvariantStatus.VERIFIED
        assert store.grade().grade is SqliteGrade.WARN


# -- spellings of the file name that Windows maps to the same file ---------------------------


@pytest.fixture
def held(clock: ManualClock, data_dir: Path) -> Iterator[WriterLock]:
    """The writer lock of ``core.db`` held by this process (released when the test ends)."""
    lock = WriterLock(data_dir / "core.db", clock)
    lock.acquire()
    yield lock
    lock.release()


PLAIN_NAME_REFUSALS = [
    "core.db.",
    "core.db ",
    "core.db::$DATA",
    "core.db:stream",
    "CON",
    "nul.db",
    "COM1.db",
    "A_LONG~1.DB",
    'bad"name.db',
    "star*.db",
]


@pytest.mark.parametrize("name", PLAIN_NAME_REFUSALS)
def test_a_name_that_is_not_a_plain_file_name_is_refused_before_anything_is_touched(
    clock: ManualClock, data_dir: Path, name: str
) -> None:
    """The maintenance tool route (no ``DatabaseSettings``): the resolver refuses by itself."""
    with pytest.raises(StoreError) as refused:
        WriterLock(data_dir / name, clock).acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert names_in(data_dir) == []


@pytest.mark.parametrize("suffix", [".", " ", "::$DATA"], ids=["dot", "space", "stream"])
def test_even_without_the_name_rules_a_spelling_reaches_the_same_lock(
    held: WriterLock,
    clock: ManualClock,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    suffix: str,
) -> None:
    """Second layer: the sidecar comes from the canonical path, not from the spelled one.

    The name rules are switched off here, so only the canonical path stands between the spelling
    and a second lock file (``core.db..writer-lock`` used to come into being).
    """
    monkeypatch.setattr(database_file_module, "database_name_problem", lambda _name: None)
    spelled = Path(str(data_dir / "core.db") + suffix)
    assert held.held
    with pytest.raises(WriterLockHeldError):
        WriterLock(spelled, clock).acquire()
    assert names_in(data_dir) == ["core.db", "core.db.writer-lock"]


def test_the_8_3_short_name_of_the_file_reaches_the_same_lock(
    clock: ManualClock, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = data_dir / "a_long_database_name.db"
    holder = WriterLock(database, clock)
    holder.acquire()
    try:
        short = short_name_of(database)
        if short is None:
            pytest.skip("8.3 short names are disabled on this volume")
        with pytest.raises(StoreError) as refused:
            WriterLock(short, clock).acquire()
        assert refused.value.refusal is StoreRefusal.PATH_INVALID  # the name rule
        monkeypatch.setattr(database_file_module, "database_name_problem", lambda _name: None)
        with pytest.raises(WriterLockHeldError):
            WriterLock(short, clock).acquire()  # and, without it, the canonical path
        assert names_in(data_dir) == [database.name, database.name + ".writer-lock"]
    finally:
        holder.release()


def spellings_of_the_directory(data_dir: Path) -> dict[str, Path]:
    """Spellings of ``data_dir/core.db`` that differ in the directory part or in the letter case."""
    return {
        "upper case": data_dir / "CORE.DB",
        "dot-dot segment": data_dir / "elsewhere" / ".." / "core.db",
        "trailing dot on the directory": Path(str(data_dir) + ".") / "core.db",
    }


@pytest.mark.parametrize("kind", ["upper case", "dot-dot segment", "trailing dot on the directory"])
def test_other_spellings_of_the_path_reach_the_same_lock_and_the_same_store_key(
    held: WriterLock,
    clock: ManualClock,
    data_dir: Path,
    kind: str,
) -> None:
    spelled = spellings_of_the_directory(data_dir)[kind]
    with pytest.raises(WriterLockHeldError):
        WriterLock(spelled, clock).acquire()
    with Store(clock) as other, pytest.raises(WriterLockHeldError):
        other.open_writer(settings_for(spelled))
    assert held.held
    assert names_in(data_dir) == ["core.db", "core.db.writer-lock"]


def test_a_junction_to_the_data_directory_reaches_the_same_lock(
    held: WriterLock, clock: ManualClock, data_dir: Path
) -> None:
    junction = data_dir.parent / "junction"
    _winapi.CreateJunction(str(data_dir), str(junction))
    try:
        assert held.held
        with pytest.raises(WriterLockHeldError):
            WriterLock(junction / "core.db", clock).acquire()
        with Store(clock) as other, pytest.raises(WriterLockHeldError):
            other.open_writer(settings_for(junction / "core.db"))
    finally:
        junction.rmdir()


def test_the_directory_short_name_reaches_the_same_lock(clock: ManualClock, tmp_path: Path) -> None:
    long_directory = tmp_path / "a_long_directory_name_for_the_database"
    long_directory.mkdir()
    short = short_name_of(long_directory)
    if short is None:
        pytest.skip("8.3 short names are disabled on this volume")
    holder = WriterLock(long_directory / "core.db", clock)
    holder.acquire()
    try:
        with pytest.raises(WriterLockHeldError):
            WriterLock(short / "core.db", clock).acquire()
    finally:
        holder.release()


# -- the canonical path is what SQLite and the lock are given ------------------------------


def test_the_connection_and_the_lock_use_the_canonical_path_of_the_file(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    """A different letter case must not create ``CORE.DB-wal`` or ``CORE.DB.writer-lock``."""
    core_settings.path.write_bytes(b"")  # the file exists under its own spelling
    spelled = settings_for(data_dir / "CORE.DB")
    with Store(clock) as store:
        writer = store.open_writer(spelled)
        assert str(writer.settings.path) == str(core_settings.path)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")
        reader = store.open_reader(spelled)
        assert str(reader.settings.path) == str(core_settings.path)
        assert names_in(data_dir) == [
            "core.db",
            "core.db-shm",
            "core.db-wal",
            "core.db.writer-lock",
        ]


def test_a_second_spelling_in_the_same_store_is_the_same_writer(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        for spelled in (data_dir / "CORE.DB", data_dir / "x" / ".." / "core.db"):
            with pytest.raises(StoreError) as refused:
                store.open_writer(settings_for(spelled))
            assert refused.value.refusal is StoreRefusal.WRITER_ALREADY_OPEN


def test_writers_of_two_files_still_have_two_locks(
    clock: ManualClock, core_settings: DatabaseSettings, market_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        core = store.open_writer(core_settings)
        market = store.open_writer(market_settings)
        assert core.lock_still_held()
        assert market.lock_still_held()
        assert core.file_problems() == []
        assert market.file_problems() == []


def guarded_file(lock: WriterLock) -> DatabaseFile | None:
    """``lock.database`` read through a function (no stale type narrowing between calls)."""
    return lock.database


def test_the_lock_reports_the_canonical_sidecar_after_acquire(
    clock: ManualClock, data_dir: Path
) -> None:
    (data_dir / "core.db").write_bytes(b"")
    lock = WriterLock(data_dir / "CORE.DB", clock)
    assert guarded_file(lock) is None
    assert lock.database_problems() != []  # not held: the file is not guarded
    lock.acquire()
    try:
        database = guarded_file(lock)
        assert database is not None
        assert str(database.path) == str(data_dir / "core.db")
        assert str(lock.path) == str(data_dir / "core.db.writer-lock")
        assert lock.database_problems() == []
    finally:
        lock.release()


# -- resolve_database_file ---------------------------------------------------------------------


def test_resolve_creates_for_the_writer_and_never_for_a_reader(data_dir: Path) -> None:
    path = data_dir / "core.db"
    with pytest.raises(StoreError) as missing:
        resolve_database_file(path, create=False)
    assert missing.value.refusal is StoreRefusal.DATABASE_MISSING
    assert names_in(data_dir) == []
    created = resolve_database_file(path, create=True)
    assert path.read_bytes() == b""
    assert resolve_database_file(path, create=False) == created
    assert created.key == (created.volume_serial, created.file_index)


def test_resolve_refuses_a_directory_and_a_missing_parent(data_dir: Path) -> None:
    (data_dir / "core.db").mkdir()
    with pytest.raises(StoreError):
        resolve_database_file(data_dir / "core.db", create=True)
    with pytest.raises(StoreError) as no_parent:
        resolve_database_file(data_dir / "missing" / "core.db", create=True)
    assert no_parent.value.refusal is StoreRefusal.OPEN_FAILED


def test_resolve_refuses_a_database_that_is_a_reparse_point(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A symlink, junction or cloud placeholder is never a plain database file."""
    path = data_dir / "core.db"
    resolve_database_file(path, create=True)
    monkeypatch.setattr(database_file_module, "_is_reparse_point", lambda _path: True)
    with pytest.raises(StoreError) as refused:
        resolve_database_file(path, create=False)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "reparse point" in refused.value.message


def test_resolve_refuses_a_real_file_symlink_where_this_account_may_make_one(
    data_dir: Path,
) -> None:
    target = data_dir / "target.db"
    target.write_bytes(b"")
    link = data_dir / "core.db"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("this account may not create symbolic links (privilege not held)")
    with pytest.raises(StoreError) as refused:
        resolve_database_file(link, create=False)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID


def test_resolve_refuses_a_path_that_resolves_to_a_different_file(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = data_dir / "core.db"
    other = data_dir / "other.db"
    resolve_database_file(path, create=True)
    other.write_bytes(b"x")
    monkeypatch.setattr(os.path, "realpath", lambda _path: str(other))
    with pytest.raises(StoreError) as refused:
        resolve_database_file(path, create=False)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "different file" in refused.value.message


def test_problems_tell_a_replaced_file_a_second_name_and_a_vanished_file(data_dir: Path) -> None:
    path = data_dir / "core.db"
    database = resolve_database_file(path, create=True)
    assert database.problems() == []

    link = data_dir / "alias.db"
    os.link(path, link)
    assert any("hard link" in item for item in database.problems())
    link.unlink()
    assert database.problems() == []

    replacement = data_dir / "replacement.db"
    replacement.write_bytes(b"other file")
    replacement.replace(path)
    assert any("no longer the file" in item for item in database.problems())

    path.unlink()
    assert any("cannot be examined" in item for item in database.problems())


def test_a_file_replaced_after_resolving_is_caught_when_the_lock_is_taken(
    clock: ManualClock, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Race: between the resolution and the lock the file was swapped. Nothing stays held."""
    path = data_dir / "core.db"
    real_resolve = database_file_module.resolve_database_file
    swapped: list[DatabaseFile] = []

    def resolve_then_swap(target: Path, *, create: bool) -> DatabaseFile:
        found = real_resolve(target, create=create)
        replacement = data_dir / "replacement.db"
        replacement.write_bytes(b"other file")
        replacement.replace(target)
        swapped.append(found)
        return found

    monkeypatch.setattr("trader.store.writer_lock.resolve_database_file", resolve_then_swap)
    lock = WriterLock(path, clock)
    with pytest.raises(StoreError) as refused:
        lock.acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert not lock.held
    monkeypatch.undo()
    with WriterLock(path, clock) as again:  # the failed attempt did not leave the byte locked
        assert again.held
    assert swapped


def test_sqlite_sees_the_same_database_through_the_canonical_name(
    clock: ManualClock, data_dir: Path
) -> None:
    """End to end: rows written through one spelling are read through the other, one WAL."""
    (data_dir / "core.db").write_bytes(b"")
    with Store(clock) as store:
        writer = store.open_writer(settings_for(data_dir / "CORE.DB"))
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        writer.execute("INSERT INTO t (v) VALUES ('a')")
        reader = store.open_reader(settings_for(data_dir / "core.db"))
        assert reader.query("SELECT v FROM t") == [("a",)]
    raw = sqlite3.connect(data_dir / "core.db", autocommit=True)
    try:
        assert raw.execute("SELECT v FROM t").fetchall() == [("a",)]
    finally:
        raw.close()


# -- the remaining refusals of the resolver ---------------------------------------------------


def test_a_database_that_becomes_a_reparse_point_is_reported(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = resolve_database_file(data_dir / "core.db", create=True)
    monkeypatch.setattr(database_file_module, "_is_reparse_point", lambda _path: True)
    assert any("reparse point" in item for item in database.problems())


def test_something_that_is_not_a_regular_file_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = data_dir / "core.db"
    path.write_bytes(b"")
    monkeypatch.setattr(stat, "S_ISREG", lambda _mode: False)
    with pytest.raises(StoreError) as refused:
        resolve_database_file(path, create=False)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "not a regular file" in refused.value.message


def test_a_canonical_path_that_cannot_be_examined_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = data_dir / "core.db"
    path.write_bytes(b"")
    monkeypatch.setattr(os.path, "realpath", lambda _path: str(data_dir / "vanished.db"))
    with pytest.raises(StoreError) as refused:
        resolve_database_file(path, create=False)
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED


def test_a_canonical_path_that_is_too_long_for_the_sidecars_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The canonical path can be longer than the spelled one (8.3 names resolve to long names)."""
    path = data_dir / "core.db"
    path.write_bytes(b"")
    monkeypatch.setattr(database_file_module, "path_length_problem", lambda _path: "too long")
    with pytest.raises(StoreError) as refused:
        resolve_database_file(path, create=False)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "too long" in refused.value.message


def test_a_lock_file_that_cannot_be_opened_is_a_refusal_and_the_file_is_left_alone(
    clock: ManualClock, data_dir: Path
) -> None:
    (data_dir / "core.db.writer-lock").mkdir()  # a directory squats on the sidecar name
    with pytest.raises(StoreError) as refused:
        WriterLock(data_dir / "core.db", clock).acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED


def test_a_canonical_path_that_the_settings_refuse_is_a_refusal(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Defence in depth: the canonical path goes through the same validators as any path."""
    real = database_file_module.resolve_database_file(core_settings.path, create=True)
    bad = DatabaseFile(
        path=data_dir / "core.db.", volume_serial=real.volume_serial, file_index=real.file_index
    )

    def resolves_to_the_bad_path(_path: Path, *, create: bool) -> DatabaseFile:
        assert create
        return bad

    monkeypatch.setattr(store_module, "resolve_database_file", resolves_to_the_bad_path)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "not usable" in refused.value.message
