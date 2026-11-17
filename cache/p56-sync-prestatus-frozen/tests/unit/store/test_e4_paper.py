"""Actual paper mirror rows live only in the FULL paper file, with a separate chain."""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.admin.audit.audit import AuditContext
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import Repository, RepositoryError
from trader.store.repos.models import PaperOrderRow
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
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
