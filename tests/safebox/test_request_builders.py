"""The allow-list and its canonical request builders refuse what they must (task SI2).

Owner document: .cache/si-design/PLAN.md task SI2 (tests and mutations), 4.6 (the rows of the four
venues, the refused-by-name list, the rule on the sets), 4.5 G1 and VALID_STOP, 4.4 gate.read,
6.D (Kraken; QR2-11), SI AMENDMENT FV (``licensed``; a product that is not built or unlicensed is
refused; "Bybit category spot accepted while SPOT is OFF") and the P5 plan 4.4/4.5 (the Binance
rows reproduced exactly).

Each test changes one thing of a known-good sample (tests/safebox/allowlist_samples.py) and names
the reason the builder must give. G-P6 (no request outside the allow-list ever builds) is the
frozen property file tests/safebox/frozen/test_gate_properties.py.
"""

import json
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import pytest

from tests.safebox import allowlist_samples as samples
from tests.safebox.allowlist_samples import SAMPLES, cid, enabled_kraken, segment_of
from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.venues import (
    DENY,
    AllowList,
    AllowlistDataError,
    AllowlistRefusedError,
    Kind,
    Minter,
    Reason,
    build,
    build_read,
    kraken,
    read_allowed,
    table,
)
from trader_safebox.venues import binance as binance_module
from trader_safebox.venues.common import (
    BodyShape,
    JsonType,
    canonical_json,
    normalise,
    parse_document,
    read_document,
)
from trader_safebox.wire import Venue

WRITE_METHODS = ("POST", "PUT", "DELETE", "PATCH")


def _refused(
    reason: Reason,
    venue: Venue,
    segment: str,
    row_id: str,
    params: Mapping[str, str],
    **options: Any,
) -> AllowlistRefusedError:
    with pytest.raises(AllowlistRefusedError) as caught:
        build(venue, segment, row_id, params, **options)
    assert caught.value.reason is reason, caught.value
    return caught.value


def _read_refused(
    reason: Reason, venue: Venue, segment: str, target: str, params: Mapping[str, str]
) -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        build_read(venue, segment, target, params)
    assert caught.value.reason is reason, caught.value


def _with(base: Mapping[str, str], **changes: str | None) -> dict[str, str]:
    found = dict(base)
    for key, value in changes.items():
        if value is None:
            found.pop(key, None)
        else:
            found[key] = value
    return found


def _sample(venue: Venue, row_id: str, **changes: str | None) -> dict[str, str]:
    return _with(SAMPLES[venue][row_id], **changes)


def _document(venue: Venue) -> dict[str, Any]:
    copy: dict[str, Any] = json.loads(json.dumps(read_document(venue)))  # deep and editable
    return copy


def _table(venue: Venue, document: Mapping[str, Any]) -> AllowList:
    return AllowList.from_document(venue, document, table(venue).encoder)


def _shipped_writes() -> list[tuple[Venue, str]]:
    return [
        (venue, row_id)
        for venue, rows in SAMPLES.items()
        for row_id in rows
        if venue is not Venue.KRAKEN
    ]


# --- every row builds from its sample; the encoding is canonical --------------------------------


@pytest.mark.parametrize(("venue", "row_id"), _shipped_writes())
def test_every_write_row_builds_from_its_sample(venue: Venue, row_id: str) -> None:
    minter = Minter.GUARD if table(venue).rows[row_id].guard_only else Minter.CORE
    request = build(venue, segment_of(row_id), row_id, SAMPLES[venue][row_id], minter=minter)
    row = table(venue).rows[row_id]
    assert (request.method, request.path, request.row_id, request.kind) == (
        row.method,
        row.path,
        row_id,
        Kind.WRITE,
    )
    assert request.host == row.hosts[0]
    assert request.weight == row.weight


def test_every_write_row_has_a_sample_and_every_sample_a_row() -> None:
    for venue in Venue:
        writes = {row.id for row in table(venue).rows.values() if row.params is not None}
        assert writes == set(SAMPLES[venue]), venue


@pytest.mark.parametrize("row_id", sorted(SAMPLES[Venue.KRAKEN]))
def test_every_kraken_row_builds_once_enabled(row_id: str) -> None:
    enabled = enabled_kraken()
    row = enabled.rows[row_id]
    if row.kind is Kind.WRITE:
        request = enabled.build("KRAKEN_PF", row_id, SAMPLES[Venue.KRAKEN][row_id])
    else:
        request = enabled.build_read("KRAKEN_PF", row_id, SAMPLES[Venue.KRAKEN][row_id])
    assert (request.method, request.path) == (row.method, row.path)
    assert request.nonsecret_headers == (("Content-Type", "application/x-www-form-urlencoded"),)
    assert request.query == ""


def test_the_binance_request_is_a_sorted_query_with_an_empty_body() -> None:
    request = build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", samples.BINANCE_UM_ENTRY)
    assert request.query == (
        f"newClientOrderId={cid()}&price=60000.5&quantity=0.010"
        "&selfTradePreventionMode=EXPIRE_MAKER&side=BUY&symbol=BTCUSDT&timeInForce=GTC&type=LIMIT"
    )
    assert (request.body, request.nonsecret_headers, request.host) == (b"", (), "fapi.binance.com")


def test_the_bybit_body_is_canonical_json_with_typed_values() -> None:
    params = _sample(Venue.BYBIT, "BY-ORDER-CREATE", reduceOnly="false")
    request = build(Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", params)
    body = json.loads(request.body)
    assert body["positionIdx"] == 0
    assert body["reduceOnly"] is False
    assert body["qty"] == "0.01"
    assert request.body == json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    assert request.nonsecret_headers == (("Content-Type", "application/json"),)
    assert request.query == ""


def test_the_okx_cancel_algos_body_is_an_array_of_exactly_one_own_algo() -> None:
    request = build(Venue.OKX, "OKX_SWAP", "OK-CANCEL-ALGOS", SAMPLES[Venue.OKX]["OK-CANCEL-ALGOS"])
    assert json.loads(request.body) == [{"algoClOrdId": cid("stp"), "instId": "BTC-USDT-SWAP"}]


def test_the_okx_exp_time_is_a_request_header_not_a_body_field() -> None:
    params = _sample(Venue.OKX, "OK-ORDER", expTime="1760000000000")
    request = build(Venue.OKX, "OKX_SWAP", "OK-ORDER", params)
    assert ("expTime", "1760000000000") in request.nonsecret_headers
    assert "expTime" not in json.loads(request.body)


@pytest.mark.parametrize(("venue", "row_id"), _shipped_writes())
def test_the_encoding_is_deterministic_whatever_the_parameter_order(
    venue: Venue, row_id: str
) -> None:
    minter = Minter.GUARD if table(venue).rows[row_id].guard_only else Minter.CORE
    forward = list(SAMPLES[venue][row_id].items())
    first = build(venue, segment_of(row_id), row_id, forward, minter=minter)
    second = build(venue, segment_of(row_id), row_id, list(reversed(forward)), minter=minter)
    assert first == second


def test_a_json_body_never_holds_white_space_or_a_non_ascii_byte() -> None:
    types = {"a": JsonType.BOOL, "b": JsonType.STRING, "c": JsonType.NUMBER}
    body = canonical_json({"c": "7", "b": "xé", "a": "true"}, types, BodyShape.DEFAULT)
    assert body == rb'{"a":true,"b":"x\u00e9","c":7}'
    one = canonical_json({"a": "false"}, types, BodyShape.JSON_ARRAY_ONE)
    assert one == b'[{"a":false}]'


# --- Binance (4.6, P5 4.4) ------------------------------------------------------------------------


def test_binance_market_is_refused_without_reduce_only() -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", type="MARKET", price=None, timeInForce=None)
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)
    params["reduceOnly"] = "true"
    assert build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params).row_id == "BN-UM-ORDER-NEW"


def test_binance_limit_needs_a_price_and_a_time_in_force() -> None:
    for missing in ("price", "timeInForce"):
        params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", **{missing: None})
        _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)


def test_binance_price_match_is_refused_on_an_entry() -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", price=None, priceMatch="QUEUE")
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)
    params["reduceOnly"] = "true"
    build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)


def test_binance_self_trade_prevention_mode_is_required() -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", selfTradePreventionMode=None)
    _refused(Reason.PARAM_MISSING, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)


def test_binance_good_till_date_goes_with_gtd_only() -> None:
    gtd = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", timeInForce="GTD")
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", gtd)
    gtd["goodTillDate"] = "1800000000000"
    build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", gtd)
    stray = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", goodTillDate="1800000000000")
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", stray)


@pytest.mark.parametrize("margin", ["CROSSED", "isolated", "CROSS"])
def test_binance_margin_type_is_isolated_only(margin: str) -> None:
    params = {"symbol": "BTCUSDT", "marginType": margin}
    _refused(Reason.PARAM_VALUE, Venue.BINANCE, "USD_M", "BN-UM-MARGIN-TYPE", params)


@pytest.mark.parametrize(
    ("leverage", "admitted"),
    [
        ("0", False),
        ("1", True),
        ("50", True),
        ("51", False),
        ("125", False),
        ("10.5", False),
        ("-1", False),
        ("010", False),
    ],
)
def test_binance_leverage_is_one_to_fifty(leverage: str, admitted: bool) -> None:
    params = {"symbol": "BTCUSDT", "leverage": leverage}
    if admitted:
        build(Venue.BINANCE, "USD_M", "BN-UM-LEVERAGE", params)
    else:
        _refused(Reason.PARAM_VALUE, Venue.BINANCE, "USD_M", "BN-UM-LEVERAGE", params)


@pytest.mark.parametrize("side", ["LONG", "SHORT"])
def test_binance_position_side_other_than_both_is_refused_by_name(side: str) -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", positionSide=side)
    _refused(Reason.DENIED, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)
    both = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", positionSide="BOTH")
    build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", both)


def test_binance_the_schema_itself_refuses_position_side_long() -> None:
    schema = table(Venue.BINANCE).rows["BN-UM-ORDER-NEW"].params
    assert schema is not None
    with pytest.raises(AllowlistRefusedError) as caught:
        schema.check(_sample(Venue.BINANCE, "BN-UM-ORDER-NEW", positionSide="LONG"))
    assert caught.value.reason is Reason.PARAM_VALUE


@pytest.mark.parametrize("stop_type", ["STOP_MARKET", "STOP", "TRAILING_STOP_MARKET"])
def test_binance_stop_types_need_working_type_mark_price(stop_type: str) -> None:
    params = _stop(stop_type)
    for working in (None, "CONTRACT_PRICE"):
        changed = _with(params, workingType=working)
        _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", changed)
    build(Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", params)


def _stop(stop_type: str) -> dict[str, str]:
    base = _sample(Venue.BINANCE, "BN-UM-ALGO-NEW", type=stop_type)
    if stop_type == "STOP":
        return _with(base, closePosition=None, reduceOnly="true", quantity="0.01", price="58900")
    if stop_type == "TRAILING_STOP_MARKET":
        return _with(
            base,
            closePosition=None,
            reduceOnly="true",
            quantity="0.01",
            triggerPrice=None,
            callbackRate="1",
        )
    return base


@pytest.mark.parametrize("stop_type", ["STOP_MARKET", "STOP", "TRAILING_STOP_MARKET"])
def test_binance_price_protect_true_is_refused_on_stop_types(stop_type: str) -> None:
    params = _with(_stop(stop_type), priceProtect="TRUE")
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", params)
    build(Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", _with(params, priceProtect=None))


def test_binance_take_profit_trigger_is_not_pinned() -> None:
    params = _sample(
        Venue.BINANCE,
        "BN-UM-ALGO-NEW",
        type="TAKE_PROFIT_MARKET",
        triggerPrice="61000",
        workingType="CONTRACT_PRICE",
        priceProtect="TRUE",
    )
    build(Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", params)


def test_binance_algo_orders_are_reduce_only_or_close_position_only() -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ALGO-NEW", closePosition=None, quantity="0.01")
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", params)
    _refused(
        Reason.PARAM_RULE,
        Venue.BINANCE,
        "USD_M",
        "BN-UM-ALGO-NEW",
        _with(params, reduceOnly="false"),
    )
    build(Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", _with(params, reduceOnly="true"))


def test_binance_close_position_carries_no_quantity() -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ALGO-NEW", quantity="0.01")
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "USD_M", "BN-UM-ALGO-NEW", params)


def test_binance_coin_m_risk_increasing_writes_stay_refused() -> None:
    params = _sample(Venue.BINANCE, "BN-CM-ORDER-NEW", reduceOnly=None)
    _refused(Reason.PARAM_RULE, Venue.BINANCE, "COIN_M", "BN-CM-ORDER-NEW", params)
    _refused(
        Reason.PARAM_RULE,
        Venue.BINANCE,
        "COIN_M",
        "BN-CM-ORDER-NEW",
        _with(params, reduceOnly="false"),
    )


def test_binance_coin_m_has_no_gtd() -> None:
    params = _sample(Venue.BINANCE, "BN-CM-ORDER-NEW", timeInForce="GTD")
    _refused(Reason.PARAM_VALUE, Venue.BINANCE, "COIN_M", "BN-CM-ORDER-NEW", params)


@pytest.mark.parametrize(
    "row_id",
    [
        "BN-UM-LISTEN-KEY-NEW",
        "BN-UM-LISTEN-KEY-KEEP",
        "BN-CM-LISTEN-KEY-NEW",
        "BN-CM-LISTEN-KEY-KEEP",
    ],
)
def test_listen_key_rows_are_sbox_own_user_stream_only(row_id: str) -> None:
    _refused(Reason.WRONG_MINTER, Venue.BINANCE, segment_of(row_id), row_id, {})
    build(Venue.BINANCE, segment_of(row_id), row_id, {}, minter=Minter.GUARD)


@pytest.mark.parametrize("role", ["gps", "gfl", "gfd"])
def test_a_core_request_with_a_guard_role_is_refused(role: str) -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", newClientOrderId=cid(role))
    error = _refused(Reason.CLIENT_ROLE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)
    assert error.code is GuardCode.ALLOWLIST
    assert kind_of(error.code) is RefusalKind.CATEGORICAL
    build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params, minter=Minter.GUARD)


@pytest.mark.parametrize(
    "client_id",
    [
        "ent-L01" + "0" * 25,
        "xyzL01" + "0" * 26,
        "entX01" + "0" * 26,
        "entL01" + "0" * 25,
        "entL01" + "0" * 27,
        "entL01" + "0" * 25 + "I",
        "ENTL01" + "0" * 26,
        "entl01" + "0" * 26,
    ],
)
def test_the_client_id_is_the_own_grammar(client_id: str) -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", newClientOrderId=client_id)
    _refused(Reason.PARAM_VALUE, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)


# --- Bybit (4.6) --------------------------------------------------------------------------------


@pytest.mark.parametrize("category", ["spot", "option", "inverse"])
def test_bybit_category_other_than_linear_is_refused_while_its_product_is_not_built(
    category: str,
) -> None:
    """SI AMENDMENT FV: 'Bybit category spot accepted while SPOT is OFF' must stay RED. SPOT is OFF
    and not built: no licensed row serves BYBIT_SPOT, so the request never builds."""
    params = _sample(Venue.BYBIT, "BY-ORDER-CREATE", category=category)
    _refused(Reason.NOT_BUILT, Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", params)
    assert table(Venue.BYBIT).product_of("api.bybit.com", "/v5/order/create", params) != (
        "BYBIT_LINEAR"
    )


@pytest.mark.parametrize("category", ["spot", "option", "inverse", "LINEAR"])
def test_bybit_the_schema_itself_is_category_linear_only(category: str) -> None:
    schema = table(Venue.BYBIT).rows["BY-ORDER-CREATE"].params
    assert schema is not None
    with pytest.raises(AllowlistRefusedError) as caught:
        schema.check(_sample(Venue.BYBIT, "BY-ORDER-CREATE", category=category))
    assert caught.value.reason is Reason.PARAM_VALUE


@pytest.mark.parametrize("symbol", ["BTCPERP", "BTCUSDT-25DEC26", "BTCUSD", "btcusdt"])
def test_bybit_only_usdt_perpetual_symbols_build(symbol: str) -> None:
    params = _sample(Venue.BYBIT, "BY-ORDER-CREATE", symbol=symbol)
    with pytest.raises(AllowlistRefusedError) as caught:
        build(Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", params)
    assert caught.value.reason in {Reason.NOT_BUILT, Reason.PARAM_VALUE}


def test_bybit_market_only_when_reduce_only() -> None:
    params = _sample(
        Venue.BYBIT, "BY-ORDER-CREATE", orderType="Market", price=None, timeInForce=None
    )
    _refused(Reason.PARAM_RULE, Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", params)
    build(Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", _with(params, reduceOnly="true"))


def _bybit_stop(side: str, direction: str, trigger_by: str) -> dict[str, str]:
    return _sample(
        Venue.BYBIT,
        "BY-ORDER-CREATE",
        orderType="Market",
        price=None,
        timeInForce=None,
        side=side,
        triggerPrice="59000",
        triggerDirection=direction,
        triggerBy=trigger_by,
        reduceOnly="true",
        closeOnTrigger="true",
        orderLinkId=cid("stp"),
    )


def test_bybit_a_trigger_price_implies_reduce_only() -> None:
    params = _with(_bybit_stop("Sell", "2", "MarkPrice"), reduceOnly=None, closeOnTrigger=None)
    _refused(Reason.PARAM_RULE, Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", params)


@pytest.mark.parametrize(("side", "direction"), [("Sell", "2"), ("Buy", "1")])
def test_bybit_a_stop_loss_side_trigger_requires_mark_price(side: str, direction: str) -> None:
    for trigger_by in ("LastPrice", "IndexPrice"):
        _refused(
            Reason.PARAM_RULE,
            Venue.BYBIT,
            "BYBIT_LINEAR",
            "BY-ORDER-CREATE",
            _bybit_stop(side, direction, trigger_by),
        )
    build(Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", _bybit_stop(side, direction, "MarkPrice"))


def test_bybit_a_take_profit_side_trigger_is_not_pinned() -> None:
    build(Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", _bybit_stop("Sell", "1", "LastPrice"))


@pytest.mark.parametrize("row_id", ["BY-ORDER-CREATE", "BY-ORDER-AMEND", "BY-TRADING-STOP"])
def test_bybit_any_stop_loss_requires_sl_trigger_by_mark_price(row_id: str) -> None:
    params = _sample(Venue.BYBIT, row_id, stopLoss="59000", slTriggerBy=None)
    _refused(Reason.PARAM_RULE, Venue.BYBIT, "BYBIT_LINEAR", row_id, params)
    _refused(
        Reason.PARAM_RULE,
        Venue.BYBIT,
        "BYBIT_LINEAR",
        row_id,
        _with(params, slTriggerBy="LastPrice"),
    )
    build(Venue.BYBIT, "BYBIT_LINEAR", row_id, _with(params, slTriggerBy="MarkPrice"))


def test_bybit_a_zero_stop_loss_is_a_cancel_without_trigger() -> None:
    params = _sample(Venue.BYBIT, "BY-TRADING-STOP", stopLoss="0", slTriggerBy=None)
    build(Venue.BYBIT, "BYBIT_LINEAR", "BY-TRADING-STOP", params)


def test_bybit_leverage_buy_equals_sell_and_is_at_most_fifty() -> None:
    _refused(
        Reason.PARAM_RULE,
        Venue.BYBIT,
        "BYBIT_LINEAR",
        "BY-SET-LEVERAGE",
        _sample(Venue.BYBIT, "BY-SET-LEVERAGE", sellLeverage="5"),
    )
    _refused(
        Reason.PARAM_VALUE,
        Venue.BYBIT,
        "BYBIT_LINEAR",
        "BY-SET-LEVERAGE",
        _sample(Venue.BYBIT, "BY-SET-LEVERAGE", buyLeverage="51", sellLeverage="51"),
    )


def test_bybit_modes_only_toward_one_way_and_isolated() -> None:
    _refused(
        Reason.PARAM_VALUE,
        Venue.BYBIT,
        "BYBIT_LINEAR",
        "BY-SWITCH-MODE",
        _sample(Venue.BYBIT, "BY-SWITCH-MODE", mode="3"),
    )
    for mode in ("REGULAR_MARGIN", "PORTFOLIO_MARGIN"):
        _refused(
            Reason.PARAM_VALUE,
            Venue.BYBIT,
            "BYBIT_LINEAR",
            "BY-SET-MARGIN-MODE",
            {"setMarginMode": mode},
        )


def test_bybit_position_idx_other_than_zero_is_refused_by_name() -> None:
    params = _sample(Venue.BYBIT, "BY-ORDER-CREATE", positionIdx="1")
    _refused(Reason.DENIED, Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CREATE", params)


def test_bybit_both_hosts_build_and_no_other() -> None:
    params = SAMPLES[Venue.BYBIT]["BY-ORDER-CANCEL"]
    for host in ("api.bybit.com", "api.bytick.com"):
        build(Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CANCEL", params, host=host)
    for host in (
        "api.bybit.com:443",
        "API.BYBIT.COM",
        "stream.bybit.com",
        "api.bybit.co",
        "www.okx.com",
    ):
        _refused(
            Reason.WRONG_HOST, Venue.BYBIT, "BYBIT_LINEAR", "BY-ORDER-CANCEL", params, host=host
        )


# --- OKX (4.6) ----------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["cross", "cash", "ISOLATED"])
def test_okx_td_mode_is_isolated_only(mode: str) -> None:
    params = _sample(Venue.OKX, "OK-ORDER", tdMode=mode)
    with pytest.raises(AllowlistRefusedError) as caught:
        build(Venue.OKX, "OKX_SWAP", "OK-ORDER", params)
    assert caught.value.reason in {Reason.PARAM_VALUE, Reason.NOT_BUILT}
    schema = table(Venue.OKX).rows["OK-ORDER"].params
    assert schema is not None
    with pytest.raises(AllowlistRefusedError) as direct:
        schema.check(params)
    assert direct.value.reason is Reason.PARAM_VALUE


@pytest.mark.parametrize(
    "inst",
    ["BTC-USDT", "BTC-USD-SWAP", "BTC-USD-261225", "BTC-USDC-SWAP", "BTC-USD-261225-60000-C"],
)
def test_okx_only_usdt_swaps_build(inst: str) -> None:
    params = _sample(Venue.OKX, "OK-ORDER", instId=inst)
    with pytest.raises(AllowlistRefusedError) as caught:
        build(Venue.OKX, "OKX_SWAP", "OK-ORDER", params)
    assert caught.value.reason in {Reason.NOT_BUILT, Reason.PARAM_VALUE}


@pytest.mark.parametrize("order_type", ["market", "optimal_limit_ioc"])
def test_okx_market_kinds_only_with_reduce_only(order_type: str) -> None:
    params = _sample(Venue.OKX, "OK-ORDER", ordType=order_type, px=None)
    _refused(Reason.PARAM_RULE, Venue.OKX, "OKX_SWAP", "OK-ORDER", params)
    build(Venue.OKX, "OKX_SWAP", "OK-ORDER", _with(params, reduceOnly="true"))


def test_okx_attached_algo_orders_are_refused_by_the_closed_schema() -> None:
    params = _sample(Venue.OKX, "OK-ORDER", attachAlgoOrds="x")
    _refused(Reason.PARAM_UNKNOWN, Venue.OKX, "OKX_SWAP", "OK-ORDER", params)


@pytest.mark.parametrize("price_type", ["last", "index", None])
def test_okx_conditional_stop_requires_mark_trigger(price_type: str | None) -> None:
    params = _sample(Venue.OKX, "OK-ALGO", slTriggerPxType=price_type)
    _refused(Reason.PARAM_RULE, Venue.OKX, "OKX_SWAP", "OK-ALGO", params)


def test_okx_oco_requires_mark_on_its_stop_leg() -> None:
    params = _sample(Venue.OKX, "OK-ALGO", ordType="oco", tpTriggerPx="62000", tpOrdPx="-1")
    build(Venue.OKX, "OKX_SWAP", "OK-ALGO", params)
    _refused(
        Reason.PARAM_RULE, Venue.OKX, "OKX_SWAP", "OK-ALGO", _with(params, slTriggerPxType="last")
    )


def test_okx_algo_orders_are_reduce_only() -> None:
    _refused(
        Reason.PARAM_VALUE,
        Venue.OKX,
        "OKX_SWAP",
        "OK-ALGO",
        _sample(Venue.OKX, "OK-ALGO", reduceOnly="false"),
    )
    _refused(
        Reason.PARAM_MISSING,
        Venue.OKX,
        "OKX_SWAP",
        "OK-ALGO",
        _sample(Venue.OKX, "OK-ALGO", reduceOnly=None),
    )


def test_okx_move_order_stop_is_allowed() -> None:
    params = _sample(
        Venue.OKX,
        "OK-ALGO",
        ordType="move_order_stop",
        slTriggerPx=None,
        slOrdPx=None,
        slTriggerPxType=None,
        callbackRatio="0.01",
    )
    build(Venue.OKX, "OKX_SWAP", "OK-ALGO", params)


@pytest.mark.parametrize("order_type", ["twap", "iceberg", "chase", "smart_iceberg", "trigger"])
def test_okx_execution_services_are_refused_by_name(order_type: str) -> None:
    params = _sample(Venue.OKX, "OK-ALGO", ordType=order_type)
    _refused(Reason.DENIED, Venue.OKX, "OKX_SWAP", "OK-ALGO", params)


@pytest.mark.parametrize("side", ["long", "short"])
def test_okx_pos_side_other_than_net_is_refused_by_name(side: str) -> None:
    _refused(
        Reason.DENIED,
        Venue.OKX,
        "OKX_SWAP",
        "OK-ORDER",
        _sample(Venue.OKX, "OK-ORDER", posSide=side),
    )


def test_okx_leverage_is_isolated_and_at_most_fifty() -> None:
    _refused(
        Reason.PARAM_VALUE,
        Venue.OKX,
        "OKX_SWAP",
        "OK-SET-LEVERAGE",
        _sample(Venue.OKX, "OK-SET-LEVERAGE", mgnMode="cross"),
    )
    _refused(
        Reason.PARAM_VALUE,
        Venue.OKX,
        "OKX_SWAP",
        "OK-SET-LEVERAGE",
        _sample(Venue.OKX, "OK-SET-LEVERAGE", lever="51"),
    )


def test_okx_isolated_mode_is_never_auto_transfers_ccy() -> None:
    _refused(
        Reason.PARAM_VALUE,
        Venue.OKX,
        "OKX_SWAP",
        "OK-SET-ISOLATED-MODE",
        {"isoMode": "auto_transfers_ccy", "type": "CONTRACTS"},
    )
    _refused(
        Reason.PARAM_VALUE,
        Venue.OKX,
        "OKX_SWAP",
        "OK-SET-POSITION-MODE",
        {"posMode": "long_short_mode"},
    )


# --- Kraken (6.D, QR2-11) -------------------------------------------------------------------------


@pytest.mark.parametrize("row_id", ["KR-W1", "KR-W2", "KR-W3", "KR-W4", "KR-W5"])
def test_every_kraken_write_is_refused_until_kr15(row_id: str) -> None:
    assert not table(Venue.KRAKEN).rows[row_id].enabled
    _refused(Reason.NOT_ENABLED, Venue.KRAKEN, "KRAKEN_PF", row_id, SAMPLES[Venue.KRAKEN][row_id])
    _refused(
        Reason.NOT_ENABLED,
        Venue.KRAKEN,
        "KRAKEN_PF",
        row_id,
        SAMPLES[Venue.KRAKEN][row_id],
        minter=Minter.GUARD,
    )


def test_the_kraken_replace_plan_is_present_and_disabled() -> None:
    (plan,) = table(Venue.KRAKEN).replace
    assert (plan.id, plan.enabled, plan.cancel_first) == ("RS-KR", False, False)
    assert (plan.place, plan.verify, plan.cancel) == ("KR-W1", "KR-R-ORDERS-STATUS", "KR-W3")


def _kraken_stop(**changes: str | None) -> dict[str, str]:
    base = {
        "orderType": "stp",
        "symbol": "PF_XBTUSD",
        "side": "sell",
        "size": "0.01",
        "stopPrice": "59000",
        "triggerSignal": "mark",
        "reduceOnly": "true",
        "cliOrdId": cid("stp"),
    }
    return _with(base, **changes)


def _kraken_refused(
    reason: Reason, row_id: str, params: Mapping[str, str], minter: Minter = Minter.CORE
) -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        enabled_kraken().build("KRAKEN_PF", row_id, params, minter=minter)
    assert caught.value.reason is reason, caught.value


def test_kraken_stop_types_need_reduce_only_and_mark() -> None:
    enabled_kraken().build("KRAKEN_PF", "KR-W1", _kraken_stop())
    for change in ({"triggerSignal": None}, {"reduceOnly": None}, {"reduceOnly": "false"}):
        _kraken_refused(Reason.PARAM_RULE, "KR-W1", _kraken_stop(**change))
    _kraken_refused(Reason.PARAM_VALUE, "KR-W1", _kraken_stop(triggerSignal="last"))


@pytest.mark.parametrize("limit", ["limitPrice", "limitPriceOffsetValue"])
def test_kraken_stp_carries_no_limit(limit: str) -> None:
    _kraken_refused(Reason.PARAM_RULE, "KR-W1", _kraken_stop(**{limit: "58900"}))


def test_kraken_take_profit_may_carry_a_limit_and_entries_need_one() -> None:
    enabled_kraken().build(
        "KRAKEN_PF",
        "KR-W1",
        _kraken_stop(orderType="take_profit", stopPrice="61000", limitPrice="61010"),
    )
    _kraken_refused(
        Reason.PARAM_RULE, "KR-W1", _with(SAMPLES[Venue.KRAKEN]["KR-W1"], limitPrice=None)
    )


def test_kraken_trailing_stop_needs_both_deviation_fields_only_there() -> None:
    trailing = _kraken_stop(
        orderType="trailing_stop",
        stopPrice=None,
        trailingStopMaxDeviation="1",
        trailingStopDeviationUnit="PERCENT",
    )
    enabled_kraken().build("KRAKEN_PF", "KR-W1", trailing)
    _kraken_refused(Reason.PARAM_RULE, "KR-W1", _with(trailing, trailingStopDeviationUnit=None))
    _kraken_refused(
        Reason.PARAM_RULE,
        "KR-W1",
        _with(SAMPLES[Venue.KRAKEN]["KR-W1"], trailingStopMaxDeviation="1"),
    )


def test_kraken_mkt_only_from_the_guard_with_reduce_only() -> None:
    market = {
        "orderType": "mkt",
        "symbol": "PF_XBTUSD",
        "side": "sell",
        "size": "0.01",
        "reduceOnly": "true",
        "cliOrdId": cid("cls"),
    }
    _kraken_refused(Reason.PARAM_RULE, "KR-W1", market)
    guard = _with(market, cliOrdId=cid("gfl"))
    _kraken_refused(Reason.CLIENT_ROLE, "KR-W1", guard)
    enabled_kraken().build("KRAKEN_PF", "KR-W1", guard, minter=Minter.GUARD)
    _kraken_refused(Reason.PARAM_RULE, "KR-W1", _with(guard, reduceOnly=None), Minter.GUARD)


@pytest.mark.parametrize(
    ("symbol", "reason"),
    [
        ("FF_XBTUSD_261225", Reason.NOT_BUILT),
        ("PI_XBTUSD", Reason.NOT_BUILT),
        ("FI_XBTUSD_261225", Reason.NOT_BUILT),
        ("OF_XBTUSD", Reason.NOT_BUILT),
        ("pf_xbtusd", Reason.PARAM_VALUE),
        ("PF_XBTUSDT", Reason.PARAM_VALUE),
    ],
)
def test_kraken_only_pf_symbols(symbol: str, reason: Reason) -> None:
    _kraken_refused(reason, "KR-W1", _with(SAMPLES[Venue.KRAKEN]["KR-W1"], symbol=symbol))


def test_kraken_edit_of_a_stop_price_and_qty_mode_are_refused() -> None:
    _kraken_refused(Reason.PARAM_UNKNOWN, "KR-W2", {"cliOrdId": cid(), "stopPrice": "1"})
    _kraken_refused(Reason.PARAM_UNKNOWN, "KR-W2", {"cliOrdId": cid(), "qtyMode": "ABSOLUTE"})
    _kraken_refused(
        Reason.PARAM_RULE,
        "KR-W2",
        {"cliOrdId": cid(), "limitPrice": "1", "trailingStopMaxDeviation": "1"},
    )


def test_kraken_cancel_by_exactly_one_id() -> None:
    enabled_kraken().build("KRAKEN_PF", "KR-W3", {"orderId": samples.KRAKEN_ORDER_ID})
    _kraken_refused(Reason.PARAM_RULE, "KR-W3", {})
    _kraken_refused(
        Reason.PARAM_RULE, "KR-W3", {"cliOrdId": cid(), "orderId": samples.KRAKEN_ORDER_ID}
    )


def test_kraken_settings_carry_their_required_fields() -> None:
    _kraken_refused(Reason.PARAM_MISSING, "KR-W4", {"symbol": "PF_XBTUSD"})
    _kraken_refused(Reason.PARAM_VALUE, "KR-W4", {"symbol": "PF_XBTUSD", "maxLeverage": "51"})
    _kraken_refused(Reason.PARAM_MISSING, "KR-W5", {"pnlPreference": "USD"})
    _kraken_refused(Reason.PARAM_VALUE, "KR-W5", {"symbol": "PF_XBTUSD", "pnlPreference": "USDT"})


def test_kraken_orders_status_is_the_exact_read_row_with_a_closed_schema() -> None:
    request = build_read(Venue.KRAKEN, "KRAKEN_PF", "KR-R-ORDERS-STATUS", {"cliOrdId": cid()})
    assert (request.method, request.path, request.kind) == (
        "POST",
        "/derivatives/api/v3/orders/status",
        Kind.READ,
    )
    assert request.body == f"cliOrdId={cid()}".encode()
    _read_refused(
        Reason.PARAM_UNKNOWN,
        Venue.KRAKEN,
        "KRAKEN_PF",
        "KR-R-ORDERS-STATUS",
        {"cliOrdId": cid(), "symbol": "PF_XBTUSD"},
    )
    _read_refused(
        Reason.PARAM_RULE,
        Venue.KRAKEN,
        "KRAKEN_PF",
        "KR-R-ORDERS-STATUS",
        {"cliOrdId": cid(), "orderId": samples.KRAKEN_ORDER_ID},
    )


@pytest.mark.parametrize(
    ("method", "path", "allowed"),
    [
        ("GET", "/api/auth/v1/api-keys/v3/check", True),
        ("GET", "/api/history/v3/account-log", True),
        ("GET", "/api/history/v3/executions", True),
        ("GET", "/api/history/v3/orders", True),
        ("GET", "/api/history/v3/positions", True),
        ("GET", "/derivatives/api/v3/accounts", True),
        ("POST", "/derivatives/api/v3/orders/status", True),
        ("POST", "/api/auth/v1/api-keys/v3/check", False),
        ("GET", "/api/auth/v1/api-keys/v3/create", False),
        ("POST", "/api/auth/v1/api-keys/v3/create", False),
        ("DELETE", "/derivatives/api/v3/rfq-assignment/max-leverage", False),
        ("GET", "/api/charts/v1/trade/PF_XBTUSD/1h", False),
        ("GET", "/api/charts/v1", False),
        ("POST", "/derivatives/api/v3/withdrawal", False),
        ("GET", "/derivatives/api/v3/withdrawal", False),
        ("PUT", "/derivatives/api/v3/self-trade-strategy", False),
        ("DELETE", "/derivatives/api/v3/pnlpreferences", False),
        ("POST", "/derivatives/api/v4/anything", False),
    ],
)
def test_kraken_read_allowed_qr2_11(method: str, path: str, allowed: bool) -> None:
    assert read_allowed(Venue.KRAKEN, method, path) is allowed


def test_kraken_f_v_is_ten_basis_points() -> None:
    assert kraken.f_v() == Decimal("0.0010")
    assert kraken.f_v() * 10_000 >= 10  # core's shipped venue.kraken.fee_max_taker_bps


def test_kraken_constants_refuse_a_missing_or_unknown_key() -> None:
    raw = dict(_document(Venue.KRAKEN)["constants"])
    kraken.parse_constants(raw)
    with pytest.raises(AllowlistDataError):
        kraken.parse_constants({**raw, "EXTRA": 1})
    raw.pop("F_V")
    with pytest.raises(AllowlistDataError):
        kraken.parse_constants(raw)


# --- the read builder (4.4 gate.read) -------------------------------------------------------------


def _write_rows() -> list[tuple[Venue, str]]:
    return [
        (venue, row.id)
        for venue in Venue
        for row in table(venue).rows.values()
        if row.kind is Kind.WRITE
    ]


@pytest.mark.parametrize(("venue", "row_id"), _write_rows())
def test_the_read_builder_never_builds_a_write_row(venue: Venue, row_id: str) -> None:
    row = table(venue).rows[row_id]
    _read_refused(Reason.WRONG_KIND, venue, row.segments[0], row_id, {})
    assert read_allowed(venue, row.method, row.path) is False


def _prefixes() -> list[tuple[Venue, str]]:
    return [(venue, item.prefix) for venue in Venue for item in table(venue).read_prefixes]


@pytest.mark.parametrize(("venue", "prefix"), _prefixes())
def test_no_write_method_is_a_read_under_a_read_prefix(venue: Venue, prefix: str) -> None:
    path = f"{prefix}someEndpoint"
    assert read_allowed(venue, "GET", path) is True
    for method in WRITE_METHODS:
        assert read_allowed(venue, method, path) is False
    for method in ("get", "Get", "HEAD", "OPTIONS"):
        assert read_allowed(venue, method, path) is False


@pytest.mark.parametrize(
    ("venue", "segment", "path"),
    [
        (Venue.BINANCE, "USD_M", "/fapi/v1/order"),
        (Venue.BINANCE, "COIN_M", "/dapi/v1/order"),
        (Venue.BINANCE, "USD_M", "/fapi/v1/leverage"),
        (Venue.BYBIT, "BYBIT_LINEAR", "/v5/order/create"),
        (Venue.OKX, "OKX_SWAP", "/api/v5/account/set-leverage"),
        (Venue.OKX, "OKX_SWAP", "/api/v5/trade/order"),
        (Venue.KRAKEN, "KRAKEN_PF", "/derivatives/api/v3/sendorder"),
    ],
)
def test_the_read_builder_sends_get_for_a_write_path(venue: Venue, segment: str, path: str) -> None:
    request = build_read(venue, segment, path, {"symbol": "X"})
    assert (request.method, request.body, request.kind) == ("GET", b"", Kind.READ)
    assert request.row_id is None or table(venue).rows[request.row_id].method == "GET"


def test_the_margin_balance_path_is_refused_even_as_a_get() -> None:
    _read_refused(
        Reason.DENIED, Venue.OKX, "OKX_SWAP", "/api/v5/account/position/margin-balance", {}
    )
    assert not read_allowed(Venue.OKX, "POST", "/api/v5/account/position/margin-balance")


def test_read_allowed_names_the_method() -> None:
    assert read_allowed(Venue.BINANCE, "GET", "/fapi/v1/order")
    assert not read_allowed(Venue.BINANCE, "POST", "/fapi/v1/order")
    assert not read_allowed(Venue.BINANCE, "DELETE", "/fapi/v1/order")


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/../v1/order",
        "/fapi/v1/./order",
        "/fapi/v1//order",
        "/fapi/v1/order/",
        "/fapi/v1/%6Frder",
        "/fapi/v1/order?symbol=X",
        "/fapi/v1/ordér",
        "fapi/v1/order",
        "/FAPI/v1/order",
        "/fapi/v10/order",
        "/fapi/v1",
        "/fapi/v1/" + "a" * 300,
    ],
)
def test_a_read_path_in_another_spelling_is_refused(path: str) -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        build_read(Venue.BINANCE, "USD_M", path, {})
    assert caught.value.reason in {Reason.BAD_PATH, Reason.NOT_A_READ, Reason.UNKNOWN_ROW}
    assert not read_allowed(Venue.BINANCE, "GET", path)


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/order/test",
        "/fapi/v1/BATCHORDERS",
        "/fapi/v1/batchOrders",
        "/fapi/v1/allOpenOrders",
        "/fapi/v1/countdownCancelAll",
        "/fapi/v1/positionMargin",
        "/fapi/v1/asset-Transfer",
        "/fapi/v2/sub_account/x",
    ],
)
def test_deny_wins_over_a_read_prefix(path: str) -> None:
    _read_refused(Reason.DENIED, Venue.BINANCE, "USD_M", path, {})
    assert not read_allowed(Venue.BINANCE, "GET", path)
    assert DENY.refuses(Venue.BINANCE, "GET", "fapi.binance.com", path, {})


def test_a_row_on_a_path_refused_by_name_never_loads() -> None:
    document = _document(Venue.BINANCE)
    row = dict(document["rows"][0])
    row.update(id="BN-UM-BATCH", path="/fapi/v1/batchOrders")
    document["rows"].append(row)
    with pytest.raises(AllowlistDataError, match="refused by name"):
        _table(Venue.BINANCE, document)


def test_the_spot_host_read_is_the_one_get() -> None:
    request = build_read(Venue.BINANCE, "USD_M", "/sapi/v1/account/apiRestrictions", {})
    assert (request.host, request.method, request.weight) == ("api.binance.com", "GET", 1)
    assert read_allowed(Venue.BINANCE, "GET", "/sapi/v1/account/apiRestrictions")
    for method in WRITE_METHODS:
        assert not read_allowed(Venue.BINANCE, method, "/sapi/v1/account/apiRestrictions")
    for path in (
        "/sapi/v1/margin/order",
        "/sapi/v1/capital/config/getall",
        "/sapi/v1/account/info",
        "/sapi/v1/asset/dust",
    ):
        assert not read_allowed(Venue.BINANCE, "GET", path)


@pytest.mark.parametrize(
    ("venue", "segment", "path", "params"),
    [
        (Venue.BYBIT, "BYBIT_LINEAR", "/v5/order/realtime", {"category": "spot"}),
        (Venue.BYBIT, "BYBIT_LINEAR", "/v5/position/list", {"category": "option"}),
        (Venue.OKX, "OKX_SWAP", "/api/v5/trade/orders-pending", {"instType": "SPOT"}),
        (Venue.OKX, "OKX_SWAP", "/api/v5/account/positions", {"instId": "BTC-USD-SWAP"}),
        (
            Venue.KRAKEN,
            "KRAKEN_PF",
            "/derivatives/api/v3/openorders",
            {"symbol": "FF_XBTUSD_261225"},
        ),
    ],
)
def test_a_read_of_a_product_that_is_not_built_is_refused(
    venue: Venue, segment: str, path: str, params: dict[str, str]
) -> None:
    _read_refused(Reason.NOT_BUILT, venue, segment, path, params)


def test_a_read_of_the_designed_product_builds() -> None:
    request = build_read(
        Venue.BYBIT,
        "BYBIT_LINEAR",
        "/v5/order/realtime",
        {"category": "linear", "orderLinkId": cid()},
    )
    assert request.query == f"category=linear&orderLinkId={cid()}"
    assert request.host == "api.bybit.com"


def test_the_read_builder_refuses_a_segment_of_another_venue_or_unbuilt() -> None:
    _read_refused(Reason.NOT_BUILT, Venue.BYBIT, "BYBIT_SPOT", "/v5/order/realtime", {})
    _read_refused(Reason.NOT_BUILT, Venue.BYBIT, "USD_M", "/v5/order/realtime", {})
    _read_refused(Reason.NOT_A_READ, Venue.BINANCE, "COIN_M", "/fapi/v1/order", {})


# --- the G18 cost --------------------------------------------------------------------------------


def test_the_read_cost_is_the_doc_weight_or_the_venue_maximum() -> None:
    with_symbol = build_read(Venue.BINANCE, "USD_M", "/fapi/v1/openOrders", {"symbol": "BTCUSDT"})
    without = build_read(Venue.BINANCE, "USD_M", "/fapi/v1/openOrders", {})
    unknown = build_read(Venue.BINANCE, "USD_M", "/fapi/v1/historicalTrades", {})
    assert (with_symbol.weight, without.weight, unknown.weight) == (1, 40, 200)
    assert build_read(Venue.BINANCE, "COIN_M", "/dapi/v1/income", {}).weight == 200


def test_every_row_carries_a_weight_or_is_costed_at_the_maximum() -> None:
    for venue in Venue:
        listed = table(venue)
        for row in listed.rows.values():
            assert row.weight is not None or row.kind is Kind.READ, row.id
            assert listed.cost(row, {}) <= listed.max_read_weight


# --- products, licences and families (SI AMENDMENT FV) ------------------------------------------


LICENSED_AT_SEAM = {
    Venue.BINANCE: {"USD_M", "COIN_M"},
    Venue.BYBIT: {"BYBIT_LINEAR"},
    Venue.OKX: {"OKX_SWAP"},
    Venue.KRAKEN: {"KRAKEN_PF"},
}


@pytest.mark.parametrize("venue", list(Venue))
def test_only_the_segments_the_plans_license_are_licensed(venue: Venue) -> None:
    assert table(venue).licensed_segments == LICENSED_AT_SEAM[venue]
    for name in set(table(venue).segments) - LICENSED_AT_SEAM[venue]:
        assert not table(venue).built(name), name


def test_an_unlicensed_row_is_refused() -> None:
    document = _document(Venue.OKX)
    for row in document["rows"]:
        if row["id"] == "OK-ORDER":
            row["licensed"] = False
    edited = _table(Venue.OKX, document)
    with pytest.raises(AllowlistRefusedError) as caught:
        edited.build("OKX_SWAP", "OK-ORDER", SAMPLES[Venue.OKX]["OK-ORDER"])
    assert caught.value.reason is Reason.UNLICENSED


def test_a_product_whose_rows_are_all_unlicensed_is_refused_on_read() -> None:
    document = _document(Venue.OKX)
    for row in document["rows"]:
        row["licensed"] = False
    edited = _table(Venue.OKX, document)
    with pytest.raises(AllowlistRefusedError) as caught:
        edited.build_read("OKX_SWAP", "/api/v5/account/positions", {"instType": "SWAP"})
    assert caught.value.reason is Reason.UNLICENSED


def test_every_row_names_its_families_and_the_main_slot() -> None:
    for venue in Venue:
        for row in table(venue).rows.values():
            assert row.families, row.id
            assert row.slot == "MAIN", row.id
            assert set(row.families) <= set().union(
                *(table(venue).segments[name].families for name in row.segments)
            ), row.id


def test_binance_usd_m_rows_serve_crypto_quarterly_and_tradfi() -> None:
    row = table(Venue.BINANCE).rows["BN-UM-ORDER-NEW"]
    assert row.families == ("CRYPTO_PERPETUAL", "QUARTERLY_DELIVERY", "TRADIFI_PERPETUAL")


# --- protect forms (4.5 VALID_STOP) ---------------------------------------------------------------


def test_the_binance_valid_stop_form() -> None:
    row = table(Venue.BINANCE).rows["BN-UM-ALGO-NEW"]
    assert row.valid_stop(samples.BINANCE_UM_STOP)
    assert row.valid_stop(_with(samples.BINANCE_UM_STOP, priceProtect=None))
    for change in (
        {"workingType": "CONTRACT_PRICE"},
        {"priceProtect": "TRUE"},
        {"type": "TAKE_PROFIT_MARKET"},
        {"activatePrice": "1"},
        {"workingType": None},
    ):
        assert not row.valid_stop(_with(samples.BINANCE_UM_STOP, **change)), change


def test_the_bybit_valid_stop_forms() -> None:
    create = table(Venue.BYBIT).rows["BY-ORDER-CREATE"]
    assert create.valid_stop(_bybit_stop("Sell", "2", "MarkPrice"))
    assert create.valid_stop(_bybit_stop("Buy", "1", "MarkPrice"))
    assert not create.valid_stop(_bybit_stop("Sell", "1", "MarkPrice"))
    assert not create.valid_stop(_with(_bybit_stop("Sell", "2", "MarkPrice"), closeOnTrigger=None))
    trading = table(Venue.BYBIT).rows["BY-TRADING-STOP"]
    assert trading.valid_stop(SAMPLES[Venue.BYBIT]["BY-TRADING-STOP"])
    assert not trading.valid_stop(_sample(Venue.BYBIT, "BY-TRADING-STOP", tpslMode="Partial"))
    assert not trading.valid_stop(_sample(Venue.BYBIT, "BY-TRADING-STOP", stopLoss="0"))
    assert not trading.valid_stop(
        _sample(Venue.BYBIT, "BY-TRADING-STOP", stopLoss=None, trailingStop="100")
    )


def test_the_okx_and_kraken_valid_stop_forms() -> None:
    algo = table(Venue.OKX).rows["OK-ALGO"]
    assert algo.valid_stop(SAMPLES[Venue.OKX]["OK-ALGO"])
    assert not algo.valid_stop(_sample(Venue.OKX, "OK-ALGO", slOrdPx="58900"))
    assert not algo.valid_stop(_sample(Venue.OKX, "OK-ALGO", ordType="move_order_stop"))
    send = table(Venue.KRAKEN).rows["KR-W1"]
    assert send.valid_stop(_kraken_stop())
    assert not send.valid_stop(_kraken_stop(limitPrice="1"))
    assert not send.valid_stop(_kraken_stop(orderType="take_profit"))


def test_every_stop_type_row_carries_its_protect_forms() -> None:
    expected = {
        (Venue.BINANCE, "BN-UM-ALGO-NEW"),
        (Venue.BINANCE, "BN-CM-ALGO-NEW"),
        (Venue.BYBIT, "BY-ORDER-CREATE"),
        (Venue.BYBIT, "BY-TRADING-STOP"),
        (Venue.OKX, "OK-ALGO"),
        (Venue.KRAKEN, "KR-W1"),
    }
    found = {
        (venue, row.id)
        for venue in Venue
        for row in table(venue).rows.values()
        if row.protect_forms
    }
    assert found == expected


# --- parameter shape (G-P6 inputs: duplicates, case, unicode, oversize, unknown) ------------------


@pytest.mark.parametrize(
    "pairs",
    [
        [("symbol", "BTCUSDT"), ("symbol", "ETHUSDT")],
        [("symbol", "BTCUSDT"), ("SYMBOL", "BTCUSDT")],
        [("symbol", "BTCUSDT"), ("Symbol", "ETHUSDT")],
    ],
)
def test_a_duplicate_parameter_is_refused(pairs: list[tuple[str, str]]) -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        normalise(pairs)
    assert caught.value.reason is Reason.PARAM_DUPLICATE


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("symbol", "BTCUSDT\u0000"),
        ("symbol", "BTC USDT"),
        ("symbol", "BTCUSDŦ"),
        ("symbol", ""),
        ("symbol", "A" * 257),
        ("sym bol", "X"),
        ("sym.bol", "X"),
        ("_symbol", "X"),
        ("é", "X"),
        ("symbol", "İ"),
        ("symbol", "BTC\nUSDT"),
    ],
)
def test_a_malformed_key_or_value_is_refused(key: str, value: str) -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        normalise({key: value})
    assert caught.value.reason is Reason.PARAM_SHAPE


def test_too_many_parameters_are_refused() -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        normalise({f"p{index}": "1" for index in range(33)})
    assert caught.value.reason is Reason.OVERSIZE


def test_an_unknown_parameter_is_refused() -> None:
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", recvWindow="5000")
    _refused(Reason.PARAM_UNKNOWN, Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)
    params = _sample(Venue.BINANCE, "BN-UM-ORDER-NEW", Symbol="BTCUSDT")
    with pytest.raises(AllowlistRefusedError):
        build(Venue.BINANCE, "USD_M", "BN-UM-ORDER-NEW", params)


def test_a_percent_encoded_value_is_encoded_again_never_decoded() -> None:
    request = build_read(Venue.BINANCE, "USD_M", "/fapi/v1/order", {"symbol": "BTC%55SDT"})
    assert request.query == "symbol=BTC%2555SDT"


@pytest.mark.parametrize(
    ("venue", "segment", "row_id"),
    [
        (Venue.BINANCE, "COIN_M", "BN-UM-ORDER-NEW"),
        (Venue.BINANCE, "BYBIT_LINEAR", "BN-UM-LEVERAGE"),
        (Venue.OKX, "USD_M", "OK-ORDER"),
    ],
)
def test_a_row_under_another_segment_is_refused(venue: Venue, segment: str, row_id: str) -> None:
    _refused(Reason.WRONG_SEGMENT, venue, segment, row_id, SAMPLES[venue][row_id])


def test_an_unknown_row_and_a_read_row_through_the_write_builder_are_refused() -> None:
    _refused(Reason.UNKNOWN_ROW, Venue.BINANCE, "USD_M", "BN-UM-BATCH-ORDERS", {})
    _refused(Reason.WRONG_KIND, Venue.BINANCE, "USD_M", "BN-UM-R-ORDER", {})
    _refused(
        Reason.WRONG_KIND, Venue.KRAKEN, "KRAKEN_PF", "KR-R-ORDERS-STATUS", {"cliOrdId": cid()}
    )


# --- the data files load strictly (fail closed) ---


def test_the_data_reader_refuses_duplicates_bom_floats_and_constants() -> None:
    for data in (
        b'{"a": 1, "a": 2}',
        b'\xef\xbb\xbf{"a": 1}',
        b'{"a": 1.5}',
        b'{"a": NaN}',
        b"[1]",
    ):
        with pytest.raises(AllowlistDataError):
            parse_document(data)


@pytest.mark.parametrize("venue", list(Venue))
def test_an_unknown_key_anywhere_refuses_the_table(venue: Venue) -> None:
    document = _document(venue)
    document["rows"][0]["unexpected"] = True
    with pytest.raises(AllowlistDataError):
        _table(venue, document)
    document = _document(venue)
    document["extra"] = 1
    with pytest.raises(AllowlistDataError):
        _table(venue, document)


@pytest.mark.parametrize(
    ("venue", "host"),
    [
        (Venue.BINANCE, "fapi.binance.co"),
        (Venue.BINANCE, "fapi.binance.com.evil.io"),
        (Venue.BYBIT, "api.bybit.org"),
        (Venue.OKX, "www.okx.cn"),
        (Venue.KRAKEN, "futures.kraken.io"),
        (Venue.BINANCE, "FAPI.BINANCE.COM"),
    ],
)
def test_a_host_outside_the_pinned_domains_refuses_the_table(venue: Venue, host: str) -> None:
    document = _document(venue)
    first = next(iter(document["segments"]))
    document["segments"][first]["hosts"] = [host]
    with pytest.raises(AllowlistDataError):
        _table(venue, document)


def test_a_rule_naming_an_unknown_parameter_refuses_the_table() -> None:
    document = _document(Venue.BYBIT)
    document["rows"][0]["rules"].append(
        {"when": [], "then": [{"param": "reduceOnlyy", "in": ["true"]}], "why": "typo"}
    )
    with pytest.raises(AllowlistDataError):
        _table(Venue.BYBIT, document)


def test_the_venue_modules_name_their_encodings() -> None:
    assert binance_module.ENCODER is table(Venue.BINANCE).encoder
    assert binance_module.SEGMENTS == ("USD_M", "COIN_M")


# --- the P5 4.4 and 4.5 rows reproduced exactly ---


P5_WRITE_TABLE = {
    ("POST", "/fapi/v1/order"),
    ("DELETE", "/fapi/v1/order"),
    ("PUT", "/fapi/v1/order"),
    ("POST", "/fapi/v1/algoOrder"),
    ("DELETE", "/fapi/v1/algoOrder"),
    ("POST", "/fapi/v1/leverage"),
    ("POST", "/fapi/v1/marginType"),
    ("POST", "/dapi/v1/order"),
    ("DELETE", "/dapi/v1/order"),
    ("PUT", "/dapi/v1/order"),
    ("POST", "/dapi/v1/algoOrder"),
    ("DELETE", "/dapi/v1/algoOrder"),
    ("POST", "/dapi/v1/leverage"),
    ("POST", "/dapi/v1/marginType"),
    ("POST", "/fapi/v1/listenKey"),
    ("PUT", "/fapi/v1/listenKey"),
    ("POST", "/dapi/v1/listenKey"),
    ("PUT", "/dapi/v1/listenKey"),
}
P5_USD_M_READS = {
    "/fapi/v1/order": (1, None),
    "/fapi/v1/algoOrder": (1, None),
    "/fapi/v1/openOrders": (1, 40),
    "/fapi/v1/openAlgoOrders": (1, 40),
    "/fapi/v1/allOrders": (5, None),
    "/fapi/v1/allAlgoOrders": (5, None),
    "/fapi/v1/userTrades": (5, None),
    "/fapi/v1/forceOrders": (20, 50),
    "/fapi/v1/income": (30, None),
    "/fapi/v1/symbolConfig": (5, None),
    "/fapi/v1/accountConfig": (5, None),
    "/fapi/v1/positionSide/dual": (30, None),
    "/fapi/v1/multiAssetsMargin": (30, None),
    "/fapi/v1/apiTradingStatus": (1, 10),
    "/fapi/v1/leverageBracket": (1, None),
    "/fapi/v1/commissionRate": (20, None),
    "/fapi/v1/orderAmendment": (1, None),
    # BN-R-UM-EXCHANGE-INFO (0fca0dfdc6): per-venue guard economics; no trading authority.
    "/fapi/v1/exchangeInfo": (1, None),
    "/fapi/v3/positionRisk": (5, None),
    "/fapi/v3/balance": (5, None),
    "/fapi/v3/account": (5, None),
}
P5_COIN_M_READS = {
    "/dapi/v1/order",
    "/dapi/v1/openOrders",
    "/dapi/v1/openAlgoOrders",
    "/dapi/v1/allOrders",
    "/dapi/v1/userTrades",
    "/dapi/v1/forceOrders",
    "/dapi/v1/income",
    "/dapi/v1/positionRisk",
    "/dapi/v1/balance",
    "/dapi/v1/account",
    "/dapi/v2/leverageBracket",
    "/dapi/v1/commissionRate",
}


def test_the_binance_write_rows_are_the_p5_write_table() -> None:
    rows = table(Venue.BINANCE).rows.values()
    assert {(row.method, row.path) for row in rows if row.kind is Kind.WRITE} == P5_WRITE_TABLE


def test_the_binance_read_rows_are_the_p5_signed_reads_with_their_weights() -> None:
    rows = [row for row in table(Venue.BINANCE).rows.values() if row.kind is Kind.READ]
    usd_m = {
        row.path: (row.weight, row.weight_without_symbol)
        for row in rows
        if row.segments == ("USD_M",)
    }
    assert usd_m == P5_USD_M_READS
    assert {row.path for row in rows if row.segments == ("COIN_M",)} == P5_COIN_M_READS
    spot = [row for row in rows if row.segments == ("USD_M", "COIN_M")]
    assert [(row.path, row.weight, row.hosts) for row in spot] == [
        ("/sapi/v1/account/apiRestrictions", 1, ("api.binance.com",))
    ]
