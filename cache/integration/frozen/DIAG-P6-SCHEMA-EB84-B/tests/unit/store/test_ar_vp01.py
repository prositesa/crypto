"""AR-VP-01 (ARCHITECTURE.md AR-RV-07; README.md Phase 1 exit key ``ar_vp01_pass``).

Claim under test: a ``mode=ro`` plus ``query_only`` connection on a WAL database cannot checkpoint
or change the main file, and still reads while the writer commits. Measured on this PC's SQLite
(see ``test_ar_vp01_runs_on_the_graded_release``) and recorded in
docs/evidence/step-1b/ar-vp-experiments.md. The expectations are written from the AR-VP-01 text,
not read off the first run; where SQLite surprised us (the error a read-only checkpoint raises) the
test accepts the documented family of outcomes and pins only what matters for SW-2: the files do
not change.
"""

import re
import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.unit.store.ar_vp01_lab import (
    attempt,
    describe_outcome,
    file_state,
    make_wal_database,
    open_read_only,
    open_read_write_query_only,
)
from trader.store import (
    DatabaseSettings,
    ReadOnlyViolationError,
    Store,
    SynchronousMode,
)
from trader_domain.clock import ManualClock

CHECKPOINT_MODES = ["PASSIVE", "FULL", "RESTART", "TRUNCATE"]
_CHECKPOINT_ROW = re.compile(r"^rows=\[\((-?\d+), (-?\d+), (-?\d+)\)\]$")


def checkpointed_frames(outcome: str) -> int | None:
    """Third column of a ``wal_checkpoint`` result described by ``describe_outcome``."""
    match = _CHECKPOINT_ROW.fullmatch(outcome)
    return None if match is None else int(match.group(3))


@pytest.fixture
def lab(tmp_path: Path) -> Iterator[tuple[Path, sqlite3.Connection]]:
    """A WAL database with 200 rows still in the WAL and its writer connection."""
    directory = tmp_path / "lab"
    directory.mkdir()
    database, writer = make_wal_database(directory)
    yield database, writer
    writer.close()


def test_ar_vp01_a_read_only_handle_cannot_checkpoint_or_change_the_main_file(
    lab: "tuple[Path, sqlite3.Connection]",
) -> None:
    """Every checkpoint mode, on ``mode=ro`` with and without ``query_only``, 8 handles at once.

    A failed checkpoint takes about 1.4 s inside SQLite on Windows (its write-retry loop), so the
    handles run in parallel threads; the claim is about the files, which are compared as a whole.
    """
    database, _writer = lab
    before = file_state(database)
    assert before.wal_size, "setup: the rows must be in the WAL, not in the main file"
    jobs = [(mode, query_only) for query_only in (True, False) for mode in CHECKPOINT_MODES]

    def run(job: tuple[str, bool]) -> tuple[str, bool]:
        mode, query_only = job
        reader = open_read_only(database, query_only=query_only)  # opened in this thread
        try:
            outcome = describe_outcome(reader, f"PRAGMA wal_checkpoint({mode})")
            still_reads = reader.execute("SELECT count(*) FROM t").fetchone() == (200,)
        finally:
            reader.close()
        return outcome, still_reads

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        results = list(pool.map(run, jobs))

    assert file_state(database) == before  # main file and WAL: same bytes, same sizes
    for job, (outcome, still_reads) in zip(jobs, results, strict=True):
        assert still_reads, f"{job}: the handle stopped reading after {outcome}"
        # Either SQLite refused (an error), or it answered busy (-1) or checkpointed no frame (0).
        assert outcome.startswith("OperationalError") or checkpointed_frames(outcome) in {0, -1}, (
            job,
            outcome,
        )


def test_ar_vp01_the_failed_attempt_does_not_hinder_the_writer(
    lab: "tuple[Path, sqlite3.Connection]",
) -> None:
    database, writer = lab
    reader = open_read_only(database, query_only=True)
    try:
        attempt("ro", reader, database, "PRAGMA wal_checkpoint(TRUNCATE)")
        writer.execute("INSERT INTO t (v) VALUES ('after the attempt')").close()
        busy, _log, _checkpointed = writer.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
        assert busy == 0
        assert reader.execute("SELECT count(*) FROM t").fetchone() == (201,)
    finally:
        reader.close()


def test_ar_vp01_query_only_alone_does_not_stop_a_checkpoint(
    lab: "tuple[Path, sqlite3.Connection]",
) -> None:
    """Why SW-2 demands ``mode=ro``: a read-write handle with query_only can still checkpoint.

    If SQLite ever changes this, the test fails and SW-2's wording must be re-read.
    """
    database, _writer = lab
    rw_query_only = open_read_write_query_only(database)
    try:
        result = attempt(
            "rw+query_only", rw_query_only, database, "PRAGMA wal_checkpoint(TRUNCATE)"
        )
    finally:
        rw_query_only.close()
    assert result.main_changed or result.wal_changed, result


def test_ar_vp01_reads_continue_while_the_writer_commits(
    lab: "tuple[Path, sqlite3.Connection]",
) -> None:
    database, writer = lab
    reader = open_read_only(database, query_only=True)
    try:
        for step in range(20):
            writer.execute("INSERT INTO t (v) VALUES (?)", (f"commit {step}",)).close()
            assert reader.execute("SELECT count(*) FROM t").fetchone() == (200 + step + 1,)
    finally:
        reader.close()


def test_ar_vp01_an_open_read_snapshot_neither_blocks_the_writer_nor_moves(
    lab: "tuple[Path, sqlite3.Connection]",
) -> None:
    database, writer = lab
    reader = open_read_only(database, query_only=True)
    try:
        reader.execute("BEGIN").close()
        assert reader.execute("SELECT count(*) FROM t").fetchone() == (200,)
        for _ in range(5):
            writer.execute("INSERT INTO t (v) VALUES ('while a snapshot is open')").close()
        assert reader.execute("SELECT count(*) FROM t").fetchone() == (200,)  # snapshot
        # The writer cannot checkpoint past the snapshot: a restart-style checkpoint is not total.
        _busy, log, checkpointed = writer.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
        assert checkpointed <= log
        reader.execute("COMMIT").close()
        assert reader.execute("SELECT count(*) FROM t").fetchone() == (205,)
    finally:
        reader.close()


def test_ar_vp01_closing_the_last_read_only_handle_keeps_the_wal(tmp_path: Path) -> None:
    """After a crash the WAL holds the only copy of committed rows. A read-only handle that
    opens and closes must neither checkpoint it away nor delete it.
    """
    directory = tmp_path / "left-behind"
    directory.mkdir()
    database, writer = make_wal_database(directory)
    writer.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)  # noqa: FBT003
    writer.close()  # as if the writer had died: no checkpoint, WAL and shm may stay behind
    before = file_state(database)
    assert before.wal_size, "setup: the WAL must still hold the rows"
    reader = open_read_only(database, query_only=True)
    try:
        assert reader.execute("SELECT count(*) FROM t").fetchone() == (200,)
    finally:
        reader.close()
    assert file_state(database) == before


def test_ar_vp01_the_store_reader_refuses_before_the_engine_acts(
    clock: ManualClock, tmp_path: Path
) -> None:
    """Third layer: the authorizer turns the engine's ``disk I/O error`` into a clean refusal."""
    directory = tmp_path / "store"
    directory.mkdir()
    settings = DatabaseSettings(path=directory / "core.db", synchronous=SynchronousMode.FULL)
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        writer.executemany("INSERT INTO t (v) VALUES (?)", [("x",)] * 50)
        reader = store.open_reader(settings)
        before = file_state(settings.path)
        for mode in CHECKPOINT_MODES:
            with pytest.raises(ReadOnlyViolationError):
                reader.query(f"PRAGMA wal_checkpoint({mode})")
        assert file_state(settings.path) == before
        assert reader.query("SELECT count(*) FROM t") == [(50,)]


def test_ar_vp01_sw3_backup_sources(lab: "tuple[Path, sqlite3.Connection]", tmp_path: Path) -> None:
    """SW-3 measured: how a backup may read the source through a read-only handle.

    ``VACUUM INTO`` works from ``mode=ro`` but not from ``mode=ro`` plus ``query_only``; the
    online backup API works from both. A later backup implementation must use the backup API on
    the read-only handle, or ``VACUUM INTO`` on the writer or on a ``mode=ro`` handle without
    ``query_only``.
    """
    database, _writer = lab
    plain_ro = open_read_only(database, query_only=False)
    guarded_ro = open_read_only(database, query_only=True)
    try:
        into_ok = tmp_path / "vacuum-ok.db"
        plain_ro.execute(f"VACUUM INTO '{into_ok.as_posix()}'").close()
        copy = sqlite3.connect(into_ok)
        try:
            assert copy.execute("SELECT count(*) FROM t").fetchone() == (200,)
        finally:
            copy.close()

        into_refused = tmp_path / "vacuum-refused.db"
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            guarded_ro.execute(f"VACUUM INTO '{into_refused.as_posix()}'")

        for source, name in ((plain_ro, "plain"), (guarded_ro, "guarded")):
            target = sqlite3.connect(tmp_path / f"backup-{name}.db")
            try:
                source.backup(target)
                assert target.execute("SELECT count(*) FROM t").fetchone() == (200,)
            finally:
                target.close()
    finally:
        plain_ro.close()
        guarded_ro.close()


def test_ar_vp01_runs_on_the_graded_release() -> None:
    """The measurements above were taken on the release the Store grades at start."""
    from trader.store import measured_sqlite_version  # noqa: PLC0415

    assert measured_sqlite_version() == sqlite3.sqlite_version
