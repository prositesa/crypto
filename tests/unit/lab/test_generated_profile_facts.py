"""Shared actual market ingestion with independent plan tapes and native financial positions.

All recordings are synthetic fixtures. Shared data never supplies a joint position,
invented flatness, successful guard, future fill or source-authenticity assertion.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal

import pytest

from tests.unit.lab import make_candle
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_generated_intent import generated_case
from tests.unit.lab.test_recorded_job import decode, packet
from tests.unit.lab.test_reference_finance import finance_case, next_case, runner
from tests.unit.learn.test_adapt import changed
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.lab_spec import TimeWindow
from trader_domain.latency_model import Profile
from trader_domain.plan_eval import DecisionKind, GuardName, GuardUpdate, SkipCode
from trader_domain.replay_events import (
    AggTradePrint,
    BarClosed,
    CandleData,
    ReplayEvent,
    event_order_key,
)
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.venue_core import CoreSnapshot, MarketFrame, VenueCore
from trader_lab.plan_source import NativeReferenceBinding, OriginalFeatureAtBoundary, RawPlanSource
from trader_lab.runner import AddressedCase, RunnerDeadlineError


@dataclass(frozen=True, slots=True)
class SharedSources:
    base: RawPlanSource
    stress: RawPlanSource
    facts: ReplayMarketFacts
    bar: BarClosed
    prints: tuple[ReplayEvent, ...]


def shared_sources(*, checkpoint: Callable[[], None] = lambda: None) -> SharedSources:
    recording, _ = packet()
    original = decode(recording)
    first = original.streams[0][0]
    minute = Timeframe.M1.milliseconds
    opening = (first.exchange_ns // NS_PER_MS // minute - 1) * minute
    candle = replace(
        make_candle(),
        symbol=first.key.symbol,
        open_time_ms=opening,
        close_time_ms=opening + minute - 1,
    )
    bar = BarClosed(
        exchange_ns=candle.close_time_ms * NS_PER_MS,
        available_ns=(candle.close_time_ms + 1) * NS_PER_MS,
        key=first.key,
        family=first.family,
        epoch_id=first.epoch_id,
        source_ref="synthetic-original-shared-minute",
        seq=0,
        candle=CandleData.from_candle(candle),
    )
    start = min(recording.job.experiment.window.start_ns, bar.available_ns) - NS_PER_MS
    job = changed(
        recording.job,
        experiment=changed(
            recording.job.experiment,
            window=TimeWindow(start_ns=start, end_ns=recording.job.experiment.window.end_ns),
        ),
    )
    clock = ReplayClock(start)
    facts = ReplayMarketFacts(clock, bar_capacity=60)
    features = tuple(
        OriginalFeatureAtBoundary(
            event_order_key(first),
            f"synthetic-original-shared-feature-{event.seq}",
            event.receipt_ms * NS_PER_MS,
            event,
        )
        for event in original.triggers
        if isinstance(event, GuardUpdate)
        and event.guard is not GuardName.FLAT
        and event.receipt_ms is not None
    )

    def source() -> RawPlanSource:
        return RawPlanSource(
            job,
            clock,
            bar_capacity=60,
            plans=original.plans,
            contexts=original.contexts,
            bindings=(NativeReferenceBinding(first.key, original.plans[0].spec.symbol),),
            features=features,
            max_events=1 + len(original.streams[0]),
            max_projections=16,
            checkpoint=checkpoint,
            facts=facts,
        )

    return SharedSources(source(), source(), facts, bar, original.streams[0])


def publication(
    source: RawPlanSource, event: ReplayEvent, *, flat: bool, reference: str
) -> OriginalFeatureAtBoundary:
    """An explicitly supplied synthetic profile fact, not a generated admission answer."""
    return OriginalFeatureAtBoundary(
        event_order_key(event),
        reference,
        event.available_ns,
        GuardUpdate(
            100,
            event.exchange_ns // NS_PER_MS,
            event.available_ns // NS_PER_MS,
            source.plans[0].spec.symbol,
            GuardName.FLAT,
            holds=flat,
        ),
    )


def test_two_independent_sources_share_one_actual_bar_ingest_and_keep_their_own_g3() -> None:
    case = shared_sources()
    assert case.base.facts is case.stress.facts is case.facts
    assert case.facts.clock is case.base.clock is case.stress.clock
    base: tuple[OriginalFeatureAtBoundary, ...]
    stress: tuple[OriginalFeatureAtBoundary, ...]
    for event in ReplayLoop(((case.bar, *case.prints),), case.facts.clock):
        # The driver owns this one ingestion; each source sees the same immutable market prefix.
        case.facts.ingest(event)
        if event is case.prints[0]:
            base = (publication(case.base, event, flat=False, reference="synthetic-BASE-flat"),)
            stress = (
                publication(case.stress, event, flat=True, reference="synthetic-STRESS-flat"),
            )
        else:
            base = stress = ()
        case.base.step(event, publications=base)
        case.stress.step(event, publications=stress)
    assert case.facts.held(case.bar.key, CandleKind.TRADE) == 1
    assert case.facts.last_order_key == event_order_key(case.prints[-1])
    assert case.base.snapshot().events_consumed == case.stress.snapshot().events_consumed == 3
    assert not case.base.snapshot().fires
    assert len(case.stress.snapshot().fires) == 1
    skips = tuple(row for row in case.base.snapshot().decisions if row.kind is DecisionKind.SKIP)
    assert tuple(row.code for row in skips) == (SkipCode.G3_NOT_FLAT.value,)
    assert case.facts.closed_candles(
        case.bar.key, CandleKind.TRADE, Timeframe.M1, 1, case.facts.clock.now_utc_ns()
    ) == (case.bar.candle.as_candle(),)


def test_context_refresh_changes_only_its_source_and_keeps_original_current_cost_refusal() -> None:
    case = shared_sources()
    plan_id = case.base.plans[0].plan_id
    current = case.base.contexts[plan_id]
    case.base.refresh_context(plan_id, replace(current, cost=None))
    assert case.stress.contexts[plan_id] == current
    base: tuple[OriginalFeatureAtBoundary, ...]
    stress: tuple[OriginalFeatureAtBoundary, ...]
    for event in ReplayLoop(((case.bar, *case.prints),), case.facts.clock):
        if event is case.prints[0]:
            base = (publication(case.base, event, flat=True, reference="synthetic-BASE-flat"),)
            stress = (
                publication(case.stress, event, flat=True, reference="synthetic-STRESS-flat"),
            )
        else:
            base = stress = ()
        # First reader may own the ingestion too; equality is the only shared-reader skip.
        case.base.step(event, publications=base)
        case.stress.step(event, publications=stress)
    assert not case.base.snapshot().fires
    assert len(case.stress.snapshot().fires) == 1
    skips = tuple(row for row in case.base.snapshot().decisions if row.kind is DecisionKind.SKIP)
    assert tuple(row.code for row in skips) == (SkipCode.G8_COST.value,)


def test_shared_reader_refuses_an_already_advanced_same_publication_prefix() -> None:
    case = shared_sources()
    later = AggTradePrint(
        exchange_ns=case.bar.exchange_ns,
        available_ns=case.bar.available_ns,
        key=case.bar.key,
        family=case.bar.family,
        epoch_id=case.bar.epoch_id,
        source_ref="synthetic-original-same-publication-trade",
        seq=1,
        trade_id="synthetic-original-same-publication-trade",
        price=Decimal(100),
        quantity=Decimal(1),
        buyer_maker=False,
    )
    for event in ReplayLoop(((case.bar, later),), case.facts.clock):
        case.facts.ingest(event)
    with pytest.raises(ValueError, match="already advanced beyond this source boundary"):
        case.base.step(case.bar)
    assert case.base.snapshot().events_consumed == 0


@pytest.mark.parametrize("fault", ["clock", "allocation"])
def test_shared_market_view_retains_actual_clock_domain_and_bar_allocation(fault: str) -> None:
    case = shared_sources()
    clock = case.facts.clock
    if fault == "clock":
        clock = ReplayClock(case.base.job.experiment.window.start_ns)
    with pytest.raises(ValueError, match="original clock and bar allocation"):
        RawPlanSource(
            case.base.job,
            clock,
            bar_capacity=61 if fault == "allocation" else 60,
            plans=(),
            contexts={},
            bindings=(),
            features=(),
            max_events=1,
            max_projections=1,
            checkpoint=lambda: None,
            facts=case.facts,
        )


def test_deadline_after_first_actual_publication_retains_only_its_completed_prefix() -> None:
    case = shared_sources()
    source = case.base
    processing = ManualClock(0)

    def checkpoint() -> None:
        if any(
            row.source_ref == "synthetic-first-publication" for row in source.snapshot().projections
        ):
            processing.advance_ns(PROCESSING_DEADLINE)
        if processing.monotonic_ns() >= PROCESSING_DEADLINE:
            raise RunnerDeadlineError(())

    source.checkpoint = checkpoint
    case.facts.clock.advance_to(case.bar.available_ns)
    first = publication(source, case.bar, flat=True, reference="synthetic-first-publication")
    second = publication(source, case.bar, flat=False, reference="synthetic-second-publication")
    with pytest.raises(RunnerDeadlineError):
        source.step(case.bar, publications=(first, second))
    result = source.snapshot()
    assert result.events_consumed == 1
    assert tuple(row.source_ref for row in result.projections) == (first.source_ref,)
    assert result.projections[0].original_feature == first.event
    assert case.facts.held(case.bar.key, CandleKind.TRADE) == 1
    assert case.facts.last_order_key == event_order_key(case.bar)


def test_original_t2_engines_produce_independent_small_position_facts_without_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands, original = finance_case(stress_latency_ns=2 * NS_PER_S)
    following, _ = next_case(event, operands)
    bounded = runner(job, operands, original)
    assert bounded.finance is not None
    before_base = bounded.finance.position(Profile.BASE)
    before_stress = bounded.finance.position(Profile.STRESS)
    assert before_base.quantity == before_stress.quantity == 0
    result = bounded.replay(
        ((event, following),), (AddressedCase(event_order_key(event), operands),)
    )
    snapshots = {row.profile: row.engine for row in result.financial}

    def forbid_export(self: VenueCore) -> CoreSnapshot:
        raise AssertionError(f"small position read exported growing {self.profile.key} history")

    monkeypatch.setattr(VenueCore, "export_state", forbid_export)
    base = bounded.finance.position(Profile.BASE)
    stress = bounded.finance.position(Profile.STRESS)
    for actual in result.financial:
        assert bounded.finance.state(actual.profile) == actual.state
    assert base.quantity == snapshots[Profile.BASE].quantity > 0
    assert stress.quantity == snapshots[Profile.STRESS].quantity == 0
    assert base.at_ns == stress.at_ns == following.available_ns
    assert base.key == stress.key == event.key
    assert base.working_entry_count == 0
    assert stress.working_entry_count == 1
    assert base.queued_match_count == stress.queued_match_count == 0
    assert before_base.quantity == before_stress.quantity == 0


def test_deadline_after_first_original_financial_observation_preserves_its_actual_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands, original = finance_case()
    bounded = runner(job, operands, original)
    assert isinstance(bounded.processing_clock, ManualClock)
    processing = bounded.processing_clock
    observed: list[str] = []
    observe = VenueCore.observe

    def after_observe(
        self: VenueCore, frame: MarketFrame, *, book_sequence: int | None = None
    ) -> None:
        observe(self, frame, book_sequence=book_sequence)
        assert self.profile.maker_queue is not None
        observed.append(self.profile.maker_queue.profile)
        processing.advance_ns(PROCESSING_DEADLINE)

    monkeypatch.setattr(VenueCore, "observe", after_observe)
    with pytest.raises(RunnerDeadlineError) as caught:
        bounded.replay(((event,),), ())
    assert observed == ["BASE"]
    base, stress = caught.value.finance
    assert base.engine.frame == original.books[0].frame
    assert stress.engine.frame is None
    assert len(base.boundaries) == 1
    assert not stress.boundaries
    assert bounded.finance is not None
    assert bounded.finance.position(Profile.BASE).quantity == base.engine.quantity
    assert bounded.finance.position(Profile.STRESS).quantity == stress.engine.quantity


@pytest.mark.parametrize("fault", ["grant", "adaptation"])
def test_prepared_context_refresh_cannot_renew_original_grant_or_fixed_manifest(fault: str) -> None:
    case = generated_case()
    source, plan_id = case.source, case.fire.plan.plan_id
    context = source.contexts[plan_id]
    if fault == "grant":
        virtual = context.virtual_rule_authority
        assert virtual is not None
        authority = virtual.authority.model_copy(
            update={
                "registered": replace(
                    virtual.authority.registered,
                    valid_until_utc_ns=virtual.authority.registered.valid_until_utc_ns + 1,
                ),
            }
        )
        changed_context = replace(
            context, virtual_rule_authority=replace(virtual, authority=authority)
        )
        expected = "original registered virtual grant"
    else:
        changed_context = replace(
            context, cell=replace(context.cell, adapt_set_id="ads_" + "1" * 26)
        )
        expected = "original fixed adaptation binding"
    with pytest.raises(ValueError, match=expected):
        source.refresh_context(plan_id, changed_context)
    assert source.contexts[plan_id] == context


def test_context_stored_before_expiry_remains_visible_with_completed_generated_fire() -> None:
    case = generated_case()
    source, plan_id = case.source, case.fire.plan.plan_id
    current = replace(source.contexts[plan_id], cost=None)
    processing = ManualClock(0)

    def checkpoint() -> None:
        if source.contexts[plan_id] == current:
            processing.advance_ns(PROCESSING_DEADLINE)
        if processing.monotonic_ns() >= PROCESSING_DEADLINE:
            raise RunnerDeadlineError(())

    source.checkpoint = checkpoint
    with pytest.raises(RunnerDeadlineError):
        source.refresh_context(plan_id, current)
    assert source.contexts[plan_id] == current
    assert source.snapshot().fires == (case.fire,)
