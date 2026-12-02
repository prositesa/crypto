"""N13 identity joins, never a native startup/readiness or sending witness.

The negative uses actual older terminal E11 model rows on the SIM account.
The PRIMARY join control reads the original FULL financial binding and the
existing SQL reconciliation checkpoint; its venue replies are synthetic DATA.
This does not implement or credit a NativeLocalStateSource exposure producer.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import sim_entry
from tests.unit.execution.oms_normal_inputs import snapshot
from tests.unit.recon.e13_support import Corrected, recon_rig, resting_entry
from tests.unit.store.test_order_machine import machine_rig
from trader.adapters.sim.scripts import FaultKind
from trader.recon.recon import LocalStateSource, Recon, ReconKeys, _Collected
from trader.store.audit_db import AuditLog
from trader.store.repos.recon_runtime import NativeReconRepository
from trader_domain.clock import ManualClock
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_machine import OrderState
from trader_domain.outcomes import TransportPhase, classify_read_outcome
from trader_domain.recon_model import ClientBinding, IntentExposure, ReconLocalState
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import VenueAlgo, VenueOrder, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.venue_ports import VenueReads


def test_terminal_unrelated_primary_history_never_resolves_the_original_orphan() -> None:
    rig = recon_rig()
    old_intent, _, _ = sim_entry(880_031)
    rig.rig.faults((FaultKind.SYMBOL_RESTRICT, "submit_order"))
    terminal = rig.rig.sim.submit(rig.rig.engine, old_intent)
    assert terminal.order_state is OrderState.REJECTED
    old_key = DispatchKey(old_intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    assert rig.rig.sink.journal.dispatch_state(old_key) == "OUTCOME"
    assert rig.rig.sink.journal.record(old_key) is not None
    orphan = resting_entry(rig.venue, serial=7, price="80000.00")
    survivors = rig.local.surviving_intents()
    assert len(survivors) == 2
    assert old_intent.intent_id in {context[3] for context in survivors}
    assert orphan.dispatch_key.intent_id not in {context[3] for context in survivors}

    first = rig.full(boot=True)
    # Both historical families really ran, including the older terminal one.
    old_close = client_id(
        DispatchKey(old_intent.intent_id, DispatchPurpose.EMERGENCY, 0, 0),
        ClientIdRole.EMG,
        BookLetter.SIMULATION,
        rig.key.segment,
        0,
    )
    assert old_close in first.n13_queries
    assert len(first.n13_queries) == 2 * 4 * 9
    assert orphan.client_id not in first.n13_queries
    assert rig.recon.n13_pending == frozenset({rig.key})
    assert [
        (name, cid)
        for name, cid in rig.writes()
        if name == "cancel_order" and cid == orphan.client_id
    ] == [("cancel_order", orphan.client_id)]
    # A successful cancel and clean later rounds do not restore the lost parent.
    for _ in range(3):
        rig.advance_s(1)
        later = rig.full()
        assert later.n13_queries == ()
        assert rig.recon.n13_pending == frozenset({rig.key})
    assert rig.recon.stable()
    assert rig.recon.entry_code(rig.key) is RiskCode("NTC.SYMBOL_FROZEN")
    assert rig.recon.entry_code() is RiskCode("NTC.RECONCILIATION_PENDING")
    assert not rig.recon.entries_allowed()


@dataclass
class _Lookup:
    """External reply DATA only; no sender, native readiness or financial effect."""

    scope: VenueScope
    target: VenueOrder
    mode: str

    async def order_by_client_id(
        self, key: InstrumentKey, cid: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        assert deadline_ns > 0
        if cid != self.target.client_id:
            return VenueResult(classify_read_outcome(http_status=400, exchange_code=-2013), None)
        if self.mode == "read-failed":
            return VenueResult(classify_read_outcome(fault_phase=TransportPhase.CONNECT), None)
        row = self.target
        if self.mode == "wrong-key":
            row = row.model_copy(update={"key": InstrumentKey(key.segment, "ETHUSDT")})
        return VenueResult(classify_read_outcome(http_status=200), row)

    async def algo_by_client_id(
        self, _key: InstrumentKey, _cid: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        assert deadline_ns > 0
        return VenueResult(classify_read_outcome(http_status=400, exchange_code=-2013), None)


@pytest.mark.parametrize("mode", ["related", "read-failed", "wrong-key"])
def test_primary_resolution_needs_the_same_durable_exposure_and_validated_lookup(
    tmp_path: Path, mode: str
) -> None:
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        clock = runtime.clock
        assert isinstance(clock, ManualClock)
        record = current.record
        financial = current.risk.durable.repository.read(record.scope.book)
        assert financial is not None
        (held,) = financial.ledger.items
        assert held.binding is not None
        assert held.binding.client_order_id == record.client_id
        assert held.spec.original.intent_id == record.key.intent_id
        assert record.side is not None
        exposure = IntentExposure(
            intent_id=held.spec.original.intent_id,
            scope=record.scope,
            key=held.binding.key,
            side=record.side,
            approved_quantity=held.spec.original.quantity,
            client_ids=frozenset({held.binding.client_order_id}),
        )
        state = ReconLocalState(
            book=record.scope.book,
            venue_id=record.scope.venue_id,
            intent_exposures=(exposure,),
        )
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        before = current.risk.durable.repository.financial_snapshot()

        def persist(writer: WriterConnection) -> str:
            with writer.transaction():
                return repository._checkpoint_pending(writer, state, None)

        runtime.core_writer.call(persist, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        head = runtime.core_writer.call(lambda writer: AuditLog(writer, clock).verify())
        stored = repository.checkpoint(state.book, state.venue_id, expected_audit=head)
        assert stored is not None
        assert stored == state
        assert current.risk.durable.repository.financial_snapshot() == before
        assert record.client_id is not None
        target = ClientBinding(record.scope, record.instrument, record.client_id)
        context = (record.scope, record.instrument, record.family, record.key.intent_id)
        # This is an isolated collector control, not NativeLocalStateSource or
        # READY: the context is the actual retained FULL record above.
        local = cast("LocalStateSource", SimpleNamespace(surviving_intents=lambda: (context,)))
        reader = _Lookup(record.scope, snapshot(current.initial), mode)
        recon = Recon(
            book=state.book,
            venue_id=state.venue_id,
            reads={record.scope.segment: cast("VenueReads", reader)},
            clock=clock,
            corrected=Corrected(clock),
            local=local,
            keys=ReconKeys(),
            boot_id=record.tx2_boot_id,
        )
        queried, observations, _found, related = asyncio.run(
            recon._n13(frozenset({record.instrument}), frozenset({target}), stored, _Collected())
        )
        assert queried.count(record.client_id) == 1
        if mode == "related":
            assert related == frozenset({target})
            assert any(row.client_id == record.client_id for row in observations)
        else:
            assert related == frozenset()
        assert current.risk.durable.repository.financial_snapshot() == before
