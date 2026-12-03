"""Causal original risk publications for the generated BACKTEST route.

The native decoder retains each source's observation times. A query changes only
RiskInputs.now_utc_ns to the actual evaluation instant; the original risk engine
then measures freshness. Accounts and risk state come from the financial owner.
No intent, guard, quality answer, funding prediction or market quote is invented.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Self

from pydantic import BaseModel

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import PositionDirection
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_plan import PlanFacts
from trader_domain.lab_input import GeneratedExecutionSeed, GeneratedJobInput, RiskSourcePublication
from trader_domain.lab_spec import JobSpec
from trader_domain.replay_events import AggTradePrint
from trader_domain.replay_merge import OrderKey, ReplayClock
from trader_domain.risk_evaluate import AggregateContext, DerivedInputs, EvaluationPolicy
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_records import plain_object
from trader_domain.risk_replay import decode_derived_inputs, decode_evaluation_policy
from trader_domain.risk_state import RiskObservation, RiskState
from trader_lab.generate import FreshKernelFacts, ProducedPlanIntent
from trader_lab.runner import FillWindow, ReplayStatisticsRequest


class RiskSourceUnavailableError(ValueError):
    """The actual causal source lacks an operand; missing facts cannot be executed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeRiskSnapshot:
    """One decoded original publication, before any candidate intent exists."""

    publication: RiskSourcePublication
    inputs: RiskInputs
    policy: EvaluationPolicy
    observation: RiskObservation | None
    derived: DerivedInputs | None
    aggregate: AggregateContext | None


def _canonical_native(text: str) -> bytes:
    data = text.encode("utf-8")
    if canonical_bytes(loads_strict(data)) != data:
        raise ValueError("original native source JSON is canonical")
    return data


def _native_model[T: BaseModel](model: type[T], text: str) -> T:
    data = _canonical_native(text)
    value = model.model_validate_json(data, strict=True)
    if canonical_bytes(plain_object(value)) != data:
        raise ValueError("original native source fields are retained without filling or loss")
    return value


def _aggregate(text: str | None) -> None:
    """Retain canonical aggregate DATA; only its financial owner can bind state slots."""
    if text is None:
        return
    record = loads_strict(_canonical_native(text))
    if not isinstance(record, dict) or not isinstance(record.get("states"), list):
        raise TypeError("original aggregate source retains its native state slots")


def require_aggregate(snapshot: NativeRiskSnapshot) -> AggregateContext | None:
    """Require an owner-bound aggregate only for the selected causal publication."""
    if snapshot.publication.aggregate_json is not None and snapshot.aggregate is None:
        raise RiskSourceUnavailableError("GENERATED_AGGREGATE_FINANCIAL_OWNER_UNAVAILABLE")
    return snapshot.aggregate


def decode_risk_publications(
    publications: tuple[RiskSourcePublication, ...],
    *,
    max_publications: int,
    max_publication_bytes: int,
    checkpoint: Callable[[], None],
) -> tuple[NativeRiskSnapshot, ...]:
    """Decode bounded external fields through their original native operand codecs."""
    if (
        type(max_publications) is not int
        or max_publications < 0
        or type(max_publication_bytes) is not int
        or max_publication_bytes < 0
        or len(publications) > max_publications
    ):
        raise ValueError("original risk publication allocations are explicit and bounded")
    remaining = max_publication_bytes
    snapshots = []
    for publication in publications:
        checkpoint()
        remaining -= len(publication.canonical_bytes())
        if remaining < 0:
            raise ValueError("original risk publications exceed their byte allocation")
        _aggregate(publication.aggregate_json)
        snapshots.append(
            NativeRiskSnapshot(
                publication=publication,
                inputs=_native_model(RiskInputs, publication.inputs_json),
                policy=decode_evaluation_policy(_canonical_native(publication.policy_json)),
                observation=None
                if publication.observation_json is None
                else _native_model(RiskObservation, publication.observation_json),
                derived=None
                if publication.derived_json is None
                else decode_derived_inputs(_canonical_native(publication.derived_json)),
                aggregate=None,
            )
        )
        checkpoint()
    return tuple(snapshots)


class CausalRiskSource:
    """Select current source DATA and build dispatch facts after the fresh intent."""

    @classmethod
    def from_input(
        cls,
        packet: GeneratedJobInput,
        *,
        max_publications: int,
        max_publication_bytes: int,
        checkpoint: Callable[[], None],
    ) -> Self:
        record = loads_strict(_canonical_native(packet.risk_limit_set_json))
        if not isinstance(record, dict):
            raise TypeError("original risk-limit source uses its native record")
        limits = RiskLimitSet.from_record(record)
        snapshots = decode_risk_publications(
            packet.risk_publications,
            max_publications=max_publications,
            max_publication_bytes=max_publication_bytes,
            checkpoint=checkpoint,
        )
        return cls(
            packet.job,
            limits,
            packet.execution_seed,
            snapshots,
            max_publications=max_publications,
            max_publication_bytes=max_publication_bytes,
            checkpoint=checkpoint,
        )

    def __init__(
        self,
        job: JobSpec,
        limits: RiskLimitSet,
        execution: GeneratedExecutionSeed,
        snapshots: tuple[NativeRiskSnapshot, ...],
        *,
        max_publications: int,
        max_publication_bytes: int,
        checkpoint: Callable[[], None],
    ) -> None:
        if (
            type(max_publications) is not int
            or max_publications < 0
            or type(max_publication_bytes) is not int
            or max_publication_bytes < 0
        ):
            raise ValueError("causal source allocations are explicit nonnegative integers")
        if len(snapshots) > max_publications:
            raise ValueError("original risk publications exceed their admitted allocation")
        if (
            job.context.book is not RiskBook.BACKTEST
            or limits.content_hash != job.context.limit_set_hash
            or execution.scope.book is not RiskBook.BACKTEST
            or execution.capabilities.scope != execution.scope
        ):
            raise ValueError("causal source retains original BACKTEST scope and limits")
        remaining = max_publication_bytes
        keys: list[tuple[OrderKey, int]] = []
        for snapshot in snapshots:
            checkpoint()
            publication = snapshot.publication
            remaining -= len(publication.canonical_bytes())
            if remaining < 0:
                raise ValueError("original risk publications exceed their byte allocation")
            if (
                snapshot.inputs.book is not RiskBook.BACKTEST
                or snapshot.inputs.now_utc_ns > publication.available_ns
            ):
                raise ValueError("original risk publication retains its causal observation time")
            keys.append((publication.before_event, publication.available_ns))
        if keys != sorted(set(keys)):
            raise ValueError("original risk publications are distinct in causal order")
        self.job, self.limits, self.execution = job, limits, execution
        self.snapshots, self.checkpoint = snapshots, checkpoint

    def at(self, boundary: OrderKey, now_utc_ns: int) -> NativeRiskSnapshot:
        """Latest available original snapshot at this replay prefix, never a future one."""
        self.checkpoint()
        for snapshot in reversed(self.snapshots):
            self.checkpoint()
            publication = snapshot.publication
            if publication.before_event <= boundary and publication.available_ns <= now_utc_ns:
                return snapshot
        raise RiskSourceUnavailableError("GENERATED_RISK_PUBLICATION_UNAVAILABLE_AT_REPLAY_PREFIX")

    def _execution(
        self, produced: ProducedPlanIntent, inputs: RiskInputs, clock: ReplayClock
    ) -> PlanFacts:
        intent, event = produced.intent, produced.fire.projection.raw_event
        seed = self.execution
        if (
            not isinstance(event, AggTradePrint)
            or intent.book is not seed.scope.book
            or intent.venue is not seed.scope.segment
            or clock.now_utc_ns() != event.available_ns
        ):
            raise ValueError("execution source retains the actual fresh intent and replay clock")
        direction = intent.entry_direction
        if direction not in {PositionDirection.LONG, PositionDirection.SHORT}:
            raise RiskSourceUnavailableError("GENERATED_NATIVE_ENTRY_DIRECTION_UNAVAILABLE")
        market = inputs.market(intent.instrument_key)
        if market is None or market.mark is None or market.liquidity.top is None:
            raise RiskSourceUnavailableError("GENERATED_NATIVE_MARK_OR_OPPOSITE_QUOTE_UNAVAILABLE")
        mark, top, now = market.mark, market.liquidity.top, clock.now_utc_ns()
        if mark.as_of_utc_ns > now or top.as_of_utc_ns > now:
            raise RiskSourceUnavailableError("GENERATED_NATIVE_EXECUTION_QUOTE_NOT_YET_AVAILABLE")
        mono = clock.monotonic_ns()
        return PlanFacts(
            scope=seed.scope,
            capabilities=seed.capabilities,
            dispatch_key=DispatchKey(
                intent.intent_id, DispatchPurpose.PRIMARY, seed.attempt, seed.slice
            ),
            role=ClientIdRole.ENT,
            revision=seed.revision,
            reference_price=event.price,
            mark_price=mark.mark_price,
            liquidation_price=None,
            best_opposite=top.best_ask if direction is PositionDirection.LONG else top.best_bid,
            max_slippage_bps=seed.max_slippage_bps,
            now_utc_ns=now,
            now_mono_ns=mono,
            gtd_s=seed.gtd_s,
            gtx_ttl_s=seed.gtx_ttl_s,
            resting_allowed=seed.resting_allowed,
            remainder_policy=seed.remainder_policy,
            protection_deadline_mono_ns=mono + seed.protection_window_ns,
        )

    def current_snapshot(self, boundary: OrderKey, clock: ReplayClock) -> NativeRiskSnapshot:
        """Project the query instant while retaining every original native observation.

        Management uses the original risk logic to decide which operands it
        needs. Missing markets or incidents and stale observations remain
        explicit; this selector constructs no entry execution or approval.
        """
        self.checkpoint()
        snapshot = self.at(boundary, clock.now_utc_ns())
        inputs = snapshot.inputs.model_copy(update={"now_utc_ns": clock.now_utc_ns()})
        return replace(snapshot, inputs=inputs)

    def facts(
        self,
        produced: ProducedPlanIntent,
        clock: ReplayClock,
        *,
        state: RiskState | None,
        fill: FillWindow | None,
        statistics: ReplayStatisticsRequest | None,
        deadline_mono_ns: int,
    ) -> FreshKernelFacts:
        """Join original native sources after intent construction, without a risk answer.

        ``deadline_mono_ns`` remains the caller's original processing deadline;
        PlanFacts uses the separate replay clock. Financial preparation replaces
        accounts/state from its actual profile before original risk evaluation.
        """
        snapshot = self.current_snapshot(produced.fire.projection.replay_boundary, clock)
        observation = snapshot.observation
        if observation is not None and observation.now_ns != clock.now_utc_ns():
            raise RiskSourceUnavailableError("GENERATED_CURRENT_RISK_OBSERVATION_UNAVAILABLE")
        inputs = snapshot.inputs
        execution = self._execution(produced, inputs, clock)
        self.checkpoint()
        return FreshKernelFacts(
            inputs=inputs,
            limits=self.limits,
            state=state,
            derived=snapshot.derived,
            policy=snapshot.policy,
            aggregate=require_aggregate(snapshot),
            execution=execution,
            fill=fill,
            deadline_mono_ns=deadline_mono_ns,
            statistics=statistics,
            observation=observation,
        )
