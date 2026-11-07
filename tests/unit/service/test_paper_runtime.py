"""Real same-paper.db startup/retirement; declared market/policy DATA is explicit."""

import asyncio
import copy
import gc
import threading
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.service.test_app import settings_at
from tests.unit.store.runtime_support import Background, HeldWriter, queued_jobs, wait_until
from tests.unit.store.test_e4_paper import _DeclaredFinancialData
from trader.config.settings import Settings
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import CollectorUnavailable
from trader.risk.memory_store import (
    AdmissionStamp,
    EvaluationRequest,
    InvalidCommit,
    PreparedDecision,
    Stale,
)
from trader.risk.native_paper import (
    _NATIVE_PAPER_WORK_SEAL,
    NativePaperBackend,
    NativePaperRiskRepository,
    NativePaperWork,
    PaperDecisionCalculation,
    _ExpiryCut,
    _issue_native_paper_backend,
    _issue_native_paper_commit,
    _issue_native_paper_publisher,
    _make_native_paper_issuer,
    encode_paper_root,
)
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import _NATIVE_PAPER_ISSUER, PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_configuration import NativePaperConfiguration
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.clock import ClockOffsetPolicy, SystemClock
from trader_domain.paper_financial import PaperFinancialPolicy, decode_financial
from trader_domain.paper_ports import PaperTransition
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_state import StateStatus
from trader_domain.risk_verdict import check_record
from trader_domain.venues import VenueId


def _physical_reaped(runtime: NativePaperRuntime) -> bool:
    return runtime._job.physical_reaped


async def _started(runtime: NativePaperRuntime) -> NativePaperRiskRepository:
    # Finite test observation, never a new product/work horizon or constructor.
    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
        while True:
            owner = await runtime.start()
            if owner is not None:
                return owner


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
                owner = await _started(runtime)
                assert owner is not None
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
                assert await runtime.start() is owner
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
            await _started(runtime)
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
            owner = await _started(runtime)
            assert owner is not None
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
                owner = await _started(runtime)
                assert owner is not None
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
                owner = await _started(runtime)
                assert owner is not None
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
        assert paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(2,)]


def test_cancelled_real_risk_publication_retains_writer_then_refuses_late_commit(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        entered, release = threading.Event(), threading.Event()

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            owner = await _started(runtime)
            assert owner is not None
            original = owner.read(RiskBook.PAPER)
            assert original is not None

            def hold(writer: WriterConnection) -> None:
                assert not writer.transaction_active
                entered.set()
                assert release.wait(10)

            holder = threading.Thread(
                target=lambda: paper.owner.call(
                    hold,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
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
        assert paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(1,)]


def test_unissued_exact_work_is_refused_before_any_new_writer_job(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                owner = await _started(runtime)
                assert owner is not None
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                # Even a private constructor's exact class/seal is NOT issuance.
                foreign = NativePaperWork(owner, snapshot.stamp, None, seal=_NATIVE_PAPER_WORK_SEAL)
                with pytest.raises(InvalidCommit, match="issued native PAPER work registry"):
                    await runtime._capture(foreign)
                assert not runtime._job.uncollected
                assert owner._works == {}
                assert owner.read(RiskBook.PAPER) == snapshot
            finally:
                await runtime.close()

        asyncio.run(scenario())


def _pause_actual_full(monkeypatch: pytest.MonkeyPatch) -> tuple[threading.Event, threading.Event]:
    """Observe after original SQLite FULL, then hold ONLY its caller's return."""
    committed, release = threading.Event(), threading.Event()
    original = WriterConnection.transaction

    @contextmanager
    def pause(writer: WriterConnection) -> Iterator[None]:
        with original(writer):
            yield
        committed.set()
        assert release.wait(10)

    monkeypatch.setattr(WriterConnection, "transaction", pause)
    return committed, release


@pytest.mark.parametrize("mode", ["cancel", "expire"])
def test_real_full_is_accounted_after_observer_loss_and_preserves_restrictive_clock(  # noqa: PLR0915 -- One closed original native-method/FULL retirement boundary.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> NativePaperRiskRepository:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            owner = await _started(runtime)
            assert owner is not None
            before = owner.read(RiskBook.PAPER)
            assert before is not None
            before_clock = owner._capture_root().clock
            committed, release = _pause_actual_full(monkeypatch)
            task = asyncio.create_task(
                RiskEngine(owner, _UnavailablePreview()).evaluate(
                    on_book(entry_case(), RiskBook.PAPER)[0],
                )
            )
            try:
                assert await asyncio.to_thread(committed.wait, 10)
                # Independent original native reader proves the actual COMMIT,
                # while the financial Writer callback is still held.
                rows = await paper.owner.read_snapshot(
                    lambda reader, _check: reader.query(
                        "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
                    ),
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                assert rows == [(2,)]
                assert owner.read(RiskBook.PAPER) == before
                owner.clock_source().invalidate()
                restrictive = owner._capture_root().clock
                assert restrictive is not before_clock
                assert restrictive.snapshot.invalidated
                if mode == "cancel":
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    answer = await task  # Original registered observer timeout, no raised budget.
                    assert answer.approval is None
                assert runtime._job.pending
                assert not _physical_reaped(runtime)
            finally:
                release.set()
                await runtime.close()
            assert _physical_reaped(runtime)
            assert owner._closed
            assert owner._works == {}
            after = owner.read(RiskBook.PAPER)
            assert after is not None
            assert after.stamp.revision == before.stamp.revision + 1
            assert owner._capture_root().clock is restrictive
            assert owner._capture_root().clock.snapshot.invalidated
            assert paper._native_commits == {}
            assert paper._native_returns == {}
            with pytest.raises(InvalidCommit, match="unavailable"):
                await owner.capture_source_async(after.stamp)
            return owner

        owner = asyncio.run(scenario())
        persisted = paper.restore_native_risk()
        assert owner._digest == persisted.risk_digest
        assert owner._capture_root().head == persisted.source.risk_audit_head
        snapshot = owner.read(RiskBook.PAPER)
        assert snapshot is not None
        assert snapshot.stamp.revision == persisted.source.risk_revision


def test_pending_paper_start_observes_one_original_constructor_and_reuses_same_result(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        entered, release = threading.Event(), threading.Event()

        def hold(writer: WriterConnection) -> None:
            assert not writer.transaction_active
            entered.set()
            assert release.wait(10)

        holder = threading.Thread(
            target=lambda: paper.owner.call(
                hold,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        holder.start()
        assert entered.wait(10)

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                assert await runtime.start() is None
                assert runtime._job.pending
                assert runtime._starting
                assert not runtime._closed
                assert runtime.repository is None
                release.set()
                first, second = await asyncio.gather(_started(runtime), _started(runtime))
                owner = first
                assert second is owner
                assert await runtime.start() is owner
                assert paper._native_owner is owner
                assert not runtime._job.uncollected
            finally:
                release.set()
                await runtime.close()
            assert _physical_reaped(runtime)

        try:
            asyncio.run(scenario())
        finally:
            release.set()
            holder.join(10)
        assert not holder.is_alive()
        assert paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(1,)]


@pytest.mark.parametrize("tamper", ["unit", "expected", "registry"])
def test_actual_issued_work_altered_unit_is_refused_before_effect(  # noqa: PLR0915 -- One actual issued-work/held-Writer tamper schedule.
    tmp_path: Path, tamper: str
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        entered, release = threading.Event(), threading.Event()

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            owner = await _started(runtime)
            assert owner is not None
            before = owner.read(RiskBook.PAPER)
            assert before is not None

            def hold(writer: WriterConnection) -> None:
                assert not writer.transaction_active
                entered.set()
                assert release.wait(10)

            holder = threading.Thread(
                target=lambda: paper.owner.call(
                    hold,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            holder.start()
            assert await asyncio.to_thread(entered.wait, 10)
            task = asyncio.create_task(
                RiskEngine(owner, _UnavailablePreview()).evaluate(
                    on_book(entry_case(), RiskBook.PAPER)[0],
                )
            )
            try:
                for _ in range(100):
                    if runtime._job.pending:
                        break
                    await asyncio.sleep(0.001)
                assert runtime._job.pending
                assert len(owner._works) == 1
                work, captured = next(iter(owner._works.items()))
                assert captured.unit_json is work._unit_json
                if tamper == "unit":
                    work._unit_json = b"{}"  # Real issued work, not a fake repository.
                elif tamper == "expected":
                    object.__setattr__(work._expected, "revision", work._expected.revision + 1)
                else:
                    owner._works = dict(owner._works)
                release.set()
                answer = await task
                assert answer.approval is None
                expected = (
                    "work registry identity required"
                    if tamper == "registry"
                    else "immutable work capture changed"
                )
                with pytest.raises(InvalidCommit, match=expected):
                    await runtime.close()
                assert _physical_reaped(runtime)
                assert owner.read(RiskBook.PAPER) == before
                assert owner._works  # No invented proof clearing unknown failed work.
            finally:
                release.set()
                await asyncio.to_thread(holder.join, 10)
            assert not holder.is_alive()

        try:
            asyncio.run(scenario())
        finally:
            release.set()
        assert paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(1,)]


@pytest.mark.parametrize("publisher_mode", ["physical", "no_change", "read"])
def test_fabricated_callback_result_and_hash_consistent_receipt_are_not_native_full(
    tmp_path: Path,
    publisher_mode: str,
) -> None:
    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            # Genuine backend/owner, constructed on a completed actual worker;
            # ONLY the callback below is explicit hostile test DATA.
            await asyncio.to_thread(paper.initialize_native_risk)
            backend = await asyncio.to_thread(paper.native_binding)
            owner = await asyncio.to_thread(
                lambda: NativePaperRiskRepository(
                    backend,
                    clock_config=clock_config,
                )
            )
            before, digest = owner._capture_root(), owner._digest
            snapshot = owner.read(RiskBook.PAPER)
            assert snapshot is not None
            actual_stamp = snapshot.stamp
            old_read = await asyncio.to_thread(paper.native_risk_source)

            class ForeignPublisher:
                def __init__(self) -> None:
                    self.repository, self._backend = owner, backend

                async def publish(self, work: NativePaperWork) -> PaperDecisionCalculation:
                    if publisher_mode == "no_change":
                        fake = PaperDecisionCalculation(before, None, Stale(actual_stamp), None)
                        work._physical_result = fake
                        work._publication, work._cut = paper._risk_publication, paper._financial_cut
                        return fake
                    fake = PaperDecisionCalculation(
                        before, before, Stale(actual_stamp), encode_paper_root(before)
                    )
                    receipt = _issue_native_paper_commit(
                        work, work._capture, fake, paper.owner, "a" * 64
                    )
                    work._physical_commit, work._physical_result = receipt, fake
                    # Exact models, seals, Task, root and digest still cannot
                    # authenticate a COMMIT absent the original Store registry.
                    owner._account_physical(work, receipt)
                    return fake

                async def capture(self, work: NativePaperWork) -> NativePaperSourceV2:
                    work._physical_result = old_read
                    work._publication, work._cut = paper._risk_publication, paper._financial_cut
                    return old_read

                async def retire(self) -> None:
                    return None  # No job was submitted by this DATA collaborator.

            foreign = ForeignPublisher()
            owner.bind_publisher(
                _issue_native_paper_publisher(
                    foreign.publish,
                    foreign.capture,
                    foreign.retire,
                    owner,
                    backend,
                )
            )
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            answer = RiskEngine(owner, _UnavailablePreview())._evaluate_fault(intent, "source")
            record = check_record(
                intent, answer.verdict, prev_hash=snapshot.stamp.audit_head, at_utc_ns=0
            )
            unit = PreparedDecision(
                EvaluationRequest(intent),
                snapshot.stamp,
                answer,
                (),
                (record,),
                None,
                None,
                snapshot.ledger,
            )
            expected = (
                "ACTUAL_FULL_REGISTRY_RECEIPT_REQUIRED"
                if publisher_mode == "physical"
                else "ACTUAL_WRITER_RETURN_REQUIRED"
            )
            operation = (
                owner.capture_source_async(actual_stamp)
                if publisher_mode == "read"
                else owner.commit_async(unit)
            )
            with pytest.raises(RepositoryError, match=expected):
                await operation
            assert owner._capture_root() is before
            assert owner._digest == digest
            assert paper._native_commits == {}
            assert paper._native_returns == {}
            owner.close()

        asyncio.run(scenario())
        assert paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(1,)]


def test_native_paper_start_restores_actual_20k_audit_history_with_live_loop(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, clock_config):
        paper.initialize_native_risk()

        def history(writer: WriterConnection) -> None:
            audit = AuditLog(writer, paper.owner.clock)
            context = AuditContext("SYSTEM", "paper.history.data", RiskBook.PAPER)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending("PUBLIC_PAPER_HISTORY", {"index": index}, context)

        paper.owner.call(history, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            ticks = 0

            async def heartbeat() -> None:
                nonlocal ticks
                while True:
                    ticks += 1
                    await asyncio.sleep(0.001)

            ticker = asyncio.create_task(heartbeat())
            try:
                owner = None
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    while owner is None:
                        owner = await _started(runtime)
                assert ticks > 0
                assert owner is not None
                assert await runtime.start() is owner
                assert paper._native_owner is owner
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                assert snapshot.stamp.revision == 0
                assert all(row.status is StateStatus.UNRESTORED for row in snapshot.states)
                source = await owner.capture_source_async(snapshot.stamp)
                assert source.economic_source == native_source()
            finally:
                ticker.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await ticker
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())
        assert paper.owner.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM audit_log WHERE action='PUBLIC_PAPER_HISTORY'",
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ) == [(20_000,)]


def test_native_expiry_missing_owned_time_submits_no_work_or_lifecycle_event(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, configured):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, configured)
            try:
                owner = await _started(runtime)
                before, digest = owner._capture_root(), owner._digest
                assert await owner.expire_due_async(RiskBook.PAPER) is None
                assert owner._capture_root() is before
                assert owner._digest == digest
                assert owner._works == {}
                assert owner._expiry_cuts == {}
                assert not runtime._job.uncollected
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_native_expiry_future_time_donation_is_not_owner_issued_cut(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, configured):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, configured)
            try:
                owner = await _started(runtime)
                before, digest = owner._capture_root(), owner._digest
                task = asyncio.current_task()
                assert task is not None
                donated = _ExpiryCut(
                    owner,
                    before,
                    task,
                    owner._clock_controller,
                    paper.owner.clock,
                    owner._configuration,
                    2**62,
                )
                with pytest.raises(InvalidCommit, match="original issued clock cut"):
                    NativePaperWork(
                        owner,
                        owner._current(before, RiskBook.PAPER),
                        None,
                        seal=_NATIVE_PAPER_WORK_SEAL,
                        expiry=donated,
                    )
                assert owner._capture_root() is before
                assert owner._digest == digest
                assert owner._works == {}
                assert owner._expiry_cuts == {}
                assert not runtime._job.uncollected
            finally:
                await runtime.close()

        asyncio.run(scenario())


@pytest.mark.parametrize("counterfeit", ["foreign", "real_class_shell"])
def test_backend_origin_rejects_unissued_source_before_any_callback(
    tmp_path: Path, counterfeit: str
) -> None:
    with _financial(tmp_path) as (paper, _configured):

        class ForeignSourceData:
            # Genuine borrowed owner/financial references still are not issuance.
            owner = paper.owner
            financial = paper.financial

        source = (
            ForeignSourceData() if counterfeit == "foreign" else object.__new__(PaperRepository)
        )
        before = paper._native_backend
        with pytest.raises(InvalidCommit, match="completed original source instance"):
            _issue_native_paper_backend(source)
        assert paper._native_backend is before
        assert not paper.owner.closed


@pytest.mark.parametrize("attempt", ["duplicate_capsule", "direct_ticket"])
def test_backend_origin_cannot_remint_original_definition_or_binding_ticket(
    tmp_path: Path, attempt: str
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, configured):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, configured)
            try:
                owner = await _started(runtime)
                actual = owner._store
                assert actual is paper._native_backend
                actual.check_metadata()
                if attempt == "duplicate_capsule":
                    with pytest.raises(InvalidCommit, match="declaration is not original"):
                        _make_native_paper_issuer()
                    copied = replace(_NATIVE_PAPER_ISSUER)
                    with pytest.raises(InvalidCommit, match="canonical concrete issuer"):
                        NativePaperBackend(paper, issuer=copied, ticket=object())
                else:
                    with pytest.raises(InvalidCommit, match="one-use original binding ticket"):
                        NativePaperBackend(paper, issuer=_NATIVE_PAPER_ISSUER, ticket=object())
                assert paper._native_backend is actual
                assert actual._issuer is _NATIVE_PAPER_ISSUER
                assert owner._works == {}
                actual.check_metadata()
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_real_completed_source_has_one_registered_backend_and_original_startup_owner(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, configured):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, configured)
            try:
                owner = await _started(runtime)
                backend = owner._store
                assert type(backend) is NativePaperBackend
                assert backend is paper._native_backend
                assert backend._source is paper
                assert backend._issuer is _NATIVE_PAPER_ISSUER
                assert await asyncio.to_thread(paper.native_binding) is backend
                assert await runtime.start() is owner
                backend.check_metadata()
                assert not owner._works
            finally:
                await runtime.close()

        asyncio.run(scenario())


def test_completed_original_source_constructor_cannot_be_replayed(tmp_path: Path) -> None:
    with _financial(tmp_path) as (paper, _configured):
        owner, financial = paper.owner, paper.financial
        with pytest.raises(InvalidCommit, match="constructor cannot be replayed"):
            PaperRepository.__init__(paper, owner)
        assert paper.owner is owner
        assert paper.financial is financial
        assert paper._native_backend is None
        assert not owner.closed


@pytest.mark.parametrize("replayed_owner", ["same_writer", "foreign_writer"])
def test_retained_original_constructor_cannot_remint_for_changed_completed_owner(
    tmp_path: Path, replayed_owner: str
) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    with _financial(one) as (paper, _first), _financial(two) as (other, _second):

        async def scenario() -> None:
            first = await asyncio.to_thread(paper.native_binding)
            former = weakref.ref(first)
            owner = paper.owner if replayed_owner == "same_writer" else other.owner
            financial = paper.financial
            assert financial is not None
            # Deliberately invoke the retained ORIGINAL ctor, not its replay guard.
            # These are real native owner/policy/source objects, no fake writer.
            await asyncio.to_thread(
                _NATIVE_PAPER_ISSUER.constructor,
                paper,
                owner,
                financial_policy=financial.policy,
                financial_source=financial.source,
            )
            assert paper.owner is owner
            assert paper.financial is not financial
            assert paper._native_backend is None
            del first
            gc.collect()
            assert former() is None
            with pytest.raises(InvalidCommit, match="original constructor owner changed"):
                await asyncio.to_thread(paper.native_binding)
            assert paper._native_backend is None
            assert not owner.closed

        asyncio.run(scenario())


def test_completed_constructor_clock_identity_cannot_be_replaced_before_binding(
    tmp_path: Path,
) -> None:
    with _financial(tmp_path) as (paper, _configured):
        original = paper.owner.clock
        replacement = SystemClock()
        paper.owner.clock = replacement
        try:
            with pytest.raises(InvalidCommit, match="original constructor owner changed"):
                paper.native_binding()
            assert paper._native_backend is None
        finally:
            paper.owner.clock = original


def test_issued_backend_tombstone_survives_gc_with_unchanged_completed_source(
    tmp_path: Path,
) -> None:
    with _financial(tmp_path) as (paper, _configured):

        async def scenario() -> None:
            first = await asyncio.to_thread(paper.native_binding)
            former = weakref.ref(first)
            owner, financial, clock = paper.owner, paper.financial, paper.owner.clock
            paper._native_backend = None
            del first
            gc.collect()
            assert former() is None
            assert paper.owner is owner
            assert paper.financial is financial
            assert paper.owner.clock is clock
            with pytest.raises(InvalidCommit, match="original backend already issued"):
                await asyncio.to_thread(paper.native_binding)
            assert paper._native_backend is None
            assert not owner.closed

        asyncio.run(scenario())


@contextmanager
def _existing_financial_store(
    settings: Settings,
) -> Iterator[
    tuple[ExecutionStoreRuntime, OwnedClockConfig, PaperFinancialPolicy, _DeclaredFinancialData]
]:
    """Original financial GENESIS, physically closed before the real Store reopens it."""
    declared = native_source()
    cut = decode_financial(declared.cut_json.encode("ascii"))
    policy = PaperFinancialPolicy.model_validate_json(declared.policy_json, strict=True)
    source = _DeclaredFinancialData(cut)
    data = Path(settings.bootstrap.paths.data_dir)
    clock = SystemClock()
    configured = OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy(),
        clock=clock,
        time_source=_UnavailableTime(),
    )
    prior = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        prior.open_writer(core_database_settings(data), wait_for_dead_holder=True)
        prior.open_paper(paper_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        seed = prior.open_paper_repository(financial_policy=policy, financial_source=source)
        asyncio.run(
            seed.commit(
                PaperTransition(
                    format_version=1,
                    scope=cut.states[0].scope,
                    operation_id="PUBLIC-NATIVE-PAPER-STORE-GENESIS",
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
            )
        )
    finally:
        prior.close()
    assert seed.owner.closed
    store = ExecutionStoreRuntime(configured.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(data), wait_for_dead_holder=True)
        store.open_paper(paper_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        yield store, configured, policy, source
    finally:
        store.close()


def test_store_open_runtime_retains_original_public_result_and_one_startup(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _existing_financial_store(settings) as (store, configured, policy, source):

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, configured, financial_policy=policy, financial_source=source
            )
            try:
                with pytest.raises(RuntimeError, match="ORIGINAL_STARTUP_NOT_OBSERVED"):
                    runtime.require_configuration_store()
                left, right = await asyncio.gather(_started(runtime), _started(runtime))
                assert left is right
                assert runtime.require_configuration_store() is store
                paper = runtime._paper
                assert type(paper) is PaperRepository
                assert runtime._opened_paper is paper
                assert left._store._source is paper
                assert left._store._writer is paper.owner
                assert paper.owner.clock is store.clock
                configuration = runtime._configuration_load
                assert type(configuration) is NativePaperConfiguration
                configuration.check_capture()
                assert configuration.repository() is left
                assert configuration.fee_selection().maker_origin.selected_version == 0
                assert configuration.fee_selection().maker_origin.history == ()
                assert configuration._origin.compiled.bundle is None
                assert configuration._origin.compiled.account is None
                assert configuration._origin.compiled.genesis is None
                deadline = configured.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                await asyncio.to_thread(configuration.check_generation, deadline_ns=deadline)
                second = Background(store.open_paper_repository)
                second.join()
                assert type(second.error) is ValueError
                assert str(second.error) == "PAPER_REPOSITORY_ALREADY_CONSTRUCTED"
                assert await runtime.start() is left
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)
            assert not paper.owner.closed
            with pytest.raises(RuntimeError, match="LIFETIME_CHANGED"):
                runtime.require_configuration_store()

        asyncio.run(scenario())


def test_legacy_direct_paper_runtime_cannot_donate_a_store_link(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _financial(tmp_path) as (paper, configured):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, configured)
            try:
                await _started(runtime)
                with pytest.raises(RuntimeError, match="ORIGINAL_STORE_RESULT_REQUIRED"):
                    runtime.require_configuration_store()
                assert runtime._store is None
                assert runtime._opened_paper is None
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)
            assert not paper.owner.closed

        asyncio.run(scenario())


def test_cancelled_store_open_keeps_original_pending_worker_until_actual_reap(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    with _existing_financial_store(settings) as (store, configured, policy, source):
        paper_owner = store._paper
        assert paper_owner is not None
        with HeldWriter(paper_owner) as held:

            async def scenario() -> None:
                runtime = NativePaperRuntime(
                    settings, store, configured, financial_policy=policy, financial_source=source
                )
                start = asyncio.create_task(runtime.start())
                try:
                    await asyncio.to_thread(wait_until, lambda: queued_jobs(paper_owner) >= 2)
                    assert runtime.repository is None
                    assert not start.done()
                    start.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await start
                    with pytest.raises(RuntimeError, match="LIFETIME_CHANGED"):
                        runtime.require_configuration_store()
                    closing = asyncio.create_task(runtime.close())
                    await asyncio.sleep(0)
                    assert not closing.done()
                    assert not _physical_reaped(runtime)
                    held.release.set()
                    with pytest.raises(RuntimeError, match="STORE_OPEN_REVOKED"):
                        await closing
                    assert _physical_reaped(runtime)
                    assert runtime._opened_paper is not None
                    assert runtime._opened_paper.owner is paper_owner
                    assert runtime.repository is None
                    assert not paper_owner.closed
                finally:
                    held.release.set()
                    if not start.done():
                        start.cancel()
                    await asyncio.gather(start, return_exceptions=True)
                    try:
                        await runtime.close()
                    except RuntimeError:
                        assert _physical_reaped(runtime)

            asyncio.run(scenario())


def test_copied_runtime_cannot_donate_genuine_store_open_origin(tmp_path: Path) -> None:
    settings = settings_at(tmp_path / "settings")
    with _existing_financial_store(settings) as (store, configured, policy, source):

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, configured, financial_policy=policy, financial_source=source
            )
            try:
                owner = await _started(runtime)
                counterfeit = copy.copy(runtime)
                assert type(counterfeit) is NativePaperRuntime
                assert counterfeit.repository is owner
                assert counterfeit._store_paper_origin is runtime._store_paper_origin
                assert counterfeit._opened_paper is runtime._opened_paper
                assert counterfeit._job is runtime._job
                with pytest.raises(RuntimeError, match="ORIGINAL_STORE_RESULT_REQUIRED"):
                    counterfeit.require_configuration_store()
                original_configuration = runtime._configuration_load
                assert type(original_configuration) is NativePaperConfiguration
                copied_configuration = copy.copy(original_configuration)
                assert type(copied_configuration) is NativePaperConfiguration
                assert copied_configuration._origin is original_configuration._origin
                with pytest.raises(PaperConfigurationUnavailable, match="UNISSUED_SOURCE"):
                    copied_configuration.check_capture()
                original_configuration.check_capture()
                assert runtime.require_configuration_store() is store
                assert runtime.require_started_repository() is owner
                assert not owner._closed
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())
