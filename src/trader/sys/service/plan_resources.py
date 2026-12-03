"""Original native PAPER reads and Hub lease resources for PlanBook.

This adapter owns no financial actor, Store query, clock correction, gate formula
or healthy default. Capacity/readiness use the existing minimum-size P4 preview;
flat uses one native state READ so a market fault cannot manufacture a position.
All bounds/durations are explicit original registered settings or task budgets.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.marketdata.watch import WatchPriority, WatchRefused
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_S
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import TERMINAL, OrderRecord
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.marketdata.session import HubWatchLease, MarketHub
    from trader.risk.engine import PreviewPacket
    from trader.risk.native_paper import NativePaperSourceRead
    from trader.sys.service.paper_inputs import NativePaperInputs
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.clock import Clock
    from trader_domain.plan_records import ExecutionPlanRequest
    from trader_domain.risk_inputs import PaperAccountState
    from trader_domain.risk_verdict import FeasibilityAnswer


class PlanResourceUnavailableError(RuntimeError):
    """An actual resource, allocation or current native fact is unavailable."""


@dataclass(frozen=True, slots=True)
class PlanResourceRead:
    captured: NativePaperSourceRead | None
    packet: PreviewPacket | None
    answer: FeasibilityAnswer | None
    error: BaseException | None
    deadline_ns: int


class PlanResourceReadError(PlanResourceUnavailableError):
    """A visible error retaining its actual completed read, not a successful default."""

    def __init__(self, read: PlanResourceRead, cause: BaseException) -> None:
        super().__init__("PLAN_NATIVE_RESOURCE_READ_FAILED")
        self.read, self.cause = read, cause


@dataclass(slots=True)
class PlanResourceReadCell:
    """One operation's inherited reference; child-task assignment cannot lose DATA.

    The callback is synchronous in-memory retention, never I/O or a financial
    publication. A snapshot is retained each time an original operand completes.
    """

    deadline_ns: int
    max_receipts: int
    retain: Callable[[PlanResourceRead], None]
    captured: NativePaperSourceRead | None = None
    packet: PreviewPacket | None = None
    answer: FeasibilityAnswer | None = None
    error: BaseException | None = None

    def snapshot(self) -> PlanResourceRead:
        return PlanResourceRead(
            self.captured, self.packet, self.answer, self.error, self.deadline_ns
        )

    def publish(self) -> PlanResourceRead:
        read = self.snapshot()
        try:
            self.retain(read)
        except (
            BaseException
        ) as error:  # Preserve completed DATA even when its mandatory retention fails.
            raise PlanResourceReadError(read, error) from error
        return read

    def failed(self, error: BaseException) -> None:
        if self.error is None:
            self.error = error
        elif self.error is not error:
            self.error = BaseExceptionGroup("native resource read failures", [self.error, error])
        self.publish()


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanResourceBudget:
    """Caller-owned allocations; no production cap, age or duration is supplied here."""

    max_pins: int
    max_reads: int
    max_receipts: int
    max_accounts: int
    max_positions: int
    max_machine_rows: int
    processing_ns: int
    max_source_age_ns: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (
                self.max_pins,
                self.max_reads,
                self.max_receipts,
                self.max_accounts,
                self.max_positions,
                self.max_machine_rows,
                self.processing_ns,
                self.max_source_age_ns,
            )
        ):
            raise ValueError("original positive resource task allocations are required")


@dataclass(slots=True)
class _ReadSlot:
    request: ExecutionPlanRequest
    read: PlanResourceRead


def _remaining(clock: Clock, deadline_ns: int) -> float:
    remaining = deadline_ns - clock.monotonic_ns()
    if remaining <= 0:
        raise TimeoutError("original plan resource deadline expired")
    return remaining / NS_PER_S


class NativePlanResources:
    """One loop-owned PlanResources adapter borrowing the actual started service.

    A capacity check reserves nothing. Actual pin admission still occurs through
    the original Hub policy. Close releases owned pins only; service/Store/native
    READ retirement remains with their original owners after PlanBook drains.
    """

    def __init__(
        self, service: NativePaperService, *, clock: Clock, budget: PlanResourceBudget, owner: str
    ) -> None:
        if not owner or not owner.isprintable():
            raise ValueError("an explicit resource owner label is required")
        self._service, self._clock, self._budget, self._owner = service, clock, budget, owner
        self._pins: dict[str, tuple[ExecutionPlanRequest, HubWatchLease]] = {}
        self._reads: dict[str, _ReadSlot] = {}
        self._pending: set[str] = set()
        self._closed = False

    def _preview(self) -> NativePaperInputs:
        if self._closed:
            raise PlanResourceUnavailableError("PLAN_RESOURCES_CLOSED")
        preview = self._service.preview_inputs
        if preview is None:
            raise PlanResourceUnavailableError("PLAN_NATIVE_PREVIEW_UNAVAILABLE")
        return preview

    def _hub(self) -> MarketHub:
        market = self._service.market_runtime
        if market is None:
            raise PlanResourceUnavailableError("PLAN_NATIVE_HUB_UNAVAILABLE")
        return market.hub

    @staticmethod
    def _key(request: ExecutionPlanRequest) -> str:
        if request.template.book is not RiskBook.PAPER:
            raise ValueError("plan resources borrow only the original PAPER book")
        return request.admitted.plan_id

    def retained(self, plan_id: str) -> PlanResourceRead | None:
        slot = self._reads.get(plan_id)
        return None if slot is None else slot.read

    @property
    def pinned(self) -> tuple[str, ...]:
        return tuple(self._pins)

    async def _read(self, request: ExecutionPlanRequest, *, state_only: bool) -> PlanResourceRead:
        plan_id = self._key(request)
        preview = self._preview()
        previous = self._reads.get(plan_id)
        if previous is not None and previous.request != request:
            raise ValueError("same plan resource identity has conflicting original inputs")
        if plan_id in self._pending:
            raise PlanResourceUnavailableError("PLAN_RESOURCE_READ_ALREADY_PENDING")
        if previous is None and len(self._reads) >= self._budget.max_reads:
            raise PlanResourceUnavailableError("PLAN_RESOURCE_READ_ALLOCATION_EXHAUSTED")
        deadline = self._clock.monotonic_ns() + self._budget.processing_ns
        slot = _ReadSlot(request, PlanResourceRead(None, None, None, None, deadline))
        self._reads[plan_id] = slot
        self._pending.add(plan_id)

        def retain(read: PlanResourceRead) -> None:
            slot.read = read

        try:
            async with asyncio.timeout(_remaining(self._clock, deadline)):
                if state_only:
                    result = await preview.plan_state_read(
                        max_receipts=self._budget.max_receipts, deadline_ns=deadline, retain=retain
                    )
                else:
                    result = await preview.plan_feasibility_read(
                        request.template,
                        max_receipts=self._budget.max_receipts,
                        deadline_ns=deadline,
                        retain=retain,
                    )
        except BaseException as error:
            # Keep completed operands before cancellation/deadline propagation.
            if not isinstance(error, PlanResourceReadError):
                prior = slot.read.error
                failure = (
                    error
                    if prior is None or prior is error
                    else BaseExceptionGroup("resource read and observer failed", [prior, error])
                )
                slot.read = replace(slot.read, error=failure)
            raise
        finally:
            self._pending.remove(plan_id)
        if result.error is not None:
            raise PlanResourceReadError(result, result.error)
        return result

    def _facts(
        self, read: PlanResourceRead, request: ExecutionPlanRequest
    ) -> tuple[NativePaperSourceRead, tuple[PaperAccountState, ...]] | None:
        captured = read.captured
        if captured is None:
            return None
        preview = self._preview()
        if not preview.plan_read_current(captured) or (
            read.packet is not None
            and (
                read.packet.expected != captured.stamp
                or read.packet.inputs.native_paper != captured.source
            )
        ):
            return None
        now = preview.plan_now_utc_ns()
        if now is None:
            return None
        accounts = native_paper_projection(captured.source).accounts
        if (
            not accounts
            or len(accounts) > self._budget.max_accounts
            or any(
                not account.durable
                or not account.reconciled
                or not 0 <= now - account.as_of_utc_ns <= self._budget.max_source_age_ns
                or len(account.positions) + len(account.working_entries)
                > self._budget.max_positions
                for account in accounts
            )
        ):
            return None
        key = request.template.instrument_key
        machine = captured.machine
        if (
            sum(account.venue_id is key.venue for account in accounts) != 1
            or max(len(machine.dispatches), len(machine.orders), len(machine.dispatch_states))
            > self._budget.max_machine_rows
            or not preview.plan_read_current(captured)
        ):
            return None
        return captured, accounts

    async def capacity(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> bool:
        del now_utc_ns  # Original P4/source owned corrected clock judges the fresh read.
        plan_id = self._key(request)
        if self._hub().watch_control is None:
            return False
        if plan_id not in self._pins and len(self._pins) >= self._budget.max_pins:
            return False
        read = await self._read(request, state_only=False)
        return (
            self._facts(read, request) is not None
            and read.answer is not None
            and read.answer.feasible
        )

    async def pin(self, request: ExecutionPlanRequest) -> None:
        self._preview()
        plan_id = self._key(request)
        known = self._pins.get(plan_id)
        if known is not None:
            if known[0] != request:
                raise ValueError("same plan pin has conflicting original inputs")
            if known[1].active:
                return
            raise PlanResourceUnavailableError("PLAN_OWNED_PIN_NO_LONGER_ACTIVE")
        if len(self._pins) >= self._budget.max_pins:
            raise PlanResourceUnavailableError("PLAN_PIN_ALLOCATION_EXHAUSTED")
        control = self._hub().watch_control
        if control is None:
            raise PlanResourceUnavailableError("PLAN_HOT_POLICY_UNAVAILABLE")
        lease = control.watch(
            request.plan.symbol, WatchPriority.PIN_PLAN, f"PLAN {plan_id}", owner=self._owner
        )
        if isinstance(lease, WatchRefused):
            raise PlanResourceUnavailableError(f"PLAN_PIN_{lease.reason.value}")
        self._pins[plan_id] = request, lease

    async def unpin(self, request: ExecutionPlanRequest) -> None:
        plan_id = self._key(request)
        known = self._pins.get(plan_id)
        if known is None:
            return
        if known[0] != request:
            raise ValueError("same plan unpin has conflicting original inputs")
        lease = known[1]
        lease.unpin()
        if lease.active:
            raise PlanResourceUnavailableError("PLAN_PIN_RETIREMENT_INCOMPLETE")
        del self._pins[plan_id]

    async def readiness(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> str | None:
        del now_utc_ns
        known = self._pins.get(self._key(request))
        if known is None or not known[1].active:
            return "PLAN_PIN_UNAVAILABLE"
        if not self._hub().readiness().ready:
            return "PLAN_HUB_UNREADY"
        read = await self._read(request, state_only=False)
        if self._facts(read, request) is None:
            return "PLAN_NATIVE_STATE_UNAVAILABLE"
        answer = read.answer
        if answer is None:
            return "PLAN_FEASIBILITY_UNAVAILABLE"
        if not answer.feasible:
            code = answer.binding_constraint or next(iter(answer.reason_codes), None)
            return "PLAN_FEASIBILITY_UNAVAILABLE" if code is None else code.value
        return None

    async def is_flat(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> bool:
        del now_utc_ns
        read = await self._read(request, state_only=True)
        facts = self._facts(read, request)
        if facts is None:
            return False
        captured, accounts = facts
        key = request.template.instrument_key
        if any(row.key == key for account in accounts for row in account.positions) or any(
            row.key == key for account in accounts for row in account.working_entries
        ):
            return False
        orders = {
            dispatch: TypeAdapter(OrderRecord).validate_json(raw, strict=True)
            for dispatch, raw in captured.machine.orders
        }
        for dispatch, raw in captured.machine.dispatches:
            record = DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
            if (
                record.instrument != key
                or record.reduce_only
                or dispatch.purpose is not DispatchPurpose.PRIMARY
            ):
                continue
            if orders[dispatch].state not in TERMINAL:
                return False
        return self._preview().plan_read_current(captured)

    async def close(self) -> None:
        self._closed = True
        errors: list[Exception] = []
        for request, _lease in tuple(self._pins.values()):
            try:
                await self.unpin(request)
            except Exception as error:  # noqa: BLE001 -- Retain debt; attempt every owned pin.
                errors.append(error)
        if errors:
            raise ExceptionGroup("plan resource pin retirement failed", errors)
