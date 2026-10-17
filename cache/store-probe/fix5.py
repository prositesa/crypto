import pathlib

lab = pathlib.Path("tests/unit/store/ar_vp01_lab.py")
s = lab.read_text(encoding="utf-8")
s = s.replace('''def attempt(handle: str, conn: sqlite3.Connection, database: Path, sql: str) -> Attempt:
    """Run ``sql`` on ``conn`` and describe what happened to the files."""
    before = file_state(database)
    try:
        rows = conn.execute(sql).fetchall()
        outcome = f"rows={[tuple(row) for row in rows]}"
    except sqlite3.Error as exc:
        outcome = f"{type(exc).__name__} {exc.sqlite_errorname} ({exc})"
    return Attempt(handle, sql, outcome, before, file_state(database))
''', '''def describe_outcome(conn: sqlite3.Connection, sql: str) -> str:
    """Run ``sql`` and describe the result rows or the SQLite error."""
    try:
        rows = conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        return f"{type(exc).__name__} {exc.sqlite_errorname} ({exc})"
    return f"rows={[tuple(row) for row in rows]}"


def attempt(handle: str, conn: sqlite3.Connection, database: Path, sql: str) -> Attempt:
    """Run ``sql`` on ``conn`` and describe what happened to the files."""
    before = file_state(database)
    outcome = describe_outcome(conn, sql)
    return Attempt(handle, sql, outcome, before, file_state(database))
''')
lab.write_text(s, encoding="utf-8", newline="\n")

t = pathlib.Path("tests/unit/store/test_ar_vp01.py")
u = t.read_text(encoding="utf-8")
a = u.index('@pytest.mark.parametrize("query_only", [True, False], ids=["ro+query_only", "ro"])')
b = u.index("def test_ar_vp01_query_only_alone_does_not_stop_a_checkpoint")
u = u[:a] + '''def test_ar_vp01_a_read_only_handle_cannot_checkpoint_or_change_the_main_file(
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
        # Either SQLite refused (any error) or it reported zero frames checkpointed.
        assert outcome.startswith("OperationalError") or outcome.endswith(", 0)]"), (job, outcome)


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


''' + u[b:]
u = u.replace("import sqlite3\nfrom pathlib import Path\n", "import sqlite3\nfrom concurrent.futures import ThreadPoolExecutor\nfrom pathlib import Path\n", 1)
u = u.replace("from tests.unit.store.ar_vp01_lab import (\n    attempt,\n", "from tests.unit.store.ar_vp01_lab import (\n    attempt,\n    describe_outcome,\n")
t.write_text(u, encoding="utf-8", newline="\n")
