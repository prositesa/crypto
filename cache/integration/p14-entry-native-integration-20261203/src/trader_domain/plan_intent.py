"""Original conditional-plan identity/authority DATA for the closed FIRE reader.

These declarations retain their original namespace and validators. No plan intent
producer, registry lookup, admission or financial effect is installed here.
"""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.arming import Authority
from trader_domain.clock import NS_PER_MS
from trader_domain.guard_wire import RegisteredAuthority
from trader_domain.lab_vocab import LabModel
from trader_domain.plan_vocab import AdmittedPlan
from trader_domain.risk_intent import (
    AuthorityRefText,
    AuthorityScope,
    DecisionRef,
    OpportunityId,
    StrategyVersionId,
)

Nonnegative = Annotated[StrictInt, Field(ge=0)]


class PlanIntentIds(LabModel):
    """Registry identities, never synthesized from rv_ or a wall clock."""

    strategy_version_id: StrategyVersionId
    decision_id: DecisionRef
    opportunity_id: OpportunityId | None
    occurrence: Annotated[StrictInt, Field(ge=0)]


class PlanAuthority(LabModel):
    """A registered lookup result plus the exact intent scope, not proof of its issuer.

    Core must obtain this through its current attested-authority reader. Code
    rules additionally retain the fresh ArmingBook coverage that can only narrow
    the registered grant. Merely constructing this DATA grants no dispatch.
    """

    reference: AuthorityRefText
    registered: RegisteredAuthority
    scope: AuthorityScope
    coverage: Authority | None

    @model_validator(mode="after")
    def _same_scope(self) -> Self:
        row, scope = self.registered, self.scope
        expanded = set(scope.symbols) | {s for c in scope.clusters for s in c.symbols}
        if (
            expanded != set(row.symbols)
            or set(scope.families) != set(row.families)
            or set(scope.excluded_symbols) != set(row.excluded_symbols)
            or {s.value for s in scope.sides} != {s.value for s in row.sides}
            or not row.size_factor.is_finite()
            or not 0 < row.size_factor <= 1
            or type(row.valid_until_utc_ns) is not int
            or row.valid_until_utc_ns < 0
        ):
            raise ValueError("scope/factor/expiry must match the registered authority")
        if self.coverage is not None and (
            self.coverage.arm_id != self.reference
            or self.coverage.valid_until_ms * NS_PER_MS > row.valid_until_utc_ns
            or self.coverage.size_factor > row.size_factor
        ):
            raise ValueError("current coverage may only narrow the registered grant")
        return self

    def not_after(self, plan: AdmittedPlan) -> int:
        until = min(plan.spec.valid_until_ms * NS_PER_MS, self.registered.valid_until_utc_ns)
        if self.coverage is not None:
            until = min(until, self.coverage.valid_until_ms * NS_PER_MS)
        return until

    @property
    def factor(self) -> Decimal:
        if self.coverage is None:
            return self.registered.size_factor
        return min(self.registered.size_factor, self.coverage.size_factor)
