"""The LONG crp3 channel/margin, V1, raw CLV and channel-exit clauses for its selected version.

P10 PLAN1706/1740-1741 and LR-10/2(a): the close must exceed the prior n-bar high
plus k_f * ATR14. S5's fixed20 plain break is a separate published DATA token.

Engineering alignment: this clause reuses P10's public exact ATRr supplier on the same
candles, timeframe, evaluated opening time and explicit price tick. Its Wilder14 reference
uses up to150 clean bars through t-1; LR-10 does not itself specify that endpoint/window.
The selected n uses its approved discrete choices, without inventing a regular n grid.
The shared numeric bindings cover k_f and the separately requested m_v, clv_min and n_x values.

TRUE from evaluate_closed_bar means the channel clause holds. The volume_predicate method
binds m_v to the existing V1 evaluator. evaluate_clv reads the public raw CLV without
substituting gap-adjusted close_location. evaluate_channel_exit judges the closed-bar n_x
comparison only. Regime, tier eligibility, authority, admission, RuleBook/catalogue composition
and dispatch remain separate obligations.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import ParamSpec, RuleVersion
from trader_domain.learn_vocab import Direction
from trader_domain.plan_eval import Tri
from trader_domain.plan_vocab import (
    BarFrame,
    PlanSpec,
    Predicate,
    PredicateKind,
    PredicateOp,
    PredicateUnit,
    PriceSource,
)
from trader_domain.scan_features import bar_primitives
from trader_domain.scan_vocab import BarState

CRP3_LINEAGE: Final = "crp3_breakout_volume"
CRP3_LOOKBACKS: Final = (10, 20, 30, 55)
CRP3_TIMEFRAMES: Final = (Timeframe.M15, Timeframe.H1, Timeframe.H4)
K_F: Final = "k_f"
M_V: Final = "m_v"
CLV_MIN: Final = "clv_min"
EXIT_LOOKBACK: Final = "n_x"
LOOKBACK: Final = "n"
ARM_BARS: Final = "arm_bars"
STOP_ATR: Final = "s_atr"
HOLD_MAX_BARS: Final = "hold_max_bars"


def crp3_k_f_spec(*, frequency_proxy: bool) -> ParamSpec:
    """The approved k_f registration, with its frequency flag explicitly supplied."""
    return ParamSpec(
        name=K_F,
        lo=Decimal(0),
        hi=Decimal("0.5"),
        grid_step=Decimal("0.05"),
        default=Decimal("0.25"),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=frequency_proxy,
    )


def crp3_m_v_spec(*, frequency_proxy: bool) -> ParamSpec:
    """The approved m_v registration, with its frequency flag explicitly supplied."""
    return ParamSpec(
        name=M_V,
        lo=Decimal(1),
        hi=Decimal(3),
        grid_step=Decimal("0.25"),
        default=Decimal("1.5"),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=frequency_proxy,
    )


def crp3_clv_min_spec(*, frequency_proxy: bool) -> ParamSpec:
    """PLAN1743's raw CLV threshold, with its frequency flag explicitly supplied."""
    return ParamSpec(
        name=CLV_MIN,
        lo=Decimal("0.4"),
        hi=Decimal("0.8"),
        grid_step=Decimal("0.1"),
        default=Decimal("0.6"),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=frequency_proxy,
    )


def crp3_n_x_spec(*, frequency_proxy: bool) -> ParamSpec:
    """PLAN1746's exit lookback; PLAN1738 classifies its MIXED direction as LOOSEN."""
    return ParamSpec(
        name=EXIT_LOOKBACK,
        lo=Decimal(5),
        hi=Decimal(20),
        grid_step=Decimal(5),
        default=Decimal(10),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=frequency_proxy,
    )


def crp3_arm_bars_spec(*, frequency_proxy: bool) -> ParamSpec:
    """PLAN1744's setup-to-cross window in bars of the actual setup timeframe."""
    return ParamSpec(
        name=ARM_BARS,
        lo=Decimal(1),
        hi=Decimal(3),
        grid_step=Decimal(1),
        default=Decimal(2),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=frequency_proxy,
    )


def crp3_s_atr_spec(*, frequency_proxy: bool) -> ParamSpec:
    """PLAN1745's initial protective-stop ATR multiplier."""
    return ParamSpec(
        name=STOP_ATR,
        lo=Decimal("1.5"),
        hi=Decimal(3),
        grid_step=Decimal("0.5"),
        default=Decimal(2),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=frequency_proxy,
    )


def crp3_hold_max_bars_spec(*, frequency_proxy: bool) -> ParamSpec:
    """PLAN1747's maximum position lifetime in setup-timeframe bars."""
    return ParamSpec(
        name=HOLD_MAX_BARS,
        lo=Decimal(20),
        hi=Decimal(120),
        grid_step=Decimal(20),
        default=Decimal(60),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=frequency_proxy,
    )


def _crp3_exit_window(
    bars: Sequence[Candle],
    timeframe: Timeframe,
    evaluated_open_ms: int,
    *,
    lookback: int,
    symbol: str,
) -> list[Candle] | None:
    """The required closed TRADE window only; ordering follows the public scan contract.

    Candle construction already checked OHLC. This local window needs no ATR supplier or
    its warm-up: validate all input types/order, then require only lookback predecessors
    and the evaluated bar at their exact coordinates. Older history and future prices are
    outside this clause's availability and comparison.
    """
    if not isinstance(timeframe, Timeframe):
        raise TypeError("timeframe must be a Timeframe")
    if type(evaluated_open_ms) is not int:
        raise ValueError("evaluated_open_ms must be an int")
    rows: Sequence[object] = bars
    head: list[Candle] = []
    previous: int | None = None
    for row in rows:
        if not isinstance(row, Candle):
            raise TypeError("bars must hold Candle values only")
        if previous is not None and row.open_time_ms <= previous:
            raise ValueError("bars must be in strictly ascending open time")
        previous = row.open_time_ms
        if row.open_time_ms <= evaluated_open_ms:
            head.append(row)
    if len(head) < lookback + 1:
        return None
    window = head[-(lookback + 1) :]
    for offset, bar in enumerate(reversed(window)):
        if (
            bar.open_time_ms != evaluated_open_ms - offset * timeframe.milliseconds
            or bar.symbol != symbol
            or bar.timeframe is not timeframe
            or bar.kind is not CandleKind.TRADE
            or not bar.closed
        ):
            return None
    return window


@dataclass(frozen=True, slots=True, kw_only=True)
class Crp3RuleSpec:
    """The declared timeframe's LONG channel clause for one exact selected version.

    The separate short mirror has no name or implementation in this class. PlanSpec has
    no overall timeframe field: ``timeframe`` declares this clause's own coordinate;
    predicates elsewhere in the same plan may legitimately use other timeframes.
    """

    plan: PlanSpec
    version: RuleVersion
    registration: ParamSpec
    timeframe: Timeframe
    tick: Decimal
    lookback: int = field(init=False)
    k_f: Fraction = field(init=False)

    def __post_init__(self) -> None:
        if (
            self.plan.rv != self.version.rule_version_id
            or self.plan.lineage_id != self.version.lineage_id
        ):
            raise ValueError("plan must name the supplied rule version and lineage")
        if self.plan.lineage_id != CRP3_LINEAGE or self.plan.side is not PositionDirection.LONG:
            raise ValueError("crp3_breakout_volume is the LONG rule; its short mirror is separate")
        if self.timeframe not in CRP3_TIMEFRAMES:
            raise ValueError("crp3 names only 15m, 1h and 4h setup timeframes")
        if self.registration != crp3_k_f_spec(frequency_proxy=self.registration.frequency_proxy):
            raise ValueError("k_f uses the approved bounds, grid, default and direction")
        values = {item.name: item.value for item in self.version.params}
        if LOOKBACK not in values or K_F not in values:
            raise ValueError("crp3 needs explicit n and k_f values")
        if values[LOOKBACK] not in CRP3_LOOKBACKS:
            raise ValueError("n must be one of 10, 20, 30 or 55; no regular grid is implied")
        if not self.registration.contains(values[K_F]):
            raise ValueError("k_f is outside its registered bounds or grid")
        object.__setattr__(self, "lookback", int(values[LOOKBACK]))
        object.__setattr__(self, "k_f", Fraction(values[K_F]))

    def evaluate_closed_bar(self, bars: Sequence[Candle], evaluated_open_ms: int) -> Tri:
        """Judge only the selected symbol's closed setup bar at this explicit coordinate.

        The existing supplier owns input ordering, clean-prefix availability and its ATR
        window. Future prices do not enter either the channel or ATR. Insufficient/missing,
        forming, mixed or gapped required data is UNKNOWN, never a guessed reference.
        """
        primitives = bar_primitives(bars, self.timeframe, evaluated_open_ms, tick=self.tick)
        if (
            primitives.state is not BarState.OK
            or primitives.classes is None
            or primitives.clean_bars < self.lookback + 1
        ):
            return Tri.UNKNOWN
        head = [bar for bar in bars if bar.open_time_ms <= evaluated_open_ms]
        evaluated = head[-1]
        if evaluated.symbol != self.plan.symbol:
            return Tri.UNKNOWN
        channel = head[-(self.lookback + 1) : -1]
        prior_high = max(Fraction(bar.high) for bar in channel)
        threshold = prior_high + self.k_f * primitives.classes.atr_ref
        return Tri.TRUE if Fraction(evaluated.close) > threshold else Tri.FALSE

    def volume_predicate(self, registration: ParamSpec) -> Predicate:
        """Bind selected m_v to V1's one-bar ratio against its prior 60-bar median.

        Channel-only callers need no m_v value. Building this separate condition requires
        its approved registration and the selected version's explicit, on-grid value.
        """
        if registration != crp3_m_v_spec(frequency_proxy=registration.frequency_proxy):
            raise ValueError("m_v uses the approved bounds, grid, default and direction")
        values = {item.name: item.value for item in self.version.params}
        if M_V not in values:
            raise ValueError("the volume condition needs an explicit m_v value")
        if not registration.contains(values[M_V]):
            raise ValueError("m_v is outside its registered bounds or grid")
        return Predicate(
            kind=PredicateKind.VOLUME_RATIO,
            symbol=self.plan.symbol,
            source=PriceSource.NONE,
            tf=BarFrame(self.timeframe.value),
            window_s=self.timeframe.milliseconds // 1000,
            op=PredicateOp.GE,
            value=values[M_V],
            unit=PredicateUnit.RATIO,
            ref="NONE",
        )

    def evaluate_clv(
        self,
        bars: Sequence[Candle],
        evaluated_open_ms: int,
        *,
        registration: ParamSpec,
    ) -> Tri:
        """Judge PLAN1706's raw CLV >= selected clv_min on the closed setup bar.

        This separate DATA clause requires an explicit selected threshold only when
        requested. The public supplier owns availability and zero-range semantics;
        close_location/CLV_TR never substitutes for its raw clv. A TRUE result grants
        neither entry hygiene nor authority and adds no 50-bar admission condition.
        """
        if registration != crp3_clv_min_spec(frequency_proxy=registration.frequency_proxy):
            raise ValueError("clv_min uses the approved bounds, grid, default and direction")
        values = {item.name: item.value for item in self.version.params}
        if CLV_MIN not in values:
            raise ValueError("the CLV condition needs an explicit clv_min value")
        if not registration.contains(values[CLV_MIN]):
            raise ValueError("clv_min is outside its registered bounds or grid")
        primitives = bar_primitives(bars, self.timeframe, evaluated_open_ms, tick=self.tick)
        if (
            primitives.state is not BarState.OK
            or primitives.ranges is None
            or primitives.ranges.clv is None
        ):
            return Tri.UNKNOWN
        head = [bar for bar in bars if bar.open_time_ms <= evaluated_open_ms]
        if head[-1].symbol != self.plan.symbol:
            return Tri.UNKNOWN
        return Tri.TRUE if primitives.ranges.clv >= Fraction(values[CLV_MIN]) else Tri.FALSE

    def evaluate_channel_exit(
        self,
        bars: Sequence[Candle],
        evaluated_open_ms: int,
        *,
        registration: ParamSpec,
    ) -> Tri:
        """Judge PLAN1706's LONG close strictly below the prior selected n_x lows.

        The separate clause needs an explicit approved n_x only when requested. Candle
        construction owns OHLC validity. Like the public scan input contract, all elements
        must be Candles in strictly ascending unique opening order, and the coordinate a
        plain int. Future price values are excluded. Only the selected n_x predecessors
        plus the evaluated bar must be contiguous, closed TRADE bars of this plan's symbol
        and timeframe: absent or unusable required data is UNKNOWN, older history is not
        a gate. This comparison needs no ATR, fixed20 supplier, tick rounding or entry
        warm-up. Decimal ordering is exact; TRUE is DATA, never a dispatched close.
        """
        if registration != crp3_n_x_spec(frequency_proxy=registration.frequency_proxy):
            raise ValueError("n_x uses the approved bounds, grid, default and direction")
        values = {item.name: item.value for item in self.version.params}
        if EXIT_LOOKBACK not in values:
            raise ValueError("the channel exit needs an explicit n_x value")
        if not registration.contains(values[EXIT_LOOKBACK]):
            raise ValueError("n_x is outside its registered bounds or grid")
        window = _crp3_exit_window(
            bars,
            self.timeframe,
            evaluated_open_ms,
            lookback=int(values[EXIT_LOOKBACK]),
            symbol=self.plan.symbol,
        )
        if window is None:
            return Tri.UNKNOWN
        return Tri.TRUE if window[-1].close < min(bar.low for bar in window[:-1]) else Tri.FALSE
