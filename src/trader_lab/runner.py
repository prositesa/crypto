"""BT12 replay shell around the production L0 kernels, with explicit missing bindings.

This shell never builds a strategy grammar, sizes an order, mutates a wallet or
grants authority. Core supplies its actual typed risk operands. The original P4
decision, P5 dispatch planner and FM2 matcher compute the results. Future venue
execution data is passed only to FM2, after the risk decision has completed.

Recorded-plan replay returns the production evaluator's actual decisions. Fresh
generation uses the original P10 producer before these same kernels consume its
intent. Input snapshots and partial executions do not prove a complete Mode B book.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StrictInt

from trader_domain.candles import CandleKind, Timeframe, parse_timeframe
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractFamily, UnderlyingKind
from trader_domain.exchange_models import Side
from trader_domain.exec_plan import DispatchPlan, PlanFacts, Refusal, plan_dispatch
from trader_domain.fill_model import (
    ExecutionCosts,
    FillPolicy,
    FillResult,
    Listing,
    MarketableOrder,
    marketable_entry_t0,
    marketable_entry_t1,
)
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_stats import MAX_SERIES
from trader_domain.lab_vocab import DataTier, LabLabel, LabModel, Ref
from trader_domain.lab_worker import BacktestMode, RunnerBinding
from trader_domain.latency_model import Profile
from trader_domain.plan_eval import (
    INITIAL_STATE,
    Decision,
    PlanContext,
    PlanState,
    TriggerEvent,
    TriggerTape,
    evaluate,
)
from trader_domain.plan_vocab import AdmittedPlan
from trader_domain.replay_events import (
    AggTradePrint,
    CandleData,
    ReplayEvent,
    event_order_key,
)
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.replay_merge import OrderKey, ReplayClock, ReplayLoop
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_evaluate import (
    AggregateContext,
    DerivedInputs,
    EvaluationPolicy,
    decide,
    derive_inputs,
)
from trader_domain.risk_inputs import LiquiditySource, RiskInputs
from trader_domain.risk_intent import AuthorityKind, RiskBook, SizingBasis, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import RiskObservation, RiskState
from trader_domain.risk_stats import BarClock, CoinSeries, StatsError
from trader_domain.venue_models import Tif
from trader_domain.venues import InstrumentKey, venue_of
from trader_lab.finance import (
    ReferenceFinance,
    ReferenceFinanceInput,
    ReferenceFinanceSnapshot,
    ReferenceMatchIdentity,
    ReferenceMatchPlan,
)

__all__ = ("BacktestMode", "RunnerBinding")


@dataclass(frozen=True, slots=True)
class FillWindow:
    """Execution-only future rows; risk and trigger kernels never receive this object."""

    trades: tuple[CandleData, ...]
    prints: tuple[AggTradePrint, ...]
    listing: Listing
    costs: ExecutionCosts
    policy: FillPolicy
    impact_bps: Decimal | None
    match_identity: Annotated[
        ReferenceMatchIdentity | None, Field(exclude_if=lambda value: value is None)
    ] = None

    def original_match_identity(self) -> ReferenceMatchIdentity:
        if self.match_identity is None:
            raise ValueError("original paired/per-profile match identities required")
        return self.match_identity


class ReplayStatisticsReference(LabModel):
    """Fixed original reference metadata, not a feature or strategy grammar."""

    coin: Ref
    key: InstrumentKey
    family: ContractFamily
    underlying: UnderlyingKind


class ReplayStatisticsRequest(LabModel):
    """Explicit original statistics association and bounded history requests.

    Counts never change the production RiskMethod or bypass its minimums. A
    too-wide request is refused by ReplayMarketFacts; unknown source completeness
    remains None. Long history beyond that reader's ring needs its real archive
    binding rather than invented daily bars or a lowered statistical minimum.
    """

    references: Annotated[tuple[ReplayStatisticsReference, ...], Field(min_length=1)]
    instrument_references: tuple[tuple[InstrumentKey, InstrumentKey], ...]
    hourly_count: Annotated[StrictInt, Field(ge=1, le=MAX_SERIES)]
    daily_count: Annotated[StrictInt, Field(ge=1, le=MAX_SERIES)]
    decision_count: Annotated[StrictInt, Field(ge=1, le=MAX_SERIES)]
    uncertainty_ms: Annotated[StrictInt, Field(ge=0)]


@dataclass(frozen=True, slots=True)
class ReplayStatisticsTrace:
    """Actual production derivation outcome at this replay instant, never an approval."""

    at_ns: int
    request_sha256: str
    derived_hash: str | None
    error_code: RiskCode | None


def _statistics_mappings(
    inputs: RiskInputs, request: ReplayStatisticsRequest, intent_key: InstrumentKey
) -> tuple[dict[InstrumentKey, ReplayStatisticsReference], dict[InstrumentKey, InstrumentKey]]:
    references = {row.key: row for row in request.references}
    if len(references) != len(request.references) or len(
        {row.coin for row in request.references}
    ) != len(request.references):
        raise ValueError("one actual statistics reference per original coin and key")
    mapped = dict(request.instrument_references)
    if len(mapped) != len(request.instrument_references):
        raise ValueError("one explicit statistics reference per actual decision instrument")
    if intent_key not in references.keys() | mapped.keys():
        raise ValueError("statistics include the original intent's actual instrument association")
    for reference in request.references:
        spec = inputs.instrument(reference.key)
        mapping = inputs.coin_mapping(reference.key)
        if (
            spec is not None
            and (
                spec.family is not reference.family
                or spec.underlying_type is not reference.underlying
            )
        ) or (mapping is not None and mapping.coin != reference.coin):
            raise ValueError(
                "statistics reference metadata matches the actual original risk inputs"
            )
    for target, reference_key in mapped.items():
        mapping = inputs.coin_mapping(target)
        target_reference = references.get(reference_key)
        if (
            mapping is None
            or target_reference is None
            or mapping.coin != target_reference.coin
            or mapping.reference_symbol != target_reference.key.symbol
        ):
            raise ValueError("statistics retain the original actual instrument-to-coin mapping")
    return references, mapped


@dataclass(frozen=True, slots=True, kw_only=True)
class KernelOperands:
    """The original production operand types, not an approval callback or a boolean."""

    intent: TradeIntent
    inputs: RiskInputs
    limits: RiskLimitSet | None
    state: RiskState | None
    derived: DerivedInputs | None
    policy: EvaluationPolicy | None
    aggregate: AggregateContext | None
    execution: PlanFacts
    fill: FillWindow | None
    deadline_mono_ns: int
    statistics: ReplayStatisticsRequest | None = None
    observation: RiskObservation | None = None


@dataclass(frozen=True, slots=True)
class AddressedCase:
    event_key: OrderKey
    operands: KernelOperands


@dataclass(frozen=True, slots=True)
class KernelResult:
    event_key: OrderKey
    answer: GateAnswer
    dispatch: DispatchPlan | Refusal | None
    entry_match: FillResult | None
    execution_gap: str | None
    labels: tuple[LabLabel, ...]
    statistics: ReplayStatisticsTrace | None = None
    profile: Profile | None = None
    financial: ReferenceFinanceSnapshot | None = None


@dataclass(frozen=True, slots=True)
class RecordedPlanReplay:
    decisions: tuple[Decision, ...]
    label: Literal["PLAN_REPLAY"] = "PLAN_REPLAY"


class RunnerDeadlineError(TimeoutError):
    """The immutable processing deadline expired; already-computed facts stay visible."""

    def __init__(
        self,
        completed: tuple[KernelResult, ...],
        recorded: RecordedPlanReplay | None = None,
        *,
        finance: tuple[ReferenceFinanceSnapshot, ...] = (),
        generated: object | None = None,
    ) -> None:
        super().__init__("backtest processing deadline reached")
        self.completed = completed
        self.recorded = recorded
        self.finance = finance
        self.generated = generated


class RunnerCancelledError(RuntimeError):
    """A real cancellation request, distinct from a processing-clock timeout."""

    def __init__(
        self,
        completed: tuple[KernelResult, ...],
        recorded: RecordedPlanReplay | None = None,
        *,
        finance: tuple[ReferenceFinanceSnapshot, ...] = (),
        generated: object | None = None,
    ) -> None:
        super().__init__("backtest cancellation requested")
        self.completed = completed
        self.recorded = recorded
        self.finance = finance
        self.generated = generated


class RunnerExecutionError(ValueError):
    """An execution/input failure with retained outputs and its visible original cause.

    ValueError compatibility preserves the shell's existing input-refusal API.
    Consumers report cause's actual type/message rather than hiding it.
    """

    def __init__(
        self,
        completed: tuple[KernelResult, ...],
        recorded: RecordedPlanReplay | None,
        cause: Exception,
        *,
        finance: tuple[ReferenceFinanceSnapshot, ...] = (),
        generated: object | None = None,
    ) -> None:
        super().__init__(str(cause))
        self.completed = completed
        self.recorded = recorded
        self.cause = cause
        self.finance = finance
        self.generated = generated


@dataclass(frozen=True, slots=True)
class ReplayResult:
    cases: tuple[KernelResult, ...]
    events_consumed: int
    remaining_bindings: tuple[RunnerBinding, ...]
    financial: tuple[ReferenceFinanceSnapshot, ...] = ()


def completed_with_prefix(
    completed: tuple[KernelResult, ...], partial: tuple[KernelResult, ...]
) -> tuple[KernelResult, ...]:
    """Retain the original completed prefix exactly once across nested checkpoints."""
    if partial[: len(completed)] == completed:
        return partial
    return (*completed, *partial)


class BacktestRunner:
    """A single-use job replay with a separate real processing-clock deadline.

    R requires isolated per-instrument inputs and the caller's explicit configured
    reference risk fraction. B requires the real aggregate context. Both use P4's
    sizing, limits, kill, liquidity, Kelly and no-martingale decisions unchanged.
    """

    def __init__(  # noqa: PLR0913 -- Actual registered clocks, budgets and run operands are separate.
        self,
        job: JobSpec,
        mode: BacktestMode,
        processing_clock: Clock,
        *,
        bar_capacity: int,
        reference_risk_fraction: Decimal | None,
        deadline_mono_ns: int,
        cancelled: Callable[[], bool] | None = None,
        deadline_utc_ns: int | None = None,
        finance: ReferenceFinanceInput | None = None,
        financial_boundary_limit: int | None = None,
    ) -> None:
        if type(job) is not JobSpec or job.context.book is not RiskBook.BACKTEST:
            raise ValueError("the lab runner takes an exact BACKTEST job")
        JobSpec.model_validate(job)
        if type(mode) is not BacktestMode:
            raise TypeError("backtest mode is R or B")
        if mode is BacktestMode.REFERENCE and (
            type(reference_risk_fraction) is not Decimal
            or not reference_risk_fraction.is_finite()
            or not 0 < reference_risk_fraction <= 1
        ):
            raise ValueError("R uses an explicit configured reference risk fraction")
        self.job = job
        self.mode = mode
        self.clock = ReplayClock(job.experiment.window.start_ns)
        self.facts = ReplayMarketFacts(self.clock, bar_capacity=bar_capacity)
        self.processing_clock = processing_clock
        self._reference_risk_fraction = reference_risk_fraction
        if type(deadline_mono_ns) is not int or deadline_mono_ns < 0:
            raise ValueError("job deadline is an explicit immutable monotonic integer")
        self._deadline_mono_ns = deadline_mono_ns
        if deadline_utc_ns is not None and (
            type(deadline_utc_ns) is not int or deadline_utc_ns < 0
        ):
            raise ValueError("original batch UTC deadline is an explicit nonnegative integer")
        self._deadline_utc_ns = deadline_utc_ns
        self._cancelled = cancelled
        if finance is not None and mode is not BacktestMode.REFERENCE:
            raise ValueError("actual portfolio/book ranking remains unbound outside R")
        if finance is not None and job.context.data_tier.value != (
            DataTier.T2.value
            if finance.base.external_match is None
            else finance.base.external_match.tier
        ):
            raise ValueError("the financial route retains its actual registered data tier")
        self.finance = (
            None
            if finance is None
            else ReferenceFinance(
                finance,
                job.experiment.window.start_ns,
                source_sha256=job.digest(),
                boundary_limit=financial_boundary_limit,
            )
        )
        self._used = False

    @property
    def reference_risk_fraction(self) -> Decimal | None:
        return self._reference_risk_fraction

    @property
    def deadline_mono_ns(self) -> int:
        """The admitted absolute deadline is read-only throughout the replay."""
        return self._deadline_mono_ns

    @property
    def deadline_utc_ns(self) -> int | None:
        """The original batch lifetime is never reset when a worker restarts."""
        return self._deadline_utc_ns

    def _deadline(
        self,
        deadline: int,
        completed: tuple[KernelResult, ...],
        recorded: RecordedPlanReplay | None = None,
    ) -> None:
        if type(deadline) is not int or deadline < 0:
            raise ValueError("processing deadline is an immutable monotonic integer")
        if self._cancelled is not None and self._cancelled():
            raise RunnerCancelledError(
                completed,
                recorded,
                finance=() if self.finance is None else self.finance.snapshots(),
            )
        if self.processing_clock.monotonic_ns() >= deadline:
            raise RunnerDeadlineError(
                completed,
                recorded,
                finance=() if self.finance is None else self.finance.snapshots(),
            )
        if self.deadline_utc_ns is not None and (
            self.processing_clock.now_utc_ns() >= self.deadline_utc_ns
        ):
            raise RunnerDeadlineError(
                completed,
                recorded,
                finance=() if self.finance is None else self.finance.snapshots(),
            )

    def checkpoint(
        self,
        completed: tuple[KernelResult, ...] = (),
        recorded: RecordedPlanReplay | None = None,
    ) -> None:
        """Check the same immutable deadline/cancellation at an input binding boundary."""
        self._deadline(self.deadline_mono_ns, completed, recorded)

    def _book_inputs(self, event: ReplayEvent, case: KernelOperands) -> None:
        now = self.clock.now_utc_ns()
        intent, inputs = case.intent, case.inputs
        if intent.book is not RiskBook.BACKTEST or inputs.book is not RiskBook.BACKTEST:
            raise ValueError("lab assumptions and proxies are BACKTEST only")
        if inputs.now_utc_ns != now or intent.created_utc_ns > now:
            raise ValueError("risk operands use the original current replay instant")
        if (intent.venue, intent.symbol) != (event.key.segment, event.key.symbol):
            raise ValueError("the intent belongs to its original addressed instrument event")
        if any(account.durable or account.as_of_utc_ns > now for account in inputs.accounts):
            raise ValueError("BACKTEST accounts are EPHEMERAL and never future snapshots")
        if any(row.closed_utc_ns > now for row in inputs.outcomes):
            raise ValueError("a risk decision cannot size on future outcomes")
        state = case.state
        if state is not None and (
            state.book is not RiskBook.BACKTEST
            or state.durable
            or state.last_observed_ns > now
            or any(point.at_ns > now for point in state.equity_points)
        ):
            raise ValueError("BACKTEST risk state is EPHEMERAL and as-of the replay")
        if case.aggregate is not None and any(
            state.book is not RiskBook.BACKTEST or state.durable or state.last_observed_ns > now
            for state in case.aggregate.states
        ):
            raise ValueError("aggregate state belongs to this EPHEMERAL BACKTEST book")

    def _mode_inputs(self, case: KernelOperands) -> None:
        intent, inputs = case.intent, case.inputs
        key = InstrumentKey(intent.venue, intent.symbol)
        if self.mode is BacktestMode.REFERENCE:
            if case.aggregate is not None or any(
                account.venue_id is not venue_of(intent.venue) for account in inputs.accounts
            ):
                raise ValueError("R has one isolated instrument book")
            if any(
                row.key != key
                for account in inputs.accounts
                for row in (*account.positions, *account.working_entries)
            ) or any(row.key != key for row in inputs.reservations):
                raise ValueError("R has one isolated instrument book")
            sizing = intent.sizing
            if sizing is not None and (
                sizing.basis is not SizingBasis.RISK_FRACTION
                or Decimal(sizing.value) != self.reference_risk_fraction
            ):
                raise ValueError("R requests its configured reference risk fraction")
        elif case.aggregate is None:
            raise ValueError("B requires the original aggregate risk context")

    def _operands(self, event: ReplayEvent, case: KernelOperands) -> tuple[LabLabel, ...]:
        self._book_inputs(event, case)
        self._mode_inputs(case)
        now = self.clock.now_utc_ns()
        intent, inputs = case.intent, case.inputs
        if (
            case.execution.now_utc_ns != now
            or case.execution.now_mono_ns != self.clock.monotonic_ns()
        ):
            raise ValueError("dispatch retains the replay clock's original clock domains")
        labels: list[LabLabel] = []
        if intent.authority_kind is AuthorityKind.LAB_ASSUMED_ARMED:
            labels.append(LabLabel.ASSUMES_ARMING)
        if any(row.liquidity.source is LiquiditySource.LIQUIDITY_PROXY for row in inputs.markets):
            labels.append(LabLabel.LIQUIDITY_PROXY)
        if not set(labels) <= set(self.job.context.labels):
            raise ValueError("lab assumptions retain their explicit result-context labels")
        return tuple(labels)

    def _entry(
        self, dispatch: DispatchPlan, window: FillWindow, reference_price: Decimal
    ) -> tuple[FillResult | None, str | None]:
        request = dispatch.request
        if request.tif is not Tif.IOC:
            return None, "RESTING_OR_FOK_MATCHER_NOT_BOUND"
        if request.price is None:
            return None, "DISPATCH_LIMIT_PRICE_MISSING"
        order = MarketableOrder(
            request.side,
            request.quantity,
            self.clock.now_utc_ns(),
            reference_price,
        )
        if window.prints:
            if window.impact_bps is None:
                return None, "T1_IMPACT_FACT_MISSING"
            matched = marketable_entry_t1(
                order,
                prints=window.prints,
                trades=window.trades,
                listing=window.listing,
                impact_bps=window.impact_bps,
                policy=window.policy,
            )
        else:
            matched = marketable_entry_t0(
                order,
                trades=window.trades,
                listing=window.listing,
                costs=window.costs,
                policy=window.policy,
            )
        # FM2's current MarketableOrder has no explicit dispatch-limit field. Do
        # not turn an out-of-cap modeled quote into an executed limit fill.
        for outcome in (matched.base, matched.stress):
            if any(
                (
                    fill.price > request.price
                    if request.side is Side.BUY
                    else fill.price < request.price
                )
                for fill in outcome.fills
            ):
                return None, "FM2_DISPATCH_LIMIT_BINDING_MISSING"
        return matched, "PROTECTION_AND_FINANCIAL_UPDATE_BINDINGS_MISSING"

    def _statistics(
        self, operands: KernelOperands
    ) -> tuple[KernelOperands, ReplayStatisticsTrace | None]:
        request, policy = operands.statistics, operands.policy
        if request is None:
            return operands, None
        if policy is None:
            raise ValueError("replay statistics require the original production RiskMethod policy")
        now = self.clock.now_utc_ns()
        timeframe = parse_timeframe(operands.intent.timeframe)
        if timeframe is None:
            raise ValueError("replay statistics retain the actual decision timeframe")
        references, mapped = _statistics_mappings(
            operands.inputs, request, operands.intent.instrument_key
        )
        series = []
        for reference in request.references:
            self.checkpoint()
            market = operands.inputs.market(reference.key)
            completeness = None if market is None else market.series
            if completeness is not None and completeness.as_of_utc_ns > now:
                raise ValueError("replay statistics never read future source completeness")
            series.append(
                CoinSeries(
                    coin=reference.coin,
                    key=reference.key,
                    family=reference.family,
                    underlying=reference.underlying,
                    bars_1h=self.facts.closed_candles(
                        reference.key, CandleKind.TRADE, Timeframe.H1, request.hourly_count, now
                    ),
                    bars_1d=self.facts.closed_candles(
                        reference.key, CandleKind.TRADE, Timeframe.D1, request.daily_count, now
                    ),
                    completeness_1h=completeness,
                )
            )
        decisions = {
            key: self.facts.closed_candles(
                key, CandleKind.TRADE, timeframe, request.decision_count, now
            )
            for key in sorted(references.keys() | mapped.keys())
        }
        clock = BarClock(exchange_now_ms=now // NS_PER_MS, uncertainty_ms=request.uncertainty_ms)
        try:
            derived = derive_inputs(
                tuple(series),
                decision_bars=decisions,
                timeframe=timeframe,
                clock=clock,
                method=policy.method,
                instrument_references=mapped,
            )
        except StatsError as error:
            # This is the production Stage A refusal, not a successful fallback
            # to the old context's supplied statistics. P4 records its real code.
            failed_policy = replace(
                policy, gate_codes=catalogue_order((*policy.gate_codes, error.code))
            )
            return replace(operands, derived=None, policy=failed_policy), ReplayStatisticsTrace(
                now, request.digest(), None, error.code
            )
        return replace(operands, derived=derived), ReplayStatisticsTrace(
            now, request.digest(), derived.derived_hash, None
        )

    def _case(self, event: ReplayEvent, operands: KernelOperands) -> KernelResult:
        try:
            return self._case_checked(event, operands)
        except (RunnerDeadlineError, RunnerCancelledError, RunnerExecutionError):
            raise
        except Exception as error:
            raise RunnerExecutionError((), None, error) from error

    def _profile_case(
        self, event: ReplayEvent, operands: KernelOperands, selected: Profile
    ) -> KernelResult:
        finance = self.finance
        if finance is None or operands.policy is None or operands.observation is None:
            raise ValueError("R finance requires original policy and operating observation")
        self._operands(event, operands)
        external = finance.original.base.external_match
        if external is None and operands.fill is not None:
            raise ValueError("T2 finance uses its original public book/trade observations")
        if (
            external is not None
            and operands.fill is not None
            and operands.fill.match_identity is None
        ):
            raise ValueError("T0/T1 finance retains the original per-profile match identities")
        if operands.fill is not None and any(
            row.available_ns != row.exchange_ns for row in operands.fill.prints
        ):
            raise ValueError("lagged T1 receipt-to-financial clock binding remains explicit")
        inputs, state, policy = finance.prepare(
            selected, operands.inputs, operands.policy, operands.observation
        )
        prepared = replace(operands, inputs=inputs, state=state, policy=policy)
        try:
            result = self._case(event, prepared)
        except (RunnerDeadlineError, RunnerCancelledError) as error:
            snapshot = next(row for row in finance.snapshots() if row.profile is selected)
            raise type(error)(
                tuple(
                    replace(row, profile=selected, financial=snapshot) for row in error.completed
                ),
                finance=finance.snapshots(),
            ) from error
        except RunnerExecutionError as error:
            snapshot = next(row for row in finance.snapshots() if row.profile is selected)
            raise RunnerExecutionError(
                tuple(
                    replace(row, profile=selected, financial=snapshot) for row in error.completed
                ),
                None,
                error.cause,
                finance=finance.snapshots(),
            ) from error.cause
        snapshot = next(row for row in finance.snapshots() if row.profile is selected)
        result = replace(result, profile=selected, financial=snapshot)
        if isinstance(result.dispatch, DispatchPlan):
            try:
                match = None
                if operands.fill is not None and result.entry_match is not None:
                    match = ReferenceMatchPlan(
                        result.entry_match,
                        operands.fill.policy,
                        operands.fill.original_match_identity(),
                        self.job.context.models.cost_model_version,
                    )
                finance.accept(
                    selected,
                    prepared.intent,
                    inputs,
                    policy,
                    result.answer,
                    result.dispatch,
                    match=match,
                )
            except (RunnerDeadlineError, RunnerCancelledError) as error:
                snapshots = finance.snapshots()
                actual = replace(
                    result,
                    execution_gap="TRADE_R_PROTECTION_AND_MIDNIGHT_BINDINGS_MISSING",
                    financial=next(row for row in snapshots if row.profile is selected),
                )
                raise type(error)(
                    completed_with_prefix(error.completed, (actual,)),
                    error.recorded,
                    finance=snapshots,
                    generated=error.generated,
                ) from error
            except Exception as error:
                raise RunnerExecutionError(
                    (result,), None, error, finance=finance.snapshots()
                ) from error
            result = replace(
                result,
                execution_gap="TRADE_R_PROTECTION_AND_MIDNIGHT_BINDINGS_MISSING",
                financial=next(row for row in finance.snapshots() if row.profile is selected),
            )
            self._deadline(min(self.deadline_mono_ns, operands.deadline_mono_ns), (result,))
        return result

    def _case_checked(self, event: ReplayEvent, operands: KernelOperands) -> KernelResult:
        self._deadline(min(self.deadline_mono_ns, operands.deadline_mono_ns), ())
        labels = self._operands(event, operands)
        operands, statistics = self._statistics(operands)
        self._deadline(min(self.deadline_mono_ns, operands.deadline_mono_ns), ())
        answer = decide(
            operands.intent,
            operands.inputs,
            operands.limits,
            operands.state,
            operands.derived,
            operands.policy,
            aggregate=operands.aggregate,
        )
        partial = KernelResult(event_order_key(event), answer, None, None, None, labels, statistics)
        self._deadline(min(self.deadline_mono_ns, operands.deadline_mono_ns), (partial,))
        if answer.approval is None:
            return partial
        spec = next(
            (row for row in operands.inputs.instruments if row.key == answer.approval.key), None
        )
        if spec is None:
            cause = ValueError("approved entry requires its original instrument specification")
            raise RunnerExecutionError((partial,), None, cause) from cause
        try:
            # Production runtime_inputs' approved path binds P4's liquidation
            # result. It executes only on the genuine answer computed above.
            execution = replace(
                operands.execution,
                liquidation_price=answer.verdict.liq_price_estimate,
                liquidation_status=LiquidationStatus.NONE
                if answer.verdict.liq_price_estimate is None
                else LiquidationStatus.PRICE,
            )
            dispatch = plan_dispatch(answer.approval, spec, execution)
            partial = KernelResult(
                event_order_key(event), answer, dispatch, None, None, labels, statistics
            )
            self._deadline(min(self.deadline_mono_ns, operands.deadline_mono_ns), (partial,))
            if isinstance(dispatch, Refusal) or operands.fill is None:
                return partial
            matched, gap = self._entry(dispatch, operands.fill, operands.execution.reference_price)
            partial = KernelResult(
                event_order_key(event), answer, dispatch, matched, gap, labels, statistics
            )
            self._deadline(min(self.deadline_mono_ns, operands.deadline_mono_ns), (partial,))
        except (RunnerDeadlineError, RunnerCancelledError):
            raise
        except Exception as error:
            raise RunnerExecutionError((partial,), None, error) from error
        return partial

    def _checked_events[T](
        self, events: Iterable[T], check_deadline: Callable[[], None]
    ) -> Iterator[T]:
        source = iter(events)
        while True:
            check_deadline()
            try:
                event = next(source)
            except StopIteration:
                return
            check_deadline()
            yield event

    def replay(
        self, streams: Sequence[Iterable[ReplayEvent]], cases: tuple[AddressedCase, ...]
    ) -> ReplayResult:
        if self._used:
            raise ValueError("one runner is one single-use job replay")
        self._used = True
        completed: list[KernelResult] = []
        try:
            return self._replay_checked(streams, cases, completed)
        except (RunnerDeadlineError, RunnerCancelledError, RunnerExecutionError):
            raise
        except Exception as error:
            raise RunnerExecutionError(
                tuple(completed),
                None,
                error,
                finance=() if self.finance is None else self.finance.snapshots(),
            ) from error

    def begin_generated(self) -> None:
        """Claim the same single-use R runner for its actual per-profile generator."""
        if self._used:
            raise ValueError("one runner is one single-use job replay")
        if self.mode is not BacktestMode.REFERENCE or self.finance is None:
            raise ValueError("generated financial execution requires its original R engines")
        self._used = True
        self.checkpoint()

    def ingest_replay_event(self, event: ReplayEvent, completed: tuple[KernelResult, ...]) -> None:
        """One actual event reaches the shared market reader and original finance once."""
        if (
            not self.job.experiment.window.start_ns
            <= event.available_ns
            < self.job.experiment.window.end_ns
        ):
            raise ValueError("job replay stays inside its pre-registered half-open window")
        self.facts.ingest(event)
        self.checkpoint(completed)
        if self.finance is not None:
            self.finance.ingest(event, checkpoint=lambda: self.checkpoint(completed))
        self.checkpoint(completed)

    def execute_profile_case(
        self,
        event: ReplayEvent,
        case: AddressedCase,
        profile: Profile,
        completed: tuple[KernelResult, ...],
    ) -> KernelResult:
        """Use the original per-profile decide/dispatch/financial path at this boundary."""
        self.checkpoint(completed)
        if (
            not self._used
            or self.finance is None
            or case.event_key != event_order_key(event)
            or self.clock.now_utc_ns() != event.available_ns
        ):
            raise ValueError("generated execution retains the current original replay boundary")
        try:
            return self._profile_case(event, case.operands, profile)
        except (RunnerDeadlineError, RunnerCancelledError) as error:
            raise type(error)(
                completed_with_prefix(completed, error.completed),
                error.recorded,
                finance=error.finance,
                generated=error.generated,
            ) from error
        except RunnerExecutionError as error:
            raise RunnerExecutionError(
                completed_with_prefix(completed, error.completed),
                error.recorded,
                error.cause,
                finance=error.finance,
                generated=error.generated,
            ) from error.cause

    def _replay_checked(
        self,
        streams: Sequence[Iterable[ReplayEvent]],
        cases: tuple[AddressedCase, ...],
        completed: list[KernelResult],
    ) -> ReplayResult:
        addressed = {case.event_key: case.operands for case in cases}
        if len(addressed) != len(cases):
            raise ValueError("one kernel case per original replay event key")
        self._deadline(self.deadline_mono_ns, ())
        consumed = 0
        for event in self._checked_events(
            ReplayLoop(streams, self.clock),
            lambda: self._deadline(self.deadline_mono_ns, tuple(completed)),
        ):
            self.ingest_replay_event(event, tuple(completed))
            consumed += 1
            operands = addressed.pop(event_order_key(event), None)
            if operands is not None:
                for selected in (
                    (Profile.BASE, Profile.STRESS) if self.finance is not None else (None,)
                ):
                    try:
                        completed.append(
                            self._case(event, operands)
                            if selected is None
                            else self._profile_case(event, operands, selected)
                        )
                    except (RunnerDeadlineError, RunnerCancelledError) as error:
                        raise type(error)(
                            completed_with_prefix(tuple(completed), error.completed),
                            finance=error.finance,
                        ) from error
                    except RunnerExecutionError as error:
                        raise RunnerExecutionError(
                            completed_with_prefix(tuple(completed), error.completed),
                            None,
                            error.cause,
                            finance=error.finance,
                        ) from error.cause
        self._deadline(self.deadline_mono_ns, tuple(completed))
        if addressed:
            raise ValueError("a supplied case has no original replay event")
        if self.finance is not None:
            self.finance.finish()
        bindings = tuple(
            binding
            for binding in RunnerBinding
            if (self.mode is BacktestMode.BOOK or binding is not RunnerBinding.BOOK_RANKING)
            and (
                binding is not RunnerBinding.REPLAY_STATISTICS
                or not cases
                or any(case.operands.statistics is None for case in cases)
            )
        )
        return ReplayResult(
            tuple(completed),
            consumed,
            bindings,
            () if self.finance is None else self.finance.snapshots(),
        )

    def _recorded_deadline(self, decisions: Sequence[Decision]) -> None:
        # Snapshot the accumulated output only on expiry. Normal event checks
        # do not repeatedly copy a growing decision history.
        try:
            self._deadline(self.deadline_mono_ns, ())
        except (RunnerDeadlineError, RunnerCancelledError) as error:
            raise type(error)(error.completed, RecordedPlanReplay(tuple(decisions))) from error

    def replay_recorded_plans(
        self,
        plans: Sequence[AdmittedPlan],
        events: Iterable[TriggerEvent],
        contexts: Mapping[str, PlanContext],
    ) -> RecordedPlanReplay:
        """Use the production PLAN_REPLAY evaluator, including its exclusive expiry.

        Genuine trigger events/contexts are explicit inputs; this does not claim
        the missing archive-to-trigger or plan-to-intent integration exists.
        """
        ordered = sorted(plans, key=lambda plan: plan.plan_id)
        ids = [plan.plan_id for plan in ordered]
        if len(set(ids)) != len(ids) or any(plan_id not in contexts for plan_id in ids):
            raise ValueError("plans have distinct ids and one context each")
        tape = TriggerTape()
        states = dict.fromkeys(ids, INITIAL_STATE)
        decisions: list[Decision] = []
        try:
            return self._recorded_checked(ordered, events, contexts, tape, states, decisions)
        except (RunnerDeadlineError, RunnerCancelledError):
            raise
        except Exception as error:
            raise RunnerExecutionError((), RecordedPlanReplay(tuple(decisions)), error) from error

    def _recorded_checked(
        self,
        ordered: Sequence[AdmittedPlan],
        events: Iterable[TriggerEvent],
        contexts: Mapping[str, PlanContext],
        tape: TriggerTape,
        states: dict[str, PlanState],
        decisions: list[Decision],
    ) -> RecordedPlanReplay:
        self._recorded_deadline(decisions)
        for event in self._checked_events(events, lambda: self._recorded_deadline(decisions)):
            tape.ingest(event)
            self._recorded_deadline(decisions)
            # evaluate owns terminal/activation/expiry/touched-symbol handling.
            # Calling that production kernel for each plan preserves run_plans'
            # decisions without copying its optimized scheduling or predicates.
            for plan in ordered:
                self._recorded_deadline(decisions)
                result = evaluate(plan, states[plan.plan_id], tape, event, contexts[plan.plan_id])
                states[plan.plan_id] = result.state
                decisions.extend(result.decisions)
                self._recorded_deadline(decisions)
        self._recorded_deadline(decisions)
        return RecordedPlanReplay(tuple(decisions))
