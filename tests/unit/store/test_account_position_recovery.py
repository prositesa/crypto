"""Account-position identity/version persistence over actual venue reads and Core Store."""

import asyncio
import json
from dataclasses import replace
from pathlib import Path

import pytest

from tests.contract.venue.fixtures import order_request, world
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import BTC, Belief, Corrected
from tests.unit.store.test_order_machine import native_machine_risk
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.recon.recon import Recon, ReconKeys
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.primary_recovery import record_account_position, recovered_account_positions
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.recon_model import ReadSet
from trader_domain.recovered_primary import PrimaryRecoveryError, RecoveredAccountPosition
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


def test_account_position_identity_version_flat_and_restart(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    """Exercise one exchange/Store lifecycle and its independent reopened owner."""
    venue, clock = world()
    client = "account-position-entry"
    placed = venue.handle(order_request(client_id=client))
    assert placed.status == 200
    venue.fill(
        json.loads(placed.body)["orderId"],
        "0.01",
        "60000",
        commission="0.01",
        commission_asset="USDT",
    )
    reader = BinanceReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        reader=OneWayGate(venue),
        clock=clock,
        listing=LISTING,
    )
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={ContractVenue.USD_M: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="account-position-evidence",
        history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
    )
    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        writer_owner = risk.runtime.core_writer

        def read_venue() -> ReadSet:
            report = asyncio.run(recon.full("ACCOUNT_POSITION", boot=True, execute=False))
            assert report is not None
            return report.read

        def save(read: ReadSet) -> RecoveredAccountPosition | None:
            def write(writer: WriterConnection) -> RecoveredAccountPosition | None:
                with writer.transaction():
                    return record_account_position(writer, risk.runtime.clock, read, BTC)

            return writer_owner.call(write)

        first_read = read_venue()
        first = save(first_read)
        assert first is not None
        assert first.state_ver == 0
        assert first.stop_price is None
        assert save(first_read) == first

        packet = first_read.segments[0]
        history_missing = replace(
            first_read, segments=(replace(packet, fills=None, all_orders=None),)
        )
        assert save(history_missing) == first
        missing = replace(first_read, segments=(replace(packet, positions=None),))
        with pytest.raises(
            PrimaryRecoveryError, match="RECOVERY_COMPLETE_ORIGINAL_VENUE_READS_REQUIRED"
        ):
            save(missing)

        venue.set_prices("fapi", "BTCUSDT", mark="60100", contract="60100")
        clock.advance_ns(1_000_000)
        marked = save(read_venue())
        assert marked is not None
        assert marked.trade_ref == first.trade_ref
        assert marked.state_ver == first.state_ver
        assert marked.position.mark_price != first.position.mark_price

        partial = venue.handle(
            order_request(
                client_id="account-reduce-one", side="SELL", quantity="0.005", reduceOnly="true"
            )
        )
        assert partial.status == 200
        venue.fill(
            json.loads(partial.body)["orderId"],
            "0.005",
            "60000",
            commission="0.01",
            commission_asset="USDT",
        )
        reduced = save(read_venue())
        assert reduced is not None
        assert reduced.trade_ref == first.trade_ref
        assert reduced.state_ver == 1

        close = venue.handle(
            order_request(
                client_id="account-reduce-two", side="SELL", quantity="0.005", reduceOnly="true"
            )
        )
        assert close.status == 200
        venue.fill(
            json.loads(close.body)["orderId"],
            "0.005",
            "60000",
            commission="0.01",
            commission_asset="USDT",
        )
        flat_read = read_venue()

        def rollback(writer: WriterConnection) -> None:
            with writer.transaction():
                record_account_position(writer, risk.runtime.clock, flat_read, BTC)
                raise RuntimeError("DECLARED_ROLLBACK")

        with pytest.raises(RuntimeError, match="DECLARED_ROLLBACK"):
            writer_owner.call(rollback)
        active = writer_owner.call(
            lambda writer: recovered_account_positions(AuditLog(writer, risk.runtime.clock))
        )
        assert active == (reduced,)
        retired = save(flat_read)
        assert retired is not None
        assert retired.retired
        assert retired.trade_ref == first.trade_ref
        assert retired.state_ver == 2
        assert not writer_owner.call(
            lambda writer: recovered_account_positions(AuditLog(writer, risk.runtime.clock))
        )
        stamp, wait_ms = risk.runtime.clock.now_utc_ns(), risk.runtime.journal_timeout_ms

    reopened = ExecutionStoreRuntime(ManualClock(stamp), journal_timeout_ms=wait_ms)
    try:
        reopened.open_writer(core_database_settings(directory), wait_for_dead_holder=True)
        active = reopened.core_writer.call(
            lambda writer: recovered_account_positions(AuditLog(writer, reopened.clock))
        )
        assert not active
        next_entry = venue.handle(order_request(client_id="account-next-position"))
        assert next_entry.status == 200
        venue.fill(
            json.loads(next_entry.body)["orderId"],
            "0.01",
            "60000",
            commission="0.01",
            commission_asset="USDT",
        )
        next_read = read_venue()

        def open_next(writer: WriterConnection) -> RecoveredAccountPosition | None:
            with writer.transaction():
                return record_account_position(writer, reopened.clock, next_read, BTC)

        next_position = reopened.core_writer.call(open_next)
        assert next_position is not None
        assert next_position.trade_ref != first.trade_ref
        assert next_position.state_ver == 0
        assert next_position.stop_price is None
    finally:
        reopened.close()
