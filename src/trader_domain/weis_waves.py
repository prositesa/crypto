"""Weis waves: the W5-P01 wave-volume builder with the WYK-F03 wave effort (VWV-P02) (L0).

"How far did each swing of the closes travel, how long did it take and how much volume did it
carry?" CANON E12 R3: W5-P01 (VWV-P02) is THE wave-volume builder; an ATR zigzag is only a
variant. Exact ``Decimal`` over closed 1m TRADE bars of one symbol; every reading is DATA with zero
weight until calibrated (PLAN OP7, REQ-10-25).

* Inputs: closed contiguous 1m bars (close ``c_t``, base and quote volume ``v_t``, taker-buy
  volume ``tb_t``, open time). The caller supplies as DATA, never read here: ``ATR_d`` per bar,
  the Wilder ATR(14) of 1d klines through the last completed UTC day (``build_waves`` takes it as
  a map from the UTC day's open time; the day boundary is used only for this scale, waves never
  reset at it); ``tick``; and ``cost_rt`` = 2 x taker fee + 2 x the slippage bucket, both from
  configuration.
* Reversal size ``R_w = max(k_R x ATR_d, m_tick x tick, m_cost x c_t x cost_rt)``, computed when
  wave w starts and frozen for that wave: the first wave starts at the first close, every other
  wave at the bar that confirmed the wave before it, with that bar's close and ATR_d. The coarse
  scale runs the same rules with ``R_c = c_mult x`` the same formula at its own wave starts.
  Defaults k_R 0.08, m_tick 3, m_cost 2, c_mult 2.5 (W5-P01; the search grids are Phase 12's).
* State per scale: direction d, extreme close E at bar e, previous extreme E0 at bar e0, the
  confirmed sums Vc (volume, quote volume, taker-buy volume, active bars, the wick extremes) and
  the held sums Vp of the same quantities. Update on each closed bar t, for d = up (down mirrors):
  (1) ``c_t >= E``: E = c_t, e = t, Vc += Vp + v_t, Vp = 0; an equal close holds the extreme
  (p.143). (2) Else ``E - c_t >= R_w``: the up-wave {start e0+1, end e, confirm t, from E0 to E,
  volume Vc} is complete; a down-wave starts with E0 = E, e0 = e, E = c_t, e = t, Vc = Vp + v_t,
  Vp = 0 and a new R. (3) Else Vp += v_t. So held volume joins whichever wave moves next.
* Initialisation: the direction is unknown until the first close at least R (frozen at the first
  bar) away from the first close; then the first wave runs from the first close under the rules
  above. That first wave is DISCARDED at its completion, never emitted: its start is not an
  extreme. Its volume is every bar from the first one through its extreme e.
* Wave record (W5-P01 614-622; field names in snake case: ``r_id`` is R_id, ``len_r`` is len_R):
  dir, ``r_id`` (the content id of the formula tag, the scale, k_R, m_tick, m_cost, c_mult for the
  coarse scale, tick and cost_rt: one reading), scale, the frozen ``r`` and ``atr_d``,
  ``len_px = |E - E0|``, ``len_pct = 100 x len_px / E0`` (percent of the start price; the W5-P02
  percentile rank of the same name is not built here), ``len_atr = len_px / atr_d``,
  ``len_r = len_px / r``, ``dur_bars = e - e0`` (``dur_min`` equals it on 1m bars), ``active_min``
  (bars with v > 0), ``vol`` and ``vol_quote``, ``tb_share = sum tb / sum v`` and
  ``net = 2 x tb_share - 1`` (None on a wave without volume), ``vol_per_min = vol / dur_min``,
  ``pace`` (the share of the bars in (e0, e] that set or held the extreme: the starting bar and
  every rule (1) bar), ``speed = len_atr / dur_min`` and ``hl_ext`` (the highest high over
  (e0, e] for an up-wave, the lowest low for a down-wave). ER is omitted: it needs the W5-P02
  vol_norm, which is blocked by the relative-volume baseline reading (CANON E12 R1).
* Ratios are the exact quotient rounded half-even to ``RATIO_PLACES`` places; every flag below
  compares exact values, never a rounded ratio.
* No look-ahead: a completed wave exists only from the close of its confirm bar (``known_ms``);
  the extreme bar e is never an event time. The running wave is a separate PROVISIONAL record
  (``ProvisionalWave``) and is never compared with a completed wave.
* Continuity: a forming bar, a bar of another symbol, kind or timeframe, a close at or below zero
  or a bar whose UTC day has no ATR_d makes the state INVALID and is not consumed; a bar that does
  not open exactly one minute after the previous consumed bar (a missing bar, a stream gap, a
  repeated or an earlier bar) makes the state INVALID and starts a new initialisation as its
  first close. ``ready`` stays False until ``READY_WAVES`` (2) new waves confirmed on each scale
  after the last (re)initialisation (M§55): every dependent rule returns NO_TRADE until then.
* WYK-F03 on CONFIRMED waves only (BATCH-7 705-716), per scale and since the last
  (re)initialisation: WV = the wave volume (the bars after the previous extreme through the
  extreme), WVbar = WV / dur_bars, WVr = WV / the median WV of the 10 waves before it (None with
  fewer, or with a zero median). For a wave w, ``same`` is the latest earlier wave of its
  direction and ``other`` the latest of the opposite direction (the only ones confirmed when w
  confirms): harmony = WV(w) > WV(other) and WV(w) >= WV(same); divergence (a) = w's extreme
  close beyond same's (higher for up, lower for down) and WV(w) < WV(same); divergence (b) =
  WV(other) > WV(w). On an up-wave these are the advance flags, on a down-wave their decline
  mirrors. Absorption: WVr >= 1.5 and len_px <= 0.5 x the median len_px of the same 10 waves.
  Dominance flip: the sign of sum WV(up) - sum WV(down) over the last 4 confirmed waves (w and
  the 3 before it) against the same sum one wave earlier; a zero sum is no dominance and never a
  flip, and a wave with fewer than 4 waves before it has None. The leg version for legs the
  zigzag has not confirmed is out of scope.

Acceptance test 1 of W5-P01, the golden replay of the book's own three-tick bond minute listing
(pp.141-143: running totals 170, 178, 201, 228 and an up-wave starting with volume 7), stays OPEN:
the book's data is third-party and is not copied into the repository. Tests 2 (the leakage
canary) and 3 (the properties) run on synthetic series with hand-computed running totals and
against an independent Fraction reference (tests/unit/scanner/oracles/wave_reference.py).

Owner document: .cache/p10-design/PLAN.md task OP7, REQ-10-25 ADOPT cards W5-P01..P03 and WYK-F03
    (DATA features with zero weight until calibrated) and its Tests (a leakage canary on every
    feature); .cache/knowledge/BATCH-5.md 6.0 (notation, event time) and 6.1 W5-P01;
    BATCH-7.md WYK-F03; CANON.md VWV-P02 and E12 R3.
Filled in: Phase 10 OP7-C knowledge part 3 (round 3, slice r3d), 2026-11-12. Decisions taken here
    (the cards give the rules, not these readings): the first wave holds every bar from the first
    one; a day without ATR_d is a data gap; the WYK-F03 history restarts with the builder; "down_i"
    of the advance flags is the down-wave just before up_i; divergence (a) compares the waves'
    extreme closes (``to_px``), not their wick extremes ``hl_ext``; the absorption length is
    len_px; a zero dominance sum is no flip; the reading id includes tick and cost_rt, so a
    configuration change of the cost bucket starts a new reading; the record's ``len_pct`` is
    the percent of the start price, while W5-P02 uses the same name for a percentile rank among
    the last N_w waves: the slice that builds W5-P02 gives its rank another name (or renames this
    field) before any consumer binds to either. Integration: slice r3c registers
    ``weis_waves`` as an exact L0 leaf in tests/architecture/rules/plans_static.py; this module
    lands after or together with r3c.

Pure L0: no I/O, no clock, no randomness, no ParamSpec (plain frozen defaults until OP12).
"""

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, DivisionByZero, Inexact, InvalidOperation, Overflow
from enum import StrEnum
from fractions import Fraction
from typing import Final, NamedTuple

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.canonical_json import content_id
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT

# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class WaveScale(StrEnum):
    """The two W5-P01 scales: BASE runs on R_w, COARSE on R_c = c_mult x R_w."""

    BASE = "BASE"
    COARSE = "COARSE"


class WaveDirection(StrEnum):
    """The direction of a wave of closes."""

    UP = "UP"
    DOWN = "DOWN"


class WavePhase(StrEnum):
    """Where one scale stands since its last (re)initialisation."""

    INVALID = "INVALID"
    """No bar consumed since the last reset."""
    SEEKING = "SEEKING"
    """The first close is known, the direction is not (no move of R yet)."""
    DISCARDING = "DISCARDING"
    """The first wave runs; it is discarded when it completes."""
    RUNNING = "RUNNING"
    """A genuine wave runs; every wave completing from now on is emitted."""


# ---------------------------------------------------------------------------------------------
# Constants (a change of any rule or frozen default is a new WAVES_FORMULA_TAG)
# ---------------------------------------------------------------------------------------------

WAVES_FORMULA_TAG: Final = "weis_waves.w5p01.1"
"""The version tag of the builder and its WYK-F03 reading; it is part of every ``r_id``."""
READING_PREFIX: Final = "wvr_"
K_R: Final = Decimal("0.08")
"""W5-P01: the ATR_d multiple of the reversal size (log grid 0.03 to 0.25, Phase 12)."""
M_TICK: Final = Decimal(3)
"""W5-P01: the tick floor of the reversal size, in ticks."""
M_COST: Final = Decimal(2)
"""W5-P01: the cost floor, in round-trip costs of the close (search 1-4, Phase 12)."""
COARSE_MULT: Final = Decimal("2.5")
"""W5-P01: the coarse scale's multiple of the reversal size (search 2-4, Phase 12)."""
READY_WAVES: Final = 2
"""W5-P01 continuity and M§55: new confirmed waves each scale needs before ``ready``."""
EFFORT_LOOKBACK: Final = 10
"""WYK-F03: the waves before the current one whose medians WVr and absorption read."""
ABSORPTION_WVR: Final = Decimal("1.5")
"""WYK-F03: the least WVr of an absorption wave."""
ABSORPTION_LEN: Final = Decimal("0.5")
"""WYK-F03: the largest length of an absorption wave, as a share of the median length."""
DOMINANCE_WAVES: Final = 4
"""WYK-F03: the confirmed waves of one dominance sum."""
RATIO_PLACES: Final = 12
"""Engineering bound, no document id: the decimal places of every reported ratio."""
MINUTE_MS: Final = 60_000
DAY_MS: Final = 86_400_000

_RATIO_SCALE: Final = 10**RATIO_PLACES
_EXACT_DIGITS: Final = 400
"""Products of three validated numbers (at most 40 digits, exponents within 30) and sums of them
fit in 400 digits; Inexact is trapped, so a result that would need rounding raises instead."""
_EXACT: Final = Context(
    prec=_EXACT_DIGITS, traps=[InvalidOperation, DivisionByZero, Overflow, Inexact]
)
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_TWO: Final = Decimal(2)
_HUNDRED: Final = Decimal(100)
_BELOW_ALL: Final = Decimal("-Infinity")
_ABOVE_ALL: Final = Decimal("Infinity")


# ---------------------------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------------------------


def _number(value: object, name: str, *, positive: bool) -> Decimal:
    if (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
        or value < 0
        or (positive and value == 0)
    ):
        bound = "positive" if positive else "non-negative"
        raise ValueError(f"{name} must be a {bound} finite Decimal")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class WaveParams:
    """The W5-P01 reversal parameters (plain frozen values until OP12 binds ParamSpecs)."""

    k_r: Decimal = K_R
    m_tick: Decimal = M_TICK
    m_cost: Decimal = M_COST
    coarse_mult: Decimal = COARSE_MULT

    def __post_init__(self) -> None:
        """Refuse a k_R that is not positive, negative floors and a coarse multiple below 1."""
        _number(self.k_r, "k_r", positive=True)
        _number(self.m_tick, "m_tick", positive=False)
        _number(self.m_cost, "m_cost", positive=False)
        if _number(self.coarse_mult, "coarse_mult", positive=True) < _ONE:
            raise ValueError("coarse_mult must be at least 1")


DEFAULT_PARAMS: Final = WaveParams()


def _scale(value: object) -> WaveScale:
    if not isinstance(value, WaveScale):
        raise TypeError("scale must be a WaveScale")
    return value


def _params(value: object) -> WaveParams:
    if not isinstance(value, WaveParams):
        raise TypeError("params must be WaveParams")
    return value


def reading_id(params: WaveParams, scale: WaveScale, tick: Decimal, cost_rt: Decimal) -> str:
    """``wvr_`` + the content id of the formula tag, the scale and every input of its R formula
    but the data (ATR_d and the close): k_R, m_tick, m_cost, c_mult (coarse only), tick, cost_rt.

    Raises:
        TypeError: ``params`` or ``scale`` has the wrong type.
        ValueError: ``tick`` is not a positive or ``cost_rt`` not a non-negative finite Decimal.
    """
    reading: dict[str, object] = {
        "formula": WAVES_FORMULA_TAG,
        "scale": _scale(scale).value,
        "k_r": _params(params).k_r,
        "m_tick": params.m_tick,
        "m_cost": params.m_cost,
        "tick": _number(tick, "tick", positive=True),
        "cost_rt": _number(cost_rt, "cost_rt", positive=False),
    }
    if scale is WaveScale.COARSE:
        reading["coarse_mult"] = params.coarse_mult
    return content_id(READING_PREFIX, reading)


def _size(
    params: WaveParams,
    scale: WaveScale,
    atr_d: Decimal,
    tick: Decimal,
    cost_rt: Decimal,
    close: Decimal,
) -> Decimal:
    base = max(
        _EXACT.multiply(params.k_r, atr_d),
        _EXACT.multiply(params.m_tick, tick),
        _EXACT.multiply(_EXACT.multiply(params.m_cost, close), cost_rt),
    )
    if scale is WaveScale.COARSE:
        return _EXACT.multiply(params.coarse_mult, base)
    return base


def reversal_size(
    params: WaveParams,
    scale: WaveScale,
    *,
    atr_d: Decimal,
    tick: Decimal,
    cost_rt: Decimal,
    close: Decimal,
) -> Decimal:
    """W5-P01 ``R = max(k_R x atr_d, m_tick x tick, m_cost x close x cost_rt)``, times c_mult on
    the COARSE scale; exact.

    Raises:
        TypeError: ``params`` or ``scale`` has the wrong type.
        ValueError: ``atr_d``, ``tick`` or ``close`` is not a positive, or ``cost_rt`` not a
            non-negative finite Decimal.
    """
    return _size(
        _params(params),
        _scale(scale),
        _number(atr_d, "atr_d", positive=True),
        _number(tick, "tick", positive=True),
        _number(cost_rt, "cost_rt", positive=False),
        _number(close, "close", positive=True),
    )


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class WaveEffort:
    """WYK-F03 of one confirmed wave against the confirmed waves before it (see the module)."""

    wv: Decimal
    wv_bar: Decimal
    wv_r: Decimal | None
    harmony: bool | None
    divergence_a: bool | None
    divergence_b: bool | None
    absorption: bool | None
    dominance_flip: bool | None


@dataclass(frozen=True, slots=True, kw_only=True)
class WaveRecord:
    """One completed wave; it exists from ``known_ms``, the close of its confirm bar.

    ``start_open_ms`` is the open of bar e0+1, ``end_open_ms`` of the extreme bar e,
    ``confirm_open_ms`` of the bar t whose close confirmed the reversal (``confirm_px``).
    ``len_pct`` is 100 x len_px / from_px, not the W5-P02 percentile rank of the same name.
    """

    symbol: str
    scale: WaveScale
    direction: WaveDirection
    r_id: str
    r: Decimal
    atr_d: Decimal
    start_open_ms: int
    end_open_ms: int
    confirm_open_ms: int
    known_ms: int
    from_px: Decimal
    to_px: Decimal
    confirm_px: Decimal
    len_px: Decimal
    len_pct: Decimal
    len_atr: Decimal
    len_r: Decimal
    dur_bars: int
    dur_min: int
    active_min: int
    vol: Decimal
    vol_quote: Decimal
    tb_vol: Decimal
    tb_share: Decimal | None
    net: Decimal | None
    vol_per_min: Decimal
    pace: Decimal
    speed: Decimal
    hl_ext: Decimal
    effort: WaveEffort


@dataclass(frozen=True, slots=True, kw_only=True)
class ProvisionalWave:
    """The running genuine wave so far: alerts and trailing may read it, no completed-wave
    comparison ever does. ``vol`` is Vc (through the extreme bar), ``held_vol`` is Vp."""

    symbol: str
    scale: WaveScale
    direction: WaveDirection
    r_id: str
    r: Decimal
    atr_d: Decimal
    start_open_ms: int
    from_px: Decimal
    extreme_px: Decimal
    extreme_open_ms: int
    last_open_ms: int
    vol: Decimal
    held_vol: Decimal
    dur_bars: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ScaleReading:
    """One scale now. Since the last (re)initialisation the consumed volume is exactly the sum of
    the emitted waves' ``vol`` + ``provisional.vol`` + ``held_volume`` + ``discarded_volume``
    (the first wave's volume, still running while SEEKING or DISCARDING)."""

    scale: WaveScale
    phase: WavePhase
    provisional: ProvisionalWave | None
    held_volume: Decimal
    discarded_volume: Decimal
    confirmed: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WaveStep:
    """What one bar did: ``consumed`` (it entered the state), ``reset`` (it ended a state that had
    consumed bars), the waves it confirmed (BASE before COARSE) and ``ready`` after it."""

    consumed: bool
    reset: bool
    confirmed: tuple[WaveRecord, ...]
    ready: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class WaveReplay:
    """``build_waves``: every emitted wave in confirm order and both scales at the end."""

    waves: tuple[WaveRecord, ...]
    base: ScaleReading
    coarse: ScaleReading
    ready: bool
    resets: int


# ---------------------------------------------------------------------------------------------
# Arithmetic
# ---------------------------------------------------------------------------------------------


def _ratio(numerator: Decimal | int, denominator: Decimal | int) -> Decimal:
    """The exact quotient rounded half-even to ``RATIO_PLACES`` places (denominator > 0)."""
    scaled = round(Fraction(numerator) * _RATIO_SCALE / Fraction(denominator))
    return Decimal(f"{scaled}E-{RATIO_PLACES}")


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return _EXACT.divide(_EXACT.add(ordered[middle - 1], ordered[middle]), _TWO)


def _opposite(direction: WaveDirection) -> WaveDirection:
    return WaveDirection.DOWN if direction is WaveDirection.UP else WaveDirection.UP


# ---------------------------------------------------------------------------------------------
# WYK-F03
# ---------------------------------------------------------------------------------------------


class _Past(NamedTuple):
    direction: WaveDirection
    wv: Decimal
    len_px: Decimal
    to_px: Decimal


def _latest(past: Sequence[_Past], direction: WaveDirection) -> _Past | None:
    for wave in reversed(past):
        if wave.direction is direction:
            return wave
    return None


def _harmony(wave: _Past, same: _Past | None, other: _Past | None) -> bool | None:
    if same is None or other is None:
        return None
    return wave.wv > other.wv and wave.wv >= same.wv


def _divergence_a(wave: _Past, same: _Past | None) -> bool | None:
    if same is None:
        return None
    if wave.direction is WaveDirection.UP:
        beyond = wave.to_px > same.to_px
    else:
        beyond = wave.to_px < same.to_px
    return beyond and wave.wv < same.wv


def _balance(waves: Sequence[_Past]) -> Decimal:
    total = _ZERO
    for wave in waves:
        if wave.direction is WaveDirection.UP:
            total = _EXACT.add(total, wave.wv)
        else:
            total = _EXACT.subtract(total, wave.wv)
    return total


def _dominance_flip(past: Sequence[_Past], wave: _Past) -> bool | None:
    if len(past) < DOMINANCE_WAVES:
        return None
    recent = list(past)[-DOMINANCE_WAVES:]
    before = _balance(recent)
    now = _balance([*recent[1:], wave])
    if before == 0 or now == 0:
        return False
    return (before > 0) != (now > 0)


def _effort(past: Sequence[_Past], wave: _Past, dur_bars: int) -> WaveEffort:
    same = _latest(past, wave.direction)
    other = _latest(past, _opposite(wave.direction))
    window = list(past)[-EFFORT_LOOKBACK:]
    full = len(window) == EFFORT_LOOKBACK
    wv_median = _median([row.wv for row in window]) if full else None
    len_median = _median([row.len_px for row in window]) if full else None
    wv_r: Decimal | None = None
    absorption: bool | None = None
    if wv_median is not None and len_median is not None and wv_median > 0:
        wv_r = _ratio(wave.wv, wv_median)
        absorption = wave.wv >= _EXACT.multiply(
            ABSORPTION_WVR, wv_median
        ) and wave.len_px <= _EXACT.multiply(ABSORPTION_LEN, len_median)
    return WaveEffort(
        wv=wave.wv,
        wv_bar=_ratio(wave.wv, dur_bars),
        wv_r=wv_r,
        harmony=_harmony(wave, same, other),
        divergence_a=_divergence_a(wave, same),
        divergence_b=None if other is None else other.wv > wave.wv,
        absorption=absorption,
        dominance_flip=_dominance_flip(past, wave),
    )


# ---------------------------------------------------------------------------------------------
# One scale
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Tally:
    """Per-bar sums over a run of bars (a wave's span Vc, or its held bars Vp)."""

    vol: Decimal = _ZERO
    quote: Decimal = _ZERO
    taker: Decimal = _ZERO
    active: int = 0
    high: Decimal = _BELOW_ALL
    low: Decimal = _ABOVE_ALL

    def add(self, bar: Candle) -> None:
        self.vol = _EXACT.add(self.vol, bar.volume)
        self.quote = _EXACT.add(self.quote, bar.quote_volume)
        self.taker = _EXACT.add(self.taker, bar.taker_buy_volume)
        self.active += 1 if bar.volume > 0 else 0
        self.high = max(self.high, bar.high)
        self.low = min(self.low, bar.low)

    def absorb(self, other: "_Tally") -> None:
        self.vol = _EXACT.add(self.vol, other.vol)
        self.quote = _EXACT.add(self.quote, other.quote)
        self.taker = _EXACT.add(self.taker, other.taker)
        self.active += other.active
        self.high = max(self.high, other.high)
        self.low = min(self.low, other.low)


@dataclass(frozen=True, slots=True)
class _Rules:
    symbol: str
    scale: WaveScale
    r_id: str
    params: WaveParams
    tick: Decimal
    cost_rt: Decimal

    def size(self, close: Decimal, atr_d: Decimal) -> Decimal:
        return _size(self.params, self.scale, atr_d, self.tick, self.cost_rt, close)


class _Machine:
    """One scale's W5-P01 state over one contiguous run of bars. ``direction``, ``extreme`` and
    ``extreme_open`` are read only while DISCARDING or RUNNING."""

    rules: _Rules
    phase: WavePhase
    direction: WaveDirection
    r: Decimal
    atr: Decimal
    origin: Decimal
    origin_open: int
    extreme: Decimal
    extreme_open: int
    last_open: int
    wave: _Tally
    held: _Tally
    sets: int
    discarded: Decimal
    emitted: int
    history: deque[_Past]

    def __init__(self, rules: _Rules) -> None:
        self.rules = rules
        self.reset()

    def reset(self) -> None:
        self.phase = WavePhase.INVALID
        self.direction = WaveDirection.UP
        self.r = self.atr = self.origin = self.extreme = self.discarded = _ZERO
        self.origin_open = self.extreme_open = self.last_open = self.sets = self.emitted = 0
        self.wave, self.held = _Tally(), _Tally()
        self.history = deque(maxlen=EFFORT_LOOKBACK)

    def feed(self, bar: Candle, atr: Decimal) -> WaveRecord | None:
        """Consume one closed bar contiguous with the previous one (the builder checks)."""
        self.last_open = bar.open_time_ms
        if self.phase is WavePhase.INVALID:
            self.phase = WavePhase.SEEKING
            self.origin, self.origin_open = bar.close, bar.open_time_ms
            self.r, self.atr = self.rules.size(bar.close, atr), atr
            self.wave.add(bar)
            return None
        if self.phase is WavePhase.SEEKING:
            self._seek(bar)
            return None
        return self._advance(bar, atr)

    def _seek(self, bar: Candle) -> None:
        self.wave.add(bar)
        if _EXACT.subtract(bar.close, self.origin) >= self.r:
            self.direction = WaveDirection.UP
        elif _EXACT.subtract(self.origin, bar.close) >= self.r:
            self.direction = WaveDirection.DOWN
        else:
            return
        self.extreme, self.extreme_open = bar.close, bar.open_time_ms
        self.sets = 1
        self.phase = WavePhase.DISCARDING

    def _advance(self, bar: Candle, atr: Decimal) -> WaveRecord | None:
        close = bar.close
        up = self.direction is WaveDirection.UP
        if (close >= self.extreme) if up else (close <= self.extreme):
            self.wave.absorb(self.held)
            self.wave.add(bar)
            self.held = _Tally()
            self.extreme, self.extreme_open = close, bar.open_time_ms
            self.sets += 1
            return None
        if up:
            pullback = _EXACT.subtract(self.extreme, close)
        else:
            pullback = _EXACT.subtract(close, self.extreme)
        if pullback >= self.r:
            return self._reverse(bar, atr)
        self.held.add(bar)
        return None

    def _reverse(self, bar: Candle, atr: Decimal) -> WaveRecord | None:
        record: WaveRecord | None = None
        if self.phase is WavePhase.RUNNING:
            record = self._complete(bar)
        else:
            self.discarded = self.wave.vol
            self.phase = WavePhase.RUNNING
        start = self.held
        start.add(bar)
        self.origin, self.origin_open = self.extreme, self.extreme_open
        self.extreme, self.extreme_open = bar.close, bar.open_time_ms
        self.wave, self.held = start, _Tally()
        self.direction = _opposite(self.direction)
        self.r, self.atr = self.rules.size(bar.close, atr), atr
        self.sets = 1
        return record

    def _complete(self, bar: Candle) -> WaveRecord:
        up = self.direction is WaveDirection.UP
        if up:
            len_px = _EXACT.subtract(self.extreme, self.origin)
        else:
            len_px = _EXACT.subtract(self.origin, self.extreme)
        minutes = (self.extreme_open - self.origin_open) // MINUTE_MS
        tally = self.wave
        past = _Past(self.direction, tally.vol, len_px, self.extreme)
        effort = _effort(tuple(self.history), past, minutes)
        self.history.append(past)
        self.emitted += 1
        tb_share: Decimal | None = None
        net: Decimal | None = None
        if tally.vol > 0:
            tb_share = _ratio(tally.taker, tally.vol)
            net = _ratio(_EXACT.subtract(_EXACT.multiply(_TWO, tally.taker), tally.vol), tally.vol)
        return WaveRecord(
            symbol=self.rules.symbol,
            scale=self.rules.scale,
            direction=self.direction,
            r_id=self.rules.r_id,
            r=self.r,
            atr_d=self.atr,
            start_open_ms=self.origin_open + MINUTE_MS,
            end_open_ms=self.extreme_open,
            confirm_open_ms=bar.open_time_ms,
            known_ms=bar.close_time_ms,
            from_px=self.origin,
            to_px=self.extreme,
            confirm_px=bar.close,
            len_px=len_px,
            len_pct=_ratio(_EXACT.multiply(_HUNDRED, len_px), self.origin),
            len_atr=_ratio(len_px, self.atr),
            len_r=_ratio(len_px, self.r),
            dur_bars=minutes,
            dur_min=minutes,
            active_min=tally.active,
            vol=tally.vol,
            vol_quote=tally.quote,
            tb_vol=tally.taker,
            tb_share=tb_share,
            net=net,
            vol_per_min=_ratio(tally.vol, minutes),
            pace=_ratio(self.sets, minutes),
            speed=_ratio(len_px, _EXACT.multiply(self.atr, Decimal(minutes))),
            hl_ext=tally.high if up else tally.low,
            effort=effort,
        )

    def reading(self) -> ScaleReading:
        first = self.phase in {WavePhase.SEEKING, WavePhase.DISCARDING}
        provisional: ProvisionalWave | None = None
        if self.phase is WavePhase.RUNNING:
            provisional = ProvisionalWave(
                symbol=self.rules.symbol,
                scale=self.rules.scale,
                direction=self.direction,
                r_id=self.rules.r_id,
                r=self.r,
                atr_d=self.atr,
                start_open_ms=self.origin_open + MINUTE_MS,
                from_px=self.origin,
                extreme_px=self.extreme,
                extreme_open_ms=self.extreme_open,
                last_open_ms=self.last_open,
                vol=self.wave.vol,
                held_vol=self.held.vol,
                dur_bars=(self.last_open - self.origin_open) // MINUTE_MS,
            )
        return ScaleReading(
            scale=self.rules.scale,
            phase=self.phase,
            provisional=provisional,
            held_volume=self.held.vol,
            discarded_volume=self.wave.vol if first else self.discarded,
            confirmed=self.emitted,
        )


# ---------------------------------------------------------------------------------------------
# The builder
# ---------------------------------------------------------------------------------------------


class WaveBuilder:
    """The W5-P01 builder of one symbol on both scales, fed closed 1m bars one at a time."""

    def __init__(
        self,
        *,
        symbol: str,
        tick: Decimal,
        cost_rt: Decimal,
        params: WaveParams = DEFAULT_PARAMS,
    ) -> None:
        """Bind the symbol, its tick, the configured round-trip cost and the parameters.

        Raises:
            TypeError: ``params`` is not ``WaveParams``.
            ValueError: ``symbol`` is empty or not text, ``tick`` is not positive or ``cost_rt``
                is negative (or either is not a finite Decimal).
        """
        name: object = symbol
        if not isinstance(name, str) or not name:
            raise ValueError("symbol must be non-empty text")
        self._symbol = name
        self._machines = tuple(
            _Machine(
                _Rules(name, scale, reading_id(params, scale, tick, cost_rt), params, tick, cost_rt)
            )
            for scale in WaveScale
        )
        self._last_open: int | None = None

    @property
    def ready(self) -> bool:
        """True once every scale emitted ``READY_WAVES`` waves since the last reset."""
        return all(machine.emitted >= READY_WAVES for machine in self._machines)

    def reading(self, scale: WaveScale) -> ScaleReading:
        """The state of ``scale`` now.

        Raises:
            TypeError: ``scale`` is not a ``WaveScale``.
        """
        index = 0 if _scale(scale) is WaveScale.BASE else 1
        return self._machines[index].reading()

    def _usable(self, bar: Candle) -> bool:
        return (
            bar.symbol == self._symbol
            and bar.timeframe is Timeframe.M1
            and bar.kind is CandleKind.TRADE
            and bar.closed
            and bar.close > 0
        )

    def _invalidate(self) -> None:
        self._last_open = None
        for machine in self._machines:
            machine.reset()

    def step(self, bar: Candle, atr_d: Decimal | None) -> WaveStep:
        """Feed one bar with the ATR_d of its UTC day (None when the caller has none).

        Raises:
            TypeError: ``bar`` is not a ``Candle``.
            ValueError: ``atr_d`` is neither None nor a positive finite Decimal.
        """
        candle: object = bar
        if not isinstance(candle, Candle):
            raise TypeError("bar must be a Candle")
        atr = None if atr_d is None else _number(atr_d, "atr_d", positive=True)
        previous = self._last_open
        if atr is None or not self._usable(candle):
            self._invalidate()
            return WaveStep(consumed=False, reset=previous is not None, confirmed=(), ready=False)
        reset = previous is not None and candle.open_time_ms != previous + MINUTE_MS
        if reset:
            self._invalidate()
        self._last_open = candle.open_time_ms
        confirmed = tuple(
            record
            for machine in self._machines
            if (record := machine.feed(candle, atr)) is not None
        )
        return WaveStep(consumed=True, reset=reset, confirmed=confirmed, ready=self.ready)


def build_waves(
    bars: Sequence[Candle],
    *,
    symbol: str,
    atr_by_day: Mapping[int, Decimal],
    tick: Decimal,
    cost_rt: Decimal,
    params: WaveParams = DEFAULT_PARAMS,
) -> WaveReplay:
    """Replay ``bars`` (ascending open time) through a fresh ``WaveBuilder``; ``atr_by_day`` maps
    the open time of a UTC day to the ATR_d its bars use (a missing day is a data gap).

    Raises:
        TypeError: an element of ``bars`` is not a ``Candle`` or ``params`` is not WaveParams.
        ValueError: see ``WaveBuilder`` and ``WaveBuilder.step``.
    """
    rows: Sequence[object] = bars
    if not all(isinstance(bar, Candle) for bar in rows):
        raise TypeError("bars must hold Candle values only")
    builder = WaveBuilder(symbol=symbol, tick=tick, cost_rt=cost_rt, params=params)
    waves: list[WaveRecord] = []
    resets = 0
    for bar in bars:
        step = builder.step(bar, atr_by_day.get(bar.open_time_ms - bar.open_time_ms % DAY_MS))
        waves.extend(step.confirmed)
        resets += 1 if step.reset else 0
    return WaveReplay(
        waves=tuple(waves),
        base=builder.reading(WaveScale.BASE),
        coarse=builder.reading(WaveScale.COARSE),
        ready=builder.ready,
        resets=resets,
    )
