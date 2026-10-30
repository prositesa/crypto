"""P5 E8 BinanceReconReads: every signed read of PLAN 4.5 through the keyless gate.read.

The reader is driven three ways: through a gate double that builds each request with the SafeBox
allow-list itself (``trader_safebox.venues.build_read``: the core request is one the gate
accepts, a READ row, GET) and answers from P5 E6's FakeBinance; through golden DOC-shaped bodies
for the reads FakeBinance does not model; and through the real frame codec (``SboxGateReader``)
on a recording link, which shows that core only ever sends gate.read frames (LG-6: no gate.write
is even possible from this class).
"""

import asyncio
import json
from collections.abc import Callable, Coroutine, Mapping
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qsl

import pytest

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import algo_request, order_request, world
from tests.contract.venue.wire_facts import WireRequest
from tests.safebox.gate.fakes import own_id
from trader.adapters.base.sbox_verbs import (
    READ_VERB,
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    VerbRefusedError,
    decode_read_answer,
    read_request_body,
)
from trader.adapters.binance.recon_reads import (
    SEGMENT_PROFILES,
    BinanceReconReads,
    ListedInstrument,
    ReadName,
    native_ownership,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.exec_ids import Ownership
from trader_domain.guard_wire import (
    FaultPhase,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    NotReadyReason,
    RefusalKind,
    SentAnswer,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_inputs import BracketBasis
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import ConfigKind, VenueScope
from trader_domain.venues import InstrumentKey, VenueId, venue_of
from trader_safebox import venues
from trader_safebox.venues.common import Kind
from trader_safebox.wire import Venue

DEADLINE = 10**30
UM = ContractVenue.USD_M
CM = ContractVenue.COIN_M
BTC_UM = InstrumentKey(UM, "BTCUSDT")
BTC_CM = InstrumentKey(CM, "BTCUSD_PERP")
LISTING = {
    BTC_UM: ListedInstrument(ContractFamily.CRYPTO_PERPETUAL, "USDT"),
    InstrumentKey(UM, "ETHUSDT"): ListedInstrument(ContractFamily.CRYPTO_PERPETUAL, "USDT"),
    BTC_CM: ListedInstrument(ContractFamily.COIN_M_PERPETUAL, "BTC"),
}


def scope(segment: ContractVenue) -> VenueScope:
    return VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)


def sent(request_id: str, body: object, status: int = 200) -> GateOutcome:
    text = body if isinstance(body, str) else json.dumps(body)
    return GateOutcome(
        request_id=request_id,
        outcome=GateOutcomeKind.SENT,
        sent=SentAnswer(status=status, rate_headers={}, body=text, sign_ts=1),
        refusal=None,
        not_ready=None,
        fault_phase=None,
    )


class AllowListGate:
    """gate.read as sbox runs it: build_read from the allow-list, then the venue answers."""

    def __init__(self, venue: FakeBinance) -> None:
        self.venue = venue
        self.requests: list[GateReadRequest] = []
        self.built: list[venues.CanonicalRequest] = []

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns == DEADLINE
        self.requests.append(request)
        canonical = venues.build_read(
            Venue.BINANCE, request.segment, request.read_id, dict(request.params)
        )
        assert canonical.kind is Kind.READ
        assert canonical.method == "GET"
        self.built.append(canonical)
        params = tuple(parse_qsl(canonical.query, keep_blank_values=True))
        reply = self.venue.handle(WireRequest("GET", canonical.path, params))
        return sent(request.request_id, reply.body.decode("utf-8"), reply.status)


class GoldenGate:
    """Answers each READ row id with a fixed DOC-shaped body (reads FakeBinance does not model)."""

    def __init__(self, bodies: Mapping[str, object]) -> None:
        self.bodies = dict(bodies)
        self.requests: list[GateReadRequest] = []

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        del deadline_ns
        self.requests.append(request)
        venues.build_read(Venue.BINANCE, request.segment, request.read_id, dict(request.params))
        return sent(request.request_id, self.bodies[request.read_id])


class AnswerGate:
    def __init__(self, answer: object) -> None:
        self.answer = answer

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        del deadline_ns
        if isinstance(self.answer, BaseException):
            raise self.answer
        assert isinstance(self.answer, GateOutcome)
        return GateOutcome(
            request_id=request.request_id,
            outcome=self.answer.outcome,
            sent=self.answer.sent,
            refusal=self.answer.refusal,
            not_ready=self.answer.not_ready,
            fault_phase=self.answer.fault_phase,
        )


def reads(
    segment: ContractVenue, gate: object, clock: ManualClock | None = None
) -> BinanceReconReads:
    return BinanceReconReads(
        scope(segment),
        reader=gate,  # type: ignore[arg-type]
        clock=clock or ManualClock(1_790_000_000_000_000_000),
        listing=LISTING,
    )


def run[T](awaitable: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(awaitable)


# --- the allow-list rows -----------------------------------------------------------------------


@pytest.mark.parametrize("segment", [UM, CM])
def test_every_read_row_is_an_allow_list_read_get_and_never_a_write_row(
    segment: ContractVenue,
) -> None:
    profile = SEGMENT_PROFILES[segment]
    assert profile.rows
    for name, row_id in profile.rows.items():
        canonical = venues.build_read(Venue.BINANCE, segment.value, row_id, {})
        assert canonical.kind is Kind.READ, name
        assert canonical.method == "GET", name
        assert canonical.row_id == row_id


def test_the_profiles_cover_plan_4_5_and_the_coin_m_twins_only() -> None:
    um, cm = SEGMENT_PROFILES[UM], SEGMENT_PROFILES[CM]
    assert set(um.rows) == set(ReadName)
    assert set(cm.rows) == {
        ReadName.ORDER, ReadName.OPEN_ORDERS, ReadName.OPEN_ALGO_ORDERS, ReadName.ALL_ORDERS,
        ReadName.USER_TRADES, ReadName.FORCE_ORDERS, ReadName.INCOME, ReadName.POSITION_RISK,
        ReadName.BALANCE, ReadName.ACCOUNT, ReadName.LEVERAGE_BRACKET, ReadName.COMMISSION_RATE,
        ReadName.API_RESTRICTIONS,
    }  # fmt: skip
    assert (um.history_limit, cm.history_limit) == (1000, 100)
    assert (um.coin, cm.coin) == (False, True)


# --- FakeBinance through the allow-list gate ----------------------------------------------------


def test_order_algo_working_and_positions_through_the_gate_from_fakebinance() -> None:
    venue, clock = world()
    placed = venue.handle(order_request(client_id="fixture-order-one"))
    assert placed.status == 200
    assert venue.handle(algo_request(client_id="fixture-algo-one")).status == 200
    venue.seed_position("fapi", "BTCUSDT", "0.010", entry_price="60000")
    gate = AllowListGate(venue)
    reader = reads(UM, gate, clock)

    order = run(reader.order_by_client_id(BTC_UM, "fixture-order-one", deadline_ns=DEADLINE))
    assert order.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert order.snapshot is not None
    assert order.snapshot.client_id == "fixture-order-one"
    assert order.snapshot.status is OrderStatus.NEW
    assert order.snapshot.quantity == Decimal("0.01")
    assert order.snapshot.ownership is Ownership.FOREIGN  # not our wire shape
    assert order.snapshot.family is ContractFamily.CRYPTO_PERPETUAL

    algo = run(reader.algo_by_client_id(BTC_UM, "fixture-algo-one", deadline_ns=DEADLINE))
    assert algo.snapshot is not None
    assert algo.snapshot.status is AlgoStatus.NEW
    assert algo.snapshot.trigger_price == Decimal(59000)
    assert algo.snapshot.child_order_id is None

    working = run(reader.working_orders(BTC_UM, deadline_ns=DEADLINE))
    assert working.snapshot is not None
    assert [row.client_id for row in working.snapshot] == ["fixture-order-one"]
    algos = run(reader.working_algos(None, deadline_ns=DEADLINE))
    assert algos.snapshot is not None
    assert [row.client_id for row in algos.snapshot] == ["fixture-algo-one"]

    positions = run(reader.positions(BTC_UM, deadline_ns=DEADLINE))
    assert positions.snapshot is not None
    (row,) = positions.snapshot
    assert row.signed_quantity == Decimal("0.01")
    assert row.margin_asset == "USDT"  # from the listing: the fake row has no marginAsset
    assert row.margin_type is MarginType.UNKNOWN  # v3 positionRisk carries none: never guessed
    assert {request.read_id for request in gate.requests} == {
        "BN-UM-R-ORDER", "BN-UM-R-ALGO-ORDER", "BN-UM-R-OPEN-ORDERS",
        "BN-UM-R-OPEN-ALGO-ORDERS", "BN-UM-R-POSITION-RISK",
    }  # fmt: skip
    assert [built.path for built in gate.built][-1] == "/fapi/v3/positionRisk"
    assert all(request.venue is VenueId.BINANCE for request in gate.requests)
    assert len({request.request_id for request in gate.requests}) == len(gate.requests)


def test_coin_m_positions_filter_locally_and_never_send_a_symbol() -> None:
    venue, clock = world()
    venue.seed_position("dapi", "BTCUSD_PERP", "3", entry_price="60000")
    gate = AllowListGate(venue)
    reader = reads(CM, gate, clock)
    positions = run(reader.positions(BTC_CM, deadline_ns=DEADLINE))
    assert positions.snapshot is not None
    (row,) = positions.snapshot
    assert row.signed_quantity == Decimal(3)
    assert row.margin_asset == "BTC"
    assert dict(gate.requests[0].params) == {}
    assert gate.built[0].path == "/dapi/v1/positionRisk"


def test_a_read_the_venue_refuses_is_never_an_empty_result() -> None:
    venue, clock = world()
    reader = reads(UM, AllowListGate(venue), clock)
    balances = run(reader.balances(deadline_ns=DEADLINE))  # FakeBinance: -1100 unsupported
    assert balances.outcome.outcome_class is OutcomeClass.REJECTED
    assert balances.snapshot is None
    missing = run(reader.order_by_client_id(BTC_UM, "never-placed", deadline_ns=DEADLINE))
    assert missing.snapshot is None
    assert missing.outcome.exchange_code == -2013


def test_a_read_with_no_row_on_the_segment_sends_zero_bytes() -> None:
    gate = GoldenGate({})
    reader = reads(CM, gate)
    for answer in (
        run(reader.algo_by_client_id(BTC_CM, "x", deadline_ns=DEADLINE)),
        run(reader.account_config(deadline_ns=DEADLINE)),
        run(reader.position_mode(deadline_ns=DEADLINE)),
        run(reader.asset_mode(deadline_ns=DEADLINE)),
        run(reader.trading_status(None, deadline_ns=DEADLINE)),
        run(reader.algos_since(BTC_CM, 0, until_ms=1, deadline_ns=DEADLINE)),
    ):
        assert answer.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert answer.outcome.rule == "read:no_row_on_segment"
        assert answer.snapshot is None
    assert run(reader.account(deadline_ns=DEADLINE)).value is None
    assert gate.requests == []


# --- golden DOC bodies ----------------------------------------------------------------------------

OWN = own_id("ent", 1)
TRADES = [
    {"id": 7, "orderId": 11, "symbol": "BTCUSDT", "side": "BUY", "qty": "0.010",
     "price": "60000.0", "commission": "0.24", "commissionAsset": "USDT",
     "realizedPnl": "0", "time": 1_790_000_000_100, "buyer": True, "maker": False},
    {"id": 8, "orderId": 12, "symbol": "BTCUSDT", "side": "SELL", "qty": "0.010",
     "price": "61000", "commission": "-0.01", "commissionAsset": "USDT",
     "realizedPnl": "10", "time": 1_790_000_000_200, "buyer": False, "maker": True},
]  # fmt: skip
ALL_ORDERS = [
    {"orderId": 11, "symbol": "BTCUSDT", "clientOrderId": OWN, "side": "BUY", "type": "LIMIT",
     "status": "FILLED", "origQty": "0.010", "executedQty": "0.010", "price": "60000",
     "avgPrice": "60000", "timeInForce": "GTC", "reduceOnly": False, "updateTime": 5},
]  # fmt: skip
ORDER_12 = {
    "orderId": 12, "symbol": "BTCUSDT", "clientOrderId": "autoclose-1790000000", "side": "SELL",
    "type": "LIQUIDATION", "status": "FILLED", "origQty": "0.010", "executedQty": "0.010",
    "price": "0", "avgPrice": "61000", "timeInForce": "IOC", "reduceOnly": True,
}  # fmt: skip


class JoinGate(GoldenGate):
    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if request.read_id == "BN-UM-R-ORDER":
            assert dict(request.params) == {"orderId": "12", "symbol": "BTCUSDT"}
            self.requests.append(request)
            return sent(request.request_id, ORDER_12)
        return await super().read(request, deadline_ns=deadline_ns)


def test_fills_join_their_orders_and_classify_native_ownership() -> None:
    gate = JoinGate({"BN-UM-R-USER-TRADES": TRADES, "BN-UM-R-ALL-ORDERS": ALL_ORDERS})
    reader = reads(UM, gate)
    fills = run(reader.fills_since(BTC_UM, 1_790_000_000_000, until_ms=1_790_000_001_000,
                                   deadline_ns=DEADLINE))  # fmt: skip
    assert fills.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert fills.snapshot is not None
    first, second = fills.snapshot
    assert (first.client_id, first.ownership) == (OWN, Ownership.OWN)
    assert (second.client_id, second.ownership) == (
        "autoclose-1790000000", Ownership.EXCHANGE_LIQUIDATION,
    )  # fmt: skip
    assert second.commission == Decimal("-0.01")  # signed, never clamped
    assert [r.read_id for r in gate.requests] == [
        "BN-UM-R-USER-TRADES", "BN-UM-R-ALL-ORDERS", "BN-UM-R-ORDER",
    ]  # fmt: skip
    window = dict(gate.requests[0].params)
    assert window == {
        "endTime": "1790000001000", "limit": "1000", "startTime": "1790000000000",
        "symbol": "BTCUSDT",
    }  # fmt: skip


def test_history_windows_over_seven_days_and_full_pages_are_never_short_results() -> None:
    reader = reads(UM, GoldenGate({"BN-UM-R-ALL-ORDERS": ALL_ORDERS * 1}))
    wide = run(reader.orders_since(BTC_UM, 0, until_ms=7 * 86_400_000, deadline_ns=DEADLINE))
    assert wide.outcome.rule == "read:window_refused"
    backwards = run(reader.orders_since(BTC_UM, 10, until_ms=5, deadline_ns=DEADLINE))
    assert backwards.snapshot is None
    page = [dict(ALL_ORDERS[0], orderId=n) for n in range(100)]
    coin = reads(CM, GoldenGate({"BN-CM-R-ALL-ORDERS": [
        dict(row, symbol="BTCUSD_PERP") for row in page
    ]}))  # fmt: skip
    full = run(coin.orders_since(BTC_CM, 0, until_ms=10, deadline_ns=DEADLINE))
    assert full.outcome.rule == "read:partial_page"
    assert full.snapshot is None


def test_a_repeated_identifier_is_unknown_never_merged() -> None:
    reader = reads(UM, GoldenGate({"BN-UM-R-OPEN-ORDERS": ALL_ORDERS * 2}))
    answer = run(reader.working_orders(None, deadline_ns=DEADLINE))
    assert answer.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert answer.snapshot is None


def test_config_brackets_commission_income_balances_and_forced_orders() -> None:
    bodies = {
        "BN-UM-R-SYMBOL-CONFIG": [
            {"symbol": "BTCUSDT", "marginType": "ISOLATED", "isAutoAddMargin": "false",
             "leverage": 5, "maxNotionalValue": "INF"},
        ],
        "BN-UM-R-ACCOUNT-CONFIG": {"feeTier": 0, "canTrade": True, "canDeposit": True,
                                   "canWithdraw": True, "dualSidePosition": False,
                                   "multiAssetsMargin": False, "tradeGroupId": -1},
        "BN-UM-R-POSITION-SIDE-DUAL": {"dualSidePosition": False},
        "BN-UM-R-MULTI-ASSETS-MARGIN": {"multiAssetsMargin": False},
        "BN-UM-R-LEVERAGE-BRACKET": [{"symbol": "BTCUSDT", "notionalCoef": 1.5, "brackets": [
            {"bracket": 1, "initialLeverage": 125, "notionalCap": 50000, "notionalFloor": 0,
             "maintMarginRatio": 0.004, "cum": 0.0},
            {"bracket": 2, "initialLeverage": 100, "notionalCap": 600000, "notionalFloor": 50000,
             "maintMarginRatio": 0.005, "cum": 50.0},
        ]}],
        "BN-UM-R-COMMISSION-RATE": {"symbol": "BTCUSDT", "makerCommissionRate": "0.0002",
                                    "takerCommissionRate": "0.0004"},
        "BN-UM-R-INCOME": [
            {"symbol": "BTCUSDT", "incomeType": "FUNDING_FEE", "income": "-0.37", "asset": "USDT",
             "info": "", "time": 1_790_000_000_000, "tranId": 991, "tradeId": ""},
            {"symbol": "", "incomeType": "TRANSFER", "income": "100", "asset": "USDT",
             "info": "", "time": 1_790_000_000_001, "tranId": 992, "tradeId": ""},
        ],
        "BN-UM-R-BALANCE": [
            {"accountAlias": "x", "asset": "USDT", "balance": "1000.5",
             "crossWalletBalance": "1000",
             "crossUnPnl": "-2.5", "availableBalance": "990", "maxWithdrawAmount": "990",
             "marginAvailable": True, "updateTime": 1_790_000_000_000},
        ],
        "BN-UM-R-FORCE-ORDERS": [
            {"orderId": 77, "symbol": "BTCUSDT", "status": "FILLED",
             "clientOrderId": "adl_autoclose", "price": "0", "avgPrice": "58000",
             "origQty": "0.010", "executedQty": "0.010", "side": "SELL", "type": "LIMIT",
             "time": 1_790_000_000_000, "updateTime": 1_790_000_000_050},
            {"orderId": 78, "symbol": "BTCUSDT", "status": "EXPIRED",
             "clientOrderId": "autoclose-x", "price": "0", "avgPrice": "0", "origQty": "0.010",
             "executedQty": "0", "side": "SELL", "type": "LIMIT", "time": 1, "updateTime": 2},
        ],
        "BN-UM-R-API-TRADING-STATUS": {"indicators": {}, "updateTime": 1},
    }  # fmt: skip
    reader = reads(UM, GoldenGate(bodies))
    config = run(reader.symbol_config(BTC_UM, deadline_ns=DEADLINE)).snapshot
    assert config is not None
    assert (config.kind, config.leverage, config.margin_type) == (
        ConfigKind.SYMBOL_CONFIG, 5, MarginType.ISOLATED,
    )  # fmt: skip
    account = run(reader.account_config(deadline_ns=DEADLINE)).snapshot
    assert account is not None
    assert (account.dual_side_position, account.multi_assets_margin) == (False, False)
    assert run(reader.position_mode(deadline_ns=DEADLINE)).snapshot is not None
    assert run(reader.asset_mode(deadline_ns=DEADLINE)).snapshot is not None
    status = run(reader.trading_status(BTC_UM, deadline_ns=DEADLINE)).snapshot
    assert status is not None
    assert status.trading_status is not None
    table = run(reader.brackets(BTC_UM, deadline_ns=DEADLINE)).snapshot
    assert table is not None
    assert table.basis is BracketBasis.NOTIONAL
    assert [tier.max_leverage for tier in table.tiers] == [125, 100]
    fees = run(reader.commission(BTC_UM, deadline_ns=DEADLINE)).snapshot
    assert fees is not None
    assert (fees.maker_commission, fees.taker_commission) == (Decimal("0.0002"), Decimal("0.0004"))
    income = run(reader.income_window(1, 2, deadline_ns=DEADLINE)).snapshot
    assert income is not None
    assert [(row.key, row.amount) for row in income] == [
        (BTC_UM, Decimal("-0.37")), (None, Decimal(100)),
    ]  # fmt: skip
    balances = run(reader.balances(deadline_ns=DEADLINE)).snapshot
    assert balances is not None
    assert balances[0].wallet_balance == Decimal("1000.5")
    forced = run(reader.liquidations_since(None, 0, until_ms=10, deadline_ns=DEADLINE)).snapshot
    assert forced is not None
    (adl,) = forced  # the unexecuted row is no execution
    assert (adl.ownership, adl.price, adl.event_time_ms) == (
        Ownership.EXCHANGE_ADL, Decimal(58000), 1_790_000_000_050,
    )  # fmt: skip


def test_coin_m_symbol_config_and_quantity_brackets() -> None:
    bodies = {
        "BN-CM-R-POSITION-RISK": [
            {"symbol": "BTCUSD_PERP", "positionAmt": "0", "entryPrice": "0", "markPrice": "60000",
             "unRealizedProfit": "0", "liquidationPrice": "0", "leverage": "20",
             "maxQty": "100", "marginType": "isolated", "isolatedMargin": "0",
             "isAutoAddMargin": "false", "positionSide": "BOTH", "notionalValue": "0",
             "isolatedWallet": "0", "updateTime": 0, "marginAsset": "BTC"},
            {"symbol": "ETHUSD_PERP", "positionAmt": "0", "leverage": "10", "marginType": "cross",
             "positionSide": "BOTH", "marginAsset": "ETH"},
        ],
        "BN-CM-R-LEVERAGE-BRACKET": [{"symbol": "BTCUSD_PERP", "brackets": [
            {"bracket": 1, "initialLeverage": 125, "qtyCap": 50, "qtylFloor": 0,
             "maintMarginRatio": 0.004, "cum": 0.0},
        ]}],
    }  # fmt: skip
    reader = reads(CM, GoldenGate(bodies))
    config = run(reader.symbol_config(BTC_CM, deadline_ns=DEADLINE)).snapshot
    assert config is not None
    assert (config.leverage, config.margin_type) == (20, MarginType.ISOLATED)
    table = run(reader.brackets(BTC_CM, deadline_ns=DEADLINE)).snapshot
    assert table is not None
    assert table.basis is BracketBasis.QUANTITY
    assert table.max_size == Decimal(50)


def test_the_account_api_restrictions_and_amendment_reads() -> None:
    bodies = {
        "BN-UM-R-ACCOUNT": {"totalWalletBalance": "100", "totalMarginBalance": "100",
                            "availableBalance": "90", "totalUnrealizedProfit": "0",
                            "assets": [{"asset": "USDT", "walletBalance": "100",
                                        "availableBalance": "90", "marginAvailable": True}]},
        "BN-R-API-RESTRICTIONS": {"enableReading": True, "enableWithdrawals": False,
                                  "enableInternalTransfer": False,
                                  "permitsUniversalTransfer": False, "enableFutures": True},
        "BN-UM-R-ORDER-AMENDMENT": [{"amendmentId": 5363, "symbol": "BTCUSDT", "pair": "BTCUSDT",
                                     "orderId": 2007, "clientOrderId": OWN, "time": 1629184560899,
                                     "amendment": {"price": {"before": "30004", "after": "30003.2"},
                                                   "origQty": {"before": "1", "after": "1"},
                                                   "count": 3}}],
    }  # fmt: skip
    reader = reads(UM, GoldenGate(bodies))
    account = run(reader.account(deadline_ns=DEADLINE))
    assert account.value is not None
    assert account.value.total_wallet_balance == Decimal(100)
    restrictions = run(reader.api_restrictions(deadline_ns=DEADLINE))
    assert restrictions.value is not None
    assert restrictions.value.enable_withdrawals is False
    amendments = run(reader.order_amendments(BTC_UM, OWN, deadline_ns=DEADLINE))
    assert amendments.value is not None
    (row,) = amendments.value
    assert (row.price_before, row.price_after, row.count) == (
        Decimal(30004), Decimal("30003.2"), 3,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("body", "rule"),
    [
        ([{"orderId": 1}], "parse:"),
        ("not json", "parse:body_not_json"),
    ],
)
def test_an_unreadable_accepted_body_is_unknown(body: object, rule: str) -> None:
    reader = reads(UM, GoldenGate({"BN-UM-R-OPEN-ORDERS": body}))
    answer = run(reader.working_orders(None, deadline_ns=DEADLINE))
    assert answer.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert answer.outcome.rule.startswith(rule)
    assert answer.snapshot is None


# --- gate outcomes ------------------------------------------------------------------------


def _outcome(**parts: object) -> GateOutcome:
    fields: dict[str, object] = {
        "request_id": "x", "sent": None, "refusal": None, "not_ready": None, "fault_phase": None,
    }  # fmt: skip
    fields.update(parts)
    return GateOutcome(**fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("answer", "kind", "rule"),
    [
        (
            _outcome(
                outcome=GateOutcomeKind.REFUSED,
                refusal=GateRefusal(
                    code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
                ),
            ),
            OutcomeClass.NOT_SENT,
            "read:gate_refused:GUARD.ALLOWLIST",
        ),
        (
            _outcome(
                outcome=GateOutcomeKind.REFUSED,
                refusal=GateRefusal(code=GuardCode.RATE, kind=RefusalKind.RACE, retry_after_ms=100),
            ),
            OutcomeClass.RATE_LIMITED,
            "read:gate_refused:GUARD.RATE",
        ),
        (
            _outcome(outcome=GateOutcomeKind.NOT_READY, not_ready=NotReadyReason.KEY_MISSING),
            OutcomeClass.NOT_SENT,
            "read:gate_not_ready:KEY_MISSING",
        ),
        (
            _outcome(outcome=GateOutcomeKind.FAULT, fault_phase=FaultPhase.CONNECT),
            OutcomeClass.RETRYABLE_FAILURE,
            "transport:connect",
        ),
        (
            _outcome(outcome=GateOutcomeKind.FAULT, fault_phase=FaultPhase.READ),
            OutcomeClass.INDETERMINATE,
            "transport:after_write",
        ),
        (LinkFailureError(LinkPhase.CONNECT, "IO"), OutcomeClass.RETRYABLE_FAILURE, None),
        (LinkFailureError(LinkPhase.READ, "DEADLINE"), OutcomeClass.INDETERMINATE, None),
        (VerbRefusedError("x"), OutcomeClass.NOT_SENT, "read:refused_locally"),
    ],
)
def test_gate_outcomes_classify_without_data(
    answer: object, kind: OutcomeClass, rule: str | None
) -> None:
    reader = reads(UM, AnswerGate(answer))
    result = run(reader.positions(None, deadline_ns=DEADLINE))
    assert result.outcome.outcome_class is kind
    assert result.snapshot is None
    if rule is not None:
        assert result.outcome.rule == rule
    if kind is OutcomeClass.RATE_LIMITED:
        assert result.outcome.retry_after_s == 1


def test_a_venue_rate_answer_and_an_exchange_error_classify_by_the_read_table() -> None:
    limited = reads(UM, AnswerGate(sent("x", {"code": -1003, "msg": "Too many"}, 429)))
    assert run(limited.balances(deadline_ns=DEADLINE)).outcome.outcome_class is (
        OutcomeClass.RATE_LIMITED
    )
    unknown = reads(UM, AnswerGate(sent("x", {"code": -1007, "msg": "Timeout"}, 500)))
    assert run(unknown.balances(deadline_ns=DEADLINE)).outcome.outcome_class is (
        OutcomeClass.INDETERMINATE
    )


def test_native_ownership_recognises_the_exchange_generated_ids() -> None:
    assert native_ownership("autoclose-123") is Ownership.EXCHANGE_LIQUIDATION
    assert native_ownership("adl_autoclose") is Ownership.EXCHANGE_ADL
    assert native_ownership("settlement_autoclose-1") is Ownership.EXCHANGE_SETTLEMENT
    assert native_ownership(OWN) is Ownership.OWN
    assert native_ownership(None) is Ownership.FOREIGN
    assert native_ownership("web_abc") is Ownership.FOREIGN


def test_a_key_of_the_other_segment_is_refused_before_any_read() -> None:
    gate = GoldenGate({})
    reader = reads(UM, gate)
    with pytest.raises(ValueError, match="segment"):
        run(reader.positions(BTC_CM, deadline_ns=DEADLINE))
    assert gate.requests == []


# --- LG-6 and the frame codec ------------------------------------------------------------------


class RecordingLink:
    def __init__(self, sink: list[bytes], answer: object) -> None:
        self.sink = sink
        self.answer = answer
        self.request_id: str | None = None

    async def send(self, body: bytes) -> None:
        self.sink.append(body)
        outer = loads_strict(body)
        assert isinstance(outer, dict)
        payload = outer["payload"]
        assert isinstance(payload, dict)
        self.request_id = str(payload["request_id"])

    async def receive(self) -> bytes:
        assert self.request_id is not None
        outcome = sent(self.request_id, self.answer)
        plain = {
            "fault_phase": None, "not_ready": None, "outcome": "SENT", "refusal": None,
            "request_id": outcome.request_id,
            "sent": {"body": outcome.sent.body if outcome.sent else "", "rate_headers": {},
                     "sign_ts": 1, "status": 200},
        }  # fmt: skip
        return canonical_bytes({"payload": plain, "v": 1, "verb": READ_VERB})

    async def close(self) -> None:
        return None


class RecordingOpener:
    def __init__(self, answer: object) -> None:
        self.frames: list[bytes] = []
        self.answer = answer

    async def open(self, *, deadline_ns: int) -> RecordingLink:
        del deadline_ns
        return RecordingLink(self.frames, self.answer)


def test_lg6_every_reconciliation_read_is_a_gate_read_frame_and_never_a_write() -> None:
    clock = ManualClock(1_790_000_000_000_000_000)
    opener = RecordingOpener([])
    reader = BinanceReconReads(
        scope(UM), reader=SboxGateReader(opener, clock), clock=clock, listing=LISTING
    )
    deadline = clock.monotonic_ns() + 10**9

    async def everything() -> None:
        await reader.working_orders(None, deadline_ns=deadline)
        await reader.working_algos(None, deadline_ns=deadline)
        await reader.positions(None, deadline_ns=deadline)
        await reader.balances(deadline_ns=deadline)
        await reader.income_window(0, 1, deadline_ns=deadline)
        await reader.liquidations_since(None, 0, until_ms=1, deadline_ns=deadline)
        await reader.order_by_client_id(BTC_UM, OWN, deadline_ns=deadline)
        await reader.algo_by_client_id(BTC_UM, OWN, deadline_ns=deadline)

    asyncio.run(everything())
    assert len(opener.frames) == 8
    for frame in opener.frames:
        outer = loads_strict(frame)
        assert isinstance(outer, dict)
        assert outer["verb"] == READ_VERB
        payload = outer["payload"]
        assert isinstance(payload, dict)
        assert set(payload) == {"params", "read_id", "request_id", "segment", "venue"}
        assert "method" not in payload
        assert "path" not in payload
        assert b"gate.write" not in frame
        assert b"signature" not in frame
        assert b"timestamp" not in frame
    # The class holds no write path at all: no writer, licence or live lock seam.
    assert not any(name in vars(reader) for name in ("_writer", "_gate", "_license", "_live_lock"))


def test_the_read_codec_refuses_bad_requests_and_foreign_answers() -> None:
    good = GateReadRequest("rr.USD_M.1", VenueId.BINANCE, "USD_M", "BN-UM-R-ORDER", {"symbol": "B"})
    body = read_request_body(good)
    outer = loads_strict(body)
    assert isinstance(outer, dict)
    assert outer["verb"] == "gate.read"
    makers: tuple[Callable[[], GateReadRequest], ...] = (
        lambda: GateReadRequest("bad id", VenueId.BINANCE, "USD_M", "BN-UM-R-ORDER", {}),
        lambda: GateReadRequest("r", VenueId.BINANCE, "USD_M", "/fapi/v1/order", {}),
        lambda: GateReadRequest("r", VenueId.BINANCE, "USD_M", "BN-UM-R-ORDER", {"a b": "1"}),
        lambda: GateReadRequest("r", VenueId.BINANCE, "USD_M", "BN-UM-R-ORDER", {"x": "1&y=2"}),
        lambda: GateReadRequest(
            "r", VenueId.BINANCE, "USD_M", "BN-UM-R-ORDER", {f"p{n}": "1" for n in range(33)}
        ),
    )
    for bad in makers:
        with pytest.raises(VerbRefusedError):
            bad()
    answer = sent("rr.USD_M.1", [])
    plain = {
        "fault_phase": None, "not_ready": None, "outcome": "SENT", "refusal": None,
        "request_id": "rr.USD_M.1",
        "sent": {"body": "[]", "rate_headers": {}, "sign_ts": 1, "status": 200},
    }  # fmt: skip
    framed = canonical_bytes({"payload": plain, "v": 1, "verb": "gate.read"})
    assert decode_read_answer(framed, "rr.USD_M.1") == answer
    with pytest.raises(VerbRefusedError):
        decode_read_answer(framed, "rr.USD_M.2")
    with pytest.raises(VerbRefusedError):
        decode_read_answer(framed.replace(b'"gate.read"', b'"gate.write"'), "rr.USD_M.1")
    with pytest.raises(VerbRefusedError):
        decode_read_answer(framed + b" ", "rr.USD_M.1")
