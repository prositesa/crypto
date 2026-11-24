"""Market data quality: states, policy, evaluators, latency, aggregation and hysteresis (L0).

"Is this symbol's data good enough to open a position on, and if not, which of the four NO_TRADE
codes of M§55 says so?" This module is the whole decision logic and nothing else. It is pure: no
I/O, no clock read, no asyncio, no configuration and no default threshold. Every function takes the
moment it should judge as an argument (a monotonic reading in nanoseconds), so the hub (tasks
T10 to T13) can call it with its own ``Clock`` and a replay test can drive it step by step. The
thresholds arrive in a ``QualityPolicy`` that the composition root fills from the ``data.*`` keys of
the registry (``QualityPolicy.from_values``); a missing key is refused, never defaulted.

Owner document: master-prompt.md M§55 (fail-safe: stale market data, invalid price, missing order
    book, abnormal latency mean NO TRADE), M§66 (never assume what happened while disconnected) and
    M§73 (no invented market data); MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09, the
    checks and their NTC codes) and 5.1 (MI-D03, candle integrity); GLOSSARY.md 2.12 (the closed
    set of NTC codes) and 2.14 (the ``data.*`` namespace); RISK_PORTFOLIO.md RK-11, RK-81, RK-92
    (the gate is an ENTRY gate only); the Phase 3 design of 2026-10-10 (decisions D9 to D18 and
    task T9, rules MD-01 to MD-54).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The model, in one paragraph. A symbol has up to six INPUTS (connection, mark price, book top,
price sanity, order book, candles); each evaluator turns the facts about one input into an
``InputVerdict`` whose ``DataState`` is one of ten, in severity order FRESH < QUIET < LAGGING <
STALE < GAP < DESYNC < CROSSED < INVALID < DISCONNECTED < UNKNOWN. FRESH and QUIET are PASS,
LAGGING is WARN, UNKNOWN is UNKNOWN and everything between is FAIL. ``aggregate_symbol`` takes the
maximum rank over the critical inputs; ``aggregate_global`` does the same for the inputs that
belong to everybody (latency, REST round trip, loop lag, reconnect storm, resume guard, breadth).
``VerdictHysteresis`` stops flapping. A status that is not TRADING is EXCLUDED: shown, never scored.

Three rules that run through the whole module:

* UNKNOWN is never PASS. A missing fact, an unusable clock, a proof that is too old, an input that
  was not supplied: all are UNKNOWN (or worse), and UNKNOWN is the highest rank.
* Silence is not health. A book top that has not changed for longer than its adaptive timeout is
  QUIET only when a REST proof covers the silence (D10, D12); otherwise it is STALE. Session
  information (a closed TradFi market) only annotates a QUIET symbol (D18); it never turns STALE
  into QUIET.
* The gate is an ENTRY gate. ``entry_gate_open`` has no "purpose" argument and this module offers
  no exit, protection or reconciliation API: reduce-only orders, protective orders and
  reconciliation never consult the gate (RISK_PORTFOLIO RK-11, RK-81, RK-92).

One publisher pass (task T13 builds it from these parts, once per second): per symbol, evaluate each
input from its facts; show each through ``VerdictHysteresis.apply``; ``aggregate_symbol`` without a
global verdict (provisional) for every symbol; ``evaluate_breadth`` over those; the global inputs
(``evaluate_latency``, ``evaluate_rest_rtt``, ``evaluate_loop_lag``, ``evaluate_reconnects``,
``evaluate_resume``, breadth) through the hysteresis under the subject ``global``;
``aggregate_global``; then ``aggregate_symbol`` again with the global verdict. The result is what
``MarketView.verdict`` and ``MarketView.global_verdict`` return.

Facts the thresholds rest on (LIVE 2026-10-10, Saturday 07:59 to 08:26 UTC, a quiet weekend
baseline from the user's PC): max gap between frames 0.69 s on the mark arrays, 0.42 s on
``!bookTicker``, 1.10 s per symbol on ``markPrice@1s``; 117 of 789 TRADING symbols had an
unchanged top for more than 30 s (so a fixed 2 s age would flag about half the market); the
all-symbol ``!bookTicker`` sends one row per symbol every 5 s at most and only on change; the
clock offset to the exchange is known only to about +/-147 ms, the width of the 293 ms REST round
trip, so an absolute lag limit below about 600 ms is meaningless on this link; ``|mid - mark|`` had
p50 1.3 bps, p99 11.8 bps and a maximum of 44.5 bps; the book prices of 1578 of 1578 checked
rows were on the tick and inside the price filter and the percent band. Weekday and volatile hours
are UNMEASURED.

Engineering bounds in this module carry the words "Engineering bound, no document id" in their
docstring; the other numbers are keys of the registry.
"""

import math
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Context, Decimal, InvalidOperation
from enum import StrEnum
from types import FunctionType, MappingProxyType
from typing import Annotated, Final, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader_domain.candles import Timeframe, last_closed_open_ms
from trader_domain.clock import (
    DEFAULT_DRIFT_BOUND_PPM,
    NS_PER_MS,
    NS_PER_S,
    PPM_DIVISOR,
    WALL_CLOCK_ALLOWANCE_NS,
    ClockOffsetState,
    OffsetEstimate,
    OffsetReason,
)
from trader_domain.contract_family import ContractFamily, ContractRecord, SessionGroup
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.market_models import MARKET_MARKET_MODELS_ORIGINALS, BookTop, MarkPriceTick
from trader_domain.order_book import BookState

# ---------------------------------------------------------------------------------------------
# Engineering bounds (no document id unless stated)
# ---------------------------------------------------------------------------------------------

MS_PER_S: Final = 1000
PERCENT_FULL: Final = 100
CENTI: Final = 100
"""Engineering bound, no document id: evidence keeps a deviation in hundredths of a basis point."""

MIN_LAG_SAMPLES: Final = 5
"""Engineering bound, no document id: fewer lag (or loop delay) samples than this in the window
prove nothing, so the verdict is UNKNOWN (a percentile of two samples is noise)."""

MAX_LAG_SAMPLES: Final = 50_000
"""Engineering bound, no document id: samples a window keeps. At 100 messages per second a 30 s
window holds about 3,000; a larger window drops its oldest sample and counts it."""

BASELINE_STEP_NS: Final = NS_PER_S
"""Engineering bound, no document id: the 30 s median is recorded for the 600 s baseline at most
once per second."""

REST_RTT_SAMPLES: Final = 8
"""Phase 3 rule MD-07: the median is taken over the last 8 small REST reads of a host."""

VERDICT_PERIOD_MS: Final = 1000
"""Engineering bound, no document id: the verdict publisher runs once per second (plan T13), so a
proof can be up to this much older than its evaluation moment."""

NEGATIVE_LAG_TOLERANCE_DIVISOR: Final = 10
"""Engineering bound, no document id: the tolerance beside the uncertainty is a tenth of
``data.lag_warn_ms``, at least ``NEGATIVE_LAG_MIN_TOLERANCE_MS``."""

NEGATIVE_LAG_MIN_TOLERANCE_MS: Final = 100
"""Engineering bound, no document id: a lag cannot be negative (an event is never received before it
happened); the clock estimate has an uncertainty, and ``data.lag_warn_ms`` / 10 or this much more
(the larger) is allowed on top of it before a negative p95 proves the offset estimate wrong."""

MAX_REST_HOSTS: Final = 8
"""Engineering bound, no document id: hosts a REST round trip window tracks (fapi and dapi)."""

STRUCTURAL_CLEAR_FACTOR: Final = 2
"""Phase 3 rule MD-54: DESYNC and CROSSED clear after twice ``data.clear_hold_s`` (60 s for 30)."""

TOPCHECK_MISMATCH_LIMIT: Final = 2
"""Phase 3 rule MD-33 and task T12: two consecutive top cross-check mismatches mean DESYNC."""

MARK_AGE_MIN_FOR_3S_PUSH_MS: Final = 7000
"""MI-Q01: ``data.max_age_ms.mark`` documents 7000 ms for the 3 s push; the registry default is
4000 for the 1 s push (decision D9), so a 3 s push needs at least this value (a rule of
``trader.config.consistency``)."""

SLOW_PUSH_MIN_SILENCE_MS: Final = 3500
"""Engineering bound, no document id (wire finding W1 of the chunk A review of 2026-10-10): the
COIN-M mark price canary pushes every 3 s at the 3 s speed (LIVE: median gap 2.999 s, maximum 3.29
s), so a connection silence limit below this value would read that link as DISCONNECTED all the
time. A rule of ``trader.config.consistency`` until the stream catalog makes that canary
independent of the speed (task T11 may then drop the rule)."""

CRITICAL_TIMEFRAMES: Final = (Timeframe.M15, Timeframe.H1, Timeframe.H4)
"""MARKET_INTELLIGENCE section 11 (``intel.critical.timeframes``): the decision frames whose closed
bars are CRITICAL inputs. A documented constant until the registry has a list key for it (T14)."""

MAX_EVIDENCE_ITEMS: Final = 16
"""Engineering bound, no document id: evidence items (name and number pairs) of one verdict."""

MAX_REASONS: Final = 16
"""Engineering bound, no document id: reasons of one verdict."""

MAX_NAME_CHARS: Final = 48
"""Engineering bound, no document id: characters of an evidence name, a host or a connection id."""

_ARITHMETIC: Final = Context(prec=2 * DECIMAL_MAX_DIGITS)
"""Differences, quotients and remainders of validated numbers (at most 40 digits) are exact."""
_BPS_PER_UNIT: Final = Decimal(10_000)
_PAIR_LENGTH: Final = 2
P50: Final = 50
P95: Final = 95
P99: Final = 99


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class NoTradeCode(StrEnum):
    """The four NO_TRADE codes of M§55 and GLOSSARY 2.12 that market data can raise (decision D16).

    No code is added in Phase 3: UNKNOWN maps to the code of the unverified input's class and the
    ``reasons`` of a verdict carry the nuance. ``NTC.CLOCK_SKEW`` belongs to Power.
    """

    STALE_MARKET_DATA = "NTC.STALE_MARKET_DATA"
    INVALID_PRICE = "NTC.INVALID_PRICE"
    MISSING_ORDER_BOOK = "NTC.MISSING_ORDER_BOOK"
    ABNORMAL_LATENCY = "NTC.ABNORMAL_LATENCY"


class DataState(StrEnum):
    """What an input (or a symbol) is: ten members in severity order, ``rank`` 0 to 9.

    FRESH and QUIET pass, LAGGING warns, UNKNOWN is unknown and the six between FAIL. QUIET is a
    PROVEN state (a REST proof covers the silence); EXCLUDED is a flag of a symbol verdict, not a
    member. ``LAGGING`` is also the state of any other WARN-level condition (a price deviation above
    the warn limit, a closed bar filled late, a mark price from the REST fallback).
    """

    FRESH = "FRESH"
    QUIET = "QUIET"
    LAGGING = "LAGGING"
    STALE = "STALE"
    GAP = "GAP"
    DESYNC = "DESYNC"
    CROSSED = "CROSSED"
    INVALID = "INVALID"
    DISCONNECTED = "DISCONNECTED"
    UNKNOWN = "UNKNOWN"

    @property
    def rank(self) -> int:
        """The position in severity order (FRESH 0 ... UNKNOWN 9); a higher rank is worse."""
        return _STATE_RANK[self]


_STATE_RANK: Final = MappingProxyType({state: index for index, state in enumerate(DataState)})


class VerdictStatus(StrEnum):
    """PASS, WARN, FAIL or UNKNOWN: the same words as ``trader.sys.preflight.model.CheckStatus``."""

    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
    WARN = "WARN"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


def status_of(state: DataState) -> VerdictStatus:
    """FRESH and QUIET are PASS, LAGGING is WARN, UNKNOWN is UNKNOWN, all others are FAIL."""
    if state in _PASSING_STATES:
        return VerdictStatus.PASS
    if state is DataState.LAGGING:
        return VerdictStatus.WARN
    if state is DataState.UNKNOWN:
        return VerdictStatus.UNKNOWN
    return VerdictStatus.FAIL


_PASSING_STATES: Final = frozenset({DataState.FRESH, DataState.QUIET})
_LONG_CLEAR_STATES: Final = frozenset({DataState.DESYNC, DataState.CROSSED})


def worse_state(first: DataState, second: DataState) -> DataState:
    """The state with the higher rank (the first one when they are equal)."""
    return second if second.rank > first.rank else first


class InputKind(StrEnum):
    """What a verdict is about. The first six belong to a symbol, the last six to everybody."""

    CONNECTION = "CONNECTION"
    MARK = "MARK"
    BOOK_TOP = "BOOK_TOP"
    PRICE = "PRICE"
    BOOK = "BOOK"
    CANDLES = "CANDLES"
    LATENCY = "LATENCY"
    REST_RTT = "REST_RTT"
    LOOP_LAG = "LOOP_LAG"
    RECONNECTS = "RECONNECTS"
    RESUME = "RESUME"
    BREADTH = "BREADTH"


SYMBOL_KINDS: Final = (
    InputKind.CONNECTION,
    InputKind.MARK,
    InputKind.BOOK_TOP,
    InputKind.PRICE,
    InputKind.BOOK,
    InputKind.CANDLES,
)
GLOBAL_KINDS: Final = (
    InputKind.LATENCY,
    InputKind.REST_RTT,
    InputKind.LOOP_LAG,
    InputKind.RECONNECTS,
    InputKind.RESUME,
    InputKind.BREADTH,
)
_LATENCY_KINDS: Final = frozenset({InputKind.LATENCY, InputKind.REST_RTT, InputKind.LOOP_LAG})


class GlobalState(StrEnum):
    """The state of the whole feed: OK < DEGRADED < NO_TRADE < UNKNOWN (UNKNOWN is the highest)."""

    OK = "OK"
    DEGRADED = "DEGRADED"
    NO_TRADE = "NO_TRADE"
    UNKNOWN = "UNKNOWN"

    @property
    def rank(self) -> int:
        """The position in severity order (OK 0 ... UNKNOWN 3)."""
        return _GLOBAL_RANK[self]


_GLOBAL_RANK: Final = MappingProxyType({state: index for index, state in enumerate(GlobalState)})
_GLOBAL_OF_STATUS: Final = MappingProxyType(
    {
        VerdictStatus.PASS: GlobalState.OK,
        VerdictStatus.WARN: GlobalState.DEGRADED,
        VerdictStatus.FAIL: GlobalState.NO_TRADE,
        VerdictStatus.UNKNOWN: GlobalState.UNKNOWN,
    }
)


class LinkPhase(StrEnum):
    """Where a WebSocket link is (the states of the hub's link policy, task T11)."""

    CONNECTING = "CONNECTING"
    SUBSCRIBING = "SUBSCRIBING"
    LIVE = "LIVE"
    RECONNECTING = "RECONNECTING"
    CLOSED = "CLOSED"


class Admission(StrEnum):
    """Whether a symbol is scored (rule MD-16)."""

    SCORED = "SCORED"
    EXCLUDED = "EXCLUDED"
    LISTING_UNKNOWN = "LISTING_UNKNOWN"


class BarLookup(StrEnum):
    """The result of the one REST ``klines(limit=2)`` look-up for an overdue closed bar (MD-13)."""

    NOT_ASKED = "NOT_ASKED"
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"


class Reason(StrEnum):
    """Why a verdict is what it is: the rule id, a dot, a short name. Stable, printable, ASCII."""

    # MD-01, MD-02: connections
    CONNECTION_SILENT = "MD-01.CONNECTION_SILENT"
    LINK_NOT_LIVE = "MD-01.LINK_NOT_LIVE"
    AWAITING_FIRST_FRAME = "MD-02.AWAITING_FIRST_FRAME"
    SUBSCRIPTION_SILENT = "MD-02.SUBSCRIPTION_SILENT"
    SUBSCRIPTION_UNPROVEN = "MD-02.SUBSCRIPTION_UNPROVEN"
    # MD-03, MD-04: reconnect storm, resume or clock step
    RECONNECT_BURST = "MD-03.RECONNECT_BURST"
    RECONNECT_STORM = "MD-03.RECONNECT_STORM"
    RESYNC_PENDING = "MD-04.RESYNC_PENDING"
    CLOCK_STEPPED = "MD-04.CLOCK_STEPPED"
    CLOCK_INVALIDATED = "MD-04.CLOCK_INVALIDATED"
    # MD-05, MD-06: lag
    LAG_ABOVE_WARN = "MD-05.LAG_ABOVE_WARN"
    LAG_ABOVE_MAX = "MD-05.LAG_ABOVE_MAX"
    CLOCK_UNUSABLE = "MD-05.CLOCK_UNUSABLE"
    LAG_SAMPLES_INSUFFICIENT = "MD-05.LAG_SAMPLES_INSUFFICIENT"
    LAG_EXCESS_WARN = "MD-06.LAG_EXCESS_WARN"
    LAG_EXCESS_FAIL = "MD-06.LAG_EXCESS_FAIL"
    # MD-07, MD-08: REST round trip, event loop
    REST_RTT_WARN = "MD-07.REST_RTT_WARN"
    REST_RTT_FAIL = "MD-07.REST_RTT_FAIL"
    REST_RTT_UNMEASURED = "MD-07.REST_RTT_UNMEASURED"
    LOOP_LAG_WARN = "MD-08.LOOP_LAG_WARN"
    LOOP_LAG_FAIL = "MD-08.LOOP_LAG_FAIL"
    LOOP_LAG_UNMEASURED = "MD-08.LOOP_LAG_UNMEASURED"
    # MD-10: mark price
    DEPENDENCY_DISCONNECTED = "MD-10.DEPENDENCY_DISCONNECTED"
    DEPENDENCY_UNKNOWN = "MD-10.DEPENDENCY_UNKNOWN"
    HEARTBEAT_MISSING = "MD-10.HEARTBEAT_MISSING"
    MARK_FROM_REST = "MD-10.MARK_FROM_REST"
    # MD-11: book top
    AWAITING_FIRST_ROW = "MD-11.AWAITING_FIRST_ROW"
    UNVERIFIED_SILENCE = "MD-11.UNVERIFIED_SILENCE"
    CONFIRMED_UNCHANGED = "MD-11.CONFIRMED_UNCHANGED"
    SESSION_CLOSED = "MD-11.SESSION_CLOSED"
    REST_AHEAD = "MD-11.REST_AHEAD"
    TOP_MISMATCH = "MD-11.TOP_MISMATCH"
    # MD-13, MD-41, MD-42: candles
    BAR_OVERDUE = "MD-13.BAR_OVERDUE"
    BAR_FILLED_LATE = "MD-13.BAR_FILLED_LATE"
    BAR_MISSING = "MD-13.BAR_MISSING"
    CANDLES_MISSING = "MD-13.CANDLES_MISSING"
    BACKFILL_PENDING = "MD-41.BACKFILL_PENDING"
    SERIES_INCOMPLETE = "MD-41.SERIES_INCOMPLETE"
    REST_MISMATCH_REPLACED = "MD-42.REST_MISMATCH_REPLACED"
    # MD-16: status and listing
    STATUS_NOT_TRADING = "MD-16.STATUS_NOT_TRADING"
    NOT_LISTED = "MD-16.NOT_LISTED"
    LISTING_STALE = "MD-16.LISTING_STALE"
    # MD-20 to MD-24: price sanity
    NO_PRICE_YET = "MD-20.NO_PRICE_YET"
    PRICE_NOT_POSITIVE = "MD-20.PRICE_NOT_POSITIVE"
    QTY_NOT_POSITIVE = "MD-20.QTY_NOT_POSITIVE"
    OFF_TICK = "MD-21.OFF_TICK"
    OUT_OF_RANGE = "MD-21.OUT_OF_RANGE"
    OUTSIDE_PERCENT_BAND = "MD-22.OUTSIDE_PERCENT_BAND"
    CROSSED_TOP = "MD-23.CROSSED_TOP"
    EMPTY_SIDE = "MD-23.EMPTY_SIDE"
    DEVIATION_MID_OUTLIER = "MD-24.DEVIATION_MID_OUTLIER"
    DEVIATION_MARK_OUTLIER = "MD-24.DEVIATION_MARK_OUTLIER"
    DEVIATION_UNATTRIBUTED = "MD-24.DEVIATION_UNATTRIBUTED"
    # MD-30 to MD-35: order book integrity
    BOOK_SYNCING = "MD-30.BOOK_SYNCING"
    BOOK_DESYNC = "MD-30.BOOK_DESYNC"
    BOOK_TOP_MISMATCH = "MD-33.BOOK_TOP_MISMATCH"
    BOOK_RESYNC_STORM = "MD-34.BOOK_RESYNC_STORM"
    BOOK_UNVERIFIED = "MD-35.BOOK_UNVERIFIED"
    # MD-52, MD-53, MD-54: breadth, aggregation, hysteresis
    BREADTH_FEED_FAULT = "MD-52.BREADTH_FEED_FAULT"
    BREADTH_DEGRADED = "MD-52.BREADTH_DEGRADED"
    BREADTH_NO_SYMBOLS = "MD-52.BREADTH_NO_SYMBOLS"
    INPUT_MISSING = "MD-53.INPUT_MISSING"
    HOLD_PENDING = "MD-54.HOLD_PENDING"


type Evidence = tuple[tuple[str, int], ...]
"""The numbers behind a verdict: (name, integer) pairs, for example ``("age_ms", 4100)``."""


_UNMEASURED_REASONS: Final = frozenset(
    {
        Reason.CLOCK_UNUSABLE,
        Reason.LAG_SAMPLES_INSUFFICIENT,
        Reason.REST_RTT_UNMEASURED,
        Reason.LOOP_LAG_UNMEASURED,
        Reason.INPUT_MISSING,
    }
)
"""The reasons that say "nothing was measured": a clock that cannot be used, too few lag samples,
no REST round trip, no loop delay, an input that was not supplied. A latency-class verdict that is
UNKNOWN for these reasons ONLY has not measured a slow feed, it has measured nothing, so it raises
STALE_MARKET_DATA ("freshness cannot be proven"), not ABNORMAL_LATENCY (the adversary review of
2026-10-11 settled D13 against D16 this way: a start-up must not read as abnormal latency)."""


def _latency_code(state: DataState, reasons: Sequence[Reason]) -> NoTradeCode:
    """ABNORMAL_LATENCY for a measured fault, STALE_MARKET_DATA for "nothing was measured"."""
    if state is DataState.UNKNOWN and reasons and _UNMEASURED_REASONS.issuperset(reasons):
        return NoTradeCode.STALE_MARKET_DATA
    return NoTradeCode.ABNORMAL_LATENCY


def ntc_code_for(
    kind: InputKind, state: DataState, reasons: Sequence[Reason]
) -> NoTradeCode | None:
    """The NO_TRADE code that a failing (or unknown) input raises, or None when it raises none.

    FRESH, QUIET and LAGGING raise nothing. Latency-class inputs (latency, REST round trip, loop
    lag) raise ABNORMAL_LATENCY when something was MEASURED to be slow (FAIL) or when an UNKNOWN
    verdict carries any reason other than the unmeasured ones (``_UNMEASURED_REASONS``): an
    UNKNOWN verdict whose reasons are ALL unmeasured, which is what a start-up or an unusable clock
    gives, raises STALE_MARKET_DATA instead, because no latency was observed. ``reasons`` are the
    reasons of the verdict (an empty tuple reads as "something measured"). The order book raises
    MISSING_ORDER_BOOK in every failing state; an invalid price raises INVALID_PRICE; DESYNC and
    CROSSED (a book problem found on a top or a ticker) raise MISSING_ORDER_BOOK; everything else
    (STALE, GAP, DISCONNECTED, and UNKNOWN of a feed, mark, candle, price, breadth, reconnect or
    resume input) raises STALE_MARKET_DATA (decisions D13 and D16, settled by the review).
    """
    if state.rank <= DataState.LAGGING.rank:
        return None
    if kind in _LATENCY_KINDS:
        return _latency_code(state, reasons)
    if kind is InputKind.BOOK:
        return NoTradeCode.MISSING_ORDER_BOOK
    if state is DataState.INVALID:
        return NoTradeCode.INVALID_PRICE
    if state in _LONG_CLEAR_STATES:
        return NoTradeCode.MISSING_ORDER_BOOK
    return NoTradeCode.STALE_MARKET_DATA


def _ordered_codes(codes: Iterable[NoTradeCode]) -> tuple[NoTradeCode, ...]:
    chosen = set(codes)
    return tuple(code for code in NoTradeCode if code in chosen)


# ---------------------------------------------------------------------------------------------
# Verdicts
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class InputVerdict:
    """What one input is: a state, its status, the rule ids behind it and the numbers.

    ``status`` is always ``status_of(state)`` (checked on construction). Anything but PASS carries
    at least one reason. ``since_mono_ns`` is the monotonic reading at which the evidence for the
    condition began (the last frame, the last change) when the facts say so, else None; the output
    of ``VerdictHysteresis`` sets it to the moment the shown state was entered. ``enter_hold_ms``
    is above 0 only on a statistical FAIL (a lag or a price deviation): the condition must last
    that long before the hysteresis shows FAIL, and it shows LAGGING meanwhile (MD-54).
    """

    kind: InputKind
    state: DataState
    status: VerdictStatus
    reasons: tuple[Reason, ...] = ()
    since_mono_ns: int | None = None
    evidence: Evidence = ()
    enter_hold_ms: int = 0

    def __post_init__(self) -> None:
        """Refuse a verdict that contradicts itself."""
        if not _is_member(self.kind, InputKind) or not _is_member(self.state, DataState):
            raise TypeError("kind and state must be members of their enums")
        if self.status is not status_of(self.state):
            raise ValueError("status does not follow from the state")
        if not _is_member(self.reasons, tuple) or len(self.reasons) > MAX_REASONS:
            raise ValueError("reasons must be a short tuple")
        if not all(_is_member(reason, Reason) for reason in self.reasons):
            raise TypeError("reasons must be Reason members")
        if self.status is not VerdictStatus.PASS and not self.reasons:
            raise ValueError("a verdict that is not PASS must carry a reason")
        if self.since_mono_ns is not None and (
            type(self.since_mono_ns) is not int or self.since_mono_ns < 0
        ):
            raise ValueError("since_mono_ns is a non-negative int or None")
        if type(self.enter_hold_ms) is not int or self.enter_hold_ms < 0:
            raise ValueError("enter_hold_ms is a non-negative int")
        if self.enter_hold_ms and self.state.rank <= DataState.LAGGING.rank:
            raise ValueError("only a FAIL or UNKNOWN verdict can have an entry hold")
        _check_evidence(self.evidence)

    def number(self, name: str) -> int | None:
        """The evidence value called ``name``, or None."""
        for key, value in self.evidence:
            if key == name:
                return value
        return None


def _is_member(value: object, enum_type: type) -> bool:
    return isinstance(value, enum_type)


def _check_evidence(evidence: object) -> None:
    if not isinstance(evidence, tuple) or len(evidence) > MAX_EVIDENCE_ITEMS:
        raise ValueError("evidence must be a short tuple")
    for item in evidence:
        if not isinstance(item, tuple) or len(item) != _PAIR_LENGTH:
            raise ValueError("an evidence item is a (name, number) pair")
        name, value = item
        if (
            type(name) is not str
            or not name
            or len(name) > MAX_NAME_CHARS
            or not name.isascii()
            or not name.isprintable()
            or type(value) is not int
        ):
            raise ValueError("an evidence item is a printable ASCII name and an int")


def _make(
    kind: InputKind,
    state: DataState,
    reasons: tuple[Reason, ...] = (),
    *,
    since: int | None = None,
    evidence: Evidence = (),
    hold_ms: int = 0,
) -> InputVerdict:
    return InputVerdict(
        kind=kind,
        state=state,
        status=status_of(state),
        reasons=reasons,
        since_mono_ns=since,
        evidence=evidence,
        enter_hold_ms=hold_ms,
    )


@dataclass(frozen=True, slots=True)
class _Finding:
    """One thing an evaluator found: a state, the rule, and the hold that applies to a FAIL."""

    state: DataState
    reason: Reason
    hold_ms: int = 0


def _decide(
    kind: InputKind,
    findings: Sequence[_Finding],
    *,
    since: int | None = None,
    evidence: Evidence = (),
) -> InputVerdict:
    """The verdict of the worst finding; reasons from the worst to the mildest, no repeats.

    The hold of the verdict is the smallest hold among ALL the findings above LAGGING, whatever
    their state: a held statistical FAIL (a price outside the percent band, a deviation from the
    mark) beside an immediate structural one (a crossed top, an empty side, a state that is
    UNKNOWN) must not delay the immediate one, because the hysteresis would show LAGGING for the
    length of the hold and the gate would stay open (MD-23, MD-54; fail closed). The verdict keeps
    the worst state, and with an immediate finding beside it that state is shown at once.
    """
    if not findings:
        return _make(kind, DataState.FRESH, since=since, evidence=evidence)
    ordered = sorted(findings, key=lambda found: -found.state.rank)
    worst = ordered[0].state
    failing_holds = [
        found.hold_ms for found in ordered if found.state.rank > DataState.LAGGING.rank
    ]
    hold = min(failing_holds) if failing_holds else 0
    reasons = tuple(dict.fromkeys(found.reason for found in ordered))
    return _make(kind, worst, reasons, since=since, evidence=evidence, hold_ms=hold)


def _missing(kind: InputKind, now_mono_ns: int) -> InputVerdict:
    """An input that was not supplied is UNKNOWN, never PASS (fail closed)."""
    return _make(kind, DataState.UNKNOWN, (Reason.INPUT_MISSING,), since=now_mono_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionVerdict:
    """The verdict of one WebSocket connection, named by the hub (like ``fstream/public``)."""

    connection_id: str
    verdict: InputVerdict

    def __post_init__(self) -> None:
        """Refuse an unusable name or a verdict of another kind."""
        name = self.connection_id
        if (
            type(name) is not str
            or not name
            or len(name) > MAX_NAME_CHARS
            or not name.isprintable()
        ):
            raise ValueError("connection_id must be a short printable name")
        if self.verdict.kind is not InputKind.CONNECTION:
            raise ValueError("a connection verdict is a CONNECTION input")


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolRequirements:
    """Which optional inputs are CRITICAL for one symbol.

    ``book`` is True for a symbol that keeps a local order book (the watch set, ``book.*``);
    ``candles`` is True when the closed bars of the decision frames matter (they always do for an
    entry decision; a status screen may ask for False). A symbol without a local book has no depth
    input: an entry on it needs an on-demand snapshot (Phase 4 decides how old it may be).
    """

    book: bool
    candles: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class GlobalVerdict:
    """The state of the whole feed and the faults that belong to everybody.

    ``state`` is the worst status of the six global inputs mapped to OK, DEGRADED, NO_TRADE or
    UNKNOWN; a global input that was not supplied counts as UNKNOWN. ``symbol_floor`` is the lowest
    state any symbol may show: UNKNOWN while the global state is UNKNOWN (nothing is proven),
    LAGGING while latency warns or fails (MD-05: "LAGGING for all"), else FRESH.
    ``floor_reasons`` are the reasons behind a floor above FRESH. ``ntc_codes`` are the codes of the
    global inputs that FAIL or are UNKNOWN. ``rest_state`` is the status of the REST round trip.
    """

    state: GlobalState
    reasons: tuple[Reason, ...]
    ntc_codes: tuple[NoTradeCode, ...]
    inputs: tuple[InputVerdict, ...]
    connections: tuple[ConnectionVerdict, ...]
    clock_state: ClockOffsetState | None
    rest_state: VerdictStatus
    symbol_floor: DataState
    floor_reasons: tuple[Reason, ...]
    as_of_mono_ns: int

    @property
    def allows_entries(self) -> bool:
        """True while the global state is OK or DEGRADED (NO_TRADE and UNKNOWN close the gate)."""
        return self.state in (GlobalState.OK, GlobalState.DEGRADED)


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolVerdict:
    """What the data quality says about one symbol.

    ``own_state`` is the maximum rank over the critical inputs; ``state`` also applies the global
    floor. ``excluded`` marks a symbol that is not TRADING (or not listed): shown, never scored, its
    state is UNKNOWN by construction and its gate is closed. ``provisional`` is True when no global
    verdict was applied yet (the gate is then closed, and ``own_state`` feeds the breadth rule).
    ``ntc_codes`` are the codes of the failing critical inputs plus, while the global state closes
    the gate, the global codes.

    ``gate_open`` is NECESSARY for an entry and not sufficient. ``book_judged`` says whether the
    order book was one of the critical inputs: it is False for the symbols that keep no local book
    (about 800 of 819), whose verdict never looked at depth. M§55 makes a missing order book a NO
    TRADE condition, so an entry on such a symbol needs a snapshot taken on demand (the hub offers
    ``depth_snapshot``; Phase 4 decides how fresh it must be) on top of an open gate (T9 review
    F10).
    """

    symbol: str
    family: ContractFamily
    session_group: SessionGroup
    state: DataState
    own_state: DataState
    excluded: bool
    provisional: bool
    inputs: tuple[InputVerdict, ...]
    reasons: tuple[Reason, ...]
    gate_open: bool
    ntc_codes: tuple[NoTradeCode, ...]
    as_of_mono_ns: int
    book_judged: bool = False

    @property
    def status(self) -> VerdictStatus:
        """The status of ``state``."""
        return status_of(self.state)


# ---------------------------------------------------------------------------------------------
# The policy
# ---------------------------------------------------------------------------------------------

_PositiveInt = Annotated[int, Field(strict=True, gt=0)]
_Fraction = Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]

POLICY_KEYS: Final = MappingProxyType(
    {
        "data.max_age_ms.book_top": "max_age_book_top_ms",
        "data.max_age_ms.book_top_throttled": "max_age_book_top_throttled_ms",
        "data.max_age_ms.mark": "max_age_mark_ms",
        "data.max_age_ms.mark_rest": "max_age_mark_rest_ms",
        "data.max_age_ms.bar_close": "max_age_bar_close_ms",
        "data.max_msg_age_ms": "max_msg_age_ms",
        "data.conn_silence_ms": "conn_silence_ms",
        "data.first_msg_deadline_ms": "first_msg_deadline_ms",
        "data.reconnect_storm_n": "reconnect_storm_n",
        "data.reconnect_storm_window_s": "reconnect_storm_window_s",
        "data.lag_window_s": "lag_window_s",
        "data.lag_warn_ms": "lag_warn_ms",
        "data.max_lag_ms": "max_lag_ms",
        "data.enter_hold_ms.lag": "enter_hold_lag_ms",
        "data.lag_baseline_s": "lag_baseline_s",
        "data.lag_excess_warn_ms": "lag_excess_warn_ms",
        "data.lag_excess_fail_ms": "lag_excess_fail_ms",
        "data.rest_rtt_warn_ms": "rest_rtt_warn_ms",
        "data.rest_rtt_fail_ms": "rest_rtt_fail_ms",
        "data.loop_lag_warn_ms": "loop_lag_warn_ms",
        "data.loop_lag_fail_ms": "loop_lag_fail_ms",
        "data.silence_k": "silence_k",
        "data.silence_cap_s": "silence_cap_s",
        "data.activity_window_s": "activity_window_s",
        "data.verify_interval_s": "verify_interval_s",
        "data.verify_max_age_s": "verify_max_age_s",
        "data.verify_grace_ms": "verify_grace_ms",
        "data.verify_grace_throttled_ms": "verify_grace_throttled_ms",
        "data.warn_dev_bps": "warn_dev_bps",
        "data.max_dev_bps": "max_dev_bps",
        "data.enter_hold_ms.dev": "enter_hold_dev_ms",
        "data.clear_hold_s": "clear_hold_s",
        "data.global_warn_frac": "global_warn_frac",
        "data.global_stale_frac": "global_stale_frac",
        "data.candle_vol_tol_frac": "candle_vol_tol_frac",
        "data.backfill_deadline_s": "backfill_deadline_s",
    }
)
"""Registry key name -> ``QualityPolicy`` field, for every ``data.*`` key of task T9."""

_FIELD_KEYS: Final = MappingProxyType({field_name: key for key, field_name in POLICY_KEYS.items()})


@dataclass(frozen=True, slots=True)
class _Ordering:
    """A rule between two policy fields: ``low * low_scale`` below (or not above) ``high * ...``."""

    low: str
    high: str
    strict: bool = True
    low_scale: int = 1
    high_scale: int = 1


_ORDERINGS: Final = (
    _Ordering("lag_warn_ms", "max_lag_ms"),
    _Ordering("lag_excess_warn_ms", "lag_excess_fail_ms"),
    _Ordering("rest_rtt_warn_ms", "rest_rtt_fail_ms"),
    _Ordering("loop_lag_warn_ms", "loop_lag_fail_ms"),
    _Ordering("warn_dev_bps", "max_dev_bps"),
    _Ordering("verify_interval_s", "verify_max_age_s"),
    _Ordering("verify_grace_ms", "verify_grace_throttled_ms"),
    _Ordering("global_warn_frac", "global_stale_frac"),
    _Ordering("conn_silence_ms", "first_msg_deadline_ms"),
    _Ordering("max_age_book_top_ms", "max_age_book_top_throttled_ms", strict=False),
    _Ordering("lag_window_s", "lag_baseline_s", strict=False),
    _Ordering("verify_grace_throttled_ms", "verify_max_age_s", high_scale=MS_PER_S),
    _Ordering("max_age_book_top_throttled_ms", "silence_cap_s", strict=False, high_scale=MS_PER_S),
)


@dataclass(frozen=True, slots=True)
class PolicyContradiction:
    """A rule between thresholds that a set of values breaks: the registry key and the message."""

    key: str
    message: str


def policy_contradictions(values: Mapping[str, float]) -> tuple[PolicyContradiction, ...]:
    """The rules between thresholds that ``values`` (policy field name -> number) breaks.

    A rule whose two fields are not both in ``values`` is not evaluated. One definition serves the
    policy (``QualityPolicy`` refuses a contradiction), the configuration loader (its cross-key
    checks use these rules through ``POLICY_KEYS``) and the tests.
    """
    found: list[PolicyContradiction] = []
    for rule in _ORDERINGS:
        if rule.low not in values or rule.high not in values:
            continue
        low = values[rule.low] * rule.low_scale
        high = values[rule.high] * rule.high_scale
        broken = low >= high if rule.strict else low > high
        if broken:
            relation = "below" if rule.strict else "not above"
            found.append(
                PolicyContradiction(
                    _FIELD_KEYS[rule.low],
                    f"{_FIELD_KEYS[rule.low]} must be {relation} {_FIELD_KEYS[rule.high]}",
                )
            )
    cadence = _proof_cadence_contradiction(values)
    if cadence is not None:
        found.append(cadence)
    return tuple(found)


_CADENCE_FIELDS: Final = (
    "verify_interval_s",
    "verify_grace_throttled_ms",
    "rest_rtt_fail_ms",
    "verify_max_age_s",
)


def _proof_cadence_contradiction(values: Mapping[str, float]) -> PolicyContradiction | None:
    """The proofs must arrive often enough to keep a quiet symbol QUIET (T9 review F5).

    A proof is usable only after its grace (the throttled one is the longest), the next proof comes
    one ``data.verify_interval_s`` later after a REST round trip (at worst the FAIL limit
    ``data.rest_rtt_fail_ms``), and the verdict publisher looks once per ``VERDICT_PERIOD_MS``. If
    that total reaches ``data.verify_max_age_s``, every proof is already too old at the moment the
    next one becomes usable, and every silent symbol turns STALE between two proofs although the
    network is healthy (a policy of interval 179 and max age 180 was accepted before).
    """
    if any(name not in values for name in _CADENCE_FIELDS):
        return None
    worst_age_ms = (
        values["verify_interval_s"] * MS_PER_S
        + values["verify_grace_throttled_ms"]
        + values["rest_rtt_fail_ms"]
        + VERDICT_PERIOD_MS
    )
    if worst_age_ms >= values["verify_max_age_s"] * MS_PER_S:
        return PolicyContradiction(
            _FIELD_KEYS["verify_interval_s"],
            "data.verify_interval_s plus data.verify_grace_throttled_ms, data.rest_rtt_fail_ms and "
            "one verdict period must be below data.verify_max_age_s: a proof would be too old "
            "before the next one is usable",
        )
    return None


class QualityPolicy(BaseModel):
    """Every threshold of the data-quality rules (Appendix A of the Phase 3 design), NO defaults.

    The composition root builds it from the ``data.*`` keys with ``from_values``; a test builds it
    from the registry defaults. A value that contradicts another (see ``policy_contradictions``) is
    refused at construction. The field names follow the key names: ``data.max_age_ms.mark`` is
    ``max_age_mark_ms``, ``data.enter_hold_ms.lag`` is ``enter_hold_lag_ms``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    max_age_book_top_ms: _PositiveInt
    max_age_book_top_throttled_ms: _PositiveInt
    max_age_mark_ms: _PositiveInt
    max_age_mark_rest_ms: _PositiveInt
    max_age_bar_close_ms: _PositiveInt
    max_msg_age_ms: _PositiveInt
    conn_silence_ms: _PositiveInt
    first_msg_deadline_ms: _PositiveInt
    reconnect_storm_n: _PositiveInt
    reconnect_storm_window_s: _PositiveInt
    lag_window_s: _PositiveInt
    lag_warn_ms: _PositiveInt
    max_lag_ms: _PositiveInt
    enter_hold_lag_ms: _PositiveInt
    lag_baseline_s: _PositiveInt
    lag_excess_warn_ms: _PositiveInt
    lag_excess_fail_ms: _PositiveInt
    rest_rtt_warn_ms: _PositiveInt
    rest_rtt_fail_ms: _PositiveInt
    loop_lag_warn_ms: _PositiveInt
    loop_lag_fail_ms: _PositiveInt
    silence_k: _PositiveInt
    silence_cap_s: _PositiveInt
    activity_window_s: _PositiveInt
    verify_interval_s: _PositiveInt
    verify_max_age_s: _PositiveInt
    verify_grace_ms: _PositiveInt
    verify_grace_throttled_ms: _PositiveInt
    warn_dev_bps: _PositiveInt
    max_dev_bps: _PositiveInt
    enter_hold_dev_ms: _PositiveInt
    clear_hold_s: _PositiveInt
    global_warn_frac: _Fraction
    global_stale_frac: _Fraction
    candle_vol_tol_frac: _Fraction
    backfill_deadline_s: _PositiveInt

    @model_validator(mode="after")
    def _no_contradiction(self) -> Self:
        broken = policy_contradictions(
            {name: getattr(self, name) for name in type(self).model_fields}
        )
        if broken:
            raise ValueError("; ".join(item.message for item in broken))
        return self

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> Self:
        """Build the policy from registry values (key name -> value); extra keys are ignored.

        Raises:
            ValueError: a ``data.*`` key of ``POLICY_KEYS`` is missing, a value has the wrong type,
                or the values contradict each other. Nothing is defaulted.
        """
        missing = [key for key in POLICY_KEYS if key not in values]
        if missing:
            raise ValueError("data-quality keys missing: " + ", ".join(missing))
        return cls.model_validate({POLICY_KEYS[key]: values[key] for key in POLICY_KEYS})

    @property
    def reconnect_warn_n(self) -> int:
        """Reconnects that make the global state DEGRADED: half the storm count, rounded up."""
        return (self.reconnect_storm_n + 1) // 2

    @property
    def clear_hold_ns(self) -> int:
        """``clear_hold_s`` in nanoseconds."""
        return self.clear_hold_s * NS_PER_S


class BookPolicy(BaseModel):
    """The two ``book.*`` thresholds that the book rules read (registered by task T12).

    ``verify_max_age_s`` is ``book.verify_max_age_s`` (a book not verified for longer is UNKNOWN)
    and ``max_resyncs_per_hour`` is ``book.max_resyncs_per_hour`` (more resyncs than this in an hour
    leave the book out until the window slides). No defaults.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    verify_max_age_s: _PositiveInt
    max_resyncs_per_hour: _PositiveInt


# ---------------------------------------------------------------------------------------------
# Samples and percentiles (pure statistics; the hub owns the tasks that feed them)
# ---------------------------------------------------------------------------------------------


def _rank(count: int, percent: int) -> int:
    """The 1-based nearest rank of ``percent`` among ``count`` sorted values (integer maths)."""
    return -(-percent * count // PERCENT_FULL)


def nearest_rank_percentile(values: Sequence[float], percent: int) -> float | None:
    """The nearest-rank percentile of ``values`` (always one of them), or None when empty.

    ``percent`` is an int from 1 to 100; the rank is ``ceil(percent * n / 100)`` in integer
    arithmetic, so there is no floating-point rounding at a boundary (p95 of 100 values is the
    95th).
    """
    if not 0 < percent <= PERCENT_FULL:
        raise ValueError("percent must be from 1 to 100")
    if not values:
        return None
    return sorted(values)[_rank(len(values), percent) - 1]


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowStats:
    """Count and p50, p95, p99 (nearest rank) of the samples in a window; None when empty."""

    n: int
    p50: float | None
    p95: float | None
    p99: float | None


class SampleWindow:
    """Samples of the last ``window_ns`` nanoseconds with percentiles, bounded in size.

    ``add`` takes the monotonic reading of the sample and its value; a non-finite value is refused
    and counted, a reading that goes backwards is clamped to the last one and counted, and a window
    that would exceed ``max_samples`` drops its oldest sample and counts it. ``stats(now)`` forgets
    what is older than the window first. Not thread safe.
    """

    def __init__(self, window_ns: int, max_samples: int = MAX_LAG_SAMPLES) -> None:
        """Create an empty window."""
        if window_ns <= 0 or max_samples <= 0:
            raise ValueError("window_ns and max_samples must be positive")
        self._window_ns = window_ns
        self._max_samples = max_samples
        self._samples: deque[tuple[int, float]] = deque()
        self.rejected = 0
        self.reordered = 0
        self.dropped = 0

    def add(self, mono_ns: int, value: float) -> bool:
        """Keep one sample; False (and counted) when ``value`` is not finite."""
        if not math.isfinite(value):
            self.rejected += 1
            return False
        if self._samples and mono_ns < self._samples[-1][0]:
            self.reordered += 1
            mono_ns = self._samples[-1][0]
        self._samples.append((mono_ns, float(value)))
        if len(self._samples) > self._max_samples:
            self._samples.popleft()
            self.dropped += 1
        return True

    def stats(self, now_mono_ns: int) -> WindowStats:
        """Count and percentiles of the samples at or after ``now - window``."""
        horizon = now_mono_ns - self._window_ns
        while self._samples and self._samples[0][0] < horizon:
            self._samples.popleft()
        values = sorted(value for _, value in self._samples)
        count = len(values)
        if not count:
            return WindowStats(n=0, p50=None, p95=None, p99=None)
        return WindowStats(
            n=count,
            p50=values[_rank(count, P50) - 1],
            p95=values[_rank(count, P95) - 1],
            p99=values[_rank(count, P99) - 1],
        )

    def __len__(self) -> int:
        """How many samples are held now (before the next ``stats`` forgets old ones)."""
        return len(self._samples)


@dataclass(frozen=True, slots=True, kw_only=True)
class LagStats:
    """Lag percentiles over the window plus the offset-free baseline (MD-05, MD-06).

    ``trailing_min`` is the smallest 30 s median seen over the baseline span (the current median
    included); ``excess_p50`` is the current median minus it, never negative.
    """

    n: int
    p50: float | None
    p95: float | None
    p99: float | None
    trailing_min: float | None
    excess_p50: float | None


class LatencyTracker:
    """Keeps the lag of received frames: percentiles of a window and an offset-free baseline.

    ``add(recv_mono_ns, lag_ms)`` takes the monotonic reading at receipt and the lag in
    milliseconds (``corrected_lag_ms``). The tracker records the window median at most once per
    ``BASELINE_STEP_NS`` (while the window holds ``MIN_LAG_SAMPLES``) and keeps those points for
    ``baseline_ns``; ``stats`` reports the window percentiles and the excess of the current median
    over the smallest recorded one. The excess does not depend on the clock offset, so it still
    works when the REST-derived offset is wrong. Not thread safe.
    """

    def __init__(self, window_ns: int, baseline_ns: int) -> None:
        """Create an empty tracker; the baseline span must be at least the window."""
        if baseline_ns < window_ns:
            raise ValueError("baseline_ns must not be below window_ns")
        self._window = SampleWindow(window_ns)
        self._baseline_ns = baseline_ns
        self._points: deque[tuple[int, float]] = deque(maxlen=baseline_ns // BASELINE_STEP_NS + 2)
        self._next_point_ns = 0

    @property
    def rejected(self) -> int:
        """Samples refused because the lag was not finite."""
        return self._window.rejected

    def add(self, recv_mono_ns: int, lag_ms: float) -> bool:
        """Keep one lag sample; False when ``lag_ms`` is not finite."""
        kept = self._window.add(recv_mono_ns, lag_ms)
        if kept and recv_mono_ns >= self._next_point_ns:
            current = self._window.stats(recv_mono_ns)
            if current.n >= MIN_LAG_SAMPLES and current.p50 is not None:
                self._points.append((recv_mono_ns, current.p50))
                self._next_point_ns = recv_mono_ns + BASELINE_STEP_NS
        return kept

    def stats(self, now_mono_ns: int) -> LagStats:
        """The percentiles of the window ending at ``now`` and the baseline excess."""
        window = self._window.stats(now_mono_ns)
        if window.n == 0 or window.p50 is None:
            return LagStats(n=0, p50=None, p95=None, p99=None, trailing_min=None, excess_p50=None)
        horizon = now_mono_ns - self._baseline_ns
        floor = min(
            [window.p50, *(median for stamp, median in self._points if stamp >= horizon)],
        )
        return LagStats(
            n=window.n,
            p50=window.p50,
            p95=window.p95,
            p99=window.p99,
            trailing_min=floor,
            excess_p50=window.p50 - floor,
        )


def corrected_lag_ms(received_utc_ns: int, offset_ns: int, event_ms: int) -> float:
    """Milliseconds from the exchange's event time to the receipt, on the exchange's clock.

    ``offset_ns`` is the exchange clock minus the host clock (``OffsetEstimate.offset_ns``), so the
    host reading at receipt plus the offset is the exchange time of receipt, and the lag is that
    minus ``E`` (the event time of the frame). Its uncertainty is the estimate's uncertainty.
    """
    return (received_utc_ns + offset_ns - event_ms * NS_PER_MS) / NS_PER_MS


def uncertainty_ms_of(estimate: OffsetEstimate) -> float | None:
    """The clock estimate's uncertainty in ms, or None when the estimate is not usable."""
    if not estimate.usable_for_signing or estimate.uncertainty_ns is None:
        return None
    return estimate.uncertainty_ns / NS_PER_MS


def is_overage_message(lag_ms: float, policy: QualityPolicy) -> bool:
    """True when a stream element was already older than ``data.max_msg_age_ms`` at receipt (MD-10).

    The hub drops such an element and counts it. ``lag_ms`` is ``corrected_lag_ms`` of the element.
    """
    return lag_ms > policy.max_msg_age_ms


class ActivityRate:
    """An exponentially decaying average of how often a top changes, in changes per second.

    ``observe(now)`` counts one change; the weight of a change fades with the time constant
    ``window_s`` (``data.activity_window_s``), so the rate reads the recent past. A new tracker
    reads 0 and warms up over about one time constant, which makes the adaptive silence timeout
    LONGER (more lenient) at first, never shorter. A reading that goes backwards is clamped and
    counted. Not thread safe.
    """

    def __init__(self, window_s: int) -> None:
        """Create a tracker with the time constant ``window_s`` seconds."""
        if window_s <= 0:
            raise ValueError("window_s must be positive")
        self._tau_ns = window_s * NS_PER_S
        self._weight = 0.0
        self._last_ns: int | None = None
        self.backward_steps = 0

    def _decayed(self, now_mono_ns: int) -> tuple[float, int]:
        if self._last_ns is None:
            return 0.0, now_mono_ns
        if now_mono_ns < self._last_ns:
            self.backward_steps += 1
            now_mono_ns = self._last_ns
        elapsed = now_mono_ns - self._last_ns
        return self._weight * math.exp(-elapsed / self._tau_ns), now_mono_ns

    def observe(self, now_mono_ns: int, count: int = 1) -> None:
        """Count ``count`` changes seen at ``now_mono_ns``."""
        if count <= 0:
            raise ValueError("count must be positive")
        weight, moment = self._decayed(now_mono_ns)
        self._weight = weight + count
        self._last_ns = moment

    def rate_per_s(self, now_mono_ns: int) -> float:
        """Changes per second as of ``now_mono_ns`` (0.0 before the first change)."""
        weight, _ = self._decayed(now_mono_ns)
        return weight / (self._tau_ns / NS_PER_S)


class RestRttWindow:
    """The last ``REST_RTT_SAMPLES`` round trips of small public REST reads, per host (MD-07).

    A host is a short name (``fapi``, ``dapi``): the two hosts differ by a factor of about 1.8
    (LIVE), so the check uses one median per host and never one number. Only small reads belong
    here (at most 64 KiB, so the round trip is not a download time): the hub filters. Samples carry
    the monotonic reading so that old ones stop counting. Not thread safe.
    """

    def __init__(self) -> None:
        """Create an empty window."""
        self._hosts: dict[str, deque[tuple[int, float]]] = {}

    def add(self, host: str, mono_ns: int, rtt_ms: float) -> bool:
        """Keep one round trip of ``host``; False when ``rtt_ms`` is not finite or is negative."""
        if (
            type(host) is not str
            or not host
            or len(host) > MAX_NAME_CHARS
            or not host.isascii()
            or not host.isalnum()
        ):
            raise ValueError("host is a short ASCII alphanumeric name")
        if not math.isfinite(rtt_ms) or rtt_ms < 0:
            return False
        samples = self._hosts.get(host)
        if samples is None:
            if len(self._hosts) >= MAX_REST_HOSTS:
                raise ValueError("too many REST hosts")
            samples = self._hosts[host] = deque(maxlen=REST_RTT_SAMPLES)
        samples.append((mono_ns, float(rtt_ms)))
        return True

    def hosts(self) -> tuple[str, ...]:
        """The hosts that ever reported a round trip, sorted."""
        return tuple(sorted(self._hosts))

    def forget(self, host: str) -> None:
        """Drop everything known about ``host`` (a family that left the universe, T9 review F8).

        A host that reported once and then went quiet makes the verdict UNKNOWN for everybody
        (``evaluate_rest_rtt``), so the hub forgets a host that it no longer uses.
        """
        self._hosts.pop(host, None)

    def median_ms(self, host: str, now_mono_ns: int, max_age_ns: int) -> float | None:
        """The nearest-rank median of the samples of ``host`` not older than ``max_age_ns``."""
        samples = self._hosts.get(host)
        if not samples:
            return None
        horizon = now_mono_ns - max_age_ns
        return nearest_rank_percentile([rtt for stamp, rtt in samples if stamp >= horizon], P50)


# ---------------------------------------------------------------------------------------------
# Connections (MD-01, MD-02)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionFacts:
    """What the hub knows about one link of one generation.

    ``last_frame_mono_ns`` is the receipt of the newest frame of the link's CANARY stream (a
    stream that flows at least once per second, so silence means a dead link; an acknowledgement
    or a ``LIST_SUBSCRIPTIONS`` echo is never a frame in this sense). ``acked_mono_ns`` is when
    the last subscription acknowledgement arrived. ``ever_live`` is True when the link has been
    LIVE before (a link that is connecting again is DISCONNECTED, a link that never was is UNKNOWN).
    """

    phase: LinkPhase
    ever_live: bool
    last_frame_mono_ns: int | None
    acked_mono_ns: int | None


def evaluate_connection(
    facts: ConnectionFacts, policy: QualityPolicy, now_mono_ns: int
) -> InputVerdict:
    """MD-01 and MD-02: is the link alive, and has it proven that data flows?

    Only a LIVE link with a canary frame inside ``data.conn_silence_ms`` is FRESH. A link that is
    reconnecting or closed (or connecting again after it was live) is DISCONNECTED. A link that is
    connecting for the first time, subscribing, or LIVE without a canary frame yet is UNKNOWN
    (``AWAITING_FIRST_FRAME``, and ``SUBSCRIPTION_SILENT`` once ``data.first_msg_deadline_ms`` has
    passed since the acknowledgement): an acknowledgement proves nothing, because the exchange
    acknowledges any string (decision D17).
    """
    phase = facts.phase
    if phase in (LinkPhase.RECONNECTING, LinkPhase.CLOSED) or (
        phase is LinkPhase.CONNECTING and facts.ever_live
    ):
        return _make(InputKind.CONNECTION, DataState.DISCONNECTED, (Reason.LINK_NOT_LIVE,))
    if phase is LinkPhase.CONNECTING:
        return _make(InputKind.CONNECTION, DataState.UNKNOWN, (Reason.LINK_NOT_LIVE,))
    if phase is LinkPhase.SUBSCRIBING or facts.last_frame_mono_ns is None:
        return _awaiting_frames(facts, policy, now_mono_ns)
    silence_ns = max(0, now_mono_ns - facts.last_frame_mono_ns)
    evidence: Evidence = (
        ("silence_ms", silence_ns // NS_PER_MS),
        ("limit_ms", policy.conn_silence_ms),
    )
    if silence_ns > policy.conn_silence_ms * NS_PER_MS:
        return _make(
            InputKind.CONNECTION,
            DataState.DISCONNECTED,
            (Reason.CONNECTION_SILENT,),
            since=facts.last_frame_mono_ns,
            evidence=evidence,
        )
    return _make(
        InputKind.CONNECTION, DataState.FRESH, since=facts.last_frame_mono_ns, evidence=evidence
    )


def _awaiting_frames(
    facts: ConnectionFacts, policy: QualityPolicy, now_mono_ns: int
) -> InputVerdict:
    """UNKNOWN: the link has not delivered a canary frame yet (or is not LIVE yet)."""
    acked = facts.acked_mono_ns
    waited_ns = None if acked is None else max(0, now_mono_ns - acked)
    deadline_ns = policy.first_msg_deadline_ms * NS_PER_MS
    evidence: Evidence = (("deadline_ms", policy.first_msg_deadline_ms),)
    if waited_ns is not None:
        evidence = (("waited_ms", waited_ns // NS_PER_MS), *evidence)
    if facts.last_frame_mono_ns is None and waited_ns is not None and waited_ns > deadline_ns:
        reason = Reason.SUBSCRIPTION_SILENT
    elif facts.phase is LinkPhase.SUBSCRIBING and facts.last_frame_mono_ns is not None:
        reason = Reason.SUBSCRIPTION_UNPROVEN
    else:
        reason = Reason.AWAITING_FIRST_FRAME
    return _make(InputKind.CONNECTION, DataState.UNKNOWN, (reason,), since=acked, evidence=evidence)


# ---------------------------------------------------------------------------------------------
# Mark price (MD-10)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkFacts:
    """The newest mark price row of a symbol: when it arrived and whether it came from REST."""

    last_received_mono_ns: int | None
    from_rest: bool


def _mark_dependency_verdict(connection: DataState) -> InputVerdict | None:
    """The verdict forced by the link the mark rides on, or None when the link is not the issue."""
    if connection is DataState.DISCONNECTED:
        return _make(InputKind.MARK, DataState.DISCONNECTED, (Reason.DEPENDENCY_DISCONNECTED,))
    if connection is DataState.UNKNOWN:
        return _make(InputKind.MARK, DataState.UNKNOWN, (Reason.DEPENDENCY_UNKNOWN,))
    return None


def evaluate_mark(
    facts: MarkFacts, connection: DataState, policy: QualityPolicy, now_mono_ns: int
) -> InputVerdict:
    """MD-10: is the mark price heartbeat of this symbol alive?

    A stream row older than ``data.max_age_ms.mark`` (or none at all while the link is proven) is
    STALE (``HEARTBEAT_MISSING``); a dead link is DISCONNECTED and an unproven one UNKNOWN, as seen
    through ``connection`` (the state of the link the mark rides on). A fresh row from the REST
    fallback is LAGGING (``MARK_FROM_REST``: a degraded source) and counts until
    ``data.max_age_ms.mark_rest``, whatever the link says. Mark vs index is never a validity test.
    """
    received = facts.last_received_mono_ns
    age_ns = None if received is None else max(0, now_mono_ns - received)
    fresh_reasons: tuple[Reason, ...]
    if facts.from_rest and age_ns is not None:
        limit_ms = policy.max_age_mark_rest_ms
        fresh_state = DataState.LAGGING
        fresh_reasons = (Reason.MARK_FROM_REST,)
    else:
        forced = _mark_dependency_verdict(connection)
        if forced is not None:
            return forced
        limit_ms = policy.max_age_mark_ms
        fresh_state = DataState.FRESH
        fresh_reasons = ()
    if age_ns is None:
        return _make(
            InputKind.MARK,
            DataState.STALE,
            (Reason.HEARTBEAT_MISSING,),
            evidence=(("limit_ms", limit_ms),),
        )
    evidence: Evidence = (("age_ms", age_ns // NS_PER_MS), ("limit_ms", limit_ms))
    if age_ns > limit_ms * NS_PER_MS:
        return _make(
            InputKind.MARK,
            DataState.STALE,
            (Reason.HEARTBEAT_MISSING,),
            since=received,
            evidence=evidence,
        )
    return _make(InputKind.MARK, fresh_state, fresh_reasons, since=received, evidence=evidence)


# ---------------------------------------------------------------------------------------------
# Book top, quiet-aware (MD-11)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RestProof:
    """One comparison of a REST ``bookTicker`` row with the local state (the reconciler's result).

    ``verified_at_mono_ns`` is when the REST answer arrived, ``rest_update_id`` is the row's
    ``lastUpdateId`` (the same counter as the stream's ``u``, decision D12), and ``top_matches`` is
    True unless the ids were equal and the prices or quantities differed. The reconciler sets
    False only at equal ids; the evaluator reads False as a mismatch WHATEVER the ids (T9 review
    F4), so a proof built any other way cannot hide one.
    """

    verified_at_mono_ns: int
    rest_update_id: int
    top_matches: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TopFacts:
    """The book top of one symbol and the evidence that bears on its silence.

    ``last_change_mono_ns`` is the receipt of the newest row that changed the top (None before the
    first row, which goes with ``local_update_id`` None); ``tracking_since_mono_ns`` is when the hub
    began to expect rows (the link going LIVE, or the symbol joining); ``local_update_id`` is the
    newest update id of the top and of the local book (``max(top id, book last update id)``, so a
    silent depth stream shows as a gap); ``throttled`` is True for the all-symbol ``!bookTicker``
    stream; ``rate_per_s`` comes from ``ActivityRate``; ``proofs`` are the recent REST comparisons.
    ``proof_pending`` is True while a REST proof that the hub asked for EARLY, because this top's
    silence passed its limit with no proof to cover it, is on its way (the hub bounds the wait and
    rations the reads; decision D10 says a long silence triggers a proof, hardening finding H4-F1).
    """

    last_change_mono_ns: int | None
    tracking_since_mono_ns: int
    local_update_id: int | None
    throttled: bool
    rate_per_s: float
    session_no_trading: bool
    proofs: tuple[RestProof, ...]
    proof_pending: bool = False

    def __post_init__(self) -> None:
        """Refuse facts that contradict each other."""
        if (self.last_change_mono_ns is None) != (self.local_update_id is None):
            raise ValueError("a top has a last change and a local update id, or neither")
        if type(self.proof_pending) is not bool:
            raise TypeError("proof_pending is a bool")
        if not (math.isfinite(self.rate_per_s) and self.rate_per_s >= 0):
            raise ValueError("rate_per_s must be a finite number from 0")


def silence_limit_ms(rate_per_s: float, *, throttled: bool, policy: QualityPolicy) -> int:
    """T_s of rule MD-11: how long a book top may be silent before it needs a proof, in ms.

    ``clamp(max(floor, k / max(rate, 1 / cap)), floor, cap)`` with the floor ``data.max_age_ms.
    book_top`` (real-time stream) or ``book_top_throttled``, ``k = data.silence_k`` (12: a Poisson
    source stays silent for k mean intervals with chance e^-k) and ``cap = data.silence_cap_s``.
    A busy symbol therefore waits only the floor, a quiet one up to the cap.
    """
    if not (math.isfinite(rate_per_s) and rate_per_s >= 0):
        raise ValueError("rate_per_s must be a finite number from 0")
    floor_ms = policy.max_age_book_top_throttled_ms if throttled else policy.max_age_book_top_ms
    cap_ms = policy.silence_cap_s * MS_PER_S
    effective_rate = max(rate_per_s, 1 / policy.silence_cap_s)
    wanted_ms = math.ceil(policy.silence_k / effective_rate * MS_PER_S)
    return min(max(wanted_ms, floor_ms), cap_ms)


def _grace_ns(facts: TopFacts, policy: QualityPolicy) -> int:
    grace_ms = policy.verify_grace_throttled_ms if facts.throttled else policy.verify_grace_ms
    return grace_ms * NS_PER_MS


def _graced_proof(facts: TopFacts, policy: QualityPolicy, now_mono_ns: int) -> RestProof | None:
    """The newest proof whose evaluation grace (decision D12) has elapsed, or None."""
    grace_ns = _grace_ns(facts, policy)
    ready = [proof for proof in facts.proofs if now_mono_ns - proof.verified_at_mono_ns >= grace_ns]
    return max(ready, key=lambda proof: proof.verified_at_mono_ns, default=None)


def _proof_fault(proof: RestProof, local_id: int) -> _Finding | None:
    """A graced proof that shows the local state behind the exchange (GAP) or different (DESYNC)."""
    if proof.rest_update_id > local_id:
        return _Finding(DataState.GAP, Reason.REST_AHEAD)
    if not proof.top_matches:
        return _Finding(DataState.DESYNC, Reason.TOP_MISMATCH)
    return None


def evaluate_book_top(
    facts: TopFacts,
    *,
    connection: DataState,
    heartbeat_ok: bool,
    policy: QualityPolicy,
    now_mono_ns: int,
) -> InputVerdict:
    """MD-11, the core rule: a book top is FRESH, QUIET (proven), or in trouble.

    1. A dead link is DISCONNECTED, an unproven one UNKNOWN; a missing mark heartbeat of the
       symbol (``heartbeat_ok`` False) is STALE: without a live heartbeat nothing may be called
       idle. No row yet is UNKNOWN (the reconciler seeds it from REST).
    2. A graced REST proof that is ahead of the local state is a GAP (``REST_AHEAD``), one whose
       top does not match (``top_matches`` False, whatever the ids) is DESYNC (``TOP_MISMATCH``).
    3. Silence up to ``silence_limit_ms`` is FRESH.
    4. Longer silence is QUIET only if a proof covers it: the newest proof that is not older than
       ``data.verify_max_age_s``, was taken at or after the silence began, is NOT ahead of the local
       state and matches its top (``CONFIRMED_UNCHANGED``, or ``SESSION_CLOSED`` when the
       underlying market is closed). Such a proof needs no grace: the grace of decision D12 waits
       for a stream that may legitimately lag a REST row that is AHEAD, and a row that is not
       ahead has nothing to wait for (hardening finding H1-01: with the throttled grace raised to
       30 s, waiting for it would have opened a STALE window on every quiet throttled symbol).
    5. Without a covering proof the silence is STALE (``UNVERIFIED_SILENCE``), fail closed, except
       while the early proof the hub asked for is on its way (``proof_pending``): then it stays
       FRESH, with the evidence ``proof_pending`` (hardening finding H4-F1: real-time tops arrive
       in bursts, so a silence beyond the Poisson limit is common, and a proof every 60 s left
       busy symbols STALE most of the time). A session never turns STALE into QUIET (D18).
    """
    dependency = _top_dependency_verdict(facts, connection, heartbeat_ok=heartbeat_ok)
    if dependency is not None:
        return dependency
    local_id = facts.local_update_id
    last_change = facts.last_change_mono_ns
    if local_id is None or last_change is None:
        return _make(InputKind.BOOK_TOP, DataState.UNKNOWN, (Reason.AWAITING_FIRST_ROW,))
    proof = _graced_proof(facts, policy, now_mono_ns)
    fault = None if proof is None else _proof_fault(proof, local_id)
    since = max(last_change, facts.tracking_since_mono_ns)
    silence_ns = max(0, now_mono_ns - since)
    limit_ms = silence_limit_ms(facts.rate_per_s, throttled=facts.throttled, policy=policy)
    evidence: list[tuple[str, int]] = [
        ("silence_ms", silence_ns // NS_PER_MS),
        ("limit_ms", limit_ms),
        ("rate_milli", int(facts.rate_per_s * MS_PER_S)),
        ("local_update_id", local_id),
    ]
    if proof is not None:
        evidence.append(("proof_age_ms", (now_mono_ns - proof.verified_at_mono_ns) // NS_PER_MS))
        evidence.append(("rest_update_id", proof.rest_update_id))
    if fault is not None:
        return _decide(InputKind.BOOK_TOP, [fault], since=since, evidence=tuple(evidence))
    if silence_ns <= limit_ms * NS_PER_MS:
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    return _long_silence(facts, local_id, since, evidence, policy, now_mono_ns)


def _long_silence(
    facts: TopFacts,
    local_id: int,
    since: int,
    evidence: list[tuple[str, int]],
    policy: QualityPolicy,
    now_mono_ns: int,
) -> InputVerdict:
    """Steps 4 and 5 of ``evaluate_book_top``: a silence beyond its limit, proven or not."""
    cover = _covering_proof(facts.proofs, local_id, since, policy, now_mono_ns)
    if cover is not None:
        evidence.append(("cover_age_ms", (now_mono_ns - cover.verified_at_mono_ns) // NS_PER_MS))
        reason = Reason.SESSION_CLOSED if facts.session_no_trading else Reason.CONFIRMED_UNCHANGED
        return _make(
            InputKind.BOOK_TOP, DataState.QUIET, (reason,), since=since, evidence=tuple(evidence)
        )
    if facts.proof_pending:
        evidence.append(("proof_pending", 1))
        return _make(InputKind.BOOK_TOP, DataState.FRESH, since=since, evidence=tuple(evidence))
    return _make(
        InputKind.BOOK_TOP,
        DataState.STALE,
        (Reason.UNVERIFIED_SILENCE,),
        since=since,
        evidence=tuple(evidence),
    )


def _top_dependency_verdict(
    facts: TopFacts, connection: DataState, *, heartbeat_ok: bool
) -> InputVerdict | None:
    """The verdict forced by the link or the mark heartbeat, or None when neither forces one."""
    since = facts.last_change_mono_ns
    if connection is DataState.DISCONNECTED:
        return _make(
            InputKind.BOOK_TOP,
            DataState.DISCONNECTED,
            (Reason.DEPENDENCY_DISCONNECTED,),
            since=since,
        )
    if connection is DataState.UNKNOWN:
        return _make(
            InputKind.BOOK_TOP, DataState.UNKNOWN, (Reason.DEPENDENCY_UNKNOWN,), since=since
        )
    if not heartbeat_ok:
        return _make(InputKind.BOOK_TOP, DataState.STALE, (Reason.HEARTBEAT_MISSING,), since=since)
    return None


def _covering_proof(
    proofs: Sequence[RestProof],
    local_id: int,
    silence_start_ns: int,
    policy: QualityPolicy,
    now_mono_ns: int,
) -> RestProof | None:
    """The newest proof that turns the silence into a proven QUIET (see ``evaluate_book_top``).

    Taken at or after the silence began and not older than ``data.verify_max_age_s``, not ahead
    of the local state and with a matching top. Graced or not: a proof that is not ahead needs no
    grace (step 4 of ``evaluate_book_top``).
    """
    max_age_ns = policy.verify_max_age_s * NS_PER_S
    covering = [
        proof
        for proof in proofs
        if proof.verified_at_mono_ns >= silence_start_ns
        and now_mono_ns - proof.verified_at_mono_ns <= max_age_ns
        and proof.rest_update_id <= local_id
        and proof.top_matches
    ]
    return max(covering, key=lambda proof: proof.verified_at_mono_ns, default=None)


# ---------------------------------------------------------------------------------------------
# Price sanity (MD-20 to MD-24)
# ---------------------------------------------------------------------------------------------


def _is_positive(value: Decimal) -> bool:
    return value.is_finite() and value > 0


def _book_price_findings(record: ContractRecord, price: Decimal) -> list[_Finding]:
    """MD-21: a book price is on the tick and inside the price filter (never mark or index)."""
    found: list[_Finding] = []
    if record.tick_size > 0:
        try:
            remainder = _ARITHMETIC.remainder(
                _ARITHMETIC.subtract(price, record.min_price), record.tick_size
            )
            off_tick = not remainder.is_zero()
        except InvalidOperation:
            off_tick = True
        if off_tick:
            found.append(_Finding(DataState.INVALID, Reason.OFF_TICK))
    if price < record.min_price or (record.max_price > 0 and price > record.max_price):
        found.append(_Finding(DataState.INVALID, Reason.OUT_OF_RANGE))
    return found


def _top_findings(record: ContractRecord, top: BookTop) -> list[_Finding]:
    """MD-20, MD-21, MD-23 on a book top: positive prices and quantities, ticks, crossing."""
    found: list[_Finding] = []
    empty_side = False
    for price, qty in ((top.bid, top.bid_qty), (top.ask, top.ask_qty)):
        if price == 0 and qty == 0:
            empty_side = True
        elif not _is_positive(price):
            found.append(_Finding(DataState.INVALID, Reason.PRICE_NOT_POSITIVE))
        elif not _is_positive(qty):
            found.append(_Finding(DataState.INVALID, Reason.QTY_NOT_POSITIVE))
        else:
            found.extend(_book_price_findings(record, price))
    if empty_side:
        found.append(_Finding(DataState.CROSSED, Reason.EMPTY_SIDE))
    elif top.is_crossed:
        found.append(_Finding(DataState.CROSSED, Reason.CROSSED_TOP))
    return found


def _band_breached(record: ContractRecord, top: BookTop, mark: Decimal) -> bool:
    """MD-22: a book price outside ``[mark * down, mark * up]`` (a zero multiplier is disabled)."""
    up, down = record.percent_price_up, record.percent_price_down
    if up is None or down is None:
        return False
    high = _ARITHMETIC.multiply(mark, up) if up > 0 else None
    low = _ARITHMETIC.multiply(mark, down) if down > 0 else None
    for price in (top.bid, top.ask):
        if not _is_positive(price):
            continue
        if (high is not None and price > high) or (low is not None and price < low):
            return True
    return False


def _deviation_reason(mid: Decimal, mark_price: MarkPriceTick) -> Reason:
    """Name the outlier of a mid-versus-mark deviation: the one farther from the index.

    A heuristic for the report only (basis makes quarterlies differ from the index by 86 to 235
    bps): it never changes a verdict. Without a usable index, or at equal distance, nobody is named.
    """
    index = mark_price.index
    if not _is_positive(index):
        return Reason.DEVIATION_UNATTRIBUTED
    mid_gap = _ARITHMETIC.abs(_ARITHMETIC.subtract(mid, index))
    mark_gap = _ARITHMETIC.abs(_ARITHMETIC.subtract(mark_price.mark, index))
    if mid_gap > mark_gap:
        return Reason.DEVIATION_MID_OUTLIER
    if mark_gap > mid_gap:
        return Reason.DEVIATION_MARK_OUTLIER
    return Reason.DEVIATION_UNATTRIBUTED


def _cross_source_findings(
    record: ContractRecord,
    top: BookTop,
    mark_price: MarkPriceTick,
    policy: QualityPolicy,
) -> tuple[list[_Finding], Evidence]:
    """MD-22 (percent band) and MD-24 (deviation of the mid from the mark)."""
    found: list[_Finding] = []
    evidence: Evidence = ()
    mark = mark_price.mark
    if _band_breached(record, top, mark):
        found.append(
            _Finding(DataState.INVALID, Reason.OUTSIDE_PERCENT_BAND, policy.enter_hold_dev_ms)
        )
    mid = top.mid
    if mid is not None:
        deviation = _ARITHMETIC.multiply(
            _ARITHMETIC.divide(_ARITHMETIC.abs(_ARITHMETIC.subtract(mid, mark)), mark),
            _BPS_PER_UNIT,
        )
        evidence = (("deviation_cbps", int(deviation * CENTI)),)
        if deviation > Decimal(policy.max_dev_bps):
            found.append(
                _Finding(
                    DataState.INVALID, _deviation_reason(mid, mark_price), policy.enter_hold_dev_ms
                )
            )
        elif deviation > Decimal(policy.warn_dev_bps):
            found.append(_Finding(DataState.LAGGING, _deviation_reason(mid, mark_price)))
    return found, evidence


def evaluate_price(
    record: ContractRecord, top: BookTop | None, mark: MarkPriceTick | None, policy: QualityPolicy
) -> InputVerdict:
    """MD-20 to MD-24: are the prices usable?

    * MD-20: every used price is a finite number above zero and a top quantity is above zero
      (INVALID); a side with price 0 and quantity 0 is an EMPTY side (CROSSED, MD-23).
    * MD-21: a BOOK price is on the tick and inside the price filter; the mark and index prices are
      never tick-checked (LIVE: 1578 of 1578 book prices comply).
    * MD-22: a book price outside ``[mark * down, mark * up]`` of the percent filter is INVALID
      after ``data.enter_hold_ms.dev`` (LAGGING meanwhile, in the hysteresis).
    * MD-23: a best bid at or above the best ask is CROSSED at once.
    * MD-24: ``|mid - mark| / mark`` above ``data.warn_dev_bps`` is LAGGING; above
      ``data.max_dev_bps`` it is INVALID after ``data.enter_hold_ms.dev``. Mark against index is NOT
      a test (basis: perpetuals p99 41 bps, quarterlies 86 to 235 bps). The outlier is named.

    The age of the prices is not judged here: a stale top or mark is flagged by its own input.
    Nothing to judge (no top and no mark yet) is UNKNOWN.
    """
    if top is None and mark is None:
        return _make(InputKind.PRICE, DataState.UNKNOWN, (Reason.NO_PRICE_YET,))
    found: list[_Finding] = []
    evidence: Evidence = ()
    if top is not None:
        found.extend(_top_findings(record, top))
    if mark is not None and not _is_positive(mark.mark):
        found.append(_Finding(DataState.INVALID, Reason.PRICE_NOT_POSITIVE))
    if top is not None and mark is not None and _is_positive(mark.mark):
        cross, evidence = _cross_source_findings(record, top, mark, policy)
        found.extend(cross)
    return _decide(InputKind.PRICE, found, evidence=evidence)


# ---------------------------------------------------------------------------------------------
# The order book (MD-30 to MD-35)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BookFacts:
    """What the book synchroniser knows about one local order book.

    ``last_verified_mono_ns`` is the newest verification of the book: the load of a snapshot, a
    passed top cross-check, or a REST proof; it is None until the first one after a (re)build, so a
    rebuilt book must pass a check before it is trusted (MD-54). ``top_mismatch_streak`` counts
    consecutive top cross-check mismatches; ``resyncs_in_window`` counts resyncs in the last hour.
    """

    state: BookState
    last_verified_mono_ns: int | None
    top_mismatch_streak: int
    resyncs_in_window: int


_BOOK_SYNCING: Final = frozenset({BookState.EMPTY, BookState.BUFFERING, BookState.STALE_SNAPSHOT})


def evaluate_book(facts: BookFacts, policy: BookPolicy, now_mono_ns: int) -> InputVerdict:
    """MD-30 to MD-35 for a symbol that keeps a local book (and only for such a symbol).

    * RESYNC_LIMITED, or more than ``book.max_resyncs_per_hour`` resyncs in the hour: DESYNC
      (``BOOK_RESYNC_STORM``), the book is out of the admission set until the window slides.
    * Two consecutive top cross-check mismatches: DESYNC (``BOOK_TOP_MISMATCH``).
    * A book in DESYNC (a ``pu`` break, ``u`` not above the last one, a failed alignment, a violated
      invariant): DESYNC (``BOOK_DESYNC``).
    * EMPTY, BUFFERING or STALE_SNAPSHOT: UNKNOWN (``BOOK_SYNCING``).
    * SEEDED or SYNCED but never verified, or not verified for ``book.verify_max_age_s``: UNKNOWN
      (``BOOK_UNVERIFIED``). Otherwise FRESH.
    """
    found: list[_Finding] = []
    verified = facts.last_verified_mono_ns
    verify_age_ns = None if verified is None else max(0, now_mono_ns - verified)
    state = facts.state
    if state is BookState.RESYNC_LIMITED or facts.resyncs_in_window > policy.max_resyncs_per_hour:
        found.append(_Finding(DataState.DESYNC, Reason.BOOK_RESYNC_STORM))
    if facts.top_mismatch_streak >= TOPCHECK_MISMATCH_LIMIT:
        found.append(_Finding(DataState.DESYNC, Reason.BOOK_TOP_MISMATCH))
    if state is BookState.DESYNC:
        found.append(_Finding(DataState.DESYNC, Reason.BOOK_DESYNC))
    elif state in _BOOK_SYNCING:
        found.append(_Finding(DataState.UNKNOWN, Reason.BOOK_SYNCING))
    elif state in (BookState.SEEDED, BookState.SYNCED) and (
        verify_age_ns is None or verify_age_ns > policy.verify_max_age_s * NS_PER_S
    ):
        found.append(_Finding(DataState.UNKNOWN, Reason.BOOK_UNVERIFIED))
    evidence: list[tuple[str, int]] = [
        ("resyncs", facts.resyncs_in_window),
        ("mismatch_streak", facts.top_mismatch_streak),
    ]
    if verify_age_ns is not None:
        evidence.append(("verify_age_ms", verify_age_ns // NS_PER_MS))
    return _decide(InputKind.BOOK, found, since=verified, evidence=tuple(evidence))


# ---------------------------------------------------------------------------------------------
# Candles: rules MD-13, MD-41 and MD-42
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SeriesFacts:
    """The state of one closed-bar series of a symbol.

    ``latest_closed_open_ms`` is the open time of the newest CLOSED bar held (None: none held).
    ``lookup`` is the result of the single REST look-up made when a bar was overdue; FOUND means a
    bar was filled late and stays until the next bar closes on time. ``hole_since_mono_ns`` is
    when a continuity hole opened (None: no hole). ``rest_mismatch`` is True when the REST bar
    differed from the streamed or aggregated one at the last 1h-and-above close and replaced it.
    """

    timeframe: Timeframe
    latest_closed_open_ms: int | None
    lookup: BarLookup
    hole_since_mono_ns: int | None
    rest_mismatch: bool


def _overdue_past_deadline(
    timeframe: Timeframe, latest_open_ms: int, exchange_now_ms: int, policy: QualityPolicy
) -> bool:
    """Has the OLDEST missing bar been due for longer than ``data.backfill_deadline_s``?

    The bar after the newest one held closes at ``latest + 2 * length - 1`` and is due
    ``data.max_age_ms.bar_close`` later. Whatever the look-up says (or never managed to say: a REST
    error, a refused budget, a back-off), a bar that has been due that long is a missing bar and not
    a bar that is merely late: the series is STALE, never LAGGING for a day (fail closed).
    """
    due_since_ms = latest_open_ms + 2 * timeframe.milliseconds - 1 + policy.max_age_bar_close_ms
    return exchange_now_ms - due_since_ms > policy.backfill_deadline_s * MS_PER_S


def _series_findings(
    fact: SeriesFacts, exchange_now_ms: int | None, policy: QualityPolicy, now_mono_ns: int
) -> list[_Finding]:
    found: list[_Finding] = []
    latest = fact.latest_closed_open_ms
    if latest is None:
        return [_Finding(DataState.UNKNOWN, Reason.CANDLES_MISSING)]
    if exchange_now_ms is None:
        found.append(_Finding(DataState.UNKNOWN, Reason.CLOCK_UNUSABLE))
    else:
        due_open = last_closed_open_ms(exchange_now_ms, fact.timeframe, policy.max_age_bar_close_ms)
        if due_open is not None and latest < due_open:
            if fact.lookup is BarLookup.NOT_FOUND or _overdue_past_deadline(
                fact.timeframe, latest, exchange_now_ms, policy
            ):
                found.append(_Finding(DataState.STALE, Reason.BAR_MISSING))
            else:
                found.append(_Finding(DataState.LAGGING, Reason.BAR_OVERDUE))
        elif fact.lookup is BarLookup.FOUND:
            found.append(_Finding(DataState.LAGGING, Reason.BAR_FILLED_LATE))
    if fact.hole_since_mono_ns is not None:
        hole_ns = max(0, now_mono_ns - fact.hole_since_mono_ns)
        if hole_ns > policy.backfill_deadline_s * NS_PER_S:
            found.append(_Finding(DataState.GAP, Reason.SERIES_INCOMPLETE))
        else:
            found.append(_Finding(DataState.LAGGING, Reason.BACKFILL_PENDING))
    if fact.rest_mismatch:
        found.append(_Finding(DataState.LAGGING, Reason.REST_MISMATCH_REPLACED))
    return found


def evaluate_candles(
    series: Sequence[SeriesFacts],
    exchange_now_ms: int | None,
    policy: QualityPolicy,
    now_mono_ns: int,
    critical: Sequence[Timeframe] = CRITICAL_TIMEFRAMES,
) -> InputVerdict:
    """MD-13, MD-41, MD-42 over the decision frames (``critical``).

    A closed bar is DUE when the exchange time is at least its close time plus
    ``data.max_age_ms.bar_close``. A due bar that is missing is LAGGING (``BAR_OVERDUE``) until the
    one REST look-up says it does not exist (STALE, ``BAR_MISSING``), or until it has been due for
    ``data.backfill_deadline_s`` without any answer (a look-up that never completed counts as a
    missing bar then: LAGGING does not close the gate and must not last for days); a bar filled
    late stays LAGGING. A continuity hole is LAGGING while the backfill runs and GAP once it is
    unresolved for ``data.backfill_deadline_s`` (the series is INCOMPLETE for decision frames). A
    REST bar that replaced a streamed one is LAGGING. A frame with no closed bar held, or an
    unusable exchange clock where the due time matters, is UNKNOWN. ``exchange_now_ms`` is None
    when the clock estimate is unusable.
    """
    by_frame = {fact.timeframe: fact for fact in series}
    found: list[_Finding] = []
    for timeframe in critical:
        fact = by_frame.get(timeframe)
        if fact is None:
            found.append(_Finding(DataState.UNKNOWN, Reason.CANDLES_MISSING))
        else:
            found.extend(_series_findings(fact, exchange_now_ms, policy, now_mono_ns))
    return _decide(InputKind.CANDLES, found, evidence=(("frames", len(critical)),))


# ---------------------------------------------------------------------------------------------
# Admission: rule MD-16
# ---------------------------------------------------------------------------------------------


def evaluate_admission(
    record: ContractRecord, *, listing_age_ns: int | None, listing_max_age_ns: int
) -> Admission:
    """MD-16: is this symbol scored?

    A listing that is missing or older than ``listing_max_age_ns`` (three times
    ``data.exchange_info.refresh_s``) cannot admit anything: LISTING_UNKNOWN. A status other than
    TRADING (SETTLING 134 and PENDING_TRADING 1 have mark rows and no book rows, LIVE) is EXCLUDED
    and must never raise STALE. Otherwise SCORED.
    """
    if listing_age_ns is None or listing_age_ns > listing_max_age_ns:
        return Admission.LISTING_UNKNOWN
    if not record.is_trading:
        return Admission.EXCLUDED
    return Admission.SCORED


# ---------------------------------------------------------------------------------------------
# Global inputs (MD-03, MD-04, MD-05 to MD-08, MD-52)
# ---------------------------------------------------------------------------------------------


def evaluate_latency(
    stats: LagStats, uncertainty_ms: float | None, policy: QualityPolicy
) -> InputVerdict:
    """MD-05 (absolute) and MD-06 (relative) lag of the stream, one verdict for everybody.

    Absolute: p95 of the lag PLUS the clock uncertainty (``uncertainty_ms_of``) above
    ``data.lag_warn_ms`` is LAGGING, above ``data.max_lag_ms`` it is a FAIL that carries the hold
    ``data.enter_hold_ms.lag`` (the hysteresis shows LAGGING until it has lasted). An unusable
    clock (``uncertainty_ms`` None) makes the absolute check UNKNOWN, never PASS and never
    ABNORMAL_LATENCY by itself. Relative: the excess of the 30 s median over its 600 s minimum above
    ``data.lag_excess_warn_ms`` is LAGGING, above ``data.lag_excess_fail_ms`` FAIL; it does not
    depend on the clock offset. Fewer than ``MIN_LAG_SAMPLES`` samples is UNKNOWN.

    A p95 far BELOW zero is physically impossible (an event is never received before it happened):
    it proves the offset estimate wrong by more than its claimed uncertainty, so the absolute check
    is UNKNOWN (``CLOCK_UNUSABLE``), not FRESH (T9 review F6). A statistic or an uncertainty that is
    not a finite number is treated as missing (UNKNOWN), never raised (T9 review F7).
    """
    p95, excess = stats.p95, stats.excess_p50
    if (
        stats.n < MIN_LAG_SAMPLES
        or p95 is None
        or excess is None
        or not (math.isfinite(p95) and math.isfinite(excess))
    ):
        return _make(
            InputKind.LATENCY,
            DataState.UNKNOWN,
            (Reason.LAG_SAMPLES_INSUFFICIENT,),
            evidence=(("samples", stats.n), ("minimum", MIN_LAG_SAMPLES)),
        )
    if uncertainty_ms is not None and not (math.isfinite(uncertainty_ms) and uncertainty_ms >= 0):
        uncertainty_ms = None
    found: list[_Finding] = []
    evidence: list[tuple[str, int]] = [
        ("samples", stats.n),
        ("lag_p95_ms", round(p95)),
        ("excess_ms", round(excess)),
    ]
    tolerance_ms = max(
        policy.lag_warn_ms // NEGATIVE_LAG_TOLERANCE_DIVISOR, NEGATIVE_LAG_MIN_TOLERANCE_MS
    )
    if uncertainty_ms is None or p95 < -(uncertainty_ms + tolerance_ms):
        found.append(_Finding(DataState.UNKNOWN, Reason.CLOCK_UNUSABLE))
    else:
        worst_ms = p95 + uncertainty_ms
        evidence.append(("lag_plus_uncertainty_ms", round(worst_ms)))
        if worst_ms > policy.max_lag_ms:
            found.append(_Finding(DataState.STALE, Reason.LAG_ABOVE_MAX, policy.enter_hold_lag_ms))
        elif worst_ms > policy.lag_warn_ms:
            found.append(_Finding(DataState.LAGGING, Reason.LAG_ABOVE_WARN))
    if excess > policy.lag_excess_fail_ms:
        found.append(_Finding(DataState.STALE, Reason.LAG_EXCESS_FAIL))
    elif excess > policy.lag_excess_warn_ms:
        found.append(_Finding(DataState.LAGGING, Reason.LAG_EXCESS_WARN))
    return _decide(InputKind.LATENCY, found, evidence=tuple(evidence))


def evaluate_rest_rtt(
    window: RestRttWindow, policy: QualityPolicy, now_mono_ns: int
) -> InputVerdict:
    """MD-07: the median round trip of the last small REST reads, per host, against two limits.

    Each host is judged by its own median (the hosts differ by a factor of about 1.8), samples older
    than ``data.verify_max_age_s`` do not count, and the verdict is the worst host. A host without a
    fresh sample, or no host at all, is UNKNOWN: a REST path that has gone quiet must not look fine
    from old numbers. This is one GLOBAL input: a COIN-M REST outage makes it UNKNOWN for the USD-M
    symbols too (fail closed; judging each family on its own host is a Phase 4 decision, T9 review
    F8). A host the hub no longer uses is dropped with ``RestRttWindow.forget``. The only regular
    SMALL read is the ``/fapi/v1/time`` probe: if only that read fails while the other reads work,
    this input still turns UNKNOWN within ``data.verify_max_age_s`` and the gate closes (chunk B
    concurrency review F8). That is the intended fail-closed reading of "the REST path is not
    proven"; Phase 4 may feed the window from more reads.
    """
    hosts = window.hosts()
    if not hosts:
        return _make(InputKind.REST_RTT, DataState.UNKNOWN, (Reason.REST_RTT_UNMEASURED,))
    max_age_ns = policy.verify_max_age_s * NS_PER_S
    found: list[_Finding] = []
    evidence: list[tuple[str, int]] = []
    for host in hosts:
        median = window.median_ms(host, now_mono_ns, max_age_ns)
        if median is None:
            found.append(_Finding(DataState.UNKNOWN, Reason.REST_RTT_UNMEASURED))
            continue
        evidence.append((f"rtt_{host}_ms", round(median)))
        if median > policy.rest_rtt_fail_ms:
            found.append(_Finding(DataState.STALE, Reason.REST_RTT_FAIL))
        elif median > policy.rest_rtt_warn_ms:
            found.append(_Finding(DataState.LAGGING, Reason.REST_RTT_WARN))
    return _decide(InputKind.REST_RTT, found, evidence=tuple(evidence))


def evaluate_loop_lag(stats: WindowStats, policy: QualityPolicy) -> InputVerdict:
    """MD-08: the p99 scheduling delay of a 100 ms ticker task against two limits.

    A blocked event loop looks like a dead network otherwise (parsing is not the risk: 1.1 ms per
    200 KB array). Fewer than ``MIN_LAG_SAMPLES`` samples is UNKNOWN.
    """
    p99 = stats.p99
    if stats.n < MIN_LAG_SAMPLES or p99 is None or not math.isfinite(p99):
        return _make(
            InputKind.LOOP_LAG,
            DataState.UNKNOWN,
            (Reason.LOOP_LAG_UNMEASURED,),
            evidence=(("samples", stats.n), ("minimum", MIN_LAG_SAMPLES)),
        )
    evidence: Evidence = (("samples", stats.n), ("loop_p99_ms", round(p99)))
    if p99 > policy.loop_lag_fail_ms:
        return _make(
            InputKind.LOOP_LAG, DataState.STALE, (Reason.LOOP_LAG_FAIL,), evidence=evidence
        )
    if p99 > policy.loop_lag_warn_ms:
        return _make(
            InputKind.LOOP_LAG, DataState.LAGGING, (Reason.LOOP_LAG_WARN,), evidence=evidence
        )
    return _make(InputKind.LOOP_LAG, DataState.FRESH, evidence=evidence)


def evaluate_reconnects(
    reconnect_mono_ns: Sequence[int], policy: QualityPolicy, now_mono_ns: int
) -> InputVerdict:
    """MD-03: unplanned reconnects in ``data.reconnect_storm_window_s``.

    ``reconnect_storm_n`` or more is a storm (FAIL, global NO_TRADE); half that, rounded up (3 for
    5), is DEGRADED. A planned rotation is not a reconnect and is not passed here.
    """
    horizon = now_mono_ns - policy.reconnect_storm_window_s * NS_PER_S
    count = sum(1 for stamp in reconnect_mono_ns if stamp >= horizon)
    evidence: Evidence = (("reconnects", count), ("storm_n", policy.reconnect_storm_n))
    if count >= policy.reconnect_storm_n:
        return _make(
            InputKind.RECONNECTS, DataState.STALE, (Reason.RECONNECT_STORM,), evidence=evidence
        )
    if count >= policy.reconnect_warn_n:
        return _make(
            InputKind.RECONNECTS, DataState.LAGGING, (Reason.RECONNECT_BURST,), evidence=evidence
        )
    return _make(InputKind.RECONNECTS, DataState.FRESH, evidence=evidence)


def clock_step_detected(wall_delta_ns: int, mono_delta_ns: int) -> bool:
    """MD-04: did the wall clock move differently from the monotonic clock between two ticks?

    ``|delta wall - delta mono|`` above the estimator's own allowance (``WALL_CLOCK_ALLOWANCE_NS``
    plus the assumed drift of the monotonic span) is a clock step, or a sleep that the monotonic
    clock did not count (on Windows it may not): every symbol is then UNKNOWN until the feed has
    been proven again (M§66: never assume what happened while disconnected).
    """
    allowance_ns = (
        WALL_CLOCK_ALLOWANCE_NS + abs(mono_delta_ns) * DEFAULT_DRIFT_BOUND_PPM // PPM_DIVISOR
    )
    return abs(wall_delta_ns - mono_delta_ns) > allowance_ns


_RESYNC_REASONS: Final = MappingProxyType(
    {
        OffsetReason.CLOCK_STEPPED: Reason.CLOCK_STEPPED,
        OffsetReason.INVALIDATED: Reason.CLOCK_INVALIDATED,
    }
)


def evaluate_resume(
    *, resync_pending: bool, estimator: OffsetEstimate | None, step_detected: bool
) -> InputVerdict:
    """MD-04: UNKNOWN (``RESYNC_PENDING``) from a resume or a clock step until it is cleared.

    The hub sets ``resync_pending`` when ``clock_step_detected`` fires (or the estimator reports
    CLOCK_STEPPED or INVALIDATED) and clears it when the heartbeat, a REST seed, a proof and, for
    books, a resync have all happened. ``step_detected`` is the edge of this very tick.
    """
    reasons: list[Reason] = []
    if resync_pending or step_detected:
        reasons.append(Reason.RESYNC_PENDING)
    if estimator is not None:
        reasons.extend(
            reason
            for offset_reason, reason in _RESYNC_REASONS.items()
            if offset_reason in estimator.reasons
        )
    if reasons:
        return _make(InputKind.RESUME, DataState.UNKNOWN, tuple(dict.fromkeys(reasons)))
    return _make(InputKind.RESUME, DataState.FRESH)


_BREADTH_STATES: Final = frozenset({DataState.STALE, DataState.DISCONNECTED, DataState.UNKNOWN})


def evaluate_breadth(verdicts: Iterable[SymbolVerdict], policy: QualityPolicy) -> InputVerdict:
    """MD-52: the share of scored symbols that are STALE, DISCONNECTED or UNKNOWN.

    Share = those symbols / scored symbols that are not QUIET and not EXCLUDED, taken on each
    symbol's ``own_state`` (the global floor must not feed back). At ``data.global_stale_frac`` the
    feed is at fault (FAIL, global NO_TRADE; the per-symbol codes are kept); at
    ``data.global_warn_frac`` the global state is DEGRADED. QUIET is outside numerator and
    denominator (about 15 percent of TRADING symbols are unchanged for 30 s). No scored symbol at
    all is UNKNOWN.
    """
    scored = [item for item in verdicts if not item.excluded]
    if not scored:
        return _make(InputKind.BREADTH, DataState.UNKNOWN, (Reason.BREADTH_NO_SYMBOLS,))
    counted = [item for item in scored if item.own_state is not DataState.QUIET]
    bad = sum(1 for item in counted if item.own_state in _BREADTH_STATES)
    evidence: Evidence = (("scored", len(scored)), ("counted", len(counted)), ("bad", bad))
    share = bad / len(counted) if counted else 0.0
    if share >= policy.global_stale_frac:
        return _make(
            InputKind.BREADTH, DataState.STALE, (Reason.BREADTH_FEED_FAULT,), evidence=evidence
        )
    if share >= policy.global_warn_frac:
        return _make(
            InputKind.BREADTH, DataState.LAGGING, (Reason.BREADTH_DEGRADED,), evidence=evidence
        )
    return _make(InputKind.BREADTH, DataState.FRESH, evidence=evidence)


# ---------------------------------------------------------------------------------------------
# Aggregation (MD-53) and the entry gate
# ---------------------------------------------------------------------------------------------


def entry_gate_open(state: DataState, global_state: GlobalState) -> bool:
    """True when a NEW ENTRY may be considered: the symbol is FRESH, QUIET or LAGGING and the feed
    as a whole is OK or DEGRADED.

    It is an ENTRY gate only. Exits, protective orders and reconciliation never read it
    (RISK_PORTFOLIO RK-11, RK-81, RK-92), which is why it takes no "purpose": there is nothing
    else to ask it.
    UNKNOWN (of the symbol or of the feed) closes it: UNKNOWN is never PASS.

    An open gate is NECESSARY, not sufficient: it says nothing about depth for a symbol whose
    verdict has ``book_judged`` False (``SymbolVerdict``).
    """
    return state.rank <= DataState.LAGGING.rank and global_state in (
        GlobalState.OK,
        GlobalState.DEGRADED,
    )


def aggregate_global(
    inputs: Sequence[InputVerdict],
    connections: Sequence[ConnectionVerdict],
    clock_state: ClockOffsetState | None,
    now_mono_ns: int,
) -> GlobalVerdict:
    """The global verdict: the worst status of the six global inputs (MD-53).

    ``inputs`` holds at most one verdict of each global kind (latency, REST round trip, loop lag,
    reconnects, resume, breadth); a kind that is missing counts as UNKNOWN. PASS is OK, WARN is
    DEGRADED, FAIL is NO_TRADE, UNKNOWN is UNKNOWN. Per-connection verdicts are carried for the
    display; they act through the symbols that depend on them and through the breadth rule.

    Raises:
        ValueError: a verdict is not of a global kind, or a kind or a connection id repeats.
    """
    by_kind: dict[InputKind, InputVerdict] = {}
    for verdict in inputs:
        if verdict.kind not in GLOBAL_KINDS:
            raise ValueError("a symbol input is not a global input")
        if verdict.kind in by_kind:
            raise ValueError("a global input is given twice")
        by_kind[verdict.kind] = verdict
    ids = [item.connection_id for item in connections]
    if len(set(ids)) != len(ids):
        raise ValueError("a connection is given twice")
    ordered = tuple(by_kind.get(kind) or _missing(kind, now_mono_ns) for kind in GLOBAL_KINDS)
    state = max((_GLOBAL_OF_STATUS[item.status] for item in ordered), key=lambda item: item.rank)
    failing = [item for item in ordered if item.status is not VerdictStatus.PASS]
    reasons = tuple(
        dict.fromkeys(
            reason
            for item in sorted(failing, key=lambda item: -item.state.rank)
            for reason in item.reasons
        )
    )
    codes = _ordered_codes(
        code
        for item in ordered
        if item.status in (VerdictStatus.FAIL, VerdictStatus.UNKNOWN)
        if (code := ntc_code_for(item.kind, item.state, item.reasons)) is not None
    )
    latency = next(item for item in ordered if item.kind is InputKind.LATENCY)
    rest = next(item for item in ordered if item.kind is InputKind.REST_RTT)
    floor, floor_reasons = _symbol_floor(state, ordered, latency)
    return GlobalVerdict(
        state=state,
        reasons=reasons,
        ntc_codes=codes,
        inputs=ordered,
        connections=tuple(sorted(connections, key=lambda item: item.connection_id)),
        clock_state=clock_state,
        rest_state=rest.status,
        symbol_floor=floor,
        floor_reasons=floor_reasons,
        as_of_mono_ns=now_mono_ns,
    )


def _symbol_floor(
    state: GlobalState, ordered: Sequence[InputVerdict], latency: InputVerdict
) -> tuple[DataState, tuple[Reason, ...]]:
    if state is GlobalState.UNKNOWN:
        reasons = tuple(
            dict.fromkeys(
                reason
                for item in ordered
                if item.status is VerdictStatus.UNKNOWN
                for reason in item.reasons
            )
        )
        return DataState.UNKNOWN, reasons
    if latency.status in (VerdictStatus.WARN, VerdictStatus.FAIL):
        return DataState.LAGGING, latency.reasons
    return DataState.FRESH, ()


def excluded_verdict(
    symbol: str,
    now_mono_ns: int,
    *,
    family: ContractFamily = ContractFamily.UNKNOWN,
    session_group: SessionGroup = SessionGroup.NONE,
    reason: Reason = Reason.NOT_LISTED,
) -> SymbolVerdict:
    """The verdict of a symbol that is not scored: not TRADING, or not listed at all.

    Its gate is closed, its state is UNKNOWN by construction and ``excluded`` is True; no NTC code
    is raised (a status other than TRADING is not a data fault). Breadth and the counts check
    ``excluded`` first.
    """
    return SymbolVerdict(
        symbol=symbol,
        family=family,
        session_group=session_group,
        state=DataState.UNKNOWN,
        own_state=DataState.UNKNOWN,
        excluded=True,
        provisional=False,
        inputs=(),
        reasons=(reason,),
        gate_open=False,
        ntc_codes=(),
        as_of_mono_ns=now_mono_ns,
    )


def _required_kinds(requirements: SymbolRequirements) -> tuple[InputKind, ...]:
    kinds = [InputKind.CONNECTION, InputKind.MARK, InputKind.BOOK_TOP, InputKind.PRICE]
    if requirements.book:
        kinds.append(InputKind.BOOK)
    if requirements.candles:
        kinds.append(InputKind.CANDLES)
    return tuple(kinds)


def _symbol_inputs(inputs: Sequence[InputVerdict]) -> dict[InputKind, InputVerdict]:
    by_kind: dict[InputKind, InputVerdict] = {}
    for verdict in inputs:
        if verdict.kind not in SYMBOL_KINDS:
            raise ValueError("a global input is not a symbol input")
        if verdict.kind in by_kind:
            raise ValueError("a symbol input is given twice")
        by_kind[verdict.kind] = verdict
    return by_kind


def _failing_codes(critical: Sequence[InputVerdict]) -> set[NoTradeCode]:
    return {
        code
        for item in critical
        if item.status in (VerdictStatus.FAIL, VerdictStatus.UNKNOWN)
        if (code := ntc_code_for(item.kind, item.state, item.reasons)) is not None
    }


def _finish_symbol(
    record: ContractRecord,
    critical: Sequence[InputVerdict],
    shown: tuple[InputVerdict, ...],
    reasons: list[Reason],
    codes: set[NoTradeCode],
    global_verdict: GlobalVerdict | None,
    now_mono_ns: int,
) -> SymbolVerdict:
    """Apply the global verdict (floor, codes, gate) to the symbol's own result."""
    own_state = max((item.state for item in critical), key=lambda state: state.rank)
    state = own_state
    gate = False
    if global_verdict is not None:
        state = worse_state(own_state, global_verdict.symbol_floor)
        if state is not own_state:
            reasons.extend(global_verdict.floor_reasons)
        if not global_verdict.allows_entries:
            codes.update(global_verdict.ntc_codes)
        gate = entry_gate_open(state, global_verdict.state)
    return SymbolVerdict(
        symbol=record.symbol,
        family=record.family,
        session_group=record.session_group,
        state=state,
        own_state=own_state,
        excluded=False,
        provisional=global_verdict is None,
        inputs=shown,
        reasons=tuple(dict.fromkeys(reasons))[:MAX_REASONS],
        gate_open=gate,
        ntc_codes=_ordered_codes(codes),
        as_of_mono_ns=now_mono_ns,
    )


def aggregate_symbol(
    record: ContractRecord,
    admission: Admission,
    inputs: Sequence[InputVerdict],
    requirements: SymbolRequirements,
    global_verdict: GlobalVerdict | None,
    now_mono_ns: int,
) -> SymbolVerdict:
    """MD-53: the verdict of one symbol from its inputs.

    A status that is not TRADING is EXCLUDED (``excluded_verdict``); a stale listing is UNKNOWN
    (``LISTING_STALE``, code STALE_MARKET_DATA). Otherwise the state is the maximum rank over the
    CRITICAL inputs (connection, mark, book top, price; the book only when ``requirements.book``;
    the candles only when ``requirements.candles``); a critical input that was not supplied counts
    as UNKNOWN. Inputs that are not critical are carried for the display and never counted. Reasons
    are those of every critical input that is not FRESH, worst first; ``ntc_codes`` are the codes of
    the critical inputs that FAIL or are UNKNOWN. With a ``global_verdict`` the state is raised to
    its ``symbol_floor``, the global codes join while the feed closes the gate, and ``gate_open`` is
    ``entry_gate_open``; without one the verdict is ``provisional`` (own state only, gate closed).
    ``book_judged`` is ``requirements.book``: a symbol without a required local book is never judged
    on depth, and its open gate is not a statement about depth (see ``SymbolVerdict``).

    Raises:
        ValueError: an input is of a global kind, or one kind is given twice.
    """
    if admission is Admission.EXCLUDED:
        return excluded_verdict(
            record.symbol,
            now_mono_ns,
            family=record.family,
            session_group=record.session_group,
            reason=Reason.STATUS_NOT_TRADING,
        )
    by_kind = _symbol_inputs(inputs)
    if admission is Admission.LISTING_UNKNOWN:
        unknown = _make(
            InputKind.CONNECTION, DataState.UNKNOWN, (Reason.LISTING_STALE,), since=now_mono_ns
        )
        return _finish_symbol(
            record,
            (unknown,),
            (),
            [Reason.LISTING_STALE],
            {NoTradeCode.STALE_MARKET_DATA},
            global_verdict,
            now_mono_ns,
        )
    critical = [
        by_kind.get(kind) or _missing(kind, now_mono_ns) for kind in _required_kinds(requirements)
    ]
    shown = tuple(
        sorted(
            {item.kind: item for item in [*by_kind.values(), *critical]}.values(),
            key=lambda item: SYMBOL_KINDS.index(item.kind),
        )
    )
    reasons = [
        reason
        for item in sorted(critical, key=lambda item: -item.state.rank)
        if item.state is not DataState.FRESH
        for reason in item.reasons
    ]
    finished = _finish_symbol(
        record, critical, shown, reasons, _failing_codes(critical), global_verdict, now_mono_ns
    )
    return replace(finished, book_judged=requirements.book)


# ---------------------------------------------------------------------------------------------
# Hysteresis: rule MD-54
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Track:
    """The memory of one (subject, input kind): what is shown and what is waiting."""

    effective: InputVerdict | None = None
    last_ns: int = 0
    pending_since_ns: int | None = None
    clearing_since_ns: int | None = None
    clearing_worst: InputVerdict | None = None
    long_clear: bool = False
    transitions: int = 0


class VerdictHysteresis:
    """Stops a verdict from flapping (MD-54). Pure: every call is given the moment.

    * A worse verdict is shown AT ONCE, except a statistical FAIL (``enter_hold_ms`` above 0: a lag
      or a price deviation), which is shown as LAGGING until the condition has lasted its hold.
    * A better verdict is shown only after ``data.clear_hold_s`` of CONTINUOUS better raw
      verdicts, twice as long after DESYNC or CROSSED; then the worst raw verdict seen meanwhile
      is shown, so the shown state is never better than any raw verdict of the last clear hold. A
      raw verdict that is not better restarts the wait, and so does every step down (each step
      needs its own clear hold, which is the conservative reading of "continuous").
    * The first verdict of a subject is shown as it is (no history to protect), still honouring a
      hold.

    The key is (subject, kind): a subject is a symbol, or a name such as ``global``. ``forget``
    drops a subject that left the universe. Not thread safe.

    Known property of MD-54 as written (T9 review F11): a statistical FAIL is shown only after its
    hold of CONTINUOUS raw FAIL, and a single raw sample in the WARN band restarts the timer. A
    signal that alternates around the FAIL line (a lag p95 of 3001 and 2999 ms, one second each)
    is therefore shown as LAGGING for ever and never as FAIL, and LAGGING keeps the gate open. A
    real fault does not look like that (a dead link, a crossed book and every other structural
    condition enter at once), and the entries it lets through still meet the spread and depth
    gates of Phase 4; the rule is kept as MD-54 words it.
    """

    def __init__(self, policy: QualityPolicy) -> None:
        """Create an empty memory."""
        self._policy = policy
        self._tracks: dict[tuple[str, InputKind], _Track] = {}
        self.backward_steps = 0

    def __len__(self) -> int:
        """How many (subject, kind) pairs are remembered."""
        return len(self._tracks)

    def forget(self, subject: str) -> None:
        """Drop everything remembered about ``subject``."""
        for key in [key for key in self._tracks if key[0] == subject]:
            del self._tracks[key]

    def transitions(self, subject: str, kind: InputKind) -> int:
        """How many times the shown state of (subject, kind) changed (for tests and the health)."""
        track = self._tracks.get((subject, kind))
        return 0 if track is None else track.transitions

    def apply_all(
        self, subject: str, verdicts: Sequence[InputVerdict], now_mono_ns: int
    ) -> tuple[InputVerdict, ...]:
        """``apply`` to each verdict of one subject."""
        return tuple(self.apply(subject, verdict, now_mono_ns) for verdict in verdicts)

    def apply(self, subject: str, raw: InputVerdict, now_mono_ns: int) -> InputVerdict:
        """The verdict to show for ``raw`` as of ``now_mono_ns`` (see the class docstring)."""
        key = (subject, raw.kind)
        track = self._tracks.get(key)
        if track is None:
            track = self._tracks[key] = _Track(last_ns=now_mono_ns)
        now = now_mono_ns
        if now < track.last_ns:
            self.backward_steps += 1
            now = track.last_ns
        track.last_ns = now
        shown = track.effective
        if shown is None or raw.state.rank > shown.state.rank:
            return self._enter(track, raw, now)
        if raw.state.rank == shown.state.rank:
            return self._refresh(track, raw, shown)
        return self._clear(track, raw, shown, now)

    def _enter(self, track: _Track, raw: InputVerdict, now: int) -> InputVerdict:
        """A worse raw verdict: show it now, or its LAGGING fallback while a hold is running."""
        track.clearing_since_ns = None
        track.clearing_worst = None
        hold_ns = raw.enter_hold_ms * NS_PER_MS
        if hold_ns > 0:
            if track.pending_since_ns is None:
                track.pending_since_ns = now
            if now - track.pending_since_ns < hold_ns:
                return self._show_pending(track, raw, now)
        track.pending_since_ns = None
        return self._set(track, raw, now)

    def _show_pending(self, track: _Track, raw: InputVerdict, now: int) -> InputVerdict:
        """Show LAGGING while a hold runs, unless something at least as bad is already shown."""
        shown = track.effective
        if shown is not None and shown.state.rank >= DataState.LAGGING.rank:
            return shown
        fallback = replace(
            raw,
            state=DataState.LAGGING,
            status=VerdictStatus.WARN,
            reasons=tuple(dict.fromkeys((*raw.reasons, Reason.HOLD_PENDING)))[:MAX_REASONS],
            enter_hold_ms=0,
        )
        return self._set(track, fallback, now)

    def _refresh(self, track: _Track, raw: InputVerdict, shown: InputVerdict) -> InputVerdict:
        """The same state again: keep when it began, show the newest reasons and numbers."""
        track.pending_since_ns = None
        track.clearing_since_ns = None
        track.clearing_worst = None
        track.effective = replace(raw, since_mono_ns=shown.since_mono_ns, enter_hold_ms=0)
        return track.effective

    def _clear(
        self, track: _Track, raw: InputVerdict, shown: InputVerdict, now: int
    ) -> InputVerdict:
        """A better raw verdict: count the time it stays better, then step down."""
        track.pending_since_ns = None
        if track.clearing_since_ns is None or track.clearing_worst is None:
            track.clearing_since_ns = now
            track.clearing_worst = raw
        elif raw.state.rank > track.clearing_worst.state.rank:
            track.clearing_worst = raw
        factor = STRUCTURAL_CLEAR_FACTOR if track.long_clear else 1
        if now - track.clearing_since_ns < self._policy.clear_hold_ns * factor:
            return shown
        lowered = track.clearing_worst
        track.clearing_since_ns = None
        track.clearing_worst = None
        return self._set(track, lowered, now)

    def _set(self, track: _Track, verdict: InputVerdict, now: int) -> InputVerdict:
        previous = track.effective
        if previous is None or previous.state is not verdict.state:
            track.transitions += 1
        track.effective = replace(verdict, since_mono_ns=now, enter_hold_ms=0)
        if verdict.state in _LONG_CLEAR_STATES:
            track.long_clear = True
        elif verdict.state.rank <= DataState.LAGGING.rank:
            track.long_clear = False
        return track.effective


# Original market-channel callbacks are retained by their defining producer.
def market_market_quality_check() -> None:
    """Authenticate only the project callbacks consumed by the native market wire."""
    for function, code, namespace, bindings, missing in _MARKET_MARKET_QUALITY_DEPENDENCIES:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or any(namespace.get(key, missing) is not value for key, value in bindings)
        ):
            raise _MARKET_MARKET_QUALITY_ERROR("MARKET_SOURCE_REFUSED")
        function()
    for name, owner, metaclass, mro, bindings in _MARKET_MARKET_QUALITY_CLASSES:
        current_mro = type.__getattribute__(owner, "__mro__")
        current = type.__getattribute__(owner, "__dict__")
        if (
            _MARKET_MARKET_QUALITY_NAMESPACE.get(name, _MARKET_MARKET_QUALITY_ABSENT) is not owner
            or type(owner) is not metaclass
            or len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or len(current) != len(bindings)
            or any(
                current.get(key, _MARKET_MARKET_QUALITY_ABSENT) is not value
                for key, value in bindings
            )
        ):
            raise _MARKET_MARKET_QUALITY_ERROR("MARKET_SOURCE_REFUSED")
    for function, code, namespace, bindings, closure, contents in _MARKET_MARKET_QUALITY_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(
                namespace.get(key, _MARKET_MARKET_QUALITY_ABSENT) is not value
                for key, value in bindings
            )
        ):
            raise _MARKET_MARKET_QUALITY_ERROR("MARKET_SOURCE_REFUSED")
        try:
            if any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            ):
                raise _MARKET_MARKET_QUALITY_ERROR("MARKET_SOURCE_REFUSED")
        except ValueError:
            raise _MARKET_MARKET_QUALITY_ERROR("MARKET_SOURCE_REFUSED") from None


_MARKET_MARKET_QUALITY_ABSENT: Final = object()
_MARKET_MARKET_QUALITY_ERROR: Final = ValueError
_MARKET_MARKET_QUALITY_NAMESPACE: Final = globals()
_MARKET_MARKET_QUALITY_DEPENDENCIES: Final = (MARKET_MARKET_MODELS_ORIGINALS,)
_MARKET_MARKET_QUALITY_CLASSES: Final = tuple(
    (
        owner.__name__,
        owner,
        type(owner),
        type.__getattribute__(owner, "__mro__"),
        tuple(type.__getattribute__(owner, "__dict__").items()),
    )
    for owner in (
        InputVerdict,
        ConnectionVerdict,
        GlobalVerdict,
        SymbolVerdict,
        DataState,
        InputKind,
        VerdictStatus,
        GlobalState,
        Reason,
        NoTradeCode,
        ClockOffsetState,
    )
)
_MARKET_MARKET_QUALITY_METHODS: Final = tuple(
    function
    for owner, names in (
        (InputVerdict, ("__init__", "__post_init__", "__setattr__")),
        (ConnectionVerdict, ("__init__", "__post_init__", "__setattr__")),
        (GlobalVerdict, ("__init__", "__post_init__", "__setattr__")),
        (SymbolVerdict, ("__init__", "__post_init__", "__setattr__")),
        (DataState, ("rank",)),
    )
    for name in names
    for descriptor in (type.__getattribute__(owner, "__dict__").get(name),)
    for function in (descriptor.fget if type(descriptor) is property else descriptor,)
    if type(function) is FunctionType
)
_MARKET_MARKET_QUALITY_FUNCTIONS: Final = tuple(
    (
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _MARKET_MARKET_QUALITY_ABSENT))
            for key in function.__code__.co_names
            if key != "_MARKET_MARKET_QUALITY_FUNCTIONS"
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for raw in (
        market_market_quality_check,
        status_of,
        _is_member,
        _check_evidence,
        *_MARKET_MARKET_QUALITY_METHODS,
    )
    for function in (cast("FunctionType", raw),)
)
MARKET_MARKET_QUALITY_ORIGINALS: Final = (
    market_market_quality_check,
    market_market_quality_check.__code__,
    market_market_quality_check.__globals__,
    tuple(
        (key, market_market_quality_check.__globals__.get(key, _MARKET_MARKET_QUALITY_ABSENT))
        for key in market_market_quality_check.__code__.co_names
    ),
    _MARKET_MARKET_QUALITY_ABSENT,
)
