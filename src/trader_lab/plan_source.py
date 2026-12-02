"""Raw replay-to-plan candidates through the original facts/tape/evaluate kernels.

No FIRE, risk case or gate answer is an input. Guards require original feature
records; this producer never creates a successful quality/flatness guard. Those records keep
their own times and payload; generated trigger sequence numbers are local replay
ordinals, with original native sequence/key retained alongside them. This is a
PLAN_REPLAY candidate source, not the missing registered catalogue/compiler,
fresh financial-context producer, authority grant or strategy admission.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal

from trader_domain.candles import CandleKind
from trader_domain.clock import NS_PER_MS
from trader_domain.lab_spec import JobSpec
from trader_domain.plan_eval import (
    INITIAL_STATE,
    BarUpdate,
    ClockTick,
    Decision,
    DecisionKind,
    LastTrade,
    PlanContext,
    PlanState,
    PlanStatus,
    TriggerEvent,
    TriggerTape,
    evaluate,
)
from trader_domain.plan_vocab import AdmittedPlan, BarFrame
from trader_domain.replay_events import AggTradePrint, BarClosed, ReplayEvent, event_order_key
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.replay_merge import OrderKey, ReplayClock, ReplayLoop
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True)
class NativeReferenceBinding:
    key: InstrumentKey
    reference_symbol: str


@dataclass(frozen=True, slots=True)
class OriginalFeatureAtBoundary:
    """An actual feature publication bound to its original replay boundary."""

    before_event: OrderKey
    source_ref: str
    available_ns: int
    event: TriggerEvent


@dataclass(frozen=True, slots=True)
class ReplayTriggerProjection:
    job_sha256: str
    replay_boundary: OrderKey
    source_ref: str
    raw_event: ReplayEvent
    original_feature: TriggerEvent | None
    trigger: TriggerEvent
    source_kind: Literal["REPLAY_MARKET", "ORIGINAL_FEATURE", "REPLAY_CLOCK"]


@dataclass(frozen=True, slots=True)
class GeneratedPlanFire:
    plan: AdmittedPlan
    decision: Decision
    occurrence: int
    projection: ReplayTriggerProjection


@dataclass(frozen=True, slots=True)
class RawPlanReplay:
    projections: tuple[ReplayTriggerProjection, ...]
    decisions: tuple[Decision, ...]
    fires: tuple[GeneratedPlanFire, ...]
    events_consumed: int


class RawPlanSource:
    """One finite raw source; the owner supplies actual bindings, contexts and allocations."""

    def __init__(  # noqa: PLR0913 -- Independent original inputs and caller allocations.
        self,
        job: JobSpec,
        clock: ReplayClock,
        *,
        bar_capacity: int,
        plans: tuple[AdmittedPlan, ...],
        contexts: Mapping[str, PlanContext],
        bindings: tuple[NativeReferenceBinding, ...],
        features: tuple[OriginalFeatureAtBoundary, ...],
        max_events: int,
        max_projections: int,
        checkpoint: Callable[[], None],
    ) -> None:
        if (
            job.context.book is not RiskBook.BACKTEST
            or clock.now_utc_ns() != job.experiment.window.start_ns
        ):
            raise ValueError("raw plan source starts at the original BACKTEST job/clock origin")
        if any(type(value) is not int or value <= 0 for value in (max_events, max_projections)):
            raise ValueError(
                "raw events and projected trigger records have independent caller bounds"
            )
        if len({plan.plan_id for plan in plans}) != len(plans) or any(
            plan.plan_id not in contexts for plan in plans
        ):
            raise ValueError("actual admitted plans have distinct ids and original contexts")
        if len({binding.key for binding in bindings}) != len(bindings) or len(
            {binding.reference_symbol for binding in bindings}
        ) != len(bindings):
            raise ValueError("one original native key per bound reference symbol in this source")
        self.job, self.clock = job, clock
        self.job_sha256 = job.digest()
        self.facts = ReplayMarketFacts(clock, bar_capacity=bar_capacity)
        self.plans = tuple(sorted(plans, key=lambda plan: plan.plan_id))
        self.contexts = MappingProxyType(dict(contexts))
        self.bindings = MappingProxyType({item.key: item.reference_symbol for item in bindings})
        self.max_events, self.max_projections, self.checkpoint = (
            max_events,
            max_projections,
            checkpoint,
        )
        self._features = iter(features)
        self._next_feature = next(self._features, None)
        self._states: dict[str, PlanState] = dict.fromkeys(
            (plan.plan_id for plan in plans), INITIAL_STATE
        )
        self._tape = TriggerTape()
        self._projections: list[ReplayTriggerProjection] = []
        self._decisions: list[Decision] = []
        self._fires: list[GeneratedPlanFire] = []
        self._occurrences: dict[str, int] = {}
        self._events_consumed = 0
        self._last_key: OrderKey | None = None

    def snapshot(self) -> RawPlanReplay:
        return RawPlanReplay(
            tuple(self._projections),
            tuple(self._decisions),
            tuple(self._fires),
            self._events_consumed,
        )

    def _project(
        self,
        raw: ReplayEvent,
        trigger: TriggerEvent,
        original: TriggerEvent | None,
        source_ref: str,
        *,
        plans: tuple[AdmittedPlan, ...] | None = None,
    ) -> None:
        self.checkpoint()
        if len(self._projections) >= self.max_projections:
            raise ValueError("projected trigger records reached their caller-admitted allocation")
        trigger = replace(trigger, seq=len(self._projections))
        projection = ReplayTriggerProjection(
            self.job_sha256,
            event_order_key(raw),
            source_ref,
            raw,
            original,
            trigger,
            "ORIGINAL_FEATURE"
            if original is not None
            else "REPLAY_CLOCK"
            if isinstance(trigger, ClockTick)
            else "REPLAY_MARKET",
        )
        self._tape.ingest(trigger)
        self._projections.append(projection)
        self.checkpoint()
        for plan in self.plans if plans is None else plans:
            self.checkpoint()
            result = evaluate(
                plan, self._states[plan.plan_id], self._tape, trigger, self.contexts[plan.plan_id]
            )
            self._states[plan.plan_id] = result.state
            self._decisions.extend(result.decisions)
            for decision in result.decisions:
                if decision.kind is DecisionKind.FIRE:
                    occurrence = self._occurrences.get(plan.plan_id, 0) + 1
                    self._occurrences[plan.plan_id] = occurrence
                    self._fires.append(GeneratedPlanFire(plan, decision, occurrence, projection))
            self.checkpoint()

    def _expire_current(self, event: ReplayEvent) -> None:
        """Publish the actual current clock before reading an older feature payload."""
        now_ms = self.clock.now_utc_ns() // NS_PER_MS
        expiring = tuple(
            plan
            for plan in self.plans
            if self._states[plan.plan_id].status is PlanStatus.WAITING
            and now_ms >= plan.spec.valid_until_ms
        )
        if expiring:
            self._project(
                event,
                ClockTick(0, now_ms, None),
                None,
                event.digest(),
                plans=expiring,
            )

    def _original_features(self, event: ReplayEvent) -> None:
        key = event_order_key(event)
        original = self._next_feature
        while original is not None and original.before_event == key:
            self.checkpoint()
            if (
                not original.source_ref
                or not original.event.exch_ms * NS_PER_MS
                <= original.available_ns
                <= event.available_ns
            ):
                raise ValueError(
                    "original feature source/time must be available at its real boundary"
                )
            if (
                original.event.receipt_ms is not None
                and original.event.receipt_ms * NS_PER_MS > original.available_ns
            ):
                raise ValueError("a feature cannot become available before its original receipt")
            self._project(event, original.event, original.event, original.source_ref)
            self._next_feature = original = next(self._features, None)
        if original is not None and original.before_event < key:
            raise ValueError("an original feature publication missed its recorded replay boundary")

    def step(self, event: ReplayEvent) -> tuple[GeneratedPlanFire, ...]:
        self.checkpoint()
        if self._events_consumed >= self.max_events:
            raise ValueError("raw source reached its independently admitted event allocation")
        if (
            self.clock.now_utc_ns() != event.available_ns
            or not self.job.experiment.window.start_ns
            <= event.available_ns
            < self.job.experiment.window.end_ns
        ):
            raise ValueError("raw event uses the actual current replay clock and registered window")
        key = event_order_key(event)
        if self._last_key is not None and key <= self._last_key:
            raise ValueError("raw plan source preserves the original total replay order")
        self.facts.ingest(event)
        self._last_key = key
        self._events_consumed += 1
        self.checkpoint()
        start = len(self._fires)
        self._expire_current(event)
        self._original_features(event)
        symbol = self.bindings.get(event.key)
        if symbol is not None and isinstance(event, AggTradePrint):
            self._project(
                event,
                LastTrade(
                    event.seq,
                    event.exchange_ns // NS_PER_MS,
                    event.available_ns // NS_PER_MS,
                    symbol,
                    event.price,
                ),
                None,
                event.source_ref,
            )
        elif (
            symbol is not None
            and isinstance(event, BarClosed)
            and event.candle.kind is CandleKind.TRADE
        ):
            candle = event.candle
            self._project(
                event,
                BarUpdate(
                    event.seq,
                    event.exchange_ns // NS_PER_MS,
                    event.available_ns // NS_PER_MS,
                    symbol,
                    BarFrame(candle.timeframe.value),
                    candle.open_time_ms,
                    candle.close_time_ms,
                    candle.quote_volume,
                    candle.taker_buy_quote_volume,
                    candle.closed,
                ),
                None,
                event.source_ref,
            )
        self.checkpoint()
        return tuple(self._fires[start:])

    def finish(self) -> RawPlanReplay:
        self.checkpoint()
        if self._next_feature is not None:
            raise ValueError("an original feature publication has no actual replay boundary")
        return self.snapshot()


def replay_raw_plan_sources(
    source: RawPlanSource, streams: Sequence[Iterable[ReplayEvent]]
) -> RawPlanReplay:
    """Generate actual candidates; partial source.snapshot remains available on any error."""
    for event in ReplayLoop(streams, source.clock):
        source.step(event)
    return source.finish()
