"""Actual paper mirror rows live only in the FULL paper file, with a separate chain."""

import asyncio
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.risk.test_paper_native_issuer import _paper_graph_data
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.admin.audit.audit import AuditContext
from trader.risk.native_paper import decode_paper_root, encode_paper_root
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import Repository, RepositoryError, outbox_pending
from trader.store.repos.models import PaperOrderRow
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent, PaperRiskRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperFinancialInputs,
    PaperFinancialPolicy,
    decode_financial,
    encode_financial,
)
from trader_domain.paper_ports import PaperTransition, encode_transition
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId


def order() -> PaperOrderRow:
    return PaperOrderRow(
        client_id="paper-client",
        intent_id="synthetic-paper-intent",
        kind="ORDER",
        side="BUY",
        qty=Decimal(1),
        reduce_only=False,
        close_position=None,
        state="CREATED",
        pending_op="NONE",
        cum_qty=Decimal(0),
        origin="AI",
        purpose="PRIMARY",
        attempt=0,
        book=RiskBook.PAPER,
        venue_id=VenueId.BINANCE,
        venue=ContractVenue.USD_M,
        symbol="BTCUSDT",
        family=ContractFamily.CRYPTO_PERPETUAL,
        journal_source="DB",
        ts_utc_ns=1,
    )


def test_paper_rows_commit_only_to_paper_database(data_dir: Path, clock: ManualClock) -> None:
    owner = WriterThread(paper_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        repository = Repository(owner, AuditContext("SYSTEM", "paper.mirror", RiskBook.PAPER))
        assert repository.insert(order(), event_kind="ORDER_SUBMITTED") == order()
        assert repository.get(PaperOrderRow, "paper-client") == order()
        assert owner.call(
            lambda writer: writer.query("SELECT database_name,book FROM audit_log")
        ) == [("paper.db", "PAPER")]
        assert (
            owner.call(
                lambda writer: writer.query("SELECT name FROM sqlite_schema WHERE name='order'")
            )
            == []
        )
    finally:
        owner.close()


def test_paper_table_cannot_enter_core_even_with_native_paper_row(owner: WriterThread) -> None:
    repository = Repository(owner, AuditContext("SYSTEM", "paper.mirror", RiskBook.PAPER))
    with pytest.raises(RepositoryError, match="DATABASE_HOME"):
        repository.insert(order(), event_kind="ORDER_SUBMITTED")
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == [(0,)]


def test_uninstalled_paper_reader_does_not_ignore_actual_combined_risk_event(
    data_dir: Path,
) -> None:
    clock = SystemClock()
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        declared = native_source()
        cut = decode_financial(declared.cut_json.encode("ascii"))
        policy = PaperFinancialPolicy.model_validate_json(declared.policy_json, strict=True)
        repository = PaperRepository(
            owner, financial_policy=policy, financial_source=_DeclaredFinancialData(cut)
        )

        def append(writer: WriterConnection) -> None:
            context = AuditContext("SYSTEM", "public.test.uninstalled", RiskBook.PAPER)
            payload = {"public": "DATA_NOT_AN_INSTALLED_ISSUER"}
            with writer.transaction():
                audit = AuditLog(writer, clock).append_pending("PUBLIC_DATA", payload, context)
                outbox_pending(
                    writer, clock, context, PAPER_RISK_EVENT_KIND, payload, audit.sequence
                )

        owner.call(append, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        before = owner.call(lambda writer: AuditLog(writer, clock).verify())
        with pytest.raises(AuditIntegrityError, match="PAPER_NATIVE_RISK_OWNER_NOT_BOUND"):
            repository.financial_cut()
        assert owner.call(lambda writer: AuditLog(writer, clock).verify()) == before
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM event_outbox")) == [
            (1,)
        ]
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM paper_order")) == [(0,)]
    finally:
        owner.close()


def test_paper_risk_journal_requires_same_actual_writer_and_one_binding(data_dir: Path) -> None:
    clock = SystemClock()
    other = data_dir / "foreign"
    other.mkdir(mode=0o700)
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    foreign = None
    try:
        foreign = WriterThread(
            paper_database_settings(other, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
        )
        repository = PaperRepository(owner)
        with pytest.raises(RepositoryError, match="JOURNAL_OWNER_REQUIRED"):
            repository.bind_native_risk(PaperRiskRepository(foreign))
        journal = PaperRiskRepository(owner)
        repository.bind_native_risk(journal)
        assert repository.risk_publication() is None
        with pytest.raises(RepositoryError, match="JOURNAL_OWNER_REQUIRED"):
            repository.bind_native_risk(journal)
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == [(0,)]
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM event_outbox")) == [
            (0,)
        ]
    finally:
        try:
            if foreign is not None:
                foreign.close()
        finally:
            owner.close()


class _DeclaredFinancialData:
    """Public original GENESIS inputs only; no native Risk owner or approval."""

    def __init__(self, cut: PaperFinancialCut) -> None:
        self.cut = cut

    def capture(self, transition: PaperTransition) -> PaperFinancialInputs:
        if sha256(encode_transition(transition)).hexdigest() != self.cut.transition_sha256:
            raise ValueError("PUBLIC_ORIGINAL_GENESIS_CHANGED")
        return self.cut.inputs


def test_native_risk_source_is_actual_same_writer_data_and_rollback_cannot_publish(  # noqa: PLR0915 -- One original FULL commit/rollback/startup snapshot provenance schedule.
    data_dir: Path,
) -> None:
    declared = native_source()
    cut = decode_financial(declared.cut_json.encode("ascii"))
    policy = PaperFinancialPolicy.model_validate_json(declared.policy_json, strict=True)
    state = cut.states[0]
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-NATIVE-PAPER-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=cut.inputs.utc_ns,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    assert sha256(encode_transition(transition)).hexdigest() == cut.transition_sha256
    clock = SystemClock()
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        repository = PaperRepository(
            owner, financial_policy=policy, financial_source=_DeclaredFinancialData(cut)
        )
        asyncio.run(repository.commit(transition))
        journal = PaperRiskRepository(owner)
        repository.bind_native_risk(journal)
        root = encode_paper_root(_paper_graph_data())

        def append(writer: WriterConnection, *, rollback: bool) -> None:
            event_id, sequence = writer.query(
                "SELECT event_id,audit_seq FROM event_outbox WHERE kind=?", (FINANCIAL_EVENT_KIND,)
            )[0]
            assert type(event_id) is str
            assert type(sequence) is int
            event = PaperRiskEvent(
                format="trader.paper-risk-publication.v2",
                operation="GENESIS",
                parent_publication_id=None,
                policy_sha256=cut.policy_sha256,
                economic_event_id=event_id,
                economic_audit_sequence=sequence,
                economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
                risk_codec="ROOT",
                risk_json=root.decode("ascii"),
                risk_payload_sha256=sha256(root).hexdigest(),
                risk_audit_sequences=(),
                dispatch_previous_sha256=None,
                dispatch_json=None,
                effects={},
                order_previous_sha256=None,
                order_json=None,
                order_evidence_json=None,
                plan_origin_json=None,
            )
            with writer.transaction():
                journal.publish_pending(writer, event, cut)
                if rollback:
                    raise RuntimeError("PUBLIC_EXPECTED_ROLLBACK")

        before = owner.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        with pytest.raises(RuntimeError, match="PUBLIC_EXPECTED_ROLLBACK"):
            owner.call(
                lambda writer: append(writer, rollback=True),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        assert (
            owner.call(
                lambda writer: AuditLog(writer, clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == before
        )
        with pytest.raises(RepositoryError, match="RISK_GENESIS_MISSING"):
            repository.native_risk_source()
        owner.call(
            lambda writer: append(writer, rollback=False),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

        def cannot_export_pending(writer: WriterConnection) -> None:
            with (
                writer.transaction(),
                pytest.raises(RepositoryError, match="COMMITTED_SNAPSHOT_REQUIRED"),
            ):
                repository.native_risk_source()

        owner.call(cannot_export_pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

        async def loop_refuses_source() -> None:
            with pytest.raises(RepositoryError, match="SOURCE_WORKER_REQUIRED"):
                repository.native_risk_source()

        asyncio.run(loop_refuses_source())
        actual = repository.native_risk_source()
        restored_data = repository.restore_native_risk()
        assert restored_data.source == actual
        assert restored_data.risk_snapshot == root
        assert restored_data.risk_digest == sha256(root).hexdigest()
        assert repository.restore_native_risk() == restored_data
        assert actual.economic_source.cut_json == declared.cut_json
        assert actual.economic_source.policy_json == declared.policy_json
        assert actual.risk_revision == 0
        assert actual.risk_audit_head == _paper_graph_data().head
        assert actual.reservation_ledger.items == ()
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM paper_order"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(0,)]
        assert clock.now_utc_ns() != cut.inputs.utc_ns
    finally:
        owner.close()


def test_native_paper_genesis_is_one_real_full_event_without_revaluing_original_financial_cut(
    data_dir: Path,
) -> None:
    declared = native_source()
    cut = decode_financial(declared.cut_json.encode("ascii"))
    policy = PaperFinancialPolicy.model_validate_json(declared.policy_json, strict=True)
    state = cut.states[0]
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-NATIVE-PAPER-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=cut.inputs.utc_ns,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    assert sha256(encode_transition(transition)).hexdigest() == cut.transition_sha256
    clock = SystemClock()
    owner = WriterThread(
        paper_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        repository = PaperRepository(
            owner, financial_policy=policy, financial_source=_DeclaredFinancialData(cut)
        )
        asyncio.run(repository.commit(transition))
        before_cut = repository.financial_cut()
        before_audit = owner.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        source = repository.initialize_native_risk()
        after_audit = owner.call(
            lambda writer: AuditLog(writer, clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert after_audit.sequence == before_audit.sequence + 1
        assert source.economic_source == declared
        assert repository.financial_cut() == before_cut
        assert repository.initialize_native_risk() == source
        assert (
            owner.call(
                lambda writer: AuditLog(writer, clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == after_audit
        )
        restored = repository.restore_native_risk()
        assert restored.source == source
        native = decode_paper_root(restored.risk_snapshot)
        assert all(
            row.durable and row.status is StateStatus.UNRESTORED
            for row in native.financial.books[0].states
        )
        assert all(
            row.last_observed_ns == cut.inputs.utc_ns for row in native.financial.books[0].states
        )
        assert native.financial.records == ()
        assert native.financial.receipts == ()
        assert owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM paper_order"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(0,)]
        assert owner.call(
            lambda writer: writer.query("SELECT kind,COUNT(*) FROM event_outbox GROUP BY kind"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(FINANCIAL_EVENT_KIND, 1), (PAPER_RISK_EVENT_KIND, 1), ("PAPER_TRANSITION_V1", 1)]
        assert clock.now_utc_ns() != cut.inputs.utc_ns
    finally:
        owner.close()


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert FINANCIAL_EVENT_KIND == "PAPER_FINANCIAL_V1"
    assert PAPER_RISK_EVENT_KIND == "PAPER_RISK_PUBLICATION_V2"
