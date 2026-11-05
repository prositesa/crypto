"""The top cross-check: does the local book agree with the ``bookTicker`` stream? (pure)

"A local book can drift without a hole in the ``pu`` chain: a level the exchange removed and the
book kept. What can still prove it wrong, cheaply and without a REST call?" The ``bookTicker``
stream of the same symbol on the same connection. Its rows carry the update id ``u`` of the shared
counter and the best bid and ask with their quantities. After a depth event ending at update id
``u_e`` the top of the local book must equal the LAST ``bookTicker`` row with ``u <= u_e``: bid,
bid quantity, ask and ask quantity, identical (LIVE 2026-10-10: 861 of 861 offline comparisons).

Owner document: MARKET_INTELLIGENCE.md MI-Q03 (book integrity) and section 11 rule MD-33 (two top
    mismatches in a row are a DESYNC); research/binance.md section 13 (the order book row); the
    Phase 3 design of 2026-10-10 (task T12: "late-binding, no false positives").
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The check is LATE-BINDING. Depth is batched (100 or 500 ms) and ``bookTicker`` is real time, so
when a depth event ending at ``u_e`` is applied, tickers with ``u > u_e`` may already have arrived,
and tickers with ``u <= u_e`` that belong to the same batch have arrived before it. Comparing the
latest ticker with the latest book (without aligning the ids) matches only 84 percent of the time
for BTCUSDT, 3 percent for NET and 35 percent for PUNDIX (LIVE): it is WRONG and is not done here.
Instead every applied depth event is RECORDED as ``(u_e, top)`` and compared only when a ticker with
``u > u_e`` has arrived: delivery on one connection is ordered, so by then every ticker with
``u <= u_e`` has been received and the covering one is known. A recorded event with no later ticker
expires after ``grace_ns`` (``data.verify_grace_ms``) without failing: a quiet symbol is simply not
checked (its REST proof and its snapshot verify it). A recorded event for which no earlier ticker is
still held is UNCOVERED, neither a match nor a mismatch.

The known limit (plan section T12 and T18): only the TOP is compared. A corrupted level deeper than
the touch with an intact ``pu`` chain is not detected here; the ``pu`` chain, this check and the
proactive refresh of the snapshot are the guards.

Not thread safe: one owner. Nothing here reads a clock; every call is given the moment.
"""

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader_domain.market_models import MAX_SAMPLES, BookTop, safe_sample
from trader_domain.order_book import BookTopView

MAX_PENDING: Final = 64
"""Engineering bound, no document id: depth events waiting for a later ticker. At 10 events per
second and a 2 s grace about 20 wait at once; a full list drops its oldest entry (counted)."""

MAX_TICKERS: Final = 4096
"""Engineering bound, no document id: ticker rows kept per book. LIVE 2026-10-10 BTCUSDT sent up to
3,834 rows in one second; the covering ticker of a depth event is at most one batch (0.1 to 0.5 s)
old, so this holds it even in a burst. Older rows are also dropped by age (twice the grace)."""

HISTORY_FACTOR: Final = 2
"""Engineering bound, no document id: ticker rows older than this many times ``grace_ns`` are
dropped (a covering ticker is at most one depth batch old)."""


class CheckResult(StrEnum):
    """What the comparison of one recorded depth event came to."""

    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    UNCOVERED = "UNCOVERED"


@dataclass(frozen=True, slots=True)
class _Quote:
    """The four numbers that are compared."""

    bid: Decimal
    bid_qty: Decimal
    ask: Decimal
    ask_qty: Decimal

    def describe(self) -> str:
        """The quote as one short text, for a kept sample."""
        return f"{self.bid}x{self.bid_qty}/{self.ask}x{self.ask_qty}"


@dataclass(frozen=True, slots=True)
class _Pending:
    update_id: int
    quote: _Quote
    recorded_ns: int


@dataclass(frozen=True, slots=True)
class _Ticker:
    update_id: int
    quote: _Quote
    received_ns: int


@dataclass(frozen=True, slots=True)
class TopCheckCounters:
    """What the check has done, as plain counts (a snapshot)."""

    recorded: int
    matched: int
    mismatched: int
    uncovered: int
    expired: int
    overflowed: int
    tickers_seen: int
    ticker_regressions: int
    book_regressions: int
    max_streak: int


class TopCrossCheck:
    """The late-binding comparison of a local book top with the ``bookTicker`` stream.

    ``record_book`` is called for every depth event that was APPLIED to a synced book, with the top
    of the book right after it; ``record_ticker`` for every real-time ``bookTicker`` row of the same
    symbol, in arrival order; ``expire`` now and then. ``streak`` is the number of mismatches in a
    row (a match resets it; an uncovered or expired event changes nothing): two make the book a
    DESYNC (rule MD-33), which the caller acts on.
    """

    def __init__(
        self,
        grace_ns: int,
        *,
        max_pending: int = MAX_PENDING,
        max_tickers: int = MAX_TICKERS,
    ) -> None:
        """Create an empty check. ``grace_ns`` is ``data.verify_grace_ms`` in nanoseconds."""
        for label, value in (
            ("grace_ns", grace_ns),
            ("max_pending", max_pending),
            ("max_tickers", max_tickers),
        ):
            if type(value) is not int or value < 1:
                raise ValueError(f"{label} must be an int of at least 1")
        self._grace_ns = grace_ns
        self._pending: deque[_Pending] = deque()
        self._max_pending = max_pending
        self._tickers: deque[_Ticker] = deque(maxlen=max_tickers)
        self._streak = 0
        self._max_streak = 0
        self._last_match_ns: int | None = None
        self._samples: list[str] = []
        self._recorded = 0
        self._matched = 0
        self._mismatched = 0
        self._uncovered = 0
        self._expired = 0
        self._overflowed = 0
        self._tickers_seen = 0
        self._ticker_regressions = 0
        self._book_regressions = 0

    # -- reading ------------------------------------------------------------------------------

    @property
    def streak(self) -> int:
        """Mismatches in a row (zero after a match)."""
        return self._streak

    @property
    def pending(self) -> int:
        """Recorded depth events that wait for a later ticker."""
        return len(self._pending)

    @property
    def last_match_mono_ns(self) -> int | None:
        """When the last comparison matched (the moment of the ticker that decided it), or None."""
        return self._last_match_ns

    @property
    def samples(self) -> tuple[str, ...]:
        """The first mismatches (at most three): update ids and the two tops, printable."""
        return tuple(self._samples)

    @property
    def counters(self) -> TopCheckCounters:
        """A snapshot of the counts."""
        return TopCheckCounters(
            recorded=self._recorded,
            matched=self._matched,
            mismatched=self._mismatched,
            uncovered=self._uncovered,
            expired=self._expired,
            overflowed=self._overflowed,
            tickers_seen=self._tickers_seen,
            ticker_regressions=self._ticker_regressions,
            book_regressions=self._book_regressions,
            max_streak=self._max_streak,
        )

    # -- input --------------------------------------------------------------------------------

    def record_book(
        self, update_id: int, top: BookTopView, now_mono_ns: int
    ) -> tuple[CheckResult, ...]:
        """Record the top of the book after a depth event ending at ``update_id``.

        If a ticker with a larger id has already arrived the event is compared at once. Update ids
        must grow; an id that does not is counted and ignored.
        """
        self._expire(now_mono_ns)
        if self._pending and update_id <= self._pending[-1].update_id:
            self._book_regressions += 1
            return ()
        if len(self._pending) >= self._max_pending:
            self._pending.popleft()
            self._overflowed += 1
        quote = _Quote(top.bid, top.bid_quantity, top.ask, top.ask_quantity)
        self._pending.append(_Pending(update_id, quote, now_mono_ns))
        self._recorded += 1
        return self._resolve(now_mono_ns)

    def record_ticker(self, top: BookTop, now_mono_ns: int) -> tuple[CheckResult, ...]:
        """Take one real-time ``bookTicker`` row (arrival order) and compare what it settles.

        Every recorded depth event with ``u_e`` below the ticker's update id is compared with the
        newest earlier ticker with ``u <= u_e``. A row whose id does not exceed the newest one held
        (a duplicate or a reorder) is counted and ignored.
        """
        self._tickers_seen += 1
        tickers = self._tickers
        if tickers and top.update_id <= tickers[-1].update_id:
            self._ticker_regressions += 1
            return ()
        tickers.append(
            _Ticker(top.update_id, _Quote(top.bid, top.bid_qty, top.ask, top.ask_qty), now_mono_ns)
        )
        horizon = now_mono_ns - HISTORY_FACTOR * self._grace_ns
        while len(tickers) > 1 and tickers[0].received_ns < horizon:
            tickers.popleft()
        return self._resolve(now_mono_ns)

    def expire(self, now_mono_ns: int) -> int:
        """Drop recorded events that waited longer than the grace for a later ticker; the count."""
        return self._expire(now_mono_ns)

    # -- internals ----------------------------------------------------------------------------

    def _expire(self, now_mono_ns: int) -> int:
        dropped = 0
        pending = self._pending
        while pending and now_mono_ns - pending[0].recorded_ns > self._grace_ns:
            pending.popleft()
            dropped += 1
        self._expired += dropped
        return dropped

    def _covering(self, update_id: int) -> _Ticker | None:
        """The newest ticker with ``u <= update_id``, or None."""
        for ticker in reversed(self._tickers):
            if ticker.update_id <= update_id:
                return ticker
        return None

    def _resolve(self, now_mono_ns: int) -> tuple[CheckResult, ...]:
        """Compare every recorded event that a later ticker has settled."""
        tickers, pending = self._tickers, self._pending
        if not tickers:
            return ()
        newest = tickers[-1].update_id
        results: list[CheckResult] = []
        while pending and pending[0].update_id < newest:
            entry = pending.popleft()
            cover = self._covering(entry.update_id)
            if cover is None:
                self._uncovered += 1
                results.append(CheckResult.UNCOVERED)
            elif cover.quote == entry.quote:
                self._matched += 1
                self._streak = 0
                self._last_match_ns = now_mono_ns
                results.append(CheckResult.MATCH)
            else:
                self._mismatched += 1
                self._streak += 1
                self._max_streak = max(self._max_streak, self._streak)
                self._keep_sample(entry, cover)
                results.append(CheckResult.MISMATCH)
        return tuple(results)

    def _keep_sample(self, entry: _Pending, cover: _Ticker) -> None:
        if len(self._samples) < MAX_SAMPLES:
            text = (
                f"u={entry.update_id} book {entry.quote.describe()} "
                f"ticker(u={cover.update_id}) {cover.quote.describe()}"
            )
            self._samples.append(safe_sample(text))
