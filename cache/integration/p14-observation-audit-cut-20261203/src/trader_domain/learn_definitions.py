"""Full research parameter selections over original registered code definitions (L0).

The caller supplies actual version identity, classification, provenance and Core
UTC. A selected RuleVersion is research DATA; the original single registration,
gate and activation owners decide whether it can ever become effective.
"""

from typing import Literal

from trader_domain.lab_vocab import Nanoseconds, Ref
from trader_domain.learn_adapt import (
    ParamValue,
    RuleId,
    RuleVersion,
    VersionLabel,
    build_parameter_rule_version,
)
from trader_domain.learn_vocab import ReasonCode
from trader_domain.risk_records import content_hash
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
