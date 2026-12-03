"""Original recorded-input composition, with synthetic producer evidence only.

No fixture claims measured source/code/model provenance or a completed backtest.
The controls exercise actual input bindings and the production plan/risk kernels.
"""

import hashlib
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE, sample, shell
from tests.unit.risk.support import make_intent
from tests.unit.trigger.support.plans import cross_up, spec
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile, UniverseRecord
from trader_domain.exec_plan import PlanFacts
from trader_domain.guard_wire import AuthorityKind as RegisteredKind
from trader_domain.guard_wire import AuthoritySide, GuardFacts, RegisteredAuthority
from trader_domain.learn_adapt import ParamSpec, ParamValue
from trader_domain.learn_vocab import Direction
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CostFacts,
    CoverageFacts,
    DecisionKind,
    GuardName,
    GuardUpdate,
    LastTrade,
    PlanContext,
    intent_of_plan,
    run_plans,
)
from trader_domain.plan_intent import (
    PLAN_ECONOMIC_FIELDS,
    PlanAuthority,
    PlanIntentIds,
    PlanIntentSeed,
)
from trader_domain.plan_vocab import AdmittedPlan, admit_plan, plan_record
from trader_domain.replay_events import event_order_key
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import AuthorityKind, RiskBook, TimeInForce
from trader_domain.risk_records import GENESIS_HASH, content_hash
from trader_domain.risk_replay import DecisionContextV2
from trader_lab.job import (
    RecordedJobInput,
    RecordedPlanInput,
    RecordedRiskInput,
    RecordedTriggerInput,
    ValidatedRecordedJob,
    decode_recorded_job,
    execute_recorded_job,
    recorded_wire,
)
from trader_lab.runner import KernelOperands, RunnerBinding

D = Decimal


def packet() -> tuple[RecordedJobInput, KernelOperands]:
    job, original_event, operands = sample()
    now = original_event.available_ns // NS_PER_MS
    plan = admit_plan(
        replace(
            spec(
                (cross_up(str(original_event.price - D("0.5"))),),
                created=now - 3,
                activated=now - 3,
                until=now + 600_000,
            ),
            symbol=operands.intent.reference_symbol,
        )
    )
    assert isinstance(plan, AdmittedPlan)
    template = make_intent()
    guards = (
        ("GLOBAL", GuardName.DATA_OK),
        (plan.spec.symbol, GuardName.DATA_OK),
        (plan.spec.symbol, GuardName.EXEC_OK),
        (plan.spec.symbol, GuardName.FLAT),
        (plan.spec.symbol, GuardName.LIQ_OK),
        (plan.spec.symbol, GuardName.TF_OK),
    )
    guard_events = tuple(
        GuardUpdate(seq, now - 2, now - 2, symbol, guard, holds=True)
        for seq, (symbol, guard) in enumerate(guards)
    )
    guard_rows = tuple(
        RecordedTriggerInput(
            kind="GuardUpdate",
            event_wire=recorded_wire(
                TypeAdapter(GuardUpdate),
                guard,
            ),
            source_key=None,
        )
        for guard in guard_events
    )
    previous = original_event.model_copy(
        update={
            "seq": len(guards),
            "price": original_event.price - 1,
            "exchange_ns": original_event.exchange_ns - NS_PER_MS,
            "available_ns": original_event.available_ns - NS_PER_MS,
            "trade_id": "original-previous-print",
        }
    )
    event = original_event.model_copy(update={"seq": len(guards) + 1})
    trade_events = tuple(
        LastTrade(
            row.seq,
            row.exchange_ns // NS_PER_MS,
            row.available_ns // NS_PER_MS,
            plan.spec.symbol,
            row.price,
        )
        for row in (previous, event)
    )
    trade_rows = tuple(
        RecordedTriggerInput(
            kind="LastTrade",
            event_wire=recorded_wire(
                TypeAdapter(LastTrade),
                trade,
            ),
            source_key=event_order_key(row),
        )
        for row, trade in zip((previous, event), trade_events, strict=True)
    )
    plan_context = PlanContext(
        AdaptCell(CellState.ON, "ads_01JC0000000000000000000000"),
        CostFacts(D(1), D(0), D(1)),
        CoverageFacts((), frozenset(), "CRYPTO", "NONE"),
    )
    decisions = run_plans((plan,), (*guard_events, *trade_events), {plan.plan_id: plan_context})
    assert tuple((row.kind, row.seq) for row in decisions) == ((DecisionKind.FIRE, event.seq),)
    assert template.authority_scope is not None
    assert template.decision_id is not None
    authority = PlanAuthority(
        reference=template.decision_id,
        registered=RegisteredAuthority(
            kind=RegisteredKind.PLAN,
            symbols=(plan.spec.symbol,),
            families=(),
            excluded_symbols=(),
            exclude_venues=(),
            sides=(AuthoritySide.LONG,),
            size_factor=D(1),
            valid_until_utc_ns=plan.spec.valid_until_ms * NS_PER_MS,
        ),
        scope=template.authority_scope,
        coverage=None,
    )
    policy = operands.policy
    assert policy is not None
    guard = policy.guard
    assert isinstance(guard, GuardFacts)
    economics = {
        key: value
        for key, value in operands.intent.model_dump(mode="json").items()
        if key in PLAN_ECONOMIC_FIELDS
    }
    economics["time_in_force"] = TimeInForce.GTX
    seed = PlanIntentSeed(
        book=RiskBook.BACKTEST,
        instrument=event.key,
        authority_kind=AuthorityKind.PLAN,
        economics=economics,
        now_utc_ns=event.available_ns,
        fire_ref_price=event.price,
        adapt_set_id=decisions[0].adapt_set_id,
        authority_margin_ns=policy.authority_margin_ns,
    )
    # New declared capture at this actual FIRE, never a retimed saved intent.
    intent = intent_of_plan(
        plan,
        authority,
        seed,
        PlanIntentIds(
            strategy_version_id=template.strategy_version_id,
            decision_id=template.decision_id,
            opportunity_id=template.opportunity_id,
            occurrence=1,
        ),
    )
    execution = replace(
        operands.execution,
        dispatch_key=replace(operands.execution.dispatch_key, intent_id=intent.intent_id),
    )
    operands = replace(operands, intent=intent, execution=execution)
    assert operands.limits is not None
    assert operands.state is not None
    assert operands.derived is not None
    context = DecisionContextV2.capture(
        intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        policy,
        original_ceiling=policy.ceiling,
        original_guard=guard,
        expected_answer=decide(
            intent,
            operands.inputs,
            operands.limits,
            operands.state,
            operands.derived,
            policy,
        ),
        release_sha256=content_hash("synthetic original release reference"),
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=event.available_ns,
    )
    wires = tuple(row.canonical_bytes().decode("ascii") for row in (previous, event))
    raw = b"".join(wire.encode("ascii") + b"\n" for wire in wires)
    start, end = job.experiment.window.start_ns, job.experiment.window.end_ns
    manifest = DataManifest(
        epochs=(
            InstrumentEpoch(
                key=event.key,
                family=event.family,
                epoch_id=event.epoch_id,
                listed_from_ns=start,
                listed_to_ns=end,
                contract_multiplier=D(1),
                source_ref="synthetic instruments",
                source_sha256=content_hash("instruments"),
            ),
        ),
        files=(
            ManifestFile(
                name="recorded/events.ndjson",
                sha256=hashlib.sha256(raw).hexdigest(),
                size_bytes=len(raw),
                epoch_ids=(event.epoch_id,),
                start_ns=start,
                end_ns=end,
            ),
        ),
        universes=(
            UniverseRecord(
                timestamp_ns=start,
                epoch_ids=(event.epoch_id,),
                complete=True,
                source_ref="synthetic universe",
                source_sha256=content_hash("universe"),
            ),
        ),
        labels=(),
    )
    assert intent.sizing is not None
    fraction = D(intent.sizing.value)
    specs = (
        ParamSpec(
            name="risk_fraction",
            lo=fraction,
            hi=fraction,
            grid_step=D(1),
            default=fraction,
            direction_when_raised=Direction.LOOSEN,
            frequency_proxy=False,
        ),
    )
    values = (ParamValue(name="risk_fraction", value=fraction),)
    rule_wire = canonical_bytes({"fixture": "opaque registered producer bytes"}).decode("ascii")
    job = job.model_copy(
        update={
            "parameters_sha256": content_hash(values),
            "experiment": job.experiment.model_copy(
                update={
                    "rule_spec_sha256": hashlib.sha256(rule_wire.encode("ascii")).hexdigest(),
                    "param_spec_sha256": content_hash(specs),
                }
            ),
            "context": job.context.model_copy(
                update={
                    "data_manifest_hash": manifest.data_manifest_hash,
                    "limit_set_hash": operands.limits.content_hash,
                }
            ),
        }
    )
    return RecordedJobInput(
        job=job,
        manifest=manifest,
        models=job.context.models,
        code=job.context.code_version,
        rule_spec_wire=rule_wire,
        param_specs=specs,
        parameters=values,
        plans=(
            RecordedPlanInput(
                plan_wire=canonical_bytes(plan_record(plan.spec)).decode("ascii"),
                context_wire=recorded_wire(TypeAdapter(PlanContext), plan_context),
            ),
        ),
        triggers=(*guard_rows, *trade_rows),
        streams=(wires,),
        cases=(
            RecordedRiskInput(
                plan_id=plan.plan_id,
                fire_seq=event.seq,
                occurrence=1,
                event_key=event_order_key(event),
                context_hash=context.context_hash,
                decision_context_wire=context.to_bytes().decode("ascii"),
                execution_wire=recorded_wire(TypeAdapter(PlanFacts), execution),
                fill_wire=None,
                deadline_mono_ns=PROCESSING_DEADLINE,
            ),
        ),
    ), operands


def decode(value: RecordedJobInput) -> ValidatedRecordedJob:
    raw = value.canonical_bytes()
    return decode_recorded_job(
        raw,
        expected_sha256=hashlib.sha256(raw).hexdigest(),
        expected_job=value.job,
        max_bytes=len(raw),
        max_events=32,
        max_cases=4,
    )


def test_recorded_job_reuses_original_intent_context_and_real_plan_risk_kernels() -> None:
    value, operands = packet()
    validated = decode(value)
    assert validated.cases[0].context.payload.decision.intent == operands.intent
    expected_plans = run_plans(validated.plans, validated.triggers, validated.contexts)
    assert tuple(row.kind for row in expected_plans) == (DecisionKind.FIRE,)
    result = execute_recorded_job(validated, shell(value.job, operands))
    assert result.recorded.decisions == expected_plans
    assert result.replay.cases[0].answer == decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
    )
    assert RunnerBinding.FINANCIAL_UPDATES in result.replay.remaining_bindings
    assert RunnerBinding.PLAN_TO_INTENT in result.replay.remaining_bindings


def test_independent_spool_digest_job_and_allocation_are_real_decoder_inputs() -> None:
    value, _ = packet()
    raw = value.canonical_bytes()
    with pytest.raises(ValueError, match="spool digest"):
        decode_recorded_job(
            raw,
            expected_sha256=content_hash("another original packet"),
            expected_job=value.job,
            max_bytes=len(raw),
            max_events=32,
            max_cases=4,
        )
    with pytest.raises(ValueError, match="exact independent JobSpec"):
        decode_recorded_job(
            raw,
            expected_sha256=hashlib.sha256(raw).hexdigest(),
            expected_job=value.job.model_copy(update={"shard": 1}),
            max_bytes=len(raw),
            max_events=32,
            max_cases=4,
        )
    with pytest.raises(ValueError, match="event/case allocation"):
        decode_recorded_job(
            raw,
            expected_sha256=hashlib.sha256(raw).hexdigest(),
            expected_job=value.job,
            max_bytes=len(raw),
            max_events=1,
            max_cases=4,
        )


def test_original_limits_must_match_registered_s8_values() -> None:
    value, _ = packet()
    altered_job = value.job.model_copy(
        update={
            "context": value.job.context.model_copy(
                update={
                    "limit_set_hash": content_hash("different registered limit set"),
                }
            )
        }
    )
    with pytest.raises(ValueError, match="actual original RiskLimitSet"):
        decode(value.model_copy(update={"job": altered_job}))


def test_original_parameters_require_the_existing_spec_grid_even_with_matching_hashes() -> None:
    value, _ = packet()
    values = (value.parameters[0].model_copy(update={"value": value.parameters[0].value + 1}),)
    altered_job = value.job.model_copy(update={"parameters_sha256": content_hash(values)})
    with pytest.raises(ValueError, match="existing registered grids"):
        decode(value.model_copy(update={"job": altered_job, "parameters": values}))


def test_missing_actual_fire_cannot_bind_a_supplied_original_risk_context() -> None:
    value, operands = packet()
    last = value.triggers[-1]
    event = TypeAdapter(LastTrade).validate_json(last.event_wire, strict=True)
    lowered = replace(event, price=event.price - 2)
    triggers = (
        *value.triggers[:-1],
        last.model_copy(
            update={
                "event_wire": recorded_wire(TypeAdapter(LastTrade), lowered),
            }
        ),
    )
    with pytest.raises(ValueError, match="no actual FIRE"):
        execute_recorded_job(
            decode(value.model_copy(update={"triggers": triggers})), shell(value.job, operands)
        )


def test_fire_requires_its_original_raw_trade_clock_price_and_occurrence() -> None:
    value, operands = packet()
    row = value.cases[0]
    for update in ({"occurrence": 2}, {"event_key": (*row.event_key[:-1], "OTHER")}):
        with pytest.raises(ValueError, match="no actual FIRE or original tape event"):
            execute_recorded_job(
                decode(
                    value.model_copy(
                        update={
                            "cases": (row.model_copy(update=update),),
                        }
                    )
                ),
                shell(value.job, operands),
            )
    last = value.triggers[-1]
    event = TypeAdapter(LastTrade).validate_json(last.event_wire, strict=True)
    altered = last.model_copy(
        update={
            "event_wire": recorded_wire(
                TypeAdapter(LastTrade),
                replace(event, price=event.price + 1),
            )
        }
    )
    with pytest.raises(ValueError, match="clock domains agree"):
        execute_recorded_job(
            decode(
                value.model_copy(
                    update={
                        "triggers": (*value.triggers[:-1], altered),
                    }
                )
            ),
            shell(value.job, operands),
        )
