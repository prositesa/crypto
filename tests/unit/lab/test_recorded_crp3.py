"""Recorded original CRP3 registration keeps its approved discrete n outside numeric grids.

All inputs are synthetic DATA. The positive control uses actual RuleBook preparation
and the original Crp3RuleSpec constructor; it claims no source authenticity, fresh
strategy registration, successful trigger, financial admission or full backtest.
"""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_recorded_job import decode, packet
from tests.unit.lab.test_rule_prepare import ObservedCoverage
from tests.unit.learn.test_adapt import changed, manifest, version
from tests.unit.trigger.support.plans import spec
from trader.plans.rules import RuleBook
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.learn_adapt import ParamValue
from trader_domain.plan_eval import AdaptCell, CellState, CoverageFacts, PlanContext
from trader_domain.plan_records import RuleRecord, RuleRequest
from trader_domain.plan_vocab import PlanOrigin, plan_record
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.rule_specs import CRP3_LINEAGE, crp3_k_f_spec
from trader_lab.job import RecordedCrp3Binding, RecordedJobInput, RecordedPlanInput, recorded_wire


def recorded_crp3_case() -> tuple[RecordedJobInput, RecordedCrp3Binding]:
    """Original packet + actual original RuleBook record; no risk/FIRE answer is supplied."""
    original, operands = packet()
    registration = crp3_k_f_spec(frequency_proxy=False)
    selected = changed(
        version(),
        lineage_id=CRP3_LINEAGE,
        params=(
            ParamValue(name="k_f", value=Decimal("0.25")),
            ParamValue(name="n", value=Decimal(20)),
        ),
    )
    original_adaptation = manifest()
    adaptation = changed(
        original_adaptation,
        champions=(changed(original_adaptation.champions[0], lineage_id=CRP3_LINEAGE),),
        cells=(
            changed(
                original_adaptation.cells[0],
                cell=changed(original_adaptation.cells[0].cell, lineage_id=CRP3_LINEAGE),
            ),
        ),
    )
    start_ms = original.job.experiment.window.start_ns // NS_PER_MS
    request = RuleRequest(
        origin_id="synthetic-recorded-crp3-origin",
        book=RiskBook.BACKTEST,
        plan=replace(
            spec(
                origin=PlanOrigin.RULE,
                created=start_ms,
                activated=start_ms,
                until=start_ms + Timeframe.H1.milliseconds,
            ),
            lineage_id=CRP3_LINEAGE,
            rv=selected.rule_version_id,
            symbol=operands.intent.reference_symbol,
        ),
        version=selected,
        registrations=(registration,),
        cell=adaptation.cells[0].cell,
        family="CRYPTO",
        cluster="L1",
    )
    book = RuleBook(
        coverage=ObservedCoverage(),
        max_records=1,
        registrations={CRP3_LINEAGE: request.registrations},
    )
    record = book.prepare(request, manifest=adaptation, now_exch_ms=start_ms)
    assert isinstance(record, RuleRecord)
    binding = RecordedCrp3Binding(record=record, timeframe=Timeframe.H1, tick=Decimal("0.01"))
    context = PlanContext(
        cell=AdaptCell(CellState.ON, adaptation.adapt_set_id),
        cost=None,
        coverage=CoverageFacts((), frozenset({CRP3_LINEAGE}), "CRYPTO", "L1"),
    )
    job = changed(
        original.job,
        parameters_sha256=content_hash(selected.params),
        experiment=changed(
            original.job.experiment,
            param_spec_sha256=content_hash(request.registrations),
        ),
    )
    recording = original.model_copy(
        update={
            "job": job,
            "param_specs": request.registrations,
            "parameters": selected.params,
            "plans": (
                RecordedPlanInput(
                    plan_wire=canonical_bytes(plan_record(record.admitted.spec)).decode("ascii"),
                    context_wire=recorded_wire(TypeAdapter(PlanContext), context),
                ),
            ),
            "triggers": (),
            "cases": (),
            "crp3_binding_wire": binding.canonical_bytes().decode("ascii"),
        }
    )
    return recording, binding


def with_rule_parameters(
    recording: RecordedJobInput,
    binding: RecordedCrp3Binding,
    parameters: tuple[ParamValue, ...],
) -> RecordedJobInput:
    """Change ordinary decoded DATA and matching job hash; existing kernels still judge it."""
    selected = changed(binding.record.request.version, params=parameters)
    request = changed(binding.record.request, version=selected)
    record = changed(binding.record, request=request)
    altered = binding.model_copy(update={"record": record})
    return recording.model_copy(
        update={
            "job": changed(recording.job, parameters_sha256=content_hash(parameters)),
            "parameters": parameters,
            "crp3_binding_wire": altered.canonical_bytes().decode("ascii"),
        }
    )


def test_original_discrete_crp3_registration_decodes_without_inventing_an_n_grid() -> None:
    recording, binding = recorded_crp3_case()
    validated = decode(recording)
    assert validated.recording.canonical_bytes() == recording.canonical_bytes()
    assert validated.crp3_binding == binding
    assert validated.crp3_binding.original_rule().lookback == 20
    assert tuple(item.name for item in recording.param_specs) == ("k_f",)
    assert tuple(item.name for item in recording.parameters) == ("k_f", "n")
    assert validated.plans == (binding.record.admitted,)
    assert validated.contexts[validated.plans[0].plan_id].cell.adapt_set_id == (
        binding.record.adapt_set_id
    )
    assert not validated.cases
    assert not validated.triggers
    assert validated.streams


@pytest.mark.parametrize("lookback", [Decimal(15), Decimal("20.5")])
def test_matching_hash_cannot_replace_the_original_discrete_lookback_contract(
    lookback: Decimal,
) -> None:
    recording, binding = recorded_crp3_case()
    parameters = (
        ParamValue(name="k_f", value=Decimal("0.25")),
        ParamValue(name="n", value=lookback),
    )
    with pytest.raises(ValueError, match="n must be one of"):
        decode(with_rule_parameters(recording, binding, parameters))


def test_typed_crp3_binding_does_not_admit_an_unregistered_extra_parameter() -> None:
    recording, binding = recorded_crp3_case()
    parameters = (*recording.parameters, ParamValue(name="surprise", value=Decimal(1)))
    with pytest.raises(ValueError, match="registered specs and values"):
        decode(with_rule_parameters(recording, binding, parameters))


def test_original_record_must_identify_the_actual_decoded_plan() -> None:
    recording, binding = recorded_crp3_case()
    plan = binding.record.admitted.spec
    other = replace(
        plan,
        trigger_all=(replace(plan.trigger_all[0], value=plan.trigger_all[0].value + 1),),
    )
    altered = recording.model_copy(
        update={
            "plans": (
                recording.plans[0].model_copy(
                    update={"plan_wire": canonical_bytes(plan_record(other)).decode("ascii")}
                ),
            ),
        }
    )
    with pytest.raises(ValueError, match="original admitted plan and adaptation context"):
        decode(altered)


def test_legacy_none_keeps_original_canonical_bytes_and_strict_numeric_name_contract() -> None:
    recording, _ = packet()
    assert decode(recording).crp3_binding is None
    plain = loads_strict(recording.canonical_bytes())
    assert isinstance(plain, dict)
    assert "crp3_binding_wire" not in plain
    assert recording.model_copy(update={"crp3_binding_wire": None}).canonical_bytes() == (
        recording.canonical_bytes()
    )
    parameters = (ParamValue(name="n", value=Decimal(20)), *recording.parameters)
    altered = recording.model_copy(
        update={
            "job": changed(recording.job, parameters_sha256=content_hash(parameters)),
            "parameters": parameters,
        }
    )
    with pytest.raises(ValueError, match="registered specs and values"):
        decode(altered)
