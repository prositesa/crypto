"""P5 E12 Guard jobs over SimExchange and the real ExecEngine system path.

PROTECT, BACKSTOP, BREACH_ACTION, ENTRY_GATE_CANCEL, OUTAGE_POLICY (HOLD_PROTECTED: the AI_NONE
scenario keeps protection), LIQ_REDUCE and KILL (from the KillSwitchEngaged outbox event), and
the static boundaries: no trader.risk (M5-81: the AR-P-05-GUARD contract kills it), no margin
verb, no bulk cancel, no dead-man path.
"""

import ast
import asyncio
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from tests.unit.execution.e12_support import KEYS, TRADE_ID, E12Rig, filled_rig
from trader.adapters.sim.scripts import FaultKind
from trader.execution.guard import (
    EntryTarget,
    Guard,
    GuardJob,
    GuardJobKind,
    GuardResult,
    OutagePolicy,
)
from trader.execution.protection import CloseRole, Cover, ProtectionError, ProtectionStatus
from trader.execution.system import SystemStatus
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import AlgoStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import EventKind, KillSwitchEngaged

D = Decimal
STOP = D("81518.60")
SOURCES = Path(__file__).resolve().parents[3] / "src" / "trader" / "execution"


def guard(rig: E12Rig) -> Guard:
    return Guard(clock=rig.clock, desk=rig.desk, writer=rig.engine, keys=rig.keys)


def run(g: Guard) -> tuple[object, ...]:
    return asyncio.run(g.run_due())


def protected(rig: E12Rig) -> Guard:
    g = guard(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))
    (result,) = run(g)
    assert result.status is ProtectionStatus.VERIFIED  # type: ignore[attr-defined]
    return g


def kill(book: RiskBook, *, flatten: bool) -> KillSwitchEngaged:
    return KillSwitchEngaged(
        event_kind=EventKind.KILL_SWITCH_ENGAGED,
        book=book,
        trip_id="trip-e12-1",
        reason_codes=(RiskCode.KILL_SWITCH_ACTIVE,),
        flatten=flatten,
        source="GUARD",
    )


def emg_like(rig: E12Rig, prefix: str) -> list[str | None]:
    return [c for c in rig.executed("submit_order") if c and c.startswith(prefix)]


def test_protect_job_places_and_verifies_the_stop() -> None:
    rig = filled_rig()
    protected(rig)
    assert len(rig.executed("submit_algo")) == 1


def test_backstop_job_closes_after_the_hold_without_progress() -> None:
    rig = filled_rig()
    g = protected(rig)
    below = STOP - D(1)
    g.enqueue(GuardJob(kind=GuardJobKind.BACKSTOP, trade_id=TRADE_ID, mark=below))
    run(g)
    rig.advance_ms(KEYS.breach_hold_s * 1000)
    g.enqueue(GuardJob(kind=GuardJobKind.BACKSTOP, trade_id=TRADE_ID, mark=below))
    (result,) = run(g)
    assert result.status is ProtectionStatus.FLAT  # type: ignore[attr-defined]
    assert len(emg_like(rig, "bkp")) == 1
    assert rig.position().signed_quantity == 0


def test_breach_action_closes_reduce_only() -> None:
    rig = filled_rig()
    g = protected(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.BREACH_ACTION, trade_id=TRADE_ID))
    (result,) = run(g)
    assert result.status is ProtectionStatus.FLAT  # type: ignore[attr-defined]
    assert len(emg_like(rig, "brc")) == 1
    (record,) = [
        r for k, r in rig.sink.journal.records.items() if k.purpose is DispatchPurpose.EMERGENCY
    ]
    assert record.reduce_only is True
    assert record.safety_exit is True


def test_liq_reduce_job_uses_the_configured_fraction() -> None:
    rig = filled_rig()
    g = protected(rig)
    before = rig.position().signed_quantity
    g.enqueue(GuardJob(kind=GuardJobKind.LIQ_REDUCE, trade_id=TRADE_ID))
    run(g)
    assert rig.position().signed_quantity == before - before * KEYS.liq_reduce_fraction
    assert len(emg_like(rig, "lqr")) == 1


def test_outage_policy_holds_a_protected_trade_and_closes_nothing() -> None:
    """The AI_NONE scenario keeps protection: verify only, no close, the stop stays."""
    rig = filled_rig()
    g = protected(rig)
    jobs = g.outage(RiskBook.SIMULATION)
    assert [job.kind for job in jobs] == [GuardJobKind.OUTAGE_POLICY]
    (result,) = run(g)
    assert result.status is ProtectionStatus.VERIFIED  # type: ignore[attr-defined]
    assert rig.executed("submit_order")[1:] == []
    working = [
        row
        for row in rig.venue.cores[rig.binding.trade.key].algos.values()
        if row.status is AlgoStatus.NEW
    ]
    assert len(working) == 1
    assert OutagePolicy.HOLD_PROTECTED.value == "HOLD_PROTECTED"


def test_kill_with_flatten_closes_every_own_trade_of_the_book() -> None:
    rig = filled_rig()
    g = protected(rig)
    jobs = g.kill_command(kill(RiskBook.SIMULATION, flatten=True), ())
    assert [job.kind for job in jobs] == [GuardJobKind.KILL]
    (result,) = run(g)
    assert result.status is ProtectionStatus.FLAT  # type: ignore[attr-defined]
    assert len(emg_like(rig, "kfl")) == 1
    assert rig.position().signed_quantity == 0
    # Leftover stop canceled by its own id.
    assert len(rig.executed("cancel_algo")) == 1


def test_kill_without_flatten_or_of_another_book_closes_nothing() -> None:
    rig = filled_rig()
    g = protected(rig)
    assert g.kill_command(kill(RiskBook.SIMULATION, flatten=False), ()) == ()
    assert g.kill_command(kill(RiskBook.PAPER, flatten=True), ()) == ()
    run(g)
    assert rig.position().signed_quantity != 0


def test_entry_gate_cancel_is_by_own_client_id_and_never_resent() -> None:
    rig = filled_rig()
    g = guard(rig)
    trade = rig.binding.trade
    entry = EntryTarget(
        intent_id=rig.binding.intent_id,
        scope=trade.scope,
        key=trade.key,
        family=trade.family,
        client_id=trade.entry_client_id,
    )
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (first,) = run(g)
    assert first.report is not None  # type: ignore[attr-defined]
    assert first.report.status is SystemStatus.RECORDED  # type: ignore[attr-defined]
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (second,) = run(g)
    assert second.report.status is SystemStatus.DUPLICATE  # type: ignore[attr-defined]
    assert rig.calls("cancel_order") == [trade.entry_client_id]
    kill_jobs = g.kill_command(kill(RiskBook.SIMULATION, flatten=False), (entry,))
    assert [job.kind for job in kill_jobs] == [GuardJobKind.ENTRY_GATE_CANCEL]


def test_foreign_client_ids_are_refused_as_entry_targets() -> None:
    rig = filled_rig()
    trade = rig.binding.trade
    with pytest.raises(ProtectionError):
        EntryTarget(
            intent_id=rig.binding.intent_id,
            scope=trade.scope,
            key=trade.key,
            family=trade.family,
            client_id="web_FOREIGN_0001",
        )


def test_jobs_run_most_protective_first_and_only_when_due() -> None:
    rig = filled_rig()
    g = guard(rig)
    later = GuardJob(
        kind=GuardJobKind.OUTAGE_POLICY,
        trade_id=TRADE_ID,
        due_mono_ns=rig.clock.monotonic_ns() + 10**9,
    )
    g.enqueue(later)
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))
    results = run(g)
    assert [r.job.kind for r in results] == [GuardJobKind.PROTECT]  # type: ignore[attr-defined]
    assert g.pending() == (later,)


def test_coinm_protection_is_polled_on_its_own_cadence(monkeypatch: pytest.MonkeyPatch) -> None:
    rig = filled_rig()
    g = guard(rig)
    calls: list[str] = []

    async def verify(trade_id: str) -> ProtectionStatus:
        calls.append(trade_id)
        return ProtectionStatus.VERIFIED

    fake = SimpleNamespace(
        trade=SimpleNamespace(
            trade_id="trd_coinm", scope=SimpleNamespace(segment=ContractVenue.COIN_M)
        ),
        binding=SimpleNamespace(capabilities=SimpleNamespace(algo_push=False)),
        status=ProtectionStatus.VERIFIED,
    )
    asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    (pushed,) = rig.desk.covers()
    assert pushed.binding.capabilities.algo_push is True  # USD-M pushes: never polled here
    monkeypatch.setattr(rig.desk, "covers", lambda: (pushed, fake))
    monkeypatch.setattr(rig.desk, "verify", verify)
    assert asyncio.run(g.poll()) == ("trd_coinm",)
    rig.advance_ms(KEYS.coinm_algo_poll_s * 1000 - 1)
    assert asyncio.run(g.poll()) == ()
    rig.advance_ms(1)
    assert asyncio.run(g.poll()) == ("trd_coinm",)
    assert calls == ["trd_coinm", "trd_coinm"]


def test_guard_composition_refuses_foreign_parts() -> None:
    rig = filled_rig()
    with pytest.raises(ProtectionError):
        Guard(clock=rig.clock, desk=object(), writer=rig.engine, keys=rig.keys)  # type: ignore[arg-type]
    with pytest.raises(ProtectionError):
        GuardJob(kind=GuardJobKind.BACKSTOP, trade_id=TRADE_ID)


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("name", ["guard.py", "protection.py", "settings_writes.py", "system.py"])
def test_protective_modules_never_import_risk_or_the_engine_composition(name: str) -> None:
    """M5-81 (static form; the import contract AR-P-05-GUARD checks indirect imports)."""
    imported = _imports(SOURCES / name)
    assert not any(module.split(".")[:2] == ["trader", "risk"] for module in imported)
    assert "trader.execution.engine" not in imported
    assert "trader.execution.oms" not in imported


@pytest.mark.parametrize("name", ["guard.py", "protection.py", "settings_writes.py"])
def test_no_bulk_cancel_dead_man_or_margin_add_path(name: str) -> None:
    text = (SOURCES / name).read_text(encoding="utf-8")
    tree = ast.parse(text)
    docstrings = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    literals = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    }
    called = {
        node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    }
    for forbidden in ("allOpenOrders", "countdownCancelAll", "positionMargin", "isAutoAddMargin"):
        assert not any(forbidden in literal for literal in literals)
    assert not called & {"set_margin_type", "set_leverage", "deadman", "countdown"}


# --- review findings: retries of cancels that never left, fault isolation ------------------------
def _entry(rig: E12Rig) -> EntryTarget:
    trade = rig.binding.trade
    return EntryTarget(
        intent_id=rig.binding.intent_id,
        scope=trade.scope,
        key=trade.key,
        family=trade.family,
        client_id=trade.entry_client_id,
    )


def test_entry_cancel_that_never_left_goes_again_under_its_next_attempt() -> None:
    """Probe R3: GATE_DOWN refuses the entry cancel locally (twice: the attempt and its one
    immediate retry); the job is kept, and its next run sends attempt 2. A cancel that may be
    in flight is never resent (DUPLICATE of a SENT row)."""
    rig = filled_rig()
    g = guard(rig)
    rig.faults((FaultKind.GATE_DOWN, "cancel_order"), (FaultKind.GATE_DOWN, "cancel_order"))
    entry = _entry(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    run(g)
    assert [job.kind for job in g.pending()] == [GuardJobKind.ENTRY_GATE_CANCEL]
    assert "GUARD_ENTRY_CANCEL_RETRY" in g.incidents
    rig.advance_ms(KEYS.handoff_ms)
    run(g)
    assert g.pending() == ()
    attempts = [r.key.attempt for r in rig.rows(DispatchPurpose.CANCEL_ENTRY)]
    assert attempts == [0, 1, 2]
    assert len(rig.calls("cancel_order")) == 3
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (again,) = run(g)
    assert again.report.status is SystemStatus.DUPLICATE  # type: ignore[attr-defined]
    assert len(rig.calls("cancel_order")) == 3


def test_a_job_that_raises_never_drops_the_other_due_jobs() -> None:
    """Probe R4: a KILL job for an unknown trade raises; the PROTECT job due at the same time
    still places and verifies the stop; the failed job is kept, then dropped after its bound."""
    rig = filled_rig()
    g = guard(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.KILL, trade_id="trd_e12_unknown_01"))
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))
    results = cast("tuple[GuardResult, ...]", run(g))
    assert [r.job.kind for r in results] == [GuardJobKind.KILL, GuardJobKind.PROTECT]
    assert results[0].error is not None
    assert results[1].status is ProtectionStatus.VERIFIED
    assert len(rig.executed("submit_algo")) == 1
    assert [job.kind for job in g.pending()] == [GuardJobKind.KILL]
    for _ in range(3):
        rig.advance_ms(KEYS.handoff_ms)
        run(g)
    assert g.pending() == ()
    assert "GUARD_JOB_DROPPED:KILL" in g.incidents


def test_one_trade_fault_in_the_tick_never_stops_another_trade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()
    rig.faults((FaultKind.GATE_DOWN, "submit_algo"))
    desk = rig.desk
    asyncio.run(desk.protect(rig.binding, rig.fills))
    real = desk.cover(TRADE_ID)
    assert real.status is not ProtectionStatus.VERIFIED
    assert rig.executed("submit_algo") == []
    bad = replace(real, trade=replace(real.trade, trade_id="trd_e12_faulty_01"))
    monkeypatch.setattr(desk, "_covers", {"trd_e12_faulty_01": bad, TRADE_ID: real})
    original = desk._tick_one

    async def flaky(cover: Cover) -> None:
        if cover is bad:
            raise RuntimeError("one trade's fault")
        await original(cover)

    monkeypatch.setattr(desk, "_tick_one", flaky)
    asyncio.run(desk.tick())
    assert "PROTECTION_TICK_FAULT:RuntimeError" in bad.incidents
    assert len(rig.executed("submit_algo")) == 1
    assert desk.cover(TRADE_ID).status is ProtectionStatus.VERIFIED


def test_cleanup_cancel_that_never_left_is_owed_and_sent_at_the_next_tick() -> None:
    rig = filled_rig()
    assert asyncio.run(rig.desk.protect(rig.binding, rig.fills)) is ProtectionStatus.VERIFIED
    rig.faults((FaultKind.GATE_DOWN, "cancel_algo"), (FaultKind.GATE_DOWN, "cancel_algo"))
    assert asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY)) is ProtectionStatus.FLAT
    cover = rig.desk.cover(TRADE_ID)
    assert len(cover.cancels_owed) == 1
    assert rig.executed("cancel_algo") == []
    asyncio.run(rig.desk.tick())
    assert cover.cancels_owed == {}
    assert len(rig.executed("cancel_algo")) == 1
    working = [
        row
        for row in rig.venue.cores[rig.binding.trade.key].algos.values()
        if row.status is AlgoStatus.NEW
    ]
    assert working == []
    assert [r.key.attempt for r in rig.rows(DispatchPurpose.CLEANUP)] == [0, 1, 2]


def test_work_snapshot_retains_popped_batch_until_original_run_completes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()
    g = guard(rig)
    first = GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills)
    second = GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID)
    g.enqueue(first)
    g.enqueue(second)
    original = g._run

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(job: GuardJob) -> GuardResult:
            entered.set()
            await release.wait()
            return await original(job)

        monkeypatch.setattr(g, "_run", blocked)
        task = asyncio.create_task(g.run_due())
        await entered.wait()
        snapshot = g.work_snapshot()
        assert snapshot.owner is g
        assert g.pending() == snapshot.queued == ()
        assert len(snapshot.active) == 1
        assert snapshot.active[0].task is task
        assert snapshot.active[0].jobs == (first, second)
        assert snapshot.active[0].jobs[0] is first
        assert not snapshot.uncertain
        assert rig.executed("submit_algo") == []
        release.set()
        results = await task
        assert tuple(result.job for result in results) == (first, second)
        assert len(rig.executed("submit_algo")) == 1
        assert not g.work_snapshot().active
        assert not g.work_snapshot().uncertain
        assert not g.work_snapshot().faulted

    asyncio.run(scenario())


def test_work_snapshot_cancellation_keeps_current_and_unstarted_original_jobs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()
    g = guard(rig)
    jobs = (
        GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills),
        GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID),
    )
    for job in jobs:
        g.enqueue(job)

    async def scenario() -> None:
        entered = asyncio.Event()

        async def blocked(_job: GuardJob) -> GuardResult:
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        monkeypatch.setattr(g, "_run", blocked)
        task = asyncio.create_task(g.run_due())
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        snapshot = g.work_snapshot()
        assert snapshot.queued == g.pending() == ()
        assert not snapshot.active
        assert len(snapshot.uncertain) == 1
        assert snapshot.uncertain[0].task is task
        assert snapshot.uncertain[0].jobs == jobs
        assert all(a is b for a, b in zip(snapshot.uncertain[0].jobs, jobs, strict=True))
        assert not snapshot.faulted
        assert await g.run_due() == ()
        assert g.work_snapshot().uncertain == snapshot.uncertain
        assert rig.executed("submit_algo") == []

    asyncio.run(scenario())


def test_work_snapshot_late_original_completion_stays_active_until_task_retires(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()
    g = guard(rig)
    job = GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills)
    g.enqueue(job)
    original = g._run

    async def scenario() -> None:
        entered, canceled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def retained(current: GuardJob) -> GuardResult:
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                canceled.set()
                await release.wait()
            return await original(current)

        monkeypatch.setattr(g, "_run", retained)
        task = asyncio.create_task(g.run_due())
        await entered.wait()
        task.cancel()
        await canceled.wait()
        assert not task.done()
        assert g.work_snapshot().active[0].task is task
        assert g.work_snapshot().active[0].jobs == (job,)
        release.set()
        (result,) = await task
        assert result.job is job
        assert result.status is ProtectionStatus.VERIFIED
        assert len(rig.executed("submit_algo")) == 1
        assert not g.work_snapshot().active
        assert not g.work_snapshot().uncertain

    asyncio.run(scenario())


def test_work_snapshot_original_fault_retry_and_exhaustion_remain_visible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()
    g = guard(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))

    async def fault(_job: GuardJob) -> GuardResult:
        raise RuntimeError("public DATA fault")

    monkeypatch.setattr(g, "_run", fault)
    for attempt in range(3):
        (value,) = run(g)
        assert type(value) is GuardResult
        result = value
        assert result.error == "GUARD_JOB_FAULT:PROTECT:RuntimeError"
        snapshot = g.work_snapshot()
        assert not snapshot.active
        assert not snapshot.uncertain
        if attempt < 2:
            assert len(snapshot.queued) == 1
            assert snapshot.queued[0].faults == attempt + 1
            assert not snapshot.faulted
            rig.advance_ms(KEYS.handoff_ms)
        else:
            assert snapshot.queued == ()
            assert len(snapshot.faulted) == 1
            assert snapshot.faulted[0].jobs[0] is result.job
    assert g.incidents[-1] == "GUARD_JOB_DROPPED:PROTECT"
    assert rig.executed("submit_algo") == []


@pytest.mark.parametrize("failure", ["cancel", "fault"])
def test_poll_work_remains_visible_after_interrupted_original_verification(
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    rig = filled_rig()
    g = protected(rig)
    (cover,) = rig.desk.covers()
    cover.binding = replace(
        cover.binding,
        capabilities=cover.binding.capabilities.model_copy(update={"algo_push": False}),
    )

    async def scenario() -> None:
        entered = asyncio.Event()

        async def blocked(trade_id: str) -> ProtectionStatus:
            assert trade_id == TRADE_ID
            entered.set()
            if failure == "fault":
                raise RuntimeError("public DATA fault")
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        monkeypatch.setattr(rig.desk, "verify", blocked)
        task = asyncio.create_task(g.poll())
        await entered.wait()
        if failure == "cancel":
            assert g.work_snapshot().active[0].trades == (TRADE_ID,)
            assert g.work_snapshot().active[0].task is task
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            assert await task == ()
        snapshot = g.work_snapshot()
        assert snapshot.queued == ()
        assert not snapshot.active
        held = snapshot.uncertain if failure == "cancel" else snapshot.faulted
        assert len(held) == 1
        assert held[0].task is task
        assert held[0].trades == (TRADE_ID,)
        assert len(rig.executed("submit_algo")) == 1

    asyncio.run(scenario())


def test_repeated_poll_fault_retains_one_exact_work_without_losing_distinct_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = filled_rig()
    g = protected(rig)
    (cover,) = rig.desk.covers()
    cover.binding = replace(
        cover.binding,
        capabilities=cover.binding.capabilities.model_copy(update={"algo_push": False}),
    )
    calls: list[str] = []

    async def fault(trade_id: str) -> ProtectionStatus:
        calls.append(trade_id)
        raise RuntimeError("public DATA poll fault")

    monkeypatch.setattr(rig.desk, "verify", fault)

    async def scenario() -> None:
        task = asyncio.current_task()
        assert task is not None
        assert await g.poll() == ()
        (first,) = g.work_snapshot().faulted
        assert first.task is task
        assert first.trades == (TRADE_ID,)
        rig.advance_ms(KEYS.coinm_algo_poll_s * 1000)
        assert await g.poll() == ()
        (same,) = g.work_snapshot().faulted
        assert same is first
        assert calls == [TRADE_ID, TRADE_ID]
        assert g.incidents == ["GUARD_POLL_FAULT:RuntimeError"] * 2
        rig.advance_ms(KEYS.coinm_algo_poll_s * 1000)
        distinct = asyncio.create_task(g.poll())
        assert await distinct == ()
        faults = g.work_snapshot().faulted
        assert len(faults) == 2
        assert faults[0] is first
        assert faults[1].task is distinct
        assert faults[1].trades == first.trades
        assert calls == [TRADE_ID] * 3
        assert g.incidents == ["GUARD_POLL_FAULT:RuntimeError"] * 3
        assert not g.work_snapshot().active
        assert not g.work_snapshot().uncertain
        assert g.pending() == ()
        assert len(rig.executed("submit_algo")) == 1

    asyncio.run(scenario())
