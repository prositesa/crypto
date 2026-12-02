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

from trader_domain.candles import CandleKind, Timeframe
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
    Tri,
    TriggerEvent,
    TriggerTape,
    evaluate,
)
from trader_domain.plan_records import RuleRecord, RuleStatus
from trader_domain.plan_vocab import AdmittedPlan, BarFrame
from trader_domain.replay_events import AggTradePrint, BarClosed, ReplayEvent, event_order_key
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.replay_merge import OrderKey, ReplayClock, ReplayLoop
from trader_domain.risk_intent import RiskBook
from trader_domain.rule_specs import Crp3RuleSpec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True)
class NativeReferenceBinding:
    key: InstrumentKey
    reference_symbol: str
    timeframes: tuple[Timeframe, ...] = ()

    def __post_init__(self) -> None:
        frames: tuple[object, ...] = self.timeframes
        accepted = {frame.value for frame in BarFrame if frame not in (BarFrame.NONE, BarFrame.M1)}
        if len(set(self.timeframes)) != len(self.timeframes) or any(
            not isinstance(frame, Timeframe) or frame.value not in accepted for frame in frames
        ):
            raise ValueError("declared aggregate frames are distinct native frames above 1m")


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
class PreparedCrp3Binding:
    """An original prepared RuleRecord and its existing code clause, never a new grammar."""

    key: InstrumentKey
    record: RuleRecord
    rule: Crp3RuleSpec

    def __post_init__(self) -> None:
        if (
            self.record.request.book is not RiskBook.BACKTEST
            or self.record.status is not RuleStatus.CANDIDATE
            or self.rule.plan != self.record.admitted.spec
            or self.rule.version != self.record.request.version
            or self.rule.registration not in self.record.request.registrations
        ):
            raise ValueError("the original candidate, selected version and code clause stay bound")


@dataclass(frozen=True, slots=True)
class Crp3ClauseObservation:
    """Actual closed-bar channel DATA; it is not a predicate/guard/financial admission."""

    job_sha256: str
    record_sha256: str
    replay_boundary: OrderKey
    source_event_ref: str
    source_ref: str
    evaluated_open_ms: int
    available_ns: int
    channel: Tri


@dataclass(frozen=True, slots=True)
class RawPlanReplay:
    projections: tuple[ReplayTriggerProjection, ...]
    decisions: tuple[Decision, ...]
    fires: tuple[GeneratedPlanFire, ...]
    events_consumed: int
    rule_clauses: tuple[Crp3ClauseObservation, ...] = ()
    rule_records: tuple[RuleRecord, ...] = ()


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
        prepared_rules: tuple[PreparedCrp3Binding, ...] = (),
        max_rule_observations: int | None = None,
        max_plans: int | None = None,
        facts: ReplayMarketFacts | None = None,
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
        if max_plans is not None and (type(max_plans) is not int or max_plans < len(plans)):
            raise ValueError("the explicit plan allocation includes every original plan/tombstone")
        self.job, self.clock = job, clock
        self.job_sha256 = job.digest()
        if facts is not None and (
            type(bar_capacity) is not int
            or facts.clock is not clock
            or facts.bar_capacity != bar_capacity
        ):
            raise ValueError("shared market facts retain the original clock and bar allocation")
        self.facts = ReplayMarketFacts(clock, bar_capacity=bar_capacity) if facts is None else facts
        self.plans = tuple(sorted(plans, key=lambda plan: plan.plan_id))
        self.contexts = MappingProxyType(dict(contexts))
        self.bindings = MappingProxyType({item.key: item.reference_symbol for item in bindings})
        self._binding_frames = MappingProxyType({item.key: item.timeframes for item in bindings})
        self._max_plans = len(plans) if max_plans is None else max_plans
        rules_by_id = {item.record.admitted.plan_id: item for item in prepared_rules}
        plans_by_id = {plan.plan_id: plan for plan in plans}
        if len(rules_by_id) != len(prepared_rules) or any(
            plans_by_id.get(plan_id) != item.record.admitted
            or self.bindings.get(item.key) != item.rule.plan.symbol
            or item.rule.timeframe not in self._binding_frames.get(item.key, ())
            or contexts[plan_id].cell.adapt_set_id != item.record.adapt_set_id
            or item.record.prepared_at_ms * NS_PER_MS > clock.now_utc_ns()
            for plan_id, item in rules_by_id.items()
        ):
            raise ValueError("prepared rules bind original plans/context/key at source start")
        if prepared_rules and (
            type(max_rule_observations) is not int or max_rule_observations <= 0
        ):
            raise ValueError("rule observations have their own positive caller-admitted allocation")
        if any(
            (ATR_WINDOW_BARS + 1) * item.rule.timeframe.one_minute_bars > bar_capacity
            for item in prepared_rules
        ):
            raise ValueError("the bar allocation holds the original clause reference window")
        self.prepared_rules = prepared_rules
        self.max_rule_observations = max_rule_observations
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
        self._fire_by_key: dict[tuple[str, int, int], GeneratedPlanFire] = {}
        self._occurrences: dict[str, int] = {}
        self._events_consumed = 0
        self._last_key: OrderKey | None = None
        self._rule_clauses: list[Crp3ClauseObservation] = []
        self._rule_open: dict[str, int] = {}
        self._aggregate_open: dict[tuple[InstrumentKey, Timeframe], int] = {}
        self._last_event: ReplayEvent | None = None

    def snapshot(self) -> RawPlanReplay:
        return RawPlanReplay(
            tuple(self._projections),
            tuple(self._decisions),
            tuple(self._fires),
            self._events_consumed,
            tuple(self._rule_clauses),
            tuple(item.record for item in self.prepared_rules),
        )

    def fire(self, plan_id: str, seq: int, occurrence: int) -> GeneratedPlanFire | None:
        """Join a completed real decision without copying the whole raw history."""
        return self._fire_by_key.get((plan_id, seq, occurrence))

    def refresh_context(self, plan_id: str, context: PlanContext) -> None:
        """Retain supplied current facts without renewing the original registered grant."""
        self.checkpoint()
        original = self.contexts.get(plan_id)
        if original is None:
            raise ValueError("current context belongs to an existing original plan")
        if context.virtual_rule_authority != original.virtual_rule_authority:
            raise ValueError("current context cannot renew its original registered virtual grant")
        bound = next(
            (item for item in self.prepared_rules if item.record.admitted.plan_id == plan_id), None
        )
        if bound is not None and context.cell.adapt_set_id != bound.record.adapt_set_id:
            raise ValueError("prepared context retains its original fixed adaptation binding")
        self.contexts = MappingProxyType({**self.contexts, plan_id: context})
        self.checkpoint()

    def add_prepared_rule(
        self, bound: PreparedCrp3Binding, context: PlanContext
    ) -> tuple[GeneratedPlanFire, ...]:
        """Attach a freshly Core-prepared original rule after real replay warm-up.

        The caller supplies its actual RuleRequest/identity/context. No identity or
        healthy guard is minted here. Existing states/results are retained, including
        terminal plans in the caller's fixed allocation. The real current clock tick
        evaluates the new plan against already-published original tape observations.
        """
        self.checkpoint()
        start = len(self._fires)
        plan = bound.record.admitted
        now_ms = self.clock.now_utc_ns() // NS_PER_MS
        if (
            self._last_event is None
            or self.clock.now_utc_ns() != self._last_event.available_ns
            or len(self.plans) >= self._max_plans
            or plan.plan_id in self.contexts
            or bound.record.prepared_at_ms != now_ms
            or now_ms >= plan.spec.valid_until_ms
            or self.bindings.get(bound.key) != bound.rule.plan.symbol
            or bound.rule.timeframe not in self._binding_frames.get(bound.key, ())
            or context.cell.adapt_set_id != bound.record.adapt_set_id
        ):
            raise ValueError(
                "dynamic rule needs actual fresh preparation/context/history/allocation"
            )
        if (
            type(self.max_rule_observations) is not int
            or self.max_rule_observations <= 0
            or (ATR_WINDOW_BARS + 1) * bound.rule.timeframe.one_minute_bars
            > self.facts.bar_capacity
        ):
            raise ValueError("dynamic rule uses independent admitted clause/bar allocations")
        self.prepared_rules = (*self.prepared_rules, bound)
        self.plans = tuple(sorted((*self.plans, plan), key=lambda item: item.plan_id))
        self.contexts = MappingProxyType({**self.contexts, plan.plan_id: context})
        self._states[plan.plan_id] = INITIAL_STATE
        self.checkpoint()
        self._prepared_bars(self._last_event)
        self._project(
            self._last_event,
            ClockTick(0, now_ms, None),
            None,
            self._last_event.digest(),
            plans=(plan,),
        )
        return tuple(self._fires[start:])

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
                    fire = GeneratedPlanFire(plan, decision, occurrence, projection)
                    self._fires.append(fire)
                    self._fire_by_key[plan.plan_id, decision.seq, occurrence] = fire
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

    def _publish_original(self, event: ReplayEvent, original: OriginalFeatureAtBoundary) -> None:
        self.checkpoint()
        if (
            original.before_event != event_order_key(event)
            or not original.source_ref
            or not original.event.exch_ms * NS_PER_MS <= original.available_ns <= event.available_ns
        ):
            raise ValueError("original feature source/time must be available at its real boundary")
        if (
            original.event.receipt_ms is not None
            and original.event.receipt_ms * NS_PER_MS > original.available_ns
        ):
            raise ValueError("a feature cannot become available before its original receipt")
        self._project(event, original.event, original.event, original.source_ref)

    def _original_features(self, event: ReplayEvent) -> None:
        key = event_order_key(event)
        original = self._next_feature
        while original is not None and original.before_event == key:
            self._publish_original(event, original)
            self._next_feature = original = next(self._features, None)
        if original is not None and original.before_event < key:
            raise ValueError("an original feature publication missed its recorded replay boundary")

    def _prepared_bars(self, event: ReplayEvent) -> None:
        """Use original aggregation/CRP3 kernels; never publish a synthetic TRUE feature.

        The setup composer owns the original crossing request. This observation
        retains the separate channel DATA; the PlanSpec still carries its actual
        trigger/guard composition and the original evaluator judges every FIRE.
        """
        if not isinstance(event, BarClosed) or event.candle.kind is not CandleKind.TRADE:
            return
        for bound in self.prepared_rules:
            if bound.key != event.key:
                continue
            self.checkpoint()
            bars = self.facts.stamped_candles(
                bound.key,
                CandleKind.TRADE,
                bound.rule.timeframe,
                ATR_WINDOW_BARS + 1,
                event.available_ns,
            )
            if not bars:
                continue
            newest = bars[-1]
            candle = newest.candle
            plan_id = bound.record.admitted.plan_id
            if self._rule_open.get(plan_id) == candle.open_time_ms:
                continue
            if (
                self.max_rule_observations is None
                or len(self._rule_clauses) >= self.max_rule_observations
            ):
                raise ValueError("rule clauses reached their independently admitted allocation")
            channel = bound.rule.evaluate_closed_bar(
                tuple(row.candle for row in bars), candle.open_time_ms
            )
            self._rule_clauses.append(
                Crp3ClauseObservation(
                    self.job_sha256,
                    bound.record.digest(),
                    event_order_key(event),
                    event.digest(),
                    event.source_ref,
                    candle.open_time_ms,
                    newest.available_ns,
                    channel,
                )
            )
            self._rule_open[plan_id] = candle.open_time_ms
            self.checkpoint()

    def _aggregate_bars(self, event: ReplayEvent) -> None:
        """Publish actual complete aggregates during warm-up, before a plan exists."""
        if not isinstance(event, BarClosed) or event.candle.kind is not CandleKind.TRADE:
            return
        for frame in self._binding_frames.get(event.key, ()):
            self.checkpoint()
            bars = self.facts.stamped_candles(
                event.key, CandleKind.TRADE, frame, 1, event.available_ns
            )
            if not bars:
                continue
            newest = bars[-1]
            candle = newest.candle
            coordinate = event.key, frame
            if self._aggregate_open.get(coordinate) == candle.open_time_ms:
                continue
            self._aggregate_open[coordinate] = candle.open_time_ms
            self._project(
                event,
                BarUpdate(
                    event.seq,
                    candle.close_time_ms,
                    newest.available_ns // NS_PER_MS,
                    self.bindings[event.key],
                    BarFrame(frame.value),
                    candle.open_time_ms,
                    candle.close_time_ms,
                    candle.quote_volume,
                    candle.taker_buy_quote_volume,
                    candle.closed,
                ),
                None,
                event.source_ref,
            )

    def step(
        self,
        event: ReplayEvent,
        *,
        publications: tuple[OriginalFeatureAtBoundary, ...] = (),
    ) -> tuple[GeneratedPlanFire, ...]:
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
        shared = self.facts.last_order_key
        if shared is not None and shared > key:
            raise ValueError("shared market facts already advanced beyond this source boundary")
        if shared != key:
            self.facts.ingest(event)
        self._last_key = key
        self._last_event = event
        self._events_consumed += 1
        self.checkpoint()
        start = len(self._fires)
        self._expire_current(event)
        self._original_features(event)
        for original in publications:
            self._publish_original(event, original)
        self._prepared_bars(event)
        self._aggregate_bars(event)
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
