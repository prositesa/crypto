"""One file, one name, one lock (ARCHITECTURE.md AR-D-07 SW-1; review findings F2 and SWSC-01).

The writer lock and the ``-wal`` and ``-shm`` names derive from the NAME of the database file, so a
second name for the same file would get its own lock and its own WAL: two read-write connections
on one database, the corruption precondition AR-D-07 exists to prevent. On Linux (Linux port task
L2) the second names are a hard link, a symbolic link (the file, a directory of the path or a
``/proc/self/fd`` alias), a ``..`` segment and a file bind mount; every one is refused. The
Windows spellings (trailing dot or space, streams, 8.3 short names, letter case, junctions) were
deleted with their code. The writer lock is ``fcntl.flock`` on the sidecar (task L3).
"""

import os
import stat
from pathlib import Path

import pytest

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
    lock_path_for,
    resolve_database_file,
)
from trader.store import database_file as database_file_module
from trader.store import store as store_module
from trader_domain.clock import ManualClock

AFFECTED_RELEASE = "3.50.4"  # affected by the WAL-reset bug, so the grade is WARN, not PASS


def settings_for(path: Path) -> DatabaseSettings:
    """``core.db`` style settings (``synchronous=FULL``) for ``path``."""
    return DatabaseSettings(path=path, synchronous=SynchronousMode.FULL)


def names_in(directory: Path) -> list[str]:
    """Sorted entry names of ``directory``."""
    return sorted(entry.name for entry in directory.iterdir())


def refusal(path: Path, *, create: bool) -> StoreError:
    """The ``StoreError`` that ``resolve_database_file`` raises for ``path``."""
    with pytest.raises(StoreError) as refused:
        resolve_database_file(path, create=create)
    return refused.value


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
    """Refused by the resolver, before the writer lock is asked for."""
    alias = data_dir / "alias.db"
    core_settings.path.write_bytes(b"")
    os.link(core_settings.path, alias)
    with Store(clock) as store:
        for path in (core_settings.path, alias):
            with pytest.raises(StoreError) as refused:
                store.open_writer(settings_for(path))
            assert refused.value.refusal is StoreRefusal.PATH_INVALID
            assert "hard link" in refused.value.message
        with pytest.raises(StoreError):
            store.open_reader(settings_for(alias))
    assert names_in(data_dir) == ["alias.db", "core.db"], "nothing was created beside the files"


def test_the_maintenance_tool_lock_refuses_a_hard_linked_database_and_a_name_that_is_not_plain(
    clock: ManualClock, data_dir: Path
) -> None:
    """SW-5: ``ctl restore`` takes ``WriterLock`` directly, without a Store or settings."""
    database = data_dir / "core.db"
    database.write_bytes(b"")
    os.link(database, data_dir / "alias.db")
    with pytest.raises(StoreError) as refused:
        WriterLock(data_dir / "alias.db", clock).acquire()
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert not lock_path_for(data_dir / "alias.db").exists()
    with pytest.raises(StoreError) as control:
        WriterLock(data_dir / "core\x01.db", clock).acquire()
    assert control.value.refusal is StoreRefusal.PATH_INVALID
    assert names_in(data_dir) == ["alias.db", "core.db"]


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


# -- names and spellings that are refused before anything is touched -----------------------------

NOT_PLAIN_NAMES = [
    "..",
    "core\x00.db",
    "core\x01.db",
    "core\x1b.db",
    "core\N{RIGHT-TO-LEFT OVERRIDE}.db",
    "a" * 244,
]


@pytest.mark.parametrize("name", NOT_PLAIN_NAMES)
def test_a_name_that_is_not_plain_is_refused_before_anything_is_touched(
    data_dir: Path, name: str
) -> None:
    """The maintenance tool route (no ``DatabaseSettings``): the resolver refuses by itself."""
    for create in (True, False):
        assert refusal(data_dir / name, create=create).refusal is StoreRefusal.PATH_INVALID
    assert names_in(data_dir) == []


def test_a_dot_dot_spelling_is_refused_not_resolved(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    (data_dir / "x").mkdir()
    core_settings.path.write_bytes(b"")
    spelled = data_dir / "x" / ".." / "core.db"
    refused = refusal(spelled, create=True)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert "'..'" in refused.message
    with Store(clock) as store, pytest.raises(ValueError, match=r"'\.\.'"):
        store.open_writer(settings_for(spelled))
    assert names_in(data_dir) == ["core.db", "x"]


def test_a_symbolic_link_to_the_database_file_is_refused(data_dir: Path) -> None:
    target = data_dir / "target.db"
    target.write_bytes(b"")
    link = data_dir / "core.db"
    link.symlink_to(target)
    for create in (True, False):
        refused = refusal(link, create=create)
        assert refused.refusal is StoreRefusal.PATH_INVALID
        assert "is a symbolic link" in refused.message


def test_a_dangling_symbolic_link_is_refused_and_its_target_is_not_created(data_dir: Path) -> None:
    link = data_dir / "core.db"
    link.symlink_to(data_dir / "elsewhere.db")
    assert "is a symbolic link" in refusal(link, create=True).message
    assert names_in(data_dir) == ["core.db"]


def test_a_symbolic_link_loop_is_refused(data_dir: Path) -> None:
    """``os.path.realpath`` gives a loop back unchanged; the ``lstat`` check is what refuses it."""
    loop = data_dir / "core.db"
    loop.symlink_to("core.db")
    assert os.path.realpath(loop) == str(loop)
    assert "is a symbolic link" in refusal(loop, create=True).message


def test_a_symbolic_link_in_the_directory_part_is_refused(data_dir: Path) -> None:
    """The Linux form of the junction case: a linked directory is a second path of the file."""
    linked = data_dir.parent / "linked"
    linked.symlink_to(data_dir, target_is_directory=True)
    (data_dir / "core.db").write_bytes(b"")
    for create in (True, False):
        refused = refusal(linked / "core.db", create=create)
        assert refused.refusal is StoreRefusal.PATH_INVALID
        assert "not its own resolved path" in refused.message
    refused = refusal(linked / "market.db", create=True)
    assert "not its own resolved path" in refused.message
    assert names_in(data_dir) == ["core.db"], "nothing is created through the link"


def test_a_proc_fd_alias_of_the_open_file_is_refused(data_dir: Path) -> None:
    """``/proc/self/fd/N`` names any file this process has open (no SQLite connection here)."""
    database = data_dir / "core.db"
    database.write_bytes(b"")
    fd = os.open(database, os.O_RDONLY | os.O_CLOEXEC)
    try:
        alias = Path(f"/proc/self/fd/{fd}")
        assert os.path.realpath(alias) == str(database)
        refused = refusal(alias, create=False)
        assert refused.refusal is StoreRefusal.PATH_INVALID
        assert "is a symbolic link" in refused.message
    finally:
        os.close(fd)


def test_a_relative_or_double_slash_spelling_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (data_dir / "core.db").write_bytes(b"")
    monkeypatch.chdir(data_dir)
    for spelled in (Path("core.db"), Path("/" + str(data_dir / "core.db"))):
        refused = refusal(spelled, create=False)
        assert refused.refusal is StoreRefusal.PATH_INVALID
        assert "not its own resolved path" in refused.message


# -- resolve_database_file -----------------------------------------------------------------------


def test_resolve_creates_for_the_writer_and_never_for_a_reader(data_dir: Path) -> None:
    path = data_dir / "core.db"
    missing = refusal(path, create=False)
    assert missing.refusal is StoreRefusal.DATABASE_MISSING
    assert names_in(data_dir) == []
    created = resolve_database_file(path, create=True)
    assert path.read_bytes() == b""
    assert resolve_database_file(path, create=False) == created
    status = path.stat()
    assert created.key == (created.device, created.inode) == (status.st_dev, status.st_ino)
    assert created.path == path


def test_a_created_database_gets_the_mode_sqlite_gives_its_own_files(data_dir: Path) -> None:
    """0644 less the umask (SQLITE_DEFAULT_FILE_PERMISSIONS): never an executable bit."""
    path = data_dir / "core.db"
    resolve_database_file(path, create=True)
    assert stat.S_IMODE(path.stat().st_mode) & ~0o644 == 0


def test_resolve_refuses_a_directory_a_fifo_and_a_missing_parent(data_dir: Path) -> None:
    (data_dir / "core.db").mkdir()
    assert "not a regular file" in refusal(data_dir / "core.db", create=True).message
    os.mkfifo(data_dir / "market.db")
    assert "not a regular file" in refusal(data_dir / "market.db", create=False).message
    no_parent = refusal(data_dir / "missing" / "core.db", create=True)
    assert no_parent.refusal is StoreRefusal.OPEN_FAILED
    assert refusal(data_dir / "missing" / "core.db", create=False).refusal is (
        StoreRefusal.DATABASE_MISSING
    )


def test_an_existing_database_is_examined_and_never_opened(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Closing any descriptor of a file drops every POSIX lock this process holds on it, SQLite's
    included: the resolver must not open a database that may already be in use."""
    path = data_dir / "core.db"
    resolve_database_file(path, create=True)

    def no_open(*_args: object, **_kwargs: object) -> int:
        message = "the resolver opened an existing database"
        raise AssertionError(message)

    monkeypatch.setattr(os, "open", no_open)
    for create in (True, False):
        assert resolve_database_file(path, create=create).path == path
    assert resolve_database_file(path, create=False).problems() == []


def test_a_link_that_appears_before_the_create_is_not_followed(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Race: the name was free when examined and is a symbolic link when created. ``O_EXCL`` and
    ``O_NOFOLLOW`` refuse to create through it; the link is then examined and refused."""
    path = data_dir / "core.db"
    target = data_dir / "elsewhere.db"
    real_check = database_file_module._require_own_resolved_path

    def checked_then_linked(candidate: Path) -> Path:
        resolved = real_check(candidate)
        candidate.symlink_to(target)
        return resolved

    monkeypatch.setattr(database_file_module, "_require_own_resolved_path", checked_then_linked)
    refused = refusal(path, create=True)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert "is a symbolic link" in refused.message
    assert not target.exists()


def test_a_file_replaced_while_it_is_examined_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Race: between the ``lstat`` and the final ``stat`` another file took the name."""
    path = data_dir / "core.db"
    resolve_database_file(path, create=True)
    replacement = data_dir / "replacement.db"
    replacement.write_bytes(b"other file")
    real_realpath = os.path.realpath

    def realpath_then_swap(candidate: str | os.PathLike[str], *, strict: bool = False) -> str:
        replacement.replace(path)
        return real_realpath(candidate, strict=strict)

    monkeypatch.setattr(os.path, "realpath", realpath_then_swap)
    refused = refusal(path, create=False)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert "replaced while being opened" in refused.message


def test_a_file_bind_mount_is_refused(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Seam: the file reports another ``st_dev`` than its directory (a bind mount needs
    privileges the tests do not have; test_volume.py refuses the real ones of the container)."""
    path = data_dir / "core.db"
    database = resolve_database_file(path, create=True)
    real_device = database_file_module._device_of_directory
    monkeypatch.setattr(
        database_file_module, "_device_of_directory", lambda directory: real_device(directory) + 1
    )
    refused = refusal(path, create=False)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert "file bind mount" in refused.message
    assert any("file bind mount" in item for item in database.problems())


def stat_with(status: os.stat_result, **changes: int) -> os.stat_result:
    """``status`` with some of its first ten fields replaced (a seam for another device)."""
    fields = list(status)
    for name, value in changes.items():
        fields[STAT_FIELDS.index(name)] = value
    return os.stat_result(fields)


STAT_FIELDS = [
    "st_mode", "st_ino", "st_dev", "st_nlink", "st_uid", "st_gid", "st_size", "st_atime",
    "st_mtime", "st_ctime",
]  # fmt: skip
OTHER_DEVICE = 7


def test_the_same_inode_number_on_another_device_is_another_file(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review finding MUT-2: the identity is ``(st_dev, st_ino)``. The first files of two fresh
    ext4 file systems get the same inode numbers, so a disk mounted over the data directory shows
    another file with the same ``st_ino``; only ``st_dev`` tells them apart. Seam: the file (and
    its directory, so that no bind mount is seen) report another device."""
    path = data_dir / "core.db"
    database = resolve_database_file(path, create=True)
    real_lstat = Path.lstat

    def other_device(self: Path) -> os.stat_result:
        status = real_lstat(self)
        if self == path:
            return stat_with(status, st_dev=status.st_dev + OTHER_DEVICE)
        return status

    real_device = database_file_module._device_of_directory
    monkeypatch.setattr(Path, "lstat", other_device)
    monkeypatch.setattr(
        database_file_module,
        "_device_of_directory",
        lambda directory: real_device(directory) + OTHER_DEVICE,
    )
    assert database.problems() == [
        "database file is no longer the file that was locked (replaced or moved)"
    ]


def test_a_file_swapped_for_the_same_inode_number_on_another_device_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MUT-2, the resolver's final ``stat``: between the ``lstat`` and it, the name came to lead
    to the same inode number on another device (another disk mounted in between)."""
    path = data_dir / "core.db"
    resolve_database_file(path, create=True)
    real_stat = Path.stat

    def other_device(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        status = real_stat(self, follow_symlinks=follow_symlinks)
        if self == path and follow_symlinks:
            return stat_with(status, st_dev=status.st_dev + OTHER_DEVICE)
        return status

    monkeypatch.setattr(Path, "stat", other_device)
    refused = refusal(path, create=False)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert "replaced while being opened" in refused.message


def test_a_path_that_cannot_be_examined_is_refused(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = data_dir / "core.db"
    path.write_bytes(b"")

    def unreadable(_directory: Path) -> int:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(database_file_module, "_device_of_directory", unreadable)
    assert refusal(path, create=False).refusal is StoreRefusal.OPEN_FAILED


# -- DatabaseFile.problems: the re-check while a writer runs -------------------------------------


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


def test_a_database_that_becomes_a_symbolic_link_is_reported(data_dir: Path) -> None:
    path = data_dir / "core.db"
    database = resolve_database_file(path, create=True)
    moved = data_dir / "moved.db"
    path.rename(moved)
    path.symlink_to(moved)
    found = database.problems()
    assert any("has become a symbolic link" in item for item in found)
    assert any("no longer the file" in item for item in found)


def test_a_directory_replaced_by_a_link_is_reported(data_dir: Path) -> None:
    """The same file under the same spelling, reached through a link: only the resolved-path
    check sees it."""
    path = data_dir / "core.db"
    database = resolve_database_file(path, create=True)
    moved = data_dir.parent / "moved"
    data_dir.rename(moved)
    data_dir.symlink_to(moved, target_is_directory=True)
    expected = (
        f"database path now resolves to {moved / 'core.db'} (a directory in it was replaced by a "
        "symbolic link or moved)"
    )
    assert database.problems() == [expected]


# -- the -wal and -shm files SQLite finds by name (review finding SA-2) ----------------------------

SQLITE_SUFFIXES = ["-wal", "-shm"]
CREATE_TABLE = "CREATE TABLE {} (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT"


def test_a_wal_shared_by_two_databases_through_a_hard_link_is_refused(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    data_dir: Path,
) -> None:
    """SA-2 as reproduced (P12): ``core.db-wal`` planted as a hard link of ``market.db-wal``.
    Both writers used to open, ``verify_handles`` said VERIFIED, and after the close ``market.db``
    held ``core.db``'s table. Refused under both names, before SQLite opens anything."""
    (data_dir / "market.db-wal").write_bytes(b"")
    os.link(data_dir / "market.db-wal", data_dir / "core.db-wal")
    with Store(clock) as store:
        for settings in (core_settings, market_settings):
            with pytest.raises(StoreError) as refused:
                store.open_writer(settings)
            assert refused.value.refusal is StoreRefusal.PATH_INVALID
            assert f"{settings.path.name}-wal has 2 names (a hard link)" in refused.value.message
        assert store.verify_handles()[0].evidence.startswith("0 read-write connection(s)")
    (data_dir / "core.db-wal").unlink()
    with Store(clock) as store:  # one name each again: both open, each keeps its own WAL
        for settings, table in ((core_settings, "core_t"), (market_settings, "market_t")):
            store.open_writer(settings).execute(CREATE_TABLE.format(table))
    with Store(clock) as store:
        for settings, table in ((core_settings, "core_t"), (market_settings, "market_t")):
            names = store.open_writer(settings).query("SELECT name FROM sqlite_schema")
            assert names == [(table,)]


@pytest.mark.parametrize("suffix", SQLITE_SUFFIXES)
def test_a_symbolic_link_on_a_sqlite_file_name_is_refused_at_open(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, suffix: str
) -> None:
    """P11: SQLite refused a linked ``-wal`` only at the first write, as a raw sqlite3 error after
    ``open_writer`` had succeeded. Now a StoreError at open, and the target is never created."""
    target = data_dir.parent / f"elsewhere{suffix}"
    (data_dir / f"core.db{suffix}").symlink_to(target)
    with Store(clock) as store:
        with pytest.raises(StoreError) as refused:
            store.open_writer(core_settings)
        assert refused.value.refusal is StoreRefusal.PATH_INVALID
        assert f"core.db{suffix} is a symbolic link" in refused.value.message
    assert not target.exists()


@pytest.mark.parametrize("suffix", SQLITE_SUFFIXES)
def test_a_sqlite_file_name_that_is_not_a_regular_file_is_refused(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, suffix: str
) -> None:
    (data_dir / f"core.db{suffix}").mkdir()
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert f"core.db{suffix} is not a regular file" in refused.value.message


@pytest.mark.parametrize("suffix", SQLITE_SUFFIXES)
def test_a_sqlite_file_on_another_device_is_refused_and_reported(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    """P4: a tmpfs file bind-mounted on ``core.db-wal`` kept 90 KB of committed WAL off the disk
    (mounting needs privileges the tests do not have: the file reports another device)."""
    path = data_dir / "core.db"
    database = resolve_database_file(path, create=True)
    sidecar = data_dir / f"core.db{suffix}"
    sidecar.write_bytes(b"")
    real_lstat = Path.lstat

    def other_device(self: Path) -> os.stat_result:
        status = real_lstat(self)
        if self == sidecar:
            return stat_with(status, st_dev=status.st_dev + OTHER_DEVICE)
        return status

    monkeypatch.setattr(Path, "lstat", other_device)
    expected = f"core.db{suffix} is on another device than the database file"
    assert any(expected in item for item in database.problems())
    refused = refusal(path, create=False)
    assert refused.refusal is StoreRefusal.PATH_INVALID
    assert expected in refused.message


def test_a_crash_wal_with_one_name_is_accepted(data_dir: Path) -> None:
    """A WAL left behind by a crash is legitimate: SQLite recovers it."""
    path = data_dir / "core.db"
    for suffix in SQLITE_SUFFIXES:
        (data_dir / f"core.db{suffix}").write_bytes(b"left by a crash")
    database = resolve_database_file(path, create=True)
    assert database.problems() == []


@pytest.mark.parametrize("suffix", SQLITE_SUFFIXES)
def test_a_hard_link_to_a_sqlite_file_made_while_the_writer_runs_violates_sw1(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path, suffix: str
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings).execute(CREATE_TABLE.format("t"))
        sidecar = data_dir / f"core.db{suffix}"
        assert sidecar.is_file()  # a WAL database keeps both while a connection is open
        stray = data_dir / "stray"
        os.link(sidecar, stray)
        sw1 = store.verify_handles()[0]
        assert sw1.status is InvariantStatus.VIOLATED
        assert f"core.db{suffix} has 2 names (a hard link)" in sw1.evidence
        stray.unlink()
        assert store.verify_handles()[0].status is InvariantStatus.VERIFIED


# -- the Store and the lock use the resolved file --------------------------------------------------


def test_a_second_name_of_the_same_file_in_the_same_store_is_the_same_writer(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A directory bind mount gives a whole directory a second path (it needs privileges, so the
    resolver answers for it here): the Store keys its writers by ``(st_dev, st_ino)``."""
    with Store(clock) as store:
        store.open_writer(core_settings)
        real = resolve_database_file(core_settings.path, create=False)
        bound_dir = data_dir.parent / "bound"
        bound_dir.mkdir()
        bound = DatabaseFile(path=bound_dir / "core.db", device=real.device, inode=real.inode)

        def resolves_to_the_bound_name(_path: Path, *, create: bool) -> DatabaseFile:
            assert create
            return bound

        monkeypatch.setattr(store_module, "resolve_database_file", resolves_to_the_bound_name)
        with pytest.raises(StoreError) as refused:
            store.open_writer(settings_for(bound_dir / "core.db"))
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


def test_the_lock_reports_the_resolved_sidecar_after_acquire(
    clock: ManualClock, data_dir: Path
) -> None:
    (data_dir / "core.db").write_bytes(b"")
    lock = WriterLock(data_dir / "core.db", clock)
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
    with WriterLock(path, clock) as again:  # the failed attempt did not leave the lock taken
        assert again.held
    assert swapped


def test_a_lock_file_that_cannot_be_opened_is_a_refusal_and_the_file_is_left_alone(
    clock: ManualClock, data_dir: Path
) -> None:
    (data_dir / "core.db.writer-lock").mkdir()  # a directory squats on the sidecar name
    with pytest.raises(StoreError) as refused:
        WriterLock(data_dir / "core.db", clock).acquire()
    assert refused.value.refusal is StoreRefusal.OPEN_FAILED


def test_a_resolved_path_that_the_settings_refuse_is_a_refusal(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Defence in depth: the resolved path goes through the same validators as any path. Refused
    before the writer lock is asked for."""
    real = database_file_module.resolve_database_file(core_settings.path, create=True)
    bad = DatabaseFile(path=data_dir / "core\x01.db", device=real.device, inode=real.inode)

    def resolves_to_the_bad_path(_path: Path, *, create: bool) -> DatabaseFile:
        assert create
        return bad

    monkeypatch.setattr(store_module, "resolve_database_file", resolves_to_the_bad_path)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.PATH_INVALID
    assert "not usable" in refused.value.message
