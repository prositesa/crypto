"""Bind selected crp1 detection thresholds to the existing pure SurgeDetector parameters.

P10 PLAN1720-1721 pins k_det (4,10,1,6,TIGHTEN) and m_det (3,10,1,5,TIGHTEN).
The caller supplies a selected version and its matching plan. This adapter neither selects
or activates a version nor changes a shared scout detector's configuration.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Final

from trader_domain.learn_adapt import ParamSpec, RuleVersion
from trader_domain.learn_vocab import Direction
from trader_domain.plan_vocab import PlanSpec
from trader_domain.surge import DEFAULT_K_ALARM, DEFAULT_M_ALARM, SurgeParams

K_DET: Final = "k_det"
M_DET: Final = "m_det"


def surge_specs(
    *, k_det_frequency_proxy: bool, m_det_frequency_proxy: bool
) -> tuple[ParamSpec, ParamSpec]:
    """The approved registrations, with both frequency-proxy declarations explicit."""
    return (
        ParamSpec(
            name=K_DET,
            lo=Decimal(4),
            hi=Decimal(10),
            grid_step=Decimal(1),
            default=DEFAULT_K_ALARM,
            direction_when_raised=Direction.TIGHTEN,
            frequency_proxy=k_det_frequency_proxy,
        ),
        ParamSpec(
            name=M_DET,
            lo=Decimal(3),
            hi=Decimal(10),
            grid_step=Decimal(1),
            default=DEFAULT_M_ALARM,
            direction_when_raised=Direction.TIGHTEN,
            frequency_proxy=m_det_frequency_proxy,
        ),
    )


def bind_surge_params(
    plan: PlanSpec,
    params: SurgeParams,
    version: RuleVersion,
    *,
    specs: tuple[ParamSpec, ...],
) -> SurgeParams:
    """Bind only the two alarm thresholds for this exact plan version and lineage.

    Missing values do not fall back to detector defaults. Record qualification, move
    boundaries and the caller's clocks remain independent of these alarm thresholds.
    """
    if plan.rv != version.rule_version_id or plan.lineage_id != version.lineage_id:
        raise ValueError("plan must name the supplied rule version and lineage")
    names = tuple(spec.name for spec in specs)
    if len(set(names)) != len(names):
        raise ValueError("registered parameter specifications have distinct names")
    registered = {spec.name: spec for spec in specs}
    if K_DET not in registered or M_DET not in registered:
        raise ValueError("surge thresholds need their registered ParamSpecs")
    expected = surge_specs(
        k_det_frequency_proxy=registered[K_DET].frequency_proxy,
        m_det_frequency_proxy=registered[M_DET].frequency_proxy,
    )
    if any(registered[spec.name] != spec for spec in expected):
        raise ValueError("surge thresholds use the approved bounds, grid, default and direction")
    values = {item.name: item.value for item in version.params}
    if K_DET not in values or M_DET not in values:
        raise ValueError("rule version needs explicit k_det and m_det values")
    if any(not spec.contains(values[spec.name]) for spec in expected):
        raise ValueError("surge threshold is outside its registered bounds or grid")
    return replace(params, k_alarm=values[K_DET], m_alarm=values[M_DET])
