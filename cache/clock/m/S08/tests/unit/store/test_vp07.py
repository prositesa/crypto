"""VP-07: the SQLite release behind ``import sqlite3`` is measured, recorded and graded.

research/runtime.md VP-07: ``python -I -c "import sqlite3; print(sqlite3.sqlite_version)"`` and
the existence of ``Connection.setconfig`` and the authorizer API. ARCHITECTURE.md AR-RV-01 reads
the check as a recorded and graded measurement (AR-D-07), not as a pass only on a fixed release.
This module is the executable form; the recorded run is docs/evidence/step-1b/vp07-sqlite.md.
"""

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.store.support import windows_only
from trader.store import (
    InvariantStatus,
    SqliteGrade,
    Store,
    collect_runtime_facts,
    core_database_settings,
    is_fixed_release,
    measured_sqlite_version,
    parse_sqlite_version,
)
from trader.store.constants import MIN_STRICT_RELEASE
from trader_domain.clock import ManualClock

VP07_COMMAND = "import sqlite3; print(sqlite3.sqlite_version)"


def test_vp07_literal_command_prints_the_version_the_store_measures() -> None:
    """The literal VP-07 command, run in an isolated interpreter, agrees with the Store."""
    completed = subprocess.run(
        [sys.executable, "-I", "-c", VP07_COMMAND],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert completed.stdout.strip() == measured_sqlite_version() == sqlite3.sqlite_version


def test_vp07_version_is_readable_and_new_enough_for_strict_tables() -> None:
    parsed = parse_sqlite_version(measured_sqlite_version())
    assert parsed is not None
    assert parsed >= MIN_STRICT_RELEASE


def test_vp07_apis_the_store_needs_exist() -> None:
    """RV-14: Python 3.14 exposes DBCONFIG and the authorizer."""
    facts = collect_runtime_facts()
    assert facts.has_setconfig
    assert facts.has_getconfig
    assert facts.has_set_authorizer


def test_vp07_dbconfig_and_authorizer_actually_work() -> None:
    facts = collect_runtime_facts()
    assert facts.defensive_round_trip, "SQLITE_DBCONFIG_DEFENSIVE did not read back as set"
    assert facts.trusted_schema_round_trip, (
        "SQLITE_DBCONFIG_TRUSTED_SCHEMA did not read back as off"
    )
    assert facts.authorizer_denies, "an authorizer returning SQLITE_DENY did not stop a statement"
    assert facts.strict_tables_supported


def test_vp07_facts_describe_this_interpreter() -> None:
    facts = collect_runtime_facts()
    assert facts.version_text == sqlite3.sqlite_version
    assert facts.dbapi_threadsafety == sqlite3.threadsafety
    assert facts.source_id
    assert facts.compile_options


@windows_only
def test_vp07_the_recorded_grade_follows_the_measured_release(tmp_path: Path) -> None:
    """The grade the Store records at start is PASS on a fixed release and WARN otherwise."""
    parsed = parse_sqlite_version(measured_sqlite_version())
    assert parsed is not None
    clock = ManualClock(1)
    target = tmp_path / "data"
    target.mkdir()
    with Store(clock) as store:
        store.open_writer(core_database_settings(target))
        record = store.grade()
    expected = SqliteGrade.PASS if is_fixed_release(parsed) else SqliteGrade.WARN
    assert record.grade is expected
    assert record.version == sqlite3.sqlite_version
    assert record.ts_utc_ns == 1
    if expected is SqliteGrade.WARN:
        assert record.label == "WAL_RESET_EXPOSURE"
        assert {row.status for row in record.invariants} <= {
            InvariantStatus.VERIFIED,
            InvariantStatus.BUILD_VERIFIED,
        }


@pytest.mark.parametrize("fixed", ["3.51.3", "3.50.7", "3.44.6"])
def test_vp07_fixed_releases_named_in_the_documents_are_recognised(fixed: str) -> None:
    parsed = parse_sqlite_version(fixed)
    assert parsed is not None
    assert is_fixed_release(parsed)
