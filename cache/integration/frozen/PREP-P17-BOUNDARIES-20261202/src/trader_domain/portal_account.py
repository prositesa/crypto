"""The account display kernel of the portal's Home and Trading Center cards (P17 PLAN FN3); pure L0.

Owner document: .cache/p17-design/PLAN.md FN3 (the Home rings :929-930, the pre-key state :934,
the red badge :940, the benchmark card :942, the field pins and the taint rule :948-949, the
mutations :950) and law 6 (:662-667); docs/spec/master-prompt.md sections 46 and 62;
docs/spec/readme-answers.md (BENCHMARK-PERCENT-30M and RISK-LIMITS-USER, 2026-11-27). This is the
server-side display arithmetic of the account cards: no money figure is computed in JS beyond
display.

No I/O, no clock read, no configuration read and no authority. Every time is a millisecond input
and every amount a finite ``Decimal``. Arithmetic is exact (``Fraction``); a quotient leaves
through the portal_view rule (at least ``CALCULATION_PRECISION`` significant digits,
ROUND_HALF_EVEN), so a terminating result is exact. The inputs are existing L0 models, read only:
``portal_view``, ``risk_book.BookMetrics``, ``risk_aggregate.FastBudget``,
``risk_intent.RiskBook`` and ``guard_view.ProtectionView``.

Rings. A ``LimitRing`` is ``used`` of ``limit`` with the exact fraction ``used / limit``: WITHIN
below the limit, AT_OR_OVER from the limit on (``>=``, the comparison of each refusal it shows),
UNKNOWN with its reason when an input is missing (never 0) or the limit is absent or zero. A ring
is current only when it is not UNKNOWN and its input's ``AgeState`` is FRESH; a STALE or FUTURE
ring keeps its numbers, greyed, and is never shown as current (law 6).

* ``daily_loss_ring``: ``used_usd`` is the risk engine's nonnegative REALIZED day-loss amount,
  after realized fees and funding, against the effective daily-loss fraction of UTC day-start
  equity. Unrealized PnL and benchmark values never enter this ring. The caller supplies the
  measured risk result and effective limit; this display neither reimplements risk accounting
  nor makes a resume decision. A latched day remains a separate fact.
* ``open_risk_ring``: ``metrics.open_risk`` of ``max_open_risk_fraction x metrics.equity``, the
  LIMIT_OPEN_RISK rule of ``risk_book.cap_headroom``; never the day-start equity.
* ``fast_budget_ring``: ``FastBudget.day_loss_usd`` of ``loss_cap_usd`` and ``trades`` of
  ``max_trades`` (risk_aggregate refuses both with ``>=``).

The parameter names ``daily_loss_fraction`` and ``max_open_risk_fraction`` are the field names
of ``risk_limits.RiskLimitSet``; a test pins them.

Provenance. An account figure is his money: only the real venue account read (``LIVE``) is
admitted. PAPER, SIMULATION, BACKTEST, LAB, SHADOW, HYPOTHETICAL and BENCHMARK are refused with
``ValueError``, and so is every ``RiskBook`` member other than LIVE (law 6). ``BookMetrics``,
``FastBudget`` and the day ledger name no book of their own, so the caller names the source of
each read: every ring builder takes ``source`` (``RingInputs`` one per read, beside its age) and
``million_card`` takes ``book_source`` for its book metrics and bases. ``LimitRing`` and
``MillionCard`` keep that source and admit it in their own constructors, the one guard every path
passes through (a missing input of a PAPER book is refused too, never shown as a LIVE dash).

Pre-key. Before the venue key exists every account card is ``CardState.NO_KEY`` and holds no
number at all (``None``, never 0). The sentence shown in its place belongs to the i18n catalogue.

Benchmark, display only. ``BenchmarkPolicy`` defaults to 10 percent a day and 30,000,000 USD.
Each venue's line divides its actual net by its own UTC day-start equity. The total line uses
the actual total net and total day-start equity, never an average of venue percentages. Its
daily compounding point is that supplied real equity times 1.10; each new day is based on the
actual balance, never yesterday's hypothetical point. A missing or zero base has no percentage.
These values are display parts, with no trading progress or authority. The equity card shows
equity, target, distance, compounded growth from a given start, drawdown from a given peak,
risk, exposure and time in market. No benchmark type is ever accepted where an account figure is.

Badge. The red badge is the worst case of ``guard_view.RouterDownView.unprotected_count`` (FN28):
every open position that is not VERIFIED, so PENDING, MISSING and UNKNOWN all count and a book
whose protection reads all failed shows every position. ``ProtectionBadge`` keeps the three apart
as sub-counts; only VERIFIED is ever counted as protected.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final, Self

from trader_domain.guard_view import ProtectionState, ProtectionView
from trader_domain.portal_view import (
    CALCULATION_PRECISION,
    AgeState,
    FormattedNumber,
    NetPnl,
    fmt_signed,
)
from trader_domain.risk_aggregate import FastBudget
from trader_domain.risk_book import BookMetrics
from trader_domain.risk_intent import RiskBook

BENCHMARK_DAILY_PCT: Final = Decimal(10)
"""The daily percentage benchmark (2026-11-27); display only, never a guarantee."""
BENCHMARK_TARGET_USD: Final = Decimal(30_000_000)
"""The equity display benchmark (2026-11-27); never a promise."""


# ---------------------------------------------------------------------------------------------
# Exact values
# ---------------------------------------------------------------------------------------------


def _money(value: object, what: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{what} must be a native finite Decimal")
    return value


def _not_negative(value: object, what: str) -> Decimal:
    number = _money(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return number


def _positive(value: object, what: str) -> Decimal:
    number = _money(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return number


def _optional(value: object, what: str) -> Decimal | None:
    return None if value is None else _not_negative(value, what)


def _age(value: object) -> AgeState | None:
    if value is None:
        return None
    if type(value) is not AgeState:
        raise TypeError("an age is a native AgeState")
    return value


def _count(value: object, what: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{what} must be a native integer of at least {minimum}")
    return value


def _exact(value: Fraction) -> Decimal:
    """The portal_view display rule: exact when terminating, else ROUND_HALF_EVEN."""
    precision = max(
        CALCULATION_PRECISION,
        len(str(abs(value.numerator))),
        len(str(value.denominator)),
    )
    context = Context(prec=precision, rounding=ROUND_HALF_EVEN)
    return context.divide(Decimal(value.numerator), Decimal(value.denominator))


# ---------------------------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------------------------


class FigureSource(StrEnum):
    """Where a displayed figure comes from. Only LIVE, the real venue account read, is his money.

    The ``RiskBook`` members keep their own values here, so a book maps to its source by value.
    """

    LIVE = "LIVE"
    PAPER = "PAPER"
    SIMULATION = "SIMULATION"
    BACKTEST = "BACKTEST"
    LAB = "LAB"
    SHADOW = "SHADOW"
    HYPOTHETICAL = "HYPOTHETICAL"
    BENCHMARK = "BENCHMARK"


def _source_of(source: object) -> FigureSource:
    """The ``FigureSource`` a source names (a ``RiskBook`` by its value); nothing is admitted here.

    Raises:
        TypeError: ``source`` is neither a native ``FigureSource`` nor a native ``RiskBook``.
        ValueError: a ``RiskBook`` with no source of its value.
    """
    if type(source) is RiskBook:
        return FigureSource(source.value)
    if type(source) is not FigureSource:
        raise TypeError("an account figure names a FigureSource or a RiskBook")
    return source


def account_source(source: FigureSource | RiskBook) -> FigureSource:
    """Admit the source of an account-card figure: LIVE only (law 6).

    Raises:
        TypeError: ``source`` is neither a native ``FigureSource`` nor a native ``RiskBook``.
        ValueError: any other source (a paper, simulated, backtest, lab, shadow, hypothetical or
            benchmark figure), or a ``RiskBook`` with no source of its value.
    """
    value = _source_of(source)
    if value is not FigureSource.LIVE:
        raise ValueError(f"a {value.value} figure is never shown as his money")
    return value


@dataclass(frozen=True, slots=True)
class AccountFigure:
    """One figure of his account as read from the venue, with its age.

    Raises (on construction):
        ValueError: ``value`` is not a native finite ``Decimal`` (a benchmark object is not a
            figure), or ``source`` is not LIVE.
        TypeError: ``source`` is not a native ``FigureSource`` or ``age`` not an ``AgeState``.
    """

    value: Decimal
    source: FigureSource
    age: AgeState

    def __post_init__(self) -> None:
        _money(self.value, "an account figure")
        if account_source(self.source) is not self.source:
            raise TypeError("an account figure names its FigureSource")
        if type(self.age) is not AgeState:
            raise TypeError("an account figure carries its AgeState")

    @property
    def is_current(self) -> bool:
        """Only a FRESH figure is shown as current; STALE and FUTURE are greyed."""
        return self.age.is_current

    def text(self, places: int) -> FormattedNumber:
        """The display text through ``portal_view.fmt_signed``."""
        return fmt_signed(self.value, places)


# ---------------------------------------------------------------------------------------------
# Limit rings
# ---------------------------------------------------------------------------------------------


class RingState(StrEnum):
    WITHIN = "WITHIN"
    AT_OR_OVER = "AT_OR_OVER"
    UNKNOWN = "UNKNOWN"


class RingGap(StrEnum):
    """Why a ring is UNKNOWN; it is shown as a dash with this reason."""

    MISSING_INPUT = "MISSING_INPUT"
    ABSENT_LIMIT = "ABSENT_LIMIT"
    ZERO_LIMIT = "ZERO_LIMIT"


_Shape = tuple[RingState, RingGap | None, Fraction | None]


def _ring_state(fraction: Fraction) -> RingState:
    """AT_OR_OVER from the limit on (``>=``), WITHIN below it."""
    if fraction >= 1:
        return RingState.AT_OR_OVER
    return RingState.WITHIN


def _shapes(used: Decimal | None, limit: Decimal | None) -> frozenset[_Shape]:
    """The state, reason and fraction a ring of ``used`` and ``limit`` may have."""
    if used is None:
        return frozenset({(RingState.UNKNOWN, RingGap.MISSING_INPUT, None)})
    if limit is None:
        return frozenset(
            {
                (RingState.UNKNOWN, RingGap.MISSING_INPUT, None),
                (RingState.UNKNOWN, RingGap.ABSENT_LIMIT, None),
            }
        )
    if limit == 0:
        return frozenset({(RingState.UNKNOWN, RingGap.ZERO_LIMIT, None)})
    fraction = Fraction(used) / Fraction(limit)
    return frozenset({(_ring_state(fraction), None, fraction)})


@dataclass(frozen=True, slots=True)
class LimitRing:
    """``used`` of ``limit``, the exact ``fraction`` ``used / limit``, its age and its source.

    A missing ``used`` or ``limit`` is ``None``, never 0. The state follows from ``used`` and
    ``limit`` and cannot disagree with them; ``reason`` is set exactly when the state is UNKNOWN.
    ``source`` is the book the ring's read comes from: LIVE only, admitted here (law 6), so no
    PAPER metric or budget reaches a Home ring through any builder or by hand.

    Raises (on construction):
        ValueError: a negative or non-Decimal amount, a state, reason or fraction that does not
            follow from ``used`` and ``limit``, or a source that is not LIVE.
        TypeError: a state, reason, fraction, age or source of another type.
    """

    used: Decimal | None
    limit: Decimal | None
    fraction: Fraction | None
    state: RingState
    reason: RingGap | None
    age: AgeState | None
    source: FigureSource

    def __post_init__(self) -> None:
        if account_source(self.source) is not self.source:
            raise TypeError("a ring names its FigureSource")
        used = _optional(self.used, "used")
        limit = _optional(self.limit, "limit")
        if type(self.state) is not RingState:
            raise TypeError("a native RingState is required")
        if self.reason is not None and type(self.reason) is not RingGap:
            raise TypeError("a native RingGap is required")
        if self.fraction is not None and type(self.fraction) is not Fraction:
            raise TypeError("the fraction is a native Fraction")
        _age(self.age)
        if (self.state, self.reason, self.fraction) not in _shapes(used, limit):
            raise ValueError("the ring state does not follow from used and limit")

    @property
    def ratio(self) -> Decimal | None:
        """The fraction for display, through the portal_view rule; ``None`` when UNKNOWN."""
        return None if self.fraction is None else _exact(self.fraction)

    @property
    def is_current(self) -> bool:
        """Never current when UNKNOWN or when its input is not FRESH (law 6)."""
        return self.state is not RingState.UNKNOWN and self.age is not None and self.age.is_current


def _measured(
    used: Decimal, limit: Decimal | None, age: AgeState | None, source: FigureSource
) -> LimitRing:
    if limit is None:
        return LimitRing(used, None, None, RingState.UNKNOWN, RingGap.ABSENT_LIMIT, age, source)
    if limit == 0:
        return LimitRing(used, limit, None, RingState.UNKNOWN, RingGap.ZERO_LIMIT, age, source)
    fraction = Fraction(used) / Fraction(limit)
    return LimitRing(used, limit, fraction, _ring_state(fraction), None, age, source)


def _fraction_ring(
    used: Decimal | None,
    fraction: Decimal | None,
    base: Decimal | None,
    age: AgeState | None,
    source: FigureSource,
) -> LimitRing:
    """``used`` of ``fraction x base``; a missing input is UNKNOWN, never 0."""
    spent = _optional(used, "used")
    share = _optional(fraction, "the limit fraction")
    equity = _optional(base, "the limit base")
    checked = _age(age)
    limit = None if share is None or equity is None else _exact(Fraction(share) * Fraction(equity))
    if spent is None or equity is None:
        gap = RingGap.MISSING_INPUT
        return LimitRing(spent, limit, None, RingState.UNKNOWN, gap, checked, source)
    return _measured(spent, limit, checked, source)


def daily_loss_ring(
    used_usd: Decimal | None,
    daily_loss_fraction: Decimal | None,
    day_start_equity_usd: Decimal | None,
    age: AgeState | None,
    *,
    source: FigureSource | RiskBook,
) -> LimitRing:
    """The daily-loss ring: ``used_usd`` of ``daily_loss_fraction x day_start_equity_usd``.

    ``used_usd`` is the risk engine's nonnegative REALIZED day loss after realized costs and
    funding, excluding unrealized PnL; the fraction is the effective one. A missing input is
    UNKNOWN, never 0. ``source`` is the book of the day ledger read.

    Raises:
        ValueError: ``source`` is not LIVE (the ring refuses it).
    """
    book = _source_of(source)
    return _fraction_ring(used_usd, daily_loss_fraction, day_start_equity_usd, age, book)


def open_risk_ring(
    metrics: BookMetrics | None,
    max_open_risk_fraction: Decimal | None,
    age: AgeState | None,
    *,
    source: FigureSource | RiskBook,
) -> LimitRing:
    """The open-risk ring: ``metrics.open_risk`` of ``max_open_risk_fraction x metrics.equity``.

    ``source`` is the book ``metrics`` were read from (``BookMetrics`` names none).

    Raises:
        TypeError: ``metrics`` is not a native ``BookMetrics``.
        ValueError: ``source`` is not LIVE (the ring refuses it).
    """
    book = _source_of(source)
    if metrics is None:
        return _fraction_ring(None, max_open_risk_fraction, None, age, book)
    if type(metrics) is not BookMetrics:
        raise TypeError("the open-risk ring reads a native BookMetrics")
    return _fraction_ring(metrics.open_risk, max_open_risk_fraction, metrics.equity, age, book)


@dataclass(frozen=True, slots=True)
class FastBudgetRing:
    """The fast budget: its day loss of the loss cap, and its trades of ``max_trades``."""

    loss: LimitRing
    trades: LimitRing

    def __post_init__(self) -> None:
        if type(self.loss) is not LimitRing or type(self.trades) is not LimitRing:
            raise TypeError("the fast budget holds two LimitRing")

    @property
    def is_current(self) -> bool:
        return self.loss.is_current and self.trades.is_current


def fast_budget_ring(
    budget: FastBudget | None, age: AgeState | None, *, source: FigureSource | RiskBook
) -> FastBudgetRing:
    """``budget.day_loss_usd`` of ``budget.loss_cap_usd`` and ``budget.trades`` of ``max_trades``.

    ``source`` is the book ``budget`` was read from (``FastBudget`` names none).

    Raises:
        TypeError: ``budget`` is not a native ``FastBudget``.
        ValueError: ``source`` is not LIVE (each ring refuses it).
    """
    book = _source_of(source)
    checked = _age(age)
    if budget is None:
        gap = RingGap.MISSING_INPUT
        missing = LimitRing(None, None, None, RingState.UNKNOWN, gap, checked, book)
        return FastBudgetRing(loss=missing, trades=missing)
    if type(budget) is not FastBudget:
        raise TypeError("the fast-budget ring reads a native FastBudget")
    loss = _measured(budget.day_loss_usd, _exact(budget.loss_cap_usd), checked, book)
    trades = _measured(Decimal(budget.trades), Decimal(budget.max_trades), checked, book)
    return FastBudgetRing(loss=loss, trades=trades)


@dataclass(frozen=True, slots=True, kw_only=True)
class RingInputs:
    """The raw inputs of the three Home rings, each with the age and the source of its own read.

    ``day_loss_usd`` is the risk engine's realized day loss, excluding unrealized PnL.
    The source is the book the read comes from; ``home_rings`` refuses any but LIVE.
    """

    day_loss_usd: Decimal | None
    daily_loss_fraction: Decimal | None
    day_start_equity_usd: Decimal | None
    daily_age: AgeState | None
    daily_source: FigureSource | RiskBook
    metrics: BookMetrics | None
    max_open_risk_fraction: Decimal | None
    risk_age: AgeState | None
    risk_source: FigureSource | RiskBook
    budget: FastBudget | None
    budget_age: AgeState | None
    budget_source: FigureSource | RiskBook


@dataclass(frozen=True, slots=True, kw_only=True)
class HomeRings:
    """The Home rings: the daily loss, the open risk and the fast budget, each of a LIVE read."""

    daily_loss: LimitRing
    open_risk: LimitRing
    fast_budget: FastBudgetRing

    def __post_init__(self) -> None:
        if type(self.daily_loss) is not LimitRing or type(self.open_risk) is not LimitRing:
            raise TypeError("the daily-loss and open-risk rings are LimitRing")
        if type(self.fast_budget) is not FastBudgetRing:
            raise TypeError("the fast budget is a FastBudgetRing")


def home_rings(inputs: RingInputs) -> HomeRings:
    """The three Home rings, each on its own base (the open risk on the book's equity).

    Raises:
        TypeError: ``inputs`` is not a native ``RingInputs``.
        ValueError: a read whose source is not LIVE.
    """
    if type(inputs) is not RingInputs:
        raise TypeError("the Home rings read a native RingInputs")
    daily = daily_loss_ring(
        inputs.day_loss_usd,
        inputs.daily_loss_fraction,
        inputs.day_start_equity_usd,
        inputs.daily_age,
        source=inputs.daily_source,
    )
    risk = open_risk_ring(
        inputs.metrics, inputs.max_open_risk_fraction, inputs.risk_age, source=inputs.risk_source
    )
    fast = fast_budget_ring(inputs.budget, inputs.budget_age, source=inputs.budget_source)
    return HomeRings(daily_loss=daily, open_risk=risk, fast_budget=fast)


# ---------------------------------------------------------------------------------------------
# The Home card and its pre-key state
# ---------------------------------------------------------------------------------------------


class CardState(StrEnum):
    """NO_KEY: the venue key does not exist yet, so the card holds no number at all."""

    NO_KEY = "NO_KEY"
    SHOWN = "SHOWN"


@dataclass(frozen=True, slots=True, kw_only=True)
class HomeCard:
    """The account figures and rings of the Home page.

    NO_KEY holds nothing but its state. SHOWN holds ``AccountFigure`` values (a missing one is
    ``None``, listed by ``gaps``) and its ``HomeRings``; every figure and every ring admitted its
    own source as LIVE when it was built.

    Raises (on construction):
        ValueError: a NO_KEY card with any figure or ring.
        TypeError: a field of another type (a benchmark object is never a figure).
    """

    state: CardState
    available: AccountFigure | None = None
    wallet: AccountFigure | None = None
    margin_balance: AccountFigure | None = None
    unrealized: AccountFigure | None = None
    today_net: AccountFigure | None = None
    rings: HomeRings | None = None

    def __post_init__(self) -> None:
        if type(self.state) is not CardState:
            raise TypeError("a native CardState is required")
        if self.state is CardState.NO_KEY:
            if self.rings is not None or any(value is not None for _, value in self.figures):
                raise ValueError("a card before the venue key holds no number")
            return
        for name, value in self.figures:
            if value is not None and type(value) is not AccountFigure:
                raise TypeError(f"{name} must be an AccountFigure")
        if type(self.rings) is not HomeRings:
            raise TypeError("a shown card carries its HomeRings")

    @classmethod
    def no_key(cls) -> Self:
        """The card before the venue key exists: no number at all."""
        return cls(state=CardState.NO_KEY)

    @property
    def figures(self) -> tuple[tuple[str, AccountFigure | None], ...]:
        """The account figures by name, in display order."""
        return (
            ("available", self.available),
            ("wallet", self.wallet),
            ("margin_balance", self.margin_balance),
            ("unrealized", self.unrealized),
            ("today_net", self.today_net),
        )

    @property
    def gaps(self) -> tuple[str, ...]:
        """The figures a SHOWN card lacks; each is a dash with reason MISSING_INPUT."""
        if self.state is CardState.NO_KEY:
            return ()
        return tuple(name for name, value in self.figures if value is None)


# ---------------------------------------------------------------------------------------------
# The benchmark, display only
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BenchmarkPolicy:
    """The percentage and equity benchmarks; display only (law 6)."""

    daily_pct: Decimal = BENCHMARK_DAILY_PCT
    target_usd: Decimal = BENCHMARK_TARGET_USD

    def __post_init__(self) -> None:
        _positive(self.daily_pct, "daily_pct")
        _positive(self.target_usd, "target_usd")


DEFAULT_BENCHMARK: Final = BenchmarkPolicy()
"""The plan values; a registered ``bench.*`` key replaces its default here."""


@dataclass(frozen=True, slots=True)
class BenchmarkLine:
    """A venue or total's real net and day-start percentage beside the display benchmark.

    Missing equity leaves both derived values absent. Zero equity has no defined percentage;
    its compounding point remains zero. No benchmark value affects a risk ring or order.
    """

    net: Decimal
    net_text: FormattedNumber
    age: AgeState
    day_start_equity_usd: Decimal | None
    result_pct: Decimal | None
    daily_pct: Decimal
    next_equity_usd: Decimal | None

    def __post_init__(self) -> None:
        _money(self.net, "net")
        if type(self.net_text) is not FormattedNumber:
            raise TypeError("net_text is a FormattedNumber")
        if type(self.age) is not AgeState:
            raise TypeError("the net carries its AgeState")
        _optional(self.day_start_equity_usd, "day_start_equity_usd")
        if self.result_pct is not None:
            _money(self.result_pct, "result_pct")
        _positive(self.daily_pct, "daily_pct")
        _optional(self.next_equity_usd, "next_equity_usd")
        if self.day_start_equity_usd is None:
            if self.result_pct is not None or self.next_equity_usd is not None:
                raise ValueError("a missing day-start equity has no derived benchmark values")
        else:
            if self.next_equity_usd is None:
                raise ValueError("a measured day-start equity has a compounding point")
            if self.day_start_equity_usd == 0 and self.result_pct is not None:
                raise ValueError("a zero day-start equity has no defined percentage")
            if self.day_start_equity_usd > 0 and self.result_pct is None:
                raise ValueError("a positive day-start equity has a result percentage")

    @property
    def is_current(self) -> bool:
        return self.age.is_current and self.result_pct is not None


def benchmark_line(
    today: NetPnl,
    source: FigureSource | RiskBook,
    age: AgeState,
    *,
    day_start_equity_usd: Decimal | None,
    places: int,
    policy: BenchmarkPolicy = DEFAULT_BENCHMARK,
) -> BenchmarkLine:
    """The daily line for one venue, or the actual summed net and equity of all venues.

    ``day_start_equity_usd`` is that same scope's real equity at 00:00 UTC. ``age`` covers
    both input reads. The compounding display restarts from each day's actual equity.

    Raises:
        ValueError: ``source`` is not LIVE (only his real net is shown beside the benchmark).
        TypeError: ``today`` is not a ``NetPnl`` or ``policy`` not a ``BenchmarkPolicy``.
    """
    account_source(source)
    if type(today) is not NetPnl:
        raise TypeError("today's net is a native NetPnl")
    if type(policy) is not BenchmarkPolicy:
        raise TypeError("policy must be a BenchmarkPolicy")
    net = today.net
    base = _optional(day_start_equity_usd, "day_start_equity_usd")
    result_pct = None if base is None or base == 0 else _exact(Fraction(net) * 100 / Fraction(base))
    next_equity = (
        None if base is None else _exact(Fraction(base) * (1 + Fraction(policy.daily_pct) / 100))
    )
    return BenchmarkLine(
        net=net,
        net_text=fmt_signed(net, places),
        age=age,
        day_start_equity_usd=base,
        result_pct=result_pct,
        daily_pct=policy.daily_pct,
        next_equity_usd=next_equity,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MillionInputs:
    """The caller-given bases of the million card: start and peak equity, and time in market.

    Their book is the ``book_source`` that ``million_card`` admits with them.
    """

    start_equity_usd: Decimal
    peak_equity_usd: Decimal
    in_market_ms: int
    window_ms: int

    def __post_init__(self) -> None:
        _positive(self.start_equity_usd, "start_equity_usd")
        _positive(self.peak_equity_usd, "peak_equity_usd")
        window = _count(self.window_ms, "window_ms", minimum=1)
        if _count(self.in_market_ms, "in_market_ms", minimum=0) > window:
            raise ValueError("in_market_ms cannot exceed window_ms")


@dataclass(frozen=True, slots=True, kw_only=True)
class MillionCard:
    """The 30,000,000 USD equity benchmark card (2026-11-27), display only.

    ``distance_usd`` is ``target_usd - equity`` (zero or below once reached); ``growth`` is
    ``equity / start - 1``; ``drawdown`` is ``max(0, 1 - equity / peak)`` (the rule of
    ``risk_state.NavLedger.drawdown``); ``risk`` and ``exposure`` are ``open_risk`` and ``gross``
    over the book's ``equity``; ``time_in_market`` is ``in_market_ms / window_ms``. Each ratio is
    a plain ratio; multiply by 100 only when displaying percent. ``book_source`` is the book of
    the metrics and of the start and peak bases: LIVE only, admitted here (law 6).

    Raises (on construction):
        ValueError: a ``book_source`` that is not LIVE, or an amount that breaks these rules.
        TypeError: a field of another type.
    """

    equity: AccountFigure
    target_usd: Decimal
    distance_usd: Decimal
    growth: Decimal
    drawdown: Decimal
    risk: Decimal
    exposure: Decimal
    time_in_market: Decimal
    book_age: AgeState
    book_source: FigureSource

    def __post_init__(self) -> None:
        if type(self.equity) is not AccountFigure:
            raise TypeError("the million card shows his live equity figure")
        if account_source(self.book_source) is not self.book_source:
            raise TypeError("the million card names the FigureSource of its book")
        target = _positive(self.target_usd, "target_usd")
        _money(self.growth, "growth")
        for value, what in (
            (self.drawdown, "drawdown"),
            (self.risk, "risk"),
            (self.exposure, "exposure"),
            (self.time_in_market, "time_in_market"),
        ):
            _not_negative(value, what)
        distance = Fraction(_money(self.distance_usd, "distance_usd"))
        if distance != Fraction(target) - Fraction(self.equity.value):
            raise ValueError("distance_usd is target_usd minus equity")
        if type(self.book_age) is not AgeState:
            raise TypeError("the book metrics carry their AgeState")

    @property
    def is_current(self) -> bool:
        return self.equity.is_current and self.book_age.is_current


def million_card(
    equity: AccountFigure,
    metrics: BookMetrics,
    book_age: AgeState,
    inputs: MillionInputs,
    policy: BenchmarkPolicy = DEFAULT_BENCHMARK,
    *,
    book_source: FigureSource | RiskBook,
) -> MillionCard:
    """The million card of his live ``equity``, the book ``metrics`` and the given bases.

    ``book_source`` is the book ``metrics`` and ``inputs`` were read from (neither names one).

    Raises:
        TypeError: an argument of another type (a benchmark object is never his equity).
        ValueError: a book equity not above zero, a negative open risk or gross, or a
            ``book_source`` that is not LIVE (the card refuses it).
    """
    if type(equity) is not AccountFigure:
        raise TypeError("the million card reads his live equity figure")
    if type(metrics) is not BookMetrics:
        raise TypeError("the million card reads a native BookMetrics")
    if type(inputs) is not MillionInputs or type(policy) is not BenchmarkPolicy:
        raise TypeError("the million card reads MillionInputs and a BenchmarkPolicy")
    source = _source_of(book_source)
    book = Fraction(_positive(metrics.equity, "the book equity"))
    current = Fraction(equity.value)
    return MillionCard(
        equity=equity,
        target_usd=policy.target_usd,
        distance_usd=_exact(Fraction(policy.target_usd) - current),
        growth=_exact(current / Fraction(inputs.start_equity_usd) - 1),
        drawdown=_exact(max(Fraction(0), 1 - current / Fraction(inputs.peak_equity_usd))),
        risk=_exact(Fraction(_not_negative(metrics.open_risk, "open risk")) / book),
        exposure=_exact(Fraction(_not_negative(metrics.gross, "gross")) / book),
        time_in_market=_exact(Fraction(inputs.in_market_ms, inputs.window_ms)),
        book_age=book_age,
        book_source=source,
    )


# ---------------------------------------------------------------------------------------------
# The unprotected badge
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ProtectionBadge:
    """The open LIVE positions by protection state; only VERIFIED is protected.

    ``unprotected`` is every other position (PENDING, MISSING and UNKNOWN), the worst-case total
    of ``guard_view.RouterDownView.unprotected_count``; the three stay apart as sub-counts.
    """

    verified: int
    pending: int
    missing: int
    unknown: int

    def __post_init__(self) -> None:
        for value, what in (
            (self.verified, "verified"),
            (self.pending, "pending"),
            (self.missing, "missing"),
            (self.unknown, "unknown"),
        ):
            _count(value, what, minimum=0)

    @property
    def total(self) -> int:
        return self.verified + self.pending + self.missing + self.unknown

    @property
    def protected(self) -> int:
        """VERIFIED only: PENDING and UNKNOWN are never counted as protected."""
        return self.verified

    @property
    def unprotected(self) -> int:
        """Every position that is not VERIFIED: PENDING, MISSING and UNKNOWN (worst case)."""
        return self.pending + self.missing + self.unknown


def protection_badge(views: Iterable[ProtectionView]) -> ProtectionBadge:
    """Count the open LIVE positions by protection state, each position once.

    Raises:
        TypeError: a row that is not a native ``ProtectionView``.
        ValueError: a row whose book is not LIVE, or a position listed twice.
    """
    rows = tuple(views)
    for row in rows:
        if type(row) is not ProtectionView:
            raise TypeError("every badge row is a ProtectionView")
        account_source(row.mode)
    if len({row.instrument for row in rows}) != len(rows):
        raise ValueError("a position is counted once")
    states = Counter(row.state for row in rows)
    return ProtectionBadge(
        verified=states[ProtectionState.VERIFIED],
        pending=states[ProtectionState.PENDING],
        missing=states[ProtectionState.MISSING],
        unknown=states[ProtectionState.UNKNOWN],
    )


def unprotected_count(views: Iterable[ProtectionView]) -> int:
    """The red badge: every position that is not VERIFIED (PENDING, MISSING or UNKNOWN).

    The same worst case as ``guard_view.RouterDownView.unprotected_count``, so the Trading Center
    badge and the FN28 router-down page never disagree; the sub-counts are on ``ProtectionBadge``.
    """
    return protection_badge(views).unprotected
