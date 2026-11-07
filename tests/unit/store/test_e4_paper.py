"""Actual paper mirror rows live only in the FULL paper file, with a separate chain."""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.admin.audit.audit import AuditContext
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import Repository, RepositoryError, outbox_pending
from trader.store.repos.models import PaperOrderRow
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.risk_intent import RiskBook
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
        repository = PaperRepository(owner)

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
