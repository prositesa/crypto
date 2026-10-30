"""Pure event vocabulary: literal documented facts, not live feed/normalizer proof."""

import ast
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError

from trader_domain import user_events as ue
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    OrderType,
    PositionSide,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.stream_seam import CloseInfo, CloseInitiator, StreamFaultReason
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal

EVENTS = (
    ("ORDER_TRADE_UPDATE", ue.OrderEvent),
    ("ALGO_UPDATE", ue.AlgoEvent),
    ("ACCOUNT_UPDATE", ue.AccountEvent),
    ("ACCOUNT_CONFIG_UPDATE", ue.ConfigEvent),
    ("MARGIN_CALL", ue.MarginCallEvent),
    ("TRADE_LITE", ue.TradeLiteHint),
    ("listenKeyExpired", ue.ListenKeyExpired),
    ("STREAM_STATE", ue.StreamState),
)


def stamp(segment: ContractVenue = ContractVenue.USD_M, *, local: bool = False) -> ue.EventStamp:
    return ue.EventStamp(
        scope=VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment),
        received_mono_ns=9_000_001,
        received_utc_ns=1_700_000_000_000_000_003,
        event_time_ms=None if local else 1568879465651,
        transaction_time_ms=None if local else 1568879465650,
    )


def order_values(segment: ContractVenue = ContractVenue.USD_M) -> dict[str, object]:
    """Normalized DOC-shaped x/X/z/t/M vector; no raw decoder is exercised."""
    return {
        "kind": "ORDER_TRADE_UPDATE",
        "stamp": stamp(segment),
        "key": InstrumentKey(
            segment, "BTCUSDT" if segment is ContractVenue.USD_M else "BTCUSD_PERP"
        ),
        "order_id": "0008886774",
        "client_id": "foreign-documentation-client",
        "execution_type": "TRADE",
        "status": OrderStatus.PARTIALLY_FILLED,
        "exchange_status": "PARTIALLY_FILLED",
        "original_quantity": D("0.001"),
        "last_quantity": D("0.0002"),
        "cumulative_quantity": D("0.0004"),
        "last_price": D("8971.8"),
        "order_price": D("0"),
        "average_price": D("8971.7"),
        "trade_id": "00012345",
        "modification_id": "0",
        "order_trade_time_ms": 1568879465649,
        "side": Side.SELL,
        "order_type": OrderType.MARKET,
        "tif": TimeInForce.GTC,
        "position_side": PositionSide.BOTH,
        "reduce_only": False,
        "close_position": False,
        "maker": False,
        "working_type": WorkingType.CONTRACT_PRICE,
        "stop_price": D("0"),
        "activation_price": None,
        "callback_rate": None,
        "price_protect": False,
        "commission": D("-0.00000001"),
        "commission_asset": "USDT" if segment is ContractVenue.USD_M else "BTC",
        "margin_asset": None if segment is ContractVenue.USD_M else "BTC",
        "realized_pnl": D("-0.01"),
        "stp_raw": "EXPIRE_TAKER",
        "price_match_raw": "NONE",
        "good_till_date_ms": 0,
        "expiry_reason_raw": "0",
    }


def algo_values() -> dict[str, object]:
    """UM documentation's conditional/child split; no CM delivery assertion."""
    return {
        "kind": "ALGO_UPDATE",
        "stamp": stamp(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "algo_id": "00021487106",
        "client_algo_id": "documentation-algo",
        "status": AlgoStatus.NEW,
        "exchange_status": "NEW",
        "rejection_reason_raw": None,
        "algo_type_raw": "CONDITIONAL",
        "order_type": OrderType.STOP_MARKET,
        "side": Side.SELL,
        "position_side": PositionSide.BOTH,
        "tif": TimeInForce.GTC,
        "quantity": D("0.001"),
        "child_order_id": None,
        "actual_average_price": D("0"),
        "actual_quantity": D("0"),
        "actual_order_type_raw": None,
        "trigger_price": D("9000"),
        "order_price": D("0"),
        "working_type": WorkingType.MARK_PRICE,
        "reduce_only": False,
        "close_position": True,
        "price_protect": False,
        "activated": False,
        "trigger_time_ms": None,
        "good_till_date_ms": 0,
        "stp_raw": "EXPIRE_MAKER",
        "price_match_raw": "NONE",
    }


def position_update(
    segment: ContractVenue = ContractVenue.USD_M,
) -> ue.AccountPositionUpdate:
    return ue.AccountPositionUpdate(
        key=InstrumentKey(segment, "BTCUSDT"),
        position_side=PositionSide.BOTH,
        signed_quantity=D("-0.125"),
        entry_price=D("9000.5"),
        break_even_price=None,
        cumulative_realized=D("-1.25"),
        unrealized_pnl=D("-3.50"),
        margin_type=MarginType.UNKNOWN,
        isolated_wallet=D("-0.001"),
    )


def event_values(tag: str) -> dict[str, object]:
    if tag == "ORDER_TRADE_UPDATE":
        return order_values()
    if tag == "ALGO_UPDATE":
        return algo_values()
    values: dict[str, object] = {"kind": tag, "stamp": stamp(local=tag == "STREAM_STATE")}
    if tag == "ACCOUNT_UPDATE":
        values.update(reason_raw="FUNDING_FEE", balances=None, positions=None, funding_symbol=None)
    elif tag == "ACCOUNT_CONFIG_UPDATE":
        values.update(symbol_change=None, multi_assets_margin=None)
    elif tag == "TRADE_LITE":
        values.update(
            key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
            order_id="0001",
            client_id=None,
            trade_id="0002",
            side=Side.BUY,
            original_quantity=D("0.01"),
            order_price=D("100"),
            last_quantity=D("0.001"),
            last_price=D("100.25"),
            maker=None,
        )
    elif tag == "STREAM_STATE":
        values.update(
            connected=False,
            cause=ue.StreamStateCause.DISCONNECTED,
            fault_reason=StreamFaultReason.PEER_EOF,
            close_info=CloseInfo(code=None, initiator=CloseInitiator.PEER, clean=False),
        )
    return values


@pytest.mark.parametrize(("tag", "expected"), EVENTS)
def test_user_event_union_has_eight_real_discriminated_variants(
    tag: str, expected: type[BaseModel]
) -> None:
    event: ue.UserEvent = TypeAdapter(ue.UserEvent).validate_python(event_values(tag))
    assert event.kind == tag
    assert event.stamp.scope.book is RiskBook.LIVE
    assert type(event) is expected


@pytest.mark.parametrize(("tag", "event_type"), EVENTS)
def test_every_event_field_is_required_closed_frozen_and_keyword_only(
    tag: str, event_type: type[BaseModel]
) -> None:
    values = event_values(tag)
    assert all(field.is_required() for field in event_type.model_fields.values())
    event = event_type.model_validate(values)
    with pytest.raises(TypeError):
        event_type(values)  # type: ignore[call-arg]
    with pytest.raises(ValidationError, match="frozen"):
        event.__setattr__("kind", "changed")
    with pytest.raises(ValidationError, match="extra_forbidden"):
        event_type.model_validate({**values, "reconciled": True})


@pytest.mark.parametrize("bad_tag", ["ORDER_UPDATE", "TRADE", "READY", "", None, 1])
def test_unknown_event_tag_never_becomes_an_order_or_success(bad_tag: object) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(ue.UserEvent).validate_python({**order_values(), "kind": bad_tag})


@pytest.mark.parametrize("segment", [ContractVenue.USD_M, ContractVenue.COIN_M])
def test_documented_order_fields_keep_raw_execution_status_ids_and_distinct_times(
    segment: ContractVenue,
) -> None:
    event = ue.OrderEvent.model_validate(order_values(segment))
    assert event.order_id == "0008886774"
    assert event.trade_id == "00012345"
    assert event.modification_id == "0"
    assert event.execution_type == "TRADE"
    assert event.exchange_status == "PARTIALLY_FILLED"
    assert event.cumulative_quantity == D("0.0004")
    assert event.last_quantity == D("0.0002")
    assert event.commission == D("-0.00000001")
    assert event.realized_pnl == D("-0.01")
    assert event.margin_asset == (None if segment is ContractVenue.USD_M else "BTC")
    assert event.stamp.event_time_ms == 1568879465651
    assert event.stamp.transaction_time_ms == 1568879465650
    assert event.order_trade_time_ms == 1568879465649
    assert event.stamp.received_mono_ns == 9_000_001
    assert event.stamp.received_utc_ns == 1_700_000_000_000_000_003


def test_unknown_native_states_survive_beside_their_raw_text() -> None:
    event = ue.OrderEvent.model_validate(
        {
            **order_values(),
            "execution_type": "NEW_NATIVE_EXECUTION",
            "exchange_status": "NEW_NATIVE_STATE",
            "status": OrderStatus.UNKNOWN,
            "side": Side.UNKNOWN,
            "order_type": OrderType.UNKNOWN,
            "position_side": PositionSide.UNKNOWN,
        }
    )
    assert event.status is OrderStatus.UNKNOWN
    assert event.side is Side.UNKNOWN
    assert event.order_type is OrderType.UNKNOWN
    assert event.position_side is PositionSide.UNKNOWN
    assert event.exchange_status == "NEW_NATIVE_STATE"
    assert event.execution_type == "NEW_NATIVE_EXECUTION"


def test_algo_child_absence_is_not_zero_execution_or_normal_store_adoption() -> None:
    event = ue.AlgoEvent.model_validate(algo_values())
    assert event.algo_id == "00021487106"
    assert event.child_order_id is None
    assert event.actual_average_price == 0
    assert event.actual_quantity == 0
    assert event.activated is False
    changed = ue.AlgoEvent.model_validate(
        {
            **algo_values(),
            "child_order_id": "0000123",
            "status": AlgoStatus.UNKNOWN,
            "exchange_status": "NEW_ALGO_STATE",
            "activated": None,
        }
    )
    assert changed.child_order_id == "0000123"
    assert changed.status is AlgoStatus.UNKNOWN
    assert changed.exchange_status == "NEW_ALGO_STATE"
    assert changed.activated is None


def test_funding_only_account_delta_never_flattens_omitted_positions_or_books_a_flow() -> None:
    balance = ue.AccountBalanceUpdate(
        asset="USDT",
        wallet_balance=D("-1.5"),
        cross_wallet_balance=None,
        balance_change=D("-0.00001"),
    )
    event = ue.AccountEvent.model_validate(
        {**event_values("ACCOUNT_UPDATE"), "balances": (balance,), "funding_symbol": "BTCUSDT"}
    )
    assert event.reason_raw == "FUNDING_FEE"
    assert event.positions is None
    assert event.balances is not None
    assert event.balances[0].wallet_balance == D("-1.5")
    assert event.balances[0].cross_wallet_balance is None
    assert event.balances[0].balance_change == D("-0.00001")
    assert event.funding_symbol == "BTCUSDT"
    empty = ue.AccountEvent.model_validate({**event_values("ACCOUNT_UPDATE"), "positions": ()})
    assert empty.positions == ()
    assert empty.positions != event.positions
    assert "reference_flow" not in ue.AccountEvent.model_fields
    assert "equity" not in ue.AccountEvent.model_fields


def test_changed_position_keeps_signed_native_values_and_unknown_fields() -> None:
    event = ue.AccountEvent.model_validate(
        {**event_values("ACCOUNT_UPDATE"), "positions": (position_update(),)}
    )
    assert event.positions is not None
    row = event.positions[0]
    assert row.signed_quantity == D("-0.125")
    assert row.cumulative_realized == D("-1.25")
    assert row.unrealized_pnl == D("-3.50")
    assert row.isolated_wallet == D("-0.001")
    assert row.break_even_price is None
    assert row.margin_type is MarginType.UNKNOWN


@pytest.mark.parametrize("leverage", [None, 1, 125])
def test_config_symbol_and_mode_are_independent_partial_facts(leverage: int | None) -> None:
    symbol = ue.SymbolConfigUpdate(
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), leverage=leverage
    )
    ac = ue.ConfigEvent.model_validate(
        {**event_values("ACCOUNT_CONFIG_UPDATE"), "symbol_change": symbol}
    )
    ai = ue.ConfigEvent.model_validate(
        {**event_values("ACCOUNT_CONFIG_UPDATE"), "multi_assets_margin": False}
    )
    assert ac.symbol_change is not None
    assert ac.symbol_change.leverage == leverage
    assert ac.multi_assets_margin is None
    assert ai.symbol_change is None
    assert ai.multi_assets_margin is False
    assert "ready" not in ue.ConfigEvent.model_fields


@pytest.mark.parametrize("tag", ["MARGIN_CALL", "listenKeyExpired"])
def test_notifications_have_scope_and_observed_times_without_synthetic_financial_facts(
    tag: str,
) -> None:
    event: ue.UserEvent = TypeAdapter(ue.UserEvent).validate_python(event_values(tag))
    assert set(type(event).model_fields) == {"kind", "stamp"}
    assert event.stamp.scope.segment is ContractVenue.USD_M
    assert event.stamp.event_time_ms == 1568879465651
    assert event.stamp.received_mono_ns == 9_000_001
    for field in ("listenKey", "liquidated", "margin_ratio", "positions"):
        with pytest.raises(ValidationError, match="extra_forbidden"):
            TypeAdapter(ue.UserEvent).validate_python({**event_values(tag), field: "not retained"})


def test_trade_lite_is_a_hint_without_confirmed_fill_or_cumulative_order_state() -> None:
    event = ue.TradeLiteHint.model_validate(event_values("TRADE_LITE"))
    assert event.order_id == "0001"
    assert event.trade_id == "0002"
    assert event.last_quantity == D("0.001")
    assert event.last_price == D("100.25")
    assert event.maker is None
    for field in ("cumulative_quantity", "status", "commission", "confirmed_fill"):
        with pytest.raises(ValidationError, match="extra_forbidden"):
            ue.TradeLiteHint.model_validate({**event_values("TRADE_LITE"), field: D("1")})


@pytest.mark.parametrize("cause", tuple(ue.StreamStateCause))
def test_stream_state_is_an_explicit_local_observation_without_exchange_time(
    cause: ue.StreamStateCause,
) -> None:
    event = ue.StreamState.model_validate({**event_values("STREAM_STATE"), "cause": cause})
    assert event.cause is cause
    assert event.stamp.event_time_ms is None
    assert event.stamp.transaction_time_ms is None
    assert event.connected is False
    assert "reconciled" not in ue.StreamState.model_fields


@pytest.mark.parametrize("field", ["event_time_ms", "transaction_time_ms"])
def test_local_stream_state_cannot_invent_a_native_time(field: str) -> None:
    local_stamp = stamp(local=True)
    fields = {name: getattr(local_stamp, name) for name in ue.EventStamp.model_fields}
    fields[field] = 0
    with pytest.raises(ValidationError, match="no native"):
        ue.StreamState.model_validate({**event_values("STREAM_STATE"), "stamp": fields})


@pytest.mark.parametrize(
    "field", ["received_mono_ns", "received_utc_ns", "event_time_ms", "transaction_time_ms"]
)
@pytest.mark.parametrize("bad", [True, 1.5, "123", -1])
def test_stamps_refuse_coercion_and_negative_times(field: str, bad: object) -> None:
    native = stamp()
    fields = {name: getattr(native, name) for name in ue.EventStamp.model_fields}
    fields[field] = bad
    with pytest.raises(ValidationError):
        ue.EventStamp.model_validate(fields)


@pytest.mark.parametrize("field", ["event_time_ms", "transaction_time_ms"])
def test_nullable_native_stamp_is_required_and_never_copied_from_other_times(field: str) -> None:
    native = stamp()
    fields = {name: getattr(native, name) for name in ue.EventStamp.model_fields}
    del fields[field]
    with pytest.raises(ValidationError, match="missing"):
        ue.EventStamp.model_validate(fields)
    fields[field] = None
    value = ue.EventStamp.model_validate(fields)
    assert getattr(value, field) is None
    assert value.received_mono_ns == 9_000_001


@pytest.mark.parametrize("field", ["original_quantity", "last_price", "commission", "realized_pnl"])
@pytest.mark.parametrize("bad", [True, 1.25, "1.25", 1, D("NaN"), D("Infinity")])
def test_event_money_is_native_finite_decimal_without_coercion(field: str, bad: object) -> None:
    with pytest.raises(ValidationError):
        ue.OrderEvent.model_validate({**order_values(), field: bad})


@pytest.mark.parametrize(
    "field",
    [
        "original_quantity",
        "last_quantity",
        "cumulative_quantity",
        "last_price",
        "order_price",
        "average_price",
        "stop_price",
        "activation_price",
        "callback_rate",
    ],
)
def test_unsigned_order_facts_refuse_negative_values(field: str) -> None:
    with pytest.raises(ValidationError):
        ue.OrderEvent.model_validate({**order_values(), field: D("-0.0001")})


@pytest.mark.parametrize("field", ["reduce_only", "close_position", "maker", "price_protect"])
@pytest.mark.parametrize("bad", [0, 1, "false", "true"])
def test_native_flags_are_booleans_or_unknown_not_truthy_values(field: str, bad: object) -> None:
    with pytest.raises(ValidationError):
        ue.OrderEvent.model_validate({**order_values(), field: bad})


@pytest.mark.parametrize("field", ["order_id", "client_id", "trade_id", "modification_id"])
@pytest.mark.parametrize("bad", ["", "bad\x00id", 12, True])
def test_normalized_identifiers_are_nonempty_native_strings(field: str, bad: object) -> None:
    with pytest.raises(ValidationError):
        ue.OrderEvent.model_validate({**order_values(), field: bad})


@pytest.mark.parametrize("kind", ["ORDER_TRADE_UPDATE", "ALGO_UPDATE", "TRADE_LITE"])
def test_instrument_event_cannot_cross_listing_scope(kind: str) -> None:
    with pytest.raises(ValidationError, match="listing segment"):
        TypeAdapter(ue.UserEvent).validate_python(
            {**event_values(kind), "key": InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")}
        )


def test_partial_account_and_config_rows_cannot_cross_their_parent_scope() -> None:
    with pytest.raises(ValidationError, match="listing segment"):
        ue.AccountEvent.model_validate(
            {
                **event_values("ACCOUNT_UPDATE"),
                "positions": (position_update(ContractVenue.COIN_M),),
            }
        )
    foreign = ue.SymbolConfigUpdate(
        key=InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"), leverage=None
    )
    with pytest.raises(ValidationError, match="listing segment"):
        ue.ConfigEvent.model_validate(
            {**event_values("ACCOUNT_CONFIG_UPDATE"), "symbol_change": foreign}
        )


@pytest.mark.parametrize("field", ["balances", "positions"])
def test_partial_collections_are_immutable_tuples_without_list_coercion(field: str) -> None:
    with pytest.raises(ValidationError):
        ue.AccountEvent.model_validate({**event_values("ACCOUNT_UPDATE"), field: []})


def test_events_detach_scope_instrument_and_nested_changed_rows() -> None:
    native_stamp = stamp()
    native_key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    order = ue.OrderEvent.model_validate(
        {**order_values(), "stamp": native_stamp, "key": native_key}
    )
    object.__setattr__(native_stamp.scope, "book", RiskBook.PAPER)
    object.__setattr__(native_stamp, "received_mono_ns", 42)
    object.__setattr__(native_key, "symbol", "ETHUSDT")
    assert order.stamp.scope.book is RiskBook.LIVE
    assert order.stamp.received_mono_ns == 9_000_001
    assert order.key.symbol == "BTCUSDT"
    native_position = position_update()
    event = ue.AccountEvent.model_validate(
        {**event_values("ACCOUNT_UPDATE"), "positions": (native_position,)}
    )
    object.__setattr__(native_position, "signed_quantity", D("900"))
    object.__setattr__(native_position.key, "symbol", "ETHUSDT")
    assert event.positions is not None
    assert event.positions[0].signed_quantity == D("-0.125")
    assert event.positions[0].key.symbol == "BTCUSDT"


def test_stream_close_information_is_detached_and_native_invariants_are_rechecked() -> None:
    close = CloseInfo(code=1000, initiator=CloseInitiator.PEER, clean=True)
    event = ue.StreamState.model_validate({**event_values("STREAM_STATE"), "close_info": close})
    object.__setattr__(close, "code", None)
    assert event.close_info is not None
    assert event.close_info is not close
    assert event.close_info.code == 1000
    with pytest.raises(ValidationError, match="clean close has a close code"):
        ue.StreamState.model_validate({**event_values("STREAM_STATE"), "close_info": close})


def test_the_vocabulary_has_no_decoder_io_clock_or_state_application_stub() -> None:
    source = Path(ue.__file__).read_text(encoding="utf-8")
    module = ast.parse(source)
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "normalize_event"
        for node in ast.walk(module)
    )
    roots = {
        node.module.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert roots == {"dataclasses", "enum", "typing", "pydantic", "trader_domain"}
    assert not any(isinstance(node, ast.Import) for node in ast.walk(module))
    assert "Any" not in source
    assert "normalize_event" not in ue.__all__


def test_algo_native_failure_reason_is_required_nullable_and_lossless() -> None:
    values = algo_values()
    missing = {name: value for name, value in values.items() if name != "rejection_reason_raw"}
    with pytest.raises(ValidationError, match="rejection_reason_raw"):
        ue.AlgoEvent.model_validate(missing)
    unknown = ue.AlgoEvent.model_validate(values)
    assert unknown.rejection_reason_raw is None
    # DOC BX-ALG-09 names o.rm; this literal is a synthetic native text, not a capture.
    text = "native rm: margin check refused / \u0627\u0644\u0647\u0627\u0645\u0634"
    rejected = ue.AlgoEvent.model_validate(
        {
            **values,
            "status": AlgoStatus.REJECTED,
            "exchange_status": "REJECTED",
            "rejection_reason_raw": text,
        }
    )
    assert rejected.rejection_reason_raw == text
    assert rejected.model_dump()["rejection_reason_raw"] == text


@pytest.mark.parametrize("bad", [True, 123, 1.5, "", "bad\x00reason"])
def test_algo_native_failure_reason_refuses_coercion_empty_and_nul(bad: object) -> None:
    with pytest.raises(ValidationError):
        ue.AlgoEvent.model_validate({**algo_values(), "rejection_reason_raw": bad})
