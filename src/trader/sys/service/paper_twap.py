"""PAPER TWAP composition using the original Engine, actor and paper.db ledger."""

from __future__ import annotations

# ruff: noqa: SLF001 -- The native composition joins the actual existing owners.
import asyncio
from contextlib import AsyncExitStack
from dataclasses import replace
from fractions import Fraction
from functools import partial
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.config.keys import (
    EXEC_SETTLE_WINDOW_MS,
    EXEC_TWAP_BOOKS,
    EXEC_TWAP_DEPTH_FRACTION_TRIGGER,
    EXEC_TWAP_INTERVAL_S,
    EXEC_TWAP_MAX_SLICES,
)
from trader.execution.tools import QueryFills, ToolConfig, TwapEnd, TwapRunner
from trader.risk.engine import retry_observation
from trader.risk.memory_store import InvalidCommit
from trader.risk.paper_slices import PaperSliceInput, _bound
from trader.sys.service import paper_order_records as records
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import TERMINAL, EffectKind, OrderRecord, OrderState
from trader_domain.exec_plan import PlanFacts
from trader_domain.risk_intent import OrderKind, RiskBook, TimeInForce
from trader_domain.risk_reservations import schedule_view
from trader_domain.venue_models import OrderRequest, Tif

if TYPE_CHECKING:
    from decimal import Decimal

    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_codes import RiskCode
    from trader_domain.risk_inputs import DepthLevel, InstrumentRiskSpec
    from trader_domain.risk_reservations import ScheduleView
    from trader_domain.risk_verdict import ApprovedOrderIntent


class NativePaperSlices:
    """The async SliceLedger on the original FULL publisher; no second writer."""

    def __init__(self, execution: NativePaperExecution) -> None:
        self._execution = execution

    def schedule(self, book: RiskBook, intent_id: str) -> ScheduleView | None:
        if book is not RiskBook.PAPER:
            return None
        snapshot = self._execution._repository.read(book)
        item = None if snapshot is None else _bound(snapshot.ledger, intent_id)
        return None if item is None else schedule_view(item)

    def open(self, first: DispatchRecord) -> RiskCode | None:
        del first
        raise InvalidCommit("PAPER_SLICE_ASYNC_FULL_REQUIRED")

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        del record
        raise InvalidCommit("PAPER_SLICE_ASYNC_FULL_REQUIRED")

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        del record, filled
        raise InvalidCommit("PAPER_SLICE_ASYNC_FULL_REQUIRED")

    def end(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        del book, intent_id
        raise InvalidCommit("PAPER_SLICE_ASYNC_FULL_REQUIRED")

    def end_open(self, book: RiskBook) -> tuple[str, ...]:
        del book
        raise InvalidCommit("PAPER_SLICE_ASYNC_RECOVERY_REQUIRED")

    async def _publish(
        self,
        action: str,
        record: DispatchRecord,
        *,
        deadline_ns: int,
        filled: Decimal | None = None,
    ) -> None:
        execution = self._execution
        actor = execution._records
        owner = records._cleanup_owned(actor)
        engine = records._engine(actor, owner)
        task, lease = records._task(actor, owner, engine)
        origin = known = order = risk = recheck = None
        if action == "CHILD":
            plans = execution._plans
            planned = plans._owned()
            final = planned.state.final.get(task)
            if final is None or final.record is not record:
                raise InvalidCommit("PAPER_SLICE_ORIGINAL_FINAL_PLAN_REQUIRED")
            candidate = final.planned.approved
            origin = plans.take_dispatch_origin(engine, candidate, record).decode("ascii")
            parent = actor.record(DispatchKey(record.key.intent_id, DispatchPurpose.PRIMARY, 0, 0))
            if parent is None:
                raise InvalidCommit("PAPER_SLICE_ORIGINAL_PARENT_REQUIRED")
            from trader.sys.service.paper_financial_source import _economic_known  # noqa: PLC0415 -- Original native custody or late module cycle.

            known = _economic_known(owner.repository._capture_root(), parent)
            risk = planned.risk
            recheck = risk.capture_slice_recheck(candidate, record.key)
            origin = canonical_bytes(
                {
                    "format": "trader.native-paper-slice-plan-origin.v1",
                    "plan_origin_json": origin,
                    "continuation_json": risk.slice_recheck_json(recheck),
                }
            ).decode("ascii")
            order = OrderRecord(
                scope=record.scope,
                key=record.instrument,
                family=record.family,
                client_id=record.client_id,
                quantity=record.quantity,
                settle_window_ns=planned.settings.get(EXEC_SETTLE_WINDOW_MS) * NS_PER_MS,
                fills_cursor=None,
                pre_dispatch_position=None,
                state=OrderState.CREATED,
            )

        async def publish(bound: int) -> None:
            root = owner.repository._capture_root()
            captured = PaperSliceInput(
                owner.repository,
                actor,
                task,
                lease,
                root,
                owner.repository.machine_snapshot(),
                action,
                record,
                bound,
                filled,
                origin,
                known,
                order,
                risk,
                recheck,
            )
            await owner.repository.commit_slice_async(captured)

        if action == "OPEN":
            # Engine._commit is inside the actual prepared-entry admission.
            # Reuse it, rather than reacquiring the same non-reentrant book lock.
            bound = actor.open_admission_deadline(engine, record, deadline_ns=deadline_ns)
            await publish(bound)
        else:
            remaining = deadline_ns - owner.clock.monotonic_ns()
            if remaining <= 0:
                raise TimeoutError("PAPER_SLICE_ORIGINAL_ADMISSION_DEADLINE_EXPIRED")
            async with AsyncExitStack() as admission:
                async with asyncio.timeout(remaining / 1_000_000_000):
                    await admission.enter_async_context(owner.repository.admission(RiskBook.PAPER))
                await publish(deadline_ns)
        if action == "CHILD":
            current_task, current_lease = records._task(actor, owner, engine)
            if (
                current_task is not task
                or current_lease is not lease
                or actor.record(record.key) != record
                or actor.dispatch_state(record.key) != "CREATED"
                or actor.order(record.key) != order
            ):
                raise InvalidCommit("PAPER_SLICE_ACTUAL_CHILD_TX1_REQUIRED")
            owner.state.tasks[task] = replace(
                lease, entries=(*lease.entries, (record.key, canonical_bytes(record.body())))
            )

    async def open_async(self, first: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        await self._publish("OPEN", first, deadline_ns=deadline_ns)
        return None

    async def commit_async(self, record: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        await self._publish("CHILD", record, deadline_ns=deadline_ns)
        return None

    async def release_async(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        execution = self._execution
        await self._publish(
            "RELEASE",
            record,
            filled=filled,
            deadline_ns=execution._clock.monotonic_ns() + execution._wait_ns,
        )
        return None

    async def end_async(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        execution = self._execution
        if book is not RiskBook.PAPER:
            raise InvalidCommit("PAPER_SLICE_PAPER_BOOK_REQUIRED")
        first = execution._records.record(DispatchKey(intent_id, DispatchPurpose.PRIMARY, 0, 0))
        if first is None:
            raise InvalidCommit("PAPER_SLICE_ORIGINAL_FIRST_REQUIRED")
        await self._publish(
            "END", first, deadline_ns=execution._clock.monotonic_ns() + execution._wait_ns
        )
        return None

    async def end_open_async(self) -> tuple[str, ...]:
        execution = self._execution
        snapshot = execution._repository.read(RiskBook.PAPER)
        if snapshot is None:
            raise InvalidCommit("PAPER_SLICE_RECOVERY_LEDGER_REQUIRED")
        ended = []
        for item in snapshot.ledger.items:
            view = schedule_view(item)
            if view is not None and not view.ended:
                await self.end_async(RiskBook.PAPER, item.spec.original.intent_id)
                ended.append(item.spec.original.intent_id)
        return tuple(ended)

    async def recover_open_async(self) -> tuple[str, ...]:
        """Never re-slice after restart; settle known working children, then durable END."""
        from trader.sys.service.paper_entry_cancel import cancel_maker_child  # noqa: PLC0415 -- Original native custody or late module cycle.

        execution = self._execution
        snapshot = execution._repository.read(RiskBook.PAPER)
        if snapshot is None:
            raise InvalidCommit("PAPER_SLICE_RECOVERY_LEDGER_REQUIRED")
        opened = {
            item.spec.original.intent_id
            for item in snapshot.ledger.items
            if (view := schedule_view(item)) is not None and not view.ended
        }
        for key in execution._records.load_keys():
            if key.purpose is not DispatchPurpose.PRIMARY or key.intent_id not in opened:
                continue
            order = execution._records.order(key)
            record = execution._records.record(key)
            if order is not None and order.state in {OrderState.ACKED, OrderState.PARTIALLY_FILLED}:
                if record is None:
                    raise InvalidCommit("PAPER_SLICE_RECOVERY_ACTUAL_CHILD_REQUIRED")
                await cancel_maker_child(
                    execution._records,
                    execution._financial,
                    record,
                    deadline_ns=execution._clock.monotonic_ns() + execution._wait_ns,
                )
        return await self.end_open_async()


class _NativeMakerRunner(TwapRunner):
    def applies(self, approved: ApprovedOrderIntent) -> bool:
        return (
            super().applies(approved)
            and approved.order_kind is OrderKind.LIMIT
            and approved.time_in_force is TimeInForce.GTX
        )


class NativePaperTwap:
    """Fresh native ports; actual maker settlement uses the persisted child plan TTL."""

    def __init__(self, execution: NativePaperExecution) -> None:
        self.execution = execution
        self.admission = NativePaperSlices(execution)
        self.wake = asyncio.Event()
        settings = execution._plans._owned().settings
        execution._plans._owned().state.slice_observe = partial(
            execution._observe_stage, unless_current=True
        )
        self.runner = _NativeMakerRunner(
            clock=execution._clock,
            journal=execution._records,
            gate=self,
            control=self,
            waiter=self,
            fills=self,
            protection=self,
            depth=self,
            admission=self.admission,
            maker=self,
            config=ToolConfig(
                twap_books=frozenset(settings.get(EXEC_TWAP_BOOKS)),
                depth_fraction_trigger=settings.get(EXEC_TWAP_DEPTH_FRACTION_TRIGGER),
                max_slices=settings.get(EXEC_TWAP_MAX_SLICES),
                interval_s=settings.get(EXEC_TWAP_INTERVAL_S),
            ),
        )

    def stop_reason(self) -> TwapEnd | None:
        execution = self.execution
        if execution._is_closed():
            return TwapEnd.RESTART
        snapshot = execution._repository.read(RiskBook.PAPER)
        if snapshot is None:
            return TwapEnd.GATE_CLOSED
        # Fresh H5/kill/ownership checks also run in the actual per-child RiskEngine.
        if any(not execution._hub.view.verdict(key.symbol).gate_open for key in execution._keys):
            return TwapEnd.GATE_CLOSED
        return None

    async def until(self, mono_ns: int) -> None:
        while self.stop_reason() is None:
            remaining = mono_ns - self.execution._clock.monotonic_ns()
            if remaining <= 0:
                return
            self.wake.clear()
            try:
                async with asyncio.timeout(remaining / 1_000_000_000):
                    await self.wake.wait()
            except TimeoutError:
                return

    async def depth(
        self,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        *,
        deadline_ns: int,
    ) -> tuple[DepthLevel, ...] | None:
        execution = self.execution
        scope = execution._plans._owned().scope
        if (
            approved.book is not RiskBook.PAPER
            or approved.key != spec.key
            or approved.key not in execution._keys
            or approved.key.segment is not scope.segment
            or execution._clock.monotonic_ns() >= deadline_ns
            or not execution._hub.view.verdict(approved.symbol).gate_open
        ):
            return None
        book = execution._hub.view.book(approved.symbol, None)
        if book is None or book.symbol != approved.symbol:
            return None
        return tuple(book.asks if approved.side is Side.BUY else book.bids)

    async def recheck(self, approved: ApprovedOrderIntent) -> ApprovedOrderIntent | RiskCode:
        from trader_domain.risk_codes import RiskCode  # noqa: PLC0415 -- Original native custody or late module cycle.

        execution = self.execution
        record = execution._intake._records.get(approved.intent_id)
        held = None if record is None else execution._intake.latest(record.intent)
        view = self.admission.schedule(RiskBook.PAPER, approved.intent_id)
        if held is None or held.answer is None or view is None or view.ended:
            return RiskCode.STATE_NOT_RESTORED
        key = DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, len(view.shares))
        deadline = execution._clock.monotonic_ns() + execution._wait_ns
        with retry_observation(
            partial(execution._observe_stage, deadline),
            before_tx1=partial(execution._observe_stage, deadline, unless_current=True),
        ):
            await execution._observe_stage(deadline)
            answer = await execution._preview.risk.recheck_slice(
                record.intent, held.answer, key=key
            )
        return (
            answer.approval
            if answer.approval is not None
            else (
                answer.verdict.reason_codes[0]
                if answer.verdict.reason_codes
                else RiskCode.CALC_FAILURE
            )
        )

    async def settled_fill(self, record: DispatchRecord, *, deadline_ns: int) -> Decimal | None:
        execution = self.execution
        result = await QueryFills(execution._plans._owned().venue, execution._clock).settled_fill(
            record, deadline_ns=deadline_ns
        )
        actual = execution._records.order(record.key)
        return (
            result
            if actual is not None
            and actual.state in TERMINAL
            and actual.cumulative_quantity == result
            else None
        )

    async def cover(self, approved: ApprovedOrderIntent, filled: Decimal) -> bool:
        execution = self.execution
        confirmed = sum(
            (
                Fraction(order.cumulative_quantity)
                for key in execution._records.load_keys()
                if key.intent_id == approved.intent_id
                and key.purpose is DispatchPurpose.PRIMARY
                and (order := execution._records.order(key)) is not None
            ),
            Fraction(0),
        )
        if confirmed != Fraction(filled):
            return False
        debts = await execution._financial.primary_effect_debts(
            execution._records,
            deadline_ns=execution._clock.monotonic_ns() + execution._wait_ns,
        )
        return not any(
            debt.dispatch_key.intent_id == approved.intent_id
            and any(effect.kind is EffectKind.PROTECT_FILL for effect in debt.effects)
            for debt in debts
        )

    async def settled_maker_fill(
        self, record: DispatchRecord, *, handoff_ns: int
    ) -> Decimal | None:
        execution = self.execution
        now = execution._clock.monotonic_ns()
        actual, text = await execution._financial.read_primary_origin(
            execution._records, record.key, deadline_ns=now + execution._wait_ns
        )
        from trader.risk.paper_maker_cancel import maker_cancel_due, original_plan  # noqa: PLC0415 -- Original native custody or late module cycle.

        payload = original_plan(text)
        facts = TypeAdapter(PlanFacts).validate_json(payload["facts_json"], strict=True)
        request = TypeAdapter(OrderRequest).validate_json(payload["request_json"], strict=True)
        if (
            actual != record
            or request.tif is not Tif.GTX
            or request.dispatch_key != record.key
            or facts.dispatch_key != record.key
            or facts.scope != record.scope
            or handoff_ns <= 0
        ):
            raise InvalidCommit("PAPER_MAKER_ORIGINAL_CHILD_TTL_REQUIRED")
        due = maker_cancel_due(text, record)
        terminal_deadline = due + handoff_ns
        while execution._clock.monotonic_ns() < terminal_deadline:
            self.wake.clear()
            async with execution._lock:
                await execution._financial.refresh_market(
                    execution._runtime, deadline_ns=terminal_deadline
                )
            order = execution._records.order(record.key)
            if order is None:
                return None
            if order.state in TERMINAL:
                return order.cumulative_quantity
            # refresh_market's original event delivery protects EVERY partial before
            # returning. No waiting, cancel or next child precedes that protection.
            now = execution._clock.monotonic_ns()
            if now >= due or self.stop_reason() is not None:
                from trader.sys.service.paper_entry_cancel import cancel_maker_child  # noqa: PLC0415 -- Original native custody or late module cycle.

                await cancel_maker_child(
                    execution._records, execution._financial, record, deadline_ns=terminal_deadline
                )
                order = execution._records.order(record.key)
                return (
                    None
                    if order is None or order.state not in TERMINAL
                    else order.cumulative_quantity
                )
            try:
                async with asyncio.timeout((due - now) / 1_000_000_000):
                    await self.wake.wait()
            except TimeoutError:
                pass
        return None
