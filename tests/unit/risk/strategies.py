"""Hypothesis strategies of the risk tests (Phase 4): limit sets consistent BY CONSTRUCTION.

Plan section 3: "consistent limit sets are built by construction (never filtered)". A ``LimitDraw``
holds integer choices only; ``limit_values`` turns them into the ten orderings of task R1 by
building each limit on the one it must not exceed (an initial risk is a share of the per-trade
risk, an open risk lies between the cluster risk and 1, the gross cap is a share of the leverage
cap times the margin fraction, a family leverage lies between 1 and the leverage cap). Every value
is an exact decimal (the shares are whole percents and basis points), the keys a draw does not
choose keep their registry default, and nothing is ever rejected afterwards.

The example tests use ``limit_values`` with chosen draws; only the property files of the phase draw
them through Hypothesis (``limit_draws``, ``limit_sets``).

The guard fence (AMENDMENT 8 section 3, property P9) draws his ceilings (``CeilingDraw``), the
figures a live safe box publishes (``LiveGuardDraw``), the virtual account that PaperGuardFacts
are computed from (``PaperGuardDraw``) and the position an ADD grows (``HeldDraw``) the same way:
exact decimals on chosen grids, every value in its legal range by construction, and pure functions
that install them on a fixture record.
"""

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Context, Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from hypothesis import strategies as st

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.family_support import flat_table
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_bybit_spec,
    make_fees,
    make_inputs,
    make_liquidity,
    make_mark,
    make_market,
    make_okx_spec,
    make_pool,
    make_position,
    make_reservation,
    make_spec,
    make_top,
    make_venue_operating,
    make_working_entry,
)
from tests.unit.risk.support import LIMIT_VALUES, make_intent
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import (
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    MarginMode,
    VenueSteps,
)
from trader_domain.risk_aggregate import AggregatePolicy
from trader_domain.risk_book import BookTerms, ExposureKind, RiskScope
from trader_domain.risk_ceilings import (
    FenceLeg,
    PaperAccount,
    PaperPendingEntry,
    PaperPool,
    PaperPosition,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_evaluate import (
    AggregateContext,
    DerivedInputs,
    EvaluationPolicy,
    InstrumentDerived,
)
from trader_domain.risk_inputs import (
    BracketBasis,
    CanaryOtherVenues,
    CanarySource,
    CoinMappingFacts,
    CoinMatch,
    FundingSample,
    GuardLeverageBound,
    HeldPosition,
    InstrumentRiskSpec,
    ReservationView,
    RiskInputs,
    WorkingEntry,
)
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST, RiskBook, TradeIntent
from trader_domain.risk_limits import (
    LIMIT_FAMILIES,
    LimitSetStatus,
    RiskLimitSet,
    family_key,
)
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import (
    AtrEstimate,
    CorrelationMatrix,
    CvarModel,
    ScenarioSet,
    VolEstimate,
    VolQuality,
)
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, VenueId

PERCENT: Final = 100
BASIS_POINTS: Final = 10_000
_EXACT: Final = Context(prec=60)
_K: Final = "risk.limits."


@dataclass(frozen=True, slots=True)
class LimitDraw:
    """The integer choices of one consistent limit set.

    ``per_trade_bp`` is the per-trade risk in basis points (1 to 10000); every ``*_pct`` is a whole
    percent: of the room it may use (0 to 100) for a limit that lies above another one, of the
    limit below which it lies (1 to 100) for one that lies under another. ``leverage`` is the cap
    (1 to 125); the five family values come in ``LIMIT_FAMILIES`` order.
    """

    per_trade_bp: int
    initial_pct: int
    probe_pct: int
    cluster_pct: int
    open_pct: int
    daily_pct: int
    drawdown_pct: int
    position_stress_pct: int
    stress_pct: int
    cvar_pct: int
    family_risk_pct: tuple[int, int, int, int, int]
    leverage: int
    margin_pct: int
    gross_pct: int
    notional_pct: int
    underlying_pct: int
    net_pct: int
    family_leverage_pct: tuple[int, int, int, int, int]


def _decimal(value: Fraction) -> Decimal:
    """The exact decimal of a fraction whose denominator divides a power of ten."""
    return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))


def _above(base: Fraction, pct: int) -> Fraction:
    """A value from ``base`` (0 %) to 1 (100 %)."""
    return base + (1 - base) * Fraction(pct, PERCENT)


def _under(base: Fraction, pct: int) -> Fraction:
    """A value from just above 0 (1 %) to ``base`` (100 %)."""
    return base * Fraction(pct, PERCENT)


def limit_values(draw: LimitDraw) -> dict[str, object]:
    """Every ``risk.limits.*`` value of the draw (the rest at its registry default)."""
    per_trade = Fraction(draw.per_trade_bp, BASIS_POINTS)
    initial = _under(per_trade, draw.initial_pct)
    cluster = _above(per_trade, draw.cluster_pct)
    daily = _above(per_trade, draw.daily_pct)
    position_stress = _above(per_trade, draw.position_stress_pct)
    margin = Fraction(draw.margin_pct, PERCENT)
    gross = _under(draw.leverage * margin, draw.gross_pct)
    shares = {
        "max_risk_per_trade_fraction": per_trade,
        "initial_risk_fraction": initial,
        "probe_risk_fraction": _under(initial, draw.probe_pct),
        "max_cluster_risk_fraction": cluster,
        "max_open_risk_fraction": _above(cluster, draw.open_pct),
        "daily_loss_fraction": daily,
        "max_drawdown_fraction": _above(daily, draw.drawdown_pct),
        "max_position_stress_fraction": position_stress,
        "max_stress_loss_fraction": _above(position_stress, draw.stress_pct),
        "max_portfolio_cvar_fraction": _above(per_trade, draw.cvar_pct),
        "max_margin_fraction": margin,
        "max_gross_exposure_fraction": gross,
        "max_position_notional_fraction": _under(gross, draw.notional_pct),
        "max_underlying_notional_fraction": _under(gross, draw.underlying_pct),
        "max_net_exposure_fraction": _under(gross, draw.net_pct),
    }
    values: dict[str, object] = dict(LIMIT_VALUES)
    values.update({_K + name: _decimal(share) for name, share in shares.items()})
    values[_K + "max_leverage"] = draw.leverage
    for family, risk_pct, leverage_pct in zip(
        LIMIT_FAMILIES, draw.family_risk_pct, draw.family_leverage_pct, strict=True
    ):
        values[family_key(family, "max_risk_fraction")] = _decimal(_above(per_trade, risk_pct))
        values[family_key(family, "max_leverage")] = (
            1 + (draw.leverage - 1) * leverage_pct // PERCENT
        )
    return values


_ROOM: Final = st.integers(min_value=0, max_value=PERCENT)
_SHARE: Final = st.integers(min_value=1, max_value=PERCENT)
_FIVE_ROOMS: Final = st.tuples(_ROOM, _ROOM, _ROOM, _ROOM, _ROOM)


def limit_draws() -> st.SearchStrategy[LimitDraw]:
    """Any draw of a consistent limit set."""
    return st.builds(
        LimitDraw,
        per_trade_bp=st.integers(min_value=1, max_value=BASIS_POINTS),
        initial_pct=_SHARE,
        probe_pct=_SHARE,
        cluster_pct=_ROOM,
        open_pct=_ROOM,
        daily_pct=_ROOM,
        drawdown_pct=_ROOM,
        position_stress_pct=_ROOM,
        stress_pct=_ROOM,
        cvar_pct=_ROOM,
        family_risk_pct=_FIVE_ROOMS,
        leverage=st.integers(min_value=1, max_value=MAX_LEVERAGE_REQUEST),
        margin_pct=_SHARE,
        gross_pct=_SHARE,
        notional_pct=_SHARE,
        underlying_pct=_SHARE,
        net_pct=_SHARE,
        family_leverage_pct=_FIVE_ROOMS,
    )


def limit_sets(
    status: LimitSetStatus = LimitSetStatus.USER_SET,
) -> st.SearchStrategy[RiskLimitSet]:
    """Any consistent limit set, built by construction."""
    return limit_draws().map(
        lambda draw: RiskLimitSet.from_values(limit_values(draw), status=status)
    )


# ---------------------------------------------------------------------------------------------
# The guard fence (AMENDMENT 8 section 3, property P9)
# ---------------------------------------------------------------------------------------------


def _scaled(low: int, high: int, exponent: int) -> st.SearchStrategy[Decimal]:
    """The exact decimals ``n x 10**exponent`` for ``n`` from ``low`` to ``high``."""
    return st.integers(min_value=low, max_value=high).map(lambda n: Decimal(n).scaleb(exponent))


# A risk share in (0, 10 %]: one time in three in hundred-thousandths up to .5 %, where a fence
# binds below the core's cold-start Kelly cap of .25 %, otherwise in thousandths up to his 10 %.
_RISK_SHARES: Final = st.integers(min_value=0, max_value=2).flatmap(
    lambda branch: _scaled(1, 500, -5) if branch == 0 else _scaled(1, 100, -3)
)
# A published headroom in USD: one time in four in cents up to 100 USD, where it binds a small
# entry, otherwise in whole USD from 100 to 5,000.
_HEADROOMS: Final = st.integers(min_value=0, max_value=3).flatmap(
    lambda branch: _scaled(0, 10_000, -2) if branch == 0 else _scaled(100, 5_000, 0)
)
_PERCENT_USED: Final = st.integers(min_value=0, max_value=PERCENT - 1)
_INACTIVE_CANARY: Final = CanaryFacts(
    active=False, evidence_venue=None, risk_cap_fraction=None, max_positions_per_venue=0
)


@dataclass(frozen=True, slots=True)
class CeilingDraw:
    """His numbers the fence reads from CeilingView: the risk-per-trade ceiling, the leverage
    ceiling, the buffer B beyond the stop, the open-position ceiling, the venue's fee constant f_v,
    the slippage constant a, the maintenance floor m_min, his gap-budget switch (G9g) and his
    exec.entry.max_slippage_bps (every family), which caps the price a MARKET intent becomes."""

    risk_per_trade: Decimal
    leverage: int
    buffer: Decimal
    open_positions: int
    fee: Decimal
    slippage: Decimal
    m_min: Decimal
    gap_budget_on: bool
    max_slippage_bps: Decimal


def ceiling_draws() -> st.SearchStrategy[CeilingDraw]:
    """Any legal draw of his fence numbers, around his proposed defaults (P4:1655-1666)."""
    return st.builds(
        CeilingDraw,
        risk_per_trade=_RISK_SHARES,
        leverage=st.integers(min_value=1, max_value=50),
        buffer=_scaled(0, 50, -1),  # 0 to 5, his 3
        open_positions=st.just(10) | st.integers(min_value=1, max_value=10),
        fee=_scaled(0, 20, -4),  # 0 to .2 %, his .06 %
        slippage=_scaled(0, 50, -4),  # 0 to .5 %, his .2 %
        m_min=_scaled(50, 200, -4),  # the guard's floor .5 % to 2 %
        gap_budget_on=st.booleans(),
        # 1 to 30 bp: below the policy's 20 bp two times in three, so his cap is then the tighter.
        max_slippage_bps=_scaled(1, 30, 0),
    )


def ceiling_view(base: CeilingView, draw: CeilingDraw, venue: VenueId) -> CeilingView:
    """``base`` with the drawn numbers (its version, hash and other keys kept)."""
    values: dict[CeilingKey, Decimal | MarginMode] = {
        **base.values,
        CeilingKey.RISK_PER_TRADE: draw.risk_per_trade,
        CeilingKey.LEVERAGE: Decimal(draw.leverage),
        CeilingKey.LIQ_BUFFER_MULT: draw.buffer,
        CeilingKey.OPEN_POSITIONS: Decimal(draw.open_positions),
    }
    return replace(
        base,
        values=values,
        f_v={**base.f_v, venue: draw.fee},
        slippage_allowance=draw.slippage,
        m_min=draw.m_min,
        gap_budget_on=draw.gap_budget_on,
        max_slippage_bps=dict.fromkeys(base.max_slippage_bps, draw.max_slippage_bps),
    )


@dataclass(frozen=True, slots=True)
class CanaryDraw:
    """An active canary (G16): its risk cap, its position count per venue, the venue that gathers
    the evidence and what the other venues do meanwhile."""

    risk_cap: Decimal
    max_positions: int
    evidence_venue: VenueId
    other_venues: CanaryOtherVenues


def canary_draws() -> st.SearchStrategy[CanaryDraw | None]:
    """No canary (three times in four), or an active one."""
    return st.one_of(
        st.none(),
        st.none(),
        st.none(),
        st.builds(
            CanaryDraw,
            risk_cap=_RISK_SHARES,
            max_positions=st.integers(min_value=0, max_value=3),
            evidence_venue=st.sampled_from((VenueId.BINANCE, VenueId.BYBIT)),
            other_venues=st.sampled_from(tuple(CanaryOtherVenues)),
        ),
    )


def canary_facts(draw: CanaryDraw | None) -> CanaryFacts:
    """The canary block of a draw (inactive for None)."""
    if draw is None:
        return _INACTIVE_CANARY
    return CanaryFacts(
        active=True,
        evidence_venue=draw.evidence_venue,
        risk_cap_fraction=draw.risk_cap,
        max_positions_per_venue=draw.max_positions,
    )


@dataclass(frozen=True, slots=True)
class LiveGuardDraw:
    """The figures a live safe box publishes for one venue and globally (GR-1): E_v, the risk
    step, the daily, drawdown, total, fast and gap headrooms (A_v already subtracted), the gap
    switch, the open count and its maximum, the venue's pending entries and the canary."""

    equity_usd: Decimal
    step: Decimal
    daily_usd: Decimal
    drawdown_usd: Decimal
    total_usd: Decimal
    fast_usd: Decimal
    fast_total_usd: Decimal
    gap_usd: Decimal
    gap_budget_on: bool
    open_count: int
    open_count_max: int
    pending_entries: int
    canary: CanaryDraw | None


def live_guard_draws() -> st.SearchStrategy[LiveGuardDraw]:
    """Any open live snapshot: no latch or block, every figure drawn."""
    return st.builds(
        LiveGuardDraw,
        equity_usd=_scaled(500, 20_000, 0),
        step=_RISK_SHARES,
        daily_usd=_HEADROOMS,
        drawdown_usd=_HEADROOMS,
        total_usd=_HEADROOMS,
        fast_usd=_HEADROOMS,
        fast_total_usd=_HEADROOMS,
        gap_usd=_HEADROOMS,
        gap_budget_on=st.booleans(),
        open_count=st.just(0) | st.integers(min_value=0, max_value=10),
        open_count_max=st.just(10) | st.integers(min_value=0, max_value=10),
        pending_entries=st.integers(min_value=0, max_value=3),
        canary=canary_draws(),
    )


def live_guard_facts(base: GuardFacts, draw: LiveGuardDraw, venue: VenueId) -> GuardFacts:
    """``base`` (an open live snapshot) with the drawn figures for ``venue`` and globally."""
    facts = base.venues[venue]
    facts = replace(
        facts,
        equity_guard_usd=draw.equity_usd,
        steps=replace(facts.steps, risk_per_trade=draw.step),
        headroom_daily_usd=draw.daily_usd,
        headroom_drawdown_usd=draw.drawdown_usd,
        headroom_fast_usd=draw.fast_usd,
        pending_entries=draw.pending_entries,
        canary=canary_facts(draw.canary),
    )
    return replace(
        base,
        venues=MappingProxyType({**base.venues, venue: facts}),
        headroom_total_usd=draw.total_usd,
        headroom_fast_total_usd=draw.fast_total_usd,
        headroom_gap_usd=draw.gap_usd,
        gap_budget_on=draw.gap_budget_on,
        open_count=draw.open_count,
        open_count_max=draw.open_count_max,
    )


@dataclass(frozen=True, slots=True)
class PendingDraw:
    """A dispatched virtual pending entry on another symbol: its base quantity and leverage."""

    quantity: Decimal
    leverage: int


@dataclass(frozen=True, slots=True)
class PaperGuardDraw:
    """A virtual venue whose PaperGuardFacts the GR-1 formulas compute (paper_guard_facts).

    Each budget is drawn as the share already used of it, so every headroom is positive before
    the pending entries' A_v: ``day_used`` percent of the daily step's budget lost since the day
    start, a peak ``peak_used`` percent of the drawdown step above the equity, reference capital
    at ``reference`` percent of the equity under his .40 total ceiling, and ``fast_used`` percent
    of the fast step spent. ``step`` is the guard's risk-per-trade step."""

    day_start_usd: Decimal
    daily: Decimal
    day_used: int
    drawdown: Decimal
    peak_used: int
    reference: int
    fast: Decimal
    fast_used: int
    step: Decimal
    pending: tuple[PendingDraw, ...]
    canary: CanaryDraw | None


_PENDING_SYMBOLS: Final = ("ETHUSDT", "SOLUSDT")
_PENDING_PRICE: Final = Decimal(100)
_PENDING_STOP: Final = Decimal(99)


def paper_guard_draws() -> st.SearchStrategy[PaperGuardDraw]:
    """Any open virtual venue (no latch, no drawdown rest)."""
    pending = st.builds(
        PendingDraw,
        quantity=_scaled(1, 200, -1),
        leverage=st.integers(min_value=1, max_value=20),
    )
    return st.builds(
        PaperGuardDraw,
        day_start_usd=_scaled(1000, 20_000, 0),
        daily=_scaled(1, 200, -3),  # (0, his .20]
        day_used=_PERCENT_USED,
        drawdown=_scaled(1, 250, -3),  # (0, his .25]
        peak_used=_PERCENT_USED,
        reference=st.integers(min_value=50, max_value=166),  # below 1/.6 of E
        fast=_scaled(1, 100, -3),  # (0, his .10]
        fast_used=_PERCENT_USED,
        step=_RISK_SHARES,
        pending=st.lists(pending, max_size=len(_PENDING_SYMBOLS)).map(tuple),
        canary=canary_draws(),
    )


def paper_guard_account(
    draw: PaperGuardDraw, *, book: RiskBook, venue: VenueId, now_ns: int
) -> tuple[PaperAccount, PaperSteps]:
    """The virtual account and steps of a draw: one USDT pool holding the equity E."""
    day = draw.day_start_usd
    equity = day - day * draw.daily * draw.day_used / PERCENT
    peak = equity + equity * draw.drawdown * draw.peak_used / PERCENT
    pending = tuple(
        PaperPendingEntry(
            symbol=symbol,
            pool_id="USDT",
            leg=FenceLeg(
                side=PositionDirection.LONG,
                entry_price=_PENDING_PRICE,
                quantity=item.quantity,
                contract_size=None,
            ),
            declared_stop=_PENDING_STOP,
            mark_price=_PENDING_PRICE,
            leverage=item.leverage,
            predicted_rate=Decimal(0),
            last_rate=Decimal(0),
        )
        for symbol, item in zip(_PENDING_SYMBOLS, draw.pending, strict=False)
    )
    account = PaperVenueAccount(
        venue=venue,
        pools=(
            PaperPool(
                pool_id="USDT", wallet_balance=equity, margin_balance=equity, usd_price=Decimal(1)
            ),
        ),
        positions=(),
        pending_entries=pending,
        day_start_equity_usd=day,
        hwm_nav=peak,
        nav_units=Decimal(1),
        reference_capital_usd=equity * draw.reference / PERCENT,
        fast_realized_pnl_usd=-(day * draw.fast * draw.fast_used / PERCENT),
    )
    steps = PaperSteps(
        venues={
            venue: VenueSteps(
                risk_per_trade=draw.step,
                daily_loss=draw.daily,
                drawdown=draw.drawdown,
                last_up_ns=None,
            )
        },
        fast=GlobalSteps(fast=draw.fast, last_up_ns=None),
    )
    return PaperAccount(book=book, venues=(account,), as_of_ns=now_ns, facts_seq=1), steps


# The coin prices of an entry: each divides 1,000 USD exactly (the COIN-M fixture's coin pool).
_FENCE_PRICES: Final = tuple(Decimal(price) for price in (100, 250, 2500, 20_000, 80_000))
_FENCE_FAMILIES: Final = (
    ContractFamily.CRYPTO_PERPETUAL,
    ContractFamily.QUARTERLY_DELIVERY,
    ContractFamily.COIN_M_PERPETUAL,
    ContractFamily.COIN_M_DELIVERY,
)


@dataclass(frozen=True, slots=True)
class EntryDraw:
    """A new entry: its family and side, the coin's mark price, a LIMIT price ``offset_bp`` basis
    points from the mark (None for a MARKET entry), the declared stop's distance from the entry
    as a share of it (off the tick grid as often as not), the request as a notional share of the
    equity (at most 9 %, see ``entry_draws``), and the predicted and last funding rates of a
    perpetual."""

    family: ContractFamily
    side: PositionDirection
    price: Decimal
    offset_bp: int | None
    stop: Decimal
    notional: Decimal
    predicted_rate: Decimal
    last_rate: Decimal


def entry_draws() -> st.SearchStrategy[EntryDraw]:
    """Any new LONG or SHORT entry on the four crypto families.

    The request stays below 10 % of the equity in notional, so that on the family_case book the
    leverage-dependent core caps never bind (position stress .3 x N <= .03 x E, total stress, the
    margin budget and the 1,000 USD COIN-M coin pool): the leverage is then chosen by the fence
    (G9g against G7) and the core binds through the risk caps alone. Where those core caps bind,
    R9 and verify_approval disagree on two edges outside the fence, both reported: a per-unit
    stress rounded away from zero against verify's exact lowest-leverage search, and a COIN-M short
    MARKET entry's pool cost taken at the market while verify prices the LIMIT it becomes."""
    return st.builds(
        EntryDraw,
        family=st.sampled_from(_FENCE_FAMILIES),
        side=st.sampled_from((PositionDirection.LONG, PositionDirection.SHORT)),
        price=st.sampled_from(_FENCE_PRICES),
        offset_bp=st.none() | st.integers(min_value=-30, max_value=30),
        # .15 % (1.5 ATR of the fixture) to 2 % in tenths of a basis point, or thousandths up to
        # 20 %, where (B + 1) d reaches 1 from B = 4 on.
        stop=st.one_of(_scaled(150, 2000, -5), _scaled(20, 200, -3)),
        notional=_scaled(1, 9, -2),
        predicted_rate=_scaled(-300, 300, -5),
        last_rate=_scaled(-300, 300, -5),
    )


@dataclass(frozen=True, slots=True)
class ReservationDraw:
    """The book's own reservation of a long entry on another linear perpetual (ETHUSDT at 100):
    its base quantity, its stop's distance below the entry, the USDT margin it reserved as a
    percentage of its notional, and whether Phase 5 has dispatched it."""

    quantity: Decimal
    stop: Decimal
    margin_pct: int
    dispatched: bool


def reservation_draws() -> st.SearchStrategy[ReservationDraw]:
    """Any reservation of 10 to 900 USD notional."""
    return st.builds(
        ReservationDraw,
        quantity=_scaled(1, 90, -1),
        stop=_scaled(5, 50, -3),  # .5 % to 5 %
        margin_pct=st.integers(min_value=10, max_value=PERCENT),
        dispatched=st.booleans(),
    )


@dataclass(frozen=True, slots=True)
class HeldDraw:
    """The open ISOLATED position an ADD grows (the entry's symbol, side and trade): its notional
    as a percentage of the request's, its entry ``profit_pct`` percent of the way from the ADD's
    price to the declared stop (the ADD is a LIMIT at or better than the mark, so the mark and
    the price are on the position's profit side and the stop on its loss side: it never averages
    down, RK-55), its leverage in force L_g, and the close outcome X_pos the guard publishes for
    it, in basis points of its notional (a loss below zero)."""

    notional_pct: int
    profit_pct: int
    leverage: int
    x_pos_bp: int


def held_draws() -> st.SearchStrategy[HeldDraw]:
    """Any held position of 10 to 60 % of the request, so that the trade's whole risk budget
    (RK-46) leaves the ADD room as often as not."""
    return st.builds(
        HeldDraw,
        notional_pct=st.integers(min_value=10, max_value=60),
        profit_pct=st.integers(min_value=0, max_value=PERCENT - 1),
        leverage=st.integers(min_value=1, max_value=5),
        x_pos_bp=st.integers(min_value=-300, max_value=50),
    )


@dataclass(frozen=True, slots=True)
class FenceDraw:
    """One generated P9 case: the book, the entry, his ceilings, the guard facts the book reads
    (a live safe-box snapshot on LIVE, PaperGuardFacts of a virtual venue otherwise), the fence
    margin (risk.guard.fence_margin), guard.leverage_bound (m_eff above the floor and L_max), the
    limit set's leverage cap (on every family), whether the entry runs on the fast path, the
    book's own reservation, if any, and the held position the intent ADDs to (None: a new entry
    on a flat symbol)."""

    book: RiskBook
    entry: EntryDraw
    ceiling: CeilingDraw
    guard: LiveGuardDraw | PaperGuardDraw
    fence_margin: Decimal
    m_eff_over_floor: Decimal
    guard_l_max: int
    leverage_cap: int
    fast: bool
    reservation: ReservationDraw | None
    held: HeldDraw | None


def fence_draws() -> st.SearchStrategy[FenceDraw]:
    """Any P9 case on any book; LIVE reads a live snapshot and every other book PaperGuardFacts."""

    def on(book: RiskBook) -> st.SearchStrategy[FenceDraw]:
        guard: st.SearchStrategy[LiveGuardDraw | PaperGuardDraw] = (
            live_guard_draws() if book is RiskBook.LIVE else paper_guard_draws()
        )
        return st.builds(
            FenceDraw,
            book=st.just(book),
            entry=entry_draws(),
            ceiling=ceiling_draws(),
            guard=guard,
            fence_margin=_scaled(0, 100, -3),  # 0 to 10 %, his .02
            m_eff_over_floor=_scaled(0, 100, -4),
            guard_l_max=st.integers(min_value=1, max_value=50),
            # From 3, where the gross cap 1.5 still fits 3 x the .60 margin share, to 50.
            leverage_cap=st.integers(min_value=3, max_value=50),
            fast=st.booleans(),
            reservation=st.none() | reservation_draws(),
            held=st.none() | held_draws(),
        )

    return st.sampled_from(tuple(RiskBook)).flatmap(on)
