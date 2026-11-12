"""PM-8/PP-8: the send order of a CLOSE and the cancel of a working entry, against a strict port.

OP16 says "Each intent carries state_ver; a stale one is refused" and makes the manager "the ONLY
submitter of management intents". ``_StrictVenue`` is an in-test ManagementExecutionPort double
that refuses (REJECTED, no write) every request whose ``state_ver`` is not the version of the
journalled record: the ManagementJournal port is implemented by the existing P5 store, so the
intake checks the request against that same record. It keeps an idempotent book of written ids,
one position and one working entry order. The goldens drive the real ``PositionManager`` with the
clock, journal and risk doubles of ``test_manager_runtime`` (reused read-only):

* ``handle``: a CLOSE that fills completely closes the record and bumps its version; the cancel
  decided with it is re-prepared at that version and sent, never sent stale (the handle before
  this fix submitted it as decided: the strict port refuses it and the entry order stays working
  with nothing managing it, the mutant ``_StaleCancelSent``);
* ``recover``: a cancel submit that keeps raising never holds back the re-prepared CLOSE (PP-8);
* no intent id reaches the venue twice across a lost reply in ``handle`` and in ``recover``.

Each golden is a plain function run against an in-test mutant that turns it RED (lesson 81).
Nothing here is a SimExchange, a P5 intake or native evidence. All numbers are SYNTHETIC.
"""

import asyncio
from collections import Counter
from collections.abc import Coroutine, Sequence
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.position.support import FILL_NS, HOLD_NS
from tests.unit.position.test_manager_recover import (
    EXITS,
    SHORTER_NS,
    Unsent,
    _commands,
    _first_holding,
    _ids,
    _TransportError,
)
from tests.unit.position.test_manager_runtime import (
    INTERVAL_NS,
    _Clock,
    _event,
    _Journal,
    _Risk,
    _trade,
)
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionProgress,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain.manage_vocab import ManageAction
from trader_domain.risk_intent import IntentAction
from trader_domain.risk_ports import GateAnswer

D = Decimal
TIGHTEN_STOP = ManageAction.TIGHTEN_STOP
ADD_TRAIL = ManageAction.ADD_TRAIL
CLOSE = ManageAction.CLOSE
CANCEL_ENTRY = ManageAction.CANCEL_ENTRY
PREPARED = DispatchState.PREPARED
FAILED_RECOVERIES = 3
"""How many recoveries in a row meet a refused cancel submit (a 429 that keeps coming)."""


# ---------------------------------------------------------------------------------------------
# The strict port double and the runtime
# ---------------------------------------------------------------------------------------------


class _StrictVenue:
    """ManagementExecutionPort double that refuses a stale ``state_ver`` (OP16).

    A submit is checked in this order. ``refuse`` fails that many next submits before dispatch,
    and ``refuse_cancels`` fails every CANCEL_ENTRY submit before dispatch. An id the book
    already holds is a re-fire, answered from the book without a write. A request whose
    ``state_ver`` differs from the journalled record's is REJECTED without a write (and booked).
    Anything else is written: an exit fills at most the position (a larger one is recorded as
    oversize), a CANCEL_ENTRY cancels the working entry order it targets, and ``lose`` names an
    action whose next write is applied and its reply lost. Every submit records the dispatch
    state its id had in the journal at that moment (PREPARED is durable before the call)."""

    def __init__(self, journal: _Journal, *, position: Decimal) -> None:
        self.journal = journal
        self.position = position
        self.entry_order: str | None = CLIENT_ORDER_ID
        self.refuse = 0
        self.refuse_cancels = False
        self.lose: ManageAction | None = None
        self.submits: list[ManagementRequest] = []
        self.journalled: list[DispatchState] = []
        self.statuses: list[str] = []
        self.writes: list[str] = []
        self.stale: list[str] = []
        self.refired: list[str] = []
        self.cancelled: list[str] = []
        self.oversize: list[str] = []
        self.book: dict[str, ExecutionProgress] = {}

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        assert answer.verdict.intent_id == intent_id
        row = self.journal.rows[TRADE_ID]
        saved = {p.command.intent.intent_id: p for p in row.pending}
        assert intent_id in saved, "a request was submitted before it was journalled"
        self.journalled.append(saved[intent_id].state)
        self.submits.append(deepcopy(command))
        if self.refuse:
            self.refuse -= 1
            raise _TransportError(dispatched=False)
        if self.refuse_cancels and command.step.action is CANCEL_ENTRY:
            raise _TransportError(dispatched=False)
        if intent_id in self.book:
            self.refired.append(intent_id)
            return self.book[intent_id]
        if command.state_ver != row.state.state_ver:
            self.stale.append(intent_id)
            refused = ExecutionProgress(
                intent_id=intent_id, sequence=0, state=DispatchState.REJECTED
            )
            self.book[intent_id] = refused
            return refused
        outcome = self._write(command)
        if self.lose is command.step.action:
            self.lose = None
            raise _TransportError(dispatched=True)
        return outcome

    async def status(self, intent_id: str) -> ExecutionProgress:
        self.statuses.append(intent_id)
        if intent_id in self.book:
            return replace(self.book[intent_id], sequence=1)
        return ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.NOT_SENT)

    def _write(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        step = command.step
        self.writes.append(intent_id)
        filled = D(0)
        if step.action in EXITS:
            assert step.quantity is not None
            if step.quantity > self.position:
                self.oversize.append(intent_id)
            filled = min(step.quantity, self.position)
            self.position -= filled
        if step.action is CANCEL_ENTRY:
            self.cancelled.append(command.intent.target_ref)
            if command.intent.target_ref == self.entry_order:
                self.entry_order = None
        outcome = ExecutionProgress(
            intent_id=intent_id,
            sequence=0,
            state=DispatchState.COMPLETED,
            cumulative_filled=filled,
            confirmed_stop=step.stop if step.action is TIGHTEN_STOP else None,
            confirmed_trail=step.action is ADD_TRAIL,
        )
        self.book[intent_id] = outcome
        return outcome


Runtime = tuple[PositionManager, _Clock, _StrictVenue, _Journal]


async def _opened(manager_type: type[PositionManager]) -> Runtime:
    """The support long of ``test_manager_runtime`` (10 held, entry client id CLIENT_ORDER_ID)
    opened, with the exchange clock at its hard deadline."""
    clock, journal = _Clock(), _Journal()
    trade = _trade()
    venue = _StrictVenue(journal, position=trade.profile.quantity)
    manager = manager_type(
        clock=clock,
        risk=_Risk(journal),
        execution=venue,
        journal=journal,
        stop_interval_ns=INTERVAL_NS,
    )
    await manager.open(trade)
    clock.now = FILL_NS + HOLD_NS
    return manager, clock, venue, journal


def _deadline_with_a_working_entry() -> ManagementEvent:
    """The hard deadline at the entry price while the entry order still works: PM-8 decides a
    CLOSE of the 10 held, then the cancel of the working entry (no stop move below +1R)."""
    event = _event(kind=EventKind.DEADLINE, mark="100")
    return replace(event, facts=replace(event.facts, entry_working=True))


async def _fault_of(call: Coroutine[Any, Any, ManagementRecord]) -> _TransportError | None:
    """The synthetic transport fault ``call`` raised, or None when it returned."""
    try:
        await call
    except _TransportError as fault:
        return fault
    return None


def _decided(journal: _Journal) -> tuple[str, str]:
    """The CLOSE and cancel ids of the deadline decision, as ``handle`` first journalled them."""
    close, cancel = journal.writes[1].pending
    assert (close.command.step.action, cancel.command.step.action) == (CLOSE, CANCEL_ENTRY)
    assert close.command.state_ver == cancel.command.state_ver == 0
    assert close.command.event_ref == cancel.command.event_ref == "event:0"
    assert cancel.command.intent.target_ref == CLIENT_ORDER_ID
    return close.command.intent.intent_id, cancel.command.intent.intent_id


# ---------------------------------------------------------------------------------------------
# Mutants (each restores one defect)
# ---------------------------------------------------------------------------------------------


class _StaleCancelSent(PositionManager):
    """Mutant: the handle before this fix, which submits every decided request as journalled, so
    the cancel goes out with the version the CLOSE's fill made stale."""

    async def _send_decided(self, record: ManagementRecord, intent_id: str) -> ManagementRecord:
        return await self._submit(record, intent_id)


class _CancelBeforeClose(PositionManager):
    """Mutant: the recover order before this fix, the stale cancel re-prepared and sent before
    the exit decided with it."""

    @staticmethod
    def _exit_first(group: Sequence[Unsent]) -> list[list[Unsent]]:
        return list(reversed(PositionManager._exit_first(group)))


class _ResentWithoutStatus(PositionManager):
    """Mutant: recover resends every pending request without reading its status first."""

    async def recover(self, trade_ref: str) -> ManagementRecord:
        async with self._lock(trade_ref):
            record = self._load(trade_ref)
            for old in tuple(record.pending):
                record = await self._submit(record, old.command.intent.intent_id)
            return deepcopy(record)


# ---------------------------------------------------------------------------------------------
# (1) handle: a CLOSE's fill bumps the version; its cancel is re-prepared, never sent stale
# ---------------------------------------------------------------------------------------------


def _golden_handle_cancel_after_a_closing_fill(manager_type: type[PositionManager]) -> None:
    """The deadline decides [CLOSE, CANCEL_ENTRY] at version 0. The CLOSE is written and fills
    the 10 held: the record closes at version 1. The cancel, journalled at version 0 and never
    submitted, ends NOT_SENT in ONE commit that journals its successor at version 1, which the
    strict port accepts: the entry order is cancelled and nothing stale reaches the port."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        result = await manager.handle(_deadline_with_a_working_entry())
        close_id, cancel_id = _decided(journal)
        assert venue.stale == []
        assert venue.cancelled == [CLIENT_ORDER_ID]
        assert venue.entry_order is None
        assert venue.position == 0
        commands = _commands(journal)
        successors = list(commands)[2:]
        assert [commands[i].step.action for i in successors] == [CANCEL_ENTRY]
        (cancel_again_id,) = successors
        assert _ids(venue.submits) == [close_id, cancel_again_id]
        assert venue.writes == [close_id, cancel_again_id]
        assert venue.journalled == [PREPARED, PREPARED]
        assert not venue.refired
        cancel, cancel_again = commands[cancel_id], commands[cancel_again_id]
        assert cancel_again.step == cancel.step
        assert cancel_again.event_ref == cancel.event_ref
        assert cancel_again.parent_decision_id == cancel.parent_decision_id
        assert cancel_again.state_ver == 1
        assert cancel_again.intent.action is IntentAction.CANCEL_ENTRY
        assert cancel_again.intent.target_ref == CLIENT_ORDER_ID
        assert cancel_again.intent.leg == 9
        # ONE commit after the fill ended the never-sent cancel and journalled its successor.
        swap = _first_holding(journal, cancel_again_id)
        assert [p.command.intent.intent_id for p in swap.pending] == [cancel_again_id]
        assert [p.state for p in swap.pending] == [PREPARED]
        assert swap.completed_ids == (close_id, cancel_id)
        assert swap.closed
        assert swap.state.state_ver == 1
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (close_id, cancel_id, cancel_again_id)

    asyncio.run(scenario())


def test_handle_reprepares_the_cancel_after_its_close_filled() -> None:
    _golden_handle_cancel_after_a_closing_fill(PositionManager)


def test_mutant_sending_the_stale_cancel_turns_the_handle_golden_red() -> None:
    """The port refuses the cancel at version 0 (REJECTED), which ends it: the entry order stays
    working on a closed trade the manager never evaluates again."""
    with pytest.raises(AssertionError):
        _golden_handle_cancel_after_a_closing_fill(_StaleCancelSent)


# ---------------------------------------------------------------------------------------------
# (2) recover: a cancel submit that keeps raising never holds back the re-prepared CLOSE
# ---------------------------------------------------------------------------------------------


def _golden_failing_cancel_never_holds_the_close(manager_type: type[PositionManager]) -> None:
    """A stranded CLOSE and its cancel, both stale after a shortened deadline. Every cancel
    submit is refused before dispatch for ``FAILED_RECOVERIES`` recoveries in a row: the first
    recovery still re-prepares and sends the CLOSE, which flattens the position; each recovery
    retries the cancel under its one id at the version the fill left; once the port accepts it,
    the entry order is cancelled. No CLOSE is re-prepared twice and nothing stale is sent."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        venue.refuse = 1
        stranded = await _fault_of(manager.handle(_deadline_with_a_working_entry()))
        assert stranded is not None
        assert not stranded.dispatched
        close_id, cancel_id = _decided(journal)
        assert (await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)).state.state_ver == 1
        venue.refuse_cancels = True
        for _ in range(FAILED_RECOVERIES):
            fault = await _fault_of(manager.recover(TRADE_ID))
            assert fault is not None
            assert not fault.dispatched
        commands = _commands(journal)
        successors = list(commands)[2:]
        assert [commands[i].step.action for i in successors] == [CLOSE, CANCEL_ENTRY]
        close_again_id, cancel_again_id = successors
        # The CLOSE went out on the first recovery, whatever the cancel did after it.
        assert venue.writes == [close_again_id]
        assert venue.position == 0
        held = manager.snapshot(TRADE_ID)
        assert held.closed
        assert [p.command.intent.intent_id for p in held.pending] == [cancel_again_id]
        assert commands[close_again_id].state_ver == 1
        assert commands[cancel_again_id].state_ver == held.state.state_ver == 2
        retries = [cancel_again_id] * FAILED_RECOVERIES
        assert _ids(venue.submits) == [close_id, close_again_id, *retries]
        assert venue.statuses == [close_id, cancel_id, *retries[1:]]
        venue.refuse_cancels = False
        result = await manager.recover(TRADE_ID)
        assert venue.writes == [close_again_id, cancel_again_id]
        assert venue.cancelled == [CLIENT_ORDER_ID]
        assert venue.stale == []
        assert not venue.refired
        assert not venue.oversize
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (close_id, close_again_id, cancel_id, cancel_again_id)

    asyncio.run(scenario())


def test_a_failing_cancel_submit_never_holds_back_the_reprepared_close() -> None:
    _golden_failing_cancel_never_holds_the_close(PositionManager)


def test_mutant_sending_the_cancel_first_turns_the_failing_cancel_golden_red() -> None:
    """The old order: the cancel is re-prepared and sent first and raises on every recovery, so
    the re-prepared CLOSE is never journalled or sent and the position stays open."""
    with pytest.raises(AssertionError):
        _golden_failing_cancel_never_holds_the_close(_CancelBeforeClose)


# ---------------------------------------------------------------------------------------------
# (3) No intent id reaches the venue twice: lost replies are read by status, never resent
# ---------------------------------------------------------------------------------------------


def _golden_no_intent_written_twice(manager_type: type[PositionManager]) -> None:
    """The port applies the CLOSE of ``handle`` and loses its reply; the first recovery reads it
    (filled, the record closes at version 1), re-prepares the cancel at version 1 and sends it;
    the port applies it and loses that reply too; the second recovery only reads it. Every id
    reaches the port once, and the never-sent cancel id never reaches it at all."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        venue.lose = CLOSE
        lost = await _fault_of(manager.handle(_deadline_with_a_working_entry()))
        assert lost is not None
        assert lost.dispatched
        close_id, cancel_id = _decided(journal)
        venue.lose = CANCEL_ENTRY
        lost = await _fault_of(manager.recover(TRADE_ID))
        assert lost is not None
        assert lost.dispatched
        result = await manager.recover(TRADE_ID)
        commands = _commands(journal)
        successors = list(commands)[2:]
        assert [commands[i].step.action for i in successors] == [CANCEL_ENTRY]
        (cancel_again_id,) = successors
        assert commands[cancel_again_id].state_ver == 1
        assert venue.writes == [close_id, cancel_again_id]
        assert Counter(_ids(venue.submits)) == Counter({close_id: 1, cancel_again_id: 1})
        assert venue.statuses == [close_id, cancel_id, cancel_again_id]
        assert not venue.refired
        assert venue.stale == []
        assert venue.cancelled == [CLIENT_ORDER_ID]
        assert venue.position == 0
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (close_id, cancel_id, cancel_again_id)

    asyncio.run(scenario())


def test_no_intent_id_reaches_the_venue_twice() -> None:
    _golden_no_intent_written_twice(PositionManager)


def test_mutant_resending_without_status_turns_the_no_duplicate_golden_red() -> None:
    """The CLOSE id is fired a second time (answered from the book) and the cancel goes out
    stale at version 0 (refused): the first recovery never meets the lost cancel reply."""
    with pytest.raises(AssertionError):
        _golden_no_intent_written_twice(_ResentWithoutStatus)
