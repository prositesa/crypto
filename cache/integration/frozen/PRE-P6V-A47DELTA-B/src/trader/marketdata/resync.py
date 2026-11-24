"""The resync policy: how often a broken book may be rebuilt, and when a break is the connection's.

"A book broke. May it be rebuilt now, later, or not at all, and is this one book or the whole
link?" This module answers with the injected moment and nothing else; it opens no connection and
asks for no snapshot. Rebuilding is rationed because every rebuild costs a REST snapshot (20 weight
at the default depth) and because a book that keeps breaking is a symptom that a retry cannot cure:
the allowance is a sliding hour per symbol, the wait grows with each rebuild inside it, and past the
allowance the book is LEFT OUT (RESYNC_LIMITED, which the verdict reports as MISSING_ORDER_BOOK)
until the hour window has room again. Never a retry loop and never a silent book.

Owner document: MARKET_INTELLIGENCE.md MI-Q03 and section 11 rule MD-34 (more resyncs per hour than
    ``book.max_resyncs_per_hour`` leave the book out until the window slides); the Phase 3 design of
    2026-10-10 (task T12: "If the same event hits at least data.global_stale_frac of the local books
    together it is a connection fault (T11), not N resyncs").
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The rules, in one place:

* The ALLOWANCE is ``max_per_hour`` rebuilds per symbol in any sliding hour. A request that would be
  the next one is refused (``LIMITED``) until ``max(now + cooloff, the moment the oldest counted
  rebuild leaves the hour)``; the refusal is not counted, only the rebuilds that were allowed are.
* The WAIT before a rebuild is zero for the first one in the window and doubles with each further
  one (``BACKOFF_INITIAL_NS`` for the second, then twice that, up to ``BACKOFF_MAX_NS``): a single
  break is repaired at once, a book that breaks again and again is given time.
* The COMMON CAUSE. When the same instant breaks many books of ONE link (``common_fraction`` of the
  books on the link, and at least ``MIN_COMMON_BOOKS``, within ``COMMON_CAUSE_WINDOW_NS``) the fault
  is the connection's, not the books': the rebuilds already counted for that burst are given back to
  the symbols' allowances, the decision says so, and the caller ends the link (which rebuilds all
  its books from scratch). A reconnect is never counted as a resync.

Not thread safe: one owner, the asyncio loop of the hub.
"""

import math
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.clock import NS_PER_S

HOUR_NS: Final = 3600 * NS_PER_S
"""The sliding window of the allowance (``book.max_resyncs_per_hour``)."""

BACKOFF_INITIAL_NS: Final = NS_PER_S
"""Engineering bound, no document id: the wait before the SECOND rebuild inside the hour window
(the first is immediate); it doubles with each further one."""

BACKOFF_MAX_NS: Final = 60 * NS_PER_S
"""Engineering bound, no document id: the longest wait between two allowed rebuilds of one book."""

COMMON_CAUSE_WINDOW_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: books of one link that break within this long of each other
are one event (LIVE 2026-10-10: a depth stream pause or a server restart breaks every book at once;
unrelated breaks are minutes apart)."""

MIN_COMMON_BOOKS: Final = 2
"""Engineering bound, no document id: a common cause needs at least this many books on the link,
and this many of them broken together (one book cannot be a pattern)."""

MAX_TRACKED_SYMBOLS: Final = 1024
"""Engineering bound, no document id: symbols whose window the policy keeps; the oldest idle one is
forgotten beyond it (the watch set is at most 100)."""


class ResyncVerdict(StrEnum):
    """What the policy decided about one request."""

    START = "START"
    """Rebuild now; ``start_at_ns`` is the moment of the request."""
    DELAYED = "DELAYED"
    """Rebuild at ``start_at_ns`` (the backoff of a book that broke again)."""
    LIMITED = "LIMITED"
    """No rebuild before ``start_at_ns``: the allowance is used up (RESYNC_LIMITED)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ResyncSettings:
    """The numbers of the policy, NO defaults: the composition root fills them from the registry.

    ``max_per_hour`` is ``book.max_resyncs_per_hour``, ``cooloff_ns`` is ``book.resync_cooloff_s``,
    ``common_fraction`` is ``data.global_stale_frac`` (a share of the books of a link, in (0, 1]).
    """

    max_per_hour: int
    cooloff_ns: int
    common_fraction: float

    def __post_init__(self) -> None:
        """Refuse a number that no configuration could hold."""
        for label, value in (("max_per_hour", self.max_per_hour), ("cooloff_ns", self.cooloff_ns)):
            if type(value) is not int or value < 1:
                raise ValueError(f"{label} must be an int of at least 1")
        fraction: object = self.common_fraction
        if not isinstance(fraction, float) or math.isnan(fraction) or not 0 < fraction <= 1:
            raise ValueError("common_fraction must be a float in (0, 1]")


@dataclass(frozen=True, slots=True, kw_only=True)
class ResyncDecision:
    """The answer to one request.

    ``resyncs_in_window`` counts the rebuilds charged to the symbol in the last hour AFTER this
    decision. ``common_cause`` is True when the break is the connection's; ``common_symbols`` names
    the books of the link that broke together (sorted), the symbol of the request included.
    """

    verdict: ResyncVerdict
    start_at_ns: int
    resyncs_in_window: int
    common_cause: bool = False
    common_symbols: tuple[str, ...] = ()


@dataclass(slots=True)
class _Burst:
    at_ns: int
    symbol: str
    link: str


@dataclass(frozen=True, slots=True)
class ResyncCounters:
    """What the policy has decided so far (plain counts)."""

    requests: int
    started: int
    delayed: int
    limited: int
    common_cause_events: int
    refunded: int


class ResyncPolicy:
    """The allowance, the backoff and the common-cause rule for the rebuilds of local books."""

    def __init__(self, settings: ResyncSettings) -> None:
        """Create a policy with empty windows."""
        self._settings = settings
        self._windows: dict[str, deque[int]] = {}
        self._limited_until: dict[str, int] = {}
        self._bursts: deque[_Burst] = deque()
        self._requests = 0
        self._started = 0
        self._delayed = 0
        self._limited = 0
        self._common = 0
        self._refunded = 0

    # -- reading ------------------------------------------------------------------------------

    @property
    def counters(self) -> ResyncCounters:
        """What the policy has decided so far."""
        return ResyncCounters(
            requests=self._requests,
            started=self._started,
            delayed=self._delayed,
            limited=self._limited,
            common_cause_events=self._common,
            refunded=self._refunded,
        )

    def in_window(self, symbol: str, now_ns: int) -> int:
        """The rebuilds charged to ``symbol`` in the hour up to ``now_ns``."""
        window = self._windows.get(symbol)
        if window is None:
            return 0
        self._prune(window, now_ns)
        return len(window)

    def limited_until(self, symbol: str, now_ns: int) -> int | None:
        """The moment until which ``symbol`` is left out, or None when it is not."""
        until = self._limited_until.get(symbol)
        if until is None:
            return None
        if now_ns >= until:
            del self._limited_until[symbol]
            return None
        return until

    def forget(self, symbol: str) -> None:
        """Forget a symbol that is no longer watched (its window and its refusal)."""
        self._windows.pop(symbol, None)
        self._limited_until.pop(symbol, None)

    # -- the decision -------------------------------------------------------------------------

    def request(self, symbol: str, link: str, now_ns: int, books_on_link: int) -> ResyncDecision:
        """Decide whether the book of ``symbol`` (on ``link``) may be rebuilt, and when.

        ``books_on_link`` is how many local books the link feeds (the watch set on it). The
        request is recorded as a rebuild only when it is allowed and is not the connection's fault.
        """
        self._requests += 1
        group = self._note_burst(symbol, link, now_ns)
        threshold = max(MIN_COMMON_BOOKS, math.ceil(self._settings.common_fraction * books_on_link))
        if books_on_link >= MIN_COMMON_BOOKS and len(group) >= threshold:
            return self._common_cause(symbol, group, now_ns)
        if symbol not in self._windows and len(self._windows) >= MAX_TRACKED_SYMBOLS:
            self._forget_idle()
        window = self._windows.setdefault(symbol, deque())
        self._prune(window, now_ns)
        until = self._limited_until.get(symbol)
        if until is not None and now_ns < until:
            return self._refuse(until, len(window))
        self._limited_until.pop(symbol, None)
        allowed = self._settings.max_per_hour
        if len(window) >= allowed:
            until = max(now_ns + self._settings.cooloff_ns, window[len(window) - allowed] + HOUR_NS)
            self._limited_until[symbol] = until
            return self._refuse(until, len(window))
        delay = 0 if not window else min(BACKOFF_MAX_NS, BACKOFF_INITIAL_NS << (len(window) - 1))
        window.append(now_ns)
        if delay == 0:
            self._started += 1
            return ResyncDecision(
                verdict=ResyncVerdict.START, start_at_ns=now_ns, resyncs_in_window=len(window)
            )
        self._delayed += 1
        return ResyncDecision(
            verdict=ResyncVerdict.DELAYED,
            start_at_ns=now_ns + delay,
            resyncs_in_window=len(window),
        )

    # -- internals ----------------------------------------------------------------------------

    @staticmethod
    def _prune(window: deque[int], now_ns: int) -> None:
        horizon = now_ns - HOUR_NS
        while window and window[0] <= horizon:
            window.popleft()

    def _refuse(self, until_ns: int, in_window: int) -> ResyncDecision:
        self._limited += 1
        return ResyncDecision(
            verdict=ResyncVerdict.LIMITED, start_at_ns=until_ns, resyncs_in_window=in_window
        )

    def _note_burst(self, symbol: str, link: str, now_ns: int) -> tuple[str, ...]:
        """Remember this break; the symbols of ``link`` that broke within the common window."""
        bursts = self._bursts
        horizon = now_ns - COMMON_CAUSE_WINDOW_NS
        while bursts and bursts[0].at_ns < horizon:
            bursts.popleft()
        bursts.append(_Burst(now_ns, symbol, link))
        return tuple(sorted({item.symbol for item in bursts if item.link == link}))

    def _common_cause(self, symbol: str, group: tuple[str, ...], now_ns: int) -> ResyncDecision:
        """The break is the connection's: give back the rebuilds counted for this burst."""
        self._common += 1
        horizon = now_ns - COMMON_CAUSE_WINDOW_NS
        for member in group:
            window = self._windows.get(member)
            if window is None:
                continue
            while window and window[-1] >= horizon:
                window.pop()
                self._refunded += 1
        self._started += 1
        return ResyncDecision(
            verdict=ResyncVerdict.START,
            start_at_ns=now_ns,
            resyncs_in_window=self.in_window(symbol, now_ns),
            common_cause=True,
            common_symbols=group,
        )

    def _forget_idle(self) -> None:
        """Forget the symbol whose window is empty or oldest; keeps the table bounded."""
        idle = [name for name, window in self._windows.items() if not window]
        if idle:
            for name in idle:
                del self._windows[name]
            return
        oldest = min(self._windows, key=lambda name: self._windows[name][-1])
        del self._windows[oldest]
        self._limited_until.pop(oldest, None)
