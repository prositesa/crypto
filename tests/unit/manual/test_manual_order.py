"""P17 manual boundary: independent request/id vectors and original intent semantics.

No test equates a form mapping with risk approval, actual ownership, a trigger firing or LIVE.
"""

import base64
import hashlib
import json
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.risk.input_support import make_coin_m_spec, make_spec
from tests.unit.risk.support import make_limits
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.manual_order import (
    FormRefusal,
    ManualFormCode,
    ManualIntentContext,
    ManualOrderForm,
    MappedManualOrder,
    manual_client_id,
    map_form_to_intent,
    parse_manual_order,
)
from trader_domain.risk_intent import (
    IntentAction,
    IntentOrigin,
    OrderKind,
    RiskBook,
    TimeInForce,
    TradeIntent,
)

REQUEST_ID: Final = "6f487d96-006c-4b66-bc87-0c5732318851"
OTHER_REQUEST_ID: Final = "0282242f-65dc-4305-a7bf-65236c431d5f"
STRATEGY: Final = "manual@v1.0#31858dba"
TRADE: Final = "trd_01JA0000000000000000000000"
TARGET: Final = "manL0001JA0000000000000000000000"
AT_UTC_NS: Final = 1_791_619_200_000_000_000
RFC4648: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _form(**changes: object) -> dict[str, Any]:
    """Explicit external form, with independently chosen prices and fractions."""
    return {
        "request_id": REQUEST_ID,
        "choice": "LIMIT",
        "venue": "USD_M",
        "symbol": "BTCUSDT",
        "side": "LONG",
        "price": "125.0",
        "time_in_force": "FOK",
        "trigger": None,
        "sizing": {"basis": "RISK_FRACTION", "value": "0.003"},
        "protection": {
            "stop": {"trigger_price": "120.0", "working_type": "MARK_PRICE"},
            "take_profits": [
                {"trigger_price": "135.0", "fraction_of_position": "0.4"},
                {"trigger_price": "145.0", "fraction_of_position": "0.6"},
            ],
            "trailing": None,
        },
        "leverage_request": 2,
        "margin_type_pref": "ISOLATED",
        "timeframe": "1h",
        "target_order_id": None,
        **changes,
    }


def _context(**changes: object) -> ManualIntentContext:
    return ManualIntentContext.model_validate(
        {
            "book": "LIVE",
            "strategy_version_id": STRATEGY,
            "reference_symbol": "BTCUSDT",
            "trade_ref": "NEW",
            "target_ref": "NONE",
            "leg": 0,
            "created_utc_ns": AT_UTC_NS,
            **changes,
        }
    )


def _map(**changes: object) -> MappedManualOrder | FormRefusal:
    return map_form_to_intent(
        ManualOrderForm.model_validate(_form(**changes)),
        make_spec(tick=Decimal("0.1")),
        make_limits(),
        context=_context(),
    )


def _base32(raw: bytes) -> str:
    return (
        base64.b32encode(raw)
        .decode("ascii")
        .rstrip("=")
        .translate(str.maketrans(RFC4648, CROCKFORD))[:26]
    )


def _digest(value: dict[str, object]) -> bytes:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).digest()


def test_limit_preserves_exact_requested_terms_without_approval_or_authority() -> None:
    result = _map()
    assert isinstance(result, MappedManualOrder)
    intent = result.intent
    assert isinstance(intent, TradeIntent)
    assert intent.origin is IntentOrigin.MANUAL
    assert intent.book is RiskBook.LIVE
    assert intent.action is IntentAction.ENTER_LONG
    assert intent.order_kind is OrderKind.LIMIT
    assert intent.time_in_force is TimeInForce.FOK
    assert result.effective.tif_effective is TimeInForce.FOK
    assert result.effective.reduce_only is False
    assert intent.entry_price is not None
    assert Fraction(intent.entry_price) == 125
    assert intent.sizing is not None
    assert Fraction(intent.sizing.value) == Fraction(3, 1000)
    assert intent.protection is not None
    assert intent.protection.stop is not None
    assert Fraction(intent.protection.stop.trigger_price) == 120
    assert [Fraction(tp.trigger_price) for tp in intent.protection.take_profits] == [135, 145]
    assert [Fraction(tp.fraction_of_position) for tp in intent.protection.take_profits] == [
        Fraction(2, 5),
        Fraction(3, 5),
    ]
    assert intent.authority_ref is None
    assert intent.authority_kind is None
    assert intent.authority_valid_until_utc_ns is None
    assert intent.decision_id is None
    assert intent.created_utc_ns == AT_UTC_NS


def test_manual_identity_reuses_original_intent_scheme_and_client_dispatch_scheme() -> None:
    result = _map()
    assert isinstance(result, MappedManualOrder)
    expected_intent_id = "ti_" + _base32(
        _digest(
            {
                "v": 2,
                "strategy_version_id": STRATEGY,
                "book": "LIVE",
                "venue": "USD_M",
                "symbol": "BTCUSDT",
                "action": "ENTER_LONG",
                "trade_ref": "NEW",
                "target_ref": "NONE",
                "trigger_ref": "manual:" + REQUEST_ID,
                "leg": 0,
            }
        )
    )
    assert result.intent.intent_id == expected_intent_id
    key = DispatchKey(result.intent.intent_id, DispatchPurpose.PRIMARY, 3, 1)
    expected_client = "manL03" + _base32(
        _digest(
            {
                "v": 1,
                "ti": expected_intent_id,
                "revision": 2,
                "purpose": "PRIMARY",
                "attempt": 3,
                "slice": 1,
                "venue": "USD_M",
                "book": "L",
            }
        )
    )
    assert manual_client_id(result.intent, key, revision=2) == expected_client


def test_identical_retry_and_changed_payload_have_distinct_content_bindings() -> None:
    first, replay, changed = _map(), _map(), _map(price="126.0")
    another = _map(request_id=OTHER_REQUEST_ID)
    assert isinstance(first, MappedManualOrder)
    assert isinstance(replay, MappedManualOrder)
    assert isinstance(changed, MappedManualOrder)
    assert isinstance(another, MappedManualOrder)
    assert first == replay
    assert first.intent.intent_id == changed.intent.intent_id
    assert first.request_sha256 != changed.request_sha256
    assert first.intent.intent_id != another.intent.intent_id
    assert first.request_id == changed.request_id
    # Durable runtime, rather than intent-id reuse alone, must reject the changed association.


@pytest.mark.parametrize(
    "extra",
    [
        {"book": "PAPER"},
        {"origin": "AI"},
        {"approved_quantity": "1.0"},
        {"authority_ref": "supplied"},
        {"created_utc_ns": AT_UTC_NS},
        {"quantity": "1.0"},
        {"time_in_force": "GTD"},
        {"choice": "AMEND"},
    ],
)
def test_form_has_no_authority_time_quantity_or_later_feature_fields(
    extra: dict[str, object],
) -> None:
    assert parse_manual_order(json.dumps(_form(**extra)).encode()) == FormRefusal(
        ManualFormCode.MALFORMED
    )


@pytest.mark.parametrize("money", [125, 125.5, True, "1.25e2", "+125", "NaN", "Infinity"])
def test_money_is_plain_decimal_text_and_never_coerced(money: object) -> None:
    assert parse_manual_order(json.dumps(_form(price=money)).encode()) == FormRefusal(
        ManualFormCode.MALFORMED
    )


def test_parser_refuses_duplicate_keys_and_oversized_or_nonobject_input() -> None:
    original = json.dumps(_form()).encode()
    duplicate = original[:-1] + b', "price": "127.0"}'
    for raw in (duplicate, b"[]", b"{}", b"null", b" " * 65_537):
        assert parse_manual_order(raw) == FormRefusal(ManualFormCode.MALFORMED)


@pytest.mark.parametrize(
    "request_id",
    [
        REQUEST_ID.upper(),
        "6f487d96-006c-1b66-bc87-0c5732318851",
        "not-an-id",
        "00000000-0000-0000-0000-000000000000",
    ],
)
def test_request_id_is_a_canonical_client_uuid4(request_id: str) -> None:
    with pytest.raises(ValidationError):
        ManualOrderForm.model_validate(_form(request_id=request_id))


def test_stop_required_and_take_profit_total_bounded_by_original_protection_contract() -> None:
    missing_stop = _form()["protection"]
    missing_stop["stop"] = None
    too_many = _form()["protection"]
    too_many["take_profits"] *= 2
    excessive = _form()["protection"]
    excessive["take_profits"][0]["fraction_of_position"] = "0.5"
    trailing = _form()["protection"]
    trailing["trailing"] = {"activation_price": None, "callback_rate": "0.001"}
    for protection in (missing_stop, too_many, excessive, trailing):
        assert parse_manual_order(json.dumps(_form(protection=protection)).encode()) == FormRefusal(
            ManualFormCode.MALFORMED
        )


def test_form_prices_use_the_real_tick_with_no_silent_rounding() -> None:
    assert _map(price="125.05") == FormRefusal(ManualFormCode.PRICE_OFF_TICK)


def test_entry_stop_and_take_profits_must_point_to_the_correct_side() -> None:
    assert _map(side="SHORT") == FormRefusal(ManualFormCode.STOP_SIDE)
    protection = _form()["protection"]
    protection["take_profits"][0]["trigger_price"] = "115.0"
    assert _map(protection=protection) == FormRefusal(ManualFormCode.TAKE_PROFIT_SIDE)
    short = _form()["protection"]
    short["stop"]["trigger_price"] = "130.0"
    short["take_profits"][0]["trigger_price"] = "115.0"
    short["take_profits"][1]["trigger_price"] = "105.0"
    result = _map(side="SHORT", protection=short)
    assert isinstance(result, MappedManualOrder)
    assert result.intent.action is IntentAction.ENTER_SHORT


def test_limit_and_symbol_boundaries_use_actual_supplied_models() -> None:
    form = ManualOrderForm.model_validate(_form())
    rules = make_spec(tick=Decimal("0.1"))
    limits = make_limits()
    maximum = min(limits.max_leverage, limits.family_limits(rules.family).max_leverage)
    assert _map(leverage_request=maximum + 1) == FormRefusal(ManualFormCode.LIMIT_EXCEEDED)
    assert map_form_to_intent(
        form, make_spec(symbol="ETHUSDT"), limits, context=_context()
    ) == FormRefusal(ManualFormCode.INSTRUMENT_MISMATCH)
    assert map_form_to_intent(form, rules, limits, context=_context(book="PAPER")) == FormRefusal(
        ManualFormCode.LIVE_ONLY
    )


@pytest.mark.parametrize("tif", ["GTC", "IOC", "FOK", "GTX"])
def test_manual_limit_preserves_the_users_choice_without_forcing_bot_maker_policy(tif: str) -> None:
    result = _map(time_in_force=tif)
    assert isinstance(result, MappedManualOrder)
    assert result.intent.time_in_force is TimeInForce(tif)
    assert result.effective.tif_effective is TimeInForce(tif)


def test_market_keeps_original_risk_and_planning_source_for_the_protected_ioc() -> None:
    result = _map(choice="MARKET", price=None, time_in_force=None)
    assert isinstance(result, MappedManualOrder)
    assert result.intent.order_kind is OrderKind.MARKET
    assert result.intent.entry_price is None
    assert result.intent.time_in_force is None
    assert result.effective.kind is OrderKind.LIMIT
    assert result.effective.tif_effective is TimeInForce.IOC
    assert result.effective.reduce_only is False


@pytest.mark.parametrize("choice", ["STOP_LIMIT", "STOP_MARKET"])
def test_stop_form_cannot_invent_a_trigger_firing(choice: str) -> None:
    assert _map(
        choice=choice,
        price="125.0" if choice == "STOP_LIMIT" else None,
        time_in_force=None,
        trigger={"trigger_price": "124.0", "working_type": "MARK_PRICE"},
    ) == FormRefusal(ManualFormCode.CONDITIONAL_ENGINE_REQUIRED)


def _exit_form(choice: str, target: str | None = None) -> ManualOrderForm:
    return ManualOrderForm.model_validate(
        _form(
            choice=choice,
            side=None,
            price=None,
            time_in_force=None,
            sizing=None,
            protection=None,
            leverage_request=None,
            margin_type_pref=None,
            timeframe=None,
            target_order_id=target,
        )
    )


def test_close_keeps_original_risk_reducing_market_semantics_without_entry_filters() -> None:
    result = map_form_to_intent(
        _exit_form("CLOSE"),
        make_spec(family=ContractFamily.UNKNOWN, status_raw="TRADING_HALT"),
        make_limits(),
        context=_context(trade_ref=TRADE, leg=1),
    )
    assert isinstance(result, MappedManualOrder)
    assert result.intent.action is IntentAction.CLOSE
    assert result.intent.order_kind is OrderKind.MARKET
    assert result.intent.entry_price is None
    assert result.intent.time_in_force is None
    assert result.intent.protection is None
    assert result.effective.reduce_only is True


def test_cancel_binds_actual_manual_entry_identity_but_does_not_claim_ownership() -> None:
    result = map_form_to_intent(
        _exit_form("CANCEL", TARGET),
        make_spec(),
        make_limits(),
        context=_context(trade_ref=TRADE, target_ref=TARGET, leg=1),
    )
    assert isinstance(result, MappedManualOrder)
    assert result.intent.action is IntentAction.CANCEL_ENTRY
    assert result.intent.target_ref == TARGET
    assert result.intent.order_kind is None
    refused = map_form_to_intent(
        _exit_form("CANCEL", TARGET),
        make_spec(),
        make_limits(),
        context=_context(trade_ref=TRADE, leg=1),
    )
    assert refused == FormRefusal(ManualFormCode.IDENTITY_MISMATCH)


def test_entry_cannot_acquire_an_existing_trade_or_an_order_target() -> None:
    assert map_form_to_intent(
        ManualOrderForm.model_validate(_form()),
        make_spec(tick=Decimal("0.1")),
        make_limits(),
        context=_context(trade_ref=TRADE),
    ) == FormRefusal(ManualFormCode.IDENTITY_MISMATCH)


def test_removed_products_cannot_enter_but_existing_position_can_still_close() -> None:
    inverse = make_coin_m_spec()
    assert map_form_to_intent(
        ManualOrderForm.model_validate(_form(venue="COIN_M", symbol=inverse.symbol)),
        inverse,
        make_limits(),
        context=_context(),
    ) == FormRefusal(ManualFormCode.UNSUPPORTED_PRODUCT)
    for margin in ("BTC", "USD1"):
        assert map_form_to_intent(
            ManualOrderForm.model_validate(_form()),
            make_spec(margin_asset=margin),
            make_limits(),
            context=_context(),
        ) == FormRefusal(ManualFormCode.UNSUPPORTED_PRODUCT)
    close = _exit_form("CLOSE")
    inverse_close = ManualOrderForm.model_validate(
        {**close.model_dump(mode="json"), "venue": "COIN_M", "symbol": inverse.symbol}
    )
    result = map_form_to_intent(
        inverse_close, inverse, make_limits(), context=_context(trade_ref=TRADE, leg=1)
    )
    assert isinstance(result, MappedManualOrder)
    assert result.intent.action is IntentAction.CLOSE


def test_client_id_helper_refuses_another_original_dispatch_or_purpose() -> None:
    first, other = _map(), _map(request_id=OTHER_REQUEST_ID)
    assert isinstance(first, MappedManualOrder)
    assert isinstance(other, MappedManualOrder)
    for key in (
        DispatchKey(other.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        DispatchKey(first.intent.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0),
    ):
        with pytest.raises(ValueError, match="original manual LIVE entry PRIMARY"):
            manual_client_id(first.intent, key, revision=0)


def test_runtime_context_rejects_fabricated_permission_and_non_native_times() -> None:
    for extra in ({"approved": True}, {"created_utc_ns": True}, {"created_utc_ns": 1.5}):
        with pytest.raises(ValidationError):
            _context(**extra)
