"""Actual native Core/PAPER borrower construction; explicit UNITDATA resources.

The original complete PAPER fixture owns its service, network peers and Store.
These controls borrow that genuine observed runtime; they do not claim early
ENTRY injection, calibrated production resources, HUMAN policy or a phase pass.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_learning_runtime import publish
from tests.unit.service.test_default_paper_execution import _owner_case
from tests.unit.service.test_learning_resources import entry_allocation
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.learning import NativeLearningOwner
from trader.sys.service.learning_resources import (
    NativeLearningResources,
    NativeLearningUnavailableError,
)
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.learn.runtime import LearningBatch

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _resources() -> NativeLearningResources:
    # Functional test allocation only; never a product fallback or measured allowance.
    return NativeLearningResources(
        entry_used=entry_allocation(), budget_ms=FUNCTIONAL_JOURNAL_WAIT_MS, batch_limit=4
    )


def test_missing_profile_does_not_create_an_entry_or_worker_on_unopened_core() -> None:
    async def case() -> None:
        store = ExecutionStoreRuntime(
            ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            with pytest.raises(
                NativeLearningUnavailableError, match="RESOURCE_PROFILE_UNAVAILABLE"
            ):
                NativeLearningOwner(
                    store,
                    None,
                    policies=None,
                    autopsy_owner=None,
                    adapt_book=None,
                    on_batch=lambda _batch: None,
                )
            assert store.health_snapshot() is None
        finally:
            await asyncio.to_thread(store.close)

    asyncio.run(case())


def test_actual_core_binds_original_entry_graph_before_paper_exists(tmp_path: Path) -> None:
    async def case() -> None:
        store = ExecutionStoreRuntime(
            ManualClock(100), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            await asyncio.to_thread(
                store.open_writer, core_database_settings(tmp_path), wait_for_dead_holder=True
            )
            profile = _resources()
            owner = NativeLearningOwner(
                store,
                profile,
                policies=None,
                autopsy_owner=None,
                adapt_book=None,
                on_batch=lambda _batch: None,
            )
            snapshot = store.health_snapshot()
            assert snapshot is not None
            assert snapshot[3] is None
            assert owner.core is snapshot[1]
            assert owner.entry_used.repository.owner is snapshot[1]
            assert owner.entry_used.allocation == profile.entry_used
            await owner.close()
            assert await snapshot[1].run(lambda writer: writer.query("SELECT 17")) == [(17,)]
        finally:
            await asyncio.to_thread(store.close)

    asyncio.run(case())


def test_genuine_paper_borrower_starts_original_worker_and_wakes_after_real_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def case() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (paper_service, _execution):
            paper_runtime = paper_service.runtime
            assert paper_runtime is not None
            store = paper_runtime.require_configuration_store()
            paper = paper_runtime.require_learning_source()
            batches: list[LearningBatch] = []
            processed = asyncio.Event()
            target: int | None = None

            def report(batch: LearningBatch) -> None:
                batches.append(batch)
                if target is not None and batch.training.through >= target:
                    processed.set()

            owner = NativeLearningOwner(
                store,
                _resources(),
                policies=None,
                autopsy_owner=None,
                adapt_book=None,
                on_batch=report,
            )
            worker = owner.start(paper_runtime)
            try:
                with pytest.raises(
                    NativeLearningUnavailableError, match="ALREADY_STARTED_OR_CLOSED"
                ):
                    owner.start(paper_runtime)
                _, target = await asyncio.to_thread(
                    publish, paper.owner, "UNIT_LEARNING_FACTORY_COMMIT", {"controlled": True}
                )
                owner.notify_after_commit()
                await asyncio.wait_for(processed.wait(), timeout=_WAIT_S)
                assert batches[-1].training.through == target
                assert owner.failure is None
            finally:
                await owner.close()
            assert worker.done()
            assert await paper.owner.run(lambda writer: writer.query("SELECT 17")) == [(17,)]
            assert await owner.core.run(lambda writer: writer.query("SELECT 19")) == [(19,)]

    asyncio.run(case())


def test_cancelled_close_observer_settles_original_borrower_before_provider_disposal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def case() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (paper_service, _execution):
            paper_runtime = paper_service.runtime
            assert paper_runtime is not None
            store = paper_runtime.require_configuration_store()
            observed = asyncio.Event()
            owner = NativeLearningOwner(
                store,
                _resources(),
                policies=None,
                autopsy_owner=None,
                adapt_book=None,
                on_batch=lambda _batch: observed.set(),
            )
            worker = owner.start(paper_runtime)
            release = asyncio.Event()
            closing: asyncio.Task[None] | None = None
            try:
                await asyncio.wait_for(observed.wait(), timeout=_WAIT_S)
                service = owner._service
                assert service is not None
                original = service.runtime.close
                entered = asyncio.Event()

                async def delayed_original() -> None:
                    entered.set()
                    await release.wait()
                    await original()

                monkeypatch.setattr(service.runtime, "close", delayed_original)
                closing = asyncio.create_task(owner.close())
                try:
                    await asyncio.wait_for(entered.wait(), timeout=_WAIT_S)
                    closing.cancel()
                    await asyncio.sleep(0)
                    assert not closing.done()
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await closing
                assert worker.done()
                assert await owner.core.run(lambda writer: writer.query("SELECT 23")) == [(23,)]
            finally:
                release.set()
                if closing is not None:
                    await asyncio.gather(closing, return_exceptions=True)
                await owner.close()

    asyncio.run(case())
