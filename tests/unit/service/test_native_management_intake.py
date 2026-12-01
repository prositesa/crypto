"""Management intake on the original native retained worker and FULL Writer."""

import asyncio
import hashlib
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.management_builders import management_pack, management_request
from tests.unit.service.test_native_operating_composition import _actual_case
from tests.unit.store.test_order_machine import SETTLE_NS
from trader.agent.brain.management import ManagementReviewDelivery
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.order_machine import OrderMachineRepository
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import content_id
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


def _delivery() -> ManagementReviewDelivery:
    pack = management_pack()
    request = management_request(pack)
    digest = hashlib.sha256(b"public management intake test").hexdigest()
    return ManagementReviewDelivery(
        delivery_ref=content_id("rvd_", {"test": "original delivery"}),
        scope=request.scope,
        request_id=request.request_id,
        request_record_hash=digest,
        dispatch_record_hash=digest,
        invocation_record_hash=digest,
        result_record_hash=digest,
        pack_document=pack.document,
        answer=None,
        refusal_reason=BrainReason.TIMEOUT,
    )


def test_original_intake_runs_on_actual_full_writer(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id="test-boot",
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        owner = NativeLocalStateSource(
            case.store, case.bundle.financial, machine, book=RiskBook.LIVE, venue_id=VenueId.BINANCE
        )
        delivery = _delivery()

        def operation(writer: WriterConnection) -> str:
            with writer.transaction():
                AuditLog(writer, case.clock).append_pending(
                    "test.management-intake",
                    {"delivery": delivery.delivery_ref},
                    AuditContext("test", "management"),
                )
            return "NO_EFFECT"

        async def run() -> None:
            await owner.start(case.settings)
            try:
                assert (
                    await asyncio.wait_for(
                        owner.transact(delivery, operation), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    == "NO_EFFECT"
                )
            finally:
                await owner.quiesce()

        asyncio.run(run())
        rows = case.store.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE action = ?", ("test.management-intake",)
            )
        )
        assert rows == [("test.management-intake",)]
