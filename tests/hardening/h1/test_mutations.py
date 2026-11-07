"""P5 H1 mutations: each duplicate/idempotency guard, removed in memory, is caught by H1.

Owner document: .cache/p5-design/PLAN.md H1 ("at least 8 new mutations") and H5 (one line per
mutation with its killing test). Written by an adversary who did not write the guards.

Every mutation rewrites the REAL product source of one function or method in memory
(support.mutant: exact anchors, MutantNotAppliedError when an anchor is missing or ambiguous,
compiled with the module's own globals) and puts it in place with monkeypatch; nothing on disk
changes. Each test first runs its H1 scenario on the real product (it passes), then on the
mutant, where one of the scenario's own invariants must fail (support.assert_bites).

Mutations (ids for the H5 table), each with its killing scenario:
    H1-M01 ExecEngine.submit without its stored-row duplicate check
           -> twenty identical intents in flight together (test_concurrency)
    H1-M02 ExecEngine.submit without its per-instrument execution lock
           -> a manual and an AI intent racing on one symbol (test_concurrency)
    H1-M03 dispatch() ignoring a lost TX2 claim (ALREADY_HANDED)
           -> twenty callers over two real DbJournal facades (test_dispatch_runtime)
    H1-M04 DbJournal.claim_sent granting a row that already left CREATED
           -> the same twenty callers on the real Store
    H1-M05 the manual symbol lock off (an AI intent passes a MANUAL-owned symbol)
           -> a manual and an AI intent racing on one symbol
    H1-M06 a client id that is not recomputed deterministically (a per-call salt)
           -> a lost commit plus deterministic-id recomputation (test_crash_matrix, N13)
    H1-M07 FailoverResolver.may_carry letting a new connection carry a stored key
           -> the crash x fault x query-lag cell CP-2b / no fault / lag 0 (a unit-level kill:
              the cell calls may_carry itself; FailoverResolver has no caller in src yet)
    H1-M08 failover_action treating a SENT row as never sent (no query)
           -> the same cell
    H1-M09 the Binance face taking a gate answer of another request id as its own
           -> a GUARD.RATE answer of a racing retry crossing the original (test_gate_path)
    H1-M10 the L3 writer lock taken shared instead of exclusive
           -> a second core instance (test_instances)
    H1-M11 emergency mode running although core holds the instance lock
           -> emergency mode racing core (test_instances)
    H1-M12 an emergency step found BEGUN sent again
           -> two Emergency Stops of one run racing (test_instances)
    H1-M13 a spare connection handed out without being taken from the pool
           -> twenty writes taking the spares (test_gate_path)
    H1-M14 a write connection that may carry a second request
           -> one write connection, two requests (test_gate_path)
    H1-M15 ExecEngine.dispatch_slice without its stored-row duplicate check
           -> the live engine that admitted a TWAP (reservation held) asked to dispatch a stored
              slice key again (test_crash_matrix); without the check it plans, commits a second
              SLICE and reaches a journal conflict instead of answering DUPLICATE
    H1-M16 PaperVenue without its durable dispatch identity (a resend runs again)
           -> PAPER faults at ten times the rate (test_paper)
"""

import contextlib
import itertools
from pathlib import Path
from typing import Final

import pytest

from tests.hardening.h1 import test_concurrency as concurrency
from tests.hardening.h1 import test_crash_matrix as crashes
from tests.hardening.h1 import test_gate_path as gate_path
from tests.hardening.h1 import test_instances as instances
from tests.hardening.h1 import test_paper as paper
from tests.hardening.h1.support import assert_bites, install
from tests.unit.execution import e11_support
from tests.unit.execution import test_dispatch_runtime as runtime
from trader.adapters.binance import parse_trade, trade_face
from trader.adapters.paper import venue as paper_venue
from trader.execution import dispatch as dispatch_module
from trader.execution import emergency, engine, intake, tools
from trader.store import journal_db, writer_lock
from trader.sys.control import emergency_mode
from trader_domain import exec_ids, exec_plan
from trader_domain.risk_intent import IntentOrigin
from trader_safebox.gate import http, senders

CELL: Final = (e11_support.CrashPoint.CP2B, "none", 0)


def _cell() -> None:
    point, fault, lag_s = CELL
    crashes.crash_fault_lag(point, fault, lag_s, reboot=False)


def _manual_wins() -> None:
    concurrency.manual_and_ai_racing(IntentOrigin.MANUAL)


def _twenty_callers(directory: Path) -> None:
    directory.mkdir()
    runtime.test_two_actual_journal_facades_and_twenty_callers_handoff_only_once(directory)


def test_m01_submit_without_its_duplicate_check(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = concurrency.twenty_identical_intents_in_flight_together
    scenario()
    anchor = "if self._journal.dispatch_state(key) is not None:"
    install(monkeypatch, engine, "ExecEngine._submit", [(anchor, "if False:")])
    assert_bites(scenario)


def test_m02_submit_without_its_instrument_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    _manual_wins()
    install(
        monkeypatch,
        engine,
        "ExecEngine._submit",
        [("async with lock:", "async with contextlib.nullcontext():")],
        extra={"contextlib": contextlib},
    )
    assert_bites(_manual_wins)


def test_m03_dispatch_ignoring_a_lost_claim(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _twenty_callers(tmp_path / "real")
    install(
        monkeypatch,
        dispatch_module,
        "dispatch",
        [("if not claimed:", "if False:")],
        sites=(engine, runtime),
    )
    assert_bites(lambda: _twenty_callers(tmp_path / "mutant"))


def test_m04_db_claim_granting_a_handed_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _twenty_callers(tmp_path / "real")
    install(
        monkeypatch,
        journal_db,
        "DbJournal._claim_operation",
        [('if old.state != "CREATED":', "if False:")],
    )
    assert_bites(lambda: _twenty_callers(tmp_path / "mutant"))


def test_m05_ai_intent_passing_a_manual_symbol(monkeypatch: pytest.MonkeyPatch) -> None:
    _manual_wins()
    install(
        monkeypatch,
        intake,
        "_ownership_refusal",
        [("return RiskCode.SYMBOL_LOCKED_MANUAL", "return None")],
    )
    assert_bites(_manual_wins)


def test_m06_client_id_not_recomputed_deterministically(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = crashes.lost_commit_recomputes_the_same_id
    scenario()
    install(
        monkeypatch,
        exec_ids,
        "client_id",
        [('"revision": revision,', '"revision": revision + next(_h1_salt),')],
        sites=(exec_plan,),
        extra={"_h1_salt": itertools.count()},
    )
    assert_bites(scenario)


def test_m07_a_new_connection_carrying_a_stored_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _cell()
    install(
        monkeypatch,
        tools,
        "FailoverResolver.may_carry",
        [("return self._journal.dispatch_state(key) is None", "return True")],
    )
    assert_bites(_cell)


def test_m08_a_sent_row_treated_as_never_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    _cell()
    install(
        monkeypatch,
        tools,
        "failover_action",
        [
            (
                'if state == "SENT":\n        return FailoverAction.QUERY',
                'if state == "SENT":\n        return FailoverAction.NEVER_SENT',
            )
        ],
    )
    assert_bites(_cell)


def test_m09_a_gate_answer_of_another_request_taken_as_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = gate_path.crossed_rate_refusal_never_settles_the_original
    scenario()
    install(
        monkeypatch,
        parse_trade,
        "classify_gate_reply",
        [("if captured is not None and captured.request_id != request_id:", "if False:")],
        sites=(trade_face,),
    )
    assert_bites(scenario)


def test_m10_a_shared_writer_lock(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "mutant").mkdir()
    instances.second_core_instance_is_refused(tmp_path / "real")
    install(
        monkeypatch,
        writer_lock,
        "WriterLock._lock",
        [("fcntl.flock(fd, _EXCLUSIVE)", "fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)")],
    )
    assert_bites(lambda: instances.second_core_instance_is_refused(tmp_path / "mutant"))


def test_m11_emergency_mode_beside_core(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "mutant").mkdir()
    instances.emergency_mode_never_runs_beside_core(tmp_path / "real")
    install(
        monkeypatch,
        emergency_mode,
        "run_emergency_mode",
        [("if not acquired:", "if False:")],
        sites=(instances,),
    )
    assert_bites(lambda: instances.emergency_mode_never_runs_beside_core(tmp_path / "mutant"))


def test_m12_a_begun_emergency_step_sent_again(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = instances.two_stops_of_one_run_racing
    scenario()
    install(
        monkeypatch,
        emergency,
        "EmergencyProcedures._step",
        [("if state == BEGUN:", "if False:")],
    )
    assert_bites(scenario)


def test_m13_a_spare_handed_out_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = gate_path.spare_is_handed_to_one_write_only
    scenario()
    install(
        monkeypatch,
        senders,
        "Spares.take",
        [
            (
                "connection = self._ready.pop((host, kind), None)",
                "connection = self._ready.get((host, kind))",
            )
        ],
    )
    assert_bites(scenario)


def test_m14_a_write_connection_carrying_two_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = gate_path.write_connection_carries_one_request
    scenario()
    install(monkeypatch, http, "Connection.exchange", [("if self._carried:", "if False:")])
    assert_bites(scenario)


def test_m15_dispatch_slice_without_its_duplicate_check(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = crashes.twap_live_engine_redispatches_a_stored_slice
    scenario()
    anchor = "if self._journal.dispatch_state(key) is not None:"
    install(monkeypatch, engine, "ExecEngine._dispatch_slice", [(anchor, "if False:")])
    assert_bites(scenario)


def test_m16_paper_without_its_durable_dispatch_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    paper.paper_faults_never_execute_a_dispatch_twice(tmp_path / "real")
    install(monkeypatch, paper_venue, "PaperVenue._write", [("if prior is not None:", "if False:")])
    assert_bites(lambda: paper.paper_faults_never_execute_a_dispatch_twice(tmp_path / "mutant"))
