"""Actual family bytes stay fixed while original selected candidate parameters vary.

Namespaces below are declared synthetic DATA, not actual Core registration receipts.
No ledger, family count, gate, source authentication or strategy ID mint is exercised.
"""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest
from pydantic import ValidationError

from tests.unit.lab import make_job
from tests.unit.lab.test_crp3_plan import composer_case
from tests.unit.lab.test_generated_intent import declared_strategy, family_bytes
from tests.unit.learn.test_adapt import changed
from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_spec import JobSpec
from trader_domain.risk_records import content_hash
from trader_domain.strategy_definition import CodeRuleDefinition
from trader_lab.generate import validate_generated_registration


def candidate_job(definition: CodeRuleDefinition, family: bytes) -> JobSpec:
    original = make_job()
    return changed(
        original,
        parameters_sha256=content_hash(definition.param_values),
        experiment=changed(
            original.experiment,
            rule_spec_sha256=sha256(family).hexdigest(),
            param_spec_sha256=content_hash(definition.param_specs),
        ),
    )


def test_two_original_selected_candidates_share_one_actual_family_without_forging_hashes() -> None:
    baseline = composer_case(warm=False).definition
    family = family_bytes(baseline)
    candidate = changed(
        baseline,
        param_values=tuple(
            changed(value, value=Decimal("0.35")) if value.name == "k_f" else value
            for value in baseline.param_values
        ),
    )
    assert candidate.content_sha256() != baseline.content_sha256()
    assert family_bytes(candidate) != family
    for definition in (baseline, candidate):
        job = candidate_job(definition, family)
        namespace = declared_strategy(job, definition)
        validate_generated_registration(
            job, definition, family_rule_spec=family, strategy=namespace
        )
        assert job.experiment.rule_spec_sha256 == sha256(family).hexdigest()
        assert namespace.definition_sha256 == definition.content_sha256()
        assert job.parameters_sha256 == content_hash(definition.param_values)


def test_new_generated_caller_requires_the_original_complete_baseline_body() -> None:
    definition = composer_case(warm=False).definition
    body = definition.content_record()
    body.pop("param_values")
    family = canonical_bytes(body)
    job = candidate_job(definition, family)
    with pytest.raises(ValueError, match="complete baseline"):
        validate_generated_registration(
            job,
            definition,
            family_rule_spec=family,
            strategy=declared_strategy(job, definition),
        )


@pytest.mark.parametrize("fault", ["code", "spec", "values", "namespace", "source_sha"])
def test_original_family_candidate_and_source_bindings_cannot_be_interchanged(fault: str) -> None:
    definition = composer_case(warm=False).definition
    family = definition.content_bytes()
    job = candidate_job(definition, family)
    namespace = declared_strategy(job, definition)
    if fault == "code":
        definition = changed(
            definition,
            source_pins=(changed(definition.source_pins[0], sha256="b" * 64),),
        )
    elif fault == "spec":
        job = changed(job, experiment=changed(job.experiment, param_spec_sha256="b" * 64))
    elif fault == "values":
        job = changed(job, parameters_sha256="b" * 64)
    elif fault == "namespace":
        namespace = replace(namespace, definition_sha256="b" * 64)
    else:
        namespace = replace(
            namespace, registration=replace(namespace.registration, sha256="b" * 64)
        )
    with pytest.raises(ValueError, match=r"bindings|source and content"):
        validate_generated_registration(
            job, definition, family_rule_spec=family, strategy=namespace
        )


def test_opaque_or_changed_family_body_is_not_guessed_from_a_candidate() -> None:
    definition = composer_case(warm=False).definition
    opaque = canonical_bytes({"kind": "OTHER_OPAQUE_RULE", "source": "synthetic"})
    job = candidate_job(definition, opaque)
    with pytest.raises(ValueError, match="bindings"):
        validate_generated_registration(
            job,
            definition,
            family_rule_spec=opaque,
            strategy=declared_strategy(job, definition),
        )


@pytest.mark.parametrize("values", ["opaque", [], [{"name": "k_f", "value": "0.35"}]])
def test_supplied_baseline_values_use_original_complete_registered_parameter_codec(
    values: object,
) -> None:
    definition = composer_case(warm=False).definition
    body = definition.content_record()
    body["param_values"] = values
    family = canonical_bytes(body)
    job = candidate_job(definition, family)
    with pytest.raises(ValidationError):
        validate_generated_registration(
            job,
            definition,
            family_rule_spec=family,
            strategy=declared_strategy(job, definition),
        )
