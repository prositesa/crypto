"""Pure replayable risk decisions (P4 R9, amendments 8 and 9; multi-venue task MV14b).

All clocks, closed bars, working limits and guard snapshots are supplied by the caller.
Reductions deliberately precede every statistical, market and guard dependency. Application
reservation/audit/state persistence belongs to R11; this module never performs I/O.

The aggregate layer (multi-venue plan 4.4 and task MV14; P4 AMENDMENTS 5 and 7): with an
``AggregateContext`` a risk-increasing intent on venue v is judged by two layers and the approved
quantity is the minimum over both. The VENUE layer is the P4 decision on v's own account with
``E_v``. The AGGREGATE layer judges the union of every connected venue: the P4 portfolio caps on
``E_agg`` (the sum of ``E_v`` over the fresh venues, rule MV-0: a stale venue contributes 0 and its
exposure counts in full, its unverifiable stops at ``|N| x s``), the one-bet rule, the manual
lock, his venue switch, the FAST budget across venues, the AGGREGATE state and every venue's
state slot (present and restored) and every stop whose scope covers v (a per-venue trip stops its
own venue only, AMENDMENT 7), and the C26 pause of the other venues on a withdraw permission that
is not known to be OFF, which his one tap clears. Sizing stays on ``E_v`` of
the venue that pays; nothing gives hedge credit across venues. ``LimitUse.binding_scope`` and
``RiskVerdict.binding_scope`` name the layer of the cap (VENUE wins a tie). Without a context
(one connected venue) every answer is the P4 answer byte for byte.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from decimal import Context, Decimal
from fractions import Fraction
from hashlib import sha256
from math import lcm
from types import MappingProxyType

from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    UnderlyingKind,
)
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.exchange_models import Side as OrderSide
from trader_domain.guard_wire import CeilingKey, CeilingView, GuardFacts, encode
from trader_domain.market_models import MAX_INT64, SessionType
from trader_domain.market_quality import entry_gate_open
from trader_domain.paper_config import (
    PaperFeeSelection,
    copy_paper_fee_selection,
    paper_fee_model_record,
)
from trader_domain.risk_aggregate import (
    AggregateError,
    AggregatePolicy,
    CoinHolding,
    FastBudget,
    FastUse,
    aggregate_equity,
    aggregate_exposures,
    aggregate_refusals,
    aggregate_valuation,
    candidate_of,
    refusal_codes,
    settlement_reading,
    venue_standings,
)
from trader_domain.risk_book import (
    POOL_AVAILABLE_KEY,
    BookError,
    BookMetrics,
    BookTerms,
    CapCandidate,
    CapHeadroom,
    Exposure,
    ExposureKind,
    RiskScope,
    ScopeKind,
    base_equity,
    book_exposures,
    book_metrics,
    cap_candidate,
    cap_headroom,
    coin_price_sources,
    coin_prices,
    equity_for_sizing,
    instrument_coin,
)
from trader_domain.risk_ceilings import (
    FenceFormCase,
    FenceFundingCase,
    FenceGapCase,
    FenceHeadroomCase,
    FenceLeg,
    FenceLeverageCase,
    FenceRiskCase,
    PaperNativeGuardFacts,
    fence_form,
    fence_funding,
    fence_gap,
    fence_headroom,
    fence_leverage,
    fence_risk,
    guard_snapshot_hash,
)
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_inputs import (
    BracketSource,
    DepthFact,
    FastBookUse,
    FundingSample,
    GuardLeverageBound,
    GuardOrigin,
    HeldPosition,
    InstrumentRiskSpec,
    LiquidityFacts,
    LiveCapitalAllocation,
    NativeAccountState,
    PaperPoolBalance,
    PoolBalance,
    ReconciliationStatus,
    RiskInputs,
    authority_admissible,
    best_bracket_table,
    liquidity_input_admissible,
    pool_fraction,
    venue_binding_code,
)
from trader_domain.risk_intent import (
    ENTRY_ACTIONS,
    NEW_TRADE_ACTIONS,
    REGISTERED_KIND,
    IntentAction,
    IntentEffect,
    IntentOrigin,
    LiveStage,
    OrderKind,
    RiskBook,
    SizingBasis,
    TimeInForce,
    TradeIntent,
    WorkingType,
    authority_ref_valid,
)
from trader_domain.risk_limits import (
    LIMIT_PREFIX,
    MANUAL_LOCK_SCOPE_KEY,
    FastLimits,
    LockScope,
    RiskLimitSet,
    RiskMethod,
)
from trader_domain.risk_money import (
    MONEY_QUANTUM,
    CostTerms,
    LiquidationEstimate,
    LiquidationStatus,
    TickRounding,
    bracket_for,
    combined_entry,
    floor_to_step,
    liquidation_price,
    loss_per_unit,
    price_on_tick,
    stop_toward_entry,
)
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import JsonObject, content_hash, plain_object
from trader_domain.risk_sizing import (
    add_on_loss_side,
    day_multiplier,
    drawdown_multiplier,
    effective_risk_fraction,
    kelly_fraction_for,
    kelly_start,
    kelly_terms,
    liquidation_requirement,
    notional_to_risk_fraction,
    reentry_clip,
    round_trip_cost_fraction,
    session_multiplier,
    stop_distance_fraction,
    stop_sanity,
    streak_multiplier,
    vol_multiplier,
)
from trader_domain.risk_state import DAY_NS, RiskState, StateStatus, TripKind
from trader_domain.risk_stats import (
    RATIO_QUANTUM,
    AtrEstimate,
    BarClock,
    CoinSeries,
    CvarCandidate,
    CvarModel,
    StatsError,
    VolEstimate,
    VolQuality,
    clusters,
    correlation_matrix,
    cvar_used,
    fhs_scenarios,
    max_add_under_cvar,
    stress_move,
    vol_estimate,
    wilder_atr,
)
from trader_domain.risk_trace import UsedKellyState, UsedRiskMultiplier, UsedRiskTrace
from trader_domain.risk_verdict import (
    ApprovalProvenance,
    ApprovedOrderIntent,
    ApprovedProtectionIntent,
    GateReport,
    LimitUse,
    RiskVerdict,
    SettingPrecondition,
    StopPlan,
    TakeProfitPlan,
    VerdictDecision,
)
from trader_domain.settlement import SettlementLimits, entry_code, quote_is_fresh
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, MarginModel, VenueId, venue_of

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
        return content_hash(
            {
                "scenario_set_hash": self.scenario_set_hash,
                "method": self.cvar_model.method.model_dump(exclude={"ewma_lambda"}),
                "matrix_coins": self.cvar_model.matrix.coins,
                "matrix_groups": dict(sorted(self.cvar_model.matrix.groups.items())),
                "matrix_values": [
                    [a, b, value] for (a, b), value in sorted(self.cvar_model.matrix.values.items())
                ],
                "stress_moves": [
                    [coin, side.value, value]
                    for (coin, side), value in sorted(self.stress_moves.items())
                ],
                "instruments": [
                    {
                        "venue": row.key.segment.value,
                        "symbol": row.key.symbol,
                        "vol_quality": row.volatility.quality.value,
                        "sigma_now": row.volatility.sigma_now,
                        "sigma_ref": row.volatility.sigma_ref,
                        "sigma_1h": row.volatility.sigma_1h,
                        "sigma_1d": row.volatility.sigma_1d,
                        "sigma_floor": row.volatility.sigma_floor,
                        "atr_quality": row.atr.quality.value,
                        "atr": row.atr.atr,
                    }
                    for row in sorted(self.instruments, key=lambda item: item.key)
                ],
            }
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class GatePolicy:
    """Explicit freshness and producer settings; None is unknown, never an open gate."""

    instrument_max_age_ns: int
    depth_snapshot_max_age_ns: int
    operating_max_age_ns: int | None
    fee_max_age_ns: int | None
    bracket_max_age_ns: int | None
    schedule_max_age_ns: int | None
    integrity_enabled: bool
    integrity_max_age_ns: int | None
    partial_depth_max_age_ns: int | None = None
    """``data.max_age_ms.partial_depth`` (Phase 10 task OP2 item 5, 1000 ms) in ns: the oldest a
    lower-bound ``DepthFact`` may be. None (the key not registered) is unknown: a partial depth
    then never counts. Bound into ``canonical`` only when given (the P4 bytes stay)."""

    def __post_init__(self) -> None:
        for name in (
            "instrument_max_age_ns",
            "depth_snapshot_max_age_ns",
            "operating_max_age_ns",
            "fee_max_age_ns",
            "bracket_max_age_ns",
            "schedule_max_age_ns",
            "integrity_max_age_ns",
            "partial_depth_max_age_ns",
        ):
            value = getattr(self, name)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 0
            ):
                raise ValueError(f"{name} must be a nonnegative integer or explicit unknown")
        if any(
            getattr(self, name) is None
            for name in ("instrument_max_age_ns", "depth_snapshot_max_age_ns")
        ):
            raise ValueError("instrument and depth freshness settings are required")
        if not isinstance(self.integrity_enabled, bool):
            raise TypeError("integrity_enabled must be a Boolean")

    def canonical(self) -> dict[str, object]:
        fields: dict[str, object] = {
            "instrument_max_age_ns": self.instrument_max_age_ns,
            "depth_snapshot_max_age_ns": self.depth_snapshot_max_age_ns,
            "operating_max_age_ns": self.operating_max_age_ns,
            "fee_max_age_ns": self.fee_max_age_ns,
            "bracket_max_age_ns": self.bracket_max_age_ns,
            "schedule_max_age_ns": self.schedule_max_age_ns,
            "integrity_enabled": self.integrity_enabled,
            "integrity_max_age_ns": self.integrity_max_age_ns,
        }
        if self.partial_depth_max_age_ns is not None:
            fields["partial_depth_max_age_ns"] = self.partial_depth_max_age_ns
        return fields


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationPolicy:
    """Explicit composition-root facts; no guessed value can turn an unknown into PASS.

    Non-live callers supply a virtual-account guard snapshot from paper_guard_facts, never
    a live snapshot. gate_codes supplies additional closures; raw gates are recomputed.
    ``fast_limits`` are the user's FAST hard limits ``risk.limits.fast.*`` (Phase 10 task OP2;
    held outside the limit set, ``risk_limits``): None is unknown and refuses every FAST-class
    entry; they enter ``policy_hash`` only when given, so every P4 policy hashes as before.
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
    guard: GuardFacts | PaperNativeGuardFacts | None
    guard_leverage: GuardLeverageBound | None
    fence_margin: Decimal
    fast: bool
    dry_run: bool
    reservation_id: str | None
    venue_terms: VenueMarginTerms | None
    engine_version: str
    swing_price: Decimal | None = None
    open_move: Decimal | None = None
    gate_policy: GatePolicy | None = None
    guard_origin: GuardOrigin | None = None
    paper_fee_selection: PaperFeeSelection | None = None
    paper_fee_effective_at_utc_ns: int | None = None
    settlement_limits: SettlementLimits | None = None
    settlement_total_loss_fraction: Decimal | None = None
    fast_limits: FastLimits | None = None
    live_ladder: LiveCapitalAllocation | None = None
    capture_used_risk: bool = False

    @property
    def policy_hash(self) -> str:
        """Bind every explicit policy input without hashing the derived binary EWMA lambda."""
        fields: dict[str, object] = {
            "method": self.method.model_dump(exclude={"ewma_lambda"}),
            "book_terms": {
                "max_account_age_ns": self.book_terms.max_account_age_ns,
                "max_price_age_ns": self.book_terms.max_price_age_ns,
                "stress_moves": [
                    [coin, side.value, value]
                    for (coin, side), value in sorted(self.book_terms.stress_moves.items())
                ],
                "clusters": sorted(tuple(sorted(group)) for group in self.book_terms.clusters),
            },
            "intent_ttl_ns": self.intent_ttl_ns,
            "verdict_max_age_ns": self.verdict_max_age_ns,
            "max_guard_age_ns": self.max_guard_age_ns,
            "authority_margin_ns": self.authority_margin_ns,
            "stop_slippage_bps": self.stop_slippage_bps,
            "entry_slippage_bps": self.entry_slippage_bps,
            "funding_intervals": self.funding_intervals,
            "funding": sorted(self.funding, key=lambda row: row.key),
            "live_stage": self.live_stage.value,
            "reference_equity": self.reference_equity,
            "gate_codes": catalogue_order(self.gate_codes),
            "downward_multipliers": self.downward_multipliers,
            "ceiling_snapshot_hash": None
            if self.ceiling is None
            else sha256(encode(self.ceiling)).hexdigest(),
            "guard_snapshot_hash": None if self.guard is None else guard_snapshot_hash(self.guard),
            "guard_leverage": self.guard_leverage,
            "fence_margin": self.fence_margin,
            "fast": self.fast,
            "dry_run": self.dry_run,
            "reservation_id": self.reservation_id,
            "venue_terms": self.venue_terms,
            "engine_version": self.engine_version,
            "swing_price": self.swing_price,
            "open_move": self.open_move,
            "gate_policy": None if self.gate_policy is None else self.gate_policy.canonical(),
            "guard_origin": self.guard_origin,
        }
        if self.live_ladder is not None:
            fields["live_ladder"] = self.live_ladder
        if self.paper_fee_selection is not None or self.paper_fee_effective_at_utc_ns is not None:
            fields["paper_fee_model"] = paper_fee_model_record(
                _present(self.paper_fee_selection), _present(self.paper_fee_effective_at_utc_ns)
            )
        if self.settlement_limits is not None or self.settlement_total_loss_fraction is not None:
            fields["settlement_limits"] = self.settlement_limits
            fields["settlement_total_loss_fraction"] = self.settlement_total_loss_fraction
        if self.fast_limits is not None:
            fields["fast_limits"] = self.fast_limits
        if self.capture_used_risk:
            fields["capture_used_risk"] = True
        return content_hash(fields)

    def _validate_held_limits(self) -> None:
        if type(self.capture_used_risk) is not bool:
            raise TypeError("used-risk capture selection must be a Boolean")
        if self.fast_limits is not None and type(self.fast_limits) is not FastLimits:
            raise TypeError("the fast limits are the user's FastLimits or unknown")
        if (
            self.settlement_limits is not None
            and type(self.settlement_limits) is not SettlementLimits
        ):
            raise TypeError("settlement limits are the existing exact KR1 limits")
        if self.settlement_total_loss_fraction is not None and (
            not _finite_ratio(self.settlement_total_loss_fraction)
            or not 0 < self.settlement_total_loss_fraction < 1
        ):
            raise ValueError(
                "settlement total-loss fraction is the current native RiskPolicy fraction"
            )

    def __post_init__(self) -> None:
        self._validate_held_limits()
        if (self.paper_fee_selection is None) != (self.paper_fee_effective_at_utc_ns is None):
            raise ValueError(
                "a paper fee model requires its selection and original effect together"
            )
        if self.paper_fee_selection is not None:
            selected = copy_paper_fee_selection(self.paper_fee_selection)
            paper_fee_model_record(selected, _present(self.paper_fee_effective_at_utc_ns))
            if self.gate_policy is not None and self.gate_policy.fee_max_age_ns is not None:
                raise ValueError("a local fee model cannot mix with an observation-age policy")
            object.__setattr__(self, "paper_fee_selection", selected)
        for name in (
            "intent_ttl_ns",
            "verdict_max_age_ns",
            "max_guard_age_ns",
            "authority_margin_ns",
            "funding_intervals",
        ):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        for ratio in (
            self.stop_slippage_bps,
            self.entry_slippage_bps,
            self.fence_margin,
            *self.downward_multipliers,
        ):
            if not _finite_ratio(ratio):
                raise ValueError("policy ratios must be finite nonnegative Decimals")
        if self.fence_margin >= 1 or any(value > 1 for value in self.downward_multipliers):
            raise ValueError("fence margin is below one and brakes never exceed one")
        if len({item.key for item in self.funding}) != len(self.funding):
            raise ValueError("funding samples repeat an instrument")
        if self.swing_price is not None and (
            not self.swing_price.is_finite() or self.swing_price <= 0
        ):
            raise ValueError("a supplied closed-bar swing is a positive finite price")
        if self.open_move is not None and not _finite_ratio(self.open_move):
            raise ValueError("a supplied TradFi reopening move is finite and nonnegative")
        # These unnamed brakes are a commutative multiset. Preserve duplicates and
        # Decimal encodings, with a stable tie break for equal numeric values.
        object.__setattr__(
            self,
            "downward_multipliers",
            tuple(
                sorted(self.downward_multipliers, key=lambda value: (Fraction(value), str(value)))
            ),
        )


_VENUE_INDEX = MappingProxyType({venue: index for index, venue in enumerate(VenueId)})
_VENUE_ONLY_CAPS = frozenset(
    {
        LIMIT_PREFIX + "max_position_notional_fraction",
        LIMIT_PREFIX + "max_position_stress_fraction",
        POOL_AVAILABLE_KEY,
    }
)
"""The caps of one instrument or one margin pool: the venue layer's alone (margin cannot move
between venues), so the AGGREGATE layer judges every other cap of ``cap_headroom``."""
_TRIP_CODES = MappingProxyType(
    {
        TripKind.DAILY_LOSS: RiskCode.LIMIT_DAILY_LOSS,
        TripKind.DRAWDOWN: RiskCode.LIMIT_DRAWDOWN,
        TripKind.LOSS_VELOCITY: RiskCode.LIMIT_LOSS_VELOCITY,
        TripKind.CONSECUTIVE_LOSSES: RiskCode.LIMIT_CONSECUTIVE_LOSSES,
    }
)
_NO_FAST = FastBudget(max_trades=1, daily_loss_fraction=_ONE, day_start_equity_usd=_ZERO, uses=())
"""The budget handed to ``aggregate_refusals`` for an intent that is not a fast entry: that
function reads a budget only for a fast candidate, so this one is never judged."""
_ROUND_THE_CLOCK = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX})
"""The underlyings that trade around the clock (crypto coins and their indexes): the only ones
whose contracts have no trading schedule to wait for (D-17, hardening H3)."""


def _scheduled(spec: InstrumentRiskSpec) -> bool:
    """True when D-17's session gate applies to ``spec``: a TradFi contract, and any contract whose
    underlying is not a crypto coin or index (an equity, a commodity, an unknown underlying). The
    schedule belongs to the underlying (the collector reads it by its session group), so a family
    label that says otherwise never waives it (hardening H3)."""
    return (
        spec.family is ContractFamily.TRADIFI_PERPETUAL
        or spec.underlying_type not in _ROUND_THE_CLOCK
    )


def _fast(intent: TradeIntent, policy: EvaluationPolicy) -> bool:
    """True when the FAST budget covers ``intent``: its composition marks the policy fast (P4 and
    MV14, ``EvaluationPolicy.fast``: the guard's fast latches and headroom, the aggregate FAST
    budget) or its recorded budget class is FAST (Phase 10 task OP2, K38). Only the second also
    draws on the user's FAST hard limits (``_GateRun.fast_budget``, ``_EntryCase._risk_fraction``),
    so a P4 policy decides exactly as before."""
    return policy.fast or intent.fast_budget


def fast_day_loss(use: FastBookUse, now_utc_ns: int) -> Decimal:
    """The realised FAST loss of the UTC day of ``now_utc_ns`` (the engine's only clock, the
    exchange-corrected one): the read's loss when the read is of that day, else zero (a read of
    an earlier day holds no loss of today, so the cap releases at the next UTC day). A read from
    the future is refused before this by its age."""
    return use.day_loss_usd if use.as_of_utc_ns // DAY_NS == now_utc_ns // DAY_NS else _ZERO


def fast_daily_cap(limits: FastLimits, state: RiskState, ceiling: CeilingView) -> Fraction:
    """The FAST daily-loss fraction in force: min(``risk.limits.fast.daily_loss_fraction``, the
    working ``fast`` limit, his ceiling ``FAST_DAILY_LOSS``), the one limit reconciled as the
    normal day's (module ``risk_limits``); never a second fast daily-loss limit.

    Raises:
        TypeError: his ceiling value is not a finite Decimal (the caller refuses CALC_FAILURE).
    """
    his = ceiling.values[CeilingKey.FAST_DAILY_LOSS]
    if type(his) is not Decimal or not his.is_finite():
        raise TypeError("the fast daily-loss ceiling is a finite Decimal")
    return min(Fraction(limits.daily_loss_fraction), Fraction(state.working.fast), Fraction(his))


def _scope_order(scope: RiskScope) -> tuple[int, int]:
    return (0, 0) if scope.venue is None else (1, _VENUE_INDEX[scope.venue])


def _venues_of(values: object, what: str) -> tuple[VenueId, ...]:
    if type(values) is not tuple or any(type(item) is not VenueId for item in values):
        raise TypeError(f"{what} are a tuple of VenueId")
    if len(set(values)) != len(values):
        raise ValueError(f"{what} name each venue once")
    return tuple(sorted(values, key=_VENUE_INDEX.__getitem__))


@dataclass(frozen=True, slots=True, kw_only=True)
class AggregateContext:
    """The AGGREGATE scope of one decision (multi-venue plan 4.4, task MV14b), assembled by the
    collector from every connected venue and bound by the engine to its own book.

    ``policy`` holds the aggregate keys (``risk_aggregate.AggregatePolicy``); ``venues`` are the
    venues the book is connected to (each must have an account in the inputs, else the entry is
    refused NTC.VENUE_STATE_UNKNOWN: what an unread venue holds is unknown); ``states`` are every
    risk-state slot of the book (the AGGREGATE slot and each venue's, the repository's copies);
    ``manual`` are his manual positions and orders on every venue (Phase 5's manual intake marks
    them); ``fast`` is the FAST budget across venues (None: unknown, a fast entry is refused);
    ``pause_cleared`` are the venues whose withdraw-permission event he cleared for the other
    venues with his one tap "the other exchanges are fine" (rule C26; the venue itself stays
    refused while its own facts show the permission). Sets are kept in ``VenueId`` and scope
    order, so the same facts in another order are the same context.

    Raises (on construction):
        TypeError: a field of another type.
        ValueError: no venue, a repeated venue, scope or holding, states of two books, or a
            cleared venue that is not connected.
    """

    policy: AggregatePolicy
    venues: tuple[VenueId, ...]
    states: tuple[RiskState, ...]
    manual: tuple[CoinHolding, ...] = ()
    fast: FastBudget | None = None
    pause_cleared: tuple[VenueId, ...] = ()

    def __post_init__(self) -> None:
        """Check the exact types and keep every set in its canonical order."""
        if type(self.policy) is not AggregatePolicy:
            raise TypeError("the aggregate policy is an AggregatePolicy")
        venues = _venues_of(self.venues, "the connected venues")
        if not venues:
            raise ValueError("an aggregate scope has at least one connected venue")
        states: object = self.states
        if type(states) is not tuple or any(type(item) is not RiskState for item in states):
            raise TypeError("the states are a tuple of RiskState")
        if len({item.scope for item in self.states}) != len(self.states) or (
            len({item.book for item in self.states}) > 1
        ):
            raise ValueError("the states are one slot per scope of one book")
        manual: object = self.manual
        if type(manual) is not tuple or any(type(item) is not CoinHolding for item in manual):
            raise TypeError("his manual trades are a tuple of CoinHolding")
        if len(set(self.manual)) != len(self.manual):
            raise ValueError("a manual holding is listed once")
        if self.fast is not None and type(self.fast) is not FastBudget:
            raise TypeError("the fast budget is a FastBudget or unknown")
        cleared = _venues_of(self.pause_cleared, "the cleared venues")
        if not set(cleared) <= set(venues):
            raise ValueError("only a connected venue is cleared")
        object.__setattr__(self, "venues", venues)
        object.__setattr__(
            self, "states", tuple(sorted(self.states, key=lambda item: _scope_order(item.scope)))
        )
        object.__setattr__(
            self,
            "manual",
            tuple(
                sorted(
                    self.manual,
                    key=lambda item: (_VENUE_INDEX[item.venue], item.key.text, item.coin),
                )
            ),
        )
        object.__setattr__(self, "pause_cleared", cleared)

    def state_of(self, scope: RiskScope) -> RiskState | None:
        """The state slot of ``scope``, or None when the book has none."""
        return next((item for item in self.states if item.scope == scope), None)

    def with_states(self, states: tuple[RiskState, ...]) -> "AggregateContext":
        """This context with ``states`` (the engine binds the repository's own slots)."""
        return replace(self, states=states)

    def to_record(self) -> JsonObject:
        """The plain JSON form of every fact (``from_record`` reads it back exactly, with the
        state slots it names)."""
        fast = self.fast
        return plain_object(
            {
                "policy": self.policy.to_values(),
                "venues": [venue.value for venue in self.venues],
                "states": [item.model_dump() for item in self.states],
                "manual": [[item.key.text, item.coin] for item in self.manual],
                "fast": None
                if fast is None
                else {
                    "max_trades": fast.max_trades,
                    "daily_loss_fraction": fast.daily_loss_fraction,
                    "day_start_equity_usd": fast.day_start_equity_usd,
                    "uses": [
                        [use.venue.value, use.trades, use.day_loss_usd]
                        for use in sorted(fast.uses, key=lambda use: _VENUE_INDEX[use.venue])
                    ],
                },
                "pause_cleared": [venue.value for venue in self.pause_cleared],
            }
        )

    @classmethod
    def from_record(
        cls, record: Mapping[str, object], *, states: tuple[RiskState, ...]
    ) -> "AggregateContext":
        """Read a context back from ``to_record`` (every check runs again). The state slots come
        typed (a stored context keeps them as RiskState models, as it keeps the decision's own
        pre-state: no state is built here) and must be exactly the ones the record names.

        Raises:
            TypeError, ValueError, KeyError: a record that is not of that form, or states that
                are not the record's.
        """
        values = record["policy"]
        venues, named, manual = record["venues"], record["states"], record["manual"]
        fast, cleared = record["fast"], record["pause_cleared"]
        if not (
            isinstance(values, Mapping)
            and isinstance(venues, list)
            and isinstance(named, list)
            and isinstance(manual, list)
            and isinstance(cleared, list)
            and (fast is None or isinstance(fast, Mapping))
        ):
            raise TypeError("an aggregate record has its own form")
        policy = {
            key: LockScope(value) if key == MANUAL_LOCK_SCOPE_KEY else value
            for key, value in values.items()
        }
        budget = None
        if isinstance(fast, Mapping):
            uses = fast["uses"]
            if not isinstance(uses, list):
                raise TypeError("the fast uses are a list")
            budget = FastBudget(
                max_trades=fast["max_trades"],
                daily_loss_fraction=Decimal(fast["daily_loss_fraction"]),
                day_start_equity_usd=Decimal(fast["day_start_equity_usd"]),
                uses=tuple(
                    FastUse(venue=VenueId(row[0]), trades=row[1], day_loss_usd=Decimal(row[2]))
                    for row in uses
                ),
            )
        context = cls(
            policy=AggregatePolicy.from_values(policy),
            venues=tuple(VenueId(item) for item in venues),
            states=states,
            manual=tuple(CoinHolding(InstrumentKey.parse(item[0]), item[1]) for item in manual),
            fast=budget,
            pause_cleared=tuple(VenueId(item) for item in cleared),
        )
        if context.to_record() != plain_object(record):
            raise ValueError("the aggregate record and its state slots differ")
        return context

    @property
    def content_hash(self) -> str:
        """The SHA-256 of ``to_record``: what a verdict's ``policy_hash`` binds of this scope."""
        return content_hash(self.to_record())


def decision_policy_hash(policy: EvaluationPolicy, aggregate: AggregateContext | None) -> str:
    """The ``policy_hash`` a verdict carries: the policy's own hash, or with an aggregate scope
    the hash of the policy hash and the scope's ``content_hash`` together, so a verdict names the
    AGGREGATE facts it was judged on (and one judged without them differs)."""
    if aggregate is None:
        return policy.policy_hash
    return content_hash({"policy_hash": policy.policy_hash, "aggregate": aggregate.content_hash})


def _mapped_stage_a_key(value: InstrumentKey) -> InstrumentKey:
    """Validate an explicit association before equality can erase enum types."""
    if (
        type(value) is not InstrumentKey
        or type(value.segment) is not ContractVenue
        or type(value.symbol) is not str
    ):
        raise ValueError("mapped Stage A keys require their exact native identities")
    return InstrumentKey(value.segment, value.symbol)


def _mapped_stage_a_bars(
    key: InstrumentKey, bars: tuple[Candle, ...], timeframe: Timeframe
) -> None:
    if type(bars) is not tuple or any(
        type(bar) is not Candle or bar.symbol != key.symbol or bar.timeframe is not timeframe
        for bar in bars
    ):
        raise ValueError(
            "mapped decision bars must belong to their actual instrument and timeframe"
        )


def _mapped_stage_a_decisions(
    consumed: set[InstrumentKey],
    decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]],
    timeframe: Timeframe,
) -> None:
    if not isinstance(decision_bars, Mapping):
        raise TypeError("mapped Stage A requires an explicit decision mapping")
    seen: set[InstrumentKey] = set()
    for original_key, bars in decision_bars.items():
        key = _mapped_stage_a_key(original_key)
        if key in seen:
            raise ValueError("mapped decision bars repeat an actual instrument")
        seen.add(key)
        if key in consumed:
            _mapped_stage_a_bars(key, bars, timeframe)


def _mapped_stage_a_references(
    series: tuple[CoinSeries, ...],
    references: Mapping[InstrumentKey, InstrumentKey],
    decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]],
    timeframe: Timeframe,
) -> dict[InstrumentKey, InstrumentKey]:
    """Pure association only; the native collector authenticates the actual coin map."""
    if type(series) is not tuple or type(timeframe) is not Timeframe:
        raise ValueError("mapped Stage A requires original series and an exact timeframe")
    if not isinstance(references, Mapping):
        raise TypeError("mapped Stage A requires an explicit reference mapping")
    original: dict[InstrumentKey, CoinSeries] = {}
    coins: set[str] = set()
    for item in series:
        if type(item) is not CoinSeries:
            raise ValueError("mapped Stage A requires exact original CoinSeries")
        key = _mapped_stage_a_key(item.key)
        if key in original or item.coin in coins:
            raise ValueError("mapped statistics cannot repeat a reference instrument or coin")
        original[key] = item
        coins.add(item.coin)
    copied: dict[InstrumentKey, InstrumentKey] = {}
    for original_target, original_reference in references.items():
        target = _mapped_stage_a_key(original_target)
        reference = _mapped_stage_a_key(original_reference)
        if target in copied:
            raise ValueError("mapped Stage A repeats an actual instrument")
        if reference not in original or (target in original and reference != target):
            raise ValueError("mapped Stage A requires the actual declared reference instrument")
        copied[target] = reference
    _mapped_stage_a_decisions(original.keys() | copied.keys(), decision_bars, timeframe)
    return copied


def derive_inputs(
    series: tuple[CoinSeries, ...],
    *,
    decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]],
    timeframe: Timeframe,
    clock: BarClock,
    method: RiskMethod,
    instrument_references: Mapping[InstrumentKey, InstrumentKey] | None = None,
) -> DerivedInputs:
    """Derive coin statistics once; explicit instruments use their own decision ATR.

    None retains the original reference-only behavior. Explicit associations add
    instrument rows without duplicating a coin's correlation/scenario inputs.
    Volatility is dimensionless; ATR stays in the actual instrument's price units.
    Association values alone grant no native source or coin-map authority.
    """
    references = (
        None
        if instrument_references is None
        else _mapped_stage_a_references(series, instrument_references, decision_bars, timeframe)
    )
    reference_rows = tuple(
        InstrumentDerived(
            key=item.key,
            volatility=vol_estimate(item, clock=clock, method=method),
            atr=wilder_atr(decision_bars.get(item.key, ()), timeframe=timeframe, clock=clock),
        )
        for item in sorted(series, key=lambda item: item.key)
    )
    rows = reference_rows
    if references is not None:
        volatility = {row.key: row.volatility for row in reference_rows}
        added = tuple(
            InstrumentDerived(
                key=target,
                volatility=volatility[reference],
                atr=wilder_atr(decision_bars.get(target, ()), timeframe=timeframe, clock=clock),
            )
            for target, reference in sorted(references.items())
            if target not in volatility
        )
        rows = tuple(sorted((*reference_rows, *added), key=lambda row: row.key))
    matrix = correlation_matrix(series, clock=clock, method=method)
    sigmas = {
        item.coin: row.volatility.sigma_now
        for item, row in zip(sorted(series, key=lambda item: item.key), reference_rows, strict=True)
        if row.volatility.sigma_now is not None
    }
    scenarios = fhs_scenarios(series, sigmas, clock=clock, method=method)
    moves = {
        (item.coin, side): stress_move(item, side, clock=clock, method=method)
        for item in series
        for side in (PositionDirection.LONG, PositionDirection.SHORT)
    }
    return DerivedInputs(
        instruments=rows,
        cvar_model=CvarModel(scenarios=scenarios, matrix=matrix, method=method),
        scenario_set_hash=scenarios.scenario_set_hash,
        stress_moves=moves,
    )


def _held(intent: TradeIntent, inputs: RiskInputs) -> HeldPosition | None:
    account = inputs.account(venue_of(intent.venue))
    if account is None:
        return None
    return next(
        (
            position
            for position in account.positions
            if position.key == intent.instrument_key and position.trade_ref == intent.trade_ref
        ),
        None,
    )


def classify_effect(intent: TradeIntent, inputs: RiskInputs) -> IntentEffect:
    """Classify protective changes from held protection alone, without market reads."""
    if intent.action in {IntentAction.REDUCE, IntentAction.CLOSE, IntentAction.CANCEL_ENTRY}:
        return IntentEffect.RISK_REDUCING
    if intent.action is IntentAction.MOVE_PROTECTION:
        held = _held(intent, inputs)
        stop = intent.protection.stop if intent.protection is not None else None
        if (
            held is not None
            and held.stop_price is not None
            and stop is not None
            and (
                _sign(held.direction) * (Fraction(stop.trigger_price) - Fraction(held.stop_price))
                >= 0
            )
        ):
            return IntentEffect.RISK_REDUCING
    return IntentEffect.RISK_INCREASING


def reduce_only_valid(intent: TradeIntent, inputs: RiskInputs) -> bool:
    """A cancellation identifies a working entry; closes/reductions can never open or flip."""
    if intent.action is IntentAction.CANCEL_ENTRY:
        account = inputs.account(venue_of(intent.venue))
        return account is not None and any(
            entry.key == intent.instrument_key and entry.client_order_id == intent.target_ref
            for entry in account.working_entries
        )
    held = _held(intent, inputs)
    if held is None:
        return False
    if intent.action is IntentAction.CLOSE:
        return held.quantity > 0
    if intent.action is IntentAction.REDUCE:
        return intent.reduce_fraction is not None and 0 < intent.reduce_fraction < 1
    return (
        intent.action is IntentAction.MOVE_PROTECTION
        and classify_effect(intent, inputs) is IntentEffect.RISK_REDUCING
    )


def _verdict(  # noqa: PLR0913 - a verdict of the operands and the AGGREGATE scope (MV14b)
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    *,
    effect: IntentEffect,
    codes: tuple[RiskCode, ...],
    policy: EvaluationPolicy | None,
    derived: DerivedInputs | None = None,
    aggregate: AggregateContext | None = None,
    **sized: object,
) -> RiskVerdict:
    fault_hash = sized.pop("fault_inputs_hash", None)
    if fault_hash is not None:
        _require(bool(codes) and effect is IntentEffect.RISK_INCREASING)
    fields: dict[str, object] = {
        "intent_id": intent.intent_id,
        "book": intent.book,
        "venue": intent.venue,
        "effect": effect,
        "decision": VerdictDecision.REJECTED if codes else VerdictDecision.APPROVED,
        "reason_codes": catalogue_order(codes),
        "binding_constraint": None,
        "approved_quantity": None,
        "approved_notional_usd": None,
        "approved_notional_fraction": None,
        "effective_leverage": None,
        "margin_type": None,
        "margin_asset": None,
        "max_loss_fraction": None,
        "worst_case_loss_r": None,
        "risk_reward_net": None,
        "liq_price_estimate": None,
        "liq_distance_fraction": None,
        "liq_required_fraction": None,
        "cvar_contribution_fraction": None,
        "utilization": (),
        "limit_set_hash": None if limits is None else limits.content_hash,
        "limit_set_status": None if limits is None else limits.status,
        "valid_until_utc_ns": None,
        "inputs_hash": fault_hash
        if fault_hash is not None
        else content_hash(inputs)
        if effect is IntentEffect.RISK_INCREASING
        else content_hash(
            {
                "intent": intent,
                "position": _held(intent, inputs),
                "working_entries": []
                if intent.action is not IntentAction.CANCEL_ENTRY
                else [
                    row
                    for account in inputs.accounts
                    for row in account.working_entries
                    if row.key == intent.instrument_key and row.client_order_id == intent.target_ref
                ],
            }
        ),
        "derived_hash": None if derived is None else derived.derived_hash,
        "policy_hash": decision_policy_hash(policy, aggregate)
        if effect is IntentEffect.RISK_INCREASING and policy is not None
        else None,
        "engine_version": "p4-r9" if policy is None else policy.engine_version,
        "dry_run": False if policy is None else policy.dry_run,
        "reservation_id": None,
    }
    fields.update(sized)
    return RiskVerdict.model_validate(fields)


def evaluate(  # noqa: PLR0913 - the six operands, the prior and the AGGREGATE scope (MV14b)
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
    *,
    prior: GateAnswer | None = None,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    """Stage B; every entry exception fails closed while reductions need no entry facts.

    ``aggregate`` adds the AGGREGATE layer (module docstring): a risk-increasing intent is
    approved only within both layers. A reduction never reads it (INV-20).
    """
    effect = classify_effect(intent, inputs)
    if effect is IntentEffect.RISK_REDUCING:
        codes = () if reduce_only_valid(intent, inputs) else (RiskCode.REDUCE_ONLY_REQUIRED,)
        return GateAnswer(
            verdict=_verdict(intent, inputs, limits, effect=effect, codes=codes, policy=policy),
            approval=None,
        )
    try:
        inputs = inputs.canonical_snapshot()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return _invalid_snapshot_answer(intent, inputs)
    return _evaluate_increasing(
        intent, inputs, limits, state, derived, policy, prior=prior, aggregate=aggregate
    )


def evaluate_minimum(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
    *,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    """Historical ENTER minimum query, always stripped; the original size is no demand.

    Only this distinct query uses the configured hard risk request, retaining all
    ordinary working/Kelly/brake/reentry and pointwise financial constraints.
    It never returns an executable candidate, regardless of supplied policy flags.
    With ``aggregate`` the minimum must also fit the AGGREGATE layer.
    """
    try:
        inputs = inputs.canonical_snapshot()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        answer = _invalid_snapshot_answer(intent, inputs)
    else:
        try:
            policy = None if policy is None else replace(policy, dry_run=True, reservation_id=None)
        except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
            policy = None
        if intent.action not in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}:
            answer = GateAnswer(
                verdict=_verdict(
                    intent,
                    inputs,
                    limits,
                    effect=IntentEffect.RISK_INCREASING,
                    codes=(RiskCode.CALC_FAILURE,),
                    policy=policy,
                    aggregate=aggregate,
                ),
                approval=None,
            )
        else:
            answer = _minimum_increasing(
                intent, inputs, limits, state, derived, policy, aggregate=aggregate
            )
    return GateAnswer(
        verdict=RiskVerdict.model_validate(
            {
                **answer.verdict.model_dump(exclude_computed_fields=True),
                "dry_run": True,
                "reservation_id": None,
            }
        ),
        approval=None,
        protection_approval=None,
    )


def _minimum_increasing(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
    *,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    gates: GateReport | None = None
    try:
        limits, state, policy = _present(limits), _present(state), _present(policy)
        gates = evaluate_gates(intent, inputs, limits, state, policy, aggregate=aggregate)
        codes = (
            gates.codes if not gates.open else _early_codes(intent, inputs, limits, state, policy)
        )
        if codes:
            return GateAnswer(
                verdict=_verdict(
                    intent,
                    inputs,
                    limits,
                    effect=IntentEffect.RISK_INCREASING,
                    codes=codes,
                    policy=policy,
                    derived=derived,
                    aggregate=aggregate,
                    gates=gates,
                ),
                approval=None,
            )
        derived = _present(derived)
        case = _MinimumEntryCase(
            intent, inputs, limits, state, derived, policy, gates, aggregate=aggregate
        )
        return case.answer(case.minimum())
    except (_RefusedError, BookError, StatsError, AggregateError) as error:
        return GateAnswer(
            verdict=_verdict(
                intent,
                inputs,
                limits,
                effect=IntentEffect.RISK_INCREASING,
                codes=(error.code,),
                policy=policy,
                derived=derived,
                aggregate=aggregate,
                gates=gates,
                binding_scope=_refusal_scope(error, aggregate),
            ),
            approval=None,
        )
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return GateAnswer(
            verdict=_verdict(
                intent,
                inputs,
                None,
                effect=IntentEffect.RISK_INCREASING,
                codes=(RiskCode.CALC_FAILURE,),
                policy=None,
                gates=gates,
            ),
            approval=None,
        )


def _evaluate_increasing(  # noqa: PLR0913 - the operands, the prior and the AGGREGATE scope
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
    *,
    prior: GateAnswer | None,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    effect = IntentEffect.RISK_INCREASING
    try:
        limits = _present(limits)
        state = _present(state)
        policy = _present(policy)
        gates = evaluate_gates(intent, inputs, limits, state, policy, aggregate=aggregate)
        if not gates.open:
            return GateAnswer(
                verdict=_verdict(
                    intent,
                    inputs,
                    limits,
                    effect=effect,
                    codes=gates.codes,
                    policy=policy,
                    derived=derived,
                    aggregate=aggregate,
                    gates=gates,
                ),
                approval=None,
            )
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        gates = GateReport(
            codes=(RiskCode.CALC_FAILURE,), notes=("gate policy or dependency: INVALID",)
        )
        return GateAnswer(
            verdict=_verdict(
                intent, inputs, None, effect=effect, codes=gates.codes, policy=None, gates=gates
            ),
            approval=None,
        )
    # A duplicate must be the same snapshot and still valid. Dispatch rechecks are
    # never bypassed by an id whose identity deliberately excludes price and size.
    if (
        prior is not None
        and prior.verdict.intent_id == intent.intent_id
        and derived is not None
        and not state.blocks(effect)
        and prior.verdict.inputs_hash == content_hash(inputs)
        and prior.verdict.limit_set_hash == limits.content_hash
        and prior.verdict.valid_until_utc_ns is not None
        and inputs.now_utc_ns < prior.verdict.valid_until_utc_ns
    ):
        from trader_domain.risk_verify import verify_approval  # noqa: PLC0415

        if verify_approval(
            intent, inputs, limits, state, derived, policy, prior, aggregate=aggregate
        ):
            return prior
    try:
        limits = _present(limits)
        state = _present(state)
        derived = _present(derived)
        policy = _present(policy)
        return _entry(intent, inputs, limits, state, derived, policy, gates, aggregate=aggregate)
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return GateAnswer(
            verdict=_verdict(
                intent,
                inputs,
                None,
                effect=effect,
                codes=(RiskCode.CALC_FAILURE,),
                policy=None,
                gates=gates,
            ),
            approval=None,
        )


def _invalid_snapshot_answer(intent: TradeIntent, inputs: RiskInputs) -> GateAnswer:
    """Reject with a bounded fault identity, never a claim to hash malformed raw facts."""
    now: object = inputs.now_utc_ns
    identity = {
        "kind": "INVALID_RISK_INPUTS",
        "intent_id": intent.intent_id,
        "book": intent.book,
        "created_utc_ns": intent.created_utc_ns,
        "evaluation_utc_ns": now
        if isinstance(now, int) and not isinstance(now, bool) and 0 <= now <= MAX_INT64
        else None,
    }
    gates = GateReport(
        codes=(RiskCode.CALC_FAILURE,),
        notes=("INVALID_RISK_INPUTS: fault identity hash; raw snapshot is invalid",),
    )
    return GateAnswer(
        verdict=_verdict(
            intent,
            inputs,
            None,
            effect=IntentEffect.RISK_INCREASING,
            codes=gates.codes,
            policy=None,
            fault_inputs_hash=content_hash(identity),
            gates=gates,
        ),
        approval=None,
    )


class _GateRun:
    """Pure raw-input gates. Reports are evidence, never a replacement for raw checks."""

    def __init__(
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        state: RiskState,
        policy: EvaluationPolicy,
        aggregate: AggregateContext | None = None,
    ) -> None:
        self.intent, self.inputs, self.limits = intent, inputs, limits
        self.state, self.policy = state, policy
        self.scope = aggregate
        self.settings = _present(policy.gate_policy)
        self.venue = venue_of(intent.venue)
        self.spec = inputs.instrument(intent.instrument_key)
        self.market = inputs.market(intent.instrument_key)
        self.codes = set(policy.gate_codes)
        self.notes: set[str] = set()
        self.keys = {intent.instrument_key} | {
            row.key for account in inputs.accounts for row in account.positions
        }

    def require(self, condition: object, code: RiskCode) -> None:
        if not condition:
            self.codes.add(code)

    def fresh(self, at: int | None, maximum: int | None) -> bool:
        return (
            at is not None and maximum is not None and 0 <= self.inputs.now_utc_ns - at <= maximum
        )

    def model_fees_match(self) -> bool:
        """Historical local-model consistency; native ACTIVE custody is an app obligation."""
        selection = copy_paper_fee_selection(_present(self.policy.paper_fee_selection))
        at = _present(self.policy.paper_fee_effective_at_utc_ns)
        paper_fee_model_record(selection, at)
        return (
            self.settings.fee_max_age_ns is None
            and selection.book is self.intent.book
            and selection.book is self.inputs.book
            and self.inputs.now_utc_ns >= at
            and all(
                row.as_of_utc_ns == at
                and row.maker_rate == selection.maker_rate
                and row.taker_rate == selection.taker_rate
                for row in self.inputs.fees
            )
        )

    def system(self) -> None:
        facts = self.inputs.operating
        self.require(
            self.fresh(facts.as_of_utc_ns, self.settings.operating_max_age_ns),
            RiskCode.CALC_FAILURE,
        )
        for allowed, code in (
            (facts.ai_available is True, RiskCode.AI_UNAVAILABLE),
            (facts.db_ok is True, RiskCode.DB_CORRUPTION),
            (facts.audit_ok is True, RiskCode.AUDIT_UNWRITABLE),
            (facts.malformed_ai_response is False, RiskCode.MALFORMED_AI_RESPONSE),
        ):
            self.require(allowed, code)
        rows = self.inputs.venue_operating
        if self.scope is not None:
            # Rule C26: the pause of the other venues belongs to the AGGREGATE layer, which his
            # one tap clears (aggregate below); this venue's own permission stays refused here.
            rows = tuple(row for row in rows if row.venue_id is self.venue)
        self.require(
            not any(row.withdrawal_permission_detected is True for row in rows),
            RiskCode.WITHDRAWAL_PERMISSION_DETECTED,
        )

    def account(self) -> None:
        account = self.inputs.account(self.venue)
        if account is None:
            self.codes.add(RiskCode.CALC_FAILURE)
            return
        # one-way and single-asset (D-10); on a multi-collateral wallet an ENTRY also needs a
        # wallet that is not unified and a symbol whose PnL currency is USD (Kraken task KR1)
        self.require(
            account.modes_supported(
                self.intent.instrument_key, entry=self.intent.action in ENTRY_ACTIONS
            ),
            RiskCode.ACCOUNT_MODE_UNSUPPORTED,
        )
        self.require(account.modes.trading_locked is False, RiskCode.EXCHANGE_DEGRADED)
        self.require(account.reconciled, RiskCode.RECONCILIATION_PENDING)
        self.require(
            self.fresh(account.as_of_utc_ns, self.policy.book_terms.max_account_age_ns),
            RiskCode.CALC_FAILURE,
        )
        facts = self.inputs.operating_of(self.venue)
        if facts is None:
            self.codes.add(RiskCode.VENUE_STATE_UNKNOWN)
            return
        self.require(
            self.fresh(facts.as_of_utc_ns, self.settings.operating_max_age_ns),
            RiskCode.CALC_FAILURE,
        )
        for allowed, code in (
            (facts.network_down is False, RiskCode.NETWORK_DOWN),
            (facts.exchange_degraded is False, RiskCode.EXCHANGE_DEGRADED),
            (facts.exchange_inconsistent is False, RiskCode.EXCHANGE_INCONSISTENT),
            (facts.clock_usable is True, RiskCode.CLOCK_SKEW),
            (
                facts.withdrawal_permission_detected is False,
                RiskCode.WITHDRAWAL_PERMISSION_DETECTED,
            ),
            (
                not facts.position_unknown(self.intent.instrument_key),
                RiskCode.UNKNOWN_POSITION_STATE,
            ),
        ):
            self.require(allowed, code)
        if facts.reconciliation is not ReconciliationStatus.CLEAN:
            self.codes.add(
                RiskCode.RECONCILIATION_FAILED
                if facts.reconciliation is ReconciliationStatus.FAILED
                else RiskCode.RECONCILIATION_PENDING
            )

    def activation(self) -> None:
        if self.intent.book is not RiskBook.LIVE:
            return
        facts = self.inputs.activation_of(self.venue)
        if (
            facts is None
            or facts.state.value == "UNKNOWN"
            or not self.fresh(facts.as_of_utc_ns, self.settings.operating_max_age_ns)
        ):
            self.codes.add(RiskCode.VENUE_STATE_UNKNOWN)
        else:
            self.require(facts.state.value == "ACTIVE", RiskCode.VENUE_NOT_ACTIVE)

    def mappings(self) -> None:
        keys = (
            self.keys
            | {row.key for row in self.inputs.reservations}
            | {row.key for account in self.inputs.accounts for row in account.working_entries}
        )
        assets = {pool.asset for account in self.inputs.accounts for pool in account.pools}
        prices = coin_price_sources(self.inputs)
        keys.update(
            prices[asset] for asset in assets - {"USDT", "USDC", "USD1", "U"} if asset in prices
        )
        for key in sorted(keys):
            mapping = self.inputs.coin_mapping(key)
            if mapping is None:
                self.codes.add(RiskCode.INSTRUMENT_UNMAPPED)
                continue
            resolved = (
                mapping.match.value == "MATCHED"
                and mapping.coin is not None
                and mapping.multiplier in {Decimal(10**power) for power in range(7)}
                and mapping.reference_symbol is not None
                and self.fresh(mapping.as_of_ms * 1_000_000, self.settings.instrument_max_age_ns)
            )
            spec = self.inputs.instrument(key)
            resolved = (
                resolved
                and spec is not None
                and (
                    spec.quantity_unit is not QuantityUnit.CONTRACT_INVERSE
                    or mapping.multiplier == 1
                )
            )
            if key == self.intent.instrument_key:
                resolved = resolved and mapping.reference_symbol == self.intent.reference_symbol
            self.require(resolved, RiskCode.INSTRUMENT_UNMAPPED)

    def instrument(self) -> None:
        spec, market = self.spec, self.market
        if spec is None or market is None:
            self.codes.add(RiskCode.CALC_FAILURE)
            return
        self.require(
            spec.family is not ContractFamily.UNKNOWN
            and spec.family in self.limits.allowed_families,
            RiskCode.FAMILY_NOT_ALLOWED,
        )
        self.require(spec.is_trading, RiskCode.SYMBOL_NOT_ACTIVE)
        self.require(
            self.fresh(spec.as_of_utc_ns, self.settings.instrument_max_age_ns),
            RiskCode.CALC_FAILURE,
        )
        direction = self.intent.entry_direction
        held = _held(self.intent, self.inputs)
        if direction is None and held is not None:
            direction = held.direction
        if direction is None:
            account = self.inputs.account(self.venue)
            working = (
                None
                if account is None
                else next(
                    (
                        row
                        for row in account.working_entries
                        if row.client_order_id == self.intent.target_ref and row.key == spec.key
                    ),
                    None,
                )
            )
            direction = None if working is None else working.direction
        if direction is not None:
            self.require(not spec.entry_side_blocked(direction), RiskCode.SYMBOL_REDUCE_ONLY)
        fees = self.inputs.fee_rates(spec.key)
        self.require(
            fees is not None
            and (
                self.fresh(fees.as_of_utc_ns, self.settings.fee_max_age_ns)
                if self.policy.paper_fee_selection is None
                and self.policy.paper_fee_effective_at_utc_ns is None
                else True
            ),
            RiskCode.CALC_FAILURE,
        )
        mark = market.mark
        self.require(
            mark is not None
            and self.fresh(mark.as_of_utc_ns, self.policy.book_terms.max_price_age_ns),
            RiskCode.CALC_FAILURE,
        )
        if spec.family in {
            ContractFamily.CRYPTO_PERPETUAL,
            ContractFamily.COIN_M_PERPETUAL,
            ContractFamily.TRADIFI_PERPETUAL,
        }:
            self.require(mark is not None and mark.funding_rate is not None, RiskCode.CALC_FAILURE)
        table = best_bracket_table(self.intent.book, self.inputs.bracket_tables(spec.key))
        self.require(
            table is not None
            and (
                table.source is BracketSource.SYNTHETIC_PAPER
                or self.fresh(table.as_of_utc_ns, self.settings.bracket_max_age_ns)
            ),
            RiskCode.CALC_FAILURE,
        )
        if spec.family in {ContractFamily.QUARTERLY_DELIVERY, ContractFamily.COIN_M_DELIVERY}:
            self.require(
                spec.delivery_ms is not None
                and spec.delivery_ms * 1_000_000 - self.inputs.now_utc_ns
                > self.limits.min_time_to_delivery_s * 1_000_000_000,
                RiskCode.DELIVERY_TOO_CLOSE,
            )

    def quality(self) -> None:
        global_facts = self.inputs.global_quality
        maximum = self.policy.method.verdict_max_age_ms * 1_000_000
        self.codes.update(RiskCode(code.value) for code in global_facts.ntc_codes)
        self.require(self.fresh(global_facts.as_of_utc_ns, maximum), RiskCode.STALE_MARKET_DATA)
        for key in sorted(self.keys):
            market = self.inputs.market(key)
            if market is None:
                self.codes.add(RiskCode.STALE_MARKET_DATA)
                continue
            facts = market.quality
            self.codes.update(RiskCode(code.value) for code in facts.ntc_codes)
            self.require(self.fresh(facts.as_of_utc_ns, maximum), RiskCode.STALE_MARKET_DATA)
            if (
                (
                    not entry_gate_open(facts.state, global_facts.state)
                    or facts.excluded
                    or facts.provisional
                )
                and not facts.ntc_codes
                and not global_facts.ntc_codes
            ):
                self.codes.add(RiskCode.CALC_FAILURE)
            if not facts.book_judged:
                liquidity = market.liquidity
                depth, top = liquidity.depth, liquidity.top
                sample_fresh = depth is not None and self.fresh(
                    depth.as_of_utc_ns, self.settings.depth_snapshot_max_age_ns
                )
                side_facts_fresh = (
                    top is not None
                    and self.fresh(top.as_of_utc_ns, self.policy.book_terms.max_price_age_ns)
                    and all(
                        self.depth_fact_fresh(fact)
                        for fact in (liquidity.bid_depth, liquidity.ask_depth)
                    )
                )
                admissible = liquidity_input_admissible(self.intent.book, liquidity.source)
                self.require(
                    admissible and (sample_fresh or side_facts_fresh), RiskCode.MISSING_ORDER_BOOK
                )

    def held_instruments(self) -> None:
        """D-16 judges every held symbol: its instrument facts value the held exposure every cap
        is judged on, so a held symbol's spec older than the instrument age (or from the future)
        is a stale spec (CALC_FAILURE), as the candidate's is (``instrument``; hardening H3). A
        missing one is ``mappings``' INSTRUMENT_UNMAPPED."""
        for key in sorted(self.keys - {self.intent.instrument_key}):
            spec = self.inputs.instrument(key)
            if spec is not None:
                self.require(
                    self.fresh(spec.as_of_utc_ns, self.settings.instrument_max_age_ns),
                    RiskCode.CALC_FAILURE,
                )

    def sessions(self) -> None:
        spec, market = self.spec, self.market
        if spec is None or not _scheduled(spec):
            return
        if (
            market is None
            or market.sessions is None
            or not self.fresh(market.sessions_as_of_utc_ns, self.settings.schedule_max_age_ns)
        ):
            self.codes.add(RiskCode.SESSION_CLOSED)
            return
        now = Fraction(self.inputs.now_utc_ns, 1_000_000)
        horizon = now + self.limits.tradfi_pre_close_cutoff_s * 1000
        covered_until = now
        seen = False
        for segment in market.sessions:
            if segment.end_ms <= now or segment.start_ms > horizon:
                continue
            connected = segment.start_ms == covered_until if seen else segment.start_ms <= now
            if (
                not connected
                or segment.group is not spec.session_group
                or segment.session_type
                not in {
                    SessionType.PRE_MARKET,
                    SessionType.REGULAR,
                    SessionType.AFTER_MARKET,
                    SessionType.OVERNIGHT,
                }
            ):
                self.codes.add(RiskCode.SESSION_CLOSED)
                return
            seen = True
            covered_until = Fraction(segment.end_ms)
        self.require(seen and covered_until > horizon, RiskCode.SESSION_CLOSED)

    def liquidity(self) -> None:
        if self.intent.action is IntentAction.MOVE_PROTECTION:
            return
        if self.market is None or self.spec is None:
            self.codes.add(RiskCode.LIQUIDITY_UNKNOWN)
            return
        facts, spec = self.market.liquidity, self.spec
        self.require(
            liquidity_input_admissible(self.intent.book, facts.source), RiskCode.LIQUIDITY_UNKNOWN
        )
        volume, top, depth = facts.volume, facts.top, facts.depth
        self.require(
            volume is not None
            and self.fresh(volume.as_of_utc_ns, self.policy.book_terms.max_price_age_ns),
            RiskCode.LIQUIDITY_UNKNOWN,
        )
        if volume is not None:
            self.require(
                volume.quote_volume_24h >= self.limits.min_quote_volume_24h, RiskCode.VOLUME_TOO_LOW
            )
        self.require(
            top is not None
            and self.fresh(top.as_of_utc_ns, self.policy.book_terms.max_price_age_ns),
            RiskCode.LIQUIDITY_UNKNOWN,
        )
        if top is not None and spec.family is not ContractFamily.UNKNOWN:
            self.require(
                not top.spread_above(self.limits.family_limits(spec.family).max_spread_bps),
                RiskCode.SPREAD_TOO_WIDE,
            )
        self.require(
            (
                depth is not None
                and self.fresh(depth.as_of_utc_ns, self.settings.depth_snapshot_max_age_ns)
                and depth.band_fraction <= Decimal("0.005")
            )
            or all(self.depth_fact_fresh(fact) for fact in (facts.bid_depth, facts.ask_depth)),
            RiskCode.LIQUIDITY_UNKNOWN,
        )
        self.require(spec.onboard_ms is not None, RiskCode.LIQUIDITY_UNKNOWN)
        if spec.onboard_ms is not None:
            self.require(
                self.inputs.now_utc_ns - spec.onboard_ms * 1_000_000
                >= self.limits.new_listing_cooldown_hours * 3_600_000_000_000,
                RiskCode.LISTING_COOLDOWN,
            )

    def depth_fact_fresh(self, fact: DepthFact | None) -> bool:
        """OP2 item 5: a side's ``DepthFact`` counts while an exact one is no older than a depth
        snapshot may be and a lower bound no older than ``partial_depth_max_age_ns`` (unknown
        when that setting is: never). Used only without a fresh ``DepthSample``."""
        if fact is None:
            return False
        settings = self.settings
        age = (
            settings.depth_snapshot_max_age_ns if fact.exact else settings.partial_depth_max_age_ns
        )
        return self.fresh(fact.as_of_utc_ns, age)

    def integrity(self) -> None:
        if self.intent.action is IntentAction.MOVE_PROTECTION:
            return
        if not self.settings.integrity_enabled:
            self.notes.add("market integrity: INACTIVE (explicit HUMAN policy)")
            return
        fact = None if self.market is None else self.market.integrity
        self.require(
            fact is not None
            and self.fresh(fact.as_of_utc_ns, self.settings.integrity_max_age_ns)
            and not fact.flagged,
            RiskCode.CALC_FAILURE,
        )

    def guard(self) -> None:
        origin, guard = self.policy.guard_origin, self.policy.guard
        live = self.intent.book is RiskBook.LIVE
        unavailable = RiskCode.GUARD_UNAVAILABLE if live else RiskCode.CALC_FAILURE
        if origin is None or guard is None:
            self.codes.add(unavailable)
            self.notes.add("guard source: UNKNOWN")
            return
        if type(guard) is PaperNativeGuardFacts:
            self.require(
                self.intent.book is RiskBook.PAPER
                and self.inputs.native_paper is not None
                and guard.source == self.inputs.native_paper
                and origin.virtual_account_hash == guard.virtual_account_hash,
                unavailable,
            )
            guard_snapshot_hash(guard)
        else:
            self.require(self.inputs.native_paper is None, unavailable)
        source = "SBOX_CLIENT" if live else "VIRTUAL_ACCOUNT"
        self.require(origin.book is self.intent.book and origin.source.value == source, unavailable)
        self.require(self.fresh(guard.as_of_ns, self.policy.max_guard_age_ns), unavailable)
        self.notes.add("guard facts: " + ("LIVE" if live else self.intent.book.value))
        if not live and origin.canary_source.value == "UNAVAILABLE":
            self.notes.add("guard facts: " + self.intent.book.value + " (sbox unavailable)")
            self.require(
                all(not facts.canary.active for facts in guard.venues.values()),
                RiskCode.GUARD_BLOCKED,
            )
        facts = guard.venues.get(self.venue)
        if facts is None:
            self.codes.add(unavailable)
            return
        self.require(
            not guard.halt and not guard.total_latch and not guard.sbox_unstable,
            RiskCode.GUARD_BLOCKED,
        )
        self.require(
            not facts.entry_blocked
            and not facts.unrestored
            and not facts.stale
            and not facts.daily_latch
            and (
                facts.drawdown_rest_until_ns is None
                or facts.drawdown_rest_until_ns <= self.inputs.now_utc_ns
            ),
            RiskCode.GUARD_BLOCKED,
        )
        if _fast(self.intent, self.policy):
            self.require(
                not guard.fast_latch_total and not facts.fast_latch, RiskCode.GUARD_BLOCKED
            )
        if facts.canary.active:
            mode = origin.canary_other_venues
            self.require(
                mode is not None
                and (mode.value != "PAUSE" or facts.canary.evidence_venue is self.venue),
                RiskCode.GUARD_BLOCKED,
            )
        if live:
            self.require(
                guard.live_on and facts.venue_switch.state.value == "STARTED",
                RiskCode.GUARD_BLOCKED,
            )
            self.permission_states(guard)

    def authority(self) -> None:
        # Hand-off H-5: the lab's assumed arming never opens risk on PAPER or LIVE. The checks
        # against the guard's registry stay with the entry case (_guard_inputs), which runs only
        # behind open gates and matches the assumption to a registered ARMING (REGISTERED_KIND).
        if self.intent.origin is IntentOrigin.AI:
            self.require(
                authority_admissible(self.intent.book, self.intent.authority_kind),
                RiskCode.NO_BRAIN_AUTHORITY,
            )

    def fast_budget(self) -> None:
        """Phase 10 task OP2 item 4, for an intent whose budget class is FAST (derived from its
        authority kind, K38): its hard limits, his ceiling and the book's FAST facts must be
        known, the facts no older than the account age (else CALC_FAILURE); a NEW trade needs its
        open FAST trades below ``max_open_positions`` (``RISK.FAST_POSITIONS_MAX``; an ADD, a
        replacement or a protection move opens none), and a limit of 0 closes the fast path, so
        then every risk-increasing FAST intent is refused with that code; and every
        risk-increasing FAST intent needs the realised FAST loss of the decision's UTC day below
        ``fast_daily_cap`` x the day-start equity (``RISK.FAST_DAILY_LOSS``, until the next UTC
        day). A reduction never comes here."""
        if not self.intent.fast_budget:
            return
        limits, use, ceiling = self.policy.fast_limits, self.inputs.fast_use, self.policy.ceiling
        if (
            limits is None
            or use is None
            or ceiling is None
            or not self.fresh(use.as_of_utc_ns, self.policy.book_terms.max_account_age_ns)
        ):
            self.codes.add(RiskCode.CALC_FAILURE)
            self.notes.add("fast budget: UNKNOWN")
            return
        if self.intent.action in NEW_TRADE_ACTIONS or limits.max_open_positions == 0:
            self.require(use.open_trades < limits.max_open_positions, RiskCode.FAST_POSITIONS_MAX)
        try:
            cap = fast_daily_cap(limits, self.state, ceiling)
        except TypeError:
            self.codes.add(RiskCode.CALC_FAILURE)
            return
        self.require(
            Fraction(fast_day_loss(use, self.inputs.now_utc_ns))
            < cap * Fraction(use.day_start_equity_usd),
            RiskCode.FAST_DAILY_LOSS,
        )

    def permission_states(self, guard: GuardFacts | PaperNativeGuardFacts) -> None:
        own = guard.venues[self.venue]
        self.require(own.withdrawal_permission.value == "OFF", RiskCode.GUARD_BLOCKED)
        on_venues = {
            venue
            for venue, facts in guard.venues.items()
            if facts.withdrawal_permission.value == "ON"
        }
        if not on_venues:
            return
        if guard.human_resumes:
            self.notes.add("withdrawal exception: UNKNOWN current permission generation")
        self.codes.add(RiskCode.GUARD_BLOCKED)

    def aggregate_layer(self) -> None:
        """The refusals of the AGGREGATE layer (module docstring), from raw facts only: the scope
        itself (its slot of this venue is the decision's own state), every connected venue read
        (an unread one holds what is unknown: NTC.VENUE_STATE_UNKNOWN), the AGGREGATE slot and
        every connected venue's slot present and restored (a HUMAN-only stop is AGGREGATE-scoped
        but kept on the slot of the venue it engaged on, so a missing or unrestored slot holds
        stops that are unknown), every stop that covers this venue (a VENUE stop of another
        venue does not: each exchange stops alone, AMENDMENT 7; the AGGREGATE-scoped stops, the
        HUMAN-only ones and the total-loss stop, cover every venue), the C26 pause of the other
        venues, then his switch, the one-bet rule, the manual lock and the FAST budget."""
        context, inputs, venue = self.scope, self.inputs, self.venue
        if context is None:
            return
        if (
            type(context) is not AggregateContext
            or self.state.scope != RiskScope.of_venue(venue)
            or venue not in context.venues
            or any(item.book is not self.intent.book for item in context.states)
            or context.state_of(self.state.scope) != self.state
        ):
            self.codes.add(RiskCode.CALC_FAILURE)
            self.notes.add("aggregate scope: INVALID")
            return
        read = {account.venue_id for account in inputs.accounts}
        self.require(read <= set(context.venues), RiskCode.CALC_FAILURE)
        self.require(set(context.venues) <= read, RiskCode.VENUE_STATE_UNKNOWN)
        for scope in (RiskScope.aggregate(), *map(RiskScope.of_venue, context.venues)):
            held = context.state_of(scope)
            if held is None or held.status is StateStatus.UNRESTORED:
                self.codes.add(RiskCode.STATE_NOT_RESTORED)
        for state in context.states:
            for trip in state.trips:
                if trip.scope.covers(venue):
                    self.codes.add(RiskCode.KILL_SWITCH_ACTIVE)
                    code = _TRIP_CODES.get(trip.kind)
                    if code is not None:
                        self.codes.add(code)
        self.c26_pause(context)
        try:
            candidate = _present(
                candidate_of(
                    self.intent,
                    inputs,
                    effect=IntentEffect.RISK_INCREASING,
                    fast=_fast(self.intent, self.policy),
                )
            )
            if candidate.fast and context.fast is None:
                self.codes.add(RiskCode.CALC_FAILURE)
                self.notes.add("aggregate fast budget: UNKNOWN")
                return
            refusals = aggregate_refusals(
                candidate,
                policy=context.policy,
                holdings=_coin_holdings(inputs),
                manual=context.manual,
                fast=_NO_FAST
                if context.fast is None
                else _fast_budget_within(context.fast, self.intent, self.policy.fast_limits),
            )
        except (AggregateError, BookError):
            self.codes.add(RiskCode.CALC_FAILURE)
            return
        self.codes.update(refusal_codes(refusals))

    def settlement(self) -> None:
        """KR12 basis scope and conservative aggregate total-loss headroom, never a venue pause."""
        account = self.inputs.account(VenueId.KRAKEN)
        if account is None or not any(pool.asset == "USD" for pool in account.pools):
            return
        limits = self.policy.settlement_limits
        if limits is None:
            self.codes.add(RiskCode.SETTLEMENT_FX_UNKNOWN)
            return
        reading = settlement_reading(self.inputs, limits)
        if self.venue is VenueId.KRAKEN:
            code = entry_code(reading.state)
            if code is not None:
                self.codes.add(code)
        context = self.scope
        if context is None:
            return
        total = _present(self.policy.settlement_total_loss_fraction)
        state = _present(context.state_of(RiskScope.aggregate()))
        values = aggregate_valuation(
            self.inputs,
            self.policy.book_terms,
            limits,
            max_state_age_ns=_present(self.settings.operating_max_age_ns),
        )
        floor = Fraction(state.ledger.reference_capital) * (1 - Fraction(total))
        if (
            not quote_is_fresh(self.inputs.settlement, self.inputs.now_utc_ns // 1_000_000, limits)
            and Fraction(values.approval_equity) <= floor
        ):
            self.codes.add(RiskCode.SETTLEMENT_FX_UNKNOWN)

    def c26_pause(self, context: AggregateContext) -> None:
        """Rule C26 on the other connected venues: entries pause on every venue while another
        venue's withdraw permission is not known to be OFF, until his one tap clears that venue
        (``pause_cleared``). Unknown only shrinks (rule MV-0): a permission that is not False
        (None reads as failing, as on the venue itself) pauses as WITHDRAWAL_PERMISSION_DETECTED;
        an operating row that is missing or older than the operating age leaves the permission
        unknown, NTC.VENUE_STATE_UNKNOWN. A row of a venue that is not connected is judged the
        same way. This venue's own permission is the venue layer's."""
        others = set(context.venues) | {row.venue_id for row in self.inputs.venue_operating}
        for other in others - set(context.pause_cleared) - {self.venue}:
            facts = self.inputs.operating_of(other)
            if facts is None or not self.fresh(
                facts.as_of_utc_ns, self.settings.operating_max_age_ns
            ):
                self.codes.add(RiskCode.VENUE_STATE_UNKNOWN)
            elif facts.withdrawal_permission_detected is not False:
                self.codes.add(RiskCode.WITHDRAWAL_PERMISSION_DETECTED)

    def run(self) -> GateReport:
        self.codes.update(
            _early_codes(self.intent, self.inputs, self.limits, self.state, self.policy)
        )
        if (
            self.policy.paper_fee_selection is not None
            or self.policy.paper_fee_effective_at_utc_ns is not None
        ):
            self.require(self.model_fees_match(), RiskCode.CALC_FAILURE)
        self.system()
        self.account()
        self.activation()
        self.mappings()
        self.instrument()
        self.held_instruments()
        self.quality()
        self.sessions()
        self.liquidity()
        self.integrity()
        self.guard()
        self.authority()
        self.fast_budget()
        self.settlement()
        self.aggregate_layer()
        return GateReport(codes=catalogue_order(self.codes), notes=tuple(sorted(self.notes)))


def _fast_budget_within(
    budget: FastBudget, intent: TradeIntent, limits: FastLimits | None
) -> FastBudget:
    """The aggregate FAST budget (MV14) never looser than the user's FAST hard limits (OP2):
    for a FAST-class intent with known limits, its trade count and loss fraction are the smaller
    of the budget's and the limits' (a limit of 0 trades is the venue layer's refusal; the
    budget keeps at least one). Any other intent reads the budget as given."""
    if not intent.fast_budget or limits is None:
        return budget
    return replace(
        budget,
        max_trades=max(1, min(budget.max_trades, limits.max_open_positions)),
        daily_loss_fraction=min(budget.daily_loss_fraction, limits.daily_loss_fraction),
    )


def _coin_holdings(inputs: RiskInputs) -> tuple[CoinHolding, ...]:
    """The bets of the book on EVERY venue of the inputs (rule C8): each position, working entry
    (an UNKNOWN one included) and reservation, by its instrument and its confirmed coin, read from
    the raw rows (no statistics), a stale venue's at its last reconciled snapshot.

    Raises:
        AggregateError: a row whose instrument the inputs do not hold.
        BookError: CALC_FAILURE for a row without a confirmed coin (``instrument_coin``).
    """
    keys = {row.key for account in inputs.accounts for row in account.positions}
    keys.update(row.key for account in inputs.accounts for row in account.working_entries)
    keys.update(row.key for row in inputs.reservations)
    holdings: list[CoinHolding] = []
    for key in sorted(keys):
        spec = inputs.instrument(key)
        if spec is None:
            raise AggregateError("a holding of the book has no instrument facts")
        holdings.append(CoinHolding(key, instrument_coin(inputs, spec)))
    return tuple(holdings)


def evaluate_gates(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    policy: EvaluationPolicy,
    *,
    aggregate: AggregateContext | None = None,
) -> GateReport:
    """Recompute every entry gate from one immutable snapshot; reductions bypass all facts.
    ``aggregate`` adds the raw refusals of the AGGREGATE layer."""
    if classify_effect(intent, inputs) is IntentEffect.RISK_REDUCING:
        return GateReport(codes=(), notes=())
    if policy.gate_policy is None:
        return GateReport(
            codes=catalogue_order((*policy.gate_codes, RiskCode.CALC_FAILURE)),
            notes=("gate policy: UNKNOWN",),
        )
    try:
        inputs = inputs.canonical_snapshot()
        return _GateRun(intent, inputs, limits, state, policy, aggregate).run()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError):
        return GateReport(
            codes=catalogue_order((*policy.gate_codes, RiskCode.CALC_FAILURE)),
            notes=("gate inputs or policy: INVALID",),
        )


def decide(  # noqa: PLR0913 - the six operands, the prior and the AGGREGATE scope (MV14b)
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet | None,
    state: RiskState | None,
    derived: DerivedInputs | None,
    policy: EvaluationPolicy | None,
    *,
    prior: GateAnswer | None = None,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    """decide = min(VENUE layer on ``E_v``, AGGREGATE layer on ``E_agg``) when ``aggregate`` is
    given (multi-venue plan 4.4, task MV14b); the P4 decision of the venue alone otherwise."""
    return evaluate(
        intent, inputs, limits, state, derived, policy, prior=prior, aggregate=aggregate
    )


class _RefusedError(ValueError):
    """A refusal and, for one of the size search (a cap, a fence, the liquidation buffer), the
    layer whose limit had no room (``scope``: None when not named)."""

    def __init__(self, code: RiskCode, scope: ScopeKind | None = None) -> None:
        self.code = code
        self.scope = scope
        super().__init__(code.value)


def _require(condition: object, code: RiskCode = RiskCode.CALC_FAILURE) -> None:
    if not condition:
        raise _RefusedError(code)


def _present[T](value: T | None) -> T:
    if value is None:
        raise _RefusedError(RiskCode.CALC_FAILURE)
    return value


def _finite_ratio(value: object) -> bool:
    return isinstance(value, Decimal) and value.is_finite() and value >= 0


def _ratio(value: Fraction, *, up: bool = False) -> Decimal:
    return _up(value, RATIO_QUANTUM) if up else _down(value, RATIO_QUANTUM)


def _exact(value: Fraction) -> Decimal:
    number = _CTX.divide(Decimal(value.numerator), Decimal(value.denominator))
    _require(Fraction(number) == value)
    return number


def _away(value: Fraction) -> Decimal:
    """A signed USD exposure rounded outward on the same grid as R7 book rows."""
    return _up(value) if value >= 0 else _CTX.minus(_up(-value))


def _quantity_binding(code: RiskCode | None) -> RiskCode:
    """A quantity cut to restore a feasible leverage reports the leverage clipping code.

    The liquidation-buffer code remains a rejection when no size is feasible. It cannot
    label APPROVED_CLIPPED because its catalogue kind is rejection-only.
    """
    if code in {RiskCode.LIMIT_LIQUIDATION_BUFFER, RiskCode.STOP_BEYOND_LIQUIDATION}:
        return RiskCode.LIMIT_LEVERAGE
    return code or RiskCode.CEILING_HEADROOM


def _cap_use(cap: CapHeadroom, quantity: Decimal) -> Fraction:
    """What an approved ``quantity`` adds to one cap's use: the unit's use times the quantity,
    except on the open-position count (RK-S4b), which counts the instrument once whatever its
    quantity (its ``unit_use`` is 1 for a new instrument and 0 for a held one). Pool use rounds
    the whole order's margin once; the other caps report their exact unit uses."""
    if cap.code is RiskCode.LIMIT_OPEN_POSITIONS:
        return Fraction(cap.unit_use) if quantity > 0 else Fraction(0)
    if cap.pool_cost is not None:
        return cap.pool_cost.use(quantity)
    unit = Fraction(cap.unit_use) if cap.exact_unit_use is None else cap.exact_unit_use
    return unit * Fraction(quantity)


def _worst_entry_price(
    intent: TradeIntent,
    spec: InstrumentRiskSpec,
    mark: Decimal,
    policy: EvaluationPolicy,
    sign: int,
) -> Decimal:
    """The worst entry price of a risk-increasing order (P4 AMENDMENT 8, R9): the intent's LIMIT
    price, or for a MARKET intent the LIMIT it becomes, at the mark moved against the trade by
    entry_cap_bps (the policy's entry slippage and his exec.entry.max_slippage_bps of the family,
    whichever is lower), on the tick toward the mark."""
    if intent.entry_price is not None:
        return intent.entry_price
    cap = policy.entry_slippage_bps
    if policy.ceiling is not None:
        cap = min(cap, policy.ceiling.max_slippage_bps[spec.family])
    moved = Fraction(mark) * (1 + sign * Fraction(cap) / 10000)
    return price_on_tick(
        _exact(moved), spec.tick, TickRounding.DOWN if sign > 0 else TickRounding.UP
    )


def _joint_step(first: Decimal, second: Decimal) -> Decimal:
    a, b = Fraction(first), Fraction(second)
    common = lcm(a.denominator, b.denominator)
    return _CTX.divide(
        Decimal(
            lcm(a.numerator * (common // a.denominator), b.numerator * (common // b.denominator))
        ),
        Decimal(common),
    )


def _intent_valid_until(intent: TradeIntent, now_utc_ns: int, max_age_ns: int) -> int:
    """A recorded plan horizon only shortens this approval's existing validity."""
    normal = now_utc_ns + max_age_ns
    return normal if intent.not_after_utc_ns is None else min(normal, intent.not_after_utc_ns)


def _early_codes(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    policy: EvaluationPolicy,
) -> tuple[RiskCode, ...]:
    """Collect the technical, state and explicit gate refusals before sizing anything."""
    codes = list(policy.gate_codes)
    if intent.book is not inputs.book or intent.book is not state.book:
        codes.append(RiskCode.CALC_FAILURE)
    if intent.protection is None or intent.protection.stop is None:
        codes.append(RiskCode.NO_STOP)
    if not 0 <= inputs.now_utc_ns - intent.created_utc_ns <= policy.intent_ttl_ns or (
        intent.not_after_utc_ns is not None and inputs.now_utc_ns >= intent.not_after_utc_ns
    ):
        codes.append(RiskCode.STALE_INTENT)
    binding = venue_binding_code(intent, inputs)
    if binding is not None:
        codes.append(binding)
    codes.extend(_state_codes(intent, inputs, limits, state, policy))
    codes.extend(_target_codes(intent, inputs))
    codes.extend(_geometry_codes(intent, inputs, limits, policy))
    return catalogue_order(set(codes))


def _state_codes(
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    policy: EvaluationPolicy,
) -> list[RiskCode]:
    codes: list[RiskCode] = []
    if state.status is StateStatus.UNRESTORED:
        codes.append(RiskCode.STATE_NOT_RESTORED)
    if state.trips:
        codes.append(RiskCode.KILL_SWITCH_ACTIVE)
        mapping = {
            TripKind.DAILY_LOSS: RiskCode.LIMIT_DAILY_LOSS,
            TripKind.DRAWDOWN: RiskCode.LIMIT_DRAWDOWN,
            TripKind.LOSS_VELOCITY: RiskCode.LIMIT_LOSS_VELOCITY,
            TripKind.CONSECUTIVE_LOSSES: RiskCode.LIMIT_CONSECUTIVE_LOSSES,
        }
        codes.extend(mapping[trip.kind] for trip in state.trips if trip.kind in mapping)
    if state.day.latched or state.day.loss(state.ledger.nav) >= Fraction(
        min(limits.daily_loss_fraction, state.working.daily_loss)
    ):
        codes.append(RiskCode.LIMIT_DAILY_LOSS)
    if state.ledger.drawdown >= Fraction(min(limits.max_drawdown_fraction, state.working.drawdown)):
        codes.append(RiskCode.LIMIT_DRAWDOWN)
    if intent.book is RiskBook.LIVE:
        operating = inputs.operating_of(venue_of(intent.venue))
        consent = inputs.live_authorization
        venue_consent = inputs.venue_authorization(venue_of(intent.venue))
        if (
            operating is None
            or operating.live_lock_passed is not True
            or consent is None
            or venue_consent is None
            or not venue_consent.bound_to(consent)
            or policy.ceiling is None
            or consent.limit_set_hash != policy.ceiling.sha256
        ):
            codes.append(RiskCode.LIVE_NOT_AUTHORIZED)
    return codes


def _target_codes(intent: TradeIntent, inputs: RiskInputs) -> list[RiskCode]:
    codes: list[RiskCode] = []
    account = inputs.account(venue_of(intent.venue))
    if account is None:
        codes.append(RiskCode.CALC_FAILURE)
    else:
        held = _held(intent, inputs)
        key = intent.instrument_key
        positioned = any(row.key == key for row in account.positions)
        working = tuple(row.client_order_id for row in account.working_entries if row.key == key)
        reserved = any(row.key == key for row in inputs.reservations)
        if intent.action in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}:
            if positioned or working or reserved:
                codes.append(RiskCode.POSITION_CONFLICT)
        elif intent.action in {IntentAction.ADD, IntentAction.MOVE_PROTECTION}:
            # RK-46 judges the whole trade as the held position plus this one leg (an ADD) or the
            # held position at its new stop (a widening): another entry of the symbol still
            # working or reserved would join that trade unjudged (H1 ADD splitting).
            if held is None or working or reserved:
                codes.append(RiskCode.POSITION_CONFLICT)
        elif intent.action is IntentAction.REPLACE_ENTRY and (
            working != (intent.target_ref,) or positioned or reserved
        ):
            # RK-S4a: an ADD is the only way to add to a held symbol (RK-46); a replacement is
            # sized as the whole trade only while its target is the symbol's one pending entry.
            codes.append(RiskCode.POSITION_CONFLICT)
    return codes


def _geometry_codes(
    intent: TradeIntent, inputs: RiskInputs, limits: RiskLimitSet, policy: EvaluationPolicy
) -> list[RiskCode]:
    codes: list[RiskCode] = []
    account = inputs.account(venue_of(intent.venue))
    spec, market = inputs.instrument(intent.instrument_key), inputs.market(intent.instrument_key)
    if spec is None or market is None or market.mark is None:
        codes.append(RiskCode.CALC_FAILURE)
    else:
        if spec.family not in limits.allowed_families:
            codes.append(RiskCode.FAMILY_NOT_ALLOWED)
        held = _held(intent, inputs)
        direction = intent.entry_direction or (held.direction if held is not None else None)
        if direction is None and account is not None:
            working = next(
                (
                    row
                    for row in account.working_entries
                    if row.client_order_id == intent.target_ref
                ),
                None,
            )
            direction = None if working is None else working.direction
        if (
            direction is not None
            and intent.protection is not None
            and intent.protection.stop is not None
        ):
            sign = _sign(direction)
            stop, mark = (
                Fraction(intent.protection.stop.trigger_price),
                Fraction(market.mark.mark_price),
            )
            price = Fraction(intent.entry_price) if intent.entry_price is not None else mark
            if sign * (price - stop) <= 0:
                codes.append(RiskCode.STOP_WRONG_SIDE)
            if sign * (mark - stop) <= 0:
                codes.append(RiskCode.STOP_ALREADY_CROSSED)
            if any(
                sign * (Fraction(level.trigger_price) - price) <= 0
                for level in intent.protection.take_profits
            ):
                codes.append(RiskCode.TAKE_PROFIT_WRONG_SIDE)
            if (
                intent.entry_price is not None
                and spec.percent_price_up is not None
                and spec.percent_price_down is not None
                and not mark * Fraction(spec.percent_price_down)
                <= price
                <= mark * Fraction(spec.percent_price_up)
            ):
                codes.append(RiskCode.PRICE_OUT_OF_BAND)
            # RK-55 at the price the ADD can fill at: a MARKET intent becomes a LIMIT beyond the
            # mark (P4 AMENDMENT 8, R9), so one step there is checked, not one step at the mark;
            # ``_EntryCase._martingale_quantity`` holds the approved quantity to the same rule.
            if (
                intent.action is IntentAction.ADD
                and held is not None
                and add_on_loss_side(
                    side=direction,
                    mark_price=market.mark.mark_price,
                    legs=(
                        (held.quantity, held.entry_price),
                        (
                            spec.step,
                            _worst_entry_price(intent, spec, market.mark.mark_price, policy, sign),
                        ),
                    ),
                    contract_size=spec.contract_size,
                )
            ):
                codes.append(RiskCode.INV_NO_MARTINGALE)
    return codes


@dataclass(frozen=True, slots=True)
class _Sized:
    quantity: Decimal
    leverage: int
    liquidation: LiquidationEstimate
    distance: Decimal | None
    requirement: Decimal
    caps: tuple[CapHeadroom, ...]
    binding: RiskCode | None
    scope: ScopeKind = ScopeKind.VENUE
    aggregate: tuple[CapHeadroom, ...] = ()


@dataclass(frozen=True, slots=True)
class _Capped:
    """The caps of one leverage: the VENUE caps, the largest quantity both layers allow, the
    code that bounds it and the layer of that code (VENUE wins a tie), the AGGREGATE caps, and
    the least quantity the AGGREGATE net cap allows (``_EntryCase._net_floor``)."""

    caps: tuple[CapHeadroom, ...]
    quantity: Decimal
    binding: RiskCode | None
    scope: ScopeKind
    aggregate: tuple[CapHeadroom, ...]
    floor: Decimal = _ZERO


def _unverified_risk(row: Exposure, terms: BookTerms) -> Exposure:
    """Rule MV-0 on a stale venue's own row (a position or a working entry of its last
    reconciled snapshot): its stop cannot be verified, so its risk is at least ``|N| x s``."""
    if row.kind not in {ExposureKind.POSITION, ExposureKind.WORKING_ENTRY}:
        return row
    move = Fraction(terms.stress_move(row.underlying, row.side))
    floor = _up(abs(Fraction(row.notional)) * move)
    return row if row.risk >= floor else replace(row, risk=floor)


class _EntryCase:
    """One caller-owned snapshot and the deterministic inner size/leverage search."""

    minimum_query: bool = False

    def __init__(  # noqa: PLR0913 - the six operands, the gates and the AGGREGATE scope
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        gates: GateReport,
        *,
        aggregate: AggregateContext | None = None,
    ) -> None:
        self.intent, self.inputs, self.limits = intent, inputs, limits
        self.state, self.derived, self.policy = state, derived, policy
        self.gates = gates
        self.aggregate = aggregate
        self.management = intent.action is IntentAction.MOVE_PROTECTION
        self._instrument_context()
        self._statistics_context()
        self._book_context()
        self._cost_context()
        self._guard_inputs()
        self.used_risk_trace: UsedRiskTrace | None = None
        self.fraction, self.risk_binding = self._risk_fraction()
        self.risk_quantity = _down(
            Fraction(self.fraction) * Fraction(self.base) / Fraction(self.loss_unit), self.step
        )
        if intent.action is IntentAction.ADD:
            self.risk_quantity = self._add_risk_quantity()
        self.request_quantity = self.risk_quantity
        if self.management:
            self.risk_quantity = self.request_quantity = _present(self.held).quantity
        if intent.sizing is not None and not self.minimum_query:
            request = Fraction(intent.sizing.value) * Fraction(self.base)
            divisor = (
                self.loss_unit
                if intent.sizing.basis is SizingBasis.RISK_FRACTION
                else self.unit_notional
            )
            self.request_quantity = _down(request / Fraction(divisor), self.step)
        self.reentry = reentry_clip(
            tuple(sorted(inputs.outcomes, key=lambda row: (row.closed_utc_ns, row.trade_ref))),
            key=self.spec.key,
            now_utc_ns=inputs.now_utc_ns,
            method=policy.method,
        )
        self.reserved_risk, self.reserved_gap, self.reserved_keys = self._reservations()

    def _instrument_context(self) -> None:
        intent, inputs, state, policy = self.intent, self.inputs, self.state, self.policy
        spec = _present(inputs.instrument(intent.instrument_key))
        market = _present(inputs.market(intent.instrument_key))
        fees = _present(inputs.fee_rates(intent.instrument_key))
        mark = _present(market.mark)
        stop = _present(_present(intent.protection).stop)
        self.spec, self.market, self.fees = spec, market, fees
        account = inputs.account(spec.venue_id)
        if account is None:
            raise _RefusedError(RiskCode.CALC_FAILURE)
        self.account: NativeAccountState = account
        _require(state.scope.covers(spec.venue_id))
        self.held = _held(intent, inputs)
        direction = intent.entry_direction or (
            self.held.direction if self.held is not None else None
        )
        if direction is None:
            working = next(
                (
                    row
                    for row in self.account.working_entries
                    if row.client_order_id == intent.target_ref
                ),
                None,
            )
            direction = None if working is None else working.direction
        _require(direction is not None, RiskCode.POSITION_CONFLICT)
        direction = _present(direction)
        self.side, self.sign = direction, _sign(direction)
        _require(0 <= inputs.now_utc_ns - mark.as_of_utc_ns <= policy.book_terms.max_price_age_ns)
        self.mark = mark.mark_price
        self.raw_stop = stop.trigger_price
        self.stop = stop_toward_entry(self.raw_stop, side=self.side, tick=spec.tick)
        _require(
            self.sign * (Fraction(self.mark) - Fraction(self.stop)) > 0,
            RiskCode.STOP_ALREADY_CROSSED,
        )
        if self.management:
            self.price = self.mark
        elif intent.entry_price is not None:
            self.price = intent.entry_price
            _require(
                Fraction(self.price) / Fraction(spec.tick) % 1 == 0, RiskCode.PRICE_OUT_OF_BAND
            )
        else:
            _require(intent.order_kind is OrderKind.MARKET)
            self.price = _worst_entry_price(intent, spec, self.mark, policy, self.sign)
        _require(
            self.sign * (Fraction(self.price) - Fraction(self.stop)) > 0, RiskCode.STOP_WRONG_SIDE
        )
        self.scale = _ONE if spec.contract_value is None else spec.contract_value
        self.step = (
            _joint_step(spec.step, spec.market_step)
            if intent.order_kind is OrderKind.MARKET
            else spec.step
        )
        self.unit_notional = (
            spec.contract_size
            if spec.contract_size is not None
            else _up(Fraction(self.price) * Fraction(self.scale))
        )
        self.table = best_bracket_table(intent.book, inputs.bracket_tables(spec.key))
        _require(self.table is not None)

    def _statistics_context(self) -> None:
        spec, inputs, derived, policy = self.spec, self.inputs, self.derived, self.policy
        _require(
            spec.family is not ContractFamily.TRADIFI_PERPETUAL or policy.open_move is not None,
            RiskCode.STATS_UNAVAILABLE,
        )
        self.stats = derived.instrument(spec.key)
        _require(self.stats is not None, RiskCode.STATS_UNAVAILABLE)
        if not (self.stats is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        self.vol = self.stats.volatility
        _require(
            self.vol.quality is VolQuality.OK
            and self.vol.sigma_now is not None
            and self.vol.sigma_ref is not None,
            RiskCode.STATS_UNAVAILABLE,
        )
        _require(derived.cvar_model.method == policy.method)
        for key in (
            {p.key for a in inputs.accounts for p in a.positions}
            | {r.key for r in inputs.reservations}
            | {row.key for a in inputs.accounts for row in a.working_entries}
        ):
            estimate = derived.instrument(key)
            _require(
                estimate is not None and estimate.volatility.quality is VolQuality.OK,
                RiskCode.STATS_UNAVAILABLE,
            )
        _require(
            bool(derived.stress_moves)
            and dict(derived.stress_moves) == dict(policy.book_terms.stress_moves)
            and {
                frozenset(group)
                for group in clusters(
                    derived.cvar_model.matrix, threshold=policy.method.cluster_rho
                )
            }
            == {frozenset(group) for group in policy.book_terms.clusters},
            RiskCode.STATS_UNAVAILABLE,
        )

    def _capital_context(self) -> tuple[LiveCapitalAllocation | None, Decimal | None]:
        spec, inputs, state = self.spec, self.inputs, self.state
        intent, policy = self.intent, self.policy
        allocation = policy.live_ladder
        carried = tuple(
            row for row in inputs.live_capital_allocations if row.venue_id is spec.venue_id
        )
        reference = policy.reference_equity
        if intent.book is RiskBook.LIVE:
            native_scope = RiskScope.of_venue(spec.venue_id)
            native = state if self.aggregate is None else self.aggregate.state_of(native_scope)
            _require(native is not None, RiskCode.LIMIT_STAGE_ALLOCATION)
            native = _present(native)
            acknowledged = native.capital_ladder
            _require(
                native.scope == native_scope and native.book is RiskBook.LIVE,
                RiskCode.LIMIT_STAGE_ALLOCATION,
            )
            _require(
                (allocation is None and not carried and acknowledged is None)
                or (
                    allocation is not None
                    and len(carried) == 1
                    and carried[0] == allocation
                    and acknowledged is not None
                    and native.durable
                    and native.status is StateStatus.RESTORED
                    and not native.equity_estimated
                    and not native.ledger.estimated
                    and acknowledged.mode == allocation.mode
                    and acknowledged.rung == allocation.rung
                    and acknowledged.ai_share == allocation.ai_share
                    and acknowledged.source_ref == allocation.source_ref
                    and acknowledged.revision == allocation.revision
                ),
                RiskCode.LIMIT_STAGE_ALLOCATION,
            )
            if allocation is not None and allocation.mode == "LADDER":
                _require(
                    reference == native.ledger.reference_capital,
                    RiskCode.LIMIT_STAGE_ALLOCATION,
                )
                reference = native.ledger.reference_capital
        else:
            _require(allocation is None and not carried, RiskCode.LIMIT_STAGE_ALLOCATION)
        return allocation, reference

    def _book_context(self) -> None:
        spec, inputs, state = self.spec, self.inputs, self.state
        intent, limits, policy = self.intent, self.limits, self.policy
        _require(
            MarginType.ISOLATED in limits.allowed_margin_types
            and intent.margin_type_pref in {None, MarginType.ISOLATED},
            RiskCode.ACCOUNT_MODE_UNSUPPORTED,
        )
        self.scope_equity = equity_for_sizing(inputs, state.scope, policy.book_terms)
        paying = equity_for_sizing(inputs, RiskScope.of_venue(spec.venue_id), policy.book_terms)
        allocation, reference = self._capital_context()
        self.base = base_equity(
            paying,
            book=intent.book,
            stage=policy.live_stage,
            limits=limits,
            reference_capital=reference,
            allocation=allocation,
        )
        _require(self.base > 0)
        native_scope = None if self.aggregate is not None else state.scope
        exposures = book_exposures(inputs, policy.book_terms, native_scope=native_scope)
        self.all_exposures = tuple(row for row in exposures if state.scope.covers(row.venue))
        post_add_risk = None
        if intent.action is IntentAction.ADD:
            post_accounts = tuple(
                account.model_copy(
                    update={
                        "positions": tuple(
                            position.model_copy(update={"stop_price": self.raw_stop})
                            if position.key == spec.key
                            else position
                            for position in account.positions
                        )
                    }
                )
                for account in inputs.accounts
            )
            post_rows = book_exposures(
                inputs.model_copy(update={"accounts": post_accounts}),
                policy.book_terms,
                native_scope=native_scope,
            )
            post_add_risk = next(
                (
                    row.risk
                    for row in post_rows
                    if row.kind is ExposureKind.POSITION and row.key == spec.key
                ),
                None,
            )
            _require(post_add_risk is not None, RiskCode.POSITION_CONFLICT)
        ordinary_rows = []
        for original_row in exposures:
            row = original_row
            if row.kind is ExposureKind.COLLATERAL:
                continue
            if (
                row.kind is ExposureKind.POSITION
                and row.key == spec.key
                and post_add_risk is not None
            ):
                row = replace(row, risk=post_add_risk)
            row_spec = None if row.key is None else inputs.instrument(row.key)
            if row.kind is ExposureKind.POSITION and row_spec is not None and row_spec.is_inverse:
                position = next(
                    (p for a in inputs.accounts for p in a.positions if p.key == row.key), None
                )
                held_row = _present(position)
                delta = _sign(held_row.direction)
                value = Fraction(held_row.quantity) * Fraction(_present(row_spec.contract_size))
                value = (
                    value
                    / Fraction(held_row.entry_price)
                    * Fraction(self._usd(row_spec.margin_asset, _ONE, venue=row_spec.venue))
                )
                row = replace(row, delta=_away(delta * value))
            ordinary_rows.append(row)
        ordinary = tuple(ordinary_rows)
        self.previous_position = next(
            (row for row in ordinary if row.kind is ExposureKind.POSITION and row.key == spec.key),
            None,
        )
        if self.management:
            _require(
                self.held is not None and self.previous_position is not None,
                RiskCode.POSITION_CONFLICT,
            )
            ordinary = tuple(
                row
                for row in ordinary
                if not (row.kind is ExposureKind.POSITION and row.key == spec.key)
            )
        self.metrics = book_metrics(
            scope=state.scope,
            equity=self.scope_equity,
            exposures=ordinary,
        )
        self.aggregate_metrics: BookMetrics | None = None
        if self.aggregate is not None:
            self._aggregate_context(ordinary)

    def _aggregate_context(self, ordinary: tuple[Exposure, ...]) -> None:
        """The AGGREGATE book (rule MV-0): ``E_agg`` over the fresh venues only; every venue's
        rows counted (the same rows as the venue layer's, an ADD at its whole trade and a held
        position of a protection move left out), a stale venue's own positions and working
        entries at no less than ``|N| x s``. The candidate's own venue is fresh (its venue layer
        refuses otherwise). Sizing never reads ``E_agg``: it is the equity of the AGGREGATE caps
        alone (``_aggregate_capped``)."""
        terms = self.policy.book_terms
        settings = _present(self.policy.gate_policy)
        account = self.inputs.account(VenueId.KRAKEN)
        if account is not None and any(pool.asset == "USD" for pool in account.pools):
            values = aggregate_valuation(
                self.inputs,
                terms,
                _present(self.policy.settlement_limits),
                max_state_age_ns=_present(settings.operating_max_age_ns),
            )
            from trader_domain.risk_aggregate import AggregateEquity  # noqa: PLC0415 - local value type

            whole = AggregateEquity(values.approval_equity, values.fresh, values.stale)
        else:
            standings = venue_standings(
                self.inputs, terms, max_state_age_ns=_present(settings.operating_max_age_ns)
            )
            whole = aggregate_equity(standings)
        _require(self.spec.venue_id in whole.fresh)
        stale = set(whole.stale)
        self.aggregate_metrics = book_metrics(
            scope=RiskScope.aggregate(),
            equity=whole.value,
            exposures=tuple(
                _unverified_risk(row, terms) if row.venue in stale else row
                for row in aggregate_exposures(ordinary, self.inputs, self.policy.settlement_limits)
            ),
        )

    def _cost_context(self) -> None:
        spec, market, fees = self.spec, self.market, self.fees
        intent, inputs, policy = self.intent, self.inputs, self.policy
        mark = _present(market.mark)
        self.funding = next((row for row in policy.funding if row.key == spec.key), None)
        self.phi = Fraction(0)
        rate = Fraction(0)
        if not spec.family.is_delivery:
            _require(self.funding is not None and mark.funding_rate is not None)
            if not (self.funding is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            if not (mark.funding_rate is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            _require(0 <= inputs.now_utc_ns - self.funding.as_of_utc_ns <= policy.max_guard_age_ns)
            self.phi = max(
                Fraction(0),
                self.sign * Fraction(self.funding.predicted_rate),
                self.sign * Fraction(self.funding.last_rate),
            )
            rate = max(self.phi, self.sign * Fraction(mark.funding_rate))
            _require(policy.funding_intervals >= 1)
        self.carry_rate = rate * policy.funding_intervals
        costs = CostTerms(
            entry_fee_rate=_ZERO
            if self.management
            else (fees.maker_rate if intent.time_in_force is TimeInForce.GTX else fees.taker_rate),
            exit_fee_rate=fees.taker_rate,
            funding_rate=_exact(self.sign * rate),
            funding_intervals=0 if spec.family.is_delivery else policy.funding_intervals,
            slippage_k=policy.method.slippage_k,
        )
        self.costs = costs
        self.loss_unit = loss_per_unit(
            side=self.side,
            entry_price=self.price,
            stop_price=self.raw_stop,
            stop_slippage=_exact(
                Fraction(self.raw_stop) * Fraction(policy.stop_slippage_bps) / 10000
            ),
            costs=costs,
            contract_size=spec.contract_size,
        )
        if spec.contract_value is not None:
            self.loss_unit = _up(Fraction(self.loss_unit) * Fraction(self.scale))
        sanity = stop_sanity(
            entry_price=self.price,
            stop_price=self.raw_stop,
            swing_price=policy.swing_price,
            atr=_present(self.stats).atr,
            round_trip_cost=round_trip_cost_fraction(
                entry_fee_rate=costs.entry_fee_rate, exit_fee_rate=costs.exit_fee_rate
            ),
            method=policy.method,
        )
        _require(sanity is None, sanity or RiskCode.STOP_TOO_TIGHT)

    def _add_risk_terms(self) -> tuple[Fraction, Fraction, Fraction, Fraction]:
        """RK-46's weighted whole trade as exact movement and cost affine terms.

        Arithmetic linear and harmonic inverse entry produce these same totals without
        materialising a potentially repeating Decimal average. A profitable old leg offsets
        movement loss; costs remain payable on the whole combined trade.
        """
        held = _present(self.held)
        count, entry = Fraction(held.quantity), Fraction(held.entry_price)
        price = Fraction(self.price)
        exit_price = Fraction(self.raw_stop) * (
            1
            - self.sign
            * Fraction(self.policy.method.slippage_k)
            * Fraction(self.policy.stop_slippage_bps)
            / 10000
        )
        fee_entry = max(Fraction(0), Fraction(self.costs.entry_fee_rate))
        fee_exit = max(Fraction(0), Fraction(self.costs.exit_fee_rate))
        carry = fee_entry + self.carry_rate
        if self.spec.contract_size is not None:
            face = Fraction(self.spec.contract_size)
            return (
                face * count * self.sign * (1 - exit_price / entry),
                face * self.sign * (1 - exit_price / price),
                face * count * (carry + fee_exit),
                face * (carry + fee_exit),
            )
        scale = Fraction(self.scale)
        return (
            scale * count * self.sign * (entry - exit_price),
            scale * self.sign * (price - exit_price),
            scale * count * (carry * entry + fee_exit * exit_price),
            scale * (carry * price + fee_exit * exit_price),
        )

    def _add_risk_quantity(self) -> Decimal:
        old_move, new_move, old_cost, new_cost = self._add_risk_terms()
        budget = Fraction(_down(Fraction(self.fraction) * Fraction(self.base)))
        # Clamped movement loss plus always-payable costs must fit the budget. This is
        # the intersection of the movement-plus-cost bound and the cost-only bound.
        _require(new_move > 0 and new_cost >= 0)
        room = budget - old_cost
        if room <= 0:
            return _ZERO
        upper = max(Fraction(0), (room - old_move) / (new_move + new_cost))
        if new_cost > 0:
            upper = min(upper, room / new_cost)
        return _down(upper, self.step)

    def _martingale_quantity(self) -> Decimal | None:
        """RK-55 at the approved quantity: the largest ADD whose combined entry, at the worst entry
        price, leaves the mark on the position's profit side (None when every quantity does).

        With ``h`` held at ``e``, the mark ``m`` and the price ``P``: ``side (m - combined) >= 0``
        is ``side h (m - e) + side q (m - P) >= 0`` for the arithmetic mean of a linear contract,
        and ``side h (m / e - 1) + side q (m / P - 1) >= 0`` for the harmonic mean of an inverse
        one (both multiplied through by the positive weight sum). The held term is never negative
        here (a losing position is refused in step 1), and the ADD term is negative only when
        ``P`` lies beyond the mark, a MARKET ADD or a LIMIT priced through it."""
        held = _present(self.held)
        count, entry = Fraction(held.quantity), Fraction(held.entry_price)
        mark, price = Fraction(self.mark), Fraction(self.price)
        if self.spec.contract_size is not None:
            gain, cost = count * (mark / entry - 1), mark / price - 1
        else:
            gain, cost = count * (mark - entry), mark - price
        gain, cost = self.sign * gain, self.sign * cost
        if cost >= 0:
            return None
        return _down(max(Fraction(0), gain) / -cost, self.step)

    def _trade_loss(self, quantity: Decimal) -> Decimal:
        if self.intent.action is not IntentAction.ADD:
            return _up(Fraction(quantity) * Fraction(self.loss_unit))
        old_move, new_move, old_cost, new_cost = self._add_risk_terms()
        count = Fraction(quantity)
        return _up(max(Fraction(0), old_move + new_move * count) + old_cost + new_cost * count)

    def _guard_inputs(self) -> None:
        guard, ceiling, bound = self.policy.guard, self.policy.ceiling, self.policy.guard_leverage
        _require(
            guard is not None and ceiling is not None and bound is not None,
            RiskCode.GUARD_UNAVAILABLE
            if self.intent.book is RiskBook.LIVE
            else RiskCode.CALC_FAILURE,
        )
        if not (guard is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        if not (ceiling is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        if not (bound is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        self.guard, self.ceiling, self.bound = guard, ceiling, bound
        _require(guard.ceiling_set_sha256 == ceiling.sha256)
        _require(
            0 <= self.inputs.now_utc_ns - guard.as_of_ns <= self.policy.max_guard_age_ns,
            RiskCode.GUARD_UNAVAILABLE
            if self.intent.book is RiskBook.LIVE
            else RiskCode.CALC_FAILURE,
        )
        _require(
            bound.key == self.spec.key
            and 0 <= self.inputs.now_utc_ns - bound.as_of_utc_ns <= self.policy.max_guard_age_ns
        )
        _require(bound.m_eff >= max(ceiling.m_min, Decimal("0.005")))
        if not (self.table is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        _require(bound.bracket_sha256 == content_hash(self.table))
        self.facts = guard.venues[self.spec.venue_id]
        _require(self.spec.family in ceiling.allowed_families, RiskCode.FAMILY_NOT_ALLOWED)
        if self.intent.book is RiskBook.LIVE:
            _require(
                guard.live_on
                and not guard.halt
                and not guard.total_latch
                and not guard.sbox_unstable
                and (not _fast(self.intent, self.policy) or not guard.fast_latch_total)
                and not self.facts.entry_blocked
                and not self.facts.unrestored
                and not self.facts.stale
                and not self.facts.daily_latch
                and (not _fast(self.intent, self.policy) or not self.facts.fast_latch),
                RiskCode.GUARD_BLOCKED,
            )
        self.authority_factor = _ONE
        if self.intent.origin is IntentOrigin.AI:
            intent = self.intent
            _require(
                authority_ref_valid(intent.authority_ref, intent.authority_kind),
                RiskCode.NO_BRAIN_AUTHORITY,
            )
            authority = guard.registered_authorities.get(intent.authority_ref or "")
            _require(
                authority is not None
                and intent.authority_kind is not None
                and intent.authority_scope is not None,
                RiskCode.NO_BRAIN_AUTHORITY,
            )
            if not (authority is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            if not (intent.authority_kind is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            if not (intent.authority_scope is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            scope = intent.authority_scope
            expanded = set(scope.symbols) | {
                symbol for group in scope.clusters for symbol in group.symbols
            }
            _require(
                authority.kind.value == REGISTERED_KIND[intent.authority_kind]
                and authority.valid_until_utc_ns == intent.authority_valid_until_utc_ns
                and intent.created_utc_ns
                < authority.valid_until_utc_ns - self.policy.authority_margin_ns
                and self.inputs.now_utc_ns
                < authority.valid_until_utc_ns - self.policy.authority_margin_ns
                and self.spec.venue_id not in authority.exclude_venues
                and expanded == set(authority.symbols)
                and set(scope.families) == set(authority.families)
                and set(scope.excluded_symbols) == set(authority.excluded_symbols)
                and {side.value for side in scope.sides} == {side.value for side in authority.sides}
                and intent.authority_covers(self.spec.family, self.side),
                RiskCode.NO_BRAIN_AUTHORITY,
            )
            # OP2: the recorded factor of the covering arming can only shrink the registered one
            # (the smallest factor of every matching entry, plan OP6 coverage()).
            self.authority_factor = (
                authority.size_factor
                if intent.authority_size_factor is None
                else min(authority.size_factor, intent.authority_size_factor)
            )
        _require(
            fence_form(
                FenceFormCase(
                    side=self.side,
                    entry_price=self.price,
                    declared_stop=self.raw_stop,
                    mark_price=self.mark,
                    order_kind=OrderKind.LIMIT,
                    margin_type=MarginType.ISOLATED,
                    attached_stop=self.stop,
                )
            ).allowed,
            RiskCode.STOP_WRONG_SIDE,
        )

    def _risk_fraction(self) -> tuple[Decimal, RiskCode | None]:
        intent, state, limits, policy = self.intent, self.state, self.limits, self.policy
        if self.management or self.minimum_query:
            # No order-size request is fabricated: the hard ceiling is reduced by the same
            # evidence and brakes, then the fixed held-position risk must fit that allowance.
            request = limits.max_risk_per_trade_fraction
        else:
            sizing = _present(intent.sizing)
            request = sizing.value
            if sizing.basis is SizingBasis.NOTIONAL_FRACTION:
                request = notional_to_risk_fraction(
                    request, loss_per_unit=self.loss_unit, unit_notional=self.unit_notional
                )
        if not (self.vol.sigma_now is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        if not (self.vol.sigma_ref is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        terms = kelly_terms(limits, policy.method)
        bucket = next(
            (
                row.state
                for row in state.kelly
                if row.strategy_version_id == intent.strategy_version_id
            ),
            None,
        )
        from_stored_bucket = bucket is not None
        if bucket is None:
            bucket = kelly_start(terms, at_utc_ns=self.inputs.now_utc_ns, pooled_cap=None)
        kelly, code = kelly_fraction_for(bucket, intent.book)
        _require(kelly > 0, code or RiskCode.KELLY_NO_EDGE)
        reentry = reentry_clip(
            tuple(sorted(self.inputs.outcomes, key=lambda row: (row.closed_utc_ns, row.trade_ref))),
            key=self.spec.key,
            now_utc_ns=self.inputs.now_utc_ns,
            method=policy.method,
        )
        factors = [
            vol_multiplier(
                sigma_ref=self.vol.sigma_ref,
                sigma_now=self.vol.sigma_now,
                floor=limits.vol_multiplier_floor,
            ),
            drawdown_multiplier(
                drawdown=_ratio(state.ledger.drawdown, up=True),
                limit=min(limits.max_drawdown_fraction, state.working.drawdown),
                method=policy.method,
            ),
            day_multiplier(
                day_loss=_ratio(state.day.loss(state.ledger.nav), up=True),
                daily_limit=min(limits.daily_loss_fraction, state.working.daily_loss),
                method=policy.method,
            ),
            streak_multiplier(consecutive_losses=state.consecutive_losses, method=policy.method),
            state.resume_multiplier if state.resume_remaining else _ONE,
            self.authority_factor,
            *policy.downward_multipliers,
        ]
        if intent.fast_budget:
            # OP2 item 3: a FAST entry is also multiplied by its share of the normal risk.
            factors.append(_present(policy.fast_limits).risk_fraction_of_normal)
        if self.market.sessions is not None:
            factors.append(
                session_multiplier(
                    family=(
                        ContractFamily.TRADIFI_PERPETUAL
                        if _scheduled(self.spec)
                        else self.spec.family
                    ),
                    segments=self.market.sessions,
                    now_ms=self.inputs.now_utc_ns // 1_000_000,
                    method=policy.method,
                )
            )
        per_trade_cap = min(limits.max_risk_per_trade_fraction, state.working.risk_per_trade)
        reentry_cap = None if reentry is None else reentry.risk_fraction
        effective = effective_risk_fraction(
            requested=request,
            kelly_cap=kelly,
            per_trade_cap=per_trade_cap,
            multipliers=factors,
            reentry_cap=reentry_cap,
        )
        if policy.capture_used_risk and not self.management and not self.minimum_query:
            sizing = _present(intent.sizing)
            names = [
                "volatility",
                "drawdown",
                "day",
                "streak",
                "resume",
                "authority",
                *(f"policy_downward_{index}" for index in range(len(policy.downward_multipliers))),
            ]
            if intent.fast_budget:
                names.append("fast_budget")
            if self.market.sessions is not None:
                names.append("session")
            self.used_risk_trace = UsedRiskTrace(
                strategy_version_id=intent.strategy_version_id,
                requested_sizing_basis=sizing.basis,
                requested_sizing_value=sizing.value,
                requested_risk_fraction=request,
                kelly=UsedKellyState(
                    source="STORED_BUCKET" if from_stored_bucket else "KERNEL_START",
                    phase=bucket.phase,
                    cap=bucket.cap,
                    trades=bucket.trades,
                    last_step_utc_ns=bucket.last_step_utc_ns,
                ),
                kelly_cap=kelly,
                per_trade_cap=per_trade_cap,
                reentry_cap=reentry_cap,
                multipliers=tuple(
                    UsedRiskMultiplier(name=name, value=value)
                    for name, value in zip(names, factors, strict=True)
                ),
                brake=effective.brake,
                effective_risk_fraction=effective.fraction,
                binding_constraint=effective.binding,
            )
        return effective.fraction, effective.binding

    def _usd(self, asset: str, amount: Decimal, *, venue: ContractVenue) -> Decimal:
        if asset in {"USDT", "USDC", "USD1", "U"}:
            return amount
        return _down(self._usd_fraction(asset, amount, venue=venue))

    def _usd_fraction(self, asset: str, amount: Decimal, *, venue: ContractVenue) -> Fraction:
        """Convert liabilities without first discarding fractions of a money quantum."""
        if asset in {"USDT", "USDC", "USD1", "U"}:
            return Fraction(amount)
        account = self.inputs.account(VenueId.KRAKEN)
        if (
            asset == "USD"
            and venue_of(venue) is VenueId.KRAKEN
            and account is not None
            and account.settlement_pool is not None
        ):
            return Fraction(amount)  # local venue USD, not aggregate parity
        price = _present(coin_prices(self.inputs).get(asset))
        _require(
            0
            <= self.inputs.now_utc_ns - price.as_of_utc_ns
            <= self.policy.book_terms.max_price_age_ns
        )
        return Fraction(amount) * Fraction(price.index_price)

    def _reservations(self) -> tuple[Decimal, Decimal, frozenset[InstrumentKey]]:
        risk, gap = Fraction(0), Fraction(0)
        keys: set[InstrumentKey] = set()
        for row in self.inputs.reservations:
            if row.dispatched:
                continue
            spec = self.inputs.instrument(row.key)
            _require(spec is not None)
            if not (spec is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            scale = _ONE if spec.contract_value is None else spec.contract_value
            leg = FenceLeg(
                side=row.direction,
                entry_price=row.entry_price,
                quantity=row.quantity
                if spec.is_inverse
                else _exact(Fraction(row.quantity) * Fraction(scale)),
                contract_size=spec.contract_size,
            )
            checked = fence_risk(
                FenceRiskCase(
                    legs=(leg,),
                    declared_stop=row.stop_price,
                    fee_rate=self.ceiling.f_v[spec.venue_id],
                    slippage_allowance=self.ceiling.slippage_allowance,
                    equity_guard_usd=_ZERO,
                    ceiling_fraction=_ZERO,
                    guard_step_fraction=_ZERO,
                    canary_cap_fraction=None,
                    fence_margin=_ZERO,
                    reserved_risk_usd=_ZERO,
                    next_funding_usd=_ZERO,
                )
            )
            risk += Fraction(checked.loss_usd)
            if not spec.family.is_delivery:
                funding = next(
                    (sample for sample in self.policy.funding if sample.key == spec.key), None
                )
                observed = _present(funding)
                _require(
                    0
                    <= self.inputs.now_utc_ns - observed.as_of_utc_ns
                    <= self.policy.max_guard_age_ns
                )
                sign = _sign(row.direction)
                phi = max(
                    Fraction(0),
                    sign * Fraction(observed.predicted_rate),
                    sign * Fraction(observed.last_rate),
                )
                market = _present(self.inputs.market(spec.key))
                mark = _present(market.mark)
                face = Fraction(row.quantity) * (
                    Fraction(_present(spec.contract_size))
                    if spec.is_inverse
                    else Fraction(mark.mark_price) * Fraction(scale)
                )
                risk += Fraction(_up(face * phi))
            gap += Fraction(
                self._usd(row.margin_asset, row.margin, venue=row.venue)
            ) + 2 * Fraction(self.ceiling.f_v[spec.venue_id]) * Fraction(checked.notional_usd)
            keys.add(row.key)
        self.reserved_collateral = self._collateral_extra(include_candidate=False)
        return _up(risk), _up(gap), frozenset(keys)

    def _published_coin_stops(
        self, account: NativeAccountState, pool: PoolBalance | PaperPoolBalance
    ) -> list[Fraction]:
        stops = []
        for position in account.positions:
            spec = self.inputs.instrument(position.key)
            if (
                spec is not None
                and spec.is_inverse
                and position.venue is pool.venue
                and position.margin_asset == pool.asset
                and position.direction is PositionDirection.LONG
            ):
                facts = self.guard.venues[account.venue_id]
                known = _present(
                    next((p for p in facts.positions if p.symbol == position.symbol), None)
                )
                stop = known.s_star if known.whole_cover else position.liquidation_price
                stops.append(Fraction(_present(stop)))
        for entry in account.working_entries:
            spec = self.inputs.instrument(entry.key)
            if (
                spec is not None
                and spec.is_inverse
                and entry.venue is pool.venue
                and spec.margin_asset == pool.asset
                and entry.direction is PositionDirection.LONG
            ):
                stops.append(Fraction(_present(entry.stop_price)))
        return stops

    def _collateral_extra(self, *, include_candidate: bool) -> Decimal:
        """Q24: unpublished inverse LONG stops revalue each coin wallet only once."""
        result = Fraction(0)
        allowance = Fraction(self.ceiling.slippage_allowance)
        for account in self.inputs.accounts:
            for pool in account.pools:
                if pool.asset in {"USDT", "USDC", "USD1", "U"}:
                    continue
                extras: list[Fraction] = []
                existing = self._published_coin_stops(account, pool)
                for row in self.inputs.reservations:
                    if (
                        row.venue is not pool.venue
                        or row.margin_asset != pool.asset
                        or row.direction is not PositionDirection.LONG
                    ):
                        continue
                    spec = self.inputs.instrument(row.key)
                    if spec is not None and spec.is_inverse:
                        (existing if row.dispatched else extras).append(Fraction(row.stop_price))
                if (
                    include_candidate
                    and self.spec.is_inverse
                    and self.side is PositionDirection.LONG
                    and pool.venue is self.spec.venue
                    and pool.asset == self.spec.margin_asset
                ):
                    extras.append(Fraction(self.raw_stop))
                if not extras:
                    continue
                index = Fraction(self._usd(pool.asset, _ONE, venue=pool.venue))
                before = max(Fraction(0), index - min(existing, default=index))
                after = max(Fraction(0), index - min([*existing, *extras], default=index))
                _require(pool_fraction(pool, "wallet_balance") >= 0)
                result += Fraction(
                    _up(
                        pool_fraction(pool, "wallet_balance")
                        * max(Fraction(0), after - before)
                        * (1 + allowance)
                    )
                )
        return _up(result)

    def _cap_candidate(self, leverage: int) -> CapCandidate:
        market_limit = self.intent.order_kind is OrderKind.MARKET and not self.management
        candidate = cap_candidate(
            self.inputs,
            self.spec,
            self.policy.book_terms,
            side=self.side,
            order_kind=OrderKind.LIMIT
            if market_limit
            else self.intent.order_kind or OrderKind.LIMIT,
            entry_price=self.price,
            unit_loss=self.loss_unit,
            margin_type=MarginType.ISOLATED,
            leverage=leverage,
        )
        if market_limit:
            # R9 submits MARKET as LIMIT at the worst entry price: exact and reported pool
            # uses must both price that LIMIT, while sizing retains the MARKET lot step.
            candidate = replace(candidate, step=self.spec.market_step)
        if candidate.pool_available is not None:
            pending_margin = sum(
                (
                    self._usd_fraction(row.margin_asset, row.margin, venue=row.venue)
                    for row in self.inputs.reservations
                    if not row.dispatched
                    and row.venue is self.spec.venue
                    and row.margin_asset == self.spec.margin_asset
                ),
                Fraction(0),
            )
            candidate = replace(
                candidate,
                pool_available=_down(
                    max(Fraction(0), Fraction(candidate.pool_available) - pending_margin)
                ),
            )
        if self.management:
            held = _present(self.held)
            previous = _present(self.previous_position)
            candidate = replace(
                candidate,
                unit=replace(
                    candidate.unit,
                    margin=_up(Fraction(previous.margin) / Fraction(held.quantity)),
                    delta=_away(Fraction(previous.delta) / Fraction(held.quantity)),
                ),
                unit_pool_cost=_ZERO,
                # The held unit row differs from the entry row; retain conservative rounded
                # management caps rather than mixing it with the entry's exact uses.
                exact=None,
            )
        return candidate

    def _caps(self, leverage: int, *, point_quantity: Decimal | None = None) -> _Capped:
        candidate = self._cap_candidate(leverage)
        caps = cap_headroom(self.metrics, candidate, self.limits, base_equity=self.base)
        quantity, binding = self.risk_quantity, self.risk_binding
        # The clips of the earlier steps come first, so a tie with a step 8 cap names the earlier
        # step (R9 order: RK-55 in step 1, RK-54 in step 6, the caps in step 8).
        if self.intent.action is IntentAction.ADD and not self.management:
            bound = self._martingale_quantity()
            if bound is not None and bound < quantity:
                quantity, binding = bound, RiskCode.INV_NO_MARTINGALE
        if self.reentry is not None and self.reentry.quantity < quantity:
            quantity, binding = self.reentry.quantity, RiskCode.INV_LOSS_CHASING
        for cap in caps:
            if cap.max_quantity is not None and cap.max_quantity < quantity:
                quantity, binding = cap.max_quantity, cap.code
        maximum = self.spec.max_qty
        if self.intent.order_kind is OrderKind.MARKET:
            maximum = min(maximum, self.spec.market_max_qty)
        if maximum < quantity:
            quantity, binding = maximum, RiskCode.LIMIT_POSITION_NOTIONAL
        collateral = sum(
            (
                Fraction(row.delta)
                for row in self.all_exposures
                if row.kind is ExposureKind.COLLATERAL
                and row.underlying == instrument_coin(self.inputs, self.spec)
            ),
            Fraction(0),
        )
        delta = Fraction(candidate.unit.delta)
        if not self.management and collateral * delta > 0:
            room = Fraction(self.limits.max_coin_collateral_fraction) * Fraction(
                self.scope_equity
            ) - abs(collateral)
            bounded = _down(max(Fraction(0), room) / abs(delta), self.step)
            if bounded < quantity:
                quantity, binding = bounded, RiskCode.LIMIT_COIN_COLLATERAL
        quantity, binding = self._liquidity_quantity(quantity, binding)
        quantity = floor_to_step(quantity, self.step)
        if point_quantity is not None:
            _require(self.minimum_query)
            _require(point_quantity <= quantity, binding or RiskCode.LIMIT_RISK_PER_TRADE)
            _require(
                abs(Fraction(self.metrics.net) + Fraction(point_quantity) * delta)
                <= Fraction(self.limits.max_net_exposure_fraction) * Fraction(self.scope_equity),
                RiskCode.LIMIT_ACCOUNT_EXPOSURE,
            )
            exposures = dict(self.metrics.cvar_exposures)
            coin = instrument_coin(self.inputs, self.spec)
            exposures[coin] = _exact(
                Fraction(exposures.get(coin, _ZERO)) + Fraction(point_quantity) * delta
            )
            used = cvar_used(
                self.derived.cvar_model.scenarios,
                self.derived.cvar_model.matrix,
                exposures,
                method=self.policy.method,
            )
            _require(
                Fraction(used.used)
                <= Fraction(self.limits.max_portfolio_cvar_fraction) * Fraction(self.scope_equity),
                RiskCode.LIMIT_CVAR,
            )
            return self._aggregate_capped(
                candidate, caps, quantity, binding, point_quantity=point_quantity
            )
        cvar = max_add_under_cvar(
            self.derived.cvar_model,
            self.metrics.cvar_exposures,
            CvarCandidate(
                coin=instrument_coin(self.inputs, self.spec),
                side=self.side,
                unit_notional=candidate.unit.delta.copy_abs(),
                step=self.step,
                upper=quantity,
            ),
            budget=_down(
                Fraction(self.limits.max_portfolio_cvar_fraction) * Fraction(self.scope_equity)
            ),
        )
        if cvar < quantity:
            quantity, binding = cvar, RiskCode.LIMIT_CVAR
        return self._aggregate_capped(candidate, caps, quantity, binding)

    def _aggregate_capped(
        self,
        candidate: CapCandidate,
        caps: tuple[CapHeadroom, ...],
        quantity: Decimal,
        binding: RiskCode | None,
        *,
        point_quantity: Decimal | None = None,
    ) -> _Capped:
        """decide = min(VENUE layer, AGGREGATE layer) for one leverage (multi-venue plan 4.4).

        ``quantity`` and ``binding`` are the venue layer's answer. Without an AGGREGATE scope it
        is the answer. With one, the P4 portfolio caps of ``cap_headroom`` over the AGGREGATE
        book on ``E_agg`` (all but the caps of one instrument or one margin pool,
        ``_VENUE_ONLY_CAPS``) and the portfolio CVaR on ``E_agg`` may only lower it; a cap of the
        AGGREGATE layer binds only when strictly tighter (a tie names the VENUE layer). A
        minimum query (``point_quantity``) must fit both layers at its one quantity.
        """
        metrics = self.aggregate_metrics
        if metrics is None:
            return _Capped(caps, quantity, binding, ScopeKind.VENUE, ())
        if candidate.unit.venue is VenueId.KRAKEN:
            unit = aggregate_exposures(
                (candidate.unit,), self.inputs, self.policy.settlement_limits
            )[0]
            candidate = replace(candidate, unit=unit, exact=None)
        aggregate = tuple(
            cap
            for cap in cap_headroom(metrics, candidate, self.limits, base_equity=self.base)
            if cap.key not in _VENUE_ONLY_CAPS
        )
        scope = ScopeKind.VENUE
        for cap in aggregate:
            if cap.max_quantity is not None and cap.max_quantity < quantity:
                quantity, binding, scope = cap.max_quantity, cap.code, ScopeKind.AGGREGATE
        quantity = floor_to_step(quantity, self.step)
        coin = instrument_coin(self.inputs, self.spec)
        budget = Fraction(self.limits.max_portfolio_cvar_fraction) * Fraction(metrics.equity)
        if point_quantity is not None:
            # Each refusal here is the AGGREGATE layer's (the venue layer judged the point first).
            delta = Fraction(candidate.unit.delta)
            if point_quantity > quantity:
                raise _RefusedError(binding or RiskCode.LIMIT_RISK_PER_TRADE, ScopeKind.AGGREGATE)
            if abs(Fraction(metrics.net) + Fraction(point_quantity) * delta) > Fraction(
                self.limits.max_net_exposure_fraction
            ) * Fraction(metrics.equity):
                raise _RefusedError(RiskCode.LIMIT_ACCOUNT_EXPOSURE, ScopeKind.AGGREGATE)
            exposures = dict(metrics.cvar_exposures)
            exposures[coin] = _exact(
                Fraction(exposures.get(coin, _ZERO)) + Fraction(point_quantity) * delta
            )
            used = cvar_used(
                self.derived.cvar_model.scenarios,
                self.derived.cvar_model.matrix,
                exposures,
                method=self.policy.method,
            )
            if Fraction(used.used) > budget:
                raise _RefusedError(RiskCode.LIMIT_CVAR, ScopeKind.AGGREGATE)
            return _Capped(caps, quantity, binding, scope, aggregate)
        cvar = max_add_under_cvar(
            self.derived.cvar_model,
            metrics.cvar_exposures,
            CvarCandidate(
                coin=coin,
                side=self.side,
                unit_notional=candidate.unit.delta.copy_abs(),
                step=self.step,
                upper=quantity,
            ),
            budget=_down(budget),
        )
        if cvar < quantity:
            quantity, binding, scope = cvar, RiskCode.LIMIT_CVAR, ScopeKind.AGGREGATE
        floor = self._net_floor(metrics, candidate)
        return _Capped(caps, quantity, binding, scope, aggregate, floor)

    def _net_floor(self, metrics: BookMetrics, candidate: CapCandidate) -> Decimal:
        """The least quantity the AGGREGATE net cap allows, ``|net + q x unit delta| <= limit``
        on ``E_agg`` (the verifier's check): zero unless the AGGREGATE net is already beyond its
        limit (a stale venue's equity left out, another venue's large position) and the candidate
        is against it; ``cap_headroom`` bounds such a candidate above by ``limit + |net|`` only,
        and a candidate on the side of that net has no room at all there."""
        net = Fraction(metrics.net)
        limit = Fraction(self.limits.max_net_exposure_fraction) * Fraction(metrics.equity)
        unit = Fraction(candidate.unit.delta)
        if unit == 0 or abs(net) <= limit or net * unit > 0:
            return _ZERO
        return _up((abs(net) - limit) / abs(unit), self.step)

    def _liquidity_quantity(
        self, quantity: Decimal, binding: RiskCode | None
    ) -> tuple[Decimal, RiskCode | None]:
        liquidity = self.market.liquidity
        _require(liquidity.volume is not None, RiskCode.LIQUIDITY_UNKNOWN)
        if not (liquidity.volume is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        _require(
            0
            <= self.inputs.now_utc_ns - liquidity.volume.as_of_utc_ns
            <= self.policy.book_terms.max_price_age_ns,
            RiskCode.LIQUIDITY_UNKNOWN,
        )
        volume = Fraction(liquidity.volume.quote_volume_24h) * Fraction(
            self.limits.max_notional_share_of_volume_24h
        )
        depth = Fraction(self._depth_value(liquidity)) * Fraction(
            self.limits.max_notional_share_of_depth
        )
        for budget, code in ((volume, RiskCode.VOLUME_TOO_LOW), (depth, RiskCode.DEPTH_TOO_THIN)):
            cap_q = _down(budget / Fraction(self.unit_notional), self.step)
            if cap_q < quantity:
                quantity, binding = cap_q, code
        if (
            liquidity.impact is not None
            and 0
            <= self.inputs.now_utc_ns - liquidity.impact.as_of_utc_ns
            <= self.policy.book_terms.max_price_age_ns
        ):
            impact = liquidity.impact.fraction_per_million_notional
            if impact > 0:
                cap_q = _down(
                    Fraction(self.policy.entry_slippage_bps)
                    / 10000
                    * 1_000_000
                    / Fraction(impact)
                    / Fraction(self.unit_notional),
                    self.step,
                )
                if cap_q < quantity:
                    quantity, binding = cap_q, RiskCode.DEPTH_TOO_THIN
        return quantity, binding

    def _depth_value(self, liquidity: LiquidityFacts) -> Decimal:
        """The visible depth of the side the entry takes (asks for a buy, bids for a sell): the
        ``DepthSample``'s when its band and original snapshot/price ages are eligible; else
        that side's ``DepthFact`` (OP2 item 5), fresh by its own age (``depth_fact_fresh``) and by
        the price age. A lower bound is used AS IS: the depth cap built on it can only be smaller
        than on the true depth. Neither: ``RISK.LIQUIDITY_UNKNOWN``."""
        now, age = self.inputs.now_utc_ns, self.policy.book_terms.max_price_age_ns
        sample = liquidity.depth
        settings = _present(self.policy.gate_policy)
        snapshot_age = settings.depth_snapshot_max_age_ns
        if (
            sample is not None
            and 0 <= now - sample.as_of_utc_ns <= min(age, snapshot_age)
            and sample.band_fraction <= Decimal("0.005")
        ):
            return sample.ask_notional if self.sign > 0 else sample.bid_notional
        fact = liquidity.ask_depth if self.sign > 0 else liquidity.bid_depth
        _require(fact is not None, RiskCode.LIQUIDITY_UNKNOWN)
        if not (fact is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        limit = (
            settings.depth_snapshot_max_age_ns if fact.exact else settings.partial_depth_max_age_ns
        )
        _require(
            limit is not None and 0 <= now - fact.as_of_utc_ns <= min(limit, age),
            RiskCode.LIQUIDITY_UNKNOWN,
        )
        return fact.value_usd

    def _liquidation(
        self, quantity: Decimal, leverage: int
    ) -> tuple[LiquidationEstimate, Decimal | None, Decimal]:
        if not (self.table is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        if not (self.vol.sigma_now is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        total, entry = quantity, self.price
        if self.management:
            entry = _present(self.held).entry_price
        if self.intent.action is IntentAction.ADD:
            if not (self.held is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            total = _exact(Fraction(quantity) + Fraction(self.held.quantity))
            entry = combined_entry(
                ((self.held.quantity, self.held.entry_price), (quantity, self.price)),
                side=self.side,
                contract_size=self.spec.contract_size,
            )
        basis = Fraction(total) * (
            Fraction(self.spec.contract_size)
            if self.spec.contract_size is not None
            else Fraction(entry) * Fraction(self.scale)
        )
        from trader_domain.risk_inputs import BracketBasis  # noqa: PLC0415

        if self.table.basis is BracketBasis.QUANTITY:
            basis = (
                Fraction(total) * Fraction(self.spec.contract_size) / Fraction(entry)
                if self.spec.contract_size is not None
                else Fraction(total)
            )
        tier = bracket_for(self.table, _up(basis))
        _require(tier is not None and leverage <= tier.max_leverage, RiskCode.LIMIT_LEVERAGE)
        notional = Fraction(total) * (
            Fraction(self.spec.contract_size)
            if self.spec.contract_size is not None
            else Fraction(entry) * Fraction(self.scale)
        )
        wallet = notional / leverage
        if self.spec.is_inverse:
            wallet /= Fraction(entry)
        if self.intent.action is IntentAction.ADD:
            added_margin = Fraction(quantity) * Fraction(self.unit_notional) / leverage
            if self.spec.is_inverse:
                added_margin /= Fraction(self.price)
            wallet = Fraction(_present(_present(self.held).isolated_wallet)) + added_margin
        if self.management:
            wallet = Fraction(_present(_present(self.held).isolated_wallet))
        estimate = liquidation_price(
            self.table,
            model=self.spec.margin_model,
            side=self.side,
            quantity=total,
            entry_price=entry,
            wallet=_down(wallet),
            contract_size=self.spec.contract_size,
            contract_value=self.spec.contract_value,
            tick=self.spec.tick,
            cross=None,
            venue_terms=self.policy.venue_terms,
        )
        _require(estimate.status is not LiquidationStatus.CALC_FAILURE)
        reference = self.price if self.management else entry
        distance = (
            None
            if estimate.price is None
            else _ratio(
                self.sign * (Fraction(reference) - Fraction(estimate.price)) / Fraction(reference)
            )
        )
        slippage = _exact(Fraction(self.raw_stop) * Fraction(self.policy.stop_slippage_bps) / 10000)
        if self.sign * (Fraction(reference) - Fraction(self.raw_stop)) > 0:
            stop_distance = stop_distance_fraction(
                side=self.side,
                entry_price=reference,
                stop_price=self.raw_stop,
                stop_slippage=slippage,
                slippage_k=self.policy.method.slippage_k,
            )
        else:
            # Only an ADD reaches here: its declared stop locks a profit of the held leg and lies
            # at or beyond the COMBINED entry (the ADD's own price is checked on the loss side).
            # The slipped stop's distance on the loss side of that entry, if any, rounded up
            # like stop_distance_fraction's; with none the (B + 1) d_x term asks for nothing and
            # the other terms of the requirement decide (the liquidation still lies beyond the
            # stop, checked below).
            slipped = Fraction(self.raw_stop) - self.sign * Fraction(slippage) * Fraction(
                self.policy.method.slippage_k
            )
            stop_distance = _ratio(
                max(Fraction(0), self.sign * (Fraction(reference) - slipped)) / Fraction(reference),
                up=True,
            )
        requirement = liquidation_requirement(
            stop_distance=stop_distance,
            sigma_d=self.vol.sigma_now,
            limits=self.limits,
            open_move=self.policy.open_move
            if self.spec.family is ContractFamily.TRADIFI_PERPETUAL
            else None,
        )
        _require(
            estimate.status is LiquidationStatus.NONE
            or (
                estimate.price is not None
                and self.sign * (Fraction(self.stop) - Fraction(estimate.price)) > 0
                and distance is not None
                and distance >= requirement
            ),
            RiskCode.LIMIT_LIQUIDATION_BUFFER,
        )
        return estimate, distance, requirement

    def _fences(self, quantity: Decimal, leverage: int) -> None:
        legs = [
            FenceLeg(
                side=self.side,
                entry_price=self.price,
                quantity=quantity
                if self.spec.is_inverse
                else _exact(Fraction(quantity) * Fraction(self.scale)),
                contract_size=self.spec.contract_size,
            )
        ]
        if self.management:
            held = _present(self.held)
            _require(
                leverage == held.leverage and held.margin_type is MarginType.ISOLATED,
                RiskCode.ACCOUNT_MODE_UNSUPPORTED,
            )
            _require(
                self.facts.leverage_in_force.get(self.spec.symbol) == leverage,
                RiskCode.LIMIT_LEVERAGE,
            )
            legs[0] = replace(legs[0], entry_price=held.entry_price)
        if self.intent.action is IntentAction.ADD:
            if not (self.held is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            _require(
                leverage == self.held.leverage
                and self.facts.leverage_in_force.get(self.spec.symbol) == leverage,
                RiskCode.LIMIT_LEVERAGE,
            )
            legs.insert(
                0,
                FenceLeg(
                    side=self.side,
                    entry_price=self.held.entry_price,
                    quantity=self.held.quantity
                    if self.spec.is_inverse
                    else _exact(Fraction(self.held.quantity) * Fraction(self.scale)),
                    contract_size=self.spec.contract_size,
                ),
            )
        funding_notional = Fraction(quantity) * (
            Fraction(self.spec.contract_size)
            if self.spec.contract_size is not None
            else Fraction(self.mark) * Fraction(self.scale)
        )
        next_payment = _up(funding_notional * self.phi)
        if self.intent.action is IntentAction.ADD:
            if not (self.held is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            held_notional = Fraction(self.held.quantity) * (
                Fraction(self.spec.contract_size)
                if self.spec.contract_size is not None
                else Fraction(self.mark) * Fraction(self.scale)
            )
            next_payment = _up(Fraction(next_payment) + Fraction(_up(held_notional * self.phi)))
        if not self.spec.family.is_delivery:
            if not (self.funding is not None):
                raise _RefusedError(RiskCode.CALC_FAILURE)
            funding = fence_funding(
                FenceFundingCase(
                    side=self.side,
                    notional_usd=_up(funding_notional),
                    predicted_rate=self.funding.predicted_rate,
                    last_rate=self.funding.last_rate,
                    core_funding_usd=_down(
                        Fraction(quantity) * Fraction(self.unit_notional) * self.carry_rate
                    ),
                )
            )
            _require(funding.covered, RiskCode.LIMIT_RISK_PER_TRADE)
        value = self.ceiling.values[CeilingKey.RISK_PER_TRADE]
        _require(isinstance(value, Decimal))
        if not (isinstance(value, Decimal)):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        checked = fence_risk(
            FenceRiskCase(
                legs=tuple(legs),
                declared_stop=self.raw_stop,
                fee_rate=self.ceiling.f_v[self.spec.venue_id],
                slippage_allowance=self.ceiling.slippage_allowance,
                equity_guard_usd=self.facts.equity_guard_usd,
                ceiling_fraction=value,
                guard_step_fraction=self.facts.steps.risk_per_trade,
                canary_cap_fraction=self.facts.canary.risk_cap_fraction
                if self.facts.canary.active
                else None,
                fence_margin=self.policy.fence_margin,
                reserved_risk_usd=self.reserved_risk,
                next_funding_usd=next_payment,
            )
        )
        _require(checked.allowed, RiskCode.LIMIT_RISK_PER_TRADE)
        increment = Fraction(checked.loss_usd) + Fraction(next_payment)
        fast_charge = increment
        if self.intent.action is IntentAction.ADD or self.management:
            existing = next((p for p in self.facts.positions if p.symbol == self.spec.symbol), None)
            old = _present(existing)
            # With fixed U_pool, its max(0, U_pool + sum A) charge is 1-Lipschitz.
            # Credit only the published negative-X loss, and keep funding independent so a
            # falling W cannot conceal a growing next-payment reserve.
            old_loss = max(Fraction(0), -Fraction(old.x_pos_usd))
            funding_increment = max(Fraction(0), Fraction(next_payment) - Fraction(old.f_next_usd))
            increment = max(Fraction(0), Fraction(checked.loss_usd) - old_loss) + funding_increment
            # G10 (si-design 4.5): F_used + W <= FAST x E_day, F_used holding the X_pos of the
            # fast (ARMING-origin) positions only. Whether the held position is one is not a
            # fact of these inputs, so the fast budget gets no credit of its published loss:
            # the whole W of the trade is charged (never looser than the guard either way).
            fast_charge = Fraction(checked.loss_usd) + funding_increment
        held_keys = {p.key for a in self.inputs.accounts for p in a.positions} | {
            row.key for account in self.inputs.accounts for row in account.working_entries
        }
        new_keys = self.reserved_keys - held_keys
        opening = self.spec.key not in held_keys | self.reserved_keys
        headroom = fence_headroom(
            FenceHeadroomCase(
                loss_usd=_up(increment),
                next_funding_usd=_ZERO,
                daily_usd=self.facts.headroom_daily_usd,
                drawdown_usd=self.facts.headroom_drawdown_usd,
                total_usd=self.guard.headroom_total_usd,
                fast_venue_usd=self.facts.headroom_fast_usd,
                fast_total_usd=self.guard.headroom_fast_total_usd,
                fence_margin=self.policy.fence_margin,
                reserved_risk_usd=_up(
                    Fraction(self.reserved_risk) + Fraction(self.reserved_collateral)
                ),
                reserved_fast_usd=self.reserved_risk,
                is_fast=_fast(self.intent, self.policy),
                open_count=self.guard.open_count,
                open_count_max=min(
                    self.guard.open_count_max, int(self.ceiling.values[CeilingKey.OPEN_POSITIONS])
                ),
                reserved_new_positions=len(new_keys),
                candidate_new_position=opening,
                canary_active=self.facts.canary.active,
                canary_open_count=max(
                    len(self.facts.positions) + self.facts.pending_entries,
                    sum(1 for key in held_keys if venue_of(key.segment) is self.spec.venue_id),
                ),
                canary_max_positions=self.facts.canary.max_positions_per_venue,
                canary_reserved_new_positions=sum(
                    1 for key in new_keys if venue_of(key.segment) is self.spec.venue_id
                ),
                collateral_increment_usd=_up(
                    max(
                        Fraction(0),
                        Fraction(self._collateral_extra(include_candidate=True))
                        - Fraction(self.reserved_collateral),
                    )
                ),
            )
        )
        # G8 gives RISK.LIMIT_OPEN_POSITIONS (P4 AMENDMENT 8, R9 step 8); G9, G10 and the
        # canary's position count give RISK.CEILING_HEADROOM.
        _require(not opening or headroom.positions_remaining >= 1, RiskCode.LIMIT_OPEN_POSITIONS)
        _require(headroom.allowed, RiskCode.CEILING_HEADROOM)
        _require(
            not _fast(self.intent, self.policy) or _up(fast_charge) <= headroom.fast_headroom_usd,
            RiskCode.CEILING_HEADROOM,
        )
        self._fence_leverage(quantity, leverage)

    def _fence_leverage(self, quantity: Decimal, leverage: int) -> None:
        reference, total_quantity = self.price, quantity
        if self.intent.action is IntentAction.ADD:
            held = _present(self.held)
            total_quantity = _exact(Fraction(held.quantity) + Fraction(quantity))
            reference = combined_entry(
                ((held.quantity, held.entry_price), (quantity, self.price)),
                side=self.side,
                contract_size=self.spec.contract_size,
            )
        table = _present(self.table)
        from trader_domain.risk_inputs import BracketBasis  # noqa: PLC0415

        if table.basis is BracketBasis.NOTIONAL:
            tier_size = Fraction(total_quantity) * (
                Fraction(self.spec.contract_size)
                if self.spec.contract_size is not None
                else Fraction(reference) * Fraction(self.scale)
            )
            tier_size *= 1 + Fraction(1, leverage)
        elif self.spec.is_inverse:
            tier_size = (
                Fraction(total_quantity)
                * Fraction(_present(self.spec.contract_size))
                / Fraction(reference)
            )
            tier_size *= 1 + Fraction(1, leverage)
        else:
            tier_size = Fraction(total_quantity)
        tier = next(
            (row for row in table.tiers if Fraction(row.floor) <= tier_size < Fraction(row.cap)),
            None,
        )
        _require(tier is not None and leverage <= tier.max_leverage, RiskCode.LIMIT_LEVERAGE)
        maintenance = _present(tier).maint_margin_ratio
        if self.spec.margin_model is MarginModel.OKX_SWAP:
            maintenance = _exact(
                Fraction(maintenance) + Fraction(self.ceiling.f_v[self.spec.venue_id])
            )
        _require(
            self.bound.m_eff >= max(self.ceiling.m_min, Decimal("0.005"), maintenance),
            RiskCode.LIMIT_LIQUIDATION_BUFFER,
        )
        guard_buffer = self.ceiling.values[CeilingKey.LIQ_BUFFER_MULT]
        if not isinstance(guard_buffer, Decimal):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        guard_leverage = fence_leverage(
            FenceLeverageCase(
                entry_price=reference,
                declared_stop=self.raw_stop,
                buffer_beyond_stop=max(self.limits.min_liq_buffer_ratio, guard_buffer),
                m_eff=self.bound.m_eff,
                guard_l_max=self.bound.max_leverage,
                ceiling_l_max=int(self.ceiling.values[CeilingKey.LEVERAGE]),
                target_leverage=leverage,
            )
        )
        _require(guard_leverage.allowed, RiskCode.LIMIT_LIQUIDATION_BUFFER)
        gap = fence_gap(
            FenceGapCase(
                notional_usd=_ZERO
                if self.management
                else _up(Fraction(quantity) * Fraction(self.unit_notional)),
                target_leverage=leverage,
                fee_rate=self.ceiling.f_v[self.spec.venue_id],
                headroom_gap_usd=self.guard.headroom_gap_usd,
                fence_margin=self.policy.fence_margin,
                reserved_gap_usd=self.reserved_gap,
                gap_budget_on=self.guard.gap_budget_on,
            )
        )
        _require(gap.allowed, RiskCode.CEILING_HEADROOM)

    def minimum(self) -> _Sized:
        """Test exactly the least positive legal quantity at each allowed leverage."""
        _require(self.minimum_query and not self.management)
        spec = self.spec
        lower = Fraction(spec.min_qty)
        if self.intent.order_kind is OrderKind.MARKET:
            lower = max(lower, Fraction(spec.market_min_qty))
        if spec.min_notional is not None:
            price = self.mark if self.intent.order_kind is OrderKind.MARKET else self.price
            unit = (
                Fraction(spec.contract_size)
                if spec.contract_size is not None
                else Fraction(price) * Fraction(self.scale)
            )
            lower = max(lower, Fraction(spec.min_notional) / unit)
        quantity = _exact(max(1, (lower / Fraction(self.step)).__ceil__()) * Fraction(self.step))
        _require(
            quantity <= spec.max_qty
            and (self.intent.order_kind is not OrderKind.MARKET or quantity <= spec.market_max_qty),
            RiskCode.SIZE_BELOW_MINIMUM,
        )
        self.request_quantity = quantity
        family = self.limits.family_limits(spec.family)
        top = min(
            self.limits.max_leverage,
            family.max_leverage,
            self.bound.max_leverage,
            self.intent.leverage_request or self.limits.max_leverage,
            50,
        )
        failure, layer = RiskCode.SIZE_BELOW_MINIMUM, ScopeKind.VENUE
        for leverage in range(1, top + 1):
            try:
                capped = self._caps(leverage, point_quantity=quantity)
                self._fences(quantity, leverage)
                sized = _Sized(
                    quantity,
                    leverage,
                    *self._liquidation(quantity, leverage),
                    capped.caps,
                    None,
                    aggregate=capped.aggregate,
                )
                self._check_minimum(sized)
            except _RefusedError as error:
                failure, layer = error.code, error.scope or ScopeKind.VENUE
            else:
                return sized
        raise _RefusedError(failure, layer)

    def search(self) -> _Sized:
        family = self.limits.family_limits(self.spec.family)
        top = min(
            self.limits.max_leverage,
            family.max_leverage,
            self.bound.max_leverage,
            self.intent.leverage_request or self.limits.max_leverage,
            50,
        )
        levels = range(1, top + 1)
        if self.management:
            return self._management_size(top)
        if self.intent.action is IntentAction.ADD:
            held = _present(self.held)
            _require(held.leverage <= top, RiskCode.LIMIT_LEVERAGE)
            levels = range(held.leverage, held.leverage + 1)
        best: _Sized | None = None
        found: dict[int, _Sized] = {}
        failure, layer = RiskCode.SIZE_BELOW_MINIMUM, ScopeKind.VENUE
        for leverage in levels:
            sized = self._sized_at(leverage)
            if isinstance(sized, _Sized):
                found[leverage] = sized
                if best is None or sized.quantity > best.quantity:
                    best = sized
            elif sized is not None:
                failure, layer = sized
        if best is None:
            raise _RefusedError(failure, layer)
        self._check_minimum(best)
        return self._kept_leverage(best, found)

    def _kept_leverage(self, best: _Sized, found: Mapping[int, _Sized]) -> _Sized:
        """OP2 item 6 (Q10), FAST-class entries that open a trade only: when the symbol's current
        leverage L_cur (the guard facts' ``leverage_in_force``, the exchange read the guard signs
        against) lies in [L*, L_hi], keep L_cur, so no settings write is needed at fire. L* is the
        leverage the search chose (the lowest with the largest size) and L_hi the highest leverage
        whose size is still that largest one; the size at L_cur passed every cap, fence and the
        liquidation requirement at L_cur (``_sized_at``) and equals the size at L*, so every limit
        holds and the approved quantity is unchanged. Anything else keeps L*."""
        if not self.intent.fast_budget or self.intent.action not in NEW_TRADE_ACTIONS:
            return best
        current = self.facts.leverage_in_force.get(self.spec.symbol)
        highest = max(level for level, row in found.items() if row.quantity == best.quantity)
        kept = None if current is None else found.get(current)
        if (
            current is None
            or not best.leverage <= current <= highest
            or kept is None
            or kept.quantity != best.quantity
        ):
            return best
        return kept

    def _sized_at(self, leverage: int) -> _Sized | tuple[RiskCode, ScopeKind] | None:
        """The largest size at ``leverage`` within both layers' caps, the venue's fences and the
        liquidation buffer; else the refusal that leaves no size (its code and the layer of its
        limit), or None when no code is named."""
        capped = self._caps(leverage)
        upper, binding, scope = capped.quantity, capped.binding, capped.scope
        count = int(Fraction(upper) / Fraction(self.step))
        if count <= 0:
            return None if binding is None else (binding, scope)
        low, high = 0, count
        chosen: tuple[LiquidationEstimate, Decimal | None, Decimal] | None = None
        last_code: RiskCode | None = None
        while low < high:
            midpoint = high if low == 0 and high == count else (low + high + 1) // 2
            quantity = _down(Fraction(midpoint) * Fraction(self.step), self.step)
            try:
                self._fences(quantity, leverage)
                answer = self._liquidation(quantity, leverage)
            except _RefusedError as error:
                high, last_code = midpoint - 1, error.code
            else:
                low, chosen = midpoint, answer
        if low <= 0:
            # The fences and the liquidation buffer belong to the venue that pays.
            return None if last_code is None else (last_code, ScopeKind.VENUE)
        quantity = _down(Fraction(low) * Fraction(self.step), self.step)
        if quantity < capped.floor:
            # The AGGREGATE net is beyond its limit: an entry against it that leaves it beyond
            # is refused by the AGGREGATE net cap, as the verifier refuses it.
            return RiskCode.LIMIT_ACCOUNT_EXPOSURE, ScopeKind.AGGREGATE
        if chosen is None:
            self._fences(quantity, leverage)
            chosen = self._liquidation(quantity, leverage)
        if low < count:
            # The fences and the liquidation buffer belong to the venue that pays.
            binding, scope = _quantity_binding(last_code), ScopeKind.VENUE
        return _Sized(quantity, leverage, *chosen, capped.caps, binding, scope, capped.aggregate)

    def _check_minimum(self, best: _Sized) -> None:
        _require(
            best.quantity >= self.spec.min_qty
            and (
                self.intent.order_kind is not OrderKind.MARKET
                or best.quantity >= self.spec.market_min_qty
            ),
            RiskCode.SIZE_BELOW_MINIMUM,
        )
        if self.spec.min_notional is not None:
            price = self.mark if self.intent.order_kind is OrderKind.MARKET else self.price
            minimum_notional = Fraction(best.quantity) * (
                Fraction(self.spec.contract_size)
                if self.spec.contract_size is not None
                else Fraction(price) * Fraction(self.scale)
            )
            _require(
                minimum_notional >= Fraction(self.spec.min_notional), RiskCode.SIZE_BELOW_MINIMUM
            )

    def _management_size(self, top: int) -> _Sized:
        held = _present(self.held)
        _require(held.leverage <= top, RiskCode.LIMIT_LEVERAGE)
        capped = self._caps(held.leverage)
        if capped.quantity < held.quantity:
            raise _RefusedError(capped.binding or RiskCode.LIMIT_RISK_PER_TRADE, capped.scope)
        if held.quantity < capped.floor:
            raise _RefusedError(RiskCode.LIMIT_ACCOUNT_EXPOSURE, ScopeKind.AGGREGATE)
        _require(
            Fraction(self.loss_unit) * Fraction(held.quantity)
            <= Fraction(self.fraction) * Fraction(self.base),
            RiskCode.LIMIT_RISK_PER_TRADE,
        )
        self._fences(held.quantity, held.leverage)
        return _Sized(
            held.quantity,
            held.leverage,
            *self._liquidation(held.quantity, held.leverage),
            capped.caps,
            None,
            aggregate=capped.aggregate,
        )

    def answer(self, sized: _Sized) -> GateAnswer:
        if self.management:
            return self._protection_answer(sized)
        intent, spec, policy = self.intent, self.spec, self.policy
        if not (intent.protection is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        if not (intent.protection.stop is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        if not (self.market.mark is not None):
            raise _RefusedError(RiskCode.CALC_FAILURE)
        clipped = sized.quantity < self.request_quantity
        binding = (sized.binding or RiskCode.LIMIT_RISK_PER_TRADE) if clipped else None
        codes = catalogue_order((RiskCode.SIZE_CLIPPED, binding)) if binding is not None else ()
        uses = tuple(
            LimitUse(
                code=cap.code,
                used=_up(Fraction(cap.used) + _cap_use(cap, sized.quantity)),
                limit=cap.limit,
                headroom_after=_down(
                    Fraction(cap.limit) - Fraction(cap.used) - _cap_use(cap, sized.quantity)
                ),
                binding_scope=layer,
            )
            for layer, rows in (
                (self.state.scope.kind, sized.caps),
                (ScopeKind.AGGREGATE, sized.aggregate),
            )
            for cap in rows
            if cap.used >= 0
        )
        notional = _up(Fraction(sized.quantity) * Fraction(self.unit_notional))
        loss = self._trade_loss(sized.quantity)
        internal_policy = replace(policy, dry_run=False)
        verdict = _verdict(
            intent,
            self.inputs,
            self.limits,
            effect=IntentEffect.RISK_INCREASING,
            codes=codes,
            policy=internal_policy,
            derived=self.derived,
            aggregate=self.aggregate,
            gates=self.gates,
            decision=VerdictDecision.APPROVED_CLIPPED if clipped else VerdictDecision.APPROVED,
            binding_constraint=binding,
            binding_scope=sized.scope if clipped else self.state.scope.kind,
            approved_quantity=sized.quantity,
            approved_notional_usd=notional,
            approved_notional_fraction=_ratio(Fraction(notional) / Fraction(self.base), up=True),
            effective_leverage=sized.leverage,
            margin_type=MarginType.ISOLATED,
            margin_asset=spec.margin_asset,
            max_loss_fraction=_ratio(Fraction(loss) / Fraction(self.base), up=True),
            worst_case_loss_r=_ratio(
                Fraction(loss) / (Fraction(self.fraction) * Fraction(self.base)), up=True
            ),
            liq_price_estimate=sized.liquidation.price,
            liq_distance_fraction=sized.distance,
            liq_required_fraction=sized.requirement,
            utilization=uses,
            valid_until_utc_ns=_intent_valid_until(
                intent, self.inputs.now_utc_ns, policy.verdict_max_age_ns
            ),
            reservation_id=None if policy.dry_run else policy.reservation_id,
            used_risk_trace=self.used_risk_trace,
        )
        levels = tuple(
            TakeProfitPlan(
                order_type="TAKE_PROFIT_MARKET",
                trigger_price=price_on_tick(
                    row.trigger_price,
                    spec.tick,
                    TickRounding.DOWN if self.sign > 0 else TickRounding.UP,
                ),
                quantity=floor_to_step(
                    _down(Fraction(sized.quantity) * Fraction(row.fraction_of_position)), spec.step
                ),
            )
            for row in intent.protection.take_profits
            if floor_to_step(
                _down(Fraction(sized.quantity) * Fraction(row.fraction_of_position)), spec.step
            )
            > 0
        )
        approval = ApprovedOrderIntent(
            intent_id=intent.intent_id,
            verdict_hash=verdict.verdict_hash,
            book=intent.book,
            symbol=spec.symbol,
            venue=spec.venue,
            family=spec.family,
            side=OrderSide.BUY if self.sign > 0 else OrderSide.SELL,
            quantity=sized.quantity,
            quantity_step=spec.step,
            order_kind=OrderKind.LIMIT,
            entry_price=self.price,
            price_tick=spec.tick,
            time_in_force=intent.time_in_force or TimeInForce.IOC,
            stop=StopPlan(
                order_type="STOP_MARKET",
                trigger_price=self.stop,
                working_type=intent.protection.stop.working_type,
                close_position=True,
                quantity=None,
            ),
            take_profits=levels,
            reduce_only=False,
            target_leverage=sized.leverage,
            target_margin_type=MarginType.ISOLATED,
            margin_asset=spec.margin_asset,
            preconditions=()
            if self.held is not None
            else (SettingPrecondition.FLAT_FOR_MARGIN_TYPE_CHANGE,),
            limit_set_hash=self.limits.content_hash,
            inputs_hash=verdict.inputs_hash,
            reservation_id=verdict.reservation_id,
            valid_until_utc_ns=_intent_valid_until(
                intent, self.inputs.now_utc_ns, policy.verdict_max_age_ns
            ),
            used_risk_trace=self.used_risk_trace,
            provenance=ApprovalProvenance(
                origin=intent.origin,
                reference_symbol=intent.reference_symbol,
                authority_ref=intent.authority_ref,
                authority_kind=intent.authority_kind,
                declared_stop=self.raw_stop,
                worst_entry_price=self.price,
                ceiling_set_sha256=self.ceiling.sha256,
                guard_snapshot_sha256=guard_snapshot_hash(self.guard),
                guard_facts_seq=self.guard.facts_seq,
                mark_event_ms=self.market.mark.as_of_utc_ns // 1_000_000,
                bracket_sha256=self.bound.bracket_sha256,
            ),
        ).sealed()
        result = GateAnswer(verdict=verdict, approval=approval)
        from trader_domain.risk_verify import (  # noqa: PLC0415
            verify_approval,
            verify_minimum_approval,
        )

        verify = verify_minimum_approval if self.minimum_query else verify_approval
        _require(
            verify(
                intent,
                self.inputs,
                self.limits,
                self.state,
                self.derived,
                internal_policy,
                result,
                aggregate=self.aggregate,
            )
        )
        if policy.dry_run:
            public = verdict.model_copy(update={"dry_run": True, "reservation_id": None})
            return GateAnswer(verdict=public, approval=None)
        return result

    def _protection_answer(self, sized: _Sized) -> GateAnswer:
        """A management payload cannot become a new entry, position or reservation."""
        held = _present(self.held)
        protection = _present(self.intent.protection)
        stop = _present(protection.stop)
        _require(stop.working_type is WorkingType.MARK_PRICE, RiskCode.ACCOUNT_MODE_UNSUPPORTED)
        internal_policy = replace(self.policy, dry_run=False, reservation_id=None)
        verdict = _verdict(
            self.intent,
            self.inputs,
            self.limits,
            effect=IntentEffect.RISK_INCREASING,
            codes=(),
            policy=internal_policy,
            derived=self.derived,
            aggregate=self.aggregate,
            gates=self.gates,
            management_action=IntentAction.MOVE_PROTECTION,
            approved_quantity=held.quantity,
            effective_leverage=held.leverage,
            margin_type=held.margin_type,
            margin_asset=held.margin_asset,
            max_loss_fraction=_ratio(
                Fraction(held.quantity) * Fraction(self.loss_unit) / Fraction(self.base), up=True
            ),
            liq_price_estimate=sized.liquidation.price,
            liq_distance_fraction=sized.distance,
            liq_required_fraction=sized.requirement,
            binding_scope=self.state.scope.kind,
            valid_until_utc_ns=_intent_valid_until(
                self.intent, self.inputs.now_utc_ns, self.policy.verdict_max_age_ns
            ),
        )
        levels = []
        for level in protection.take_profits:
            quantity = floor_to_step(
                _exact(Fraction(held.quantity) * Fraction(level.fraction_of_position)),
                self.spec.step,
            )
            if quantity > 0:
                levels.append(
                    TakeProfitPlan(
                        order_type="TAKE_PROFIT_MARKET",
                        quantity=quantity,
                        trigger_price=price_on_tick(
                            level.trigger_price,
                            self.spec.tick,
                            TickRounding.DOWN if self.sign > 0 else TickRounding.UP,
                        ),
                    )
                )
        mark = _present(self.market.mark)
        provenance = ApprovalProvenance(
            origin=self.intent.origin,
            reference_symbol=self.intent.reference_symbol,
            authority_ref=self.intent.authority_ref,
            authority_kind=self.intent.authority_kind,
            declared_stop=self.raw_stop,
            worst_entry_price=self.mark,
            ceiling_set_sha256=self.ceiling.sha256,
            guard_snapshot_sha256=guard_snapshot_hash(self.guard),
            guard_facts_seq=self.guard.facts_seq,
            mark_event_ms=mark.as_of_utc_ns // 1_000_000,
            bracket_sha256=self.bound.bracket_sha256,
        )
        approval = ApprovedProtectionIntent(
            intent_id=self.intent.intent_id,
            verdict_hash=verdict.verdict_hash,
            book=self.intent.book,
            symbol=self.spec.symbol,
            venue=self.spec.venue,
            family=self.spec.family,
            trade_ref=self.intent.trade_ref,
            position_side=held.direction,
            held_quantity=held.quantity,
            quantity_step=self.spec.step,
            price_tick=self.spec.tick,
            stop=StopPlan(
                order_type="STOP_MARKET",
                trigger_price=self.stop,
                working_type=stop.working_type,
                close_position=True,
                quantity=None,
            ),
            take_profits=tuple(levels),
            held_leverage=held.leverage,
            held_margin_type=held.margin_type,
            margin_asset=held.margin_asset,
            limit_set_hash=self.limits.content_hash,
            inputs_hash=verdict.inputs_hash,
            valid_until_utc_ns=_intent_valid_until(
                self.intent, self.inputs.now_utc_ns, self.policy.verdict_max_age_ns
            ),
            provenance=provenance,
        ).sealed()
        result = GateAnswer(verdict=verdict, approval=None, protection_approval=approval)
        from trader_domain.risk_verify import verify_approval  # noqa: PLC0415

        _require(
            verify_approval(
                self.intent,
                self.inputs,
                self.limits,
                self.state,
                self.derived,
                internal_policy,
                result,
                aggregate=self.aggregate,
            )
        )
        if self.policy.dry_run:
            return GateAnswer(verdict=verdict.model_copy(update={"dry_run": True}), approval=None)
        return result


class _MinimumEntryCase(_EntryCase):
    """Private fixed-quantity query context; the ordinary context remains default."""

    minimum_query = True


def _entry(  # noqa: PLR0913 - the six operands, the gates and the AGGREGATE scope (MV14b)
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    gates: GateReport,
    *,
    aggregate: AggregateContext | None = None,
) -> GateAnswer:
    codes = _early_codes(intent, inputs, limits, state, policy)
    if codes:
        return GateAnswer(
            verdict=_verdict(
                intent,
                inputs,
                limits,
                effect=IntentEffect.RISK_INCREASING,
                codes=codes,
                policy=policy,
                derived=derived,
                aggregate=aggregate,
                gates=gates,
            ),
            approval=None,
        )
    try:
        case = _EntryCase(
            intent, inputs, limits, state, derived, policy, gates, aggregate=aggregate
        )
        return case.answer(case.search())
    except (_RefusedError, BookError, StatsError, AggregateError) as error:
        return GateAnswer(
            verdict=_verdict(
                intent,
                inputs,
                limits,
                effect=IntentEffect.RISK_INCREASING,
                codes=(error.code,),
                policy=policy,
                derived=derived,
                aggregate=aggregate,
                gates=gates,
                binding_scope=_refusal_scope(error, aggregate),
            ),
            approval=None,
        )


def _refusal_scope(error: Exception, aggregate: AggregateContext | None) -> ScopeKind | None:
    """The layer a refusal of the size search names on a decision with an AGGREGATE scope (the
    layer of the cap with no room, VENUE for a fence or the liquidation buffer); None without a
    scope, so a verdict with one venue is the P4 verdict byte for byte."""
    if aggregate is None or type(error) is not _RefusedError:
        return None
    return error.scope


def check_setting_change(
    inputs: RiskInputs,
    limits: RiskLimitSet,
    *,
    key: InstrumentKey,
    leverage: int,
    margin_type: MarginType,
) -> tuple[RiskCode, ...]:
    """Refuse an account change outside its exact caps, bracket or current position state."""
    spec = inputs.instrument(key)
    account = inputs.account(venue_of(key.segment))
    if spec is None or account is None or type(leverage) is not int:
        return (RiskCode.CALC_FAILURE,)
    codes: list[RiskCode] = []
    if margin_type is not MarginType.ISOLATED or margin_type not in limits.allowed_margin_types:
        codes.append(RiskCode.ACCOUNT_MODE_UNSUPPORTED)
    held = next((row for row in account.positions if row.key == key), None)
    if held is not None and (held.margin_type is not margin_type or leverage != held.leverage):
        codes.append(RiskCode.POSITION_CONFLICT)
    table = best_bracket_table(inputs.book, inputs.bracket_tables(key))
    maximum = min(limits.max_leverage, limits.family_limits(spec.family).max_leverage, 50)
    if table is None:
        codes.append(RiskCode.CALC_FAILURE)
    elif held is None:
        maximum = min(maximum, table.tiers[0].max_leverage)
    else:
        from trader_domain.risk_inputs import BracketBasis  # noqa: PLC0415

        size = Fraction(held.quantity)
        if table.basis is BracketBasis.NOTIONAL:
            size *= (
                Fraction(spec.contract_size)
                if spec.contract_size is not None
                else Fraction(held.entry_price) * Fraction(spec.contract_value or _ONE)
            )
        elif spec.contract_size is not None:
            size *= Fraction(spec.contract_size) / Fraction(held.entry_price)
        tier = bracket_for(table, _up(size))
        if tier is None:
            codes.append(RiskCode.LIMIT_LEVERAGE)
        else:
            maximum = min(maximum, tier.max_leverage)
    if not 1 <= leverage <= maximum:
        codes.append(RiskCode.LIMIT_LEVERAGE)
    return catalogue_order(set(codes))
