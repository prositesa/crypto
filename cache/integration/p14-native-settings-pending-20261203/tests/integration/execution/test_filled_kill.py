"""Actual RC fill-before-protection kill witness; stop CP4/4s/repair remain OPEN."""

import hashlib
import json
import signal
import subprocess
import sys
import uuid
from fractions import Fraction
from pathlib import Path
from typing import cast

from tests.integration.execution.parent_fills import FilledParentVenue
from tests.integration.execution.parent_loopback import WAIT_S
from tests.integration.execution.test_crash_kill import _document
from tests.unit.store.support import Child
from trader.store import HolderInfo, lock_path_for
from trader_domain.clock import NS_PER_S, SystemClock

CHILD = Path(__file__).with_name("filled_core.py")


def _start(
    directory: Path, venue: FilledParentVenue, mode: str, *extra: str, native: bool = False
) -> Child:
    return Child(
        subprocess.Popen(
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("native_power_core.py") if native else CHILD),
                str(directory),
                str(venue.port),
                str(venue.ca_file),
                mode,
                "4100",
                *extra,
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


def _assert_power_request_log(venue: FilledParentVenue, client_id: object) -> None:
    rows = venue.snapshot()
    assert rows
    assert rows[0].method == "POST"
    assert rows[0].path == "/fapi/v1/order"
    assert [row.client_id for row in rows if row.method == "POST"] == [client_id]
    assert all(row.method == "GET" for row in rows[1:])
    assert any(
        row.method == "GET" and row.path == "/fapi/v1/order" and row.client_id == client_id
        for row in rows
    )


def test_cp_pwr_sent_only_new_boot_queries_same_parent_fill_and_commits_full(  # noqa: PLR0915 -- One physical child/venue/restart chronology, with all original acceptance invariants.
    tmp_path: Path,
) -> None:
    """PLAN2292: parent venue survives; only SENT is durable at the real kill.

    This is the existing H2 supplied-boot/clock power-loss model, not a claim
    to reboot Linux or discard its page cache. No parent stream is delivered.
    A genuine QUERY must produce the durable financial FILLED result. The
    controlled loopback GateWriter exercises finance only: no signing, Guard,
    LIVE authority, software phase admission or default readiness is claimed.
    """
    directory = tmp_path / "cp-pwr-core"
    directory.mkdir()
    physical = SystemClock()
    with FilledParentVenue(tmp_path / "cp-pwr-venue") as venue:
        venue.arm(hold_reply=True)
        request_identity = venue.log_path.stat()
        first = _start(directory, venue, "power-send", native=True)
        try:
            ready = _document(first.read_line())
            assert ready["boundary"] == "CP_PWR_SENT_BEFORE_SEND"
            sent = cast("dict[str, object]", ready["facts"])
            assert sent["dispatch_state"] == sent["order_state"] == "SENT"
            assert Fraction(str(sent["cumulative"])) == 0
            assert sent["fill_rows"] == []
            machine = cast("dict[str, object]", sent["native_machine"])
            assert machine["baseline_state"] == "CREATED"
            assert machine["current_state"] == "SENT"
            assert machine["boot_id"] == sent["boot"]
            assert first.read_ready() == first.process.pid == sent["pid"] == sent["session"]
            assert venue.snapshot() == ()
            database = directory / "core.db"
            database_identity = database.stat()
            assert first.process.stdin is not None
            # The child cannot send before this permission. An elapsed<=1s
            # here is a conservative upper bound from the actual later send.
            send_allowed_ns = physical.monotonic_ns()
            first.process.stdin.write("SEND\n")
            first.process.stdin.flush()
            assert venue.arrived.wait(WAIT_S), "the parent saw no actual POST"
            wire = venue.fill_entry(str(sent["client_id"]))
            assert venue.reply_count == 0
            first.kill()
            killed_ns = physical.monotonic_ns()
            assert first.process.returncode == -signal.SIGKILL
            assert 0 <= killed_ns - send_allowed_ns <= NS_PER_S, (
                "CP-PWR exceeded its original1s send-to-death upper bound",
                killed_ns - send_allowed_ns,
            )
            holder = HolderInfo.model_validate_json(
                lock_path_for(database).read_text(encoding="utf-8")
            )
            assert holder.pid == first.real_pid
        finally:
            first.dispose()
            venue.release.set()
        assert [row.method for row in venue.snapshot()] == ["POST"]
        assert len(venue.venue.orders) == len(venue.venue.fills) == 1
        # This is an explicit supplied reboot identity, not a fabricated claim
        # that the test host's real kernel boot id changed.
        new_boot = str(uuid.uuid5(uuid.NAMESPACE_OID, str(sent["boot"]) + ":CP-PWR"))
        assert new_boot != sent["boot"]
        later = _start(directory, venue, "power-recover", new_boot, native=True)
        try:
            observed = _document(later.read_line())
            assert observed["boundary"] == "CP_PWR_ACTUAL_QUERY_FILLED_BEFORE_PUBLICATION"
            restored = cast("dict[str, object]", observed["facts"])
            assert restored["pid"] == later.process.pid == restored["session"]
            assert restored["pid"] != sent["pid"]
            assert restored["execution_boot"] == new_boot
            assert restored["tx2_boot"] == sent["boot"]
            assert restored["dispatch_state"] == restored["order_state"] == "SENT"
            assert restored["fill_rows"] == []
            assert restored["financial_sha256"] == sent["financial_sha256"]
            assert restored["native_machine"] == sent["native_machine"]
            assert restored["fill_projection"] == []
            assert observed["query_source"] == "Q"
            assert observed["query_state"] == observed["machine_candidate"] == "FILLED"
            assert Fraction(str(observed["query_quantity"])) == Fraction(str(sent["quantity"]))
            assert observed["resume"] == observed["resume_again"] == ["UNKNOWN_OUTCOME"]
            assert observed["duplicate"] == "DUPLICATE"
            _assert_power_request_log(venue, sent["client_id"])
            assert len(venue.venue.orders) == len(venue.venue.fills) == 1
            assert (database.stat().st_dev, database.stat().st_ino) == (
                database_identity.st_dev,
                database_identity.st_ino,
            )
            assert (venue.log_path.stat().st_dev, venue.log_path.stat().st_ino) == (
                request_identity.st_dev,
                request_identity.st_ino,
            )
            assert (
                venue.log_path.with_name("parent-fill-events.jsonl").read_text(encoding="utf-8")
                == wire
            )
            consumed = _document(later.read_line())
            assert consumed["boundary"] == "CP_PWR_PRODUCTION_QUERY_CONSUMER_RESULT"
            assert consumed["consumer"] == "Recon.full/NativeLocalStateSource.adopt_native"
            assert consumed["settled_state"] == "FILLED", consumed
            committed = _document(later.read_line())
            assert committed["boundary"] == "CP_PWR_QUERY_FILL_COMMITTED_FULL", committed
            filled = cast("dict[str, object]", committed["facts"])
            _assert_filled(filled)
            saved = cast("dict[str, object]", filled["native_machine"])
            assert saved["baseline_state"] == "CREATED"
            assert saved["current_state"] == "FILLED"
            for field in ("baseline_hash", "baseline_financial_head", "request_hash"):
                assert saved[field] == machine[field]
            actual_fills = cast("list[list[object]]", filled["fill_projection"])
            assert len(actual_fills) == 1
            actual = actual_fills[0]
            retained_fill = venue.venue.fills[0]
            assert actual[:4] == [
                str(retained_fill["id"]),
                str(retained_fill["orderId"]),
                sent["client_id"],
                retained_fill["side"],
            ]
            for index, raw in ((4, "qty"), (5, "price"), (6, "commission"), (8, "realizedPnl")):
                if retained_fill[raw] is None:
                    assert actual[index] is None
                else:
                    assert Fraction(str(actual[index])) == Fraction(str(retained_fill[raw]))
            assert actual[7] == retained_fill["commissionAsset"]
            assert actual[9] == retained_fill["time"]
            assert any(
                row.method == "GET" and row.path == "/fapi/v1/userTrades"
                for row in venue.snapshot()
            )
            later.release()
            assert later.process.returncode == 0
        finally:
            later.dispose()
        verifier = _start(directory, venue, "power-verify", new_boot, native=True)
        try:
            reopened = _document(verifier.read_line())
            assert reopened["boundary"] == "CP_PWR_FILLED_FULL_COLD_REOPEN"
            durable = cast("dict[str, object]", reopened["facts"])
            _assert_filled(durable)
            for field in (
                "client_id",
                "tables",
                "financial_sha256",
                "fill_rows",
                "native_machine",
                "fill_projection",
            ):
                assert durable[field] == filled[field]
            verifier.release()
            assert verifier.process.returncode == 0
            _assert_power_request_log(venue, sent["client_id"])
            assert len(venue.venue.orders) == len(venue.venue.fills) == 1
        finally:
            verifier.dispose()
