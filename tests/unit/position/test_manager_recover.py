"""OP16/OP18 recovery goldens: a decided exit proven NOT_SENT is never dropped (PP-8), nor the
cancel of a working entry decided with a CLOSE (PM-8: the exit is re-prepared and sent first, the
cancel after it at the version the exit's fill left), a re-based REDUCE never leaves dust (PP-4),
and the OP15 intent translation moved into ``trader_domain.manage_eval`` (PLN-5).

The recovery goldens drive the real ``PositionManager`` (``open``/``handle``/``recover``/
``filled``/``shorten``) with the in-memory journal and risk doubles of ``test_manager_runtime``
and ``_Venue``, an in-test ManagementExecutionPort double with an idempotent book of written ids
and one position. Each golden is a plain function so its mutant test can run the SAME body against
one in-test mutant of the subject and show it turns RED (lesson 81). The intent-translation goldens
pin ``management_intent`` and ``rebased_exit`` against
independently written values. Nothing here is a SimExchange, a P5 intake or native evidence. All
numbers are SYNTHETIC.
"""

import asyncio
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Any, ClassVar

import pytest

from tests.unit.position.support import FILL_NS, HOLD_NS, HOUR_NS, make_filters, make_profile
from tests.unit.position.test_manager_runtime import (
    INTERVAL_NS,
    _Clock,
    _event,
    _Journal,
    _management_command,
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
    PendingAction,
    PositionManager,
)
from trader_domain import manage_eval
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.manage_eval import (
    management_intent,
    rebased_exit,
    start_state,
)
from trader_domain.manage_vocab import (
    REASON_CATEGORY,
    STYLE_OF,
    ExitCategory,
    ManageAction,
    ManageFilters,
    ManageReason,
    ManageState,
    ManageStep,
    ReviewDirective,
    TrailSpec,
)
from trader_domain.risk_intent import NO_TARGET, IntentAction, OrderKind, TradeIntent, WorkingType
from trader_domain.risk_ports import GateAnswer

D = Decimal
QUIET = TrailSpec(exchange_trail=False)
SHARE = D("0.3")
"""The thesis-invalidated review reduces this share: 3 of the 10 units held."""
BREAK_EVEN = D("100.27")
"""PM-2 break-even of the support long (``test_manager_runtime``)."""
EXITS = frozenset({ManageAction.REDUCE, ManageAction.CLOSE})
SHORTER_NS = FILL_NS + HOLD_NS - 1
"""A shortened hard deadline: it bumps ``state_ver`` and nothing else."""
STEP_NS = 7 * NS_PER_S
"""How far the exchange clock moves before a recovery, so the re-prepared time is observable."""
DUST_MIN_QTY = D("0.010")
"""A minimum quantity above the step (0.001), so a step-aligned remainder can be dust."""

TIGHTEN_STOP = ManageAction.TIGHTEN_STOP
ADD_TRAIL = ManageAction.ADD_TRAIL
REDUCE = ManageAction.REDUCE
CLOSE = ManageAction.CLOSE
CANCEL_ENTRY = ManageAction.CANCEL_ENTRY


# ---------------------------------------------------------------------------------------------
# The venue double and the runtime
# ---------------------------------------------------------------------------------------------


class _TransportError(Exception):
    """A synthetic 429/503: ``dispatched`` says whether the venue applied the write first."""

    def __init__(self, *, dispatched: bool) -> None:
        super().__init__(f"synthetic transport fault (dispatched={dispatched})")
        self.dispatched = dispatched


class _Venue:
    """ManagementExecutionPort double: one position and an idempotent book of written ids.

    ``refuse`` fails that many next submits before dispatch; ``lose`` names an action whose next
    write the venue applies and then loses the reply of. Every submit records the dispatch state
    its id had in the journal at that moment (so PREPARED is proven durable before the call) and
    the pair (its ``state_ver``, the journalled record's ``state_ver``); a submit of an id the
    book already holds is a re-fire, answered from the book without a write. An exit fills at
    most the position; a larger request is recorded as oversize."""

    def __init__(self, journal: _Journal, *, position: Decimal) -> None:
        self.journal = journal
        self.position = position
        self.refuse = 0
        self.lose: ManageAction | None = None
        self.submits: list[ManagementRequest] = []
        self.journalled: list[DispatchState] = []
        self.versions: list[tuple[int, int]] = []
        self.statuses: list[str] = []
        self.writes: list[str] = []
        self.refired: list[str] = []
        self.oversize: list[str] = []
        self.book: dict[str, ExecutionProgress] = {}

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        assert answer.verdict.intent_id == intent_id
        row = self.journal.rows[TRADE_ID]
        saved = {p.command.intent.intent_id: p for p in row.pending}
        assert intent_id in saved, "a request was submitted before it was journalled"
        self.journalled.append(saved[intent_id].state)
        self.versions.append((command.state_ver, row.state.state_ver))
        self.submits.append(deepcopy(command))
        if self.refuse:
            self.refuse -= 1
            raise _TransportError(dispatched=False)
        if intent_id in self.book:
            self.refired.append(intent_id)
            return self.book[intent_id]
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
        filled = D(0)
        if step.action in EXITS:
            assert step.quantity is not None
            if step.quantity > self.position:
                self.oversize.append(intent_id)
            filled = min(step.quantity, self.position)
            self.position -= filled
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


Runtime = tuple[PositionManager, _Clock, _Venue, _Journal]


async def _opened(
    trade: ManagedTrade, manager_type: type[PositionManager] = PositionManager
) -> Runtime:
    clock, journal = _Clock(), _Journal()
    venue = _Venue(journal, position=trade.profile.quantity)
    manager = manager_type(
        clock=clock,
        risk=_Risk(journal),
        execution=venue,
        journal=journal,
        stop_interval_ns=INTERVAL_NS,
    )
    await manager.open(trade)
    return manager, clock, venue, journal


def _reduction_trade() -> ManagedTrade:
    """The support long with no exchange trail; a validated review supplies its reduction."""
    return replace(_trade(), profile=make_profile(trail=QUIET))


def _review_reduction(event: ManagementEvent, share: Decimal = SHARE) -> ManagementEvent:
    """One supported native review, with the event's actual position version and identity."""
    return replace(
        event,
        kind=EventKind.REVIEW,
        review=ReviewDirective(
            action=ManageAction.REDUCE,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=event.expected_state_ver,
            stop=None,
            reduce_fraction=share,
        ),
    )


def _decided(
    sequence: int, mark: str, version: int, *, share: Decimal | None = SHARE
) -> ManagementEvent:
    event = _event(sequence=sequence, mark=mark, version=version)
    return event if share is None else _review_reduction(event, share)


async def _stranded(
    manager: PositionManager, venue: _Venue, event: ManagementEvent
) -> ManagementRecord:
    """Handle ``event`` while the venue refuses its first submit before dispatch (a 429): every
    request of the evaluation stays journalled PREPARED behind it."""
    venue.refuse = 1
    with pytest.raises(_TransportError):
        await manager.handle(event)
    return manager.snapshot(TRADE_ID)


def _commands(journal: _Journal) -> dict[str, ManagementRequest]:
    """Every journalled command, as first journalled, in journal order."""
    commands: dict[str, ManagementRequest] = {}
    for row in journal.writes:
        for pending in row.pending:
            command = _management_command(pending)
            commands.setdefault(command.intent.intent_id, command)
    return commands


def _exit_ids(journal: _Journal) -> list[str]:
    return [i for i, command in _commands(journal).items() if command.step.action in EXITS]


def _pending_ids(record: ManagementRecord) -> set[str]:
    return {p.command.intent.intent_id for p in record.pending}


def _first_holding(journal: _Journal, intent_id: str) -> ManagementRecord:
    return next(row for row in journal.writes if intent_id in _pending_ids(row))


def _ids(commands: list[ManagementRequest]) -> list[str]:
    return [command.intent.intent_id for command in commands]


def _first_completing(journal: _Journal, intent_id: str) -> ManagementRecord:
    return next(row for row in journal.writes if intent_id in row.completed_ids)


# ---------------------------------------------------------------------------------------------
# Mutants of recover (each restores one defect)
# ---------------------------------------------------------------------------------------------


class _StaleExitDropped(PositionManager):
    """Mutant: the recover before PP-8, which ends a stale NOT_SENT exit by version."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            intent_id = old.command.intent.intent_id
            progress = await self._execution.status(_management_command(old))
            if progress.state is DispatchState.NOT_SENT:
                if old.command.state_ver != record.state.state_ver or record.closed:
                    record = self._apply(record, progress)
                elif record.availability is ExecutionAvailability.ACTIVE:
                    record = await self._submit(record, intent_id)
            else:
                record = self._apply(record, progress, expected_intent_id=intent_id)
        return deepcopy(record)


class _ExitBeforeProtection(PositionManager):
    """Mutant: a stale exit is re-prepared and sent where it is read, before later stops."""

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            intent_id = old.command.intent.intent_id
            progress = await self._execution.status(_management_command(old))
            stale = old.command.state_ver != record.state.state_ver
            if progress.state is not DispatchState.NOT_SENT:
                record = self._apply(record, progress, expected_intent_id=intent_id)
            elif stale and _management_command(old).step.action in EXITS and not record.closed:
                record, again = self._requeued(record, [(old, progress)])
                for again_id in again:
                    record = await self._submit(record, again_id)
            elif stale or record.closed:
                record = self._apply(record, progress)
            else:
                record = await self._submit(record, intent_id)
        return deepcopy(record)


class _ResentWithoutStatus(PositionManager):
    """Mutant: after the genuine first recovery loses its successor's reply, resend it unread."""

    _recovered_once = False

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        if not self._recovered_once:
            self._recovered_once = True
            if journal_deadline_ns is None:
                return await super().recover(trade_ref)
            return await super().recover(trade_ref, journal_deadline_ns=journal_deadline_ns)
        record = self._load(trade_ref)
        for old in tuple(record.pending):
            record = await self._submit(record, old.command.intent.intent_id)
        return deepcopy(record)


class _StaleCancelDropped(PositionManager):
    """Mutant: the NOT_SENT rule before the cancel fix, which ends a cancel of a working entry
    whose version moved or whose record closed (only a stale exit of an open record survives)."""

    @staticmethod
    def _unsent_fate(record: ManagementRecord, old: PendingAction) -> Any:
        fate = manager_module._UnsentFate
        if old.command.state_ver == record.state.state_ver and not record.closed:
            return fate.SEND
        if _management_command(old).step.action in EXITS and not record.closed:
            return fate.REPREPARE
        return fate.END


type Unsent = tuple[PendingAction, ExecutionProgress]
"""A pending request and the status that proved it NOT_SENT (``manager._Unsent``)."""


class _GroupedRecover(PositionManager):
    """Mutant: the recover of the round-4 lane head 0713d0593, which handles a cancel of a
    working entry like any other request. One of the current version is submitted where it is
    read, before the requests after it are read; a stale one is re-prepared in the group of the
    evaluation that decided it, the groups in the order of their first member, each group's exit
    first (its cancel first when ``cancel_first``). A cancel submit that keeps raising then holds
    back an exit journalled after it, or decided by a later evaluation. Each journal step is the
    product's ``_reprepared`` (``_requeued`` and the submit of its new ids while ACTIVE), as on
    the lane head."""

    cancel_first: ClassVar[bool] = False

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        del journal_deadline_ns  # This historical fault uses the synchronous journal double.
        fates = manager_module._UnsentFate
        record = self._load(trade_ref)
        stale: list[Unsent] = []
        for old in tuple(record.pending):
            intent_id = old.command.intent.intent_id
            progress = await self._execution.status(_management_command(old))
            if progress.intent_id != intent_id:
                raise ValueError("status answered a different intent")
            if progress.state is not DispatchState.NOT_SENT:
                record = self._apply(record, progress, expected_intent_id=intent_id)
                continue
            manager_module._check_never_sent(old, progress)
            fate = self._unsent_fate(record, old)
            if fate is fates.REPREPARE:
                stale.append((old, progress))
            elif fate is fates.END:
                record = self._apply(record, progress)
            elif record.availability is ExecutionAvailability.ACTIVE:
                record = await self._submit(record, intent_id)
        for group in manager_module._by_decision(stale):
            exits = [item for item in group if _management_command(item[0]).step.action is not CANCEL_ENTRY]
            cancels = [item for item in group if _management_command(item[0]).step.action is CANCEL_ENTRY]
            for part in (cancels, exits) if self.cancel_first else (exits, cancels):
                if part:
                    record = await self._reprepared(record, part)
        return deepcopy(record)


class _CancelBeforeClose(_GroupedRecover):
    """Mutant: the order before round 4, the cancel of a working entry ended, re-prepared and
    sent before the exit decided with it (so it carries the version before the exit's fill)."""

    cancel_first = True


def _one_group(items: Sequence[Unsent]) -> list[list[Unsent]]:
    """Mutant of ``_by_decision``: every stale request in ONE group, whatever decided it."""
    return [list(items)] if items else []


def _blind_load(monkeypatch: pytest.MonkeyPatch, **changes: Any) -> None:
    """Mutant: the journalled record is read with ``changes`` (a closed flag or a Guard
    ownership the recovery does not see)."""
    original = PositionManager._load

    def blind(self: PositionManager, trade_ref: str) -> ManagementRecord:
        return replace(original(self, trade_ref), **changes)

    monkeypatch.setattr(PositionManager, "_load", blind)


# ---------------------------------------------------------------------------------------------
# (1) A stop and the reduction decided with it, both stranded: protection first, then the
#     reduction re-prepared at the confirmed stop's version (the CRASH_LONG shape)
# ---------------------------------------------------------------------------------------------


def _golden_stop_then_stranded_reduction(manager_type: type[PositionManager]) -> None:
    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(_reduction_trade(), manager_type)
        held = await _stranded(manager, venue, _decided(0, "102.5", 0))
        stop, reduction = held.pending
        assert _management_command(stop).step.action is TIGHTEN_STOP
        assert _management_command(stop).step.stop == BREAK_EVEN
        assert _management_command(reduction).step.action is REDUCE
        assert _management_command(reduction).step.quantity == D(3)
        assert reduction.command.state_ver == 0
        stop_id = stop.command.intent.intent_id
        stranded_id = reduction.command.intent.intent_id
        clock.now += STEP_NS
        result = await manager.recover(TRADE_ID)
        exits = _exit_ids(journal)
        assert exits[0] == stranded_id
        assert len(exits) == 2
        again_id = exits[1]
        again = _commands(journal)[again_id]
        # Protection first: the stop was read, resent and confirmed; then the stranded reduction
        # was read (NOT_SENT, old version); its successor was the last request sent.
        assert venue.statuses == [stop_id, stranded_id]
        assert _ids(venue.submits) == [stop_id, stop_id, again_id]
        assert venue.writes == [stop_id, again_id]
        assert venue.journalled[-1] is DispatchState.PREPARED
        assert not venue.refired
        assert not venue.oversize
        # The same decided step, at the version the confirmed stop left, under a new leg id.
        assert again_id != stranded_id
        assert again.step == _management_command(reduction).step
        assert again.event_ref == reduction.command.event_ref
        assert again.parent_decision_id == reduction.command.parent_decision_id
        assert again.state_ver == 1
        assert again.created_ns == clock.now
        assert again.intent.action is IntentAction.REDUCE
        assert again.intent.leg == 7
        assert again.intent.reduce_fraction == SHARE
        # ONE commit ended the stranded id and journalled its successor, before the submit.
        swap = _first_holding(journal, again_id)
        assert stranded_id in swap.completed_ids
        assert stranded_id not in _pending_ids(swap)
        assert [p.state for p in swap.pending] == [DispatchState.PREPARED]
        assert result.pending == ()
        assert result.completed_ids == (stop_id, stranded_id, again_id)
        assert result.state.quantity == D(7)
        assert result.state.stop == BREAK_EVEN
        assert result.state.state_ver == 2
        assert not result.closed
        assert result.last_clock_ns == clock.now

    asyncio.run(scenario())


def test_recovery_sends_the_stop_then_a_reprepared_stranded_reduction() -> None:
    _golden_stop_then_stranded_reduction(PositionManager)


def test_mutant_dropping_the_stale_reduction_turns_the_stranded_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_stop_then_stranded_reduction(_StaleExitDropped)


# ---------------------------------------------------------------------------------------------
# (2) A stranded CLOSE whose version moved (a shortened deadline): re-prepared, flat at the end
# ---------------------------------------------------------------------------------------------


def _golden_stranded_close(manager_type: type[PositionManager]) -> None:
    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(_trade(), manager_type)
        clock.now = FILL_NS + HOLD_NS
        held = await _stranded(manager, venue, _event(kind=EventKind.DEADLINE, mark="100"))
        (close,) = held.pending
        assert _management_command(close).step.action is CLOSE
        assert _management_command(close).step.quantity == D(10)
        assert close.command.state_ver == 0
        stranded_id = close.command.intent.intent_id
        shortened = await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)
        assert shortened.state.state_ver == 1
        result = await manager.recover(TRADE_ID)
        exits = _exit_ids(journal)
        assert exits[0] == stranded_id
        assert len(exits) == 2
        again = _commands(journal)[exits[1]]
        assert venue.statuses == [stranded_id]
        assert venue.writes == [exits[1]]
        assert stranded_id not in venue.writes
        assert again.step == _management_command(close).step
        assert again.state_ver == 1
        assert again.intent.action is IntentAction.CLOSE
        assert again.intent.leg == 8
        assert again.intent.order_kind is OrderKind.MARKET
        assert again.intent.reduce_fraction is None
        assert result.closed
        assert result.remaining_quantity == 0
        assert result.pending == ()
        assert result.completed_ids == (stranded_id, exits[1])
        assert venue.position == 0

    asyncio.run(scenario())


def test_recovery_reprepares_a_stranded_close_and_ends_flat() -> None:
    _golden_stranded_close(PositionManager)


def test_mutant_dropping_the_stale_close_turns_the_close_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_stranded_close(_StaleExitDropped)


# ---------------------------------------------------------------------------------------------
# (3) The basis changed: an external fill moved the quantity through after_reduce. Measured
#     choice: clamp. The decided quantity is kept while it is a strict part of what is held; a
#     clamp that reaches the whole remaining position is a CLOSE of it. Never more than held.
# ---------------------------------------------------------------------------------------------

_BASIS_CASES: list[tuple[str, ManageAction, str, str | None, str]] = [
    # external fill, re-prepared action, its quantity, its intent fraction, mutant
    ("8", CLOSE, "2", None, "unchanged"),
    ("5", REDUCE, "3", "0.6", "always_close"),
]


def _golden_basis_changed(
    external: str, action: ManageAction, quantity: str, fraction: str | None
) -> None:
    async def scenario() -> None:
        manager, _, venue, journal = await _opened(_reduction_trade())
        held = await _stranded(manager, venue, _decided(0, "101", 0))
        (reduction,) = held.pending
        assert _management_command(reduction).step.action is REDUCE
        assert _management_command(reduction).step.quantity == D(3)
        venue.position -= D(external)
        after = await manager.filled(
            TRADE_ID, sequence=1, event_ref="fill:external", quantity=D(external)
        )
        assert after.state.quantity == D(10) - D(external)
        assert after.state.state_ver == 1
        result = await manager.recover(TRADE_ID)
        exits = _exit_ids(journal)
        assert len(exits) == 2
        again = _commands(journal)[exits[1]]
        assert again.step.action is action
        assert again.step.quantity == D(quantity)
        assert again.step.quantity <= after.state.quantity
        assert (again.step.reason, again.step.category) == (
            _management_command(reduction).step.reason,
            _management_command(reduction).step.category,
        )
        assert again.intent.action is IntentAction(action.value)
        assert again.intent.reduce_fraction == (None if fraction is None else D(fraction))
        assert again.state_ver == 1
        assert venue.writes == [exits[1]]
        assert not venue.oversize
        assert result.pending == ()
        if action is CLOSE:
            assert result.closed
            assert venue.position == 0
        else:
            assert not result.closed
            assert result.state.quantity == D(2)
            assert result.state.state_ver == 2

    asyncio.run(scenario())


@pytest.mark.parametrize(("external", "action", "quantity", "fraction", "mutant"), _BASIS_CASES)
def test_recovery_clamps_a_stale_reduction_to_the_quantity_held(
    external: str, action: ManageAction, quantity: str, fraction: str | None, mutant: str
) -> None:
    assert mutant in {"unchanged", "always_close"}
    _golden_basis_changed(external, action, quantity, fraction)


def _unchanged(step: ManageStep, _state: ManageState, _filters: ManageFilters) -> ManageStep:
    return step


def _always_close(step: ManageStep, state: ManageState, _filters: ManageFilters) -> ManageStep:
    return replace(step, action=CLOSE, style=STYLE_OF[CLOSE], quantity=state.quantity)


def _clamp_only(step: ManageStep, state: ManageState, _filters: ManageFilters) -> ManageStep:
    """Mutant: the re-base before the PP-4 fix (the lane head's rule), which clamps to the
    quantity held and ignores the minimum quantity, so a REDUCE can leave dust."""
    if step.action is CLOSE or (
        step.action is REDUCE and step.quantity is not None and step.quantity >= state.quantity
    ):
        return replace(step, action=CLOSE, style=STYLE_OF[CLOSE], quantity=state.quantity)
    if step.action is not REDUCE:
        raise ValueError("only a decided REDUCE or CLOSE is re-based")
    return replace(step)


@pytest.mark.parametrize(("external", "action", "quantity", "fraction", "mutant"), _BASIS_CASES)
def test_mutant_rebasing_turns_the_basis_golden_red(
    external: str,
    action: ManageAction,
    quantity: str,
    fraction: str | None,
    mutant: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``unchanged`` keeps the decided 3 against 2 held (the intent validator refuses the
    fraction above one); ``always_close`` closes 5 where the decided 3 still fits."""
    rebase = _unchanged if mutant == "unchanged" else _always_close
    monkeypatch.setattr(manager_module, "rebased_exit", rebase)
    with pytest.raises((AssertionError, ValueError)):
        _golden_basis_changed(external, action, quantity, fraction)


# ---------------------------------------------------------------------------------------------
# (3b) PP-4 on the re-base: a stale REDUCE that would leave less than the minimum quantity held
#      is re-prepared as a CLOSE of the whole remaining position, never left as dust
# ---------------------------------------------------------------------------------------------


def _golden_no_dust_on_reprepare() -> None:
    """A REDUCE of 3 decided on 10 held; an external fill of 6.995 leaves 3.005. Re-based, the
    REDUCE would leave 0.005, below the trade's minimum quantity 0.010: recovery re-prepares a
    CLOSE of 3.005 instead, and the position ends flat."""

    async def scenario() -> None:
        trade = replace(_reduction_trade(), filters=make_filters(min_qty=DUST_MIN_QTY))
        manager, _, venue, journal = await _opened(trade)
        held = await _stranded(manager, venue, _decided(0, "101", 0))
        (reduction,) = held.pending
        assert _management_command(reduction).step.action is REDUCE
        assert _management_command(reduction).step.quantity == D(3)
        venue.position -= D("6.995")
        after = await manager.filled(
            TRADE_ID, sequence=1, event_ref="fill:external", quantity=D("6.995")
        )
        assert after.state.quantity == D("3.005")
        assert after.state.state_ver == 1
        result = await manager.recover(TRADE_ID)
        exits = _exit_ids(journal)
        assert len(exits) == 2
        again = _commands(journal)[exits[1]]
        assert again.step.action is CLOSE
        assert again.step.style is STYLE_OF[CLOSE]
        assert again.step.quantity == D("3.005")
        assert (again.step.reason, again.step.category) == (
            _management_command(reduction).step.reason,
            _management_command(reduction).step.category,
        )
        assert again.intent.action is IntentAction.CLOSE
        assert again.intent.reduce_fraction is None
        assert again.state_ver == 1
        assert venue.writes == [exits[1]]
        assert not venue.oversize
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (reduction.command.intent.intent_id, exits[1])
        assert venue.position == 0

    asyncio.run(scenario())


def test_recovery_closes_a_stale_reduction_that_would_leave_dust() -> None:
    _golden_no_dust_on_reprepare()


def test_mutant_ignoring_the_minimum_quantity_turns_the_dust_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The lane head's re-base keeps the REDUCE of 3: 0.005 stays open at the venue."""
    monkeypatch.setattr(manager_module, "rebased_exit", _clamp_only)
    with pytest.raises(AssertionError):
        _golden_no_dust_on_reprepare()


# ---------------------------------------------------------------------------------------------
# (4) A closed record still ends the stale exit as before: no re-prepare, nothing sent
# ---------------------------------------------------------------------------------------------


def _golden_closed_record_ends_the_exit() -> None:
    async def scenario() -> None:
        manager, _, venue, journal = await _opened(_reduction_trade())
        held = await _stranded(manager, venue, _decided(0, "101", 0))
        (reduction,) = held.pending
        stranded_id = reduction.command.intent.intent_id
        await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)
        venue.position = D(0)
        flat = await manager.filled(TRADE_ID, sequence=1, event_ref="fill:flat", quantity=D(10))
        assert flat.closed
        result = await manager.recover(TRADE_ID)
        assert venue.statuses == [stranded_id]
        assert _ids(venue.submits) == [stranded_id]
        assert venue.writes == []
        assert _exit_ids(journal) == [stranded_id]
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (stranded_id,)

    asyncio.run(scenario())


def test_recovery_of_a_closed_record_ends_the_stale_exit_without_a_send() -> None:
    _golden_closed_record_ends_the_exit()


def test_mutant_blind_to_the_closed_flag_turns_the_closed_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _blind_load(monkeypatch, closed=False)
    with pytest.raises(AssertionError):
        _golden_closed_record_ends_the_exit()


# ---------------------------------------------------------------------------------------------
# (5) No duplicate across two recoveries: the successor's lost reply is read, never resent
# ---------------------------------------------------------------------------------------------


def _golden_no_duplicate_across_two_recoveries(manager_type: type[PositionManager]) -> None:
    async def scenario() -> None:
        manager, _, venue, journal = await _opened(_reduction_trade(), manager_type)
        held = await _stranded(manager, venue, _decided(0, "102.5", 0))
        stop, reduction = held.pending
        stop_id = stop.command.intent.intent_id
        stranded_id = reduction.command.intent.intent_id
        venue.lose = REDUCE
        with pytest.raises(_TransportError):
            await manager.recover(TRADE_ID)
        middle = manager.snapshot(TRADE_ID)
        (successor,) = middle.pending
        again_id = successor.command.intent.intent_id
        assert again_id != stranded_id
        assert successor.state is DispatchState.PREPARED
        assert venue.writes == [stop_id, again_id]
        read = len(venue.statuses)
        result = await manager.recover(TRADE_ID)
        assert venue.statuses[read:] == [again_id], "successor recovery skipped status before retry"
        assert venue.writes == [stop_id, again_id]
        assert _ids(venue.submits).count(again_id) == 1
        assert not venue.refired
        assert _exit_ids(journal) == [stranded_id, again_id]
        assert result.pending == ()
        assert result.completed_ids == (stop_id, stranded_id, again_id)
        assert result.state.quantity == D(7)
        assert result.state.state_ver == 2

    asyncio.run(scenario())


def test_two_recoveries_never_write_or_reprepare_an_exit_twice() -> None:
    _golden_no_duplicate_across_two_recoveries(PositionManager)


def test_mutant_resending_without_status_turns_the_duplicate_golden_red() -> None:
    with pytest.raises(AssertionError, match="successor recovery skipped status before retry"):
        _golden_no_duplicate_across_two_recoveries(_ResentWithoutStatus)


# ---------------------------------------------------------------------------------------------
# (6) Protection first: a stale reduction journalled BEFORE a pending stop is sent after it, at
#     the version the confirmed stop leaves (never a stale state_ver)
# ---------------------------------------------------------------------------------------------


def _golden_protection_first(manager_type: type[PositionManager]) -> None:
    async def scenario() -> None:
        manager, _, venue, journal = await _opened(_reduction_trade(), manager_type)
        first = await _stranded(manager, venue, _decided(0, "101", 0))
        (reduction,) = first.pending
        stranded_id = reduction.command.intent.intent_id
        await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)
        second = await _stranded(manager, venue, _decided(1, "102.5", 1, share=None))
        assert [_management_command(p).step.action for p in second.pending] == [REDUCE, TIGHTEN_STOP]
        stop = second.pending[1]
        stop_id = stop.command.intent.intent_id
        assert stop.command.state_ver == 1
        result = await manager.recover(TRADE_ID)
        exits = _exit_ids(journal)
        assert len(exits) == 2
        again_id = exits[1]
        again = _commands(journal)[again_id]
        assert venue.statuses == [stranded_id, stop_id]
        assert _ids(venue.submits) == [stranded_id, stop_id, stop_id, again_id]
        assert venue.writes == [stop_id, again_id]
        assert again.state_ver == 2
        assert again.intent.leg == 12
        assert again.step == _management_command(reduction).step
        assert result.pending == ()
        assert result.state.stop == BREAK_EVEN
        assert result.state.quantity == D(7)
        assert result.state.state_ver == 3

    asyncio.run(scenario())


def test_recovery_resends_protection_before_a_reprepared_reduction() -> None:
    _golden_protection_first(PositionManager)


def test_mutant_sending_the_exit_before_protection_turns_the_order_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_protection_first(_ExitBeforeProtection)


# ---------------------------------------------------------------------------------------------
# (7) While Guard owns the symbol the stale exit is re-prepared and journalled, never sent
# ---------------------------------------------------------------------------------------------


def _golden_guard_holds_the_reprepared_exit() -> None:
    async def scenario() -> None:
        manager, _, venue, journal = await _opened(_reduction_trade())
        held = await _stranded(manager, venue, _decided(0, "102.5", 0))
        stop, reduction = held.pending
        stop_id = stop.command.intent.intent_id
        stranded_id = reduction.command.intent.intent_id
        owned = await manager.handle(_event(sequence=1, kind=EventKind.PROTECTION_MISSING))
        assert owned.availability is ExecutionAvailability.EMERGENCY
        await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)
        result = await manager.recover(TRADE_ID)
        assert venue.statuses == [stop_id, stranded_id]
        assert _ids(venue.submits) == [stop_id]
        assert venue.writes == []
        protective, successor = result.pending
        assert [_management_command(item).step.action for item in result.pending] == [TIGHTEN_STOP, REDUCE]
        assert all(item.state is DispatchState.PREPARED for item in result.pending)
        assert all(item.command.state_ver == 1 for item in result.pending)
        assert _management_command(protective).step == _management_command(stop).step
        assert protective.command.intent.intent_id != stop_id
        assert protective.command.event_ref == stop.command.event_ref
        assert _exit_ids(journal) == [stranded_id, successor.command.intent.intent_id]
        assert _management_command(successor).step == _management_command(reduction).step
        assert successor.command.event_ref == reduction.command.event_ref
        swap = _first_holding(journal, protective.command.intent.intent_id)
        assert swap == _first_holding(journal, successor.command.intent.intent_id)
        assert swap.pending == result.pending
        assert result.availability is ExecutionAvailability.EMERGENCY
        assert result.completed_ids == (stop_id, stranded_id)
        assert result.remaining_quantity == held.remaining_quantity
        assert result.state.hard_deadline_ns == SHORTER_NS

    asyncio.run(scenario())


def test_recovery_journals_but_never_sends_a_reprepared_exit_while_guard_owns_it() -> None:
    _golden_guard_holds_the_reprepared_exit()


def test_mutant_blind_to_guard_ownership_turns_the_guard_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _blind_load(monkeypatch, availability=ExecutionAvailability.ACTIVE)
    with pytest.raises(AssertionError):
        _golden_guard_holds_the_reprepared_exit()


# ---------------------------------------------------------------------------------------------
# (7b) PM-8: a CLOSE goes out first, with the cancel of a working entry after it. Recovery never
#      ends that cancel because its version moved or its record closed: the closed trade is never
#      evaluated again, so an ended cancel would leave the entry order working with nothing
#      managing it. Every cancel waits until every exit of the recovery was sent; a stale one is
#      then re-prepared at the version the exits' fills left, so it is never sent stale and never
#      holds an exit back (PP-8; a cancel ahead of a later CLOSE: test_manager_exit_order).
# ---------------------------------------------------------------------------------------------


def _working(event: ManagementEvent) -> ManagementEvent:
    """``event`` while the entry order is still working: PM-8 adds its cancel to a CLOSE."""
    return replace(event, facts=replace(event.facts, entry_working=True))


async def _stranded_close_and_cancel(
    manager: PositionManager, clock: _Clock, venue: _Venue
) -> tuple[str, str, ManagementRecord]:
    """The hard deadline decides CLOSE plus the cancel of the working entry; the venue refuses
    the CLOSE's first submit before dispatch, so both stay journalled PREPARED at version 0."""
    clock.now = FILL_NS + HOLD_NS
    held = await _stranded(manager, venue, _working(_event(kind=EventKind.DEADLINE, mark="100")))
    close, cancel = held.pending
    assert _management_command(close).step.action is CLOSE
    assert _management_command(close).step.quantity == D(10)
    assert _management_command(cancel).step.action is CANCEL_ENTRY
    assert cancel.command.intent.target_ref == CLIENT_ORDER_ID
    assert close.command.state_ver == cancel.command.state_ver == 0
    assert close.command.event_ref == cancel.command.event_ref
    assert [p.state for p in held.pending] == [DispatchState.PREPARED, DispatchState.PREPARED]
    return close.command.intent.intent_id, cancel.command.intent.intent_id, held


def _golden_stale_close_and_its_cancel(manager_type: type[PositionManager]) -> None:
    """The version moved (a shortened deadline) under a stranded CLOSE and its cancel. The exit
    goes first: ONE commit ends the stranded CLOSE and journals its successor at version 1, which
    is sent and fills (the record closes, the version moves to 2); only then ONE commit ends the
    stranded cancel and journals its successor at version 2, which is sent. Every request reaches
    the venue at the version of the journalled record."""

    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(_trade(), manager_type)
        close_id, cancel_id, held = await _stranded_close_and_cancel(manager, clock, venue)
        assert (await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)).state.state_ver == 1
        clock.now += STEP_NS
        result = await manager.recover(TRADE_ID)
        commands = _commands(journal)
        assert list(commands)[:2] == [close_id, cancel_id]
        successors = list(commands)[2:]
        assert [commands[i].step.action for i in successors] == [CLOSE, CANCEL_ENTRY]
        close_again_id, cancel_again_id = successors
        # Both read; the CLOSE successor written first, then the cancel successor.
        assert venue.statuses == [close_id, cancel_id]
        assert _ids(venue.submits) == [close_id, close_again_id, cancel_again_id]
        assert venue.writes == [close_again_id, cancel_again_id]
        assert venue.journalled[-2:] == [DispatchState.PREPARED, DispatchState.PREPARED]
        assert venue.versions == [(0, 0), (1, 1), (2, 2)]
        assert not venue.refired
        assert not venue.oversize
        _assert_exit_then_cancel(
            held, commands[close_again_id], commands[cancel_again_id], now=clock.now
        )
        _assert_exit_then_cancel_commits(
            journal, (close_id, cancel_id), (close_again_id, cancel_again_id)
        )
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (close_id, close_again_id, cancel_id, cancel_again_id)
        assert venue.position == 0

    asyncio.run(scenario())


def _assert_exit_then_cancel(
    held: ManagementRecord,
    close_again: ManagementRequest,
    cancel_again: ManagementRequest,
    *,
    now: int,
) -> None:
    """The same decided steps for the same decision under new leg ids: the CLOSE at version 1,
    the cancel at version 2 (the one the CLOSE's fill left), both created at ``now``."""
    close, cancel = held.pending
    for again, old in ((close_again, close), (cancel_again, cancel)):
        assert again.step == _management_command(old).step
        assert again.event_ref == old.command.event_ref
        assert again.parent_decision_id == old.command.parent_decision_id
        assert again.created_ns == now
        assert again.intent.intent_id != old.command.intent.intent_id
    assert close_again.state_ver == 1
    assert close_again.intent.action is IntentAction.CLOSE
    assert close_again.intent.leg == 8
    assert cancel_again.state_ver == 2
    assert cancel_again.intent.action is IntentAction.CANCEL_ENTRY
    assert cancel_again.intent.target_ref == CLIENT_ORDER_ID
    assert cancel_again.intent.leg == 14


def _assert_exit_then_cancel_commits(
    journal: _Journal, stranded: tuple[str, str], successors: tuple[str, str]
) -> None:
    """ONE commit ended the stranded CLOSE and journalled its successor while the stranded cancel
    stayed pending as it was; after the CLOSE's fill closed the record, ONE commit ended the
    stranded cancel and journalled its successor."""
    close_id, cancel_id = stranded
    close_again_id, cancel_again_id = successors
    exit_swap = _first_holding(journal, close_again_id)
    assert [p.command.intent.intent_id for p in exit_swap.pending] == [cancel_id, close_again_id]
    assert [p.state for p in exit_swap.pending] == [DispatchState.PREPARED] * 2
    assert exit_swap.completed_ids == (close_id,)
    assert not exit_swap.closed
    assert exit_swap.state.state_ver == 1
    cancel_swap = _first_holding(journal, cancel_again_id)
    assert [p.command.intent.intent_id for p in cancel_swap.pending] == [cancel_again_id]
    assert [p.state for p in cancel_swap.pending] == [DispatchState.PREPARED]
    assert cancel_swap.completed_ids == (close_id, close_again_id, cancel_id)
    assert cancel_swap.closed
    assert cancel_swap.state.state_ver == 2
    assert _first_completing(journal, cancel_again_id).closed


def test_recovery_reprepares_a_stale_close_with_its_cancel_and_sends_the_close_first() -> None:
    _golden_stale_close_and_its_cancel(PositionManager)


def test_mutant_dropping_the_stale_cancel_turns_the_close_and_cancel_golden_red() -> None:
    """The drop the round-4 fix removed: the CLOSE is re-prepared and fills; the cancel is never
    sent."""
    with pytest.raises(AssertionError):
        _golden_stale_close_and_its_cancel(_StaleCancelDropped)


def test_mutant_sending_the_cancel_first_turns_the_close_and_cancel_golden_red() -> None:
    """The order before round 4. No submit raises in this golden: the actual cause of the RED is
    that the cancel's successor is journalled and written first, at version 1, before the CLOSE's
    successor and its fill (which move the version to 2): the successor-order assertion [CLOSE,
    CANCEL_ENTRY] fails first (the cancel's version would also be 1, not 2). The case where a
    cancel submit keeps raising and holds the CLOSE back is ``test_manager_exit_order`` section
    (2)."""
    with pytest.raises(AssertionError):
        _golden_stale_close_and_its_cancel(_CancelBeforeClose)


def _golden_cancel_after_a_close_filled_in_recovery(manager_type: type[PositionManager]) -> None:
    """Both still at the current version: recovery resends the CLOSE, which fills, closes the
    record and bumps the version; the cancel, now stale, is re-prepared at that version and sent
    (it never ends because the record closed)."""

    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(_trade(), manager_type)
        close_id, cancel_id, held = await _stranded_close_and_cancel(manager, clock, venue)
        cancel = held.pending[1]
        result = await manager.recover(TRADE_ID)
        commands = _commands(journal)
        assert list(commands)[:2] == [close_id, cancel_id]
        successors = list(commands)[2:]
        assert [commands[i].step.action for i in successors] == [CANCEL_ENTRY]
        (cancel_again_id,) = successors
        cancel_again = commands[cancel_again_id]
        assert venue.statuses == [close_id, cancel_id]
        assert _ids(venue.submits) == [close_id, close_id, cancel_again_id]
        assert venue.writes == [close_id, cancel_again_id]
        assert venue.versions == [(0, 0), (0, 0), (1, 1)]
        assert not venue.refired
        assert cancel_again.step == _management_command(cancel).step
        assert cancel_again.event_ref == cancel.command.event_ref
        assert cancel_again.state_ver == 1
        assert cancel_again.intent.target_ref == CLIENT_ORDER_ID
        assert cancel_again.intent.leg == 9
        swap = _first_holding(journal, cancel_again_id)
        assert swap.closed
        assert swap.completed_ids == (close_id, cancel_id)
        assert [p.state for p in swap.pending] == [DispatchState.PREPARED]
        assert result.closed
        assert result.state.state_ver == 1
        assert result.pending == ()
        assert result.completed_ids == (close_id, cancel_id, cancel_again_id)

    asyncio.run(scenario())


def test_recovery_sends_the_cancel_after_its_close_filled_and_closed_the_record() -> None:
    _golden_cancel_after_a_close_filled_in_recovery(PositionManager)


def test_mutant_dropping_the_stale_cancel_turns_the_filled_close_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_cancel_after_a_close_filled_in_recovery(_StaleCancelDropped)


def _golden_cancel_of_a_record_the_stop_closed(manager_type: type[PositionManager]) -> None:
    """The exchange stop flattened the position (``filled`` keeps the version): the stranded
    CLOSE ends without a send, and the cancel of the current version is retried under its own
    id (proven NOT_SENT), never re-prepared and never dropped."""

    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(_trade(), manager_type)
        close_id, cancel_id, _ = await _stranded_close_and_cancel(manager, clock, venue)
        venue.position = D(0)
        flat = await manager.filled(TRADE_ID, sequence=1, event_ref="fill:stop", quantity=D(10))
        assert flat.closed
        assert flat.state.state_ver == 0
        result = await manager.recover(TRADE_ID)
        assert venue.statuses == [close_id, cancel_id]
        assert _ids(venue.submits) == [close_id, cancel_id]
        assert venue.writes == [cancel_id]
        assert list(_commands(journal)) == [close_id, cancel_id]
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (close_id, cancel_id)

    asyncio.run(scenario())


def test_recovery_of_a_record_the_stop_closed_still_sends_the_cancel() -> None:
    _golden_cancel_of_a_record_the_stop_closed(PositionManager)


def test_mutant_dropping_the_cancel_of_a_closed_record_turns_its_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_cancel_of_a_record_the_stop_closed(_StaleCancelDropped)


# ---------------------------------------------------------------------------------------------
# (7c) Two deciding evaluations stale in one recovery: each is one group (``_by_decision``). The
#      stale REDUCE of the first is covered by the stale CLOSE of the second, still pending, so
#      it ends without a successor; the CLOSE is re-prepared once and flattens the position.
# ---------------------------------------------------------------------------------------------


async def _stranded_reduction_then_close(
    manager: PositionManager, clock: _Clock, venue: _Venue
) -> tuple[PendingAction, PendingAction]:
    """E0 decides a REDUCE of 3 at version 0 and E1 (after a version bump) a CLOSE of 10 at
    version 1; the venue refuses each first submit before dispatch, so both stay PREPARED. The
    version moves again before the recovery."""
    first = await _stranded(manager, venue, _decided(0, "101", 0))
    (reduction,) = first.pending
    assert (await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS)).state.state_ver == 1
    clock.now = FILL_NS + HOLD_NS
    event = _event(sequence=1, kind=EventKind.DEADLINE, mark="100", version=1)
    second = await _stranded(manager, venue, event)
    assert [_management_command(p).step.action for p in second.pending] == [REDUCE, CLOSE]
    close = second.pending[1]
    assert (reduction.command.state_ver, reduction.command.event_ref) == (0, "event:0")
    assert _management_command(reduction).step.quantity == D(3)
    assert (close.command.state_ver, close.command.event_ref) == (1, "event:1")
    assert _management_command(close).step.quantity == D(10)
    bumped = await manager.shorten(TRADE_ID, deadline_ns=SHORTER_NS - 1)
    assert bumped.state.state_ver == 2
    clock.now += STEP_NS
    return reduction, close


def _golden_two_stale_evaluations() -> None:
    async def scenario() -> None:
        manager, clock, venue, journal = await _opened(_reduction_trade())
        reduction, close = await _stranded_reduction_then_close(manager, clock, venue)
        reduce_id = reduction.command.intent.intent_id
        close_id = close.command.intent.intent_id
        result = await manager.recover(TRADE_ID)
        exits = _exit_ids(journal)
        assert exits[:2] == [reduce_id, close_id]
        assert len(exits) == 3
        again_id = exits[2]
        again = _commands(journal)[again_id]
        assert venue.statuses == [reduce_id, close_id]
        assert _ids(venue.submits) == [reduce_id, close_id, again_id]
        assert venue.writes == [again_id]
        assert venue.versions[-1] == (2, 2)
        assert not venue.refired
        assert not venue.oversize
        assert again.step == _management_command(close).step
        assert again.event_ref == close.command.event_ref
        assert again.state_ver == 2
        assert again.intent.action is IntentAction.CLOSE
        assert again.intent.leg == 13
        # The REDUCE ended in a commit of its own, with the stale CLOSE still pending: no successor.
        ended = _first_completing(journal, reduce_id)
        assert _pending_ids(ended) == {close_id}
        assert ended.completed_ids == (reduce_id,)
        assert result.closed
        assert result.pending == ()
        assert result.completed_ids == (reduce_id, close_id, again_id)
        assert venue.position == 0

    asyncio.run(scenario())


def test_recovery_ends_a_stale_reduction_a_later_stale_close_covers() -> None:
    _golden_two_stale_evaluations()


def test_mutant_grouping_every_stale_request_together_turns_the_two_group_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One group re-prepares the REDUCE and the CLOSE side by side: two exit writes, and the
    CLOSE of 10 meets 7 held (oversize)."""
    monkeypatch.setattr(manager_module, "_by_decision", _one_group)
    with pytest.raises(AssertionError):
        _golden_two_stale_evaluations()


# ---------------------------------------------------------------------------------------------
# (8) The intent translation moved to manage_eval (PLN-5): independently written expectations
# ---------------------------------------------------------------------------------------------

NOW_NS = FILL_NS + HOUR_NS
TRIGGER = "event:7"
EXPECTED: dict[ManageAction, tuple[IntentAction, int, OrderKind | None]] = {
    # action at state_ver 1: (P4 intent action, leg = 1 x 5 + member index, order kind)
    TIGHTEN_STOP: (IntentAction.MOVE_PROTECTION, 5, None),
    ADD_TRAIL: (IntentAction.MOVE_PROTECTION, 6, None),
    REDUCE: (IntentAction.REDUCE, 7, OrderKind.MARKET),
    CLOSE: (IntentAction.CLOSE, 8, OrderKind.MARKET),
    CANCEL_ENTRY: (IntentAction.CANCEL_ENTRY, 9, None),
}
Translate = Callable[..., TradeIntent]


def _step(action: ManageAction, **fields: Any) -> ManageStep:
    base: dict[str, Any] = {
        "reason": ManageReason.TIME_STOP_HIT,
        "category": REASON_CATEGORY[ManageReason.TIME_STOP_HIT],
        "stop": None,
        "quantity": D(10),
        "activate_price": None,
        "callback_rate": None,
    }
    return ManageStep(action=action, style=STYLE_OF[action], **(base | fields))


def _steps() -> dict[ManageAction, ManageStep]:
    return {
        TIGHTEN_STOP: _step(
            TIGHTEN_STOP, reason=ManageReason.BREAK_EVEN, category=None, stop=BREAK_EVEN
        ),
        ADD_TRAIL: _step(
            ADD_TRAIL,
            reason=ManageReason.TRAIL_ADDED,
            category=None,
            activate_price=D(103),
            callback_rate=D("0.044"),
        ),
        REDUCE: _step(
            REDUCE,
            reason=ManageReason.REVIEW_INVALIDATED,
            category=REASON_CATEGORY[ManageReason.REVIEW_INVALIDATED],
            quantity=D(3),
        ),
        CLOSE: _step(CLOSE),
        CANCEL_ENTRY: _step(CANCEL_ENTRY, quantity=None),
    }


def _held(**changes: Any) -> ManageState:
    return replace(start_state(make_profile(trail=QUIET), fill_ns=FILL_NS), **changes)


def _translate(translate: Translate, step: ManageStep, state: ManageState) -> TradeIntent:
    return translate(
        _trade().entry,
        trade_ref=TRADE_ID,
        entry_client_id=CLIENT_ORDER_ID,
        state=state,
        step=step,
        trigger_ref=TRIGGER,
        now_ns=NOW_NS,
    )


def _assert_identity(intent: TradeIntent, action: ManageAction, entry: TradeIntent) -> None:
    """The action, leg and order of ``action``; the entry's identity; no entry-only field."""
    kind, leg, order = EXPECTED[action]
    assert type(intent) is TradeIntent
    assert intent.action is kind
    assert intent.leg == leg
    assert intent.order_kind is order
    assert intent.trade_ref == TRADE_ID
    assert intent.trigger_ref == TRIGGER
    assert intent.created_utc_ns == NOW_NS
    assert intent.decision_id == entry.decision_id
    assert intent.origin is entry.origin
    assert (intent.book, intent.venue, intent.symbol) == (entry.book, entry.venue, entry.symbol)
    assert intent.target_ref == (CLIENT_ORDER_ID if action is CANCEL_ENTRY else NO_TARGET)
    assert (intent.entry_price, intent.time_in_force, intent.sizing) == (None, None, None)
    assert (intent.leverage_request, intent.margin_type_pref) == (None, None)
    assert intent.invalidation_price is None
    assert (intent.authority_ref, intent.authority_kind, intent.authority_scope) == (
        None,
        None,
        None,
    )
    assert intent.authority_valid_until_utc_ns is None


def _golden_translation(translate: Translate) -> None:
    entry = _trade().entry
    state = _held(state_ver=1)
    intents = {action: _translate(translate, step, state) for action, step in _steps().items()}
    for action, intent in intents.items():
        _assert_identity(intent, action, entry)
    _assert_shapes(intents, entry)
    _assert_versions_and_rounding(translate)


def _assert_shapes(intents: dict[ManageAction, TradeIntent], entry: TradeIntent) -> None:
    """The protection of the two MOVE_PROTECTION intents, the REDUCE fraction, distinct ids."""
    stop, trail = intents[TIGHTEN_STOP].protection, intents[ADD_TRAIL].protection
    assert stop is not None
    assert stop.stop is not None
    assert stop.stop.trigger_price == BREAK_EVEN
    assert stop.stop.working_type is WorkingType.MARK_PRICE
    assert stop.take_profits == ()
    assert stop.trailing is None
    assert trail is not None
    assert trail.stop is not None
    assert trail.trailing is not None
    assert trail.stop.trigger_price == D(98)  # the stop in force: the trail never replaces it
    assert trail.trailing.activation_price == D(103)
    assert trail.trailing.callback_rate == D("0.044")
    assert intents[TIGHTEN_STOP].timeframe == intents[ADD_TRAIL].timeframe == entry.timeframe
    assert intents[REDUCE].reduce_fraction == SHARE
    assert intents[CLOSE].reduce_fraction is None
    for action in (REDUCE, CLOSE, CANCEL_ENTRY):
        assert intents[action].protection is None
        assert intents[action].timeframe is None
    assert len({intent.intent_id for intent in intents.values()}) == len(intents)


def _assert_versions_and_rounding(translate: Translate) -> None:
    """A later state version is a new intent; a repeating fraction rounds DOWN; a cancel needs
    the owned entry client id."""
    reduction = _steps()[REDUCE]
    earlier = _translate(translate, reduction, _held(state_ver=1))
    later = _translate(translate, reduction, _held(state_ver=2))
    assert later.leg == 12
    assert later.intent_id != earlier.intent_id
    # 3 of 7 held: rounded DOWN to DECIMAL_MAX_DIGITS (40) significant digits.
    sevenths = _translate(translate, reduction, _held(quantity=D(7)))
    assert sevenths.reduce_fraction == D("0.4285714285714285714285714285714285714285")
    with pytest.raises(ValueError, match="owned entry client id"):
        translate(
            _trade().entry,
            trade_ref=TRADE_ID,
            entry_client_id=None,
            state=_held(),
            step=_steps()[CANCEL_ENTRY],
            trigger_ref=TRIGGER,
            now_ns=NOW_NS,
        )


def test_management_intent_translates_every_action_through_the_real_validator() -> None:
    assert NO_TARGET == "NONE"
    _golden_translation(management_intent)


def _leg_without_version(entry: TradeIntent, **fields: Any) -> TradeIntent:
    return management_intent(entry, **(fields | {"state": replace(fields["state"], state_ver=0)}))


def test_mutant_leg_without_the_state_version_turns_the_translation_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_translation(_leg_without_version)


def test_mutant_fraction_rounded_half_even_turns_the_translation_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def half_even(quantity: Decimal, held: Decimal) -> Decimal:
        with localcontext(Context(prec=DECIMAL_MAX_DIGITS, rounding=ROUND_HALF_EVEN)):
            return quantity / held

    monkeypatch.setattr(manage_eval, "_reduce_fraction", half_even)
    with pytest.raises(AssertionError):
        _golden_translation(management_intent)


Rebase = Callable[[ManageStep, ManageState, ManageFilters], ManageStep]


def _golden_rebase(rebase: Rebase) -> None:
    steps = _steps()
    reduction, close = steps[REDUCE], steps[CLOSE]
    held, filters = _held(), make_filters()
    assert rebase(reduction, held, filters) == reduction
    assert rebase(close, held, filters) == close
    assert rebase(reduction, _held(quantity=D("5.000")), filters) == reduction
    for remaining in ("2.000", "3"):
        clamped = rebase(reduction, _held(quantity=D(remaining)), filters)
        assert clamped.action is CLOSE
        assert clamped.style is STYLE_OF[CLOSE]
        assert clamped.quantity == D(remaining)
        assert (clamped.reason, clamped.category) == (reduction.reason, reduction.category)
    assert rebase(close, _held(quantity=D("2.000")), filters).quantity == D(2)
    _assert_no_dust(rebase)
    for action in (TIGHTEN_STOP, ADD_TRAIL, CANCEL_ENTRY):
        with pytest.raises(ValueError, match="only a decided REDUCE or CLOSE"):
            rebase(steps[action], held, filters)


def _assert_no_dust(rebase: Rebase) -> None:
    """PP-4: a REDUCE of 3 that would leave less than ``min_qty`` held is a CLOSE of all of it;
    exactly ``min_qty`` left keeps the REDUCE; ``min_qty`` 0 switches off the dust half only,
    never the clamp to the quantity held."""
    reduction = _steps()[REDUCE]
    dusty = make_filters(min_qty=DUST_MIN_QTY)
    closed = rebase(reduction, _held(quantity=D("3.005")), dusty)
    assert closed.action is CLOSE
    assert closed.style is STYLE_OF[CLOSE]
    assert closed.quantity == D("3.005")
    assert (closed.reason, closed.category) == (reduction.reason, reduction.category)
    assert rebase(reduction, _held(quantity=D("3.010")), dusty) == reduction
    assert rebase(reduction, _held(quantity=D("3.005")), make_filters()) == reduction
    disabled = make_filters(min_qty=D(0))
    assert rebase(reduction, _held(quantity=D("3.001")), disabled) == reduction
    assert rebase(reduction, _held(quantity=D(3)), disabled).action is CLOSE


def test_rebased_exit_clamps_to_the_quantity_held_and_never_adds() -> None:
    _golden_rebase(rebased_exit)


def test_mutant_without_the_clamp_turns_the_rebase_golden_red() -> None:
    with pytest.raises(AssertionError):
        _golden_rebase(_unchanged)


def test_mutant_ignoring_the_minimum_quantity_turns_the_rebase_golden_red() -> None:
    """M10-33 (dust left): the lane head's rule keeps the REDUCE of 3 against 3.005 held."""
    with pytest.raises(AssertionError):
        _golden_rebase(_clamp_only)
