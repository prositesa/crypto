"""PR52 merge: the Bybit/OKX gate face core writes the frame only before the stored send cutoff.

P5 section 6 T3 and AMENDMENT 5: the gate may sign up to its write timeout after it receives the
frame, so the shared ``DispatchContext`` (trader/adapters/base/face_context.py) carries
``send_by_ns``, the dispatcher's ``send_window`` cutoff of the stored row. Every face bounds its
remaining preflight and the frame write by it and waits for the reply until the caller's
deadline, exactly as the Binance face does. Both faces share the core
(trader/adapters/base/gate_face.py), so each case runs on Bybit and OKX.
"""

import asyncio
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.adapters.gate_face_support import BYBIT, DEADLINE, OKX, SEND_BY, Rig, reduce, rig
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


def make(segment: ContractVenue) -> Rig:
    face_type, rows = FACES[segment]
    return rig(face_type, rows, segment, WriteOperation.ORDER_NEW, reduce(segment))


def send(data: Rig, segment: ContractVenue, deadline_ns: int) -> VenueResult[object]:
    face = data.face
    assert isinstance(face, (BybitTradeFace, OkxTradeFace))
    return asyncio.run(face.submit_order(data.token, reduce(segment), deadline_ns=deadline_ns))


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_the_frame_write_ends_at_the_stored_cutoff_and_the_reply_at_the_deadline(
    segment: ContractVenue,
) -> None:
    data = make(segment)
    assert send(data, segment, DEADLINE).outcome.outcome_class is OutcomeClass.ACCEPTED
    assert data.gate.deadlines == [(SEND_BY, DEADLINE)]


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_an_earlier_caller_deadline_is_also_the_frame_write_deadline(
    segment: ContractVenue,
) -> None:
    data = make(segment)
    early = SEND_BY - 1
    assert send(data, segment, early).outcome.outcome_class is OutcomeClass.ACCEPTED
    assert data.gate.deadlines == [(early, early)]


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_a_passed_send_cutoff_sends_nothing_even_before_the_reply_deadline(
    segment: ContractVenue,
) -> None:
    data = make(segment)
    data.clock.advance_ns(SEND_BY)
    result = send(data, segment, DEADLINE)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert result.snapshot is None
    assert data.gate.calls == []
    assert data.lanes.calls == []


@pytest.mark.parametrize("segment", [BYBIT, OKX])
@pytest.mark.parametrize("cutoff", [0, -1, True, None, float(SEND_BY)])
def test_a_context_without_a_valid_send_cutoff_is_refused_before_rpc(
    segment: ContractVenue, cutoff: object
) -> None:
    data = make(segment)
    stored = data.contexts.value
    assert stored is not None
    data.contexts.value = replace(stored, send_by_ns=cutoff)  # type: ignore[arg-type]
    result = send(data, segment, DEADLINE)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert data.gate.calls == []
