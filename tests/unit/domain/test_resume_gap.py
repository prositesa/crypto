"""FN25 S13 gap evidence and the S14 reminder; pure contracts, no runtime restart is performed.

Each control runs its subject on concrete inputs; a mutation test beside it rewrites the original
source once (exact single match), executes it in a fresh namespace and shows the same control RED.
"""

import ast
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.candles import kline_weight
from trader_domain.contract_family import ContractVenue
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import KlineBar
from trader_domain.outage_model import OutageWindow
from trader_domain.resume_gap import (
    GAP_MAX_BARS,
    GapKlineKind,
    GapKlineRequest,
    RestartActions,
    gap_coverage,
    gap_invalidation,
    gap_kline_requests,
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

_MIN = 60_000
# start 10:30 past the epoch minute 10, 5 minutes long, precision 10 s:
# widened [620_000, 940_000] -> bar opens 600_000 .. 900_000, six bars.
_WINDOW = OutageWindow(start_ms=630_000, end_ms=930_000)
_FIRST = 600_000
_LAST = 900_000
_PLAN_A = "pln_" + "A" * 26
_PLAN_B = "pln_" + "B" * 26
_ARM_A = "arm_" + "0" * 26
_ARM_B = "arm_" + "1" * 26


def _mutant(filename: str, old: str, new: str) -> dict[str, Any]:
    """The original module source with one exact edit, executed in a fresh namespace."""
    path = PROJECT_ROOT / "src" / "trader_domain" / filename
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"mutation anchor not unique in {filename}: {old!r}"
    namespace: dict[str, Any] = {"__name__": f"mutant_{filename[:-3]}"}
    exec(compile(text.replace(old, new), str(path), "exec"), namespace)  # noqa: S102
    return namespace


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


def _klines(*opens: int) -> tuple[KlineBar, ...]:
    return tuple(_kline(moment) for moment in opens)


def _full_opens() -> tuple[int, ...]:
    return tuple(range(_FIRST, _LAST + _MIN, _MIN))


def _mark_page(opens: tuple[int, ...], interval: str = "1m") -> MarkPriceKlinePage:
    length = 60 * _MIN if interval == "1h" else _MIN
    bars = tuple(
        MarkPriceBar(
            open_time_ms=moment,
            open=Decimal(100),
            high=Decimal(101),
            low=Decimal(99),
            close=Decimal(100),
            close_time_ms=moment + length - 1,
        )
        for moment in opens
    )
    return MarkPriceKlinePage(
        venue=ContractVenue.USD_M,
        symbol="BTCUSDT",
        interval=interval,
        bars=bars,
        forming_dropped=False,
        requested_limit=GAP_MAX_BARS,
        end_ms=None,
        fetched_utc_ns=10**18,
        exchange_now_ms=10**12,
        uncertainty_ms=1,
    )


# ---------------------------------------------------------------------------------------------
# gap_kline_requests
# ---------------------------------------------------------------------------------------------


def test_one_last_price_and_one_mark_request_per_plan_symbol() -> None:
    requests = gap_kline_requests(_WINDOW, ("ETHUSDT", "BTCUSDT", "ETHUSDT"))
    assert requests is not None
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
    assert requests == expected
    assert gap_kline_requests(_WINDOW, ()) == ()


def test_the_request_covers_the_window_widened_by_its_precision() -> None:
    span = gap_span(_WINDOW)
    assert (span.first_open_ms, span.last_open_ms, span.bars) == (_FIRST, _LAST, 6)
    # A wider heartbeat interval widens both ends.
    wide = gap_span(OutageWindow(start_ms=630_000, end_ms=930_000, precision_s=40))
    assert (wide.first_open_ms, wide.last_open_ms) == (540_000, 960_000)
    # The widened start never goes below the epoch.
    assert gap_span(OutageWindow(start_ms=5_000, end_ms=6_000)).first_open_ms == 0


def _window_of_bars(bars: int) -> OutageWindow:
    start = 610_000  # widened start 600_000, an exact bar open
    last_open = 600_000 + (bars - 1) * _MIN
    return OutageWindow(start_ms=start, end_ms=last_open - 10_000)


def _check_bar_bound(requests: Callable[..., Any]) -> list[str]:
    faults: list[str] = []
    at_limit = requests(_window_of_bars(1500), ("BTCUSDT",))
    if at_limit is None or {row.limit for row in at_limit} != {1500}:
        faults.append("1500 bars must be one request each")
    if requests(_window_of_bars(1501), ("BTCUSDT",)) is not None:
        faults.append("1501 bars must give no request (UNKNOWN), never a truncated one")
    return faults


def test_more_than_1500_bars_gives_no_request_never_a_truncated_one() -> None:
    assert gap_span(_window_of_bars(1500)).bars == 1500
    assert gap_span(_window_of_bars(1501)).bars == 1501
    assert _check_bar_bound(gap_kline_requests) == []
    rows = gap_kline_requests(_window_of_bars(1500), ("BTCUSDT",))
    assert rows is not None
    assert kline_weight(rows[0].limit) == 10


def test_bar_bound_control_is_red_on_a_truncating_mutant() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "    if span.bars > GAP_MAX_BARS:\n        return None\n",
        "",
    )
    faults = _check_bar_bound(mutant["gap_kline_requests"])
    assert faults == ["1501 bars must give no request (UNKNOWN), never a truncated one"]


@pytest.mark.parametrize("symbols", ["BTCUSDT", ("BTC USDT",), ("",), (1,), ("X" * 65,)])
def test_bad_symbols_are_refused(symbols: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        gap_kline_requests(_WINDOW, symbols)  # type: ignore[arg-type]


def test_a_window_that_is_not_an_outage_window_is_refused() -> None:
    with pytest.raises(TypeError):
        gap_kline_requests((630_000, 930_000), ("BTCUSDT",))  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# gap_coverage
# ---------------------------------------------------------------------------------------------


def _check_dropped_bar(coverage: Callable[..., bool]) -> list[str]:
    faults: list[str] = []
    full = _full_opens()
    if not coverage(_WINDOW, _klines(*full)):
        faults.append("full 1m coverage must be covered")
    if not coverage(_WINDOW, _mark_page(full)):
        faults.append("a full 1m mark page must be covered")
    for index in range(len(full)):
        dropped = full[:index] + full[index + 1 :]
        if coverage(_WINDOW, _klines(*dropped)):
            faults.append(f"klines without bar {index} must not be covered")
        if coverage(_WINDOW, _mark_page(dropped)):
            faults.append(f"mark page without bar {index} must not be covered")
    return faults


def test_contiguous_1m_coverage_and_every_dropped_bar_is_missing_coverage() -> None:
    assert _check_dropped_bar(gap_coverage) == []
    # Bars outside the widened gap are ignored.
    extra = (_FIRST - _MIN, *_full_opens(), _LAST + _MIN)
    assert gap_coverage(_WINDOW, _klines(*extra))
    assert gap_coverage(_WINDOW, _mark_page(extra))
    assert not gap_coverage(_WINDOW, ())


def test_dropped_bar_control_is_red_on_a_mutant_that_checks_only_the_ends() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "    return len(inside) == span.bars\n",
        "    return bool(inside) and inside[0] == span.first_open_ms"
        " and inside[-1] == span.last_open_ms\n",
    )
    faults = _check_dropped_bar(mutant["gap_coverage"])
    # Dropping an inner bar (1..4) passes the mutant: the control is RED on each of them.
    assert "klines without bar 1 must not be covered" in faults
    assert "mark page without bar 4 must not be covered" in faults


def test_shape_order_and_interval_faults_are_not_coverage() -> None:
    full = _full_opens()
    # A bar that is not one minute long.
    bad_close = (*_klines(*full[:-1]), _kline(full[-1], close_ms=full[-1] + 2 * _MIN - 1))
    assert not gap_coverage(_WINDOW, bad_close)
    # An unaligned bar.
    assert not gap_coverage(_WINDOW, (*_klines(*full), _kline(_LAST + _MIN + 1)))
    # Unordered and repeated opens.
    assert not gap_coverage(_WINDOW, _klines(*reversed(full)))
    assert not gap_coverage(_WINDOW, _klines(*full, full[-1]))
    # A mark page of another interval never proves 1m coverage.
    hourly = _mark_page((0,), interval="1h")
    assert not gap_coverage(OutageWindow(start_ms=20_000, end_ms=30_000), hourly)


def test_coverage_input_types_are_refused() -> None:
    with pytest.raises(TypeError):
        gap_coverage(_WINDOW, list(_klines(*_full_opens())))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        gap_coverage(_WINDOW, _mark_page(_full_opens()).bars)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# gap_invalidation
# ---------------------------------------------------------------------------------------------

_INVALIDATION_TABLE: tuple[tuple[bool, tuple[bool | None, ...], InvalidationState], ...] = (
    (True, (False, False, False), InvalidationState.NOT_CROSSED),
    (True, (False, True, False), InvalidationState.CROSSED),
    (False, (True,), InvalidationState.CROSSED),
    (True, (None, True), InvalidationState.CROSSED),
    (True, (False, None, False), InvalidationState.UNKNOWN),
    (True, (None,), InvalidationState.UNKNOWN),
    (False, (False, False), InvalidationState.UNKNOWN),
    (True, (), InvalidationState.UNKNOWN),
    (False, (), InvalidationState.UNKNOWN),
)


def _check_invalidation(invalidation: Callable[..., InvalidationState]) -> list[str]:
    faults: list[str] = []
    for coverage_ok, crossed, expected in _INVALIDATION_TABLE:
        actual = invalidation(coverage_ok=coverage_ok, per_bar_crossed=crossed)
        if actual is not expected:
            faults.append(f"{coverage_ok} {crossed}: {actual} instead of {expected}")
    return faults


def test_invalidation_truth_table() -> None:
    assert _check_invalidation(gap_invalidation) == []


def test_invalidation_control_is_red_when_unknown_reads_as_not_crossed() -> None:
    mutant = _mutant(
        "resume_gap.py",
        " or any(value is None for value in per_bar_crossed):",
        ":",
    )
    faults = _check_invalidation(mutant["gap_invalidation"])
    assert "True (False, None, False): NOT_CROSSED instead of UNKNOWN" in faults
    assert "True (None,): NOT_CROSSED instead of UNKNOWN" in faults


def test_invalidation_control_is_red_when_missing_coverage_is_ignored() -> None:
    mutant = _mutant("resume_gap.py", "if not coverage_ok or not per_bar", "if not per_bar")
    assert _check_invalidation(mutant["gap_invalidation"]) == [
        "False (False, False): NOT_CROSSED instead of UNKNOWN"
    ]


@pytest.mark.parametrize(
    ("coverage_ok", "crossed"),
    [(1, (False,)), (None, (False,)), (True, [False]), (True, (0,)), (True, ("False",))],
)
def test_invalidation_inputs_must_be_native(coverage_ok: object, crossed: object) -> None:
    with pytest.raises(TypeError):
        gap_invalidation(coverage_ok=coverage_ok, per_bar_crossed=crossed)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# restart_actions
# ---------------------------------------------------------------------------------------------

_PLANS = {_PLAN_B: InvalidationState.NOT_CROSSED, _PLAN_A: InvalidationState.UNKNOWN}


def _check_plan_boundary(actions: Callable[..., RestartActions]) -> list[str]:
    faults: list[str] = []
    at = actions(900, _PLANS, ())
    if at.all_plans_invalidated:
        faults.append("900 s must not invalidate all plans")
    if dict(at.plans) != {
        _PLAN_A: PlanGapDecision.INVALIDATED_IN_GAP,
        _PLAN_B: PlanGapDecision.RELOADABLE,
    }:
        faults.append(f"900 s: {at.plans}")
    above = actions(901, _PLANS, ())
    if not above.all_plans_invalidated:
        faults.append("901 s must invalidate all plans")
    if {row for _, row in above.plans} != {PlanGapDecision.INVALIDATED_IN_GAP}:
        faults.append(f"901 s: {above.plans}")
    return faults


def test_a_gap_above_900_s_invalidates_every_plan() -> None:
    assert _check_plan_boundary(restart_actions) == []
    assert restart_actions(10, _PLANS, ()).plans == (
        (_PLAN_A, PlanGapDecision.INVALIDATED_IN_GAP),
        (_PLAN_B, PlanGapDecision.RELOADABLE),
    )
    crossed = restart_actions(10, {_PLAN_A: InvalidationState.CROSSED}, ())
    assert crossed.plans == ((_PLAN_A, PlanGapDecision.INVALIDATED_IN_GAP),)


def test_plan_boundary_control_is_red_when_900_s_is_off_by_one() -> None:
    mutant = _mutant(
        "resume_gap.py",
        "all_plans_invalidated=gap_s > PLAN_MAX_GAP_S",
        "all_plans_invalidated=gap_s >= PLAN_MAX_GAP_S",
    )
    assert _check_plan_boundary(mutant["restart_actions"]) == [
        "900 s must not invalidate all plans"
    ]
    model = _mutant(
        "resume_model.py",
        "if gap_s <= PLAN_MAX_GAP_S and invalidation",
        "if gap_s < PLAN_MAX_GAP_S and invalidation",
    )
    decision = model["evaluate_plan_gap"](900, model["InvalidationState"].NOT_CROSSED)
    assert decision == model["PlanGapDecision"].INVALIDATED_IN_GAP


def test_an_arming_after_a_10_minute_gap_is_disarmed_with_a_rearm_request() -> None:
    kept = restart_actions(120, {}, (_ARM_B, _ARM_A))
    assert kept.armings == ((_ARM_A, ArmingDecision.KEEP), (_ARM_B, ArmingDecision.KEEP))
    assert kept.rearm_requests == ()
    lapsed = restart_actions(600, {}, frozenset({_ARM_A, _ARM_B}))
    assert lapsed.armings == (
        (_ARM_A, ArmingDecision.DISARMED_AFTER_GAP),
        (_ARM_B, ArmingDecision.DISARMED_AFTER_GAP),
    )
    assert lapsed.rearm_requests == (_ARM_A, _ARM_B)
    assert restart_actions(121, {}, (_ARM_A,)).rearm_requests == (_ARM_A,)
    assert not restart_actions(600, {}, ()).all_plans_invalidated


@pytest.mark.parametrize(
    ("gap_s", "plans", "armings"),
    [
        (-1, {}, ()),
        (1.5, {}, ()),
        (True, {}, ()),
        (10, {"pln_short": InvalidationState.NOT_CROSSED}, ()),
        (10, {_PLAN_A: "NOT_CROSSED"}, ()),
        (10, [(_PLAN_A, InvalidationState.NOT_CROSSED)], ()),
        (10, {}, (_ARM_A, _ARM_A)),
        (10, {}, ("arm_bad",)),
        (10, {}, _ARM_A),
    ],
)
def test_restart_inputs_are_refused(gap_s: object, plans: object, armings: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        restart_actions(gap_s, plans, armings)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The S14 urgent reminder schedule
# ---------------------------------------------------------------------------------------------

_SIX_H = 6 * 60 * 60 * 1000


def _check_reminder(reminder: Callable[..., UrgentReminder], kind: type[Any]) -> list[str]:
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
