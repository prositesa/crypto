"""Account-position identity/version persistence over actual venue reads and Core Store."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.contract.venue.fixtures import order_request, world
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import BTC, Belief, Corrected
from tests.unit.store.test_order_machine import native_machine_risk
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.recon.recon import Recon, ReconKeys
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.primary_recovery import (
    account_position_evidence_ref,
    record_account_position,
    record_account_review_intake,
    recovered_account_positions,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import content_id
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
        evidence = writer_owner.call(
            lambda writer: account_position_evidence_ref(
                AuditLog(writer, risk.runtime.clock), (first.trade_ref,)
            )
        )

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
        assert (
            writer_owner.call(
                lambda writer: account_position_evidence_ref(
                    AuditLog(writer, risk.runtime.clock), (first.trade_ref,)
                )
            )
            == evidence
        )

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
        assert (
            writer_owner.call(
                lambda writer: account_position_evidence_ref(
                    AuditLog(writer, risk.runtime.clock), (first.trade_ref,)
                )
            )
            != evidence
        )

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
        with pytest.raises(
            PrimaryRecoveryError, match="RECOVERY_ACCOUNT_EVIDENCE_POSITION_UNAVAILABLE"
        ):
            writer_owner.call(
                lambda writer: account_position_evidence_ref(
                    AuditLog(writer, risk.runtime.clock), (first.trade_ref,)
                )
            )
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


def test_legacy_uncertainty_keeps_old_stop_and_version_on_replay(tmp_path: Path) -> None:
    """A valid old audit lifecycle keeps its old uncertainty semantics on replay."""
    venue, clock = world()
    entry = venue.handle(order_request(client_id="legacy-account-position"))
    assert entry.status == 200
    venue.fill(
        json.loads(entry.body)["orderId"],
        "0.01",
        "60000",
        commission="0.01",
        commission_asset="USDT",
    )
    scope = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
    reader = BinanceReconReads(scope, reader=OneWayGate(venue), clock=clock, listing=LISTING)
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={ContractVenue.USD_M: reader},
        clock=clock,
        corrected=Corrected(clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="legacy-account-boot",
    )
    report = asyncio.run(recon.full("LEGACY_REPLAY", boot=True, execute=False))
    assert report is not None
    directory = tmp_path / "legacy-core"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                initial = record_account_position(writer, risk.runtime.clock, report.read, BTC)
                assert initial is not None
                audit = AuditLog(writer, risk.runtime.clock)
                old_payload = next(
                    payload
                    for action, payload in audit.rows_with_prefix("execution.account-recovery.")
                    if action == "execution.account-recovery.position"
                )
                old_value = replace(initial, state_ver=1, stop_price=Decimal(59000))
                old_payload["position_json"] = (
                    TypeAdapter(RecoveredAccountPosition).dump_json(old_value).decode("ascii")
                )
                context = AuditContext(
                    "SYSTEM", "execution.oms.recover_account_position", scope.book
                )
                audit.append_pending("execution.account-recovery.position", old_payload, context)
                audit.append_pending(
                    "execution.account-recovery.uncertain",
                    {
                        "scope_json": TypeAdapter(VenueScope).dump_json(scope).decode("ascii"),
                        "trade_refs": [initial.trade_ref],
                        "receive_boot_id": report.read.boot_id,
                        "received_ns": old_payload["received_ns"],
                        "reason": "MODE_UNKNOWN",
                    },
                    context,
                )
                audit.append_pending("execution.account-recovery.position", old_payload, context)

        risk.runtime.core_writer.call(write)
        (restored,) = risk.runtime.core_writer.call(
            lambda writer: recovered_account_positions(AuditLog(writer, risk.runtime.clock))
        )
        assert restored.state_ver == 1
        assert restored.stop_price == Decimal(59000)



def test_review_store_cas_is_atomic_and_idempotent_under_concurrent_delivery(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    """Exercise only the Store CAS seam; no P9 delivery or order authority is claimed."""
    venue, clock = world()
    placed = venue.handle(order_request(client_id="cas-position-entry"))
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
        boot_id="account-cas-evidence",
        history_start_ms=clock.now_utc_ns() // 1_000_000 - 1000,
    )
    report = asyncio.run(recon.full("ACCOUNT_CAS", boot=True, execute=False))
    assert report is not None
    directory = tmp_path / "core"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        owner = risk.runtime.core_writer

        def seed(writer: WriterConnection) -> tuple[RecoveredAccountPosition, str]:
            with writer.transaction():
                position = record_account_position(writer, risk.runtime.clock, report.read, BTC)
                assert position is not None
                evidence = account_position_evidence_ref(
                    AuditLog(writer, risk.runtime.clock), (position.trade_ref,)
                )
                return position, evidence

        position, evidence = owner.call(seed)
        request_hash, result_hash = "1" * 64, "2" * 64
        delivery = content_id(
            "rvd_", {"request_record_hash": request_hash, "result_record_hash": result_hash}
        )
        deadline = risk.runtime.clock.now_utc_ns() + 10_000_000_000

        def effect(writer: WriterConnection) -> None:
            AuditLog(writer, risk.runtime.clock).append_pending(
                "test.account-review-effect.applied",
                {"delivery": delivery},
                AuditContext("SYSTEM", "test.review", RiskBook.LIVE),
            )

        def deliver(writer: WriterConnection) -> str:
            with writer.transaction():
                return record_account_review_intake(
                    writer,
                    risk.runtime.clock,
                    delivery_ref=delivery,
                    request_id="request-one",
                    request_record_hash=request_hash,
                    dispatch_record_hash="3" * 64,
                    invocation_record_hash="4" * 64,
                    result_record_hash=result_hash,
                    evidence_ref=evidence,
                    deadline_utc_ns=deadline,
                    versions=((position.trade_ref, position.state_ver),),
                    apply_pending=effect,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = tuple(pool.map(lambda _index: owner.call(deliver), range(2)))
        assert sorted(results) == ["APPLIED", "DUPLICATE"]
        effects = owner.call(
            lambda writer: AuditLog(writer, risk.runtime.clock).rows_with_prefix(
                "test.account-review-effect."
            )
        )
        assert len(effects) == 1

        def changed_delivery(writer: WriterConnection) -> str:
            with writer.transaction():
                return record_account_review_intake(
                    writer,
                    risk.runtime.clock,
                    delivery_ref=delivery,
                    request_id="request-one",
                    request_record_hash=request_hash,
                    dispatch_record_hash="3" * 64,
                    invocation_record_hash="4" * 64,
                    result_record_hash=result_hash,
                    evidence_ref="evd_different",
                    deadline_utc_ns=deadline,
                    versions=((position.trade_ref, position.state_ver),),
                    apply_pending=None,
                )

        with pytest.raises(PrimaryRecoveryError, match="RECOVERY_REVIEW_DELIVERY_CHANGED"):
            owner.call(changed_delivery)

        def checked_case(suffix: str, version: int, evidence_ref: str, until: int) -> str:
            result = suffix * 64
            reference = content_id(
                "rvd_", {"request_record_hash": request_hash, "result_record_hash": result}
            )

            def never_apply(_writer: WriterConnection) -> None:
                raise AssertionError("stale or expired intake must not apply")

            def operation(writer: WriterConnection) -> str:
                with writer.transaction():
                    return record_account_review_intake(
                        writer,
                        risk.runtime.clock,
                        delivery_ref=reference,
                        request_id="request-one",
                        request_record_hash=request_hash,
                        dispatch_record_hash="3" * 64,
                        invocation_record_hash="4" * 64,
                        result_record_hash=result,
                        evidence_ref=evidence_ref,
                        deadline_utc_ns=until,
                        versions=((position.trade_ref, version),),
                        apply_pending=never_apply,
                    )

            return owner.call(operation)

        assert checked_case("5", position.state_ver + 1, evidence, deadline) == "STALE"
        assert checked_case("6", position.state_ver, "evd_wrong", deadline) == "STALE"
        stamp_before = risk.runtime.clock.now_utc_ns()
        assert checked_case("7", position.state_ver, evidence, stamp_before) == "EXPIRED"

        late_result = "8" * 64
        late_ref = content_id(
            "rvd_", {"request_record_hash": request_hash, "result_record_hash": late_result}
        )
        late_deadline = stamp_before + 1_000_000_000

        def late_effect(writer: WriterConnection) -> None:
            AuditLog(writer, risk.runtime.clock).append_pending(
                "test.account-review-effect.late",
                {"delivery": late_ref},
                AuditContext("SYSTEM", "test.review", RiskBook.LIVE),
            )
            assert type(risk.runtime.clock) is ManualClock
            risk.runtime.clock.advance_ns(1_000_000_000)

        def late_delivery(writer: WriterConnection) -> str:
            with writer.transaction():
                return record_account_review_intake(
                    writer,
                    risk.runtime.clock,
                    delivery_ref=late_ref,
                    request_id="request-late",
                    request_record_hash=request_hash,
                    dispatch_record_hash="3" * 64,
                    invocation_record_hash="4" * 64,
                    result_record_hash=late_result,
                    evidence_ref=evidence,
                    deadline_utc_ns=late_deadline,
                    versions=((position.trade_ref, position.state_ver),),
                    apply_pending=late_effect,
                )

        with pytest.raises(TimeoutError, match="RECOVERY_REVIEW_INTAKE_DEADLINE_EXPIRED"):
            owner.call(late_delivery)
        after_late = owner.call(
            lambda writer: AuditLog(writer, risk.runtime.clock).rows_with_prefix(
                "test.account-review-effect."
            )
        )
        assert after_late == effects
        assert owner.call(late_delivery) == "EXPIRED"
        stamp, wait_ms = risk.runtime.clock.now_utc_ns(), risk.runtime.journal_timeout_ms

    reopened = ExecutionStoreRuntime(ManualClock(stamp), journal_timeout_ms=wait_ms)
    try:
        reopened.open_writer(core_database_settings(directory), wait_for_dead_holder=True)

        def replay(writer: WriterConnection) -> str:
            with writer.transaction():
                return record_account_review_intake(
                    writer,
                    reopened.clock,
                    delivery_ref=delivery,
                    request_id="request-one",
                    request_record_hash=request_hash,
                    dispatch_record_hash="3" * 64,
                    invocation_record_hash="4" * 64,
                    result_record_hash=result_hash,
                    evidence_ref=evidence,
                    deadline_utc_ns=deadline,
                    versions=((position.trade_ref, position.state_ver),),
                    apply_pending=None,
                )

        assert reopened.core_writer.call(replay) == "DUPLICATE"
    finally:
        reopened.close()
