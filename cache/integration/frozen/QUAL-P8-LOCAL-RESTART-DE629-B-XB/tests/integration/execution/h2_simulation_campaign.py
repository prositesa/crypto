"""Original H2 six-point SIMULATION schedule, with actual owned child SIGKILLs.

One surviving SimExchange and append-only request log; one FULL core.db inode
through all 200 deaths. Controlled E11 risk/plans do not claim nativeRisk/OMS
financial acceptance. Kernel reboots/power loss/SafeBox remain separate duties.
"""

import hashlib
import json
import random
import signal
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import cast

from tests.hardening.h2.test_kill_loop import (
    CYCLES,
    MINUTE_NS,
    NS,
    POINTS,
    REACHED_VENUE,
    SEED,
    SERIAL_BASE,
    STATE_AT_DEATH,
)
from tests.integration.execution.h2_simulation_venue import WAIT_S, ParentSimulation
from tests.unit.execution.e11_support import CrashPoint, observe, sim_entry
from tests.unit.store.support import Child
from trader.store import HolderInfo, lock_path_for
from trader_domain.risk_codes import RiskCode

CHILD = Path(__file__).with_name("h2_simulation_child.py")


def _document(line: str) -> dict[str, object]:
    value = json.loads(line)
    assert isinstance(value, dict)
    assert all(type(key) is str for key in value)
    return cast("dict[str, object]", value)


def _rows(document: dict[str, object]) -> dict[str, dict[str, object]]:
    rows = cast("list[dict[str, object]]", document["rows"])
    indexed = {str(row["intent_id"]): row for row in rows}
    assert len(indexed) == len(rows)
    assert document["full_wal_integrity"] is True
    assert document["pid"] == document["session"]
    return indexed


def _start(directory: Path, venue: ParentSimulation, mode: str, serial: int, boot: str) -> Child:
    return Child(
        subprocess.Popen(
            [
                sys.executable,
                "-I",
                str(CHILD),
                str(directory),
                str(venue.port),
                mode,
                str(serial),
                str(venue.clock.now_utc_ns()),
                str(venue.clock.monotonic_ns()),
                boot,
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


def _same_records(
    before: dict[str, dict[str, object]], after: dict[str, dict[str, object]]
) -> None:
    assert set(before) == set(after)
    for key, row in before.items():
        assert {name: value for name, value in row.items() if name != "state"} == {
            name: value for name, value in after[key].items() if name != "state"
        }


def _recover(
    directory: Path,
    venue: ParentSimulation,
    serial: int,
    boot: str,
    before: dict[str, object],
    ever_sent: set[str],
    *,
    all_old: bool,
) -> dict[str, object]:
    previous = _rows(before)
    created = {key for key, row in previous.items() if row["state"] == "CREATED"}
    sent = {key for key, row in previous.items() if row["state"] == "SENT"}
    log = venue.log_path.read_bytes()
    later = _start(directory, venue, "recover-all" if all_old else "recover", serial, boot)
    try:
        result = _document(later.read_line())
        later.read_ready()
        reopened = cast("dict[str, object]", result["before"])
        assert _rows(reopened) == previous
        assert reopened["pid"] != before["pid"]
        assert reopened["actual_kernel_boot"] == before["actual_kernel_boot"]
        after = cast("dict[str, object]", result["after"])
        found = cast("list[list[str]]", result["resume"])
        again = cast("list[list[str]]", result["resume_again"])
        expected = {(key, "NOT_SENT") for key in created} | {
            (key, "UNKNOWN_OUTCOME") for key in sent
        }
        assert {tuple(row) for row in found} == expected
        assert len(found) == len(expected)
        assert {tuple(row) for row in again} == {(key, "UNKNOWN_OUTCOME") for key in sent}
        assert len(again) == len(sent)
        current = _rows(after)
        _same_records(previous, current)
        assert not any(row["state"] == "CREATED" for row in current.values())
        assert all(current[key]["state"] == "SENT" for key in ever_sent)
        assert all(
            row["state"] == ("NOT_SENT" if key in created else previous[key]["state"])
            for key, row in current.items()
        )
        duplicates = cast("list[list[str]]", result["duplicates"])
        serials = range(SERIAL_BASE, serial + 1) if all_old else (SERIAL_BASE, serial)
        assert {tuple(row) for row in duplicates} == {
            (sim_entry(number)[0].intent_id, "DUPLICATE", RiskCode.DUPLICATE_INTENT.value)
            for number in serials
        }
        assert venue.log_path.read_bytes() == log, "restart/repeated intent sent another request"
        later.release()
        assert later.process.returncode == 0
        return after
    finally:
        later.dispose()


def _kill(
    core: Path, venue: ParentSimulation, point: CrashPoint | None, serial: int, boot: str
) -> tuple[dict[str, object], int, tuple[int, int]]:
    database = core / "core.db"
    rows_before = len(venue.snapshot())
    venue.arm(hold_reply=point is CrashPoint.CP2B)
    first = _start(core, venue, "COMPLETE" if point is None else point.value, serial, boot)
    try:
        held = _document(first.read_line())
        first.read_ready()
        before = cast("dict[str, object]", held["snapshot"])
        assert before["pid"] == first.real_pid
        if point is CrashPoint.CP2B:
            assert held["boundary"] == "TX2_BEFORE_NETWORK"
            assert venue.arrived.wait(WAIT_S), "request never reached surviving model"
        else:
            assert held["boundary"] == ("COMPLETE" if point is None else point.value)
        current = _rows(before)
        intent_id = sim_entry(serial)[0].intent_id
        own = current[intent_id]
        assert own["state"] in STATE_AT_DEATH[point]
        assert own["tx2_boot_id"] == boot
        new_posts = venue.snapshot()[rows_before:]
        assert [row["client_id"] for row in new_posts] == (
            [own["client_id"]] if point in REACHED_VENUE else []
        )
        identity = database.stat()
        first.kill()
        assert first.process.returncode == -signal.SIGKILL
        assert (
            HolderInfo.model_validate_json(lock_path_for(database).read_text(encoding="utf-8")).pid
            == first.real_pid
        )
    finally:
        first.dispose()
        venue.release.set()
        if point is CrashPoint.CP2B and venue.arrived.is_set():
            assert venue.held_reply_retired.wait(WAIT_S)
    return before, first.real_pid, (identity.st_dev, identity.st_ino)


def _assert_log(venue: ParentSimulation, prefix: bytes) -> None:
    log = venue.log_path.read_bytes()
    assert log.startswith(prefix)
    persisted = [_document(line) for line in log.decode().splitlines()]
    assert persisted == list(venue.snapshot())
    posts = [row["client_id"] for row in persisted]
    assert all(count == 1 for count in Counter(posts).values())


def run_original_simulation_campaign(directory: Path, cycles: int = CYCLES) -> None:
    """Actual 200 child deaths; all original unknowns stay on the shared journal."""
    assert cycles == CYCLES
    directory.mkdir(parents=True, exist_ok=False)
    core = directory / "core"
    core.mkdir()
    database = core / "core.db"
    rng = random.Random(SEED)  # noqa: S311 -- Original reproducible outage schedule.
    ever_sent: set[str] = set()
    previous: dict[str, dict[str, object]] = {}
    db_identity: tuple[int, int] | None = None
    boot_number = 1
    killed: list[int] = []
    schedule: list[str] = []
    with ParentSimulation(directory / "venue") as venue:
        log_stat = venue.log_path.stat()
        for cycle in range(cycles):
            point = POINTS[cycle % len(POINTS)]
            serial = SERIAL_BASE + cycle
            boot = f"boot-sim-{boot_number}"
            prefix = venue.log_path.read_bytes()
            before, pid, identity = _kill(core, venue, point, serial, boot)
            killed.append(pid)
            if db_identity is None:
                db_identity = identity
            assert identity == db_identity
            current = _rows(before)
            intent_id = sim_entry(serial)[0].intent_id
            assert len(current) == cycle + 1
            assert set(current) == {*previous, intent_id}
            assert all(current[key] == value for key, value in previous.items())
            own = current[intent_id]
            if own["state"] == "SENT":
                ever_sent.add(intent_id)
            # Exact original deterministic minute-scale outage and simulated boot schedule.
            venue.clock.advance_ns(rng.randint(1, 15) * MINUTE_NS + rng.randint(0, NS))
            observe(venue.venue, liquid=False, sequence=cycle + 2)
            if (cycle // len(POINTS)) % 2 == 1:
                boot_number += 1
            after = _recover(
                core,
                venue,
                serial,
                f"boot-sim-{boot_number}",
                before,
                ever_sent,
                all_old=cycle == cycles - 1,
            )
            previous = _rows(after)
            stat = database.stat()
            assert (stat.st_dev, stat.st_ino) == db_identity
            stat = venue.log_path.stat()
            assert (stat.st_dev, stat.st_ino) == (log_stat.st_dev, log_stat.st_ino)
            _assert_log(venue, prefix)
            schedule.append("COMPLETE" if point is None else point.value)
        assert len(killed) == CYCLES
        assert len(previous) == CYCLES
        assert set(schedule) == {"COMPLETE", *(point.value for point in CrashPoint)}
        assert len(venue.snapshot()) == sum(
            POINTS[cycle % len(POINTS)] in REACHED_VENUE for cycle in range(CYCLES)
        )
        assert boot_number > 1
        sys.stdout.write(
            "H2-ORIGINAL-SIMULATION-REAL-CHILD "
            + json.dumps(
                {
                    "actual_sigkills": len(killed),
                    "records": len(previous),
                    "shared_database_inode": db_identity,
                    "shared_log_inode": (log_stat.st_dev, log_stat.st_ino),
                    "request_log_sha256": hashlib.sha256(venue.log_path.read_bytes()).hexdigest(),
                    "unreconciled_sent_retained": len(ever_sent),
                    "scope": "SIMULATION_ENGINE_FULL_JOURNAL_NOT_NATIVE_RISK_OR_POWER_LOSS",
                },
                sort_keys=True,
            )
            + "\n"
        )
