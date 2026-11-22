"""Real-owner S9 refusal, cancellation and completed-NOT_SENT recovery controls.

The existing native GR1 fixture owns its genuine Source/Runtime/Clock/Writer.
The observation model is calculation DATA.  These cases do not issue a recovery
cut or supply a reconciled BookFacts positive. The canceled-before-TX2 case
uses the original engine's O2 publication; it does not qualify a filled or
protected PRIMARY or acknowledge any venue effect.
"""

import asyncio
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import CodeType
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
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
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.execution.dispatch import send_window
from trader.execution.engine import ExecStatus
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    NativePaperMachineSnapshot,
    NativePaperRiskRepository,
    NativePaperWork,
    decode_paper_root,
    encode_paper_root,
)
from trader.risk.replay_scope import _JOB as _PUBLISH_JOB
from trader.risk.replay_scope import _decode_replayed_context as _scoped_context_replay
from trader.risk.replay_scope import _publish_job_replay_scope
from trader.store.repos.base import RepositoryConflictError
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
    recovery_book_facts,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_ports import PaperSaved
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import RiskState, StateStatus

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
def _observe_startup_route(case: InitialCase, damage: str = "none") -> Iterator[list[str]]:
    """Observe original operations; negative drift never supplies a successful census."""
    source = NativePaperFinancialSource
    codes = {
        source.restore_initial_state.__code__: "INITIAL",
        source.restore_operating_state.__code__: "OPERATING",
    }
    selector = source._read_startup_mode.__code__
    history_code = PaperRepository.native_flat_history.__code__
    root = case.owner._capture_root()
    damaged: list[tuple[object, object]] = []
    calls: list[str] = []
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)

    def entered(code: CodeType, _offset: int) -> None:
        calls.append(codes[code])
        assert len(calls) <= 1, "selection must not retry another recovery mode"

    def returned(code: CodeType, _offset: int, result: object) -> None:
        if code is selector and damage == "root_race":
            assert result == "INITIAL"
            assert case.owner._capture_root() is root
            book = root.books[RiskBook.PAPER]
            # Deliberately stale actual RAM after the complete physical read.
            # The selected original operation must independently reject it.
            case.owner._root = replace(
                root, books={RiskBook.PAPER: replace(book, revision=book.revision + 1)}
            )
        if code is history_code and damage == "missing_risk" and not damaged:
            assert type(result) is _NativeFlatHistory
            risk = result.risk
            assert risk is not None
            damaged.append((result, risk))
            object.__setattr__(result, "risk", None)

    monitor.use_tool_id(tool, "paper-startup-original-route")
    monitor.register_callback(tool, monitor.events.PY_START, entered)
    monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    for code in codes:
        monitor.set_local_events(tool, code, monitor.events.PY_START)
    for code in (selector, history_code):
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
    try:
        yield calls
    finally:
        for code in (*codes, selector, history_code):
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        if damage == "root_race":
            case.owner._root = root
        for history, risk in damaged:
            object.__setattr__(history, "risk", risk)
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


@pytest.mark.parametrize("damage", ["missing_risk", "root_race"])
def test_startup_selector_rejects_incomplete_census_and_post_selection_race_without_fallback(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            expected = (
                "PAPER_NATIVE_FLAT_ORIGINAL_CURRENT_READ_REQUIRED"
                if damage == "missing_risk"
                else "PAPER_INITIAL_STATE_PRISTINE_CURRENT_DAY_REQUIRED"
            )
            with (
                _observe_startup_route(case, damage) as calls,
                pytest.raises(
                    (RepositoryConflictError, NativePaperFinancialUnavailableError),
                    match="^" + expected + "$",
                ),
            ):
                await case.runtime.restore_startup_risk(deadline_ns=deadline)
            assert calls == ([] if damage == "missing_risk" else ["INITIAL"])
            assert case.owner._capture_root() is root
            assert case.owner.machine_snapshot() is machine
            assert await physical_census(case) == before
            binding = case.financial._origin.bound[0]
            assert binding.task is None
            assert not binding.operating_pending
            assert not binding.initial_cuts
            assert not binding.operating_cuts
            assert not case.owner._works
            assert not case.paper._native_commits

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
            return await _actual_completed_s9(active.case, key)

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


_COLD_RECOVERY_ORIGIN = r"""
import sys
from trader.recon import recovery

mode = sys.argv[1]
original = recovery.restore_book
old_tuple = recovery._NATIVE_PAPER_RESTORE_ORIGINALS
old_holder = recovery._NATIVE_PAPER_RECOVERY_MATH_COMPLETION
old_kind = recovery._PAPER_RECOVERY_MATH_KIND
count = [0]
_recovery_donated_count = count
recovery._recovery_donated_count = count

def donor(*args, **kwargs):
    _recovery_donated_count[0] += 1
    raise AssertionError("donated recovery math executed")

target = recovery.day_start_equity
old_code = target.__code__
old_slot = vars(recovery.BookFacts)["equity_now"]
try:
    if mode == "tuple_and_restore":
        recovery.restore_book = donor
        recovery._NATIVE_PAPER_RESTORE_ORIGINALS = (
            recovery.BookFacts, donor, tuple(vars(recovery.BookFacts).items()),
            donor.__code__, tuple((name, donor.__globals__[name])
                for name in donor.__code__.co_names if name in donor.__globals__),
        )
    elif mode == "helper_code":
        target.__code__ = donor.__code__
    elif mode == "facts_property":
        recovery.BookFacts.equity_now = property(lambda self: donor())
    elif mode == "kind_export":
        class ForeignKind:
            check = staticmethod(donor)
        recovery._PAPER_RECOVERY_MATH_KIND = ForeignKind
    elif mode == "copied_holder":
        recovery._NATIVE_PAPER_RECOVERY_MATH_COMPLETION = object.__new__(old_kind)
    else:
        raise AssertionError(mode)
    from trader.sys.service import paper_recovery as consumer
    try:
        consumer._original_recovery_math()
    except (ValueError, consumer.NativePaperRecoveryUnavailableError) as error:
        expected = {
            "kind_export": "PAPER_RECOVERY_MATH_ORIGINAL_COMPLETION_REQUIRED",
            "copied_holder": "PAPER_RECOVERY_MATH_UNISSUED_COMPLETION",
        }.get(mode, "PAPER_RECOVERY_MATH_DEFINING_ORIGINALS_CHANGED")
        assert str(error) == expected, str(error)
    else:
        raise AssertionError("donated native recovery origin accepted")
    assert count == [0]
finally:
    recovery.restore_book = original
    recovery._NATIVE_PAPER_RESTORE_ORIGINALS = old_tuple
    recovery._NATIVE_PAPER_RECOVERY_MATH_COMPLETION = old_holder
    recovery._PAPER_RECOVERY_MATH_KIND = old_kind
    target.__code__ = old_code
    recovery.BookFacts.equity_now = old_slot
    del recovery._recovery_donated_count

if mode in {"kind_export", "copied_holder"}:
    # The poisoned consumer keeps its poisoned import; it must not rebase it.
    # A fresh consumer of the restored actual defining module is healthy.
    import importlib
    consumer = importlib.reload(consumer)
facts, restore = consumer._original_recovery_math()
assert facts is recovery.BookFacts
assert restore is original
assert count == [0]
print("PAPER_RECOVERY_MATH_ORIGIN_OK", mode)
"""


@pytest.mark.parametrize(
    "mutation",
    ["tuple_and_restore", "helper_code", "facts_property", "kind_export", "copied_holder"],
)
def test_native_recovery_math_defining_completion_before_first_consumer(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_RECOVERY_ORIGIN, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_RECOVERY_MATH_ORIGIN_OK {mutation}" in result.stdout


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


_COLD_OPERATING_EXECUTION_ORIGIN = r"""
import sys
from trader import risk
from trader.risk.memory_store import InvalidCommit

mode = sys.argv[1]
assert 'trader.risk.native_paper' not in sys.modules
assert 'trader.risk.paper_prepared' not in sys.modules

if mode == 'early':
    try:
        risk._declare_native_operating_execution_origin()
    except RuntimeError as error:
        assert str(error) == 'PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED', str(error)
    else:
        raise AssertionError('early native origin issued')

from trader.risk import native_paper as native
assert 'trader.risk.paper_prepared' not in sys.modules
if mode in {'foreign', 'duplicate'}:
    try:
        if mode == 'foreign':
            risk._declare_native_operating_execution_origin()
        else:
            # A second real-module EOF-shaped call still cannot reissue origin.
            exec(compile(
                "sys.modules['trader.risk']._declare_native_operating_execution_origin()",
                native.__file__, 'exec'), vars(native))
    except RuntimeError as error:
        assert str(error) == 'PAPER_OPERATING_EXECUTION_DEFINING_EOF_REQUIRED', str(error)
    else:
        raise AssertionError('native origin reissued')
elif mode != 'early':
    raise AssertionError(mode)

from trader.risk import paper_prepared as restored
from trader.sys.service import paper_runtime as runtime
kind, capture, storage, check = native._require_native_paper_system_execution(
    native._NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, '_operating_runtime_operations'
)()
assert kind is restored._RuntimeMetadata
assert capture is restored._runtime_capture
assert storage is restored._runtime_storage
assert check is vars(kind)['check']
assert type(runtime._NATIVE_PAPER_PREPARATION_METADATA) is kind
print('PAPER_OPERATING_EXECUTION_ORIGIN_OK', mode)
"""


@pytest.mark.parametrize(
    "mutation",
    # The four donor modes (check/require alias and Code) are retired with the census they
    # probed (SIMPLIFY-SELF-TAMPER-FENCES-20261119, W2-S08).
    ["early", "foreign", "duplicate"],
)
def test_operating_execution_origin_before_first_preparation_import(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_OPERATING_EXECUTION_ORIGIN, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_OPERATING_EXECUTION_ORIGIN_OK {mutation}" in result.stdout


_COLD_OPERATING_CAPTURE = r"""
import sys
from dataclasses import replace
from trader.store.repos import paper as store
from trader.sys.service import paper_recovery as recovery
from trader.risk.native_paper import _economic_backend_originals, _native_paper_issuer
from trader.risk.memory_store import InvalidCommit
from trader.store.repos.base import RepositoryError

mode = sys.argv[1]
calls = []
original_completion = recovery._NATIVE_OPERATING_RECOVERY_COMPLETION
original_kind = recovery.NativePaperRecoveryCut
original_init = vars(original_kind)['__init__']
original_observation = vars(recovery.NativePaperRecoveryObservation)['history']
original_hash = vars(original_kind).get('__hash__')
original_prepare = recovery.prepare_operating_recovery
original_prepare_code = original_prepare.__code__
original_guard = store._NATIVE_OPERATING_RECOVERY_CANONICAL
original_ops_prepare = original_completion.prepare

def donor(*args, **kwargs):
    calls.append('executed')
    raise AssertionError('donated operating capture executed')

def checked():
    _economic_backend_originals()
    issuer = _native_paper_issuer()
    issuer.canonical(current=False)
    operation = next(fn for name, fn, code, scope, bound in issuer.economic
        if name == '_NATIVE_OPERATING_RECOVERY_CANONICAL' and not bound)
    return operation(recovery._NATIVE_OPERATING_RECOVERY_COMPLETION)

try:
    if mode == 'cut_kind':
        class Foreign:
            __init__ = donor
        recovery.NativePaperRecoveryCut = Foreign
    elif mode == 'cut_constructor':
        original_kind.__init__ = donor
    elif mode == 'observation_slot':
        recovery.NativePaperRecoveryObservation.history = property(donor)
    elif mode == 'cut_hash':
        original_kind.__hash__ = donor
    elif mode == 'prepare_code':
        original_prepare.__code__ = donor.__code__
    elif mode == 'completion_copy':
        recovery._NATIVE_OPERATING_RECOVERY_COMPLETION = replace(original_completion)
    elif mode == 'completion_pair':
        recovery._NATIVE_OPERATING_RECOVERY_COMPLETION = replace(original_completion, check=donor)
    elif mode == 'operations_field':
        object.__setattr__(original_completion, 'prepare', donor)
    elif mode == 'store_guard_alias':
        store._NATIVE_OPERATING_RECOVERY_CANONICAL = donor
    else:
        raise AssertionError(mode)
    # Source is a later consumer. Its import must not redefine the original
    # module/ctor/Code/slot or turn paired counterfeit exports into an origin.
    from trader.sys.service import paper_financial_source
    try:
        checked()
    except InvalidCommit as error:
        assert str(error) == 'native PAPER original economic operation changed', str(error)
        assert mode == 'store_guard_alias'
    except RepositoryError as error:
        assert str(error) == 'PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED', str(error)
        assert mode != 'store_guard_alias'
    else:
        raise AssertionError('donated operating capture was accepted')
    assert calls == []
finally:
    recovery.NativePaperRecoveryCut = original_kind
    original_kind.__init__ = original_init
    recovery.NativePaperRecoveryObservation.history = original_observation
    if original_hash is None:
        if '__hash__' in vars(original_kind):
            del original_kind.__hash__
    else:
        original_kind.__hash__ = original_hash
    original_prepare.__code__ = original_prepare_code
    recovery._NATIVE_OPERATING_RECOVERY_COMPLETION = original_completion
    object.__setattr__(original_completion, 'prepare', original_ops_prepare)
    store._NATIVE_OPERATING_RECOVERY_CANONICAL = original_guard

restored = checked()
assert restored is original_completion
assert restored.cut is original_kind
assert restored.prepare is original_prepare
assert calls == []
print('PAPER_OPERATING_CAPTURE_ORIGINAL_OK', mode)
"""


@pytest.mark.parametrize(
    "mutation",
    [
        "cut_kind",
        "cut_constructor",
        "observation_slot",
        "cut_hash",
        "prepare_code",
        "completion_copy",
        "completion_pair",
        "operations_field",
        "store_guard_alias",
    ],
)
def test_operating_capture_defining_origin_before_source_consumer(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_OPERATING_CAPTURE, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_OPERATING_CAPTURE_ORIGINAL_OK {mutation}" in result.stdout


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


@pytest.mark.parametrize("changed_descriptor", [False, True])
def test_actual_source_refuses_unissued_recovery_before_donated_fields(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, changed_descriptor: bool
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            forged = object.__new__(NativePaperRecoveryCut)
            calls: list[None] = []

            def donated(_: object) -> object:
                calls.append(None)
                raise AssertionError("unissued recovery field executed")

            expected = (
                "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                if changed_descriptor
                else "PAPER_RECOVERY_ISSUED_CUT_REQUIRED"
            )
            with monkeypatch.context() as patch:
                if changed_descriptor:
                    patch.setattr(NativePaperRecoveryCut, "observation", property(donated))
                # None is a deliberate unissued-work negative; it never grants
                # a native operation. The original Source must refuse this cut
                # BEFORE its fields, Work getters or any publication callback.
                with pytest.raises(
                    NativePaperFinancialUnavailableError, match="^" + expected + "$"
                ):
                    await case.paper.owner.run(
                        lambda writer: case.financial.operating_state_unit(
                            forged, cast("NativePaperWork", None), writer
                        )
                    )
            assert calls == []
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())


_COLD_OPERATING_RUNTIME = r"""
import sys
from trader.risk import native_paper as native
from trader.risk.memory_store import InvalidCommit

mode = sys.argv[1]
calls = []

def require(name):
    return native._require_native_paper_system_execution(
        native._NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, name
    )

if mode == 'early':
    assert 'trader.risk.paper_prepared' not in sys.modules
    try:
        require('_declare_operating_preparation')()
    except InvalidCommit as error:
        assert str(error) == 'PAPER_OPERATING_PREPARATION_DEFINING_EOF_REQUIRED'
    else:
        raise AssertionError('early completion issued')

from trader.risk import paper_prepared as prepared
from trader.sys.service import paper_runtime as runtime
originals = require('_operating_runtime_operations')()
metadata = runtime._NATIVE_PAPER_PREPARATION_METADATA
completion = prepared._NATIVE_OPERATING_PREPARATION_COMPLETION
capture = prepared._runtime_capture
storage = prepared._runtime_storage
storage_code = storage.__code__
runtime_slot = vars(prepared._RuntimeMetadata)['runtime']
runtime_surface = metadata.runtime
original_cls = runtime_surface.cls
prepared._OPERATING_TEST_CALLS = calls

def donor(*args, **kwargs):
    _OPERATING_TEST_CALLS.append('executed')
    raise AssertionError('donated runtime metadata executed')

class Foreign:
    @property
    def __mro__(self):
        calls.append('getter')
        raise AssertionError('donated MRO getter executed')

    @property
    def check(self):
        calls.append('getter')
        raise AssertionError('donated surface getter executed')

try:
    if mode == 'foreign':
        operation = lambda: require('_declare_operating_runtime')()
        expected = 'PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED'
    elif mode == 'duplicate':
        # Even real module globals/filename cannot issue the completed origin twice.
        operation = lambda: exec(compile(
            '_require_native_paper_system_execution('
            '_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_declare_operating_runtime")()',
            runtime.__file__, 'exec'), vars(runtime))
        expected = 'PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED'
    elif mode == 'joint_alias':
        prepared._runtime_capture = donor
        prepared._NATIVE_OPERATING_PREPARATION_COMPLETION = object()
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED'
    elif mode == 'function_code':
        storage.__code__ = donor.__code__
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED'
    elif mode == 'metadata_slot':
        prepared._RuntimeMetadata.runtime = property(donor)
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED'
    elif mode == 'metadata_member':
        object.__setattr__(metadata, 'runtime', Foreign())
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_RUNTIME_METADATA_CHANGED'
    elif mode == 'surface_member':
        object.__setattr__(runtime_surface, 'cls', Foreign())
        operation = lambda: require('_operating_runtime_operations')()
        expected = 'PAPER_OPERATING_RUNTIME_METADATA_CHANGED'
    elif mode == 'early':
        operation = lambda: require('_operating_runtime_operations')()
        expected = None
    else:
        raise AssertionError(mode)
    if expected is None:
        assert operation() == originals
    else:
        try:
            operation()
        except InvalidCommit as error:
            assert str(error) == expected, str(error)
        else:
            raise AssertionError('changed runtime completion accepted')
    assert calls == []
finally:
    prepared._runtime_capture = capture
    prepared._NATIVE_OPERATING_PREPARATION_COMPLETION = completion
    storage.__code__ = storage_code
    prepared._RuntimeMetadata.runtime = runtime_slot
    object.__setattr__(metadata, 'runtime', runtime_surface)
    object.__setattr__(runtime_surface, 'cls', original_cls)
    del prepared._OPERATING_TEST_CALLS

assert require('_operating_runtime_operations')() == originals
assert calls == []
print('PAPER_OPERATING_RUNTIME_ORIGINAL_OK', mode)
"""


@pytest.mark.parametrize(
    "mutation",
    [
        "early",
        "foreign",
        "duplicate",
        "joint_alias",
        "function_code",
        "metadata_slot",
        "metadata_member",
        "surface_member",
    ],
)
def test_operating_runtime_defining_completion_before_callbacks(mutation: str) -> None:
    project = Path(__file__).resolve().parents[3]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(project / "src")
    result = run_bounded(
        [sys.executable, "-c", _COLD_OPERATING_RUNTIME, mutation],
        cwd=project,
        env=environment,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PAPER_OPERATING_RUNTIME_ORIGINAL_OK {mutation}" in result.stdout


@pytest.mark.parametrize("mutation", ["copied_runtime", "instance_shadow"])
def test_actual_operating_runtime_requires_original_constructor_before_callback(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            calls: list[None] = []

            def donor() -> None:
                calls.append(None)
                raise AssertionError("unissued runtime callback executed")

            target = case.runtime
            if mutation == "copied_runtime":
                target = object.__new__(type(case.runtime))
                vars(target).update(vars(case.runtime))
                expected = "PAPER_RUNTIME_ORIGINAL_STORE_RESULT_REQUIRED"
            else:
                assert "_current" not in vars(target)
                vars(target)["_current"] = donor
                expected = "PAPER_PREPARATION_RUNTIME_METHOD_SHADOW_REFUSED"
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            try:
                with pytest.raises((RuntimeError, InvalidCommit), match="^" + expected + "$"):
                    await type(case.runtime).restore_operating_risk(target, deadline_ns=deadline)
            finally:
                if mutation == "instance_shadow":
                    vars(target).pop("_current")
                else:
                    vars(target).clear()
            assert calls == []
            assert await physical_census(case) == before
            assert not case.owner._works
            assert not case.paper._native_commits

    asyncio.run(scenario())
