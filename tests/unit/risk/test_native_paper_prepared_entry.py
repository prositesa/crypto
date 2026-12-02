"""Real native PAPER retained-refusal leases; not executable ENTRY/TX1 proof.

The economic fixture declares its original component input. A real audited refusal
is issued by RiskEngine, never an invented approval or prepared decision. Genuine
G1/S9 approved-entry integration remains a separate prerequisite.
"""

import asyncio
import gc
import weakref
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row as configuration_row
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_native_paper_initial_state import (
    InitialCase,
    InitialInputs,
    initial_inputs,
)
from tests.unit.service.test_native_paper_read_data import _active_case
from tests.unit.service.test_paper_runtime import (
    _existing_financial_store,
    _physical_reaped,
    _started,
    _UnavailablePreview,
)
from trader.config.keys import EXEC_REPORT_WAIT_MS, PHASE_5_JOURNAL_KEYS
from trader.config.settings import Settings, build_settings
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_prepared import NativePaperPreparedEntry
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.paper_financial import PaperFinancialPolicy, PaperFinancialSource
from trader_domain.risk_intent import RiskBook, TradeIntent

__all__ = ["initial_inputs"]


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


@asynccontextmanager
async def _observed_native_case(
    inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[InitialCase, NativePaperRiskRepository, RiskEngine, TradeIntent]]:
    async with _active_case(inputs, monkeypatch) as active:
        case = active.case
        yield (
            case,
            case.owner,
            RiskEngine(case.owner, _UnavailablePreview()),
            on_book(entry_case(), RiskBook.PAPER)[0],
        )


def test_paper_preparation_retains_actual_audited_refusal_without_new_publication(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (
            _,
            repository,
            engine,
            intent,
        ):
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
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lease is judged by content (PRICE-MOVES-LIMIT-ORDERS-20261119): a clock-only
    successor of the same financial Root keeps it, an invalidated clock still refuses.

    Mutant: restore the Root pointer comparison and the clock-only row turns RED; drop the
    invalidation check and the last row turns RED.
    """

    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (
            _,
            repository,
            engine,
            intent,
        ):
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


def test_paper_prepared_foreign_task_has_no_lease(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (_, _, engine, intent):
            answer = await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:

                async def foreign() -> None:
                    with pytest.raises(InvalidCommit, match="LEASE_CHANGED"):
                        _ = prepared.answer

                await asyncio.create_task(foreign())
                assert prepared.answer == answer

    asyncio.run(scenario())


def test_paper_prepared_closed_runtime_withdraws_retained_lease(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (case, _, engine, intent):
            answer = await engine.evaluate(intent)
            async with engine.prepare_paper_entry(intent) as prepared:
                await case.clock.quiesce()
                assert prepared.answer == answer
                await case.runtime.close()
                with pytest.raises(
                    (InvalidCommit, RuntimeError), match=r"LEASE_CHANGED|LIFETIME_CHANGED"
                ):
                    _ = prepared.answer
            assert _physical_reaped(case.runtime)

    asyncio.run(scenario())


def test_paper_prepared_observer_cancellation_retires_exact_lease(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (_, _, engine, intent):
            await engine.evaluate(intent)
            entered = asyncio.Event()
            observed: list[weakref.ReferenceType[NativePaperPreparedEntry]] = []

            async def worker() -> None:
                async with engine.prepare_paper_entry(intent) as prepared:
                    observed.append(weakref.ref(prepared))
                    entered.set()
                    await asyncio.Event().wait()

            task = asyncio.create_task(worker())
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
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


def test_paper_preparation_cancel_during_admission_does_not_create_a_lease(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (
            _,
            repository,
            engine,
            intent,
        ):
            await engine.evaluate(intent)
            before = repository._capture_root()
            lock = repository._admissions[RiskBook.PAPER]
            started = asyncio.Event()

            async def worker() -> None:
                started.set()
                async with engine.prepare_paper_entry(intent):
                    pytest.fail("cancelled admission observation created a lease")

            async with lock:
                task = asyncio.create_task(worker())
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await started.wait()
                assert lock._waiters
                assert not task.done()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert repository._capture_root() is before
            async with engine.prepare_paper_entry(intent) as prepared:
                assert prepared.answer.approval is None

    asyncio.run(scenario())


def test_paper_preparation_cancel_retires_the_lease_and_preserves_the_exception(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with _observed_native_case(initial_inputs, monkeypatch) as (
            _,
            repository,
            engine,
            intent,
        ):
            answer = await engine.evaluate(intent)
            before = repository._capture_root()
            entered = asyncio.Event()
            held: list[NativePaperPreparedEntry] = []
            errors: list[asyncio.CancelledError] = []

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
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await task
            assert len(errors) == 1
            assert cancelled.value is errors[0]
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED"):
                _ = held[0].answer
            assert repository._capture_root() is before
            async with engine.prepare_paper_entry(intent) as healthy:
                assert healthy.answer == answer
                healthy.check_current()
            assert repository._capture_root() is before

    asyncio.run(scenario())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    assert RiskBook.PAPER.value == "PAPER"
