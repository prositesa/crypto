"""Typed operands for the single plan_eval.intent_of_plan producer.

These records retain supplied registry identities and financial templates. They
are not registered authorities, admission answers or executable capabilities.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Annotated, Final, Self, cast

from pydantic import Field, StrictInt, model_validator

from trader_domain.arming import Authority
from trader_domain.clock import NS_PER_MS
from trader_domain.guard_wire import RegisteredAuthority
from trader_domain.lab_vocab import LabModel
from trader_domain.plan_vocab import AdmittedPlan, PlanAction, PlanOrigin
from trader_domain.risk_inputs import authority_admissible
from trader_domain.risk_intent import (
    REGISTERED_KIND,
    AdaptSetId,
    AuthorityKind,
    AuthorityRefText,
    AuthorityScope,
    DecisionRef,
    IntentAction,
    IntentOrigin,
    OpportunityId,
    OrderKind,
    RiskBook,
    StrategyVersionId,
    TimeInForce,
    TradeIntent,
)
from trader_domain.venues import InstrumentKey, venue_of

Nonnegative = Annotated[StrictInt, Field(ge=0)]


class PlanIntentIds(LabModel):
    """Registry identities, never synthesized from rv_ or a wall clock."""

    strategy_version_id: StrategyVersionId
    decision_id: DecisionRef
    opportunity_id: OpportunityId | None
    occurrence: Annotated[StrictInt, Field(ge=0)]


class PlanIntentInputs(LabModel):
    """A validated existing intent supplies every financial/order operand explicitly."""

    template: TradeIntent
    now_utc_ns: Nonnegative
    fire_ref_price: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    adapt_set_id: AdaptSetId
    authority_margin_ns: Nonnegative


PLAN_ECONOMIC_FIELDS: Final = frozenset(
    (
        "order_kind",
        "entry_price",
        "time_in_force",
        "sizing",
        "reduce_fraction",
        "leverage_request",
        "margin_type_pref",
        "protection",
        "invalidation_price",
        "timeframe",
        "raw_confidence",
        "risk_reward",
        "expected_value_r",
        "evidence_refs",
    )
)
"""Original TradeIntent body fields only; its constructor owns their grammar and money codec."""


def _freeze_economic_tree(value: object) -> object:
    """Own supplied containers recursively; original frozen models and money stay atomic."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_economic_tree(item) for key, item in value.items()})
    if isinstance(value, Sequence) and not isinstance(value, str | bytes):
        return tuple(_freeze_economic_tree(item) for item in value)
    if isinstance(value, set | frozenset):
        return tuple(_freeze_economic_tree(item) for item in value)
    return value


def _economic_constructor_tree(value: object) -> object:
    """Materialize fresh ordinary containers for the one original financial decoder."""
    if isinstance(value, Mapping):
        return {key: _economic_constructor_tree(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_economic_constructor_tree(item) for item in value]
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanIntentSeed:
    """Fresh caller economics plus actual Core coordinates, without a manufactured intent.

    ``economics`` uses the existing TradeIntent field names and original decimal
    strings or existing SizingSpec/ProtectionSpec values. No financial value is
    filled in here: missing/invalid fields reach the single TradeIntent constructor.
    Core supplies its actual book, listed instrument and authority kind. These
    DATA do not attest a registry, historical grant or executable permission.
    """

    book: RiskBook
    instrument: InstrumentKey
    authority_kind: AuthorityKind
    economics: Mapping[str, object]
    now_utc_ns: int
    fire_ref_price: Decimal
    adapt_set_id: str
    authority_margin_ns: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value < 0
            for value in (self.now_utc_ns, self.authority_margin_ns)
        ):
            raise ValueError("plan intent times and original margin are nonnegative integers")
        price = cast("object", self.fire_ref_price)
        if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
            raise ValueError("the actual fire reference is a positive finite Decimal")
        if set(self.economics) - PLAN_ECONOMIC_FIELDS:
            raise ValueError("economics cannot supply Core identity, authority or lifecycle fields")
        owned = {key: _freeze_economic_tree(value) for key, value in self.economics.items()}
        object.__setattr__(self, "economics", MappingProxyType(owned))

    def economic_fields(self) -> dict[str, object]:
        """Detached original body values; this performs no financial parsing or defaults."""
        return {key: _economic_constructor_tree(value) for key, value in self.economics.items()}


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


def plan_authority_kind(
    plan: AdmittedPlan, template: TradeIntent | PlanIntentSeed
) -> AuthorityKind:
    """Use the original P4 book admission; never synthesize a lab grant or a kind."""
    kind = template.authority_kind
    if kind is None or not authority_admissible(template.book, kind):
        raise ValueError("authority kind is not admissible in the original book")
    if kind is plan.spec.authority:
        return kind
    if kind is AuthorityKind.LAB_ASSUMED_ARMED and plan.spec.authority is AuthorityKind.ARMING:
        return kind
    raise ValueError("plan and registered authority kind do not match")


def check_plan_intent(
    plan: AdmittedPlan,
    authority: PlanAuthority,
    inputs: PlanIntentInputs | PlanIntentSeed,
    ids: PlanIntentIds,
) -> None:
    """Validate ordinary inputs; no financial or defining-origin attestation."""
    if not isinstance(plan, AdmittedPlan):
        raise TypeError("plan must have original syntax admission")
    spec = plan.spec
    template = inputs.template if isinstance(inputs, PlanIntentInputs) else inputs
    kind = plan_authority_kind(plan, template)
    segment = template.venue if isinstance(template, TradeIntent) else template.instrument.segment
    if (
        spec.action is not PlanAction.ENTRY
        or ids.decision_id != authority.reference
        or authority.registered.kind.value != REGISTERED_KIND[kind]
        or venue_of(segment) in authority.registered.exclude_venues
    ):
        raise ValueError("plan/template/registry identities or authority do not match")
    action = IntentAction.ENTER_LONG if spec.side.value == "LONG" else IntentAction.ENTER_SHORT
    if isinstance(template, TradeIntent) and (
        template.origin is not IntentOrigin.AI
        or template.action is not action
        or template.reference_symbol != spec.symbol
        or template.strategy_version_id != ids.strategy_version_id
        or template.decision_id != ids.decision_id
        or template.opportunity_id != ids.opportunity_id
        or template.authority_ref != authority.reference
        or template.authority_scope != authority.scope
        or template.authority_valid_until_utc_ns != authority.registered.valid_until_utc_ns
    ):
        raise ValueError("plan/template/registry identities or authority do not match")
    if (
        spec.origin in (PlanOrigin.RULE, PlanOrigin.FAST)
        and kind is not AuthorityKind.LAB_ASSUMED_ARMED
        and authority.coverage is None
    ):
        raise ValueError("a code-rule entry needs current ArmingBook coverage")
    if spec.origin is PlanOrigin.BRAIN_PLAN and authority.coverage is not None:
        raise ValueError("a brain plan uses its registered PLAN authority")
    if not spec.activated_at_ms * NS_PER_MS <= inputs.now_utc_ns:
        raise ValueError("plan is not activated")
    if inputs.now_utc_ns >= authority.not_after(plan) - inputs.authority_margin_ns:
        raise ValueError("plan or authority expired inside its original margin")


def check_plan_entry_economics(intent: TradeIntent) -> None:
    """The existing plan-entry stop and post-only requirements, after its one money decoder."""
    if intent.sizing is None or intent.protection is None or intent.protection.stop is None:
        raise ValueError("entry requires its actual sizing and protective stop")
    if intent.order_kind is not OrderKind.LIMIT or intent.time_in_force is not TimeInForce.GTX:
        raise ValueError("this normal plan entry requires the existing post-only template")
