"""Real native entry preparation/TX1; synthetic order and world facts are DATA only."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution.test_native_tx1 import (
    UnavailableSource,
    counts,
    dispatch_data,
    publication,
)
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.risk.test_engine_evaluate import RELEASE
from tests.unit.service.test_app import settings_at
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.market_source import build_binance_market_source
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.marketdata.session import MarketHub
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import InvalidCommit
from trader.store.audit_db import AuditLog
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.sys.service.entry_admission import NativeAdmittedEntry, NativeEntryAdmission
from trader.sys.service.entry_publication import NativeEntryPublication
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.runtime_inputs import RuntimeInputs, RuntimeInputsUnavailableError
from trader_domain.clock import ManualClock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationPhase

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader_domain.exec_journal import DispatchRecord


def bridge_for(current: HandoffRig) -> NativeEntryAdmission:
    return NativeEntryAdmission(current.runtime, current.engine, publication(current))


def assert_current(current: HandoffRig) -> None:
    stored = RiskPublicationRepository(current.runtime.journal.owner).load()
    assert stored is not None
    assert stored.snapshot == current.durable.repository.financial_snapshot()
    assert current.durable.is_durable() is True


def test_actual_tx1_projects_approval_and_commits_one_full_unit_without_sending(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        bridge = bridge_for(current)
        before = counts(current)
        repository, writer = current.durable.repository, current.runtime.journal.owner
        head = writer.call(lambda connection: AuditLog(connection, writer.clock).verify())

        async def case() -> None:
            async with bridge.admit(current.world.intents[0]) as admitted:
                approval = admitted.approval
                assert approval is not None
                approval.verify()
                assert admitted.refusal is None
                assert counts(current) == before
                assert len(repository._entry_leases) == 1
                assert admitted.commit(dispatch_data(admitted._prepared)) is None
                with pytest.raises(InvalidCommit, match="ALREADY_ATTEMPTED"):
                    admitted.commit(dispatch_data(admitted._prepared))
            assert not repository._entry_leases
            async with repository.admission(RiskBook.LIVE):
                pass  # Actual original book lock was released, not just wrapper metadata.

        asyncio.run(case())
        after = counts(current)
        assert after[0] == before[0] + 2
        assert after[1:5] == (1, 1, 1, 1)
        assert after[5] > before[5]
        assert set(
            writer.call(
                lambda connection: connection.query(
                    "SELECT 'intent',state FROM trade_intent UNION ALL "
                    "SELECT 'dispatch',state FROM dispatch UNION ALL "
                    "SELECT 'order',state FROM \"order\""
                )
            )
        ) == {("intent", "DISPATCHED"), ("dispatch", "CREATED"), ("order", "CREATED")}
        assert writer.call(lambda connection: AuditLog(connection, writer.clock).verify()) != head
        snapshot = repository.read(RiskBook.LIVE)
        assert snapshot is not None
        assert snapshot.ledger.items[0].phase is ReservationPhase.DISPATCHED
        assert_current(current)


def test_real_risk_refusal_is_published_before_engine_can_exit_the_context(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        engine = RiskEngine(current.durable.repository, UnavailableSource(), release_sha256=RELEASE)
        native = NativeEntryPublication(engine, current.durable, current.runtime.intents)
        bridge = NativeEntryAdmission(current.runtime, engine, native)
        before = counts(current)

        async def case() -> None:
            async with bridge.admit(current.world.intents[0]) as admitted:
                assert admitted.approval is None
                assert admitted.refusal is RiskCode.CALC_FAILURE
                assert counts(current)[1:5] == (1, 1, 0, 0)
            assert not current.durable.repository._entry_leases

        asyncio.run(case())
        assert counts(current)[0] == before[0] + 1
        assert counts(current)[5] == before[5] + 2
        writer = current.runtime.journal.owner
        assert writer.call(
            lambda connection: connection.query("SELECT state FROM trade_intent")
        ) == [("REJECTED",)]
        assert_current(current)


def test_actual_clock_publication_stales_preparation_and_never_reports_tx1_success(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as current:
        bridge = bridge_for(current)
        before = counts(current)

        async def case() -> None:
            async with bridge.admit(current.world.intents[0]) as admitted:
                record = dispatch_data(admitted._prepared)
                await current.durable.repository.clock_source().probe_once()
                assert admitted.commit(record) is RiskCode.CALC_FAILURE
                assert admitted.approval is None
                assert admitted.refusal is RiskCode.CALC_FAILURE
            assert not current.durable.repository._entry_leases

        asyncio.run(case())
        assert counts(current) == before
        assert_current(current)


@pytest.mark.parametrize("foreign", ["store", "engine", "publication", "clock"])
def test_actual_foreign_owners_or_equal_reading_clock_cannot_enter_publication(
    tmp_path: Path,
    foreign: str,
) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        before = counts(one), counts(two)
        assert one.runtime.clock.monotonic_ns() == two.runtime.clock.monotonic_ns()
        if foreign == "clock":
            bridge = bridge_for(one)
            original = one.runtime.clock

            async def case() -> None:
                async with bridge.admit(one.world.intents[0]) as admitted:
                    record = dispatch_data(admitted._prepared)
                    one.runtime.clock = two.runtime.clock
                    try:
                        with pytest.raises(InvalidCommit, match="OWNER_CHANGED"):
                            admitted.commit(record)
                    finally:
                        one.runtime.clock = original

            asyncio.run(case())
            assert not one.durable.repository._entry_leases
        else:
            with pytest.raises(InvalidCommit, match="OWNER_CHANGED"):
                NativeEntryAdmission(
                    two.runtime if foreign == "store" else one.runtime,
                    two.engine if foreign == "engine" else one.engine,
                    publication(two) if foreign == "publication" else publication(one),
                )
        assert (counts(one), counts(two)) == before
        assert_current(one)
        assert_current(two)


async def invalid_lifetime(current: HandoffRig, bridge: NativeEntryAdmission, fault: str) -> None:
    entered = asyncio.Event()
    leaked: list[tuple[NativeAdmittedEntry, DispatchRecord]] = []

    async def body() -> None:
        async with bridge.admit(current.world.intents[0]) as admitted:
            record = dispatch_data(admitted._prepared)
            leaked.append((admitted, record))
            entered.set()

            def misuse() -> None:
                with pytest.raises(InvalidCommit):
                    admitted.commit(record)

            async def other_task() -> None:
                misuse()

            if fault == "other_task":
                await asyncio.create_task(other_task())
            elif fault == "other_thread":
                await asyncio.to_thread(misuse)  # Adversarial attempt must reject before TX1.
            elif fault == "closed":
                bridge.close()
                misuse()
            elif fault == "cancel":
                await asyncio.Event().wait()

    task = asyncio.create_task(body())
    try:
        if fault == "cancel":
            async with asyncio.timeout(10):  # Test signal guard; never a product budget.
                await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            await task
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    admitted, record = leaked[0]
    with pytest.raises(InvalidCommit):
        admitted.commit(record)
    with pytest.raises(InvalidCommit):
        _ = admitted.approval
    assert not current.durable.repository._entry_leases
    async with current.durable.repository.admission(RiskBook.LIVE):
        pass


@pytest.mark.parametrize(
    "fault", ["other_task", "other_thread", "closed", "cancel", "after_context"]
)
def test_original_task_thread_cancellation_and_context_lifetimes_are_not_replaced(
    tmp_path: Path,
    fault: str,
) -> None:
    with handoff_rig(tmp_path) as current:
        bridge = bridge_for(current)
        before = counts(current)
        asyncio.run(invalid_lifetime(current, bridge, fault))
        assert counts(current) == before
        assert_current(current)


def _unstarted_actual_inputs(current: HandoffRig, tmp_path: Path) -> RuntimeInputs:
    """Real native owner graph, with no account/slot/startup success supplied."""
    model = native_world(bind=False)
    clock = current.runtime.clock
    assert type(clock) is ManualClock
    transport = ScriptedTransport(clock)
    bundle = restore_durable_binance_clock_bundle(
        settings=model.bundle._settings,
        transport=transport,
        clock=clock,
        budgets=default_budgets(model.bundle._settings, clock),
        store=current.runtime,
    )
    source = build_binance_market_source(bundle)
    parts = replace(
        model.parts,
        clock=clock,
        transport=LoggingTransport(clock, []),
        rest=bundle.metered_rest,
        clock_service=bundle.service,
        source_writer=source.writer,
        waiter=VirtualWaiter(clock),
    )
    hub = MarketHub(parts, model.config)
    source.bind(hub)
    return RuntimeInputs(settings_at(tmp_path / "settings"), current.runtime, bundle, source, hub)


def test_same_native_startup_fence_denies_unstarted_and_revoked_before_any_preparation(
    tmp_path: Path,
) -> None:
    """Actual native Store/owners; no positive startup or LIVE authority fixture."""
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with handoff_rig(directory) as current:
        inputs = _unstarted_actual_inputs(current, tmp_path)
        publication = NativeEntryPublication(inputs.risk, inputs.financial, current.runtime.intents)
        admission = NativeEntryAdmission(current.runtime, inputs.risk, publication)
        admission.bind_startup(inputs)
        intake = IntentIntake(inputs.risk)
        fence = admission.entry_fence
        intake.bind_entry_refusal(fence)
        assert intake._entry_fence is fence
        before = counts(current)
        original = inputs.financial.repository.financial_snapshot()
        intent = current.world.intents[0]

        async def run() -> None:
            with pytest.raises(RuntimeInputsUnavailableError, match="STARTUP_UNAVAILABLE"):
                async with admission.admit(intent):
                    raise AssertionError("unstarted native owner reached preparation")
            with pytest.raises(RuntimeInputsUnavailableError, match="STARTUP_UNAVAILABLE"):
                await intake.evaluate(intent, OccupiedInstruments({}))
            assert intake.latest(intent) is None
            assert not inputs.financial.repository._entry_leases

        try:
            asyncio.run(run())
            with pytest.raises(InvalidCommit, match="ALREADY_BOUND"):
                admission.bind_startup(inputs)
            original_clock = current.runtime.clock
            current.runtime.clock = ManualClock(
                original_clock.now_utc_ns(), original_clock.monotonic_ns()
            )
            try:
                with pytest.raises(InvalidCommit, match="NATIVE_OWNER_CHANGED"):
                    fence.check(intent)
            finally:
                current.runtime.clock = original_clock
            inputs.revoke()
            asyncio.run(run())
            assert counts(current) == before
            assert inputs.financial.repository.financial_snapshot() == original
        finally:
            admission.close()
            inputs.revoke()
