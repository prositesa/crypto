"""OP18 / PM-7 BTC-shock day: break-even of a multi-long cluster and regime STRESS hysteresis on the
CAPTURED FX-4 crash days.

Owner document: the Phase 10-11 plan (.cache/p10-design/PLAN.md): OP15 PM-7 ("BTC SHOCK_DOWN with
>= 2 longs in one cluster: longs at +1R or better move to break-even; the others are unchanged;
never widen"), OP16 test "BTC-shock break-even", OP17 ReviewDue events ("the symbol's regime flips;
a BTC shock", deduplicated 30 min per position) and the OP18 assertion "the regime reaches STRESS
with hysteresis"; the LE8 hysteresis of ``regime_v1`` (its docstring); the FX-4 README of
tests/unit/scanner/data.

Inputs (CAPTURED, read-only; nothing is copied and no data file is added):

* the FX-4 trade 1m rows ``[open_ms, c, q]`` of X-M1 (2020-03-12), X-M2 (2021-05-19) and X-M3
  (2025-10-10), read through ``goldens.fx4_rows``;
* BTC state: the product ``BtcStateMachine`` fed every BTCUSDT row (the warm-up day, then the
  window) exactly as ``runs.btc_fx4`` feeds it; its changes are asserted equal to
  ``btc_fx4_expected.json`` before any reading is used;
* regime: the product ``regime_v1`` STRESS steps on BTCUSDT 15m closes exactly as
  ``runs.regime_fx4_stress`` makes them (a 1h step at each whole hour, no context); its transitions
  are asserted equal to ``regime_fx4_expected.json`` before any flip is noticed.

SYNTHETIC (labelled): the positions, their entries, stops, quantities and ATR (1.5 % of the entry),
and the marks. The marks are the CAPTURED 1m trade closes, a simplification: the tracked fixture
has no alt markPriceKlines. The liquidation facts are absent on purpose: each evaluation's facts
are ``make_facts`` plus ``ClusterBinding.manage_facts`` (SYNTHETIC), not the product
``manage_facts.assemble_facts``, so PM-1 sees no liquidation price and notes LIQUIDATION_UNKNOWN at
every evaluation (PM-1 is not in scope here; PM-7 does not read it). Each day holds, at the real
price scale of its coins:

* AHEAD longs: at +1R or better at the first SHOCK_DOWN, their MFE below the 2R plain break-even
  trigger until then, so a move is PM-7's alone (entries below the window: carried in);
* BEHIND longs: opened at the captured close of the fill minute, below +1R at every SHOCK_DOWN of
  the drive;
* TWIN: a copy of the AHEAD ETHUSDT long held in a second P4 book, where it is the only long of its
  cluster (the one-long control cluster: every input but the cluster is the AHEAD long's);
* SHORT: one BTCUSDT short of the cluster, itself at +1R or better at the first shock.

X-M1 lists two alts of the P4 test matrix (ETH, XRP), so its cluster holds two alt longs (PM-7's
boundary); X-M2 and X-M3 hold four (AVAX, ETH, SOL, XRP). BNB, LINK and DOGE have no cluster in that
matrix (``book_support.CLUSTERS``) and hold no position here. Declared deviation: the slice asked
for at least three alt longs on every day; X-M1 has two because the data forces it (SOL and AVAX
are not in the 2020-03-12 fixture, and BNB and LINK are outside the matrix,
``book_support.CRYPTO``), which gives PM-7's exact boundary, a cluster of two longs.

Cluster facts come from ``manage_cluster.bind_cluster`` on real P4 books built with the builders of
``test_cluster_binding`` (``Leg``, ``book_of``, ``bound``): book A holds the AHEAD and BEHIND longs
and the SHORT, book B the TWIN. These books are the round-price mirror of the holdings (entry 100,
stop 5 away): ``bind_cluster`` reads their coins and sides for ``cluster_longs`` and their risk for
the cap, which no book here reaches (no drift, no reduction).

What runs: the real ``PositionManager`` with the in-memory journal of ``test_manager_runtime``, an
in-test risk port approving every journalled reducing intent, and ``_Venue``, a venue double that
places each stop move at once (it confirms the stop it placed) and fills an exchange stop the mark
reaches; the real ``ReviewDue`` with the store of ``test_review_due``. One clock: the real
``ManualClock`` moved to each captured minute (no real wait, no busy spin; every loop is bounded by
the captured day).

* The drive: the manager evaluates every holding at every minute from the fill (8 minutes before
  the first SHOCK_DOWN, where X-M1's window opens) to the end of that first SHOCK_DOWN run, with
  ``btc_shock_down`` from the product reading.
* The review day: the queue observes each holding at the fill, gets a BTC_SHOCK notice for every
  open holding at every SHOCK_DOWN minute and a REGIME_FLIP notice at every STRESS transition, until
  the earlier of the end of the 24 h hold and the end of the captured window (X-M1: the hold, 24 h;
  X-M2 and X-M3: the window, 16 h and 10 h 10 min after the fill); a holding whose exchange stop
  the captured mark reaches is filled by the venue and observed closed. ``run_once`` is never
  called: no review is reserved and no quota is spent (the miss and alert paths belong to another
  slice).

SYNTHETIC driver simplifications (labelled; the driver, not product code, picks who gets which
notice):

* A STRESS flip of BTCUSDT (the only regime stepped here) is noticed to every open holding, while
  OP17 wakes a position when "the symbol's regime flips"; no alt regime is read. On all three days
  only the BTCUSDT short is still open at a flip (see PINS), so the flips reach the short alone.
* Only SHOCK_DOWN minutes send BTC_SHOCK notices; SHOCK_UP minutes (X-M1 has some in its review
  day) send none, while OP17 says "a BTC shock".

Assertions, each a plain ``check_*`` with an in-test mutant below that turns it RED (lesson 81):
``check_btc_inputs``, ``check_regime_inputs``, ``check_stress_hysteresis`` (its mutant is the
product classifier with a shorter ``RegimeParams.min_dwell_ms``; two edits of the product's output
are extra cases), ``check_pm7_shock_tightens``, ``check_others_unchanged``, ``check_never_widens``,
``check_review_wakes``, ``check_regime_flip_notices`` and ``check_exercised`` (the pins of what each
day exercised, so no check passes vacuously). Lines that hold by construction of the driver are
labelled invariants in their check, not controls.

Not here: the BTC-shock veto on new alt longs is entry-side (Phase 10 OP2/OP11) and is NOT built
here. HOST evidence only: no SimExchange, no router, not OP18 acceptance.
"""

import asyncio
import math
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from functools import cache
from itertools import count, pairwise
from typing import Any, Final

import pytest

from tests.integration.campaigns.test_crash_day_faults import _ExchangeClock
from tests.unit.position.support import make_facts, make_filters, make_profile
from tests.unit.position.test_cluster_binding import Leg, book_of, bound
from tests.unit.position.test_manager_runtime import INTERVAL_NS as STOP_INTERVAL_NS
from tests.unit.position.test_manager_runtime import _Journal
from tests.unit.position.test_review_due import INTERVAL_NS as REVIEW_INTERVAL_NS
from tests.unit.position.test_review_due import TIMEOUT_NS as REVIEW_TIMEOUT_NS
from tests.unit.position.test_review_due import _Store
from tests.unit.risk.support import intent_document, make_verdict
from tests.unit.scanner.oracles.goldens import FX4_DAYS, fx4_rows, load_expected, quarter_bars
from tests.unit.scanner.runs import HOUR_MS, QUARTER_MS
from tests.unit.scanner.support import MINUTE_MS, candle, minute_candle
from trader.plans import review as review_module
from trader.plans.review import ReviewDue, ReviewPosition, ReviewQueueState, ReviewWake
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain import manage_eval
from trader_domain.btc_state import BtcState, BtcStateMachine
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_cluster import ClusterBinding, member_key
from trader_domain.manage_vocab import (
    REASON_CATEGORY,
    BreakEvenSpec,
    ExitCategory,
    HoldNote,
    ManageAction,
    ManageDecision,
    ManageReason,
    ManageStep,
    TimeStopSpec,
    TrailSpec,
)
from trader_domain.regime_v1 import (
    RegimeContext,
    RegimeParams,
    classify_close,
    new_quarter_series,
    new_regime_state,
    quarter_moves_of,
)
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_money import FundingModel
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import FeasibilityAnswer, VerdictDecision

D = Decimal
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
X_M1: Final = FX4_DAYS[0]
X_M2: Final = FX4_DAYS[1]
X_M3: Final = FX4_DAYS[2]
MUTANT_DAY: Final = X_M3
"""The mutants run on X-M3, the shortest captured window (each of them bites there, see PINS)."""
SHOCK_DOWN: Final = BtcState.SHOCK_DOWN.value
STRESS: Final = "STRESS"
ENTER: Final = "ENTER"
EXIT: Final = "EXIT"
WINDOW_SYMBOL: Final = "ETHUSDT"
"""Listed on every FX-4 day; its rows are the captured window (BTCUSDT also carries a warm-up)."""

AHEAD: Final = "AHEAD"
BEHIND: Final = "BEHIND"
TWIN: Final = "TWIN"
SHORT_ROLE: Final = "SHORT"

FILL_LEAD_MS: Final = 8 * MINUTE_MS
"""The fill: 8 minutes before the first SHOCK_DOWN (where X-M1's captured window opens)."""
HOLD_NS: Final = 24 * 3600 * NS_PER_S
"""SYNTHETIC day-long hard hold, so the review day covers the STRESS transitions; the review day
runs to the earlier of its end and the end of the captured window (module docstring)."""
HOLD_MS: Final = HOLD_NS // NS_PER_MS
DAY_HOLD: Final = TimeStopSpec(
    hard_hold_ns=HOLD_NS, soft_fraction=D("0.5"), soft_mfe_r=D("0.5"), expiry_close_ns=None
)
LATE_BREAK_EVEN: Final = BreakEvenSpec(trigger_r=D(2))
"""The PM-2 trigger at its 2R maximum, so a +1R tightening is the cluster rule's alone."""
QUIET: Final = TrailSpec(exchange_trail=False)
ATR_SHARE: Final = D("0.015")
"""SYNTHETIC ATR: 1.5 % of the entry, fixed for the day."""
COST_RT: Final = D("0.0012")
SPREAD: Final = D("0.0001")
BOOK_UNITS: Final = D("2.000")
"""Each leg of the round-price P4 mirror books: a risk of 10 USD, far below the 100 USD cap."""
REVIEW_CAP: Final = 24
"""The daily review cap of ``test_review_due``'s queue; nothing is reserved here."""

PM7_MIN_LONGS: Final = 2
"""The oracle's PM-7 (plan OP15): BTC SHOCK_DOWN acts with >= 2 longs in one cluster."""
ONE_R: Final = Fraction(1)
DEDUPE_NS: Final = 30 * 60 * NS_PER_S
"""The oracle's OP17 dedupe: events wake a position at most once per 30 min."""


@dataclass(frozen=True, slots=True)
class Holding:
    """One SYNTHETIC position (module docstring): its role, symbol, side, entry, one R (the
    distance to the entry stop) and quantity, at the real price scale of its day."""

    role: str
    symbol: str
    side: PositionDirection
    entry: Decimal
    risk: Decimal
    quantity: Decimal

    @property
    def label(self) -> str:
        return f"{self.role}:{self.symbol}"

    @property
    def sign(self) -> int:
        return 1 if self.side is LONG else -1

    @property
    def stop(self) -> Decimal:
        return self.entry - self.sign * self.risk

    @property
    def atr(self) -> Decimal:
        return self.entry * ATR_SHARE

    @property
    def coin(self) -> str:
        return self.symbol.removesuffix("USDT")


HOLDINGS: Final = {
    X_M1: (
        Holding(AHEAD, "ETHUSDT", LONG, D("186.00"), D("5.00"), D("0.300")),
        Holding(BEHIND, "XRPUSDT", LONG, D("0.2077"), D("0.0100"), D("300.000")),
        Holding(TWIN, "ETHUSDT", LONG, D("186.00"), D("5.00"), D("0.300")),
        Holding(SHORT_ROLE, "BTCUSDT", SHORT, D("7960.00"), D("60.00"), D("0.010")),
    ),
    X_M2: (
        Holding(AHEAD, "ETHUSDT", LONG, D("3150.00"), D("120.00"), D("0.300")),
        Holding(AHEAD, "SOLUSDT", LONG, D("52.0000"), D("2.4000"), D("20.000")),
        Holding(BEHIND, "AVAXUSDT", LONG, D("36.8080"), D("2.0000"), D("25.000")),
        Holding(BEHIND, "XRPUSDT", LONG, D("1.5767"), D("0.0700"), D("600.000")),
        Holding(TWIN, "ETHUSDT", LONG, D("3150.00"), D("120.00"), D("0.300")),
        Holding(SHORT_ROLE, "BTCUSDT", SHORT, D("42300.00"), D("500.00"), D("0.020")),
    ),
    X_M3: (
        Holding(AHEAD, "ETHUSDT", LONG, D("4200.00"), D("80.00"), D("0.300")),
        Holding(AHEAD, "SOLUSDT", LONG, D("216.0000"), D("4.0000"), D("5.000")),
        Holding(BEHIND, "AVAXUSDT", LONG, D("28.1500"), D("1.0000"), D("40.000")),
        Holding(BEHIND, "XRPUSDT", LONG, D("2.8174"), D("0.1000"), D("400.000")),
        Holding(TWIN, "ETHUSDT", LONG, D("4200.00"), D("80.00"), D("0.300")),
        Holding(SHORT_ROLE, "BTCUSDT", SHORT, D("122000.00"), D("1100.00"), D("0.010")),
    ),
}
"""The SYNTHETIC holdings of each day (module docstring), entries and stops on the captured tick."""

_CLUSTER_OF_FOUR: Final = {
    "AHEAD:ETHUSDT": 4,
    "AHEAD:SOLUSDT": 4,
    "BEHIND:AVAXUSDT": 4,
    "BEHIND:XRPUSDT": 4,
    "TWIN:ETHUSDT": 1,
    "SHORT:BTCUSDT": 4,
}
_FOUR_CLOSED: Final = (
    "AHEAD:ETHUSDT",
    "AHEAD:SOLUSDT",
    "BEHIND:AVAXUSDT",
    "BEHIND:XRPUSDT",
    "TWIN:ETHUSDT",
)
PINS: Final[dict[str, dict[str, object]]] = {
    X_M1: {
        "first_shock_ms": 1_583_975_159_999,
        "drive_end_ms": 1_583_975_999_999,
        "drive_minutes": 23,
        "shock_minutes_driven": 15,
        "evaluations": 92,
        "cluster_longs": {
            "AHEAD:ETHUSDT": 2,
            "BEHIND:XRPUSDT": 2,
            "TWIN:ETHUSDT": 1,
            "SHORT:BTCUSDT": 2,
        },
        "ahead_at_first_shock": ("AHEAD:ETHUSDT", "TWIN:ETHUSDT"),
        "moved": ("AHEAD:ETHUSDT",),
        "venue_stop_closes": ("AHEAD:ETHUSDT", "BEHIND:XRPUSDT", "TWIN:ETHUSDT"),
        "shock_notices": 193,
        "wakes": 14,
        "flips": (ENTER, EXIT),
        "flip_notices": 2,
    },
    X_M2: {
        "first_shock_ms": 1_621_387_079_999,
        "drive_end_ms": 1_621_388_159_999,
        "drive_minutes": 27,
        "shock_minutes_driven": 19,
        "evaluations": 162,
        "cluster_longs": _CLUSTER_OF_FOUR,
        "ahead_at_first_shock": ("AHEAD:ETHUSDT", "AHEAD:SOLUSDT", "TWIN:ETHUSDT"),
        "moved": ("AHEAD:ETHUSDT", "AHEAD:SOLUSDT"),
        "venue_stop_closes": _FOUR_CLOSED,
        "shock_notices": 188,
        "wakes": 12,
        "flips": (ENTER,),
        "flip_notices": 1,
    },
    X_M3: {
        "first_shock_ms": 1_760_108_279_999,
        "drive_end_ms": 1_760_108_999_999,
        "drive_minutes": 21,
        "shock_minutes_driven": 13,
        "evaluations": 126,
        "cluster_longs": _CLUSTER_OF_FOUR,
        "ahead_at_first_shock": ("AHEAD:ETHUSDT", "AHEAD:SOLUSDT", "TWIN:ETHUSDT"),
        "moved": ("AHEAD:ETHUSDT", "AHEAD:SOLUSDT"),
        "venue_stop_closes": _FOUR_CLOSED,
        "shock_notices": 176,
        "wakes": 11,
        "flips": (ENTER,),
        "flip_notices": 1,
    },
}
"""What each day exercises (``check_exercised``): the shock minutes the drive used, the cluster
sizes, who was at +1R at the first shock and who moved, the venue stops, the notices, the wakes and
the STRESS flips. Worked out from the tracked fixture and the expected BTC and regime files.

On all three days only the BTCUSDT short receives the REGIME_FLIP notices: every long's venue stop
has filled before the first flip (``venue_stop_closes``) and the short's never does, so
``flip_notices`` equals the number of ``flips`` (2/1/1) and no alt long is ever noticed a flip."""


# ---------------------------------------------------------------------------------------------
# The CAPTURED inputs: BTC readings and STRESS steps, by the product, qualified before use
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class StressRun:
    """The product STRESS steps of one day: its transitions ``(at_ms, change, group)`` and the
    primary after every 15m close ``(close_ms, primary)``."""

    day: str
    transitions: tuple[tuple[int, str, str], ...]
    primaries: tuple[tuple[int, str], ...]


@cache
def _btc_readings(day: str, *, warmup: bool = True) -> tuple[tuple[int, str], ...]:
    """The product BtcState after every BTCUSDT minute, fed as ``runs.btc_fx4`` feeds it (the
    warm-up day first, unless ``warmup`` is False: the mutant of ``check_btc_inputs``)."""
    rows = fx4_rows(day, "BTCUSDT")
    if not warmup:
        start = int(str(fx4_rows(day, WINDOW_SYMBOL)[0][0]))
        rows = [row for row in rows if int(str(row[0])) >= start]
    machine = BtcStateMachine()
    readings: list[tuple[int, str]] = []
    for row in rows:
        bar = minute_candle("BTCUSDT", int(str(row[0])), str(row[1]))
        machine.bar(bar)
        machine.mid(bar.close_time_ms, bar.close)
        readings.append((bar.close_time_ms, machine.evaluate(bar.close_time_ms).state.value))
    return tuple(readings)


@cache
def _stress_run(day: str, params: RegimeParams) -> StressRun:
    """The product STRESS steps on BTCUSDT 15m closes as ``runs.regime_fx4_stress`` makes them,
    with ``params`` (the classifier in force, or a mutant's)."""
    state = new_regime_state("BTCUSDT", params)
    series = new_quarter_series()
    transitions: list[tuple[int, str, str]] = []
    primaries: list[tuple[int, str]] = []
    for start, open_, high, low, close_price in quarter_bars(day):
        prices = (str(open_), str(high), str(low), str(close_price))
        series.add(candle("BTCUSDT", Timeframe.M15, start, prices))
        close = start + QUARTER_MS
        moves = quarter_moves_of(series, close)
        timeframes = (Timeframe.H1, Timeframe.M15) if close % HOUR_MS == 0 else (Timeframe.M15,)
        primary = "UNKNOWN"
        for timeframe in timeframes:
            step = classify_close(
                state,
                params,
                timeframe=timeframe,
                close_ms=close,
                hour=None,
                moves=moves,
                context=RegimeContext(),
            )
            state = step.state
            primary = step.reading.primary.value
            transitions.extend((t.at_ms, t.change.value, t.group.value) for t in step.transitions)
        primaries.append((close, primary))
    return StressRun(day=day, transitions=tuple(transitions), primaries=tuple(primaries))


def _decisions(name: str) -> dict[str, Any]:
    """The ``decisions`` of one expected file of tests/unit/scanner/data."""
    decisions = load_expected(name)["decisions"]
    assert isinstance(decisions, dict)
    return decisions


def _changes(readings: Sequence[tuple[int, str]]) -> list[list[object]]:
    """Every reading whose state differs from the one before (``runs.btc_fx4``'s change list)."""
    out: list[list[object]] = []
    previous: str | None = None
    for moment, state in readings:
        if state != previous:
            out.append([moment, state])
            previous = state
    return out


def check_btc_inputs(day: str, readings: Sequence[tuple[int, str]]) -> None:
    """The product BtcState readings of ``day`` are the CAPTURED expectation."""
    expected = _decisions("btc_fx4_expected.json")[day]
    assert _changes(readings) == expected, (
        f"BTC_INPUT: {day}: the product BtcState changes differ from btc_fx4_expected.json"
    )


def check_regime_inputs(day: str, run: StressRun) -> None:
    """The product STRESS transitions and last primary of ``day`` are the CAPTURED expectation."""
    expected = _decisions("regime_fx4_expected.json")[day]
    got = {"primary": run.primaries[-1][1], "transitions": [list(t) for t in run.transitions]}
    assert got == expected, f"REGIME_INPUT: {day}: {got} is not regime_fx4_expected.json"


def check_stress_hysteresis(day: str, run: StressRun) -> None:
    """LE8: STRESS enters where the CAPTURED expectation shows, never flaps (ENTER and EXIT
    alternate, the primary is STRESS exactly while it is active), and every EXIT comes at least the
    dwell of the classifier in force after its ENTER (X-M1 has one)."""
    dwell = RegimeParams().min_dwell_ms
    expected = _decisions("regime_fx4_expected.json")[day]["transitions"]
    changes = [change for _, change, _ in run.transitions]
    assert all(group == STRESS for _, _, group in run.transitions), (
        f"HYSTERESIS: {day}: a group other than STRESS changed: {run.transitions}"
    )
    assert changes == [ENTER if index % 2 == 0 else EXIT for index in range(len(changes))], (
        f"HYSTERESIS: {day}: STRESS flaps: {changes}"
    )
    enters = [at for at, change, _ in run.transitions if change == ENTER]
    assert enters, f"HYSTERESIS: {day}: STRESS never entered"
    assert enters == [at for at, change, _ in expected if change == ENTER], (
        f"HYSTERESIS: {day}: STRESS enters at {enters}, not where the CAPTURED expectation shows"
    )
    pairs = zip(run.transitions[::2], run.transitions[1::2], strict=False)
    for (enter, _, _), (leave, _, _) in pairs:
        assert leave - enter >= dwell, (
            f"HYSTERESIS: {day}: EXIT at {leave} is {leave - enter} ms after ENTER, dwell {dwell}"
        )
    for close, primary in run.primaries:
        active = sum(
            1 if change == ENTER else -1 for at, change, _ in run.transitions if at <= close
        )
        assert (primary == STRESS) == (active == 1), (
            f"HYSTERESIS: {day}: primary {primary} at {close} with {active} active STRESS"
        )
    if day == X_M1:
        assert changes.count(EXIT) == 1, f"HYSTERESIS: X-M1 has no STRESS EXIT: {changes}"


# ---------------------------------------------------------------------------------------------
# The tape of one day and the SYNTHETIC holdings
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """The CAPTURED minutes of one day: the window's 1m closes, the qualified BtcState of every
    close, the marks (trade closes) and tick of each held symbol, the first SHOCK_DOWN, the end of
    its run and the fill minute."""

    day: str
    minutes: tuple[int, ...]
    readings: Mapping[int, str]
    marks: Mapping[str, Mapping[int, Decimal]]
    ticks: Mapping[str, Decimal]
    first_shock_ms: int
    drive_end_ms: int
    fill_ms: int


def _tick(text: str) -> Decimal:
    """The quantum of a captured close text (SYNTHETIC tick: the venue filters of those dates are
    not in the fixture; every captured close is a multiple of it)."""
    exponent = Decimal(text).as_tuple().exponent
    assert isinstance(exponent, int)
    return Decimal(1).scaleb(exponent)


@cache
def _tape(day: str) -> Tape:
    readings = _btc_readings(day)
    check_btc_inputs(day, readings)
    states = dict(readings)
    window = tuple(int(str(row[0])) + MINUTE_MS - 1 for row in fx4_rows(day, WINDOW_SYMBOL))
    assert all(close in states for close in window), f"fixture: {day}: BTC minutes missing"
    marks: dict[str, dict[int, Decimal]] = {}
    ticks: dict[str, Decimal] = {}
    for symbol in sorted({holding.symbol for holding in HOLDINGS[day]}):
        texts = {int(str(row[0])) + MINUTE_MS - 1: str(row[1]) for row in fx4_rows(day, symbol)}
        marks[symbol] = {close: Decimal(text) for close, text in texts.items()}
        ticks[symbol] = _tick(texts[window[0]])
    first = next(close for close in window if states[close] == SHOCK_DOWN)
    end = first
    while states.get(end + MINUTE_MS) == SHOCK_DOWN:
        end += MINUTE_MS
    fill = first - FILL_LEAD_MS
    assert fill in window, f"fixture: {day}: the fill minute {fill} is not captured"
    return Tape(
        day=day,
        minutes=window,
        readings=states,
        marks=marks,
        ticks=ticks,
        first_shock_ms=first,
        drive_end_ms=end,
        fill_ms=fill,
    )


def _check_holdings(tape: Tape, holdings: Sequence[Holding]) -> None:
    """Fixture qualification: entries and stops on the tick, BEHIND longs opened at the captured
    close of the fill minute, the TWIN a copy of the AHEAD long of its symbol."""
    for holding in holdings:
        tick = Fraction(tape.ticks[holding.symbol])
        for price in (holding.entry, holding.stop):
            assert (Fraction(price) / tick).denominator == 1, f"fixture: {holding} off the tick"
        if holding.role == BEHIND:
            assert holding.entry == tape.marks[holding.symbol][tape.fill_ms], f"fixture: {holding}"
        if holding.role == TWIN:
            ahead = [h for h in holdings if h.role == AHEAD and h.symbol == holding.symbol]
            assert [replace(h, role=TWIN) for h in ahead] == [holding], f"fixture: {holding}"


def _book(holdings: Sequence[Holding]) -> dict[str, ClusterBinding]:
    """The PM-7 binding of each holding in one round-price P4 book of them all."""
    legs = tuple(Leg(holding.coin, BOOK_UNITS, side=holding.side) for holding in holdings)
    metrics = book_of(legs)
    return {
        holding.label: bound(metrics, leg, legs)
        for holding, leg in zip(holdings, legs, strict=True)
    }


def _bindings(holdings: Sequence[Holding]) -> dict[str, ClusterBinding]:
    """Book A (the cluster) and book B (the TWIN alone); no book reaches its cluster cap."""
    found = _book([holding for holding in holdings if holding.role != TWIN])
    found |= _book([holding for holding in holdings if holding.role == TWIN])
    for label, binding in found.items():
        assert not binding.cluster_cap_drift, f"fixture: {label} drifted"
        assert binding.cluster_reduce is None, f"fixture: {label} reduced"
    return found


def _managed_trade(
    holding: Holding, trade_ref: str, *, fill_ns: int, tick: Decimal
) -> ManagedTrade:
    stop = str(holding.stop)
    entry = TradeIntent.model_validate(
        intent_document(
            action="ENTER_LONG" if holding.side is LONG else "ENTER_SHORT",
            symbol=holding.symbol,
            reference_symbol=holding.symbol,
            entry_price=str(holding.entry),
            invalidation_price=stop,
            created_utc_ns=fill_ns - 1,
            protection={
                "stop": {"trigger_price": stop, "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
            authority_scope={
                "symbols": [holding.symbol],
                "clusters": [],
                "families": [],
                "excluded_symbols": [],
                "sides": [holding.side.value],
            },
        )
    )
    profile = make_profile(
        side=holding.side,
        entry_price=holding.entry,
        stop=holding.stop,
        quantity=holding.quantity,
        break_even=LATE_BREAK_EVEN,
        trail=QUIET,
        time_stop=DAY_HOLD,
    )
    return ManagedTrade(
        trade_ref=trade_ref,
        entry=entry,
        profile=profile,
        funding_model=FundingModel.DISCRETE,
        filters=make_filters(tick=tick),
        fill_ns=fill_ns,
    )


# ---------------------------------------------------------------------------------------------
# The ports: risk approves every journalled reducing intent; the venue places stops at once
# ---------------------------------------------------------------------------------------------


class _BookRisk:
    """``test_manager_runtime._Risk`` for many trades: an APPROVED RISK_REDUCING verdict bound to
    each intent the journal holds pending for its own trade."""

    def __init__(self, journal: _Journal) -> None:
        self.journal = journal
        self.calls: list[TradeIntent] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        row = self.journal.rows[intent.trade_ref]
        assert intent.intent_id in {p.command.intent.intent_id for p in row.pending}
        self.calls.append(deepcopy(intent))
        verdict = make_verdict(
            intent_id=intent.intent_id,
            book=intent.book,
            venue=intent.venue,
            effect=IntentEffect.RISK_REDUCING,
            decision=VerdictDecision.APPROVED,
            reason_codes=(),
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            max_loss_fraction=None,
            worst_case_loss_r=None,
            liq_price_estimate=None,
            liq_distance_fraction=None,
            liq_required_fraction=None,
            cvar_contribution_fraction=None,
            utilization=(),
            limit_set_hash=None,
            limit_set_status=None,
            valid_until_utc_ns=None,
            reservation_id=None,
        )
        return GateAnswer(verdict=verdict, approval=None)

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        return await self.evaluate(intent)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        assert prior.verdict.intent_id == intent.intent_id
        return await self.evaluate(intent)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        answer = await self.evaluate(intent)
        return FeasibilityAnswer.of(answer.verdict)


class _Venue:
    """The venue of the book: it places each journalled stop move at once and confirms the stop it
    placed (``stops`` is its exchange stop per trade); any other request is only acknowledged. No
    reply is lost here, so ``status`` is never needed."""

    def __init__(self, journal: _Journal) -> None:
        self.journal = journal
        self.calls: list[ManagementRequest] = []
        self.stops: dict[str, Decimal] = {}

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        intent = command.intent
        saved = self.journal.rows[intent.trade_ref]
        assert intent.intent_id in {p.command.intent.intent_id for p in saved.pending}
        assert intent.intent_id == answer.verdict.intent_id
        self.calls.append(deepcopy(command))
        stop = command.step.stop
        if command.step.action is ManageAction.TIGHTEN_STOP and stop is not None:
            self.stops[intent.trade_ref] = stop
            return ExecutionProgress(
                intent_id=intent.intent_id,
                sequence=0,
                state=DispatchState.COMPLETED,
                confirmed_stop=stop,
            )
        return ExecutionProgress(
            intent_id=intent.intent_id, sequence=0, state=DispatchState.ACKNOWLEDGED
        )

    async def status(self, intent_id: str) -> ExecutionProgress:
        raise AssertionError(f"VENUE: no reply is lost in this campaign, status({intent_id})")


# ---------------------------------------------------------------------------------------------
# The day: the drive through PositionManager, then the review day through ReviewDue
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Driver knobs; the defaults are the campaign, each False is one mutant."""

    shock_fact: bool = True
    """``ManageFacts.btc_shock_down`` carries the product reading."""
    shock_notices: bool = True
    """Every SHOCK_DOWN minute sends BTC_SHOCK notices to the open holdings."""


PLAIN: Final = Variant()


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """One ``PositionManager.handle`` of the drive: the holding, the minute, the captured mark, the
    product reading, the bound cluster size, the stop in force before and after, the decision and
    the requests the venue received during it."""

    holding: Holding
    at_ms: int
    mark: Decimal
    reading_shock: bool
    cluster_longs: int
    stop_before: Decimal
    decision: ManageDecision | None
    stop_after: Decimal
    requests: tuple[ManagementRequest, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Notice:
    """One ``ReviewDue.notice`` and what the queue journalled for the holding: whether it took a
    new event time (a wake), the wake reasons it holds after it, and whether the queue consumed
    the notice's sequence."""

    label: str
    at_ms: int
    reason: ReviewWake
    woke: bool
    wakes: tuple[ReviewWake, ...]
    consumed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class DayRun:
    """Everything one day observed (the inputs of the checks)."""

    day: str
    holdings: tuple[Holding, ...]
    ticks: Mapping[str, Decimal]
    bindings: Mapping[str, ClusterBinding]
    fill_ms: int
    first_shock_ms: int
    drive_end_ms: int
    evaluations: tuple[Evaluation, ...]
    notices: tuple[Notice, ...]
    closes: Mapping[str, int]
    flips: tuple[tuple[int, str], ...]
    stop_paths: Mapping[str, tuple[Decimal, ...]]
    queue: ReviewQueueState


@dataclass(slots=True, kw_only=True)
class _Seat:
    holding: Holding
    trade_ref: str
    binding: ClusterBinding
    record: ManagementRecord
    sequence: int = 0
    closed_ms: int | None = None


def _review_position(seat: _Seat) -> ReviewPosition:
    record = seat.record
    return ReviewPosition(
        book=RiskBook.PAPER,
        trade_ref=seat.trade_ref,
        key=record.trade.entry.instrument_key,
        profile=record.trade.profile,
        funding_model=record.trade.funding_model,
        state=record.state,
        fast_entry=False,
        closed=record.closed,
    )


def _slot_view(store: _Store, trade_ref: str) -> tuple[int | None, tuple[ReviewWake, ...]]:
    """The journalled event time and wake reasons of one holding in the review queue."""
    state = store.state
    assert state is not None
    for slot in state.slots:
        if slot.position.trade_ref == trade_ref:
            return slot.last_event_ns, slot.wakes
    raise AssertionError(f"WAKES: the review queue holds no slot for {trade_ref}")


class _Day:
    """One FX-4 day (module docstring): the drive, then the review day, on one ManualClock."""

    def __init__(self, day: str, variant: Variant) -> None:
        self.tape = _tape(day)
        self.stress = _stress_run(day, RegimeParams())
        check_regime_inputs(day, self.stress)
        self.variant = variant
        self.holdings = HOLDINGS[day]
        _check_holdings(self.tape, self.holdings)
        self.bindings = _bindings(self.holdings)
        self.clock = _ExchangeClock(ManualClock(start_utc_ns=self.tape.fill_ms * NS_PER_MS))
        self.journal = _Journal()
        self.venue = _Venue(self.journal)
        self.manager = PositionManager(
            clock=self.clock,
            risk=_BookRisk(self.journal),
            execution=self.venue,
            journal=self.journal,
            stop_interval_ns=STOP_INTERVAL_NS,
        )
        self.store = _Store()
        self.queue = ReviewDue(
            clock=self.clock,
            store=self.store,
            interval_ns=REVIEW_INTERVAL_NS,
            max_per_day=REVIEW_CAP,
            timeout_ns=REVIEW_TIMEOUT_NS,
        )
        self.sequence = count()
        self.seats: list[_Seat] = []
        self.evaluations: list[Evaluation] = []
        self.notices: list[Notice] = []
        self.closes: dict[str, int] = {}
        self.flips: list[tuple[int, str]] = []

    async def play(self) -> DayRun:
        await self._open()
        for at_ms, change in self._timeline():
            self.clock.reach(at_ms * NS_PER_MS)
            if change is None:
                await self._minute(at_ms)
            else:
                await self._flip(at_ms, change)
        return self._result()

    def _timeline(self) -> list[tuple[int, str | None]]:
        """Every captured minute of the hold and every STRESS transition in it, in time order (a
        minute closes at ``...59999``, a 15m transition at the next millisecond)."""
        start, end = self.tape.fill_ms, self.tape.fill_ms + HOLD_MS
        events: list[tuple[int, str | None]] = [
            (minute, None) for minute in self.tape.minutes if start <= minute < end
        ]
        events += [(at, change) for at, change, _ in self.stress.transitions if start <= at < end]
        return sorted(events, key=lambda event: event[0])

    async def _open(self) -> None:
        fill_ns = self.tape.fill_ms * NS_PER_MS
        for index, holding in enumerate(self.holdings, start=1):
            trade_ref = f"trd_01JE{index:022d}"
            tick = self.tape.ticks[holding.symbol]
            trade = _managed_trade(holding, trade_ref, fill_ns=fill_ns, tick=tick)
            leg = Leg(holding.coin, BOOK_UNITS, side=holding.side)
            assert leg.key == member_key(trade.entry.instrument_key, holding.side), holding
            record = await self.manager.open(trade)
            self.venue.stops[trade_ref] = holding.stop
            seat = _Seat(
                holding=holding,
                trade_ref=trade_ref,
                binding=self.bindings[holding.label],
                record=record,
            )
            self.seats.append(seat)
            await self.queue.observe(_review_position(seat), sequence=next(self.sequence))

    def _open_seats(self) -> list[_Seat]:
        return [seat for seat in self.seats if seat.closed_ms is None]

    async def _minute(self, at_ms: int) -> None:
        for seat in self._open_seats():
            mark = self.tape.marks[seat.holding.symbol][at_ms]
            if seat.holding.sign * (mark - self.venue.stops[seat.trade_ref]) <= 0:
                await self._stopped(seat, at_ms)
        if at_ms <= self.tape.drive_end_ms:
            for seat in self._open_seats():
                await self._evaluate(seat, at_ms)
        if self.tape.readings[at_ms] == SHOCK_DOWN and self.variant.shock_notices:
            for seat in self._open_seats():
                await self._notice(seat, at_ms, ReviewWake.BTC_SHOCK)

    async def _evaluate(self, seat: _Seat, at_ms: int) -> None:
        holding = seat.holding
        mark = self.tape.marks[holding.symbol][at_ms]
        reading_shock = self.tape.readings[at_ms] == SHOCK_DOWN
        base = make_facts(
            now_ns=at_ms * NS_PER_MS,
            mark=mark,
            atr=holding.atr,
            spread=SPREAD,
            cost_rt=COST_RT,
            btc_shock_down=reading_shock and self.variant.shock_fact,
        )
        before = seat.record
        seat.sequence += 1
        event = ManagementEvent(
            trade_ref=seat.trade_ref,
            sequence=seat.sequence,
            event_ref=f"fx4:{self.tape.day}:{seat.trade_ref}:{at_ms}",
            kind=EventKind.MARK,
            expected_state_ver=before.state.state_ver,
            facts=seat.binding.manage_facts(base),
            availability=ExecutionAvailability.ACTIVE,
        )
        sent = len(self.venue.calls)
        seat.record = await self.manager.handle(event)
        self.evaluations.append(
            Evaluation(
                holding=holding,
                at_ms=at_ms,
                mark=mark,
                reading_shock=reading_shock,
                cluster_longs=seat.binding.cluster_longs,
                stop_before=before.state.stop,
                decision=seat.record.decision,
                stop_after=seat.record.state.stop,
                requests=tuple(self.venue.calls[sent:]),
            )
        )

    async def _stopped(self, seat: _Seat, at_ms: int) -> None:
        """The venue's exchange stop fills the whole position; the queue sees it closed."""
        seat.sequence += 1
        seat.record = await self.manager.filled(
            seat.trade_ref,
            sequence=seat.sequence,
            event_ref=f"fx4:{self.tape.day}:{seat.trade_ref}:stop:{at_ms}",
            quantity=seat.record.state.quantity,
        )
        seat.closed_ms = at_ms
        self.closes[seat.holding.label] = at_ms
        await self.queue.observe(_review_position(seat), sequence=next(self.sequence))

    async def _flip(self, at_ms: int, change: str) -> None:
        self.flips.append((at_ms, change))
        for seat in self._open_seats():
            await self._notice(seat, at_ms, ReviewWake.REGIME_FLIP)

    async def _notice(self, seat: _Seat, at_ms: int, reason: ReviewWake) -> None:
        before, _ = _slot_view(self.store, seat.trade_ref)
        sequence = next(self.sequence)
        await self.queue.notice(RiskBook.PAPER, seat.trade_ref, reason, sequence=sequence)
        after, wakes = _slot_view(self.store, seat.trade_ref)
        state = self.store.state
        assert state is not None
        self.notices.append(
            Notice(
                label=seat.holding.label,
                at_ms=at_ms,
                reason=reason,
                woke=after != before,
                wakes=wakes,
                consumed=state.source_sequence == sequence,
            )
        )

    def _result(self) -> DayRun:
        state = self.store.state
        assert state is not None
        paths = {
            seat.holding.label: tuple(
                write.state.stop
                for write in self.journal.writes
                if write.trade.trade_ref == seat.trade_ref
            )
            for seat in self.seats
        }
        return DayRun(
            day=self.tape.day,
            holdings=self.holdings,
            ticks=self.tape.ticks,
            bindings=self.bindings,
            fill_ms=self.tape.fill_ms,
            first_shock_ms=self.tape.first_shock_ms,
            drive_end_ms=self.tape.drive_end_ms,
            evaluations=tuple(self.evaluations),
            notices=tuple(self.notices),
            closes=dict(self.closes),
            flips=tuple(self.flips),
            stop_paths=paths,
            queue=deepcopy(state),
        )


def _day(day: str, variant: Variant = PLAIN) -> DayRun:
    async def scenario() -> DayRun:
        return await _Day(day, variant).play()

    return asyncio.run(scenario())


# ---------------------------------------------------------------------------------------------
# The oracle (plan PM-2 and PM-7, written out with exact rationals) and the checks
# ---------------------------------------------------------------------------------------------


def _break_even(holding: Holding, tick: Decimal) -> Fraction:
    """PM-2: ``P_e (1 + s (c_rt + 0.1 ATR / P_e))`` on the tick toward the entry (the level lies
    beyond the entry: down for a long, up for a short)."""
    entry = Fraction(holding.entry)
    raw = entry + holding.sign * (entry * Fraction(COST_RT) + Fraction(holding.atr) / 10)
    ticks_away = raw / Fraction(tick)
    whole = math.floor(ticks_away) if holding.sign > 0 else math.ceil(ticks_away)
    return whole * Fraction(tick)


def _r_now(holding: Holding, mark: Decimal) -> Fraction:
    return holding.sign * (Fraction(mark) - Fraction(holding.entry)) / Fraction(holding.risk)


def _admissible(holding: Holding, level: Fraction, mark: Decimal) -> bool:
    """PM-2's admissible stop: on the loss side of the mark, at least
    ``max(0.25 ATR / mark, 3 spread)`` of the mark away."""
    price = Fraction(mark)
    gap = holding.sign * (price - level)
    floor = max(Fraction(holding.atr) / (4 * price), 3 * Fraction(SPREAD))
    return gap > 0 and gap / price >= floor


def _expects_move(run: DayRun, evaluation: Evaluation) -> bool:
    """PM-7: a SHOCK_DOWN reading, a long, at least two longs in its cluster, +1R or better, and a
    break-even that tightens the stop in force."""
    holding = evaluation.holding
    level = _break_even(holding, run.ticks[holding.symbol])
    return (
        evaluation.reading_shock
        and holding.side is LONG
        and evaluation.cluster_longs >= PM7_MIN_LONGS
        and _r_now(holding, evaluation.mark) >= ONE_R
        and holding.sign * (level - Fraction(evaluation.stop_before)) > 0
    )


def _stop_of(step: ManageStep) -> Fraction:
    assert step.stop is not None, "a TIGHTEN_STOP carries its stop"
    return Fraction(step.stop)


def _check_move(run: DayRun, evaluation: Evaluation) -> None:
    holding = evaluation.holding
    where = f"PM7: {run.day} {holding.label} at {evaluation.at_ms}"
    level = _break_even(holding, run.ticks[holding.symbol])
    assert _admissible(holding, level, evaluation.mark), f"{where}: fixture: not admissible"
    decision = evaluation.decision
    assert decision is not None, f"{where}: no decision"
    steps = [(step.action, _stop_of(step)) for step in decision.steps]
    assert steps == [(ManageAction.TIGHTEN_STOP, level)], f"{where}: steps {steps}, BE {level}"
    sent = [(request.step.reason, _stop_of(request.step)) for request in evaluation.requests]
    assert sent == [(ManageReason.BTC_SHOCK_TIGHTEN, level)], f"{where}: requests {sent}"
    assert Fraction(evaluation.stop_after) == level, f"{where}: stop {evaluation.stop_after}"


def check_pm7_shock_tightens(run: DayRun) -> None:
    """PM-7: at a SHOCK_DOWN with >= 2 longs in the cluster, every long at +1R or better gets one
    BTC_SHOCK_TIGHTEN to break-even, sent and confirmed in the same evaluation; nothing else ever
    moves (no other rule acts in this campaign)."""
    for evaluation in run.evaluations:
        where = f"PM7: {run.day} {evaluation.holding.label} at {evaluation.at_ms}"
        decision = evaluation.decision
        assert decision is not None, f"{where}: no decision"
        reasons = {step.reason for step in decision.steps}
        assert reasons <= {ManageReason.BTC_SHOCK_TIGHTEN}, f"{where}: another rule: {reasons}"
        expected = _expects_move(run, evaluation)
        moved = ManageReason.BTC_SHOCK_TIGHTEN in reasons
        assert moved == expected, f"{where}: BTC_SHOCK_TIGHTEN {moved}, PM-7 says {expected}"
        if expected:
            _check_move(run, evaluation)


def check_others_unchanged(run: DayRun) -> None:
    """PM-7: the longs never at +1R at a shock, the one-long TWIN and the short hold at every
    evaluation, send nothing and keep their entry stop; a moved long moves exactly once."""
    movers = {e.holding.label for e in run.evaluations if _expects_move(run, e)}
    for holding in run.holdings:
        mine = [e for e in run.evaluations if e.holding.label == holding.label]
        sent = [request for e in mine for request in e.requests]
        if holding.label in movers:
            assert len(sent) == 1, f"UNCHANGED: {holding.label} sent {len(sent)} requests, not 1"
            continue
        held = all(e.decision is not None and e.decision.is_hold for e in mine)
        assert held, f"UNCHANGED: {run.day} {holding.label} did not hold"
        assert not sent, f"UNCHANGED: {run.day} {holding.label} sent {sent}"
        assert set(run.stop_paths[holding.label]) == {holding.stop}, (
            f"UNCHANGED: {run.day} {holding.label} stop path {run.stop_paths[holding.label]}"
        )


def check_never_widens(run: DayRun) -> None:
    """Never widen: no decision's stop, no stop in force and no journalled stop loosens, and every
    stop request is strictly tighter than the stop in force when it was decided."""
    for evaluation in run.evaluations:
        sign = evaluation.holding.sign
        where = f"WIDEN: {run.day} {evaluation.holding.label} at {evaluation.at_ms}"
        decision = evaluation.decision
        assert decision is not None, f"{where}: no decision"
        assert sign * (decision.stop_after - evaluation.stop_before) >= 0, f"{where}: decision"
        assert sign * (evaluation.stop_after - evaluation.stop_before) >= 0, f"{where}: in force"
        for request in evaluation.requests:
            if request.step.action is not ManageAction.TIGHTEN_STOP:
                continue
            tighter = sign * (_stop_of(request.step) - Fraction(evaluation.stop_before)) > 0
            assert tighter, f"{where}: request {request.step.stop} vs {evaluation.stop_before}"
    for holding in run.holdings:
        path = run.stop_paths[holding.label]
        loosened = [(a, b) for a, b in pairwise(path) if holding.sign * (b - a) < 0]
        assert not loosened, f"WIDEN: {run.day} {holding.label} journal {loosened}"


def _dedupe(times_ms: Sequence[int]) -> list[int]:
    """OP17: the notices that wake, at most once per 30 min per position (an independent greedy
    reading of the plan's dedupe)."""
    wakes: list[int] = []
    for at in times_ms:
        if not wakes or (at - wakes[-1]) * NS_PER_MS >= DEDUPE_NS:
            wakes.append(at)
    return wakes


def check_review_wakes(run: DayRun) -> None:
    """OP17: a holding wakes at most once per 30 min (its wakes are exactly the plan's dedupe of its
    notices); these two lines are the controls (the no-dedupe mutant turns them RED).

    INVARIANTS, not controls (they hold by construction of the driver and cannot fail here): every
    notice is consumed (the driver gives each notice the next sequence of one ordered counter), the
    queue reserved no review and holds no pending call (``run_once`` is never called). The dedupe
    is seen only through the slot's event stamp: since no review runs, no slot is ever reviewed
    and cleared, so the cleared-slot dedupe path of ``ReviewDue._wake`` (a slot reviewed and
    cleared gets no new wake inside 30 min) is NOT tested by this campaign. The ReviewDue unit
    goldens test it: in ``test_review_due``,
    ``test_event_dedupe_is_per_position_across_event_kinds_and_exact_at_30_minutes`` reviews a slot
    with ``run_once`` and then sends a notice 1 ns later that wakes no review."""
    for holding in run.holdings:
        mine = [notice for notice in run.notices if notice.label == holding.label]
        # Invariant (by construction, not a control): one ordered sequence counter.
        assert all(notice.consumed for notice in mine), f"WAKES: {holding.label} notice dropped"
        woke = [notice.at_ms for notice in mine if notice.woke]
        assert woke == _dedupe([notice.at_ms for notice in mine]), (
            f"WAKES: {run.day} {holding.label} woke at {woke}"
        )
        gaps = [(b - a) * NS_PER_MS for a, b in pairwise(woke)]
        assert all(gap >= DEDUPE_NS for gap in gaps), f"WAKES: {holding.label} gaps {gaps}"
    # Invariants (by construction, not controls): run_once is never called.
    assert run.queue.reserved_today == 0, f"WAKES: {run.day} reserved {run.queue.reserved_today}"
    assert not run.queue.pending, f"WAKES: {run.day} a review call is pending"


def check_regime_flip_notices(run: DayRun) -> None:
    """OP17: a REGIME_FLIP notice reaches every open holding at each CAPTURED STRESS transition of
    the hold, and the queue keeps REGIME_FLIP among its wakes from then on (never before). The
    kept-wake line is the control (the deaf-queue mutant turns it RED); the notices-per-open-holding
    line checks the driver's own bookkeeping (``_flip`` notices exactly the seats it holds open).

    INVARIANTS, not controls (they hold by construction and cannot fail here): ``run.flips`` equals
    the expected transitions (the driver notices exactly the product transitions, which
    ``check_regime_inputs`` already pinned to ``regime_fx4_expected.json`` in ``_Day``), and the
    'early' line (REGIME_FLIP enters a slot only through a REGIME_FLIP notice, and the driver sends
    none before the first transition)."""
    end = run.fill_ms + HOLD_MS
    expected = [
        (at, change)
        for at, change, _ in _decisions("regime_fx4_expected.json")[run.day]["transitions"]
        if run.fill_ms <= at < end
    ]
    # Invariant (by construction, not a control): the timeline replays the pinned transitions.
    assert list(run.flips) == expected, f"FLIPS: {run.day} noticed {run.flips}, not {expected}"
    flips = [notice for notice in run.notices if notice.reason is ReviewWake.REGIME_FLIP]
    for at, _ in run.flips:
        open_ = sorted(h.label for h in run.holdings if run.closes.get(h.label, end) > at)
        got = sorted(notice.label for notice in flips if notice.at_ms == at)
        assert got == open_, f"FLIPS: {run.day} at {at}: notices {got}, open {open_}"
        assert got, f"FLIPS: {run.day} at {at}: no holding is open"
    for notice in flips:
        kept = notice.consumed and ReviewWake.REGIME_FLIP in notice.wakes
        assert kept, f"FLIPS: {run.day} {notice.label} at {notice.at_ms} holds {notice.wakes}"
    # Invariant (by construction, not a control): no REGIME_FLIP notice comes before the first flip.
    first = run.flips[0][0] if run.flips else end
    early = [n for n in run.notices if n.at_ms < first and ReviewWake.REGIME_FLIP in n.wakes]
    assert not early, f"FLIPS: {run.day} REGIME_FLIP before any transition: {early[:1]}"


def _exercised(run: DayRun) -> dict[str, object]:
    first = [e for e in run.evaluations if e.at_ms == run.first_shock_ms]
    ahead = sorted(
        e.holding.label
        for e in first
        if e.holding.side is LONG and _r_now(e.holding, e.mark) >= ONE_R
    )
    return {
        "first_shock_ms": run.first_shock_ms,
        "drive_end_ms": run.drive_end_ms,
        "drive_minutes": len({e.at_ms for e in run.evaluations}),
        "shock_minutes_driven": len({e.at_ms for e in run.evaluations if e.reading_shock}),
        "evaluations": len(run.evaluations),
        "cluster_longs": {label: b.cluster_longs for label, b in run.bindings.items()},
        "ahead_at_first_shock": tuple(ahead),
        "moved": tuple(sorted({e.holding.label for e in run.evaluations if e.requests})),
        "venue_stop_closes": tuple(sorted(run.closes)),
        "shock_notices": sum(n.reason is ReviewWake.BTC_SHOCK for n in run.notices),
        "wakes": sum(notice.woke for notice in run.notices),
        "flips": tuple(change for _, change in run.flips),
        "flip_notices": sum(n.reason is ReviewWake.REGIME_FLIP for n in run.notices),
    }


def check_exercised(run: DayRun) -> None:
    """No check passes vacuously: the day used its pinned shock minutes, moved its pinned longs,
    sent its pinned notices and saw its pinned flips; no venue stop fired inside the drive."""
    inside = {label: at for label, at in run.closes.items() if at <= run.drive_end_ms}
    assert not inside, f"EXERCISED: {run.day} a venue stop fired inside the drive: {inside}"
    summary = _exercised(run)
    assert summary == PINS[run.day], f"EXERCISED: {run.day} {summary}"


# ---------------------------------------------------------------------------------------------
# The campaign
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("day", FX4_DAYS)
def test_captured_inputs_are_qualified_and_stress_has_hysteresis(day: str) -> None:
    check_btc_inputs(day, _btc_readings(day))
    stress = _stress_run(day, RegimeParams())
    check_regime_inputs(day, stress)
    check_stress_hysteresis(day, stress)


@pytest.mark.parametrize("day", FX4_DAYS)
def test_btc_shock_day_moves_ahead_longs_to_break_even_and_wakes_reviews(day: str) -> None:
    run = _day(day)
    check_pm7_shock_tightens(run)
    check_others_unchanged(run)
    check_never_widens(run)
    check_review_wakes(run)
    check_regime_flip_notices(run)
    check_exercised(run)


# ---------------------------------------------------------------------------------------------
# One mutant per check (lesson 81): each runs the same subject and turns exactly its check RED
# (the two hysteresis output edits are extra cases beside the product-level dwell mutant)
# ---------------------------------------------------------------------------------------------


def test_mutant_btc_readings_without_the_warm_up_turn_the_input_check_red() -> None:
    readings = _btc_readings(MUTANT_DAY, warmup=False)
    with pytest.raises(AssertionError, match=r"^BTC_INPUT"):
        check_btc_inputs(MUTANT_DAY, readings)


def test_mutant_slower_stress_entry_turns_the_regime_input_check_red() -> None:
    params = RegimeParams()
    run = _stress_run(MUTANT_DAY, replace(params, enter_bars=params.enter_bars + 1))
    with pytest.raises(AssertionError, match=r"^REGIME_INPUT"):
        check_regime_inputs(MUTANT_DAY, run)


X_M1_STRESS_ENTER_MS: Final = 1_584_011_700_000
"""X-M1's CAPTURED STRESS ENTER (``regime_fx4_expected.json``)."""
X_M1_STRESS_EXIT_MS: Final = 1_584_026_100_000
"""X-M1's CAPTURED STRESS EXIT: ENTER + 4 h, exactly the dwell of the classifier in force."""
X_M1_FIRST_CALM_CLOSE_MS: Final = 1_584_017_100_000
"""ENTER + 90 min: the first 15m close after X-M1's ENTER whose STRESS membership is at most the
0.40 exit threshold (static read, see the dwell mutant)."""


@pytest.mark.parametrize(
    ("dwell_ms", "exit_ms"),
    [
        (RegimeParams().min_dwell_ms - QUARTER_MS, X_M1_STRESS_EXIT_MS - QUARTER_MS),
        (0, X_M1_FIRST_CALM_CLOSE_MS),
    ],
    ids=["dwell-one-close-short", "no-dwell"],
)
def test_mutant_shorter_product_dwell_turns_the_hysteresis_check_red(
    dwell_ms: int, exit_ms: int
) -> None:
    """The subject mutated (lesson 81): the product STRESS steps with a shorter
    ``RegimeParams.min_dwell_ms``, the way the regime-input mutant changes ``enter_bars``.

    Static read that the dwell decides X-M1's EXIT (no product code run; a stdlib-only read of the
    tracked ``fx4_crash.json.gz`` with the written formulas of ``oracles/regime_reference`` on the
    feed of ``runs.regime_fx4_stress``: 1h indicators missing, no context, STRESS = max(PANIC,
    SHORT_SQUEEZE, LONG_SQUEEZE); that read reproduces ``regime_fx4_expected.json`` on all three
    days): X-M1's STRESS membership is 1, 1, 0.66, 0.56, 0.50 and 0.50 at the closes from ENTER to
    ENTER + 75 min and 0 at every 15m close from ENTER + 90 min to the CAPTURED EXIT at ENTER + 4 h,
    with the same evidence (PANIC, SHORT_SQUEEZE, LONG_SQUEEZE) at each. So only the dwell
    (``regime_v1._advance_track``: exit at a membership <= 0.40 once ``close - since >= dwell``)
    holds the EXIT at ENTER + 4 h: a dwell one 15m close shorter moves it one close earlier, no
    dwell moves it to ENTER + 90 min, and STRESS does not enter again in the window. Each mutant
    run thus keeps its ENTER and fails the dwell line of ``check_stress_hysteresis``, which reads
    the dwell of the classifier in force. UNRUN-PENDING-LINUX: the Linux run of the product
    decides."""
    expected = _decisions("regime_fx4_expected.json")[X_M1]["transitions"]
    assert expected == [
        [X_M1_STRESS_ENTER_MS, ENTER, STRESS],
        [X_M1_STRESS_EXIT_MS, EXIT, STRESS],
    ], f"fixture: X-M1 STRESS transitions {expected}"
    run = _stress_run(X_M1, replace(RegimeParams(), min_dwell_ms=dwell_ms))
    dwell = RegimeParams().min_dwell_ms
    gap = exit_ms - X_M1_STRESS_ENTER_MS
    pattern = rf"^HYSTERESIS: {X_M1}: EXIT at {exit_ms} is {gap} ms after ENTER, dwell {dwell}\b"
    with pytest.raises(AssertionError, match=pattern):
        check_stress_hysteresis(X_M1, run)


def _exit_inside_the_dwell(run: StressRun) -> StressRun:
    """An edit of the product's output (an extra case, not a mutant of the subject): X-M1's EXIT
    one 15m close earlier, what a hysteresis without the dwell would give."""
    moved = tuple(
        (at - QUARTER_MS if change == EXIT else at, change, group)
        for at, change, group in run.transitions
    )
    return replace(run, transitions=moved)


def _enter_while_active(run: StressRun) -> StressRun:
    """An edit of the product's output (an extra case, not a mutant of the subject): a flapping
    STRESS, a second ENTER one 15m close after the first, while it is active."""
    first = run.transitions[0]
    return replace(
        run, transitions=(first, (first[0] + QUARTER_MS, ENTER, STRESS), *run.transitions[1:])
    )


@pytest.mark.parametrize(
    "mutate", [_exit_inside_the_dwell, _enter_while_active], ids=["no-dwell", "flapping"]
)
def test_mutant_stress_without_hysteresis_turns_the_hysteresis_check_red(
    mutate: Callable[[StressRun], StressRun],
) -> None:
    """Extra cases beside the product-level dwell mutant: edits of the product's X-M1 output."""
    run = mutate(_stress_run(X_M1, RegimeParams()))
    with pytest.raises(AssertionError, match=r"^HYSTERESIS"):
        check_stress_hysteresis(X_M1, run)


def test_mutant_shock_fact_dropped_turns_the_pm7_check_red() -> None:
    run = _day(MUTANT_DAY, Variant(shock_fact=False))
    with pytest.raises(AssertionError, match=r"^PM7"):
        check_pm7_shock_tightens(run)


def test_mutant_one_long_cluster_acting_turns_the_unchanged_check_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(manage_eval, "MIN_CLUSTER_LONGS", 1)
    run = _day(MUTANT_DAY)
    with pytest.raises(AssertionError, match=r"^UNCHANGED"):
        check_others_unchanged(run)


def test_mutant_shock_tightening_a_short_turns_the_unchanged_check_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = manage_eval._cluster_rules

    def side_blind(ctx: Any, steps: list[ManageStep], notes: set[HoldNote]) -> ExitCategory | None:
        """PM-7 without its LONG condition: a short at +1R is tightened too."""
        facts = ctx.facts
        enough = facts.cluster_longs >= manage_eval.MIN_CLUSTER_LONGS
        if facts.btc_shock_down and enough and ctx.r_now >= ONE_R:
            manage_eval._break_even_candidate(ctx, ManageReason.BTC_SHOCK_TIGHTEN, steps, notes)
        return original(ctx, steps, notes)

    monkeypatch.setattr(manage_eval, "_cluster_rules", side_blind)
    run = _day(MUTANT_DAY)
    with pytest.raises(AssertionError, match=r"^UNCHANGED"):
        check_others_unchanged(run)


def test_mutant_non_tightening_break_even_request_turns_the_never_widens_check_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A break-even candidate without its guards (strictly tighter than the stop in force, and
    admissible): it asks for the break-even level whatever the stop in force is.

    In this campaign no stop in force is ever beyond break-even (PM-2 never reaches its 2R trigger
    and the trail only notes, so the only move is PM-7's), so the mutant cannot ask for a looser
    stop: it bites on a NON-TIGHTENING request, the break-even level already in force, sent at a
    later SHOCK_DOWN minute while a moved AHEAD long is still at +1R (on X-M3 the second shock
    minute, 1760108339999, has both AHEAD longs above +1R by the captured closes, 60 s after the
    move, when the 60 s stop-move interval allows a move again). A stop already beyond break-even
    when the shock comes is the break-even
    golden of ``test_manager_scenarios``
    (``test_btc_shock_moves_a_long_at_one_r_to_break_even_and_never_widens``, its 101.50
    chandelier case, with its own mutant)."""

    def non_tightening(
        ctx: Any, reason: ManageReason, steps: list[ManageStep], _notes: set[HoldNote]
    ) -> None:
        level = manage_eval.break_even_level(
            ctx.profile, cost_rt=ctx.facts.cost_rt, atr=ctx.facts.atr, tick=ctx.filters.tick
        )
        steps.append(manage_eval._stop_step(ctx, reason, level, REASON_CATEGORY.get(reason)))

    monkeypatch.setattr(manage_eval, "_break_even_candidate", non_tightening)
    run = _day(MUTANT_DAY)
    with pytest.raises(AssertionError, match=r"^WIDEN"):
        check_never_widens(run)


def test_mutant_review_without_dedupe_turns_the_wake_check_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(review_module, "EVENT_DEDUPE_NS", 0)
    run = _day(MUTANT_DAY)
    with pytest.raises(AssertionError, match=r"^WAKES"):
        check_review_wakes(run)


def test_mutant_review_deaf_to_regime_flips_turns_the_flip_check_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = ReviewDue._wake

    def deaf(slot: Any, reason: ReviewWake, now: int) -> Any:
        return slot if reason is ReviewWake.REGIME_FLIP else original(slot, reason, now)

    monkeypatch.setattr(ReviewDue, "_wake", staticmethod(deaf))
    run = _day(MUTANT_DAY)
    with pytest.raises(AssertionError, match=r"^FLIPS"):
        check_regime_flip_notices(run)


def test_mutant_no_shock_notices_turns_the_exercised_check_red() -> None:
    run = _day(MUTANT_DAY, Variant(shock_notices=False))
    with pytest.raises(AssertionError, match=r"^EXERCISED"):
        check_exercised(run)


def test_btc_cluster_threshold_matches_the_pm7_contract() -> None:
    assert manage_eval.MIN_CLUSTER_LONGS == 2
