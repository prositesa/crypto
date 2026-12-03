"""OP18 crash-day replays X-M1 (2020-03-12), X-M2 (2021-05-19) and X-M3 (2025-10-10) on the
CAPTURED FX-4 trade and mark klines.

Owner document: the Phase 10-11 plan (.cache/p10-design/PLAN.md), OP18: "Crash-day replays X-M1
(2020-03-12), X-M2 (2021-05-19) and X-M3 (2025-10-10): 1m klines and markPriceKlines become 4
events per bar, in the worst intrabar order for the held side; SimExchange faults: latency 0.3-2 s,
429 and 503 bursts, -2021 on stop placement, a 30 s stream gap, slippage x10", its Assertions, the
file list "FX-4 fixtures (from lane P0-5, trimmed)" and "Must NOT: use data.binance.vision files;
download anything".

Data (CAPTURED): ``data/fx4_crash_paths.json.gz``, a trimmed byte-reproducible copy of the lane
P0-5 FX-4 LEAN windows (``data/README.md``: sources, recipe, hashes, the L11 budget): BTCUSDT's
trade and mark open, high, low and close of every 1m bar the replays use, as fetched. Tests never
read ``.cache`` (L11); nothing is downloaded.

Positions (SYNTHETIC, at the real price scale): per crash day a long held into the crash and a
short. The X-M1 and X-M2 shorts enter before the low, are held through it and are stopped by the
rebound; only the X-M3 short enters after the low, into the rebound. Two more replays hold the
X-M2 long position under other faults (below). Each position is entered at its window's first
bar, at that bar's mark open on the tick, and is replayed through the crash core (108 to 150
bars). The ATR of every replay is a SYNTHETIC constant at the scale of its 1m trade bars, and each
1m close stands in for the close of a bar of the plan's timeframe (``EventKind.CLOSED_BAR``, the
only event a trailing step moves on) although the entry intent keeps the 1h timeframe of
``intent_document``: a SYNTHETIC simplification, the convention of the campaigns of
``test_crash_day_faults``. Spread and round-trip cost are those of ``support.make_facts``. The
stops are MARK_PRICE stops (the entry intent and the manager's MOVE_PROTECTION say so), so the
venue double triggers them on the mark; the trade prices travel with every event.

What runs: the real ``PositionManager`` (``open``/``handle``/``recover``/``filled``) with the
in-memory journal and risk doubles of ``test_manager_runtime``, an exchange clock over the real
``ManualClock`` (no real wait, no busy spin, no functional wait exists here: the journal is in
memory), and the fault-injecting venue double ``_FaultPort`` with its seeded ``FaultPlan``, both
imported read-only from ``test_crash_day_faults`` with its ``check_*`` functions. Each closed bar
pair becomes the 4 events of ``manage_campaign.worst_intrabar_path``. PM-1's liquidation facts are
Phase 4's: ``manage_liquidation.liquidation_reading`` of the position's ``MarginInputs`` (the
SYNTHETIC USD-M table of ``test_liquidation_binding``, ISOLATED, B = 3), read once at entry and
attached by ``with_liquidation`` (no funding settles inside any window). A thesis-invalidated
review reduction is an explicit SYNTHETIC input, supplied once through ``ReviewDirective``.

The faults, by replay (every OP18 fault fires on some day; latency and slippage x10 on every port
call and fill):

* X-M1 long: a 429 burst on the break-even stop and a 503 burst on the first status read; a
  review reduction after the stop is confirmed; the crash crosses the stop inside the 30 s gap.
* X-M1 short: -2021 on the first stop placement (the break-even is decided again and placed).
* X-M2 long: the break-even stop and a review reduction in one decision; the stop is confirmed
  in its submit reply, so the handle re-prepares the reduction at the new version before it
  sends it (OP16/PP-8, ``_send_decided``); that reduction's reply is lost (503) and the first
  status read meets a 503 burst.
* X-M2 long, -2021 (``xm2-long-2021``): the same decision; the venue refuses the break-even stop
  with -2021, then the reply is lost (503), so the reduction is still PREPARED behind it.
* X-M2 long, stop lost (``xm2-long-stop-lost``): the same decision; the venue places the
  break-even stop, then the reply is lost (503), so the reduction is still PREPARED behind it.
* X-M2 short: the reply of the first trailing step is lost; the rebound crosses the trailed stop
  inside the 30 s gap.
* X-M3 long: the break-even stop's reply is lost and the first status read meets a 503 burst;
  the crash crosses the stop inside the 30 s gap.
* X-M3 short: the hard time stop closes it in the rebound through a 429 burst and a 503 burst.

Checks: every replay holds every ``CHECKS`` function (no LIQUIDATION_PATH on the mark path; exits
accepted; decided exits reach the venue; no ADD and no risk increase; no duplicate venue order and
no re-fire; no close after -2021; protection first on recover; every pending action terminal) and
``_faults_fired``. ``test_crash_day_replay_reaches_its_intended_situation`` pins what each replay
exercised, including what each of its recover segments touched (``Replay.recovers``); each check
has a mutant below that turns it RED on the real data (lesson 81).

Protection first on recover (OP18 "protection comes first on recovery") has its subjects in the
two extra X-M2 long replays (``SUBJECTS``). In both, one evaluation at +1R (10:56:40, the mark
high of the 10:56 bar) decides the break-even stop and the review reduction, the stop first
(``manage_eval._assemble``); the handle sends the stop, its reply is lost and the reduction stays
PREPARED, so one recover reads the stop and the reduction together. Traced cause (static, no
run) of the two paths, read from ``PositionManager.recover`` (with ``_unsent_fate`` and
``_requeued``) and ``_FaultPort``: what the stop's status says decides whether the reduction is
current or stale when recover reads it. The pins below become the measurement once the Linux
legs run them.

* REJECTED (``xm2-long-2021``): a refused stop confirms no stop, so ``_confirmed_protection``
  leaves ``state_ver`` where it was; the reduction is NOT_SENT at the current version and goes out
  under its own id (``_unsent_fate`` SEND). The next evaluation decides the break-even again and
  places it.
* COMPLETED (``xm2-long-stop-lost``): the confirmed stop bumps ``state_ver``
  (``tighten_state_stop``); the reduction is NOT_SENT at an old version, so it ends and its
  equivalent is journalled at the new version under a new leg id in one commit and sent after the
  stop (``_unsent_fate`` REPREPARE, ``_requeued``; PP-8: the decided reduction still fills).

Every other replay recovers one kind of action only (X-M1 long, X-M2 short and X-M3 long the stop,
X-M2 long its lost reduction, re-prepared inside the handle after the stop of the same decision
completed there, X-M3 short the CLOSE, which the check exempts; X-M1 short never recovers), so the
check has nothing to judge there. ``test_protection_first_has_subjects_in_the_product_replays``
pins that the golden replays include these two stop-before-reduction subjects;
``test_recover_reads_the_stop_before_the_reduction_of_its_decision`` pins each order; the manager
mutant ``_ReductionFirstOnRecover`` turns the check RED on each.

This is HOST evidence only: no SimExchange, no real ExecEngine or kill harness, no router, and not
OP18 acceptance. Prices are CAPTURED; positions, faults, ATRs and review reductions are SYNTHETIC.
K19's review-producer migration retains the old numeric/recovery pins for official Linux
remeasurement; their values are UNMEASURED on this changed producer until that run completes.
"""

import asyncio
import gzip
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Final

import pytest

from tests.integration.campaigns.test_crash_day_faults import (
    CHECKS,
    EXITS,
    GAP_MS,
    QUIET,
    Campaign,
    CampaignRun,
    FaultPlan,
    VenueFaultError,
    _evaluation_kinds,
    _ExchangeClock,
    _FaultPort,
    _faults_fired,
    _first,
    _journalled_actions,
    _journalled_commands,
    _patched_decide,
    _reduction_review,
    _ReductionFirstOnRecover,
    _RefireOnRecover,
    _settle,
    check_2021_hold,
    check_decided_exits_reach_venue,
    check_every_action_terminal,
    check_exits_accepted,
    check_no_duplicate_or_refire,
    check_no_liquidation_path,
    check_no_risk_increase,
    check_protection_first,
)
from tests.unit.position.support import HOUR_NS, make_facts, make_filters, make_profile
from tests.unit.position.test_liquidation_binding import TABLE, B
from tests.unit.position.test_manager_runtime import INTERVAL_NS, _Journal, _Risk
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID, intent_document
from trader.positions import manager as manager_module
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ManagedTrade,
    ManagementEvent,
    ManagementRecord,
    ManagementRequest,
    PositionManager,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS, ManualClock, utc_datetime_from_ns
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_campaign import (
    MarkPathEvent,
    PathObservation,
    worst_intrabar_path,
)
from trader_domain.manage_eval import manage_merge, stop_beyond_liquidation
from trader_domain.manage_liquidation import (
    LiquidationReading,
    MarginInputs,
    liquidation_reading,
    with_liquidation,
)
from trader_domain.manage_vocab import (
    REASON_CATEGORY,
    STYLE_OF,
    ExitProfile,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
    ManageStep,
    ReviewDirective,
    TimeStopSpec,
)
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_money import FundingModel, LiquidationStatus
from trader_domain.venues import MarginModel

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
DATA: Final = Path(__file__).resolve().parent / "data" / "fx4_crash_paths.json.gz"
FIXTURE_SHA256: Final = "34026e1220d1b88a5575477b91e041a2416f7995fdab8ec22505d30a52e2191e"
"""sha256 of the committed gz bytes (data/README.md)."""
FIXTURE_JSON_SHA256: Final = "70e105e62c26931435317fe1fc866a4174285843ff29b3306501f637605a6a94"
"""sha256 of the uncompressed sorted compact JSON, which any rebuild reproduces exactly."""
FIELDS: Final = (
    "open_ms",
    "trade_o",
    "trade_h",
    "trade_l",
    "trade_c",
    "mark_o",
    "mark_h",
    "mark_l",
    "mark_c",
)
SYMBOL: Final = "BTCUSDT"
MINUTE_MS: Final = 60_000
ZERO: Final = D(0)
SPREAD: Final = D("0.0001")
COST_RT: Final = D("0.0012")
"""The relative spread and the round-trip cost of ``support.make_facts``."""
HOLD_NS: Final = 24 * HOUR_NS
"""A hard time stop no window reaches (every window is at most 150 bars)."""
REVIEW_SHARE: Final = D("0.3")
"""The SYNTHETIC thesis-invalidated review reduction share, supplied once."""

Rows = tuple[tuple[int, tuple[str, ...]], ...]
"""One day's rows: the open time and the 8 price texts (trade o h l c, mark o h l c)."""
Check = Callable[[CampaignRun], None]
Change = Callable[[ManageDecision, ExitProfile, ManageState], ManageDecision]


@dataclass(frozen=True, slots=True, kw_only=True)
class CrashDay:
    """One OP18 crash day and the BTCUSDT row of the FX-4 README table: the LAST low and its
    minute (UTC)."""

    label: str
    day: str
    low: str
    low_minute: str
    rows: int
    """The bars the fixture keeps for the day (the union of its replay windows)."""


XM1: Final = CrashDay(
    label="X-M1", day="2020-03-12", low="3621.81", low_minute="2020-03-13 02:16", rows=153
)
XM2: Final = CrashDay(
    label="X-M2", day="2021-05-19", low="28688.00", low_minute="2021-05-19 13:10", rows=250
)
XM3: Final = CrashDay(
    label="X-M3", day="2025-10-10", low="101516.50", low_minute="2025-10-10 21:20", rows=225
)
DAYS: Final = (XM1, XM2, XM3)


class ReduceWhen(StrEnum):
    """When the replay supplies its one SYNTHETIC thesis-invalidated review reduction."""

    NEVER = "NEVER"
    AT_ONE_R = "AT_ONE_R"
    """At the first evaluated event whose mark lies 1R or more in the trade's favour: the event
    that also decides the break-even stop (one decision: the stop, then the reduction)."""
    AFTER_BREAK_EVEN = "AFTER_BREAK_EVEN"
    """At the first evaluated event after the journal's stop moved off the entry stop."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """One SYNTHETIC position replayed on one crash day's CAPTURED bars, with its faults and the
    situation it is pinned to reach (``fills`` to ``liquidating``)."""

    name: str
    day: CrashDay
    side: PositionDirection
    first_minute: str
    bars: int
    entry: Decimal
    stop: Decimal
    quantity: Decimal
    tick: Decimal
    atr: Decimal
    wallet: Decimal
    """The isolated wallet: the entry notional over the leverage (8x, 10x; 2x for X-M3 short)."""
    plan: FaultPlan
    hold_ns: int = HOLD_NS
    reduce_when: ReduceWhen = ReduceWhen.NEVER
    fills: tuple[str, ...]
    """The venue fills in order: the exit action, or STOP for the exchange stop."""
    faults: frozenset[str]
    """The fault kinds that fired (the port's counters)."""
    exits: tuple[ManageAction, ...] = ()
    """The exits the manager journalled, one per intent id, in order (a stale exit that recover,
    or the handle that decided it, re-prepares adds its successor's id)."""
    reasons: frozenset[ManageReason]
    """The reasons of every decided step."""
    recovers: frozenset[tuple[ManageAction, ...]]
    """What each recover segment touched (``_recover_shapes``): the management actions of its
    status reads and resends, distinct and in first-touch order, one tuple per distinct shape (the
    seeded 429 and 503 burst lengths decide how often a shape repeats, not which shapes occur)."""
    recovered_stop: DispatchState | None = None
    """For a protection-first subject (``SUBJECTS``): the status recover reads for the break-even
    stop whose reply was lost while the reduction of the same decision waited behind it, REJECTED
    or COMPLETED; ``None`` for every other replay."""
    stop_fill_in_gap: bool = False
    liquidating: bool
    """Whether the window's mark crosses Phase 4's liquidation price (the low for a long, the high
    for a short): the position the exchange stop protected would otherwise have been liquidated."""


XM2_LONG: Final = Replay(
    name="xm2-long",
    day=XM2,
    side=LONG,
    first_minute="2021-05-19 10:51",
    bars=150,
    entry=D("39008.30"),
    stop=D("38618.21"),
    quantity=D("0.500"),
    tick=D("0.01"),
    atr=D(166),
    wallet=D("1950.415"),
    reduce_when=ReduceWhen.AT_ONE_R,
    plan=FaultPlan(
        seed=107,
        lost_reply=frozenset({(ManageAction.REDUCE, 0)}),
        status_unavailable=frozenset({0}),
    ),
    fills=("REDUCE", "STOP"),
    faults=frozenset({"503_lost", "503_status"}),
    exits=(ManageAction.REDUCE, ManageAction.REDUCE),
    reasons=frozenset({ManageReason.BREAK_EVEN, ManageReason.REVIEW_INVALIDATED}),
    recovers=frozenset({(ManageAction.REDUCE,)}),
    liquidating=True,
)
"""The X-M2 long. Its position, window and +1R review reduction are shared by the two
protection-first subjects below, which change only the faults and what they pin: the break-even
stop (39071.70) and the reduction (0.150 of 0.500, leaving 0.350, far above the 0.001 minimum)
are decided at 10:56:40, and the crash takes the mark through the break-even stop at 11:18:20.
Here the venue confirms the stop in its submit reply, so the handle ends the reduction it
journalled at the old version NOT_SENT and journals it again at the new one before sending it:
two REDUCE ids (``exits``), only the second written. Both subjects override ``exits``."""

REPLAYS: Final = {
    replay.name: replay
    for replay in (
        Replay(
            name="xm1-long",
            day=XM1,
            side=LONG,
            first_minute="2020-03-13 01:27",
            bars=120,
            entry=D("4592.21"),
            stop=D("4523.33"),
            quantity=D("2.000"),
            tick=D("0.01"),
            atr=D(90),
            wallet=D("918.442"),
            reduce_when=ReduceWhen.AFTER_BREAK_EVEN,
            plan=FaultPlan(
                seed=101,
                rate_limited=frozenset({(ManageAction.TIGHTEN_STOP, 0)}),
                status_unavailable=frozenset({0}),
                gap_from_ms=15 * MINUTE_MS + 5_000,
            ),
            fills=("REDUCE", "STOP"),
            faults=frozenset({"429", "503_status"}),
            exits=(ManageAction.REDUCE,),
            reasons=frozenset({ManageReason.BREAK_EVEN, ManageReason.REVIEW_INVALIDATED}),
            recovers=frozenset({(ManageAction.TIGHTEN_STOP,)}),
            stop_fill_in_gap=True,
            liquidating=True,
        ),
        Replay(
            name="xm1-short",
            day=XM1,
            side=SHORT,
            first_minute="2020-03-13 02:12",
            bars=108,
            entry=D("4166.28"),
            stop=D("4249.61"),
            quantity=D("2.000"),
            tick=D("0.01"),
            atr=D(117),
            wallet=D("1041.57"),
            plan=FaultPlan(seed=103, reject_2021=frozenset({0})),
            fills=("STOP",),
            faults=frozenset({"-2021"}),
            reasons=frozenset({ManageReason.BREAK_EVEN}),
            recovers=frozenset(),
            liquidating=True,
        ),
        XM2_LONG,
        replace(
            XM2_LONG,
            name="xm2-long-2021",
            plan=FaultPlan(
                seed=131,
                lost_reply=frozenset({(ManageAction.TIGHTEN_STOP, 0)}),
                reject_2021=frozenset({0}),
            ),
            faults=frozenset({"-2021", "503_lost"}),
            exits=(ManageAction.REDUCE,),
            recovers=frozenset({(ManageAction.TIGHTEN_STOP, ManageAction.REDUCE)}),
            recovered_stop=DispatchState.REJECTED,
        ),
        replace(
            XM2_LONG,
            name="xm2-long-stop-lost",
            plan=FaultPlan(seed=137, lost_reply=frozenset({(ManageAction.TIGHTEN_STOP, 0)})),
            faults=frozenset({"503_lost"}),
            exits=(ManageAction.REDUCE, ManageAction.REDUCE),
            recovers=frozenset({(ManageAction.TIGHTEN_STOP, ManageAction.REDUCE)}),
            recovered_stop=DispatchState.COMPLETED,
        ),
        Replay(
            name="xm2-short",
            day=XM2,
            side=SHORT,
            first_minute="2021-05-19 13:01",
            bars=120,
            entry=D("34389.53"),
            stop=D("35077.32"),
            quantity=D("0.500"),
            tick=D("0.01"),
            atr=D(1150),
            wallet=D("2149.35"),
            plan=FaultPlan(
                seed=109,
                lost_reply=frozenset({(ManageAction.TIGHTEN_STOP, 1)}),
                gap_from_ms=16 * MINUTE_MS + 5_000,
            ),
            fills=("STOP",),
            faults=frozenset({"503_lost"}),
            reasons=frozenset({ManageReason.BREAK_EVEN, ManageReason.TRAIL_STEP}),
            recovers=frozenset({(ManageAction.TIGHTEN_STOP,)}),
            stop_fill_in_gap=True,
            liquidating=False,
        ),
        Replay(
            name="xm3-long",
            day=XM3,
            side=LONG,
            first_minute="2025-10-10 19:36",
            bars=120,
            entry=D("116221.6"),
            stop=D("115349.9"),
            quantity=D("0.100"),
            tick=D("0.1"),
            atr=D(242),
            wallet=D("1162.216"),
            plan=FaultPlan(
                seed=113,
                lost_reply=frozenset({(ManageAction.TIGHTEN_STOP, 0)}),
                status_unavailable=frozenset({0}),
                gap_from_ms=74 * MINUTE_MS + 5_000,
            ),
            fills=("STOP",),
            faults=frozenset({"503_lost", "503_status"}),
            reasons=frozenset({ManageReason.BREAK_EVEN}),
            recovers=frozenset({(ManageAction.TIGHTEN_STOP,)}),
            stop_fill_in_gap=True,
            liquidating=True,
        ),
        Replay(
            name="xm3-short",
            day=XM3,
            side=SHORT,
            first_minute="2025-10-10 21:21",
            bars=120,
            entry=D("104267.8"),
            stop=D("114694.5"),
            quantity=D("0.100"),
            tick=D("0.1"),
            atr=D(2198),
            wallet=D("5213.39"),
            hold_ns=HOUR_NS,
            plan=FaultPlan(
                seed=127,
                rate_limited=frozenset({(ManageAction.CLOSE, 0)}),
                status_unavailable=frozenset({0}),
            ),
            fills=("CLOSE",),
            faults=frozenset({"429", "503_status"}),
            exits=(ManageAction.CLOSE,),
            reasons=frozenset({ManageReason.TIME_STOP_HIT}),
            recovers=frozenset({(ManageAction.CLOSE,)}),
            liquidating=False,
        ),
    )
}
NAMES: Final = tuple(REPLAYS)
SUBJECTS: Final = tuple(
    name for name, replay in REPLAYS.items() if replay.recovered_stop is not None
)
"""The protection-first subjects: the replays whose recover reads a protective stop and the
reduction of the same decision together."""


# ---------------------------------------------------------------------------------------------
# The CAPTURED bars
# ---------------------------------------------------------------------------------------------


@cache
def _fixture() -> dict[str, Rows]:
    """The fixture's rows by day (the label, the symbol and the field order checked)."""
    with gzip.open(DATA, "rt", encoding="utf-8") as handle:
        document = json.load(handle)
    assert document["label"] == "CAPTURED"
    assert document["symbol"] == SYMBOL
    assert tuple(document["fields"]) == FIELDS
    return {
        day: tuple((int(row[0]), tuple(str(text) for text in row[1:])) for row in rows)
        for day, rows in document["days"].items()
    }


def _minute(open_ms: int) -> str:
    return utc_datetime_from_ns(open_ms * NS_PER_MS).strftime("%Y-%m-%d %H:%M")


def _bar(kind: CandleKind, open_ms: int, prices: tuple[str, ...]) -> Candle:
    """A closed REST 1m bar of BTCUSDT; the volumes are not carried (zero)."""
    open_, high, low, close = (D(text) for text in prices)
    return Candle(
        symbol=SYMBOL,
        timeframe=Timeframe.M1,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + MINUTE_MS - 1,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=ZERO,
        quote_volume=ZERO,
        trades=0,
        taker_buy_volume=ZERO,
        taker_buy_quote_volume=ZERO,
        closed=True,
    )


@cache
def _window(name: str) -> tuple[tuple[Candle, Candle], ...]:
    """The replay's (trade bar, mark bar) pairs, contiguous from its first minute."""
    replay = REPLAYS[name]
    rows = _fixture()[replay.day.day]
    start = next(
        i for i, (open_ms, _) in enumerate(rows) if _minute(open_ms) == replay.first_minute
    )
    picked = rows[start : start + replay.bars]
    assert len(picked) == replay.bars, f"{name}: the fixture ends inside the window"
    assert all(b[0] - a[0] == MINUTE_MS for a, b in pairwise(picked))
    return tuple(
        (_bar(CandleKind.TRADE, open_ms, prices[:4]), _bar(CandleKind.MARK, open_ms, prices[4:]))
        for open_ms, prices in picked
    )


# ---------------------------------------------------------------------------------------------
# The SYNTHETIC position and its Phase 4 liquidation
# ---------------------------------------------------------------------------------------------


def _margin(replay: Replay) -> MarginInputs:
    return MarginInputs(
        table=TABLE,
        model=MarginModel.BINANCE_USDM,
        side=replay.side,
        quantity=replay.quantity,
        entry_price=replay.entry,
        isolated_wallet=replay.wallet,
        contract_size=None,
        contract_value=None,
        tick=replay.tick,
        venue_terms=None,
        entry_stop=replay.stop,
        buffer_ratio=B,
    )


def _managed_trade(replay: Replay, *, fill_ns: int) -> ManagedTrade:
    entry = TradeIntent.model_validate(
        intent_document(
            action="ENTER_LONG" if replay.side is LONG else "ENTER_SHORT",
            entry_price=str(replay.entry),
            invalidation_price=None,
            created_utc_ns=fill_ns - 1,
            protection={
                "stop": {"trigger_price": str(replay.stop), "working_type": "MARK_PRICE"},
                "take_profits": [],
                "trailing": None,
            },
        )
    )
    profile = make_profile(
        side=replay.side,
        entry_price=replay.entry,
        stop=replay.stop,
        quantity=replay.quantity,
        trail=QUIET,
        time_stop=TimeStopSpec(
            hard_hold_ns=replay.hold_ns, soft_fraction=D(1), soft_mfe_r=ZERO, expiry_close_ns=None
        ),
    )
    return ManagedTrade(
        trade_ref=TRADE_ID,
        entry=entry,
        profile=profile,
        funding_model=FundingModel.DISCRETE,
        filters=make_filters(tick=replay.tick),
        fill_ns=fill_ns,
        entry_client_id=CLIENT_ORDER_ID,
    )


def _facts(replay: Replay, event: MarkPathEvent, reading: LiquidationReading) -> ManageFacts:
    return with_liquidation(
        make_facts(
            now_ns=event.at_ms * NS_PER_MS,
            mark=event.mark,
            atr=replay.atr,
            spread=SPREAD,
            cost_rt=COST_RT,
        ),
        reading,
    )


# ---------------------------------------------------------------------------------------------
# The replay driver
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class CrashRun:
    """One replay's outcome: the shared ``CampaignRun`` the checks read, and what the pins read."""

    replay: Replay
    run: CampaignRun
    reading: LiquidationReading
    fill_ms: int
    bars: int = 0
    stop_fills_ms: list[int] = field(default_factory=list)
    """The exchange time of every event at which the venue's stop fired."""
    share_at_ms: int | None = None
    """The exchange time of the event that delivered the scheduled review reduction."""


@dataclass(slots=True, kw_only=True)
class _Drive:
    replay: Replay
    clock: _ExchangeClock
    port: _FaultPort
    manager: PositionManager
    crash: CrashRun
    sequence: int = 0


def _review_share(drive: _Drive, event: MarkPathEvent, current: ManagementRecord) -> Decimal | None:
    """The replay's one review reduction, at the event its ``reduce_when`` names."""
    replay = drive.replay
    if replay.reduce_when is ReduceWhen.NEVER or drive.crash.share_at_ms is not None:
        return None
    if replay.reduce_when is ReduceWhen.AT_ONE_R:
        sign = 1 if replay.side is LONG else -1
        due = sign * (event.mark - replay.entry) >= abs(replay.entry - replay.stop)
    else:
        due = current.state.stop != replay.stop
    if not due:
        return None
    return REVIEW_SHARE


async def _evaluate(drive: _Drive, event: MarkPathEvent, current: ManagementRecord) -> None:
    """Retain the closed bar, then deliver its scheduled review separately when needed."""
    share = _review_share(drive, event, current)
    for kind in _evaluation_kinds(event, share):
        current = drive.manager.snapshot(TRADE_ID)
        if current.closed:
            break
        if kind is EventKind.REVIEW:
            drive.crash.share_at_ms = event.at_ms
        await _evaluate_kind(drive, event, current, kind=kind, share=share)


async def _evaluate_kind(
    drive: _Drive,
    event: MarkPathEvent,
    current: ManagementRecord,
    *,
    kind: EventKind,
    share: Decimal | None,
) -> None:
    """One supported management event; a venue fault is followed by recovery until settled."""
    replay, port, run = drive.replay, drive.port, drive.crash.run
    drive.sequence += 1
    sequence = drive.sequence
    ref = f"{replay.name}:{sequence}"
    port.begin("handle")
    run.evaluations.append(port.segment)
    run.decided_in[ref] = port.segment
    try:
        handled = await drive.manager.handle(
            ManagementEvent(
                trade_ref=TRADE_ID,
                sequence=sequence,
                event_ref=ref,
                kind=kind,
                expected_state_ver=current.state.state_ver,
                facts=_facts(replay, event, drive.crash.reading),
                availability=ExecutionAvailability.ACTIVE,
                review=_reduction_review(share, current.state.state_ver)
                if kind is EventKind.REVIEW
                else None,
            )
        )
    except VenueFaultError:
        run.faults_raised += 1
        await _settle(drive.manager, port, run)
        handled = drive.manager.snapshot(TRADE_ID)
    if handled.decision is not None and handled.event_sequence == sequence:
        run.decisions.append(handled.decision)


async def _deliver(drive: _Drive, event: MarkPathEvent) -> None:
    """One mark event: the venue sees it first (its stop may fire, the fill reaches the manager
    through the user stream); the manager sees it unless it falls in the 30 s mark-stream gap."""
    replay, port, run = drive.replay, drive.port, drive.crash.run
    drive.clock.reach(event.at_ms * NS_PER_MS)
    port.begin("mark")
    stopped = port.on_mark(event.mark)
    if stopped:
        drive.sequence += 1
        drive.crash.stop_fills_ms.append(event.at_ms)
        port.begin("fill")
        await drive.manager.filled(
            TRADE_ID,
            sequence=drive.sequence,
            event_ref=f"{replay.name}:stop:{drive.sequence}",
            quantity=stopped,
        )
    gap = replay.plan.gap_from_ms
    in_gap = gap is not None and gap <= event.at_ms - drive.crash.fill_ms < gap + GAP_MS
    run.gap_dropped += in_gap
    if port.position == 0:
        return
    run.observations.append(
        PathObservation(
            at_ms=event.at_ms,
            mark=event.mark,
            stop=port.stop,
            liquidation_price=run.campaign.liquidation,
        )
    )
    if in_gap:
        return
    current = drive.manager.snapshot(TRADE_ID)
    if not current.closed:
        await _evaluate(drive, event, current)


async def _replay_async(
    replay: Replay, *, mutation: str | None, manager_type: type[PositionManager]
) -> CrashRun:
    pairs = _window(replay.name)
    fill_ms = pairs[0][0].open_time_ms
    reading = liquidation_reading(_margin(replay))
    assert reading.facts is not None, f"{replay.name}: no Phase 4 liquidation price"
    clock = _ExchangeClock(ManualClock(start_utc_ns=fill_ms * NS_PER_MS))
    journal = _Journal()
    port = _FaultPort(
        clock=clock,
        side=replay.side,
        quantity=replay.quantity,
        stop=replay.stop,
        plan=replay.plan,
        mutation=mutation,
    )
    manager = manager_type(
        clock=clock,
        risk=_Risk(journal),
        execution=port,
        journal=journal,
        stop_interval_ns=INTERVAL_NS,
    )
    record = await manager.open(_managed_trade(replay, fill_ns=fill_ms * NS_PER_MS))
    # The shared checks read the name, the side, the liquidation price and the plan of a
    # Campaign; this replay's bars are the CAPTURED pairs above, so its SYNTHETIC bars stay empty.
    campaign = Campaign(
        name=replay.name,
        side=replay.side,
        bars=(),
        liquidation=reading.facts.price,
        plan=replay.plan,
    )
    run = CampaignRun(campaign=campaign, port=port, journal=journal, record=record)
    crash = CrashRun(replay=replay, run=run, reading=reading, fill_ms=fill_ms)
    drive = _Drive(replay=replay, clock=clock, port=port, manager=manager, crash=crash)
    for kline, mark_kline in pairs:
        crash.bars += 1
        for event in worst_intrabar_path(replay.side, kline, mark_kline):
            await _deliver(drive, event)
    if manager.snapshot(TRADE_ID).pending:
        await _settle(manager, port, run)
    run.record = manager.snapshot(TRADE_ID)
    return crash


def _replay(
    replay: Replay,
    *,
    mutation: str | None = None,
    manager_type: type[PositionManager] = PositionManager,
) -> CrashRun:
    return asyncio.run(_replay_async(replay, mutation=mutation, manager_type=manager_type))


@cache
def _golden(name: str) -> CrashRun:
    """The product run of a replay (no mutant), shared by the golden and the pin tests."""
    return _replay(REPLAYS[name])


def _every_check(run: CampaignRun) -> None:
    for check in CHECKS:
        check(run)


REDUCTIONS: Final = frozenset({ManageAction.REDUCE, ManageAction.ADD_TRAIL})
"""The actions ``check_protection_first`` counts as a reduction (a CLOSE is exempt there)."""


def _recover_shapes(run: CampaignRun) -> frozenset[tuple[ManageAction, ...]]:
    """What each recover segment touched, read as ``check_protection_first`` reads it: the
    management actions of the segment's status reads and submits, distinct and in first-touch
    order, one tuple per distinct shape."""
    actions = _journalled_actions(run)
    touched: dict[int, dict[ManageAction, None]] = {}
    for entry in run.port.log:
        if entry.segment_kind == "recover" and entry.op in {"status", "submit"}:
            touched.setdefault(entry.segment, {})[actions[entry.intent_id]] = None
    return frozenset(tuple(kinds) for kinds in touched.values())


def _protection_subject(shape: tuple[ManageAction, ...]) -> bool:
    """Whether one recover segment touched a protective stop and a reduction together: the only
    segment on which ``check_protection_first`` has anything to judge."""
    return ManageAction.TIGHTEN_STOP in shape and not REDUCTIONS.isdisjoint(shape)


def _stop_before_reduction(shape: tuple[ManageAction, ...]) -> bool:
    """Whether a protection subject touched its stop before every reduction (the order
    ``check_protection_first`` requires); ``False`` for a shape that is no subject."""
    if not _protection_subject(shape):
        return False
    first_reduction = min(shape.index(action) for action in REDUCTIONS if action in shape)
    return shape.index(ManageAction.TIGHTEN_STOP) < first_reduction


# ---------------------------------------------------------------------------------------------
# The fixture
# ---------------------------------------------------------------------------------------------


def test_fixture_bytes_are_the_recorded_capture() -> None:
    raw = DATA.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA256
    assert hashlib.sha256(gzip.decompress(raw)).hexdigest() == FIXTURE_JSON_SHA256


@pytest.mark.parametrize("day", DAYS, ids=lambda day: day.label)
def test_fixture_holds_the_readme_low_of_each_crash_day(day: CrashDay) -> None:
    """The day's kept bars are contiguous, carry the README table's LAST low at its minute, and
    one of the day's replays runs through that minute."""
    rows = _fixture()[day.day]
    assert len(rows) == day.rows
    assert all(b[0] - a[0] == MINUTE_MS for a, b in pairwise(rows))
    lowest = min(rows, key=lambda row: (D(row[1][2]), row[0]))
    assert (lowest[1][2], _minute(lowest[0])) == (day.low, day.low_minute)
    covering = [
        name
        for name, replay in REPLAYS.items()
        if replay.day is day
        and day.low_minute in {_minute(kline.open_time_ms) for kline, _ in _window(name)}
    ]
    assert covering


# ---------------------------------------------------------------------------------------------
# The replays: every check holds, and each replay reaches its pinned situation
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_crash_day_replay_holds_every_port_assertion(name: str) -> None:
    crash = _golden(name)
    _faults_fired(crash.run)
    _every_check(crash.run)


def _crosses_liquidation(name: str, price: Decimal) -> bool:
    """Whether the window's mark reaches past ``price``: the low for a long, the high for a
    short."""
    marks = [mark for _, mark in _window(name)]
    if REPLAYS[name].side is LONG:
        return min(mark.low for mark in marks) < price
    return max(mark.high for mark in marks) > price


@pytest.mark.parametrize("name", NAMES)
def test_crash_day_replay_reaches_its_intended_situation(name: str) -> None:
    """Pins what each replay exercised, so a check without a subject cannot hide: the bars
    replayed, the entry's Phase 4 liquidation and PM-1, the faults that fired, the fills, the
    decided exits and reasons, what each recover segment touched, the stop that fired (at
    break-even or better, inside the gap when planned). The order of the two protection-first
    subjects is pinned by ``test_recover_reads_the_stop_before_the_reduction_of_its_decision``."""
    replay = REPLAYS[name]
    crash = _golden(name)
    run, port = crash.run, crash.run.port
    sign = 1 if replay.side is LONG else -1
    assert crash.bars == replay.bars
    assert _minute(crash.fill_ms) == replay.first_minute
    facts = crash.reading.facts
    assert facts is not None
    assert crash.reading.estimate.status is LiquidationStatus.PRICE
    assert stop_beyond_liquidation(replay.side, replay.stop, facts.price, facts.buffer)
    assert _crosses_liquidation(name, facts.price) is replay.liquidating
    assert run.observations
    assert frozenset(port.counts) == replay.faults
    assert run.gap_dropped == (1 if replay.plan.gap_from_ms is not None else 0)
    assert tuple(source for source, *_ in port.fills) == replay.fills
    decided = tuple(action for action in _journalled_actions(run).values() if action in EXITS)
    assert decided == replay.exits
    assert {step.reason for decision in run.decisions for step in decision.steps} == (
        replay.reasons
    )
    assert _recover_shapes(run) == replay.recovers
    assert all(
        sign * (stop - replay.entry) > 0 for source, _, _, stop in port.fills if source == "STOP"
    )
    assert len(crash.stop_fills_ms) == replay.fills.count("STOP")
    assert (crash.share_at_ms is not None) is (replay.reduce_when is not ReduceWhen.NEVER)
    assert run.record.closed
    assert port.position == 0


@pytest.mark.parametrize("name", [n for n, r in REPLAYS.items() if r.stop_fill_in_gap])
def test_crash_crosses_the_exchange_stop_inside_the_stream_gap(name: str) -> None:
    """The venue's own stop fills while the manager's mark stream is in its 30 s gap."""
    replay = REPLAYS[name]
    crash = _golden(name)
    gap = replay.plan.gap_from_ms
    assert gap is not None
    (at_ms,) = crash.stop_fills_ms
    assert gap <= at_ms - crash.fill_ms < gap + GAP_MS


def test_protection_first_has_subjects_in_the_product_replays() -> None:
    """The golden replays give ``check_protection_first`` real subjects (module docstring):
    exactly the ``SUBJECTS`` replays recover a protective stop together with a reduction, one with
    the stop REJECTED and one with it COMPLETED (read from each run: the state the venue holds for
    the first break-even stop the run journalled), and each touched its stop before the reduction.
    The manager mutant ``_ReductionFirstOnRecover`` exercises the same predicates on the same
    replays and turns them false (``test_mutant_manager_recovering_a_reduction_first_is_red``)."""
    subjects = [
        (name, shape)
        for name in NAMES
        for shape in sorted(_recover_shapes(_golden(name).run))
        if _protection_subject(shape)
    ]
    assert [name for name, _ in subjects] == list(SUBJECTS)
    assert all(_stop_before_reduction(shape) for _, shape in subjects)
    recovered: set[DispatchState] = set()
    for name in SUBJECTS:
        run = _golden(name).run
        first_stop = _ids_of(_journalled_commands(run), ManageAction.TIGHTEN_STOP)[0]
        recovered.add(run.port.orders[first_stop].state)
    assert recovered == {DispatchState.REJECTED, DispatchState.COMPLETED}


@pytest.mark.parametrize("name", SUBJECTS)
def test_recover_reads_the_stop_before_the_reduction_of_its_decision(name: str) -> None:
    """One evaluation at +1R decides the break-even stop and the review reduction; the handle
    sends the stop, the venue answers it and the reply is lost; ONE recover then reads the stop,
    then the reduction, then sends a reduction that fills. REJECTED keeps ``state_ver``, so the
    reduction goes out under its own id; COMPLETED bumps it, so the stale reduction ends and its
    re-prepared successor (same step and event, the next version, a new leg id) is journalled
    PREPARED in one commit and sent after the stop (static trace, module docstring)."""
    replay = REPLAYS[name]
    crash = _golden(name)
    run, port = crash.run, crash.run.port
    log = port.log
    commands = _journalled_commands(run)
    stop = _ids_of(commands, ManageAction.TIGHTEN_STOP)[0]
    decided = _ids_of(commands, ManageAction.REDUCE)[0]
    # The +1R evaluation (the mark high of the 10:56 bar) decided both, at one state version.
    assert crash.share_at_ms == crash.fill_ms + 5 * MINUTE_MS + 40_000
    assert commands[stop].event_ref == commands[decided].event_ref
    assert commands[stop].state_ver == commands[decided].state_ver == 0
    assert commands[stop].step.stop == D("39071.70")
    assert commands[decided].step.quantity == D("0.150")
    assert commands[decided].intent.reduce_fraction == REVIEW_SHARE
    # The handle sent the stop only; the venue answered it, then the reply was lost (503).
    lost = _first(log, op="submit", intent_id=stop)
    answered = _first(log, op="outcome", intent_id=stop)
    assert log[lost].segment_kind == "handle"
    assert log[answered].segment == log[lost].segment
    assert run.faults_raised == 1
    # One recover: the stop's status, then the reduction's, then a reduction sent and filled.
    read_stop = _first(log, op="status", intent_id=stop)
    read_reduction = _first(log, op="status", intent_id=decided)
    sent = _first(log, op="submit", action=ManageAction.REDUCE)
    filled = _first(log, op="outcome", action=ManageAction.REDUCE)
    assert answered < read_stop < read_reduction < sent < filled
    assert log[sent].segment_kind == "recover"
    assert {log[i].segment for i in (read_stop, read_reduction, sent, filled)} == {
        log[sent].segment
    }
    assert log[filled].detail == "filled"
    assert port.orders[stop].state is replay.recovered_stop
    if replay.recovered_stop is DispatchState.REJECTED:
        assert log[answered].detail == "-2021"
        _pin_refused_stop(run, commands, sent=sent, filled=filled)
    else:
        assert log[answered].detail == "placed"
        _pin_confirmed_stop(run, commands, sent=sent)
    # The break-even stop is in force at the venue when the crash takes the mark through it.
    assert port.stop == commands[stop].step.stop
    assert crash.stop_fills_ms == [crash.fill_ms + 27 * MINUTE_MS + 20_000]
    assert [(source, quantity) for source, quantity, *_ in port.fills] == [
        ("REDUCE", D("0.150")),
        ("STOP", D("0.350")),
    ]


def _ids_of(commands: dict[str, ManagementRequest], action: ManageAction) -> list[str]:
    """The journalled intent ids of ``action``, in the order they were first journalled."""
    return [i for i, command in commands.items() if command.step.action is action]


def _pin_refused_stop(
    run: CampaignRun, commands: dict[str, ManagementRequest], *, sent: int, filled: int
) -> None:
    """REJECTED (``xm2-long-2021``): the refusal leaves ``state_ver`` alone, so recover sends the
    reduction under its own id; the next evaluation decides the break-even again, at the version
    the reduction moved it to, and the venue places it."""
    log = run.port.log
    stops = _ids_of(commands, ManageAction.TIGHTEN_STOP)
    reductions = _ids_of(commands, ManageAction.REDUCE)
    stop, decided = stops[0], reductions[0]
    assert reductions == [decided]
    assert log[sent].intent_id == decided
    (again,) = stops[1:]
    assert commands[again].step.stop == commands[stop].step.stop
    assert commands[again].state_ver == commands[stop].state_ver + 1
    placed = _first(log, op="outcome", intent_id=again)
    assert log[placed].detail == "placed"
    assert log[placed].segment_kind == "handle"
    assert filled < placed


def _pin_confirmed_stop(
    run: CampaignRun, commands: dict[str, ManagementRequest], *, sent: int
) -> None:
    """COMPLETED (``xm2-long-stop-lost``): the confirmed stop bumps ``state_ver``, so the stale
    reduction ends NOT_SENT, never written, and its re-prepared successor (same step and event, the
    next version, a new leg id) is journalled PREPARED in the commit that ends it, then sent once,
    under the stop that commit already holds."""
    port = run.port
    stops = _ids_of(commands, ManageAction.TIGHTEN_STOP)
    reductions = _ids_of(commands, ManageAction.REDUCE)
    (stop,) = stops
    decided, again = reductions
    assert decided not in port.writes
    assert port.writes.count(again) == 1
    assert port.log[sent].intent_id == again
    old, new = commands[decided], commands[again]
    assert new.step == old.step
    assert new.event_ref == old.event_ref
    assert new.state_ver == old.state_ver + 1
    assert new.intent.leg != old.intent.leg
    assert new.intent.reduce_fraction == old.intent.reduce_fraction
    assert decided in run.record.completed_ids
    swap = next(
        row
        for row in run.journal.writes
        if again in {p.command.intent.intent_id for p in row.pending}
    )
    assert [p.state for p in swap.pending if p.command.intent.intent_id == again] == [
        DispatchState.PREPARED
    ]
    assert decided in swap.completed_ids
    assert decided not in {p.command.intent.intent_id for p in swap.pending}
    assert swap.state.stop == commands[stop].step.stop


# ---------------------------------------------------------------------------------------------
# Mutants: each turns one check RED on the CAPTURED data (lesson 81)
# ---------------------------------------------------------------------------------------------


def _red(
    name: str,
    check: Check,
    match: str,
    *,
    mutation: str | None = None,
    manager_type: type[PositionManager] = PositionManager,
) -> CrashRun:
    crash = _replay(REPLAYS[name], mutation=mutation, manager_type=manager_type)
    with pytest.raises(AssertionError, match=match):
        check(crash.run)
    with pytest.raises(AssertionError):
        _every_check(crash.run)
    return crash


def test_mutant_port_losing_the_exchange_stop_reports_liquidation_path() -> None:
    """X-M3: without the venue's stop the crash takes the mark through the stop and past the
    liquidation price of the long."""
    _red("xm3-long", check_no_liquidation_path, r"LIQUIDATION_PATH", mutation="stop_lost")


def test_mutant_port_refusing_an_exit_in_a_fault_is_red() -> None:
    _red(
        "xm2-long",
        check_exits_accepted,
        r"an exit was refused by a fault",
        mutation="reject_exits_in_fault",
    )


def test_mutant_port_dropping_the_time_stop_close_is_red() -> None:
    """X-M3 short: every time-stop CLOSE is silently dropped while the manager keeps evaluating."""
    _red(
        "xm3-short",
        check_decided_exits_reach_venue,
        r"a decided exit never reached the venue",
        mutation="drop_exits",
    )


def _widen(decision: ManageDecision, profile: ExitProfile, state: ManageState) -> ManageDecision:
    """Mutant decision: on a quiet evaluation, move the stop 0.50 away from the mark."""
    if decision.steps:
        return decision
    sign = 1 if profile.side is LONG else -1
    loose = ManageStep(
        action=ManageAction.TIGHTEN_STOP,
        reason=ManageReason.BREAK_EVEN,
        category=None,
        style=STYLE_OF[ManageAction.TIGHTEN_STOP],
        stop=state.stop - sign * D("0.50"),
        quantity=state.quantity,
        activate_price=None,
        callback_rate=None,
    )
    return replace(decision, steps=(loose,))


def test_mutant_manager_widening_a_stop_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    _patched_decide(monkeypatch, _widen)
    _red("xm3-short", check_no_risk_increase, r"a submit increases risk")


def test_mutant_port_duplicating_on_retry_is_red() -> None:
    """X-M3 long: the venue forgets the lost break-even reply and writes the same id again."""
    _red(
        "xm3-long",
        check_no_duplicate_or_refire,
        r"duplicate venue order",
        mutation="duplicate_on_retry",
    )


def test_mutant_manager_refiring_on_recover_is_red() -> None:
    """X-M2 long: recover resends the lost reduction without reading its status."""
    _red(
        "xm2-long",
        check_no_duplicate_or_refire,
        r"re-fire of an id",
        manager_type=_RefireOnRecover,
    )


def _close_after_refused_break_even() -> Change:
    """Mutant decision: the second stop move decided while the entry stop is still in force (the
    first was refused with -2021) becomes a CLOSE."""
    decided: list[ManageDecision] = []

    def change(
        decision: ManageDecision, profile: ExitProfile, state: ManageState
    ) -> ManageDecision:
        moves = [s for s in decision.steps if s.action is ManageAction.TIGHTEN_STOP]
        if state.stop != profile.stop or not moves:
            return decision
        decided.append(decision)
        if len(decided) < 2:
            return decision
        reason = ManageReason.LIQUIDATION_BUFFER
        close = ManageStep(
            action=ManageAction.CLOSE,
            reason=reason,
            category=REASON_CATEGORY[reason],
            style=STYLE_OF[ManageAction.CLOSE],
            stop=None,
            quantity=state.quantity,
            activate_price=None,
            callback_rate=None,
        )
        return replace(decision, steps=(close,), cover_quantity=ZERO)

    return change


def test_mutant_manager_closing_after_2021_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    _patched_decide(monkeypatch, _close_after_refused_break_even())
    _red("xm1-short", check_2021_hold, r"-2021 stop refusal was followed by a CLOSE")


def _reduction_first(
    decision: ManageDecision, _profile: ExitProfile, _state: ManageState
) -> ManageDecision:
    """Mutant decision: the reduction is sent before the protective stop of the same decision."""
    steps = sorted(decision.steps, key=lambda step: step.action is not ManageAction.REDUCE)
    return replace(decision, steps=tuple(steps))


def test_mutant_manager_reducing_before_protection_is_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """X-M2 long: reorder the valid merged review decision, after its reduction exists.

    The reduction's reply is lost, so recover reads it before the unsent break-even stop. The
    code-only decision has no review reduction; changing it before manage_merge cannot inject
    this fault. The captured protection-first oracle and recover-shape pins stay unchanged.
    """

    def reduction_first_merge(
        code: ManageDecision,
        review: ReviewDirective | None,
        *,
        profile: ExitProfile,
        state: ManageState,
        facts: ManageFacts,
        filters: ManageFilters,
    ) -> ManageDecision:
        merged = manage_merge(
            code, review, profile=profile, state=state, facts=facts, filters=filters
        )
        return _reduction_first(merged, profile, state)

    monkeypatch.setattr(manager_module, "manage_merge", reduction_first_merge)
    crash = _red("xm2-long", check_protection_first, r"reduction before protection")
    shapes = _recover_shapes(crash.run)
    assert (ManageAction.REDUCE, ManageAction.TIGHTEN_STOP) in shapes
    assert any(_protection_subject(shape) for shape in shapes)
    assert not any(_stop_before_reduction(shape) for shape in shapes)
    assert shapes != REPLAYS["xm2-long"].recovers


@pytest.mark.parametrize("name", SUBJECTS)
def test_mutant_manager_recovering_a_reduction_first_is_red(name: str) -> None:
    """The manager mutant ``_ReductionFirstOnRecover`` (read-only from ``test_crash_day_faults``)
    walks the pending actions in reverse on each protection-first subject: recover reads the
    reduction, then the stop. Traced on both paths before relying on it: the reduction is read
    while still at the current version (the stop's status was not applied yet), so it is sent
    under its own id and fills, then the stop is read (REJECTED, or COMPLETED, which then bumps
    ``state_ver``); the mutant's stale-exit drop never applies, nothing fails before
    ``check_protection_first`` and the run reaches the same fills. Only the order differs, and the
    check, the recover-shape pin and the stop-first predicate all turn on it."""
    crash = _red(
        name,
        check_protection_first,
        r"reduction before protection",
        manager_type=_ReductionFirstOnRecover,
    )
    shapes = _recover_shapes(crash.run)
    assert shapes == frozenset({(ManageAction.REDUCE, ManageAction.TIGHTEN_STOP)})
    assert shapes != REPLAYS[name].recovers
    assert not any(_stop_before_reduction(shape) for shape in shapes)
    assert tuple(source for source, *_ in crash.run.port.fills) == REPLAYS[name].fills


def test_mutant_port_never_reconciling_leaves_a_pending_action_red() -> None:
    _red(
        "xm2-short",
        check_every_action_terminal,
        r"pending actions remain",
        mutation="never_reconciles",
    )
