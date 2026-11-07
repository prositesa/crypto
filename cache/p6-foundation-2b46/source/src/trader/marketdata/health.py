"""The health of the hub: per connection and as a whole, as plain immutable numbers.

"Is the machine that feeds the data healthy, and how do I know it is not quietly losing data?" The
verdicts of ``trader_domain.market_quality`` judge the DATA; these values describe the PIPE: frames
and bytes per connection, sequence gaps, reconnects, parse errors, rows the hub filtered out, items
a bounded feed lost, resyncs, the REST weight pool, the event lag and the event loop lag. Everything
that can be lost is counted here (G13 of the Phase 3 design), so that the display, the market check
and the later dashboard can show a drop as a number.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q06 latency, MI-Q09 reconnects and the
    counters the checks read) and ARCHITECTURE.md AR-L-01; the Phase 3 design of 2026-10-10 (rule
    G13, decisions D13 and D23, task T10).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Nothing here reads a clock or does I/O; the producers (the connection supervisor, the state store,
the feeds, the REST budget, the lag monitors) hand their numbers in. A kept SAMPLE of bad input is
printable, shortened text, at most three per counter (ten for ghost rows), never a raw frame.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Final

from trader.marketdata.feeds import FeedCounters
from trader_domain.market_models import MAX_INT64, MAX_SAMPLE_CHARS, MAX_SAMPLES, safe_sample
from trader_domain.market_quality import MAX_NAME_CHARS, LagStats, LinkPhase, WindowStats

GHOST_SAMPLES: Final = 10
"""Phase 3 task T10: ghost rows (symbols that are not in the listing) keep their first ten names."""


class SampleTally:
    """A count and the first few samples of what was counted (printable, shortened, no repeats).

    ``record(sample)`` counts one occurrence and keeps the text if there is room and the same text
    was not kept already. The samples are the FIRST ones seen: they say how a fault began.
    """

    def __init__(self, limit: int = MAX_SAMPLES) -> None:
        """Create an empty tally that keeps at most ``limit`` samples."""
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be an int of at least 1")
        self._limit = limit
        self._count = 0
        self._samples: list[str] = []

    @property
    def count(self) -> int:
        """How many occurrences were recorded."""
        return self._count

    @property
    def samples(self) -> tuple[str, ...]:
        """The kept samples, oldest first."""
        return tuple(self._samples)

    def record(self, sample: str) -> None:
        """Count one occurrence; keep ``sample`` (made printable and short) when there is room."""
        self._count += 1
        if len(self._samples) < self._limit:
            text = safe_sample(sample, MAX_SAMPLE_CHARS)
            if text not in self._samples:
                self._samples.append(text)

    def clear(self) -> None:
        """Forget the count and the samples."""
        self._count = 0
        self._samples.clear()


@dataclass(slots=True)
class StoreCounters:
    """Everything the state store filtered, dropped or refused, as counts (a copy is handed out).

    * ``ghost_rows``: a stream row of a symbol that is not in the listing (the mark array carries 8
      such symbols all the time, LIVE 2026-10-10; expired contracts appear too).
    * ``st_mismatches``: a row whose ``st`` field names the other host family (USD-M 1, COIN-M 2).
    * ``nonpositive_quotes``: a top with a zero price or quantity on a LISTED symbol. It is counted
      and STORED, because the price rules must see it and name it INVALID or CROSSED (MD-20, MD-23).
    * ``overage_dropped``: an element already older than ``data.max_msg_age_ms`` at receipt.
    * ``age_unchecked``: an element accepted without the age check because the clock estimate was
      unusable (the latency verdict is UNKNOWN meanwhile).
    * ``id_regressions`` and ``duplicate_tops``: a top whose update id is below, or equal to, the
      one already held.
    * ``mark_regressions``: a mark price whose event time is below the one already held.
    * ``malformed_frames``, ``mark_rows_rejected`` and ``unknown_events``: reported by the ingest
      path (decoder results that were not usable or not read in Phase 3).
    * ``overflow_resyncs``: a depth buffer that overflowed and was resynced (task T12).
    """

    tops_applied: int = 0
    marks_applied: int = 0
    sessions_applied: int = 0
    klines_seen: int = 0
    klines_unhandled: int = 0
    ghost_rows: int = 0
    st_mismatches: int = 0
    nonpositive_quotes: int = 0
    overage_dropped: int = 0
    age_unchecked: int = 0
    id_regressions: int = 0
    duplicate_tops: int = 0
    mark_regressions: int = 0
    malformed_frames: int = 0
    mark_rows_rejected: int = 0
    unknown_events: int = 0
    overflow_resyncs: int = 0
    listing_updates: int = 0
    connection_downs: int = 0
    invalidations: int = 0
    ghost_samples: tuple[str, ...] = field(default=())
    mismatch_samples: tuple[str, ...] = field(default=())
    malformed_samples: tuple[str, ...] = field(default=())

    def copy(self) -> "StoreCounters":
        """An independent copy (changing it changes nothing in the store)."""
        return replace(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamHealth:
    """One WebSocket connection of the hub (one per host and route, per generation).

    ``frames`` and ``bytes_received`` count what the seam delivered; ``sequence_gaps`` counts holes
    in the gap-free per-connection frame sequence (any drop inside the transport is detectable
    that way); ``reconnects_1h`` counts unplanned reconnects in the last hour (a planned rotation is
    not one). ``last_frame_mono_ns`` is the receipt of the newest frame of any kind.
    """

    connection_id: str
    state: LinkPhase
    frames: int
    bytes_received: int
    sequence_gaps: int
    reconnects_1h: int
    last_frame_mono_ns: int | None

    def __post_init__(self) -> None:
        """Refuse a value that no connection could have."""
        name = self.connection_id
        if (
            type(name) is not str
            or not name
            or len(name) > MAX_NAME_CHARS
            or not name.isprintable()
        ):
            raise ValueError("connection_id must be a short printable name")
        if not isinstance(self.state, LinkPhase):
            raise TypeError("state must be a LinkPhase")
        for label, value in (
            ("frames", self.frames),
            ("bytes_received", self.bytes_received),
            ("sequence_gaps", self.sequence_gaps),
            ("reconnects_1h", self.reconnects_1h),
        ):
            _check_count(label, value)
        if self.last_frame_mono_ns is not None:
            _check_count("last_frame_mono_ns", self.last_frame_mono_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class RestPoolHealth:
    """The shared REST weight pool (one pool of 2400 per minute pays for fapi and dapi).

    ``ban_remaining_s`` and ``throttle_remaining_s`` are the whole seconds (rounded up) for which
    the pool still refuses requests after a 418 or a 429 (the exchange's ``Retry-After`` or the
    documented minimum); None when the pool holds no such wait or the budget does not say. A new
    process starts with no memory of the wait, so the notice of a command prints it (SAFE-03,
    hardening finding H6-F2).
    """

    used_estimate: int
    limit_per_minute: int | None
    cap_non_protect: int | None
    own_in_window: int
    banned: bool
    throttled: bool
    ban_remaining_s: int | None = None
    throttle_remaining_s: int | None = None

    def __post_init__(self) -> None:
        """Refuse a value that no budget could report."""
        _check_count("used_estimate", self.used_estimate)
        _check_count("own_in_window", self.own_in_window)
        for label, value in (
            ("limit_per_minute", self.limit_per_minute),
            ("cap_non_protect", self.cap_non_protect),
            ("ban_remaining_s", self.ban_remaining_s),
            ("throttle_remaining_s", self.throttle_remaining_s),
        ):
            if value is not None:
                _check_count(label, value)
        flags: tuple[object, object] = (self.banned, self.throttled)
        if any(type(flag) is not bool for flag in flags):
            raise ValueError("banned and throttled are bools")

    @property
    def fraction_used(self) -> float | None:
        """The used share of the pool (0.0 to 1.0 and above), or None when the limit is unknown."""
        if not self.limit_per_minute:
            return None
        return self.used_estimate / self.limit_per_minute


@dataclass(frozen=True, slots=True, kw_only=True)
class HubHealth:
    """The health of the whole hub at one moment: every pipe, every counter, every loss.

    ``counters`` is a copy of the store's counters; ``resyncs`` lists the symbols whose book was
    resynced, with the count, the most resynced first; ``feeds`` is the sum over the bounded feeds
    (``conflated`` and ``dropped`` are in it); ``lag`` is the event-time lag (None until measured),
    ``loop_lag`` the scheduling delay of the 100 ms ticker task in milliseconds.
    """

    as_of_mono_ns: int
    connections: tuple[StreamHealth, ...]
    counters: StoreCounters
    resyncs: tuple[tuple[str, int], ...]
    feeds: FeedCounters
    rest_pool: RestPoolHealth | None
    lag: LagStats | None
    loop_lag: WindowStats | None

    def __post_init__(self) -> None:
        """Refuse a value that contradicts itself."""
        _check_count("as_of_mono_ns", self.as_of_mono_ns)
        ids = [item.connection_id for item in self.connections]
        if len(set(ids)) != len(ids):
            raise ValueError("a connection is given twice")
        for symbol, count in self.resyncs:
            if type(symbol) is not str or not symbol:
                raise ValueError("a resync entry names a symbol")
            _check_count("resync count", count)

    @property
    def parse_errors(self) -> int:
        """Frames and array elements that could not be read."""
        return self.counters.malformed_frames + self.counters.mark_rows_rejected

    @property
    def unknown_events(self) -> int:
        """Well-formed frames of a kind Phase 3 does not read."""
        return self.counters.unknown_events

    @property
    def ghost_rows(self) -> int:
        """Rows of symbols that are not in the listing."""
        return self.counters.ghost_rows

    @property
    def st_mismatches(self) -> int:
        """Rows whose ``st`` field named the other host family."""
        return self.counters.st_mismatches

    @property
    def conflated(self) -> int:
        """Items replaced by a newer one with the same key, over all feeds."""
        return self.feeds.conflated

    @property
    def overflow_resyncs(self) -> int:
        """Depth buffers that overflowed and were resynced."""
        return self.counters.overflow_resyncs

    @property
    def total_resyncs(self) -> int:
        """Resyncs over all symbols."""
        return sum(count for _, count in self.resyncs)


def resync_table(resyncs: Mapping[str, int]) -> tuple[tuple[str, int], ...]:
    """The per-symbol resync counts as a table: only symbols that resynced, most first."""
    return tuple(
        sorted(((symbol, count) for symbol, count in resyncs.items() if count > 0), key=_by_count)
    )


def _by_count(entry: tuple[str, int]) -> tuple[int, str]:
    return (-entry[1], entry[0])


def _check_count(label: str, value: object) -> None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError(f"{label} must be a non-negative int")
