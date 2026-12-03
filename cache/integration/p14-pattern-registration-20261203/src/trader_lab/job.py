"""Bounded RECORDED jobs using the existing plan, tape and risk-context codecs.

The independent Core input digest identifies the original recording. A digest is
integrity, not authority: original authority, clocks and production operands stay
intact. Explicit recorded P10 operands call the single original intent producer;
no local intent constructor or rv_/strategy-id mapping lives here. UID,
descriptors, archive reader and supervisor are
the caller's responsibility. This module performs no I/O; its kernel outputs do
not claim the still-missing financial/protection/statistical backtest bindings.
"""

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, Literal

from pydantic import Field, StrictInt, StrictStr, TypeAdapter, model_validator

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.data_manifest import DataManifest
from trader_domain.exchange_models import PositionDirection
from trader_domain.exec_plan import PlanFacts
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import CodeVersion, LabLabel, LabModel, ModelVersions, Nanoseconds, Ref
from trader_domain.learn_adapt import ParamSpec, ParamValue
from trader_domain.plan_eval import (
    BarUpdate,
    BookTop,
    ClockTick,
    Decision,
    DecisionKind,
    FactUpdate,
    GuardUpdate,
    LastTrade,
    MarkUpdate,
    PlanContext,
    StateUpdate,
    StreamGap,
    TriggerEvent,
    intent_of_plan,
)
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentInputs
from trader_domain.plan_records import RuleRecord, RuleStatus
from trader_domain.plan_vocab import (
    AdmittedPlan,
    PlanAction,
    PlanRefusal,
    admit_plan,
    plan_spec_of,
)
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key, parse_event
from trader_domain.replay_merge import OrderKey
from trader_domain.risk_intent import (
    AuthorityKind,
    IntentAction,
    IntentOrigin,
    RiskBook,
    TradeIntent,
)
from trader_domain.risk_records import Sha256Hex, content_hash, plain
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_state import RiskObservation
from trader_domain.rule_specs import K_F, LOOKBACK, Crp3RuleSpec
from trader_lab.finance import ReferenceFinanceInput
from trader_lab.runner import (
    AddressedCase,
    BacktestRunner,
    FillWindow,
    KernelOperands,
    RecordedPlanReplay,
    ReplayResult,
    ReplayStatisticsRequest,
    RunnerBinding,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)

_PLAN_CONTEXT = TypeAdapter(PlanContext)
_EXECUTION = TypeAdapter(PlanFacts)
_FILL = TypeAdapter(FillWindow)
_TRIGGER: TypeAdapter[TriggerEvent] = TypeAdapter(TriggerEvent)
_TRIGGER_TYPES = MappingProxyType(
    {
        kind.__name__: TypeAdapter(kind)
        for kind in (
            LastTrade,
            BookTop,
            MarkUpdate,
            BarUpdate,
            StreamGap,
            FactUpdate,
            StateUpdate,
            GuardUpdate,
            ClockTick,
        )
    }
)


class RecordedPlanInput(LabModel):
    """Existing plan_record and PlanContext JSON, without a second plan grammar."""

    plan_wire: StrictStr
    context_wire: StrictStr


class RecordedTriggerInput(LabModel):
    kind: Literal[
        "LastTrade",
        "BookTop",
        "MarkUpdate",
        "BarUpdate",
        "StreamGap",
        "FactUpdate",
        "StateUpdate",
        "GuardUpdate",
        "ClockTick",
    ]
    event_wire: StrictStr
    source_key: OrderKey | None


class RecordedRiskInput(LabModel):
    plan_id: Ref
    fire_seq: Nanoseconds
    occurrence: Annotated[StrictInt, Field(ge=1)]
    event_key: OrderKey
    context_hash: Sha256Hex
    decision_context_wire: StrictStr
    execution_wire: StrictStr
    fill_wire: StrictStr | None
    deadline_mono_ns: Nanoseconds
    statistics_wire: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    observation_wire: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    producer_wire: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)


class RecordedPlanProducer(LabModel):
    """The actual P10 producer operands, bound to one original admitted FIRE."""

    authority: PlanAuthority
    inputs: PlanIntentInputs
    ids: PlanIntentIds


class RecordedCrp3Binding(LabModel):
    """The original recorded RuleRecord/code-clause inputs, with no parameter grammar.

    The native CRP3 constructor owns discrete n validation. This record is DATA;
    it does not register a strategy, grant authority or prove current preparation.
    """

    record: RuleRecord
    timeframe: Timeframe
    tick: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]

    def original_rule(self) -> Crp3RuleSpec:
        registration = next(
            (spec for spec in self.record.request.registrations if spec.name == K_F), None
        )
        if registration is None:
            raise ValueError("original CRP3 k_f registration is required")
        return Crp3RuleSpec(
            plan=self.record.admitted.spec,
            version=self.record.request.version,
            registration=registration,
            timeframe=self.timeframe,
            tick=self.tick,
        )

    @model_validator(mode="after")
    def _original_binding(self) -> "RecordedCrp3Binding":
        if (
            self.record.request.book is not RiskBook.BACKTEST
            or self.record.status is not RuleStatus.CANDIDATE
        ):
            raise ValueError("recorded CRP3 retains an original BACKTEST candidate")
        self.original_rule()
        return self


class RecordedJobInput(LabModel):
    """Finite original recording; Core supplies its independent allocation bounds.

    Embedded JSON uses existing codecs. Rule-spec bytes are opaque registered
    evidence, not a P12 rule language. Core retains expected_job/input digest.
    """

    format: Literal["P12_RECORDED_V1"] = "P12_RECORDED_V1"
    job: JobSpec
    manifest: DataManifest
    models: ModelVersions
    code: CodeVersion
    rule_spec_wire: StrictStr
    param_specs: tuple[ParamSpec, ...]
    parameters: tuple[ParamValue, ...]
    plans: tuple[RecordedPlanInput, ...]
    triggers: tuple[RecordedTriggerInput, ...]
    streams: tuple[tuple[StrictStr, ...], ...]
    cases: tuple[RecordedRiskInput, ...]
    finance_wire: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    crp3_binding_wire: StrictStr | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


@dataclass(frozen=True, slots=True)
class RecordedRiskCase:
    """Restored original context, never a newly manufactured intent."""

    recording: RecordedRiskInput
    context: DecisionContextV2
    execution: PlanFacts
    fill: FillWindow | None
    statistics: ReplayStatisticsRequest | None = None
    observation: RiskObservation | None = None
    producer: RecordedPlanProducer | None = None


@dataclass(frozen=True, slots=True)
class ValidatedRecordedJob:
    recording: RecordedJobInput
    plans: tuple[AdmittedPlan, ...]
    contexts: Mapping[str, PlanContext]
    triggers: tuple[TriggerEvent, ...]
    streams: tuple[tuple[ReplayEvent, ...], ...]
    cases: tuple[RecordedRiskCase, ...]
    finance: ReferenceFinanceInput | None = None
    crp3_binding: RecordedCrp3Binding | None = None


@dataclass(frozen=True, slots=True)
class RecordedExecution:
    recorded: RecordedPlanReplay
    replay: ReplayResult


def _wire_plain(value: object) -> object:
    if isinstance(value, Mapping):
        return {key: _wire_plain(item) for key, item in value.items()}
    if isinstance(value, set | frozenset):
        return sorted((_wire_plain(item) for item in value), key=canonical_bytes)
    if isinstance(value, tuple | list):
        return [_wire_plain(item) for item in value]
    return plain(value)


def recorded_wire[T](adapter: TypeAdapter[T], value: T) -> str:
    """Canonical existing dataclass codec, including deterministic unordered sets."""
    return canonical_bytes(_wire_plain(adapter.dump_python(value, warnings="error"))).decode(
        "ascii"
    )


def _canonical_wire(text: str) -> bytes:
    data = text.encode("utf-8")
    if canonical_bytes(loads_strict(data)) != data:
        raise ValueError("recorded embedded JSON uses its original canonical bytes")
    return data


def decode_recorded_wire[T](adapter: TypeAdapter[T], text: str) -> T:
    """Read the original canonical dataclass/model codec without discarded fields."""
    value = adapter.validate_json(_canonical_wire(text), strict=True)
    if recorded_wire(adapter, value) != text:
        raise ValueError("recorded typed JSON has no discarded, defaulted or altered fields")
    return value


def _decode[T](adapter: TypeAdapter[T], text: str) -> T:
    return decode_recorded_wire(adapter, text)


def decode_trigger_input(kind: str, text: str) -> TriggerEvent:
    """The existing recorded trigger-kind decoder, shared with the one generated wire."""
    try:
        adapter = _TRIGGER_TYPES[kind]
    except KeyError as error:
        raise ValueError("original trigger input has an existing native kind") from error
    return _TRIGGER.validate_python(decode_recorded_wire(adapter, text), strict=True)


def _registration(packet: RecordedJobInput) -> RecordedCrp3Binding | None:
    job = packet.job
    if job.context.book is not RiskBook.BACKTEST:
        raise ValueError("RECORDED jobs retain the original BACKTEST book")
    if (
        packet.manifest.data_manifest_hash != job.context.data_manifest_hash
        or packet.models != job.context.models
        or packet.code != job.context.code_version
    ):
        raise ValueError("actual manifest, models and code match the registered S8 context")
    if not set(packet.manifest.labels) <= set(job.context.labels):
        raise ValueError("manifest qualifications remain on the registered result context")
    if hashlib.sha256(_canonical_wire(packet.rule_spec_wire)).hexdigest() != (
        job.experiment.rule_spec_sha256
    ):
        raise ValueError("original rule-spec bytes match pre-registration")
    if content_hash(packet.param_specs) != job.experiment.param_spec_sha256:
        raise ValueError("existing ParamSpec records match pre-registration")
    if content_hash(packet.parameters) != job.parameters_sha256:
        raise ValueError("original parameter values match the registered trial")
    names = tuple(spec.name for spec in packet.param_specs)
    values = tuple(value.name for value in packet.parameters)
    binding = (
        None
        if packet.crp3_binding_wire is None
        else _decode(TypeAdapter(RecordedCrp3Binding), packet.crp3_binding_wire)
    )
    required = names
    if binding is not None:
        request = binding.record.request
        if (
            request.version.params != packet.parameters
            or request.registrations != packet.param_specs
        ):
            raise ValueError(
                "original CRP3 record retains these exact registered specs and parameters"
            )
        if LOOKBACK in names:
            raise ValueError(
                "CRP3 n retains its original discrete validator, not a numeric ParamSpec"
            )
        required = tuple(sorted((*names, LOOKBACK)))
    if names != tuple(sorted(set(names))) or values != required:
        raise ValueError("registered specs and values have the same distinct sorted names")
    parameter_values = {value.name: value.value for value in packet.parameters}
    if any(not spec.contains(parameter_values[spec.name]) for spec in packet.param_specs):
        raise ValueError("original parameters lie on their existing registered grids")
    return binding


def _crp3_plan(
    binding: RecordedCrp3Binding | None,
    plans: tuple[AdmittedPlan, ...],
    contexts: Mapping[str, PlanContext],
) -> None:
    if binding is None:
        return
    original = binding.record.admitted
    if (
        original not in plans
        or contexts[original.plan_id].cell.adapt_set_id != binding.record.adapt_set_id
    ):
        raise ValueError(
            "recorded CRP3 record retains its original admitted plan and adaptation context"
        )


def _plans(packet: RecordedJobInput) -> tuple[tuple[AdmittedPlan, ...], Mapping[str, PlanContext]]:
    plans: list[AdmittedPlan] = []
    contexts: dict[str, PlanContext] = {}
    for row in packet.plans:
        spec = plan_spec_of(loads_strict(_canonical_wire(row.plan_wire)))
        if isinstance(spec, PlanRefusal):
            raise TypeError("recorded plan fails its existing vocabulary codec")
        plan = admit_plan(spec)
        if isinstance(plan, PlanRefusal) or plan.plan_id in contexts:
            raise ValueError("recorded plans are admitted once by the production validator")
        plans.append(plan)
        contexts[plan.plan_id] = _decode(_PLAN_CONTEXT, row.context_wire)
    return tuple(plans), MappingProxyType(contexts)


def _case(row: RecordedRiskInput, packet: RecordedJobInput) -> RecordedRiskCase:
    context = DecisionContextV2.from_bytes(
        _canonical_wire(row.decision_context_wire), expected_context_hash=row.context_hash
    )
    original = context.payload.decision
    if (
        original.intent.book is not RiskBook.BACKTEST
        or original.inputs.book is not RiskBook.BACKTEST
    ):
        raise ValueError("original recorded intent and risk inputs are BACKTEST")
    if original.limits.content_hash != packet.job.context.limit_set_hash:
        raise ValueError("actual original RiskLimitSet matches the registered S8 context")
    execution = _decode(_EXECUTION, row.execution_wire)
    fill = None if row.fill_wire is None else _decode(_FILL, row.fill_wire)
    if fill is not None and (
        fill.policy.base.model_version != packet.models.latency_model_version
        or fill.policy.stress.model_version != packet.models.latency_model_version
    ):
        raise ValueError("actual fill latency budgets retain the registered model version")
    statistics = (
        None
        if row.statistics_wire is None
        else ReplayStatisticsRequest.from_bytes(_canonical_wire(row.statistics_wire))
    )
    observation = (
        None
        if row.observation_wire is None
        else RiskObservation.model_validate_json(_canonical_wire(row.observation_wire), strict=True)
    )
    producer = (
        None
        if row.producer_wire is None
        else _decode(TypeAdapter(RecordedPlanProducer), row.producer_wire)
    )
    return RecordedRiskCase(row, context, execution, fill, statistics, observation, producer)


def _streams(packet: RecordedJobInput) -> tuple[tuple[ReplayEvent, ...], ...]:
    streams = tuple(
        tuple(parse_event(_canonical_wire(wire)) for wire in stream) for stream in packet.streams
    )
    epochs = {epoch.epoch_id: epoch for epoch in packet.manifest.epochs}
    for stream in streams:
        for event in stream:
            epoch = epochs.get(event.epoch_id)
            if (
                epoch is None
                or epoch.key != event.key
                or epoch.family is not event.family
                or not epoch.listed_at(event.exchange_ns)
            ):
                raise ValueError("recorded tape events retain their actual manifest epoch/key/life")
    return streams


def decode_recorded_job(
    data: bytes,
    *,
    expected_sha256: str,
    expected_job: JobSpec,
    max_bytes: int,
    max_events: int,
    max_cases: int,
) -> ValidatedRecordedJob:
    """Decode against Core's independent JobSpec, spool digest and allocation.

    No kernels run here. The original producer and manifest-bound archive reader
    remain Core's inputs; these integrity checks do not authenticate a source.
    """
    if any(type(value) is not int or value < 0 for value in (max_bytes, max_events, max_cases)):
        raise ValueError("recorded allocation bounds are explicit nonnegative integers")
    if type(data) is not bytes or len(data) > max_bytes:
        raise ValueError("recorded input exceeds its admitted byte allocation")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("recorded input differs from Core's independent spool digest")
    packet = RecordedJobInput.from_bytes(data)
    if packet.canonical_bytes() != data or packet.job != expected_job:
        raise ValueError("recorded canonical input retains the exact independent JobSpec")
    if (
        len(packet.triggers) + sum(map(len, packet.streams)) > max_events
        or len(packet.cases) > max_cases
        or len(packet.plans) > max_cases
    ):
        raise ValueError("recorded event/case allocation exceeded")
    crp3_binding = _registration(packet)
    plans, contexts = _plans(packet)
    _crp3_plan(crp3_binding, plans, contexts)
    triggers = tuple(decode_trigger_input(row.kind, row.event_wire) for row in packet.triggers)
    if len({event.seq for event in triggers}) != len(triggers):
        raise ValueError("original trigger sequences identify one recorded event each")
    streams = _streams(packet)
    cases = tuple(_case(row, packet) for row in packet.cases)
    finance = (
        None
        if packet.finance_wire is None
        else _decode(TypeAdapter(ReferenceFinanceInput), packet.finance_wire)
    )
    if finance is not None and (
        len(finance.books) + len(packet.triggers) + sum(map(len, packet.streams)) > max_events
    ):
        raise ValueError("recorded financial events exceed the admitted event allocation")
    return ValidatedRecordedJob(
        packet, plans, contexts, triggers, streams, cases, finance, crp3_binding
    )


def _authority(case: RecordedRiskCase, decision: Decision, plan: AdmittedPlan) -> None:
    intent = case.context.payload.decision.intent
    if case.producer is not None:
        if case.producer.authority.coverage != decision.authority:
            raise ValueError("P10 producer retains this FIRE's original arming coverage")
        return
    if plan.spec.action is not PlanAction.ENTRY and (
        decision.authority is None
        and intent.authority_kind is None
        and intent.authority_ref is None
        and intent.authority_valid_until_utc_ns is None
        and intent.authority_scope is None
    ):
        # Production evaluate does not gate a REDUCE/CLOSE on an arming. Keep
        # those absent original authority fields absent; never manufacture one.
        return
    if decision.authority is None:
        if (
            intent.authority_kind is not plan.spec.authority
            or intent.authority_kind is not AuthorityKind.PLAN
            or intent.authority_ref != intent.decision_id
            or intent.authority_valid_until_utc_ns != plan.spec.valid_until_ms * NS_PER_MS
        ):
            raise ValueError("recorded plan authority and exclusive expiry remain original")
    elif (
        intent.authority_kind not in (AuthorityKind.ARMING, AuthorityKind.LAB_ASSUMED_ARMED)
        or intent.authority_ref != decision.authority.arm_id
        or intent.authority_valid_until_utc_ns != decision.authority.valid_until_ms * NS_PER_MS
    ):
        raise ValueError("recorded FIRE retains the actual covering arming and expiry")


def _action(case: RecordedRiskCase, plan: AdmittedPlan) -> None:
    intent = case.context.payload.decision.intent
    if intent.origin is not IntentOrigin.AI:
        raise ValueError("a recorded conditional plan retains its original AI-produced intent")
    if plan.spec.action is PlanAction.ENTRY:
        expected = (
            IntentAction.ENTER_LONG
            if plan.spec.side is PositionDirection.LONG
            else IntentAction.ENTER_SHORT
        )
    else:
        expected = IntentAction(plan.spec.action.value)
        held = tuple(
            position
            for account in case.context.payload.decision.inputs.accounts
            for position in account.positions
            if position.key == intent.instrument_key and position.trade_ref == intent.trade_ref
        )
        # Legacy BACKTEST HeldPosition uses BUY/SELL; the existing native
        # account projection uses LONG/SHORT. Preserve either original enum.
        sides = (
            plan.spec.side.value,
            "BUY" if plan.spec.side is PositionDirection.LONG else "SELL",
        )
        if len(held) != 1 or held[0].direction.value not in sides:
            raise ValueError("recorded management plan retains its actual held trade and side")
    if intent.action is not expected:
        raise ValueError("recorded intent retains the original plan action and side")


def bind_recorded_case(  # noqa: PLR0913 -- The original FIRE and its separate typed operands.
    case: RecordedRiskCase,
    *,
    plan: AdmittedPlan,
    decision: Decision,
    occurrence: int,
    trigger: TriggerEvent,
    source_key: OrderKey | None,
    event: ReplayEvent,
    job: JobSpec,
) -> AddressedCase:
    """Bind an evaluated FIRE to an already-produced original intent.

    The bounded raw bridge supports LastTrade/AggTradePrint. Other recorded
    feature contexts may precede it; other FIRE types need their real producer.
    """
    row, original = case.recording, case.context.payload.decision
    intent = original.intent
    if (
        decision.kind is not DecisionKind.FIRE
        or decision.plan_id != plan.plan_id
        or decision.rv != plan.spec.rv
        or row.plan_id != plan.plan_id
        or row.fire_seq != decision.seq
        or trigger.seq != decision.seq
        or row.occurrence != occurrence
        or row.event_key != source_key
        or row.event_key != event_order_key(event)
    ):
        raise ValueError("recorded case names its actual admitted FIRE/event/occurrence")
    if not isinstance(trigger, LastTrade) or not isinstance(event, AggTradePrint):
        raise TypeError("recorded FIRE needs its actual supported trade-print producer binding")
    if (
        trigger.exch_ms != event.exchange_ns // NS_PER_MS
        or trigger.seq != event.seq
        or trigger.receipt_ms != event.available_ns // NS_PER_MS
        or trigger.price != event.price
        or trigger.symbol != plan.spec.symbol
        or intent.reference_symbol != plan.spec.symbol
        or intent.instrument_key != event.key
        or intent.created_utc_ns != event.available_ns
        or original.inputs.now_utc_ns != event.available_ns
        or original.limits.content_hash != job.context.limit_set_hash
        or case.execution.now_utc_ns != event.available_ns
        or case.execution.now_mono_ns != event.available_ns - job.experiment.window.start_ns
    ):
        raise ValueError("recorded trade source, native instrument and clock domains agree")
    _action(case, plan)
    if (
        intent.trigger_ref != f"{plan.plan_id}#{occurrence}"
        or not plan.spec.activated_at_ms <= trigger.exch_ms < plan.spec.valid_until_ms
    ):
        raise ValueError("recorded intent retains the original plan action, side, trigger and life")
    _authority(case, decision, plan)
    if case.producer is not None:
        intent = produce_recorded_intent(case, plan=plan, decision=decision, event=event)
    if intent.authority_kind is AuthorityKind.LAB_ASSUMED_ARMED and (
        LabLabel.ASSUMES_ARMING not in job.context.labels
    ):
        raise ValueError("BACKTEST assumed arming retains its required result label")
    if case.execution.dispatch_key.intent_id != intent.intent_id:
        raise ValueError("recorded dispatch belongs to the original intent identity")
    return AddressedCase(
        row.event_key,
        KernelOperands(
            intent=intent,
            inputs=original.inputs,
            limits=original.limits,
            state=original.pre_state,
            derived=original.derived.restore(),
            policy=case.context.evaluation_policy(),
            aggregate=case.context.payload.aggregate_context(),
            execution=case.execution,
            fill=case.fill,
            deadline_mono_ns=row.deadline_mono_ns,
            statistics=case.statistics,
            observation=case.observation,
        ),
    )


def produce_recorded_intent(
    case: RecordedRiskCase, *, plan: AdmittedPlan, decision: Decision, event: AggTradePrint
) -> TradeIntent:
    """Call the real P10 producer with its original registry/FIRE/financial operands."""
    producer = case.producer
    if producer is None:
        raise ValueError("actual recorded P10 producer operands are missing")
    policy = case.context.evaluation_policy()
    guard = policy.guard
    if (
        guard is None
        or guard.registered_authorities.get(producer.authority.reference)
        != producer.authority.registered
        or producer.inputs.now_utc_ns != event.available_ns
        or producer.inputs.fire_ref_price != event.price
        or producer.inputs.adapt_set_id != decision.adapt_set_id
        or producer.ids.occurrence != case.recording.occurrence
    ):
        raise ValueError(
            "P10 operands retain the actual registered guard, FIRE price, time and occurrence"
        )
    result = intent_of_plan(plan, producer.authority, producer.inputs, producer.ids)
    if result != case.context.payload.decision.intent:
        raise ValueError("P10's actual output must match this original recorded decision context")
    if result.fast_budget != policy.fast:
        raise ValueError("P10's actual authority budget retains its original risk-budget operands")
    return result


def execute_recorded_job(value: ValidatedRecordedJob, runner: BacktestRunner) -> RecordedExecution:
    """Replay plans, bind recorded intents and execute the real production kernels."""
    if type(runner) is not BacktestRunner or runner.job != value.recording.job:
        raise ValueError("recorded execution retains the exact admitted BACKTEST runner/job")
    if (runner.finance is None and value.finance is not None) or (
        runner.finance is not None and runner.finance.original != value.finance
    ):
        raise ValueError("recorded execution retains its exact original financial input")
    recorded = runner.replay_recorded_plans(value.plans, value.triggers, value.contexts)
    try:
        replay = _execute_recorded(value, runner, recorded)
    except (RunnerDeadlineError, RunnerCancelledError) as error:
        raise type(error)(error.completed, recorded, finance=error.finance) from error
    except RunnerExecutionError as error:
        raise RunnerExecutionError(
            error.completed, recorded, error.cause, finance=error.finance
        ) from error.cause
    except Exception as error:
        raise RunnerExecutionError((), recorded, error) from error
    if value.cases and all(case.producer is not None for case in value.cases):
        replay = replace(
            replay,
            remaining_bindings=tuple(
                binding
                for binding in replay.remaining_bindings
                if binding is not RunnerBinding.PLAN_TO_INTENT
            ),
        )
    return RecordedExecution(recorded, replay)


def _execute_recorded(
    value: ValidatedRecordedJob, runner: BacktestRunner, recorded: RecordedPlanReplay
) -> ReplayResult:
    runner.checkpoint(recorded=recorded)
    plans = {plan.plan_id: plan for plan in value.plans}
    triggers = {
        event.seq: (event, row.source_key)
        for event, row in zip(value.triggers, value.recording.triggers, strict=True)
    }
    events: dict[OrderKey, ReplayEvent] = {}
    for stream in value.streams:
        for event in stream:
            runner.checkpoint(recorded=recorded)
            events[event_order_key(event)] = event
    fires: dict[tuple[str, int, int], Decision] = {}
    occurrences: dict[str, int] = {}
    for decision in recorded.decisions:
        runner.checkpoint(recorded=recorded)
        if decision.kind is DecisionKind.FIRE:
            occurrence = occurrences.get(decision.plan_id, 0) + 1
            occurrences[decision.plan_id] = occurrence
            fires[(decision.plan_id, decision.seq, occurrence)] = decision
    cases: list[AddressedCase] = []
    for case in value.cases:
        runner.checkpoint(recorded=recorded)
        row = case.recording
        selected = fires.pop((row.plan_id, row.fire_seq, row.occurrence), None)
        selected_event = events.get(row.event_key)
        if selected is None or selected_event is None:
            raise ValueError("recorded risk case has no actual FIRE or original tape event")
        trigger, source_key = triggers[selected.seq]
        cases.append(
            bind_recorded_case(
                case,
                plan=plans[row.plan_id],
                decision=selected,
                occurrence=row.occurrence,
                trigger=trigger,
                source_key=source_key,
                event=selected_event,
                job=runner.job,
            )
        )
    if fires:
        raise ValueError("each actual recorded FIRE has its original risk case")
    runner.checkpoint(recorded=recorded)
    return run_bound_kernels(runner, value.streams, tuple(cases))


def run_bound_kernels(
    runner: BacktestRunner,
    streams: Sequence[Iterable[ReplayEvent]],
    cases: tuple[AddressedCase, ...],
) -> ReplayResult:
    """Execute real available kernels; keep missing runtime facts visible to Core."""
    if type(runner) is not BacktestRunner:
        raise TypeError("kernel job execution requires its exact BACKTEST runner")
    return runner.replay(streams, cases)
