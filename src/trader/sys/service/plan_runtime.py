"""One original conditional PAPER runtime, borrowing its real service and producers.

The service owner supplies the original PAPER journal, strict resources and current
context/economic producers. Construction grants no readiness. Missing adapters do
not acquire healthy defaults; the caller still owns S11/Hub startup and retirement.
P19 measures elapsed BOOTTIME externally. This module only converts known units.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import ValidationError

from trader.plans.book import PlanBook
from trader.plans.trigger import TriggerEngine
from trader.sys.service.plans_wiring import NativePaperPlanExecutor
from trader_domain.arming import Authority
from trader_domain.clock import NS_PER_MS
from trader_domain.plan_intent import PlanAuthority
from trader_domain.plan_vocab import PlanOrigin
from trader_domain.risk_intent import REGISTERED_KIND, RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.plans.armings import ArmingBook
    from trader.plans.book import PlanBookLimits, PlanResources
    from trader.risk.inputs import AuthoritySource
    from trader.store.repos.plans import PlanRepository
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.guard_wire import RegisteredAuthority
    from trader_domain.plan_eval import Decision, PlanContext, TriggerEvent
    from trader_domain.plan_intent import PlanIntentInputs, PlanIntentSeed
    from trader_domain.plan_records import ExecutionPlanRecord, ExecutionPlanRequest
    from trader_domain.promotion_mode import StageUseView
    from trader_domain.risk_intent import AuthorityScope


def _observe_close(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


class PlanRuntimeUnavailableError(RuntimeError):
    """A real original startup dependency has no usable value."""


class PaperPlanAuthorities:
    """Current original registered grant, with live code-rule coverage when applicable.

    BrainOrderAuthorities publishes PLAN grants only. Code rules require a
    separate actual ARMING registry source: an ArmingBook sheet is not one.
    Absence is explicit. Source/journal failures propagate instead of becoming
    an empty successful registry, and reading never renews the original grant.
    """

    def __init__(
        self,
        *,
        brain: BookBrainAuthorities,
        code_authorities: AuthoritySource | None,
        armings: ArmingBook | None,
    ) -> None:
        self._brain, self._code, self._armings = brain, code_authorities, armings

    def current(self, request: ExecutionPlanRequest, *, now_utc_ns: int) -> PlanAuthority | None:
        if type(now_utc_ns) is not int or now_utc_ns < 0:
            raise ValueError("current corrected exchange time is explicit")
        reference = request.ids.decision_id
        template = request.template
        scope = template.authority_scope
        if template.authority_ref != reference or scope is None:
            return None
        coverage = None
        if request.plan.origin is PlanOrigin.BRAIN_PLAN:
            accepted = self._brain.accepted_entry(reference)
            if accepted is None or accepted[0].book is not RiskBook.PAPER:
                return None
            source: AuthoritySource = self._brain
        else:
            if self._code is None or self._armings is None:
                return None
            source = self._code
            covered = self._armings.coverage(
                lineage_id=request.plan.lineage_id,
                symbol=request.plan.symbol,
                side=request.plan.side,
                now_exch_ms=now_utc_ns // NS_PER_MS,
                family=request.family,
                cluster=request.cluster,
            )
            if not isinstance(covered, Authority) or covered.arm_id != reference:
                return None
            coverage = covered
        registered = source.registered_authorities().get(reference)
        if (
            registered is None
            or registered.kind.value != REGISTERED_KIND[request.plan.authority]
            or now_utc_ns >= registered.valid_until_utc_ns
        ):
            return None
        return self._join(request, registered, scope, coverage, now_utc_ns)

    @staticmethod
    def _join(
        request: ExecutionPlanRequest,
        registered: RegisteredAuthority,
        scope: AuthorityScope,
        coverage: Authority | None,
        now_utc_ns: int,
    ) -> PlanAuthority | None:
        try:
            authority = PlanAuthority(
                reference=request.ids.decision_id,
                registered=registered,
                scope=scope,
                coverage=coverage,
            )
        except ValidationError:
            # Current registered scope/factor/expiry no longer matches this
            # original request or current ArmingBook narrowing.
            return None
        if now_utc_ns >= authority.not_after(request.admitted):
            return None
        return authority


@dataclass(slots=True)
class PaperPlanRuntime:
    """Borrowed original actors. Close before the service and Store owners retire.

    The owning startup calls recover only after its genuine S11/Hub checks and
    explicitly rearms held records through the original Book. No replay, timer,
    authority acquisition or financial admission happens during recovery.
    """

    book: PlanBook
    trigger: TriggerEngine
    executor: NativePaperPlanExecutor
    _current_utc_ns: Callable[[], int]
    _closing: asyncio.Task[None] | None = field(default=None, init=False, repr=False, compare=False)

    async def recover(self, *, elapsed_ns: int | None) -> tuple[ExecutionPlanRecord, ...]:
        if elapsed_ns is None:
            raise PlanRuntimeUnavailableError("PLAN_RESTART_GAP_UNAVAILABLE")
        if type(elapsed_ns) is not int or elapsed_ns < 0:
            raise ValueError("restart elapsed BOOTTIME is a measured nonnegative integer")
        # Ceiling units preserves the strict original 120s boundary even for
        # an actual measured 120s + 1ns. There is no unknown-gap sentinel.
        gap_ms = (elapsed_ns + NS_PER_MS - 1) // NS_PER_MS
        await self.book.restore(now_utc_ns=self._current_utc_ns(), restart_gap_ms=gap_ms)
        return self.book.records()

    async def close(self) -> None:
        # One owner task drains the original Trigger/Book. Cancelled observers
        # leave it running and later observers receive the same terminal result.
        if self._closing is None:
            self._closing = asyncio.create_task(self.trigger.close())
            self._closing.add_done_callback(_observe_close)
        await asyncio.shield(self._closing)


def build_paper_plans(  # noqa: PLR0913 -- Independent original owners/facts and two clock domains.
    *,
    service: NativePaperService,
    journal: PlanRepository,
    authorities: PaperPlanAuthorities,
    resources: PlanResources,
    limits: PlanBookLimits,
    context: Callable[[ExecutionPlanRecord], PlanContext],
    inputs: Callable[[ExecutionPlanRecord, TriggerEvent], PlanIntentInputs] | None,
    current_utc_ns: Callable[[], int],
    monotonic_ns: Callable[[], int],
    stage_use_view: StageUseView | None,
    fire_inputs: Callable[[ExecutionPlanRecord, TriggerEvent, Decision], PlanIntentSeed]
    | None = None,
) -> PaperPlanRuntime:
    """Build the actual actors once, using the SAME started native preview risk.

    Resource/context/input arguments are original required producers, not inferred
    facts or readiness flags. The native caller owns their lifetimes and ordering.
    """
    preview = service.preview_inputs
    if preview is None:
        raise PlanRuntimeUnavailableError("PLAN_NATIVE_PREVIEW_UNAVAILABLE")
    executor = NativePaperPlanExecutor(
        service, current_utc_ns=current_utc_ns, monotonic_ns=monotonic_ns
    )
    book = PlanBook(
        journal=journal,
        authorities=authorities,
        risk=preview.risk,
        resources=resources,
        limits=limits,
        current_utc_ns=current_utc_ns,
        stage_use_view=stage_use_view,
    )
    trigger = TriggerEngine(
        book=book,
        executor=executor,
        context=context,
        inputs=inputs,
        current_utc_ns=current_utc_ns,
        fire_inputs=fire_inputs,
    )
    return PaperPlanRuntime(book, trigger, executor, current_utc_ns)
