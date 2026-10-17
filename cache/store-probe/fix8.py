import pathlib

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO/tests/unit/store")


def edit(name, pairs):
    p = ROOT / name
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in s, (name, old[:60])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "test_opener.py",
    [
        (
            '"""The Store opener: documented pragmas, refusals and cleanup (AR-D-07, GLOSSARY.md 1.10, DB-01..10)."""',
            '"""The Store opener: documented pragmas, refusals and cleanup (AR-D-07, GL 1.10, DB-01..10)."""',
        ),
        (
            '''    "CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER NOT NULL REFERENCES parent(id)) STRICT",''',
            '''    "CREATE TABLE child (id INTEGER PRIMARY KEY, "
    "parent_id INTEGER NOT NULL REFERENCES parent(id)) STRICT",''',
        ),
        (
            '''        message = "abort"
        with pytest.raises(RuntimeError, match=message), writer.transaction():
            writer.execute("INSERT INTO t (v) VALUES ('lost')")
            raise RuntimeError(message)
        assert writer.query("SELECT v FROM t ORDER BY id") == [("kept",)]''',
            '''        with pytest.raises(RuntimeError, match="abort"):
            insert_then_abort(writer)
        assert writer.query("SELECT v FROM t ORDER BY id") == [("kept",)]''',
        ),
        (
            '''        with pytest.raises(sqlite3.IntegrityError), writer.transaction():
            writer.execute("INSERT INTO t (v) VALUES ('first')")
            writer.execute("INSERT INTO t (v) VALUES (NULL)")
        assert writer.query("SELECT count(*) FROM t") == [(0,)]''',
            '''        with pytest.raises(sqlite3.IntegrityError):
            insert_then_violate_a_constraint(writer)
        assert writer.query("SELECT count(*) FROM t") == [(0,)]''',
        ),
        (
            '''def pragma(handle: WriterConnection | ReaderConnection, name: str) -> SqlValue:''',
            '''def insert_then_abort(writer: WriterConnection) -> None:
    """A transaction that raises after its insert."""
    with writer.transaction():
        writer.execute("INSERT INTO t (v) VALUES ('lost')")
        message = "abort"
        raise RuntimeError(message)


def insert_then_violate_a_constraint(writer: WriterConnection) -> None:
    """A transaction whose second statement fails."""
    with writer.transaction():
        writer.execute("INSERT INTO t (v) VALUES ('first')")
        writer.execute("INSERT INTO t (v) VALUES (NULL)")


def pragma(handle: WriterConnection | ReaderConnection, name: str) -> SqlValue:''',
        ),
        (
            '''    monkeypatch.setattr("os.path.realpath", lambda value: str(value))''',
            '''    monkeypatch.setattr("os.path.realpath", str)''',
        ),
    ],
)

edit(
    "test_single_writer.py",
    [
        (
            '''* static:  ``test_only_the_store_opens_databases``, ``test_satellite_packages_import_no_database_module``
  (with planted violations to show the scan can fail);''',
            '''* static:  ``test_only_the_store_opens_databases`` and
  ``test_satellite_packages_import_no_database_module`` (with planted violations, so the scan
  is shown to be able to fail);''',
        ),
    ],
)

edit(
    "test_writer_lock.py",
    [
        (
            '''    message = "boom"
    with pytest.raises(RuntimeError, match=message), WriterLock(db_path, clock) as lock:
        assert lock.held
        raise RuntimeError(message)
    with WriterLock(db_path, clock) as again:''',
            '''    with pytest.raises(RuntimeError, match="boom"):
        fail_while_holding(WriterLock(db_path, clock))
    with WriterLock(db_path, clock) as again:''',
        ),
        (
            '''def test_context_manager_releases_on_error''',
            '''def fail_while_holding(lock: WriterLock) -> None:
    """Enter the lock's context and raise inside it."""
    with lock:
        assert lock.held
        message = "boom"
        raise RuntimeError(message)


def test_context_manager_releases_on_error''',
        ),
    ],
)

edit(
    "test_ar_vp01.py",
    [
        (
            '''        expected = 200
        for step in range(20):
            writer.execute("INSERT INTO t (v) VALUES (?)", (f"commit {step}",)).close()
            expected += 1
            assert reader.execute("SELECT count(*) FROM t").fetchone() == (expected,)''',
            '''        for step in range(20):
            writer.execute("INSERT INTO t (v) VALUES (?)", (f"commit {step}",)).close()
            assert reader.execute("SELECT count(*) FROM t").fetchone() == (200 + step + 1,)''',
        ),
    ],
)

edit(
    "test_grade.py",
    [
        (
            '''def oracle_is_fixed(major: int, minor: int, patch: int) -> bool:
    """AR-D-07, spelled out: fixed in 3.51.3+, 3.50.7+ (3.50 line), 3.44.6+ (3.44 line)."""
    if major > 3:
        return True
    if major < 3:
        return False
    if minor > 51:
        return True
    if minor == 51:
        return patch >= 3
    if minor == 50:
        return patch >= 7
    if minor == 44:
        return patch >= 6
    return False
''',
            '''def oracle_is_fixed(major: int, minor: int, patch: int) -> bool:
    """AR-D-07, spelled out: fixed in 3.51.3+, 3.50.7+ (3.50 line), 3.44.6+ (3.44 line)."""
    if major != 3:
        return major > 3
    if minor > 51:
        return True
    first_fixed_patch = {51: 3, 50: 7, 44: 6}.get(minor)
    return first_fixed_patch is not None and patch >= first_fixed_patch
''',
        ),
        (
            '''    assert parse_sqlite_version("\u0663.\u0665\u0660.\u0664") is None
    assert grade("\u0663.\u0665\u0660.\u0664").grade is SqliteGrade.BLOCKER''',
            '''    arabic_indic = "\\u0663.\\u0665\\u0660.\\u0664"  # noqa: RUF001
    assert parse_sqlite_version(arabic_indic) is None
    assert grade(arabic_indic).grade is SqliteGrade.BLOCKER''',
        ),
    ],
)

edit(
    "test_store_properties.py",
    [
        (
            '''    settings = DatabaseSettings(path=base_dir / f"prop-{next(names)}.db", synchronous=synchronous)
    model: list[str] = []
    with Store(ManualClock(STEP_1B_NS)) as store:
        writer = store.open_writer(settings)''',
            '''    db_settings = DatabaseSettings(
        path=base_dir / f"prop-{next(names)}.db", synchronous=synchronous
    )
    model: list[str] = []
    with Store(ManualClock(STEP_1B_NS)) as store:
        writer = store.open_writer(db_settings)''',
        ),
        (
            '''        reader = store.open_reader(settings)
        for values, commit in plan:
            try:
                with writer.transaction():
                    for value in values:
                        writer.execute("INSERT INTO kv (v) VALUES (?)", (value,))
                    if not commit:
                        raise _Rollback
            except _Rollback:
                pass
            else:
                model.extend(values)''',
            '''        reader = store.open_reader(db_settings)
        for values, commit in plan:
            if run_transaction(writer, values, commit=commit):
                model.extend(values)''',
        ),
        (
            '''class _Rollback(Exception):  # noqa: N818 - control flow marker for the test only
    """Raised inside a transaction block to make it roll back."""
''',
            '''class _Rollback(Exception):  # noqa: N818 - control flow marker for the test only
    """Raised inside a transaction block to make it roll back."""


def run_transaction(writer: WriterConnection, values: list[str], *, commit: bool) -> bool:
    """Insert ``values`` in one transaction that ends in COMMIT or ROLLBACK; True if committed."""
    try:
        with writer.transaction():
            for value in values:
                writer.execute("INSERT INTO kv (v) VALUES (?)", (value,))
            if not commit:
                raise _Rollback
    except _Rollback:
        return False
    return True
''',
        ),
        (
            '''    Store,
    SynchronousMode,
)''',
            '''    Store,
    SynchronousMode,
    WriterConnection,
)''',
        ),
        (
            '''    settings = DatabaseSettings(
        path=base_dir / f"round-{next(names)}.db", synchronous=SynchronousMode.NORMAL
    )
    with Store(ManualClock(STEP_1B_NS)) as store:
        writer = store.open_writer(settings)''',
            '''    db_settings = DatabaseSettings(
        path=base_dir / f"round-{next(names)}.db", synchronous=SynchronousMode.NORMAL
    )
    with Store(ManualClock(STEP_1B_NS)) as store:
        writer = store.open_writer(db_settings)''',
        ),
        (
            '''        reader = store.open_reader(settings)
        assert [row[0] for row in reader.query("SELECT v FROM kv ORDER BY id")] == values''',
            '''        reader = store.open_reader(db_settings)
        assert [row[0] for row in reader.query("SELECT v FROM kv ORDER BY id")] == values''',
        ),
    ],
)
print("ok")
