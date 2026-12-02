"""Management intake on the original native retained worker and FULL Writer."""

import asyncio
import hashlib
import threading
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.management_builders import management_pack, management_request
from tests.unit.service.test_native_operating_composition import _actual_case
from tests.unit.store.test_order_machine import SETTLE_NS
from trader.agent.brain.management import ManagementReviewDelivery
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.primary_recovery import record_account_review_intake
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import content_id
from trader_domain.recovered_primary import PrimaryRecoveryError
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.sys.service.risk_wiring import DurableRiskPublication


def _delivery() -> ManagementReviewDelivery:
    pack = management_pack()
    request = management_request(pack)
    digest = hashlib.sha256(b"public management intake test").hexdigest()
    return ManagementReviewDelivery(
        delivery_ref=content_id(
            "rvd_", {"request_record_hash": digest, "result_record_hash": digest}
        ),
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
            case.store,
            cast("DurableRiskPublication", case.bundle.financial),
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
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


@pytest.mark.parametrize("expire_observation", [False, True])
def test_cancelled_original_collects_same_full_result_after_retirement(
    tmp_path: Path, expire_observation: bool
) -> None:
    with _actual_case(tmp_path) as case:
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id="test-boot",
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        owner = NativeLocalStateSource(
            case.store,
            cast("DurableRiskPublication", case.bundle.financial),
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        delivery = _delivery()
        entered, release = threading.Event(), threading.Event()
        calls: list[str] = []

        def operation(writer: WriterConnection) -> str:
            calls.append(delivery.delivery_ref)
            with writer.transaction():
                AuditLog(writer, case.clock).append_pending(
                    "test.retained-intake",
                    {"delivery": delivery.delivery_ref},
                    AuditContext("test", "management"),
                )
                entered.set()
                if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    raise TimeoutError("test release was not signalled")
            return "APPLIED"

        def forbidden(_writer: WriterConnection) -> str:
            raise AssertionError("a different callback ran for the original delivery")

        async def run() -> None:
            await owner.start(case.settings)
            observer = asyncio.create_task(owner.transact(delivery, operation))
            try:
                assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                other = replace(delivery, delivery_ref=content_id("rvd_", {"test": "another"}))
                changed = replace(delivery, result_record_hash="a" * 64)
                assert await owner.transact(other, forbidden) == "BUSY"
                assert await owner.transact(changed, forbidden) == "BUSY"
                if expire_observation:
                    capture = owner._management_intake
                    assert capture is not None
                    case.clock.advance_ns(capture.deadline_ns - case.clock.monotonic_ns() + 1)
                    with pytest.raises(TimeoutError):
                        await owner.transact(delivery, forbidden)
                retirement = asyncio.create_task(owner.quiesce())
                await asyncio.sleep(0)
                assert not retirement.done()
                release.set()
                await asyncio.wait_for(retirement, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert await owner.transact(delivery, forbidden) == "APPLIED"
            finally:
                release.set()
                if not owner._closed:
                    await owner.quiesce()

        asyncio.run(run())
        assert calls == [delivery.delivery_ref]
        rows = case.store.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE action = ?", ("test.retained-intake",)
            )
        )
        assert rows == [("test.retained-intake",)]


@pytest.mark.parametrize("result", ["APPLIED", "NO_EFFECT", "STALE", "EXPIRED", "DUPLICATE"])
def test_intake_preserves_each_actual_callback_disposition(tmp_path: Path, result: str) -> None:
    with _actual_case(tmp_path) as case:
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id="test-boot",
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        owner = NativeLocalStateSource(
            case.store,
            cast("DurableRiskPublication", case.bundle.financial),
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )

        def operation(writer: WriterConnection) -> str:
            with writer.transaction():
                AuditLog(writer, case.clock).append_pending(
                    "test.intake-disposition",
                    {"result": result},
                    AuditContext("test", "management"),
                )
            return result

        async def run() -> None:
            await owner.start(case.settings)
            try:
                assert await owner.transact(_delivery(), operation) == result
            finally:
                await owner.quiesce()

        asyncio.run(run())


def test_failed_full_intake_retains_original_error_and_rolls_back(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id="test-boot",
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        owner = NativeLocalStateSource(
            case.store,
            cast("DurableRiskPublication", case.bundle.financial),
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        delivery = _delivery()
        failure = ValueError("actual intake callback failed")
        calls: list[str] = []

        def operation(writer: WriterConnection) -> str:
            calls.append(delivery.delivery_ref)
            with writer.transaction():
                AuditLog(writer, case.clock).append_pending(
                    "test.intake-rollback", {}, AuditContext("test", "management")
                )
                raise failure

        async def run() -> None:
            await owner.start(case.settings)
            try:
                for _ in range(2):
                    with pytest.raises(ValueError, match="actual intake callback failed") as caught:
                        await owner.transact(delivery, operation)
                    assert caught.value is failure
                other = replace(delivery, delivery_ref=content_id("rvd_", {"test": "another"}))
                assert await owner.transact(other, operation) == "BUSY"
            finally:
                await owner.quiesce()

        asyncio.run(run())
        assert calls == [delivery.delivery_ref]
        rows = case.store.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE action = ?", ("test.intake-rollback",)
            )
        )
        assert not rows


def test_unavailable_after_full_rollback_allows_explicit_original_retry(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id="test-boot",
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        owner = NativeLocalStateSource(
            case.store,
            cast("DurableRiskPublication", case.bundle.financial),
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        delivery = _delivery()
        calls: list[str] = []

        class ActualUnavailableError(ValueError):
            pass

        def unavailable(writer: WriterConnection) -> str:
            calls.append("rollback")
            try:
                with writer.transaction():
                    AuditLog(writer, case.clock).append_pending(
                        "test.unavailable-intake", {}, AuditContext("test", "management")
                    )
                    raise ActualUnavailableError  # noqa: TRY301 -- Exercise actual FULL rollback.
            except ActualUnavailableError:
                return "UNAVAILABLE"

        def retry(writer: WriterConnection) -> str:
            calls.append("explicit retry")
            with writer.transaction():
                AuditLog(writer, case.clock).append_pending(
                    "test.retry-intake", {}, AuditContext("test", "management")
                )
            return "NO_EFFECT"

        async def run() -> None:
            await owner.start(case.settings)
            try:
                assert await owner.transact(delivery, unavailable) == "UNAVAILABLE"
                assert await owner.transact(delivery, retry) == "NO_EFFECT"
            finally:
                await owner.quiesce()

        asyncio.run(run())
        assert calls == ["rollback", "explicit retry"]
        rows = case.store.core_writer.call(
            lambda writer: writer.query(
                "SELECT action FROM audit_log WHERE action IN (?, ?) ORDER BY action",
                ("test.unavailable-intake", "test.retry-intake"),
            )
        )
        assert rows == [("test.retry-intake",)]


def test_actual_intake_rejects_new_invalid_delivery_ref(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        machine = OrderMachineRepository(
            case.store.core_writer,
            boot_id="test-boot",
            timeout_ms=case.store.journal_timeout_ms,
            settle_window_ns=SETTLE_NS,
        )
        owner = NativeLocalStateSource(
            case.store,
            cast("DurableRiskPublication", case.bundle.financial),
            machine,
            book=RiskBook.LIVE,
            venue_id=VenueId.BINANCE,
        )
        delivery = _delivery()

        def commit(writer: WriterConnection, item: ManagementReviewDelivery) -> str:
            with writer.transaction():
                return record_account_review_intake(
                    writer,
                    case.clock,
                    delivery_ref=item.delivery_ref,
                    request_id=item.request_id,
                    request_record_hash=item.request_record_hash,
                    dispatch_record_hash=item.dispatch_record_hash,
                    invocation_record_hash=item.invocation_record_hash,
                    result_record_hash=item.result_record_hash,
                    evidence_ref=item.scope.evidence_ref,
                    deadline_utc_ns=item.scope.deadline_utc_ns,
                    horizon=item.operation_horizon,
                    observation_domain=None,
                    versions=tuple((row.trade_ref, row.state_ver) for row in item.scope.positions),
                    apply_pending=None,
                )

        async def run() -> None:
            await owner.start(case.settings)
            try:
                assert (
                    await owner.transact(delivery, lambda writer: commit(writer, delivery))
                    == "UNAVAILABLE"
                )
                invalid = replace(
                    delivery, delivery_ref=content_id("rvd_", {"test": "different invalid ref"})
                )
                with pytest.raises(PrimaryRecoveryError, match="RECOVERY_REVIEW_INTAKE_INVALID"):
                    await owner.transact(invalid, lambda writer: commit(writer, invalid))
            finally:
                await owner.quiesce()

        asyncio.run(run())
