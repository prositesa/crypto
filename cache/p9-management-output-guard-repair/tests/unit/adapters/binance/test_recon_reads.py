"""P5 E8 BinanceReconReads: every signed read of PLAN 4.5 through the keyless gate.read.

The reader is driven three ways: through a gate double that builds each request with the SafeBox
allow-list itself (``trader_safebox.venues.build_read``: the core request is one the gate
accepts, a READ row, GET) and answers from P5 E6's FakeBinance; through golden DOC-shaped bodies
for the reads FakeBinance does not model; and through the real frame codec (``SboxGateReader``)
on a recording link, which shows that core only ever sends gate.read frames (LG-6: no gate.write
is even possible from this class).
"""

import asyncio
import inspect
import json
from collections.abc import Callable, Coroutine, Mapping
from decimal import Decimal
from typing import Any, cast
from urllib.parse import parse_qsl

import pytest

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.fixtures import algo_request, order_request, world
from tests.contract.venue.wire_facts import WireRequest
from tests.safebox.gate.fakes import own_id
from trader.adapters.base.sbox_verbs import (
    READ_VERB,
    FrameLink,
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    StreamLink,
    VerbRefusedError,
    decode_read_answer,
    read_request_body,
)
from trader.adapters.binance import recon_reads as recon_reads_module
from trader.adapters.binance.recon_reads import (
    ALGO_PAGE,
    ALGO_ROW_BYTES,
    INCOME_PAGE,
    INCOME_ROW_BYTES,
    ORDER_PAGE,
    ORDER_ROW_BYTES,
    READ_BODY_CAP_BYTES,
    SEGMENT_PROFILES,
    TRADE_PAGE,
    TRADE_ROW_BYTES,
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
from trader_domain.venue_models import ConfigKind, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId, venue_of
from trader_safebox import venues
from trader_safebox.gate.server import RESPONSE_BODY_CAP_BYTES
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


def _position_facts_body(symbol: str = "BTCUSDT", wallet: str = "500") -> dict[str, object]:
    """V3 parser DATA with no margin/leverage field; never account authority."""
    return {
        "symbol": symbol,
        "positionSide": "BOTH",
        "positionAmt": "0.01",
        "entryPrice": "60000",
        "markPrice": "60100",
        "unRealizedProfit": "1",
        "liquidationPrice": "20000",
        "notional": "601",
        "marginAsset": "USDT",
        "isolatedWallet": wallet,
        "isolatedMargin": "501",
        "updateTime": 1_790_000_000_000,
    }


def test_positions_facts_preserve_same_parse_and_public_v3_unknowns_once() -> None:
    gate = GoldenGate({"BN-UM-R-POSITION-RISK": [_position_facts_body()]})
    reader = reads(UM, gate)
    result = run(reader.positions(BTC_UM, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert result.snapshot[0].margin_type is MarginType.UNKNOWN
    assert result.snapshot[0].leverage is None
    facts = reader.position_facts(result)
    assert facts is not None
    assert len(facts) == 1
    assert facts[0].isolated_wallet == Decimal(500)
    assert facts[0].isolated_margin == Decimal(501)
    assert facts[0].unrealized_pnl == Decimal(1)
    assert facts[0].margin_type is None
    assert facts[0].leverage is None
    assert reader.position_facts(result) is None
    assert len(gate.requests) == 1  # No extra config/account read or write.


def test_positions_facts_do_not_follow_equal_or_foreign_responses() -> None:
    gate = GoldenGate({"BN-UM-R-POSITION-RISK": [_position_facts_body()]})
    reader = reads(UM, gate)
    other = reads(UM, gate)
    result = run(reader.positions(BTC_UM, deadline_ns=DEADLINE))
    copied = VenueResult(result.outcome, result.snapshot)
    foreign = run(other.positions(BTC_UM, deadline_ns=DEADLINE))
    assert copied == result
    assert copied is not result
    assert reader.position_facts(copied) is None
    assert reader.position_facts(foreign) is None
    assert reader.position_facts(result) is not None
    assert other.position_facts(foreign) is not None


def test_positions_facts_keep_overlapping_original_responses_separate() -> None:
    async def scenario() -> None:
        release = asyncio.Event()

        class OverlappingGate:
            def __init__(self) -> None:
                self.calls = 0

            async def read(self, query: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
                assert deadline_ns == DEADLINE
                self.calls += 1
                number = self.calls
                venues.build_read(Venue.BINANCE, query.segment, query.read_id, dict(query.params))
                if number == 1:
                    await release.wait()
                else:
                    release.set()
                return sent(query.request_id, [_position_facts_body(wallet=str(number * 111))])

        gate = OverlappingGate()
        reader = reads(UM, gate)
        first, second = await asyncio.gather(
            reader.positions(BTC_UM, deadline_ns=DEADLINE),
            reader.positions(BTC_UM, deadline_ns=DEADLINE),
        )
        first_facts, second_facts = reader.position_facts(first), reader.position_facts(second)
        assert first_facts is not None
        assert second_facts is not None
        assert first_facts[0].isolated_wallet == Decimal(111)
        assert second_facts[0].isolated_wallet == Decimal(222)
        assert gate.calls == 2

    run(scenario())


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_positions_facts_use_only_the_original_read_deadline(offset: int) -> None:
    clock = ManualClock(1_790_000_000_000_000_000, 100)
    gate = GoldenGate({"BN-UM-R-POSITION-RISK": [_position_facts_body()]})
    reader = reads(UM, gate, clock)
    result = run(reader.positions(BTC_UM, deadline_ns=200))
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    clock.advance_ns(100 + offset)
    assert (reader.position_facts(result) is not None) is (offset < 0)
    assert result.snapshot is not None  # Original immutable read classification unchanged.


@pytest.mark.parametrize("fault", ["backward", "error", "bool"])
def test_positions_facts_never_restore_after_unknown_clock(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    clock = ManualClock(1_790_000_000_000_000_000, 100)
    reader = reads(UM, GoldenGate({"BN-UM-R-POSITION-RISK": [_position_facts_body()]}), clock)
    result = run(reader.positions(BTC_UM, deadline_ns=200))

    def bad_clock() -> int:
        if fault == "error":
            raise ValueError("DATA clock unavailable")
        return True if fault == "bool" else 99

    monkeypatch.setattr(clock, "monotonic_ns", bad_clock)
    assert reader.position_facts(result) is None
    monkeypatch.setattr(clock, "monotonic_ns", lambda: 100)
    assert reader.position_facts(result) is None


@pytest.mark.parametrize("answer", ["parse", "duplicate", "empty", "filtered", "hedged"])
def test_new_positions_response_never_borrows_an_earlier_parse(answer: str) -> None:
    gate = GoldenGate({"BN-UM-R-POSITION-RISK": [_position_facts_body()]})
    reader = reads(UM, gate)
    earlier = run(reader.positions(BTC_UM, deadline_ns=DEADLINE))
    row = _position_facts_body("ETHUSDT" if answer == "filtered" else "BTCUSDT", "999")
    if answer == "parse":
        row["positionAmt"] = "not-a-number"
    elif answer == "hedged":
        row["positionSide"] = "LONG"
    body = [] if answer == "empty" else [row, row] if answer == "duplicate" else [row]
    gate.bodies["BN-UM-R-POSITION-RISK"] = body
    current = run(reader.positions(BTC_UM, deadline_ns=DEADLINE))
    facts = reader.position_facts(current)
    if answer in {"empty", "filtered"}:
        assert current.snapshot == ()
        assert facts == ()
    else:
        assert current.snapshot is None
        assert facts is None
        assert current.outcome.outcome_class is OutcomeClass.INDETERMINATE
    original = reader.position_facts(earlier)
    assert original is not None
    assert original[0].isolated_wallet == Decimal(500)


def test_positions_facts_refuse_rebinding_of_the_original_result() -> None:
    reader = reads(UM, GoldenGate({"BN-UM-R-POSITION-RISK": [_position_facts_body()]}))
    result = run(reader.positions(BTC_UM, deadline_ns=DEADLINE))
    # Explicit DTO tampering only; no native process/receipt/permission is forged.
    object.__setattr__(result, "snapshot", ())
    assert reader.position_facts(result) is None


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
    assert (um.coin, cm.coin) == (False, True)


# --- pages under sbox's gate.read body cap -------------------------------------------------------

LONG_ID = "x" * 36


def compact(value: object) -> str:
    """JSON as Binance sends it: no spaces after separators."""
    return json.dumps(value, separators=(",", ":"))


BIG = "123456789012.12345678"


def max_order_row(n: int, symbol: str = "BTCUSDT") -> dict[str, object]:
    """The largest documented order row (BX-ORD-05, every field, a 36-char client id)."""
    return {
        "avgPrice": BIG, "clientOrderId": f"{LONG_ID[:-6]}{n:06d}", "cumQuote": BIG,
        "executedQty": "0", "orderId": 9_000_000_000_000 + n, "origQty": BIG,
        "origType": "TRAILING_STOP_MARKET", "price": BIG, "reduceOnly": False, "side": "BUY",
        "positionSide": "BOTH", "status": "NEW", "stopPrice": BIG, "closePosition": False,
        "symbol": symbol, "time": 1_790_000_000_000, "timeInForce": "GTC",
        "type": "TRAILING_STOP_MARKET", "activatePrice": BIG, "priceRate": "0.3",
        "updateTime": 1_790_000_000_000, "workingType": "CONTRACT_PRICE", "priceProtect": False,
        "priceMatch": "NONE", "selfTradePreventionMode": "EXPIRE_MAKER",
        "goodTillDate": 1_790_000_000_000, "pair": symbol, "cumBase": BIG,
    }  # fmt: skip


def max_algo_row(n: int) -> dict[str, object]:
    """The largest documented algo row (BX-ALG-07, every field)."""
    return {
        "algoId": 9_000_000_000_000 + n, "clientAlgoId": f"{LONG_ID[:-6]}{n:06d}",
        "algoType": "CONDITIONAL", "orderType": "TAKE_PROFIT", "symbol": "BTCUSDT",
        "side": "SELL", "positionSide": "BOTH", "timeInForce": "GTC", "quantity": BIG,
        "algoStatus": "NEW", "actualOrderId": "", "actualPrice": BIG, "actualQty": BIG,
        "triggerPrice": BIG, "price": BIG, "icebergQuantity": BIG, "tpTriggerPrice": BIG,
        "tpPrice": BIG, "slTriggerPrice": BIG, "slPrice": BIG, "tpOrderType": "",
        "selfTradePreventionMode": "EXPIRE_MAKER", "workingType": "CONTRACT_PRICE",
        "priceMatch": "NONE", "closePosition": False, "priceProtect": False,
        "reduceOnly": False, "activatePrice": BIG, "callbackRate": "0.3",
        "createTime": 1_790_000_000_000, "updateTime": 1_790_000_000_000,
        "triggerTime": 1_790_000_000_000, "goodTillDate": 1_790_000_000_000,
    }  # fmt: skip


def max_trade_row(n: int) -> dict[str, object]:
    return {
        "buyer": False, "commission": "-" + BIG, "commissionAsset": "USDT",
        "id": 9_000_000_000_000 + n, "maker": False, "orderId": 9_000_000_000_000 + n,
        "price": BIG, "qty": BIG, "quoteQty": BIG, "realizedPnl": "-" + BIG, "side": "SELL",
        "positionSide": "BOTH", "symbol": "BTCUSD_PERP", "time": 1_790_000_000_000,
        "pair": "BTCUSD", "marginAsset": "BTC", "baseQty": BIG,
    }  # fmt: skip


def max_income_row(n: int) -> dict[str, object]:
    return {
        "symbol": "BTCUSD_PERP", "incomeType": "INSURANCE_CLEAR", "income": "-" + BIG,
        "asset": "USDT", "info": "AUTO_EXCHANGE", "time": 1_790_000_000_000,
        "tranId": 9_000_000_000_000 + n, "tradeId": str(9_000_000_000_000 + n),
    }  # fmt: skip


@pytest.mark.parametrize(
    ("row", "budget", "page", "venue_max"),
    [
        (max_order_row, ORDER_ROW_BYTES, ORDER_PAGE, 100),  # COIN-M allOrders/forceOrders: 100
        (max_algo_row, ALGO_ROW_BYTES, ALGO_PAGE, 1000),
        (max_trade_row, TRADE_ROW_BYTES, TRADE_PAGE, 1000),
        (max_income_row, INCOME_ROW_BYTES, INCOME_PAGE, 1000),
    ],
)
def test_a_full_page_of_the_largest_documented_rows_fits_under_the_gate_read_cap(
    row: Callable[[int], dict[str, object]], budget: int, page: int, venue_max: int
) -> None:
    assert READ_BODY_CAP_BYTES == RESPONSE_BODY_CAP_BYTES  # sbox's cap, mirrored in core
    assert len(compact(row(1))) <= budget
    assert page * (budget + 1) + 2 <= READ_BODY_CAP_BYTES
    assert len(compact([row(n) for n in range(page)])) <= READ_BODY_CAP_BYTES
    assert 1 <= page <= venue_max


async def _windowed(reader: BinanceReconReads, name: str) -> Any:
    since, until = 1_790_000_000_000, 1_790_000_001_000
    if name == "orders":
        return await reader.orders_since(BTC_UM, since, until_ms=until, deadline_ns=DEADLINE)
    if name == "algos":
        return await reader.algos_since(BTC_UM, since, until_ms=until, deadline_ns=DEADLINE)
    if name == "forced":
        return await reader.liquidations_since(None, since, until_ms=until, deadline_ns=DEADLINE)
    if name == "income":
        return await reader.income_window(1, 2, deadline_ns=DEADLINE)
    return await reader.fills_since(BTC_UM, since, until_ms=until, deadline_ns=DEADLINE)


def test_a_full_page_of_every_windowed_read_is_partial_and_one_less_is_complete() -> None:
    def trade(n: int) -> dict[str, object]:
        return {**max_trade_row(n), "symbol": "BTCUSDT", "orderId": 11}

    def income(n: int) -> dict[str, object]:
        return {**max_income_row(n), "symbol": "BTCUSDT"}

    cases: list[tuple[str, Callable[[int], dict[str, object]], int, str]] = [
        ("BN-UM-R-ALL-ORDERS", max_order_row, ORDER_PAGE, "orders"),
        ("BN-UM-R-ALL-ALGO-ORDERS", max_algo_row, ALGO_PAGE, "algos"),
        ("BN-UM-R-FORCE-ORDERS", max_order_row, ORDER_PAGE, "forced"),
        ("BN-UM-R-INCOME", income, INCOME_PAGE, "income"),
        ("BN-UM-R-USER-TRADES", trade, TRADE_PAGE, "fills"),
    ]
    for row_id, row, page, name in cases:
        for count, partial in ((page, True), (page - 1, False)):
            bodies: dict[str, object] = {row_id: [row(n) for n in range(1, count + 1)]}
            bodies["BN-UM-R-ALL-ORDERS"] = bodies.get(
                "BN-UM-R-ALL-ORDERS", [{**max_order_row(11), "orderId": 11}]
            )
            gate = GoldenGate(bodies)
            answer = run(_windowed(reads(UM, gate), name))
            if partial:
                assert answer.outcome.rule == "read:partial_page", (name, count)
                assert answer.snapshot is None
            else:
                assert answer.outcome.outcome_class is OutcomeClass.ACCEPTED, (name, answer)
            assert dict(gate.requests[0].params)["limit"] == str(page)


# --- FakeBinance through the allow-list gate ----------------------------------------------------


def test_order_algo_working_and_positions_through_the_gate_from_fakebinance() -> None:
    venue, clock = world()
    placed = venue.handle(order_request(client_id="fixture-order-one"))
    assert placed.status == 200
    assert venue.handle(algo_request(client_id="fixture-algo-one")).status == 200
    venue.seed_position("fapi", "BTCUSDT", "0.010", entry_price="60000")
    venue.set_prices("fapi", "BTCUSDT", mark="60100", contract="60100")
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
    assert (row.mark_price, row.unrealized_pnl) == (Decimal(60100), Decimal(1))
    assert {request.read_id for request in gate.requests} == {
        "BN-UM-R-ORDER", "BN-UM-R-ALGO-ORDER", "BN-UM-R-OPEN-ORDERS",
        "BN-UM-R-OPEN-ALGO-ORDERS", "BN-UM-R-POSITION-RISK",
    }  # fmt: skip
    assert [built.path for built in gate.built][-1] == "/fapi/v3/positionRisk"
    assert all(request.venue is VenueId.BINANCE for request in gate.requests)
    assert len({request.request_id for request in gate.requests}) == len(gate.requests)


def test_coin_m_positions_ask_for_the_pair_never_a_symbol_and_filter_locally() -> None:
    venue, clock = world()
    venue.seed_position("dapi", "BTCUSD_PERP", "3", entry_price="60000")
    venue.set_prices("dapi", "BTCUSD_PERP", mark="60000", contract="60000")
    gate = AllowListGate(venue)
    reader = reads(CM, gate, clock)
    positions = run(reader.positions(BTC_CM, deadline_ns=DEADLINE))
    assert positions.snapshot is not None, positions.outcome
    (row,) = positions.snapshot
    assert row.signed_quantity == Decimal(3)
    assert row.margin_asset == "BTC"
    assert (row.leverage, row.margin_type) == (20, MarginType.ISOLATED)  # dapi rows carry both
    assert dict(gate.requests[0].params) == {"pair": "BTCUSD"}  # a few rows, not the listing
    assert gate.built[0].path == "/dapi/v1/positionRisk"
    everything = run(reader.positions(None, deadline_ns=DEADLINE))
    assert everything.snapshot is not None
    assert dict(gate.requests[1].params) == {}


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
     "avgPrice": "60000", "timeInForce": "GTC", "reduceOnly": False, "closePosition": False,
     "positionSide": "BOTH", "updateTime": 5},
]  # fmt: skip
ORDER_12 = {
    "orderId": 12, "symbol": "BTCUSDT", "clientOrderId": "autoclose-1790000000", "side": "SELL",
    "type": "LIQUIDATION", "status": "FILLED", "origQty": "0.010", "executedQty": "0.010",
    "price": "0", "avgPrice": "61000", "timeInForce": "IOC", "reduceOnly": True,
    "closePosition": False, "positionSide": "BOTH",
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
        "endTime": "1790000001000", "limit": str(TRADE_PAGE), "startTime": "1790000000000",
        "symbol": "BTCUSDT",
    }  # fmt: skip


def test_native_fake_fill_joins_its_actual_order_through_all_orders() -> None:
    """Actual placement/fill plus the real adapter join; no golden fill or CID."""
    venue, clock = world()
    client = own_id("ent", 1)
    assert venue.handle(order_request(client_id=client)).status == 200
    (original,) = tuple(venue.orders.values())
    clock.advance_ns(1_000_000)
    venue.fill(original.identity, "0.01", "60000", commission="0.24", commission_asset="USDT")
    gate = AllowListGate(venue)
    reader = reads(UM, gate, clock)
    end = clock.now_utc_ns() // 1_000_000
    result = run(
        reader.fills_since(BTC_UM, original.created_ms, until_ms=end, deadline_ns=DEADLINE)
    )
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert result.snapshot is not None
    (fill,) = result.snapshot
    assert fill.client_id == original.client_id == client
    assert fill.order_id == str(original.identity)
    assert fill.trade_id == str(venue.fills[0]["id"])
    assert fill.ownership is Ownership.OWN
    assert fill.quantity == Decimal("0.01")
    assert fill.commission == Decimal("0.24")
    assert fill.commission_asset == "USDT"
    assert [request.read_id for request in gate.requests] == [
        "BN-UM-R-USER-TRADES",
        "BN-UM-R-ALL-ORDERS",
    ]
    assert [request.path for request in gate.built] == ["/fapi/v1/userTrades", "/fapi/v1/allOrders"]
    assert dict(gate.requests[1].params) == {
        "symbol": "BTCUSDT",
        "startTime": str(original.created_ms),
        "endTime": str(end),
        "limit": str(ORDER_PAGE),
    }
    assert len(venue.orders) == len(venue.fills) == 1
    assert sum(row.method == "POST" for row in venue.log) == 1


def test_fake_fapi_all_orders_uses_retained_creation_window_and_limit() -> None:
    """Window and page selection never manufacture a different order body."""
    venue, clock = world()
    assert venue.handle(order_request(client_id="history-first")).status == 200
    (first,) = tuple(venue.orders.values())
    clock.advance_ns(1_000_000)
    assert venue.handle(order_request(client_id="history-second")).status == 200
    first, second = tuple(venue.orders.values())
    cases: tuple[tuple[int, int, int, list[dict[str, object]]], ...] = (
        (first.created_ms, first.created_ms, 10, [first.body()]),
        (second.created_ms, second.created_ms, 10, [second.body()]),
        (first.created_ms, second.created_ms, 1, [first.body()]),
        (second.created_ms + 1, second.created_ms + 1, 10, []),
    )
    before = tuple(order.body() for order in venue.orders.values())
    for start, end, limit, expected in cases:
        reply = venue.handle(
            WireRequest(
                "GET",
                "/fapi/v1/allOrders",
                (
                    ("symbol", "BTCUSDT"),
                    ("startTime", str(start)),
                    ("endTime", str(end)),
                    ("limit", str(limit)),
                ),
            )
        )
        assert reply.status == 200
        assert reply.json() == expected
    assert tuple(order.body() for order in venue.orders.values()) == before


def test_history_windows_over_seven_days_and_full_pages_are_never_short_results() -> None:
    reader = reads(UM, GoldenGate({"BN-UM-R-ALL-ORDERS": ALL_ORDERS * 1}))
    wide = run(reader.orders_since(BTC_UM, 0, until_ms=7 * 86_400_000, deadline_ns=DEADLINE))
    assert wide.outcome.rule == "read:window_refused"
    backwards = run(reader.orders_since(BTC_UM, 10, until_ms=5, deadline_ns=DEADLINE))
    assert backwards.snapshot is None
    page = [dict(ALL_ORDERS[0], orderId=n) for n in range(1, ORDER_PAGE + 1)]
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
             "reduceOnly": False, "closePosition": False, "positionSide": "BOTH",
             "timeInForce": "IOC", "time": 1_790_000_000_000, "updateTime": 1_790_000_000_050},
            {"orderId": 78, "symbol": "BTCUSDT", "status": "EXPIRED",
             "clientOrderId": "autoclose-x", "price": "0", "avgPrice": "0", "origQty": "0.010",
             "executedQty": "0", "side": "SELL", "type": "LIMIT", "reduceOnly": False,
             "closePosition": False, "positionSide": "BOTH", "time": 1, "updateTime": 2},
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
            {"symbol": "ETHUSD_PERP", "positionAmt": "0", "entryPrice": "0", "markPrice": "3000",
             "unRealizedProfit": "0", "liquidationPrice": "0", "leverage": "10",
             "marginType": "cross", "positionSide": "BOTH", "notionalValue": "0",
             "updateTime": 0, "marginAsset": "ETH"},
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
    amendments = run(reader.order_revisions(BTC_UM, OWN, deadline_ns=DEADLINE))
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


def test_gate_read_keeps_owned_exchange_observation_at_receive_before_close() -> None:
    """A close that advances the clock must not restamp the earlier read receipt."""
    from tests.unit.risk.test_owned_clock_source import (  # noqa: PLC0415 -- Real clock owner fixture.
        MS,
        ControlledClock,
        ControlledSource,
        _empty,
        _install,
    )
    from trader.admin.ctl.clock_service import _OwnedExchangeTime  # noqa: PLC0415

    clock = ControlledClock()
    source = ControlledSource(clock)
    repository = _empty(clock, source)
    _install(repository)
    owner = repository.clock_source()
    observer = _OwnedExchangeTime(owner, clock)
    source.forbid = True
    received_mono, received_utc = clock.mono, clock.utc
    expected = owner.capture().snapshot.project(
        host_utc_ns=received_utc, monotonic_ns=received_mono
    )

    class AdvancingLink(RecordingLink):
        async def close(self) -> None:
            clock.mono += 5 * MS
            clock.utc += 5 * MS

    class AdvancingOpener(RecordingOpener):
        async def open(self, *, deadline_ns: int) -> RecordingLink:
            assert deadline_ns > clock.mono
            return AdvancingLink(self.frames, self.answer)

    opener = AdvancingOpener([])
    gate = SboxGateReader(opener, clock)
    request = GateReadRequest("receipt.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ALGO-ORDERS", {})

    async def run_once() -> None:
        observed_read = getattr(gate, "read_observed", None)
        if observed_read is None:
            outcome = await gate.read(request, deadline_ns=clock.mono + 1_000 * MS)
            observation = observer.observe()
        else:
            receipt = await observed_read(
                request, deadline_ns=clock.mono + 1_000 * MS, observer=observer
            )
            outcome, observation = receipt.outcome, receipt.observation
        assert outcome.request_id == request.request_id
        assert observation.source is VenueId.BINANCE
        assert observation.point == expected
        assert observation.point.monotonic_ns == received_mono
        assert clock.mono == received_mono + 5 * MS
        assert gate.connections == 0

    asyncio.run(run_once())
    assert len(opener.frames) == 1


def test_gate_read_without_clock_sample_retains_completed_reply() -> None:
    """An unavailable offset is an original UNKNOWN point, not a failed read."""
    from tests.unit.risk.test_owned_clock_source import (  # noqa: PLC0415 -- Real clock owner fixture.
        MS,
        ControlledClock,
        ControlledSource,
        _empty,
    )
    from trader.admin.ctl.clock_service import _OwnedExchangeTime  # noqa: PLC0415

    clock = ControlledClock()
    source = ControlledSource(clock)
    observer = _OwnedExchangeTime(_empty(clock, source).clock_source(), clock)
    source.forbid = True
    opener = RecordingOpener([])
    gate = SboxGateReader(opener, clock)
    request = GateReadRequest("unknown.1", VenueId.BINANCE, "USD_M", "BN-UM-R-POSITION-RISK", {})
    deadline = clock.mono + 1_000 * MS

    async def run_once() -> None:
        receipt = await gate.read_observed(request, deadline_ns=deadline, observer=observer)
        assert receipt.request is request
        assert receipt.outcome.request_id == request.request_id
        assert receipt.outcome.sent is not None
        assert receipt.deadline_ns == deadline
        assert receipt.observation is not None
        assert receipt.observation.point.selected_sample is None
        assert receipt.observation.point.estimate.offset_ns is None
        assert gate.connections == 0

    asyncio.run(run_once())
    assert len(opener.frames) == 1


def test_cancel_after_frame_retains_reply_and_native_close(  # noqa: PLR0915 -- One receive/close lifecycle.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cancelled read keeps its completed receipt while the actual channel retires."""
    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415
    from tests.unit.risk.test_owned_clock_source import (  # noqa: PLC0415 -- Actual clock owner.
        MS,
        ControlledClock,
        ControlledSource,
        _empty,
        _install,
    )
    from trader.adapters.base.sbox_client import ChannelLimits, ImagePeerPin, PeerMode  # noqa: PLC0415
    from trader.admin.ctl.clock_service import _OwnedExchangeTime  # noqa: PLC0415
    from trader.sys.service import sbox_channel  # noqa: PLC0415

    clock = ControlledClock()
    source = ControlledSource(clock)
    repository = _empty(clock, source)
    _install(repository)
    observer = _OwnedExchangeTime(repository.clock_source(), clock)
    source.forbid = True
    monkeypatch.setattr(sbox_channel._PurposeLink, "_check", lambda _self: None)

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        class Writer:
            def close(self) -> None:
                pass

            async def wait_closed(self) -> None:
                entered.set()
                await release.wait()

        class Endpoint:
            closed = False

            def close(self) -> None:
                self.closed = True

        owner = sbox_channel.NativeReadOpener(clock, profile_source=None, purpose="gate.read")
        writer, endpoint = Writer(), Endpoint()
        policy = sbox_channel._policy_body()
        frame_ms, cap = policy["frame_deadline_ms"], policy["max_frame_bytes"]
        assert type(frame_ms) is int
        assert type(cap) is int
        deadline = clock.mono + FUNCTIONAL_JOURNAL_WAIT_MS * MS
        link = sbox_channel._PurposeLink(
            owner,
            asyncio.StreamReader(),
            cast("asyncio.StreamWriter", writer),
            cast("sbox_channel._Endpoint", endpoint),
            ImagePeerPin(PeerMode.UID, 1010),
            ChannelLimits(frame_ms, frame_ms, cap),
            deadline,
            guard_facts_allowed=False,
        )
        # Close-only unit DATA: _retire uses writer.close/wait_closed and
        # endpoint.close; the substituted frame port implements send/receive/close.
        # The existing _check seam makes no peer/endpoint/native authority claim.
        link._frames = cast("StreamLink", RecordingLink([], []))
        owner._links.add(link)

        class Opener:
            async def open(self, *, deadline_ns: int) -> FrameLink:
                assert deadline_ns == deadline
                return link

        gate = SboxGateReader(Opener(), clock)
        request = GateReadRequest(
            "cancel.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ALGO-ORDERS", {}
        )
        task = asyncio.create_task(
            gate.read_observed(request, deadline_ns=deadline, observer=observer)
        )
        receipt = None
        try:
            await asyncio.wait_for(entered.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            task.cancel()
            await asyncio.sleep(0)
            assert link._closing is not None
            if not task.done():
                assert not link._closing.done()
                assert gate.connections == 1
                task.cancel()
                await asyncio.sleep(0)
                assert not task.done()
                assert gate.connections == 1
                release.set()
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await task
            receipt = getattr(cancelled.value, "receipt", None)
        finally:
            release.set()
            await owner.close()
        assert endpoint.closed
        assert owner.release_ready
        assert receipt is not None
        assert receipt.request is request
        assert receipt.outcome.request_id == request.request_id
        assert receipt.observation is not None
        assert receipt.observation.source is VenueId.BINANCE

    asyncio.run(scenario())


def test_cancel_before_frame_never_invents_a_completed_receipt() -> None:
    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415

    async def scenario() -> None:
        clock = ManualClock(1_790_000_000_000_000_000)
        entered = asyncio.Event()

        class WaitingLink(RecordingLink):
            closed = False

            async def receive(self) -> bytes:
                entered.set()
                await asyncio.Future()
                raise AssertionError("unreachable")

            async def close(self) -> None:
                self.closed = True

        link = WaitingLink([], [])

        class Opener:
            async def open(self, *, deadline_ns: int) -> WaitingLink:
                assert deadline_ns > clock.monotonic_ns()
                return link

        gate = SboxGateReader(Opener(), clock)
        request = GateReadRequest(
            "cancel-before.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ALGO-ORDERS", {}
        )
        task = asyncio.create_task(
            gate.read_observed(
                request, deadline_ns=clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            )
        )
        await asyncio.wait_for(entered.wait(), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task.cancel()
        with pytest.raises(asyncio.CancelledError) as cancelled:
            await task
        assert not hasattr(cancelled.value, "receipt")
        assert link.closed
        assert gate.connections == 0

    asyncio.run(scenario())


def test_completed_read_does_not_hide_link_close_failure() -> None:
    class FailingLink(RecordingLink):
        async def close(self) -> None:
            raise RuntimeError("DECLARED_CLOSE_FAILURE")

    class Opener(RecordingOpener):
        async def open(self, *, deadline_ns: int) -> RecordingLink:
            assert deadline_ns > 0
            return FailingLink(self.frames, self.answer)

    clock = ManualClock(1_790_000_000_000_000_000)
    gate = SboxGateReader(Opener([]), clock)
    request = GateReadRequest(
        "close-error.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ALGO-ORDERS", {}
    )
    with pytest.raises(RuntimeError, match="DECLARED_CLOSE_FAILURE"):
        asyncio.run(gate.read_observed(request, deadline_ns=10**9))
    assert gate.connections == 0


def test_close_self_cancel_is_reported_as_unconfirmed_with_receipt() -> None:
    """An internally cancelled close is not successful retirement or caller cancellation."""
    from trader.adapters.base.sbox_verbs import ObservedReadCloseUnconfirmedError  # noqa: PLC0415

    class SelfCancelledLink(RecordingLink):
        received = False
        close_started = False

        async def receive(self) -> bytes:
            answer = await super().receive()
            self.received = True
            return answer

        async def close(self) -> None:
            self.close_started = True
            raise asyncio.CancelledError

    link = SelfCancelledLink([], [])

    class Opener:
        async def open(self, *, deadline_ns: int) -> SelfCancelledLink:
            assert deadline_ns > 0
            return link

    async def scenario() -> None:
        clock = ManualClock(1_790_000_000_000_000_000)
        gate = SboxGateReader(Opener(), clock)
        request = GateReadRequest(
            "close-self-cancel.1", VenueId.BINANCE, "USD_M", "BN-UM-R-OPEN-ALGO-ORDERS", {}
        )
        try:
            await gate.read_observed(request, deadline_ns=10**9)
        except BaseException as error:  # noqa: BLE001 -- Assert the actual cleanup classification.
            failure = error
        else:
            raise AssertionError("self-cancelled close cannot confirm retirement")
        assert link.received
        assert link.close_started
        assert isinstance(failure, ObservedReadCloseUnconfirmedError)
        assert isinstance(failure.__cause__, RuntimeError)
        assert str(failure.__cause__) == "SBOX_READ_CLOSE_CANCELLED"
        receipt = getattr(failure, "receipt", None)
        assert receipt is not None
        assert receipt.request is request
        assert receipt.outcome.request_id == request.request_id

    asyncio.run(scenario())


def test_binance_per_key_receipt_points_survive_recon_combination() -> None:
    """Two actual reads keep distinct original request/point/deadline associations."""
    from pydantic import TypeAdapter  # noqa: PLC0415

    from tests.unit.recon.test_recon_fakebinance import Belief, Corrected  # noqa: PLC0415
    from tests.unit.risk.test_owned_clock_source import (  # noqa: PLC0415 -- Actual clock owner.
        MS,
        ControlledClock,
        ControlledSource,
        _empty,
        _install,
    )
    from trader.admin.ctl.clock_service import _OwnedExchangeTime  # noqa: PLC0415
    from trader.recon.recon import Recon, ReconKeys  # noqa: PLC0415
    from trader_domain.recon_model import CapturedRead  # noqa: PLC0415
    from trader_domain.venue_models import VenueAlgo  # noqa: PLC0415

    clock = ControlledClock()
    source = ControlledSource(clock)
    repository = _empty(clock, source)
    _install(repository)
    observer = _OwnedExchangeTime(repository.clock_source(), clock)
    source.forbid = True

    class AdvancingLink(RecordingLink):
        async def close(self) -> None:
            clock.mono += 5 * MS
            clock.utc += 5 * MS

    class AdvancingOpener(RecordingOpener):
        async def open(self, *, deadline_ns: int) -> RecordingLink:
            assert deadline_ns > clock.mono
            return AdvancingLink(self.frames, self.answer)

    opener = AdvancingOpener([])
    gate = SboxGateReader(opener, clock)
    gate.bind_exchange_clock(observer)
    reader = BinanceReconReads(scope(UM), reader=gate, clock=clock, listing=LISTING)
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={UM: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="receipt-combination",
    )
    started = clock.mono
    deadline = started + 1_000 * MS
    eth = InstrumentKey(UM, "ETHUSDT")

    async def collect() -> None:
        first = await reader.working_algos(BTC_UM, deadline_ns=deadline)
        second = await reader.working_algos(eth, deadline_ns=deadline)
        combined = await recon._combined([first, second])
        captured = CapturedRead(scope(UM), clock.mono, combined, complete=True)
        first_receipt, second_receipt = captured.result.clock_receipts
        assert dict(first_receipt.params) == {"symbol": "BTCUSDT"}
        assert dict(second_receipt.params) == {"symbol": "ETHUSDT"}
        assert first_receipt.request_id != second_receipt.request_id
        assert first_receipt.outcome.request_id == first_receipt.request_id
        assert second_receipt.outcome.request_id == second_receipt.request_id
        assert first_receipt.deadline_mono_ns == deadline
        assert second_receipt.deadline_mono_ns == deadline
        assert first_receipt.observation is not None
        assert second_receipt.observation is not None
        assert first_receipt.observation.point.monotonic_ns == started
        assert second_receipt.observation.point.monotonic_ns == started + 5 * MS
        legacy = VenueResult(captured.result.outcome, captured.result.snapshot)
        codec = TypeAdapter(VenueResult[tuple[VenueAlgo, ...]])
        assert codec.dump_json(captured.result) == codec.dump_json(legacy)

    asyncio.run(collect())
    assert len(opener.frames) == 2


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


# --- one set of field rules: the Phase 2 parsers ------------------------------------------------


def test_the_reader_has_no_parsing_rules_of_its_own_for_rows_phase_2_parses() -> None:
    """Review finding: orders, algos, positions, balances and configuration are parsed by
    parse_orders / parse_account, then mapped; recon_reads keeps no second copy of their rules."""
    source = inspect.getsource(recon_reads_module)
    for gone in ("_opt_flag", "_opt_time", "_opt_enum", "def _margin_type", "def _order(",
                 "def _algo(", "def _position(", "_flag_config"):  # fmt: skip
        assert gone not in source, gone
    for used in ("parse_orders(", "parse_order(", "parse_algo_orders(", "parse_algo_order(",
                 "parse_positions(", "parse_balances(", "parse_symbol_configs(",
                 "parse_account_config(", "parse_position_mode(", "parse_multi_assets_mode(",
                 "parse_commission_rate("):  # fmt: skip
        assert used in source, used


@pytest.mark.parametrize(
    ("row_id", "body", "call"),
    [
        # parse_orders: closePosition and positionSide are required (BX-ORD-05).
        ("BN-UM-R-OPEN-ORDERS", [{k: v for k, v in ALL_ORDERS[0].items() if k != "closePosition"}],
         "working_orders"),
        # parse_account._position_row: markPrice, notional and updateTime are required.
        ("BN-UM-R-POSITION-RISK", [{"symbol": "BTCUSDT", "positionAmt": "1",
                                    "positionSide": "BOTH"}], "positions"),
        # parse_balances: availableBalance is required.
        ("BN-UM-R-BALANCE", [{"asset": "USDT", "balance": "1"}], "balances"),
        # parse_account_config: canTrade and the other documented keys are required.
        ("BN-UM-R-ACCOUNT-CONFIG", {"dualSidePosition": False, "multiAssetsMargin": False},
         "account_config"),
    ],
)  # fmt: skip
def test_rows_the_phase_2_parser_refuses_are_unknown_here_too(
    row_id: str, body: object, call: str
) -> None:
    reader = reads(UM, GoldenGate({row_id: body}))
    method = getattr(reader, call)
    keyless = call in {"balances", "account_config"}
    answer = run(method(deadline_ns=DEADLINE) if keyless else method(None, deadline_ns=DEADLINE))
    assert answer.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert answer.outcome.rule.startswith("parse:")
    assert answer.snapshot is None


def test_a_hedge_mode_row_is_refused_and_algo_specials_follow_parse_orders() -> None:
    hedge = {"symbol": "BTCUSDT", "positionAmt": "1", "positionSide": "LONG", "entryPrice": "1",
             "markPrice": "1", "unRealizedProfit": "0", "liquidationPrice": "0",
             "notional": "1", "updateTime": 1}  # fmt: skip
    hedged = reads(UM, GoldenGate({"BN-UM-R-POSITION-RISK": [hedge]}))
    answer = run(hedged.positions(None, deadline_ns=DEADLINE))
    assert answer.outcome.rule == "parse:positionRisk[0].positionSide"
    close_all = {**max_algo_row(1), "orderType": "STOP_MARKET", "closePosition": True}
    del close_all["quantity"]  # BX-ALG-06: a closePosition order carries no quantity
    trailing = {**max_algo_row(2), "orderType": "TRAILING_STOP_MARKET", "goodTillDate": 0}
    del trailing["triggerPrice"]  # BX-ALG-03: a trailing stop has none
    reader = reads(UM, GoldenGate({"BN-UM-R-OPEN-ALGO-ORDERS": [close_all, trailing]}))
    algos = run(reader.working_algos(None, deadline_ns=DEADLINE)).snapshot
    assert algos is not None
    first, second = algos
    assert (first.quantity, first.close_position) == (None, True)  # absent, never a size
    assert first.good_till_date_ms == 1_790_000_000_000
    assert (second.trigger_price, second.good_till_date_ms) == (None, None)
    plain = {**max_algo_row(3), "orderType": "STOP_MARKET"}
    del plain["triggerPrice"]  # any other algo without a trigger price fails the read
    refusing = reads(UM, GoldenGate({"BN-UM-R-OPEN-ALGO-ORDERS": [plain]}))
    refused = run(refusing.working_algos(None, deadline_ns=DEADLINE))
    assert refused.snapshot is None
    assert refused.outcome.rule.startswith("parse:")
