"""Scan features of the universe scan: incremental per-symbol state from kline pushes, the array
streams and the polls, the hot-only flow features, breadth and the carried scan rows (L0).

"How unusual is what this pair is doing right now, measured the same way for all 823 pairs, cheaply
enough for the scout?" Derived features are dimensionless (returns, ratios, z-scores and
imbalances) or times. Their raw prices, quantities and quote amounts remain Decimal;
exact Fraction intermediates cancel units before any float conversion.

From kline pushes (``SymbolScan``; exact inputs and scan-grade ratios, plan 4.1 tier U):

* the close ``c`` and the event time ``E``; a 1 s ring of 900 s (``PRICE_RING_S``) keeping, per
  second (``E // 1000``), the last close and the volume increments of that second;
* ``r_d = ln(c_t / c_ref)`` for d = 1, 5 and 60 s on a one-second grid: ``c_ref`` is the close at
  the END of the slot d seconds before the current one (the last close kept in that slot or, when
  it has none, in the newest earlier slot of the ring); the trigger engine's strict RETURN is
  exact, these are scan-grade;
* ``r_5m`` and ``r_15m`` from CLOSED bars only: the newest closed bar against the closed bar 5 or
  15 minutes before it (both must be present);
* the intra-minute increments ``dq``, ``dQ`` (taker buy quote) and ``dn``: the difference of the
  cumulative bar values between two pushes of one bar, from zero at a new bar (reset at x = true);
* ``VR_5s = vol(5 s) / (the mean 5 s volume of the 60 closed bars before the current bar)``, that
  mean being their quote volume over 720; ``VR_60 = vol(60 s) / (the median quote volume of those
  60 bars)``; ``vol(5 s)`` and ``vol(60 s)`` are the increments of the last 5 and 60 one-second
  slots (the current one included);
* ``TI_60 = (2 dQ_60 - dq_60) / dq_60``;
* ``sigma_1m``: the EWMA of squared closed 1m log returns, half-life ``sigma_half_life_bars``
  (default 360 bars = 6 h, the TV v1 RETURN sigma of plan 6.6) with normalised weights (no seed
  bias), ready after ``sigma_min_bars`` returns (default 720, plan 6.6 warm-up); the value used for
  a push is the one known when its bar opened, so the current minute never enters its own sigma;
* ``z_5s = r_5s / (sigma_1m x sqrt(5/60))`` and ``z_60 = r_60s / sigma_1m``.

The baselines (median, mean, sigma) are recomputed once per closed bar, never per event; a push
costs a constant number of operations (running window sums, resynchronised exactly at every bar;
a window reference is the slot of its second when that slot holds data, else a binary search over
the seconds the ring holds, so a sparse pair or a gap never walks the ring second by second).
A feature that cannot be formed (warm-up, a gap, a zero baseline) is None and the snapshot's state
is INSUFFICIENT_DATA; a None never becomes a number downstream.

From the arrays and polls: ``TickerScan`` (24 h quote volume and trades per second from the
deltas of the last trade id ``L``);
``MarkScan`` (``basis_bps = (p / i - 1) x 1e4``, the funding rate and its change over one hour,
the time to funding ``T - now``); ``BookTickerProxy`` (the !bookTicker spread, labelled PROXY and
never an entry input); ``ForcedFlowScan`` (forceOrder quote volume per order side over 10 s and
60 s, labelled SAMPLE: a SELL print is a long liquidated); ``OpenInterestScan`` (the relative
change of the polled open interest over 5 min and 1 h, with the poll's age). The 1 h and 5 min
changes keep the LAST row of each minute for ``CHANGE_RING_MINUTES`` minutes; the reference is the
newest kept row at or before ``E - w`` and must lie less than ``CHANGE_SLACK_MS`` before it (one
missed poll or a quiet minute; an older one gives None, never a change over a longer window).

``open_interest_context`` is the separate exact, zero-weight B4-R04 DATA reading of a caller's
5m perpetual OI tape. It joins only completed buckets received by the evaluated bar close, keeps
native listing/quantity identity, ranks changes against the preceding 90 days and labels sampled
forceOrder exclusions honestly. Its unspecified EMA and history windows are explicit caller DATA,
with no runtime defaults, polls or authority; the existing ``OpenInterestScan`` stays unchanged.

Clock skew: a reader given a ``now_ms`` earlier than its newest row (the exchange E can lead the
offset-corrected clock by the offset uncertainty) reads at that row's time, age 0; it never raises,
so one skewed row cannot abort a scan snapshot. The clock's own health is Phase 3's.

The float boundary (plan PLN-3: floats only here and in the scout decoders): ``surge_test`` judges
the SurgeDetector's two tests against exact ``Decimal`` thresholds and hands surge.py the values as
``Decimal`` at 1E-9; ``scan_shares`` maps the scan-grade features onto the UNCALIBRATED attention
shares of scan_rank as ``Decimal``. surge.py and scan_rank.py hold no float.

Hot-only, strict (exact ``Decimal``/``Fraction`` on strict hot data, labelled ESTIMATE): the
distance-weighted book imbalance after the spoof flag (T005; weight ``1 / (1 + d / h)`` with ``d``
the level's distance from the mid in bps: the plan leaves the decay scheme UNVERIFIED, a hyperbolic
one needs no transcendental function), the L1 order flow imbalance of Cont, Kukanov and Stoikov
(T027) normalised by the mean top depth, the trade-flow imbalance (T027), the price-impact
coefficient by rolling OLS of the 1 s mid change in bps on the 1 s signed quote volume (T085; its
consumers may only tighten with it), VPIN over volume buckets (T028; defensive only) and the
footprint absorption flags (T036: aggressive volume of one side at least k times its normal while
the price holds for the window; read at a time, the flag is the one of the window that ended last
by then, an empty window being NONE).

S5 DONCHIAN_BREAK (exact, Decimal only; LR-2 and LR-10 item 2): ``donchian_break`` gives the
token of one closed bar of one timeframe: UP when its close is strictly above the highest high of
the ``regime_v1.DONCHIAN_BARS`` (20) closed bars immediately before it, DOWN when strictly below
their lowest low, INSIDE otherwise. Close-based, never wick-based (the evaluated bar's own high
and low are not read), and the channel excludes the evaluated bar (6.6). No ParamSpec: 20 is
fixed by LR-2. UNKNOWN when the evaluated bar or one of its 20 predecessors is absent (warm-up or
a gap), forming, of another timeframe, symbol or price kind. The values of the bars after the
evaluated bar are never read; the whole sequence must open in strictly ascending time, else
ValueError (review r2b: an unsorted input gave a silent UNKNOWN where a lookup by open time gives a
token).

OP7-C knowledge part 1, closed-bar candle and bar primitives (exact ``Fraction``; zero-weight DATA
under REQ-10-25, measurements only: they never open a trade, set a size or reach a score, and they
are this project's classes with the card's numbers, never TradeGuider's, VSA-P0):
``bar_primitives`` gives, for one closed trade bar, the NIS-C00 7.0 A anatomy (R, B, U, D, TOP,
BOT, M, colour), its reference scales from the bars before it only (ATRr, Wilder ATR(14); BREF,
the median body of the 20 bars before), size classes, NEARHI/NEARLO, the EQ tolerance, eps_o, buf,
the shared shapes and the 0.5 ATRr data-check flag; and the W5-P04 primitives (the merge of VSA-P0
and HS1-P01) in ATR or percent units: rng, TR, TRu, TRd, CLV, CLV_TR, rng_pct with its class, the
close location in use (CLV_TR on a bar opening more than 0.1 ATRr from the close before, CLV
otherwise) with its class, OUTSIDE/INSIDE, the direction and the taker net. CANON E11 wins over
W5-P04's 0.5: a zero range gives no CLV and no close location. Data hygiene: UNKNOWN when the
bar or its reference window is not clean, INSUFFICIENT in the warm-up, and the count of clean
bars for the 50-bar entry rule. Every threshold is a ``Final`` constant of version
``BAR_PRIMITIVES_VERSION``, frozen before any backtest (NIS-C00). Not here, on purpose: relative
volume (RV, VREF: CANON E12 R1, NIS-C00 VREF and W5-P02 name three different baselines; the
lead's PLAN record decides), ``open_loc`` (REJECT, W5P2-84), the TA-Lib reference arm (a new
dependency) and every candle pattern (Lab).

OP7-C knowledge part 6, the NIS-C01 context gates (exact ``Fraction``; zero-weight DATA under
REQ-10-25, measurements only, never a trade signal): ``bar_context`` reads, at the evaluated bar s,
the closed bars up to s - 1 only (BATCH-3.md 7.0 B, primary T1): CTX_DN when (C[s-1] - C[s-8]) /
ATRr <= -1.0 and C[s-1] < EMA20[s-1], CTX_UP mirrored; the EXT components RSI14 (Wilder) >= 70 /
<= 30 and (C[s-1] - EMA20) / ATRr >= 2 / <= -2, with the 50-bar high and low for the consumer's
pattern-high component; RANGE when ER20 < 0.30 and neither CTX, with the edge distances in ATRr
and the 0.25 ATRr edge; and the major trend from the last completed higher-timeframe bar (15m and
1h -> 4h, 4h -> 1d; 1d -> 1w is UNKNOWN, ``Timeframe`` has no 1w). ATRr is the ATR of
``bar_primitives``; EMA20, EMA50 and RSI14 carry the TA-Lib-documented seeds over declared windows
(engineering defaults with the prefix rule of ``ATR_WINDOW_BARS``); the TA-Lib comparison is OPEN
(PLAN AMENDMENT EXTERNAL-COMPONENTS-20261107). Not here: the counted arms T2-T4, the ungated
variant and the action mapping (Lab).

Cross-section: ``market_breadth`` (the share of rising ``r_15m`` among the pairs given, CIQ-REG-04,
the S10 BREADTH input). Scan rows: ``merge_features`` carries every symbol that did not change with
its old snapshot, ``scan_rows`` gives each symbol its age and freshness (an unchanged pair is
never dropped; a stale row is never fresh), and ``scan_snapshot`` (the plan's ScanSnapshot) holds
those rows with the breadth of the fresh ones.

Determinism: the floats use only ``+ - * /``, ``math.sqrt``, ``math.fsum`` and ``math.frexp``
(IEEE 754 gives the same bits on every platform for these; ``math.log`` and ``pow`` are not used);
``scan_log`` is a logarithm built from them, and the EWMA decay is computed once in Decimal.

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), section 4.1 (tier U,
    scan-grade float, dimensionless only), 4.2 (scan_features.py: incremental O(1) state, running
    sums, warm-up UNKNOWN, ScanSnapshot), 6.6 (P3 RETURN sigma: EWMA half-life 6 h, warm-up 720;
    window references; baselines use bars before the evaluated bar), task OP7 (Features) and laws
    L7 (determinism) and L15 (labels); .cache/techniques/TRIAGE.md T005, T027, T028, T036, T085;
    .cache/knowledge/CANON.md CIQ-REG-04 (breadth).
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Not here (stated in the hand-off): the
    knowledge ADOPT cards of REQ-10-25 as zero-weight DATA features, the NIS-C02/C07 and B8-R06
    plan-validator vetoes and the NIS-C09 last-seconds flag. Review round 2 (2026-10-23): the
    change rings keep 64 minutes with a 2 min reference slack (they missed the 1 h reference on
    the 1 s mark array); readers clamp a skewed ``now``; the window reference searches instead of
    walking; the footprint flag is read at a time; the surge tests and the scan shares moved here
    (PLN-3). OP7-C (S5 producer): ``donchian_break``, PLAN LR-2 S5 and LR-10 item 2. OP7-C
    knowledge part 1: ``bar_primitives`` (PLAN OP7 Behaviour on the REQ-10-25 ADOPT cards;
    .cache/knowledge/BATCH-3.md 7.0 A and the NIS-C00 row, BATCH-5.md 6.4 W5-P04, BATCH-2.md
    VSA-P0 and HS1-P01, CANON.md E11 and E12), and the r2b ordering refusal of donchian_break;
    review r3: the close class reads the close location in use (CLV_TR on a jump bar), not the
    raw CLV. OP7-C knowledge part 6 (round 4): ``bar_context`` (PLAN REQ-10-25 NIS-C01 and
    AMENDMENT EXTERNAL-COMPONENTS-20261107 P10 TA-Lib indicators; BATCH-3.md 7.0 B); the r3b
    review MINORs: ``_series_head`` takes any Sequence (a deque could not be sliced), an impossible
    taker-buy volume above the volume voids the taker net, and the docstrings say that a repeated
    open time is refused and when ATRr replays exactly. The other REQ-10-25 cards stay in the
    hand-off.

Pure L0: no I/O, no clock, no randomness.
"""

import math
from bisect import bisect_right
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import MAX_EMAX, MIN_EMIN, ROUND_HALF_EVEN, Context, Decimal, Inexact, localcontext
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    QuantityUnit,
)
from trader_domain.exchange_models import Side, to_decimal
from trader_domain.regime_v1 import DONCHIAN_BARS
from trader_domain.scan_vocab import (
    BarDirection,
    BarState,
    CandleColour,
    CandleShape,
    CandleSize,
    CloseClass,
    DonchianToken,
    ExtensionArm,
    FeatureState,
    MajorTrend,
    MarketContext,
    OiBucketStamp,
    OiChangeClass,
    OiExclusion,
    OiReadingState,
    OiScope,
    RangeClass,
    SurgeKind,
    ValueLabel,
)

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

SECOND_MS: Final = 1000
MINUTE_MS: Final = 60_000
HOUR_MS: Final = 3_600_000
SECONDS_PER_MINUTE: Final = 60
PRICE_RING_S: Final = 900
"""OP7: a 1 s price ring of 900 s."""
RETURN_WINDOWS_S: Final = (1, 5, 60)
"""OP7: r_d for 1, 5 and 60 s."""
SHORT_VOLUME_WINDOW_S: Final = 5
LONG_VOLUME_WINDOW_S: Final = 60
BAR_RETURN_MINUTES: Final = (5, 15)
"""OP7: 5 m and 15 m returns from closed bars."""
BASELINE_BARS: Final = 60
"""OP7: VR_5s over the last 60 min, VR_60 over the median of the last 60 bars."""
FIVE_SECOND_SLOTS_PER_HOUR: Final = 720
DEFAULT_SIGMA_HALF_LIFE_BARS: Final = 360
"""Plan 6.6 P3 RETURN: EWMA half-life 6 h."""
DEFAULT_SIGMA_MIN_BARS: Final = 720
"""Plan 6.6 P3 RETURN: warm-up 720 samples."""
DEFAULT_ROW_MAX_AGE_MS: Final = 90_000
"""Engineering bound, no document id: a pair with no kline push for one and a half bars is stale
(every minute closes with a push, so a live pair is never this old)."""
BPS: Final = 10_000
LN2: Final = 0.6931471805599453
"""``ln 2`` correctly rounded to a double (the 50-digit Decimal value rounded once)."""
FUNDING_CHANGE_WINDOW_MS: Final = HOUR_MS
"""OP7: the funding rate's 1 h change."""
FORCED_FLOW_WINDOWS_S: Final = (10, 60)
"""OP7: liquidation quote volume per side over 10 s and 60 s."""
OI_CHANGE_WINDOWS_MS: Final = (5 * MINUTE_MS, HOUR_MS)
"""OP7: dOI over 5 m and 1 h."""
CHANGE_SLACK_MS: Final = 2 * MINUTE_MS
"""Engineering bound, no document id: a change's reference row lies less than 2 min before
``E - w`` (it tolerates one missed 60 s poll; an older reference gives None)."""
CHANGE_RING_MINUTES: Final = 64
"""One kept row per minute: the current minute, the 60 of the hour and the slack's minutes, plus
one (so the newest row at or before ``E - 1 h`` is always held; 61 slots missed it on the 1 s mark
array, review round 2)."""
RATIO_QUANTUM: Final = Decimal("1E-9")
"""The quantum of an exact hot feature leaving this module."""
FEATURE_QUANTUM: Final = Decimal("1E-9")
"""The quantum of a scan-grade feature handed to a float-free module as a ``Decimal``."""
VOLATILITY_FULL_Z: Final = Decimal(6)
"""|z_60| at which the volatility share is 1 (the alarm level, UNCALIBRATED)."""
VOLUME_RAMP: Final = (Decimal(1), Decimal(5))
"""VR_60 from 1 (normal) to 5 (the alarm level) maps onto [0, 1] (UNCALIBRATED)."""
LIQUIDITY_UNIT_USD: Final = Decimal(1)
"""The fixed USD unit cancelling the 24 h quote amount before log10; not a new threshold."""
LIQUIDITY_DECADES: Final = (Decimal(6), Decimal(9))
"""log10 of the 24 h quote volume: 1 M -> 0, 1 B -> 1 (UNCALIBRATED)."""
FUNDING_FULL_RATE: Final = Decimal("0.001")
"""|funding rate| at which the funding share is 1 (0.1 % a period, UNCALIBRATED)."""
OI_FULL_CHANGE: Final = Decimal("0.05")
"""|1 h open-interest change| at which the OI share is 1 (5 %, UNCALIBRATED)."""
LN10: Final = 2.302585092994046
"""``ln 10`` correctly rounded to a double."""

_SQRT_HALF: Final = 0.7071067811865476
_LOG_SERIES: Final = (
    1.0, 1.0 / 3.0, 1.0 / 5.0, 1.0 / 7.0, 1.0 / 9.0, 1.0 / 11.0, 1.0 / 13.0, 1.0 / 15.0,
    1.0 / 17.0, 1.0 / 19.0, 1.0 / 21.0, 1.0 / 23.0,
)  # fmt: skip
"""``1 / (2k + 1)``: twelve terms of ``atanh`` reach double precision for ``|s| <= 0.1716``."""
_SQRT_5_OVER_60: Final = math.sqrt(SHORT_VOLUME_WINDOW_S / SECONDS_PER_MINUTE)
_DECIMAL: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_HALF: Final = 2
_MIN_OLS_POINTS: Final = 3


# ---------------------------------------------------------------------------------------------
# Checks and the deterministic logarithm
# ---------------------------------------------------------------------------------------------


def _whole(value: object, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _finite(value: object, name: str, *, positive: bool = False) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite float")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be {'above' if positive else 'at least'} zero")
    return value


def _signed(value: object, name: str) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite float")
    return value


def _exact(value: object, name: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be {'above' if positive else 'at least'} zero")
    return value


def _source_exact(value: object, name: str, *, positive: bool = False) -> Decimal:
    """A raw market number within the existing normalized exchange envelope.

    Keep _exact's Decimal-only and sign contract. to_decimal supplies the shared
    40-coefficient-digit / absolute-adjusted-exponent30 representation bounds;
    no rounding, normalization, int/string admission or zero exception is added.
    Derived exact sums/products are not rechecked as new exchange inputs.
    """
    number = _exact(value, name, positive=positive)
    try:
        return to_decimal(number)
    except ValueError:
        raise ValueError(f"{name} is outside normalized decimal bounds") from None


def _symbol(value: object) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("symbol must be a non-empty string")
    return value


def scan_log(value: float) -> float:
    """``ln(value)`` for a finite ``value > 0``, from ``frexp``, ``+ - * /`` only.

    ``value = m x 2^e``; ``m`` is moved into ``[sqrt(1/2), sqrt(2))`` and ``ln m = 2 atanh(s)`` with
    ``s = (m - 1) / (m + 1)``, ``|s| <= 0.1716``, summed by Horner over twelve terms. The result is
    within a few units in the last place of the true value and the same bits on every platform.

    Raises:
        ValueError: ``value`` is not a finite float above zero.
    """
    number = _finite(value, "value", positive=True)
    mantissa, exponent = math.frexp(number)
    if mantissa < _SQRT_HALF:
        mantissa *= 2.0
        exponent -= 1
    s = (mantissa - 1.0) / (mantissa + 1.0)
    square = s * s
    series = 0.0
    for coefficient in reversed(_LOG_SERIES):
        series = series * square + coefficient
    return exponent * LN2 + 2.0 * s * series


def _ratio_float(ratio: Fraction) -> float:
    """Convert only an already dimensionless exact ratio; non-finite results refuse."""
    try:
        value = float(ratio)
    except OverflowError:
        raise ValueError("dimensionless scan ratio is outside the float range") from None
    return _signed(value, "dimensionless ratio")


def _amount_decimal(value: Fraction) -> Decimal:
    """An exact terminating amount back to Decimal, without ambient precision loss.

    Inputs arise only from finite Decimal amounts and exact sums/products. The
    denominator bit length bounds the decimal places needed for powers of 2/5;
    an unexpected non-terminating fraction raises instead of rounding money.
    """
    with localcontext(_DECIMAL) as context:
        context.prec = max(
            context.prec, len(str(abs(value.numerator))) + value.denominator.bit_length() + 1
        )
        context.Emax, context.Emin = MAX_EMAX, MIN_EMIN
        context.traps[Inexact] = True
        return Decimal(value.numerator) / Decimal(value.denominator)


def _log_ratio(numerator: Decimal, denominator: Decimal) -> float:
    return scan_log(_ratio_float(Fraction(numerator) / Fraction(denominator)))


def ewma_decay(half_life: int) -> float:
    """``2^(-1/half_life)`` as ``exp(-ln 2 / half_life)`` in a 50-digit context, as a double.

    Raises:
        ValueError: ``half_life`` is not an integer of at least 1.
    """
    bars = _whole(half_life, "half_life", 1)
    with localcontext(_DECIMAL):
        return float((-(Decimal(2).ln()) / Decimal(bars)).exp())


def _median[Number: (Decimal, Fraction)](values: Sequence[Number]) -> Fraction:
    ordered = sorted(values)
    middle = len(ordered) // _HALF
    if len(ordered) % _HALF:
        return Fraction(ordered[middle])
    return (Fraction(ordered[middle - 1]) + Fraction(ordered[middle])) / _HALF


# ---------------------------------------------------------------------------------------------
# Kline pushes
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class KlinePush:
    """One kline_1m push of one pair, scan-grade (the ``k`` object and the frame's ``E``).

    ``quote_volume``, ``taker_buy_quote`` and ``trades`` are CUMULATIVE within the bar, as the
    exchange sends them; ``closed`` is ``x``.
    """

    symbol: str
    event_ms: int
    open_ms: int
    close: Decimal
    quote_volume: Decimal
    taker_buy_quote: Decimal
    trades: int
    closed: bool

    def __post_init__(self) -> None:
        """Refuse a push no exchange could have sent."""
        _symbol(self.symbol)
        _whole(self.event_ms, "event_ms")
        _whole(self.open_ms, "open_ms")
        _whole(self.trades, "trades")
        _source_exact(self.close, "close", positive=True)
        _source_exact(self.quote_volume, "quote_volume")
        _source_exact(self.taker_buy_quote, "taker_buy_quote")
        if type(self.closed) is not bool:
            raise ValueError("closed must be a bool")
        if self.open_ms % MINUTE_MS != 0:
            raise ValueError("open_ms is not on a minute boundary")
        if self.event_ms < self.open_ms:
            raise ValueError("event_ms is before the bar opened")
        if self.taker_buy_quote > self.quote_volume:
            raise ValueError("taker_buy_quote exceeds quote_volume")


class PushOutcome(StrEnum):
    """What ``SymbolScan.push`` did with a push; only ACCEPTED changes the state."""

    ACCEPTED = "ACCEPTED"
    STALE = "STALE"
    """Older than the newest applied event, for an older bar, or for a bar already closed."""
    REWOUND = "REWOUND"
    """A cumulative value went down within one bar; the push is ignored."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanFeatureParams:
    """The parameters of ``SymbolScan`` (plain frozen values until OP12 binds ParamSpecs)."""

    sigma_half_life_bars: int = DEFAULT_SIGMA_HALF_LIFE_BARS
    sigma_min_bars: int = DEFAULT_SIGMA_MIN_BARS

    def __post_init__(self) -> None:
        """Refuse a parameter that is not a positive integer."""
        _whole(self.sigma_half_life_bars, "sigma_half_life_bars", 1)
        _whole(self.sigma_min_bars, "sigma_min_bars", 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class KlineFeatures:
    """The kline features of one pair as of its newest applied push (``as_of_ms`` = its E).

    A None is a feature that cannot be formed; ``state`` is OK only when none is None. Every value
    except the exact Decimal close is scan-grade and dimensionless.
    """

    symbol: str
    as_of_ms: int
    bar_open_ms: int
    close: Decimal
    r_1s: float | None
    r_5s: float | None
    r_60s: float | None
    r_5m: float | None
    r_15m: float | None
    vr_5s: float | None
    vr_60: float | None
    ti_60: float | None
    sigma_1m: float | None
    z_5s: float | None
    z_60: float | None
    state: FeatureState
    label: ValueLabel = ValueLabel.SCAN_GRADE

    def __post_init__(self) -> None:
        _source_exact(self.close, "close", positive=True)

    @property
    def bar_close_ms(self) -> int:
        """The kline's ``T``: the close time of the bar the newest push belongs to."""
        return self.bar_open_ms + MINUTE_MS - 1


@dataclass(frozen=True, slots=True)
class _Bar:
    open_ms: int
    close: Decimal
    quote_volume: Decimal


@dataclass(frozen=True, slots=True)
class _Baseline:
    """The volume baselines of the bar opening at ``applies_open_ms`` (from the bars before it)."""

    applies_open_ms: int
    median_volume: Fraction | None
    mean_5s_volume: Fraction | None


class SymbolScan:
    """The incremental kline features of one pair (scan-grade; O(1) per push).

    Feed pushes in arrival order with ``push``; closed bars from the bar store or REST (warm-up and
    gap fill) with ``closed_bar``. ``features`` reads the state as of the newest applied push.
    """

    __slots__ = (
        "_bar_close",
        "_bar_closed",
        "_bar_open_ms",
        "_bar_quote",
        "_bar_taker",
        "_bar_trades",
        "_bars",
        "_baseline",
        "_decay",
        "_ewma_count",
        "_ewma_den",
        "_ewma_num",
        "_incomplete_bars",
        "_last_close",
        "_last_event_ms",
        "_last_second",
        "_params",
        "_sec_close",
        "_sec_id",
        "_sec_quote",
        "_sec_taker",
        "_sec_trades",
        "_seconds",
        "_sigmas",
        "_symbol",
        "_taker_60",
        "_trades_60",
        "_vol_5",
        "_vol_60",
    )

    def __init__(self, symbol: str, params: ScanFeatureParams | None = None) -> None:
        """An empty state for ``symbol``."""
        self._symbol = _symbol(symbol)
        self._params = params if params is not None else ScanFeatureParams()
        self._decay = ewma_decay(self._params.sigma_half_life_bars)
        self._sec_id: list[int] = [-1] * PRICE_RING_S
        self._sec_close: list[Decimal] = [Decimal(0)] * PRICE_RING_S
        self._sec_quote: list[Fraction] = [Fraction(0)] * PRICE_RING_S
        self._sec_taker: list[Fraction] = [Fraction(0)] * PRICE_RING_S
        self._sec_trades: list[int] = [0] * PRICE_RING_S
        self._seconds: deque[int] = deque()  # the seconds the ring holds, ascending
        self._last_second = -1
        self._last_event_ms = -1
        self._last_close = Decimal(0)
        self._vol_5 = Fraction(0)
        self._vol_60 = Fraction(0)
        self._taker_60 = Fraction(0)
        self._trades_60 = 0
        self._bar_open_ms = -1
        self._bar_quote = Decimal(0)
        self._bar_taker = Decimal(0)
        self._bar_trades = 0
        self._bar_close = Decimal(0)
        self._bar_closed = False
        self._bars: deque[_Bar] = deque(maxlen=BASELINE_BARS + 1)
        self._ewma_num = 0.0
        self._ewma_den = 0.0
        self._ewma_count = 0
        self._sigmas: deque[tuple[int, float | None]] = deque(maxlen=2)
        self._baseline = _Baseline(-1, None, None)
        self._incomplete_bars = 0

    @property
    def symbol(self) -> str:
        """The pair this state belongs to."""
        return self._symbol

    @property
    def incomplete_bars(self) -> int:
        """Bars closed from their last push because the closing push (x = true) never came."""
        return self._incomplete_bars

    @property
    def last_event_ms(self) -> int:
        """The E of the newest applied push, -1 before the first."""
        return self._last_event_ms

    # --- the second ring ------------------------------------------------------------------

    def _slot(self, second: int) -> int | None:
        """The ring index holding ``second``, None when the ring does not hold it."""
        if second < 0:
            return None
        index = second % PRICE_RING_S
        return index if self._sec_id[index] == second else None

    def _leave(self, second: int, *, short: bool) -> None:
        """Take one second out of the running window sums."""
        index = self._slot(second)
        if index is None:
            return
        if short:
            self._vol_5 -= self._sec_quote[index]
            return
        self._vol_60 -= self._sec_quote[index]
        self._taker_60 -= self._sec_taker[index]
        self._trades_60 -= self._sec_trades[index]

    def _advance(self, second: int) -> None:
        if second <= self._last_second:
            return
        if self._last_second < 0 or second - self._last_second > LONG_VOLUME_WINDOW_S:
            self._vol_5 = self._vol_60 = self._taker_60 = Fraction(0)
            self._trades_60 = 0
        else:
            for moment in range(self._last_second + 1, second + 1):
                self._leave(moment - SHORT_VOLUME_WINDOW_S, short=True)
                self._leave(moment - LONG_VOLUME_WINDOW_S, short=False)
            self._vol_5 = max(self._vol_5, Fraction(0))
            self._vol_60 = max(self._vol_60, Fraction(0))
            self._taker_60 = max(self._taker_60, Fraction(0))
        self._last_second = second
        while self._seconds and self._seconds[0] <= second - PRICE_RING_S:
            self._seconds.popleft()

    def _claim(self, second: int) -> int:
        """The ring index of ``second`` (the newest second), emptied when it held an older one."""
        index = second % PRICE_RING_S
        if self._sec_id[index] != second:
            self._sec_id[index] = second
            self._sec_quote[index] = Fraction(0)
            self._sec_taker[index] = Fraction(0)
            self._sec_trades[index] = 0
            self._seconds.append(second)
        return index

    def _resync_windows(self) -> None:
        """Recompute the window sums from the slots (once per bar: no drift accumulates)."""
        if self._last_second < 0:
            return
        short = [self._slot(self._last_second - lag) for lag in range(SHORT_VOLUME_WINDOW_S)]
        long = [self._slot(self._last_second - lag) for lag in range(LONG_VOLUME_WINDOW_S)]
        self._vol_5 = sum((self._sec_quote[i] for i in short if i is not None), Fraction(0))
        self._vol_60 = sum((self._sec_quote[i] for i in long if i is not None), Fraction(0))
        self._taker_60 = sum((self._sec_taker[i] for i in long if i is not None), Fraction(0))
        self._trades_60 = sum(self._sec_trades[i] for i in long if i is not None)

    def _record(
        self, event_ms: int, close: Decimal, increments: tuple[Fraction, Fraction, int]
    ) -> None:
        second = event_ms // SECOND_MS
        self._advance(second)
        index = self._claim(second)
        quote, taker, trades = increments
        self._sec_quote[index] += quote
        self._sec_taker[index] += taker
        self._sec_trades[index] += trades
        self._sec_close[index] = close
        self._vol_5 += quote
        self._vol_60 += quote
        self._taker_60 += taker
        self._trades_60 += trades
        self._last_event_ms = event_ms
        self._last_close = close

    def _reference(self, second: int) -> Decimal | None:
        """The close at the end of slot ``second`` (None when the ring holds no close by then):
        the slot itself when it holds data, else the newest held second before it (a binary
        search over the held seconds, never a walk over empty slots)."""
        index = self._slot(second)
        if index is not None:
            return self._sec_close[index]
        position = bisect_right(self._seconds, second) - 1
        if position < 0:
            return None
        found = self._slot(self._seconds[position])
        return None if found is None else self._sec_close[found]

    # --- bars -------------------------------------------------------------------------------

    def _finish_bar(self, bar: _Bar) -> None:
        if self._bars and self._bars[-1].open_ms >= bar.open_ms:
            return
        if self._bars and self._bars[-1].open_ms == bar.open_ms - MINUTE_MS:
            value = _log_ratio(bar.close, self._bars[-1].close)
            self._ewma_num = self._decay * self._ewma_num + value * value
            self._ewma_den = self._decay * self._ewma_den + 1.0
            self._ewma_count += 1
        self._bars.append(bar)
        sigma = None
        if self._ewma_count >= self._params.sigma_min_bars and self._ewma_den > 0:
            sigma = math.sqrt(self._ewma_num / self._ewma_den)
        self._sigmas.append((bar.open_ms + MINUTE_MS, sigma))
        self._baseline = _Baseline(-1, None, None)
        self._resync_windows()

    def _close_forming(self, *, complete: bool) -> None:
        if self._bar_open_ms < 0 or self._bar_closed:
            return
        if not complete:
            self._incomplete_bars += 1
        self._bar_closed = True
        self._finish_bar(_Bar(self._bar_open_ms, self._bar_close, self._bar_quote))

    def push(self, kline: KlinePush) -> PushOutcome:
        """Apply one push in arrival order.

        Raises:
            ValueError: the push is for another symbol.
        """
        if kline.symbol != self._symbol:
            raise ValueError("the push is for another symbol")
        stale = kline.event_ms < self._last_event_ms or kline.open_ms < self._bar_open_ms
        if stale or (kline.open_ms == self._bar_open_ms and self._bar_closed):
            return PushOutcome.STALE
        increments = (
            Fraction(kline.quote_volume) - Fraction(self._bar_quote),
            Fraction(kline.taker_buy_quote) - Fraction(self._bar_taker),
            kline.trades - self._bar_trades,
        )
        if kline.open_ms > self._bar_open_ms:
            self._close_forming(complete=False)
            self._bar_open_ms = kline.open_ms
            self._bar_closed = False
            increments = (
                Fraction(kline.quote_volume),
                Fraction(kline.taker_buy_quote),
                kline.trades,
            )
        elif any(value < 0 for value in increments):
            return PushOutcome.REWOUND
        self._record(kline.event_ms, kline.close, increments)
        self._bar_quote = kline.quote_volume
        self._bar_taker = kline.taker_buy_quote
        self._bar_trades = kline.trades
        self._bar_close = kline.close
        if kline.closed:
            self._close_forming(complete=True)
        return PushOutcome.ACCEPTED

    def closed_bar(self, open_ms: int, close: Decimal, quote_volume: Decimal) -> bool:
        """Add one closed bar from the bar store or REST (warm-up and gap fill).

        Accepted only when it is newer than every closed bar. A forming bar of an EARLIER minute is
        first closed as incomplete; a forming bar of the SAME minute is closed by this bar (REST is
        the authority); a forming bar of a LATER minute stays forming and this bar fills the
        history before it. The newest bar also seeds the price ring with its close at its last
        second (no volume), so ``r_d`` has a reference right after a warm-up. Returns False when
        the bar was not added.

        Raises:
            ValueError: a value is not finite or the open time is not on a minute.
        """
        _whole(open_ms, "open_ms")
        _source_exact(close, "close", positive=True)
        _source_exact(quote_volume, "quote_volume")
        if open_ms % MINUTE_MS != 0:
            raise ValueError("open_ms is not on a minute boundary")
        if self._bars and open_ms <= self._bars[-1].open_ms:
            return False
        if 0 <= self._bar_open_ms < open_ms:
            self._close_forming(complete=False)
        if open_ms >= self._bar_open_ms:
            self._bar_open_ms = open_ms
            self._bar_closed = True
            self._bar_close = close
            self._bar_quote = quote_volume
            self._seed((open_ms + MINUTE_MS - 1) // SECOND_MS, close)
        self._finish_bar(_Bar(open_ms, close, quote_volume))
        return True

    def _seed(self, second: int, close: Decimal) -> None:
        """Keep a REST close as the close at the end of ``second`` (newer than the ring only)."""
        if second <= self._last_second:
            return
        self._advance(second)
        self._sec_close[self._claim(second)] = close

    # --- the snapshot -----------------------------------------------------------------------

    def _baseline_for(self, applies_open_ms: int) -> _Baseline:
        """The 60 closed bars before ``applies_open_ms`` (cached per bar; None when not all are
        present and contiguous)."""
        if self._baseline.applies_open_ms == applies_open_ms:
            return self._baseline
        window = [bar for bar in self._bars if bar.open_ms < applies_open_ms][-BASELINE_BARS:]
        contiguous = (
            len(window) == BASELINE_BARS
            and window[0].open_ms == applies_open_ms - BASELINE_BARS * MINUTE_MS
            and window[-1].open_ms == applies_open_ms - MINUTE_MS
        )
        if contiguous:
            volumes = [bar.quote_volume for bar in window]
            self._baseline = _Baseline(
                applies_open_ms,
                _median(volumes),
                sum((Fraction(value) for value in volumes), Fraction(0))
                / FIVE_SECOND_SLOTS_PER_HOUR,
            )
        else:
            self._baseline = _Baseline(applies_open_ms, None, None)
        return self._baseline

    def _sigma_for(self, applies_open_ms: int) -> float | None:
        """The sigma known when the bar opening at ``applies_open_ms`` opened."""
        for applies, sigma in self._sigmas:
            if applies == applies_open_ms and sigma is not None and sigma > 0:
                return sigma
        return None

    def _bar_return(self, minutes: int) -> float | None:
        if not self._bars:
            return None
        newest = self._bars[-1]
        wanted = newest.open_ms - minutes * MINUTE_MS
        for bar in self._bars:
            if bar.open_ms == wanted:
                return _log_ratio(newest.close, bar.close)
        return None

    def _return(self, window_s: int) -> float | None:
        reference = self._reference(self._last_second - window_s)
        if reference is None:
            return None
        return _log_ratio(self._last_close, reference)

    def features(self) -> KlineFeatures | None:
        """The features as of the newest applied push; None before the first push."""
        if self._last_event_ms < 0:
            return None
        baseline = self._baseline_for(self._bar_open_ms)
        sigma = self._sigma_for(self._bar_open_ms)
        r_1s, r_5s, r_60s = (self._return(window) for window in RETURN_WINDOWS_S)
        r_5m, r_15m = (self._bar_return(minutes) for minutes in BAR_RETURN_MINUTES)
        vr_5s = (
            _ratio_float(self._vol_5 / baseline.mean_5s_volume) if baseline.mean_5s_volume else None
        )
        vr_60 = (
            _ratio_float(self._vol_60 / baseline.median_volume) if baseline.median_volume else None
        )
        ti_60 = None
        if self._vol_60 > 0:
            ti_60 = _ratio_float((2 * self._taker_60 - self._vol_60) / self._vol_60)
        z_5s = r_5s / (sigma * _SQRT_5_OVER_60) if sigma and r_5s is not None else None
        z_60 = r_60s / sigma if sigma and r_60s is not None else None
        values = (r_1s, r_5s, r_60s, r_5m, r_15m, vr_5s, vr_60, ti_60, sigma, z_5s, z_60)
        return KlineFeatures(
            symbol=self._symbol,
            as_of_ms=self._last_event_ms,
            bar_open_ms=self._bar_open_ms,
            close=self._last_close,
            r_1s=r_1s,
            r_5s=r_5s,
            r_60s=r_60s,
            r_5m=r_5m,
            r_15m=r_15m,
            vr_5s=vr_5s,
            vr_60=vr_60,
            ti_60=ti_60,
            sigma_1m=sigma,
            z_5s=z_5s,
            z_60=z_60,
            state=FeatureState.OK if None not in values else FeatureState.INSUFFICIENT_DATA,
        )


# ---------------------------------------------------------------------------------------------
# The arrays and the polls
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TickerFeatures:
    """The ticker-array features of one pair: 24 h quote volume (USD) and trades per second."""

    as_of_ms: int
    quote_volume_24h: Decimal
    trades_per_s: float | None

    def __post_init__(self) -> None:
        _source_exact(self.quote_volume_24h, "quote_volume_24h")


class TickerScan:
    """The newest ticker-array row of one pair and the trade rate from the deltas of ``L``."""

    __slots__ = ("_event_ms", "_last_trade_id", "_quote_volume", "_rate")

    def __init__(self) -> None:
        """No row yet."""
        self._event_ms = -1
        self._last_trade_id = -1
        self._quote_volume = Decimal(0)
        self._rate: float | None = None

    def update(self, event_ms: int, quote_volume_24h: Decimal, last_trade_id: int) -> bool:
        """Apply one row; False (ignored) when it is not newer than the last one.

        The rate is ``(L - L_prev) / (E - E_prev)`` per second; a smaller ``L`` (a reset) gives no
        rate until the next row.

        Raises:
            ValueError: a value is out of range.
        """
        moment = _whole(event_ms, "event_ms")
        volume = _source_exact(quote_volume_24h, "quote_volume_24h")
        trade_id = _whole(last_trade_id, "last_trade_id")
        if moment <= self._event_ms:
            return False
        if self._event_ms >= 0 and trade_id >= self._last_trade_id:
            elapsed = (moment - self._event_ms) / SECOND_MS
            self._rate = (trade_id - self._last_trade_id) / elapsed
        else:
            self._rate = None
        self._event_ms = moment
        self._last_trade_id = trade_id
        self._quote_volume = volume
        return True

    def features(self) -> TickerFeatures | None:
        """The newest values; None before the first row."""
        if self._event_ms < 0:
            return None
        return TickerFeatures(
            as_of_ms=self._event_ms,
            quote_volume_24h=self._quote_volume,
            trades_per_s=self._rate,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkFeatures:
    """The mark-array features of one pair at ``now_ms``."""

    as_of_ms: int
    basis_bps: float | None
    funding_rate: float
    funding_rate_change_1h: float | None
    funding_in_ms: int


def _keep_per_minute[Number](ring: deque[tuple[int, Number]], moment: int, value: Number) -> None:
    """Keep ``(moment, value)`` as the LAST row of its minute (newer than every kept row)."""
    if ring and ring[-1][0] // MINUTE_MS == moment // MINUTE_MS:
        ring.pop()
    ring.append((moment, value))


def _reference_value[Number](ring: deque[tuple[int, Number]], target_ms: int) -> Number | None:
    """The value of the newest kept row at or before ``target_ms``, when it lies less than
    ``CHANGE_SLACK_MS`` before it; None otherwise."""
    position = bisect_right(ring, target_ms, key=lambda row: row[0]) - 1
    if position < 0:
        return None
    moment, value = ring[position]
    return value if target_ms - moment < CHANGE_SLACK_MS else None


class MarkScan:
    """The mark-array row of one pair (``p``, ``i``, ``r``, ``T``) and a minute ring of ``r``."""

    __slots__ = ("_event_ms", "_i", "_next_funding_ms", "_p", "_rate", "_ring")

    def __init__(self) -> None:
        """No row yet."""
        self._event_ms = -1
        self._p = Decimal(0)
        self._i = Decimal(0)
        self._rate = 0.0
        self._next_funding_ms = 0
        self._ring: deque[tuple[int, float]] = deque(maxlen=CHANGE_RING_MINUTES)

    def update(self, event_ms: int, p: Decimal, i: Decimal, r: float, next_funding_ms: int) -> bool:
        """Apply one row of ``!markPrice@arr``; False (ignored) when it is not newer.

        Raises:
            ValueError: a value is out of range.
        """
        moment = _whole(event_ms, "event_ms")
        level = _source_exact(p, "p", positive=True)
        index = _source_exact(i, "i")
        rate = _signed(r, "r")
        funding_at = _whole(next_funding_ms, "next_funding_ms")
        if moment <= self._event_ms:
            return False
        _keep_per_minute(self._ring, moment, rate)
        self._event_ms = moment
        self._p = level
        self._i = index
        self._rate = rate
        self._next_funding_ms = funding_at
        return True

    def features(self, now_ms: int) -> MarkFeatures | None:
        """The values at ``now_ms`` (a ``now_ms`` before the newest row reads at that row); None
        before the first row. The 1 h change is against the newest kept row at or before ``E - 1 h``
        (``CHANGE_SLACK_MS``).

        Raises:
            ValueError: ``now_ms`` is not a plain integer of at least zero.
        """
        now = max(_whole(now_ms, "now_ms"), self._event_ms)
        if self._event_ms < 0:
            return None
        basis = (
            (_ratio_float(Fraction(self._p) / Fraction(self._i)) - 1.0) * BPS
            if self._i > 0
            else None
        )
        earlier = _reference_value(self._ring, self._event_ms - FUNDING_CHANGE_WINDOW_MS)
        change = None if earlier is None else self._rate - earlier
        return MarkFeatures(
            as_of_ms=self._event_ms,
            basis_bps=basis,
            funding_rate=self._rate,
            funding_rate_change_1h=change,
            funding_in_ms=max(self._next_funding_ms - now, 0),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SpreadProxy:
    """The !bookTicker spread of one pair: a stale PROXY, never an entry input."""

    spread_bps: float
    age_ms: int
    label: ValueLabel = ValueLabel.PROXY


class BookTickerProxy:
    """The newest !bookTicker row of one pair (about one row per symbol every few seconds)."""

    __slots__ = ("_a", "_b", "_event_ms")

    def __init__(self) -> None:
        """No row yet."""
        self._event_ms = -1
        self._b = Decimal(0)
        self._a = Decimal(0)

    def update(self, event_ms: int, b: Decimal, a: Decimal) -> bool:
        """Apply one row (``b``, ``a``); False when not newer or crossed.

        Raises:
            ValueError: a value is out of range.
        """
        moment = _whole(event_ms, "event_ms")
        best_bid = _source_exact(b, "b", positive=True)
        best_ask = _source_exact(a, "a", positive=True)
        if moment <= self._event_ms or best_ask < best_bid:
            return False
        self._event_ms = moment
        self._b = best_bid
        self._a = best_ask
        return True

    def spread(self, now_ms: int) -> SpreadProxy | None:
        """The proxy and its age at ``now_ms`` (age 0 when ``now_ms`` is before the row); None
        before the first row.

        Raises:
            ValueError: ``now_ms`` is not a plain integer of at least zero.
        """
        now = _whole(now_ms, "now_ms")
        if self._event_ms < 0:
            return None
        middle = (Fraction(self._b) + Fraction(self._a)) / _HALF
        return SpreadProxy(
            spread_bps=_ratio_float((Fraction(self._a) - Fraction(self._b)) / middle) * BPS,
            age_ms=max(now - self._event_ms, 0),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ForcedFlow:
    """forceOrder quote volume per ORDER side over 10 s and 60 s (SAMPLE: a lower bound).

    A SELL order liquidates a long, a BUY order a short.
    """

    as_of_ms: int
    forced_sell_quote_10s: Decimal
    forced_buy_quote_10s: Decimal
    forced_sell_quote_60s: Decimal
    forced_buy_quote_60s: Decimal
    label: ValueLabel = ValueLabel.SAMPLE


class ForcedFlowScan:
    """Rolling forceOrder quote volume per side of one pair (prints kept for 60 s)."""

    __slots__ = ("_prints",)

    def __init__(self) -> None:
        """No print yet."""
        self._prints: deque[tuple[int, Side, Decimal]] = deque()

    def update(self, event_ms: int, order_side: Side, quote_volume: Decimal) -> bool:
        """Add one print (the order's side and ``average price x filled quantity``).

        Prints must arrive in E order; an older one is ignored (False).

        Raises:
            ValueError: the side is not BUY or SELL, or a value is out of range.
        """
        moment = _whole(event_ms, "event_ms")
        side = _taker(order_side)
        volume = _source_exact(quote_volume, "quote_volume")
        if self._prints and moment < self._prints[-1][0]:
            return False
        horizon = moment - FORCED_FLOW_WINDOWS_S[-1] * SECOND_MS
        while self._prints and self._prints[0][0] <= horizon:
            self._prints.popleft()
        self._prints.append((moment, side, volume))
        return True

    def flow(self, now_ms: int) -> ForcedFlow:
        """The sums over (now - 10 s, now] and (now - 60 s, now] (a ``now_ms`` before the newest
        print reads at that print).

        Raises:
            ValueError: ``now_ms`` is not a plain integer of at least zero.
        """
        now = _whole(now_ms, "now_ms")
        if self._prints:
            now = max(now, self._prints[-1][0])
        short_ms, long_ms = (seconds * SECOND_MS for seconds in FORCED_FLOW_WINDOWS_S)
        sell_short = buy_short = sell_long = buy_long = Fraction(0)
        for moment, side, volume in self._prints:
            if moment <= now - long_ms:
                continue
            recent = moment > now - short_ms
            if side is Side.SELL:
                sell_long += Fraction(volume)
                sell_short += Fraction(volume) if recent else Fraction(0)
            else:
                buy_long += Fraction(volume)
                buy_short += Fraction(volume) if recent else Fraction(0)
        return ForcedFlow(
            as_of_ms=now,
            forced_sell_quote_10s=_amount_decimal(sell_short),
            forced_buy_quote_10s=_amount_decimal(buy_short),
            forced_sell_quote_60s=_amount_decimal(sell_long),
            forced_buy_quote_60s=_amount_decimal(buy_long),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenInterestChange:
    """The relative change of the polled open interest; ``age_ms`` is part of the fact."""

    as_of_ms: int
    age_ms: int
    change_5m: float | None
    change_1h: float | None


class OpenInterestScan:
    """The polled open interest of one pair, the last poll of each minute for 64 minutes."""

    __slots__ = ("_ring",)

    def __init__(self) -> None:
        """No poll yet."""
        self._ring: deque[tuple[int, Decimal]] = deque(maxlen=CHANGE_RING_MINUTES)

    def update(self, as_of_ms: int, open_interest: Decimal) -> bool:
        """Apply one poll; False (ignored) when it is not newer than the last one.

        Raises:
            ValueError: a value is out of range.
        """
        moment = _whole(as_of_ms, "as_of_ms")
        value = _source_exact(open_interest, "open_interest")
        if self._ring and moment <= self._ring[-1][0]:
            return False
        _keep_per_minute(self._ring, moment, value)
        return True

    def change(self, now_ms: int) -> OpenInterestChange | None:
        """``OI_newest / OI_ref - 1`` for 5 min and 1 h, ``OI_ref`` the newest kept poll at or
        before ``newest - w`` (``CHANGE_SLACK_MS``); None before a poll. The age is 0 when
        ``now_ms`` is before the newest poll.

        Raises:
            ValueError: ``now_ms`` is not a plain integer of at least zero.
        """
        now = _whole(now_ms, "now_ms")
        if not self._ring:
            return None
        moment, newest = self._ring[-1]
        changes: list[float | None] = []
        for window in OI_CHANGE_WINDOWS_MS:
            base = _reference_value(self._ring, moment - window)
            changes.append(
                _ratio_float(Fraction(newest) / Fraction(base)) - 1.0
                if base is not None and base > 0
                else None
            )
        return OpenInterestChange(
            as_of_ms=moment,
            age_ms=max(now - moment, 0),
            change_5m=changes[0],
            change_1h=changes[1],
        )


# ---------------------------------------------------------------------------------------------
# B4-R04 open-interest context: exact DATA, no score or action mapping
# ---------------------------------------------------------------------------------------------

OI_CONTEXT_VERSION: Final = "oi-context/1"
OI_BUCKET_MS: Final = 5 * MINUTE_MS
"""B4-R04's own 5m tape. Bucket ends are UTC boundaries, not guessed wire stamp meanings."""
OI_REFERENCE_MS: Final = 90 * 24 * HOUR_MS
"""B4-R04's trailing distribution; the evaluated bucket itself is excluded."""
OI_NEW_LISTING_MS: Final = 14 * 24 * HOUR_MS
OI_RISING_RANK: Final = Fraction(7, 10)
OI_FALLING_RANK: Final = Fraction(3, 10)
"""B4-R04: search pairs 0.6/0.4 .. 0.8/0.2 belong to later research, not this reading."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OiSample:
    """One recorded native-unit OI bucket, with its actual local receipt and listing identity.

    ``stamp_ms`` is interpreted only by the caller's explicit START/END declaration. Quantity
    is in the native listing's unit: base on USD-M/Bybit/Kraken PF, contracts on OKX linear.
    """

    symbol: str
    segment: ContractVenue
    underlying: str
    stamp_ms: int
    receive_ms: int
    quantity: Decimal

    def __post_init__(self) -> None:
        _oi_identity(self.symbol, self.segment, self.underlying)
        _oi_boundary(self.stamp_ms, "stamp_ms")
        _whole(self.receive_ms, "receive_ms")
        _source_exact(self.quantity, "quantity")


@dataclass(frozen=True, slots=True, kw_only=True)
class OiLiquidation:
    """One closed 5m forceOrder quote-notional sum, including explicit zero-flow buckets.

    The producer owns completeness and the actual receipt. This public feed is sampled;
    missing buckets are never silently treated as zero. ``end_ms`` is a UTC bucket boundary.
    """

    symbol: str
    segment: ContractVenue
    underlying: str
    end_ms: int
    receive_ms: int
    notional: Decimal

    def __post_init__(self) -> None:
        _oi_identity(self.symbol, self.segment, self.underlying)
        _oi_boundary(self.end_ms, "end_ms")
        _whole(self.receive_ms, "receive_ms")
        _source_exact(self.notional, "notional")


@dataclass(frozen=True, slots=True, kw_only=True)
class OiContextParams:
    """Explicit DATA windows, not new settings or guessed runtime control durations.

    B4-R04 leaves the EMA period, several-bar slope and minimum reference count unspecified.
    The caller declares all of them before analysis. EMA runs on exactly ``ema_period +
    slope_bars`` consecutive buckets, mean-seeded like the existing bar-context EMA. Both
    reference distributions need ``minimum_history`` complete observations; no backfilled or
    missing observation counts. A caller must qualify its chosen analysis windows separately.
    """

    window_buckets: int
    ema_period: int
    slope_bars: int
    minimum_history: int

    def __post_init__(self) -> None:
        for name in ("window_buckets", "ema_period", "slope_bars", "minimum_history"):
            _whole(getattr(self, name), name, 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenInterestContext:
    """Exact arithmetic over recorded OI and sampled forceOrder DATA, never an OI verdict.

    SAMPLE reflects the forceOrder feed, not numerical approximation. No predictive verdict,
    price/OI quadrant, size modifier or score is produced (B4-R04 needs 6-12 months of our tape
    before a verdict; B4-R23/T068 and LE2 remain separate). Exclusion tags change no measured
    value; a consumer must withhold every OI rule while tagged or not OK.
    """

    as_of_ms: int
    state: OiReadingState
    bar_close_ms: int
    bucket_stamp: OiBucketStamp
    params: OiContextParams
    base_quantity: Fraction | None = None
    change: Fraction | None = None
    rank: Fraction | None = None
    change_class: OiChangeClass | None = None
    ema_level: Fraction | None = None
    ema_before: Fraction | None = None
    ema_sign: BarDirection | None = None
    tags: frozenset[OiExclusion] = frozenset()
    reference_changes: int = 0
    reference_liquidations: int = 0
    scope: OiScope = OiScope.PERP_ONLY
    version: str = OI_CONTEXT_VERSION
    label: ValueLabel = ValueLabel.SAMPLE


def _oi_identity(symbol: object, segment: object, underlying: object) -> None:
    _symbol(symbol)
    _symbol(underlying)
    if type(segment) is not ContractVenue:
        raise TypeError("OI requires a native listing segment")


def _oi_boundary(value: object, name: str) -> int:
    moment = _whole(value, name)
    if moment % OI_BUCKET_MS:
        raise ValueError(f"{name} must be a 5m UTC bucket boundary")
    return moment


def open_interest_base(listing: ContractRecord, quantity: Decimal) -> Fraction:
    """Native linear perpetual OI in base units, following ContractRecord.quantity_unit.

    This DATA helper preserves the established four-venue listing interpretation. Universe
    admission remains its original owner. Inverse, dated, TradFi and unknown families are
    refused; neither conversion nor a second quote/margin whitelist is built for them.
    """
    if type(listing) is not ContractRecord:
        raise TypeError("OI requires a native ContractRecord")
    if listing.family is not ContractFamily.CRYPTO_PERPETUAL or listing.is_inverse:
        raise ValueError("OI context supports linear crypto perpetuals only")
    value = Fraction(_source_exact(quantity, "quantity"))
    if listing.quantity_unit is QuantityUnit.CONTRACT_LINEAR:
        if listing.contract_value is None:
            raise ValueError("linear contracts need their native contract_value")
        return value * Fraction(listing.contract_value)
    return value


def open_interest_notional(base_quantity: Fraction, mark: Decimal) -> Fraction:
    """Exact quote notional for liquidity/ranking only; OI flow rules read base units.

    The mark is explicit caller DATA. Nothing here fetches or substitutes a mark, values a
    quote currency in USD or authorizes a liquidity gate to count a stale mark as fresh.
    """
    if type(base_quantity) is not Fraction or base_quantity < 0:
        raise ValueError("base_quantity must be a non-negative Fraction")
    return base_quantity * Fraction(_source_exact(mark, "mark", positive=True))


def _oi_hold(
    points: dict[tuple[int, int], Fraction], end: int, received: int, value: Fraction
) -> None:
    """Conflicting visible same-receipt corrections are refused in every input order."""
    previous = points.get((end, received))
    if previous is not None and previous != value:
        raise ValueError("conflicting OI rows share one bucket and receipt")
    points[end, received] = value


def _oi_latest(points: Mapping[tuple[int, int], Fraction]) -> dict[int, Fraction]:
    latest: dict[int, tuple[int, Fraction]] = {}
    for (end, received), value in points.items():
        previous = latest.get(end)
        if previous is None or previous[0] < received:
            latest[end] = (received, value)
    return {end: row[1] for end, row in latest.items()}


def _oi_points(
    samples: Sequence[OiSample], listing: ContractRecord, stamp: OiBucketStamp, at: int, close: int
) -> dict[int, Fraction]:
    held: dict[tuple[int, int], Fraction] = {}
    for sample in samples:
        if type(sample) is not OiSample:
            raise TypeError("an OI tape contains OiSample rows only")
        end = sample.stamp_ms + (OI_BUCKET_MS if stamp is OiBucketStamp.START else 0)
        if end > at or sample.receive_ms > close:
            continue
        if (sample.symbol, sample.segment, sample.underlying) != (
            listing.symbol,
            listing.venue,
            listing.base_asset,
        ):
            raise ValueError("OI row belongs to another listing or underlying")
        _oi_hold(held, end, sample.receive_ms, open_interest_base(listing, sample.quantity))
    return _oi_latest(held)


def _oi_liquidations(
    samples: Sequence[OiLiquidation], listing: ContractRecord, at: int, close: int
) -> dict[int, Fraction]:
    held: dict[tuple[int, int], Fraction] = {}
    for sample in samples:
        if type(sample) is not OiLiquidation:
            raise TypeError("a liquidation tape contains OiLiquidation rows only")
        if sample.end_ms > at or sample.receive_ms > close:
            continue
        if (sample.symbol, sample.segment, sample.underlying) != (
            listing.symbol,
            listing.venue,
            listing.base_asset,
        ):
            raise ValueError("liquidation row belongs to another listing or underlying")
        _oi_hold(held, sample.end_ms, sample.receive_ms, Fraction(sample.notional))
    return _oi_latest(held)


def _oi_continuous(points: Mapping[int, Fraction], first: int, at: int) -> bool:
    if not points:
        return False
    # Only the recording's genuine initial prefix may be shorter. Older visible history
    # proves that an absent requested lower-bound bucket is a gap, not a later start.
    required_first = max(first, min(points))
    ends = sorted(end for end in points if first <= end <= at)
    return (
        bool(ends)
        and ends[0] == required_first
        and ends[-1] == at
        and all(newer - older == OI_BUCKET_MS for older, newer in pairwise(ends))
    )


def _oi_class(rank: Fraction) -> OiChangeClass:
    if rank >= OI_RISING_RANK:
        return OiChangeClass.RISING
    if rank <= OI_FALLING_RANK:
        return OiChangeClass.FALLING
    return OiChangeClass.FLAT


def open_interest_context(  # noqa: PLR0913 - explicit DATA coordinates and outcome cases
    listing: ContractRecord,
    samples: Sequence[OiSample],
    liquidations: Sequence[OiLiquidation],
    *,
    scope: OiScope,
    bucket_stamp: OiBucketStamp,
    at_ms: int,
    bar_close_ms: int,
    params: OiContextParams,
) -> OpenInterestContext:
    """B4-R04 at an explicitly chosen completed 5m bucket, as known at the bar close.

    Both the bucket end and receipt must be at/before the close. END means the stamp is that
    end boundary; START adds exactly one 5m step. This declaration never claims that a live
    venue's unverified stamp has either meaning. An absent exact current bucket is stale,
    never rolled forward. Internal gaps in the relevant 90-day reference tape are NO_TRADE;
    a short initial prefix is INSUFFICIENT until the declared minimum exists. Equal changes
    take mid-rank (less + equal/2)/n. LIQ compares strictly above the nearest-rank empirical
    q99 of preceding forceOrder bars over the same 90 days. The current bucket enters neither
    distribution. First-14-day listing exclusion is [onboard, onboard + 14 days).
    """
    if type(scope) is not OiScope or scope is not OiScope.PERP_ONLY:
        raise ValueError("OI context requires explicit PERP_ONLY scope")
    if type(bucket_stamp) is not OiBucketStamp or type(params) is not OiContextParams:
        raise TypeError("OI context requires a declared bucket stamp and DATA parameters")
    open_interest_base(listing, Decimal(0))
    at = _oi_boundary(at_ms, "at_ms")
    close = _whole(bar_close_ms, "bar_close_ms")
    if at > close:
        raise ValueError("the evaluated OI bucket has not ended at the bar close")
    no_trade = OpenInterestContext(
        as_of_ms=at,
        state=OiReadingState.NO_TRADE,
        bar_close_ms=close,
        bucket_stamp=bucket_stamp,
        params=params,
    )
    points = _oi_points(samples, listing, bucket_stamp, at, close)
    forced = _oi_liquidations(liquidations, listing, at, close)
    if (
        at not in points
        or at not in forced
        or listing.onboard_ms is None
        or at < listing.onboard_ms
    ):
        return no_trade
    window = params.window_buckets * OI_BUCKET_MS
    history_start = at - OI_REFERENCE_MS
    required = params.ema_period + params.slope_bars
    first = max(min(history_start - window, at - (required - 1) * OI_BUCKET_MS), min(points))
    if not _oi_continuous(points, first, at) or not _oi_continuous(forced, history_start, at):
        return no_trade
    prefix = sorted(end for end in points if first <= end <= at)
    base = points.get(at - window)
    insufficient = OpenInterestContext(
        as_of_ms=at,
        state=OiReadingState.INSUFFICIENT,
        bar_close_ms=close,
        bucket_stamp=bucket_stamp,
        params=params,
    )
    if base is None or len(prefix) < required:
        return insufficient
    if base == 0:
        return no_trade
    change = points[at] / base - 1
    changes = [
        points[end] / points[end - window] - 1
        for end in prefix
        if history_start <= end < at and end - window in points and points[end - window] > 0
    ]
    force_history = sorted(value for end, value in forced.items() if history_start <= end < at)
    if min(len(changes), len(force_history)) < params.minimum_history:
        return insufficient
    rank = Fraction(
        2 * sum(value < change for value in changes) + sum(value == change for value in changes),
        2 * len(changes),
    )
    levels = _ema_levels([points[end] for end in prefix[-required:]], params.ema_period)
    level, before = levels[-1], levels[0]
    sign = BarDirection.UP if level > before else BarDirection.DOWN
    if level == before:
        sign = BarDirection.UNCHANGED
    tags: set[OiExclusion] = set()
    if at - listing.onboard_ms < OI_NEW_LISTING_MS:
        tags.add(OiExclusion.NEW_LISTING)
    if forced[at] > force_history[(99 * len(force_history) + 99) // 100 - 1]:
        tags.add(OiExclusion.LIQ)
    return OpenInterestContext(
        as_of_ms=at,
        state=OiReadingState.OK,
        bar_close_ms=close,
        bucket_stamp=bucket_stamp,
        params=params,
        base_quantity=points[at],
        change=change,
        rank=rank,
        change_class=_oi_class(rank),
        ema_level=level,
        ema_before=before,
        ema_sign=sign,
        tags=frozenset(tags),
        reference_changes=len(changes),
        reference_liquidations=len(force_history),
    )


# ---------------------------------------------------------------------------------------------
# Hot-only flow features (strict; exact; ESTIMATE)
# ---------------------------------------------------------------------------------------------


def _ratio_decimal(value: Fraction) -> Decimal:
    with localcontext(_DECIMAL):
        result = Decimal(value.numerator) / Decimal(value.denominator)
    return result.quantize(RATIO_QUANTUM, rounding=ROUND_HALF_EVEN)


def _taker(side: object) -> Side:
    if side is not Side.BUY and side is not Side.SELL:
        raise ValueError("a taker side is BUY or SELL")
    return Side.BUY if side is Side.BUY else Side.SELL


def _levels(
    levels: Sequence[tuple[Decimal, Decimal]], flagged: frozenset[Decimal], *, descending: bool
) -> list[tuple[Fraction, Fraction]]:
    kept: list[tuple[Fraction, Fraction]] = []
    for price, qty in levels:
        level = Fraction(_source_exact(price, "price", positive=True))
        amount = Fraction(_source_exact(qty, "qty"))
        if kept and (level >= kept[-1][0] if descending else level <= kept[-1][0]):
            raise ValueError("levels must be best first and strictly ordered")
        if price not in flagged:
            kept.append((level, amount))
    return kept


def book_imbalance(
    bids: Sequence[tuple[Decimal, Decimal]],
    asks: Sequence[tuple[Decimal, Decimal]],
    *,
    half_distance_bps: Decimal,
    flagged_prices: frozenset[Decimal] = frozenset(),
) -> Decimal | None:
    """The distance-weighted depth imbalance in [-1, 1] after the spoof flag (T005, ESTIMATE).

    Levels are (price, quantity), best first. Flagged prices are left out; the mid comes from the
    best UNFLAGGED level of each side; a level's weight is ``1 / (1 + d / half_distance_bps)`` with
    ``d`` its distance from the mid in bps. ``(B - A) / (B + A)`` of the weighted quantities; None
    when a side is empty or the total is zero.

    Raises:
        ValueError: a price or quantity is not a finite Decimal, a price is not above zero, the
            levels are not best first, or ``half_distance_bps`` is not above zero.
    """
    half = Fraction(_exact(half_distance_bps, "half_distance_bps", positive=True))
    kept_bids = _levels(bids, flagged_prices, descending=True)
    kept_asks = _levels(asks, flagged_prices, descending=False)
    if not kept_bids or not kept_asks:
        return None
    mid = (kept_bids[0][0] + kept_asks[0][0]) / 2

    def weighted(levels: list[tuple[Fraction, Fraction]]) -> Fraction:
        return sum(
            (qty / (1 + abs(price - mid) / mid * BPS / half) for price, qty in levels),
            Fraction(0),
        )

    bid_side, ask_side = weighted(kept_bids), weighted(kept_asks)
    if bid_side + ask_side == 0:
        return None
    return _ratio_decimal((bid_side - ask_side) / (bid_side + ask_side))


def _window(value: object) -> int:
    return _whole(value, "window_ms", 1)


class OrderFlowImbalance:
    """The L1 order flow imbalance of Cont, Kukanov and Stoikov over a window (T027, ESTIMATE).

    ``e_n = q_b 1{P_b >= P_b'} - q_b' 1{P_b <= P_b'} - q_a 1{P_a <= P_a'} + q_a' 1{P_a >= P_a'}``
    (primes: the previous top); the value is ``sum(e) / mean((q_b + q_a) / 2)`` over the events of
    (now - window, now].
    """

    __slots__ = ("_events", "_previous", "_window_ms")

    def __init__(self, window_ms: int) -> None:
        """An empty accumulator over ``window_ms``.

        Raises:
            ValueError: ``window_ms`` is not an integer of at least 1.
        """
        self._window_ms = _window(window_ms)
        self._events: deque[tuple[int, Fraction, Fraction]] = deque()
        self._previous: tuple[Fraction, Fraction, Fraction, Fraction] | None = None

    def update(self, event_ms: int, top: tuple[Decimal, Decimal, Decimal, Decimal]) -> None:
        """Apply one strict top ``(bid price, bid qty, ask price, ask qty)`` in E order.

        Raises:
            ValueError: a value is out of range or the event is older than the previous one.
        """
        moment = _whole(event_ms, "event_ms")
        if self._events and moment < self._events[-1][0]:
            raise ValueError("events must arrive in E order")
        bid, bid_qty, ask, ask_qty = (Fraction(_source_exact(value, "top value")) for value in top)
        previous = self._previous
        self._previous = (bid, bid_qty, ask, ask_qty)
        while self._events and self._events[0][0] <= moment - self._window_ms:
            self._events.popleft()
        if previous is None:
            return
        old_bid, old_bid_qty, old_ask, old_ask_qty = previous
        flow = (
            (bid_qty if bid >= old_bid else 0)
            - (old_bid_qty if bid <= old_bid else 0)
            - (ask_qty if ask <= old_ask else 0)
            + (old_ask_qty if ask >= old_ask else 0)
        )
        self._events.append((moment, Fraction(flow), (bid_qty + ask_qty) / 2))

    def value(self, now_ms: int) -> Decimal | None:
        """The normalised OFI over (now - window, now]; None without events or depth."""
        now = _whole(now_ms, "now_ms")
        kept = [event for event in self._events if now - self._window_ms < event[0] <= now]
        if not kept:
            return None
        depth = sum((event[2] for event in kept), Fraction(0)) / len(kept)
        if depth == 0:
            return None
        return _ratio_decimal(sum((event[1] for event in kept), Fraction(0)) / depth)


class TradeFlowImbalance:
    """``(taker buy - taker sell) / (taker buy + taker sell)`` volume over a window (T027)."""

    __slots__ = ("_trades", "_window_ms")

    def __init__(self, window_ms: int) -> None:
        """An empty accumulator over ``window_ms``.

        Raises:
            ValueError: ``window_ms`` is not an integer of at least 1.
        """
        self._window_ms = _window(window_ms)
        self._trades: deque[tuple[int, Fraction]] = deque()

    def update(self, event_ms: int, qty: Decimal, taker_side: Side) -> None:
        """Add one aggTrade (the taker side is SELL when the buyer is the maker).

        Raises:
            ValueError: a value is out of range, the side is not BUY or SELL, or the trade is
                older than the previous one.
        """
        moment = _whole(event_ms, "event_ms")
        amount = Fraction(_source_exact(qty, "qty"))
        side = _taker(taker_side)
        if self._trades and moment < self._trades[-1][0]:
            raise ValueError("trades must arrive in E order")
        while self._trades and self._trades[0][0] <= moment - self._window_ms:
            self._trades.popleft()
        self._trades.append((moment, amount if side is Side.BUY else -amount))

    def value(self, now_ms: int) -> Decimal | None:
        """The imbalance in [-1, 1] over (now - window, now]; None without volume."""
        now = _whole(now_ms, "now_ms")
        kept = [signed for moment, signed in self._trades if now - self._window_ms < moment <= now]
        total = sum((abs(signed) for signed in kept), Fraction(0))
        if total == 0:
            return None
        return _ratio_decimal(sum(kept, Fraction(0)) / total)


@dataclass(slots=True)
class _Second:
    """The flow and the newest mid of one second (``mid`` starts at the carried mid)."""

    second: int
    flow: Fraction
    mid: Fraction | None


class ImpactCoefficient:
    """The price-impact coefficient (T085, Kyle-lambda style, ESTIMATE; may only tighten).

    One point per completed second: ``x`` the signed taker quote volume of that second, ``y`` the
    change of that second's newest mid against the previous second's, in bps (a second without a
    mid update has ``y = 0``). The value is the OLS slope ``(n Sxy - Sx Sy) / (n Sxx - Sx^2)`` over
    the points of the last ``window_s`` completed seconds, in bps per unit of quote volume; None
    with fewer than three points or no variation of ``x``.
    """

    __slots__ = ("_current", "_last_mid", "_points", "_window_s")

    def __init__(self, window_s: int) -> None:
        """An empty accumulator over ``window_s`` seconds.

        Raises:
            ValueError: ``window_s`` is not an integer of at least 1.
        """
        self._window_s = _whole(window_s, "window_s", 1)
        self._points: deque[tuple[int, Fraction, Fraction]] = deque()
        self._current: _Second | None = None
        self._last_mid: Fraction | None = None

    def _point(self, current: _Second) -> tuple[int, Fraction, Fraction] | None:
        if current.mid is None or self._last_mid is None:
            return None
        return (current.second, current.flow, (current.mid / self._last_mid - 1) * BPS)

    def _at(self, second: int) -> _Second:
        current = self._current
        if current is not None and second < current.second:
            raise ValueError("events must arrive in E order")
        if current is None or second > current.second:
            if current is not None:
                point = self._point(current)
                if point is not None:
                    self._points.append(point)
                    while self._points and self._points[0][0] <= second - self._window_s - 1:
                        self._points.popleft()
                if current.mid is not None:
                    self._last_mid = current.mid
            current = _Second(second, Fraction(0), self._last_mid)
            self._current = current
        return current

    def trade(self, event_ms: int, quote_qty: Decimal, taker_side: Side) -> None:
        """Add one aggTrade's quote volume with its taker side.

        Raises:
            ValueError: a value is out of range, the side is not BUY or SELL, or the trade is in
                an earlier second than the newest event.
        """
        amount = Fraction(_source_exact(quote_qty, "quote_qty"))
        side = _taker(taker_side)
        current = self._at(_whole(event_ms, "event_ms") // SECOND_MS)
        current.flow += amount if side is Side.BUY else -amount

    def mid(self, event_ms: int, mid: Decimal) -> None:
        """Set the newest strict mid.

        Raises:
            ValueError: the mid is not a finite Decimal above zero, or it is in an earlier second
                than the newest event.
        """
        level = Fraction(_source_exact(mid, "mid", positive=True))
        self._at(_whole(event_ms, "event_ms") // SECOND_MS).mid = level

    def value(self, now_ms: int) -> Decimal | None:
        """The OLS slope over the completed seconds in [now_s - window_s, now_s)."""
        second = _whole(now_ms, "now_ms") // SECOND_MS
        points = [point for point in self._points if point[0] >= second - self._window_s]
        current = self._current
        if current is not None and current.second < second:
            pending = self._point(current)
            if pending is not None and pending[0] >= second - self._window_s:
                points.append(pending)
        count = len(points)
        if count < _MIN_OLS_POINTS:
            return None
        sum_x = sum((point[1] for point in points), Fraction(0))
        sum_y = sum((point[2] for point in points), Fraction(0))
        sum_xy = sum((point[1] * point[2] for point in points), Fraction(0))
        sum_xx = sum((point[1] * point[1] for point in points), Fraction(0))
        denominator = count * sum_xx - sum_x * sum_x
        if denominator == 0:
            return None
        return _ratio_decimal((count * sum_xy - sum_x * sum_y) / denominator)


class Vpin:
    """VPIN over volume buckets (T028; Easley, Lopez de Prado and O'Hara; defensive only).

    Trades fill buckets of ``bucket_volume`` (a trade is split across a boundary); the value is
    ``sum |B - S| / (n x V)`` over the last ``buckets`` full buckets, None until they are full.
    """

    __slots__ = ("_bucket_volume", "_buckets", "_count", "_current_buy", "_current_sell")

    def __init__(self, bucket_volume: Decimal, buckets: int) -> None:
        """An empty accumulator.

        Raises:
            ValueError: the bucket volume is not above zero or ``buckets`` is below 1.
        """
        self._bucket_volume = Fraction(_exact(bucket_volume, "bucket_volume", positive=True))
        self._count = _whole(buckets, "buckets", 1)
        self._buckets: deque[Fraction] = deque(maxlen=self._count)
        self._current_buy = Fraction(0)
        self._current_sell = Fraction(0)

    def update(self, qty: Decimal, taker_side: Side) -> None:
        """Add one trade's quantity on its taker side.

        Raises:
            ValueError: the quantity is not a finite Decimal or the side is not BUY or SELL.
        """
        remaining = Fraction(_source_exact(qty, "qty"))
        side = _taker(taker_side)
        while remaining > 0:
            room = self._bucket_volume - self._current_buy - self._current_sell
            part = min(room, remaining)
            if side is Side.BUY:
                self._current_buy += part
            else:
                self._current_sell += part
            remaining -= part
            if part == room:
                self._buckets.append(abs(self._current_buy - self._current_sell))
                self._current_buy = self._current_sell = Fraction(0)

    def value(self) -> Decimal | None:
        """VPIN in [0, 1] once ``buckets`` buckets are full."""
        if len(self._buckets) < self._count:
            return None
        return _ratio_decimal(sum(self._buckets, Fraction(0)) / (self._count * self._bucket_volume))


class AbsorptionFlag(StrEnum):
    """Footprint absorption (T036): heavy aggression of one side while the price holds."""

    NONE = "NONE"
    SELL_ABSORBED = "SELL_ABSORBED"
    """Aggressive selling at least k times normal and no trade below the window's first price."""
    BUY_ABSORBED = "BUY_ABSORBED"
    """Aggressive buying at least k times normal and no trade above the window's first price."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AbsorptionParams:
    """The footprint parameters (an UNVERIFIED practitioner rule; ESTIMATE)."""

    window_s: int
    baseline_windows: int
    multiple: Decimal

    def __post_init__(self) -> None:
        """Refuse a parameter out of range."""
        _whole(self.window_s, "window_s", 1)
        _whole(self.baseline_windows, "baseline_windows", 1)
        _exact(self.multiple, "multiple", positive=True)


@dataclass(slots=True)
class _Window:
    """The aggressive volume per side and the price path of one footprint window."""

    index: int
    buy: Fraction
    sell: Fraction
    first: Fraction
    low: Fraction
    high: Fraction


class FootprintAbsorption:
    """Per completed window of ``window_s`` s: the absorption flag against the normal (the mean
    aggressive volume per side) of the last ``baseline_windows`` windows, empty windows included.

    ``flag(now_ms)`` is the flag of the window that ended last by ``now_ms``: judged when it is the
    newest window with trades, kept from the window change when it is the one before, and NONE
    when it had no trade (an empty window absorbs nothing), so an old flag never outlives its
    window."""

    __slots__ = ("_flag", "_flag_index", "_history", "_params", "_window")

    def __init__(self, params: AbsorptionParams) -> None:
        """An empty accumulator."""
        self._params = params
        self._history: deque[tuple[Fraction, Fraction]] = deque(maxlen=params.baseline_windows)
        self._window: _Window | None = None
        self._flag = AbsorptionFlag.NONE
        self._flag_index = -1

    def _judge(self, window: _Window) -> AbsorptionFlag:
        if len(self._history) < self._params.baseline_windows:
            return AbsorptionFlag.NONE
        multiple = Fraction(self._params.multiple)
        normal_buy = sum((past[0] for past in self._history), Fraction(0)) / len(self._history)
        normal_sell = sum((past[1] for past in self._history), Fraction(0)) / len(self._history)
        if normal_sell > 0 and window.sell >= multiple * normal_sell and window.low >= window.first:
            return AbsorptionFlag.SELL_ABSORBED
        if normal_buy > 0 and window.buy >= multiple * normal_buy and window.high <= window.first:
            return AbsorptionFlag.BUY_ABSORBED
        return AbsorptionFlag.NONE

    def update(self, event_ms: int, trade_price: Decimal, qty: Decimal, taker_side: Side) -> None:
        """Add one aggTrade.

        Raises:
            ValueError: a value is out of range, the side is not BUY or SELL, or the trade is in
                an earlier window than the newest one.
        """
        index = _whole(event_ms, "event_ms") // (self._params.window_s * SECOND_MS)
        level = Fraction(_source_exact(trade_price, "trade_price", positive=True))
        amount = Fraction(_source_exact(qty, "qty"))
        side = _taker(taker_side)
        window = self._window
        if window is not None and index < window.index:
            raise ValueError("trades must arrive in E order")
        if window is None or index > window.index:
            if window is not None:
                self._flag = self._judge(window)
                self._flag_index = window.index
                self._history.append((window.buy, window.sell))
                empty = min(index - window.index - 1, self._params.baseline_windows)
                self._history.extend((Fraction(0), Fraction(0)) for _ in range(empty))
            window = _Window(index, Fraction(0), Fraction(0), level, level, level)
            self._window = window
        if side is Side.BUY:
            window.buy += amount
        else:
            window.sell += amount
        window.low = min(window.low, level)
        window.high = max(window.high, level)

    def flag(self, now_ms: int) -> AbsorptionFlag:
        """The flag of the window that ended last by ``now_ms`` (NONE when it had no trade; a
        ``now_ms`` inside an earlier window than the newest trade reads at that trade).

        Raises:
            ValueError: ``now_ms`` is not a plain integer of at least zero.
        """
        current = _whole(now_ms, "now_ms") // (self._params.window_s * SECOND_MS)
        window = self._window
        if window is None:
            return AbsorptionFlag.NONE
        ended = max(current, window.index) - 1
        if ended == window.index:
            return self._judge(window)
        if ended == self._flag_index:
            return self._flag
        return AbsorptionFlag.NONE


# ---------------------------------------------------------------------------------------------
# Closed-bar series: the shared input check
# ---------------------------------------------------------------------------------------------


def _series_head(bars: Sequence[Candle], evaluated_open_ms: int) -> list[Candle]:
    """The bars opening at or before ``evaluated_open_ms``, collected in one pass over the whole
    input. Any ``Sequence`` is accepted: the head is gathered, never sliced (review r3b: a
    ``collections.deque``, the store of ``regime_v1.BarSeries``, takes integer indexes only, so
    the former ``bars[:count]`` raised TypeError on it).

    Raises:
        TypeError: an element of ``bars`` is not a ``Candle``.
        ValueError: a bar does not open strictly after the bar before it (review r2b: an unsorted
            input must not turn into a silent UNKNOWN; a repeated open time is refused too).
    """
    rows: Sequence[object] = bars
    previous: int | None = None
    head: list[Candle] = []
    for row in rows:
        if not isinstance(row, Candle):
            raise TypeError("bars must hold Candle values only")
        if previous is not None and row.open_time_ms <= previous:
            raise ValueError("bars must be in strictly ascending open time")
        previous = row.open_time_ms
        if row.open_time_ms <= evaluated_open_ms:
            head.append(row)
    return head


# ---------------------------------------------------------------------------------------------
# S5 DONCHIAN_BREAK (exact)
# ---------------------------------------------------------------------------------------------


def _donchian_window(
    head: Sequence[Candle], timeframe: Timeframe, evaluated_open_ms: int
) -> tuple[Candle, ...] | None:
    """The channel bars and the evaluated bar, oldest first, or None when one is not usable.

    ``head`` holds the bars that open at or before ``evaluated_open_ms`` in strictly ascending open
    time; its last ``DONCHIAN_BARS + 1`` must be closed bars of ``timeframe``, of one symbol and
    one price kind, opening exactly one bar length apart and ending at the evaluated bar.
    """
    if len(head) < DONCHIAN_BARS + 1:
        return None
    window = tuple(head[-(DONCHIAN_BARS + 1) :])
    evaluated = window[-1]
    length = timeframe.milliseconds
    for offset, bar in enumerate(reversed(window)):
        if (
            bar.timeframe is not timeframe
            or not bar.closed
            or bar.symbol != evaluated.symbol
            or bar.kind is not evaluated.kind
            or bar.open_time_ms != evaluated_open_ms - offset * length
        ):
            return None
    return window


def donchian_break(
    bars: Sequence[Candle], timeframe: Timeframe, evaluated_open_ms: int
) -> DonchianToken:
    """The S5 DONCHIAN_BREAK token of the closed ``timeframe`` bar opening at ``evaluated_open_ms``.

    UP when its close is strictly above the highest high of the ``DONCHIAN_BARS`` closed bars
    immediately before it, DOWN when strictly below their lowest low, INSIDE otherwise; UNKNOWN
    when that bar or one of those predecessors is missing, forming or of another timeframe, symbol
    or kind. The values of the bars opening after the evaluated one are never read.

    Raises:
        TypeError: ``timeframe`` is not a ``Timeframe`` or an element of ``bars`` is not a
            ``Candle``.
        ValueError: ``evaluated_open_ms`` is not a plain int, or ``bars`` are not in strictly
            ascending open time.
    """
    timeframe_value: object = timeframe
    if not isinstance(timeframe_value, Timeframe):
        raise TypeError("timeframe must be a Timeframe")
    moment: object = evaluated_open_ms
    if type(moment) is not int:
        raise ValueError("evaluated_open_ms must be an int")
    head = _series_head(bars, evaluated_open_ms)
    window = _donchian_window(head, timeframe_value, evaluated_open_ms)
    if window is None:
        return DonchianToken.UNKNOWN
    channel, close = window[:-1], window[-1].close
    if close > max(bar.high for bar in channel):
        return DonchianToken.UP
    if close < min(bar.low for bar in channel):
        return DonchianToken.DOWN
    return DonchianToken.INSIDE


# ---------------------------------------------------------------------------------------------
# OP7-C knowledge part 1: closed-bar candle and bar primitives (exact, zero-weight DATA)
# ---------------------------------------------------------------------------------------------

BAR_PRIMITIVES_VERSION: Final = "bar-primitives/1"
"""NIS-C00 (BATCH-3.md 5.1): "versioned thresholds frozen before any backtest". Every constant of
this section belongs to version 1; a changed number is a new version, never an edit in place."""
ATR_REFERENCE_PERIOD: Final = 14
"""NIS-C00 7.0 A ATRr and W5-P04 ``A``: Wilder ATR(14) through the bar before the evaluated one."""
ATR_WINDOW_BARS: Final = 150
"""Engineering bound, no document id (as ``regime_v1.ADX_WINDOW_BARS``): ATRr runs over the last
150 clean bars before the evaluated one only. A replay gives the same value whatever older history
the input holds only when at least 150 clean bars precede the evaluated one (a clean run of 151);
the seed's weight is then below 1e-4. With fewer (state OK starts at 21 predecessors) the Wilder
seed depends on where the input starts, so a caller passes every clean bar it holds, up to 150
before the evaluated one, for live and backtest parity (review r3b)."""
BAR_REFERENCE_BARS: Final = 20
"""NIS-C00 7.0 A: BREF is the median body of the 20 prior bars and the hygiene reference window is
20 bars; W5-P04 ``N_b`` = 20 for rng_pct."""
PRIMITIVE_SPAN_BARS: Final = BAR_REFERENCE_BARS + 2
"""The clean span one bar needs: itself, its 20 window bars, and the bar before the oldest of
them, whose close is the oldest window bar's ``C(t-1)`` in its true range (ours; a stricter reading
of the 20-bar window, never a looser one)."""
MIN_CLEAN_BARS: Final = 50
"""NIS-C00 7.0 A hygiene: NO_TRADE for new entries (master prompt section 55) until 50
clean bars exist."""
DOJI_RANGE_SHARE: Final = Fraction("0.10")
"""NIS-C00 7.0 A DOJI: R > 0, B <= min(0.10 R, 0.25 BREF) and R >= 0.3 ATRr."""
DOJI_BODY_SHARE: Final = Fraction("0.25")
"""NIS-C00 7.0 A DOJI: the 0.25 BREF body bound."""
DOJI_MIN_ATR: Final = Fraction("0.3")
"""NIS-C00 7.0 A DOJI: R >= 0.3 ATRr."""
SMALL_BODY_SHARE: Final = Fraction("0.5")
"""NIS-C00 7.0 A SMALL: not DOJI and B <= 0.5 BREF."""
LONG_BODY_SHARE: Final = Fraction("1.3")
"""NIS-C00 7.0 A LONG: B >= 1.3 BREF and B >= 0.5 R."""
LONG_RANGE_SHARE: Final = Fraction("0.5")
"""NIS-C00 7.0 A LONG: B >= 0.5 R."""
XLONG_BODY_SHARE: Final = Fraction("2.0")
"""NIS-C00 7.0 A XLONG: B >= 2.0 BREF."""
NEAR_EXTREME_SHARE: Final = Fraction("0.15")
"""NIS-C00 7.0 A NEARHI: H - C <= 0.15 R; NEARLO: C - L <= 0.15 R."""
EQ_TICKS: Final = 2
"""NIS-C00 7.0 A EQ(x, y): |x - y| <= max(2 ticks, 0.05 ATRr)."""
EQ_ATR_SHARE: Final = Fraction("0.05")
"""NIS-C00 7.0 A EQ: the 0.05 ATRr arm."""
EPS_O_TICKS: Final = 1
"""NIS-C00 7.0 A eps_o = max(tick, 0.02 ATRr)."""
EPS_O_ATR_SHARE: Final = Fraction("0.02")
"""NIS-C00 7.0 A eps_o: the 0.02 ATRr arm."""
BUF_TICKS: Final = 2
"""NIS-C00 7.0 A buf = max(2 ticks, 0.2 ATRr)."""
BUF_ATR_SHARE: Final = Fraction("0.2")
"""NIS-C00 7.0 A buf: the 0.2 ATRr arm."""
UMBRELLA_SHADOW_BODY: Final = Fraction("2.0")
"""NIS-C00 7.0 A UMBRELLA: D >= 2.0 B, U <= 0.10 R, D >= 0.55 R, R >= 0.75 ATRr, not DOJI;
INV_UMBRELLA mirrors it with R >= 0.8 ATRr."""
UMBRELLA_OTHER_SHADOW_SHARE: Final = Fraction("0.10")
"""NIS-C00 7.0 A UMBRELLA: U <= 0.10 R (INV_UMBRELLA: D <= 0.10 R)."""
UMBRELLA_SHADOW_RANGE_SHARE: Final = Fraction("0.55")
"""NIS-C00 7.0 A UMBRELLA: D >= 0.55 R (INV_UMBRELLA: U >= 0.55 R)."""
UMBRELLA_MIN_ATR: Final = Fraction("0.75")
"""NIS-C00 7.0 A UMBRELLA: R >= 0.75 ATRr."""
INV_UMBRELLA_MIN_ATR: Final = Fraction("0.8")
"""NIS-C00 7.0 A INV_UMBRELLA: R >= 0.8 ATRr."""
DATA_CHECK_JUMP_ATR: Final = Fraction("0.5")
"""NIS-C00 7.0 A: any |O_t - C_(t-1)| > 0.5 ATRr goes through the data check first (C06 step 3)."""
CLV_TR_JUMP_ATR: Final = Fraction("0.1")
"""W5-P04: CLV_TR is used whenever |O - C_(t-1)| > 0.1 A."""
RANGE_NARROW_PCT: Final = Fraction("0.2")
"""W5-P04: rng_pct NARROW at most 0.2, WIDE at least 0.8."""
RANGE_WIDE_PCT: Final = Fraction("0.8")
"""W5-P04: rng_pct WIDE at least 0.8."""
CLOSE_LOW_CLV: Final = Fraction("0.33")
"""W5-P04: close LOW when the close location in use (CLV, or CLV_TR on a jump bar) is at most
0.33, HIGH when it is at least 0.67, MID otherwise."""
CLOSE_HIGH_CLV: Final = Fraction("0.67")
"""W5-P04: close HIGH when the close location in use is at least 0.67."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CandleAnatomy:
    """NIS-C00 7.0 A, one bar in price units, exact: R = H - L, B = |C - O|, U = H - max(O, C),
    D = min(O, C) - L, TOP = max(O, C), BOT = min(O, C), M = (O + C) / 2 and the colour."""

    bar_range: Fraction
    body: Fraction
    upper_shadow: Fraction
    lower_shadow: Fraction
    top: Fraction
    bottom: Fraction
    mid: Fraction
    colour: CandleColour


@dataclass(frozen=True, slots=True, kw_only=True)
class CandleClasses:
    """NIS-C00 7.0 A: the reference scales and what is measured against them.

    ``atr_ref`` (ATRr) and ``body_ref`` (BREF) come from the bars before the evaluated one only.
    ``sizes`` and ``shapes`` are None when either scale is zero (ours: a comparison against a zero
    scale is vacuous, a flat-bodied bar would be XLONG); ``near_high`` and ``near_low`` are None on
    a zero range (CANON E11: a zero range has no close location). The tolerances are prices.
    """

    atr_ref: Fraction
    body_ref: Fraction
    sizes: frozenset[CandleSize] | None
    shapes: frozenset[CandleShape] | None
    near_high: bool | None
    near_low: bool | None
    eq_tolerance: Fraction
    eps_o: Fraction
    buf: Fraction
    data_check: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class BarRanges:
    """W5-P04 (= VSA-P0 + HS1-P01), distances in ATR units (``A`` = ATRr), shares and classes.

    ``true_range_up_atr`` (TRu = H - C_(t-1)) and ``true_range_down_atr`` (TRd = C_(t-1) - L) are
    both given and keep their sign; the caller picks the one of its context. The ATR-unit values
    are None when ATRr is zero; ``clv`` is None on a zero range (CANON E11 wins over W5-P04's
    0.5); ``clv_tr`` is None unless |O - C_(t-1)| > 0.1 A. ``close_location`` is the one W5-P04
    uses ("CLV_TR ... used whenever |O - C_(t-1)| > 0.1 A"): ``clv_tr`` on such a jump bar,
    ``clv`` on any other, and None on a zero range even where ``clv_tr`` is measured (CANON E11
    and VSA-P0's ZERO_RANGE: a zero-range bar has no close location and holds back every rule
    over it); ``close_class`` is the class of ``close_location``. ``taker_net`` (2 x taker-buy
    base volume / base volume - 1) is None on a zero volume and on a bar whose taker-buy volume
    exceeds its volume (an impossible bar, net above 1: a data check here, review r3b; the Candle
    validation itself is Phase 3's).
    """

    range_atr: Fraction | None
    true_range_atr: Fraction | None
    true_range_up_atr: Fraction | None
    true_range_down_atr: Fraction | None
    clv: Fraction | None
    clv_tr: Fraction | None
    close_location: Fraction | None
    range_pct: Fraction
    range_class: RangeClass
    close_class: CloseClass | None
    outside: bool
    inside: bool
    direction: BarDirection
    taker_net: Fraction | None


@dataclass(frozen=True, slots=True, kw_only=True)
class BarPrimitives:
    """The candle and bar primitives of one closed bar (zero-weight DATA, never a trade signal).

    ``state`` is OK when the bar and its ``PRIMITIVE_SPAN_BARS - 1`` predecessors are clean; then
    ``anatomy``, ``classes`` and ``ranges`` are set, otherwise all three are None. ``clean_bars``
    counts the clean bars ending at the evaluated one in every state.
    """

    open_time_ms: int
    state: BarState
    clean_bars: int
    anatomy: CandleAnatomy | None
    classes: CandleClasses | None
    ranges: BarRanges | None
    version: str = BAR_PRIMITIVES_VERSION
    label: ValueLabel = ValueLabel.EXACT

    @property
    def clean_for_entries(self) -> bool:
        """NIS-C00 7.0 A hygiene: at least ``MIN_CLEAN_BARS`` clean bars. False keeps the symbol
        in NO_TRADE for new entries; True authorises nothing."""
        return self.clean_bars >= MIN_CLEAN_BARS


@dataclass(frozen=True, slots=True)
class _Prices:
    open_price: Fraction
    high: Fraction
    low: Fraction
    close: Fraction


def _prices(bar: Candle) -> _Prices:
    return _Prices(Fraction(bar.open), Fraction(bar.high), Fraction(bar.low), Fraction(bar.close))


def _clean_run(head: Sequence[Candle], timeframe: Timeframe, evaluated_open_ms: int) -> int:
    """How many bars at the end of ``head`` (strictly ascending) form one clean series ending at
    the evaluated bar: closed TRADE bars of ``timeframe`` and of the evaluated bar's symbol, each
    opening exactly one bar length before the next (a gap, a forming bar or any other bar between
    them ends the run)."""
    if not head:
        return 0
    symbol = head[-1].symbol
    expected = evaluated_open_ms
    count = 0
    for bar in reversed(head):
        if (
            bar.open_time_ms != expected
            or bar.timeframe is not timeframe
            or bar.kind is not CandleKind.TRADE
            or not bar.closed
            or bar.symbol != symbol
        ):
            break
        count += 1
        expected -= timeframe.milliseconds
    return count


def _true_range(bar: _Prices, previous_close: Fraction) -> Fraction:
    """Wilder's true range against the close before (W5-P04 ``TR``)."""
    return max(bar.high, previous_close) - min(bar.low, previous_close)


def _wilder_atr(bars: Sequence[_Prices]) -> Fraction:
    """Wilder's ATR(14) of contiguous ``bars`` (oldest first, at least 14), exact.

    The recursion of ``risk_stats.wilder_atr``: the first true range is ``high - low``, the seed
    the mean of the first 14, then ``(atr x 13 + tr) / 14``; without its 50-digit rounding.
    """
    spans = [bars[0].high - bars[0].low]
    spans.extend(_true_range(bar, earlier.close) for earlier, bar in pairwise(bars))
    period = ATR_REFERENCE_PERIOD
    level = sum(spans[:period], Fraction(0)) / period
    for span in spans[period:]:
        level = (level * (period - 1) + span) / period
    return level


def _anatomy(bar: _Prices) -> CandleAnatomy:
    top = max(bar.open_price, bar.close)
    bottom = min(bar.open_price, bar.close)
    colour = CandleColour.NEITHER
    if bar.close > bar.open_price:
        colour = CandleColour.WHITE
    elif bar.close < bar.open_price:
        colour = CandleColour.BLACK
    return CandleAnatomy(
        bar_range=bar.high - bar.low,
        body=top - bottom,
        upper_shadow=bar.high - top,
        lower_shadow=bottom - bar.low,
        top=top,
        bottom=bottom,
        mid=(bar.open_price + bar.close) / 2,
        colour=colour,
    )


def _shapes(anatomy: CandleAnatomy, atr: Fraction, *, doji: bool) -> frozenset[CandleShape]:
    size, body = anatomy.bar_range, anatomy.body
    upper, lower = anatomy.upper_shadow, anatomy.lower_shadow
    shapes: set[CandleShape] = set()
    if doji:
        return frozenset(shapes)
    if (
        lower >= UMBRELLA_SHADOW_BODY * body
        and upper <= UMBRELLA_OTHER_SHADOW_SHARE * size
        and lower >= UMBRELLA_SHADOW_RANGE_SHARE * size
        and size >= UMBRELLA_MIN_ATR * atr
    ):
        shapes.add(CandleShape.UMBRELLA)
    if (
        upper >= UMBRELLA_SHADOW_BODY * body
        and lower <= UMBRELLA_OTHER_SHADOW_SHARE * size
        and upper >= UMBRELLA_SHADOW_RANGE_SHARE * size
        and size >= INV_UMBRELLA_MIN_ATR * atr
    ):
        shapes.add(CandleShape.INV_UMBRELLA)
    return frozenset(shapes)


def _scaled_classes(
    anatomy: CandleAnatomy, atr: Fraction, body_ref: Fraction
) -> tuple[frozenset[CandleSize], frozenset[CandleShape]]:
    """The size classes and shapes against positive scales (NIS-C00 7.0 A)."""
    size, body = anatomy.bar_range, anatomy.body
    doji = (
        size > 0
        and body <= min(DOJI_RANGE_SHARE * size, DOJI_BODY_SHARE * body_ref)
        and size >= DOJI_MIN_ATR * atr
    )
    sizes: set[CandleSize] = set()
    if doji:
        sizes.add(CandleSize.DOJI)
    elif body <= SMALL_BODY_SHARE * body_ref:
        sizes.add(CandleSize.SMALL)
    if body >= LONG_BODY_SHARE * body_ref and body >= LONG_RANGE_SHARE * size:
        sizes.add(CandleSize.LONG)
    if body >= XLONG_BODY_SHARE * body_ref:
        sizes.add(CandleSize.XLONG)
    return frozenset(sizes), _shapes(anatomy, atr, doji=doji)


def _candle_classes(
    anatomy: CandleAnatomy,
    bar: _Prices,
    previous_close: Fraction,
    scales: tuple[Fraction, Fraction],
    tick: Fraction,
) -> CandleClasses:
    atr, body_ref = scales
    size = anatomy.bar_range
    sizes: frozenset[CandleSize] | None = None
    shapes: frozenset[CandleShape] | None = None
    if atr > 0 and body_ref > 0:
        sizes, shapes = _scaled_classes(anatomy, atr, body_ref)
    near_high: bool | None = None
    near_low: bool | None = None
    if size > 0:
        near_high = bar.high - bar.close <= NEAR_EXTREME_SHARE * size
        near_low = bar.close - bar.low <= NEAR_EXTREME_SHARE * size
    return CandleClasses(
        atr_ref=atr,
        body_ref=body_ref,
        sizes=sizes,
        shapes=shapes,
        near_high=near_high,
        near_low=near_low,
        eq_tolerance=max(EQ_TICKS * tick, EQ_ATR_SHARE * atr),
        eps_o=max(EPS_O_TICKS * tick, EPS_O_ATR_SHARE * atr),
        buf=max(BUF_TICKS * tick, BUF_ATR_SHARE * atr),
        data_check=abs(bar.open_price - previous_close) > DATA_CHECK_JUMP_ATR * atr,
    )


def _per_atr(distance: Fraction, atr: Fraction) -> Fraction | None:
    return distance / atr if atr > 0 else None


def _range_class(range_pct: Fraction) -> RangeClass:
    if range_pct <= RANGE_NARROW_PCT:
        return RangeClass.NARROW
    if range_pct >= RANGE_WIDE_PCT:
        return RangeClass.WIDE
    return RangeClass.NORMAL


def _close_class(clv: Fraction) -> CloseClass:
    if clv <= CLOSE_LOW_CLV:
        return CloseClass.LOW
    if clv >= CLOSE_HIGH_CLV:
        return CloseClass.HIGH
    return CloseClass.MID


def _bar_direction(close: Fraction, previous_close: Fraction) -> BarDirection:
    if close > previous_close:
        return BarDirection.UP
    if close < previous_close:
        return BarDirection.DOWN
    return BarDirection.UNCHANGED


def _range_pct(true_range: Fraction, window_ranges: Sequence[Fraction]) -> Fraction:
    """The percentile rank of ``true_range`` among the window's true ranges: (below + equal / 2)
    / N (ours: the cards give no tie rule; with it a bar equal to all its predecessors is 0.5)."""
    below = sum(1 for item in window_ranges if item < true_range)
    equal = sum(1 for item in window_ranges if item == true_range)
    return Fraction(2 * below + equal, 2 * len(window_ranges))


def _taker_net(volume: Decimal, taker_buy: Decimal) -> Fraction | None:
    """W5-P04 net = 2 x taker-buy base volume / base volume - 1, in [-1, 1]; None on a zero volume
    and on a taker-buy volume above the volume (review r3b: such a bar gave a net above 1 reported
    as EXACT DATA)."""
    if volume <= 0 or taker_buy > volume:
        return None
    return 2 * Fraction(taker_buy) / Fraction(volume) - 1


def _bar_ranges(
    bar: _Prices,
    previous: _Prices,
    atr: Fraction,
    window_ranges: Sequence[Fraction],
    flow: tuple[Decimal, Decimal],
) -> BarRanges:
    true_range = _true_range(bar, previous.close)
    size = bar.high - bar.low
    clv = (bar.close - bar.low) / size if size > 0 else None
    clv_tr = None
    if abs(bar.open_price - previous.close) > CLV_TR_JUMP_ATR * atr:
        # |O - C_(t-1)| > 0 here, and the true range spans both, so it is above zero.
        clv_tr = (bar.close - min(bar.low, previous.close)) / true_range
    # W5-P04: CLV_TR is the close location in use on a jump bar, CLV on any other; a zero range
    # (clv None) has none at all, even where CLV_TR is measured (CANON E11, VSA-P0 ZERO_RANGE).
    close_location = clv if clv is None or clv_tr is None else clv_tr
    range_pct = _range_pct(true_range, window_ranges)
    volume, taker_buy = flow
    return BarRanges(
        range_atr=_per_atr(size, atr),
        true_range_atr=_per_atr(true_range, atr),
        true_range_up_atr=_per_atr(bar.high - previous.close, atr),
        true_range_down_atr=_per_atr(previous.close - bar.low, atr),
        clv=clv,
        clv_tr=clv_tr,
        close_location=close_location,
        range_pct=range_pct,
        range_class=_range_class(range_pct),
        close_class=None if close_location is None else _close_class(close_location),
        outside=bar.high > previous.high and bar.low < previous.low,
        inside=bar.high <= previous.high and bar.low >= previous.low,
        direction=_bar_direction(bar.close, previous.close),
        taker_net=_taker_net(volume, taker_buy),
    )


def bar_primitives(
    bars: Sequence[Candle], timeframe: Timeframe, evaluated_open_ms: int, *, tick: Decimal
) -> BarPrimitives:
    """The NIS-C00 7.0 A and W5-P04 primitives of the closed ``timeframe`` trade bar opening at
    ``evaluated_open_ms``, exact; ``tick`` is the symbol's PRICE_FILTER tickSize.

    Reference scales use the bars before the evaluated one only: ATRr is Wilder's ATR(14) over the
    last ``ATR_WINDOW_BARS`` clean bars before it, BREF the median body and rng_pct the true-range
    percentile of the ``BAR_REFERENCE_BARS`` bars before it. The values of the bars opening after
    the evaluated one are never read. State UNKNOWN when the evaluated bar is absent, or it or one
    of its ``PRIMITIVE_SPAN_BARS - 1`` predecessors is missing, forming, of another symbol or
    timeframe, or not a TRADE bar, where that bar takes the series' slot; a bar of another symbol
    or kind BESIDE a series bar repeats its open time and is refused (ValueError), never voided
    (review r3b). INSUFFICIENT when the clean run reaches the oldest bar of the input first
    (warm-up). A zero-volume bar, or one whose taker-buy volume exceeds its volume, voids only the
    taker net. ATRr replays exactly only with 150 clean bars before the evaluated one
    (``ATR_WINDOW_BARS``). Any ``Sequence`` of bars is accepted, a ``deque`` included.

    Not here (BATCH-3.md 5.1, BATCH-5.md 6.4, CANON.md E12): relative volume RV/VREF (CANON E12 R1,
    NIS-C00 VREF and W5-P02 give three different baselines; the lead's PLAN record decides);
    ``open_loc`` (REJECT, W5P2-84); the TA-Lib reference arm (a new dependency); candle patterns
    (Lab, the T163 ledger).

    Raises:
        TypeError: ``timeframe`` is not a ``Timeframe`` or an element of ``bars`` is not a
            ``Candle``.
        ValueError: ``evaluated_open_ms`` is not a plain int, ``tick`` is not a finite Decimal
            above zero, or ``bars`` are not in strictly ascending open time (a repeated open time
            included, whatever the symbol or kind of the two bars).
    """
    timeframe_value: object = timeframe
    if not isinstance(timeframe_value, Timeframe):
        raise TypeError("timeframe must be a Timeframe")
    moment: object = evaluated_open_ms
    if type(moment) is not int:
        raise ValueError("evaluated_open_ms must be an int")
    unit = Fraction(_source_exact(tick, "tick", positive=True))
    head = _series_head(bars, evaluated_open_ms)
    clean = _clean_run(head, timeframe_value, evaluated_open_ms)
    if clean < PRIMITIVE_SPAN_BARS:
        warm_up = 0 < clean == len(head)
        return BarPrimitives(
            open_time_ms=evaluated_open_ms,
            state=BarState.INSUFFICIENT if warm_up else BarState.UNKNOWN,
            clean_bars=clean,
            anatomy=None,
            classes=None,
            ranges=None,
        )
    span = [_prices(bar) for bar in head[-min(clean, ATR_WINDOW_BARS + 1) :]]
    bar, previous = span[-1], span[-2]
    window = span[-(BAR_REFERENCE_BARS + 1) : -1]
    atr = _wilder_atr(span[:-1])
    body_ref = _median([abs(item.close - item.open_price) for item in window])
    window_ranges = [
        _true_range(item, earlier.close)
        for earlier, item in pairwise(span[-PRIMITIVE_SPAN_BARS:-1])
    ]
    evaluated = head[-1]
    anatomy = _anatomy(bar)
    return BarPrimitives(
        open_time_ms=evaluated_open_ms,
        state=BarState.OK,
        clean_bars=clean,
        anatomy=anatomy,
        classes=_candle_classes(anatomy, bar, previous.close, (atr, body_ref), unit),
        ranges=_bar_ranges(
            bar, previous, atr, window_ranges, (evaluated.volume, evaluated.taker_buy_volume)
        ),
    )


# ---------------------------------------------------------------------------------------------
# OP7-C knowledge part 6: NIS-C01 context gates (exact, zero-weight DATA)
# ---------------------------------------------------------------------------------------------

BAR_CONTEXT_VERSION: Final = "bar-context/1"
"""NIS-C00 (BATCH-3.md 5.1) as ``BAR_PRIMITIVES_VERSION``: every constant of this section belongs
to version 1, frozen before any backtest; a changed number is a new version."""
CONTEXT_MOVE_BARS: Final = 7
"""NIS-C01 7.0 B T1: the move C[s-1] - C[s-8] spans 7 bars."""
CONTEXT_MOVE_ATR: Final = Fraction(1)
"""NIS-C01 7.0 B T1: CTX_DN when the move is at most -1.0 ATRr, CTX_UP when it is at least 1.0."""
CONTEXT_EMA_PERIOD: Final = 20
"""NIS-C01 7.0 B T1 and EXT: EMA20 of the closes."""
RSI_PERIOD: Final = 14
"""NIS-C01 7.0 B EXT: RSI14 (Wilder)."""
RSI_SCALE: Final = Fraction(100)
"""The RSI scale, 0 .. 100."""
RSI_HIGH: Final = Fraction(70)
"""NIS-C01 7.0 B EXT_UP: RSI14 >= 70."""
RSI_LOW: Final = Fraction(30)
"""NIS-C01 7.0 B EXT_DN: RSI14 <= 30."""
EXTENSION_GAP_ATR: Final = Fraction(2)
"""NIS-C01 7.0 B EXT_UP: (C[s-1] - EMA20) / ATRr >= 2; EXT_DN: <= -2."""
EFFICIENCY_BARS: Final = 20
"""NIS-C01 7.0 B RANGE: the efficiency ratio over 20 bars (20 close changes, 21 closes)."""
RANGE_EFFICIENCY: Final = Fraction("0.30")
"""NIS-C01 7.0 B RANGE: ER20 < 0.30."""
EXTREME_BARS: Final = 50
"""NIS-C01 7.0 B EXT and RANGE: the 50-bar high and low, of the bars s-50 .. s-1."""
RANGE_EDGE_ATR: Final = Fraction("0.25")
"""NIS-C01 7.0 B RANGE: a reversal counts in a range only at an edge, its pattern's high within
0.25 ATRr of the 50-bar high for tops (the low and the 50-bar low for bottoms)."""
MAJOR_EMA_PERIOD: Final = 50
"""NIS-C01 7.0 B major trend: EMA50 of the higher-timeframe closes."""
MAJOR_SLOPE_BARS: Final = 3
"""NIS-C01 7.0 B major trend: EMA50 rising (falling) over 3 HTF bars, read as EMA50[h] against
EMA50[h-3] (ours: the slope over the span, as the card's T3 arm reads "EMA20 slope over 5 bars")."""
MAJOR_TIMEFRAME: Final = MappingProxyType(
    {Timeframe.M15: Timeframe.H4, Timeframe.H1: Timeframe.H4, Timeframe.H4: Timeframe.D1}
)
"""NIS-C01 7.0 B: 15m -> 4h, 1h -> 4h, 4h -> 1d. The card's 1d -> 1w has no row: ``Timeframe``
has no 1w member, so a 1d major trend is UNKNOWN; the card names no other timeframe, so theirs is
UNKNOWN too."""
CONTEXT_WINDOW_BARS: Final = ATR_WINDOW_BARS
"""Engineering default, no document id (the prefix rule of ``ATR_WINDOW_BARS``): ATRr, EMA20 and
RSI14 run over the last 150 clean bars up to s-1 only. With at least 150 such bars a replay gives
the same values whatever older history the input holds (seed weights: EMA20 (19/21)^130 and RSI14
(13/14)^135, both below 1e-4); with fewer, the seeds depend on where the input starts, so a caller
passes every clean bar it holds, up to 150, for live and backtest parity."""
MAJOR_WINDOW_BARS: Final = 300
"""Engineering default, no document id (the same prefix rule): EMA50 runs over the last 300 clean
higher-timeframe bars ending at the last completed one only; with all 300 the seed weight is
(49/51)^250, below 1e-4, and a replay is exact whatever older history the input holds."""
CONTEXT_MIN_BARS: Final = EXTREME_BARS
"""The clean bars up to s-1 a reading needs: the longest card window, the 50-bar high and low
(EMA20 needs 20, ER20 21, the move 8, ATR(14) 14); it is also NIS-C00's 50 clean bars."""
MAJOR_MIN_BARS: Final = MAJOR_EMA_PERIOD + MAJOR_SLOPE_BARS
"""The clean higher-timeframe bars ending at the last completed one a major reading needs: EMA50
formed at h-3."""

_FRACTION_ZERO: Final = Fraction(0)


@dataclass(frozen=True, slots=True, kw_only=True)
class ContextValues:
    """NIS-C01 7.0 B, primary T1, read at the evaluated bar s from the clean bars up to s-1 only,
    exact (zero-weight DATA: it never opens a trade, sets a size or reaches a score).

    ``close`` is C[s-1]; ``atr_ref`` is ATRr, the ATR ``bar_primitives`` gives the bar s;
    ``move_atr`` is (C[s-1] - C[s-8]) / ATRr; ``ema20`` is EMA20[s-1]; ``ema_gap_atr`` is (C[s-1] -
    EMA20) / ATRr; ``rsi14`` is Wilder's RSI(14) at s-1, None when no close of the window changed;
    ``efficiency`` is ER20, |C[s-1] - C[s-21]| over the sum of the 20 absolute close changes, 0 on a
    zero path (as ``regime_v1``'s ER10); ``high_50`` and ``low_50`` are the highest high and lowest
    low of s-50 .. s-1; ``top_distance_atr`` and ``bottom_distance_atr`` are the edge distances of
    the close, (high_50 - C[s-1]) / ATRr and (C[s-1] - low_50) / ATRr; ``edge_tolerance`` is 0.25
    ATRr in price. The ATR-unit values are None when ATRr is zero (a flat window). ``context`` is
    CTX_DN, CTX_UP, RANGE or NEITHER. ``ext_up`` and ``ext_down`` are the EXT components met
    (RSI, EMA_GAP) whatever the context: EXT_UP is CTX_UP with one of them, or with the pattern's
    high at or above ``high_50``, which only the pattern consumer can tell (EXT_DN mirrors it).
    """

    atr_ref: Fraction
    close: Fraction
    move_atr: Fraction | None
    ema20: Fraction
    ema_gap_atr: Fraction | None
    rsi14: Fraction | None
    efficiency: Fraction
    high_50: Fraction
    low_50: Fraction
    top_distance_atr: Fraction | None
    bottom_distance_atr: Fraction | None
    edge_tolerance: Fraction
    context: MarketContext
    ext_up: frozenset[ExtensionArm]
    ext_down: frozenset[ExtensionArm]

    def at_top_edge(self, pattern_high: Decimal) -> bool:
        """NIS-C01 7.0 B RANGE edge for tops: the pattern's high (the consumer's) within 0.25 ATRr
        of the 50-bar high, |pattern_high - high_50| <= ``edge_tolerance`` (ours: the literal
        "within", on either side). A flag of the reading only; it authorises nothing.

        Raises:
            ValueError: ``pattern_high`` is not a finite Decimal of at least zero.
        """
        price = Fraction(_source_exact(pattern_high, "pattern_high"))
        return abs(price - self.high_50) <= self.edge_tolerance

    def at_bottom_edge(self, pattern_low: Decimal) -> bool:
        """The mirror of ``at_top_edge``: |pattern_low - low_50| <= ``edge_tolerance``.

        Raises:
            ValueError: ``pattern_low`` is not a finite Decimal of at least zero.
        """
        price = Fraction(_source_exact(pattern_low, "pattern_low"))
        return abs(price - self.low_50) <= self.edge_tolerance


@dataclass(frozen=True, slots=True, kw_only=True)
class MajorReading:
    """NIS-C01 7.0 B major trend from the last completed higher-timeframe bar h only, exact.

    ``timeframe`` and ``open_time_ms`` (h) are None when the signal timeframe has no higher one
    (``MAJOR_TIMEFRAME``). ``state`` is OK when h and its ``MAJOR_MIN_BARS - 1`` predecessors are
    clean higher-timeframe TRADE bars of the symbol of the clean bar s-1; then ``close`` (C[h]),
    ``ema50`` (EMA50[h]), ``ema50_before`` (EMA50[h-3]) and ``trend`` are set, otherwise all four
    are None. ``clean_bars`` counts the clean higher-timeframe bars ending at h when the signal's
    clean s-1 bar identifies the same symbol; without that anchor it is zero.
    """

    timeframe: Timeframe | None
    open_time_ms: int | None
    state: BarState
    clean_bars: int
    close: Fraction | None
    ema50: Fraction | None
    ema50_before: Fraction | None
    trend: MajorTrend | None


@dataclass(frozen=True, slots=True, kw_only=True)
class BarContext:
    """The NIS-C01 context of the evaluated bar s (zero-weight DATA, never a trade signal).

    ``state`` is OK when the bar s-1 and its ``CONTEXT_MIN_BARS - 1`` predecessors are clean; then
    ``values`` is set, otherwise it is None. ``clean_bars`` counts the clean bars ending at s-1 in
    every state; a bar opening strictly between s-1 and s makes that run unclean. ``major`` is
    read on its own and has its own state.
    """

    open_time_ms: int
    state: BarState
    clean_bars: int
    values: ContextValues | None
    major: MajorReading
    version: str = BAR_CONTEXT_VERSION
    label: ValueLabel = ValueLabel.EXACT


def _ema_levels(values: Sequence[Fraction], period: int) -> list[Fraction]:
    """EMA(``period``) of ``values`` (oldest first, at least ``period``) at each value from the
    ``period``-th on, exact, with the TA-Lib-documented seed: the mean of the first ``period``
    values, then E + 2 / (period + 1) x (value - E)."""
    weight = Fraction(2, period + 1)
    level = sum(values[:period], _FRACTION_ZERO) / period
    levels = [level]
    for value in values[period:]:
        level += weight * (value - level)
        levels.append(level)
    return levels


def _wilder_rsi(closes: Sequence[Fraction]) -> Fraction | None:
    """Wilder's RSI(14) at the last of ``closes`` (oldest first, at least 15), exact, with the
    TA-Lib-documented seed: the means of the first 14 gains and losses, then (A x 13 + x) / 14 for
    each; 100 x gains / (gains + losses), None when both are zero (no close changed)."""
    changes = [after - before for before, after in pairwise(closes)]
    period = RSI_PERIOD
    gains = [max(change, _FRACTION_ZERO) for change in changes]
    losses = [max(-change, _FRACTION_ZERO) for change in changes]
    gain = sum(gains[:period], _FRACTION_ZERO) / period
    loss = sum(losses[:period], _FRACTION_ZERO) / period
    for up, down in zip(gains[period:], losses[period:], strict=True):
        gain = (gain * (period - 1) + up) / period
        loss = (loss * (period - 1) + down) / period
    total = gain + loss
    return None if total == 0 else RSI_SCALE * gain / total


def _efficiency_ratio(closes: Sequence[Fraction]) -> Fraction:
    """ER20: the net change of the last 21 closes over the sum of their 20 absolute changes, 0 on
    a zero path (as ``regime_v1``'s ER10)."""
    window = closes[-(EFFICIENCY_BARS + 1) :]
    path = sum((abs(after - before) for before, after in pairwise(window)), _FRACTION_ZERO)
    if path == 0:
        return _FRACTION_ZERO
    return abs(window[-1] - window[0]) / path


def _market_context(
    move: Fraction | None, close: Fraction, ema: Fraction, efficiency: Fraction
) -> MarketContext:
    if move is not None and move <= -CONTEXT_MOVE_ATR and close < ema:
        return MarketContext.CTX_DN
    if move is not None and move >= CONTEXT_MOVE_ATR and close > ema:
        return MarketContext.CTX_UP
    if efficiency < RANGE_EFFICIENCY:
        return MarketContext.RANGE
    return MarketContext.NEITHER


def _extension_arms(
    rsi: Fraction | None, gap: Fraction | None
) -> tuple[frozenset[ExtensionArm], frozenset[ExtensionArm]]:
    """The EXT components met on the up side and on the down side."""
    up: set[ExtensionArm] = set()
    down: set[ExtensionArm] = set()
    if rsi is not None and rsi >= RSI_HIGH:
        up.add(ExtensionArm.RSI)
    if rsi is not None and rsi <= RSI_LOW:
        down.add(ExtensionArm.RSI)
    if gap is not None and gap >= EXTENSION_GAP_ATR:
        up.add(ExtensionArm.EMA_GAP)
    if gap is not None and gap <= -EXTENSION_GAP_ATR:
        down.add(ExtensionArm.EMA_GAP)
    return frozenset(up), frozenset(down)


def _context_values(run: Sequence[Candle]) -> ContextValues:
    """The reading of ``run``, the clean bars up to s-1 (oldest first, at least
    ``CONTEXT_MIN_BARS``)."""
    window = [_prices(bar) for bar in run[-CONTEXT_WINDOW_BARS:]]
    closes = [bar.close for bar in window]
    atr = _wilder_atr(window)
    close = closes[-1]
    ema = _ema_levels(closes, CONTEXT_EMA_PERIOD)[-1]
    gap = _per_atr(close - ema, atr)
    move = _per_atr(close - closes[-(CONTEXT_MOVE_BARS + 1)], atr)
    rsi = _wilder_rsi(closes)
    efficiency = _efficiency_ratio(closes)
    extremes = window[-EXTREME_BARS:]
    high = max(bar.high for bar in extremes)
    low = min(bar.low for bar in extremes)
    ext_up, ext_down = _extension_arms(rsi, gap)
    return ContextValues(
        atr_ref=atr,
        close=close,
        move_atr=move,
        ema20=ema,
        ema_gap_atr=gap,
        rsi14=rsi,
        efficiency=efficiency,
        high_50=high,
        low_50=low,
        top_distance_atr=_per_atr(high - close, atr),
        bottom_distance_atr=_per_atr(close - low, atr),
        edge_tolerance=RANGE_EDGE_ATR * atr,
        context=_market_context(move, close, ema, efficiency),
        ext_up=ext_up,
        ext_down=ext_down,
    )


def _major_trend(close: Fraction, level: Fraction, before: Fraction) -> MajorTrend:
    if close > level > before:
        return MajorTrend.MAJ_UP
    if close < level < before:
        return MajorTrend.MAJ_DN
    return MajorTrend.MAJ_FLAT


def _major_reading(
    htf_bars: Sequence[Candle], timeframe: Timeframe, evaluated_open_ms: int, symbol: str | None
) -> MajorReading:
    """The major trend of ``symbol`` at s from ``htf_bars``, ending at the last completed higher
    bar h; ``symbol`` is None when the bar s-1 is not clean (no symbol to read for)."""
    higher = MAJOR_TIMEFRAME.get(timeframe)
    if higher is None:
        _series_head(htf_bars, evaluated_open_ms)  # the input checks run on every call
        return MajorReading(
            timeframe=None,
            open_time_ms=None,
            state=BarState.UNKNOWN,
            clean_bars=0,
            close=None,
            ema50=None,
            ema50_before=None,
            trend=None,
        )
    length = higher.milliseconds
    last = evaluated_open_ms // length * length - length
    head = _series_head(htf_bars, last)
    clean = 0 if symbol is None else _clean_run(head, higher, last)
    if clean and head[-1].symbol != symbol:
        clean = 0
    if clean < MAJOR_MIN_BARS:
        warm_up = 0 < clean == len(head)
        return MajorReading(
            timeframe=higher,
            open_time_ms=last,
            state=BarState.INSUFFICIENT if warm_up else BarState.UNKNOWN,
            clean_bars=clean,
            close=None,
            ema50=None,
            ema50_before=None,
            trend=None,
        )
    closes = [Fraction(bar.close) for bar in head[-min(clean, MAJOR_WINDOW_BARS) :]]
    levels = _ema_levels(closes, MAJOR_EMA_PERIOD)
    close, level, before = closes[-1], levels[-1], levels[-1 - MAJOR_SLOPE_BARS]
    return MajorReading(
        timeframe=higher,
        open_time_ms=last,
        state=BarState.OK,
        clean_bars=clean,
        close=close,
        ema50=level,
        ema50_before=before,
        trend=_major_trend(close, level, before),
    )


def bar_context(
    bars: Sequence[Candle],
    timeframe: Timeframe,
    evaluated_open_ms: int,
    *,
    htf_bars: Sequence[Candle],
) -> BarContext:
    """The NIS-C01 context (BATCH-3.md 7.0 B, primary T1) of the ``timeframe`` bar s opening at
    ``evaluated_open_ms``, read from the closed bars up to s-1 only, exact.

    From ``bars``: the clean run ending at the bar s-1 (opening at ``evaluated_open_ms`` minus one
    bar length): closed TRADE bars of ``timeframe`` and of one symbol, one bar length apart. The
    reading needs ``CONTEXT_MIN_BARS`` of them: CTX_DN when (C[s-1] - C[s-8]) / ATRr <= -1.0 and
    C[s-1] < EMA20[s-1], CTX_UP mirrored; otherwise RANGE when ER20 < 0.30, else NEITHER; the EXT
    components (RSI14 >= 70 / <= 30, (C[s-1] - EMA20) / ATRr >= 2 / <= -2), the 50-bar high and
    low, the edge distances of the close in ATRr and the 0.25 ATRr edge tolerance (``ContextValues``
    holds the edge test of a pattern's own high or low). ATRr is Wilder's ATR(14) of
    ``bar_primitives`` over the last ``CONTEXT_WINDOW_BARS`` clean bars; EMA20 and RSI14 run over
    the same window. State UNKNOWN when s-1 is absent, or it or a bar of the needed run is missing,
    forming, of another symbol or timeframe, or not a TRADE bar, or when any bar opens strictly
    between s-1 and s; INSUFFICIENT when the clean run reaches the oldest input bar (warm-up).

    From ``htf_bars``, the major trend: the higher timeframe of ``MAJOR_TIMEFRAME``, its last
    completed bar h (the newest one closing before s opens), and the ``MAJOR_MIN_BARS`` clean
    higher-timeframe TRADE bars ending at h, of the symbol of the clean bar s-1: MAJ_UP when C[h] >
    EMA50[h] and EMA50[h] > EMA50[h-3], MAJ_DN mirrored, else MAJ_FLAT; EMA50 runs over the last
    ``MAJOR_WINDOW_BARS`` of them. A 1d signal (1w bars do not exist here) and a timeframe the card
    does not map read UNKNOWN. Reading major at s is this implementation's interpretation of
    the card; a consumer deciding at a later bar must read again at that bar, using its then-last
    completed higher-timeframe bar.

    Never read for values: the bar s and every bar after it, every bar opening after s-1, and
    every higher-timeframe bar after h (the forming one, even marked closed, as in a stored
    backtest series). A stray bar strictly between s-1 and s voids the context, consistently with
    ``bar_primitives`` at s. Both inputs must open in strictly ascending time; any ``Sequence``
    is accepted.

    Seeds and windows (engineering defaults): EMA(n) is seeded with the mean of its first n
    closes, RSI14 with the means of its first 14 gains and losses (the TA-Lib-documented seeds);
    the readings replay exactly only with ``CONTEXT_WINDOW_BARS`` clean bars up to s-1 and
    ``MAJOR_WINDOW_BARS`` clean higher-timeframe bars up to h (the prefix rule of
    ``ATR_WINDOW_BARS``). The TA-Lib comparison is OPEN (PLAN AMENDMENT
    EXTERNAL-COMPONENTS-20261107, P10 TA-Lib indicators: a pinned adapter or comparison oracle must
    still prove formula, seed and warm-up agreement); the RSI with no close change (None here) and
    ER20 on a zero path (0 here) are among the cases it must settle.

    Not here (BATCH-3.md 7.0 B): the counted arms T2 (pivot structure), T3 (EMA20 slope) and T4
    (Caginalp-Laurent) and the ungated variant (Strategy Lab arms in the T163 ledger); the action
    mapping (OPEN, REDUCE, EXIT, TIGHTEN: Lab, it needs a pattern and a position); the pattern-high
    EXT component (the pattern consumer's).

    Raises:
        TypeError: ``timeframe`` is not a ``Timeframe`` or an element of ``bars`` or
            ``htf_bars`` is not a ``Candle``.
        ValueError: ``evaluated_open_ms`` is not a plain int, or ``bars`` or ``htf_bars`` are not
            in strictly ascending open time (a repeated open time included).
    """
    timeframe_value: object = timeframe
    if not isinstance(timeframe_value, Timeframe):
        raise TypeError("timeframe must be a Timeframe")
    moment: object = evaluated_open_ms
    if type(moment) is not int:
        raise ValueError("evaluated_open_ms must be an int")
    last = evaluated_open_ms - timeframe_value.milliseconds
    head = _series_head(bars, evaluated_open_ms - 1)
    clean = _clean_run(head, timeframe_value, last)
    symbol = head[-1].symbol if clean else None
    major = _major_reading(htf_bars, timeframe_value, evaluated_open_ms, symbol)
    if clean < CONTEXT_MIN_BARS:
        warm_up = 0 < clean == len(head)
        return BarContext(
            open_time_ms=evaluated_open_ms,
            state=BarState.INSUFFICIENT if warm_up else BarState.UNKNOWN,
            clean_bars=clean,
            values=None,
            major=major,
        )
    return BarContext(
        open_time_ms=evaluated_open_ms,
        state=BarState.OK,
        clean_bars=clean,
        values=_context_values(head[-clean:]),
        major=major,
    )


# ---------------------------------------------------------------------------------------------
# Cross-section and scan rows
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Breadth:
    """Universe breadth (CIQ-REG-04): how many of the given pairs rose over 15 min."""

    rising: int
    falling: int
    known: int
    share_rising: Fraction | None


def market_breadth(features: Iterable[KlineFeatures]) -> Breadth:
    """The breadth of ``features`` by the sign of ``r_15m`` (a None is not counted)."""
    rising = falling = known = 0
    for row in features:
        if row.r_15m is None:
            continue
        known += 1
        if row.r_15m > 0:
            rising += 1
        elif row.r_15m < 0:
            falling += 1
    return Breadth(
        rising=rising,
        falling=falling,
        known=known,
        share_rising=Fraction(rising, known) if known else None,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanRow:
    """One pair's newest features with their age at the snapshot time."""

    features: KlineFeatures
    age_ms: int
    fresh: bool

    @property
    def symbol(self) -> str:
        """The pair."""
        return self.features.symbol


def merge_features(
    previous: Mapping[str, KlineFeatures], changed: Mapping[str, KlineFeatures]
) -> Mapping[str, KlineFeatures]:
    """The newest features per pair: ``changed`` replaces, every other pair is CARRIED.

    Raises:
        ValueError: a key differs from its features' symbol, or a change is older than the row
            it replaces.
    """
    merged = dict(previous)
    for symbol, row in changed.items():
        if row.symbol != symbol:
            raise ValueError("a key differs from its features' symbol")
        old = merged.get(symbol)
        if old is not None and row.as_of_ms < old.as_of_ms:
            raise ValueError("a change is older than the row it replaces")
        merged[symbol] = row
    return MappingProxyType(dict(sorted(merged.items())))


def scan_rows(
    latest: Mapping[str, KlineFeatures],
    now_ms: int,
    max_age_ms: int = DEFAULT_ROW_MAX_AGE_MS,
) -> tuple[ScanRow, ...]:
    """Every pair's row at ``now_ms`` in symbol order: age, and fresh when the age is at most
    ``max_age_ms`` and the state is OK. A row stamped after ``now_ms`` (its E leads the
    offset-corrected clock) has age 0; it never aborts the snapshot.

    Raises:
        ValueError: ``now_ms`` or the bound is not a plain integer of at least zero.
    """
    now = _whole(now_ms, "now_ms")
    bound = _whole(max_age_ms, "max_age_ms")
    rows: list[ScanRow] = []
    for symbol in sorted(latest):
        row = latest[symbol]
        age = max(now - row.as_of_ms, 0)
        rows.append(
            ScanRow(
                features=row,
                age_ms=age,
                fresh=age <= bound and row.state is FeatureState.OK,
            )
        )
    return tuple(rows)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanSnapshot:
    """Every pair's row at ``as_of_ms`` and the breadth of the FRESH rows (plan 4.2)."""

    as_of_ms: int
    rows: tuple[ScanRow, ...]
    breadth: Breadth
    label: ValueLabel = ValueLabel.SCAN_GRADE


def scan_snapshot(
    latest: Mapping[str, KlineFeatures],
    now_ms: int,
    max_age_ms: int = DEFAULT_ROW_MAX_AGE_MS,
) -> ScanSnapshot:
    """The snapshot of ``latest`` at ``now_ms``: ``scan_rows`` and the breadth of the fresh rows
    (a stale row never counts in the breadth).

    Raises:
        ValueError: as ``scan_rows``.
    """
    rows = scan_rows(latest, now_ms, max_age_ms)
    return ScanSnapshot(
        as_of_ms=now_ms,
        rows=rows,
        breadth=market_breadth(row.features for row in rows if row.fresh),
    )


# ---------------------------------------------------------------------------------------------
# The float boundary: the surge tests and the scan shares, handed on as Decimal (plan PLN-3)
# ---------------------------------------------------------------------------------------------


def scan_decimal(value: float) -> Decimal:
    """A scan-grade feature as a ``Decimal`` at 1E-9 (the exact double, rounded half-even once).

    Raises:
        ValueError: ``value`` is not a finite float.
    """
    exact = Decimal(_signed(value, "value"))
    return exact.quantize(FEATURE_QUANTUM, rounding=ROUND_HALF_EVEN, context=_DECIMAL)


def scan_price(value: Decimal) -> Decimal:
    """Preserve the exact source price, without a binary-float round trip.

    Raises:
        ValueError: ``value`` is not a finite Decimal above zero.
    """
    return _source_exact(value, "value", positive=True)


def _optional(value: float | None) -> Decimal | None:
    return None if value is None else scan_decimal(value)


def _bound(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError(f"{name} must be a finite Decimal of at least zero")
    return value


def _direction(value: float) -> SurgeKind:
    return SurgeKind.PUMP if value > 0 else SurgeKind.DUMP


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeTest:
    """The SurgeDetector's two tests on one push, judged here on the scan-grade floats against
    exact ``Decimal`` thresholds, with the values surge.py records (1E-9) and the push's price.

    ``alarm`` is the direction when ``|z_60| >= k_alarm`` and ``VR_60 >= m_alarm`` (by the sign of
    ``z_60``), None when the test is false; ``alarm_known`` is False when z_60, VR_60 or r_60s is
    missing (the test cannot be judged). ``record`` is the direction when ``|z_60| >= pump_sigma``
    and ``|r_60s| >= min_move`` (by the sign of ``r_60s``); ``record_known`` is False when z_60 or
    r_60s is missing.
    """

    alarm: SurgeKind | None
    alarm_known: bool
    record: SurgeKind | None
    record_known: bool
    price: Decimal
    z_60: Decimal | None
    vr_60: Decimal | None
    r_60s: Decimal | None
    label: ValueLabel = ValueLabel.SCAN_GRADE


def surge_test(
    features: KlineFeatures,
    *,
    k_alarm: Decimal,
    m_alarm: Decimal,
    pump_sigma: Decimal,
    min_move: Decimal,
) -> SurgeTest:
    """The alarm and record tests of one push (exact comparisons of the doubles with the
    thresholds; no rounding before a comparison).

    Raises:
        ValueError: a threshold is not a finite Decimal of at least zero.
    """
    k, m = _bound(k_alarm, "k_alarm"), _bound(m_alarm, "m_alarm")
    sigma, move = _bound(pump_sigma, "pump_sigma"), _bound(min_move, "min_move")
    z_60, vr_60, r_60s = features.z_60, features.vr_60, features.r_60s
    alarm_known = z_60 is not None and vr_60 is not None and r_60s is not None
    record_known = z_60 is not None and r_60s is not None
    alarm = record = None
    if z_60 is not None and vr_60 is not None and r_60s is not None:
        held = Decimal(abs(z_60)) >= k and Decimal(vr_60) >= m
        alarm = _direction(z_60) if held else None
    if z_60 is not None and r_60s is not None:
        moved = Decimal(abs(z_60)) >= sigma and Decimal(abs(r_60s)) >= move
        record = _direction(r_60s) if moved else None
    return SurgeTest(
        alarm=alarm,
        alarm_known=alarm_known,
        record=record,
        record_known=record_known,
        price=scan_price(features.close),
        z_60=_optional(z_60),
        vr_60=_optional(vr_60),
        r_60s=_optional(r_60s),
    )


Share = Decimal | FeatureState
"""A share in [0, 1] at 1E-9, or the state that says why it is missing."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanShares:
    """The scout's scan-grade attention shares of one pair (UNCALIBRATED ramps), for scan_rank:
    volatility from ``|z_60|``, volume from ``VR_60``, liquidity from the 24 h quote volume, funding
    from ``|r|`` and OI from the 1 h change."""

    volatility: Share
    volume: Share
    liquidity: Share
    funding: Share
    open_interest: Share
    label: ValueLabel = ValueLabel.UNCALIBRATED


def _share(value: float, low: Decimal, high: Decimal) -> Decimal:
    bottom, top = float(low), float(high)
    return scan_decimal(min(1.0, max(0.0, (value - bottom) / (top - bottom))))


def scan_shares(
    features: KlineFeatures | None,
    *,
    fresh: bool,
    ticker: TickerFeatures | None = None,
    mark: MarkFeatures | None = None,
    open_interest: OpenInterestChange | None = None,
) -> ScanShares:
    """The shares of one pair. A row that is not ``fresh`` gives STALE for every share (M10-25);
    an input that is absent gives MISSING, a feature that cannot be formed INSUFFICIENT_DATA."""
    if not fresh:
        stale = FeatureState.STALE
        return ScanShares(
            volatility=stale, volume=stale, liquidity=stale, funding=stale, open_interest=stale
        )
    missing, insufficient = FeatureState.MISSING, FeatureState.INSUFFICIENT_DATA
    volatility: Share = missing
    volume: Share = missing
    liquidity: Share = missing
    funding: Share = missing
    interest: Share = missing
    if features is not None:
        z_60, vr_60 = features.z_60, features.vr_60
        volatility = (
            insufficient if z_60 is None else _share(abs(z_60), Decimal(0), VOLATILITY_FULL_Z)
        )
        volume = insufficient if vr_60 is None else _share(vr_60, *VOLUME_RAMP)
    if ticker is not None and ticker.quote_volume_24h > 0:
        liquidity = _share(
            scan_log(_ratio_float(Fraction(ticker.quote_volume_24h) / Fraction(LIQUIDITY_UNIT_USD)))
            / LN10,
            *LIQUIDITY_DECADES,
        )
    if mark is not None:
        funding = _share(abs(mark.funding_rate), Decimal(0), FUNDING_FULL_RATE)
    if open_interest is not None:
        change = open_interest.change_1h
        interest = (
            insufficient if change is None else _share(abs(change), Decimal(0), OI_FULL_CHANGE)
        )
    return ScanShares(
        volatility=volatility,
        volume=volume,
        liquidity=liquidity,
        funding=funding,
        open_interest=interest,
    )
