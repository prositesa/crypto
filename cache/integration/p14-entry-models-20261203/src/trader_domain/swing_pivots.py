"""Causal swing pivots: the one swing primitive (B4-R01 = WYK-F01 = B8-R01), the B4-R05 trend
state with its degree alignment, and the WYK-F01 per-swing measures (L0).

"Where are the confirmed swing highs and lows of this series, which way do they step, and how
strong is each swing?" A pivot exists only from the closed bar that confirms it: it is published
at that bar, stamped with it and never revised (B4-R01 "Use", WYK-F01 "Timestamps", B8-R01); so is
the measure record of the swing it ends. Exact ``Decimal`` (``Fraction`` for the exact quotients);
DATA features with zero weight until calibrated (PLAN REQ-10-25), never a gate here.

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
    earlier bar, so several pivots can be confirmed at one bar, in time order. Such a pivot is
    confirmed at ``t``, the first bar at which its leg exists, even when a bar between its low and
    ``t`` would already have passed with that bar's own ATR: the leg did not exist yet.
  - The initial direction: a run starts with no direction and two candidates, the earliest highest
    high and the earliest lowest low since its first bar (warm-up bars included). The first
    candidate that passes its test opens the first leg. When both pass at one bar and lie on two
    different bars, the one on the earlier bar is taken and the other follows at that bar by the
    turn above. When both lie on ONE bar, the HIGH is taken and that bar's low is dropped: the next
    leg starts after the pivot bar, so only a later low can follow. A candidate on the run's FIRST
    bar turns the engine as if confirmed but is never published: its left side is unknown (the
    reason W5-P01 discards its first wave).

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
  at its confirm bar or a later one. The record is validated on construction against what an
  engine can publish (prices within the ``Candle`` bounds, signed for PREMIUM only; a positive ATR
  of at most 34 digits within the reach of its engine: an adjusted exponent from -71 to 31 for a
  zigzag, from the reading's least one to 31 for a fractal, derived in ``SwingPivot``; a
  prominence of None or at least zero; bar open times with run < pivot < confirm), so a
  fabricated record is refused where it is built, never inside ``trend_state`` or
  ``swing_measures`` (a price beyond the bounds, or a zigzag ATR below 1E-71 as the origin of a
  swing, would make their exact context raise there).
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
  missing component is never imputed (PLAN OP7 ranking), not even as 0. The three readings are of
  one primitive: zigzag rungs (a FRACTAL spec has no rung) of one confirm price (an EXTREME and a
  CLOSE reading are of different primitives); anything else is refused.
* WYK-F01 per-swing measures (``swing_measures``). The swings are those of a ZIGZAG_ATR spec
  (WYK-F01 "Zigzag"): within a run its published pivots ``X_0, X_1, ...`` alternate, and swing
  ``s >= 1`` runs from its origin ``X_{s-1}`` to ``X_s``; ``X_0`` ends no swing (its origin is not
  published). Every swing is read as an impulse of its own direction: an up swing (ending at a
  HIGH) by the card's uptrend formulas, a down swing by their mirror (the prices negated; ``sig``
  is +1 for an up swing, -1 for a down swing). ``i - 1`` and ``i - 2`` name the swings of the same
  direction two and four pivots back.

  - ``Len = |X_s - X_{s-1}| / A``, with ``A`` the ATR published with the origin ``X_{s-1}`` (at
    its confirmation: the first reading at which the swing's start is known; the ATR of the
    origin's own bar may not exist yet, a warm-up pivot). ``Dur`` = the bars of the timeframe from
    the origin's bar to ``X_s``'s bar; ``Spd = Len / Dur``. Both quotients are published rounded
    half-even to 1E-9; every comparison below uses the exact quotient.
  - ``L = sig (X_s - X_{s-1})`` (the projection from the origin), ``D = sig (X_s - X_{s-2})``,
    ``G = sig (X_{s-1} - X_{s-3})``, and the pull-back ``P_{i-1} = sig (X_{s-2} - X_{s-1})``: the
    depth after the previous same-direction extreme, the latest depth complete at this
    confirmation. The card's ``P_i = sig (X_s - X_{s+1})`` is complete only when the next pivot
    confirms: it is the next swing's projection and is published with that swing, never here.
  - ``S`` in -4..+4: +1, -1 or 0 (a tie) for each of ``L > L_{i-1}``, ``D > D_{i-1}``,
    ``Spd > Spd_{i-1}`` and the causal depth term ``P_{i-1} < P_{i-2}`` (the card's
    ``P_i < P_{i-1}`` read on the latest two complete depths). None until all four exist (from
    ``s = 4``): a missing term is never imputed.
  - SOT (shortening of thrust): ``D < D_{i-1} < D_{i-2}`` over three consecutive same-direction
    swings; None until ``D_{i-2}`` exists (from ``s = 6``).
  - The trend label (WYK-F01, no tolerance; distinct from the B4-R05 state): from the last two
    highs and the last two lows of the run through ``X_s``, UP for a higher high and a higher low,
    DOWN for a lower high and a lower low, otherwise SIDEWAYS (an equal high or low included); None
    with fewer than two of either.
  - A measure reads ``X_0 .. X_s`` only, exists from ``X_s``'s confirm bar (``readable_at``) and
    is never revised. A pivot of another run restarts the history (a continuity reset): that run's
    first pivot again ends no swing.

Not here, with the reason:

* Mode C, the percent reversal (B4-R01, p.499): its "p fixed or c x sigma" is not pinned.
* The B4-R05 two-series confirmation: it needs the B4-R02 BREAK_UP grammar and its filter grid,
  which is E13 grammar.
* The WYK-F01 out-of-sample test (do S and SOT predict the sign and ATR length of the next
  same-direction swing better than the base rate and the two nulls?): Phase 12 (the Lab), a study
  over many series, not an L0 reading.
* Any use as a gate or a direction filter, of a pivot, a state, A or a measure: Strategy Lab
  (B4-R05 "as a gate, LAB"); every reading here is DATA with zero weight.
* Measures over FRACTAL pivots: they need not alternate (two highs can follow each other, one bar
  can be both), so they segment no swings; ``swing_measures`` refuses a FRACTAL spec.

Owner document: .cache/p10-design/PLAN.md (Phases 10-11) task OP7 (REQ-10-25: the ADOPT knowledge
    cards B4-R01 = WYK-F01 and B4-R05 are DATA features with zero weight until calibrated; a
    leakage canary on every feature); .cache/knowledge/BATCH-4.md B4-R01, B4-R05 and the merge
    note (one swing primitive, with confirm_price and the degree ladder as declared options);
    BATCH-7.md WYK-F01 (its per-swing measures, lines 672-686); BATCH-8.md B8-R01 (merged into
    it); CANON.md SS-01.
Filled in: Phase 10 (task OP7-C, knowledge part 2), 2026-11-12; the WYK-F01 measures in part 4
    (round 4), 2026-11-13. Decisions taken here (the cards leave them open): the tie rule of Mode A
    (the earliest bar), the turn seed and the same-bar turns, the initial direction and the
    unpublished first-bar candidate, the warm-up for both modes, the prominence against the
    previous published opposite pivot with the ATR at confirmation and its 1E-9 rounding, the run
    rule, and an UNKNOWN degree making A unknown. For the measures: the ATR of the swing start
    read as the ATR published with the origin, the down swing as the mirror, ``G`` from the two
    origins, the causal depth term, None for an S or SOT whose terms are not all in the run, the
    1E-9 rounding of Len and Spd, and the zigzag swings only. The ATR exponent reach of a
    ``SwingPivot`` in round 5 (r4b review MINOR 1), 2026-11-13.

Pure L0: no I/O, no clock, no randomness, no float.
"""

from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, Inexact, InvalidOperation, Overflow
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.market_models import MAX_INT64

FORMULA_TAG: Final = "swing_pivots.1"
"""The version of the pivot and B4-R05 formulas: a change of one of their rules or defaults below
moves it (the measures have their own ``MEASURE_TAG``)."""
MEASURE_TAG: Final = "swing_measures.1"
"""The version of the WYK-F01 per-swing measure formulas: a change of one of them moves it."""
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
MEASURE_PLACES: Final = 9
"""Len and Spd are published rounded half-even to 1E-9 (our reading, as the prominence)."""

_ATR: Final = Context(prec=50, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow])
_ATR_RESULT: Final = Context(prec=34, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation])
_EXACT: Final = Context(
    prec=200, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, Overflow, Inexact]
)
"""Comparisons, the tolerance and the prominence distance: exact for any two ``Candle`` prices
(at most 40 digits, adjusted exponent within +-30) and a 34-digit ATR; so is the 1E-9 scaling
of Len and Spd (at most 112 digits over an origin ATR within the zigzag reach, see
``SwingPivot``); a rounding would raise."""
_ATR_TOP: Final = DECIMAL_MAX_EXPONENT + 1
"""The largest adjusted exponent of a published ATR (31), for every spec: see ``SwingPivot``."""
_ZIGZAG_ATR_FLOOR: Final = -(DECIMAL_MAX_EXPONENT + DECIMAL_MAX_DIGITS + 1)
"""The least adjusted exponent of a published zigzag ATR (-71): see ``SwingPivot``."""
_FRACTAL_ATR_FLOOR: Final = _ATR_RESULT.Etiny()
"""The least adjusted exponent of a positive 34-digit reading (-1000032 in the default exponent
range): the floor of a fractal ATR, see ``SwingPivot``."""
_ATR_SIZE: Final = Decimal(ATR_BARS)
_ATR_KEEP: Final = Decimal(ATR_BARS - 1)
_PAIR: Final = 2
_PROMINENCE_SCALE: Final = 10**PROMINENCE_PLACES
_MEASURE_SCALE: Final = 10**MEASURE_PLACES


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


class SwingTrend(StrEnum):
    """The WYK-F01 trend label (no tolerance); distinct from the B4-R05 ``TrendState``."""

    UP = "UP"
    DOWN = "DOWN"
    SIDEWAYS = "SIDEWAYS"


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
    """One published pivot (see the module text); built by ``SwingEngine``, never revised.

    Validated on construction against what an engine can publish, so ``trend_state`` and
    ``swing_measures`` never meet a value their exact context cannot hold: the price within the
    ``Candle`` bounds (40 digits, an adjusted exponent within +-30, negative for PREMIUM only), a
    positive finite ATR of at most 34 digits (the reading's precision) within the reach below, a
    prominence of None or a finite value of at least zero, and the run, pivot and confirm bars as
    bar open times of the timeframe in that strict order (a pivot on the run's first bar is never
    published, and no bar confirms itself).

    The ATR reach, as an adjusted exponent (``Decimal.adjusted``):

    * At most 31 (``DECIMAL_MAX_EXPONENT + 1``) for every spec. A true range is a distance between
      two ``Candle`` prices, each below 1E+31 in magnitude, so it is below 2E+31, and the ATR is a
      mean of true ranges.
    * At least -71 (``-(DECIMAL_MAX_EXPONENT + DECIMAL_MAX_DIGITS + 1)``) for a zigzag spec. A
      ``Candle`` price has at most 40 digits under an adjusted exponent of at least -30, so it is
      a multiple of 1E-69. At the confirm bar t, take the leg that passes without a turn at t
      (the open leg or an opening candidate; the pivots that the turns at t add carry the same
      ATR_t): it came back ``D_t >= k x ATR_t > 0``, a difference of two prices, so
      ``D_t >= 1E-69``. Wilder's step ``13 ATR_{t-1} = 14 ATR_t - TR_t`` gives
      ``TR_t <= 14 ATR_t`` (likewise ``TR_{t-1} <= 14 ATR_{t-1}``), and a bar moves the confirm
      price down by at most its true range, so ``D_t <= D_{t-1} + TR_t``. Four cases cover t:
      the leg was tested at t - 1 and failed, so
      ``D_t < k ATR_{t-1} + TR_t = (14 k ATR_t + (13 - k) TR_t) / 13 <= 14 ATR_t`` (k <= 6); its
      extreme is on t - 1 (no test there), so
      ``D_t <= TR_{t-1} + TR_t <= (196 ATR_t - TR_t) / 13 <= (196 / 13) ATR_t``; t is the run's
      first bar with an ATR, so D_t is at most the sum of the 14 true ranges, ``14 ATR_t``; or
      the ATR at t - 1 was zero (no test), so the bars were flat since the run started or since
      the ATR fell far below 1E-69 and underflowed, ``D_{t-1} = 0`` and
      ``D_t <= TR_t <= 14 ATR_t``. Hence ``ATR_t >= (13 / 196) D_t > 6.6E-71``: an adjusted
      exponent of at least -71 (the 50- and 34-digit roundings move these by less than 1E-32
      relatively). An engine reaches it: ``test_swing_pivots`` publishes 13/196 x 1E-69.
    * At least the reading's own least exponent for a fractal spec (``_ATR_RESULT.Etiny()``,
      -1000032): a flat run after the pivot bar decays the ATR by 13/14 a bar, so a fractal with
      a large N has no tighter floor. Its pivots are read by ``trend_state`` only.

    Downstream, every value stays exact: the tolerance ``0.25 x ATR`` of ``trend_state`` has at
    most 36 digits, above the least exponent of ``_EXACT``; ``swing_measures`` reads zigzag
    pivots only, where ``|X_s - X_{s-1}| < 2E+31`` over an origin ATR of at least 1E-71 makes Len
    below 2E+102, so ``Len x 1E9`` rounds to an integer of at most 112 digits that
    ``_nine_places`` scales within the 200 digits of ``_EXACT``; ``Spd = Len / Dur`` with
    ``Dur >= 1`` is no larger. Below the floor it would not be: an origin ATR of 3E-300 makes
    ``_nine_places`` raise ``decimal.Inexact`` (r4b review MINOR 1).

    Raises (on construction):
        ValueError: a field outside those bounds or not of its type.
    """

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

    def __post_init__(self) -> None:
        """Refuse a record no ``SwingEngine`` could publish."""
        fault = _pivot_fault(self)
        if fault is not None:
            raise ValueError(f"a SwingPivot needs {fault}")

    def readable_at(self, open_ms: int) -> bool:
        """True for a reader at the closed bar opening at ``open_ms``: its confirm bar or later."""
        return open_ms >= self.confirm_open_ms


def _bounded_price(value: object, *, signed: bool) -> bool:
    """True for a finite ``Decimal`` within the ``Candle`` bounds, negative only when ``signed``."""
    return (
        isinstance(value, Decimal)
        and value.is_finite()
        and len(value.as_tuple().digits) <= DECIMAL_MAX_DIGITS
        and abs(value.adjusted()) <= DECIMAL_MAX_EXPONENT
        and (signed or value >= 0)
    )


def _bar_time(value: object, timeframe: Timeframe) -> bool:
    """True for an int open time from 0 to ``MAX_INT64`` on a bucket boundary of ``timeframe``."""
    return type(value) is int and 0 <= value <= MAX_INT64 and value % timeframe.milliseconds == 0


def _atr_in_reach(atr: object, mode: PivotMode) -> bool:
    """True for a positive finite ``Decimal`` of at most 34 digits whose adjusted exponent lies in
    the reach of an engine of ``mode``: -71 (a zigzag) or the reading's least (a fractal) to 31."""
    if not (
        isinstance(atr, Decimal)
        and atr.is_finite()
        and atr > 0
        and len(atr.as_tuple().digits) <= _ATR_RESULT.prec
    ):
        return False
    floor = _ZIGZAG_ATR_FLOOR if mode is PivotMode.ZIGZAG_ATR else _FRACTAL_ATR_FLOOR
    return floor <= atr.adjusted() <= _ATR_TOP


def _pivot_fault(pivot: SwingPivot) -> str | None:
    """What ``pivot`` lacks to be a record an engine could publish, or None."""
    pivot_type: object = pivot.pivot_type
    spec: object = pivot.spec
    timeframe: object = pivot.timeframe
    kind: object = pivot.kind
    symbol: object = pivot.symbol
    atr: object = pivot.atr
    prominence: object = pivot.prominence
    if not (
        isinstance(pivot_type, PivotType)
        and isinstance(spec, SwingSpec)
        and isinstance(timeframe, Timeframe)
        and isinstance(kind, CandleKind)
        and type(symbol) is str
        and len(symbol) > 0
    ):
        return "a pivot type, a spec, a timeframe, a candle kind and a symbol"
    if not _bounded_price(pivot.price, signed=kind is CandleKind.PREMIUM):
        return "a finite Decimal price within the Candle bounds"
    if not _atr_in_reach(atr, pivot.spec.mode):
        return "a positive finite Decimal ATR of at most 34 digits within its engine's reach"
    if prominence is not None and not (
        isinstance(prominence, Decimal) and prominence.is_finite() and prominence >= 0
    ):
        return "a prominence of None or a finite Decimal of at least zero"
    times = (pivot.run_open_ms, pivot.pivot_open_ms, pivot.confirm_open_ms)
    if not all(_bar_time(value, timeframe) for value in times) or not (
        pivot.run_open_ms < pivot.pivot_open_ms < pivot.confirm_open_ms
    ):
        return "the run, pivot and confirm bars as bar open times, in that strict order"
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class TrendReading:
    """A B4-R05 trend state of one spec; ``tol`` is None when it is UNKNOWN."""

    state: TrendState
    spec: SwingSpec
    tol: Decimal | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SwingMeasure:
    """The WYK-F01 measures of one confirmed swing (see the module text); built by
    ``swing_measures``, readable from the confirm bar of ``pivot``, never revised.

    ``origin`` is ``X_{s-1}`` and ``pivot`` is ``X_s``: an up swing ends at a HIGH. ``length``
    (Len) and ``speed`` (Spd) are rounded half-even to 1E-9; ``duration`` (Dur) is in bars of the
    timeframe; ``projection`` (L), ``thrust`` (D), ``pullback`` (``P_{i-1}``, the depth complete
    at this confirmation) and ``origin_step`` (G) are exact price differences read in the swing's
    direction; ``strength`` is S, ``sot`` the shortening of thrust and ``trend`` the WYK-F01
    label. None marks a value whose pivots or terms are not in the run yet.
    """

    pivot: SwingPivot
    origin: SwingPivot
    length: Decimal
    duration: int
    speed: Decimal
    projection: Decimal
    thrust: Decimal | None
    pullback: Decimal | None
    origin_step: Decimal | None
    strength: int | None
    sot: bool | None
    trend: SwingTrend | None

    def readable_at(self, open_ms: int) -> bool:
        """True for a reader at the closed bar opening at ``open_ms``: the confirm bar of
        ``pivot`` or later."""
        return self.pivot.readable_at(open_ms)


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
    """``distance / atr`` rounded half-even to 1E-9, by exact integer division.

    A fractal's ATR may be far smaller than a zigzag's. With a price distance below 2E+31
    and a positive reading of at least 1E-1000032, the rounded scaled integer can have up to
    1,000,073 digits. It is bounded by the input contexts, not by ``_EXACT.prec``. Build the
    result from its coefficient and fixed exponent: ``scaleb`` would round a large coefficient
    in that context (or raise ``Inexact``) after the integer division already rounded it.
    """
    top, bottom = distance.as_integer_ratio()
    atr_top, atr_bottom = atr.as_integer_ratio()
    numerator = top * atr_bottom * _PROMINENCE_SCALE
    denominator = bottom * atr_top
    whole, rest = divmod(numerator, denominator)
    if 2 * rest > denominator or (2 * rest == denominator and whole % 2 == 1):
        whole += 1
    coefficient = Decimal(whole).as_tuple()
    return Decimal((coefficient.sign, coefficient.digits, -PROMINENCE_PLACES))


# ---------------------------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------------------------


class SwingEngine:
    """The pivots of one spec over a stream of bars (see the module text).

    ``push`` takes the next bar and returns the pivots it confirms, in time order; ``trend`` is the
    B4-R05 state of the current run; ``atr`` is the ATR at the close of the newest bar (None in a
    warm-up and after a re-initialisation). Memory: the last two published highs and lows, the
    last 2N + 1 bars (FRACTAL), and the bars after each running extreme (ZIGZAG_ATR). Those can
    be every bar of the run while no pivot is confirmed: both opening candidates keep theirs until
    the first pivot, a leg keeps its own until it pulls back k x ATR (a long tight range on a
    high rung), and a run whose ATR stays zero (a flat price) never confirms one. A
    re-initialisation drops all of it.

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

    The three readings are of one primitive: zigzag rungs (another mode has no rung, so the rung
    check refuses it) of one confirm price (EXTREME and CLOSE readings are different primitives).

    Raises:
        TypeError: a reading is not a ``TrendReading``.
        ValueError: the readings are not of the MINOR, INTERMEDIATE and MAJOR zigzag rungs, in
            that order, or not of one confirm price.
    """
    readings: tuple[object, ...] = (minor, intermediate, major)
    checked = [row for row in readings if isinstance(row, TrendReading)]
    if len(checked) != len(readings):
        raise TypeError("alignment takes three TrendReading values")
    if tuple(row.spec.degree for row in checked) != LADDER:
        raise ValueError("the readings must be the MINOR, INTERMEDIATE and MAJOR rungs, in order")
    if len({row.spec.confirm_price for row in checked}) != 1:
        raise ValueError("the readings must share one confirm price: one primitive")
    if any(row.state is TrendState.UNKNOWN for row in checked):
        return None
    return sum(_SIGN[row.state] for row in checked)


# ---------------------------------------------------------------------------------------------
# WYK-F01: the per-swing measures
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Swing:
    """The exact readings of one swing that its record and the later comparisons use."""

    projection: Decimal
    thrust: Decimal | None
    pullback: Decimal | None
    origin_step: Decimal | None
    length: Fraction
    duration: int
    speed: Fraction


def _toward(end: SwingPivot, step: Decimal) -> Decimal:
    """``step`` read in the direction of the swing ending at ``end``: as it is for an up swing
    (``end`` is a HIGH), negated for a down swing (the mirror)."""
    return step if end.pivot_type is PivotType.HIGH else _EXACT.minus(step)


def _rise(run: Sequence[SwingPivot], end: int, later: int, earlier: int) -> Decimal | None:
    """``sig x (X_{end-later} - X_{end-earlier})`` for the swing ending at ``run[end]``; None when
    either pivot would be before the run's first published one. Reads no pivot after ``end``."""
    if max(later, earlier) > end:
        return None
    step = _EXACT.subtract(run[end - later].price, run[end - earlier].price)
    return _toward(run[end], step)


def _swing(run: Sequence[SwingPivot], end: int) -> _Swing:
    """The swing from ``run[end - 1]`` to ``run[end]`` (``end >= 1``), from ``run[:end + 1]``."""
    pivot, origin = run[end], run[end - 1]
    move = _EXACT.subtract(pivot.price, origin.price)
    length = Fraction(_EXACT.abs(move)) / Fraction(origin.atr)
    duration = (pivot.pivot_open_ms - origin.pivot_open_ms) // pivot.timeframe.milliseconds
    return _Swing(
        projection=_toward(pivot, move),
        thrust=_rise(run, end, 0, 2),
        pullback=_rise(run, end, 2, 1),
        origin_step=_rise(run, end, 1, 3),
        length=length,
        duration=duration,
        speed=length / duration,
    )


def _before(run: Sequence[SwingPivot], end: int, swings: int) -> _Swing | None:
    """The swing ``swings`` same-direction swings before the one ending at ``run[end]``; None when
    the run does not hold it."""
    earlier = end - _PAIR * swings
    return _swing(run, earlier) if earlier >= 1 else None


def _order[T: (Decimal, Fraction)](left: T, right: T) -> int:
    """+1 when ``left`` is strictly greater, -1 when strictly smaller, 0 for a tie."""
    if left > right:
        return 1
    if left < right:
        return -1
    return 0


def _strength(current: _Swing, previous: _Swing | None) -> int | None:
    """S: the four comparisons with the previous same-direction swing; the depth term compares
    the latest two complete depths (``P_{i-1} < P_{i-2}``). None while a term is missing."""
    if (
        previous is None
        or current.thrust is None
        or previous.thrust is None
        or current.pullback is None
        or previous.pullback is None
    ):
        return None
    return (
        _order(current.projection, previous.projection)
        + _order(current.thrust, previous.thrust)
        + _order(current.speed, previous.speed)
        + _order(previous.pullback, current.pullback)
    )


def _shortening(current: _Swing, previous: _Swing | None, earlier: _Swing | None) -> bool | None:
    """SOT: ``D < D_{i-1} < D_{i-2}``; None while one of the three thrusts is missing."""
    if (
        previous is None
        or earlier is None
        or current.thrust is None
        or previous.thrust is None
        or earlier.thrust is None
    ):
        return None
    return current.thrust < previous.thrust < earlier.thrust


def _label(run: Sequence[SwingPivot], end: int) -> SwingTrend | None:
    """The WYK-F01 trend label at the confirmation of ``run[end]``: its last two highs and lows
    (the pivots alternate, so they are among its last four); None with fewer than two of either."""
    recent = run[max(0, end + 1 - _PAIR * _PAIR) : end + 1]
    highs = [row.price for row in recent if row.pivot_type is PivotType.HIGH]
    lows = [row.price for row in recent if row.pivot_type is PivotType.LOW]
    if len(highs) < _PAIR or len(lows) < _PAIR:
        return None
    if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
        return SwingTrend.UP
    if highs[-1] < highs[-2] and lows[-1] < lows[-2]:
        return SwingTrend.DOWN
    return SwingTrend.SIDEWAYS


def _nine_places(value: Fraction) -> Decimal:
    """``value`` rounded half-even to 1E-9 (``round`` of a Fraction rounds half to even)."""
    return Decimal(round(value * _MEASURE_SCALE)).scaleb(-MEASURE_PLACES, _EXACT)


def _measure(run: Sequence[SwingPivot], end: int) -> SwingMeasure:
    """The record of the swing ending at ``run[end]`` (``end >= 1``), from ``run[:end + 1]``."""
    current = _swing(run, end)
    previous = _before(run, end, 1)
    earlier = _before(run, end, 2)
    return SwingMeasure(
        pivot=run[end],
        origin=run[end - 1],
        length=_nine_places(current.length),
        duration=current.duration,
        speed=_nine_places(current.speed),
        projection=current.projection,
        thrust=current.thrust,
        pullback=current.pullback,
        origin_step=current.origin_step,
        strength=_strength(current, previous),
        sot=_shortening(current, previous, earlier),
        trend=_label(run, end),
    )


def _series(pivot: SwingPivot) -> tuple[str, Timeframe, CandleKind]:
    return (pivot.symbol, pivot.timeframe, pivot.kind)


def _runs(rows: Sequence[SwingPivot]) -> list[tuple[SwingPivot, ...]]:
    """``rows`` split at each change of run, each run checked: its pivots contiguous, in their
    published order (no earlier confirm bar, a strictly later pivot bar) and alternating."""
    runs: list[list[SwingPivot]] = []
    for row in rows:
        if runs and runs[-1][-1].run_open_ms == row.run_open_ms:
            runs[-1].append(row)
        else:
            runs.append([row])
    if len({run[0].run_open_ms for run in runs}) != len(runs):
        raise ValueError("the pivots of each run must be contiguous")
    for run in runs:
        if any(
            later.confirm_open_ms < earlier.confirm_open_ms
            or later.pivot_open_ms <= earlier.pivot_open_ms
            or later.pivot_type is earlier.pivot_type
            for earlier, later in pairwise(run)
        ):
            raise ValueError("the pivots of a run must be in their published order and alternate")
    return [tuple(run) for run in runs]


def swing_measures(pivots: Iterable[SwingPivot], spec: SwingSpec) -> tuple[SwingMeasure, ...]:
    """The WYK-F01 measures of every swing of ``pivots`` (see the module text), in order.

    ``pivots`` are what ``SwingEngine(spec)`` published for ONE series, in their published order;
    they may span several runs, and each run starts a new history (its first pivot ends no swing).
    A record reads only its own run's pivots up to its end pivot, so a caller at a bar reads the
    records with ``readable_at`` of that bar, never a later one.

    Raises:
        TypeError: ``spec`` is not a ``SwingSpec`` or a pivot is not a ``SwingPivot``.
        ValueError: a FRACTAL spec (its pivots segment no swings); pivots of another spec or
            series; the pivots of a run not contiguous, not in their published order, or not
            alternating.
    """
    spec_value: object = spec
    if not isinstance(spec_value, SwingSpec):
        raise TypeError("spec must be a SwingSpec")
    if spec.mode is not PivotMode.ZIGZAG_ATR:
        raise ValueError("the WYK-F01 swings are those of a ZIGZAG_ATR spec")
    rows: tuple[object, ...] = tuple(pivots)
    checked = [row for row in rows if isinstance(row, SwingPivot)]
    if len(checked) != len(rows):
        raise TypeError("pivots must hold SwingPivot values only")
    if any(row.spec != spec for row in checked) or len({_series(row) for row in checked}) > 1:
        raise ValueError("the pivots must be of this spec and of one series")
    return tuple(_measure(run, end) for run in _runs(checked) for end in range(1, len(run)))
