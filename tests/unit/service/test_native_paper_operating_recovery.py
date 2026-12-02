"""Real-owner S9 refusal, cancellation and completed-NOT_SENT recovery controls.

The existing native GR1 fixture owns its genuine Source/Runtime/Clock/Writer.
The observation model is calculation DATA.  These cases do not issue a recovery
cut or supply a reconciled BookFacts positive. The canceled-before-TX2 case
uses the original engine's O2 publication; it does not qualify a filled or
protected PRIMARY or acknowledge any venue effect.
"""

import asyncio
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import CodeType
from typing import cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.config.support import row
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.paper import DEADLINE, order
from tests.unit.paper.test_financial_restart import (
    advance_to_current_midnight,
    audited_midnight_opening,
)
from tests.unit.paper.test_financial_root import FinancialRig, financial_rig, open_position
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import (
    InitialCase,
    InitialInputs,
    actual_initial_case,
    initial_inputs,
    physical_census,
)
from tests.unit.service.test_paper_profiles import _core
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.config.keys import (
    EXEC_REPORT_WAIT_MS,
    PHASE_5_JOURNAL_KEYS,
    RISK_DAILY_LOSS_FRACTION,
)
from trader.execution.dispatch import send_window
from trader.execution.engine import ExecStatus
from trader.recon.recovery import restore_book
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import AdmissionStamp
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
    NativePaperRiskRepository,
    decode_paper_root,
    encode_paper_root,
)
from trader.risk.replay_scope import _JOB as _PUBLISH_JOB
from trader.risk.replay_scope import _decode_replayed_context as _scoped_context_replay
from trader.risk.replay_scope import _publish_job_replay_scope
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import _NATIVE_FLAT_HISTORY, PaperRepository, _NativeFlatHistory
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
    _EconomicOutcome,
)
from trader.sys.service.paper_recovery import (
    NativePaperRecoveryCut,
    NativePaperRecoveryObservation,
    NativePaperRecoveryUnavailableError,
    _liquidation_reviewed,
    _observe_current_states,
    prepare_operating_recovery,
    recovery_book_facts,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.paper_financial import PaperIntentFinancial, encode_financial
from trader_domain.paper_ports import PaperSaved
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2, TradeOutcome
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_sizing import KellyTerms
from trader_domain.risk_state import (
    DAY_NS,
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateStatus,
    StateTransition,
    TripKind,
    establish_restored,
    evaluate_trips,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import VenueId

__all__ = ["initial_inputs"]


@contextmanager
def _hold_original_operating_read() -> Iterator[
    tuple[asyncio.Event, threading.Event, asyncio.Event]
]:
    """Hold the actual Writer census; never replace its producer or its result."""
    original = PaperRepository._read_native_operating_recovery
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    loop = asyncio.get_running_loop()
    entered, release, returned = asyncio.Event(), threading.Event(), asyncio.Event()
    calls = 0

    def started(actual: CodeType, _offset: int) -> None:
        nonlocal calls
        assert actual is code
        calls += 1
        assert calls == 1, "one original census only"
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000), "bounded Writer census expired"

    def finished(actual: CodeType, _offset: int, _result: object) -> None:
        assert actual is code
        assert calls == 1
        loop.call_soon_threadsafe(returned.set)

    monitor.use_tool_id(tool, "operating-paper-recovery-original-read")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, finished) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield entered, release, returned
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert PaperRepository._read_native_operating_recovery is original
        assert original.__code__ is code
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_cancelled_operating_census_keeps_original_writer_and_locks_until_return(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
            binding = case.financial._origin.bound[0]
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            with _hold_original_operating_read() as (entered, release, returned):
                operation = asyncio.create_task(
                    case.runtime.restore_operating_risk(deadline_ns=deadline)
                )
                try:
                    try:
                        await asyncio.wait_for(entered.wait(), wait)
                    except BaseException:
                        release.set()
                        await operation  # Preserve an actual early failure, with no orphan Task.
                        raise
                    assert len(binding.operating_pending) == 1
                    retained, (pending, _witness) = next(iter(binding.operating_pending.items()))
                    assert pending.caller is operation
                    assert not returned.is_set()
                    operation.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await operation
                    assert pending.revoked
                    assert not retained.done()
                    assert binding.task is not None
                    assert binding.task() is retained
                    assert all(venue._lock.locked() for venue in binding.venues)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED$",
                    ):
                        await case.runtime.restore_operating_risk(deadline_ns=deadline)
                finally:
                    release.set()
                    await asyncio.wait_for(case.financial.quiesce_economic(), wait)
                await asyncio.wait_for(returned.wait(), wait)
                outcome = await retained
                assert type(outcome) is _EconomicOutcome
                assert outcome.value is None
                assert type(outcome.error) is NativePaperFinancialUnavailableError
                assert str(outcome.error) == "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            assert not binding.operating_pending
            assert not binding.operating_cuts
            assert case.financial._origin.bound[0].task is None
            assert all(not venue._lock.locked() for venue in binding.venues)
            assert case.owner._capture_root() is root
            assert case.owner.machine_snapshot() is machine
            assert not case.owner._works
            assert not case.paper._native_commits
            assert await physical_census(case) == before

    asyncio.run(scenario())


@contextmanager
def _observe_startup_route(_case: InitialCase) -> Iterator[list[str]]:
    """Observe the actual selected recovery operation without changing its DATA."""
    source = NativePaperFinancialSource
    codes = {
        source.restore_initial_state.__code__: "INITIAL",
        source.restore_operating_state.__code__: "OPERATING",
    }
    calls: list[str] = []
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)

    def entered(code: CodeType, _offset: int) -> None:
        calls.append(codes[code])
        assert len(calls) <= 1, "selection must not retry another recovery mode"

    monitor.use_tool_id(tool, "paper-startup-original-route")
    monitor.register_callback(tool, monitor.events.PY_START, entered)
    for code in codes:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
    try:
        yield calls
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_original_startup_selector_uses_initial_full_on_actual_pristine_store(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            history = await case.paper.native_flat_history()
            census = await physical_census(case)
            before = case.owner._capture_root()
            assert before.books[RiskBook.PAPER].revision == 0
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            with _observe_startup_route(case) as calls:
                states = await case.runtime.restore_startup_risk(deadline_ns=deadline)
            assert calls == ["INITIAL"]
            assert all(state.status is StateStatus.RESTORED for state in states)
            assert case.owner._capture_root().books[RiskBook.PAPER].revision == 1
            after = await case.paper.native_flat_history()
            assert after.latest == history.latest
            assert after.financial == history.financial
            actual = await physical_census(case)
            assert actual[1][:-1] == census[1]
            assert len(actual[1]) == len(census[1]) + 1
            assert actual[2:] == census[2:]
            assert not case.financial._origin.bound[0].operating_pending

    asyncio.run(scenario())


async def _assert_startup_unchanged(
    case: InitialCase, before: object, root: object, machine: object
) -> None:
    binding = case.financial._origin.bound[0]
    assert not binding.operating_pending
    assert not binding.operating_cuts
    assert binding.task is None
    assert all(not venue._lock.locked() for venue in binding.venues)
    assert case.owner._capture_root() is root
    assert case.owner.machine_snapshot() is machine
    assert not case.owner._works
    assert not case.paper._native_commits
    assert await physical_census(case) == before


def test_cancelled_startup_selector_retains_writer_until_original_quiescence(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
            binding = case.financial._origin.bound[0]
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
            with _hold_original_operating_read() as (entered, release, returned):
                operation = asyncio.create_task(
                    case.runtime.restore_startup_risk(deadline_ns=deadline)
                )
                draining = None
                try:
                    try:
                        await asyncio.wait_for(entered.wait(), wait)
                    except BaseException:
                        release.set()
                        await operation  # Preserve an actual early failure, with no orphan Task.
                        raise
                    assert len(binding.operating_pending) == 1
                    retained, (pending, _witness) = next(iter(binding.operating_pending.items()))
                    assert pending.caller is operation
                    assert not returned.is_set()
                    operation.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await operation
                    assert pending.revoked
                    assert not retained.done()
                    assert binding.task is not None
                    assert binding.task() is retained
                    assert all(not venue._lock.locked() for venue in binding.venues)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match=r"^PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED$",
                    ):
                        await case.runtime.restore_startup_risk(deadline_ns=deadline)
                    draining = asyncio.create_task(case.financial.quiesce_economic())
                    await asyncio.sleep(0)
                    assert not draining.done()
                finally:
                    release.set()
                    if draining is not None:
                        await asyncio.wait_for(draining, wait)
                    else:
                        await asyncio.wait_for(case.financial.quiesce_economic(), wait)
                await asyncio.wait_for(returned.wait(), wait)
                outcome = await retained
                assert type(outcome) is _EconomicOutcome
                assert outcome.value is None
                assert type(outcome.error) is NativePaperFinancialUnavailableError
                assert str(outcome.error) == "PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED"
            await _assert_startup_unchanged(case, before, root, machine)

    asyncio.run(scenario())


@dataclass(frozen=True)
class _CompletedNotSent:
    """Comparison bytes from actual FULLs, never supplied to a recovery producer."""

    saved: PaperSaved
    financial: bytes
    root: bytes
    machine: NativePaperMachineSnapshot
    states: tuple[RiskState, ...]
    event_ids: tuple[str, ...]


async def _complete_actual_not_sent(chain: actor_cases._ControlledManualChain) -> DispatchKey:
    """The existing P4/TX1 and real expired-horizon O2 path; no fake terminal row."""
    case = chain.active.case
    key = DispatchKey(chain.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    with (
        actor_cases._cancel_original_handoff_after_tx1() as calls,
        pytest.raises(asyncio.CancelledError),
    ):
        await actor_cases._submit_or_preserve_refusal(chain, deadline, calls)
    assert len(calls) == 1
    record = chain.records.record(key)
    assert record is not None
    assert chain.records.dispatch_state(key) == "CREATED"
    original = chain.records.order(key)
    assert original is not None
    assert original.state is OrderState.CREATED
    cutoff, _last_sign = send_window(record, chain.engine.bounds)
    clock = case.paper.owner.clock
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        await AsyncioWaiter(clock).wait_until(cutoff + 1)
    assert clock.monotonic_ns() > cutoff
    recovered, records = actor_cases._new_recovery_engine(chain)
    reports = await recovered.resume()
    assert len(reports) == 1
    assert reports[0].status is ExecStatus.NOT_SENT
    assert records.dispatch_state(key) == "NOT_SENT"
    terminal = records.order(key)
    assert terminal is not None
    assert terminal.state is OrderState.REJECTED
    assert terminal.cumulative_quantity == 0
    assert terminal.key == original.key
    assert terminal.client_id == original.client_id
    reservations = tuple(
        row
        for row in case.owner._capture_root().books[RiskBook.PAPER].ledger.items
        if row.spec.original.intent_id == chain.intent.intent_id
    )
    assert len(reservations) == 1
    assert reservations[0].retained_units == 0
    await actor_cases._assert_retired_economic(chain.active)
    assert await recovered.resume() == ()
    assert not case.owner._works
    return key


async def _actual_completed_s9(case: InitialCase, key: DispatchKey) -> _CompletedNotSent:
    """Publish S9 through its original Source cut and verify the physical STATE event."""
    calibrated = await case.clock.service.calibrate_adapter()
    assert calibrated.usable_for_signing
    before = await case.paper.native_flat_history()
    root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
    assert dict(machine.dispatch_states)[key] == "NOT_SENT"
    assert (
        await case.paper.owner.run(
            lambda writer: case.paper._native_primary_effects(writer, machine)
        )
        == ()
    )
    census = await physical_census(case)
    deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    restored = await case.runtime.restore_operating_risk(deadline_ns=deadline)
    assert len(restored) == 2
    assert all(state.status is StateStatus.RESTORED for state in restored)
    after_root = case.owner._capture_root()
    assert after_root.books[RiskBook.PAPER].states == restored
    assert after_root.books[RiskBook.PAPER].revision == root.books[RiskBook.PAPER].revision + 1
    assert after_root.books[RiskBook.PAPER].ledger == root.books[RiskBook.PAPER].ledger
    after = await case.paper.native_flat_history()
    assert after.latest == before.latest
    assert after.financial == before.financial
    current = case.owner.machine_snapshot()
    assert current.dispatches == machine.dispatches
    assert current.orders == machine.orders
    assert current.dispatch_states == machine.dispatch_states
    assert current.publication_id != machine.publication_id
    actual = await physical_census(case)
    assert actual[1][:-1] == census[1]
    assert len(actual[1]) == len(census[1]) + 1
    assert actual[2:] == census[2:]
    assert not case.owner._works
    assert not case.paper._native_commits
    saved = after.latest[0]
    assert saved is not None
    assert after.financial is not None
    return _CompletedNotSent(
        saved,
        encode_financial(after.financial),
        encode_paper_root(after_root),
        current,
        restored,
        tuple(str(row[2]) for row in actual[1]),
    )


async def _reopen_completed_not_sent(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, expected: _CompletedNotSent
) -> None:
    async with actual_initial_case(
        inputs, monkeypatch, expected_retained_saved=expected.saved
    ) as case:
        history = await case.paper.native_flat_history()
        assert history.financial is not None
        assert encode_financial(history.financial) == expected.financial
        assert encode_paper_root(case.owner._capture_root()) == expected.root
        machine = case.owner.machine_snapshot()
        assert machine == expected.machine
        assert case.owner._capture_root().books[RiskBook.PAPER].states == expected.states
        census = await physical_census(case)
        assert tuple(str(row[2]) for row in census[1]) == expected.event_ids
        assert (
            await case.paper.owner.run(
                lambda writer: case.paper._native_primary_effects(writer, machine)
            )
            == ()
        )
        # Starting from the original reopened physical graph must not create
        # another GENESIS, order, financial transition or reservation release.
        key, _body = expected.machine.dispatches[0]
        recovered = await _actual_completed_s9(case, key)
        assert recovered.financial == expected.financial
        assert recovered.saved == expected.saved
        assert recovered.machine.orders == expected.machine.orders
        assert recovered.machine.dispatch_states == expected.machine.dispatch_states
        assert recovered.event_ids[:-1] == expected.event_ids


def _trip_liquidation(state: RiskState, now_ns: int) -> RiskState:
    return evaluate_trips(
        state,
        RiskObservation(
            now_ns=now_ns, equity=state.ledger.equity, active_conditions=(TripKind.LIQUIDATION,)
        ),
        RiskPolicy(),
    ).state


def _assert_no_liquidation_release(observed: NativePaperRecoveryObservation) -> None:
    assert not observed.observe_only
    original = next(state for state in observed.states if state.scope.venue is VenueId.BINANCE)
    held = _trip_liquidation(original, observed.corrected_now_ns)
    trip = held.trip(TripKind.LIQUIDATION)
    assert trip is not None
    states = tuple(held if state.scope == original.scope else state for state in observed.states)
    facts = dict(recovery_book_facts(replace(observed, states=states)))[held.scope]
    assert facts.reconciled
    assert not facts.liquidation_reviewed
    restored = restore_book(StateTransition(state=held), facts=facts)
    assert restored.state.trip(TripKind.LIQUIDATION) == trip


def test_actual_not_sent_primary_restores_s9_and_reopens_same_physical_graph(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> _CompletedNotSent:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            actor_cases._controlled_manual_chain(
                active, initial_inputs, observe_cost=False, bind_economic=True
            ) as chain,
        ):
            key = await _complete_actual_not_sent(chain)
            with _issued_observations() as (observations, _callers, _reads):
                result = await _actual_completed_s9(active.case, key)
            _assert_no_liquidation_release(observations[0])
            return result

    completed = asyncio.run(scenario())
    with system_cases._same_actual_sqlite_store(initial_inputs) as reopened:
        asyncio.run(_reopen_completed_not_sent(reopened, monkeypatch, completed))


@dataclass
class _JoinObservation:
    """Counts only: monitored code starts inside fixed windows of the actual reopen.

    ``replays`` counts the scoped full context replays (the original decode the publish-job
    scope runs once per exact key), the cost measured in DIAG-REOPEN2-0d06a6e0-B; ``decodes``
    counts full root decodes. Windows: the restored runtime's final join (check_restored_runtime),
    the repository constructor (with its restore job) and each committed operating census read,
    whose row is [inside a publish-job scope, decodes, replays, census rechecks].
    """

    final: bool = False
    ctor: bool = False
    read: bool = False
    joins: int = 0
    replays: int = 0
    decodes: int = 0
    ctor_decodes: int = 0
    ctor_replays: int = 0
    reads: list[list[object]] = field(default_factory=list)


@contextmanager
def _observe_restored_join() -> Iterator[_JoinObservation]:  # noqa: C901, PLR0915 -- One fixed-code counter per window; no frame, argument or result is read.
    """Fixed-code PY_START/PY_RETURN counts; no frame, argument or result is read."""
    monitor = sys.monitoring
    final = NativePaperFinancialSource.check_restored_runtime.__code__
    ctor = NativePaperRiskRepository.__init__.__code__
    read = PaperRepository._read_native_operating_recovery.__code__
    join = PaperRepository._check_native_restored_history.__code__
    recheck = PaperRepository._check_native_operating_recovery.__code__
    decode = decode_paper_root.__code__
    replay = next(
        value
        for value in _scoped_context_replay.__code__.co_consts
        if type(value) is CodeType and value.co_name == "original"
    )
    seen = _JoinObservation()
    tool = next(i for i in range(6) if monitor.get_tool(i) is None)
    monitor.use_tool_id(tool, "paper-restored-join-count")

    def count(slot: int) -> None:
        row = seen.reads[-1]
        row[slot] = cast("int", row[slot]) + 1

    def started(code: CodeType, _offset: int) -> None:
        if code is final:
            seen.final = True
        elif code is ctor:
            seen.ctor = True
        elif code is read:
            seen.reads.append([_PUBLISH_JOB.get() is not None, 0, 0, 0])
            seen.read = True
        elif code is join and seen.final:
            seen.joins += 1
        elif code is decode:
            seen.decodes += seen.final
            seen.ctor_decodes += seen.ctor
            if seen.read:
                count(1)
        elif code is replay:
            seen.replays += seen.final
            seen.ctor_replays += seen.ctor
            if seen.read:
                count(2)
        elif code is recheck and seen.read:
            count(3)

    def closed(code: CodeType) -> None:
        if code is final:
            seen.final = False
        elif code is ctor:
            seen.ctor = False
        elif code is read:
            seen.read = False

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        closed(code)

    def unwound(code: CodeType, _offset: int, _error: BaseException) -> None:
        # A raising window closes too (PY_UNWIND is global-only in 3.14).
        closed(code)

    windows = monitor.events.PY_START | monitor.events.PY_RETURN
    try:
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        monitor.register_callback(tool, monitor.events.PY_UNWIND, unwound)
        monitor.set_events(tool, monitor.events.PY_UNWIND)
        for code in (final, ctor, read):
            monitor.set_local_events(tool, code, windows)
        for code in (join, recheck, decode, replay):
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield seen
    finally:
        monitor.set_events(tool, 0)
        for code in (final, ctor, read, join, recheck, decode, replay):
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.register_callback(tool, monitor.events.PY_UNWIND, None)
        monitor.free_tool_id(tool)
        assert monitor.get_tool(tool) is None


def test_restored_runtime_final_join_runs_once_in_one_replay_job(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RESTORE-JOIN-ONCE-IN-JOB-20261122 and the 2026-11-22 reopen controls, on the actual reopen.

    The final same-history join of a restored runtime runs once (DIAG-REOPEN2-0d06a6e0-B: twice,
    18325 ms). Measured on the default-service reopen (DIAG-SERVICE-032eca53-B and
    DIAG-SERVICE3-77a980c4-B, trader-test): the repository constructor decoded its restore bytes a
    second time outside any job scope (3904 ms); five snapshots of the same unchanged head each
    encoded and fully decoded it (13587 ms); each join decoded the RAM root again to compare it
    with the validated snapshot (9802 ms over 3 joins); the committed operating census reads ran
    outside the publish-job scope and re-read their own census in the same job (2948 ms). Now:
    the join decodes nothing, the constructor window decodes once (its restore DATA), and the
    operating read runs in one job scope with no decode and no recheck. The counts are asserted
    before any start failure re-raises, which stays their cause.
    """

    async def scenario() -> tuple[_CompletedNotSent, DispatchKey]:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            actor_cases._controlled_manual_chain(
                active, initial_inputs, observe_cost=False, bind_economic=True
            ) as chain,
        ):
            with actor_cases._observe_original_phase3_rejection():
                key = await _complete_actual_not_sent(chain)
            return await _actual_completed_s9(active.case, key), key

    async def reopen(inputs: InitialInputs, expected: _CompletedNotSent, key: DispatchKey) -> None:
        async with actual_initial_case(
            inputs, monkeypatch, expected_retained_saved=expected.saved
        ) as case:
            assert case.owner.machine_snapshot() == expected.machine
            recovered = await _actual_completed_s9(case, key)
            assert recovered.saved == expected.saved

    completed, key = asyncio.run(scenario())
    failure: Exception | None = None
    with (
        system_cases._same_actual_sqlite_store(initial_inputs) as reopened,
        _observe_restored_join() as seen,
    ):
        # One job-scoped decode of the same stored root: each distinct context once.
        seen.final = True
        with _publish_job_replay_scope():
            decode_paper_root(completed.root)
        seen.final = False
        per_job, seen.replays, seen.decodes = seen.replays, 0, 0
        try:
            asyncio.run(reopen(reopened, completed, key))
        except Exception as error:  # noqa: BLE001 -- The counts are judged first, then the same failure re-raises.
            failure = error
    try:
        assert per_job >= 1
        assert (seen.joins, seen.decodes, seen.replays) == (1, 0, 0)
        assert (seen.ctor_decodes, seen.ctor_replays) == (1, per_job)
        assert seen.reads == [[True, 0, 0, 0]]
    except AssertionError as counted:
        # The first start error stays the cause of a count failure.
        raise counted from failure
    if failure is not None:
        raise failure


def test_restored_startup_selector_read_runs_in_one_replay_job(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """READ-CENSUS-IN-JOB-SCOPE-20261122 control at the startup selector, on the actual reopen.

    Review 2026-11-22: the selector site (_read_startup_mode) had no control; the operating
    control calls restore_operating_risk directly. Here the original restore_startup_risk on the
    reopened completed graph reads the selector census, selects OPERATING and reads the operating
    census; each row runs inside one publish-job replay scope with no decode, no replay and no
    census recheck. The counts are asserted before any start failure re-raises, its cause.
    """

    async def scenario() -> _CompletedNotSent:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            actor_cases._controlled_manual_chain(
                active, initial_inputs, observe_cost=False, bind_economic=True
            ) as chain,
        ):
            key = await _complete_actual_not_sent(chain)
            return await _actual_completed_s9(active.case, key)

    async def reopen(inputs: InitialInputs, expected: _CompletedNotSent, seen: list[str]) -> None:
        async with actual_initial_case(
            inputs, monkeypatch, expected_retained_saved=expected.saved
        ) as case:
            assert case.owner.machine_snapshot() == expected.machine
            calibrated = await case.clock.service.calibrate_adapter()
            assert calibrated.usable_for_signing
            deadline = (
                case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            )
            with _observe_startup_route(case) as calls:
                restored = await case.runtime.restore_startup_risk(deadline_ns=deadline)
            seen.extend(calls)
            assert len(restored) == 2
            assert all(state.status is StateStatus.RESTORED for state in restored)

    completed = asyncio.run(scenario())
    failure: Exception | None = None
    routes: list[str] = []
    with (
        system_cases._same_actual_sqlite_store(initial_inputs) as reopened,
        _observe_restored_join() as seen,
    ):
        try:
            asyncio.run(reopen(reopened, completed, routes))
        except Exception as error:  # noqa: BLE001 -- The counts are judged first, then the same failure re-raises.
            failure = error
    try:
        assert routes == ["OPERATING"]
        # Row 1: the selector census read; row 2: the selected operating census read.
        assert seen.reads == [[True, 0, 0, 0], [True, 0, 0, 0]]
    except AssertionError as counted:
        # The first start error stays the cause of a count failure.
        raise counted from failure
    if failure is not None:
        raise failure


def test_actual_genesis_census_cannot_stand_in_for_completed_order_recovery(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            history = await _NATIVE_FLAT_HISTORY(case.paper)
            root = case.owner._capture_root()
            machine = case.owner.machine_snapshot()
            assert type(machine) is NativePaperMachineSnapshot
            assert not machine.dispatches
            assert not machine.orders
            assert not machine.dispatch_states
            # Empty DATA is sufficient for this negative only because the
            # original complete GENESIS census has no order at all. It does
            # NOT authenticate these tuples or issue a Source recovery cut.
            now = RepositoryClock(case.owner).now_utc_ns()
            assert now is not None
            observation = NativePaperRecoveryObservation(
                history=history,
                machine=machine,
                expected=case.owner._current(root, RiskBook.PAPER),
                states=root.books[RiskBook.PAPER].states,
                cash_holds=tuple(root.books[RiskBook.PAPER].cash_holds),
                pending_effects=(),
                unresolved_dispatches=(),
                corrected_now_ns=now,
            )
            with pytest.raises(
                NativePaperRecoveryUnavailableError,
                match=r"^PAPER_RECOVERY_COMPLETED_PRIMARY_REQUIRED$",
            ):
                recovery_book_facts(observation)
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())


def test_actual_operating_bridge_reads_genesis_without_inventing_completed_primary(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            root = case.owner._capture_root()
            machine = case.owner.machine_snapshot()
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            with pytest.raises(
                NativePaperRecoveryUnavailableError,
                match=r"^PAPER_RECOVERY_COMPLETED_PRIMARY_REQUIRED$",
            ):
                await case.runtime.restore_operating_risk(deadline_ns=deadline)
            assert case.owner._capture_root() is root
            assert case.owner.machine_snapshot() is machine
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits
            binding = case.financial._origin.bound[0]
            assert not binding.operating_pending
            assert not binding.operating_cuts
            assert binding.task is None

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "unknown_field", ["pending_effects", "unresolved_dispatches", "cash_holds"]
)
def test_unknown_inventory_is_never_an_empty_recovery_census(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, unknown_field: str
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            history = await _NATIVE_FLAT_HISTORY(case.paper)
            root = case.owner._capture_root()
            machine = case.owner.machine_snapshot()
            assert type(machine) is NativePaperMachineSnapshot
            now = RepositoryClock(case.owner).now_utc_ns()
            assert now is not None
            observation = NativePaperRecoveryObservation(
                history=history,
                machine=machine,
                expected=case.owner._current(root, RiskBook.PAPER),
                states=root.books[RiskBook.PAPER].states,
                cash_holds=tuple(root.books[RiskBook.PAPER].cash_holds),
                pending_effects=(),
                unresolved_dispatches=(),
                corrected_now_ns=now,
            )
            # Deliberately invalid negative DATA; no fake successful producer.
            broken = replace(observation)
            object.__setattr__(broken, unknown_field, None)
            with pytest.raises(
                NativePaperRecoveryUnavailableError,
                match=r"^PAPER_RECOVERY_COMPLETE_PHYSICAL_CENSUS_REQUIRED$",
            ):
                recovery_book_facts(broken)
            assert await physical_census(case) == before

    asyncio.run(scenario())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert RiskBook.PAPER.value == "PAPER"


def _calculation_baselines(f: FinancialRig) -> tuple[RiskState, ...]:
    """Restore calculation DATA from the real native GENESIS, never a finished trip."""
    cut = f.account().capture()
    assert cut.revision == 1
    return tuple(
        establish_restored(
            state,
            ledger=state.ledger,
            day=state.day,
            now_ns=cut.inputs.utc_ns,
            reconciled=True,
        ).state
        for scope in (RiskScope.aggregate(), RiskScope.of_venue(VenueId.BINANCE))
        for state in (
            RiskState.start(
                book=RiskBook.PAPER,
                scope=scope,
                equity=sum((row.wallet * row.usd_price for row in f.policy.pools), Decimal(0)),
                durable=True,
                now_ns=cut.inputs.utc_ns,
            ),
        )
    )


def _calculation_observe(
    f: FinancialRig,
    states: tuple[RiskState, ...],
    policy: RiskPolicy,
    *,
    outcomes: tuple[TradeOutcome, ...] | None = None,
    kelly_terms: KellyTerms | None = None,
) -> tuple[RiskState, ...]:
    """Original OBSERVE math over actual SQL/cut/order DATA and strict native codecs.

    These coordinates exercise the derivation only; they do not issue a Source cut
    or replace the separate original Source/Writer/FULL service integration.
    """
    cut = f.account().capture()
    source = NativePaperSourceV2(
        version=2,
        economic_source=NativePaperSource(
            version=1,
            cut_json=encode_financial(cut).decode("utf-8"),
            policy_json=encode_financial(f.policy).decode("utf-8"),
        ),
        economic_event_id="a" * 64,
        economic_audit_sequence=1,
        risk_publication_id="b" * 64,
        risk_revision=1,
        risk_audit_head="0" * 64,
        risk_ledger_json=canonical_bytes(
            loads_strict(TypeAdapter(ReservationLedger).dump_json(cut.inputs.reservation_ledger))
        ).decode("ascii"),
    )
    latest = tuple(f.r.repo.latest(state.scope) for state in cut.states)
    assert all(type(saved) is PaperSaved for saved in latest)
    observed = NativePaperRecoveryObservation(
        history=_NativeFlatHistory(
            tuple(state.scope for state in cut.states), latest, cut, source, (0, 0)
        ),
        machine=NativePaperMachineSnapshot("b" * 64, "c" * 64, (), (), ()),
        expected=AdmissionStamp(RiskBook.PAPER, 1, "0" * 64),
        states=states,
        cash_holds=(),
        pending_effects=(),
        unresolved_dispatches=(),
        corrected_now_ns=f.r.clock.now_utc_ns(),
        observe_only=True,
        risk_policy=policy,
        outcomes=outcomes,
        kelly_terms=kelly_terms,
    )
    return tuple(row.state for row in _observe_current_states(observed))


async def _close_at(f: FinancialRig, *, serial: int, bid: str) -> None:
    f.r.inputs.bids = ((Decimal(bid), Decimal(100)),)
    f.r.inputs.asks = ((max(f.r.inputs.asks[0][0], Decimal(bid) + 1), Decimal(100)),)
    f.r.inputs.publish(new_book=True)
    request = order(f.r.settings.profiles[0], serial=serial, reduce_only=True, side=Side.SELL)
    f.source.declare(request)
    await f.r.venue.submit_order(DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE)
    f.r.inputs.publish()
    await f.r.venue.refresh()
    cut = f.account().capture()
    assert all(engine.quantity == 0 for state in cut.states for engine in state.engines)
    assert any(
        fill.price == Decimal(bid)
        for state in cut.states
        for engine in state.engines
        for fill in engine.fills
        if any(
            row.order_id == fill.order_id and row.request.dispatch_key == request.dispatch_key
            for row in engine.orders
        )
    )


async def _next_day(f: FinancialRig, elapsed_ns: int) -> None:
    target = f.r.clock.now_utc_ns() + elapsed_ns
    while f.r.clock.now_utc_ns() < target:
        old = f.account().capture()
        # Reuse the fixture's original probe/RTT/market/wire producers at each
        # actual injected UTC boundary; no expired correction or age waiver.
        day = advance_to_current_midnight(f)
        f.source.openings = (*f.source.openings, audited_midnight_opening(f, old, day))
        await f.r.venue.refresh()


def test_native_acked_unfilled_entry_never_starts_drawdown_flat_clock(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "observe-working", wallet="20") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            states = _calculation_baselines(f)
            await open_position(f)
            await _close_at(f, serial=2, bid="95")
            states = _calculation_observe(f, states, RiskPolicy())
            assert states[0].scope == RiskScope.aggregate()
            assert states[0].trip(TripKind.DRAWDOWN) is None
            assert states[1].scope.venue is VenueId.BINANCE
            assert states[1].trip(TripKind.DRAWDOWN) is not None
            assert Decimal("0.25") <= states[1].ledger.drawdown < Decimal("0.40")
            assert states[1].trip(TripKind.TOTAL_LOSS) is None
            pending = order(f.r.settings.profiles[0], serial=3, quantity="0.01", price="90")
            f.source.declare(pending)
            f.source.terms[pending.dispatch_key] = PaperIntentFinancial(
                dispatch_key=pending.dispatch_key, is_fast=False, declared_stop=Decimal(85)
            )
            await f.r.venue.submit_order(
                DispatchToken(pending.dispatch_key), pending, deadline_ns=DEADLINE
            )
            cut = f.account().capture()
            assert all(engine.quantity == 0 for state in cut.states for engine in state.engines)
            accepted = next(
                row
                for state in cut.states
                for engine in state.engines
                for row in engine.orders
                if row.request.client_id == pending.client_id
            )
            assert accepted.status is OrderStatus.NEW
            assert accepted.executed_quantity == 0
            assert cut.account.venues[0].pending_entries
            states = _calculation_observe(f, states, RiskPolicy())
            await _next_day(f, DAY_NS)
            states = _calculation_observe(f, states, RiskPolicy())
            assert states[0].trip(TripKind.DRAWDOWN) is None
            trip = states[1].trip(TripKind.DRAWDOWN)
            assert trip is not None
            assert trip.flat_since_ns is None
            assert states[1].ledger.hwm_nav.fraction == 1

    asyncio.run(scenario())


def test_liquidation_review_uses_original_venue_fill_after_trip_and_reopens_reduced(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "liquidation-review", collateral="11.9505") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            aggregate, venue = _calculation_baselines(f)
            await open_position(f)
            held = _trip_liquidation(venue, f.r.clock.now_utc_ns())
            assert not _liquidation_reviewed(held, f.account().capture())
            f.r.inputs.mark = Decimal(80)
            f.r.inputs.bids = ((Decimal(79), Decimal(100)),)
            f.r.inputs.asks = ((Decimal(81), Decimal(100)),)
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            f.restart()
            cut = f.account().capture()
            engine = cut.states[0].engines[0]
            fill = engine.fills[-1]
            assert fill.liquidation
            assert engine.quantity == 0
            assert fill.price == Decimal(90)
            assert _liquidation_reviewed(held, cut)
            assert not _liquidation_reviewed(_trip_liquidation(venue, fill.utc_ns + 1), cut)
            bybit = venue.model_copy(update={"scope": RiskScope.of_venue(VenueId.BYBIT)})
            assert not _liquidation_reviewed(_trip_liquidation(bybit, fill.utc_ns), cut)
            _, recovered = _calculation_observe(f, (aggregate, held), RiskPolicy())
            assert recovered.trip(TripKind.LIQUIDATION) is None
            assert recovered.resume_remaining == 5
            assert recovered.resume_multiplier == Decimal("0.5")

    asyncio.run(scenario())


def test_native_observe_recomputes_aged_velocity_and_resumes_reduced_size(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "observe-velocity", wallet="20") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            states = _calculation_baselines(f)
            await open_position(f)
            await _close_at(f, serial=2, bid="99")
            policy = RiskPolicy()
            states = _calculation_observe(f, states, policy)
            assert states[0].trip(TripKind.LOSS_VELOCITY) is None
            assert states[1].scope.venue is VenueId.BINANCE
            assert states[1].trip(TripKind.LOSS_VELOCITY) is not None
            equity = tuple(state.ledger.equity for state in states)
            await _next_day(f, (policy.loss_cool_s + policy.loss_velocity_window_s) * NS_PER_S)
            states = _calculation_observe(f, states, policy)
            assert tuple(state.ledger.equity for state in states) == equity
            for state in states:
                assert state.status is StateStatus.RESTORED
                assert state.trip(TripKind.LOSS_VELOCITY) is None
                assert state.resume_multiplier == Decimal("0.5")
            assert states[0].resume_remaining == 0
            assert states[1].resume_remaining == 5

    asyncio.run(scenario())


@contextmanager
def _issued_observations() -> Iterator[
    tuple[list[NativePaperRecoveryObservation], list[str], list[int]]
]:
    """Read only the original Source-issued calculation input, without replacing a call."""
    code = prepare_operating_recovery.__code__
    census = PaperRepository._read_native_operating_recovery.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    observed: list[NativePaperRecoveryObservation] = []
    callers: list[str] = []
    reads = [0]

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is census:
            reads[0] += 1
            return
        assert actual is code
        cut = sys._getframe(1).f_locals["cut"]
        assert type(cut) is NativePaperRecoveryCut
        observed.append(cut.observation)
        callers.append(sys._getframe(2).f_code.co_name)

    monitor.use_tool_id(tool, "native-observe-effective-policy")
    monitor.register_callback(tool, monitor.events.PY_START, entered)
    monitor.set_local_events(tool, code, monitor.events.PY_START)
    monitor.set_local_events(tool, census, monitor.events.PY_START)
    try:
        yield observed, callers, reads
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.set_local_events(tool, census, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_actual_source_configured_daily_ten_percent_latches_native_closed_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def capture(inputs: InitialInputs) -> RiskPolicy:
        async with actual_initial_case(inputs, monkeypatch) as case:
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            await case.runtime.restore_startup_risk(deadline_ns=deadline)
            with _issued_observations() as (observations, callers, reads):
                await case.owner.observe_state_async(deadline_ns=deadline)
            assert reads == [1]
            assert callers[0] == "_issue_operating_cut"
            assert set(callers[1:]) == {"operating_state_unit"}
            assert all(row is observations[0] for row in observations)
            assert observations[0].observe_only
            assert observations[0].risk_policy.daily_loss_fraction == Decimal("0.10")
            return observations[0].risk_policy

    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    rows = (
        row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
        row(EXEC_REPORT_WAIT_MS, str(FUNCTIONAL_JOURNAL_WAIT_MS)),
        row(RISK_DAILY_LOSS_FRACTION, '"0.10"'),
    )
    with loopback_rig() as rig, exchange_peer.LoopbackStreams() as streams:
        assert type(rig.clock) is SystemClock
        with _core(tmp_path / "configured", rig.clock, rows) as (settings, store):
            store.open_paper(
                paper_database_settings(
                    Path(settings.bootstrap.paths.data_dir),
                    busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            policy = asyncio.run(capture((rig, streams, settings, store)))

    async def calculation() -> None:
        with financial_rig(tmp_path / "daily-cut", wallet="20") as f:
            await f.r.venue.balances(deadline_ns=DEADLINE)
            states = _calculation_baselines(f)
            await open_position(f)
            await _close_at(f, serial=2, bid="99")
            states = _calculation_observe(f, states, policy)
            selected = next(state for state in states if state.scope.venue is VenueId.BINANCE)
            assert Decimal("0.10") <= selected.day.loss(selected.ledger.nav) < Decimal("0.20")
            assert selected.day.latched
            assert selected.trip(TripKind.DAILY_LOSS) is not None
            request = order(f.r.settings.profiles[0], serial=3)
            f.source.declare(request)
            await f.r.venue.submit_order(
                DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
            )
            f.r.inputs.publish()
            await f.r.venue.refresh()
            opened = f.account().capture().states[0].engines[0]
            assert opened.quantity == 1
            assert opened.fills[-1].price == Decimal(101)
            await _close_at(f, serial=4, bid="101.4")
            states = _calculation_observe(f, states, policy)
            selected = next(state for state in states if state.scope.venue is VenueId.BINANCE)
            assert selected.day.loss(selected.ledger.nav) < Decimal("0.10")
            assert selected.day.realized_net.fraction == Fraction("-1.8012")
            assert selected.day.latched
            assert selected.trip(TripKind.DAILY_LOSS) is not None

    asyncio.run(calculation())
