"""MV10 and MV18: the OKX key/account read and recon reads through a loopback gate.read.

Every read goes through the REAL SafeBox read builder; M18-2 (one algo ordType skipped in recon)
has its named killing tests here.
"""

import asyncio
from collections.abc import Mapping
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.adapters.cover_support import engine_cover, recon_kind, venue_long
from tests.unit.adapters.gate_face_support import OKX, cid, key, scope
from tests.unit.adapters.read_support import LoopbackReader, fixed, okx_data
from trader.adapters.okx.key_reads import OkxKeyReads
from trader.adapters.okx.recon_reads import ALGO_ORD_TYPES, OkxReconReads
from trader.adapters.okx.trade_face import capabilities
from trader_domain.exchange_models import AlgoStatus, MarginType, OrderStatus
from trader_domain.exchange_models import WorkingType as ObservedWorkingType
from trader_domain.exec_ids import ClientIdRole
from trader_domain.exec_machine import ProtectionReadState
from trader_domain.outcomes import OutcomeClass
from trader_domain.recon_model import ProtectionKind
from trader_domain.venue_keys import KeyVerdict
from trader_domain.venue_models import AlgoType, Tif, VenueAlgo

DEADLINE: Final = 10**15
ENT: Final = cid(ClientIdRole.ENT, OKX)
STP: Final = cid(ClientIdRole.STP, OKX)


def algo_row(ord_type: str, **changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "algoId": f"a-{ord_type}",
        "algoClOrdId": STP,
        "instId": "BTC-USDT-SWAP",
        "ordType": ord_type,
        "side": "sell",
        "sz": "3",
        "slTriggerPx": "",
        "tpTriggerPx": "",
        "slTriggerPxType": "",
        "tpTriggerPxType": "",
        "state": "live",
        "reduceOnly": "true",
        "uTime": "1790000000000",
    }
    return row | changes


def algo_handler(failing: str | None = None) -> LoopbackReader:
    def handler(target: str, params: Mapping[str, str]) -> tuple[int, object]:
        assert target == "/api/v5/trade/orders-algo-pending"
        kind = params["ordType"]
        if kind == failing:
            return 200, okx_data([], code="50013")
        if kind == "conditional":
            return 200, okx_data(
                [
                    algo_row(kind, slTriggerPx="90", slTriggerPxType="mark"),
                    algo_row(kind, algoId="tp", tpTriggerPx="120", tpTriggerPxType="mark"),
                ]
            )
        if kind == "move_order_stop":
            return 200, okx_data([algo_row(kind, callbackRatio="0.015")])
        return 200, okx_data([algo_row(kind, slTriggerPx="80", tpTriggerPx="130")])

    return LoopbackReader(handler)


def recon(reader: LoopbackReader | None) -> OkxReconReads:
    return OkxReconReads(scope(OKX), reader)


def test_m18_2_every_pending_algo_ord_type_is_read() -> None:
    reader = algo_handler()
    result = asyncio.run(recon(reader).working_algos(key(OKX), deadline_ns=DEADLINE))
    assert [request.params["ordType"] for request in reader.calls] == list(ALGO_ORD_TYPES)
    assert reader.refused == []
    assert result.snapshot is not None
    kinds = [algo.algo_type for algo in result.snapshot]
    assert kinds == [
        AlgoType.STOP_MARKET,
        AlgoType.TAKE_PROFIT_MARKET,
        AlgoType.UNKNOWN,
        AlgoType.TRAILING_STOP_MARKET,
        AlgoType.UNKNOWN,
    ]
    stop = result.snapshot[0]
    assert stop.trigger_price == Decimal(90)
    assert stop.working_type is ObservedWorkingType.MARK_PRICE
    assert stop.status is AlgoStatus.NEW
    assert stop.reduce_only is True


@pytest.mark.parametrize("failing", ALGO_ORD_TYPES)
def test_m18_2_one_failed_ord_type_fails_all_working_algos(failing: str) -> None:
    result = asyncio.run(recon(algo_handler(failing)).working_algos(None, deadline_ns=DEADLINE))
    assert result.snapshot is None
    assert result.outcome.outcome_class is OutcomeClass.RETRYABLE_FAILURE


def test_working_orders_follow_pages_and_parse_contracts() -> None:
    def row(order_id: str) -> dict[str, object]:
        return {
            "instId": "BTC-USDT-SWAP",
            "ordId": order_id,
            "clOrdId": ENT,
            "px": "100",
            "sz": "3",
            "ordType": "ioc",
            "side": "buy",
            "state": "partially_filled",
            "accFillSz": "1",
            "avgPx": "100",
            "reduceOnly": "false",
            "uTime": "1790000000000",
        }

    pages = {"": [row(str(n)) for n in range(100)], "99": [row("100")]}
    reader = LoopbackReader(lambda _t, p: (200, okx_data(pages[p.get("after", "")])))
    result = asyncio.run(recon(reader).working_orders(None, deadline_ns=DEADLINE))
    assert result.snapshot is not None
    assert len(result.snapshot) == 101
    order = result.snapshot[0]
    assert (order.tif, order.status, order.executed_quantity) == (
        Tif.IOC,
        OrderStatus.PARTIALLY_FILLED,
        Decimal(1),
    )
    assert reader.calls[0].params == {"instType": "SWAP", "limit": "100"}
    assert reader.calls[1].params["after"] == "99"


def test_positions_are_contracts_in_net_mode_and_balances_usdt() -> None:
    position: dict[str, object] = {
        "instId": "BTC-USDT-SWAP",
        "posSide": "net",
        "pos": "-3",
        "avgPx": "100",
        "markPx": "99",
        "liqPx": "140",
        "lever": "5",
        "mgnMode": "isolated",
        "upl": "0.03",
        "ccy": "USDT",
        "uTime": "1790000000000",
    }
    balance: dict[str, object] = {
        "details": [{"ccy": "USDT", "cashBal": "40", "availBal": "30", "upl": "0.03"}]
    }

    def handler(target: str, _params: Mapping[str, str]) -> tuple[int, object]:
        if target == "/api/v5/account/positions":
            return 200, okx_data([position])
        return 200, okx_data([balance])

    reads = recon(LoopbackReader(handler))
    positions = asyncio.run(reads.positions(key(OKX), deadline_ns=DEADLINE))
    assert positions.snapshot is not None
    (held,) = positions.snapshot
    assert held.signed_quantity == Decimal(-3)
    assert held.margin_type is MarginType.ISOLATED
    balances = asyncio.run(reads.balances(deadline_ns=DEADLINE))
    assert balances.snapshot is not None
    assert balances.snapshot[0].available_balance == Decimal(30)


def test_a_hedge_mode_row_or_foreign_instrument_is_never_data() -> None:
    for row in (
        {"instId": "BTC-USDT-SWAP", "posSide": "long", "pos": "1", "mgnMode": "isolated"},
        {"instId": "ETH-USDT-SWAP", "posSide": "net", "pos": "1", "mgnMode": "isolated"},
    ):
        reader = LoopbackReader(fixed(okx_data([row])))
        result = asyncio.run(recon(reader).positions(key(OKX), deadline_ns=DEADLINE))
        assert result.snapshot is None
        assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE


def config_row(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "perm": "read_only,trade",
        "acctLv": "2",
        "posMode": "net_mode",
        "ctIsoMode": "automatic",
        "type": "0",
        "roleType": "0",
        "ip": "203.0.113.7",
    }
    return row | changes


def test_mv10_one_config_read_gives_the_verdict_and_the_modes() -> None:
    reader = LoopbackReader(lambda _t, _p: (200, okx_data([config_row()])))
    outcome, verdict, modes = asyncio.run(
        OkxKeyReads(reader).config(
            confirmed_read_trade_only=True, trading_locked=False, deadline_ns=DEADLINE
        )
    )
    assert reader.calls[0].target == "/api/v5/account/config"
    assert reader.refused == []
    assert outcome.outcome_class is OutcomeClass.ACCEPTED
    assert verdict is not None
    assert verdict.trade is True
    assert verdict.verdict in {KeyVerdict.PASS, KeyVerdict.WARN}
    assert modes is not None
    assert modes.modes.one_way is True


def test_a_withdraw_key_never_passes_and_a_failed_read_has_no_verdict() -> None:
    reader = LoopbackReader(
        lambda _t, _p: (200, okx_data([config_row(perm="read_only,withdraw,trade")]))
    )
    _, verdict, _ = asyncio.run(
        OkxKeyReads(reader).config(
            confirmed_read_trade_only=True, trading_locked=None, deadline_ns=DEADLINE
        )
    )
    assert verdict is not None
    assert verdict.verdict is KeyVerdict.FAIL
    failed = LoopbackReader(lambda _t, _p: (200, okx_data([], code="50102")))
    outcome, none, modes = asyncio.run(
        OkxKeyReads(failed).config(
            confirmed_read_trade_only=True, trading_locked=None, deadline_ns=DEADLINE
        )
    )
    assert (none, modes) == (None, None)
    assert outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK


# --- MV18 review: our stop is QUANTITY cover (it always carries sz) ---------------------------


def parsed_algo(**changes: object) -> VenueAlgo:
    row = algo_row("conditional", slTriggerPx="90", slTriggerPxType="mark") | changes
    reader = LoopbackReader(
        lambda _t, params: (200, okx_data([row] if params["ordType"] == "conditional" else []))
    )
    result = asyncio.run(recon(reader).working_algos(key(OKX), deadline_ns=DEADLINE))
    assert result.snapshot is not None
    (algo,) = result.snapshot
    return algo


@pytest.mark.parametrize("fraction", [None, ""])
def test_our_stop_counts_as_quantity_cover_for_the_engine(fraction: str | None) -> None:
    changes = {} if fraction is None else {"closeFraction": fraction}
    algo = parsed_algo(**changes)
    assert (algo.close_position, algo.reduce_only, algo.quantity) == (False, True, Decimal(3))
    covered = venue_long(OKX, "BTC-USDT-SWAP", Decimal(3))
    assert engine_cover(algo, covered) == (ProtectionReadState.PROTECTED, Decimal(3))
    larger = venue_long(OKX, "BTC-USDT-SWAP", Decimal(5))
    assert engine_cover(algo, larger) == (ProtectionReadState.UNPROTECTED, Decimal(3))
    assert recon_kind(algo, Decimal(3)) is ProtectionKind.VERIFIED
    assert recon_kind(algo, Decimal(5)) is ProtectionKind.INVALID


def test_close_fraction_one_is_whole_position_and_any_other_value_is_unknown() -> None:
    whole = parsed_algo(closeFraction="1", sz="")
    assert (whole.close_position, whole.quantity) == (True, None)
    odd = parsed_algo(closeFraction="0.5")
    assert odd.close_position is None
    long = venue_long(OKX, "BTC-USDT-SWAP", Decimal(3))
    assert engine_cover(odd, long)[0] is ProtectionReadState.UNPROTECTED


# --- MV18 review: queries by our client id (51016 / async accept are confirmed by id) --------


def order_detail(**changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "instType": "SWAP",
        "instId": "BTC-USDT-SWAP",
        "ordId": "777",
        "clOrdId": ENT,
        "px": "100",
        "sz": "3",
        "ordType": "ioc",
        "side": "buy",
        "state": "filled",
        "accFillSz": "3",
        "avgPx": "100",
        "reduceOnly": "false",
        "uTime": "1790000000000",
    }
    return row | changes


def test_an_order_is_read_by_its_client_id_with_the_get_order_details_read() -> None:
    reader = LoopbackReader(lambda _t, _p: (200, okx_data([order_detail()])))
    found = asyncio.run(recon(reader).order_by_client_id(key(OKX), ENT, deadline_ns=DEADLINE))
    assert reader.refused == []
    assert reader.calls[0].target == "/api/v5/trade/order"
    assert dict(reader.calls[0].params) == {"instId": "BTC-USDT-SWAP", "clOrdId": ENT}
    assert found.outcome.outcome_class is OutcomeClass.ACCEPTED
    order = found.snapshot
    assert order is not None
    assert (order.client_id, order.order_id, order.status) == (ENT, "777", OrderStatus.FILLED)


def test_an_algo_is_read_by_its_client_id_with_the_get_algo_details_read() -> None:
    row = algo_row("conditional", instType="SWAP", slTriggerPx="90", slTriggerPxType="mark")
    reader = LoopbackReader(lambda _t, _p: (200, okx_data([row])))
    found = asyncio.run(recon(reader).algo_by_client_id(key(OKX), STP, deadline_ns=DEADLINE))
    assert reader.refused == []
    assert reader.calls[0].target == "/api/v5/trade/order-algo"
    assert dict(reader.calls[0].params) == {"instId": "BTC-USDT-SWAP", "algoClOrdId": STP}
    algo = found.snapshot
    assert algo is not None
    assert (algo.client_id, algo.algo_type, algo.close_position) == (
        STP,
        AlgoType.STOP_MARKET,
        False,
    )


def test_an_id_okx_does_not_hold_is_a_state_conflict_with_its_code() -> None:
    reader = LoopbackReader(
        lambda _t, _p: (200, {"code": "51603", "msg": "Order does not exist", "data": []})
    )
    reads = recon(reader)
    for found in (
        asyncio.run(reads.order_by_client_id(key(OKX), ENT, deadline_ns=DEADLINE)),
        asyncio.run(reads.algo_by_client_id(key(OKX), STP, deadline_ns=DEADLINE)),
    ):
        assert found.snapshot is None
        assert found.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        assert found.outcome.rule == "read:not_found"
        assert found.outcome.exchange_code == 51603


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [order_detail(), order_detail(ordId="778")],
        [order_detail(clOrdId=cid(ClientIdRole.RED, OKX))],
        [order_detail(instId="ETH-USDT-SWAP")],
        [order_detail(instType="FUTURES")],
    ],
)
def test_a_by_id_answer_that_is_not_exactly_our_order_is_never_data(
    rows: list[dict[str, object]],
) -> None:
    reader = LoopbackReader(lambda _t, _p: (200, okx_data(rows)))
    found = asyncio.run(recon(reader).order_by_client_id(key(OKX), ENT, deadline_ns=DEADLINE))
    assert found.snapshot is None
    assert found.outcome.outcome_class is OutcomeClass.INDETERMINATE


def test_the_face_declares_the_algo_query_by_id_it_now_has() -> None:
    assert capabilities(scope(OKX)).algo_query_by_id is True
    assert callable(OkxReconReads.order_by_client_id)
    assert callable(OkxReconReads.algo_by_client_id)
