"""P12 BT10 FM2 fill kernel: tier sources, entries, queue Rule A and STOP_MARKET (pure L0).

PLAN 4.4 FM2. Every order is computed twice, BASE (best estimate, display and book PnL) and
STRESS (every gate): STRESS doubles the adverse cost terms, uses the STRESS latency budget,
needs ``through_ticks.stress`` for a maker fill and takes the worse of its own and the BASE
reference level, so a STRESS price is never better than its BASE price.

Policy values (participation, through ticks, latency components) are explicit caller data
(``FillPolicy``); this module reads no Settings, has no default policy, no clock, no float and
no numpy. Arithmetic is exact Decimal (an inexact step raises) except the contract-equivalent
stop level ``S_c``, an exact Fraction rounded to the tick grid in the adverse direction.

Scope of this kernel: T0 (1m TRADE and MARK klines) and T1 (aggTrades) marketable entries,
T0 queue Rule A for a resting LIMIT/GTX order, T0 STOP_MARKET (mark-price trigger) with the
optional take-profit, the immediate-trigger reject, and the same-bar order. T2 book walks,
funding, liquidation, delivery and delist settlement belong to VenueCore/BT10 follow-ups.
Quantities are linear base-equivalent units (USD-M); COIN-M contract conversion stays with the
caller, as in cost_model. Results are DATA, never venue evidence or permission to trade.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import (
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from math import ceil, floor
from typing import Final, Literal

from trader_domain.candles import CandleKind, Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exchange_models import PositionDirection, Side, to_decimal
from trader_domain.lab_records import FillAuditRecord
from trader_domain.lab_vocab import INT64_MAX, DataTier, LabLabel, ResultContext
from trader_domain.latency_model import (
    LatencyBudget,
    Profile,
    protection_activation_delay,
)
from trader_domain.replay_events import AggTradePrint, CandleData
from trader_domain.venues import InstrumentKey

GTX_WOULD_TAKE: Final = -5022
"""Binance: a post-only (GTX) order that would immediately match; terminal reject."""
STOP_WOULD_TRIGGER: Final = -2021
"""Binance: the stop would immediately trigger; the protection is rejected."""
MINUTE_NS: Final = 60 * NS_PER_S
T1_PRINT_WINDOW_NS: Final = 2 * NS_PER_S
BPS: Final = Decimal(10_000)
_EXACT: Final = Context(
    prec=400,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact, FloatOperation],
)


class TriggerKind(StrEnum):
    BAR_CLOSE = "BAR_CLOSE"
    INTRABAR_CROSS = "INTRABAR_CROSS"
    SUB_MINUTE = "SUB_MINUTE"


class OrderKind(StrEnum):
    MARKETABLE = "MARKETABLE"
    RESTING_LIMIT = "RESTING_LIMIT"
    GTX_LIMIT = "GTX_LIMIT"
    STOP_MARKET = "STOP_MARKET"
    TAKE_PROFIT = "TAKE_PROFIT"
    REDUCE_ONLY_MARKET = "REDUCE_ONLY_MARKET"


class Liquidity(StrEnum):
    MAKER = "MAKER"
    TAKER = "TAKER"


class SameBarEvent(StrEnum):
    """PLAN 4.4 same-bar order at T0, in processing order."""

    FUNDING = "FUNDING"
    LIQUIDATION = "LIQUIDATION"
    STOP = "STOP"
    TAKE_PROFIT = "TAKE_PROFIT"
    RESTING_ENTRY = "RESTING_ENTRY"


SAME_BAR_ORDER: Final = tuple(SameBarEvent)

_TIER_RANK: Final = {DataTier.T0: 0, DataTier.T1: 1, DataTier.T2: 2}


@dataclass(frozen=True, slots=True)
class TierRequirement:
    screening: DataTier
    gate: DataTier


def _native_bool(value: object, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} is a strict native boolean")
    return value


def _native_int(value: object, name: str, *, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= INT64_MAX:
        raise ValueError(f"{name} is a native integer in [{minimum}, INT64_MAX]")
    return value


def tier_requirement(
    kind: TriggerKind,
    *,
    median_hold_ns: int,
    bar_ns: int,
    maker_entry: bool,
    reads_book: bool,
) -> TierRequirement:
    """PLAN 4.4 trigger-kind table: screening tier and gate-evidence tier.

    A book-reading trigger (book imbalance) and any maker/GTX entry take the SUB_MINUTE row.
    BAR_CLOSE with a median hold under 15 bars has no row in the plan and is refused.
    """
    if type(kind) is not TriggerKind:
        raise TypeError("trigger kind is the native closed enum")
    hold = _native_int(median_hold_ns, "median hold")
    bar = _native_int(bar_ns, "bar length", minimum=1)
    maker = _native_bool(maker_entry, "maker entry")
    book = _native_bool(reads_book, "reads book")
    if kind is TriggerKind.SUB_MINUTE or maker or book:
        return TierRequirement(DataTier.T1, DataTier.T2 if book else DataTier.T1)
    if kind is TriggerKind.INTRABAR_CROSS:
        return TierRequirement(DataTier.T0, DataTier.T1 if hold < 60 * MINUTE_NS else DataTier.T0)
    if hold < 15 * bar:
        raise ValueError("BAR_CLOSE with a median hold under 15 bars has no plan tier row")
    return TierRequirement(DataTier.T0, DataTier.T0)


def lowest_tier(tiers: Iterable[DataTier]) -> DataTier:
    """A result carries the lowest tier among its trades."""
    items = tuple(tiers)
    if not items or any(type(tier) is not DataTier for tier in items):
        raise ValueError("lowest tier needs at least one native DataTier")
    return min(items, key=_TIER_RANK.__getitem__)


def same_bar_sorted(events: Iterable[SameBarEvent]) -> tuple[SameBarEvent, ...]:
    """Order one bar's events: funding, liquidation, stop, take-profit, resting entry."""
    items = tuple(events)
    if any(type(event) is not SameBarEvent for event in items):
        raise TypeError("same-bar events are the native closed enum")
    if len(set(items)) != len(items):
        raise ValueError("one bar holds each event kind at most once")
    return tuple(sorted(items, key=SAME_BAR_ORDER.index))


def _decimal(value: object, name: str, *, positive: bool) -> Decimal:
    if type(value) is not Decimal:
        raise TypeError(f"{name} is a native Decimal, never float/int/text")
    number = to_decimal(value)
    if number < 0 or (positive and number == 0):
        raise ValueError(f"{name} must be {'positive' if positive else 'nonnegative'}")
    return number


@dataclass(frozen=True, slots=True)
class FillPolicy:
    """Explicit FM2 policy values (lab.fill.* keys are read by the caller, not here)."""

    max_participation: Decimal
    through_ticks_base: int
    through_ticks_stress: int
    base: LatencyBudget
    stress: LatencyBudget

    def __post_init__(self) -> None:
        share = _decimal(self.max_participation, "max participation", positive=True)
        if share > 1:
            raise ValueError("max participation is a fraction in (0, 1]")
        base = _native_int(self.through_ticks_base, "BASE through ticks", minimum=1)
        stress = _native_int(self.through_ticks_stress, "STRESS through ticks", minimum=1)
        if stress < base:
            raise ValueError("STRESS needs at least as many through ticks as BASE")
        if type(self.base) is not LatencyBudget or type(self.stress) is not LatencyBudget:
            raise TypeError("latency budgets are the native LatencyBudget")
        LatencyBudget.model_validate(self.base)
        LatencyBudget.model_validate(self.stress)
        if self.base.profile is not Profile.BASE or self.stress.profile is not Profile.STRESS:
            raise ValueError("policy budgets are the BASE and the STRESS profile")
        if self.base.path is not self.stress.path:
            raise ValueError("BASE and STRESS budgets describe the same write path")
        if self.base.decision_ns + self.base.order_ns <= 0:
            raise ValueError("a decision never matches at its own instant")
        for field in ("decision_ns", "order_ns", "ack_ns", "algo_ns"):
            if getattr(self.stress, field) < getattr(self.base, field):
                raise ValueError("STRESS latency components are never faster than BASE")

    def budget(self, profile: Profile) -> LatencyBudget:
        return self.base if profile is Profile.BASE else self.stress

    def through_ticks(self, profile: Profile) -> int:
        return self.through_ticks_base if profile is Profile.BASE else self.through_ticks_stress


@dataclass(frozen=True, slots=True)
class ExecutionCosts:
    """BASE adverse terms in bps of the reference level; STRESS applies them twice."""

    half_spread_bps: Decimal
    walk_bps: Decimal
    drift_bps: Decimal

    def __post_init__(self) -> None:
        total = Decimal(0)
        for name in ("half_spread_bps", "walk_bps", "drift_bps"):
            total += _decimal(getattr(self, name), name, positive=False)
        if 2 * total >= BPS:
            raise ValueError("doubled adverse costs must stay below 10000 bps")

    def total_bps(self) -> Decimal:
        with localcontext(_EXACT):
            return self.half_spread_bps + self.walk_bps + self.drift_bps


@dataclass(frozen=True, slots=True)
class Listing:
    """Point-in-time trading window: onboardDate and the delist time (None: listed)."""

    onboard_ns: int
    delist_ns: int | None

    def __post_init__(self) -> None:
        onboard = _native_int(self.onboard_ns, "onboard time")
        if self.delist_ns is not None and _native_int(self.delist_ns, "delist time") <= onboard:
            raise ValueError("a delist time follows the onboard time")

    def refusal(self, at_ns: int) -> str | None:
        if at_ns < self.onboard_ns:
            return "BEFORE_ONBOARD"
        if self.delist_ns is not None and at_ns >= self.delist_ns:
            return "AFTER_DELIST"
        return None


@dataclass(frozen=True, slots=True)
class Fill:
    match_ns: int
    price: Decimal
    quantity: Decimal
    reference_price: Decimal
    """M_arr: the venue level before costs (bar open, print, limit or stop level)."""
    source_event_ref: str
    low_liquidity: bool
    order_kind: OrderKind
    """The order leg of this fill: one outcome can hold a maker take-profit and a stop."""
    liquidity: Liquidity
    """Maker or taker of this fill, which drives its fee downstream."""


@dataclass(frozen=True, slots=True)
class ProfileOutcome:
    """One profile's outcome; order_kind and liquidity name the leg that ended it.

    Each Fill carries its own leg: a partial take-profit followed by a stop holds a MAKER
    TAKE_PROFIT fill and a TAKER STOP_MARKET fill under one STOP_MARKET outcome.
    """

    profile: Profile
    order_kind: OrderKind
    liquidity: Liquidity
    status: Literal["FILLED", "PARTIAL", "EXPIRED", "REJECTED", "OPEN", "UNRESOLVED"]
    fills: tuple[Fill, ...]
    reason: str | None
    reject_code: int | None
    latency_model_version: str

    def filled_quantity(self) -> Decimal:
        with localcontext(_EXACT):
            return sum((fill.quantity for fill in self.fills), Decimal(0))


@dataclass(frozen=True, slots=True)
class FillResult:
    """FillAudit facts of one order: BASE and STRESS outcomes and their shared provenance."""

    tier: DataTier
    side: Side
    symbol: str
    decision_price: Decimal | None
    """M_dec, the price seen at the decision; never a fill price."""
    labels: tuple[LabLabel, ...]
    base: ProfileOutcome
    stress: ProfileOutcome

    def outcome(self, profile: Profile) -> ProfileOutcome:
        return self.base if profile is Profile.BASE else self.stress

    def fill_path(self, profile: Profile, index: int) -> str:
        """Provenance of one fill: its own order leg and liquidity, not the outcome's."""
        fill = self.outcome(profile).fills[index]
        return (
            f"FM2/{self.tier.value}/{fill.order_kind.value}/{profile.value}/{fill.liquidity.value}"
        )


Status = Literal["FILLED", "PARTIAL", "EXPIRED", "REJECTED", "OPEN", "UNRESOLVED"]


def _side(side: object) -> Side:
    if type(side) is not Side or side is Side.UNKNOWN:
        raise ValueError("order side is BUY or SELL")
    return side


def _bar_ns(bar: CandleData) -> tuple[int, int]:
    return bar.open_time_ms * NS_PER_MS, (bar.close_time_ms + 1) * NS_PER_MS


def _series(bars: object, kind: CandleKind) -> tuple[CandleData, ...]:
    if type(bars) is not tuple:
        raise TypeError("bars are an explicit immutable tuple")
    items: tuple[CandleData, ...] = bars
    for bar in items:
        if type(bar) is not CandleData:
            raise TypeError("bars are the native CandleData")
        CandleData.model_validate(bar)
        if bar.kind is not kind or bar.timeframe is not Timeframe.M1:
            raise ValueError(f"T0 series holds 1m {kind.value} bars")
    if len({bar.symbol for bar in items}) > 1:
        raise ValueError("one series holds one instrument")
    for left, right in pairwise(items):
        if right.open_time_ms <= left.open_time_ms:
            raise ValueError("bars are strictly increasing by open time")
    return items


def _bar_ref(bar: CandleData) -> str:
    return f"bar:{bar.kind.value}:1m:{bar.symbol}:{bar.open_time_ms}"


def _adverse(level: Decimal, side: Side, bps: Decimal, multiplier: int) -> Decimal:
    """BUY pays above the level, SELL receives below it."""
    with localcontext(_EXACT):
        shift = bps * multiplier
        factor = BPS + shift if side is Side.BUY else BPS - shift
        return (level * factor).scaleb(-4)


def adverse_execution_price(level: Decimal, side: Side, bps: Decimal, multiplier: int) -> Decimal:
    """Use the original FM2 adverse-price primitive; matching owns its inputs."""
    return _adverse(level, side, bps, multiplier)


def _worse(side: Side, *levels: Decimal) -> Decimal:
    return max(levels) if side is Side.BUY else min(levels)


def _low_liquidity(quantity: Decimal, price: Decimal, bar: CandleData, share: Decimal) -> bool:
    """A fill above ``share`` of that minute's quote volume is LOW_LIQUIDITY."""
    with localcontext(_EXACT):
        return quantity * price > share * bar.quote_volume


@dataclass(frozen=True, slots=True)
class _Slot:
    profile: Profile
    kind: OrderKind
    liquidity: Liquidity
    budget: LatencyBudget

    def outcome(
        self,
        status: Status,
        fills: tuple[Fill, ...] = (),
        reason: str | None = None,
        code: int | None = None,
    ) -> ProfileOutcome:
        return ProfileOutcome(
            self.profile,
            self.kind,
            self.liquidity,
            status,
            fills,
            reason,
            code,
            self.budget.model_version,
        )


def _match_ns(decision_ns: int, budget: LatencyBudget) -> int:
    t_m = decision_ns + budget.decision_ns + budget.order_ns
    if t_m > INT64_MAX:
        raise ValueError("match time exceeds the timestamp range")
    return t_m


def marketable_arrival_ns(decision_ns: int, budget: LatencyBudget) -> int:
    """The original marketable kernel's arrival, without adding see/ACK latency."""
    _native_int(decision_ns, "decision time")
    if type(budget) is not LatencyBudget:
        raise TypeError("arrival uses the native explicit LatencyBudget")
    LatencyBudget.model_validate(budget)
    return _match_ns(decision_ns, budget)


def _typed_inputs(listing: object, policy: object) -> None:
    if type(listing) is not Listing or type(policy) is not FillPolicy:
        raise TypeError("listing and policy are the native Listing and explicit FillPolicy")


@dataclass(frozen=True, slots=True)
class MarketableOrder:
    """P5 E14 capped LIMIT IOC decided at decision_ns; decision_price is M_dec only."""

    side: Side
    quantity: Decimal
    decision_ns: int
    decision_price: Decimal

    def __post_init__(self) -> None:
        _side(self.side)
        _decimal(self.quantity, "quantity", positive=True)
        _decimal(self.decision_price, "decision price", positive=True)
        _native_int(self.decision_ns, "decision time")


def _t0_bar_at(bars: tuple[CandleData, ...], t_m: int, listing: Listing) -> CandleData | str:
    """The first 1m bar with open_time >= t_m, or the refusal reason."""
    refusal = listing.refusal(t_m)
    if refusal is not None:
        return refusal
    open_ns = ceil(Fraction(t_m, MINUTE_NS)) * MINUTE_NS
    bar = next((b for b in bars if b.open_time_ms * NS_PER_MS == open_ns), None)
    if bar is None:
        return "NO_BAR"
    refusal = listing.refusal(open_ns)
    if refusal is not None:
        return refusal
    if bar.trades == 0:
        return "NO_TRADES"
    return bar


def marketable_entry_t0(
    order: MarketableOrder,
    *,
    trades: tuple[CandleData, ...],
    listing: Listing,
    costs: ExecutionCosts,
    policy: FillPolicy,
) -> FillResult:
    """T0 capped IOC: first bar open with open_time >= t_dec + L_dec + L_order, plus costs.

    Never at the decision price, never on a trades=0 bar, after the delist time or before
    onboardDate (the IOC expires). Above max participation of that minute's quote volume the
    fill is LOW_LIQUIDITY and its BASE is costed at STRESS.
    """
    if type(order) is not MarketableOrder or type(costs) is not ExecutionCosts:
        raise TypeError("order and costs are native typed inputs")
    _typed_inputs(listing, policy)
    bars = _series(trades, CandleKind.TRADE)
    bps = costs.total_bps()
    outcomes: dict[Profile, ProfileOutcome] = {}
    base_level: Decimal | None = None
    for profile in (Profile.BASE, Profile.STRESS):
        slot = _Slot(profile, OrderKind.MARKETABLE, Liquidity.TAKER, policy.budget(profile))
        found = _t0_bar_at(bars, _match_ns(order.decision_ns, slot.budget), listing)
        if isinstance(found, str):
            expired = found in {"NO_BAR", "NO_TRADES"}
            outcomes[profile] = slot.outcome("EXPIRED" if expired else "REJECTED", reason=found)
            continue
        level = found.open
        if profile is Profile.BASE:
            base_level = level
        elif base_level is not None:
            level = _worse(order.side, level, base_level)
        low = _low_liquidity(order.quantity, level, found, policy.max_participation)
        fill = Fill(
            match_ns=_bar_ns(found)[0],
            price=_adverse(level, order.side, bps, 2 if profile is Profile.STRESS or low else 1),
            quantity=order.quantity,
            reference_price=level,
            source_event_ref=_bar_ref(found),
            low_liquidity=low,
            order_kind=slot.kind,
            liquidity=slot.liquidity,
        )
        outcomes[profile] = slot.outcome("FILLED", (fill,))
    return FillResult(
        DataTier.T0,
        order.side,
        bars[0].symbol if bars else "",
        order.decision_price,
        (LabLabel.ESTIMATE,),
        outcomes[Profile.BASE],
        outcomes[Profile.STRESS],
    )


def _prints(prints: object) -> tuple[AggTradePrint, ...]:
    if type(prints) is not tuple:
        raise TypeError("prints are an explicit immutable tuple")
    items: tuple[AggTradePrint, ...] = prints
    for item in items:
        if type(item) is not AggTradePrint:
            raise TypeError("prints are the native AggTradePrint")
        AggTradePrint.model_validate(item)
    if len({item.key for item in items}) > 1:
        raise ValueError("one print stream holds one instrument")
    for left, right in pairwise(items):
        if (right.exchange_ns, right.seq) <= (left.exchange_ns, left.seq):
            raise ValueError("prints are strictly ordered by exchange time and sequence")
    return items


def _opposite_print(
    stream: tuple[AggTradePrint, ...], side: Side, t_m: int
) -> AggTradePrint | None:
    """BUY lifts the ask (buyer was taker); SELL hits the bid (buyer was maker)."""
    buyer_maker = side is Side.SELL
    return next(
        (
            p
            for p in stream
            if t_m <= p.exchange_ns <= t_m + T1_PRINT_WINDOW_NS and p.buyer_maker is buyer_maker
        ),
        None,
    )


def marketable_entry_t1(
    order: MarketableOrder,
    *,
    prints: tuple[AggTradePrint, ...],
    trades: tuple[CandleData, ...],
    listing: Listing,
    impact_bps: Decimal,
    policy: FillPolicy,
) -> FillResult:
    """T1: the first opposite print in [t_m, t_m + 2 s] plus impact; else the IOC expires.

    ``trades`` supplies the print's own 1m bar for the participation check.
    """
    if type(order) is not MarketableOrder:
        raise TypeError("order is the native MarketableOrder")
    _typed_inputs(listing, policy)
    impact = _decimal(impact_bps, "impact", positive=False)
    if 2 * impact >= BPS:
        raise ValueError("doubled impact must stay below 10000 bps")
    stream = _prints(prints)
    bars = _series(trades, CandleKind.TRADE)
    if stream and bars and stream[0].key.symbol != bars[0].symbol:
        raise ValueError("prints and bars describe one instrument")
    outcomes: dict[Profile, ProfileOutcome] = {}
    base_level: Decimal | None = None
    for profile in (Profile.BASE, Profile.STRESS):
        slot = _Slot(profile, OrderKind.MARKETABLE, Liquidity.TAKER, policy.budget(profile))
        t_m = _match_ns(order.decision_ns, slot.budget)
        refusal = listing.refusal(t_m)
        if refusal is not None:
            outcomes[profile] = slot.outcome("REJECTED", reason=refusal)
            continue
        hit = _opposite_print(stream, order.side, t_m)
        if hit is None or listing.refusal(hit.exchange_ns) is not None:
            outcomes[profile] = slot.outcome("EXPIRED", reason="NO_PRINT")
            continue
        minute = next((b for b in bars if _bar_ns(b)[0] <= hit.exchange_ns < _bar_ns(b)[1]), None)
        if minute is None or minute.trades == 0:
            raise ValueError("a print needs its own live 1m bar for the participation check")
        level = hit.price
        if profile is Profile.BASE:
            base_level = level
        elif base_level is not None:
            level = _worse(order.side, level, base_level)
        low = _low_liquidity(order.quantity, level, minute, policy.max_participation)
        fill = Fill(
            match_ns=hit.exchange_ns,
            price=_adverse(level, order.side, impact, 2 if profile is Profile.STRESS or low else 1),
            quantity=order.quantity,
            reference_price=level,
            source_event_ref=f"agg:{hit.key.symbol}:{hit.trade_id}",
            low_liquidity=low,
            order_kind=slot.kind,
            liquidity=slot.liquidity,
        )
        outcomes[profile] = slot.outcome("FILLED", (fill,))
    symbol = stream[0].key.symbol if stream else (bars[0].symbol if bars else "")
    return FillResult(
        DataTier.T1,
        order.side,
        symbol,
        order.decision_price,
        (LabLabel.ESTIMATE,),
        outcomes[Profile.BASE],
        outcomes[Profile.STRESS],
    )


@dataclass(frozen=True, slots=True)
class _RuleA:
    kind: OrderKind
    side: Side
    limit: Decimal
    tick: Decimal
    ticks: int
    share: Decimal

    def through(self, bar: CandleData) -> bool:
        """A print strictly beyond the limit by ``ticks``; a touch never fills."""
        with localcontext(_EXACT):
            if self.side is Side.BUY:
                return bar.low <= self.limit - self.tick * self.ticks
            return bar.high >= self.limit + self.tick * self.ticks

    def fill(self, bar: CandleData, remaining: Decimal, active_ns: int) -> Fill | None:
        """FULL fill at the limit, capped by participation of the bar's volume."""
        if bar.trades == 0 or not self.through(bar):
            return None
        with localcontext(_EXACT):
            quantity = min(remaining, self.share * bar.volume)
        if quantity <= 0:
            return None
        return Fill(
            match_ns=max(_bar_ns(bar)[0], active_ns),
            price=self.limit,
            quantity=quantity,
            reference_price=self.limit,
            source_event_ref=_bar_ref(bar),
            low_liquidity=False,
            order_kind=self.kind,
            liquidity=Liquidity.MAKER,
        )


def _on_grid(price: Decimal, tick: Decimal) -> None:
    if Fraction(price) % Fraction(tick) != 0:
        raise ValueError("price lies on the instrument tick grid")


@dataclass(frozen=True, slots=True)
class RestingOrder:
    """A LIMIT (or GTX post-only) order resting from place_ns; cancel decided at cancel_ns."""

    side: Side
    quantity: Decimal
    limit_price: Decimal
    tick_size: Decimal
    post_only: bool
    opposite_touch: Decimal
    """The opposite best price at placement: the GTX crossing check."""
    place_ns: int
    cancel_ns: int | None

    def __post_init__(self) -> None:
        _side(self.side)
        _decimal(self.quantity, "quantity", positive=True)
        _decimal(self.opposite_touch, "opposite touch", positive=True)
        _on_grid(
            _decimal(self.limit_price, "limit price", positive=True),
            _decimal(self.tick_size, "tick size", positive=True),
        )
        _native_bool(self.post_only, "post only")
        placed = _native_int(self.place_ns, "place time")
        if self.cancel_ns is not None and _native_int(self.cancel_ns, "cancel time") < placed:
            raise ValueError("a cancel follows its placement")
        if self.crossing() and not self.post_only:
            raise ValueError("a crossing plain LIMIT is a marketable order, not a resting one")

    def crossing(self) -> bool:
        if self.side is Side.BUY:
            return self.limit_price >= self.opposite_touch
        return self.limit_price <= self.opposite_touch


def _rest_profile(
    order: RestingOrder, slot: _Slot, bars: tuple[CandleData, ...], listing: Listing, rule: _RuleA
) -> ProfileOutcome:
    if order.crossing():
        return slot.outcome("REJECTED", reason="GTX_WOULD_TAKE", code=GTX_WOULD_TAKE)
    active = order.place_ns + slot.budget.order_ns
    refusal = listing.refusal(active)
    if refusal is not None:
        return slot.outcome("REJECTED", reason=refusal)
    end = None if order.cancel_ns is None else order.cancel_ns + slot.budget.order_ns
    remaining = order.quantity
    fills: list[Fill] = []
    for bar in bars:
        start, stop = _bar_ns(bar)
        if end is not None and stop > end:
            break
        if start < active or listing.refusal(start) is not None:
            continue
        fill = rule.fill(bar, remaining, active)
        if fill is None:
            continue
        fills.append(fill)
        with localcontext(_EXACT):
            remaining -= fill.quantity
        if remaining == 0:
            return slot.outcome("FILLED", tuple(fills))
    if fills:
        return slot.outcome("PARTIAL", tuple(fills))
    return slot.outcome("EXPIRED" if end is not None else "OPEN")


def resting_limit_t0(
    order: RestingOrder,
    *,
    trades: tuple[CandleData, ...],
    listing: Listing,
    policy: FillPolicy,
) -> FillResult:
    """T0 queue Rule A: a bar strictly beyond the limit by through_ticks fills at the limit.

    Active from place_ns + L_order; a cancel takes L_order to act. Each bar fills at most max
    participation of its volume; a touch never fills. A GTX order crossing the opposite touch
    at placement is a terminal -5022 reject.
    """
    if type(order) is not RestingOrder:
        raise TypeError("order is the native RestingOrder")
    _typed_inputs(listing, policy)
    bars = _series(trades, CandleKind.TRADE)
    kind = OrderKind.GTX_LIMIT if order.post_only else OrderKind.RESTING_LIMIT
    outcomes = {
        profile: _rest_profile(
            order,
            _Slot(profile, kind, Liquidity.MAKER, policy.budget(profile)),
            bars,
            listing,
            _RuleA(
                kind,
                order.side,
                order.limit_price,
                order.tick_size,
                policy.through_ticks(profile),
                policy.max_participation,
            ),
        )
        for profile in (Profile.BASE, Profile.STRESS)
    }
    return FillResult(
        DataTier.T0,
        order.side,
        bars[0].symbol if bars else "",
        None,
        (LabLabel.ESTIMATE,),
        outcomes[Profile.BASE],
        outcomes[Profile.STRESS],
    )


def contract_equivalent_stop(
    direction: PositionDirection,
    stop_price: Decimal,
    previous: tuple[CandleData, CandleData],
    tick_size: Decimal,
) -> Decimal:
    """S_c = S x close / mark_close of the previous (contract, mark) bar, adverse to the tick.

    A LONG's sell stop rounds down, a SHORT's buy stop rounds up.
    """
    if direction not in {PositionDirection.LONG, PositionDirection.SHORT}:
        raise ValueError("a stop protects a LONG or a SHORT position")
    contract, mark = previous
    if contract.kind is not CandleKind.TRADE or mark.kind is not CandleKind.MARK:
        raise ValueError("S_c takes the previous contract bar and its mark bar")
    stop = _decimal(stop_price, "stop price", positive=True)
    tick = _decimal(tick_size, "tick size", positive=True)
    steps = Fraction(stop) * Fraction(contract.close) / (Fraction(mark.close) * Fraction(tick))
    count = floor(steps) if direction is PositionDirection.LONG else ceil(steps)
    with localcontext(_EXACT):
        return Decimal(count) * tick


@dataclass(frozen=True, slots=True)
class Protection:
    """STOP_MARKET (mark price) and an optional reduce-only take-profit of one position."""

    direction: PositionDirection
    quantity: Decimal
    entry_fill_ns: int
    stop_price: Decimal
    take_profit: Decimal | None
    tick_size: Decimal

    def __post_init__(self) -> None:
        if self.direction not in {PositionDirection.LONG, PositionDirection.SHORT}:
            raise ValueError("a stop protects a LONG or a SHORT position")
        _decimal(self.quantity, "quantity", positive=True)
        _native_int(self.entry_fill_ns, "entry fill time")
        tick = _decimal(self.tick_size, "tick size", positive=True)
        stop = _decimal(self.stop_price, "stop price", positive=True)
        _on_grid(stop, tick)
        if self.take_profit is not None:
            target = _decimal(self.take_profit, "take profit", positive=True)
            _on_grid(target, tick)
            long = self.direction is PositionDirection.LONG
            if (target <= stop) if long else (target >= stop):
                raise ValueError("the take-profit lies on the profit side of the stop")

    def exit_side(self) -> Side:
        return Side.SELL if self.direction is PositionDirection.LONG else Side.BUY

    def crossed(self, mark: CandleData) -> bool:
        """STOP_MARKET works on the MARK price: a LONG's sell stop, a SHORT's buy stop."""
        if self.direction is PositionDirection.LONG:
            return mark.low <= self.stop_price
        return mark.high >= self.stop_price


@dataclass(frozen=True, slots=True)
class _Exit:
    outcome: ProfileOutcome
    level: Decimal | None
    """The pre-cost level of a BASE taker exit: STRESS takes the worse of it and its own."""


@dataclass(frozen=True, slots=True)
class _StopRun:
    protection: Protection
    contract: tuple[CandleData, ...]
    mark: tuple[CandleData, ...]
    listing: Listing
    bps: Decimal
    policy: FillPolicy

    def live_from(self, index: int) -> int | None:
        for position in range(index, len(self.contract)):
            bar = self.contract[position]
            if self.listing.refusal(_bar_ns(bar)[0]) is not None:
                return None
            if bar.trades > 0:
                return position
        return None

    def taker_fill(
        self,
        kind: OrderKind,
        bar: CandleData,
        level: Decimal,
        multiplier: int,
        match_ns: int,
        quantity: Decimal,
    ) -> Fill:
        low = _low_liquidity(quantity, level, bar, self.policy.max_participation)
        return Fill(
            match_ns=match_ns,
            price=_adverse(level, self.protection.exit_side(), self.bps, 2 if low else multiplier),
            quantity=quantity,
            reference_price=level,
            source_event_ref=_bar_ref(bar),
            low_liquidity=low,
            order_kind=kind,
            liquidity=Liquidity.TAKER,
        )


def _rejected_stop(run: _StopRun, profile: Profile, active: int, base: _Exit | None) -> _Exit:
    """-2021: the mark crossed inside the window; a reduce-only MARKET follows."""
    budget = run.policy.budget(profile)
    slot = _Slot(profile, OrderKind.REDUCE_ONLY_MARKET, Liquidity.TAKER, budget)
    market_ns = active + budget.decision_ns + budget.order_ns
    first = next(
        (i for i, bar in enumerate(run.contract) if _bar_ns(bar)[0] >= market_ns),
        len(run.contract),
    )
    live = run.live_from(first)
    if live is None:
        return _Exit(
            slot.outcome("UNRESOLVED", reason="NO_LIVE_BAR", code=STOP_WOULD_TRIGGER), None
        )
    bar = run.contract[live]
    level = bar.open
    if base is not None and base.level is not None:
        level = _worse(run.protection.exit_side(), level, base.level)
    multiplier = 2 if profile is Profile.STRESS else 1
    fill = run.taker_fill(
        slot.kind, bar, level, multiplier, _bar_ns(bar)[0], run.protection.quantity
    )
    return _Exit(slot.outcome("FILLED", (fill,), "STOP_WOULD_TRIGGER", STOP_WOULD_TRIGGER), level)


def _stop_level(
    run: _StopRun, profile: Profile, index: int, base: _Exit | None
) -> tuple[int, Decimal] | str:
    """Live fill bar and pre-cost level of a stop triggered by mark bar ``index``."""
    side = run.protection.exit_side()
    s_c = contract_equivalent_stop(
        run.protection.direction,
        run.protection.stop_price,
        (run.contract[index - 1], run.mark[index - 1]),
        run.protection.tick_size,
    )
    live = run.live_from(index)
    if live is None:
        return "NO_LIVE_BAR"
    opened = run.contract[live].open
    # BASE min(S_c, open): a gap through the stop fills at the open; with no trade until a
    # later live bar, that bar's open.
    level = _worse(side, s_c, opened) if live == index else opened
    if profile is Profile.STRESS:
        after = run.live_from(live + 1)
        if after is None:
            return "NO_NEXT_BAR"
        level = _worse(side, level, run.contract[after].open)
        if base is not None and base.level is not None:
            level = _worse(side, level, base.level)
    return live, level


def _stop_profile(run: _StopRun, profile: Profile, base: _Exit | None) -> _Exit:
    budget = run.policy.budget(profile)
    protection = run.protection
    active = protection.entry_fill_ns + protection_activation_delay(budget).delay_ns
    window = [
        i
        for i, bar in enumerate(run.mark)
        if _bar_ns(bar)[0] <= active and _bar_ns(bar)[1] > protection.entry_fill_ns
    ]
    if not window:
        raise ValueError("the protection window needs its own mark bars")
    if any(protection.crossed(run.mark[i]) for i in window):
        return _rejected_stop(run, profile, active, base)
    stop_slot = _Slot(profile, OrderKind.STOP_MARKET, Liquidity.TAKER, budget)
    target_slot = _Slot(profile, OrderKind.TAKE_PROFIT, Liquidity.MAKER, budget)
    rule = None
    if protection.take_profit is not None:
        rule = _RuleA(
            OrderKind.TAKE_PROFIT,
            protection.exit_side(),
            protection.take_profit,
            protection.tick_size,
            run.policy.through_ticks(profile),
            run.policy.max_participation,
        )
    remaining = protection.quantity
    fills: list[Fill] = []
    for index in range(window[-1] + 1, len(run.contract)):
        bar = run.contract[index]
        if run.listing.refusal(_bar_ns(bar)[0]) is not None:
            break
        # Same-bar order: the stop is processed before the take-profit.
        if protection.crossed(run.mark[index]):
            found = _stop_level(run, profile, index, base)
            if isinstance(found, str):
                return _Exit(stop_slot.outcome("UNRESOLVED", tuple(fills), found), None)
            live, level = found
            fill_bar = run.contract[live]
            match_ns = max(_bar_ns(fill_bar)[0], active) + budget.algo_ns
            multiplier = 2 if profile is Profile.STRESS else 1
            fills.append(
                run.taker_fill(stop_slot.kind, fill_bar, level, multiplier, match_ns, remaining)
            )
            return _Exit(stop_slot.outcome("FILLED", tuple(fills), "STOP"), level)
        fill = None if rule is None else rule.fill(bar, remaining, active)
        if fill is not None:
            fills.append(fill)
            with localcontext(_EXACT):
                remaining -= fill.quantity
            if remaining == 0:
                return _Exit(target_slot.outcome("FILLED", tuple(fills), "TAKE_PROFIT"), None)
    if fills:
        return _Exit(target_slot.outcome("PARTIAL", tuple(fills)), None)
    return _Exit(stop_slot.outcome("OPEN"), None)


def protect_position_t0(
    protection: Protection,
    *,
    trades: tuple[CandleData, ...],
    marks: tuple[CandleData, ...],
    listing: Listing,
    costs: ExecutionCosts,
    policy: FillPolicy,
) -> FillResult:
    """T0 STOP_MARKET on the mark price, with an optional reduce-only take-profit (Rule A).

    The protection is active only after t_fill + L_ack + L_dec + L_order. A mark bar inside
    that window already through the stop rejects it (-2021) and a reduce-only MARKET follows
    at the first live bar after L_dec + L_order. A later mark cross fills at the contract
    level: BASE min(S_c, open), STRESS also the next-bar open; an exchange-side stop pays
    L_algo only. The stop precedes the take-profit in one bar. T0 cannot order prices inside
    a bar, so the result is labelled APPROX. BASE and STRESS exits can differ in kind.
    """
    if type(protection) is not Protection or type(costs) is not ExecutionCosts:
        raise TypeError("protection and costs are native typed inputs")
    _typed_inputs(listing, policy)
    contract = _series(trades, CandleKind.TRADE)
    mark = _series(marks, CandleKind.MARK)
    if len(contract) != len(mark) or any(
        c.open_time_ms != m.open_time_ms or c.symbol != m.symbol
        for c, m in zip(contract, mark, strict=True)
    ):
        raise ValueError("contract and mark bars are aligned minute by minute")
    for left, right in pairwise(contract):
        if (right.open_time_ms - left.open_time_ms) * NS_PER_MS != MINUTE_NS:
            raise ValueError("stop scanning needs contiguous minutes")
    run = _StopRun(protection, contract, mark, listing, costs.total_bps(), policy)
    base = _stop_profile(run, Profile.BASE, None)
    stress = _stop_profile(run, Profile.STRESS, base)
    return FillResult(
        DataTier.T0,
        protection.exit_side(),
        contract[0].symbol if contract else "",
        None,
        (LabLabel.ESTIMATE, LabLabel.APPROX),
        base.outcome,
        stress.outcome,
    )


@dataclass(frozen=True, slots=True)
class AuditIdentity:
    """The result-row identity a FillAuditRecord carries besides the fill itself."""

    key: InstrumentKey
    context: ResultContext
    experiment_ref: str
    trial_ref: str
    trade_ref: str
    order_ref: str


def fill_audit_record(
    result: FillResult, profile: Profile, index: int, *, identity: AuditIdentity, sequence: int
) -> FillAuditRecord:
    """One FillAuditRecord row for one fill of one profile; fill_path names tier/kind/profile."""
    if type(result) is not FillResult or type(profile) is not Profile:
        raise TypeError("audit takes the native FillResult and Profile")
    if type(identity) is not AuditIdentity or identity.key.symbol != result.symbol:
        raise ValueError("audit key is the instrument of the fill")
    fill = result.outcome(profile).fills[index]
    return FillAuditRecord(
        experiment_ref=identity.experiment_ref,
        trial_ref=identity.trial_ref,
        sequence=sequence,
        context=identity.context,
        trade_ref=identity.trade_ref,
        order_ref=identity.order_ref,
        key=identity.key,
        match_ns=fill.match_ns,
        price=fill.price,
        quantity=fill.quantity,
        fill_path=result.fill_path(profile, index),
        source_event_ref=fill.source_event_ref,
    )
