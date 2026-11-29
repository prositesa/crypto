"""Pre-effect currentness of the native PAPER economic operation (W2-S07 review).

The loopback exchange peer supplies synthetic market DATA. The SYSTEM leverage chain, the
Source, the Writer and the Store are the original producers. A control changes only what an
original producer changes at that point, with that producer's own lock: the installed machine
as native_paper._account_economic_physical installs it after an economic FULL (new publication,
same risk digest and rows), the owned clock through the bound clock service's invalidate, or
the market through the hub store's own invalidation. Nothing is replaced or donated;
sys.monitoring only observes where the change lands.

A real economic FULL cannot be interleaved instead: refresh_market, submit_economic and
submit_setting all hold repository.admission(PAPER) from their read until the operation retires.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import partial
from hashlib import sha256
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.store.test_native_configuration import _seed_data
from trader.admin.ctl.market_real_wiring import production_market_config
from trader.config.keys import DATA_CLEAR_HOLD_S
from trader.config.rows import ConfigRow as OriginalConfigRow
from trader.config.settings import build_settings
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader.risk.memory_store import InvalidCommit
from trader.store.repos.configuration import NativeConfigurationRepository
from trader.sys.service import paper_financial_source as source_module
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader_domain.risk_intent import IntentOrigin

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.memory_store import DecisionReceipt
    from trader.risk.native_paper import NativePaperMachineSnapshot, NativePaperRiskRepository
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import SystemClock

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


@dataclass
class _Observed:
    operations: list[source_module._EconomicOperation] = field(default_factory=list)
    outcomes: list[source_module._EconomicOutcome] = field(default_factory=list)
    worker: list[source_module._EconomicOperation] = field(default_factory=list)


@dataclass(frozen=True)
class _Hooks:
    at_start: Callable[[source_module._EconomicOperation], None] | None = None
    at_worker: Callable[[source_module._EconomicOperation], None] | None = None
    at_return: Callable[[], None] | None = None


@contextmanager
def _observe_economic(hooks: _Hooks) -> Iterator[_Observed]:
    """Observe the original retained worker (_run_economic, loop thread) and the first Writer
    pre-effect check (_economic_worker_current) of each operation, plus the one named producer
    change at that point. Nothing is replaced."""
    run = source_module.NativePaperFinancialSource._run_economic.__code__
    check = source_module._economic_worker_current.__code__
    events = sys.monitoring.events
    free = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert free, "the control never takes another user's monitoring tool"
    tool = free[0]
    observed = _Observed()

    def started(actual: CodeType, offset: int) -> None:
        del offset
        frame = sys._getframe(1)
        assert frame.f_code is actual
        operation = frame.f_locals["operation"]
        if type(operation) is not source_module._EconomicOperation:
            return
        if actual is run:
            observed.operations.append(operation)
            if hooks.at_start is not None:
                hooks.at_start(operation)
        elif actual is check and all(seen is not operation for seen in observed.worker):
            observed.worker.append(operation)
            if hooks.at_worker is not None:
                hooks.at_worker(operation)

    def returned(actual: CodeType, offset: int, value: object) -> None:
        del offset
        if actual is run:
            assert type(value) is source_module._EconomicOutcome
            observed.outcomes.append(value)
            if hooks.at_return is not None:
                hooks.at_return()

    sys.monitoring.use_tool_id(tool, "economic-currentness-observer")
    try:
        sys.monitoring.register_callback(tool, events.PY_START, started)
        sys.monitoring.register_callback(tool, events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, run, events.PY_START | events.PY_RETURN)
        sys.monitoring.set_local_events(tool, check, events.PY_START)
        yield observed
    finally:
        sys.monitoring.set_local_events(tool, run, 0)
        sys.monitoring.set_local_events(tool, check, 0)
        sys.monitoring.register_callback(tool, events.PY_START, None)
        sys.monitoring.register_callback(tool, events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)


@dataclass
class _SuccessorMachine:
    """Install exactly what an economic FULL installs (native_paper._account_economic_physical):
    a new machine publication with the same risk digest and dispatch/order/state rows, under the
    publication lock. The financial Root parts and the digest stay unchanged, so only a machine
    CAS can see it. ``restore`` puts the original back exactly (and only if still installed)."""

    repository: NativePaperRiskRepository
    installed: list[tuple[NativePaperMachineSnapshot, NativePaperMachineSnapshot]] = field(
        default_factory=list
    )

    def install(self, _operation: source_module._EconomicOperation | None = None) -> None:
        repository = self.repository
        with repository._publication:
            machine = repository._machine_snapshot
            assert machine is not None
            publication = sha256(machine.publication_id.encode("ascii")).hexdigest()
            successor = replace(machine, publication_id=publication)
            repository._machine_snapshot = successor
        self.installed.append((machine, successor))

    def restore(self) -> None:
        repository = self.repository
        with repository._publication:
            while self.installed:
                machine, successor = self.installed.pop()
                if repository._machine_snapshot is successor:
                    repository._machine_snapshot = machine


async def _approved_setting(actual: system_cases._ActualSettingChain) -> None:
    """The original MANUAL P4 approval the SYSTEM leverage setting is the parent of."""
    original = actual.original
    assert original.intent.origin is IntentOrigin.MANUAL
    intake = await original.intake.evaluate(
        original.intent,
        actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
    )
    assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
    assert intake.answer.approval is not None, (
        "BEFORE_SYSTEM_APPROVAL",
        intake.answer.verdict.reason_codes,
    )
    intake.answer.approval.verify()


async def _run_setting(actual: system_cases._ActualSettingChain, hooks: _Hooks) -> _Observed:
    """The original settings machine once; its own result or exception is DATA here."""
    case = actual.original.active.case
    deadline = case.paper.owner.clock.monotonic_ns() + _WAIT_NS
    with _observe_economic(hooks) as observed:
        await asyncio.gather(
            actual.coordinator.prepare(actual.original.intent, deadline_ns=deadline),
            return_exceptions=True,
        )
    await case.financial.quiesce_economic()
    assert len(observed.operations) == 1
    assert len(observed.outcomes) == 1
    return observed


async def _economic_events(actual: system_cases._ActualSettingChain) -> int:
    events = await actor_cases._actual_paper_risk_events(actual.original.active)
    return sum(event.operation == "ECONOMIC" for _event_id, event in events)


@pytest.mark.parametrize("where", ["worker", "operation"])
def test_actual_setting_refuses_an_installed_successor_machine_before_any_effect(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    """A machine installed after the read (what every economic FULL installs) refuses the
    SYSTEM leverage operation before any FULL: at the Writer pre-effect check (worker) and at
    the retained worker's own currentness check (operation). Deleting the respective machine
    CAS turns the matching case RED (the operation case then refuses at the worker check)."""

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False, observe_market=True
            ) as actual,
        ):
            await _approved_setting(actual)
            venue = actual.original.plans._owned().venue
            saved, before = venue._saved, await _economic_events(actual)
            successor = _SuccessorMachine(active.case.owner)
            change = successor.install
            hooks = (
                _Hooks(at_worker=change, at_return=successor.restore)
                if where == "worker"
                else _Hooks(at_start=change, at_return=successor.restore)
            )
            try:
                observed = await _run_setting(actual, hooks)
            finally:
                successor.restore()
            error = observed.outcomes[0].error
            assert type(error) is NativePaperFinancialUnavailableError, repr(error)
            assert str(error) == (
                "PAPER_ECONOMIC_INSTALLED_MACHINE_CHANGED"
                if where == "worker"
                else "PAPER_ECONOMIC_ORIGINAL_CALLER_OR_ROOT_CHANGED"
            )
            if where == "operation":
                assert observed.worker == []
            assert venue._saved is saved
            assert await _economic_events(actual) == before
            assert not venue._lock.locked()

    asyncio.run(scenario())


def test_actual_setting_is_never_judged_by_the_primary_dispatch_restriction(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OQ6: the TX2 content predicate runs for PRIMARY risk increases only. The bound clock
    service invalidating the owned clock at the setting's Writer pre-effect check never makes
    the SYSTEM setting refuse with the PRIMARY restriction; any refusal is the setting's own
    domain refusal. Applying the predicate to every non-protection operation turns this RED
    (the setting's retained parent is an IntakeResult, not a DecisionReceipt)."""

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False, observe_market=True
            ) as actual,
        ):
            await _approved_setting(actual)
            case = active.case

            def invalidate(operation: source_module._EconomicOperation) -> None:
                assert operation.setting is not None
                case.clock.service.invalidate()

            try:
                observed = await _run_setting(actual, _Hooks(at_worker=invalidate))
            finally:
                assert (await case.clock.service.calibrate_adapter()).usable_for_signing
            assert len(observed.worker) == 1
            error = observed.outcomes[0].error
            assert error is None or isinstance(error, (ValueError, InvalidCommit)), repr(error)
            assert error is None or str(error) != "PAPER_ECONOMIC_CURRENT_RESTRICTION"

    asyncio.run(scenario())


@dataclass(frozen=True)
class _ReceiptOnly:
    """The one field the TX2 restriction reads from its operation: the retained receipt."""

    receipt: DecisionReceipt


_QUALITY_REASONS = frozenset(
    {
        "QUALITY_UNAVAILABLE",
        "QUALITY_AGED",
        "QUALITY_INVALIDATED",
        "GLOBAL_NO_TRADE",
        "SYMBOL_QUALITY_UNAVAILABLE",
        "SYMBOL_GATE_CLOSED",
        "LISTING_CLOSED",
    }
)


def _functional_clock_recovery_inputs(initial: InitialInputs) -> InitialInputs:
    """One audited nonzero quality hold, before the actual Hub or approval exists."""
    rig, streams, settings, store = initial
    captured = NativeConfigurationRepository(store.core_writer).capture()
    assert captured is not None
    originals = tuple(
        OriginalConfigRow.model_validate_json(raw, strict=True) for raw in captured.rows
    )
    document = row(DATA_CLEAR_HOLD_S, "1", version=settings.version_of(DATA_CLEAR_HOLD_S) + 1)
    functional = build_settings(settings.bootstrap, (*originals, document))

    def seed(_owner: WriterThread, writer: WriterConnection) -> None:
        _seed_data(writer, document, rig.clock)

    store.startup_call(seed)
    assert functional.get(DATA_CLEAR_HOLD_S) == 1
    return rig, streams, functional, store


def test_actual_primary_dispatch_restriction_judges_the_current_root_by_content(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The TX2 restriction on the actual approved decision receipt: nothing restricts it on
    the current Root; the bound clock service's invalidate (CLOCK_UNUSABLE) and the hub store's
    own invalidation (the current quality verdicts) each restrict it, judged by content on the
    Root the Writer would see. Returning None unconditionally turns this RED."""

    initial_inputs = _functional_clock_recovery_inputs(initial_inputs)
    monkeypatch.setattr(
        initial_cases,
        "production_market_config",
        partial(production_market_config, initial_inputs[2]),
    )

    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            system_cases._actual_setting_chain(
                active, initial_inputs, observe_cost=False, observe_market=True
            ) as actual,
        ):
            await _approved_setting(actual)
            case = active.case
            owners = actual.original.plans._owned()
            assert owners.repository is case.owner
            assert owners.hub._policy.clear_hold_s == 1
            receipts = tuple(
                receipt
                for receipt in case.owner._capture_root().receipts.values()
                if receipt.request.intent.intent_id == actual.original.intent.intent_id
                and receipt.answer.approval is not None
            )
            assert len(receipts) == 1
            operation = cast("source_module._EconomicOperation", _ReceiptOnly(receipts[0]))
            clock = cast("SystemClock", case.paper.owner.clock)

            def restriction() -> str | None:
                return source_module._primary_dispatch_restriction(operation, case.owner, clock)

            assert restriction() is None
            try:
                case.clock.service.invalidate()
                assert restriction() == "CLOCK_UNUSABLE"
            finally:
                assert (await case.clock.service.calibrate_adapter()).usable_for_signing
            quality_events = owners.hub.subscribe_events(
                (MarketEventKind.GLOBAL, MarketEventKind.VERDICT),
                (actual.original.intent.instrument_key.symbol,),
                4,
                FeedPolicy.DROP_OLDEST_COUNTED,
            )
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    while (pending := restriction()) is not None:
                        assert pending in _QUALITY_REASONS, pending
                        await quality_events.get()
            finally:
                quality_events.close()
            assert restriction() is None
            owners.hub._store.invalidate_all("W2-S07 TX2 restriction control")
            assert restriction() in _QUALITY_REASONS

    asyncio.run(scenario())
