"""P11 runtime tests: durable ordering, lost replies and observed effects.

The ports below are in-memory test doubles. They make no venue, journal adapter,
HTTP integration or phase-acceptance claim. OP15's existing builders and numeric
oracles are retained; this module exercises the new runtime boundaries only.
"""

import asyncio
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from typing import Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    HOUR_NS,
    funding,
    make_facts,
    make_filters,
    make_profile,
    r_target,
    reading,
)
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID, intent_document, make_verdict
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
from trader_domain.clock import NS_PER_S
from trader_domain.manage_vocab import (
    ContinuousFundingFacts,
    EvidenceKind,
    ExitCategory,
    HoldNote,
    ManageAction,
    ReviewDirective,
    ReviewOutcome,
    TpSlice,
    TrailSpec,
    Truth,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentAction, IntentEffect, IntentOrigin, TradeIntent
from trader_domain.risk_money import FundingCaps, FundingModel, HourlyFunding
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import FeasibilityAnswer, VerdictDecision

D = Decimal
INTERVAL_NS = 60 * NS_PER_S


class _Clock:
    def __init__(self) -> None:
        self.now = FILL_NS + HOUR_NS

    def corrected_utc_ns(self) -> int:
        return self.now


class _Journal:
    def __init__(self) -> None:
        self.rows: dict[str, ManagementRecord] = {}
        self.writes: list[ManagementRecord] = []
        self.fail = False

    def load(self, trade_ref: str) -> ManagementRecord | None:
        return deepcopy(self.rows.get(trade_ref))

    def commit(self, expected_revision: int | None, record: ManagementRecord) -> None:
        if self.fail:
            raise OSError("synthetic journal failure")
        old = self.rows.get(record.trade.trade_ref)
        actual = old.revision if old is not None else None
        if actual != expected_revision:
            raise ValueError("synthetic CAS conflict")
        self.rows[record.trade.trade_ref] = deepcopy(record)
        self.writes.append(deepcopy(record))


def _management_command(pending: PendingAction) -> ManagementRequest:
    """A legacy management fixture must produce its actual request family."""
    command = pending.command
    assert isinstance(command, ManagementRequest)
    return command


class _Risk:
    def __init__(self, journal: _Journal) -> None:
        self.journal = journal
        self.calls: list[TradeIntent] = []
        self.reject = False
        self.tamper: Literal["none", "book", "venue", "intent", "dry"] = "none"

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        row = self.journal.rows[TRADE_ID]
        assert intent.intent_id in {p.command.intent.intent_id for p in row.pending}
        self.calls.append(deepcopy(intent))
        verdict = make_verdict(
            intent_id=intent.intent_id,
            book=intent.book,
            venue=intent.venue,
            effect=IntentEffect.RISK_REDUCING,
            decision=VerdictDecision.REJECTED if self.reject else VerdictDecision.APPROVED,
            reason_codes=(RiskCode.REDUCE_ONLY_REQUIRED,) if self.reject else (),
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            max_loss_fraction=None,
            worst_case_loss_r=None,
            liq_price_estimate=None,
            liq_distance_fraction=None,
            liq_required_fraction=None,
            cvar_contribution_fraction=None,
            utilization=(),
            limit_set_hash=None,
            limit_set_status=None,
            valid_until_utc_ns=None,
            reservation_id=None,
        )
        changes: dict[str, object] = {}
        if self.tamper == "intent":
            changes["intent_id"] = "ti_00000000000000000000000000"
        if self.tamper == "book":
            changes["book"] = "LIVE"
        if self.tamper == "venue":
            changes["venue"] = "COIN_M"
        if self.tamper == "dry":
            changes["dry_run"] = True
        verdict = type(verdict).model_validate(verdict.model_dump() | changes)
        return GateAnswer(verdict=verdict, approval=None)

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        return await self.evaluate(intent)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        assert prior.verdict.intent_id == intent.intent_id
        return await self.evaluate(intent)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        answer = await self.evaluate(intent)
        return FeasibilityAnswer.of(answer.verdict)


class _Execution:
    def __init__(self, journal: _Journal) -> None:
        self.journal = journal
        self.calls: list[ManagementRequest] = []
        self.queries: list[str] = []
        self.reply: ExecutionProgress | None = None
        self.lost = False

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        saved = self.journal.rows[TRADE_ID]
        assert command.intent.intent_id in {p.command.intent.intent_id for p in saved.pending}
        assert command.intent.intent_id == answer.verdict.intent_id
        self.calls.append(deepcopy(command))
        if self.lost:
            raise OSError("synthetic lost response after dispatch")
        return self.reply or ExecutionProgress(
            intent_id=command.intent.intent_id, sequence=0, state=DispatchState.ACKNOWLEDGED
        )

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        intent_id = command.intent.intent_id
        self.queries.append(intent_id)
        return self.reply or ExecutionProgress(
            intent_id=intent_id, sequence=1, state=DispatchState.UNKNOWN
        )


def _trade() -> ManagedTrade:
    entry = TradeIntent.model_validate(
        intent_document(
            entry_price="100",
            created_utc_ns=FILL_NS - 1,
            protection={
                "stop": {"trigger_price": "98", "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        )
    )
    return ManagedTrade(
        trade_ref=TRADE_ID,
        entry=entry,
        profile=make_profile(trail=TrailSpec(exchange_trail=False)),
        funding_model=FundingModel.DISCRETE,
        filters=make_filters(),
        fill_ns=FILL_NS,
        entry_client_id=CLIENT_ORDER_ID,
    )


def _runtime() -> tuple[PositionManager, _Clock, _Risk, _Execution, _Journal]:
    clock, journal = _Clock(), _Journal()
    risk, execution = _Risk(journal), _Execution(journal)
    manager = PositionManager(
        clock=clock, risk=risk, execution=execution, journal=journal, stop_interval_ns=INTERVAL_NS
    )
    return manager, clock, risk, execution, journal


def _event(
    *, sequence: int = 0, kind: EventKind = EventKind.MARK, mark: str = "102.5", version: int = 0
) -> ManagementEvent:
    return ManagementEvent(
        trade_ref=TRADE_ID,
        sequence=sequence,
        event_ref=f"event:{sequence}",
        kind=kind,
        expected_state_ver=version,
        facts=make_facts(mark=D(mark)),
        availability=ExecutionAvailability.ACTIVE,
    )


def test_first_fill_is_journalled_and_profile_frozen_on_reopen() -> None:
    async def scenario() -> None:
        manager, _, _, execution, journal = _runtime()
        first = await manager.open(_trade())
        assert first.state.fill_ns == FILL_NS
        assert first.state.hard_deadline_ns == FILL_NS + HOLD_NS
        assert first.revision == 0
        assert await manager.open(_trade()) == first
        assert len(journal.writes) == 1
        assert not execution.calls
        with pytest.raises(ValueError, match="different frozen"):
            await manager.open(replace(_trade(), profile=make_profile(quantity=D(9))))

    asyncio.run(scenario())


def test_prepare_before_risk_and_submit_ack_does_not_move_actual_stop() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, journal = _runtime()
        await manager.open(_trade())
        result = await manager.handle(_event())
        assert result.state.stop == D(98)
        assert result.decision is not None
        assert result.decision.stop_after == D("100.27")
        assert len(risk.calls) == len(execution.calls) == 1
        command = execution.calls[0]
        assert command.source == "SYSTEM"
        assert command.parent_decision_id == _trade().entry.decision_id
        assert command.step.stop == D("100.27")
        assert command.intent.action is IntentAction.MOVE_PROTECTION
        assert command.intent.authority_ref is None
        assert command.intent.authority_kind is None
        assert command.intent.decision_id == _trade().entry.decision_id
        assert journal.writes[1].pending[0].state is DispatchState.PREPARED
        assert result.pending[0].state is DispatchState.ACKNOWLEDGED

    asyncio.run(scenario())


def test_confirmed_stop_commits_then_rate_limit_and_state_version_apply() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(_trade())
        await manager.handle(_event())
        command = execution.calls[0]
        result = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=command.intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                confirmed_stop=D("100.27"),
            ),
        )
        assert result.state.stop == D("100.27")
        assert result.state.state_ver == 1
        assert not result.pending
        clock.now += NS_PER_S
        result = await manager.handle(
            _event(sequence=1, kind=EventKind.CLOSED_BAR, mark="106", version=1)
        )
        assert all(c.step.action is not ManageAction.TIGHTEN_STOP for c in execution.calls[1:])
        assert result.trade.profile.stop == D(98)
        assert result.state.stop == D("100.27")

    asyncio.run(scenario())


def test_duplicate_event_and_pending_action_never_resubmit() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, journal = _runtime()
        await manager.open(_trade())
        first = await manager.handle(_event())
        assert await manager.handle(_event()) == first
        await manager.handle(_event(sequence=1))
        assert len(execution.calls) == len(risk.calls) == 1
        assert journal.rows[TRADE_ID].event_sequence == 1

    asyncio.run(scenario())


def test_journal_failure_prevents_risk_and_execution_calls() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, journal = _runtime()
        await manager.open(_trade())
        journal.fail = True
        with pytest.raises(OSError, match="journal failure"):
            await manager.handle(_event())
        assert not risk.calls
        assert not execution.calls
        assert not journal.rows[TRADE_ID].pending

    asyncio.run(scenario())


@pytest.mark.parametrize("tamper", ["intent", "book", "venue", "dry"])
def test_risk_result_must_bind_actual_intent(
    tamper: Literal["intent", "book", "venue", "dry"],
) -> None:
    async def scenario() -> None:
        manager, _, risk, execution, _ = _runtime()
        risk.tamper = tamper
        await manager.open(_trade())
        with pytest.raises(ValueError, match="bind this"):
            await manager.handle(_event())
        assert not execution.calls
        assert manager.snapshot(TRADE_ID).pending[0].state is DispatchState.PREPARED

    asyncio.run(scenario())


def test_rejected_risk_result_is_journalled_without_dispatch() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, _ = _runtime()
        risk.reject = True
        await manager.open(_trade())
        result = await manager.handle(_event())
        assert not execution.calls
        assert not result.pending
        assert result.completed_ids == (risk.calls[0].intent_id,)
        assert result.state.stop == D(98)

    asyncio.run(scenario())


def test_lost_response_recovery_queries_status_without_guessing_not_sent() -> None:
    async def scenario() -> None:
        manager, clock, risk, execution, journal = _runtime()
        await manager.open(_trade())
        execution.lost = True
        with pytest.raises(OSError, match="lost response"):
            await manager.handle(_event())
        intent_id = execution.calls[0].intent.intent_id
        recovered = PositionManager(
            clock=clock,
            risk=risk,
            execution=execution,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        result = await recovered.recover(TRADE_ID)
        assert execution.queries == [intent_id]
        assert len(execution.calls) == 1
        assert result.pending[0].state is DispatchState.UNKNOWN
        execution.reply = ExecutionProgress(
            intent_id=intent_id,
            sequence=2,
            state=DispatchState.COMPLETED,
            confirmed_stop=D("100.27"),
        )
        result = await recovered.recover(TRADE_ID)
        assert result.state.stop == D("100.27")
        assert not result.pending
        assert len(execution.calls) == 1

    asyncio.run(scenario())


def test_only_proven_not_sent_allows_same_id_retry_after_crash() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        execution.lost = True
        with pytest.raises(OSError, match="lost response"):
            await manager.handle(_event())
        intent_id = execution.calls[0].intent.intent_id
        execution.lost = False
        execution.reply = ExecutionProgress(
            intent_id=intent_id, sequence=1, state=DispatchState.NOT_SENT
        )
        result = await manager.recover(TRADE_ID)
        assert execution.queries == [intent_id]
        assert [c.intent.intent_id for c in execution.calls] == [intent_id, intent_id]
        assert result.pending[0].state is DispatchState.NOT_SENT
        assert intent_id not in result.completed_ids
        execution.reply = ExecutionProgress(
            intent_id=intent_id,
            sequence=2,
            state=DispatchState.COMPLETED,
            confirmed_stop=D("100.27"),
        )
        result = await manager.recover(TRADE_ID)
        assert result.pending == ()
        assert result.completed_ids == (intent_id,)
        assert [c.intent.intent_id for c in execution.calls] == [intent_id, intent_id]

    asyncio.run(scenario())


def test_ack_cannot_later_be_treated_as_never_sent() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        await manager.handle(_event())
        execution.reply = ExecutionProgress(
            intent_id=execution.calls[0].intent.intent_id, sequence=1, state=DispatchState.NOT_SENT
        )
        with pytest.raises(ValueError, match="contradicts"):
            await manager.recover(TRADE_ID)
        assert len(execution.calls) == 1

    asyncio.run(scenario())


def test_external_not_sent_cannot_erase_an_acknowledgement() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        before = await manager.handle(_event())
        intent_id = execution.calls[0].intent.intent_id
        with pytest.raises(ValueError, match="NOT_SENT contradicts observed effects"):
            await manager.progress(
                TRADE_ID,
                ExecutionProgress(intent_id=intent_id, sequence=1, state=DispatchState.NOT_SENT),
            )
        assert manager.snapshot(TRADE_ID) == before
        assert len(execution.calls) == 1

    asyncio.run(scenario())


class _ProgressBeforeSubmitReply(_Execution):
    """An execution adapter waits for its reconciled result to reach the management journal."""

    def __init__(self, journal: _Journal) -> None:
        super().__init__(journal)
        self.manager: PositionManager | None = None

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        late_ack = await super().submit(command, answer)
        assert self.manager is not None
        complete = ExecutionProgress(
            intent_id=command.intent.intent_id,
            sequence=1,
            state=DispatchState.COMPLETED,
            confirmed_stop=command.step.stop,
        )
        progress = asyncio.create_task(self.manager.progress(TRADE_ID, complete))
        checkpoint = asyncio.Event()
        # The progress task is queued first. Its journal contract is synchronous, so its first
        # turn either commits the observation or parks on the trade lock held by submit.
        asyncio.get_running_loop().call_soon(checkpoint.set)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await checkpoint.wait()
            assert progress.done(), "submit held the trade lock across execution I/O"
            observed = await progress
            assert observed.pending == ()
            assert observed.completed_ids == (command.intent.intent_id,)
        finally:
            if not progress.done():
                progress.cancel()
            await asyncio.gather(progress, return_exceptions=True)
        return late_ack


def test_execution_progress_can_commit_while_submit_waits_and_late_ack_cannot_erase_it() -> None:
    """Real Tasks expose the lock cycle without a timing threshold or an unclosed child Task."""

    async def scenario() -> None:
        clock, journal = _Clock(), _Journal()
        risk = _Risk(journal)
        execution = _ProgressBeforeSubmitReply(journal)
        manager = PositionManager(
            clock=clock,
            risk=risk,
            execution=execution,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        execution.manager = manager
        await manager.open(_trade())
        result = await manager.handle(_event())
        assert len(execution.calls) == len(risk.calls) == 1
        intent_id = execution.calls[0].intent.intent_id
        assert result == manager.snapshot(TRADE_ID)
        assert result.pending == ()
        assert result.completed_ids == (intent_id,)
        assert result.state.stop == execution.calls[0].step.stop

    asyncio.run(scenario())


class _PausedRisk(_Risk):
    """The same Risk evaluation pauses while a real concurrent observation is journalled."""

    def __init__(self, journal: _Journal) -> None:
        super().__init__(journal)
        self.entered = asyncio.Event()
        self.resume = asyncio.Event()

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        answer = await super().evaluate(intent)
        self.entered.set()
        await self.resume.wait()
        return answer


@pytest.mark.parametrize("observation", ["flat", "partial", "guard"])
def test_current_position_and_guard_observations_during_risk_prevent_the_old_send(
    observation: str,
) -> None:
    async def scenario() -> None:
        clock, journal = _Clock(), _Journal()
        risk, execution = _PausedRisk(journal), _Execution(journal)
        manager = PositionManager(
            clock=clock,
            risk=risk,
            execution=execution,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        await manager.open(_trade())
        deciding = asyncio.create_task(manager.handle(_event()))
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await risk.entered.wait()
                if observation == "guard":
                    latest = await manager.handle(
                        _event(sequence=1, kind=EventKind.PROTECTION_MISSING, mark="100")
                    )
                else:
                    latest = await manager.filled(
                        TRADE_ID,
                        sequence=1,
                        event_ref="fill:during-risk",
                        quantity=D(10) if observation == "flat" else D(3),
                    )
                risk.resume.set()
                result = await deciding
        finally:
            risk.resume.set()
            if not deciding.done():
                deciding.cancel()
            await asyncio.gather(deciding, return_exceptions=True)
        assert execution.calls == []
        assert len(risk.calls) == 1
        assert result == manager.snapshot(TRADE_ID)
        assert result.event_sequence == latest.event_sequence == 1
        assert result.remaining_quantity == latest.remaining_quantity
        assert result.state.hard_deadline_ns == latest.state.hard_deadline_ns
        if observation == "flat":
            # filled() preserves the last open state at flat, so a version comparison alone
            # cannot prevent this old send. The closed fact itself must be rechecked.
            assert result.state.state_ver == latest.state.state_ver == 0
            assert result.closed
            assert result.pending == ()
            assert result.completed_ids == (risk.calls[0].intent_id,)
        else:
            assert result.pending == latest.pending
            assert result.completed_ids == ()
            assert result.availability is latest.availability

    asyncio.run(scenario())


class _PausedStatus(_Execution):
    """One status read returns an old NOT_SENT after a newer completion is committed."""

    def __init__(self, journal: _Journal) -> None:
        super().__init__(journal)
        self.entered = asyncio.Event()
        self.resume = asyncio.Event()
        self.status_calls = 0

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        self.status_calls += 1
        self.entered.set()
        await self.resume.wait()
        return await super().status(command)


def test_concurrent_recovery_has_one_status_attempt_and_keeps_a_newer_completion() -> None:
    async def scenario() -> None:
        clock, journal = _Clock(), _Journal()
        risk, execution = _Risk(journal), _PausedStatus(journal)
        manager = PositionManager(
            clock=clock,
            risk=risk,
            execution=execution,
            journal=journal,
            stop_interval_ns=INTERVAL_NS,
        )
        await manager.open(_trade())
        execution.lost = True
        with pytest.raises(OSError, match="lost response"):
            await manager.handle(_event())
        intent_id = execution.calls[0].intent.intent_id
        execution.lost = False
        execution.reply = ExecutionProgress(
            intent_id=intent_id, sequence=1, state=DispatchState.NOT_SENT
        )
        recovering = asyncio.create_task(manager.recover(TRADE_ID))
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await execution.entered.wait()
                await manager.recover(TRADE_ID)
                assert execution.status_calls == 1
                completed = await manager.progress(
                    TRADE_ID,
                    ExecutionProgress(
                        intent_id=intent_id,
                        sequence=2,
                        state=DispatchState.COMPLETED,
                        confirmed_stop=D("100.27"),
                    ),
                )
                execution.resume.set()
                result = await recovering
        finally:
            execution.resume.set()
            if not recovering.done():
                recovering.cancel()
            await asyncio.gather(recovering, return_exceptions=True)
        assert result == completed == manager.snapshot(TRADE_ID)
        assert result.pending == ()
        assert result.completed_ids == (intent_id,)
        assert len(execution.calls) == len(risk.calls) == 1
        assert execution.queries == [intent_id]

    asyncio.run(scenario())


def test_exchange_clock_deadline_fires_on_tick_and_pending_close_is_unique() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(_trade())
        clock.now = FILL_NS + HOLD_NS
        result = await manager.handle(_event(kind=EventKind.DEADLINE, mark="100"))
        assert execution.calls[0].intent.action is IntentAction.CLOSE
        assert execution.calls[0].step.quantity == D(10)
        assert not result.closed
        assert result.remaining_quantity == D(10)
        await manager.handle(_event(sequence=1, kind=EventKind.DEADLINE, mark="100"))
        assert len(execution.calls) == 1

    asyncio.run(scenario())


def test_cumulative_partial_close_and_terminal_progress_are_idempotent() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(_trade())
        clock.now = FILL_NS + HOLD_NS
        await manager.handle(_event(kind=EventKind.DEADLINE, mark="100"))
        intent_id = execution.calls[0].intent.intent_id
        first = ExecutionProgress(
            intent_id=intent_id,
            sequence=1,
            state=DispatchState.ACKNOWLEDGED,
            cumulative_filled=D(3),
        )
        result = await manager.progress(TRADE_ID, first)
        assert result.remaining_quantity == D(7)
        assert result.state.state_ver == 1
        assert await manager.progress(TRADE_ID, first) == result
        final = ExecutionProgress(
            intent_id=intent_id, sequence=2, state=DispatchState.COMPLETED, cumulative_filled=D(10)
        )
        result = await manager.progress(TRADE_ID, final)
        assert result.closed
        assert result.remaining_quantity == 0
        assert not result.pending
        assert await manager.progress(TRADE_ID, final) == result
        assert len(execution.calls) == 1

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "bad", ["non_exit_fill", "overfill", "wrong_intent", "wrong_stop", "completion_no_stop"]
)
def test_malformed_execution_progress_leaves_committed_state_unchanged(bad: str) -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        await manager.handle(_event())
        intent_id = execution.calls[0].intent.intent_id
        before = manager.snapshot(TRADE_ID)
        progress = ExecutionProgress(
            intent_id="ti_00000000000000000000000000" if bad == "wrong_intent" else intent_id,
            sequence=1,
            state=DispatchState.COMPLETED
            if bad == "completion_no_stop"
            else DispatchState.ACKNOWLEDGED,
            cumulative_filled=D(11)
            if bad == "overfill"
            else D(1)
            if bad == "non_exit_fill"
            else D(0),
            confirmed_stop=D("100.28") if bad == "wrong_stop" else None,
        )
        with pytest.raises(ValueError, match=r"journalled|non-exit|exceeds|completed protection"):
            await manager.progress(TRADE_ID, progress)
        assert manager.snapshot(TRADE_ID) == before

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "availability",
    [
        ExecutionAvailability.EMERGENCY,
        ExecutionAvailability.FROZEN,
        ExecutionAvailability.QUARANTINED,
        ExecutionAvailability.UNPROTECTED,
    ],
)
def test_guard_owned_symbol_has_no_manager_dispatch(
    availability: ExecutionAvailability,
) -> None:
    async def scenario() -> None:
        manager, clock, risk, execution, _ = _runtime()
        await manager.open(_trade())
        clock.now = FILL_NS + HOLD_NS
        result = await manager.handle(
            replace(_event(kind=EventKind.DEADLINE), availability=availability)
        )
        assert not risk.calls
        assert not execution.calls
        assert result.decision is None
        assert result.availability is availability

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", [EventKind.PROTECTION_MISSING, EventKind.STOP_TRIGGERED])
def test_protection_failure_stands_down_for_guard_even_if_event_says_active(
    kind: EventKind,
) -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        result = await manager.handle(_event(kind=kind))
        assert result.availability is ExecutionAvailability.EMERGENCY
        assert not execution.calls

    asyncio.run(scenario())


def test_only_closed_bar_enables_chandelier_fixed_stop_remains() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(replace(_trade(), profile=make_profile()))
        await manager.handle(_event(mark="106"))
        moves = [c for c in execution.calls if c.step.action is ManageAction.TIGHTEN_STOP]
        assert moves[0].step.stop == D("100.27")
        # Independent trade/run: the same facts on a closed-bar trigger yield the OP15 chandelier.
        other, _, _, other_execution, _ = _runtime()
        await other.open(replace(_trade(), profile=make_profile()))
        await other.handle(_event(kind=EventKind.CLOSED_BAR, mark="106"))
        moves = [c for c in other_execution.calls if c.step.action is ManageAction.TIGHTEN_STOP]
        assert moves[0].step.stop == D("101.50")
        trails = [c for c in other_execution.calls if c.step.action is ManageAction.ADD_TRAIL]
        assert len(trails) == 1
        assert trails[0].intent.protection is not None
        assert trails[0].intent.protection.stop is not None
        assert trails[0].intent.protection.stop.trigger_price == D(98)
        assert other.snapshot(TRADE_ID).state.stop == D(98)

    asyncio.run(scenario())


def test_stale_review_is_recorded_and_code_deadline_still_closes() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(_trade())
        clock.now = FILL_NS + HOLD_NS
        directive = ReviewDirective(
            action=None,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=99,
            stop=None,
            reduce_fraction=None,
        )
        result = await manager.handle(
            replace(
                _event(kind=EventKind.DEADLINE, mark="100"), kind=EventKind.REVIEW, review=directive
            )
        )
        assert result.decision is not None
        assert result.decision.review is ReviewOutcome.STALE
        assert execution.calls[0].intent.action is IntentAction.CLOSE

    asyncio.run(scenario())


def test_data_invalidation_closes_and_sample_invalidation_cannot_close() -> None:
    async def scenario() -> None:
        for evidence, closes in [(EvidenceKind.DATA, True), (EvidenceKind.SAMPLE, False)]:
            manager, _, _, execution, _ = _runtime()
            await manager.open(_trade())
            event = _event(mark="100")
            await manager.handle(
                replace(
                    event, facts=replace(event.facts, invalidation=(reading(Truth.TRUE, evidence),))
                )
            )
            assert any(c.intent.action is IntentAction.CLOSE for c in execution.calls) is closes

    asyncio.run(scenario())


def test_external_tp_fill_resizes_cover_and_duplicate_delivery_is_ignored() -> None:
    async def scenario() -> None:
        manager, _, _, _, _ = _runtime()
        trade = replace(_trade(), profile=make_profile(take_profits=(r_target("1", "0.3"),)))
        await manager.open(trade)
        result = await manager.filled(
            TRADE_ID,
            sequence=0,
            event_ref="fill:tp1",
            quantity=D(3),
            take_profit=TpSlice(price=D(102), quantity=D(3), through=1),
        )
        assert result.state.quantity == D(7)
        assert result.state.tp_filled == 1
        assert result.state.state_ver == 1
        assert (
            await manager.filled(TRADE_ID, sequence=0, event_ref="fill:tp1", quantity=D(3))
            == result
        )
        assert result.trade.profile.quantity == D(10)

    asyncio.run(scenario())


def test_only_shorter_deadline_and_event_current_version_are_accepted() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        result = await manager.shorten(TRADE_ID, deadline_ns=FILL_NS + HOUR_NS)
        assert result.state.state_ver == 1
        assert result.state.hard_deadline_ns == FILL_NS + HOUR_NS
        with pytest.raises(ValueError, match="only shortened"):
            await manager.shorten(TRADE_ID, deadline_ns=FILL_NS + HOLD_NS)
        with pytest.raises(ValueError, match="old position"):
            await manager.handle(_event())
        assert not execution.calls

    asyncio.run(scenario())


def test_snapshot_and_port_values_do_not_alias_journalled_state() -> None:
    async def scenario() -> None:
        manager, _, _, execution, journal = _runtime()
        await manager.open(_trade())
        returned = await manager.handle(_event())
        object.__setattr__(returned.state, "stop", D(1))
        object.__setattr__(execution.calls[0].step, "stop", D(2))
        assert manager.snapshot(TRADE_ID).state.stop == D(98)
        assert _management_command(journal.rows[TRADE_ID].pending[0]).step.stop == D("100.27")

    asyncio.run(scenario())


@pytest.mark.parametrize("case", ["manual", "direction", "stop", "bad_trade"])
def test_invalid_adoption_is_refused_by_native_contract(case: str) -> None:
    trade = _trade()
    with pytest.raises(ValueError, match=r"manual|directions|risk stop|actual trade"):
        _invalid_trade(trade, case)


def _invalid_trade(trade: ManagedTrade, case: str) -> ManagedTrade:
    if case == "manual":
        return replace(trade, entry=trade.entry.model_copy(update={"origin": IntentOrigin.MANUAL}))
    if case == "direction":
        return replace(
            trade, entry=trade.entry.model_copy(update={"action": IntentAction.ENTER_SHORT})
        )
    if case == "stop":
        return replace(trade, profile=make_profile(stop=D(97)))
    return replace(trade, trade_ref="NEW")


def test_future_first_fill_is_refused_before_journal_or_dispatch() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, journal = _runtime()
        clock.now = FILL_NS - 1
        with pytest.raises(ValueError, match="future"):
            await manager.open(_trade())
        assert not journal.writes
        assert not execution.calls

    asyncio.run(scenario())


def test_clock_regression_and_future_facts_never_dispatch() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(_trade())
        clock.now -= 1
        with pytest.raises(ValueError, match="regressed"):
            await manager.handle(_event())
        clock.now += 1
        event = _event()
        with pytest.raises(ValueError, match="future"):
            await manager.handle(replace(event, facts=replace(event.facts, now_ns=clock.now + 1)))
        assert not execution.calls

    asyncio.run(scenario())


def test_continuous_model_rejects_discrete_facts_without_venue_branching() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        trade = _trade()
        trade = replace(trade, funding_model=FundingModel.CONTINUOUS_HOURLY)
        await manager.open(trade)
        event = _event()
        with pytest.raises(ValueError, match="continuous hourly"):
            await manager.handle(
                replace(
                    event,
                    facts=replace(
                        event.facts,
                        funding=funding(
                            "0.0001", at_ns=clock.now + NS_PER_S, following_ns=clock.now + HOUR_NS
                        ),
                    ),
                )
            )
        assert not execution.calls

    asyncio.run(scenario())


def test_concurrent_duplicate_deliveries_have_one_durable_dispatch() -> None:
    async def scenario() -> None:
        manager, _, risk, execution, _ = _runtime()
        await manager.open(_trade())
        first, second = await asyncio.gather(manager.handle(_event()), manager.handle(_event()))
        assert first == second
        assert len(risk.calls) == 1
        assert len(execution.calls) == 1

    asyncio.run(scenario())


def test_review_reduce_uses_existing_merge_and_partial_fill_progress() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(_trade())
        directive = ReviewDirective(
            action=ManageAction.REDUCE,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=0,
            stop=None,
            reduce_fraction=D("0.3"),
        )
        await manager.handle(replace(_event(mark="100"), kind=EventKind.REVIEW, review=directive))
        command = execution.calls[0]
        assert command.step.quantity == D(3)
        assert command.intent.action is IntentAction.REDUCE
        assert command.intent.reduce_fraction == D("0.3")
        first = ExecutionProgress(
            intent_id=command.intent.intent_id,
            sequence=1,
            state=DispatchState.ACKNOWLEDGED,
            cumulative_filled=D(2),
        )
        result = await manager.progress(TRADE_ID, first)
        assert result.remaining_quantity == D(8)
        with pytest.raises(ValueError, match="regress"):
            await manager.progress(TRADE_ID, replace(first, sequence=2, cumulative_filled=D(1)))
        assert manager.snapshot(TRADE_ID) == result

    asyncio.run(scenario())


def test_live_stopped_persists_wind_down_and_code_exit_does_not_wait_for_brains() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(_trade())
        clock.now = FILL_NS + HOLD_NS
        result = await manager.handle(_event(kind=EventKind.LIVE_STOPPED, mark="100"))
        assert result.wind_down
        assert execution.calls[0].intent.action is IntentAction.CLOSE
        assert execution.calls[0].intent.authority_scope is None

    asyncio.run(scenario())


def test_external_fill_preserves_more_than_context_precision_of_quantity() -> None:
    async def scenario() -> None:
        manager, _, _, _, _ = _runtime()
        precise = D("10.000000000000000000000000000001")
        trade = replace(_trade(), profile=make_profile(quantity=precise))
        await manager.open(trade)
        result = await manager.filled(TRADE_ID, sequence=0, event_ref="fill:precise", quantity=D(3))
        assert result.remaining_quantity == D("7.000000000000000000000000000001")
        assert result.trade.profile.quantity == precise

    asyncio.run(scenario())


@pytest.mark.parametrize("effect", ["fill", "stop", "trail"])
def test_not_sent_never_carries_observed_effects(effect: str) -> None:
    with pytest.raises(ValueError, match="NOT_SENT"):
        ExecutionProgress(
            intent_id="ti_00000000000000000000000000",
            sequence=0,
            state=DispatchState.NOT_SENT,
            cumulative_filled=D(1) if effect == "fill" else D(0),
            confirmed_stop=D(98) if effect == "stop" else None,
            confirmed_trail=effect == "trail",
        )


def test_stop_and_additional_trail_have_distinct_ids_and_independent_effects() -> None:
    async def scenario() -> None:
        manager, _, _, execution, _ = _runtime()
        await manager.open(replace(_trade(), profile=make_profile()))
        result = await manager.handle(_event())
        stop, trail = execution.calls
        assert stop.step.action is ManageAction.TIGHTEN_STOP
        assert trail.step.action is ManageAction.ADD_TRAIL
        assert stop.intent.action is trail.intent.action is IntentAction.MOVE_PROTECTION
        assert stop.intent.intent_id != trail.intent.intent_id
        assert stop.intent.leg != trail.intent.leg
        assert len(result.pending) == 2
        result = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=stop.intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                confirmed_stop=D("100.27"),
            ),
        )
        assert result.state.stop == D("100.27")
        assert not result.state.exchange_trail_placed
        assert len(result.pending) == 1
        assert result.pending[0].command.intent.intent_id == trail.intent.intent_id
        result = await manager.progress(
            TRADE_ID,
            ExecutionProgress(
                intent_id=trail.intent.intent_id,
                sequence=1,
                state=DispatchState.COMPLETED,
                confirmed_trail=True,
            ),
        )
        assert result.state.stop == D("100.27")
        assert result.state.exchange_trail_placed
        assert not result.pending

    asyncio.run(scenario())


@pytest.mark.parametrize("field", ["mark", "invalidation_truth", "review_action"])
def test_corrupted_native_event_revalidates_nested_values_before_commit(field: str) -> None:
    async def scenario() -> None:
        manager, _, risk, execution, journal = _runtime()
        await manager.open(_trade())
        event = _event()
        if field == "mark":
            object.__setattr__(event.facts, "mark", 102.5)
        elif field == "invalidation_truth":
            invalid = reading(Truth.TRUE, EvidenceKind.DATA)
            event = replace(event, facts=replace(event.facts, invalidation=(invalid,)))
            object.__setattr__(event.facts.invalidation[0], "truth", "TRUE")
        else:
            directive = ReviewDirective(
                action=ManageAction.REDUCE,
                category=ExitCategory.THESIS_INVALIDATED,
                state_ver=0,
                stop=None,
                reduce_fraction=D("0.3"),
            )
            event = replace(event, kind=EventKind.REVIEW, review=directive)
            object.__setattr__(event.review, "action", "REDUCE")
        before = journal.rows[TRADE_ID]
        with pytest.raises((TypeError, ValueError), match=r"native|corrupt|Decimal|Truth|action"):
            await manager.handle(event)
        assert journal.rows[TRADE_ID] == before
        assert not risk.calls
        assert not execution.calls

    asyncio.run(scenario())


def test_continuous_funding_publication_dispatches_close_through_real_management_ports() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(replace(_trade(), funding_model=FundingModel.CONTINUOUS_HOURLY))
        publication = ContinuousFundingFacts(
            paid_since_entry_usd=D("4.9"),
            unrealised_usd=D(0),
            hourly=HourlyFunding(
                relative_rate=D("0.0001"),
                relative_prediction=D("0.0001"),
                absolute_rate=None,
                absolute_prediction=None,
            ),
            caps=FundingCaps(max_rate=D("0.005"), min_rate=D("-0.005")),
            published_ns=clock.now,
            next_publication_ns=clock.now + HOUR_NS,
        )
        event = _event(kind=EventKind.FUNDING, mark="100")
        result = await manager.handle(
            replace(event, facts=replace(event.facts, funding=publication))
        )
        assert result.decision is not None
        assert result.decision.steps[0].reason.value == "FUNDING_AVOIDANCE"
        assert execution.calls[0].intent.action is IntentAction.CLOSE
        assert execution.calls[0].source == "SYSTEM"
        assert execution.calls[0].step.quantity == D(10)
        assert not result.closed

    asyncio.run(scenario())


def test_missing_continuous_publication_is_unknown_and_other_triggers_do_not_replay_it() -> None:
    async def scenario() -> None:
        manager, clock, _, execution, _ = _runtime()
        await manager.open(replace(_trade(), funding_model=FundingModel.CONTINUOUS_HOURLY))
        result = await manager.handle(_event(kind=EventKind.FUNDING, mark="100"))
        assert result.decision is not None
        assert HoldNote.FUNDING_UNKNOWN in result.decision.notes
        assert not execution.calls
        publication = ContinuousFundingFacts(
            paid_since_entry_usd=D(10),
            unrealised_usd=D(0),
            hourly=HourlyFunding(
                relative_rate=D("0.0001"),
                relative_prediction=D("0.0001"),
                absolute_rate=None,
                absolute_prediction=None,
            ),
            caps=FundingCaps(max_rate=D("0.005"), min_rate=D("-0.005")),
            published_ns=clock.now,
            next_publication_ns=clock.now + HOUR_NS,
        )
        event = _event(sequence=1, kind=EventKind.MARK, mark="100")
        result = await manager.handle(
            replace(event, facts=replace(event.facts, funding=publication))
        )
        assert result.decision is not None
        assert ManageAction.CLOSE not in result.decision.action_set()
        assert not execution.calls

    asyncio.run(scenario())
