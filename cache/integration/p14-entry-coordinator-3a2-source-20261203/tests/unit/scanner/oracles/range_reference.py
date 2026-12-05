"""Fraction reference for the W5-P03 point-in-time trading range (law L10).

Independent of ``trader_domain.trading_range``: it imports nothing from the product. It cuts the
input into usable contiguous runs first. Inside a run it computes A for every bar from a slice of
the bars before it with a plain Fraction recurrence, finds every pivot of the run with a minimal
zig-zag loop over the closes that keeps only the direction and the extreme bar index, prices each
pivot by slicing the run ``(e0, t]``, and only then sweeps the run a second time for candidates,
ranges, excursions and ends. It keeps no running excursion or anchor: at each bar the excursion
streak and the latest extending pivot are found again by looking back over the run.

The rules restated (BATCH-5 6.0 and 6.3, and the decisions of the product docstring):
  * a bar is usable when it is a closed TRADE bar of the symbol and timeframe with a positive low;
    an unusable bar ends the run and is dropped, a usable bar that does not open one bar length
    after the run's last bar ends the run and starts the next one; each such end of a non-empty
    run is one reset, and a range still active at that end is dropped;
  * A at bar i = Wilder's ATR(14) of the run's bars ``[max(0, i - 150), i)`` (first span high -
    low, then the true range against the previous close of the slice), for i >= 14;
  * the zig-zag origin is bar 14; the direction is the sign of the first close at least
    3/2 x A_i from the origin's close; an extreme is moved by a close at or beyond it, a pivot is
    confirmed at the first close at least 3/2 x A_i back from it; nothing moves the direction or
    confirms while A_i is zero; the pivot price is the max high (HIGH) or min low (LOW) of the bars
    after the previous pivot's bar (or the origin) through the confirm bar;
  * at a pivot confirmation with no range active and at least five pivots: the last five, S the
    lowest LOW, Rz the highest HIGH, H = Rz - S, the closes from the first pivot's bar through i;
    established when 3/2 A <= H <= 6 A, the span >= 20 bars, two LOW prices <= S + H/4 and two
    HIGH prices >= Rz - H/4, and |c_i - c_first| / the sum of |close moves| <= 7/20 (a zero path
    establishes nothing);
  * from the establishing bar on, a close above Rz + A_i/4 or below S - A_i/4 is beyond; the streak
    of consecutive beyond closes on one side (never counted before the establishing bar) is
    reported RUNNING, ACCEPTED at three (the range ends ACCEPTED_ABOVE / ACCEPTED_BELOW), and a
    streak that stops is reported RETURNED at the bar after its last close;
  * otherwise the range ends EXPIRED at the first bar 300 bars after the latest bar that is the
    establishing bar or confirms a pivot whose price lies within [S - A/4, Rz + A/4] at its A.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import pairwise
from typing import Final

ATR_BARS: Final = 14
WINDOW: Final = 150
REVERSAL: Final = Fraction(3, 2)
COUNT: Final = 5
LOW_HEIGHT: Final = Fraction(3, 2)
HIGH_HEIGHT: Final = 6
SPAN: Final = 20
TOUCH: Final = Fraction(1, 4)
TOUCHES: Final = 2
RATIO: Final = Fraction(7, 20)
BAND: Final = Fraction(1, 4)
ACCEPT: Final = 3
EXPIRY: Final = 300


@dataclass(frozen=True)
class RefBar:
    """One bar as plain data."""

    symbol: str
    kind: str
    timeframe: str
    open_ms: int
    close_ms: int
    closed: bool
    high: Fraction
    low: Fraction
    close: Fraction


@dataclass(frozen=True)
class RefPivot:
    """A confirmed pivot (the product's RangePivot)."""

    kind: str
    price: Fraction
    close: Fraction
    pivot_open_ms: int
    confirm_open_ms: int
    known_ms: int
    atr: Fraction


@dataclass(frozen=True)
class RefCandidate:
    """One assessed candidate at the bar ``open_ms``."""

    open_ms: int
    support: Fraction
    resistance: Fraction
    height: Fraction
    atr: Fraction
    span_bars: int
    lows_near: int
    highs_near: int
    efficiency: Fraction | None
    height_atr: Fraction
    height_pct: Fraction
    established: bool


@dataclass(frozen=True)
class RefRange:
    """An established range, keyed by its establishing bar's open time."""

    established_open_ms: int
    known_ms: int
    parent: str | None
    pivots: tuple[RefPivot, ...]
    candidate: RefCandidate


@dataclass(frozen=True)
class RefExcursion:
    """One excursion report of the range established at ``key``."""

    key: int
    side: str
    first_open_ms: int
    last_open_ms: int
    closes: int
    extreme_close: Fraction
    outcome: str
    known_ms: int


@dataclass(frozen=True)
class RefEnd:
    """The end of the range established at ``key``."""

    key: int
    reason: str
    ended_open_ms: int
    known_ms: int


@dataclass(frozen=True)
class RefResult:
    """Everything in bar order; ``dropped`` and ``active`` by range key."""

    pivots: tuple[RefPivot, ...]
    candidates: tuple[RefCandidate, ...]
    ranges: tuple[RefRange, ...]
    excursions: tuple[RefExcursion, ...]
    ends: tuple[RefEnd, ...]
    dropped: tuple[int, ...]
    active: int | None
    resets: int


@dataclass(frozen=True)
class _Found:
    """A pivot with the run index of its bar and of its confirm bar."""

    pivot: RefPivot
    bar: int
    confirm: int


# --- A and the zig-zag ------------------------------------------------------------------------


def _wilder(window: Sequence[RefBar]) -> Fraction:
    spans = [window[0].high - window[0].low]
    spans.extend(
        max(bar.high, before.close) - min(bar.low, before.close) for before, bar in pairwise(window)
    )
    level = sum(spans[:ATR_BARS], Fraction(0)) / ATR_BARS
    for span in spans[ATR_BARS:]:
        level = (level * (ATR_BARS - 1) + span) / ATR_BARS
    return level


def _atrs(run: Sequence[RefBar]) -> list[Fraction | None]:
    return [
        None if index < ATR_BARS else _wilder(run[max(0, index - WINDOW) : index])
        for index in range(len(run))
    ]


def _pivot(
    run: Sequence[RefBar], kind: str, start: int, extreme: int, index: int, atr: Fraction
) -> RefPivot:
    window = run[start + 1 : index + 1]
    price = max(b.high for b in window) if kind == "HIGH" else min(b.low for b in window)
    return RefPivot(
        kind=kind,
        price=price,
        close=run[extreme].close,
        pivot_open_ms=run[extreme].open_ms,
        confirm_open_ms=run[index].open_ms,
        known_ms=run[index].close_ms,
        atr=atr,
    )


def _zigzag(run: Sequence[RefBar], atrs: Sequence[Fraction | None]) -> list[_Found]:
    found: list[_Found] = []
    if len(run) <= ATR_BARS:
        return found
    origin = ATR_BARS
    previous, extreme = origin, origin
    rising: bool | None = None
    for index in range(origin + 1, len(run)):
        atr = atrs[index]
        if atr is None:
            continue
        reach = REVERSAL * atr
        close = run[index].close
        if rising is None:
            if atr > 0 and abs(close - run[origin].close) >= reach:
                rising, extreme = close > run[origin].close, index
            continue
        best = run[extreme].close
        if (close >= best) if rising else (close <= best):
            extreme = index
        elif atr > 0 and abs(best - close) >= reach:
            kind = "HIGH" if rising else "LOW"
            pivot = _pivot(run, kind, previous, extreme, index, atr)
            found.append(_Found(pivot, extreme, index))
            previous, extreme, rising = extreme, index, not rising
    return found


# --- the candidate ----------------------------------------------------------------------------


def _assess(
    run: Sequence[RefBar], last: Sequence[_Found], index: int, atr: Fraction
) -> RefCandidate:
    lows = [item.pivot.price for item in last if item.pivot.kind == "LOW"]
    highs = [item.pivot.price for item in last if item.pivot.kind == "HIGH"]
    support, resistance = min(lows), max(highs)
    height = resistance - support
    closes = [bar.close for bar in run[last[0].bar : index + 1]]
    path = sum((abs(b - a) for a, b in pairwise(closes)), Fraction(0))
    ratio = None if path == 0 else abs(closes[-1] - closes[0]) / path
    near_low = sum(1 for price in lows if price <= support + TOUCH * height)
    near_high = sum(1 for price in highs if price >= resistance - TOUCH * height)
    span = index - last[0].bar
    return RefCandidate(
        open_ms=run[index].open_ms,
        support=support,
        resistance=resistance,
        height=height,
        atr=atr,
        span_bars=span,
        lows_near=near_low,
        highs_near=near_high,
        efficiency=ratio,
        height_atr=height / atr,
        height_pct=height * 100 / support,
        established=(
            LOW_HEIGHT * atr <= height <= HIGH_HEIGHT * atr
            and span >= SPAN
            and near_low >= TOUCHES
            and near_high >= TOUCHES
            and ratio is not None
            and ratio <= RATIO
        ),
    )


# --- the sweep of one run ---------------------------------------------------------------------


@dataclass
class _Sweep:
    """One run's second pass: the output in bar order and the range being watched."""

    run: Sequence[RefBar]
    atrs: Sequence[Fraction | None]
    found: Sequence[_Found]
    parents: Mapping[int, str]
    candidates: list[RefCandidate] = field(default_factory=list)
    ranges: list[RefRange] = field(default_factory=list)
    excursions: list[RefExcursion] = field(default_factory=list)
    ends: list[RefEnd] = field(default_factory=list)
    made: RefRange | None = None
    start: int = 0
    sides: dict[int, str | None] = field(default_factory=dict)

    def candidate(self, index: int, atr: Fraction) -> None:
        """Assess at a pivot confirmation when no range is watched."""
        known = [item for item in self.found if item.confirm <= index]
        if len(known) < COUNT:
            return
        candidate = _assess(self.run, known[-COUNT:], index, atr)
        self.candidates.append(candidate)
        if not candidate.established:
            return
        self.made = RefRange(
            established_open_ms=self.run[index].open_ms,
            known_ms=self.run[index].close_ms,
            parent=self.parents.get(self.run[index].open_ms),
            pivots=tuple(item.pivot for item in known[-COUNT:]),
            candidate=candidate,
        )
        self.ranges.append(self.made)
        self.start, self.sides = index, {}

    def side(self, made: RefRange, index: int, atr: Fraction) -> str | None:
        close = self.run[index].close
        if close > made.candidate.resistance + BAND * atr:
            return "ABOVE"
        if close < made.candidate.support - BAND * atr:
            return "BELOW"
        return None

    def report(self, made: RefRange, last: int, outcome: str, now: int) -> RefExcursion:
        """The excursion whose streak ends at ``last``, reported at the bar ``now``."""
        side = self.sides[last]
        first = last
        while first - 1 >= self.start and self.sides[first - 1] == side:
            first -= 1
        closes = [bar.close for bar in self.run[first : last + 1]]
        return RefExcursion(
            key=made.established_open_ms,
            side="" if side is None else side,
            first_open_ms=self.run[first].open_ms,
            last_open_ms=self.run[last].open_ms,
            closes=last - first + 1,
            extreme_close=max(closes) if side == "ABOVE" else min(closes),
            outcome=outcome,
            known_ms=self.run[now].close_ms,
        )

    def end(self, made: RefRange, reason: str, index: int) -> None:
        self.ends.append(
            RefEnd(
                key=made.established_open_ms,
                reason=reason,
                ended_open_ms=self.run[index].open_ms,
                known_ms=self.run[index].close_ms,
            )
        )
        self.made = None

    def watch(self, made: RefRange, index: int, atr: Fraction) -> None:
        """Judge the close at ``index``, then the extending pivots and the expiry."""
        self.sides[index] = self.side(made, index, atr)
        before = self.sides.get(index - 1) if index > self.start else None
        if before is not None and before != self.sides[index]:
            self.excursions.append(self.report(made, index - 1, "RETURNED", index))
        now = self.sides[index]
        if now is not None:
            running = self.report(made, index, "RUNNING", index)
            if running.closes >= ACCEPT:
                self.excursions.append(self.report(made, index, "ACCEPTED", index))
                self.end(made, f"ACCEPTED_{now}", index)
                return
            self.excursions.append(running)
        extending = [
            item.confirm
            for item in self.found
            if self.start < item.confirm <= index and _inside(made, item.pivot)
        ]
        if index - max([self.start, *extending]) >= EXPIRY:
            self.end(made, "EXPIRED", index)


def _inside(made: RefRange, pivot: RefPivot) -> bool:
    margin = BAND * pivot.atr
    low = made.candidate.support - margin
    high = made.candidate.resistance + margin
    return low <= pivot.price <= high


def _sweep(sweep: _Sweep) -> _Sweep:
    at_confirm = {item.confirm for item in sweep.found}
    for index, atr in enumerate(sweep.atrs):
        if atr is None:
            continue
        if sweep.made is None and index in at_confirm:
            sweep.candidate(index, atr)
        if sweep.made is not None:
            sweep.watch(sweep.made, index, atr)
    return sweep


# --- the series -------------------------------------------------------------------------------


def _runs(
    bars: Sequence[RefBar], symbol: str, timeframe: str, bar_ms: int
) -> list[tuple[list[RefBar], bool]]:
    """The usable contiguous runs, each with True when a reset ended it."""
    runs: list[tuple[list[RefBar], bool]] = []
    current: list[RefBar] = []
    for bar in bars:
        usable = (
            bar.symbol == symbol
            and bar.timeframe == timeframe
            and bar.kind == "TRADE"
            and bar.closed
            and bar.low > 0
        )
        if current and (not usable or bar.open_ms != current[-1].open_ms + bar_ms):
            runs.append((current, True))
            current = []
        if usable:
            current.append(bar)
    if current:
        runs.append((current, False))
    return runs


def reference_ranges(
    bars: Sequence[RefBar],
    *,
    symbol: str,
    timeframe: str,
    bar_ms: int,
    parents: Mapping[int, str],
) -> RefResult:
    """Every pivot, candidate, range, excursion and end of ``bars`` by the rules above."""
    pivots: list[RefPivot] = []
    candidates: list[RefCandidate] = []
    ranges: list[RefRange] = []
    excursions: list[RefExcursion] = []
    ends: list[RefEnd] = []
    dropped: list[int] = []
    active: int | None = None
    runs = _runs(bars, symbol, timeframe, bar_ms)
    for run, broken in runs:
        atrs = _atrs(run)
        found = _zigzag(run, atrs)
        pivots.extend(item.pivot for item in found)
        out = _sweep(_Sweep(run=run, atrs=atrs, found=found, parents=parents))
        candidates.extend(out.candidates)
        ranges.extend(out.ranges)
        excursions.extend(out.excursions)
        ends.extend(out.ends)
        left = None if out.made is None else out.made.established_open_ms
        if broken and left is not None:
            dropped.append(left)
        active = None if broken else left
    return RefResult(
        pivots=tuple(pivots),
        candidates=tuple(candidates),
        ranges=tuple(ranges),
        excursions=tuple(excursions),
        ends=tuple(ends),
        dropped=tuple(dropped),
        active=active,
        resets=sum(1 for _, broken in runs if broken),
    )
