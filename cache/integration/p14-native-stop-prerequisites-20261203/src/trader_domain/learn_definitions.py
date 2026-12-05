"""Full research parameter selections over original registered code definitions (L0).

The caller supplies actual version identity, classification, provenance and Core
UTC. A selected RuleVersion is research DATA; the original single registration,
gate and activation owners decide whether it can ever become effective.
"""

from typing import Literal

from trader_domain.canonical_json import content_id
from trader_domain.lab_vocab import Nanoseconds, Ref
from trader_domain.learn_adapt import (
    AdaptationSet,
    AdaptId,
    ParamValue,
    RuleId,
    RuleVersion,
    VersionLabel,
    build_parameter_rule_version,
    rule_version_updates,
)
from trader_domain.learn_vocab import ReasonCode
from trader_domain.risk_records import content_hash
from trader_domain.source_document import RegistrationSource
from trader_domain.strategy_definition import CodeRuleDefinition


def select_research_rule_version(  # noqa: PLR0913 -- Original version identity, definition, selection and provenance are independent inputs.
    *,
    rule_version_id: RuleId,
    version_label: VersionLabel,
    change_class: Literal["MAJOR", "MINOR"],
    parent: RuleVersion,
    original_definition: CodeRuleDefinition,
    parameters: tuple[ParamValue, ...],
    release_id: Ref,
    created_utc_ns: Nanoseconds,
    evidence_refs: tuple[Ref, ...],
    change_reason: ReasonCode,
    change_refs: tuple[Ref, ...],
    created_by_ref: Ref,
) -> RuleVersion:
    """Select the complete registered numeric vector plus its original categorical n.

    Research can examine multiple coordinates and valid grid points beyond a
    single effective parameter change. The original effective-change path keeps
    its one-step, relative-size and frequency limits independently.
    """
    if (
        original_definition.rule_version_id != parent.rule_version_id
        or original_definition.lineage_id != parent.lineage_id
        or original_definition.change_class != parent.change_class
        or original_definition.param_values != parent.params
        or any(
            getattr(original_definition, name) != getattr(parent, name)
            for name in (
                "objective_ref",
                "setup_ref",
                "universe_ref",
                "hypothesis_ref",
                "risk_plan_ref",
                "invalidation_ref",
            )
        )
    ):
        raise ValueError("research definition retains its actual parent version and semantics")
    if parent.spec_hash != content_hash(original_definition.param_specs):
        raise ValueError("research selection retains the original registered parameter specs")
    if tuple(value.name for value in parameters) != tuple(
        value.name for value in original_definition.param_values
    ):
        raise ValueError(
            "research selection supplies every original parameter once in sorted order"
        )
    selected = {value.name: value.value for value in parameters}
    if selected["n"] not in original_definition.n_choices:
        raise ValueError("research n is one of the original categorical choices")
    if any(not spec.contains(selected[spec.name]) for spec in original_definition.param_specs):
        raise ValueError("research values satisfy the actual registered bounds and grid")
    return build_parameter_rule_version(
        rule_version_id=rule_version_id,
        version_label=version_label,
        change_class=change_class,
        parent=parent,
        parameters=parameters,
        release_id=release_id,
        created_utc_ns=created_utc_ns,
        evidence_refs=evidence_refs,
        change_reason=change_reason,
        change_refs=change_refs,
        created_by_ref=created_by_ref,
    )


def research_rule_version_id(
    *,
    source: RegistrationSource,
    parent: RuleVersion,
    parameters: tuple[ParamValue, ...],
    study_id: Ref,
    candidate_id: Ref,
) -> RuleId:
    """Name a research selection from its original pre-issue source and full vector.

    The original owner recovers an existing registration receipt before issuing
    a version. Current clocks, version labels and class decisions are outside
    this identity; the original source must precede the new RuleVersion.
    """
    if tuple(value.name for value in parameters) != tuple(value.name for value in parent.params):
        raise ValueError("research identity requires the full original parameter order")
    return content_id(
        "rv_",
        {
            "format": "LAB_RESEARCH_RULE_V1",
            "source_ref": source.ref,
            "source_sha256": source.sha256,
            "parent_rule_version_id": parent.rule_version_id,
            "param_specs_sha256": parent.spec_hash,
            "parameters": tuple(value.model_dump() for value in parameters),
            "study_id": study_id,
            "candidate_id": candidate_id,
        },
    )


def select_research_adaptation(
    parent_manifest: AdaptationSet,
    parent_version: RuleVersion,
    selected_version: RuleVersion,
    *,
    adapt_set_id: AdaptId,
    release_id: Ref,
    created_utc_ns: Nanoseconds,
) -> AdaptationSet:
    """Construct one research manifest from the original version-update algorithm.

    Status quo uses the caller's recovered original manifest. A new research
    candidate carries no activation, installed current pointer or effect record.
    """
    if (
        selected_version.parent_rule_version_id != parent_version.rule_version_id
        or selected_version.lineage_id != parent_version.lineage_id
    ):
        raise ValueError("research adaptation retains its actual parent version and lineage")
    values = dict(parent_manifest)
    values.update(
        rule_version_updates(
            parent_manifest,
            parent_version.lineage_id,
            parent_version.rule_version_id,
            selected_version.rule_version_id,
        )
    )
    values.update(
        adapt_set_id=adapt_set_id,
        parent_ads_id=parent_manifest.adapt_set_id,
        release_id=release_id,
        created_utc_ns=created_utc_ns,
    )
    return AdaptationSet.model_validate(values)


def research_adaptation_id(
    *,
    source: RegistrationSource,
    parent_manifest: AdaptationSet,
    parent_version: RuleVersion,
    selected_version: RuleVersion,
    study_id: Ref,
    candidate_id: Ref,
) -> AdaptId:
    """Name research adaptation DATA from the original pre-issue input and native IDs."""
    return content_id(
        "ads_",
        {
            "format": "LAB_RESEARCH_ADAPT_V1",
            "source_ref": source.ref,
            "source_sha256": source.sha256,
            "parent_adapt_set_id": parent_manifest.adapt_set_id,
            "parent_rule_version_id": parent_version.rule_version_id,
            "rule_version_id": selected_version.rule_version_id,
            "study_id": study_id,
            "candidate_id": candidate_id,
        },
    )
