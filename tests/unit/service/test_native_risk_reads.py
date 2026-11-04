"""Actual FULL Store and native publication; fixture consent/market/clock are DATA."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution.test_reservations_handoff import handoff_rig
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service.native_risk_reads import NativeRiskReads
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError

if TYPE_CHECKING:
    from pathlib import Path

    from trader.risk.durable_repository import DurableRiskRepository
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.risk_wiring import DurableRiskPublication


def test_same_actual_published_states_are_detached_and_read_only(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        source = RiskPublicationRepository(rig.runtime.core_writer)
        before = source.load()
        expected = rig.durable.repository.read(RiskBook.LIVE)
        assert expected is not None
        states = reads.states()
        assert states == expected.states
        assert states is not expected.states
        assert states is not None
        assert states[0] is not expected.states[0]
        assert source.load() == before
        assert reads.states() == states


def test_closing_original_store_makes_captured_reader_unavailable(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        assert reads.states() is not None
        rig.runtime.close()
        assert reads.states() is None


def test_actual_foreign_writer_cannot_supply_service_risk_state(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        before = RiskPublicationRepository(one.runtime.core_writer).load()
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            NativeRiskReads(one.runtime, two.durable)
        assert RiskPublicationRepository(one.runtime.core_writer).load() == before


def test_replaced_store_writer_refuses_even_an_identical_foreign_financial_head(
    tmp_path: Path,
) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        reads = NativeRiskReads(one.runtime, one.durable)
        original = one.durable._store.owner  # Corrupt the actual owner binding.
        assert (
            one.durable.repository.financial_digest() == two.durable.repository.financial_digest()
        )
        one.durable._store.owner = two.runtime.core_writer
        try:
            assert reads.states() is None
        finally:
            one.durable._store.owner = original


@pytest.mark.parametrize("foreign", [None, True, object()])
def test_foreign_runtime_or_publication_refused(tmp_path: Path, foreign: object) -> None:
    with handoff_rig(tmp_path) as rig:
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            NativeRiskReads(cast("ExecutionStoreRuntime", foreign), rig.durable)
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            NativeRiskReads(rig.runtime, cast("DurableRiskPublication", foreign))


def test_changed_service_clock_and_replaced_publication_never_show_ready_data(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        clock = rig.runtime.clock
        rig.runtime.clock = ManualClock(clock.now_utc_ns())
        try:
            assert reads.states() is None
            with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
                NativeRiskReads(rig.runtime, rig.durable)
        finally:
            rig.runtime.clock = clock
        repository = rig.durable.repository
        rig.durable.repository = cast("DurableRiskRepository", object())
        try:
            assert reads.states() is None
        finally:
            rig.durable.repository = repository


def test_actual_financial_head_deletion_refuses_old_ram_snapshot(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        assert reads.states() is not None
        # Deliberate external corruption of this disposable test DB, after its append-only fence.
        rig.runtime.core_writer.call(
            lambda writer: writer.execute("DROP TRIGGER risk_publication_no_delete")
        )
        rig.runtime.core_writer.call(lambda writer: writer.execute("DELETE FROM risk_publication"))
        assert reads.states() is None


def test_missing_financial_table_is_translated_inside_store(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        rig.runtime.core_writer.call(lambda writer: writer.execute("DROP TABLE risk_publication"))
        assert reads.states() is None


@pytest.mark.parametrize("changed", [True, 0, -1, None, "500", 501])
def test_wait_kind_or_value_drift_refuses_before_any_writer_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: object
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        original = rig.runtime.journal_timeout_ms

        def unexpected_io(*_args: object, **_kwargs: object) -> object:
            pytest.fail("changed wait reached a writer call")

        rig.runtime.journal_timeout_ms = cast("int", changed)
        try:
            with monkeypatch.context() as patch:
                patch.setattr(WriterThread, "call", unexpected_io)
                assert reads.states() is None
                if type(changed) is not int or changed <= 0:
                    with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_WAIT_REQUIRED"):
                        NativeRiskReads(rig.runtime, rig.durable)
        finally:
            rig.runtime.journal_timeout_ms = original


def test_real_writer_queue_timeout_returns_unavailable_without_financial_write(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        owner = rig.runtime.core_writer
        source = RiskPublicationRepository(owner)
        before = source.load()
        entered, release = Event(), Event()

        def hold() -> None:
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test scheduling release did not arrive")

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(owner.call, lambda _writer: hold())
            try:
                assert entered.wait(5)
                assert reads.states() is None
            finally:
                release.set()
            assert future.result(timeout=5) is None
        assert source.load() == before


def test_real_busy_publication_lock_never_outlives_the_registered_read_wait(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        lock = rig.durable.repository._publication
        with ThreadPoolExecutor(max_workers=1) as pool:
            lock.acquire()
            try:
                future = pool.submit(reads.states)
                assert future.result(timeout=rig.runtime.journal_timeout_ms / 1000) is None
            finally:
                lock.release()


@pytest.mark.parametrize("wait", [True, 0, -1])
def test_native_observer_refuses_unregistered_wait_shapes(tmp_path: Path, wait: int) -> None:
    with handoff_rig(tmp_path) as rig:
        source = RiskPublicationRepository(rig.runtime.core_writer)
        before = source.load()
        with pytest.raises(AuditWriteError, match="DB_FINANCIAL_READ_WAIT_REQUIRED"):
            source.observe_head(timeout_ms=wait)
        assert source.load() == before
