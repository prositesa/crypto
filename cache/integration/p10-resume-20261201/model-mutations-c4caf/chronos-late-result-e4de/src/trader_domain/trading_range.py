"""Point-in-time trading range: W5-P03 with the W5P1-11 parent link and W5P1-09 versioning (L0).

"Is this symbol inside an established trading range on its setup timeframe now, where are its
frozen support S and resistance Rz, and has a close left it?" One range object at a time per
symbol and setup timeframe, known only from the close that established it and never redrawn.
Exact (``Fraction`` and ``Decimal``, no float); every reading is DATA with zero weight until
calibrated (PLAN OP7, REQ-10-25), never a gate or a trade here.

* ``A`` (BATCH-5 6.0) is Wilder's ATR(14) of the setup timeframe through bar t-1, read as
  ``scan_features.bar_primitives`` reads the same W5-P04 ``A``: the recurrence of
  ``risk_stats.wilder_atr`` (the first true range is high - low, the seed the mean of the first
  14, then ``(A x 13 + TR) / 14``) over the last ``ATR_WINDOW_BARS`` (150) bars of the run before
  t, exact. It exists once 14 bars of the run precede t.
* Pivots (W5-P03 "Pivots"): the card offers the coarse wave series of the setup timeframe or a
  zig-zag of setup-timeframe closes with ``R_set = k_set x A`` (k_set 1.5). This module takes the
  zig-zag: ``weis_waves`` builds its waves on 1m base bars only, so there is no setup-timeframe
  coarse series to read. The zig-zag starts at the first bar of the run that has ``A`` (its close
  is the origin); the direction is unknown until a close at least ``R_t = k_set x A_t`` away from
  the origin. Then, on each closed bar t of an up swing (a down swing mirrors it): ``c_t >= E``
  sets the extreme close E = c_t at bar e = t (an equal close holds the extreme and moves e, as
  W5-P01 does); else ``E - c_t >= R_t`` confirms a HIGH pivot at e, known at the close of t, and a
  down swing starts with E = c_t, e = t. No direction is taken and no pivot is confirmed while A
  is zero (a flat run has no swing). At most one pivot is confirmed per bar.
* The pivot price is max(high) for a HIGH and min(low) for a LOW over the bars (e0, t], e0 the bar
  of the pivot before it (the origin for the first pivot of a run): known at confirmation. A pivot
  is identified by its type, the open time of its bar e, the open time of its confirm bar t and
  its price (the "pivot ids" of the W5-P03 version).
* Candidate (``assess_range``), at each pivot confirmation t while no range is active: the last
  K = 5 pivots of the run; S = the lowest LOW price, Rz = the highest HIGH price, H = Rz - S. It is
  established when all hold: ``1.5 A_t <= H <= h_max x A_t`` (h_max 6); the span from the bar of
  the first of the K pivots to t is at least L_min = 20 bars; at least 2 LOW prices lie within
  tol x H above S and at least 2 HIGH prices within tol x H below Rz (tol 0.25; the extreme
  pivot itself counts and the edge is within); the Kaufman efficiency ratio
  ``|c_t - c_e1| / sum |c_i - c_(i-1)|`` of the closes over that span is at most er_max = 0.35 (a
  span without movement has no ratio and establishes nothing).
* Frozen: S and Rz never move. Every close from the establishing one on is tested against the
  band ``[S - 0.25 A_t, Rz + 0.25 A_t]`` with that bar's own A: a close above ``Rz + 0.25 A_t``
  or below ``S - 0.25 A_t`` (beyond a bound by MORE than 0.25 A; the band edge is inside) is an
  excursion. m_acc = 3 consecutive closes beyond the same bound are acceptance and end the range
  (ACCEPTED_ABOVE, ACCEPTED_BELOW). Each close of an excursion is reported RUNNING (the third
  ACCEPTED); an excursion that does not reach acceptance is reported RETURNED at the first close
  that is no longer beyond its bound (a close beyond the other bound starts a new excursion there).
* A pivot confirmed while the range is active whose price lies in the band (at its own A)
  extends the range in time only; the range ends EXPIRED at the first bar ``T_max`` = 300 bars
  after the confirm bar of the latest such pivot (the establishing bar to begin with). A pivot
  outside the band does not extend it. At one bar the close is judged first, then the pivot,
  then the expiry.
* One range at a time: no candidate is assessed while a range is active, nor at the bar where one
  ends; the next candidate takes the last K pivots of the run again (pivots from the time of the
  ended range included) and is a new object with a new id ("any redraw comes after resolution, as
  a new range object").
* W5P1-11 and W5P1-09: the parent range id (the range of the next higher setup timeframe that is
  active at the establishing bar) is caller DATA, validated as a ``rng_`` id and stored on the
  record; it is not an input of the id. ``range_id`` is ``rng_`` + the content id of the formula
  tag (the reading: it covers every frozen default below), the symbol, the timeframe, the K pivot
  identities and the establishing bar's open time (``established_at``). A range is never redrawn:
  its record never changes after the close of its establishing bar. The widths of W5P1-11 are
  ``height_atr = H / A_t`` and ``height_pct = 100 x H / S``. Unlike A (see ``ATR_WINDOW_BARS``),
  the zig-zag depends on where its run starts: its origin is the first bar with A in the run, so
  the pivots, the ranges and ``range_id`` depend on the run start, and a replay that starts at
  another bar can establish other ranges with other ids. W5P1-09 non-redraw therefore requires
  the consumer to store each emitted ``TradingRange`` and never re-derive it from a replay with
  another start.
* Continuity (as ``swing_pivots`` and W5-P01): a run is closed TRADE bars of the engine's symbol
  and timeframe with a positive low, each opening one bar length after the one before. A forming
  bar or a bar of another symbol, timeframe or kind, or one whose low is at or below zero (a mixed
  series) re-initialises the engine and is not consumed; a usable bar that does not open one bar
  length after the previous one (a gap, a repeated or an earlier bar) re-initialises it and starts
  the next run. A re-initialisation forgets A, the zig-zag, the pivots and the excursion and drops
  the active range (reported once as ``dropped``); ranges already established stay as they were.

Not here, with the reason:

* The spring and upthrust evaluation of an excursion (W5-R01, W5-R02, which W5-P03 names first):
  they are STRATEGY-LAB CANDIDATES (BATCH-5 6.5 and 6.6), not ADOPT cards, so this module only
  reports the excursion; the Lab evaluates it.
* The counted variants (S as the median of the touching lows, the MI RANGE regime band) and every
  other setting: each is a new trial and a new FORMULA_TAG (W5-P03 "Primary-test defaults").
* The coarse-wave pivot source: see "Pivots" above.

Owner document: .cache/p10-design/PLAN.md task OP7, REQ-10-25 ADOPT cards W5-P01..P03 and W5P1-11
    (DATA features with zero weight until calibrated) and its Tests (a leakage canary on every
    feature); .cache/knowledge/BATCH-5.md 6.0 (notation: A, event time), 6.3 W5-P03 and the part 1
    table rows W5P1-09 and W5P1-11; CANON.md E12 R3 (W5-P01 is the wave builder).
Filled in: Phase 10 OP7-C knowledge part 5 (round 4, slice r4c), 2026-11-13. Decisions taken here
    (the cards leave them open): the zig-zag pivot source and its R from each bar's own A; the A
    window of ``bar_primitives``; the zig-zag start at the first bar with A, the equal close that
    holds and moves the extreme, and no swing while A is zero; e0 of a run's first pivot is the
    origin; the pivot identity; the span counted in bars from the first pivot's bar e to t and
    the efficiency ratio over the closes of that span; the touch counts including the extreme
    pivot with the edge inside; the band and the acceptance with each bar's own A, from the
    establishing close on; an opposite-side close returns an excursion; "inside" for an
    extending pivot means its price in the band; one range at a time and none at the bar where
    one ended; the parent id stored but not hashed; the record widths against S.

Pure L0: no I/O, no clock, no randomness, no float, no ParamSpec (frozen Final defaults under
FORMULA_TAG until OP12).
"""

from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, Inexact, InvalidOperation, Overflow
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from math import lcm
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.canonical_json import CONTENT_ID_CHARS, CROCKFORD_ALPHABET, content_id
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT

# ---------------------------------------------------------------------------------------------
# Constants (a change of any rule or frozen default is a new FORMULA_TAG)
# ---------------------------------------------------------------------------------------------

FORMULA_TAG: Final = "trading_range.w5p03.1"
"""The version of these rules and their frozen defaults; it is part of every ``range_id``."""
RANGE_PREFIX: Final = "rng_"
"""GLOSSARY 2.13: the prefix of ``range_id``."""
ATR_PERIOD: Final = 14
"""BATCH-5 6.0 ``A``: Wilder's ATR(14) of the setup timeframe through bar t-1."""
ATR_WINDOW_BARS: Final = 150
"""Engineering bound, no document id (``scan_features.ATR_WINDOW_BARS`` for the same W5-P04
``A``): A runs over the last 150 bars of the run before t, so a replay from the bar store gives
the same value whatever older history it holds. That holds for A only: the zig-zag origin is the
first bar with A in the run, so the pivots, the ranges and ``range_id`` depend on the run start
(W5P1-09 non-redraw: see "W5P1-11 and W5P1-09" in the module text)."""
K_SET: Final = Fraction("1.5")
"""W5-P03: the zig-zag reversal ``R_set = k_set x A``."""
PIVOTS_K: Final = 5
"""W5-P03: K, the pivots of one candidate (frozen primary-test default)."""
HEIGHT_MIN_ATR: Final = Fraction("1.5")
"""W5-P03: ``1.5 A <= H``."""
HEIGHT_MAX_ATR: Final = Fraction(6)
"""W5-P03: h_max, ``H <= h_max x A`` (frozen primary-test default)."""
SPAN_MIN_BARS: Final = 20
"""W5-P03: L_min, the least span in bars from the first of the K pivots to t (frozen default)."""
TOUCH_TOL: Final = Fraction("0.25")
"""W5-P03: tol, the share of H within which a pivot touches its bound (frozen default)."""
TOUCHES_MIN: Final = 2
"""W5-P03: the least pivot lows near S and pivot highs near Rz."""
EFFICIENCY_MAX: Final = Fraction("0.35")
"""W5-P03: er_max, the largest Kaufman efficiency ratio of the span (frozen default)."""
BAND_ATR: Final = Fraction("0.25")
"""W5-P03: the range lasts while closes stay within [S - 0.25 A, Rz + 0.25 A]."""
ACCEPT_CLOSES: Final = 3
"""W5-P03: m_acc, the consecutive closes beyond a bound that are acceptance (frozen default)."""
EXPIRY_BARS: Final = 300
"""W5-P03: T_max, the bars without a pivot inside after which the range ends."""

_PERCENT: Final = 100
_MIN_CLOSES: Final = 2
_ID_LENGTH: Final = len(RANGE_PREFIX) + CONTENT_ID_CHARS
_EXACT: Final = Context(prec=200, traps=[InvalidOperation, Overflow, Inexact])
"""H = Rz - S of two validated prices (at most 40 digits, adjusted exponent within 30) is exact
in 200 digits; Inexact is trapped, so a result that would need rounding raises instead."""


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class RangePivotType(StrEnum):
    """A zig-zag pivot high or low."""

    HIGH = "HIGH"
    LOW = "LOW"


class RangeSide(StrEnum):
    """The bound an excursion is beyond."""

    ABOVE = "ABOVE"
    BELOW = "BELOW"


class ExcursionOutcome(StrEnum):
    """Where an excursion stands at the close it is reported at."""

    RUNNING = "RUNNING"
    """This close is beyond the bound and acceptance is not reached."""
    RETURNED = "RETURNED"
    """The excursion ended before acceptance: this close is no longer beyond its bound."""
    ACCEPTED = "ACCEPTED"
    """This close is the m_acc-th consecutive one beyond the bound: the range ends."""


class RangeEndReason(StrEnum):
    """Why an established range ended (W5-P03 "Frozen")."""

    ACCEPTED_ABOVE = "ACCEPTED_ABOVE"
    ACCEPTED_BELOW = "ACCEPTED_BELOW"
    EXPIRED = "EXPIRED"


# ---------------------------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------------------------


def _price(value: object, name: str) -> Decimal:
    if (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or value <= 0
        or len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ValueError(f"{name} must be a positive finite Decimal within the exchange bounds")
    return value


def _moment(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{name} must be a non-negative int")
    return value


def _parent(value: object) -> str | None:
    if value is None:
        return None
    if (
        not isinstance(value, str)
        or len(value) != _ID_LENGTH
        or not value.startswith(RANGE_PREFIX)
        or any(char not in CROCKFORD_ALPHABET for char in value[len(RANGE_PREFIX) :])
    ):
        raise ValueError("parent_range_id must be None or a range id (rng_ + 26 Crockford chars)")
    return value


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RangePivot:
    """One confirmed zig-zag pivot: its bar e (``pivot_open_ms``) with the extreme close
    ``close``, the confirm bar t, ``known_ms`` (the close of t), the price over (e0, t] and the
    A of t. Its identity is (``pivot_type``, ``pivot_open_ms``, ``confirm_open_ms``, ``price``).

    Raises (on construction):
        TypeError: ``pivot_type`` is not a ``RangePivotType``.
        ValueError: a price is not a positive finite Decimal, a HIGH price below its close or a
            LOW price above it, a time is not a non-negative int, the bar e does not open before
            the confirm bar or ``known_ms`` is before the confirm bar opens, or ``atr`` is not a
            positive Fraction.
    """

    pivot_type: RangePivotType
    price: Decimal
    close: Decimal
    pivot_open_ms: int
    confirm_open_ms: int
    known_ms: int
    atr: Fraction

    def __post_init__(self) -> None:
        """Refuse a pivot that the zig-zag could not have confirmed."""
        kind: object = self.pivot_type
        if not isinstance(kind, RangePivotType):
            raise TypeError("pivot_type must be a RangePivotType")
        price = _price(self.price, "price")
        close = _price(self.close, "close")
        if (price < close) if kind is RangePivotType.HIGH else (price > close):
            raise ValueError("a HIGH price is at or above its close, a LOW price at or below it")
        first = _moment(self.pivot_open_ms, "pivot_open_ms")
        confirm = _moment(self.confirm_open_ms, "confirm_open_ms")
        known = _moment(self.known_ms, "known_ms")
        if not first < confirm <= known:
            raise ValueError("a pivot is confirmed after its bar and known from its confirm bar")
        atr: object = self.atr
        if not isinstance(atr, Fraction) or atr <= 0:
            raise ValueError("atr must be a positive Fraction")


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeAssessment:
    """W5-P03's establishment test of one candidate (``assess_range``): S, Rz, H, the A it was
    judged with, the span in bars, the touch counts, the efficiency ratio (None for a span
    without movement), the W5P1-11 widths and one verdict per condition."""

    support: Decimal
    resistance: Decimal
    height: Decimal
    atr: Fraction
    span_bars: int
    lows_near: int
    highs_near: int
    efficiency: Fraction | None
    height_atr: Fraction
    height_pct: Fraction
    height_ok: bool
    span_ok: bool
    touches_ok: bool
    efficiency_ok: bool

    @property
    def established(self) -> bool:
        """True when every W5-P03 condition holds."""
        return self.height_ok and self.span_ok and self.touches_ok and self.efficiency_ok


@dataclass(frozen=True, slots=True, kw_only=True)
class TradingRange:
    """One established range; it exists from ``known_ms``, the close of the establishing bar,
    and never changes. ``pivots`` are its K pivots (oldest first)."""

    range_id: str
    symbol: str
    timeframe: Timeframe
    parent_range_id: str | None
    pivots: tuple[RangePivot, ...]
    established_open_ms: int
    known_ms: int
    assessment: RangeAssessment

    @property
    def support(self) -> Decimal:
        """S, frozen."""
        return self.assessment.support

    @property
    def resistance(self) -> Decimal:
        """Rz, frozen."""
        return self.assessment.resistance

    @property
    def height(self) -> Decimal:
        """H = Rz - S."""
        return self.assessment.height


@dataclass(frozen=True, slots=True, kw_only=True)
class Excursion:
    """Closes of an active range beyond one bound by more than 0.25 A: ``first_open_ms`` and
    ``last_open_ms`` are its first and latest such closes, ``closes`` their consecutive count and
    ``extreme_close`` the furthest of them; ``known_ms`` is the close of the bar reporting it."""

    range_id: str
    side: RangeSide
    first_open_ms: int
    last_open_ms: int
    closes: int
    extreme_close: Decimal
    outcome: ExcursionOutcome
    known_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeEnd:
    """The end of an established range at the bar ``ended_open_ms`` (known at ``known_ms``)."""

    range_id: str
    reason: RangeEndReason
    ended_open_ms: int
    known_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeStep:
    """What one bar did: ``consumed`` (it entered the run), ``reset`` (it ended a run that had
    consumed bars), the A it was judged with, the pivot it confirmed, the candidate it assessed,
    the range it established, the excursions it reported, the end it caused, the active range a
    reset dropped and the active range after it."""

    consumed: bool
    reset: bool
    atr: Fraction | None
    pivot: RangePivot | None
    candidate: RangeAssessment | None
    established: TradingRange | None
    excursions: tuple[Excursion, ...]
    ended: RangeEnd | None
    dropped: TradingRange | None
    active: TradingRange | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RangeReplay:
    """``trading_ranges``: everything in bar order, and the active range at the end."""

    pivots: tuple[RangePivot, ...]
    ranges: tuple[TradingRange, ...]
    excursions: tuple[Excursion, ...]
    ends: tuple[RangeEnd, ...]
    dropped: tuple[TradingRange, ...]
    active: TradingRange | None
    resets: int


# ---------------------------------------------------------------------------------------------
# The candidate and the id
# ---------------------------------------------------------------------------------------------


def assess_range(
    pivots: Sequence[RangePivot], closes: Sequence[Decimal], atr: Fraction
) -> RangeAssessment:
    """W5-P03's establishment test of one candidate, exact.

    ``pivots`` are the K pivots, oldest first; ``closes`` the closes of every bar from the bar of
    the first pivot through the candidate bar t (the span is ``len(closes) - 1`` bars); ``atr``
    is A_t.

    Raises:
        TypeError: an element of ``pivots`` is not a ``RangePivot`` or ``atr`` is not a Fraction.
        ValueError: not exactly ``PIVOTS_K`` pivots, no HIGH or no LOW among them, fewer than two
            closes, a close that is not a positive finite Decimal, or ``atr`` not above zero.
    """
    rows: Sequence[object] = pivots
    if not all(isinstance(row, RangePivot) for row in rows):
        raise TypeError("pivots must hold RangePivot values only")
    scale: object = atr
    if not isinstance(scale, Fraction):
        raise TypeError("atr must be a Fraction")
    if scale <= 0:
        raise ValueError("atr must be above zero")
    if len(pivots) != PIVOTS_K:
        raise ValueError(f"a candidate holds exactly {PIVOTS_K} pivots")
    lows = [pivot.price for pivot in pivots if pivot.pivot_type is RangePivotType.LOW]
    highs = [pivot.price for pivot in pivots if pivot.pivot_type is RangePivotType.HIGH]
    if not lows or not highs:
        raise ValueError("a candidate holds a pivot high and a pivot low")
    if len(closes) < _MIN_CLOSES:
        raise ValueError("the span holds at least two closes")
    values = [Fraction(_price(close, "close")) for close in closes]
    support, resistance = min(lows), max(highs)
    height = _EXACT.subtract(resistance, support)
    low, high, size = Fraction(support), Fraction(resistance), Fraction(height)
    reach = TOUCH_TOL * size
    lows_near = len([price for price in lows if Fraction(price) - low <= reach])
    highs_near = len([price for price in highs if high - Fraction(price) <= reach])
    path = sum((abs(later - earlier) for earlier, later in pairwise(values)), Fraction(0))
    efficiency = None if path == 0 else abs(values[-1] - values[0]) / path
    span = len(values) - 1
    return RangeAssessment(
        support=support,
        resistance=resistance,
        height=height,
        atr=scale,
        span_bars=span,
        lows_near=lows_near,
        highs_near=highs_near,
        efficiency=efficiency,
        height_atr=size / scale,
        height_pct=_PERCENT * size / low,
        height_ok=HEIGHT_MIN_ATR * scale <= size <= HEIGHT_MAX_ATR * scale,
        span_ok=span >= SPAN_MIN_BARS,
        touches_ok=lows_near >= TOUCHES_MIN and highs_near >= TOUCHES_MIN,
        efficiency_ok=efficiency is not None and efficiency <= EFFICIENCY_MAX,
    )


def range_id(
    symbol: str, timeframe: Timeframe, pivots: Sequence[RangePivot], established_open_ms: int
) -> str:
    """``rng_`` + the content id of the formula tag, the symbol, the timeframe, the identity of
    every pivot (oldest first) and the establishing bar's open time (W5P1-09); no parent.

    Raises:
        TypeError: ``timeframe`` is not a ``Timeframe`` or a pivot is not a ``RangePivot``.
        ValueError: ``symbol`` is empty or not text, or ``established_open_ms`` is not a
            non-negative int.
    """
    name: object = symbol
    frame: object = timeframe
    rows: Sequence[object] = pivots
    if not isinstance(name, str) or not name:
        raise ValueError("symbol must be non-empty text")
    if not isinstance(frame, Timeframe):
        raise TypeError("timeframe must be a Timeframe")
    if not all(isinstance(row, RangePivot) for row in rows):
        raise TypeError("pivots must hold RangePivot values only")
    return content_id(
        RANGE_PREFIX,
        {
            "formula": FORMULA_TAG,
            "symbol": name,
            "timeframe": frame.value,
            "pivots": [
                {
                    "type": pivot.pivot_type.value,
                    "pivot_open_ms": pivot.pivot_open_ms,
                    "confirm_open_ms": pivot.confirm_open_ms,
                    "price": pivot.price,
                }
                for pivot in pivots
            ],
            "established_open_ms": _moment(established_open_ms, "established_open_ms"),
        },
    )


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Bar:
    """One consumed bar: its run index, the candle and its exact prices; ``true_range`` is
    against the run's previous close (high - low on the run's first bar)."""

    index: int
    candle: Candle
    high: Fraction
    low: Fraction
    close: Fraction
    span: Fraction
    true_range: Fraction


@dataclass(frozen=True, slots=True)
class _Turn:
    """A confirmed pivot and the run index of its bar e."""

    pivot: RangePivot
    index: int


@dataclass(slots=True)
class _Outside:
    """The running excursion of the active range."""

    side: RangeSide
    first_open: int
    last_open: int
    closes: int
    extreme: Decimal


class _Phase(StrEnum):
    WARMING = "WARMING"
    SEEKING = "SEEKING"
    UP = "UP"
    DOWN = "DOWN"


def _wilder(window: Sequence[_Bar]) -> Fraction:
    """Wilder's ATR(14) of ``window`` (at least 14 bars, oldest first), exact: its first span is
    high - low, the others the true range. Integer arithmetic over one common denominator, so the
    150-step recurrence never normalises a Fraction."""
    spans = [window[0].span, *(bar.true_range for bar in window[1:])]
    scale = lcm(*(span.denominator for span in spans))
    whole = [span.numerator * (scale // span.denominator) for span in spans]
    numerator = sum(whole[:ATR_PERIOD])
    denominator = ATR_PERIOD
    for value in whole[ATR_PERIOD:]:
        numerator = numerator * (ATR_PERIOD - 1) + value * denominator
        denominator *= ATR_PERIOD
    return Fraction(numerator, denominator * scale)


def _report(active: TradingRange, run: _Outside, outcome: ExcursionOutcome, bar: _Bar) -> Excursion:
    return Excursion(
        range_id=active.range_id,
        side=run.side,
        first_open_ms=run.first_open,
        last_open_ms=run.last_open,
        closes=run.closes,
        extreme_close=run.extreme,
        outcome=outcome,
        known_ms=bar.candle.close_time_ms,
    )


class RangeEngine:
    """W5-P03 for one symbol on one setup timeframe, fed closed bars one at a time (see the
    module text). ``step`` takes the next bar and the parent range id current at it."""

    _symbol: str
    _timeframe: Timeframe
    _last_open: int | None
    _count: int
    _window: deque[_Bar]
    _trail: deque[_Bar]
    _phase: _Phase
    _origin: _Bar | None
    _extreme: _Bar | None
    _swing: list[_Bar]
    _turns: deque[_Turn]
    _active: TradingRange | None
    _anchor: int
    _outside: _Outside | None

    def __init__(self, *, symbol: str, timeframe: Timeframe) -> None:
        """Bind the symbol and the setup timeframe.

        Raises:
            TypeError: ``timeframe`` is not a ``Timeframe``.
            ValueError: ``symbol`` is empty or not text.
        """
        name: object = symbol
        frame: object = timeframe
        if not isinstance(name, str) or not name:
            raise ValueError("symbol must be non-empty text")
        if not isinstance(frame, Timeframe):
            raise TypeError("timeframe must be a Timeframe")
        self._symbol = name
        self._timeframe = frame
        self._last_open = None
        self._restart()

    @property
    def symbol(self) -> str:
        """The symbol of every consumed bar."""
        return self._symbol

    @property
    def timeframe(self) -> Timeframe:
        """The setup timeframe of every consumed bar."""
        return self._timeframe

    @property
    def active(self) -> TradingRange | None:
        """The established range that has not ended, or None."""
        return self._active

    @property
    def pivots(self) -> tuple[RangePivot, ...]:
        """The latest K (or fewer) pivots of the current run, oldest first."""
        return tuple(turn.pivot for turn in self._turns)

    def step(self, bar: Candle, *, parent_range_id: str | None = None) -> RangeStep:
        """Feed one bar; ``parent_range_id`` is the range of the next higher setup timeframe that
        is active at this bar (caller DATA), stored on a range this bar establishes.

        Raises:
            TypeError: ``bar`` is not a ``Candle``.
            ValueError: ``parent_range_id`` is neither None nor a range id.
        """
        candle: object = bar
        if not isinstance(candle, Candle):
            raise TypeError("bar must be a Candle")
        parent = _parent(parent_range_id)
        previous = self._last_open
        if not self._usable(candle):
            dropped = self._invalidate()
            return RangeStep(
                consumed=False,
                reset=previous is not None,
                atr=None,
                pivot=None,
                candidate=None,
                established=None,
                excursions=(),
                ended=None,
                dropped=dropped,
                active=None,
            )
        reset = (
            previous is not None and candle.open_time_ms != previous + self._timeframe.milliseconds
        )
        dropped = self._invalidate() if reset else None
        self._last_open = candle.open_time_ms
        return self._consume(candle, parent, reset=reset, dropped=dropped)

    def _usable(self, bar: Candle) -> bool:
        return (
            bar.symbol == self._symbol
            and bar.timeframe is self._timeframe
            and bar.kind is CandleKind.TRADE
            and bar.closed
            and bar.low > 0
        )

    def _restart(self) -> None:
        self._count = 0
        self._window = deque(maxlen=ATR_WINDOW_BARS)
        self._trail = deque()
        self._phase = _Phase.WARMING
        self._origin = None
        self._extreme = None
        self._swing = []
        self._turns = deque(maxlen=PIVOTS_K)
        self._active = None
        self._anchor = 0
        self._outside = None

    def _invalidate(self) -> TradingRange | None:
        dropped = self._active
        self._last_open = None
        self._restart()
        return dropped

    def _consume(
        self, candle: Candle, parent: str | None, *, reset: bool, dropped: TradingRange | None
    ) -> RangeStep:
        atr = None if len(self._window) < ATR_PERIOD else _wilder(tuple(self._window))
        bar = self._admit(candle)
        pivot = self._zigzag(bar, atr)
        candidate: RangeAssessment | None = None
        established: TradingRange | None = None
        if (
            self._active is None
            and pivot is not None
            and atr is not None
            and len(self._turns) == PIVOTS_K
        ):
            first = self._turns[0].index
            closes = [row.candle.close for row in self._trail if row.index >= first]
            candidate = assess_range(self.pivots, closes, atr)
            if candidate.established:
                established = self._establish(candidate, bar, parent)
        excursions: tuple[Excursion, ...] = ()
        ended: RangeEnd | None = None
        active = self._active
        if active is not None and atr is not None:
            excursions, ended = self._watch(active, bar, atr, pivot)
        return RangeStep(
            consumed=True,
            reset=reset,
            atr=atr,
            pivot=pivot,
            candidate=candidate,
            established=established,
            excursions=excursions,
            ended=ended,
            dropped=dropped,
            active=self._active,
        )

    def _admit(self, candle: Candle) -> _Bar:
        high, low, close = Fraction(candle.high), Fraction(candle.low), Fraction(candle.close)
        span = high - low
        true_range = span
        if self._window:
            before = self._window[-1].close
            true_range = max(high, before) - min(low, before)
        bar = _Bar(self._count, candle, high, low, close, span, true_range)
        self._count += 1
        self._window.append(bar)
        self._trail.append(bar)
        return bar

    # --- the zig-zag ----------------------------------------------------------------------------

    def _zigzag(self, bar: _Bar, atr: Fraction | None) -> RangePivot | None:
        if atr is None:
            return None
        if self._phase is _Phase.WARMING:
            self._phase = _Phase.SEEKING
            self._origin = bar
            self._trim()
            return None
        self._swing.append(bar)
        reach = K_SET * atr
        extreme = self._extreme
        if self._phase is _Phase.SEEKING or extreme is None:
            self._seek(bar, reach)
            return None
        up = self._phase is _Phase.UP
        if (bar.close >= extreme.close) if up else (bar.close <= extreme.close):
            self._extreme = bar
            return None
        pullback = extreme.close - bar.close if up else bar.close - extreme.close
        if reach == 0 or pullback < reach:
            return None
        return self._confirm(bar, extreme, atr)

    def _seek(self, bar: _Bar, reach: Fraction) -> None:
        origin = self._origin
        if origin is None or reach == 0:
            return
        if bar.close - origin.close >= reach:
            self._phase = _Phase.UP
        elif origin.close - bar.close >= reach:
            self._phase = _Phase.DOWN
        else:
            return
        self._extreme = bar

    def _confirm(self, bar: _Bar, extreme: _Bar, atr: Fraction) -> RangePivot:
        up = self._phase is _Phase.UP
        if up:
            price = max(row.candle.high for row in self._swing)
        else:
            price = min(row.candle.low for row in self._swing)
        pivot = RangePivot(
            pivot_type=RangePivotType.HIGH if up else RangePivotType.LOW,
            price=price,
            close=extreme.candle.close,
            pivot_open_ms=extreme.candle.open_time_ms,
            confirm_open_ms=bar.candle.open_time_ms,
            known_ms=bar.candle.close_time_ms,
            atr=atr,
        )
        self._turns.append(_Turn(pivot, extreme.index))
        self._swing = [row for row in self._swing if row.index > extreme.index]
        self._phase = _Phase.DOWN if up else _Phase.UP
        self._extreme = bar
        self._trim()
        return pivot

    def _trim(self) -> None:
        """Keep the bars from the first pivot that a future candidate can start at."""
        if self._turns:
            first = self._turns[0].index
        elif self._origin is not None:
            first = self._origin.index
        else:
            return
        while self._trail and self._trail[0].index < first:
            self._trail.popleft()

    # --- the range ------------------------------------------------------------------------------

    def _establish(
        self, assessment: RangeAssessment, bar: _Bar, parent: str | None
    ) -> TradingRange:
        pivots = self.pivots
        record = TradingRange(
            range_id=range_id(self._symbol, self._timeframe, pivots, bar.candle.open_time_ms),
            symbol=self._symbol,
            timeframe=self._timeframe,
            parent_range_id=parent,
            pivots=pivots,
            established_open_ms=bar.candle.open_time_ms,
            known_ms=bar.candle.close_time_ms,
            assessment=assessment,
        )
        self._active = record
        self._anchor = bar.index
        self._outside = None
        return record

    def _watch(
        self, active: TradingRange, bar: _Bar, atr: Fraction, pivot: RangePivot | None
    ) -> tuple[tuple[Excursion, ...], RangeEnd | None]:
        margin = BAND_ATR * atr
        upper = Fraction(active.resistance) + margin
        lower = Fraction(active.support) - margin
        reports, accepted = self._band(active, bar, upper, lower)
        if accepted is not None:
            reason = (
                RangeEndReason.ACCEPTED_ABOVE
                if accepted is RangeSide.ABOVE
                else RangeEndReason.ACCEPTED_BELOW
            )
            return reports, self._end(active, reason, bar)
        if pivot is not None and lower <= Fraction(pivot.price) <= upper:
            self._anchor = bar.index
        if bar.index - self._anchor >= EXPIRY_BARS:
            return reports, self._end(active, RangeEndReason.EXPIRED, bar)
        return reports, None

    def _band(
        self, active: TradingRange, bar: _Bar, upper: Fraction, lower: Fraction
    ) -> tuple[tuple[Excursion, ...], RangeSide | None]:
        """Judge the close against the band: the excursion reports and the accepted side."""
        side: RangeSide | None = None
        if bar.close > upper:
            side = RangeSide.ABOVE
        elif bar.close < lower:
            side = RangeSide.BELOW
        reports: list[Excursion] = []
        run = self._outside
        if run is not None and run.side is not side:
            reports.append(_report(active, run, ExcursionOutcome.RETURNED, bar))
            run = None
        if side is None:
            self._outside = None
            return tuple(reports), None
        close = bar.candle.close
        if run is None:
            run = _Outside(side, bar.candle.open_time_ms, bar.candle.open_time_ms, 0, close)
        run.closes += 1
        run.last_open = bar.candle.open_time_ms
        run.extreme = (
            max(run.extreme, close) if side is RangeSide.ABOVE else min(run.extreme, close)
        )
        if run.closes >= ACCEPT_CLOSES:
            reports.append(_report(active, run, ExcursionOutcome.ACCEPTED, bar))
            self._outside = None
            return tuple(reports), side
        reports.append(_report(active, run, ExcursionOutcome.RUNNING, bar))
        self._outside = run
        return tuple(reports), None

    def _end(self, active: TradingRange, reason: RangeEndReason, bar: _Bar) -> RangeEnd:
        self._active = None
        self._outside = None
        return RangeEnd(
            range_id=active.range_id,
            reason=reason,
            ended_open_ms=bar.candle.open_time_ms,
            known_ms=bar.candle.close_time_ms,
        )


def trading_ranges(
    bars: Iterable[Candle],
    *,
    symbol: str,
    timeframe: Timeframe,
    parents: Mapping[int, str] | None = None,
) -> RangeReplay:
    """Replay ``bars`` through a fresh ``RangeEngine``; ``parents`` maps a bar's open time to the
    parent range id active at it (a missing bar has none).

    Raises:
        TypeError: an element of ``bars`` is not a ``Candle`` (see also ``RangeEngine``).
        ValueError: see ``RangeEngine`` and ``RangeEngine.step``.
    """
    engine = RangeEngine(symbol=symbol, timeframe=timeframe)
    pivots: list[RangePivot] = []
    ranges: list[TradingRange] = []
    excursions: list[Excursion] = []
    ends: list[RangeEnd] = []
    dropped: list[TradingRange] = []
    resets = 0
    for bar in bars:
        candle: object = bar
        if not isinstance(candle, Candle):
            raise TypeError("bars must hold Candle values only")
        parent = None if parents is None else parents.get(candle.open_time_ms)
        step = engine.step(candle, parent_range_id=parent)
        resets += 1 if step.reset else 0
        pivots.extend(() if step.pivot is None else (step.pivot,))
        ranges.extend(() if step.established is None else (step.established,))
        excursions.extend(step.excursions)
        ends.extend(() if step.ended is None else (step.ended,))
        dropped.extend(() if step.dropped is None else (step.dropped,))
    return RangeReplay(
        pivots=tuple(pivots),
        ranges=tuple(ranges),
        excursions=tuple(excursions),
        ends=tuple(ends),
        dropped=tuple(dropped),
        active=engine.active,
        resets=resets,
    )
