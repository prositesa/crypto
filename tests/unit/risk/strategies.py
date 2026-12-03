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

Books across venues (multi-venue task MV14c, the properties MVP-1 to MVP-7): ``mv_draws`` draws a
book of one to three venues by construction (E_v from 10 to 1,000,000 USD, positions, resting
entries and reservations on either side, a multiplier coin, stale venues), ``mv_world`` installs
one as every input of a PAPER decision on any of its venues, and ``oracle_rows``,
``oracle_excess`` and ``oracle_room`` are the Fraction oracle of P4 R7's rows and portfolio caps
over its raw facts (no engine helper is called).
"""

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Context, Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Any, Final

from hypothesis import settings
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
from trader.config.keys import AGGREGATE_LAYER_KEYS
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
    AccountState,
    BracketBasis,
    BracketTable,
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
    RiskMethod,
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
        headroom_total_usd=draw.total_usd,
        headroom_fast_usd=draw.fast_usd,
        headroom_gap_usd=draw.gap_usd,
        open_count=draw.open_count,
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
    start, a peak ``peak_used`` percent of the drawdown step above the equity, a total-loss HWM
    at least ``reference`` percent of equity and at least that peak, and ``fast_used`` percent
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
        realized_day_pnl_usd=equity - day,
        total_hwm_nav=max(peak, equity * draw.reference / PERCENT),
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


# ---------------------------------------------------------------------------------------------
# Books across venues (multi-venue task MV14c: the properties MVP-1 to MVP-7, RK-T06 on 3 venues)
# ---------------------------------------------------------------------------------------------

MV_VENUES: Final = (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX)
"""The venues of a book across venues: the three USDT venues of the multi-venue plan. Kraken (a
USD venue) joins the aggregate layer with task KR12 (MVP-6 on its flows, MVP-8 to MVP-10 of the
Kraken plan); ``MV_SEGMENTS`` is the seam that names a venue's segment, and nothing here is
Binance's alone."""
MV_SEGMENTS: Final = MappingProxyType(
    {
        VenueId.BINANCE: ContractVenue.USD_M,
        VenueId.BYBIT: ContractVenue.BYBIT_LINEAR,
        VenueId.OKX: ContractVenue.OKX_SWAP,
    }
)
"""The linear USDT segment each venue of a book across venues trades."""
MV_PRICE: Final = Decimal(100)
"""The USD index of every coin of a book across venues."""
MV_SCALE: Final = 1000
"""The price-unit multiplier of a scaled instrument (Binance's and Bybit's 1000PEPEUSDT)."""
MV_OKX_CONTRACT: Final = Decimal("0.01")
"""The coins of one contract (ctVal x ctMult) of every OKX instrument of these books."""
MV_STRESS: Final = Decimal("0.3")
"""The stress move of every coin and side (the book terms of these books)."""
MV_COINS: Final = ("BTC", "ETH", "PEPE")
"""The coins of the property books. PEPE is a multiplier coin: 1000PEPEUSDT on Binance and Bybit
(a price-unit multiplier of 1000 in the coin map), PEPE-USDT-SWAP on OKX; one CoinKey, PEPE."""
MV_SCALED: Final = frozenset({(VenueId.BINANCE, "PEPE"), (VenueId.BYBIT, "PEPE")})
MV_FLAWS: Final = ("fresh", "old", "unreconciled", "future")
"""How a venue's account snapshot is known: read now, read a minute ago (older than the 10 s
account age of these books), not reconciled, or stamped a minute ahead of now. Rule MV-0: the
last three are stale."""
MV_FLAW_NS: Final = 60 * NS_PER_S
MV_ACCOUNT_AGE_NS: Final = 10 * NS_PER_S
MV_KINDS: Final = (ExposureKind.POSITION, ExposureKind.WORKING_ENTRY, ExposureKind.RESERVATION)
MV_LEVERAGES: Final = (1, 2, 4, 5)
"""The leverages of the bets: each divides a power of ten, so every margin is an exact decimal."""
MV_STOP: Final = Decimal("0.01")
"""The stop distance of a candidate entry, a share of its price (1 USD per coin)."""


def mv_scaled(venue: VenueId, coin: str) -> bool:
    """True when ``coin`` trades on ``venue`` in thousands of coins."""
    return (venue, coin) in MV_SCALED


def mv_symbol(venue: VenueId, coin: str) -> str:
    """The symbol of ``coin``'s linear USDT perpetual on ``venue``."""
    base = f"{MV_SCALE}{coin}" if mv_scaled(venue, coin) else coin
    return f"{base}-USDT-SWAP" if venue is VenueId.OKX else f"{base}USDT"


def mv_price(venue: VenueId, coin: str) -> Decimal:
    """The price of one unit of the instrument's own quantity: the coin's index, times the
    multiplier of a scaled instrument."""
    return MV_PRICE * MV_SCALE if mv_scaled(venue, coin) else MV_PRICE


def mv_spec(venue: VenueId, coin: str) -> InstrumentRiskSpec:
    """The TRADING instrument of ``coin`` on ``venue`` with a cent tick and the captured row's
    filters of that venue (Binance's BTCUSDT, Bybit's linear BTCUSDT, OKX's BTC-USDT-SWAP with
    contracts of ``MV_OKX_CONTRACT`` coins).

    Raises:
        ValueError: a venue without a segment in ``MV_SEGMENTS`` (Kraken until KR12).
    """
    if venue not in MV_SEGMENTS:
        raise ValueError(f"{venue.value} has no segment in a book across venues yet")
    fields: dict[str, object] = {
        "symbol": mv_symbol(venue, coin),
        "base_asset": f"{MV_SCALE}{coin}" if mv_scaled(venue, coin) else coin,
        "tick": Decimal(".01"),
        "underlying_type": UnderlyingKind.COIN,
        "underlying_sub_types": None,
    }
    if venue is VenueId.BINANCE:
        return make_spec(**fields)
    if venue is VenueId.BYBIT:
        return make_bybit_spec(**fields, status_raw="TRADING")
    return make_okx_spec(**fields, status_raw="TRADING", contract_value=MV_OKX_CONTRACT)


def mv_quantity(venue: VenueId, coin: str, cents: int) -> Decimal:
    """The instrument's own quantity of ``cents`` hundredths of a coin: coins on Binance and Bybit
    (thousands of coins on a scaled instrument), contracts on OKX."""
    units = Fraction(cents, PERCENT)
    if mv_scaled(venue, coin):
        units /= MV_SCALE
    if venue is VenueId.OKX:
        units /= Fraction(MV_OKX_CONTRACT)
    return _decimal(units)


@dataclass(frozen=True, slots=True)
class MvVenue:
    """One venue of a book across venues: its USDT pool of ``equity`` USD (E_v) and how its
    account snapshot is known (``MV_FLAWS``)."""

    venue: VenueId
    equity: Decimal
    flaw: str = "fresh"

    @property
    def fresh(self) -> bool:
        """True when rule MV-0 counts the venue's equity."""
        return self.flaw == "fresh"


@dataclass(frozen=True, slots=True)
class MvRow:
    """One bet a venue's book holds at the coin's price: an ISOLATED position (its wallet the
    notional over ``leverage``), a working entry (its margin unknown: the whole notional) or one
    of the book's reservations (its margin the notional over ``leverage``), of ``cents``
    hundredths of a coin (a whole number of coins on a scaled instrument) on ``side``, its stop
    ``stop_bp`` basis points from the price on the loss side. A reservation is ``dispatched``
    when Phase 5 has sent its order (the venue's guard fence then counts it among the venue's
    pending entries, no longer among the book's reservations; the AGGREGATE layer counts it
    either way)."""

    venue: VenueId
    kind: ExposureKind
    coin: str
    side: PositionDirection
    cents: int
    stop_bp: int
    leverage: int
    dispatched: bool = False

    @property
    def notional(self) -> Fraction:
        """The row's notional in USD (a cent of a coin is a dollar at ``MV_PRICE``)."""
        return Fraction(self.cents, PERCENT) * Fraction(MV_PRICE)

    @property
    def stop(self) -> Decimal:
        """The stop price in the instrument's own price unit."""
        price = mv_price(self.venue, self.coin)
        sign = 1 if self.side is PositionDirection.LONG else -1
        return price - sign * price * self.stop_bp / BASIS_POINTS


@dataclass(frozen=True, slots=True)
class MvDraw:
    """A book across one to three venues (Binance, the candidate's venue, first and fresh), the
    bets it holds (at most one of each kind per instrument, none on the candidate's own
    instrument) and a LONG candidate on Binance in ``coin`` asking ``request_bp`` basis points of
    Binance's equity in notional."""

    venues: tuple[MvVenue, ...]
    rows: tuple[MvRow, ...]
    coin: str
    request_bp: int

    def all_fresh(self) -> "MvDraw":
        """The same book with every venue read now."""
        return replace(self, venues=tuple(replace(item, flaw="fresh") for item in self.venues))

    @property
    def stale(self) -> frozenset[VenueId]:
        """The stale venues (rule MV-0)."""
        return frozenset(item.venue for item in self.venues if not item.fresh)


def mv_equities(low_exponent: int = 1) -> st.SearchStrategy[Decimal]:
    """An E_v of one to ten times a power of ten, from ``10 ** low_exponent`` to 1,000,000 USD."""
    return st.builds(
        lambda mantissa, exponent: Decimal(mantissa).scaleb(exponent),
        st.integers(min_value=1, max_value=10),
        st.integers(min_value=low_exponent, max_value=5),
    )


def mv_row_draws(
    venue: MvVenue, kind: ExposureKind, coin: str, *, max_share_bp: int = 2000
) -> st.SearchStrategy[MvRow]:
    """A bet of ``kind`` in ``coin`` on ``venue``: a notional of .1 % to ``max_share_bp`` basis
    points of its E_v (at least a cent of a coin, a whole coin on a scaled instrument), either
    side, a stop .5 to 10 % away; a reservation dispatched or not."""

    def build(
        side: PositionDirection, share_bp: int, stop_bp: int, leverage: int, dispatched: bool
    ) -> MvRow:
        notional = Fraction(venue.equity) * share_bp / BASIS_POINTS
        cents = _mv_cents(venue.venue, coin, notional)
        sent = dispatched and kind is ExposureKind.RESERVATION
        return MvRow(venue.venue, kind, coin, side, cents, stop_bp, leverage, sent)

    return st.builds(
        build,
        side=st.sampled_from((PositionDirection.LONG, PositionDirection.SHORT)),
        share_bp=st.integers(min_value=10, max_value=max_share_bp),
        stop_bp=st.integers(min_value=50, max_value=1000),
        leverage=st.sampled_from(MV_LEVERAGES),
        dispatched=st.booleans(),
    )


def _mv_cents(venue: VenueId, coin: str, notional: Fraction) -> int:
    """The hundredths of a coin of ``notional`` USD, rounded down to the instrument's grid (a
    whole coin on a scaled instrument), at least one grid step."""
    whole = PERCENT if mv_scaled(venue, coin) else 1
    return max(whole, math.floor(notional / Fraction(MV_PRICE) * PERCENT) // whole * whole)


def _mv_row_risk(row: MvRow, stale: Collection[VenueId]) -> Fraction:
    """A row's risk at its stop, at least ``N x s`` for a position or working entry of a stale
    venue (the sizing of ``_mv_filler`` only; the property oracle is ``oracle_rows``)."""
    distance = Fraction(row.stop_bp, BASIS_POINTS)
    if row.venue in stale and row.kind is not ExposureKind.RESERVATION:
        distance = max(distance, Fraction(MV_STRESS))
    return row.notional * distance


def _mv_filler(
    venues: Sequence[MvVenue],
    rows: Sequence[MvRow],
    candidate: str,
    request_bp: int,
    slot: tuple[VenueId, ExposureKind, str],
) -> st.SearchStrategy[MvRow]:
    """The bet on ``slot`` that leaves the candidate's tightest AGGREGATE risk cap room for 0 to
    200 % of the risk the candidate is likely to ask (its request, or the 15 % of Binance's E_v
    the position stress cap allows, at its 1 % stop): the open-risk cap on the fresh venues'
    equity, and the cluster cap too when the bet is in the candidate's coin (the registered
    ``risk.limits`` shares). Its stop lies 8 to 20 % away, so neither the stress, the gross, the
    margin nor the underlying cap fills before the risk caps; a book whose rows already fill
    them gets the smallest bet. The AGGREGATE layer then binds near the candidate's size as
    often as not. A reservation here is dispatched: undispatched, it would take the candidate's
    venue fence first (the L0 fence counts the book's undispatched reservations of every
    venue)."""
    venue, kind, coin = slot
    stale = {item.venue for item in venues if not item.fresh}
    fresh = sum((Fraction(item.equity) for item in venues if item.fresh), Fraction(0))
    room = Fraction(_limit_value("max_open_risk_fraction")) * fresh - sum(
        (_mv_row_risk(row, stale) for row in rows), Fraction(0)
    )
    if coin == candidate:
        cluster = Fraction(_limit_value("max_cluster_risk_fraction")) * fresh - sum(
            (_mv_row_risk(row, stale) for row in rows if row.coin == coin), Fraction(0)
        )
        room = min(room, cluster)
    share = min(Fraction(request_bp, BASIS_POINTS), Fraction(15, PERCENT))
    likely = share * Fraction(venues[0].equity) * Fraction(MV_STOP)

    def build(side: PositionDirection, room_pct: int, stop_bp: int, leverage: int) -> MvRow:
        probe = MvRow(venue, kind, coin, side, 1, stop_bp, leverage)
        per_usd = _mv_row_risk(probe, stale) / probe.notional
        target = max(Fraction(0), room - likely * room_pct / PERCENT)
        cents = _mv_cents(venue, coin, target / per_usd)
        sent = kind is ExposureKind.RESERVATION
        return MvRow(venue, kind, coin, side, cents, stop_bp, leverage, sent)

    return st.builds(
        build,
        side=st.sampled_from((PositionDirection.LONG, PositionDirection.SHORT)),
        room_pct=st.integers(min_value=0, max_value=200),
        stop_bp=st.integers(min_value=800, max_value=2000),
        leverage=st.sampled_from(MV_LEVERAGES),
    )


def _limit_value(name: str) -> Decimal:
    value = LIMIT_VALUES[_K + name]
    assert isinstance(value, Decimal)
    return value


def mv_draws(
    *,
    max_rows: int = 3,
    flaws: Sequence[str] = MV_FLAWS,
    coins: Sequence[str] = ("BTC", "PEPE"),
    min_others: int = 0,
) -> st.SearchStrategy[MvDraw]:
    """Any book across venues, built by construction (nothing is filtered): Binance with an E_v
    of 10,000 to 1,000,000 USD; ``min_others`` to two of Bybit and OKX with an E_v of 10 to
    1,000,000 USD, each known as one of ``flaws``; up to ``max_rows`` bets (on Binance up to 10 %
    of its E_v in notional); one time in two a last bet on Bybit or OKX that brings the
    AGGREGATE risk caps near the candidate's size (``_mv_filler``); and a candidate in one of
    ``coins`` asking 1 to 20 % of Binance's E_v."""

    @st.composite
    def build(draw: st.DrawFn) -> MvDraw:
        others = draw(
            st.lists(st.sampled_from(MV_VENUES[1:]), unique=True, min_size=min_others, max_size=2)
        )
        venues = (
            MvVenue(VenueId.BINANCE, draw(mv_equities(4))),
            *(
                MvVenue(venue, draw(mv_equities()), draw(st.sampled_from(tuple(flaws))))
                for venue in MV_VENUES[1:]
                if venue in others
            ),
        )
        coin = draw(st.sampled_from(tuple(coins)))
        request_bp = draw(st.integers(min_value=100, max_value=2000))
        slots = [
            (item.venue, kind, name)
            for item in venues
            for kind in MV_KINDS
            for name in MV_COINS
            if not (item.venue is VenueId.BINANCE and name == coin)
        ]
        chosen = draw(st.lists(st.sampled_from(slots), unique=True, max_size=max_rows))
        rows = [
            draw(
                mv_row_draws(
                    next(item for item in venues if item.venue is venue),
                    kind,
                    name,
                    max_share_bp=1000 if venue is VenueId.BINANCE else 2000,
                )
            )
            for venue, kind, name in chosen
        ]
        free = [slot for slot in slots if slot not in chosen and slot[0] is not VenueId.BINANCE]
        filled = draw(st.booleans())
        if free and filled:
            slot = draw(st.sampled_from(free))
            rows.append(draw(_mv_filler(venues, rows, coin, request_bp, slot)))
        return MvDraw(venues, tuple(rows), coin, request_bp)

    return build()


type MvCase = tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy
]


@dataclass(frozen=True, slots=True)
class MvWorld:
    """A PAPER book across venues with every fact of ``mv_world``: ``states`` holds each venue's
    state slot in ``VenueId`` order, then the AGGREGATE slot. ``policy`` has no candidate yet
    (``entry`` adds the leverage bound of its instrument and its venue's margin terms)."""

    inputs: RiskInputs
    limits: RiskLimitSet
    derived: DerivedInputs
    policy: EvaluationPolicy
    states: tuple[RiskState, ...]

    @property
    def venues(self) -> tuple[VenueId, ...]:
        """The venues with an account, in ``VenueId`` order."""
        return tuple(account.venue_id for account in self.inputs.accounts)

    def state(self, venue: VenueId) -> RiskState:
        """The state slot of ``venue``."""
        return next(item for item in self.states if item.scope == RiskScope.of_venue(venue))

    def entry(
        self,
        venue: VenueId,
        coin: str,
        request_bp: int,
        *,
        side: PositionDirection = PositionDirection.LONG,
        inputs: RiskInputs | None = None,
    ) -> MvCase:
        """A MANUAL LIMIT entry on ``coin``'s instrument of ``venue`` at the coin's price, its stop
        ``MV_STOP`` away, asking ``request_bp`` basis points of E_v in notional, judged on
        ``inputs`` (the world's own without), ``venue``'s slot and the policy with its leverage
        bound (m_eff the flat table's .005, plus the ceiling's closing fee f_v off Binance, as
        the OKX reservation fixture states it) and its venue's margin terms."""
        spec = mv_spec(venue, coin)
        price = mv_price(venue, coin)
        sign = 1 if side is PositionDirection.LONG else -1
        intent = make_intent(
            origin="MANUAL",
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
            venue=spec.venue,
            symbol=spec.symbol,
            reference_symbol=mv_symbol(VenueId.BINANCE, coin),
            action="ENTER_LONG" if sign > 0 else "ENTER_SHORT",
            entry_price=format(price, "f"),
            sizing={
                "basis": "NOTIONAL_FRACTION",
                "value": format(_decimal(Fraction(request_bp, BASIS_POINTS)), "f"),
            },
            protection={
                "stop": {
                    "trigger_price": format(price - sign * price * MV_STOP, "f"),
                    "working_type": "MARK_PRICE",
                },
                "take_profits": [],
                "trailing": None,
            },
            invalidation_price=None,
        )
        ceiling = self.policy.ceiling
        assert ceiling is not None
        m_eff = Decimal(".005")
        if venue is not VenueId.BINANCE:
            m_eff = max(ceiling.m_min, m_eff + ceiling.f_v[venue])
        policy = replace(
            self.policy,
            guard_leverage=GuardLeverageBound(
                symbol=spec.symbol,
                venue=spec.venue,
                m_eff=m_eff,
                max_leverage=50,
                bracket_sha256=canonical_sha256(_mv_table(spec).model_dump()),
                as_of_utc_ns=NOW_UTC_NS,
            ),
            venue_terms=None
            if venue is VenueId.BINANCE
            else VenueMarginTerms(taker_fee_rate=Decimal(0), extra_margin=Decimal(0)),
        )
        held = self.inputs if inputs is None else inputs
        return intent, held, self.limits, self.state(venue), self.derived, policy

    def scope(
        self, policy: AggregatePolicy, *, states: tuple[RiskState, ...] | None = None
    ) -> AggregateContext:
        """The AGGREGATE scope of the book: every venue with an account connected, the world's
        slots (or ``states``) and ``policy``."""
        return AggregateContext(
            policy=policy, venues=self.venues, states=self.states if states is None else states
        )


def _mv_table(spec: InstrumentRiskSpec) -> BracketTable:
    """The flat bracket table of ``spec`` (on OKX in contracts: its QUANTITY basis)."""
    table = flat_table(spec)
    if spec.venue is ContractVenue.OKX_SWAP:
        return table.model_copy(update={"basis": BracketBasis.QUANTITY})
    return table


def _mv_position(index: int, row: MvRow) -> HeldPosition:
    price = mv_price(row.venue, row.coin)
    return make_position(
        symbol=mv_symbol(row.venue, row.coin),
        venue=MV_SEGMENTS[row.venue],
        direction=row.side,
        quantity=mv_quantity(row.venue, row.coin, row.cents),
        entry_price=price,
        stop_price=row.stop,
        isolated_wallet=_decimal(row.notional / row.leverage),
        leverage=row.leverage,
        liquidation_price=Decimal(1) if row.side is PositionDirection.LONG else price * 3,
        margin_type=MarginType.ISOLATED,
        trade_ref=f"trd_01JF{index:022d}",
    )


def _mv_entry(index: int, row: MvRow) -> WorkingEntry:
    return make_working_entry(
        symbol=mv_symbol(row.venue, row.coin),
        venue=MV_SEGMENTS[row.venue],
        direction=row.side,
        quantity=mv_quantity(row.venue, row.coin, row.cents),
        price=mv_price(row.venue, row.coin),
        stop_price=row.stop,
        client_order_id=f"ent-01JG{index:022d}",
        trade_ref=None,
    )


def _mv_reservation(index: int, row: MvRow) -> ReservationView:
    """The book's reservation of an earlier entry of its own on the row's instrument (its own
    intent id, never the candidate's: a reservation under the candidate's id is the candidate's
    own earlier answer)."""
    earlier = make_intent(
        venue=MV_SEGMENTS[row.venue],
        symbol=mv_symbol(row.venue, row.coin),
        reference_symbol=mv_symbol(VenueId.BINANCE, row.coin),
        trigger_ref=f"opp_01JH{index:022d}",
    )
    return make_reservation(
        reservation_id=f"rsv-mv-{index}",
        intent_id=earlier.intent_id,
        symbol=mv_symbol(row.venue, row.coin),
        venue=MV_SEGMENTS[row.venue],
        direction=row.side,
        quantity=mv_quantity(row.venue, row.coin, row.cents),
        entry_price=mv_price(row.venue, row.coin),
        stop_price=row.stop,
        margin=_decimal(row.notional / row.leverage),
        trade_ref=None,
        dispatched=row.dispatched,
    )


def _mv_guard_position(row: MvRow) -> PaperPosition:
    """The paper guard's view of a held position: its close outcome at the stop is the loss of
    its notional over the stop distance (no fee here)."""
    loss = row.notional * row.stop_bp / BASIS_POINTS
    price = mv_price(row.venue, row.coin)
    return PaperPosition(
        symbol=mv_symbol(row.venue, row.coin),
        pool_id=f"{MV_SEGMENTS[row.venue].value}:USDT",
        side=row.side,
        notional_usd=_decimal(row.notional),
        x_pos_usd=-_decimal(loss),
        isolated_margin_usd=_decimal(row.notional / row.leverage),
        s_star=row.stop,
        whole_cover=True,
        leverage=row.leverage,
        predicted_rate=Decimal(0),
        last_rate=Decimal(0),
        liquidation_price=Decimal(1) if row.side is PositionDirection.LONG else price * 3,
    )


def _mv_account(item: MvVenue, rows: Sequence[MvRow]) -> tuple[AccountState, PaperVenueAccount]:
    """The account of ``item`` (stamped and reconciled as its flaw says) and its paper guard."""
    indexed = list(enumerate(rows))
    stamp = NOW_UTC_NS
    if item.flaw == "old":
        stamp -= MV_FLAW_NS
    elif item.flaw == "future":
        stamp += MV_FLAW_NS
    segment = MV_SEGMENTS[item.venue]
    held = [row for row in rows if row.venue is item.venue and row.kind is ExposureKind.POSITION]
    account = make_account(
        venue_id=item.venue,
        as_of_utc_ns=stamp,
        reconciled=item.flaw != "unreconciled",
        pools=(
            make_pool(
                venue=segment,
                wallet_balance=item.equity,
                margin_balance=item.equity,
                available_balance=item.equity,
            ),
        ),
        positions=tuple(
            _mv_position(index, row)
            for index, row in indexed
            if row.venue is item.venue and row.kind is ExposureKind.POSITION
        ),
        working_entries=tuple(
            _mv_entry(index, row)
            for index, row in indexed
            if row.venue is item.venue and row.kind is ExposureKind.WORKING_ENTRY
        ),
    )
    guard = PaperVenueAccount(
        venue=item.venue,
        pools=(
            PaperPool(
                pool_id=f"{segment.value}:USDT",
                wallet_balance=item.equity,
                margin_balance=item.equity,
                usd_price=Decimal(1),
            ),
        ),
        positions=tuple(_mv_guard_position(row) for row in held),
        pending_entries=(),
        day_start_equity_usd=item.equity,
        hwm_nav=Decimal(1),
        nav_units=item.equity,
        reference_capital_usd=item.equity,
        fast_realized_pnl_usd=Decimal(0),
        realized_day_pnl_usd=Decimal(0),
        total_hwm_nav=Decimal(1),
    )
    return account, guard


def _mv_derived(
    specs: Sequence[tuple[str, InstrumentRiskSpec]], names: Sequence[str], method: RiskMethod
) -> DerivedInputs:
    """Two scenario days of -1 % and +1 % on every coin with no correlation, and an OK
    volatility of .5 % and an ATR of a thousandth of the price on every instrument."""
    scenarios = ScenarioSet(
        coins=tuple(names),
        days=(1, 2),
        moves=(
            tuple(Decimal("-.01") for _ in names),
            tuple(Decimal(".01") for _ in names),
        ),
        sigmas=dict.fromkeys(names, Decimal(".005")),
        short_history=(),
    )
    matrix = CorrelationMatrix(
        coins=tuple(names),
        groups=dict.fromkeys(names, "CRYPTO"),
        values={(a, b): Decimal(0) for i, a in enumerate(names) for b in names[i + 1 :]},
    )
    return DerivedInputs(
        instruments=tuple(
            InstrumentDerived(
                key=spec.key,
                volatility=VolEstimate(
                    coin=coin,
                    quality=VolQuality.OK,
                    sigma_now=Decimal(".005"),
                    sigma_ref=Decimal(".005"),
                    sigma_1h=Decimal(".005"),
                    sigma_1d=Decimal(".005"),
                    sigma_floor=Decimal(".005"),
                    floored=False,
                    readings=720,
                ),
                atr=AtrEstimate(
                    quality=VolQuality.OK, atr=mv_price(spec.venue_id, coin) / 1000, bars=20
                ),
            )
            for coin, spec in specs
        ),
        cvar_model=CvarModel(scenarios=scenarios, matrix=matrix, method=method),
        scenario_set_hash=scenarios.scenario_set_hash,
        stress_moves={
            (coin, side): MV_STRESS
            for coin in names
            for side in (PositionDirection.LONG, PositionDirection.SHORT)
        },
    )


def mv_world(
    venues: Sequence[MvVenue],
    rows: Sequence[MvRow] = (),
    *,
    coins: Sequence[str] = MV_COINS,
    listed: Mapping[VenueId, Sequence[str]] | None = None,
) -> MvWorld:
    """The PAPER book of ``venues`` holding ``rows``, with the instrument of every coin of
    ``coins`` on every venue (or of ``listed[venue]`` on each venue, a smaller book of
    instruments), as family_support states one venue's: every coin at ``MV_PRICE``
    (a scaled instrument at its multiple), zero fees and funding, flat brackets, a FRESH market
    with a one-tick spread, the coin map (a scaled instrument at its multiplier, the reference
    symbol Binance's), ``_mv_derived``'s statistics, the stress move ``MV_STRESS``, each venue's
    USDT pool of E_v, a paper guard of every venue at its E_v, and a fresh state slot of each
    venue and of AGGREGATE (its equity the sum). A venue's account is stamped and reconciled as
    its flaw says; every other fact is read now."""
    _, _, limits, _, _, original = entry_case()
    ids = [item.venue for item in venues]
    lists = {venue: tuple(coins if listed is None else listed[venue]) for venue in ids}
    named = tuple((coin, mv_spec(venue, coin)) for venue in ids for coin in lists[venue])
    specs = tuple(spec for _, spec in named)
    names = sorted({coin for coin, _ in named})
    built = [_mv_account(item, rows) for item in venues]
    inputs = make_inputs(
        accounts=tuple(account for account, _ in built),
        instruments=specs,
        markets=tuple(
            make_market(
                spec.symbol,
                spec.venue,
                mark=make_mark(
                    mark_price=mv_price(spec.venue_id, coin),
                    index_price=mv_price(spec.venue_id, coin),
                    funding_rate=Decimal(0),
                    next_funding_ms=NOW_UTC_NS // 1_000_000 + 3_600_000,
                ),
                last_price=mv_price(spec.venue_id, coin),
                liquidity=make_liquidity(
                    spec.symbol,
                    top=make_top(
                        best_bid=mv_price(spec.venue_id, coin),
                        best_ask=mv_price(spec.venue_id, coin) + spec.tick,
                    ),
                ),
            )
            for coin, spec in named
        ),
        fees=tuple(
            make_fees(spec.symbol, spec.venue).model_copy(
                update={"maker_rate": Decimal(0), "taker_rate": Decimal(0)}
            )
            for spec in specs
        ),
        brackets=tuple(_mv_table(spec) for spec in specs),
        venue_operating=tuple(make_venue_operating(venue_id=venue) for venue in ids),
        reservations=tuple(
            _mv_reservation(index, row)
            for index, row in enumerate(rows)
            if row.kind is ExposureKind.RESERVATION
        ),
        coin_mappings=tuple(
            CoinMappingFacts(
                venue=spec.venue,
                symbol=spec.symbol,
                match=CoinMatch.MATCHED,
                coin=coin,
                multiplier=Decimal(MV_SCALE) if mv_scaled(spec.venue_id, coin) else Decimal(1),
                reference_symbol=mv_symbol(VenueId.BINANCE, coin),
                as_of_ms=NOW_UTC_NS // 1_000_000,
            )
            for coin, spec in named
        ),
    ).canonical_snapshot()
    terms = BookTerms(
        max_account_age_ns=MV_ACCOUNT_AGE_NS,
        max_price_age_ns=10 * NS_PER_S,
        stress_moves={
            (coin, side): MV_STRESS
            for coin in names
            for side in (PositionDirection.LONG, PositionDirection.SHORT)
        },
        clusters=tuple((coin,) for coin in names),
    )
    assert original.ceiling is not None
    ceiling = replace(
        original.ceiling,
        allowed_families=limits.allowed_families,
        max_slippage_bps={family: Decimal(20) for family in limits.allowed_families},
    )
    guard, origin = paper_guard_snapshot(
        PaperAccount(
            book=RiskBook.PAPER,
            as_of_ns=NOW_UTC_NS,
            facts_seq=1,
            venues=tuple(guard for _, guard in built),
        ),
        ceiling,
        PaperSteps(
            venues={
                venue: VenueSteps(
                    risk_per_trade=Decimal(".005"),
                    daily_loss=Decimal(".1"),
                    drawdown=Decimal(".15"),
                    last_up_ns=None,
                )
                for venue in ids
            },
            fast=GlobalSteps(fast=Decimal(".02"), last_up_ns=None),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    policy = replace(
        original,
        book_terms=terms,
        ceiling=ceiling,
        guard=guard,
        guard_origin=origin,
        funding=tuple(
            FundingSample(
                symbol=spec.symbol,
                venue=spec.venue,
                predicted_rate=Decimal(0),
                last_rate=Decimal(0),
                as_of_utc_ns=NOW_UTC_NS,
            )
            for spec in specs
        ),
        guard_leverage=None,
    )
    slots = tuple(
        RiskState.start(
            book=RiskBook.PAPER,
            scope=RiskScope.of_venue(item.venue),
            equity=item.equity,
            durable=False,
            now_ns=NOW_UTC_NS,
        )
        for item in venues
    )
    whole = RiskState.start(
        book=RiskBook.PAPER,
        scope=RiskScope.aggregate(),
        equity=sum((item.equity for item in venues), Decimal(0)),
        durable=False,
        now_ns=NOW_UTC_NS,
    )
    derived = _mv_derived(named, names, original.method)
    return MvWorld(inputs, limits, derived, policy, (*slots, whole))


def mv_world_of(draw: MvDraw) -> MvWorld:
    """The world of a drawn book."""
    return mv_world(draw.venues, draw.rows)


def mv_policy(**changes: object) -> AggregatePolicy:
    """The aggregate keys at their REGISTERED defaults (``trader.config.keys``: one bet per coin,
    the coin lock, every switch ON), read by name as the composition root reads them, then
    ``changes`` (field name -> value)."""
    policy = AggregatePolicy.from_values(
        {key.name: key.default.value for key in AGGREGATE_LAYER_KEYS}
    )
    if not changes:
        return policy
    fields: dict[str, Any] = {
        "one_venue_per_underlying": policy.one_venue_per_underlying,
        "lock_scope": policy.lock_scope,
        "trading_enabled": dict(policy.trading_enabled),
        **changes,
    }
    return AggregatePolicy(**fields)


def mv_examples(share: int) -> int:
    """Share routine profile examples, keeping the explicit thorough profile's full count.

    Each multi-venue example judges several decisions, so dev, ci and gate use their configured
    share (at least 20). The AR-P-04 exit profile requires all 10000 examples for each property.
    """
    profile = settings.default
    assert profile is not None
    if settings.get_current_profile_name() == "thorough":
        return int(profile.max_examples)
    return max(20, int(profile.max_examples) // share)


# --- the Fraction oracle of a book across venues (P4 R7 rows; never an engine helper) ---------


@dataclass(frozen=True, slots=True)
class OracleRow:
    """One bet of a book in exact arithmetic (``oracle_rows``): its venue, instrument and coin,
    its notional ``N`` (at least zero) and signed notional, its risk, stress loss and margin."""

    venue: VenueId
    key: InstrumentKey
    coin: str
    notional: Fraction
    delta: Fraction
    risk: Fraction
    stress: Fraction
    margin: Fraction


def _coin_of(inputs: RiskInputs, key: InstrumentKey) -> str:
    """The CoinKey the raw coin-map row of ``key`` names."""
    coin = next(row.coin for row in inputs.coin_mappings if row.key == key)
    assert coin is not None
    return coin


def _oracle_row(  # noqa: PLR0913 - the raw facts of one row
    inputs: RiskInputs,
    key: InstrumentKey,
    *,
    kind: ExposureKind,
    side: PositionDirection,
    quantity: Decimal,
    price: Decimal,
    stop: Decimal | None,
    margin: Fraction | None,
    leverage: int,
    unverified: bool,
) -> OracleRow:
    spec = inputs.instrument(key)
    assert spec is not None
    base = Fraction(quantity) * Fraction(spec.contract_value or 1)
    size = base * Fraction(price)
    sign = 1 if side is PositionDirection.LONG else -1
    move = Fraction(MV_STRESS)
    distance = None if stop is None else sign * (Fraction(price) - Fraction(stop))
    risk = base * distance if distance is not None and distance > 0 else size * move
    if unverified:
        risk = max(risk, size * move)
    stress = min(size * move, size / leverage) if kind is ExposureKind.POSITION else size * move
    return OracleRow(
        venue=spec.venue_id,
        key=key,
        coin=_coin_of(inputs, key),
        notional=size,
        delta=sign * size,
        risk=risk,
        stress=stress,
        margin=size / leverage if margin is None else margin,
    )


def _legacy_working_price(entry: object) -> Decimal:
    """The original oracle reads the original LIMIT-only entry fixture."""
    if not isinstance(entry, WorkingEntry):
        raise TypeError("the original oracle requires a legacy working-entry price")
    return entry.price


def oracle_rows(inputs: RiskInputs, *, stale: Collection[VenueId] = ()) -> tuple[OracleRow, ...]:
    """Every bet of ``inputs`` in exact arithmetic, from the raw facts and the plan's formulas
    alone (P4 R7 with zero fees; rule MV-0): a position at its mark, a working entry at its
    price, a reservation at its entry price; ``N`` = base quantity (contracts x contract value)
    x price; the risk is the base quantity times the distance to a stop on the loss side, else
    ``N x s``, and a position or working entry of a ``stale`` venue risks no less than ``N x s``
    (its stop cannot be verified); the stress is ``min(N s, N / L)`` for an ISOLATED position and
    ``N s`` for an entry or a reservation (their margin type is unknown); the margin is the
    position's isolated wallet, the entry's whole notional and the reservation's own margin. No
    reservation of these books is matched to a working entry (none names a trade)."""
    rows: list[OracleRow] = []
    for account in inputs.accounts:
        unverified = account.venue_id in stale
        for position in account.positions:
            market = inputs.market(position.key)
            assert market is not None
            assert market.mark is not None
            wallet = position.isolated_wallet
            rows.append(
                _oracle_row(
                    inputs,
                    position.key,
                    kind=ExposureKind.POSITION,
                    side=position.direction,
                    quantity=position.quantity,
                    price=market.mark.mark_price,
                    stop=position.stop_price,
                    margin=None if wallet is None else Fraction(wallet),
                    leverage=position.leverage,
                    unverified=unverified,
                )
            )
        rows.extend(
            _oracle_row(
                inputs,
                entry.key,
                kind=ExposureKind.WORKING_ENTRY,
                side=entry.direction,
                quantity=entry.quantity,
                price=_legacy_working_price(entry),
                stop=entry.stop_price,
                margin=None,
                leverage=1,
                unverified=unverified,
            )
            for entry in account.working_entries
        )
    rows.extend(
        _oracle_row(
            inputs,
            item.key,
            kind=ExposureKind.RESERVATION,
            side=item.direction,
            quantity=item.quantity,
            price=item.entry_price,
            stop=item.stop_price,
            margin=Fraction(item.margin),
            leverage=1,
            unverified=False,
        )
        for item in inputs.reservations
    )
    return tuple(rows)


def _legacy_decimal(value: object) -> Decimal:
    """These original fixture/oracle operations accept their original Decimal operands."""
    if not isinstance(value, Decimal):
        raise TypeError("the original fixture requires a legacy Decimal balance")
    return value


def oracle_equity(inputs: RiskInputs, venues: Collection[VenueId]) -> Fraction:
    """The sum over ``venues`` of each USDT pool's ``min(wallet, margin balance)`` (USDT at 1)."""
    return sum(
        (
            min(
                Fraction(_legacy_decimal(pool.wallet_balance)),
                Fraction(_legacy_decimal(pool.margin_balance)),
            )
            for account in inputs.accounts
            if account.venue_id in venues
            for pool in account.pools
        ),
        Fraction(0),
    )


def oracle_fresh(inputs: RiskInputs, max_age_ns: int = MV_ACCOUNT_AGE_NS) -> frozenset[VenueId]:
    """Rule MV-0 on a PAPER book, from the raw account stamps: reconciled and no older than
    ``max_age_ns``, never from the future."""
    return frozenset(
        account.venue_id
        for account in inputs.accounts
        if account.reconciled and 0 <= inputs.now_utc_ns - account.as_of_utc_ns <= max_age_ns
    )


@dataclass(frozen=True, slots=True)
class OracleUnit:
    """A candidate's terms in the caps (P4 R7, zero fees): its notional, signed notional, loss
    at the stop, total stress ``N x min(s, 1)``, own position stress ``N x min(s, 1 / L)`` and
    margin ``N / L`` (``oracle_unit`` gives them for one unit of quantity, ``times`` for more)."""

    key: InstrumentKey
    coin: str
    notional: Fraction
    delta: Fraction
    loss: Fraction
    stress: Fraction
    position_stress: Fraction
    margin: Fraction

    def times(self, quantity: Fraction) -> "OracleUnit":
        """The terms of ``quantity`` units."""
        return OracleUnit(
            self.key,
            self.coin,
            self.notional * quantity,
            self.delta * quantity,
            self.loss * quantity,
            self.stress * quantity,
            self.position_stress * quantity,
            self.margin * quantity,
        )


def oracle_unit(
    inputs: RiskInputs,
    key: InstrumentKey,
    *,
    side: PositionDirection,
    entry: Fraction,
    stop: Fraction,
    leverage: int,
) -> OracleUnit:
    """The terms of ONE unit of the candidate's own quantity on ``key`` at ``leverage``."""
    spec = inputs.instrument(key)
    assert spec is not None
    base = Fraction(spec.contract_value or 1)
    notional = base * entry
    move = Fraction(MV_STRESS)
    sign = 1 if side is PositionDirection.LONG else -1
    return OracleUnit(
        key=key,
        coin=_coin_of(inputs, key),
        notional=notional,
        delta=sign * notional,
        loss=base * abs(entry - stop),
        stress=notional * min(move, Fraction(1)),
        position_stress=notional * min(move, Fraction(1, leverage)),
        margin=notional / leverage,
    )


def _caps(
    rows: Sequence[OracleRow], unit: OracleUnit, limits: RiskLimitSet
) -> tuple[tuple[str, Fraction, Fraction, Fraction], ...]:
    """Each linear portfolio cap of P4 R7 as (name, used, the candidate's use, its share of E):
    the underlying, family risk, gross, open risk, cluster risk, total stress and margin caps
    (every bet here is a CRYPTO_PERPETUAL of a coin without a sector, its cluster its coin)."""
    family = limits.family_limits(ContractFamily.CRYPTO_PERPETUAL).max_risk_fraction
    same = [row for row in rows if row.coin == unit.coin]
    risk = sum((row.risk for row in rows), Fraction(0))
    return (
        (
            "underlying",
            sum((row.notional for row in same), Fraction(0)),
            unit.notional,
            Fraction(limits.max_underlying_notional_fraction),
        ),
        ("family", risk, unit.loss, Fraction(family)),
        (
            "gross",
            sum((row.notional for row in rows), Fraction(0)),
            unit.notional,
            Fraction(limits.max_gross_exposure_fraction),
        ),
        ("open", risk, unit.loss, Fraction(limits.max_open_risk_fraction)),
        (
            "cluster",
            sum((row.risk for row in same), Fraction(0)),
            unit.loss,
            Fraction(limits.max_cluster_risk_fraction),
        ),
        (
            "stress",
            sum((row.stress for row in rows), Fraction(0)),
            unit.stress,
            Fraction(limits.max_stress_loss_fraction),
        ),
        (
            "margin",
            sum((row.margin for row in rows), Fraction(0)),
            unit.margin,
            Fraction(limits.max_margin_fraction),
        ),
    )


def oracle_excess(
    rows: Sequence[OracleRow],
    unit: OracleUnit,
    *,
    equity: Fraction,
    limits: RiskLimitSet,
    venue: bool = False,
) -> tuple[str, ...]:
    """The caps the book ``rows`` with the candidate ``unit`` (its whole quantity) exceeds on
    ``equity``: the linear caps of ``_caps``, the net cap ``|net| <= share x E``, the count of
    instruments, and with ``venue`` the caps of the venue that pays alone (the per-trade risk,
    the position notional and the position stress, the candidate's instrument held nowhere)."""
    found = [
        name for name, used, own, share in _caps(rows, unit, limits) if used + own > share * equity
    ]
    net = sum((row.delta for row in rows), Fraction(0)) + unit.delta
    if abs(net) > Fraction(limits.max_net_exposure_fraction) * equity:
        found.append("net")
    if len({row.key for row in rows} | {unit.key}) > limits.max_open_positions:
        found.append("count")
    if venue:
        for name, own, share in (
            ("per-trade", unit.loss, limits.max_risk_per_trade_fraction),
            ("position", unit.notional, limits.max_position_notional_fraction),
            ("position-stress", unit.position_stress, limits.max_position_stress_fraction),
        ):
            if own > Fraction(share) * equity:
                found.append(name)
    return tuple(found)


def oracle_room(
    rows: Sequence[OracleRow],
    unit: OracleUnit,
    *,
    equity: Fraction,
    limits: RiskLimitSet,
    step: Fraction,
) -> tuple[Fraction, Fraction]:
    """The largest quantity (whole steps) the portfolio caps of ``rows`` on ``equity`` leave a
    candidate of ``unit`` per unit, and the least quantity (whole steps) its net cap needs
    (zero unless the net is already beyond its limit against the candidate's side). A count of
    instruments already full leaves no room (the largest quantity is below zero)."""
    rooms = [
        (share * equity - used) / own
        for _, used, own, share in _caps(rows, unit, limits)
        if own > 0
    ]
    net = sum((row.delta for row in rows), Fraction(0))
    limit = Fraction(limits.max_net_exposure_fraction) * equity
    rooms.append((limit - net) / unit.delta if unit.delta > 0 else (-limit - net) / unit.delta)
    lowest = (-limit - net) / unit.delta if unit.delta > 0 else (limit - net) / unit.delta
    largest = math.floor(min(rooms) / step) * step
    if len({row.key for row in rows} | {unit.key}) > limits.max_open_positions:
        largest = -step
    return largest, max(Fraction(0), math.ceil(lowest / step) * step)
