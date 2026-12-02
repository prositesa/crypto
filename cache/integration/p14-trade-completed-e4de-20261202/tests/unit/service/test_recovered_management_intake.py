"""Actual FakeBinance/Recon position -> FULL management intake and retained delivery.

LIVE is isolated fixture DATA in temporary databases; there is no exchange network call.
P9 deliveries use the real factory/constructors with declared record fingerprints, not a
BrainJournal/provider-provenance proof. The study callback is an explicit DB lifecycle fixture.
These tests do not claim PAPER/native/full-phase acceptance or execute management orders.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.contract.venue.fixtures import algo_request, order_request, world
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.execution.e12_support import KEYS as PROTECTION_KEYS
from tests.unit.execution.test_reservations_handoff import approve, handoff_rig
from tests.unit.recon.test_primary_recovery import OneWayGate
from tests.unit.recon.test_recon_fakebinance import BTC, Belief, Corrected
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.test_recovered_management import make_request
from tests.unit.store.test_order_machine import native_machine_risk
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.agent.brain.management import ManagementReviewDelivery
from trader.recon.recon import Recon, ReconKeys
from trader.risk.memory_store import EvaluationRequest
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.primary_recovery import (
    account_position_evidence_ref,
    record_account_position,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import recovered_management_execution as management
from trader.sys.service.brain_account_context import ContextIdentity
from trader.sys.service.recovered_management_execution import (
    RecoveredManagementIntake,
    RecoveredManagementIntakeUnavailableError,
    RecoveredManagementPendingV1,
    append_recovered_management_pending,
    recovered_management_pending,
)
from trader.sys.service.retained_job import RetainedJob
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_management import (
    ManagementPositionV1,
    management_pack_of,
    management_scope_of,
    unknown_management_history,
    unknown_management_present,
)
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_review import ReviewV2, ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ExitCategory, ExitStyle, ManageAction, ManageReason
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from tests.contract.venue.binance_venue import FakeBinance
    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock
    from trader_domain.recovered_primary import RecoveredAccountPosition
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_records import JsonObject
    from trader_domain.venues import InstrumentKey

D = Decimal
BOOT = "01234567-0123-4567-89ab-0123456789ab"
DOMAIN = "kernel-global"


def pending() -> RecoveredManagementPendingV1:
    request = make_request(book=RiskBook.LIVE)
    return RecoveredManagementPendingV1(delivery_ref=request.delivery_ref, requests=(request,))


def test_pending_payload_survives_actual_full_and_a_new_store_owner(tmp_path: Path) -> None:
    original = pending()
    with handoff_rig(tmp_path) as current:
        owner, clock = current.runtime.core_writer, current.runtime.clock

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                append_recovered_management_pending(writer, clock, original)

        owner.call(write)
        assert owner.call(lambda writer: recovered_management_pending(AuditLog(writer, clock))) == (
            original,
        )
        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(clock.now_utc_ns()), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            restored = later.core_writer.call(
                lambda writer: recovered_management_pending(AuditLog(writer, later.clock))
            )
            assert restored == (original,)
            assert restored[0].requests[0].horizon == original.requests[0].horizon
        finally:
            later.close()


def test_aborted_full_does_not_leave_a_pending_command(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        owner, clock = current.runtime.core_writer, current.runtime.clock

        def aborted(writer: WriterConnection) -> None:
            with writer.transaction():
                append_recovered_management_pending(writer, clock, pending())
                raise RuntimeError("actual transaction abort")

        with pytest.raises(RuntimeError, match="actual transaction abort"):
            owner.call(aborted)
        assert (
            owner.call(lambda writer: recovered_management_pending(AuditLog(writer, clock))) == ()
        )
        with pytest.raises(ValueError, match="FULL transaction"):
            owner.call(lambda writer: append_recovered_management_pending(writer, clock, pending()))


def test_metadata_append_alone_preserves_actual_retained_entry_facts(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        before = approve(current)
        repository = current.durable.repository
        intent = current.world.intents[0]
        receipt = repository.lookup(EvaluationRequest(intent))
        assert receipt is not None
        digest = repository.financial_digest()

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                append_recovered_management_pending(writer, current.runtime.clock, pending())

        current.runtime.core_writer.call(write)
        assert repository.financial_snapshot() == before
        assert repository.financial_digest() == digest
        assert repository.lookup(EvaluationRequest(intent)) == receipt

        async def retained_entry() -> None:
            async with current.engine.prepare_entry(intent) as prepared:
                assert prepared.intent == intent
                assert prepared.answer == receipt.answer

        asyncio.run(retained_entry())


def test_missing_historical_horizon_cannot_become_a_pending_order() -> None:
    legacy = make_request(book=RiskBook.LIVE, horizon=False)
    with pytest.raises(ValidationError, match="original executable delivery"):
        RecoveredManagementPendingV1(delivery_ref=legacy.delivery_ref, requests=(legacy,))


@dataclass
class _ActualPosition:
    risk: HandoffRig
    venue: FakeBinance
    exchange_clock: ManualClock
    recon: Recon
    directory: Path
    clock: ManualClock
    position: RecoveredAccountPosition
    evidence: str

    def capture(self) -> None:
        report = asyncio.run(self.recon.full("MANAGEMENT_INTAKE", boot=True, execute=False))
        assert report is not None

        def save(writer: WriterConnection) -> tuple[RecoveredAccountPosition, str]:
            with writer.transaction():
                position = record_account_position(writer, self.clock, report.read, BTC)
                assert position is not None
                evidence = account_position_evidence_ref(
                    AuditLog(writer, self.clock), (position.trade_ref,)
                )
                return position, evidence

        self.position, self.evidence = self.risk.runtime.core_writer.call(save)


@contextmanager
def _actual_position(tmp_path: Path) -> Iterator[_ActualPosition]:
    venue, exchange_clock = world()
    entry = venue.handle(order_request(client_id="management-intake-entry"))
    assert entry.status == 200
    venue.fill(
        json.loads(entry.body)["orderId"],
        "0.01",
        "60000",
        commission="0.01",
        commission_asset="USDT",
    )
    stop = venue.handle(algo_request(client_id="management-intake-stop", workingType="MARK_PRICE"))
    assert stop.status == 200
    reader = BinanceReconReads(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        reader=OneWayGate(venue),
        clock=exchange_clock,
        listing=LISTING,
    )
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={ContractVenue.USD_M: reader},
        clock=exchange_clock,
        corrected=Corrected(exchange_clock),
        local=Belief(),
        keys=ReconKeys(),
        boot_id="management-intake-observation",
        history_start_ms=exchange_clock.now_utc_ns() // NS_PER_MS - 1000,
    )
    report = asyncio.run(recon.full("MANAGEMENT_INTAKE", boot=True, execute=False))
    assert report is not None
    directory = tmp_path / "actual-core"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = risk.runtime.clock
        assert isinstance(clock, ManualClock)

        def seed(writer: WriterConnection) -> tuple[RecoveredAccountPosition, str]:
            with writer.transaction():
                position = record_account_position(writer, clock, report.read, BTC)
                assert position is not None
                evidence = account_position_evidence_ref(
                    AuditLog(writer, clock), (position.trade_ref,)
                )
                return position, evidence

        position, evidence = risk.runtime.core_writer.call(seed)
        assert position.position.signed_quantity == D("0.01")
        assert position.stop_price == D(59000)
        assert position.protection is not None
        yield _ActualPosition(
            risk, venue, exchange_clock, recon, directory, clock, position, evidence
        )


def _delivery(
    current: _ActualPosition,
    *,
    action: ReviewV2Action = ReviewV2Action.CLOSE,
    suffix: str = "first",
    evidence_ref: str | None = None,
) -> ManagementReviewDelivery:
    """Exact P9 unit DATA constructors over an actually observed/persisted position."""
    position = current.position
    assert position.stop_price is not None
    packed = ManagementPositionV1(
        trade_ref=position.trade_ref,
        state_ver=position.state_ver,
        instrument=position.position.key,
        side=PositionDirection.LONG,
        quantity=position.position.signed_quantity.copy_abs(),
        current_stop=position.stop_price,
        history=unknown_management_history(),
        present=unknown_management_present(),
    )
    pack = management_pack_of(
        book=RiskBook.LIVE,
        producer_ref="unit:actual-position-store",
        evidence_ref=current.evidence if evidence_ref is None else evidence_ref,
        as_of_ns=current.exchange_clock.now_utc_ns(),
        positions=(packed,),
    )
    budget = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    scope = management_scope_of(
        pack,
        original_request_ref=f"unit:management-intake:{suffix}",
        deadline_utc_ns=current.clock.now_utc_ns() + budget,
    )
    directive = ReviewV2Position(
        trade_ref=position.trade_ref,
        state_ver=position.state_ver,
        action=action,
        reduce_fraction=D("0.25") if action is ReviewV2Action.REDUCE else None,
        stop_price=D("59500.10") if action is ReviewV2Action.TIGHTEN_STOP else None,
        trail_callback_pct=None,
        reason=ExitCategory.THESIS_INVALIDATED,
        data_used=(),
    )
    fingerprints = tuple(
        hashlib.sha256(f"unit-record:{stage}:{scope.review_id}".encode("ascii")).hexdigest()
        for stage in ("request", "dispatch", "invocation", "result")
    )
    request_hash, dispatch_hash, invocation_hash, result_hash = fingerprints
    horizon = ManagementOperationHorizonV1(
        original_request_ref=scope.original_request_ref,
        issued_utc_ns=current.clock.now_utc_ns(),
        deadline_utc_ns=scope.deadline_utc_ns,
        issued_mono_ns=current.clock.monotonic_ns(),
        deadline_mono_ns=current.clock.monotonic_ns() + budget,
        boot_id=BOOT,
        time_namespace=DOMAIN,
    )
    return ManagementReviewDelivery(
        delivery_ref=content_id(
            "rvd_", {"request_record_hash": request_hash, "result_record_hash": result_hash}
        ),
        scope=scope,
        request_id=management_request_id_of(scope.review_id, ProviderId.CLAUDE_CLI),
        request_record_hash=request_hash,
        dispatch_record_hash=dispatch_hash,
        invocation_record_hash=invocation_hash,
        result_record_hash=result_hash,
        pack_document=pack.document,
        answer=ReviewV2(pack.pack_ref, (directive,)),
        refusal_reason=None,
        operation_horizon=horizon,
    )


def _rows(current: _ActualPosition, prefix: str) -> tuple[tuple[str, JsonObject], ...]:
    return current.risk.runtime.core_writer.call(
        lambda writer: AuditLog(writer, current.clock).rows_with_prefix(prefix)
    )


def _commands(current: _ActualPosition) -> tuple[RecoveredManagementPendingV1, ...]:
    return current.risk.runtime.core_writer.call(
        lambda writer: recovered_management_pending(AuditLog(writer, current.clock))
    )


class _WriterTransactions:
    """The actual existing Writer executes the complete synchronous callback."""

    def __init__(self, writer: WriterThread) -> None:
        self.writer = writer
        self.results: list[str] = []
        self.deliveries: list[str] = []

    async def transact(
        self,
        delivery: ManagementReviewDelivery,
        operation: Callable[[WriterConnection], str],
    ) -> str:
        self.deliveries.append(delivery.delivery_ref)
        result = await self.writer.run(operation)
        self.results.append(result)
        return result


class _Instruments:
    """Declared listing DATA supplied through the actual InstrumentSource protocol."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.spec = make_spec()
        self.calls: list[InstrumentKey] = []

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        self.calls.append(key)
        return self.spec if self.available and key == self.spec.key else None


def test_delivery_commits_final_close_and_intake_ack_atomically_before_risk(tmp_path: Path) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current)
        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction, current.clock, context_identity=ContextIdentity(BOOT, DOMAIN)
        )
        financial = current.risk.durable.repository.financial_digest()
        asyncio.run(intake.deliver(original))
        assert transaction.results == ["APPLIED"]
        (saved,) = _commands(current)
        (request,) = saved.requests
        answer, horizon = original.answer, original.operation_horizon
        assert answer is not None
        assert horizon is not None
        assert request.position == current.position
        assert request.action == answer.positions[0]
        assert request.horizon == original.operation_horizon
        command = request.final_command
        assert command is not None
        assert (command.action, command.quantity, command.style) == (
            ManageAction.CLOSE,
            D("0.01"),
            ExitStyle.REDUCE_ONLY_MARKET,
        )
        assert command.reason is ManageReason.REVIEW_INVALIDATED
        assert command.category is ExitCategory.THESIS_INVALIDATED
        assert command.stop is None
        assert original.pack.native_document().as_of_ns == current.exchange_clock.now_utc_ns()
        assert request.scope.deadline_utc_ns == horizon.deadline_utc_ns
        assert current.risk.durable.repository.financial_digest() == financial
        acknowledgements = _rows(current, "execution.account-review.")
        assert len(acknowledgements) == 1
        assert acknowledgements[0][1]["disposition"] == "APPLIED"
        assert acknowledgements[0][1]["delivery_ref"] == saved.delivery_ref == original.delivery_ref
        sequence = tuple(
            action
            for action, _ in _rows(current, "execution.")
            if action in {management.PENDING_ACTION, "execution.account-review.intake"}
        )
        assert sequence == (management.PENDING_ACTION, "execution.account-review.intake")
        before_retry = _rows(current, "execution.")
        asyncio.run(intake.deliver(original))
        assert transaction.results == ["APPLIED", "DUPLICATE"]
        assert _commands(current) == (saved,)
        assert _rows(current, "execution.") == before_retry


def test_delivery_failure_after_real_pending_append_rolls_back_both_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current)
        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction, current.clock, context_identity=ContextIdentity(BOOT, DOMAIN)
        )
        before = _rows(current, "execution.")
        append = management.append_recovered_management_pending
        observed: list[tuple[bool, int, int]] = []

        def fail_after_append(
            writer: WriterConnection, clock: Clock, command: RecoveredManagementPendingV1
        ) -> None:
            append(writer, clock, command)
            audit = AuditLog(writer, clock)
            observed.append(
                (
                    writer.transaction_active,
                    len(recovered_management_pending(audit)),
                    len(audit.rows_with_prefix("execution.account-review.")),
                )
            )
            raise RuntimeError("failure after actual pending SQL, before intake ACK")

        monkeypatch.setattr(management, "append_recovered_management_pending", fail_after_append)
        with pytest.raises(RuntimeError, match="after actual pending SQL"):
            asyncio.run(intake.deliver(original))
        assert observed == [(True, 1, 0)]
        assert transaction.results == []
        assert _commands(current) == ()
        assert _rows(current, "execution.") == before


@pytest.mark.parametrize("condition", ["state", "evidence", "expired"])
def test_actual_cas_noop_precedes_unavailable_study_callback(
    tmp_path: Path, condition: str
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(
            current,
            action=ReviewV2Action.RE_STUDY,
            evidence_ref="evd_different-unit-evidence" if condition == "evidence" else None,
        )
        if condition == "state":
            reduction = current.venue.handle(
                order_request(
                    client_id="management-intake-partial",
                    side="SELL",
                    quantity="0.005",
                    reduceOnly="true",
                )
            )
            assert reduction.status == 200
            current.venue.fill(
                json.loads(reduction.body)["orderId"],
                "0.005",
                "60000",
                commission="0.01",
                commission_asset="USDT",
            )
            current.capture()
            assert current.position.state_ver > original.scope.positions[0].state_ver
            assert current.position.position.signed_quantity == D("0.005")
        if condition == "expired":
            current.clock.advance_ns(original.scope.deadline_utc_ns - current.clock.now_utc_ns())
        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction, current.clock, context_identity=ContextIdentity(BOOT, DOMAIN)
        )
        asyncio.run(intake.deliver(original))
        expected = "EXPIRED" if condition == "expired" else "STALE"
        assert transaction.results == [expected]
        assert _commands(current) == ()
        assert _rows(current, "execution.account-review.")[0][1]["disposition"] == expected


def test_study_without_owner_has_no_ack_then_same_delivery_commits_actual_db_transition(
    tmp_path: Path,
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.RE_STUDY)
        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        unavailable = RecoveredManagementIntake(
            transaction, current.clock, context_identity=ContextIdentity(BOOT, DOMAIN)
        )
        before = _rows(current, "execution.")
        with pytest.raises(RecoveredManagementIntakeUnavailableError, match="unacknowledged"):
            asyncio.run(unavailable.deliver(original))
        assert transaction.results == ["UNAVAILABLE"]
        assert _rows(current, "execution.") == before
        assert _commands(current) == ()
        calls: list[str] = []

        def study(writer: WriterConnection, delivery: ManagementReviewDelivery) -> None:
            assert writer.transaction_active
            calls.append(delivery.delivery_ref)
            AuditLog(writer, current.clock).append_pending(
                "test.management-study.transition",
                {"delivery_ref": delivery.delivery_ref},
                AuditContext("SYSTEM", "test.management_study", RiskBook.LIVE),
            )

        available = RecoveredManagementIntake(
            transaction,
            current.clock,
            study_transition=study,
            context_identity=ContextIdentity(BOOT, DOMAIN),
        )
        asyncio.run(available.deliver(original))
        asyncio.run(available.deliver(original))
        assert transaction.results == ["UNAVAILABLE", "APPLIED", "DUPLICATE"]
        assert calls == [original.delivery_ref]
        assert _commands(current) == ()
        assert len(_rows(current, "test.management-study.")) == 1
        assert len(_rows(current, "execution.account-review.")) == 1


class _RetainedTransactions:
    """Fixture composition of the real RetainedJob and same Writer, with explicit delivery."""

    def __init__(self, current: _ActualPosition, *, paused: bool = False) -> None:
        self.current = current
        self.job = RetainedJob[str](current.clock, wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        self.entered = asyncio.Event()
        self.release = Event()
        if not paused:
            self.release.set()
        self.bound: ManagementReviewDelivery | None = None
        self.physical_calls = 0
        self.results: list[str] = []

    async def transact(
        self,
        delivery: ManagementReviewDelivery,
        operation: Callable[[WriterConnection], str],
    ) -> str:
        horizon = delivery.operation_horizon
        assert horizon is not None
        if self.job.uncollected:
            if self.bound != delivery:
                return "BUSY"
        else:
            self.bound = delivery
            loop = asyncio.get_running_loop()

            def physical() -> str:
                self.physical_calls += 1

                def owned(writer: WriterConnection) -> str:
                    loop.call_soon_threadsafe(self.entered.set)
                    if not self.release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        raise TimeoutError("unit retained callback release was not delivered")
                    return operation(writer)

                return self.current.risk.runtime.core_writer.call(owned)

            self.job.start(physical, deadline_ns=horizon.deadline_mono_ns)
        result = await self.job.collect(deadline_ns=horizon.deadline_mono_ns)
        assert result is not None
        self.results.append(result)
        self.bound = None
        return result


def test_unavailable_filters_return_normally_from_retained_job_without_ack_or_poison(
    tmp_path: Path,
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.REDUCE)
        instruments = _Instruments(available=False)

        async def scenario() -> None:
            transaction = _RetainedTransactions(current)
            intake = RecoveredManagementIntake(
                transaction,
                current.clock,
                instruments=instruments,
                context_identity=ContextIdentity(BOOT, DOMAIN),
            )
            try:
                before = _rows(current, "execution.")
                with pytest.raises(
                    RecoveredManagementIntakeUnavailableError, match="unacknowledged"
                ):
                    await intake.deliver(original)
                assert transaction.results == ["UNAVAILABLE"]
                assert transaction.job.last_error is None
                assert _rows(current, "execution.") == before
                assert _commands(current) == ()
                instruments.available = True
                await intake.deliver(original)
                assert transaction.results == ["UNAVAILABLE", "APPLIED"]
                assert transaction.physical_calls == 2
                assert transaction.job.last_error is None
                (command,) = _commands(current)[0].requests
                assert command.horizon == original.operation_horizon
                assert command.final_command is not None
                assert (command.final_command.action, command.final_command.quantity) == (
                    ManageAction.REDUCE,
                    D("0.002"),
                )
                assert len(_rows(current, "execution.account-review.")) == 1
            finally:
                transaction.release.set()
                await transaction.job.reap()
            assert transaction.job.physical_reaped

        asyncio.run(scenario())


def test_cancelled_delivery_retains_one_real_job_and_different_delivery_cannot_collect_ack(
    tmp_path: Path,
) -> None:
    with _actual_position(tmp_path) as current:
        first = _delivery(current)
        different = _delivery(current, suffix="different")

        async def scenario() -> None:
            transaction = _RetainedTransactions(current, paused=True)
            intake = RecoveredManagementIntake(
                transaction, current.clock, context_identity=ContextIdentity(BOOT, DOMAIN)
            )
            observer = asyncio.create_task(intake.deliver(first))
            requested_cancel = False
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await transaction.entered.wait()
                    requested_cancel = observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert transaction.job.pending
                    assert transaction.job.uncollected
                    assert transaction.job.last_error is None
                    with pytest.raises(
                        RecoveredManagementIntakeUnavailableError, match="unacknowledged"
                    ):
                        await intake.deliver(different)
                    assert transaction.physical_calls == 1
                    assert transaction.bound == first
                    assert transaction.results == []
                    transaction.release.set()
                    await intake.deliver(first)
                assert transaction.physical_calls == 1
                assert transaction.results == ["APPLIED"]
                assert _commands(current)[0].delivery_ref == first.delivery_ref
                acknowledgements = _rows(current, "execution.account-review.")
                assert len(acknowledgements) == 1
                assert acknowledgements[0][1]["delivery_ref"] == first.delivery_ref
                assert different.delivery_ref != first.delivery_ref
            finally:
                transaction.release.set()
                if not observer.done():
                    requested_cancel = observer.cancel() or requested_cancel
                try:
                    await observer
                except asyncio.CancelledError:
                    if not requested_cancel:
                        raise
                finally:
                    await transaction.job.reap()
            assert transaction.job.physical_reaped

        asyncio.run(scenario())


def test_tighten_captures_original_replacement_cap_once_and_restart_does_not_renew_it(
    tmp_path: Path,
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.TIGHTEN_STOP)
        horizon = original.operation_horizon
        assert horizon is not None
        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        instruments = _Instruments()
        identity = ContextIdentity(BOOT, DOMAIN)
        intake = RecoveredManagementIntake(
            transaction,
            current.clock,
            instruments=instruments,
            context_identity=identity,
            replacement_gap_ms=PROTECTION_KEYS.replace_max_gap_ms,
        )
        entered = current.clock.monotonic_ns()
        asyncio.run(intake.deliver(original))
        (saved,) = _commands(current)
        expected = min(
            horizon.deadline_mono_ns,
            entered + PROTECTION_KEYS.replace_max_gap_ms * NS_PER_MS,
        )
        assert saved.replacement_deadlines_mono_ns == ((current.position.trade_ref, expected),)
        assert saved.requests[0].final_command is not None
        assert saved.requests[0].final_command.stop == D("59500.10")
        assert saved.requests[0].position.stop_price == D(59000)
        assert saved.requests[0].horizon == horizon
        current.clock.advance_ns(expected - current.clock.monotonic_ns() + 1)
        asyncio.run(intake.deliver(original))
        assert transaction.results == ["APPLIED", "DUPLICATE"]
        assert _commands(current) == (saved,)
        assert instruments.calls == [current.position.position.key]
        stamp = current.clock.now_utc_ns()
        current.risk.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(stamp), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            later.open_writer(core_database_settings(current.directory), wait_for_dead_holder=True)
            restored = _WriterTransactions(later.core_writer)
            retry = RecoveredManagementIntake(
                restored,
                later.clock,
                instruments=instruments,
                context_identity=ContextIdentity("11234567-0123-4567-89ab-0123456789ab", DOMAIN),
                replacement_gap_ms=PROTECTION_KEYS.replace_max_gap_ms,
            )
            asyncio.run(retry.deliver(original))
            assert restored.results == ["DUPLICATE"]
            assert later.core_writer.call(
                lambda writer: recovered_management_pending(AuditLog(writer, later.clock))
            ) == (saved,)
            assert instruments.calls == [current.position.position.key]
        finally:
            later.close()


@pytest.mark.parametrize("field", ["version", "extra", "cap"])
def test_actual_pending_payload_codec_refuses_non_native_version_extra_and_renewed_cap(
    tmp_path: Path, field: str
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.TIGHTEN_STOP)
        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction,
            current.clock,
            instruments=_Instruments(),
            context_identity=ContextIdentity(BOOT, DOMAIN),
            replacement_gap_ms=PROTECTION_KEYS.replace_max_gap_ms,
        )
        asyncio.run(intake.deliver(original))
        (saved,) = _commands(current)
        assert RecoveredManagementPendingV1.model_validate_json(saved.model_dump_json()) == saved
        document = saved.model_dump(mode="json")
        if field == "version":
            document["v"] = True
        elif field == "extra":
            document["new_authority"] = True
        else:
            horizon = original.operation_horizon
            assert horizon is not None
            document["replacement_deadlines_mono_ns"] = [
                [current.position.trade_ref, horizon.deadline_mono_ns + 1]
            ]
        with pytest.raises(ValidationError):
            RecoveredManagementPendingV1.model_validate_json(canonical_bytes(document))
        assert _commands(current) == (saved,)


@pytest.mark.parametrize("movement", ["forward-within-mono", "back-after-mono"])
def test_original_study_full_observes_monotonic_horizon_not_utc_step(
    tmp_path: Path, movement: str
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.RE_STUDY)
        horizon = original.operation_horizon
        assert horizon is not None
        if movement == "forward-within-mono":
            current.clock.step_utc_ns(horizon.deadline_utc_ns + 1 - current.clock.now_utc_ns())
        else:
            before_utc = current.clock.now_utc_ns()
            current.clock.advance_ns(horizon.deadline_mono_ns - current.clock.monotonic_ns())
            current.clock.step_utc_ns(before_utc - current.clock.now_utc_ns())
        calls: list[str] = []

        def study(writer: WriterConnection, delivery: ManagementReviewDelivery) -> None:
            assert writer.transaction_active
            calls.append(delivery.delivery_ref)
            AuditLog(writer, current.clock).append_pending(
                "test.original-horizon-study.transition",
                {"delivery_ref": delivery.delivery_ref},
                AuditContext("SYSTEM", "test.management_study", RiskBook.LIVE),
            )

        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction,
            current.clock,
            study_transition=study,
            context_identity=ContextIdentity(boot_id=BOOT, time_namespace=DOMAIN),
        )
        asyncio.run(intake.deliver(original))
        if movement == "forward-within-mono":
            assert transaction.results == ["APPLIED"]
            assert calls == [original.delivery_ref]
            assert len(_rows(current, "test.original-horizon-study.")) == 1
        else:
            assert calls == []
            assert _rows(current, "test.original-horizon-study.") == ()
            assert transaction.results == ["EXPIRED"]


@pytest.mark.parametrize("missing", ["horizon", "identity", "domain"])
def test_study_missing_original_domain_remains_unacknowledged(tmp_path: Path, missing: str) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.RE_STUDY)
        if missing == "horizon":
            original = replace(original, operation_horizon=None)
        identity = (
            None
            if missing == "identity"
            else ContextIdentity(BOOT, "time:[456]" if missing == "domain" else DOMAIN)
        )
        calls: list[str] = []

        def study(_writer: WriterConnection, delivery: ManagementReviewDelivery) -> None:
            calls.append(delivery.delivery_ref)

        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction, current.clock, study_transition=study, context_identity=identity
        )
        before = _rows(current, "execution.account-review.")
        with pytest.raises(RecoveredManagementIntakeUnavailableError):
            asyncio.run(intake.deliver(original))
        assert transaction.results == ["UNAVAILABLE"]
        assert calls == []
        assert _rows(current, "execution.account-review.") == before


def test_study_effect_rolls_back_when_original_mono_expires_before_ack(tmp_path: Path) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.RE_STUDY)
        horizon = original.operation_horizon
        assert horizon is not None
        before = _rows(current, "execution.account-review.")

        def study(writer: WriterConnection, delivery: ManagementReviewDelivery) -> None:
            AuditLog(writer, current.clock).append_pending(
                "test.expired-study-effect.transition",
                {"delivery_ref": delivery.delivery_ref},
                AuditContext("SYSTEM", "test.management_study", RiskBook.LIVE),
            )
            utc = current.clock.now_utc_ns()
            current.clock.advance_ns(horizon.deadline_mono_ns - current.clock.monotonic_ns())
            current.clock.step_utc_ns(utc - current.clock.now_utc_ns())

        transaction = _WriterTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction,
            current.clock,
            study_transition=study,
            context_identity=ContextIdentity(BOOT, DOMAIN),
        )
        with pytest.raises(TimeoutError, match="RECOVERY_REVIEW_INTAKE_DEADLINE_EXPIRED"):
            asyncio.run(intake.deliver(original))
        assert _rows(current, "test.expired-study-effect.") == ()
        assert _rows(current, "execution.account-review.") == before


@pytest.mark.parametrize("missing", ["horizon", "identity", "domain", "horizon-domain"])
def test_unavailable_original_domain_rolls_back_actual_writer_transaction(
    tmp_path: Path, missing: str
) -> None:
    with _actual_position(tmp_path) as current:
        original = _delivery(current, action=ReviewV2Action.RE_STUDY)
        horizon = original.operation_horizon
        assert horizon is not None
        if missing == "horizon":
            original = replace(original, operation_horizon=None)
        elif missing == "horizon-domain":
            original = replace(
                original,
                operation_horizon=horizon.model_copy(
                    update={"boot_id": "11234567-0123-4567-89ab-0123456789ab"}
                ),
            )
        identity = (
            None
            if missing == "identity"
            else ContextIdentity(BOOT, "time:[456]" if missing == "domain" else DOMAIN)
        )
        statements: list[str] = []
        calls: list[str] = []

        class TracedTransactions(_WriterTransactions):
            async def transact(
                self,
                delivery: ManagementReviewDelivery,
                operation: Callable[[WriterConnection], str],
            ) -> str:
                def traced(writer: WriterConnection) -> str:
                    connection = writer._connection()
                    connection.set_trace_callback(statements.append)
                    try:
                        return operation(writer)
                    finally:
                        connection.set_trace_callback(None)

                return await super().transact(delivery, traced)

        def study(_writer: WriterConnection, delivery: ManagementReviewDelivery) -> None:
            calls.append(delivery.delivery_ref)

        transaction = TracedTransactions(current.risk.runtime.core_writer)
        intake = RecoveredManagementIntake(
            transaction, current.clock, study_transition=study, context_identity=identity
        )
        before = _rows(current, "execution.account-review.")
        with pytest.raises(RecoveredManagementIntakeUnavailableError):
            asyncio.run(intake.deliver(original))
        assert transaction.results == ["UNAVAILABLE"]
        assert calls == []
        assert _rows(current, "execution.account-review.") == before
        tx = tuple(
            sql.strip().upper()
            for sql in statements
            if sql.strip().upper() in {"BEGIN IMMEDIATE", "COMMIT", "ROLLBACK"}
        )
        assert tx == ("BEGIN IMMEDIATE", "ROLLBACK")
