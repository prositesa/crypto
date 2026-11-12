"""The portal's chart-read policy for market.candles (P17 PLAN FN1); pure L0.

Owner document: .cache/p17-design/PLAN.md FN1 "market.candles" (served from CandleStore,
otherwise REST klines through the DATA lane by the kline weight tiers, under
runtime.dash.chart.weight_per_min 120 and an LRU cache of 256 pages; a cap breach answers
RATE_CAPPED and never queues), the key table of FN0 (runtime.dash.chart.weight_per_min 120) and
the verb table of section 4.4 (market.candles: read, DATA lane, capped). The later FN1 handler of
market.candles consumes this decision kernel; this module has no I/O, no host-clock read, no
configuration read, no network and no authority. Every time is an integer millisecond INPUT.

The portal cap is an extra SUB-CAP that sits ON TOP of the DATA-lane WeightBudget of
``trader_domain.rate_budget`` and never replaces it: a FETCH admitted here still asks the process's
WeightBudget for ``Lane.DATA``, which may refuse it with its own ``BudgetRefusal``. The portal cap
only keeps chart browsing from spending more than ``weight_per_min`` of that lane.

Order of a read (``plan_candle_read``): CandleStore first (SERVE_STORE, no weight, the cache and
the cap untouched), then the page cache for a CLOSED page only (SERVE_CACHE, the hit becomes the
most recent page, no weight), then the cap (FETCH with the charged weight and the new cap state,
or RATE_CAPPED). A FETCH does not touch the cache: the handler calls ``insert`` only after its
page arrived, with the same ``page_closed``, and drops the page data of the key ``insert`` evicts.

Cache rule: only a page that can no longer change is cached or served from the cache. The handler
supplies ``page_closed`` (the ``store_covers`` pattern): True only when every bar the page can hold
is closed by ``candles.is_bar_closed`` on the exchange clock, which treats a bar not known to be
closed as forming. The newest page (``before_ms`` null) is never closed, whatever its bars, because
the next bar joins it at every bar open: ``page_closed`` True with ``before_ms`` null is refused
with ValueError on every path, and a PageCache never holds such a key. ``insert`` leaves the cache
exactly as it is for a page that is not closed, and ``plan_candle_read`` asks the cache only when
``page_closed`` is True, so a page that can still change (the newest page, or a page whose
``before_ms`` falls inside a forming bar) is fetched or RATE_CAPPED at every read and the chart
never freezes on a forming bar. A cached page was closed when it was inserted, so its bars are
final; if the handler reports it open again, it is not served.

Weight: a page of ``limit`` bars costs exactly ``candles.kline_weight(limit)`` (the one klines
weight table: 1 below 100, 2 below 500, 5 up to 1000), never a constant and never a second table.

Window rule (half-open): a charge admitted at ``t`` counts at every instant ``now`` with
``t <= now < t + window_ms`` and is freed exactly at ``t + window_ms`` (inclusive at the new edge,
exclusive at the old edge). An admission at ``now`` therefore counts the charges with
``now - window_ms < t <= now``, and the weight admitted inside ANY half-open interval of
``window_ms`` milliseconds never exceeds ``weight_per_min``. ``window_ms`` is at least one
minute, so no minute ever carries more than ``weight_per_min`` either.

A refused read is not remembered and never queued: RATE_CAPPED (``PortalRefusalCode.RATE_CAPPED``)
carries the exact ``retry_after_ms``: the same read is refused against the same state at
``now + retry_after_ms - 1`` and admitted at ``now + retry_after_ms``. A ``now_ms`` below the last
admitted charge is refused with ValueError on every path.

``DEFAULT_CHART_POLICY`` holds the plan's values because runtime.dash.chart.weight_per_min is not
registered yet (the ``portal_stream.DEFAULT_POLICY`` precedent); a registered key replaces its
default here.
"""

from dataclasses import dataclass
from enum import StrEnum
from itertools import accumulate, pairwise
from typing import ClassVar, Final, Self

from pydantic import BaseModel, ConfigDict

from trader_domain.admin_wire import (
    PORTAL_CANDLES_MAX,
    MarketCandlesRequest,
    PortalRefusalCode,
    _CandleLimit,
    _Nat,
)
from trader_domain.candles import Timeframe, kline_weight
from trader_domain.market_ports import SHARED_POOL_WEIGHT_PER_MINUTE
from trader_domain.risk_intent import ReferenceSymbol

MAX_MS: Final = 2**63 - 1
MINUTE_MS: Final = 60_000
MAX_PAGE_WEIGHT: Final = kline_weight(PORTAL_CANDLES_MAX)
"""The heaviest portal page (1000 bars cost 5); every cap admits at least one such page."""
MAX_WEIGHT_PER_WINDOW: Final = SHARED_POOL_WEIGHT_PER_MINUTE
"""A sub-cap above the whole shared weight pool of one minute would mean nothing."""
MAX_PAGE_CACHE: Final = 4_096
"""Engineering bound, no document id: a page holds at most 1000 bars, so 4096 pages bound the
handler's page memory; the plan's cache is 256 pages."""


def _natural(value: object, what: str, *, minimum: int = 0, maximum: int = MAX_MS) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{what} must be a native integer in [{minimum}, {maximum}]")
    return value


@dataclass(frozen=True, slots=True)
class ChartReadPolicy:
    """The chart-read cap (weight per window), the page-cache size and the window, validated."""

    weight_per_min: int = 120
    page_cache: int = 256
    window_ms: int = 60_000

    def __post_init__(self) -> None:
        _natural(
            self.weight_per_min,
            "weight_per_min",
            minimum=MAX_PAGE_WEIGHT,
            maximum=MAX_WEIGHT_PER_WINDOW,
        )
        _natural(self.page_cache, "page_cache", minimum=1, maximum=MAX_PAGE_CACHE)
        _natural(self.window_ms, "window_ms", minimum=MINUTE_MS)


DEFAULT_CHART_POLICY: Final = ChartReadPolicy()
"""The plan values of FN1 and of the key runtime.dash.chart.weight_per_min (120), with the LRU of
256 pages and a window of one minute."""


def _policy(policy: object) -> ChartReadPolicy:
    if type(policy) is not ChartReadPolicy:
        raise ValueError("policy must be a ChartReadPolicy")
    return policy


class CandlePageKey(BaseModel):
    """One page of market.candles: the cache key and the unit of one weight charge.

    The fields reuse MarketCandlesRequest's own field types (``ReferenceSymbol``, ``Timeframe``,
    admin_wire's ``_Nat`` or null and ``_CandleLimit`` 1..PORTAL_CANDLES_MAX), so the key refuses
    exactly what the wire request refuses."""

    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always"
    )

    symbol: ReferenceSymbol
    tf: Timeframe
    before_ms: _Nat | None
    limit: _CandleLimit

    @classmethod
    def from_request(cls, request: MarketCandlesRequest) -> Self:
        """The page a validated market.candles request asks for."""
        if type(request) is not MarketCandlesRequest:
            raise ValueError("a market.candles request is required")
        return cls(
            symbol=request.symbol, tf=request.tf, before_ms=request.before_ms, limit=request.limit
        )


def _page_key(key: object) -> CandlePageKey:
    if type(key) is not CandlePageKey:
        raise ValueError("key must be a CandlePageKey")
    return key


def _page_closed(page: CandlePageKey, page_closed: object) -> bool:
    """The handler's word that every bar of ``page`` is closed; the newest page never is."""
    if type(page_closed) is not bool:
        raise ValueError("page_closed must be a native boolean")
    if page_closed and page.before_ms is None:
        raise ValueError("the newest page (before_ms null) can still change; it is never closed")
    return page_closed


# --- the weight cap ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Charge:
    """One admitted page: the instant it was admitted and the weight it was charged."""

    at_ms: int
    weight: int

    def __post_init__(self) -> None:
        _natural(self.at_ms, "at_ms")
        _natural(self.weight, "weight", minimum=1, maximum=MAX_PAGE_WEIGHT)


@dataclass(frozen=True, slots=True)
class ChartCapState:
    """The charges admitted inside the window at the last admission, oldest first."""

    charges: tuple[Charge, ...] = ()

    def __post_init__(self) -> None:
        if type(self.charges) is not tuple or any(type(c) is not Charge for c in self.charges):
            raise ValueError("charges must be a tuple of Charge")
        if len(self.charges) > MAX_WEIGHT_PER_WINDOW:
            raise ValueError("more charges than any cap admits")
        if any(later.at_ms < earlier.at_ms for earlier, later in pairwise(self.charges)):
            raise ValueError("a charge must not precede an earlier one in time")


EMPTY_CAP_STATE: Final = ChartCapState()


def _cap_state(state: object) -> ChartCapState:
    if type(state) is not ChartCapState:
        raise ValueError("state must be a ChartCapState")
    return state


def _now(state: ChartCapState, now_ms: object) -> int:
    now = _natural(now_ms, "now_ms")
    if state.charges and now < state.charges[-1].at_ms:
        raise ValueError("now_ms precedes the last admitted charge")
    return now


def _limit(limit: object) -> int:
    return _natural(limit, "limit", minimum=1, maximum=PORTAL_CANDLES_MAX)


class ReadAction(StrEnum):
    """What the market.candles handler does with one page."""

    SERVE_STORE = "SERVE_STORE"
    SERVE_CACHE = "SERVE_CACHE"
    FETCH = "FETCH"
    RATE_CAPPED = "RATE_CAPPED"


@dataclass(frozen=True, slots=True)
class Admit:
    """The cap admits the page: ``weight`` is charged and ``state`` replaces the caller's."""

    weight: int
    state: ChartCapState


@dataclass(frozen=True, slots=True)
class RateCapped:
    """The cap refuses the page now; nothing is charged, remembered or queued."""

    action: ClassVar[ReadAction] = ReadAction.RATE_CAPPED
    code: ClassVar[PortalRefusalCode] = PortalRefusalCode.RATE_CAPPED

    retry_after_ms: int

    def __post_init__(self) -> None:
        _natural(self.retry_after_ms, "retry_after_ms", minimum=1)


def _retry_after_ms(live: tuple[Charge, ...], excess: int, now: int, window_ms: int) -> int:
    """The wait until the oldest charges that free at least ``excess`` weight have expired."""
    freed = tuple(accumulate(charge.weight for charge in live))
    first = next(index for index, total in enumerate(freed) if total >= excess)
    return live[first].at_ms + window_ms - now


def admit(
    state: ChartCapState,
    limit: int,
    now_ms: int,
    policy: ChartReadPolicy = DEFAULT_CHART_POLICY,
) -> Admit | RateCapped:
    """Charge one page of ``limit`` bars at ``now_ms``, or refuse it with the exact wait."""
    checked_policy = _policy(policy)
    checked = _cap_state(state)
    now = _now(checked, now_ms)
    weight = kline_weight(_limit(limit))
    horizon = now - checked_policy.window_ms
    live = tuple(charge for charge in checked.charges if charge.at_ms > horizon)
    excess = sum(charge.weight for charge in live) + weight - checked_policy.weight_per_min
    if excess > 0:
        return RateCapped(_retry_after_ms(live, excess, now, checked_policy.window_ms))
    return Admit(weight, ChartCapState((*live, Charge(now, weight))))


# --- the page cache ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PageCache:
    """An immutable LRU index of closed page keys, least recently used first, at most
    ``capacity``; the newest page (``before_ms`` null) is never one of them."""

    capacity: int
    pages: tuple[CandlePageKey, ...] = ()

    def __post_init__(self) -> None:
        _natural(self.capacity, "capacity", minimum=1, maximum=MAX_PAGE_CACHE)
        if type(self.pages) is not tuple or any(type(p) is not CandlePageKey for p in self.pages):
            raise ValueError("pages must be a tuple of CandlePageKey")
        if any(page.before_ms is None for page in self.pages):
            raise ValueError("the newest page (before_ms null) can still change; it is not cached")
        if len(self.pages) > self.capacity:
            raise ValueError("more pages than the capacity")
        if len(set(self.pages)) != len(self.pages):
            raise ValueError("a page key appears twice")


def empty_page_cache(policy: ChartReadPolicy = DEFAULT_CHART_POLICY) -> PageCache:
    """An empty page cache of the policy's size."""
    return PageCache(_policy(policy).page_cache)


def _page_cache(cache: object) -> PageCache:
    if type(cache) is not PageCache:
        raise ValueError("cache must be a PageCache")
    return cache


def _without(pages: tuple[CandlePageKey, ...], page: CandlePageKey) -> tuple[CandlePageKey, ...]:
    return tuple(other for other in pages if other != page)


def lookup(cache: PageCache, key: CandlePageKey) -> PageCache | None:
    """The cache with ``key`` as its most recent page on a hit; None on a miss."""
    checked = _page_cache(cache)
    page = _page_key(key)
    if page not in checked.pages:
        return None
    rest = _without(checked.pages, page)
    return PageCache(checked.capacity, (*rest, page))


def insert(
    cache: PageCache, key: CandlePageKey, *, page_closed: bool
) -> tuple[PageCache, CandlePageKey | None]:
    """Make the closed page ``key`` the most recent page; a full cache evicts its least recently
    used key first. A page that is not closed leaves the cache exactly as it is.

    Returns the new cache and the evicted key (None when nothing was evicted, including when
    ``key`` was already cached or is not closed)."""
    checked = _page_cache(cache)
    page = _page_key(key)
    if not _page_closed(page, page_closed):
        return checked, None
    kept = _without(checked.pages, page)
    evicted: CandlePageKey | None = None
    if len(kept) == checked.capacity:
        evicted, kept = kept[0], kept[1:]
    return PageCache(checked.capacity, (*kept, page)), evicted


# --- the decision --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ServeStore:
    """CandleStore covers the page: no weight, the cache and the cap stay as they are."""

    action: ClassVar[ReadAction] = ReadAction.SERVE_STORE


@dataclass(frozen=True, slots=True)
class ServeCache:
    """The page is closed and cached: no weight; ``cache`` (the hit made most recent) replaces
    the caller's."""

    action: ClassVar[ReadAction] = ReadAction.SERVE_CACHE

    cache: PageCache


@dataclass(frozen=True, slots=True)
class Fetch:
    """Fetch the page through the DATA lane: ``weight`` is charged and ``cap`` replaces the
    caller's cap state. The DATA-lane WeightBudget still decides the request itself; the page
    that arrives goes to ``insert`` with the same ``page_closed``."""

    action: ClassVar[ReadAction] = ReadAction.FETCH

    weight: int
    cap: ChartCapState


CandleReadPlan = ServeStore | ServeCache | Fetch | RateCapped


def plan_candle_read(
    key: CandlePageKey,
    *,
    store_covers: bool,
    page_closed: bool,
    cache: PageCache,
    cap: ChartCapState,
    now_ms: int,
    policy: ChartReadPolicy = DEFAULT_CHART_POLICY,
) -> CandleReadPlan:
    """Decide one market.candles page: CandleStore first, then the cache (a closed page only),
    then the cap."""
    checked_policy = _policy(policy)
    page = _page_key(key)
    if type(store_covers) is not bool:
        raise ValueError("store_covers must be a native boolean")
    closed = _page_closed(page, page_closed)
    checked_cache = _page_cache(cache)
    if checked_cache.capacity != checked_policy.page_cache:
        raise ValueError("the page cache was built for another policy")
    checked_cap = _cap_state(cap)
    now = _now(checked_cap, now_ms)
    if store_covers:
        return ServeStore()
    hit = lookup(checked_cache, page) if closed else None
    if hit is not None:
        return ServeCache(hit)
    decision = admit(checked_cap, page.limit, now, checked_policy)
    if isinstance(decision, RateCapped):
        return decision
    return Fetch(decision.weight, decision.state)
