"""Fraction reference for the causal swing pivots and the B4-R05 trend state (plan law L10).

Independent of ``trader_domain.swing_pivots``: the bars are split into runs first; Wilder's ATR is
recomputed per run with each documented Decimal step restated over ``Fraction`` (rounded half-even
to 50 significant digits per step, the reading kept to 34); every zigzag extreme is found again at
each bar by a look-back loop over the bars after the last turn; the fractal test reads the 2N
neighbours directly; the trend state is recomputed at each bar from the pivots published so far.
Nothing here imports product code.

The rules restated (BATCH-4 B4-R01 and B4-R05, BATCH-7 WYK-F01, and the readings the product
module pins):
  * a run: closed bars of one series key, each opening one bar length after the one before; a
    forming bar ends a run and belongs to none; any other closed bar starts a new run;
  * ATR of a run at index t: TR(0) = H - L; TR(t) = max(H - L, |H - C(t-1)|, |L - C(t-1)|);
    ATR(13) = the mean of TR(0..13); ATR(t) = (ATR(t-1) x 13 + TR(t)) / 14; none before 13;
  * zigzag k: at each bar t with an ATR above zero and reach = k x ATR(t), while no leg is open,
    the candidates are the earliest highest high and the earliest lowest low of the bars 0..t; a
    HIGH candidate at j < t passes when H(j) - L(t) >= reach (C(t) with the close), a LOW one when
    H(t) - L(j) >= reach (C(t)); the earlier passing candidate opens (HIGH on one bar); then, with
    the leg after the last turn at index a, the extreme is the earliest highest high (or lowest low)
    of a+1..t and passes as above when it is before t; each pass is a pivot at t and turns the leg;
  * fractal N: index i is a HIGH when H(i) > the N highs before it and H(i) >= the N after it, a
    LOW mirrored, confirmed at i + N when the ATR there is above zero; HIGH before LOW;
  * publication: a pivot on index 0 of its run is never published; the prominence is |price - the
    last published opposite pivot of the run| / ATR at confirmation, rounded half-even to 1E-9,
    None without one;
  * the trend at a bar: the last two published highs and lows of its run confirmed at or before
    it, tol = the ATR of the last of them / 4: UP, DOWN, RANGE (inclusive), MIXED, else UNKNOWN.

The WYK-F01 per-swing measures (BATCH-7 WYK-F01 "Per confirmed swing i", "Uptrend measures",
"Strength score", "SOT", "Trend label"), restated per run over the published zigzag pivots with
its own bookkeeping (``reference_measures``): each new pivot after the run's first ends one swing
from the pivot before it. The swing is read in a frame where it rises: prices are multiplied by +1
when it ends at a HIGH and by -1 when it ends at a LOW (the card's mirror). In that frame the
pivots of the end's type are the impulse highs and the others the lows; then
  * L = the end - the origin (the last frame low); D = the end - the previous frame high;
    G = the origin - the frame low before it; the depths complete so far are, for each earlier
    frame high, that high - the pivot right after it; the record's pull-back is the latest one;
  * Len = |end price - origin price| / the ATR published with the origin; Dur = the bars between
    their two pivot bars; Spd = Len / Dur; Len and Spd are kept rounded half-even to 1E-9;
  * S compares with the readings kept for the previous swing of the same end type: +1, -1 or 0 for
    L, D and Spd (greater is +1) and for the latest two complete depths (a smaller latest depth is
    +1); None unless that swing, both thrusts and two complete depths exist;
  * SOT: the thrusts kept for the swings of the same end type: D < the last < the one before it,
    None without those two;
  * the trend label: the last two published HIGH prices and LOW prices of the run so far (real
    prices, no frame): UP when both rose, DOWN when both fell, else SIDEWAYS; None with fewer.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from tests.unit.scanner.oracles.scan_reference import RefBar

ATR_BARS: Final = 14
ATR_DIGITS: Final = 50
RESULT_DIGITS: Final = 34
PROMINENCE_SCALE: Final = 10**9
TOL_SHARE: Final = Fraction(1, 4)
TEN: Final = Fraction(10)
HIGH: Final = "HIGH"
LOW: Final = "LOW"

Turn = tuple[str, int, int]
"""(type, pivot index, confirm index) inside one run."""


@dataclass(frozen=True)
class RefPivot:
    """One published pivot, as the reference states it."""

    kind: str
    price: Fraction
    pivot_open_ms: int
    confirm_open_ms: int
    atr: Fraction
    prominence: Fraction | None
    run_open_ms: int


def round_digits(value: Fraction, digits: int) -> Fraction:
    """``value`` rounded half-even to ``digits`` significant digits."""
    if value == 0:
        return value
    magnitude = abs(value)
    exponent = 0
    while TEN**exponent > magnitude:
        exponent -= 1
    while TEN ** (exponent + 1) <= magnitude:
        exponent += 1
    unit = TEN ** (exponent - digits + 1)
    rounded = round(magnitude / unit) * unit
    return rounded if value > 0 else -rounded


def _step(value: Fraction) -> Fraction:
    return round_digits(value, ATR_DIGITS)


def runs(bars: Sequence[RefBar]) -> list[list[int]]:
    """The positions of each run of ``bars``, in order."""
    found: list[list[int]] = []
    for position, bar in enumerate(bars):
        if not bar.closed:
            found.append([])
            continue
        current = found[-1] if found else []
        previous = bars[current[-1]] if current else None
        if (
            previous is not None
            and bar.series == previous.series
            and bar.open_ms == previous.open_ms + previous.length_ms
        ):
            current.append(position)
        else:
            found.append([position])
    return [run for run in found if run]


def atr_series(run: Sequence[RefBar]) -> list[Fraction | None]:
    """Wilder's ATR(14) at each bar of a run, or None before index 13."""
    readings: list[Fraction | None] = []
    total = Fraction(0)
    level: Fraction | None = None
    for index, bar in enumerate(run):
        span = _step(bar.high - bar.low)
        if index:
            close = run[index - 1].close
            span = max(
                span, _step(abs(_step(bar.high - close))), _step(abs(_step(bar.low - close)))
            )
        if index < ATR_BARS:
            total = _step(total + span)
            if index == ATR_BARS - 1:
                level = _step(total / ATR_BARS)
        elif level is not None:
            level = _step(_step(_step(level * (ATR_BARS - 1)) + span) / ATR_BARS)
        readings.append(None if level is None else round_digits(level, RESULT_DIGITS))
    return readings


def _other(kind: str) -> str:
    return LOW if kind == HIGH else HIGH


def _earliest(run: Sequence[RefBar], start: int, stop: int, kind: str) -> int:
    """The earliest index in start..stop holding the highest high (HIGH) or the lowest low."""
    best = start
    for index in range(start, stop + 1):
        if kind == HIGH and run[index].high > run[best].high:
            best = index
        if kind == LOW and run[index].low < run[best].low:
            best = index
    return best


def _passes(
    run: Sequence[RefBar], index: int, t: int, kind: str, reach: Fraction, by_close: bool
) -> bool:
    if index >= t:
        return False
    bar = run[t]
    if kind == HIGH:
        return run[index].high - (bar.close if by_close else bar.low) >= reach
    return (bar.close if by_close else bar.high) - run[index].low >= reach


def _opening(run: Sequence[RefBar], t: int, reach: Fraction, by_close: bool) -> Turn | None:
    high = _earliest(run, 0, t, HIGH)
    low = _earliest(run, 0, t, LOW)
    high_passes = _passes(run, high, t, HIGH, reach, by_close)
    low_passes = _passes(run, low, t, LOW, reach, by_close)
    if high_passes and (not low_passes or high <= low):
        return (HIGH, high, t)
    if low_passes:
        return (LOW, low, t)
    return None


def zigzag_turns(
    run: Sequence[RefBar], atr: Sequence[Fraction | None], k: Fraction, by_close: bool
) -> list[Turn]:
    """Every zigzag turn of one run, the unpublished first-bar one included, in order."""
    turns: list[Turn] = []
    seeking = ""
    anchor = 0
    for t in range(len(run)):
        reading = atr[t]
        if reading is None or reading <= 0:
            continue
        reach = k * reading
        if not seeking:
            opened = _opening(run, t, reach, by_close)
            if opened is None:
                continue
            turns.append(opened)
            seeking, anchor = _other(opened[0]), opened[1]
        while True:
            index = _earliest(run, anchor + 1, t, seeking)
            if not _passes(run, index, t, seeking, reach, by_close):
                break
            turns.append((seeking, index, t))
            seeking, anchor = _other(seeking), index
    return turns


def fractal_turns(run: Sequence[RefBar], atr: Sequence[Fraction | None], n: int) -> list[Turn]:
    """Every fractal pivot of one run whose confirm bar has an ATR above zero, in order."""
    turns: list[Turn] = []
    for index in range(n, len(run) - n):
        confirm = index + n
        reading = atr[confirm]
        if reading is None or reading <= 0:
            continue
        bar = run[index]
        left = run[index - n : index]
        right = run[index + 1 : confirm + 1]
        if bar.high > max(row.high for row in left) and bar.high >= max(row.high for row in right):
            turns.append((HIGH, index, confirm))
        if bar.low < min(row.low for row in left) and bar.low <= min(row.low for row in right):
            turns.append((LOW, index, confirm))
    return turns


def _publish(
    run: Sequence[RefBar], atr: Sequence[Fraction | None], turns: Sequence[Turn]
) -> list[RefPivot]:
    pivots: list[RefPivot] = []
    last: dict[str, Fraction] = {}
    for kind, index, confirm in turns:
        if index == 0:
            continue
        reading = atr[confirm]
        assert reading is not None
        price = run[index].high if kind == HIGH else run[index].low
        other = last.get(_other(kind))
        prominence = (
            None
            if other is None
            else Fraction(round(abs(price - other) / reading * PROMINENCE_SCALE), PROMINENCE_SCALE)
        )
        pivots.append(
            RefPivot(
                kind=kind,
                price=price,
                pivot_open_ms=run[index].open_ms,
                confirm_open_ms=run[confirm].open_ms,
                atr=reading,
                prominence=prominence,
                run_open_ms=run[0].open_ms,
            )
        )
        last[kind] = price
    return pivots


def trend_of(published: Sequence[RefPivot]) -> str:
    """The B4-R05 state from the pivots of one run published so far, in order."""
    highs = [pivot.price for pivot in published if pivot.kind == HIGH]
    lows = [pivot.price for pivot in published if pivot.kind == LOW]
    if len(highs) < 2 or len(lows) < 2:
        return "UNKNOWN"
    tol = published[-1].atr * TOL_SHARE
    step_high = highs[-1] - highs[-2]
    step_low = lows[-1] - lows[-2]
    if step_high > tol and step_low > tol:
        return "UP"
    if step_high < -tol and step_low < -tol:
        return "DOWN"
    if abs(step_high) <= tol and abs(step_low) <= tol:
        return "RANGE"
    return "MIXED"


@dataclass(frozen=True)
class RefMeasure:
    """The WYK-F01 measures of one swing, as the reference states them."""

    kind: str
    pivot_open_ms: int
    confirm_open_ms: int
    origin_open_ms: int
    run_open_ms: int
    length: Fraction
    duration: int
    speed: Fraction
    projection: Fraction
    thrust: Fraction | None
    pullback: Fraction | None
    origin_step: Fraction | None
    strength: int | None
    sot: bool | None
    trend: str | None


@dataclass
class _Kept:
    """The readings of one earlier swing that later swings of its end type compare with."""

    projection: Fraction
    thrust: Fraction | None
    speed: Fraction


def _nine(value: Fraction) -> Fraction:
    return Fraction(round(value * PROMINENCE_SCALE), PROMINENCE_SCALE)


def _sign(left: Fraction, right: Fraction) -> int:
    if left == right:
        return 0
    return 1 if left > right else -1


def _label(run: Sequence[RefPivot]) -> str | None:
    highs = [pivot.price for pivot in run if pivot.kind == HIGH]
    lows = [pivot.price for pivot in run if pivot.kind == LOW]
    if len(highs) < 2 or len(lows) < 2:
        return None
    if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
        return "UP"
    if highs[-1] < highs[-2] and lows[-1] < lows[-2]:
        return "DOWN"
    return "SIDEWAYS"


def _one_measure(
    run: Sequence[RefPivot], length_ms: int, kept: dict[str, list[_Kept]]
) -> RefMeasure:
    """The measures of the swing ending at the last pivot of ``run`` (the run so far)."""
    end, origin = run[-1], run[-2]
    frame = 1 if end.kind == HIGH else -1
    tops = [index for index, pivot in enumerate(run) if pivot.kind == end.kind]
    bottoms = [index for index, pivot in enumerate(run) if pivot.kind != end.kind]
    projection = frame * end.price - frame * origin.price
    thrust = frame * end.price - frame * run[tops[-2]].price if len(tops) >= 2 else None
    origin_step = (
        frame * run[bottoms[-1]].price - frame * run[bottoms[-2]].price
        if len(bottoms) >= 2
        else None
    )
    depths = [frame * run[index].price - frame * run[index + 1].price for index in tops[:-1]]
    gap = end.pivot_open_ms - origin.pivot_open_ms
    assert gap % length_ms == 0, (end, origin)
    duration = gap // length_ms
    length = abs(end.price - origin.price) / origin.atr
    speed = length / duration
    earlier = kept.get(end.kind, [])
    previous = earlier[-1] if earlier else None
    strength: int | None = None
    if (
        previous is not None
        and previous.thrust is not None
        and thrust is not None
        and len(depths) >= 2
    ):
        strength = (
            _sign(projection, previous.projection)
            + _sign(thrust, previous.thrust)
            + _sign(speed, previous.speed)
            + _sign(depths[-2], depths[-1])
        )
    sot: bool | None = None
    if len(earlier) >= 2:
        before_last = earlier[-2].thrust
        last = earlier[-1].thrust
        if thrust is not None and last is not None and before_last is not None:
            sot = thrust < last < before_last
    kept.setdefault(end.kind, []).append(_Kept(projection=projection, thrust=thrust, speed=speed))
    return RefMeasure(
        kind=end.kind,
        pivot_open_ms=end.pivot_open_ms,
        confirm_open_ms=end.confirm_open_ms,
        origin_open_ms=origin.pivot_open_ms,
        run_open_ms=end.run_open_ms,
        length=_nine(length),
        duration=duration,
        speed=_nine(speed),
        projection=projection,
        thrust=thrust,
        pullback=depths[-1] if depths else None,
        origin_step=origin_step,
        strength=strength,
        sot=sot,
        trend=_label(run),
    )


def reference_measures(pivots: Sequence[RefPivot], length_ms: int) -> list[RefMeasure]:
    """The WYK-F01 measures of every swing of ``pivots`` (the published zigzag pivots of one
    series, in order), the history restarting at each new run."""
    measures: list[RefMeasure] = []
    run: list[RefPivot] = []
    kept: dict[str, list[_Kept]] = {}
    for pivot in pivots:
        if run and pivot.run_open_ms != run[-1].run_open_ms:
            run = []
            kept = {}
        run.append(pivot)
        if len(run) >= 2:
            measures.append(_one_measure(run, length_ms, kept))
    return measures


def reference_swings(
    bars: Sequence[RefBar], *, k: Fraction | None, by_close: bool, fractal_bars: int | None
) -> tuple[list[RefPivot], list[str]]:
    """Every published pivot of ``bars`` in order, and the trend state after each bar.

    ``k`` set: the zigzag with that multiple (``by_close`` for the close confirmation); else the
    fractal with ``fractal_bars``.
    """
    pivots: list[RefPivot] = []
    states = ["UNKNOWN"] * len(bars)
    for positions in runs(bars):
        run = [bars[position] for position in positions]
        atr = atr_series(run)
        if k is not None:
            turns = zigzag_turns(run, atr, k, by_close)
        elif fractal_bars is not None:
            turns = fractal_turns(run, atr, fractal_bars)
        else:
            raise ValueError("name k or fractal_bars")
        published = _publish(run, atr, turns)
        pivots.extend(published)
        for position, bar in zip(positions, run, strict=True):
            states[position] = trend_of(
                [pivot for pivot in published if pivot.confirm_open_ms <= bar.open_ms]
            )
    return pivots, states
