"""Real same-paper.db startup/retirement; declared market/policy DATA is explicit."""

import asyncio
import gc
import threading
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service.test_app import settings_at
from tests.unit.store.test_e4_paper import _DeclaredFinancialData
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import AdmissionStamp, InvalidCommit
from trader.risk.memory_store import EvaluationRequest
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import CollectorUnavailable
from trader.risk.native_paper import NativePaperRiskRepository
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import ClockOffsetPolicy, SystemClock
from trader_domain.paper_financial import PaperFinancialPolicy, decode_financial
from trader_domain.paper_ports import PaperTransition
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_intent import TradeIntent
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId


def _physical_reaped(runtime: NativePaperRuntime) -> bool:
    return runtime._job.physical_reaped


class _UnavailableTime:
    async def server_time_ms(self) -> int:
        raise RuntimeError("PUBLIC_TIME_UNAVAILABLE")


class _UnavailablePreview:
    """Explicit absent market input; cannot donate a context or an approval."""

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        del intent, expected
        raise CollectorUnavailable("PUBLIC_MARKET_INPUT_UNAVAILABLE")


@contextmanager
def _financial(tmp_path: Path) -> Iterator[tuple[PaperRepository, OwnedClockConfig]]:
    declared = native_source()
    cut = decode_financial(declared.cut_json.encode("ascii"))
    policy = PaperFinancialPolicy.model_validate_json(declared.policy_json, strict=True)
    data = tmp_path / "paper-data"
    data.mkdir()
    clock = SystemClock()
    writer = WriterThread(
        paper_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        clock,
    )
    try:
        paper = PaperRepository(
            writer, financial_policy=policy, financial_source=_DeclaredFinancialData(cut)
        )
        transition = PaperTransition(
            format_version=1,
            scope=cut.states[0].scope,
            operation_id="PUBLIC-NATIVE-PAPER-GENESIS",
            operation="GENESIS",
            input_digest="0" * 64,
            expected_revision=0,
            utc_ns=cut.inputs.utc_ns,
            state=cut.states[0],
            orders=(),
            fills=(),
            events=(),
            wire_fault="NONE",
            reply_kind="NONE",
            reply_json="null",
        )
        # Original full financial GENESIS, before any native issuer exists.
        asyncio.run(paper.commit(transition))
        yield (
            paper,
            OwnedClockConfig(
                source=VenueId.BINANCE,
                policy=ClockOffsetPolicy(),
                clock=clock,
                time_source=_UnavailableTime(),
            ),
        )
    finally:
        writer.close()


def test_paper_runtime_owns_real_genesis_source_and_reaps_without_live_or_restored_claim(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                owner = await runtime.start()
                assert type(owner) is NativePaperRiskRepository
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                assert all(row.status is StateStatus.UNRESTORED for row in snapshot.states)
                source = await owner.capture_source_async(snapshot.stamp)
                assert source.economic_source == native_source()
                assert source.reservation_ledger == snapshot.ledger
                assert owner.virtual_account(RiskBook.PAPER) is None
                assert owner.paper_configuration(RiskBook.PAPER) is None
                assert owner.paper_guard(RiskBook.PAPER) is None
                with pytest.raises(RuntimeError, match="STARTS_ONCE"):
                    await runtime.start()
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)
            assert not paper.owner.closed  # Borrow ends; the original Store still owns disposal.
            with pytest.raises(InvalidCommit, match="unavailable"):
                await owner.capture_source_async(snapshot.stamp)

        asyncio.run(scenario())


def test_paper_runtime_cancelled_start_keeps_one_real_constructor_and_physical_writer_lease(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        entered, release = threading.Event(), threading.Event()

        def held(writer: WriterConnection) -> None:
            assert writer.transaction_active is False
            entered.set()
            assert release.wait(10)

        holder = threading.Thread(
            target=lambda: paper.owner.call(
                held,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        holder.start()
        assert entered.wait(10)

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            task = asyncio.create_task(runtime.start())
            try:
                for _ in range(100):
                    if runtime._job.pending:
                        break
                    await asyncio.sleep(0.001)
                assert runtime._job.pending
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert runtime._job.pending
                assert not _physical_reaped(runtime)
                assert not paper.owner.closed
                with pytest.raises(RuntimeError, match="LIFETIME_CHANGED"):
                    await runtime.start()
            finally:
                release.set()
                await runtime.close()
            assert _physical_reaped(runtime)
            assert runtime.repository is not None
            assert runtime.repository._closed

        try:
            asyncio.run(scenario())
        finally:
            release.set()
            holder.join(10)
        assert not holder.is_alive()
        kinds = paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        assert kinds == [(1,)]
        assert (
            paper.owner.call(
                lambda writer: AuditLog(writer, paper.owner.clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ).sequence
            > 0
        )


def test_paper_runtime_caller_release_gc_retains_actual_worker_owner_until_reap(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            await runtime.start()
            reference = weakref.ref(runtime)
            del runtime
            gc.collect()
            retained = reference()
            assert retained is not None
            assert retained.repository is not None
            assert retained._timer is not None
            assert not paper.owner.closed
            await retained.close()
            assert retained._job.physical_reaped
            assert retained._timer is None

        asyncio.run(scenario())


def test_paper_runtime_foreign_clock_refuses_before_any_worker_or_genesis(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        before = paper.owner.call(
            lambda writer: AuditLog(writer, paper.owner.clock).verify(),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )

        async def scenario() -> None:
            with pytest.raises(TypeError, match="ORIGINAL_OWNERS_REQUIRED"):
                NativePaperRuntime(settings, paper, replace(clock_config, clock=SystemClock()))

        asyncio.run(scenario())
        assert (
            paper.owner.call(
                lambda writer: AuditLog(writer, paper.owner.clock).verify(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == before
        )


def test_paper_runtime_replaced_original_financial_owner_refuses_source_without_write(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            owner = await runtime.start()
            snapshot = owner.read(RiskBook.PAPER)
            assert snapshot is not None
            financial = paper.financial
            try:
                paper.financial = None
                with pytest.raises(InvalidCommit, match="backend lifetime changed"):
                    await owner.capture_source_async(snapshot.stamp)
                assert not runtime._job.uncollected
            finally:
                paper.financial = financial
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())


def test_paper_runtime_foreign_book_source_refuses_before_native_read(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                owner = await runtime.start()
                with pytest.raises(InvalidCommit, match="original task operation required"):
                    await owner.capture_source_async(AdmissionStamp(RiskBook.LIVE, 0, "0" * 64))
                assert not runtime._job.uncollected
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())


def test_actual_risk_engine_refusal_waits_one_native_full_step_without_a_live_alias(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                owner = await runtime.start()
                intent = on_book(entry_case(), RiskBook.PAPER)[0]
                engine = RiskEngine(owner, _UnavailablePreview())
                answer = await engine.evaluate(intent)
                assert answer.approval is None
                assert answer.protection_approval is None
                receipt = owner.lookup(EvaluationRequest(intent))
                assert receipt is not None
                assert receipt.answer == answer
                assert receipt.after.revision == receipt.before.revision + 1 == 1
                assert len(receipt.records) == 1
                assert engine.audit_failures == 0
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                source = await owner.capture_source_async(snapshot.stamp)
                assert source.risk_revision == 1
                assert source.risk_audit_head == receipt.records[-1].record_hash
                assert source.economic_source == native_source()
                assert all(row.status is StateStatus.UNRESTORED for row in snapshot.states)
                # Original idempotence: no second publication/record for the same intent.
                assert await engine.evaluate(intent) == answer
                assert owner.read(RiskBook.PAPER) == snapshot
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())
        assert paper.owner.call(lambda writer: writer.query(
            "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
        ), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(2,)]


def test_cancelled_real_risk_publication_retains_writer_then_refuses_late_commit(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        entered, release = threading.Event(), threading.Event()

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            owner = await runtime.start()
            original = owner.read(RiskBook.PAPER)
            assert original is not None

            def hold(writer: WriterConnection) -> None:
                assert not writer.transaction_active
                entered.set()
                assert release.wait(10)

            holder = threading.Thread(target=lambda: paper.owner.call(
                hold, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            ))
            holder.start()
            assert await asyncio.to_thread(entered.wait, 10)
            engine = RiskEngine(owner, _UnavailablePreview())
            task = asyncio.create_task(engine.evaluate(on_book(entry_case(), RiskBook.PAPER)[0]))
            try:
                for _ in range(100):
                    if runtime._job.pending:
                        break
                    await asyncio.sleep(0.001)
                assert runtime._job.pending
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert runtime._job.pending
                assert not _physical_reaped(runtime)
                assert owner.read(RiskBook.PAPER) == original
            finally:
                release.set()
                with pytest.raises(InvalidCommit, match="lifetime/root/task changed") as caught:
                    await runtime.close()
                await asyncio.to_thread(holder.join, 10)
            assert not holder.is_alive()
            assert _physical_reaped(runtime)
            assert runtime._failure is caught.value
            assert runtime._timer is not None  # Failed uncertainty is still loop-owned.
            assert owner.read(RiskBook.PAPER) == original
            assert owner._works

        try:
            asyncio.run(scenario())
        finally:
            release.set()
        assert paper.owner.call(lambda writer: writer.query(
            "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
        ), wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == [(1,)]
