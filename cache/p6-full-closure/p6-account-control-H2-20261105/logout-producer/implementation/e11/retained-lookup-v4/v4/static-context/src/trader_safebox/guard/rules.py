"""GR-1's decision: classify a request's effect, then check it against his ceilings.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1: "Effect"; L_g; "Categorical means
    wrong against the facts core was shown" (the snapshot rule, QR-03, ADV-08); the checks G2 to
    G18, G6F, G6K and G9g as their decision parts; "Permission states"; GV-0; the fail-closed
    table), section 6.D (KRAKEN: G3's margin view, the FX latch and the Unified Wallet rule, G4,
    G6K, G7 and G15), SI AMENDMENT FV 2026-10-23 (the per-product Effect seam: a product that is
    OFF, unlicensed or not built is refused) and task SI1 (the public names classify_effect,
    check, Pending; data/ceilings.default.json).
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

The guard classifies every request itself and never trusts a declared effect; a declaration
that disagrees is GUARD.ENVELOPE_MISMATCH. A RISK_REDUCING request faces only the product seam,
the envelope and G18's CORE_REDUCE lane here (G1 and G13 belong to SI2 and SI5): it is NEVER
refused because of latches, authority, staleness, HALT or the canary.

The snapshot rule: the verdict always uses the guard's live view. A failure of G4's mark side,
G5, G6, G7, G14's entry block or G15's flat state is re-run on the cited snapshot (its E_v, its
steps, its canary cap, its registered authorities, now = its as_of_ns, the guard's own mark at
mark_event_ms and the cited bracket table, which equals the current one or the request is
BRACKET_CHANGED). It is CATEGORICAL only if it also fails there; otherwise its race twin:

=====================  ==================  ======================
rule                   categorical         race twin
=====================  ==================  ======================
G4 stop vs the mark    STOP_SIDE           STOP_SIDE_MARK
G5 authority           NO_BRAIN_AUTHORITY  NO_BRAIN_AUTHORITY_RACE
G6 per trade           RISK_PER_TRADE      RISK_PER_TRADE_RACE
G7 ceiling L <= 50     LEVERAGE            LEVERAGE_RACE
G7 buffer line         LIQUIDATION_BUFFER  LIQUIDATION_BUFFER_RACE
G14 (5) entry block    PROTECTION_FLOOR    PROTECTION_FLOOR_RACE
G15 flat state         SETTING             SETTING_NOT_FLAT
=====================  ==================  ======================

Code gaps (codes.py is append-only and holds no code for them; recorded for adoption): the
Kraken FX latch, the Unified Wallet rule and a product switch that is OFF or NOT_READY are
answered VIEW_STALE (race); a product that is not built is answered ALLOWLIST; the manual
book's 20-an-hour cap is answered RATE.

Pure: no I/O, no clock read (time is an input), no import outside the standard library and this
package.
"""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.guard.accounting import (
    HARD_LEVERAGE_MAX,
    ArmingDay,
    CoinPool,
    FastHeld,
    GapHeld,
    GapPending,
    HeldRisk,
    InverseLong,
    KrakenFlex,
    Leg,
    PendingRisk,
    PoolBalance,
    PoolTerms,
    TierTable,
    _guard_leverage_bound_exact,
    adverse_rate_exact,
    at_risk,
    coin_pool_k,
    coin_pool_low,
    daily_headroom,
    drawdown_headroom,
    fast_used,
    gap_terms,
    kraken_equity,
    kraken_pool,
    kraken_venue_max,
    leg_notional,
    tier_at,
    tier_size,
    venue_equity,
    w_exact_legs,
)
from trader_safebox.guard.cover import (
    Conditional,
    HeldPosition,
    cover_kept,
    is_cancel_sentinel,
    unprotected,
    valid_stop,
    valid_stops,
    whole_cover_price,
    x_pos,
)
from trader_safebox.guard.latches import LatchMachine
from trader_safebox.guard.money import (
    ONE,
    ZERO,
    GuardInputError,
    Side,
    UsdFactors,
    at_or_tighter,
    down,
    exact_decimal,
    nonnegative,
    on_loss_side,
    positive,
    rational,
    up,
    usd_factors,
    whole,
)
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.staleness import (
    MARK_MS,
    MARK_QUIET_GRACE_MS,
    NS_PER_MS,
    QUIET_INTERVAL_MS,
    CorrectedClock,
    SignedSince,
    VenueFreshness,
    VenueSnapshot,
    freshness_refusal,
)
from trader_safebox.guard.steps import LadderState, strict_json
from trader_safebox.wire import (
    AuthorityKind,
    AuthoritySide,
    BandToleranceRule,
    CeilingKey,
    CeilingView,
    Family,
    GateEffect,
    GateEnvelope,
    GateOrigin,
    HumanResume,
    HumanResumeKind,
    Ladder,
    LadderScope,
    MarginMode,
    PermissionState,
    RegisteredAuthority,
    Venue,
    VenueSwitchState,
)

NS_PER_SECOND: Final = 1_000_000_000
NS_PER_HOUR: Final = 3_600 * NS_PER_SECOND
BPS: Final = Fraction(1, 10_000)
BOOK_MAX_AGE_MS: Final = 3_000
"""G12: the guard's best ask and bid count only when at most 3 s old."""
TIERS_MAX_AGE_MS: Final = 3_600_000
"""G7: "A missing tier table, or one older than 1 h: VIEW_STALE" (6.D INSTRUMENTS_MAX_AGE_S)."""
KRAKEN_FX_MAX_AGE_MS: Final = 120_000
"""6.D FX latch: Kraken RISK_INCREASING is refused while |1 - p| >= B or p is older than 120 s."""
MANUAL_HOURLY_MAX: Final = 20
MANUAL_SYMBOLS_MAX: Final = 5
"""G5: the MANUAL book: at most 5 symbols per session and 20 risk-increasing orders an hour."""
CANARY_CAP_SHARE: Final = Fraction(1, 4)
CANARY_POSITIONS: Final = 2
"""G16: r_eff = max(0.25 x step_v, the venue minimum's risk), at most 2 canary positions."""
WINDOW_MS: Final = 60_000
CORE_REDUCE_MAX: Final = 300
CORE_WEIGHT_SHARE: Final = Fraction(1, 2)
"""G18: CORE_REDUCE's frozen 300 a minute; CORE at rate.ip_weight_fraction 0.5 of the pool."""
WEIGHT_POOLS: Final[Mapping[Venue, int]] = MappingProxyType(
    {Venue.BINANCE: 2_400, Venue.BYBIT: 600}
)
"""G18: the documented IP pools (Binance fapi + dapi 2,400 a minute; Bybit 600 per 5 s). KRAKEN has
no weight header: its CORE lane is the G13 pool (SI5). OKX's limits are per endpoint (G13)."""
GUARD_LANE_MAX: Final = 240
OPEN_ENTRY_CANCELS_MAX: Final = 30
BACKSTOP_LANE_MAX: Final = 120
"""G18's other Binance lanes (the bound by construction 1,200 + 240 + 300 + 30 + 120 < 2,400)."""
CEILINGS_FORMAT: Final = 1
FUTURES_FAMILIES: Final = frozenset(Family) - {Family.UNKNOWN}
"""SI AMENDMENT FV: the families built today; any other product is refused (FV11 adds its own)."""


# ---------------------------------------------------------------------------------------------
# His numbers: data/ceilings.default.json and the Kraken F_V of data/allowlist/kraken.json
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class CeilingDefaults:
    """The SI1 data file: his ten ceiling values, the gap-budget flag and the guard constants.
    f_v[KRAKEN] comes from kraken.json F_V (one source per venue)."""

    values: Mapping[CeilingKey, Decimal | MarginMode]
    gap_budget_on: bool
    f_v: Mapping[Venue, Decimal]
    slippage_allowance: Decimal
    m_min: Decimal
    band_tol: BandToleranceRule


def _decimal_field(value: object, name: str) -> Decimal:
    if not isinstance(value, str):
        raise GuardInputError(f"{name} is a decimal string")
    try:
        number = Decimal(value)
    except ArithmeticError:
        raise GuardInputError(f"{name} is not a decimal") from None
    nonnegative(number, name)
    return number


def kraken_f_v(document: bytes) -> Decimal:
    """F_V from the constants block of data/allowlist/kraken.json (6.D)."""
    constants = strict_json(document).get("constants")
    if not isinstance(constants, dict) or "F_V" not in constants:
        raise GuardInputError("kraken.json holds constants.F_V")
    return _decimal_field(constants["F_V"], "F_V")


def _ceiling_values(table: object) -> Mapping[CeilingKey, Decimal | MarginMode]:
    if not isinstance(table, dict) or set(table) != {key.value for key in CeilingKey}:
        raise GuardInputError("values holds exactly the ten ceiling keys")
    values: dict[CeilingKey, Decimal | MarginMode] = {}
    for key in CeilingKey:
        raw = table[key.value]
        if key is CeilingKey.MARGIN_MODE:
            if raw != MarginMode.ISOLATED.value:
                raise GuardInputError("MARGIN_MODE is ISOLATED")
            values[key] = MarginMode.ISOLATED
        else:
            values[key] = _decimal_field(raw, key.value)
    return MappingProxyType(values)


def parse_ceiling_defaults(document: bytes, kraken_document: bytes) -> CeilingDefaults:
    """data/ceilings.default.json read strictly; any missing or extra field is refused (the
    gap-budget flag is never read as OFF when it is absent)."""
    loaded = strict_json(document)
    expected = {
        "format",
        "document",
        "values",
        "guard",
        "f_v",
        "slippage_allowance",
        "m_min",
        "band_tol",
    }
    if set(loaded) != expected or loaded["format"] != CEILINGS_FORMAT:
        raise GuardInputError("ceilings.default.json has exactly its format-1 fields")
    guard = loaded["guard"]
    if not isinstance(guard, dict) or set(guard) != {"gap_budget"}:
        raise GuardInputError("guard holds exactly gap_budget")
    if type(guard["gap_budget"]) is not bool:
        raise GuardInputError("guard.gap_budget is true or false")
    fees = loaded["f_v"]
    venues = {Venue.BINANCE.value, Venue.BYBIT.value, Venue.OKX.value}
    if not isinstance(fees, dict) or set(fees) != venues:
        raise GuardInputError("f_v holds BINANCE, BYBIT and OKX; KRAKEN comes from kraken.json")
    f_v = {Venue(name): _decimal_field(fees[name], f"f_v {name}") for name in sorted(venues)}
    f_v[Venue.KRAKEN] = kraken_f_v(kraken_document)
    band = loaded["band_tol"]
    if not isinstance(band, dict) or set(band) != {"min_bps", "min_ticks"}:
        raise GuardInputError("band_tol holds min_bps and min_ticks")
    return CeilingDefaults(
        values=_ceiling_values(loaded["values"]),
        gap_budget_on=guard["gap_budget"],
        f_v=MappingProxyType(f_v),
        slippage_allowance=_decimal_field(loaded["slippage_allowance"], "slippage_allowance"),
        m_min=_decimal_field(loaded["m_min"], "m_min"),
        band_tol=BandToleranceRule(
            min_bps=_decimal_field(band["min_bps"], "min_bps"),
            min_ticks=whole(band["min_ticks"], "min_ticks"),
        ),
    )


# ---------------------------------------------------------------------------------------------
# The request, the view and the state (normalised by SI2 and SI6; read here only)
# ---------------------------------------------------------------------------------------------


class Action(StrEnum):
    """What a request does, after SI2 maps its venue form."""

    ENTRY = "ENTRY"
    CONDITIONAL = "CONDITIONAL"
    AMEND = "AMEND"
    CANCEL = "CANCEL"
    REPLACE_STOP = "REPLACE_STOP"
    LEVERAGE = "LEVERAGE"
    MARGIN_TYPE = "MARGIN_TYPE"
    MODE = "MODE"
    PNL_CURRENCY = "PNL_CURRENCY"


SETTING_ACTIONS: Final = frozenset(
    {Action.LEVERAGE, Action.MARGIN_TYPE, Action.MODE, Action.PNL_CURRENCY}
)


class OrderType(StrEnum):
    """A non-conditional order's type."""

    LIMIT = "LIMIT"
    MARKET = "MARKET"


class Role(StrEnum):
    """The client-id role (OWN_CLIENT_ID_RE): core's own, or sbox's backstops gps, gfl, gfd."""

    CORE = "CORE"
    GPS = "GPS"
    GFL = "GFL"
    GFD = "GFD"


class ModeTarget(StrEnum):
    """A mode write's target (G15: only one-way, net, ISOLATED_MARGIN are admitted)."""

    ONE_WAY = "ONE_WAY"
    NET = "NET"
    ISOLATED_MARGIN = "ISOLATED_MARGIN"
    HEDGE = "HEDGE"
    CROSS_MARGIN = "CROSS_MARGIN"
    PORTFOLIO_MARGIN = "PORTFOLIO_MARGIN"


ADMITTED_MODES: Final = frozenset({ModeTarget.ONE_WAY, ModeTarget.NET, ModeTarget.ISOLATED_MARGIN})
PNL_CURRENCY_USD: Final = "USD"


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardRequest:
    """One signed request as sbox will build it (SI2), in venue-neutral terms.

    ``side`` is the side of the position the request opens or adds to (an ENTRY BUY is LONG); for
    CANCEL, AMEND and REPLACE_STOP it is the side of the position the target protects, if any.
    ``size`` is the base quantity after the multiplier, or contracts for an inverse contract.
    ``conditional`` is the conditional order the request places (CONDITIONAL), the order as it
    will stand after an AMEND, or the new stop of REPLACE_STOP. ``target`` is the client id a
    CANCEL, AMEND or REPLACE_STOP acts on.
    """

    venue: Venue
    symbol: str
    coin: str
    product: str
    action: Action
    role: Role
    side: Side | None
    order_type: OrderType | None
    price: Decimal | None
    size: Decimal | None
    reduce_only: bool
    attached_stop: Decimal | None
    conditional: Conditional | None
    target: str | None
    leverage: int | None
    margin_mode: MarginMode | None
    mode_target: ModeTarget | None
    pnl_currency: str | None
    weight: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """The guard's own market view of one symbol (mark, book, funding)."""

    mark: Decimal
    mark_event_ms: int
    ask: Decimal | None
    ask_age_ms: int | None
    bid: Decimal | None
    bid_age_ms: int | None
    predicted_rate: Decimal
    last_rate: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class Instrument:
    """The guard's own instrument row (exchangeInfo, instrument lists, the Kraken market view)."""

    contract_size: Decimal | None
    tick: Decimal
    step: Decimal
    min_size: Decimal
    tiers: TierTable | None
    tiers_age_ms: int | None
    listed_at_ns: int
    quote_volume_24h: Decimal
    kraken_im_multiplier: Decimal | None


class LeverageSource(StrEnum):
    """Where L_g came from (QR-09): sbox's own signed write, its own read, or a FOREIGN change."""

    SBOX_WRITE = "SBOX_WRITE"
    SBOX_READ = "SBOX_READ"
    FOREIGN = "FOREIGN"


@dataclass(frozen=True, slots=True, kw_only=True)
class LeverageInForce:
    """L_g(v, symbol): None is UNKNOWN."""

    value: int | None
    source: LeverageSource


@dataclass(frozen=True, slots=True, kw_only=True)
class Holding:
    """An open position with the terms the guard keeps beside it."""

    position: HeldPosition
    pool_id: str
    arming: bool
    liquidation_price: Decimal | None
    entry_fee_usd: Decimal
    funding_reserve_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class Pending:
    """A PENDING entry signed by sbox and not yet filled or cancelled (A_v at W + F_next)."""

    symbol: str
    side: Side
    pool_id: str
    w_usd: Decimal
    f_next_usd: Decimal
    notional_usd: Decimal
    leverage: int
    arming: bool
    declared_stop: Decimal
    inverse: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class KrakenView:
    """KRAKEN's own terms (6.D): the flex record, p and its age, the margin view, the fee sample,
    the Unified Wallet rule, other collateral and the maker-protection hold."""

    flex: KrakenFlex
    p_last: Decimal | None
    p_age_ms: int | None
    unified_wallet_clear: bool
    unexpected_collateral: bool
    fee_sample: Decimal | None
    maker_protected_busy: bool
    pnl_usd_symbols: frozenset[str]
    """The Kraken symbols whose effective PnL currency is USD by sbox's own read (or its KR-W5)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OwnOrder:
    """A client id of ours in sbox's own view: open or not, and whether it is a resting
    RISK_INCREASING entry (G18: a cancel of one that is OPEN is always admitted)."""

    open: bool
    risk_increasing_entry: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueView:
    """Everything the guard knows of one venue, from its own reads and streams (SI6)."""

    venue: Venue
    switch: VenueSwitchState
    switch_reason: str | None = None
    permission: PermissionState
    fingerprint_approved: bool
    freshness: VenueFreshness
    pools: tuple[PoolBalance, ...]
    coin_pools: Mapping[str, CoinPool]
    kraken: KrakenView | None
    equity_adjustment_usd: Decimal
    estimated: bool
    day_start_usd: Decimal
    nav: NavLedger
    reference_usd: Decimal
    arming_day: ArmingDay
    holdings: tuple[Holding, ...]
    pending: tuple[Pending, ...]
    markets: Mapping[str, Market]
    instruments: Mapping[str, Instrument]
    leverage: Mapping[str, LeverageInForce]
    margin_modes: Mapping[str, MarginMode]
    resting: frozenset[str]
    unresolved: frozenset[str]
    own_orders: Mapping[str, OwnOrder]
    fresh: bool
    snapshot: VenueSnapshot | None
    since: SignedSince
    gap_snapshot_usd: Decimal | None
    journal_pairs: int


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardView:
    """The guard's live view of every connected venue and the global switches."""

    venues: Mapping[Venue, VenueView]
    live_on: bool
    halt: bool
    clock: CorrectedClock
    fx_basis: Decimal
    q24_usd: bool
    human_resumes: tuple[HumanResume, ...]
    authorities: Mapping[str, RegisteredAuthority]


@dataclass(frozen=True, slots=True, kw_only=True)
class ManualSession:
    """His open manual session (G5): its venues and symbols and the RI orders of the last hour."""

    venues: frozenset[Venue]
    symbols: frozenset[str]
    risk_increasing_last_hour: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WeightUse:
    """G18 per venue IP pool: used weight (max of sbox's 60 s sum and the last header),
    CORE_REDUCE's own 60 s sum, and the end of an after-429 hold in exchange ms, or None."""

    used: int
    core_reduce_used: int
    hold_until_ms: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardState:
    """The guard's own state that is not a venue read: the latches, the G18 lanes, his manual
    session, and the published-facts age limit."""

    latches: LatchMachine
    weight: Mapping[Venue, WeightUse]
    manual: ManualSession | None
    facts_max_age_ms: int


class CanaryPolicy(StrEnum):
    """His canary.other_venues (Q7): trade at the cap (default) or pause."""

    TRADE_AT_CAP = "TRADE_AT_CAP"
    PAUSE = "PAUSE"


@dataclass(frozen=True, slots=True, kw_only=True)
class CanaryState:
    """G16: whether a CORE release is in CANARY, its evidence venue, whether the drill set's slot
    is still reserved, the policy for the other venues and the positions opened under it."""

    active: bool
    evidence_venue: Venue | None
    drill_slot_reserved: bool
    other_venues: CanaryPolicy
    opened: Mapping[Venue, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class CitedVenue:
    """What the cited snapshot held for a venue (sbox keeps it with the published GuardFacts)."""

    equity_usd: Decimal
    risk_step: Decimal
    canary_cap: Decimal | None
    unprotected: bool
    flat_symbols: frozenset[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class CitedFacts:
    """A GuardFacts snapshot sbox published (looked up by guard_facts_sha256 and facts_seq)."""

    as_of_ns: int
    venues: Mapping[Venue, CitedVenue]
    authorities: Mapping[str, RegisteredAuthority]
    manual: ManualSession | None


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkTick:
    """One of the guard's own mark ticks, keyed by the exchange event time."""

    event_ms: int
    mark: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkHistory:
    """The 10 s ring of the guard's own mark ticks per (venue, symbol)."""

    ticks: Mapping[tuple[Venue, str], tuple[MarkTick, ...]]

    def at(self, venue: Venue, symbol: str, event_ms: int) -> Decimal | None:
        """The guard's own mark at ``event_ms``: the newest tick at or before it within G3's
        mark-freshness window (3 s, or the venue's quiet interval + 2 s); None if there is none."""
        quiet = QUIET_INTERVAL_MS.get(venue)
        window = MARK_MS if quiet is None else max(MARK_MS, quiet + MARK_QUIET_GRACE_MS)
        best: MarkTick | None = None
        for tick in self.ticks.get((venue, symbol), ()):
            if tick.event_ms <= event_ms and event_ms - tick.event_ms <= window:
                best = tick if best is None or tick.event_ms > best.event_ms else best
        return None if best is None else best.mark


class Verdict(StrEnum):
    """PASS or REFUSED (the guard never edits or sizes a request)."""

    PASS = "PASS"  # noqa: S105 - the verdict word of 6.A section 1, not a password
    REFUSED = "REFUSED"


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardDecision:
    """The answer: PASS, or REFUSED with its GUARD code and kind (and retry_after_ms for G18)."""

    verdict: Verdict
    code: GuardCode | None
    kind: RefusalKind | None
    effect: GateEffect
    retry_after_ms: int | None


def _passed(effect: GateEffect) -> GuardDecision:
    return GuardDecision(
        verdict=Verdict.PASS, code=None, kind=None, effect=effect, retry_after_ms=None
    )


def _refused(
    code: GuardCode, effect: GateEffect, retry_after_ms: int | None = None
) -> GuardDecision:
    return GuardDecision(
        verdict=Verdict.REFUSED,
        code=code,
        kind=kind_of(code),
        effect=effect,
        retry_after_ms=retry_after_ms if kind_of(code) is RefusalKind.RACE else None,
    )


# ---------------------------------------------------------------------------------------------
# Effect (GR-1 "Effect"; SI AMENDMENT FV's per-product seam)
# ---------------------------------------------------------------------------------------------


def _holding(venue: VenueView, symbol: str) -> Holding | None:
    for holding in venue.holdings:
        if holding.position.symbol == symbol:
            return holding
    return None


def _cover_change_effect(holding: Holding | None, after: tuple[Conditional, ...]) -> GateEffect:
    """G14 (3): a cancel or amend touching a cover order keeps whole cover at S*_pos (or a whole
    close of ours is in flight, or the position is flat): RISK_REDUCING; else RISK_INCREASING."""
    if holding is None or cover_kept(holding.position, after):
        return GateEffect.RISK_REDUCING
    return GateEffect.RISK_INCREASING


def _stops_without(position: HeldPosition, target: str | None) -> tuple[Conditional, ...]:
    return tuple(order for order in position.stops if order.client_id != target)


def _is_cover_order(holding: Holding | None, target: str | None) -> bool:
    if holding is None or target is None:
        return False
    return any(order.client_id == target for order in valid_stops(holding.position))


def _amend_effect(request: GuardRequest, holding: Holding | None) -> GateEffect:
    """An amend is judged by the order as it will stand after the amend; a zero or empty stop
    value is a CANCEL, never a tightening."""
    if request.conditional is None:
        if request.reduce_only:
            return GateEffect.RISK_REDUCING
        return GateEffect.RISK_INCREASING
    order = request.conditional
    if not is_cancel_sentinel(order) and not (order.reduce_only or order.whole):
        return GateEffect.RISK_INCREASING
    if holding is None or not _is_cover_order(holding, request.target):
        return GateEffect.RISK_REDUCING
    rest = _stops_without(holding.position, request.target)
    if is_cancel_sentinel(request.conditional):
        return _cover_change_effect(holding, rest)
    return _cover_change_effect(holding, (*rest, request.conditional))


def _replace_effect(request: GuardRequest, holding: Holding | None) -> GateEffect:
    """G14 (6): gate.replace_stop is RISK_REDUCING when new_stop is a VALID_STOP that covers the
    whole quantity at or tighter than S*_pos (or the position is flat)."""
    if holding is None:
        return GateEffect.RISK_REDUCING
    if request.conditional is None or is_cancel_sentinel(request.conditional):
        return GateEffect.RISK_INCREASING
    position, new = holding.position, request.conditional
    valid = valid_stop(
        new, side=position.side, declared_stop=position.declared_stop, mark=position.mark
    )
    if valid and cover_kept(position, (new,)):
        return GateEffect.RISK_REDUCING
    return GateEffect.RISK_INCREASING


def _cancel_effect(request: GuardRequest, holding: Holding | None) -> GateEffect:
    """A cancel of our own client id is RISK_REDUCING, except a cover stop of an open position
    (G14 (3))."""
    if holding is None or not _is_cover_order(holding, request.target):
        return GateEffect.RISK_REDUCING
    return _cover_change_effect(holding, _stops_without(holding.position, request.target))


def _conditional_effect(request: GuardRequest, holding: Holding | None) -> GateEffect:
    """A new reduce-only (or closePosition) conditional is RISK_REDUCING (it never counts as
    protection unless it is a VALID_STOP); a conditional entry is RISK_INCREASING."""
    del holding
    order = request.conditional
    if order is None or is_cancel_sentinel(order) or not (order.reduce_only or order.whole):
        return GateEffect.RISK_INCREASING
    return GateEffect.RISK_REDUCING


def _order_effect(request: GuardRequest, holding: Holding | None) -> GateEffect:
    """An order carrying the exchange-enforced reduceOnly flag is RISK_REDUCING."""
    del holding
    return GateEffect.RISK_REDUCING if request.reduce_only else GateEffect.RISK_INCREASING


_FUTURES_EFFECTS: Final[Mapping[Action, Callable[[GuardRequest, Holding | None], GateEffect]]] = (
    MappingProxyType(
        {
            Action.ENTRY: _order_effect,
            Action.CONDITIONAL: _conditional_effect,
            Action.CANCEL: _cancel_effect,
            Action.AMEND: _amend_effect,
            Action.REPLACE_STOP: _replace_effect,
        }
    )
)


def _futures_effect(request: GuardRequest, view: GuardView) -> GateEffect:
    if request.action in SETTING_ACTIONS:
        return GateEffect.SETTING
    holding = _holding(view.venues[request.venue], request.symbol)
    return _FUTURES_EFFECTS[request.action](request, holding)


_EFFECT_BY_PRODUCT: Final[Mapping[str, Callable[[GuardRequest, GuardView], GateEffect]]] = (
    MappingProxyType({family.value: _futures_effect for family in FUTURES_FAMILIES})
)
"""The per-product Effect seam (SI AMENDMENT FV; fv-design 7.8). FV11 adds the spot, margin,
option and event rows; until then every other product is unbuilt."""


def product_built(product: str) -> bool:
    """True for a product whose Effect rows exist (today: the futures families)."""
    return product in _EFFECT_BY_PRODUCT


def classify_effect(request: GuardRequest, view: GuardView) -> GateEffect:
    """The guard's own classification of ``request`` (never the declared effect).

    RISK_REDUCING: a cancel of our own client id except a cover stop of an open position; an order
    or algo carrying reduceOnly or closePosition (not a cancel sentinel); a cancel, amend or
    replace of a cover stop that leaves whole cover at S*_pos, or comes while a whole-position
    close of ours is in flight, or when the position is flat. SETTING: every leverage, margin
    type, mode and Kraken PnL-currency write. RISK_INCREASING: everything else. A product that is
    not built has no Effect rows: everything of it is RISK_INCREASING (and refused).
    """
    if request.venue not in view.venues:
        raise GuardInputError("the request names a venue the guard has no view of")
    effect = _EFFECT_BY_PRODUCT.get(request.product)
    if effect is None:
        return GateEffect.RISK_INCREASING
    return effect(request, view)


# ---------------------------------------------------------------------------------------------
# The basis of the snapshot rule: the live view, or the cited snapshot
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class _Basis:
    """What a snapshot-ruled check reads: E_v, the risk step, the canary cap, the authorities,
    his manual session, now, the guard's own mark, the G14 (5) state and the flat state."""

    equity: Fraction
    risk_step: Fraction
    canary_cap: Fraction | None
    authorities: Mapping[str, RegisteredAuthority]
    manual: ManualSession | None
    now_ns: int
    mark: Fraction | None
    unprotected: bool
    flat: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _Ctx:
    """Everything the checks of one request read (built once in ``check``)."""

    request: GuardRequest
    envelope: GateEnvelope | None
    view: GuardView
    venue: VenueView
    state: GuardState
    ceilings: CeilingView
    steps: LadderState
    canary: CanaryState
    cited: CitedFacts | None
    marks: MarkHistory
    effect: GateEffect


def _ceiling(ceilings: CeilingView, key: CeilingKey) -> Fraction:
    value = ceilings.values[key]
    if not isinstance(value, Decimal):
        raise GuardInputError(f"{key} holds a number")
    return rational(value, key.value)


def _venue_equity(venue: VenueView) -> Fraction:
    """E_v: KRAKEN min(collateralValue, marginEquity); else the pools; plus a negative
    estimated adjustment (6.D's unmatched negative residual)."""
    if venue.venue is Venue.KRAKEN:
        if venue.kraken is None:
            raise GuardInputError("a KRAKEN view holds its flex record")
        base = Fraction(kraken_equity(venue.kraken.flex))
    else:
        base = Fraction(venue_equity(venue.pools))
    adjustment = rational(venue.equity_adjustment_usd, "equity_adjustment")
    if adjustment > 0:
        raise GuardInputError("an equity adjustment only lowers E_v")
    return base + adjustment


def _canary_cap(ctx: _Ctx, step: Fraction, equity: Fraction) -> Fraction | None:
    """G16: max(0.25 x step_v, the risk of the venue's minimum order at the stop), never above
    the step; None when no canary is active."""
    if not ctx.canary.active:
        return None
    request, envelope = ctx.request, ctx.envelope
    instrument = ctx.venue.instruments.get(request.symbol)
    floor = CANARY_CAP_SHARE * step
    if instrument is None or envelope is None or envelope.declared_stop is None:
        return floor
    if request.price is None or equity <= 0:
        return floor
    leg = Leg(price=request.price, size=instrument.min_size, contract_size=instrument.contract_size)
    w_min = w_exact_legs((leg,), stop=envelope.declared_stop, f_v=_f_v(ctx), a=_a(ctx))
    return min(step, max(floor, w_min / equity))


def _live_basis(ctx: _Ctx) -> _Basis:
    venue = ctx.venue
    equity = _venue_equity(venue)
    step = Fraction(ctx.steps.step(venue.venue, Ladder.RISK_PER_TRADE))
    market = venue.markets.get(ctx.request.symbol)
    return _Basis(
        equity=equity,
        risk_step=step,
        canary_cap=_canary_cap(ctx, step, equity),
        authorities=ctx.view.authorities,
        manual=ctx.state.manual,
        now_ns=ctx.view.clock.now_ns,
        mark=None if market is None else Fraction(market.mark),
        unprotected=any(unprotected(h.position, ctx.view.clock.now_ns) for h in venue.holdings),
        flat=_flat(venue, ctx.request.symbol),
    )


def _cited_basis(ctx: _Ctx) -> _Basis | None:
    cited, envelope = ctx.cited, ctx.envelope
    if cited is None:
        return None
    venue = cited.venues.get(ctx.request.venue)
    if venue is None:
        return None
    mark = None
    if envelope is not None and envelope.mark_event_ms is not None:
        tick = ctx.marks.at(ctx.request.venue, ctx.request.symbol, envelope.mark_event_ms)
        mark = None if tick is None else Fraction(tick)
    return _Basis(
        equity=rational(venue.equity_usd, "cited equity"),
        risk_step=rational(venue.risk_step, "cited step"),
        canary_cap=None if venue.canary_cap is None else rational(venue.canary_cap, "cap"),
        authorities=cited.authorities,
        manual=cited.manual,
        now_ns=cited.as_of_ns,
        mark=mark,
        unprotected=venue.unprotected,
        flat=ctx.request.symbol in venue.flat_symbols,
    )


_RACE_TWINS: Final[Mapping[GuardCode, GuardCode]] = MappingProxyType(
    {
        GuardCode.STOP_SIDE: GuardCode.STOP_SIDE_MARK,
        GuardCode.NO_BRAIN_AUTHORITY: GuardCode.NO_BRAIN_AUTHORITY_RACE,
        GuardCode.RISK_PER_TRADE: GuardCode.RISK_PER_TRADE_RACE,
        GuardCode.LEVERAGE: GuardCode.LEVERAGE_RACE,
        GuardCode.LIQUIDATION_BUFFER: GuardCode.LIQUIDATION_BUFFER_RACE,
        GuardCode.PROTECTION_FLOOR: GuardCode.PROTECTION_FLOOR_RACE,
        GuardCode.SETTING: GuardCode.SETTING_NOT_FLAT,
    }
)


def _snapshot_ruled(
    ctx: _Ctx, rule: Callable[[_Ctx, _Basis], GuardCode | None]
) -> GuardCode | None:
    """Run ``rule`` on the live view; if it fails, re-run it on the cited snapshot: categorical
    only if it fails there too, otherwise the code's race twin."""
    code = rule(ctx, _live_basis(ctx))
    if code is None:
        return None
    twin = _RACE_TWINS.get(code)
    if twin is None:
        return code
    cited = _cited_basis(ctx)
    if cited is not None and rule(ctx, cited) is not None:
        return code
    return twin


# ---------------------------------------------------------------------------------------------
# Shared terms
# ---------------------------------------------------------------------------------------------


def _f_v(ctx: _Ctx) -> Decimal:
    fee = ctx.ceilings.f_v.get(ctx.request.venue)
    if fee is None:
        raise GuardInputError("CeilingView holds no f_v for the venue")
    return fee


def _a(ctx: _Ctx) -> Decimal:
    return ctx.ceilings.slippage_allowance


def _flat(venue: VenueView, symbol: str) -> bool:
    """G15: no position, no resting order of ours and no own request unresolved on ``symbol``."""
    return (
        _holding(venue, symbol) is None
        and symbol not in venue.resting
        and symbol not in venue.unresolved
    )


def _declared_stop(ctx: _Ctx) -> Fraction | None:
    stop = None if ctx.envelope is None else ctx.envelope.declared_stop
    return None if stop is None else positive(stop, "declared_stop")


def _legs(ctx: _Ctx) -> tuple[Leg, ...]:
    """The position's legs under its one declared stop: the held position (an ADD) and the new
    order."""
    request = ctx.request
    if request.price is None or request.size is None:
        raise GuardInputError("an entry has a price and a size")
    instrument = ctx.venue.instruments.get(request.symbol)
    contract_size = None if instrument is None else instrument.contract_size
    new = Leg(price=request.price, size=request.size, contract_size=contract_size)
    holding = _holding(ctx.venue, request.symbol)
    if holding is None:
        return (new,)
    held = holding.position
    old = Leg(price=held.entry, size=held.qty, contract_size=held.contract_size)
    return (old, new)


def _new_leg(ctx: _Ctx) -> Leg:
    return _legs(ctx)[-1]


def _w_position(ctx: _Ctx) -> Fraction:
    stop = None if ctx.envelope is None else ctx.envelope.declared_stop
    if stop is None:
        raise GuardInputError("W needs the declared stop")
    return w_exact_legs(_legs(ctx), stop=stop, f_v=_f_v(ctx), a=_a(ctx))


def _w_order(ctx: _Ctx) -> Fraction:
    """W of the new order alone (G9, G9g, G10 add it to A_v, which holds the held legs)."""
    stop = None if ctx.envelope is None else ctx.envelope.declared_stop
    if stop is None:
        raise GuardInputError("W needs the declared stop")
    return w_exact_legs((_new_leg(ctx),), stop=stop, f_v=_f_v(ctx), a=_a(ctx))


def _market(ctx: _Ctx) -> Market:
    market = ctx.venue.markets.get(ctx.request.symbol)
    if market is None:
        raise GuardInputError("no guard market view of the symbol")
    return market


def _instrument(ctx: _Ctx) -> Instrument:
    instrument = ctx.venue.instruments.get(ctx.request.symbol)
    if instrument is None:
        raise GuardInputError("no guard instrument row of the symbol")
    return instrument


def _f_next_of(ctx: _Ctx, legs: tuple[Leg, ...]) -> Fraction:
    market, side = _market(ctx), ctx.request.side
    if side is None:
        raise GuardInputError("an entry has a side")
    notional = sum((leg_notional(leg, Fraction(market.mark)) for leg in legs), ZERO)
    return notional * adverse_rate_exact(side, market.predicted_rate, market.last_rate)


def _r_eff(ctx: _Ctx, basis: _Basis) -> Fraction:
    """r_eff = min(RISK_PER_TRADE, v's guard step, the canary cap while in CANARY)."""
    caps = [_ceiling(ctx.ceilings, CeilingKey.RISK_PER_TRADE), basis.risk_step]
    if basis.canary_cap is not None:
        caps.append(basis.canary_cap)
    return min(caps)


def _pool_terms(
    venue: VenueView, *, q24_usd: bool, extra_long: InverseLong | None, a: Decimal
) -> tuple[PoolTerms, ...]:
    """The pools' U_p and K_p (K_p only for a coin pool under Q24 = USD)."""
    terms: list[PoolTerms] = []
    pools = venue.pools if venue.kraken is None else (kraken_pool(venue.kraken.flex),)
    for pool in pools:
        unrealized = exact_decimal(Fraction(pool.margin_balance_usd) - Fraction(pool.wallet_usd))
        k = Decimal(0)
        coin = venue.coin_pools.get(pool.pool_id)
        if coin is not None and q24_usd:
            longs = _inverse_longs(venue, pool.pool_id, extra_long)
            k = coin_pool_k(
                collateral_coin=coin.collateral_coin,
                index_usd=coin.index_usd,
                low=coin_pool_low(longs),
                a=a,
            )
        terms.append(PoolTerms(pool_id=pool.pool_id, unrealized_usd=unrealized, k_usd=k))
    return tuple(terms)


def _inverse_longs(
    venue: VenueView, pool_id: str, extra: InverseLong | None
) -> tuple[InverseLong, ...]:
    longs = [
        InverseLong(
            stop=h.position.s_star,
            pending=False,
            whole_cover=cover_kept(h.position, h.position.stops),
            liquidation_price=h.liquidation_price,
        )
        for h in venue.holdings
        if h.pool_id == pool_id
        and h.position.contract_size is not None
        and h.position.side is Side.LONG
    ]
    longs.extend(
        InverseLong(stop=p.declared_stop, pending=True, whole_cover=True, liquidation_price=None)
        for p in venue.pending
        if p.pool_id == pool_id and p.inverse and p.side is Side.LONG
    )
    if extra is not None:
        longs.append(extra)
    return tuple(longs)


def venue_at_risk(
    venue: VenueView, *, f_v: Decimal, a: Decimal, now_ns: int, q24_usd: bool
) -> Decimal:
    """A_v of one venue from the guard's own view (published as open_at_risk_usd)."""
    held = tuple(
        HeldRisk(
            pool_id=h.pool_id,
            x_pos_usd=x_pos(h.position, f_v=f_v, a=a, now_ns=now_ns),
            f_next_usd=_holding_f_next(venue, h),
        )
        for h in venue.holdings
    )
    pending = tuple(PendingRisk(w_usd=p.w_usd, f_next_usd=p.f_next_usd) for p in venue.pending)
    return at_risk(
        pools=_pool_terms(venue, q24_usd=q24_usd, extra_long=None, a=a), held=held, pending=pending
    )


def _holding_f_next(venue: VenueView, holding: Holding) -> Decimal:
    position = holding.position
    market = venue.markets.get(position.symbol)
    if market is None:
        raise GuardInputError("no guard market view of a held symbol")
    leg = Leg(price=position.entry, size=position.qty, contract_size=position.contract_size)
    notional = leg_notional(leg, Fraction(market.mark))
    return up(notional * adverse_rate_exact(position.side, market.predicted_rate, market.last_rate))


def _delta_k(ctx: _Ctx) -> Fraction:
    """ΔK = K_p after the order - K_p before (QR2-15): an inverse long entry of a coin pool."""
    request, venue = ctx.request, ctx.venue
    instrument = venue.instruments.get(request.symbol)
    stop = _declared_stop(ctx)
    if instrument is None or instrument.contract_size is None or request.side is not Side.LONG:
        return ZERO
    if stop is None or not ctx.view.q24_usd:
        return ZERO
    extra = InverseLong(
        stop=exact_decimal(stop), pending=True, whole_cover=True, liquidation_price=None
    )
    before = _pool_terms(venue, q24_usd=True, extra_long=None, a=_a(ctx))
    after = _pool_terms(venue, q24_usd=True, extra_long=extra, a=_a(ctx))
    return sum((Fraction(b.k_usd) for b in after), ZERO) - sum(
        (Fraction(b.k_usd) for b in before), ZERO
    )


# ---------------------------------------------------------------------------------------------
# The venue terms of the cross-venue sums (G8, G9, G9g, G10) under GV-0
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class _Terms:
    """One venue's exact terms: E (or the stale contribution E^snap - A^snap - W_since), A
    (0 when stale), R, E^day, the open pairs, F_used, the gap, the conv factors, estimated."""

    equity: Fraction
    at_risk: Fraction
    reference: Fraction
    day_start: Fraction
    pairs: frozenset[str]
    pair_count: int
    fast: Fraction
    gap: Fraction
    factors: UsdFactors
    estimated: bool


def _factors(view: GuardView, venue: VenueView) -> UsdFactors:
    if venue.kraken is None:
        return UsdFactors(equity=ONE, loss=ONE)
    age = venue.kraken.p_age_ms
    fresh = age is not None and age <= KRAKEN_FX_MAX_AGE_MS and venue.kraken.p_last is not None
    return usd_factors(p_last=venue.kraken.p_last, fresh=fresh, basis=view.fx_basis)


def _gap_of(venue: VenueView, f_v: Decimal) -> Fraction:
    """The venue's G9g gap terms: its positions' margins and fees and its pending entries (a
    stale venue: its snapshot's margins and fees plus every entry signed for it since)."""
    pending = tuple(
        GapPending(notional_usd=p.notional_usd, leverage=p.leverage, f_v=f_v) for p in venue.pending
    )
    if not venue.fresh and venue.gap_snapshot_usd is not None:
        return nonnegative(venue.gap_snapshot_usd, "gap snapshot") + Fraction(
            gap_terms(held=(), pending=pending)
        )
    held = tuple(
        GapHeld(
            isolated_margin_usd=h.position.isolated_margin_usd,
            liquidation_fee_usd=h.position.liquidation_fee_usd,
            entry_fee_usd=h.entry_fee_usd,
            funding_reserve_usd=h.funding_reserve_usd,
        )
        for h in venue.holdings
    )
    return Fraction(gap_terms(held=held, pending=pending))


def _venue_terms(ctx: _Ctx, venue: VenueView) -> _Terms:
    f_v = ctx.ceilings.f_v.get(venue.venue)
    if f_v is None:
        raise GuardInputError("CeilingView holds no f_v for a connected venue")
    factors = _factors(ctx.view, venue)
    gap = _gap_of(venue, f_v)
    if venue.fresh:
        pairs = frozenset(h.position.symbol for h in venue.holdings) | frozenset(
            p.symbol for p in venue.pending
        )
        equity = _venue_equity(venue)
        held = tuple(
            FastHeld(
                x_pos_usd=x_pos(
                    h.position,
                    f_v=f_v,
                    a=ctx.ceilings.slippage_allowance,
                    now_ns=ctx.view.clock.now_ns,
                ),
                arming=h.arming,
            )
            for h in venue.holdings
        )
        fast = Fraction(fast_used(day=venue.arming_day, held=held))
        fast += sum((Fraction(p.w_usd) for p in venue.pending if p.arming), ZERO)
        a_v = venue_at_risk(
            venue,
            f_v=f_v,
            a=ctx.ceilings.slippage_allowance,
            now_ns=ctx.view.clock.now_ns,
            q24_usd=ctx.view.q24_usd,
        )
        return _Terms(
            equity=equity,
            at_risk=Fraction(a_v),
            reference=rational(venue.reference_usd, "R_v"),
            day_start=rational(venue.day_start_usd, "E_day"),
            pairs=pairs,
            pair_count=len(pairs),
            fast=fast,
            gap=gap,
            factors=factors,
            estimated=venue.estimated,
        )
    return _stale_terms(venue, factors, gap)


def _stale_terms(venue: VenueView, factors: UsdFactors, gap: Fraction) -> _Terms:
    """GV-0 rules 3 and 4 (never mixed with the live mark)."""
    snapshot, since = venue.snapshot, venue.since
    if snapshot is None:
        return _Terms(
            equity=ZERO,
            at_risk=ZERO,
            reference=ZERO,
            day_start=ZERO,
            pairs=frozenset(),
            pair_count=whole(venue.journal_pairs, "journal_pairs"),
            fast=ZERO,
            gap=gap,
            factors=factors,
            estimated=True,
        )
    contribution = (
        Fraction(snapshot.equity_usd) - Fraction(snapshot.at_risk_usd) - Fraction(since.w_usd)
    )
    return _Terms(
        equity=contribution,
        at_risk=ZERO,
        reference=rational(snapshot.reference_usd, "R_snap"),
        day_start=ZERO,
        pairs=frozenset(),
        pair_count=snapshot.open_pairs + since.new_pairs,
        fast=Fraction(snapshot.fast_used_usd) + Fraction(since.arming_w_usd),
        gap=gap,
        factors=factors,
        estimated=True,
    )


def _all_terms(ctx: _Ctx) -> Mapping[Venue, _Terms]:
    return MappingProxyType({v: _venue_terms(ctx, view) for v, view in ctx.view.venues.items()})


def _total_room(ctx: _Ctx, terms: Mapping[Venue, _Terms]) -> Fraction:
    """T - sum A_v (USD pools through conv), the room left in the total check."""
    equity = sum((t.equity * t.factors.equity for t in terms.values()), ZERO)
    reference = sum((t.reference for t in terms.values()), ZERO)
    total = equity - (1 - _ceiling(ctx.ceilings, CeilingKey.TOTAL_LOSS)) * reference
    return total - sum((t.at_risk * t.factors.loss for t in terms.values()), ZERO)


# ---------------------------------------------------------------------------------------------
# The checks (RI = risk-increasing only)
# ---------------------------------------------------------------------------------------------


def _g3_switches(ctx: _Ctx) -> GuardCode | None:
    """G3: LIVE consent on, HALT off, the venue STARTED; then the freshness limits."""
    if not ctx.view.live_on:
        return GuardCode.LIVE_OFF
    if ctx.view.halt:
        return GuardCode.HALT
    if ctx.venue.switch is not VenueSwitchState.STARTED:
        return GuardCode.VENUE_STOPPED
    return freshness_refusal(ctx.request.venue, ctx.venue.freshness)


def _g3_kraken(ctx: _Ctx) -> GuardCode | None:
    """6.D: the FX latch, the Unified Wallet rule and other collateral (race kinds)."""
    kraken = ctx.venue.kraken
    if ctx.request.venue is not Venue.KRAKEN:
        return None
    if kraken is None:
        return GuardCode.VIEW_STALE
    if kraken.unexpected_collateral:
        return GuardCode.VIEW_UNEXPECTED_COLLATERAL
    basis = rational(ctx.view.fx_basis, "basis")
    age, p = kraken.p_age_ms, kraken.p_last
    if p is None or age is None or age > KRAKEN_FX_MAX_AGE_MS or abs(1 - Fraction(p)) >= basis:
        return GuardCode.VIEW_STALE
    request = ctx.request
    entry = request.action in {Action.ENTRY, Action.CONDITIONAL} and not request.reduce_only
    if entry and request.symbol not in kraken.pnl_usd_symbols:
        # 4.5 / 6.D: an entry whose effective PnL currency is not USD waits for sbox's KR-W5.
        return GuardCode.VIEW_STALE
    return None if kraken.unified_wallet_clear else GuardCode.VIEW_STALE


def _resumed_others(view: GuardView, venue: Venue, on_venues: set[Venue]) -> bool:
    for resume in view.human_resumes:
        covered = resume.kind is HumanResumeKind.WITHDRAW_PERMISSION_OTHERS
        if covered and venue in resume.scope and not on_venues & set(resume.scope):
            return True
    return False


def _g2_permissions(ctx: _Ctx) -> GuardCode | None:
    """G2: ON on any connected venue blocks every venue (unless his "the other exchanges are
    fine" covers this one); UNKNOWN blocks that venue only; an unapproved fingerprint too."""
    on = {v for v, view in ctx.view.venues.items() if view.permission is PermissionState.ON}
    venue = ctx.venue
    if venue.permission is PermissionState.UNKNOWN or not venue.fingerprint_approved:
        return GuardCode.PERMISSION
    if venue.venue in on or (on and not _resumed_others(ctx.view, venue.venue, on)):
        return GuardCode.PERMISSION
    return None


def _g4_shape(ctx: _Ctx) -> GuardCode | None:
    """G4 FORM: a LIMIT with a price and a size, never MARKET and never a conditional entry, on
    the side of the position it adds to."""
    request = ctx.request
    holding = _holding(ctx.venue, request.symbol)
    wrong = (
        request.action is Action.CONDITIONAL
        or (request.action is Action.AMEND and request.conditional is not None)
        or request.order_type is not OrderType.LIMIT
        or request.price is None
        or request.size is None
        or request.side is None
        or (holding is not None and holding.position.side is not request.side)
    )
    return GuardCode.FORM if wrong else None


def _g4_stop(ctx: _Ctx) -> GuardCode | None:
    """G4 STOP_SIDE: S strictly on the loss side of P, any attached stop at or tighter than S."""
    request, stop = ctx.request, _declared_stop(ctx)
    side, price = request.side, request.price
    if stop is None or side is None or price is None:
        return GuardCode.STOP_SIDE
    attached = request.attached_stop
    looser = attached is not None and not at_or_tighter(side, rational(attached, "a"), stop)
    if looser or not on_loss_side(side, stop, positive(price, "price")):
        return GuardCode.STOP_SIDE
    return None


def _g4_form(ctx: _Ctx) -> GuardCode | None:
    """G4 (categorical): the form, ISOLATED, then the stop side."""
    shape = _g4_shape(ctx)
    if shape is not None:
        return shape
    return _isolated(ctx) or _g4_stop(ctx)


def _isolated(ctx: _Ctx) -> GuardCode | None:
    """ISOLATED: the guard's own margin mode for the symbol, and the envelope's (compared, never
    trusted); KRAKEN: the symbol carries a maxLeverage in the guard's own margin view."""
    request, envelope = ctx.request, ctx.envelope
    if envelope is None or envelope.margin_type is not MarginMode.ISOLATED:
        return GuardCode.ISOLATED_ONLY
    if request.venue is Venue.KRAKEN:
        held = ctx.venue.leverage.get(request.symbol)
        return None if held is not None and held.value is not None else GuardCode.ISOLATED_ONLY
    mode = ctx.venue.margin_modes.get(request.symbol)
    return None if mode is MarginMode.ISOLATED else GuardCode.ISOLATED_ONLY


def _g4_mark(ctx: _Ctx, basis: _Basis) -> GuardCode | None:
    """G4 STOP_SIDE_MARK: S strictly on the loss side of the guard's mark."""
    stop, side = _declared_stop(ctx), ctx.request.side
    if stop is None or side is None or basis.mark is None:
        return GuardCode.STOP_SIDE
    return None if on_loss_side(side, stop, basis.mark) else GuardCode.STOP_SIDE


def _covers(authority: RegisteredAuthority, request: GuardRequest) -> bool:
    if request.side is None:
        return False
    side = AuthoritySide.LONG if request.side is Side.LONG else AuthoritySide.SHORT
    named = request.coin in authority.symbols or request.symbol in authority.symbols
    by_family = any(family.value == request.product for family in authority.families)
    excluded = request.coin in authority.excluded_symbols or (
        request.symbol in authority.excluded_symbols
    )
    return (
        (named or by_family)
        and not excluded
        and request.venue not in authority.exclude_venues
        and side in authority.sides
        and Fraction(authority.size_factor) <= 1
    )


def _g5_authority(ctx: _Ctx, basis: _Basis) -> GuardCode | None:
    """G5's decision part: AI book a registered authority covering coin and side (a DRILL at the
    venue minimum size); MANUAL book an open session covering venue and symbol."""
    envelope, request = ctx.envelope, ctx.request
    if envelope is None:
        return GuardCode.NO_BRAIN_AUTHORITY
    if envelope.origin is GateOrigin.MANUAL:
        session = basis.manual
        covered = (
            session is not None
            and len(session.symbols) <= MANUAL_SYMBOLS_MAX
            and request.venue in session.venues
            and request.symbol in session.symbols
        )
        return None if covered else GuardCode.NO_BRAIN_AUTHORITY
    ref = envelope.authority_ref
    authority = None if ref is None else basis.authorities.get(ref)
    if authority is None or authority.kind is not envelope.authority_kind:
        return GuardCode.NO_BRAIN_AUTHORITY
    if not _covers(authority, request):
        return GuardCode.NO_BRAIN_AUTHORITY
    if authority.kind is AuthorityKind.DRILL and not _venue_minimum(ctx):
        return GuardCode.NO_BRAIN_AUTHORITY
    return None


def _venue_minimum(ctx: _Ctx) -> bool:
    instrument = ctx.venue.instruments.get(ctx.request.symbol)
    size = ctx.request.size
    return instrument is not None and size is not None and size == instrument.min_size


def _g5_timing(ctx: _Ctx) -> GuardCode | None:
    """G5's race parts: now >= valid_until is AUTHORITY_EXPIRED; the manual 20-an-hour cap."""
    envelope = ctx.envelope
    if envelope is None:
        return None
    if envelope.origin is GateOrigin.MANUAL:
        session = ctx.state.manual
        busy = session is not None and session.risk_increasing_last_hour >= MANUAL_HOURLY_MAX
        return GuardCode.RATE if busy else None
    ref = envelope.authority_ref
    authority = None if ref is None else ctx.view.authorities.get(ref)
    if authority is not None and ctx.view.clock.now_ns >= authority.valid_until_utc_ns:
        return GuardCode.AUTHORITY_EXPIRED
    return None


def _is_drill(ctx: _Ctx) -> bool:
    envelope = ctx.envelope
    if envelope is None or envelope.authority_ref is None:
        return False
    authority = ctx.view.authorities.get(envelope.authority_ref)
    return authority is not None and authority.kind is AuthorityKind.DRILL and _venue_minimum(ctx)


def _g6k_fee(ctx: _Ctx) -> GuardCode | None:
    """G6K's decision part on KRAKEN: while the newest measured fee rate exceeds F_V, or before
    the first sample, only the DRILL book at the venue minimum size is signed."""
    kraken = ctx.venue.kraken
    if ctx.request.venue is not Venue.KRAKEN or kraken is None or _is_drill(ctx):
        return None
    sample = kraken.fee_sample
    if sample is None or rational(sample, "fee sample") > Fraction(_f_v(ctx)):
        return GuardCode.FEE_ABOVE_CEILING
    return None


def _g6_per_trade(ctx: _Ctx, basis: _Basis) -> GuardCode | None:
    """G6: W <= r_eff x E_v (an ADD sums its legs under its one declared stop)."""
    w = Fraction(up(_w_position(ctx)))
    budget = Fraction(down(_r_eff(ctx, basis) * basis.equity))
    return None if w <= budget else GuardCode.RISK_PER_TRADE


def _g6f_funding(ctx: _Ctx) -> GuardCode | None:
    """G6F: W + F_next(order) <= r_eff x E_v, phi_s the larger adverse rate (race only)."""
    basis = _live_basis(ctx)
    w = Fraction(up(_w_position(ctx) + _f_next_of(ctx, _legs(ctx))))
    budget = Fraction(down(_r_eff(ctx, basis) * basis.equity))
    return None if w <= budget else GuardCode.FUNDING_RESERVE


def _average_entry(legs: tuple[Leg, ...]) -> Fraction:
    """The averaged entry of an ADD: size-weighted (linear) or harmonic (inverse)."""
    sizes = sum((Fraction(leg.size) for leg in legs), ZERO)
    if legs[0].contract_size is None:
        return sum((Fraction(leg.size) * Fraction(leg.price) for leg in legs), ZERO) / sizes
    return sizes / sum((Fraction(leg.size) / Fraction(leg.price) for leg in legs), ZERO)


def _leverage_value(ctx: _Ctx) -> GuardCode | None:
    """L_g UNKNOWN: LEVERAGE_UNKNOWN; target_leverage != L_g: LEVERAGE_CHANGED when L_g came from a
    FOREIGN change, else ENVELOPE_MISMATCH (an sbox-signed write or sbox's own read)."""
    envelope = ctx.envelope
    held = ctx.venue.leverage.get(ctx.request.symbol)
    if held is None or held.value is None:
        return GuardCode.LEVERAGE_UNKNOWN
    if envelope is not None and envelope.target_leverage == held.value:
        return None
    if held.source is LeverageSource.FOREIGN:
        return GuardCode.LEVERAGE_CHANGED
    return GuardCode.ENVELOPE_MISMATCH


def _leverage_tiers(ctx: _Ctx) -> GuardCode | None:
    """A missing tier table, or one older than 1 h: VIEW_STALE; a table whose sha differs from
    the envelope's bracket_sha256: BRACKET_CHANGED."""
    instrument = ctx.venue.instruments.get(ctx.request.symbol)
    if instrument is None or instrument.tiers is None:
        return GuardCode.VIEW_STALE
    age = instrument.tiers_age_ms
    if age is None or age > TIERS_MAX_AGE_MS:
        return GuardCode.VIEW_STALE
    cited = None if ctx.envelope is None else ctx.envelope.bracket_sha256
    return None if cited == instrument.tiers.sha256 else GuardCode.BRACKET_CHANGED


def _leverage_race(ctx: _Ctx) -> GuardCode | None:
    """G7's race parts (and the categorical ENVELOPE_MISMATCH of an sbox-signed L_g)."""
    return _leverage_value(ctx) or _leverage_tiers(ctx)


def _g7_line(ctx: _Ctx, basis: _Basis) -> GuardCode | None:
    """G7: L = L_g <= min(50, his ceiling) (LEVERAGE) and L <= the buffer line at m_eff of the
    tier containing the position after the order (LIQUIDATION_BUFFER)."""
    del basis
    request = ctx.request
    held = ctx.venue.leverage[request.symbol]
    instrument = _instrument(ctx)
    stop = _declared_stop(ctx)
    if held.value is None or instrument.tiers is None or stop is None:
        return GuardCode.LEVERAGE
    cap = min(HARD_LEVERAGE_MAX, math.floor(_ceiling(ctx.ceilings, CeilingKey.LEVERAGE)))
    if held.value > cap:
        return GuardCode.LEVERAGE
    legs = _legs(ctx)
    bound = _guard_leverage_bound_exact(
        venue=request.venue,
        entry=_average_entry(legs),
        stop=stop,
        position_qty=sum((Fraction(leg.size) for leg in legs), ZERO),
        contract_size=None if legs[0].contract_size is None else Fraction(legs[0].contract_size),
        leverage=held.value,
        table=instrument.tiers,
        f_v=_f_v(ctx),
        m_min=ctx.ceilings.m_min,
        buffer_mult=math.floor(_ceiling(ctx.ceilings, CeilingKey.LIQ_BUFFER_MULT)),
        cap=cap,
    )
    if not bound.within_buffer or held.value > bound.l_max:
        return GuardCode.LIQUIDATION_BUFFER
    return None


def _kraken_venue_max(ctx: _Ctx, leverage: int | None) -> GuardCode | None:
    """KRAKEN caps L at floor(1 / (IM_t x extremeVolatilityInitialMarginMultiplier)) (race)."""
    if ctx.request.venue is not Venue.KRAKEN or leverage is None:
        return None
    instrument = ctx.venue.instruments.get(ctx.request.symbol)
    if instrument is None or instrument.tiers is None or instrument.kraken_im_multiplier is None:
        return GuardCode.VIEW_STALE
    table = instrument.tiers
    applicable = table.tiers[0]
    if ctx.effect is GateEffect.RISK_INCREASING:
        legs = _legs(ctx)
        size = tier_size(
            table,
            qty=sum((Fraction(leg.size) for leg in legs), ZERO),
            price=_average_entry(legs),
            contract_size=(
                None if legs[0].contract_size is None else Fraction(legs[0].contract_size)
            ),
            leverage=leverage,
        )
        applicable = tier_at(table, size)
    initial = applicable.initial_rate
    if initial is None:
        return GuardCode.VIEW_STALE
    maximum = kraken_venue_max(
        initial_rate=initial, extreme_multiplier=instrument.kraken_im_multiplier
    )
    return GuardCode.LEVERAGE_RACE if leverage > maximum else None


def _g8_count(ctx: _Ctx, terms: Mapping[Venue, _Terms]) -> GuardCode | None:
    """G8: distinct (venue, symbol) pairs with a position or a pending entry over ALL venues
    stay <= OPEN_POSITIONS; an ADD or a TWAP slice does not raise the count."""
    count = sum((t.pair_count for t in terms.values()), 0)
    new = ctx.request.symbol not in terms[ctx.request.venue].pairs
    limit = _ceiling(ctx.ceilings, CeilingKey.OPEN_POSITIONS)
    return GuardCode.OPEN_POSITIONS if new and count + 1 > limit else None


def _order_increment(ctx: _Ctx) -> Fraction:
    """W + ΔK + F_next of the new order (G9's increment)."""
    return _w_order(ctx) + _delta_k(ctx) + _f_next_of(ctx, (_new_leg(ctx),))


def _g9_headroom(ctx: _Ctx, terms: Mapping[Venue, _Terms], increment: Fraction) -> GuardCode | None:
    """G9: per venue A_v + W + ΔK + F_next <= min(D_v, H_v); over all venues
    sum A_v + W + ΔK + F_next <= T (stale venues per GV-0; USD pools through conv)."""
    venue, own = ctx.venue, terms[ctx.request.venue]
    if not venue.fresh:
        return GuardCode.VIEW_STALE
    equity = down(own.equity)
    daily = Fraction(
        daily_headroom(step=_daily_step(ctx), day_start=venue.day_start_usd, equity=equity)
    )
    drawdown = Fraction(
        drawdown_headroom(
            equity=equity,
            step=_drawdown_step(ctx),
            hwm_nav=venue.nav.hwm_nav,
            units=venue.nav.units,
        )
    )
    need = own.at_risk + increment
    if need > daily:
        return GuardCode.HEADROOM_DAILY
    if need > drawdown:
        return GuardCode.HEADROOM_DRAWDOWN
    if increment * own.factors.loss > _total_room(ctx, terms):
        return GuardCode.HEADROOM_TOTAL
    return None


def _daily_step(ctx: _Ctx) -> Decimal:
    step = ctx.steps.step(ctx.request.venue, Ladder.DAILY_LOSS)
    return down(min(Fraction(step), _ceiling(ctx.ceilings, CeilingKey.DAILY_LOSS)))


def _drawdown_step(ctx: _Ctx) -> Decimal:
    step = ctx.steps.step(ctx.request.venue, Ladder.DRAWDOWN)
    return down(min(Fraction(step), _ceiling(ctx.ceilings, CeilingKey.DRAWDOWN_FLATTEN)))


def _g9g_gap(ctx: _Ctx, terms: Mapping[Venue, _Terms]) -> GuardCode | None:
    """G9g (his flag, ON by default): sum of every venue's gap terms + this entry's
    q P / L_g + 2 f_v q P <= T."""
    if not ctx.ceilings.gap_budget_on:
        return None
    held = ctx.venue.leverage.get(ctx.request.symbol)
    if held is None or held.value is None:
        return GuardCode.LEVERAGE_UNKNOWN
    notional = leg_notional(_new_leg(ctx), positive(ctx.request.price, "price"))
    term = notional / held.value + 2 * Fraction(_f_v(ctx)) * notional
    equity = sum((t.equity * t.factors.equity for t in terms.values()), ZERO)
    reference = sum((t.reference for t in terms.values()), ZERO)
    total = equity - (1 - _ceiling(ctx.ceilings, CeilingKey.TOTAL_LOSS)) * reference
    used = sum((t.gap * t.factors.loss for t in terms.values()), ZERO)
    factor = terms[ctx.request.venue].factors.loss
    return GuardCode.HEADROOM_GAP if used + term * factor > total else None


def _arming(ctx: _Ctx) -> bool:
    envelope = ctx.envelope
    return envelope is not None and envelope.authority_kind is AuthorityKind.ARMING


def _g10_fast(ctx: _Ctx, terms: Mapping[Venue, _Terms]) -> GuardCode | None:
    """G10 (ARMING only): per venue F_used,v + W <= FAST_step x E_v^day; over all venues
    sum F_used + W <= FAST_step x sum E_v^day; FAST_step the single global fast ladder."""
    if not _arming(ctx):
        return None
    fast_step = min(
        Fraction(ctx.steps.step(LadderScope.GLOBAL, Ladder.FAST)),
        _ceiling(ctx.ceilings, CeilingKey.FAST_DAILY_LOSS),
    )
    w = _w_order(ctx)
    own = terms[ctx.request.venue]
    if own.fast + w > fast_step * own.day_start:
        return GuardCode.FAST_BUDGET
    used = sum((t.fast for t in terms.values()), ZERO)
    days = sum((t.day_start for t in terms.values()), ZERO)
    return GuardCode.FAST_BUDGET if used + w > fast_step * days else None


def _g11_latches(ctx: _Ctx) -> GuardCode | None:
    blocked = ctx.state.latches.blocks(ctx.request.venue, arming=_arming(ctx))
    return GuardCode.LATCHED if blocked else None


def _floor_tick(value: Fraction, tick: Fraction) -> Fraction:
    return math.floor(value / tick) * tick


def _ceil_tick(value: Fraction, tick: Fraction) -> Fraction:
    return math.ceil(value / tick) * tick


def _book_side(price: Decimal | None, age: int | None) -> Fraction | None:
    if price is None or age is None or age > BOOK_MAX_AGE_MS:
        return None
    return positive(price, "book price")


def band_tolerance(
    rule: Decimal | BandToleranceRule, *, tick: Fraction, mark: Fraction
) -> Fraction:
    """tol = band_tol_bps = max(5 bps, 2 ticks) as a fraction of the mark (QR2-16)."""
    if isinstance(rule, BandToleranceRule):
        return max(Fraction(rule.min_bps) * BPS, rule.min_ticks * tick / mark)
    return Fraction(rule) * BPS


@dataclass(frozen=True, slots=True, kw_only=True)
class Band:
    """G12's inputs for one priced entry: the guard's mark and fresh book, the tick, his
    slippage cap and spread limit for the family (bps) and the tolerance rule."""

    side: Side
    price: Decimal
    mark: Decimal
    ask: Decimal | None
    ask_age_ms: int | None
    bid: Decimal | None
    bid_age_ms: int | None
    tick: Decimal
    cap_bps: Decimal
    spread_bps: Decimal
    tolerance: Decimal | BandToleranceRule


def band_admits(band: Band) -> bool:
    """G12 worst-price limit, adverse side only (QR-16, CA-11, ATK-18): BUY P <= max(mark_g,
    ask_g) x (1 + cap + tol) AND P <= mark_g x (1 + cap + tol + sp), buy bounds floored to the
    tick; SELL P >= min(mark_g, bid_g) x (1 - cap - tol) AND P >= mark_g x (1 - cap - tol - sp),
    sell bounds raised to the tick. ask_g and bid_g count only when at most 3 s old. A buy below
    its reference or a sell above it is never refused here."""
    mark, tick = positive(band.mark, "mark"), positive(band.tick, "tick")
    cap = nonnegative(band.cap_bps, "cap_bps") * BPS
    sp = nonnegative(band.spread_bps, "spread_bps") * BPS
    tol = band_tolerance(band.tolerance, tick=tick, mark=mark)
    price = positive(band.price, "price")
    if band.side is Side.LONG:
        ask = _book_side(band.ask, band.ask_age_ms)
        reference = mark if ask is None else max(mark, ask)
        bound = min(
            _floor_tick(reference * (1 + cap + tol), tick),
            _floor_tick(mark * (1 + cap + tol + sp), tick),
        )
        return price <= bound
    bid = _book_side(band.bid, band.bid_age_ms)
    reference = mark if bid is None else min(mark, bid)
    bound = max(
        _ceil_tick(reference * (1 - cap - tol), tick),
        _ceil_tick(mark * (1 - cap - tol - sp), tick),
    )
    return price >= bound


def _family(ctx: _Ctx) -> Family:
    try:
        return Family(ctx.request.product)
    except ValueError:
        raise GuardInputError("not a futures family") from None


def _g12_band(ctx: _Ctx) -> GuardCode | None:
    """G12's worst-price limit for this entry (``band_admits``); PRICE_BAND (race)."""
    market, request = _market(ctx), ctx.request
    instrument = _instrument(ctx)
    family = _family(ctx)
    cap_bps = ctx.ceilings.max_slippage_bps.get(family)
    spread_bps = ctx.ceilings.liquidity.max_spread_bps.get(family)
    if cap_bps is None or spread_bps is None or request.price is None or request.side is None:
        return GuardCode.PRICE_BAND
    band = Band(
        side=request.side,
        price=request.price,
        mark=market.mark,
        ask=market.ask,
        ask_age_ms=market.ask_age_ms,
        bid=market.bid,
        bid_age_ms=market.bid_age_ms,
        tick=instrument.tick,
        cap_bps=cap_bps,
        spread_bps=spread_bps,
        tolerance=ctx.ceilings.band_tol_bps,
    )
    return None if band_admits(band) else GuardCode.PRICE_BAND


def _g12_liquidity(ctx: _Ctx) -> GuardCode | None:
    """G12 liquidity: 24 h quote volume, the position's share of it, the listing age and the
    spread of the guard's own fresh book (no fresh book: refused, race)."""
    market = _market(ctx)
    instrument = _instrument(ctx)
    limits = ctx.ceilings.liquidity
    spread_bps = limits.max_spread_bps.get(_family(ctx))
    volume = nonnegative(instrument.quote_volume_24h, "volume")
    notional = sum((leg_notional(leg, Fraction(market.mark)) for leg in _legs(ctx)), ZERO)
    age_ns = ctx.view.clock.now_ns - instrument.listed_at_ns
    ask = _book_side(market.ask, market.ask_age_ms)
    bid = _book_side(market.bid, market.bid_age_ms)
    if spread_bps is None or ask is None or bid is None or ask < bid:
        return GuardCode.LIQUIDITY
    spread = (ask - bid) / ((ask + bid) / 2)
    refused = (
        volume < Fraction(limits.min_quote_volume_24h)
        or notional > Fraction(limits.max_notional_share_of_volume_24h) * volume
        or age_ns < limits.new_listing_cooldown_hours * NS_PER_HOUR
        or spread > Fraction(spread_bps) * BPS
    )
    return GuardCode.LIQUIDITY if refused else None


def _g14_floor(ctx: _Ctx, basis: _Basis) -> GuardCode | None:
    """G14 (5): entries are refused while any of our positions on the venue has gone 10 s after
    a fill that grew it without whole cover."""
    del ctx
    return GuardCode.PROTECTION_FLOOR if basis.unprotected else None


def _g16_canary(ctx: _Ctx, terms: Mapping[Venue, _Terms]) -> GuardCode | None:
    """G16: at most 2 positions opened under the canary per venue, one of the evidence venue's
    two slots reserved for the drill set; MANUAL does not count; PAUSE stops the other venues."""
    canary, request = ctx.canary, ctx.request
    if not canary.active:
        return None
    evidence = canary.evidence_venue
    if canary.other_venues is CanaryPolicy.PAUSE and request.venue is not evidence:
        return GuardCode.CANARY
    manual = ctx.envelope is not None and ctx.envelope.origin is GateOrigin.MANUAL
    if manual or request.symbol in terms[request.venue].pairs:
        return None
    slots = CANARY_POSITIONS
    if request.venue is evidence and canary.drill_slot_reserved and not _is_drill(ctx):
        slots -= 1
    return GuardCode.CANARY if canary.opened.get(request.venue, 0) >= slots else None


# ---------------------------------------------------------------------------------------------
# G15 (SETTING) and G18 (IP weight)
# ---------------------------------------------------------------------------------------------


def _g15_value(ctx: _Ctx) -> GuardCode | None:
    """G15's value part: marginType ISOLATED only; mode writes only toward one-way, net or
    ISOLATED_MARGIN; a Kraken PnL currency USD for one named symbol; a leverage write carries
    its value (Kraken: maxLeverage, whose absence would set CROSS) and L <= min(50, his ceiling)."""
    request = ctx.request
    if request.action is Action.MARGIN_TYPE:
        return None if request.margin_mode is MarginMode.ISOLATED else GuardCode.SETTING
    if request.action is Action.MODE:
        return None if request.mode_target in ADMITTED_MODES else GuardCode.SETTING
    if request.action is Action.PNL_CURRENCY:
        usd = request.pnl_currency == PNL_CURRENCY_USD and request.venue is Venue.KRAKEN
        return None if usd and request.symbol else GuardCode.SETTING
    if request.leverage is None:
        return GuardCode.SETTING
    cap = min(HARD_LEVERAGE_MAX, math.floor(_ceiling(ctx.ceilings, CeilingKey.LEVERAGE)))
    if not 1 <= request.leverage <= cap:
        return GuardCode.LEVERAGE
    return _kraken_venue_max(ctx, request.leverage)


def _g15_flat(ctx: _Ctx, basis: _Basis) -> GuardCode | None:
    """G15: every SETTING write is admitted only while flat (no position, no resting order of
    ours and no own request unresolved on the symbol)."""
    del ctx
    return None if basis.flat else GuardCode.SETTING


def _g15_kraken(ctx: _Ctx) -> GuardCode | None:
    """6.D G15: no KR-W4 or KR-W5 while any own request or trigger on a maker-protected market is
    unresolved, nor within 150 ms of one (race)."""
    kraken = ctx.venue.kraken
    busy = ctx.request.venue is Venue.KRAKEN and (kraken is None or kraken.maker_protected_busy)
    return GuardCode.SETTING_NOT_FLAT if busy else None


class Lane(StrEnum):
    """G18's lanes."""

    GUARD = "GUARD"
    BACKSTOP = "BACKSTOP"
    CORE_REDUCE = "CORE_REDUCE"
    CORE = "CORE"


def weight_check(
    *,
    venue: Venue,
    lane: Lane,
    cost: int,
    use: WeightUse,
    now_ms: int,
    open_entry_cancel: bool,
) -> tuple[GuardCode | None, int | None]:
    """G18's arithmetic and lanes: (refusal or None, retry_after_ms).

    BACKSTOP and GUARD are costed, never refused here (BACKSTOP's own cap is SBOX_UNSTABLE).
    CORE_REDUCE: refused GUARD.WEIGHT when its own 60 s sum + cost > 300, except a cancel of an
    OPEN risk-increasing resting entry. CORE: refused when used + cost > 0.5 x the pool. After a
    429, CORE and CORE_REDUCE (except those cancels) are refused until the hold ends.
    """
    pool = WEIGHT_POOLS.get(venue)
    if lane in {Lane.BACKSTOP, Lane.GUARD} or pool is None or whole(cost, "cost") == 0:
        return None, None
    hold = use.hold_until_ms
    if hold is not None and now_ms < hold and not open_entry_cancel:
        return GuardCode.WEIGHT, hold - now_ms
    if lane is Lane.CORE_REDUCE:
        if open_entry_cancel or use.core_reduce_used + cost <= CORE_REDUCE_MAX:
            return None, None
        return GuardCode.WEIGHT, WINDOW_MS
    if use.used + cost > CORE_WEIGHT_SHARE * pool:
        return GuardCode.WEIGHT, WINDOW_MS
    return None, None


def _g18(ctx: _Ctx) -> tuple[GuardCode | None, int | None]:
    request = ctx.request
    if request.role is not Role.CORE:
        return None, None
    use = ctx.state.weight.get(request.venue)
    if use is None:
        return GuardCode.WEIGHT, WINDOW_MS
    target = None if request.target is None else ctx.venue.own_orders.get(request.target)
    open_entry_cancel = (
        request.action is Action.CANCEL
        and target is not None
        and target.open
        and target.risk_increasing_entry
    )
    lane = Lane.CORE_REDUCE if ctx.effect is GateEffect.RISK_REDUCING else Lane.CORE
    return weight_check(
        venue=request.venue,
        lane=lane,
        cost=request.weight,
        use=use,
        now_ms=ctx.view.clock.now_ns // NS_PER_MS,
        open_entry_cancel=open_entry_cancel,
    )


# ---------------------------------------------------------------------------------------------
# The envelope and the orchestration
# ---------------------------------------------------------------------------------------------


def _envelope_mismatch(ctx: _Ctx) -> bool:
    """The declared effect differs from the guard's; or an RI or SETTING request has no envelope,
    is SYSTEM-origin (never RISK_INCREASING) or cites a snapshot sbox never published."""
    envelope, effect = ctx.envelope, ctx.effect
    if envelope is not None and envelope.effect is not effect:
        return True
    if effect is GateEffect.RISK_REDUCING:
        return False
    return (
        envelope is None
        or envelope.origin is GateOrigin.SYSTEM
        or envelope.guard_facts_sha256 is None
        or envelope.facts_seq is None
        or ctx.cited is None
    )


def _envelope_stale(ctx: _Ctx) -> bool:
    """The cited snapshot is older than facts_max_age_ms, or its mark_event_ms has no guard tick
    within the mark-freshness window."""
    envelope, cited = ctx.envelope, ctx.cited
    if envelope is None or cited is None or ctx.effect is GateEffect.RISK_REDUCING:
        return False
    if (ctx.view.clock.now_ns - cited.as_of_ns) // NS_PER_MS > ctx.state.facts_max_age_ms:
        return True
    event = envelope.mark_event_ms
    if ctx.effect is not GateEffect.RISK_INCREASING or event is None:
        return False
    return ctx.marks.at(ctx.request.venue, ctx.request.symbol, event) is None


def _envelope_refusal(ctx: _Ctx) -> GuardCode | None:
    """ENVELOPE_MISMATCH (categorical) or ENVELOPE_STALE (race), or None."""
    if _envelope_mismatch(ctx):
        return GuardCode.ENVELOPE_MISMATCH
    return GuardCode.ENVELOPE_STALE if _envelope_stale(ctx) else None


def _first(codes: list[GuardCode | None]) -> GuardCode | None:
    """The first categorical refusal if any (a bug of the release is never masked by a race),
    else the first race refusal."""
    found = [code for code in codes if code is not None]
    for code in found:
        if kind_of(code) is RefusalKind.CATEGORICAL:
            return code
    return found[0] if found else None


def _entry_checks(ctx: _Ctx) -> GuardCode | None:
    """Every check of a RISK_INCREASING entry, categorical rules first."""
    form = _g4_form(ctx)
    if form is not None:
        return form
    if ctx.request.venue is Venue.KRAKEN and ctx.request.price is None:
        return GuardCode.FORM
    terms = _all_terms(ctx)
    race_first = _leverage_race(ctx)
    categorical = [
        _snapshot_ruled(ctx, _g5_authority),
        _snapshot_ruled(ctx, _g6_per_trade),
        None if race_first is not None else _snapshot_ruled(ctx, _g7_line),
        _snapshot_ruled(ctx, _g14_floor),
    ]
    race = [
        _g3_switches(ctx),
        _g3_kraken(ctx),
        _g2_permissions(ctx),
        _snapshot_ruled(ctx, _g4_mark),
        _g5_timing(ctx),
        _g6k_fee(ctx),
        _g6f_funding(ctx),
        race_first,
        _kraken_venue_max(ctx, ctx.venue.leverage[ctx.request.symbol].value)
        if race_first is None
        else None,
        _g8_count(ctx, terms),
        _g9_headroom(ctx, terms, _order_increment(ctx)),
        _g9g_gap(ctx, terms),
        _g10_fast(ctx, terms),
        _g11_latches(ctx),
        _g12_band(ctx),
        _g12_liquidity(ctx),
        _g16_canary(ctx, terms),
    ]
    return _first(categorical + race)


def _loosening_checks(ctx: _Ctx) -> GuardCode | None:
    """G14 (3): a cancel, amend or replace that leaves cover looser than S*_pos is RISK_INCREASING:
    G3, G5 and G11, and G9 re-evaluated with A_v at the new whole-cover price."""
    holding = _holding(ctx.venue, ctx.request.symbol)
    if holding is None:
        return None
    position = holding.position
    after = _stops_without(position, ctx.request.target)
    if ctx.request.conditional is not None and not is_cancel_sentinel(ctx.request.conditional):
        after = (*after, ctx.request.conditional)
    price = whole_cover_price(position, after)
    moved = replace(
        position,
        stops=after,
        s_star=position.declared_stop if price is None else _looser(position, price),
    )
    f_v, a, now = _f_v(ctx), _a(ctx), ctx.view.clock.now_ns
    before = max(ZERO, -Fraction(x_pos(position, f_v=f_v, a=a, now_ns=now)))
    later = max(ZERO, -Fraction(x_pos(moved, f_v=f_v, a=a, now_ns=now)))
    terms = _all_terms(ctx)
    return _first(
        [
            _snapshot_ruled(ctx, _g5_authority),
            _g3_switches(ctx),
            _g3_kraken(ctx),
            _g11_latches(ctx),
            _g9_headroom(ctx, terms, max(ZERO, later - before)),
        ]
    )


def _looser(position: HeldPosition, price: Decimal) -> Decimal:
    """The new S*_pos of an admitted loosening: the new whole-cover price, never looser than the
    declared stop (S*_pos >= S for a long, <= S for a short)."""
    if at_or_tighter(position.side, Fraction(price), Fraction(position.declared_stop)):
        return price
    return position.declared_stop


def _setting_checks(ctx: _Ctx) -> GuardCode | None:
    return _first([_g15_value(ctx), _snapshot_ruled(ctx, _g15_flat), _g15_kraken(ctx)])


def check(  # noqa: PLR0913 - the plan's signature (si-design SI1 public names)
    request: GuardRequest,
    *,
    envelope: GateEnvelope | None,
    view: GuardView,
    state: GuardState,
    ceilings: CeilingView,
    steps: LadderState,
    canary: CanaryState,
    cited_facts: CitedFacts | None,
    mark_history: MarkHistory,
) -> GuardDecision:
    """GR-1's verdict on one request: PASS, or REFUSED with its GUARD code and kind.

    ``cited_facts`` is the published snapshot the envelope cites (None when its hash or facts_seq
    was never published). Time is ``view.clock`` (exchange-corrected); nothing here reads a clock.
    An input the guard cannot judge (``GuardInputError``) is the caller's to refuse.
    """
    effect = classify_effect(request, view)
    if not product_built(request.product):
        return _refused(GuardCode.ALLOWLIST, effect)
    ctx = _Ctx(
        request=request,
        envelope=envelope,
        view=view,
        venue=view.venues[request.venue],
        state=state,
        ceilings=ceilings,
        steps=steps,
        canary=canary,
        cited=cited_facts,
        marks=mark_history,
        effect=effect,
    )
    code = _envelope_refusal(ctx)
    if code is None and effect is GateEffect.SETTING:
        code = _setting_checks(ctx)
    elif code is None and effect is GateEffect.RISK_INCREASING:
        entry = request.action in {Action.ENTRY, Action.CONDITIONAL} or (
            request.action is Action.AMEND
            and (
                request.conditional is None
                or (
                    not is_cancel_sentinel(request.conditional)
                    and not (request.conditional.reduce_only or request.conditional.whole)
                )
            )
        )
        code = _entry_checks(ctx) if entry else _loosening_checks(ctx)
    if code is not None:
        return _refused(code, effect)
    weight, retry = _g18(ctx)
    if weight is not None:
        return _refused(weight, effect, retry)
    return _passed(effect)
