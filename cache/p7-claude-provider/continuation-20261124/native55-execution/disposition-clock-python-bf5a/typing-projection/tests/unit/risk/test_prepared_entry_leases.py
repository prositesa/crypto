"""Actual native owner admission lifetimes, without module-shared mutable leases."""

import asyncio
from pathlib import Path
from threading import Lock

import pytest

from tests.unit.execution.test_native_tx1 import counts, dispatch_data, publication
from tests.unit.execution.test_reservations_handoff import handoff_rig
from trader.risk.memory_store import InvalidCommit
from trader.risk.prepared import EntryCommitted


def test_real_native_publication_lease_expires_after_its_actual_scope(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)

        async def run() -> None:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                result = service.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)
                assert prepared.answer == result.receipt.answer
            with pytest.raises(InvalidCommit, match="lease or owner changed"):
                service.commit(prepared, result.dispatch)

        asyncio.run(run())
        assert counts(current)[2:5] == (1, 1, 1)
        assert current.durable.is_durable() is True


def test_separate_actual_owners_keep_independent_live_preparation_lifetimes(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        first = publication(one)
        second = publication(two)
        assert one.durable.repository._entry_leases is not two.durable.repository._entry_leases
        assert (
            one.durable.repository._entry_lease_lock is not two.durable.repository._entry_lease_lock
        )

        async def run() -> None:
            async with one.engine.prepare_entry(one.world.intents[0]) as a:
                async with two.engine.prepare_entry(two.world.intents[0]) as b:
                    assert a.answer.approval is not None
                    assert b.answer.approval is not None
                with pytest.raises(InvalidCommit, match="lease or owner changed"):
                    second.commit(b, None)
                # Ending a different real owner's lease cannot end this one.
                result = first.commit(a, dispatch_data(a))
                assert isinstance(result, EntryCommitted)

        asyncio.run(run())
        assert counts(one)[2:5] == (1, 1, 1)
        assert counts(two)[2:5] == (0, 0, 0)


@pytest.mark.parametrize("field", ["registry", "lock"])
def test_replaced_owner_registry_is_refused_and_original_registry_is_cleaned(
    tmp_path: Path, field: str
) -> None:
    with handoff_rig(tmp_path) as current:
        repository = current.durable.repository
        original_registry = repository._entry_leases
        original_lock = repository._entry_lease_lock
        service = publication(current)
        before = counts(current)

        async def run() -> None:
            try:
                async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                    record = dispatch_data(prepared)
                    if field == "registry":
                        repository._entry_leases = set(original_registry)
                    else:
                        repository._entry_lease_lock = Lock()
                    with pytest.raises(InvalidCommit, match="lease registry owner changed"):
                        service.commit(prepared, record)
                assert not original_registry
            finally:
                repository._entry_leases = original_registry
                repository._entry_lease_lock = original_lock

        asyncio.run(run())
        assert counts(current) == before
        assert current.durable.is_durable() is True


@pytest.mark.parametrize("caller", ["task", "thread"])
def test_foreign_task_and_thread_cannot_publish_an_active_actual_owner_lease(
    tmp_path: Path, caller: str
) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)
        before = counts(current)

        async def run() -> None:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                record = dispatch_data(prepared)

                async def foreign() -> None:
                    with pytest.raises(InvalidCommit, match="lease or owner changed"):
                        service.commit(prepared, record)

                if caller == "task":
                    await asyncio.create_task(foreign())
                else:
                    await asyncio.to_thread(lambda: asyncio.run(foreign()))
                # Its real issuing task remains live after the foreign refusal.
                assert prepared.answer.approval is not None

        asyncio.run(run())
        assert counts(current) == before
        assert not current.durable.repository._entry_leases


def test_cancelled_admission_retires_only_its_actual_native_owner_lease(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        service = publication(current)

        async def run() -> None:
            entered = asyncio.Event()
            parked = asyncio.Event()

            async def cancelled() -> None:
                async with current.engine.prepare_entry(current.world.intents[0]):
                    entered.set()
                    await parked.wait()

            task = asyncio.create_task(cancelled())
            await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert not current.durable.repository._entry_leases
            # A real successor is usable; cancellation retained no ghost token.
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                result = service.commit(prepared, dispatch_data(prepared))
                assert isinstance(result, EntryCommitted)

        asyncio.run(run())
        assert counts(current)[2:5] == (1, 1, 1)
        assert current.durable.is_durable() is True
