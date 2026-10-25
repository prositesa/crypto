"""E1 native records: exact scope, explicit requests, and preserved observed facts."""

from collections.abc import Callable
from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from trader_domain import exchange_models, guard_wire, risk_intent
from trader_domain import venue_models as vm
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    quantity_unit_of,
)
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.outcomes import (
    ClassifiedOutcome,
    ClassifiedWriteOutcome,
    OutcomeClass,
    classify_read_outcome,
    classify_write_outcome,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId, venue_of

D = Decimal


def scope(
    segment: ContractVenue = ContractVenue.USD_M, book: RiskBook = RiskBook.LIVE
) -> vm.VenueScope:
    return vm.VenueScope(book=book, venue_id=venue_of(segment), segment=segment)


def dispatch_key() -> DispatchKey:
    return DispatchKey("ti_" + "0" * 26, DispatchPurpose.PRIMARY, 0, 0)


def order(**changes: object) -> vm.OrderRequest:
    own_scope = scope()
    values: dict[str, object] = {
        "scope": own_scope,
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "dispatch_key": dispatch_key(),
        "client_id": client_id(
            dispatch_key(), ClientIdRole.ENT, BookLetter.LIVE, ContractVenue.USD_M, 0
        ),
        "side": vm.OrderSide.BUY,
        "order_type": vm.OrderType.LIMIT,
        "quantity": D("0.125"),
        "price": D("100"),
        "tif": vm.Tif.GTC,
        "stp": vm.StpMode.EXPIRE_TAKER,
        "resp_type": vm.RespType.RESULT,
        "good_till_date_ms": None,
        "envelope": None,
        "reduce_only": False,
    }
    values.update(changes)
    return vm.OrderRequest.model_validate(values)


def algo(**changes: object) -> vm.AlgoRequest:
    values: dict[str, object] = {
        "scope": scope(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "dispatch_key": dispatch_key(),
        "client_id": client_id(
            dispatch_key(), ClientIdRole.STP, BookLetter.LIVE, ContractVenue.USD_M, 0
        ),
        "side": vm.OrderSide.SELL,
        "stp": vm.StpMode.EXPIRE_MAKER,
        "resp_type": vm.RespType.ACK,
        "envelope": None,
        "algo_type": vm.AlgoType.STOP_MARKET,
        "quantity": None,
        "trigger_price": D("90"),
        "limit_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "working_type": vm.WorkingType.MARK_PRICE,
        "reduce_only": False,
        "close_position": True,
        "price_protect": False,
        "callback_rate": None,
        "activation_price": None,
    }
    values.update(changes)
    return vm.AlgoRequest.model_validate(values)


def observed_order(**changes: object) -> vm.VenueOrder:
    values: dict[str, object] = {
        "scope": scope(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "family": ContractFamily.UNKNOWN,
        "order_id": "000123",
        "client_id": None,
        "side": vm.OrderSide.UNKNOWN,
        "order_type": vm.AlgoType.UNKNOWN,
        "status": vm.OrderStatus.UNKNOWN,
        "quantity": D("2"),
        "executed_quantity": D("1"),
        "price": None,
        "average_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "reduce_only": None,
        "update_time_ms": None,
        "ownership": Ownership.FOREIGN,
    }
    values.update(changes)
    return vm.VenueOrder.model_validate(values)


def observed_algo(**changes: object) -> vm.VenueAlgo:
    values: dict[str, object] = {
        "scope": scope(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "family": ContractFamily.UNKNOWN,
        "algo_id": "000124",
        "client_id": None,
        "child_order_id": None,
        "side": vm.OrderSide.UNKNOWN,
        "algo_type": vm.AlgoType.UNKNOWN,
        "status": vm.AlgoStatus.UNKNOWN,
        "quantity": None,
        "trigger_price": None,
        "limit_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "working_type": exchange_models.WorkingType.UNKNOWN,
        "reduce_only": None,
        "close_position": None,
        "update_time_ms": None,
        "ownership": Ownership.FOREIGN,
    }
    values.update(changes)
    return vm.VenueAlgo.model_validate(values)


def position(**changes: object) -> vm.VenuePosition:
    values: dict[str, object] = {
        "scope": scope(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "family": ContractFamily.UNKNOWN,
        "signed_quantity": D("0"),
        "qty_unit": QuantityUnit.BASE,
        "entry_price": None,
        "mark_price": None,
        "liquidation_price": None,
        "leverage": None,
        "margin_type": vm.MarginType.UNKNOWN,
        "margin_asset": "USDT",
        "unrealized_pnl": None,
        "update_time_ms": None,
    }
    values.update(changes)
    return vm.VenuePosition.model_validate(values)


def config(kind: vm.ConfigKind, **changes: object) -> vm.VenueConfig:
    values: dict[str, object] = {
        "scope": scope(),
        "kind": kind,
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "leverage": None,
        "margin_type": None,
        "dual_side_position": None,
        "multi_assets_margin": None,
        "trading_status": None,
        "brackets": None,
        "maker_commission": None,
        "taker_commission": None,
    }
    values.update(changes)
    return vm.VenueConfig.model_validate(values)


def test_existing_enums_and_gate_values_are_reused_by_identity() -> None:
    assert vm.OrderSide is exchange_models.Side
    assert vm.OrderType is risk_intent.OrderKind
    assert vm.AlgoType is exchange_models.OrderType
    assert vm.Tif is exchange_models.TimeInForce
    assert vm.WorkingType is risk_intent.WorkingType
    assert vm.GateEnvelope is guard_wire.GateEnvelope
    assert vm.GateOutcome is guard_wire.GateOutcome
    assert vm.GateRefusal is guard_wire.GateRefusal


@pytest.mark.parametrize("segment", tuple(ContractVenue))
@pytest.mark.parametrize("book", tuple(RiskBook))
def test_every_scope_preserves_book_account_and_listing_segment(
    segment: ContractVenue, book: RiskBook
) -> None:
    value = scope(segment, book)
    assert (value.book, value.venue_id, value.segment) == (book, venue_of(segment), segment)
    with pytest.raises(ValidationError, match="frozen_instance"):
        value.__setattr__("book", RiskBook.PAPER)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("book", "LIVE"),
        ("venue_id", "BINANCE"),
        ("segment", "USD_M"),
        ("venue_id", VenueId.KRAKEN),
        ("segment", VenueId.BINANCE),
    ],
)
def test_scope_never_coerces_or_mixes_an_account_with_another_segment(
    field: str, value: object
) -> None:
    data = {"book": RiskBook.LIVE, "venue_id": VenueId.BINANCE, "segment": ContractVenue.USD_M}
    with pytest.raises(ValidationError):
        vm.VenueScope.model_validate({**data, field: value})


def test_same_symbol_on_a_different_segment_is_not_the_requested_instrument() -> None:
    with pytest.raises(ValidationError, match="same listing segment"):
        order(key=InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"))


def test_a_market_order_has_no_invented_price_or_time_in_force() -> None:
    value = order(order_type=vm.OrderType.MARKET, price=None, tif=None)
    assert value.price is None
    assert value.tif is None
    with pytest.raises(ValidationError, match="MARKET has neither"):
        order(order_type=vm.OrderType.MARKET)
    with pytest.raises(ValidationError, match="LIMIT needs"):
        order(price=None)


@pytest.mark.parametrize(
    "value", [0, True, 0.125, "0.125", D("0"), D("-1"), D("NaN"), D("Infinity")]
)
def test_order_money_never_coerces_a_number_or_accepts_nonfinite_quantity(value: object) -> None:
    with pytest.raises(ValidationError):
        order(quantity=value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("side", vm.OrderSide.UNKNOWN),
        ("stp", None),
        ("stp", "EXPIRE_TAKER"),
        ("resp_type", None),
        ("reduce_only", 1),
        ("tif", vm.Tif.RPI),
        ("tif", vm.Tif.UNKNOWN),
        ("good_till_date_ms", True),
    ],
)
def test_explicit_write_choices_have_no_unknown_or_coerced_default(
    field: str, value: object
) -> None:
    with pytest.raises(ValidationError):
        order(**{field: value})


def test_gtd_needs_its_own_explicit_native_time() -> None:
    assert order(tif=vm.Tif.GTD, good_till_date_ms=600_001).good_till_date_ms == 600_001
    with pytest.raises(ValidationError, match="only GTD"):
        order(tif=vm.Tif.GTD)
    with pytest.raises(ValidationError, match="only GTD"):
        order(good_till_date_ms=600_001)


@pytest.mark.parametrize(
    "field",
    [
        "headers",
        "signature",
        "APIKey",
        "listenKey",
        "url",
        "native_params",
        "positionSide",
        "WRITE_TABLE",
    ],
)
def test_closed_requests_have_no_credential_route_or_native_parameter_escape(field: str) -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        order(**{field: "not-a-real-value"})


@pytest.mark.parametrize("role", ["gps", "gfl", "gfd"])
def test_new_core_requests_cannot_mint_guard_roles(role: str) -> None:
    with pytest.raises(ValidationError, match="never a guard role"):
        order(client_id=role + "L00" + "0" * 26)


def test_core_client_id_book_cannot_be_rebound_to_another_book() -> None:
    paper_id = client_id(dispatch_key(), ClientIdRole.ENT, BookLetter.PAPER, ContractVenue.USD_M, 0)
    with pytest.raises(ValidationError, match="same book"):
        order(client_id=paper_id)


def test_requests_copy_and_revalidate_native_identity_values() -> None:
    key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    dispatch = dispatch_key()
    value = order(key=key, dispatch_key=dispatch)
    object.__setattr__(key, "symbol", "ETHUSDT")
    object.__setattr__(dispatch, "attempt", 1)
    assert value.key.symbol == "BTCUSDT"
    assert value.dispatch_key.attempt == 0
    assert value.key is not key
    assert value.dispatch_key is not dispatch
    with pytest.raises(ValidationError, match="frozen_instance"):
        value.__setattr__("quantity", D("2"))


def test_whole_position_cover_and_quantity_fallback_remain_distinct() -> None:
    whole = algo()
    assert whole.close_position
    assert whole.quantity is None
    assert not whole.reduce_only
    quantity = algo(close_position=False, quantity=D("2"), reduce_only=True)
    assert quantity.quantity == D("2")
    assert quantity.reduce_only
    with pytest.raises(ValidationError, match="without quantity/reduceOnly"):
        algo(quantity=D("2"))
    with pytest.raises(ValidationError, match="without quantity/reduceOnly"):
        algo(reduce_only=True)
    with pytest.raises(ValidationError, match="quantity cover"):
        algo(close_position=False)


@pytest.mark.parametrize("kind", [vm.AlgoType.STOP, vm.AlgoType.TAKE_PROFIT])
def test_priced_conditional_requests_carry_a_real_price(kind: vm.AlgoType) -> None:
    row = algo(
        algo_type=kind, close_position=False, quantity=D("1"), limit_price=D("89"), tif=vm.Tif.GTC
    )
    assert row.limit_price == D("89")
    assert row.trigger_price == D("90")
    with pytest.raises(ValidationError, match="explicit limit price"):
        algo(algo_type=kind, close_position=False, quantity=D("1"))


def test_trailing_requests_use_callback_instead_of_a_fake_fixed_trigger() -> None:
    row = algo(
        algo_type=vm.AlgoType.TRAILING_STOP_MARKET,
        close_position=False,
        quantity=D("1"),
        trigger_price=None,
        callback_rate=D("0.5"),
        activation_price=None,
    )
    assert row.trigger_price is None
    assert row.callback_rate == D("0.5")
    with pytest.raises(ValidationError, match="no fixed trigger"):
        algo(
            algo_type=vm.AlgoType.TRAILING_STOP_MARKET,
            close_position=False,
            quantity=D("1"),
            callback_rate=D("0.5"),
        )


def test_conditional_gtd_is_explicit_data_without_claiming_a_venue_capability() -> None:
    row = algo(
        algo_type=vm.AlgoType.STOP,
        close_position=False,
        quantity=D("1"),
        limit_price=D("89"),
        tif=vm.Tif.GTD,
        good_till_date_ms=900_000,
    )
    assert row.good_till_date_ms == 900_000
    with pytest.raises(ValidationError, match="only GTD"):
        algo(
            algo_type=vm.AlgoType.STOP,
            close_position=False,
            quantity=D("1"),
            limit_price=D("89"),
            tif=vm.Tif.GTD,
        )
    assert vm.VenueCapabilities(scope=scope()).gtd is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("algo_type", vm.AlgoType.MARKET),
        ("trigger_price", D("0")),
        ("working_type", exchange_models.WorkingType.UNKNOWN),
        ("price_protect", 0),
    ],
)
def test_algo_requests_reject_unknown_type_and_malformed_protection(
    field: str, value: object
) -> None:
    with pytest.raises(ValidationError):
        algo(**{field: value})


def test_cancel_and_amend_targets_preserve_native_string_ids() -> None:
    common = {
        "scope": scope(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "dispatch_key": dispatch_key(),
        "client_id": None,
        "venue_order_id": "000017",
    }
    cancel = vm.CancelRequest.model_validate({**common, "store": vm.OrderStore.ALGO})
    amend = vm.AmendRequest.model_validate(
        {**common, "quantity": D("2"), "price": None, "envelope": None}
    )
    assert cancel.venue_order_id == amend.venue_order_id == "000017"
    with pytest.raises(ValidationError):
        vm.CancelRequest.model_validate(
            {**common, "store": vm.OrderStore.ORDER, "venue_order_id": 17}
        )
    with pytest.raises(ValidationError, match="exactly one"):
        vm.CancelRequest.model_validate(
            {**common, "store": vm.OrderStore.ORDER, "client_id": "also-a-target"}
        )
    with pytest.raises(ValidationError, match="changes quantity or price"):
        vm.AmendRequest.model_validate(
            {**common, "quantity": None, "price": None, "envelope": None}
        )


def test_setting_request_reuses_existing_leverage_and_margin_preference() -> None:
    common = {
        "scope": scope(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "dispatch_key": dispatch_key(),
    }
    assert (
        vm.SettingRequest.model_validate({**common, "leverage": 5, "margin_type": None}).leverage
        == 5
    )
    assert (
        vm.SettingRequest.model_validate(
            {**common, "leverage": None, "margin_type": vm.MarginType.ISOLATED}
        ).margin_type
        is vm.MarginType.ISOLATED
    )
    for values in (
        {"leverage": None, "margin_type": None},
        {"leverage": 5, "margin_type": vm.MarginType.ISOLATED},
        {"leverage": True, "margin_type": None},
        {"leverage": None, "margin_type": vm.MarginType.UNKNOWN},
    ):
        with pytest.raises(ValidationError):
            vm.SettingRequest.model_validate({**common, **values})


def test_native_money_and_unknowns_survive_even_a_small_decimal_context() -> None:
    with localcontext() as context:
        context.prec = 3
        fill = vm.VenueFill(
            scope=scope(),
            key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
            trade_id="0007",
            order_id="00017",
            client_id=None,
            side=vm.OrderSide.SELL,
            quantity=D("0.123456789"),
            price=D("12345.6789"),
            commission=D("-0.00012345"),
            commission_asset="USDT",
            realized_pnl=D("-17.123456789"),
            event_time_ms=0,
            ownership=Ownership.EXCHANGE_ADL,
        )
        balance = vm.VenueBalance(
            scope=scope(),
            asset="USDT",
            wallet_balance=D("-1.23456789"),
            available_balance=None,
            unrealized_pnl=None,
            update_time_ms=None,
        )
    assert fill.quantity == D("0.123456789")
    assert fill.commission == D("-0.00012345")
    assert fill.realized_pnl == D("-17.123456789")
    assert fill.trade_id == "0007"
    assert fill.order_id == "00017"
    assert fill.ownership is Ownership.EXCHANGE_ADL
    assert balance.wallet_balance == D("-1.23456789")
    assert balance.available_balance is None
    flat = position()
    assert flat.signed_quantity == 0
    assert flat.entry_price is None
    assert flat.mark_price is None
    assert position(leverage=999).leverage == 999  # Read facts are not a request leverage cap.


@pytest.mark.parametrize("segment", tuple(ContractVenue))
def test_position_quantity_keeps_the_native_listing_unit(segment: ContractVenue) -> None:
    own_scope = scope(segment)
    key = InstrumentKey(segment, "BTCUSDT")
    native = quantity_unit_of(segment)
    row = position(scope=own_scope, key=key, qty_unit=native)
    assert row.scope.segment is segment
    assert row.qty_unit is native
    wrong = next(unit for unit in QuantityUnit if unit is not native)
    with pytest.raises(ValidationError, match="quantity unit"):
        position(scope=own_scope, key=key, qty_unit=wrong)


@pytest.mark.parametrize(
    "factory", [observed_order, observed_algo, position], ids=("order", "algo", "position")
)
@pytest.mark.parametrize(
    ("family", "segment"),
    [
        (ContractFamily.CRYPTO_PERPETUAL, ContractVenue.USD_M),
        (ContractFamily.QUARTERLY_DELIVERY, ContractVenue.USD_M),
        (ContractFamily.TRADIFI_PERPETUAL, ContractVenue.USD_M),
        (ContractFamily.COIN_M_PERPETUAL, ContractVenue.COIN_M),
        (ContractFamily.COIN_M_DELIVERY, ContractVenue.COIN_M),
    ],
)
def test_order_algo_and_position_preserve_each_explicit_native_futures_family(
    factory: Callable[..., vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition],
    family: ContractFamily,
    segment: ContractVenue,
) -> None:
    facts: dict[str, object] = {
        "scope": scope(segment),
        "key": InstrumentKey(segment, "UNCHANGED_NATIVE_SYMBOL"),
        "family": family,
    }
    if factory is position:
        facts["qty_unit"] = quantity_unit_of(segment)
    row = factory(**facts)
    assert row.family is family
    assert row.model_dump()["family"] is family
    assert row.model_dump(mode="json")["family"] == family.value


@pytest.mark.parametrize(
    "factory", [observed_order, observed_algo, position], ids=("order", "algo", "position")
)
def test_order_algo_and_position_keep_explicit_unknown_family_without_symbol_inference(
    factory: Callable[..., vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition],
) -> None:
    # Even this familiar-looking symbol cannot invent a family the caller did not observe.
    row = factory(family=ContractFamily.UNKNOWN)
    assert row.key.symbol == "BTCUSDT"
    assert row.family is ContractFamily.UNKNOWN
    assert not row.family.is_known


@pytest.mark.parametrize(
    "factory", [observed_order, observed_algo, position], ids=("order", "algo", "position")
)
def test_order_algo_and_position_require_family_in_the_native_input(
    factory: Callable[..., vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition],
) -> None:
    row = factory(family=ContractFamily.CRYPTO_PERPETUAL)
    fields = {name: getattr(row, name) for name in type(row).model_fields if name != "family"}
    with pytest.raises(ValidationError) as caught:
        type(row).model_validate(fields, strict=True)
    assert [(error["loc"], error["type"]) for error in caught.value.errors()] == [
        (("family",), "missing")
    ]


@pytest.mark.parametrize(
    "factory", [observed_order, observed_algo, position], ids=("order", "algo", "position")
)
@pytest.mark.parametrize(
    "family", [None, "CRYPTO_PERPETUAL", "UNKNOWN", ContractVenue.USD_M, 0, True]
)
def test_order_algo_and_position_refuse_non_native_family_values(
    factory: Callable[..., vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition], family: object
) -> None:
    with pytest.raises(ValidationError) as caught:
        factory(family=family)
    assert len(caught.value.errors()) == 1
    assert caught.value.errors()[0]["loc"] == ("family",)


@pytest.mark.parametrize(
    "factory", [observed_order, observed_algo, position], ids=("order", "algo", "position")
)
def test_snapshot_copy_preserves_and_revalidates_the_native_family(
    factory: Callable[..., vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition],
) -> None:
    native = factory(family=ContractFamily.CRYPTO_PERPETUAL)
    result = vm.VenueResult(classify_read_outcome(http_status=200), native)
    copied = result.snapshot
    assert isinstance(copied, vm.VenueOrder | vm.VenueAlgo | vm.VenuePosition)
    assert copied is not native
    assert copied.family is ContractFamily.CRYPTO_PERPETUAL
    with pytest.raises(ValidationError, match="frozen_instance"):
        native.__setattr__("family", ContractFamily.UNKNOWN)
    object.__setattr__(native, "family", "CRYPTO_PERPETUAL")
    with pytest.raises(ValidationError):
        vm.VenueResult(classify_read_outcome(http_status=200), native)


def test_order_and_algo_snapshots_preserve_native_string_ids_and_unknown_states() -> None:
    key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    normal = vm.VenueOrder(
        scope=scope(),
        key=key,
        family=ContractFamily.UNKNOWN,
        order_id="000123",
        client_id=None,
        side=vm.OrderSide.UNKNOWN,
        order_type=vm.AlgoType.UNKNOWN,
        status=vm.OrderStatus.UNKNOWN,
        quantity=D("2"),
        executed_quantity=D("1"),
        price=None,
        average_price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=None,
        update_time_ms=None,
        ownership=Ownership.FOREIGN,
    )
    conditional = vm.VenueAlgo(
        scope=scope(),
        key=key,
        family=ContractFamily.UNKNOWN,
        algo_id="000124",
        client_id=None,
        child_order_id=None,
        side=vm.OrderSide.UNKNOWN,
        algo_type=vm.AlgoType.UNKNOWN,
        status=vm.AlgoStatus.UNKNOWN,
        quantity=None,
        trigger_price=None,
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=exchange_models.WorkingType.UNKNOWN,
        reduce_only=None,
        close_position=None,
        update_time_ms=None,
        ownership=Ownership.FOREIGN,
    )
    assert normal.order_id == "000123"
    assert conditional.algo_id == "000124"
    assert normal.status is vm.OrderStatus.UNKNOWN
    assert conditional.child_order_id is None
    fields = {name: getattr(normal, name) for name in type(normal).model_fields}
    with pytest.raises(ValidationError, match="cannot exceed"):
        vm.VenueOrder.model_validate({**fields, "executed_quantity": D("3")})


def test_income_rows_preserve_signed_native_values_without_classifying_flows() -> None:
    row = vm.VenueIncome(
        scope=scope(),
        key=None,
        transaction_id="0000004",
        income_type="FUNDING_FEE",
        asset="USDT",
        amount=D("-0.00001"),
        event_time_ms=0,
    )
    assert (row.key, row.transaction_id, row.amount) == (None, "0000004", D("-0.00001"))
    with pytest.raises(ValidationError, match="same listing segment"):
        vm.VenueIncome.model_validate(
            {**row.model_dump(), "key": InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")}
        )


def test_config_is_tagged_without_replacing_unknown_facts_by_defaults() -> None:
    row = config(vm.ConfigKind.SYMBOL_CONFIG)
    assert row.leverage is None
    assert row.margin_type is None
    assert (
        config(vm.ConfigKind.POSITION_MODE, key=None, dual_side_position=False).dual_side_position
        is False
    )
    with pytest.raises(ValidationError, match="declared read kind"):
        config(vm.ConfigKind.POSITION_MODE, key=None, maker_commission=D("0.1"))
    with pytest.raises(ValidationError, match="account-wide"):
        config(vm.ConfigKind.ACCOUNT_CONFIG)
    with pytest.raises(ValidationError, match="instrument key"):
        config(vm.ConfigKind.COMMISSION, key=None)


def test_trading_status_keeps_the_native_quantitative_rule_and_its_read_time() -> None:
    native = exchange_models.ApiTradingStatus(
        indicators=(
            exchange_models.TradingIndicator(scope="BTCUSDT", indicator="UFR", is_locked=True),
        ),
        as_of_utc_ns=1,
    )
    row = config(vm.ConfigKind.TRADING_STATUS, key=None, trading_status=native)
    assert row.trading_status == native
    assert row.trading_status is not native
    assert row.trading_status is not None
    assert row.trading_status.as_of_utc_ns == 1
    assert row.trading_status.indicators[0].is_locked is True
    object.__setattr__(native, "indicators", ())
    assert len(row.trading_status.indicators) == 1


def test_bracket_snapshot_reuses_and_detaches_the_existing_native_table() -> None:
    table = BracketTable(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        source=BracketSource.SYNTHETIC_PAPER,
        basis=BracketBasis.NOTIONAL,
        tiers=(
            BracketTier(
                floor=D("0"), cap=D("100"), maint_margin_ratio=D("0.01"), cum=D("0"), max_leverage=5
            ),
        ),
        as_of_utc_ns=None,
    )
    row = config(vm.ConfigKind.BRACKETS, scope=scope(book=RiskBook.PAPER), brackets=table)
    assert row.brackets == table
    assert row.brackets is not table
    object.__setattr__(table, "symbol", "ETHUSDT")
    assert row.brackets is not None
    assert row.brackets.symbol == "BTCUSDT"


def test_capabilities_default_to_unknown_and_do_not_pretend_a_dead_man_switch() -> None:
    row = vm.VenueCapabilities(scope=scope())
    assert row.close_position_stop is vm.CapabilityStatus.UNVERIFIED
    assert row.preplaced_stop == "UNPROVEN"
    assert row.dead_man is False
    assert not any(
        (
            row.algo_query_by_id,
            row.algo_push,
            row.gtd,
            row.algo_params_verified,
            row.amend,
            row.attached_stop,
            row.price_band,
        )
    )
    assert (
        row.margin_mode_scope,
        row.ack_semantics,
        row.conditional_store,
        row.qty_unit,
        row.post_only_tif,
    ) == (None,) * 5
    with pytest.raises(ValidationError):
        vm.VenueCapabilities.model_validate({"scope": scope(), "dead_man": True})
    with pytest.raises(ValidationError):
        vm.VenueCapabilities.model_validate({"scope": scope(), "close_position_stop": "VERIFIED"})
    with pytest.raises(ValidationError, match="native boolean"):
        vm.VenueCapabilities.model_validate({"scope": scope(), "dead_man": 0})


def test_result_keeps_legacy_read_outcome_and_readonly_stable_write_reason_separate() -> None:
    read = classify_read_outcome(http_status=200)
    result = vm.VenueResult(read, position())
    assert result.exch_code is None
    assert result.outcome == read
    assert result.outcome is not read
    write = classify_write_outcome(
        segment=ContractVenue.USD_M, http_status=400, exchange_code=-2019
    )
    rejected: vm.VenueResult[vm.VenuePosition] = vm.VenueResult(write, None, native_code=-2019)
    assert rejected.outcome.exchange_code == -2019
    assert rejected.exch_code is write.reason_code
    assert isinstance(rejected.exch_code, RiskCode)
    assert rejected.snapshot is None
    with pytest.raises(FrozenInstanceError):
        rejected.__setattr__("native_code", "changed")


@pytest.mark.parametrize("kind", tuple(OutcomeClass))
def test_only_an_accepted_result_can_carry_native_facts(kind: OutcomeClass) -> None:
    outcome = ClassifiedOutcome(
        kind, "test:explicit", 200 if kind is OutcomeClass.ACCEPTED else None
    )
    if kind is OutcomeClass.ACCEPTED:
        assert vm.VenueResult(outcome, position()).snapshot == position()
    else:
        with pytest.raises(ValueError, match="only an ACCEPTED"):
            vm.VenueResult(outcome, position())


@pytest.mark.parametrize("code", [True, 1.0, D("1"), object()])
def test_result_native_code_has_no_bool_float_or_number_coercion(code: object) -> None:
    with pytest.raises(TypeError, match="plain int, str or None"):
        vm.VenueResult(classify_read_outcome(http_status=200), None, native_code=code)  # type: ignore[arg-type]


def test_result_refuses_contradictory_raw_codes_without_silently_changing_them() -> None:
    native = ClassifiedOutcome(OutcomeClass.REJECTED, "native:code", 400, -17)
    assert vm.VenueResult(native, None, native_code=-17).native_code == -17
    for code in ("-17", -18):
        with pytest.raises(ValueError, match="agree"):
            vm.VenueResult(native, None, native_code=code)
    assert (
        vm.VenueResult(
            ClassifiedOutcome(OutcomeClass.REJECTED, "native:string", 400),
            None,
            native_code="EOrder:Denied",
        ).native_code
        == "EOrder:Denied"
    )


def test_result_copies_snapshots_and_refuses_mutable_or_cross_book_collections() -> None:
    native = position()
    result = vm.VenueResult(classify_read_outcome(http_status=200), (native,))
    object.__setattr__(native, "signed_quantity", D("2"))
    assert result.snapshot is not None
    assert result.snapshot[0].signed_quantity == 0
    with pytest.raises(TypeError, match="immutable native record"):
        vm.VenueResult(classify_read_outcome(http_status=200), [position()])
    paper = position(scope=scope(book=RiskBook.PAPER))
    with pytest.raises(ValueError, match="one book"):
        vm.VenueResult(classify_read_outcome(http_status=200), (position(), paper))


def test_result_never_reclassifies_a_guard_reason_and_retains_a_non_exch_catalogue_reason() -> None:
    native = ClassifiedWriteOutcome(
        OutcomeClass.NOT_SENT,
        "write:gate_not_ready",
        segment=ContractVenue.USD_M,
        reason_code=RiskCode.SAFEBOX_KEY_MISSING,
        not_ready=guard_wire.NotReadyReason.KEY_MISSING,
    )
    value: vm.VenueResult[vm.VenueOrder] = vm.VenueResult(native, None)
    assert value.exch_code is RiskCode.SAFEBOX_KEY_MISSING
    assert value.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert value.outcome.exchange_code is None
