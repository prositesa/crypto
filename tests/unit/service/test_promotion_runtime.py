"""Original Core attachment and reducing-fence DATA; no paired HUMAN acceptance.

The explicit small allocations below only exercise memory construction. They
are not production defaults or sufficient bounds for any actual LAB delivery.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import FrozenInstanceError, replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_composition import runtime
from trader.learn.promote.models import INT64_MAX
from trader.learn.promote.original_owners import OriginalPromotionOwners
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader.sys.service.promotion_revocation import PromotionDrainHeldError, PromotionRevokedError
from trader.sys.service.promotion_runtime import PromotionReadAllocation, PromotionServiceOwner
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from trader.store.runtime import ExecutionStoreRuntime
    from trader_domain.promotion_approval import (
        ApprovalAdmissionRecord,
        ApprovalIntent,
    )

__all__ = ["runtime"]
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Core ownership")
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
COMPONENT_RECORD_BOUND = 127
DEVICE = "a" * 64


def allocation() -> PromotionReadAllocation:
    return PromotionReadAllocation(
        max_definition_bytes=1,
        max_audit_rows=1,
        max_origin_records=COMPONENT_RECORD_BOUND,
        max_origin_bytes=1,
    )


async def bounded(operation: Awaitable[None]) -> None:
    async with asyncio.timeout(WAIT):
        await operation


@pytest.mark.parametrize(
    "field",
    ["max_definition_bytes", "max_audit_rows", "max_origin_records", "max_origin_bytes"],
)
@pytest.mark.parametrize("value", [True, 1.0, "1", None])
def test_allocations_require_native_integer_units(field: str, value: object) -> None:
    with pytest.raises(TypeError, match="READ_ALLOCATION_INTEGER_REQUIRED"):
        # Cast only crosses the intentionally malformed test input boundary; it
        # performs no conversion before the original runtime validation.
        replace(allocation(), **{field: cast("int", value)})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_definition_bytes", 0),
        ("max_audit_rows", 0),
        ("max_origin_records", -1),
        ("max_origin_bytes", 0),
        ("max_definition_bytes", INT64_MAX + 1),
        ("max_audit_rows", INT64_MAX + 1),
        ("max_origin_records", INT64_MAX + 1),
        ("max_origin_bytes", INT64_MAX + 1),
    ],
)
def test_allocations_refuse_invalid_extents(field: str, value: int) -> None:
    with pytest.raises(ValueError, match="READ_ALLOCATION_OUT_OF_RANGE"):
        replace(allocation(), **{field: value})


def test_allocation_is_immutable_and_zero_records_is_explicit() -> None:
    value = replace(allocation(), max_origin_records=0)
    assert value.max_origin_records == 0
    field = "max_origin_records"
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, 1)


def head(store: ExecutionStoreRuntime) -> int:
    return store.core_writer.call(
        lambda writer: AuditLog(writer, store.clock).head().sequence,
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_constructor_and_attach_only_borrow_same_writer_without_job_or_audit(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer, before = runtime.core_writer, head(runtime)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("promotion service construction submitted a Store job")

    with monkeypatch.context() as patch:
        patch.setattr(WriterThread, "call", forbidden)
        patch.setattr(WriterThread, "run", forbidden)
        service = PromotionServiceOwner(runtime.clock, lambda: None, allocation=allocation())
        initial_runtime, initial_approvals, initial_catalogue = (
            service.runtime,
            service.approvals,
            service.catalogue,
        )
        assert initial_runtime is None
        assert initial_approvals is None
        assert initial_catalogue is None
        attached = service.attach(writer)
    assert service.runtime is attached
    assert service.approvals is attached.approvals
    assert service.catalogue is attached.catalogue
    assert attached.owner is writer
    assert attached.clock is service.clock is runtime.clock
    assert service.handler.publisher is service.publisher
    assert service.publisher.clock is service.revocations.clock is runtime.clock
    assert service.handler.revocations is service.revocations
    assert service.handler.native_pairing is service.native_pairing
    assert service.handler.pairing is None
    owners = attached.desk.owners
    assert isinstance(owners, OriginalPromotionOwners)
    assert owners.max_origin_records == COMPONENT_RECORD_BOUND
    assert owners.max_origin_bytes == 1
    assert owners.strategies.max_definition_bytes == 1
    assert owners.policies.max_audit_rows == 1
    assert head(runtime) == before
    asyncio.run(service.close())
    assert not writer.closed
    assert runtime.core_writer is writer
    assert head(runtime) == before


def test_attach_refuses_duplicate_and_actual_replacement_owner(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    directory = tmp_path / "other-core"
    directory.mkdir(mode=0o700)
    other = WriterThread(
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), runtime.clock
    )
    service = PromotionServiceOwner(runtime.clock, lambda: None, allocation=allocation())
    try:
        first = service.attach(runtime.core_writer)
        for owner in (runtime.core_writer, other):
            with pytest.raises(RuntimeError, match="ALREADY_ATTACHED"):
                service.attach(owner)
        assert service.runtime is first
        assert not other.closed
    finally:
        asyncio.run(service.close())
        other.close()


def test_attach_refuses_clock_replacement_and_closed_original_writer(
    runtime: ExecutionStoreRuntime,
) -> None:
    writer = runtime.core_writer
    wrong = PromotionServiceOwner(
        ManualClock(runtime.clock.now_utc_ns()), lambda: None, allocation=allocation()
    )
    service = PromotionServiceOwner(runtime.clock, lambda: None, allocation=allocation())
    try:
        with pytest.raises(ValueError, match="ORIGINAL_CLOCK_REQUIRED"):
            wrong.attach(writer)
        assert wrong.runtime is None
        runtime.close()
        with pytest.raises(WriterClosedError, match="WRITER_CLOSED"):
            service.attach(writer)
        assert service.runtime is None
    finally:
        asyncio.run(wrong.close())
        asyncio.run(service.close())


def test_concurrent_native_jobs_can_only_attach_one_original_runtime(
    runtime: ExecutionStoreRuntime,
) -> None:
    async def case() -> None:
        service = PromotionServiceOwner(runtime.clock, lambda: None, allocation=allocation())
        try:
            results = await asyncio.gather(
                asyncio.to_thread(service.attach, runtime.core_writer),
                asyncio.to_thread(service.attach, runtime.core_writer),
                return_exceptions=True,
            )
            attached = [value for value in results if not isinstance(value, BaseException)]
            failures = [value for value in results if isinstance(value, BaseException)]
            assert len(attached) == len(failures) == 1
            assert attached[0] is service.runtime
            assert attached[0].owner is runtime.core_writer
            assert isinstance(failures[0], RuntimeError)
            assert "ALREADY_ATTACHED" in str(failures[0])
        finally:
            await service.close()
        assert not runtime.core_writer.closed

    asyncio.run(bounded(case()))


class UntouchedAdmission:
    """Missing-API control DATA; not an original paired admission."""

    @property
    def intent(self) -> ApprovalIntent:
        pytest.fail("missing current API touched admission intent")

    @property
    def deadline_ns(self) -> int:
        pytest.fail("missing current API touched admission deadline")

    def recheck(self) -> None:
        pytest.fail("missing current API checked admission")

    def observed(self) -> ApprovalAdmissionRecord:
        pytest.fail("missing current API consumed admission")


def test_missing_actual_current_api_stays_missing() -> None:
    async def case() -> None:
        service = PromotionServiceOwner(ManualClock(0), lambda: None, allocation=allocation())
        try:
            assert await service.publisher.publish(UntouchedAdmission()) is None
        finally:
            await service.close()

    asyncio.run(bounded(case()))


def test_rotation_and_shutdown_use_same_handler_fence() -> None:
    async def case() -> None:
        clock = ManualClock(0)
        service = PromotionServiceOwner(clock, lambda: None, allocation=allocation())
        entered = {revision: asyncio.Event() for revision in (1, 2)}
        stopped = {revision: asyncio.Event() for revision in (1, 2)}

        async def effect(revision: int) -> None:
            lease = service.handler.revocations.admit(DEVICE, custody_revision=revision)
            entered[revision].set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                stopped[revision].set()
            finally:
                lease.close()

        effects = [asyncio.create_task(effect(revision)) for revision in (1, 2)]
        try:
            await asyncio.gather(*(event.wait() for event in entered.values()))
            await service.revocations.drain_before(DEVICE, 1, deadline_ns=WAIT_NS)
            assert stopped[1].is_set()
            assert not stopped[2].is_set()
            await service.close()
            assert stopped[2].is_set()
            assert all(task.done() for task in effects)
            with pytest.raises(PromotionRevokedError):
                service.handler.revocations.admit(DEVICE, custody_revision=2)
        finally:
            await service.close()
            await asyncio.gather(*effects, return_exceptions=True)

    asyncio.run(bounded(case()))


async def retained_effect(
    service: PromotionServiceOwner,
    entered: asyncio.Event,
    cancelled: asyncio.Event,
    release: asyncio.Event,
    failure: RuntimeError | None,
) -> None:
    lease = service.handler.revocations.admit(DEVICE, custody_revision=1)
    entered.set()
    try:
        await release.wait()
    except asyncio.CancelledError:
        cancelled.set()
        await release.wait()
        if failure is not None:
            raise failure from None
    finally:
        lease.close()


@pytest.mark.parametrize("fail", [False, True], ids=["settled", "visible-cleanup-error"])
def test_close_joins_retained_fence_after_observer_cancellation(
    runtime: ExecutionStoreRuntime, *, fail: bool
) -> None:
    async def case() -> None:
        service = PromotionServiceOwner(runtime.clock, lambda: None, allocation=allocation())
        service.attach(runtime.core_writer)
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        failure = RuntimeError("declared effect cleanup failure")
        active = asyncio.create_task(
            retained_effect(service, entered, cancelled, release, failure if fail else None)
        )
        closing: asyncio.Task[None] | None = None
        try:
            await entered.wait()
            closing = asyncio.create_task(service.close())
            await cancelled.wait()
            closing.cancel()
            turn = asyncio.Event()
            asyncio.get_running_loop().call_soon(turn.set)
            await turn.wait()
            assert not closing.done()
            assert service.revocations.debt
            assert not runtime.core_writer.closed
            with pytest.raises(RuntimeError, match="CLOSING"):
                service.attach(runtime.core_writer)
            release.set()
            if fail:
                with pytest.raises(PromotionDrainHeldError) as original:
                    await closing
                assert original.value.__cause__ is failure
                with pytest.raises(PromotionDrainHeldError) as retained:
                    await service.close()
                assert retained.value is original.value
                assert service.revocations.debt
            else:
                with pytest.raises(asyncio.CancelledError):
                    await closing
                await service.close()
                assert not service.revocations.debt
            assert active.done()
            assert not runtime.core_writer.closed
        finally:
            release.set()
            if closing is not None:
                await asyncio.gather(closing, return_exceptions=True)
            await asyncio.gather(active, return_exceptions=True)

    asyncio.run(bounded(case()))
