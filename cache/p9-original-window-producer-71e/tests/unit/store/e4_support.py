"""Small E4 Store fixtures; actual Store handles and deterministic clocks."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from trader.admin.audit.audit import AuditContext
from trader.store import core_database_settings
from trader.store.repos.base import Repository
from trader.store.repos.models import GuardJobRow
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


@pytest.fixture
def owner(data_dir: Path, clock: ManualClock) -> Iterator[WriterThread]:
    writer = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        yield writer
    finally:
        writer.close()


def job(identity: str = "guard-one", *, revision: int = 1, state: str = "PENDING") -> GuardJobRow:
    return GuardJobRow(
        job_id=identity,
        kind="COVERAGE",
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        venue=ContractVenue.USD_M,
        symbol="BTCUSDT",
        state=state,
        deadline_utc_ns=2_000_000_000,
        reason="synthetic uncovered position",
        revision=revision,
        ts_utc_ns=1_000_000_000,
    )


def repository(owner: WriterThread) -> Repository:
    return Repository(owner, AuditContext("SYSTEM", "test.e4", RiskBook.LIVE))
