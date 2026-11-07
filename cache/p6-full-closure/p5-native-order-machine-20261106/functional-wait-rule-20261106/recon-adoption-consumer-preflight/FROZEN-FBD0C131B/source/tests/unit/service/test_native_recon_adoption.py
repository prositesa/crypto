"""Native Store observations for E13; fixture facts are not LIVE admission."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_order_machine import db_state, machine_rig
from trader.store.audit_db import AuditLog
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.recon_runtime import (
    NativeReconRepository,
    decode_local_state,
    encode_local_state,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.recon_model import ReconLocalState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection


def test_native_inventory_reads_exact_machine_without_writing_or_releasing_risk(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        inventory = repository.inventory(
            current.record.scope.book,
            current.record.scope.venue_id,
            current.risk.durable.repository._digest,
        )
        assert inventory.orders == (current.initial,)
        assert inventory.machines[0].client_id == current.initial.client_id
        assert inventory.ownership.publication.sha256 == current.risk.durable.repository._digest
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_native_inventory_rejects_foreign_financial_predecessor_without_effect(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        repository = NativeReconRepository(
            current.risk.runtime.intents,
            current.machine,
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        before = db_state(current)
        with pytest.raises(
            RepositoryConflictError, match="OWNERSHIP_FINANCIAL_PREDECESSOR_CHANGED"
        ):
            repository.inventory(current.record.scope.book, current.record.scope.venue_id, "0" * 64)
        assert db_state(current) == before


def test_closed_local_codec_round_trips_and_refuses_unknown_or_missing_fields() -> None:
    # DATA-only empty state exercises the codec, not native restoration/adoption.
    state = ReconLocalState(book=RiskBook.LIVE, venue_id=VenueId.BINANCE)
    encoded = encode_local_state(state)
    assert decode_local_state(encoded) == state
    document = loads_strict(encoded)
    assert isinstance(document, dict)
    extra = dict(document, approval=True)
    with pytest.raises(RepositoryConflictError, match="RECON_LOCAL_FIELDS_OR_COERCION_CHANGED"):
        decode_local_state(canonical_bytes(extra))
    missing = dict(document)
    del missing["live_authorized"]
    with pytest.raises(RepositoryConflictError, match="RECON_LOCAL_FIELDS_OR_COERCION_CHANGED"):
        decode_local_state(canonical_bytes(missing))


def test_complete_checkpoint_persists_exact_native_order_data_without_financial_effect(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        inventory = repository.inventory(
            current.record.scope.book,
            current.record.scope.venue_id,
            current.risk.durable.repository._digest,
        )
        state = ReconLocalState(
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
            orders=inventory.orders,
        )
        financial = current.risk.durable.repository.financial_snapshot()

        def persist(writer: WriterConnection) -> str:
            with writer.transaction():
                return repository._checkpoint_pending(writer, state, None)

        digest = runtime.core_writer.call(persist, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        reloaded = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        observed = runtime.core_writer.call(
            lambda writer: reloaded._checkpoint_read_pending(writer, state.book, state.venue_id),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert observed == state
        assert current.risk.durable.repository.financial_snapshot() == financial
        before = runtime.core_writer.call(lambda writer: AuditLog(writer, runtime.clock).verify())
        with pytest.raises(RepositoryConflictError, match="RECON_CHECKPOINT_PREDECESSOR_CHANGED"):
            runtime.core_writer.call(persist, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        after = runtime.core_writer.call(lambda writer: AuditLog(writer, runtime.clock).verify())
        assert after == before
        assert len(digest) == 64
