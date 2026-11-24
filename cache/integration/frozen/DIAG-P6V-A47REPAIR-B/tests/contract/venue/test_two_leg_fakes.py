"""MV23 two-leg coordinator against the wire Fakes (.cache/mv-design/PLAN.md task MV23 "Tests").

- SL-C2 on FakeBinance: the USD-M perpetual against the current quarter (BTCUSDT_261225, from the
  retained exchangeInfo capture) on the one account; both stops rest on the algo service; ADL on
  the quarter closes the perpetual at once (the coupled exit), and both stops are cancelled by
  their client ids before the pair is DONE (Close All step 4).
- SL-C7 on FakeBybit plus FakeOKX: a partial second leg on OKX, its shortfall unwound on Bybit by
  role lgu; and OKX down mid-legging (every request refused at CONNECT): ONE OKX entry attempt
  (N3), the Bybit leg unwound and its stop cancelled.

The coordinator speaks to each Fake only through the test adapters of two_leg_wire (no src adapter
is imported by the Fakes). Assertions read each Fake's own state and request log.
"""

import asyncio
import hashlib
import json
from decimal import Decimal
from fractions import Fraction
from typing import Final

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.bybit_venue import FakeBybit, bybit_world
from tests.contract.venue.faults import Fault, FaultKind
from tests.contract.venue.fixtures import (
    PUBLIC_ROWS,
    PUBLIC_SHA256,
    SYNTHETIC_API,
    SYNTHETIC_MAC,
    profile,
)
from tests.contract.venue.okx_venue import INST_ID, FakeOKX, OkxBalance, ScriptFill, okx_world
from tests.contract.venue.okx_wire_facts import synthetic_key
from tests.contract.venue.two_leg_wire import BinanceLegs, BybitLegs, OkxLegs
from tests.contract.venue.wire_facts import ScriptFill as BinanceFill
from tests.contract.venue.wire_facts import SymbolRules, SyntheticSettings
from tests.unit.execution.two_leg_support import (
    BINANCE_PERP,
    BINANCE_QUARTER,
    BYBIT_BTC,
    OKX_BTC,
    START_MONO_NS,
    START_UTC_NS,
    Alerts,
    Authority,
    ClockWaiter,
    MemoryJournal,
    Review,
    calendar_plan,
    intent_id,
)
from trader.execution.two_leg import (
    ExitReason,
    LegPlan,
    LegState,
    LegVenue,
    PairPhase,
    PairPlan,
    PairReport,
    TwoLegCoordinator,
    WriteKind,
    leg_client_id,
)
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

QUARTER: Final = "BTCUSDT_261225"


def _coordinator(venues: dict[VenueId, LegVenue]) -> tuple[TwoLegCoordinator, MemoryJournal]:
    clock = ManualClock(START_UTC_NS, START_MONO_NS)
    journal = MemoryJournal()
    coordinator = TwoLegCoordinator(
        venues=venues,
        journal=journal,
        clock=clock,
        waiter=ClockWaiter(clock),
        authority=Authority(),
        review=Review(),
        alerts=Alerts(),
    )
    return coordinator, journal


def _open(coordinator: TwoLegCoordinator, plan: PairPlan) -> PairReport:
    """The start sequence first (restore), then the pair."""

    async def run() -> PairReport:
        await coordinator.restore()
        return await coordinator.open(plan)

    report = asyncio.run(run())
    assert report.fault is None
    return report


# -- SL-C2 on FakeBinance --------------------------------------------------------------------------


def _binance() -> FakeBinance:
    """The E6 world with the perpetual AND the current quarter (both from the pinned capture)."""
    data = PUBLIC_ROWS["fapi"].read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    assert digest == PUBLIC_SHA256["fapi"]
    rows = json.loads(data)["symbols"]
    rules = tuple(
        SymbolRules(
            "fapi",
            row["symbol"],
            json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(),
            digest,
            125,
        )
        for row in rows
        if row["symbol"] in {"BTCUSDT", QUARTER}
    )
    assert len(rules) == 2
    settings = SyntheticSettings(
        wallet="10000",
        signature_key=SYNTHETIC_MAC,
        api_key=SYNTHETIC_API,
        require_signatures=False,
        initial_leverage=20,
        bracket_notional="1000000",
        ip_limit=2400,
        order_limit_10s=300,
        order_limit_1m=1200,
    )
    venue = FakeBinance(
        ManualClock(START_UTC_NS), switches=profile(), rules=rules, settings=settings
    )
    venue.set_prices("fapi", "BTCUSDT", mark="60000", contract="60000")
    venue.set_prices("fapi", QUARTER, mark="60300", contract="60300")
    return venue


def _own_posts(venue: FakeBinance, prefix: str) -> list[str]:
    return [
        row.client_id
        for row in venue.log
        if row.method == "POST" and row.client_id is not None and row.client_id.startswith(prefix)
    ]


def test_sl_c2_perpetual_against_the_quarter_and_adl_on_one_leg() -> None:
    venue = _binance()
    legs = BinanceLegs(venue, {BINANCE_PERP: Decimal(10), BINANCE_QUARTER: Decimal(3)})
    coordinator, _ = _coordinator({VenueId.BINANCE: legs})
    plan = calendar_plan()
    for index, price in ((0, "60100"), (1, "60200")):
        venue.schedule_fills(
            leg_client_id(plan, index, WriteKind.ENTRY, 0),
            (BinanceFill("0.5", price, None, None),),
        )
    report = _open(coordinator, plan)
    assert report.first == 1  # the quarter shows the thinner book
    assert report.phase is PairPhase.OPEN
    assert [leg.state for leg in report.legs] == [LegState.PROTECTED, LegState.PROTECTED]
    assert venue.positions["fapi", "BTCUSDT"] == Fraction(1, 2)
    assert venue.positions["fapi", QUARTER] == Fraction(-1, 2)
    stops = {algo.client_id: algo for algo in venue.algos.values() if algo.status == "NEW"}
    assert set(stops) == {leg_client_id(plan, index, WriteKind.STOP, 0) for index in (0, 1)}
    venue.external_close("fapi", QUARTER, reason="ADL")
    report = asyncio.run(coordinator.poll(plan.trade_ref))
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.COUPLED)
    assert venue.positions["fapi", "BTCUSDT"] == 0
    close = leg_client_id(plan, 0, WriteKind.EXIT, 0)
    assert _own_posts(venue, "lgu") == [close]
    (order,) = [row for row in venue.orders.values() if row.client_id == close]
    assert (order.reduce_only, order.side, order.status) == (True, "SELL", "FILLED")
    entries = _own_posts(venue, "ent")
    assert sorted(entries) == sorted(
        leg_client_id(plan, index, WriteKind.ENTRY, 0) for index in (0, 1)
    )
    assert {algo.client_id: algo.status for algo in venue.algos.values()} == {
        leg_client_id(plan, index, WriteKind.STOP, 0): "CANCELED" for index in (0, 1)
    }


# -- SL-C7 on FakeBybit plus FakeOKX ---------------------------------------------------------------


def _carry(quantity: str = "0.05") -> PairPlan:
    """Long BTCUSDT on Bybit (cap above the captured best ask 82262.7), short BTC-USDT-SWAP on
    OKX (cap inside the captured price band 81817.1-82640)."""
    return PairPlan(
        trade_ref="xv-carry-1",
        book=RiskBook.PAPER,
        legs=(
            LegPlan(
                intent_id=intent_id("xv-carry-1", 0),
                instrument=BYBIT_BTC,
                side=Side.BUY,
                quantity=Decimal(quantity),
                cap_price=Decimal(82300),
                stop_price=Decimal(78000),
            ),
            LegPlan(
                intent_id=intent_id("xv-carry-1", 1),
                instrument=OKX_BTC,
                side=Side.SELL,
                quantity=Decimal(quantity),
                cap_price=Decimal(82000),
                stop_price=Decimal(86000),
            ),
        ),
    )


def _cross_venue() -> tuple[FakeBybit, FakeOKX, TwoLegCoordinator]:
    bybit, _ = bybit_world()
    okx, _ = okx_world()
    okx.set_balance(OkxBalance("USDT", Fraction(10000), Fraction(10000)))
    coordinator, _ = _coordinator(
        {
            VenueId.BYBIT: BybitLegs(bybit),
            VenueId.OKX: OkxLegs(okx, synthetic_key(), {OKX_BTC: Decimal(50)}),
        }
    )
    return bybit, okx, coordinator


def _bybit_size(bybit: FakeBybit) -> Fraction:
    position = bybit.positions.get("BTCUSDT")
    if position is None:
        return Fraction(0)
    return position.size if position.side == "Buy" else -position.size


def test_sl_c7_a_partial_second_leg_is_unwound_on_the_first_venue() -> None:
    bybit, okx, coordinator = _cross_venue()
    plan = _carry()
    okx_entry = leg_client_id(plan, 1, WriteKind.ENTRY, 0)
    okx.script_fills(okx_entry, (ScriptFill(Fraction(2), Fraction(82000)),))  # 0.02 BTC
    report = _open(coordinator, plan)
    assert report.first == 0  # Bybit's captured book inside the cap is thinner than OKX's 50
    assert report.phase is PairPhase.OPEN
    assert [leg.open for leg in report.legs] == [Decimal("0.02"), Decimal("0.02")]
    assert _bybit_size(bybit) == Fraction(2, 100)
    assert okx.positions[INST_ID].pos == -2
    unwind = leg_client_id(plan, 0, WriteKind.UNWIND, 0)
    (row,) = [order for order in bybit.orders if order.link_id == unwind]
    assert (row.reduce_only, row.side, row.cum_qty) == (True, "Sell", Fraction(3, 100))
    assert [leg.state for leg in report.legs] == [LegState.PROTECTED, LegState.PROTECTED]
    stop = leg_client_id(plan, 0, WriteKind.STOP, 0)
    assert [order.status for order in bybit.orders if order.link_id == stop] == ["Untriggered"]
    okx_stop = leg_client_id(plan, 1, WriteKind.STOP, 0)
    assert [algo.state for algo in okx.algos.values() if algo.algo_cl_ord_id == okx_stop] == [
        "live"
    ]


def test_sl_c7_a_venue_down_mid_legging_unwinds_the_first_leg() -> None:
    bybit, okx, coordinator = _cross_venue()
    for _ in range(64):
        okx.faults.append(Fault(FaultKind.CONNECT_FAIL))
    plan = _carry()
    report = _open(coordinator, plan)
    assert (report.phase, report.reason) == (PairPhase.DONE, ExitReason.SHORTFALL)
    assert _bybit_size(bybit) == 0
    assert not okx.positions.get(INST_ID)
    assert len(okx.log) == 1  # N3: the one entry, refused at CONNECT, never retried
    assert all(row.phase == "CONNECT" for row in okx.log)
    unwind = leg_client_id(plan, 0, WriteKind.UNWIND, 0)
    assert [order.cum_qty for order in bybit.orders if order.link_id == unwind] == [
        Fraction(5, 100)
    ]
    stop = leg_client_id(plan, 0, WriteKind.STOP, 0)
    (row,) = [order for order in bybit.orders if order.link_id == stop]
    assert row.status != "Untriggered"
