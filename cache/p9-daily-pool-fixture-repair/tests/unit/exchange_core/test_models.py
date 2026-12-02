"""Normalised read models: Decimal only, frozen, strict, unknown enum values become UNKNOWN.

All fixtures are SYNTHETIC (see ``support.py``); the models are checked against the rules of
``trader_domain/exchange_models.py``, not against a live response.
"""

import json
import typing
from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from tests.unit.exchange_core.support import (
    AS_OF_NS,
    SYNTHETIC_TIME_MS,
    account_config_fields,
    account_fields,
    algo_fields,
    balance_fields,
    indicator_fields,
    instrument_fields,
    make_algo,
    make_balance,
    make_indicator,
    make_instrument,
    make_order,
    make_position,
    make_trading_status,
    order_fields,
    position_fields,
    restrictions_fields,
    symbol_config_fields,
)
from trader_domain.exchange_models import (
    ACCOUNT_SCOPE,
    AccountConfig,
    AccountSnapshot,
    AlgoOrder,
    AlgoStatus,
    ApiRestrictions,
    ApiTradingStatus,
    Balance,
    ContractType,
    ExchangeInfo,
    InstrumentSpec,
    MarginType,
    Order,
    OrderKind,
    OrderStatus,
    OrderType,
    Position,
    PositionDirection,
    PositionSide,
    RateLimit,
    RateLimitInterval,
    RateLimitType,
    Side,
    SymbolConfig,
    SymbolStatus,
    TimeInForce,
    TradingIndicator,
    WorkingOrders,
    to_decimal,
)

Builder = Callable[..., dict[str, Any]]

MODELS: tuple[tuple[type[BaseModel], Builder], ...] = (
    (Order, order_fields),
    (AlgoOrder, algo_fields),
    (Position, position_fields),
    (Balance, balance_fields),
    (AccountSnapshot, account_fields),
    (SymbolConfig, symbol_config_fields),
    (InstrumentSpec, instrument_fields),
    (TradingIndicator, indicator_fields),
)


def _is_decimal(annotation: object) -> bool:
    """True if a field annotation is Decimal, optionally wrapped in Annotated and/or Optional."""
    if annotation is Decimal:
        return True
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        return _is_decimal(typing.get_args(annotation)[0])
    return any(_is_decimal(arg) for arg in typing.get_args(annotation))


DECIMAL_FIELDS = [
    pytest.param(model, builder, name, id=f"{model.__name__}.{name}")
    for model, builder in MODELS
    for name, info in model.model_fields.items()
    if _is_decimal(info.annotation)
]


def test_the_introspection_found_the_decimal_fields() -> None:
    names = {param.id for param in DECIMAL_FIELDS}
    assert len(DECIMAL_FIELDS) == 50
    assert {"Order.price", "Position.position_amount", "InstrumentSpec.tick_size"} <= names
    assert {"AccountSnapshot.total_wallet_balance", "Balance.wallet_balance"} <= names


# --- floats are refused everywhere ------------------------------------------------------------


@pytest.mark.parametrize(("model", "builder", "name"), DECIMAL_FIELDS)
@pytest.mark.parametrize("bad", [1.5, 0.0, True, False, float("nan"), float("inf")])
def test_a_float_or_bool_is_refused_in_every_decimal_field(
    model: type[BaseModel], builder: Builder, name: str, bad: object
) -> None:
    model(**builder())  # the unmodified fields are valid, so the refusal below is the field's
    with pytest.raises(ValidationError) as raised:
        model(**builder(**{name: bad}))
    assert any(error["loc"] == (name,) for error in raised.value.errors())


@pytest.mark.parametrize(("model", "builder", "name"), DECIMAL_FIELDS)
@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-inf", "abc", "", "1_000", "0x10", "1e50"])
def test_text_that_is_not_a_finite_reasonable_number_is_refused(
    model: type[BaseModel], builder: Builder, name: str, bad: str
) -> None:
    with pytest.raises(ValidationError):
        model(**builder(**{name: bad}))


@pytest.mark.parametrize(("model", "builder", "name"), DECIMAL_FIELDS)
def test_text_int_and_decimal_are_accepted_exactly(
    model: type[BaseModel], builder: Builder, name: str
) -> None:
    for good, expected in (
        ("7.250", Decimal("7.250")),
        (7, Decimal(7)),
        (Decimal("7.5"), Decimal("7.5")),
    ):
        # an Order may not execute more than it asked for, so lift the original quantity
        lifted = {"original_quantity": "100"} if name == "executed_quantity" else {}
        built = model(**builder(**{name: good, **lifted}))
        value = getattr(built, name)
        assert type(value) is Decimal
        assert value == expected


def test_decimal_text_keeps_its_scale_and_is_never_a_float() -> None:
    order = make_order(price="0.10000000")
    assert str(order.price) == "0.10000000"
    assert order.price == Decimal("0.1")


def test_json_numbers_are_refused_json_strings_are_accepted() -> None:
    body = json.dumps(order_fields(price="100.50"))
    assert Order.model_validate_json(body).price == Decimal("100.50")
    as_number = json.dumps(order_fields(price=1.5))
    with pytest.raises(ValidationError):
        Order.model_validate_json(as_number)


def test_a_model_round_trips_through_json_without_a_float() -> None:
    position = make_position()
    again = Position.model_validate_json(position.model_dump_json())
    assert again == position
    assert json.loads(position.model_dump_json())["position_amount"] == "-0.500"


@pytest.mark.parametrize(
    "bad",
    [-1, "-0.0001"],
)
def test_a_negative_price_or_quantity_is_refused_but_a_signed_amount_is_not(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_order(price=bad)
    with pytest.raises(ValidationError):
        make_order(original_quantity=bad)
    assert make_position(position_amount=bad).position_amount < 0
    assert make_position(unrealized_pnl=bad).unrealized_pnl < 0
    assert make_balance(wallet_balance=bad).wallet_balance < 0


@pytest.mark.parametrize(
    "bad", [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")]
)
def test_to_decimal_refuses_a_non_finite_decimal_object(bad: Decimal) -> None:
    with pytest.raises(ValueError, match="finite"):
        to_decimal(bad)


@pytest.mark.parametrize("bad", [1.5, True, None, [], b"1", object()])
def test_to_decimal_refuses_other_types(bad: object) -> None:
    with pytest.raises(ValueError, match=r"float or bool|not a decimal"):
        to_decimal(bad)


def test_to_decimal_bounds_the_size_of_a_number() -> None:
    assert to_decimal("1." + "1" * 39) == Decimal("1." + "1" * 39)  # 40 digits
    with pytest.raises(ValueError, match="out of range"):
        to_decimal("1." + "1" * 40)  # 41 digits
    assert to_decimal("1e30") == Decimal("1e30")
    with pytest.raises(ValueError, match="out of range"):
        to_decimal("1e31")
    with pytest.raises(ValueError, match="out of range"):
        to_decimal("1e-31")


# --- integers, text and structure are strict --------------------------------------------------


@pytest.mark.parametrize("bad", [1.0, "1001", True, 0, -3])
def test_an_order_id_must_be_a_positive_plain_int(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_order(order_id=bad)


@pytest.mark.parametrize("bad", [1, "true", None, 0.0])
def test_boolean_flags_are_not_coerced(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_order(reduce_only=bad)
    with pytest.raises(ValidationError):
        AccountConfig(**account_config_fields(can_trade=bad))


@pytest.mark.parametrize("bad", ["", "btcusdt", "BTC USDT", "BTC\nUSDT", "X" * 65, 5, None])
def test_a_symbol_is_upper_case_text_without_whitespace(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_order(symbol=bad)


def test_a_non_ascii_upper_case_symbol_is_allowed() -> None:
    # BX-ENV-07: Binance lists symbols with non-ASCII characters; they are read, not rejected.
    assert make_order(symbol="币安人生USDT").symbol == "币安人生USDT"


def test_models_are_frozen_and_hashable_values() -> None:
    order = make_order()
    with pytest.raises(ValidationError):
        order.price = Decimal(1)  # type: ignore[misc]
    assert order.model_copy(update={"order_id": 5}).order_id == 5
    assert hash(order) == hash(make_order())


def test_unknown_fields_are_refused() -> None:
    for model, builder in MODELS:
        with pytest.raises(ValidationError):
            model(**builder(), surprise="x")


def test_a_missing_required_field_is_refused() -> None:
    for model, builder in MODELS:
        fields = builder()
        required = [n for n, info in model.model_fields.items() if info.is_required()]
        assert required
        for name in required:
            partial = {k: v for k, v in fields.items() if k != name}
            with pytest.raises(ValidationError):
                model(**partial)


# --- enumerations: unknown is UNKNOWN, never a success ---------------------------------------


def test_an_unknown_status_becomes_unknown_and_keeps_the_raw_text() -> None:
    order = make_order(status="PENDING_CANCEL_V9", exchange_status="PENDING_CANCEL_V9")
    assert order.status is OrderStatus.UNKNOWN
    assert order.exchange_status == "PENDING_CANCEL_V9"
    algo = make_algo(status="SOMETHING_NEW", exchange_status="SOMETHING_NEW")
    assert algo.status is AlgoStatus.UNKNOWN


@pytest.mark.parametrize(
    ("model", "builder", "field", "enum_type"),
    [
        (Order, order_fields, "side", Side),
        (Order, order_fields, "order_type", OrderType),
        (Order, order_fields, "time_in_force", TimeInForce),
        (Order, order_fields, "position_side", PositionSide),
        (SymbolConfig, symbol_config_fields, "margin_type", MarginType),
        (InstrumentSpec, instrument_fields, "contract_type", ContractType),
        (InstrumentSpec, instrument_fields, "status", SymbolStatus),
    ],
)
def test_every_enum_field_maps_an_unknown_value_to_unknown(
    model: type[BaseModel], builder: Builder, field: str, enum_type: type[StrEnum]
) -> None:
    built = model(**builder(**{field: "NOT_A_REAL_VALUE"}))
    assert getattr(built, field).value == "UNKNOWN"
    known = model(**builder(**{field: next(iter(enum_type)).value}))
    assert isinstance(getattr(known, field), enum_type)


@pytest.mark.parametrize("bad", [None, 5, 1.5, b"BUY"])
def test_an_enum_field_given_a_non_text_value_is_an_error_not_unknown(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_order(side=bad)


def test_a_status_is_never_inferred_from_a_neighbouring_field() -> None:
    order = make_order(status="UNHEARD_OF", executed_quantity="0.010", original_quantity="0.010")
    assert order.status is OrderStatus.UNKNOWN  # fully executed, but nobody said FILLED


def test_the_kind_tags_cannot_be_forged() -> None:
    assert make_order().kind is OrderKind.ORDER
    assert make_algo().kind is OrderKind.ALGO
    with pytest.raises(ValidationError):
        make_order(kind="ALGO")
    with pytest.raises(ValidationError):
        make_algo(kind="ORDER")


# --- invariants and derived values -----------------------------------------------------------


def test_executed_quantity_cannot_exceed_the_original() -> None:
    with pytest.raises(ValidationError, match="executed quantity exceeds"):
        make_order(original_quantity="0.010", executed_quantity="0.011")
    assert make_order(original_quantity="0.010", executed_quantity="0.010").remaining_quantity == 0
    assert make_order().remaining_quantity == Decimal("0.006")


def test_position_direction_follows_the_sign() -> None:
    assert make_position(position_amount="2").direction is PositionDirection.LONG
    assert make_position(position_amount="-2").direction is PositionDirection.SHORT
    flat = make_position(position_amount="0")
    assert flat.direction is PositionDirection.FLAT
    assert not flat.is_open
    assert make_position().is_open


def test_working_orders_hold_both_stores_and_count_them() -> None:
    working = WorkingOrders(
        normal=(make_order(), make_order(order_id=1002)),
        algo=(make_algo(),),
        as_of_utc_ns=AS_OF_NS,
    )
    assert working.total == 3


def test_working_orders_reject_duplicate_ids_within_a_store() -> None:
    with pytest.raises(ValidationError, match="duplicate order id"):
        WorkingOrders(normal=(make_order(), make_order()), algo=(), as_of_utc_ns=AS_OF_NS)
    with pytest.raises(ValidationError, match="duplicate algo id"):
        WorkingOrders(normal=(), algo=(make_algo(), make_algo()), as_of_utc_ns=AS_OF_NS)


def test_the_same_numeric_id_may_exist_in_both_stores() -> None:
    # EX-RV-03: the stores may overlap, so identity is (kind, id) and never the bare number.
    working = WorkingOrders(
        normal=(make_order(order_id=7),), algo=(make_algo(algo_id=7),), as_of_utc_ns=AS_OF_NS
    )
    assert working.total == 2


def test_working_orders_enforce_the_symbol_scope() -> None:
    with pytest.raises(ValidationError, match="outside the requested symbol scope"):
        WorkingOrders(
            normal=(make_order(symbol="ETHUSDT"),),
            algo=(),
            symbol_scope="BTCUSDT",
            as_of_utc_ns=AS_OF_NS,
        )
    with pytest.raises(ValidationError, match="outside the requested symbol scope"):
        WorkingOrders(
            normal=(),
            algo=(make_algo(symbol="ETHUSDT"),),
            symbol_scope="BTCUSDT",
            as_of_utc_ns=AS_OF_NS,
        )


def test_working_orders_cannot_be_built_with_one_store_missing() -> None:
    with pytest.raises(ValidationError):
        WorkingOrders(normal=(make_order(),), as_of_utc_ns=AS_OF_NS)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        WorkingOrders(algo=(make_algo(),), as_of_utc_ns=AS_OF_NS)  # type: ignore[call-arg]


def test_an_algo_order_before_trigger_has_no_actual_order() -> None:
    assert make_algo().actual_order_id is None
    assert make_algo(actual_order_id=99, status="TRIGGERED").actual_order_id == 99
    with pytest.raises(ValidationError):
        make_algo(actual_order_id="")  # the adapter maps the exchange's empty string to None


def test_account_snapshot_has_one_row_per_asset() -> None:
    with pytest.raises(ValidationError, match="duplicate asset"):
        AccountSnapshot(**account_fields(balances=(balance_fields(), balance_fields())))
    snapshot = AccountSnapshot(**account_fields())
    assert snapshot.balances[0].asset == "USDT"


def test_account_config_mode_helpers() -> None:
    config = AccountConfig(**account_config_fields())
    assert config.is_one_way
    assert config.is_single_asset
    hedge = AccountConfig(**account_config_fields(dual_side_position=True))
    assert not hedge.is_one_way
    multi = AccountConfig(**account_config_fields(multi_assets_margin=True))
    assert not multi.is_single_asset


def test_an_instrument_keeps_a_disabled_filter_as_zero_and_knows_if_it_trades() -> None:
    spec = make_instrument(min_price="0", max_price="0")
    assert spec.min_price == 0
    assert spec.is_trading
    assert not make_instrument(status="SETTLING").is_trading
    assert not make_instrument(status="TRADING_CANCEL_ONLY").is_trading
    assert make_instrument(status="BRAND_NEW_STATUS").status is SymbolStatus.UNKNOWN
    assert not make_instrument(status="BRAND_NEW_STATUS").is_trading


def test_exchange_info_looks_up_by_symbol_and_rejects_duplicates() -> None:
    info = ExchangeInfo(
        symbols=(make_instrument(), make_instrument(symbol="ETHUSDT", pair="ETHUSDT")),
        rate_limits=(
            RateLimit(
                rate_limit_type=RateLimitType.REQUEST_WEIGHT,
                interval=RateLimitInterval.MINUTE,
                interval_num=1,
                limit=2400,
            ),
            RateLimit(
                rate_limit_type=RateLimitType.ORDERS,
                interval=RateLimitInterval.SECOND,
                interval_num=10,
                limit=300,
            ),
        ),
        as_of_utc_ns=AS_OF_NS,
    )
    assert info.spec("ETHUSDT") is not None
    assert info.spec("DOGEUSDT") is None
    assert info.rate_limits[0].rate_limit_type is RateLimitType.REQUEST_WEIGHT
    with pytest.raises(ValidationError, match="duplicate symbol"):
        ExchangeInfo(symbols=(make_instrument(), make_instrument()), as_of_utc_ns=AS_OF_NS)


def test_a_clock_time_must_be_a_positive_instant() -> None:
    with pytest.raises(ValidationError):
        ExchangeInfo(symbols=(), as_of_utc_ns=0)
    with pytest.raises(ValidationError):
        make_position(update_time_ms=-1)


# --- API key restrictions: only an explicit False counts as safe ------------------------------


def test_a_clean_read_only_key_is_proven_clean() -> None:
    restrictions = ApiRestrictions(**restrictions_fields())
    assert restrictions.withdrawal_disabled
    assert restrictions.trading_scope_clean


@pytest.mark.parametrize(
    "field", ["enable_withdrawals", "enable_internal_transfer", "permits_universal_transfer"]
)
@pytest.mark.parametrize("value", [True, None])
def test_withdrawal_is_not_proven_disabled_unless_every_flag_is_explicitly_false(
    field: str, value: bool | None
) -> None:
    restrictions = ApiRestrictions(**restrictions_fields(**{field: value}))
    assert not restrictions.withdrawal_disabled


def test_an_empty_answer_proves_nothing() -> None:
    restrictions = ApiRestrictions()
    assert not restrictions.withdrawal_disabled
    assert not restrictions.trading_scope_clean


@pytest.mark.parametrize(
    "field", ["enable_spot_and_margin_trading", "enable_margin", "enable_portfolio_margin_trading"]
)
@pytest.mark.parametrize("value", [True, None])
def test_trading_scope_is_not_clean_unless_explicitly_false(field: str, value: bool | None) -> None:
    restrictions = ApiRestrictions(**restrictions_fields(**{field: value}))
    assert not restrictions.trading_scope_clean
    assert restrictions.withdrawal_disabled  # the two verdicts are independent


@pytest.mark.parametrize("bad", ["false", 0, "no"])
def test_restriction_flags_are_real_booleans(bad: object) -> None:
    with pytest.raises(ValidationError):
        ApiRestrictions(enable_withdrawals=bad)  # type: ignore[arg-type]


def test_the_account_can_withdraw_flag_is_data_not_proof() -> None:
    # BX-SEC-06: canWithdraw describes the account, not the key. The model carries it and the
    # restrictions verdict does not look at it.
    config = AccountConfig(**account_config_fields(can_withdraw=False))
    assert config.can_withdraw is False
    assert not ApiRestrictions().withdrawal_disabled


# --- apiTradingStatus: a lock, or a recovery still ahead, blocks trading -------------------------

HOUR_MS = 3_600_000
NOW_MS = SYNTHETIC_TIME_MS
"""The read moment of ``make_trading_status`` (``AS_OF_NS`` in whole milliseconds)."""


def test_the_read_moment_is_the_host_moment_in_whole_milliseconds() -> None:
    status = make_trading_status()
    assert status.as_of_ms == NOW_MS
    assert make_trading_status(as_of_utc_ns=AS_OF_NS + 999_999).as_of_ms == NOW_MS  # truncated
    assert make_trading_status(as_of_utc_ns=AS_OF_NS + 1_000_000).as_of_ms == NOW_MS + 1


@pytest.mark.parametrize(
    ("locked", "recover", "pending", "blocks"),
    [
        (False, None, False, False),
        (False, NOW_MS - HOUR_MS, False, False),  # a recovery in the past is over
        (False, NOW_MS, False, False),  # equal to the read moment: not ahead
        (False, NOW_MS + 1, True, True),  # one millisecond ahead is ahead
        (False, NOW_MS + HOUR_MS, True, True),  # not locked, but a recovery is still planned
        (True, None, False, True),  # locked with no recovery time given
        (True, NOW_MS - HOUR_MS, False, True),  # locked although the planned recovery has passed
        (True, NOW_MS + HOUR_MS, True, True),
    ],
)
def test_an_entry_blocks_trading_when_locked_or_when_its_recovery_is_ahead(
    locked: bool, recover: int | None, pending: bool, blocks: bool
) -> None:
    entry = make_indicator(is_locked=locked, planned_recover_time_ms=recover)
    assert entry.recovery_pending(NOW_MS) is pending
    assert entry.blocks_trading(NOW_MS) is blocks


def test_the_status_names_the_blocking_entries_in_the_order_it_has_them() -> None:
    quiet = make_indicator(scope="ETHUSDT")
    locked = make_indicator(scope="BTCUSDT", is_locked=True)
    ahead = make_indicator(
        scope=ACCOUNT_SCOPE, indicator="TMV", planned_recover_time_ms=NOW_MS + HOUR_MS
    )
    status = make_trading_status(quiet, locked, ahead)
    assert status.blocking() == (locked, ahead)
    assert make_trading_status(quiet).blocking() == ()
    assert make_trading_status().blocking() == ()  # "no indicator" is what the exchange said


def test_the_judgement_uses_the_read_moment_and_not_the_clock_of_the_test() -> None:
    entry = make_indicator(planned_recover_time_ms=NOW_MS + HOUR_MS)
    assert make_trading_status(entry).blocking() == (entry,)
    later = make_trading_status(entry, as_of_utc_ns=AS_OF_NS + 2 * HOUR_MS * 1_000_000)
    assert later.blocking() == ()


@pytest.mark.parametrize("bad", ["", "ufr" + chr(10), "U" + chr(0) + "FR", "U" * 129, 5, None])
def test_an_indicator_name_is_printable_bounded_text(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_indicator(indicator=bad)


@pytest.mark.parametrize("bad", ["btcusdt", "BTC USDT", "", "X" * 65, 5, None])
def test_the_scope_of_an_entry_is_a_symbol_or_the_account(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_indicator(scope=bad)
    assert make_indicator(scope=ACCOUNT_SCOPE).scope == "ACCOUNT"


@pytest.mark.parametrize("bad", ["true", 1, 0, None])
def test_the_lock_flag_is_a_real_boolean(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_indicator(is_locked=bad)


@pytest.mark.parametrize("bad", [-1, 1.5, "1545741270000", True])
def test_a_recovery_time_is_a_non_negative_whole_number_of_milliseconds(bad: object) -> None:
    with pytest.raises(ValidationError):
        make_indicator(planned_recover_time_ms=bad)


def test_the_status_is_frozen_and_needs_a_positive_read_moment() -> None:
    status = make_trading_status(make_indicator())
    with pytest.raises(ValidationError):
        status.indicators = ()  # type: ignore[misc]
    with pytest.raises(ValidationError):
        ApiTradingStatus(indicators=(), as_of_utc_ns=0)
