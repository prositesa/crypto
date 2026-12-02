"""P17 FN1: the pure chart-read policy of market.candles (weight sub-cap, page cache, decision).

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_candle_reads`` and once on an executed copy of the real source with one
fault, and the faulty copy must turn it RED (lesson 81). The copy is written to the test's own
temporary directory and loaded through importlib, so no exec call and no suppression is needed.
The two time guards of a plain admission (``now_ms`` against the last charge, and the state's own
time check) each hold alone; only the combined fault admits a step back in time (lesson 46). The
same holds for the two guards that keep a page that can still change off the chart (``insert``
skips it, ``plan_candle_read`` does not ask the cache for it): each has its own control, and only
the combined fault serves a refetched open page from the cache.
"""

import importlib.util
import sys
from collections.abc import Callable
from dataclasses import fields
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from trader_domain import portal_candle_reads
from trader_domain.admin_wire import PORTAL_CANDLES_MAX, MarketCandlesRequest, PortalRefusalCode
from trader_domain.candles import Timeframe, kline_weight

SOURCE_PATH = Path(portal_candle_reads.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]

PLAN_CAP = 120
PLAN_PAGES = 256
PLAN_WINDOW_MS = 60_000
HEAVY = PORTAL_CANDLES_MAX
"""A page of 1000 bars costs 5, so 24 of them fill the plan's cap of 120."""
HEAVY_WEIGHT = 5
HEAVY_PAGES_PER_CAP = PLAN_CAP // HEAVY_WEIGHT

_serial = count()


@pytest.fixture
def mutant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mutant:
    """Load a copy of the real portal_candle_reads text with each (old, new) applied once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        number = next(_serial)
        name = f"trader_domain.p17_portal_candle_reads_mutant_{number}"
        path = tmp_path / f"portal_candle_reads_mutant_{number}.py"
        path.write_bytes(source.encode("utf-8"))
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    try:
        check(module)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


def _refuses_value(call: Callable[..., object], *args: object, **kwargs: object) -> bool:
    try:
        call(*args, **kwargs)
    except ValueError:
        return True
    return False


def _admit(m: ModuleType, state: Any, limit: int, now_ms: int, policy: Any = None) -> Any:
    """One admission; a ValueError where a decision is due is a failed control, not an error."""
    chosen = m.DEFAULT_CHART_POLICY if policy is None else policy
    try:
        return m.admit(state, limit, now_ms, chosen)
    except ValueError as error:
        raise AssertionError(f"no decision at {now_ms}: {error}") from error


def _plan(m: ModuleType, key: Any, **kwargs: Any) -> Any:
    try:
        return m.plan_candle_read(key, **kwargs)
    except ValueError as error:
        raise AssertionError(f"no read plan: {error}") from error


def _insert(m: ModuleType, cache: Any, key: Any, *, page_closed: bool) -> Any:
    """One insert; a ValueError where a cache is due is a failed control, not an error."""
    try:
        return m.insert(cache, key, page_closed=page_closed)
    except ValueError as error:
        raise AssertionError(f"no insert: {error}") from error


def _fill(m: ModuleType, at_ms: int, pages: int, *, limit: int = HEAVY, state: Any = None) -> Any:
    current = m.EMPTY_CAP_STATE if state is None else state
    for _ in range(pages):
        decision = _admit(m, current, limit, at_ms)
        assert type(decision) is m.Admit, f"page refused while filling at {at_ms}"
        current = decision.state
    return current


def _key(m: ModuleType, before_ms: int | None = 0, *, limit: int = HEAVY) -> Any:
    return m.CandlePageKey(symbol="BTCUSDT", tf=Timeframe.M1, before_ms=before_ms, limit=limit)


def _in_window(admitted: list[tuple[int, int]], at_ms: int, window_ms: int) -> int:
    """The oracle: weight of the charges that count at ``at_ms`` (half-open window)."""
    return sum(weight for t, weight in admitted if at_ms - window_ms < t <= at_ms)


def _assert_window_property(
    m: ModuleType, cap: int, window_ms: int, steps: list[tuple[int, int]]
) -> None:
    """Replay (limit, gap) steps and compare every decision with the oracle; then no half-open
    interval of ``window_ms`` holds more than ``cap`` admitted weight."""
    policy = m.ChartReadPolicy(weight_per_min=cap, window_ms=window_ms)
    state = m.EMPTY_CAP_STATE
    now = 0
    admitted: list[tuple[int, int]] = []
    for limit, gap in steps:
        now += gap
        weight = kline_weight(limit)
        decision = _admit(m, state, limit, now, policy)
        if _in_window(admitted, now, window_ms) + weight <= cap:
            assert type(decision) is m.Admit, f"a page that fits was refused at {now}"
            assert decision.weight == weight
            admitted.append((now, weight))
            state = decision.state
            continue
        assert type(decision) is m.RateCapped, f"a page past the cap was admitted at {now}"
        retry = decision.retry_after_ms
        assert _in_window(admitted, now + retry, window_ms) + weight <= cap
        assert _in_window(admitted, now + retry - 1, window_ms) + weight > cap
    for start, _weight in admitted:
        inside = sum(weight for t, weight in admitted if start <= t < start + window_ms)
        assert inside <= cap, f"{inside} weight inside the window that starts at {start}"


FIXED_STEPS: list[tuple[int, int]] = [
    *[(HEAVY, 0)] * (HEAVY_PAGES_PER_CAP + 1),
    (1, 0),
    (499, 30_000),
    (499, 0),
    (HEAVY, 30_000),
    (HEAVY, 30_000),
    *[(99, 1)] * 5,
]


# --- the controls -------------------------------------------------------------------------------


def check_plan_defaults(m: ModuleType) -> None:
    policy = m.DEFAULT_CHART_POLICY
    assert (policy.weight_per_min, policy.page_cache, policy.window_ms) == (
        PLAN_CAP,
        PLAN_PAGES,
        PLAN_WINDOW_MS,
    )
    assert m.ChartReadPolicy() == policy
    assert m.empty_page_cache().capacity == PLAN_PAGES
    full = _fill(m, 0, HEAVY_PAGES_PER_CAP)
    assert type(m.admit(full, 1, 0)) is m.RateCapped


_POLICIES_ACCEPTED: tuple[dict[str, object], ...] = (
    {"weight_per_min": HEAVY_WEIGHT},
    {"weight_per_min": 2_400},
    {"page_cache": 1},
    {"page_cache": 4_096},
    {"window_ms": PLAN_WINDOW_MS},
    {"window_ms": 3_600_000},
)
_POLICIES_REFUSED: tuple[dict[str, object], ...] = (
    {"weight_per_min": HEAVY_WEIGHT - 1},
    {"weight_per_min": 0},
    {"weight_per_min": 2_401},
    {"weight_per_min": True},
    {"weight_per_min": 120.0},
    {"page_cache": 0},
    {"page_cache": 4_097},
    {"page_cache": True},
    {"window_ms": PLAN_WINDOW_MS - 1},
    {"window_ms": 0},
    {"window_ms": 2**63},
)


def check_policy_validated(m: ModuleType) -> None:
    for kwargs in _POLICIES_ACCEPTED:
        m.ChartReadPolicy(**kwargs)
    for kwargs in _POLICIES_REFUSED:
        assert _refuses_value(m.ChartReadPolicy, **kwargs), kwargs
    assert _refuses_value(m.admit, m.EMPTY_CAP_STATE, 1, 0, object())
    assert _refuses_value(m.empty_page_cache, object())


def check_cap_holds(m: ModuleType) -> None:
    _assert_window_property(m, PLAN_CAP, PLAN_WINDOW_MS, FIXED_STEPS)


def check_window_frees_old_charges(m: ModuleType) -> None:
    full = _fill(m, 0, HEAVY_PAGES_PER_CAP)
    decision = _admit(m, full, HEAVY, PLAN_WINDOW_MS)
    assert type(decision) is m.Admit, "the charges of a past window still count"
    assert decision.state.charges == (m.Charge(PLAN_WINDOW_MS, HEAVY_WEIGHT),)


def check_window_edge(m: ModuleType) -> None:
    """Half-open: a charge at t counts up to t + window - 1 and is freed exactly at t + window."""
    start = 1_000
    full = _fill(m, start, HEAVY_PAGES_PER_CAP)
    last_counted = _admit(m, full, HEAVY, start + PLAN_WINDOW_MS - 1)
    assert type(last_counted) is m.RateCapped
    assert last_counted.retry_after_ms == 1
    freed = _admit(m, full, HEAVY, start + PLAN_WINDOW_MS)
    assert type(freed) is m.Admit, "a charge still counts at its own edge"


def check_retry_after_exact(m: ModuleType) -> None:
    state = _fill(m, 0, 1, limit=1)
    state = _fill(m, 5_000, HEAVY_PAGES_PER_CAP - 1, state=state)
    state = _fill(m, 6_000, 2, limit=100, state=state)
    for limit, asked_ms, retry_ms in ((HEAVY, 20_000, 45_000), (1, 20_000, 40_000)):
        refused = _admit(m, state, limit, asked_ms)
        assert type(refused) is m.RateCapped
        assert refused.retry_after_ms == retry_ms, (limit, refused.retry_after_ms)
        just_before = _admit(m, state, limit, asked_ms + retry_ms - 1)
        assert type(just_before) is m.RateCapped
        assert just_before.retry_after_ms == 1
        assert type(_admit(m, state, limit, asked_ms + retry_ms)) is m.Admit


def check_weight_is_the_kline_tier(m: ModuleType) -> None:
    for limit, weight in ((1, 1), (99, 1), (100, 2), (499, 2), (500, 5), (1_000, 5)):
        assert kline_weight(limit) == weight
        decision = _admit(m, m.EMPTY_CAP_STATE, limit, 7)
        assert type(decision) is m.Admit
        assert decision.weight == weight, (limit, decision.weight)
        assert decision.state.charges == (m.Charge(7, weight),)
    middle = _fill(m, 0, PLAN_CAP // 2, limit=100)
    assert type(_admit(m, middle, 1, 0)) is m.RateCapped
    for outside in (0, PORTAL_CANDLES_MAX + 1, 1_500, -1, True, 5.0):
        assert _refuses_value(m.admit, m.EMPTY_CAP_STATE, outside, 0), outside


def check_clock_regression_refused(m: ModuleType) -> None:
    one = _fill(m, 1_000, 1, limit=1)
    assert type(_admit(m, one, 1, 1_000)) is m.Admit, "the same millisecond is not a regression"
    full = _fill(m, 1_000, HEAVY_PAGES_PER_CAP)
    assert _refuses_value(m.admit, full, 1, 999), "a capped step back in time passed"
    cache, _evicted = m.insert(m.empty_page_cache(), _key(m), page_closed=True)
    for store_covers, page in ((True, _key(m, 1)), (False, _key(m))):
        assert _refuses_value(
            m.plan_candle_read,
            page,
            store_covers=store_covers,
            page_closed=True,
            cache=cache,
            cap=one,
            now_ms=999,
        ), store_covers
    for now_ms in (-1, True, 2**63, 1_000.5):
        assert _refuses_value(m.admit, m.EMPTY_CAP_STATE, 1, now_ms), now_ms


def check_plain_regression_refused(m: ModuleType) -> None:
    one = _fill(m, 1_000, 1, limit=1)
    assert _refuses_value(m.admit, one, 1, 999)


def check_state_validated(m: ModuleType) -> None:
    charge = m.Charge
    assert _refuses_value(m.ChartCapState, (charge(1_000, 1), charge(999, 1)))
    m.ChartCapState((charge(5, 1), charge(5, 1)))
    assert _refuses_value(m.ChartCapState, [charge(5, 1)])
    assert _refuses_value(m.ChartCapState, ((5, 1),))
    assert _refuses_value(m.ChartCapState, tuple(charge(0, 1) for _ in range(2_401)))
    for at_ms, weight in ((0, 0), (0, HEAVY_WEIGHT + 1), (-1, 1), (True, 1), (0, True)):
        assert _refuses_value(charge, at_ms, weight), (at_ms, weight)
    assert _refuses_value(m.admit, ((1, 1),), 1, 0)


_MIRROR_BASE: dict[str, object] = {
    "symbol": "BTCUSDT",
    "tf": Timeframe.H1,
    "before_ms": None,
    "limit": 500,
}
_MIRROR_CASES: tuple[tuple[str, object, bool | None], ...] = (
    ("symbol", "BTCUSDT", True),
    ("symbol", "1000PEPEUSDT", True),
    ("symbol", "B" * 64, True),
    ("symbol", "B" * 65, False),
    ("symbol", "BTC-USDT", False),
    ("symbol", "btcusdt", False),
    ("symbol", "", False),
    ("symbol", "BTC USDT", False),
    ("symbol", 7, False),
    ("symbol", None, False),
    *(("tf", timeframe, True) for timeframe in Timeframe),
    ("tf", "1m", None),
    ("tf", "2m", False),
    ("tf", None, False),
    ("before_ms", None, True),
    ("before_ms", 0, True),
    ("before_ms", 2**63 - 1, True),
    ("before_ms", 2**63, False),
    ("before_ms", -1, False),
    ("before_ms", True, False),
    ("before_ms", 1.0, False),
    ("before_ms", "5", False),
    ("limit", 1, True),
    ("limit", 499, True),
    ("limit", PORTAL_CANDLES_MAX, True),
    ("limit", 0, False),
    ("limit", PORTAL_CANDLES_MAX + 1, False),
    ("limit", 1_500, False),
    ("limit", True, False),
    ("limit", 5.0, False),
    ("limit", None, False),
)
"""(field, value, expected); None: only the mirror is asserted."""


def _request_accepts(field: str, value: object) -> bool:
    payload = {"v": 1, "request_id": "candles-1", "verb": "market.candles", **_MIRROR_BASE}
    try:
        MarketCandlesRequest.model_validate({**payload, field: value})
    except ValidationError:
        return False
    return True


def _key_accepts(m: ModuleType, field: str, value: object) -> bool:
    try:
        m.CandlePageKey.model_validate({**_MIRROR_BASE, field: value})
    except ValidationError:
        return False
    return True


def check_key_mirrors_request(m: ModuleType) -> None:
    for field, value, expected in _MIRROR_CASES:
        accepted = _key_accepts(m, field, value)
        assert accepted == _request_accepts(field, value), (field, value)
        if expected is not None:
            assert accepted is expected, (field, value)
    request = MarketCandlesRequest(
        v=1,
        request_id="candles-2",
        verb="market.candles",
        symbol="ETHUSDT",
        tf=Timeframe.M15,
        before_ms=123_000,
        limit=750,
    )
    key = m.CandlePageKey.from_request(request)
    assert (key.symbol, key.tf, key.before_ms, key.limit) == (
        "ETHUSDT",
        Timeframe.M15,
        123_000,
        750,
    )
    assert key == m.CandlePageKey(symbol="ETHUSDT", tf=Timeframe.M15, before_ms=123_000, limit=750)
    assert _refuses_value(m.CandlePageKey.from_request, _MIRROR_BASE)
    assert _refuses_value(m.CandlePageKey.model_validate, {**_MIRROR_BASE, "verb": "x"})


def check_lru_refresh_and_eviction(m: ModuleType) -> None:
    keys = [_key(m, n) for n in range(PLAN_PAGES + 1)]
    cache = m.empty_page_cache()
    for key in keys[:PLAN_PAGES]:
        cache, evicted = m.insert(cache, key, page_closed=True)
        assert evicted is None
    assert cache.pages == tuple(keys[:PLAN_PAGES])
    assert m.lookup(cache, keys[PLAN_PAGES]) is None
    hit = m.lookup(cache, _key(m, 0))
    assert hit is not None
    assert hit.pages == (*keys[1:PLAN_PAGES], keys[0]), "a hit is not the most recent page"
    full, evicted = m.insert(hit, keys[PLAN_PAGES], page_closed=True)
    assert evicted == keys[1], "the 257th page did not evict the least recently used key"
    assert full.pages == (*keys[2:PLAN_PAGES], keys[0], keys[PLAN_PAGES])
    again, evicted = m.insert(full, keys[2], page_closed=True)
    assert evicted is None
    assert again.pages == (*keys[3:PLAN_PAGES], keys[0], keys[PLAN_PAGES], keys[2])
    assert _refuses_value(m.PageCache, 2, (keys[0], keys[0]))
    assert _refuses_value(m.PageCache, 1, (keys[0], keys[1]))
    assert _refuses_value(m.PageCache, 0)
    assert _refuses_value(m.PageCache, 2, [keys[0]])
    assert _refuses_value(m.lookup, cache, "BTCUSDT")
    assert _refuses_value(m.insert, cache, None, page_closed=True)


def check_store_first_charges_nothing(m: ModuleType) -> None:
    full = _fill(m, 0, HEAVY_PAGES_PER_CAP)
    cached, _evicted = m.insert(m.empty_page_cache(), _key(m), page_closed=True)
    for cache in (m.empty_page_cache(), cached):
        served = _plan(
            m, _key(m), store_covers=True, page_closed=True, cache=cache, cap=full, now_ms=0
        )
        assert type(served) is m.ServeStore, "a store-covered page was charged or capped"
        assert served.action is m.ReadAction.SERVE_STORE
    fetched = _plan(
        m,
        _key(m),
        store_covers=False,
        page_closed=True,
        cache=m.empty_page_cache(),
        cap=m.EMPTY_CAP_STATE,
        now_ms=3,
    )
    assert type(fetched) is m.Fetch
    assert (fetched.weight, fetched.cap.charges) == (HEAVY_WEIGHT, (m.Charge(3, HEAVY_WEIGHT),))
    assert _refuses_value(
        m.plan_candle_read,
        _key(m),
        store_covers=1,
        page_closed=True,
        cache=m.empty_page_cache(),
        cap=m.EMPTY_CAP_STATE,
        now_ms=0,
    )
    other = m.empty_page_cache(m.ChartReadPolicy(page_cache=8))
    assert _refuses_value(
        m.plan_candle_read,
        _key(m),
        store_covers=True,
        page_closed=True,
        cache=other,
        cap=full,
        now_ms=0,
    )


def check_cache_hit_charges_nothing(m: ModuleType) -> None:
    full = _fill(m, 0, HEAVY_PAGES_PER_CAP)
    cache, _evicted = m.insert(m.empty_page_cache(), _key(m, 0), page_closed=True)
    cache, _evicted = m.insert(cache, _key(m, 1), page_closed=True)
    served = _plan(
        m, _key(m, 0), store_covers=False, page_closed=True, cache=cache, cap=full, now_ms=10
    )
    assert type(served) is m.ServeCache, "a cached page was charged or capped"
    assert served.action is m.ReadAction.SERVE_CACHE
    assert served.cache.pages == (_key(m, 1), _key(m, 0))
    missed = _plan(
        m, _key(m, 2), store_covers=False, page_closed=True, cache=cache, cap=full, now_ms=10
    )
    assert type(missed) is m.RateCapped


FORMING_BEFORE_MS = 90_000
"""A page key whose ``before_ms`` falls inside a forming 1m bar (the handler at exchange time
100_000 sees the bar that opened at 60_000 forming), so its handler reports it not closed."""


def check_newest_page_never_cached(m: ModuleType) -> None:
    """The newest page (``before_ms`` null) is never cached nor served from the cache: its first
    read and every later read fetch, and no input can make it count as closed."""
    newest = _key(m, None)
    empty = m.empty_page_cache()
    first = _plan(
        m,
        newest,
        store_covers=False,
        page_closed=False,
        cache=empty,
        cap=m.EMPTY_CAP_STATE,
        now_ms=0,
    )
    assert type(first) is m.Fetch
    after, evicted = _insert(m, empty, newest, page_closed=False)
    assert (after, evicted) == (empty, None), "the newest page was cached"
    again = _plan(
        m, newest, store_covers=False, page_closed=False, cache=after, cap=first.cap, now_ms=1
    )
    assert type(again) is m.Fetch, "the newest page was served from the cache"
    assert _refuses_value(m.insert, empty, newest, page_closed=True), "newest page cached"
    for store_covers in (False, True):
        assert _refuses_value(
            m.plan_candle_read,
            newest,
            store_covers=store_covers,
            page_closed=True,
            cache=empty,
            cap=m.EMPTY_CAP_STATE,
            now_ms=0,
        ), store_covers
    assert _refuses_value(m.PageCache, PLAN_PAGES, (newest,)), "a cache holds the newest page"
    for flag in (1, 0, None, "yes"):
        assert _refuses_value(m.insert, empty, _key(m), page_closed=flag), flag
        assert _refuses_value(
            m.plan_candle_read,
            _key(m),
            store_covers=False,
            page_closed=flag,
            cache=empty,
            cap=m.EMPTY_CAP_STATE,
            now_ms=0,
        ), flag


def check_open_page_never_cached(m: ModuleType) -> None:
    """A page that can still change is not cached by insert, and not served from the cache by
    plan_candle_read even when a closed copy of its key is cached."""
    forming = _key(m, FORMING_BEFORE_MS)
    empty = m.empty_page_cache()
    skipped, evicted = _insert(m, empty, forming, page_closed=False)
    assert (skipped, evicted) == (empty, None), "insert cached a page that can still change"
    holding, evicted = _insert(m, empty, forming, page_closed=True)
    assert (holding.pages, evicted) == ((forming,), None)
    kept, evicted = _insert(m, holding, forming, page_closed=False)
    assert (kept, evicted) == (holding, None)
    full = _fill(m, 0, HEAVY_PAGES_PER_CAP)
    capped = _plan(
        m, forming, store_covers=False, page_closed=False, cache=holding, cap=full, now_ms=10
    )
    assert type(capped) is m.RateCapped, "an open page was served from the cache"
    fetched = _plan(
        m,
        forming,
        store_covers=False,
        page_closed=False,
        cache=holding,
        cap=m.EMPTY_CAP_STATE,
        now_ms=10,
    )
    assert type(fetched) is m.Fetch, "an open page was served from the cache"
    served = _plan(
        m, forming, store_covers=False, page_closed=True, cache=holding, cap=full, now_ms=10
    )
    assert type(served) is m.ServeCache, "the closed page was not served from the cache"


def check_open_page_refetched(m: ModuleType) -> None:
    """The handler's own flow for a page that can still change: read, insert what arrived with
    page_closed False, read again. Every read fetches fresh bars; none is served from the cache."""
    forming = _key(m, FORMING_BEFORE_MS)
    cache = m.empty_page_cache()
    cap = m.EMPTY_CAP_STATE
    for now_ms in (0, 1, 2):
        read = _plan(
            m, forming, store_covers=False, page_closed=False, cache=cache, cap=cap, now_ms=now_ms
        )
        assert type(read) is m.Fetch, f"an open page was served from the cache at {now_ms}"
        cap = read.cap
        cache, _evicted = _insert(m, cache, forming, page_closed=False)


def check_rate_capped_never_queues(m: ModuleType) -> None:
    full = _fill(m, 0, HEAVY_PAGES_PER_CAP)
    cache = m.empty_page_cache()
    for now_ms in range(10, 15):
        refused = _plan(
            m, _key(m), store_covers=False, page_closed=True, cache=cache, cap=full, now_ms=now_ms
        )
        assert type(refused) is m.RateCapped
        assert refused.retry_after_ms == PLAN_WINDOW_MS - now_ms
        assert refused.code is PortalRefusalCode.RATE_CAPPED
        assert refused.action is m.ReadAction.RATE_CAPPED
        assert [field.name for field in fields(refused)] == ["retry_after_ms"]
    later = _plan(
        m,
        _key(m),
        store_covers=False,
        page_closed=True,
        cache=cache,
        cap=full,
        now_ms=PLAN_WINDOW_MS,
    )
    assert type(later) is m.Fetch, "earlier refusals were remembered"
    assert later.cap.charges == (m.Charge(PLAN_WINDOW_MS, HEAVY_WEIGHT),)


CHECKS: tuple[Check, ...] = (
    check_plan_defaults,
    check_policy_validated,
    check_cap_holds,
    check_window_frees_old_charges,
    check_window_edge,
    check_retry_after_exact,
    check_weight_is_the_kline_tier,
    check_clock_regression_refused,
    check_plain_regression_refused,
    check_state_validated,
    check_key_mirrors_request,
    check_lru_refresh_and_eviction,
    check_store_first_charges_nothing,
    check_cache_hit_charges_nothing,
    check_newest_page_never_cached,
    check_open_page_never_cached,
    check_open_page_refetched,
    check_rate_capped_never_queues,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_candle_reads)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: a loaded copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_candle_reads
    for check in CHECKS:
        check(copy)


# --- the faults ---------------------------------------------------------------------------------

NO_CAP = ("    if excess > 0:\n", "    if False:\n")
NEVER_FREES = (
    "    live = tuple(charge for charge in checked.charges if charge.at_ms > horizon)\n",
    "    live = checked.charges\n",
)
OLD_EDGE_COUNTED = ("if charge.at_ms > horizon)", "if charge.at_ms >= horizon)")
CONSTANT_WEIGHT = ("    weight = kline_weight(_limit(limit))\n", "    weight = 1\n")
RETRY_LATE = (
    "    return live[first].at_ms + window_ms - now\n",
    "    return live[first].at_ms + window_ms - now + 1\n",
)
NO_REGRESSION_GUARD = (
    "    if state.charges and now < state.charges[-1].at_ms:\n",
    "    if False:\n",
)
NO_STATE_TIME_CHECK = (
    "        if any(later.at_ms < earlier.at_ms for earlier, later in pairwise(self.charges)):\n",
    "        if False:\n",
)
EVICTS_MOST_RECENT = (
    "        evicted, kept = kept[0], kept[1:]\n",
    "        evicted, kept = kept[-1], kept[:-1]\n",
)
HIT_NOT_REFRESHED = (
    "    return PageCache(checked.capacity, (*rest, page))\n",
    "    return checked\n",
)
STORE_IGNORED = ("    if store_covers:\n", "    if False:\n")
CACHE_SKIPPED = ("    if hit is not None:\n", "    if False:\n")
NEWEST_IN_CACHE = (
    "        if any(page.before_ms is None for page in self.pages):\n",
    "        if False:\n",
)
NEWEST_COUNTS_CLOSED = ("    if page_closed and page.before_ms is None:\n", "    if False:\n")
INSERTS_OPEN_PAGE = (
    "    if not _page_closed(page, page_closed):\n        return checked, None\n",
    "    _page_closed(page, page_closed)\n",
)
SERVES_OPEN_PAGE = (
    "    hit = lookup(checked_cache, page) if closed else None\n",
    "    hit = lookup(checked_cache, page)\n",
)
LIMIT_WIDENED = ("    limit: _CandleLimit\n", "    limit: int\n")
BEFORE_DROPPED = ("before_ms=request.before_ms", "before_ms=None")
PLAN_CAP_RAISED = ("    weight_per_min: int = 120\n", "    weight_per_min: int = 240\n")
NO_MIN_WEIGHT = ("            minimum=MAX_PAGE_WEIGHT,\n", "            minimum=1,\n")
WRONG_CODE = (
    "    code: ClassVar[PortalRefusalCode] = PortalRefusalCode.RATE_CAPPED\n",
    "    code: ClassVar[PortalRefusalCode] = PortalRefusalCode.LIMIT\n",
)

FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    ("the plan cap is raised", check_plan_defaults, (PLAN_CAP_RAISED,)),
    ("a cap below one page passes", check_policy_validated, (NO_MIN_WEIGHT,)),
    ("the cap check is removed", check_cap_holds, (NO_CAP,)),
    ("the window never frees old charges", check_window_frees_old_charges, (NEVER_FREES,)),
    ("a charge still counts at its old edge", check_window_edge, (OLD_EDGE_COUNTED,)),
    ("retry_after is one millisecond late", check_retry_after_exact, (RETRY_LATE,)),
    ("the weight is a constant 1", check_weight_is_the_kline_tier, (CONSTANT_WEIGHT,)),
    ("a step back in time passes", check_clock_regression_refused, (NO_REGRESSION_GUARD,)),
    (
        "a plain admission back in time passes",
        check_plain_regression_refused,
        (NO_REGRESSION_GUARD, NO_STATE_TIME_CHECK),
    ),
    ("a state out of time passes", check_state_validated, (NO_STATE_TIME_CHECK,)),
    ("the key accepts a limit the request refuses", check_key_mirrors_request, (LIMIT_WIDENED,)),
    ("from_request drops before_ms", check_key_mirrors_request, (BEFORE_DROPPED,)),
    ("the LRU evicts the most recent key", check_lru_refresh_and_eviction, (EVICTS_MOST_RECENT,)),
    ("a hit is not refreshed", check_lru_refresh_and_eviction, (HIT_NOT_REFRESHED,)),
    ("CandleStore is not asked first", check_store_first_charges_nothing, (STORE_IGNORED,)),
    ("the cache is not asked", check_cache_hit_charges_nothing, (CACHE_SKIPPED,)),
    ("a cache holds the newest page", check_newest_page_never_cached, (NEWEST_IN_CACHE,)),
    ("the newest page counts as closed", check_newest_page_never_cached, (NEWEST_COUNTS_CLOSED,)),
    (
        "the newest page is cached and served",
        check_newest_page_never_cached,
        (NEWEST_IN_CACHE, NEWEST_COUNTS_CLOSED),
    ),
    ("insert caches an open page", check_open_page_never_cached, (INSERTS_OPEN_PAGE,)),
    ("an open page is served from the cache", check_open_page_never_cached, (SERVES_OPEN_PAGE,)),
    (
        "a refetched open page is served from the cache",
        check_open_page_refetched,
        (INSERTS_OPEN_PAGE, SERVES_OPEN_PAGE),
    ),
    ("the refusal maps to another code", check_rate_capped_never_queues, (WRONG_CODE,)),
)


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _name, check, changes in FAULTS],
    ids=[name for name, _check, _changes in FAULTS],
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    check(portal_candle_reads)
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert {check for _name, check, _changes in FAULTS} == set(CHECKS)


def test_overlapping_time_guards_each_hold_alone(mutant: Mutant) -> None:
    """Lesson 46: a plain admission back in time meets two guards (``now_ms`` against the last
    charge, then the new state's own time check). Either one alone still refuses it; only the
    combined fault in FAULTS admits it."""
    check_plain_regression_refused(mutant(NO_REGRESSION_GUARD))
    check_plain_regression_refused(mutant(NO_STATE_TIME_CHECK))


def test_overlapping_cache_guards_each_hold_alone(mutant: Mutant) -> None:
    """Lesson 46: the handler's refetch of an open page meets two guards (``insert`` skips the
    open page, ``plan_candle_read`` does not ask the cache for it). Either one alone still fetches
    every read; only the combined fault in FAULTS serves the open page from the cache. Each single
    fault has its own control in FAULTS (check_open_page_never_cached)."""
    check_open_page_refetched(mutant(INSERTS_OPEN_PAGE))
    check_open_page_refetched(mutant(SERVES_OPEN_PAGE))


# --- the property -------------------------------------------------------------------------------

_LIMITS = st.integers(min_value=1, max_value=PORTAL_CANDLES_MAX)
_GAPS = st.one_of(st.integers(min_value=0, max_value=2_000), st.integers(0, 2 * PLAN_WINDOW_MS))
_STEPS = st.lists(st.tuples(_LIMITS, _GAPS), min_size=1, max_size=80)
_CAPS = st.one_of(st.just(PLAN_CAP), st.integers(min_value=HEAVY_WEIGHT, max_value=130))
_WINDOWS = st.one_of(
    st.just(PLAN_WINDOW_MS), st.integers(min_value=PLAN_WINDOW_MS, max_value=3 * PLAN_WINDOW_MS)
)


@given(cap=_CAPS, window_ms=_WINDOWS, steps=_STEPS)
@example(cap=PLAN_CAP, window_ms=PLAN_WINDOW_MS, steps=FIXED_STEPS)
def test_no_sliding_window_ever_exceeds_the_cap(
    cap: int, window_ms: int, steps: list[tuple[int, int]]
) -> None:
    """Every decision equals the oracle (admit exactly when the half-open window has room, the
    exact retry_after otherwise), and no window of admitted charges exceeds the cap."""
    _assert_window_property(portal_candle_reads, cap, window_ms, steps)


def test_the_window_property_finds_the_cap_removed(mutant: Mutant) -> None:
    """The property is not a rubber stamp: on a copy without the cap check it fails."""
    copy = mutant(NO_CAP)

    @settings(database=None, report_multiple_bugs=False)
    @given(cap=_CAPS, window_ms=_WINDOWS, steps=_STEPS)
    @example(cap=PLAN_CAP, window_ms=PLAN_WINDOW_MS, steps=FIXED_STEPS)
    def window_property(cap: int, window_ms: int, steps: list[tuple[int, int]]) -> None:
        _assert_window_property(copy, cap, window_ms, steps)

    try:
        window_property()
    except AssertionError:
        return
    raise AssertionError("the property survived a copy without the cap check")
