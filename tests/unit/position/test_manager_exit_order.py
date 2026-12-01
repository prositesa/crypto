"""PM-8/PP-8: the send order of a decision's steps and the cancel of a working entry, against a
strict port.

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
* no intent id reaches the venue twice across a lost reply in ``handle`` and in ``recover``;
* ``recover``: a cancel journalled AHEAD of a CLOSE a later evaluation decided, both at the
  current version or both stale, never holds that CLOSE back either (PP-8: the lane head sent
  the current cancel inline where it was read, and re-prepared the stale one in its earlier
  decision's group first, the mutant ``_GroupedRecover``);
* ``handle``: no later step of one decision goes out under a version an earlier step of the same
  handle moved (OP16/PP-8). A stop confirmed in its submit reply moves the version under the
  REDUCE decided with it; a partial REDUCE fill moves it under the trail order; a partial CLOSE
  fill moves it under the fallback stop. Each such step is re-prepared at the version in force
  and sent once; after a full CLOSE fill the fallback stop ends and nothing is written after
  flat. The mutant ``_OnlyCancelRebased`` is the ``_send_decided`` of lane head eef5a6b87, which
  re-based only a CANCEL_ENTRY: the strict port refuses each of these steps stale;
* a real partial fill during Risk moves the position version. The old request stays durable
  without execution admission. ``_stale_state_version_accepted`` omits only the current-version
  predicate after Risk; the strict port then refuses it and wrongly ends its pending lifetime.

Each golden is a plain function run against an in-test mutant that turns it RED (lesson 81); the
goldens of this round and the no-duplicate golden pin the message of the oracle that fails.
Nothing here is a SimExchange, a P5 intake or native evidence. All numbers are SYNTHETIC.
"""

import ast
import asyncio
import inspect
import textwrap
from collections import Counter
from collections.abc import Coroutine
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from types import CodeType, FunctionType
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import FILL_NS, HOLD_NS, HOUR_NS, make_profile
from tests.unit.position.test_manager_recover import (
    BREAK_EVEN,
    EXITS,
    SHARE,
    SHORTER_NS,
    _CancelBeforeClose,
    _commands,
    _first_completing,
    _first_holding,
    _GroupedRecover,
    _ids,
    _reduction_trade,
    _review_reduction,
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
from trader.positions import manager as manager_module
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import tighten_state_stop
from trader_domain.manage_vocab import ManageAction
from trader_domain.risk_intent import IntentAction, TradeIntent
from trader_domain.risk_ports import GateAnswer

D = Decimal
TIGHTEN_STOP = ManageAction.TIGHTEN_STOP
ADD_TRAIL = ManageAction.ADD_TRAIL
REDUCE = ManageAction.REDUCE
CLOSE = ManageAction.CLOSE
CANCEL_ENTRY = ManageAction.CANCEL_ENTRY
PREPARED = DispatchState.PREPARED
ACKNOWLEDGED = DispatchState.ACKNOWLEDGED
FAILED_RECOVERIES = 3
"""How many recoveries in a row meet a refused cancel submit (a 429 that keeps coming)."""
ONE_HOUR_IN_NS = FILL_NS + HOUR_NS
"""The exchange clock one hour after the fill: before the soft time stop, far from the hard one."""
PARTIAL_REDUCTION = D(2)
"""What the venue fills at once of the REDUCE of 3 (the rest keeps working)."""
PARTIAL_CLOSE = D(7)
"""What the venue fills at once of the CLOSE of 10 (the rest keeps working)."""


# ---------------------------------------------------------------------------------------------
# The strict port double and the runtime
# ---------------------------------------------------------------------------------------------


class _StrictVenue:
    """ManagementExecutionPort double that refuses a stale ``state_ver`` (OP16).

    A submit is checked in this order. ``refuse`` fails that many next submits before dispatch,
    and ``refuse_cancels`` fails every CANCEL_ENTRY submit before dispatch. An id the book
    already holds is a re-fire, answered from the book without a write. ``reject`` names an
    action whose next submit the intake refuses (REJECTED without a write, booked, the version
    unchanged). A request whose ``state_ver`` differs from the journalled record's is REJECTED
    without a write (and booked).
    Anything else is written: an exit fills at most the position (a larger one is recorded as
    oversize), a CANCEL_ENTRY cancels the working entry order it targets, and ``lose`` names an
    action whose next write is applied and its reply lost. ``partial`` names an exit whose next
    write fills only the given quantity at once: its reply is ACKNOWLEDGED with that cumulative
    fill (the rest keeps working). ``acknowledge`` names a protective action whose next write is
    answered ACKNOWLEDGED with no confirmed effect (an ACK is never a confirmed stop or trail);
    otherwise a written stop or trail is confirmed in its reply. Every submit records the dispatch
    state its id had in the journal at that moment (PREPARED is durable before the call)."""

    def __init__(self, journal: _Journal, *, position: Decimal) -> None:
        self.journal = journal
        self.position = position
        self.entry_order: str | None = CLIENT_ORDER_ID
        self.refuse = 0
        self.refuse_cancels = False
        self.reject: ManageAction | None = None
        self.lose: ManageAction | None = None
        self.partial: tuple[ManageAction, Decimal] | None = None
        self.acknowledge: ManageAction | None = None
        self.submits: list[ManagementRequest] = []
        self.journalled: list[DispatchState] = []
        self.statuses: list[str] = []
        self.writes: list[str] = []
        self.rejected: list[str] = []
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
        if self.reject is command.step.action:
            self.reject = None
            self.rejected.append(intent_id)
            refused = ExecutionProgress(
                intent_id=intent_id, sequence=0, state=DispatchState.REJECTED
            )
            self.book[intent_id] = refused
            return refused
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

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        self.statuses.append(intent_id)
        if intent_id in self.book:
            return replace(self.book[intent_id], sequence=1)
        return ExecutionProgress(intent_id=intent_id, sequence=0, state=DispatchState.NOT_SENT)

    def _write(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        step = command.step
        self.writes.append(intent_id)
        state = DispatchState.COMPLETED
        filled = D(0)
        if step.action in EXITS:
            assert step.quantity is not None
            if step.quantity > self.position:
                self.oversize.append(intent_id)
            filled = min(step.quantity, self.position)
            if self.partial is not None and self.partial[0] is step.action:
                filled = min(filled, self.partial[1])
                self.partial = None
                state = DispatchState.ACKNOWLEDGED
            self.position -= filled
        if step.action is CANCEL_ENTRY:
            self.cancelled.append(command.intent.target_ref)
            if command.intent.target_ref == self.entry_order:
                self.entry_order = None
        confirmed = self.acknowledge is not step.action
        if not confirmed:
            self.acknowledge = None
            state = DispatchState.ACKNOWLEDGED
        outcome = ExecutionProgress(
            intent_id=intent_id,
            sequence=0,
            state=state,
            cumulative_filled=filled,
            confirmed_stop=step.stop if step.action is TIGHTEN_STOP and confirmed else None,
            confirmed_trail=step.action is ADD_TRAIL and confirmed,
        )
        self.book[intent_id] = outcome
        return outcome


Runtime = tuple[PositionManager, _Clock, _StrictVenue, _Journal]


async def _opened(
    manager_type: type[PositionManager],
    trade: ManagedTrade | None = None,
    *,
    now: int = FILL_NS + HOLD_NS,
) -> Runtime:
    """``trade`` opened (by default the support long of ``test_manager_runtime``: 10 held, no
    trailing order, entry client id CLIENT_ORDER_ID), with the exchange clock then at ``now`` (by
    default its hard deadline)."""
    clock, journal = _Clock(), _Journal()
    trade = trade or _trade()
    venue = _StrictVenue(journal, position=trade.profile.quantity)
    manager = manager_type(
        clock=clock,
        risk=_Risk(journal),
        execution=venue,
        journal=journal,
        stop_interval_ns=INTERVAL_NS,
    )
    await manager.open(trade)
    clock.now = now
    return manager, clock, venue, journal


def _deadline_with_a_working_entry(sequence: int = 0) -> ManagementEvent:
    """The hard deadline at the entry price while the entry order still works: PM-8 decides a
    CLOSE of the 10 held, then the cancel of the working entry (no stop move below +1R)."""
    event = _event(sequence=sequence, kind=EventKind.DEADLINE, mark="100")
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
# Mutants (each restores one defect; ``_CancelBeforeClose`` and ``_GroupedRecover``, the recover
# of earlier rounds, are shared with ``test_manager_recover``)
# ---------------------------------------------------------------------------------------------


class _StaleCancelSent(PositionManager):
    """Mutant: the handle before this fix, which submits every decided request as journalled, so
    the cancel goes out with the version the CLOSE's fill made stale."""

    async def _send_decided(
        self,
        record: ManagementRecord,
        intent_id: str,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        return await self._submit(record, intent_id)


class _ResentWithoutStatus(PositionManager):
    """Mutant: recover resends every pending request without reading its status first."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            record = await self._submit(record, old.command.intent.intent_id)
        return deepcopy(record)


class _OnlyCancelRebased(PositionManager):
    """Mutant: the ``_send_decided`` of lane head eef5a6b87, which re-bases only a stale
    CANCEL_ENTRY and submits every other journalled step of the decision as decided, so a step
    whose version an earlier step's reply moved goes out stale."""

    async def _send_decided(
        self,
        record: ManagementRecord,
        intent_id: str,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        pending = next(p for p in record.pending if p.command.intent.intent_id == intent_id)
        command = pending.command
        if command.step.action is not CANCEL_ENTRY or command.state_ver == record.state.state_ver:
            return await self._submit(record, intent_id)
        never_sent = ExecutionProgress(
            intent_id=intent_id,
            sequence=pending.progress_sequence + 1,
            state=DispatchState.NOT_SENT,
        )
        record, again = self._requeued(record, [(pending, never_sent)])
        for again_id in again:
            record = await self._submit(record, again_id)
        return record


def _stale_state_version_accepted() -> type[PositionManager]:
    """Omit exactly the real current ``_submit``'s version predicate after Risk.

    Reuse the source-compile/FunctionType mechanism of test_review_quota_properties; actual
    command/position versions, ownership, fresh reads and every other admission guard stay.
    """
    original = PositionManager._submit
    lines, first = inspect.getsourcelines(original)
    module = ast.parse(textwrap.dedent("".join(lines)))
    comparison = ast.parse("current.command.state_ver != record.state.state_ver", mode="eval").body
    target = ast.dump(comparison)
    removed = 0
    for node in ast.walk(module):
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            kept = [value for value in node.values if ast.dump(value) != target]
            removed += len(node.values) - len(kept)
            node.values = kept
    assert removed == 1, f"the post-Risk state_ver mutation matched {removed} times"
    filename = inspect.getsourcefile(original)
    assert filename is not None
    ast.increment_lineno(module, first - 1)
    compiled = compile(ast.fix_missing_locations(module), filename, "exec")
    (code,) = [
        value
        for value in compiled.co_consts
        if isinstance(value, CodeType) and value.co_name == original.__name__
    ]
    assert not code.co_freevars
    mutant = FunctionType(
        code, vars(manager_module), original.__name__, argdefs=original.__defaults__
    )
    mutant.__kwdefaults__ = (
        None if original.__kwdefaults__ is None else original.__kwdefaults__.copy()
    )

    return type(
        "StaleVersionAccepted",
        (PositionManager,),
        {original.__name__: mutant},
    )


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
    reaches the port once, and the never-sent cancel id never reaches it at all.

    The oracle this golden is named for is checked first, before the faults and the shape of the
    recovery, so a recovery that fires an id twice fails on it (pinned by its message)."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        venue.lose = CLOSE
        closing = await _fault_of(manager.handle(_deadline_with_a_working_entry()))
        close_id, cancel_id = _decided(journal)
        venue.lose = CANCEL_ENTRY
        cancelling = await _fault_of(manager.recover(TRADE_ID))
        result = await manager.recover(TRADE_ID)
        twice = sorted(i for i, n in Counter(_ids(venue.submits)).items() if n > 1)
        assert twice == [], f"an intent id reached the venue twice: {twice}"
        refired = venue.refired
        assert refired == [], f"an id the venue already holds was fired again: {refired}"
        # Both replies were lost after the port applied the write.
        assert closing is not None
        assert closing.dispatched
        assert cancelling is not None
        assert cancelling.dispatched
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
    """The first recovery resends the CLOSE whose reply was lost without reading its status: the
    port answers that id a second time from its book, so the CLOSE id reaches the venue twice,
    and the named oracle (the count of submits per id) is the assertion that fails. The mutant
    then sends the cancel stale at version 0 (refused), so it never meets the lost cancel reply
    either; those later assertions are never reached."""
    with pytest.raises(AssertionError, match=r"an intent id reached the venue twice"):
        _golden_no_intent_written_twice(_ResentWithoutStatus)


# ---------------------------------------------------------------------------------------------
# (4) recover: a cancel journalled AHEAD of a CLOSE that a later evaluation decided never holds
#     that CLOSE back, at the current version (it was sent inline where it was read) or stale (it
#     was re-prepared first, in its earlier decision's group)
# ---------------------------------------------------------------------------------------------

AHEAD_CASES = {"current": False, "stale": True}
"""Whether the version moves (a shortened deadline) between the two evaluations and recovery."""


async def _cancel_ahead_of_a_close(
    manager: PositionManager, venue: _StrictVenue, journal: _Journal
) -> tuple[str, str, str]:
    """E0 decides [CLOSE0, CANCEL0] at version 0. The intake refuses CLOSE0 (REJECTED, no write,
    the version unchanged) and the cancel submit raises before dispatch, so CANCEL0 stays
    PREPARED. E1, the next deadline delivery, prepares only CLOSE1 (``_prepare`` skips the
    pending cancel) and its submit is refused before dispatch: the journal holds [CANCEL0,
    CLOSE1], both PREPARED at version 0, on an open position of 10."""
    venue.reject = CLOSE
    venue.refuse_cancels = True
    fault = await _fault_of(manager.handle(_deadline_with_a_working_entry()))
    assert fault is not None
    assert not fault.dispatched
    close0_id, cancel0_id = _decided(journal)
    assert venue.rejected == [close0_id]
    venue.refuse = 1
    fault = await _fault_of(manager.handle(_deadline_with_a_working_entry(sequence=1)))
    assert fault is not None
    assert not fault.dispatched
    assert venue.refuse == 0
    held = manager.snapshot(TRADE_ID)
    cancel0, close1 = held.pending
    assert cancel0.command.intent.intent_id == cancel0_id
    assert (close1.command.step.action, close1.command.event_ref) == (CLOSE, "event:1")
    assert close1.command.step.quantity == D(10)
    assert cancel0.command.state_ver == close1.command.state_ver == held.state.state_ver == 0
    assert [p.state for p in held.pending] == [PREPARED, PREPARED]
    assert held.completed_ids == (close0_id,)
    assert not held.closed
    assert venue.writes == []
    assert venue.position == D(10)
    return close0_id, cancel0_id, close1.command.intent.intent_id


def _golden_cancel_ahead_never_holds_the_close(
    manager_type: type[PositionManager], bump: bool
) -> None:
    """Pending [CANCEL0, CLOSE1] and every cancel submit refused before dispatch. The first
    recovery reads both and writes the CLOSE before any cancel: CLOSE1 itself when the version
    is current, its successor at the bumped version when both are stale. Its fill closes the
    record and moves the version; only then is CANCEL0 ended and re-prepared at that version,
    and its submit raises. Later recoveries retry the cancel under its one id until the port
    accepts it. Nothing stale reaches the port and no id is written twice."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        close0_id, cancel0_id, close1_id = await _cancel_ahead_of_a_close(manager, venue, journal)
        version = 0
        if bump:
            assert (await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)).state.state_ver == 1
            version = 1
        fault = await _fault_of(manager.recover(TRADE_ID))
        assert fault is not None
        assert not fault.dispatched
        commands = _commands(journal)
        assert list(commands)[:3] == [close0_id, cancel0_id, close1_id]
        successors = list(commands)[3:]
        actions = [CLOSE, CANCEL_ENTRY] if bump else [CANCEL_ENTRY]
        assert [commands[i].step.action for i in successors] == actions
        close_sent = successors[0] if bump else close1_id
        cancel_again_id = successors[-1]
        # The first recovery wrote the CLOSE, whatever the cancel journalled ahead of it did.
        assert venue.statuses == [cancel0_id, close1_id]
        assert venue.writes == [close_sent]
        assert venue.position == 0
        assert _ids(venue.submits)[3:] == [close_sent, cancel_again_id]
        held = manager.snapshot(TRADE_ID)
        assert held.closed
        assert [p.command.intent.intent_id for p in held.pending] == [cancel_again_id]
        assert commands[close_sent].state_ver == version
        assert commands[cancel_again_id].state_ver == held.state.state_ver == version + 1
        assert commands[cancel_again_id].step == commands[cancel0_id].step
        assert commands[cancel_again_id].event_ref == "event:0"
        for _ in range(FAILED_RECOVERIES - 1):
            fault = await _fault_of(manager.recover(TRADE_ID))
            assert fault is not None
            assert not fault.dispatched
        venue.refuse_cancels = False
        result = await manager.recover(TRADE_ID)
        retries = [cancel_again_id] * FAILED_RECOVERIES
        assert venue.statuses == [cancel0_id, close1_id, *retries]
        assert _ids(venue.submits) == [
            close0_id,
            cancel0_id,
            close1_id,
            close_sent,
            *retries,
            cancel_again_id,
        ]
        assert venue.journalled == [PREPARED] * len(venue.submits)
        assert venue.writes == [close_sent, cancel_again_id]
        assert venue.cancelled == [CLIENT_ORDER_ID]
        assert venue.entry_order is None
        assert venue.stale == []
        assert not venue.refired
        assert not venue.oversize
        assert result.closed
        assert result.pending == ()
        ended = (close1_id, close_sent) if bump else (close1_id,)
        assert result.completed_ids == (close0_id, *ended, cancel0_id, cancel_again_id)

    asyncio.run(scenario())


@pytest.mark.parametrize("case", AHEAD_CASES)
def test_a_cancel_ahead_of_a_later_close_never_holds_that_close_back(case: str) -> None:
    _golden_cancel_ahead_never_holds_the_close(PositionManager, AHEAD_CASES[case])


@pytest.mark.parametrize("case", AHEAD_CASES)
def test_mutant_grouped_recover_turns_the_cancel_ahead_golden_red(case: str) -> None:
    """The round-4 lane head: ``current`` submits CANCEL0 inline where it is read, ``stale``
    re-prepares it first in the group of E0, the earlier decision. Either submit raises on every
    recovery, so CLOSE1 is never read (``current``) or never re-prepared (``stale``) and the
    position stays open."""
    with pytest.raises(AssertionError):
        _golden_cancel_ahead_never_holds_the_close(_GroupedRecover, AHEAD_CASES[case])


# ---------------------------------------------------------------------------------------------
# (5) handle: no later step of one decision goes out under a version an earlier step of the same
#     handle moved (OP16 "a stale one is refused"; PP-8). Each golden checks the decision first,
#     then its oracle (the message ``_OnlyCancelRebased`` turns RED), then the commits.
# ---------------------------------------------------------------------------------------------

STALE_REDUCE = "the REDUCE did not reach the port once, at the confirmed stop's version"
STALE_TRAIL = "the trail did not reach the port at the version the REDUCE fill left"
STALE_FALLBACK = "the fallback stop did not reach the port at the version the CLOSE fill left"
AFTER_FLAT = "a request reached the port after the position was flat"


def _one_r_with_review_reduction() -> ManagementEvent:
    """A mark at +1.25R one hour after the fill with a validated review share 0.3: PM-8 decides the
    break-even stop (100.27), then a REDUCE of 3 of the 10 held, then the one trailing order when
    the profile places one and it is not placed yet."""
    event = _event(mark="102.5")
    return _review_reduction(event)


def _deadline_at_one_r() -> ManagementEvent:
    """The hard deadline at +1.25R (no working entry): PM-8 decides a CLOSE of the 10 held, then
    the break-even stop (100.27) as its fallback."""
    return _event(kind=EventKind.DEADLINE, mark="102.5")


def _of(commands: dict[str, ManagementRequest], action: ManageAction) -> list[str]:
    """The journalled intent ids of ``action``, in the order they were first journalled."""
    return [i for i, command in commands.items() if command.step.action is action]


def _sent(venue: _StrictVenue) -> list[tuple[ManageAction, int]]:
    """Each request that reached the port: its action and its state version, in order."""
    return [(command.step.action, command.state_ver) for command in venue.submits]


def _decided_in_handle(journal: _Journal, actions: list[ManageAction]) -> list[ManagementRequest]:
    """The decision ``handle`` journalled in its first commit: ``actions`` in this order, all at
    version 0 and for one event (fixture qualification, not the oracle)."""
    decided = [p.command for p in journal.writes[1].pending]
    assert [command.step.action for command in decided] == actions
    assert {command.state_ver for command in decided} == {0}
    assert {command.event_ref for command in decided} == {"event:0"}
    return decided


def _assert_same_decision(
    again: ManagementRequest,
    old: ManagementRequest,
    *,
    version: int,
    quantity: Decimal | None = None,
) -> None:
    """``again`` is ``old``'s decided step re-prepared at ``version`` under a new leg id."""
    assert again.step == (old.step if quantity is None else replace(old.step, quantity=quantity))
    assert again.event_ref == old.event_ref
    assert again.parent_decision_id == old.parent_decision_id
    assert again.decision_step == old.decision_step
    assert again.state_ver == version
    assert again.intent.intent_id != old.intent.intent_id
    assert again.intent.leg == version * len(ManageAction) + tuple(ManageAction).index(
        old.step.action
    )


def _golden_reduction_after_a_confirmed_stop(manager_type: type[PositionManager]) -> None:
    """[TIGHTEN_STOP, REDUCE] at version 0, the stop confirmed in its submit reply: the confirmed
    stop moves the version to 1 inside the handle. The REDUCE, journalled at 0 and never
    submitted, ends NOT_SENT in ONE commit that journals it again at version 1 under leg 7; that
    one reaches the port once and fills 3 of the 10 held (version 2). The REDUCE never reaches the
    port at version 0."""

    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(
            manager_type, _reduction_trade(), now=ONE_HOUR_IN_NS
        )
        result = await manager.handle(_one_r_with_review_reduction())
        stop, reduction = _decided_in_handle(journal, [TIGHTEN_STOP, REDUCE])
        assert stop.step.stop == BREAK_EVEN
        assert reduction.step.quantity == D(3)
        assert _sent(venue) == [(TIGHTEN_STOP, 0), (REDUCE, 1)], STALE_REDUCE
        commands = _commands(journal)
        stop_id = stop.intent.intent_id
        reduce_id, reduce_again_id = _of(commands, REDUCE)
        assert reduce_id == reduction.intent.intent_id
        reduce_again = commands[reduce_again_id]
        _assert_same_decision(reduce_again, reduction, version=1)
        assert reduce_again.intent.leg == 7
        assert reduce_again.intent.reduce_fraction == SHARE
        assert reduce_again.created_ns == clock.now
        assert _ids(venue.submits) == venue.writes == [stop_id, reduce_again_id]
        assert venue.journalled == [PREPARED, PREPARED]
        assert venue.stale == []
        assert not venue.refired
        assert not venue.oversize
        # ONE commit after the confirmed stop ended the never-sent REDUCE and journalled it again.
        swap = _first_holding(journal, reduce_again_id)
        assert [p.command.intent.intent_id for p in swap.pending] == [reduce_again_id]
        assert [p.state for p in swap.pending] == [PREPARED]
        assert swap.completed_ids == (stop_id, reduce_id)
        assert (swap.state.state_ver, swap.state.stop, swap.state.quantity) == (
            1,
            BREAK_EVEN,
            D(10),
        )
        assert result.pending == ()
        assert result.completed_ids == (stop_id, reduce_id, reduce_again_id)
        assert (result.state.state_ver, result.state.stop, result.state.quantity) == (
            2,
            BREAK_EVEN,
            D(7),
        )
        assert not result.closed
        assert venue.position == D(7)

    asyncio.run(scenario())


def test_handle_sends_a_reduction_after_its_confirmed_stop_at_the_new_version() -> None:
    _golden_reduction_after_a_confirmed_stop(PositionManager)


def test_mutant_only_rebasing_the_cancel_turns_the_stop_then_reduction_golden_red() -> None:
    """The lane head submits the REDUCE as journalled at version 0 after the confirmed stop moved
    the version to 1: the strict port refuses it stale and the decided reduction is lost."""
    with pytest.raises(AssertionError, match=STALE_REDUCE):
        _golden_reduction_after_a_confirmed_stop(_OnlyCancelRebased)


def _golden_trail_after_a_partial_reduction(manager_type: type[PositionManager]) -> None:
    """[TIGHTEN_STOP, REDUCE, ADD_TRAIL] at version 0 on a profile that places the trailing
    order. The stop is only acknowledged (no confirmed effect, the version stays 0), so the REDUCE
    goes out at 0; it fills 2 of its 3 at once (acknowledged, the rest working), which moves the
    version to 1. The trail, journalled at 0 and never submitted, ends NOT_SENT in ONE commit that
    journals it again at version 1 under leg 6; that one reaches the port and is confirmed
    (version 2)."""

    async def scenario() -> None:
        trade = replace(_trade(), profile=make_profile())
        manager, _, venue, journal = await _opened(manager_type, trade, now=ONE_HOUR_IN_NS)
        venue.acknowledge = TIGHTEN_STOP
        venue.partial = (REDUCE, PARTIAL_REDUCTION)
        result = await manager.handle(_one_r_with_review_reduction())
        stop, reduction, trail = _decided_in_handle(journal, [TIGHTEN_STOP, REDUCE, ADD_TRAIL])
        assert reduction.step.quantity == D(3)
        assert _sent(venue) == [(TIGHTEN_STOP, 0), (REDUCE, 0), (ADD_TRAIL, 1)], STALE_TRAIL
        commands = _commands(journal)
        trail_id, trail_again_id = _of(commands, ADD_TRAIL)
        assert trail_id == trail.intent.intent_id
        trail_again = commands[trail_again_id]
        _assert_same_decision(trail_again, trail, version=1, quantity=D(8))
        assert trail_again.intent.leg == 6
        protection = trail_again.intent.protection
        assert protection is not None
        assert protection.stop is not None
        assert protection.stop.trigger_price == D(98)  # the stop in force: only acknowledged
        assert protection.trailing is not None
        assert protection.trailing.callback_rate == trail.step.callback_rate
        assert protection.trailing.activation_price == trail.step.activate_price
        sent = [stop.intent.intent_id, reduction.intent.intent_id, trail_again_id]
        assert _ids(venue.submits) == venue.writes == sent
        assert venue.journalled == [PREPARED, PREPARED, PREPARED]
        assert venue.stale == []
        assert not venue.refired
        # ONE commit after the partial fill ended the never-sent trail and journalled it again.
        swap = _first_holding(journal, trail_again_id)
        assert [(p.command.step.action, p.state) for p in swap.pending] == [
            (TIGHTEN_STOP, ACKNOWLEDGED),
            (REDUCE, ACKNOWLEDGED),
            (ADD_TRAIL, PREPARED),
        ]
        assert swap.completed_ids == (trail_id,)
        assert (swap.state.state_ver, swap.state.quantity) == (1, D(8))
        assert [(p.command.step.action, p.state, p.cumulative_filled) for p in result.pending] == [
            (TIGHTEN_STOP, ACKNOWLEDGED, D(0)),
            (REDUCE, ACKNOWLEDGED, PARTIAL_REDUCTION),
        ]
        assert result.completed_ids == (trail_id, trail_again_id)
        assert result.state.exchange_trail_placed
        assert (result.state.state_ver, result.state.stop, result.state.quantity) == (
            2,
            D(98),
            D(8),
        )
        assert venue.position == D(8)

    asyncio.run(scenario())


def test_handle_sends_the_trail_after_a_partial_reduction_at_the_new_version() -> None:
    _golden_trail_after_a_partial_reduction(PositionManager)


def test_mutant_only_rebasing_the_cancel_turns_the_partial_reduction_golden_red() -> None:
    """The lane head submits the trail as journalled at version 0 after the partial fill moved
    the version to 1: the strict port refuses it stale and the trailing order is never placed."""
    with pytest.raises(AssertionError, match=STALE_TRAIL):
        _golden_trail_after_a_partial_reduction(_OnlyCancelRebased)


def _golden_fallback_stop_after_a_partial_close(manager_type: type[PositionManager]) -> None:
    """[CLOSE, TIGHTEN_STOP] at version 0 at the hard deadline. The CLOSE fills 7 of the 10 at
    once (acknowledged, the rest working), which moves the version to 1 with 3 held. The fallback
    stop, journalled at 0 and never submitted, ends NOT_SENT in ONE commit that journals it again
    at version 1 under leg 5 (the same decided step); that one reaches the port and is confirmed
    (version 2): the remaining 3 are protected at break-even while the CLOSE works."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        venue.partial = (CLOSE, PARTIAL_CLOSE)
        result = await manager.handle(_deadline_at_one_r())
        close, stop = _decided_in_handle(journal, [CLOSE, TIGHTEN_STOP])
        assert close.step.quantity == D(10)
        assert stop.step.stop == BREAK_EVEN
        assert _sent(venue) == [(CLOSE, 0), (TIGHTEN_STOP, 1)], STALE_FALLBACK
        commands = _commands(journal)
        stop_id, stop_again_id = _of(commands, TIGHTEN_STOP)
        assert stop_id == stop.intent.intent_id
        _assert_same_decision(commands[stop_again_id], stop, version=1, quantity=D(3))
        assert commands[stop_again_id].intent.leg == 5
        close_id = close.intent.intent_id
        assert _ids(venue.submits) == venue.writes == [close_id, stop_again_id]
        assert venue.journalled == [PREPARED, PREPARED]
        assert venue.stale == []
        assert not venue.refired
        # ONE commit after the partial fill ended the never-sent stop and journalled it again.
        swap = _first_holding(journal, stop_again_id)
        assert [(p.command.step.action, p.state) for p in swap.pending] == [
            (CLOSE, ACKNOWLEDGED),
            (TIGHTEN_STOP, PREPARED),
        ]
        assert swap.completed_ids == (stop_id,)
        assert (swap.state.state_ver, swap.state.quantity, swap.closed) == (1, D(3), False)
        assert [(p.command.step.action, p.state, p.cumulative_filled) for p in result.pending] == [
            (CLOSE, ACKNOWLEDGED, PARTIAL_CLOSE)
        ]
        assert result.completed_ids == (stop_id, stop_again_id)
        assert (result.state.state_ver, result.state.stop, result.state.quantity) == (
            2,
            BREAK_EVEN,
            D(3),
        )
        assert not result.closed
        assert venue.position == D(3)

    asyncio.run(scenario())


def test_handle_sends_the_fallback_stop_after_a_partial_close_at_the_new_version() -> None:
    _golden_fallback_stop_after_a_partial_close(PositionManager)


def test_mutant_only_rebasing_the_cancel_turns_the_partial_close_golden_red() -> None:
    """The lane head submits the fallback stop as journalled at version 0 after the partial fill
    moved the version to 1: the strict port refuses it stale and the remaining 3 keep the entry
    stop while the CLOSE works."""
    with pytest.raises(AssertionError, match=STALE_FALLBACK):
        _golden_fallback_stop_after_a_partial_close(_OnlyCancelRebased)


def _golden_fallback_stop_ends_after_a_full_close(manager_type: type[PositionManager]) -> None:
    """[CLOSE, TIGHTEN_STOP] at version 0 at the hard deadline. The CLOSE fills all 10: the
    record closes at version 1. The fallback stop, journalled at 0 and never submitted, ends
    NOT_SENT in one commit without a successor: nothing reaches the port after flat."""

    async def scenario() -> None:
        manager, _, venue, journal = await _opened(manager_type)
        result = await manager.handle(_deadline_at_one_r())
        close, stop = _decided_in_handle(journal, [CLOSE, TIGHTEN_STOP])
        close_id, stop_id = close.intent.intent_id, stop.intent.intent_id
        assert _ids(venue.submits) == [close_id], AFTER_FLAT
        assert venue.writes == [close_id]
        assert venue.stale == []
        assert list(_commands(journal)) == [close_id, stop_id]
        ended = _first_completing(journal, stop_id)
        assert ended.pending == ()
        assert ended.closed
        assert ended.completed_ids == (close_id, stop_id)
        assert result == ended
        assert result.state.state_ver == 1
        assert venue.position == 0

    asyncio.run(scenario())


def test_handle_ends_the_fallback_stop_after_a_full_close_and_writes_nothing_after_flat() -> None:
    _golden_fallback_stop_ends_after_a_full_close(PositionManager)


def test_submit_closed_guard_also_stops_a_handle_with_old_cancel_only_rebasing() -> None:
    """The pre-submit closed check now also blocks this old send-order helper after flat.

    Restoring the old helper alone is equivalent behind that real guard, not a mutation kill.
    The independent concurrent-full-fill control exercises the closed check during Risk I/O.
    """
    _golden_fallback_stop_ends_after_a_full_close(_OnlyCancelRebased)


# ---------------------------------------------------------------------------------------------
# External NOT_SENT is a transport observation, not completion of a decided management action.
# ---------------------------------------------------------------------------------------------


class _NotSentVenue(_StrictVenue):
    """Refuse the selected action without a write, with a monotone observation cursor.

    Every blocked submit returns NOT_SENT until the test explicitly permits it. The separate
    ``interrupt`` case raises before dispatch so the same observation can arrive through
    ``PositionManager.progress`` instead of a submit reply. No retry is hidden in this port.
    """

    def __init__(self, journal: _Journal, *, action: ManageAction) -> None:
        super().__init__(journal, position=D(10))
        self.blocked: ManageAction | None = action
        self.interrupt = False
        self.sequences: dict[str, int] = {}

    def observation(self, intent_id: str) -> ExecutionProgress:
        sequence = self.sequences.get(intent_id, -1) + 1
        self.sequences[intent_id] = sequence
        return ExecutionProgress(
            intent_id=intent_id, sequence=sequence, state=DispatchState.NOT_SENT
        )

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        if command.step.action is self.blocked:
            assert answer.verdict.intent_id == intent_id
            pending = next(
                item
                for item in self.journal.rows[TRADE_ID].pending
                if item.command.intent.intent_id == intent_id
            )
            self.submits.append(deepcopy(command))
            self.journalled.append(pending.state)
            if self.interrupt:
                self.interrupt = False
                raise _TransportError(dispatched=False)
            return self.observation(intent_id)
        progress = await super().submit(command, answer)
        observation = self.observation(intent_id)
        progress = replace(progress, sequence=observation.sequence)
        self.book[intent_id] = progress
        return progress

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        progress = await super().status(command)
        return replace(progress, sequence=self.observation(intent_id).sequence)


async def _not_sent_runtime(
    action: ManageAction,
) -> tuple[PositionManager, _Risk, _NotSentVenue, ManagementEvent]:
    clock, journal = _Clock(), _Journal()
    risk = _Risk(journal)
    venue = _NotSentVenue(journal, action=action)
    manager = PositionManager(
        clock=clock,
        risk=risk,
        execution=venue,
        journal=journal,
        stop_interval_ns=INTERVAL_NS,
    )
    await manager.open(_reduction_trade() if action is REDUCE else _trade())
    if action is REDUCE:
        event = _event(mark="100")
        event = _review_reduction(event)
    else:
        clock.now = FILL_NS + HOLD_NS
        event = (
            _deadline_with_a_working_entry()
            if action is CANCEL_ENTRY
            else _event(kind=EventKind.DEADLINE, mark="100")
        )
    return manager, risk, venue, event


@pytest.mark.parametrize("delivery", ["submit", "progress"])
@pytest.mark.parametrize("action", [REDUCE, CLOSE, CANCEL_ENTRY])
def test_external_not_sent_keeps_the_decided_action_for_bounded_recovery(
    delivery: str, action: ManageAction
) -> None:
    """A transient refusal cannot consume a one-off reduction or a closed trade's cancel.

    Persistent NOT_SENT makes one attempt per explicit recovery, retaining the original
    command and hard deadline. A later successful recovery writes that same id exactly once.
    These are component ports; no P5 admission or native integration is claimed.
    """

    async def scenario() -> None:
        manager, risk, venue, event = await _not_sent_runtime(action)
        if delivery == "progress":
            venue.interrupt = True
            with pytest.raises(_TransportError):
                await manager.handle(event)
            command = venue.submits[-1]
            result = await manager.progress(TRADE_ID, venue.observation(command.intent.intent_id))
        else:
            result = await manager.handle(event)
            command = venue.submits[-1]
        intent_id = command.intent.intent_id
        assert command.step.action is action
        assert [item.command.intent.intent_id for item in result.pending] == [intent_id], (
            "external NOT_SENT lost the decided management action"
        )
        assert result.pending[0].state is DispatchState.NOT_SENT
        assert intent_id not in result.completed_ids
        assert result.closed is (action is CANCEL_ENTRY)
        deadline = result.state.hard_deadline_ns
        original = deepcopy(command)
        attempts = 1
        for _ in range(FAILED_RECOVERIES):
            result = await manager.recover(TRADE_ID)
            attempts += 1
            assert Counter(_ids(venue.submits))[intent_id] == attempts, (
                "persistent NOT_SENT must make one attempt per recovery"
            )
            assert result.pending[0].command == original
            assert result.pending[0].state is DispatchState.NOT_SENT
            assert intent_id not in result.completed_ids
            assert result.state.hard_deadline_ns == deadline
            assert sum(intent.intent_id == intent_id for intent in risk.calls) == attempts
            assert venue.writes.count(intent_id) == 0
        venue.blocked = None
        result = await manager.recover(TRADE_ID)
        assert result.pending == ()
        assert result.completed_ids.count(intent_id) == 1
        assert venue.writes.count(intent_id) == 1
        assert [item for item in venue.submits if item.intent.intent_id == intent_id] == [
            original
        ] * (attempts + 1)
        assert sum(intent.intent_id == intent_id for intent in risk.calls) == attempts + 1
        assert result.state.hard_deadline_ns == deadline
        assert venue.stale == []
        assert venue.refired == []
        assert venue.position == (D(7) if action is REDUCE else D(0))
        if action is CANCEL_ENTRY:
            assert venue.entry_order is None

    asyncio.run(scenario())


class _RestartAfterPartialCloseError(Exception):
    """The process stops after the actual partial-fill journal commit, before its stop step."""


class _CutBeforeFallback(PositionManager):
    async def _send_decided(
        self,
        record: ManagementRecord,
        intent_id: str,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        pending = next(
            item for item in record.pending if item.command.intent.intent_id == intent_id
        )
        if (
            pending.command.step.action is TIGHTEN_STOP
            and pending.command.state_ver != record.state.state_ver
            and not record.closed
        ):
            raise _RestartAfterPartialCloseError
        if journal_deadline_ns is None:
            return await super()._send_decided(record, intent_id)
        return await super()._send_decided(
            record, intent_id, journal_deadline_ns=journal_deadline_ns
        )


async def _interrupted_close(side: PositionDirection, mark: str, initial_stop: str) -> Runtime:
    trade = _trade()
    if side is PositionDirection.SHORT:
        document = trade.entry.model_dump(mode="json")
        document["action"] = IntentAction.ENTER_SHORT.value
        document["protection"]["stop"]["trigger_price"] = initial_stop
        trade = replace(
            trade,
            entry=TradeIntent.model_validate(document),
            profile=replace(trade.profile, side=side, stop=D(initial_stop)),
        )
    manager, clock, venue, journal = await _opened(_CutBeforeFallback, trade)
    venue.partial = (CLOSE, PARTIAL_CLOSE)
    event = _deadline_at_one_r()
    with pytest.raises(_RestartAfterPartialCloseError):
        await manager.handle(replace(event, facts=replace(event.facts, mark=D(mark))))
    return manager, clock, venue, journal


@pytest.mark.parametrize(
    ("side", "mark", "initial_stop"),
    [(PositionDirection.LONG, "102.5", "98"), (PositionDirection.SHORT, "97.5", "102")],
)
def test_recovery_keeps_the_fallback_stop_after_a_partial_close_with_remaining_quantity(
    side: PositionDirection, mark: str, initial_stop: str
) -> None:
    """The uninterrupted handle already has a golden; this stops at its durable fill boundary.

    On restart the old CLOSE remains acknowledged with seven filled and three held. Its stale,
    never-sent fallback must become a current-version stop for those three, without resending
    the CLOSE, losing its cumulative result or renewing the trade's hard deadline.
    """

    async def scenario() -> None:
        manager, clock, venue, journal = await _interrupted_close(side, mark, initial_stop)
        cut = manager.snapshot(TRADE_ID)
        close, stop = _decided_in_handle(journal, [CLOSE, TIGHTEN_STOP])
        close_id, stop_id = close.intent.intent_id, stop.intent.intent_id
        assert [(item.command.step.action, item.cumulative_filled) for item in cut.pending] == [
            (CLOSE, PARTIAL_CLOSE),
            (TIGHTEN_STOP, D(0)),
        ]
        assert (cut.state.state_ver, cut.remaining_quantity, cut.state.stop) == (
            1,
            D(3),
            D(initial_stop),
        )
        assert venue.writes == [close_id]
        risk = _Risk(journal)
        recovered = PositionManager(
            clock=clock,
            risk=risk,
            execution=venue,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        result = await recovered.recover(TRADE_ID)
        assert result.state.stop == stop.step.stop, "restart lost the decided fallback stop"
        commands = _commands(journal)
        assert _of(commands, TIGHTEN_STOP)[0] == stop_id
        (again_id,) = _of(commands, TIGHTEN_STOP)[1:]
        again = commands[again_id]
        assert again.state_ver == 1
        assert again.step == replace(stop.step, quantity=D(3))
        assert again.event_ref == stop.event_ref
        assert again.parent_decision_id == stop.parent_decision_id
        assert [intent.intent_id for intent in risk.calls] == [again_id]
        assert venue.statuses == [close_id, stop_id]
        assert _sent(venue) == [(CLOSE, 0), (TIGHTEN_STOP, 1)]
        assert venue.writes == [close_id, again_id]
        swap = _first_holding(journal, again_id)
        assert stop_id in swap.completed_ids
        assert any(
            item.command.intent.intent_id == again_id and item.state is PREPARED
            for item in swap.pending
        )
        assert [
            (item.command.intent.intent_id, item.cumulative_filled) for item in result.pending
        ] == [(close_id, PARTIAL_CLOSE)]
        assert result.completed_ids == (stop_id, again_id)
        assert result.state.hard_deadline_ns == cut.state.hard_deadline_ns
        assert result.remaining_quantity == venue.position == D(3)
        assert not result.closed
        assert venue.stale == venue.refired == []

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("side", "mark", "initial_stop"),
    [(PositionDirection.LONG, "102.5", "98"), (PositionDirection.SHORT, "97.5", "102")],
)
@pytest.mark.parametrize("extra_tightening", [False, True])
def test_recovery_never_replays_a_stop_that_current_protection_already_supersedes(
    side: PositionDirection, mark: str, initial_stop: str, *, extra_tightening: bool
) -> None:
    """A recovered journal may contain a later observed stop than an unsent old decision."""

    async def scenario() -> None:
        manager, clock, venue, journal = await _interrupted_close(side, mark, initial_stop)
        cut = manager.snapshot(TRADE_ID)
        close, stop = _decided_in_handle(journal, [CLOSE, TIGHTEN_STOP])
        assert stop.step.stop is not None
        current_stop = stop.step.stop
        if extra_tightening:
            current_stop += D(1) if side is PositionDirection.LONG else D(-1)
        # This test journal explicitly holds the newer reconciled protection observation. Its
        # state uses the same validated transition as a confirmed stop, not a second formula.
        observed = replace(
            cut,
            revision=cut.revision + 1,
            state=tighten_state_stop(cut.state, cut.trade.profile, current_stop),
        )
        journal.commit(cut.revision, observed)
        recovered = PositionManager(
            clock=clock,
            risk=_Risk(journal),
            execution=venue,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        result = await recovered.recover(TRADE_ID)
        assert result.state.stop == current_stop
        assert venue.writes == [close.intent.intent_id]
        assert result.completed_ids == (stop.intent.intent_id,)
        assert [item.command.intent.intent_id for item in result.pending] == [
            close.intent.intent_id
        ]
        assert result.remaining_quantity == D(3)
        assert result.state.hard_deadline_ns == cut.state.hard_deadline_ns

    asyncio.run(scenario())


class _PauseFirstRisk(_Risk):
    """Pause just the first Risk call, so an overtaking dependent call can expose itself."""

    def __init__(self, journal: _Journal) -> None:
        super().__init__(journal)
        self.entered = asyncio.Event()
        self.resume = asyncio.Event()
        self.paused = False

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        answer = await super().evaluate(intent)
        if not self.paused:
            self.paused = True
            self.entered.set()
            await self.resume.wait()
        return answer


class _PauseFirstSubmit(_StrictVenue):
    """Pause just the first submit before its write, leaving later submits observable."""

    def __init__(self, journal: _Journal) -> None:
        super().__init__(journal, position=D(10))
        self.entered = asyncio.Event()
        self.resume = asyncio.Event()
        self.paused = False

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        if not self.paused:
            self.paused = True
            self.entered.set()
            await self.resume.wait()
        return await super().submit(command, answer)


async def _begin_order_attempt(
    manager: PositionManager,
    event: ManagementEvent,
    blocker: _PauseFirstRisk | _PauseFirstSubmit,
    venue: _StrictVenue,
    *,
    requeue_first: bool,
) -> asyncio.Task[ManagementRecord]:
    if requeue_first:
        # A proven pre-dispatch failure leaves the original decision durable. Moving its state
        # version makes recovery replace the first id before that actual attempt is paused.
        blocker.paused = True
        venue.refuse = 1
        with pytest.raises(_TransportError):
            await manager.handle(event)
        await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)
        blocker.paused = False
        return asyncio.create_task(manager.recover(TRADE_ID))
    return asyncio.create_task(manager.handle(event))


@pytest.mark.parametrize("phase", ["risk", "submit"])
@pytest.mark.parametrize("first_action", [CLOSE, TIGHTEN_STOP])
@pytest.mark.parametrize("requeue_first", [False, True])
def test_concurrent_recovery_never_sends_a_dependent_step_while_first_attempt_runs(
    phase: str, first_action: ManageAction, *, requeue_first: bool
) -> None:
    """Actual concurrent recovery must retain CLOSE→cancel and stop→reduction order.

    The first command has a real in-flight Task in Risk or submit. Recovery can return without
    waiting, but it must not write the dependent second command ahead of that first attempt.
    Releasing the original attempt then lets the same handle finish the decision in order.
    """

    async def scenario() -> None:
        clock, journal = _Clock(), _Journal()
        blocker: _PauseFirstRisk | _PauseFirstSubmit
        risk: _Risk
        venue: _StrictVenue
        if phase == "risk":
            blocker = _PauseFirstRisk(journal)
            risk, venue = blocker, _StrictVenue(journal, position=D(10))
        else:
            blocker = _PauseFirstSubmit(journal)
            risk, venue = _Risk(journal), blocker
        manager = PositionManager(
            clock=clock,
            risk=risk,
            execution=venue,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        await manager.open(_trade() if first_action is CLOSE else _reduction_trade())
        if first_action is CLOSE:
            clock.now = FILL_NS + HOLD_NS
            event = _deadline_with_a_working_entry()
            actions = [CLOSE, CANCEL_ENTRY]
        else:
            event = _one_r_with_review_reduction()
            actions = [TIGHTEN_STOP, REDUCE]
        deciding = await _begin_order_attempt(
            manager, event, blocker, venue, requeue_first=requeue_first
        )
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await blocker.entered.wait()
                before = manager.snapshot(TRADE_ID)
                assert [
                    (item.command.step.action, item.command.decision_step)
                    for item in sorted(before.pending, key=lambda item: item.command.decision_step)
                ] == list(zip(actions, range(len(actions)), strict=True))
                recovered = await manager.recover(TRADE_ID)
                assert venue.writes == [], "dependent step overtook its active prerequisite"
                assert recovered.pending == before.pending
                assert recovered.completed_ids == before.completed_ids
                blocker.resume.set()
                result = await deciding
        finally:
            blocker.resume.set()
            if not deciding.done():
                deciding.cancel()
            await asyncio.gather(deciding, return_exceptions=True)
        commands = _commands(journal)
        assert [commands[intent_id].step.action for intent_id in venue.writes] == actions
        assert venue.stale == venue.refired == []
        assert result.pending == ()
        if first_action is CLOSE:
            assert result.closed
            assert venue.entry_order is None
        else:
            assert result.state.stop == BREAK_EVEN
            assert result.remaining_quantity == D(7)

    asyncio.run(scenario())


def _golden_stale_state_version_after_risk(manager_type: type[PositionManager]) -> None:
    """Reuse the ordinary partial-fill-during-Risk case with the strict execution port.

    A genuine ``filled(3)`` leaves seven held at version one while the original version-zero
    stop is still awaiting Risk. Admission must retain that exact pending command, allowing
    later status-proven recovery; stale execution refusal is not permission to lose the action.
    """

    async def scenario() -> None:
        clock, journal = _Clock(), _Journal()
        risk, venue = _PauseFirstRisk(journal), _StrictVenue(journal, position=D(10))
        manager = manager_type(
            clock=clock,
            risk=risk,
            execution=venue,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        await manager.open(_trade())
        deciding = asyncio.create_task(manager.handle(_event()))
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await risk.entered.wait()
                before = manager.snapshot(TRADE_ID)
                assert len(before.pending) == 1
                original = before.pending[0]
                assert original.command.step.action is TIGHTEN_STOP
                assert original.command.state_ver == before.state.state_ver == 0
                assert original.command.step.quantity == before.remaining_quantity == D(10)
                observed = await manager.filled(
                    TRADE_ID,
                    sequence=1,
                    event_ref="fill:during-risk",
                    quantity=D(3),
                )
                assert observed.state.state_ver == 1
                assert observed.remaining_quantity == D(7)
                assert not observed.closed
                assert observed.availability is ExecutionAvailability.ACTIVE
                assert observed.pending == before.pending
                assert venue.submits == []
                risk.resume.set()
                result = await deciding
        finally:
            risk.resume.set()
            requested_cancel = False
            if not deciding.done():
                requested_cancel = deciding.cancel()
            try:
                await deciding
            except asyncio.CancelledError:
                if not requested_cancel:
                    raise
        assert result.state == observed.state
        assert result.remaining_quantity == D(7)
        assert result.state.hard_deadline_ns == before.state.hard_deadline_ns
        assert result.pending == observed.pending, "stale state_ver crossed post-Risk admission"
        assert result.pending[0].command.intent.intent_id == original.command.intent.intent_id
        assert result.completed_ids == observed.completed_ids == ()
        assert risk.calls == [original.command.intent]
        assert venue.submits == []
        assert venue.writes == venue.stale == []
        assert result == manager.snapshot(TRADE_ID) == journal.rows[TRADE_ID]

    asyncio.run(scenario())


def test_stale_state_version_after_risk_keeps_the_original_request_durable() -> None:
    _golden_stale_state_version_after_risk(PositionManager)


def test_mutant_accepting_stale_state_version_after_risk_turns_the_golden_red() -> None:
    with pytest.raises(AssertionError, match="stale state_ver crossed post-Risk admission"):
        _golden_stale_state_version_after_risk(_stale_state_version_accepted())
