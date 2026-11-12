"""FN25 S13 gap evidence and the S14 reminder; pure contracts, no runtime restart is performed.

Each control runs its subject on concrete inputs; a mutation test beside it rewrites the original
source once (exact single match), executes it in a fresh namespace and shows the same control RED.
The controls take a module namespace, so the original module and every mutant build their own
requests and evidence records; outcomes are compared by their enum value.
"""

import ast
import dataclasses
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import resume_gap
from trader_domain.candles import kline_weight
from trader_domain.contract_family import ContractVenue
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.outage_model import OutageWindow
from trader_domain.resume_gap import (
    GAP_MAX_BARS,
    GAP_MAX_SYMBOLS,
    GAP_MAX_WEIGHT_PER_SYMBOL,
    GapCoverage,
    GapEvidence,
    GapKlineKind,
    GapKlineRequest,
    GapReadStatus,
    GapSeries,
    gap_coverage,
    gap_invalidation,
    gap_kline_requests,
    gap_seconds,
    gap_span,
    restart_actions,
)
from trader_domain.resume_model import (
    URGENT_REMINDER_PERIOD_MS,
    ArmingDecision,
    InvalidationState,
    PlanGapDecision,
    UrgentReminder,
    next_urgent_reminder,
)

type Namespace = Mapping[str, Any]

_ORIGINAL: Namespace = vars(resume_gap)
_MIN = 60_000
# start 10:30 past the epoch minute 10, 5 minutes long, precision 10 s:
# widened [620_000, 940_000] -> bar opens 600_000 .. 900_000, six bars.
_WINDOW = OutageWindow(start_ms=630_000, end_ms=930_000)
_FIRST = 600_000
_LAST = 900_000
_END = 940_000
_OPENS = tuple(range(_FIRST, _LAST + _MIN, _MIN))
_SYMBOL = "BTCUSDT"
_PLAN_A = "pln_" + "A" * 26
_PLAN_B = "pln_" + "B" * 26
_ARM_A = "arm_" + "0" * 26
_ARM_B = "arm_" + "1" * 26


def _mutant(filename: str, old: str, new: str) -> dict[str, Any]:
    """The original module source with one exact edit, executed in a fresh namespace."""
    return _mutant_edits(filename, ((old, new),))


def _mutant_edits(filename: str, edits: tuple[tuple[str, str], ...]) -> dict[str, Any]:
    """The original module source with exact edits applied in order, each anchor unique."""
    path = PROJECT_ROOT / "src" / "trader_domain" / filename
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        assert text.count(old) == 1, f"mutation anchor not unique in {filename}: {old!r}"
        text = text.replace(old, new)
    namespace: dict[str, Any] = {"__name__": f"mutant_{filename[:-3]}"}
    exec(compile(text, str(path), "exec"), namespace)  # noqa: S102
    return namespace


def _outage(duration_ms: int) -> OutageWindow:
    return OutageWindow(start_ms=10_000_000, end_ms=10_000_000 + duration_ms)


def _pair(ns: Namespace, symbol: str = _SYMBOL) -> tuple[Any, Any]:
    """The LAST_PRICE and MARK_PRICE requests of one symbol over ``_WINDOW``, built by ``ns``."""
    last, mark = ns["gap_kline_requests"](_WINDOW, (symbol,)).requests
    return last, mark


def _kline(open_ms: int, *, close_ms: int | None = None) -> KlineBar:
    one = Decimal(1)
    return KlineBar(
        open_time_ms=open_ms,
        close_time_ms=open_ms + _MIN - 1 if close_ms is None else close_ms,
        open=one,
        high=one,
        low=one,
        close=one,
        volume=Decimal(0),
        quote_volume=Decimal(0),
        trades=0,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
    )


def _kline_page(request: Any, opens: tuple[int, ...], **changes: Any) -> KlinePage:
    """A closed LAST_PRICE page answering ``request`` exactly, except for ``changes``."""
    fields: dict[str, Any] = {
        "venue": ContractVenue.USD_M,
        "symbol": request.symbol,
        "interval": request.interval,
        "bars": tuple(_kline(moment) for moment in opens),
        "forming_dropped": False,
        "requested_limit": request.limit,
        "end_ms": request.end_ms,
        "fetched_utc_ns": 10**18,
    }
    return KlinePage(**(fields | changes))


def _mark_bar(open_ms: int, length: int = _MIN) -> MarkPriceBar:
    return MarkPriceBar(
        open_time_ms=open_ms,
        open=Decimal(100),
        high=Decimal(101),
        low=Decimal(99),
        close=Decimal(100),
        close_time_ms=open_ms + length - 1,
    )


def _mark_page(request: Any, opens: tuple[int, ...], **changes: Any) -> MarkPriceKlinePage:
    """A MARK_PRICE page answering ``request`` exactly, read long after the gap closed."""
    fields: dict[str, Any] = {
        "venue": ContractVenue.USD_M,
        "symbol": request.symbol,
        "interval": request.interval,
        "bars": tuple(_mark_bar(moment) for moment in opens),
        "forming_dropped": False,
        "requested_limit": request.limit,
        "end_ms": request.end_ms,
        "fetched_utc_ns": 10**18,
        "exchange_now_ms": 10**12,
        "uncertainty_ms": 1,
    }
    return MarkPriceKlinePage(**(fields | changes))


# ---------------------------------------------------------------------------------------------
# gap_seconds: the gap is derived from the window, rounded up
# ---------------------------------------------------------------------------------------------

_GAP_SECONDS: tuple[tuple[int, int], ...] = (
    (1, 1),
    (999, 1),
    (1_000, 1),
    (1_001, 2),
    (120_000, 120),
    (120_001, 121),
    (900_000, 900),
    (900_001, 901),
    (900_900, 901),
)


def _check_gap_seconds(ns: Namespace) -> list[str]:
    faults: list[str] = []
    for duration, expected in _GAP_SECONDS:
        actual = ns["gap_seconds"](_outage(duration))
        if actual != expected:
            faults.append(f"{duration} ms: {actual} s instead of {expected} s")
    return faults


def test_gap_seconds_is_an_upper_bound_in_whole_seconds() -> None:
    assert _check_gap_seconds(_ORIGINAL) == []
    assert gap_seconds(_WINDOW) == 300


def test_gap_seconds_control_is_red_on_a_flooring_mutant() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "return -(-checked.duration_ms // _MS_PER_S)",
        "return checked.duration_ms // _MS_PER_S",
    )
    faults = _check_gap_seconds(mutant)
    assert "900900 ms: 900 s instead of 901 s" in faults
    assert "120001 ms: 120 s instead of 121 s" in faults
    assert "1 ms: 0 s instead of 1 s" in faults


def test_gap_seconds_refuses_a_non_window() -> None:
    with pytest.raises(TypeError):
        gap_seconds((630_000, 930_000))  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# gap_kline_requests: the read, its bounds and its request budget
# ---------------------------------------------------------------------------------------------


def test_one_last_price_and_one_mark_request_per_plan_symbol() -> None:
    read = gap_kline_requests(_WINDOW, ("ETHUSDT", "BTCUSDT", "ETHUSDT"))
    expected = tuple(
        GapKlineRequest(
            symbol=symbol,
            kind=kind,
            interval="1m",
            start_ms=_FIRST,
            end_ms=_WINDOW.end_ms + _WINDOW.precision_ms,
            limit=6,
        )
        for symbol in ("BTCUSDT", "ETHUSDT")
        for kind in (GapKlineKind.LAST_PRICE, GapKlineKind.MARK_PRICE)
    )
    assert read.status is GapReadStatus.READ
    assert read.requests == expected
    assert read.symbols == ("BTCUSDT", "ETHUSDT")
    assert read.gap_s == 300
    assert read.span == gap_span(_WINDOW)
    empty = gap_kline_requests(_WINDOW, ())
    assert (empty.status, empty.requests) == (GapReadStatus.NOT_NEEDED, ())


def test_the_request_covers_the_window_widened_by_its_precision() -> None:
    span = gap_span(_WINDOW)
    assert (span.first_open_ms, span.last_open_ms, span.bars) == (_FIRST, _LAST, 6)
    assert span.opens == _OPENS
    last, mark = _pair(_ORIGINAL)
    assert last.span == span
    assert mark.span == span
    # A wider heartbeat interval widens both ends.
    wide = gap_span(OutageWindow(start_ms=630_000, end_ms=930_000, precision_s=40))
    assert (wide.first_open_ms, wide.last_open_ms) == (540_000, 960_000)
    # The widened start never goes below the epoch.
    assert gap_span(OutageWindow(start_ms=5_000, end_ms=6_000)).first_open_ms == 0


def _window_of_bars(bars: int) -> OutageWindow:
    """A 2 s outage whose precision widens the gap read to exactly ``bars`` 1m bars."""
    widened = (bars - 1) * _MIN + 30_000
    precision_s = (widened - 2_000) // 2_000
    duration = widened - 2_000 * precision_s
    start = _FIRST + precision_s * 1_000
    return OutageWindow(start_ms=start, end_ms=start + duration, precision_s=precision_s)


_SYMBOLS = tuple(f"S{index:02d}USDT" for index in range(GAP_MAX_SYMBOLS + 1))
_READ_CASES: tuple[tuple[str, OutageWindow, tuple[str, ...], str], ...] = (
    ("1000 bars", _window_of_bars(1000), (_SYMBOL,), "READ"),
    ("1001 bars", _window_of_bars(1001), (_SYMBOL,), "OVER_BUDGET"),
    ("1500 bars", _window_of_bars(1500), (_SYMBOL,), "OVER_BUDGET"),
    ("1501 bars", _window_of_bars(1501), (_SYMBOL,), "TOO_LONG"),
    ("40 symbols", _WINDOW, _SYMBOLS[:GAP_MAX_SYMBOLS], "READ"),
    ("41 symbols", _WINDOW, _SYMBOLS, "OVER_BUDGET"),
    ("900 s", _outage(900_000), (_SYMBOL,), "READ"),
    ("900.001 s", _outage(900_001), (_SYMBOL,), "NOT_NEEDED"),
    ("no symbol", _WINDOW, (), "NOT_NEEDED"),
)


def _check_read_bounds(ns: Namespace) -> list[str]:
    """Each status as expected; READ holds two full requests per symbol, any other none at all."""
    faults: list[str] = []
    for label, window, symbols, expected in _READ_CASES:
        try:
            read = ns["gap_kline_requests"](window, symbols)
        except ValueError as exc:
            faults.append(f"{label}: ValueError {exc}")
            continue
        if read.status != expected:
            faults.append(f"{label}: {read.status} instead of {expected}")
        bars = gap_span(window).bars
        wanted = 2 * len(set(symbols)) if expected == "READ" else 0
        if len(read.requests) != wanted or any(row.limit != bars for row in read.requests):
            faults.append(f"{label}: {len(read.requests)} requests, never a truncated read")
    return faults


def test_the_read_fixtures_measure_what_they_claim() -> None:
    for bars in (1, 1000, 1001, 1500, 1501):
        window = _window_of_bars(bars)
        assert gap_span(window).bars == bars
        assert gap_seconds(window) == 2
    assert gap_span(_outage(900_000)).bars == 16
    # PLAN.md :1737 with candles.kline_weight for both series: 1000 bars fit, 1001 do not.
    assert (GAP_MAX_WEIGHT_PER_SYMBOL, GAP_MAX_SYMBOLS) == (10, 40)
    assert kline_weight(1000) * len(GapKlineKind) == GAP_MAX_WEIGHT_PER_SYMBOL
    assert kline_weight(1001) * len(GapKlineKind) > GAP_MAX_WEIGHT_PER_SYMBOL
    assert GAP_MAX_BARS == 1500


def test_the_read_stays_within_its_bars_and_its_request_budget() -> None:
    assert _check_read_bounds(_ORIGINAL) == []
    over = gap_kline_requests(_WINDOW, _SYMBOLS)
    assert (over.status, over.requests, over.symbols) == (GapReadStatus.OVER_BUDGET, (), _SYMBOLS)
    late = gap_kline_requests(_outage(900_001), (_SYMBOL,))
    assert (late.status, late.gap_s, late.requests) == (GapReadStatus.NOT_NEEDED, 901, ())


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        ("symbols > GAP_MAX_SYMBOLS or ", "", "41 symbols: READ instead of OVER_BUDGET"),
        (
            "return kline_weight(bars) * len(GapKlineKind)",
            "return kline_weight(bars)",
            "1001 bars: READ instead of OVER_BUDGET",
        ),
        (
            "    if span.bars > GAP_MAX_BARS:\n        return GapReadStatus.TOO_LONG\n",
            "",
            "1501 bars: ValueError limit must be an int from 1 to 1500",
        ),
        (
            "if gap_s > PLAN_MAX_GAP_S or not symbols:",
            "if not symbols:",
            "900.001 s: READ instead of NOT_NEEDED",
        ),
    ],
    ids=["symbol-cap", "one-series-weight", "too-long", "plan-max-gap"],
)
def test_read_bound_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    faults = _check_read_bounds(_mutant("resume_gap.py", old, new))
    assert fault in faults


@pytest.mark.parametrize("symbols", ["BTCUSDT", ("BTC USDT",), ("",), (1,), ("X" * 65,)])
def test_bad_symbols_are_refused(symbols: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        gap_kline_requests(_WINDOW, symbols)  # type: ignore[arg-type]


def test_a_window_that_is_not_an_outage_window_is_refused() -> None:
    with pytest.raises(TypeError):
        gap_kline_requests((630_000, 930_000), ("BTCUSDT",))  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# GapKlineRequest: a request that disagrees with itself is refused
# ---------------------------------------------------------------------------------------------

_BAD_REQUESTS: tuple[tuple[str, dict[str, Any], str], ...] = (
    ("symbol", {"symbol": "BTC USDT"}, "symbol"),
    ("kind", {"kind": "LAST_PRICE"}, "GapKlineKind"),
    ("interval", {"interval": "3m"}, "interval"),
    ("unaligned start", {"start_ms": _FIRST + 1}, "1m bar open"),
    ("negative start", {"start_ms": -_MIN}, "start_ms"),
    ("end before start", {"end_ms": _FIRST - 1}, "1m bar open"),
    ("limit", {"limit": 5}, "bar count"),
    ("bool limit", {"limit": True}, "limit"),
    ("too long", {"end_ms": _FIRST + 1500 * _MIN, "limit": 1501}, "at most 1500"),
)


def _check_request_refusals(ns: Namespace) -> list[str]:
    faults: list[str] = []
    base = _pair(ns)[0]
    for label, changes, fragment in _BAD_REQUESTS:
        try:
            dataclasses.replace(base, **changes)
        except (TypeError, ValueError) as exc:
            if fragment not in str(exc):
                faults.append(f"{label}: refused for another reason: {exc}")
            continue
        faults.append(f"{label}: accepted")
    return faults


def test_a_request_that_disagrees_with_itself_is_refused() -> None:
    assert _check_request_refusals(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "fault"),
    [
        ("self.limit != self.span.bars or ", "limit: accepted"),
        (" or self.limit > GAP_MAX_BARS", "too long: accepted"),
    ],
    ids=["limit-count", "limit-bound"],
)
def test_request_control_is_red_without_its_limit_guards(old: str, fault: str) -> None:
    assert fault in _check_request_refusals(_mutant("resume_gap.py", old, ""))


# ---------------------------------------------------------------------------------------------
# gap_coverage: bound to its request, NOT_READY before the gap closed
# ---------------------------------------------------------------------------------------------


def _check_dropped_bar(ns: Namespace) -> list[str]:
    faults: list[str] = []
    coverage = ns["gap_coverage"]
    last, mark = _pair(ns)
    if coverage(last, _kline_page(last, _OPENS)) != "COVERED":
        faults.append("a full 1m klines page must be covered")
    if coverage(mark, _mark_page(mark, _OPENS)) != "COVERED":
        faults.append("a full 1m mark page must be covered")
    for index in range(len(_OPENS)):
        dropped = _OPENS[:index] + _OPENS[index + 1 :]
        if coverage(last, _kline_page(last, dropped)) != "MISSING":
            faults.append(f"klines without bar {index} must be MISSING")
        if coverage(mark, _mark_page(mark, dropped)) != "MISSING":
            faults.append(f"mark page without bar {index} must be MISSING")
    early = (_FIRST - _MIN, *_OPENS[:-1])
    if coverage(last, _kline_page(last, early)) != "MISSING":
        faults.append("a bar before the gap must not stand in for the last one")
    return faults


def test_contiguous_1m_coverage_and_every_dropped_bar_is_missing_coverage() -> None:
    assert _check_dropped_bar(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("new", "fault"),
    [
        (
            (
                "return GapCoverage.COVERED if inside and inside[0] == span.first_open_ms"
                " and inside[-1] == span.last_open_ms else GapCoverage.MISSING"
            ),
            "klines without bar 1 must be MISSING",
        ),
        (
            "return GapCoverage.COVERED if len(page.bars) == span.bars else GapCoverage.MISSING",
            "a bar before the gap must not stand in for the last one",
        ),
    ],
    ids=["ends-only", "count-all-bars"],
)
def test_dropped_bar_control_is_red_on_a_weaker_coverage_mutant(new: str, fault: str) -> None:
    mutant = _mutant(
        "resume_gap.py",
        "return GapCoverage.COVERED if inside == span.opens else GapCoverage.MISSING",
        new,
    )
    assert fault in _check_dropped_bar(mutant)


def _check_minute_shape(ns: Namespace) -> list[str]:
    last, _ = _pair(ns)
    two_minutes = _kline(_LAST, close_ms=_LAST + 2 * _MIN - 1)
    bars = (*(_kline(moment) for moment in _OPENS[:-1]), two_minutes)
    result = ns["gap_coverage"](last, _kline_page(last, _OPENS, bars=bars))
    return [] if result == "MISSING" else [f"a two-minute bar was read as {result}"]


def test_a_bar_that_is_not_one_minute_is_missing_coverage() -> None:
    assert _check_minute_shape(_ORIGINAL) == []


def test_minute_shape_control_is_red_without_the_shape_check() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "    if not all(_minute_bar(bar) for bar in page.bars):\n"
        "        return GapCoverage.MISSING\n",
        "",
    )
    assert _check_minute_shape(mutant) == ["a two-minute bar was read as COVERED"]


def _check_readiness(ns: Namespace) -> list[str]:
    faults: list[str] = []
    coverage = ns["gap_coverage"]
    last, mark = _pair(ns)
    cases = (
        (
            "klines page with the forming bar held back",
            last,
            _kline_page(last, _OPENS[:-1], forming_dropped=True),
            "NOT_READY",
        ),
        (
            "mark page cut 1 ms before the gap closed",
            mark,
            _mark_page(mark, _OPENS[:-1], exchange_now_ms=_LAST + _MIN - 1),
            "NOT_READY",
        ),
        (
            "mark page cut when the gap closed",
            mark,
            _mark_page(mark, _OPENS, exchange_now_ms=_LAST + _MIN),
            "COVERED",
        ),
        ("klines page with nothing held back", last, _kline_page(last, _OPENS), "COVERED"),
    )
    for label, request, page, expected in cases:
        actual = coverage(request, page)
        if actual != expected:
            faults.append(f"{label}: {actual} instead of {expected}")
    return faults


def test_a_page_read_before_the_gap_closed_is_not_ready_never_missing() -> None:
    span = gap_span(_WINDOW)
    # The last gap bar opens at 900_000 and closes at 959_999 (exchange time).
    assert span.all_closed_exch_ms == _LAST + _MIN - 1
    assert _check_readiness(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        (
            "    if page.forming_dropped:\n        return False\n",
            "",
            "klines page with the forming bar held back: MISSING instead of NOT_READY",
        ),
        (
            "return is_bar_closed(span.all_closed_exch_ms",
            "return True or is_bar_closed(span.all_closed_exch_ms",
            "mark page cut 1 ms before the gap closed: MISSING instead of NOT_READY",
        ),
        (
            "return self.last_open_ms + MINUTE_MS - 1",
            "return self.last_open_ms + MINUTE_MS",
            "mark page cut when the gap closed: NOT_READY instead of COVERED",
        ),
    ],
    ids=["forming-flag", "mark-clock-cut", "closing-moment"],
)
def test_readiness_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    assert fault in _check_readiness(_mutant("resume_gap.py", old, new))


def _check_forming_flag(ns: Namespace) -> list[str]:
    last, _ = _pair(ns)
    page = _kline_page(last, _OPENS, forming_dropped=0)
    try:
        result = ns["gap_coverage"](last, page)
    except TypeError:
        return []
    return [f"a non-native forming flag was read as {result}"]


def test_a_page_without_a_native_forming_flag_is_refused() -> None:
    assert _check_forming_flag(_ORIGINAL) == []


def test_forming_flag_control_is_red_without_the_type_check() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "    if type(page.forming_dropped) is not bool:\n"
        '        raise TypeError("the page must carry a native forming flag")\n',
        "",
    )
    assert _check_forming_flag(mutant) == ["a non-native forming flag was read as COVERED"]


def _check_binding(ns: Namespace) -> list[str]:
    """A page differing from its request in exactly one field is refused, naming that field."""
    faults: list[str] = []
    last, mark = _pair(ns)
    hourly = _mark_page(mark, (0,), interval="1h", bars=(_mark_bar(0, 60 * _MIN),))
    cases = (
        ("symbol", last, _kline_page(last, _OPENS, symbol="ETHUSDT")),
        ("interval", last, _kline_page(last, _OPENS, interval="3m")),
        ("interval", mark, hourly),
        ("end_ms", last, _kline_page(last, _OPENS, end_ms=None)),
        ("end_ms", last, _kline_page(last, _OPENS, end_ms=_END + _MIN)),
        ("requested_limit", last, _kline_page(last, _OPENS, requested_limit=7)),
        ("series", last, _mark_page(last, _OPENS)),
        ("series", mark, _kline_page(mark, _OPENS)),
    )
    for field, request, page in cases:
        try:
            result = ns["gap_coverage"](request, page)
        except ValueError as exc:
            if f"page's {field} differs" not in str(exc):
                faults.append(f"{field}: refused for another reason: {exc}")
            continue
        faults.append(f"{field}: a foreign page was read as {result}")
    return faults


def test_a_page_is_bound_to_its_request() -> None:
    assert _check_binding(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "fault"),
    [
        (
            '        ("symbol", page.symbol, request.symbol),\n',
            "symbol: a foreign page was read as",
        ),
        (
            '        ("interval", page.interval, request.interval),\n',
            "interval: a foreign page was read as",
        ),
        (
            '        ("end_ms", page.end_ms, request.end_ms),\n',
            "end_ms: a foreign page was read as",
        ),
        (
            '        ("requested_limit", page.requested_limit, request.limit),\n',
            "requested_limit: a foreign page was read as",
        ),
        (
            (
                "    if series is not request.kind:\n"
                '        raise ValueError("the page\'s series differs from the request")\n'
            ),
            "series: a foreign page was read as",
        ),
    ],
    ids=["symbol", "interval", "end_ms", "requested_limit", "series"],
)
def test_binding_control_is_red_without_each_field_check(old: str, fault: str) -> None:
    faults = _check_binding(_mutant("resume_gap.py", old, ""))
    assert any(row.startswith(fault) for row in faults)


def test_coverage_input_types_are_refused() -> None:
    last, mark = _pair(_ORIGINAL)
    klines = tuple(_kline(moment) for moment in _OPENS)
    page = _kline_page(last, _OPENS)
    cases: tuple[tuple[Any, Any], ...] = (
        (last, klines),  # bare KlineBar rows carry no symbol: never accepted again
        (last, list(klines)),
        (mark, _mark_page(mark, _OPENS).bars),
        (_WINDOW, page),
        (dataclasses.astuple(last), page),
    )
    for request, evidence in cases:
        with pytest.raises(TypeError):
            gap_coverage(request, evidence)


# ---------------------------------------------------------------------------------------------
# GapSeries and gap_invalidation: the decision reads the bound pages, never a caller label
# ---------------------------------------------------------------------------------------------

_F: tuple[bool | None, ...] = (False,) * len(_OPENS)
_U: tuple[bool | None, ...] = (None,) * len(_OPENS)


def _with(
    index: int, *, value: bool | None, base: tuple[bool | None, ...] = _F
) -> tuple[bool | None, ...]:
    return (*base[:index], value, *base[index + 1 :])


def _full_page(request: Any, opens: tuple[int, ...] | None = None, **changes: Any) -> Any:
    """A closed page of ``request``'s own series answering it, holding ``opens`` (default: all)."""
    held = request.span.opens if opens is None else opens
    if request.kind == "MARK_PRICE":
        return _mark_page(request, held, **changes)
    return _kline_page(request, held, **changes)


def _two_minute_page(request: Any) -> KlinePage:
    """A LAST_PRICE page holding every gap bar open, its last bar two minutes long."""
    opens = request.span.opens
    longer = _kline(opens[-1], close_ms=opens[-1] + 2 * _MIN - 1)
    return _kline_page(request, opens, bars=(*(_kline(moment) for moment in opens[:-1]), longer))


_SHAPES: dict[str, str] = {
    "COVERED": "COVERED",
    "FORMING": "NOT_READY",
    "NO_LAST_BAR": "MISSING",
    "TWO_MINUTE": "MISSING",
}


def _shaped_page(request: Any, shape: str) -> Any:
    """A page answering ``request`` whose own coverage is ``_SHAPES[shape]``.

    COVERED: every gap bar, closed. FORMING: every gap bar, read with a forming row held back.
    NO_LAST_BAR: the last gap bar absent. TWO_MINUTE (last price only): every gap bar open
    present, the last bar two minutes long.
    """
    if shape == "COVERED":
        return _full_page(request)
    if shape == "FORMING":
        return _full_page(request, forming_dropped=True)
    if shape == "NO_LAST_BAR":
        return _full_page(request, request.span.opens[:-1])
    if shape == "TWO_MINUTE":
        return _two_minute_page(request)
    raise ValueError(f"unknown page shape {shape}")


def _series(ns: Namespace, request: Any, shape: str, values: tuple[bool | None, ...]) -> Any:
    """A GapSeries of ``request`` over its ``shape`` page, built by ``ns``."""
    crossed = tuple(zip(request.span.opens, values, strict=True))
    return ns["GapSeries"](request=request, page=_shaped_page(request, shape), crossed=crossed)


def test_the_page_shapes_measure_what_they_claim() -> None:
    last, mark = _pair(_ORIGINAL)
    for shape, coverage in _SHAPES.items():
        requests = (last,) if shape == "TWO_MINUTE" else (last, mark)
        for request in requests:
            assert gap_coverage(request, _shaped_page(request, shape)) is GapCoverage(coverage)
            assert _series(_ORIGINAL, request, shape, _U).coverage is GapCoverage(coverage)


_INVALIDATION_TABLE: tuple[
    tuple[str, str, tuple[bool | None, ...], str, tuple[bool | None, ...], InvalidationState], ...
] = (
    ("both covered, all False", "COVERED", _F, "COVERED", _F, InvalidationState.NOT_CROSSED),
    (
        "last price crossed",
        "COVERED",
        _with(2, value=True),
        "COVERED",
        _F,
        InvalidationState.CROSSED,
    ),
    (
        "mark price crossed",
        "COVERED",
        _F,
        "COVERED",
        _with(5, value=True),
        InvalidationState.CROSSED,
    ),
    (
        "crossed on a missing page",
        "NO_LAST_BAR",
        _with(0, value=True, base=_U),
        "NO_LAST_BAR",
        _U,
        InvalidationState.CROSSED,
    ),
    (
        "crossed while not ready",
        "FORMING",
        _with(3, value=True),
        "COVERED",
        _F,
        InvalidationState.CROSSED,
    ),
    (
        "last price undecided bar",
        "COVERED",
        _with(1, value=None),
        "COVERED",
        _F,
        InvalidationState.UNKNOWN,
    ),
    (
        "mark price undecided bar",
        "COVERED",
        _F,
        "COVERED",
        _with(0, value=None),
        InvalidationState.UNKNOWN,
    ),
    ("last price missing", "TWO_MINUTE", _F, "COVERED", _F, InvalidationState.UNKNOWN),
    (
        "mark price missing",
        "COVERED",
        _F,
        "NO_LAST_BAR",
        _with(5, value=None),
        InvalidationState.UNKNOWN,
    ),
    ("last price not ready", "FORMING", _F, "COVERED", _F, InvalidationState.UNKNOWN),
    ("mark price not ready", "COVERED", _F, "FORMING", _F, InvalidationState.UNKNOWN),
)


def _check_invalidation(ns: Namespace) -> list[str]:
    """Each row's outcome; every series is built over a page of its row's shape."""
    faults: list[str] = []
    last, mark = _pair(ns)
    for label, last_shape, last_values, mark_shape, mark_values, expected in _INVALIDATION_TABLE:
        actual = ns["gap_invalidation"](
            last_price=_series(ns, last, last_shape, last_values),
            mark_price=_series(ns, mark, mark_shape, mark_values),
        )
        if actual is not expected:
            faults.append(f"{label}: {actual} instead of {expected}")
    return faults


def test_invalidation_truth_table() -> None:
    assert _check_invalidation(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            " or any(value is None for value in results)",
            "",
            [
                "last price undecided bar: NOT_CROSSED instead of UNKNOWN",
                "mark price undecided bar: NOT_CROSSED instead of UNKNOWN",
            ],
        ),
        (
            "coverage is GapCoverage.COVERED for coverage",
            "coverage is not GapCoverage.MISSING for coverage",
            [
                "last price not ready: NOT_CROSSED instead of UNKNOWN",
                "mark price not ready: NOT_CROSSED instead of UNKNOWN",
            ],
        ),
        (
            # The mark row whose page lacks a bar carries None there (a decided result needs its
            # bar), so the None rule alone keeps it UNKNOWN; the mark coverage check is shown RED
            # by the mark row whose page was read before the gap closed.
            "if not covered or any",
            "if any",
            [
                "last price missing: NOT_CROSSED instead of UNKNOWN",
                "last price not ready: NOT_CROSSED instead of UNKNOWN",
                "mark price not ready: NOT_CROSSED instead of UNKNOWN",
            ],
        ),
        (
            "results.extend(_page_results(series.page, rows))",
            (
                "results.extend(_page_results(series.page, rows)"
                " if kind is GapKlineKind.LAST_PRICE else ())"
            ),
            [
                "mark price crossed: NOT_CROSSED instead of CROSSED",
                "mark price undecided bar: NOT_CROSSED instead of UNKNOWN",
            ],
        ),
    ],
    ids=["undecided-bar", "not-ready", "missing-coverage", "mark-series-ignored"],
)
def test_invalidation_control_is_red_on_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_invalidation(_mutant("resume_gap.py", old, new)) == faults


def _check_bar_results(ns: Namespace) -> list[str]:
    """A missing, extra or reordered result, or a foreign series, is a ValueError naming it."""
    faults: list[str] = []
    last, mark = _pair(ns)
    other_mark = _pair(ns, "ETHUSDT")[1]
    pairs = tuple(zip(_OPENS, _F, strict=True))
    good_last = _series(ns, last, "COVERED", _F)
    good_mark = _series(ns, mark, "COVERED", _F)

    def raw(request: Any, crossed: tuple[tuple[int, bool | None], ...]) -> Any:
        return ns["GapSeries"](request=request, page=_full_page(request), crossed=crossed)

    cases = (
        ("a dropped last-price result", raw(last, pairs[:-1]), good_mark, "exactly one result"),
        ("a dropped first mark result", good_last, raw(mark, pairs[1:]), "exactly one result"),
        (
            "an extra mark result",
            good_last,
            raw(mark, (*pairs, (_LAST + _MIN, False))),
            "exactly one result",
        ),
        ("reversed last-price results", raw(last, pairs[::-1]), good_mark, "in open order"),
        (
            "a shifted open",
            raw(last, ((_FIRST + 1, False), *pairs[1:])),
            good_mark,
            "in open order",
        ),
        ("two last-price series", good_last, good_last, "MARK_PRICE series"),
        (
            "another symbol's mark series",
            good_last,
            _series(ns, other_mark, "COVERED", _F),
            "same symbol",
        ),
    )
    for label, last_series, mark_series, fragment in cases:
        try:
            result = ns["gap_invalidation"](last_price=last_series, mark_price=mark_series)
        except ValueError as exc:
            if fragment not in str(exc):
                faults.append(f"{label}: refused for another reason: {exc}")
            continue
        faults.append(f"{label}: read as {result}")
    return faults


def test_both_series_need_one_result_per_gap_bar_in_open_order() -> None:
    assert _check_bar_results(_ORIGINAL) == []


_LENGTH_CHECK = (
    "    if len(rows) != span.bars:\n"
    '        raise ValueError("crossed must hold exactly one result per gap bar")\n'
)
_ORDER_CHECK = (
    "    if tuple(moment for moment, _ in rows) != span.opens:\n"
    '        raise ValueError("crossed must follow the gap bar opens in open order")\n'
)
_KIND_CHECK = (
    "    if series.request.kind is not kind:\n"
    '        raise ValueError(f"the {kind} series must carry a {kind} request")\n'
)
_SAME_GAP_CHECK = (
    "    if (last.symbol, last.start_ms, last.end_ms) != "
    "(mark.symbol, mark.start_ms, mark.end_ms):\n"
    '        raise ValueError("both series must be of the same symbol and gap")\n'
)
_LENGTH_ONLY_FAULT = (
    "a dropped last-price result: refused for another reason: "
    "crossed must follow the gap bar opens in open order"
)


@pytest.mark.parametrize(
    ("old", "fault"),
    [
        (_LENGTH_CHECK, _LENGTH_ONLY_FAULT),
        (_LENGTH_CHECK + _ORDER_CHECK, "a dropped last-price result: read as NOT_CROSSED"),
        (_ORDER_CHECK, "reversed last-price results: read as NOT_CROSSED"),
        (_KIND_CHECK, "two last-price series: read as NOT_CROSSED"),
        (_SAME_GAP_CHECK, "another symbol's mark series: read as NOT_CROSSED"),
    ],
    ids=["length-only", "length-and-order", "order", "series-kind", "same-symbol"],
)
def test_bar_results_control_is_red_on_each_mutant(old: str, fault: str) -> None:
    assert fault in _check_bar_results(_mutant("resume_gap.py", old, ""))


def test_series_inputs_must_be_native() -> None:
    last, mark = _pair(_ORIGINAL)
    pairs = tuple(zip(_OPENS, _F, strict=True))
    page = _full_page(last)
    good_mark = _series(_ORIGINAL, mark, "COVERED", _F)
    # A series is built only over a page bound to a native request.
    unbuilt: tuple[dict[str, Any], ...] = (
        {"request": dataclasses.astuple(last), "page": page, "crossed": pairs},
        {"request": last, "page": "COVERED", "crossed": pairs},
        {"request": last, "page": page.bars, "crossed": pairs},
        {"request": last, "page": None, "crossed": pairs},
    )
    for fields in unbuilt:
        with pytest.raises(TypeError):
            GapSeries(**fields)
    # The decision takes only a GapSeries whose every bar result is a native pair.
    bad_crossed: tuple[Any, ...] = (
        list(pairs),
        ((True, False), *pairs[1:]),
        ((_FIRST, 0), *pairs[1:]),
        ((_FIRST, "False"), *pairs[1:]),
        ((_FIRST, False, None), *pairs[1:]),
    )
    last_series: tuple[Any, ...] = (
        pairs,
        *(GapSeries(request=last, page=page, crossed=rows) for rows in bad_crossed),
    )
    for series in last_series:
        with pytest.raises(TypeError):
            gap_invalidation(last_price=series, mark_price=good_mark)


def _check_series_label(ns: Namespace) -> list[str]:
    """A GapSeries derives its coverage from its bound page; the caller never sets it."""
    faults: list[str] = []
    last, _ = _pair(ns)
    build = ns["GapSeries"]
    crossed = tuple(zip(_OPENS, _F, strict=True))
    for shape in ("COVERED", "FORMING", "TWO_MINUTE"):
        label = build(request=last, page=_shaped_page(last, shape), crossed=crossed).coverage
        if label != _SHAPES[shape]:
            faults.append(f"a {shape} page labelled {label}")
    foreign = _full_page(_pair(ns, "ETHUSDT")[0])
    try:
        series = build(request=last, page=foreign, crossed=crossed)
    except ValueError as exc:
        if "page's symbol differs" not in str(exc):
            faults.append(f"another symbol's page: refused for another reason: {exc}")
    else:
        faults.append(f"another symbol's page: built and labelled {series.coverage}")
    caller_label = {"coverage": ns["GapCoverage"]("MISSING")}
    try:
        build(request=last, page=_full_page(last), crossed=crossed, **caller_label)
    except TypeError:
        return faults
    faults.append("a caller label was accepted")
    return faults


def test_a_series_label_is_derived_from_its_page() -> None:
    assert _check_series_label(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            'object.__setattr__(self, "coverage", gap_coverage(self.request, self.page))',
            'object.__setattr__(self, "coverage", GapCoverage.COVERED)',
            [
                "a FORMING page labelled COVERED",
                "a TWO_MINUTE page labelled COVERED",
                "another symbol's page: built and labelled COVERED",
            ],
        ),
        (
            "coverage: GapCoverage = field(init=False)",
            "coverage: GapCoverage = GapCoverage.MISSING",
            ["a caller label was accepted"],
        ),
    ],
    ids=["label-not-derived", "label-settable"],
)
def test_series_label_control_is_red_on_each_mutant(old: str, new: str, faults: list[str]) -> None:
    assert _check_series_label(_mutant("resume_gap.py", old, new)) == faults


def _forged(ns: Namespace, request: Any, page: Any) -> Any:
    """A GapSeries labelled COVERED, with all-False results, whose fields are set directly.

    It bypasses the constructor as a caller label would: only the decision's own reading of the
    page stands between it and NOT_CROSSED.
    """
    series = object.__new__(ns["GapSeries"])
    fields: dict[str, Any] = {
        "request": request,
        "page": page,
        "crossed": tuple(zip(request.span.opens, _F, strict=True)),
        "coverage": ns["GapCoverage"]("COVERED"),
    }
    for name, value in fields.items():
        object.__setattr__(series, name, value)
    return series


def _forged_cases(ns: Namespace) -> tuple[tuple[str, Any, str], ...]:
    """(what the COVERED label lies over, that page, the refusal fragment or the outcome)."""
    last, mark = _pair(ns)
    other = _pair(ns, "ETHUSDT")[0]
    return (
        ("no page at all", None, "page must be a KlinePage"),
        ("another symbol's page", _full_page(other), "page's symbol differs"),
        ("another gap's page", _full_page(last, end_ms=_END + _MIN), "page's end_ms differs"),
        ("a mark page", _full_page(mark), "page's series differs"),
        ("a page with a two-minute bar", _two_minute_page(last), "UNKNOWN"),
        ("a page read before the gap closed", _full_page(last, forming_dropped=True), "UNKNOWN"),
    )


def _check_decision_rederives(ns: Namespace) -> list[str]:
    """The decision derives each series' coverage from its page and never trusts the label."""
    faults: list[str] = []
    last, mark = _pair(ns)
    good_mark = _series(ns, mark, "COVERED", _F)
    for label, page, expected in _forged_cases(ns):
        series = _forged(ns, last, page)
        try:
            result = ns["gap_invalidation"](last_price=series, mark_price=good_mark)
        except (AttributeError, TypeError, ValueError) as exc:
            if expected not in str(exc):
                faults.append(f"a COVERED label over {label}: refused for another reason: {exc}")
            continue
        if result != expected:
            faults.append(f"a COVERED label over {label}: read as {result}")
    return faults


def test_the_decision_derives_coverage_from_the_page_never_from_the_label() -> None:
    assert _check_decision_rederives(_ORIGINAL) == []


def test_decision_control_is_red_when_the_decision_reads_the_label() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "coverages.append(gap_coverage(series.request, series.page))",
        "coverages.append(series.coverage)",
    )
    faults = _check_decision_rederives(mutant)
    labels = [label for label, _, _ in _forged_cases(_ORIGINAL)]
    assert [row.split(": ")[0] for row in faults] == [
        f"a COVERED label over {label}" for label in labels
    ]
    assert "a COVERED label over another symbol's page: read as NOT_CROSSED" in faults
    assert "a COVERED label over a page with a two-minute bar: read as NOT_CROSSED" in faults


def _check_page_results(ns: Namespace) -> list[str]:
    """A decided result is accepted only on a bar its page contains; None stays allowed there."""
    faults: list[str] = []
    last, mark = _pair(ns)
    gapped = (*_OPENS[:2], *_OPENS[3:])

    def holed(request: Any, values: tuple[bool | None, ...]) -> Any:
        crossed = tuple(zip(_OPENS, values, strict=True))
        return ns["GapSeries"](request=request, page=_full_page(request, gapped), crossed=crossed)

    good_last = _series(ns, last, "COVERED", _F)
    good_mark = _series(ns, mark, "COVERED", _F)
    cases: tuple[tuple[str, Any, Any, str | None], ...] = (
        ("a False on the last-price bar its page lacks", holed(last, _F), good_mark, None),
        (
            "a True on the last-price bar its page lacks",
            holed(last, _with(2, value=True)),
            good_mark,
            None,
        ),
        ("a False on the mark bar its page lacks", good_last, holed(mark, _F), None),
        (
            "None on the last-price bar its page lacks",
            holed(last, _with(2, value=None)),
            good_mark,
            "UNKNOWN",
        ),
    )
    for label, last_series, mark_series, expected in cases:
        try:
            result = ns["gap_invalidation"](last_price=last_series, mark_price=mark_series)
        except ValueError as exc:
            if expected is not None or "a bar the page contains" not in str(exc):
                faults.append(f"{label}: refused: {exc}")
            continue
        if result != expected:
            faults.append(f"{label}: read as {result}")
    return faults


def test_a_decided_result_needs_its_bar_in_the_page() -> None:
    assert _check_page_results(_ORIGINAL) == []


_PAGE_RESULT_CHECK = (
    "    if any(result is not None and moment not in present for moment, result in rows):\n"
    '        raise ValueError("a decided result must be on a bar the page contains")\n'
)
_ENDS_ONLY_COVERAGE = (
    "return GapCoverage.COVERED if inside == span.opens else GapCoverage.MISSING",
    (
        "return GapCoverage.COVERED if inside and inside[0] == span.first_open_ms"
        " and inside[-1] == span.last_open_ms else GapCoverage.MISSING"
    ),
)


def test_page_results_control_is_red_without_the_check() -> None:
    faults = _check_page_results(_mutant("resume_gap.py", _PAGE_RESULT_CHECK, ""))
    assert faults == [
        "a False on the last-price bar its page lacks: read as UNKNOWN",
        "a True on the last-price bar its page lacks: read as CROSSED",
        "a False on the mark bar its page lacks: read as UNKNOWN",
    ]


def test_the_page_result_check_keeps_reload_safe_when_coverage_is_weakened() -> None:
    """Alone, a coverage mutant that skips a middle bar is held by the check; with it, reload."""
    weak = _mutant("resume_gap.py", *_ENDS_ONLY_COVERAGE)
    assert _check_page_results(weak) == []
    both = _mutant_edits("resume_gap.py", (_ENDS_ONLY_COVERAGE, (_PAGE_RESULT_CHECK, "")))
    faults = _check_page_results(both)
    assert "a False on the last-price bar its page lacks: read as NOT_CROSSED" in faults
    assert "a False on the mark bar its page lacks: read as NOT_CROSSED" in faults


# ---------------------------------------------------------------------------------------------
# restart_actions: the gap comes from the window, each plan's invalidation from its evidence
# ---------------------------------------------------------------------------------------------


def _evidence(
    ns: Namespace, window: OutageWindow, last_values: tuple[bool | None, ...] | None = None
) -> Any:
    """GapEvidence of ``_SYMBOL`` over ``window``'s gap span, built by ``ns`` over full pages.

    The mark results are all False; the last-price results are ``last_values`` (default: False).
    """
    span = ns["gap_span"](window)
    series: list[Any] = []
    for kind in ("LAST_PRICE", "MARK_PRICE"):
        request = ns["GapKlineRequest"](
            symbol=_SYMBOL,
            kind=ns["GapKlineKind"](kind),
            interval="1m",
            start_ms=span.first_open_ms,
            end_ms=span.end_ms,
            limit=span.bars,
        )
        values: tuple[bool | None, ...] = (False,) * span.bars
        if kind == "LAST_PRICE" and last_values is not None:
            values = last_values
        series.append(_series(ns, request, "COVERED", values))
    return ns["GapEvidence"](last_price=series[0], mark_price=series[1])


def test_the_gap_evidence_chains_from_the_read_to_the_reload() -> None:
    """gap_kline_requests, then bound pages, GapSeries, gap_invalidation and restart_actions."""
    read = gap_kline_requests(_WINDOW, (_SYMBOL,))
    assert read.status is GapReadStatus.READ
    built = tuple(
        GapSeries(
            request=request,
            page=_full_page(request),
            crossed=tuple((moment, False) for moment in request.span.opens),
        )
        for request in read.requests
    )
    assert [series.coverage for series in built] == [GapCoverage.COVERED, GapCoverage.COVERED]
    assert [gap_coverage(series.request, series.page) for series in built] == [
        series.coverage for series in built
    ]
    last_series, mark_series = built
    state = gap_invalidation(last_price=last_series, mark_price=mark_series)
    assert state is InvalidationState.NOT_CROSSED
    evidence = GapEvidence(last_price=last_series, mark_price=mark_series)
    assert evidence == _evidence(_ORIGINAL, _WINDOW)
    actions = restart_actions(_WINDOW, {_PLAN_A: evidence, _PLAN_B: None}, ())
    assert actions.plans == (
        (_PLAN_A, PlanGapDecision.RELOADABLE),
        (_PLAN_B, PlanGapDecision.INVALIDATED_IN_GAP),
    )


def _check_reload_evidence(ns: Namespace) -> list[str]:
    """RELOADABLE needs evidence of this window's gap: a bare state or another gap's is refused."""
    faults: list[str] = []
    cases: tuple[tuple[str, OutageWindow, Any, str], ...] = (
        ("a bare NOT_CROSSED state", _WINDOW, InvalidationState.NOT_CROSSED, "GapEvidence"),
        (
            "evidence of another outage window",
            _outage(600_000),
            _evidence(ns, _WINDOW),
            "this outage window",
        ),
    )
    for label, window, evidence, fragment in cases:
        try:
            actions = ns["restart_actions"](window, {_PLAN_A: evidence}, ())
        except (TypeError, ValueError) as exc:
            if fragment not in str(exc):
                faults.append(f"{label}: refused for another reason: {exc}")
            continue
        faults.append(f"{label}: read as {dict(actions.plans)[_PLAN_A]}")
    return faults


def test_a_reload_needs_evidence_of_this_window() -> None:
    assert _check_reload_evidence(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        (
            "    if type(evidence) is not GapEvidence:\n",
            (
                "    if type(evidence) is InvalidationState:\n"
                "        return evidence\n"
                "    if type(evidence) is not GapEvidence:\n"
            ),
            "a bare NOT_CROSSED state: read as RELOADABLE",
        ),
        (
            (
                "    if evidence.last_price.request.span != span:\n"
                "        raise ValueError("
                '"the gap evidence must cover this outage window\'s gap")\n'
            ),
            "",
            "evidence of another outage window: read as RELOADABLE",
        ),
    ],
    ids=["bare-state-passes", "window-unbound"],
)
def test_reload_evidence_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    assert _check_reload_evidence(_mutant("resume_gap.py", old, new)) == [fault]


def _check_plan_boundary(ns: Namespace) -> list[str]:
    faults: list[str] = []
    actions = ns["restart_actions"]
    at_window = _outage(900_000)
    at = actions(at_window, {_PLAN_B: _evidence(ns, at_window), _PLAN_A: None}, ())
    if at.gap_s != 900 or at.all_plans_invalidated:
        faults.append("900 s must not invalidate all plans")
    if dict(at.plans) != {
        _PLAN_A: PlanGapDecision.INVALIDATED_IN_GAP,
        _PLAN_B: PlanGapDecision.RELOADABLE,
    }:
        faults.append(f"900 s: {at.plans}")
    for duration in (900_001, 900_900):
        window = _outage(duration)
        above = actions(window, {_PLAN_B: _evidence(ns, window), _PLAN_A: None}, ())
        if not above.all_plans_invalidated:
            faults.append(f"{duration} ms must invalidate all plans")
        if {row for _, row in above.plans} != {PlanGapDecision.INVALIDATED_IN_GAP}:
            faults.append(f"{duration} ms: {above.plans}")
    return faults


def test_a_gap_above_900_s_invalidates_every_plan() -> None:
    assert _check_plan_boundary(_ORIGINAL) == []
    plans = {_PLAN_B: _evidence(_ORIGINAL, _WINDOW), _PLAN_A: None}
    assert restart_actions(_WINDOW, plans, ()).plans == (
        (_PLAN_A, PlanGapDecision.INVALIDATED_IN_GAP),
        (_PLAN_B, PlanGapDecision.RELOADABLE),
    )
    assert restart_actions(_WINDOW, plans, ()).gap_s == 300
    crossed_evidence = _evidence(_ORIGINAL, _WINDOW, _with(2, value=True))
    crossed = restart_actions(_WINDOW, {_PLAN_A: crossed_evidence}, ())
    assert crossed.plans == ((_PLAN_A, PlanGapDecision.INVALIDATED_IN_GAP),)


def test_plan_boundary_control_is_red_when_900_s_is_off_by_one() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "all_plans_invalidated=gap_s > PLAN_MAX_GAP_S",
        "all_plans_invalidated=gap_s >= PLAN_MAX_GAP_S",
    )
    assert _check_plan_boundary(mutant) == ["900 s must not invalidate all plans"]
    model = _mutant(
        "resume_model.py",
        "if gap_s <= PLAN_MAX_GAP_S and invalidation",
        "if gap_s < PLAN_MAX_GAP_S and invalidation",
    )
    decision = model["evaluate_plan_gap"](900, model["InvalidationState"].NOT_CROSSED)
    assert decision == model["PlanGapDecision"].INVALIDATED_IN_GAP


def _check_arming_boundary(ns: Namespace) -> list[str]:
    faults: list[str] = []
    actions = ns["restart_actions"]
    kept = actions(_outage(120_000), {}, (_ARM_B, _ARM_A))
    keep = ((_ARM_A, ArmingDecision.KEEP), (_ARM_B, ArmingDecision.KEEP))
    if kept.armings != keep or kept.rearm_requests != ():
        faults.append("120 s must keep the armings")
    lapsed = (
        (_ARM_A, ArmingDecision.DISARMED_AFTER_GAP),
        (_ARM_B, ArmingDecision.DISARMED_AFTER_GAP),
    )
    for duration in (120_001, 600_000):
        rows = actions(_outage(duration), {}, frozenset({_ARM_A, _ARM_B}))
        if rows.armings != lapsed or rows.rearm_requests != (_ARM_A, _ARM_B):
            faults.append(f"{duration} ms must disarm with a re-arm request each")
    return faults


def test_an_arming_after_a_10_minute_gap_is_disarmed_with_a_rearm_request() -> None:
    assert _check_arming_boundary(_ORIGINAL) == []
    assert not restart_actions(_outage(600_000), {}, ()).all_plans_invalidated


def test_restart_controls_are_red_when_the_gap_is_floored() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "return -(-checked.duration_ms // _MS_PER_S)",
        "return checked.duration_ms // _MS_PER_S",
    )
    assert "900900 ms must invalidate all plans" in _check_plan_boundary(mutant)
    assert _check_arming_boundary(mutant) == ["120001 ms must disarm with a re-arm request each"]


@pytest.mark.parametrize(
    ("window", "plans", "armings"),
    [
        (-1, {}, ()),
        (1.5, {}, ()),
        (True, {}, ()),
        (900, {}, ()),
        ((630_000, 930_000), {}, ()),
        (_WINDOW, {"pln_short": InvalidationState.NOT_CROSSED}, ()),
        (_WINDOW, {"pln_short": None}, ()),
        (_WINDOW, {_PLAN_A: "NOT_CROSSED"}, ()),
        (_WINDOW, {_PLAN_A: InvalidationState.NOT_CROSSED}, ()),
        (_WINDOW, [(_PLAN_A, InvalidationState.NOT_CROSSED)], ()),
        (_WINDOW, {}, (_ARM_A, _ARM_A)),
        (_WINDOW, {}, ("arm_bad",)),
        (_WINDOW, {}, _ARM_A),
    ],
)
def test_restart_inputs_are_refused(window: object, plans: object, armings: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        restart_actions(window, plans, armings)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The S14 urgent reminder schedule
# ---------------------------------------------------------------------------------------------

_SIX_H = 6 * 60 * 60 * 1000


def _check_reminder(reminder: Any, kind: type[Any]) -> list[str]:
    faults: list[str] = []
    last = 1_000_000
    cases = (
        (None, last, kind(due=True, next_due_utc_ms=last + _SIX_H)),
        (last, last, kind(due=False, next_due_utc_ms=last + _SIX_H)),
        (last, last + _SIX_H - 1, kind(due=False, next_due_utc_ms=last + _SIX_H)),
        (last, last + _SIX_H, kind(due=True, next_due_utc_ms=last + 2 * _SIX_H)),
        (last, last + 3 * _SIX_H, kind(due=True, next_due_utc_ms=last + 4 * _SIX_H)),
    )
    for previous, now, expected in cases:
        actual = reminder(previous, now)
        if actual != expected:
            faults.append(f"{previous} {now}: {actual}")
    return faults


def test_urgent_reminder_every_6_hours() -> None:
    assert URGENT_REMINDER_PERIOD_MS == _SIX_H
    assert _check_reminder(next_urgent_reminder, UrgentReminder) == []


def test_reminder_control_is_red_when_it_fires_before_6_hours() -> None:
    model = _mutant(
        "resume_model.py",
        "if now - last >= URGENT_REMINDER_PERIOD_MS:",
        "if now - last >= URGENT_REMINDER_PERIOD_MS - 1:",
    )
    faults = _check_reminder(model["next_urgent_reminder"], model["UrgentReminder"])
    assert len(faults) == 1
    assert faults[0].startswith(f"1000000 {1_000_000 + _SIX_H - 1}: ")


def test_reminder_refuses_a_clock_that_went_backwards() -> None:
    with pytest.raises(ValueError, match="backwards"):
        next_urgent_reminder(2_000, 1_999)


def test_reminder_backwards_control_is_red_without_the_refusal() -> None:
    model = _mutant(
        "resume_model.py",
        "    if now < last:\n"
        '        raise ValueError("now_utc_ms is before last_sent_utc_ms: '
        'the clock went backwards")\n',
        "",
    )
    # Without the refusal a backwards clock silently reads as "not due".
    assert model["next_urgent_reminder"](2_000, 1_999).due is False


@pytest.mark.parametrize(
    ("last", "now"), [(None, -1), (None, 1.5), (True, 10), (-1, 10), (1.5, 10), (None, None)]
)
def test_reminder_inputs_must_be_native(last: object, now: object) -> None:
    with pytest.raises(ValueError, match="native integer"):
        next_urgent_reminder(last, now)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# purity
# ---------------------------------------------------------------------------------------------


def test_resume_gap_is_pure() -> None:
    """Standard library plus L0 trader_domain modules only; no file access, clock or settings."""
    path = PROJECT_ROOT / "src" / "trader_domain" / "resume_gap.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    stdlib = {"re", "collections.abc", "dataclasses", "enum", "itertools", "typing"}
    assert {name for name in imported if not name.startswith("trader_domain.")} <= stdlib
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"open", "time", "datetime", "Settings", "os"}
