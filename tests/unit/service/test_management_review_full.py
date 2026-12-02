"""Real Core FULL/retained tasks and P9 journal, with explicit position/Risk DATA.

The owned STATUS/provider fixture and synthetic known-entry port are reused.
These are model/DATA controls, not native PAPER effects or phase acceptance.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.management_builders import (
    management_pack,
    management_position,
    management_request,
)
from tests.unit.brain.test_management_runtime import management_job, management_runtime
from tests.unit.brain.test_management_slot_publication import horizon_for
from tests.unit.position.support import make_facts
from tests.unit.position.test_manager_recover import _reduction_trade
from tests.unit.position.test_review_due import OTHER_TRADE
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Original owned STATUS fixture.
)
from tests.unit.service.test_management_runtime import WAIT_NS, WAIT_S, _logical, _Pause, _runtime
from trader.agent.brain.management import ManagementReviewResults
from trader.plans.review import ReviewUnavailableError
from trader.positions.native_journal import (
    MANAGEMENT_STATE_ACTION,
    management_record_bytes,
    management_record_from_bytes,
)
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.sys.service.management_review_intake import (
    NativePaperManagementReviewIntake,
    NormalManagementFacts,
)
from trader.sys.service.management_review_receipt import (
    INTAKE_ACTION,
    INTAKE_PREFIX,
    IntakeDisposition,
    IntakeHold,
    management_review_intake_from_bytes,
)
from trader.sys.service.management_reviews import _intake_receipts
from trader.sys.service.management_runtime import (
    NativeManagementBusyError,
    _states,
    management_record_ref,
)
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_wire import ManagementCallRequest
from trader_domain.canonical_json import canonical_bytes
from trader_domain.manage_eval import tighten_state_stop
from trader_domain.risk_intent import TradeIntent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.brain.test_management_runtime import ManagementRig
    from tests.unit.position.test_native_journal import _KnownEntryPort
    from trader.agent.brain.management import ManagementReviewDelivery
    from trader.positions.manager import ManagementRecord
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader.sys.service.management_runtime import (
        NativeManagementJournalOwner,
        NativeManagementRuntime,
    )
    from trader_domain.brain_management import ManagementScopeV1


class _OwnedFactsData:
    """Explicit DATA resolver tied to an actual Core origin, not a production owner."""

    def __init__(self, originals: tuple[tuple[str, ManagementRecord], ...], now: int) -> None:
        self.originals, self.now = originals, now
        self.reference, self.record = originals[0]
        self.missing = False

    async def capture(self, delivery: ManagementReviewDelivery) -> NormalManagementFacts | None:
        assert delivery.scope.evidence_ref == self.reference
        if self.missing:
            return None
        return NormalManagementFacts(
            self.now,
            tuple(
                (
                    record.trade.trade_ref,
                    reference,
                    make_facts(now_ns=self.now, bar_closed=False),
                    record.availability,
                )
                for reference, record in self.originals
            ),
        )

    def require_evidence(
        self,
        writer: WriterConnection,
        scope: ManagementScopeV1,
        capture: NormalManagementFacts,
        records: tuple[ManagementRecord, ...],
    ) -> None:
        # The test's supplied evidence root is an actual journal row. The
        # production pack/evidence producer is still a missing factory seam.
        assert writer.transaction_active
        assert scope.producer_ref == "test:normal-review-data"
        assert scope.evidence_ref == self.reference == capture.positions[0][1]
        assert tuple(record.trade for record in records) == tuple(
            record.trade for _reference, record in self.originals
        )


@dataclass(frozen=True)
class _Case:
    intake: NativePaperManagementReviewIntake
    core: NativeManagementJournalOwner
    management: NativeManagementRuntime
    facts: _OwnedFactsData
    port: _KnownEntryPort
    writer: WriterThread
    delivery: ManagementReviewDelivery
    rig: ManagementRig


@asynccontextmanager
async def _case(directory: Path, status: Path, *, positions: int = 1) -> AsyncIterator[_Case]:
    await asyncio.to_thread((directory / "brain").mkdir, mode=0o700, exist_ok=True)
    async with (
        management_runtime(directory / "brain", status) as rig,
        _runtime(
            directory / "core",
            rig.clock,
            identity_factory=lambda _writer: status_data._IdentityData(),
        ) as (core, _store, writer),
    ):
        deadline = rig.clock.monotonic_ns() + WAIT_NS
        management, port = _logical(core, deadline)
        try:
            record = await management.open(_reduction_trade(), journal_deadline_ns=deadline)
            if positions == 2:
                trade = _reduction_trade()
                second = replace(
                    trade,
                    trade_ref=OTHER_TRADE,
                    entry=TradeIntent.model_validate(
                        {**trade.entry.model_dump(mode="python"), "trade_ref": OTHER_TRADE},
                        strict=True,
                    ),
                )
                await management.open(second, journal_deadline_ns=deadline)
            states = await writer.run(lambda handle: _states(handle, rig.clock))
            originals = tuple(
                sorted(
                    ((management_record_ref(head), saved) for head, _raw, saved in states),
                    key=lambda item: item[1].trade.trade_ref,
                )
            )
            facts = _OwnedFactsData(originals, record.last_clock_ns)
            template = management_job(rig.clock, rig.connected.account)
            assert isinstance(template.request, ManagementCallRequest)
            assert template.management is not None
            horizon = horizon_for(template, rig.clock)
            pack = management_pack(
                producer_ref="test:normal-review-data",
                evidence_ref=facts.reference,
                as_of_ns=facts.now,
                positions=tuple(
                    management_position(
                        trade_ref=saved.trade.trade_ref,
                        state_ver=saved.state.state_ver,
                        instrument=saved.trade.entry.instrument_key,
                        side=saved.trade.profile.side,
                        quantity=saved.state.quantity,
                        current_stop=saved.state.stop,
                    )
                    for _reference, saved in originals
                ),
            )
            scope = management_scope_of(
                pack,
                original_request_ref=horizon.original_request_ref,
                deadline_utc_ns=horizon.deadline_utc_ns,
            )
            request = management_request(
                pack,
                scope=scope,
                cycle_id=scope.review_id,
                request_id=management_request_id_of(scope.review_id, template.provider_id),
                deadline_utc_ns=horizon.deadline_utc_ns,
                account_id=template.request.account_id,
                model_id=template.request.model_id,
            )
            job = replace(
                template,
                request=request,
                episode_id=scope.episode_id,
                management=PreparedManagementContext(request, pack, operation_horizon=horizon),
            )
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            assert frame.request == request
            text = canonical_bytes(
                {
                    "schema": "review.v2",
                    "pack_ref": pack.pack_ref,
                    "positions": [
                        {
                            "trade_ref": saved.trade.trade_ref,
                            "state_ver": saved.state.state_ver,
                            "action": "REDUCE" if positions == 1 else "HOLD",
                            "reduce_fraction": "0.25" if positions == 1 else "0",
                            "stop_price": "NONE",
                            "trail_callback_pct": "NONE",
                            "reason": "THESIS_INVALIDATED",
                            "data_used": [],
                        }
                        for _reference, saved in originals
                    ],
                }
            ).decode("ascii")
            await rig.runtime.receive_completion(rig.connected.session, rig.answer(job, text))
            assert await asyncio.wait_for(asyncio.shield(future), WAIT_S) is not None
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.answer is not None
            intake = NativePaperManagementReviewIntake(
                core=core,
                management=management,
                brain=rig.runtime,
                facts=facts,
            )
            yield _Case(intake, core, management, facts, port, writer, delivery, rig)
        finally:
            await management.close()


async def _receipt_rows(case: _Case) -> tuple[tuple[str, object], ...]:
    return await case.writer.run(
        lambda handle: AuditLog(handle, case.rig.clock).rows_with_prefix(INTAKE_PREFIX)
    )


def test_actual_p9_delivery_commits_full_then_sends_and_redelivery_does_not_refire(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def scenario() -> None:
        async with _case(tmp_path, owned_status_files) as case:
            await case.intake.deliver(case.delivery)
            rows = await _receipt_rows(case)
            assert len(rows) == 1
            assert rows[0][0] == INTAKE_ACTION
            receipt = management_review_intake_from_bytes(canonical_bytes(rows[0][1]))
            assert receipt.positions[0].disposition is IntakeDisposition.COMMITTED
            assert receipt.positions[0].pending_ids
            assert case.port.submits
            assert not case.port.refired
            states = await case.writer.run(lambda handle: _states(handle, case.rig.clock))
            by_ref = {management_record_ref(head): record for head, _raw, record in states}
            prepared = by_ref[receipt.positions[0].after_record_ref or ""]
            assert (
                tuple(row.command.intent.intent_id for row in prepared.pending)
                == receipt.positions[0].pending_ids
            )
            assert all(
                row.command.operation_horizon == case.delivery.operation_horizon
                for row in prepared.pending
            )
            sent = tuple(case.port.submits)
            await case.intake.deliver(case.delivery)
            assert tuple(case.port.submits) == sent
            assert await _receipt_rows(case) == rows

    asyncio.run(scenario())


def test_two_position_delivery_has_one_full_receipt_and_actual_references_for_both(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def scenario() -> None:
        async with _case(tmp_path, owned_status_files, positions=2) as case:
            await case.intake.deliver(case.delivery)
            (row,) = await _receipt_rows(case)
            receipt = management_review_intake_from_bytes(canonical_bytes(row[1]))
            assert len(receipt.positions) == 2
            assert all(
                item.disposition is IntakeDisposition.COMMITTED for item in receipt.positions
            )
            actual = await case.writer.run(
                lambda handle: _intake_receipts(handle, case.core, case.delivery)
            )
            assert actual is not None
            assert actual[1] == receipt
            assert not case.port.submits

    asyncio.run(scenario())


@pytest.mark.parametrize("missing", ["facts", "domain", "expired", "governing"])
def test_missing_facts_domain_or_governing_change_records_hold_without_dispatch(
    tmp_path: Path,
    owned_status_files: Path,
    missing: str,
) -> None:
    async def scenario() -> None:
        async with _case(tmp_path, owned_status_files) as case:
            if missing == "facts":
                case.facts.missing = True
            elif missing == "domain":
                # Actual identity measurement becomes unavailable; no caller bool.
                case.core._identity = None
            elif missing == "expired":
                horizon = case.delivery.operation_horizon
                assert horizon is not None
                case.rig.clock.advance_ns(horizon.deadline_mono_ns - case.rig.clock.monotonic_ns())
            else:
                old = case.facts.record
                changed = replace(
                    old,
                    revision=old.revision + 1,
                    state=tighten_state_stop(old.state, old.trade.profile, Decimal(99)),
                )
                await case.core.write_state(
                    old.revision, management_record_bytes(changed), deadline_ns=WAIT_NS
                )
            await case.intake.deliver(case.delivery)
            (row,) = await _receipt_rows(case)
            receipt = management_review_intake_from_bytes(canonical_bytes(row[1]))
            assert receipt.positions[0].disposition is IntakeDisposition.HELD
            assert (
                receipt.positions[0].hold
                is {
                    "facts": IntakeHold.SOURCE_UNKNOWN,
                    "domain": IntakeHold.ORIGINAL_HORIZON_UNKNOWN,
                    "expired": IntakeHold.ORIGINAL_HORIZON_EXPIRED,
                    "governing": IntakeHold.STATE_CHANGED,
                }[missing]
            )
            assert not case.port.submits

    asyncio.run(scenario())


@pytest.mark.parametrize("positions", [1, 2])
@pytest.mark.parametrize("fault", ["append", "original_horizon"])
def test_receipt_append_failure_rolls_back_same_full_prepared_state(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    positions: int,
    fault: str,
) -> None:
    async def scenario() -> None:
        async with _case(tmp_path, owned_status_files, positions=positions) as case:
            original = AuditLog.append_pending
            before = await case.writer.run(lambda handle: AuditLog(handle, case.rig.clock).verify())

            def append(
                self: AuditLog,
                action: str,
                payload: object,
                context: AuditContext,
                **kwargs: str | None,
            ) -> AuditHead:
                if action == INTAKE_ACTION and fault == "append":
                    raise OSError("actual receipt append failure before FULL")
                head = original(self, action, payload, context, **kwargs)
                if action == MANAGEMENT_STATE_ACTION and fault == "original_horizon":
                    horizon = case.delivery.operation_horizon
                    assert horizon is not None
                    case.rig.clock.advance_ns(
                        horizon.deadline_mono_ns - case.rig.clock.monotonic_ns()
                    )
                return head

            monkeypatch.setattr(AuditLog, "append_pending", append)
            with pytest.raises((OSError, ReviewUnavailableError)) as failure:
                await case.intake.deliver(case.delivery)
            assert (
                str(failure.value)
                == {
                    "append": "actual receipt append failure before FULL",
                    "original_horizon": "original horizon elapsed inside intake FULL",
                }[fault]
            )
            assert (
                await case.writer.run(lambda handle: AuditLog(handle, case.rig.clock).verify())
                == before
            )
            assert not await _receipt_rows(case)
            assert not case.port.submits
            raw = await case.core.read_state(
                case.facts.record.trade.trade_ref,
                deadline_ns=case.rig.clock.monotonic_ns() + WAIT_NS,
            )
            assert raw is not None
            assert management_record_from_bytes(raw) == case.facts.record

    asyncio.run(scenario())


def test_cancelled_intake_collects_same_full_task_and_original_bound(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _case(tmp_path, owned_status_files) as case:
            # Read first, then pause the actual atomic intake FULL after commit.
            pause = _Pause(monkeypatch, case.writer, "after", skip=1)
            observer = asyncio.create_task(case.intake.deliver(case.delivery))
            try:
                await pause.started()
                original, key = case.management._job, case.management._key
                assert original is not None
                assert key is not None
                observer.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await observer
                assert case.management._job is original
                assert not original.cancelled()
                with pytest.raises(NativeManagementBusyError):
                    await case.management.recover(
                        case.facts.record.trade.trade_ref, journal_deadline_ns=WAIT_NS
                    )
                pause.release.set()
                await asyncio.wait_for(asyncio.shield(original), WAIT_S)
                await case.intake.deliver(case.delivery)
                assert not case.management.uncollected
                assert len(await _receipt_rows(case)) == 1
                assert len(case.port.submits) == 1
                assert not case.port.refired
            finally:
                pause.release.set()
                await asyncio.gather(observer, return_exceptions=True)

    asyncio.run(scenario())
