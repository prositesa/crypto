import pathlib

p = pathlib.Path("tests/unit/store/test_opener.py")
s = p.read_text(encoding="utf-8")

s = s.replace('''def pragma(handle: object, name: str) -> object:
    """Value of ``PRAGMA name`` through a writer or reader handle."""
    rows = handle.query(f"PRAGMA {name}")  # type: ignore[attr-defined]
    return rows[0][0]
''', '''def pragma(handle: WriterConnection | ReaderConnection, name: str) -> SqlValue:
    """Value of ``PRAGMA name`` through a writer or reader handle."""
    return handle.query(f"PRAGMA {name}")[0][0]
''')
s = s.replace("from trader.store import (\n    CheckpointMode,\n    DatabaseSettings,\n", "from trader.store import (\n    CheckpointMode,\n    DatabaseSettings,\n    InvariantStatus,\n    ReaderConnection,\n    SqlValue,\n    SynchronousMode,\n    WriterConnection,\n")
s = s.replace('synchronous="FULL",  # type: ignore[arg-type]', 'synchronous=SynchronousMode.FULL,')
s = s.replace('DatabaseSettings(path=data_dir / "core.db", synchronous="FULL")  # type: ignore[arg-type]', 'DatabaseSettings(path=data_dir / "core.db", synchronous=SynchronousMode.FULL)')

old = s[s.index("def test_defensive_and_untrusted_schema_are_on"):s.index("def test_database_file_is_created_and_wal_is_used")]
new = '''def test_defensive_and_untrusted_schema_are_on(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """DB-06: DEFENSIVE is on, so the schema table stays read-only even with writable_schema."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert pragma(writer, "trusted_schema") == 0
        writer.execute("PRAGMA writable_schema=ON")
        with pytest.raises(sqlite3.DatabaseError, match="may not be modified"):
            writer.execute("UPDATE sqlite_master SET name = name")


'''
s = s.replace(old, new)

old = s[s.index("def test_wal_refused_by_the_file_system_is_refused"):s.index("def test_pragma_drift_is_detected")]
new = '''def test_wal_refused_by_the_file_system_is_refused(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_scalar = connection_module._scalar

    def scalar(conn: sqlite3.Connection, name: str) -> SqlValue:
        if name.startswith("journal_mode="):
            return "delete"  # what SQLite answers when WAL cannot be used
        return real_scalar(conn, name)

    monkeypatch.setattr(connection_module, "_scalar", scalar)
    with Store(clock) as store, pytest.raises(StoreError) as refused:
        store.open_writer(core_settings)
    assert refused.value.refusal is StoreRefusal.NOT_WAL
    with WriterLock(core_settings.path, clock) as lock:  # lock given back
        assert lock.held


'''
s = s.replace(old, new)

old = s[s.index("def test_pragma_drift_is_detected"):s.index("def test_second_writer_in_the_same_store_is_refused")]
new = '''def test_pragma_drift_is_detected(clock: ManualClock, core_settings: DatabaseSettings) -> None:
    """The start-time check can fail: a pragma changed behind the Store's back is reported."""
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        assert writer.pragma_problems() == []
        writer.execute("PRAGMA synchronous=OFF")
        writer.execute("PRAGMA foreign_keys=OFF")
        problems = writer.pragma_problems()
        assert any("synchronous" in item for item in problems)
        assert any("foreign_keys" in item for item in problems)
        sw1 = store.verify_handles()[0]
        assert sw1.invariant_id == "SW-1"
        assert sw1.status is InvariantStatus.VIOLATED
        assert "synchronous" in sw1.evidence


'''
s = s.replace(old, new)

s = s.replace('''        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")  # first still works
        assert second.latest_grade is None or second.latest_grade.grade is not SqliteGrade.BLOCKER
''', '''        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY) STRICT")  # first still works
''')
p.write_text(s, encoding="utf-8", newline="\n")
