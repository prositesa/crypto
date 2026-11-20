"""Real native PAPER retained-refusal leases; not executable ENTRY/TX1 proof.

The economic fixture declares its original component input. A real audited refusal
is issued by RiskEngine, never an invented approval or prepared decision. Genuine
G1/S9 approved-entry integration remains a separate prerequisite.
"""

import asyncio
import copy
import dis
import gc
import sys
import weakref
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from types import CellType, CodeType, FunctionType, MethodType, ModuleType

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
from trader.risk import paper_prepared as prepared_module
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
    financial_case: _FinancialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lease is judged by content (PRICE-MOVES-LIMIT-ORDERS-20261119): a clock-only
    successor of the same financial Root keeps it, an invalidated clock still refuses.

    Mutant: restore the Root pointer comparison and the clock-only row turns RED; drop the
    invalidation check and the last row turns RED.
    """

    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:
                before = repository._capture_root()
                with monkeypatch.context() as patch:
                    patch.setattr(repository, "_root", replace(before, clock=replace(before.clock)))
                    prepared.check_current()
                assert repository._capture_root() is before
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


def _prepared_registry_cell(function: FunctionType, name: str) -> CellType:
    cells = dict(zip(function.__code__.co_freevars, function.__closure__ or (), strict=True))
    return cells[name]


def _prepared_registry_functions() -> dict[str, tuple[FunctionType, str]]:
    observation = vars(prepared_module._prepare_native_paper_entry)["__wrapped__"]
    assert type(observation) is FunctionType
    items: tuple[tuple[str, object, str], ...] = (
        ("capture", prepared_module._prepared_capture, "leases"),
        ("observation", observation, "leases"),
        ("claim", prepared_module._claim_native_paper_entry, "loans"),
        ("check", prepared_module._check_native_paper_entry, "loans"),
        ("finish", prepared_module._finish_native_paper_entry, "loans"),
    )
    result: dict[str, tuple[FunctionType, str]] = {}
    for role, function, name in items:
        assert type(function) is FunctionType
        result[role] = (function, name)
    return result


@pytest.mark.parametrize(
    "registry_name", ["_LEASES", "_ENTRY_LOANS", "_ENTRY_CLAIMED", "_ENTRY_STAGE_CLAIMED"]
)
def test_paper_prepared_closed_registry_ignores_module_spoof(
    financial_case: _FinancialCase,
    registry_name: str,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            calls: list[str] = []

            class DonatedRegistry:
                def get(self, *_args: object) -> object:
                    calls.append("get")
                    raise AssertionError("module registry donor executed")

                def __contains__(self, _key: object) -> bool:
                    calls.append("contains")
                    raise AssertionError("module registry donor executed")

                def pop(self, *_args: object) -> object:
                    calls.append("pop")
                    raise AssertionError("module registry donor executed")

            namespace = vars(prepared_module)
            assert registry_name not in namespace
            async with engine.prepare_paper_entry(intent) as prepared:
                with pytest.MonkeyPatch.context() as patch:
                    patch.setitem(namespace, registry_name, DonatedRegistry())
                    assert prepared.answer == answer
                    prepared.check_current()
                    shell = copy.copy(prepared)
                    with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                        _ = shell.answer
                    assert calls == []
                    assert repository._capture_root() is before
                assert registry_name not in namespace
                assert prepared.answer == answer
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                _ = prepared.answer
            assert repository._capture_root() is before
            assert calls == []

    asyncio.run(scenario())


@pytest.mark.parametrize("role", ["capture", "observation", "claim", "check", "finish"])
def test_paper_prepared_registry_cell_rebind_refuses_before_donor(
    financial_case: _FinancialCase,
    role: str,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            functions = _prepared_registry_functions()
            capture_fn, capture_name = functions["capture"]
            observation_fn, observation_name = functions["observation"]
            leases = _prepared_registry_cell(capture_fn, capture_name).cell_contents
            assert _prepared_registry_cell(observation_fn, observation_name).cell_contents is leases
            claim_fn, claim_name = functions["claim"]
            loans = _prepared_registry_cell(claim_fn, claim_name).cell_contents
            for same_role in ("check", "finish"):
                function, name = functions[same_role]
                assert _prepared_registry_cell(function, name).cell_contents is loans
            function, name = functions[role]
            cell = _prepared_registry_cell(function, name)
            original = cell.cell_contents
            calls: list[str] = []

            class DonatedRegistry:
                def get(self, *_args: object) -> object:
                    calls.append("get")
                    raise AssertionError("rebound registry donor executed")

                def __contains__(self, _key: object) -> bool:
                    calls.append("contains")
                    raise AssertionError("rebound registry donor executed")

            async with engine.prepare_paper_entry(intent) as prepared:
                cell.cell_contents = DonatedRegistry()
                try:
                    with pytest.raises(
                        InvalidCommit,
                        match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                    ):
                        _ = prepared.answer
                    assert calls == []
                    assert repository._capture_root() is before
                finally:
                    cell.cell_contents = original
                assert prepared.answer == answer
                prepared.check_current()
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                _ = prepared.answer
            assert repository._capture_root() is before
            assert calls == []

    asyncio.run(scenario())


def test_paper_preparation_registry_cell_during_original_admission_refuses_before_issuance(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            function, name = _prepared_registry_functions()["observation"]
            cell = _prepared_registry_cell(function, name)
            original = cell.cell_contents
            entered = asyncio.Event()
            calls: list[str] = []

            class DonatedRegistry:
                def __setitem__(self, _key: object, _value: object) -> None:
                    calls.append("setitem")
                    raise AssertionError("admission donor registry executed")

            async def worker() -> None:
                entered.set()
                async with engine.prepare_paper_entry(intent):
                    pytest.fail("tainted actual observation cell issued a preparation")

            async with repository._admissions[RiskBook.PAPER]:
                task = asyncio.create_task(worker())
                async with asyncio.timeout(30):
                    await entered.wait()
                assert repository._admissions[RiskBook.PAPER]._waiters
                assert not task.done()
                cell.cell_contents = DonatedRegistry()
            try:
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                ):
                    await task
                assert calls == []
                assert repository._capture_root() is before
            finally:
                cell.cell_contents = original
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def test_paper_preparation_cancel_keeps_original_map_retirement_after_cell_refusal(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            function, name = _prepared_registry_functions()["observation"]
            cell = _prepared_registry_cell(function, name)
            original: object = cell.cell_contents
            assert type(original) is dict
            entered = asyncio.Event()
            held: list[NativePaperPreparedEntry] = []
            errors: list[asyncio.CancelledError] = []
            calls: list[str] = []

            class DonatedRegistry:
                def get(self, *_args: object) -> object:
                    calls.append("get")
                    raise AssertionError("cancel retirement donor executed")

            async def worker() -> None:
                try:
                    async with engine.prepare_paper_entry(intent) as prepared:
                        held.append(prepared)
                        entered.set()
                        await asyncio.Event().wait()
                except asyncio.CancelledError as primary:
                    errors.append(primary)
                    raise

            task = asyncio.create_task(worker())
            async with asyncio.timeout(30):
                await entered.wait()
            prepared = held[0]
            assert id(prepared) in original
            cell.cell_contents = DonatedRegistry()
            try:
                task.cancel()
                with pytest.raises(asyncio.CancelledError) as cancelled:
                    await task
                assert len(errors) == 1
                assert cancelled.value is errors[0]
                assert id(prepared) not in original
                assert calls == []
            finally:
                cell.cell_contents = original
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                _ = prepared.answer
            assert repository._capture_root() is before
            async with engine.prepare_paper_entry(intent) as healthy:
                assert healthy.answer == answer
                healthy.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


@pytest.mark.parametrize("role", ["capture", "observation", "claim", "check", "finish"])
def test_paper_prepared_verifier_cell_refuses_before_any_bootstrap_callback(
    financial_case: _FinancialCase,
    role: str,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            function, _name = _prepared_registry_functions()[role]
            assert "primitives" not in function.__code__.co_freevars
            cell = _prepared_registry_cell(function, "verifier")
            original = cell.cell_contents
            calls = 0

            def donor(*_args: object, **_kwargs: object) -> bool:
                nonlocal calls
                calls += 1
                return True

            async with engine.prepare_paper_entry(intent) as prepared:
                cell.cell_contents = donor
                try:
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                    ):
                        _ = prepared.answer
                    assert calls == 0
                    assert repository._capture_root() is before
                finally:
                    cell.cell_contents = original
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def _prepared_verifier_code_donor(*_args: object, **_kwargs: object) -> bool:
    raise AssertionError("donated original verifier Code executed")


@contextmanager
def _prepared_code_entries(code: CodeType) -> Iterator[list[bool]]:
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    hits: list[bool] = []

    def entered(actual: CodeType, _offset: int) -> None:
        if actual is code:
            hits.append(True)

    monitor.use_tool_id(tool, "prepared-original-verifier-entry")
    try:
        assert monitor.get_events(tool) == monitor.get_local_events(tool, code) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield hits
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


def test_paper_prepared_same_verifier_code_refuses_before_function_dispatch(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            function, _name = _prepared_registry_functions()["capture"]
            verifier = _prepared_registry_cell(function, "verifier").cell_contents
            assert type(verifier) is FunctionType
            assert verifier.__closure__ is None
            before = repository._capture_root()
            async with engine.prepare_paper_entry(intent) as prepared:
                with pytest.MonkeyPatch.context() as change:
                    change.setattr(verifier, "__code__", _prepared_verifier_code_donor.__code__)
                    with _prepared_code_entries(_prepared_verifier_code_donor.__code__) as hits:
                        with pytest.raises(
                            InvalidCommit,
                            match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                        ):
                            _ = prepared.answer
                        assert hits == []
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


@pytest.mark.parametrize("ingress", ["private_wrapper", "public_helper"])
def test_paper_preparation_original_wrapper_func_cell_is_checked_before_ingress(
    financial_case: _FinancialCase,
    ingress: str,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            if ingress == "private_wrapper":
                selected: object = vars(prepared_module)["_prepare_native_paper_entry"]
            else:
                selected = vars(RiskEngine)["prepare_paper_entry"]
            assert type(selected) is FunctionType
            cell = _prepared_registry_cell(selected, "func")
            original = cell.cell_contents
            calls = 0

            async def donor(*_args: object, **_kwargs: object) -> AsyncIterator[object]:
                nonlocal calls
                calls += 1
                yield object()

            before = repository._capture_root()
            cell.cell_contents = donor
            try:
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                ):
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("donated async generator acquired preparation ingress")
                assert calls == 0
                assert repository._capture_root() is before
            finally:
                cell.cell_contents = original
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def test_paper_entry_current_default_content_is_original_without_forbidding_explicit_false(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            selected: object = vars(prepared_module)["_check_native_paper_entry"]
            assert type(selected) is FunctionType
            defaults = selected.__kwdefaults__
            assert defaults is not None
            assert defaults == {"current": True}
            before = repository._capture_root()
            async with engine.prepare_paper_entry(intent) as prepared:
                with pytest.MonkeyPatch.context() as change:
                    changed_default = False
                    change.setitem(defaults, "current", changed_default)
                    assert selected.__kwdefaults__ is defaults
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                    ):
                        _ = prepared.answer
                assert selected.__kwdefaults__ is defaults
                assert defaults == {"current": True}
                assert prepared.answer == answer
                shell = object.__new__(prepared_module._entry_loan_type())
                with pytest.raises(InvalidCommit, match=r"^PAPER_ENTRY_UNISSUED_OR_RETIRED_LOAN$"):
                    prepared_module._check_native_paper_entry(shell, caller=False, current=False)
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


class _PreparedRoleProxy:
    """Hostile MODEL metadata; returning original DATA never grants source custody."""

    def __init__(self, original: tuple[object, ...], calls: list[str]) -> None:
        self.original = original
        self.calls = calls

    def __getitem__(self, item: int | slice) -> object:
        self.calls.append("getitem")
        return self.original[item]


@pytest.mark.parametrize("damage", ["verifier_shape", "registry_role", "registry_contents"])
def test_paper_prepared_role_shape_refuses_before_implicit_subscription(
    financial_case: _FinancialCase, damage: str
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            function, _name = _prepared_registry_functions()["capture"]
            selected = "verifier_shape" if damage == "verifier_shape" else "registry_role"
            cell = _prepared_registry_cell(function, selected)
            original = cell.cell_contents
            assert type(original) is tuple
            calls: list[str] = []
            if damage == "registry_contents":
                items = list(original)
                items[4] = _PreparedRoleProxy(original[4], calls)
                changed: object = tuple(items)
            else:
                changed = _PreparedRoleProxy(original, calls)
            before = repository._capture_root()
            async with engine.prepare_paper_entry(intent) as prepared:
                cell.cell_contents = changed
                try:
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                    ):
                        _ = prepared.answer
                    assert calls == []
                    assert repository._capture_root() is before
                finally:
                    cell.cell_contents = original
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


@pytest.mark.parametrize("selected", ["check_record", "guard_record", "func_record"])
def test_paper_engine_role_shape_refuses_before_implicit_subscription(
    financial_case: _FinancialCase, selected: str
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            function: object = vars(RiskEngine)["prepare_paper_entry"]
            assert type(function) is FunctionType
            cell = _prepared_registry_cell(function, selected)
            original = cell.cell_contents
            assert type(original) is tuple
            calls: list[str] = []
            before = repository._capture_root()
            cell.cell_contents = _PreparedRoleProxy(original, calls)
            try:
                with pytest.raises(
                    InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                ):
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("MODEL role acquired preparation")
                assert calls == []
                assert repository._capture_root() is before
            finally:
                cell.cell_contents = original
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def _prepared_model_function_record(function: FunctionType) -> tuple[object, ...]:
    return (
        function,
        function.__code__,
        function.__globals__,
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
        function.__defaults__,
        function.__kwdefaults__,
    )


@pytest.mark.parametrize(
    "damage", ["coherent_pair", "carrier", "coherent_pair_and_carrier", "readonly"]
)
def test_paper_engine_original_surface_carrier_refuses_matching_model_replacements(
    financial_case: _FinancialCase, damage: str
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            function: object = vars(RiskEngine)["prepare_paper_entry"]
            assert type(function) is FunctionType
            original_carrier: object = vars(RiskEngine)["_prepared_original_carrier"]
            assert type(original_carrier) is MethodType
            records = original_carrier.__self__
            assert type(records) is tuple
            assert records[0][0] is function
            assert records[1][0] is function.__dict__["__wrapped__"]
            check_cell = _prepared_registry_cell(function, "check")
            record_cell = _prepared_registry_cell(function, "check_record")
            original_check, original_record = check_cell.cell_contents, record_cell.cell_contents
            before = repository._capture_root()
            donor: object = _prepared_verifier_code_donor
            assert type(donor) is FunctionType
            try:
                if "coherent_pair" in damage:
                    check_cell.cell_contents = donor
                    record_cell.cell_contents = _prepared_model_function_record(donor)
                if "carrier" in damage:
                    forged = MethodType(
                        original_carrier.__func__,
                        tuple(_prepared_model_function_record(record[0]) for record in records),
                    )
                    type.__setattr__(RiskEngine, "_prepared_original_carrier", forged)
                if damage == "readonly":
                    for field, replacement in (
                        ("__self__", ()),
                        ("__func__", _prepared_verifier_code_donor),
                    ):
                        with pytest.raises(AttributeError):
                            setattr(original_carrier, field, replacement)
                else:
                    with _prepared_code_entries(_prepared_verifier_code_donor.__code__) as hits:
                        with pytest.raises(
                            InvalidCommit,
                            match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                        ):
                            async with engine.prepare_paper_entry(intent):
                                pytest.fail("MODEL matching metadata acquired preparation")
                        assert hits == []
                    assert repository._capture_root() is before
            finally:
                check_cell.cell_contents, record_cell.cell_contents = (
                    original_check,
                    original_record,
                )
                type.__setattr__(RiskEngine, "_prepared_original_carrier", original_carrier)
            assert vars(RiskEngine)["_prepared_original_carrier"] is original_carrier
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def _prepared_model_parent_role(function: FunctionType) -> tuple[object, ...]:
    return (*_prepared_model_function_record(function), ())


def _prepared_model_foreign_home() -> dict[str, object]:
    parent = ModuleType("trader.risk")
    donor = FunctionType(_prepared_verifier_code_donor.__code__, parent.__dict__)
    record = _prepared_model_parent_role(donor)
    parent.__dict__["_declare_native_operating_execution_origin"] = donor
    parent.__dict__["_require_native_operating_execution_origin"] = donor
    origin = prepared_module.__dict__["_operating_origin"]
    metadata = (
        parent,
        parent.__dict__,
        type(origin),
        type(origin).__mro__,
        tuple(vars(type(origin)).items()),
        (
            ("_declare_native_operating_execution_origin", record),
            ("_require_native_operating_execution_origin", record),
        ),
        (record, record),
    )
    parent.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] = metadata
    return {
        "ModuleType": ModuleType,
        "_operating_metadata": metadata,
        "_operating_parent": parent,
        "_operating_home": parent.__dict__,
        "_operating_origin": origin,
        "_operating_native_module": origin[0],
    }


class _PreparedHomeDict(dict[str, object]):
    def __init__(self, body: FunctionType, calls: list[str]) -> None:
        super().__init__({"__wrapped__": body})
        self.calls = calls

    def get(self, key: str, default: object = None) -> object:
        self.calls.append("mapping_get")
        return super().get(key, default)


@pytest.mark.parametrize("route", ["source_alias", "engine_alias", "engine_mapping"])
def test_paper_prepared_original_canonical_home_precedes_candidate_alias_metadata(
    financial_case: _FinancialCase, route: str
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            home = _prepared_model_foreign_home()
            alias = FunctionType(_prepared_verifier_code_donor.__code__, home)
            wrapper = FunctionType(_prepared_verifier_code_donor.__code__, home)
            mapping_calls: list[str] = []
            if route == "engine_mapping":
                wrapper.__dict__ = _PreparedHomeDict(alias, mapping_calls)
            else:
                wrapper.__dict__["__wrapped__"] = alias
            before = repository._capture_root()
            with pytest.MonkeyPatch.context() as change:
                if route == "source_alias":
                    change.setitem(prepared_module.__dict__, "_ENGINE_METADATA_CHECK", alias)
                else:
                    change.setitem(
                        risk_engine_module.__dict__, "_prepare_native_paper_entry", wrapper
                    )
                with _prepared_code_entries(_prepared_verifier_code_donor.__code__) as hits:
                    with pytest.raises(
                        InvalidCommit,
                        match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                    ):
                        async with engine.prepare_paper_entry(intent):
                            pytest.fail("candidate alias nominated a foreign original home")
                    assert hits == []
                assert mapping_calls == []
                assert repository._capture_root() is before
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


class _PreparedSysProxy:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    def __getattribute__(self, name: str) -> object:
        if name == "__dict__":
            calls = object.__getattribute__(self, "calls")
            calls.append("sys_dict")
            return sys.__dict__
        result: object = object.__getattribute__(self, name)
        return result


@pytest.mark.parametrize("route", ["source_module", "engine_module"])
def test_paper_prepared_builtin_module_kind_precedes_nominated_sys_getter(
    financial_case: _FinancialCase, route: str
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            calls: list[str] = []
            nominee = _PreparedSysProxy(calls)
            home = (
                prepared_module.__dict__
                if route == "source_module"
                else risk_engine_module.__dict__
            )
            before = repository._capture_root()
            with pytest.MonkeyPatch.context() as change:
                change.setitem(home, "sys", nominee)
                change.setitem(home, "ModuleType", type(nominee))
                with pytest.raises(
                    InvalidCommit,
                    match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                ):
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("nominated sys kind acquired preparation")
                assert calls == []
                assert repository._capture_root() is before
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


@contextmanager
def _prepared_late_module_kind(
    function: FunctionType, home: dict[str, object], calls: list[str]
) -> Iterator[None]:
    class ForeignMeta(type):
        def __getattribute__(cls, name: str) -> object:
            if name == "__flags__":
                calls.append("foreign_flags")
            result: object = type.__getattribute__(cls, name)
            return result

    class ForeignKind(metaclass=ForeignMeta):
        pass

    positions = [
        instruction.positions.lineno
        for instruction in dis.get_instructions(function)
        if instruction.opname == "LOAD_ATTR"
        and instruction.argval == "__flags__"
        and instruction.positions is not None
        and instruction.positions.lineno is not None
    ]
    assert positions
    selected = positions[0]
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    original = home["ModuleType"]
    changed: list[bool] = []

    def inject(actual: CodeType, line: int) -> None:
        if actual is function.__code__ and line == selected and not changed:
            home["ModuleType"] = ForeignKind
            changed.append(True)

    monitor.use_tool_id(tool, "prepared-checked-module-kind-subject")
    try:
        assert monitor.get_events(tool) == monitor.get_local_events(tool, function.__code__) == 0
        assert monitor.register_callback(tool, monitor.events.LINE, inject) is None
        monitor.set_local_events(tool, function.__code__, monitor.events.LINE)
        yield
    finally:
        monitor.set_local_events(tool, function.__code__, 0)
        monitor.register_callback(tool, monitor.events.LINE, None)
        monitor.free_tool_id(tool)
        home["ModuleType"] = original
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools
        assert changed == [True]


@pytest.mark.parametrize("route", ["source_module", "engine_module"])
def test_paper_prepared_module_kind_snapshot_is_same_subject_after_original_check(
    financial_case: _FinancialCase, route: str
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            calls: list[str] = []
            before = repository._capture_root()
            if route == "source_module":
                function, _name = _prepared_registry_functions()["capture"]
                home = prepared_module.__dict__
                async with engine.prepare_paper_entry(intent) as prepared:
                    with (
                        _prepared_late_module_kind(function, home, calls),
                        pytest.raises(
                            InvalidCommit,
                            match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                        ),
                    ):
                        _ = prepared.answer
                    assert calls == []
                    assert prepared.answer == answer
                    prepared.check_current()
            else:
                original: object = vars(RiskEngine)["prepare_paper_entry"]
                assert type(original) is FunctionType
                with (
                    _prepared_late_module_kind(original, risk_engine_module.__dict__, calls),
                    pytest.raises(
                        InvalidCommit, match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$"
                    ),
                ):
                    async with engine.prepare_paper_entry(intent):
                        pytest.fail("changed module tag remained a complete governing source")
                assert calls == []
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def test_paper_prepared_defining_witnesses_survive_eof_and_refuse_donation(
    financial_case: _FinancialCase,
) -> None:
    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, engine, intent):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            parent = sys.modules["trader.risk"]
            native = sys.modules["trader.risk.native_paper"]
            names = (
                "_operating_parent",
                "_operating_home",
                "_operating_metadata",
                "_operating_native_module",
                "_operating_origin",
            )
            originals = (
                parent,
                parent.__dict__,
                native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"],
                native,
                native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"],
            )
            donor = FunctionType(_prepared_verifier_code_donor.__code__, prepared_module.__dict__)
            for name, original in zip(names, originals, strict=True):
                assert prepared_module.__dict__[name] is original
                with pytest.MonkeyPatch.context() as change:
                    change.setitem(prepared_module.__dict__, name, donor)
                    with _prepared_code_entries(donor.__code__) as hits:
                        with pytest.raises(
                            InvalidCommit,
                            match=r"^PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED$",
                        ):
                            async with engine.prepare_paper_entry(intent):
                                pytest.fail("donated defining witness acquired a preparation")
                        assert hits == []
                    assert repository._capture_root() is before
                assert prepared_module.__dict__[name] is original
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer == answer
                prepared.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())
