"""Conditional PAPER plan lifecycle over real risk, authority and journal ports.

No admission reserves money. Journal publication precedes exposure. A caller's
cancellation does not abandon a started publication: close() drains retained
operations before providers retire. No lock is held across risk, Store or pin I/O.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Protocol, TypeVar

from trader.plans.rules import RESTART_GAP_MS
from trader_domain.clock import NS_PER_MS
from trader_domain.plan_eval import (
    INITIAL_STATE,
    Decision,
    DecisionKind,
    Evaluation,
    Tri,
    intent_of_plan,
)
from trader_domain.plan_intent import PlanIntentInputs, PlanIntentSeed
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
    PendingPlanFire,
    PlanTransition,
)
from trader_domain.plan_stage_use import FireUseContext, capture_plan_stage_use
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Sequence

    from trader_domain.plan_intent import PlanAuthority
    from trader_domain.promotion_mode import StageUseView
    from trader_domain.risk_ports import RiskGate

R = TypeVar("R", bound=ExecutionPlanRecord | PendingPlanFire)

_TERMINAL = frozenset(
    {
        ExecutionPlanStatus.COMPLETED,
        ExecutionPlanStatus.REFUSED,
        ExecutionPlanStatus.EXPIRED,
        ExecutionPlanStatus.INVALIDATED,
    }
)


class PlanJournal(Protocol):
    """Owned Store CAS; an exception never means a successful publication.

    Production uses the original PAPER writer. This port publishes lifecycle
    changes; FIRE/OCO are prepared and go through the native joint TX1 instead.
    """

    async def compare_and_append(
        self, previous_revision: int | None, record: ExecutionPlanRecord
    ) -> None: ...
    async def load(self, *, max_records: int) -> Sequence[ExecutionPlanRecord]: ...


class AttestedAuthorityPort(Protocol):
    """Fresh lookup from the genuine registered-decision/arming producer."""

    def current(
        self, request: ExecutionPlanRequest, *, now_utc_ns: int
    ) -> PlanAuthority | None: ...


class PlanResources(Protocol):
    """Actual capacity, strict input readiness and pin ownership; no healthy defaults."""

    async def capacity(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> bool: ...
    async def pin(self, request: ExecutionPlanRequest) -> None: ...
    async def unpin(self, request: ExecutionPlanRequest) -> None: ...
    async def readiness(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> str | None: ...
    async def is_flat(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> bool: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanBookLimits:
    max_records: int
    max_live: int
    max_per_symbol: int
    max_per_lineage: int

    def __post_init__(self) -> None:
        if any(
            type(n) is not int or n <= 0
            for n in (self.max_records, self.max_live, self.max_per_symbol, self.max_per_lineage)
        ):
            raise ValueError("plan limits are explicit positive registered integers")


class PlanBusyError(RuntimeError):
    pass


class PlanBook:
    def __init__(
        self,
        *,
        journal: PlanJournal,
        authorities: AttestedAuthorityPort,
        risk: RiskGate,
        resources: PlanResources,
        limits: PlanBookLimits,
        current_utc_ns: Callable[[], int],
        stage_use_view: StageUseView | None = None,
    ) -> None:
        self._journal, self._authorities, self._risk = journal, authorities, risk
        self._resources, self._limits = resources, limits
        self._now = current_utc_ns
        self._stage_use_view = stage_use_view
        self._records: dict[str, ExecutionPlanRecord] = {}
        self._jobs: dict[str, asyncio.Task[ExecutionPlanRecord | PendingPlanFire]] = {}
        self._closed = False
        self._pending_fires: dict[str, PendingPlanFire] = {}
        self._pending_members: dict[str, str] = {}
        self._resolving: set[str] = set()
        self._pinned: dict[str, ExecutionPlanRequest] = {}

    def records(self) -> tuple[ExecutionPlanRecord, ...]:
        return tuple(self._records[k] for k in sorted(self._records))

    def get(self, plan_id: str) -> ExecutionPlanRecord:
        return self._records[plan_id]

    async def _operation(self, key: str, factory: Callable[[], Coroutine[object, object, R]]) -> R:
        if self._closed:
            raise RuntimeError("plan book is closed")
        if key in self._pending_members:
            raise PlanBusyError("an original pending TX1 batch owns this plan")
        if key not in self._records and key not in self._jobs:
            allocated = set(self._records) | set(self._jobs)
            if len(allocated) >= self._limits.max_records:
                raise ValueError("PLAN_RECORD_ALLOCATION_EXHAUSTED")
        old = self._jobs.get(key)
        if old is not None:
            if not old.done():
                raise PlanBusyError("a publication for this plan is still running")
            # Observe and deliver a prior failure before attempting another mutation.
            old.result()
            del self._jobs[key]
        task = asyncio.create_task(factory())
        self._jobs[key] = task
        task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        result = await asyncio.shield(task)
        if self._jobs.get(key) is task:
            del self._jobs[key]
        return result

    async def _save(self, record: ExecutionPlanRecord) -> ExecutionPlanRecord:
        if record.status is ExecutionPlanStatus.TRIGGERED:
            raise ValueError("FIRE belongs to the original joint TX1, never a separate append")
        old = self._records.get(record.plan_id)
        previous = None if old is None else old.revision
        if record.revision != (0 if previous is None else previous + 1):
            raise ValueError("plan revision is the next original revision")
        await self._journal.compare_and_append(previous, record)
        self._records[record.plan_id] = record
        if record.status in _TERMINAL and record.plan_id in self._pinned:
            await self._resources.unpin(self._pinned[record.plan_id])
            del self._pinned[record.plan_id]
        return record

    @staticmethod
    def _next_record(old: ExecutionPlanRecord, **changes: object) -> ExecutionPlanRecord:
        fields = {name: getattr(old, name) for name in type(old).model_fields}
        fields.update(changes, revision=old.revision + 1)
        return ExecutionPlanRecord(**fields)

    async def _change(self, old: ExecutionPlanRecord, **changes: object) -> ExecutionPlanRecord:
        fields = {name: getattr(old, name) for name in type(old).model_fields}
        fields.update(changes, revision=old.revision + 1)
        # Existing codec validates every lifecycle transition, not model_copy bypass.
        return await self._save(ExecutionPlanRecord(**fields))

    def _capacity(self, request: ExecutionPlanRequest) -> bool:
        live = [r for r in self._records.values() if r.status not in _TERMINAL]
        return (
            len(live) <= self._limits.max_live
            and sum(r.request.plan.symbol == request.plan.symbol for r in live)
            <= self._limits.max_per_symbol
            and sum(r.request.plan.lineage_id == request.plan.lineage_id for r in live)
            <= self._limits.max_per_lineage
        )

    async def admit(  # noqa: C901 -- Ordered fail-closed admission/publish steps remain explicit.
        self, request: ExecutionPlanRequest, *, inputs: PlanIntentInputs
    ) -> ExecutionPlanRecord:
        key = request.admitted.plan_id

        async def operation() -> ExecutionPlanRecord:  # noqa: PLR0911 -- Each actual admission refusal terminates the pipeline.
            old = self._records.get(key)
            if old is not None:
                if old.request != request:
                    raise ValueError("same plan identity has conflicting original financial inputs")
                return await self._fresh(key, self._now())
            if len(self._records) >= self._limits.max_records:
                raise ValueError("PLAN_RECORD_ALLOCATION_EXHAUSTED")
            if inputs.template != request.template:
                raise ValueError("feasibility uses the original entry template")
            record = await self._save(
                ExecutionPlanRecord(
                    request=request,
                    revision=0,
                    status=ExecutionPlanStatus.CREATED,
                    observed_utc_ns=inputs.now_utc_ns,
                    authority=None,
                    not_after_utc_ns=request.plan.valid_until_ms * NS_PER_MS,
                    evaluator_state=INITIAL_STATE,
                    fire_seq=None,
                    intent=None,
                    reason=None,
                )
            )
            if inputs.now_utc_ns >= record.not_after_utc_ns:
                return await self._change(
                    record, status=ExecutionPlanStatus.EXPIRED, reason="PLAN_EXPIRED"
                )
            authority = self._authorities.current(request, now_utc_ns=inputs.now_utc_ns)
            if authority is None:
                return await self._change(
                    record, status=ExecutionPlanStatus.REFUSED, reason="NO_REGISTERED_AUTHORITY"
                )
            intent = intent_of_plan(request.admitted, authority, inputs, request.ids)
            if not self._capacity(request) or not await self._resources.capacity(
                request, now_utc_ns=inputs.now_utc_ns
            ):
                return await self._change(
                    record, status=ExecutionPlanStatus.REFUSED, reason="PLAN_CAPACITY"
                )
            answer = await self._risk.dry_run(intent)
            verdict = answer.verdict
            if (
                not verdict.dry_run
                or verdict.intent_id != intent.intent_id
                or verdict.book is not RiskBook.PAPER
                or verdict.venue is not intent.venue
                or verdict.effect is not IntentEffect.RISK_INCREASING
                or answer.approval is not None
                or verdict.decision is VerdictDecision.REJECTED
            ):
                return await self._change(
                    record, status=ExecutionPlanStatus.REFUSED, reason="FEASIBILITY_REFUSED"
                )
            # Every awaited read may have changed registered coverage. Do not keep an old grant.
            current_now = self._now()
            if current_now >= authority.not_after(request.admitted):
                return await self._change(
                    record,
                    status=ExecutionPlanStatus.EXPIRED,
                    reason="PLAN_EXPIRED",
                    observed_utc_ns=current_now,
                )
            if self._authorities.current(request, now_utc_ns=current_now) != authority:
                return await self._change(
                    record, status=ExecutionPlanStatus.REFUSED, reason="AUTHORITY_CHANGED"
                )
            if not self._capacity(request):
                return await self._change(
                    record, status=ExecutionPlanStatus.REFUSED, reason="PLAN_CAPACITY"
                )
            record = await self._change(
                record,
                status=ExecutionPlanStatus.ADMITTED,
                authority=authority,
                not_after_utc_ns=authority.not_after(request.admitted),
            )
            await self._resources.pin(request)
            self._pinned[key] = request
            return record

        return await self._operation(key, operation)

    async def arm(self, plan_id: str, *, now_utc_ns: int) -> ExecutionPlanRecord:
        async def operation() -> ExecutionPlanRecord:
            record = await self._fresh(plan_id, now_utc_ns)
            if record.status not in (ExecutionPlanStatus.ADMITTED, ExecutionPlanStatus.SUSPENDED):
                return record
            if record.reason == "OCO_UNTIL_FLAT" and not await self._resources.is_flat(
                record.request, now_utc_ns=self._now()
            ):
                return record
            if plan_id not in self._pinned:
                await self._resources.pin(record.request)
                self._pinned[plan_id] = record.request
            reason = await self._resources.readiness(record.request, now_utc_ns=now_utc_ns)
            record = await self._fresh(plan_id, self._now())
            if record.status in _TERMINAL:
                return record
            if reason is not None:
                return await self._change(
                    record, status=ExecutionPlanStatus.SUSPENDED, reason=reason
                )
            return await self._change(record, status=ExecutionPlanStatus.ARMED, reason=None)

        return await self._operation(plan_id, operation)

    async def _fresh(self, plan_id: str, now: int) -> ExecutionPlanRecord:
        if type(now) is not int or now < 0:
            raise ValueError("current exchange time is explicit")
        record = self._records[plan_id]
        if record.status in _TERMINAL or record.status is ExecutionPlanStatus.TRIGGERED:
            return record
        if now >= record.not_after_utc_ns:
            return await self._change(
                record,
                status=ExecutionPlanStatus.EXPIRED,
                observed_utc_ns=now,
                reason="PLAN_EXPIRED",
            )
        current = self._authorities.current(record.request, now_utc_ns=now)
        if current is None or current != record.authority:
            return await self._change(
                record,
                status=ExecutionPlanStatus.INVALIDATED,
                observed_utc_ns=now,
                reason="AUTHORITY_CHANGED",
            )
        return record

    async def refresh(self, plan_id: str, *, now_utc_ns: int) -> ExecutionPlanRecord:
        return await self._operation(plan_id, lambda: self._fresh(plan_id, now_utc_ns))

    async def evaluated(
        self, plan_id: str, result: Evaluation, *, inputs: PlanIntentInputs | PlanIntentSeed
    ) -> ExecutionPlanRecord | PendingPlanFire:
        async def operation() -> ExecutionPlanRecord | PendingPlanFire:
            old = await self._fresh(plan_id, inputs.now_utc_ns)
            if old.status is not ExecutionPlanStatus.ARMED:
                return old
            if isinstance(inputs, PlanIntentInputs):
                if inputs.template != old.request.template:
                    raise ValueError("fire economics must be the original template")
            elif (
                inputs.book is not old.request.template.book
                or inputs.instrument != old.request.template.instrument_key
                or inputs.authority_kind is not old.request.template.authority_kind
            ):
                raise ValueError(
                    "fresh FIRE economics keep the original book/instrument/authority kind"
                )
            fire = next((d for d in result.decisions if d.kind is DecisionKind.FIRE), None)
            if fire is not None:
                return await self._prepare_fire(old, result, fire, inputs)
            return await self._record_evaluation(old, result, now_utc_ns=inputs.now_utc_ns)

        return await self._operation(plan_id, operation)

    async def observed(
        self, plan_id: str, result: Evaluation, *, now_utc_ns: int
    ) -> ExecutionPlanRecord:
        """Apply an original non-FIRE evaluation without requiring price/economic facts.

        Expiry, invalidation and cross memory remain live when no entry can be
        priced. A real FIRE must take evaluated() with its actual economic input.
        """
        if type(now_utc_ns) is not int or now_utc_ns < 0:
            raise ValueError("current exchange time is explicit")
        if any(decision.kind is DecisionKind.FIRE for decision in result.decisions):
            raise ValueError("FIRE requires the original current economic inputs")

        async def operation() -> ExecutionPlanRecord:
            old = await self._fresh(plan_id, now_utc_ns)
            if old.status is not ExecutionPlanStatus.ARMED:
                return old
            return await self._record_evaluation(old, result, now_utc_ns=now_utc_ns)

        return await self._operation(plan_id, operation)

    async def _record_evaluation(
        self, old: ExecutionPlanRecord, result: Evaluation, *, now_utc_ns: int
    ) -> ExecutionPlanRecord:
        terminal = {
            DecisionKind.EXPIRE: ExecutionPlanStatus.EXPIRED,
            DecisionKind.INVALIDATE: ExecutionPlanStatus.INVALIDATED,
        }
        status = terminal.get(result.outcome, old.status)
        if status is not old.status:
            return await self._change(
                old,
                evaluator_state=result.state,
                status=status,
                reason=result.outcome.value,
                observed_utc_ns=now_utc_ns,
            )
        if result.state != old.evaluator_state:
            # Cross memory is operational state. Replaying it after restart
            # still needs original S11/hub/current checks; no per-tick FULL.
            fields = {name: getattr(old, name) for name in type(old).model_fields}
            fields["evaluator_state"] = result.state
            old = ExecutionPlanRecord(**fields)
            self._records[old.plan_id] = old
        return old

    async def _prepare_fire(
        self,
        old: ExecutionPlanRecord,
        result: Evaluation,
        fire: Decision,
        inputs: PlanIntentInputs | PlanIntentSeed,
    ) -> ExecutionPlanRecord | PendingPlanFire:
        if (
            fire.plan_id != old.plan_id
            or fire.rv != old.request.plan.rv
            or fire.adapt_set_id != inputs.adapt_set_id
        ):
            raise ValueError("FIRE must belong to this plan/version/adaptation cut")
        authority = self._authorities.current(old.request, now_utc_ns=inputs.now_utc_ns)
        if authority is None or authority != old.authority:
            return await self._change(
                old, status=ExecutionPlanStatus.INVALIDATED, reason="AUTHORITY_CHANGED"
            )
        stage_use = None
        if self._stage_use_view is not None:
            stage_use = capture_plan_stage_use(
                self._stage_use_view,
                context=FireUseContext(
                    plan_id=old.plan_id,
                    fire_seq=fire.seq,
                    ids=old.request.ids,
                    instrument=old.request.template.instrument_key,
                    fire_utc_ns=inputs.now_utc_ns,
                ),
            )
        intent = intent_of_plan(old.request.admitted, authority, inputs, old.request.ids)
        primary = self._next_record(
            old,
            evaluator_state=result.state,
            status=ExecutionPlanStatus.TRIGGERED,
            observed_utc_ns=inputs.now_utc_ns,
            fire_seq=fire.seq,
            fire_ref_price=inputs.fire_ref_price,
            fire_adapt_set_id=fire.adapt_set_id,
            fire_stage_use=stage_use,
            intent=intent,
            reason=None,
        )
        transitions = [PlanTransition(previous_revision=old.revision, record=primary)]
        for peer in self.records():
            if (
                peer.plan_id != old.plan_id
                and peer.request.template.book is old.request.template.book
                and peer.request.plan.symbol == old.request.plan.symbol
                and peer.status
                in (
                    ExecutionPlanStatus.ARMED,
                    ExecutionPlanStatus.ADMITTED,
                    ExecutionPlanStatus.SUSPENDED,
                )
            ):
                if peer.plan_id in self._pending_members:
                    raise PlanBusyError("another pending TX1 owns an OCO peer")
                job = self._jobs.get(peer.plan_id)
                if job is not None:
                    if not job.done():
                        raise PlanBusyError("an OCO peer publication is still running")
                    job.result()
                suspended = self._next_record(
                    peer,
                    status=ExecutionPlanStatus.SUSPENDED,
                    observed_utc_ns=inputs.now_utc_ns,
                    reason="OCO_UNTIL_FLAT",
                )
                transitions.append(
                    PlanTransition(previous_revision=peer.revision, record=suspended)
                )
        batch = PendingPlanFire(transitions=tuple(transitions))
        # No await and no database work: reserve the whole finite batch locally.
        self._pending_fires[batch.plan_id] = batch
        for transition in batch.transitions:
            self._pending_members[transition.record.plan_id] = batch.plan_id
        return batch

    def pending_fires(self) -> tuple[PendingPlanFire, ...]:
        return tuple(self._pending_fires[k] for k in sorted(self._pending_fires))

    def pending_member_ids(self) -> frozenset[str]:
        return frozenset(self._pending_members)

    async def reconcile_fire(
        self, pending: PendingPlanFire
    ) -> tuple[ExecutionPlanRecord, ...] | None:
        if pending.plan_id in self._resolving:
            raise PlanBusyError("a readback already owns this pending batch")
        self._resolving.add(pending.plan_id)
        try:
            return await self._readback_fire(pending)
        finally:
            self._resolving.discard(pending.plan_id)

    async def _readback_fire(
        self, pending: PendingPlanFire
    ) -> tuple[ExecutionPlanRecord, ...] | None:
        """Confirm only an actual complete Store readback. Absence is not a retry grant."""
        if self._pending_fires.get(pending.plan_id) != pending:
            raise ValueError("this book does not own that pending batch")
        rows = {
            r.plan_id: r for r in await self._journal.load(max_records=self._limits.max_records)
        }
        actual = [rows.get(t.record.plan_id) for t in pending.transitions]
        if all(row == t.record for row, t in zip(actual, pending.transitions, strict=True)):
            confirmed = tuple(t.record for t in pending.transitions)
            for record in confirmed:
                self._records[record.plan_id] = record
            for record in confirmed:
                del self._pending_members[record.plan_id]
            del self._pending_fires[pending.plan_id]
            return confirmed
        if all(
            row is not None
            and row.revision == t.previous_revision
            and row.request == t.record.request
            for row, t in zip(actual, pending.transitions, strict=True)
        ):
            return None
        # A partial/mismatched batch never changes local lifecycle or releases
        # ownership. The actual writer/recovery owner must resolve it.
        raise ValueError("joint TX1 readback is conflicting or incomplete")

    async def cancel_pending_fire(
        self, pending: PendingPlanFire, *, reason: str, now_utc_ns: int
    ) -> ExecutionPlanRecord | None:
        """Cancel a known unsent fire using real CAS; never cancel on UNKNOWN.

        If TX1 already won, its actual rows win and P5 owns the outcome. A later
        old TX1 cannot pass the revision changed by a successful cancellation.
        """
        if pending.plan_id in self._resolving:
            raise PlanBusyError("a readback already owns this pending batch")
        self._resolving.add(pending.plan_id)
        try:
            confirmed = await self._readback_fire(pending)
            if confirmed is not None:
                return None
            old = self._records[pending.plan_id]
            canceled = self._next_record(
                old,
                status=ExecutionPlanStatus.INVALIDATED,
                observed_utc_ns=now_utc_ns,
                reason=reason,
            )
            result = await self._save(canceled)
            for transition in pending.transitions:
                del self._pending_members[transition.record.plan_id]
            del self._pending_fires[pending.plan_id]
            return result
        finally:
            self._resolving.discard(pending.plan_id)

    async def complete(self, plan_id: str, *, reason: str, now_utc_ns: int) -> ExecutionPlanRecord:
        async def operation() -> ExecutionPlanRecord:
            record = self._records[plan_id]
            if record.status is not ExecutionPlanStatus.TRIGGERED:
                return record
            return await self._change(
                record,
                status=ExecutionPlanStatus.COMPLETED,
                reason=reason,
                observed_utc_ns=now_utc_ns,
            )

        return await self._operation(plan_id, operation)

    async def restore(self, *, now_utc_ns: int, restart_gap_ms: int) -> None:
        if self._records or self._jobs or type(restart_gap_ms) is not int or restart_gap_ms < 0:
            raise ValueError("restore needs an empty book and an explicit nonnegative gap")
        rows = tuple(await self._journal.load(max_records=self._limits.max_records))
        if len(rows) > self._limits.max_records:
            raise ValueError("PLAN_RECOVERY_ALLOCATION_EXHAUSTED")
        if len({r.plan_id for r in rows}) != len(rows):
            raise ValueError("recovery rows have unique plan identities")
        self._records = {r.plan_id: r for r in rows}
        for record in rows:
            if record.status in _TERMINAL or record.status is ExecutionPlanStatus.TRIGGERED:
                continue
            state = record.evaluator_state
            if now_utc_ns >= record.not_after_utc_ns:
                status, reason = ExecutionPlanStatus.EXPIRED, "PLAN_EXPIRED"
            elif restart_gap_ms > RESTART_GAP_MS:
                status, reason = ExecutionPlanStatus.INVALIDATED, "RESTART_GAP"
            else:
                status = ExecutionPlanStatus.SUSPENDED
                # Restart is no evidence that the original OCO position is flat.
                reason = (
                    "OCO_UNTIL_FLAT"
                    if record.reason == "OCO_UNTIL_FLAT"
                    else "RESTART_RECHECK_REQUIRED"
                )
                # Only recovery starts a new tape lifetime. Ordinary readiness
                # suspension keeps its activation-side and continuous-tape state.
                state = replace(state, previous=Tri.UNKNOWN, arm_until_ms=None, crosses=())
            await self._change(
                record,
                status=status,
                reason=reason,
                observed_utc_ns=now_utc_ns,
                evaluator_state=state,
            )

    async def close(self) -> None:
        self._closed = True
        jobs = tuple(self._jobs.values())
        if jobs:
            results = await asyncio.gather(
                *(asyncio.shield(j) for j in jobs), return_exceptions=True
            )
            failures = [r for r in results if isinstance(r, BaseException)]
            if failures:
                raise BaseExceptionGroup("plan publication failures", failures)
        self._jobs.clear()
        if self._pending_fires:
            raise PlanBusyError(
                "pending TX1 batches retain their work and pins until actual reconciliation"
            )
        for key, request in tuple(self._pinned.items()):
            await self._resources.unpin(request)
            del self._pinned[key]
