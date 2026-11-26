"""E19 real-child slice: CP1/2a/2b/3/C, FULL restart and authoritative query.

No SimulatedCrash, in-process restart or child-local exchange is used. The parent
FakeBinance and its SAME append-only request-log file outlive both child PIDs.
Each restart opens the SAME core.db inode and acquires its real writer lock.

This does not close E19: CP4/4s, repair interruption, full Recon/Guard protect-first,
power loss/page cache, clock jumps and RC/EX campaign/exit-key goldens remain OPEN.
The stress helper uses separate case directories: it does not claim one financial
journal carried 20/200 unresolved CP2a reservations through absence repair.
"""

import json
import random
import signal
import subprocess
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import cast

import pytest

from tests.integration.execution.parent_loopback import ParentVenue
from tests.unit.execution.e11_support import CrashPoint
from tests.unit.store.support import Child
from trader.store import HolderInfo, lock_path_for

CHILD = Path(__file__).with_name("child_core.py")
POINTS = tuple(CrashPoint)
REACHED_VENUE = frozenset({CrashPoint.CP2B, CrashPoint.CP3, CrashPoint.CPC})
SEED = 20_261_125


def _document(line: str) -> dict[str, object]:
    value = json.loads(line)
    assert isinstance(value, dict)
    assert all(type(key) is str for key in value)
    return cast("dict[str, object]", value)


def _start(directory: Path, venue: ParentVenue, mode: str, serial: int) -> Child:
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
                str(serial),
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


def _held(child: Child, venue: ParentVenue, point: CrashPoint) -> dict[str, object]:
    if point is CrashPoint.CP2B:
        from tests.integration.execution.parent_loopback import WAIT_S  # noqa: PLC0415

        assert venue.arrived.wait(WAIT_S), "no actual parent venue request arrived"
        assert child.process.stdin is not None
        child.process.stdin.write("VENUE_HELD\n")
        child.process.stdin.flush()
    facts = _document(child.read_line())
    assert child.read_line() == f"REACHED {point.value}"
    real_pid = child.read_ready()  # captures a pidfd before signalling
    assert real_pid == child.process.pid == facts["pid"] == facts["session"]
    return facts


def _same_dispatch(before: dict[str, object], after: dict[str, object]) -> None:
    for name in ("client_id", "record_sha256", "quantity", "boot"):
        assert after[name] == before[name]
    assert before["full_wal_integrity"] is after["full_wal_integrity"] is True


def _assert_recovery(
    before: dict[str, object],
    resumed: dict[str, object],
    queried: dict[str, object],
    point: CrashPoint,
) -> None:
    after = cast("dict[str, object]", resumed["after_resume"])
    after_query = cast("dict[str, object]", queried["after_query"])
    assert after["pid"] == after["session"]
    assert after["pid"] != before["pid"]
    _same_dispatch(before, after)
    _same_dispatch(before, after_query)
    assert resumed["duplicate"] == "DUPLICATE"
    if point is CrashPoint.CP1:
        assert resumed["resume"] == ["NOT_SENT"]
        assert resumed["resume_again"] == []
        assert after["state"] == after_query["state"] == "NOT_SENT"
        assert after["order_state"] == "REJECTED"
        assert Fraction(str(after["retained"])) == 0
        assert after["reservation_phase"] == "RELEASED"
    else:
        assert resumed["resume"] == resumed["resume_again"] == ["UNKNOWN_OUTCOME"]
        assert after["state"] == after_query["state"] == "SENT"
        assert Fraction(str(after["retained"])) == Fraction(str(before["retained"]))
        assert Fraction(str(after_query["retained"])) == Fraction(str(before["retained"]))
        assert after["reservation_phase"] == before["reservation_phase"]
    assert queried["query_found"] is (point in REACHED_VENUE)
    if point in REACHED_VENUE:
        assert queried["query_exchange_code"] is None
        assert after_query["order_state"] == "ACKED"
    else:
        assert queried["query_exchange_code"] == -2013
        if point is CrashPoint.CP2A:
            assert after_query["order_state"] == "SENT"
            assert after_query["reservation_phase"] == before["reservation_phase"]


def _assert_request_log(
    venue: ParentVenue,
    rows_before: int,
    prefix: bytes,
    expected_posts: int,
    client_id: object,
    point: CrashPoint,
) -> None:
    data = venue.log_path.read_bytes()
    assert data.startswith(prefix)
    actual = venue.snapshot()[rows_before:]
    expected_methods = ["POST"] * expected_posts + ["GET"]
    if point is CrashPoint.CPC:
        expected_methods.append("GET")
    assert [row.method for row in actual] == expected_methods
    assert all(row.path == "/fapi/v1/order" for row in actual)
    assert Counter(row.client_id for row in actual if row.method == "POST") == Counter(
        {str(client_id): expected_posts}
    )
    persisted = [_document(line) for line in data.decode("utf-8").splitlines()]
    assert len(persisted) == len(venue.snapshot())
    for index, (row, retained) in enumerate(zip(venue.snapshot(), persisted, strict=True), 1):
        assert retained == {
            "ordinal": index,
            "method": row.method,
            "path": row.path,
            "client_id": row.client_id,
            "executed": row.executed,
            "phase": row.phase,
            "params_sha256": row.params_sha256,
        }


def run_real_case(directory: Path, venue: ParentVenue, point: CrashPoint, serial: int) -> None:
    directory.mkdir()
    log_stat = venue.log_path.stat()
    prefix = venue.log_path.read_bytes()
    rows_before = venue.snapshot()
    replies_before = venue.reply_count
    venue.arm(hold_reply=point is CrashPoint.CP2B)
    first = _start(directory, venue, point.value, serial)
    try:
        before = _held(first, venue, point)
        db = directory / "core.db"
        db_stat = db.stat()
        lock_file = lock_path_for(db)
        assert (
            HolderInfo.model_validate_json(lock_file.read_text(encoding="utf-8")).pid
            == first.real_pid
        )
        before_requests = venue.snapshot()[len(rows_before) :]
        expected_posts = int(point in REACHED_VENUE)
        if point is CrashPoint.CPC:
            assert [row.method for row in before_requests] == ["POST", "GET"]
            assert before_requests[0].executed
            assert before_requests[0].client_id == before["client_id"]
        else:
            assert len(before_requests) == expected_posts
            assert all(row.method == "POST" and row.executed for row in before_requests)
            assert [row.client_id for row in before_requests] == [
                before["client_id"]
            ] * expected_posts
        assert before["state"] == ("CREATED" if point is CrashPoint.CP1 else "SENT")
        assert before["order_state"] == ("ACKED" if point is CrashPoint.CPC else before["state"])
        assert Fraction(str(before["retained"])) == Fraction(str(before["quantity"])) > 0
        if point is CrashPoint.CP2B:
            assert venue.reply_count == replies_before
            assert not venue.release.is_set()  # no response has been handed to TLS
        first.kill()
        assert first.process.returncode == -signal.SIGKILL
        assert (
            HolderInfo.model_validate_json(lock_file.read_text(encoding="utf-8")).pid
            == first.real_pid
        )
    finally:
        first.dispose()
        venue.release.set()

    later = _start(directory, venue, "recover", serial)
    try:
        resumed = _document(later.read_line())
        queried = _document(later.read_line())
        later.release()
        assert later.process.returncode == 0
        assert cast("dict[str, object]", resumed["after_resume"])["pid"] == later.process.pid
        _assert_recovery(before, resumed, queried, point)
        assert (db.stat().st_dev, db.stat().st_ino) == (db_stat.st_dev, db_stat.st_ino)
        assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (
            log_stat.st_dev,
            log_stat.st_ino,
        )
        _assert_request_log(
            venue, len(rows_before), prefix, expected_posts, before["client_id"], point
        )
    finally:
        later.dispose()


@pytest.mark.parametrize("point", POINTS, ids=[point.value for point in POINTS])
def test_real_sigkill_reopens_same_full_db_without_resending(
    tmp_path: Path, point: CrashPoint
) -> None:
    with ParentVenue(tmp_path / "venue") as venue:
        run_real_case(tmp_path / "core", venue, point, serial=0)


def run_real_campaign(directory: Path, cycles: int) -> None:
    """One live parent venue/log; separate SAME-file kill/restart pairs, not full H2."""
    assert cycles >= len(POINTS)
    rng = random.Random(SEED)  # noqa: S311 -- reproducible crash schedule, no security randomness
    schedule = list(POINTS) + [rng.choice(POINTS) for _ in range(cycles - len(POINTS))]
    with ParentVenue(directory / "venue") as venue:
        for serial, point in enumerate(schedule):
            run_real_case(directory / f"core-{serial}", venue, point, serial)
        posts = [row.client_id for row in venue.snapshot() if row.method == "POST"]
        assert len(posts) == len(set(posts))
        assert len(posts) == sum(point in REACHED_VENUE for point in schedule)
        assert len(venue.venue.orders) == len(posts)


@pytest.mark.soak
def test_twenty_real_sigkills_keep_parent_venue_and_request_log(tmp_path: Path) -> None:
    run_real_campaign(tmp_path, cycles=20)


def _history_rows(facts: dict[str, object]) -> dict[str, dict[str, object]]:
    history = cast("dict[str, object]", facts["history"])
    rows = cast("list[dict[str, object]]", history["rows"])
    indexed = {str(row["intent_id"]): row for row in rows}
    assert len(indexed) == len(rows)
    return indexed


def _history_prefix(previous: dict[str, object], current: dict[str, object]) -> None:
    for intent_id, original in _history_rows(previous).items():
        assert _history_rows(current)[intent_id] == original
    old = cast("dict[str, object]", previous["history"])
    new = cast("dict[str, object]", current["history"])
    assert new["ledger_sha256"] == old["ledger_sha256"]
    for name in ("audit", "financial"):
        prefix = cast("list[object]", old[name])
        assert cast("list[object]", new[name])[: len(prefix)] == prefix
    assert len(cast("list[object]", new["audit"])) == new["verified_audit_sequence"]


def _shared_sent_case(
    core: Path,
    venue: ParentVenue,
    point: CrashPoint,
    serial: int,
    previous: dict[str, object] | None,
) -> dict[str, object]:
    """One actual SENT kill/restart, all previous rows and money still retained."""
    assert point is not CrashPoint.CP1
    original_stat = (core / "core.db").stat()
    prefix, rows_before = venue.log_path.read_bytes(), len(venue.snapshot())
    replies = venue.reply_count
    venue.arm(hold_reply=point is CrashPoint.CP2B)
    first = _start(core, venue, "h2:" + point.value, serial)
    try:
        before = _held(first, venue, point)
        if previous is not None:
            _history_prefix(previous, before)
        assert len(_history_rows(before)) == serial + 1
        assert before["state"] == "SENT"
        assert before["order_state"] == ("ACKED" if point is CrashPoint.CPC else "SENT")
        assert (
            HolderInfo.model_validate_json(
                lock_path_for(core / "core.db").read_text(encoding="utf-8")
            ).pid
            == first.real_pid
        )
        if point is CrashPoint.CP2B:
            assert venue.reply_count == replies
            assert not venue.release.is_set()
        first.kill()
        assert first.process.returncode == -signal.SIGKILL
    finally:
        first.dispose()
        venue.release.set()
    later = _start(core, venue, "h2:recover", serial)
    try:
        resumed, queried = _document(later.read_line()), _document(later.read_line())
        later.release()
        assert later.process.returncode == 0
        after = cast("dict[str, object]", resumed["facts"])
        assert after["pid"] == after["session"] == later.process.pid
        assert after["pid"] != before["pid"]
        _same_dispatch(before, after)
        assert after["history"] == before["history"]
        assert cast("dict[str, object]", queried["facts"]) == after
        assert resumed["duplicate"] == "DUPLICATE"
        rows = _history_rows(after)
        assert len(rows) == serial + 1
        assert sum(row["state"] == "NOT_SENT" for row in rows.values()) == 1
        assert sum(row["state"] == "SENT" for row in rows.values()) == serial
        assert len(cast("list[object]", resumed["resumed_all_sent"])) == serial
        assert queried["query_found"] is (point in REACHED_VENUE)
        current_stat = (core / "core.db").stat()
        assert (current_stat.st_dev, current_stat.st_ino) == (
            original_stat.st_dev,
            original_stat.st_ino,
        )
        _assert_request_log(
            venue, rows_before, prefix, int(point in REACHED_VENUE), before["client_id"], point
        )
        return after
    finally:
        later.dispose()


def run_shared_campaign(directory: Path, cycles: int) -> None:
    """Original real200 journal loop, bounded execution-only stress after real O2.

    One genuine native Risk/OMS CP1 pair proves CREATED -> NOT_SENT and financial
    release. All later kills stress SENT/UNKNOWN without admission through a Risk
    rule that correctly forbids another entry on a reserved symbol. Explicit
    fixture approvals cover execution only; no native financial200 credit.
    Repeated native CP1, CP4/repair, clock/power/host-boot variants remain OPEN.
    """
    sent_points = tuple(point for point in POINTS if point is not CrashPoint.CP1)
    assert cycles > len(sent_points)
    rng = random.Random(SEED)  # noqa: S311 -- Original reproducible schedule seed.
    schedule = list(sent_points) + [
        rng.choice(sent_points) for _ in range(cycles - 1 - len(sent_points))
    ]
    core, previous = directory / "core", None
    with ParentVenue(directory / "venue") as venue:
        run_real_case(core, venue, CrashPoint.CP1, serial=0)
        database, log = (core / "core.db").stat(), venue.log_path.stat()
        for serial, point in enumerate(schedule, 1):
            previous = _shared_sent_case(core, venue, point, serial, previous)
            actual = (core / "core.db").stat()
            assert (actual.st_dev, actual.st_ino) == (database.st_dev, database.st_ino)
            assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (
                log.st_dev,
                log.st_ino,
            )
        assert previous is not None
        assert len(_history_rows(previous)) == cycles
        posts = [row.client_id for row in venue.snapshot() if row.method == "POST"]
        assert len(posts) == len(set(posts)) == sum(point in REACHED_VENUE for point in schedule)
        assert len(venue.venue.orders) == len(posts)
