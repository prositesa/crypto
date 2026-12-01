"""Fraction reference for the W5-P01 Weis wave builder and the WYK-F03 wave effort (law L10).

Independent of ``trader_domain.weis_waves``: it imports nothing from the product. It cuts the input
into usable contiguous runs first, finds every run's pivots with a minimal loop over the closes
that keeps only the direction, the extreme and the frozen R (no volume at all), and only then
measures each wave by slicing the run's bars ``(e0, e]`` by index. Held volume is never tracked:
the slices prove that the product's running Vc / Vp bookkeeping hands every bar to the right wave.
The WYK-F03 fields are recomputed per wave from the list of earlier waves with
``statistics.median``; ratios are ``round(Fraction, 12)`` (half-even).

The rules restated (BATCH-5 6.1, BATCH-7 WYK-F03, and the decisions of the product docstring):
  * a bar is usable when it is a closed 1m TRADE bar of the symbol with a positive close and its
    UTC day has an ATR_d; an unusable bar ends the run and is dropped, a usable bar that does not
    open one minute after the run's last bar ends the run and starts the next one;
  * R at bar i = mult x max(k_R x ATR_d(i), m_tick x tick, m_cost x close(i) x cost_rt), mult 1
    (BASE) or c_mult (COARSE); the first wave's R is taken at the run's first bar, every other
    wave's at the bar that confirmed the wave before it;
  * the direction is the sign of the first close at least R from the first close; an extreme is
    extended or held by a close at or beyond it, a wave completes at the first close at least R
    back from its extreme; the first completed wave of a run is discarded;
  * a wave's bars are ``(e0, e]``; its set-or-held bars are those in ``[s, e]`` (s the bar that
    started it) whose close equals the best close of ``[s, i]``;
  * WYK-F03 per run and scale: WVr and absorption over the 10 waves before (statistics.median),
    harmony / divergence against the latest earlier wave of each direction, the dominance flip
    over the signed volume of waves [-4, -1] against [-3, 0] (a zero sum is no flip);
  * the end state: SEEKING without a direction, DISCARDING before the first completion, RUNNING
    after it; INVALID for an empty last run.
"""

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

MINUTE_MS: Final = 60_000
DAY_MS: Final = 86_400_000
PLACES: Final = 12
LOOKBACK: Final = 10
DOMINANCE: Final = 4
READY: Final = 2
ABSORB_WVR: Final = Fraction(3, 2)
ABSORB_LEN: Final = Fraction(1, 2)


@dataclass(frozen=True)
class RefBar:
    """One bar as plain data."""

    symbol: str
    kind: str
    timeframe: str
    open_ms: int
    closed: bool
    close: Fraction
    high: Fraction
    low: Fraction
    volume: Fraction
    quote: Fraction
    taker: Fraction


@dataclass(frozen=True)
class RefConfig:
    """The symbol and the inputs of the R formula."""

    symbol: str
    k_r: Fraction
    m_tick: Fraction
    m_cost: Fraction
    coarse_mult: Fraction
    tick: Fraction
    cost_rt: Fraction


@dataclass(frozen=True)
class RefOwn:
    """A wave's own fields (the product's WaveRecord without symbol, r_id and effort)."""

    scale: str
    direction: str
    r: Fraction
    atr_d: Fraction
    start_open_ms: int
    end_open_ms: int
    confirm_open_ms: int
    known_ms: int
    from_px: Fraction
    to_px: Fraction
    confirm_px: Fraction
    len_px: Fraction
    len_pct: Fraction
    len_atr: Fraction
    len_r: Fraction
    dur_bars: int
    dur_min: int
    active_min: int
    vol: Fraction
    vol_quote: Fraction
    tb_vol: Fraction
    tb_share: Fraction | None
    net: Fraction | None
    vol_per_min: Fraction
    pace: Fraction
    speed: Fraction
    hl_ext: Fraction


@dataclass(frozen=True)
class RefEffort:
    """WYK-F03 of one emitted wave."""

    wv: Fraction
    wv_bar: Fraction
    wv_r: Fraction | None
    harmony: bool | None
    divergence_a: bool | None
    divergence_b: bool | None
    absorption: bool | None
    dominance_flip: bool | None


@dataclass(frozen=True)
class RefWave:
    """One emitted wave."""

    own: RefOwn
    effort: RefEffort


@dataclass(frozen=True)
class RefTail:
    """One scale at the end of the input."""

    phase: str
    held: Fraction
    discarded: Fraction
    provisional_vol: Fraction | None
    provisional_r: Fraction | None
    confirmed: int


@dataclass(frozen=True)
class RefResult:
    """Every emitted wave in confirm order (BASE before COARSE at one bar) and the end state."""

    waves: tuple[RefWave, ...]
    tails: Mapping[str, RefTail]
    ready: bool
    resets: int


@dataclass(frozen=True)
class _Pivot:
    """A completed wave of one run: bars (e0, e], started at s, confirmed at t, with R and ATR."""

    sign: int
    e0: int
    s: int
    e: int
    t: int
    r: Fraction
    atr: Fraction


@dataclass(frozen=True)
class _Open:
    """The wave still running at the end of a run (sign 0 while no direction is known)."""

    sign: int
    e0: int
    e: int
    r: Fraction


type Run = list[tuple[RefBar, Fraction]]


def _usable(bar: RefBar, config: RefConfig) -> bool:
    return (
        bar.symbol == config.symbol
        and bar.kind == "TRADE"
        and bar.timeframe == "1m"
        and bar.closed
        and bar.close > 0
    )


def _runs(
    bars: Sequence[RefBar], atr_by_day: Mapping[int, Fraction], config: RefConfig
) -> tuple[list[Run], int]:
    """The usable contiguous runs (the last one may be empty) and the count of ended runs."""
    runs: list[Run] = [[]]
    ended = 0
    for bar in bars:
        atr = atr_by_day.get(bar.open_ms // DAY_MS * DAY_MS)
        current = runs[-1]
        if atr is None or not _usable(bar, config):
            if current:
                ended += 1
                runs.append([])
            continue
        if current and bar.open_ms != current[-1][0].open_ms + MINUTE_MS:
            ended += 1
            runs.append([])
        runs[-1].append((bar, atr))
    return runs, ended


def _size(run: Run, index: int, config: RefConfig, mult: Fraction) -> Fraction:
    bar, atr = run[index]
    by_atr = config.k_r * atr
    by_tick = config.m_tick * config.tick
    by_cost = config.m_cost * bar.close * config.cost_rt
    return mult * max(by_atr, by_tick, by_cost)


def _pivots(run: Run, config: RefConfig, mult: Fraction) -> tuple[list[_Pivot], _Open]:
    """The minimal loop: direction, extreme and frozen R only."""
    closes = [bar.close for bar, _ in run]
    r, atr, sign = _size(run, 0, config, mult), run[0][1], 0
    e0 = s = e = 0
    pivots: list[_Pivot] = []
    for i in range(1, len(closes)):
        if sign == 0:
            if abs(closes[i] - closes[0]) >= r:
                sign = 1 if closes[i] > closes[0] else -1
                e = i
        elif sign * (closes[i] - closes[e]) >= 0:
            e = i
        elif sign * (closes[e] - closes[i]) >= r:
            pivots.append(_Pivot(sign, e0, s, e, i, r, atr))
            sign, e0, s, e = -sign, e, i, i
            r, atr = _size(run, i, config, mult), run[i][1]
    return pivots, _Open(sign, e0, e, r)


def _set_or_held(closes: Sequence[Fraction], pivot: _Pivot) -> int:
    best = max if pivot.sign > 0 else min
    return sum(1 for i in range(pivot.s, pivot.e + 1) if closes[i] == best(closes[pivot.s : i + 1]))


def _share(numerator: Fraction, volume: Fraction) -> Fraction | None:
    return round(numerator / volume, PLACES) if volume else None


def _measure(run: Run, scale: str, pivot: _Pivot) -> RefOwn:
    """The wave's own fields from its slice (bars (e0, e])."""
    bars = [bar for bar, _ in run]
    span = bars[pivot.e0 + 1 : pivot.e + 1]
    vol = sum((bar.volume for bar in span), Fraction(0))
    taker = sum((bar.taker for bar in span), Fraction(0))
    start, end = bars[pivot.e0].close, bars[pivot.e].close
    length = abs(end - start)
    minutes = (bars[pivot.e].open_ms - bars[pivot.e0].open_ms) // MINUTE_MS
    sets = _set_or_held([bar.close for bar in bars], pivot)
    return RefOwn(
        scale=scale,
        direction="UP" if pivot.sign > 0 else "DOWN",
        r=pivot.r,
        atr_d=pivot.atr,
        start_open_ms=span[0].open_ms,
        end_open_ms=bars[pivot.e].open_ms,
        confirm_open_ms=bars[pivot.t].open_ms,
        known_ms=bars[pivot.t].open_ms + MINUTE_MS - 1,
        from_px=start,
        to_px=end,
        confirm_px=bars[pivot.t].close,
        len_px=length,
        len_pct=round(100 * length / start, PLACES),
        len_atr=round(length / pivot.atr, PLACES),
        len_r=round(length / pivot.r, PLACES),
        dur_bars=pivot.e - pivot.e0,
        dur_min=minutes,
        active_min=sum(1 for bar in span if bar.volume > 0),
        vol=vol,
        vol_quote=sum((bar.quote for bar in span), Fraction(0)),
        tb_vol=taker,
        tb_share=_share(taker, vol),
        net=_share(2 * taker - vol, vol),
        vol_per_min=round(vol / minutes, PLACES),
        pace=round(Fraction(sets, minutes), PLACES),
        speed=round(length / (pivot.atr * minutes), PLACES),
        hl_ext=max(bar.high for bar in span) if pivot.sign > 0 else min(bar.low for bar in span),
    )


def _signed(waves: Sequence[RefOwn]) -> Fraction:
    return sum((w.vol if w.direction == "UP" else -w.vol for w in waves), Fraction(0))


def _flip(earlier: Sequence[RefOwn], wave: RefOwn) -> bool | None:
    if len(earlier) < DOMINANCE:
        return None
    before = _signed(earlier[-DOMINANCE:])
    now = _signed([*earlier[-DOMINANCE + 1 :], wave])
    return before != 0 and now != 0 and (before > 0) != (now > 0)


def _absorbed(wave: RefOwn, last: Sequence[RefOwn]) -> tuple[Fraction | None, bool | None]:
    """WVr and the absorption flag over the 10 waves before ``wave``."""
    if len(last) != LOOKBACK:
        return None, None
    wv_median = statistics.median(w.vol for w in last)
    len_median = statistics.median(w.len_px for w in last)
    if wv_median == 0:
        return None, None
    ratio = wave.vol / wv_median
    return round(ratio, PLACES), ratio >= ABSORB_WVR and wave.len_px <= ABSORB_LEN * len_median


def _beyond(wave: RefOwn, same: RefOwn) -> bool:
    return wave.to_px > same.to_px if wave.direction == "UP" else wave.to_px < same.to_px


def _effort(earlier: Sequence[RefOwn], wave: RefOwn) -> RefEffort:
    same = [w for w in earlier if w.direction == wave.direction]
    other = [w for w in earlier if w.direction != wave.direction]
    wv_r, absorption = _absorbed(wave, earlier[-LOOKBACK:])
    harmony = None
    if same and other:
        harmony = wave.vol > other[-1].vol and wave.vol >= same[-1].vol
    return RefEffort(
        wv=wave.vol,
        wv_bar=round(wave.vol / wave.dur_bars, PLACES),
        wv_r=wv_r,
        harmony=harmony,
        divergence_a=_beyond(wave, same[-1]) and wave.vol < same[-1].vol if same else None,
        divergence_b=other[-1].vol > wave.vol if other else None,
        absorption=absorption,
        dominance_flip=_flip(earlier, wave),
    )


def _tail(run: Run, pivots: Sequence[_Pivot], running: _Open) -> RefTail:
    if not run:
        return RefTail("INVALID", Fraction(0), Fraction(0), None, None, 0)
    vols = [bar.volume for bar, _ in run]
    if running.sign == 0:
        return RefTail("SEEKING", Fraction(0), sum(vols, Fraction(0)), None, None, 0)
    held = sum(vols[running.e + 1 :], Fraction(0))
    if not pivots:
        return RefTail("DISCARDING", held, sum(vols[: running.e + 1], Fraction(0)), None, None, 0)
    return RefTail(
        "RUNNING",
        held,
        sum(vols[: pivots[0].e + 1], Fraction(0)),
        sum(vols[running.e0 + 1 : running.e + 1], Fraction(0)),
        running.r,
        len(pivots) - 1,
    )


def reference_waves(
    bars: Sequence[RefBar], atr_by_day: Mapping[int, Fraction], config: RefConfig
) -> RefResult:
    """Every emitted wave of both scales and the end state of each scale."""
    runs, ended = _runs(bars, atr_by_day, config)
    scales = (("BASE", Fraction(1)), ("COARSE", config.coarse_mult))
    keyed: list[tuple[int, int, int, RefWave]] = []
    tails: dict[str, RefTail] = {}
    for number, run in enumerate(runs):
        for rank, (scale, mult) in enumerate(scales):
            if not run:
                tails[scale] = _tail(run, [], _Open(0, 0, 0, Fraction(0)))
                continue
            pivots, running = _pivots(run, config, mult)
            earlier: list[RefOwn] = []
            for pivot in pivots[1:]:
                own = _measure(run, scale, pivot)
                keyed.append((number, pivot.t, rank, RefWave(own, _effort(earlier, own))))
                earlier.append(own)
            tails[scale] = _tail(run, pivots, running)
    keyed.sort(key=lambda row: row[:3])
    return RefResult(
        waves=tuple(row[3] for row in keyed),
        tails=tails,
        ready=all(tail.confirmed >= READY for tail in tails.values()),
        resets=ended,
    )
