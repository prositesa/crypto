"""Packed series of closed bars and the bookkeeping of their holes (synchronous, no I/O).

"How do I keep thirty days of 15m bars for a watch set, and one page of 1h, 4h and 1d bars for the
whole universe, in memory, without a gigabyte?" A ``Candle`` is a frozen object with eight
``Decimal`` numbers: measured on this PC it costs about 1,200 bytes, so the three frames of the
universe bootstrap (819 symbols x 3 frames x 499 bars, 1.2 million bars) would take about 1.5 GB as
objects.
``PackedSeries`` keeps the CLOSED bars of one (symbol, timeframe) as three parallel sequences: the
open times in an ``array('q')`` (8 bytes), the source in a ``bytearray`` (1 byte) and one text row
of the nine numbers (about 130 bytes). A bar is turned back into a ``Candle`` on access. The text is
``str(Decimal)`` and ``Decimal(text)`` is exact, with its exponent: ``Decimal("82784.30")`` comes
back as ``Decimal("82784.30")``, not as ``82784.3``. The 1.2 million bars take about 170 MB.

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline, MI-D03) and section 11
    (MI-Q05: a hole or a REST mismatch makes the series INCOMPLETE); master-prompt.md M§13 (the
    eight timeframes) and M§75 (only closed bars, no look-ahead); the Phase 3 design of 2026-10-10
    (decision D1 and tasks T6 and T14).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Rules the structure enforces: open times are strictly ascending and unique; a series holds CLOSED
bars of ONE symbol, ONE timeframe and the kind TRADE (a forming bar has its own slot in the store
and is never put here); the series is bounded by its ``capacity`` and drops its OLDEST bars when it
grows beyond it. The holes between consecutive bars are derived from the open times and cached
until a change that can move them. ``GapState`` remembers when a hole was first seen and how often
a read tried to fill it; ``sync_gap_states`` carries that memory over when a hole changes shape.
"""

import bisect
from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe

_FIELD_SEPARATOR: Final = " "
_SOURCES: Final = tuple(CandleSource)
_SOURCE_CODE: Final = MappingProxyType({source: code for code, source in enumerate(_SOURCES)})
_ROW_FIELDS: Final = 9


def pack_row(candle: Candle) -> str:
    """The text row of the nine numbers of a bar: open, high, low, close, volume, quote volume,
    trades, taker-buy volume, taker-buy quote volume (exact, with the exponents as they came)."""
    return _FIELD_SEPARATOR.join(
        (
            str(candle.open),
            str(candle.high),
            str(candle.low),
            str(candle.close),
            str(candle.volume),
            str(candle.quote_volume),
            str(candle.trades),
            str(candle.taker_buy_volume),
            str(candle.taker_buy_quote_volume),
        )
    )


def unpack_candle(
    symbol: str, timeframe: Timeframe, open_time_ms: int, source: CandleSource, row: str
) -> Candle:
    """The closed TRADE ``Candle`` of a row made by ``pack_row``.

    Raises:
        ValueError: the row is not nine numbers, or they no longer make a valid bar.
    """
    parts = row.split(_FIELD_SEPARATOR)
    if len(parts) != _ROW_FIELDS:
        raise ValueError("a packed row holds nine numbers")
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        kind=CandleKind.TRADE,
        source=source,
        open_time_ms=open_time_ms,
        close_time_ms=open_time_ms + timeframe.milliseconds - 1,
        open=Decimal(parts[0]),
        high=Decimal(parts[1]),
        low=Decimal(parts[2]),
        close=Decimal(parts[3]),
        volume=Decimal(parts[4]),
        quote_volume=Decimal(parts[5]),
        trades=int(parts[6]),
        taker_buy_volume=Decimal(parts[7]),
        taker_buy_quote_volume=Decimal(parts[8]),
        closed=True,
    )


class PackedSeries:
    """The closed bars of one (symbol, timeframe), oldest first, bounded by ``capacity``.

    The mutators keep the three sequences in step and the open times strictly ascending: the caller
    decides WHICH bar goes where (``append`` for a bar newer than all, ``insert_at`` for one in
    the middle or at the front, ``replace_at`` for a bar that is held already) and this class does
    not second-guess it except by refusing a bar that breaks the order. ``trim`` drops the oldest
    bars beyond the capacity and says how many.
    """

    __slots__ = (
        "_gaps",
        "_length_ms",
        "_opens",
        "_rows",
        "_sources",
        "capacity",
        "symbol",
        "timeframe",
    )

    def __init__(self, symbol: str, timeframe: Timeframe, capacity: int) -> None:
        """Create an empty series that holds at most ``capacity`` bars."""
        if type(capacity) is not int or capacity < 1:
            raise ValueError("capacity must be an int of at least 1")
        self.symbol = symbol
        self.timeframe = timeframe
        self.capacity = capacity
        self._length_ms = timeframe.milliseconds
        self._opens = array("q")
        self._sources = bytearray()
        self._rows: list[str] = []
        self._gaps: list[tuple[int, int]] | None = []

    def __len__(self) -> int:
        """The number of bars held."""
        return len(self._opens)

    @property
    def first_open(self) -> int | None:
        """The open time of the oldest bar, or None."""
        return self._opens[0] if self._opens else None

    @property
    def last_open(self) -> int | None:
        """The open time of the newest bar, or None."""
        return self._opens[-1] if self._opens else None

    @property
    def is_full(self) -> bool:
        """True when the series holds ``capacity`` bars."""
        return len(self._opens) >= self.capacity

    # -- reading ------------------------------------------------------------------------------

    def find(self, open_time_ms: int) -> int | None:
        """The index of the bar that opens at ``open_time_ms``, or None."""
        index = bisect.bisect_left(self._opens, open_time_ms)
        if index < len(self._opens) and self._opens[index] == open_time_ms:
            return index
        return None

    def insertion_index(self, open_time_ms: int) -> int:
        """Where a bar that opens at ``open_time_ms`` would go (the number of older bars)."""
        return bisect.bisect_left(self._opens, open_time_ms)

    def open_at(self, index: int) -> int:
        """The open time of the bar at ``index``."""
        return self._opens[index]

    def source_at(self, index: int) -> CandleSource:
        """The source of the bar at ``index``."""
        return _SOURCES[self._sources[index]]

    def candle_at(self, index: int) -> Candle:
        """The bar at ``index`` as a ``Candle``."""
        return unpack_candle(
            self.symbol,
            self.timeframe,
            self._opens[index],
            _SOURCES[self._sources[index]],
            self._rows[index],
        )

    def candles(self, start: int, stop: int) -> list[Candle]:
        """The bars from index ``start`` up to (not including) ``stop``, oldest first."""
        return [self.candle_at(index) for index in range(start, min(stop, len(self._opens)))]

    def newest(self, limit: int | None) -> tuple[Candle, ...]:
        """The newest ``limit`` bars (all of them for None), oldest first."""
        count = len(self._opens)
        start = 0 if limit is None else max(0, count - limit)
        return tuple(self.candles(start, count))

    def image(self) -> tuple[str, Timeframe, bytes, bytes, tuple[str, ...]]:
        """A detached copy of everything ``newest(None)`` unpacks: symbol, timeframe, open times,
        sources and the exact text rows.

        Two equal images unpack to equal bars with the same Decimal exponents, so comparing
        images is an exact (stricter than bar equality) and C-level check that nothing changed.
        """
        return (
            self.symbol,
            self.timeframe,
            self._opens.tobytes(),
            bytes(self._sources),
            tuple(self._rows),
        )

    def run_start(self, first_open_ms: int, count: int) -> int | None:
        """The index of the first of ``count`` consecutive bars that start at ``first_open_ms``.

        None unless ALL of them are held: the open times are strictly ascending and unique, so a
        bar at ``first_open_ms`` and a bar ``count - 1`` steps later at the right open time can
        only have the ones between them in between.
        """
        start = self.find(first_open_ms)
        if start is None or start + count > len(self._opens):
            return None
        wanted_last = first_open_ms + (count - 1) * self._length_ms
        return start if self._opens[start + count - 1] == wanted_last else None

    # -- holes --------------------------------------------------------------------------------

    def gaps(self) -> tuple[tuple[int, int], ...]:
        """The runs of missing bars between held bars: (first missing open, last missing open)."""
        if self._gaps is None:
            found: list[tuple[int, int]] = []
            step = self._length_ms
            previous: int | None = None
            for opened in self._opens:
                if previous is not None and opened - previous > step:
                    found.append((previous + step, opened - step))
                previous = opened
            self._gaps = found
        return tuple(self._gaps)

    # -- changing -----------------------------------------------------------------------------

    def append(self, candle: Candle) -> None:
        """Add a bar newer than every bar held.

        Raises:
            ValueError: the bar does not open after the newest bar.
        """
        last = self.last_open
        if last is not None and candle.open_time_ms <= last:
            raise ValueError("append needs a bar newer than the newest bar")
        self._opens.append(candle.open_time_ms)
        self._sources.append(_SOURCE_CODE[candle.source])
        self._rows.append(pack_row(candle))
        if (
            self._gaps is not None
            and last is not None
            and candle.open_time_ms > last + self._length_ms
        ):
            self._gaps.append((last + self._length_ms, candle.open_time_ms - self._length_ms))

    def insert_at(self, index: int, candle: Candle) -> None:
        """Add a bar at ``index`` (a bar not held yet, older than the bar now at ``index``).

        Raises:
            ValueError: the bar would break the strict ascending order.
        """
        if index > 0 and self._opens[index - 1] >= candle.open_time_ms:
            raise ValueError("the bar is not newer than the bar before it")
        if index < len(self._opens) and self._opens[index] <= candle.open_time_ms:
            raise ValueError("the bar is not older than the bar after it")
        self._opens.insert(index, candle.open_time_ms)
        self._sources.insert(index, _SOURCE_CODE[candle.source])
        self._rows.insert(index, pack_row(candle))
        self._gaps = None

    def replace_at(self, index: int, candle: Candle) -> None:
        """Replace the bar at ``index`` by a bar of the same open time."""
        if self._opens[index] != candle.open_time_ms:
            raise ValueError("a replacement keeps the open time")
        self._sources[index] = _SOURCE_CODE[candle.source]
        self._rows[index] = pack_row(candle)

    def prepend_block(self, candles: Sequence[Candle]) -> None:
        """Add bars (ascending, unique) that are all older than the oldest bar held, in one step.

        Raises:
            ValueError: the block is not ascending, or not entirely older than the oldest bar.
        """
        if not candles:
            return
        opens = [candle.open_time_ms for candle in candles]
        if any(opens[index] <= opens[index - 1] for index in range(1, len(opens))):
            raise ValueError("a block is strictly ascending")
        first = self.first_open
        if first is not None and opens[-1] >= first:
            raise ValueError("a block is older than the series")
        self._opens[0:0] = array("q", opens)
        self._sources[0:0] = bytes(_SOURCE_CODE[candle.source] for candle in candles)
        self._rows[0:0] = [pack_row(candle) for candle in candles]
        self._gaps = None

    def trim(self) -> int:
        """Drop the oldest bars beyond ``capacity``; return how many were dropped."""
        excess = len(self._opens) - self.capacity
        if excess <= 0:
            return 0
        del self._opens[:excess]
        del self._sources[:excess]
        del self._rows[:excess]
        if self._gaps is not None:
            # A hole lives between two held bars: it ends with the bar before it.
            oldest = self._opens[0]
            self._gaps = [gap for gap in self._gaps if gap[0] - self._length_ms >= oldest]
        return excess

    def clear(self) -> None:
        """Drop every bar."""
        self._opens = array("q")
        self._sources = bytearray()
        self._rows = []
        self._gaps = []


# ---------------------------------------------------------------------------------------------
# The memory of a hole
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class GapState:
    """What is known about one hole of a series: where, since when, and how the fill went.

    ``since_mono_ns`` is when the hole was first seen (the deadline of the back-fill counts from
    it); ``absent`` is True when a read that covered the newest part of the hole found nothing, so
    the exchange has no such bar and the hole is a FAULT that no further read can mend.
    """

    first_ms: int
    last_ms: int
    since_mono_ns: int
    absent: bool = False

    def missing(self, length_ms: int) -> int:
        """The number of bars the hole lacks."""
        return (self.last_ms - self.first_ms) // length_ms + 1


def sync_gap_states(
    old: Sequence[GapState], gaps: Sequence[tuple[int, int]], now_mono_ns: int
) -> tuple[list[GapState], int]:
    """The states for ``gaps`` (ascending), with the memory of ``old``; and how many are new.

    A hole that is the same as before keeps its state object. A hole that changed shape (it shrank,
    split or merged) starts a fresh state that keeps the EARLIEST ``since`` of the old holes it
    overlaps, so that a partly filled hole does not get a fresh deadline; it forgets ``absent``
    because the situation is different. A hole that overlaps no old one is new and starts now.
    """
    states: list[GapState] = []
    created = 0
    cursor = 0
    for first, last in gaps:
        while cursor < len(old) and old[cursor].last_ms < first:
            cursor += 1
        overlapping: list[GapState] = []
        probe = cursor
        while probe < len(old) and old[probe].first_ms <= last:
            overlapping.append(old[probe])
            probe += 1
        if len(overlapping) == 1 and (overlapping[0].first_ms, overlapping[0].last_ms) == (
            first,
            last,
        ):
            states.append(overlapping[0])
            continue
        since = min((item.since_mono_ns for item in overlapping), default=now_mono_ns)
        created += 0 if overlapping else 1
        states.append(GapState(first_ms=first, last_ms=last, since_mono_ns=since))
    return states, created
