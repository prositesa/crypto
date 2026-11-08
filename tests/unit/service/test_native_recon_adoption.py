"""Native Store observations for E13; fixture facts are not LIVE admission."""

from __future__ import annotations

import asyncio
import hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Event, get_ident
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_native_query_reconciliation as query_oms
from tests.unit.execution.test_engine import START_MONO
from tests.unit.execution.test_native_oms_outcome import NativeFillRig, partial
from tests.unit.execution.test_oms_fills import FillRig, event_copy, fill_evidence
from tests.unit.execution.test_order_table import native
from tests.unit.execution.test_ownership_supplier import _absence_codec_data
from tests.unit.recon import test_compare as query_cases
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_order_records import commit_created, compose_records
from tests.unit.store.test_order_machine import db_state, machine_rig, native_machine_risk
from trader.adapters.base.sbox_verbs import SboxGateReader
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.config.keys import (
    EXEC_INDETERMINATE_RECHECK_MS,
    EXEC_RETRY_REDUCE_ONLY_ATTEMPTS,
    EXEC_SETTLE_WINDOW_MS,
)
from trader.recon.recon import Recon, ReconKeys
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import Repository, RepositoryConflictError, outbox_pending
from trader.store.repos.models import PositionRow
from trader.store.repos.recon_runtime import (
    NativeProtectionImage,
    NativeQueryFillReception,
    NativeReconInventory,
    NativeReconRepository,
    _query_reception_digest,
    decode_local_state,
    encode_local_state,
)
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.recon_runtime import NativeLocalStateSource, NativeReconHeldError
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader.sys.venues.registry import RetainedAccountReader
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import Ownership
from trader_domain.exec_machine import EvidenceSource, OrderState, TradeAction, TradeCommandEvidence
from trader_domain.exec_publication import (
    PreparedReconPublication,
    ReconPublicationData,
    _issue_prepared_recon,
)
from trader_domain.recon_model import (
    AccountProjection,
    ReadSet,
    ReconLocalState,
    ReconPolicy,
    compare,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venue_models import VenueFill as NativeVenueFillData
from trader_domain.venue_models import VenueResult, VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path
    from typing import NoReturn

    from tests.unit.store.test_order_machine import MachineRig
    from trader.adapters.base.sbox_verbs import GateReadRequest
    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection


@pytest.mark.parametrize("invalid_deadline", [False, True])
def test_native_adjustment_refuses_untrusted_transition_before_any_writer_effect(
    tmp_path: Path, *, invalid_deadline: bool
) -> None:
    """A complete simulation trade cannot donate native adjustment authority."""
    from tests.unit.execution.e12_support import filled_rig  # noqa: PLC0415

    trade = filled_rig().binding.trade
    observed = trade.first_fill_mono_ns
    assert type(observed) is int
    action = TradeAction.ADJUST if invalid_deadline else TradeAction.UNCERTAIN
    evidence = TradeCommandEvidence(action, None, observed, None)
    with machine_rig(tmp_path) as current:
        owner = current.risk.runtime.intents
        repository = NativeReconRepository(
            owner, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        invoked: list[None] = []
        image = NativeProtectionImage(
            current.record.scope.book,
            current.record.scope.venue_id,
            trade.trade_id,
            current.record.key.intent_id,
            trade.entry_client_ids,
            trade.filled_quantity,
            b"{}",
            "untrusted-negative-data",
        )
        with pytest.raises(
            RepositoryConflictError, match="RECON_PROTECTION_ADJUSTMENT_BINDING_CHANGED"
        ):
            repository._protection_adjustment_owned(
                image,
                trade,
                evidence,
                trade,
                True if invalid_deadline else observed + 1,
                current.risk.durable.repository._digest,
                abort_check=lambda: invoked.append(None),
            )
        assert invoked == []
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_native_adjustment_reader_refuses_preparation_without_actual_previous_cover(
    tmp_path: Path,
) -> None:
    """An audit-valid DATA preparation is not an actual native protection lineage."""
    with machine_rig(tmp_path) as current:
        owner = current.risk.runtime.intents
        repository = NativeReconRepository(
            owner, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        financial = current.risk.durable.repository.financial_snapshot()
        payload = {
            "format": "trader.native-protection-adjustment.v1",
            "book": current.record.scope.book.value,
            "venue_id": current.record.scope.venue_id.value,
            "trade_id": "trd_untrusted",
            "intent_id": current.record.key.intent_id,
            "boot_id": "untrusted-negative-data",
            "financial_sha256": current.risk.durable.repository._digest,
            "before_image_sha256": "0" * 64,
            "before_json": "{}",
            "evidence_json": "{}",
            "moved_json": "{}",
            "deadline_ns": 1,
        }
        owner.owner.call(
            lambda writer: AuditLog(writer, current.risk.runtime.clock).append(
                "protection.native.adjustment",
                payload,
                AuditContext("SYSTEM", "test.untrusted.adjustment", current.record.scope.book),
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        before = db_state(current)
        with pytest.raises(RepositoryConflictError, match="RECON_ADJUSTMENT_PREFIX_CHANGED"):
            repository._protection_snapshots_owned(
                current.record.scope.book,
                current.record.scope.venue_id,
                current.risk.durable.repository._digest,
            )
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_actual_native_management_receipt_expires_only_for_new_preparation(
    tmp_path: Path,
) -> None:
    """Native decision custody over declared risk DATA, not a live held-position claim.

    The original evaluator and native FULL repository create the approval and
    context. No executable adjustment/venue write is issued by this helper
    freshness witness; full native desk/position custody is a separate scope.
    """
    from tests.unit.execution.test_reservations_handoff import HandoffSource  # noqa: PLC0415
    from tests.unit.risk.engine_support import management_case, on_book  # noqa: PLC0415
    from tests.unit.risk.test_engine_evaluate import RELEASE, World  # noqa: PLC0415
    from trader.risk.engine import RiskEngine  # noqa: PLC0415
    from trader.risk.inputs import RepositoryClock  # noqa: PLC0415
    from trader.store.repos.order_machine import OrderMachineRepository  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415

    with native_machine_risk(tmp_path) as current:
        case = on_book(management_case(), RiskBook.LIVE)
        world = World((case[0],), case[1], case[2], current.world.state, case[4], case[5], {})
        repository = current.durable.repository
        engine = RiskEngine(repository, HandoffSource(world, repository), release_sha256=RELEASE)
        answer = asyncio.run(engine.evaluate(case[0]))
        approval = answer.protection_approval
        assert approval is not None
        receipt = repository.protection_receipt(approval)
        assert receipt is not None
        assert receipt.context is not None
        assert receipt.answer.protection_approval == approval
        journal = current.runtime.journal
        machine = OrderMachineRepository(
            journal.owner,
            boot_id=read_boot_id(),
            timeout_ms=500,
            settle_window_ns=1_000_000_000,
        )
        current.durable._store.bind_order_machine(machine)
        journal.bind_order_machine(machine)
        source = NativeLocalStateSource(
            current.runtime,
            current.durable,
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        evidence = TradeCommandEvidence(
            TradeAction.ADJUST, None, current.runtime.clock.monotonic_ns(), approval
        )
        financial = repository.financial_snapshot()
        try:
            assert source._check_adjustment_decision(evidence) == receipt
            source._check_new_adjustment(evidence)
            clock = current.runtime.clock
            assert type(clock) is ManualClock
            corrected = RepositoryClock(repository).now_utc_ns()
            assert type(corrected) is int
            clock.advance_ns(approval.valid_until_utc_ns - corrected)
            assert RepositoryClock(repository).now_utc_ns() == approval.valid_until_utc_ns
            assert source._check_adjustment_decision(evidence) == receipt
            with pytest.raises(NativeReconHeldError, match="RECON_ADJUSTMENT_NEW_APPROVAL_STALE"):
                source._check_new_adjustment(evidence)
            assert repository.protection_receipt(approval) == receipt
            assert repository.financial_snapshot() == financial
        finally:
            source.close()


def test_native_source_refuses_derived_financial_absence_without_owned_checkpoint(
    tmp_path: Path,
) -> None:
    """Audit-valid declared projection DATA cannot mint a remote-flat observation."""
    with machine_rig(tmp_path) as current:
        runtime, financial = current.risk.runtime, current.risk.durable
        owner, clock = runtime.journal.owner, runtime.clock
        intents = runtime.intents
        source = NativeLocalStateSource(
            runtime,
            financial,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        data = _absence_codec_data()
        before = PositionRow.model_validate(
            {
                **vars(data.before),
                "book": current.record.scope.book,
                "ts_utc_ns": clock.now_utc_ns(),
            },
            strict=True,
        )
        rows = Repository(owner, AuditContext("SYSTEM", "absence.negative-data", before.book))
        rows.insert(before, event_kind=None)
        projection = PositionRow.model_validate(
            {**vars(data.projection), "book": before.book, "ts_utc_ns": clock.now_utc_ns()},
            strict=True,
        )

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                sequences = writer.query(
                    'SELECT audit_seq FROM "position" WHERE book=? AND venue_id=? '
                    "AND venue=? AND symbol=?",
                    (before.book.value, before.venue_id.value, before.venue.value, before.symbol),
                )
                assert len(sequences) == 1
                sequence = sequences[0][0]
                assert type(sequence) is int
                proof = replace(
                    data,
                    before=before,
                    projection=projection,
                    before_audit_sequence=sequence,
                    as_of_utc_ns=projection.ts_utc_ns,
                )
                reference = intents.position_absence_pending(writer, proof)
                AuditLog(writer, clock).append_pending(
                    "reconciliation.native.full_pass",
                    {
                        "format": "trader.native-reconciliation-publication.v1",
                        "native_pass_sha256": proof.native_pass_sha256,
                        "financial_before_sha256": proof.financial_before_sha256,
                        "financial_after_sha256": proof.financial_after_sha256,
                        "position_absence_effects": [reference],
                    },
                    rows.context,
                )

        owner.call(write)
        state_before = db_state(current)
        financial_before = financial.repository.financial_snapshot()
        try:
            with pytest.raises(
                NativeReconHeldError, match="RECON_DERIVED_ABSENCE_CHECKPOINT_REQUIRED"
            ):
                source.local_state()
            assert db_state(current) == state_before
            assert financial.repository.financial_snapshot() == financial_before
        finally:
            source.close()


def test_native_fill_capture_refuses_response_data_without_actual_bound_pass(
    tmp_path: Path,
) -> None:
    """A native Store and adapter-shaped response alone cannot mint a receipt."""
    from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass  # noqa: PLC0415
    from trader_domain.venue_models import VenueFill, VenueResult  # noqa: PLC0415

    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        settings = settings_at(tmp_path / "settings")
        recon, _account = _recon_binding_fixture(current, settings, source, _AbsentGateReaderData())
        reader = recon._reads[current.record.instrument.segment]
        response: VenueResult[tuple[VenueFill, ...]] = VenueResult(
            ClassifiedOutcome(OutcomeClass.ACCEPTED, "declared-response-data"), ()
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()

        async def scenario() -> None:
            with pytest.raises(
                NativeReconHeldError, match="RECON_NATIVE_FILL_RECEPTION_OWNER_REQUIRED"
            ):
                source.capture_fills(reader, response)
            assert source._jobs is None

        try:
            asyncio.run(scenario())
            assert db_state(current) == before
            assert current.risk.durable.repository.financial_snapshot() == financial
        finally:
            source.close()


@pytest.mark.parametrize("fault", ["none", "bool-time", "missing-scope"])
def test_native_report_preserves_query_time_and_restart_identity_without_adopting_data(
    tmp_path: Path, fault: str
) -> None:
    """Actual metadata transactions over explicit untrusted business DATA only."""
    from decimal import Decimal  # noqa: PLC0415

    from trader.store.repos.recon_runtime import NativeQueryFillReception  # noqa: PLC0415
    from trader.store.repos.reconciliation import ReconciliationRepository  # noqa: PLC0415
    from trader_domain.exchange_models import Side  # noqa: PLC0415
    from trader_domain.exec_ids import Ownership  # noqa: PLC0415
    from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass  # noqa: PLC0415
    from trader_domain.recon_model import CapturedRead, ReportIdentity, SegmentReads  # noqa: PLC0415
    from trader_domain.venue_models import VenueFill, VenueResult  # noqa: PLC0415

    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        owner = runtime.intents.owner
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        reports = ReconciliationRepository(owner)
        received = runtime.clock.monotonic_ns()
        event_time_ms = runtime.clock.now_utc_ns() // 1_000_000
        assert type(runtime.clock) is ManualClock
        runtime.clock.advance_ns(1_000_000_000)
        quantity = current.record.quantity
        assert type(quantity) is Decimal
        fill = VenueFill(
            scope=current.record.scope,
            key=current.record.instrument,
            trade_id="declared-query-data",
            order_id="declared-query-order",
            client_id=current.record.client_id,
            side=Side.BUY,
            quantity=quantity,
            price=Decimal(82760),
            commission=None,
            commission_asset=None,
            realized_pnl=None,
            event_time_ms=event_time_ms,
            ownership=Ownership.OWN,
        )
        packet = SegmentReads(
            scope=current.record.scope,
            fills=CapturedRead(
                current.record.scope,
                runtime.clock.monotonic_ns(),
                VenueResult(
                    ClassifiedOutcome(OutcomeClass.ACCEPTED, "declared-query-data"), (fill,)
                ),
                complete=True,
            ),
        )
        local = ReconLocalState(
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
            orders=(current.initial,),
        )
        read = ReadSet(
            book=local.book,
            venue_id=local.venue_id,
            boot_id=current.machine.boot_id,
            started_mono_ns=received,
            observed_mono_ns=runtime.clock.monotonic_ns(),
            as_of_utc_ns=runtime.clock.now_utc_ns(),
            full=True,
            sbox_sent_cids=frozenset(),
            segments=() if fault == "missing-scope" else (packet,),
        )
        verdicts = compare(local, read)
        reception = NativeQueryFillReception(
            current.record.scope,
            current.machine.boot_id,
            True if fault == "bool-time" else received,
            "1" * 64,
            (fill,),
        )
        identity = ReportIdentity("recon-same-boot-restart-data", "DATA", "FULL")
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        if fault != "none":
            with pytest.raises(
                RepositoryConflictError, match="RECON_NATIVE_QUERY_RECEPTION_CHANGED"
            ):
                repository._record_report_owned(
                    reports, identity, local, read, verdicts, (reception,)
                )
            assert db_state(current) == before
        else:
            first = repository._record_report_owned(
                reports, identity, local, read, verdicts, (reception,)
            )
            reloaded = NativeReconRepository(
                runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            second = reloaded._record_report_owned(
                ReconciliationRepository(owner), identity, local, read, verdicts, (reception,)
            )
            assert first != second
            assert first.startswith(identity.report_id + "-a")
            assert second.startswith(identity.report_id + "-a")
            rows = owner.call(
                lambda writer: tuple(
                    (action, body)
                    for action, body in AuditLog(writer, runtime.clock).rows_with_prefix(
                        "reconciliation.native."
                    )
                    if action == "reconciliation.native.query-fill"
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert len(rows) == 2
            assert all(body["received_mono_ns"] == received for _action, body in rows)
            assert all(body["received_mono_ns"] != read.observed_mono_ns for _action, body in rows)
            with pytest.raises(RepositoryConflictError, match="RECON_NATIVE_FILL_HISTORY_REQUIRED"):
                repository._fill_observation_owned(
                    current.record.key, current.risk.durable.repository._digest
                )
        assert current.risk.durable.repository.financial_snapshot() == financial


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


def test_native_local_source_reads_own_store_and_refuses_equal_reading_foreign_clock(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        state = source.local_state()
        assert state.orders == (current.initial,)
        assert state.live_authorized is False
        assert state.previous_reads == ()
        original = runtime.clock
        runtime.clock = ManualClock(original.now_utc_ns())
        try:
            with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_BINDING_CHANGED"):
                source.local_state()
        finally:
            runtime.clock = original
        assert db_state(current) == before
        source.close()
        with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_SOURCE_CLOSED"):
            source.local_state()
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_actual_financial_fill_is_not_reconstructed_as_an_empty_protected_trade(
    tmp_path: Path,
) -> None:
    # Native SQLite/OMS/financial operations; exchange payload remains test DATA.
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        assert runtime.journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        accepted = current.oms.acknowledge(
            current.record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        retained = current.risk.durable.repository.read(RiskBook.LIVE)
        assert retained is not None
        fill = FillRig(
            runtime, runtime.journal, current.oms, current.record, accepted.order, retained.ledger
        )
        publisher = NativeOmsPublication(current.oms, current.risk.durable)
        result = publisher.fill(
            current.record.key,
            accepted.order,
            partial(NativeFillRig(current.risk, fill, publisher)),
        )
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        inventory = repository.inventory(
            current.record.scope.book,
            current.record.scope.venue_id,
            current.risk.durable.repository._digest,
        )
        assert len(inventory.fills) == 1
        assert inventory.fills[0].qty == result.order.cumulative_quantity
        assert inventory.orders == (result.order,)
        before = db_state(current)
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        with pytest.raises(NativeReconHeldError, match="RECON_COMPLETE_EXECUTION_HISTORY_REQUIRED"):
            source.local_state()
        assert db_state(current) == before


def test_reconciliation_batch_is_closed_data_and_preparation_cannot_grant_adoption() -> None:
    """Pure DATA seal/codec control, not a real reader or Store publication proof."""
    local = ReconLocalState(book=RiskBook.LIVE, venue_id=VenueId.BINANCE)
    read = ReadSet(
        book=local.book,
        venue_id=local.venue_id,
        boot_id="DECLARED_DATA_ONLY",
        started_mono_ns=1,
        observed_mono_ns=2,
        as_of_utc_ns=3,
        full=False,
        segments=(),
        sbox_sent_cids=frozenset(),
    )
    policy = ReconPolicy()
    ledger = empty_ledger(local.book)
    data = ReconPublicationData(
        "a" * 64, local, read, policy, compare(local, read, policy), (), (), ledger, ledger, ()
    )
    assert data.verdicts.account_entry_hold
    with pytest.raises(ValueError, match="preparation issuer refused"):
        PreparedReconPublication(object(), data, seal=object())
    writer_data = object()
    prepared = _issue_prepared_recon(writer_data, data)
    assert prepared.data == data
    assert prepared.data is not data
    with pytest.raises(ValueError, match="owner or DATA changed"):
        prepared.check(object())
    adapter = TypeAdapter(ReconPublicationData)
    document = loads_strict(adapter.dump_json(data, warnings="error"))
    assert isinstance(document, dict)
    document["restored"] = True
    with pytest.raises(ValidationError):
        adapter.validate_json(canonical_bytes(document), strict=True)


def test_native_source_reaps_its_actual_job_after_public_job_reference_is_replaced(
    tmp_path: Path,
) -> None:
    """Real owned worker/Store; hostile field replacement is an explicit DATA seam."""
    config = settings_at(tmp_path / "settings-DATA")
    native_directory = tmp_path / "native"
    native_directory.mkdir(mode=0o700)
    with machine_rig(native_directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        entered, release = Event(), Event()

        def hold() -> str:
            entered.set()
            release.wait()
            return "DECLARED_RESOURCE_DATA"

        async def scenario() -> None:
            await source.start(config)
            actual = source._owned_jobs
            assert type(actual) is RetainedJob
            retiring: asyncio.Task[None] | None = None
            replaced = False
            try:
                actual.start(
                    hold,
                    deadline_ns=runtime.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                )
                assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                source._jobs = cast("RetainedJob[str | ReconLocalState]", object())
                replaced = True
                with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_JOB_OWNER_CHANGED"):
                    source.local_state()
                retiring = asyncio.create_task(source.quiesce())
                await asyncio.sleep(0)
                assert not retiring.done()
                assert not actual.physical_reaped
            finally:
                release.set()
                if retiring is None:
                    retiring = asyncio.create_task(source.quiesce())
                if replaced:
                    with pytest.raises(
                        NativeReconHeldError, match="RECON_NATIVE_JOB_OWNER_CHANGED"
                    ):
                        await retiring
                else:
                    await retiring

            def actually_reaped() -> bool:
                # Re-read the mutable resource after the awaited native join.
                return actual.physical_reaped

            assert actually_reaped()
            assert not actual.pending

        asyncio.run(scenario())
        assert db_state(current) == before
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_owned_inventory_keeps_the_actual_read_until_writer_completion(tmp_path: Path) -> None:
    """Native DB/worker, with an explicit 1ms read subject and a held real writer."""
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(runtime.intents, current.machine, timeout_ms=1)
        before = db_state(current)
        digest = current.risk.durable.repository._digest
        entered, release, admitted = Event(), Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            release.wait()

        def owned_read() -> NativeReconInventory:
            admitted.set()
            return repository._inventory_owned(
                current.record.scope.book, current.record.scope.venue_id, digest
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            blocker = pool.submit(runtime.core_writer.call, hold)
            read = None
            try:
                assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                with pytest.raises(TimeoutError):
                    repository.inventory(
                        current.record.scope.book, current.record.scope.venue_id, digest
                    )
                read = pool.submit(owned_read)
                assert admitted.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                with pytest.raises(TimeoutError):
                    read.result(timeout=0.01)  # Observer only; no native operation cancellation.
                assert not read.done()
                assert not release.is_set()
            finally:
                release.set()
                blocker.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                if read is not None:
                    inventory = read.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert read is not None
            assert inventory.orders == (current.initial,)
            assert inventory.ownership.publication.sha256 == digest
        assert db_state(current) == before
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_native_async_observation_leaves_service_loop_live_while_writer_is_held(
    tmp_path: Path,
) -> None:
    """Actual Store/owned worker; a held query is not a reconciled account receipt."""
    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        entered, release = Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)  # Failure containment only.

        async def scenario() -> None:
            await source.start(config)
            with ThreadPoolExecutor(max_workers=1) as pool:
                blocker = pool.submit(runtime.core_writer.call, hold)
                pending: asyncio.Task[ReconLocalState] | None = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    pending = asyncio.create_task(source.read_local_state())
                    await asyncio.sleep(0)
                    await asyncio.sleep(0)
                    assert not pending.done()
                    assert not release.is_set()
                finally:
                    release.set()
                    blocker.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    try:
                        if pending is not None:
                            observed = await pending
                    finally:
                        await source.quiesce()
                assert pending is not None
                assert observed.orders == (current.initial,)
                assert observed.book is current.record.scope.book
                assert observed.venue_id is current.record.scope.venue_id
                assert source._owned_jobs is not None
                assert source._owned_jobs.physical_reaped

        asyncio.run(scenario())
        assert db_state(current) == before
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_native_fill_observation_retains_original_receive_time_across_duplicate_and_later_clock(
    tmp_path: Path,
) -> None:
    """Real DB/OMS publication and journal; venue event is declared fixture DATA."""
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        assert runtime.journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        accepted = current.oms.acknowledge(
            current.record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        retained = current.risk.durable.repository.read(RiskBook.LIVE)
        assert retained is not None
        fill = FillRig(
            runtime, runtime.journal, current.oms, current.record, accepted.order, retained.ledger
        )
        publisher = NativeOmsPublication(current.oms, current.risk.durable)
        evidence = partial(NativeFillRig(current.risk, fill, publisher))
        transition = publisher.fill(current.record.key, accepted.order, evidence)
        assert not transition.duplicate
        assert isinstance(runtime.clock, ManualClock)
        runtime.clock.advance_ns(1_000_000_000)
        before = db_state(current)
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        observation = repository._fill_observation_owned(
            current.record.key, current.risk.durable.repository._digest
        )
        assert observation.order == transition.order
        assert observation.record.key == current.record.key
        assert observation.record.horizon_local_ns == current.record.horizon_local_ns
        assert observation.record.tx2_boot_id == current.record.tx2_boot_id
        assert observation.first_evidence == evidence
        assert observation.first_evidence is not evidence
        assert observation.first_evidence.observed_mono_ns != runtime.clock.monotonic_ns()
        assert len(observation.fills) == 1
        assert observation.fills[0].qty == transition.order.cumulative_quantity
        assert observation.fills[0].trade_ref is None  # Original NEW reservation stays None.
        assert db_state(current) == before
        duplicate = publisher.fill(current.record.key, accepted.order, evidence)
        assert duplicate.duplicate
        repeated = repository._fill_observation_owned(
            current.record.key, current.risk.durable.repository._digest
        )
        assert repeated == observation
        assert db_state(current) == before
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


@pytest.mark.parametrize("complete", [False, True])
def test_native_query_fill_reception_is_separate_from_order_time_and_association_is_once(  # noqa: PLR0915 -- One actual SQL reception/abort/restart trace.
    tmp_path: Path, *, complete: bool
) -> None:
    """Actual native SQL/OMS, explicitly synthetic reads, not an actual Source lease.

    The original Query SQL receiver commits actual fills and notes; this tests
    their downstream lineage, not account restoration or a protection dispatch.
    """
    with query_oms.query_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        quantity = current.record.quantity
        assert quantity is not None
        status = OrderStatus.FILLED if complete else OrderStatus.PARTIALLY_FILLED
        prepared, fills = query_oms.prepare(
            current, status, filled=quantity if complete else quantity / 2
        )
        receptions = prepared._receptions
        assert len(receptions) == 1
        receipt = receptions[0]
        repository._record_query_receptions_owned(
            current.record.scope.book, current.record.scope.venue_id, receptions
        )
        query_oms.commit(current, prepared)
        financial = current.risk.durable.repository.financial_snapshot()
        assert type(runtime.clock) is ManualClock
        runtime.clock.advance_ns(1_000_000_000)
        digest = current.risk.durable.repository._digest
        before = db_state(current)
        observation = repository._fill_observation_owned(current.record.key, digest)
        assert observation.first_evidence.source is EvidenceSource.QUERY
        assert observation.first_evidence.event is None
        assert observation.first_received_mono_ns == receipt.received_mono_ns
        assert observation.first_received_mono_ns < observation.first_evidence.observed_mono_ns
        assert observation.first_reception_boot_id == current.machine.boot_id
        assert observation.first_received_mono_ns < runtime.clock.monotonic_ns()
        assert {row.trade_id for row in observation.fills} == {row.trade_id for row in fills}
        assert db_state(current) == before
        events = runtime.outbox.read(after=0, limit=100)
        assert observation.association_event_id in {
            event.payload.get("query_event_id")
            for event in events
            if "query_event_id" in event.payload
        }
        state = current.risk.durable.repository.read(RiskBook.LIVE)
        assert state is not None
        rig = FillRig(
            runtime, runtime.journal, current.oms, current.record, observation.order, state.ledger
        )
        one = fills[0]
        duplicate_evidence = fill_evidence(
            rig,
            delta=one.quantity,
            trade_id=one.trade_id,
            observed=observation.first_evidence.observed_mono_ns,
        )
        assert duplicate_evidence.event is not None
        duplicate_evidence = replace(
            duplicate_evidence,
            event=event_copy(
                duplicate_evidence.event,
                last_price=one.price,
                commission=one.commission,
                commission_asset=one.commission_asset,
                realized_pnl=one.realized_pnl,
                order_trade_time_ms=one.event_time_ms,
            ),
        )
        assert (
            NativeOmsPublication(current.oms, current.risk.durable)
            .fill(current.record.key, observation.order, duplicate_evidence)
            .duplicate
        )
        assert repository._fill_observation_owned(current.record.key, digest) == observation
        assert db_state(current) == before
        actual_writer = runtime.core_writer

        def associations_pending(writer: WriterConnection) -> tuple[tuple[str, object], ...]:
            return tuple(
                AuditLog(writer, runtime.clock).rows_with_prefix("execution.native.trade.")
            )

        def associations() -> tuple[tuple[str, object], ...]:
            return tuple(
                actual_writer.call(
                    associations_pending,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )

        failure = RuntimeError("DECLARED_QUERY_ASSOCIATION_ABORT_DATA")
        assert associations() == ()

        def abort_after_actual_append() -> None:
            assert get_ident() == actual_writer._owner
            writer = actual_writer._writer
            assert writer is not None
            if associations_pending(writer):
                raise failure

        with pytest.raises(RuntimeError) as caught:
            repository._associate_trade_owned(
                current.record.key, digest, abort_check=abort_after_actual_append
            )
        assert caught.value is failure
        assert associations() == ()
        assert db_state(current) == before
        identity = repository._associate_trade_owned(
            current.record.key, digest, abort_check=lambda: None
        )
        rows = associations()
        assert len(rows) == 1
        assert isinstance(rows[0][1], dict)
        assert rows[0][1]["association_event_id"] == observation.association_event_id
        after = db_state(current)
        runtime.clock.advance_ns(1_000_000_000)
        restarted = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        assert restarted._fill_observation_owned(current.record.key, digest) == observation
        assert (
            restarted._associate_trade_owned(current.record.key, digest, abort_check=lambda: None)
            == identity
        )
        assert associations() == rows
        assert db_state(current) == after
        assert current.risk.durable.repository.financial_snapshot() == financial


@pytest.mark.parametrize(
    "damage",
    [
        "missing-original",
        "foreign-boot",
        "restamped",
        "digest",
        "effects",
        "cause",
        "missing-outbox",
        "two-outboxes",
    ],
)
def test_native_query_fill_causal_join_refuses_individually_audited_inconsistent_data(  # noqa: C901, PLR0915 -- Preserve one real media fault through exact trigger custody and both causal refusal boundaries.
    tmp_path: Path, damage: str
) -> None:
    """Break one causal edge, keeping the real native audit chain valid.

    This deliberately adversarial SQL writer is not a Source issuer. A complete
    looking audited fill/outbox cannot donate its own original reception.
    """
    import sqlite3  # noqa: PLC0415

    from trader.store.repos.base import load_row  # noqa: PLC0415
    from trader.store.repos.models import FillRow  # noqa: PLC0415

    with query_oms.query_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        quantity = current.record.quantity
        assert quantity is not None
        prepared, _fills = query_oms.prepare(
            current, OrderStatus.PARTIALLY_FILLED, filled=quantity / 2
        )
        if damage != "missing-original":
            repository._record_query_receptions_owned(
                current.record.scope.book, current.record.scope.venue_id, prepared._receptions
            )
        query_oms.commit(current, prepared)
        native_record = runtime.journal.record(current.record.key)
        assert native_record is not None
        assert native_record.key == current.record.key

        def corrupt_one_causal_edge(writer: WriterConnection) -> None:
            if damage == "missing-original":
                return
            with writer.transaction():
                audit = AuditLog(writer, runtime.clock)
                original = writer.query(
                    "SELECT audit_seq,trade_id FROM fill ORDER BY trade_id LIMIT 1"
                )
                assert len(original) == 1
                original_sequence, trade_id = original[0]
                assert type(original_sequence) is int
                assert type(trade_id) is str
                payload = audit.payload(original_sequence)
                reception = payload["reception"]
                assert isinstance(reception, dict)
                if damage == "foreign-boot":
                    reception["boot_id"] = "FOREIGN_DECLARED_BOOT_DATA"
                elif damage == "restamped":
                    reception["received_mono_ns"] = prepared.prepared.data.read.observed_mono_ns
                elif damage == "digest":
                    reception["result_sha256"] = "f" * 64
                elif damage == "effects":
                    payload["effects"] = []
                elif damage == "cause":
                    payload["query_event_id"] = "0" * 64
                context = AuditContext("SYSTEM", "test.causal-negative", current.record.scope.book)
                sequence = audit.append_pending(
                    "OMS_QUERY_FILL_RECORDED", payload, context
                ).sequence
                schema = writer.query(
                    "SELECT sql FROM sqlite_master WHERE type='trigger' AND name='fill_no_update'"
                )
                assert len(schema) == 1
                definition = schema[0][0]
                assert type(definition) is str
                with pytest.raises(sqlite3.IntegrityError, match="append-only row"):
                    writer.execute(
                        "UPDATE fill SET audit_seq=? WHERE trade_id=?", (sequence, trade_id)
                    )
                writer.execute("DROP TRIGGER fill_no_update")
                try:
                    result = writer.execute(
                        "UPDATE fill SET audit_seq=? WHERE trade_id=?", (sequence, trade_id)
                    )
                finally:
                    writer.execute(definition)
                assert result.rowcount == 1
                assert writer.query(
                    "SELECT sql FROM sqlite_master WHERE type='trigger' AND name='fill_no_update'"
                ) == [(definition,)]
                if damage != "missing-outbox":
                    outbox_pending(
                        writer, runtime.clock, context, "ORDER_PARTIAL_FILL", payload, sequence
                    )
                if damage == "two-outboxes":
                    outbox_pending(
                        writer, runtime.clock, context, "ORDER_FILLED", payload, sequence
                    )
                audit.verify()

        runtime.core_writer.call(
            corrupt_one_causal_edge, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        expected = {
            "missing-original": "RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED",
            "foreign-boot": "RECON_QUERY_FILL_FOREIGN_BOOT",
            "restamped": "RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED",
            "digest": "RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED",
            "effects": "RECON_QUERY_FILL_OUTBOX_CHANGED",
            "cause": "RECON_QUERY_FILL_EVENT_CHANGED",
            "missing-outbox": "RECON_QUERY_FILL_OUTBOX_CHANGED",
            "two-outboxes": "RECON_QUERY_FILL_OUTBOX_CHANGED",
        }[damage]
        with pytest.raises(RepositoryConflictError) as composed:
            repository._fill_observation_owned(
                current.record.key, current.risk.durable.repository._digest
            )
        # The real supplier may detect this media-fault audit-pointer before
        # the downstream primitive. That safe refusal is not its causal proof.
        allowed = {expected}
        if damage != "missing-original":
            allowed.add("OWNERSHIP_QUERY_FILL_CAUSE_CHANGED")
        assert str(composed.value) in allowed

        def original_primitive(writer: WriterConnection) -> None:
            assert get_ident() == runtime.core_writer._owner
            assert writer is runtime.core_writer._writer
            repository._check()
            with writer.transaction():
                keys = writer.query(
                    "SELECT venue_id,venue,symbol,trade_id FROM fill ORDER BY trade_id LIMIT 1"
                )
                assert len(keys) == 1
                physical = load_row(writer, FillRow, keys[0], runtime.clock)
                assert physical is not None
                with pytest.raises(RepositoryConflictError) as causal:
                    repository._query_fill_reception_pending(writer, native_record, physical)
                assert str(causal.value) == expected

        runtime.core_writer.call(original_primitive, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_original_source_early_reception_survives_discard_before_later_query_commit(  # noqa: PLR0915 -- One original Source capture/physical flush/retirement then actual SQL consumer trace.
    tmp_path: Path,
) -> None:
    """Original Source capture/flush and SQL consumer, with synthetic native read DATA.

    A bound real Source admits its original reception on its original task, then
    retires that observation without any financial publication. A later genuine
    OMS SQL transaction carries its own exact later reception. Neither metadata
    path grants an actual full Source pass, exchange read or LIVE permission.
    """
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with query_oms.query_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        gate = SboxGateReader(opener, runtime.clock)
        recon, account = _recon_binding_fixture(current, settings, source, gate)
        source.bind_recon(recon, account, settings=settings)
        repository = source._native
        quantity = current.record.quantity
        assert quantity is not None
        early_prepared, fills = query_oms.prepare(
            current, OrderStatus.PARTIALLY_FILLED, filled=quantity / 2
        )
        packet = early_prepared.prepared.data.read.segments[0]
        assert packet.fills is not None
        result = packet.fills.result
        financial = current.risk.durable.repository.financial_snapshot()

        async def scenario() -> int:
            await source.start(settings)
            task = asyncio.current_task()
            assert task is not None
            recon._pass_task = cast("asyncio.Task[object]", task)
            try:
                reader = next(iter(recon._reads.values()))
                receipt = source.capture_fills(reader, result)
                flush = source._reception_flush_task
                assert flush is not None
                await asyncio.shield(flush)
                assert receipt in source._reception_recorded
                assert source._reception_pending == []
                # This original observation is discarded. No capture_pass,
                # financial transaction or account adoption was performed.
                registered = tuple(item for item in source._reception_recorded if item is receipt)
                assert len(registered) == 1
                received = registered[0].received_mono_ns
                assert current.risk.durable.repository.financial_snapshot() == financial
                return received
            finally:
                recon._pass_task = None
                await source.quiesce()
                await opener.close()
                await profile.close()

        early_received = asyncio.run(scenario())
        # The actual native metadata outlives its Source observer/service.
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        later, _ = query_oms.prepare(
            current,
            OrderStatus.PARTIALLY_FILLED,
            filled=quantity / 2,
            existing_fills=fills,
        )
        later_receipt = later._receptions[0]
        assert early_received < later_receipt.received_mono_ns
        repository._record_query_receptions_owned(
            current.record.scope.book, current.record.scope.venue_id, later._receptions
        )
        query_oms.commit(current, later)
        digest = current.risk.durable.repository._digest
        before = db_state(current)
        observation = repository._fill_observation_owned(current.record.key, digest)
        assert observation.first_received_mono_ns == early_received
        assert observation.first_received_mono_ns < later_receipt.received_mono_ns
        assert observation.first_reception_boot_id == current.machine.boot_id
        assert observation.first_evidence == later.prepared.data.orders[0].evidence
        assert db_state(current) == before


def test_native_trade_association_rolls_back_on_owned_abort_and_reuses_durable_identity(
    tmp_path: Path,
) -> None:
    """Native SQL/audit identity bookkeeping, not approval or a restored account."""
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        assert runtime.journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        accepted = current.oms.acknowledge(
            current.record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        retained = current.risk.durable.repository.read(RiskBook.LIVE)
        assert retained is not None
        fill = FillRig(
            runtime, runtime.journal, current.oms, current.record, accepted.order, retained.ledger
        )
        publisher = NativeOmsPublication(current.oms, current.risk.durable)
        publisher.fill(
            current.record.key,
            accepted.order,
            partial(NativeFillRig(current.risk, fill, publisher)),
        )
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        digest = current.risk.durable.repository._digest
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        failure = RuntimeError("DECLARED_OWNED_ABORT_DATA")

        actual_writer = runtime.core_writer  # Capture the validated owner before its callback.

        def rows() -> tuple[tuple[str, object], ...]:
            return tuple(
                actual_writer.call(
                    lambda writer: AuditLog(writer, runtime.clock).rows_with_prefix(
                        "execution.native.trade."
                    )
                )
            )

        def abort_actual_uncommitted_append() -> None:
            # This sees the real uncommitted audit row in the actual owning writer.
            if rows():
                raise failure

        with pytest.raises(RuntimeError) as caught:
            repository._associate_trade_owned(
                current.record.key, digest, abort_check=abort_actual_uncommitted_append
            )
        assert caught.value is failure
        assert rows() == ()
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial
        identity = repository._associate_trade_owned(
            current.record.key,
            digest,
            abort_check=lambda: None,  # DATA restriction only; native lineage is mandatory.
        )
        assert identity == "trd_" + current.record.key.intent_id.removeprefix("ti_")
        assert len(rows()) == 1
        after = db_state(current)
        assert current.risk.durable.repository.financial_snapshot() == financial
        reader = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        repeated = reader._associate_trade_owned(
            current.record.key, digest, abort_check=lambda: None
        )
        assert repeated == identity
        assert len(rows()) == 1
        assert db_state(current) == after
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


class _NoCorrectedTimeData:
    def corrected_utc_ns(self) -> None:
        return None


class _AbsentGateReaderData:
    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> NoReturn:
        del request, deadline_ns
        raise AssertionError("UNOWNED_DATA_READER_MUST_NOT_EXECUTE")


def _recon_binding_fixture(
    current: MachineRig,
    settings: Settings,
    source: NativeLocalStateSource,
    gate: SboxGateReader | _AbsentGateReaderData,
) -> tuple[Recon, RetainedAccountReader]:
    keys = ReconKeys.from_settings(
        settings,
        settle_window_ms=settings.get(EXEC_SETTLE_WINDOW_MS),
        indeterminate_recheck_ms=settings.get(EXEC_INDETERMINATE_RECHECK_MS),
        reduce_only_attempts=settings.get(EXEC_RETRY_REDUCE_ONLY_ATTEMPTS),
    )
    account = RetainedAccountReader(
        venue=current.record.scope.venue_id,
        clock=current.risk.runtime.clock,
        max_age_ms=keys.account_max_age_ms,
    )
    reader = BinanceReconReads(
        current.record.scope,
        reader=gate,
        clock=current.risk.runtime.clock,
        listing={},
    )
    recon = Recon(
        book=current.record.scope.book,
        venue_id=current.record.scope.venue_id,
        reads={current.record.instrument.segment: reader},
        clock=current.risk.runtime.clock,
        corrected=_NoCorrectedTimeData(),
        local=source,
        keys=keys,
        boot_id=current.machine.boot_id,
        account=account,
        async_local=source,
    )
    return recon, account


def test_native_read_binding_rejects_adapter_shaped_data_and_keeps_failure_sticky(
    tmp_path: Path,
) -> None:
    """Actual Store with a declared DATA impostor; no read/peer/account success claimed."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        recon, account = _recon_binding_fixture(current, settings, source, _AbsentGateReaderData())
        with pytest.raises(NativeReconHeldError, match="NATIVE_KEYLESS_READER_REQUIRED"):
            source.bind_recon(recon, account, settings=settings)
        recon._reads.clear()  # A later field change cannot erase the failed binding.
        with pytest.raises(NativeReconHeldError, match="NATIVE_READ_UNCONFIRMED"):
            source.local_state()
        source.close()
        assert db_state(current) == before
        assert current.risk.runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [
            (1,)
        ]


def test_native_read_binding_refuses_equal_input_replacement_of_actual_profile_owner(
    tmp_path: Path,
) -> None:
    """Constructor/lifetime binding only; no socket open or privileged IMAGE/slot proof."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        gate = SboxGateReader(opener, runtime.clock)
        recon, account = _recon_binding_fixture(current, settings, source, gate)
        before = db_state(current)
        source.bind_recon(recon, account, settings=settings)
        foreign = NativeImageChannelProfile(settings, runtime.clock)
        opener._source = foreign
        try:
            with pytest.raises(NativeReconHeldError, match="NATIVE_READ_GRAPH_CHANGED"):
                source.local_state()
        finally:
            opener._source = profile
            source.close()

            async def retire() -> None:
                await opener.close()
                await profile.close()
                await foreign.close()

            asyncio.run(retire())
        assert db_state(current) == before
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


@pytest.mark.parametrize("complete", [False, True])
def test_actual_async_observed_stream_fill_commits_native_financial_state_once(
    tmp_path: Path, *, complete: bool
) -> None:
    """Actual native Engine/Store; declared stream DATA, no peer or LIVE signing authority."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = risk.runtime.clock
        assert type(clock) is ManualClock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:
            async with compose_records(settings, risk) as current:
                record = await commit_created(current)
                assert await asyncio.to_thread(risk.runtime.journal.claim_sent, record)
                sent = await asyncio.to_thread(current.records._machine.read, record.key)
                accepted = await current.owner.acknowledge(
                    record.key,
                    sent,
                    native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
                )
                state = risk.durable.repository.read(RiskBook.LIVE)
                assert state is not None
                native_owner = current.owner.native_composition()
                fill = FillRig(
                    risk.runtime,
                    risk.runtime.journal,
                    native_owner._oms,
                    record,
                    accepted.order,
                    state.ledger,
                )
                evidence = fill_evidence(
                    fill,
                    OrderStatus.FILLED if complete else OrderStatus.PARTIALLY_FILLED,
                    fill.order.quantity if complete else fill.order.quantity / 4,
                )
                before = risk.durable.repository.financial_snapshot()
                observed = await current.owner.observed(record, evidence)
                expected = OrderState.FILLED if complete else OrderState.PARTIALLY_FILLED
                assert observed is expected
                row = await asyncio.to_thread(current.records._machine.read, record.key)
                assert row.state is expected
                assert evidence.event is not None
                assert row.cumulative_quantity == evidence.event.cumulative_quantity
                after = risk.durable.repository.financial_snapshot()
                assert after != before
                assert await current.owner.observed(record, evidence) is expected
                assert risk.durable.repository.financial_snapshot() == after
                assert record.horizon_local_ns == fill.dispatch.horizon_local_ns
                assert row.sent_mono_ns == accepted.order.sent_mono_ns

        asyncio.run(run())


def test_native_read_binding_refuses_replaced_positions_operation_before_any_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real owner method substitution is refused; no network/read success is supplied."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        gate = SboxGateReader(opener, runtime.clock)
        recon, account = _recon_binding_fixture(current, settings, source, gate)
        source.bind_recon(recon, account, settings=settings)
        reader = next(iter(recon._reads.values()))
        before = db_state(current)
        try:
            with monkeypatch.context() as changed:
                changed.setattr(reader, "positions", reader.working_orders)
                with pytest.raises(NativeReconHeldError, match="NATIVE_READ_OPERATION_CHANGED"):
                    source.local_state()
            assert db_state(current) == before
        finally:
            source.close()

            async def retire() -> None:
                await opener.close()
                await profile.close()

            asyncio.run(retire())


@pytest.mark.parametrize("cancelled", [False, True])
def test_native_surviving_intents_read_is_owned_off_loop_until_writer_retires(  # noqa: PLR0915 -- Keep native worker and unconditional resource retirement in one witness.
    tmp_path: Path, *, cancelled: bool
) -> None:
    """Real held writer; cancellation cannot make its native N13 read disappear."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        expected = source.surviving_intents()
        assert expected
        before = db_state(current)
        entered, release = Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        with ThreadPoolExecutor(max_workers=1) as blocker_pool:
            blocker = blocker_pool.submit(runtime.core_writer.call, hold)
            assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

            async def run() -> None:
                await source.start(settings)
                task = asyncio.create_task(source.read_surviving_intents())
                try:
                    progress = []
                    for tick in range(5):
                        await asyncio.sleep(0)
                        progress.append(tick)
                    assert progress == list(range(5))
                    assert not task.done()
                    jobs = source._owned_jobs
                    assert jobs is not None
                    assert jobs.uncollected
                    if cancelled:
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                        assert jobs.uncollected
                        with pytest.raises(NativeReconHeldError, match="READ_UNCONFIRMED"):
                            source.local_state()
                        with pytest.raises(NativeReconHeldError, match="READ_UNCONFIRMED"):
                            source.surviving_intents()
                    release.set()
                    if not cancelled:
                        assert await task == expected
                finally:
                    release.set()
                    await asyncio.gather(task, return_exceptions=True)
                    if cancelled:
                        with pytest.raises(NativeReconHeldError, match="READ_UNCONFIRMED"):
                            await source.quiesce()
                    else:
                        await source.quiesce()
                assert source._owned_jobs is not None
                assert source._owned_jobs.physical_reaped
                assert not source._owned_jobs.pending

            try:
                asyncio.run(run())
            finally:
                release.set()
                blocker.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert db_state(current) == before
        assert runtime.core_writer.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


@pytest.mark.parametrize("foreign_client", [False, True])
def test_native_protection_refuses_donated_cover_without_committed_plan_origin(
    tmp_path: Path, *, foreign_client: bool
) -> None:
    """Actual Store refusal; the donated simulation cover is DATA, not restoration."""
    from dataclasses import replace  # noqa: PLC0415

    from tests.unit.execution.e12_support import filled_rig  # noqa: PLC0415
    from trader.execution.protection import Cover  # noqa: PLC0415

    simulated = filled_rig()
    donated = Cover(
        binding=simulated.binding,
        trade=simulated.binding.trade,
        fills=simulated.fills,
        deadline_mono_ns=simulated.binding.trade.protection_deadline_mono_ns,
    )
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        client = current.record.client_id
        assert type(client) is str
        if foreign_client:
            client = client[:-1] + ("0" if client[-1] != "0" else "1")
        trade = replace(
            donated.binding.trade,
            scope=current.initial.scope,
            entry_client_id=client,
            entry_client_ids=(client,),
        )
        cover = replace(
            donated,
            binding=replace(
                donated.binding,
                intent_id=current.record.key.intent_id,
                trade=trade,
                capabilities=donated.binding.capabilities.model_copy(
                    update={"scope": current.initial.scope}
                ),
            ),
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        error = (
            "RECON_PROTECTION_ORIGINAL_DISPATCH_REQUIRED"
            if foreign_client
            else "RECON_PROTECTION_COMMITTED_PLAN_REQUIRED"
        )
        try:
            with pytest.raises(NativeReconHeldError, match=error):
                source._check_original_protection_plan(cover)
            assert db_state(current) == before
            assert current.risk.durable.repository.financial_snapshot() == financial
        finally:
            source.close()


def test_native_inventory_captures_guard_jobs_in_all_owned_segments_without_effect(
    tmp_path: Path,
) -> None:
    """Actual Store census of untrusted job DATA, never a dispatch/healthy verdict."""
    from trader.store.audit_db import AuditContext  # noqa: PLC0415
    from trader.store.repos.base import Repository  # noqa: PLC0415
    from trader.store.repos.models import GuardJobRow  # noqa: PLC0415
    from trader_domain.contract_family import ContractVenue  # noqa: PLC0415

    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        owner = runtime.core_writer
        rows = Repository(owner, AuditContext("SYSTEM", "guard.fixture", RiskBook.LIVE))
        at = runtime.clock.now_utc_ns()
        jobs = tuple(
            GuardJobRow(
                job_id=identity,
                kind="PROTECT",
                book=RiskBook.LIVE,
                venue_id=venue,
                venue=segment,
                symbol=symbol,
                state=state,
                deadline_utc_ns=at + 1_000_000_000,
                reason="UNTRUSTED_FIXTURE_JOB",
                ts_utc_ns=at,
            )
            for identity, venue, segment, symbol, state in (
                ("job-usd", VenueId.BINANCE, ContractVenue.USD_M, "BTCUSDT", "UNKNOWN"),
                ("job-coin", VenueId.BINANCE, ContractVenue.COIN_M, "BTCUSD_PERP", "DONE"),
                ("job-foreign", VenueId.OKX, ContractVenue.OKX_SWAP, "BTC-USDT-SWAP", "UNKNOWN"),
            )
        )
        for job in jobs:
            assert rows.insert(job, event_kind=None) == job
        before = owner.call(lambda writer: AuditLog(writer, runtime.clock).head())
        financial = current.risk.durable.repository.financial_snapshot()
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        inventory = repository.inventory(
            RiskBook.LIVE, VenueId.BINANCE, current.risk.durable.repository._digest
        )
        assert inventory.guard_jobs == (jobs[1], jobs[0])
        assert {row.venue for row in inventory.guard_jobs} == {
            ContractVenue.USD_M,
            ContractVenue.COIN_M,
        }
        assert {row.state for row in inventory.guard_jobs} == {"UNKNOWN", "DONE"}
        assert rows.get(GuardJobRow, "job-foreign") == jobs[2]
        assert owner.call(lambda writer: AuditLog(writer, runtime.clock).head()) == before
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_native_owned_census_retains_actual_recovery_owner_without_effect(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:

        async def scenario() -> None:
            async with compose_records(settings, risk, evaluate=False) as current:
                repository = NativeReconRepository(
                    risk.runtime.intents,
                    current.records._machine,
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                financial = risk.durable.repository.financial_snapshot()
                writer = risk.runtime.core_writer
                before = writer.call(
                    lambda connection: AuditLog(connection, risk.runtime.clock).head(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                current.owner.enter_primary(current.engine)
                try:
                    current.records.begin_recovery(current.engine)
                    try:
                        with pytest.raises(
                            RepositoryConflictError, match="RECON_NATIVE_MACHINE_WORK_HELD"
                        ):
                            repository._local_census_owned(
                                RiskBook.LIVE, VenueId.BINANCE, risk.durable.repository._digest
                            )
                        assert current.records._recovery_task is asyncio.current_task()
                        assert risk.durable.repository.financial_snapshot() == financial
                    finally:
                        current.records.end_recovery(current.engine)
                finally:
                    current.owner.leave(current.engine)
                observed = repository._local_census_owned(
                    RiskBook.LIVE, VenueId.BINANCE, risk.durable.repository._digest
                )
                assert observed.inventory.orders == ()
                assert observed.checkpoint is None
                assert observed.covers == ()
                after = writer.call(
                    lambda connection: AuditLog(connection, risk.runtime.clock).head(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                assert after == before
                assert risk.durable.repository.financial_snapshot() == financial

        asyncio.run(scenario())


@pytest.mark.parametrize("operation_name", ["inventory", "_local_census_owned"])
def test_native_local_source_refuses_replaced_store_data_callback_before_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation_name: str
) -> None:
    """Declared DATA impostor cannot turn the actual Store into an empty-state callback."""
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        calls: list[str] = []

        def donated_data(*_args: object, **_kwargs: object) -> None:
            calls.append(operation_name)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(source._native, operation_name, donated_data)
                with pytest.raises(
                    NativeReconHeldError, match="RECON_NATIVE_REPOSITORY_OPERATION_CHANGED"
                ):
                    source.local_state()
                assert calls == []
                assert source._jobs is None
            actual = source.local_state()
            assert actual.orders == (current.initial,)
            assert not actual.live_authorized
            assert db_state(current) == before
            assert current.risk.durable.repository.financial_snapshot() == financial
        finally:
            source.close()


def test_native_local_source_constructor_keeps_loop_live_while_original_writer_is_held(
    tmp_path: Path,
) -> None:
    """Construction observes public native metadata; actual reads still own the Writer."""
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        writer = runtime.core_writer
        before = db_state(current)
        entered, release = Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        with ThreadPoolExecutor(max_workers=1) as blocker_pool:
            blocker = blocker_pool.submit(writer.call, hold)
            assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

            async def scenario() -> None:
                source: NativeLocalStateSource | None = None
                # The old synchronous Writer probe cannot run this callback
                # until its constructor returns; a native wait would freeze it.
                asyncio.get_running_loop().call_soon(release.set)
                try:
                    source = NativeLocalStateSource(
                        runtime,
                        current.risk.durable,
                        current.machine,
                        book=current.record.scope.book,
                        venue_id=current.record.scope.venue_id,
                    )
                    assert blocker.running()
                    assert not release.is_set()
                    assert source._writer is writer
                    assert source._jobs is None
                    await asyncio.sleep(0)
                    assert release.is_set()
                finally:
                    release.set()
                    if source is not None:
                        source.close()

            try:
                asyncio.run(scenario())
            finally:
                release.set()
                blocker.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert db_state(current) == before
        assert writer.call(lambda connection: connection.query("SELECT 1")) == [(1,)]


def test_native_local_source_refuses_donated_native_writer_callback_before_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative DATA mutation of a real owner cannot replace physical native Writer work."""
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        calls: list[None] = []

        def donated_data(*_args: object, **_kwargs: object) -> None:
            calls.append(None)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(source._writer, "call", donated_data)
                with pytest.raises(
                    NativeReconHeldError, match="RECON_NATIVE_REPOSITORY_OWNER_CHANGED"
                ):
                    source.local_state()
                assert calls == []
            assert source.local_state().orders == (current.initial,)
            assert db_state(current) == before
        finally:
            source.close()


def test_native_pass_capture_refuses_local_and_read_data_without_actual_owned_observation(
    tmp_path: Path,
) -> None:
    """An actual Store does not authorize a donated consistent pass or account."""
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        local = ReconLocalState(
            book=current.record.scope.book, venue_id=current.record.scope.venue_id
        )
        read = ReadSet(
            book=local.book,
            venue_id=local.venue_id,
            boot_id=current.machine.boot_id,
            started_mono_ns=current.risk.runtime.clock.monotonic_ns(),
            observed_mono_ns=current.risk.runtime.clock.monotonic_ns(),
            as_of_utc_ns=current.risk.runtime.clock.now_utc_ns(),
            full=True,
            sbox_sent_cids=frozenset(),
            segments=(),
        )
        financial = current.risk.durable.repository.financial_snapshot()

        async def scenario() -> None:
            with pytest.raises(NativeReconHeldError, match="RECON_ACTUAL_CAPTURED_PASS_REQUIRED"):
                source.capture_pass(local, local, read, compare(local, read), frozenset())
            assert source._captured_pass is None
            assert source._local_observation is None

        try:
            asyncio.run(scenario())
            assert current.risk.durable.repository.financial_snapshot() == financial
        finally:
            source.close()


@pytest.mark.parametrize("withdrawal", ["replace", "forget"])
def test_native_pass_retains_account_predecessor_before_remote_read_awaits(
    tmp_path: Path, withdrawal: str
) -> None:
    """Actual unavailable-account custody; no healthy account or read is donated."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime, scope = current.risk.runtime, current.record.scope
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=scope.book,
            venue_id=scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        gate = SboxGateReader(opener, runtime.clock)
        recon, account = _recon_binding_fixture(current, settings, source, gate)
        source.bind_recon(recon, account, settings=settings)
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()

        async def scenario() -> None:
            await source.start(settings)
            try:
                account.update(
                    scope.book,
                    scope.venue_id,
                    AccountProjection(None, ("UNAVAILABLE",)),
                    runtime.clock.monotonic_ns(),
                )
                local = await source.read_local_state()
                observed = source._local_observation
                assert observed is not None
                held = account._held[(scope.book, scope.venue_id)]
                assert observed.account is held
                assert account.account(scope.book, scope.venue_id) is None
                if withdrawal == "forget":
                    account.forget(scope.book, scope.venue_id)
                else:
                    account.update(
                        scope.book,
                        scope.venue_id,
                        AccountProjection(None, ("WITHDRAWN",)),
                        runtime.clock.monotonic_ns(),
                    )
                assert account._held.get((scope.book, scope.venue_id)) is not held
                # This incomplete DATA is never a positive native pass; the
                # genuine account withdrawal must refuse before receipt use.
                read = ReadSet(
                    book=scope.book,
                    venue_id=scope.venue_id,
                    boot_id=current.machine.boot_id,
                    started_mono_ns=runtime.clock.monotonic_ns(),
                    observed_mono_ns=runtime.clock.monotonic_ns(),
                    as_of_utc_ns=runtime.clock.now_utc_ns(),
                    full=True,
                    sbox_sent_cids=frozenset(),
                    segments=(),
                )
                with pytest.raises(
                    NativeReconHeldError, match="RECON_CAPTURED_ACCOUNT_PREDECESSOR_CHANGED"
                ):
                    source.capture_pass(local, local, read, compare(local, read), frozenset())
                assert source._captured_pass is None
                assert account.account(scope.book, scope.venue_id) is None
            finally:
                await source.quiesce()
                await opener.close()
                await profile.close()

        asyncio.run(scenario())
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_native_source_refuses_replaced_projection_preparation_before_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        invoked: list[None] = []

        def donated_preparation(*_args: object) -> None:
            invoked.append(None)

        try:
            with monkeypatch.context() as patch:
                patch.setattr(source, "_prepare_native_projection", donated_preparation)
                with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_BINDING_CHANGED"):
                    source.local_state()
            assert invoked == []
            assert source.local_state().orders == (current.initial,)
            assert db_state(current) == before
        finally:
            source.close()


def test_native_projection_capture_refuses_missing_actual_projection_without_conversion(
    tmp_path: Path,
) -> None:
    """Complete-looking DATA does not replace an actual bound projection owner."""
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        local = source.local_state()

        async def scenario() -> None:
            clock = current.risk.runtime.clock
            read = ReadSet(
                book=local.book,
                venue_id=local.venue_id,
                boot_id=current.machine.boot_id,
                started_mono_ns=clock.monotonic_ns(),
                observed_mono_ns=clock.monotonic_ns(),
                as_of_utc_ns=clock.now_utc_ns(),
                full=True,
                sbox_sent_cids=frozenset(),
                segments=(),
            )
            with pytest.raises(
                NativeReconHeldError, match="RECON_ACTUAL_NATIVE_PROJECTION_REQUIRED"
            ):
                source._prepare_native_projection(read, local, compare(local, read))
            assert source._captured_pass is None

        try:
            asyncio.run(scenario())
            assert db_state(current) == before
        finally:
            source.close()


@pytest.mark.parametrize("operation", ["capture", "snapshot"])
def test_native_guard_census_refuses_missing_consumed_owner_instead_of_empty_work(
    tmp_path: Path, operation: str
) -> None:
    """An actual observation-only Store is not an empty native Guard census."""
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        try:
            assert source.local_state().orders == (current.initial,)
            if operation == "capture":
                with pytest.raises(NativeReconHeldError, match="RECON_ACTUAL_GUARD_OWNER_REQUIRED"):
                    source._capture_guard_binding()
            else:
                with pytest.raises(
                    NativeReconHeldError, match="RECON_ACTUAL_GUARD_CENSUS_UNAVAILABLE"
                ):
                    source._guard_work()
            assert source._guard_binding is None
            assert source.local_state().orders == (current.initial,)
            assert db_state(current) == before
            assert current.risk.durable.repository.financial_snapshot() == financial
        finally:
            source.close()


@pytest.mark.parametrize("method", ["_capture_guard_binding", "_guard_work"])
def test_native_guard_census_rejects_replaced_owner_method_before_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    with machine_rig(tmp_path) as current:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        invoked: list[None] = []

        def donated_empty_census() -> tuple[()]:
            invoked.append(None)
            return ()

        try:
            with monkeypatch.context() as patch:
                patch.setattr(source, method, donated_empty_census)
                with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_BINDING_CHANGED"):
                    source.local_state()
            assert invoked == []
            assert source.local_state().orders == (current.initial,)
            assert db_state(current) == before
        finally:
            source.close()


def _early_query_reception_data(current: MachineRig) -> NativeQueryFillReception:
    """Explicit untrusted fill DATA; no successful read/pass/financial act is issued."""
    quantity = current.record.quantity
    assert type(quantity) is Decimal
    fill = NativeVenueFillData(
        scope=current.record.scope,
        key=current.record.instrument,
        trade_id="early-reception-DATA",
        order_id="early-reception-order-DATA",
        client_id=current.record.client_id,
        side=Side.BUY,
        quantity=quantity,
        price=Decimal(82760),
        commission=None,
        commission_asset=None,
        realized_pnl=None,
        event_time_ms=current.risk.runtime.clock.now_utc_ns() // 1_000_000,
        ownership=Ownership.OWN,
    )
    return NativeQueryFillReception(
        current.record.scope,
        current.machine.boot_id,
        current.risk.runtime.clock.monotonic_ns(),
        "1" * 64,
        (fill,),
    )


@pytest.mark.parametrize(
    "fault", ["none", "future-time", "foreign-boot", "bool-time", "foreign-book", "partial"]
)
def test_native_early_query_metadata_keeps_original_time_without_later_pass_authority(
    tmp_path: Path, fault: str
) -> None:
    """Native FULL metadata mechanics; DATA cannot create fills or an adopted account."""
    with machine_rig(tmp_path) as current:
        runtime, scope = current.risk.runtime, current.record.scope
        owner = runtime.intents.owner
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        reception = _early_query_reception_data(current)
        assert type(runtime.clock) is ManualClock
        runtime.clock.advance_ns(1_000_000_000)
        later_pass_start = runtime.clock.monotonic_ns()
        assert reception.received_mono_ns < later_pass_start
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        if fault == "future-time":
            reception = replace(reception, received_mono_ns=later_pass_start + 1)
        elif fault == "foreign-boot":
            reception = replace(reception, boot_id="foreign-boot-DATA")
        elif fault == "bool-time":
            reception = replace(reception, received_mono_ns=True)
        elif fault == "foreign-book":
            reception = replace(
                reception,
                scope=VenueScope(
                    book=RiskBook.PAPER, venue_id=scope.venue_id, segment=scope.segment
                ),
            )
        batch: tuple[NativeQueryFillReception, ...] = (reception,)
        if fault == "partial":
            batch = (reception, replace(reception, received_mono_ns=later_pass_start + 1))
        if fault != "none":
            with pytest.raises(
                RepositoryConflictError, match="RECON_NATIVE_QUERY_RECEPTION_CHANGED"
            ):
                repository._record_query_receptions_owned(scope.book, scope.venue_id, batch)
            assert db_state(current) == before
        else:
            digest = repository._record_query_receptions_owned(scope.book, scope.venue_id, batch)
            assert digest == _query_reception_digest(batch)
            rows = owner.call(
                lambda writer: tuple(
                    (action, body)
                    for action, body in AuditLog(writer, runtime.clock).rows_with_prefix(
                        "reconciliation.native."
                    )
                    if action == "reconciliation.native.query-fill"
                )
            )
            assert len(rows) == 1
            assert rows[0][1]["received_mono_ns"] == reception.received_mono_ns
            assert rows[0][1]["received_mono_ns"] != later_pass_start
            assert rows[0][1]["boot_id"] == current.machine.boot_id
            with pytest.raises(RepositoryConflictError, match="RECON_NATIVE_FILL_HISTORY_REQUIRED"):
                repository._fill_observation_owned(
                    current.record.key, current.risk.durable.repository._digest
                )
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_native_source_cancelled_quiesce_observer_does_not_claim_physical_close(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        writer = runtime.intents.owner
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        digest = current.risk.durable.repository._digest
        entered, release, reading = Event(), Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        def read() -> str:
            reading.set()
            source._native._inventory_owned(source._book, source._venue, digest)
            return "native-read-complete"

        async def scenario() -> None:
            await source.start(settings)
            jobs = source._owned_jobs
            assert type(jobs) is RetainedJob
            with ThreadPoolExecutor(max_workers=1) as pool:
                blocker = pool.submit(writer.call, hold)
                closing: asyncio.Task[None] | None = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    jobs.start(
                        read,
                        deadline_ns=runtime.clock.monotonic_ns()
                        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
                    )
                    assert await asyncio.to_thread(reading.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    closing = asyncio.create_task(source.quiesce())
                    await asyncio.sleep(0)
                    assert jobs._reaping is not None
                    assert not closing.done()
                    closing.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await closing
                    assert not jobs.physical_reaped
                    assert not source._closed
                    with pytest.raises(
                        NativeReconHeldError, match="RECON_NATIVE_SOURCE_REAP_REQUIRED"
                    ):
                        source.close()
                finally:
                    release.set()
                    await asyncio.to_thread(blocker.result, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    await source.quiesce()

                def actual_retirement() -> tuple[bool, bool, bool]:
                    # Re-read all mutable state after the physical await.
                    return jobs.physical_reaped, source._closed, jobs.pending

                assert actual_retirement() == (True, True, False)

        asyncio.run(scenario())
        assert db_state(current) == before
        assert writer.call(lambda handle: handle.query("SELECT 1")) == [(1,)]


def test_native_quiesce_waits_for_pass_retirement_not_supervisor_lifetime(  # noqa: PLR0915 -- Retain actual pass cancellation, independent supervisor and physical pool retirement together.
    tmp_path: Path,
) -> None:
    """Cancel an actual admitted pass while retaining its real supervising task."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        writer = runtime.intents.owner
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        recon, account = _recon_binding_fixture(
            current, settings, source, SboxGateReader(opener, runtime.clock)
        )
        source.bind_recon(recon, account, settings=settings)
        entered, release = Event(), Event()
        before = db_state(current)

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        async def scenario() -> None:
            await source.start(settings)
            pass_retired, supervisor_release = asyncio.Event(), asyncio.Event()

            async def supervisor() -> None:
                try:
                    await recon.full("OWNED_PASS_RETIREMENT_CONTROL", execute=False)
                except asyncio.CancelledError:
                    pass_retired.set()
                await supervisor_release.wait()

            with ThreadPoolExecutor(max_workers=1) as pool:
                blocker = pool.submit(writer.call, hold)
                task: asyncio.Task[None] | None = None
                closing: asyncio.Task[None] | None = None
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    task = asyncio.create_task(supervisor())
                    await asyncio.sleep(0)
                    assert recon._pass_task is task
                    assert source._pass_observer is task
                    retirement = source._pass_retirement
                    assert retirement is not None
                    assert not retirement.done()
                    closing = asyncio.create_task(source.quiesce())
                    await asyncio.sleep(0)
                    assert not closing.done()
                    task.cancel()
                    await asyncio.wait_for(pass_retired.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    assert retirement.done()
                    assert not task.done()
                    release.set()
                    await asyncio.to_thread(blocker.result, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    await closing
                    assert not task.done()
                    assert source._owned_jobs is not None
                    assert source._owned_jobs.physical_reaped
                    assert source._closed
                finally:
                    release.set()
                    await asyncio.to_thread(blocker.result, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    if task is not None:
                        if recon._pass_task is task:
                            task.cancel()
                        supervisor_release.set()
                        await task
                    await source.quiesce()
                    await opener.close()
                    await profile.close()

        asyncio.run(scenario())
        assert db_state(current) == before


@pytest.mark.parametrize("copied_observation", [False, True])
def test_native_query_evidence_data_binds_the_actual_read_and_audited_dispatch(
    tmp_path: Path, *, copied_observation: bool
) -> None:
    """Native SQL association plus declared QUERY DATA, never full-pass authority."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        recon, account = _recon_binding_fixture(
            current, settings, source, SboxGateReader(opener, runtime.clock)
        )
        source.bind_recon(recon, account, settings=settings)
        before = db_state(current)

        async def scenario() -> None:
            await source.start(settings)
            try:
                local = await source.read_local_state()
                assert local.orders == (current.initial,)
                observed = native(
                    current.initial, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000
                ).result
                assert type(observed) is VenueResult
                assert observed.snapshot is not None
                at = 20_000_000_000  # Explicit public QUERY DATA time, not native freshness.
                packet = query_cases.packet(
                    at,
                    current.record.scope,
                    orders=query_cases.capture((observed.snapshot,), current.record.scope, at),
                )
                read = query_cases.read(
                    at,
                    book=source._book,
                    venue_id=source._venue,
                    boot_id=source._boot_id,
                    full=False,
                    segments=(packet,),
                )
                verdicts = compare(local, read, recon._policy)
                physical = source._physical_local
                assert physical is not None
                if copied_observation:
                    with pytest.raises(
                        NativeReconHeldError, match="RECON_ACTUAL_QUERY_PASS_REQUIRED"
                    ):
                        source._query_orders(local, read, verdicts, replace(physical))
                else:
                    changes = source._query_orders(local, read, verdicts, physical)
                    assert len(changes) == 1
                    assert changes[0].key == current.record.key
                    assert changes[0].before == current.initial
                    assert changes[0].after == verdicts.order_updates[0]
                    assert changes[0].evidence.result is not None
                    assert changes[0].evidence.result.snapshot == observed.snapshot
                    assert source._captured_pass is None
                    assert account._held == {}
            finally:
                await source.quiesce()
                await opener.close()
                await profile.close()

        asyncio.run(scenario())
        assert db_state(current) == before


@pytest.mark.parametrize("abort", [False, True])
def test_native_full_marker_and_checkpoint_are_one_atomic_metadata_act(
    tmp_path: Path, *, abort: bool
) -> None:
    """Actual FULL primitive mechanics; DATA hashes grant no Source/adoption authority."""
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=runtime.journal_timeout_ms
        )
        state = ReconLocalState(
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
            orders=(current.initial,),
        )
        digest = current.risk.durable.repository._digest
        pass_digest = hashlib.sha256(encode_local_state(state)).hexdigest()
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        failure = RuntimeError("DECLARED_METADATA_ROLLBACK")

        def write(writer: WriterConnection) -> int:
            with writer.transaction():
                repository._checkpoint_pending(writer, state, None)
                sequence = repository._publication_marker_pending(
                    writer, state.book, pass_digest, digest, digest
                )
                if abort:
                    raise failure
            return sequence

        if abort:
            with pytest.raises(RuntimeError) as caught:
                runtime.intents.owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            assert caught.value is failure
            assert db_state(current) == before
        else:
            sequence = runtime.intents.owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
            payload = runtime.intents.owner.call(
                lambda writer: AuditLog(writer, runtime.clock).payload(sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert payload == {
                "format": "trader.native-reconciliation-publication.v1",
                "native_pass_sha256": pass_digest,
                "financial_before_sha256": digest,
                "financial_after_sha256": digest,
                "position_absence_effects": [],
            }
            # The original strict ownership/history reader accepts the exact
            # empty-reference marker; it is no proof of a remote flat account.
            inventory = repository.inventory(state.book, state.venue_id, digest)
            assert inventory.fills == ()
            assert (
                repository.checkpoint(state.book, state.venue_id, expected_audit=inventory.audit)
                == state
            )
        assert current.risk.durable.repository.financial_snapshot() == financial


def test_native_full_marker_refuses_without_its_own_active_transaction(tmp_path: Path) -> None:
    with machine_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=runtime.journal_timeout_ms
        )
        digest = current.risk.durable.repository._digest
        before = db_state(current)
        with pytest.raises(
            RepositoryConflictError, match="RECON_NATIVE_PUBLICATION_TRANSACTION_REQUIRED"
        ):
            runtime.intents.owner.call(
                lambda writer: repository._publication_marker_pending(
                    writer, current.record.scope.book, digest, digest, digest
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        assert db_state(current) == before


def test_native_financial_predecessor_distinguishes_clock_shell_from_real_full_winner(
    tmp_path: Path,
) -> None:
    """Actual SystemClock/Store; original state transition is declared financial DATA."""
    from tests.unit.risk.test_durable_metadata_frame import (  # noqa: PLC0415
        native_case,
        restored_data,
    )
    from trader.risk.memory_store import StateEventsCommitted  # noqa: PLC0415
    from trader.store.repos.order_machine import OrderMachineRepository  # noqa: PLC0415
    from trader.sys.power.boot import read_boot_id  # noqa: PLC0415

    with native_case(tmp_path) as current:
        repository = current.publication.repository
        machine = OrderMachineRepository(
            current.runtime.intents.owner,
            boot_id=read_boot_id(),
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            settle_window_ns=0,
        )
        current.publication._store.bind_order_machine(machine)
        current.runtime.journal.bind_order_machine(machine)
        source = NativeLocalStateSource(
            current.runtime,
            current.publication,
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        initial, digest = repository._capture_published()
        try:
            asyncio.run(repository.clock_source().probe_once())
            frame = source._financial_frame(initial, digest)
            assert frame is not initial
            assert frame.clock is not initial.clock
            before = source._owned_corrected_clock.now_utc_ns()
            actual = source.corrected_utc_ns()
            after = source._owned_corrected_clock.now_utc_ns()
            assert before is not None
            assert actual is not None
            assert after is not None
            assert before <= actual <= after
            repository.clock_source().invalidate()
            assert source._financial_frame(initial, digest).clock is not frame.clock
            assert source.corrected_utc_ns() is None
            assert repository.financial_digest() == digest
            assert isinstance(
                repository.commit_state_events(restored_data(current, current.publication)),
                StateEventsCommitted,
            )
            with pytest.raises(
                NativeReconHeldError, match="RECON_NATIVE_FINANCIAL_PREDECESSOR_CHANGED"
            ):
                source._financial_frame(initial, digest)
        finally:
            source.close()


@pytest.mark.parametrize("changed", ["equal-instance", "foreign-controller"])
def test_native_corrected_clock_refuses_replaced_owned_producer(
    tmp_path: Path, changed: str
) -> None:
    from trader.risk.inputs import RepositoryClock  # noqa: PLC0415

    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir(mode=0o700)
    second.mkdir(mode=0o700)
    with machine_rig(first) as current, machine_rig(second) as foreign:
        source = NativeLocalStateSource(
            current.risk.runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        before = db_state(current)
        original = source._corrected_clock
        controller = source._clock_source._repository
        try:
            if changed == "equal-instance":
                source._corrected_clock = RepositoryClock(current.risk.durable.repository)
            else:
                source._clock_source._repository = foreign.risk.durable.repository
            with pytest.raises(NativeReconHeldError, match="RECON_NATIVE_BINDING_CHANGED"):
                source.corrected_utc_ns()
        finally:
            source._corrected_clock = original
            source._clock_source._repository = controller
            source.close()
        assert db_state(current) == before


def test_native_corrected_timestamp_alone_cannot_issue_a_pass_clock_cut(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with machine_rig(directory) as current:
        runtime = current.risk.runtime
        source = NativeLocalStateSource(
            runtime,
            current.risk.durable,
            current.machine,
            book=current.record.scope.book,
            venue_id=current.record.scope.venue_id,
        )
        profile = NativeImageChannelProfile(settings, runtime.clock)
        opener = NativeReadOpener(runtime.clock, profile_source=profile, purpose="gate.read")
        recon, account = _recon_binding_fixture(
            current, settings, source, SboxGateReader(opener, runtime.clock)
        )
        source.bind_recon(recon, account, settings=settings)
        before = db_state(current)

        async def scenario() -> None:
            try:
                value = source.corrected_utc_ns()
                assert value is not None
                assert source._last_clock_sample is None
                with pytest.raises(
                    NativeReconHeldError, match="RECON_ORIGINAL_NATIVE_CLOCK_CUT_REQUIRED"
                ):
                    source.capture_clock_cut(value)
                assert source._captured_clock_cut is None
                assert account._held == {}
            finally:
                source.close()
                await opener.close()
                await profile.close()

        asyncio.run(scenario())
        assert db_state(current) == before


@pytest.mark.parametrize("damage", ["malformed-matching-earlier", "foreign-boot-earlier"])
def test_native_query_earlier_hostile_note_cannot_replace_current_effect_provenance(
    tmp_path: Path, damage: str
) -> None:
    """Original native recorder/OMS with synthetic reads, never a Source pass grant.

    An additional hostile audited note uses an earlier captured DATA point. It
    cannot donate a boot or bypass closed validation of every matching note.
    """
    with query_oms.query_rig(tmp_path) as current:
        runtime = current.risk.runtime
        repository = NativeReconRepository(
            runtime.intents, current.machine, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        quantity = current.record.quantity
        assert quantity is not None
        early, fills = query_oms.prepare(current, OrderStatus.PARTIALLY_FILLED, filled=quantity / 2)
        early_receipt = early._receptions[0]
        # Discard these earlier read DATA without recording or applying them.
        later, later_fills = query_oms.prepare(
            current, OrderStatus.PARTIALLY_FILLED, filled=quantity / 2, existing_fills=fills
        )
        current_receipt = later._receptions[0]
        assert later_fills == fills
        assert early_receipt.received_mono_ns < current_receipt.received_mono_ns
        repository._record_query_receptions_owned(
            current.record.scope.book, current.record.scope.venue_id, later._receptions
        )

        def hostile_note(writer: WriterConnection) -> None:
            with writer.transaction():
                rows = writer.query(
                    "SELECT seq FROM audit_log WHERE action=? ORDER BY seq LIMIT 1",
                    ("reconciliation.native.query-fill",),
                )
                assert len(rows) == 1
                sequence = rows[0][0]
                assert type(sequence) is int
                audit = AuditLog(writer, runtime.clock)
                original = audit.payload(sequence)
                expected_fill = canonical_bytes(
                    loads_strict(TypeAdapter(NativeVenueFillData).dump_json(early_receipt.fills[0]))
                ).decode("ascii")
                assert original["fill_json"] == expected_fill
                assert original["received_mono_ns"] == current_receipt.received_mono_ns
                body = dict(original)
                body["received_mono_ns"] = early_receipt.received_mono_ns
                body["result_sha256"] = early_receipt.result_sha256
                if damage == "malformed-matching-earlier":
                    body["unexpected"] = True
                else:
                    body["boot_id"] = "FOREIGN_DECLARED_EARLIER_BOOT_DATA"
                audit.append_pending(
                    "reconciliation.native.query-fill",
                    body,
                    AuditContext("SYSTEM", "test.hostile-earlier-data", current.record.scope.book),
                )

        runtime.core_writer.call(hostile_note, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        query_oms.commit(current, later)
        before = db_state(current)
        financial = current.risk.durable.repository.financial_snapshot()
        digest = current.risk.durable.repository._digest
        if damage == "malformed-matching-earlier":
            with pytest.raises(
                RepositoryConflictError, match=r"^RECON_QUERY_FILL_RECEPTION_CHANGED$"
            ):
                repository._fill_observation_owned(current.record.key, digest)
        else:
            observation = repository._fill_observation_owned(current.record.key, digest)
            assert observation.first_received_mono_ns == current_receipt.received_mono_ns
            assert observation.first_reception_boot_id == current.machine.boot_id
            assert observation.first_evidence == later.prepared.data.orders[0].evidence
            causes = {
                event.payload["query_event_id"]
                for event in runtime.outbox.read(after=0, limit=100)
                if "query_event_id" in event.payload
            }
            assert observation.association_event_id in causes
        assert db_state(current) == before
        assert current.risk.durable.repository.financial_snapshot() == financial
