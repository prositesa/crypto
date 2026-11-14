"""Actual native financial owners; business/settings/deadline facts DATA.

Real report-key registration required; no sender/LIVE/authenticated shim lease.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from decimal import Decimal
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_native_oms_outcome import (
    assert_current,
    financial_count,
    native_fill_rig,
    partial,
)
from tests.unit.execution.test_oms import outbox
from tests.unit.execution.test_oms_fills import event_copy, fill_count
from tests.unit.execution.test_order_table import native
from tests.unit.service.test_app import settings_at
from trader.execution.oms import OmsConflictError
from trader.sys.service.financial_owner import FinancialOwner
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_native_oms_outcome import NativeFillRig


# Functional rig: the fill's caller deadline is not under test here (PR139 rule; train 5 full gate
# TRAIN5R-dc3e7f6ee run-0001 leg A timed out at 1 s under load while leg B and the router passed).
PATIENT_DEADLINE_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def native_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    return directory


def assert_empty(owner: FinancialOwner) -> None:
    assert not owner.uncollected
    assert not owner.pending


def assert_no_effect(current: NativeFillRig, before: int, events: object) -> None:
    assert financial_count(current) == before
    assert outbox(current.fill) == events
    assert fill_count(current.fill) == 0
    assert_current(current)


@pytest.mark.parametrize(
    ("fault", "action"),
    [("native_conflict", "fill"), ("expired_deadline", "fill"), ("expired_deadline", "outcome")],
)
def test_refusal_has_no_effect_and_retains_native_error_or_expired_admission_semantics(  # noqa: PLR0915 - Whole original lifecycle and no-effect oracles retained.
    tmp_path: Path,
    fault: str,
    action: str,
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    with native_fill_rig(native_directory(tmp_path)) as current:
        before, events = financial_count(current), outbox(current.fill)
        bad = replace(current.fill.order, quantity=current.fill.order.quantity + Decimal(1))
        owners: list[FinancialOwner] = []

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            owners.append(owner)
            now = current.risk.runtime.clock.monotonic_ns()
            deadline = now + 10_000_000_000 if fault == "native_conflict" else now
            try:
                if fault == "native_conflict":
                    evidence = partial(current)
                    assert evidence.event is not None
                    evidence = replace(
                        evidence,
                        event=event_copy(evidence.event, original_quantity=bad.quantity),
                    )
                    with pytest.raises(OmsConflictError):
                        await owner.fill(
                            current.fill.dispatch.key, bad, evidence, deadline_ns=deadline
                        )
                    assert owner.last_error == "OmsConflictError"
                    assert_empty(owner)
                    with pytest.raises(RuntimeError, match="FAILED"):
                        await owner.fill(
                            current.fill.dispatch.key,
                            current.fill.order,
                            partial(current),
                            deadline_ns=deadline,
                        )
                else:
                    with pytest.raises(TimeoutError, match="DEADLINE_EXPIRED"):
                        await owner.fill(
                            current.fill.dispatch.key,
                            current.fill.order,
                            partial(current),
                            deadline_ns=deadline,
                        )
                    assert_empty(owner)
                    assert owner.last_error is None
                    assert_no_effect(current, before, events)
                    method = owner.fill if action == "fill" else owner.outcome
                    evidence = (
                        partial(current)
                        if action == "fill"
                        else native(
                            current.fill.order, OrderStatus.CANCELED, Decimal(0), exchange_ms=1200
                        )
                    )
                    result = await method(
                        current.fill.dispatch.key,
                        current.fill.order,
                        evidence,
                        deadline_ns=now + 10_000_000_000,
                    )
                    assert not result.duplicate
                    assert result.order.state is (
                        OrderState.PARTIALLY_FILLED if action == "fill" else OrderState.CANCELED
                    )
                assert await owner.close(deadline_ns=deadline) is None
                assert await owner.close(deadline_ns=deadline) is None
                assert owner.release_ready
            finally:
                await owner.quiesce()

        try:
            asyncio.run(case())
        finally:
            for owner in owners:
                owner._jobs._pool.shutdown(wait=True, cancel_futures=False)
        added = int(fault == "expired_deadline")
        assert financial_count(current) == before + added
        if added:
            assert len(outbox(current.fill)) == len(events) + 1
        else:
            assert outbox(current.fill) == events
        assert fill_count(current.fill) == int(added and action == "fill")
        assert_current(current)


def test_job_expiring_before_worker_start_never_calls_original_publication(tmp_path: Path) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    with native_fill_rig(native_directory(tmp_path)) as current:
        before, events = financial_count(current), outbox(current.fill)
        clock = current.risk.runtime.clock
        assert isinstance(clock, ManualClock)
        release = Event()
        owners: list[FinancialOwner] = []

        def delay_worker() -> None:
            assert release.wait(15), "test must release worker queue DATA barrier"

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            owners.append(owner)
            delayed = owner._jobs._pool.submit(delay_worker)
            pending = asyncio.create_task(
                owner.fill(
                    current.fill.dispatch.key,
                    current.fill.order,
                    partial(current),
                    deadline_ns=clock.monotonic_ns() + 100_000_000,
                )
            )
            try:
                await asyncio.sleep(0)
                assert owner.uncollected
                clock.advance_ns(100_000_000)
                release.set()
                with pytest.raises(TimeoutError, match="RETAINED_DEADLINE_EXPIRED"):
                    await pending
                assert delayed.done()
                assert owner.last_error == "TimeoutError"
                assert_empty(owner)
                assert await owner.close(deadline_ns=clock.monotonic_ns() + 1_000_000_000) is None
                assert owner.release_ready
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)
                await owner.close(deadline_ns=clock.monotonic_ns() + 1_000_000_000)

        try:
            asyncio.run(case())
        finally:
            release.set()
            for owner in owners:
                owner._jobs._pool.shutdown(wait=True, cancel_futures=False)
        assert_no_effect(current, before, events)


@pytest.mark.parametrize("foreign", ["store", "financial", "publication"])
def test_facade_refuses_actual_foreign_native_owner_without_any_financial_effect(
    tmp_path: Path,
    foreign: str,
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    other_path = tmp_path / "other"
    other_path.mkdir(mode=0o700)
    with (
        native_fill_rig(native_directory(tmp_path)) as current,
        native_fill_rig(other_path) as other,
    ):
        before = financial_count(current), financial_count(other)

        async def case() -> None:
            with pytest.raises(ValueError, match="FINANCIAL_BORROWED_BINDING_CHANGED"):
                FinancialOwner(
                    config,
                    other.risk.runtime if foreign == "store" else current.risk.runtime,
                    other.risk.durable if foreign == "financial" else current.risk.durable,
                    other.publisher if foreign == "publication" else current.publisher,
                )

        asyncio.run(case())
        assert (financial_count(current), financial_count(other)) == before
        assert fill_count(current.fill) == fill_count(other.fill) == 0
        assert_current(current)
        assert_current(other)


def test_public_physical_reap_finishes_original_callback_before_borrowed_store_disposal(
    tmp_path: Path,
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    with native_fill_rig(native_directory(tmp_path)) as current:
        before = financial_count(current)

        async def case() -> None:
            owner = FinancialOwner(
                config, current.risk.runtime, current.risk.durable, current.publisher
            )
            result = await owner.fill(
                current.fill.dispatch.key,
                current.fill.order,
                partial(current),
                deadline_ns=current.risk.runtime.clock.monotonic_ns() + PATIENT_DEADLINE_NS,
            )
            assert result.order.state is OrderState.PARTIALLY_FILLED
            before_reap = owner.physical_reaped
            assert not before_reap
            await owner.reap()
            assert owner.physical_reaped
            assert owner.release_ready
            assert current.risk.runtime.core_writer is current.fill.journal.owner

        asyncio.run(case())
        assert financial_count(current) == before + 1
        assert fill_count(current.fill) == 1
        assert_current(current)
