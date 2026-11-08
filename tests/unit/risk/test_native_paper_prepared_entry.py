"""Real native PAPER retained-refusal leases; not executable ENTRY/TX1 proof.

The economic fixture declares its original component input. A real audited refusal
is issued by RiskEngine, never an invented approval or prepared decision. Genuine
G1/S9 approved-entry integration remains a separate prerequisite.
"""

import asyncio
import copy
import gc
import weakref
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row as configuration_row
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_paper_runtime import (
    _existing_financial_store,
    _physical_reaped,
    _started,
    _UnavailablePreview,
)
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings, build_settings
from trader.risk import engine as risk_engine_module
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository, _issue_native_paper_publisher
from trader.risk.paper_prepared import NativePaperPreparedEntry, _EngineMetadata
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.paper_financial import PaperFinancialPolicy, PaperFinancialSource
from trader_domain.risk_intent import RiskBook, TradeIntent


@dataclass(frozen=True, slots=True)
class _FinancialCase:
    settings: Settings
    store: ExecutionStoreRuntime
    clock: OwnedClockConfig
    policy: PaperFinancialPolicy
    source: PaperFinancialSource


@pytest.fixture
def financial_case(tmp_path: Path) -> Iterator[_FinancialCase]:
    """Original blocking Writer setup/retirement stays outside asyncio.run."""
    keys = (
        next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"),
        EXEC_REPORT_WAIT_MS,
    )
    rows = tuple(configuration_row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)) for key in keys)
    settings = build_settings(settings_at(tmp_path / "settings").bootstrap, rows)
    with _existing_financial_store(settings, configuration_rows=rows) as (
        store,
        configured_clock,
        policy,
        source,
    ):
        yield _FinancialCase(settings, store, configured_clock, policy, source)


@asynccontextmanager
async def _native_case(
    case: _FinancialCase,
) -> AsyncIterator[tuple[NativePaperRuntime, NativePaperRiskRepository, RiskEngine, TradeIntent]]:
    runtime = NativePaperRuntime(
        case.settings,
        case.store,
        case.clock,
        financial_policy=case.policy,
        financial_source=case.source,
    )
    try:
        repository = await _started(runtime)
        yield (
            runtime,
            repository,
            RiskEngine(repository, _UnavailablePreview()),
            on_book(entry_case(), RiskBook.PAPER)[0],
        )
    finally:
        await runtime.close()
    assert _physical_reaped(runtime)


def test_paper_preparation_requires_actual_retained_committed_receipt(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            before = repository._capture_root()
            with pytest.raises(InvalidCommit, match="RETAINED_COMMITTED_RECEIPT_REQUIRED"):
                async with engine.prepare_paper_entry(intent):
                    pytest.fail("uncommitted intent acquired a preparation")
            assert repository._capture_root() is before
            assert repository.lookup(EvaluationRequest(intent)) is None

    asyncio.run(scenario())


def test_paper_preparation_retains_actual_audited_refusal_without_new_publication(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            receipt = repository.lookup(EvaluationRequest(intent))
            assert receipt is not None
            assert receipt.answer == answer
            assert answer.approval is None
            before = repository._capture_root()
            async with engine.prepare_paper_entry(intent) as prepared:
                assert type(prepared) is NativePaperPreparedEntry
                assert prepared.intent == intent
                assert prepared.answer == answer
                assert prepared.reservation_spec is None
                prepared.check_current()
                assert repository._capture_root() is before
            assert repository._capture_root() is before
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                _ = prepared.answer

    asyncio.run(scenario())


def test_paper_prepared_historical_data_is_distinct_from_current_root(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:
                before = repository._capture_root()
                repository.clock_source().invalidate()
                assert repository._capture_root() is not before
                assert prepared.answer == answer
                assert prepared.intent == intent
                with pytest.raises(InvalidCommit, match="CURRENT_ROOT_OR_DEADLINE_CHANGED"):
                    prepared.check_current()

    asyncio.run(scenario())


def test_paper_prepared_foreign_task_and_copied_shell_have_no_lease(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, _, engine, intent):
            answer = await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:

                async def foreign() -> None:
                    with pytest.raises(InvalidCommit, match="LEASE_CHANGED"):
                        _ = prepared.answer

                await asyncio.create_task(foreign())
                shell = copy.copy(prepared)
                assert shell is not prepared
                with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                    _ = shell.answer
                assert prepared.answer == answer

    asyncio.run(scenario())


def test_paper_prepared_public_constructor_and_raw_shell_cannot_issue() -> None:
    with pytest.raises(InvalidCommit, match="CLOSED_ISSUER_REQUIRED"):
        NativePaperPreparedEntry()
    shell = object.__new__(NativePaperPreparedEntry)
    with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
        _ = shell.intent


def test_paper_preparation_runtime_storage_descriptor_refused_before_getter(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, _, engine, intent):
            await engine.evaluate(intent)
            calls = 0

            def donated(_self: object) -> object:
                nonlocal calls
                calls += 1
                raise AssertionError("donated storage getter executed")

            async with engine.prepare_paper_entry(intent) as prepared:
                assert "_settings" not in vars(NativePaperRuntime)
                setattr(NativePaperRuntime, "_settings", property(donated))  # noqa: B010 -- Hostile class-slot DATA; restored in finally.
                try:
                    with pytest.raises(InvalidCommit, match="ORIGINAL_CLASS_REQUIRED"):
                        _ = prepared.answer
                    assert calls == 0
                finally:
                    delattr(NativePaperRuntime, "_settings")
                prepared.check_current()

    asyncio.run(scenario())


def test_paper_prepared_closed_runtime_withdraws_retained_lease(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (runtime, _, engine, intent):
            await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:
                await runtime.close()
                with pytest.raises(
                    (InvalidCommit, RuntimeError), match=r"LEASE_CHANGED|LIFETIME_CHANGED"
                ):
                    _ = prepared.answer
            assert _physical_reaped(runtime)

    asyncio.run(scenario())


def test_paper_prepared_observer_cancellation_retires_exact_lease(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, _, engine, intent):
            await engine.evaluate(intent)
            entered = asyncio.Event()
            observed: list[weakref.ReferenceType[NativePaperPreparedEntry]] = []

            async def worker() -> None:
                async with engine.prepare_paper_entry(intent) as prepared:
                    observed.append(weakref.ref(prepared))
                    entered.set()
                    await asyncio.Event().wait()

            task = asyncio.create_task(worker())
            async with asyncio.timeout(30):
                await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            reference = weakref.ref(task)
            del task
            await asyncio.sleep(0)
            gc.collect()
            assert reference() is None
            assert observed[0]() is None
            # Same real admission lock was released; no new SQL or fake success.
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer.approval is None

    asyncio.run(scenario())


def test_paper_preparation_settings_identity_swap_is_not_a_new_horizon(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (runtime, _, engine, intent):
            await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:
                original = runtime._settings
                runtime._settings = copy.copy(original)
                assert runtime._settings is not original
                try:
                    with pytest.raises(InvalidCommit, match="STORAGE_CHANGED"):
                        _ = prepared.answer
                finally:
                    runtime._settings = original
                prepared.check_current()

    asyncio.run(scenario())


@pytest.mark.parametrize("cancel_observer", [False, True], ids=["settings-changed", "cancel"])
def test_paper_preparation_held_original_admission_does_not_donate_a_lease(
    financial_case: _FinancialCase,
    cancel_observer: bool,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (runtime, repository, engine, intent):
            await engine.evaluate(intent)
            before = repository._capture_root()
            lock = repository._admissions[RiskBook.PAPER]
            original_settings = runtime._settings
            started = asyncio.Event()

            async def worker() -> None:
                started.set()
                async with engine.prepare_paper_entry(intent):
                    pytest.fail("held/cancelled or replaced-settings observation issued a lease")

            async with lock:
                task = asyncio.create_task(worker())
                async with asyncio.timeout(30):
                    await started.wait()
                assert lock._waiters
                assert not task.done()
                if cancel_observer:
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    runtime._settings = copy.copy(original_settings)
            try:
                if not cancel_observer:
                    with pytest.raises(InvalidCommit, match="STORAGE_CHANGED"):
                        await task
                assert repository._capture_root() is before
            finally:
                runtime._settings = original_settings
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer.approval is None

    asyncio.run(scenario())


def test_paper_prepared_keeps_original_publisher_identity_across_lease(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            publisher = repository._original_publisher
            assert publisher is not None
            async with engine.prepare_paper_entry(intent) as prepared:
                replacement = copy.copy(publisher)
                assert replacement is not publisher
                repository._publisher = replacement
                repository._original_publisher = replacement
                try:
                    with pytest.raises(InvalidCommit, match="LEASE_CHANGED"):
                        _ = prepared.answer
                finally:
                    repository._publisher = publisher
                    repository._original_publisher = publisher
                assert prepared.answer == answer
                prepared.check_current()

    asyncio.run(scenario())


@pytest.mark.parametrize("across_admission", [False, True], ids=["lease", "admission"])
def test_paper_preparation_keeps_original_engine_repository_identity(
    financial_case: _FinancialCase,
    across_admission: bool,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            # Hostile copied shell is NOT another issued owner or financial state.
            replacement = copy.copy(repository)
            assert replacement is not repository
            before = repository._capture_root()
            if not across_admission:
                async with engine.prepare_paper_entry(intent) as prepared:
                    engine._repository = replacement
                    try:
                        with pytest.raises(InvalidCommit, match="LEASE_CHANGED"):
                            _ = prepared.answer
                    finally:
                        engine._repository = repository
                    assert prepared.answer == answer
            else:
                started = asyncio.Event()

                async def worker() -> None:
                    started.set()
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("changed Engine repository acquired an old-owner lease")

                lock = repository._admissions[RiskBook.PAPER]
                async with lock:
                    task = asyncio.create_task(worker())
                    async with asyncio.timeout(30):
                        await started.wait()
                    assert lock._waiters
                    engine._repository = replacement
                try:
                    with pytest.raises(InvalidCommit, match="OWNER_CHANGED_DURING_ADMISSION"):
                        await task
                finally:
                    engine._repository = repository
            assert repository._capture_root() is before

    asyncio.run(scenario())


def test_paper_preparation_copied_runtime_cannot_donate_actual_store_origin(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (runtime, repository, engine, intent):
            await engine.evaluate(intent)
            before = repository._capture_root()
            counterfeit = copy.copy(runtime)
            assert type(counterfeit) is NativePaperRuntime
            assert counterfeit._startup_result is repository
            assert counterfeit._store_paper_origin is runtime._store_paper_origin
            assert counterfeit._job is runtime._job
            original = repository._original_publisher
            assert original is not None
            replacement = _issue_native_paper_publisher(
                counterfeit._publish,
                counterfeit._capture,
                counterfeit._retire,
                repository,
                repository._store,
                configuration=counterfeit._publish_configuration,
            )
            repository._publisher = replacement
            repository._original_publisher = replacement
            try:
                with pytest.raises(RuntimeError, match="ORIGINAL_STORE_RESULT_REQUIRED"):
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("copied Runtime minted a Store-backed preparation")
            finally:
                repository._publisher = original
                repository._original_publisher = original
            assert repository._capture_root() is before
            assert runtime.require_configuration_store() is financial_case.store
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer.approval is None

    asyncio.run(scenario())


def test_paper_preparation_runtime_method_shadow_is_refused_before_callback(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (runtime, _, engine, intent):
            await engine.evaluate(intent)
            calls = 0

            def donated() -> object:
                nonlocal calls
                calls += 1
                raise AssertionError("donated Runtime instance callback executed")

            storage = vars(runtime)
            async with engine.prepare_paper_entry(intent) as prepared:
                assert "require_started_repository" not in storage
                storage["require_started_repository"] = donated
                try:
                    with pytest.raises(InvalidCommit, match="RUNTIME_METHOD_SHADOW_REFUSED"):
                        _ = prepared.answer
                    assert calls == 0
                finally:
                    del storage["require_started_repository"]
                prepared.check_current()

    asyncio.run(scenario())


def test_paper_preparation_unissued_engine_metadata_refuses_before_donor_fields(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            calls: list[str] = []

            class DonatedSurface:
                @property
                def cls(self) -> type[RiskEngine]:
                    calls.append("surface.cls")
                    return RiskEngine

                def check(self) -> None:
                    calls.append("surface.check")
                    raise AssertionError("donated surface callback executed")

            async def donated_retained(*_args: object) -> object:
                calls.append("retained")
                raise AssertionError("donated retained callback executed")

            namespace = vars(risk_engine_module)
            original = namespace["_NATIVE_PAPER_ENTRY_PREPARATION"]
            counterfeit = object.__new__(_EngineMetadata)
            object.__setattr__(counterfeit, "surface", DonatedSurface())
            object.__setattr__(counterfeit, "retained", donated_retained)
            namespace["_NATIVE_PAPER_ENTRY_PREPARATION"] = counterfeit
            try:
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_PREPARATION_UNISSUED_ENGINE_METADATA$"
                ):
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("unissued Engine capsule authenticated a donor surface")
                assert calls == []
                assert repository._capture_root() is before
            finally:
                namespace["_NATIVE_PAPER_ENTRY_PREPARATION"] = original
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())
