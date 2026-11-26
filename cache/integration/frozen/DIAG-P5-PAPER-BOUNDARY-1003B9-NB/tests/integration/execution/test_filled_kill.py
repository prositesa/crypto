"""Actual RC fill-before-protection kill witness; stop CP4/4s/repair remain OPEN."""

import hashlib
import json
import signal
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import cast

from tests.integration.execution.parent_fills import FilledParentVenue
from tests.integration.execution.test_crash_kill import _document
from tests.unit.store.support import Child
from trader.store import HolderInfo, lock_path_for

CHILD = Path(__file__).with_name("filled_core.py")


def _start(directory: Path, venue: FilledParentVenue, mode: str) -> Child:
    return Child(
        subprocess.Popen(
            [
                sys.executable,
                "-I",
                str(CHILD),
                str(directory),
                str(venue.port),
                str(venue.ca_file),
                mode,
                "4100",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            close_fds=True,
            start_new_session=True,
        )
    )


def _assert_filled(facts: dict[str, object]) -> None:
    assert facts["order_state"] == "FILLED"
    assert facts["dispatch_state"] == "OUTCOME"
    assert Fraction(str(facts["cumulative"])) == Fraction(str(facts["quantity"])) > 0
    assert Fraction(str(facts["retained"])) == Fraction(str(facts["quantity"]))
    assert facts["reservation_phase"] == "TERMINAL_PENDING_RECONCILIATION"
    rows = cast("list[list[object]]", facts["fill_rows"])
    assert len(rows) == 1
    assert rows[0][2] == facts["client_id"]
    assert Fraction(str(rows[0][3])) == Fraction(str(facts["quantity"]))
    assert facts["pragmas"] == [[[2]], [["wal"]], [["ok"]]]


def _assert_restored(old: dict[str, object], new: dict[str, object]) -> None:
    assert old["pid"] != new["pid"]
    assert new["pid"] == new["session"]
    _assert_filled(new)
    for field in (
        "boot",
        "client_id",
        "quantity",
        "cumulative",
        "tables",
        "financial_sha256",
        "retained",
        "reservation_phase",
        "fill_rows",
    ):
        assert new[field] == old[field]
    previous = cast("list[list[object]]", old["audit_prefix"])
    current = cast("list[list[object]]", new["audit_prefix"])
    assert current[: len(previous)] == previous
    tail = current[len(previous) :]
    assert len(tail) == 1
    assert tail[0][2] == old["audit_hash"]
    assert tail[0][3] == "SQLITE_STARTUP_GRADE"
    assert new["audit_sequence"] == tail[0][0]
    assert new["audit_hash"] == tail[0][1]


def test_actual_parent_fill_committed_full_survives_real_sigkill_before_protection(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "core"
    directory.mkdir()
    with FilledParentVenue(tmp_path / "venue") as venue:
        request_identity = venue.log_path.stat()
        first = _start(directory, venue, "fill")
        try:
            ready = _document(first.read_line())
            assert ready["boundary"] == "ENTRY_ACKED"
            before = cast("dict[str, object]", ready["facts"])
            wire = venue.fill_entry(str(before["client_id"]))
            assert first.process.stdin is not None
            first.process.stdin.write(wire)
            first.process.stdin.flush()
            committed = _document(first.read_line())
            assert committed["boundary"] == "RC_CP4_FILL_COMMITTED_BEFORE_PROTECTION"
            assert committed["wire_sha256"] == hashlib.sha256(wire.encode("utf-8")).hexdigest()
            filled = cast("dict[str, object]", committed["facts"])
            _assert_filled(filled)
            assert first.read_line() == "REACHED RC-CP-4"
            assert first.read_ready() == first.process.pid == filled["pid"] == filled["session"]
            database = directory / "core.db"
            database_identity = database.stat()
            first.kill()
            assert first.process.returncode == -signal.SIGKILL
            assert (
                HolderInfo.model_validate_json(
                    lock_path_for(database).read_text(encoding="utf-8")
                ).pid
                == first.real_pid
            )
        finally:
            first.dispose()
        later = _start(directory, venue, "recover")
        try:
            recovered = _document(later.read_line())
            later.release()
            assert later.process.returncode == 0
            assert recovered["boundary"] == "REOPENED_FILLED_STORE_QUERY_CONFIRMED"
            facts = cast("dict[str, object]", recovered["facts"])
            assert facts["pid"] == later.process.pid
            _assert_restored(filled, facts)
            assert (database.stat().st_dev, database.stat().st_ino) == (
                database_identity.st_dev,
                database_identity.st_ino,
            )
            assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (
                request_identity.st_dev,
                request_identity.st_ino,
            )
            assert [row.method for row in venue.snapshot()] == ["POST", "GET", "GET"]
            assert len(venue.venue.orders) == len(venue.venue.fills) == 1
            retained = venue.log_path.with_name("parent-fill-events.jsonl").read_text(
                encoding="utf-8"
            )
            assert retained == wire
            assert json.loads(retained)["o"]["c"] == filled["client_id"]
        finally:
            later.dispose()
