"""Literal documented native forms; no HTTP, account capture or acknowledgement proof."""

import copy
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from trader_domain import venue_protection as protection
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    OrderStatus,
    OrderType,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.exec_ids import Ownership
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import OrderStore, VenueAlgo, VenueOrder, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal
B = ContractVenue.BYBIT_LINEAR
OX = ContractVenue.OKX_SWAP
P = ContractVenue.KRAKEN_PF
CID = "stpL00" + "0" * 26
type Row = VenueOrder | VenueAlgo


def native_row(segment: ContractVenue) -> Row:
    scope = VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)
    symbol = {B: "BTCUSDT", OX: "BTC-USDT-SWAP", P: "PF_XBTUSD"}[segment]
    common: dict[str, Any] = {
        "scope": scope,
        "key": InstrumentKey(segment, symbol),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "client_id": CID,
        "side": Side.SELL,
        "quantity": D(4),
        "tif": TimeInForce.GTC,
        "good_till_date_ms": None,
        "reduce_only": True,
        "update_time_ms": 1000,
        "ownership": Ownership.OWN,
    }
    if segment is OX:
        return VenueAlgo(
            **common,
            algo_id="algo-1",
            child_order_id=None,
            algo_type=OrderType.STOP_MARKET,
            status=AlgoStatus.NEW,
            trigger_price=D(80),
            limit_price=None,
            working_type=WorkingType.MARK_PRICE,
            close_position=False,
        )
    return VenueOrder(
        **common,
        order_id="order-1",
        order_type=OrderType.STOP_MARKET,
        status=OrderStatus.NEW,
        executed_quantity=D(0),
        price=D(0),
        average_price=None,
    )


def read(row: Row | None, outcome: OutcomeClass = OutcomeClass.ACCEPTED) -> VenueResult[Row]:
    return VenueResult(
        ClassifiedOutcome(outcome, "synthetic:native-read", 200),
        row if outcome is OutcomeClass.ACCEPTED else None,
    )


def payload(segment: ContractVenue) -> dict[str, Any]:
    if segment is B:
        return {
            "retCode": 0,
            "result": {
                "category": "linear",
                "list": [
                    {
                        "orderId": "order-1",
                        "orderLinkId": CID,
                        "symbol": "BTCUSDT",
                        "qty": "4",
                        "leavesQty": "4",
                        "cumExecQty": "0",
                        "side": "Sell",
                        "orderType": "Market",
                        "orderStatus": "Untriggered",
                        "positionIdx": 0,
                        "triggerPrice": "80",
                        "triggerDirection": 2,
                        "triggerBy": "MarkPrice",
                        "reduceOnly": True,
                        "closeOnTrigger": True,
                        "stopOrderType": "Stop",
                        "tpslMode": "",
                        "timeInForce": "GTC",
                    }
                ],
            },
        }
    if segment is OX:
        return {
            "code": "0",
            "data": [
                {
                    "algoId": "algo-1",
                    "algoClOrdId": CID,
                    "instId": "BTC-USDT-SWAP",
                    "instType": "SWAP",
                    "ordType": "conditional",
                    "sz": "4",
                    "closeFraction": "",
                    "side": "sell",
                    "posSide": "net",
                    "tdMode": "isolated",
                    "state": "live",
                    "reduceOnly": "true",
                    "slOrdPx": "-1",
                    "slTriggerPx": "80",
                    "slTriggerPxType": "mark",
                    "activePx": "",
                    "callbackRatio": "",
                    "callbackSpread": "",
                }
            ],
        }
    return {
        "result": "success",
        "openOrders": [
            {
                "order_id": "order-1",
                "cliOrdId": CID,
                "symbol": "PF_XBTUSD",
                "side": "sell",
                "orderType": "stop",
                "status": "untouched",
                "unfilledSize": 4,
                "filledSize": 0,
                "reduceOnly": True,
                "stopPrice": D(80),
                "triggerSignal": "mark",
            }
        ],
    }


def item(body: dict[str, Any], segment: ContractVenue) -> dict[str, Any]:
    if segment is B:
        return body["result"]["list"][0]  # type: ignore[no-any-return]
    return body["data" if segment is OX else "openOrders"][0]  # type: ignore[no-any-return]


@pytest.mark.parametrize("segment", [B, OX, P])
def test_literal_complete_form_is_only_form_evidence(segment: ContractVenue) -> None:
    row = native_row(segment)
    observed = protection.parse_protection(read(row), payload(segment))
    assert observed.form is protection.ProtectionForm.FORM_VALID
    assert observed.quantity == D(4)
    assert observed.trigger_price == D(80)
    assert observed.side is Side.SELL
    assert observed.one_way is True
    assert observed.no_expiry is True
    assert observed.whole_position is False
    assert observed.store is (OrderStore.ALGO if segment is OX else OrderStore.ORDER)
    assert observed.row == row
    assert observed.row is not row
    assert observed.row is not None
    assert observed.row.scope is not row.scope
    assert observed.missing_fields == ()
    assert observed.reasons == ()


@pytest.mark.parametrize("segment", [B, OX, P])
def test_normalized_native_expiry_makes_a_protective_stop_invalid(segment: ContractVenue) -> None:
    """A protective stop that expires on its own is never FORM_VALID, whichever field says so."""
    row = native_row(segment)
    assert row.good_till_date_ms is None
    expiring = row.model_copy(update={"good_till_date_ms": 1_900_000_000_000})
    observed = protection.parse_protection(read(expiring), payload(segment))
    assert observed.form is protection.ProtectionForm.INVALID
    assert "native_expiry" in observed.reasons


def test_full_stop_loss_is_distinct_from_unlinked_trading_stop_response() -> None:
    body = payload(B)
    raw = item(body, B)
    raw.update(tpslMode="Full", stopOrderType="StopLoss", slTriggerBy="MarkPrice", slLimitPrice="")
    for field in ("closeOnTrigger", "triggerDirection", "triggerBy"):
        del raw[field]
    observed = protection.parse_protection(read(native_row(B)), body)
    assert observed.form is protection.ProtectionForm.FORM_VALID
    assert observed.whole_position is True
    assert (
        protection.parse_protection(read(native_row(B)), {"retCode": 0, "result": {}}).form
        is protection.ProtectionForm.UNKNOWN
    )


@pytest.mark.parametrize("alias", ["stop", "stp"])
def test_documented_native_stop_spellings_are_both_observed(alias: str) -> None:
    body = payload(P)
    item(body, P)["orderType"] = alias
    assert (
        protection.parse_protection(read(native_row(P)), body).form
        is protection.ProtectionForm.FORM_VALID
    )


@pytest.mark.parametrize(
    ("segment", "field", "value"),
    [
        (B, "orderType", "Limit"),
        (B, "triggerBy", "LastPrice"),
        (B, "closeOnTrigger", False),
        (B, "reduceOnly", False),
        (B, "positionIdx", 1),
        (B, "triggerDirection", 1),
        (B, "stopOrderType", "TrailingStop"),
        (B, "tpslMode", "Partial"),
        (B, "timeInForce", "IOC"),
        (B, "triggerPrice", "0"),
        (B, "activePrice", "90"),
        (B, "leavesQty", "3"),
        (OX, "ordType", "move_order_stop"),
        (OX, "slOrdPx", "81"),
        (OX, "slTriggerPxType", "last"),
        (OX, "reduceOnly", "false"),
        (OX, "posSide", "long"),
        (OX, "tdMode", "cross"),
        (OX, "sz", "0"),
        (OX, "activePx", "90"),
        (OX, "state", "pause"),
        (P, "orderType", "take_profit"),
        (P, "triggerSignal", "last"),
        (P, "reduceOnly", False),
        (P, "limitPrice", D(81)),
        (P, "limitPriceOffsetValue", D(1)),
        (P, "limitPriceOffsetUnit", "percent"),
        (P, "stopPrice", 0),
        (P, "status", "partiallyFilled"),
        (P, "filledSize", 1),
    ],
)
def test_known_nonprotective_native_facts_are_invalid(
    segment: ContractVenue,
    field: str,
    value: object,
) -> None:
    body = payload(segment)
    item(body, segment)[field] = value
    observed = protection.parse_protection(read(native_row(segment)), body)
    assert observed.form is protection.ProtectionForm.INVALID
    assert observed.reasons


@pytest.mark.parametrize(
    ("segment", "field"),
    [
        (B, "closeOnTrigger"),
        (B, "positionIdx"),
        (B, "triggerDirection"),
        (B, "triggerBy"),
        (OX, "reduceOnly"),
        (OX, "posSide"),
        (OX, "slOrdPx"),
        (OX, "slTriggerPx"),
        (P, "triggerSignal"),
        (P, "reduceOnly"),
        (P, "stopPrice"),
        (P, "cliOrdId"),
    ],
)
@pytest.mark.parametrize("remove", [False, True])
def test_missing_and_null_required_native_fields_stay_unknown(
    segment: ContractVenue,
    field: str,
    remove: bool,
) -> None:
    body = payload(segment)
    raw = item(body, segment)
    if remove:
        del raw[field]
    else:
        raw[field] = None
    observed = protection.parse_protection(read(native_row(segment)), body)
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert field in observed.missing_fields


@pytest.mark.parametrize("segment", [B, OX, P])
@pytest.mark.parametrize(
    "outcome",
    [
        OutcomeClass.REJECTED,
        OutcomeClass.RETRYABLE_FAILURE,
        OutcomeClass.RATE_LIMITED,
        OutcomeClass.AUTH_OR_CLOCK,
        OutcomeClass.STATE_CONFLICT,
        OutcomeClass.INDETERMINATE,
        OutcomeClass.NOT_SENT,
    ],
)
def test_failed_reads_cannot_grant_form_from_even_complete_payload(
    segment: ContractVenue,
    outcome: OutcomeClass,
) -> None:
    observed = protection.parse_protection(read(native_row(segment), outcome), payload(segment))
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert (
        protection.parse_protection(read(None), payload(segment)).form
        is protection.ProtectionForm.UNKNOWN
    )


@pytest.mark.parametrize(
    ("segment", "field", "value"),
    [
        (B, "closeOnTrigger", "true"),
        (B, "reduceOnly", 1),
        (B, "positionIdx", False),
        (B, "triggerDirection", True),
        (B, "qty", 4.0),
        (OX, "reduceOnly", True),
        (OX, "sz", 4.0),
        (OX, "slOrdPx", True),
        (P, "reduceOnly", "true"),
        (P, "stopPrice", 80.0),
        (P, "filledSize", False),
        (P, "triggerSignal", 1),
    ],
)
def test_malformed_native_kinds_are_never_truthy_or_lossy(
    segment: ContractVenue,
    field: str,
    value: object,
) -> None:
    body = payload(segment)
    item(body, segment)[field] = value
    with pytest.raises(ValueError, match=r"PROTECTION_|decimal|number|validation error"):
        protection.parse_protection(read(native_row(segment)), body)


@pytest.mark.parametrize("segment", [B, OX, P])
def test_exact_id_symbol_client_binding_and_duplicate_id_remain_fail_closed(
    segment: ContractVenue,
) -> None:
    row = native_row(segment)
    fields = {
        B: ("orderLinkId", "symbol"),
        OX: ("algoClOrdId", "instId"),
        P: ("cliOrdId", "symbol"),
    }[segment]
    for field in fields:
        body = payload(segment)
        item(body, segment)[field] = "different-native-value"
        assert (
            protection.parse_protection(read(row), body).form is protection.ProtectionForm.INVALID
        )
    body = payload(segment)
    rows = (
        body["result"]["list"] if segment is B else body["data" if segment is OX else "openOrders"]
    )
    rows.append(copy.deepcopy(rows[0]))
    assert protection.parse_protection(read(row), body).form is protection.ProtectionForm.UNKNOWN


def test_raw_cross_store_id_cannot_turn_an_order_into_an_algo_snapshot() -> None:
    row = native_row(OX)
    assert isinstance(row, VenueAlgo)
    wrong = native_row(B)
    assert isinstance(wrong, VenueOrder)
    values = {name: getattr(wrong, name) for name in VenueOrder.model_fields}
    values.update(scope=row.scope, key=row.key, order_id=row.algo_id)
    crossed = VenueOrder.model_validate(values, strict=True)
    observed = protection.parse_protection(read(crossed), payload(OX))
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert observed.store is OrderStore.ORDER


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("order_type", OrderType.LIMIT),
        ("reduce_only", False),
        ("tif", TimeInForce.IOC),
        ("price", D(100)),
    ],
)
def test_raw_positive_flags_cannot_rewrite_conflicting_normalized_native_row(
    field: str, value: object
) -> None:
    row = native_row(B)
    assert isinstance(row, VenueOrder)
    values = {name: getattr(row, name) for name in VenueOrder.model_fields}
    values[field] = value
    changed = VenueOrder.model_validate(values, strict=True)
    assert (
        protection.parse_protection(read(changed), payload(B)).form
        is protection.ProtectionForm.INVALID
    )


def test_close_fraction_missing_capability_and_null_optional_limits_are_unknown() -> None:
    body = payload(OX)
    item(body, OX)["closeFraction"] = "1"
    observed = protection.parse_protection(read(native_row(OX)), body)
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert "close_fraction_capability_rule" in observed.missing_fields
    body = payload(P)
    item(body, P)["limitPrice"] = None
    assert (
        protection.parse_protection(read(native_row(P)), body).form
        is protection.ProtectionForm.UNKNOWN
    )


def test_supplied_read_and_payload_are_copied_and_form_is_recomputed() -> None:
    row, body = native_row(B), payload(B)
    observed = protection.parse_protection(read(row), body)
    assert observed.form is protection.ProtectionForm.FORM_VALID
    item(body, B)["closeOnTrigger"] = False
    object.__setattr__(row, "reduce_only", False)
    assert observed.form is protection.ProtectionForm.FORM_VALID
    changed = tuple(
        (name, False if name == "closeOnTrigger" else value)
        for name, value in observed.native_fields
    )
    assert replace(observed, native_fields=changed).form is protection.ProtectionForm.INVALID
    assert observed.row is not None
    object.__setattr__(observed.row, "quantity", 4.0)
    with pytest.raises(ValueError, match=r"PROTECTION_|decimal|number|validation error"):
        _ = observed.form


def test_foreign_ownership_and_position_geometry_are_not_claimed_by_form() -> None:
    row = native_row(B)
    assert isinstance(row, VenueOrder)
    values = {name: getattr(row, name) for name in VenueOrder.model_fields}
    values["ownership"] = Ownership.FOREIGN
    foreign = VenueOrder.model_validate(values, strict=True)
    observed = protection.parse_protection(read(foreign), payload(B))
    assert observed.form is protection.ProtectionForm.FORM_VALID
    assert observed.row is not None
    assert observed.row.ownership is Ownership.FOREIGN
    assert not hasattr(observed, "authenticated")
    assert not hasattr(observed, "position_protected")


@pytest.mark.parametrize("legacy", ["", "different"])
def test_empty_legacy_client_alias_is_not_a_second_order_and_conflicts_are_not_chosen(
    legacy: str,
) -> None:
    body = payload(OX)
    item(body, OX)["clOrdId"] = legacy
    observed = protection.parse_protection(read(native_row(OX)), body)
    expected = (
        protection.ProtectionForm.FORM_VALID if legacy == "" else protection.ProtectionForm.INVALID
    )
    assert observed.form is expected


@pytest.mark.parametrize(
    ("segment", "field"),
    [
        (B, "orderType"),
        (B, "triggerBy"),
        (B, "tpslMode"),
        (OX, "ordType"),
        (OX, "posSide"),
        (OX, "slTriggerPxType"),
        (P, "orderType"),
        (P, "triggerSignal"),
    ],
)
def test_unknown_native_enum_value_is_unknown_not_a_guessed_form(
    segment: ContractVenue, field: str
) -> None:
    body = payload(segment)
    item(body, segment)[field] = "future-native-enum"
    observed = protection.parse_protection(read(native_row(segment)), body)
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert field in observed.missing_fields


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("side", Side.UNKNOWN),
        ("status", OrderStatus.UNKNOWN),
        ("order_type", OrderType.UNKNOWN),
        ("family", ContractFamily.UNKNOWN),
    ],
)
def test_unknown_normalized_native_enum_is_not_superseded_by_raw_positive(
    field: str, value: object
) -> None:
    row = native_row(B)
    assert isinstance(row, VenueOrder)
    values = {name: getattr(row, name) for name in VenueOrder.model_fields}
    values[field] = value
    changed = VenueOrder.model_validate(values, strict=True)
    assert (
        protection.parse_protection(read(changed), payload(B)).form
        is protection.ProtectionForm.UNKNOWN
    )


@pytest.mark.parametrize("segment", [OX, P])
def test_unreported_native_expiry_is_not_invented_from_absent_wire_tif(
    segment: ContractVenue,
) -> None:
    row = native_row(segment)
    kind = type(row)
    values = {name: getattr(row, name) for name in kind.model_fields}
    values["tif"] = None
    changed = kind.model_validate(values, strict=True)
    observed = protection.parse_protection(read(changed), payload(segment))
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert observed.no_expiry is None
    assert "native_no_expiry" in observed.missing_fields


@pytest.mark.parametrize("segment", [B, OX, P])
def test_native_error_envelope_cannot_be_overridden_by_supplied_accepted_class(
    segment: ContractVenue,
) -> None:
    body = payload(segment)
    name, value = {B: ("retCode", 10001), OX: ("code", "51000"), P: ("result", "error")}[segment]
    body[name] = value
    observed = protection.parse_protection(read(native_row(segment)), body)
    assert observed.form is protection.ProtectionForm.UNKNOWN
    assert "native_outcome" in observed.missing_fields


@pytest.mark.parametrize(
    ("segment", "field", "value"), [(B, "retCode", False), (OX, "code", 0), (P, "result", True)]
)
def test_native_response_code_types_remain_strict(
    segment: ContractVenue, field: str, value: object
) -> None:
    body = payload(segment)
    body[field] = value
    with pytest.raises(ValueError, match="PROTECTION_NATIVE_CODE"):
        protection.parse_protection(read(native_row(segment)), body)


def test_oco_stop_leg_and_native_code_metadata_are_retained_without_tp_inference() -> None:
    body = payload(OX)
    item(body, OX).update(ordType="oco", tpTriggerPx="120", tpOrdPx="-1")
    row = native_row(OX)
    result: VenueResult[Row] = VenueResult(
        ClassifiedOutcome(OutcomeClass.ACCEPTED, "synthetic:read", 200),
        row,
        native_code="0",
    )
    observed = protection.parse_protection(result, body)
    assert observed.form is protection.ProtectionForm.FORM_VALID
    assert observed.trigger_price == D(80)
    assert observed.result.native_code == "0"


@pytest.mark.parametrize("segment", [B, P])
def test_untriggered_or_untouched_status_cannot_hide_consistent_nonzero_execution(
    segment: ContractVenue,
) -> None:
    row = native_row(segment)
    assert isinstance(row, VenueOrder)
    values = {name: getattr(row, name) for name in VenueOrder.model_fields}
    values["executed_quantity"] = D(1)
    changed = VenueOrder.model_validate(values, strict=True)
    body = payload(segment)
    if segment is B:
        item(body, segment).update(cumExecQty="1", leavesQty="3")
    else:
        item(body, segment).update(filledSize=1, unfilledSize=3)
    observed = protection.parse_protection(read(changed), body)
    assert observed.form is protection.ProtectionForm.INVALID
