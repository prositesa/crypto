"""Causal swing pivots: the one swing primitive (B4-R01 = WYK-F01 = B8-R01) and the B4-R05 trend
state with its degree alignment (L0).

"Where are the confirmed swing highs and lows of this series, and which way do they step?" A pivot
exists only from the closed bar that confirms it: it is published at that bar, stamped with it and
never revised (B4-R01 "Use", WYK-F01 "Timestamps", B8-R01). Exact ``Decimal``; a DATA feature with
zero weight until calibrated (PLAN REQ-10-25), never a gate here.

* One primitive with declared options (the BATCH-4 merge note): ``SwingSpec`` names the mode, the
  degree and the confirm price (ZIGZAG_ATR), or N (FRACTAL).
* Mode A, ZIGZAG_ATR (B4-R01 Mode A, WYK-F01 ZZ(k)). A leg builds a HIGH (an up leg) or a LOW (a
  down leg). In an up leg the running maximum ``H_j`` is the EARLIEST bar holding the highest high
  since the leg's last pivot: an equal high does not move it (the tie rule of Mode B). The swing
  high is confirmed at the first LATER bar ``t`` with ``L_t <= H_j - k x ATR14_t``. A bar that sets
  a new high is the candidate itself and never confirms it: an outside bar with a new high and a
  deep low confirms nothing (the next bar may). Lows mirror this with ``H_t >= L_j + k x ATR14_t``.

  - ``confirm_price``: EXTREME (the default: the bar low confirms a high, the bar high a low) or
    CLOSE (the Dow variant: ``C_t`` in both tests). The pivot price is always the bar high or low.
  - ``k`` comes from the degree only: BASE 2.0 (B4-R01, WYK-F01 k_zz) and the B4-R05 ladder MINOR
    1.5, INTERMEDIATE 3, MAJOR 6 (B4-R01). The Lab search ranges are later ParamSpecs, not here.
  - ``ATR14_t`` is Wilder's ATR(14) of the run INCLUDING bar ``t``, which is known at the close of
    ``t``: the recurrence, contexts and rounding of ``risk_stats.wilder_atr`` (50 digits, the
    reading kept to 34). The absolute differences are taken in the same 50-digit context instead
    of the ambient one; the two differ only for a price difference of more than 28 digits. The ATR
    is formed at the 14th bar of a run; no pivot is confirmed before that, nor while it is zero (a
    flat run has no swing).
  - The turn: when a high at ``j`` is confirmed at ``t``, the down leg's running minimum is seeded
    with the earliest lowest low of the bars after ``j`` through ``t`` (the true low of the move,
    not only the low of ``t``). That leg is tested at the same bar ``t`` when its low is on an
    earlier bar, so several pivots can be confirmed at one bar, in time order (the literal "first
    later bar" of each of them).
  - The initial direction: a run starts with no direction and two candidates, the earliest highest
    high and the earliest lowest low since its first bar (warm-up bars included). The first
    candidate that passes its test opens the first leg. When both pass at one bar, the one on the
    earlier bar is taken (the HIGH when both are on one bar) and the other then follows by the
    turn above. A candidate on the run's FIRST bar turns the engine as if confirmed but is never
    published: its left side is unknown (the reason W5-P01 discards its first wave).

* Mode B, FRACTAL N (B4-R01 Mode B; WYK-F01 minor pivots p; F04 uses N = 2 as a parameter): bar
  ``i`` is a swing high when ``H_i > max(H_{i-N..i-1})`` and ``H_i >= max(H_{i+1..i+N})`` (the
  first of equal highs is the pivot), confirmed at ``i + N``; lows mirror this. All 2N + 1 bars
  lie in one run. A fractal whose confirm bar comes before the ATR is formed is not published (its
  record could not be filled). A bar can be both a high and a low; the HIGH is published first.
* The record (``SwingPivot``): the type, the price, the open times of the pivot bar and of the
  confirm bar, the spec (mode, degree, confirm price, N), the ATR at confirmation, the series and
  its run, and the prominence: |price - the previous published opposite pivot of the run| / the
  ATR at confirmation, rounded half-even to 1E-9. That opposite pivot is known at confirmation
  (it was published at the same bar or an earlier one); in Mode A it is the adjacent pivot. The
  prominence is None for the first pivot of a run. ``readable_at``: a consumer reads a pivot only
  at its confirm bar or a later one.
* Continuity (as ``scan_features.donchian_break`` and W5-P01): a run is closed bars of one symbol,
  timeframe and kind, each opening one bar length after the one before. A forming bar, a gap (or
  any other open time) or a bar of another symbol, timeframe or kind invalidates the engine: it
  forgets its run (direction, extremes, ATR, trend memory) and re-initialises; the next closed bar
  (a foreign bar included) starts a new run. Pivots already published stay as they are.
* The B4-R05 trend state of one spec: from the last two published highs H1, H2 and lows L1, L2 of
  the run, with tol = 0.25 x the ATR at the latest of their confirmations: UP when H2 > H1 + tol
  and L2 > L1 + tol; DOWN when H2 < H1 - tol and L2 < L1 - tol; RANGE when both differences are
  within tol (inclusive); MIXED otherwise; UNKNOWN with fewer than two highs or two lows (so also
  right after a re-initialisation, M§55).
* Alignment A (B4-R05): the sum of the state signs (UP +1, DOWN -1, RANGE and MIXED 0) over the
  MINOR, INTERMEDIATE and MAJOR readings, in -3..+3. One UNKNOWN degree makes A unknown (None): a
  missing component is never imputed (PLAN OP7 ranking), not even as 0.

Not here, with the reason:

* Mode C, the percent reversal (B4-R01, p.499): its "p fixed or c x sigma" is not pinned.
* The B4-R05 two-series confirmation: it needs the B4-R02 BREAK_UP grammar and its filter grid,
  which is E13 grammar.
* The WYK-F01 per-swing measures (Len, Dur, Spd, L/D/P/G, S_i, SOT): the next round.
* Any use as a gate or a direction filter: Strategy Lab (B4-R05 "as a gate, LAB").

Owner document: .cache/p10-design/PLAN.md (Phases 10-11) task OP7 (REQ-10-25: the ADOPT knowledge
    cards B4-R01 = WYK-F01 and B4-R05 are DATA features with zero weight until calibrated; a
    leakage canary on every feature); .cache/knowledge/BATCH-4.md B4-R01, B4-R05 and the merge
    note (one swing primitive, with confirm_price and the degree ladder as declared options);
    BATCH-7.md WYK-F01; BATCH-8.md B8-R01 (merged into it); CANON.md SS-01.
Filled in: Phase 10 (task OP7-C, knowledge part 2), 2026-11-12. Decisions taken here (the cards
    leave them open): the tie rule of Mode A (the earliest bar), the turn seed and the same-bar
    turns, the initial direction and the unpublished first-bar candidate, the warm-up for both
    modes, the prominence against the previous published opposite pivot with the ATR at
    confirmation and its 1E-9 rounding, the run rule, and an UNKNOWN degree making A unknown.

Pure L0: no I/O, no clock, no randomness, no float.
"""

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, Inexact, InvalidOperation, Overflow
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe

FORMULA_TAG: Final = "swing_pivots.1"
"""The version of these formulas: a change of a rule or a default below moves it."""
ATR_BARS: Final = 14
"""B4-R01 / WYK-F01: Wilder's ATR14; equal to ``risk_stats.ATR_PERIOD`` (pinned by a test)."""
FRACTAL_BARS: Final = 3
"""B4-R01 Mode B N = 3 / WYK-F01 minor pivots p = 3 (F04 uses 2 as a parameter)."""
K_BASE: Final = Decimal("2.0")
"""B4-R01 / WYK-F01 k_zz = 2.0: the base swing."""
K_MINOR: Final = Decimal("1.5")
"""B4-R01 degree ladder for B4-R05: minor k = 1.5."""
K_INTERMEDIATE: Final = Decimal(3)
"""B4-R01 degree ladder for B4-R05: intermediate k = 3."""
K_MAJOR: Final = Decimal(6)
"""B4-R01 degree ladder for B4-R05: major k = 6."""
TREND_TOL_ATR: Final = Decimal("0.25")
"""B4-R05: tol = 0.25 ATR."""
PROMINENCE_PLACES: Final = 9
"""The prominence is rounded half-even to 1E-9 (our reading: the cards give no precision)."""

_ATR: Final = Context(prec=50, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow])
_ATR_RESULT: Final = Context(prec=34, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation])
_EXACT: Final = Context(
    prec=200, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow, Inexact]
)
"""Comparisons, the tolerance and the prominence distance: exact for any two ``Candle`` prices
(at most 40 digits, adjusted exponent within +-30) and a 34-digit ATR; a rounding would raise."""
_ATR_SIZE: Final = Decimal(ATR_BARS)
_ATR_KEEP: Final = Decimal(ATR_BARS - 1)
_PAIR: Final = 2
_PROMINENCE_SCALE: Final = 10**PROMINENCE_PLACES


class PivotType(StrEnum):
    """A swing high or a swing low."""

    HIGH = "HIGH"
    LOW = "LOW"


class PivotMode(StrEnum):
    """B4-R01 Mode A (the ATR zigzag) or Mode B (the fractal)."""

    ZIGZAG_ATR = "ZIGZAG_ATR"
    FRACTAL = "FRACTAL"


class ConfirmPrice(StrEnum):
    """The price that confirms a zigzag pivot: the bar extreme (default) or the close (Dow)."""

    EXTREME = "EXTREME"
    CLOSE = "CLOSE"


class SwingDegree(StrEnum):
    """A zigzag rung (B4-R01): BASE k 2.0, MINOR 1.5, INTERMEDIATE 3, MAJOR 6."""

    BASE = "BASE"
    MINOR = "MINOR"
    INTERMEDIATE = "INTERMEDIATE"
    MAJOR = "MAJOR"

    @property
    def k(self) -> Decimal:
        """The ATR multiple of this rung."""
        return _DEGREE_K[self]


class TrendState(StrEnum):
    """The B4-R05 trend state of one degree."""

    UP = "UP"
    DOWN = "DOWN"
    RANGE = "RANGE"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


_DEGREE_K: Final = MappingProxyType(
    {
        SwingDegree.BASE: K_BASE,
        SwingDegree.MINOR: K_MINOR,
        SwingDegree.INTERMEDIATE: K_INTERMEDIATE,
        SwingDegree.MAJOR: K_MAJOR,
    }
)
LADDER: Final = (SwingDegree.MINOR, SwingDegree.INTERMEDIATE, SwingDegree.MAJOR)
"""The B4-R05 alignment degrees, in the order ``alignment`` takes them."""
_SIGN: Final = MappingProxyType(
    {TrendState.UP: 1, TrendState.DOWN: -1, TrendState.RANGE: 0, TrendState.MIXED: 0}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SwingSpec:
    """The declared options of the one swing primitive.

    ZIGZAG_ATR names a ``degree`` and a ``confirm_price`` and no N; FRACTAL names ``fractal_bars``
    (N >= 1), no degree and the EXTREME confirm price.

    Raises (on construction):
        ValueError: the options of the two modes are mixed, or a field is not of its type.
    """

    mode: PivotMode
    degree: SwingDegree | None = None
    confirm_price: ConfirmPrice = ConfirmPrice.EXTREME
    fractal_bars: int | None = None

    def __post_init__(self) -> None:
        """Refuse a spec that mixes the options of the two modes."""
        mode: object = self.mode
        degree: object = self.degree
        confirm: object = self.confirm_price
        bars: object = self.fractal_bars
        if mode is PivotMode.ZIGZAG_ATR:
            valid = (
                isinstance(degree, SwingDegree)
                and isinstance(confirm, ConfirmPrice)
                and bars is None
            )
        elif mode is PivotMode.FRACTAL:
            valid = (
                degree is None
                and confirm is ConfirmPrice.EXTREME
                and isinstance(bars, int)
                and not isinstance(bars, bool)
                and bars >= 1
            )
        else:
            valid = False
        if not valid:
            raise ValueError(
                "a ZIGZAG_ATR spec names a degree and a confirm price only; a FRACTAL spec names"
                " N >= 1 only, with the EXTREME confirm price"
            )

    @property
    def k(self) -> Decimal | None:
        """The ATR multiple of a ZIGZAG_ATR spec; None for FRACTAL."""
        return None if self.degree is None else _DEGREE_K[self.degree]


DEFAULT_ZIGZAG: Final = SwingSpec(mode=PivotMode.ZIGZAG_ATR, degree=SwingDegree.BASE)
"""B4-R01 Mode A as WYK-F01 defines it: k 2.0, confirmed by the bar extreme."""
DEFAULT_FRACTAL: Final = SwingSpec(mode=PivotMode.FRACTAL, fractal_bars=FRACTAL_BARS)
"""B4-R01 Mode B with N = 3."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SwingPivot:
    """One published pivot (see the module text); built by ``SwingEngine``, never revised."""

    pivot_type: PivotType
    price: Decimal
    pivot_open_ms: int
    confirm_open_ms: int
    spec: SwingSpec
    atr: Decimal
    prominence: Decimal | None
    symbol: str
    timeframe: Timeframe
    kind: CandleKind
    run_open_ms: int

    def readable_at(self, open_ms: int) -> bool:
        """True for a reader at the closed bar opening at ``open_ms``: its confirm bar or later."""
        return open_ms >= self.confirm_open_ms


@dataclass(frozen=True, slots=True, kw_only=True)
class TrendReading:
    """A B4-R05 trend state of one spec; ``tol`` is None when it is UNKNOWN."""

    state: TrendState
    spec: SwingSpec
    tol: Decimal | None


# ---------------------------------------------------------------------------------------------
# Mode A: the legs
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Leg:
    """An open leg: the pivot type it builds, its running extreme and every bar after it."""

    seeking: PivotType
    extreme: Candle
    after: list[Candle]

    def track(self, bar: Candle) -> None:
        """Move the extreme to ``bar`` when it goes strictly beyond, else keep ``bar`` after it."""
        if _beyond(self.seeking, bar, self.extreme):
            self.extreme = bar
            self.after = []
        else:
            self.after.append(bar)


def _beyond(seeking: PivotType, bar: Candle, extreme: Candle) -> bool:
    """True when ``bar`` holds a strictly higher high (HIGH) or a strictly lower low (LOW)."""
    if seeking is PivotType.HIGH:
        return bar.high > extreme.high
    return bar.low < extreme.low


def _turn(leg: _Leg) -> _Leg:
    """The leg after ``leg``'s pivot: the earliest opposite extreme of the bars after that pivot,
    with the bars after it (``leg.after`` is not empty)."""
    seeking = PivotType.LOW if leg.seeking is PivotType.HIGH else PivotType.HIGH
    best = 0
    for index, bar in enumerate(leg.after):
        if _beyond(seeking, bar, leg.after[best]):
            best = index
    return _Leg(seeking, leg.after[best], leg.after[best + 1 :])


class _Zigzag:
    """Mode A over one run: the two opening candidates, then one leg at a time."""

    __slots__ = ("_by_close", "_k", "_leg", "_opening")

    def __init__(self, k: Decimal, confirm_price: ConfirmPrice) -> None:
        self._k = k
        self._by_close = confirm_price is ConfirmPrice.CLOSE
        self._leg: _Leg | None = None
        self._opening: tuple[_Leg, _Leg] | None = None

    def push(self, bar: Candle, atr: Decimal | None) -> tuple[tuple[PivotType, Candle], ...]:
        """Track ``bar``, then return every pivot it confirms (type, pivot bar), in time order."""
        self._track(bar)
        if atr is None or atr <= 0:
            return ()
        reach = _EXACT.multiply(self._k, atr)
        found: list[tuple[PivotType, Candle]] = []
        leg = self._leg if self._leg is not None else self._open(bar, reach, found)
        while leg is not None and self._passes(leg, bar, reach):
            found.append((leg.seeking, leg.extreme))
            leg = _turn(leg)
        self._leg = leg
        return tuple(found)

    def _track(self, bar: Candle) -> None:
        if self._leg is not None:
            self._leg.track(bar)
        elif self._opening is None:
            self._opening = (_Leg(PivotType.HIGH, bar, []), _Leg(PivotType.LOW, bar, []))
        else:
            for candidate in self._opening:
                candidate.track(bar)

    def _open(
        self, bar: Candle, reach: Decimal, found: list[tuple[PivotType, Candle]]
    ) -> _Leg | None:
        """Confirm the first pivot of the run when a candidate passes (the earlier one, the HIGH
        on a tie of bars) and return the leg after it; None while neither passes."""
        if self._opening is None:
            return None
        high, low = self._opening
        high_passes = self._passes(high, bar, reach)
        low_passes = self._passes(low, bar, reach)
        if high_passes and (
            not low_passes or high.extreme.open_time_ms <= low.extreme.open_time_ms
        ):
            chosen = high
        elif low_passes:
            chosen = low
        else:
            return None
        self._opening = None
        found.append((chosen.seeking, chosen.extreme))
        return _turn(chosen)

    def _passes(self, leg: _Leg, bar: Candle, reach: Decimal) -> bool:
        """True when ``bar`` is later than the leg's extreme and came back at least ``reach``."""
        if not leg.after:
            return False
        if leg.seeking is PivotType.HIGH:
            price = bar.close if self._by_close else bar.low
            return _EXACT.subtract(leg.extreme.high, price) >= reach
        price = bar.close if self._by_close else bar.high
        return _EXACT.subtract(price, leg.extreme.low) >= reach


# ---------------------------------------------------------------------------------------------
# Mode B and the ATR
# ---------------------------------------------------------------------------------------------


class _Fractal:
    """Mode B over one run: the last 2N + 1 bars."""

    __slots__ = ("_bars", "_span", "_window")

    def __init__(self, bars: int) -> None:
        self._bars = bars
        self._span = 2 * bars + 1
        self._window: deque[Candle] = deque(maxlen=self._span)

    def push(self, bar: Candle, atr: Decimal | None) -> tuple[tuple[PivotType, Candle], ...]:
        """Keep ``bar``; the middle bar of a full window is judged once the ATR is formed."""
        self._window.append(bar)
        if atr is None or atr <= 0 or len(self._window) < self._span:
            return ()
        window = tuple(self._window)
        middle = window[self._bars]
        left = window[: self._bars]
        right = window[self._bars + 1 :]
        found: list[tuple[PivotType, Candle]] = []
        if middle.high > max(row.high for row in left) and middle.high >= max(
            row.high for row in right
        ):
            found.append((PivotType.HIGH, middle))
        if middle.low < min(row.low for row in left) and middle.low <= min(
            row.low for row in right
        ):
            found.append((PivotType.LOW, middle))
        return tuple(found)


class _WilderAtr:
    """Wilder's ATR14 of one run, bar by bar, with the steps of ``risk_stats.wilder_atr``."""

    __slots__ = ("_bars", "_close", "_level", "_seed")

    def __init__(self) -> None:
        self._bars = 0
        self._close: Decimal | None = None
        self._seed = Decimal(0)
        self._level: Decimal | None = None

    def push(self, bar: Candle) -> Decimal | None:
        """The ATR at the close of ``bar`` (34 digits), or None before the 14th bar."""
        span = _ATR.subtract(bar.high, bar.low)
        previous = self._close
        if previous is not None:
            span = max(span, _ATR.abs(_ATR.subtract(bar.high, previous)))
            span = max(span, _ATR.abs(_ATR.subtract(bar.low, previous)))
        self._close = bar.close
        self._bars += 1
        if self._level is not None:
            self._level = _ATR.divide(
                _ATR.add(_ATR.multiply(self._level, _ATR_KEEP), span), _ATR_SIZE
            )
        else:
            self._seed = _ATR.add(self._seed, span)
            if self._bars == ATR_BARS:
                self._level = _ATR.divide(self._seed, _ATR_SIZE)
        return None if self._level is None else _ATR_RESULT.plus(self._level)


def _tracker_of(spec: SwingSpec) -> _Zigzag | _Fractal:
    if spec.degree is not None:
        return _Zigzag(_DEGREE_K[spec.degree], spec.confirm_price)
    bars = spec.fractal_bars
    if bars is None:
        raise ValueError("a FRACTAL spec names N")
    return _Fractal(bars)


def _prominence(distance: Decimal, atr: Decimal) -> Decimal:
    """``distance / atr`` rounded half-even to 1E-9, by exact integer division."""
    top, bottom = distance.as_integer_ratio()
    atr_top, atr_bottom = atr.as_integer_ratio()
    numerator = top * atr_bottom * _PROMINENCE_SCALE
    denominator = bottom * atr_top
    whole, rest = divmod(numerator, denominator)
    if 2 * rest > denominator or (2 * rest == denominator and whole % 2 == 1):
        whole += 1
    return Decimal(whole).scaleb(-PROMINENCE_PLACES, _EXACT)


# ---------------------------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------------------------


class SwingEngine:
    """The pivots of one spec over a stream of bars (see the module text).

    ``push`` takes the next bar and returns the pivots it confirms, in time order; ``trend`` is the
    B4-R05 state of the current run; ``atr`` is the ATR at the close of the newest bar (None in a
    warm-up and after a re-initialisation). Memory: the bars after each running extreme (a
    pull-back's length), never the whole history.

    Raises (on construction):
        TypeError: ``spec`` is not a ``SwingSpec``.
    """

    __slots__ = ("_atr", "_first", "_highs", "_last", "_lows", "_reading", "_spec", "_tracker")

    def __init__(self, spec: SwingSpec) -> None:
        value: object = spec
        if not isinstance(value, SwingSpec):
            raise TypeError("spec must be a SwingSpec")
        self._spec = spec
        self._atr = _WilderAtr()
        self._tracker = _tracker_of(spec)
        self._first: Candle | None = None
        self._last: Candle | None = None
        self._reading: Decimal | None = None
        self._highs: tuple[SwingPivot, ...] = ()
        self._lows: tuple[SwingPivot, ...] = ()

    @property
    def spec(self) -> SwingSpec:
        """The declared options of this engine."""
        return self._spec

    @property
    def atr(self) -> Decimal | None:
        """Wilder's ATR14 at the close of the newest bar of the run, or None."""
        return self._reading

    def push(self, bar: Candle) -> tuple[SwingPivot, ...]:
        """Take the next bar; return the pivots it confirms, in time order.

        A forming bar invalidates the engine and starts nothing; a closed bar that does not
        continue the run (another symbol, timeframe or kind, or not one bar length after the
        newest bar) invalidates it and starts a new run.

        Raises:
            TypeError: ``bar`` is not a ``Candle``.
        """
        value: object = bar
        if not isinstance(value, Candle):
            raise TypeError("bar must be a Candle")
        if not bar.closed:
            self._restart(None)
            return ()
        if not self._continues(bar):
            self._restart(bar)
        self._last = bar
        atr = self._atr.push(bar)
        self._reading = atr
        found = self._tracker.push(bar, atr)
        first = self._first
        if atr is None or first is None:
            return ()
        return tuple(
            self._publish(side, pivot, bar, atr, first.open_time_ms)
            for side, pivot in found
            if pivot.open_time_ms != first.open_time_ms
        )

    def trend(self) -> TrendReading:
        """The B4-R05 state of the current run (UNKNOWN until two highs and two lows)."""
        return _trend(self._spec, self._highs, self._lows)

    def _continues(self, bar: Candle) -> bool:
        last = self._last
        return (
            last is not None
            and bar.symbol == last.symbol
            and bar.timeframe is last.timeframe
            and bar.kind is last.kind
            and bar.open_time_ms == last.open_time_ms + last.timeframe.milliseconds
        )

    def _restart(self, first: Candle | None) -> None:
        self._atr = _WilderAtr()
        self._tracker = _tracker_of(self._spec)
        self._first = first
        self._last = None
        self._reading = None
        self._highs = ()
        self._lows = ()

    def _publish(
        self, side: PivotType, pivot: Candle, bar: Candle, atr: Decimal, run_open_ms: int
    ) -> SwingPivot:
        price = pivot.high if side is PivotType.HIGH else pivot.low
        opposite = self._lows if side is PivotType.HIGH else self._highs
        prominence = (
            None
            if not opposite
            else _prominence(_EXACT.abs(_EXACT.subtract(price, opposite[-1].price)), atr)
        )
        record = SwingPivot(
            pivot_type=side,
            price=price,
            pivot_open_ms=pivot.open_time_ms,
            confirm_open_ms=bar.open_time_ms,
            spec=self._spec,
            atr=atr,
            prominence=prominence,
            symbol=bar.symbol,
            timeframe=bar.timeframe,
            kind=bar.kind,
            run_open_ms=run_open_ms,
        )
        if side is PivotType.HIGH:
            self._highs = (*self._highs, record)[-_PAIR:]
        else:
            self._lows = (*self._lows, record)[-_PAIR:]
        return record


def swing_pivots(bars: Iterable[Candle], spec: SwingSpec) -> tuple[SwingPivot, ...]:
    """Every pivot that ``SwingEngine(spec)`` publishes over ``bars``, in order.

    Raises:
        TypeError: ``spec`` is not a ``SwingSpec`` or an element of ``bars`` is not a ``Candle``.
    """
    engine = SwingEngine(spec)
    return tuple(pivot for bar in bars for pivot in engine.push(bar))


# ---------------------------------------------------------------------------------------------
# B4-R05: the trend state and the alignment
# ---------------------------------------------------------------------------------------------


def _trend(
    spec: SwingSpec, highs: tuple[SwingPivot, ...], lows: tuple[SwingPivot, ...]
) -> TrendReading:
    """B4-R05 from the last two ``highs`` and ``lows`` (oldest first) of one run."""
    if len(highs) < _PAIR or len(lows) < _PAIR:
        return TrendReading(state=TrendState.UNKNOWN, spec=spec, tol=None)
    high, low = highs[-1], lows[-1]
    latest = high if high.confirm_open_ms >= low.confirm_open_ms else low
    tol = _EXACT.multiply(TREND_TOL_ATR, latest.atr)
    floor = _EXACT.minus(tol)
    step_high = _EXACT.subtract(high.price, highs[-2].price)
    step_low = _EXACT.subtract(low.price, lows[-2].price)
    if step_high > tol and step_low > tol:
        state = TrendState.UP
    elif step_high < floor and step_low < floor:
        state = TrendState.DOWN
    elif floor <= step_high <= tol and floor <= step_low <= tol:
        state = TrendState.RANGE
    else:
        state = TrendState.MIXED
    return TrendReading(state=state, spec=spec, tol=tol)


def _run_key(pivot: SwingPivot) -> tuple[SwingSpec, str, Timeframe, CandleKind, int]:
    return (pivot.spec, pivot.symbol, pivot.timeframe, pivot.kind, pivot.run_open_ms)


def trend_state(
    pivots: Iterable[SwingPivot], spec: SwingSpec, *, as_of_open_ms: int
) -> TrendReading:
    """The B4-R05 state of ``spec`` from the published pivots of ONE run, in their published
    order, reading only those confirmed at or before the bar opening at ``as_of_open_ms``.

    The caller passes the pivots of the run that is current at ``as_of_open_ms``; after a
    re-initialisation that is a new run (``SwingEngine.trend`` answers that by itself).

    Raises:
        TypeError: ``spec`` is not a ``SwingSpec`` or a pivot is not a ``SwingPivot``.
        ValueError: ``as_of_open_ms`` is not an int; pivots of another spec, series or run, or
            pivots out of their published order.
    """
    spec_value: object = spec
    if not isinstance(spec_value, SwingSpec):
        raise TypeError("spec must be a SwingSpec")
    moment: object = as_of_open_ms
    if type(moment) is not int:
        raise ValueError("as_of_open_ms must be an int")
    rows: tuple[object, ...] = tuple(pivots)
    checked = [row for row in rows if isinstance(row, SwingPivot)]
    if len(checked) != len(rows):
        raise TypeError("pivots must hold SwingPivot values only")
    if any(row.spec != spec for row in checked) or len({_run_key(row) for row in checked}) > 1:
        raise ValueError("the pivots must be of this spec and of one run of one series")
    if any(later.confirm_open_ms < earlier.confirm_open_ms for earlier, later in pairwise(checked)):
        raise ValueError("the pivots must be in their published order")
    readable = [row for row in checked if row.readable_at(as_of_open_ms)]
    highs = tuple(row for row in readable if row.pivot_type is PivotType.HIGH)[-_PAIR:]
    lows = tuple(row for row in readable if row.pivot_type is PivotType.LOW)[-_PAIR:]
    return _trend(spec, highs, lows)


def alignment(minor: TrendReading, intermediate: TrendReading, major: TrendReading) -> int | None:
    """B4-R05 alignment A: the sum of the state signs (UP +1, DOWN -1, RANGE and MIXED 0) over
    the MINOR, INTERMEDIATE and MAJOR readings, in -3..+3; None when one of them is UNKNOWN.

    Raises:
        TypeError: a reading is not a ``TrendReading``.
        ValueError: the readings are not of the MINOR, INTERMEDIATE and MAJOR zigzag rungs, in
            that order.
    """
    readings: tuple[object, ...] = (minor, intermediate, major)
    checked = [row for row in readings if isinstance(row, TrendReading)]
    if len(checked) != len(readings):
        raise TypeError("alignment takes three TrendReading values")
    if tuple(row.spec.degree for row in checked) != LADDER:
        raise ValueError("the readings must be the MINOR, INTERMEDIATE and MAJOR rungs, in order")
    if any(row.state is TrendState.UNKNOWN for row in checked):
        return None
    return sum(_SIGN[row.state] for row in checked)
