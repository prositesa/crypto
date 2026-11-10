"""MV17/MV18 review: the service's ONE durable producer feeds the Bybit and OKX faces.

``StoreDispatchContexts`` (trader/sys/service/production_ports.py) reads the actual SENT dispatch
row of the real single-writer Store and returns the SHARED ``DispatchContext``
(trader/adapters/base/face_context.py). Here it is composed with each gate face: the face accepts
that record, rebuilds the frame TX1 stored, and sends exactly it before the stored send cutoff
(PR52 ``send_by_ns``, the dispatcher's send_window); the OKX expTime comes from the stored frame.
No exchange, no LIVE authority: the gate is the loopback venue.
"""

import asyncio
import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.gate_face_support import (
    BYBIT,
    DEADLINE,
    NOT_AFTER_MS,
    OKX,
    PIN,
    BandData,
    LanesData,
    LoopbackVenue,
    RegistryData,
    bybit_answer,
    entry,
    frame_for,
    key,
    licensing,
    okx_answer,
    scope,
)
from tests.unit.execution.test_dispatch import BOUNDS
from tests.unit.execution.test_journal_model import make_record
from trader.adapters.base.face_context import DispatchContext, RegistryInput
from trader.adapters.bybit import trade_endpoints as bybit_endpoints
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx import trade_endpoints as okx_endpoints
from trader.adapters.okx.trade_face import OkxTradeFace
from trader.execution.dispatch import send_window
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.production_ports import StoreDispatchContexts
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import WriteRequest, decode, encode
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import OrderRequest, VenueResult
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import venue_of


def stored_record(segment: ContractVenue, request: OrderRequest) -> DispatchRecord:
    """The TX1 row of one entry: the canonical frame the ONE venue builder made, and its hash."""
    encoded = encode(frame_for(segment, WriteOperation.ORDER_NEW, request))
    digest = hashlib.sha256(encoded).hexdigest()
    return make_record(
        key=request.dispatch_key,
        scope=scope(segment),
        instrument=key(segment),
        client_id=request.client_id,
        canonical_request=encoded,
        request_hash=digest,
        gate_request_sha256=digest,
        side=Side.BUY,
        quantity=request.quantity,
    )


@contextmanager
def store(tmp_path: Path) -> Iterator[ExecutionStoreRuntime]:
    runtime = ExecutionStoreRuntime(
        ManualClock(0, 0), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        yield runtime
    finally:
        runtime.close()


def face(
    segment: ContractVenue, gate: LoopbackVenue, source: StoreDispatchContexts
) -> BybitTradeFace | OkxTradeFace:
    face_type, rows = (
        (BybitTradeFace, bybit_endpoints.WRITE_TABLE)
        if segment is BYBIT
        else (OkxTradeFace, okx_endpoints.WRITE_TABLE)
    )
    return face_type(
        scope(segment),
        ManualClock(0),
        rows=rows,
        gate=gate,
        registry=RegistryInput(RegistryData(rows), PIN),
        contexts=source,
        lanes=LanesData(),
        licensing=licensing(venue_of(segment)),
        bands=BandData(),
    )


def submit(target: BybitTradeFace | OkxTradeFace, request: OrderRequest) -> VenueResult[object]:
    token = DispatchToken(request.dispatch_key)
    return asyncio.run(target.submit_order(token, request, deadline_ns=DEADLINE))


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_the_store_context_producer_feeds_the_gate_face_which_sends_the_stored_frame(
    tmp_path: Path, segment: ContractVenue
) -> None:
    request = entry(segment)
    record = stored_record(segment, request)
    with store(tmp_path) as runtime:
        runtime.journal.reserve(record)
        runtime.journal.mark_sent(record.key)
        source = StoreDispatchContexts(runtime.journal, boot_id=record.tx2_boot_id, bounds=BOUNDS)
        produced = asyncio.run(source.context(record.key, deadline_ns=DEADLINE))
        assert type(produced) is DispatchContext
        assert produced.stored_request == decode(WriteRequest, record.canonical_request)
        cutoff, _ = send_window(record, BOUNDS)
        assert produced.send_by_ns == cutoff
        gate = LoopbackVenue(bybit_answer() if segment is BYBIT else okx_answer())
        result = submit(face(segment, gate, source), request)
    assert result.outcome.outcome_class is OutcomeClass.ACCEPTED
    assert gate.refused == []
    assert len(gate.calls) == 1
    assert encode(gate.calls[0]) == record.canonical_request
    # The frame write ends at the stored cutoff, the reply wait at the caller's deadline.
    assert gate.deadlines == [(cutoff, DEADLINE)]
    if segment is OKX:
        assert gate.calls[0].params["expTime"] == str(NOT_AFTER_MS)


@pytest.mark.parametrize("segment", [BYBIT, OKX])
def test_a_dispatch_that_is_not_sent_gives_no_context_and_the_face_sends_nothing(
    tmp_path: Path, segment: ContractVenue
) -> None:
    request = entry(segment)
    record = stored_record(segment, request)
    with store(tmp_path) as runtime:
        runtime.journal.reserve(record)  # CREATED, never SENT
        source = StoreDispatchContexts(runtime.journal, boot_id=record.tx2_boot_id, bounds=BOUNDS)
        gate = LoopbackVenue(bybit_answer() if segment is BYBIT else okx_answer())
        result = submit(face(segment, gate, source), request)
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert gate.calls == []
