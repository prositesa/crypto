"""Parsers of the signed answers, against SYNTHETIC bodies shaped after research/binance.md.

NEVER seen from the real exchange: no key exists in Phase 2. What these tests can prove is that the
parsers follow the documented field lists, fail closed on a missing field, refuse floats and
non-boolean flags, surface unknown enumeration values and tolerate new fields. Whether the real
answers have these shapes is checked by the user's first signed read (``ctl exchange status``).
"""

import copy
from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_read import fixtures
from trader.adapters.binance.parse_account import (
    parse_account,
    parse_account_config,
    parse_api_restrictions,
    parse_balances,
    parse_commission_rate,
    parse_multi_assets_mode,
    parse_position_mode,
    parse_positions,
    parse_symbol_configs,
)
from trader.adapters.binance.parse_orders import (
    combine_working_orders,
    parse_algo_orders,
    parse_orders,
)
from trader.adapters.binance.parsing import ParseContext, ParseFailure
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    OrderType,
    PositionDirection,
    PositionSide,
    Side,
    TimeInForce,
    WorkingType,
)

AS_OF = 1_791_504_000_000_000_000


def ctx() -> ParseContext:
    """A fresh parse context."""
    return ParseContext(as_of_utc_ns=AS_OF)


def without(row: dict[str, Any], key: str) -> dict[str, Any]:
    """A copy of ``row`` without ``key``."""
    result = copy.deepcopy(row)
    del result[key]
    return result


# --- balances -----------------------------------------------------------------------------------


def test_balances_map_the_documented_keys() -> None:
    balances = parse_balances(fixtures.balance_rows())
    usdt = balances[0]
    assert usdt.asset == "USDT"
    assert usdt.wallet_balance == Decimal("1000.50000000")  # the key is "balance"
    assert usdt.available_balance == Decimal("900.25000000")
    assert usdt.cross_wallet_balance == Decimal("1000.50000000")
    assert usdt.cross_unrealized_pnl == Decimal(0)
    assert usdt.max_withdraw_amount == Decimal("900.25000000")
    assert usdt.margin_available is True
    assert usdt.update_time_ms == fixtures.SYNTHETIC_TIME_MS


@pytest.mark.parametrize("key", ["asset", "balance", "availableBalance"])
def test_a_balance_row_without_a_required_key_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_balances([without(fixtures.balance_row(), key)])


@pytest.mark.parametrize(
    "key",
    ["crossWalletBalance", "crossUnPnl", "maxWithdrawAmount", "marginAvailable", "updateTime"],
)
def test_the_optional_keys_of_a_balance_row_may_be_absent(key: str) -> None:
    (balance,) = parse_balances([without(fixtures.balance_row(), key)])
    assert balance.wallet_balance == Decimal("1000.50000000")


def test_an_empty_balance_array_is_a_valid_answer_and_a_non_array_is_not() -> None:
    assert parse_balances([]) == ()
    not_arrays: list[Any] = [{}, "x", None, {"balances": []}]
    for raw in not_arrays:
        with pytest.raises(ParseFailure):
            parse_balances(raw)


def test_a_duplicate_asset_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_balances([fixtures.balance_row("USDT"), fixtures.balance_row("USDT")])


@pytest.mark.parametrize("value", [1000.5, True, None, "abc", "1e999999", "NaN", "Infinity", ""])
def test_a_balance_that_is_not_an_exact_number_fails(value: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_balances([fixtures.balance_row(balance=value)])


def test_a_balance_may_be_negative_but_an_available_balance_is_a_number_too() -> None:
    (balance,) = parse_balances([fixtures.balance_row(balance="-3.5", availableBalance="-3.5")])
    assert balance.wallet_balance == Decimal("-3.5")


# --- account ------------------------------------------------------------------------------------


def test_account_totals_and_assets_are_mapped() -> None:
    snapshot = parse_account(fixtures.account_body(), ctx())
    assert snapshot.total_wallet_balance == Decimal("1000.50000000")
    assert snapshot.total_margin_balance == Decimal("998.00000000")
    assert snapshot.available_balance == Decimal("900.25000000")
    assert snapshot.total_unrealized_pnl == Decimal("-2.50000000")
    assert {b.asset for b in snapshot.balances} == {"USDT", "BNB"}
    assert snapshot.as_of_utc_ns == AS_OF


@pytest.mark.parametrize(
    "key", ["totalWalletBalance", "totalMarginBalance", "availableBalance", "assets"]
)
def test_an_account_answer_without_a_total_or_the_assets_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_account(without(fixtures.account_body(), key), ctx())


def test_an_asset_row_without_its_wallet_key_fails_loudly() -> None:
    """The keys of the assets rows are REQUIRES_VERIFICATION: a mismatch must not read as zero."""
    body = fixtures.account_body()
    del body["assets"][0]["walletBalance"]
    with pytest.raises(ParseFailure):
        parse_account(body, ctx())


def test_an_account_with_a_duplicate_asset_fails() -> None:
    body = fixtures.account_body(assets=[fixtures.asset_row("USDT"), fixtures.asset_row("USDT")])
    with pytest.raises(ParseFailure):
        parse_account(body, ctx())


def test_the_positions_key_of_the_account_is_ignored_here() -> None:
    body = fixtures.account_body(positions=[{"symbol": "ABCUSDT", "garbage": True}])
    assert parse_account(body, ctx()).total_wallet_balance == Decimal("1000.50000000")


# --- positions ----------------------------------------------------------------------------------


def test_a_short_position_row_is_mapped_with_its_sign() -> None:
    (position,) = parse_positions([fixtures.position_row()], ctx())
    assert position.symbol == "ABCUSDT"
    assert position.position_side is PositionSide.BOTH
    assert position.position_amount == Decimal("-0.250")
    assert position.direction is PositionDirection.SHORT
    assert position.is_open
    assert position.entry_price == Decimal("100.10")
    assert position.mark_price == Decimal("101.00")
    assert position.unrealized_pnl == Decimal("-0.22500000")  # key "unRealizedProfit"
    assert position.liquidation_price == Decimal("150.30")
    assert position.notional == Decimal("-25.25000000")
    assert position.margin_asset == "USDT"
    assert position.break_even_price == Decimal("100.05")
    assert position.isolated_margin == Decimal("25.00000000")
    assert position.adl == 2
    assert position.update_time_ms == fixtures.SYNTHETIC_TIME_MS


def test_a_flat_row_is_kept_and_reads_as_not_open() -> None:
    (position,) = parse_positions([fixtures.flat_position_row()], ctx())
    assert not position.is_open
    assert position.direction is PositionDirection.FLAT
    assert position.liquidation_price == 0


def test_no_rows_is_a_valid_answer() -> None:
    assert parse_positions([], ctx()) == ()


@pytest.mark.parametrize(
    "key",
    [
        "symbol",
        "positionSide",
        "positionAmt",
        "entryPrice",
        "markPrice",
        "unRealizedProfit",
        "liquidationPrice",
        "notional",
        "updateTime",
    ],
)
def test_a_position_row_without_a_required_key_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_positions([without(fixtures.position_row(), key)], ctx())


@pytest.mark.parametrize(
    "key",
    [
        "breakEvenPrice",
        "isolatedMargin",
        "isolatedWallet",
        "marginAsset",
        "initialMargin",
        "maintMargin",
        "positionInitialMargin",
        "openOrderInitialMargin",
        "adl",
    ],
)
def test_the_optional_keys_of_a_position_row_may_be_absent(key: str) -> None:
    (position,) = parse_positions([without(fixtures.position_row(), key)], ctx())
    assert position.symbol == "ABCUSDT"


def test_hedge_mode_rows_of_one_symbol_are_distinct_by_side() -> None:
    rows = [
        fixtures.position_row("ABCUSDT", positionSide="LONG", positionAmt="0.1"),
        fixtures.position_row("ABCUSDT", positionSide="SHORT", positionAmt="-0.1"),
    ]
    assert len(parse_positions(rows, ctx())) == 2


def test_a_repeated_symbol_and_side_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_positions([fixtures.position_row(), fixtures.position_row()], ctx())


def test_an_unknown_position_side_is_surfaced_not_coerced() -> None:
    context = ctx()
    (position,) = parse_positions([fixtures.position_row(positionSide="NET")], context)
    assert position.position_side is PositionSide.UNKNOWN
    assert [(u.field, u.value) for u in context.unknown] == [("positionRisk.positionSide", "NET")]


def test_a_negative_price_or_a_float_quantity_fails() -> None:
    bad_values: list[tuple[str, Any]] = [
        ("markPrice", "-1"),
        ("positionAmt", 0.25),
        ("entryPrice", True),
    ]
    for key, value in bad_values:
        row = fixtures.position_row()
        row[key] = value
        with pytest.raises(ParseFailure):
            parse_positions([row], ctx())


def test_a_parse_failure_never_holds_a_value() -> None:
    with pytest.raises(ParseFailure) as raised:
        parse_positions([fixtures.position_row(positionAmt="CANARY-PNL-4471")], ctx())
    assert "CANARY" not in str(raised.value)


# --- orders (normal store) ----------------------------------------------------------------------


def test_a_normal_order_row_is_mapped() -> None:
    (order,) = parse_orders([fixtures.order_row()], ctx())
    assert order.order_id == 1001
    assert order.client_order_id == "ent-SYNTHETIC00000000000000001001"
    assert order.side is Side.BUY
    assert order.order_type is OrderType.LIMIT
    assert order.status is OrderStatus.PARTIALLY_FILLED
    assert order.exchange_status == "PARTIALLY_FILLED"
    assert order.time_in_force is TimeInForce.GTD
    assert order.price == Decimal("99.50")
    assert order.average_price == Decimal("99.50")
    assert order.original_quantity == Decimal("0.500")
    assert order.executed_quantity == Decimal("0.200")
    assert order.remaining_quantity == Decimal("0.300")
    assert order.working_type is WorkingType.CONTRACT_PRICE
    assert order.reduce_only is False
    assert order.close_position is False
    assert order.good_till_date_ms == fixtures.SYNTHETIC_TIME_MS + 900_000
    assert order.created_time_ms == fixtures.SYNTHETIC_TIME_MS
    assert order.update_time_ms == fixtures.SYNTHETIC_TIME_MS + 5


def test_a_goodtilldate_of_zero_means_none() -> None:
    (order,) = parse_orders([fixtures.order_row(goodTillDate=0)], ctx())
    assert order.good_till_date_ms is None


@pytest.mark.parametrize(
    "key",
    [
        "symbol",
        "orderId",
        "clientOrderId",
        "side",
        "type",
        "status",
        "positionSide",
        "price",
        "origQty",
        "executedQty",
        "reduceOnly",
        "closePosition",
    ],
)
def test_an_order_row_without_a_required_key_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_orders([without(fixtures.order_row(), key)], ctx())


@pytest.mark.parametrize(
    "key",
    [
        "avgPrice",
        "stopPrice",
        "timeInForce",
        "workingType",
        "priceProtect",
        "goodTillDate",
        "time",
        "updateTime",
    ],
)
def test_the_optional_keys_of_an_order_row_may_be_absent(key: str) -> None:
    (order,) = parse_orders([without(fixtures.order_row(), key)], ctx())
    assert order.order_id == 1001


def test_an_order_whose_executed_quantity_exceeds_the_original_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_orders([fixtures.order_row(executedQty="0.600")], ctx())


@pytest.mark.parametrize("flag", ["yes", 1, "TRUE", None])
def test_a_flag_that_is_not_a_boolean_fails(flag: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_orders([fixtures.order_row(reduceOnly=flag)], ctx())


def test_a_flag_sent_as_the_text_true_or_false_is_accepted() -> None:
    (order,) = parse_orders([fixtures.order_row(reduceOnly="true", closePosition="false")], ctx())
    assert order.reduce_only is True
    assert order.close_position is False


def test_unknown_enumeration_values_of_an_order_are_surfaced() -> None:
    context = ctx()
    (order,) = parse_orders(
        [
            fixtures.order_row(
                status="PENDING_CANCEL_X", type="ICEBERG", side="HOLD", timeInForce="GTE_GTC"
            )
        ],
        context,
    )
    assert order.status is OrderStatus.UNKNOWN
    assert order.exchange_status == "PENDING_CANCEL_X"  # the raw text is kept beside the enum
    assert order.order_type is OrderType.UNKNOWN
    assert order.side is Side.UNKNOWN
    assert order.time_in_force is TimeInForce.UNKNOWN
    assert {(u.field, u.value) for u in context.unknown} == {
        ("openOrders.status", "PENDING_CANCEL_X"),
        ("openOrders.type", "ICEBERG"),
        ("openOrders.side", "HOLD"),
        ("openOrders.timeInForce", "GTE_GTC"),
    }


def test_a_duplicate_order_id_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_orders([fixtures.order_row(order_id=7), fixtures.order_row(order_id=7)], ctx())


def test_new_fields_of_an_order_row_are_tolerated() -> None:
    (order,) = parse_orders([fixtures.order_row(brandNew="x", priceMatch="OPPONENT_5")], ctx())
    assert order.symbol == "ABCUSDT"


# --- algo orders --------------------------------------------------------------------------------


def test_an_algo_row_is_mapped() -> None:
    (algo,) = parse_algo_orders([fixtures.algo_row()], ctx())
    assert algo.algo_id == 2001
    assert algo.client_algo_id == "stp-SYNTHETIC00000000000000002001"
    assert algo.algo_type == "CONDITIONAL"
    assert algo.order_type is OrderType.STOP_MARKET
    assert algo.status is AlgoStatus.NEW
    assert algo.exchange_status == "NEW"
    assert algo.side is Side.BUY
    assert algo.quantity == Decimal("0.250")
    assert algo.trigger_price == Decimal("104.00")
    assert algo.working_type is WorkingType.MARK_PRICE
    assert algo.reduce_only is True
    assert algo.close_position is False
    assert algo.actual_order_id is None  # "" before the trigger (BX-ALG-07)
    assert algo.trigger_time_ms is None  # 0 means not triggered
    assert algo.created_time_ms == fixtures.SYNTHETIC_TIME_MS


@pytest.mark.parametrize("raw", ["", "0", 0, None])
def test_an_untriggered_actual_order_id_is_none(raw: Any) -> None:
    row = fixtures.algo_row(actualOrderId=raw)
    (algo,) = parse_algo_orders([row], ctx())
    assert algo.actual_order_id is None


@pytest.mark.parametrize("raw", ["987654321", 987654321])
def test_a_triggered_algo_order_carries_the_engine_order_id(raw: Any) -> None:
    row = fixtures.algo_row(
        algoStatus="TRIGGERED",
        actualOrderId=raw,
        actualPrice="104.10",
        triggerTime=1_791_504_000_500,
    )
    (algo,) = parse_algo_orders([row], ctx())
    assert algo.actual_order_id == 987654321
    assert algo.actual_price == Decimal("104.10")
    assert algo.trigger_time_ms == 1_791_504_000_500
    assert algo.status is AlgoStatus.TRIGGERED


@pytest.mark.parametrize("raw", ["12ab", "-5", "1.5", True, 1.5, "9" * 40, " 7"])
def test_an_engine_order_id_that_is_not_an_integer_fails(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_algo_orders([fixtures.algo_row(actualOrderId=raw)], ctx())


@pytest.mark.parametrize(
    "key",
    [
        "algoId",
        "clientAlgoId",
        "algoType",
        "orderType",
        "symbol",
        "side",
        "positionSide",
        "algoStatus",
        "reduceOnly",
        "closePosition",
        "quantity",
        "triggerPrice",
    ],
)
def test_an_algo_row_without_a_required_key_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_algo_orders([without(fixtures.algo_row(), key)], ctx())


def test_a_close_position_stop_may_carry_no_quantity() -> None:
    """BX-ALG-06: the order closes the whole position and cannot carry a quantity."""
    row = without(fixtures.algo_row(closePosition=True, reduceOnly=False), "quantity")
    (algo,) = parse_algo_orders([row], ctx())
    assert algo.close_position is True
    assert algo.quantity == 0


def test_an_empty_quantity_of_a_close_position_stop_reads_as_zero_but_not_otherwise() -> None:
    (algo,) = parse_algo_orders([fixtures.algo_row(closePosition=True, quantity="")], ctx())
    assert algo.quantity == 0
    with pytest.raises(ParseFailure):
        parse_algo_orders([fixtures.algo_row(closePosition=False, quantity="")], ctx())


def test_a_trailing_stop_may_carry_no_trigger_price() -> None:
    """BX-ALG-03: a trailing stop has ``activatePrice`` and ``callbackRate`` instead."""
    row = without(fixtures.algo_row(orderType="TRAILING_STOP_MARKET"), "triggerPrice")
    (algo,) = parse_algo_orders([row], ctx())
    assert algo.order_type is OrderType.TRAILING_STOP_MARKET
    assert algo.trigger_price == 0


def test_another_type_without_a_trigger_price_fails() -> None:
    row = without(fixtures.algo_row(orderType="TAKE_PROFIT_MARKET"), "triggerPrice")
    with pytest.raises(ParseFailure):
        parse_algo_orders([row], ctx())


def test_an_unknown_algo_status_is_unknown_and_reported_never_working() -> None:
    context = ctx()
    (algo,) = parse_algo_orders([fixtures.algo_row(algoStatus="PARKED")], context)
    assert algo.status is AlgoStatus.UNKNOWN
    assert algo.exchange_status == "PARKED"
    assert ("openAlgoOrders.algoStatus", "PARKED") in {(u.field, u.value) for u in context.unknown}


@pytest.mark.parametrize("raw", [{}, {"orders": []}, "x", None])
def test_an_algo_answer_that_is_not_a_plain_array_fails(raw: Any) -> None:
    """The shape of ``openAlgoOrders`` is REQUIRES_VERIFICATION: anything but an array fails."""
    with pytest.raises(ParseFailure):
        parse_algo_orders(raw, ctx())


def test_the_empty_algo_array_is_a_valid_answer() -> None:
    assert parse_algo_orders([], ctx()) == ()


def test_a_duplicate_algo_id_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_algo_orders([fixtures.algo_row(algo_id=5), fixtures.algo_row(algo_id=5)], ctx())


# --- both stores --------------------------------------------------------------------------------


def test_both_stores_are_combined_and_the_same_number_in_two_stores_is_not_a_duplicate() -> None:
    """EX-RV-03: ids are unique per kind; an order id equal to an algo id is two things."""
    normal = parse_orders([fixtures.order_row(order_id=77)], ctx())
    algo = parse_algo_orders([fixtures.algo_row(algo_id=77)], ctx())
    working = combine_working_orders(normal, algo, symbol_scope=None, ctx=ctx())
    assert working.total == 2


def test_a_symbol_scope_with_a_foreign_symbol_in_the_answer_fails() -> None:
    normal = parse_orders([fixtures.order_row("XYZUSDT")], ctx())
    with pytest.raises(ParseFailure):
        combine_working_orders(normal, (), symbol_scope="ABCUSDT", ctx=ctx())


def test_empty_stores_combine_to_nothing_working() -> None:
    assert combine_working_orders((), (), symbol_scope=None, ctx=ctx()).total == 0


# --- configuration ------------------------------------------------------------------------------


def test_account_config_is_mapped_and_can_withdraw_is_only_carried() -> None:
    config = parse_account_config(fixtures.account_config_body(canWithdraw=True))
    assert config.fee_tier == 0
    assert config.can_trade is True
    assert config.can_withdraw is True  # an account flag, never proof about the key (BX-SEC-06)
    assert config.is_one_way
    assert config.is_single_asset
    assert config.trade_group_id == -1


@pytest.mark.parametrize(
    "key",
    ["feeTier", "canTrade", "canDeposit", "canWithdraw", "dualSidePosition", "multiAssetsMargin"],
)
def test_an_account_config_without_a_required_key_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_account_config(without(fixtures.account_config_body(), key))


@pytest.mark.parametrize("flag", [1, 0, "yes", None, "True"])
def test_a_mode_flag_that_is_not_a_boolean_fails(flag: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_account_config(fixtures.account_config_body(dualSidePosition=flag))


def test_hedge_and_multi_asset_modes_are_visible() -> None:
    config = parse_account_config(
        fixtures.account_config_body(dualSidePosition=True, multiAssetsMargin=True)
    )
    assert not config.is_one_way
    assert not config.is_single_asset


def test_symbol_config_rows_are_mapped() -> None:
    context = ctx()
    (config,) = parse_symbol_configs([fixtures.symbol_config_row()], context)
    assert config.margin_type is MarginType.ISOLATED
    assert config.leverage == 3
    assert config.is_auto_add_margin is False
    assert config.max_notional_value == Decimal(1_000_000)
    assert context.unknown == []


def test_an_unlimited_notional_text_is_none_not_a_number() -> None:
    (config,) = parse_symbol_configs([fixtures.symbol_config_row(maxNotionalValue="INF")], ctx())
    assert config.max_notional_value is None


@pytest.mark.parametrize("value", ["isolated", "CROSS", "PORTFOLIO"])
def test_an_unknown_margin_type_is_not_coerced_to_isolated_or_crossed(value: str) -> None:
    """Lower case is not the documented enum: it is surfaced, never mapped (BX-DC-18)."""
    context = ctx()
    (config,) = parse_symbol_configs([fixtures.symbol_config_row(marginType=value)], context)
    assert config.margin_type is MarginType.UNKNOWN
    assert [(u.field, u.value) for u in context.unknown] == [("symbolConfig.marginType", value)]


@pytest.mark.parametrize("key", ["symbol", "marginType", "leverage"])
def test_a_symbol_config_row_without_a_required_key_fails(key: str) -> None:
    with pytest.raises(ParseFailure):
        parse_symbol_configs([without(fixtures.symbol_config_row(), key)], ctx())


def test_a_zero_leverage_or_a_repeated_symbol_fails() -> None:
    with pytest.raises(ParseFailure):
        parse_symbol_configs([fixtures.symbol_config_row(leverage=0)], ctx())
    with pytest.raises(ParseFailure):
        parse_symbol_configs([fixtures.symbol_config_row(), fixtures.symbol_config_row()], ctx())


def test_position_mode_and_asset_mode_are_mapped() -> None:
    assert parse_position_mode({"dualSidePosition": False}).is_one_way
    assert not parse_position_mode({"dualSidePosition": True}).is_one_way
    assert parse_multi_assets_mode({"multiAssetsMargin": False}).is_single_asset
    assert not parse_multi_assets_mode({"multiAssetsMargin": True}).is_single_asset


@pytest.mark.parametrize("raw", [{}, {"dualSidePosition": 1}, {"dualSidePosition": None}, [], "x"])
def test_a_position_mode_answer_without_a_boolean_fails(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_position_mode(raw)


@pytest.mark.parametrize("raw", [{}, {"multiAssetsMargin": "maybe"}, [], None])
def test_an_asset_mode_answer_without_a_boolean_fails(raw: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_multi_assets_mode(raw)


def test_commission_rates_are_mapped_with_the_required_keys_only() -> None:
    rate = parse_commission_rate(fixtures.commission_body(brandNew="x"))
    assert rate.symbol == "ABCUSDT"
    assert rate.maker_commission_rate == Decimal("0.000200")
    assert rate.taker_commission_rate == Decimal("0.000500")
    for key in ("symbol", "makerCommissionRate", "takerCommissionRate"):
        with pytest.raises(ParseFailure):
            parse_commission_rate(without(fixtures.commission_body(), key))


def test_a_negative_maker_rebate_is_a_valid_rate() -> None:
    assert parse_commission_rate(
        fixtures.commission_body(makerCommissionRate="-0.0001")
    ).maker_commission_rate == Decimal("-0.0001")


# --- API key restrictions -----------------------------------------------------------------------


def test_a_read_only_key_reads_as_withdrawal_disabled() -> None:
    restrictions = parse_api_restrictions(fixtures.restrictions_body())
    assert restrictions.enable_reading is True
    assert restrictions.withdrawal_disabled
    assert restrictions.trading_scope_clean
    assert restrictions.ip_restrict is True
    assert restrictions.create_time_ms == fixtures.SYNTHETIC_TIME_MS


@pytest.mark.parametrize(
    "flag", ["enableWithdrawals", "enableInternalTransfer", "permitsUniversalTransfer"]
)
def test_any_withdrawal_or_transfer_permission_defeats_withdrawal_disabled(flag: str) -> None:
    restrictions = parse_api_restrictions(fixtures.restrictions_body(**{flag: True}))
    assert not restrictions.withdrawal_disabled


@pytest.mark.parametrize(
    "flag", ["enableWithdrawals", "enableInternalTransfer", "permitsUniversalTransfer"]
)
def test_a_missing_withdrawal_flag_is_unknown_never_safe(flag: str) -> None:
    """BX-SEC-05: the page defines no semantics; a flag the answer omits proves nothing."""
    restrictions = parse_api_restrictions(without(fixtures.restrictions_body(), flag))
    assert (
        getattr(
            restrictions,
            {
                "enableWithdrawals": "enable_withdrawals",
                "enableInternalTransfer": "enable_internal_transfer",
                "permitsUniversalTransfer": "permits_universal_transfer",
            }[flag],
        )
        is None
    )
    assert not restrictions.withdrawal_disabled


@pytest.mark.parametrize(
    "flag", ["enableSpotAndMarginTrading", "enableMargin", "enablePortfolioMarginTrading"]
)
def test_spot_margin_or_portfolio_trading_defeats_a_clean_scope(flag: str) -> None:
    assert not parse_api_restrictions(
        fixtures.restrictions_body(**{flag: True})
    ).trading_scope_clean


def test_an_empty_answer_is_all_unknown_and_proves_nothing() -> None:
    restrictions = parse_api_restrictions({})
    assert restrictions.enable_withdrawals is None
    assert not restrictions.withdrawal_disabled
    assert not restrictions.trading_scope_clean


@pytest.mark.parametrize("value", ["false", 0, "no", 1.0])
def test_a_flag_that_is_not_a_json_boolean_fails_the_read(value: Any) -> None:
    with pytest.raises(ParseFailure):
        parse_api_restrictions(fixtures.restrictions_body(enableWithdrawals=value))


def test_the_futures_account_can_withdraw_flag_plays_no_part() -> None:
    """BX-SEC-06: ``canWithdraw`` of the futures account is not evidence about the key."""
    config = parse_account_config(fixtures.account_config_body(canWithdraw=False))
    restrictions = parse_api_restrictions(fixtures.restrictions_body(enableWithdrawals=True))
    assert config.can_withdraw is False
    assert not restrictions.withdrawal_disabled
