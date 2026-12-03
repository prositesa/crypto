"""Builders shared by the target, scoring, weight and calibration tests (brain plan task B3).

Not a test module. Every value is SYNTHETIC and typed in here: 1m and 1h last-price candles at
fixed exchange times, forecast observations, and brain skills. Tests change one thing at a time.
"""

from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Final

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_scoring import (
    Probs,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    SkillEstimate,
    SkillPrior,
)
from trader_domain.brain_targets import HOUR_MS, MINUTE_MS, LabelStatus
from trader_domain.brain_weights import BrainSkill
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe

T0: Final = 1_792_000_800_000
"""A fixed hour boundary in exchange milliseconds (2026-10-14 00:00 UTC is not needed)."""
UP: Final = OutcomeClass.UP
FLAT: Final = OutcomeClass.FLAT
DOWN: Final = OutcomeClass.DOWN
THIRD: Final = (Fraction(1, 3), Fraction(1, 3), Fraction(1, 3))


def candle(
    open_ms: int,
    prices: tuple[str, str, str, str] | tuple[Decimal, Decimal, Decimal, Decimal],
    *,
    timeframe: Timeframe = Timeframe.M1,
    closed: bool = True,
    kind: CandleKind = CandleKind.TRADE,
) -> Candle:
    """A last-price candle with ``(open, high, low, close)``."""
    open_, high, low, close = (Decimal(value) for value in prices)
    return Candle(
        symbol="BTCUSDT",
        timeframe=timeframe,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + timeframe.milliseconds - 1,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=Decimal(1),
        quote_volume=Decimal(0),
        trades=1,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
        closed=closed,
    )


def flat_minute(open_ms: int, price: str | Decimal = "100") -> Candle:
    """A 1m bar that opens, closes and stays at ``price``."""
    value = Decimal(price)
    return candle(open_ms, (value, value, value, value))


def minutes(start_ms: int, rows: Sequence[tuple[str, str, str, str]]) -> list[Candle]:
    """Consecutive 1m bars from ``start_ms`` with ``(open, high, low, close)`` each."""
    return [candle(start_ms + index * MINUTE_MS, row) for index, row in enumerate(rows)]


def stepped_minutes(start_ms: int, count: int) -> list[Candle]:
    """``count`` 1m bars whose open is ``100 + i`` and close ``100 + i + 0.5`` (bar i)."""
    bars: list[Candle] = []
    for index in range(count):
        open_ = Decimal(100 + index)
        close = open_ + Decimal("0.5")
        bars.append(candle(start_ms + index * MINUTE_MS, (open_, close, open_, close)))
    return bars


def hours(closes: Sequence[Decimal], *, end_ms: int) -> list[Candle]:
    """1h bars whose closes are ``closes``; the last one closes at ``end_ms`` (an hour boundary).

    Each bar opens at the previous close (the first at its own close) and its high and low are
    its open and close.
    """
    start = end_ms - len(closes) * HOUR_MS
    bars: list[Candle] = []
    previous = closes[0]
    for index, close in enumerate(closes):
        open_ = previous
        bars.append(
            candle(
                start + index * HOUR_MS,
                (open_, max(open_, close), min(open_, close), close),
                timeframe=Timeframe.H1,
            )
        )
        previous = close
    return bars


def alternating_closes(count: int) -> list[Decimal]:
    """100, 101, 100, 101, ...: every return is +-ln(1.01)."""
    return [Decimal(100 if index % 2 == 0 else 101) for index in range(count)]


def cell(
    provider: ProviderId = ProviderId.CLAUDE_CLI,
    *,
    model_id: str = "model-a",
    cli_major: int = 2,
    role: Role = Role.FORECASTER,
    horizon_s: int = 3_600,
) -> ScoreCell:
    return ScoreCell(
        provider=provider, model_id=model_id, cli_major=cli_major, role=role, horizon_s=horizon_s
    )


def observation(
    cycle_ms: int,
    outcome: OutcomeClass | None,
    probs: Probs | None = THIRD,
    *,
    symbol: str = "BTCUSDT",
    kind: ScoreKind = ScoreKind.FORECAST,
    label: LabelStatus = LabelStatus.RESOLVED,
    resolved_ms: int | None = None,
) -> ScoredForecast:
    """A row of one cell with climatology 1/3 each (``dataclasses.replace`` for another);
    resolved one hour after its cycle unless told otherwise."""
    return ScoredForecast(
        cycle_ms=cycle_ms,
        symbol=symbol,
        kind=kind,
        label=label,
        resolved_ms=cycle_ms + HOUR_MS if resolved_ms is None else resolved_ms,
        probs=probs if kind is ScoreKind.FORECAST else None,
        clim=THIRD,
        outcome=outcome if label is LabelStatus.RESOLVED else None,
    )


def estimate(mean: str, sd: str, n_eff: str, *, n: int | None = None) -> SkillEstimate:
    """A skill estimate as ``brain_scoring`` would give it (bounds computed here)."""
    mean_d, sd_d, n_eff_d = Decimal(mean), Decimal(sd), Decimal(n_eff)
    count = n if n is not None else int(n_eff_d)
    if n_eff_d == 0:
        return SkillEstimate(
            mean=mean_d, sd=sd_d, n=count, n_eff=n_eff_d, se=None, lcb90=None, ucb90=None
        )
    se = (sd_d / n_eff_d.sqrt()).quantize(Decimal("1E-9"))
    return SkillEstimate(
        mean=mean_d,
        sd=sd_d,
        n=count,
        n_eff=n_eff_d,
        se=se,
        lcb90=mean_d - Decimal("1.2816") * se,
        ucb90=mean_d + Decimal("1.2816") * se,
    )


def brain(
    provider: ProviderId,
    mean: str,
    n_eff: str,
    *,
    sd: str = "0.1",
    recent_mean: str | None = None,
    prior: SkillPrior | None = None,
    horizon_s: int = 3_600,
) -> BrainSkill:
    """A pool member whose all-time and recent estimates agree unless ``recent_mean`` is given."""
    return BrainSkill(
        cell=cell(provider, horizon_s=horizon_s),
        all_time=estimate(mean, sd, n_eff),
        recent=estimate(recent_mean if recent_mean is not None else mean, sd, n_eff),
        prior=prior,
    )
