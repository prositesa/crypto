"""Actual scheduler/Core/Brain lifetimes, declared manager/model/identity DATA.

Native preparation uses the existing RetainedJob and physically joins its own
worker. P9 uses its real owned STATUS fixture, journal, budget and invocation
channel. These controls grant no trading authority or native PAPER acceptance.
"""

from __future__ import annotations

import asyncio
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import test_management_runtime as brain_cases
from tests.unit.brain.test_management_completion_receipt import BracketClockData
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    management_job,
    management_runtime,
)
from tests.unit.config.support import valid_bootstrap
from tests.unit.position import test_review_due as legacy
from tests.unit.position.test_manager_runtime import _trade
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Original owned STATUS fixture.
)
from tests.unit.service.test_management_review_queue import _FactsData, _job
from tests.unit.service.test_management_runtime import WAIT_NS, WAIT_S, _logical, _Pause, _runtime
from trader.agent.brain.runtime import BrainJob
from trader.config import build_settings
from trader.sys.service.management_reviews import NativePaperManagementReviews
from trader.sys.service.management_runtime import NativeManagementBusyError
from trader.sys.service.retained_job import RetainedJob
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_records import (
    AiDispatchRecordV2,
    AiInvocationRecordV3,
    ManagementReviewRecord,
)
from trader_domain.brain_wire import ManagementCallRequest
from trader_domain.canonical_json import canonical_bytes
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.brain.test_management_runtime import ManagementRig
    from trader.agent.brain.management import ManagementReviewDelivery
    from trader.plans.review import ReviewBatch
    from trader.sys.service.management_runtime import NativeManagementJournalOwner
    from trader_domain.brain_records import JournalEntry


class _NativeContext:
    """One scoped preparation with its actual worker/reap; not a production pack owner."""

    def __init__(self, rig: ManagementRig, deadline_ns: int, *, pause: bool) -> None:
        self.rig, self.deadline_ns, self.pause = rig, deadline_ns, pause
        self.entered, self.release = threading.Event(), threading.Event()
        self.native = RetainedJob[BrainJob](rig.clock, wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        self.prepared: BrainJob | None = None

    async def prepare(
        self, batch: ReviewBatch, horizon: ManagementOperationHorizonV1
    ) -> BrainJob | None:
        assert batch.operation_horizon == horizon

        def read() -> BrainJob:
            self.entered.set()
            if self.pause and not self.release.wait(WAIT_S):
                raise TimeoutError("functional preparation release missing")
            base = _job(batch)
            assert isinstance(base.request, ManagementCallRequest)
            assert base.management is not None
            template = management_job(self.rig.clock, self.rig.connected.account)
            request = ManagementCallRequest.model_validate(
                {
                    **base.request.model_dump(mode="python"),
                    "account_id": template.request.account_id,
                    "model_id": template.request.model_id,
                },
                strict=True,
            )
            return replace(
                base,
                request=request,
                management=PreparedManagementContext(
                    request, base.management.pack, operation_horizon=horizon
                ),
            )

        self.native.start(read, deadline_ns=self.deadline_ns)
        try:
            self.prepared = await self.native.quiesce()
            return self.prepared
        finally:
            await self.native.reap()

    async def started(self) -> None:
        assert await asyncio.to_thread(self.entered.wait, WAIT_S)


class _HoldIntake:
    """Test observer only. It supplies no Core receipt, effect or queue completion."""

    def __init__(self) -> None:
        self.seen: list[ManagementReviewDelivery] = []

    async def deliver(self, delivery: ManagementReviewDelivery) -> None:
        self.seen.append(delivery)


@dataclass(frozen=True)
class _Case:
    owner: NativePaperManagementReviews
    core: NativeManagementJournalOwner
    context: _NativeContext
    intake: _HoldIntake
    horizon: ManagementOperationHorizonV1
    deadline_ns: int
    writer_pause: _Pause | None


@asynccontextmanager
async def _case(
    directory: Path,
    rig: ManagementRig,
    monkeypatch: pytest.MonkeyPatch,
    stage: Literal["prepare", "prepared", "submitted"],
) -> AsyncIterator[_Case]:
    deadline = rig.clock.monotonic_ns() + WAIT_NS  # Functional observation, never an AI cap.
    async with _runtime(
        directory / "core", rig.clock, identity_factory=lambda _writer: status_data._IdentityData()
    ) as (core, _store, writer):
        management, _port = _logical(core, deadline)
        await management.open(_trade(), journal_deadline_ns=deadline)
        identity = await writer.run(lambda _handle: core._measured_identity())
        horizon = ManagementOperationHorizonV1(
            original_request_ref="normal-review:lifetime:1",
            issued_utc_ns=rig.clock.now_utc_ns(),
            deadline_utc_ns=rig.clock.now_utc_ns() + CALL_WINDOW_NS,
            issued_mono_ns=rig.clock.monotonic_ns(),
            deadline_mono_ns=rig.clock.monotonic_ns() + CALL_WINDOW_NS,
            boot_id=identity.boot_id,
            time_namespace=identity.time_namespace,
        )
        context, intake = _NativeContext(rig, deadline, pause=stage == "prepare"), _HoldIntake()
        owner = NativePaperManagementReviews(
            core=core,
            management=management,
            brain=rig.runtime,
            exchange_clock=legacy._Clock(),
            settings=build_settings(valid_bootstrap()),
            facts=_FactsData(),
            contexts=context,
            intake=intake,
        )
        pause = _Pause(monkeypatch, writer, "after", skip=2) if stage == "prepared" else None
        try:
            yield _Case(owner, core, context, intake, horizon, deadline, pause)
        finally:
            context.release.set()
            if pause is not None:
                pause.release.set()
            try:
                await owner.close(journal_deadline_ns=deadline)
            finally:
                await context.native.reap()
                await management.close()


def _hold(job: BrainJob) -> str:
    request = job.request
    assert isinstance(request, ManagementCallRequest)
    return canonical_bytes(
        {
            "schema": "review.v2",
            "pack_ref": request.pack_ref,
            "positions": [
                {
                    "trade_ref": row.trade_ref,
                    "state_ver": row.state_ver,
                    "action": "HOLD",
                    "reduce_fraction": "0",
                    "stop_price": "NONE",
                    "trail_callback_pct": "NONE",
                    "reason": "THESIS_INVALIDATED",
                    "data_used": [],
                }
                for row in request.scope.positions
            ],
        }
    ).decode("ascii")


async def _answer_if_called(rig: ManagementRig, context: _NativeContext) -> None:
    frame = await rig.frame()
    job = context.prepared
    assert job is not None
    assert frame.request == job.request
    await rig.runtime.receive_completion(rig.connected.session, rig.answer(job, _hold(job)))


async def _finish_test(
    rig: ManagementRig,
    case: _Case,
    tick: asyncio.Task[ReviewBatch | None],
    closing: asyncio.Task[None] | None,
    responder: asyncio.Task[None] | None = None,
) -> None:
    """The test owns this rig; always resolve/reap its actual children and errors."""
    case.context.release.set()
    if case.writer_pause is not None:
        case.writer_pause.release.set()
    errors: list[BaseException] = []
    try:
        await rig.runtime.close()
    except BaseException as failure:  # noqa: BLE001 -- Aggregate real cleanup failures after joining all owned children.
        errors.append(failure)
    if responder is not None:
        responder.cancel()
        try:
            await responder
        except asyncio.CancelledError:
            pass  # Only the test's peer wait is intentionally cancelled.
        except BaseException as failure:  # noqa: BLE001 -- The peer's actual failure remains visible in the aggregate.
            errors.append(failure)
    tasks: tuple[asyncio.Task[object], ...] = (tick,) if closing is None else (tick, closing)
    results = await asyncio.gather(*tasks, return_exceptions=True)
    errors.extend(result for result in results if isinstance(result, BaseException))
    if errors:
        raise BaseExceptionGroup("actual review test-owned cleanup failed", errors)


def _for_request(rows: tuple[JournalEntry, ...], request_id: str) -> tuple[JournalEntry, ...]:
    return tuple(row for row in rows if getattr(row.record, "request_id", None) == request_id)


@pytest.mark.parametrize("stage", ["prepare", "prepared"])
@pytest.mark.parametrize("cancel_close", [False, True])
def test_close_quiesces_actual_preparation_or_prepared_full_before_any_p9_request(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: Literal["prepare", "prepared"],
    cancel_close: bool,
) -> None:
    monkeypatch.setattr(brain_cases, "ManualClock", BracketClockData)

    async def scenario() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            assert rig.runtime.available
            async with _case(tmp_path, rig, monkeypatch, stage) as case:
                before_hour = rig.runtime.budget.view(rig.connected.session.provider_id).hour
                tick = asyncio.create_task(
                    case.owner.tick(
                        operation_horizon=case.horizon, journal_deadline_ns=case.deadline_ns
                    )
                )
                responder = asyncio.create_task(_answer_if_called(rig, case.context))
                closing: asyncio.Task[None] | None = None
                try:
                    if case.writer_pause is not None:
                        await case.writer_pause.started()
                    else:
                        await case.context.started()
                    entered = asyncio.Event()

                    async def close() -> None:
                        entered.set()
                        await case.owner.close(journal_deadline_ns=case.deadline_ns)

                    closing = asyncio.create_task(close())
                    await entered.wait()
                    if cancel_close:
                        closing.cancel()
                        await asyncio.sleep(0)
                        closing.cancel()
                    case.context.release.set()
                    if case.writer_pause is not None:
                        case.writer_pause.release.set()
                    await asyncio.wait_for(closing, WAIT_S)
                    await asyncio.wait_for(tick, WAIT_S)
                    job = case.context.prepared
                    assert job is not None
                    assert not _for_request(rig.journal.replay(), job.request.request_id)
                    assert rig.channel.sent.empty()
                    assert (
                        rig.runtime.budget.view(rig.connected.session.provider_id).hour
                        == before_hour
                    )
                    assert case.context.native.physical_reaped
                    assert case.core.release_ready
                    assert rig.runtime.available
                finally:
                    await _finish_test(rig, case, tick, closing, responder)

    asyncio.run(scenario())


def test_submitted_call_remains_owned_and_collected_during_close(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(brain_cases, "ManualClock", BracketClockData)

    async def scenario() -> None:
        async with (
            management_runtime(tmp_path, owned_status_files) as rig,
            _case(tmp_path, rig, monkeypatch, "submitted") as case,
        ):
            tick = asyncio.create_task(
                case.owner.tick(
                    operation_horizon=case.horizon, journal_deadline_ns=case.deadline_ns
                )
            )
            frame = await rig.frame()
            job = case.context.prepared
            assert job is not None
            assert frame.request == job.request
            original = case.owner._original
            assert original is not None
            original_future = original.future
            before = _for_request(rig.journal.replay(), job.request.request_id)
            assert any(isinstance(row.record, ManagementReviewRecord) for row in before)
            assert any(isinstance(row.record, AiDispatchRecordV2) for row in before)
            assert any(isinstance(row.record, AiInvocationRecordV3) for row in before)
            entered = asyncio.Event()

            async def close() -> None:
                entered.set()
                await case.owner.close(journal_deadline_ns=case.deadline_ns)

            closing = asyncio.create_task(close())
            try:
                await entered.wait()
                assert rig.runtime.budget.view(rig.connected.session.provider_id).in_flight == 1
                receipt = await rig.runtime.receive_completion(
                    rig.connected.session, rig.answer(job, _hold(job))
                )
                assert receipt is not None
                await asyncio.wait_for(closing, WAIT_S)
                assert await asyncio.wait_for(tick, WAIT_S) is not None
                assert await asyncio.shield(original_future) is receipt
                assert len(case.intake.seen) == 1
                delivery = case.intake.seen[0]
                assert delivery.result_record_hash == receipt.journal_hash
                assert delivery.operation_horizon == case.horizon
                after = _for_request(rig.journal.replay(), job.request.request_id)
                assert sum(isinstance(row.record, ManagementReviewRecord) for row in after) == 1
                assert sum(isinstance(row.record, AiDispatchRecordV2) for row in after) == 1
                assert sum(isinstance(row.record, AiInvocationRecordV3) for row in after) == 1
                assert case.core.release_ready
                assert rig.runtime.available
                assert rig.channel.sent.empty()
            finally:
                await _finish_test(rig, case, tick, closing)

    asyncio.run(scenario())


def test_cancelled_original_observer_retains_one_operation_and_foreign_callers_are_busy(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(brain_cases, "ManualClock", BracketClockData)

    async def scenario() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            assert rig.runtime.available
            async with _case(tmp_path, rig, monkeypatch, "prepare") as case:
                rejoined = asyncio.Event()
                foreign = ManagementOperationHorizonV1.model_validate(
                    {
                        **case.horizon.model_dump(mode="python"),
                        "original_request_ref": "normal-review:lifetime:foreign",
                    },
                    strict=True,
                )

                async def original() -> ReviewBatch | None:
                    try:
                        return await case.owner.tick(
                            operation_horizon=case.horizon, journal_deadline_ns=case.deadline_ns
                        )
                    except asyncio.CancelledError:
                        with pytest.raises(NativeManagementBusyError):
                            await case.owner.tick(
                                operation_horizon=foreign, journal_deadline_ns=case.deadline_ns
                            )
                        rejoined.set()
                        return await case.owner.tick(
                            operation_horizon=case.horizon, journal_deadline_ns=case.deadline_ns
                        )

                tick = asyncio.create_task(original())
                closing: asyncio.Task[None] | None = None
                try:
                    await case.context.started()
                    with pytest.raises(NativeManagementBusyError):
                        await case.owner.tick(
                            operation_horizon=case.horizon, journal_deadline_ns=case.deadline_ns
                        )
                    tick.cancel()
                    await asyncio.wait_for(rejoined.wait(), WAIT_S)
                    entered = asyncio.Event()

                    async def close() -> None:
                        entered.set()
                        await case.owner.close(journal_deadline_ns=case.deadline_ns)

                    closing = asyncio.create_task(close())
                    await entered.wait()
                    case.context.release.set()
                    await asyncio.wait_for(closing, WAIT_S)
                    assert await asyncio.wait_for(tick, WAIT_S) is None
                    assert case.context.native.physical_reaped
                    job = case.context.prepared
                    assert job is not None
                    assert not _for_request(rig.journal.replay(), job.request.request_id)
                    assert rig.channel.sent.empty()
                    assert case.core.release_ready
                finally:
                    await _finish_test(rig, case, tick, closing)

    asyncio.run(scenario())
