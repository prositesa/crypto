"""Pure replayable risk decisions (P4 R9, amendments 8 and 9).

All clocks, closed bars, working limits and guard snapshots are supplied by the caller.
Reductions deliberately precede every statistical, market and guard dependency. Application
reservation/audit/state persistence belongs to R11; this module never performs I/O.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal
from fractions import Fraction
from hashlib import sha256
from math import lcm
from types import MappingProxyType

from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import QuantityUnit
from trader_domain.exchange_models import MarginType, PositionDirection, Side as OrderSide
from trader_domain.guard_wire import CeilingKey, CeilingView, GuardFacts, encode
from trader_domain.risk_book import (
    BookError, BookTerms, CapHeadroom, ExposureKind, RiskScope, ScopeKind, base_equity,
    book_exposures, book_metrics, cap_candidate, cap_headroom, equity_for_sizing,
)
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_ceilings import (
    FenceFormCase, FenceFundingCase, FenceGapCase, FenceHeadroomCase, FenceLeg,
    FenceLeverageCase, FenceRiskCase, fence_form, fence_funding, fence_gap,
    fence_headroom, fence_leverage, fence_risk,
)
from trader_domain.risk_inputs import (
    FundingSample, GuardLeverageBound, HeldPosition, InstrumentRiskSpec, RiskInputs,
    best_bracket_table, venue_binding_code,
)
from trader_domain.risk_intent import (
    IntentAction, IntentEffect, IntentOrigin, LiveStage, OrderKind, RiskBook,
    SizingBasis, TimeInForce, TradeIntent, authority_ref_valid,
)
from trader_domain.risk_limits import RiskLimitSet, RiskMethod
from trader_domain.risk_money import (
    MONEY_QUANTUM, CostTerms, LiquidationEstimate, LiquidationStatus, TickRounding, bracket_for,
    combined_entry, floor_to_step, liquidation_price, loss_per_unit, price_on_tick,
    stop_toward_entry,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_sizing import (
    KellyTerms, add_on_loss_side, day_multiplier, drawdown_multiplier,
    effective_risk_fraction, kelly_cap, kelly_fraction_for, kelly_start,
    liquidation_requirement, notional_to_risk_fraction, reentry_clip, session_multiplier,
    stop_sanity, streak_multiplier, vol_multiplier, kelly_terms, round_trip_cost_fraction,
    stop_distance_fraction,
)
from trader_domain.risk_state import RiskState, StateStatus, TripKind
from trader_domain.risk_stats import (
    AtrEstimate, BarClock, CoinSeries, CvarCandidate, CvarModel, StatsError,
    VolEstimate, VolQuality, clusters, correlation_matrix, fhs_scenarios,
    max_add_under_cvar, stress_move, vol_estimate, wilder_atr, RATIO_QUANTUM,
)
from trader_domain.risk_verdict import (
    ApprovalProvenance, ApprovedOrderIntent, LimitUse, RiskVerdict,
    SettingPrecondition, StopPlan, TakeProfitPlan, VerdictDecision,
)
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, venue_of

_CTX = Context(prec=400)
_ZERO = Decimal(0)
_ONE = Decimal(1)
_BPS = Decimal(10000)


def _down(value: Fraction, quantum: Decimal = MONEY_QUANTUM) -> Decimal:
    count = (value / Fraction(quantum)).__floor__()
    return _CTX.multiply(Decimal(count), quantum)


def _up(value: Fraction, quantum: Decimal = MONEY_QUANTUM) -> Decimal:
    count = (value / Fraction(quantum)).__ceil__()
    return _CTX.multiply(Decimal(count), quantum)


def _sign(side: PositionDirection) -> int:
    return 1 if side is PositionDirection.LONG else -1


@dataclass(frozen=True, slots=True, kw_only=True)
class InstrumentDerived:
    """Quantised statistics of one explicitly named instrument."""

    key: InstrumentKey
    volatility: VolEstimate
    atr: AtrEstimate


@dataclass(frozen=True, slots=True, kw_only=True)
class DerivedInputs:
    instruments: tuple[InstrumentDerived, ...]
    cvar_model: CvarModel
    scenario_set_hash: str
    stress_moves: Mapping[tuple[str, PositionDirection], Decimal] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if len({item.key for item in self.instruments}) != len(self.instruments):
            raise ValueError("derived statistics repeat an instrument")
        if self.scenario_set_hash != self.cvar_model.scenarios.scenario_set_hash:
            raise ValueError("derived scenario hash does not match")
        object.__setattr__(self, "stress_moves", MappingProxyType(dict(self.stress_moves)))

    def instrument(self, key: InstrumentKey) -> InstrumentDerived | None:
        return next((item for item in self.instruments if item.key == key), None)

    @property
    def derived_hash(self) -> str:
        return content_hash({
            "scenario_set_hash": self.scenario_set_hash,
            "method": self.cvar_model.method,
            "matrix_coins": self.cvar_model.matrix.coins,
            "matrix_groups": dict(sorted(self.cvar_model.matrix.groups.items())),
            "matrix_values": [[a, b, value] for (a, b), value
                              in sorted(self.cvar_model.matrix.values.items())],
            "stress_moves": [[coin, side.value, value] for (coin, side), value
                             in sorted(self.stress_moves.items())],
            "instruments": [{"venue": row.key.segment.value, "symbol": row.key.symbol,
                "vol_quality": row.volatility.quality.value,
                "sigma_now": row.volatility.sigma_now, "sigma_ref": row.volatility.sigma_ref,
                "sigma_1h": row.volatility.sigma_1h, "sigma_1d": row.volatility.sigma_1d,
                "sigma_floor": row.volatility.sigma_floor,
                "atr_quality": row.atr.quality.value, "atr": row.atr.atr}
                for row in sorted(self.instruments, key=lambda item: item.key)],
        })


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationPolicy:
    """Explicit composition-root facts; no guessed value can turn an unknown into PASS.

    Non-live callers supply a virtual-account guard snapshot from paper_guard_facts, never
    a live snapshot. gate_codes is R9's explicit R10 seam: empty means gates were checked open.
    """

    method: RiskMethod
    book_terms: BookTerms
    intent_ttl_ns: int
    verdict_max_age_ns: int
    max_guard_age_ns: int
    authority_margin_ns: int
    stop_slippage_bps: Decimal
    entry_slippage_bps: Decimal
    funding_intervals: int
    funding: tuple[FundingSample, ...]
    live_stage: LiveStage
    reference_equity: Decimal | None
    gate_codes: tuple[RiskCode, ...]
    downward_multipliers: tuple[Decimal, ...]
    ceiling: CeilingView | None
    guard: GuardFacts | None
    guard_leverage: GuardLeverageBound | None
    fence_margin: Decimal
    fast: bool
    dry_run: bool
    reservation_id: str | None
    venue_terms: VenueMarginTerms | None
    engine_version: str
    swing_price: Decimal | None = None

    def __post_init__(self) -> None:
        for name in ("intent_ttl_ns", "verdict_max_age_ns", "max_guard_age_ns",
                     "authority_margin_ns", "funding_intervals"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        for value in (self.stop_slippage_bps, self.entry_slippage_bps, self.fence_margin,
                      *self.downward_multipliers):
            if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
                raise ValueError("policy ratios must be finite nonnegative Decimals")
        if self.fence_margin >= 1 or any(value > 1 for value in self.downward_multipliers):
            raise ValueError("fence margin is below one and brakes never exceed one")
        if len({item.key for item in self.funding}) != len(self.funding):
            raise ValueError("funding samples repeat an instrument")
        if self.swing_price is not None and (not self.swing_price.is_finite()
                                             or self.swing_price <= 0):
            raise ValueError("a supplied closed-bar swing is a positive finite price")


def derive_inputs(
    series: tuple[CoinSeries, ...], *, decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]],
    timeframe: Timeframe, clock: BarClock, method: RiskMethod,
) -> DerivedInputs:
    """Stage A: only closed caller-owned bars enter the proven quantised statistics kernels."""
    rows = tuple(InstrumentDerived(key=item.key,
        volatility=vol_estimate(item, clock=clock, method=method),
        atr=wilder_atr(decision_bars.get(item.key, ()), timeframe=timeframe, clock=clock))
        for item in sorted(series, key=lambda item: item.key))
    matrix = correlation_matrix(series, clock=clock, method=method)
    sigmas = {item.coin: row.volatility.sigma_now
              for item, row in zip(sorted(series, key=lambda item: item.key), rows, strict=True)
              if row.volatility.sigma_now is not None}
    scenarios = fhs_scenarios(series, sigmas, clock=clock, method=method)
    moves = {(item.coin, side): stress_move(item, side, clock=clock, method=method)
             for item in series for side in (PositionDirection.LONG, PositionDirection.SHORT)}
    return DerivedInputs(instruments=rows,
        cvar_model=CvarModel(scenarios=scenarios, matrix=matrix, method=method),
        scenario_set_hash=scenarios.scenario_set_hash, stress_moves=moves)


def _held(intent: TradeIntent, inputs: RiskInputs) -> HeldPosition | None:
    account = inputs.account(venue_of(intent.venue))
    if account is None:
        return None
    return next((position for position in account.positions
        if position.key == intent.instrument_key
        and position.trade_ref == intent.trade_ref), None)


def classify_effect(intent: TradeIntent, inputs: RiskInputs) -> IntentEffect:
    """Classify protective changes from held protection alone, without market reads."""
    if intent.action in {IntentAction.REDUCE, IntentAction.CLOSE, IntentAction.CANCEL_ENTRY}:
        return IntentEffect.RISK_REDUCING
    if intent.action is IntentAction.MOVE_PROTECTION:
        held = _held(intent, inputs)
        stop = intent.protection.stop if intent.protection is not None else None
        if held is not None and held.stop_price is not None and stop is not None:
            if _sign(held.direction) * (Fraction(stop.trigger_price) - Fraction(held.stop_price)) >= 0:
                return IntentEffect.RISK_REDUCING
    return IntentEffect.RISK_INCREASING


def reduce_only_valid(intent: TradeIntent, inputs: RiskInputs) -> bool:
    """A cancellation identifies a working entry; closes/reductions can never open or flip."""
    if intent.action is IntentAction.CANCEL_ENTRY:
        account = inputs.account(venue_of(intent.venue))
        return account is not None and any(entry.key == intent.instrument_key
            and entry.client_order_id == intent.target_ref for entry in account.working_entries)
    held = _held(intent, inputs)
    if held is None:
        return False
    if intent.action is IntentAction.CLOSE:
        return held.quantity > 0
    if intent.action is IntentAction.REDUCE:
        return intent.reduce_fraction is not None and 0 < intent.reduce_fraction < 1
    return intent.action is IntentAction.MOVE_PROTECTION and classify_effect(intent, inputs) is IntentEffect.RISK_REDUCING


def _verdict(intent: TradeIntent, inputs: RiskInputs, limits: RiskLimitSet | None, *,
    effect: IntentEffect, codes: tuple[RiskCode, ...], policy: EvaluationPolicy | None,
    derived: DerivedInputs | None = None, **sized: object) -> RiskVerdict:
    fields: dict[str, object] = {"intent_id": intent.intent_id, "book": intent.book,
        "venue": intent.venue, "effect": effect,
        "decision": VerdictDecision.REJECTED if codes else VerdictDecision.APPROVED,
        "reason_codes": catalogue_order(codes), "binding_constraint": None,
        "approved_quantity": None, "approved_notional_usd": None,
        "approved_notional_fraction": None, "effective_leverage": None,
        "margin_type": None, "margin_asset": None, "max_loss_fraction": None,
        "worst_case_loss_r": None, "risk_reward_net": None, "liq_price_estimate": None,
        "liq_distance_fraction": None, "liq_required_fraction": None,
        "cvar_contribution_fraction": None, "utilization": (),
        "limit_set_hash": None if limits is None else limits.content_hash,
        "limit_set_status": None if limits is None else limits.status,
        "valid_until_utc_ns": None, "inputs_hash": content_hash(inputs) if effect is
        IntentEffect.RISK_INCREASING else content_hash({"intent": intent,
            "position": _held(intent, inputs),
            "working_entries": [] if intent.action is not IntentAction.CANCEL_ENTRY else
                [row for account in inputs.accounts for row in account.working_entries
                 if row.key == intent.instrument_key and row.client_order_id == intent.target_ref]}),
        "derived_hash": None if derived is None else derived.derived_hash,
        "engine_version": "p4-r9" if policy is None else policy.engine_version,
        "dry_run": False if policy is None else policy.dry_run, "reservation_id": None}
    fields.update(sized)
    return RiskVerdict.model_validate(fields)


def evaluate(intent: TradeIntent, inputs: RiskInputs, limits: RiskLimitSet | None,
    state: RiskState | None, derived: DerivedInputs | None, policy: EvaluationPolicy | None,
    *, prior: GateAnswer | None = None) -> GateAnswer:
    """Stage B; every entry exception fails closed while reductions need no entry facts."""
    effect = classify_effect(intent, inputs)
    if effect is IntentEffect.RISK_REDUCING:
        codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)
        return GateAnswer(verdict=_verdict(intent, inputs, limits, effect=effect,
            codes=codes, policy=policy), approval=None)
    if prior is not None and prior.verdict.intent_id == intent.intent_id:
        # A duplicate must be the same snapshot and still valid. Dispatch rechecks are
        # never bypassed by an id whose identity deliberately excludes price and size.
        if (state is not None and derived is not None and policy is not None
            and not state.blocks(effect)
            and prior.verdict.inputs_hash == content_hash(inputs)
            and limits is not None and prior.verdict.limit_set_hash == limits.content_hash
            and prior.verdict.valid_until_utc_ns is not None
            and inputs.now_utc_ns < prior.verdict.valid_until_utc_ns):
            from trader_domain.risk_verify import verify_approval  # noqa: PLC0415

            if verify_approval(intent, inputs, limits, state, derived, policy, prior):
                return prior
        return GateAnswer(verdict=_verdict(intent, inputs, limits, effect=effect,
            codes=(RiskCode.DUPLICATE_INTENT,), policy=policy), approval=None)
    try:
        if limits is None or state is None or derived is None or policy is None:
            raise ValueError("an entry requires explicit state, derived inputs and policy")
        return _entry(intent, inputs, limits, state, derived, policy)
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return GateAnswer(verdict=_verdict(intent, inputs, limits, effect=effect,
            codes=(RiskCode.CALC_FAILURE,), policy=policy), approval=None)


def decide(intent: TradeIntent, inputs: RiskInputs, limits: RiskLimitSet | None,
    state: RiskState | None, derived: DerivedInputs | None, policy: EvaluationPolicy | None,
    *, prior: GateAnswer | None = None) -> GateAnswer:
    return evaluate(intent, inputs, limits, state, derived, policy, prior=prior)
