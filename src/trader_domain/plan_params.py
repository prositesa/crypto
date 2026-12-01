"""Bind a selected LE2 rule version's registered kappa to the existing trigger context.

P10 PLAN1756: shared kappa (2, 6, 1, 3, TIGHTEN). This pure adapter does not
select or activate a version, admit a learning candidate, or change a plan's provenance.
The caller supplies the version already selected for that exact plan and lineage.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Final

from trader_domain.learn_adapt import ParamSpec, RuleVersion
from trader_domain.learn_vocab import Direction
from trader_domain.plan_eval import DEFAULT_KAPPA, MAX_KAPPA, MIN_KAPPA, PlanContext
from trader_domain.plan_vocab import PlanSpec

KAPPA: Final = "kappa"


def kappa_spec(*, frequency_proxy: bool) -> ParamSpec:
    """The shared registration; its frequency-proxy declaration is explicit."""
    return ParamSpec(
        name=KAPPA,
        lo=MIN_KAPPA,
        hi=MAX_KAPPA,
        grid_step=Decimal(1),
        default=DEFAULT_KAPPA,
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=frequency_proxy,
    )


def bind_plan_params(
    plan: PlanSpec,
    context: PlanContext,
    version: RuleVersion,
    *,
    specs: tuple[ParamSpec, ...],
) -> PlanContext:
    """Return G8's context for this exact version, retaining every other context field.

    Missing registrations or values never fall back to the evaluator's default. Bounds,
    grid and direction come from the shared registration, and the plan must already name
    this version and lineage. Candidate qualification and activation remain caller-owned.
    """
    if plan.rv != version.rule_version_id or plan.lineage_id != version.lineage_id:
        raise ValueError("plan must name the supplied rule version and lineage")
    names = tuple(spec.name for spec in specs)
    if len(set(names)) != len(names):
        raise ValueError("registered parameter specifications have distinct names")
    spec = next((item for item in specs if item.name == KAPPA), None)
    if spec is None:
        raise ValueError("cost-gate kappa needs its registered ParamSpec")
    if (spec.grid_step, spec.default, spec.direction_when_raised) != (Decimal(1), DEFAULT_KAPPA, Direction.TIGHTEN):
        raise ValueError("cost-gate kappa uses the shared bounds, grid, default and direction")
    value = next((item.value for item in version.params if item.name == KAPPA), None)
    if value is None:
        raise ValueError("rule version needs an explicit kappa value")
    if not spec.contains(value):
        raise ValueError("kappa value is outside its registered bounds or grid")
    return replace(context, params=replace(context.params, kappa=value))
