"""Review-only witness tests (scratch; never committed).

Each test seals the exact wire that a mutant would send, so only the guarded check
under review can refuse. They pass on the original PR20 source.
"""

import asyncio
import hashlib
from dataclasses import replace

import pytest

from tests.unit.adapters.binance.test_trade_face import (
    PIN,
    RID,
    GateData,
    amendment_data,
    amendment_request,
    declared,
    expected_order,
    rig,
)
from tests.unit.config.support import valid_bootstrap
from tests.unit.execution.test_venue_models import algo, order
from trader.adapters.base.license import SoftwareLockRefusedError, software_phase_check
from trader.adapters.binance.license import software_live_lock
from trader.adapters.binance.trade_endpoints import row_for
from trader.adapters.binance.trade_face import RegistryBinding
from trader.config import Settings, build_settings
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_machine import EvidenceSource, OrderState
from trader_domain.guard_wire import (
    GateEffect,
    GateOutcome,
    GateOutcomeKind,
    SentAnswer,
    WriteRequest,
    encode,
)
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import WorkingType
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId

AMEND_PARAMS = {
    "symbol": "BTCUSDT",
    "side": "BUY",
    "orderId": "123",
    "quantity": "0.125",
    "price": "101",
    "modifyId": "17",
}


@pytest.mark.parametrize(
    "changes",
    [
        {"reduce_only": True},
        {"purpose": DispatchPurpose.PROTECT_STOP},
        {"source": EvidenceSource.REST},
        {"state": OrderState.UNKNOWN},
        {"request_id": "foreign"},
        {"request_sha256": "0" * 64},
        {"client_id": "foreign"},
    ],
    ids=["reduce", "protect", "place-response", "unknown", "id", "hash", "client"],
)
def test_w1_amend_facts_refuse_even_when_the_durable_hash_matches(
    changes: dict[str, object],
) -> None:
    proposed = amendment_request()
    data = rig(proposed, dict(AMEND_PARAMS), WriteOperation.ORDER_AMEND)
    assert data.contexts.value is not None
    data.contexts.value = replace(
        data.contexts.value, amendment=amendment_data(proposed).model_copy(update=changes)
    )
    outcome = asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert outcome.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


def test_w1_control_valid_amend_with_same_params_is_sent() -> None:
    proposed = amendment_request()
    data = rig(proposed, dict(AMEND_PARAMS), WriteOperation.ORDER_AMEND)
    assert data.contexts.value is not None
    data.contexts.value = replace(data.contexts.value, amendment=amendment_data(proposed))
    asyncio.run(data.face.amend_order(data.token, proposed, deadline_ns=1000000000))
    assert len(data.gate.calls) == 1


def test_w2_context_envelope_must_equal_request_envelope_even_with_matching_hash() -> None:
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


@pytest.mark.parametrize("fault", ["other_operation", "other_path"])
def test_w3_registry_row_must_equal_the_local_builder_row(fault: str) -> None:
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


@pytest.mark.parametrize("fault", ["contract_price", "price_protect"])
def test_w4_algo_working_type_and_price_protect_are_pinned(fault: str) -> None:
    if fault == "contract_price":
        proposed = algo(
            envelope=declared(GateEffect.RISK_REDUCING), working_type=WorkingType.CONTRACT_PRICE
        )
        working = "CONTRACT_PRICE"
    else:
        proposed = algo(envelope=declared(GateEffect.RISK_REDUCING), price_protect=True)
        working = "MARK_PRICE"
    params = {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "positionSide": "BOTH",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "algoType": "CONDITIONAL",
        "type": "STOP_MARKET",
        "clientAlgoId": proposed.client_id,
        "workingType": working,
        "priceProtect": "false",
        "closePosition": "true",
        "triggerPrice": "90",
    }
    data = rig(proposed, params, WriteOperation.ALGO_NEW)
    result = asyncio.run(data.face.submit_algo(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []


class SentGate(GateData):
    async def write(self, proposed: WriteRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns > 0
        self.calls.append(proposed)
        return GateOutcome(
            request_id=proposed.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(
                status=200,
                rate_headers={},
                body=(
                    '{"orderId":123,"status":"NEW","avgPrice":"999999",'
                    '"executedQty":"0.125","cumQuote":"124999.875"}'
                ),
                sign_ts=1,
            ),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


def test_w5_m5_27_accepted_place_reply_never_becomes_a_fill_snapshot() -> None:
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    gate = SentGate()
    data.face._gate = gate
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert len(gate.calls) == 1
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert result.snapshot is None


class FirstFive:
    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...]:
        assert deadline_ns > 0
        return (1, 2, 3, 4, 5)


class NativeSettings:
    async def current_settings(self, *, deadline_ns: int) -> Settings:
        assert deadline_ns > 0
        return build_settings(valid_bootstrap())


def test_w6_licence_is_never_minted_with_only_first_five_phases() -> None:
    checker = software_live_lock(
        software_phase_check(FirstFive(), live_requires=19), NativeSettings()
    )
    assert checker is not None
    with pytest.raises(SoftwareLockRefusedError):
        asyncio.run(checker.mint(deadline_ns=100))
    with pytest.raises(SoftwareLockRefusedError):
        asyncio.run(checker.require_open(deadline_ns=100))
