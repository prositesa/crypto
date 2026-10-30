"""MV17/MV18 review (mutant M09): a gate.write error is NOT_SENT only before the gate.

``GateFaceCore.run`` turns a channel failure into NOT_SENT ``write:connect`` ONLY when it failed
while connecting (no byte can have reached sbox.sock). A failure while writing or reading may have
reached the gate, so it stays INDETERMINATE: the engine must reconcile by id, never release and
resend (a duplicate order). Both faces share the core, so each case runs on Bybit and OKX.
"""

import asyncio
from typing import Final

import pytest

from tests.unit.adapters.gate_face_support import BYBIT, DEADLINE, OKX, Rig, reduce, rig
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelPhase,
    ClientRefusedError,
    ProtocolRefusedError,
)
from trader.adapters.bybit import trade_endpoints as bybit_endpoints
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx import trade_endpoints as okx_endpoints
from trader.adapters.okx.trade_face import OkxTradeFace
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import VenueResult
from trader_domain.venue_write_binding import WriteOperation

FACES: Final = {
    BYBIT: (BybitTradeFace, bybit_endpoints.WRITE_TABLE),
    OKX: (OkxTradeFace, okx_endpoints.WRITE_TABLE),
}


def make(segment: ContractVenue, error: Exception | None) -> Rig:
    face_type, rows = FACES[segment]
    data = rig(face_type, rows, segment, WriteOperation.ORDER_NEW, reduce(segment))
    data.gate.error = error
    return data


def send(data: Rig, segment: ContractVenue) -> VenueResult[object]:
    face = data.face
    assert isinstance(face, (BybitTradeFace, OkxTradeFace))
    return asyncio.run(face.submit_order(data.token, reduce(segment), deadline_ns=DEADLINE))


def halted(data: Rig) -> bool:
    face = data.face
    assert isinstance(face, (BybitTradeFace, OkxTradeFace))
    return face.halted


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_a_connect_failure_is_not_sent_and_the_next_write_is_sent(segment: ContractVenue) -> None:
    data = make(segment, ChannelFailureError(ChannelPhase.CONNECT, "IO"))
    result = send(data, segment)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.rule == "write:connect"
    assert result.snapshot is None
    assert not halted(data)
    data.gate.error = None
    assert send(data, segment).outcome.outcome_class is OutcomeClass.ACCEPTED
    assert len(data.gate.calls) == 2


@pytest.mark.parametrize("segment", [BYBIT, OKX])
@pytest.mark.parametrize(
    ("phase", "reason"),
    [
        (ChannelPhase.WRITE, "IO"),
        (ChannelPhase.WRITE, "DEADLINE"),
        (ChannelPhase.READ, "IO"),
        (ChannelPhase.READ, "PROTOCOL"),
        (ChannelPhase.READ, "DEADLINE"),
    ],
)
def test_a_failure_after_the_connect_is_indeterminate_never_not_sent(
    segment: ContractVenue, phase: ChannelPhase, reason: str
) -> None:
    """M09: the frame may have reached the gate; NOT_SENT here would release and resend it."""
    data = make(segment, ChannelFailureError(phase, reason))
    result = send(data, segment)
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert result.outcome.rule != "write:connect"
    assert result.snapshot is None
    # an unknown answer is never a venue latch: the next write still reaches the gate
    assert not halted(data)
    data.gate.error = None
    assert send(data, segment).outcome.outcome_class is OutcomeClass.ACCEPTED
    assert len(data.gate.calls) == 2


@pytest.mark.parametrize("segment", [BYBIT, OKX])
@pytest.mark.parametrize(
    "error", [ClientRefusedError("SBOX_PIN_REFUSED"), ProtocolRefusedError("SBOX_REQUEST_REFUSED")]
)
def test_a_client_refusal_before_the_channel_is_not_sent(
    segment: ContractVenue, error: Exception
) -> None:
    data = make(segment, error)
    result = send(data, segment)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.outcome.rule == "write:local_refused"
    assert not halted(data)


@pytest.mark.parametrize("segment", [BYBIT, OKX])
@pytest.mark.parametrize("error", [RuntimeError("other"), OSError("io"), TimeoutError()])
def test_any_other_gate_error_is_indeterminate(segment: ContractVenue, error: Exception) -> None:
    data = make(segment, error)
    result = send(data, segment)
    assert result.outcome.outcome_class is OutcomeClass.INDETERMINATE
    assert result.snapshot is None
    assert not halted(data)
