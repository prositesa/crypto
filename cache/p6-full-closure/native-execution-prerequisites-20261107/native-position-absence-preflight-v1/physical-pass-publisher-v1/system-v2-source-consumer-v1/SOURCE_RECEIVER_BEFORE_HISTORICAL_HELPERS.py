"""Actual original Engine/SYSTEM inventory; no invented Source FULL authority.

The positive below reaches the native census through the original V2 issuer.
It does not install a Cover, issue a Source context or close a trade. A complete
Source SYSTEM/FULL positive and its physical cancellation controls remain open.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_system_startup_recovery import (
    _native_system_actors,
    _real_clock_risk,
    _system_settings,
)
from tests.unit.store.test_system_order_snapshots import issued_system_actors, system_record
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal, system_orders_for
from trader.store.repos.recon_runtime import NativeReconRepository
from trader_domain.exec_journal import JournalConflictError
from trader_domain.exec_machine import OrderState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection


def test_actual_v2_system_order_is_in_the_original_owned_writer_census(tmp_path: Path) -> None:
    """Real Engine issuance and original TX1/TX2 precede the same-turn read."""
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with issued_system_actors(settings, risk) as (actors, record):
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = system_orders_for(journal)
                assert snapshots is not None
                journal.reserve(record)
                assert journal.claim_sent(record)
                repository = NativeReconRepository(
                    risk.runtime.intents,
                    snapshots.machine,
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                digest = risk.durable.repository._digest

                def physical(writer: WriterConnection) -> tuple[object, ...]:
                    assert writer is journal.owner._writer
                    assert journal.owner.audit_connection_is_owned(writer)
                    audit = AuditLog(writer, journal.clock)
                    audit.verify()
                    return (
                        audit.head(),
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM dispatch ORDER BY dk")),
                        tuple(writer.query("SELECT * FROM order_machine ORDER BY dk")),
                    )

                before = await asyncio.to_thread(
                    journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                census = await asyncio.to_thread(
                    repository._local_census_owned,
                    RiskBook.LIVE,
                    VenueId.BINANCE,
                    digest,
                    system_journal=journal,
                )
                assert census.inventory.machines == ()
                assert len(census.inventory.orders) == 1
                assert len(census.inventory.system_orders) == 1
                retained, order = census.inventory.system_orders[0]
                assert retained.body() == record.body()
                assert order is census.inventory.orders[0]
                assert order.state is OrderState.SENT
                assert order.client_id == record.client_id
                assert order.scope == record.scope
                assert order.key == record.instrument
                assert order.quantity == record.quantity
                assert census.inventory.audit == before[0]
                # Default None retains the old PRIMARY-only observation ABI.
                old = await asyncio.to_thread(
                    repository._local_census_owned, RiskBook.LIVE, VenueId.BINANCE, digest
                )
                assert old.inventory.orders == ()
                assert old.inventory.machines == ()
                assert old.inventory.system_orders == ()
                assert (
                    await asyncio.to_thread(
                        journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    == before
                )
                assert risk.durable.repository._digest == digest
                assert actors.owner._system_unobserved == {}

        asyncio.run(scenario())


def test_direct_system_data_without_original_snapshot_is_not_an_empty_census(
    tmp_path: Path,
) -> None:
    """A real legacy row is held; direct DATA never borrows the Engine issuer."""
    with _real_clock_risk(tmp_path / "risk") as risk:
        settings = _system_settings(tmp_path / "settings")

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as actors:
                journal = actors.engine._journal
                assert type(journal) is DbJournal
                snapshots = system_orders_for(journal)
                assert snapshots is not None
                record = system_record(actors.engine)
                await asyncio.to_thread(journal.reserve, record)
                repository = NativeReconRepository(
                    risk.runtime.intents,
                    snapshots.machine,
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                digest = risk.durable.repository._digest

                def physical(writer: WriterConnection) -> tuple[object, ...]:
                    assert writer is journal.owner._writer
                    assert journal.owner.audit_connection_is_owned(writer)
                    audit = AuditLog(writer, journal.clock)
                    audit.verify()
                    return (
                        audit.head(),
                        tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                        tuple(writer.query("SELECT * FROM dispatch ORDER BY dk")),
                    )

                before = await asyncio.to_thread(
                    journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                with pytest.raises(
                    JournalConflictError, match=r"^SYSTEM_ORDER_ORIGINAL_SNAPSHOT_MISSING$"
                ):
                    await asyncio.to_thread(
                        repository._local_census_owned,
                        RiskBook.LIVE,
                        VenueId.BINANCE,
                        digest,
                        system_journal=journal,
                    )
                assert (
                    await asyncio.to_thread(
                        journal.owner.call, physical, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    == before
                )
                assert risk.durable.repository._digest == digest

        asyncio.run(scenario())
