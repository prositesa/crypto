"""P17 FN5: the pure market read kernel (funding countdown, chips, spread and grouped book).

The expectations come from the plan and the Phase 3 and Phase 4 contracts, not from the module
under test: ``T`` of ``!markPrice@arr`` is the NEXT funding time (PLAN FN5, market_models.py), the
delivery chip holds once the risk limit ``min_time_to_delivery_s`` before delivery is reached (the
risk engine admits an entry only while ``delivery - now`` exceeds it, risk_evaluate.py), a chip
whose input nobody knows is UNKNOWN with its reason (law 6; the risk engine refuses every such
case), the spread is ``(ask - bid) / mid`` in basis points (the definition of
``BookTop.spread_bps`` and ``risk_inputs``), bids group down and asks group up, and the chart
timeframes are the plan's eight. Book views come from the real ``LocalOrderBook`` seeded with one
snapshot, so every frontier is the producer's own; the only hand-built view is a crossed one, which
no usable book produces.

Every control is a function of the module: it runs on the real ``trader_domain.portal_markets``
and on a copy of the real source with one fault, loaded from a file under tmp_path by the standard
source loader, and the faulty copy must turn it RED through the control's OWN assertion (lesson
81): a fault that only trips an invariant of the module (a ValueError of ``GroupedBook``) is not
counted as caught, so each control reaches its oracle on an input the fault cannot crash. The
faults are the plan's mutation "a fixed 8 h countdown", asks grouped by floor, levels beyond the
count, a spread through float and the delivery chip at 49 h, plus an UNKNOWN chip collapsed into
CLEAR, an UNKNOWN family read as clear, the 48 h label used instead of the caller's limit, the
default window carried instead of the applied one, an open session type dropped, a bid bucket
priced 0, the pre-close horizon ignored or ended early, and a frontier, family, cooldown, session
and timeframe fault. The open session types are pinned to the set literal of the risk engine's
session gate, read from that gate's source through an import edge.
"""

import ast
import importlib.util
import inspect
import sys
import textwrap
from collections.abc import Callable
from dataclasses import replace
from decimal import ROUND_HALF_EVEN, Context, Decimal
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.unit.domain.market_support import (
    PERPETUAL_DELIVERY_MS,
    book_top,
    make_coin_m_record,
    make_record,
    mark_tick,
)
from trader.config.keys import (
    RISK_MIN_TIME_TO_DELIVERY_S,
    RISK_NEW_LISTING_COOLDOWN_HOURS,
    RISK_TRADFI_PRE_CLOSE_CUTOFF_S,
)
from trader.config.registry import DefaultKind
from trader_domain import portal_markets, risk_evaluate
from trader_domain.candles import Timeframe
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    SessionGroup,
    UnderlyingKind,
)
from trader_domain.market_models import SessionState, SessionType, TradingSchedule
from trader_domain.order_book import (
    BookState,
    BookTopView,
    BookView,
    DepthSnapshot,
    Level,
    LocalOrderBook,
    SyncOutcome,
)
from trader_domain.portal_markets import (
    CHART_TIMEFRAMES,
    DELIVERY_CHIP_MS,
    MAX_BOOK_LEVELS,
    BookReason,
    CallerChipFacts,
    ChipReading,
    ChipReason,
    ChipState,
    CountdownStatus,
    EligibilityChip,
    EligibilityChips,
    FundingCountdown,
    FundingReason,
    GroupedBook,
    SpreadBps,
    SpreadReason,
    delivery_chip,
    eligibility_chips,
    funding_countdown,
    group_book,
    listing_cooldown,
    session_closed,
    spread_bps,
)
from trader_domain.portal_view import CALCULATION_PRECISION

SOURCE_PATH = Path(portal_markets.__file__)
REAL = SOURCE_PATH.read_text(encoding="utf-8")
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]

_serial = count()

HOUR_MS = 3_600_000
EIGHT_UTC_MS = 1_791_619_200_000
"""2026-10-10 08:00:00 UTC, a boundary of the 8 h funding grid."""
NOW_MS = 1_791_619_557_000
"""08:05:57 UTC, the ``E`` of the captured BTCUSDT markPriceUpdate frame (``mark_tick``)."""
SIXTEEN_UTC_MS = EIGHT_UTC_MS + 8 * HOUR_MS
"""16:00 UTC, the captured ``T`` of BTCUSDT, which funds every 8 h."""
NOON_UTC_MS = EIGHT_UTC_MS + 4 * HOUR_MS
"""12:00 UTC, the next funding of a symbol that funds every 4 h: off the 8 h grid."""
QUARTER_DELIVERY_MS = 1_798_185_600_000
"""The deliveryDate of BTCUSDT_261225 in the captured listing (test_contract_family)."""
MS_PER_S = 1000
COOLDOWN_MS = 72 * HOUR_MS
"""The default risk limit new_listing_cooldown_hours (72) in milliseconds."""
DELIVERY_WINDOW_MS = 48 * HOUR_MS
"""The default risk limit min_time_to_delivery_s (172 800 s) in milliseconds."""
TIGHTER_WINDOW_MS = 72 * HOUR_MS
"""A tightened min_time_to_delivery_s (259 200 s) in milliseconds."""
PRE_CLOSE_CUTOFF_MS = 1800 * MS_PER_S
"""The default risk limit tradfi_pre_close_cutoff_s (1800 s) in milliseconds."""
HORIZON_MS = NOW_MS + PRE_CLOSE_CUTOFF_MS
"""The risk session gate's pre-close horizon at ``NOW_MS``: ``now + cutoff``."""
PLAN_TIMEFRAMES = ["1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"]
PLAN_CHIPS = [
    "BELOW_VOLUME_FLOOR",
    "LISTING_COOLDOWN",
    "SESSION_CLOSED",
    "DELIVERY_WITHIN_48H",
    "REDUCE_ONLY",
    "LOCKED_FOR_YOU",
    "MANAGED_BY_BRAIN",
]


# --- builders -------------------------------------------------------------------------------------


def ladder(*pairs: tuple[str, str]) -> tuple[Level, ...]:
    """Levels from (price, quantity) texts, as exact Decimals."""
    return tuple((Decimal(price), Decimal(quantity)) for price, quantity in pairs)


TIGHT_BIDS = ladder(("100.1", "1.5"), ("99.4", "2"), ("98.7", "3"))
TIGHT_ASKS = ladder(("100.2", "0.1"), ("100.9", "0.2"), ("101.3", "5"))
WIDE_BIDS = tuple((Decimal(1000 - offset), Decimal(offset + 1)) for offset in range(25))
WIDE_ASKS = tuple((Decimal(1001 + offset), Decimal(offset + 1)) for offset in range(25))
FRONT_BIDS = ladder(("100.4", "1"), ("100.1", "2"), ("99.6", "4"), ("99.2", "8"))
FRONT_ASKS = ladder(("100.6", "1"), ("100.9", "2"), ("101.4", "4"), ("101.8", "8"))
EDGE_BIDS = ladder(("100.4", "1"), ("100.1", "2"), ("99.6", "4"), ("99", "8"))
EDGE_ASKS = ladder(("100.6", "1"), ("100.9", "2"), ("101.4", "4"), ("102", "8"))
FRONT_LIMIT = 4
"""A snapshot side that holds as many levels as were requested ends at its last price."""


def seeded_view(
    bids: tuple[Level, ...],
    asks: tuple[Level, ...],
    *,
    limit: int = 1000,
    levels: int | None = None,
) -> BookView:
    """A view of the real LocalOrderBook seeded with one snapshot requested at ``limit``.

    A side with fewer levels than ``limit`` is known entirely; a side with ``limit`` levels ends at
    its last price. ``levels`` cuts the view as ``LocalOrderBook.view`` does.
    """
    book = LocalOrderBook("TESTUSDT", max_buffer_events=1000, min_levels=1)
    snapshot = DepthSnapshot(
        last_update_id=10, event_ms=1, tx_ms=1, bids=bids, asks=asks, requested_limit=limit
    )
    assert book.load_snapshot(snapshot) is SyncOutcome.SEEDED
    view = book.view(levels)
    assert view is not None
    return view


def crossed_view(bid: str, ask: str) -> BookView:
    """A crossed or locked view built by hand: DATA only, no usable LocalOrderBook produces one
    (a crossed snapshot or event moves the book to DESYNC)."""
    return BookView(
        symbol="TESTUSDT",
        version=1,
        last_update_id=10,
        state=BookState.SYNCED,
        bids=ladder((bid, "1")),
        asks=ladder((ask, "1")),
        bid_frontier=None,
        ask_frontier=None,
        known_depth_bps_bid=None,
        known_depth_bps_ask=None,
        complete_bid=True,
        complete_ask=True,
    )


def top_view(bid: str, ask: str, bid_quantity: str = "1", ask_quantity: str = "1") -> BookTopView:
    return BookTopView(
        bid=Decimal(bid),
        bid_quantity=Decimal(bid_quantity),
        ask=Decimal(ask),
        ask_quantity=Decimal(ask_quantity),
        last_update_id=1,
        version=1,
    )


def quarterly(**overrides: Any) -> ContractRecord:
    """The USD-M BTCUSDT_261225 quarterly of the captured listing."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT_261225",
        "pair": "BTCUSDT",
        "contract_type_raw": "CURRENT_QUARTER",
        "delivery_ms": QUARTER_DELIVERY_MS,
    }
    fields.update(overrides)
    return make_record(**fields)


def coin_m_quarterly() -> ContractRecord:
    """A COIN-M quarterly delivering at the same time."""
    return make_coin_m_record(
        symbol="BTCUSD_261225", contract_type_raw="CURRENT_QUARTER", delivery_ms=QUARTER_DELIVERY_MS
    )


def coin_m_record_undated() -> ContractRecord:
    """A COIN-M quarterly whose listing row carries no delivery date."""
    return make_coin_m_record(
        symbol="BTCUSD_261225", contract_type_raw="CURRENT_QUARTER", delivery_ms=None
    )


def gold(**overrides: Any) -> ContractRecord:
    """XAUUSDT, a TradFi perpetual on a commodity: its schedule key is COMMODITY."""
    return make_record(
        symbol="XAUUSDT",
        pair="XAUUSDT",
        contract_type_raw="TRADIFI_PERPETUAL",
        underlying_raw="COMMODITY",
        **overrides,
    )


def pre_ipo(**overrides: Any) -> ContractRecord:
    """A pre-IPO TradFi perpetual: its underlying keeps a schedule but has no schedule key."""
    return make_record(
        symbol="PREIPOUSDT",
        pair="PREIPOUSDT",
        contract_type_raw="TRADIFI_PERPETUAL",
        underlying_raw="PREMARKET",
        **overrides,
    )


def session(
    session_type: SessionType,
    *,
    group: SessionGroup = SessionGroup.COMMODITY,
    start_ms: int = NOW_MS - HOUR_MS,
    end_ms: int = NOW_MS + HOUR_MS,
) -> SessionState:
    return SessionState(group=group, session_type=session_type, start_ms=start_ms, end_ms=end_ms)


def same_facts(*, value: bool | None) -> CallerChipFacts:
    """The four caller facts, each ``value`` (None: no owner has delivered them)."""
    return CallerChipFacts(
        below_volume_floor=value, reduce_only=value, locked_for_you=value, managed_by_brain=value
    )


def state_of(reading: Any) -> str:
    """The state word of a chip reading of any copy of the module."""
    return str(reading.state.value)


def reason_of(reading: Any) -> str | None:
    """The reason word of a chip reading of any copy of the module, or None."""
    return None if reading.reason is None else str(reading.reason.value)


def pairs_of(unknown: Any) -> list[tuple[str, str]]:
    """The (chip, reason) words of an ``EligibilityChips.unknown`` of any copy of the module."""
    return [(str(chip.value), str(reason.value)) for chip, reason in unknown]


def module_chips(
    m: ModuleType,
    record: ContractRecord,
    now_ms: int,
    *,
    window_ms: int = DELIVERY_WINDOW_MS,
    sessions: SessionState | TradingSchedule | None = None,
) -> Any:
    """``m.eligibility_chips`` at the default cooldown and pre-close cutoff, every caller fact
    False (supplied and clear)."""
    facts = m.CallerChipFacts(
        below_volume_floor=False, reduce_only=False, locked_for_you=False, managed_by_brain=False
    )
    return m.eligibility_chips(
        record,
        now_ms,
        sessions=sessions,
        listing_cooldown_ms=COOLDOWN_MS,
        delivery_window_ms=window_ms,
        pre_close_cutoff_ms=PRE_CLOSE_CUTOFF_MS,
        facts=facts,
    )


def delivering_perpetual(delivery_ms: int = NOW_MS + HOUR_MS) -> ContractRecord:
    """A USD-M PERPETUAL_DELIVERING row delivering one hour after ``NOW_MS``: a real dated
    contract type that ``classify_contract`` maps to no family (UNKNOWN)."""
    return make_record(contract_type_raw="PERPETUAL_DELIVERING", delivery_ms=delivery_ms)


def monthly(delivery_ms: int = NOW_MS + HOUR_MS) -> ContractRecord:
    """A USD-M CURRENT_MONTH row: dated, and UNKNOWN to ``classify_contract``."""
    return make_record(
        symbol="BTCUSDT_261127",
        pair="BTCUSDT",
        contract_type_raw="CURRENT_MONTH",
        delivery_ms=delivery_ms,
    )


def closing_at(end_ms: int, *, after: SessionType = SessionType.NO_TRADING) -> TradingSchedule:
    """A commodity schedule: REGULAR from an hour before ``NOW_MS`` to ``end_ms``, then a session
    of type ``after`` from ``end_ms`` for 8 h."""
    regular = session(SessionType.REGULAR, end_ms=end_ms)
    following = session(after, start_ms=end_ms, end_ms=end_ms + 8 * HOUR_MS)
    return TradingSchedule(sessions=(regular, following), fetched_utc_ns=1)


def risk_admitted_session_types() -> frozenset[SessionType]:
    """The session types the risk session gate admits: the set literal of
    ``segment.session_type not in {...}`` in ``risk_evaluate._GateRun.sessions``.

    Read from the imported module's own source, so the pre-gate's import graph selects this test
    whenever risk_evaluate changes (risk_evaluate is read here, never edited).
    """
    source = textwrap.dedent(inspect.getsource(risk_evaluate._GateRun.sessions))
    literals: list[ast.Set] = []
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Compare)
            and isinstance(node.left, ast.Attribute)
            and node.left.attr == "session_type"
            and len(node.ops) == 1
            and isinstance(node.ops[0], ast.NotIn)
        ):
            comparator = node.comparators[0]
            assert isinstance(comparator, ast.Set), "the admitted types are a set literal"
            literals.append(comparator)
    assert len(literals) == 1, "the session gate compares session_type with one set literal"
    admitted: list[SessionType] = []
    for element in literals[0].elts:
        assert isinstance(element, ast.Attribute)
        assert isinstance(element.value, ast.Name)
        assert element.value.id == "SessionType"
        admitted.append(SessionType[element.attr])
    assert len(set(admitted)) == len(admitted)
    return frozenset(admitted)


def test_the_fixtures_are_the_captured_contracts() -> None:
    assert mark_tick().event_ms == NOW_MS
    assert mark_tick().next_funding_ms == SIXTEEN_UTC_MS
    assert EIGHT_UTC_MS % (8 * HOUR_MS) == 0
    assert quarterly().family is ContractFamily.QUARTERLY_DELIVERY
    assert coin_m_quarterly().family is ContractFamily.COIN_M_DELIVERY
    assert make_record().family is ContractFamily.CRYPTO_PERPETUAL
    assert make_record().delivery_ms == PERPETUAL_DELIVERY_MS
    assert gold().family is ContractFamily.TRADIFI_PERPETUAL
    assert gold().session_group is SessionGroup.COMMODITY
    assert make_record().session_group is SessionGroup.NONE
    assert pre_ipo().family is ContractFamily.TRADIFI_PERPETUAL
    assert pre_ipo().underlying is UnderlyingKind.PREMARKET
    assert pre_ipo().session_group is SessionGroup.NONE
    assert quarterly(delivery_ms=None, onboard_ms=None).family is ContractFamily.QUARTERLY_DELIVERY
    for dated in (delivering_perpetual(), monthly()):
        assert dated.family is ContractFamily.UNKNOWN
        assert dated.delivery_ms == NOW_MS + HOUR_MS
        assert dated.underlying is UnderlyingKind.COIN
    schedule = closing_at(HORIZON_MS)
    assert [row.session_type for row in schedule.sessions] == [
        SessionType.REGULAR,
        SessionType.NO_TRADING,
    ]
    assert schedule.sessions[0].end_ms == schedule.sessions[1].start_ms == HORIZON_MS
    front = seeded_view(FRONT_BIDS, FRONT_ASKS, limit=FRONT_LIMIT)
    assert (front.bid_frontier, front.ask_frontier) == (Decimal("99.2"), Decimal("101.8"))
    assert (front.complete_bid, front.complete_ask) == (False, False)
    whole = seeded_view(TIGHT_BIDS, TIGHT_ASKS)
    assert (whole.bid_frontier, whole.ask_frontier) == (None, None)


# --- controls: each runs on the real module and on a faulty copy -------------------------------


def check_countdown_uses_t(m: ModuleType) -> None:
    """The countdown is ``T - now``: the captured 8 h symbol, a 4 h symbol off the 8 h grid and
    the last millisecond before ``T``."""
    family = ContractFamily.CRYPTO_PERPETUAL
    captured = m.funding_countdown(mark_tick(), family, NOW_MS)
    four_hourly = m.funding_countdown(mark_tick(next_funding_ms=NOON_UTC_MS), family, NOW_MS)
    last = m.funding_countdown(mark_tick(next_funding_ms=NOW_MS + 1), family, NOW_MS)
    assert captured.remaining_ms == 28_443_000
    assert four_hourly.remaining_ms == 14_043_000
    assert last.remaining_ms == 1


def check_grouping_goldens(m: ModuleType) -> None:
    """Bids group down and asks group up: 99.4 / 100.2 groups to 99 / 101 and the tight top
    100.1 / 100.2 to 100 / 101. The first view is one whose asks, grouped down, still lie above
    its bids, so a fault there fails this oracle, not the crossed-top invariant of GroupedBook."""
    apart = m.group_book(seeded_view(TIGHT_BIDS[1:], TIGHT_ASKS), Decimal(1))
    assert apart.bids == ladder(("99", "2"), ("98", "3"))
    assert apart.asks == ladder(("101", "0.3"), ("102", "5"))
    view = seeded_view(TIGHT_BIDS, TIGHT_ASKS)
    whole = m.group_book(view, Decimal(1))
    assert whole.bids == ladder(("100", "1.5"), ("99", "2"), ("98", "3"))
    assert whole.asks == ladder(("101", "0.3"), ("102", "5"))
    assert whole.bids[0][0] < whole.asks[0][0]
    assert (whole.complete_bid, whole.complete_ask) == (True, True)
    half = m.group_book(view, Decimal("0.5"))
    assert half.bids == ladder(("100", "1.5"), ("99", "2"), ("98.5", "3"))
    assert half.asks == ladder(("100.5", "0.1"), ("101", "0.2"), ("101.5", "5"))


def check_at_most_twenty_levels(m: ModuleType) -> None:
    """25 buckets a side give the best ``levels``: 5 when 5 are asked for, else 20, and the side
    is no longer complete. The 5-level case comes first, so a count fault fails this oracle below
    the 20-level invariant of GroupedBook."""
    view = seeded_view(WIDE_BIDS, WIDE_ASKS)
    five = m.group_book(view, Decimal(1), 5)
    assert len(five.bids) == 5
    assert len(five.asks) == 5
    full = m.group_book(view, Decimal(1))
    assert len(full.bids) == 20
    assert len(full.asks) == 20
    assert full.bids[0] == (Decimal(1000), Decimal(1))
    assert full.bids[-1] == (Decimal(981), Decimal(20))
    assert full.asks[-1] == (Decimal(1020), Decimal(20))
    assert (full.complete_bid, full.complete_ask) == (False, False)


def check_spread_exact(m: ModuleType) -> None:
    """Exact Decimal basis points of the mid, never a float approximation; a non-terminating one
    is rounded once to the portal's ``CALCULATION_PRECISION``."""
    tenths = m.spread_bps(top_view("0.1", "0.3"))
    assert type(tenths.bps) is Decimal
    assert tenths.bps == Decimal(10000)
    assert m.spread_bps(top_view("99.9975", "100.0025")).bps == Decimal("0.5")
    captured = m.spread_bps(top_view("82784.30", "82784.40"))
    oracle = Context(prec=CALCULATION_PRECISION, rounding=ROUND_HALF_EVEN).divide(
        Decimal("2000.0"), Decimal("165568.70")
    )
    assert captured.bps == oracle


def check_delivery_window(m: ModuleType) -> None:
    """The chip holds from exactly the window before delivery on, delivery included, as the risk
    engine refuses once ``delivery - now`` is no longer above the limit."""
    record = quarterly()
    window = DELIVERY_WINDOW_MS
    start = QUARTER_DELIVERY_MS - window
    assert state_of(m.delivery_chip(record, start, window)) == "HOLDS"
    assert state_of(m.delivery_chip(record, start - 1, window)) == "CLEAR"
    assert state_of(m.delivery_chip(record, QUARTER_DELIVERY_MS - 1, window)) == "HOLDS"
    assert state_of(m.delivery_chip(record, QUARTER_DELIVERY_MS, window)) == "HOLDS"


def check_delivery_window_is_the_callers(m: ModuleType) -> None:
    """A tightened limit (72 h) reaches the chip: it holds 72 h before delivery, not only 48 h."""
    record = quarterly()
    start = QUARTER_DELIVERY_MS - TIGHTER_WINDOW_MS
    assert state_of(m.delivery_chip(record, start, TIGHTER_WINDOW_MS)) == "HOLDS"
    assert state_of(m.delivery_chip(record, start - 1, TIGHTER_WINDOW_MS)) == "CLEAR"
    assert state_of(m.delivery_chip(record, start, DELIVERY_WINDOW_MS)) == "CLEAR"


def check_delivery_label_is_the_registered_limit(m: ModuleType) -> None:
    """The 48 h of the label is the registered default of ``min_time_to_delivery_s``."""
    default = RISK_MIN_TIME_TO_DELIVERY_S.default
    assert default.kind is DefaultKind.VALUE
    assert default.value is not None
    assert default.value * MS_PER_S == m.DELIVERY_CHIP_MS


def check_unknown_is_never_clear(m: ModuleType) -> None:
    """Inputs nobody knows give UNKNOWN chips with their reasons, held apart; none reads clear."""
    undated = m.eligibility_chips(
        quarterly(delivery_ms=None, onboard_ms=None),
        NOW_MS,
        sessions=None,
        listing_cooldown_ms=COOLDOWN_MS,
        delivery_window_ms=DELIVERY_WINDOW_MS,
        pre_close_cutoff_ms=PRE_CLOSE_CUTOFF_MS,
        facts=m.CallerChipFacts(
            below_volume_floor=None, reduce_only=None, locked_for_you=None, managed_by_brain=None
        ),
    )
    assert undated.held == ()
    assert pairs_of(undated.unknown) == [
        ("BELOW_VOLUME_FLOOR", "NOT_SUPPLIED"),
        ("LISTING_COOLDOWN", "NO_ONBOARD_DATE"),
        ("DELIVERY_WITHIN_48H", "NO_DELIVERY_DATE"),
        ("REDUCE_ONLY", "NOT_SUPPLIED"),
        ("LOCKED_FOR_YOU", "NOT_SUPPLIED"),
        ("MANAGED_BY_BRAIN", "NOT_SUPPLIED"),
    ]
    assert state_of(undated.reading(m.EligibilityChip.SESSION_CLOSED)) == "CLEAR"
    unscheduled = m.session_closed(gold(), None, NOW_MS, PRE_CLOSE_CUTOFF_MS)
    assert (state_of(unscheduled), reason_of(unscheduled)) == ("UNKNOWN", "NO_SESSION_SOURCE")


def check_unknown_family_is_never_clear(m: ModuleType) -> None:
    """A contract of an UNKNOWN family one hour before its real delivery is UNKNOWN
    (FAMILY_UNKNOWN), directly and among the chips: never a clear delivery chip."""
    record = delivering_perpetual()
    direct = m.delivery_chip(record, NOW_MS, DELIVERY_WINDOW_MS)
    assert (state_of(direct), reason_of(direct)) == ("UNKNOWN", "FAMILY_UNKNOWN")
    chips = module_chips(m, record, NOW_MS)
    assert chips.held == ()
    assert pairs_of(chips.unknown) == [("DELIVERY_WITHIN_48H", "FAMILY_UNKNOWN")]


def check_chips_carry_the_applied_window(m: ModuleType) -> None:
    """72 h before delivery under a tightened 72 h limit the chip holds and the chips carry 72 h,
    the window their label shows, not the 48 h default; at the default limit they carry 48 h."""
    at_72h = QUARTER_DELIVERY_MS - TIGHTER_WINDOW_MS
    tightened = module_chips(m, quarterly(), at_72h, window_ms=TIGHTER_WINDOW_MS)
    assert [chip.value for chip in tightened.held] == ["DELIVERY_WITHIN_48H"]
    assert tightened.delivery_window_ms == TIGHTER_WINDOW_MS
    assert module_chips(m, quarterly(), at_72h).delivery_window_ms == DELIVERY_WINDOW_MS


def check_session_states(m: ModuleType) -> None:
    """NO_TRADING holds, an open type is clear, and what the risk gate cannot judge is UNKNOWN."""
    cutoff = PRE_CLOSE_CUTOFF_MS
    readings = {
        "closed": m.session_closed(gold(), session(SessionType.NO_TRADING), NOW_MS, cutoff),
        "regular": m.session_closed(gold(), session(SessionType.REGULAR), NOW_MS, cutoff),
        "type unknown": m.session_closed(gold(), session(SessionType.UNKNOWN), NOW_MS, cutoff),
        "no source": m.session_closed(gold(), None, NOW_MS, cutoff),
        "no key": m.session_closed(pre_ipo(), session(SessionType.REGULAR), NOW_MS, cutoff),
        "coin": m.session_closed(make_record(), None, NOW_MS, cutoff),
    }
    assert {name: (state_of(it), reason_of(it)) for name, it in readings.items()} == {
        "closed": ("HOLDS", None),
        "regular": ("CLEAR", None),
        "type unknown": ("UNKNOWN", "SESSION_TYPE_UNKNOWN"),
        "no source": ("UNKNOWN", "NO_SESSION_SOURCE"),
        "no key": ("UNKNOWN", "NO_SCHEDULE_KEY"),
        "coin": ("CLEAR", None),
    }


def check_pre_close_horizon(m: ModuleType) -> None:
    """The risk gate refuses unless open sessions reach BEYOND ``now + cutoff``: a REGULAR session
    that ends exactly at the horizon, followed by NO_TRADING, holds the chip; one that ends a
    millisecond later outlives the horizon and the chip is clear."""
    cutoff = PRE_CLOSE_CUTOFF_MS
    at = m.session_closed(gold(), closing_at(HORIZON_MS), NOW_MS, cutoff)
    beyond = m.session_closed(gold(), closing_at(HORIZON_MS + 1), NOW_MS, cutoff)
    assert (state_of(at), reason_of(at)) == ("HOLDS", None)
    assert (state_of(beyond), reason_of(beyond)) == ("CLEAR", None)


def check_open_sessions_are_the_risk_engines(m: ModuleType) -> None:
    """The open session types are exactly the set literal of the risk session gate."""
    assert risk_admitted_session_types() == m._OPEN_SESSIONS


def check_no_bid_priced_zero(m: ModuleType) -> None:
    """A step above the bid refuses the grouping (STEP_ABOVE_BID) instead of listing a bid at
    price 0; a step equal to the bid groups it at its own price."""
    view = seeded_view(ladder(("0.0001", "5")), ladder(("0.00012", "3")))
    coarse = m.group_book(view, Decimal("0.0002"))
    assert coarse.reason is m.BookReason.STEP_ABOVE_BID
    assert (coarse.bids, coarse.asks) == ((), ())
    even = m.group_book(view, Decimal("0.0001"))
    assert even.reason is None
    assert even.bids == ladder(("0.0001", "5"))
    assert even.asks == ladder(("0.0002", "3"))


def check_frontier_respected(m: ModuleType) -> None:
    """A bucket that reaches past the frontier is left out; one that ends on it is listed."""
    cut = m.group_book(seeded_view(FRONT_BIDS, FRONT_ASKS, limit=FRONT_LIMIT), Decimal(1))
    assert cut.bids == ladder(("100", "3"))
    assert cut.asks == ladder(("101", "3"))
    assert (cut.complete_bid, cut.complete_ask) == (False, False)
    edge = m.group_book(seeded_view(EDGE_BIDS, EDGE_ASKS, limit=FRONT_LIMIT), Decimal(1))
    assert edge.bids == ladder(("100", "3"), ("99", "12"))
    assert edge.asks == ladder(("101", "3"), ("102", "12"))


def check_delivery_family_only(m: ModuleType) -> None:
    """The perpetual sentinel and a SETTLING perpetual's settlement time are clear."""
    window = DELIVERY_WINDOW_MS
    settling = make_record(status_raw="SETTLING", delivery_ms=NOW_MS + HOUR_MS)
    sentinel = PERPETUAL_DELIVERY_MS - HOUR_MS
    assert state_of(m.delivery_chip(make_record(), sentinel, window)) == "CLEAR"
    assert state_of(m.delivery_chip(settling, NOW_MS, window)) == "CLEAR"
    delivering = m.delivery_chip(coin_m_quarterly(), QUARTER_DELIVERY_MS - HOUR_MS, window)
    assert state_of(delivering) == "HOLDS"


def check_listing_cooldown(m: ModuleType) -> None:
    """The cooldown ends exactly when the risk engine admits an entry: now - onboard >= cooldown."""
    fresh = make_record(onboard_ms=NOW_MS - COOLDOWN_MS + 1)
    done = make_record(onboard_ms=NOW_MS - COOLDOWN_MS)
    assert state_of(m.listing_cooldown(fresh, NOW_MS, COOLDOWN_MS)) == "HOLDS"
    assert state_of(m.listing_cooldown(done, NOW_MS, COOLDOWN_MS)) == "CLEAR"


def check_timeframes(m: ModuleType) -> None:
    """The chart offers exactly the plan's eight timeframes, which are all of ``Timeframe``."""
    assert tuple(Timeframe) == m.CHART_TIMEFRAMES
    assert [frame.value for frame in m.CHART_TIMEFRAMES] == PLAN_TIMEFRAMES


CHECKS: tuple[Check, ...] = (
    check_countdown_uses_t,
    check_grouping_goldens,
    check_at_most_twenty_levels,
    check_spread_exact,
    check_delivery_window,
    check_delivery_window_is_the_callers,
    check_delivery_label_is_the_registered_limit,
    check_unknown_is_never_clear,
    check_unknown_family_is_never_clear,
    check_chips_carry_the_applied_window,
    check_session_states,
    check_pre_close_horizon,
    check_open_sessions_are_the_risk_engines,
    check_no_bid_priced_zero,
    check_frontier_respected,
    check_delivery_family_only,
    check_listing_cooldown,
    check_timeframes,
)

FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    (
        "a fixed 8 h countdown",
        check_countdown_uses_t,
        (("remaining_ms=next_funding - now,", "remaining_ms=8 * HOUR_MS - now % (8 * HOUR_MS),"),),
    ),
    (
        "asks grouped by floor",
        check_grouping_goldens,
        (
            (
                "index = math.floor(ratio) if is_bid else math.ceil(ratio)",
                "index = math.floor(ratio)",
            ),
        ),
    ),
    (
        "levels beyond the count returned",
        check_at_most_twenty_levels,
        (("listed_bids = bids[:count]", "listed_bids = bids[: count + 1]"),),
    ),
    (
        "spread through float",
        check_spread_exact,
        (
            ("bid = Fraction(top.bid)", "bid = Fraction(float(top.bid))"),
            ("ask = Fraction(top.ask)", "ask = Fraction(float(top.ask))"),
        ),
    ),
    (
        "delivery chip at 49 h",
        check_delivery_window,
        (
            (
                "return _HOLDS if now >= delivery - window else _CLEAR",
                "return _HOLDS if now >= delivery - window - HOUR_MS else _CLEAR",
            ),
        ),
    ),
    (
        "delivery chip ends at delivery",
        check_delivery_window,
        (
            (
                "return _HOLDS if now >= delivery - window else _CLEAR",
                "return _HOLDS if delivery - window <= now < delivery else _CLEAR",
            ),
        ),
    ),
    (
        "the 48 h label used instead of the caller's limit",
        check_delivery_window_is_the_callers,
        (('window = _time(window_ms, "window_ms")', "window = DELIVERY_CHIP_MS"),),
    ),
    (
        "delivery label at 49 h",
        check_delivery_label_is_the_registered_limit,
        (("DELIVERY_CHIP_MS: Final = 48 * HOUR_MS", "DELIVERY_CHIP_MS: Final = 49 * HOUR_MS"),),
    ),
    (
        "an UNKNOWN chip collapsed into CLEAR",
        check_unknown_is_never_clear,
        (("return ChipReading(ChipState.UNKNOWN, reason)", "return _CLEAR"),),
    ),
    (
        "a caller fact not supplied read as clear",
        check_unknown_is_never_clear,
        (("return _unknown(ChipReason.NOT_SUPPLIED)", "return _CLEAR"),),
    ),
    (
        "an undated delivery contract read as clear",
        check_unknown_is_never_clear,
        (("return _unknown(ChipReason.NO_DELIVERY_DATE)", "return _CLEAR"),),
    ),
    (
        "a missing onboard date read as clear",
        check_unknown_is_never_clear,
        (("return _unknown(ChipReason.NO_ONBOARD_DATE)", "return _CLEAR"),),
    ),
    (
        "an unknown family read as clear",
        check_unknown_family_is_never_clear,
        (("return _unknown(ChipReason.FAMILY_UNKNOWN)", "return _CLEAR"),),
    ),
    (
        "the default window carried instead of the applied one",
        check_chips_carry_the_applied_window,
        (("delivery_window_ms=delivery_window_ms,", "delivery_window_ms=DELIVERY_CHIP_MS,"),),
    ),
    (
        "an UNKNOWN session type read as open",
        check_session_states,
        (("        if kind not in _OPEN_SESSIONS:\n", "        if False:\n"),),
    ),
    (
        "the pre-close horizon ended a millisecond early",
        check_pre_close_horizon,
        (("if moment > horizon:", "if moment >= horizon:"),),
    ),
    (
        "the pre-close cutoff ignored",
        check_pre_close_horizon,
        (
            (
                "return _session_reading(group, sessions, now, now + cutoff)",
                "return _session_reading(group, sessions, now, now)",
            ),
        ),
    ),
    (
        "an open session type dropped",
        check_open_sessions_are_the_risk_engines,
        (("        SessionType.OVERNIGHT,\n", ""),),
    ),
    (
        "a bid bucket priced 0",
        check_no_bid_priced_zero,
        (("if listed_bids and listed_bids[-1][0] <= 0:", "if False:"),),
    ),
    (
        "no session source read as clear",
        check_session_states,
        (("return _unknown(ChipReason.NO_SESSION_SOURCE)", "return _CLEAR"),),
    ),
    (
        "a PREMARKET underlying read as round the clock",
        check_session_states,
        (("return _unknown(ChipReason.NO_SCHEDULE_KEY)", "return _CLEAR"),),
    ),
    (
        "frontier ignored",
        check_frontier_respected,
        (("return boundary >= edge if is_bid else boundary <= edge", "return True"),),
    ),
    (
        "delivery chip for every family",
        check_delivery_family_only,
        (("    if not family.is_delivery:\n", "    if False:\n"),),
    ),
    (
        "cooldown ends late",
        check_listing_cooldown,
        (
            (
                "return _HOLDS if now < onboard + cooldown else _CLEAR",
                "return _HOLDS if now <= onboard + cooldown else _CLEAR",
            ),
        ),
    ),
    ("a timeframe dropped", check_timeframes, (("    Timeframe.D1,", ""),)),
)


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mutant:
    """Load a copy of the real portal_markets source with each (old, new) applied exactly once."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        name = f"p17_portal_markets_mutant_{next(_serial)}"
        path = tmp_path / f"{name}.py"
        path.write_text(source, encoding="utf-8")
        spec = importlib.util.spec_from_file_location(f"trader_domain.{name}", path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    """The fault must fail the control's own assertion. An exception of the module itself (an
    invariant such as GroupedBook's ValueError) is not caught here: it errors the fault test, so a
    control that only an invariant would stop never counts as one that caught its fault."""
    try:
        check(module)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


@pytest.mark.parametrize("check", CHECKS, ids=[check.__name__ for check in CHECKS])
def test_the_real_module_passes(check: Check) -> None:
    check(portal_markets)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the rig: a loaded copy without a fault is GREEN."""
    copy = mutant()
    assert copy is not portal_markets
    assert copy.funding_countdown is not portal_markets.funding_countdown
    for check in CHECKS:
        check(copy)


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _, check, changes in FAULTS],
    ids=[fault for fault, _, _ in FAULTS],
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert {check for _, check, _ in FAULTS} == set(CHECKS)


def test_every_fault_anchor_occurs_once_in_the_source() -> None:
    """Each fault changes exactly one place of the real source (lesson 46), checked here directly
    as well as inside the loader."""
    for fault, _, changes in FAULTS:
        for old, new in changes:
            assert REAL.count(old) == 1, fault
            assert old != new, fault


# --- funding countdown --------------------------------------------------------------------------


def test_the_countdown_ends_at_t_and_is_unknown_from_then_on() -> None:
    family = ContractFamily.CRYPTO_PERPETUAL
    running = funding_countdown(mark_tick(), family, NOW_MS)
    assert running.status is CountdownStatus.COUNTING
    assert running.reason is None
    for now in (SIXTEEN_UTC_MS, SIXTEEN_UTC_MS + 1):
        reached = funding_countdown(mark_tick(), family, now)
        assert reached.remaining_ms is None
        assert reached.reason is FundingReason.FUNDING_TIME_REACHED
        assert reached.status is CountdownStatus.UNKNOWN


@pytest.mark.parametrize(
    "family",
    [
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.TRADIFI_PERPETUAL,
        ContractFamily.COIN_M_PERPETUAL,
    ],
)
def test_a_zero_t_of_a_perpetual_is_unknown(family: ContractFamily) -> None:
    countdown = funding_countdown(mark_tick(next_funding_ms=0, funding_rate=None), family, NOW_MS)
    assert countdown.remaining_ms is None
    assert countdown.reason is FundingReason.NO_FUNDING_TIME
    assert countdown.status is CountdownStatus.UNKNOWN


@pytest.mark.parametrize(
    "family", [ContractFamily.QUARTERLY_DELIVERY, ContractFamily.COIN_M_DELIVERY]
)
@pytest.mark.parametrize("next_funding_ms", [0, SIXTEEN_UTC_MS])
def test_a_delivery_family_has_no_countdown_whatever_t_says(
    family: ContractFamily, next_funding_ms: int
) -> None:
    countdown = funding_countdown(mark_tick(next_funding_ms=next_funding_ms), family, NOW_MS)
    assert countdown.remaining_ms is None
    assert countdown.reason is FundingReason.DELIVERY_CONTRACT
    assert countdown.status is CountdownStatus.NOT_APPLICABLE


def test_an_unknown_family_has_no_countdown() -> None:
    countdown = funding_countdown(mark_tick(), ContractFamily.UNKNOWN, NOW_MS)
    assert countdown.reason is FundingReason.FAMILY_UNKNOWN
    assert countdown.status is CountdownStatus.UNKNOWN


def test_every_reason_belongs_to_one_status() -> None:
    assert {reason: reason.status for reason in FundingReason} == {
        FundingReason.NO_FUNDING_TIME: CountdownStatus.UNKNOWN,
        FundingReason.FUNDING_TIME_REACHED: CountdownStatus.UNKNOWN,
        FundingReason.FAMILY_UNKNOWN: CountdownStatus.UNKNOWN,
        FundingReason.DELIVERY_CONTRACT: CountdownStatus.NOT_APPLICABLE,
    }


def test_the_countdown_refuses_what_is_not_a_tick_a_family_or_a_time() -> None:
    family = ContractFamily.CRYPTO_PERPETUAL
    not_a_tick: Any = book_top()
    not_a_family: Any = "CRYPTO_PERPETUAL"
    with pytest.raises(TypeError, match="MarkPriceTick"):
        funding_countdown(not_a_tick, family, NOW_MS)
    with pytest.raises(TypeError, match="ContractFamily"):
        funding_countdown(mark_tick(), not_a_family, NOW_MS)
    for now in (-1, True, float(NOW_MS)):
        bad_now: Any = now
        with pytest.raises(ValueError, match="now_ms"):
            funding_countdown(mark_tick(), family, bad_now)


@pytest.mark.parametrize(
    ("remaining_ms", "reason"),
    [
        (None, None),
        (0, None),
        (-1, None),
        (5, FundingReason.NO_FUNDING_TIME),
        (None, "NO_FUNDING_TIME"),
        (True, None),
    ],
)
def test_a_countdown_is_a_positive_time_or_a_closed_reason(remaining_ms: Any, reason: Any) -> None:
    with pytest.raises(ValueError, match="countdown"):
        FundingCountdown(remaining_ms=remaining_ms, reason=reason)


# --- delivery chip ------------------------------------------------------------------------------


def test_the_risk_limit_defaults_are_the_registered_keys() -> None:
    """Lesson 10: the test's window, cooldown and pre-close cutoff, and the module's default
    window, are the registered defaults of the risk limits the chips explain."""
    delivery = RISK_MIN_TIME_TO_DELIVERY_S.default
    cooldown = RISK_NEW_LISTING_COOLDOWN_HOURS.default
    pre_close = RISK_TRADFI_PRE_CLOSE_CUTOFF_S.default
    assert delivery.kind is DefaultKind.VALUE
    assert cooldown.kind is DefaultKind.VALUE
    assert pre_close.kind is DefaultKind.VALUE
    assert delivery.value is not None
    assert cooldown.value is not None
    assert pre_close.value is not None
    assert delivery.value * MS_PER_S == DELIVERY_CHIP_MS == DELIVERY_WINDOW_MS
    assert cooldown.value * HOUR_MS == COOLDOWN_MS
    assert pre_close.value * MS_PER_S == PRE_CLOSE_CUTOFF_MS


def test_the_delivery_window_is_the_same_for_both_delivery_families() -> None:
    assert DELIVERY_CHIP_MS == 48 * HOUR_MS
    window = DELIVERY_WINDOW_MS
    start = QUARTER_DELIVERY_MS - window
    for record in (quarterly(), coin_m_quarterly()):
        assert delivery_chip(record, start, window) == ChipReading(ChipState.HOLDS)
        assert delivery_chip(record, start - 1, window) == ChipReading(ChipState.CLEAR)
        assert delivery_chip(record, QUARTER_DELIVERY_MS + 1, window).state is ChipState.HOLDS


def test_the_delivery_chip_follows_the_limit_it_is_given() -> None:
    record = quarterly()
    start = QUARTER_DELIVERY_MS - TIGHTER_WINDOW_MS
    assert delivery_chip(record, start, TIGHTER_WINDOW_MS).state is ChipState.HOLDS
    assert delivery_chip(record, start, DELIVERY_WINDOW_MS).state is ChipState.CLEAR
    assert delivery_chip(record, QUARTER_DELIVERY_MS - 1, 0).state is ChipState.CLEAR
    assert delivery_chip(record, QUARTER_DELIVERY_MS, 0).state is ChipState.HOLDS


def test_no_perpetual_shows_the_delivery_chip() -> None:
    window = DELIVERY_WINDOW_MS
    assert delivery_chip(gold(delivery_ms=NOW_MS + HOUR_MS), NOW_MS, window).state is (
        ChipState.CLEAR
    )
    perpetual = make_coin_m_record(delivery_ms=NOW_MS + HOUR_MS)
    assert delivery_chip(perpetual, NOW_MS, window).state is ChipState.CLEAR
    assert delivery_chip(make_record(delivery_ms=None), NOW_MS, window).state is ChipState.CLEAR


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(delivering_perpetual(), id="PERPETUAL_DELIVERING"),
        pytest.param(monthly(), id="CURRENT_MONTH"),
        pytest.param(quarterly(underlying_raw="INDEX"), id="a quarterly on an index"),
        pytest.param(quarterly(pair="BTCUSDT_261225"), id="a quarterly that is its own pair"),
    ],
)
def test_an_unknown_family_is_unknown_never_clear(record: ContractRecord) -> None:
    """classify_contract maps these dated rows to no family; whether they deliver is not known,
    so the chip is UNKNOWN (FAMILY_UNKNOWN) one hour before their delivery and far from it."""
    assert record.family is ContractFamily.UNKNOWN
    family_unknown = ChipReading(ChipState.UNKNOWN, ChipReason.FAMILY_UNKNOWN)
    near = record.delivery_ms
    assert near is not None
    for now in (near - HOUR_MS, near - 30 * 24 * HOUR_MS, near):
        assert delivery_chip(record, now, DELIVERY_WINDOW_MS) == family_unknown
    chips = chips_of(record, near - HOUR_MS, same_facts(value=False))
    assert chips.reading(EligibilityChip.DELIVERY_WITHIN_48H) == family_unknown
    assert (EligibilityChip.DELIVERY_WITHIN_48H, ChipReason.FAMILY_UNKNOWN) in chips.unknown
    assert EligibilityChip.DELIVERY_WITHIN_48H not in chips.held


def test_an_undated_delivery_contract_is_unknown() -> None:
    for record in (quarterly(delivery_ms=None), coin_m_record_undated()):
        undated = delivery_chip(record, NOW_MS, DELIVERY_WINDOW_MS)
        assert undated == ChipReading(ChipState.UNKNOWN, ChipReason.NO_DELIVERY_DATE)


def test_the_delivery_chip_refuses_what_is_not_a_record_or_a_time() -> None:
    not_a_record: Any = quarterly().to_record()
    window = DELIVERY_WINDOW_MS
    with pytest.raises(TypeError, match="ContractRecord"):
        delivery_chip(not_a_record, NOW_MS, window)
    for bad in (-1, True, float(NOW_MS)):
        bad_time: Any = bad
        with pytest.raises(ValueError, match="now_ms"):
            delivery_chip(quarterly(), bad_time, window)
        with pytest.raises(ValueError, match="window_ms"):
            delivery_chip(quarterly(), NOW_MS, bad_time)


# --- session closed and listing cooldown --------------------------------------------------------


OPEN_TYPES = (
    SessionType.PRE_MARKET,
    SessionType.REGULAR,
    SessionType.AFTER_MARKET,
    SessionType.OVERNIGHT,
)
"""The session types in which risk_evaluate's session gate admits an entry (pinned to its set
literal below)."""


def test_the_session_gate_is_the_risk_engine_s() -> None:
    admitted = risk_admitted_session_types()
    assert portal_markets._ROUND_THE_CLOCK == risk_evaluate._ROUND_THE_CLOCK
    assert admitted == portal_markets._OPEN_SESSIONS == frozenset(OPEN_TYPES)
    assert set(SessionType) == {*admitted, SessionType.NO_TRADING, SessionType.UNKNOWN}


def chip_of(
    record: ContractRecord,
    sessions: SessionState | TradingSchedule | None,
    cutoff_ms: int = PRE_CLOSE_CUTOFF_MS,
) -> ChipReading:
    """``session_closed`` at ``NOW_MS`` with the registered default pre-close cutoff."""
    return session_closed(record, sessions, NOW_MS, cutoff_ms)


def test_session_closed_comes_from_a_state_or_from_a_schedule() -> None:
    closed = session(SessionType.NO_TRADING)
    assert chip_of(gold(), closed) == ChipReading(ChipState.HOLDS)
    for open_type in OPEN_TYPES:
        assert chip_of(gold(), session(open_type)) == ChipReading(ChipState.CLEAR)
    schedule = TradingSchedule(sessions=(closed,), fetched_utc_ns=1)
    assert chip_of(gold(), schedule).state is ChipState.HOLDS
    regular = session(SessionType.REGULAR, start_ms=NOW_MS + HOUR_MS, end_ms=NOW_MS + 2 * HOUR_MS)
    upcoming = TradingSchedule(sessions=(closed, regular), fetched_utc_ns=1)
    assert chip_of(gold(), upcoming).state is ChipState.HOLDS


def test_a_session_that_closes_by_the_horizon_holds_the_chip() -> None:
    """The risk gate's pre-close rule: REGULAR to exactly ``now + cutoff`` then NO_TRADING holds,
    one millisecond later is clear; so does a NO_TRADING reached after a chain of open sessions,
    and the chips list it as held."""
    assert chip_of(gold(), closing_at(HORIZON_MS)) == ChipReading(ChipState.HOLDS)
    assert chip_of(gold(), closing_at(HORIZON_MS + 1)) == ChipReading(ChipState.CLEAR)
    assert chip_of(gold(), closing_at(NOW_MS + 1)) == ChipReading(ChipState.HOLDS)
    first_end = NOW_MS + 10 * 60_000
    second_end = HORIZON_MS - 1
    chain = TradingSchedule(
        sessions=(
            session(SessionType.REGULAR, end_ms=first_end),
            session(SessionType.AFTER_MARKET, start_ms=first_end, end_ms=second_end),
            session(SessionType.NO_TRADING, start_ms=second_end, end_ms=second_end + HOUR_MS),
        ),
        fetched_utc_ns=1,
    )
    assert chip_of(gold(), chain) == ChipReading(ChipState.HOLDS)
    held = chips_of(gold(), NOW_MS, same_facts(value=False), closing_at(HORIZON_MS))
    assert held.held == (EligibilityChip.SESSION_CLOSED,)


def test_open_sessions_that_reach_beyond_the_horizon_are_clear() -> None:
    """Open sessions, each starting where the one before it ends, that reach beyond the horizon
    keep the chip clear, whatever follows them after the horizon."""
    first_end = NOW_MS + 10 * 60_000
    for after in (SessionType.OVERNIGHT, SessionType.AFTER_MARKET):
        assert chip_of(gold(), closing_at(first_end, after=after)) == ChipReading(ChipState.CLEAR)
    beyond = HORIZON_MS + 1
    chain = TradingSchedule(
        sessions=(
            session(SessionType.REGULAR, end_ms=first_end),
            session(SessionType.AFTER_MARKET, start_ms=first_end, end_ms=beyond),
            session(SessionType.NO_TRADING, start_ms=beyond, end_ms=beyond + HOUR_MS),
            session(SessionType.UNKNOWN, start_ms=beyond + HOUR_MS, end_ms=beyond + 2 * HOUR_MS),
        ),
        fetched_utc_ns=1,
    )
    assert chip_of(gold(), chain) == ChipReading(ChipState.CLEAR)


def test_a_zero_cutoff_reads_the_session_at_now_only() -> None:
    """With no cutoff the horizon is now: a session that outlives now by a millisecond is clear,
    and the same session under a one-millisecond cutoff ends at the horizon with nothing after
    it in the source."""
    state = session(SessionType.REGULAR, end_ms=NOW_MS + 1)
    assert chip_of(gold(), state, 0) == ChipReading(ChipState.CLEAR)
    assert chip_of(gold(), state, 1) == ChipReading(ChipState.UNKNOWN, ChipReason.NO_NEXT_SESSION)


GAP_MS = 60_000
"""A minute between two sessions of a schedule."""


@pytest.mark.parametrize(
    ("sessions", "reason"),
    [
        pytest.param(
            session(SessionType.REGULAR, end_ms=HORIZON_MS),
            ChipReason.NO_NEXT_SESSION,
            id="a state that ends at the horizon",
        ),
        pytest.param(
            TradingSchedule(
                sessions=(
                    session(SessionType.REGULAR, end_ms=HORIZON_MS - GAP_MS),
                    session(SessionType.NO_TRADING, start_ms=HORIZON_MS, end_ms=HORIZON_MS + 1),
                ),
                fetched_utc_ns=1,
            ),
            ChipReason.NO_NEXT_SESSION,
            id="a schedule with a gap before the horizon",
        ),
        pytest.param(
            closing_at(HORIZON_MS, after=SessionType.UNKNOWN),
            ChipReason.SESSION_TYPE_UNKNOWN,
            id="a session of type UNKNOWN before the horizon",
        ),
        pytest.param(
            TradingSchedule(
                sessions=(
                    *closing_at(HORIZON_MS).sessions,
                    session(SessionType.REGULAR, start_ms=HORIZON_MS, end_ms=HORIZON_MS + HOUR_MS),
                ),
                fetched_utc_ns=1,
            ),
            ChipReason.SESSION_AMBIGUOUS,
            id="two sessions after the open one",
        ),
        pytest.param(
            TradingSchedule(
                sessions=(
                    session(SessionType.REGULAR, end_ms=NOW_MS + 2 * HOUR_MS),
                    session(SessionType.NO_TRADING, start_ms=NOW_MS + GAP_MS, end_ms=HORIZON_MS),
                ),
                fetched_utc_ns=1,
            ),
            ChipReason.SESSION_AMBIGUOUS,
            id="a session inside the open one before the horizon",
        ),
    ],
)
def test_a_close_the_source_cannot_tell_is_unknown_never_clear(
    sessions: SessionState | TradingSchedule, reason: ChipReason
) -> None:
    assert chip_of(gold(), sessions) == ChipReading(ChipState.UNKNOWN, reason)


def test_a_session_starting_after_the_horizon_is_not_read() -> None:
    """A session that only starts beyond the horizon inside a long open one does not decide the
    chip: the risk gate does not read it either."""
    schedule = TradingSchedule(
        sessions=(
            session(SessionType.REGULAR, end_ms=NOW_MS + 2 * HOUR_MS),
            session(SessionType.NO_TRADING, start_ms=HORIZON_MS + 1, end_ms=HORIZON_MS + 2),
        ),
        fetched_utc_ns=1,
    )
    assert chip_of(gold(), schedule) == ChipReading(ChipState.CLEAR)


def test_session_closed_refuses_a_bad_cutoff() -> None:
    for bad in (-1, True, float(PRE_CLOSE_CUTOFF_MS)):
        bad_cutoff: Any = bad
        with pytest.raises(ValueError, match="pre_close_cutoff_ms"):
            session_closed(gold(), session(SessionType.REGULAR), NOW_MS, bad_cutoff)


CLOSED = session(SessionType.NO_TRADING)
OTHER_GROUP = session(SessionType.NO_TRADING, group=SessionGroup.EQUITY)
UNTYPED = session(SessionType.UNKNOWN)


@pytest.mark.parametrize(
    ("sessions", "reason"),
    [
        pytest.param(None, ChipReason.NO_SESSION_SOURCE, id="no source"),
        pytest.param(OTHER_GROUP, ChipReason.NO_CURRENT_SESSION, id="a state of another group"),
        pytest.param(
            session(SessionType.NO_TRADING, end_ms=NOW_MS),
            ChipReason.NO_CURRENT_SESSION,
            id="a state that has ended",
        ),
        pytest.param(
            session(SessionType.NO_TRADING, start_ms=NOW_MS + 1),
            ChipReason.NO_CURRENT_SESSION,
            id="a state that has not begun",
        ),
        pytest.param(
            TradingSchedule(sessions=(), fetched_utc_ns=1),
            ChipReason.NO_CURRENT_SESSION,
            id="an empty schedule",
        ),
        pytest.param(
            TradingSchedule(sessions=(OTHER_GROUP,), fetched_utc_ns=1),
            ChipReason.NO_CURRENT_SESSION,
            id="a schedule of another group",
        ),
        pytest.param(
            TradingSchedule(sessions=(CLOSED, CLOSED), fetched_utc_ns=1),
            ChipReason.SESSION_AMBIGUOUS,
            id="an ambiguous schedule",
        ),
        pytest.param(UNTYPED, ChipReason.SESSION_TYPE_UNKNOWN, id="a state of type UNKNOWN"),
        pytest.param(
            TradingSchedule(sessions=(UNTYPED, OTHER_GROUP), fetched_utc_ns=1),
            ChipReason.SESSION_TYPE_UNKNOWN,
            id="a schedule of type UNKNOWN",
        ),
    ],
)
def test_a_session_nobody_can_tell_is_unknown_never_clear(
    sessions: SessionState | TradingSchedule | None, reason: ChipReason
) -> None:
    assert chip_of(gold(), sessions) == ChipReading(ChipState.UNKNOWN, reason)


def test_a_coin_or_an_index_never_shows_session_closed() -> None:
    closed = session(SessionType.NO_TRADING, group=SessionGroup.EQUITY)
    index = make_record(symbol="BTCDOMUSDT", pair="BTCDOMUSDT", underlying_raw="INDEX")
    assert index.family is ContractFamily.CRYPTO_PERPETUAL
    for record in (make_record(), index, quarterly(), delivering_perpetual()):
        assert chip_of(record, closed) == ChipReading(ChipState.CLEAR)
        assert chip_of(record, None) == ChipReading(ChipState.CLEAR)


def test_a_scheduled_underlying_without_a_schedule_key_is_unknown() -> None:
    unknown_underlying = make_record(underlying_raw="SOMETHING_NEW")
    assert unknown_underlying.underlying is UnderlyingKind.UNKNOWN
    for record in (pre_ipo(), unknown_underlying):
        reading = chip_of(record, session(SessionType.REGULAR))
        assert reading == ChipReading(ChipState.UNKNOWN, ChipReason.NO_SCHEDULE_KEY)


def test_session_closed_refuses_another_source() -> None:
    not_a_source: Any = {"group": "COMMODITY", "session_type": "NO_TRADING"}
    with pytest.raises(TypeError, match="SessionState"):
        session_closed(gold(), not_a_source, NOW_MS, PRE_CLOSE_CUTOFF_MS)


def test_the_listing_cooldown_follows_the_onboard_date() -> None:
    future = make_record(onboard_ms=NOW_MS + HOUR_MS)
    assert listing_cooldown(future, NOW_MS, COOLDOWN_MS) == ChipReading(ChipState.HOLDS)
    assert listing_cooldown(make_record(onboard_ms=NOW_MS), NOW_MS, 0).state is ChipState.CLEAR
    bad_cooldown: Any = -1
    with pytest.raises(ValueError, match="cooldown_ms"):
        listing_cooldown(make_record(), NOW_MS, bad_cooldown)


def test_a_record_without_an_onboard_date_is_unknown() -> None:
    reading = listing_cooldown(make_record(onboard_ms=None), NOW_MS, COOLDOWN_MS)
    assert reading == ChipReading(ChipState.UNKNOWN, ChipReason.NO_ONBOARD_DATE)


# --- eligibility chips --------------------------------------------------------------------------


def test_the_seven_chips_are_the_plan_s_in_its_order() -> None:
    assert [chip.value for chip in EligibilityChip] == PLAN_CHIPS


def chips_of(
    record: ContractRecord,
    now_ms: int,
    facts: CallerChipFacts,
    sessions: SessionState | TradingSchedule | None = None,
) -> EligibilityChips:
    """``eligibility_chips`` at the registered default risk limits."""
    return eligibility_chips(
        record,
        now_ms,
        sessions=sessions,
        listing_cooldown_ms=COOLDOWN_MS,
        delivery_window_ms=DELIVERY_WINDOW_MS,
        pre_close_cutoff_ms=PRE_CLOSE_CUTOFF_MS,
        facts=facts,
    )


def test_the_chips_combine_in_their_order() -> None:
    delivering = chips_of(quarterly(), QUARTER_DELIVERY_MS - HOUR_MS, same_facts(value=False))
    assert delivering.held == (EligibilityChip.DELIVERY_WITHIN_48H,)
    assert delivering.unknown == ()
    new_gold = chips_of(
        gold(onboard_ms=NOW_MS - HOUR_MS),
        NOW_MS,
        CallerChipFacts(
            below_volume_floor=True, reduce_only=False, locked_for_you=None, managed_by_brain=True
        ),
        session(SessionType.NO_TRADING),
    )
    assert new_gold.held == (
        EligibilityChip.BELOW_VOLUME_FLOOR,
        EligibilityChip.LISTING_COOLDOWN,
        EligibilityChip.SESSION_CLOSED,
        EligibilityChip.MANAGED_BY_BRAIN,
    )
    assert new_gold.unknown == ((EligibilityChip.LOCKED_FOR_YOU, ChipReason.NOT_SUPPLIED),)
    assert new_gold.reading(EligibilityChip.REDUCE_ONLY) == ChipReading(ChipState.CLEAR)


def test_the_chips_follow_the_delivery_limit_they_are_given() -> None:
    at_72h = QUARTER_DELIVERY_MS - TIGHTER_WINDOW_MS
    tightened = eligibility_chips(
        quarterly(),
        at_72h,
        sessions=None,
        listing_cooldown_ms=COOLDOWN_MS,
        delivery_window_ms=TIGHTER_WINDOW_MS,
        pre_close_cutoff_ms=PRE_CLOSE_CUTOFF_MS,
        facts=same_facts(value=False),
    )
    assert tightened.held == (EligibilityChip.DELIVERY_WITHIN_48H,)
    assert chips_of(quarterly(), at_72h, same_facts(value=False)).held == ()


def test_the_chips_carry_the_window_they_applied_at_72_hours() -> None:
    """The label of DELIVERY_WITHIN_48H is rendered from the window the chips carry: 72 h under a
    tightened limit (the chip holds 72 h before delivery), 48 h under the default; the constant
    DELIVERY_CHIP_MS is only that default."""
    at_72h = QUARTER_DELIVERY_MS - TIGHTER_WINDOW_MS
    tightened = eligibility_chips(
        quarterly(),
        at_72h,
        sessions=None,
        listing_cooldown_ms=COOLDOWN_MS,
        delivery_window_ms=TIGHTER_WINDOW_MS,
        pre_close_cutoff_ms=PRE_CLOSE_CUTOFF_MS,
        facts=same_facts(value=False),
    )
    assert tightened.delivery_window_ms == TIGHTER_WINDOW_MS == 72 * HOUR_MS
    assert tightened.reading(EligibilityChip.DELIVERY_WITHIN_48H) == ChipReading(ChipState.HOLDS)
    default = chips_of(quarterly(), at_72h, same_facts(value=False))
    assert default.delivery_window_ms == DELIVERY_CHIP_MS == 48 * HOUR_MS


def test_the_chips_refuse_a_bad_applied_window() -> None:
    readings = (ChipReading(ChipState.CLEAR),) * len(EligibilityChip)
    for bad in (-1, True, float(DELIVERY_WINDOW_MS), None):
        bad_window: Any = bad
        with pytest.raises(ValueError, match="applied delivery window"):
            EligibilityChips(readings=readings, delivery_window_ms=bad_window)
    assert EligibilityChips(readings=readings, delivery_window_ms=0).delivery_window_ms == 0


def test_the_caller_facts_pass_through_unchanged() -> None:
    every = chips_of(make_record(), NOW_MS, same_facts(value=True))
    assert every.held == (
        EligibilityChip.BELOW_VOLUME_FLOOR,
        EligibilityChip.REDUCE_ONLY,
        EligibilityChip.LOCKED_FOR_YOU,
        EligibilityChip.MANAGED_BY_BRAIN,
    )
    assert every.unknown == ()
    quiet = chips_of(make_record(), NOW_MS, same_facts(value=False))
    assert (quiet.held, quiet.unknown) == ((), ())
    assert all(reading == ChipReading(ChipState.CLEAR) for reading in quiet.readings)


def test_a_fact_no_owner_has_delivered_is_unknown_never_clear() -> None:
    pending = chips_of(make_record(), NOW_MS, same_facts(value=None))
    assert pending.held == ()
    assert pending.unknown == (
        (EligibilityChip.BELOW_VOLUME_FLOOR, ChipReason.NOT_SUPPLIED),
        (EligibilityChip.REDUCE_ONLY, ChipReason.NOT_SUPPLIED),
        (EligibilityChip.LOCKED_FOR_YOU, ChipReason.NOT_SUPPLIED),
        (EligibilityChip.MANAGED_BY_BRAIN, ChipReason.NOT_SUPPLIED),
    )


def test_every_unknown_input_is_held_apart_from_the_held_chips() -> None:
    nothing_known = chips_of(pre_ipo(onboard_ms=None), NOW_MS, same_facts(value=None))
    assert nothing_known.held == ()
    assert [chip for chip, _ in nothing_known.unknown] == [
        EligibilityChip.BELOW_VOLUME_FLOOR,
        EligibilityChip.LISTING_COOLDOWN,
        EligibilityChip.SESSION_CLOSED,
        EligibilityChip.REDUCE_ONLY,
        EligibilityChip.LOCKED_FOR_YOU,
        EligibilityChip.MANAGED_BY_BRAIN,
    ]
    assert nothing_known.reading(EligibilityChip.SESSION_CLOSED) == ChipReading(
        ChipState.UNKNOWN, ChipReason.NO_SCHEDULE_KEY
    )
    assert nothing_known.reading(EligibilityChip.DELIVERY_WITHIN_48H).state is ChipState.CLEAR


def test_caller_facts_are_native_bools_or_none() -> None:
    one: Any = 1
    with pytest.raises(TypeError, match="native bool"):
        CallerChipFacts(
            below_volume_floor=one, reduce_only=False, locked_for_you=None, managed_by_brain=False
        )
    not_facts: Any = {"reduce_only": True}
    with pytest.raises(TypeError, match="CallerChipFacts"):
        eligibility_chips(
            make_record(),
            NOW_MS,
            sessions=None,
            listing_cooldown_ms=0,
            delivery_window_ms=0,
            pre_close_cutoff_ms=0,
            facts=not_facts,
        )


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (ChipState.UNKNOWN, None),
        (ChipState.HOLDS, ChipReason.NOT_SUPPLIED),
        (ChipState.CLEAR, ChipReason.NO_ONBOARD_DATE),
        ("HOLDS", None),
        (ChipState.UNKNOWN, "NOT_SUPPLIED"),
        (None, None),
    ],
)
def test_a_chip_reading_is_a_closed_state_and_an_unknown_has_its_reason(
    state: Any, reason: Any
) -> None:
    with pytest.raises(ValueError, match="chip reading"):
        ChipReading(state, reason)


def test_eligibility_chips_hold_one_reading_per_chip() -> None:
    clear = ChipReading(ChipState.CLEAR)
    six: Any = (clear,) * (len(EligibilityChip) - 1)
    as_list: Any = [clear] * len(EligibilityChip)
    with_text: Any = ("CLEAR",) * len(EligibilityChip)
    for readings in (six, as_list, with_text):
        with pytest.raises(ValueError, match="one ChipReading per EligibilityChip"):
            EligibilityChips(readings=readings, delivery_window_ms=DELIVERY_WINDOW_MS)


# --- spread -------------------------------------------------------------------------------------


def test_the_spread_has_the_definition_of_the_phase_3_book_top() -> None:
    captured_top = book_top()
    expected = captured_top.spread_bps
    assert expected is not None
    figure = spread_bps(top_view(str(captured_top.bid), str(captured_top.ask))).bps
    assert figure is not None
    assert float(figure) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("top", "reason"),
    [
        (top_view("0", "100"), SpreadReason.ZERO_TOP),
        (top_view("99", "100", ask_quantity="0"), SpreadReason.ZERO_TOP),
        (top_view("99", "100", bid_quantity="0"), SpreadReason.ZERO_TOP),
        (top_view("101", "100"), SpreadReason.CROSSED_TOP),
        (top_view("100", "100"), SpreadReason.CROSSED_TOP),
    ],
)
def test_a_zero_or_crossed_top_is_a_reason_never_a_number(
    top: BookTopView, reason: SpreadReason
) -> None:
    refused = spread_bps(top)
    assert refused.bps is None
    assert refused.reason is reason


def test_the_spread_refuses_what_is_not_a_top_view() -> None:
    not_a_view: Any = book_top()
    with pytest.raises(TypeError, match="BookTopView"):
        spread_bps(not_a_view)
    with pytest.raises(ValueError, match="finite"):
        spread_bps(top_view("NaN", "100"))
    float_bid: Any = 99.5
    with pytest.raises(TypeError, match="Decimal"):
        spread_bps(replace(top_view("99", "100"), bid=float_bid))


@pytest.mark.parametrize(
    ("bps", "reason"),
    [
        (None, None),
        (Decimal(0), None),
        (Decimal(-1), None),
        (Decimal("NaN"), None),
        (Decimal(1), SpreadReason.ZERO_TOP),
        (1.5, None),
    ],
)
def test_a_spread_is_a_positive_decimal_or_a_closed_reason(bps: Any, reason: Any) -> None:
    with pytest.raises(ValueError, match="spread"):
        SpreadBps(bps=bps, reason=reason)


# --- grouped book -------------------------------------------------------------------------------


def test_grouping_by_the_tick_keeps_every_level() -> None:
    grouped = group_book(seeded_view(TIGHT_BIDS, TIGHT_ASKS), Decimal("0.1"))
    assert grouped.bids == TIGHT_BIDS
    assert grouped.asks == TIGHT_ASKS
    assert grouped.reason is None
    assert grouped.asks[0][1] == Decimal("0.1")
    assert all(type(value) is Decimal for level in grouped.asks for value in level)


def test_a_coarse_step_sums_exactly() -> None:
    grouped = group_book(seeded_view(WIDE_BIDS, WIDE_ASKS), Decimal(10))
    assert grouped.bids == ladder(("1000", "1"), ("990", "65"), ("980", "165"), ("970", "94"))
    assert grouped.asks == ladder(("1010", "55"), ("1020", "155"), ("1030", "115"))
    assert (grouped.complete_bid, grouped.complete_ask) == (True, True)
    assert MAX_BOOK_LEVELS == 20


def test_a_cut_view_groups_only_what_it_lists() -> None:
    grouped = group_book(seeded_view(TIGHT_BIDS, TIGHT_ASKS, levels=2), Decimal(1))
    assert grouped.bids == ladder(("100", "1.5"))
    assert grouped.asks == ()
    assert (grouped.complete_bid, grouped.complete_ask) == (False, False)


@pytest.mark.parametrize(("bid", "ask"), [("100.5", "100.4"), ("100.4", "100.4")])
def test_a_crossed_or_locked_view_is_refused(bid: str, ask: str) -> None:
    grouped = group_book(crossed_view(bid, ask), Decimal(1))
    assert grouped.reason is BookReason.CROSSED_VIEW
    assert (grouped.bids, grouped.asks) == ((), ())
    assert (grouped.complete_bid, grouped.complete_ask) == (False, False)


@pytest.mark.parametrize(
    ("bids", "step"),
    [
        pytest.param(ladder(("0.00001234", "5")), "0.0001", id="a step above the only bid"),
        pytest.param(
            ladder(("0.0002", "1"), ("0.00015", "2")), "0.0002", id="a step equal to the best bid"
        ),
        pytest.param(ladder(("0.15", "1"), ("0.05", "2")), "0.1", id="a deep bid below one step"),
    ],
)
def test_a_grouping_that_would_list_a_bid_at_price_0_is_refused(
    bids: tuple[Level, ...], step: str
) -> None:
    view = seeded_view(bids, ladder(("0.3", "1")))
    assert view.complete_bid
    grouped = group_book(view, Decimal(step))
    assert grouped.reason is BookReason.STEP_ABOVE_BID
    assert (grouped.bids, grouped.asks) == ((), ())
    assert (grouped.complete_bid, grouped.complete_ask) == (False, False)


def test_a_bid_below_one_step_that_is_not_listed_refuses_nothing() -> None:
    """The level count or the frontier leaves the 0 bucket out, so it is never listed and the
    grouping stands, its side not complete."""
    many = tuple((Decimal(21 - offset), Decimal(1)) for offset in range(20))
    deep = seeded_view((*many, (Decimal("0.5"), Decimal(7))), ladder(("22", "1")))
    cut = group_book(deep, Decimal(1))
    assert cut.reason is None
    assert len(cut.bids) == MAX_BOOK_LEVELS
    assert cut.bids[-1] == (Decimal(2), Decimal(1))
    assert cut.complete_bid is False
    framed = seeded_view(
        ladder(("0.15", "1"), ("0.05", "2")), ladder(("0.2", "1"), ("0.3", "1")), limit=2
    )
    assert framed.bid_frontier == Decimal("0.05")
    beyond = group_book(framed, Decimal("0.1"))
    assert beyond.reason is None
    assert beyond.bids == ladder(("0.1", "1"))
    assert beyond.complete_bid is False


@pytest.mark.parametrize(
    ("step", "levels", "error", "match"),
    [
        (Decimal(0), 20, ValueError, "step"),
        (Decimal(-1), 20, ValueError, "step"),
        (Decimal("Infinity"), 20, ValueError, "step"),
        (1, 20, TypeError, "step"),
        (Decimal(1), 0, ValueError, "levels"),
        (Decimal(1), 21, ValueError, "levels"),
        (Decimal(1), True, ValueError, "levels"),
    ],
)
def test_grouping_refuses_a_bad_step_or_level_count(
    step: Any, levels: Any, error: type[Exception], match: str
) -> None:
    view = seeded_view(TIGHT_BIDS, TIGHT_ASKS)
    with pytest.raises(error, match=match):
        group_book(view, step, levels)


def test_grouping_refuses_a_malformed_view() -> None:
    view = seeded_view(TIGHT_BIDS, TIGHT_ASKS)
    not_a_view: Any = TIGHT_BIDS
    with pytest.raises(TypeError, match="BookView"):
        group_book(not_a_view, Decimal(1))
    with pytest.raises(ValueError, match="disagree"):
        group_book(replace(view, complete_bid=False), Decimal(1))
    with pytest.raises(ValueError, match="best first"):
        group_book(replace(view, asks=tuple(reversed(TIGHT_ASKS))), Decimal(1))
    with pytest.raises(ValueError, match="positive"):
        group_book(replace(view, bids=ladder(("100.1", "0"))), Decimal(1))


def test_a_grouped_book_never_holds_a_crossed_top_or_too_many_levels() -> None:
    one = ladder(("100", "1"))
    with pytest.raises(ValueError, match="crossed or locked"):
        GroupedBook(step=Decimal(1), bids=one, asks=one, complete_bid=True, complete_ask=True)
    with pytest.raises(ValueError, match="at most 20"):
        GroupedBook(
            step=Decimal(1), bids=WIDE_BIDS, asks=(), complete_bid=False, complete_ask=False
        )
    with pytest.raises(ValueError, match="nothing"):
        GroupedBook(
            step=Decimal(1),
            bids=one,
            asks=(),
            complete_bid=False,
            complete_ask=False,
            reason=BookReason.CROSSED_VIEW,
        )


def test_the_chart_timeframes_are_exactly_the_candle_timeframes() -> None:
    assert tuple(Timeframe) == CHART_TIMEFRAMES
    assert len(CHART_TIMEFRAMES) == 8
