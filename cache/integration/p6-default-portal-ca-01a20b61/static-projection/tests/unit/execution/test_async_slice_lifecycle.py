"""Real STEP/share and SimExchange paths with controlled asynchronous DATA owners.

These are SIMULATION delegation tests. They preserve LedgerSlices' original arithmetic;
they neither mint native PAPER custody nor qualify a production financial publication.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal, cast

import pytest

from tests.unit.execution import test_execution_tools as cases
from tests.unit.execution.e11_support import CrashJournal, Uncertainty
from tests.unit.execution.test_async_native_publication import reached
from trader.execution import tools
from trader.execution.engine import ExecJournal, ExecStatus
from trader.risk.slices import LedgerSlices
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.execution.engine import ExecEngine
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_reservations import ScheduleView
    from trader_domain.risk_verdict import ApprovedOrderIntent


class AsyncLedger(LedgerSlices):
    """The ORIGINAL SIM ledger math behind deliberate waits, never a native issuer."""

    def controls(self) -> None:
        self.opened = asyncio.Event()
        self.allow_open = asyncio.Event()
        self.committing = asyncio.Event()
        self.allow_commit = asyncio.Event()
        self.ending = asyncio.Event()
        self.allow_end = asyncio.Event()
        self.calls: list[tuple[str, DispatchKey | str, int | None]] = []

    def open(self, first: DispatchRecord) -> RiskCode | None:
        raise AssertionError(f"Sync schedule open: {first.key}")

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        raise AssertionError(f"Sync schedule commit: {record.key}")

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        raise AssertionError(f"Sync schedule release: {record.key} {filled}")

    def end(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        raise AssertionError(f"Sync schedule END: {book} {intent_id}")

    async def open_async(self, first: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        self.calls.append(("open", first.key, deadline_ns))
        self.opened.set()
        await self.allow_open.wait()
        return super().open(first)

    async def commit_async(self, record: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        self.calls.append(("commit", record.key, deadline_ns))
        self.committing.set()
        await self.allow_commit.wait()
        return super().commit(record)

    async def release_async(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        self.calls.append(("release", record.key, None))
        return super().release(record, filled)

    async def end_async(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        self.calls.append(("end", intent_id, None))
        self.ending.set()
        await self.allow_end.wait()
        return super().end(book, intent_id)


class AsyncTwap(cases.Twap):
    def runner(self, tool_rig: cases.ToolRig, journal: CrashJournal) -> cases.Runner:
        assert tool_rig.repository is not None
        ledger = AsyncLedger(tool_rig.repository, journal)
        ledger.controls()
        ledger.allow_commit.set()
        self.ledger = ledger
        self.built = cases.Runner(
            clock=tool_rig.clock,
            journal=cast("ExecJournal", journal),
            gate=self.gate,
            control=self.control,
            waiter=cases.Clocked(tool_rig.clock),
            fills=tools.QueryFills(tool_rig.venue, tool_rig.clock),
            protection=self.cover,
            depth=self.depth,
            admission=ledger,
            config=cases.CONFIG,
        )
        return self.built


def test_async_share_validation_precedes_owner_and_keeps_original_hold_math() -> None:
    approved, rows = cases.slice_rows(1731)
    repository = cases.native(cases.reservation_ledger(approved))
    cases.bind_entry(repository, rows[0])
    stored = cases.Rows()
    port = AsyncLedger(repository, stored)
    port.controls()
    held = tools.SliceReservation(approved=approved, first=rows[0], port=port)

    async def run() -> None:
        opening = asyncio.create_task(held.open_async(deadline_ns=123456))
        await reached(port.opened)
        assert port.schedule(approved.book, approved.intent_id) is None
        assert not opening.done()
        port.allow_open.set()
        assert await opening is None
        assert held.outstanding() == rows[0].quantity
        committing = asyncio.create_task(held.commit_async(rows[1], deadline_ns=234567))
        await reached(port.committing)
        assert stored.reserved == []
        assert not committing.done()
        port.allow_commit.set()
        assert await committing is None
        before = repository.read(approved.book)
        count = len(port.calls)
        too_large = replace(rows[2], quantity=approved.quantity + Decimal(1))
        assert await held.commit_async(too_large, deadline_ns=345678) is RiskCode.CALC_FAILURE
        assert len(port.calls) == count
        assert repository.read(approved.book) == before
        assert await held.release_async(rows[1], Decimal(0)) is None
        assert held.outstanding() == rows[0].quantity
        ending = asyncio.create_task(held.end_async())
        await reached(port.ending)
        assert not ending.done()
        port.allow_end.set()
        assert await ending is None
        assert port.calls == [
            ("open", rows[0].key, 123456),
            ("commit", rows[1].key, 234567),
            ("release", rows[1].key, None),
            ("end", approved.intent_id, None),
        ]
        assert stored.reserved == [rows[1].key]

    asyncio.run(run())


def test_public_engine_waits_for_slice_open_and_end_without_duplicate_send() -> None:
    current = cases.rig()
    twap = AsyncTwap()
    intent, answer = cases.answered(1732)
    engine = current.engine(intent, answer, twap=twap)
    assert isinstance(twap.ledger, AsyncLedger)
    ledger = twap.ledger
    deadline = current.clock.monotonic_ns() + cases.HANDOFF

    async def run() -> None:
        task = asyncio.create_task(engine.submit(intent, deadline_ns=deadline))
        await reached(ledger.opened)
        assert current.submits() == []
        assert not task.done()
        ledger.allow_open.set()
        await reached(ledger.ending)
        assert not task.done()
        sent = tuple(current.submits())
        assert len(sent) > 1
        assert len(set(sent)) == len(sent)
        ledger.allow_end.set()
        report = await task
        assert report.status is ExecStatus.RECORDED
        assert tuple(current.submits()) == sent
        assert ledger.calls[0][2] == deadline
        assert [x for x in ledger.calls if x[0] == "end"] == [("end", intent.intent_id, None)]
        assert sum(x[0] == "commit" for x in ledger.calls) == len(sent) - 1
        assert sum(x[0] == "release" for x in ledger.calls) == len(sent)

    asyncio.run(run())


def test_partial_async_slice_owner_refuses_before_any_open() -> None:
    approved, rows = cases.slice_rows(1733)
    repository = cases.native(cases.reservation_ledger(approved))

    class Partial(LedgerSlices):
        async def open_async(self, first: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
            raise AssertionError(f"Incomplete schedule owner: {first.key} {deadline_ns}")

    with pytest.raises(tools.ToolError, match="E14_COMPLETE_ASYNC_SLICE_LEDGER_REQUIRED"):
        tools.SliceReservation(
            approved=approved, first=rows[0], port=Partial(repository, cases.Rows())
        )


@pytest.mark.parametrize("boundary", ["open", "commit"])
def test_slice_only_clock_drift_after_publication_never_hands_off_that_slice(
    monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    current = cases.rig()
    twap = AsyncTwap()
    intent, answer = cases.answered(1738)
    engine = current.engine(intent, answer, twap=twap)
    uncertainty = Uncertainty()
    monkeypatch.setattr(engine, "_uncertainty", uncertainty)
    assert isinstance(twap.ledger, AsyncLedger)
    ledger = twap.ledger
    ledger.allow_commit.clear()
    ledger.allow_end.set()
    deadline = current.clock.monotonic_ns() + cases.HANDOFF

    async def run() -> None:
        task = asyncio.create_task(engine.submit(intent, deadline_ns=deadline))
        if boundary == "commit":
            ledger.allow_open.set()
            await reached(ledger.committing)
        else:
            await reached(ledger.opened)
        sent = tuple(current.submits())
        assert len(sent) == (1 if boundary == "commit" else 0)
        uncertainty.value = 501 * NS_PER_MS
        ledger.allow_open.set()
        ledger.allow_commit.set()
        report = await task
        assert report.code is RiskCode.CLOCK_SKEW
        assert tuple(current.submits()) == sent
        rejected = [
            record
            for key, record in current.sink.records.items()
            if current.sink.states[key] == "NOT_SENT"
        ]
        assert len(rejected) == 1
        assert rejected[0].client_id not in sent

    asyncio.run(run())


class _EndControlCrash(BaseException):
    """MODEL process interrupt; it is consumed inside the test coroutine."""


class _ControlledRunGate(cases.Gate):
    """Original TWAP recheck reaches this DATA fault only after real slice 0."""

    def __init__(self, failure: BaseException | None) -> None:
        super().__init__()
        self.failure = failure
        self.entered = asyncio.Event()
        self.allow = asyncio.Event()
        self.tasks: list[asyncio.Task[object] | None] = []
        self.cancelled: asyncio.CancelledError | None = None

    async def recheck(self, approved: "ApprovedOrderIntent") -> "ApprovedOrderIntent | RiskCode":
        answer = await super().recheck(approved)
        self.tasks.append(asyncio.current_task())
        if self.failure is not None:
            raise self.failure
        self.entered.set()
        try:
            await self.allow.wait()
        except asyncio.CancelledError as error:
            self.cancelled = error
            raise
        return answer


class _ObservedEndWait(asyncio.Event):
    """The ORIGINAL AsyncLedger END awaits this DATA gate on its caller Task."""

    def __init__(
        self, failure: BaseException | None, capture: "Callable[[], ScheduleView | None]"
    ) -> None:
        super().__init__()
        self.failure = failure
        self.capture = capture
        self.tasks: list[asyncio.Task[object] | None] = []
        self.cancelled: asyncio.CancelledError | None = None
        self.before: ScheduleView | None = None

    async def wait(self) -> Literal[True]:
        self.tasks.append(asyncio.current_task())
        self.before = self.capture()
        if self.failure is not None:
            raise self.failure
        try:
            return await super().wait()
        except asyncio.CancelledError as error:
            self.cancelled = error
            raise


def _model_end_error(kind: str, primary: BaseException) -> BaseException:
    if kind == "error":
        return RuntimeError("MODEL_END_FAILURE")
    if kind == "cancel":
        return asyncio.CancelledError("MODEL_END_CANCELLATION")
    if kind == "system_exit":
        return SystemExit(23)
    if kind == "keyboard_interrupt":
        return KeyboardInterrupt("MODEL_END_INTERRUPT")
    if kind == "custom_crash":
        return _EndControlCrash("MODEL_END_CRASH")
    if kind == "same_primary":
        failure = primary
    else:
        assert kind == "group"
        failure = BaseExceptionGroup(
            "MODEL_END_GROUP", [RuntimeError("MODEL_CHILD"), _EndControlCrash("MODEL_CRASH_CHILD")]
        )
    return failure


type _OriginalEndCase = tuple[
    cases.ToolRig, ExecEngine, AsyncLedger, TradeIntent, _ControlledRunGate, _ObservedEndWait
]


def _original_end_fault_case(
    primary: BaseException | None, cleanup: BaseException | None
) -> _OriginalEndCase:
    current = cases.rig()
    gate = _ControlledRunGate(primary)
    twap = AsyncTwap(gate=gate)
    intent, answer = cases.answered(1741)
    engine = current.engine(intent, answer, twap=twap)
    assert isinstance(twap.ledger, AsyncLedger)
    ledger = twap.ledger
    ending = _ObservedEndWait(cleanup, lambda: ledger.schedule(intent.book, intent.intent_id))
    ledger.allow_end = ending
    ledger.allow_open.set()
    return current, engine, ledger, intent, gate, ending


def _assert_original_fault_hold(
    current: cases.ToolRig,
    engine: "ExecEngine",
    ledger: AsyncLedger,
    intent: "TradeIntent",
    ending: _ObservedEndWait,
    *,
    ended: bool,
    end_calls: int,
) -> None:
    submitted = current.submits()
    assert len(submitted) == 1
    assert type(submitted[0]) is str
    assert engine._reservations == {}
    assert sum(row[0] == "open" for row in ledger.calls) == 1
    assert [row for row in ledger.calls if row[0] == "end"] == [
        ("end", intent.intent_id, None)
    ] * end_calls
    schedule = ledger.schedule(intent.book, intent.intent_id)
    assert schedule is not None
    assert schedule.ended is ended
    if not ended:
        assert schedule.held > 0
        if end_calls:
            assert schedule == ending.before


@pytest.mark.parametrize("primary_kind", ["error", "cancel"])
@pytest.mark.parametrize(
    "fault_kind",
    [
        "error",
        "cancel",
        "system_exit",
        "keyboard_interrupt",
        "custom_crash",
        "group",
        "same_primary",
    ],
)
def test_original_async_end_keeps_exact_primary_and_all_cleanup_causes(
    primary_kind: str, fault_kind: str
) -> None:
    """MODEL faults on genuine SIM delegation, never native PAPER receipt authority."""
    primary = (
        RuntimeError("MODEL_RUN_FAILURE")
        if primary_kind == "error"
        else asyncio.CancelledError("MODEL_RUN_CANCELLATION")
    )
    cleanup = _model_end_error(fault_kind, primary)
    current, engine, ledger, intent, gate, ending = _original_end_fault_case(primary, cleanup)
    deadline = current.clock.monotonic_ns() + cases.HANDOFF

    async def run() -> None:
        own_task = asyncio.current_task()
        # Catch all fault DATA before a SystemExit/KeyboardInterrupt can reach Task.__step__.
        with pytest.raises(BaseException, match="MODEL_RUN") as caught:
            await engine.submit(intent, deadline_ns=deadline)
        assert caught.value is primary
        assert caught.value.__cause__ is cleanup
        assert caught.value.__notes__ == [
            "Native TWAP END observation remains unresolved: " + type(cleanup).__name__
        ]
        assert gate.tasks == [own_task]
        assert ending.tasks == [own_task]
        assert own_task is not None

    asyncio.run(run())
    _assert_original_fault_hold(current, engine, ledger, intent, ending, ended=False, end_calls=1)


@pytest.mark.parametrize("primary_kind", ["error", "cancel"])
def test_original_async_end_success_preserves_the_run_failure_without_cleanup_cause(
    primary_kind: str,
) -> None:
    """An actual successful original END releases the unsent MODEL remainder exactly once."""
    primary = (
        RuntimeError("MODEL_RUN_FAILURE")
        if primary_kind == "error"
        else asyncio.CancelledError("MODEL_RUN_CANCELLATION")
    )
    current, engine, ledger, intent, gate, ending = _original_end_fault_case(primary, None)
    ending.set()
    deadline = current.clock.monotonic_ns() + cases.HANDOFF

    async def run() -> None:
        own_task = asyncio.current_task()
        with pytest.raises(BaseException, match="MODEL_RUN") as caught:
            await engine.submit(intent, deadline_ns=deadline)
        assert caught.value is primary
        assert caught.value.__cause__ is None
        assert getattr(caught.value, "__notes__", []) == []
        assert gate.tasks == [own_task]
        assert ending.tasks == [own_task]

    asyncio.run(run())
    _assert_original_fault_hold(current, engine, ledger, intent, ending, ended=True, end_calls=1)


@pytest.mark.parametrize(
    "fault_kind", ["system_exit", "keyboard_interrupt", "custom_crash", "group"]
)
def test_original_run_crash_keeps_restart_debt_without_broadening_end_cleanup(
    fault_kind: str,
) -> None:
    """The existing outer class set excludes process crashes: restart owns their END."""
    primary = _model_end_error(fault_kind, RuntimeError("UNUSED_MODEL_PRIMARY"))
    current, engine, ledger, intent, gate, ending = _original_end_fault_case(primary, None)
    deadline = current.clock.monotonic_ns() + cases.HANDOFF

    async def run() -> None:
        with pytest.raises(BaseException, match=r"(?:MODEL|^23$)") as caught:
            await engine.submit(intent, deadline_ns=deadline)
        assert caught.value is primary
        assert caught.value.__cause__ is None
        assert gate.tasks == [asyncio.current_task()]
        assert ending.tasks == []
        assert not ledger.ending.is_set()

    asyncio.run(run())
    _assert_original_fault_hold(current, engine, ledger, intent, ending, ended=False, end_calls=0)


def test_original_repeated_task_cancellation_keeps_first_and_exact_end_interrupt() -> None:
    """Both cancellations hit original awaited boundaries; fatal DATA stay inside worker."""
    current, engine, ledger, intent, gate, ending = _original_end_fault_case(None, None)
    deadline = current.clock.monotonic_ns() + cases.HANDOFF

    async def subject() -> None:
        with pytest.raises(BaseException, match="MODEL_FIRST_CANCELLATION") as caught:
            await engine.submit(intent, deadline_ns=deadline)
        assert gate.cancelled is not None
        assert ending.cancelled is not None
        assert caught.value is gate.cancelled
        assert caught.value.__cause__ is ending.cancelled
        assert caught.value is not ending.cancelled
        assert caught.value.__notes__ == [
            "Native TWAP END observation remains unresolved: CancelledError"
        ]
        assert gate.tasks == [asyncio.current_task()]
        assert ending.tasks == [asyncio.current_task()]

    async def run() -> None:
        task = asyncio.create_task(subject())
        await reached(gate.entered)
        assert task.cancel("MODEL_FIRST_CANCELLATION")
        await reached(ledger.ending)
        assert task.cancel("MODEL_SECOND_CANCELLATION")
        await task
        assert task.cancelling() == 2
        assert not task.cancelled()

    asyncio.run(run())
    _assert_original_fault_hold(current, engine, ledger, intent, ending, ended=False, end_calls=1)


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    riskcode_calc_failure: str = RiskCode.CALC_FAILURE
    assert riskcode_calc_failure == "RISK.CALC_FAILURE"
    riskcode_clock_skew: str = RiskCode.CLOCK_SKEW
    assert riskcode_clock_skew == "NTC.CLOCK_SKEW"
