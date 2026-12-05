"""Real native OMS/financial Store transitions, synthetic exchange/business DATA.

No live exchange, sender/effect consumer, UID/approval or whole-engine proof.
NativeFillRig performs original native TX1; no receipt or financial root is forged.
"""

import asyncio
from dataclasses import replace
from pathlib import Path
from threading import Event, Thread, current_thread
from typing import NoReturn, cast

import pytest

from tests.unit.execution.test_native_oms_outcome import (
    assert_current,
    dispatch_row,
    financial_count,
    native_created_rig,
    native_fill_rig,
    native_sent_rig,
    partial,
)
from tests.unit.execution.test_oms import audit_head, evidence_count, outbox, stored_order
from tests.unit.execution.test_oms_fills import fill_count
from tests.unit.execution.test_order_table import native
from tests.unit.execution.test_reservations_handoff import clock_config
from trader.execution.oms import OMS
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service import oms_runtime as module
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.oms_runtime import OmsRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderState,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationPhase, empty_ledger


def test_real_ack_fill_successors_and_duplicates_use_same_owners_without_double_write(
    tmp_path: Path,
) -> None:
    with native_sent_rig(tmp_path) as current:
        owner = OmsRuntime(current.risk.runtime, current.risk.durable)
        assert type(owner.oms) is OMS
        assert type(owner.publication) is NativeOmsPublication
        assert owner.oms._owner is current.fill.journal.owner
        assert owner.publication._oms is owner.oms
        initial = financial_count(current)
        initial_audit = audit_head(current.fill)
        ack = native(
            current.fill.order, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000
        )
        accepted = owner.acknowledge(current.fill.dispatch.key, current.fill.order, ack)
        assert accepted.order.state is OrderState.ACKED
        assert evidence_count(current.fill) == 1
        assert audit_head(current.fill).sequence > initial_audit.sequence
        assert outbox(current.fill)[-1].kind == "ORDER_SUBMITTED"
        assert financial_count(current) == initial
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        assert owner.acknowledge(current.fill.dispatch.key, current.fill.order, ack).duplicate
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        latest = replace(current, fill=replace(current.fill, order=accepted.order))
        evidence = partial(latest)
        filled = owner.fill(latest.fill.dispatch.key, latest.fill.order, evidence)
        assert filled.order.state is OrderState.PARTIALLY_FILLED
        assert tuple(e.kind for e in filled.effects) == (
            EffectKind.PROTECT_FILL,
            EffectKind.VERIFY_ORDER,
        )
        assert financial_count(current) == initial + 1
        assert audit_head(current.fill).sequence > previous[1].sequence
        published = current.risk.durable.repository.read(RiskBook.LIVE)
        assert published is not None
        assert published.ledger == filled.ledger
        assert fill_count(current.fill) == 1
        assert evidence_count(current.fill) == 2
        assert outbox(current.fill)[-1].kind == "ORDER_PARTIAL_FILL"
        snapshot = current.risk.durable.repository.financial_snapshot()
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        assert owner.fill(latest.fill.dispatch.key, filled.order, evidence).duplicate
        assert current.risk.durable.repository.financial_snapshot() == snapshot
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        assert_current(current)
        owner.close()
        owner.close()
        with pytest.raises(RuntimeError, match="OMS_RUNTIME_CLOSED"):
            _ = owner.oms
        assert current.risk.runtime.core_writer is current.fill.journal.owner
        assert current.risk.durable.is_durable()


def test_real_never_sent_o2_releases_reservation_commits_audit_outbox_and_replays(
    tmp_path: Path,
) -> None:
    with native_created_rig(tmp_path) as current:
        owner = OmsRuntime(current.risk.runtime, current.risk.durable)
        count = financial_count(current)
        initial_audit = audit_head(current.fill)
        evidence = LocalEvidence(LocalAction.NOT_SENT, 11_000_000_000)
        result = owner.outcome(current.fill.dispatch.key, current.fill.order, evidence)
        assert result.order.state is OrderState.REJECTED
        assert audit_head(current.fill).sequence > initial_audit.sequence
        published = current.risk.durable.repository.read(RiskBook.LIVE)
        assert published is not None
        assert published.ledger == result.ledger
        assert result.ledger.items[0].phase is ReservationPhase.RELEASED
        assert result.ledger.items[0].retained_units == 0
        assert tuple(e.kind for e in result.effects) == (
            EffectKind.INTENT_FAILED,
            EffectKind.RELEASE_RESERVATION,
        )
        assert dispatch_row(current).state == "NOT_SENT"
        assert outbox(current.fill)[-1].kind == "ORDER_REJECTED"
        assert financial_count(current) == count + 1
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        assert owner.outcome(current.fill.dispatch.key, current.fill.order, evidence).duplicate
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        assert financial_count(current) == count + 1
        assert_current(current)


@pytest.mark.parametrize("replace_owner", [False, True])
def test_foreign_real_store_with_same_clock_refused_without_closing_either_owner(
    tmp_path: Path, replace_owner: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    original, other_path = tmp_path / "original", tmp_path / "other"
    original.mkdir(mode=0o700)
    other_path.mkdir(mode=0o700)
    with native_fill_rig(original) as current:
        store = current.risk.runtime
        component = OmsRuntime(store, current.risk.durable)
        other = ExecutionStoreRuntime(store.clock, journal_timeout_ms=store.journal_timeout_ms)
        try:
            other.open_writer(core_database_settings(other_path), wait_for_dead_holder=True)
            assert other.clock is store.clock
            if replace_owner:
                with monkeypatch.context() as changed:
                    changed.setattr(store, "_core", other.core_writer)
                    with pytest.raises(ValueError, match="OMS_CORE_WRITER_CHANGED"):
                        _ = component.publication
            else:
                with pytest.raises(ValueError, match="OMS_SAME_FINANCIAL_WRITER_REQUIRED"):
                    OmsRuntime(other, current.risk.durable)
            assert other.core_writer.clock is store.clock
            assert_current(current)
        finally:
            other.close()


@pytest.mark.parametrize("drift", ["wait", "store-clock", "writer-clock", "closed", "publication"])
def test_closed_or_drifted_bindings_refuse_before_any_oms_write(
    tmp_path: Path, drift: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native_fill_rig(tmp_path) as current:
        store, financial = current.risk.runtime, current.risk.durable
        component = OmsRuntime(store, financial)
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        with monkeypatch.context() as changed:
            if drift == "wait":
                changed.setattr(store, "journal_timeout_ms", 501)
            elif drift == "store-clock":
                changed.setattr(store, "clock", ManualClock(current.risk.world.inputs.now_utc_ns))
            elif drift == "writer-clock":
                changed.setattr(current.fill.journal.owner, "clock", ManualClock(0))
            elif drift == "closed":
                current.fill.journal.owner.close()
            else:
                replacement = DurableRiskPublication(
                    store.core_writer,
                    states=(current.risk.world.state,),
                    ledgers=(empty_ledger(RiskBook.LIVE),),
                    clock_config=clock_config(current.risk.world),
                )
                changed.setattr(financial, "repository", replacement.repository)
            with pytest.raises((ValueError, WriterClosedError)):
                component.fill(current.fill.dispatch.key, current.fill.order, partial(current))
        if drift != "closed":
            assert (
                stored_order(current.fill),
                audit_head(current.fill),
                outbox(current.fill),
            ) == previous
            assert_current(current)


def test_partial_constructor_failure_does_not_close_or_mutate_borrowed_owners(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native_fill_rig(tmp_path) as current:
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        snapshot = current.risk.durable.repository.financial_snapshot()

        def refuse(_oms: OMS, _financial: DurableRiskPublication) -> NoReturn:
            raise OSError("DATA constructor refused")

        monkeypatch.setattr(module, "NativeOmsPublication", refuse)
        with pytest.raises(OSError, match="DATA constructor refused"):
            OmsRuntime(current.risk.runtime, current.risk.durable)
        assert current.risk.runtime.core_writer is current.fill.journal.owner
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        assert current.risk.durable.repository.financial_snapshot() == snapshot
        assert_current(current)


def test_owned_async_startup_keeps_loop_live_and_cancelled_observer_retains_native_constructor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415 -- New-feature fixture only.

    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_sent_rig(directory) as current:
        entered, release = Event(), Event()

        def block(_writer: object) -> None:
            entered.set()
            assert release.wait(3)

        async def case() -> None:
            owner = module.AsyncOmsRuntime(config, current.risk.runtime, current.risk.durable)
            threads: list[Thread] = []
            loop = asyncio.get_running_loop()
            began = asyncio.Event()
            original_create = owner._create_native

            def observe() -> OmsRuntime:
                threads.append(current_thread())
                loop.call_soon_threadsafe(began.set)
                return original_create()

            monkeypatch.setattr(owner, "_create_native", observe)
            blocker = asyncio.get_running_loop().run_in_executor(
                None, current.risk.runtime.core_writer.call, block
            )
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                starting = asyncio.create_task(owner.start())
                async with asyncio.timeout(3):
                    await began.wait()
                assert not starting.done()
                assert owner._startup.uncollected
                starting.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await starting
                assert owner._startup.uncollected
                before_reap = owner.physical_reaped
                assert not before_reap
                release.set()
                await blocker
                await owner.reap()
                assert owner.physical_reaped
                assert threads
                assert all(not thread.is_alive() for thread in threads)
                assert current.risk.runtime.core_writer is current.fill.journal.owner
            finally:
                release.set()
                await blocker
                await owner.reap()

        asyncio.run(case())
        assert_current(current)


@pytest.mark.parametrize("fault", ["same-value-foreign-clock", "rollback"])
def test_async_native_startup_rejects_clock_fault_without_starting_a_native_callback(
    tmp_path: Path, fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415 -- New-feature fixture only.

    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_fill_rig(directory) as current:
        clock = cast("ManualClock", current.risk.runtime.clock)
        clock.advance_ns(10)
        before = financial_count(current)

        async def case() -> None:
            owner = module.AsyncOmsRuntime(config, current.risk.runtime, current.risk.durable)
            try:
                with monkeypatch.context() as changed:
                    if fault == "rollback":
                        changed.setattr(clock, "_monotonic_ns", 9)
                    else:
                        changed.setattr(
                            current.risk.runtime, "clock", ManualClock(clock.now_utc_ns(), 10)
                        )
                    with pytest.raises(
                        ValueError, match=r"ASYNC_OMS_(CLOCK_REFUSED|BINDING_CHANGED)"
                    ):
                        await owner.start()
                    assert owner._startup._native is None
            finally:
                await owner.reap()
            assert owner.physical_reaped

        asyncio.run(case())
        assert financial_count(current) == before
        assert_current(current)
