"""P5 H5 patient twins: designated killing tests whose rig waits 500 ms for the Core writer.

Independent review RV-H5-A-12b3d1caf: test_engine.py::test_indeterminate_answer_stays_unknown_
with_the_cid failed on UNMUTATED code in a baseline (SinkFailureError DB_WRITE_FAILED: the
DbJournal reserve waited more than its 500 ms budget for the writer thread while two other gate
slots were busy). The harness rightly refused credit (BASELINE_RED), and the GREEN-before/after
rule is never relaxed; but a designated test that depends on a 500 ms writer wait can turn a row
(and so a whole gate) RED by load alone.

The H5 rows whose designated tests run behind that budget (WriterThread.call with
wait_timeout_ms, reached through ExecutionStoreRuntime(journal_timeout_ms=500) or
DbJournal(timeout_ms=500)) are killed here instead, each by a twin that runs the SAME test body
with only the rig's wait budget raised to PATIENT_WAIT_MS:

* test_engine.engine_rig and test_reservations_handoff.handoff_rig build their runtime from the
  module global ``ExecutionStoreRuntime``; the twin swaps that global of the rig's own module,
  for the call only, for a factory that refuses any budget but the rig's 500 ms and builds the
  same runtime with 30 s (and the twin is refused if the rig built nothing through it);
* test_e4_journal's M5-07 test builds ``DbJournal(owner, timeout_ms=500)`` from its module
  global; the twin swaps it the same way and hands in the same WriterThread its fixture builds;
* test_outbox's ``runtime`` fixture is rebuilt here with the same calls and the 30 s budget.

Nothing else changes: the product code, the test bodies, their assertions and every other
timeout are the originals. A swapped factory raises ValueError (never an assertion) when the rig
asks for another budget, so a drifted rig is a red baseline, never kill credit. The other
designated tests of the table either use no writer wait (Repository and PaperRepository calls,
MemoryJournal rigs) or wait seconds on sockets and threads (tests/safebox/gate), not 500 ms.
"""

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from tests.unit.bus import test_outbox as outbox_cases
from tests.unit.execution import test_crash_points as crash_cases
from tests.unit.execution import test_engine as engine_cases
from tests.unit.execution.e11_support import CrashPoint
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.risk.support import make_intent
from tests.unit.store import test_e4_journal as journal_cases
from tests.unit.store.support import STEP_1B_NS
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.clock import Clock, ManualClock

RIG_WAIT_MS: Final = 500
PATIENT_WAIT_MS: Final = 30_000
OUTBOX_NOW_NS: Final = 1_791_504_000_000_000_000
"""The ManualClock of test_outbox's ``runtime`` fixture."""
CRASH_RESTART: Final = (
    "test_crash_at_every_journal_state_restarts_without_a_duplicate_or_a_lost_reservation"
)
KEY_CONSTRAINT: Final = (
    "test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate"
)


def _rig_budget(budget: int) -> None:
    if budget != RIG_WAIT_MS:
        raise ValueError(f"the rig's writer wait budget is {budget} ms, not {RIG_WAIT_MS} ms")


def _patient_runtime(clock: Clock, *, journal_timeout_ms: int) -> ExecutionStoreRuntime:
    _rig_budget(journal_timeout_ms)
    return ExecutionStoreRuntime(clock, journal_timeout_ms=PATIENT_WAIT_MS)


def _patient_journal(owner: WriterThread, *, timeout_ms: int) -> DbJournal:
    _rig_budget(timeout_ms)
    return DbJournal(owner, timeout_ms=PATIENT_WAIT_MS)


@contextmanager
def _patient(
    rig: Callable[..., object], name: str, factory: Callable[..., object]
) -> Iterator[None]:
    """``name`` in the module that defines ``rig`` replaced by ``factory`` for the call only.

    The module is the rig's own (``rig.__module__``), whatever name pytest imported it under.
    MonkeyPatch refuses a name the module does not have, and a call that never built anything
    through the factory is refused after it: both are ValueError/AttributeError, never kill
    credit. An exception of the test body (its assertion) passes through unchanged."""
    module = sys.modules[rig.__module__]
    calls: list[str] = []

    def counted(*args: object, **kwargs: object) -> object:
        calls.append(name)
        return factory(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, name, counted)
        yield
    if not calls:
        raise ValueError(f"{rig.__qualname__} built nothing through {module.__name__}.{name}")


# --- M5-04 (test_crash_points, handoff_rig) ----------------------------------------------------
def test_patient_resume_is_refused_while_a_row_of_this_instance_is_in_flight(
    tmp_path: Path,
) -> None:
    with _patient(handoff_rig, "ExecutionStoreRuntime", _patient_runtime):
        crash_cases.test_resume_is_refused_while_a_row_of_this_instance_is_in_flight(tmp_path)


# --- NEW-E11-CF-03 and NEW-E11-CF-05 (test_crash_points, handoff_rig) ----------------------------
@pytest.mark.parametrize("reboot", [False, True], ids=["same-kernel-boot", "host-reboot"])
@pytest.mark.parametrize("point", list(CrashPoint), ids=[item.value for item in CrashPoint])
def test_patient_crash_at_every_journal_state_restarts_cleanly(
    tmp_path: Path, point: CrashPoint, *, reboot: bool
) -> None:
    restart: Callable[..., None] = getattr(crash_cases, CRASH_RESTART)
    with _patient(handoff_rig, "ExecutionStoreRuntime", _patient_runtime):
        restart(tmp_path, point, reboot=reboot)


# --- NEW-E11-CF-06 and NEW-E11-CF-09 (test_engine, engine_rig) ----------------------------------
@pytest.mark.parametrize("fault", ["risk", "untrusted_clock", "uncertainty_cap"])
def test_patient_refusals_before_tx1_store_and_send_nothing(tmp_path: Path, fault: str) -> None:
    with _patient(engine_cases.engine_rig, "ExecutionStoreRuntime", _patient_runtime):
        engine_cases.test_refusals_before_tx1_store_and_send_nothing(tmp_path, fault)


def test_patient_indeterminate_answer_stays_unknown_with_the_cid(tmp_path: Path) -> None:
    with _patient(engine_cases.engine_rig, "ExecutionStoreRuntime", _patient_runtime):
        engine_cases.test_indeterminate_answer_stays_unknown_with_the_cid(tmp_path)


# --- M5-07 (test_e4_journal, its owner fixture) -------------------------------------------------
def test_patient_native_dispatch_key_constraint_is_independent(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    owner = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=RIG_WAIT_MS), ManualClock(STEP_1B_NS)
    )
    try:
        constraint: Callable[[WriterThread], None] = getattr(journal_cases, KEY_CONSTRAINT)
        with _patient(constraint, "DbJournal", _patient_journal):
            constraint(owner)
    finally:
        owner.close()


# --- NEW-E11-CF-16 (test_outbox, its runtime fixture) -------------------------------------------
def test_patient_consumer_failure_stops_before_ack_and_later_events(tmp_path: Path) -> None:
    runtime = ExecutionStoreRuntime(ManualClock(OUTBOX_NOW_NS), journal_timeout_ms=PATIENT_WAIT_MS)
    runtime.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
    try:
        runtime.journal.reserve(make_record())
        runtime.intents.receive(make_intent(book="LIVE"))
        outbox_cases.test_consumer_failure_stops_before_ack_and_later_events(runtime)
    finally:
        runtime.close()
