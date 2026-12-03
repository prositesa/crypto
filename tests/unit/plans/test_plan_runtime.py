"""Actual brain journal/PAPER Store with labelled preview/resource/submit doubles.

The original factory, Book and evaluator execute here. No double supplies a
financial approval, native readiness, S11 result or committed FIRE outcome.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.plans.test_armings import Health, entry, sheet
from tests.unit.plans.test_book import PreviewRisk, ResourceReader
from tests.unit.plans.test_plan_intent import intent_case
from tests.unit.plans.test_trigger import healthy_events
from tests.unit.service.test_paper_brain_authority import published_authorities
from trader.execution.engine import ExecStatus, ExecutionReport
from trader.plans.armings import ArmingBook, ArmingBookLimits
from trader.plans.book import PlanBook, PlanBookLimits
from trader.plans.trigger import TriggerEngine
from trader.store import core_database_settings
from trader.store.migrate import paper_database_settings
from trader.store.repos.plans import PlanRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.paper_brain_authority import BrainAuthorityUnavailableError
from trader.sys.service.paper_service import NativePaperService
from trader.sys.service.plan_runtime import (
    PaperPlanAuthorities,
    PaperPlanRuntime,
    PlanRuntimeUnavailableError,
    build_paper_plans,
)
from trader_domain.arming import ArmingParams, Authority
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CostFacts,
    CoverageFacts,
    GuardUpdate,
    LastTrade,
    PlanContext,
    StateUpdate,
)
from trader_domain.plan_intent import PlanIntentIds, PlanIntentInputs
from trader_domain.plan_records import ExecutionPlanRequest, ExecutionPlanStatus
from trader_domain.plan_vocab import PlanOrigin
from trader_domain.risk_intent import AuthorityScope, RiskBook, TradeIntent

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from typing import Never

    from trader.plans.trigger import PlanDispatchResult
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader_domain.plan_eval import TriggerEvent
    from trader_domain.plan_records import ExecutionPlanRecord, PendingPlanFire

D = Decimal
AT_NS = 1_800_000_000_000_000_000


def request_from_registered(
    source: BookBrainAuthorities, reference: str, clock: ManualClock, *, symbol: str = "BTCUSDT"
) -> tuple[ExecutionPlanRequest, PlanIntentInputs]:
    """Explicit original fixture economics and real committed authority coordinates."""
    original, _unused_unit_authority, inputs, original_ids = intent_case(
        origin=PlanOrigin.BRAIN_PLAN
    )
    registered = source.registered_authorities()[reference]
    scope = AuthorityScope.model_validate(
        {
            "symbols": [symbol],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": ["LONG"],
        }
    )
    now_ms = clock.now_utc_ns() // NS_PER_MS
    plan = replace(
        original.spec,
        symbol=symbol,
        created_at_ms=now_ms,
        activated_at_ms=now_ms,
        valid_until_ms=now_ms + 600_000,
    )
    fields = inputs.template.model_dump(mode="json")
    fields.update(
        symbol=symbol,
        reference_symbol=symbol,
        decision_id=reference,
        authority_ref=reference,
        authority_scope=scope.model_dump(mode="json"),
        authority_valid_until_utc_ns=registered.valid_until_utc_ns,
        created_utc_ns=clock.now_utc_ns(),
    )
    template = TradeIntent(**fields)
    ids = PlanIntentIds(
        strategy_version_id=original_ids.strategy_version_id,
        decision_id=reference,
        opportunity_id=original_ids.opportunity_id,
        occurrence=original_ids.occurrence,
    )
    request = ExecutionPlanRequest(
        plan=plan,
        template=template,
        ids=ids,
        family="CRYPTO",
        cluster="L1",
        adapt_set_id=inputs.adapt_set_id,
    )
    return request, PlanIntentInputs(
        template=template,
        now_utc_ns=clock.now_utc_ns(),
        fire_ref_price=D("2000"),
        adapt_set_id=inputs.adapt_set_id,
        authority_margin_ns=inputs.authority_margin_ns,
    )


def test_current_plan_authority_joins_actual_accepted_journal_and_keeps_original_expiry(
    tmp_path: Path,
) -> None:
    clock = ManualClock(AT_NS)
    with published_authorities(tmp_path / "brain", clock) as (owner, reference):
        assert reference is not None
        source = owner.for_book(RiskBook.PAPER)
        request, _inputs = request_from_registered(source, reference, clock)
        reader = PaperPlanAuthorities(brain=source, code_authorities=None, armings=None)
        actual = reader.current(request, now_utc_ns=clock.now_utc_ns())
        assert actual is not None
        assert actual.reference == reference
        assert actual.registered == source.registered_authorities()[reference]
        assert actual.scope == request.template.authority_scope
        assert actual.factor == D("0.4")
        assert actual.coverage is None
        clock.advance_ns(NS_PER_MS)
        assert reader.current(request, now_utc_ns=clock.now_utc_ns()) == actual
        assert reader.current(request, now_utc_ns=actual.not_after(request.admitted)) is None


def test_actual_scope_mismatch_and_other_book_do_not_acquire_a_plan_grant(tmp_path: Path) -> None:
    clock = ManualClock(AT_NS)
    with published_authorities(tmp_path / "brain", clock) as (owner, reference):
        assert reference is not None
        source = owner.for_book(RiskBook.PAPER)
        reader = PaperPlanAuthorities(brain=source, code_authorities=None, armings=None)
        other_symbol, _inputs = request_from_registered(source, reference, clock, symbol="ETHUSDT")
        assert reader.current(other_symbol, now_utc_ns=clock.now_utc_ns()) is None
        request, _inputs = request_from_registered(source, reference, clock)
        other_book = PaperPlanAuthorities(
            brain=owner.for_book(RiskBook.SIMULATION), code_authorities=None, armings=None
        )
        assert other_book.current(request, now_utc_ns=clock.now_utc_ns()) is None
        owner.close()
        with pytest.raises(BrainAuthorityUnavailableError, match="UNAVAILABLE"):
            reader.current(request, now_utc_ns=clock.now_utc_ns())


def test_real_arming_coverage_alone_is_not_a_registered_financial_grant(tmp_path: Path) -> None:
    clock = ManualClock(AT_NS)
    with published_authorities(tmp_path / "brain", clock) as (owner, _reference):
        admitted, _authority, inputs, ids = intent_case()
        request = ExecutionPlanRequest(
            plan=admitted.spec,
            template=inputs.template,
            ids=ids,
            family="CRYPTO",
            cluster="L1",
            adapt_set_id=inputs.adapt_set_id,
        )
        health = Health()
        at_ms = inputs.now_utc_ns // NS_PER_MS
        original = sheet(1, at_ms, entry(lineage=request.plan.lineage_id))
        original["arm_id"] = ids.decision_id
        # Use a catalogue that contains the actual request's lineage.
        armings = ArmingBook(
            catalogue={request.plan.lineage_id},
            fast_lineages=set(),
            params=ArmingParams(3600),
            limits=ArmingBookLimits(
                max_scope_entries=16, max_exclusions=8, max_pending_sheets=8, max_sheet_ids=32
            ),
            health=health,
        )
        armings.ingest(original, now_exch_ms=at_ms)
        assert isinstance(
            armings.coverage(
                lineage_id=request.plan.lineage_id,
                symbol=request.plan.symbol,
                side=request.plan.side,
                now_exch_ms=at_ms,
                family="CRYPTO",
                cluster="L1",
            ),
            Authority,
        )
        reader = PaperPlanAuthorities(
            brain=owner.for_book(RiskBook.PAPER), code_authorities=None, armings=armings
        )
        assert reader.current(request, now_utc_ns=inputs.now_utc_ns) is None


@dataclass
class RuntimeCase:
    runtime: PaperPlanRuntime
    request: ExecutionPlanRequest
    inputs: PlanIntentInputs
    risk: PreviewRisk
    resources: ResourceReader
    clock: ManualClock
    store: ExecutionStoreRuntime
    service: NativePaperService
    authorities: PaperPlanAuthorities


@contextmanager
def runtime_case(directory: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[RuntimeCase]:
    directory.mkdir()
    clock = ManualClock(AT_NS)
    with published_authorities(directory / "brain", clock) as (owner, reference):
        assert reference is not None
        request, inputs = request_from_registered(owner.for_book(RiskBook.PAPER), reference, clock)
        authorities = PaperPlanAuthorities(
            brain=owner.for_book(RiskBook.PAPER), code_authorities=None, armings=None
        )
        resources, risk = ResourceReader(), PreviewRisk()
        # Unit public-method boundary only: no NativePaperInputs/startup/financial
        # success is claimed by this controlled preview and submit boundary.
        monkeypatch.setattr(
            NativePaperService,
            "preview_inputs",
            property(lambda _service: SimpleNamespace(risk=risk)),
        )
        service = NativePaperService.__new__(NativePaperService)
        store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        settings = core_database_settings(directory)
        try:
            store.open_writer(settings, wait_for_dead_holder=True)
            store.open_paper(
                paper_database_settings(directory, busy_timeout_ms=settings.busy_timeout_ms)
            )
            assert store.plans.owner is store.open_paper_repository().owner
            runtime = new_runtime(service, store, authorities, resources, clock, request)
            yield RuntimeCase(
                runtime, request, inputs, risk, resources, clock, store, service, authorities
            )
        finally:
            store.close()


def new_runtime(
    service: NativePaperService,
    store: ExecutionStoreRuntime,
    authorities: PaperPlanAuthorities,
    resources: ResourceReader,
    clock: ManualClock,
    request: ExecutionPlanRequest,
) -> PaperPlanRuntime:
    context = PlanContext(
        AdaptCell(CellState.ON, request.adapt_set_id),
        CostFacts(D("0.02"), D("0.001"), D("0.05")),
        CoverageFacts((), frozenset({request.plan.lineage_id}), "CRYPTO", "L1"),
    )

    def economics(record: ExecutionPlanRecord, event: TriggerEvent) -> PlanIntentInputs:
        observed = event.exch_ms if event.receipt_ms is None else event.receipt_ms
        return PlanIntentInputs(
            template=record.request.template,
            now_utc_ns=observed * NS_PER_MS,
            fire_ref_price=D("2001"),
            adapt_set_id=request.adapt_set_id,
            authority_margin_ns=50_000_000,
        )

    return build_paper_plans(
        service=service,
        journal=store.plans,
        authorities=authorities,
        resources=resources,
        limits=PlanBookLimits(max_records=20, max_live=5, max_per_symbol=2, max_per_lineage=5),
        context=lambda _record: context,
        inputs=economics,
        current_utc_ns=clock.now_utc_ns,
        monotonic_ns=clock.monotonic_ns,
        stage_use_view=None,
    )


class SubmitBoundaryError(RuntimeError):
    pass


async def armed_crossing(case: RuntimeCase) -> LastTrade:
    assert await case.runtime.recover(elapsed_ns=0) == ()
    admitted = await case.runtime.book.admit(case.request, inputs=case.inputs)
    assert admitted.status is ExecutionPlanStatus.ADMITTED
    armed = await case.runtime.book.arm(admitted.plan_id, now_utc_ns=AT_NS)
    assert armed.status is ExecutionPlanStatus.ARMED
    at_ms = AT_NS // NS_PER_MS
    deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    for event in healthy_events():
        assert isinstance(event, GuardUpdate | StateUpdate)
        scope = "BTCUSDT" if event.scope == "ETHUSDT" else event.scope
        assert (
            await case.runtime.trigger.process(
                replace(event, scope=scope, exch_ms=at_ms, receipt_ms=at_ms),
                deadline_ns=deadline,
            )
            == ()
        )
    assert (
        await case.runtime.trigger.process(
            LastTrade(8, at_ms, at_ms, "BTCUSDT", D("1999")), deadline_ns=deadline
        )
        == ()
    )
    case.clock.advance_ns(NS_PER_MS)
    return LastTrade(9, at_ms + 1, at_ms + 1, "BTCUSDT", D("2001"))


class CleanupBoundaryError(RuntimeError):
    pass


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_factory_real_book_and_evaluator_reach_same_native_submit_once_and_retain_unknown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cleanup_fails: bool,
) -> None:
    async def scenario() -> None:
        with runtime_case(tmp_path / "case", monkeypatch) as case:
            calls: list[PendingPlanFire] = []
            closes: list[PlanBook] = []
            original_close = PlanBook.close

            async def close_book(owner: PlanBook) -> None:
                closes.append(owner)
                await original_close(owner)
                if cleanup_fails:
                    raise CleanupBoundaryError("UNIT_AFTER_ORIGINAL_BOOK_CLEANUP")

            async def submit(
                _service: NativePaperService,
                intent: TradeIntent,
                *,
                deadline_ns: int,
                pending_plan_fire: PendingPlanFire | None = None,
            ) -> Never:
                assert pending_plan_fire is not None
                assert intent == pending_plan_fire.intent
                assert deadline_ns == FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                calls.append(pending_plan_fire)
                raise SubmitBoundaryError("UNIT_NATIVE_SUBMIT_UNAVAILABLE")

            monkeypatch.setattr(NativePaperService, "submit", submit)
            monkeypatch.setattr(PlanBook, "close", close_book)
            runtime = case.runtime
            try:
                crossing = await armed_crossing(case)
                deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                with pytest.raises(SubmitBoundaryError, match="UNIT_NATIVE"):
                    await runtime.trigger.process(crossing, deadline_ns=deadline)
                assert len(calls) == 1
                assert runtime.book.pending_fires() == (calls[0],)
                assert (await case.store.plans.load(max_records=20))[
                    0
                ].status is ExecutionPlanStatus.ARMED
                with pytest.raises(SubmitBoundaryError, match="UNIT_NATIVE"):
                    await runtime.trigger.process(crossing, deadline_ns=deadline)
                assert len(calls) == 1
                assert len(case.risk.calls) == 1
                # This labelled unit submit failed before entering a native
                # actor. Resolve that owned unit batch explicitly; production
                # UNKNOWN is never turned into NOT_SENT by runtime.close.
                await runtime.book.cancel_pending_fire(
                    calls[0], reason="UNIT_BOUNDARY_UNAVAILABLE", now_utc_ns=case.clock.now_utc_ns()
                )
                expected = BaseExceptionGroup if cleanup_fails else SubmitBoundaryError
                with pytest.raises(expected) as closed:
                    await runtime.close()
                assert not case.resources.pins
                assert closes == [runtime.book]
                if cleanup_fails:
                    assert isinstance(closed.value, BaseExceptionGroup)
                    assert [type(error) for error in closed.value.exceptions] == [
                        SubmitBoundaryError,
                        CleanupBoundaryError,
                    ]
                with pytest.raises(expected) as repeated:
                    await runtime.close()
                assert repeated.value is closed.value
                assert closes == [runtime.book]
            finally:
                for pending in runtime.book.pending_fires():
                    await runtime.book.cancel_pending_fire(
                        pending,
                        reason="UNIT_BOUNDARY_UNAVAILABLE",
                        now_utc_ns=case.clock.now_utc_ns(),
                    )
                # Preserve an earlier assertion/error while joining the same
                # terminal close task. There is no manual Book cleanup here.
                with suppress(SubmitBoundaryError, BaseExceptionGroup):
                    await runtime.close()

    asyncio.run(scenario())


async def cancel_close_observers(
    runtime: PaperPlanRuntime,
    closing: asyncio.Event,
    observers: list[asyncio.Task[None]],
    *,
    wait_s: float,
) -> None:
    async def observe_close(ready: asyncio.Event) -> None:
        ready.set()
        await runtime.close()

    for _ in range(2):
        ready = asyncio.Event()
        observer = asyncio.create_task(observe_close(ready))
        observers.append(observer)
        await asyncio.wait_for(ready.wait(), wait_s)
        await asyncio.wait_for(closing.wait(), wait_s)
        observer.cancel()
        with pytest.raises(asyncio.CancelledError):
            await observer


def test_cancelled_close_observers_retain_one_active_submit_and_do_not_unpin_early(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with runtime_case(tmp_path / "case", monkeypatch) as case:
            entered, release, closing = asyncio.Event(), asyncio.Event(), asyncio.Event()
            submitted: list[PendingPlanFire] = []
            trigger_closes: list[TriggerEngine] = []
            book_closes: list[PlanBook] = []
            original_trigger_close, original_book_close = TriggerEngine.close, PlanBook.close
            wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

            async def submit(
                _service: NativePaperService,
                intent: TradeIntent,
                *,
                deadline_ns: int,
                pending_plan_fire: PendingPlanFire | None = None,
            ) -> ExecutionReport:
                assert pending_plan_fire is not None
                assert deadline_ns == FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                submitted.append(pending_plan_fire)
                entered.set()
                await release.wait()
                # Explicit controlled negative method result, not a financial
                # approval or a claim that a native order has been dispatched.
                return ExecutionReport(intent.intent_id, ExecStatus.NOT_SENT)

            async def close_trigger(owner: TriggerEngine) -> None:
                trigger_closes.append(owner)
                closing.set()
                await original_trigger_close(owner)

            async def close_book(owner: PlanBook) -> None:
                book_closes.append(owner)
                await original_book_close(owner)

            monkeypatch.setattr(NativePaperService, "submit", submit)
            monkeypatch.setattr(TriggerEngine, "close", close_trigger)
            monkeypatch.setattr(PlanBook, "close", close_book)
            delivery: asyncio.Task[tuple[PlanDispatchResult, ...]] | None = None
            observers: list[asyncio.Task[None]] = []
            try:
                crossing = await armed_crossing(case)
                delivery = asyncio.create_task(
                    case.runtime.trigger.process(
                        crossing, deadline_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                    )
                )
                await asyncio.wait_for(entered.wait(), wait_s)
                await cancel_close_observers(case.runtime, closing, observers, wait_s=wait_s)
                assert (trigger_closes, book_closes) == ([case.runtime.trigger], [])
                assert case.resources.pins
                assert not delivery.done()
                release.set()
                (result,) = await asyncio.wait_for(delivery, wait_s)
                assert result.status == "NOT_SENT"
                await asyncio.wait_for(case.runtime.close(), wait_s)
                await case.runtime.close()
                assert (trigger_closes, book_closes) == (
                    [case.runtime.trigger],
                    [case.runtime.book],
                )
                assert not case.resources.pins
                assert case.runtime.book.pending_fires() == ()
                assert len(submitted) == 1
            finally:
                release.set()
                if delivery is not None:
                    await asyncio.wait_for(
                        asyncio.gather(delivery, *observers, return_exceptions=True), wait_s
                    )
                await asyncio.wait_for(case.runtime.close(), wait_s)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("elapsed_ns", "status"),
    [
        (120_000_000_000, ExecutionPlanStatus.SUSPENDED),
        (120_000_000_001, ExecutionPlanStatus.INVALIDATED),
    ],
)
def test_measured_nanoseconds_preserve_the_strict_recovery_boundary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    elapsed_ns: int,
    status: ExecutionPlanStatus,
) -> None:
    async def scenario() -> None:
        with runtime_case(tmp_path / "case", monkeypatch) as case:
            original = await case.runtime.book.admit(case.request, inputs=case.inputs)
            await case.runtime.close()
            resumed = new_runtime(
                case.service, case.store, case.authorities, case.resources, case.clock, case.request
            )
            try:
                (saved,) = await resumed.recover(elapsed_ns=elapsed_ns)
                assert saved.status is status
                assert saved.not_after_utc_ns == original.not_after_utc_ns
                assert saved.evaluator_state.entries == original.evaluator_state.entries
                assert len(case.risk.calls) == 1
                assert not case.resources.pins
            finally:
                await resumed.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("elapsed_ns", [None, True, -1])
def test_unavailable_or_invalid_elapsed_never_loads_the_original_journal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    elapsed_ns: object,
) -> None:
    async def scenario() -> None:
        with runtime_case(tmp_path / "case", monkeypatch) as case:
            calls: list[int] = []
            original_load = PlanRepository.load

            async def load(
                repo: PlanRepository, *, max_records: int
            ) -> tuple[ExecutionPlanRecord, ...]:
                calls.append(max_records)
                return await original_load(repo, max_records=max_records)

            monkeypatch.setattr(PlanRepository, "load", load)
            try:
                expected = PlanRuntimeUnavailableError if elapsed_ns is None else ValueError
                with pytest.raises(expected):
                    await case.runtime.recover(elapsed_ns=elapsed_ns)  # type: ignore[arg-type]
                assert calls == []
                assert case.runtime.book.records() == ()
            finally:
                await case.runtime.close()

    asyncio.run(scenario())


def test_missing_original_preview_refuses_construction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with runtime_case(tmp_path / "case", monkeypatch) as case:
            try:
                monkeypatch.setattr(
                    NativePaperService, "preview_inputs", property(lambda _service: None)
                )
                with pytest.raises(PlanRuntimeUnavailableError, match="PREVIEW_UNAVAILABLE"):
                    new_runtime(
                        case.service,
                        case.store,
                        case.authorities,
                        case.resources,
                        case.clock,
                        case.request,
                    )
            finally:
                await case.runtime.close()

    asyncio.run(scenario())
