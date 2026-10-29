"""Fixtures of Phase 10 task OP2 (.cache/p10-design/PLAN.md, OP2): an AI entry of the P4 entry
case under a brain authority that the guard registers, with the user's FAST hard limits and the
book's FAST facts, and the market view's per-side depth facts.

``authorised`` turns ``engine_support.entry_case`` (a BTC long on a 10,000 USD virtual PAPER
account, no other cap near) into an AI ENTER_LONG under a PLAN (budget class NORMAL) or an
ARMING (FAST) authority whose registry row matches every field. The FAST limits are the
proposed defaults of the plan (0.5, 2, 0.005); the facts say no FAST trade is open and none was
lost today. Every number a test checks is stated in the test, never read from the engine.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Final

from tests.unit.risk.engine_support import entry_case, registered_for
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.support import ARMING_ID, DECISION_ID
from trader_domain.risk_inputs import DepthFact, FastBookUse
from trader_domain.risk_intent import BUDGET_CLASS_OF, AuthorityKind, TradeIntent
from trader_domain.risk_limits import FastLimits

D = Decimal
NS_PER_S: Final = 1_000_000_000
DAY_NS: Final = 86_400 * NS_PER_S
VALID_UNTIL: Final = NOW_UTC_NS + 3600 * NS_PER_S
EQUITY: Final = D(10_000)
ONE: Final = D(1)
FAST_LIMITS: Final = FastLimits(
    risk_fraction_of_normal=D("0.5"), max_open_positions=2, daily_loss_fraction=D("0.005")
)
"""The plan's proposed defaults (brain plan AMENDMENT 4; OP2 item 2)."""
PARTIAL_AGE_NS: Final = 1_000_000_000
"""``data.max_age_ms.partial_depth`` (1000 ms, OP2 item 5) in ns."""
REF: Final = {AuthorityKind.PLAN: DECISION_ID, AuthorityKind.ARMING: ARMING_ID}


def fast_limits(**changes: object) -> FastLimits:
    """``FAST_LIMITS`` with ``changes`` (field names without the key prefix), validated."""
    return FastLimits.model_validate({**FAST_LIMITS.model_dump(), **changes})


def fast_use(**changes: object) -> FastBookUse:
    """The book's FAST facts read now: no FAST trade open, nothing lost today, 10,000 USD."""
    fields: dict[str, object] = {
        "open_trades": 0,
        "day_loss_usd": D(0),
        "day_start_equity_usd": EQUITY,
        "as_of_utc_ns": NOW_UTC_NS,
    }
    fields.update(changes)
    return FastBookUse.model_validate(fields)


def authorised(  # noqa: PLR0913 - every OP2 lever of the case is explicit
    kind: AuthorityKind = AuthorityKind.ARMING,
    *,
    value: str = "0.005",
    budget: bool = True,
    registered_factor: Decimal = ONE,
    recorded_factor: str | None = None,
    limits: FastLimits | None = FAST_LIMITS,
    use: FastBookUse | None = None,
    leverage_in_force: int | None = None,
    **intent_changes: object,
) -> FamilyCase:
    """An AI ENTER_LONG of ``entry_case`` asking ``value`` of equity at risk under a ``kind``
    authority registered with ``registered_factor``; ``budget`` records the class Core derives
    (K38), ``recorded_factor`` the intent's own size factor. ``limits`` are the FAST limits of the
    policy and ``use`` the book's FAST facts (default ``fast_use()``); ``leverage_in_force`` the
    guard's read of the symbol's leverage."""
    intent, inputs, limits_set, state, derived, policy = entry_case()
    document = intent.model_dump(mode="json") | {
        "origin": "AI",
        "authority_ref": REF[kind],
        "authority_kind": kind.value,
        "authority_valid_until_utc_ns": VALID_UNTIL,
        "authority_scope": {
            "symbols": [intent.reference_symbol],
            "clusters": [],
            "families": [],
            "excluded_symbols": [],
            "sides": ["LONG"],
        },
        "sizing": {"basis": "RISK_FRACTION", "value": value},
    }
    if budget:
        document["budget_class"] = BUDGET_CLASS_OF[kind].value
    if recorded_factor is not None:
        document["authority_size_factor"] = recorded_factor
    document.update(intent_changes)
    intent = TradeIntent.model_validate(document)
    assert policy.guard is not None
    row = registered_for(intent, size_factor=registered_factor)
    venues = dict(policy.guard.venues)
    if leverage_in_force is not None:
        (venue,) = venues
        venues[venue] = replace(venues[venue], leverage_in_force={intent.symbol: leverage_in_force})
    guard = replace(policy.guard, registered_authorities={REF[kind]: row}, venues=venues)
    policy = replace(policy, guard=guard, fast_limits=limits)
    inputs = inputs.model_copy(update={"fast_use": fast_use() if use is None else use})
    return intent, inputs, limits_set, state, derived, policy


def with_partial_depth(
    case: FamilyCase,
    *,
    ask_usd: Decimal,
    exact: bool = False,
    age_ns: int = 0,
    partial_age_ns: int | None = PARTIAL_AGE_NS,
    keep_sample: bool = False,
) -> FamilyCase:
    """``case`` whose market view reports each side's depth as a ``DepthFact`` (the ask side
    ``ask_usd``, the bid side 1,000,000 USD) read ``age_ns`` ago, without the ``DepthSample``
    unless ``keep_sample``; ``partial_age_ns`` is the gate setting of a lower bound's age."""
    intent, inputs, limits, state, derived, policy = case
    coverage = 50 if exact else 20
    at = inputs.now_utc_ns - age_ns
    (market,) = inputs.markets
    liquidity = market.liquidity.model_copy(
        update={
            "depth": market.liquidity.depth if keep_sample else None,
            "ask_depth": DepthFact(
                value_usd=ask_usd, coverage_bps=coverage, exact=exact, as_of_utc_ns=at
            ),
            "bid_depth": DepthFact(
                value_usd=D(1_000_000), coverage_bps=coverage, exact=exact, as_of_utc_ns=at
            ),
        }
    )
    market = market.model_copy(update={"liquidity": liquidity})
    inputs = inputs.model_copy(update={"markets": (market,)})
    assert policy.gate_policy is not None
    gates = replace(policy.gate_policy, partial_depth_max_age_ns=partial_age_ns)
    return intent, inputs, limits, state, derived, replace(policy, gate_policy=gates)
