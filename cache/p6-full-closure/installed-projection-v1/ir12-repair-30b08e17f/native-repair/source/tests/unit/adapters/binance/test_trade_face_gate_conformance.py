"""E8 builder-versus-gate conformance (AMENDMENT 5 section 3; exit key categorical_gate_refusals 0).

Every WriteRequest the LIVE face sends is fed through the frozen SafeBox allow-list builder
(trader_safebox.venues.build runs the row's ParamSchema.check, rules and roles) and the guard's
own effect rule; every protective STOP_MARKET must be the row's VALID_STOP. Each shape the gate
refuses categorically is refused by the face before RPC: the rig is sealed over the vector a
builder without that check would send, and the gate is shown to refuse that same vector.
These are synthetic DATA controls, never SI5 interoperability or a registry approval.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.adapters.binance.test_trade_face import Rig, declared, expected_order, rig
from tests.unit.execution.test_venue_models import algo, dispatch_key, order, scope
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.binance.trade_face import TradeFaceRefusedError, _params
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType
from trader_domain.exec_ids import BookLetter, ClientIdRole, client_id
from trader_domain.guard_wire import GateEffect, GateEnvelope, MarginMode, WriteRequest
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderStore,
    OrderType,
    RespType,
    SettingRequest,
    StpMode,
    Tif,
)
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import InstrumentKey
from trader_safebox.venues import AllowlistRefusedError, build, table
from trader_safebox.wire import Venue

DEADLINE: Final = 1000000000
GTD_MS: Final = 1790000000000
type Proposed = OrderRequest | AlgoRequest | CancelRequest | SettingRequest
_SETTING_ROWS: Final = frozenset(
    {"BN-UM-LEVERAGE", "BN-UM-MARGIN-TYPE", "BN-CM-LEVERAGE", "BN-CM-MARGIN-TYPE"}
)


def cid(role: ClientIdRole, segment: ContractVenue = ContractVenue.USD_M) -> str:
    return client_id(dispatch_key(), role, BookLetter.LIVE, segment, 0)


def coin_m(**changes: object) -> OrderRequest:
    values: dict[str, object] = {
        "scope": scope(ContractVenue.COIN_M),
        "key": InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),
        "quantity": Decimal(3),
        "client_id": cid(ClientIdRole.RED, ContractVenue.COIN_M),
        "side": OrderSide.SELL,
        "envelope": declared(GateEffect.RISK_REDUCING),
        "stp": StpMode.EXPIRE_MAKER,
        "reduce_only": True,
    }
    values.update(changes)
    return order(**values)


def reduce(**changes: object) -> OrderRequest:
    values: dict[str, object] = {
        "client_id": cid(ClientIdRole.RED),
        "side": OrderSide.SELL,
        "envelope": declared(GateEffect.RISK_REDUCING),
        "stp": StpMode.EXPIRE_MAKER,
        "reduce_only": True,
    }
    values.update(changes)
    return order(**values)


def stop(**changes: object) -> AlgoRequest:
    values: dict[str, object] = {"envelope": declared(GateEffect.RISK_REDUCING)}
    values.update(changes)
    return algo(**values)


def cancel(store: OrderStore, segment: ContractVenue = ContractVenue.USD_M) -> CancelRequest:
    symbol = "BTCUSDT" if segment is ContractVenue.USD_M else "BTCUSD_PERP"
    role = ClientIdRole.STP if store is OrderStore.ALGO else ClientIdRole.ENT
    return CancelRequest(
        scope=scope(segment),
        key=InstrumentKey(segment, symbol),
        dispatch_key=dispatch_key(),
        client_id=cid(role, segment),
        venue_order_id=None,
        store=store,
    )


def setting(
    *, leverage: int | None, segment: ContractVenue = ContractVenue.USD_M
) -> tuple[SettingRequest, GateEnvelope]:
    symbol = "BTCUSDT" if segment is ContractVenue.USD_M else "BTCUSD_PERP"
    request = SettingRequest(
        scope=scope(segment),
        key=InstrumentKey(segment, symbol),
        dispatch_key=dispatch_key(),
        leverage=leverage,
        margin_type=MarginType.ISOLATED if leverage is None else None,
    )
    envelope = replace(
        declared(GateEffect.SETTING),
        reference_symbol=symbol,
        target_leverage=leverage,
        margin_type=MarginMode.ISOLATED if leverage is None else None,
    )
    return request, envelope


def envelope_of(proposed: Proposed, setting_envelope: GateEnvelope | None) -> GateEnvelope | None:
    if isinstance(proposed, (OrderRequest, AlgoRequest)):
        return proposed.envelope
    return setting_envelope


async def _call(data: Rig, operation: WriteOperation, proposed: Proposed) -> OutcomeClass:
    face, token = data.face, data.token
    if isinstance(proposed, OrderRequest):
        return (
            await face.submit_order(token, proposed, deadline_ns=DEADLINE)
        ).outcome.outcome_class
    if isinstance(proposed, AlgoRequest):
        return (await face.submit_algo(token, proposed, deadline_ns=DEADLINE)).outcome.outcome_class
    if isinstance(proposed, CancelRequest):
        if operation is WriteOperation.ALGO_CANCEL:
            algo_result = await face.cancel_algo(token, proposed, deadline_ns=DEADLINE)
            return algo_result.outcome.outcome_class
        order_result = await face.cancel_order(token, proposed, deadline_ns=DEADLINE)
        return order_result.outcome.outcome_class
    if operation is WriteOperation.LEVERAGE:
        return (
            await face.set_leverage(token, proposed, deadline_ns=DEADLINE)
        ).outcome.outcome_class
    return (await face.set_margin_type(token, proposed, deadline_ns=DEADLINE)).outcome.outcome_class


def face_wire(
    operation: WriteOperation, proposed: Proposed, envelope: GateEnvelope | None = None
) -> WriteRequest:
    """What the face actually sends: its own builder output, sealed, sent once to the gate."""
    built = _params(operation, proposed, envelope_of(proposed, envelope))
    data = rig(proposed, built, operation, envelope)
    asyncio.run(_call(data, operation, proposed))
    assert len(data.gate.calls) == 1
    sent = data.gate.calls[0]
    assert dict(sent.params) == built
    return sent


def guard_effect(endpoint_id: str, params: Mapping[str, str]) -> GateEffect:
    """The guard's own classification (trader_safebox guard rules: _order_effect,
    _conditional_effect and _cancel_effect without a holding; settings are SETTING)."""
    if endpoint_id in _SETTING_ROWS:
        return GateEffect.SETTING
    if endpoint_id.endswith("-CANCEL"):
        return GateEffect.RISK_REDUCING
    reducing = params.get("reduceOnly") == "true"
    if endpoint_id.endswith("-ALGO-NEW"):
        reducing = reducing or params.get("closePosition") == "true"
    return GateEffect.RISK_REDUCING if reducing else GateEffect.RISK_INCREASING


def accepted_cases() -> list[tuple[str, WriteOperation, Proposed, GateEnvelope | None]]:
    leverage_one, one_env = setting(leverage=1)
    leverage_fifty, fifty_env = setting(leverage=50)
    margin, margin_env = setting(leverage=None)
    coin_leverage, coin_leverage_env = setting(leverage=20, segment=ContractVenue.COIN_M)
    coin_margin, coin_margin_env = setting(leverage=None, segment=ContractVenue.COIN_M)
    new, algo_new = WriteOperation.ORDER_NEW, WriteOperation.ALGO_NEW
    return [
        ("entry-gtc", new, order(envelope=declared()), None),
        (
            "entry-ioc",
            new,
            order(envelope=declared(), tif=Tif.IOC, resp_type=RespType.RESULT),
            None,
        ),
        (
            "entry-fok",
            new,
            order(envelope=declared(), tif=Tif.FOK, resp_type=RespType.RESULT),
            None,
        ),
        ("entry-gtx", new, order(envelope=declared(), tif=Tif.GTX), None),
        (
            "entry-gtd",
            new,
            order(envelope=declared(), tif=Tif.GTD, good_till_date_ms=GTD_MS),
            None,
        ),
        ("reduce-limit", new, reduce(), None),
        (
            "reduce-market",
            new,
            reduce(
                order_type=OrderType.MARKET, price=None, tif=None, client_id=cid(ClientIdRole.CLS)
            ),
            None,
        ),
        ("stop-close", algo_new, stop(), None),
        (
            "stop-quantity",
            algo_new,
            stop(close_position=False, quantity=Decimal("0.125"), reduce_only=True),
            None,
        ),
        (
            "take-profit-close",
            algo_new,
            stop(
                algo_type=AlgoType.TAKE_PROFIT_MARKET,
                trigger_price=Decimal(110),
                client_id=cid(ClientIdRole.TKP),
            ),
            None,
        ),
        (
            "stop-limit",
            algo_new,
            stop(
                algo_type=AlgoType.STOP,
                close_position=False,
                quantity=Decimal("0.125"),
                reduce_only=True,
                limit_price=Decimal(89),
                tif=Tif.GTC,
            ),
            None,
        ),
        (
            "take-profit-limit",
            algo_new,
            stop(
                algo_type=AlgoType.TAKE_PROFIT,
                close_position=False,
                quantity=Decimal("0.125"),
                reduce_only=True,
                trigger_price=Decimal(110),
                limit_price=Decimal(111),
                tif=Tif.GTC,
                client_id=cid(ClientIdRole.TKP),
            ),
            None,
        ),
        (
            "trailing",
            algo_new,
            stop(
                algo_type=AlgoType.TRAILING_STOP_MARKET,
                close_position=False,
                quantity=Decimal("0.125"),
                reduce_only=True,
                trigger_price=None,
                callback_rate=Decimal(1),
                client_id=cid(ClientIdRole.TRL),
            ),
            None,
        ),
        ("cancel-order", WriteOperation.ORDER_CANCEL, cancel(OrderStore.ORDER), None),
        ("cancel-algo", WriteOperation.ALGO_CANCEL, cancel(OrderStore.ALGO), None),
        ("leverage-1", WriteOperation.LEVERAGE, leverage_one, one_env),
        ("leverage-50", WriteOperation.LEVERAGE, leverage_fifty, fifty_env),
        ("margin-isolated", WriteOperation.MARGIN_TYPE, margin, margin_env),
        ("coin-m-reduce-limit", new, coin_m(), None),
        (
            "coin-m-reduce-market",
            new,
            coin_m(
                order_type=OrderType.MARKET,
                price=None,
                tif=None,
                resp_type=RespType.RESULT,
                client_id=cid(ClientIdRole.CLS, ContractVenue.COIN_M),
            ),
            None,
        ),
        (
            "coin-m-cancel-order",
            WriteOperation.ORDER_CANCEL,
            cancel(OrderStore.ORDER, ContractVenue.COIN_M),
            None,
        ),
        ("coin-m-leverage", WriteOperation.LEVERAGE, coin_leverage, coin_leverage_env),
        ("coin-m-margin", WriteOperation.MARGIN_TYPE, coin_margin, coin_margin_env),
    ]


_ACCEPTED: Final = accepted_cases()


@pytest.mark.parametrize(
    ("operation", "proposed", "envelope"),
    [case[1:] for case in _ACCEPTED],
    ids=[case[0] for case in _ACCEPTED],
)
def test_every_face_built_request_passes_the_gate_allow_list_and_guard_effect(
    operation: WriteOperation, proposed: Proposed, envelope: GateEnvelope | None
) -> None:
    sent = face_wire(operation, proposed, envelope)
    built = build(Venue.BINANCE, sent.segment, sent.endpoint_id, sent.params)
    assert built.row_id == sent.endpoint_id
    if sent.envelope is not None:
        assert guard_effect(sent.endpoint_id, sent.params) is sent.envelope.effect


@pytest.mark.parametrize(
    "proposed",
    [
        stop(),
        stop(close_position=False, quantity=Decimal("0.125"), reduce_only=True),
    ],
    ids=["close-position", "quantity"],
)
def test_every_face_built_protective_stop_is_the_gate_valid_stop(proposed: AlgoRequest) -> None:
    sent = face_wire(WriteOperation.ALGO_NEW, proposed)
    assert sent.params["priceProtect"] == "FALSE"
    assert sent.params["workingType"] == "MARK_PRICE"
    assert table(Venue.BINANCE).rows[sent.endpoint_id].valid_stop(sent.params) is True


def test_the_accepted_cases_cover_every_row_the_face_can_send() -> None:
    """Amend rows wait for the user's decision; COIN-M algo parameters are UNVERIFIED (C-11)."""
    seen = {face_wire(case[1], case[2], case[3]).endpoint_id for case in _ACCEPTED}
    never = {
        "BN-UM-ORDER-AMEND",
        "BN-CM-ORDER-AMEND",
        "BN-CM-ALGO-NEW",
        "BN-CM-ALGO-CANCEL",
    }
    assert seen == {row.endpoint_id for row in WRITE_TABLE} - never
    assert {row.endpoint_id for row in WRITE_TABLE if row.algo_params_verified is False} < never


def _algo_vector(proposed: AlgoRequest, **changes: str) -> dict[str, str]:
    params = {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "positionSide": "BOTH",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "clientAlgoId": proposed.client_id,
        "workingType": "MARK_PRICE",
        "priceProtect": "FALSE",
        "quantity": "0.125",
        "reduceOnly": "false",
        "triggerPrice": "90",
    }
    params.update(changes)
    return params


def _order_vector(proposed: OrderRequest, **changes: str) -> dict[str, str]:
    params = expected_order()
    params["newClientOrderId"] = proposed.client_id
    params.update(changes)
    return params


def refused_cases() -> list[
    tuple[str, WriteOperation, Proposed, GateEnvelope | None, dict[str, str], str]
]:
    """(label, operation, request, setting envelope, naive vector, face refusal code)."""
    coin_entry = order(
        scope=scope(ContractVenue.COIN_M),
        key=InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),
        envelope=declared(),
        quantity=Decimal(1),
        client_id=cid(ClientIdRole.ENT, ContractVenue.COIN_M),
    )
    flagless = reduce(reduce_only=False)
    setting_effect = order(envelope=declared(GateEffect.SETTING), stp=StpMode.EXPIRE_MAKER)
    algo_entry = stop(
        envelope=declared(),
        stp=StpMode.EXPIRE_TAKER,
        close_position=False,
        quantity=Decimal("0.125"),
    )
    algo_unflagged = stop(close_position=False, quantity=Decimal("0.125"))
    algo_gtd = stop(
        algo_type=AlgoType.STOP,
        close_position=False,
        quantity=Decimal("0.125"),
        reduce_only=True,
        limit_price=Decimal(89),
        tif=Tif.GTD,
        good_till_date_ms=GTD_MS,
    )
    coin_gtd = coin_m(tif=Tif.GTD, good_till_date_ms=GTD_MS)
    leverage_51, env_51 = setting(leverage=51)
    leverage_125, env_125 = setting(leverage=125)
    new, algo_new = WriteOperation.ORDER_NEW, WriteOperation.ALGO_NEW
    return [
        (
            "coin-m-entry",
            new,
            coin_entry,
            None,
            _order_vector(coin_entry, symbol="BTCUSD_PERP", quantity="1"),
            "TRADE_COINM_ENTRY_REFUSED",
        ),
        (
            "reducing-envelope-without-reduce-only",
            new,
            flagless,
            None,
            _order_vector(flagless, side="SELL", selfTradePreventionMode="EXPIRE_MAKER"),
            "TRADE_EFFECT_BINDING_REFUSED",
        ),
        (
            "setting-envelope-on-an-order",
            new,
            setting_effect,
            None,
            _order_vector(setting_effect, selfTradePreventionMode="EXPIRE_MAKER"),
            "TRADE_ENVELOPE_EFFECT_REFUSED",
        ),
        (
            "algo-entry",
            algo_new,
            algo_entry,
            None,
            _algo_vector(algo_entry, selfTradePreventionMode="EXPIRE_TAKER"),
            "TRADE_ALGO_REDUCE_ONLY_REQUIRED",
        ),
        (
            "algo-without-reduce-only",
            algo_new,
            algo_unflagged,
            None,
            _algo_vector(algo_unflagged),
            "TRADE_EFFECT_BINDING_REFUSED",
        ),
        (
            "algo-gtd",
            algo_new,
            algo_gtd,
            None,
            _algo_vector(
                algo_gtd,
                type="STOP",
                reduceOnly="true",
                price="89",
                timeInForce="GTD",
                goodTillDate=str(GTD_MS),
            ),
            "TRADE_GTD_REFUSED",
        ),
        (
            "coin-m-gtd",
            new,
            coin_gtd,
            None,
            _order_vector(
                coin_gtd,
                symbol="BTCUSD_PERP",
                side="SELL",
                quantity="3",
                reduceOnly="true",
                selfTradePreventionMode="EXPIRE_MAKER",
                timeInForce="GTD",
                goodTillDate=str(GTD_MS),
            ),
            "TRADE_GTD_REFUSED",
        ),
        (
            "leverage-51",
            WriteOperation.LEVERAGE,
            leverage_51,
            env_51,
            {"symbol": "BTCUSDT", "leverage": "51"},
            "TRADE_LEVERAGE_RANGE_REFUSED",
        ),
        (
            "leverage-125",
            WriteOperation.LEVERAGE,
            leverage_125,
            env_125,
            {"symbol": "BTCUSDT", "leverage": "125"},
            "TRADE_LEVERAGE_RANGE_REFUSED",
        ),
    ]


_REFUSED: Final = refused_cases()


@pytest.mark.parametrize(
    ("operation", "proposed", "envelope", "naive", "code"),
    [case[1:] for case in _REFUSED],
    ids=[case[0] for case in _REFUSED],
)
def test_shapes_the_gate_refuses_are_refused_by_the_face_before_rpc(
    operation: WriteOperation,
    proposed: Proposed,
    envelope: GateEnvelope | None,
    naive: dict[str, str],
    code: str,
) -> None:
    env = envelope_of(proposed, envelope)
    with pytest.raises(TradeFaceRefusedError, match=f"^{code}$"):
        _params(operation, proposed, env)
    # Sealed over the naive vector, so a missing check cannot hide behind a hash mismatch.
    data = rig(proposed, naive, operation, envelope)
    outcome = asyncio.run(_call(data, operation, proposed))
    assert outcome is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.rates.calls == 0
    # The gate refuses that same vector: by the allow-list, or by the guard's own effect rule.
    endpoint = next(
        row.endpoint_id
        for row in WRITE_TABLE
        if row.segment is proposed.scope.segment and row.operation is operation
    )
    try:
        build(Venue.BINANCE, proposed.scope.segment.value, endpoint, naive)
    except AllowlistRefusedError:
        return
    assert env is not None
    assert guard_effect(endpoint, naive) is not env.effect
