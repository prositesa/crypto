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
figures a live safe box publishes (``LiveGuardDraw``) and the virtual account that PaperGuardFacts
are computed from (``PaperGuardDraw``) the same way: exact decimals on chosen grids, every value in
its legal range by construction, and pure functions that install them on a fixture record.
"""

from dataclasses import dataclass, replace
from decimal import Context, Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from hypothesis import strategies as st

from tests.unit.risk.support import LIMIT_VALUES
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import (
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    MarginMode,
    VenueSteps,
)
from trader_domain.risk_ceilings import (
    FenceLeg,
    PaperAccount,
    PaperPendingEntry,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
)
from trader_domain.risk_inputs import CanaryOtherVenues
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST, RiskBook
from trader_domain.risk_limits import (
    LIMIT_FAMILIES,
    LimitSetStatus,
    RiskLimitSet,
    family_key,
)
from trader_domain.venues import VenueId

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
