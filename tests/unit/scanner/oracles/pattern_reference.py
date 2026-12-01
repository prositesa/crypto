"""Independent exact reference for the non-Lab B8-R05 pattern context.

No product imports. Inputs are plain bars and confirmed pivots. Every window is rebuilt from
the supplied prefix; the volume trend is a direct least-squares numerator and the three
volume means are computed independently. Results are DATA, never a direction or sizing grant.

Pinned readings shared with the approved r5d contract: yearly thirds include their lower
edge; volume thirds split at n//3 and 2*n//3 with U taking precedence; the pattern-volume
span ends at its last pivot, whereas breakout volume is compared with thirty prior bars.
An opposing HIGH above an up breakout, or LOW below a down breakout, is a future obstacle.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

DAY_MS: Final = 86_400_000


@dataclass(frozen=True)
class RefBar:
    """One numeric bar, independent of Candle and the production leaf."""

    symbol: str
    timeframe_ms: int
    open_ms: int
    closed: bool
    kind: str
    high: Fraction
    low: Fraction
    close: Fraction
    volume: Fraction
    taker: Fraction


@dataclass(frozen=True)
class RefPivot:
    """A previously confirmed extreme as plain data."""

    kind: str
    price: Fraction
    open_ms: int
    confirm_ms: int


def _clean(rows: Sequence[RefBar], symbol: str, frame_ms: int) -> bool:
    return all(
        row.symbol == symbol
        and row.timeframe_ms == frame_ms
        and row.kind == "TRADE"
        and row.closed
        and row.low > 0
        for row in rows
    ) and all(
        rows[index].open_ms - rows[index - 1].open_ms == frame_ms for index in range(1, len(rows))
    )


def _daily(
    rows: Sequence[RefBar], symbol: str, bo_day: int, count: int
) -> tuple[list[RefBar], bool]:
    before = [row for row in rows if row.open_ms + DAY_MS <= bo_day][-count:]
    good = _clean(before, symbol, DAY_MS) and (not before or before[-1].open_ms == bo_day - DAY_MS)
    return before, good


def _mean(rows: Sequence[RefBar]) -> Fraction:
    return sum((row.volume for row in rows), Fraction()) / len(rows)


def _volume_shape(rows: Sequence[RefBar]) -> str | None:
    if len(rows) < 3:
        return None
    first_cut = len(rows) // 3
    second_cut = 2 * len(rows) // 3
    left = _mean(rows[:first_cut])
    middle = _mean(rows[first_cut:second_cut])
    right = _mean(rows[second_cut:])
    factor = Fraction(11, 10)
    if left >= factor * middle and right >= factor * middle:
        return "U"
    if middle >= factor * max(left, right):
        return "DOME"
    return "NEITHER"


def _volume_trend(rows: Sequence[RefBar]) -> int | None:
    n = len(rows)
    if n < 2:
        return None
    sum_x = sum(range(n))
    sum_y = sum((row.volume for row in rows), Fraction())
    sum_xy = sum((index * row.volume for index, row in enumerate(rows)), Fraction())
    numerator = n * sum_xy - sum_x * sum_y
    return (numerator > 0) - (numerator < 0)


def _extremes(
    prefix: Sequence[RefBar], pivots: Sequence[RefPivot], frame_ms: int, bo_ms: int, symbol: str
) -> tuple[tuple[int, Fraction | None], ...] | None:
    readings: list[tuple[int, Fraction | None]] = []
    for pivot in pivots:
        first = pivot.open_ms - 2 * frame_ms
        last = pivot.open_ms + 2 * frame_ms
        window = [row for row in prefix if first <= row.open_ms <= last]
        if last > bo_ms:
            readings.append((pivot.open_ms, None))
        elif not _clean(window, symbol, frame_ms) or len(window) > 5:
            return None
        elif len(window) < 5:
            readings.append((pivot.open_ms, None))
        else:
            readings.append((pivot.open_ms, _mean(window)))
    return tuple(readings)


def _year_position(rows: Sequence[RefBar], close: Fraction) -> tuple[Fraction | None, str]:
    if len(rows) < 365:
        return None, "SHORT_HISTORY"
    lo = min(row.low for row in rows)
    hi = max(row.high for row in rows)
    if hi <= lo:
        return None, "UNKNOWN"
    position = (close - lo) / (hi - lo)
    if position >= Fraction(2, 3):
        return position, "HIGH"
    return position, "MIDDLE" if position >= Fraction(1, 3) else "LOW"


def _proxy(rows: Sequence[RefBar], side: str) -> tuple[str, bool | None]:
    if len(rows) < 200:
        return "INSUFFICIENT", None
    average = sum((row.close for row in rows), Fraction()) / 200
    proxy = "BULL" if rows[-1].close > average else "BEAR"
    return proxy, (side == "BOTTOM" and proxy == "BULL") or (side == "TOP" and proxy == "BEAR")


def _near_opposing(
    pivots: Sequence[RefPivot], side: str, bo_ms: int, frame_ms: int, close: Fraction, atr: Fraction
) -> tuple[Fraction | None, Fraction | None, bool | None]:
    obstacles = [
        pivot
        for pivot in pivots
        if bo_ms - 365 * frame_ms <= pivot.open_ms <= bo_ms
        and pivot.confirm_ms <= bo_ms
        and (
            (side == "BOTTOM" and pivot.kind == "HIGH" and pivot.price > close)
            or (side == "TOP" and pivot.kind == "LOW" and pivot.price < close)
        )
    ]
    if not obstacles:
        return None, None, None
    distance = min(abs(pivot.price - close) for pivot in obstacles)
    percent = 100 * distance / close
    multiples = distance / atr
    return percent, multiples, percent < 5 or multiples < 2


def reference_context(  # noqa: PLR0913 - mirrors the explicitly supplied independent inputs
    bars: Sequence[RefBar],
    *,
    start_ms: int,
    breakout_ms: int,
    frame_ms: int,
    symbol: str,
    side: str,
    breakout_level: Fraction,
    atr: Fraction,
    pivots: Sequence[RefPivot],
    daily: Sequence[RefBar] = (),
    btc: Sequence[RefBar] = (),
    opposing: Sequence[RefPivot] = (),
    apex_ms: int | None = None,
) -> dict[str, object]:
    """B8-R05 at one breakout, rebuilding reference windows from its closed prefix.

    Missing finite-history windows have None/SHORT_HISTORY/INSUFFICIENT fields. A dirty
    relevant window makes the entire reading UNKNOWN. Future bars and unconfirmed opposing
    pivots are ignored before inspecting their content.
    """
    if apex_ms is not None and apex_ms <= start_ms:
        raise ValueError("apex_ms must follow the pattern start")
    if not pivots or atr <= 0 or breakout_level <= 0 or frame_ms <= 0:
        raise ValueError("a context needs pivots, a positive ATR, level and timeframe")
    if side not in {"TOP", "BOTTOM"}:
        raise ValueError("side must be TOP or BOTTOM")
    prefix = [row for row in bars if row.open_ms <= breakout_ms]
    lower = min(start_ms - 2 * frame_ms, breakout_ms - 30 * frame_ms)
    relevant = [row for row in prefix if row.open_ms >= lower]
    if (
        not relevant
        or relevant[0].open_ms > start_ms
        or relevant[-1].open_ms != breakout_ms
        or not _clean(relevant, symbol, frame_ms)
    ):
        return {"state": "UNKNOWN"}
    bo = relevant[-1]
    if bo.close <= 0:
        return {"state": "UNKNOWN"}
    bo_day = breakout_ms // DAY_MS * DAY_MS
    year_rows, year_clean = _daily(daily, symbol, bo_day, 365)
    btc_rows, btc_clean = _daily(btc, "BTCUSDT", bo_day, 200)
    if not year_clean or not btc_clean:
        return {"state": "UNKNOWN"}
    extremes = _extremes(prefix, pivots, frame_ms, breakout_ms, symbol)
    if extremes is None:
        return {"state": "UNKNOWN"}

    end_ms = pivots[-1].open_ms
    pattern_rows = [row for row in relevant if start_ms <= row.open_ms <= end_ms]
    volume_trend = _volume_trend(pattern_rows)
    volume_shape = _volume_shape(pattern_rows)
    before_bo = [row for row in relevant if row.open_ms < breakout_ms][-30:]
    heavy = bo.volume > _mean(before_bo) if len(before_bo) == 30 else None
    year_pos, year_band = _year_position(year_rows, bo.close)
    proxy, with_trend = _proxy(btc_rows, side)
    near_pct, near_atr, near = _near_opposing(opposing, side, breakout_ms, frame_ms, bo.close, atr)

    height = max(pivot.price for pivot in pivots) - min(pivot.price for pivot in pivots)
    taker_share = bo.taker / bo.volume if bo.volume > 0 and bo.taker <= bo.volume else None
    apex_fraction = (
        None if apex_ms is None else Fraction(breakout_ms - start_ms, apex_ms - start_ms)
    )
    return {
        "state": "OK",
        "year_pos": year_pos,
        "year_band": year_band,
        "height_pct": 100 * height / breakout_level,
        "height_atr": height / atr,
        "width_bars": (pivots[-1].open_ms - pivots[0].open_ms) // frame_ms,
        "volume_trend": volume_trend,
        "volume_shape": volume_shape,
        "breakout_heavy": heavy,
        "extreme_volume": extremes,
        "taker_share": taker_share,
        "proxy": proxy,
        "with_trend": with_trend,
        "near_pct": near_pct,
        "near_atr": near_atr,
        "near": near,
        "apex_fraction": apex_fraction,
    }
