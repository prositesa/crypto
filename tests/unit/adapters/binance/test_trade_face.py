"""E8 DATA-port unit controls, never actual journal/registry authority or SI5 authentication.

Expected parameter maps are literal contract vectors, not read from the builder. LG6
uses the actual SignedVenueClient/native software checker and proves zero socket calls.
"""

import asyncio
import hashlib
import sys
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import valid_bootstrap
from tests.unit.execution.test_venue_models import algo, dispatch_key, order, scope
from trader.adapters.base.face_context import (
    BeforeSend,
    DispatchContext,
    OutcomeObserver,
    RegistryBinding,
    RegistryInput,
)
from trader.adapters.base.license import software_phase_check
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelLimits,
    ChannelPhase,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    ProtocolRefusedError,
    SignedVenueClient,
    request_frame,
)
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.license import software_live_lock
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.adapters.binance.trade_face import BinanceTradeFace, TradeFaceRefusedError
from trader.config import Settings, build_settings
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.sys.service.trade_rates import GovernorRateSource
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_machine import EvidenceSource, OrderState
from trader_domain.guard_wire import (
    GateEffect,
    GateEnvelope,
    GateOrigin,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    MarginMode,
    RefusalKind,
    SentAnswer,
    WriteRequest,
    encode,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_amend import DurableAmendContext, request_hash
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderStore,
    OrderType,
    RespType,
    SettingRequest,
    StpMode,
    Tif,
    VenueAlgo,
    VenueOrder,
    VenueResult,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import InstrumentKey, VenueId

PIN = "a" * 64
RID = "SYNTHETIC_E8_DISPATCH"
SEND_BY = 600_000_000
"""The synthetic stored send cutoff; the callers' reply deadline is 1 s."""


def declared(effect: GateEffect = GateEffect.RISK_INCREASING) -> GateEnvelope:
    return GateEnvelope(
        origin=GateOrigin.AI,
        effect=effect,
        reference_symbol="BTCUSDT",
        authority_ref=None,
        authority_kind=None,
        declared_stop=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
        ceiling_set_sha256="0" * 64,
        guard_facts_sha256=None,
        facts_seq=None,
        mark_event_ms=None,
        bracket_sha256=None,
    )


def expected_order() -> dict[str, str]:
    return {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "positionSide": "BOTH",
        "selfTradePreventionMode": "EXPIRE_TAKER",
        "type": "LIMIT",
        "quantity": "0.125",
        "newClientOrderId": order().client_id,
        "reduceOnly": "false",
        "newOrderRespType": "RESULT",
        "price": "100",
        "timeInForce": "GTC",
    }


class RegistryData:
    def __init__(self, binding: RegistryBinding | None) -> None:
        self.binding = binding
        self.calls: list[str] = []

    async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None:
        assert deadline_ns > 0
        self.calls.append(endpoint_id)
        return self.binding


class ContextData:
    def __init__(self, value: DispatchContext | None) -> None:
        self.value = value

    async def context(self, key: DispatchKey, *, deadline_ns: int) -> DispatchContext | None:
        assert deadline_ns > 0
        assert type(key) is DispatchKey
        return self.value


class _TestBeforeSend:
    def __init__(self) -> None:
        self.consumed = False

    def consume(self, data: bytes) -> None:
        assert data
        assert not self.consumed
        self.consumed = True


class RateData:
    def __init__(self) -> None:
        self.allowed = True
        self.mutate: GateEnvelope | None = None
        self.calls = 0
        self.effects: list[GateEffect | None] = []
        self.released: list[object] = []
        self.settled: list[tuple[object, GateOutcome | None]] = []
        self.fail_accounting = False

    async def acquire(
        self, row: WriteRow, *, effect: GateEffect | None, deadline_ns: int
    ) -> object | None:
        assert deadline_ns > 0
        assert row.endpoint_id
        self.calls += 1
        self.effects.append(effect)
        if self.mutate is not None:
            object.__setattr__(self.mutate, "authority_ref", "SYNTHETIC_MUTATED")
        return ("permit", self.calls) if self.allowed else None

    def release(self, permit: object) -> None:
        self.released.append(permit)
        if self.fail_accounting:
            raise RuntimeError("synthetic accounting fault")

    def send_permit(
        self, permit: object, request: WriteRequest, *, scope: VenueScope
    ) -> BeforeSend:
        assert permit is not None
        assert request.venue is scope.venue_id
        return _TestBeforeSend()

    def settle(self, permit: object, reply: GateOutcome | None) -> None:
        self.settled.append((permit, reply))
        if self.fail_accounting:
            raise RuntimeError("synthetic accounting fault")


class GateData:
    def __init__(self) -> None:
        self.calls: list[WriteRequest] = []
        self.deadlines: list[tuple[int, int]] = []
        self.error: Exception | None = None
        self.foreign = False

    async def write(
        self,
        proposed: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        del on_outcome  # This fixture has no suspension after constructing its reply.
        assert 0 < send_by_ns <= deadline_ns
        if before_send is not None:
            before_send.consume(request_frame(proposed)[0])
        self.calls.append(proposed)
        self.deadlines.append((send_by_ns, deadline_ns))
        if self.error is not None:
            raise self.error
        return GateOutcome(
            request_id="FOREIGN" if self.foreign else proposed.request_id,
            outcome=GateOutcomeKind.REFUSED,
            sent=None,
            refusal=GateRefusal(
                code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
            ),
            not_ready=None,
            fault_phase=None,
        )


@dataclass
class Rig:
    face: BinanceTradeFace
    registry: RegistryData
    contexts: ContextData
    rates: RateData
    gate: GateData
    token: DispatchToken


def rig(
    proposed: OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest,
    params: dict[str, str],
    operation: WriteOperation = WriteOperation.ORDER_NEW,
    envelope: GateEnvelope | None = None,
) -> Rig:
    row = row_for(proposed.scope.segment, operation)
    cid = (
        proposed.client_id
        if isinstance(proposed, (OrderRequest, AlgoRequest, CancelRequest, AmendRequest))
        else order().client_id
    )
    assert cid is not None
    env = (
        proposed.envelope
        if isinstance(proposed, (OrderRequest, AlgoRequest, AmendRequest))
        else envelope
    )
    wire = WriteRequest(
        request_id=RID,
        venue=VenueId.BINANCE,
        segment=proposed.scope.segment.value,
        endpoint_id=row.endpoint_id,
        params=params,
        client_id=cid,
        intent_id=proposed.dispatch_key.intent_id,
        envelope=env,
    )
    context = DispatchContext(
        proposed.dispatch_key,
        proposed.scope,
        proposed.key,
        RID,
        cid,
        env,
        hashlib.sha256(encode(wire)).hexdigest(),
        SEND_BY,
    )
    registry = RegistryData(RegistryBinding(row, PIN))
    contexts = ContextData(context)
    rates = RateData()
    gate = GateData()
    face = BinanceTradeFace(
        proposed.scope,
        ManualClock(0),
        rows=WRITE_TABLE,
        gate=gate,
        registry=RegistryInput(registry, PIN),
        contexts=contexts,
        rates=rates,
    )
    return Rig(face, registry, contexts, rates, gate, DispatchToken(proposed.dispatch_key))


def test_literal_normal_builder_vector_is_sent_only_to_gate_and_never_becomes_fill() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert len(data.gate.calls) == 1
    sent = data.gate.calls[0]
    assert sent.endpoint_id == "BN-UM-ORDER-NEW"
    assert sent.segment == "USD_M"
    assert dict(sent.params) == expected_order()
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.snapshot is None
    assert data.rates.calls == 1


@pytest.mark.parametrize(
    "fault",
    [
        "registry_missing",
        "registry_hash",
        "registry_native",
        "context_missing",
        "key",
        "scope",
        "symbol",
        "request_id",
        "client_id",
        "hash",
        "envelope",
    ],
)
def test_missing_or_cross_context_facts_refuse_before_rpc(fault: str) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    assert data.contexts.value is not None
    if fault == "registry_missing":
        data.registry.binding = None
    elif fault == "registry_hash":
        assert data.registry.binding is not None
        data.registry.binding = replace(data.registry.binding, registry_sha256="b" * 64)
    elif fault == "registry_native":
        assert data.registry.binding is not None
        row = replace(data.registry.binding.row, segment=cast("ContractVenue", "USD_M"))
        data.registry.binding = replace(data.registry.binding, row=row)
    elif fault == "context_missing":
        data.contexts.value = None
    elif fault == "key":
        data.contexts.value = replace(data.contexts.value, key=replace(dispatch_key(), attempt=1))
    elif fault == "scope":
        data.contexts.value = replace(data.contexts.value, scope=scope(book=RiskBook.PAPER))
    elif fault == "symbol":
        data.contexts.value = replace(
            data.contexts.value, instrument=InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
        )
    elif fault == "request_id":
        data.contexts.value = replace(data.contexts.value, request_id="FOREIGN")
    elif fault == "client_id":
        data.contexts.value = replace(data.contexts.value, client_id="FOREIGN")
    elif fault == "hash":
        data.contexts.value = replace(data.contexts.value, gate_request_sha256="0" * 64)
    elif fault == "envelope":
        data.contexts.value = replace(
            data.contexts.value, envelope=declared(GateEffect.RISK_REDUCING)
        )
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


@pytest.mark.parametrize("fault", ["other_operation", "other_path"])
def test_registry_row_must_equal_the_local_builder_row(fault: str) -> None:
    """A well-typed registry row under the correct pin, but not the local builder row."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    if fault == "other_operation":
        row = row_for(ContractVenue.USD_M, WriteOperation.ORDER_CANCEL)
    else:
        row = replace(
            row_for(ContractVenue.USD_M, WriteOperation.ORDER_NEW), path="/fapi/v1/batchOrders"
        )
    data.registry.binding = RegistryBinding(row, PIN)
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.registry.calls == ["BN-UM-ORDER-NEW"]


def test_context_envelope_must_equal_the_request_envelope_even_with_a_matching_hash() -> None:
    """Same effect (STP passes) and a durable hash sealed over the context's own wire: only
    the request/context envelope binding can refuse."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    assert data.contexts.value is not None
    foreign = replace(declared(), ceiling_set_sha256="1" * 64)
    wire = WriteRequest(
        request_id=RID,
        venue=VenueId.BINANCE,
        segment="USD_M",
        endpoint_id="BN-UM-ORDER-NEW",
        params=expected_order(),
        client_id=proposed.client_id,
        intent_id=proposed.dispatch_key.intent_id,
        envelope=foreign,
    )
    data.contexts.value = replace(
        data.contexts.value,
        envelope=foreign,
        gate_request_sha256=hashlib.sha256(encode(wire)).hexdigest(),
    )
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.rates.calls == 0


def algo_params(proposed: AlgoRequest, *, working: str = "MARK_PRICE") -> dict[str, str]:
    return {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "positionSide": "BOTH",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "clientAlgoId": proposed.client_id,
        "workingType": working,
        "priceProtect": "FALSE",
        "closePosition": "true",
        "triggerPrice": "90",
    }


@pytest.mark.parametrize("fault", ["contract_price", "price_protect"])
def test_algo_working_type_and_price_protect_are_pinned_before_rpc(fault: str) -> None:
    """The rig is sealed over the wire a dropped pin would send, so only the pin refuses."""
    if fault == "contract_price":
        proposed = algo(
            envelope=declared(GateEffect.RISK_REDUCING), working_type=WorkingType.CONTRACT_PRICE
        )
        params = algo_params(proposed, working="CONTRACT_PRICE")
    else:
        proposed = algo(envelope=declared(GateEffect.RISK_REDUCING), price_protect=True)
        params = algo_params(proposed)
    data = rig(proposed, params, WriteOperation.ALGO_NEW)
    result = asyncio.run(data.face.submit_algo(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


class SentGate(GateData):
    """The gate answers SENT 200 with a body that carries fill-looking fields."""

    async def write(
        self,
        proposed: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        del on_outcome  # This fixture has no suspension after constructing its reply.
        assert 0 < send_by_ns <= deadline_ns
        if before_send is not None:
            before_send.consume(request_frame(proposed)[0])
        self.calls.append(proposed)
        return GateOutcome(
            request_id=proposed.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=200,
                rate_headers={},
                body=(
                    '{"orderId":123,"status":"NEW","avgPrice":"999999",'
                    '"executedQty":"0.125","cumQuote":"124999.875","clientOrderId":"x"}'
                ),
                sign_ts=1,
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


@pytest.mark.parametrize("kind", ["order", "algo", "cancel"])
def test_m5_27_accepted_write_reply_never_becomes_a_fill_snapshot(kind: str) -> None:
    """M5-27: an ACCEPTED place/cancel reply's avgPrice/executedQty is no VenueOrder snapshot.
    (Amends never reach the gate until the amend row is decided.)"""
    if kind == "order":
        proposed: OrderRequest | AlgoRequest | CancelRequest = order(envelope=declared())
        data = rig(proposed, expected_order())
    elif kind == "algo":
        proposed = algo(envelope=declared(GateEffect.RISK_REDUCING))
        data = rig(proposed, algo_params(proposed), WriteOperation.ALGO_NEW)
    else:
        cid = order().client_id
        proposed = CancelRequest(
            scope=scope(),
            key=order().key,
            dispatch_key=dispatch_key(),
            client_id=cid,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        data = rig(
            proposed, {"symbol": "BTCUSDT", "origClientOrderId": cid}, WriteOperation.ORDER_CANCEL
        )
    gate = SentGate()
    data.face._gate = gate
    if isinstance(proposed, OrderRequest):
        result: VenueResult[VenueOrder] | VenueResult[VenueAlgo] = asyncio.run(
            data.face.submit_order(data.token, proposed, deadline_ns=1000000000)
        )
    elif isinstance(proposed, AlgoRequest):
        result = asyncio.run(data.face.submit_algo(data.token, proposed, deadline_ns=1000000000))
    else:
        result = asyncio.run(data.face.cancel_order(data.token, proposed, deadline_ns=1000000000))
    assert len(gate.calls) == 1
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert result.snapshot is None


@pytest.mark.parametrize("quantity", [True, "0.125", 0.125])
def test_unchecked_native_request_is_revalidated_before_wire_normalization(
    quantity: object,
) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    damaged = proposed.model_copy(update={"quantity": quantity})
    result = asyncio.run(data.face.submit_order(data.token, damaged, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


@pytest.mark.parametrize("fault", ["stp", "result", "market_entry"])
def test_unsafe_entry_shape_never_reaches_gate(fault: str) -> None:
    params = expected_order()
    if fault == "stp":
        proposed = order(envelope=declared(), stp=StpMode.NONE)
        params["selfTradePreventionMode"] = "NONE"
    elif fault == "result":
        proposed = order(envelope=declared(), tif=Tif.IOC, resp_type=RespType.ACK)
        params.update({"timeInForce": "IOC", "newOrderRespType": "ACK"})
    else:
        proposed = order(envelope=declared(), order_type=OrderType.MARKET, price=None, tif=None)
        params["type"] = "MARKET"
        del params["price"]
        del params["timeInForce"]
    # Seal the unsafe vector too, so a missing policy check cannot hide behind hash mismatch.
    data = rig(proposed, params)
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


def test_mutable_context_alias_cannot_change_wire_after_hash_check_and_rate_await() -> None:
    env = declared()
    proposed = order(envelope=env)
    data = rig(proposed, expected_order())
    assert data.contexts.value is not None
    data.rates.mutate = data.contexts.value.envelope
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert len(data.gate.calls) == 1
    assert data.gate.calls[0].envelope is not None
    assert data.gate.calls[0].envelope.authority_ref is None
    assert data.gate.calls[0].params == expected_order()


@pytest.mark.parametrize("phase", [ChannelPhase.WRITE, ChannelPhase.READ])
def test_local_channel_failure_never_becomes_a_remote_not_sent_or_retry(
    phase: ChannelPhase,
) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.gate.error = ChannelFailureError(phase, "IO")
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert len(data.gate.calls) == 1


@pytest.mark.parametrize("reason", ["IO", "DEADLINE"])
def test_connect_failure_is_not_sent_with_the_gate_down_rule_and_no_retry(reason: str) -> None:
    """AMENDMENT 5 outcome table: FAULT CONNECT and an sbox.sock error before any frame byte
    are NOT_SENT. The rule write:connect is the caller's NTC.GATE_DOWN signal."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.gate.error = ChannelFailureError(ChannelPhase.CONNECT, reason)
    assert data.gate.error.may_have_reached_gate is False
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.rule == "write:connect"
    assert result.snapshot is None
    assert len(data.gate.calls) == 1


@pytest.mark.parametrize("error", ["oversize", "refused"])
def test_pre_io_protocol_refusal_is_a_local_refusal_not_an_unknown(error: str) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.gate.error = ProtocolRefusedError(
        "SBOX_REQUEST_OVERSIZE" if error == "oversize" else "SBOX_REQUEST_REFUSED"
    )
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.rule == "write:local_refused"
    assert len(data.gate.calls) == 1


def test_foreign_reply_is_unknown_and_never_retried() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.gate.foreign = True
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert len(data.gate.calls) == 1


def test_whole_position_algo_omits_quantity_and_reduce_only() -> None:
    proposed = algo(envelope=declared(GateEffect.RISK_REDUCING))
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
        "closePosition": "true",
        "triggerPrice": "90",
    }
    data = rig(proposed, params, WriteOperation.ALGO_NEW)
    result = asyncio.run(data.face.submit_algo(data.token, proposed, deadline_ns=1000000000))
    assert result.snapshot is None
    assert len(data.gate.calls) == 1
    assert dict(data.gate.calls[0].params) == params
    assert "quantity" not in data.gate.calls[0].params
    assert "reduceOnly" not in data.gate.calls[0].params
    assert data.rates.effects == [GateEffect.RISK_REDUCING]


def test_paper_book_cannot_construct_production_trade_face() -> None:
    with pytest.raises(TradeFaceRefusedError, match="SCOPE_REFUSED"):
        BinanceTradeFace(
            scope(book=RiskBook.PAPER),
            ManualClock(0),
            rows=None,
            gate=None,
            registry=None,
            contexts=None,
            rates=None,
        )


def test_lg6_actual_client_with_only_first_five_phases_never_opens_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FirstFive:
        async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...]:
            assert deadline_ns > 0
            return (1, 2, 3, 4, 5)

    class AllPhases:
        async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...]:
            assert deadline_ns > 0
            return tuple(range(1, 20))

    class NativeSettings:
        async def current_settings(self, *, deadline_ns: int) -> Settings:
            assert deadline_ns > 0
            return build_settings(valid_bootstrap())

    attempts: list[str] = []

    async def no_connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        attempts.append(path)
        raise AssertionError("closed software lock cannot open socket")

    class RealProfile:
        """A complete UID-1010 profile, so only the software lock can refuse the write."""

        def __init__(self) -> None:
            self.calls = 0

        async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile:
            assert deadline_ns > 0
            self.calls += 1
            return ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536))

    monkeypatch.setattr(asyncio, "open_unix_connection", no_connection)
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    admission = software_live_lock(
        software_phase_check(FirstFive(), live_requires=19), NativeSettings()
    )
    profile = RealProfile()
    actual = SignedVenueClient(ManualClock(0), profile_source=profile, live_lock=admission)
    data.face._gate = actual
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.rule == "write:local_refused"
    assert attempts == []
    assert profile.calls == 0
    assert data.gate.calls == []
    if sys.platform == "linux":
        # The same client with the full phase set reaches the (refused) socket: the profile
        # is complete, so above only the closed software lock kept the socket shut.
        open_lock = software_live_lock(
            software_phase_check(AllPhases(), live_requires=19), NativeSettings()
        )
        data.face._gate = SignedVenueClient(
            ManualClock(0), profile_source=profile, live_lock=open_lock
        )
        asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
        assert profile.calls == 1
        assert attempts == ["/run/trader-sbox/sbox.sock"]


@pytest.mark.parametrize("fault", ["private", "extra", "fieldset"])
def test_unchecked_native_model_metadata_never_passes_through_as_valid_request(fault: str) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    if fault == "private":
        object.__setattr__(proposed, "__pydantic_private__", {"hidden": "SYNTHETIC"})
    elif fault == "extra":
        object.__setattr__(proposed, "__pydantic_extra__", {"hidden": "SYNTHETIC"})
    else:
        object.__setattr__(proposed, "__pydantic_fields_set__", set())
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


@pytest.mark.parametrize(
    "quantity", [Decimal(1), Decimal("1.5"), Decimal(9999999999), Decimal(10000000000)]
)
def test_coin_m_quantity_is_native_contract_count_without_dollar_conversion(
    quantity: Decimal,
) -> None:
    # COIN-M accepts only reduce-only writes (C-11 / Q22), so the count is checked on one.
    own_id = client_id(dispatch_key(), ClientIdRole.RED, BookLetter.LIVE, ContractVenue.COIN_M, 0)
    proposed = order(
        scope=scope(ContractVenue.COIN_M),
        key=InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"),
        envelope=declared(GateEffect.RISK_REDUCING),
        quantity=quantity,
        client_id=own_id,
        reduce_only=True,
        stp=StpMode.EXPIRE_MAKER,
    )
    params = expected_order()
    params.update(
        {
            "symbol": "BTCUSD_PERP",
            "quantity": str(quantity),
            "newClientOrderId": own_id,
            "reduceOnly": "true",
            "selfTradePreventionMode": "EXPIRE_MAKER",
        }
    )
    data = rig(proposed, params)
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.snapshot is None
    sendable = quantity == quantity.to_integral_value() and quantity < 10**10
    assert len(data.gate.calls) == (1 if sendable else 0)
    if data.gate.calls:
        assert data.gate.calls[0].segment == "COIN_M"
        assert data.gate.calls[0].params["quantity"] == str(quantity)


def test_shared_rate_producer_refusal_never_reaches_gate() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.rates.allowed = False
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.rates.calls == 1


@pytest.mark.parametrize("is_algo", [False, True])
def test_cancel_names_one_client_id_in_its_explicit_store(is_algo: bool) -> None:
    cid = algo().client_id if is_algo else order().client_id
    proposed = CancelRequest(
        scope=scope(),
        key=order().key,
        dispatch_key=dispatch_key(),
        client_id=cid,
        venue_order_id=None,
        store=OrderStore.ALGO if is_algo else OrderStore.ORDER,
    )
    operation = WriteOperation.ALGO_CANCEL if is_algo else WriteOperation.ORDER_CANCEL
    field = "clientAlgoId" if is_algo else "origClientOrderId"
    data = rig(proposed, {"symbol": "BTCUSDT", field: cid}, operation)
    call = (
        data.face.cancel_algo(data.token, proposed, deadline_ns=1000000000)
        if is_algo
        else data.face.cancel_order(data.token, proposed, deadline_ns=1000000000)
    )
    result = asyncio.run(call)
    assert result.snapshot is None
    assert len(data.gate.calls) == 1
    assert dict(data.gate.calls[0].params) == {"symbol": "BTCUSDT", field: cid}


@pytest.mark.parametrize("leverage", [True, False])
def test_settings_are_explicitly_bound_to_setting_envelope(leverage: bool) -> None:
    proposed = SettingRequest(
        scope=scope(),
        key=order().key,
        dispatch_key=dispatch_key(),
        leverage=2 if leverage else None,
        margin_type=None if leverage else MarginType.ISOLATED,
    )
    env = replace(
        declared(GateEffect.SETTING),
        target_leverage=2 if leverage else None,
        margin_type=None if leverage else MarginMode.ISOLATED,
    )
    params = (
        {"symbol": "BTCUSDT", "leverage": "2"}
        if leverage
        else {"symbol": "BTCUSDT", "marginType": "ISOLATED"}
    )
    data = rig(
        proposed,
        params,
        WriteOperation.LEVERAGE if leverage else WriteOperation.MARGIN_TYPE,
        envelope=env,
    )
    call = (
        data.face.set_leverage(data.token, proposed, deadline_ns=1000000000)
        if leverage
        else data.face.set_margin_type(data.token, proposed, deadline_ns=1000000000)
    )
    result = asyncio.run(call)
    assert result.snapshot is None
    assert len(data.gate.calls) == 1
    assert dict(data.gate.calls[0].params) == params


def test_missing_amend_facts_is_explicit_refusal_not_fabricated_side_or_quantity() -> None:
    proposed = AmendRequest(
        scope=scope(),
        key=order().key,
        dispatch_key=dispatch_key(),
        envelope=declared(),
        client_id=order().client_id,
        venue_order_id=None,
        quantity=Decimal("0.125"),
        price=Decimal(101),
    )
    data = rig(proposed, {"symbol": "BTCUSDT"}, WriteOperation.ORDER_AMEND)
    result = asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.rates.calls == 0


def test_missing_real_registry_and_dispatch_suppliers_refuses_without_call() -> None:
    face = BinanceTradeFace(
        scope(),
        ManualClock(0),
        rows=None,
        gate=None,
        registry=None,
        contexts=None,
        rates=None,
    )
    result = asyncio.run(
        face.submit_order(DispatchToken(dispatch_key()), order(), deadline_ns=1000000000)
    )
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.snapshot is None


def test_missing_image_registry_pin_refuses_even_with_matching_data_port() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.face._registry_pin = None
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.registry.calls == []


@pytest.mark.parametrize("kind", ["missing", "empty", "duplicate"])
def test_injected_private_table_must_select_exactly_one_row(kind: str) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    row = row_for(ContractVenue.USD_M, WriteOperation.ORDER_NEW)
    data.face._rows = None if kind == "missing" else () if kind == "empty" else (row, row)
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.registry.calls == []


def amendment_request(*, quantity: Decimal | None = None) -> AmendRequest:
    original = order(envelope=declared())
    return AmendRequest(
        scope=original.scope,
        key=original.key,
        dispatch_key=DispatchKey(original.dispatch_key.intent_id, DispatchPurpose.AMEND, 0, 0),
        client_id=original.client_id,
        venue_order_id=None,
        quantity=quantity,
        price=Decimal(101) if quantity is None else None,
        envelope=original.envelope,
    )


def amendment_data(proposed: AmendRequest) -> DurableAmendContext:
    assert proposed.client_id is not None
    return DurableAmendContext(
        v=1,
        request_id=RID,
        request_sha256=request_hash(proposed),
        modify_id=17,
        order_revision=3,
        scope=proposed.scope,
        key=proposed.key,
        client_id=proposed.client_id,
        order_id="123",
        side=OrderSide.BUY,
        kind=OrderStore.ORDER,
        order_type=OrderType.LIMIT,
        purpose=DispatchPurpose.PRIMARY,
        state=OrderState.ACKED,
        source=EvidenceSource.QUERY,
        quantity=Decimal("0.125"),
        price=Decimal(100),
        cumulative_quantity=Decimal(0),
        reduce_only=False,
    )


AMEND_PARAMS = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "orderId": "123",
    "quantity": "0.125",
    "price": "101",
    "modifyId": "17",
}
UNDECIDED = "TRADE_AMEND_GATE_ROW_UNDECIDED"


def prepare_error(data: Rig, proposed: AmendRequest) -> str:
    """The reason the face refuses an amend before rate or RPC (amends never reach the gate)."""
    with pytest.raises(ValueError, match=r"(?s).") as caught:
        asyncio.run(
            data.face._prepare(WriteOperation.ORDER_AMEND, data.token, proposed, 1000000000)
        )
    return str(caught.value)


@pytest.mark.parametrize("quantity", [None, Decimal("0.25")], ids=["price-only", "quantity-only"])
def test_amend_builds_both_native_fields_and_persistent_id_without_unsupported_stp(
    quantity: Decimal | None,
) -> None:
    proposed = amendment_request(quantity=quantity)
    expected = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "orderId": "123",
        "quantity": "0.125" if quantity is None else "0.25",
        "price": "101" if quantity is None else "100",
        "modifyId": "17",
    }
    data = rig(proposed, expected, WriteOperation.ORDER_AMEND)
    assert data.contexts.value is not None
    data.contexts.value = replace(data.contexts.value, amendment=amendment_data(proposed))
    # Every check passed, including the durable hash sealed over exactly this vector, so the
    # builder made exactly ``expected``, without selfTradePreventionMode.
    assert prepare_error(data, proposed) == UNDECIDED
    assert "selfTradePreventionMode" not in expected
    outcome = asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert outcome.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert outcome.outcome.rule == "write:local_refused"
    assert outcome.snapshot is None
    assert data.gate.calls == []
    assert data.rates.calls == 0


def test_amend_is_refused_locally_until_the_gate_amend_row_is_decided() -> None:
    """The frozen SafeBox amend rows take origClientOrderId only (no orderId or modifyId),
    so the gate refuses the PLAN 4.4/5.3 amend categorically: no amend reaches the gate."""
    proposed = amendment_request()
    data = rig(proposed, dict(AMEND_PARAMS), WriteOperation.ORDER_AMEND)
    assert data.contexts.value is not None
    data.contexts.value = replace(data.contexts.value, amendment=amendment_data(proposed))
    outcome = asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert outcome.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.rates.calls == 0
    assert data.registry.calls == ["BN-UM-ORDER-AMEND"]


@pytest.mark.parametrize(
    "changes",
    [
        {"v": True},
        {"modify_id": True},
        {"price": "100"},
        {"reduce_only": True},
        {"purpose": DispatchPurpose.PROTECT_STOP},
        {"source": EvidenceSource.REST},
        {"state": OrderState.UNKNOWN},
        {"request_id": "foreign"},
        {"request_sha256": "0" * 64},
        {"client_id": "foreign"},
    ],
    ids=[
        "bool-v",
        "bool-id",
        "money-text",
        "reduce",
        "protect",
        "place-response",
        "unknown",
        "id",
        "hash",
        "client",
    ],
)
def test_amend_refuses_unchecked_or_cross_request_binding_before_rate_or_rpc(
    changes: dict[str, object],
) -> None:
    proposed = amendment_request()
    # Seal the vector the face would build, so only the DurableAmendContext checks can refuse.
    data = rig(proposed, dict(AMEND_PARAMS), WriteOperation.ORDER_AMEND)
    assert data.contexts.value is not None
    data.contexts.value = replace(
        data.contexts.value, amendment=amendment_data(proposed).model_copy(update=changes)
    )
    assert prepare_error(data, proposed) != UNDECIDED
    outcome = asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert outcome.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.rates.calls == 0
    assert data.gate.calls == []


def test_amend_detaches_and_checks_native_nested_scope_before_any_rpc() -> None:
    proposed = amendment_request()
    facts = amendment_data(proposed)
    malformed_scope = facts.scope.model_copy(update={"book": "LIVE"})
    facts = facts.model_copy(update={"scope": malformed_scope})
    data = rig(proposed, dict(AMEND_PARAMS), WriteOperation.ORDER_AMEND)
    assert data.contexts.value is not None
    data.contexts.value = replace(data.contexts.value, amendment=facts)
    assert prepare_error(data, proposed) != UNDECIDED
    outcome = asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert outcome.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


def test_every_gate_answer_settles_its_rate_admission_once() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.rates.effects == [GateEffect.RISK_INCREASING]
    assert data.rates.released == []
    assert len(data.rates.settled) == 1
    permit, reply = data.rates.settled[0]
    assert permit == ("permit", 1)
    assert reply is not None
    assert reply.outcome is GateOutcomeKind.REFUSED


def test_lost_gate_answer_settles_as_unknown_and_local_refusal_releases() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.gate.error = ChannelFailureError(ChannelPhase.READ, "IO")
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert data.rates.settled == [(("permit", 1), None)]
    assert data.rates.released == []
    refused = rig(proposed, expected_order())
    refused.gate.error = ClientRefusedError("synthetic local precondition")
    result = asyncio.run(refused.face.submit_order(refused.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert refused.rates.released == [("permit", 1)]
    assert refused.rates.settled == []


def test_refused_admission_has_nothing_to_hand_back() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.rates.allowed = False
    asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert data.rates.released == []
    assert data.rates.settled == []


def test_rate_accounting_fault_never_changes_the_classified_answer() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    data.rates.fail_accounting = True
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert len(data.gate.calls) == 1
    assert len(data.rates.settled) == 1


def test_deadline_lost_after_admission_releases_it_before_any_rpc() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    clock = ManualClock(0)

    class LateRates(RateData):
        async def acquire(
            self, row: WriteRow, *, effect: GateEffect | None, deadline_ns: int
        ) -> object | None:
            permit = await super().acquire(row, effect=effect, deadline_ns=deadline_ns)
            clock.advance_ns(deadline_ns)
            return permit

    rates = LateRates()
    face = BinanceTradeFace(
        proposed.scope,
        clock,
        rows=WRITE_TABLE,
        gate=data.gate,
        registry=RegistryInput(data.registry, PIN),
        contexts=data.contexts,
        rates=rates,
    )
    result = asyncio.run(face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert rates.released == [("permit", 1)]
    assert rates.settled == []


@pytest.mark.parametrize("after_consume", [False, True])
def test_cancellation_retires_the_actual_rate_ticket_around_permit_consumption(
    after_consume: bool,
) -> None:
    """A local Gate fixture exposes the boundary; it makes no peer or venue claim."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    clock = ManualClock(0)
    governor = RateGovernor(
        {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
    )
    rates = GovernorRateSource(governor)
    entered = asyncio.Event()

    class WaitingGate:
        async def write(
            self,
            proposed: WriteRequest,
            *,
            send_by_ns: int,
            deadline_ns: int,
            before_send: BeforeSend | None = None,
            on_outcome: OutcomeObserver | None = None,
        ) -> GateOutcome:
            del on_outcome  # This fixture never completes a reply.
            assert 0 < send_by_ns <= deadline_ns
            assert before_send is not None
            if after_consume:
                before_send.consume(request_frame(proposed)[0])
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError("the test always cancels this pending gate")

    async def exercise() -> None:
        face = BinanceTradeFace(
            proposed.scope,
            clock,
            rows=WRITE_TABLE,
            gate=WaitingGate(),
            registry=RegistryInput(data.registry, PIN),
            contexts=data.contexts,
            rates=rates,
        )
        task = asyncio.create_task(
            face.submit_order(
                data.token, proposed, deadline_ns=FUNCTIONAL_JOURNAL_WAIT_MS * 1000000
            )
        )
        await asyncio.wait_for(entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        snapshot = governor.snapshot(VenueId.BINANCE)
        assert snapshot.open_tickets == 0
        assert snapshot.weight.own_in_window == (1 if after_consume else 0)

    asyncio.run(exercise())


def test_gate_gets_the_stored_cutoff_for_the_frame_and_the_caller_deadline_for_the_reply() -> None:
    """P5 6/T3 (AMENDMENT 5): the gate may sign up to its timeout after the frame write, so the
    frame must leave before the stored send cutoff; only the reply wait may run to the deadline."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert data.gate.deadlines == [(SEND_BY, 1000000000)]
    # A caller deadline before the stored cutoff ends the frame write too.
    early = rig(proposed, expected_order())
    asyncio.run(early.face.submit_order(early.token, proposed, deadline_ns=SEND_BY - 1))
    assert early.gate.deadlines == [(SEND_BY - 1, SEND_BY - 1)]


@pytest.mark.parametrize("stage", ["registry", "context", "rates"])
@pytest.mark.parametrize("late", [False, True])
def test_preflight_that_reaches_the_stored_cutoff_never_hands_the_frame_to_the_gate(
    stage: str, *, late: bool
) -> None:
    """A slow preflight step that reaches the cutoff refuses before RPC (zero bytes), although the
    caller's reply deadline is still 400 ms away; one step earlier the frame is sent."""
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    clock = ManualClock(0)
    reached = SEND_BY if late else SEND_BY - 1

    class SlowRegistry(RegistryData):
        async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None:
            binding = await super().row(endpoint_id, deadline_ns=deadline_ns)
            if stage == "registry":
                clock.advance_ns(reached)
            return binding

    class SlowContexts(ContextData):
        async def context(self, key: DispatchKey, *, deadline_ns: int) -> DispatchContext | None:
            value = await super().context(key, deadline_ns=deadline_ns)
            if stage == "context":
                clock.advance_ns(reached)
            return value

    class SlowRates(RateData):
        async def acquire(
            self, row: WriteRow, *, effect: GateEffect | None, deadline_ns: int
        ) -> object | None:
            assert deadline_ns == SEND_BY
            permit = await super().acquire(row, effect=effect, deadline_ns=deadline_ns)
            if stage == "rates":
                clock.advance_ns(reached)
            return permit

    registry = SlowRegistry(data.registry.binding)
    rates = SlowRates()
    face = BinanceTradeFace(
        proposed.scope,
        clock,
        rows=WRITE_TABLE,
        gate=data.gate,
        registry=RegistryInput(registry, PIN),
        contexts=SlowContexts(data.contexts.value),
        rates=rates,
    )
    result = asyncio.run(face.submit_order(data.token, proposed, deadline_ns=1000000000))
    if late:
        assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert result.outcome.rule == "write:local_refused"
        assert data.gate.calls == []
        assert rates.released == ([("permit", 1)] if stage == "rates" else [])
        assert rates.calls == (1 if stage == "rates" else 0)
    else:
        assert data.gate.deadlines == [(SEND_BY, 1000000000)]
        assert rates.released == []


@pytest.mark.parametrize("send_by", [True, 0, -1, "600000000", None])
def test_context_without_a_native_send_cutoff_never_reaches_the_gate(send_by: object) -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    assert data.contexts.value is not None
    data.contexts.value = replace(data.contexts.value, send_by_ns=cast("int", send_by))
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
    assert data.rates.calls == 0
