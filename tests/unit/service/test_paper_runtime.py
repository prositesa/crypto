"""Real same-paper.db startup/retirement; declared market/policy DATA is explicit."""

import asyncio
import copy
import gc
import inspect
import json
import sqlite3
import sys
import threading
import weakref
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import CodeType, FrameType, FunctionType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row as configuration_row
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.fakes import FakeOperatingReader
from tests.unit.risk.test_collector import _terms
from tests.unit.risk.test_paper_native_inputs import native_source
from tests.unit.service.test_app import settings_at
from tests.unit.store.runtime_support import Background, HeldWriter, queued_jobs, wait_until
from tests.unit.store.test_e4_paper import _DeclaredFinancialData
from tests.unit.store.test_native_configuration import _seed_data
from trader.admin.ctl.market_source import _make_configuration_reader
from trader.config.keys import EXEC_REPORT_WAIT_MS, PAPER_FEE_MAKER_RATE, PHASE_5_JOURNAL_KEYS
from trader.config.registry import Key
from trader.config.rows import ConfigRow
from trader.config.settings import Settings, build_settings
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.engine import PreviewPacket, RiskEngine
from trader.risk.inputs import CollectorUnavailable, RepositoryClock, RiskCollector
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
from trader.risk.paper_config import (
    _CONFIGURATION_WORK_SEAL,
    NativePaperConfigurationOwner,
    NativePaperConfigurationWork,
    PaperConfigurationUnavailable,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import _NATIVE_PAPER_ISSUER, PaperRepository
from trader.store.repos.paper_risk import PaperRiskRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_configuration import NativePaperConfiguration
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain import paper_config as native_paper_config
from trader_domain.clock import ClockOffsetPolicy, SystemClock
from trader_domain.paper_config import PaperConfigAvailability
from trader_domain.paper_financial import (
    PaperFinancialPolicy,
    decode_financial,
    derive_financial,
    encode_financial,
)
from trader_domain.paper_ports import PaperTransition
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_state import StateStatus
from trader_domain.risk_verdict import check_record
from trader_domain.venues import VenueId


def _functional_native_configuration_settings(
    directory: Path,
) -> tuple[Settings, tuple[ConfigRow, ...]]:
    """Actual registered functional wait; production and deadline subjects stay unchanged."""
    base = settings_at(directory)
    key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    rows = (configuration_row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),)
    return build_settings(base.bootstrap, rows), rows


def _functional_paper_runtime_settings(
    directory: Path, keys: tuple[Key[int] | Key[object], ...]
) -> Settings:
    """Direct Paper borrows no Core; these are explicit registered test settings only."""
    base = settings_at(directory)
    rows = tuple(configuration_row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)) for key in keys)
    return build_settings(base.bootstrap, rows)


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
    settings = _functional_paper_runtime_settings(
        tmp_path / "settings",
        (next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"),),
    )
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


@pytest.mark.parametrize("mode", ["cancel", "expire"])
def test_configuration_actual_full_survives_observer_loss_without_active_permission(  # noqa: PLR0915 -- One original FULL/observer/physical-reap lifecycle.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    settings, configuration_rows = (
        _functional_native_configuration_settings(tmp_path / "settings")
        if mode == "cancel"
        else (settings_at(tmp_path / "settings"), ())
    )
    with _existing_financial_store(settings, configuration_rows=configuration_rows) as (
        store,
        configured,
        policy,
        source,
    ):
        assert type(configured.clock) is SystemClock
        clock_config = replace(configured, time_source=_DeclaredPublicClock(configured.clock))

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, clock_config, financial_policy=policy, financial_source=source
            )
            owner = await _started(runtime)
            await owner.clock_source().probe_once()
            configuration = owner.paper_configuration(RiskBook.PAPER)
            assert type(configuration) is NativePaperConfigurationOwner
            paper = runtime._paper
            assert type(paper) is PaperRepository
            original_digest = owner._digest
            before = owner.read(RiskBook.PAPER)
            committed, release = _pause_actual_full(monkeypatch)
            task = asyncio.create_task(configuration.activate_initial_async())
            try:
                assert await asyncio.to_thread(committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                rows = await paper.owner.read_snapshot(
                    lambda reader, _check: reader.query(
                        "SELECT COUNT(*) FROM event_outbox "
                        "WHERE kind='PAPER_CONFIGURATION_ACTIVATION_V1'"
                    ),
                    timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                assert rows == [(1,)]
                before_historical = configuration._historical
                assert before_historical is None
                owner.clock_source().invalidate()
                restrictive = owner._capture_root().clock
                assert restrictive.snapshot.invalidated
                if mode == "cancel":
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    with pytest.raises(TimeoutError):
                        await task
                assert runtime._job.pending
                assert not _physical_reaped(runtime)
                assert configuration.capture().availability is PaperConfigAvailability.CLOSED
            finally:
                release.set()
                with pytest.raises(PaperConfigurationUnavailable):
                    await runtime.close()
                await asyncio.gather(task, return_exceptions=True)
            assert _physical_reaped(runtime)
            assert owner._closed
            assert owner._digest == original_digest
            assert owner.read(RiskBook.PAPER) == before
            assert owner._capture_root().clock is restrictive
            assert configuration._record is None
            assert configuration._historical is not None
            assert paper._configuration_publication is not None
            assert (
                configuration._historical.publication_id
                == paper._configuration_publication.event_id
            )
            assert not configuration._works
            assert not paper._configuration_commits
            assert not paper._configuration_returns
            assert configuration.capture().availability is PaperConfigAvailability.CLOSED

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
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        holder = threading.Thread(
            target=lambda: paper.owner.call(
                held,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        holder.start()
        assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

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
            holder.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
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
                with pytest.raises(
                    InvalidCommit, match="native PAPER original constructor owner changed"
                ):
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
    settings = _functional_paper_runtime_settings(
        tmp_path / "settings",
        (
            next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"),
            EXEC_REPORT_WAIT_MS,
        ),
    )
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


def test_a_decision_full_extends_the_verified_replay_instead_of_replaying_it_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After its own confirmed decision FULL (same trust object, same Writer, unchanged
    data_version) the publish job verifies only the new rows instead of resetting and replaying
    the whole history (measured 1063-1077 ms after a decision FULL, DIAG-PATHNEXT-ec82b564-B2).
    The committed state read back is the same: receipt, revision, audit head and idempotence.
    Mutant: drop the trust extension (full replay after every FULL) -> the reset count is RED."""
    settings = _functional_paper_runtime_settings(
        tmp_path / "settings",
        (
            next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"),
            EXEC_REPORT_WAIT_MS,
        ),
    )
    resets: list[str] = []
    original_reset = PaperRepository._reset

    def counted_reset(self: PaperRepository) -> None:
        resets.append(threading.current_thread().name)
        original_reset(self)

    with _financial(tmp_path) as (paper, clock_config):

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                owner = await _started(runtime)
                assert owner is not None
                intent = on_book(entry_case(), RiskBook.PAPER)[0]
                engine = RiskEngine(owner, _UnavailablePreview())
                monkeypatch.setattr(PaperRepository, "_reset", counted_reset)
                answer = await engine.evaluate(intent)
                monkeypatch.setattr(PaperRepository, "_reset", original_reset)
                assert resets == []
                receipt = owner.lookup(EvaluationRequest(intent))
                assert receipt is not None
                assert receipt.answer == answer
                assert receipt.after.revision == receipt.before.revision + 1 == 1
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                source = await owner.capture_source_async(snapshot.stamp)
                assert source.risk_revision == 1
                assert source.risk_audit_head == receipt.records[-1].record_hash
                assert await engine.evaluate(intent) == answer
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())


def test_the_order_path_refuses_a_financial_change_not_a_volatile_root_replacement(
    tmp_path: Path,
) -> None:
    """CONTENT-NOT-POINTER-ON-ORDER-PATH-20261122: the TX1 plan, its later currentness check and
    the pre-entry setting compare the Root's financial content and the durable financial
    coordinate, not the Root pointer (84b1e2e5b3 measured "root_ne= True" alone refusing the first
    TX1 plan). A real clock publication replaces the Root and still proceeds; a real financial
    FULL (a committed decision) refuses. Mutant: pointer identity -> the second assertion is RED."""
    from trader.sys.service import paper_plans as plans_module  # noqa: PLC0415

    settings = _functional_paper_runtime_settings(
        tmp_path / "settings",
        (
            next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"),
            EXEC_REPORT_WAIT_MS,
        ),
    )
    with _financial(tmp_path) as (paper, financial_clock):
        system_clock = financial_clock.clock
        assert type(system_clock) is SystemClock
        clock_config = replace(financial_clock, time_source=_DeclaredPublicClock(system_clock))

        async def scenario() -> None:
            runtime = NativePaperRuntime(settings, paper, clock_config)
            try:
                owner = await _started(runtime)
                assert owner is not None
                root, coordinate = owner._root_and_coordinate()
                assert plans_module._financially_unmoved(owner, root, coordinate)
                await owner.clock_source().probe_once()
                assert owner._capture_root() is not root  # a real volatile replacement
                assert plans_module._financially_unmoved(owner, root, coordinate)
                intent = on_book(entry_case(), RiskBook.PAPER)[0]
                await RiskEngine(owner, _UnavailablePreview()).evaluate(intent)
                assert not plans_module._financially_unmoved(owner, root, coordinate)
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())


def test_cancelled_real_risk_publication_retains_writer_then_refuses_late_commit(
    tmp_path: Path,
) -> None:
    settings = _functional_paper_runtime_settings(tmp_path / "settings", (EXEC_REPORT_WAIT_MS,))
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
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

            holder = threading.Thread(
                target=lambda: paper.owner.call(
                    hold,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            holder.start()
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            engine = RiskEngine(owner, _UnavailablePreview())
            task = asyncio.create_task(engine.evaluate(on_book(entry_case(), RiskBook.PAPER)[0]))
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    while not runtime._job.pending:  # noqa: ASYNC110 -- Original task-owned metadata has no Event; bounded real1ms yield preserves loop progress.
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
                await asyncio.to_thread(holder.join, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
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
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    monkeypatch.setattr(WriterConnection, "transaction", pause)
    return committed, release


@pytest.mark.parametrize("mode", ["cancel", "expire"])
def test_real_full_is_accounted_after_observer_loss_and_preserves_restrictive_clock(  # noqa: PLR0915 -- One closed original native-method/FULL retirement boundary.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    settings = (
        _functional_paper_runtime_settings(tmp_path / "settings", (EXEC_REPORT_WAIT_MS,))
        if mode == "cancel"
        else settings_at(tmp_path / "settings")
    )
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
                assert await asyncio.to_thread(committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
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
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        holder = threading.Thread(
            target=lambda: paper.owner.call(
                hold,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        )
        holder.start()
        assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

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
            holder.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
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
    settings = _functional_paper_runtime_settings(tmp_path / "settings", (EXEC_REPORT_WAIT_MS,))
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
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

            holder = threading.Thread(
                target=lambda: paper.owner.call(
                    hold,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
            )
            holder.start()
            assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            task = asyncio.create_task(
                RiskEngine(owner, _UnavailablePreview()).evaluate(
                    on_book(entry_case(), RiskBook.PAPER)[0],
                )
            )
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    while not runtime._job.pending:  # noqa: ASYNC110 -- Original task-owned metadata has no Event; bounded real1ms yield preserves loop progress.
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
                await asyncio.to_thread(holder.join, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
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
    settings = _functional_paper_runtime_settings(
        tmp_path / "settings",
        (next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"),),
    )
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
            await asyncio.sleep(0)  # One actual observer checkpoint releases its completed result.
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
    *,
    financial_data: NativePaperSource | None = None,
    configuration_rows: tuple[ConfigRow, ...] = (),
) -> Iterator[
    tuple[ExecutionStoreRuntime, OwnedClockConfig, PaperFinancialPolicy, _DeclaredFinancialData]
]:
    """Original financial GENESIS, physically closed before the real Store reopens it."""
    declared = native_source() if financial_data is None else financial_data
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
        if configuration_rows:

            def seed_configuration(actual_owner: WriterThread, writer: WriterConnection) -> None:
                assert actual_owner.clock is clock
                for document in configuration_rows:
                    _seed_data(writer, document, clock)

            prior.startup_call(seed_configuration)
        prior.open_paper(paper_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        seed = prior.open_paper_repository(financial_policy=policy, financial_source=source)
        asyncio.run(
            seed.commit(
                PaperTransition(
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


class _DeclaredPublicClock:
    """Unsigned server-time DATA; original controller measures with the real SystemClock."""

    def __init__(self, clock: SystemClock) -> None:
        self.clock = clock

    async def server_time_ms(self) -> int:
        return self.clock.now_utc_ns() // 1_000_000 + 200


def test_native_configuration_full_activation_and_same_task_source_read(  # noqa: PLR0915 -- One complete real owner/FULL/read/task/retirement lifecycle.
    tmp_path: Path,
    *,
    _diagnostic_settings: Settings | None = None,  # noqa: PT019, PT028 -- Explicit direct diagnostic call preserves original default500; pytest ordinary case uses functional settings.
) -> None:
    settings, configuration_rows = (
        _functional_native_configuration_settings(tmp_path / "settings")
        if _diagnostic_settings is None
        else (_diagnostic_settings, ())
    )
    with _existing_financial_store(settings, configuration_rows=configuration_rows) as (
        store,
        configured,
        policy,
        source,
    ):
        assert type(configured.clock) is SystemClock
        clock_config = replace(configured, time_source=_DeclaredPublicClock(configured.clock))

        async def scenario() -> None:  # noqa: PLR0915 -- Assertions share the same actual native lifetime and task.
            runtime = NativePaperRuntime(
                settings, store, clock_config, financial_policy=policy, financial_source=source
            )
            try:
                owner = await _started(runtime)
                configuration = owner.paper_configuration(RiskBook.PAPER)
                assert type(configuration) is NativePaperConfigurationOwner
                assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE
                await owner.clock_source().probe_once()
                before = owner._capture_root()
                configuration_source = runtime._configuration_load
                assert type(configuration_source) is NativePaperConfiguration
                original_audit_head = configuration_source._origin.audit_head
                view = await configuration.activate_initial_async()
                assert view.availability is PaperConfigAvailability.ACTIVE
                assert view.activation is not None
                assert owner._capture_root() is before
                paper = runtime._paper
                assert type(paper) is PaperRepository
                journal = paper._risk
                assert journal is not None
                digest = await asyncio.to_thread(paper.owner.call, journal.current_digest)
                assert owner._digest == digest
                publication = paper._configuration_publication
                assert publication is not None
                assert publication.event_id == view.publication_id
                assert (
                    view.activation.origins.configuration_audit_sequence
                    == original_audit_head.sequence
                )
                assert (
                    view.activation.origins.configuration_audit_head == original_audit_head.row_hash
                )
                assert (
                    view.activation.selection.maker_rate == policy.instruments[0].profile.maker_fee
                )
                assert (
                    view.activation.selection.taker_rate == policy.instruments[0].profile.taker_fee
                )
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                read = await owner.capture_source_async(snapshot.stamp)
                assert read.reservation_ledger == snapshot.ledger
                assert configuration.capture().availability is PaperConfigAvailability.ACTIVE
                declared = entry_case()
                collector = RiskCollector(
                    owner,
                    venues={},
                    operating=FakeOperatingReader(),  # Explicit absent unrelated operating DATA.
                    clock=RepositoryClock(owner),
                    terms=_terms(declared[5]),
                    offline_limits=declared[2],
                )
                selected_fee = collector._fee_model(RiskBook.PAPER)
                assert selected_fee == (
                    view.activation.selection,
                    view.activation.final_time.activation_utc_ns,
                )
                configuration_reader = _make_configuration_reader()
                actual_method, actual_settings = configuration_reader(
                    owner, before, RiskBook.PAPER, None, None
                )
                assert configuration._record is not None
                loaded = runtime._configuration_load
                assert type(loaded) is NativePaperConfiguration
                assert actual_method is configuration._record.activation.risk_selection.method
                assert actual_settings is loaded._origin.settings
                assert not configuration._works
                assert not paper._configuration_commits
                assert not paper._configuration_returns
                assert not paper._configuration_read_scopes
                assert owner._capture_root() is before

                async def foreign_capture() -> PaperConfigAvailability:
                    assert collector._fee_model(RiskBook.PAPER) is None
                    return configuration.capture().availability

                assert (
                    await asyncio.create_task(foreign_capture())
                    is PaperConfigAvailability.UNAVAILABLE
                )

                async def own_read() -> PaperConfigAvailability:
                    await owner.capture_source_async(snapshot.stamp)
                    return configuration.capture().availability

                child = asyncio.create_task(own_read())
                child_ref = weakref.ref(child)
                assert await child is PaperConfigAvailability.ACTIVE
                del child
                await asyncio.sleep(0)
                gc.collect()
                assert child_ref() is None
                assert len(configuration._observations) == 1
                unissued = NativePaperConfigurationWork(
                    configuration, seal=_CONFIGURATION_WORK_SEAL
                )
                with pytest.raises(PaperConfigurationUnavailable, match="was not issued"):
                    owner._store.publish(unissued)
                assert paper._configuration_publication is publication
                assert not configuration._works
                current_task = asyncio.current_task()
                assert current_task is not None
                original_observation = configuration._observations[current_task]
                await asyncio.to_thread(
                    wait_until,
                    lambda: configured.clock.monotonic_ns() >= original_observation.deadline_ns,
                )
                assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE
                refreshed = await owner.capture_source_async(snapshot.stamp)
                assert refreshed.economic_source == read.economic_source
                assert refreshed.reservation_ledger == snapshot.ledger
                assert configuration.capture().availability is PaperConfigAvailability.ACTIVE

                def unrelated_audit(actual_owner: WriterThread, writer: WriterConnection) -> None:
                    assert actual_owner is loaded._origin.owner
                    AuditLog(writer, store.clock).append(
                        "CONFIGURATION_UNRELATED_FIXTURE_DATA",
                        {"purpose": "audit prefix growth is not a configuration change"},
                        AuditContext("SYSTEM", "test"),
                    )

                await asyncio.to_thread(store.startup_call, unrelated_audit)
                await owner.capture_source_async(snapshot.stamp)
                assert configuration.capture().availability is PaperConfigAvailability.ACTIVE
                changed = configuration_row(
                    PAPER_FEE_MAKER_RATE,
                    '"0.0003"',
                    rationale="declared audited DATA only; no authenticated HUMAN ingress",
                    evidence_refs=("fixture:native-configuration-generation",),
                )

                def changed_configuration(
                    actual_owner: WriterThread, writer: WriterConnection
                ) -> None:
                    assert actual_owner is loaded._origin.owner
                    _seed_data(writer, changed, store.clock)

                await asyncio.to_thread(store.startup_call, changed_configuration)
                after_change = await owner.capture_source_async(snapshot.stamp)
                assert after_change.economic_source == read.economic_source
                assert after_change.reservation_ledger == snapshot.ledger
                assert not owner._closed
                assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE
                assert collector._fee_model(RiskBook.PAPER) is None
                with pytest.raises(PaperConfigurationUnavailable):
                    configuration_reader(owner, before, RiskBook.PAPER, None, None)
                owner.close()
                assert configuration.capture().availability is PaperConfigAvailability.CLOSED
            finally:
                await runtime.close()

        asyncio.run(scenario())


def _declared_different_financial_fee() -> NativePaperSource:
    """Different declared policy BEFORE GENESIS, using the original financial derivation."""
    original = native_source()
    cut = decode_financial(original.cut_json.encode("ascii"))
    policy = PaperFinancialPolicy.model_validate_json(original.policy_json, strict=True)
    assert len(policy.instruments) == len(cut.states) == 1
    instrument = policy.instruments[0]
    profile = instrument.profile.model_copy(update={"maker_fee": Decimal("0.0003")})
    policy = policy.model_copy(
        update={"instruments": (instrument.model_copy(update={"profile": profile}),)}
    )
    state = cut.states[0]
    assert len(state.engines) == 1
    state = state.model_copy(
        update={"engines": (state.engines[0].model_copy(update={"profile": profile}),)}
    )
    transition = PaperTransition(
        format_version=1,
        scope=state.scope,
        operation_id="PUBLIC-NATIVE-PAPER-GENESIS",
        operation="GENESIS",
        input_digest="0" * 64,
        expected_revision=0,
        utc_ns=cut.inputs.utc_ns,
        state=state,
        orders=(),
        fills=(),
        events=(),
        wire_fault="NONE",
        reply_kind="NONE",
        reply_json="null",
    )
    actual = derive_financial(policy, None, transition, cut.inputs)
    return NativePaperSource(
        version=1,
        cut_json=encode_financial(actual).decode("ascii"),
        policy_json=encode_financial(policy).decode("ascii"),
    )


def test_native_configuration_fee_mismatch_rolls_back_and_keeps_initial_failure_fatal(
    tmp_path: Path,
) -> None:
    settings, configuration_rows = _functional_native_configuration_settings(tmp_path / "settings")
    declared = _declared_different_financial_fee()
    with _existing_financial_store(
        settings, financial_data=declared, configuration_rows=configuration_rows
    ) as (
        store,
        configured,
        policy,
        source,
    ):
        assert type(configured.clock) is SystemClock
        clock_config = replace(configured, time_source=_DeclaredPublicClock(configured.clock))

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, clock_config, financial_policy=policy, financial_source=source
            )
            owner = await _started(runtime)
            await owner.clock_source().probe_once()
            configuration = owner.paper_configuration(RiskBook.PAPER)
            assert type(configuration) is NativePaperConfigurationOwner
            paper = runtime._paper
            assert type(paper) is PaperRepository
            before, digest = owner.read(RiskBook.PAPER), owner._digest
            assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE
            with pytest.raises(RepositoryError, match="FINANCIAL_FEES_MISMATCH") as refused:
                await configuration.activate_initial_async()
            with pytest.raises(RepositoryError) as retired:
                await runtime.close()
            assert retired.value is refused.value
            assert _physical_reaped(runtime)
            assert owner._closed
            assert owner.read(RiskBook.PAPER) == before
            assert owner._digest == digest
            assert paper._configuration_publication is None
            assert configuration._record is None
            assert configuration._historical is None
            assert configuration._works  # No invented no-effect receipt clears failed work.
            assert not paper._configuration_commits
            assert configuration.capture().availability is PaperConfigAvailability.CLOSED
            rows = await paper.owner.read_snapshot(
                lambda reader, _check: reader.query(
                    "SELECT COUNT(*) FROM event_outbox "
                    "WHERE kind='PAPER_CONFIGURATION_ACTIVATION_V1'"
                ),
                timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert rows == [(0,)]

        asyncio.run(scenario())


def test_closed_optional_configuration_source_preserves_actual_financial_read(
    tmp_path: Path,
) -> None:
    """Original actual read remains financial truth when optional config is withdrawn."""
    settings, configuration_rows = _functional_native_configuration_settings(tmp_path / "settings")
    with _existing_financial_store(settings, configuration_rows=configuration_rows) as (
        store,
        configured,
        policy,
        source,
    ):

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, configured, financial_policy=policy, financial_source=source
            )
            try:
                owner = await _started(runtime)
                paper = runtime._paper
                assert type(paper) is PaperRepository
                configuration = owner.paper_configuration(RiskBook.PAPER)
                assert type(configuration) is NativePaperConfigurationOwner
                loaded = runtime._configuration_load
                assert type(loaded) is NativePaperConfiguration
                loaded.check_capture()
                snapshot = owner.read(RiskBook.PAPER)
                assert snapshot is not None
                baseline = await owner.capture_source_async(snapshot.stamp)
                assert baseline.reservation_ledger == snapshot.ledger
                assert not owner._works
                assert not paper._native_returns
                assert not paper._configuration_read_scopes
                assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE

                loaded.close()  # Genuine optional source withdrawal, not Runtime/root closure.
                assert not owner._closed
                financial = await owner.capture_source_async(snapshot.stamp)
                assert financial.economic_source == baseline.economic_source
                assert financial.reservation_ledger == snapshot.ledger
                assert financial.risk_revision == baseline.risk_revision
                assert financial.risk_audit_head == baseline.risk_audit_head
                assert not owner._closed
                assert owner.read(RiskBook.PAPER) == snapshot
                assert configuration.capture().availability is PaperConfigAvailability.UNAVAILABLE
                assert not owner._works
                assert not paper._native_returns
                assert not paper._configuration_read_scopes
            finally:
                await runtime.close()
            assert _physical_reaped(runtime)
            assert not paper.owner.closed

        asyncio.run(scenario())


def test_foreign_registered_backend_refuses_actual_issued_configuration_before_full(  # noqa: PLR0915 -- Two genuine native lifetimes and one original live operation.
    tmp_path: Path,
) -> None:
    """Direct backend surface only; the normal Publisher's existing join stays intact."""
    settings_a, configuration_rows_a = _functional_native_configuration_settings(tmp_path / "a")
    settings_b, configuration_rows_b = _functional_native_configuration_settings(tmp_path / "b")
    with (
        _existing_financial_store(settings_a, configuration_rows=configuration_rows_a) as (
            store_a,
            clock_a,
            policy_a,
            source_a,
        ),
        _existing_financial_store(settings_b, configuration_rows=configuration_rows_b) as (
            store_b,
            clock_b,
            policy_b,
            source_b,
        ),
    ):
        assert type(clock_a.clock) is SystemClock
        original_clock_a = replace(clock_a, time_source=_DeclaredPublicClock(clock_a.clock))

        async def scenario() -> None:  # noqa: PLR0915 -- Preserve both native owners through actual physical cleanup.
            runtime_a = NativePaperRuntime(
                settings_a,
                store_a,
                original_clock_a,
                financial_policy=policy_a,
                financial_source=source_a,
            )
            runtime_b = NativePaperRuntime(
                settings_b, store_b, clock_b, financial_policy=policy_b, financial_source=source_b
            )
            cleanup_errors: list[Exception] = []
            try:
                owner_a, owner_b = await _started(runtime_a), await _started(runtime_b)
                await owner_a.clock_source().probe_once()
                paper_a, paper_b = runtime_a._paper, runtime_b._paper
                assert type(paper_a) is PaperRepository
                assert type(paper_b) is PaperRepository
                assert paper_a is not paper_b
                assert paper_a.owner is not paper_b.owner
                assert paper_a.owner.settings.path != paper_b.owner.settings.path
                backend_a, backend_b = runtime_a._backend, runtime_b._backend
                assert type(backend_a) is NativePaperBackend
                assert type(backend_b) is NativePaperBackend
                assert backend_a is not backend_b
                backend_a.check_metadata()
                backend_b.check_metadata()
                assert backend_a._source is paper_a
                assert backend_b._source is paper_b
                assert owner_a._store is backend_a
                assert owner_b._store is backend_b
                assert owner_a is not owner_b
                assert owner_a._digest == owner_b._digest
                configuration = owner_a.paper_configuration(RiskBook.PAPER)
                assert type(configuration) is NativePaperConfigurationOwner
                publisher = owner_a._publisher
                assert publisher is not None
                publisher.check(owner_a)
                held = HeldWriter(paper_a.owner)
                await asyncio.to_thread(held.__enter__)
                activation = asyncio.create_task(configuration.activate_initial_async())
                try:

                    def issued_and_armed() -> bool:
                        return bool(configuration._works) and queued_jobs(paper_a.owner) >= 2

                    await asyncio.to_thread(wait_until, issued_and_armed)
                    work = next(iter(configuration._works))
                    assert type(work) is NativePaperConfigurationWork
                    assert work._task is activation
                    assert work._capture.deadline_ns is not None
                    assert work._backend is backend_a
                    assert runtime_a._backend is backend_a
                    assert not activation.done()
                    work.check(caller=False)
                    with pytest.raises((InvalidCommit, RepositoryError)):
                        # Exact genuine registered entry, actual off-loop worker;
                        # no Runtime/Publisher replacement or supplied callback.
                        await asyncio.to_thread(backend_b.publish, work)
                    work.check(caller=False)  # Expired/withdrawn work cannot qualify this cause.
                    for paper in (paper_a, paper_b):
                        rows = await paper.owner.read_snapshot(
                            lambda reader, _check: reader.query(
                                "SELECT COUNT(*) FROM event_outbox "
                                "WHERE kind='PAPER_CONFIGURATION_ACTIVATION_V1'"
                            ),
                            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                        )
                        assert rows == [(0,)]
                        assert not paper._configuration_commits
                        assert not paper._configuration_returns
                    assert work._physical_commit is None
                    held.release.set()
                    actual = await activation
                    assert actual.availability is PaperConfigAvailability.ACTIVE
                    assert not owner_a._closed
                    assert not owner_b._closed
                    assert paper_b._configuration_publication is None
                finally:
                    held.release.set()
                    await asyncio.to_thread(held.__exit__, None, None, None)
                    await asyncio.gather(activation, return_exceptions=True)
            finally:
                for runtime in (runtime_a, runtime_b):
                    try:
                        await runtime.close()
                    except (
                        InvalidCommit,
                        RepositoryError,
                        PaperConfigurationUnavailable,
                        RuntimeError,
                        TimeoutError,
                    ) as error:  # Preserve original primary failure; successful control needs none.
                        cleanup_errors.append(error)
                    assert _physical_reaped(runtime)
            assert cleanup_errors == []

        asyncio.run(scenario())


@contextmanager
def _pause_configuration_physical_accounting(
    writer: WriterConnection, paper: PaperRepository
) -> Iterator[
    tuple[
        threading.Event,
        threading.Event,
        list[tuple[object, tuple[int, int]]],
        list[tuple[int, int]],
    ]
]:
    """Actual original account return on its Writer, after FULL and initial replay."""
    monitor = sys.monitoring
    original = NativePaperConfigurationOwner._account_physical
    assert isinstance(original, FunctionType)
    code = original.__code__
    untouched = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if untouched[index] is None)
    committed, release = threading.Event(), threading.Event()
    captures: list[tuple[object, tuple[int, int]]] = []
    after: list[tuple[int, int]] = []

    def accounted(actual: CodeType, _offset: int, _value: object) -> None:
        assert actual is code
        assert not writer.transaction_active
        assert not captures
        journal = paper._risk
        assert journal is not None
        assert journal._risk_graph is not None
        captures.append((journal._risk_graph, paper._fingerprint(writer)))
        committed.set()
        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        after.append(paper._fingerprint(writer))

    monitor.use_tool_id(tool, "paper-post-full-causal-test")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, accounted) is None
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield committed, release, captures, after
    finally:
        release.set()
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        assert monitor.get_events(tool) == 0
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == untouched
        assert NativePaperConfigurationOwner._account_physical is original


@pytest.mark.parametrize("trust_change", ["lost", "copied"])
def test_configuration_own_full_lost_or_copied_trust_uses_full_replay(
    tmp_path: Path, trust_change: str
) -> None:
    settings, configuration_rows = _functional_native_configuration_settings(tmp_path / "settings")
    with _existing_financial_store(settings, configuration_rows=configuration_rows) as (
        store,
        configured,
        policy,
        source,
    ):
        assert type(configured.clock) is SystemClock
        clock_config = replace(configured, time_source=_DeclaredPublicClock(configured.clock))

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, clock_config, financial_policy=policy, financial_source=source
            )
            owner = await _started(runtime)
            await owner.clock_source().probe_once()
            paper = runtime._paper
            assert type(paper) is PaperRepository
            writer = await asyncio.to_thread(paper.owner.call, lambda writer: writer)
            with _pause_configuration_physical_accounting(writer, paper) as (
                committed,
                release,
                captures,
                after,
            ):
                try:
                    journal = paper._risk
                    assert journal is not None
                    configuration = owner.paper_configuration(RiskBook.PAPER)
                    assert type(configuration) is NativePaperConfigurationOwner
                    activation = asyncio.create_task(configuration.activate_initial_async())
                    assert await asyncio.to_thread(
                        committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    assert len(captures) == 1
                    original_graph, before = captures[0]
                    trusted = paper._trust
                    assert trusted is not None
                    assert trusted.writer() is writer
                    assert trusted.fingerprint[0] < before[0]  # Actual own FULL appended rows.
                    assert trusted.fingerprint[1] == before[1]
                    # Explicit replay-metadata fault DATA, never native authority.
                    paper._trust = None if trust_change == "lost" else replace(trusted)
                    assert paper._trust is not trusted
                    release.set()
                    view = await activation
                    assert after == [before]
                    assert view.availability is PaperConfigAvailability.ACTIVE
                    assert journal._risk_graph is not original_graph
                    assert journal._risk_graph is not None
                    assert paper._trust is not None
                    assert owner._digest == await asyncio.to_thread(
                        paper.owner.call, journal.current_digest
                    )
                    assert await asyncio.to_thread(
                        paper.owner.call,
                        lambda writer: writer.query(
                            "SELECT COUNT(*) FROM event_outbox "
                            "WHERE kind='PAPER_CONFIGURATION_ACTIVATION_V1'"
                        ),
                    ) == [(1,)]
                finally:
                    release.set()
                    await runtime.close()
            assert _physical_reaped(runtime)

        asyncio.run(scenario())


def test_configuration_external_commit_forces_full_replay_and_refuses_duplicate(  # noqa: PLR0915 -- One real post-FULL foreign SQL/replay/physical-retirement schedule.
    tmp_path: Path,
) -> None:
    settings, configuration_rows = _functional_native_configuration_settings(tmp_path / "settings")
    with _existing_financial_store(settings, configuration_rows=configuration_rows) as (
        store,
        configured,
        policy,
        source,
    ):
        assert type(configured.clock) is SystemClock
        clock_config = replace(configured, time_source=_DeclaredPublicClock(configured.clock))

        async def scenario() -> None:
            runtime = NativePaperRuntime(
                settings, store, clock_config, financial_policy=policy, financial_source=source
            )
            owner = await _started(runtime)
            await owner.clock_source().probe_once()
            paper = runtime._paper
            assert type(paper) is PaperRepository
            writer = await asyncio.to_thread(paper.owner.call, lambda writer: writer)
            path = writer.settings.path
            failure: AuditIntegrityError | None = None
            with _pause_configuration_physical_accounting(writer, paper) as (
                committed,
                release,
                captures,
                after,
            ):
                try:
                    journal = paper._risk
                    assert journal is not None
                    configuration = owner.paper_configuration(RiskBook.PAPER)
                    assert type(configuration) is NativePaperConfigurationOwner
                    activation = asyncio.create_task(configuration.activate_initial_async())
                    assert await asyncio.to_thread(
                        committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                    assert len(captures) == 1
                    original_graph, before = captures[0]

                    def foreign_append() -> None:
                        # Hostile raw SQLite bypasses the advisory product WriterLock.
                        # Actual FULL has exited; no guarded method/receipt is replaced.
                        with closing(
                            sqlite3.connect(
                                path, autocommit=True, timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                            )
                        ) as connection:
                            appended = connection.execute(
                                "INSERT INTO event_outbox "
                                "(event_id,kind,book,venue_id,symbol,ts_utc_ns,"
                                "payload_json,payload_hash,audit_seq) "
                                "SELECT ?,kind,book,venue_id,symbol,ts_utc_ns,"
                                "payload_json,payload_hash,audit_seq "
                                "FROM event_outbox WHERE kind='PAPER_CONFIGURATION_ACTIVATION_V1' "
                                "ORDER BY seq DESC LIMIT 1",
                                ("e" * 64,),
                            )
                            assert appended.rowcount == 1
                            appended.close()
                        with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
                            connection.execute("SELECT 1")

                    await asyncio.to_thread(foreign_append)
                    release.set()
                    # Original outbox identity verification refuses before CFG decoding.
                    with pytest.raises(AuditIntegrityError, match="OUTBOX_ID_CHANGED") as caught:
                        await activation
                    failure = caught.value
                    assert len(after) == 1
                    assert after[0][0] == before[0]  # Foreign writes do not alter total_changes.
                    assert after[0][1] != before[1]  # Actual SQLite data_version changed.
                    assert journal._risk_graph is not original_graph
                    assert configuration._record is None
                    assert configuration._historical is not None
                    assert await asyncio.to_thread(
                        paper.owner.call,
                        lambda writer: writer.query(
                            "SELECT COUNT(*) FROM event_outbox "
                            "WHERE kind='PAPER_CONFIGURATION_ACTIVATION_V1'"
                        ),
                    ) == [(2,)]
                finally:
                    release.set()
                    if failure is None:
                        await runtime.close()
                    else:
                        with pytest.raises(AuditIntegrityError) as retired:
                            await runtime.close()
                        assert retired.value is failure
            assert _physical_reaped(runtime)

        asyncio.run(scenario())


def test_native_configuration_production_default_500_unprofiled(tmp_path: Path) -> None:
    """Actual default500 path; no profiling, budget change, or reduced lifecycle oracle."""
    settings = settings_at(tmp_path / "settings")
    journal = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
    assert journal.default.value == 500
    assert settings.get(journal) == journal.default.value
    assert EXEC_REPORT_WAIT_MS.default.value == 8000
    assert settings.get(EXEC_REPORT_WAIT_MS) == EXEC_REPORT_WAIT_MS.default.value
    test_native_configuration_full_activation_and_same_task_source_read(
        tmp_path, _diagnostic_settings=settings
    )


def test_native_configuration_local_monitoring_diagnostic(tmp_path: Path) -> None:  # noqa: C901, PLR0915 -- One bounded original-code observer with unconditional own-tool cleanup.
    """Local completed-call inclusive timing DATA; overhead cannot qualify performance."""
    monitor = sys.monitoring
    untouched_tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if untouched_tools[index] is None)
    selected = (
        ("store_configuration", PaperRepository, "_publish_native_configuration"),
        ("verified_replay", PaperRepository, "_sync"),
        ("configuration_journal", PaperRiskRepository, "publish_configuration_pending"),
        ("match_record", NativePaperConfigurationOwner, "_match_record"),
        ("physical_accounting", NativePaperConfigurationOwner, "_account_physical"),
        ("owner_generation", NativePaperConfigurationOwner, "check_generation"),
        ("source_generation", NativePaperConfiguration, "check_generation"),
        ("core_observation", ExecutionStoreRuntime, "observe_configuration"),
        ("activation_encode", native_paper_config, "native_paper_configuration_bytes"),
        ("activation_decode", native_paper_config, "native_paper_configuration_from_bytes"),
        ("risk_record", native_paper_config, "native_paper_risk_selection_record"),
        ("risk_copy", native_paper_config, "copy_paper_risk_selection"),
        ("canonical_encode", native_paper_config, "canonical_bytes"),
    )
    originals = tuple((label, owner, name, getattr(owner, name)) for label, owner, name in selected)
    codes: dict[CodeType, str] = {}
    rows: dict[tuple[int, CodeType], list[int]] = {}
    starts: dict[tuple[int, CodeType], list[tuple[int, int]]] = {}
    intervals: dict[int, list[int]] = {}  # thread/start/end/ambiguous/depth
    active_interval: dict[int, int] = {}
    interval_rows: dict[tuple[int, CodeType], list[int]] = {}
    threads: set[int] = set()
    overflow_unknown = False
    event_count = 0
    clock = SystemClock()
    lock = threading.Lock()

    def started(code: CodeType, _offset: int) -> None:
        nonlocal overflow_unknown, event_count
        now, thread = clock.monotonic_ns(), threading.get_ident()
        with lock:
            event_count += 1
            if event_count > 1_000_000 or (thread not in threads and len(threads) >= 8):
                overflow_unknown = True
                return
            threads.add(thread)
            if codes[code] == "store_publish":
                if thread in active_interval:
                    interval = intervals[active_interval[thread]]
                    interval[3] = 1
                    interval[4] += 1
                elif len(intervals) < 16:
                    identifier = len(intervals) + 1
                    intervals[identifier] = [thread, now, 0, 0, 1]
                    active_interval[thread] = identifier
                else:
                    overflow_unknown = True
            identifier = active_interval.get(thread, 0)
            if identifier:
                interval_rows.setdefault((identifier, code), [0, 0, 0, 0, 0])[0] += 1
            key = (thread, code)
            row = rows.setdefault(key, [0, 0, 0, 0, 0, 0])
            row[0] += 1
            stack = starts.setdefault(key, [])
            if len(stack) >= 64:
                overflow_unknown = True
                row[5] += 1
            else:
                stack.append((now, identifier))

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        nonlocal overflow_unknown, event_count
        now, thread = clock.monotonic_ns(), threading.get_ident()
        with lock:
            event_count += 1
            key = (thread, code)
            if event_count > 1_000_000 or key not in rows:
                overflow_unknown = True
                return
            row = rows[key]
            row[1] += 1
            if row[5]:
                row[5] -= 1
                row[4] += 1
                return
            stack = starts[key]
            if not stack:
                row[4] += 1
                return
            begun, identifier = stack.pop()
            elapsed = now - begun
            row[2] += elapsed
            row[3] = max(row[3], elapsed)
            if identifier:
                bucket = interval_rows[(identifier, code)]
                bucket[1] += 1
                if active_interval.get(thread) == identifier:
                    bucket[2] += elapsed
                    bucket[3] = max(bucket[3], elapsed)
                else:
                    intervals[identifier][3] = 1
                    bucket[4] += 1
            if codes[code] == "store_publish" and thread in active_interval:
                interval = intervals[active_interval[thread]]
                interval[4] -= 1
                if interval[4] == 0:
                    interval[2] = now
                    del active_interval[thread]

    monitor.use_tool_id(tool, "paper-local-phase-diagnostic")
    try:
        for label, _owner, _name, original in originals:
            assert isinstance(original, FunctionType)
            assert not original.__code__.co_flags & (inspect.CO_COROUTINE | inspect.CO_GENERATOR)
            codes[original.__code__] = label
        codes.update(
            (nested, "store_" + nested.co_name)
            for nested in PaperRepository._publish_native_configuration.__code__.co_consts
            if isinstance(nested, CodeType) and nested.co_name in ("preflight", "publish")
        )
        assert len(codes) == 15
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        for code in codes:
            assert monitor.get_local_events(tool, code) == 0
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        test_native_configuration_production_default_500_unprofiled(tmp_path)
    finally:
        for code in codes:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        assert monitor.get_events(tool) == 0
        assert all(monitor.get_local_events(tool, code) == 0 for code in codes)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == untouched_tools
        assert all(getattr(owner, name) is original for _label, owner, name, original in originals)
        for (identifier, _code), row in interval_rows.items():
            if row[0] != row[1] or row[4]:
                intervals[identifier][3] = 1
        sys.stdout.write(
            "PAPER_LOCAL_MONITORING_DIAGNOSTIC "
            + json.dumps(
                {
                    "format": "trader.test-only.cfg-local-monitor.v1",
                    "observer_overhead": True,
                    "performance_acceptance": False,
                    "inclusive_overlapping_do_not_sum": True,
                    "exception_hierarchy_unknown": True,
                    "overflow_unknown": overflow_unknown,
                    "event_count": event_count,
                    "own_tool_cleanup": True,
                    "original_method_identities": True,
                    "publication_intervals": [
                        {
                            "id": identifier,
                            "thread": interval[0],
                            "classification": "COMPLETED_SAME_THREAD"
                            if interval[2] and not interval[3] and not overflow_unknown
                            else "UNKNOWN",
                            "elapsed_ns": interval[2] - interval[1] if interval[2] else None,
                            "ambiguous_or_recursive": bool(interval[3]),
                            "open_depth_unknown": interval[4],
                        }
                        for identifier, interval in intervals.items()
                    ],
                    "publication_buckets": [
                        {
                            "interval": identifier,
                            "label": codes[code],
                            "classification": "COMPLETED_SAME_THREAD"
                            if intervals[identifier][2]
                            and not intervals[identifier][3]
                            and not overflow_unknown
                            else "UNKNOWN",
                            "starts": row[0],
                            "returns": row[1],
                            "completed_inclusive_ns": row[2],
                            "completed_max_ns": row[3],
                            "boundary_mismatch_unknown": row[4],
                            "unreturned_start_unknown": row[0] - row[1],
                        }
                        for (identifier, code), row in interval_rows.items()
                    ],
                    "rows": [
                        {
                            "label": codes[code],
                            "thread": thread,
                            "starts": row[0],
                            "returns": row[1],
                            "completed_inclusive_ns": row[2],
                            "completed_max_ns": row[3],
                            "unmatched_return_unknown": row[4],
                            "open_start_unknown": len(starts[(thread, code)]) + row[5],
                        }
                        for (thread, code), row in rows.items()
                    ],
                },
                separators=(",", ":"),
            )
            + "\n"
        )


def test_native_configuration_positive_diagnostic_profile(tmp_path: Path) -> None:
    """Diagnostic overhead is explicit; this cannot qualify performance or acceptance."""
    assert sys.getprofile() is None
    assert threading.getprofile() is None
    selected = (
        ("activation", NativePaperConfigurationOwner.activate_initial_async),
        ("runtime_configuration", NativePaperRuntime._publish_configuration),
        ("store_configuration", PaperRepository._publish_native_configuration),
        ("transaction", inspect.unwrap(WriterConnection.transaction)),
        ("physical_accounting", NativePaperConfigurationOwner._account_physical),
        ("verified_replay", PaperRepository._sync),
        ("generation", NativePaperConfiguration.check_generation),
        ("core_observation", ExecutionStoreRuntime.observe_configuration),
        ("writer_observation", WriterThread.observe_configuration),
    )
    codes = []
    for label, original in selected:
        assert isinstance(original, FunctionType)
        codes.append((label, original.__code__))
    codes.extend(
        ("store_" + nested.co_name, nested)
        for nested in PaperRepository._publish_native_configuration.__code__.co_consts
        if isinstance(nested, CodeType) and nested.co_name in ("preflight", "publish")
    )
    assert sum(label.startswith("store_") for label, _code in codes) == 3
    fixed_codes = tuple(codes)
    events: list[tuple[str, str, int, int]] = []
    overflow = False
    diagnostic_clock = SystemClock()
    started = diagnostic_clock.monotonic_ns()

    def profile(frame: FrameType, event: str, _argument: object) -> None:
        nonlocal overflow
        if event not in ("call", "return"):
            return
        for label, code in fixed_codes:
            if frame.f_code is code:
                if len(events) < 4096:
                    events.append(
                        (
                            label,
                            event,
                            threading.get_ident(),
                            diagnostic_clock.monotonic_ns() - started,
                        )
                    )
                else:
                    overflow = True
                return

    try:
        threading.setprofile_all_threads(profile)
        test_native_configuration_full_activation_and_same_task_source_read(
            tmp_path, _diagnostic_settings=settings_at(tmp_path / "settings")
        )
    finally:
        threading.setprofile_all_threads(None)
        sys.setprofile(None)
        sys.stdout.write(
            "PAPER_CONFIGURATION_DIAGNOSTIC "
            + json.dumps(
                {
                    "format": "trader.test-only.cfg-profile.v1",
                    "observer_overhead": True,
                    "performance_acceptance": False,
                    "overflow_unknown": overflow,
                    "events": events,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
