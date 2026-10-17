import pathlib

t = pathlib.Path("tests/unit/store/test_single_writer.py")
u = t.read_text(encoding="utf-8")
u = u.replace("from tests.unit.store.support import STEP_1B_NS, sha256_of, start_child, windows_only\n", "from tests.unit.store.support import (\n    STEP_1B_NS,\n    Child,\n    sha256_of,\n    start_child,\n    windows_only,\n)\n")
u = u.replace("\nfrom tests.unit.store.support import Child  # isort: skip\n", "")
u = u.replace("    SqliteGrade,\n    Store,\n", "    SqliteGrade,\n    SqliteGradeBlockerError,\n    Store,\n", 1)

old = u[u.index("@windows_only\ndef test_verify_handles_reports_a_lost_writer_lock"):u.index("# -- \"a read-write open from dash fails\"")]
new = '''@windows_only
def test_verify_handles_reports_a_lost_writer_lock(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(WriterLock, "verify_still_held", lambda _self: False)
            report = {row.invariant_id: row for row in store.verify_handles()}
        assert report["SW-1"].status is InvariantStatus.VIOLATED
        assert report["SW-5"].status is InvariantStatus.VIOLATED
        assert "no longer held" in report["SW-5"].evidence
        assert all(row.status is not InvariantStatus.VIOLATED for row in store.verify_handles())


@windows_only
def test_verify_handles_reports_a_reader_that_could_checkpoint(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        reader = store.open_reader(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(type(reader), "checkpoint_is_refused", lambda _self: False)
            sw2 = store.verify_handles()[1]
        assert sw2.status is InvariantStatus.VIOLATED
        assert "wal_checkpoint is not refused" in sw2.evidence


@windows_only
def test_an_affected_release_with_a_violated_invariant_is_refused_at_open(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The BLOCKER row of the AR-D-07 table, end to end: the offending handle is not kept."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.50.4")
    with Store(clock) as store:
        store.open_writer(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(WriterLock, "verify_still_held", lambda _self: False)
            with pytest.raises(SqliteGradeBlockerError) as refused:
                store.open_writer(market_settings)
        assert refused.value.record.grade is SqliteGrade.BLOCKER
        assert not lock_path_for(market_settings.path).read_bytes()  # lock released again
        assert store.open_writer(market_settings).lock_still_held()  # and obtainable afterwards


'''
u = u.replace(old, new)
t.write_text(u, encoding="utf-8", newline="\n")
