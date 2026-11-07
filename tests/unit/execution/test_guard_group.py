"""Actual original Guard scheduling over public fixture DATA, not native authority.

The second book binding is explicit scheduling DATA. No test qualifies a PAPER
writer, native restoration, Root identity, signing or a production factory.
"""

import asyncio
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e12_support import TRADE_ID, E12Rig, filled_rig
from trader.execution.guard import MAX_JOB_FAULTS, Guard, GuardJob, GuardJobKind
from trader.execution.protection import Cover, ProtectionDesk, ProtectionError, ProtectionStatus
from trader.sys.service.guard_group import GuardGroup
from trader.sys.venues.registry import GuardJobs
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueCapabilities, VenueScope

if TYPE_CHECKING:
    from trader.execution.protection import TradeBinding
    from trader_domain.clock import Clock
    from trader_domain.venue_models import VenueFill

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_completed_occurrence_reaches_overlap_observer_when_later_handler_is_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first_job, second_job = protect(first), protect(second)
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    calls: list[str] = []

    async def scenario() -> None:
        first_entered, finish_first, second_entered = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )

        async def first_handler(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            calls.append("first")
            first_entered.set()
            await finish_first.wait()
            return ProtectionStatus.VERIFIED

        async def second_handler(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            calls.append("second")
            second_entered.set()
            await asyncio.Event().wait()
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", first_handler)
        monkeypatch.setattr(second.guard.desk, "protect", second_handler)
        physical = asyncio.create_task(group.run_due())
        await asyncio.wait_for(first_entered.wait(), WAIT_S)
        observer = asyncio.create_task(first.guard.run_due())
        try:
            await asyncio.sleep(0)
            assert any(work.task is observer for work in first.guard.work_snapshot().active)
            finish_first.set()
            await asyncio.wait_for(second_entered.wait(), WAIT_S)
            physical.cancel()
            with pytest.raises(asyncio.CancelledError):
                await physical
            (result,) = await asyncio.wait_for(observer, WAIT_S)
            assert result.job is first_job
            assert result.status is ProtectionStatus.VERIFIED
            assert calls == ["first", "second"]
            assert first.guard.work_snapshot().uncertain == ()
            assert any(
                second_job is job
                for work in second.guard.work_snapshot().uncertain
                for job in work.jobs
            )
            assert await group.run_due() == ()
            assert calls == ["first", "second"]
            assert not group._coordinator._observers
        finally:
            physical.cancel()
            observer.cancel()
            await asyncio.gather(physical, observer, return_exceptions=True)

    asyncio.run(scenario())


def test_owner_change_during_handler_refuses_next_original_handler_and_retains_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group_for(rig, first, second)
    first_job, second_job = protect(first), protect(second)
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    calls: list[str] = []

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def first_handler(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            calls.append("first")
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        async def second_handler(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            calls.append("second")
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", first_handler)
        monkeypatch.setattr(second.guard.desk, "protect", second_handler)
        task = asyncio.create_task(first.guard.run_due())
        try:
            await asyncio.wait_for(entered.wait(), WAIT_S)
            monkeypatch.setattr(second.guard, "_writer", object())
            release.set()
            with pytest.raises(ProtectionError, match="GUARD_BATCH_OWNER_CHANGED"):
                await task
            assert calls == ["first"]
            assert first.guard.work_snapshot().uncertain == ()
            snapshot = second.guard.work_snapshot()
            assert snapshot.active == ()
            assert any(second_job is job for work in snapshot.uncertain for job in work.jobs)
            assert rig.executed("submit_algo") == []
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())


@dataclass(frozen=True)
class Owner:
    scope: VenueScope
    guard: Guard
    binding: "TradeBinding"


def owners() -> tuple[E12Rig, Owner, Owner]:
    rig = filled_rig()
    first = Guard(clock=rig.clock, desk=rig.desk, writer=rig.engine, keys=rig.keys)
    scope = VenueScope(
        book=RiskBook.PAPER,
        venue_id=rig.binding.trade.scope.venue_id,
        segment=rig.binding.trade.scope.segment,
    )
    assert rig.binding.trade.entry_client_ids == (rig.binding.trade.entry_client_id,)
    assert rig.binding.trade.closing_client_id is None
    assert rig.binding.trade.closing_order_id is None
    paper_entry = client_id(
        DispatchKey(rig.binding.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        ClientIdRole.ENT,
        BookLetter.PAPER,
        scope.segment,
        0,
    )
    binding = replace(
        rig.binding,
        trade=replace(
            rig.binding.trade,
            scope=scope,
            entry_client_id=paper_entry,
            entry_client_ids=(paper_entry,),
        ),
        capabilities=VenueCapabilities.model_validate(
            rig.binding.capabilities.model_dump(mode="python") | {"scope": scope}
        ),
    )
    desk = ProtectionDesk(clock=rig.clock, writer=rig.engine, reads=rig.venue, keys=rig.keys)
    second = Guard(clock=rig.clock, desk=desk, writer=rig.engine, keys=rig.keys)
    return rig, Owner(rig.binding.trade.scope, first, rig.binding), Owner(scope, second, binding)


def group_for(rig: E12Rig, first: Owner, second: Owner) -> GuardGroup:
    return GuardGroup(rig.clock, ((first.scope, first.guard), (second.scope, second.guard)))


def protect(owner: Owner) -> GuardJob:
    return GuardJob(kind=GuardJobKind.PROTECT, binding=owner.binding)


def test_group_borrows_every_original_owner_and_structurally_fits_registry() -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    assert isinstance(group, GuardJobs)
    assert group.clock is rig.clock
    assert group.children == ((first.scope, first.guard), (second.scope, second.guard))
    assert group.children[0][1] is first.guard
    assert group.children[1][1] is second.guard
    assert group.pending() == ()
    snapshots = group.work_snapshots()
    assert len(snapshots) == len(group.children)
    assert snapshots[0][0] == first.scope
    assert snapshots[0][1].owner is first.guard
    assert snapshots[1][0] == second.scope
    assert snapshots[1][1].owner is second.guard
    with pytest.raises(AttributeError):
        object.__setattr__(group, "children", ())
    with pytest.raises(AttributeError):
        object.__setattr__(group, "clock", object())


def test_one_real_protection_write_uses_original_desk_and_engine() -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    job = GuardJob(kind=GuardJobKind.PROTECT, binding=first.binding, fills=rig.fills)
    first.guard.enqueue(job)
    ((scope, result),) = asyncio.run(group.run_due())
    assert scope == first.scope
    assert result.job is job
    assert result.status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 1
    assert group.pending() == ()
    assert not any(snapshot.active for _, snapshot in group.work_snapshots())


def test_direct_primitive_call_obeys_global_original_priority_and_own_result_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    seen: list[str] = []

    async def first_protect(
        _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
    ) -> ProtectionStatus:
        seen.append("first-protect")
        return ProtectionStatus.VERIFIED

    async def second_protect(
        _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
    ) -> ProtectionStatus:
        seen.append("second-protect")
        return ProtectionStatus.VERIFIED

    async def low(_trade: str) -> ProtectionStatus:
        seen.append("first-low")
        return ProtectionStatus.VERIFIED

    async def kill(_trade: str, _role: object) -> ProtectionStatus:
        seen.append("second-kill")
        return ProtectionStatus.FLAT

    monkeypatch.setattr(first.guard.desk, "protect", first_protect)
    monkeypatch.setattr(second.guard.desk, "protect", second_protect)
    monkeypatch.setattr(first.guard.desk, "verify", low)
    monkeypatch.setattr(second.guard.desk, "emergency", kill)
    low_job = GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID)
    first_job = replace(protect(first), due_mono_ns=1)
    second_job = protect(second)
    kill_job = GuardJob(kind=GuardJobKind.KILL, trade_id=TRADE_ID)
    first.guard.enqueue(low_job)
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    second.guard.enqueue(kill_job)
    results = asyncio.run(first.guard.run_due())
    assert seen == ["second-kill", "second-protect", "first-protect", "first-low"]
    assert tuple(result.job for result in results) == (first_job, low_job)
    assert results[0].job is first_job
    assert results[1].job is low_job
    assert asyncio.run(group.run_due()) == ()  # No persistent completed-result cache.


def test_every_popped_child_and_future_job_is_visible_before_first_handler_await(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first_job, second_job = protect(first), protect(second)
    future = GuardJob(
        kind=GuardJobKind.OUTAGE_POLICY, due_mono_ns=rig.clock.monotonic_ns() + 1, trade_id=TRADE_ID
    )
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    second.guard.enqueue(future)

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", blocked)
        monkeypatch.setattr(second.guard.desk, "protect", blocked)
        task = asyncio.create_task(group.run_due())
        try:
            await asyncio.wait_for(entered.wait(), WAIT_S)
            snapshots = group.work_snapshots()
            assert snapshots[0][1].active[0].task is task
            assert snapshots[1][1].active[0].task is task
            assert snapshots[0][1].active[0].jobs == (first_job,)
            assert snapshots[1][1].active[0].jobs == (second_job,)
            assert snapshots[1][1].queued == (future,)
            assert group.pending() == (future,)
        finally:
            release.set()
            await task
        assert all(not snapshot.active for _, snapshot in group.work_snapshots())

    asyncio.run(scenario())


def test_overlapping_primitive_observer_preserves_duplicate_queue_occurrences(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first_job = protect(first)
    repeated = GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID)
    first.guard.enqueue(first_job)
    second.guard.enqueue(repeated)
    second.guard.enqueue(repeated)
    calls: list[GuardJob] = []

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        async def verify(_trade: str) -> ProtectionStatus:
            calls.append(repeated)
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", blocked)
        monkeypatch.setattr(second.guard.desk, "verify", verify)
        original = asyncio.create_task(first.guard.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        observer = asyncio.create_task(second.guard.run_due())
        try:
            await asyncio.sleep(0)
            for _, snapshot in group.work_snapshots():
                assert any(work.task is observer for work in snapshot.active)
            release.set()
            own_results, observed = await asyncio.gather(original, observer)
        finally:
            release.set()
            await asyncio.gather(original, observer, return_exceptions=True)
        assert len(own_results) == 1
        assert own_results[0].job is first_job
        assert len(observed) == 2
        assert observed[0] is not observed[1]
        assert observed[0].job is repeated
        assert observed[1].job is repeated
        assert calls == [repeated, repeated]
        assert group.pending() == ()
        assert await group.run_due() == ()
        assert not group._coordinator._observers
        assert not group._coordinator._inflight

    asyncio.run(scenario())


def test_new_occurrence_while_batch_runs_is_executed_once_without_replaying_old_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    repeated = GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID)
    first.guard.enqueue(protect(first))
    second.guard.enqueue(repeated)
    calls: list[str] = []

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        async def verify(_trade: str) -> ProtectionStatus:
            calls.append("one-physical-occurrence")
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", blocked)
        monkeypatch.setattr(second.guard.desk, "verify", verify)
        original = asyncio.create_task(group.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        second.guard.enqueue(repeated)  # Same object, new original queue occurrence.
        observer = asyncio.create_task(second.guard.run_due())
        try:
            await asyncio.sleep(0)
            assert second.guard.pending() == (repeated,)
            release.set()
            _, observed = await asyncio.gather(original, observer)
        finally:
            release.set()
            await asyncio.gather(original, observer, return_exceptions=True)
        assert len(observed) == 2
        assert observed[0].job is repeated
        assert observed[1].job is repeated
        assert calls == ["one-physical-occurrence", "one-physical-occurrence"]
        assert await group.run_due() == ()
        assert not group._coordinator._observers

    asyncio.run(scenario())


def test_cancelled_scheduler_waiter_does_not_cancel_or_retire_original_physical_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first_job, second_job = protect(first), protect(second)
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    seen: list[str] = []

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            await release.wait()
            seen.append("physical")
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", blocked)
        monkeypatch.setattr(second.guard.desk, "protect", blocked)
        original = asyncio.create_task(group.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        waiter = asyncio.create_task(second.guard.run_due())
        try:
            await asyncio.sleep(0)
            assert any(work.task is waiter for work in second.guard.work_snapshot().active)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            assert not original.done()
            for _, snapshot in group.work_snapshots():
                assert any(work.task is original for work in snapshot.active)
                assert all(work.task is not waiter for work in snapshot.active)
                assert not snapshot.uncertain
            release.set()
            assert len(await original) == 2
        finally:
            release.set()
            await asyncio.gather(original, waiter, return_exceptions=True)
        assert seen == ["physical", "physical"]
        assert not group._coordinator._observers

    asyncio.run(scenario())


def test_cancelled_physical_batch_retains_every_uncompleted_original_occurrence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first_job, second_job = protect(first), protect(second)
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    second.guard.enqueue(second_job)

    async def scenario() -> None:
        entered = asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        monkeypatch.setattr(first.guard.desk, "protect", blocked)
        task = asyncio.create_task(group.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        snapshots = group.work_snapshots()
        assert snapshots[0][1].uncertain[0].jobs == (first_job,)
        assert snapshots[1][1].uncertain[0].jobs == (second_job, second_job)
        for _, snapshot in snapshots:
            assert not snapshot.active
            assert snapshot.uncertain[0].task is task
        assert group.pending() == ()  # Queued-only, not healthy/retired.
        assert await group.run_due() == ()
        later = group.work_snapshots()
        assert later[0][1].uncertain[0] is snapshots[0][1].uncertain[0]
        assert later[1][1].uncertain[0] is snapshots[1][1].uncertain[0]

    asyncio.run(scenario())


def test_late_cancel_suppressed_by_original_handler_stays_visible_until_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    job = protect(first)
    first.guard.enqueue(job)

    async def scenario() -> None:
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def retained(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", retained)
        task = asyncio.create_task(group.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        task.cancel()
        await asyncio.wait_for(cancelled.wait(), WAIT_S)
        assert not task.done()
        assert first.guard.work_snapshot().active[0].task is task
        assert first.guard.work_snapshot().active[0].jobs[0] is job
        release.set()
        assert (await task)[0][1].job is job
        assert not first.guard.work_snapshot().active
        assert not first.guard.work_snapshot().uncertain

    asyncio.run(scenario())


@pytest.mark.parametrize("faults", [0, MAX_JOB_FAULTS - 1])
def test_original_fault_boundary_does_not_drop_other_child_or_clear_fault_debt(
    monkeypatch: pytest.MonkeyPatch,
    faults: int,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    job = GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID, faults=faults)
    other = protect(second)
    first.guard.enqueue(job)
    second.guard.enqueue(other)

    async def fault(_trade: str) -> ProtectionStatus:
        raise RuntimeError("public scheduling DATA fault")

    async def complete(
        _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
    ) -> ProtectionStatus:
        return ProtectionStatus.VERIFIED

    monkeypatch.setattr(first.guard.desk, "verify", fault)
    monkeypatch.setattr(second.guard.desk, "protect", complete)
    results = asyncio.run(group.run_due())
    assert results[0][1].job is other
    assert results[0][1].status is ProtectionStatus.VERIFIED
    assert results[1][1].job is job
    assert results[1][1].error == "GUARD_JOB_FAULT:OUTAGE_POLICY:RuntimeError"
    snapshot = first.guard.work_snapshot()
    if faults == 0:
        assert len(snapshot.queued) == 1
        assert snapshot.queued[0].faults == 1
        assert snapshot.queued[0] is not job
        assert not snapshot.faulted
    else:
        assert not snapshot.queued
        assert snapshot.faulted[0].jobs[0] is job
        assert asyncio.run(group.run_due()) == ()
        assert first.guard.work_snapshot().faulted[0] is snapshot.faulted[0]


def test_same_task_reentrant_primitive_refuses_without_deadlock_or_dropped_jobs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first.guard.enqueue(protect(first))

    async def reentrant(
        _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
    ) -> ProtectionStatus:
        with pytest.raises(ProtectionError, match="GUARD_BATCH_REENTRANT"):
            await second.guard.run_due()
        return ProtectionStatus.VERIFIED

    monkeypatch.setattr(first.guard.desk, "protect", reentrant)
    assert len(asyncio.run(group.run_due())) == 1
    assert not group._coordinator._observers


def test_poll_keeps_identical_trade_ids_separate_by_original_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    for owner in (first, second):
        binding = replace(
            owner.binding,
            capabilities=VenueCapabilities.model_validate(
                owner.binding.capabilities.model_dump(mode="python") | {"algo_push": False}
            ),
        )
        cover = Cover(binding, binding.trade, (), rig.clock.monotonic_ns() + 1)
        monkeypatch.setattr(owner.guard.desk, "covers", lambda cover=cover: (cover,))

        async def verify(_trade: str) -> ProtectionStatus:
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(owner.guard.desk, "verify", verify)
    assert asyncio.run(group.poll()) == ((first.scope, TRADE_ID), (second.scope, TRADE_ID))
    assert asyncio.run(group.poll()) == ()  # Original per-owner poll cadence.


@pytest.mark.parametrize(
    "failure",
    ["empty", "duplicate-scope", "duplicate-guard", "duplicate-desk", "clock", "row", "rebind"],
)
def test_group_refuses_incomplete_foreign_or_rebound_owner_graph(failure: str) -> None:
    rig, first, second = owners()
    children: tuple[tuple[VenueScope, Guard], ...] = (
        (first.scope, first.guard),
        (second.scope, second.guard),
    )
    clock: Clock = rig.clock
    if failure == "empty":
        children = ()
    elif failure == "duplicate-scope":
        children = ((first.scope, first.guard), (first.scope, second.guard))
    elif failure == "duplicate-guard":
        children = ((first.scope, first.guard), (second.scope, first.guard))
    elif failure == "duplicate-desk":
        duplicate = Guard(clock=rig.clock, desk=first.guard.desk, writer=rig.engine, keys=rig.keys)
        children = ((first.scope, first.guard), (second.scope, duplicate))
    elif failure == "clock":
        clock = filled_rig().clock  # A separately constructed real DATA Clock, no reassignment.
    elif failure == "row":
        children = cast("tuple[tuple[VenueScope, Guard], ...]", ((first.scope,),))
    elif failure == "rebind":
        group_for(rig, first, second)
    with pytest.raises(ProtectionError, match=r"GUARD_(GROUP|BATCH)_BINDING_REFUSED"):
        GuardGroup(clock, children)


def test_changed_original_writer_refuses_group_and_direct_primitive_without_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    job = protect(first)
    first.guard.enqueue(job)
    monkeypatch.setattr(first.guard, "_writer", object())
    with pytest.raises(ProtectionError, match="GUARD_BATCH_OWNER_CHANGED"):
        group.work_snapshots()
    with pytest.raises(ProtectionError, match="GUARD_BATCH_OWNER_CHANGED"):
        asyncio.run(first.guard.run_due())
    assert first.guard.pending() == (job,)
    assert rig.executed("submit_algo") == []


def test_concurrent_group_and_primitive_never_pass_a_claimed_protect_with_lower_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first.guard.enqueue(protect(first))
    second.guard.enqueue(protect(second))
    first.guard.enqueue(GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID))
    seen: list[str] = []

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            seen.append("first-protect")
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        async def other(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            seen.append("second-protect")
            return ProtectionStatus.VERIFIED

        async def low(_trade: str) -> ProtectionStatus:
            seen.append("lower-work")
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(first.guard.desk, "protect", blocked)
        monkeypatch.setattr(second.guard.desk, "protect", other)
        monkeypatch.setattr(first.guard.desk, "verify", low)
        original = asyncio.create_task(group.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        observer = asyncio.create_task(second.guard.run_due())
        try:
            await asyncio.sleep(0)
            assert seen == ["first-protect"]
            assert any(work.task is observer for work in second.guard.work_snapshot().active)
            release.set()
            rows, own_rows = await asyncio.gather(original, observer)
        finally:
            release.set()
            await asyncio.gather(original, observer, return_exceptions=True)
        assert seen == ["first-protect", "second-protect", "lower-work"]
        assert len(rows) == 3
        assert len(own_rows) == 1
        assert own_rows[0] is rows[1][1]

    asyncio.run(scenario())


def test_group_poll_cancellation_preserves_original_task_and_trade_debt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    binding = replace(
        first.binding,
        capabilities=VenueCapabilities.model_validate(
            first.binding.capabilities.model_dump(mode="python") | {"algo_push": False}
        ),
    )
    cover = Cover(binding, binding.trade, (), rig.clock.monotonic_ns() + 1)
    monkeypatch.setattr(first.guard.desk, "covers", lambda: (cover,))

    async def scenario() -> None:
        entered = asyncio.Event()

        async def blocked(_trade: str) -> ProtectionStatus:
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        monkeypatch.setattr(first.guard.desk, "verify", blocked)
        task = asyncio.create_task(group.poll())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        assert first.guard.work_snapshot().active[0].task is task
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        snapshot = first.guard.work_snapshot()
        assert not snapshot.active
        assert snapshot.uncertain[0].task is task
        assert snapshot.uncertain[0].trades == (TRADE_ID,)
        assert group.pending() == ()
        assert group.work_snapshots()[0][1].uncertain[0] is snapshot.uncertain[0]

    asyncio.run(scenario())


def test_later_owner_clock_refusal_keeps_prior_popped_work_and_other_original_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    first_job, second_job = protect(first), protect(second)
    first.guard.enqueue(first_job)
    second.guard.enqueue(second_job)
    original_now = second.guard._now
    observed: list[int] = []

    def refused_observation() -> int:
        observed.append(1)
        if len(observed) == 2:
            raise ProtectionError("public DATA clock refusal after first owner capture")
        return original_now()

    monkeypatch.setattr(second.guard, "_now", refused_observation)
    with pytest.raises(ProtectionError, match="public DATA clock refusal"):
        asyncio.run(group.run_due())
    assert first.guard.pending() == ()
    assert first.guard.work_snapshot().uncertain[0].jobs[0] is first_job
    assert second.guard.pending() == (second_job,)
    assert not first.guard.work_snapshot().active
    assert not second.guard.work_snapshot().active
    assert rig.executed("submit_algo") == []


def test_late_new_occurrence_never_receives_a_completed_same_object_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    repeated = protect(second)
    second.guard.enqueue(repeated)
    first.guard.enqueue(GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID))
    writes: list[str] = []

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def complete(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            writes.append("one-original-occurrence")
            return ProtectionStatus.VERIFIED

        async def blocked(_trade: str) -> ProtectionStatus:
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(second.guard.desk, "protect", complete)
        monkeypatch.setattr(first.guard.desk, "verify", blocked)
        original = asyncio.create_task(group.run_due())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        assert writes == ["one-original-occurrence"]
        second.guard.enqueue(repeated)
        observer = asyncio.create_task(second.guard.run_due())
        try:
            await asyncio.sleep(0)
            release.set()
            old_results, new_results = await asyncio.gather(original, observer)
        finally:
            release.set()
            await asyncio.gather(original, observer, return_exceptions=True)
        assert len(new_results) == 1
        assert old_results[0][1].job is repeated
        assert new_results[0].job is repeated
        assert new_results[0] is not old_results[0][1]
        assert writes == ["one-original-occurrence", "one-original-occurrence"]
        assert await group.run_due() == ()
        assert not group._coordinator._observers
        assert not group._coordinator._inflight

    asyncio.run(scenario())


def test_binding_refuses_an_existing_uncoordinated_task_without_partial_adoption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    job = protect(second)
    second.guard.enqueue(job)

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(
            _binding: "TradeBinding", _fills: tuple["VenueFill", ...]
        ) -> ProtectionStatus:
            entered.set()
            await release.wait()
            return ProtectionStatus.VERIFIED

        monkeypatch.setattr(second.guard.desk, "protect", blocked)
        task = asyncio.create_task(second.guard.run_due())
        try:
            await asyncio.wait_for(entered.wait(), WAIT_S)
            with pytest.raises(ProtectionError, match="GUARD_BATCH_BINDING_REFUSED"):
                group_for(rig, first, second)
            assert first.guard._batch_coordinator is None
            assert second.guard._batch_coordinator is None
            assert second.guard.work_snapshot().active[0].task is task
            release.set()
            assert (await task)[0].job is job
        finally:
            release.set()
            await task

    asyncio.run(scenario())


def test_exhausted_duplicate_occurrences_retain_both_actual_fault_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig, first, second = owners()
    group = group_for(rig, first, second)
    repeated = GuardJob(
        kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID, faults=MAX_JOB_FAULTS - 1
    )
    first.guard.enqueue(repeated)
    first.guard.enqueue(repeated)
    observed: list[str] = []

    async def fault(_trade: str) -> ProtectionStatus:
        observed.append("one-actual-occurrence")
        raise RuntimeError("public DATA exhausted occurrence")

    monkeypatch.setattr(first.guard.desk, "verify", fault)
    results = asyncio.run(group.run_due())
    assert len(results) == 2
    assert observed == ["one-actual-occurrence", "one-actual-occurrence"]
    faults = first.guard.work_snapshot().faulted
    assert len(faults) == 2
    assert faults[0] is not faults[1]
    assert faults[0].jobs[0] is repeated
    assert faults[1].jobs[0] is repeated
    assert faults[0].task is faults[1].task
    assert asyncio.run(group.run_due()) == ()
    assert first.guard.work_snapshot().faulted[0] is faults[0]
    assert first.guard.work_snapshot().faulted[1] is faults[1]
