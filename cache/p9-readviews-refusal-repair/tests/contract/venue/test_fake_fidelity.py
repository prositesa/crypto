"""Independent E6 fidelity witnesses; each parametrized row carries its retained BX citation."""

import copy
import hashlib
import hmac
from collections import deque
from fractions import Fraction
from typing import TypedDict, Unpack

import pytest

from tests.contract.venue.binance_venue import FakeBinance, Order
from tests.contract.venue.faults import Fault, FaultKind, FaultSchedule, WireFaultError
from tests.contract.venue.fidelity_matrix import FidelityCase, all_cases, cases
from tests.contract.venue.fixtures import (
    SYNTHETIC_API,
    SYNTHETIC_MAC,
    algo_request,
    order_request,
    profile,
    request,
    world,
)
from tests.contract.venue.suite import VenueContractSuite, object_body, placed, refused
from tests.contract.venue.wire_facts import (
    ScriptFill,
    WireReply,
    WireRequest,
    encoded,
    json_bytes,
    number,
)


def event_order(event: dict[str, object]) -> dict[str, object]:
    row = event["o"]
    assert isinstance(row, dict)
    return row


def cid(case: FidelityCase) -> str:
    return case.label + " [" + case.citation + "]"


@pytest.mark.parametrize("case", cases("cid_bad"), ids=cid)
def test_client_id_refusals(case: FidelityCase) -> None:
    venue, _ = world()
    refused(venue, order_request(newClientOrderId=case.value), case.expected)


@pytest.mark.parametrize("case", cases("cid_good"), ids=cid)
def test_client_id_boundaries(case: FidelityCase) -> None:
    venue, _ = world()
    placed(venue, order_request(newClientOrderId=case.value))
    assert venue.log[-1].client_id == case.value


@pytest.mark.parametrize("case", cases("decimal_bad"), ids=cid)
def test_wire_quantities_are_not_normalized(case: FidelityCase) -> None:
    venue, _ = world()
    refused(venue, order_request(quantity=case.value), case.expected)


@pytest.mark.parametrize("case", cases("filter"), ids=cid)
def test_captured_filters_bite(case: FidelityCase) -> None:
    venue, _ = world()
    if case.label == "notional":
        venue.set_prices("fapi", "BTCUSDT", mark="1000", contract="1000")
    field, value = case.value.split(":", 1)
    params = dict(order_request().params)
    params[field] = value
    if field == "timeInForce":
        params["price"] = "60100"
    refused(venue, request("POST", "order", params), case.expected)


@pytest.mark.parametrize("case", cases("missing"), ids=cid)
def test_required_order_fields(case: FidelityCase) -> None:
    venue, _ = world()
    params = dict(order_request().params)
    del params[case.value]
    refused(venue, request("POST", "order", params), case.expected)


@pytest.mark.parametrize("case", cases("conditional"), ids=cid)
def test_conditionals_do_not_enter_normal_store(case: FidelityCase) -> None:
    venue, _ = world()
    segment, kind = case.value.split(":")
    refused(venue, order_request(segment=segment, type=kind), case.expected)
    assert not venue.orders
    assert not venue.algos


@pytest.mark.parametrize("case", cases("fault"), ids=cid)
def test_execution_truth_is_independent_of_response(case: FidelityCase) -> None:
    venue, _ = world()
    venue.faults.append(Fault(FaultKind(case.value)))
    raw = order_request()
    if case.value in {"CONNECT_FAIL", "DROP_RESPONSE"}:
        with pytest.raises(WireFaultError) as found:
            venue.handle(raw)
        assert found.value.phase == ("CONNECT" if case.value == "CONNECT_FAIL" else "READ")
    else:
        assert venue.handle(raw).status >= 400
    assert len(venue.orders) == case.expected
    assert venue.log[-1].executed is bool(case.expected)
    assert venue.log[-1].params_sha256 == raw.params_hash
    VenueContractSuite.no_reexecution(venue, "fixture-order-one")


@pytest.mark.parametrize("case", cases("stp"), ids=cid)
def test_stp_expires_selected_orders_without_fill(case: FidelityCase) -> None:
    venue, _ = world()
    maker = placed(venue, order_request(client_id="maker", side="SELL", price="60100"))
    taker = placed(venue, order_request(client_id="taker", selfTradePreventionMode=case.value))
    venue.self_trade(taker, maker)
    expired = [order for order in venue.orders.values() if order.status == "EXPIRED_IN_MATCH"]
    assert len(expired) == case.expected
    assert not venue.positions
    assert not venue.fills
    if case.value == "EXPIRE_TAKER":
        assert venue.orders[taker].status == "EXPIRED_IN_MATCH"
        assert venue.orders[maker].status == "NEW"
    if case.value == "EXPIRE_MAKER":
        assert venue.orders[maker].status == "EXPIRED_IN_MATCH"
        assert venue.orders[taker].status == "NEW"


@pytest.mark.parametrize("case", cases("leverage"), ids=cid)
def test_invalid_leverage_does_not_mutate(case: FidelityCase) -> None:
    venue, _ = world()
    expected = -1102 if not case.value else case.expected
    refused(
        venue, request("POST", "leverage", {"symbol": "BTCUSDT", "leverage": case.value}), expected
    )
    assert not venue.leverages


@pytest.mark.parametrize("case", cases("route"), ids=cid)
def test_unknown_route_is_closed(case: FidelityCase) -> None:
    venue, _ = world()
    refused(venue, WireRequest("GET", case.value, ()), case.expected)


@pytest.mark.parametrize("case", cases("trigger"), ids=cid)
def test_conditional_trigger_lifecycle(case: FidelityCase) -> None:
    venue, _ = world()
    kind, side, trigger = case.value.split(":")
    venue.seed_position(
        "fapi", "BTCUSDT", "0.01" if side == "SELL" else "-0.01", entry_price="60000"
    )
    reply = venue.handle(algo_request(type=kind, side=side, triggerPrice=trigger, price=trigger))
    assert reply.status == 200
    assert not venue.orders
    identity = object_body(reply)["algoId"]
    assert type(identity) is int
    venue.trigger("fapi", "BTCUSDT", mark=trigger, contract=trigger)
    assert venue.algos[identity].status == "TRIGGERED"
    child = venue.algos[identity].child_id
    assert child is not None
    assert venue.orders[child].reduce_only
    statuses = [
        event_order(event)["X"] for event in venue.events["fapi"] if event["e"] == "ALGO_UPDATE"
    ]
    assert statuses == ["NEW", "TRIGGERING", "TRIGGERED"]


def test_open_duplicate_client_id_is_not_executed_twice() -> None:
    """BX-ORD-03 / F-01."""
    venue, _ = world()
    placed(venue, order_request())
    refused(venue, order_request(), -4116)
    VenueContractSuite.no_reexecution(venue, "fixture-order-one")


def test_query_lag_preserves_truth_and_returns_prior_observation() -> None:
    """BX-ERR / QUERY_LAG / F-03."""
    venue, _ = world()
    identity = placed(venue, order_request())
    venue.fill(identity, "0.005", "60000", commission=None, commission_asset=None)
    venue.faults.append(Fault(FaultKind.QUERY_LAG))
    query = request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(identity)})
    stale = object_body(venue.handle(query))
    fresh = object_body(venue.handle(query))
    assert stale["executedQty"] == "0.00000000"
    assert fresh["executedQty"] == "0.00500000"
    assert venue.orders[identity].executed == Fraction(1, 200)
    assert not venue.log[-1].executed


@pytest.mark.parametrize(("position", "side"), [("0.005", "SELL"), ("-0.005", "BUY")])
def test_reduce_only_clamps_remaining_position(position: str, side: str) -> None:
    """BX-ORD-06 / F-02."""
    venue, _ = world()
    venue.seed_position("fapi", "BTCUSDT", position, entry_price="60000")
    identity = placed(venue, order_request(side=side, reduceOnly="true"))
    venue.fill(identity, "0.01", "60000", commission="0", commission_asset="USDT")
    assert venue.positions["fapi", "BTCUSDT"] == 0
    assert venue.orders[identity].executed == abs(number(position))
    assert venue.log[-1].executed


def test_reduce_only_rechecks_after_foreign_position_flip() -> None:
    """BX-ORD-06 / F-02: placement-time validation alone is insufficient."""
    venue, _ = world()
    venue.seed_position("fapi", "BTCUSDT", "0.01", entry_price="60000")
    identity = placed(venue, order_request(side="SELL", reduceOnly="true"))
    venue.seed_position("fapi", "BTCUSDT", "-0.01", entry_price="60000")
    venue.fill(identity, "0.01", "60000", commission=None, commission_asset=None)
    assert venue.positions["fapi", "BTCUSDT"] == Fraction(-1, 100)
    assert venue.orders[identity].status == "EXPIRED"
    assert not venue.fills


def test_cumulative_filled_quantity_never_decreases() -> None:
    """BX-LIF / F-05."""
    venue, _ = world()
    identity = placed(venue, order_request())
    venue.fill(identity, "0.003", "59000", commission="0.1", commission_asset="USDT")
    venue.fill(identity, "0.007", "60000", commission="0.2", commission_asset="USDT")
    events = [event_order(event) for event in venue.events["fapi"]]
    assert [row["z"] for row in events] == ["0.00000000", "0.00300000", "0.01000000"]
    assert events[-1]["X"] == "FILLED"
    assert events[-1]["ap"] == "59700.00000000"
    assert [row["n"] for row in events[1:]] == ["0.1", "0.2"]
    assert all("sequence" not in row for row in venue.events["fapi"])


def test_inverse_entry_basis_and_realized_pnl_are_exact() -> None:
    """BX-ACC/BX-LIF: explicit synthetic inverse-contract arithmetic, not linear USD arithmetic."""
    venue, _ = world()
    identity = placed(venue, order_request(segment="dapi", quantity="2"))
    venue.fill(identity, "1", "50000", commission=None, commission_asset=None)
    venue.fill(identity, "1", "60000", commission=None, commission_asset=None)
    assert venue.entries["dapi", "BTCUSD_PERP"] == Fraction(600000, 11)
    assert venue.orders[identity].average() == Fraction(600000, 11)
    close = placed(
        venue,
        order_request(
            client_id="inverse-close", segment="dapi", quantity="1", side="SELL", reduceOnly="true"
        ),
    )
    venue.fill(close, "1", "60000", commission="0.000001", commission_asset="BTC")
    assert venue.fills[-1]["realizedPnl"] == "0.00016666"
    assert venue.positions["dapi", "BTCUSD_PERP"] == 1


def test_unknown_entry_basis_and_commission_remain_unknown() -> None:
    """BX-DC-04: absence is not a zero PnL or free fill."""
    venue, _ = world()
    venue.seed_position("fapi", "BTCUSDT", "0.01")
    identity = placed(venue, order_request(side="SELL", reduceOnly="true"))
    venue.fill(identity, "0.01", "61000", commission=None, commission_asset=None)
    event = event_order(venue.events["fapi"][-1])
    assert event["rp"] is None
    assert event["n"] is None
    assert event["N"] is None
    assert venue.fills[-1]["realizedPnl"] is None


@pytest.mark.parametrize("mode", ["PER_FILL", "CUMULATIVE"])
def test_commission_semantics_are_explicit_rv(mode: str) -> None:
    """BX-LIF / N_COMMISSION_SEMANTICS RV, fee asset retained."""
    chosen = profile(n_commission_semantics="PER_FILL" if mode == "PER_FILL" else "CUMULATIVE")
    venue, _ = world(switches=chosen)
    identity = placed(venue, order_request())
    venue.fill(identity, "0.005", "60000", commission="0.1", commission_asset="BNB")
    venue.fill(identity, "0.005", "60000", commission="0.2", commission_asset="BNB")
    last = event_order(venue.events["fapi"][-1])
    assert last["n"] == ("0.2" if mode == "PER_FILL" else "0.30000000")
    assert last["N"] == "BNB"
    assert [fill["commission"] for fill in venue.fills] == ["0.1", "0.2"]


def test_place_cancel_modify_bodies_omit_average_but_query_retains_it() -> None:
    """BX-ORD-05/BX-CXL-01/04."""
    venue, _ = world()
    raw = venue.handle(order_request())
    identity = object_body(raw)["orderId"]
    for leaf_method, params in [
        (
            ("order", "PUT"),
            {
                "symbol": "BTCUSDT",
                "orderId": str(identity),
                "side": "BUY",
                "quantity": "0.02",
                "price": "59800",
                "modifyId": "42",
            },
        ),
        (("order", "DELETE"), {"symbol": "BTCUSDT", "orderId": str(identity)}),
    ]:
        leaf, method = leaf_method
        raw = venue.handle(request(method, leaf, params))
        assert raw.status == 200
        assert "avgPrice" not in object_body(raw)
        assert "cumQuote" not in object_body(raw)
    query = object_body(
        venue.handle(request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(identity)}))
    )
    assert query["modifyId"] == 42
    assert query["status"] == "CANCELED"
    assert "avgPrice" in query
    assert event_order(venue.events["fapi"][-2])["M"] == 42


def test_rejected_modify_leaves_original_order_and_queue_unchanged() -> None:
    """BX-CXL-04."""
    venue, _ = world()
    identity = placed(venue, order_request())
    before = copy.deepcopy(venue.orders[identity])
    refused(
        venue,
        request(
            "PUT",
            "order",
            {
                "symbol": "BTCUSDT",
                "orderId": str(identity),
                "side": "BUY",
                "quantity": "0.02",
                "price": "59800",
                "modifyId": "bad",
            },
        ),
        -1100,
    )
    assert venue.orders[identity] == before


def test_modify_quantity_below_executed_cancels_without_losing_fill() -> None:
    """BX-CXL-04."""
    venue, _ = world()
    identity = placed(venue, order_request())
    venue.fill(identity, "0.005", "60000", commission=None, commission_asset=None)
    reply = venue.handle(
        request(
            "PUT",
            "order",
            {
                "symbol": "BTCUSDT",
                "orderId": str(identity),
                "side": "BUY",
                "quantity": "0.004",
                "price": "59800",
            },
        )
    )
    assert reply.status == 200
    assert object_body(reply)["status"] == "CANCELED"
    assert object_body(reply)["executedQty"] == "0.00500000"


def test_cancel_missing_and_terminal_are_distinct_observations() -> None:
    """BX-CXL-01: neither code invents an execution outcome."""
    venue, _ = world()
    refused(venue, request("DELETE", "order", {"symbol": "BTCUSDT", "orderId": "999"}), -2013)
    identity = placed(venue, order_request())
    query = request("DELETE", "order", {"symbol": "BTCUSDT", "orderId": str(identity)})
    assert venue.handle(query).status == 200
    refused(venue, query, -2011)


def test_ip_weight_is_shared_between_fapi_and_dapi() -> None:
    """BX-RL / F-07."""
    venue, clock = world(ip_limit=2)
    assert venue.handle(request("GET", "time")).status == 200
    assert venue.handle(request("GET", "time", segment="dapi")).status == 200
    assert venue.handle(request("GET", "time")).status == 429
    assert venue.handle(request("GET", "time", segment="dapi")).status == 418
    assert all(not row.executed for row in venue.log)
    clock.advance_ns(61_000_000_000)
    assert venue.handle(request("GET", "time")).status == 200


def test_order_counters_are_shared_and_ip_free_for_placement() -> None:
    """BX-RL-02: 10s and 1m counters, shared fapi/dapi account fixture."""
    venue, _ = world(ip_limit=1, order_limit_10s=1)
    placed(venue, order_request(client_id="fapi-one"))
    assert len(venue.orders) == 1
    reply = venue.handle(order_request(client_id="dapi-two", segment="dapi"))
    assert reply.status == 429
    assert len(venue.orders) == 1
    assert not venue.log[-1].executed


@pytest.mark.parametrize("case", cases("price_protect"), ids=cid)
def test_price_protect_takes_only_the_gate_enum_text(case: FidelityCase) -> None:
    venue, _ = world()
    venue.seed_position("fapi", "BTCUSDT", "0.01", entry_price="60000")
    raw = algo_request(workingType="MARK_PRICE", priceProtect=case.value)
    if case.expected == 200:
        reply = venue.handle(raw)
        assert reply.status == 200, object_body(reply)
        identity = object_body(reply)["algoId"]
        assert type(identity) is int
        assert venue.algos[identity].price_protect is (case.value == "TRUE")
        assert object_body(reply)["priceProtect"] is (case.value == "TRUE")
    else:
        refused(venue, raw, case.expected)
        assert not venue.algos


def test_price_protect_absent_defaults_to_false() -> None:
    venue, _ = world()
    reply = venue.handle(algo_request())
    assert reply.status == 200
    identity = object_body(reply)["algoId"]
    assert type(identity) is int
    assert venue.algos[identity].price_protect is False


@pytest.mark.parametrize("case", cases("algo_filter"), ids=cid)
def test_captured_filters_bite_when_the_algo_is_placed(case: FidelityCase) -> None:
    """An off-grid stop is refused at placement, not only when it triggers."""
    venue, _ = world()
    kind, field, value = case.value.split(":")
    params = dict(algo_request().params)
    params["type"] = kind
    if kind == "STOP":
        params["price"] = "58999.9"
    if kind == "TRAILING_STOP_MARKET":
        del params["triggerPrice"]
        params["callbackRate"] = "1"
    params[field] = value
    raw = request("POST", "algoOrder", params)
    if case.expected == 200:
        assert venue.handle(raw).status == 200
        assert len(venue.algos) == 1
    else:
        refused(venue, raw, case.expected)
        assert not venue.algos
        assert not venue.events["fapi"]


@pytest.mark.parametrize("case", cases("sapi"), ids=cid)
def test_sapi_reads_and_writes_are_split_by_method(case: FidelityCase) -> None:
    venue, _ = world(require_signatures=True)
    method, path = case.value.split(" ")
    pairs = (("timestamp", "1790000000000"),)
    signature = hmac.new(SYNTHETIC_MAC, encoded(pairs).encode("utf-8"), hashlib.sha256)
    raw = WireRequest(
        method,
        path,
        (*pairs, ("signature", signature.hexdigest())),
        (("X-MBX-APIKEY", SYNTHETIC_API),),
    )
    reply = venue.handle(raw)
    assert not venue.log[-1].executed
    if case.expected == 200:
        assert reply.status == 200
        body = object_body(reply)
        assert body["enableWithdrawals"] is False
        assert body["enableInternalTransfer"] is False
        assert body["enableFutures"] is True
        venue.withdrawals_enabled = True
        assert object_body(venue.handle(raw))["enableWithdrawals"] is True
    elif case.expected == 405:
        assert reply.status == 405
    else:
        assert reply.status == 400
        assert object_body(reply)["code"] == case.expected


def test_unsigned_api_restrictions_read_is_refused() -> None:
    venue, _ = world(require_signatures=True)
    reply = venue.handle(WireRequest("GET", "/sapi/v1/account/apiRestrictions", ()))
    assert reply.status == 400
    assert object_body(reply)["code"] == -2015


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_no_sapi_or_transfer_can_execute(method: str) -> None:
    """E6 explicit forbidden write inventory."""
    venue, _ = world()
    reply = venue.handle(WireRequest(method, "/sapi/v1/asset/transfer", (("amount", "1"),)))
    assert reply.status == 405
    assert venue.log[-1].path == "/sapi/v1/asset/transfer"
    assert not venue.log[-1].executed


def test_signed_synthetic_request_and_tampering() -> None:
    """BX-SEC / timestamp/HMAC query rules; only SYNTHETIC_ fixtures."""
    venue, _ = world(require_signatures=True)
    valid = request("POST", "order", dict(order_request().params), signed=True)
    identity = placed(venue, valid)
    assert venue.orders[identity].client_id == "fixture-order-one"
    mutated = tuple((key, "0.02" if key == "quantity" else value) for key, value in valid.params)
    refused(venue, WireRequest(valid.method, valid.path, mutated, valid.headers), -1022)
    assert "SYNTHETIC_E6" not in repr(venue.log)


@pytest.mark.parametrize(
    ("timestamp", "expected"), [(1_789_999_990_000, -1021), (1_790_000_002_000, -1021)]
)
def test_signed_timestamp_window_is_checked(timestamp: int, expected: int) -> None:
    """BX-TIME / BX-SEC."""
    venue, _ = world(require_signatures=True)
    raw = request(
        "POST", "order", dict(order_request().params), signed=True, timestamp_ms=timestamp
    )
    refused(venue, raw, expected)


def test_api_key_and_permissions_are_independent() -> None:
    """BX-SEC: a valid MAC does not manufacture account permissions."""
    venue, _ = world(require_signatures=True)
    raw = request("POST", "order", dict(order_request().params), signed=True)
    refused(
        venue,
        WireRequest(raw.method, raw.path, raw.params, (("X-MBX-APIKEY", "SYNTHETIC_WRONG"),)),
        -2015,
    )
    venue.permissions = False
    refused(venue, raw, -2015)


def test_leverage_position_and_bracket_refusals() -> None:
    """BX-ACC / -4161 / -2027 with explicit synthetic scenario facts."""
    venue, _ = world()
    venue.seed_position("fapi", "BTCUSDT", "0.01", entry_price="60000")
    refused(venue, request("POST", "leverage", {"symbol": "BTCUSDT", "leverage": "10"}), -4161)
    venue.seed_position("fapi", "BTCUSDT", "100", entry_price="60000")
    refused(venue, request("POST", "leverage", {"symbol": "BTCUSDT", "leverage": "25"}), -2027)


def test_margin_type_refuses_open_orders_then_position() -> None:
    """BX-ACC / -4047 / -4048."""
    venue, _ = world()
    identity = placed(venue, order_request())
    raw = request("POST", "marginType", {"symbol": "BTCUSDT", "marginType": "CROSSED"})
    refused(venue, raw, -4047)
    assert (
        venue.handle(
            request("DELETE", "order", {"symbol": "BTCUSDT", "orderId": str(identity)})
        ).status
        == 200
    )
    venue.seed_position("fapi", "BTCUSDT", "0.01", entry_price="60000")
    refused(venue, raw, -4048)


def test_market_result_uses_only_explicit_fill_schedule() -> None:
    """BX-ORD-04/BX-LIF: RESULT cannot invent a fill or unknown fees."""
    venue, _ = world()
    refused(venue, order_request(type="MARKET"), -1000)
    venue.schedule_fills("fixture-order-one", (ScriptFill("0.01", "60000", None, None),))
    reply = venue.handle(order_request(type="MARKET"))
    assert reply.status == 200
    assert object_body(reply)["status"] == "FILLED"
    assert object_body(reply)["executedQty"] == "0.01000000"
    assert venue.fills[-1]["commission"] is None


def test_ioc_partial_and_fok_unfilled_have_terminal_status() -> None:
    """BX-ORD-04/BX-LIF: explicit IOC partial and all-or-none FOK scenario."""
    venue, _ = world()
    venue.schedule_fills("ioc", (ScriptFill("0.005", "60000", "0", "USDT"),))
    ioc = placed(venue, order_request(client_id="ioc", timeInForce="IOC"))
    venue.schedule_fills("fok", (ScriptFill("0.005", "60000", "0", "USDT"),))
    fok = placed(venue, order_request(client_id="fok", timeInForce="FOK"))
    assert venue.orders[ioc].status == "EXPIRED"
    assert venue.orders[ioc].executed == Fraction(1, 200)
    assert venue.orders[fok].status == "EXPIRED"
    assert venue.orders[fok].executed == 0


@pytest.mark.parametrize("reusable", [False, True])
def test_closed_client_id_reuse_is_an_explicit_rv(reusable: bool) -> None:
    """BX-ORD-03/BX-PROBE-02; no vendor-proof claim."""
    venue, _ = world(switches=profile(closed_client_id_reusable=reusable))
    identity = placed(venue, order_request())
    venue.handle(request("DELETE", "order", {"symbol": "BTCUSDT", "orderId": str(identity)}))
    if reusable:
        assert placed(venue, order_request()) != identity
    else:
        refused(venue, order_request(), -4116)


@pytest.mark.parametrize("code", [-2021, -4142])
def test_immediate_algo_rejection_code_is_explicit_rv(code: int) -> None:
    """BX-ALG-04: both documented codes, no inferred current vendor choice."""
    venue, _ = world(switches=profile(immediate_trigger_error=-2021 if code == -2021 else -4142))
    refused(venue, algo_request(triggerPrice="61000"), code)


def test_close_position_doc_and_error_list_choices_do_not_merge() -> None:
    """BX-ALG-06 contradictory documented texts remain separate RV fixtures."""
    params = dict(algo_request().params)
    params["closePosition"] = "true"
    doc, _ = world()
    refused(doc, request("POST", "algoOrder", params), -4137)
    del params["quantity"]
    del params["reduceOnly"]
    assert doc.handle(request("POST", "algoOrder", params)).status == 200
    alternate, _ = world(switches=profile(closeposition_rule="ERROR_ZERO_QTY_REDUCE_TRUE"))
    refused(alternate, request("POST", "algoOrder", params), -4138)
    params.update(quantity="0", reduceOnly="true")
    assert alternate.handle(request("POST", "algoOrder", params)).status == 200


def test_open_orders_and_algo_orders_are_distinct() -> None:
    """BX-ALG-01/BX-DC-06; no single-list protection proof."""
    venue, _ = world()
    placed(venue, order_request())
    assert venue.handle(algo_request()).status == 200
    normal = venue.handle(request("GET", "openOrders")).json()
    algos = venue.handle(request("GET", "openAlgoOrders")).json()
    assert isinstance(normal, list)
    assert isinstance(algos, list)
    assert len(normal) == 1
    assert len(algos) == 1
    assert "orderId" in normal[0]
    assert "algoId" in algos[0]


def test_foreign_liquidation_and_adl_keep_native_client_prefixes() -> None:
    """BX-STR/BX-LIF; scripted foreign facts never become owned-order authority."""
    for reason, prefix in [("LIQUIDATE", "autoclose-"), ("ADL", "adl_autoclose-")]:
        venue, _ = world()
        venue.seed_position("fapi", "BTCUSDT", "0.01", entry_price="60000")
        venue.external_close("fapi", "BTCUSDT", reason=reason)
        row = event_order(venue.events["fapi"][0])
        assert isinstance(row["c"], str)
        assert row["c"].startswith(prefix)
        assert row["x"] == "CALCULATED"
        assert row["X"] == "FILLED"
        assert venue.positions["fapi", "BTCUSDT"] == 0
        account = venue.events["fapi"][-1]
        assert account["e"] == "ACCOUNT_UPDATE"


def test_wire_snapshots_do_not_alias_truth_or_future_frames() -> None:
    """E6 immutable-observation boundary, BX-DC-04."""
    venue, _ = world()
    identity = placed(venue, order_request())
    body = object_body(
        venue.handle(request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(identity)}))
    )
    body["status"] = "FILLED"
    assert venue.orders[identity].status == "NEW"
    VenueContractSuite.no_financial_float(venue.events)
    assert len(all_cases()) >= 90


def test_algo_fill_reports_child_actual_average_and_quantity() -> None:
    """BX-ALG-07/09: actual fields follow child fills, never remain fabricated zero."""
    venue, _ = world()
    venue.seed_position("fapi", "BTCUSDT", "0.01", entry_price="60000")
    reply = venue.handle(algo_request())
    identity = object_body(reply)["algoId"]
    assert type(identity) is int
    venue.trigger("fapi", "BTCUSDT", mark="59000", contract="59000")
    child = venue.algos[identity].child_id
    assert child is not None
    venue.fill(child, "0.01", "59000", commission="0", commission_asset="USDT")
    result = object_body(
        venue.handle(request("GET", "algoOrder", {"symbol": "BTCUSDT", "algoId": str(identity)}))
    )
    assert result["algoStatus"] == "FINISHED"
    assert result["actualPrice"] == "59000.00000000"
    assert result["actualQty"] == "0.01000000"
    assert event_order(venue.events["fapi"][-1])["aq"] == "0.01000000"


def test_fill_outside_limit_is_refused_without_financial_mutation() -> None:
    """BX-ORD-01 / synthetic explicit matching boundary."""
    venue, _ = world()
    identity = placed(venue, order_request())
    before = copy.deepcopy(venue.orders[identity])
    with pytest.raises(ValueError, match="violates the order limit"):
        venue.fill(identity, "0.01", "60001", commission=None, commission_asset=None)
    assert venue.orders[identity] == before
    assert not venue.fills
    assert not venue.positions


def test_meta_f01_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    original_place = FakeBinance._place

    def duplicate(
        self: FakeBinance,
        params_segment: str,
        params: dict[str, str],
        *,
        algo_id: int | None = None,
    ) -> Order:
        existing = [(row, row.client_id) for row in self.orders.values()]
        for row, _ in existing:
            row.client_id = "SYNTHETIC_MUTANT_OLD"
        try:
            return original_place(self, params_segment, params, algo_id=algo_id)
        finally:
            for row, previous in existing:
                row.client_id = previous

    monkeypatch.setattr(FakeBinance, "_place", duplicate)
    with pytest.raises(AssertionError):
        test_open_duplicate_client_id_is_not_executed_twice()


def test_meta_f02_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    def grow(
        self: FakeBinance, order: Order, position: Fraction, direction: int, qty: Fraction
    ) -> Fraction:
        del self, order, position, direction
        return qty

    monkeypatch.setattr(FakeBinance, "_reduction_quantity", grow)
    with pytest.raises(AssertionError):
        test_reduce_only_clamps_remaining_position("0.005", "SELL")


def test_meta_f03_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    original_take = FaultSchedule.take

    def ignore_lag(self: FaultSchedule, method: str, path: str) -> Fault | None:
        fault = original_take(self, method, path)
        return None if fault is not None and fault.kind is FaultKind.QUERY_LAG else fault

    monkeypatch.setattr(FaultSchedule, "take", ignore_lag)
    with pytest.raises(AssertionError):
        test_query_lag_preserves_truth_and_returns_prior_observation()


def test_meta_f04_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    original_before = FakeBinance._pre_fault
    original_after = FakeBinance._after_fault

    def execute_unavailable(self: FakeBinance, fault: Fault | None) -> tuple[int, object] | None:
        return (
            None
            if fault is not None and fault.kind is FaultKind.REFUSE_503
            else original_before(self, fault)
        )

    def answer_unavailable(response: WireReply, fault: Fault | None) -> WireReply:
        if fault is not None and fault.kind is FaultKind.REFUSE_503:
            return WireReply(503, json_bytes({"code": -1000, "msg": "Service Unavailable."}), ())
        return original_after(response, fault)

    monkeypatch.setattr(FakeBinance, "_pre_fault", execute_unavailable)
    monkeypatch.setattr(FakeBinance, "_after_fault", staticmethod(answer_unavailable))
    with pytest.raises(AssertionError):
        test_execution_truth_is_independent_of_response(
            next(case for case in cases("fault") if case.label == "unavailable")
        )


class EventOptions(TypedDict, total=False):
    commission: str | None
    commission_asset: str | None
    realized: Fraction | None


def test_meta_f05_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    original_event = FakeBinance._order_event

    def decreasing(
        self: FakeBinance,
        order: Order,
        execution: str,
        last_qty: Fraction,
        last_price: Fraction,
        **options: Unpack[EventOptions],
    ) -> None:
        original_event(self, order, execution, last_qty, last_price, **options)
        if execution == "TRADE":
            event_order(self.events[order.segment][-1])["z"] = "0.00000000"

    monkeypatch.setattr(FakeBinance, "_order_event", decreasing)
    with pytest.raises(AssertionError):
        test_cumulative_filled_quantity_never_decreases()


def test_meta_f06_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    original_place = FakeBinance._place

    def wrong_route(
        self: FakeBinance, segment: str, params: dict[str, str], *, algo_id: int | None = None
    ) -> Order:
        changed = {**params, "type": "LIMIT"}
        return original_place(self, segment, changed, algo_id=algo_id)

    monkeypatch.setattr(FakeBinance, "_place", wrong_route)
    with pytest.raises(AssertionError):
        test_conditionals_do_not_enter_normal_store(cases("conditional")[0])


def test_meta_f07_actual_fidelity_witness_bites(monkeypatch: pytest.MonkeyPatch) -> None:
    original_rate = FakeBinance._rate
    pools: dict[str, deque[tuple[int, int, int]]] = {}

    def separate(self: FakeBinance, raw: WireRequest) -> tuple[tuple[str, str], ...]:
        pool = pools.setdefault(raw.path.split("/")[1], deque())
        self._requests = pool
        return original_rate(self, raw)

    monkeypatch.setattr(FakeBinance, "_rate", separate)
    with pytest.raises(AssertionError):
        test_ip_weight_is_shared_between_fapi_and_dapi()


def test_cumulative_commissions_do_not_add_different_currencies() -> None:
    """BX-LIF / explicit cumulative RV still preserves fee currency dimensions."""
    venue, _ = world(switches=profile(n_commission_semantics="CUMULATIVE"))
    identity = placed(venue, order_request())
    venue.fill(identity, "0.005", "60000", commission="0.1", commission_asset="BNB")
    venue.fill(identity, "0.005", "60000", commission="0.2", commission_asset="USDT")
    last = event_order(venue.events["fapi"][-1])
    assert last["N"] == "USDT"
    assert last["n"] == "0.20000000"


@pytest.mark.parametrize("case", cases("state_fault"), ids=cid)
def test_injected_state_faults_refuse_before_execution(case: FidelityCase) -> None:
    """New causal witnesses for the existing fault-plan branches, not a row-count waiver."""
    venue, _ = world(require_signatures=True)
    venue.faults.append(
        Fault(FaultKind(case.value), value=10000 if case.value == "CLOCK_SKEW" else 0)
    )
    raw = request("POST", "order", dict(order_request().params), signed=True)
    refused(venue, raw, case.expected)
    assert not venue.orders
    if case.value == "PERMISSION_FLIP":
        assert not venue.permissions
    elif case.value == "CLOCK_SKEW":
        assert venue.server_offset_ms == 10000


@pytest.mark.parametrize("stp_mode", ["EXPIRE_TAKER", "EXPIRE_MAKER", "EXPIRE_BOTH"])
def test_valid_amend_resets_stp_before_native_event_query_and_self_trade(stp_mode: str) -> None:
    """P5 725/BX-CXL-04: a committed amendment resets STP to NONE."""
    venue, _ = world()
    maker = placed(venue, order_request(client_id="amend-maker", side="SELL", price="60100"))
    taker = placed(venue, order_request(client_id="amend-taker", selfTradePreventionMode=stp_mode))
    assert venue.orders[taker].stp == stp_mode
    assert event_order(venue.events["fapi"][-1])["V"] == stp_mode
    reply = venue.handle(
        request(
            "PUT",
            "order",
            {
                "symbol": "BTCUSDT",
                "orderId": str(taker),
                "side": "BUY",
                "quantity": "0.02",
                "price": "59800",
                "modifyId": "42",
            },
        )
    )
    assert reply.status == 200
    assert venue.orders[taker].stp == "NONE"
    amendment = event_order(venue.events["fapi"][-1])
    assert amendment["x"] == "AMENDMENT"
    assert amendment["V"] == "NONE"
    query = object_body(
        venue.handle(request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(taker)}))
    )
    assert query["status"] == "NEW"
    assert query["origQty"] == "0.02000000"
    assert query["modifyId"] == 42
    before_events = copy.deepcopy(venue.events["fapi"])
    venue.self_trade(taker, maker)
    assert venue.orders[taker].status == "NEW"
    assert venue.orders[maker].status == "NEW"
    assert venue.events["fapi"] == before_events
    assert not venue.positions
    assert not venue.fills
    after = object_body(
        venue.handle(request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(taker)}))
    )
    assert after == query


@pytest.mark.parametrize("stp_mode", ["EXPIRE_TAKER", "EXPIRE_MAKER", "EXPIRE_BOTH"])
def test_rejected_amend_preserves_native_stp_order_query_and_events(stp_mode: str) -> None:
    """All validation must finish before clearing the prior STP mode."""
    venue, _ = world()
    identity = placed(venue, order_request(selfTradePreventionMode=stp_mode))
    before = copy.deepcopy(venue.orders[identity])
    before_events = copy.deepcopy(venue.events["fapi"])
    before_query = object_body(
        venue.handle(request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(identity)}))
    )
    refused(
        venue,
        request(
            "PUT",
            "order",
            {
                "symbol": "BTCUSDT",
                "orderId": str(identity),
                "side": "BUY",
                "quantity": "0.02",
                "price": "59800",
                "modifyId": "bad",
            },
        ),
        -1100,
    )
    assert venue.orders[identity].stp == stp_mode
    assert venue.orders[identity] == before
    assert venue.events["fapi"] == before_events
    after = object_body(
        venue.handle(request("GET", "order", {"symbol": "BTCUSDT", "orderId": str(identity)}))
    )
    assert after == before_query
