"""E19 real-child slice: CP1/2a/2b/3/C, FULL restart and authoritative query.

No SimulatedCrash, in-process restart or child-local exchange is used. The parent
FakeBinance and its SAME append-only request-log file outlive both child PIDs.
Each restart opens the SAME core.db inode and acquires its real writer lock.

This does not close E19: CP4/4s, repair interruption, full Recon/Guard protect-first,
power loss/page cache, clock jumps and RC/EX campaign/exit-key goldens remain OPEN.
The original twenty-cycle helper keeps its separate case directories. The H2
shared helper retains one financial DB and requires genuine settlement; the
native absence/quarantine publisher is still missing, so it cannot claim200.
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


def run_real_case(
    directory: Path,
    venue: ParentVenue,
    point: CrashPoint,
    serial: int,
    *,
    shared: bool = False,
) -> dict[str, object] | None:
    directory.mkdir(exist_ok=shared)
    log_stat = venue.log_path.stat()
    prefix = venue.log_path.read_bytes()
    rows_before = venue.snapshot()
    replies_before = venue.reply_count
    venue.arm(hold_reply=point is CrashPoint.CP2B)
    first = _start(directory, venue, "shared:" + point.value if shared else point.value, serial)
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

    later = _start(directory, venue, "shared:recover" if shared else "recover", serial)
    try:
        resumed = _document(later.read_line())
        queried, history = (
            _document(later.read_line()),
            _document(later.read_line()) if shared else None,
        )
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
        return history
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


def _shared_rows(history: dict[str, object]) -> dict[str, dict[str, object]]:
    rows = cast("list[dict[str, object]]", history["rows"])
    indexed = {str(row["intent_id"]): row for row in rows}
    assert len(indexed) == len(rows)
    return indexed


def _assert_shared_history(
    previous: dict[str, object] | None, current: dict[str, object], *, cycles: int
) -> None:
    rows = _shared_rows(current)
    assert len(rows) == cycles
    assert len({row["client_id"] for row in rows.values()}) == cycles
    if previous is not None:
        for intent_id, original in _shared_rows(previous).items():
            assert rows[intent_id] == original
        for name in ("audit", "financial"):
            prefix = cast("list[object]", previous[name])
            actual = cast("list[object]", current[name])
            assert actual[: len(prefix)] == prefix
            assert len(actual) > len(prefix)
    audit = cast("list[object]", current["audit"])
    assert len(audit) == current["verified_audit_sequence"]
    for row in rows.values():
        assert row["purpose"] == "PRIMARY"
        assert row["attempt"] == row["slice"] == 0
        assert row["cumulative_quantity"] == "0"
        # These are the original financial acceptance facts, not a manufactured
        # settlement. A negative GET cannot satisfy them. The absent native
        # O17/quarantine publisher currently leaves CP2a legitimately RED here.
        assert Fraction(str(row["retained"])) == 0, "native financial settlement remains open"
        assert row["phase"] == "RELEASED"
        assert row["order_state"] in {"REJECTED", "ABSENT", "CANCELED", "EXPIRED"}
        assert row["dispatch_state"] in {"NOT_SENT", "OUTCOME"}


def run_shared_campaign(directory: Path, cycles: int) -> None:
    """Original H2 schedule on ONE FULL database; no reset or reservation leak.

    This intentionally cannot report success while the production absence /
    quarantine settlement path is absent. All original pair oracles still run.
    CP4/4s/repair/clock/power obligations remain separate and OPEN.
    """
    assert cycles >= len(POINTS)
    rng = random.Random(SEED)  # noqa: S311 -- Same original deterministic crash schedule.
    schedule = list(POINTS) + [rng.choice(POINTS) for _ in range(cycles - len(POINTS))]
    core = directory / "core"
    database: tuple[int, int] | None = None
    history: dict[str, object] | None = None
    with ParentVenue(directory / "venue") as venue:
        venue_log = venue.log_path.stat()
        for serial, point in enumerate(schedule):
            completed = run_real_case(core, venue, point, serial, shared=True)
            assert completed is not None
            current = cast("dict[str, object]", completed["shared_history"])
            _assert_shared_history(history, current, cycles=serial + 1)
            stat = (core / "core.db").stat()
            actual = (stat.st_dev, stat.st_ino)
            if database is None:
                database = actual
            assert actual == database
            assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (
                venue_log.st_dev,
                venue_log.st_ino,
            )
            history = current
        assert history is not None
        assert len(_shared_rows(history)) == cycles
        posts = [row.client_id for row in venue.snapshot() if row.method == "POST"]
        assert len(posts) == len(set(posts))
        assert len(posts) == sum(point in REACHED_VENUE for point in schedule)
        assert len(venue.venue.orders) == len(posts)
