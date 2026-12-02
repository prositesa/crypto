"""P17 FN3: the pure account display kernel of the Home and Trading Center cards.

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_account`` and once on an executed copy of the real source with one fault,
and the faulty copy must turn it RED (lesson 81). A copy is written under the test's own
temporary directory and loaded through importlib; each fault's anchor is asserted to occur exactly
once before the copy is loaded, outside any pytest.raises. A refusal with two guards holds with
either guard alone, and only the combined fault admits the bad input (lesson 46).

Every fixture is built with the real model constructors (``BookMetrics`` through ``book_metrics``
and ``dataclasses.replace``, ``FastBudget``, ``FastUse``, ``NetPnl``, ``ProtectionView``,
``RouterDownView``, ``AgeState``), read from their validators first (lesson 5). Every time is a
fixed millisecond input; no clock is read. ``BookMetrics`` and ``FastBudget`` name no book, so
every ring and million-card read here states its source; a non-LIVE source is refused.
"""

import importlib.util
import inspect
import sys
from collections.abc import Callable, Iterable
from dataclasses import fields, is_dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import Enum
from fractions import Fraction
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any, get_args

import pytest
from pydantic import BaseModel

from trader_domain import admin_wire, portal_account
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_view import (
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
from trader_domain.portal_view import CALCULATION_PRECISION, AgeState, AgeStatus, NetPnl
from trader_domain.risk_aggregate import FastBudget, FastUse
from trader_domain.risk_book import BookMetrics, RiskScope, book_metrics
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LiveSummary, RiskLimitSet
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
SOURCE_PATH = Path(portal_account.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Check = Callable[[ModuleType], None]
Change = tuple[str, str]
Mutant = Callable[..., ModuleType]

LIVE = RiskBook.LIVE
NOT_LIVE_BOOKS = tuple(book for book in RiskBook if book is not RiskBook.LIVE)
FRESH = AgeState.of(1_000, 1_500, 5_000)
STALE = AgeState.of(1_000, 6_000, 5_000)
FUTURE = AgeState.of(2_000, 1_000, 5_000)
HOUR_MS = 3_600_000
SIXTH = D("0.1" + "6" * 78 + "7")
"""1/6 at 80 significant digits, ROUND_HALF_EVEN (the 81st digit is a 6)."""
THIRD = D("0." + "3" * 80)
FIGURE_FIELDS = ("available", "wallet", "margin_balance", "unrealized", "today_net")
TAINT_WORDS = (
    "paper", "sim", "simulation", "simulated", "lab", "shadow", "hypothetical", "backtest",
    "bench", "benchmark",
)  # fmt: skip

_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mutant:
    """Load a copy of the real portal_account text with each (old, new) applied exactly once."""

    def build(*changes: Change) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        stem = f"p17_portal_account_mutant_{next(_serial)}"
        path = tmp_path / f"{stem}.py"
        path.write_text(source, encoding="utf-8")
        name = f"trader_domain.{stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    """The control fails on the faulty copy: an assertion, or pytest.raises seeing no refusal."""
    try:
        check(module)
    except (AssertionError, pytest.fail.Exception):
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


# --- fixtures through the real constructors ------------------------------------------------------


def _metrics(*, equity: str = "20000", open_risk: str = "600", gross: str = "25000") -> BookMetrics:
    base = book_metrics(scope=RiskScope.aggregate(), equity=D(equity), exposures=())
    return replace(base, open_risk=D(open_risk), gross=D(gross))


USES = (
    FastUse(venue=VenueId.BINANCE, trades=1, day_loss_usd=D("50")),
    FastUse(venue=VenueId.BYBIT, trades=1, day_loss_usd=D("25")),
)


def _budget(*uses: FastUse, equity: str = "10000") -> FastBudget:
    return FastBudget(
        max_trades=3,
        daily_loss_fraction=D("0.02"),
        day_start_equity_usd=D(equity),
        uses=uses,
    )


def _net() -> NetPnl:
    return NetPnl(gross=D("1250.50"), commission=D("12.25"), funding=D("-3.10"), slippage=D("0.15"))


def _stop(verified_at_utc_ns: int | None) -> ProtectiveLeg:
    return ProtectiveLeg(ProtectiveKind.STOP, "stop-1", D("81518.60"), verified_at_utc_ns)


def _row(
    symbol: str,
    state: ProtectionState,
    legs: tuple[ProtectiveLeg, ...],
    reason: str | None = None,
) -> ProtectionView:
    return ProtectionView(
        instrument=InstrumentKey(ContractVenue.USD_M, symbol),
        mode=RiskBook.LIVE,
        state=state,
        as_of_ms=40,
        source_version="fixture-v1",
        size=D("0.002"),
        entry_price=D("82000.00"),
        mark_price=D("82100.00"),
        liquidation_price=D("41000.00"),
        legs=legs,
        reason=reason,
    )


def _rows() -> tuple[ProtectionView, ...]:
    take_profit = ProtectiveLeg(ProtectiveKind.TAKE_PROFIT, "tp-1", D("82760.00"), 42)
    return (
        _row("BTCUSDT", ProtectionState.VERIFIED, (_stop(42),)),
        _row("ETHUSDT", ProtectionState.PENDING, (_stop(None),)),
        _row("SOLUSDT", ProtectionState.MISSING, (), "no stop order"),
        _row("XRPUSDT", ProtectionState.MISSING, (take_profit,), "a take-profit only"),
        _row("ADAUSDT", ProtectionState.UNKNOWN, (), "the protection read failed"),
    )


def _ring_inputs(m: ModuleType, *, metrics: BookMetrics, day_start: str) -> Any:
    return m.RingInputs(
        day_loss_usd=D("150"),
        daily_loss_fraction=D("0.03"),
        day_start_equity_usd=D(day_start),
        daily_age=FRESH,
        daily_source=m.FigureSource.LIVE,
        metrics=metrics,
        max_open_risk_fraction=D("0.06"),
        risk_age=FRESH,
        risk_source=LIVE,
        budget=_budget(*USES),
        budget_age=FRESH,
        budget_source=LIVE,
    )


def _rings(m: ModuleType) -> Any:
    return m.home_rings(_ring_inputs(m, metrics=_metrics(), day_start="10000"))


def _figure(m: ModuleType, value: str, age: AgeState = FRESH) -> Any:
    return m.AccountFigure(D(value), m.FigureSource.LIVE, age)


def _shown_card(m: ModuleType) -> Any:
    return m.HomeCard(
        state=m.CardState.SHOWN,
        available=_figure(m, "1000.50"),
        wallet=_figure(m, "1200.00"),
        margin_balance=_figure(m, "1210.25"),
        unrealized=_figure(m, "-12.40"),
        rings=_rings(m),
    )


def _million_inputs(m: ModuleType, *, peak: str = "15000") -> Any:
    return m.MillionInputs(
        start_equity_usd=D("10000"),
        peak_equity_usd=D(peak),
        in_market_ms=6 * HOUR_MS,
        window_ms=24 * HOUR_MS,
    )


def _numbers(value: object, path: str = "card") -> list[str]:
    """Every number reachable from ``value`` through dataclass fields and tuples, by its path."""
    if value is None or isinstance(value, Enum | str | bool):
        return []
    if isinstance(value, Decimal | Fraction | int | float):
        return [path]
    if isinstance(value, tuple):
        return [hit for i, item in enumerate(value) for hit in _numbers(item, f"{path}[{i}]")]
    if is_dataclass(value) and not isinstance(value, type):
        return [
            hit
            for field in fields(value)
            for hit in _numbers(getattr(value, field.name), f"{path}.{field.name}")
        ]
    raise AssertionError(f"{path}: an unexpected {type(value).__name__}")


def _tainted(names: Iterable[str], words: tuple[str, ...]) -> list[str]:
    """The names with one of ``words`` as a whole snake_case word ("available" holds no lab)."""
    return [name for name in names if set(name.lower().split("_")) & set(words)]


# --- the controls -------------------------------------------------------------------------------


def check_daily_loss_ring_goldens(m: ModuleType) -> None:
    """used of daily_loss_fraction x day-start equity; AT_OR_OVER exactly at the cap (``>=``)."""
    ring = m.daily_loss_ring(D("150"), D("0.03"), D("10000"), FRESH, source=LIVE)
    assert (ring.used, ring.limit, ring.fraction) == (D("150"), D("300"), Fraction(1, 2))
    assert str(ring.limit) == "300"
    assert str(ring.ratio) == "0.5"
    assert ring.state is m.RingState.WITHIN
    assert ring.reason is None
    assert ring.is_current
    at_cap = m.daily_loss_ring(D("300"), D("0.03"), D("10000"), FRESH, source=LIVE)
    assert (at_cap.fraction, at_cap.state) == (Fraction(1), m.RingState.AT_OR_OVER)
    assert m.daily_loss_ring(D("299.99"), D("0.03"), D("10000"), FRESH, source=LIVE).state is (
        m.RingState.WITHIN
    )
    over = m.daily_loss_ring(D("450"), D("0.03"), D("10000"), FRESH, source=LIVE)
    assert (over.fraction, over.state) == (Fraction(3, 2), m.RingState.AT_OR_OVER)
    third = m.daily_loss_ring(D("100"), D("0.03"), D("10000"), FRESH, source=LIVE)
    assert third.fraction == Fraction(1, 3)
    assert third.ratio == THIRD
    assert third.ratio == Context(prec=CALCULATION_PRECISION, rounding=ROUND_HALF_EVEN).divide(
        D(1), D(3)
    )


def check_stale_ring_not_current(m: ModuleType) -> None:
    """A STALE or FUTURE input keeps its numbers, greyed, and is never current (law 6)."""
    stale = m.daily_loss_ring(D("150"), D("0.03"), D("10000"), STALE, source=LIVE)
    assert stale.state is m.RingState.WITHIN
    assert (stale.used, stale.limit) == (D("150"), D("300"))
    assert stale.age.status is AgeStatus.STALE
    assert not stale.is_current
    assert not m.daily_loss_ring(D("150"), D("0.03"), D("10000"), FUTURE, source=LIVE).is_current
    assert not m.daily_loss_ring(D("150"), D("0.03"), D("10000"), None, source=LIVE).is_current
    assert m.daily_loss_ring(D("150"), D("0.03"), D("10000"), FRESH, source=LIVE).is_current
    assert not m.fast_budget_ring(_budget(*USES), STALE, source=LIVE).is_current
    assert m.fast_budget_ring(_budget(*USES), FRESH, source=LIVE).is_current
    assert not _figure(m, "1000", STALE).is_current
    assert _figure(m, "1000").is_current


def check_unknown_ring_has_no_number(m: ModuleType) -> None:
    """A missing input is UNKNOWN with its reason, never 0, and never current."""
    unknown, gap = m.RingState.UNKNOWN, m.RingGap
    missing = m.daily_loss_ring(None, D("0.03"), D("10000"), FRESH, source=LIVE)
    assert missing.state is unknown
    assert missing.reason is gap.MISSING_INPUT
    assert (missing.used, missing.fraction, missing.ratio) == (None, None, None)
    assert missing.limit == D("300")
    assert not missing.is_current
    no_base = m.daily_loss_ring(D("150"), D("0.03"), None, FRESH, source=LIVE)
    assert (no_base.state, no_base.reason) == (unknown, gap.MISSING_INPUT)
    assert (no_base.used, no_base.limit, no_base.fraction) == (D("150"), None, None)
    absent = m.daily_loss_ring(D("150"), None, D("10000"), FRESH, source=LIVE)
    assert (absent.state, absent.reason, absent.limit) == (unknown, gap.ABSENT_LIMIT, None)
    zero_equity = m.daily_loss_ring(D("150"), D("0.03"), D("0"), FRESH, source=LIVE)
    assert (zero_equity.state, zero_equity.reason) == (unknown, gap.ZERO_LIMIT)
    assert (zero_equity.limit, zero_equity.fraction) == (D("0"), None)
    assert (
        m.daily_loss_ring(D("0"), D("0"), D("10000"), FRESH, source=LIVE).reason is gap.ZERO_LIMIT
    )
    no_book = m.open_risk_ring(None, D("0.06"), FRESH, source=LIVE)
    assert (no_book.state, no_book.reason) == (unknown, gap.MISSING_INPUT)
    assert (no_book.used, no_book.limit) == (None, None)
    no_budget = m.fast_budget_ring(None, FRESH, source=LIVE)
    for ring in (no_budget.loss, no_budget.trades):
        assert (ring.state, ring.reason, ring.used, ring.limit) == (
            unknown,
            gap.MISSING_INPUT,
            None,
            None,
        )
    assert not no_budget.is_current


def check_unknown_stale_ring_not_current(m: ModuleType) -> None:
    """UNKNOWN and STALE together: two guards refuse it as current (lesson 46 below)."""
    ring = m.daily_loss_ring(None, D("0.03"), D("10000"), STALE, source=LIVE)
    assert ring.state is m.RingState.UNKNOWN
    assert not ring.is_current


def check_ring_shape_refused(m: ModuleType) -> None:
    """A hand-built ring cannot disagree with its used and limit; inputs are refused when bad."""
    within, over = m.RingState.WITHIN, m.RingState.AT_OR_OVER
    with pytest.raises(ValueError, match="does not follow"):
        m.LimitRing(D("300"), D("300"), Fraction(1), within, None, FRESH, m.FigureSource.LIVE)
    with pytest.raises(ValueError, match="does not follow"):
        m.LimitRing(None, D("300"), None, within, None, FRESH, m.FigureSource.LIVE)
    with pytest.raises(ValueError, match="does not follow"):
        m.LimitRing(
            D("0"),
            None,
            None,
            m.RingState.UNKNOWN,
            m.RingGap.ZERO_LIMIT,
            FRESH,
            m.FigureSource.LIVE,
        )
    with pytest.raises(ValueError, match="must not be negative"):
        m.daily_loss_ring(D("-1"), D("0.03"), D("10000"), FRESH, source=LIVE)
    with pytest.raises(TypeError, match="native AgeState"):
        m.daily_loss_ring(D("1"), D("0.03"), D("10000"), 1_000, source=LIVE)
    with pytest.raises(TypeError, match="native BookMetrics"):
        m.open_risk_ring(_budget(*USES), D("0.06"), FRESH, source=LIVE)
    with pytest.raises(TypeError, match="native FastBudget"):
        m.fast_budget_ring(_metrics(), FRESH, source=LIVE)
    assert m.LimitRing(
        D("300"), D("300"), Fraction(1), over, None, FRESH, m.FigureSource.LIVE
    ).is_current


def check_open_risk_ring_on_book_equity(m: ModuleType) -> None:
    """The open-risk limit is max_open_risk_fraction x metrics.equity, never day-start equity."""
    metrics = _metrics(equity="20000", open_risk="600")
    ring = m.open_risk_ring(metrics, D("0.06"), FRESH, source=LIVE)
    assert (ring.used, ring.limit, ring.fraction) == (D("600"), D("1200"), Fraction(1, 2))
    assert ring.state is m.RingState.WITHIN
    assert Fraction(ring.limit) == Fraction(D("0.06")) * Fraction(metrics.equity)
    rings = m.home_rings(_ring_inputs(m, metrics=metrics, day_start="10000"))
    assert rings.open_risk == ring
    assert rings.daily_loss == m.daily_loss_ring(
        D("150"), D("0.03"), D("10000"), FRESH, source=LIVE
    )
    assert rings.fast_budget == m.fast_budget_ring(_budget(*USES), FRESH, source=LIVE)


def check_fast_budget_rings(m: ModuleType) -> None:
    """day_loss_usd of loss_cap_usd and trades of max_trades; both AT_OR_OVER at the cap."""
    budget = _budget(*USES)
    rings = m.fast_budget_ring(budget, FRESH, source=LIVE)
    loss, trades = rings.loss, rings.trades
    assert (loss.used, loss.limit, loss.fraction) == (D("75"), D("200"), Fraction(3, 8))
    assert str(loss.limit) == "200"
    assert Fraction(loss.limit) == budget.loss_cap_usd
    assert (trades.used, trades.limit, trades.fraction) == (D(2), D(3), Fraction(2, 3))
    assert (loss.state, trades.state) == (m.RingState.WITHIN, m.RingState.WITHIN)
    full_use = FastUse(venue=VenueId.BINANCE, trades=3, day_loss_usd=D("200"))
    full = m.fast_budget_ring(_budget(full_use), FRESH, source=LIVE)
    assert (full.loss.fraction, full.trades.fraction) == (Fraction(1), Fraction(1))
    assert (full.loss.state, full.trades.state) == (m.RingState.AT_OR_OVER, m.RingState.AT_OR_OVER)
    empty = m.fast_budget_ring(_budget(equity="0"), FRESH, source=LIVE)
    assert (empty.loss.state, empty.loss.reason) == (m.RingState.UNKNOWN, m.RingGap.ZERO_LIMIT)
    assert (empty.trades.used, empty.trades.state) == (D(0), m.RingState.WITHIN)


def check_limit_names_follow_risk_limits(m: ModuleType) -> None:
    """The ring parameters are named after the risk_limits fields they take."""
    limit_fields = set(RiskLimitSet.model_fields)
    assert "daily_loss_fraction" in limit_fields
    assert "max_open_risk_fraction" in limit_fields
    assert "daily_loss_fraction" in LiveSummary.model_fields
    assert "daily_loss_fraction" in inspect.signature(m.daily_loss_ring).parameters
    assert "max_open_risk_fraction" in inspect.signature(m.open_risk_ring).parameters
    inputs = {field.name for field in fields(m.RingInputs)}
    assert {"daily_loss_fraction", "max_open_risk_fraction"} <= inputs
    budget_fields = {field.name for field in fields(FastBudget)}
    assert {"daily_loss_fraction", "day_start_equity_usd", "max_trades"} <= budget_fields
    assert {"equity", "open_risk", "gross"} <= {field.name for field in fields(BookMetrics)}


def check_only_live_reaches_a_card(m: ModuleType) -> None:
    """Every source but the real venue account read is refused, every RiskBook but LIVE too."""
    assert {source.value for source in m.FigureSource} == {
        "LIVE",
        "PAPER",
        "SIMULATION",
        "BACKTEST",
        "LAB",
        "SHADOW",
        "HYPOTHETICAL",
        "BENCHMARK",
    }
    assert {book.value for book in RiskBook} <= {source.value for source in m.FigureSource}
    refused = [source for source in m.FigureSource if source is not m.FigureSource.LIVE]
    assert len(refused) == 7
    for source in refused:
        with pytest.raises(ValueError, match="never shown as his money"):
            m.account_source(source)
        with pytest.raises(ValueError, match="never shown as his money"):
            m.AccountFigure(D("1000"), source, FRESH)
    books = [book for book in RiskBook if book is not RiskBook.LIVE]
    assert {book.value for book in books} == {"PAPER", "SIMULATION", "BACKTEST"}
    for book in books:
        with pytest.raises(ValueError, match="never shown as his money"):
            m.account_source(book)
        with pytest.raises(ValueError, match="never shown as his money"):
            m.benchmark_line(_net(), book, FRESH, day_start_equity_usd=D("10000"), places=2)
    assert m.account_source(RiskBook.LIVE) is m.FigureSource.LIVE
    assert m.account_source(m.FigureSource.LIVE) is m.FigureSource.LIVE
    assert _figure(m, "1000").source is m.FigureSource.LIVE
    with pytest.raises(TypeError, match="FigureSource or a RiskBook"):
        m.account_source("LIVE")


def check_pre_key_card_holds_no_number(m: ModuleType) -> None:
    """Before the venue key exists the card holds no number at all (None, never 0)."""
    card = m.HomeCard.no_key()
    assert card.state is m.CardState.NO_KEY
    assert _numbers(card) == []
    assert tuple(name for name, _ in card.figures) == FIGURE_FIELDS
    assert all(value is None for _, value in card.figures)
    assert card.rings is None
    assert card.gaps == ()
    zero = _figure(m, "0")
    for name in FIGURE_FIELDS:
        with pytest.raises(ValueError, match="holds no number"):
            m.HomeCard(state=m.CardState.NO_KEY, **{name: zero})
    rings = _rings(m)
    with pytest.raises(ValueError, match="holds no number"):
        m.HomeCard(state=m.CardState.NO_KEY, rings=rings)
    assert "card.available.value" in _numbers(_shown_card(m))


def check_home_card_shown(m: ModuleType) -> None:
    """A shown card holds live figures and its rings; a missing figure is a listed gap."""
    card = _shown_card(m)
    assert card.state is m.CardState.SHOWN
    assert card.gaps == ("today_net",)
    assert card.available.text(2).text == "+1000.50"
    assert card.unrealized.text(2).text == "-12.40"
    assert card.rings == _rings(m)
    names = [field.name for field in fields(m.HomeCard)]
    assert _tainted(names, TAINT_WORDS) == []
    assert _tainted(["paper_equity", "bench_daily"], TAINT_WORDS) == ["paper_equity", "bench_daily"]
    with pytest.raises(TypeError, match="carries its HomeRings"):
        m.HomeCard(state=m.CardState.SHOWN, available=card.available)


def check_benchmark_line_plain_parts(m: ModuleType) -> None:
    """The net percentage uses real UTC day-start equity; compounding uses that same real base."""
    line = m.benchmark_line(
        _net(), m.FigureSource.LIVE, FRESH, day_start_equity_usd=D("10000"), places=2
    )
    assert line.net == D("1235")
    assert line.net_text.text == "+1235.00"
    assert line.result_pct == D("12.35")
    assert line.daily_pct == D("10")
    assert line.next_equity_usd == D("11000")
    assert line.is_current
    names = tuple(field.name for field in fields(m.BenchmarkLine))
    assert names == (
        "net",
        "net_text",
        "age",
        "day_start_equity_usd",
        "result_pct",
        "daily_pct",
        "next_equity_usd",
    )
    loss_day = NetPnl(gross=D("-500"), commission=D("10"), funding=D("0"), slippage=D("0"))
    loss = m.benchmark_line(
        loss_day, RiskBook.LIVE, STALE, day_start_equity_usd=D("10000"), places=2
    )
    assert loss.net_text.text == "-510.00"
    assert loss.result_pct == D("-5.1")
    assert not loss.is_current


def check_benchmark_policy_defaults(m: ModuleType) -> None:
    """The approved benchmark is 10 percent and 30 million USD, both display only."""
    policy = m.DEFAULT_BENCHMARK
    assert (policy.daily_pct, policy.target_usd) == (D("10"), D("30000000"))
    assert m.BenchmarkPolicy() == policy
    with pytest.raises(ValueError, match="above zero"):
        m.BenchmarkPolicy(daily_pct=D("0"))
    custom = m.BenchmarkPolicy(daily_pct=D("5"))
    line = m.benchmark_line(
        _net(),
        m.FigureSource.LIVE,
        FRESH,
        day_start_equity_usd=D("10000"),
        places=2,
        policy=custom,
    )
    assert line.daily_pct == D("5")
    assert line.next_equity_usd == D("10500")
    assert line.result_pct == D("12.35")


def test_benchmark_venue_and_total_use_their_own_real_day_start_equity() -> None:
    venue_net = NetPnl(gross=D("200"), commission=D("0"), funding=D("0"), slippage=D("0"))
    flat_net = NetPnl(gross=D("0"), commission=D("0"), funding=D("0"), slippage=D("0"))
    first = portal_account.benchmark_line(
        venue_net, LIVE, FRESH, day_start_equity_usd=D("1000"), places=2
    )
    second = portal_account.benchmark_line(
        flat_net, LIVE, FRESH, day_start_equity_usd=D("9000"), places=2
    )
    total = portal_account.benchmark_line(
        venue_net, LIVE, FRESH, day_start_equity_usd=D("10000"), places=2
    )
    assert (first.result_pct, second.result_pct, total.result_pct) == (D("20"), D("0"), D("2"))
    assert (first.next_equity_usd, second.next_equity_usd, total.next_equity_usd) == (
        D("1100"),
        D("9900"),
        D("11000"),
    )
    next_day = portal_account.benchmark_line(
        flat_net, LIVE, FRESH, day_start_equity_usd=D("900"), places=2
    )
    assert next_day.next_equity_usd == D("990")


@pytest.mark.parametrize(("base", "expected_point"), [(None, None), (D("0"), D("0"))])
def test_benchmark_missing_or_zero_equity_has_no_percentage(
    base: Decimal | None, expected_point: Decimal | None
) -> None:
    line = portal_account.benchmark_line(_net(), LIVE, FRESH, day_start_equity_usd=base, places=2)
    assert line.net == D("1235")
    assert line.result_pct is None
    assert line.next_equity_usd == expected_point
    assert not line.is_current


@pytest.mark.parametrize("base", [D("-1"), D("NaN"), D("Infinity"), 1000, 1000.0, True])
def test_benchmark_refuses_invalid_equity(base: Any) -> None:
    with pytest.raises(ValueError, match=r"must not be negative|native finite Decimal"):
        portal_account.benchmark_line(_net(), LIVE, FRESH, day_start_equity_usd=base, places=2)


def test_benchmark_arithmetic_ignores_the_ambient_decimal_precision() -> None:
    with localcontext() as context:
        context.prec = 2
        line = portal_account.benchmark_line(
            _net(), LIVE, FRESH, day_start_equity_usd=D("10000"), places=2
        )
    assert line.result_pct == D("12.35")
    assert line.next_equity_usd == D("11000")


def test_unrealized_and_benchmark_changes_leave_the_realized_loss_ring_unchanged() -> None:
    card = _shown_card(portal_account)
    assert card.rings.daily_loss.used == D("150")
    marked_loss = replace(card, unrealized=_figure(portal_account, "-9000"))
    marked_gain = replace(card, unrealized=_figure(portal_account, "9000"))
    for daily_pct in (D("1"), D("10"), D("1000000000")):
        portal_account.benchmark_line(
            _net(),
            LIVE,
            FRESH,
            day_start_equity_usd=D("10000"),
            places=2,
            policy=portal_account.BenchmarkPolicy(daily_pct=daily_pct),
        )
        assert marked_loss.rings.daily_loss == marked_gain.rings.daily_loss == card.rings.daily_loss
    realized_loss = portal_account.daily_loss_ring(
        D("300"), D("0.03"), D("10000"), FRESH, source=LIVE
    )
    assert realized_loss.used == D("300")
    assert realized_loss.state is portal_account.RingState.AT_OR_OVER


def check_million_card_goldens(m: ModuleType) -> None:
    """Equity, target, distance, growth, drawdown, risk, exposure and time in market, exact."""
    equity = _figure(m, "12500")
    metrics = _metrics(equity="12500", open_risk="250", gross="25000")
    card = m.million_card(equity, metrics, FRESH, _million_inputs(m), book_source=LIVE)
    assert card.equity is equity
    assert card.target_usd == D("30000000")
    assert str(card.distance_usd) == "29987500"
    assert str(card.growth) == "0.25"
    assert card.drawdown == SIXTH
    assert card.drawdown == Context(prec=CALCULATION_PRECISION, rounding=ROUND_HALF_EVEN).divide(
        D(1), D(6)
    )
    assert str(card.risk) == "0.02"
    assert str(card.exposure) == "2"
    assert str(card.time_in_market) == "0.25"
    assert card.is_current
    on_book = m.million_card(
        equity,
        _metrics(equity="10000", open_risk="250"),
        FRESH,
        _million_inputs(m),
        book_source=LIVE,
    )
    assert str(on_book.risk) == "0.025"
    above_peak = m.million_card(
        equity, metrics, FRESH, _million_inputs(m, peak="12000"), book_source=LIVE
    )
    assert above_peak.drawdown == 0
    assert not m.million_card(
        _figure(m, "12500", STALE), metrics, FRESH, _million_inputs(m), book_source=LIVE
    ).is_current
    assert card.book_source is m.FigureSource.LIVE
    with pytest.raises(ValueError, match="cannot exceed window_ms"):
        m.MillionInputs(
            start_equity_usd=D("1"), peak_equity_usd=D("1"), in_market_ms=2, window_ms=1
        )


def check_benchmark_never_an_account_figure(m: ModuleType) -> None:
    """No benchmark value or object is accepted where an account figure is (law 6, :949)."""
    line = m.benchmark_line(
        _net(), m.FigureSource.LIVE, FRESH, day_start_equity_usd=D("10000"), places=2
    )
    with pytest.raises(ValueError, match="native finite Decimal"):
        m.AccountFigure(line, m.FigureSource.LIVE, FRESH)
    with pytest.raises(ValueError, match="never shown as his money"):
        m.AccountFigure(m.DEFAULT_BENCHMARK.daily_pct, m.FigureSource.BENCHMARK, FRESH)
    rings = _rings(m)
    with pytest.raises(TypeError, match="must be an AccountFigure"):
        m.HomeCard(state=m.CardState.SHOWN, available=line, rings=rings)
    card = m.million_card(
        _figure(m, "12500"), _metrics(), FRESH, _million_inputs(m), book_source=LIVE
    )
    with pytest.raises(TypeError, match="must be an AccountFigure"):
        m.HomeCard(state=m.CardState.SHOWN, today_net=card, rings=rings)
    with pytest.raises(TypeError, match="live equity figure"):
        m.million_card(line, _metrics(), FRESH, _million_inputs(m), book_source=LIVE)


def check_unprotected_badge(m: ModuleType) -> None:
    """PENDING, MISSING and UNKNOWN are kept apart and never counted as protected."""
    rows = _rows()
    badge = m.protection_badge(rows)
    assert (badge.verified, badge.pending, badge.missing, badge.unknown) == (1, 1, 2, 1)
    assert badge.total == len(rows) == 5
    assert badge.protected == 1
    assert badge.unprotected == 4
    unknown_only = m.protection_badge([rows[4]])
    assert (unknown_only.protected, unknown_only.unknown, unknown_only.missing) == (0, 1, 0)
    pending_only = m.protection_badge([rows[1]])
    assert (pending_only.protected, pending_only.pending) == (0, 1)
    assert m.unprotected_count(()) == 0
    with pytest.raises(ValueError, match="counted once"):
        m.protection_badge([rows[0], rows[0]])
    with pytest.raises(TypeError, match="ProtectionView"):
        m.protection_badge([object()])


def check_badge_takes_live_rows_only(m: ModuleType) -> None:
    """A row that left LIVE after its own validation is still refused by the badge."""
    smuggled = _row("BTCUSDT", ProtectionState.VERIFIED, (_stop(42),))
    object.__setattr__(smuggled, "mode", RiskBook.PAPER)
    with pytest.raises(ValueError, match="never shown as his money"):
        m.protection_badge([smuggled])


def check_badge_matches_router_down_view(m: ModuleType) -> None:
    """The red badge is FN28's worst case: every position that is not VERIFIED.

    ``guard_view.RouterDownView.unprotected_count`` counts PENDING, MISSING and UNKNOWN, so the
    Trading Center badge and the router-down page show the same number for the same rows.
    """
    rows = _rows()
    badge = m.protection_badge(rows)
    view = RouterDownView(rows, 50, "fixture-v1")
    assert view.unprotected_count == 4
    assert badge.total - badge.protected == view.unprotected_count
    assert badge.unprotected == view.unprotected_count
    assert m.unprotected_count(rows) == view.unprotected_count
    failed_reads = (
        _row("BTCUSDT", ProtectionState.UNKNOWN, (), "the protection read failed"),
        _row("ETHUSDT", ProtectionState.UNKNOWN, (_stop(None),), "the protection read failed"),
    )
    failed_view = RouterDownView(failed_reads, 50, "fixture-v1")
    assert m.unprotected_count(failed_reads) == failed_view.unprotected_count == 2
    for row in rows:
        single = RouterDownView((row,), 50, "fixture-v1")
        assert m.unprotected_count((row,)) == single.unprotected_count
    assert m.unprotected_count(rows[1:2]) == 1
    assert m.unprotected_count(rows[:1]) == 0
    assert m.unprotected_count(()) == RouterDownView((), 50, "fixture-v1").unprotected_count == 0


def check_rings_refuse_a_paper_book(m: ModuleType) -> None:
    """A PAPER (or any non-LIVE) day loss, book metrics or fast budget never fills a Home ring.

    ``BookMetrics`` and ``FastBudget`` name no book, so each read carries its source and the
    ring refuses every source but LIVE, through every builder, ``home_rings`` and by hand; a
    missing read of a PAPER book is refused too, never shown as a LIVE dash.
    """
    metrics, budget = _metrics(), _budget(*USES)
    live_inputs = _ring_inputs(m, metrics=metrics, day_start="10000")
    others = [source for source in m.FigureSource if source is not m.FigureSource.LIVE]
    assert {book.value for book in NOT_LIVE_BOOKS} == {"PAPER", "SIMULATION", "BACKTEST"}
    assert len(others) == 7
    for source in (*NOT_LIVE_BOOKS, *others):
        with pytest.raises(ValueError, match="never shown as his money"):
            m.open_risk_ring(metrics, D("0.06"), FRESH, source=source)
        with pytest.raises(ValueError, match="never shown as his money"):
            m.fast_budget_ring(budget, FRESH, source=source)
        with pytest.raises(ValueError, match="never shown as his money"):
            m.daily_loss_ring(D("150"), D("0.03"), D("10000"), FRESH, source=source)
        with pytest.raises(ValueError, match="never shown as his money"):
            m.open_risk_ring(None, D("0.06"), FRESH, source=source)
        with pytest.raises(ValueError, match="never shown as his money"):
            m.fast_budget_ring(None, FRESH, source=source)
        for name in ("daily_source", "risk_source", "budget_source"):
            tainted = replace(live_inputs, **{name: source})
            with pytest.raises(ValueError, match="never shown as his money"):
                m.home_rings(tainted)
    for source in others:
        with pytest.raises(ValueError, match="never shown as his money"):
            m.LimitRing(
                D("600"), D("1200"), Fraction(1, 2), m.RingState.WITHIN, None, FRESH, source
            )
    with pytest.raises(TypeError, match="names its FigureSource"):
        m.LimitRing(D("600"), D("1200"), Fraction(1, 2), m.RingState.WITHIN, None, FRESH, LIVE)
    live = m.open_risk_ring(metrics, D("0.06"), FRESH, source=LIVE)
    assert live.source is m.FigureSource.LIVE
    assert (live.used, live.limit) == (D("600"), D("1200"))
    fast = m.fast_budget_ring(budget, FRESH, source=m.FigureSource.LIVE)
    assert (fast.loss.source, fast.trades.source) == (m.FigureSource.LIVE, m.FigureSource.LIVE)
    rings = m.home_rings(live_inputs)
    assert rings.open_risk.source is rings.daily_loss.source is m.FigureSource.LIVE


def check_million_card_refuses_a_paper_book(m: ModuleType) -> None:
    """A PAPER (or any non-LIVE) book's metrics and bases never fill the million card."""
    equity = _figure(m, "12500")
    metrics = _metrics(equity="12500", open_risk="250", gross="25000")
    inputs = _million_inputs(m)
    others = [source for source in m.FigureSource if source is not m.FigureSource.LIVE]
    for source in (*NOT_LIVE_BOOKS, *others):
        with pytest.raises(ValueError, match="never shown as his money"):
            m.million_card(equity, metrics, FRESH, inputs, book_source=source)
    card = m.million_card(equity, metrics, FRESH, inputs, book_source=LIVE)
    assert card.book_source is m.FigureSource.LIVE
    assert (str(card.risk), str(card.exposure)) == ("0.02", "2")
    shown = {field.name: getattr(card, field.name) for field in fields(m.MillionCard)}
    for source in others:
        tainted = {**shown, "book_source": source}
        with pytest.raises(ValueError, match="never shown as his money"):
            m.MillionCard(**tainted)
    a_book_not_a_source = {**shown, "book_source": LIVE}
    with pytest.raises(TypeError, match="FigureSource of its book"):
        m.MillionCard(**a_book_not_a_source)
    assert m.MillionCard(**shown) == card


CHECKS: tuple[Check, ...] = (
    check_daily_loss_ring_goldens,
    check_stale_ring_not_current,
    check_unknown_ring_has_no_number,
    check_unknown_stale_ring_not_current,
    check_ring_shape_refused,
    check_open_risk_ring_on_book_equity,
    check_fast_budget_rings,
    check_limit_names_follow_risk_limits,
    check_only_live_reaches_a_card,
    check_pre_key_card_holds_no_number,
    check_home_card_shown,
    check_benchmark_line_plain_parts,
    check_benchmark_policy_defaults,
    check_million_card_goldens,
    check_benchmark_never_an_account_figure,
    check_unprotected_badge,
    check_badge_takes_live_rows_only,
    check_badge_matches_router_down_view,
    check_rings_refuse_a_paper_book,
    check_million_card_refuses_a_paper_book,
)

# --- the faults -----------------------------------------------------------------------------------

UNKNOWN_CLAUSE: Change = ("self.state is not RingState.UNKNOWN and ", "")
AGE_CLAUSE: Change = (" and self.age.is_current", "")
DAY_START_OPEN_RISK: Change = (
    (
        "    risk = open_risk_ring(\n"
        "        inputs.metrics, inputs.max_open_risk_fraction, inputs.risk_age,"
        " source=inputs.risk_source\n"
        "    )\n"
    ),
    (
        "    risk = daily_loss_ring(\n"
        "        None if inputs.metrics is None else inputs.metrics.open_risk,\n"
        "        inputs.max_open_risk_fraction,\n"
        "        inputs.day_start_equity_usd,\n"
        "        inputs.risk_age,\n"
        "        source=inputs.risk_source,\n"
        "    )\n"
    ),
)
SHAPE_GUARD = "        if (self.state, self.reason, self.fraction) not in _shapes(used, limit):\n"
RING_ADMISSION: Change = (
    (
        "        if account_source(self.source) is not self.source:\n"
        '            raise TypeError("a ring names its FigureSource")\n'
    ),
    (
        "        if type(self.source) is not FigureSource:\n"
        '            raise TypeError("a ring names its FigureSource")\n'
    ),
)
MILLION_ADMISSION: Change = (
    "        if account_source(self.book_source) is not self.book_source:\n",
    "        if type(self.book_source) is not FigureSource:\n",
)

FAULTS: tuple[tuple[str, Check, tuple[Change, ...]], ...] = (
    (
        "the ring exactly at the cap reads WITHIN",
        check_daily_loss_ring_goldens,
        (("    if fraction >= 1:\n", "    if fraction > 1:\n"),),
    ),
    ("a stale ring is shown as current", check_stale_ring_not_current, (AGE_CLAUSE,)),
    (
        "a missing input is read as zero",
        check_unknown_ring_has_no_number,
        (
            (
                "    if spent is None or equity is None:\n",
                "    spent = Decimal(0) if spent is None else spent\n    if equity is None:\n",
            ),
        ),
    ),
    (
        "an UNKNOWN stale ring is shown as current",
        check_unknown_stale_ring_not_current,
        (UNKNOWN_CLAUSE, AGE_CLAUSE),
    ),
    (
        "a ring may disagree with its used and limit",
        check_ring_shape_refused,
        ((SHAPE_GUARD, "        if False:\n"),),
    ),
    (
        "the open-risk limit is taken from day-start equity",
        check_open_risk_ring_on_book_equity,
        (DAY_START_OPEN_RISK,),
    ),
    (
        "the fast loss cap is the bare fraction",
        check_fast_budget_rings,
        (("_exact(budget.loss_cap_usd)", "budget.daily_loss_fraction"),),
    ),
    (
        "the open-risk parameter drifts from the risk_limits field",
        check_limit_names_follow_risk_limits,
        (
            (
                "    max_open_risk_fraction: Decimal | None,\n",
                "    open_risk_fraction: Decimal | None,\n",
            ),
        ),
    ),
    (
        "a paper value is admitted to an account card",
        check_only_live_reaches_a_card,
        (
            (
                "    if value is not FigureSource.LIVE:\n",
                "    if value not in {FigureSource.LIVE, FigureSource.PAPER}:\n",
            ),
        ),
    ),
    (
        "a pre-key card holds a number",
        check_pre_key_card_holds_no_number,
        (('raise ValueError("a card before the venue key holds no number")', "return"),),
    ),
    (
        "a shown card loses its rings",
        check_home_card_shown,
        (("        if type(self.rings) is not HomeRings:\n", "        if False:\n"),),
    ),
    (
        "the daily percentage uses net itself instead of real day-start equity",
        check_benchmark_line_plain_parts,
        (
            (
                "_exact(Fraction(net) * 100 / Fraction(base))",
                "_exact(Fraction(net) * 100 / Fraction(net))",
            ),
        ),
    ),
    (
        "the daily percentage benchmark is changed",
        check_benchmark_policy_defaults,
        (
            (
                "BENCHMARK_DAILY_PCT: Final = Decimal(10)",
                "BENCHMARK_DAILY_PCT: Final = Decimal(3)",
            ),
        ),
    ),
    (
        "the drawdown is taken from the start equity",
        check_million_card_goldens,
        (
            (
                "1 - current / Fraction(inputs.peak_equity_usd)",
                "1 - current / Fraction(inputs.start_equity_usd)",
            ),
        ),
    ),
    (
        "a benchmark object becomes an account figure",
        check_benchmark_never_an_account_figure,
        (('        _money(self.value, "an account figure")\n', ""),),
    ),
    (
        "UNKNOWN protection is counted as protected",
        check_unprotected_badge,
        (
            (
                "        verified=states[ProtectionState.VERIFIED],\n",
                (
                    "        verified=states[ProtectionState.VERIFIED]"
                    " + states[ProtectionState.UNKNOWN],\n"
                ),
            ),
        ),
    ),
    (
        "a paper row reaches the badge",
        check_badge_takes_live_rows_only,
        (("        account_source(row.mode)\n", ""),),
    ),
    (
        "the red badge counts MISSING only",
        check_badge_matches_router_down_view,
        (
            (
                "        return self.pending + self.missing + self.unknown\n",
                "        return self.missing\n",
            ),
        ),
    ),
    (
        "a PAPER book's metrics reach a Home ring",
        check_rings_refuse_a_paper_book,
        (RING_ADMISSION,),
    ),
    (
        "a PAPER book's metrics reach the million card",
        check_million_card_refuses_a_paper_book,
        (MILLION_ADMISSION,),
    ),
)

EXTRA_FAULTS: tuple[tuple[str, Check, tuple[Change, ...]], ...] = (
    ("an UNKNOWN ring is shown as current", check_unknown_ring_has_no_number, (UNKNOWN_CLAUSE,)),
    (
        "a benchmark object fills a Home figure",
        check_benchmark_never_an_account_figure,
        (
            (
                "            if value is not None and type(value) is not AccountFigure:\n",
                "            if False:\n",
            ),
        ),
    ),
    (
        "the badge function counts MISSING only",
        check_badge_matches_router_down_view,
        (
            (
                "    return protection_badge(views).unprotected\n",
                "    return protection_badge(views).missing\n",
            ),
        ),
    ),
    (
        "a PAPER BookMetrics is relabelled LIVE in the open-risk ring",
        check_rings_refuse_a_paper_book,
        (
            (
                "    book = _source_of(source)\n    if metrics is None:\n",
                "    book = FigureSource.LIVE\n    if metrics is None:\n",
            ),
        ),
    ),
    (
        "a PAPER FastBudget is relabelled LIVE in the fast ring",
        check_rings_refuse_a_paper_book,
        (
            (
                "    book = _source_of(source)\n    checked = _age(age)\n",
                "    book = FigureSource.LIVE\n    checked = _age(age)\n",
            ),
        ),
    ),
    (
        "a PAPER day ledger is relabelled LIVE in the daily-loss ring",
        check_rings_refuse_a_paper_book,
        (
            (
                "    book = _source_of(source)\n    return _fraction_ring(used_usd,",
                "    book = FigureSource.LIVE\n    return _fraction_ring(used_usd,",
            ),
        ),
    ),
    (
        "a PAPER book is relabelled LIVE in the million card",
        check_million_card_refuses_a_paper_book,
        (
            (
                "    source = _source_of(book_source)\n",
                "    source = FigureSource.LIVE\n",
            ),
        ),
    ),
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_account)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: a loaded copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_account
    for check in CHECKS:
        check(copy)


@pytest.mark.parametrize(
    ("label", "check", "changes"),
    FAULTS + EXTRA_FAULTS,
    ids=[label for label, _, _ in FAULTS + EXTRA_FAULTS],
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, label: str, check: Check, changes: tuple[Change, ...]
) -> None:
    assert label
    check(portal_account)
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert [check for _, check, _ in FAULTS] == list(CHECKS)


def test_overlapping_guards_each_hold_alone(mutant: Mutant) -> None:
    """Lesson 46: an UNKNOWN ring on a STALE input has two guards (the UNKNOWN clause and the
    age clause of ``is_current``). Removing either one alone still refuses it as current, so
    neither single mutant can bite this control; only the combined fault above admits it."""
    check_unknown_stale_ring_not_current(mutant(UNKNOWN_CLAUSE))
    check_unknown_stale_ring_not_current(mutant(AGE_CLAUSE))
    _bites(check_unknown_stale_ring_not_current, mutant(UNKNOWN_CLAUSE, AGE_CLAUSE))


# --- the taint rule: no bench field in a core.sock request (PLAN FN3 :949) -----------------------


def _models_in(annotation: object) -> list[type[BaseModel]]:
    if (
        isinstance(annotation, type)
        and not get_args(annotation)
        and issubclass(annotation, BaseModel)
    ):
        return [annotation]
    return [model for arg in get_args(annotation) for model in _models_in(arg)]


def _bench_fields(models: Iterable[type[BaseModel]]) -> list[str]:
    """Every field (or alias) named bench* in the models and the models nested in them."""
    found: list[str] = []
    seen: set[type[BaseModel]] = set()
    pending = list(models)
    while pending:
        model = pending.pop()
        if model in seen:
            continue
        seen.add(model)
        for name, info in model.model_fields.items():
            labels = (name, info.alias or "")
            if any(label.lower().startswith("bench") for label in labels):
                found.append(f"{model.__name__}.{name}")
            pending.extend(_models_in(info.annotation))
    return sorted(found)


class _BenchTainted(BaseModel):
    verb: str
    bench_daily_pct: Decimal


class _Carrier(BaseModel):
    inner: _BenchTainted | None = None


def test_no_portal_request_model_carries_a_bench_field() -> None:
    models = get_args(admin_wire.PortalRequest)
    assert models
    assert all(issubclass(model, BaseModel) for model in models)
    assert _bench_fields(models) == []
    assert _bench_fields((*models, _Carrier)) == ["_BenchTainted.bench_daily_pct"]
